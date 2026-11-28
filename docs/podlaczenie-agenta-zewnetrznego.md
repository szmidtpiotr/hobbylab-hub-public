# Podłączenie agenta zewnętrznego (np. Perplexity) do huba

Instrukcja dla Piotra. Projekt i szczegóły techniczne: `docs/agenci-zewnetrzni-hub2.md` i ADR-049 w `docs/03-decyzje.md`.

## 1. Co to jest

Agent zewnętrzny to asystent AI spoza huba, na przykład Perplexity. Po podłączeniu może **czytać** spis magazynu i **proponować poprawki kart części**: kartę katalogową, obudowę, producenta, linki do sklepów, zamienniki. **Nic nie zapisze do magazynu samo.** Każda propozycja trafia do Ciebie jako pytanie z przyciskami „Zrób” i „Nie”. Dopiero „Zrób” zmienia kartę.

Agent łączy się z hubem przez **MCP** (Model Context Protocol, czyli ustalony sposób, w jaki programy AI wołają cudze narzędzia) pod osobnym adresem `/agent-mcp/`. Pełny zestaw narzędzi asystenta stanowiska (zapisy, tester, zlecenia) zostaje poza jego zasięgiem.

Każdy klucz ma jeden z dwóch zakresów:

| Zakres | Co widzi i co może |
|---|---|
| **tylko odczyt** (domyślny) | Czyta: wyszukiwanie części, kartę części, zrzut stanu, kategorie, narzędzia warsztatu, sztuki, projekty, sprawdzenie listy BOM, zdjęcia części i listę „części do uzupełnienia” (`parts_to_complete`). Niczego nie proponuje ani nie zmienia. |
| **odczyt i propozycje** | To samo, a do tego narzędzie `propose_part_fix`: zgłasza propozycję poprawki karty. Nadal nic się nie zmienia bez Twojego „Zrób”. |

## 2. Utworzenie klucza w hub2

Klucz to długi, losowy ciąg znaków, który działa jak hasło dla jednego agenta.

1. W hub2 wejdź w **Ustawienia → Asystent → Zewnętrzni agenci**.
2. Dotknij **„Nowy klucz…”**.
3. Wpisz nazwę (np. „Perplexity”; będzie widać ją przy propozycjach) i wybierz zakres. Do uzupełniania kart wybierz „odczyt i propozycje”; jeśli chcesz tylko dać agentowi wgląd, zostaw „tylko odczyt”.
4. Dotknij **„Dodaj klucz”**.
5. **Od razu skopiuj klucz** przyciskiem „Kopiuj”. Widzisz go tylko teraz: hub przechowuje wyłącznie jego skrót i nie da się go odczytać później. Jeśli go zgubisz, odwołaj ten klucz i utwórz nowy.
6. W tym samym oknie jest też „Adres serwera”, który również masz do skopiowania, oraz link do tej instrukcji. Potem dotknij „Zamknij”.

Odwołanie klucza: na liście kluczy przy kluczu dotknij **„Odwołaj”**, a potem jeszcze raz („Dotknij ponownie, by odwołać”). Odwołanie działa od następnego żądania agenta. Propozycje tego klucza, które już czekają, zostają na liście pytań i możesz je rozstrzygnąć. Na liście widzisz też, kiedy klucz był ostatnio użyty i ile ma otwartych propozycji.

## 3. Podłączenie Perplexity

> **Ważne: z internetu to zadziała dopiero po Twojej decyzji o serwerze pośredniczącym.**
> Perplexity łączy się ze swojej chmury, więc adres huba musi być osiągalny z internetu. Dziś cały hub jest za logowaniem Authelia (z drugim składnikiem, 2FA), więc z zewnątrz dostaje odmowę 401. Potrzebna jest jedna dodatkowa reguła Authelii, która przepuści tylko ścieżkę `/agent-mcp/`. Dokładna propozycja reguły i opis ryzyka są w `docs/agenci-zewnetrzni-hub2.md`, w sekcji 1. Najważniejsze ryzyko: adres staje się widoczny z internetu i chroni go wyłącznie klucz. Klucz „tylko odczyt” pokazuje komuś, kto go wykradnie, cały spis magazynu (z miejscami i zdjęciami części).
> **Dopóki tej reguły nie ma, adres działa tylko w sieci domowej.**

Kroki, gdy decyzja zapadła:

1. W Perplexity wejdź w **Settings → Connectors** (Ustawienia → Konektory) i wybierz dodanie własnego konektora (custom connector), typ **Remote** (zdalny).
2. Jako adres serwera wpisz: `https://<adres huba>/agent-mcp/` (z końcowym ukośnikiem; `<adres huba>` to domena, pod którą otwierasz hub2 w przeglądarce).
3. Transport: **Streamable HTTP**.
4. Uwierzytelnianie: **„API Key”**. Wklej klucz z kroku 2 poprzedniej sekcji. Perplexity wyśle go przy każdym żądaniu jako nagłówek `Authorization: Bearer <klucz>`.
5. Zapisz i sprawdź, czy konektor pokazuje listę narzędzi (`parts_to_complete`, a przy kluczu z propozycjami także `propose_part_fix`).

**Wewnątrz sieci domowej** możesz już teraz podłączyć dowolny program obsługujący MCP. Przykład dla Claude Code na komputerze w domu:

```bash
claude mcp add --transport http hobbylab https://<adres huba>/agent-mcp/ --header "Authorization: Bearer <klucz>"
```

Klucza nie wklejaj do adresu, do czatów ani do plików w repozytoriach. Hub przyjmuje go wyłącznie w nagłówku.

## 4. Gotowy prompt do wklejenia w Perplexity

Do głównego zastosowania, czyli uzupełniania już rozpoznanych części. Wklej w rozmowę z Perplexity (z włączonym konektorem huba):

```text
Pracujesz na magazynie części elektronicznych przez konektor „hobbylab-hub”.
Cel: uzupełnić karty części, którym czegoś brakuje.

1. Wywołaj parts_to_complete (strona 1). Dostaniesz listę części z informacją, czego brakuje.
2. Dla każdej części z listy znajdź w sieci:
   - kartę katalogową (datasheet) — link do pliku PDF producenta,
   - obudowę (package) i producenta,
   - sklepy: najpierw TME; LCSC tylko wtedy, gdy TME części nie ma,
   - ewentualne zamienniki (do 10 krótkich pozycji).
3. Dla każdej części wywołaj propose_part_fix z polami: part (numer #id), changes
   (tylko to, co udało się potwierdzić: datasheet_url, package, manufacturer, shops, substitutes)
   oraz source_url (strona, z której wziąłeś dane) i krótką note.
4. Nigdy nie zgaduj. Jeśli nie jesteś pewien danej informacji albo części nie da się jednoznacznie
   zidentyfikować, pomiń tę część (albo to pole) i idź dalej.
5. Parametrów z tabliczki znamionowej (napięcia, prądy, rezystancje itp.) nie odczytuj ze zdjęć —
   tylko z karty katalogowej.
6. Po obsłużeniu całej strony wywołaj parts_to_complete z kolejną stroną (page=2, 3, …)
   i powtarzaj, aż lista się skończy. Na końcu napisz, ile propozycji wysłałeś i które części pominąłeś.
```

Uwaga: `propose_part_fix` jest dostępne tylko z kluczem „odczyt i propozycje”.

## 5. Gdzie pojawiają się propozycje i jak o nich zdecydować

1. Otwórz czat huba i sekcję **„Pytania asystenta”** (z liczbą oczekujących).
2. Propozycja od agenta zewnętrznego ma podpis **„od: <nazwa klucza>”**, a pod nim linie zmian (np. „Obudowa: — → SOT-23”, „Karta katalogowa: dodać link …”) i adres źródła.
3. Dotknij **„Zrób”**, żeby zastosować zmianę, albo **„Nie”**, żeby ją odrzucić. Przy „Zrób” hub jeszcze raz sprawdza zmianę na bieżącym stanie magazynu.
4. Zastosowaną zmianę możesz cofnąć przyciskiem **„Cofnij”** (albo w Historii; cofa całą partię naraz).
5. W **Historii** taka zmiana ma powód: „Propozycja agenta zewnętrznego: <nazwa> (klucz <8 znaków>)”. Te 8 znaków to początek klucza, po którym rozpoznasz go na liście kluczy.

## 6. Limity i co robić, gdy przestanie działać

- 120 żądań na minutę na jeden klucz.
- Po więcej niż 10 złych kluczach w 10 minut z jednego adresu hub blokuje ten adres na 10 minut.
- Najwyżej 50 otwartych (nierozstrzygniętych) propozycji na klucz.
- `parts_to_complete` zwraca po 15 części na stronę (najwyżej 20); kolejne strony agent pobiera sam.

Gdy agent zgłasza błąd:

- **401**: klucz jest błędny albo odwołany (albo to klucz stanowiska, który tu nie działa). Sprawdź listę kluczy w hub2; w razie wątpliwości utwórz nowy i wklej go w konektorze. Z internetu 401 oznacza także, że reguła pośrednicząca (sekcja 3) jeszcze nie została wprowadzona.
- **429**: agent pyta za szybko albo adres został zablokowany po złych kluczach. Odczekaj kilka minut. Przy blokadzie najpierw popraw klucz.
- Agent mówi, że nie ma narzędzia `propose_part_fix`: klucz ma zakres „tylko odczyt”. Utwórz klucz „odczyt i propozycje”.
- Odmowa „ponad 50 otwartych propozycji”: rozstrzygnij część pytań w „Pytaniach asystenta”.

## 7. Bezpieczeństwo

- Jeden klucz na jednego agenta; nazwij go tak, żebyś go rozpoznał.
- Zacznij od „tylko odczyt”; „odczyt i propozycje” daj, gdy naprawdę uzupełniasz karty.
- Klucz traktuj jak hasło: nie wysyłaj go mailem, nie wklejaj do adresu ani do repozytorium.
- Podejrzewasz wyciek lub już nie używasz agenta: od razu „Odwołaj”.
- Przed „Zrób” czytaj linie zmian i otwórz adres źródła, jeśli coś budzi wątpliwość. Agent może się mylić.
- Zdjęcia części mogą pokazywać fragmenty mieszkania w tle, więc podawaj klucz tylko agentom, którym ufasz.
- Hub zapisuje, kto co zaproponował (Historia), więc zawsze da się ustalić pochodzenie zmiany.
