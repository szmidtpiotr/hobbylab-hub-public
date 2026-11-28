# Spis funkcji starego interfejsu i ich losu w nowym (hub2)

> **Ten plik jest wygenerowany automatycznie — nie edytuj go ręcznie.** Źródłem są katalogi `pwa/hub/` (stary interfejs, zamrożony) i `pwa/hub2/` (nowy) oraz plik wpisów ręcznych `docs/zgodnosc-hub2-celowe.json`. Odświeżenie: `uv run python scripts/parity_hub2.py --write-ledger`.

Do czego służy: po każdym etapie wdrożenia widać tu, czy w nowym interfejsie nie zginęła żadna funkcja starego. Każda pozycja ma jeden z trzech stanów: **bez zmian**, **zmieniona celowo** (z numerem propozycji) albo **usunięta celowo** (z powodem). Pozycja, która zniknęła bez wpisu, jest błędem i zatrzymuje test `tests/test_parity_hub2.py`.

Sumy (stary → nowy):

| Rodzaj | W starym | W nowym | Bez zmian | Zmienione celowo | Usunięte celowo | Nowe w hub2 |
| --- | --- | --- | --- | --- | --- | --- |
| Ekrany (adresy) | 36 | 39 | 35 | 1 | 0 | 3 |
| Okna | 78 | 71 | 57 | 4 | 17 | 11 |
| Czynności | 480 | 562 | 269 | 169 | 42 | 128 |
| Formularze | 74 | 78 | 63 | 9 | 2 | 6 |
| Teksty (klucze) | 2437 | 2983 | 2156 | 239 | 42 | 588 |
| **Razem** | 3105 | 3733 | 2580 | 422 | 103 | 736 |

## Jak zapisać celową zmianę

Gdy jakiś etap świadomie zmienia albo usuwa funkcję starego interfejsu, zapisz to tak:

1. Otwórz plik `docs/zgodnosc-hub2-celowe.json` (w repo `hobbylab-hub`).
2. Dopisz jeden wpis do listy `entries` — po jednym wpisie na każdą pozycję (czynność, okno, formularz, ekran albo klucz tekstu). Nazwę przepisz dokładnie z tabel poniżej.
3. Odśwież ten plik: `uv run python scripts/parity_hub2.py --write-ledger`.
4. Uruchom automat: `uv run python scripts/parity_hub2.py`. Ma napisać „Bez błędów”. Jeśli wypisze błąd, popraw wpis albo kod — nie omijaj sprawdzenia.
5. Zapisz oba pliki w jednym commicie: `docs/zgodnosc-hub2-celowe.json` i `docs/zgodnosc-hub2.md`.

Pola wpisu:

| Pole | Znaczenie |
| --- | --- |
| `type` | `route` (ekran), `sheet` (okno), `action` (czynność), `form` (formularz) albo `i18n` (klucz tekstu) |
| `name` | nazwa pozycji dokładnie tak, jak w tabelach poniżej; musi istnieć w starym interfejsie |
| `status` | `zmieniona celowo` albo `usunięta celowo` |
| `proposal` | numer propozycji z planu wdrożenia, np. `P3.2` (wymagany) |
| `reason` | jedno zdanie po polsku: dlaczego (wymagane) |
| `replaced_by` | tylko gdy pozycję przemianowano albo połączono z inną: nazwa nowej pozycji, która istnieje w hub2 |

Nazwy w przykładach są poglądowe; w prawdziwym wpisie użyj nazwy z tabel niżej.

Przykład 1 — czynność działa w hub2 inaczej, na polecenie (pozycja nadal istnieje, tylko się zmieniła):

```json
{"type": "action", "name": "cat-pick", "status": "zmieniona celowo", "proposal": "P3.2",
 "reason": "Wybór kategorii otwiera teraz listę zamiast okna."}
```

Przykład 2 — czynność przemianowano (`replaced_by` musi być nazwą, która istnieje w hub2):

```json
{"type": "action", "name": "find-clear", "status": "zmieniona celowo", "proposal": "P1.4",
 "reason": "Przycisk „Wyczyść” połączono z przyciskiem „Resetuj filtry”.", "replaced_by": "find-reset"}
```

Przykład 3 — okno usunięto, bo nie jest już potrzebne:

```json
{"type": "sheet", "name": "approve-all", "status": "usunięta celowo", "proposal": "P4.1",
 "reason": "Zatwierdzanie zbiorcze zastąpiono jednym przyciskiem bez okna potwierdzenia."}
```

Wpis, który nie pasuje do stanu kodu (pozycji nie ma w starym interfejsie, status „usunięta” przy pozycji, która nadal jest w hub2, brak numeru propozycji albo powodu, nieznany status), automat zgłasza jako błąd.

## Spis według ekranów

| Ekran | Ekrany | Okna | Czynności | Formularze | Klucze tekstów |
| --- | --- | --- | --- | --- | --- |
| Szukaj części | 1 | 0 | 14 | 0 | 61 |
| Karta części | 1 | 16 | 54 | 10 | 197 |
| Sztuki | 1 | 6 | 14 | 3 | 86 |
| Etykiety | 0 | 1 | 2 | 1 | 21 |
| Pudełka | 3 | 9 | 51 | 2 | 165 |
| Do dodania | 3 | 14 | 92 | 12 | 402 |
| Odzysk | 1 | 1 | 21 | 2 | 55 |
| Projekty | 5 | 17 | 50 | 13 | 280 |
| Kamera stołu | 6 | 8 | 89 | 8 | 398 |
| Tester układów | 1 | 0 | 20 | 0 | 6 |
| Tester akumulatorów | 1 | 3 | 14 | 5 | 153 |
| Ustawienia | 10 | 1 | 48 | 18 | 398 |
| Powłoka (menu, pasek, wspólne) | 3 | 2 | 11 | 0 | 57 |
| Tylko w plikach tłumaczeń (bez użycia w kodzie) | 0 | 0 | 0 | 0 | 99 |

### Szukaj części

Pliki: `find.js`, `hub.js`.

**Ekrany (adresy)** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `find` | `hub.js:221` | bez zmian | adres #/find |

**Czynności** (14)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `cat` | `find.js:465` | bez zmian |  |
| `cat-all` | `find.js:479` | bez zmian |  |
| `cat-fold` | `find.js:473` | bez zmian |  |
| `cat-pick` | `find.js:466` | bez zmian |  |
| `find-filters` | `find.js:480` | bez zmian |  |
| `find-queued` | `find.js:461` | bez zmian |  |
| `find-reset` | `find.js:481` | bez zmian |  |
| `find-sec` | `find.js:464` | bez zmian |  |
| `find-tab` | `find.js:482` | zmieniona celowo (P3.12) | Szukaj: przycisk „Drzewo” w panelu bocznym usunięty jako dubel zakładki „Kategorie”; tytuł karty „Kategorie ›” prowadzi do tej samej zakładki (find-tab cats). |
| `find-take` | `find.js:486` | bez zmian |  |
| `list` | `find.js:484` | bez zmian |  |
| `more` | `find.js:485` | bez zmian |  |
| `mount` | `find.js:462` | bez zmian |  |
| `pkg-clear` | `find.js:483` | zmieniona celowo (P3.12) | Szukaj: „{obudowa} ×” to chip filtra (jak na telefonie) zamiast przycisku; ta sama akcja. |

**Teksty (klucze)**: 61 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `boxes.loose_hint` | `find.js:337` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `empty.type` | `find.js:457` | zmieniona celowo (P3.15) | „albo wpisz kilka części” → „Wpisz ręcznie” (ta sama nazwa co na ekranie Dodaj). |
| `find.open` | `find.js:446` | zmieniona celowo (P3.12) | Szukaj, „Masz to”: przycisk „Otwórz” usunięty jako dubel — kartę otwiera nazwa części (ze strzałką) i miniatura. |
| `find.tree_open` | `find.js:410` | zmieniona celowo (P3.12) | Szukaj, panel boczny: przycisk „Drzewo” usunięty jako dubel zakładki „Kategorie”; tytuł karty „Kategorie ›” prowadzi do niej. |

### Karta części

Pliki: `card.js`, `hub.js`, `inside.js`, `pins.js`, `review.js`.

**Ekrany (adresy)** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `part` | `hub.js:191` | bez zmian | adres #/part/<nr> |

**Okna** (16)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `delete-part` | `card.js:619` | bez zmian |  |
| `fields` | `card.js:575` | bez zmian |  |
| `merge-confirm` | `card.js:605` | bez zmian |  |
| `merge-part` | `card.js:596` | usunięta celowo (Karta części, „Ta sama część”: krok 1 to wspólne okno „Wskaż część” (choose-part); puste pole dalej pokazuje podobne części, a „Wstecz” z potwierdzenia wraca do okna z zachowanym tekstem.) | propozycja P4.3 |
| `part-cat` | `card.js:566` | usunięta celowo (Karta części: okno z listą kategorii zastąpiło wspólne okno „Kategoria” (choose-cat) z polem szukania, żetonami działów, liczbą części przy kategorii i „Nowa kategoria…”; dotknięcie wiersza zapisuje jak dotąd.) | propozycja P4.4 |
| `part-peek` | `card.js:564` | bez zmian |  |
| `part-photo-src` | `card.js:556` | usunięta celowo (Okno „Skąd zdjęcie części?” zastąpiło wspólne okno wyboru zdjęcia (choose-photo) z tym samym nagłówkiem: te same źródła plus osobny wiersz dla każdej kamery stołu i „Ze zdjęć stołu”; zapis zdjęcia bez zmian.) | propozycja P4.1 |
| `part-photos` | `card.js:563` | bez zmian |  |
| `inside-add` | `inside.js:105` | bez zmian |  |
| `inside-amount` | `inside.js:116` | bez zmian |  |
| `inside-into` | `inside.js:130` | usunięta celowo (Karta części, „Zamontuj w…”: wspólne okno „Wskaż część” (choose-part) zamiast osobnego okna z własnym polem szukania; zapis bez zmian.) | propozycja P4.3 |
| `inside-out` | `inside.js:135` | bez zmian |  |
| `inside-promote` | `inside.js:143` | bez zmian |  |
| `pins-plan` | `pins.js:141` | bez zmian |  |
| `pins-share` | `pins.js:146` | bez zmian |  |
| `review-note` | `review.js:116` | bez zmian |  |

**Czynności** (54)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `ast-datasheet-one` | `card.js:703` | zmieniona celowo (P3.13) | Karta części: przycisk „Zleć asystentowi” w sekcji „Datasheet i sklepy” zastąpiła kontrolka „Asystent”: znaczek czatu „Znajdź datasheet” albo ta sama czynność w menu zapasowym; w pustej sekcji zostaje link „Poproś Asystenta”, który tylko otwiera tę kontrolkę. (zastąpiona przez: assistant) |
| `card-cat-pick` | `card.js:770` | zmieniona celowo (P4.4) | Przycisk kategorii na karcie otwiera wspólne okno „Kategoria” zamiast osobnego okna z listą. |
| `cat-set` | `card.js:771` | usunięta celowo (Zmiana kategorii na karcie to dotknięcie wiersza wspólnego okna „Kategoria”; to samo żądanie zapisu, ten sam krok „zapytaj o pudełko”, a dymek ma teraz „Cofnij”.) | propozycja P4.4 |
| `checked` | `card.js:724` | bez zmian |  |
| `copy-link` | `card.js:802` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `copy-text` | `card.js:676` | bez zmian |  |
| `delete-ask` | `card.js:778` | zmieniona celowo (P3.11) | Karta części: przycisk z dolnego rzędu przeszedł do menu „⋯ Więcej: część” (nagłówek karty); czynność i jej obsługa są te same. Pozycja stoi ostatnia, pod kreską, czerwona; otwiera to samo okno z przepisaniem nazwy części, samo nic nie usuwa. |
| `fields` | `card.js:769` | zmieniona celowo (P3.10) | Karta części: „Edytuj pola” to cichy przycisk „Edytuj” w pasku przy tytule (dawny dolny rząd czynności zniknął). |
| `low` | `card.js:719` | zmieniona celowo (P3.10) | Karta części: „Kończy się” to cichy przełącznik z aria-pressed, zawsze z tym samym napisem, w rzędzie edycji ilości. |
| `merge-go` | `card.js:783` | bez zmian |  |
| `merge-open` | `card.js:779` | zmieniona celowo (P3.5) | Przycisk „Wybierz inną” w oknie potwierdzenia scalenia stał się wspólnym przyciskiem „Wstecz” w lewym górnym rogu okna i nadal wraca do wyboru drugiej części; przy niezapisanych zmianach pyta „Odrzucić zmiany?”. P4.3: otwiera wspólne okno „Wskaż część” (choose-part) zamiast osobnego okna. |
| `merge-pick` | `card.js:780` | usunięta celowo (Wybór części do scalenia to dotknięcie wiersza wspólnego okna „Wskaż część”; otwiera to samo potwierdzenie.) | propozycja P4.3 |
| `merge-swap` | `card.js:782` | bez zmian |  |
| `move-box` | `card.js:744` | zmieniona celowo (P4.5) | Karta części: „Przenieś” i „Wyjmij” z dwóch przycisków są scalone w jedną kontrolkę miejsca „Zmień miejsce…”; „Przenieś do innego…” jest jej pierwszą pozycją i otwiera ten sam wybór pudełka. Od P4.5 otwiera wspólne okno „Gdzie położyć?” (choose-place): na górze inne miejsca części i propozycja asystenta, wiersz „Wyjmij z pudełka” = wyjęcie z pudełka (jak unbox); z dymka odpowiedzi asystenta (dawne part-move-suggested) z rozwiniętym proponowanym pudełkiem. |
| `params-fold` | `card.js:710` | zmieniona celowo (P3.10) | Karta części: nagłówek sekcji to jeden przycisk zwijania (strzałka, tytuł, ewentualny znacznik stanu) rysowany wspólną funkcją; czynność ta sama. |
| `part-move-suggested` | `card.js:728` | usunięta celowo (Dymek odpowiedzi asystenta: „Przenieś” woła teraz move-box („skąd:dokąd”) — okno miejsca z rozwiniętym proponowanym pudełkiem albo od razu przeniesienie (ten sam zapis).) | propozycja P4.5 |
| `part-peek` | `card.js:698` | zmieniona celowo (P3.4) | Dotknięcie nazwy części otwiera pełną kartę, a reszta wiersza okno podglądu (Szukaj, pudełko, tryb Sortuj, w tym pudełku, lista Dodane, kroki montażu, projekt, Odzysk, Historia, Seria); w otwartym oknie i na stronie karty dotknięcie wiersza nic nie robi. |
| `part-photo-bench` | `card.js:693` | usunięta celowo („Kamera stołu” przy zdjęciu części to teraz wiersz kamery we wspólnym oknie wyboru zdjęcia; wizjer otwiera się od razu, bez osobnego okna wyboru kamery.) | propozycja P4.1 |
| `part-photo-device` | `card.js:694` | usunięta celowo („Aparat tego urządzenia” przy zdjęciu części to teraz wiersz wspólnego okna wyboru zdjęcia; zdjęcie idzie tym samym zapisem co wcześniej.) | propozycja P4.1 |
| `part-photo-src` | `card.js:692` | zmieniona celowo (P4.1) | Karta części: „Dodaj zdjęcie” to okrągła ikona aparatu na zdjęciu (P3.14; bez zdjęcia duże przerywane pole), a od etapu 4 otwiera wspólne okno wyboru zdjęcia (każda kamera stołu osobnym wierszem, „Ze zdjęć stołu”, aparat, plik) zamiast własnego okna karty; zapis zdjęcia części bez zmian. |
| `part-photos` | `card.js:709` | bez zmian |  |
| `part-suggest` | `card.js:727` | zmieniona celowo (P3.13) | Karta części: ikonę „?” przy kodzie pudełka oraz przyciski „Zapytaj ponownie”, „Zapytaj asystenta o pudełko” i „Czy to nadal dobre pudełko?” zastąpiła kontrolka „Asystent”: znaczek czatu „Dobierz pudełko” albo ta sama czynność w menu zapasowym (to samo pytanie przez API, ten sam dymek z „Przenieś”). (zastąpiona przez: assistant) |
| `peek-full` | `card.js:699` | bez zmian |  |
| `photo` | `card.js:708` | bez zmian |  |
| `photo-del` | `card.js:754` | zmieniona celowo (P3.14) | Karta części i galeria: „Usuń zdjęcie” to ikona kosza na zdjęciu; działa od razu, z dymkiem „Cofnij”, jak dotąd. |
| `photo-main` | `card.js:750` | zmieniona celowo (P3.14) | Karta części i galeria: „Ustaw jako główne” to ikona gwiazdki na zdjęciu (tylko dla własnego zdjęcia, które nie jest główne). |
| `put-box` | `card.js:725` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place) (na górze miejsca, gdzie część już leży, i propozycja asystenta); z numerem pudełka — to pudełko rozwinięte albo od razu włożone. Zapis bez zmian, „Cofnij” w dymku. |
| `put-suggested` | `card.js:736` | usunięta celowo (Karta części: „Włóż do KOD” z propozycji asystenta woła teraz put-box z numerem pudełka — okno miejsca z rozwiniętą siatką tego pudełka, a pudełko bez przegródek od razu wkłada (ten sam zapis).) | propozycja P4.5 |
| `q-kind` | `card.js:711` | usunięta celowo (Rodzaj ilości na karcie części („Dokładna / Około / Jest”) to radio wspólnej kontrolki ilości (qty.js) — zmiana rodzaju nie przerysowuje karty i nie potrzebuje czynności.) | propozycja P5.2 |
| `q-save` | `card.js:712` | usunięta celowo („Zapisz” ilości na karcie to przycisk formularza `card-qty` (także Enter w polu liczby), nie czynność — wysyła to samo żądanie POST …/quantity co dotąd.) | propozycja P5.2 |
| `rate-again` | `card.js:761` | zmieniona celowo (P3.13) | Karta części: ikonę „?” („Oceń ponownie” / „Zleć ocenę”) w sekcji „Przydatność” zastąpiła kontrolka „Asystent”: znaczek czatu „Oceń ponownie” / „Oceń przydatność” albo ta sama czynność w menu zapasowym, gdy czat nie działa; przy braku oceny w sekcji jest link „Poproś Asystenta”. (zastąpiona przez: assistant) |
| `share-part` | `card.js:796` | zmieniona celowo (P3.11) | Karta części: przycisk z dolnego rzędu przeszedł do menu „⋯ Więcej: część” (nagłówek karty); czynność i jej obsługa są te same. Pozycja pojawia się tylko tam, gdzie przeglądarka umie udostępniać. |
| `side-fold` | `card.js:235` | zmieniona celowo (P3.10) | Karta części: nagłówek sekcji to jeden przycisk zwijania (strzałka, tytuł, ewentualny znacznik stanu) rysowany wspólną funkcją; czynność ta sama. Uchwyt przeciągania i strzałki „Wyżej/Niżej” są tylko w trybie „Ułóż sekcje”. |
| `take` | `card.js:718` | bez zmian |  |
| `unbox` | `card.js:745` | zmieniona celowo (P3.12) | Karta części: „Wyjmij” przeszło do menu kontrolki miejsca „Zmień miejsce…” jako „Wyjmij z pudełka”; działa od razu i pokazuje dymek „Cofnij”, jak dotąd. |
| `inside-add` | `inside.js:204` | zmieniona celowo (P4.3) | Okno „Zawartość” zostaje (ma też formularz linii tekstu), ale część wyszukuje się wspólnym wyszukiwaniem osadzonym w nim. |
| `inside-into` | `inside.js:205` | zmieniona celowo (P3.11) | Karta części: przycisk z dolnego rzędu przeszedł do menu „⋯ Więcej: część” (nagłówek karty); czynność i jej obsługa są te same. „Zamontuj w…” stoi w menu „⋯”, nie przy miejscu części. P4.3: otwiera wspólne okno „Wskaż część” (choose-part) zamiast osobnego okna. |
| `inside-into-pick` | `inside.js:215` | usunięta celowo (Wybór rzeczy, w której część ma być zamontowana, to dotknięcie wiersza wspólnego okna „Wskaż część”.) | propozycja P4.3 |
| `inside-line-del` | `inside.js:231` | bez zmian |  |
| `inside-out` | `inside.js:221` | bez zmian |  |
| `inside-pick` | `inside.js:207` | usunięta celowo (Wybór części do włożenia w rzecz to dotknięcie wiersza wspólnego wyszukiwania (osadzonego w oknie „Zawartość”); dalej ten sam krok „ile sztuk” albo od razu zapis.) | propozycja P4.3 |
| `inside-promote` | `inside.js:227` | bez zmian |  |
| `kicad-install` | `pins.js:212` | bez zmian |  |
| `pins-cancel` | `pins.js:208` | zmieniona celowo (P3.1) | Odwołanie zaplanowanego zlecenia wymaga drugiego stuknięcia. Od P3.13 przycisk nazywa się „Odwołaj” (common.call_off), bo „Anuluj” zostaje tylko w stopce formularza. |
| `pins-describe` | `pins.js:190` | zmieniona celowo (P3.13) | Karta części: przycisk „Opisz z asystentem” w sekcji „Piny” zastąpiła kontrolka „Asystent”: znaczek czatu „Opisz piny” albo ta sama czynność w menu zapasowym; przy braku opisu w sekcji jest link „Poproś Asystenta”. „Opisz później…” zostaje w sekcji. (zastąpiona przez: assistant) |
| `pins-kicad` | `pins.js:178` | bez zmian |  |
| `pins-plan` | `pins.js:197` | zmieniona celowo (P3.11) | Karta części, sekcja „Piny”: „Opisz później…” jest w menu „⋯ Więcej: piny” (planowanie terminu, działa bez czatu). |
| `pins-share` | `pins.js:198` | bez zmian |  |
| `pins-take` | `pins.js:182` | bez zmian |  |
| `pins-unlink` | `pins.js:204` | zmieniona celowo (P3.1) | Odłączenie opisu wyprowadzeń wymaga drugiego stuknięcia. |
| `pins-verify` | `pins.js:186` | bez zmian |  |
| `ai-note-fold` | `review.js:147` | zmieniona celowo (P3.10) | Karta części: nagłówek sekcji to jeden przycisk zwijania (strzałka, tytuł, ewentualny znacznik stanu) rysowany wspólną funkcją; czynność ta sama. Zamiast <details> — zwinięte domyślnie jak dotąd. |
| `review-cancel` | `review.js:148` | zmieniona celowo (P3.1) | Odwołanie analizy wymaga drugiego stuknięcia; uzbrojenie przeżywa odświeżanie karty co 3 s. Od P3.13 przycisk nazywa się „Odwołaj” (common.call_off), bo „Anuluj” zostaje tylko w stopce formularza. |
| `review-note` | `review.js:146` | zmieniona celowo (P3.13) | Karta części: przycisk „Napisz notatkę i przeanalizuj ponownie” / „Nowa notatka i ponowna analiza” w sekcji „Uwagi” zastąpiła jedna kontrolka „Asystent” w nagłówku karty; gdy czat działa, to znaczek „Przeanalizuj z notatką” (notatka w polu czatu, karta „Zrób / Nie”, ten sam serwerowy zapis), a gdy nie działa — pozycja „Przeanalizuj z notatką…” w menu zapasowym, która otwiera to samo okno notatki. (zastąpiona przez: assistant) |

**Formularze** (10)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `caps` | `card.js:658` | bez zmian |  |
| `delete-part` | `card.js:663` | bez zmian |  |
| `fields` | `card.js:635` | zmieniona celowo (P4.4) | „Edytuj pola”: lista rozwijana kategorii zastąpiona polem z nazwą i cichym „Zmień”, które otwiera wspólne okno „Kategoria”; wpisane wartości formularza przeżywają wybór, a formularz wysyła to samo co dotąd. |
| `inside-line` | `inside.js:179` | bez zmian |  |
| `inside-mount` | `inside.js:184` | bez zmian |  |
| `inside-out` | `inside.js:188` | bez zmian |  |
| `inside-promote` | `inside.js:196` | zmieniona celowo (P4.4) | „Dodaj kartę” w zawartości rzeczy: lista rozwijana kategorii zastąpiona polem z cichym „Zmień” (wspólne okno „Kategoria”, domyślnie kategoria rzeczy); bez kategorii formularz odmawia wysłania i mówi dlaczego. |
| `pins-plan` | `pins.js:160` | bez zmian |  |
| `pins-share` | `pins.js:169` | bez zmian |  |
| `review-note` | `review.js:131` | bez zmian |  |

**Teksty (klucze)**: 197 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `ai_note.title` | `card.js:586` | zmieniona celowo (P3.2) | Nazwy: pole uwag części nazywa się „Uwagi” wszędzie (reguła 5). |
| `ast.datasheet_one` | `card.js:410` | zmieniona celowo (P3.13) | Napis „Zleć asystentowi” przy datasheecie zastąpił znaczek „Znajdź datasheet” kontrolki „Asystent” (napis mówi teraz, co asystent zrobi). (zastąpiona przez: chat.job.datasheet) |
| `card.back` | `card.js:450` | zmieniona celowo (P3.5) | Link powrotu na stronach ma jedno wspólne słowo „Wróć”. (zastąpiona przez: common.back_page) |
| `card.lot_loose` | `card.js:587` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `card.low_off` | `card.js:113` | zmieniona celowo (P3.10) | Przełącznik „Kończy się” ma zawsze ten sam napis, a stan mówi aria-pressed; napis „Już się nie kończy” nie jest używany. |
| `card.measure` | `card.js:463` | zmieniona celowo (P3.15) | Napis w menu „⋯” karty: „Zmierz testerem…” (wielokropek, bo otwiera okno); znaczek ⚡ zdjęty. |
| `card.merge_back` | `card.js:615` | zmieniona celowo (P3.5) | Cofnięcie w oknie scalenia ma wspólne słowo „Wstecz” zamiast „Wybierz inną”. (zastąpiona przez: common.back) |
| `card.move` | `card.js:165` | zmieniona celowo (P3.12) | „Przenieś” jako osobny przycisk karty scalone w kontrolkę „Zmień miejsce…” (pozycja „Przenieś do innego…”). |
| `card.photo_removed` | `card.js:759` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `card.put_in_box` | `card.js:153` | zmieniona celowo (P3.15) | Kontrolka miejsca: „Włóż do pudełka…” (wielokropek, bo od razu otwiera wybór pudełka). |
| `card.rate` | `card.js:420` | zmieniona celowo (P3.13) | Podpowiedź ikony „Zleć ocenę” zastąpił znaczek „Oceń przydatność” kontrolki „Asystent”. (zastąpiona przez: chat.job.rate) |
| `card.rate_again` | `card.js:420` | zmieniona celowo (P3.13) | Podpowiedź ikony „Oceń ponownie” przeszła na znaczek „Oceń ponownie” kontrolki „Asystent”. (zastąpiona przez: chat.job.rate_again) |
| `card.sug` | `card.js:306` | usunięta celowo (Nagłówek „Asystent proponuje” bloku propozycji na karcie części — blok to wspólna karta miejsca z plakietką „Propozycja asystenta”.) | propozycja P4.5 |
| `card.sug_again` | `card.js:299` | zmieniona celowo (P3.15) | Odzysk: „Zapytaj ponownie” zastąpiło „Dobierz pudełko” (chat.job.box). |
| `card.sug_ask` | `card.js:299` | zmieniona celowo (P3.13) | Napis „Zapytaj asystenta o pudełko” zastąpił znaczek „Dobierz pudełko” kontrolki „Asystent”. (zastąpiona przez: chat.job.box) |
| `card.sug_check` | `card.js:152` | zmieniona celowo (P3.13) | Napis i podpowiedź „Czy to nadal dobre pudełko? Zapytaj asystenta” zastąpił znaczek „Dobierz pudełko” kontrolki „Asystent”. (zastąpiona przez: chat.job.box) |
| `card.sug_create` | `card.js:303` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `card.sug_move` | `card.js:827` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `card.sug_put` | `card.js:305` | usunięta celowo („Włóż do KOD” propozycji na karcie części to „Tu” wspólnej karty miejsca.) | propozycja P4.5 |
| `card.take_out` | `card.js:166` | zmieniona celowo (P3.12) | „Wyjmij” jako osobny przycisk karty scalone w kontrolkę „Zmień miejsce…” (pozycja „Wyjmij z pudełka”). |
| `card.unbox` | `card.js:166` | zmieniona celowo (P3.12) | Podpowiedź przycisku „Wyjmij” zbędna: pozycja menu „Wyjmij z pudełka” ma pełny napis. |
| `card.unboxed` | `card.js:748` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `inside.add` | `card.js:437` | zmieniona celowo (P3.15) | Przycisk w sekcji „W środku” ma teraz napis „Dodaj do środka…” (menu.inside_add). |
| `inside.line_remove` | `inside.js:46` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `inside.line_removed` | `inside.js:233` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `inside.out_box` | `inside.js:141` | zmieniona celowo (P3.15) | „Do pudełka…” → „Włóż do pudełka…” (jak na karcie części). |
| `inside.out_hint` | `inside.js:138` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `inside.out_loose` | `inside.js:140` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `inside.promote` | `inside.js:45` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `inside.promote_go` | `inside.js:157` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `inside.take_out` | `card.js:167` | zmieniona celowo (P3.15) | Przycisk w wierszu i przy miejscu to „Wyjmij…” (card.place_take_out). |
| `inside.taken` | `inside.js:173` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `pins.describe_now` | `pins.js:95` | zmieniona celowo (P3.13) | Napis „Opisz z asystentem” zastąpił znaczek „Opisz piny” kontrolki „Asystent”. (zastąpiona przez: chat.job.pins) |
| `pins.same_as` | `pins.js:97` | zmieniona celowo (P3.15) | Napis skrócony do „Jak w innej części…”. |
| `pins.unlink` | `pins.js:98` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `review.again` | `review.js:108` | zmieniona celowo (P3.13) | Napis „Nowa notatka i ponowna analiza” zastąpił znaczek „Przeanalizuj z notatką” kontrolki „Asystent”. (zastąpiona przez: chat.job.review) |
| `review.ask` | `review.js:108` | zmieniona celowo (P3.13) | Napis przycisku analizy z notatką zastąpił znaczek „Przeanalizuj z notatką” kontrolki „Asystent” (w menu zapasowym „Przeanalizuj z notatką…”). (zastąpiona przez: chat.job.review) |
| `unit.track` | `card.js:465` | zmieniona celowo (P3.11) | Przycisk „Śledź sztuki” na karcie nie istnieje (martwy kod usunięty). |

### Sztuki

Pliki: `hub.js`, `units.js`.

**Ekrany (adresy)** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `unit` | `hub.js:193` | bez zmian | adres #/unit/<kod> |

**Okna** (6)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `unit-add-many` | `units.js:290` | usunięta celowo (Okno „Dodaj kilka” scalone z oknem „Dodaj sztuki…” (unit-new, liczba 2).) | propozycja P3.12 |
| `unit-delete` | `units.js:287` | usunięta celowo (Usunięcie sztuki jest zapisane w Historii, więc działa od razu z dymkiem „Cofnij” zamiast okna z pytaniem.) | propozycja P3.1 |
| `unit-edit` | `units.js:297` | bez zmian |  |
| `unit-label` | `units.js:308` | usunięta celowo (Etykieta sztuki otwiera się w tym samym oknie co etykieta części i pudełka.) | propozycja P3.6 |
| `unit-m-delete` | `units.js:284` | usunięta celowo (Usunięcie pomiaru jest zapisane w Historii, więc działa od razu z dymkiem „Cofnij” zamiast okna z pytaniem.) | propozycja P3.1 |
| `unit-new` | `units.js:263` | bez zmian |  |

**Czynności** (14)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `unit-add-all` | `units.js:414` | bez zmian |  |
| `unit-add-many` | `units.js:412` | zmieniona celowo (P3.12) | Karta części: „Dodaj kilka” i „Dodaj sztukę” to jeden przycisk „Dodaj sztuki…”; czynność otwiera to samo okno z liczbą 2. |
| `unit-add-one` | `units.js:409` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `unit-delete` | `units.js:396` | zmieniona celowo (P3.1) | Usunięcie sztuki działa od razu i pokazuje dymek „Cofnij”. |
| `unit-delete-yes` | `units.js:397` | usunięta celowo (Przycisk potwierdzenia z okna zniknął razem z oknem; sztuka znika od razu, a „Cofnij” w dymku ją przywraca.) | propozycja P3.1 |
| `unit-edit` | `units.js:419` | bez zmian |  |
| `unit-label` | `units.js:420` | zmieniona celowo (P3.6) | Przycisk „Etykieta” na stronie sztuki otwiera wspólne okno etykiety zamiast osobnego okna. |
| `unit-label-print` | `units.js:422` | usunięta celowo (Drukowanie etykiety sztuki robi przycisk „Drukuj” we wspólnym oknie etykiety.) | propozycja P3.6 |
| `unit-label-tpl` | `units.js:421` | usunięta celowo (Wybór rozmiaru etykiety sztuki jest teraz listą w wspólnym oknie etykiety.) | propozycja P3.6 |
| `unit-m-delete` | `units.js:387` | zmieniona celowo (P3.1) | Usunięcie pomiaru działa od razu i pokazuje dymek „Cofnij”. |
| `unit-m-delete-yes` | `units.js:388` | usunięta celowo (Przycisk potwierdzenia z okna zniknął razem z oknem; pomiar znika od razu, a „Cofnij” w dymku go przywraca.) | propozycja P3.1 |
| `unit-new` | `units.js:408` | bez zmian |  |
| `unit-status` | `units.js:418` | bez zmian |  |
| `unit-track` | `units.js:407` | zmieniona celowo (P3.11) | Karta części: przycisk „Śledź sztuki” nigdy nie był pokazywany (canTrack zawsze fałsz), więc jego wywołanie usunięto z dolnego rzędu; sekcja „Sztuki” jest na każdej karcie. |

**Formularze** (3)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `unit-add-many` | `units.js:354` | usunięta celowo (Jedno okno „Dodaj sztuki…” (formularz unit-new) ma pole „Ile”, „Skąd”, stan, własne numery i uwagę; jedno żądanie jak dawniej.) | propozycja P3.12 |
| `unit-edit` | `units.js:363` | bez zmian |  |
| `unit-new` | `units.js:343` | bez zmian |  |

**Teksty (klucze)**: 86 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `unit.add_many` | `units.js:101` | zmieniona celowo (P3.12) | Scalone z „Dodaj sztukę” w „Dodaj sztuki…” (unit.add_units). |
| `unit.add_one` | `units.js:100` | zmieniona celowo (P3.12) | Scalone z „Dodaj kilka” w „Dodaj sztuki…” (unit.add_units). |
| `unit.delete_sure` | `units.js:287` | zmieniona celowo (P3.1) | Okno usunięcia sztuki zniknęło; sztukę przywraca „Cofnij”; klucz zostaje w plikach tekstów, ale nie jest już używany. |
| `unit.how_many` | `units.js:292` | zmieniona celowo (P3.12) | Pole „Ile” w oknie „Dodaj sztuki…” używa unit.how_many_new. |
| `unit.loose` | `units.js:194` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `unit.m_delete_sure` | `units.js:284` | zmieniona celowo (P3.1) | Okno usunięcia pomiaru zniknęło; pomiar przywraca „Cofnij”; klucz zostaje w plikach tekstów, ale nie jest już używany. |
| `unit.new_title` | `units.js:270` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `unit.tpl.*` | `units.js:311` | usunięta celowo (Rozmiar etykiety sztuki wybiera się teraz z listy wspólnego okna etykiety.) | propozycja P3.6 |
| `unit.tpl.bag` | `units.js:311` | zmieniona celowo (P3.6) | Rozmiar etykiety sztuki wybiera się teraz z listy wspólnego okna etykiety. (zastąpiona przez: label.tpl.bag) |
| `unit.tpl.strip` | `units.js:311` | zmieniona celowo (P3.6) | Rozmiar etykiety sztuki wybiera się teraz z listy wspólnego okna etykiety. (zastąpiona przez: label.tpl.strip) |

### Etykiety

Pliki: `labels.js`.

**Okna** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `label` | `labels.js:103` | bez zmian |  |

**Czynności** (2)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `label-open` | `labels.js:185` | zmieniona celowo (P3.6) | Przycisk „Etykieta” bierze numer części z przycisku, a nie tylko z otwartej karty. (P3.15) Na karcie części „Etykieta…” stoi w menu „⋯ Więcej: część”; okno etykiety to samo. |
| `label-open-box` | `labels.js:187` | zmieniona celowo (P3.11) | Strona pudełka: „Etykieta…” przeszła do menu „⋯ Więcej: pudełko”; czynność i okno te same. |

**Formularze** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `label` | `labels.js:137` | zmieniona celowo (P3.6) | Formularz etykiety obsługuje teraz także sztuki (rozmiar, podgląd, drukowanie). |

**Teksty (klucze)**: 21 kluczy użytych w tym ekranie.

Wszystkie bez zmian.

### Pudełka

Pliki: `boxes.js`, `boxwizard.js`, `hub.js`.

**Ekrany (adresy)** (3)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `box` | `hub.js:195` | bez zmian | adres #/box/<nr> |
| `boxes` | `hub.js:196` | bez zmian | adres #/boxes |
| `sort` | `hub.js:197` | bez zmian | adres #/sort |

**Okna** (9)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `bag-label-ask` | `boxes.js:923` | bez zmian |  |
| `box-find` | `boxes.js:905` | usunięta celowo (Strona pudełka: okno „Włóż część do pudełka” zastąpiło wspólne okno „Wskaż część” (choose-part) z tym samym nagłówkiem i napisem „Włóż do {kod}”; część, która już tam leży, to wyszarzony wiersz „już tu leży”; jedna wspólna funkcja szukania.) | propozycja P4.3 |
| `box-name` | `boxes.js:990` | zmieniona celowo (P4.6) | Okno służy już tylko do zmiany nazwy pudełka; nowe pudełko powstaje wyłącznie w kreatorze. |
| `box-photo-src` | `boxes.js:952` | usunięta celowo (Okno „Skąd zdjęcie pudełka?” zastąpiło wspólne okno wyboru zdjęcia (choose-photo): te same źródła plus osobny wiersz dla każdej kamery stołu i „Ze zdjęć stołu”; zapis zdjęcia pudełka bez zmian, a otwarte z okna szybkiej edycji pudełka wraca do niego.) | propozycja P4.1 |
| `box-pick` | `boxes.js:959` | zmieniona celowo (P4.5) | Okno listy pudełek zastąpiło jedno wspólne okno „Gdzie położyć?” (choose-place): wiersze „Proponowane” (kolejno: tu już leży, wybrane, jak ostatnio, asystent, nowe pudełko), szukanie z cichym „Dodaj pudełko”, wiersz „bez pudełka”, „Ostatnio używane” i „Wszystkie pudełka”; pudełko z przegródkami rozwija siatkę w tym samym oknie. (zastąpiona przez: choose-place) |
| `box-quick` | `boxes.js:933` | bez zmian |  |
| `cell-pick` | `boxes.js:928` | usunięta celowo (Osobne okno „Do której przegródki?” zniknęło: siatka przegródek rozwija się pod wierszem pudełka we wspólnym oknie „Gdzie położyć?” (choose-place) (pierwsza wolna obwiedziona, ciche „Zmień układ…” i — gdzie trzeba — „Całe pudełko”). Odstępstwo od ADR-038 pkt 10, do nowego ADR.) | propozycja P4.5 |
| `sort-cell` | `boxes.js:915` | bez zmian |  |
| `box-wizard` | `boxwizard.js:156` | bez zmian |  |

**Czynności** (51)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `box-find-open` | `boxes.js:1136` | zmieniona celowo (P4.3) | Otwiera wspólne okno „Wskaż część” zamiast osobnego okna pudełka. |
| `box-fold` | `boxes.js:1148` | usunięta celowo (Zwijanie gałęzi drzewa pudełek zniknęło razem z drzewem. Pudełka bez drzewa — wybór Piotra 2026-11-26, wariant A: półka z kafelkami zamiast spisu po lewej.) | propozycja P6.3 |
| `box-fold-all` | `boxes.js:1164` | zmieniona celowo (P3.12) | Pudełka: jedna ikona nad półką — gdy któraś grupa liter jest otwarta „Zwiń wszystko”, gdy wszystkie zwinięte „Rozwiń wszystko”; scala dawne „Zwiń wszystko” i „Zwiń wszystkie / Rozwiń wszystkie” (po usunięciu drzewa składa i otwiera tylko grupy liter). |
| `box-full` | `boxes.js:1087` | zmieniona celowo (P3.15) | Strona pudełka: „Pełne pudełko” to pozycja przełącznikowa menu „⋯ Więcej: pudełko” (znacznik gdy włączone) o stałym napisie; zamiast „Oznacz jako pełne” / „Pełne — odznacz”. Ta sama akcja. |
| `box-new` | `boxes.js:1204` | usunięta celowo (Nowe pudełko powstaje wyłącznie w kreatorze: przycisk „Dodaj przegródkę/tackę” na stronie pudełka woła box-wizard z rodzicem; zakładanie po samej nazwie zniknęło (zmienia ADR-027).) | propozycja P4.6 |
| `box-parent` | `boxes.js:1072` | zmieniona celowo (P4.5) | Strona pudełka: „Przenieś pudełko…” przeszło do menu „⋯ Więcej: pudełko”; to samo okno wyboru. Od P4.5 otwiera wspólne okno „Gdzie położyć?” (choose-place) z wierszem „Na wierzch”, „Całe pudełko” przy rozwiniętej siatce i „Cofnij” w dymku. |
| `box-parent-top` | `boxes.js:1073` | usunięta celowo („Na wierzch” jest wierszem „bez pudełka” we wspólnym oknie „Gdzie położyć?” (choose-place) (opcja none: 'top'); ten sam zapis POST /api/warsztat/boxes/{id}/parent z parent: null, a dymek ma „Cofnij”. Wcześniej (P3.12): pierwszy wiersz starej listy pudełek.) | propozycja P4.5 |
| `box-photo-bench` | `boxes.js:1037` | usunięta celowo („Kamera stołu” przy zdjęciu pudełka to teraz wiersz kamery we wspólnym oknie wyboru zdjęcia; wizjer otwiera się od razu, bez osobnego okna wyboru kamery.) | propozycja P4.1 |
| `box-photo-device` | `boxes.js:1038` | usunięta celowo („Aparat tego urządzenia” przy zdjęciu pudełka to teraz wiersz wspólnego okna wyboru zdjęcia; zdjęcie idzie tym samym zapisem co wcześniej.) | propozycja P4.1 |
| `box-photo-src` | `boxes.js:1036` | zmieniona celowo (P4.1) | Strona pudełka z siatką przegródek: „Zrób zdjęcie pudełka…” jest w menu „⋯ Więcej: pudełko” (P3.11), bez siatki zdjęcie jest dużym polem; w oknie szybkiej edycji tylko duże zdjęcie. Od etapu 4 dotknięcie otwiera wspólne okno wyboru zdjęcia zamiast własnego okna pudełka. |
| `box-photo-toggle` | `boxes.js:1035` | zmieniona celowo (P3.15) | Strona pudełka: chip „Zdjęcie pudełka” ma stały napis i aria-pressed zamiast „Pokaż / Ukryj zdjęcie pudełka”; ta sama akcja. |
| `box-put` | `boxes.js:1135` | usunięta celowo (Włożenie części do pudełka to dotknięcie wiersza wspólnego okna „Wskaż część”; zapis i „Cofnij” bez zmian.) | propozycja P4.3 |
| `box-quick` | `boxes.js:1044` | bez zmian |  |
| `box-quick-page` | `boxes.js:1045` | bez zmian |  |
| `box-rename` | `boxes.js:1211` | zmieniona celowo (P3.14) | Strona pudełka: „Zmień nazwę” to ikona ołówka przy kodzie pudełka (nazwa dla czytnika i podpowiedź zostają); ta sama akcja i to samo okno. |
| `box-section` | `boxes.js:1154` | zmieniona celowo (P3.10) | Pudełka: nagłówek grupy liter to jeden przycisk zwijania rysowany wspólną funkcją secHead(); czynność ta sama. |
| `box-sections-all` | `boxes.js:1158` | zmieniona celowo (P3.12) | Pudełka, lista: „Zwiń wszystkie / Rozwiń wszystkie” nad kafelkami usunięte jako dubel „Zwiń wszystko” z dawnego nagłówka drzewa; jedna ikona zależna od stanu woła tę samą funkcję (box-fold-all zwija albo otwiera grupy liter). |
| `box-wizard-quick` | `boxes.js:1046` | bez zmian |  |
| `cell-layout` | `boxes.js:1052` | bez zmian |  |
| `cell-pick` | `boxes.js:1066` | usunięta celowo (Wybór przegródki to dotknięcie komórki rozwiniętej siatki we wspólnym oknie „Gdzie położyć?” (choose-place); ten sam zapis co dotąd.) | propozycja P4.5 |
| `pick-box` | `boxes.js:1056` | usunięta celowo (Wybór pudełka to dotknięcie wiersza we wspólnym oknie „Gdzie położyć?” (choose-place): pudełko bez przegródek (albo pojemnik na torebki) wybiera od razu, z przegródkami rozwija siatkę; ten sam zapis co dotąd.) | propozycja P4.5 |
| `pick-new-box` | `boxes.js:1062` | usunięta celowo („Dodaj pudełko” we wspólnym oknie „Gdzie położyć?” (choose-place) otwiera kreator (then.back wraca do okna); po zapisie okno wraca z rozwiniętą siatką nowego pudełka albo od razu je wybiera.) | propozycja P4.6 |
| `sort-cell` | `boxes.js:1178` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `sort-inbox` | `boxes.js:1182` | zmieniona celowo (P3.10) | Tryb sortowania: nagłówek „Już w pudełku” to jeden przycisk zwijania rysowany wspólną funkcją secHead(); czynność ta sama. |
| `sort-into` | `boxes.js:1142` | bez zmian |  |
| `sort-move` | `boxes.js:1185` | bez zmian |  |
| `sort-new-box` | `boxes.js:1071` | zmieniona celowo (P3.12) | Tryb sortowania: propozycje nowych pudełek to chipy z plusem zamiast przycisków; ta sama akcja. |
| `sort-only` | `boxes.js:1077` | bez zmian |  |
| `sort-pick` | `boxes.js:1147` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place) jako pole ekranu sortowania (bieżące pudełko to wiersz „wybrane”); jedno dotknięcie wybiera pudełko, także z przegródkami — przegródkę wskazuje się potem przy części (sort-cell). |
| `sort-plan-box` | `boxes.js:1195` | zmieniona celowo (P3.12) | Tryb sortowania: pudełka planu asystenta to chipy-przełączniki zamiast ~60 przycisków; ta sama akcja. |
| `sort-plan-drop` | `boxes.js:1199` | zmieniona celowo (P3.1) | „Nie tu” wymaga drugiego stuknięcia. |
| `sort-plan-fold` | `boxes.js:1183` | zmieniona celowo (P3.10) | Tryb sortowania: nagłówek planu asystenta to jeden przycisk zwijania rysowany wspólną funkcją secHead(); czynność ta sama. |
| `sort-put` | `boxes.js:1169` | bez zmian |  |
| `sort-put-all` | `boxes.js:1174` | bez zmian |  |
| `sort-put-group` | `boxes.js:1170` | bez zmian |  |
| `sort-put-sel` | `boxes.js:1078` | bez zmian |  |
| `sort-replan` | `boxes.js:1086` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place) (wskazówka, bez „Cofnij” — poprzednich propozycji nie da się przywrócić jednym wywołaniem); zapis POST /api/hub/placements bez zmian. |
| `sort-sel` | `boxes.js:1074` | bez zmian |  |
| `sort-sel-all` | `boxes.js:1075` | zmieniona celowo (P3.12) | Tryb sortowania: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); pole z pustym stanem woła tę akcję, z zaznaczeniem — sort-sel-none. |
| `sort-sel-none` | `boxes.js:1076` | zmieniona celowo (P3.12) | Tryb sortowania: przycisk „Odznacz” scalony z „Zaznacz widoczne” w jedno pole zaznaczenia głównego; pole z zaznaczeniem woła tę akcję. |
| `sort-stop` | `boxes.js:1168` | bez zmian |  |
| `sort-takeout` | `boxes.js:1189` | bez zmian |  |
| `sort-undo` | `boxes.js:1079` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `box-wizard` | `boxwizard.js:261` | zmieniona celowo (P3.11) | Strona pudełka: „Zmień układ…” oraz „Dodaj pudełko” są pozycjami menu „⋯ Więcej: pudełko”; na liście pudełek „Dodaj pudełko” jest cichym przyciskiem w nagłówku. To samo okno kreatora. |
| `box-wizard-rec` | `boxwizard.js:264` | usunięta celowo (Kreator dla Odzysku z krokiem „gdzie” był nieosiągalny; nowe pudełko z okna miejsca idzie zwykłym kreatorem z powrotem do okna.) | propozycja P4.6 |
| `wiz-back` | `boxwizard.js:252` | zmieniona celowo (P3.5) | Przycisk cofania w oknie ma jeden wygląd i jedno słowo „Wstecz”, stoi w tym samym miejscu (lewy górny róg okna, naprzeciw krzyżyka) i wraca do swojego poprzedniego kroku; gdy w oknie są niezapisane zmiany, najpierw pyta „Odrzucić zmiany?”. |
| `wiz-choose` | `boxwizard.js:255` | usunięta celowo (Krok „gdzie w nowym pudełku” kreatora był w hub2 nieosiągalny; przegródkę wskazuje się w oknie miejsca, do którego kreator wraca (zmienia ADR-037 pkt 5).) | propozycja P4.6 |
| `wiz-code` | `boxwizard.js:243` | bez zmian |  |
| `wiz-reset` | `boxwizard.js:253` | bez zmian |  |
| `wiz-save` | `boxwizard.js:254` | bez zmian |  |
| `wiz-wall` | `boxwizard.js:236` | bez zmian |  |

**Formularze** (2)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `box-name` | `boxes.js:1001` | zmieniona celowo (P4.6) | Formularz tylko zmienia nazwę (POST …/boxes/{id}/name); zakładania pudełka po samej nazwie (POST /api/warsztat/boxes) już nie wysyła. |
| `wiz-size` | `boxwizard.js:193` | bez zmian |  |

**Teksty (klucze)**: 165 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `bag.ask_print` | `boxes.js:926` | zmieniona celowo (P3.6) | Przycisk otwierający okno etykiety nazywa się wszędzie „Etykieta”. (zastąpiona przez: label.button) |
| `boxes.bags` | `boxes.js:317` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `boxes.created` | `boxes.js:1009` | usunięta celowo (Dymek po założeniu pudełka z samą nazwą — tej drogi już nie ma (P4.6); kreator mówi „Zapisano”.) | propozycja P4.6 |
| `boxes.drag_hint` | `boxes.js:339` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxes.empty` | `boxes.js:341` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxes.empty_short` | `boxes.js:117` | zmieniona celowo (P6.3) | Spis pudełek nie pokazuje już licznika „pusto”; pasek zapełnienia zastępuje liczby. |
| `boxes.fill_from_loose` | `boxes.js:331` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxes.find_btn` | `boxes.js:330` | zmieniona celowo (P3.15) | „Włóż część z magazynu” skrócone do „Włóż część…” (otwiera wyszukiwanie). |
| `boxes.find_close` | `boxes.js:912` | zmieniona celowo (P3.12) | Okno „Włóż część do …”: przycisk „Zamknij” usunięty jako dubel ×. |
| `boxes.find_put` | `boxes.js:367` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxes.full_hint` | `boxes.js:325` | zmieniona celowo (P3.15) | Podpowiedź przycisku „Oznacz jako pełne” zbędna: pozycja menu „Pełne pudełko” ma stały napis, a znaczenie opisuje nota pod nazwą pudełka, gdy jest włączone (boxes.full_note). |
| `boxes.full_off` | `boxes.js:325` | zmieniona celowo (P3.15) | Zastąpione stałym napisem „Pełne pudełko” (boxes.full_toggle) i stanem przełącznika. |
| `boxes.full_on` | `boxes.js:325` | zmieniona celowo (P3.15) | Zastąpione stałym napisem „Pełne pudełko” (boxes.full_toggle) i stanem przełącznika. |
| `boxes.levels` | `boxes.js:176` | zmieniona celowo (P6.3) | Nagłówek spisu to teraz „Spis pudełek” (boxes.index). |
| `boxes.moved` | `boxes.js:393` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxes.new_code` | `boxes.js:991` | usunięta celowo (Kod na etykietę pokazywało okno zakładania pudełka po nazwie, którego już nie ma (P4.6); kreator podpowiada kody sam.) | propozycja P4.6 |
| `boxes.new_top` | `boxes.js:460` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `boxes.no_box` | `boxes.js:187` | usunięta celowo (Wiersz „bez pudełka” pod drzewem zastąpił kafel „do odłożenia” na końcu półki. Pudełka bez drzewa — wybór Piotra 2026-11-26, wariant A: półka z kafelkami zamiast spisu po lewej.) | propozycja P6.3 |
| `boxes.none_hint` | `boxes.js:459` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `boxes.photo_hide` | `boxes.js:268` | zmieniona celowo (P3.15) | Zastąpione stałym napisem „Zdjęcie pudełka” (boxes.photo_toggle) i aria-pressed. |
| `boxes.photo_show` | `boxes.js:268` | zmieniona celowo (P3.15) | Zastąpione stałym napisem „Zdjęcie pudełka” (boxes.photo_toggle) i aria-pressed. |
| `boxes.pick_one` | `boxes.js:469` | zmieniona celowo (P6.3) | Wariant A pokazuje kafle zamiast prośby o wybór pudełka. |
| `boxes.sections_open` | `boxes.js:470` | zmieniona celowo (P3.12) | Przycisk „Rozwiń wszystkie” scalony z ikoną w nagłówku drzewa (boxes.unfold_all). |
| `boxes.sections_shut` | `boxes.js:470` | zmieniona celowo (P3.12) | Przycisk „Zwiń wszystkie” scalony z ikoną w nagłówku drzewa (boxes.fold_all). |
| `boxes.trays` | `boxes.js:115` | zmieniona celowo (P6.3) | Spis nie pokazuje już licznika kuwet; zastępuje go pasek zapełnienia. |
| `boxes.tree` | `boxes.js:175` | usunięta celowo (Nazwa drzewa pudełek (opis dla czytnika ekranu) zniknęła razem z drzewem. Pudełka bez drzewa — wybór Piotra 2026-11-26, wariant A: półka z kafelkami zamiast spisu po lewej.) | propozycja P6.3 |
| `boxf.change` | `boxes.js:851` | zmieniona celowo (P3.12) | „Zmień” scalone z „Wybierz pudełko…” — jeden napis dla pola pudełka w każdym formularzu. |
| `boxf.move_box` | `boxes.js:324` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxf.pick` | `boxes.js:851` | zmieniona celowo (P3.15) | „Wybierz pudełko” → „Wybierz pudełko…” (otwiera wybór). |
| `pick.bag_done` | `boxes.js:979` | zmieniona celowo (P3.2) | Nazwy: zapis to „Zapisz”, a przycisk, który tylko zamyka okno, to „Zamknij” (reguła 2). |
| `pick.new_box` | `boxes.js:983` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `pick.title_parent` | `boxes.js:968` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `quick.done` | `boxes.js:949` | zmieniona celowo (P3.2) | Nazwy: zapis to „Zapisz”, a przycisk, który tylko zamyka okno, to „Zamknij” (reguła 2). |
| `quick.photo_sub` | `boxes.js:945` | zmieniona celowo (P3.12) | Okno szybkiej edycji pudełka: wiersz „Zrób zdjęcie” usunięty jako dubel dużego zdjęcia nad listą. |
| `sort.dropped` | `boxes.js:1201` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `sort.finish` | `boxes.js:705` | zmieniona celowo (P3.15) | „Koniec” → „Zakończ” (czasownik). |
| `sort.moved` | `boxes.js:781` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `sort.new_title` | `boxes.js:685` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `sort.plan_new_n` | `boxes.js:698` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `sort.put` | `boxes.js:610` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `sort.taken_out` | `boxes.js:1193` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `sort.undone` | `boxes.js:1081` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `thing.back` | `boxes.js:971` | zmieniona celowo (P3.5) | Cofnięcie w oknach ma wspólne słowo „Wstecz” zamiast „Wróć”. (zastąpiona przez: common.back) |
| `wiz.back` | `boxwizard.js:180` | zmieniona celowo (P3.5) | Cofnięcie w kreatorze pudełka ma wspólne słowo „Wstecz”. (zastąpiona przez: common.back) |
| `wiz.choose_hint` | `boxwizard.js:186` | usunięta celowo (Podpowiedź kroku „gdzie w nowym pudełku” kreatora, którego już nie ma (P4.6).) | propozycja P4.6 |
| `wiz.choose_title` | `boxwizard.js:185` | usunięta celowo (Krok „gdzie w nowym pudełku” kreatora zniknął (P4.6) — przegródkę wskazuje się w oknie miejsca.) | propozycja P4.6 |
| `wiz.grid_hint` | `boxwizard.js:176` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `wiz.open` | `boxes.js:329` | zmieniona celowo (P3.15) | „Układ przegródek” → „Zmień układ…” (czasownik, otwiera kreator). |
| `wiz.reset` | `boxwizard.js:181` | zmieniona celowo (P3.15) | „Wszystkie ścianki” → „Przywróć ścianki” (czasownik). |
| `wiz.size_hint` | `boxwizard.js:164` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `wiz.wall_take` | `boxwizard.js:144` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |

### Do dodania

Pliki: `add.js`, `hub.js`, `outbox-hub.js`, `series.js`, `thing.js`.

**Ekrany (adresy)** (3)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `add` | `hub.js:217` | zmieniona celowo (P1.6) | Na telefonie ekran „Do dodania” ma jedno wejście (przycisk „Dodaj” na dolnym pasku, teraz z licznikiem); zdublowany wpis „Do dodania” z menu „Więcej” usunięty. |
| `manual` | `hub.js:214` | bez zmian | adres #/add/manual |
| `series` | `hub.js:215` | bez zmian | adres #/add/series |

**Okna** (14)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `add-place` | `add.js:1630` | usunięta celowo (Osobne okno „Włóż do pudełka · P1-01” zniknęło: propozycje serwera są wierszami „Proponowane” wspólnego okna miejsca (place-open).) | propozycja P4.5 |
| `add-text` | `add.js:1618` | bez zmian |  |
| `approve-all` | `add.js:1614` | bez zmian |  |
| `item-delete` | `add.js:1663` | usunięta celowo (Okno „Usunąć to zdjęcie z kolejki?” zastąpiło drugie stuknięcie w ten sam przycisk kosza; usunięcie z kolejki nadal jest dostępne.) | propozycja P3.1 |
| `line-photo-src` | `add.js:1546` | usunięta celowo (Okno „Zdjęcie pozycji zamówienia” zastąpiło wspólne okno wyboru zdjęcia (choose-photo): te same źródła plus kamery stołu i „Ze zdjęć stołu”; zapis zdjęcia pozycji bez zmian.) | propozycja P4.1 |
| `order-name` | `add.js:1536` | bez zmian |  |
| `prop-edit` | `add.js:1555` | bez zmian |  |
| `prop-reject` | `add.js:1599` | bez zmian |  |
| `prop-reject-many` | `add.js:1652` | bez zmian |  |
| `prop-similar` | `add.js:1606` | bez zmian |  |
| `q-delete-many` | `add.js:1659` | usunięta celowo (Okno z pytaniem o usunięcie zaznaczonych zastąpiło drugie stuknięcie w przycisk „Usuń zaznaczone”.) | propozycja P3.1 |
| `thing` | `thing.js:226` | bez zmian |  |
| `thing-measure` | `thing.js:241` | bez zmian |  |
| `thing-slot-typed` | `thing.js:242` | bez zmian |  |

**Czynności** (92)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `add-history` | `add.js:1327` | bez zmian |  |
| `add-text` | `add.js:1306` | bez zmian |  |
| `done-toggle` | `add.js:1326` | zmieniona celowo (P3.10) | Dodaj, „Gotowe dziś”: karta z wewnętrznym napisem „Pokaż / Zwiń” zastąpiona nagłówkiem zwijanym (secHead()); czynność ta sama. |
| `item-box-other` | `add.js:1210` | zmieniona celowo (P4.5) | „Wybierz pudełko…” na karcie rzeczy to teraz „Inne…” wspólna karta miejsca (placeSummary: wiersz jak „Proponowane” w oknie miejsca, ciche „Tu” i „Inne…”) — ta sama w „Do dodania” i w Odzysku; otwiera okno „Gdzie położyć?” z tymi samymi propozycjami, zapis POST …/location i pytanie o pudełko dla torebki bez zmian, dymek ma „Cofnij” (przywraca poprzednią wskazówkę). (zastąpiona przez: ch-inline-other) |
| `item-delete` | `add.js:1416` | zmieniona celowo (P3.1) | Kosz przy pozycji kolejki wymaga drugiego stuknięcia zamiast okna z pytaniem. Etap 3B: w grupie zamówienia kosz jest pozycją menu „⋯ Więcej: zamówienie” (na dole, czerwoną, z drugim stuknięciem); w wierszu kolejki zdjęć to ikona kosza. |
| `item-delete-yes` | `add.js:1417` | usunięta celowo (Przycisk potwierdzenia z okna zniknął razem z oknem; usuwa drugie stuknięcie w kosz.) | propozycja P3.1 |
| `item-loose` | `add.js:1213` | zmieniona celowo (P3.11) | Karta propozycji: „Bez pudełka” przeszło do menu „⋯ Więcej: miejsce”; ta sama czynność. |
| `item-loose-undo` | `add.js:1223` | zmieniona celowo (P3.15) | Karta propozycji: napis „Zmień” → „Cofnij” (cofa decyzję „bez pudełka”, nie wybiera pudełka); ta sama czynność. |
| `item-recognize` | `add.js:1410` | zmieniona celowo (P3.15) | Kolejka: „Rozpoznaj” ma stały napis; stan „zlecone” mówi aria-pressed, nie napis „Zlecone”. |
| `line-loose` | `add.js:1224` | zmieniona celowo (P3.11) | Pozycja zamówienia: „Bez pudełka” przeszło do menu „⋯ Więcej: miejsce”; ta sama czynność. |
| `line-loose-undo` | `add.js:1233` | zmieniona celowo (P3.15) | Pozycja zamówienia: napis „Zmień” → „Cofnij” (cofa decyzję „bez pudełka”); ta sama czynność. |
| `line-photo-bench` | `add.js:1203` | usunięta celowo („Kamera stołu” przy zdjęciu pozycji zamówienia to teraz wiersz kamery we wspólnym oknie wyboru zdjęcia; wizjer otwiera się od razu.) | propozycja P4.1 |
| `line-photo-device` | `add.js:1204` | usunięta celowo („Aparat tego urządzenia” przy zdjęciu pozycji zamówienia to teraz wiersz wspólnego okna wyboru zdjęcia; zdjęcie idzie tym samym zapisem co wcześniej.) | propozycja P4.1 |
| `line-photo-src` | `add.js:1202` | zmieniona celowo (P4.1) | Zdjęcie pozycji zamówienia: dotknięcie otwiera wspólne okno wyboru zdjęcia (kamery stołu, „Ze zdjęć stołu”, aparat, plik) zamiast własnego okna; zapis bez zmian. |
| `manual-box` | `add.js:1456` | zmieniona celowo (P4.5) | Ręczne dodawanie: „Proponowane: …” to chip-skrót; ta sama czynność. Od P4.5 został tylko krzyżyk „Bez pudełka” przy polu; żeton „Proponowane: KOD” zniknął — to pudełko jest wierszem „Proponowane” w oknie miejsca. |
| `manual-existing` | `add.js:1444` | bez zmian |  |
| `manual-go` | `add.js:1459` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4) — nie ma kroków, między którymi trzeba przechodzić.) | propozycja P5.4 |
| `manual-next` | `add.js:1458` | zmieniona celowo (P3.15) | Ręczne dodawanie, ekran „gotowe”: „Wpisz następną (to samo pudełko)” → „Wpisz następną” (reszta w podpowiedzi), bez ikony. |
| `manual-photo-del` | `add.js:1470` | bez zmian |  |
| `manual-pick` | `add.js:1457` | zmieniona celowo (P4.5) | Pole pudełka w ręcznym dodawaniu otwiera wspólne okno „Gdzie położyć?” (choose-place); pudełko, w którym leży najwięcej części tej kategorii, jest wierszem „Proponowane”. |
| `manual-qkind` | `add.js:1453` | usunięta celowo (Rodzaj ilości w ręcznym dodawaniu to radio wspólnej kontrolki ilości (qty.js); „Około” przy braku liczby dalej wstawia 10.) | propozycja P5.2 |
| `manual-search` | `add.js:1425` | bez zmian |  |
| `manual-set` | `add.js:1455` | usunięta celowo (Skróty „~10 … ~200” to `qty-step` wspólnej kontrolki ilości (qty.js).) | propozycja P5.2 |
| `manual-step` | `add.js:1454` | usunięta celowo (Skróty ilości i ± w ręcznym dodawaniu to wspólna kontrolka ilości (`qty-step`, qty.js) — zmieniają pole w miejscu, bez przerysowania.) | propozycja P5.2 |
| `manual-supplier` | `add.js:1426` | bez zmian |  |
| `manual-unchoose` | `add.js:1452` | bez zmian |  |
| `order-approve-all` | `add.js:1248` | zmieniona celowo (P3.1) | Zatwierdzenie całego zamówienia wymaga drugiego stuknięcia zamiast okna przeglądarki. Etap 3B: to przycisk główny grupy zamówienia po przyjściu paczki (bez ikony). P5.8: zapisuje też miejsca pokazane na pozycjach (bez etykiet) i podaje w dymku, ile trafia do pudełek. |
| `order-delivery` | `add.js:1239` | zmieniona celowo (P3.11) | Zamówienie: „Paczka przyszła” jest przyciskiem głównym grupy; „Jednak w drodze” przeszło do menu „⋯ Więcej: zamówienie” (id i cel w v jako `{id}:in_transit`). To samo żądanie. |
| `order-name` | `add.js:1234` | zmieniona celowo (P3.14) | Zamówienie: „Zmień nazwę / Nazwij” to ikona ołówka obok nazwy (aria-label i podpowiedź); to samo okno. |
| `order-toggle` | `add.js:1235` | zmieniona celowo (P3.10) | Zamówienia: „Pokaż n pozycji / Zwiń” to nagłówek zwijany rysowany wspólną funkcją secHead(); napis stały, stan mówi strzałka i aria-expanded. Czynność ta sama. |
| `outbox-drop` | `add.js:1324` | zmieniona celowo (P3.1) | Wyrzucenie zdjęcia czekającego w telefonie wymaga drugiego stuknięcia. Etap 3B: cichy czerwony przycisk z koszem. |
| `outbox-retry` | `add.js:1323` | bez zmian |  |
| `phone-cam` | `add.js:1307` | bez zmian |  |
| `place-open` | `add.js:1308` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place) z propozycjami serwera dla sztuki z odzysku zamiast osobnego okna add-place; „nowe pudełko” idzie przez kreator. Zapis bez zmian, dymek ma „Cofnij”. |
| `place-other` | `add.js:1322` | usunięta celowo (Okno „Włóż do pudełka” sztuki z odzysku w „Do dodania” zniknęło, więc i jego „Wybierz pudełko…”: place-open otwiera od razu wspólne okno miejsca z propozycjami serwera.) | propozycja P4.5 |
| `place-to` | `add.js:1321` | usunięta celowo (Wiersze okna „Włóż do pudełka” sztuki z odzysku są teraz wierszami „Proponowane” wspólnego okna miejsca (destinations serwera jako suggest); zapis POST /api/recovery/lots/{id}/place bez zmian, z „Cofnij”.) | propozycja P4.5 |
| `prop-approve` | `add.js:1201` | zmieniona celowo (P5.8) | Karta propozycji (P3.11, P5.8): „Zatwierdź” jest przyciskiem głównym, gdy karta nie pokazuje miejsca (brak miejsca albo miejsce nieużywalne z propozycjami zastępczymi). Gdy miejsce jest pokazane, każde zatwierdzenie najpierw zapisuje je tak jak „Włóż tam”, potem zatwierdza; głównym jest „Zatwierdź i włóż” (przegródka) albo „Zatwierdź, włóż i drukuj” (pudełko bez przegródek). W grupie zamówienia z kilkoma pozycjami karta pozycji ma cichy przycisk, bo główny należy do grupy. |
| `prop-approve-all` | `add.js:1337` | bez zmian |  |
| `prop-approve-all-yes` | `add.js:1338` | zmieniona celowo (P5.8) | „Zatwierdź wszystkie”: miejsca pokazane na kartach (zapisane, znane, proponowane) zapisuje się przed zatwierdzeniem każdej rzeczy; bez etykiet. Okno i dymek mówią, ile trafia do pudełek, a ile zostaje bez miejsca. |
| `prop-approve-print` | `add.js:1211` | zmieniona celowo (P5.8) | Karta propozycji (P3.11, P5.8): „Zatwierdź i drukuj etykietę” jest w menu „⋯ Więcej: propozycja”, gdy karta nie pokazuje miejsca; ze znanym miejscem wariant z etykietą to „Zatwierdź, włóż i drukuj”. Nieudany wydruk nie gubi zatwierdzenia: jeden dymek z przyczyną i przyciskiem „Drukuj etykietę”. |
| `prop-approve-sel` | `add.js:1364` | zmieniona celowo (P5.8) | „Zatwierdź zaznaczone”: jak „Zatwierdź wszystkie” — pokazane miejsce idzie pierwsze, bez etykiet; tolerancja błędów na pozycję zostaje (podobna część zostaje zaznaczona). |
| `prop-assign` | `add.js:1285` | zmieniona celowo (P4.5) | „Przypisz pudełko” po zatwierdzeniu otwiera wspólne okno „Gdzie położyć?” (choose-place); zapis bez zmian, dymek ma „Cofnij”. |
| `prop-box` | `add.js:1286` | zmieniona celowo (P4.6) | „Włóż tutaj” rzeczy to „Tu” wspólnej karty miejsca (ten sam zapis POST …/location); proponowane nowe pudełko nie powstaje już po drugim stuknięciu, tylko w kreatorze z tą nazwą. |
| `prop-edit` | `add.js:1349` | zmieniona celowo (P3.12) | Karta propozycji: tytuł przestał być przyciskiem (trzecie wejście do tego samego okna); okno otwiera zdjęcie i „Popraw”. |
| `prop-edit-box` | `add.js:1353` | zmieniona celowo (P4.5) | Pole „Gdzie” w edycji propozycji otwiera wspólne okno „Gdzie położyć?” (choose-place) jako pole formularza (wiersze: wybrane, jak ostatnio, pudełko asystenta albo „Nowe pudełko”); wpisane wartości formularza wracają po wyborze i po Escape. |
| `prop-edit-box-clear` | `add.js:1357` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `prop-line-box` | `add.js:1262` | zmieniona celowo (P4.6) | „Włóż tutaj” linii zamówienia to „Tu” wspólnej karty miejsca (ten sam PATCH {location}); proponowane nowe pudełko nie powstaje już po drugim stuknięciu, tylko w kreatorze z tą nazwą. |
| `prop-line-other` | `add.js:1209` | zmieniona celowo (P4.5) | „Wybierz pudełko…” na linii zamówienia to „Inne…” — wspólna karta miejsca (placeSummary: wiersz jak „Proponowane” w oknie miejsca, ciche „Tu” i „Inne…”) — ta sama w „Do dodania” i w Odzysku; zapis PATCH /api/proposals/{id} bez zmian, dymek ma „Cofnij”. (zastąpiona przez: ch-inline-other) |
| `prop-new` | `add.js:1279` | bez zmian |  |
| `prop-places` | `add.js:1329` | bez zmian |  |
| `prop-reject` | `add.js:1360` | zmieniona celowo (P3.11) | Karta propozycji: „Odrzuć” przeszło do menu „⋯ Więcej: propozycja” (pod kreską, czerwone, napis „Odrzuć…”); otwiera to samo okno z powodem, które zostaje oknem (docs/usuwanie-hub2.md). |
| `prop-reject-sel` | `add.js:1382` | bez zmian |  |
| `prop-same` | `add.js:1278` | bez zmian |  |
| `prop-select` | `add.js:1280` | bez zmian |  |
| `prop-tick` | `add.js:1361` | bez zmian |  |
| `prop-tick-all` | `add.js:1362` | zmieniona celowo (P3.12) | Dodaj, „Do zatwierdzenia”: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `prop-tick-none` | `add.js:1363` | zmieniona celowo (P3.12) | Dodaj, „Do zatwierdzenia”: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `q-delete-many-yes` | `add.js:1399` | usunięta celowo (Przycisk potwierdzenia z okna zniknął razem z oknem; usuwa drugie stuknięcie w „Usuń zaznaczone”.) | propozycja P3.1 |
| `q-delete-sel` | `add.js:1398` | zmieniona celowo (P3.1) | „Usuń zaznaczone” wymaga drugiego stuknięcia zamiast okna z pytaniem. Etap 3B: cichy czerwony przycisk z koszem. |
| `q-recognize-sel` | `add.js:1386` | bez zmian |  |
| `q-tick` | `add.js:1383` | bez zmian |  |
| `q-tick-all` | `add.js:1384` | zmieniona celowo (P3.12) | Dodaj, „Do dokończenia”: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `q-tick-none` | `add.js:1385` | zmieniona celowo (P3.12) | Dodaj, „Do dokończenia”: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `queued-toggle` | `add.js:1325` | zmieniona celowo (P3.10) | Dodaj, „Rozpoznaje asystent”: karta z wewnętrznym napisem „Pokaż / Zwiń” zastąpiona nagłówkiem zwijanym (secHead()); czynność ta sama. |
| `series-finish` | `series.js:168` | bez zmian |  |
| `series-other` | `series.js:151` | bez zmian |  |
| `series-perslot` | `series.js:150` | bez zmian |  |
| `series-pick` | `series.js:149` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place) jako pole ekranu serii (bieżące pudełko to wiersz „wybrane”). |
| `series-undo` | `series.js:152` | bez zmian |  |
| `meas-attach` | `thing.js:345` | bez zmian |  |
| `meas-back` | `thing.js:328` | zmieniona celowo (P3.5) | Przycisk cofania w oknie ma jeden wygląd i jedno słowo „Wstecz”, stoi w tym samym miejscu (lewy górny róg okna, naprzeciw krzyżyka) i wraca do swojego poprzedniego kroku; gdy w oknie są niezapisane zmiany, najpierw pyta „Odrzucić zmiany?”. |
| `meas-check` | `thing.js:333` | bez zmian |  |
| `meas-detach` | `thing.js:360` | zmieniona celowo (P3.1) | Odpięcie pomiaru wymaga drugiego stuknięcia. |
| `meas-run` | `thing.js:334` | bez zmian |  |
| `part-measure` | `thing.js:329` | zmieniona celowo (P3.11) | Karta części: przycisk z dolnego rzędu przeszedł do menu „⋯ Więcej: część” (nagłówek karty); czynność i jej obsługa są te same. Napis „Zmierz testerem…” bez znaczka ⚡. |
| `prop-measure` | `thing.js:323` | zmieniona celowo (P3.11) | Karta propozycji: „⚡ Zmierz testerem” przeszło do menu „⋯ Więcej: propozycja” (znaczek ⚡ zastąpiła ikona bolt, napis „Zmierz testerem…”); w oknie poprawiania propozycji zostaje cichy przycisk. Ta sama czynność. |
| `thing-back` | `thing.js:287` | zmieniona celowo (P3.5) | Przycisk cofania w oknie ma jeden wygląd i jedno słowo „Wstecz”, stoi w tym samym miejscu (lewy górny róg okna, naprzeciw krzyżyka) i wraca do swojego poprzedniego kroku; gdy w oknie są niezapisane zmiany, najpierw pyta „Odrzucić zmiany?”. |
| `thing-box` | `thing.js:368` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place) (wskazówka z „Cofnij”): „Bez pudełka”, pierwsza wolna przegródka odzysku i „Przegródka odzysku…” to wiersze okna. |
| `thing-box-clear` | `thing.js:372` | zmieniona celowo (P3.12) | Okno wyboru pudełka (rzecz z kolejki Dodaj): „Bez pudełka” jest pierwszym wierszem listy, nie osobnym przyciskiem; ta sama akcja. |
| `thing-discard` | `thing.js:385` | zmieniona celowo (P3.1) | „Wyrzuć tę rzecz” wymaga drugiego stuknięcia i usuwa od razu, bez okna. Etap 3B: jeden cichy czerwony przycisk „Usuń rzecz” w stopce okna, po lewej. |
| `thing-measure` | `thing.js:317` | zmieniona celowo (P3.15) | Okno rzeczy: „⚡ Zmierz testerem” i „Zmień” to jeden cichy przycisk „Zmierz testerem…” / „Zmierz ponownie…” z ikoną bolt; samo okno pomiaru bez zmian. |
| `thing-note` | `thing.js:311` | bez zmian |  |
| `thing-open` | `thing.js:286` | bez zmian |  |
| `thing-qty` | `thing.js:312` | usunięta celowo (Ilość rzeczy z kolejki to wspólna kontrolka ilości (qty.js): ± i skróty zmieniają pole (`qty-step`), zapis jest jeden — „Zapisz” (formularz `thing-qty`) albo sam przed „Rozpoznaj”.) | propozycja P5.2 |
| `thing-recognize` | `thing.js:375` | zmieniona celowo (P3.15) | Okno rzeczy: stopka [Usuń rzecz] … [Wstrzymaj] [Rozpoznaj / Zamknij]; „Wstrzymaj — wróci do kolejki” skrócone do „Wstrzymaj” (reszta w podpowiedzi); „Zostaw na później” usunięte jako dubel ×. |
| `thing-shot-bench` | `thing.js:309` | usunięta celowo (Okno rzeczy i okno poprawiania propozycji: „Kamera stołu” to wiersz kamery we wspólnym oknie wyboru zdjęcia (od razu wizjer) oraz „Ze zdjęć stołu”; nie ma osobnego okna „Skąd ujęcie?”.) | propozycja P4.1 |
| `thing-shot-del` | `thing.js:289` | zmieniona celowo (P3.1) | Usunięcie ujęcia wymaga drugiego stuknięcia zamiast okna przeglądarki. Etap 3B: okrągła ikona kosza na dużym zdjęciu okna rzeczy (działa na pokazane ujęcie), nie znak × przy miniaturze. |
| `thing-shot-main` | `thing.js:299` | zmieniona celowo (P3.14) | Okno rzeczy: znaczek ★ (przycisk z nieruchomego znaku) to okrągła ikona na dużym zdjęciu, działa na pokazane ujęcie; aria-label i podpowiedź „Ustaw jako zdjęcie główne”. Ta sama czynność. |
| `thing-shot-pcam` | `thing.js:310` | usunięta celowo (Okno rzeczy i okno poprawiania propozycji: „Aparat tego urządzenia” to wiersz wspólnego okna wyboru zdjęcia (kilka plików naraz); wysyłka ujęć przez kolejkę bez zmian.) | propozycja P4.1 |
| `thing-shot-view` | `thing.js:288` | bez zmian |  |
| `thing-slot` | `thing.js:373` | zmieniona celowo (P3.15) | Okno rzeczy: „Do pudełka odzysku · pierwsza wolna P1-01” → „Włóż do P1-01”; ta sama czynność. |
| `thing-slot-type` | `thing.js:374` | usunięta celowo (Rzecz z kolejki: „Przegródka odzysku…” jest dodatkowym wierszem (extra) we wspólnym oknie „Gdzie położyć?” (choose-place); otwiera to samo okno wpisania przegródki. Wcześniej (P3.12): wiersz starej listy pudełek.) | propozycja P4.5 |

**Formularze** (12)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `add-place-new` | `add.js:1717` | usunięta celowo (Formularz zakładania pudełka po samej nazwie (new_name) zniknął: propozycja „nowe pudełko NAZWA” otwiera kreator z tą nazwą (zmienia ADR-027).) | propozycja P4.6 |
| `add-text` | `add.js:1701` | bez zmian |  |
| `manual` | `add.js:1025` | bez zmian |  |
| `order-name` | `add.js:1711` | bez zmian |  |
| `prop-edit` | `add.js:1670` | zmieniona celowo (P4.4) | Edycja propozycji: lista kategorii i osobne pole „Inna kategoria” zastąpione jednym polem z cichym „Zmień”, które otwiera wspólne okno „Kategoria” (z wierszem „Proponowana” od asystenta i „Nowa kategoria…”, która zakłada kategorię od razu); do `category` trafia ten sam napis „Dział → Nazwa”. |
| `prop-reanalyse` | `add.js:1691` | bez zmian |  |
| `prop-reject` | `add.js:1735` | bez zmian |  |
| `prop-reject-many` | `add.js:1721` | bez zmian |  |
| `series` | `series.js:139` | bez zmian |  |
| `thing-note` | `thing.js:390` | bez zmian |  |
| `thing-qty` | `thing.js:398` | zmieniona celowo (P5.2) | Formularz ilości rzeczy z kolejki ma rodzaj ilości (dokładna / około / jest) i wysyła `{qty, kind}`; zapis napisem „Zapisz” zamiast ikony bez podpisu. |
| `thing-slot-typed` | `thing.js:402` | bez zmian |  |

**Teksty (klucze)**: 402 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `add.assign_box` | `add.js:1087` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.box.change` | `add.js:301` | zmieniona celowo (P3.12) | Dubel „Wybierz pudełko…” (add.box.other): ta sama czynność miała dwa napisy; „Zmień” nie jest już używane (cofanie decyzji „bez pudełka” to „Cofnij”). |
| `add.box.create` | `add.js:332` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `add.box.create_q` | `add.js:1268` | zmieniona celowo (P3.1) | Pytanie o założenie pudełka zastąpiło drugie stuknięcie w przycisk (napis „Stuknij jeszcze raz, by dodać pudełko”); klucz zostaje w plikach tekstów, ale nie jest już używany. |
| `add.box.known_badge` | `add.js:319` | usunięta celowo (Plakietka „Już to masz” — karta miejsca używa plakietki okna „Tu już leży” (choose.place.known), tej samej w Odzysku i w „Do dodania”.) | propozycja P4.5 |
| `add.box.loose` | `add.js:284` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.box.new` | `add.js:329` | usunięta celowo (Dopisek „(nowe)” przy nazwie pudełka — propozycja nowego pudełka to wiersz „Dodaj pudełko” z nazwą, jak w oknie miejsca.) | propozycja P4.5 |
| `add.box.other` | `add.js:321` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.box.put` | `add.js:321` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.box.stays_loose` | `add.js:307` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.box.suggest` | `add.js:431` | usunięta celowo (Zdanie „Asystent proponuje pudełko …” linii zamówienia — linia ma wspólną kartę miejsca z plakietką „Propozycja asystenta”.) | propozycja P4.5 |
| `add.box.suggest_new` | `add.js:431` | usunięta celowo (Zdanie „Asystent proponuje pudełko … (nowe)” — propozycja nowego pudełka to wiersz „Dodaj pudełko” z nazwą na wspólnej karcie miejsca.) | propozycja P4.5 |
| `add.bulk_q_hint` | `add.js:656` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `add.category_other` | `add.js:1516` | usunięta celowo (Osobne pole „Inna kategoria” zniknęło: nową kategorię zakłada się przyciskiem „Nowa kategoria…” we wspólnym oknie „Kategoria”.) | propozycja P4.4 |
| `add.category_other_ph` | `add.js:1516` | usunięta celowo (Podpowiedź osobnego pola „Inna kategoria”, którego już nie ma (patrz add.category_other).) | propozycja P4.4 |
| `add.delete_sel` | `add.js:656` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `add.deleted_n` | `add.js:1407` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `add.gallery_sent` | `add.js:206` | zmieniona celowo (P6.8) | Zdjęcia z galerii i z aparatu są wysyłane w tle: każde ma swój wiersz z postępem i własne powiadomienie „Zdjęcie wysłane”, więc zbiorcze „N zdjęć w »Do dokończenia«” nie jest już pokazywane; klucz zostaje w plikach tekstów. |
| `add.hide` | `add.js:533` | zmieniona celowo (P3.15) | Nagłówki zwijane (secHead) mają stały napis, stan mówi strzałka; „Zwiń” nie jest już używane. |
| `add.history` | `add.js:671` | zmieniona celowo (P3.15) | „Historia ›” → „Pokaż historię” (czasownik; rozwija starsze). |
| `add.measure` | `add.js:385` | zmieniona celowo (P3.15) | „Zmierz testerem” → „Zmierz testerem…” (otwiera okno pomiaru), bez znaczka ⚡. |
| `add.measured` | `add.js:385` | zmieniona celowo (P3.15) | „Zmierz ponownie” → „Zmierz ponownie…” (otwiera okno pomiaru), bez znaczka ⚡. |
| `add.place.body` | `add.js:1634` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.place.card` | `add.js:1650` | usunięta celowo (Link do karty części z okna add-place, którego już nie ma (P4.5).) | propozycja P4.5 |
| `add.place.category` | `add.js:1635` | usunięta celowo (Kategoria w oknie add-place, którego już nie ma (P4.5).) | propozycja P4.5 |
| `add.place.looking` | `add.js:1636` | usunięta celowo („Szukam pudełek…” okna add-place, którego już nie ma; propozycje pobiera place-open przed otwarciem okna miejsca.) | propozycja P4.5 |
| `add.place.new` | `add.js:1639` | usunięta celowo (Etykieta formularza nowego pudełka z okna add-place — nowe pudełko tylko w kreatorze (P4.6).) | propozycja P4.5 |
| `add.place.new_btn` | `add.js:1641` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `add.place.title` | `add.js:1633` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.place.where` | `add.js:1646` | usunięta celowo (Nagłówek „Dokąd?” okna add-place — wiersze są teraz „Proponowane” we wspólnym oknie miejsca.) | propozycja P4.5 |
| `add.places.btn` | `add.js:640` | zmieniona celowo (P3.15) | „Zaproponuj miejsca jeszcze raz” → „Dobierz miejsca” (spójne z „Dobierz pudełko”; „jeszcze raz” w podpowiedzi). |
| `add.places.moved` | `add.js:1333` | usunięta celowo („Dobierz miejsca” niczego już nie przenosi (ADR-047: moved = 0, podpowiedź asystenta zostaje); dymek mówi o rzeczach bez miejsca i o propozycjach zastępczych (add.places.no_room).) | propozycja P5.7 |
| `add.places.no_room` | `add.js:1334` | zmieniona celowo (P5.7) | Dymek „Dobierz miejsca” podaje też, ile rzeczy bez miejsca dostało propozycję zastępczą (`with_alternatives`), i mówi, że pudełko asystenta zostaje (ADR-047). |
| `add.queue.asked_btn` | `add.js:459` | zmieniona celowo (P3.15) | „Rozpoznaj” ma stały napis i aria-pressed; „Zlecone” nie jest już napisem przycisku. |
| `add.queue.remove` | `add.js:460` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `add.queue.remove_body` | `add.js:1660` | zmieniona celowo (P3.1) | Okno usunięcia z kolejki zniknęło, tekst jest zbędny; klucz zostaje w plikach tekstów, ale nie jest już używany. |
| `add.queue.remove_title` | `add.js:1663` | zmieniona celowo (P3.1) | Okno usunięcia z kolejki zniknęło, tytuł jest zbędny; klucz zostaje w plikach tekstów, ale nie jest już używany. |
| `add.queue.removed` | `add.js:1419` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `add.reject` | `add.js:386` | zmieniona celowo (P3.15) | „Odrzuć” → „Odrzuć…” (otwiera okno z powodem). |
| `add.reject_sel` | `add.js:647` | zmieniona celowo (P3.15) | „Odrzuć zaznaczone (n)” → „Odrzuć zaznaczone (n)…” (otwiera okno z powodem). |
| `add.show` | `add.js:662` | zmieniona celowo (P3.15) | Nagłówki zwijane (secHead) mają stały napis, stan mówi strzałka; „Pokaż” nie jest już używane. |
| `add.way.photo` | `add.js:589` | usunięta celowo (Kafel „Zdjęcie z telefonu” zniknął z ekranu „Do dodania” na komputerze, bo otwierał ten sam wybór pliku co „Z galerii” (etap 8D, 2026-11-27); na telefonie jest „Zrób zdjęcie” (klucz add.phone.take). Klucz usunięty z plików tekstów.) | propozycja P8D.5 |
| `add.way.photo_hint` | `add.js:589` | usunięta celowo (Kafel „Zdjęcie z telefonu” zniknął z ekranu „Do dodania” na komputerze, bo otwierał ten sam wybór pliku co „Z galerii” (etap 8D, 2026-11-27); na telefonie jest „Zrób zdjęcie” (klucz add.phone.take). Klucz usunięty z plików tekstów.) | propozycja P8D.5 |
| `add.way.photo_precise` | `add.js:589` | usunięta celowo (Kafel „Zdjęcie z telefonu” zniknął z ekranu „Do dodania” na komputerze, bo otwierał ten sam wybór pliku co „Z galerii” (etap 8D, 2026-11-27); na telefonie jest „Zrób zdjęcie” (klucz add.phone.take). Klucz usunięty z plików tekstów.) | propozycja P8D.5 |
| `box.loose` | `add.js:804` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `boxf.suggested` | `add.js:767` | usunięta celowo (Żeton „Proponowane: KOD” pod polem pudełka w ręcznym dodawaniu zniknął; to pudełko jest wierszem „Proponowane” w oknie miejsca.) | propozycja P4.5 |
| `card.photo_remove` | `add.js:821` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `field.what` | `add.js:874` | zmieniona celowo (P3.2) | Nazwy: „Co to jest” miało dwa znaczenia, więc dostało dwa napisy: „Nazwa” i „Opis” (reguła 6). |
| `manual.add_next` | `add.js:799` | zmieniona celowo (P3.15) | „Wpisz następną (to samo pudełko)” → „Wpisz następną”; „to samo pudełko” w podpowiedzi. |
| `manual.back` | `add.js:902` | zmieniona celowo (P3.5) | Cofnięcie o krok ma wspólne słowo „Wstecz”. (zastąpiona przez: common.back) |
| `manual.change` | `add.js:837` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.check_hint` | `add.js:849` | usunięta celowo (Zdanie nad przyciskami mówi teraz, czego brakuje do dodania od razu (`manual.missing`), albo że część trafi do magazynu od razu (`manual.direct_hint`); dawne „Asystent przygotuje kartę…” opisywało tylko drogę przez kolejkę.) | propozycja P5.3 |
| `manual.check_kicker` | `add.js:905` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.check_title` | `add.js:844` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.name_first` | `add.js:1464` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.next` | `add.js:903` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.nothing_more` | `add.js:848` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.photo_camera` | `add.js:822` | usunięta celowo (Ręczne dodawanie: dwa przyciski „Zrób zdjęcie” i „Z plików” zastąpił jeden cichy „Dodaj zdjęcie…”, który otwiera wspólne okno wyboru zdjęcia (kamera stołu, zdjęcia stołu, aparat, plik; kilka naraz).) | propozycja P4.1 |
| `manual.photo_files` | `add.js:824` | usunięta celowo (Ręczne dodawanie: dwa przyciski „Zrób zdjęcie” i „Z plików” zastąpił jeden cichy „Dodaj zdjęcie…”, który otwiera wspólne okno wyboru zdjęcia.) | propozycja P4.1 |
| `manual.photos_n` | `add.js:842` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.same_part_hint` | `add.js:716` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `manual.some_hint` | `add.js:774` | usunięta celowo (Zdanie „Nie liczysz…” należy teraz do wspólnej kontrolki ilości (`qty.some_hint`, ten sam tekst).) | propozycja P5.2 |
| `manual.step.details` | `add.js:848` | zmieniona celowo (P5.4) | Nagłówki kart ręcznego dodawania bez numerów kroków („Nazwa”, „Ilość”, „Pudełko”, „Więcej pól · opcjonalne”) — na telefonie nie ma już kreatora. |
| `manual.step.qty` | `add.js:846` | zmieniona celowo (P5.4) | Nagłówki kart ręcznego dodawania bez numerów kroków („Nazwa”, „Ilość”, „Pudełko”, „Więcej pól · opcjonalne”) — na telefonie nie ma już kreatora. |
| `manual.step.what` | `add.js:845` | zmieniona celowo (P5.4) | Nagłówki kart ręcznego dodawania bez numerów kroków („Nazwa”, „Ilość”, „Pudełko”, „Więcej pól · opcjonalne”) — na telefonie nie ma już kreatora. |
| `manual.step.where` | `add.js:847` | zmieniona celowo (P5.4) | Nagłówki kart ręcznego dodawania bez numerów kroków („Nazwa”, „Ilość”, „Pudełko”, „Więcej pól · opcjonalne”) — na telefonie nie ma już kreatora. |
| `manual.step_of` | `add.js:905` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `manual.to_check` | `add.js:903` | usunięta celowo (Ręczne dodawanie na telefonie to jeden ekran z rozwijanym „Więcej pól” zamiast kreatora pięciu kroków (P5.4); ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami.) | propozycja P5.4 |
| `out.blocked` | `add.js:468` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `out.drop` | `add.js:470` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `out.refused` | `outbox-hub.js:90` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `rec.other_box` | `add.js:1649` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `sort.select_all` | `add.js:67` | zmieniona celowo (P3.12) | „Zaznacz widoczne” i „Odznacz” w trybie sortowania to jedno pole zaznaczenia głównego (common.select_visible / common.selected_n). |
| `sort.select_none` | `add.js:64` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `sort.selected` | `add.js:63` | zmieniona celowo (P3.12) | Napis „Zaznaczone: n” zastąpiony napisem pola zaznaczenia głównego „Zaznaczono: n” (common.selected_n). |
| `thing.discard` | `thing.js:182` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). Etap 3B: „Usuń tę rzecz” → „Usuń rzecz”. |
| `thing.discard_slot` | `thing.js:182` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). Etap 3B: „Usuń — uszkodzone albo niewarte (zwolni …)” → „Usuń rzecz”; dawny opis w podpowiedzi (thing.discard_slot_tip). |
| `thing.done` | `thing.js:176` | zmieniona celowo (P3.2) | Nazwy: zapis to „Zapisz”, a przycisk, który tylko zamyka okno, to „Zamknij” (reguła 2). |
| `thing.hold` | `thing.js:177` | zmieniona celowo (P3.15) | „Wstrzymaj — wróci do kolejki” → „Wstrzymaj”; opis w podpowiedzi (thing.hold_tip). |
| `thing.later` | `thing.js:180` | zmieniona celowo (P3.12) | Okno rzeczy: „Zostaw na później” usunięte jako dubel × w rogu okna. |
| `thing.meas_btn` | `thing.js:153` | zmieniona celowo (P3.15) | „Zmierz testerem” → „Zmierz testerem…” (otwiera okno pomiaru), bez znaczka ⚡. |
| `thing.qty` | `thing.js:133` | usunięta celowo (Podpis „Ilość sztuk” to wspólne „Ilość” (`card.quantity`) kontrolki ilości.) | propozycja P5.2 |
| `thing.qty_save` | `thing.js:139` | usunięta celowo (Ikona „Zapisz liczbę sztuk” to zwykły przycisk „Zapisz” (`card.save`).) | propozycja P5.2 |
| `thing.recognize` | `add.js:1627` | zmieniona celowo (P3.2) | Nazwy: zapis to „Zapisz”, a przycisk, który tylko zamyka okno, to „Zamknij” (reguła 2). |
| `thing.shot_add` | `thing.js:106` | zmieniona celowo (P3.15) | „Dodaj ujęcie” → „Dodaj ujęcie…” (otwiera wybór źródła). |
| `thing.shot_bench` | `thing.js:111` | zmieniona celowo (P3.12) | Okno rzeczy: „Kamera stołu” to wiersz okna „Skąd ujęcie?” (boxes.photo_bench), nie przycisk. |
| `thing.shot_del_q` | `thing.js:291` | zmieniona celowo (P3.1) | Okno przeglądarki przy usuwaniu ujęcia zastąpiło drugie stuknięcie w „×”; klucz zostaje w plikach tekstów, ale nie jest już używany. |
| `thing.shot_file` | `thing.js:109` | zmieniona celowo (P3.12) | Okno rzeczy: „Z pliku” to wiersz okna „Skąd ujęcie?” (boxes.photo_file), nie przycisk. |
| `thing.slot` | `thing.js:167` | zmieniona celowo (P3.15) | „Do pudełka odzysku · pierwsza wolna P1-01” → „Włóż do P1-01” (8 słów → 3). |
| `thing.slot_hint` | `thing.js:168` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |

### Odzysk

Pliki: `hub.js`, `recovery.js`.

**Ekrany (adresy)** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `recovery` | `hub.js:213` | bez zmian | adres #/recovery |

**Okna** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `rec-add-box` | `recovery.js:131` | bez zmian |  |

**Czynności** (21)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `rec-add-box` | `recovery.js:465` | bez zmian |  |
| `rec-all-check` | `recovery.js:386` | bez zmian |  |
| `rec-ask-many` | `recovery.js:426` | zmieniona celowo (P3.15) | Odzysk: „Zapytaj asystenta o pudełka dla wszystkich / zaznaczonych (n)” → „Dobierz pudełka (n)” (jeden napis), zwykły cichy przycisk. |
| `rec-ask-one` | `recovery.js:419` | zmieniona celowo (P3.13) | Odzysk, karta bieżącej sztuki: „Zapytaj ponownie” → „Dobierz pudełko” (ten sam napis co zlecenie asystenta na karcie części). |
| `rec-ask-stop` | `recovery.js:441` | zmieniona celowo (P3.15) | Odzysk: „Asystent ocenia: 3 z 40 — przerwij” → „Przerwij (3 z 40)”, zwykły cichy przycisk z ikoną ×. |
| `rec-cell` | `recovery.js:385` | zmieniona celowo (P4.5) | Dotknięcie przegródki w małym pudełku to wspólna czynność karty miejsca (ch-inline-pick), w Odzysku i w „Do dodania” tak samo: wybór z plakietką „wybrane” i „Cofnij” w dymku. (zastąpiona przez: ch-inline-pick) |
| `rec-check-recognize` | `recovery.js:455` | bez zmian |  |
| `rec-check-sel` | `recovery.js:452` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `rec-check-sel-all` | `recovery.js:453` | zmieniona celowo (P3.12) | Odzysk, sztuki do sprawdzenia: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `rec-check-sel-none` | `recovery.js:454` | zmieniona celowo (P3.12) | Odzysk, sztuki do sprawdzenia: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `rec-choice` | `recovery.js:383` | usunięta celowo (Żetony „Inne propozycje” w Odzysku zniknęły: wszystkie propozycje serwera są wierszami „Proponowane” okna miejsca (kolejno: tu już leży, asystent, nowe pudełko, pudełka tej samej kategorii), otwieranego „Inne…”.) | propozycja P4.5 |
| `rec-many-box` | `recovery.js:446` | zmieniona celowo (P4.5) | Otwiera wspólne okno „Gdzie położyć?” (choose-place); zapis POST /api/recovery/place-many bez zmian, dymek ma „Cofnij” (jedna operacja historii). |
| `rec-many-plan` | `recovery.js:445` | zmieniona celowo (P3.15) | Odzysk, pasek zbiorczy: „Włóż wg planu asystenta” jest cichy — jedyny przycisk główny ekranu to „Włóż do …” na karcie bieżącej sztuki. |
| `rec-other` | `recovery.js:387` | zmieniona celowo (P4.5) | „Wybierz pudełko…” w Odzysku to „Inne…” — wspólna karta miejsca (placeSummary: wiersz jak „Proponowane” w oknie miejsca, ciche „Tu” i „Inne…”) — ta sama w „Do dodania” i w Odzysku; wybór zostaje wskazówką na stronie („Cofnij” przywraca poprzedni), zapis robi dopiero „Włóż do …”. (zastąpiona przez: ch-inline-other) |
| `rec-pick` | `recovery.js:382` | zmieniona celowo (P3.12) | Odzysk: powtarzany w każdym wierszu przycisk „Włóż do pudełka” to ikona ze strzałką (aria-label i podpowiedź); dotknięcie wiersza dalej otwiera podgląd części, a nazwa — kartę. |
| `rec-place` | `recovery.js:394` | zmieniona celowo (P4.5) | Główny przycisk karty Odzysku odkłada do miejsca wybranego na karcie miejsca albo do pierwszej propozycji; pudełko z przegródkami bez wskazanej — wspólne okno z rozwiniętą siatką; „nowe pudełko” — kreator. Zapis bez zmian (bez new_name), dymek „Odłożone” ma „Cofnij”. |
| `rec-remove-box` | `recovery.js:466` | zmieniona celowo (P3.14) | Odzysk: „Usuń to pudełko” (ostatnie, puste) to ikona kosza w nagłówku karty pudełka (aria-label i podpowiedź); bez pytania, jak dotąd (pudełko puste, można dodać z powrotem). |
| `rec-sel` | `recovery.js:442` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `rec-sel-all` | `recovery.js:443` | zmieniona celowo (P3.12) | Odzysk, sztuki do odłożenia: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `rec-sel-none` | `recovery.js:444` | zmieniona celowo (P3.12) | Odzysk, sztuki do odłożenia: „Zaznacz widoczne” i „Odznacz” to jedno pole zaznaczenia głównego (selectAll w core.js); puste pole woła akcję „wszystkie”, pole z zaznaczeniem — „żadne”. |
| `rec-skip` | `recovery.js:388` | zmieniona celowo (P3.12) | Odzysk: przycisk „Następna” w nagłówku zniknął jako dubel „Pomiń” z karty; na karcie bieżącej sztuki jest jeden „Następna”. Ta sama czynność. |

**Formularze** (2)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `rec-add-box` | `recovery.js:122` | bez zmian |  |
| `rec-box-slots` | `recovery.js:114` | bez zmian |  |

**Teksty (klucze)**: 55 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `rec.alts` | `recovery.js:264` | usunięta celowo (Napis „Inne propozycje:” — żetony innych propozycji Odzysku przeszły do okna miejsca („Inne…”).) | propozycja P4.5 |
| `rec.ask_all` | `recovery.js:189` | zmieniona celowo (P3.15) | „Zapytaj asystenta o pudełka dla wszystkich (n)” → „Dobierz pudełka (n)”. |
| `rec.ask_running` | `recovery.js:186` | zmieniona celowo (P3.15) | „Asystent ocenia: 3 z 40 — przerwij” → „Przerwij (3 z 40)”. |
| `rec.ask_sel` | `recovery.js:189` | zmieniona celowo (P3.15) | „Zapytaj asystenta o pudełka dla zaznaczonych (n)” → „Dobierz pudełka (n)”. |
| `rec.many_plan` | `recovery.js:161` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `rec.new_board` | `recovery.js:290` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). Etap 3B: „Dodaj płytkę z kamery” → „Dodaj płytkę”. |
| `rec.new_box` | `recovery.js:245` | usunięta celowo („Nowe pudełko „NAZWA”” na żetonie Odzysku — propozycja nowego pudełka to wiersz „Dodaj pudełko” z nazwą (kreator).) | propozycja P4.5 |
| `rec.next_one` | `recovery.js:289` | zmieniona celowo (P3.2) | Nazwy: przycisk tylko pokazuje następną sztukę, nie odkłada niczego, więc „Odłóż” było mylące (reguła 7). |
| `rec.place` | `recovery.js:308` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `rec.place_to` | `recovery.js:266` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `rec.remove_box` | `recovery.js:96` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `rec.skip` | `recovery.js:268` | zmieniona celowo (P3.12) | Odzysk: przyciski „Pomiń” i „Następna” scalone w jedno „Następna” (rec.next_one) na karcie. |

### Projekty

Pliki: `assembly.js`, `hub.js`, `pick.js`, `projboard.js`, `projects.js`, `projwork.js`.

**Ekrany (adresy)** (5)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `assembly` | `hub.js:201` | bez zmian | adres #/project/<nr>/assembly |
| `pick` | `hub.js:199` | bez zmian | adres #/project/<nr>/pick |
| `project` | `hub.js:203` | bez zmian | adres #/project/<nr> |
| `projects` | `hub.js:204` | bez zmian | adres #/projects |
| `shopping` | `hub.js:205` | bez zmian | adres #/shopping |

**Okna** (17)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `asm-parts` | `assembly.js:373` | bez zmian |  |
| `pl-link` | `projects.js:224` | usunięta celowo (Pozycja projektu, „Wskaż część”: wspólne okno „Wskaż część” (choose-part); puste pole pokazuje dostępne części i kandydatów (do ośmiu, reszta po zawężeniu), „Odepnij część” stoi nad listą.) | propozycja P4.3 |
| `pl-menu` | `projects.js:240` | bez zmian |  |
| `proj-delete` | `projects.js:263` | bez zmian |  |
| `proj-form` | `projects.js:212` | bez zmian |  |
| `proj-import` | `projects.js:257` | bez zmian |  |
| `proj-more` | `projects.js:233` | usunięta celowo (Okno „Więcej działań projektu” zastąpiło standardowe menu „⋯ Więcej: projekt” przy przycisku „Zbieram części”; wszystkie jego czynności są w menu.) | propozycja P3.11 |
| `cover` | `projwork.js:261` | bez zmian |  |
| `pw-conflict` | `projwork.js:308` | bez zmian |  |
| `pw-link` | `projwork.js:329` | bez zmian |  |
| `pw-map` | `projwork.js:286` | bez zmian |  |
| `pw-move` | `projwork.js:312` | bez zmian |  |
| `pw-photo-to` | `projwork.js:262` | zmieniona celowo (P4.2) | Okno „Dodaj zdjęcie” do projektu dostaje numer zdjęcia z listy zdjęć stołu, więc pole „Z14” nie jest już w nim potrzebne (numer wpisuje się w polu szukania okna zdjęć stołu). |
| `pw-rev-confirm` | `projwork.js:274` | bez zmian |  |
| `pw-rev-note` | `projwork.js:278` | bez zmian |  |
| `pw-rupload` | `projwork.js:296` | bez zmian |  |
| `pw-upload` | `projwork.js:316` | bez zmian |  |

**Czynności** (50)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `asm-done-next` | `assembly.js:347` | bez zmian |  |
| `asm-follow` | `assembly.js:349` | bez zmian |  |
| `asm-go` | `assembly.js:346` | bez zmian |  |
| `asm-move` | `assembly.js:348` | bez zmian |  |
| `asm-parts` | `assembly.js:350` | bez zmian |  |
| `asm-toggle` | `assembly.js:342` | bez zmian |  |
| `pick-deduct` | `pick.js:178` | bez zmian |  |
| `pick-scan` | `pick.js:174` | bez zmian |  |
| `pick-stop` | `pick.js:177` | bez zmian |  |
| `pb-fold` | `projboard.js:174` | zmieniona celowo (P3.15) | Nagłówek bloku projektu to jeden przycisk zwijania (wzór nagłówka sekcji z karty części); czynność ta sama. |
| `pb-fold-all` | `projboard.js:179` | bez zmian |  |
| `pb-parts` | `projboard.js:189` | bez zmian |  |
| `pb-reset` | `projboard.js:194` | zmieniona celowo (P3.11) | „Przywróć układ bloków” stoi w menu „⋯ Więcej: projekt” (tylko w widoku Tablica), nie w oknie; czynność ta sama. |
| `pb-wide` | `projboard.js:184` | bez zmian |  |
| `proj-layout` | `projboard.js:171` | bez zmian |  |
| `pl-link` | `projects.js:341` | zmieniona celowo (P4.3) | Otwiera wspólne okno „Wskaż część” zamiast osobnego okna z filtrem po całej liście. |
| `pl-link-to` | `projects.js:342` | usunięta celowo (Powiązanie linii projektu z częścią (i odłączenie) to dotknięcie wiersza wspólnego okna „Wskaż część” albo „Odepnij część”; to samo żądanie zapisu.) | propozycja P4.3 |
| `pl-menu` | `projects.js:352` | bez zmian |  |
| `pl-remove` | `projects.js:353` | bez zmian |  |
| `pl-status` | `projects.js:347` | bez zmian |  |
| `proj-delete` | `projects.js:336` | zmieniona celowo (P3.11) | „Usuń projekt…” wyszło z okna edycji do menu „⋯ Więcej: projekt” (ostatnie, czerwone, pod kreską); otwiera to samo okno z przepisaniem nazwy. |
| `proj-edit` | `projects.js:335` | bez zmian |  |
| `proj-more` | `projects.js:351` | zmieniona celowo (P3.11) | Przycisk „⋯” strony projektu otwiera teraz menu zamiast okna; stara nazwa czynności zostaje jako zapis, który otwiera to samo menu. |
| `proj-new` | `projects.js:334` | bez zmian |  |
| `proj-recheck` | `projects.js:340` | zmieniona celowo (P3.11) | „Sprawdź z magazynem” przeszło z okna „Więcej działań projektu” do menu „⋯ Więcej: projekt”; czynność ta sama. |
| `proj-state` | `projects.js:337` | bez zmian |  |
| `shop-copy` | `projects.js:365` | bez zmian |  |
| `shop-prices` | `projects.js:359` | bez zmian |  |
| `cover-clear` | `projwork.js:423` | zmieniona celowo (P3.1) | Usunięcie okładki projektu wymaga drugiego stuknięcia. |
| `cover-set` | `projwork.js:419` | zmieniona celowo (P3.14) | Projekt: „Użyj jako okładki” przy rysunku płytki to ikona na rysunku; to samo okno okładki ma „Użyj rysunku jako okładki”. |
| `cover-sheet` | `projwork.js:418` | bez zmian |  |
| `pw-draft` | `projwork.js:412` | zmieniona celowo (P3.11) | „Rozpisz z asystentem” (dawniej „Poproś asystenta o rozpisanie”) przeszło z okna do menu „⋯ Więcej: projekt”; zleca to samo żądanie. |
| `pw-file-remove` | `projwork.js:428` | bez zmian |  |
| `pw-link-edit` | `projwork.js:474` | bez zmian |  |
| `pw-link-new` | `projwork.js:473` | bez zmian |  |
| `pw-link-remove` | `projwork.js:475` | bez zmian |  |
| `pw-map` | `projwork.js:453` | bez zmian |  |
| `pw-move` | `projwork.js:464` | bez zmian |  |
| `pw-move-yes` | `projwork.js:465` | bez zmian |  |
| `pw-overwrite` | `projwork.js:458` | bez zmian |  |
| `pw-photo-add` | `projwork.js:434` | zmieniona celowo (P4.2) | Projekt, zdjęcia: „Dodaj zdjęcie z kamery” otwiera najpierw okno „Zdjęcia stołu” (siatka miniatur, szukanie po numerze), a dopiero potem „Do projektu” z wybranym numerem zamiast ręcznego wpisywania „Z14”. |
| `pw-photo-remove` | `projwork.js:435` | zmieniona celowo (P3.14) | Zdjęcie w projekcie: ikona „Usuń z projektu” ma teraz kosz zamiast krzyżyka (zdjęcie zostaje w kamerze); nadal wymaga drugiego stuknięcia. |
| `pw-photo-to` | `projwork.js:440` | bez zmian |  |
| `pw-refresh` | `projwork.js:417` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `pw-repo-reload` | `projwork.js:452` | bez zmian |  |
| `pw-rev` | `projwork.js:441` | bez zmian |  |
| `pw-rev-note` | `projwork.js:451` | bez zmian |  |
| `pw-rev-yes` | `projwork.js:442` | bez zmian |  |
| `pw-rupload` | `projwork.js:454` | zmieniona celowo (P3.12) | Blok „Pliki” z repozytorium ma jeden przycisk „Wgraj plik” w nagłówku (jak bez repozytorium), nie drugi na dole. |
| `pw-upload` | `projwork.js:427` | bez zmian |  |

**Formularze** (13)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `asm-parts` | `assembly.js:388` | bez zmian |  |
| `pick-number` | `pick.js:169` | zmieniona celowo (P3.7) | Błąd zaznaczenia części pokazuje czerwony dymek zamiast karty „błąd” nad listą, a drugie wysłanie tego samego formularza jest ignorowane. |
| `pl-add` | `projects.js:297` | bez zmian |  |
| `pl-edit` | `projects.js:302` | bez zmian |  |
| `proj-delete` | `projects.js:318` | bez zmian |  |
| `proj-form` | `projects.js:282` | bez zmian |  |
| `proj-import` | `projects.js:307` | bez zmian |  |
| `pw-link` | `projwork.js:398` | bez zmian |  |
| `pw-map` | `projwork.js:362` | bez zmian |  |
| `pw-photo-to` | `projwork.js:347` | bez zmian |  |
| `pw-rev-note` | `projwork.js:358` | bez zmian |  |
| `pw-rupload` | `projwork.js:371` | bez zmian |  |
| `pw-upload` | `projwork.js:383` | bez zmian |  |

**Teksty (klucze)**: 280 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `cover.remove` | `projwork.js:231` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `cover.removed` | `projwork.js:424` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `pb.drag` | `projboard.js:135` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `pb.drop_top` | `projboard.js:143` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `pb.narrow` | `projboard.js:128` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `pb.reset` | `projboard.js:32` | zmieniona celowo (P3.14) | „Przywróć domyślny układ bloków” → „Przywróć układ bloków”: pozycja menu „⋯ Więcej: projekt”. |
| `pb.wide` | `projboard.js:128` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `pick.open` | `projboard.js:153` | zmieniona celowo (P3.14) | „Zbieram” → „Zbieram części”: przycisk główny strony projektu ma być czasownikiem z rzeczą. |
| `pl.line_removed` | `projects.js:356` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `proj.line_more` | `projects.js:99` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `proj.more` | `projboard.js:154` | zmieniona celowo (P3.11) | „Więcej działań projektu” → „Więcej: projekt”: nazwa menu „⋯” jak na karcie części. |
| `proj.none` | `projects.js:126` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `proj.remove_line` | `projects.js:252` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `proj.unlink` | `projects.js:229` | zmieniona celowo (P3.14) | „Odepnij — dopasuj znowu po nazwie” → „Odepnij część”: napis ma być czasownikiem i rzeczą, reszta zdania poszła do podpowiedzi. |
| `pw.draft` | `projects.js:236` | zmieniona celowo (P3.14) | „Poproś asystenta o rozpisanie” → „Rozpisz z asystentem”: pozycja menu „⋯ Więcej: projekt”. |
| `pw.file_kind` | `projwork.js:300` | zmieniona celowo (P3.2) | Nazwy: „Co to jest” zostaje wolne dla jednego znaczenia; rodzaj pliku nazywa się „Rodzaj pliku” (reguła 6). |
| `pw.file_removed` | `projwork.js:432` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `pw.link_removed` | `projwork.js:477` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `pw.mark_ordered` | `projwork.js:168` | zmieniona celowo (P3.14) | „Oznacz płytkę jako zamówioną” → „Oznacz jako zamówioną”: 3 słowa. |
| `pw.move` | `projwork.js:120` | zmieniona celowo (P3.14) | „Przenieś pliki do repozytorium ({n})” → „Przenieś pliki ({n})”: napis przycisku ma 2–3 słowa. |
| `pw.photo_removed` | `projwork.js:438` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `pw.rev_record` | `projwork.js:277` | zmieniona celowo (P3.2) | Nazwy: zapis to „Zapisz”, a przycisk, który tylko zamyka okno, to „Zamknij” (reguła 2). |

### Kamera stołu

Pliki: `cam-core.js`, `cam-live.js`, `cam-photos.js`, `cam-recovery.js`, `cam-settings.js`, `cam-window.js`, `camera.js`, `hub.js`, `phonecam.js`, `viewfinder.js`.

**Ekrany (adresy)** (6)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `module/camera/live` | `camera.js:30` | bez zmian | adres #/module/camera/live |
| `module/camera/photo` | `camera.js:27` | bez zmian | adres #/module/camera/photo |
| `module/camera/photos` | `camera.js:26` | bez zmian | adres #/module/camera/photos |
| `module/camera/recovery` | `camera.js:28` | bez zmian | adres #/module/camera/recovery |
| `module/camera/settings` | `camera.js:29` | bez zmian | adres #/module/camera/settings |
| `module/camera` | `hub.js:104` | bez zmian | adres #/module/camera |

**Okna** (8)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `cam-compare` | `camera.js:144` | bez zmian |  |
| `cam-log` | `camera.js:146` | bez zmian |  |
| `cam-markboard` | `camera.js:136` | bez zmian |  |
| `cam-newboard` | `camera.js:131` | bez zmian |  |
| `cam-preset-save` | `camera.js:140` | bez zmian |  |
| `cam-summary` | `camera.js:145` | bez zmian |  |
| `cs-add` | `camera.js:147` | bez zmian |  |
| `vf-pick` | `viewfinder.js:52` | zmieniona celowo (P4.1) | Okno wyboru kamery stołu otwiera się już tylko z przycisku „Zdjęcie” ekranu Dodaj; pudełko, część, pozycja zamówienia i rzecz wybierają kamerę wierszem wspólnego okna wyboru zdjęcia i od razu dostają wizjer. |

**Czynności** (89)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `cam-af` | `cam-live.js:426` | bez zmian |  |
| `cam-ex-mode` | `cam-live.js:455` | bez zmian |  |
| `cam-exposure` | `cam-live.js:449` | bez zmian |  |
| `cam-grid` | `cam-live.js:409` | bez zmian |  |
| `cam-home` | `cam-live.js:423` | bez zmian |  |
| `cam-home-save` | `cam-live.js:424` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `cam-img-reset` | `cam-live.js:465` | bez zmian |  |
| `cam-mode` | `cam-live.js:425` | bez zmian |  |
| `cam-move` | `cam-live.js:419` | bez zmian |  |
| `cam-preset` | `cam-live.js:469` | bez zmian |  |
| `cam-rotate` | `cam-live.js:433` | bez zmian |  |
| `cam-rotate-step` | `cam-live.js:427` | bez zmian |  |
| `cam-send` | `cam-live.js:448` | bez zmian |  |
| `cam-shoot` | `cam-live.js:439` | bez zmian |  |
| `cam-step` | `cam-live.js:418` | bez zmian |  |
| `cam-switch` | `cam-live.js:399` | bez zmian |  |
| `cam-tool` | `cam-live.js:406` | bez zmian |  |
| `cam-vzoom` | `cam-live.js:408` | bez zmian |  |
| `cam-wb` | `cam-live.js:461` | bez zmian |  |
| `cam-window` | `cam-live.js:407` | bez zmian |  |
| `cam-wz` | `cam-live.js:440` | bez zmian |  |
| `cam-del-one` | `cam-photos.js:341` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `cam-del-sel` | `cam-photos.js:340` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `cam-f-cam` | `cam-photos.js:332` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `cam-f-clear` | `cam-photos.js:336` | bez zmian |  |
| `cam-f-has` | `cam-photos.js:334` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `cam-f-kind` | `cam-photos.js:333` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `cam-f-when` | `cam-photos.js:335` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `cam-markers-clear` | `cam-photos.js:362` | bez zmian |  |
| `cam-open-folder` | `cam-photos.js:357` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `cam-ptool` | `cam-photos.js:361` | bez zmian |  |
| `cam-quick` | `cam-photos.js:363` | bez zmian |  |
| `cam-restore` | `cam-photos.js:353` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `cam-sel` | `cam-photos.js:338` | bez zmian |  |
| `cam-sel-clear` | `cam-photos.js:339` | bez zmian |  |
| `cam-send-extra` | `cam-photos.js:370` | zmieniona celowo (P3.11) | Zdjęcie w kamerze: „Ujęcie do #n” przeszło do menu „⋯ Więcej: zdjęcie”; wysyła to samo żądanie. |
| `cam-showwz` | `cam-photos.js:337` | bez zmian |  |
| `cam-trash-empty` | `cam-photos.js:347` | zmieniona celowo (P3.1) | Opróżnienie kosza używa wspólnego mechanizmu drugiego stuknięcia, odpornego na odświeżanie ekranu. |
| `cam-trash-mode` | `cam-photos.js:346` | zmieniona celowo (P3.5) | Powrót z kosza zdjęć to wspólny link „Wróć” na początku wiersza nawigacji (nadal przełącza widok kosza), zamiast przycisku „← Wróć do zdjęć” po prawej. |
| `cam-undo-gallery` | `cam-photos.js:342` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `rec2-askcancel` | `cam-recovery.js:320` | bez zmian |  |
| `rec2-asksave` | `cam-recovery.js:321` | bez zmian |  |
| `rec2-asktool` | `cam-recovery.js:317` | bez zmian |  |
| `rec2-bag` | `cam-recovery.js:324` | bez zmian |  |
| `rec2-board` | `cam-recovery.js:315` | bez zmian |  |
| `rec2-delq` | `cam-recovery.js:332` | zmieniona celowo (P3.1) | Usunięcie pytania przy płytce wymaga drugiego stuknięcia. |
| `rec2-fit` | `cam-recovery.js:318` | bez zmian |  |
| `rec2-join` | `cam-recovery.js:323` | bez zmian |  |
| `rec2-k` | `cam-recovery.js:316` | bez zmian |  |
| `rec2-remove` | `cam-recovery.js:333` | zmieniona celowo (P3.1) | Usunięcie płytki z odzysku używa wspólnego mechanizmu drugiego stuknięcia. |
| `rec2-skip` | `cam-recovery.js:325` | bez zmian |  |
| `rec2-store` | `cam-recovery.js:322` | bez zmian |  |
| `rec2-unskip` | `cam-recovery.js:331` | bez zmian |  |
| `rec2-whole` | `cam-recovery.js:319` | bez zmian |  |
| `cs-add` | `cam-settings.js:228` | bez zmian |  |
| `cs-addtab` | `cam-settings.js:229` | bez zmian |  |
| `cs-dir-pick` | `cam-settings.js:216` | bez zmian |  |
| `cs-edit` | `cam-settings.js:204` | bez zmian |  |
| `cs-help` | `cam-settings.js:227` | bez zmian |  |
| `cs-move` | `cam-settings.js:205` | bez zmian |  |
| `cs-pick` | `cam-settings.js:230` | bez zmian |  |
| `cs-preset-del` | `cam-settings.js:220` | zmieniona celowo (P3.1) | Usunięcie zapisanego ustawienia obrazu wymaga drugiego stuknięcia. |
| `cs-probe` | `cam-settings.js:231` | bez zmian |  |
| `cs-remove` | `cam-settings.js:210` | zmieniona celowo (P3.1) | Usunięcie kamery używa wspólnego mechanizmu drugiego stuknięcia. |
| `grid` | `cam-window.js:57` | bez zmian | bez wpisu w tabeli czynności (obsługa w osobnym oknie) |
| `in` | `cam-window.js:56` | bez zmian | bez wpisu w tabeli czynności (obsługa w osobnym oknie) |
| `one` | `cam-window.js:55` | bez zmian | bez wpisu w tabeli czynności (obsługa w osobnym oknie) |
| `out` | `cam-window.js:54` | bez zmian | bez wpisu w tabeli czynności (obsługa w osobnym oknie) |
| `cam-compare` | `camera.js:218` | bez zmian |  |
| `cam-copy` | `camera.js:212` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `cam-log` | `camera.js:214` | bez zmian |  |
| `cam-markboard` | `camera.js:216` | zmieniona celowo (P3.11) | Zdjęcie w kamerze: „Płytka do odzysku” przeszło do menu „⋯ Więcej: zdjęcie”; otwiera to samo okno. |
| `cam-newboard` | `camera.js:215` | bez zmian |  |
| `cam-open` | `camera.js:211` | bez zmian |  |
| `cam-preset-save` | `camera.js:217` | bez zmian |  |
| `cam-undo` | `camera.js:213` | zmieniona celowo (P3.7) | Wynik tej czynności (udało się albo błąd) pojawia się jako dymek na dole zamiast w pasku stanu kamery; pełny zapis nadal jest w „Log”. |
| `rec2-summary` | `camera.js:219` | bez zmian |  |
| `pcam-cancel` | `phonecam.js:143` | bez zmian |  |
| `pcam-shutter` | `phonecam.js:145` | bez zmian |  |
| `pcam-switch` | `phonecam.js:146` | bez zmian |  |
| `pcam-zoom` | `phonecam.js:144` | bez zmian |  |
| `vf-add` | `viewfinder.js:421` | bez zmian |  |
| `vf-back` | `viewfinder.js:423` | zmieniona celowo (P3.5) | Przycisk cofania w oknie ma jeden wygląd i jedno słowo „Wstecz”, stoi w tym samym miejscu (lewy górny róg okna, naprzeciw krzyżyka) i wraca do swojego poprzedniego kroku; gdy w oknie są niezapisane zmiany, najpierw pyta „Odrzucić zmiany?”. |
| `vf-cancel` | `viewfinder.js:424` | bez zmian |  |
| `vf-crop` | `viewfinder.js:420` | bez zmian |  |
| `vf-open` | `viewfinder.js:422` | bez zmian |  |
| `vf-shoot` | `viewfinder.js:426` | bez zmian |  |
| `vf-window` | `viewfinder.js:425` | bez zmian |  |
| `vf-zoom` | `viewfinder.js:427` | bez zmian |  |

**Formularze** (8)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `cs-addurl` | `cam-settings.js:190` | bez zmian |  |
| `cs-addusb` | `cam-settings.js:185` | bez zmian |  |
| `cs-cam` | `cam-settings.js:170` | bez zmian |  |
| `cs-dir` | `cam-settings.js:175` | bez zmian |  |
| `cs-grid` | `cam-settings.js:179` | bez zmian |  |
| `cam-markboard` | `camera.js:160` | bez zmian |  |
| `cam-newboard` | `camera.js:151` | bez zmian |  |
| `cam-preset-save` | `camera.js:166` | bez zmian |  |

**Teksty (klucze)**: 398 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `cam.back_photos` | `cam-photos.js:126` | zmieniona celowo (P3.5) | Powrót z kosza zdjęć używa wspólnego słowa „Wróć”. (zastąpiona przez: common.back_page) |
| `cam.copy` | `cam-core.js:156` | zmieniona celowo (P3.14) | „kopiuj” → „Kopiuj”: przycisk w pasku stanu kamery pisany wielką literą jak inne. |
| `cam.done` | `cam-live.js:186` | zmieniona celowo (P3.2) | Nazwy: zapis to „Zapisz”, a przycisk, który tylko zamyka okno, to „Zamknij” (reguła 2). |
| `cam.open` | `cam-core.js:186` | zmieniona celowo (P3.14) | „otwórz” → „Otwórz”: przycisk w pasku stanu kamery pisany wielką literą jak inne. |
| `cam.preset_save` | `cam-live.js:122` | zmieniona celowo (P3.14) | „zapisz bieżące” → „Zapisz bieżące” (ikona plusa zamiast znaku „+” w napisie). |
| `cam.send_add` | `cam-live.js:354` | zmieniona celowo (P3.14) | „wyślij do Dodaj” → „Wyślij do Dodaj”: przycisk w pasku stanu kamery pisany wielką literą. |
| `cam.tip.marker` | `cam-live.js:38` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `cam.to_add` | `cam-live.js:156` | zmieniona celowo (P3.14) | „Do Dodaj (asystent rozpozna)” → „Do Dodaj”; dopisek jest w podpowiedzi przycisku. |
| `cam.u.marker_del` | `cam-live.js:322` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `cam.u.marker_del_n` | `cam-photos.js:288` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `cam.u.markers_clear` | `cam-photos.js:362` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `cs.remove` | `cam-settings.js:50` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `cs.removed` | `cam-settings.js:213` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `rec2.new_board` | `cam-recovery.js:77` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `rec2.new_board_hint` | `cam-recovery.js:78` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `rec2.remove` | `cam-recovery.js:169` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `rec2.stage.rejected` | `cam-recovery.js:99` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |

### Tester układów

Pliki: `hub.js`, `tester.js`.

**Ekrany (adresy)** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `module/tester` | `hub.js:105` | bez zmian | adres #/module/tester |

**Czynności** (20)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `tst-cancel` | `tester.js:1034` | bez zmian |  |
| `tst-chip` | `tester.js:1003` | bez zmian |  |
| `tst-comp-open` | `tester.js:1044` | bez zmian |  |
| `tst-component` | `tester.js:1021` | zmieniona celowo (P3.7) | Błąd uruchomienia testera pokazuje czerwony dymek zamiast czerwonej linijki nad zakładkami; ta sama czynność nie ruszy drugi raz, a „Anuluj” działa przez cały bieg. |
| `tst-device` | `tester.js:1006` | bez zmian |  |
| `tst-flash` | `tester.js:1059` | zmieniona celowo (P3.1) | Wgranie firmware pyta w oknie aplikacji, co się stanie, i rusza dopiero z przycisku „Wgraj firmware”. |
| `tst-identify` | `tester.js:1015` | zmieniona celowo (P3.7) | Błąd uruchomienia testera pokazuje czerwony dymek zamiast czerwonej linijki nad zakładkami; ta sama czynność nie ruszy drugi raz, a „Anuluj” działa przez cały bieg. |
| `tst-info` | `tester.js:1013` | bez zmian |  |
| `tst-live` | `tester.js:1048` | bez zmian |  |
| `tst-memdl` | `tester.js:1026` | bez zmian |  |
| `tst-memsize` | `tester.js:1022` | zmieniona celowo (P3.1) | Próba rozmiaru pamięci pyta w oknie aplikacji, co się stanie, i rusza dopiero z przycisku „Zapisz do kości”. |
| `tst-open` | `tester.js:1035` | bez zmian |  |
| `tst-pins` | `tester.js:1004` | bez zmian |  |
| `tst-pins2` | `tester.js:1005` | bez zmian |  |
| `tst-probe` | `tester.js:1052` | zmieniona celowo (P3.7) | Błąd sondowania pokazuje czerwony dymek zamiast czerwonej linijki w ustawieniach testera. |
| `tst-rc1` | `tester.js:1049` | bez zmian |  |
| `tst-reload` | `tester.js:1068` | bez zmian |  |
| `tst-setup` | `tester.js:1012` | bez zmian |  |
| `tst-tab` | `tester.js:995` | bez zmian |  |
| `tst-test` | `tester.js:1014` | zmieniona celowo (P3.7) | Błąd uruchomienia testera pokazuje czerwony dymek zamiast czerwonej linijki nad zakładkami; ta sama czynność nie ruszy drugi raz, a „Anuluj” działa przez cały bieg. |

**Teksty (klucze)**: 6 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `tst.reload` | `tester.js:895` | zmieniona celowo (P3.15) | „Wczytaj bibliotekę układów od nowa” → „Wczytaj bibliotekę”. |

### Tester akumulatorów

Pliki: `battery.js`, `hub.js`.

**Ekrany (adresy)** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `module/battery` | `hub.js:106` | bez zmian | adres #/module/battery |

**Okna** (3)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `bat-model` | `battery.js:543` | bez zmian |  |
| `bat-stop` | `battery.js:555` | bez zmian |  |
| `bat-type` | `battery.js:528` | bez zmian |  |

**Czynności** (14)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `bat-cable-ref` | `battery.js:649` | bez zmian |  |
| `bat-clear` | `battery.js:693` | bez zmian |  |
| `bat-detect` | `battery.js:697` | bez zmian |  |
| `bat-force` | `battery.js:647` | bez zmian |  |
| `bat-manual` | `battery.js:685` | bez zmian |  |
| `bat-mode` | `battery.js:648` | bez zmian |  |
| `bat-model` | `battery.js:684` | bez zmian |  |
| `bat-pick` | `battery.js:660` | bez zmian |  |
| `bat-quick` | `battery.js:663` | bez zmian |  |
| `bat-sd-check` | `battery.js:662` | bez zmian |  |
| `bat-sd-start` | `battery.js:661` | bez zmian |  |
| `bat-stop` | `battery.js:686` | bez zmian |  |
| `bat-stop-yes` | `battery.js:687` | bez zmian |  |
| `bat-type` | `battery.js:683` | bez zmian |  |

**Formularze** (5)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `bat-model` | `battery.js:634` | bez zmian |  |
| `bat-pack` | `battery.js:615` | bez zmian |  |
| `bat-src` | `battery.js:613` | bez zmian |  |
| `bat-start` | `battery.js:614` | bez zmian |  |
| `bat-type` | `battery.js:623` | bez zmian |  |

**Teksty (klucze)**: 153 kluczy użytych w tym ekranie.

Wszystkie bez zmian.

### Ustawienia

Pliki: `github-settings.js`, `hub.js`, `modules.js`, `settings.js`, `welcome.js`.

**Ekrany (adresy)** (10)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `assistant` | `hub.js:211` | bez zmian | adres #/assistant |
| `history` | `hub.js:212` | bez zmian | adres #/history |
| `settings` | `hub.js:209` | bez zmian | adres #/settings |
| `welcome` | `hub.js:210` | bez zmian | adres #/welcome |
| `settings/assistant` | `settings.js:571` | bez zmian | adres #/settings/assistant |
| `settings/data` | `settings.js:571` | bez zmian | adres #/settings/data |
| `settings/look` | `settings.js:571` | bez zmian | adres #/settings/look |
| `settings/modules` | `settings.js:571` | bez zmian | adres #/settings/modules |
| `settings/storage` | `settings.js:571` | bez zmian | adres #/settings/storage |
| `settings/suppliers` | `settings.js:571` | bez zmian | adres #/settings/suppliers |

**Okna** (1)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `rate-all` | `settings.js:879` | bez zmian |  |

**Czynności** (48)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `gh-remove` | `github-settings.js:49` | zmieniona celowo (P3.1) | Usunięcie klucza GitHub wymaga drugiego stuknięcia. |
| `gh-test` | `github-settings.js:52` | bez zmian |  |
| `bench-assign` | `modules.js:166` | bez zmian |  |
| `bench-code` | `modules.js:160` | bez zmian |  |
| `bench-forget` | `modules.js:182` | zmieniona celowo (P3.1) | Odłączenie stanowiska używa wspólnego mechanizmu drugiego stuknięcia, odpornego na odświeżanie ekranu. |
| `bench-unassign` | `modules.js:175` | bez zmian |  |
| `jump-modules` | `modules.js:192` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `mod-enable` | `modules.js:153` | bez zmian |  |
| `mod-old` | `modules.js:159` | zmieniona celowo (P3.15) | Przycisk „Moduły bez stanowiska (stary sposób)” stał się rozwijanym nagłówkiem „Stary sposób: adres i klucz”; czynność ta sama. |
| `mod-pairing` | `modules.js:188` | bez zmian |  |
| `mod-retry` | `modules.js:158` | bez zmian |  |
| `ai-base` | `settings.js:1006` | zmieniona celowo (P3.15) | Przycisk „Pokaż/Ukryj” instrukcji bazowych zniknął: rozwija się sam nagłówek karty „Instrukcje bazowe”; czynność ta sama. |
| `ast-datasheets` | `settings.js:1011` | bez zmian |  |
| `ast-run` | `settings.js:1007` | bez zmian |  |
| `hist-actor` | `settings.js:1064` | bez zmian |  |
| `hist-all` | `settings.js:1068` | zmieniona celowo (P3.12) | W Historii części dawny przycisk „Wszystkie części” i znaczek „Tylko #id” to jeden przycisk: znaczek z „×”. |
| `hist-more` | `settings.js:1067` | bez zmian |  |
| `hist-order` | `settings.js:1066` | bez zmian |  |
| `hist-undo` | `settings.js:1069` | zmieniona celowo (P3.14) | W Historii „Cofnij” w każdym wierszu to cicha ikona ze strzałką; czytnik ekranu słyszy „Cofnij zmianę z {data}”; żądanie to samo. |
| `hist-what` | `settings.js:1065` | bez zmian |  |
| `inv-cat` | `settings.js:1028` | bez zmian |  |
| `inv-cat-mode` | `settings.js:1029` | bez zmian |  |
| `inv-sec-del` | `settings.js:1027` | zmieniona celowo (P3.1) | Po usunięciu działu pojawia się dymek „Cofnij” (sprawdzone: cofnięcie przywraca też pudełka). |
| `inv-undo` | `settings.js:1030` | usunięta celowo (Wiersz „Cofnij” w kartach kategorii i działów zastąpił dymek „Zapisano” z przyciskiem „Cofnij” (ta sama partia w Historii).) | propozycja P3.12 |
| `jobs-filter` | `settings.js:979` | bez zmian |  |
| `jobs-more` | `settings.js:980` | bez zmian |  |
| `jump` | `settings.js:981` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `price-off` | `settings.js:998` | zmieniona celowo (P3.12) | „Nie używaj” i „Używaj” to jeden przełącznik „Używaj”; wciśnięty wywołuje to samo żądanie co dawne „Nie używaj”. |
| `price-on` | `settings.js:1002` | zmieniona celowo (P3.12) | „Nie używaj” i „Używaj” to jeden przełącznik „Używaj”; niewciśnięty wywołuje to samo żądanie co dawne „Używaj”. |
| `price-up` | `settings.js:991` | bez zmian |  |
| `rate-all-ask` | `settings.js:1058` | bez zmian |  |
| `rate-all-yes` | `settings.js:1059` | bez zmian |  |
| `rate-unrated` | `settings.js:1054` | bez zmian |  |
| `recbox-add` | `settings.js:1016` | bez zmian |  |
| `recbox-remove` | `settings.js:1020` | bez zmian |  |
| `recbox-save` | `settings.js:1021` | bez zmian |  |
| `restore-cancel` | `settings.js:1026` | bez zmian |  |
| `set-bench` | `settings.js:1050` | bez zmian |  |
| `set-pcam` | `settings.js:1040` | bez zmian |  |
| `set-text` | `settings.js:1046` | bez zmian |  |
| `set-theme` | `settings.js:1041` | bez zmian |  |
| `sup-enable` | `settings.js:986` | bez zmian |  |
| `sup-test` | `settings.js:982` | bez zmian |  |
| `welcome-back` | `welcome.js:61` | zmieniona celowo (P3.5) | Przycisk „Wstecz” na ekranie powitalnym ma wspólny wygląd i słowo, jako pierwszy w rzędzie przycisków kroku. |
| `welcome-finish` | `welcome.js:63` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |
| `welcome-later` | `welcome.js:62` | bez zmian |  |
| `welcome-next` | `welcome.js:60` | zmieniona celowo (P3.12) | Przycisk „Pomiń” w nagłówku powitania był drugim „Dalej” i zniknął; „Dalej” zostało jedno, główne. |
| `welcome-start` | `welcome.js:67` | bez zmian |  |

**Formularze** (18)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `gh-token` | `github-settings.js:41` | bez zmian |  |
| `module` | `modules.js:141` | bez zmian |  |
| `ai-engine` | `settings.js:893` | bez zmian |  |
| `ai-key` | `settings.js:898` | zmieniona celowo (P3.1) | Enter w polu klucza zapisuje klucz; „Usuń klucz” jest osobnym przyciskiem z drugim stuknięciem (dawniej Enter kasował zapisany klucz). |
| `ai-schedule` | `settings.js:905` | bez zmian |  |
| `ai-user` | `settings.js:971` | bez zmian |  |
| `inv-approx` | `settings.js:926` | bez zmian |  |
| `inv-cat-merge` | `settings.js:953` | zmieniona celowo (P3.1) | Po scaleniu kategorii pojawia się dymek „Cofnij”. |
| `inv-cat-move` | `settings.js:937` | bez zmian |  |
| `inv-cat-new` | `settings.js:929` | bez zmian |  |
| `inv-cat-rename` | `settings.js:933` | bez zmian |  |
| `inv-cat-section` | `settings.js:941` | bez zmian |  |
| `inv-codes` | `settings.js:919` | bez zmian |  |
| `inv-levels` | `settings.js:916` | bez zmian |  |
| `inv-sec` | `settings.js:945` | bez zmian |  |
| `inv-sec-new` | `settings.js:949` | bez zmian |  |
| `restore` | `settings.js:958` | bez zmian |  |
| `supplier` | `settings.js:885` | bez zmian |  |

**Teksty (klucze)**: 398 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `ast.api_key_clear` | `settings.js:224` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `bench.old_hide` | `modules.js:136` | zmieniona celowo (P3.15) | Napis „Ukryj stary sposób” nie jest używany: nagłówek rozwija się stałym napisem, stan mówi aria-expanded. |
| `bench.old_show` | `modules.js:136` | zmieniona celowo (P3.15) | „Moduły bez stanowiska (stary sposób: adres i klucz)” → „Stary sposób: adres i klucz”: krótszy nagłówek rozwijany. |
| `bench.remove_dev` | `modules.js:60` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `hist.newest_first` | `settings.js:849` | zmieniona celowo (P3.15) | Przełącznik porządku w Historii ma stały napis „Najstarsze najpierw”, stan mówi aria-pressed. |
| `hist.removed` | `settings.js:776` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `hist.to_part` | `settings.js:853` | zmieniona celowo (P3.5) | Przycisk „Wróć do karty” w Historii jednej części zastąpił wspólny link „Wróć” z powrotem do karty. (zastąpiona przez: common.back_page) |
| `hist.what.removed` | `settings.js:848` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `pw.gh_test` | `github-settings.js:29` | zmieniona celowo (P3.14) | „Sprawdź” → „Sprawdź połączenie”: ta sama nazwa co przy dostawcach. |
| `pw.remove` | `github-settings.js:29` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `set.ai.hide` | `settings.js:179` | zmieniona celowo (P3.15) | Napis „Ukryj” instrukcji bazowych nie jest używany: rozwijany nagłówek ma stały napis. |
| `set.ai.show` | `settings.js:179` | zmieniona celowo (P3.15) | Napis „Pokaż” instrukcji bazowych nie jest używany: rozwijany nagłówek ma stały napis. |
| `set.home.key_bad` | `settings.js:613` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `set.inv.bags_title` | `settings.js:319` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `set.inv.create` | `settings.js:386` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `set.inv.new` | `settings.js:418` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `set.inv.undo_hint` | `settings.js:294` | zmieniona celowo (P3.12) | Zdanie nad wierszem „Cofnij” w ustawieniach magazynu nie jest już potrzebne: „Cofnij” jest w dymku. |
| `set.look.camera_precise_hint` | `settings.js:567` | zmieniona celowo (P8D.5) | Podpowiedź mówiła o kaflu „Zdjęcie z telefonu”, którego na komputerze już nie ma (etap 8D, 2026-11-27); teraz wskazuje przycisk „Zrób zdjęcie” na telefonie. Sens bez zmian. |
| `set.look.camera_system_hint` | `settings.js:567` | zmieniona celowo (P8D.5) | Podpowiedź mówiła o kaflu „Zdjęcie z telefonu”, którego na komputerze już nie ma (etap 8D, 2026-11-27); teraz wskazuje przycisk „Zrób zdjęcie” na telefonie. Sens bez zmian. |
| `set.prices.off` | `settings.js:165` | zmieniona celowo (P3.12) | Napis „Nie używaj” nie jest używany: jeden przełącznik „Używaj”. |
| `set.store.remove_last` | `settings.js:287` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `set.sup.disable` | `modules.js:129` | zmieniona celowo (P3.12) | Napis „Wyłącz” dostawcy i modułu nie jest używany: przełącznik „Włączony” z aria-pressed. |
| `set.sup.enable` | `modules.js:129` | zmieniona celowo (P3.12) | Napis „Włącz” dostawcy i modułu nie jest używany: przełącznik „Włączony” z aria-pressed. |
| `welcome.finish` | `welcome.js:55` | zmieniona celowo (P3.2) | Nazwy: ostatni krok powitania nic nie zapisuje, więc nazywa się „Zacznij”, nie „Gotowe” (reguła 2). |

### Powłoka (menu, pasek, wspólne)

Pliki: `core.js`, `hub.js`.

**Ekrany (adresy)** (3)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `module` | `hub.js:207` | bez zmian | adres #/module/<x> |
| `notfound` | `hub.js:223` | bez zmian |  |
| `soon` | `hub.js:220` | bez zmian | adres #/soon/<x> |

**Okna** (2)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `find-filters` | `hub.js:86` | bez zmian |  |
| `more` | `hub.js:79` | bez zmian |  |

**Czynności** (11)

| Nazwa | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `back` | `hub.js:683` | zmieniona celowo (P3.5) | „Wróć” na pełnych ekranach cofa do strony, z której przyszedłeś, tylko gdy w tej karcie jest wcześniejsza strona huba (numer w historii); przy bezpośrednim linku, kodzie QR albo wejściu z innej witryny prowadzi do stałego rodzica (np. Szukaj części), zamiast wychodzić z aplikacji. |
| `clear` | `hub.js:672` | bez zmian |  |
| `find-add-manual` | `hub.js:671` | zmieniona celowo (P3.10) | Szukaj, pusty wynik: „Dodaj „…”” jest jedynym przyciskiem głównym ekranu; ta sama akcja. |
| `lang` | `hub.js:679` | bez zmian |  |
| `more-menu` | `hub.js:691` | bez zmian |  |
| `rail` | `hub.js:688` | bez zmian |  |
| `sheet-close` | `hub.js:687` | zmieniona celowo (P3.3) | Okno, w którym coś wpisano i nie zapisano, pyta „Odrzucić zmiany?” przy kliknięciu w tło, krzyżyku, Escape, przeciągnięciu w dół i zmianie strony; przycisk „Anuluj” w oknie i zapis zamykają jak dotąd. |
| `skip` | `hub.js:690` | bez zmian |  |
| `theme` | `hub.js:673` | bez zmian |  |
| `toast-close` | `hub.js:692` | bez zmian |  |
| `undo-batch` | `hub.js:694` | bez zmian | nazwa składana w kodzie lub wywoływana bez przycisku |

**Teksty (klucze)**: 57 kluczy użytych w tym ekranie.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `chip.holds` | `core.js:257` | zmieniona celowo (P6.2) | „N rzeczy w środku” przestało być znaczkiem wiersza; to zwykły szary tekst „zawiera N” pod nazwą (klucz row.holds). (zastąpiona przez: row.holds) |
| `common.tap_again` | `core.js:365` | zmieniona celowo (P3.2) | Nazwy: usuwanie to zawsze „Usuń” (po angielsku „Delete”), „Odrzuć” tylko przy propozycji asystenta (reguła 1). |
| `notfound.back` | `hub.js:406` | zmieniona celowo (P3.14) | „Wróć do szukania części” → „Szukaj części”: nazwa jak w menu „Szukaj części”. |
| `theme.toggle` | `hub.js:253` | zmieniona celowo (P6.5) | Podpis szybkiego przełącznika motywu w menu bocznym mówi teraz, na który motyw przełączy („Przełącz na jasny motyw” / „Przełącz na ciemny motyw”) zamiast ogólnego „Jasny / ciemny” — etap 6B, 2026-11-26. Klucz został w plikach tekstów. |
| `tip.box` | `core.js:213` | zmieniona celowo (P3.2) | Nazwy: miejsce przechowywania to „pudełko”, nie „pojemnik” (reguła 4). |
| `tip.loose` | `core.js:219` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |

### Tylko w plikach tłumaczeń (bez użycia w kodzie)

**Teksty (klucze)**: 99 kluczy.

| Klucz | Gdzie w starym | Stan | Uwaga |
| --- | --- | --- | --- |
| `add.place.btn` | `i18n/en.json:1221` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `add.place.hint` | `i18n/en.json:1226` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `manual.box_other` | `i18n/en.json:324` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `thing.box_new` | `i18n/en.json:1123` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |
| `thing.box_pick` | `i18n/en.json:1118` | zmieniona celowo (P3.2) | Nazwy: wkładanie, przenoszenie, brak pudełka i wybór pudełka mają po jednym słowie (reguła 7). |
| `wiz.new_for_piece` | `i18n/en.json:1843` | zmieniona celowo (P3.2) | Nazwy: przycisk tworzący rzecz to „Dodaj + rzecz”, tytuł okna to „Nowe …” (reguła 3). |

## Czego automat nie widzi

- Automat porównuje **nazwy** (ekranów, okien, czynności, formularzy, tekstów), a nie to, co dana czynność robi. Czynność o tej samej nazwie, ale z inną treścią, przejdzie bez ostrzeżenia — od tego są pary zrzutów i ręczne sprawdzenie po każdym etapie.
- Nazwy składane w kodzie z kawałków (np. `'tst-' + coś`, szablon `data-act="${…}"`) widać tylko wtedy, gdy ta sama nazwa występuje gdzieś w całości: w tabeli czynności, formularzy albo jako tekst w cudzysłowie. Lista miejsc, gdzie nazwa jest składana, jest niżej.
- Czynność wywołana z kodu bez przycisku (np. `ACTIONS['nazwa']()`, `dataset.act = …`) nie jest liczona jako „użyta”, ale jej definicja w tabeli jest liczona.
- Okno otwierane przez `state.sheet = {kind: zmienna}` (nazwa w zmiennej, nie w cudzysłowie) nie jest liczone jako „otwierane”; liczy się tylko wpis w tabeli okien i nazwy wpisane wprost.
- Nazwy ekranów bierze automat z funkcji rozpoznającej adres (`currentRoute`), z rysowania ekranu (`route.name === …`), z listy modułów stołu i z listy stron ustawień. Ekran dopisany innym sposobem (np. nowy plik z własnym nasłuchem `hashchange`) nie zostanie zauważony.
- Wgrywanie plików (`data-upload`, tabele `uploads`) nie jest spisywane — to osobny rodzaj elementu, poza zakresem tego spisu.
- Teksty modułu testera układów (funkcja `tt()`) przychodzą z serwera modułu przez API, nie z plików `i18n/*.json`, więc nie ma ich w spisie.
- Klucz tekstu liczy się jako użyty, gdy w kodzie występuje jako cały ciąg w cudzysłowie albo przez przedrostek składany w szablonie (`` `unit.state.${x}` `` obejmuje wszystkie klucze zaczynające się od `unit.state.`). Przedrostek obejmuje więc więcej kluczy, niż naprawdę wywoła.
- Nie sprawdzamy: stylów (CSS), wywołań serwera (API), kolejności elementów na ekranie, skrótów klawiszowych ani stanu zapamiętanego w przeglądarce.

Miejsca w starym interfejsie, gdzie nazwa czynności lub formularza jest składana w kodzie (automat zna je tylko z tabel i z nazw wpisanych wprost):

| Gdzie | Zapis w kodzie |
| --- | --- |
| `add.js:56` | `data-act="${act}"` |
| `add.js:64` | `data-act="${none}"` |
| `add.js:67` | `data-act="${all}"` |
| `boxes.js:588` | `data-act="${act}"` |
| `boxes.js:819` | `data-act="${act}"` |
| `boxes.js:825` | `data-act="${act}"` |
| `boxes.js:851` | `data-act="${pick}"` |
| `boxes.js:852` | `data-act="${clear}"` |
| `cam-photos.js:62` | `data-act="${act}"` |
| `core.js:266` | `data-act="${action.act}"` |
| `core.js:317` | `data-act="${esc(action.act)}"` |
| `hub.js:458` | `data-act="${CSS.escape(el.dataset.act)}"` |
| `inside.js:69` | `data-act="${act}"` |
| `recovery.js:151` | `data-act="${act}"` |
| `tester.js:717` | `data-act="${again[0]}"` |

Przedrostki kluczy tekstów składane w kodzie w starym interfejsie (59); każdy obejmuje wszystkie klucze o tym początku:

`asm.group.*` (7), `ast.state.*` (5), `ast.trigger.*` (2), `bat.mode.*` (4), `bat.pre.*` (8), `bat.type.*` (5), `bat.type_hint.*` (5), `cam.img.*` (4), `cam.kind_f.*` (7), `cam.mode.*` (2), `cam.mode_long.*` (2), `cam.ptip.*` (2), `cam.quick.*` (4), `cam.tip.*` (5), `cam.tool.*` (4), `cam.when.*` (3), `card.q.*` (4), `card.rating.*` (4), `card.src.*` (3), `cs.*` (59), `find.sort.*` (6), `find.tab.*` (3), `hist.actor.*` (5), `hist.actor_short.*` (3), `hist.entity.*` (13), `hist.field.*` (20), `hist.setting.*` (2), `hist.what.*` (4), `jobs.f.*` (5), `jobs.kind.*` (6), `jobs.state.*` (4), `label.tpl.*` (3), `lang.*` (3), `lists.*` (7), `module.*` (6), `mount.*` (4), `nav.*` (24), `nav.short.*` (9), `pb.*` (16), `pick.st.*` (7), `proj.dec.*` (4), `proj.st.*` (4), `proj.state.*` (4), `pw.kind.*` (11), `pw.link.*` (4), `pw.rev.*` (3), `rec2.stage.*` (5), `set.data.count.*` (8), `set.g.*` (6), `set.sec.mode.*` (2), `set.sup.field.*` (3), `set.sup.give.*` (5), `unit.kind.*` (8), `unit.outcome.*` (7), `unit.param.*` (22), `unit.src.*` (4), `unit.status.*` (5), `unit.tpl.*` (2), `welcome.*` (27)

## Nowe w hub2

Pozycje, które są tylko w nowym interfejsie (nie ma ich w starym).

**Ekrany (adresy)** (3)

| Nazwa | Gdzie w hub2 |
| --- | --- |
| `blog` | `hub.js:235` |
| `module/viewfinder` | `hub.js:123` |
| `start` | `hub.js:252` |

**Okna** (11)

| Nazwa | Gdzie w hub2 |
| --- | --- |
| `agent-key` | `settings.js:1015` |
| `choose-bench` | `choose-photo.js:219` |
| `choose-cat` | `choose-cat.js:157` |
| `choose-part` | `choose-part.js:107` |
| `choose-photo` | `choose-photo.js:218` |
| `choose-place` | `choose-place.js:503` |
| `choose-project` | `choose-project.js:72` |
| `order-arrive` | `add.js:2130` |
| `tst-confirm` | `tester.js:1110` |
| `tst-unit` | `tester.js:1106` |
| `whole-box` | `wholebox.js:237` |

**Czynności** (128)

| Nazwa | Gdzie w hub2 |
| --- | --- |
| `[^` | `card.js:636` |
| `agk-copy` | `settings.js:1217` |
| `agk-new` | `settings.js:1207` |
| `agk-revoke` | `settings.js:1221` |
| `ai-key-clear` | `settings.js:1247` |
| `asm-pick-json` | `assembly.js:370` |
| `asm-pick-svg` | `assembly.js:371` |
| `assistant` | `card.js:976` |
| `blog-copy` | `blog.js:91` |
| `blog-download` | `blog.js:98` |
| `blog-fresh` | `blog.js:87` |
| `blog-kind` | `blog.js:83` |
| `blog-mark` | `blog.js:66` |
| `cam-nav` | `camera.js:217` |
| `card-arrange` | `card.js:460` |
| `card-move-sec` | `card.js:462` |
| `ch-back` | `choose.js:214` |
| `ch-bench-more` | `choose-photo.js:270` |
| `ch-bench-pick` | `choose-photo.js:252` |
| `ch-bench-retry` | `choose-photo.js:276` |
| `ch-bench-use` | `choose-photo.js:265` |
| `ch-cat-assistant` | `choose-cat.js:234` |
| `ch-cat-new-close` | `choose-cat.js:259` |
| `ch-cat-new-open` | `choose-cat.js:253` |
| `ch-cat-pick` | `choose-cat.js:228` |
| `ch-cat-proposed` | `choose-cat.js:239` |
| `ch-cat-sec` | `choose-cat.js:246` |
| `ch-inline-other` | `choose-place.js:645` |
| `ch-inline-pick` | `choose-place.js:640` |
| `ch-part-extra` | `choose-part.js:127` |
| `ch-part-pick` | `choose-part.js:121` |
| `ch-photo-bench` | `choose-photo.js:243` |
| `ch-photo-cam` | `choose-photo.js:234` |
| `ch-photo-device` | `choose-photo.js:244` |
| `ch-project-new-close` | `choose-project.js:189` |
| `ch-project-new-open` | `choose-project.js:183` |
| `ch-project-none` | `choose-project.js:178` |
| `ch-project-pick` | `choose-project.js:171` |
| `chat-close` | `chat.js:2001` |
| `chat-confirm` | `chat.js:2036` |
| `chat-fix-close` | `chat.js:2099` |
| `chat-fix-do` | `chat.js:2093` |
| `chat-fix-no` | `chat.js:2094` |
| `chat-fix-review` | `chat.js:2092` |
| `chat-fix-skip` | `chat.js:2095` |
| `chat-job` | `chat.js:2050` |
| `chat-job-off` | `chat.js:2056` |
| `chat-link` | `chat.js:2103` |
| `chat-list` | `chat.js:2013` |
| `chat-mic` | `chat.js:2061` |
| `chat-new` | `chat.js:2002` |
| `chat-note` | `chat.js:2039` |
| `chat-note-off` | `chat.js:2044` |
| `chat-pick` | `chat.js:2019` |
| `chat-q-answer` | `chat.js:2075` |
| `chat-q-more` | `chat.js:2069` |
| `chat-q-other` | `chat.js:2080` |
| `chat-q-send` | `chat.js:2087` |
| `chat-q-skip` | `chat.js:2091` |
| `chat-q-undo` | `chat.js:2100` |
| `chat-qs-fold` | `chat.js:2068` |
| `chat-reject` | `chat.js:2037` |
| `chat-retry` | `chat.js:2034` |
| `chat-send` | `chat.js:2032` |
| `chat-stop` | `chat.js:2033` |
| `chat-stronger` | `chat.js:2035` |
| `chat-toggle` | `chat.js:1997` |
| `chat-undo` | `chat.js:2038` |
| `chat-win-reset` | `chat.js:2062` |
| `cover-photo` | `projwork.js:424` |
| `find-put-back` | `find.js:532` |
| `fix-answer` | `fixes.js:161` |
| `fix-undo` | `fixes.js:165` |
| `label-back` | `labels.js:212` |
| `manual-photo-add` | `add.js:2055` |
| `menu-close` | `menu.js:267` |
| `order-arrive-box` | `add.js:1766` |
| `order-arrive-each` | `add.js:1755` |
| `order-place` | `add.js:1767` |
| `pb-arrange` | `projboard.js:217` |
| `pbox-for-project` | `pbox.js:364` |
| `pbox-mark` | `pbox.js:362` |
| `pbox-new` | `pbox.js:386` |
| `pbox-other` | `pbox.js:392` |
| `pbox-put` | `pbox.js:376` |
| `pbox-unmark` | `pbox.js:363` |
| `pbox-unpack` | `pbox.js:365` |
| `pbox-unpack-end` | `pbox.js:370` |
| `pf-cat-pick` | `part-form.js:161` |
| `promote-cat-pick` | `inside.js:210` |
| `prop-approve-bare` | `add.js:1672` |
| `prop-place-approve` | `add.js:1695` |
| `prop-place-walk` | `add.js:1793` |
| `prop-prev-box` | `add.js:1698` |
| `prop-print-retry` | `add.js:1686` |
| `prop-put` | `add.js:1669` |
| `put-back` | `card.js:1008` |
| `qty-step` | `qty.js:75` |
| `rec-place-walk` | `recovery.js:421` |
| `rec2-order` | `cam-recovery.js:359` |
| `rec2-order-cancel` | `cam-recovery.js:371` |
| `send-discard` | `add.js:1866` |
| `send-retry` | `add.js:1865` |
| `set-motion` | `settings.js:1264` |
| `sheet-discard` | `hub.js:999` |
| `sheet-keep` | `hub.js:1012` |
| `shop-copy-lcsc` | `projects.js:392` |
| `shop-copy-tme` | `projects.js:391` |
| `shop-csv` | `projects.js:393` |
| `stale-reload` | `hub.js:1018` |
| `thing-shot-add` | `thing.js:358` |
| `to-project` | `choose-project.js:170` |
| `tst-confirm-yes` | `tester.js:1161` |
| `tst-save` | `tester.js:1170` |
| `tst-unit-pick` | `tester.js:1175` |
| `undo-local` | `hub.js:1020` |
| `wb-add` | `wholebox.js:368` |
| `wb-cancel` | `wholebox.js:382` |
| `wb-done` | `wholebox.js:383` |
| `wb-edit` | `wholebox.js:381` |
| `wb-fix` | `wholebox.js:370` |
| `wb-off` | `wholebox.js:420` |
| `wb-other` | `wholebox.js:408` |
| `wb-plain` | `wholebox.js:375` |
| `wb-preview` | `wholebox.js:395` |
| `wb-save` | `wholebox.js:384` |
| `wb-set` | `wholebox.js:369` |
| `wiz-leave` | `boxwizard.js:244` |

**Formularze** (6)

| Nazwa | Gdzie w hub2 |
| --- | --- |
| `agent-key` | `settings.js:1042` |
| `card-qty` | `card.js:893` |
| `chat-prices` | `settings.js:1101` |
| `chat-settings` | `settings.js:1086` |
| `choose-cat-new` | `choose-cat.js:196` |
| `choose-project-new` | `choose-project.js:157` |

**Teksty (klucze)** (588)

| Nazwa | Gdzie w hub2 |
| --- | --- |
| `a11y.part_peek` | `core.js:459` |
| `add.approve_all_where` | `add.js:2212` |
| `add.approve_bare` | `add.js:573` |
| `add.approve_put` | `add.js:533` |
| `add.approve_put_print` | `add.js:532` |
| `add.approve_put_print_tip` | `add.js:525` |
| `add.approve_put_tip` | `add.js:525` |
| `add.box.same_as_prev` | `add.js:374` |
| `add.label_failed` | `add.js:1461` |
| `add.label_later` | `add.js:1554` |
| `add.label_retry` | `add.js:1466` |
| `add.order.box_title` | `add.js:661` |
| `add.order.delete` | `add.js:820` |
| `add.order.each_own` | `add.js:2135` |
| `add.order.one_box` | `add.js:2136` |
| `add.order.place_menu` | `add.js:818` |
| `add.order.place_toast` | `add.js:677` |
| `add.order.project_of` | `choose-place.js:421` |
| `add.order.where_title` | `add.js:2132` |
| `add.phone.other` | `add.js:890` |
| `add.phone.take` | `add.js:887` |
| `add.reject_go` | `add.js:2198` |
| `add.reject_sel_go` | `add.js:2227` |
| `add.where_counts` | `add.js:1777` |
| `agk.address` | `settings.js:1023` |
| `agk.copied` | `settings.js:1218` |
| `agk.copy` | `settings.js:1022` |
| `agk.create` | `settings.js:1037` |
| `agk.done_title` | `settings.js:1017` |
| `agk.finish` | `settings.js:1027` |
| `agk.guide` | `settings.js:1026` |
| `agk.hint` | `settings.js:247` |
| `agk.last` | `settings.js:237` |
| `agk.name` | `settings.js:1031` |
| `agk.name_ph` | `settings.js:1031` |
| `agk.never` | `settings.js:237` |
| `agk.new` | `settings.js:249` |
| `agk.new_title` | `settings.js:1029` |
| `agk.none` | `settings.js:248` |
| `agk.once` | `settings.js:1018` |
| `agk.open` | `settings.js:238` |
| `agk.revoke` | `settings.js:244` |
| `agk.revoke_confirm` | `settings.js:1222` |
| `agk.revoked` | `settings.js:239` |
| `agk.revoked_toast` | `settings.js:1223` |
| `agk.scope` | `settings.js:1032` |
| `agk.scope_propose` | `i18n/en.json:3027` |
| `agk.scope_propose_hint` | `i18n/en.json:3029` |
| `agk.scope_read` | `i18n/en.json:3026` |
| `agk.scope_read_hint` | `i18n/en.json:3028` |
| `agk.secret` | `settings.js:1020` |
| `agk.title` | `settings.js:229` |
| `agk.unavailable` | `settings.js:230` |
| `blog.caption` | `blog.js:167` |
| `blog.copied` | `blog.js:94` |
| `blog.copy` | `blog.js:184` |
| `blog.download` | `blog.js:185` |
| `blog.entry` | `start.js:112` |
| `blog.export_failed` | `blog.js:117` |
| `blog.exported` | `blog.js:168` |
| `blog.f.*` | `blog.js:177` |
| `blog.f.bench` | `blog.js:177` |
| `blog.f.part` | `blog.js:177` |
| `blog.f.project` | `blog.js:177` |
| `blog.filter` | `blog.js:180` |
| `blog.hint` | `blog.js:179` |
| `blog.k.*` | `blog.js:168` |
| `blog.k.bench` | `blog.js:168` |
| `blog.k.part` | `blog.js:168` |
| `blog.k.project` | `blog.js:168` |
| `blog.mark` | `blog.js:39` |
| `blog.mark_photo` | `card.js:375` |
| `blog.marked` | `blog.js:79` |
| `blog.none` | `blog.js:187` |
| `blog.none_filtered` | `blog.js:187` |
| `blog.only_new` | `blog.js:182` |
| `blog.title` | `blog.js:179` |
| `blog.undo` | `blog.js:79` |
| `blog.unmark` | `blog.js:169` |
| `blog.unmarked` | `blog.js:79` |
| `boxes.fill` | `boxes.js:183` |
| `boxes.fill_kids` | `boxes.js:183` |
| `boxes.full_toggle` | `boxes.js:480` |
| `boxes.photo_toggle` | `boxes.js:436` |
| `boxes.to_put` | `boxes.js:289` |
| `boxes.unfold_all` | `boxes.js:340` |
| `cam.to_add_tip` | `cam-live.js:157` |
| `card.arrange` | `card.js:377` |
| `card.arrange_bar` | `card.js:442` |
| `card.arrange_down` | `cam-settings.js:41` |
| `card.arrange_up` | `cam-settings.js:40` |
| `card.ask_assistant` | `pins.js:86` |
| `card.assistant` | `card.js:157` |
| `card.assistant_tip` | `card.js:157` |
| `card.ast_stamp` | `add.js:281` |
| `card.ast_stamp_tip` | `add.js:281` |
| `card.checked_last` | `card.js:1025` |
| `card.checked_next` | `card.js:1029` |
| `card.datasheet_missing` | `card.js:676` |
| `card.datasheet_n` | `card.js:673` |
| `card.edit` | `card.js:643` |
| `card.job_busy` | `card.js:169` |
| `card.mark_checked_end` | `card.js:262` |
| `card.mark_checked_next` | `card.js:262` |
| `card.photo_tools` | `card.js:573` |
| `card.place_change` | `card.js:343` |
| `card.place_menu.add` | `card.js:351` |
| `card.place_menu.move` | `card.js:349` |
| `card.place_menu.unbox` | `card.js:350` |
| `card.place_take_out` | `card.js:338` |
| `card.put_back` | `card.js:1008` |
| `card.put_back_one` | `card.js:231` |
| `card.strip_label` | `card.js:255` |
| `card.strip_more` | `card.js:253` |
| `card.toolbar` | `card.js:712` |
| `chat.card.do` | `chat.js:314` |
| `chat.card.done` | `chat.js:319` |
| `chat.card.expired` | `chat.js:324` |
| `chat.card.expires` | `chat.js:303` |
| `chat.card.failed` | `chat.js:324` |
| `chat.card.issue` | `chat.js:321` |
| `chat.card.no` | `chat.js:315` |
| `chat.card.rejected` | `chat.js:324` |
| `chat.card.undo` | `chat.js:322` |
| `chat.card.undone` | `chat.js:324` |
| `chat.chip.assembly` | `chat.js:190` |
| `chat.chip.box` | `chat.js:186` |
| `chat.chip.filters` | `chat.js:199` |
| `chat.chip.find` | `chat.js:199` |
| `chat.chip.find_all` | `chat.js:198` |
| `chat.chip.item` | `chat.js:193` |
| `chat.chip.order` | `chat.js:194` |
| `chat.chip.part` | `chat.js:184` |
| `chat.chip.photo` | `chat.js:195` |
| `chat.chip.pick` | `chat.js:189` |
| `chat.chip.project` | `chat.js:191` |
| `chat.chip.screen` | `chat.js:201` |
| `chat.chip.unit` | `chat.js:185` |
| `chat.close` | `chat.js:992` |
| `chat.conv_count` | `chat.js:1048` |
| `chat.conv_untitled` | `chat.js:1047` |
| `chat.ctx_aria` | `chat.js:209` |
| `chat.err.api` | `chat.js:228` |
| `chat.err.auth` | `chat.js:36` |
| `chat.err.network` | `chat.js:1669` |
| `chat.err.not_ready` | `chat.js:1676` |
| `chat.err.note` | `chat.js:1726` |
| `chat.err.offline` | `chat.js:734` |
| `chat.err.overloaded` | `chat.js:36` |
| `chat.err.rate` | `chat.js:36` |
| `chat.escalated` | `chat.js:339` |
| `chat.hint_empty` | `chat.js:378` |
| `chat.history` | `chat.js:1010` |
| `chat.history_back` | `chat.js:1010` |
| `chat.history_empty` | `chat.js:1045` |
| `chat.history_title` | `chat.js:1001` |
| `chat.input_label` | `chat.js:1039` |
| `chat.input_ph` | `chat.js:869` |
| `chat.job.ask_note` | `chat.js:932` |
| `chat.job.box` | `card.js:140` |
| `chat.job.chips` | `chat.js:905` |
| `chat.job.datasheet` | `card.js:134` |
| `chat.job.note_cancel` | `chat.js:1030` |
| `chat.job.note_ph` | `chat.js:869` |
| `chat.job.pins` | `card.js:136` |
| `chat.job.rate` | `card.js:132` |
| `chat.job.rate_again` | `card.js:132` |
| `chat.job.review` | `card.js:130` |
| `chat.mic.denied` | `chat.js:1351` |
| `chat.mic.empty` | `chat.js:1385` |
| `chat.mic.failed` | `chat.js:1351` |
| `chat.mic.hearing` | `chat.js:1322` |
| `chat.mic.listening` | `chat.js:1322` |
| `chat.mic.nospeech` | `chat.js:1277` |
| `chat.mic.ph` | `chat.js:869` |
| `chat.mic.secs` | `chat.js:1332` |
| `chat.mic.start` | `chat.js:1323` |
| `chat.mic.stop` | `chat.js:1323` |
| `chat.mic.working` | `chat.js:869` |
| `chat.model.*` | `chat.js:283` |
| `chat.model.haiku` | `chat.js:283` |
| `chat.model.opus` | `chat.js:283` |
| `chat.model.sonnet` | `chat.js:283` |
| `chat.model_tip` | `chat.js:338` |
| `chat.new` | `chat.js:1009` |
| `chat.note_cancel` | `chat.js:1027` |
| `chat.note_mode` | `chat.js:1026` |
| `chat.note_open` | `chat.js:1025` |
| `chat.note_ph` | `chat.js:869` |
| `chat.note_tag` | `chat.js:349` |
| `chat.off.*` | `chat.js:817` |
| `chat.off.bench_claude` | `chat.js:817` |
| `chat.off.bench_offline` | `chat.js:817` |
| `chat.off.bench_old` | `chat.js:817` |
| `chat.off.disabled` | `chat.js:817` |
| `chat.off.engine` | `chat.js:817` |
| `chat.off.no_key` | `chat.js:817` |
| `chat.off.settings` | `chat.js:840` |
| `chat.off.store` | `chat.js:817` |
| `chat.off.unavailable` | `chat.js:819` |
| `chat.open` | `chat.js:992` |
| `chat.open_unread` | `chat.js:992` |
| `chat.q.answered` | `chat.js:471` |
| `chat.q.card_label` | `chat.js:457` |
| `chat.q.fab` | `chat.js:993` |
| `chat.q.failed` | `chat.js:471` |
| `chat.q.fewer` | `chat.js:425` |
| `chat.q.fix_title` | `chat.js:515` |
| `chat.q.from_external` | `chat.js:433` |
| `chat.q.gone` | `chat.js:420` |
| `chat.q.more` | `chat.js:426` |
| `chat.q.other` | `chat.js:451` |
| `chat.q.other_label` | `chat.js:454` |
| `chat.q.send` | `chat.js:455` |
| `chat.q.skip` | `chat.js:459` |
| `chat.q.src_api` | `chat.js:434` |
| `chat.q.src_mcp` | `chat.js:434` |
| `chat.q.title` | `chat.js:588` |
| `chat.q.undo` | `chat.js:473` |
| `chat.q.undo_what` | `chat.js:473` |
| `chat.retry` | `chat.js:355` |
| `chat.screen.*` | `chat.js:201` |
| `chat.screen.add` | `chat.js:201` |
| `chat.screen.assistant` | `chat.js:201` |
| `chat.screen.boxes` | `chat.js:201` |
| `chat.screen.find` | `chat.js:201` |
| `chat.screen.history` | `chat.js:201` |
| `chat.screen.manual` | `chat.js:201` |
| `chat.screen.module` | `chat.js:201` |
| `chat.screen.notfound` | `chat.js:201` |
| `chat.screen.other` | `chat.js:201` |
| `chat.screen.projects` | `chat.js:201` |
| `chat.screen.recovery` | `chat.js:201` |
| `chat.screen.series` | `chat.js:201` |
| `chat.screen.settings` | `chat.js:201` |
| `chat.screen.shopping` | `chat.js:201` |
| `chat.screen.soon` | `chat.js:201` |
| `chat.screen.sort` | `chat.js:201` |
| `chat.screen.welcome` | `chat.js:201` |
| `chat.send` | `chat.js:1033` |
| `chat.spend` | `chat.js:984` |
| `chat.spend_free` | `chat.js:984` |
| `chat.spend_over` | `chat.js:818` |
| `chat.status.loading` | `chat.js:791` |
| `chat.status.remote` | `chat.js:790` |
| `chat.status.stopping` | `chat.js:783` |
| `chat.status.think` | `chat.js:365` |
| `chat.status.tool` | `chat.js:786` |
| `chat.status.wait` | `chat.js:787` |
| `chat.stop` | `chat.js:1036` |
| `chat.stopped_tag` | `chat.js:340` |
| `chat.stronger` | `chat.js:342` |
| `chat.tier.*` | `chat.js:338` |
| `chat.tier.careful` | `chat.js:338` |
| `chat.tier.design` | `chat.js:338` |
| `chat.tier.fast` | `chat.js:338` |
| `chat.title` | `chat.js:1001` |
| `chat.win.drag` | `chat.js:1017` |
| `chat.win.reset` | `chat.js:1101` |
| `chat.win.reset_tip` | `chat.js:1014` |
| `choose.bench.empty` | `choose-photo.js:168` |
| `choose.bench.hub_copy` | `choose-photo.js:183` |
| `choose.bench.more` | `choose-photo.js:174` |
| `choose.bench.no_match` | `choose-photo.js:170` |
| `choose.bench.retry` | `choose-photo.js:166` |
| `choose.bench.search` | `choose-photo.js:185` |
| `choose.bench.search_ph` | `choose-photo.js:185` |
| `choose.bench.title` | `choose-photo.js:181` |
| `choose.bench.use` | `choose-photo.js:187` |
| `choose.cat.change` | `choose-cat.js:63` |
| `choose.cat.create` | `choose-cat.js:151` |
| `choose.cat.created` | `choose-cat.js:190` |
| `choose.cat.new` | `choose-cat.js:163` |
| `choose.cat.no_match` | `choose-cat.js:112` |
| `choose.cat.proposed` | `choose-cat.js:132` |
| `choose.cat.required` | `card.js:867` |
| `choose.cat.search` | `choose-cat.js:169` |
| `choose.cat.title` | `choose-cat.js:165` |
| `choose.cat.top` | `choose-cat.js:146` |
| `choose.part.pick` | `choose-part.js:55` |
| `choose.part.search` | `choose-part.js:88` |
| `choose.part.title` | `choose-part.js:110` |
| `choose.photo.bench` | `choose-photo.js:96` |
| `choose.photo.bench_sub` | `choose-photo.js:96` |
| `choose.photo.cam` | `choose-photo.js:79` |
| `choose.photo.title` | `choose-photo.js:92` |
| `choose.place.here` | `choose-place.js:284` |
| `choose.place.known` | `choose-place.js:141` |
| `choose.place.last` | `choose-place.js:143` |
| `choose.place.no_match` | `choose-place.js:456` |
| `choose.place.no_more` | `choose-place.js:224` |
| `choose.place.other` | `choose-place.js:286` |
| `choose.place.other_place` | `add.js:392` |
| `choose.place.other_shown` | `choose-place.js:242` |
| `choose.place.proposed` | `choose-place.js:477` |
| `choose.place.search` | `choose-place.js:515` |
| `choose.place.similar` | `choose-place.js:180` |
| `choose.place.why_category` | `add.js:2049` |
| `choose.project.added` | `choose-project.js:146` |
| `choose.project.added_new` | `choose-project.js:146` |
| `choose.project.create` | `choose-project.js:66` |
| `choose.project.new` | `choose-project.js:85` |
| `choose.project.new_name` | `choose-project.js:64` |
| `choose.project.no_match` | `choose-project.js:56` |
| `choose.project.none` | `choose-project.js:56` |
| `choose.project.qty` | `choose-project.js:79` |
| `choose.project.search` | `choose-project.js:82` |
| `choose.project.sentence` | `choose-project.js:78` |
| `choose.project.title` | `choose-project.js:77` |
| `common.back` | `core.js:164` |
| `common.back_page` | `core.js:169` |
| `common.call_off` | `pins.js:101` |
| `common.select_visible` | `core.js:400` |
| `common.selected_n` | `core.js:400` |
| `common.tap_again_add_box` | `i18n/en.json:2281` |
| `common.tap_again_approve` | `add.js:1769` |
| `cs.preset_del` | `cam-settings.js:79` |
| `find.list_off` | `find.js:332` |
| `find.tab_off` | `find.js:298` |
| `fix.add` | `fixes.js:86` |
| `fix.becomes` | `fixes.js:90` |
| `fix.block` | `fixes.js:156` |
| `fix.changes` | `fixes.js:92` |
| `fix.close` | `chat.js:505` |
| `fix.do` | `chat.js:513` |
| `fix.done` | `fixes.js:108` |
| `fix.done_plain` | `fixes.js:109` |
| `fix.empty` | `fixes.js:88` |
| `fix.no` | `chat.js:513` |
| `fix.note` | `chat.js:520` |
| `fix.position` | `chat.js:518` |
| `fix.ready` | `chat.js:503` |
| `fix.ready_stats` | `chat.js:504` |
| `fix.refused` | `fixes.js:109` |
| `fix.review` | `chat.js:496` |
| `fix.review_label` | `chat.js:502` |
| `fix.skip` | `chat.js:524` |
| `fix.source` | `fixes.js:75` |
| `fix.summary` | `chat.js:495` |
| `fix.title` | `fixes.js:143` |
| `fix.undone` | `fixes.js:128` |
| `hist.entity.assistant_question` | `settings.js:899` |
| `hist.question` | `settings.js:899` |
| `hist.undo_row` | `settings.js:1004` |
| `ictest.as` | `ictest.js:15` |
| `ictest.more` | `ictest.js:32` |
| `ictest.no_chip` | `ictest.js:15` |
| `ictest.older` | `ictest.js:31` |
| `ictest.test_again` | `ictest.js:35` |
| `ictest.title` | `ictest.js:37` |
| `ictest.unit` | `ictest.js:16` |
| `ictest.v.*` | `ictest.js:18` |
| `ictest.v.bad` | `ictest.js:18` |
| `ictest.v.good` | `ictest.js:18` |
| `ictest.v.unknown` | `ictest.js:18` |
| `jobs.kind.recovery` | `settings.js:309` |
| `lists.fix_proposals` | `find.js:331` |
| `manual.add_next_tip` | `add.js:1090` |
| `manual.direct_hint` | `add.js:1137` |
| `manual.direct_next` | `add.js:1137` |
| `manual.direct_save` | `add.js:1137` |
| `manual.done_assistant` | `add.js:1101` |
| `manual.missing` | `add.js:1144` |
| `manual.missing_box` | `i18n/en.json:2817` |
| `manual.missing_join` | `add.js:1144` |
| `manual.missing_name` | `i18n/en.json:2816` |
| `manual.missing_section` | `i18n/en.json:2818` |
| `manual.photo_add` | `add.js:1114` |
| `manual.preview_direct` | `add.js:1137` |
| `manual.preview_review` | `add.js:1138` |
| `manual.save_existing` | `add.js:1136` |
| `manual.save_existing_next` | `add.js:1136` |
| `manual.waits` | `add.js:1415` |
| `menu.assistant_off` | `card.js:166` |
| `menu.assistant_review` | `card.js:130` |
| `menu.ic_test` | `card.js:367` |
| `menu.inside_add` | `card.js:371` |
| `menu.inside_promote` | `inside.js:43` |
| `menu.label` | `boxes.js:477` |
| `menu.more_asm` | `assembly.js:242` |
| `menu.more_box` | `boxes.js:471` |
| `menu.more_order` | `add.js:802` |
| `menu.more_part` | `card.js:362` |
| `menu.more_photo` | `blog.js:46` |
| `menu.more_pins` | `pins.js:111` |
| `menu.more_place` | `add.js:380` |
| `menu.more_project` | `projboard.js:50` |
| `menu.more_proposal` | `add.js:536` |
| `menu.more_unit` | `units.js:186` |
| `menu.to_project` | `card.js:368` |
| `nav.add_waiting` | `hub.js:347` |
| `nav.short.start` | `hub.js:345` |
| `nav.start` | `hub.js:279` |
| `out.failed` | `outbox-hub.js:127` |
| `out.queued` | `outbox-hub.js:125` |
| `out.sending_pct` | `outbox-hub.js:128` |
| `out.sent_row` | `outbox-hub.js:126` |
| `pb.arrange` | `projboard.js:56` |
| `pb.arrange_bar` | `projboard.js:178` |
| `pb.arrange_done` | `projboard.js:178` |
| `pbox.box_title` | `pbox.js:193` |
| `pbox.line_elsewhere` | `pbox.js:269` |
| `pbox.line_in_box` | `pbox.js:267` |
| `pbox.line_missing` | `pbox.js:270` |
| `pbox.line_partly` | `pbox.js:268` |
| `pbox.marked` | `pbox.js:157` |
| `pbox.marked_none` | `pbox.js:158` |
| `pbox.menu_change` | `pbox.js:140` |
| `pbox.menu_mark` | `pbox.js:139` |
| `pbox.menu_unmark` | `pbox.js:141` |
| `pbox.moved` | `pbox.js:354` |
| `pbox.new` | `pbox.js:299` |
| `pbox.now_box` | `pbox.js:101` |
| `pbox.now_project` | `pbox.js:101` |
| `pbox.other` | `pbox.js:304` |
| `pbox.other_title` | `pbox.js:349` |
| `pbox.pick_none` | `choose-project.js:83` |
| `pbox.pick_sentence` | `choose-project.js:78` |
| `pbox.pick_title` | `choose-project.js:77` |
| `pbox.put` | `pbox.js:298` |
| `pbox.sum_title` | `pbox.js:256` |
| `pbox.summary` | `pbox.js:251` |
| `pbox.summary_elsewhere` | `pbox.js:253` |
| `pbox.summary_missing` | `pbox.js:254` |
| `pbox.summary_partly` | `pbox.js:252` |
| `pbox.tag` | `pbox.js:131` |
| `pbox.tag_none` | `pbox.js:131` |
| `pbox.tag_short` | `boxes.js:265` |
| `pbox.target_box` | `pbox.js:92` |
| `pbox.target_full` | `pbox.js:94` |
| `pbox.target_new` | `pbox.js:93` |
| `pbox.target_none` | `pbox.js:90` |
| `pbox.unmarked` | `pbox.js:213` |
| `pbox.unpack` | `boxes.js:519` |
| `pbox.unpack_empty` | `pbox.js:321` |
| `pbox.unpack_n` | `pbox.js:318` |
| `pbox.used` | `pbox.js:305` |
| `pf.more` | `part-form.js:107` |
| `proj.add` | `projects.js:144` |
| `proj.delete_go` | `projects.js:294` |
| `proj.import_go` | `projects.js:289` |
| `proj.unlink_tip` | `projects.js:248` |
| `pw.gh_remove` | `github-settings.js:29` |
| `pw.link_remove_btn` | `projwork.js:344` |
| `pw.new_build_btn` | `projwork.js:173` |
| `pw.photo_remove` | `projwork.js:193` |
| `pw.rev_note_aria` | `projwork.js:166` |
| `qty.kind` | `qty.js:31` |
| `qty.some_hint` | `qty.js:35` |
| `rec.pick_first` | `recovery.js:296` |
| `rec2.order` | `cam-recovery.js:156` |
| `rec2.order_appear` | `cam-recovery.js:162` |
| `rec2.order_cancel` | `cam-recovery.js:152` |
| `rec2.order_cancelled` | `cam-recovery.js:373` |
| `rec2.order_engine` | `cam-recovery.js:362` |
| `rec2.order_failed` | `cam-recovery.js:155` |
| `rec2.order_nokey` | `cam-recovery.js:164` |
| `rec2.order_off` | `cam-recovery.js:163` |
| `rec2.order_ordered` | `cam-recovery.js:151` |
| `rec2.order_poll` | `cam-recovery.js:163` |
| `rec2.order_running` | `cam-recovery.js:154` |
| `row.holds` | `core.js:486` |
| `set.chat.enabled` | `settings.js:279` |
| `set.chat.hint` | `settings.js:278` |
| `set.chat.limit` | `settings.js:280` |
| `set.chat.limit_hint` | `settings.js:282` |
| `set.chat.model_careful` | `i18n/en.json:2661` |
| `set.chat.model_careful_hint` | `i18n/en.json:2662` |
| `set.chat.model_design` | `i18n/en.json:2663` |
| `set.chat.model_design_hint` | `i18n/en.json:2664` |
| `set.chat.model_fast` | `i18n/en.json:2659` |
| `set.chat.model_fast_hint` | `i18n/en.json:2660` |
| `set.chat.models` | `settings.js:284` |
| `set.chat.models_hint` | `settings.js:286` |
| `set.chat.notes` | `settings.js:302` |
| `set.chat.notes_hint` | `settings.js:303` |
| `set.chat.price_cache_read` | `i18n/en.json:2670` |
| `set.chat.price_cache_write` | `i18n/en.json:2671` |
| `set.chat.price_incomplete` | `settings.js:1111` |
| `set.chat.price_input` | `i18n/en.json:2668` |
| `set.chat.price_output` | `i18n/en.json:2669` |
| `set.chat.prices` | `settings.js:294` |
| `set.chat.prices_hint` | `settings.js:295` |
| `set.chat.repo` | `settings.js:288` |
| `set.chat.repo_hint` | `settings.js:290` |
| `set.chat.title` | `settings.js:254` |
| `set.chat.unavailable` | `settings.js:255` |
| `set.chat.usage` | `settings.js:298` |
| `set.chat.usage_hint` | `settings.js:301` |
| `set.chat.usage_none` | `settings.js:300` |
| `set.chat.usage_row` | `settings.js:273` |
| `set.chat.usage_total` | `settings.js:299` |
| `set.home.check_modules` | `settings.js:751` |
| `set.inv.mode` | `settings.js:499` |
| `set.look.fixed` | `settings.js:663` |
| `set.look.motion` | `settings.js:686` |
| `set.look.motion_hint` | `settings.js:687` |
| `set.look.motion_none` | `settings.js:736` |
| `set.look.motion_off` | `settings.js:689` |
| `set.look.motion_system` | `settings.js:688` |
| `set.look.system_now_dark` | `settings.js:664` |
| `set.look.system_now_light` | `settings.js:664` |
| `set.sec.add` | `settings.js:557` |
| `set.sec.deleted` | `settings.js:1255` |
| `set.sup.on` | `modules.js:129` |
| `sheet.discard_body` | `hub.js:697` |
| `sheet.discard_nav` | `hub.js:697` |
| `sheet.discard_no` | `hub.js:699` |
| `sheet.discard_q` | `hub.js:696` |
| `sheet.discard_yes` | `hub.js:698` |
| `shell.new_badge` | `hub.js:293` |
| `shell.open_old` | `hub.js:260` |
| `shop.copy_lcsc` | `projects.js:223` |
| `shop.copy_tme` | `projects.js:222` |
| `shop.csv` | `projects.js:224` |
| `shop.hint` | `projects.js:226` |
| `shop.needed` | `projects.js:210` |
| `shop.none` | `projects.js:215` |
| `shop.nothing_missing` | `projects.js:217` |
| `shop.shop` | `projects.js:215` |
| `shop.stock` | `projects.js:211` |
| `shop.to_buy` | `projects.js:212` |
| `stale.reload` | `lazy.js:61` |
| `stale.reloading` | `lazy.js:65` |
| `stale.unsaved` | `lazy.js:61` |
| `start.add_photo` | `start.js:114` |
| `start.all_parts` | `start.js:71` |
| `start.boxes` | `start.js:73` |
| `start.nothing` | `start.js:89` |
| `start.parts` | `start.js:73` |
| `start.recent` | `start.js:101` |
| `start.recent_none` | `start.js:102` |
| `start.title` | `start.js:119` |
| `start.w.*` | `start.js:95` |
| `start.w.assistant` | `start.js:95` |
| `start.w.queue` | `start.js:95` |
| `start.w.recovery` | `start.js:95` |
| `start.waiting` | `start.js:90` |
| `theme.to_dark` | `core.js:327` |
| `theme.to_light` | `core.js:327` |
| `thing.discard_slot_tip` | `thing.js:188` |
| `thing.hold_tip` | `thing.js:190` |
| `thing.shot_src` | `thing.js:361` |
| `tst.confirm_flash` | `tester.js:1101` |
| `tst.confirm_memsize` | `tester.js:1100` |
| `tst.confirm_title` | `tester.js:1112` |
| `tst.save_note` | `tester.js:678` |
| `tst.save_pick` | `tester.js:653` |
| `tst.save_row` | `tester.js:679` |
| `tst.save_title` | `tester.js:678` |
| `tst.save_to` | `tester.js:653` |
| `tst.saved_at` | `tester.js:651` |
| `tst.saved_toast` | `tester.js:670` |
| `tst.unit_none` | `tester.js:1108` |
| `tst.unit_note` | `tester.js:1106` |
| `tst.unit_title` | `tester.js:1106` |
| `unit.add_units` | `units.js:80` |
| `unit.add_units_title` | `units.js:278` |
| `unit.how_many_new` | `units.js:281` |
| `unit.kind.ic_test` | `units.js:42` |
| `wb.add` | `add.js:880` |
| `wb.badge` | `wholebox.js:324` |
| `wb.corners_unset` | `wholebox.js:338` |
| `wb.done` | `wholebox.js:217` |
| `wb.error_set` | `wholebox.js:138` |
| `wb.fix` | `wholebox.js:216` |
| `wb.handle` | `wholebox.js:161` |
| `wb.handle1` | `wholebox.js:161` |
| `wb.help` | `wholebox.js:222` |
| `wb.label` | `wholebox.js:34` |
| `wb.load_failed` | `wholebox.js:208` |
| `wb.off` | `wholebox.js:233` |
| `wb.off_done` | `wholebox.js:357` |
| `wb.other` | `wholebox.js:232` |
| `wb.photo_alt` | `wholebox.js:224` |
| `wb.pick_note` | `wholebox.js:104` |
| `wb.pick_title` | `wholebox.js:104` |
| `wb.plain` | `wholebox.js:344` |
| `wb.preview` | `wholebox.js:231` |
| `wb.preview_alt` | `wholebox.js:215` |
| `wb.preview_hint` | `wholebox.js:214` |
| `wb.problem` | `wholebox.js:197` |
| `wb.save` | `wholebox.js:229` |
| `wb.saved` | `wholebox.js:389` |
| `wb.stage` | `wholebox.js:223` |
| `wb.thing_set` | `wholebox.js:329` |
| `wb.title` | `wholebox.js:113` |
| `wb.upload_failed` | `outbox-hub.js:189` |
