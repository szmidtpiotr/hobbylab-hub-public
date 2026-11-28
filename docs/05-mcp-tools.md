# 05 — Narzędzia MCP

Zrewidowane po **ADR-016**. Serwery MCP są **dwa** i mają rozłączne role.

| | Wbudowany MCP Part-DB | `bom-agent` (nasz) |
|---|---|---|
| Rola | odczyt, wyszukiwanie u dostawców | zapis, intake, wnioskowanie |
| Endpoint | `/mcp` na instancji Part-DB | stdio + HTTP |
| Transport | **wyłącznie streamable HTTP** | stdio (lokalnie) + HTTP |
| Uprawnienia | tylko odczyt (`MCP_READ_ONLY`) | zapis |
| Kto utrzymuje | upstream | my |

Zasada z ADR-016: **nie dublujemy odczytu.** Jeśli wbudowany serwer coś ma, nie piszemy tego drugi raz.

---

## Wbudowany MCP Part-DB — 21 narzędzi

Sprawdzone end-to-end na działającej instancji (2026-08-14).

**Części i magazyn:** `search_parts` · `get_part_details` · `list_storage_locations` · `get_storage_location_details` · `list_categories` · `get_category_details` · `list_footprints` · `get_footprint_details` · `list_manufacturers` · `get_manufacturer_details` · `list_measurement_units` · `get_measurement_unit_details` · `list_suppliers` · `get_supplier_details` · `list_part_custom_states` · `get_part_custom_state_details`

**Projekty:** `list_projects` · `get_project_details`

> Projekty w hubie (etap 11): pełne REST API i zmiany w narzędziach `project_*` — `docs/17-api-projekty.md`.

**Dostawcy — istotne dla nas:** `list_info_providers` · `search_info_providers` · `get_info_provider_part_details`

Te trzy ostatnie oznaczają, że agent może **odpytać dystrybutora o część, której jeszcze nie masz** — bez naszego kodu.

> **Pułapka: `tools/list` jest stronicowane po 20.** Do 2026-08-14 dokumentacja mówiła „20 narzędzi" i ta liczba pochodziła z ręcznego `curl`, który wziął tylko pierwszą stronę. Odpowiedź zawiera `"nextCursor": "MjA="`; druga strona ma jeszcze jedno narzędzie — `get_project_details`. **Narzędzi jest 21.** Klient MCP paginuje sam, więc widzi komplet; myli się tylko ten, kto liczy ręcznie. Licząc `curl`-em iteruj po `nextCursor`, aż zniknie.

### Co zwraca `search_parts`, a czego nie

Istotne dla `inventory_digest()`, bo przesądza, czy zrzut stanu to jedno zapytanie, czy N+1:

| Pole | W wyniku `search_parts` | W `get_part_details` |
|---|---|---|
| `partLots` (stan, lokalizacja, `instock_unknown`, `needs_refill`) | **pełne** | pełne |
| `total_instock` | **pełne** | pełne |
| `category`, `manufacturer`, `description`, `mpn` | pełne | pełne |
| `parameters` | **tylko `name` i `id`, bez wartości** | pełne (`value_typical`, `unit`, `formatted`) |
| `attachments` | tylko `name` i `id` | pełne |

Czyli stan i lokalizacja są w wyniku wyszukiwania — po nie **nie trzeba** dociągać szczegółów. Doczytujemy dopiero po parametry i datasheet.

### TME — 401 przy poprawnych poświadczeniach (2026-08-14)

Po wpisaniu kluczy TME każde wyszukanie kończyło się **HTTP 500**, a w logach Part-DB widniało `401` z `https://api.tme.eu/auth/token`. Poświadczenia były dobre — w zapisanych ustawieniach sekret miał **spację na początku**, więc nagłówek `Authorization: Basic base64(token:sekret)` powstawał błędny.

Sprawdzone wprost na endpoincie TME: poświadczenia bez spacji zwracają `access_token` (200), te same ze spacją — `401`.

**Sama poprawka wartości nie wystarczyła.** Ustawienia siedzą za pulami cache Symfony, więc stary sekret przeżył nawet restart kontenera. Dopiero `php bin/console cache:pool:clear --all` sprawił, że zmiana zadziałała.

Wniosek na przyszłość: po każdej zmianie ustawień providerów przez SQL trzeba wyczyścić cache, a `401` z API dostawcy warto najpierw sprawdzić pod kątem białych znaków, zanim zacznie się podejrzewać same klucze.

TME odpowiada teraz na wyszukiwanie i **zwraca zdjęcia produktowe** (`preview_image_url`) — to jest podstawa dla poglądowych zdjęć części.

### Włączenie i dostęp

- `MCP_ENABLED=1` (albo zakładka AI w ustawieniach)
- `Authorization: Bearer tcp_<token>`
- konto potrzebuje uprawnienia `api.use_mcp` (pociąga za sobą `api.access_api`)
- nagłówek `Mcp-Session-Id` musi być poprawnym UUID — inaczej HTTP 400
- stdio nieobsługiwane; klient wymagający stdio potrzebuje mostka `mcp-remote`

---

## `bom-agent` — czego wbudowany serwer nie robi

> **`FastMCP` nazywa się dziś `MCPServer`.** ADR-003 i ADR-016 mówią „FastMCP", bo tak nazywała się dekoratorowa warstwa w SDK MCP 1.x. W oficjalnym SDK **2.0** ta sama klasa nosi nazwę `MCPServer` (`mcp.server.mcpserver`) — to zmiana nazwy, nie zmiana biblioteki ani architektury, więc nie wymaga ADR-u. Kod używa aktualnego API zamiast przypinać porzuconą wersję SDK.

Stan: serwer wystawia **dziesięć** narzędzi — `inventory_digest`, `check_bom`, `intake_pending`, `intake_zoom`, `intake_propose`, `intake_commit`, `intake_reject`, `assign_location`, `enrich_part`, `record_source`. Reszta poniżej to projekt, nie kod.

> **Rola użytkownika kończy się na zdjęciu.** Instrukcja serwera mówi to wprost każdej sesji: po `intake_commit()` agent ma sam spróbować uzupełnić nową część — `enrich_part()` dla rzeczy z katalogów TME i LCSC, `record_source()` dla modułów ze sklepów. Pytanie użytkownika o numer katalogowy albo link jest przerzucaniem na niego pracy, którą agent umie wykonać.

### Gdzie działa serwer — stdio przez kontener

Kolejka intake i zdjęcia leżą na `192.0.2.63`, w wolumenie usługi. Serwer MCP uruchamiany lokalnie na `192.0.2.19` nie miałby do nich dostępu, więc **serwer działa tam, gdzie dane**:

```json
"bom": {
  "command": "ssh",
  "args": ["claude@192.0.2.63", "docker", "exec", "-i", "bom-agent",
           "python", "-m", "bom_agent.mcp_server"]
}
```

Transport pozostaje stdio zgodnie z ADR-016 — tunelem jest `ssh` plus `docker exec -i`. To rozwiązanie kosztowało zero linii kodu i **odsuwa `#15`** (transport HTTP z tokenem): ten będzie potrzebny dopiero, gdy agent zacznie chodzić z maszyny bez klucza SSH do `192.0.2.63`.

Pułapka SDK, na którą trafiliśmy: narzędzie zwracające mieszankę tekstu i obrazów wymaga `@mcp.tool(structured_output=False)`. Przy domyślnym ustawieniu SDK próbuje zserializować obiekt `Image` do JSON-a i przerywa wywołanie komunikatem `Unable to serialize unknown type`.

### Wnioskowanie

#### `inventory_digest(scope?)` — **zrobione** (#13)

Zwięzły tekstowy zrzut **całego** magazynu, format w [`04-model-danych.md`](04-model-danych.md).

Główne narzędzie sesji projektowej, wołane raz na starcie. Nie jest to `search_parts` w pętli — chodzi o to, żeby agent miał cały stan w kontekście i mógł kombinować, zamiast zgadywać, o co zapytać.

`scope` (opcjonalny) zawęża zrzut do fragmentu nazwy części, kategorii albo kodu lokalizacji — np. `"czujniki"`, `"A/A1"`.

Zmierzone na danych demo (25 części): **1,8 kB** na cały magazyn, **jedno** zapytanie do REST. Skala jest więc taka, że nawet dziesięciokrotnie większy magazyn zmieści się w kontekście bez zabiegów.

Rozstrzygnięcia formatu — istotne, bo przesądzają, czy zrzut mówi prawdę:

| Sytuacja | Jak wygląda w zrzucie | Dlaczego tak |
|---|---|---|
| dokładny stan (klasa A) | `x6   A/A1` | ilość i lokalizacja z `PartLot` |
| stan kubełkowy (klasa B) | `~200   B/B1` | ADR-007 — `instock_unknown = true`; udawanie precyzji byłoby gorsze niż jej brak |
| kończy się | `[kończy się]` | `needs_refill` |
| niepewne rozpoznanie | `[do-sprawdzenia]` | `needs_review` |
| **skończyła się, ale jest w magazynie** | `brak`, w swojej kategorii | ma `PartLot`, więc jest znanym miejscem w kartonie |
| **wpis katalogowy** | osobna sekcja na końcu | `partLots == []` — baza ją zna, w kartonie jej nie ma |
| katalogowy bliźniak pozycji ze stanu | `<- to samo co: BME280 (na stanie)` | inaczej agent uzna, że BME280 nie ma, choć leżą trzy sztuki |

Ostatni wiersz to rozpoznanie z żywej instancji: LCSC zaciągnął `BME280 [LCSC]` obok wpisanego ręcznie `BME280`. Pełna deduplikacja po MPN to zadanie z M2 — do tego czasu zrzut przynajmniej nie wprowadza w błąd.

Lokalizacje są skracane do kodu: `Karton A → Kuweta A1` → `A/A1`. Gdy człon nie wygląda na kod (np. `Szafka narzędziowa`), zostaje pełna nazwa.

> **Wpis katalogowy to nie zawartość kartonu — rozróżnia je `partLots`, nie `total_instock`.** Części zaciągnięte z LCSC nie mają żadnego `PartLot`, więc nie mają ani stanu, ani lokalizacji. Zmierzone na żywej instancji:
>
> | | `partLots` | `total_instock` |
> |---|---|---|
> | ESP32-WROOM-32 DevKit v1 (id 1, wpisany ręcznie) | `[{storage_location: "Karton A → Kuweta A1", amount: 6, instock_unknown: false}]` | `6` |
> | NE555 \[LCSC\] (id 24, zaciągnięty) | `[]` | `0` |
>
> **`total_instock == 0` nie wystarcza jako kryterium**, bo tę samą wartość ma realna część, która się skończyła — a to dwie różne odpowiedzi na pytanie „czy mam". Dyskryminatorem musi być `partLots == []`. Digest ma pokazywać takie pozycje w osobnej sekcji („znane, ale nie na stanie"), inaczej agent uzna, że NE555 leży w kartonie.

#### `check_bom(items)` — **zrobione** (#39)
Wejście: lista pozycji BOM (`{ref?, value, footprint?, qty?, mpn?}`), np. przepisana z eksportu KiCada. `qty` bez wartości = liczba oznaczeń w `ref`, a bez nich 1. Identyczne pozycje są scalane przed sprawdzeniem, bo ciągną z tego samego stanu — sprawdzone osobno dałyby dwa razy „mam" przy czterech sztukach na pięć potrzebnych.

| Status | Znaczenie |
|---|---|
| `mam` | na stanie i starcza; przy klasie B z adnotacją „przybliżona" albo „nieliczona — sprawdź" |
| `mam-częściowo` | policzonego jest za mało — podana brakująca liczba. Także wtedy, gdy obok leżą pozycje nieliczone: lista zakupów woli nadmiar niż stół bez części |
| `do-oceny` | dokładnej części nie ma, są kandydaci (inna obudowa, inna grupa wzmocnienia, wariant napięciowy) |
| `brak` | trzeba kupić; adnotacja, gdy część się skończyła albo jest tylko wpisem katalogowym |

Plus podsumowanie i **pewna lista zakupów** (`brak` + brakujące sztuki z `mam-częściowo`).

**Zamiast `zamiennik` jest `do-oceny` — świadome odstępstwo od projektu.** Czy BC547C zastąpi BC547B, czy kondensator THT wejdzie w pady 0805, zależy od układu, a tej wiedzy kod nie ma (ADR-016, punkt 3). Kod, który sam ogłaszałby „zamiennik", zgadywałby. Pokazuje więc kandydatów z powodem, a decyzję podejmuje agent i uzasadnia ją użytkownikowi.

Jak dopasowuje — rozstrzygnięcia z żywego magazynu (588 części, 2026-11-12):

| Pozycja listy | Dopasowanie | Dlaczego |
|---|---|---|
| `10k`, `4k7`, `100n`, `470uF`, `330` + `R7` | **po wartości liczbowej i obudowie** | KiCad pisze `10k` + `R_0805`, magazyn `Rezystor 10kΩ 1/4W 1% THT`. Rodzaj (R/C) z jednostki albo z oznaczenia `R…`/`C…`. Tylko części, których nazwa **zaczyna się** od „Rezystor"/„Kondensator" — `Fotorezystor` i `Zestaw rezystorów` nie mają jednej wartości |
| obudowa | kod rozmiaru SMD (`0805` ≠ `1206`), poza tym THT / SMD | Nazwy w magazynie podają obudowę rzadko — brak danych nie wyklucza, różnica tak (→ `do-oceny`) |
| `LM358` → `LM358N`, `BC547` → `BC547B` | trafienie z adnotacją „wariant" | dopisek do 3 liter to obudowa albo grupa wzmocnienia tej samej części |
| `AMS1117` → `AMS1117-3.3`, `ESP32` → `ESP32-C3`, `BC547C` → `BC547B` | tylko kandydat | dopisek z cyfrą zmienia parametr; inna litera grupy to inna część. Nazwy nie dzielimy po myślniku, bo z `ESP32-C3` zrobiłoby się `ESP32` |
| `mpn` podany | wygrywa nad `value` | numer katalogowy jest jednoznaczny, `value` w KiCadzie bywa `U3` |

Nie zrobione: argument `project` (projekty Part-DB) i wczytywanie CSV z KiCada — to #40.

#### `find_substitute(spec, qty?, strict?)`
Wejście opisowe: `"tranzystor NPN, 40 V, 100 mA, przełączanie, THT"`.

Zwraca kandydatów ze stanu z uzasadnieniem, pewnością i zastrzeżeniami (np. inny pinout). Znalezione powiązania zapisujemy jako `PartAssociation` **w Part-DB**, nie u siebie (ADR-004).

`strict=true` odrzuca kandydatów o pewności `ryzykowne`.

#### `where_is(identifier)`
Ścieżka lokalizacji **plus zdjęcie pojemnika**. Wbudowane `get_storage_location_details` daje samą ścieżkę — obraz jest naszym dodatkiem.

### Zapis

#### `add_part(...)`
Tworzy część w Part-DB. Przy podanym numerze katalogowym najpierw woła info providera Part-DB, żeby zaciągnąć opis, parametry, datasheet i zdjęcie.

#### `adjust_stock(identifier, delta, reason)`
Korekta stanu, zawsze z `reason`. Loguje operację.

#### `enrich_part(parts?, category?, limit?, confirm?)` — **zrobione** (#67)
Dokłada częściom **zdjęcie katalogowe, datasheet i parametry** z info providerów Part-DB. Magazyn spisany ze zdjęć zna nazwę części i to, że leży w kartonie; przy projektowaniu układu rozstrzyga dopiero datasheet.

Co który dostawca daje — zmierzone na instancji, nie z opisu:

| | TME | LCSC |
|---|---|---|
| miniatura w wynikach wyszukiwania | tak | tak |
| pełne zdjęcia w szczegółach | **nie** | tak, 900×900 |
| parametry | 15 na moduł | 5 |

Brak zdjęcia u dostawcy **nie jest awarią** — to normalny stan dla TME.

Cztery rozstrzygnięcia:

- **Trafienie po numerze katalogowym bierzemy, po nazwie pytamy.** Zapytanie TME o `NE555` zwróciło jako pierwszy wynik płytkę deweloperską **MIKROE-2032**. Automat dokleiłby do układu scalonego zdjęcie czegoś innego, a błąd wyszedłby przy lutowaniu.
- **Plik zjeżdża do Part-DB** (`upload.downloadUrl: true`), zamiast zostać odnośnikiem do sklepu. Inaczej pierwsza przebudowa CDN-u dostawcy zostawia w bazie puste ramki, a kopia zapasowa nie ma czego objąć. To **odwrotna** decyzja niż przy naszym zdjęciu z intake'u (#64) i celowo: tam plik jest u nas i jest backupowany, tu leży na cudzym serwerze.
- **Miniaturą zostaje własne zdjęcie**, gdy część je ma (`becomePreviewIfEmpty`). Katalogowe pokazuje wzorzec, własne — tę sztukę z wytartym sitodrukiem.
- **Limit części na wywołanie** (domyślnie 10), bo każda to zapytanie do dostawcy z jego limitami. Ucięcie jest w planie, nie ciche.

#### `record_source(part, supplier, …, confirm?)` — **zrobione** (#68)
Sklepy, których Part-DB nie zna jako info providerów: **Botland, Allegro, AliExpress**. Stamtąd pochodzi większość modułów w tym warsztacie, a `enrich_part()` ich nie znajdzie.

Zmierzone: kartę produktu Botlandu **da się odczytać** (nazwa, indeks, cena, zdjęcie, tabela parametrów), Allegro odpowiada **403** na automatyczny odczyt. Dane zbiera więc agent w sesji i podaje je gotowe; narzędzie zapisuje, zawsze po planie.

Co powstaje w Part-DB: sklep jako `Supplier`, zakup jako `Orderdetail` z indeksem i linkiem, cena jako `Pricedetail`, zdjęcie i dokumentacja jako załączniki **pobrane do Part-DB**.

Trzy rozstrzygnięcia:

- **Indeks sklepu to nie numer katalogowy producenta.** `KAB-08134` w polu MPN sprawiał, że pytaliśmy katalog TME o symbol Botlandu — stąd zero trafień. Gdy indeks pokrywa się z zawartością pola MPN, narzędzie przenosi go do wpisu zakupowego i czyści pole.
- **Zdjęcie ze sklepu zjeżdża do nas.** Oferta na Allegro znika po miesiącu; sam odnośnik zostawiłby pustą ramkę.
- **Opisu i parametrów nie nadpisujemy.** Opis wpisany przy rozpoznaniu mówi o TEJ sztuce; sklepowy jest ogólny.

Sprawdzone na żywej części (rozgałęziacz DC z Botlandu): 8 zasobów — dostawca, wpis zakupowy z indeksem i linkiem, cena 14,90 zł, zdjęcie pobrane do `/media/part/111/…` i 4 parametry; indeks zniknął z pola producenta.

Uwaga na mapowanie parametrów: DTO providera ma `value_typ`, encja Part-DB `value_typical`. Cicha utrata tej wartości zostawiłaby parametr bez liczby.

> **Warunek instancji: `ALLOW_ATTACHMENT_DOWNLOADS=1`.** Pobieranie plików jest w Part-DB **domyślnie wyłączone**, a próba kończy się `500` z komunikatem `Download of attachments is not allowed!`. Zmienna siedzi w `deploy/partdb/docker-compose.yml`. Gdy jej nie ma, narzędzie **nie przerywa zapisu** — dopina sam odnośnik i pisze w `UWAGI:`, że plik został u dostawcy. Pobrane pliki lądują w `partdb/media/`, który obejmuje nocna kopia zapasowa.

Sprawdzone na żywej instancji na części testowej (utworzonej i skasowanej): 7 zasobów — zdjęcie 900×900 i datasheet **pobrane do Part-DB** (`internal_path: /media/part/115/…`) plus 5 parametrów.

#### `create_location(path, name, parent?)`
Nowy węzeł drzewa lokalizacji.

#### `assign_location(location, parts?, category?, confirm?)` — **zrobione** (#62)
Druga połowa ADR-017. Intake rejestruje część **bez pojemnika**, bo przy spisywaniu kartonu struktura pudeł jeszcze nie istnieje; tym narzędziem domyka się to przy sortowaniu: *biorę rzecz → baza mówi, do której kuwety trafia → wkładam i naklejam etykietę*.

Wskazuje się **listę rzeczy albo całą kategorię** — przy sortowaniu najczęstszy ruch to „wszystkie kondensatory SMD do tej szuflady". Bez `confirm=true` zwraca sam plan.

Cztery zasady, które narzędzie egzekwuje:

| Sytuacja | Co robi | Dlaczego |
|---|---|---|
| stan bez pojemnika | przypisuje | to jest właśnie ta robota |
| stan, który już gdzieś leży | **pomija** i pisze gdzie | przeprowadzka to inna operacja (#38), nie ma się dziać przy okazji |
| wpis katalogowy (`partLots == []`) | pomija | znam część, ale jej nie mam — nie ma czego włożyć |
| nazwa pasująca do wielu części | **wstrzymuje zapis** | wsadzenie nie tej rzeczy do kuwety jest gorsze niż niewsadzenie żadnej |

Nieznany pojemnik to błąd z listą istniejących — pudła nie wymyślamy (ADR-017).

Miarą postępu jest sekcja „MAM, ALE BEZ PRZYPISANIA" w `inventory_digest()`: pustoszeje w miarę sortowania, a pusta znaczy „magazyn ułożony".

#### `plan_placement(entries)` — **zrobione** (ADR-038)
Plan sortowania: asystent proponuje pudełko dla luźnych części (`{"part": 182, "box": "M05", "reason": "…"}`).
To propozycja, nie zapis stanu — część trafia do pudełka, gdy człowiek w trybie sortowania huba ją włoży
i wskaże przegródkę. Nieznane pudełko zatrzymuje cały plan; części, które już leżą w pudełku, są pomijane.
Gotowy zestaw to zwykłe pudełko, do którego planuje się pasujące części.

#### `consume(project, confirm?)`
Obniża stan po zbudowaniu projektu, opierając się na BOM projektu w Part-DB.

Bez `confirm=true` zwraca **wyłącznie plan operacji**. To zabezpieczenie przewidziane, nie niedoróbka — pomyłka psuje stan na wielu pozycjach naraz.

Dla części klasy B (ADR-007) nie rusza `amount`, tylko ustawia `needs_refill`.

#### `undo_last(session?)`
Cofa operacje z logu. Ratunek po błędnym `consume()`.

### Intake

#### `intake_pending(limit?)` — **zrobione** (#22)
Zwraca oczekujące pozycje z kolejki. **Zdjęcia jako obrazy** — agent je widzi i rozpoznaje sam (ADR-005).

Każda pozycja niesie `location_hint`, jeśli podano go w PWA. Gdy go brak, nagłówek mówi wprost: *„BRAK — dopytaj użytkownika, zanim zatwierdzisz"*, bo część bez lokalizacji jest w magazynie bezużyteczna.

Zdjęcie jest obracane wg EXIF i skalowane do 1568 px (patrz ADR-005). Domyślny `limit=5`, twardy sufit 20 — przy ~2,5 tys. tokenów na zdjęcie cały karton naraz zapchałby kontekst.

`only_requested=true` zawęża wynik do pozycji zleconych przyciskiem ⟳ w aplikacji. Sesja bez nadzoru (#75) startuje z `INTAKE_ONLY_REQUESTED=1` i wtedy zawężenie **nie jest już argumentem, tylko właściwością narzędzia** — nieoznaczone zdjęcie nie istnieje dla takiej sesji, choćby model poprosił o całą kolejkę. Zdanie w promptcie nie jest gwarancją.

Nagłówek niesie też **listę istniejących kategorii**. Bez niej sesja bez nadzoru wymyśla je od zera („moduł GPS" obok istniejących „Moduły komunikacyjne"), bo nie ma czym odczytać Part-DB — zmierzone na pierwszym przebiegu automatu.

Pozycje, które mają już propozycje do zatwierdzenia, są **pomijane** z adnotacją: czekają na człowieka, nie na rozpoznanie. Jedno uszkodzone ujęcie daje linijkę ostrzeżenia, a nie awarię całego narzędzia.

**Pozycja może nieść kilka ujęć** (#66). Moduł fotografuje się z wierzchu, od spodu i z bliska na sitodruk — to jeden element opisany kilkoma obrazami. Nagłówek mówi wtedy `— N ujęcia tej samej rzeczy`, a obrazy przychodzą jeden po drugim. Uwaga na budżet kontekstu: `limit` liczy pozycje, nie zdjęcia, więc pięć pozycji po trzy ujęcia to piętnaście obrazów.

**Jedno ujęcie może pokazywać kilka RÓŻNYCH płytek** (#72) — tak wygląda zdjęcie wysypanej na blat paczki. To sytuacja odwrotna: tyle części, ile modułów, i każda z własnym wycinkiem kadru. Opis narzędzia niesie tę regułę razem z układem współrzędnych, bo agent bez niej albo zapisze osiem modułów jako jedną część, albo osiem części z tym samym zdjęciem blatu.

Opis narzędzia niesie też zasady rozpoznawania (nie zgaduj oznaczeń, niepewne → `needs_review`, bierne → `instock_unknown`), bo to jedyne miejsce, które agent na pewno przeczyta przed pracą.

Pozycje dyktowane (`kind = voice`) wracają jako tekst, a rozbicie zdania na części robi agent (ADR-006). Opis narzędzia niesie przykład tego rozbicia razem z regułami, których dyktowanie nie może naruszyć: mglista ilość idzie jako `bucket`, separator dziesiętny zostaje (`1.2pF` ≠ `12pF`), a przekręcone oznaczenie (`ESP32 WROOM` słyszane jako `ST32 VRO`) jest powodem do dopytania, nie do zapisania nieistniejącej części.

#### `intake_zoom(item_id, crop, shot?)` — **zrobione** (#72)
Oddaje **powiększony fragment** zdjęcia z kolejki. Czysty odczyt, niczego nie zapisuje.

`crop` to `"x,y,szerokość,wysokość"` w ułamkach krawędzi kadru (`0,0` = lewy górny róg, orientacja jak w `intake_pending()`); procenty też są rozumiane. `shot` wskazuje ujęcie pozycji, licząc od 1.

Dwa zastosowania, oba praktyczne:

- **Doczytanie nadruku.** Wycinek idzie z oryginału (4080 px), nie ze zmniejszonego kadru — ćwiartka to nadal 1000 px szczegółu. `AMS1117-3.3` nieczytelne w całości bywa czytelne tutaj, a to właściwa reakcja na „nie widzę oznaczenia", przed `intake_reject()`.
- **Sprawdzenie ramki przed zapisem.** Zła ramka podpina do części zdjęcie sąsiedniego modułu; po liczbach tego nie widać.

#### `intake_commit(item_id, parts, location?, confirm?)` — **zrobione** (#23)
Zatwierdza rozpoznanie: tworzy lub aktualizuje części w Part-DB, przypisuje `PartLot` w lokalizacji, oznacza pozycję kolejki jako `committed`.

**Bez `confirm=true` zwraca wyłącznie plan i nie dotyka magazynu.** To ta sama zasada co przy `consume()`: pomyłka przy intake'u psuje kilkanaście pozycji naraz, a plan jest jedynym momentem, w którym człowiek może ją zobaczyć.

Plan mówi wprost, co się stanie z każdą pozycją: `utworzy część` czy `dołoży stan` do istniejącej, jaka ilość, jakie **nowe kategorie** powstaną i które pozycje są niepewne.

Trzy decyzje warte odnotowania:

- **Lokalizacji nie tworzymy.** Nieznany kod kończy się błędem z listą dostępnych (`A/A1, A/A2, …`). Pojemnik istnieje fizycznie albo nie istnieje; wymyślony w bazie oznacza części „leżące" tam, gdzie nikt ich nie znajdzie. Nową zakłada się w UI Part-DB.
- **Kategorię tworzymy**, ale dopiero po zapowiedzeniu w planie. Part-DB wymaga kategorii przy każdej części (`Part-Write.required = [name, category]`), więc alternatywą byłoby odrzucanie rozpoznań z powodu formalnego.
- **Ilość mglistą podaje się słowem** (`bucket`: `mało` / `sporo` / `dużo` / `brak`), a przelicznik na liczbę siedzi w `bom_agent/quantity.py` — tabela w [`06-intake.md`](06-intake.md#3-dyktowanie--części-bierne-i-rzeczy-bez-oznaczeń). Kubełek sam włącza `instock_unknown`; słowo spoza tabeli zatrzymuje zapis zamiast po cichu stać się zerem.
- **Niepewne rozpoznanie → `Part.needs_review`, nie `PartCustomState`.** Odstępstwo od pierwotnego zapisu tego dokumentu, świadome: `needs_review` jest natywnym polem, nie wymaga zakładania encji stanu, widać je w UI Part-DB i **`inventory_digest` już je pokazuje** jako `[do-sprawdzenia]`. `PartCustomState` wróci, jeśli kiedyś będziemy potrzebowali więcej niż jednego wymiaru pewności.

**Deduplikacja ma trzy wyjścia, nie dwa** (#24):

| Wynik | Kiedy | Co się dzieje |
|---|---|---|
| **znaleziona** | ten sam MPN albo ta sama znormalizowana nazwa | nowy `PartLot` przy istniejącej części, bez duplikatu |
| **podobna, niepewna** | wspólny rozpoznawalny człon (`esp32`, `max7219`) albo jedna nazwa zawiera drugą | **zapis się zatrzymuje** i pyta |
| **nieznaleziona** | brak podobieństw | nowa część |

Środkowy przypadek jest po to, żeby nie zlepić `AMS1117-3.3` z `AMS1117-5.0` — to inne napięcie i inny układ w projekcie. Agent rozstrzyga go, dopisując do pozycji `merge_into: "<IRI>"` (to ta sama część) albo `force_new: true` (to co innego). `confirm=true` bez rozstrzygnięcia kończy się błędem, nie domysłem.

Bez tego po trzech kartonach baza ma `ESP32 DevKit`, `ESP32-WROOM-32 DevKit v1` i `esp32 devkit` jako trzy różne części, a `check_bom` przestaje działać.

**Nowa część dostaje zdjęcia z kolejki** (#64, #66) — każde ujęcie pozycji jako osobny załącznik typu „Zdjęcie", a pierwsze z nich jako miniaturę części (`master_picture_attachment`). Zatwierdzenie pozycji zamyka też jej pozostałe ujęcia, więc nie wracają do kolejki jako osobne rzeczy. Przy module z wytartym nadrukiem to jedyny obraz dokładnie tej sztuki, którą masz w ręce; zdjęcie producenta z TME czy LCSC pokazuje wzorzec, więc oba się uzupełniają i oba zostają.

**Kilka różnych płytek na jednym ujęciu → `crop` przy każdej części** (#72, ADR-020). Ramka w ułamkach krawędzi kadru (`[x, y, w, h]`) plus opcjonalny `shot`; część z wycinkiem dostaje **tylko** ten wycinek, bo inaczej wszystkie moduły z blatu miałyby to samo zdjęcie. Wycinek jest query w adresie załącznika (`…/photo?crop=…`), nie nowym plikiem. Plan wypisuje adresy wycinków obok nazw części — to jedyne miejsce, w którym da się zauważyć, że dwie części dostały tę samą ramkę. Wskazanie `crop` przy części, która już istnieje w bazie, wraca jako `UWAGI:`: zdjęcie dokładamy tylko przy tworzeniu.

Trzy rozstrzygnięcia:

- **Part-DB dostaje odnośnik, nie kopię pliku.** Zdjęcie leży na dysku `bom-agent` i jest wystawione pod `PUBLIC_BASE_URL/api/intake/{id}/photo`. Kopia oznaczałaby dwa miejsca do backupu i dwa do skasowania. Wyświetlanie działa, bo CSP Part-DB ma `img-src *` — sprawdzone na instancji v2.15.
- **Tylko przy tworzeniu części.** Przy dziesiątym zapisie tego samego modułu dziesiąte ujęcie nie niesie już informacji, tylko zaśmieca rekord.
- **Nieudane podpięcie nie wywraca zapisu**, tylko wraca jako `UWAGI:` w odpowiedzi. Stan magazynu jest wartością, ilustracja dodatkiem — utrata kilkunastu zapisanych pozycji z powodu jednego załącznika byłaby złą wymianą.

Dwie decyzje w porównywaniu nazw, obie wymuszone realnymi danymi:

- **Dopiski dostawcy w nawiasach lecą**, ale tylko te bez cyfr: `BME280 [LCSC]` = `BME280`. Kasowanie wszystkich nawiasów gubiłoby `(N16R8)`, czyli różnicę między 16 a 8 MB flasha.
- **Człony do porównań muszą mieć cyfrę i minimum cztery znaki** (`esp32`, `hcsr04`, `lp753636`). Inaczej „moduł" i „czujnik" pasowałyby do wszystkiego i każda pozycja czekałaby na rozstrzygnięcie.

#### `intake_propose(item_id, parts, location?)` — **zrobione** (#73)
Zapisuje rozpoznanie jako **propozycje do zatwierdzenia na telefonie**, nie jako części. Druga droga zamknięcia pozycji, obok `intake_commit()` (ADR-021).

Ładunek jest ten sam co w `intake_commit` — razem z `crop`, `shot`, `bucket`, `needs_review`, `merge_into` i `force_new`. Różnice:

- **Magazyn zostaje nietknięty.** Propozycja to wiersz w `intake_proposal`; Part-DB pytany jest tylko o to, czy część już istnieje.
- **Werdykt deduplikacji zapisujemy przy rozpoznaniu**, żeby karta na telefonie mogła pokazać „dołoży stan do *Ładowarka TP4056*" bez pytania Part-DB przy każdym przewinięciu listy.
- **Ładunek jest znormalizowany**, nie surowy: kubełek jest już liczbą, brak ilości jawną jedynką. Karta ma pokazywać to, co się naprawdę stanie, a nie puste pole.
- **Niejednoznaczna deduplikacja blokuje zapis propozycji** tak samo, jak blokuje `intake_commit(confirm=true)`. Rozstrzyga agent — wybór między `merge_into` a `force_new` wymaga porównania dwóch rekordów w bazie, a ekran telefonu nie jest miejscem na takie pytanie.
- **Drugi komplet propozycji do tej samej pozycji jest odrzucany.** Użytkownik ma odkliknąć pierwszy albo go odrzucić.

Kiedy używać której drogi: rozmawiasz z użytkownikiem i masz dwa moduły → `intake_commit`, bo jedna wymiana zdań jest szybsza. Pracujesz bez niego (rozpoznanie zlecone przyciskiem, #75) albo pozycji jest tyle, że czytanie planu w czacie byłoby karą → `intake_propose`.

#### `intake_reject(item_id, note)` — **zrobione**
Odrzuca pozycję; `note` jest wymagane. Zdjęcie zostaje na dysku do ewentualnego powtórzenia.

---

## Opisy modułów — rozkład pinów (etap 13, ADR-034)

Opis modułu to osobny rekord (tabela `module_def`); części tylko na niego wskazują
(`part_module_def`), więc Nano z Botlandu i klon z Allegro mają jeden opis. Pola jak w ADR-034
pkt 2: `name`, `pins` (kolejność numeracji KiCada / DIP przeciwnie do zegara), `row_pitch`
(dziurki 2,54 mm; `null` = nie na płytkę stykową), `kicad_symbol`, `kicad_footprint`, `source`,
`status` (`draft` / `verified`), `verified_by`, `verified_at`, `notes`, `version` (rośnie przy
każdej zmianie). Każdy zapis trafia do historii z cofaniem. Zmiana pinów albo rozstawu robi ze
sprawdzonego opisu znowu `draft`.

**Narzędzia MCP**

| Narzędzie | Co robi |
|---|---|
| `module_def(part)` | Odczyt opisu po „#152”, „P507” albo nazwie: piny w dwóch kolumnach jak na module, rozstaw, KiCad, status; na końcu ten sam opis jako JSON. |
| `module_def_draft(part, name, pins, source, row_pitch?, notes?, …)` | Zapis opisu odczytanego z karty katalogowej jako `draft` i przypięcie do części. Opisu `verified` nie zmienia. Tylko dla zleceń `pinout`. |
| `take_jobs("pinout")` | Paczka zleceń „opis modułu” (model Sonnet na stanowisku; narzędzia: `part_details`, `module_def`, `module_def_draft`, `WebFetch`, `WebSearch`). |

**REST (dla `hlbb` i karty części)** — `{part}` = `152`, `%23152` albo `P507`:

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/parts/{part}/module-def` | Opis używany przez część, z `part_id`; 404, gdy go nie ma. Tego woła `hub("#152")`. |
| `PUT /api/hub/parts/{part}/module-def` | `{"module_def_id": 3}` — część używa tego opisu („tak samo jak #120”); `null` = bez opisu. |
| `GET /api/hub/parts/{part}/module-def/kicad?q=` | Kandydaci z bibliotek KiCada (po MPN i nazwie albo `q`), każdy z pinami i rozstawem; `exact` = jednoznaczne trafienie. |
| `POST /api/hub/parts/{part}/module-def/kicad` | `{"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"}` — wybrany symbol; opis od razu `verified`, wspólny z innymi częściami o tym samym symbolu. |
| `POST /api/hub/parts/{part}/module-def/describe` | `{"at": null}` = asystent teraz, `{"at": "2026-11-17T02:00:00+01:00"}` = o tej porze (`job.run_at`). Najpierw KiCad: jednoznaczne trafienie bierze od razu, bez zlecenia. |
| `GET /api/hub/parts/{part}/pins` | Wszystko dla sekcji „Piny” w karcie: opis, czy to moduł/układ scalony, zaplanowane zlecenia, stan bibliotek. |
| `GET /api/hub/module-defs`, `GET /api/hub/module-defs/{id}` | Lista opisów (z częściami) i jeden opis. |
| `POST /api/hub/module-defs`, `PATCH /api/hub/module-defs/{id}` | Nowy opis (opcjonalnie `part_id`) i zmiana pól. |
| `POST /api/hub/module-defs/{id}/verify` | „Sprawdzone”: `{"by": "Piotr", "note": "…"}`. |
| `DELETE /api/hub/module-def-jobs/{job_id}` | Odwołanie zaplanowanego opisu. |
| `GET /api/settings/kicad`, `POST /api/settings/kicad/install` | Stan bibliotek KiCada na serwerze huba i instalacja / odświeżenie w tle (`/data/kicad`, ok. 200 MB, archiwa `master` z gitlab.com/kicad/libraries). |

Przykład odpowiedzi `GET /api/hub/parts/152/module-def`:

```json
{"part_id": 152, "id": 4, "name": "Arduino Nano v3.x",
 "pins": ["D1/TX", "D0/RX", "RESET", "GND", "D2", "…", "VIN"], "row_pitch": 6,
 "kicad_symbol": "MCU_Module:Arduino_Nano_v3.x", "kicad_footprint": "Module:Arduino_Nano",
 "source": "kicad:MCU_Module:Arduino_Nano_v3.x", "status": "verified",
 "verified_by": "person (KiCad)", "verified_at": "2026-11-16T21:10:00+00:00",
 "notes": "", "version": 1, "parts": [152, 160]}
```

## Działy, narzędzia i rzeczy w rzeczach (etap 15, ADR-044)

| Narzędzie | Co robi |
|---|---|
| `workshop_tools()` | Lista tego, czym dysponuje warsztat: rzeczy z działów, w których „liczą się możliwości” (mierniki, oscyloskop, zasilacz…), z opisem, parametrami i miejscem. Agent woła je przed zaproponowaniem pomiaru albo sposobu montażu. |
| `tool_capabilities(part, text, replace?)` | Zapisuje, co potrafi narzędzie: zwykły tekst, jedna możliwość w linii. Domyślnie dopisuje brakujące linie; człowiek edytuje to samo pole na karcie (`PUT /api/hub/parts/{id}/capabilities`). |
| `mount_part(part, into, amount?)` | Montuje sztuki części w innej rzeczy (silnik w dronie). Bez `amount` idzie cały wpis stanu; z liczbą — tyle sztuk odłączonych od policzonego wpisu. |
| `unmount_part(part, out_of, amount?, location?)` | Wyjmuje zamontowane sztuki: do pudełka o podanym kodzie albo luzem. |
| `inside_note(part, text, amount?)` | Dopisuje linijką tekstu, co siedzi w rzeczy, bez zakładania karty. |

Zmiany w istniejących narzędziach:

- `list_categories()` grupuje kategorie działami i mówi, czy dział jest stanem dla projektów — wybór kategorii przy
  dodawaniu ze zdjęcia jest wyborem działu.
- `part_details()` pokazuje dział, przy stanie dopisek „zamontowane, nie wolne” oraz sekcję „W środku”.
- `inventory_digest()` liczy tylko wolne sztuki; zamontowane są w dopisku `[zamontowane, nie wolne: x4 w: …]`,
  rzecz z zawartością ma `[w środku N poz.]`, a narzędzia mają własną sekcję na końcu (same nazwy i miejsca).
- `check_bom()` pomija narzędzia i nie dolicza zamontowanych sztuk; pisze, gdzie siedzą, żeby człowiek zdecydował,
  czy je wyjąć.

Odpowiedniki dla ekranu (REST): `GET/POST /api/hub/sections`, `PATCH/DELETE /api/hub/sections/{id}`,
`PUT /api/hub/categories/{id}/section`, `GET /api/hub/capabilities`, `GET/POST /api/hub/parts/{id}/inside`,
`POST /api/hub/inside/stock/{id}/take-out`, `PATCH/DELETE /api/hub/inside/lines/{id}`,
`POST /api/hub/inside/lines/{id}/promote`.

## Zasady projektowania naszych narzędzi

1. **Narzędzia odpowiadają na pytania, nie odwzorowują tabel.** `check_bom` zamiast `select_from_parts`.
2. **Odczyty tanie i wyczerpujące.** Lepiej jeden zrzut stanu niż dwadzieścia zapytań.
3. **Zapisy zwracają podsumowanie zmiany.**
4. **Brak narzędzi kasujących.** Usuwanie części wyłącznie przez UI Part-DB. Agent może wyzerować stan, nie może usunąć rekordu.
5. **Operacje masowe potwierdzane.** Najpierw plan, potem `confirm=true`.

## Uwierzytelnianie w Part-DB — ustalone praktycznie

Sprawdzone na v2.15.0 (2026-08-14), przy tworzeniu 25 części przez REST.

**Part-DB ma trwałe tokeny API** — inaczej niż Binner, gdzie był wyłącznie JWT ważny 15 minut.

```
Authorization: Bearer tcp_<64 znaki>
Content-Type: application/ld+json
```

Encja `ApiToken` ma poziomy: `READ_ONLY` (1), `EDIT` (2), `ADMIN` (3), `FULL` (4).

Pułapki, na które trafiłem — nie odkrywaj ich ponownie:

1. **Uprawnienie `api.access_api` nie jest nadane domyślnie.** Bez niego token uwierzytelnia się, ale dostajesz **403** z komunikatem o wyrażeniu `is_granted("@api.access_api")`.
2. **`need_pw_change=1` przekierowuje wszystkie żądania**, także API, na ustawienia użytkownika — dostajesz 302 zamiast danych. Trzeba najpierw ustawić hasło.
3. **Hasła nie ustawiaj wpisując hash przez powłokę.** Prefiks bcrypta `$2y$13$` zostanie potraktowany jako zmienne i hash trafi obcięty. Używaj `partdb:users:set-password`.
4. **Wyszukiwanie u dostawców to `POST`, nie `GET`** — `/api/info_providers/search` z ciałem `{"keyword": "...", "providers": ["lcsc"]}`.
5. **Provider musi być włączony**, inaczej `/api/info_providers` zwraca pustą listę. Ustawienia siedzą w tabeli `settings_entry`.
6. Schemat API: `docker exec -u www-data partdb php bin/console api:openapi:export`.

## Konfiguracja klienta

Tak wygląda faktycznie działający wpis (`.mcp.json` w korzeniu repo):

```json
{
  "mcpServers": {
    "partdb": {
      "type": "http",
      "url": "https://partdb.example.com/mcp",
      "headers": { "Authorization": "Bearer ${PARTDB_MCP_TOKEN}" }
    },
    "bom": {
      "command": "uv",
      "args": ["run", "--directory", "/opt/hobbylab-hub",
               "python", "-m", "bom_agent.mcp_server"],
      "env": {
        "PARTDB_URL": "https://partdb.example.com",
        "PARTDB_API_TOKEN": "${PARTDB_MCP_TOKEN}"
      }
    }
  }
}
```

Dwie rzeczy, które łatwo zrobić źle:

- **`PARTDB_URL` to adres instancji, bez `/api`** — klient dokłada je sam, a przy adresie z `/api` konfiguracja jest odrzucana z komunikatem, zamiast po cichu pytać `/api/api/...`.
- **`bom` używa na razie tego samego tokenu READ_ONLY co `partdb`**, bo `inventory_digest` tylko czyta. Do zapisu (intake, `consume`) trzeba będzie osobnego tokenu poziomu `EDIT` — inaczej Part-DB odpowie **403**.

**OTWARTE (O-8):** czy scalić oba w jeden serwer pośredniczący. Decyzja po realnym użyciu, nie z góry.

## Podłączenie do Claude Code — zrobione

Konfiguracja projektowa w [`.mcp.json`](../.mcp.json) w korzeniu repo:

```json
{
  "mcpServers": {
    "partdb": {
      "type": "http",
      "url": "https://partdb.example.com/mcp",
      "headers": { "Authorization": "Bearer ${PARTDB_MCP_TOKEN}" }
    }
  }
}
```

**Token nie leży w repo.** `.mcp.json` używa podstawienia zmiennej środowiskowej, a sam token siedzi w `~/.bashrc` na `192.0.2.19`. Dzięki temu plik konfiguracji jest wersjonowany i nadaje się do współdzielenia, a sekret nie.

### Osobny token, tylko do odczytu

> **Nieaktualne od 2026-11-12 (ADR-024):** token `claude-code-mcp` ma poziom `EDIT`, `tools/list` zwraca 45 narzędzi, w tym zapis. Poniżej stan historyczny.

Do MCP utworzony jest **oddzielny token o poziomie `READ_ONLY`** (`claude-code-mcp`), nie ten z pełnymi prawami używany do zasilania bazy. Sprawdzone praktycznie:

| Operacja | Wynik |
|---|---|
| `initialize` na `/mcp` | 200, serwer Part-DB |
| `tools/list` | 21 narzędzi — **w dwóch stronach**, patrz pułapka niżej |
| `POST /api/categories` (próba zapisu) | **403 Access Denied** |

Dwa niezależne zabezpieczenia: przełącznik `MCP_READ_ONLY` po stronie serwera i poziom tokenu po stronie klienta. Agent czytający magazyn nie ma czym go zepsuć.

Zapis, gdy powstanie `bom-agent`, pójdzie osobnym tokenem o poziomie `EDIT` lub `FULL`.
