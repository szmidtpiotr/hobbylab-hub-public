# Przyciski w Hubie 2 — spis, zasady i plan zmian ekran po ekranie (etap 3B)

Dokument etapu 3B planu `docs/PLAN-WDROZENIA-2026-11.md` (propozycje P3.9–P3.15 oraz P6.7,
przeniesiona do tego etapu). Dotyczy tylko nowego interfejsu `pwa/hub2/`; stary `pwa/hub/` się nie
zmienia. Powstał 2026-11-25, **przed** pierwszą zmianą w ekranach — jest wzorcem, według którego
ekrany są przerabiane, a nie opisem po fakcie. Po wdrożeniu etapu wynik (liczby „po”, odstępstwa)
jest w „Dzienniku wdrożenia” w planie.

Uwaga Piotra, od której etap się zaczął: przyciski są duże, ciężkie, masywne i często dublują
funkcje; mają być mniej toporne i dyskretne.

## Z czego składa się ten dokument

| Część | Co zawiera | Skąd |
|---|---|---|
| (a) | Spis przycisków hub2 w stanie sprzed etapu: liczby ekran po ekranie i lista dubli. Pełne tabele (każdy przycisk każdego ekranu i okna, komputer i telefon) są w osobnym pliku `docs/przyciski-hub2-spis.md`, bo mają ok. 2400 linii. | pomiar na działającej stronie skryptem `scripts/buttons_hub.py` (tylko odczyt, zablokowanych zapisów 0) |
| (b) | Rodzaje przycisków: główny, cichy, ikona, menu „⋯”; rozmiary na komputer, palec i tryb „przy stole”; stany; komponent menu; gotowy CSS. | projekt (Opus) |
| (c) | Zasady napisów z przykładami przed → po. | projekt (Opus) |
| (d) | Tabele „dziś → po zmianie” dla każdego ekranu i okna: karta części i Szukaj (wzorzec), potem pudełka, sortowanie, Dodaj, Odzysk, projekty, Historia, Asystent, Ustawienia, sztuka, powłoka, czat, moduły stołu. | karta i Szukaj: projekt (Opus); reszta: według tych samych zasad (Sonnet), sprawdzone z kodem i pomiarem |

Odniesienia `plik:linia` dotyczą `pwa/hub2/` w wersji hub2 212 (stan po etapie 3).

## Decyzje koordynatora (mają pierwszeństwo przed tabelami niżej)

Tabele w części (d) pisały trzy osobne przebiegi. Tam, gdzie się różnią albo gdzie zostawiły
pytanie, obowiązuje to:

1. **„Wziąłem 1” na karcie części zostaje tam, gdzie jest** (przy prawej krawędzi bloku „Ilość”, w parze
   z „Odłożyłem 1”). Projekt proponował przeniesienie do osobnego rzędu z lewej; nie przenosimy, bo
   to układ ustawiony przez Piotra 2026-11-20, a etap ma odchudzić przyciski, nie przestawiać
   najczęściej używanego. Przełącznik „Kończy się” przechodzi do rzędu edycji ilości.
2. **Link „Poproś Asystenta” w pustej sekcji** (brak oceny, brak opisu pinów, brak datasheetu) zostaje
   jako zwykły link w zdaniu. Otwiera tę samą kontrolkę „Asystent” (czat z podświetlonym zleceniem
   albo menu zapasowe) — nie jest drugim przyciskiem asystenta i nigdy nie zleca niczego sam.
3. **Zlecenia asystenta przez czat nie idą przez model.** Dotknięcie znaczka od razu pokazuje kartę
   „Zrób / Nie”, a „Zrób” woła tę samą funkcję serwera co dawny przycisk. Powód: wynik ma być
   identyczny, bez kosztu i bez czekania.
4. **„Opisz później…” (piny) nie jest zleceniem czatu** — to ustawienie terminu; zostaje w menu „⋯”
   sekcji „Piny” i działa także bez czatu.
5. **Uchwyty przeciągania sekcji karty i bloków projektu** są widoczne tylko w trybie „Ułóż sekcje” /
   „Ułóż bloki” (pozycja w menu „⋯”). Zmienia to ustawienie z 2026-11-20 (uchwyt przy każdej sekcji);
   powód: wymóg etapu „bez ikon-hamburgerów przy sekcjach”. Do potwierdzenia przez Piotra po wdrożeniu.
6. **Moduły stołu (kamera, tester układów, tester akumulatorów), montaż projektu („Zrobione, dalej”)
   i karta bieżącej sztuki w Odzysku (`.activec`: „Wyjęte”, „Pomiń”, „Do torebki”) zachowują
   dzisiejszy rozmiar przycisków (44 px na komputerze).** Robimy to hurtem, regułą na pojemnik
   (lista selektorów w części (d), „Moduły stołu”), a nie znaczkiem na pojedynczym przycisku — żeby
   pominięty przycisk nie zmalał w trakcie pomiaru. W tych miejscach zmienia się tylko to, który
   przycisk jest główny, i napisy; nic nie zmienia miejsca.
7. **Strona pudełka: „Dodaj pudełko” i „Tryb sortowania” nie znikają** — przechodzą do menu „⋯”
   pudełka (tabela proponowała usunięcie, bo są na liście pudełek).
8. **Odzysk: dotknięcie wiersza dalej otwiera podgląd części, a nazwa — kartę** (zasada P3.4 z etapu 3).
   Powtarzany w każdym wierszu przycisk „Włóż do pudełka” staje się ikoną w wierszu. Kafle etapów
   zostają linkami, jak dziś.
9. **Ustawienia: strona z kilkoma niezależnymi formularzami nie ma przycisku głównego**; każde
   „Zapisz” jest ciche i stoi przy swoim polu. Główny dostaje tylko strona albo okno z jednym
   formularzem. (Tabela proponowała „główny = pierwszy formularz”; to byłoby wyróżnienie przypadkowe.)
10. **Okno, które potwierdza czynność nieodwracalną, nie ma przycisku głównego**: z lewej cichy
    czerwony przycisk czynności, z prawej „Anuluj”.
11. **Czat:** przycisk „Wyślij” zostaje ikoną w polu rozmowy (powszechny zwyczaj), „Zrób” jest
    głównym przyciskiem karty potwierdzenia. Wygląd okienka czatu poza rozmiarami się nie zmienia.
12. **Duble zostawione celowo:** „Dodaj” w górnym pasku / „Do dodania” w menu bocznym; przełącznik
    języka w menu bocznym i w Ustawieniach → Wygląd; „Wziąłem 1” w przyklejonym pasku karty na
    telefonie i w bloku „Ilość” (pasek jest skrótem nad zdjęciem).
13. **Nowe czynności w czacie są też widoczne dla modelu** (może sam zaproponować „przeanalizuj
    ponownie”), ale notatki nie wolno mu wymyślać — musi pochodzić od człowieka.
14. **Rozmiary obowiązują od razu wszędzie**, bo wynikają z jednego zestawu zmiennych: zwykły
    przycisk staje się cichy na każdym ekranie w chwili wgrania CSS; ekrany są potem przechodzone
    po kolei, żeby wskazać główny, scalić duble i przenieść rzadkie czynności do menu.

---

# (a) Spis przycisków hub2 przed etapem 3B

Pełne tabele: `docs/przyciski-hub2-spis.md`. Skrypt i sposób powtórzenia pomiaru (ten sam posłuży do
kolumny „po”):

```bash
cd ~/projects/electronics-DIY/hobbylab-hub     # na 192.0.2.19
uv run python scripts/buttons_hub.py --help
```

## Liczby przed etapem


Definicja: widoczne `.btn` w obszarze treści (`#view`, a dla okna `#sheet`; menu boczne, górny pasek, dolne zakładki,
przycisk czatu i plakietka „nowy” są poza tym obszarem). Pełnowymiarowy = wysokość >= 40 px; z obwódką = border-width > 0
i kolor obwódki nieprzezroczysty; główny = klasa `pri`. Mediana = mediana wysokości wszystkich takich przycisków.

### Ekrany

| Ekran | Hash | komp: wszystkich | pełnych | z obwódką | głównych | mediana px | tel: wszystkich | pełnych | z obwódką | głównych | mediana px |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| `find` | `#/find` | 5 | 5 | 4 | 0 | 44 | 2 | 2 | 2 | 0 | 44 |
| `find-query` | `#/find?q=LM358` | 5 | 5 | 4 | 0 | 44 | 2 | 2 | 2 | 0 | 44 |
| `find-cats` | `#/find?tab=cats` | 4 | 4 | 3 | 0 | 44 | 3 | 3 | 2 | 0 | 44 |
| `find-boxes` | `#/find?tab=boxes` | 2 | 2 | 2 | 0 | 44 | 1 | 1 | 1 | 0 | 44 |
| `find-check` | `#/find?list=check` | 5 | 5 | 4 | 0 | 44 | 2 | 2 | 2 | 0 | 44 |
| `find-all` | `#/find?sec=all` | 5 | 5 | 4 | 0 | 44 | 2 | 2 | 2 | 0 | 44 |
| `card-430` | `#/part/430` | 22 | 21 | 18 | 2 | 44 | 23 | 22 | 19 | 3 | 44 |
| `card-noloc` | `#/part/109` | 26 | 25 | 23 | 1 | 44 | 27 | 26 | 24 | 2 | 44 |
| `card-units` | `#/part/737` | 20 | 19 | 18 | 1 | 44 | 21 | 20 | 19 | 2 | 44 |
| `card-holder` | `#/part/1596` | 31 | 30 | 23 | 1 | 44 | 32 | 31 | 24 | 2 | 44 |
| `units` | `#/unit/A1` | 6 | 6 | 5 | 0 | 44 | 6 | 6 | 5 | 0 | 44 |
| `history-part` | `#/history/part/430` | 5 | 5 | 3 | 0 | 44 | 5 | 5 | 3 | 0 | 44 |
| `boxes` | `#/boxes` | 4 | 4 | 2 | 1 | 44 | 4 | 4 | 2 | 1 | 44 |
| `box` | `#/box/499` | 11 | 11 | 10 | 1 | 44 | 11 | 11 | 10 | 1 | 44 |
| `box-cells` | `#/box/227` | 11 | 11 | 10 | 1 | 44 | 11 | 11 | 10 | 1 | 44 |
| `box-recovery` | `#/box/9` | 6 | 6 | 5 | 1 | 44 | 6 | 6 | 5 | 1 | 44 |
| `sort` | `#/sort` | 2 | 2 | 1 | 1 | 44 | 2 | 2 | 1 | 1 | 44 |
| `add` | `#/add` | 21 | 21 | 8 | 2 | 44 | 21 | 21 | 8 | 2 | 44 |
| `add-manual` | `#/add/manual` | 11 | 11 | 7 | 1 | 44 | 1 | 1 | 1 | 1 | 44 |
| `add-series` | `#/add/series` | 2 | 2 | 2 | 2 | 54 | 2 | 2 | 2 | 2 | 44 |
| `recovery` | `#/recovery` | 61 | 57 | 53 | 1 | 44 | 60 | 56 | 52 | 1 | 44 |
| `projects` | `#/projects` | 3 | 3 | 3 | 1 | 44 | 3 | 3 | 3 | 1 | 44 |
| `board` | `#/project/4` | 53 | 53 | 29 | 2 | 44 | 52 | 52 | 28 | 2 | 44 |
| `project` | `#/project/4` | 52 | 52 | 30 | 2 | 40 | 51 | 51 | 29 | 2 | 44 |
| `project-pick` | `#/project/4/pick` | 2 | 2 | 2 | 1 | 44 | 2 | 2 | 2 | 1 | 44 |
| `assembly` | `#/project/4/assembly` | 1 | 1 | 1 | 0 | 44 | 1 | 1 | 1 | 0 | 44 |
| `shopping` | `#/shopping` | 2 | 2 | 2 | 1 | 44 | 2 | 2 | 2 | 1 | 44 |
| `assistant` | `#/assistant` | 9 | 9 | 8 | 0 | 44 | 9 | 9 | 8 | 0 | 44 |
| `history` | `#/history` | 52 | 52 | 51 | 0 | 44 | 52 | 52 | 51 | 0 | 44 |
| `settings` | `#/settings` | 1 | 1 | 1 | 0 | 44 | 1 | 1 | 1 | 0 | 44 |
| `settings-suppliers` | `#/settings/suppliers` | 17 | 17 | 7 | 3 | 44 | 17 | 17 | 7 | 3 | 44 |
| `settings-assistant` | `#/settings/assistant` | 8 | 8 | 8 | 6 | 44 | 8 | 8 | 8 | 6 | 44 |
| `settings-modules` | `#/settings/modules` | 7 | 7 | 2 | 1 | 44 | 7 | 7 | 2 | 1 | 44 |
| `settings-storage` | `#/settings/storage` | 11 | 11 | 9 | 7 | 44 | 11 | 11 | 9 | 7 | 44 |
| `settings-data` | `#/settings/data` | 3 | 3 | 3 | 1 | 44 | 3 | 3 | 3 | 1 | 44 |
| `settings-look` | `#/settings/look` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `welcome` | `#/welcome` | 3 | 3 | 1 | 1 | 44 | 3 | 3 | 1 | 1 | 44 |
| `camera` | `#/module/camera` | 29 | 29 | 24 | 1 | 44 | 29 | 29 | 24 | 1 | 44 |
| `camera-photos` | `#/module/camera/photos` | 5 | 5 | 2 | 0 | 44 | 5 | 5 | 2 | 0 | 44 |
| `camera-recovery` | `#/module/camera/recovery` | - | - | - | - | - | 10 | 10 | 8 | 1 | 44 |
| `camera-settings` | `#/module/camera/settings` | - | - | - | - | - | 14 | 14 | 6 | 2 | 44 |
| `tester` | `#/module/tester` | 1 | 1 | 1 | 0 | 64 | 1 | 1 | 1 | 0 | 64 |
| `battery` | `#/module/battery` | 2 | 2 | 2 | 1 | 44 | 2 | 2 | 2 | 1 | 44 |
| `notfound` | `#/nie-ma-takiego-ekranu` | 1 | 1 | 1 | 0 | 44 | 1 | 1 | 1 | 0 | 44 |

### Okna (arkusze)

| Ekran | Hash | komp: wszystkich | pełnych | z obwódką | głównych | mediana px | tel: wszystkich | pełnych | z obwódką | głównych | mediana px |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| `sheet-find-peek` | `#/find` | 25 | 23 | 20 | 1 | 44 | 23 | 21 | 18 | 1 | 44 |
| `sheet-card-photos` | `#/part/430` | 3 | 3 | 0 | 0 | 44 | 3 | 3 | 0 | 0 | 44 |
| `sheet-card-photo-src` | `#/part/430` | 1 | 1 | 0 | 0 | 44 | 1 | 1 | 0 | 0 | 44 |
| `sheet-card-cat` | `#/part/430` | 1 | 1 | 0 | 0 | 44 | 1 | 1 | 0 | 0 | 44 |
| `sheet-card-fields` | `#/part/430` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-card-merge` | `#/part/430` | 2 | 2 | 1 | 0 | 44 | 2 | 2 | 1 | 0 | 44 |
| `sheet-card-delete` | `#/part/430` | 3 | 3 | 2 | 0 | 44 | 3 | 3 | 2 | 0 | 44 |
| `sheet-card-inside-add` | `#/part/430` | 3 | 3 | 2 | 0 | 44 | 3 | 3 | 2 | 0 | 44 |
| `sheet-card-inside-into` | `#/part/430` | 2 | 2 | 1 | 0 | 44 | 2 | 2 | 1 | 0 | 44 |
| `sheet-card-unit-new` | `#/part/430` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-card-unit-many` | `#/part/430` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-card-move` | `#/part/430` | 2 | 2 | 1 | 0 | 44 | 2 | 2 | 1 | 0 | 44 |
| `sheet-card-measure` | `#/part/430` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-card-put` | `#/part/109` | 2 | 2 | 1 | 0 | 44 | 2 | 2 | 1 | 0 | 44 |
| `sheet-unit-edit` | `#/unit/A1` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-boxes-wizard` | `#/boxes` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-box-rename` | `#/box/499` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-box-photo-src` | `#/box/499` | 1 | 1 | 0 | 0 | 44 | 1 | 1 | 0 | 0 | 44 |
| `sheet-box-find` | `#/box/499` | 3 | 3 | 2 | 0 | 44 | 3 | 3 | 2 | 0 | 44 |
| `sheet-box-wizard` | `#/box/499` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-box-parent` | `#/box/499` | 3 | 3 | 2 | 0 | 44 | 3 | 3 | 2 | 0 | 44 |
| `sheet-sort-pick` | `#/sort` | 2 | 2 | 1 | 0 | 44 | 2 | 2 | 1 | 0 | 44 |
| `add-item` | `#/add/item/809` | 14 | 14 | 10 | 1 | 44 | 14 | 14 | 10 | 1 | 44 |
| `sheet-add-text` | `#/add` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-add-edit` | `#/add` | 11 | 11 | 8 | 1 | 44 | 11 | 11 | 8 | 1 | 44 |
| `sheet-add-reject` | `#/add` | 3 | 3 | 2 | 0 | 44 | 3 | 3 | 2 | 0 | 44 |
| `sheet-add-approve-all` | `#/add` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-manual-pick` | `#/add/manual` | 2 | 2 | 1 | 0 | 44 | - | - | - | - | - |
| `sheet-series-pick` | `#/add/series` | 2 | 2 | 1 | 0 | 44 | 2 | 2 | 1 | 0 | 44 |
| `sheet-project-new` | `#/projects` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-project-more` | `#/project/4` | 1 | 1 | 0 | 0 | 44 | 1 | 1 | 0 | 0 | 44 |
| `sheet-project-cover` | `#/project/4` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-project-link` | `#/project/4` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-assistant-rateall` | `#/assistant` | 3 | 3 | 2 | 1 | 44 | 3 | 3 | 2 | 1 | 44 |
| `sheet-find-filters` | `#/find` | - | - | - | - | - | 4 | 4 | 3 | 1 | 44 |
| `sheet-more` | `#/find` | - | - | - | - | - | 1 | 1 | 0 | 0 | 44 |
| `add-manual-2` | `#/add/manual` | - | - | - | - | - | 8 | 8 | 3 | 1 | 44 |
| `add-manual-3` | `#/add/manual` | - | - | - | - | - | 3 | 3 | 2 | 1 | 44 |

Uwagi do tabeli:
- `-` w kolumnie komputera dla `camera-recovery` i `camera-settings`: pomiar na komputerze wyszedł 0, bo moduł kamery dorysował się po pomiarze (ten sam ekran na telefonie ma 10 i 14); wartości nie podaję. Przy ponownym przebiegu (skrypt ma już czekanie na ustabilizowanie treści) ta komórka wyjdzie.
- `settings-look` = 0: przełączniki w Wygląd to `.seg`, nie `.btn`.
- Okno `chat` / `chat-list` nie jest tu mierzone (wcześniejsza wersja skryptu mierzyła zły obszar; naprawione w skrypcie).
- Ekrany Szukaj mają mało `.btn`, bo większość sterowań to wiersze, chipy i `.seg`.


## Czego nie udało się otworzyć bezpiecznie (albo wcale)

**Przejście próbowane, ale okno się nie otworzyło** (z logu przebiegu):

- `sheet-card-review` (desktop): opener #view [data-act=review-note] not visible in this state
- `sheet-card-review` (phone): opener #view [data-act=review-note] not visible in this state
- `sheet-manual-pick` (phone): opener #view [data-act=manual-pick] not visible in this state

**Celowo nie otwierane** (wyjaśnienie: otwarcie wywołuje zapis albo uruchamia sprzęt):

- Okno etykiety (części, pudełka, sztuki): przy otwarciu wysyła POST po podgląd obrazka etykiety. Strażnik odrzuciłby go jako zapis, więc go nie otwierałem. Przyciski opisane z kodu `labels.js`: „Drukuj” (pri, `label-print`), „Anuluj”.
- Wszystko, co zleca pracę asystentowi albo zapisuje: `take`, `put-back`, `q-save`, `checked`, `low`, `unbox`, `rate-again`, `prop-approve*`, `unit-*` (zapis), `pick-box` i podobne. Ich napisy są w tabelach, ale nie klikałem ich.
- Moduły stołu poza ekranem startowym: pomiary testerem, kroki badania, tryby akumulatorów, sterowanie kamerą, podgląd na żywo (strumień zablokowany). Nie otwierałem okien `cam-newboard`, `cam-compare`, `cs-add`, `bat-type`, `bat-model`, `bat-stop`, `tst-confirm`.
- Okna drugiego poziomu zależne od zapisu (potwierdzenie scalenia `merge-confirm`, przeniesienie pliku projektu, rewizje, `pw-map`, `pw-upload`, `pw-conflict`), okno aparatu telefonu (`openPhoneCamera`) i kamera stołu w oknie `vf-pick`.
- Czat: panel tylko otwarty (przycisk czatu) i lista rozmów; nic nie wysłano (`chat-send` nie jest na liście dozwolonych).
- Stany, których magazyn dziś nie ma: pusty magazyn, tryb offline, aktywny pobór części w projekcie, mapa montażu z krokami, odzysk z aktywną partią, komunikaty z „Cofnij”.

Pokryte rodzaje okien (`#sheet[data-sk]`): 30 — `add-text`, `approve-all`, `box-find`, `box-name`, `box-photo-src`, `box-pick`, `box-wizard`, `cover`, `delete-part`, `fields`, `find-filters`, `inside-add`, `inside-into`, `merge-part`, `more`, `part-cat`, `part-peek`, `part-photo-src`, `part-photos`, `proj-form`, `proj-more`, `prop-edit`, `prop-reject`, `pw-link`, `rate-all`, `thing`, `thing-measure`, `unit-add-many`, `unit-edit`, `unit-new`. W kodzie jest ok. 72 rodzajów okien (`export const sheets`), reszta to okna z listy wyżej.

## Przyciski zasłonięte przez przycisk czatu lub dolny pasek (telefon)

Metoda (zmierzona w przeglądarce): dla każdego ekranu i okna na telefonie sprawdziłem, czy środek elementu leży pod przyciskiem czatu (`#chat-fab`, 52×52 px po prawej u dołu) albo pod dolnym paskiem (`#tabs`) — przez `elementFromPoint`, w pozycji przewinięcia na górze i na samym końcu strony. Pełne dane: `inventory-hub2.json` (klucz `overlap` przy każdym ekranie), podsumowanie: `overlap-summary.json`.

**phone** — zasłonięte na końcu przewiniętej strony:

- `settings-storage`: `inv-cat` „Narzędzia 1” (dolny pasek, 91% pola); `inv-cat` „Narzędzia pomiarowe 12” (dolny pasek, 64% pola)

**phone360** — zasłonięte na końcu przewiniętej strony:

- `settings-storage`: `inv-cat` „Narzędzia pomiarowe 12” (dolny pasek, 100% pola); `inv-cat` „Odbiorniki RC 5” (dolny pasek, 39% pola)

Uwagi: (1) Pozycje typu „zasłonięty na górze strony” (wiersze list pod paskiem) to zwykłe przewijanie, nie błąd; liczy się koniec strony. (2) Przycisk czatu leży nad prawą krawędzią wierszy list (przycisk z liczbą sztuk `part-peek` w wierszu) w środkowych pozycjach przewijania. (3) W oknach (`#sheet`) dolny pasek jest pod oknem; przyciski okna nie są zasłonięte. Wykryta w oknach „zasłona” z pustym napisem to ciemne tło (`.scrim`), nie przycisk.

## Zbiorczo: duble w hub2 dziś (sprawdzone względem listy z `docs/spis-przyciskow-hub.md`)

Znaczniki: **jest** = nadal w hub2 (potwierdzone w danych z żywego huba), **naprawione** = nie ma już w hub2 (etapy 1–3), **z kodu** = jest w kodzie, ale nie było widać w żadnym otwartym stanie (nie sprawdzone na żywo).

### A. Ta sama czynność, różne nazwy (stara lista, punkt po punkcie)

1. **Przejście do ekranu Dodaj (`#/add`)** — **jest**, nazwy: „Do dodania” (menu boczne, link w ścieżce na ekranach Dodaj ręcznie / Dodaj serię), „Dodaj” (górny pasek komputera, dolna zakładka telefonu), „Codzienne” (zakładka na ekranie Dodaj), „Do sprawdzenia” (kafel na ekranie Odzysk). „Dodaj pierwszą część” — nie widać w żadnym otwartym stanie (z kodu: puste ekrany). W kodzie jest też `nav.short.add_queue` = „Kolejka” (skrócona nazwa menu zwiniętego).
2. **Przejście do Szukaj (`#/find`)** — **jest**: „HobbyLab hub nowy” (logo), „Szukaj części” (menu), „Szukaj” (zakładka telefonu), „Wróć do szukania części” (ekran nieznanego adresu).
3. **Ręczne dodawanie (`#/add/manual`)** — **jest**: „Wpisz ręcznie” (kafel na Dodaj), „Jedna część” (przełącznik na ekranach Dodaj ręcznie i Dodaj serię). „Albo wpisz kilka części” — z kodu (puste Szukaj/powitanie).
4. **Zakładki kamery stołu** — **jest**: zakładki „Na żywo / Zdjęcia / Odzysk / Ustawienia” prowadzą tam samo co link „Wszystkie zdjęcia ›” na podglądzie na żywo (to samo `#/module/camera/photos`); „Dodaj kamerę” (`cs-add`) otwiera okno dodania kamery, nie ustawienia.
5. **Nowa płytka do odzysku (`cam-newboard`)** — **jest**: „Do odzysku zdjęcie płytki” (podgląd na żywo), „+ Dodaj płytkę” (zakładka Odzysk) — ta sama czynność; poprzednia nazwa „Nowa płytka” zmieniła się na „Dodaj płytkę”.
6. **Wysłanie zdjęcia z kamery do kolejki** — **jest** w części: na podglądzie na żywo przycisk „Do Dodaj (asystent rozpozna)” (`cam-wz`); drugi napis w galerii (`cam-send`, „Do Dodaj (asystent rozpozna)”) — z kodu (galeria nie miała zdjęcia do otwarcia).
7. **Kreator pudełka (`box-wizard`)** — **zmienione, nadal duble**: „Nowe pudełko” zniknęło; teraz „Dodaj pudełko” (górny pasek listy pudełek i strony pudełka), „Dodaj kuwetę” i „Układ przegródek” (strona pudełka) otwierają ten sam kreator z innymi parametrami (nowe pudełko / nowa kuweta / zmiana układu).
8. **Etykieta** — **naprawione w nazwie**: karta części, pudełko i sztuka mają dziś ten sam napis „Etykieta” (czynności `label-open`, `label-open-box`, `unit-label`). „Drukuj etykietę” zostaje tylko dla etykiety torebki (`bag.ask_print`, z kodu).
9. **Okładka projektu (`cover-set`)** — **z kodu**: „Użyj jako okładki” (mapa montażu) i „Ustaw jako okładkę” (okno okładki); na ekranach otwartych dziś widać tylko „Zmień okładkę” (`cover-sheet`).
10. **Wgranie pliku do projektu** — **jest**: „Wgraj plik” (`pw-rupload`/`pw-upload`) i przyciski rodzajów pliku „Schemat / Płytka / Gerbery / Lista części / Modele 3D” (`pw-rupload` z innym rodzajem); „Brak pliku tego rodzaju — wgraj” — z kodu.
11. **Przejście do Ustawienia → Moduły stołu** — **jest**: kafel „Moduły stołu”, „Spróbuj ponownie” (ekran Ustawienia, prowadzi do `#/settings/modules`), „Sprawdź adres” (ekran akumulatorów offline). „Ustaw w Ustawieniach” — z kodu.
12. **Drzewo kategorii (`find-tab` = cats)** — **jest**: zakładka „Kategorie” i link „Drzewo” (komputer).
13. **Chip filtra na telefonie** — **jest**: na zakładkach Kategorie i Pudełka telefon pokazuje chip o nazwie zakładki („Kategorie”, „Pudełka”), który wraca do wyników (`find-tab` z wartością `results`) — napis mówi co innego niż czynność.

### B. Dwa elementy robiące to samo na jednym ekranie (stara lista + nowe znaleziska)

1. **Zamknięcie okna** — **jest** w każdym oknie: „×”, ciemne tło (`.scrim`), przycisk „Anuluj”/„Zamknij” — wszystkie `sheet-close`; na telefonie dochodzi przeciągnięcie w dół. Okna bez „Anuluj” (tylko „×” + tło): galeria zdjęć, „skąd zdjęcie”, zmiana kategorii.
2. **Dodaj** — **jest**: górny pasek „Dodaj” i menu boczne „Do dodania” na jednym ekranie komputera (oba `#/add`).
3. **Szukaj** — **jest**: logo „HobbyLab hub” i „Szukaj części” w menu bocznym (oba `#/find`).
4. **Asystent** — **jest**: „Asystent” w menu i „Asystent bez zleceń” w górnym pasku (oba `#/assistant`).
5. **Wiersz części na liście** (Szukaj, Pudełka, Sortowanie, Historia, Odzysk, projekt) — **jest**: wiersz (`part-peek`), przycisk z liczbą sztuk (`part-peek`, ta sama część) i nazwa (`peek-full`, pełna karta).
6. **Kategorie / Drzewo** na Szukaj (komputer) — **jest** (punkt A12).
7. **Tryb sortowania** — **jest**, i to więcej niż dawniej: „Tryb sortowania” (lista pudełek, strona pudełka, **a teraz także Szukaj**), wiersz „bez pudełka 287” (`#/sort`) i „Włóż części z listy „Bez pudełka”” (`sort-into`) prowadzą do trybu sortowania. „luzem bez pudełka” w starej nazwie nie występuje.
8. **Strona pudełka** — „Dodaj pudełko” / „Dodaj kuwetę” / „Układ przegródek” (punkt A7).
9. **Odzysk** — **jest**: „Dodaj płytkę z kamery” i kafel „NA PŁYTCE” (oba `#/module/camera/recovery`); kafel „DO SPRAWDZENIA” (`#/add`) = „Do dodania” z menu.
10. **Podgląd kamery stołu** — **jest**: „Zdjęcia” (zakładka) i „Wszystkie zdjęcia ›” prowadzą w to samo miejsce.
11. **Ustawienia (ekran główny)** — **jest**: kafel „Moduły stołu” i „Spróbuj ponownie” prowadzą w to samo miejsce.
12. **Język** — **jest**: „EN”/„PL” w menu bocznym i „English”/„Polski” w Ustawienia → Wygląd (`lang`); do tego motyw: przycisk motywu w menu (`theme`) i wybór motywu w Wygląd (`set-theme`).
13. **Karta części, telefon** — **nowe**: „Wziąłem 1” (`take`) jest w nagłówku karty i drugi raz w bloku „Ilość”; na telefonie obie widoczne naraz.
14. **Propozycje w kolejce Dodaj** — **nowe**: ta sama propozycja otwiera okno edycji (`prop-edit`) z trzech miejsc: zdjęcie, nazwa i przycisk „Popraw”; trzy przyciski zatwierdzenia („Zatwierdź”, „Zatwierdź i drukuj etykietę”, „Zatwierdź, włóż i drukuj”) to jedna rodzina, nie duble, ale bardzo podobne.
15. **Lista roboczych chipów na telefonie** — **nowe**: chipy list (`list`: „Bez pudełka”, „Do sprawdzenia”, …) są na stronie Szukaj i drugi raz w oknie Filtry.
16. **Okno rzeczy** (`add-item`): „Zamknij” i „×” oraz „Usuń tę rzecz”/„Odrzuć” — dwie różne czynności, nie dubel.

### C. Ze starej listy: naprawione w stagach 1–3

- „Nowe pudełko” jako osobna nazwa (zniknęła; zostało „Dodaj pudełko”).
- „Drukuj etykietę” kontra „Etykieta” dla pudełka (obie „Etykieta”).
- „luzem bez pudełka” jako osobny link (jest wiersz „bez pudełka N” — ten sam cel co „Tryb sortowania”, więc dubel pozostaje w innej formie).
- „Dodaj pierwszą część” (nie widać w otwartych stanach).


---

# (b) Rodzaje przycisków

### Zasada ogólna w pięciu zdaniach

1. Na ekranie (albo w oknie) jest **jeden przycisk główny** — ten, po który ekran się otwiera.
2. Wszystko inne to **przycisk cichy**: napis bez obwódki, na delikatnym tle w tonie powierzchni.
3. Czynność, którą da się pokazać samą ikoną bez zgadywania (kosz, aparat, strzałka), jest **ikoną**
   z podpowiedzią i nazwą dla czytnika ekranu.
4. Czynności rzadkie i niebezpieczne idą do **menu „⋯ Więcej”**; niebezpieczne na samym dole, za kreską.
5. Przycisk stoi **przy tym, czego dotyczy** (zdjęcie — na zdjęciu, pudełko — przy kodzie pudełka).

### Skąd wiadomo, czy to komputer, czy palec

**Wybór: `@media (pointer:coarse)` decyduje o rozmiarze pola dotyku i widocznego kształtu;
`@media (max-width:700px)` zostaje tylko od układu** (dolne zakładki, przyklejony pasek karty, okno
z dołu ekranu). Powód: laptop z ekranem dotykowym ma 1440 px szerokości, a palec ten sam; wąskie
okno przeglądarki obsługiwane myszą nie potrzebuje 44 px. Ten sam warunek (`pointer:coarse`) jest już
w `hub.css:1285` dla pól dotyku chipów i przełączników, więc nie powstaje trzeci mechanizm.

Tryb „przy stole” (`body.benchmode`, ta sama klasa co `body.hl`) wygrywa z obydwoma: 56 px.

### Rozmiary jednym zestawem zmiennych

Wszystkie rodzaje biorą wymiary z jednego zestawu zmiennych na `.hl`. Dzięki temu nie trzeba
poprawiać 39 osobnych reguł z `min-height:40px/44px` — wystarczy je usunąć (lista niżej).

| Zmienna | Komputer (mysz) | Palec (`pointer:coarse`) | Przy stole (`.benchmode`) |
|---|---|---|---|
| `--ctl-h` widoczna wysokość przycisku cichego i ikony | 32 px | 36 px | 56 px |
| `--ctl-h-pri` widoczna wysokość przycisku głównego | 32 px | 44 px | 56 px |
| `--ctl-hit` najmniejsze pole dotyku | 32 px (bez dodatku) | 44 px | 56 px |
| `--ctl-pad` odstęp napisu od brzegu | 12 px | 14 px | 20 px |
| `--ctl-font` napis | 500 14px/20px Inter | 500 15px/20px Inter | 500 17px/22px Inter |
| `--ctl-ic` ikona w przycisku | 18 px | 20 px | 22 px |
| `--ctl-gap` odstęp ikona–napis | 6 px | 8 px | 10 px |
| `--ctl-space` **najmniejszy odstęp między sąsiednimi przyciskami** | 4 px | 8 px | 8 px |

**Reguła, która gwarantuje, że pola dotyku się nie nakładają:** pole dotyku wystaje poza widoczny
kształt o `(--ctl-hit − --ctl-h) / 2` z każdej strony, czyli na palcu o 4 px. Dwa sąsiednie przyciski
muszą więc stać co najmniej `--ctl-hit − --ctl-h` = **8 px** od siebie (`--ctl-space`). Każdy rząd
przycisków (`.row` z przyciskami, `.ptools`, `.menu`) ma `gap: max(var(--ctl-space), <dotychczasowy gap>)`.
Przyciski zmieniające stan (`.lotbtns`, `.takes`, `.actbar`) zostają przy 16 px odstępu
(`hub.css:1278`), bo tam chodzi też o pomyłkę, nie tylko o geometrię.

Technika pola dotyku: przezroczysty `::before` wyśrodkowany na przycisku, `max(100%, 44px)`
w obu kierunkach — ta sama, której używają już chipy (`hub.css:1292-1293`). Wymaga to, żeby `::before`
był wolny: znaczek rombu przy `.btn.danger` (dziś `hub.css:235`) znika i zastępuje go ikona kosza
w znaczniku (niżej, rodzaj „niebezpieczny”). `::after` dalej należy do kółka „zajęte” (`.is-busy`).
Pole dotyku przycięte przez rodzica z `overflow:hidden` nie działa poza nim — ikony na zdjęciu
leżą więc wewnątrz ramki zdjęcia z wewnętrznym marginesem 8 px (opis w część (d), „Karta części i Szukaj”).

### Pola formularzy na tej samej skali (uwaga Piotra po obejrzeniu karty, 2026-11-25)

**Uwaga Piotra:** „Przyciski mogą być mniejsze, ale pola tekstowe dalej są ogromne”. Na karcie
części, w sekcji „Ilość”, pole z liczbą miało około 48 px wysokości, a przyciski obok („Zapisz”,
„Kończy się”) 32 px. Przełącznik „Dokładna / Około / Jest” rozciągał się na całą szerokość sekcji
i był wyższy od przycisków, a chip „× 1” też był od nich wyższy. Rząd przestał wyglądać jak jedna
linia przycisków.

**Zasada:** pola formularzy biorą wymiary z **tych samych zmiennych co przyciski** (tabela wyżej).
Nie ma drugiego zestawu rozmiarów. Pole ma widoczną wysokość `--ctl-hit`: na komputerze to 32 px,
czyli tyle co przycisk. Na palcu to 44 px, bo pole nie ma niewidocznego pola dotyku (`::before`)
i samo musi być dość duże. Przy stole to 56 px. Napis w polu ma krój i rozmiar przycisku
(`--ctl-font`), tylko zwykłej grubości. Margines wewnętrzny to `--ctl-pad`, a zaokrąglenie `--ctl-r`.

| Element | Komputer (mysz) | Palec (`pointer:coarse`) | Przy stole (`.benchmode`) |
|---|---|---|---|
| Pole tekstowe i liczbowe (`.inp`), lista wyboru (`select.inp`) | 32 px, napis 14 px | 44 px, napis 16 px | 56 px, napis 17 px |
| Pole z liczbą (`.inp.num`) | 32 px, szerokość na 6 cyfr (`6ch`), około 100 px | 44 px, napis 16 px | 56 px, napis 20 px |
| Mała liczba (`.inp.num.small`) | szerokość na 4 cyfry | jak wyżej | jak wyżej |
| Pole szukania (`.search`: w górnym pasku, w Dodaj ręcznie, w serii, w oknach) | 32 px | 44 px, napis 16 px | 56 px |
| Pole wieloliniowe (`textarea.inp`, pole czatu) | jeden wiersz = 32 px, ma tyle wierszy, ile było | jeden wiersz = 44 px | jeden wiersz = 56 px |
| Przełącznik „jedno z kilku” (`.seg`) | cała grupa 32 px, opcje 26 px | grupa 44 px, każda opcja ma pole dotyku 44 px | grupa 56 px |
| Duży chip z ilością (`.chip.lg`, np. „× 5”) | 32 px | 36 px, jak przycisk | 56 px |
| Chip-przycisk (`.chip-btn`, np. „+5”) i chip filtra (`.fchip`) | 32 px | 44 px (chip filtra: 36 px widoczne, pole dotyku 44 px) | 56 px |

Fokus (kursor w polu) wygląda jak przy przyciskach: turkusowa obwódka 2 px w odstępie 2 px.
Pole wyłączone jest przygaszone, a pole tylko do odczytu ma przerywaną ramkę bez tła. Te dwa stany
są zapisane raz, dla wszystkich pól. Pola zostają widoczne jako pola, także w jasnym motywie: mają
cienką ramkę i własne tło, tylko mniejsze niż wcześniej. Podpisy nad polami się nie zmieniają.

**Karta części, sekcja „Ilość”.** Górny rząd zostaje jak był: chip „× N” z napisem, a po prawej para
„Wziąłem 1” i „Odłożyłem 1”. Rząd edycji to teraz jedna linia: przełącznik (szeroki tylko na swoje
trzy opcje), wąskie pole z liczbą, „Zapisz”, a na końcu rzędu „Kończy się”. Wszystko ma 32 px.
W prawej kolumnie karty (około 460 px) cały rząd się nie mieści, więc „Kończy się” przechodzi
do następnej linii i zostaje przy prawej krawędzi. Na telefonie przełącznik i liczba stoją w jednej
linii, a „Zapisz” i „Kończy się” w następnej.

**Co zostaje większe i dlaczego:**

- **Pola wieloliniowe zachowują liczbę wierszy.** Notatki i opisy potrzebują miejsca na kilka linii.
  Wspólne są tylko krój pisma i margines, a jeden wiersz ma wysokość zwykłego pola.
- **Na palcu pole ma 44 px i napis 16 px.** Pole nie ma niewidocznego pola dotyku, więc musi być
  duże samo. Napis mniejszy niż 16 px sprawia, że iPhone powiększa całą stronę przy każdym dotknięciu
  pola.
- **Pojemniki „bez zmniejszania”** zachowują stare rozmiary pól: 48 px, napis 16 px, liczba 20 px
  na 120 px szerokości, szukanie w kamerze 44 px. To te same pojemniki co przy przyciskach: ekran
  akumulatorów, montaż, kamera stanowiska, tester, sztuka w ręku w Odzysku i wizjer kamery. Tam ręce
  są zajęte, więc nic się nie zmniejsza. W trybie przy stole pola w tych pojemnikach mają 56 px.

**Gdzie przełącznik zostaje na całą szerokość:** tylko tam, gdzie układ wyraźnie tego wymaga
i ma to zapisane osobną regułą. Na telefonie są to zakładki Szukaj („Wyniki / Kategorie / Pudełka”,
`.findtabs`) oraz pasek działów („Części / Narzędzia / Modele / Wszystko”, `.secbar`). Ich przyciski
dzielą szerokość ekranu po równo, żeby każdy był łatwy do trafienia kciukiem. Tak samo jest w oknie
filtrów Szukaj (`#sheet .findtabs`). Wszędzie indziej przełącznik jest tak szeroki jak jego opcje,
także wtedy, gdy stoi w kolumnie (na przykład filtry w Historii).

**Usunięte reguły kontekstowe** (zastąpione zmiennymi): `.search.big` (64 px), `.search.small`
(44 px, zostaje tylko w kamerze), `.inp.num.small` (40 px i jego wersje dla palca i stołu),
`.chip.lg` i `.chip.bx.lg` (40 px), `.chip-btn` (38 px), `.fchip` (36 px), `.wlchip` (40 px),
`.seg button` / `.seg a` / `.segopt span` (40 px), `.caps textarea` (własny krój i 110 px),
stała szerokość 140 px pola ilości w serii i `!important` na telefonie, osobny wygląd fokusu
pola czatu.

---

### Rodzaj 1. GŁÓWNY (`.btn.pri`)

**Kiedy:** jedna czynność, po którą ekran, okno albo samodzielny formularz się otwiera. Karta
części: „Wziąłem 1”. Okno z formularzem: przycisk zatwierdzający („Zapisz”, „Dodaj pudełko”).
**Kiedy nie:** dla drugiej czynności na tym samym ekranie, nawet ważnej; dla czynności
niebezpiecznej; w menu; w dymku powiadomienia. Sekcja karty (Piny, Sztuki) **nie dostaje własnego
głównego** — karta jako całość ma już jeden („Wziąłem 1”). Wyjątek z reguły zastępstwa: gdy
czynności głównej w danym stanie nie ma (np. „Wziąłem 1” przy zerze), jej rolę przejmuje
najbliższa zastępcza („Odłożyłem 1”) — jak dziś w `card.js:108`.

Wygląd: wypełnienie bursztynowe (`--amber`), napis `--on-amber`, waga 600, bez obwódki.
Ikona w środku dozwolona (np. minus przy „Wziąłem 1”).

### Rodzaj 2. CICHY (`.btn`, także `.btn.quiet` i `.btn.ghost`)

**Kiedy:** każda pozostała czynność z napisem. Napis jest potrzebny, gdy ikona sama byłaby
zgadywanką („Zmień miejsce…”, „Edytuj”, „Asystent”, „Zapisz” obok pola ilości).
**Kiedy nie:** gdy czynność jest rzadka albo niebezpieczna (→ menu); gdy w rzędzie byłyby już
trzy widoczne przyciski (→ czwarty i dalsze do „⋯” na końcu rzędu); gdy to przejście do innej
strony w środku zdania (→ link `.linkish`).

Wygląd: **bez obwódki**, tło w tonie powierzchni (`--quiet-bg`, ok. 6% jasności), napis `--ink`,
waga 500. Po najechaniu tło ciemnieje/jaśnieje o krok. To jest wykonanie P6.1 („powierzchnie
w tonach zamiast obwódki”) na przyciskach.

**Decyzja: `.btn` bez dodatkowej klasy staje się cichy.** Dziś zwykły `.btn` ma tło `--raised`
i obwódkę; po zmianie wszystkie zwykłe przyciski na ~20 pozostałych ekranach od razu stają się
ciche. Powód: to jest dokładnie skarga Piotra („ciężkie, masywne”), a ekrany, gdzie zwykły przycisk
był w praktyce głównym, wykonawca danego ekranu podnosi do `.pri` (lista kontrolna w
część (d), „Karta części i Szukaj”, część C). `.btn.ghost` i `.btn.quiet` zostają w kodzie jako synonimy (nie trzeba
ich wymieniać w ~300 miejscach), ale wyglądają tak samo jak `.btn`. Jedyna różnica: `.btn.quiet`
**nie ma tła w spoczynku** — używany tylko w dymku powiadomienia, w nagłówku okna czatu i jako
„Anuluj” w stopce okna, gdzie tło byłoby szumem.

Przełącznik (stan włączony/wyłączony, np. „Kończy się”): cichy z `aria-pressed`. Włączony:
napis `--amber-t`, tło `--raised`, wewnętrzna linia 1 px w kolorze bursztynu (to jedyna
„obwódka” cichego — oznacza stan, nie rodzaj). **Napis przełącznika się nie zmienia** („Kończy się”
zostaje „Kończy się”, stan mówi `aria-pressed`); dziś zmienia się na „Już się nie kończy”, co dubluje
informację i przesuwa układ.

### Rodzaj 3. IKONA (`.btn.icon`)

**Kiedy:** czynność o oczywistej ikonie, powtarzana albo przyklejona do rzeczy: na zdjęciu (aparat,
gwiazdka „główne”, kosz), w wierszu listy (kosz przy linijce „W środku”), zamknięcie okna (×),
„⋯ Więcej”, strzałki w trybie układania sekcji.
**Kiedy nie:** gdy ikona nie mówi sama, co zrobi („?” przy kodzie pudełka dziś — nikt nie wie, że to
„zapytaj asystenta”; ta ikona znika, patrz część (d), „Karta części i Szukaj”). Ikona bez napisu nigdy nie jest
przyciskiem głównym.

Obowiązkowo: `aria-label` (nazwa dla czytnika) **i** `data-tip` z tym samym tekstem (podpowiedź:
najechanie myszą na komputerze, przytrzymanie palcem na telefonie — mechanizm z `tips.js` już
działa). Kształt kwadratowy `--ctl-h × --ctl-h`, bez tła w spoczynku, tło `--quiet-bg-hover` po
najechaniu.

Wariant na zdjęciu (`.btn.icon.onphoto`): okrągły, tło `rgba(23,24,26,.72)`, ikona biała — zdjęcia
mają białe tło (`--photo-bg`), więc zwykła ikona byłaby niewidoczna.

### Rodzaj 4. MENU „⋯ Więcej” (`.btn.icon.more` + `.menu`)

**Kiedy:** czynności rzadkie (Historia zmian, Udostępnij, Zmierz testerem, Etykieta na karcie,
Zamontuj w…) i niebezpieczne (Scal, Usuń). Także gdy rząd ma więcej niż trzy przyciski — wtedy
czwarty i dalsze idą do „⋯” tego rzędu.
**Kiedy nie:** dla czynności codziennej (Wziąłem 1, Zmień miejsce, Edytuj); dla jedynej czynności
(menu z jedną pozycją to zbędne dotknięcie — wtedy przycisk wykonuje ją od razu).

Miejsce: **zawsze ostatni element rzędu, przy prawej krawędzi**. Napis dla czytnika i podpowiedź:
„Więcej” (`nav.more`), a gdy na ekranie są dwa menu — z rzeczą: „Więcej: część” (klucz
`menu.more_part`), „Więcej: piny” (`menu.more_pins`).

Ten sam komponent menu obsługuje: „⋯ Więcej” karty, przycisk miejsca „Zmień miejsce…” w stanie
„w pudełku”, menu zapasowe „Asystent” i „⋯” w przepełnionym rzędzie sekcji.

### Co się dzieje z rzeczami specjalnymi, które są dziś w kodzie

| Dziś | Po zmianie | Powód |
|---|---|---|
| `.btn.danger` (obwódka + cynobrowy romb) | **cichy**, napis `--verm-t`, ikona `trash` w znaczniku zamiast rombu; w stopce okna stoi po lewej, oddzielony `<span class="grow">` | Niebezpieczne nie może wyglądać na zachętę; kolor napisu + kosz wystarczą. Romb zwalnia `::before` dla pola dotyku. |
| `.btn.on` / `aria-pressed` | przełącznik cichy (opis wyżej) | Stan, nie rodzaj. |
| `.btn.armed` (drugie dotknięcie, `core.js:529`) | bez zmian w zachowaniu; wygląd: cichy z napisem i ikoną `--verm-t`, tło `rgba(212,85,58,.12)`, wewnętrzna linia 1 px `--verm` | Uzbrojony przycisk musi się wyróżniać — to jedyne miejsce poza głównym, gdzie linia jest celowa. |
| `.btn.teal` (testery) | zostaje jako **główny modułów stołu** (zamiast bursztynu) | Testery tak mają od początku; zasada „jeden główny” obowiązuje tak samo. |
| `button.chip` (numer `#126`, `P284` do skopiowania; filtry `.fchip`; listy `.wlchip`) | zostają chipami: 28 px, pole dotyku 44 px przez istniejący `::after` (`hub.css:1293`) | Chip to wartość albo filtr, nie czynność; zmiana jego wyglądu to etap 6. |
| `.chip-btn` (kategoria na karcie) | 28 px na komputerze, linia 1 px `--line` zostaje | To wartość do zmiany (jak pole formularza) — linia mówi „to da się zmienić”. |
| `.seg` (Dokładna / Około / Jest, Wyniki / Kategorie / Pudełka) | zostaje; przyciski w środku 28 px (całość 32 px), na palcu 44 px (istniejąca reguła), przy stole 52 px | Przełącznik jednego z kilku to nie przycisk; ma swoją ramkę grupy. |
| `.linkish` | tylko przejście do innego miejsca w środku tekstu („Pokaż inne z tej kategorii”, „Poproś Asystenta” w pustym stanie sekcji); **nigdy** czynność zapisująca | Link wygląda jak link; zapis wygląda jak przycisk. |
| `.disc` (zwijanie parametrów, sekcji) | jeden wzór nagłówka zwijanego (opis w część (d), „Karta części i Szukaj”, „Nagłówki sekcji”), wysokość `--ctl-h` | Dziś są trzy wzory: `.disc`, `<details><summary>`, `.sidehead` z uchwytem. |
| Przyciski w dymku (`.toast .btn`: „Cofnij”, „Przenieś”, ×) | `.btn.quiet` w odwróconych kolorach (już jest), wysokość `--ctl-h`, pole dotyku jak wszędzie | Dymek nie ma głównego: „Cofnij” jest pogrubione (`.act`, już jest). |
| Stopka okna (`.row.wrap.end` w `#sheet`) | wyrównanie do prawej; kolejność: [niebezpieczny] `grow` [Anuluj — `.btn.quiet`] [główny]; na telefonie (≤700 px) Anuluj i główny dzielą szerokość po połowie | Główny na końcu = tam, gdzie kończy się czytanie formularza i gdzie jest kciuk. |
| `.pick` (wiersze wyboru w oknach) | bez zmian (52 px, to wiersze listy) | Lista wyboru to nie przycisk. |
| `.btn.big`, `.btn.stack`, `.btn.tlink`, `.btn.multiline`, `.btn.rowbtn` | zostają jako modyfikatory szerokości/zawijania, ale **bez własnego `min-height`** poza `.btn.big` (64 px — ekrany modułów stołu) | Jeden zestaw wysokości. |
| Przycisk czatu (`.chat-fab`) | bez zmian (okrągły, 52/44 px) | To osobny element powłoki, nie przycisk ekranu. |

### Kolejność i liczba w rzędzie

- **W treści strony (sekcja, pasek narzędzi): główny pierwszy, z lewej**, potem ciche od najczęstszego,
  „⋯” na końcu przy prawej krawędzi (`margin-left:auto` na „⋯”). Powód: czytamy od lewej, a najważniejsze
  ma być pierwsze.
- **W stopce okna: główny ostatni, z prawej** (opis w tabeli wyżej). To jedyny wyjątek i jest
  przyjęty w prawie każdej aplikacji, więc nikogo nie zaskoczy.
- **Najwyżej trzy widoczne przyciski w rzędzie** (główny liczy się jako jeden), czwarty i dalsze → „⋯”.
  Ikony na zdjęciu się nie liczą (to osobny pasek). Rząd, który się zawija na telefonie, liczy się jako
  jeden rząd.
- Jeśli po przeniesieniu do „⋯” zostaje jedna pozycja w menu, a nie jest niebezpieczna — wraca do rzędu
  jako czwarty przycisk zamiast menu z jedną pozycją.

---

### CSS do wklejenia

Wklejać **na końcu** `pwa/hub2/hub.css` jako blok „Etap 3B: rodzaje przycisków”, a potem usunąć
reguły z listy „Do usunięcia” (kolejność ma znaczenie: nowy blok jest ostatni, więc wygrywa przy równej
szczegółowości; usunięcie starych zapobiega temu, by bardziej szczegółowe stare reguły, np. `.lot .btn`,
wygrywały).

```css
/* === Etap 3B (P3.10, P6.7): rodzaje przycisków ==========================
   GŁÓWNY .btn.pri · CICHY .btn (= .btn.ghost) · .btn.quiet (bez tła) ·
   IKONA .btn.icon · MENU .btn.icon.more + .menu. Rozmiary z jednego zestawu
   zmiennych: komputer 32 px, palec 36 px (pole dotyku 44), przy stole 56. */
.hl{--ctl-h:32px;--ctl-h-pri:32px;--ctl-hit:32px;--ctl-pad:12px;--ctl-ic:18px;--ctl-gap:6px;--ctl-space:4px;--ctl-r:6px;
  --ctl-font:500 14px/20px "Inter",system-ui,sans-serif;
  --quiet-bg:rgba(237,233,226,.06);--quiet-bg-hover:rgba(237,233,226,.11);--quiet-bg-press:rgba(237,233,226,.16)}
.hl.light{--quiet-bg:rgba(23,24,26,.05);--quiet-bg-hover:rgba(23,24,26,.09);--quiet-bg-press:rgba(23,24,26,.13)}
@media (pointer:coarse){
  .hl{--ctl-h:36px;--ctl-h-pri:44px;--ctl-hit:44px;--ctl-pad:14px;--ctl-ic:20px;--ctl-gap:8px;--ctl-space:8px;
    --ctl-font:500 15px/20px "Inter",system-ui,sans-serif}
}
.hl.benchmode{--ctl-h:56px;--ctl-h-pri:56px;--ctl-hit:56px;--ctl-pad:20px;--ctl-ic:22px;--ctl-gap:10px;--ctl-space:8px;
  --ctl-font:500 17px/22px "Inter",system-ui,sans-serif}

/* CICHY — podstawa każdego przycisku */
.btn{position:relative;display:inline-flex;align-items:center;justify-content:center;gap:var(--ctl-gap);
  min-height:var(--ctl-h);height:auto;padding:0 var(--ctl-pad);border:0;border-radius:var(--ctl-r);
  background:var(--quiet-bg);color:var(--ink);font:var(--ctl-font);white-space:nowrap;cursor:pointer;text-decoration:none}
.btn.ghost{background:var(--quiet-bg);border:0}
.btn.quiet{background:transparent;border:0}
.btn .ic{width:var(--ctl-ic);height:var(--ctl-ic)}
/* pole dotyku: niewidoczne, wyśrodkowane, co najmniej --ctl-hit w obu kierunkach */
.btn::before{content:"";position:absolute;left:50%;top:50%;width:max(100%,var(--ctl-hit));height:max(100%,var(--ctl-hit));transform:translate(-50%,-50%)}
@media (hover:hover){
  .btn:not([disabled]):hover{background:var(--quiet-bg-hover);background-image:none;border-color:transparent}
  .btn.quiet:not([disabled]):hover{background:var(--quiet-bg-hover)}
}
.btn:not([disabled]):active{background:var(--quiet-bg-press)}

/* GŁÓWNY */
.btn.pri{min-height:var(--ctl-h-pri);background:var(--amber);color:var(--on-amber);font-weight:600}
@media (hover:hover){.btn.pri:not([disabled]):hover{background:var(--amber);filter:brightness(1.08)}}
.btn.pri:not([disabled]):active{background:var(--amber);filter:brightness(.92)}
.btn.teal{min-height:var(--ctl-h-pri);background:var(--teal-fill);color:var(--on-fill);font-weight:600}

/* NIEBEZPIECZNY — cichy z cynobrowym napisem i koszem w znaczniku */
.btn.danger{color:var(--verm-t)}
.btn.danger .ic{color:var(--verm-t)}

/* PRZEŁĄCZNIK — cichy ze stanem */
.btn[aria-pressed="true"],.btn.on{background:var(--raised);color:var(--amber-t);box-shadow:inset 0 0 0 1px var(--amber)}

/* IKONA */
.btn.icon{width:var(--ctl-h);min-width:var(--ctl-h);min-height:var(--ctl-h);padding:0;background:transparent}
@media (hover:hover){.btn.icon:not([disabled]):hover{background:var(--quiet-bg-hover)}}
.btn.icon.onphoto{border-radius:50%;background:rgba(23,24,26,.72);color:#fff}
@media (hover:hover){.btn.icon.onphoto:not([disabled]):hover{background:rgba(23,24,26,.88)}}

/* STANY wspólne dla wszystkich rodzajów */
.btn:focus-visible{outline:2px solid var(--teal-t);outline-offset:2px}
.btn.onphoto:focus-visible{outline-offset:1px;box-shadow:0 0 0 4px rgba(23,24,26,.6)}
.btn[disabled]{opacity:.45;cursor:not-allowed;background:transparent;color:var(--muted);border:0;box-shadow:none}
.btn.pri[disabled],.btn.teal[disabled]{opacity:.55;background:transparent;color:var(--muted);box-shadow:inset 0 0 0 1px var(--line-strong);border-style:none}
.btn.armed{background:rgba(212,85,58,.12);color:var(--verm-t);box-shadow:inset 0 0 0 1px var(--verm);width:auto;white-space:nowrap}
.btn.armed .ic{color:var(--verm-t)}
.btn.is-busy::after{width:16px;height:16px;margin:-8px 0 0 -8px;border-width:2px}
.hl.benchmode .btn.is-busy::after{width:22px;height:22px;margin:-11px 0 0 -11px}

/* odstępy w rzędach: pola dotyku sąsiadów nigdy się nie nakładają */
.row:has(>.btn),.ptools,.menu{column-gap:max(var(--ctl-space),8px);row-gap:max(var(--ctl-space),8px)}
.btn.more{margin-left:auto}

/* przy stole: ciche dostają widoczne tło, żeby palec w rękawicy widział cel */
.hl.benchmode .btn,.hl.benchmode .btn.ghost{background:var(--raised)}
.hl.benchmode .btn.quiet{background:var(--surface)}
.hl.benchmode .btn.icon{width:var(--ctl-h);min-width:var(--ctl-h)}

/* moduły stołu: sterowanie używane przy obrazie na żywo / trwającym pomiarze zachowuje wymiary */
.btn.keep{min-height:44px}
.btn.icon.keep{width:44px;min-width:44px}
.hl.benchmode .btn.keep{min-height:56px}
.hl.benchmode .btn.icon.keep{width:56px;min-width:56px}

/* SEG — przełącznik jednego z kilku */
.seg{padding:2px;gap:2px}
.seg button{min-height:calc(var(--ctl-h) - 4px);padding:0 10px;font:500 13px/18px "Inter",system-ui,sans-serif}
@media (pointer:coarse){.seg button{min-height:40px;font-size:14px}}
.hl.benchmode .seg button{min-height:52px;font-size:16px}
.chip-btn{min-height:28px;padding:0 10px}

/* stopka okna */
#sheet .row.end{gap:8px}
@media (max-width:700px){#sheet .row.end>.btn:not(.danger){flex:1 1 0}}

/* MENU (komponent opisany niżej) */
#menu{position:fixed;inset:0;z-index:36;pointer-events:none}
#menu[hidden]{display:none}
#menu .menuscrim{position:absolute;inset:0;pointer-events:auto;background:transparent}
.menu{position:fixed;pointer-events:auto;min-width:200px;max-width:min(320px,calc(100vw - 16px));max-height:min(70vh,480px);overflow:auto;
  display:flex;flex-direction:column;gap:0;padding:6px;background:var(--raised);border-radius:10px;box-shadow:0 12px 32px rgba(0,0,0,.45),0 0 0 1px var(--line)}
.menu-item{position:relative;display:flex;align-items:center;gap:10px;width:100%;min-height:36px;padding:0 12px;border:0;border-radius:6px;
  background:transparent;color:var(--ink);font:400 14px/20px "Inter",system-ui,sans-serif;text-align:left;text-decoration:none;cursor:pointer;white-space:nowrap}
.menu-item .ic{width:18px;height:18px;color:var(--muted)}
.menu-item:focus{outline:none}
.menu-item:focus-visible,.menu-item:hover{background:var(--quiet-bg-hover)}
.menu-item[aria-disabled="true"]{color:var(--muted);cursor:default}
.menu-item.danger,.menu-item.danger .ic{color:var(--verm-t)}
.menu-item.armed{background:rgba(212,85,58,.12);color:var(--verm-t);box-shadow:inset 0 0 0 1px var(--verm)}
.menu-sep{height:1px;margin:6px 4px;background:var(--line)}
.menu-note{padding:6px 12px 8px;color:var(--muted);font:400 13px/18px "Inter",system-ui,sans-serif;white-space:normal}
.vh{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
@media (pointer:coarse){.menu-item{min-height:48px;font-size:15px}}
.hl.benchmode .menu-item{min-height:56px;font-size:17px}
/* telefon: menu jako arkusz od dołu */
@media (max-width:700px){
  #menu .menuscrim{background:rgba(23,24,26,.62)}
  .menu{left:0 !important;right:0;top:auto !important;bottom:0;width:100%;max-width:none;max-height:70vh;border-radius:16px 16px 0 0;
    padding:8px 8px calc(12px + env(safe-area-inset-bottom));box-shadow:0 -10px 30px rgba(0,0,0,.4)}
  .menu-title{display:block;padding:6px 12px 8px;font:700 16px/22px "Space Grotesk",system-ui,sans-serif}
}
.menu-title{display:none}
@media (prefers-reduced-motion:no-preference){
  .menu{animation:fx-fade-in var(--dur-fast) var(--ease-out)}
  @media (max-width:700px){.menu{animation:fx-sheet-up var(--dur) var(--ease-out)}}
}
```

### Do usunięcia albo zmiany w istniejącym `hub.css` (hurtem)

Stan na `pwa/hub2/hub.css` z wersji hub2 212. Wykonawca usuwa te deklaracje (nie całe reguły, jeśli
reguła ma też coś innego):

1. `hub.css:52` `.btn{…}` — zastąpione nowym `.btn` (usunąć całą regułę, nowa jest na końcu).
2. `hub.css:55-58` `.btn.pri`, `.btn.ghost`, `.btn.quiet`, `.btn.icon{width:44px…}` — usunąć.
3. `hub.css:59` — z listy fokusu usunąć `.btn:focus-visible` (jest w nowym bloku).
4. `hub.css:235` `.btn.danger::before{…romb…}` — usunąć (romb znika). **Wszystkie** miejsca z
   `class="btn danger"` dostają `${icon('trash')}` przed napisem (dziś 19 wystąpień w 11 plikach: `grep -n "btn danger" pwa/hub2/*.js`).
5. `hub.css:236` `.btn.on{…}` — usunąć (nowa reguła przełącznika).
6. `hub.css:237` `.btn.icon.quiet{min-width:44px}` — usunąć.
7. `hub.css:254`, `:1286` (fragment `.lot .btn`, `.pline .btn`), `:1301` (fragment `.lot .btn`) — usunąć
   `min-height` dla `.lot .btn` i `.pline .btn`. Selektory `.seg button`, `.chip-btn`, `.inp.num.small`, `.catrow`
   w tych regułach zostają.
8. `hub.css:865` `body.benchmode .btn{…}` i `:866` `body.benchmode .seg button{…}` — usunąć (zmienne `.hl.benchmode`).
9. `hub.css:1031-1036`, `:1043-1044` — z list selektorów usunąć `.btn` i `.btn.pri/.btn.teal` (hover i
   naciśnięcie są w nowym bloku); reszta selektorów (`.chip-btn`, `.seg button`, `.pick`…) zostaje.
   Ważne: `transform:scale(.97)` przy naciśnięciu `.btn` zostaje (reguła 1043 dla `.btn` zostawić, tylko
   `background-image` z 1034 usunąć).
10. `hub.css:1049` `.btn[disabled]{…dashed…}` i `:370` `.btn[disabled]` — usunąć.
11. `hub.css:1100-1101` `.btn.armed` — usunąć (nowa reguła).
12. `hub.css:1359-1360` `.codeline .recheck{…}` — usunąć razem z przyciskiem (znika, patrz karta).
13. `hub.css:1348-1351`, `:1353` `.dragh…` — zostają tylko dla trybu układania (`.arranging .dragh`), poza nim
    `display:none` (patrz karta).
14. `hub.css:1531`, `:1615` `.chat-hd .btn.icon{width:40/44px;min-height:40/44px}` — usunąć (zmienne).
15. `hub.css:1356` `.where .lotbtns .btn{padding-inline:10px}` — usunąć.
16. `hub.css:1227-1230` (`.actbar>.btn`) — zostawić bez zmian: to zawijanie długich napisów w pasku
    akcji telefonu, nie wysokość.

**Czego nie ruszać w tym etapie:** `.inp` (48 px — pole tekstowe to nie przycisk), `.search`, `.nav`
w szynie, `.tab` dolnych zakładek, `.pick`, `.prow`, `.boxrow`, `.wl`, `.tabbtn` i `.tab` testerów (zakładki
modułów stołu), `.slot`, `.tick`. To etap 6.

Kontrola po wdrożeniu (do testu przeglądarkowego): na karcie części przy 1440×900 każdy `.btn`
ma `getBoundingClientRect().height` = 32 (± 1); przy emulacji dotyku 390×844 każdy `.btn:not(.pri)` ma
36, `.btn.pri` 44, a `::before` ≥ 44×44; dla każdej pary sąsiednich przycisków w tym samym rzędzie
prostokąty `::before` się nie przecinają (sprawdzić przez `elementFromPoint` w punkcie środka odstępu:
nie może trafić w żaden z dwóch przycisków, gdy odstęp ≥ 8 px).

---

### Komponent MENU — specyfikacja

**Znacznik wyzwalacza** (w widoku, rysowany zwykłym `innerHTML`):

```html
<button type="button" class="btn icon more" id="mt-card-more"
  data-act="menu-open" data-v="card-more"
  aria-haspopup="menu" aria-expanded="false" aria-controls="menu-pop"
  aria-label="Więcej: część" data-tip="Więcej: część">{icon('more')}</button>
```

Wyzwalacz z napisem (np. „Zmień miejsce…”) wygląda tak samo, tylko klasa `btn` (cichy) i napis
zamiast ikony; `data-v` = nazwa menu + parametr, np. `place:812` (numer wpisu stanu).

**Gospodarz menu** — jeden na stronę, **poza** `#view` i `#sheet`, dopisany w `index.html` za `#sheet`:

```html
<div id="menu" hidden></div>
```

Dzięki temu przerysowanie widoku (`innerHTML` w `renderView`) i okna (`renderSheet`) nie niszczy
otwartego menu. Menu przerysowuje się samo po każdym `render()`.

**Stan:** `state.menu = {name, v, anchor: {act, v, i}, focus: 0}` (`anchor.i` = który z pasujących
wyzwalaczy — tak samo, jak `confirmTap` szuka uzbrojonego przycisku, `core.js:470-478`).

**Rejestr treści** (nowy plik `pwa/hub2/menu.js`, eksport `MENUS`, łączony w `hub.js` jak `SHEETS`):

```js
// Każde menu to funkcja (v) => {title, items}. Pozycja:
// {act, v, label, icon, href, danger, arm: 'tap'|'word'|undefined, sep: true, note: 'tekst', hidden: bool}
MENUS['card-more'] = (v) => ({title: t('menu.more_part'), items: [...]});
```

Renderer (`renderMenu()` w `menu.js`, wołany w `hub.js:render()` zaraz po `renderSheet()`):

```html
<div class="menuscrim" data-act="menu-close"></div>
<div class="menu" role="menu" id="menu-pop" aria-labelledby="mt-card-more">
  <span class="menu-title" aria-hidden="true">Więcej: część</span>   <!-- widać tylko na telefonie -->
  <button type="button" class="menu-item" role="menuitem" tabindex="-1" data-act="part-measure" data-v="126">{icon('bolt')}<span>Zmierz testerem…</span></button>
  <a class="menu-item" role="menuitem" tabindex="-1" href="#/history/part/126" data-act="menu-close">{icon('clock')}<span>Historia zmian</span></a>
  <div class="menu-sep" role="separator"></div>
  <button type="button" class="menu-item danger" role="menuitem" tabindex="-1" data-act="delete-ask" data-arm="word">{icon('trash')}<span>Usuń część…</span></button>
  <span class="vh" aria-live="polite" id="menu-live"></span>
</div>
```

**Położenie.**
- Komputer (szerzej niż 700 px): okienko przyczepione do wyzwalacza, `position:fixed`. Prawy brzeg
  menu równo z prawym brzegiem wyzwalacza; góra 4 px pod nim. Jeśli pod spodem brak miejsca na całe
  menu, otwiera się nad wyzwalaczem. Jeśli lewy brzeg wyszedłby poza ekran — przesunięcie do 8 px od
  krawędzi. Liczone po każdym `render()` i na `resize`/`scroll` (przewinięcie strony przy otwartym
  menu **zamyka** menu — prościej i przewidywalnie).
- Telefon (≤ 700 px): arkusz od dołu przez całą szerokość, z przyciemnionym tłem i tytułem menu
  (CSS wyżej). Powód: na telefonie mały dymek przy krawędzi jest trudny do trafienia, a arkusz od dołu
  jest już znany z okien Huba.

**Otwieranie i zamykanie.**
- `menu-open`: ustawia `state.menu`, `aria-expanded="true"` na wyzwalaczu, fokus na pierwszą pozycję
  (myszą: fokus na samym `.menu`, bez obrysu; klawiaturą: pierwsza pozycja).
- Zamyka: kliknięcie w tło (`menu-close`), Escape, Tab, zmiana adresu, przewinięcie strony (komputer),
  wybór pozycji. Po zamknięciu fokus wraca na wyzwalacz (szukany po `anchor`).
- Gdy wyzwalacza po przerysowaniu już nie ma (inna strona, część usunięta) — menu się zamyka bez
  przenoszenia fokusu.

**Klawiatura** (obsługa w `menu.js`, `keydown` na `#menu`, z `stopPropagation`, żeby Escape nie zamknął
też okna pod spodem ani czatu):

| Klawisz | Na wyzwalaczu | W menu |
|---|---|---|
| Enter / Spacja | otwiera, fokus na pierwszą pozycję | wykonuje pozycję |
| Strzałka w dół | otwiera, fokus na pierwszą | następna pozycja (z końca na początek) |
| Strzałka w górę | otwiera, fokus na ostatnią | poprzednia pozycja |
| Home / End | — | pierwsza / ostatnia |
| litera | — | następna pozycja zaczynająca się na tę literę |
| Escape | — | zamyka, fokus na wyzwalacz |
| Tab / Shift+Tab | — | zamyka, fokus na wyzwalacz (następny Tab idzie dalej normalnie) |

Pozycje mają `tabindex="-1"` i fokus przenoszony skryptem (tzw. „roving focus”), separatory i notki
są pomijane. `aria-disabled="true"` pozycja dostaje fokus, ale nic nie robi.

**Wykonanie pozycji przez centralny dyspozytor.** Pozycje mają zwykłe `data-act`, więc wykonuje je
istniejący `document.addEventListener('click', …)` z `hub.js`. Zmiana w dyspozytorze (kilka linii):

```js
const inMenu = el.closest('#menu');
// Pozycja zwykła: menu zamyka się PRZED czynnością (czynność może otworzyć okno).
const armTap = el.dataset.arm === 'tap';
if (inMenu && !armTap && el.dataset.act !== 'menu-close') state.menu = null;
result = await action(el.dataset.v, el, event);
// Pozycja z drugim dotknięciem: po pierwszym dotknięciu confirmTap() zwraca false → menu ZOSTAJE.
// Po drugim (czynność wykonana, wynik !== false) → menu się zamyka.
if (inMenu && armTap && result !== false) state.menu = null;
```

**Niebezpieczna pozycja z drugim dotknięciem (`data-arm="tap"`, zasada „b”).** Czynność woła
`confirmTap(el)` jak dziś. Pierwsze dotknięcie zamienia napis pozycji na „Stuknij jeszcze raz, by usunąć”
(`common.tap_again`) i dostaje klasę `armed`; menu zostaje otwarte, bo czynność zwróciła `false`, więc
dyspozytor nic nie przerysowuje i menu nie zamyka. Fokus zostaje na tej pozycji, a `menu.js` wpisuje
ten sam tekst do `#menu-live` (czytnik ekranu go przeczyta). Gdy menu przerysuje się w trakcie (np.
czat skończył zadanie), `rearm()` z `core.js:511` odnajduje pozycję po `data-act` + `data-v` + indeksie
i przywraca wygląd uzbrojony — dlatego **pozycje menu muszą mieć stabilne `data-act`/`data-v`** (bez
losowych identyfikatorów). Po 4 s bez drugiego dotknięcia pozycja wraca do zwykłej, menu zostaje otwarte.
Escape albo kliknięcie obok rozbraja (`disarm()`) i zamyka.

**Pozycja „wpisz słowo” (`data-arm="word"`, zasada „c”).** Pozycja tylko otwiera istniejące okno
z polem (np. `delete-part`, `card.js:657`); menu zamyka się jak przy zwykłej pozycji. Atrybut
`data-arm="word"` służy wyłącznie do wyglądu (cynober, wielokropek w napisie) i testów — dyspozytor traktuje
ją jak zwykłą pozycję (warunek wyżej patrzy tylko na `data-arm="tap"`).

**Pozycja „da się cofnąć” (zasada „a”, np. „Wyjmij z pudełka”).** Zwykła pozycja: wykonuje od razu,
menu się zamyka, dymek z „Cofnij”.

**Kolejność pozycji w każdym menu:** najczęstsze u góry; pozycje otwierające kolejne okno z wielokropkiem;
separator; niebezpieczne na dole (scalanie, usuwanie). Notka (`note`) — szary tekst bez czynności —
tylko w menu zapasowym Asystenta (np. „Czat jest wyłączony — te zlecenia idą prosto do asystenta”).

---

# (c) Napisy na przyciskach (P3.15)

### Reguły

1. **Czasownik + rzecz.** „Zmień miejsce”, „Dodaj zdjęcie”, „Usuń część”. Rzecz można pominąć, gdy
   wynika z miejsca („Zapisz” obok pola ilości, „Edytuj” w nagłówku karty).
2. **Najwyżej 2–3 słowa.** Liczby i kody się nie liczą („Włóż do M03”, „Ponumeruj wszystkie 4”).
3. **Zdanie z wielkiej litery, reszta małymi.** Nie „Zapytaj Asystenta”, tylko „Zapytaj asystenta”
   (wyjątek: nazwa kontrolki „Asystent” jako rzeczownik własny przycisku).
4. **Bez zdań i bez znaków zapytania na przyciskach.** Pytanie idzie do podpowiedzi albo do okna.
5. **Wielokropek „…” tylko wtedy, gdy przycisk otwiera dalszy wybór** (okno, menu, wybór pudełka).
   Przycisk, który od razu coś robi, wielokropka nie ma. Dlatego: „Usuń część…” (okno z wpisaniem nazwy)
   — tak; „Scal z inną częścią…” (okno wyboru) — tak; „Zamontuj w…” — tak; „Opisz później…” — tak;
   „Wyjmij” (robi od razu) — nie.
6. **Stan nie zmienia napisu przełącznika** — mówi go `aria-pressed` i wygląd (reguła z części b).
7. **Ikona nie powtarza napisu.** Przycisk z napisem ma ikonę tylko wtedy, gdy pomaga ją rozpoznać
   w rzędzie (minus przy „Wziąłem 1”, plus przy „Odłożyłem 1”); znak w treści napisu (⚡) jest zakazany —
   ikona idzie z zestawu `icon()`.
8. **Zgodność z `docs/nazwy-hub2.md`** jest ważniejsza niż skracanie: „Usuń”, „Zapisz”, „Dodaj + rzecz”,
   „Pudełko”, „Włóż do pudełka” / „Włóż do {code}”, „Przenieś”, „Bez pudełka”, „Wybierz pudełko”,
   „Etykieta”, „Zamknij”, „Uwagi”, „Anuluj” (tylko w stopce formularza).
9. **Angielski:** te same reguły; „Sentence case”; czasownik w trybie rozkazującym („Change place…”).

### Przykłady przed → po (prawdziwe klucze z `pwa/hub2/i18n/pl.json`)

| Klucz | PL dziś | PL po | EN dziś | EN po | Reguła |
|---|---|---|---|---|---|
| `review.ask` | Napisz notatkę i przeanalizuj ponownie | (przycisk znika z karty) → chip czatu `chat.job.review` „Przeanalizuj z notatką” | Write a note and analyse again | Re-analyse with a note | 2 (zdanie), P3.13 |
| `review.again` | Nowa notatka i ponowna analiza | (znika — ta sama czynność co wyżej, ten sam chip) | New note and analyse again | — | 1, scalenie |
| `ast.datasheet_one` | Zleć asystentowi | → chip `chat.job.datasheet` „Znajdź datasheet” | Ask the assistant | Find the datasheet | 1 (brak rzeczy) |
| `card.sug_check` | Czy to nadal dobre pudełko? Zapytaj asystenta | → chip `chat.job.box` „Dobierz pudełko” | Is this still the right box? Ask the assistant | Suggest a box | 4 (pytanie), 2 |
| `card.sug_ask` | Zapytaj asystenta o pudełko | → ten sam chip „Dobierz pudełko” | Ask the assistant which box | Suggest a box | 2 |
| `pins.describe_now` | Opisz z asystentem | → chip `chat.job.pins` „Opisz piny” | Describe with the assistant | Describe the pins | 1 |
| `card.low_on` / `card.low_off` | Kończy się / Już się nie kończy | jeden napis „Kończy się” + `aria-pressed` | Running low / Not running low | Running low | 6 |
| `card.move` + `card.take_out` + `card.put_in_box` | Przenieś / Wyjmij / Włóż do pudełka | jedna kontrolka: w pudełku `card.place_change` „Zmień miejsce…”, bez pudełka `card.put_in_box` „Włóż do pudełka…” | Move / Take out / Put in a box | Change place… / Put in a box… | scalenie, 5 |
| `unit.add_one` + `unit.add_many` | Dodaj sztukę / Dodaj kilka | jedno `unit.add_units` „Dodaj sztuki…” | Add a unit / Add several | Add units… | scalenie, 5 |
| `card.measure` (w kodzie z „⚡ ”) | ⚡ Zmierz testerem | „Zmierz testerem…” (ikona `bolt`, w menu) | ⚡ Measure with tester | Measure with tester… | 7, 5 |
| `card.mark_checked_next` | Sprawdzone → następna | bez zmian (strzałka mówi, dokąd idzie) | Checked → next | bez zmian | — |
| `pins.same_as` | Tak samo jak inna część… | „Jak w innej części…” | Same as another part… | Copy from a part… | 2 |
| `card.cat_others` | Pokaż inne z tej kategorii | bez zmian — to link `.linkish`, nie przycisk | Show others in this category | bez zmian | (c) dotyczy przycisków |
| `review-cancel` / `pins-cancel` (`common.cancel`) | Anuluj | nowy `common.call_off` „Odwołaj” | Cancel | Call off | 8 („Anuluj” tylko w stopce formularza) |
| `card.share` | Udostępnij | bez zmian, ale w menu „⋯” | Share | bez zmian | — |
| `find.open` | Otwórz | (znika — nazwa części w „Masz to” już otwiera kartę; patrz część (d), „Karta części i Szukaj”) | Open | — | scalenie |
| `card.delete` | Usuń część… | bez zmian (okno z wpisaniem nazwy → wielokropek słuszny), w menu na dole | Delete part… | bez zmian | 5 |
| `card.merge` | Scal z inną częścią… | bez zmian, w menu nad separatorem niebezpiecznych | Merge with another part… | bez zmian | 5 |
| `inside.into` | Zamontuj w… | bez zmian, w menu „⋯” karty | Mount in… | bez zmian | 5 |
| `inside.out_box` | Do pudełka… | „Włóż do pudełka…” | Into a box… | Put in a box… | 1, 8 |
| `boxes.photo_add` | Zrób zdjęcie pudełka | bez zmian (dobry wzór: czasownik + rzecz, 3 słowa) | Take a photo of the box | bez zmian | — |
| `proj.more` | Więcej działań projektu | „Więcej: projekt” (podpowiedź ikony „⋯”) | More project actions | More: project | wzór nazw menu |

Nowe klucze z tej tabeli (dopisać do `pl.json` i `en.json`, plus wpisy w
`docs/zgodnosc-hub2-celowe.json` dla zmienionych starych):

| Klucz | PL | EN |
|---|---|---|
| `card.place_change` | Zmień miejsce… | Change place… |
| `card.place_menu.move` | Przenieś do innego… | Move to another box… |
| `card.place_menu.unbox` | Wyjmij z pudełka | Take out of the box |
| `card.place_menu.add` | Dodaj drugie miejsce… | Add a second place… |
| `card.assistant` | Asystent | Assistant |
| `card.assistant_tip` | Asystent: zlecenia dla tej części | Assistant: jobs for this part |
| `card.edit` | Edytuj | Edit |
| `card.arrange` | Ułóż sekcje | Arrange sections |
| `card.arrange_bar` | Układasz sekcje karty: strzałki albo przeciąganie. | Arranging the card's sections: arrows or drag. |
| `card.arrange_up` / `card.arrange_down` | Wyżej / Niżej | Move up / Move down |
| `card.photo_tools` | Zdjęcie | Photo |
| `card.ask_assistant` | Poproś Asystenta | Ask the Assistant |
| `unit.add_units` | Dodaj sztuki… | Add units… |
| `card.toolbar` | Czynności części | Part actions |
| `card.datasheet_n` | Datasheet {n} | Datasheet {n} |
| `unit.how_many_new` | Ile sztuk | How many |
| `common.call_off` | Odwołaj | Call off |
| `menu.more_part` | Więcej: część | More: part |
| `menu.more_pins` | Więcej: piny | More: pins |
| `menu.assistant_off` | Czat nie działa ({reason}) — te zlecenia idą prosto do asystenta. | Chat is off ({reason}) — these jobs go straight to the assistant. |
| `chat.job.review` | Przeanalizuj z notatką | Re-analyse with a note |
| `chat.job.rate` | Oceń przydatność | Rate usefulness |
| `chat.job.rate_again` | Oceń ponownie | Rate again |
| `chat.job.datasheet` | Znajdź datasheet | Find the datasheet |
| `chat.job.pins` | Opisz piny | Describe the pins |
| `chat.job.box` | Dobierz pudełko | Suggest a box |
| `chat.job.ask_note` | Co asystent ma wiedzieć o tej części? Napisz to, wyślę z kartą do potwierdzenia. | What should the assistant know about this part? Write it and I'll send a card to confirm. |
| `chat.job.note_ph` | np. To LM2596, nie LM2576 | e.g. This is an LM2596, not an LM2576 |
| `chat.job.chips` | Zlecenia dla tej części | Jobs for this part |
| `find.tab_off` | Wróć do wyników | Back to the results |

---

# (d) Ekran po ekranie: dziś → po zmianie

## Karta części i Szukaj (wzorzec)

Skróty rodzajów w tabelach: **G** = główny, **C** = cichy, **I** = ikona, **M** = pozycja menu
(w nawiasie które menu), **A** = zastąpione przez Asystenta (chip czatu + pozycja menu zapasowego),
**S** = scalone z… , **—** = znika (z podaniem, czym jest dostępne).

---

### A. Karta części

#### A.1 Każda kontrolka dziś → po zmianie

Kolumna „dziś” podaje napis, `data-act` i klasę z kodu. „Klucz” — istniejący albo nowy (nowe są w
część (b), tabela nowych kluczy). Powód tylko tam, gdzie nie jest oczywisty.

##### Nagłówek karty (`card.js:484-493`)

| Dziś | Po zmianie | Napis PL / EN | Klucz | Powód |
|---|---|---|---|---|
| „#126” `copy-text` `chip no copyable` (`card.js:146`) | bez zmian — chip | #126 | — | chip = wartość |
| „P284” `copy-text` chip `pt` | bez zmian — chip | P284 | — | |
| „Do sprawdzenia” chip `ck` (nie przycisk) | bez zmian | | `chip.check` | |
| „Sprawdzone” / „Sprawdzone → następna” / „… → do listy” `checked` `.btn` (`card.js:488`) | **C** z ikoną `check`, zaraz za chipem „Do sprawdzenia” | bez zmian | `card.mark_checked*` | Stała obok swojego znacznika (P3.14); nie główny — główny to „Wziąłem 1” |
| znacznik pracy asystenta `aibusy` (`review.js:58`) | bez zmian (to stan, nie przycisk) | | | |
| tytuł (w podglądzie: link `peek-full`) | bez zmian | | | |
| kategoria `card-cat-pick` `.chip-btn` (`card.js:419`) | bez zmian rodzaju (wartość do zmiany), 28 px | | `card.cat_change` (podpowiedź) | |
| „Pokaż inne z tej kategorii” `peek-full` `.linkish` | bez zmian (link) | | `card.cat_others` | |
| — (nowe) | **C** „Edytuj” w pasku nagłówka, ikona `edit`, `data-act="fields"` | Edytuj / Edit | `card.edit` (podpowiedź: `card.edit_fields`) | przeniesione z dolnego rzędu `pacts`; edycja jest częsta i dotyczy całej karty, więc stoi przy tytule |
| — (nowe) | **C** „Asystent”, ikona `spark`, `data-act="assistant" data-v="{id}"` | Asystent / Assistant | `card.assistant`, podpowiedź `card.assistant_tip` | P3.13 — opis w A.6 |
| — (nowe) | **I** „⋯” `menu-open` `card-more` | (Więcej: część / More: part) | `menu.more_part` | P3.11 — treść w A.3 |

##### Dolny rząd czynności `pacts` (`card.js:507-517`) — **cały rząd znika**

| Dziś | Po zmianie | Napis PL / EN | Klucz |
|---|---|---|---|
| „Edytuj pola” `fields` `.btn` | **C** w nagłówku (wyżej) | Edytuj / Edit | `card.edit` |
| „⚡ Zmierz testerem” `part-measure` `.btn` | **M** (⋯ karty), ikona `bolt` (nowa) | Zmierz testerem… / Measure with tester… | `card.measure` (+ „…” w wartości) |
| „Historia zmian” `<a class="btn" href="#/history/part/{id}">` | **M** (⋯), link, ikona `clock` | Historia zmian / Change history | `card.history` |
| „Śledź sztuki” `unit-track` (pokazywane, gdy `canTrack()`; dziś `canTrack` zawsze `false`, `units.js:68`) | — (martwy kod: przycisk nigdy się nie pokazuje; sekcja „Sztuki” jest na każdej karcie). Usunąć wywołanie z `card.js:511`, akcję zostawić. | | |
| „Etykieta” `label-open` `.btn` | **M** (⋯), ikona `tag` | Etykieta… / Label… | `label.button` (+ „…”) |
| „Udostępnij” `share-part` (tylko gdy `navigator.share`) | **M** (⋯) | Udostępnij / Share | `card.share` |
| „Kopiuj link” `copy-link` — **dziś bez przycisku** (dziennik etapu 3, „otwarte”) | **M** (⋯), ikona `link` | Kopiuj link / Copy link | `card.copy_link` (istnieje) |
| „Scal z inną częścią…” `merge-open` `.btn` | **M** (⋯), pod separatorem, ikona `move` | bez zmian | `card.merge` |
| „Dodaj do środka” `inside-add` `.btn` (gdy brak sekcji „W środku”) | **M** (⋯) | Dodaj do środka… / Put inside… | `inside.add` (+ „…”) |
| „Usuń część…” `delete-ask` `.btn.danger` | **M** (⋯), ostatnia, `danger`, `data-arm="word"`, ikona `trash` | bez zmian | `card.delete` |

##### Zdjęcie (`card.js:361-382`)

| Dziś | Po zmianie | Napis / podpowiedź | Klucz | Powód |
|---|---|---|---|---|
| duże zdjęcie `part-photos` `.pbig` | bez zmian (dotknięcie = galeria) | podpowiedź `card.photo_open` | | |
| licznik „1 / 3” chip `pcount` | bez zmian (w lewym górnym rogu zamiast prawego — prawy górny róg zajmuje teraz pasek ikon) | | | ikony nie mogą nachodzić na licznik |
| miniatury `photo` (`.pstrip`) | bez zmian | | | |
| brak zdjęcia: duże pole `part-photo-src` `.pbig.none` | bez zmian (to jest jedyny przycisk dodania, gdy zdjęcia nie ma) | `card.photo_add` | | |
| „Dodaj zdjęcie” `part-photo-src` `.btn.quiet` w `.ptools` pod zdjęciem | **I** `onphoto` na zdjęciu, ikona `camera` | Dodaj zdjęcie / Add photo | `card.photo_add` | P3.14 |
| „Ustaw jako główne” `photo-main` `.btn.quiet` | **I** `onphoto`, ikona `star` (nowa), tylko gdy zdjęcie nie jest główne i nie jest obrazkiem z testera | Ustaw jako główne | `card.photo_main` | |
| „Usuń zdjęcie” `photo-del` `.btn.quiet` | **I** `onphoto`, ikona `trash`; **od razu + „Cofnij”** (zasada „a” — `card.js:823` już używa `undoToast`, zdjęcie wraca z Historii) | Usuń zdjęcie | `card.photo_remove` | brak potwierdzenia jest zgodny z `docs/usuwanie-hub2.md` |
| galeria (okno `part-photos`, `card.js:392-407`): „Ustaw jako główne” `.btn`, „Usuń zdjęcie” `.btn.quiet`, „Dodaj zdjęcie” `.btn` w pasku miniatur | te same trzy **I** `onphoto` na dużym zdjęciu w oknie (ten sam znacznik co na karcie, funkcja `photoTools(photo)` współdzielona) | jw. | | jeden wzór w obu miejscach |

##### „Gdzie leży” (`card.js:189-220`, `suggestion` `:338-355`)

| Dziś | Stan | Po zmianie | Napis PL / EN | Klucz | Powód |
|---|---|---|---|---|---|
| ikona „?” `part-suggest` `.btn.quiet.icon.recheck` przy kodzie pudełka (`card.js:198`) | w pudełku | **A** (chip „Dobierz pudełko”) | | `chat.job.box` | ikona „?” nie mówi, że pyta asystenta (P3.15) |
| „Przenieś” `move-box` `.btn` (`:211`) | w pudełku | **S** → kontrolka miejsca „Zmień miejsce…” (C, menu) → pozycja 1 | Przenieś do innego… / Move to another box… | `card.place_menu.move` | P3.12 |
| „Wyjmij” `unbox` `.btn.ghost` (`:212`) | w pudełku | **S** → „Zmień miejsce…” → pozycja 2, od razu + „Cofnij” | Wyjmij z pudełka / Take out of the box | `card.place_menu.unbox` | |
| „Włóż do pudełka” `put-box` `.btn.ghost` (`:199`, przy pierwszym wpisie) | w pudełku (dokłada **drugie** miejsce) | **S** → „Zmień miejsce…” → pozycja 3 | Dodaj drugie miejsce… / Add a second place… | `card.place_menu.add` | dziś ten sam napis robi coś innego niż przy części bez pudełka |
| „Włóż do pudełka” `put-box` | bez pudełka | **C** kontrolka miejsca, **bez menu** — od razu otwiera wybór pudełka | Włóż do pudełka… / Put in a box… | `card.put_in_box` (+ „…”) | jedna czynność → bez menu (część (b)) |
| „Wyjmij” `inside-out` `.btn` (`:213`) | zamontowane w rzeczy | **C** kontrolka miejsca, od razu otwiera okno `inside-out` | Wyjmij… / Take out… | `inside.take_out` (+ „…”) | |
| „Zamontuj w…” `inside-into` `.btn.ghost` (`:193`) | każdy, gdy `canMount` i nie narzędzie | **M** (⋯ karty), grupa „miejsce” | Zamontuj w… | `inside.into` | rzadkie (mount ma sens głównie w działach rzeczy) |
| „Włóż do {code}” `put-suggested` `.btn` / `.btn.pri` (`:351`) | bez pudełka, jest propozycja | **C** z ikoną `move` w bloku propozycji (nie główny nigdy) | bez zmian | `card.sug_put` | ma być jeden główny; dziś bywał drugim |
| „Dodaj pudełko „{name}”” `sort-new-box` `.btn` (`:349`) | propozycja nowego pudełka | **C** z ikoną `plus` | bez zmian | `card.sug_create` | |
| „Zapytaj ponownie” / „Zapytaj asystenta o pudełko” `part-suggest` `.btn.quiet` (`:345`) | bez pudełka | **A** (chip „Dobierz pudełko”) | | `chat.job.box` | |
| „Czy to nadal dobre pudełko? Zapytaj asystenta” `part-suggest` `.btn.quiet` (`:342`) | w pudełku (stara gałąź `suggestion`) | **A** jw. | | | trzecie wejście do tej samej czynności |
| chip „Ma etykietę” (`labeledChip`) | | bez zmian | | | |
| tytuł sekcji „Gdzie leży” `side-fold` + uchwyt `dragh` | | nagłówek zwijany wg A.5, uchwyt tylko w trybie układania | | | |

##### „W środku” (`inside.js:31-50`) — rzecz z zawartością

| Dziś | Po zmianie | Napis PL / EN | Klucz |
|---|---|---|---|
| nazwa części (link `peek-full`) | bez zmian | | |
| „Wyjmij” `inside-out` `.btn.ghost` w każdym wierszu | **C** w wierszu (bez ikony `close`) | Wyjmij… / Take out… | `inside.take_out` (+ „…”) |
| „Dodaj kartę” `inside-promote` `.btn.ghost` w wierszu linijki | **C** w wierszu | Dodaj kartę… / Add a card… | `inside.promote` (+ „…”) |
| „Usuń linijkę” `inside-line-del` `.btn.quiet.icon` | **I** `trash` w wierszu; od razu + „Cofnij” (`inside.js:25` już `undoToast`) | podpowiedź `inside.line_remove` | |
| „Dodaj do środka” `inside-add` `.btn` (dół sekcji) | **C** z `plus` | Dodaj do środka… | `inside.add` |

##### „Ilość” (`card.js:94-118`)

| Dziś | Po zmianie | Napis PL / EN | Klucz | Powód |
|---|---|---|---|---|
| „Wziąłem 1” `take` `.btn.pri` (`:110`) | **G** — jedyny główny karty; pierwszy w rzędzie ilości | bez zmian | `card.take_one` | |
| „Odłożyłem 1” `put-back` `.btn` / `.btn.pri` gdy nie da się wziąć (`:108`) | **C** z `plus`; **G** tylko gdy „Wziąłem 1” nie ma (przy zerze) — reguła zastępstwa | bez zmian | `card.put_back_one` | |
| „Dokładna / Około / Jest” `q-kind` `.seg` | `.seg` (część (b)) | bez zmian | `card.q.*` | |
| pole liczby `#qn` | bez zmian (`.inp.num`, 48 px — pole to nie przycisk) | | | |
| „Zapisz” `q-save` `.btn` z ikoną `check` | **C** bez ikony | Zapisz / Save | `card.save` | ikona „ptaszek” przy „Zapisz” to powtórzenie |
| „Kończy się” / „Już się nie kończy” `low` `.btn` / `.btn.on` (`:116`) | **C** przełącznik z `aria-pressed`, zawsze ten sam napis, w rzędzie edycji na końcu (`margin-left:auto`) | Kończy się / Running low | `card.low_on` (`card.low_off` przestaje być używany) | część (b) (c) reguła 6 |
| kilka wpisów stanu: tekst „zmień ilość osobno w każdym pudełku” | bez zmian | | `card.q.per_box` | |

##### „Przydatność” (`card.js:465-472`, `:525`)

| Dziś | Po zmianie | Napis | Klucz |
|---|---|---|---|
| ikona „?” „Oceń ponownie” / „Zleć ocenę” `rate-again` `.btn.quiet.icon.recheck` | **A** (chip „Oceń ponownie” / „Oceń przydatność”) | | `chat.job.rate_again` / `chat.job.rate` |
| bez oceny: tekst „Jeszcze bez oceny.” | tekst + link `.linkish` `data-act="assistant" data-v="{id}:rate"` | Poproś Asystenta / Ask the Assistant | `card.ask_assistant` |

##### „Sztuki” (`units.js:79-123`)

| Dziś | Stan | Po zmianie | Napis PL / EN | Klucz | Powód |
|---|---|---|---|---|---|
| „Ponumeruj wszystkie {n}” `unit-add-all` `.btn.pri` | brak sztuk, ilość 2–200 | **C** z `plus` | bez zmian | `unit.number_all` | drugi główny na karcie |
| „Dodaj sztukę” `unit-new` `.btn` / `.btn.ghost` | zawsze | **S** → jedno „Dodaj sztuki…” (**C**, `plus`) | Dodaj sztuki… / Add units… | `unit.add_units` | P3.12 |
| „Dodaj kilka” `unit-add-many` `.btn.ghost` | zawsze | **S** → to samo „Dodaj sztuki…” | | | |
| wiersz sztuki `<a class="unitrow">` | | bez zmian (wiersz listy) | | | |

Jak scalić: przycisk `data-act="unit-new"` otwiera **jedno okno** `unit-new` z polami (kolejno):
„Ile sztuk” (`count`, liczba 1–200, domyślnie 1, `unit.how_many_new`), „Skąd” (te dwa wybory co dziś:
`unit.new_arrives` — ilość rośnie o `count`; `unit.new_have` — tylko numery dla sztuk już policzonych,
wyłączony, gdy `have − numbered < count`), pole zaznaczenia `existing` (jak dziś, `units.js:279`),
„Stan” (select), „Własne numery” (`labels`, opcjonalne, `unit.own_labels`), „Uwagi” (`note`).
Zatwierdza „Dodaj” (`unit.add`). Wysyła **jedno** żądanie `POST /api/hub/parts/{id}/units` z
`{count, grow, status, note, labels?, existing?}` — serwer przyjmuje wszystkie te pola naraz
(`bom_agent/web_units.py:35-41`, `:101-109`), więc nic po stronie serwera się nie zmienia. Okno
`unit-add-many` i forma `unit-add-many` zostają w kodzie nieużywane (dopisać do spisu zgodności jako
„usunięte celowo, P3.12”), albo `unit-add-many` jako akcja otwiera to samo okno z `count=2`.

##### „Piny” (`pins.js:70-95`)

| Dziś | Po zmianie | Napis PL / EN | Klucz | Powód |
|---|---|---|---|---|
| „Sprawdzone” `pins-verify` `.btn.pri` | **C** z `check` (pierwszy w rzędzie) | Sprawdzone / Mark verified | `pins.mark_verified` | drugi główny na karcie |
| „Szukaj w KiCadzie” `pins-kicad` `.btn` | **C** z `search` | bez zmian | `pins.find_kicad` | |
| „Użyj” `pins-take` `.btn` w każdym wierszu kandydata | **C** w wierszu | bez zmian | `pins.use` | |
| „Opisz z asystentem” `pins-describe` `.btn` | **A** (chip „Opisz piny”) | | `chat.job.pins` | |
| „Opisz później…” `pins-plan` `.btn.ghost` | **M** (⋯ sekcji „Piny”) | bez zmian | `pins.describe_later` | to planowanie terminu, nie rozmowa; musi działać także bez czatu |
| „Tak samo jak inna część…” `pins-share` `.btn.quiet` | **C** | Jak w innej części… / Copy from a part… | `pins.same_as` (nowa wartość) | część (b) (c) |
| „Usuń opis” `pins-unlink` `.btn.quiet` (drugie dotknięcie) | **M** (⋯ sekcji), na dole, `danger`, `data-arm="tap"` | bez zmian | `pins.unlink` | menu zostaje otwarte po 1. dotknięciu (część (b)) |
| „Anuluj” `pins-cancel` `.btn.quiet` (drugie dotknięcie) przy zaplanowanym zleceniu | **C** w wierszu zlecenia | Odwołaj / Call off | `common.call_off` | „Anuluj” tylko w stopce formularza |
| pusty opis: tekst `pins.none` | tekst + link `.linkish` `data-act="assistant" data-v="{id}:pins"` | Poproś Asystenta | `card.ask_assistant` | |

Rząd przycisków sekcji „Piny”: [Sprawdzone] [Szukaj w KiCadzie] [Jak w innej części…] [⋯] — trzy
widoczne + menu (reguła z część (b)). „⋯ Więcej: piny”: „Opisz później…”, separator, „Usuń opis”.

##### „Datasheet i sklepy” (`card.js:452-463`, `:528`)

| Dziś | Po zmianie | Napis PL / EN | Klucz |
|---|---|---|---|
| „Otwórz datasheet” `<a class="btn">` (jeden na każdy plik) | **C** link z `file`; gdy plików > 1 — „Datasheet 1”, „Datasheet 2” | Otwórz datasheet / Open datasheet (wiele: `card.datasheet_n` „Datasheet {n}”) | `card.open_datasheet`, nowy `card.datasheet_n` |
| „Nie dotyczy” tekst | bez zmian | | |
| „Zleć asystentowi” `ast-datasheet-one` `.btn` | **A** (chip „Znajdź datasheet”) + link `.linkish` „Poproś Asystenta” w tym miejscu (`data-v="{id}:datasheet"`) | | `chat.job.datasheet` |
| „Poszukaj datasheetu” `<a class="btn ghost">` (Google) | **C** link z `search` | bez zmian | `card.search_datasheet` |
| ikona linku sklepu `olink` | **I** (bez zmian) | podpowiedź = nazwa sklepu | |

##### „Uwagi” (`review.js:92-108`)

| Dziś | Po zmianie | Napis | Klucz |
|---|---|---|---|
| nagłówek `<details><summary data-act="ai-note-fold">` | nagłówek zwijany wg A.5 (ten sam co sekcje boczne), domyślnie zwinięty jak dziś | Uwagi | `ai_note.title` |
| „Napisz notatkę i przeanalizuj ponownie” / „Nowa notatka i ponowna analiza” `review-note` `.btn` | **A** (chip „Przeanalizuj z notatką”) | | `chat.job.review` |
| „Anuluj” `review-cancel` `.btn.quiet` (drugie dotknięcie) przy zleceniu „czeka” | **C** obok statusu zlecenia | Odwołaj / Call off | `common.call_off` |
| okno `review-note` (stopka „Anuluj” + „Przeanalizuj ponownie” `.btn.pri`) | okno zostaje (używa go menu zapasowe Asystenta); stopka wg część (b) | bez zmian | `review.submit` |

##### „Parametry” i „Możliwości” (narzędzie)

| Dziś | Po zmianie |
|---|---|
| „Parametry (15)” `params-fold` `.disc` | nagłówek zwijany wg A.5 |
| „Zapisz” w formularzu możliwości `.btn.pri` (`card.js:432`) | **C** (karta ma już główny; to zapis pola tekstowego, jak „Zapisz” ilości) |

##### Nagłówki sekcji prawej kolumny (`card.js:255-267`)

| Dziś | Po zmianie |
|---|---|
| przycisk zwijania `side-fold` `.disc` z trójkątem | jeden wzór nagłówka (A.5) |
| uchwyt `dragh` (trzy kreski) przy każdej sekcji, komputer | **znika z widoku**; pojawia się tylko w trybie „Ułóż sekcje” (⋯ karty), razem ze strzałkami **I** „Wyżej” / „Niżej” |

##### Telefon: przyklejony pasek (`card.js:123-134`)

| Dziś | Po zmianie |
|---|---|
| kod pudełka, „+N”, „Wziąłem 1” `take` `.btn.pri` | bez zmian; „Wziąłem 1” to ten sam główny co w „Ilość” (dubel celowy: pasek jest skrótem nad zdjęciem; na komputerze ukryty) |

##### Podgląd karty w oknie (`part-peek`, ten sam `cardView(id, true)`)

Wszystko jak na pełnej karcie, z dwiema różnicami: (1) brak paska telefonu (jak dziś), (2) „⋯”
otwiera menu **nad** oknem (gospodarz `#menu` ma `z-index:36` > `#sheet` 30). W kluczu przerysowania
podglądu (`hub.js` `renderSheet`, `part-peek`) dopisać `arrange: state.cardArrange` i `chat:
chatReady()` — inaczej zmiana trybu układania albo dostępności czatu nie przerysuje podglądu.

#### A.2 Liczby po zmianie (karta typowa, 1440 px)

Część w pudełku, ilość dokładna, bez sztuk, z oceną, bez opisu pinów (moduł), bez datasheetu.

| | Dziś | Po |
|---|---|---|
| przyciski z napisem | 25 (wszystkie 44 px) | **10**, wszystkie 32 px: Edytuj, Asystent, Zmień miejsce…, Wziąłem 1, Odłożyłem 1, Zapisz, Kończy się, Dodaj sztuki…, Ponumeruj wszystkie N, Poszukaj datasheetu (+ Szukaj w KiCadzie i Jak w innej części…, gdy sekcja „Piny” jest) |
| z obwódką | 21 | **0** (wewnętrzna linia pojawia się tylko na włączonym przełączniku „Kończy się”) |
| główne | 1 | **1** („Wziąłem 1”) |
| ikony | 4 | 1 stała („⋯”) + 3 na zdjęciu (widoczne po najechaniu) |

#### A.3 Menu „⋯ Więcej: część” — kolejność

```
Zmierz testerem…        bolt     part-measure  data-v={id}
Etykieta…               tag      label-open    data-v={id}
Zamontuj w…             move     inside-into                 (gdy canMount && section.mode !== 'capability')
Dodaj do środka…        plus     inside-add                  (gdy brak sekcji „W środku”)
Udostępnij              next     share-part                  (gdy navigator.share)
Kopiuj link             link     copy-link
Historia zmian          clock    <a href="#/history/part/{id}">
Ułóż sekcje             sort     card-arrange                (tylko szerzej niż 1000 px — na wąskim ekranie kolumna jedna i kolejność ustala CSS)
──────────────
Scal z inną częścią…    move     merge-open                  (danger: nie — okno wyboru; ale pod kreską, bo skutek duży)
Usuń część…             trash    delete-ask    data-arm="word"  class danger
```

#### A.4 Układ docelowy

##### Komputer 1440 px

```
 ← Wróć  Szukaj › Rezystory                                                           
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│ #126  P284  ◆ Do sprawdzenia  [✓ Sprawdzone → następna]                                   │
│ Rezystor 10 kΩ 0,25 W THT                                  [✎ Edytuj] [✦ Asystent]  [⋯] │
│ KATEGORIA  [Rezystory › THT ✎]   Pokaż inne z tej kategorii                               │
├───────────────────────────────────────────────┬──────────────────────────────────────────┤
│ ┌───────────────────────────────────────────┐ │ ▾ GDZIE LEŻY                              │
│ │ 1 / 3                       (📷)(★)(🗑)   │ │   M06 / 03                 [Ma etykietę]  │
│ │                                           │ │   M06 REZYSTORY › 03                      │
│ │             duże zdjęcie                  │ │                       [Zmień miejsce… ▾]  │
│ │       (ikony widać po najechaniu)         │ │ ▾ ILOŚĆ                                   │
│ │                                           │ │   [×20]  20 szt. w 1 miejscu              │
│ └───────────────────────────────────────────┘ │   [▬ Wziąłem 1] [+ Odłożyłem 1]           │
│ [▫][▫][▫]  miniatury                          │   (Dokładna|Około|Jest) [ 20 ] [Zapisz]   │
│ Opis części…                                  │                         [△ Kończy się]    │
│ ▸ PARAMETRY (15)                              │ ▾ PRZYDATNOŚĆ                             │
│ ▸ UWAGI   · asystent analizuje 0:35           │   ◆◆◇ Przyda się czasem                   │
│                                               │ ▾ SZTUKI                                  │
│                                               │   … [+ Ponumeruj wszystkie 20] [+ Dodaj sztuki…] │
│                                               │ ▾ PINY                                    │
│                                               │ ▾ DATASHEET I SKLEPY                      │
│                                               │   Brak. Poproś Asystenta · [🔍 Poszukaj datasheetu] │
└───────────────────────────────────────────────┴──────────────────────────────────────────┘
```

Zdjęcie zostaje głównym elementem (lewa kolumna 7/12, `pcard` bez zmian), a „Gdzie leży” i „Ilość”
otwierają prawą kolumnę na wysokości zdjęcia (bez zmian względem `hub.css:1185`). Z lewej kolumny
znika dolny rząd 9 przycisków, więc pod zdjęciem są tylko treści.

##### Telefon 390 px

```
┌──────────────────────────────────────┐
│ [🔍 Szukaj…                       ]  │  pasek górny
├──────────────────────────────────────┤
│ M06 / 03  +1           [▬ Wziąłem 1] │  przyklejony pasek (bez zmian)
├──────────────────────────────────────┤
│ ← Wróć                               │
│ #126 P284 ◆ Do sprawdzenia           │
│ [✓ Sprawdzone → następna]            │
│ Rezystor 10 kΩ 0,25 W THT            │
│ [Rezystory › THT ✎]                  │
│ [✎ Edytuj] [✦ Asystent]        [⋯]   │  36 px widoczne, 44 px dotyku, 8 px odstępu
│ ┌──────────────────────────────────┐ │
│ │ 1/3                 (📷)(★)(🗑) │ │  ikony na zdjęciu zawsze widoczne
│ │          zdjęcie                 │ │
│ └──────────────────────────────────┘ │
│ ▾ GDZIE LEŻY                         │
│   M06 / 03       [Zmień miejsce… ▾]  │
│ ▾ ILOŚĆ                              │
│   [×20]                              │
│   [▬ Wziąłem 1 ]  [+ Odłożyłem 1]    │  główny 44 px
│   (Dokładna|Około|Jest)              │
│   [ 20 ] [Zapisz]   [△ Kończy się]   │
│ Opis… ▸ PARAMETRY ▸ UWAGI …          │
│ ▾ PRZYDATNOŚĆ / SZTUKI / PINY / …    │
└──────────────────────────────────────┘
```

Kolejność bloków na telefonie zostaje taka jak dziś (`hub.css:1189-1191`); pasek nagłówka
(„Edytuj”, „Asystent”, „⋯”) jest w `.phead`, więc idzie zaraz pod tytułem.

#### A.5 Struktura DOM i klasy

##### Nagłówek

```html
<div class="col phead">
  <div class="row wrap">{copyChip #id}{copyChip P…}{chip ck}{btn checked}{reviewBadge}</div>
  <div class="row pheadline">
    <h1 class="h1 grow">{name | link w podglądzie}</h1>
    <div class="row ptoolbar" role="toolbar" aria-label="{t('card.toolbar')}">   <!-- nowy klucz: „Czynności części” / “Part actions” -->
      <button type="button" class="btn" data-act="fields">{icon('edit')}<span>{t('card.edit')}</span></button>
      <button type="button" class="btn" data-act="assistant" data-v="{id}"
        aria-haspopup="{chatReady() ? 'dialog' : 'menu'}" aria-expanded="false" data-tip="{t('card.assistant_tip')}">
        {icon('spark')}<span>{t('card.assistant')}</span></button>
      <button type="button" class="btn icon more" id="mt-card-more-{id}" data-act="menu-open" data-v="card-more:{id}"
        aria-haspopup="menu" aria-expanded="false" aria-controls="menu-pop"
        aria-label="{t('menu.more_part')}" data-tip="{t('menu.more_part')}">{icon('more')}</button>
    </div>
  </div>
  {categoryRow}
</div>
```

```css
.pheadline{align-items:flex-start;gap:16px}
.ptoolbar{flex:none;gap:max(var(--ctl-space),8px);padding-top:4px}
@media (max-width:700px){.pheadline{flex-direction:column;align-items:stretch;gap:8px}.ptoolbar{padding-top:0}}
```

Uwaga do wykonawcy: na telefonie `.btn.more` ma `margin-left:auto` (część (b)), więc „⋯” stoi przy
prawej krawędzi, a „Edytuj” i „Asystent” z lewej.

##### Zdjęcie z ikonami

`.pbig` to `<button>`, a przycisku nie wolno zagnieżdżać w przycisku — dlatego ramka:

```html
<div class="col phero">
  <div class="pframe">
    <button class="pbig" data-act="part-photos" aria-label="{t('card.photo_open')}" data-tip="{t('card.photo_open')}">
      <img src="…" alt="">{licznik .pcount}</button>
    <div class="ptools" role="toolbar" aria-label="{t('card.photo_tools')}">
      <button type="button" class="btn icon onphoto" data-act="part-photo-src" aria-label="{t('card.photo_add')}" data-tip="{t('card.photo_add')}">{icon('camera')}</button>
      <!-- tylko gdy zdjęcie własne i nie główne -->
      <button type="button" class="btn icon onphoto" data-act="photo-main" data-v="{photo.id}" aria-label="{t('card.photo_main')}" data-tip="{t('card.photo_main')}">{icon('star')}</button>
      <!-- tylko gdy zdjęcie własne (nie obrazek z testera) -->
      <button type="button" class="btn icon onphoto" data-act="photo-del" data-v="{photo.id}" aria-label="{t('card.photo_remove')}" data-tip="{t('card.photo_remove')}">{icon('trash')}</button>
    </div>
  </div>
  {pstrip}
</div>
```

```css
.pframe{position:relative}
.ptools{position:absolute;top:8px;right:8px;display:flex;gap:max(var(--ctl-space),8px);flex-direction:row}
.pbig .pcount{left:10px;right:auto}
@media (hover:hover) and (pointer:fine){
  .pframe .ptools{opacity:0;transition:opacity var(--dur-fast) ease-out}
  .pframe:hover .ptools,.pframe:focus-within .ptools{opacity:1}
}
@media (prefers-reduced-motion:reduce){.pframe .ptools{transition:none}}
```

Ikony są zawsze w drzewie (nie `display:none`), więc działają z klawiatury: Tab na zdjęcie → Tab
na „Dodaj zdjęcie” (pasek pojawia się przez `:focus-within`). Na dotyku (`pointer:coarse` albo brak
`hover`) są zawsze widoczne. Margines 8 px od krawędzi = połowa nadwyżki pola dotyku, więc pole nie
wystaje poza `.pframe` (część (b), uwaga o `overflow:hidden`).

Nowe ikony do `ICONS` w `core.js:97`:

```js
star: '<path d="M12 4l2.4 5 5.4.6-4 3.7 1.1 5.3L12 16l-4.9 2.6 1.1-5.3-4-3.7 5.4-.6z"/>',
bolt: '<path d="M13 3L5 13h6l-1 8 8-10h-6z"/>',
up: '<path d="M5 15l7-7 7 7"/>',
down: '<path d="M5 9l7 7 7-7"/>',
```

Brak zdjęcia: zostaje duże przerywane pole `.pbig.none` „Dodaj zdjęcie” i **nie ma** paska ikon.

Galeria (okno `part-photos`): ten sam `.pframe` + `.ptools` wokół `.gallery .big`; z paska miniatur
znika przycisk „Dodaj zdjęcie”. Funkcja `photoTools(photo)` zwraca tylko `.ptools`, używana w obu miejscach.

##### Kontrolka miejsca (jeden wpis stanu `s`)

```html
<div class="lot">
  <div class="row lotmain">{bigCode(s, extra)}</div>          <!-- bez ikony „?” -->
  {lotmeta jak dziś}
  <div class="row lotbtns">{placeControl(s, i)}</div>
  {lotdesc}
</div>
```

`placeControl(s, i)` — trzy stany, decyzja w tej kolejności:

| Stan | Przycisk | Co robi dotknięcie |
|---|---|---|
| `s.host != null` (zamontowane) | `<button class="btn" data-act="inside-out" data-v="{s.id}">Wyjmij…</button>` | okno `inside-out` (bez zmian) |
| `s.box == null` (bez pudełka) | `<button class="btn" data-act="put-box">{icon('box')}Włóż do pudełka…</button>` | `openBoxPicker({purpose:'put'})` (bez zmian) |
| `s.box != null` | `<button class="btn" data-act="menu-open" data-v="place:{s.box}:{i}" aria-haspopup="menu" aria-expanded="false" aria-controls="menu-pop">{icon('box')}Zmień miejsce…</button>` | menu `place` |

Menu `place` (`MENUS.place = (v) => …`, `v = "{box}:{i}"`):

```
Przenieś do innego…   move   move-box   data-v={box}        → openBoxPicker({purpose:'move', from})
Wyjmij z pudełka      close  unbox      data-v={box}        → od razu, dymek „Cofnij” (card.js:809)
Dodaj drugie miejsce… plus   put-box                         → tylko gdy i === 0 (jak dziś putBtn)
```

Wszystkie trzy czynności istnieją (`card.js:789`, `:808`, `:809`); żadnego nowego okna ani adresu serwera.

Blok propozycji asystenta dla części bez pudełka (`suggestion`, `card.js:338-355`) zostaje pod
wpisami, ale: bez przycisku „Zapytaj ponownie” / „Zapytaj asystenta o pudełko” (→ chip), „Włóż do
{code}” zawsze `.btn` (cichy), „Dodaj pudełko „…”” `.btn`. Gałąź „w pudełku: jedno pytanie” (`:339-342`)
— usunąć (chip).

`hub.css:1201-1202`, `:1355-1357` (`.lotbtns`, `.where .btn{white-space:normal…}`) zostają; `.lotbtns`
dostaje `margin-left:0;justify-content:flex-end` na komputerze, żeby kontrolka stała po prawej pod kodem.

##### Blok ilości

```html
<section class="card col" data-k="qty">
  <span class="lbl">Ilość</span>                          <!-- zamieniane na nagłówek zwijany przez sideBox -->
  <div class="row wrap">{qtyChip lg}{„20 szt. w 1 miejscu”}</div>
  <div class="row wrap takes">                             <!-- główny pierwszy, z lewej -->
    <button class="btn pri" data-act="take">{icon('minus')}Wziąłem 1</button>
    <button class="btn" data-act="put-back">{icon('plus')}Odłożyłem 1</button>   <!-- .pri gdy brak „take” -->
  </div>
  <div class="row wrap qedit">                             <!-- tylko gdy jeden wpis stanu -->
    <div class="seg">…</div>
    <input class="inp num" id="qn" …>
    <button class="btn" data-act="q-save">Zapisz</button>
    <button class="btn lowtoggle" data-act="low" aria-pressed="{r.low}">{icon('alert')}Kończy się</button>
  </div>
</section>
```

```css
.takes{margin-left:0;gap:16px}           /* zastępuje hub.css:1510 (margin-left:auto) — główny z lewej */
.qedit{gap:8px}
.qedit .lowtoggle{margin-left:auto}
```

Zmiana względem dziś: „Wziąłem 1” przestaje stać przy prawej krawędzi obok chipa — dostaje własny
rząd, pierwszy z lewej. Powód: na 1440 px prawa kolumna ma ok. 480 px; chip + tekst + dwa przyciski
zawijały się nieprzewidywalnie (`card.js:109` komentarz „wrap as a pair”). Przełącznik „Kończy się”
idzie do rzędu edycji, bo dotyczy ilości, nie brania.

##### Nagłówki sekcji i jedno zwijanie (A.5 dla wszystkich sekcji)

Jeden wzór dla: sekcji prawej kolumny (`sideBox`), „Parametry” (`params-fold`), „Uwagi” (`ai-note-fold`).

```html
<div class="row sechead">
  <button type="button" class="sectog" data-act="side-fold" data-v="{key}" aria-expanded="{open}" aria-controls="sec-{key}">
    <span class="tw" aria-hidden="true">{icon('next')}</span><span class="lbl">{tytuł}</span>{opcjonalny status, np. aibusy}
  </button>
  <!-- tylko w trybie układania (state.cardArrange): -->
  <button type="button" class="btn icon" data-act="card-move-sec" data-v="{key}:up" aria-label="{t('card.arrange_up')}: {tytuł}" data-tip="{t('card.arrange_up')}">{icon('up')}</button>
  <button type="button" class="btn icon" data-act="card-move-sec" data-v="{key}:down" aria-label="{t('card.arrange_down')}: {tytuł}" data-tip="{t('card.arrange_down')}">{icon('down')}</button>
  <button class="dragh" data-drag="{key}" …>(trzy kreski)</button>
</div>
<div id="sec-{key}">…treść…</div>
```

```css
.sechead{gap:4px;min-height:var(--ctl-h)}
.sectog{flex:1 1 auto;display:flex;align-items:center;gap:8px;min-height:var(--ctl-h);padding:0;border:0;background:none;color:inherit;text-align:left;cursor:pointer}
.sectog .tw .ic{width:16px;height:16px;transition:transform var(--dur-fast) var(--ease-out)}
.sectog[aria-expanded="true"] .tw .ic{transform:rotate(90deg)}
.sectog:focus-visible{outline:2px solid var(--teal-t);outline-offset:2px;border-radius:4px}
@media (pointer:coarse){.sectog{min-height:44px}}
.dragh{display:none}
.arranging .dragh{display:flex}
.arrangebar{display:flex;align-items:center;gap:12px;padding:8px 12px;border-radius:8px;background:var(--raised)}
```

Zasady: cały nagłówek jest jednym przyciskiem zwijania (trójkąt na początku, jak dziś); **żadnych innych
przycisków w nagłówku** poza trybem układania. „Uwagi” przestaje używać `<details>` (`review.js:105`)
— dostaje ten sam `sectog` z `data-act="ai-note-fold"`, stan dalej w `unfolded` (`review.js:87`).
„Parametry” — `data-act="params-fold"`, stan dalej `state.paramsOpen`.

Tryb układania: pozycja menu „Ułóż sekcje” (`card-arrange`) ustawia `state.cardArrange = true`; nad
prawą kolumną pojawia się pasek `.arrangebar`: tekst `card.arrange_bar` + `<button class="btn" data-act="card-arrange">Zamknij</button>`
(`common.close`). `.pside` dostaje klasę `arranging`. `card-move-sec` przesuwa sekcję o jedno miejsce
i zapisuje kolejność tą samą funkcją co przeciąganie (`saveOrderFrom`, `card.js:288`). Przeciąganie
uchwytem i strzałki klawiatury na uchwycie działają jak dziś (`card.js:295-335`), tylko w tym trybie.
Zmiana trasy wyłącza tryb.

#### A.6 „Asystent” — kontrolka, chipy, menu zapasowe

##### Gdzie i jak się zachowuje

Przycisk **C** „Asystent” w pasku nagłówka karty (A.5). Jedna kontrolka zamiast sześciu wejść
(ikona „?” przy pudełku, „Zapytaj ponownie”, „Czy to nadal dobre pudełko?”, ikona „Oceń ponownie”,
„Zleć asystentowi”, „Opisz z asystentem”, „Napisz notatkę i przeanalizuj ponownie”).

Akcja `assistant` (nowa, w `card.js`), `v = "{id}"` albo `"{id}:{job}"` (link „Poproś Asystenta”
z pustego stanu sekcji podkreśla od razu dany chip):

```js
assistant: (v) => {
  const [id, job] = String(v).split(':');
  const chips = assistantJobs(state.card);          // lista niżej, tylko dostępne w tym stanie karty
  if (chatReady()) { openChat({partId: Number(id), chips, focus: job || null}); return false; }
  state.menu = {name: 'assistant', v: id, anchor: {act: 'assistant', v: String(id), i: 0}};   // menu zapasowe
},
```

`chatReady()` (nowy eksport z `chat.js`): `chat.info?.ready === true && !chat.info?.spend?.over`.
`chat.info` jest wczytywane przy starcie (`chat.js:1142`), więc wynik jest znany synchronicznie;
gdy jeszcze nie przyszło (`chat.info == null`) → `false` (menu zapasowe — stare czynności działają
zawsze). W `loadInfo()` (`chat.js:539`) dopisać `hooks.render()`, gdy zmieniło się `ready` albo `over`,
żeby `aria-haspopup` na karcie się zgadzało.

##### Zlecenia: chip → stare wywołanie → nowy rodzaj karty „Zrób / Nie”

Dostępność każdego chipu = te same warunki, przy których dziś widać stary przycisk.

| Stary przycisk (miejsce) | Kiedy dostępny | Chip PL / EN (klucz) | Notatka? | Co wywołuje dziś (plik:linia) | Nowy rodzaj karty | Tytuł i linie karty (PL; EN analogicznie przez `ctx.t`) |
|---|---|---|---|---|---|---|
| „Napisz notatkę i przeanalizuj ponownie” / „Nowa notatka…” `review-note` (`review.js:103`; okno `:111`, forma `:126`) | `review.error !== 'off'` i zlecenie nie jest „taken” | Przeanalizuj z notatką / Re-analyse with a note (`chat.job.review`) | **tak** | `POST /api/hub/parts/{id}/review` `{note}` → `bom_agent/web.py:2516-2535` (odwołuje czekające zlecenie tej części, `board.create("review", …)`, `wake("review")`) | `review_part` (`part`, `note`) | „Przeanalizować ponownie: {nazwa} (#{id})?” · „Twoja notatka: „{note}”” · „Asystent obejrzy kartę i zdjęcia od nowa i poprawi to, co się nie zgadza. Każdą zmianę cofniesz w Historii.” |
| ikona „Oceń ponownie” / „Zleć ocenę” `rate-again` (`card.js:466`, akcja `:825`) | nie narzędzie (`section.mode !== 'capability'`) | Oceń ponownie / Rate again (`chat.job.rate_again`); bez oceny: Oceń przydatność / Rate usefulness (`chat.job.rate`) | nie | `POST /api/rating/requests` `{scope:'ids', part_ids:[id], wake:true}` → `web.py:1249-1265` | `rate_part` (`part`) | „Ocenić przydatność: {nazwa} (#{id})?” · „Asystent oceni ją według profilu projektów.” · (gdy jest ocena) „Teraz: {gwiazdki}/3, {data}.” |
| „Zleć asystentowi” `ast-datasheet-one` (`card.js:456`, akcja `:740`) | `!card.datasheets?.length && card.datasheet !== 'none'` | Znajdź datasheet / Find the datasheet (`chat.job.datasheet`) | nie | `POST /api/assistant/datasheets` `{part_ids:[id]}` → `web.py:2487-2493` → `missing_datasheet_jobs` `web.py:2316-2330`, `wake("enrich")` | `find_datasheet` (`part`) | „Poszukać datasheetu: {nazwa} (#{id})?” · „Numer katalogowy: {mpn \| brak}.” · „Asystent weźmie datasheet tylko przy zgodnym numerze.” Gdy część jest już w zleceniu (`enrich_parts_in_jobs`): `check` odmawia „Asystent już szuka datasheetu tej części.” |
| „Opisz z asystentem” `pins-describe` (`pins.js:90`, akcja `:185`) | sekcja „Piny” widoczna i opis nie „verified” | Opisz piny / Describe the pins (`chat.job.pins`) | nie | `POST /api/hub/parts/{part}/module-def/describe` `{}` → `bom_agent/pins_api.py:200-223` (najpierw dokładne trafienie w KiCadzie, inaczej `job_board().create("pinout", …)` + `wake("pinout")`) | `describe_pins` (`part`) | „Opisać piny: {nazwa} (#{id})?” · „Najpierw szukam w KiCadzie; gdy nie ma, asystent odczyta piny z karty katalogowej na komputerze stanowiska.” |
| ikona „?” przy pudełku, „Zapytaj ponownie”, „Zapytaj asystenta o pudełko”, „Czy to nadal dobre pudełko?” `part-suggest` (`card.js:198`, `:342`, `:345`; akcja `:791` → `askBox` `:884` → `suggestBox` `boxes.js:587`) | część ma stan i nie wszystko jest zamontowane | Dobierz pudełko / Suggest a box (`chat.job.box`) | nie | `POST /api/hub/parts/{id}/suggest-box` → `web.py:2877-…` (jedno wywołanie API, zapis propozycji planu) | `suggest_box` (`part`) | „Zapytać asystenta o pudełko: {nazwa} (#{id})?” · „Teraz: {kody pudełek \| bez pudełka}.” · „Jedno zapytanie przez API.” |

Nie są chipami (zostają tam, gdzie są, bo nie zlecają pracy asystentowi albo muszą działać bez czatu):
„Opisz później…” (`pins-plan` — planowanie terminu, menu sekcji „Piny”), „Odwołaj” przy zleceniu
analizy i opisu pinów, „Pobierz brakujące datasheety” na liście „Bez datasheetu” w Szukaj (zlecenie
zbiorcze, nie karta).

##### Jak chipy trafiają do czatu — najmniejsze API

**Klient (`chat.js`):**

```js
/** Open the panel with this part as context and a row of one-tap jobs.
 *  chips: [{job:'review'|'rate'|'datasheet'|'pins'|'box', label, note:boolean}]; focus: job to highlight. */
export async function openChat({partId, chips = [], focus = null} = {}) {
  chat.offer = {partId, chips, focus};
  await openPanel();
  paintChips();
}
export const chatReady = () => chat.info?.ready === true && !chat.info?.spend?.over;
```

- Nowy element w `mount()` (`chat.js:985`), między `#chat-status` a `#chat-off`:
  `<div class="chat-chips" id="chat-chips" role="group" aria-label="{t('chat.job.chips')}" hidden></div>`.
- `paintChips()`: widoczny tylko gdy `chat.offer` i **kontekst ekranu nadal wskazuje tę część**
  (`context().part_id === chat.offer.partId`; sprawdzane też w `refreshChip()`, `chat.js:178` — po
  przejściu na inną stronę rząd chipów znika, `chat.offer = null`). Chip:
  `<button type="button" class="chat-jobchip" data-act="chat-job" data-v="{job}">{label}</button>`;
  chip z `focus` dostaje klasę `on` i fokus. Gdy czat jest zajęty (`chat.busy`, `chat.remoteBusy`,
  `chat.noteBusy`) chipy mają `disabled`.
- `chat-job` (nowa akcja w `chat.js` `actions`): jeśli chip ma `note: true` → tryb „notatka do
  zlecenia”: wzór istniejącego trybu „uwaga do ekranu” (`setNote`, `chat.js:909`), ale osobny stan
  `chat.jobNote = {job, partId}`: lokalny komunikat asystenta `chat.job.ask_note` (przez `notice(…,'local')`),
  placeholder `chat.job.note_ph`, znacznik nad polem jak `chat-notemark` z napisem chipu i krzyżykiem
  wyjścia; `sendFromInput()` w tym trybie woła `submitJob(job, partId, text)` zamiast `submit`.
  Jeśli `note: false` → od razu `submitJob(job, partId, '')`.
- `submitJob` = kopia `submitNote` (`chat.js:827-854`) z innym adresem: `POST /api/chat/conversations/{cid}/job`
  `{job, part_id, note, context: context()}`; odpowiedź `{messages:[user, notice]}` dopisana do
  `chat.messages`; karta „Zrób / Nie” rysuje się istniejącym `cardHtml` (`chat.js:279`).
- Po „Zrób” z wynikiem `done` (`decide`, `chat.js:888`) dopisać `hooks.chatDone?.(out.proposal)`.
  `card.js` ustawia `hooks.chatDone = (p) => {…}`: dla `rate_part`, `find_datasheet` → `watchCard(id)`
  (`card.js:51`, ta sama obserwacja co po starym przycisku); dla `review_part` → `loadReview(id)` z
  `review.js` (wyeksportować; uruchamia `watch`, znacznik „asystent analizuje”); dla `describe_pins` →
  `loadPins(id)` (wyeksportować z `pins.js`); dla `suggest_box` → `loadPlan(true)` i ten sam dymek co
  `askBox` (`card.js:888-893`), z „Przenieś”, gdy asystent wskazał inne pudełko. Dzięki temu wynik
  widoczny na karcie jest identyczny jak po starym przycisku.

```css
.chat-chips{flex:none;display:flex;flex-wrap:wrap;gap:8px;padding:8px 16px;border-top:1px solid var(--line)}
.chat-jobchip{min-height:28px;padding:3px 12px;border:1px solid var(--amber);border-radius:14px;background:transparent;color:var(--amber-t);font:500 13px/18px "Inter",system-ui,sans-serif;cursor:pointer}
.chat-jobchip.on{background:rgba(226,163,59,.14)}
.chat-jobchip:disabled{opacity:.45;cursor:default}
.chat-jobchip:focus-visible{outline:2px solid var(--teal-t);outline-offset:2px}
@media (pointer:coarse){.chat-jobchip{min-height:44px;padding:4px 14px}}
```

**Serwer: chip nie idzie przez model.** Rekomendacja: **deterministyczny adres, bez modelu**, wzorowany
na istniejącym `POST …/screen-note` (`bom_agent/web_chat.py:173-224`, który też nie woła modelu).
Powody: (1) wynik musi być identyczny ze starym przyciskiem — model mógłby źle przepisać numer części,
zgubić notatkę albo wybrać inny rodzaj; (2) zero kosztu tokenów za samo zaproponowanie; (3) karta
pojawia się od razu (dziś Haiku z odczytem magazynu to 3–6 s).

```
POST /api/chat/conversations/{cid}/job          (bom_agent/web_chat.py, nowy, tuż pod screen-note)
body: {"job": "review"|"rate"|"datasheet"|"pins"|"box", "part_id": 126, "note": "…", "context": {…}}
→ 200 {"messages": [user_message_view, notice_message_view_with_card]}
→ 400 nieznane job / brak note dla review / note > 2000 znaków
→ 409 ActionError z check() (np. „Asystent już szuka datasheetu tej części.”) — nic nie zapisane
```

Kroki: `tables()` → `conversation_or_404` → `screen_context(…)` dla etykiety kontekstu →
`chat.add_message(role="user", kind="job", text="{etykieta chipu}" + (": " + note))` →
`notice = add_message(role="assistant", kind="notice", code="job", text=ctx.t("Sprawdź kartę.", "Check the card."))`
→ `chat_actions.propose(engine.chat, ctx, cid, notice["id"], {"kind": KIND[job], "part": f"#{part_id}", "note": note?})`
→ przy wyjątku usunąć oba komunikaty (jak `web_chat.py:211-216`). `KIND = {"review": "review_part",
"rate": "rate_part", "datasheet": "find_datasheet", "pins": "describe_pins", "box": "suggest_box"}`.
Nowy `kind="job"` wiadomości użytkownika: w historii dla modelu odtwarzać jak zwykły tekst (żeby kolejne
pytanie w tej rozmowie wiedziało, co zlecono).

**Pięć nowych rodzajów w `bom_agent/chat_actions.py`** (wzór „How to add a kind”, `chat_actions.py:13-41`):

- Wspólna logika zleceń wychodzi z domknięć `web.py` do nowego modułu `bom_agent/assistant_jobs.py`
  (funkcje przyjmujące zależności jawnie): `ask_review(board, store, part_id, note)`,
  `ask_rating(queue_db, store, part_id)`, `ask_datasheet(board, hub_db, part_id)`,
  `ask_pinout(store, kicad_root, board, part_id, at=None)`, `ask_box(store, data_dir, part_id)`;
  oraz `wake(kind)` przez wywołanie zwrotne. **Stare adresy wołają te same funkcje** (`web.py:1249`,
  `:2487`, `:2516`, `:2877`, `pins_api.py:200`) — to jest gwarancja identycznego wyniku.
- `ActionContext.extra` (`chat_actions.py:113`) dostaje od `ChatEngine.action_context` (`bom_agent/chat.py:790`)
  klucze `job_board`, `wake`, `queue_db`, `data_dir`, `kicad_root` (silnik dostaje je przy tworzeniu w `web.py`).
- `execute` każdego rodzaju woła funkcję z `assistant_jobs`, potem `wake(...)`, i zwraca
  `Result(text=<zdanie o stanie asystenta jak `wakeToast`>, handle={"job": id} | {"request": id})`.
  Teksty statusu z `wake` przepisać po stronie serwera z kluczy `ast.w.*` (pl/en) — te same zdania
  co dymek po starym przycisku.
- `can_undo = True` dla `review_part`, `rate_part`, `find_datasheet`, `describe_pins`; `undo` odwołuje
  zlecenie, jeśli asystent go jeszcze nie wziął (te same funkcje co `DELETE /api/hub/review-jobs/{id}`
  `web.py:2537`, `DELETE /api/rating/requests/{id}` `web.py:1268`, `DELETE /api/hub/module-def-jobs/{id}`
  `pins_api.py:225`; dla datasheetu — `job_board().cancel(id)`); gdy już wziął → `ActionError("Asystent już
  nad tym pracuje — tego nie da się odwołać.")`. `describe_pins` zakończone trafieniem w KiCadzie (zapis
  w magazynie) cofa się zwykłą partią Historii (domyślne `undo`).
- `suggest_box`: `can_undo = False` (zapis planu nie jest w Historii, jak dziś); wynik w `Result.text`:
  „Asystent: {pudełko} — {powód}” (ten sam tekst co `card.sug_answer`).
- Wszystkie pięć widzi też model w `propose_action` (rejestr generuje schemat sam); `needs_careful = False`.

##### Menu zapasowe (czat nie może działać)

Warunek: `!chatReady()` — czat wyłączony, silnik inny niż API, brak klucza, baza nie „sqlite”,
dzienny limit przekroczony albo stan jeszcze nieznany. „Asystent” ma wtedy `aria-haspopup="menu"`
i otwiera `MENUS.assistant` przyczepione do przycisku:

```
(notka) Czat nie działa (powód) — te zlecenia idą prosto do asystenta.     menu.assistant_off; powód z chat.off.<reason> albo chat.spend_over
Przeanalizuj z notatką…   spark   review-note        → istniejące okno review-note (review.js:111)
Oceń ponownie             spark   rate-again         (napis chat.job.rate gdy bez oceny)
Znajdź datasheet          file    ast-datasheet-one
Opisz piny                chip    pins-describe
Dobierz pudełko           box     part-suggest       data-v={id}
```

Każda pozycja to **ta sama akcja co dawny przycisk** (bez zmian w kodzie akcji), pokazywana na tych
samych warunkach co chip. Pozycje bez okna wykonują od razu i pokazują ten sam dymek co dotąd
(`wakeToast`).

---

### B. Ekran Szukaj (`find.js`)

#### B.1 Każda kontrolka dziś → po zmianie

| Dziś (napis, `data-act`, klasa) | Po zmianie | Napis PL / EN | Klucz | Powód |
|---|---|---|---|---|
| dział (Części / Narzędzia / … / Wszystko) `find-sec` `.seg.secbar` (`:95`) | `.seg` (część (b)) | bez zmian | | |
| Wyniki / Kategorie / Pudełka `find-tab` `.seg.findtabs` (`:389`) | `.seg` | bez zmian | | |
| Montaż: Wszystkie / SMD / THT `mount` `.seg` (`:209`) | `.seg` | bez zmian | | |
| „Obudowa” — `<label class="btn ghost pkgsel">` z `<select>` (`:200`) | **C** (select w etykiecie cichej), `.on` → przełącznikowy wygląd gdy wybrano | bez zmian | | |
| „{obudowa} ×” `pkg-clear` `.btn.quiet` (`:211`) | chip filtra `.chip.fchip` (jak na telefonie) | bez zmian | `find.package.clear` (aria) | jeden wzór „aktywny filtr do zdjęcia” na obu szerokościach |
| „Sortuj” `<label class="btn ghost pkgsel">` (`:212`) | **C** jak obudowa | bez zmian | | |
| „Kategoria: {name} ×” `cat` `.btn.quiet` (`:216`) | chip `.fchip` | bez zmian | `find.category.clear` | jw. |
| Filtry (telefon) `find-filters` `.btn`/`.btn.on` (`:297`) | **C**, `aria-pressed` gdy filtry aktywne; napis „Filtry (n)” | bez zmian | `find.filters*` | |
| chip widoku na telefonie (`find-tab` results, pokazuje „Kategorie ×”) (`:291`) | chip `.fchip` z `aria-label` „Wróć do wyników” | widoczny napis bez zmian | nowy `find.tab_off` (aria) | dziś napis mówi co innego niż czynność (spis przycisków, uwaga 13) |
| listy robocze na telefonie `list` `.chip.wlchip` (`:325`) | bez zmian (chipy) | | | |
| listy robocze na komputerze `list` `.wl` (`:331`) | bez zmian (wiersze listy) | | | |
| „Pobierz brakujące datasheety” `ast-datasheets` `.btn` (`:419`, tylko lista „Bez datasheetu”) | **C** z `spark` | bez zmian | `ast.datasheets` | zbiorcze zlecenie listy, nie karty — nie jest chipem czatu |
| wiersz części `part-peek` `.prow`, nazwa `peek-full`, ilość `prow-q` | bez zmian | | | |
| „Pokaż jeszcze 60” `more` `.btn.ghost` (`:251`) | **C** na pełną szerokość listy | bez zmian | `find.more` | |
| wiersz kolejki `find-queued` `button.prow` | bez zmian | | | |
| pusty wynik: „Wyczyść filtry” `find-reset` `.btn` (`:262`) | **C** z `close` | bez zmian | | |
| pusty wynik: „Dodaj „{q}”” `find-add-manual` `.btn` (`:263`) | **G** (na ekranie bez wyników nie ma „Wziąłem 1”, więc to jest czynność ekranu) | bez zmian | `find.add_this` | |
| „Masz to”: nazwa `partLink` (`:464`) | link do karty z ikoną `next` za nazwą | bez zmian | | przejmuje rolę „Otwórz” |
| „Masz to”: „Wziąłem 1” `find-take` `.btn.pri` (`:469`) | **G** (jedyny główny ekranu przy wyszukiwaniu) | bez zmian | | |
| „Masz to”: „Odłożyłem 1” `find-put-back` `.btn`/`.btn.pri` (`:470`) | **C**; **G** tylko gdy brak „Wziąłem 1” (reguła zastępstwa) | bez zmian | | |
| „Masz to”: „Otwórz” `<a class="btn">` (`:471`) | **— znika**; kartę otwiera nazwa (z ikoną `next`) i dotknięcie miniatury (miniatura dostaje ten sam link) | | `find.open` przestaje być używany | P3.12: trzecie wejście do tej samej karty (nazwa, wiersz listy poniżej) |
| projekt „Otwórz projekt PR3” `<a class="card row">` (`:367`) | bez zmian (wiersz-link) | | | |
| sztuka „A5” `unitHit` (`units.js:253`) | bez zmian | | | |
| boczny panel: „Tryb sortowania” `<a class="btn">` (`:430`) | **C** link z `sort` | bez zmian | `sort.start` | |
| boczny panel: „Drzewo” `find-tab` cats `.btn.quiet` (`:432`) | **— znika**; tytuł karty „KATEGORIE” staje się przyciskiem-linkiem `.linkish` z `next` → `find-tab` cats | Kategorie › | `find.categories` | dubel zakładki „Kategorie” (spis przycisków, uwaga 6 i 12) |
| boczny panel: kategorie `cat` `.wl` | bez zmian | | | |
| drzewo: zwijanie `cat-fold` `.bt-fold`, wybór `cat-pick` `.bt-link`, „Pokaż jeszcze / mniej” `cat-all` `.btn.quiet` | bez zmian rodzaju; „Pokaż…” → **C** | | | |
| okno Filtry (telefon): stopka „Wyczyść filtry” `.btn.ghost` + „Pokaż {n} części” `.btn.pri` (`:312-313`) | stopka wg część (b): [Wyczyść filtry — `.btn.quiet`] [Pokaż {n} części — **G**] | bez zmian | | |
| pusty magazyn: „Dodaj pierwszą część” `.btn.pri`, „albo wpisz kilka części” `.btn.ghost` (`:481-482`) | **G** + **C** | „albo wpisz kilka części” → „Wpisz ręcznie” / “Type it in” | `empty.type` (nowa wartość) | część (b) (c) 1–2; ta sama nazwa co na ekranie Dodaj (spis przycisków, różne nazwy 3) |
| podgląd części (okno `part-peek`) | jak karta (A.1), wspólny kod | | | |

#### B.2 Szkic po zmianie (komputer 1440 px, z wpisanym „LM358”)

```
 (Części 1542|Narzędzia 19|Wszystko)                                         (Wyniki|Kategorie|Pudełka)
 SZUKAJ CZĘŚCI
 3 wyniki dla „LM358”
 3 części w pudełkach: 2
┌───────────────────────────────────────────────┐
│ MASZ TO                                        │
│ [▫] LM358N  ›                                  │
│     P240 #555 [~1 · kończy się]                │
│ PUDEŁKO  M06 / 07   M06 WZMACNIACZE › 07        │
│ [▬ Wziąłem 1] [+ Odłożyłem 1]                   │
└───────────────────────────────────────────────┘
 MONTAŻ (Wszystkie|SMD|THT)  [Obudowa ▾] [⇅ Sortuj ▾]  (DIP-8 ×)
 ┌─────────────────────────────────────────┐ ┌──────────────────────┐
 │ wiersz części …                         │ │ LISTY ROBOCZE        │
 │ wiersz części …                         │ │  ◆ Do sprawdzenia 294│
 │ [Pokaż jeszcze 60          ]            │ │ TRYB SORTOWANIA       │
 └─────────────────────────────────────────┘ │  [⇅ Tryb sortowania] │
                                             │ Kategorie ›           │
                                             └──────────────────────┘
```

Telefon: jak dziś (`findfold`, rząd chipów list), z cichymi „Filtry (n)” i chipami aktywnych filtrów;
„Masz to” ma główny „Wziąłem 1” 44 px i cichy „Odłożyłem 1”.

Liczby (Szukaj z frazą, 1440 px): przyciski z napisem 4 („Wziąłem 1”, „Odłożyłem 1”, „Pokaż jeszcze”,
„Tryb sortowania”) + 2 etykiety-wybory, obwódek 0 (poza ramką grup `.seg`), główny 1.

---

### C. Lista kontrolna: jak przełożyć zasady na każdy inny ekran

Dla wykonawców pozostałych ~20 ekranów i okien. Kolejność kroków ma znaczenie.

1. **Otwórz spis przycisków** danego ekranu w `docs/spis-przyciskow-hub.md` i sprawdź go z kodem
   w `pwa/hub2/` (spis opisuje stary interfejs; po etapie 3 część napisów i czynności się zmieniła).
   Zapisz każdy przycisk w tabeli „dziś → po” jak w części A.1 tego pliku. **Nic nie może zniknąć**:
   każdy wiersz kończy się rodzajem albo słowem „S” / „—” z podaniem, czym jest dalej dostępny.
2. **Wskaż jeden główny** — czynność, po którą ekran się otwiera. Po wklejeniu CSS z część (b)
   każdy zwykły `.btn` jest już cichy, więc trzeba **podnieść** do `.pri` właściwy przycisk (jeśli był
   zwykły) i **zdjąć** `.pri` z każdego drugiego. Okno z formularzem: główny = zatwierdzenie.
3. **Scal duble** (P3.12): dwa przyciski prowadzące w to samo miejsce albo robiące to samo w różnych
   stanach → jedna kontrolka zależna od stanu (wzór: kontrolka miejsca, A.5). Lista dubli: koniec
   `docs/spis-przyciskow-hub.md`.
4. **Przenieś rzadkie i niebezpieczne do „⋯”** (komponent z część (b)). Niebezpieczne na dół, pod
   separator, z zasadą usuwania z `docs/usuwanie-hub2.md`: da się cofnąć → zwykła pozycja z „Cofnij”;
   drugie dotknięcie → `data-arm="tap"` (menu zostaje otwarte); wpisanie słowa → pozycja otwiera
   istniejące okno, `data-arm="word"`.
5. **Najwyżej trzy widoczne przyciski w rzędzie**, „⋯” na końcu. W treści: główny pierwszy z lewej.
   W stopce okna: główny ostatni z prawej, „Anuluj” (`.btn.quiet`) przed nim, niebezpieczny z lewej.
6. **Postaw czynność przy rzeczy, której dotyczy** (P3.14): czynność na wierszu → w wierszu (ikona albo
   mały cichy), czynność na zdjęciu → ikona `onphoto` na zdjęciu, czynność na całym ekranie → w nagłówku.
7. **Ikona tylko z nazwą**: każdy `.btn.icon` ma `aria-label` i `data-tip` z tym samym tekstem.
   Żadnych znaków w treści napisu (⚡, ▲, ◀, ✓) — ikona z `icon()`; brakującą dopisz do `ICONS`
   w `core.js`.
8. **Napisy wg część (b) (c)**: czasownik + rzecz, 2–3 słowa, wielokropek tylko przy dalszym wyborze,
   przełącznik nie zmienia napisu. Zgodność z `docs/nazwy-hub2.md` ważniejsza niż skrót. Każdą zmianę
   starego klucza wpisz do `docs/zgodnosc-hub2-celowe.json` (propozycja `P3.15` albo `P3.12`).
9. **Usuń lokalne rozmiary**: żadnego `min-height`, `height`, `width:44px` na `.btn` w kontekście ekranu.
   Rozmiar daje tylko zestaw zmiennych z część (b). Wyjątek: `.btn.big` na ekranach modułów stołu.
10. **Pola dotyku**: w każdym rzędzie z przyciskami odstęp ≥ 8 px na palcu (`--ctl-space`); przyciski
    zmieniające stan (wziąć, usunąć, zatwierdzić) — 16 px. Sprawdź, czy rodzic nie ma `overflow:hidden`,
    który przycina pole dotyku przycisku przy krawędzi (wtedy wewnętrzny margines ≥ 4 px).
11. **Przycisk czatu na telefonie** zasłania prawy brzeg ostatniego przycisku w rzędzie przy dole ekranu
    (dziennik etapu 3, „otwarte”): rząd przy dole strony dostaje `padding-right: calc(var(--chat-fab) + 16px)`
    na `max-width:700px`, albo „⋯”/ostatni przycisk nie może stać w ostatnich 64 px szerokości nad paskiem.
12. **Moduły stołu (kamera na żywo, tester układów, tester akumulatorów, Odzysk przy kamerze) —
    czego NIE ruszać:** sterowanie używane podczas patrzenia na obraz na żywo albo trwający pomiar
    (obrót, zoom, ostrość, suwaki, strzałki ▲◀▶▼ i ⌂, „Zrób zdjęcie”, „Start/Stop/Anuluj” testu,
    przełączniki kanałów) **zostaje w tym samym miejscu i tej samej wielkości** — ręka trafia tam
    na pamięć, a przesunięcie w trakcie pomiaru to ryzyko błędu na sprzęcie. Wolno zmienić tylko:
    rodzaj (główny / cichy — bez zmiany wymiarów: te kontrolki dostają klasę `.keep` z
    `min-height:44px` na komputerze i `56px` przy stole, opisaną w ich module), napis (wg reguł c)
    i ikonę zamiast znaku w treści — **pod warunkiem, że szerokość się nie zmienia**. Czynności
    wokół (ustawienia kamery, historia pomiarów, eksport) podlegają wszystkim punktom 1–11. Tryb
    „przy stole” zostaje duży wszędzie (56 px) i niczego z tego etapu nie zmniejsza.
13. **Sprawdź przed oddaniem**: (a) test przeglądarkowy jak w część (b) (32 px na komputerze, 36/44
    na palcu, brak nakładania pól dotyku); (b) `scripts/parity_hub2.py --write-ledger` bez błędów
    (każda czynność nadal istnieje); (c) zrzut ekranu 1440 i 390 — liczba głównych = 1, obwódek na
    przyciskach = 0; (d) klawiatura: każde menu otwiera Enter, strzałki chodzą, Escape wraca na wyzwalacz;
    (e) podbić `?v=` w `pwa/hub2/index.html`.

---

## Pudełka, sortowanie, Dodaj, Odzysk

Zasady rodzajów (G główny, C cichy, I ikona, M pozycja menu, S scalone, P przeniesione, — usunięte jako dubel) i komponent menu: część (b). Wzór tabeli: część (d), „Karta części i Szukaj” A.1. Odniesienia `plik:linia` dotyczą `pwa/hub2/` (hub2 212). Dane pomiarowe: `inv/v1/inv-desktop.json`, `inv-phone.json`, `inv-phone360.json`. Stany, których pomiar nie złapał (kolejka z zamówieniem, tryb sortowania z wybranym pudełkiem, okna zagnieżdżone), opisane z kodu.

**Decyzje przekrojowe tego pliku (obowiązują w każdej tabeli niżej):**

1. **Kafelki wejścia `.way` na ekranie Dodaj to nie przyciski** (wielkie kafle wyboru sposobu). Nie dostają bursztynu, nie liczą się do „przycisków z napisem”. Zdejmujemy `.way.pri` (dziś kafel „Wpisz ręcznie” ma bursztyn).
2. **Wiersze list i karty niezależnych jednostek pracy** (karta propozycji, grupa zamówienia, karta „bieżąca sztuka” w Odzysku) mają **własny jeden główny**; sekcje nad nimi nie mają głównego. Wiersze list (kolejka zdjęć, sztuki do odłożenia, rzeczy w pudełku, wiersze trybu sortowania) mają przyciski cichy/ikonę — nie bursztyn, bo byłoby ich 200.
3. **Zaznacz wszystko / Odznacz** (dziś dwa przyciski `*-sel-all` + `*-sel-none` w 5 paskach zbiorczych) → **jedno pole zaznaczenia głównego** (`tickBox` z napisem „Zaznacz widoczne (n)” / „Zaznaczono: n”, stan częściowy), jak „zaznacz wszystko” w poczcie. Akcje `*-sel-all` / `*-sel-none` zostają w kodzie (woła je to pole). Zmniejsza każdy pasek o 1–2 przyciski.
4. **Wybory z listy zamiast przycisków w oknie wyboru pudełka**: „Na wierzch”, „Bez pudełka”, „Przegródka odzysku” stają się pierwszymi wierszami `.pick` listy (to opcje tego samego wyboru), nie osobnymi przyciskami.
5. **Okno bez formularza zamyka ×.** Dolny przycisk „Zamknij” w oknach, w których jest tylko lista wyborów / wyniki wyszukiwania (box-find, box-quick, thing „Zostaw na później”), znika jako dubel × (spis przycisków, duble #1). Przejście do innej strony w oknie = `.linkish`.
6. **Okno z formularzem**: stopka wg część (b) ([niebezpieczny] `grow` [Anuluj `.btn.quiet`] [główny]); ikona `check` przed „Zapisz/Dodaj/Zamontuj/Drukuj” znika (powtarza napis, reguła c.7). Zatwierdzenie **niebezpieczne** (odrzucenie propozycji) = `.btn.danger` cichy z koszem, bez bursztynu — okno bez głównego.
7. **Wspólne `boxField` (`boxes.js:914`)**: napisy `boxf.pick` i `boxf.change` oba „Wybierz pudełko…” (dziś „Wybierz pudełko” / „Zmień”; obecnie wybrane pudełko widać z chipa obok), ✕ = ikona `close` z napisem „Bez pudełka”. Obejmuje propozycję, rzecz w kolejce, ręczne dodawanie.
8. **Ikony:** wszystkie potrzebne są w `ICONS` (`core.js:97`) albo dodaje je karta (`bolt`, `star`, `up`, `down`): `edit`, `tag`, `move`, `sort`, `camera`, `box`, `plus`, `trash`, `check`, `close`, `undo`, `next`, `clock`, `recycle`, `image`, `spark`, `more`, `fold`, `bolt`. **Nowa ikona nie jest potrzebna.** (Zamiast znaku ⚡ w napisie — `bolt`.)

---

### 1. Pudełka — lista (`#/boxes`, `boxes.js:549` `boxesView` bez wybranego pudełka)

**1.1 Po co:** znaleźć pudełko (drzewo + kafle) albo przejść do układania rzeczy → **G = „Tryb sortowania”** (dziś też bursztyn: `boxes.js:568`). „Dodaj pudełko” cichy. Wejścia do pudełek to linki/kafle (nie przyciski).

| Dziś (napis PL, `data-act`, klasa, plik:linia) | Po zmianie | Napis PL / EN po zmianie | Powód |
|---|---|---|---|
| „Dodaj pudełko” `box-wizard` `.btn` + ikona `plus` (`:567`) | **C** | bez zmian (`boxes.new_top`) | — |
| „Tryb sortowania” `<a href="#/sort">` `.btn.pri` w `.actbar` (`:568`) | **G** (link) | bez zmian (`boxes.sort_mode`) | — |
| „Zwiń wszystko” `box-fold-all` `.btn.quiet.icon.sm-ic` (`:230`, w nagłówku drzewa) | **I** + **S** z „Zwiń wszystkie” niżej: jedna kontrolka w nagłówku drzewa, stan-zależna: gdy cokolwiek otwarte → „Zwiń wszystko” (zwija węzły drzewa **i** grupy liter), gdy wszystko zwinięte → „Rozwiń wszystko” (otwiera grupy liter) | `boxes.fold_all` bez zmian; **NEW** `boxes.unfold_all` „Rozwiń wszystko” / “Expand everything” (aria + `data-tip`) | oba przyciski zmieniają ten sam stan `shutSections` (`:188`) — duble z uwag spisu |
| „Zwiń wszystkie / Rozwiń wszystkie” `box-sections-all` `.btn.quiet.sm` (`:530`, nad kafelkami) | **— usunięty jako dubel**; dostępny przez ikonę w nagłówku drzewa (drzewo stoi obok kafli na każdym szerokim ekranie) | `boxes.sections_shut/open` przestają być używane | P3.12; akcja `box-sections-all` zostaje w kodzie, woła ją `box-fold-all` |
| nagłówek grupy liter `box-section` `.row.disc.bsec-head` (×16) (`:215`) | nagłówek zwijany wg A.5 (`.sectog`), bez zmiany akcji | bez zmian | jeden wzór |
| strzałka węzła drzewa `box-fold` `.bt-fold` 32×44 (`:173`) | bez zmian rodzaju (część drzewa); na dotyku pole 44 px | aria `boxes.fold` / `boxes.unfold` | etap 6 (drzewo) |
| węzły drzewa `a.bt-link`, kafle `a.btile`, „bez pudełka” `a.bt-loose` (→ `#/sort`) | bez zmian (linki) | | „bez pudełka” i „Tryb sortowania” prowadzą do `#/sort` — dubel zostaje świadomie: ten link jest wierszem drzewa z licznikiem, nie przyciskiem |
| pusty magazyn pudełek: „Dodaj pudełko” `box-wizard` `.btn.pri` (`:520`) | **G** (jedyna czynność ekranu) | bez zmian | — |

**1.4 Liczby 1440 px (lista):** przyciski z napisem **2** (dziś 3 + 16 nagłówków grup) · z obwódką **0** (dziś 3) · główne **1** · ikony 1 stała (zwiń/rozwiń) · w menu 0.

---

### 2. Pudełka — strona pudełka (`#/box/{id}`, `boxes.js:354` `detailPane`)

Cztery warianty. Wspólnie: nagłówek strony **na stronie pudełka** nie ma „Dodaj pudełko” ani „Tryb sortowania” (oba tylko na liście, §1) — na stronie pudełka są czynności tego pudełka; nowe pudełko najwyższego poziomu = okruszek „Pudełka” → lista. (Pytanie 1.)

**2.1 Po co:** zobaczyć, co leży w pudełku, i włożyć tu część → **G = „Włóż część…”** (`box-find-open`). Pudełko zbiorcze na torebki i pudełko z przegródkami — to samo.

#### 2.2 Tabela: każda kontrolka dziś → po zmianie

| Dziś | Wariant | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|---|
| „Zmień nazwę” `box-rename` `.btn`+`edit` (`:381`) | wszystkie | **I** `edit` obok kodu/nazwy pudełka (przy tym, co zmienia) | aria + tip `boxes.rename` „Zmień nazwę”, bez zmian | P3.14; napis w tym miejscu zbędny |
| „Etykieta” `label-open-box` `.btn`+`tag` (`:382`) | wszystkie | **M** (`MENUS['box-more']`) | `label.button` + „…” w wartości („Etykieta…” / “Label…”, jak na karcie) | rzadka |
| „Zrób zdjęcie pudełka” / „Nowe zdjęcie” `box-photo-src` `.btn`+`camera` (`:383`) | pudełko z siatką przegródek / odzysk | **M** (`box-more`) | `boxes.photo_add` / `boxes.photo_new` + „…” | zdjęcie jest ukryte za chipem; w menu |
| duże pole zdjęcia `box-photo-src` `.bphoto` (`:370`) | pudełko bez siatki | bez zmian (pole zdjęcia = przycisk dodania/zmiany; wzór `.pbig.none` z karty); **nie ma** wtedy pozycji zdjęcia w menu | podpowiedź `boxes.photo_add/new` | zdjęcie stoi na zdjęciu |
| chip „Pokaż / Ukryj zdjęcie pudełka” `box-photo-toggle` `.chip.bgrid-cap` (`:324`) | z siatką | chip-przełącznik: **stały napis** + `aria-pressed` | **NEW** `boxes.photo_toggle` „Zdjęcie pudełka” / “Box photo” (`boxes.photo_show/hide` nieużywane) | reguła c.6 |
| „Przenieś pudełko” `box-parent` `.btn`+`move` (`:384`) | nie odzysk, nie przegródka | **M** (`box-more`) | `boxf.move_box` „Przenieś pudełko…” / “Move box…” (CHANGED, dodane „…”) | otwiera wybór |
| „Oznacz jako pełne” / „Pełne — odznacz” `box-full` `.btn`/`.btn.on` + `aria-pressed` (`:385`) | j.w. | **M** (`box-more`), pozycja przełącznikowa (`role="menuitemcheckbox"`, ikona `check` gdy włączone); stan widać też w chipie „pełne” (`:377`) | **NEW** `boxes.full_toggle` „Pełne pudełko” / “Full box”; `boxes.full_on/off` nieużywane; podpowiedź = `boxes.full_hint` | przełącznik nie zmienia napisu |
| „Układ przegródek” `box-wizard` `data-v=id` `.btn`+`sort` (`:389`) | nie odzysk, nie przegródka | **M** (`box-more`) | `wiz.open` CHANGED „Zmień układ…” / “Change layout…” | rzadka |
| „Włóż część z magazynu” `box-find-open` `.btn`+`search` (`:390`) | nie odzysk | **G** | `boxes.find_btn` CHANGED „Włóż część…” / “Put a part in…” | czynność strony |
| „Włóż części z listy „Bez pudełka”” `sort-into` `.btn`+`plus` (`:391`) | nie odzysk | **C** drugi w rzędzie | `boxes.fill_from_loose` CHANGED „Włóż z „Bez pudełka”” / “Put in from “No box”” | 6 słów → 3 |
| „Dodaj kuwetę” / „Dodaj przegrodę” `box-wizard` `data-parent` / `box-new` `.btn.ghost` (`:393`) | gł. głębokość <3, bez siatki | **C** trzeci w rzędzie (dziś „Nowe pudełko” z nagłówka i to prowadziły do tego samego kreatora) | bez zmian (`boxes.add_tray/add_compartment`) | duble #7, #8 |
| wybór działu `<select data-box-section>` (`:959`) | gdy ≥2 działy | bez zmian (pole formularza) | | |
| siatka przegródek: komórka `a.bcell` (opcjonalnie `box-find-open` na pustej) (`:278`) | z siatką | bez zmian (link/kafel; pusta = otwiera okno `box-find`) | | |
| wiersz rzeczy w środku `part-peek` `.prow`/ nazwa `peek-full` / ilość `part-peek` `.prow-q` (×19..40) | wszystkie | wiersz = jedna kontrolka; **ilość nie jest osobnym przyciskiem** (`span`, wspólny `partRow` w `core.js`; ta sama zmiana dla Szukaj) | | dubel #5; to zmiana wspólna z `find.js` |
| „W środku” — wiersz oczekujący `a.prow.waiting` (`:508`) | odzysk | bez zmian (link do `#/add/item/{id}`) | | |

#### 2.3 `MENUS['box-more']` — „Więcej: pudełko”

`v` = id pudełka. Pozycje w kolejności (pozycje niedostępne w wariancie nie są rysowane):

```
Zdjęcie pudełka…      camera  box-photo-src    data-v={id}     (tylko gdy jest siatka lub odzysk; napis photo_add/photo_new)
Etykieta…             tag     label-open-box   data-v={id}
Zmień układ…          sort    box-wizard       data-v={id}     (nie odzysk, nie przegródka)
Przenieś pudełko…     move    box-parent       data-v={id}     (nie odzysk, nie przegródka)
Pełne pudełko         check   box-full         data-v={id}     (menuitemcheckbox, aria-checked={full}; nie odzysk, nie przegródka)
```

Bez grupy niebezpiecznej: pudełka nie da się dziś usunąć z tego ekranu. `menu.more_box` **NEW**: „Więcej: pudełko” / “More: box”.

#### 2.4 Warianty — co widać (1440 px)

| Wariant | Rząd czynności | Menu | Napis przyciski | Główne | Dziś (z napisem) |
|---|---|---|---|---|---|
| pudełko zwykłe/torebkowe (np. D01, `box`) | **G** „Włóż część…” · **C** „Włóż z „Bez pudełka”” · **C** „Dodaj kuwetę” · **I** `edit` przy nazwie · **I** `more` | 4 pozycje (Etykieta, Zmień układ, Przenieś, Pełne) | 3 | 1 | 9 (+2 z nagłówka) |
| z przegródkami (M01, `box-cells`) | **G** · **C** „Włóż z „Bez pudełka”” · `edit` · `more` (brak „Dodaj kuwetę”) | 5 pozycji (+Zdjęcie) | 2 | 1 | 8 (+2) |
| przegródka (komórka, depth ≥ pudełko) | **G** · **C** · `edit` · `more` | Etykieta… (+Zdjęcie) | 2 | 1 | ≈5 |
| odzysk (`box-recovery`, P1…) | `edit` · `more` — brak G, brak „Włóż…” (tam odkłada się z ekranu Odzysk) | Zdjęcie pudełka…, Etykieta… | 0 | 0 | 3 (+2) |

Liczby 1440 px: obwódek **0**; w menu 4–5; ikon stałych 2.

#### 2.5 Okna wychodzące ze strony pudełka

**`box-find` — „Włóż część z magazynu do D01” (`boxes.js:973`).** Cel: wybrać część. Nie ma G (to lista wyników, każdy wynik niezależny).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Włóż do D01” `box-put` `.btn`+`plus` w każdym wierszu wyniku (≤8) (`:427`) | **C** w wierszu, bez ikony | `boxes.find_put` bez zmian | wiersz niezależny |
| „Otwórz D01” `<a class="btn ghost">` (`:979`) | `.linkish` pod wynikami (to przejście) | `boxes.find_open` bez zmian | skoro okno otworzono z tej strony, link wraca do niej; z kafla przegródki — prowadzi do jej strony |
| „Zamknij” `sheet-close` `.btn.ghost` (`:980`) | **— usunięty jako dubel ×** | `boxes.find_close` nieużywane | spis duble #1 |

**`box-photo-src` — „Skąd zdjęcie pudełka?”** (`:1020`): trzy wiersze `.pick` (kamera stołu, aparat urządzenia, plik) — bez zmian, bez stopki (jak `part-photo-src`). Wejścia `box-photo-bench`, `box-photo-device` — bez zmian (wejście do kamery; same nakładki kamery poza zakresem).

**`box-name` — „Zmień nazwę” / „Nowe pudełko” (`:1057`).** G = zatwierdzenie.

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Anuluj” `sheet-close` `.btn.ghost` | **C** (`.btn.quiet`) przed głównym | `common.cancel` |
| „Zapisz” (zmiana nazwy) / „Dodaj pudełko” (nowe) submit `.btn.pri` | **G** | `card.save` / `boxes.new_top` |

**`box-wizard` — kreator (`boxwizard.js:136`).** 3 kroki.

| Krok | Dziś | Po zmianie | Napis |
|---|---|---|---|
| rozmiar | chipy kodów `wiz-code` `.chip-btn` (×8) | bez zmian (chipy-wartości, 28 px) | |
| rozmiar | „Anuluj” `.btn.ghost` + „Dalej” `.btn.pri` (submit) | **C** + **G** | `common.cancel`, `wiz.next` |
| siatka | `wiz-back` (strzałka) | **I** `back` (jak dziś `backBtn`) | `common.back` |
| siatka | ścianki `wiz-wall` `.wz-wall` | bez zmian (rysowanie, nie przyciski) | |
| siatka | „Wszystkie ścianki” `wiz-reset` `.btn` | **C**, po lewej, oddzielony `grow` (cofa rysunek) | `wiz.reset` CHANGED „Przywróć ścianki” / “Restore walls” |
| siatka | „Zapisz pudełko” / „Dodaj pudełko” `wiz-save` `.btn.pri`+`check` | **G**, bez ikony | `wiz.save`, `boxes.new_top` |
| wybór miejsca w nowym pudełku (odzysk) | komórki `wiz-choose` `.wz-cell.pick`; „Całe pudełko” `.btn` | komórki bez zmian; „Całe pudełko” **C** (okno wyboru, bez G) | `wiz.whole_box` |

**Okno wyboru pudełka `box-pick` (`:1027`), wspólne dla: trybu sortowania, karty, Dodaj (ręcznie, seria, propozycja, rzecz), Odzysku, przenoszenia pudełka.** Cel: wybrać pudełko; G brak (lista), poza stanem „po wyborze worka” (niżej).

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Dodaj pudełko” `pick-new-box` `.btn`+`plus` nad listą (`:1050`) | **C** (bez zmian miejsca) | `pick.new_box` |
| „Na wierzch (w żadnym pudełku)” `box-parent-top` `.btn` (tylko `boxparent`) (`:1049`) | **S** → pierwszy wiersz `.pick` listy | `boxf.top` bez zmian |
| „Bez pudełka” `thing-box-clear` `.btn` (tylko `thing`) (`:1039`) | **S** → pierwszy wiersz `.pick` | `thing.box_none` bez zmian |
| „Przegródka odzysku” `thing-slot-type` `.btn`+`recycle` (tylko `thing`) | **S** → wiersz `.pick` z ikoną | `thing.slot_typed` + „…” → „Przegródka odzysku…” |
| „Zamknij” `sheet-close` `.btn.pri`+`check` (po wyborze worka, `optional`) (`:1046`) | **G** bez ikony (jedyny przycisk w tym stanie) | `pick.bag_done` |
| wiersze `pick-box` `.pick` (×98) | bez zmian (lista wyboru) | |

**`sort-cell` / `cell-pick` — „Do której przegródki?” (`:983`, `:996`, `cellGrid` `:882`).**

| Dziś | Po zmianie | Napis |
|---|---|---|
| komórki `sort-cell` / `cell-pick` `.bcell` | bez zmian (siatka wyboru) | |
| „Układ przegródek” `cell-layout` `.btn.ghost` | **C** | `wiz.open` → „Zmień układ…” |
| „Do pudełka, bez przegródki” `sort-cell`/`cell-pick` `.btn.ghost` | **C** | `sort.cell_none` bez zmian |

**`box-quick` — szybka edycja pudełka z paska sortowania (`:1001`).** Cel: poprawić pudełko, nie wychodząc z sortowania → lista wyborów, bez G.

| Dziś | Po zmianie | Napis |
|---|---|---|
| duże zdjęcie `box-photo-src` `.bphoto` | bez zmian | |
| wiersz „Zmień nazwę” `box-rename` `.pick` | bez zmian | `boxes.rename` |
| wiersz „Układ przegródek” `box-wizard-quick` `.pick` | bez zmian | `wiz.open` → „Zmień układ…” |
| wiersz „Etykieta” `label-open-box` `.pick` | bez zmian | `label.button` |
| wiersz „Zrób zdjęcie pudełka” `box-photo-src` `.pick` | **— usunięty jako dubel** (to samo robi duże zdjęcie nad listą) | `boxes.photo_add/new` w tym oknie nieużywane |
| „Otwórz stronę pudełka” `box-quick-page` `.btn.ghost` | **P** → `.linkish` pod listą (to przejście) | `quick.open_page` |
| „Zamknij” `sheet-close` `.btn.pri` | **— usunięty jako dubel ×** | `quick.done` nieużywane |

**`bag-label-ask` — „Wydrukować etykietę worka?” (`:991`).** „Pomiń” `.btn.ghost` → **C** (`bag.ask_skip`); „Etykieta” `label-open` `.btn.pri`+`tag` → **G**, bez ikony `tag` (`label.button`).

#### 2.6 Okno etykiety `label` (`labels.js:117`) — dla pudełka i części (wspólne)

G = „Drukuj”. Poza tym tylko `label-back` (strzałka, jeśli otwarto z `box-quick`).

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Anuluj” `sheet-close` `.btn.ghost` | **C** | `common.cancel` |
| „Drukuj” submit `.btn.pri`+`check` `#label-print` | **G**, bez ikony | `label.print` |
| `label-back` `backBtn` | **I** `back` | `common.back` |

#### 2.7 Telefon (390 × 844 i 360 × 740) — strona pudełka

* Rząd `[Włóż część…] [Włóż z „Bez pudełka”] [Dodaj kuwetę] [⋯]` ma trzy napisy ≈ 330 px: **się zawija**. Układ: wiersz 1 = G „Włóż część…” na pełną szerokość minus `⋯` (G 44 px); wiersz 2 = dwa C po połowie. `⋯` stoi w wierszu 1 przy prawej krawędzi. Prawy brzeg rzędu **nie schodzi pod przycisk czatu**, bo rząd jest wysoko (nagłówek strony), nie przy dole.
* Ikona `edit` przy nazwie: pole dotyku 44 px, odstęp 8 px od kodu pudełka.
* Siatka przegródek: komórki `.bcell` 68×51 — poniżej 44 px wysokości nie schodzą (51), szerokość 68 OK. Bez zmian.
* **Wiersze „W środku”** (po przewinięciu strony na dół) wchodzą pod przycisk czatu: pole `.prow-q` (liczba sztuk) stoi tuż przy prawej krawędzi (pomiar: pod czatem na 360 px `bphoto` i wiersze). Naprawa: `@media (max-width:700px){ .hl.chat-on .prow{padding-right:calc(var(--chat-fab,52px)+12px)} }` — ilość jest już nieaktywnym `span`, więc to tylko wolne miejsce; strona dostaje `padding-bottom` ≥ pasek dolny + 52 px + 16 px.
* Okno `box-find` (arkusz od dołu): „Włóż do D01” w wierszu wyniku jest po prawej: wiersz = `partRow` + C; na 360 px C schodzi pod nazwę (zawija, pełna szerokość). Czat nie nachodzi — okno jest nad czatem (`z-index`).

#### 2.8 Sprawdzone klasy usuwania na tej stronie

Brak czynności usuwających dane. `sort-takeout` (§3) i `box-full` — (a)/stan.

---

### 3. Tryb sortowania (`#/sort`, `boxes.js:724` `sortView`)

**3.1 Po co:** wkładać części z kupki „Bez pudełka” do wybranego pudełka. **G jest stan-zależny, jeden na ekranie:** brak pudełka → „Wybierz pudełko”; pudełko wybrane i są zaznaczone części → „Włóż zaznaczone do {code}”; w pozostałych stanach brak G (wiersze mają cichy „Włóż do {code}”).

#### 3.2 Tabela (wszystkie stany)

| Dziś | Stan | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|---|
| nagłówek planu `sort-plan-fold` `.row.disc` „Plan asystenta: 43 pudełka” (`:764`) | plan jest | nagłówek zwijany wg A.5 | `sort.plan_line` | |
| przyciski planu `sort-plan-box` `.btn`/`.btn.on` `aria-pressed` + `box`, „M05 · 9” (×~60) (`:761`) | plan otwarty | **chip-przełącznik** (`.chip`/`.fchip`, 28 px) | bez zmian | to filtr/wybór pudełka, nie czynność; 60 przycisków 32 px zalewa ekran |
| „+ {nazwa} · n” `sort-new-box` `.btn`+`plus` (`:754`) | plan otwarty, są nowe pudełka „warte” | **C** w rzędzie (`chip-btn` z `plus`, bo ich bywa kilka) | bez zmian | tworzy pudełko — czynność, ale lista wartości |
| „Wybierz pudełko” `sort-pick` `.btn.pri` + `box` (`:775`) | brak pudełka | **G** | `sort.choose` | |
| chip pudełka `box-quick` `.sortbox` (kod + ścieżka + `edit`) (`:771`) | pudełko wybrane | bez zmian (przycisk-wartość: szybka edycja; wzór `.chip-btn`) | podpowiedź `quick.open_hint` | |
| „Zmień pudełko” `sort-pick` `.btn` (`:772`) | pudełko wybrane | **C** | `sort.change` | |
| „Koniec” `sort-stop` `.btn.ghost` (`:773`) | pudełko wybrane | **C** | `sort.finish` CHANGED „Zakończ” / “Finish” | czasownik (reguła 1) |
| „Zaznacz widoczne (200)” `sort-sel-all` `.btn.quiet` (`:794`) + „Odznacz” `sort-sel-none` `.btn.ghost` (`:790`) | zawsze / gdy n>0 | **S** → jedno **pole zaznaczenia głównego** z napisem: n=0 „Zaznacz widoczne ({n})”, n>0 „Zaznaczono: {n}” (stan częściowy), dotknięcie wywołuje `sort-sel-all` albo `sort-sel-none` | `sort.select_all`, `sort.selected` | decyzja 3; −2 przyciski |
| „Włóż zaznaczone do {code}” `sort-put-sel` `.btn.pri` + `move` (`:788`) | n>0 i pudełko | **G** | `sort.put_sel` | jedyny G przy zaznaczeniu (gdy pojawi się, „Wybierz pudełko” już nie istnieje — jest pudełko) |
| „Zmień plan…” `sort-replan` `.btn` (`:789`) | n>0 | **C** | `sort.replan` | |
| chip „tylko plan K03 ✕” `sort-only` `.chip.bx` (`:793`) | filtr włączony | bez zmian (chip filtra) | `sort.only_off` | |
| „Włóż wszystkie (n)” `sort-put-all` `.btn` (`:796`) | pudełko, plan >1 | **C** w nagłówku „Plan dla {code}” | `sort.put_all` | |
| nagłówek „W {code}: n” `sort-inbox` `.row.inbox-head` (`:711`) | pudełko | nagłówek zwijany (A.5) | `sort.in_box` | |
| wiersz „W pudełku” — „Inna przegródka” `sort-move` `.btn`+`move` (`:718`) | otwarte, siatka | **C** | `sort.move_cell` | rząd = max 2 przyciski |
| wiersz „W pudełku” — „Wyjmij” `sort-takeout` `.btn.ghost` (`:719`) | otwarte | **C**; klasa (a): od razu + „Cofnij” | `sort.take_out` | bez zmian zachowania |
| wiersz części — „Włóż do {code}” `sort-put` `.btn`+`move` (`:678`) | pudełko | **C** (nie G: ≤200 wierszy) | `sort.put` | decyzja 2 |
| wiersz — „Cała grupa (n)” `sort-put-group` `.btn` (`:679`) | grupa zdjęcia >1 | **C** | `sort.put_group` | |
| wiersz — „Nie tu” `sort-plan-drop` `.btn.ghost` (`:680`) | plan wskazuje to pudełko | **I** `close` z `aria-label` + `data-tip` „Nie tu”; klasa (b) **`data-arm="tap"`** (drugie dotknięcie, bez zmian zachowania) | `sort.not_here` | trzeci przycisk wiersza → ikona; 3 widoczne |
| wiersz — chip „plan: K03” `sort-only` `.chip.bx` (×193) (`:674`) | plan inny niż pudełko | bez zmian (chip filtra) | `sort.plan_for` | to filtr, nie przycisk |
| pole `sort-sel` (checkbox wiersza) 24×24 | zawsze | bez zmian (`tickBox`); na dotyku pole 44 px | | |
| wiersz `part-peek`, nazwa `peek-full`, ilość | zawsze | wiersz bez osobnego przycisku ilości (jak §2.2) | | |
| okno `box-pick` purpose `sort`/`replan`; `sort-cell` | — | jak §2.5 | | |

#### 3.3 Liczby (1440 px)

| Stan | Z napisem | Obwódki | G |
|---|---|---|---|
| brak pudełka (pomiar) | **1** + pole zaznaczenia (dziś 2 przyciski) | 0 (dziś 193 chipów z obwódką `sort-only` i 1 przycisk) | 1 |
| pudełko wybrane, n=0, 200 wierszy | 2 + 200 wierszy po 1–2 C | 0 | 0 |
| pudełko wybrane, n>0 | G + „Zmień plan…” + „Zmień pudełko” + „Zakończ” = 4 w dwóch rzędach (pasek pudełka: 2; pasek zbiorczy: 2) | 0 | 1 |

#### 3.4 Telefon — pasek czatu zasłania prawy brzeg ostatniego przycisku

W trybie sortowania na telefonie przycisk czatu (okrągły, prawy dolny róg nad paskiem zakładek, `z-index` wyżej niż treść) zasłania prawy brzeg ostatniego przycisku w rzędzie **tylko wtedy, gdy ten rząd przewinie się nisko**: pomiar (`under_fab`) pokazuje to dla `rec-ask-many` i `way pri` na 360 px. **Konkretna poprawka (jeden blok CSS, `@media (max-width:700px)`):**

1. **Pasek zbiorczy `.sortbar.bulk` i pasek pudełka `.sortbar` stają się lepkie przy górze** (`position:sticky; top:var(--topbar-h)`) — wtedy G („Włóż zaznaczone do…”) jest zawsze u góry, nigdy przy dole pod czatem, a lista 200 wierszy się przewija pod nim.
2. **Wiersz części (`.sortline`) na telefonie: część na całą szerokość, pod nią rząd przycisków wyrównany do LEWEJ** (`.sortbtns{justify-content:flex-start;padding-right:calc(var(--chat-fab,52px) + 16px)}`) — przyciski nie stoją na prawym brzegu, gdzie jest czat.
3. **Dół strony:** `#view{padding-bottom:calc(var(--tabbar-h) + var(--chat-fab,52px) + 24px + env(safe-area-inset-bottom))}`.
4. Pole zaznaczenia wiersza (`sort-sel`) stoi z lewej — nie koliduje.

Dla `360 × 740`: rząd wiersza „Włóż do M05 · Cała grupa (3) · ✕” = 3 elementy ≈ 300 px; zawija się, jeśli „Cała grupa” długie: wolno zawinąć trzeci (ikona) w nowy wiersz — nie ukrywać.

---

### 4. Ekran Dodaj — zakładka „Codzienne” (`#/add`, `add.js:646` `addView`)

**4.1 Po co:** wrzucić nową rzecz (zdjęcie, tekst, ręcznie) i zatwierdzić to, co asystent rozpoznał. **Sekcje:** (a) kafle wejścia — bez G (decyzja 1); (b) „Do zatwierdzenia” — każda karta propozycji jest niezależną jednostką pracy i ma **własny G**; nagłówek sekcji i pasek zbiorczy **bez** G; (c) „Do dokończenia” i „Rozpoznaje asystent” — wiersze, tylko cichy/ikona.

#### 4.2 Kafle wejścia (`:672-679`) i pasek stanu

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Zdjęcie z telefonu” `phone-cam` (`.way`, gdy `preciseCamera`) albo `<label.way>` + `intake-photo` | usunięty na komputerze (P8D.5); telefon: „Zrób zdjęcie” | `add.way.photo` |
| „Z galerii” `<label.way>` `intake-gallery` | bez zmian | `add.way.gallery` |
| „Kamera stołu” `vf-add` `.way` | bez zmian (wejście do kamery; sama kamera poza zakresem) | `add.way.bench` |
| „Opisz tekstem” `add-text` `.way` | bez zmian | `add.way.text` |
| „Wpisz ręcznie” `<a href="#/add/manual">` `.way.pri` | kafel **bez bursztynu** | `add.way.manual` |
| „Codzienne” / „Zamówienia · 97” `.seg` linki | `.seg` | `add.tab.*` |
| pasek stanu `.qstrip` | tekst | |

#### 4.3 Sekcja „Do zatwierdzenia · n” — nagłówek i pasek zbiorczy (`:687-700`)

| Dziś | Po zmianie | Napis PL / EN |
|---|---|---|
| „Zaproponuj miejsca jeszcze raz” `prop-places` `.btn`+`box` | **C** | `add.places.btn` CHANGED „Dobierz miejsca” / “Suggest places” (spójne z chipem „Dobierz pudełko”; „jeszcze raz” w podpowiedzi) |
| „Zatwierdź wszystkie (n)” `prop-approve-all` `.btn`+`check` (gdy n>1) | **C**, bez ikony; otwiera okno potwierdzenia (§4.9) | `add.approve_all` |
| „Zaznacz widoczne (n)” `prop-tick-all` `.btn.quiet` + „Odznacz” `prop-tick-none` `.btn.ghost` | **S** → pole zaznaczenia głównego (decyzja 3) | `sort.select_all`/`sort.selected` |
| „Zatwierdź zaznaczone (n)” `prop-approve-sel` `.btn.pri` | **C** (G należy do kart) | `add.approve_sel` |
| „Odrzuć zaznaczone (n)” `prop-reject-sel` `.btn` | **C**; otwiera okno z powodem (klasa: okno z powodem, zostaje wg `usuwanie-hub2.md`) | `add.reject_sel` CHANGED „Odrzuć zaznaczone ({n})…” |

Rząd nagłówka sekcji: [C Zatwierdź wszystkie (n)] [C Dobierz miejsca]. Pasek zbiorczy (n>0): [pole „Zaznaczono: n”] [C Zatwierdź zaznaczone] [C Odrzuć zaznaczone…].

#### 4.4 Karta propozycji `proposalCard` (`:381`) — wszystkie stany

Układ docelowy karty: zdjęcie (przycisk `prop-edit`) · treść · **rząd miejsca** (kiedy rzecz nie jest zamówieniem) · **rząd czynności**.

| Dziś | Stan | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|---|
| zdjęcie `prop-edit` `.prop-photo` / (zamówienie) `line-photo-src` | zawsze | bez zmian (zdjęcie = wejście do poprawek / dodania zdjęcia) | podpowiedź `add.open_item` / `add.line_photo` | stoi na zdjęciu |
| tytuł `prop-edit` `.plain.linkish` (`:405`) | zawsze | **— usunięty jako dubel**: tytuł to zwykły tekst; to samo okno otwiera zdjęcie i „Popraw”; `.linkish` tylko dla nawigacji | | trzecie wejście do `prop-edit`; uwaga koordynatora (2) |
| pole `prop-tick` | zawsze | bez zmian (`tickBox`) | | |
| artykuł `prop-select` (`data-act` na karcie, strzałki/Enter) | zawsze | bez zmian (nie przycisk) | | |
| „Zatwierdź, włóż i drukuj” `prop-place-approve` `.btn.pri`+`check` (`:436`) | znane miejsce (`readyPlace`) | **G**, bez ikony | `add.approve_put_print` | jeden G karty |
| „Zatwierdź” `prop-approve` `.btn.pri` (brak miejsca) / `.btn.quiet` (znane miejsce) (`:432`, `:437`) | zawsze | brak miejsca: **G**; znane miejsce: **M** (`prop-more`) | `add.approve` | wariant bez wkładania |
| „Zatwierdź i drukuj etykietę” `prop-approve-print` `.btn`+`check` / `.btn.quiet` (`:433`, `:438`; nie dla `chosen`) | zawsze | **M** (`prop-more`) | `add.approve_print` | |
| „Popraw” `prop-edit` `.btn`+`edit` (`:418`) | zawsze | **C** (po G) | `add.edit` | |
| „⚡ Zmierz testerem” / „⚡ Zmierz ponownie” `prop-measure` `.btn` (`:419`; nie dla zamówień) | rzecz, nie zamówienie | **M** (`prop-more`), ikona `bolt`, bez ⚡ w napisie | `add.measure`/`add.measured` CHANGED „Zmierz testerem…” / “Measure with tester…”, „Zmierz ponownie…” / “Measure again…” | bench; wejście zostaje, sam przebieg poza zakresem |
| „Odrzuć” `prop-reject` `.btn.quiet` (`:420`) | zawsze | **M** (`prop-more`), pod kreską, `danger`, otwiera okno z powodem (§4.9) | `add.reject` CHANGED „Odrzuć…” / “Reject…” | rzadka, niebezpieczna |
| rząd miejsca: „Włóż do D21” / „Dodaj pudełko i włóż” `prop-box` `.btn.quiet` (`:356,:367`) | propozycja miejsca | **C** (przyjęcie propozycji) | `add.box.put` / `add.box.create` | |
| „Wybierz pudełko…” `item-box-other` `.btn.quiet`+`box` (`:317`) | zawsze | **C** | `add.box.other`; dawne „Zmień” (`add.box.change`) CHANGED → „Wybierz pudełko…” / “Choose a box…” | ta sama czynność, dwa napisy |
| „Jak poprzednio: K01” `prop-prev-box` `.btn.quiet` (`:310`) | jest ostatnie pudełko | **M** (`prop-box-more`) | `add.box.same_as_prev` | |
| „Bez pudełka” `item-loose` `.btn.quiet` (`:319`) | jest wybór/propozycja | **M** (`prop-box-more`) | `add.box.loose` | |
| „Zmień” `item-loose-undo` `.btn.quiet` (`:343`) | wybrano „bez pudełka” | **C** „Cofnij” | `hist.undo` (zamiast `add.box.change`) | cofa decyzję, nie wybiera |
| zamówienie: `prop-line-box`, `prop-line-other`, `line-loose`, `line-loose-undo`, `prop-prev-box data-line` (`:474-483`) | karta zamówienia | analogicznie jak wiersze wyżej, ten sam układ `[C][C][⋯]`, `v` = `line:{id}` | jw. | |
| przełączniki chip „Do sprawdzenia”, źródło, nota | zawsze | bez zmian | | |
| `boxMini` (komórki mini-pudełka) `prop-box` `data-slot` | znane pudełko z siatką | bez zmian (komórki) | | |

**Rzędy karty (limit 3 widoczne):**

* Rząd miejsca: [C Włóż do D21] [C Wybierz pudełko…] [⋯ `prop-box-more`] — przy braku propozycji: [C Wybierz pudełko…] [⋯].
* Rząd czynności: [**G** Zatwierdź, włóż i drukuj] [C Popraw] [⋯ `prop-more`].

**4.5 `MENUS['prop-more']` — „Więcej: propozycja”** (`v` = id propozycji):

```
Zatwierdź                          check  prop-approve        (tylko gdy znane miejsce; wtedy G to „Zatwierdź, włóż i drukuj”)
Zatwierdź i drukuj etykietę        tag    prop-approve-print  (nie dla chosen)
Zmierz testerem… / Zmierz ponownie…  bolt   prop-measure       data-v={item_id}   (nie dla zamówień)
──────────────
Odrzuć…                            trash  prop-reject         class danger; otwiera okno z powodem (klasa „okno z powodem”, zostaje)
```

Zamówienie (zablokowane `disabled`, gdy paczka niedotarła): pozycje zatwierdzenia mają `aria-disabled="true"` (nie ukrywać; powód w podpowiedzi `add.order.wait_arrival`).

**`MENUS['prop-box-more']` — „Więcej: miejsce”** (`v` = `item:{iid}` lub `line:{pid}`):

```
Jak poprzednio: {code}   box   prop-prev-box   (gdy jest add.lastBox różne od bieżącego)
Bez pudełka              box   item-loose / line-loose   (gdy nie jest już wybrane)
```

Gdy po usunięciu pozycji nie zostają dwie — pozycje, które zostają, wracają do rzędu jako C (nie menu z jedną pozycją; reguła część (b)).

#### 4.6 „Do dokończenia · n” — kolejka zdjęć (`queueRow`, `outboxRow`, `:495-523`, `:702-708`)

| Dziś | Po zmianie | Napis |
|---|---|---|
| miniatura `thing-open` `.qopen` + treść `thing-open` `.qopen.col.grow` (dwa przyciski, ten sam cel) | **S** → jeden przycisk wiersza (miniatura wewnątrz) | `add.queue.open` (aria) |
| „Rozpoznaj” / „Zlecone” `item-recognize` `.btn`/`.btn.on` `aria-pressed` + `spark` | **C** z **stałym napisem „Rozpoznaj”** + `aria-pressed`; zlecone = stan (+ chip „zlecone”) | `add.queue.ask` stały; `add.queue.asked_btn` nieużywane (reguła c.6) |
| kosz `item-delete` `.btn.quiet.icon` | **I** `trash`; klasa (b) **`data-arm="tap"`** (bez zmian) | `add.queue.remove` |
| outbox „Ponów” `outbox-retry` `.btn` | **C** | `out.retry` |
| outbox „Usuń” `outbox-drop` `.btn`+`trash` | **C** `.danger` cichy z koszem; klasa (b) `data-arm="tap"` | `out.drop` |
| pole `q-tick` | bez zmian | |
| pasek zbiorczy: „Zaznacz widoczne” `q-tick-all` + „Odznacz” `q-tick-none` | **S** pole zaznaczenia głównego | decyzja 3 |
| „Rozpoznaj zaznaczone (n)” `q-recognize-sel` `.btn`+`spark` | **C** | `add.recognize_sel` |
| „Usuń zaznaczone (n)” `q-delete-sel` `.btn.quiet`+`trash` | **C** `.danger`; klasa (b) `data-arm="tap"` | `add.delete_sel` |

#### 4.7 „Rozpoznaje asystent · n” i „Gotowe dziś” (`:709-722`)

| Dziś | Po zmianie | Napis |
|---|---|---|
| cała karta `queued-toggle` `.card.row.toggle` + wewnętrzny `<span class="btn quiet">Pokaż/Zwiń` | nagłówek zwijany (A.5); wewnętrzny napis znika (strzałka mówi stan) | `add.show/add.hide` nieużywane tu (reguła c.6) |
| `done-toggle` jw. | jw. | |
| „Historia ›” `add-history` `.btn.quiet` | **C** (rozwija starsze: to nie przejście) | `add.history` CHANGED „Pokaż historię” / “Show history” |
| wiersz gotowej części `part-peek` + `peekBtn` | bez zmian | |

#### 4.8 Okno rzeczy z kolejki `thing` (`#/add/item/{id}`, `thing.js:241`)

**Po co:** uzupełnić rzecz i zlecić rozpoznanie → **G = „Rozpoznaj”** (rzecz jeszcze niezlecona) albo **„Zamknij”** (już zlecona, jak dziś `.btn.pri.big`). Stopka: [Usuń rzecz — danger] `grow` [Wstrzymaj] [G].

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| miniatury `thing-shot-view` `.tshot-img` | bez zmian (miniatury) | | |
| ★ `thing-shot-main` `.tbadge` (znak ★ w treści) | **I** `onphoto` `star` | podpowiedź `thing.shot_main` | ikona z zestawu; P3.14 |
| × `thing-shot-del` `.tdel` (znak ×) | **I** `onphoto` `trash`; klasa (b) **`data-arm="tap"`** (plik z dysku) | `thing.shot_del` | |
| „Dodaj ujęcie” (`thing-shot-pcam` lub `<label>`+`thing-shot` ) + „Z pliku” (`<label>`) + „Kamera stołu” `thing-shot-bench` (3 przyciski `:99-103`) | **S** → jeden **C** „Dodaj ujęcie…” `thing-shot-add` (NEW) otwierający okno wyboru źródła `thing-shot-src` (NEW; trzy wiersze `.pick` jak `box-photo-src`: aparat urządzenia / z pliku / kamera stołu; wiersz „kamera stołu” tylko przy module kamery) | **NEW** `thing.shot_add` CHANGED „Dodaj ujęcie…” / “Add shot…”; **NEW** `thing.shot_src` „Skąd ujęcie?” / “Where is the shot from?”; w oknie `boxes.photo_bench/device/file` (istnieją) | spis duble: ta sama czynność dostępna trzema wejściami; wzór okien zdjęć na karcie, pudełku, linii zamówienia |
| „Dopisz notatkę” `thing-note` `.btn`+`edit` / „Zmień” `.btn.quiet` | **C** „Dopisz notatkę” / (jest notatka) **C** „Zmień notatkę” | `thing.note_add`; **NEW**-nie: użyć `thing.change` + `thing.note` → „Zmień notatkę” jako aria; napis `thing.change` „Zmień” | |
| formularz notatki: „Anuluj” `.btn.ghost` + „Zapisz notatkę” `.btn.pri` | **I** `close` (aria „Anuluj”) + **C** „Zapisz notatkę” (okno ma już G) | `common.cancel` (aria), `thing.note_save` | decyzja: formularz w treści ≠ stopka |
| ilość: `thing-qty` −/+ `.btn.icon`, zapis ✓ `.btn.quiet.icon` | bez zmian (ikony z `aria-label`+`data-tip`) | `thing.less/more/qty_save` | już ikony |
| „⚡ Zmierz testerem” `thing-measure` `.btn` / „Zmień” `.btn.quiet` | **C** „Zmierz testerem…” / (jest pomiar) **C** „Zmierz ponownie…”, ikona `bolt` | `thing.meas_btn` CHANGED „Zmierz testerem…”; wariant przez `add.measured` | jedna kontrolka, jeden napis |
| okno pomiaru `thing-measure` (stopień pomiaru, uruchom/ponów/dołącz) | **poza zakresem** (sterowanie przyrządem) | | |
| „Odepnij pomiar” `meas-detach` `.btn.quiet` | w oknie pomiaru (poza zakresem); klasa (b) `data-arm="tap"` zostaje | `meas.detach` | |
| pole pudełka `boxField`: „Wybierz pudełko”/„Zmień” + ✕ `thing-box-clear` | **C** „Wybierz pudełko…” + **I** `close` „Bez pudełka” | `boxf.pick/boxf.change/boxf.clear` | decyzja 7 |
| „Do pudełka odzysku · pierwsza wolna P1-01” `thing-slot` `.btn`+`recycle` | **C** | `thing.slot` CHANGED „Włóż do {slot}” / “Put in {slot}” | nazwy-hub2 reguła 7; 8 słów → 3 |
| „Rozpoznaj” `thing-recognize 1` `.btn.pri.big`+`spark` | **G** (stopka, prawa), bez ikony | `thing.recognize` | |
| „Zamknij” `sheet-close` `.btn.pri.big`+`check` (zlecone) | **G** (stopka, prawa), bez ikony | `thing.done` | |
| „Wstrzymaj — wróci do kolejki” `thing-recognize 0` `.btn.quiet` | **C** (stopka, przed G) | `thing.hold` CHANGED „Wstrzymaj” / “Hold”; stary tekst → **NEW** `thing.hold_tip` | 5 słów → 1; reszta w podpowiedzi |
| „Zostaw na później” `sheet-close` `.btn.quiet` | **— usunięty jako dubel ×** | `thing.later` nieużywane | decyzja 5 |
| „Usuń tę rzecz” / „Usuń — uszkodzone albo niewarte (zwolni P1-07)” `thing-discard` `.btn.quiet.danger` | **C** `.danger` z koszem, w stopce po lewej; klasa (b) **`data-arm="tap"`** (bez zmian) | `thing.discard` CHANGED „Usuń rzecz”; wariant odzysku: ten sam napis, dawny tekst → **NEW** `thing.discard_slot_tip` | 8 słów → 2 |
| okno `thing-slot-typed` (`thing.js:236`): `thing-back`; „Zapisz” `.btn.pri` | `I back`; **G** | `card.save` | |

Liczby okna (rzecz zlecona, pomiar zapisany, 1440): z napisem **8** (Dodaj ujęcie…, Dopisz notatkę, Zmierz ponownie…, Wybierz pudełko…, Włóż do P1-01, Usuń rzecz, Wstrzymaj, Zamknij); dziś 10 + 3 ikony. G **1**, obwódek **0** (dziś 10).

#### 4.9 Okna dla propozycji

| Okno | Dziś | Po zmianie | Napis |
|---|---|---|---|
| `prop-edit` „Popraw propozycję” (`:1665`; wspólne z kolejką) — zdjęcia | te same trzy przyciski co w §4.8 | **S** → „Dodaj ujęcie…” | j.w. |
| — pole miejsca `boxField` | | decyzja 7 | |
| — stopka formularza: „Anuluj” `.btn.ghost` · „Zapisz” `.btn` · „Zapisz i zatwierdź” `.btn.pri`+`check` | | **C** · **C** · **G** (bez ikony) | `common.cancel`, `card.save`, `add.save_approve` |
| — „⚡ Zmierz testerem” `prop-measure` `.btn.quiet` w wierszu „Pomiar” | | **C** `bolt` „Zmierz testerem…”/„Zmierz ponownie…” | j.w. |
| — „Analizuj ponownie” `prop-reanalyse` submit `.btn`+`spark` | formularz „Notatka dla asystenta” | **C** (bez ikony — to zlecenie dla asystenta, nie karta w czacie; zostaje; pytanie 5) | `add.again` |
| — „Odrzuć” `prop-reject` `.btn.quiet.danger` + kosz, osobny rząd pod formularzami | | bez zmian rodzaju, napis z „…”; stoi **poza stopką** (stopka ma 3 przyciski) | `add.reject` „Odrzuć…” |
| `prop-reject` „Odrzucić tę propozycję?” | „Anuluj” `.btn.ghost` · „Odrzuć” `.btn.danger` (submit) | **C** · **`.btn.danger` cichy z koszem**, bez bursztynu (decyzja 6). Klasa: okno z powodem (zostaje, rozstrzygnięcie koordynatora) | `common.cancel`; **NEW** `add.reject_go` „Odrzuć” / “Reject” (dziś submit używa `add.reject`) |
| `prop-reject-many` „Odrzuć zaznaczone (n)” | analogicznie | analogicznie | **NEW** `add.reject_sel_go` „Odrzuć zaznaczone ({n})” (dziś `add.reject_sel`) |
| `approve-all` „Zatwierdzić n propozycji?” | „Anuluj” `.btn.ghost` · „Zatwierdź wszystkie (n)” `.btn.pri`+`check` | **C** · **G** (bez ikony) | `add.approve_all` |
| `prop-similar` „Podobne części” | „To ta sama część: #12 …” `prop-same` `.btn.grow`+`check` (×k) · „To nowa część” `prop-new` `.btn.pri`+`plus` · „Anuluj” | wiersze **C** (alternatywy) · **G** · **C** | `add.similar.same`, `add.similar.new` |
| `add-text` „Opisz tekstem” | „Anuluj” `.btn.ghost` · „Rozpoznaj” `.btn.pri`+`spark` | **C** · **G** (bez ikony) | `thing.recognize` |
| `add-place` „Gdzie włożyć…” (`:1728`; akcja `place-open` nie ma dziś wywołania z widoku — martwa ścieżka) | opcje `place-to` `.pick`; „Wybierz pudełko…” `place-other` `.btn`; link do karty `a.btn.ghost` | wiersze bez zmian; **C**; link → `.linkish` | `rec.other_box`; `add.place.card` |
| `order-name` „Nazwa zamówienia” | „Anuluj” `.btn.ghost` · „Zapisz” `.btn.pri`+`check` | **C** · **G** (bez ikony) | `add.order.name_save` |
| `line-photo-src` | trzy `.pick` | bez zmian | |

#### 4.10 Zakładka „Zamówienia” (`#/add/orders`, `orderGroup` `:560`)

Każda grupa zamówienia = niezależna jednostka: jeden G.

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Paczka przyszła” `order-delivery` `.btn.pri` (gdy w drodze) / „Jednak w drodze” `.btn` (gdy dotarła) | **G** tylko „Paczka przyszła”; „Jednak w drodze” → **M** (`order-more`) | `add.order.mark_arrived`, `add.order.mark_transit` |
| „Zatwierdź wszystkie (n)” `order-approve-all` `.btn`+`check` (dotarła, >1 pozycja) | **G**, gdy paczka dotarła (wtedy „Paczka przyszła” nie istnieje) | `add.approve_all` |
| „Pokaż n pozycji / Zwiń” `order-toggle` `.btn` | **C** — nagłówek zwijany dla listy pozycji; napis zawsze „Pozycje: n” z strzałką | `add.order.show_lines` bez zmian; `add.hide` nieużywane |
| „Zmień nazwę” / „Nazwij” `order-name` `.btn.quiet`+`edit` | **I** `edit` obok nazwy | aria `add.order.rename`/`name_btn` |
| „dokument” `<a class="btn quiet">` | **M** (`order-more`) jako link | `add.order.document` |
| „Rozpoznaj” `item-recognize` `.btn` (brak pozycji, nie zlecone) | **C** (wtedy G? — brak G: zamówienie bez pozycji nie ma jeszcze zatwierdzania) | `add.queue.ask` |
| kosz `item-delete` `.btn.quiet.icon` | **M** `order-more`, na dole, `danger`, klasa (b) `data-arm="tap"` (zachowanie bez zmian: drugie dotknięcie) | `add.queue.remove` |
| wiersze pozycji = karty propozycji | jak §4.4 (G każdej karty **ukryty**, dopóki grupa ma własny G? — **nie**: karta pozycji zachowuje G tylko gdy grupa nie ma „Zatwierdź wszystkie”; w grupie z ≥2 pozycjami karty mają C „Zatwierdź”) | pytanie 4 |

`MENUS['order-more']` — „Więcej: zamówienie” (`v` = id): „Dokument” (link, `file`), „Jednak w drodze” (`order-delivery`, gdy dotarła), kreska, „Usuń zamówienie” (`trash`, `item-delete`, `danger`, `data-arm="tap"`).

#### 4.11 Liczby ekranu Dodaj (1440 px, stan pomiaru: 2 karty)

| | Dziś | Po |
|---|---|---|
| z napisem (poza kaflami) | 22 | **10** (2 w nagłówku sekcji, po 4 na kartę: G, Popraw, Włóż do…, Wybierz pudełko…) |
| z obwódką | 14 | **0** |
| główne | 3 (2 karty + `.way.pri`) | **2** (po jednym na kartę — niezależne jednostki; poza kartami 0) |
| w menu | 0 | 4–5 na kartę (`prop-more` 3–4, `prop-box-more` 1–2) |

#### 4.12 Telefon (390, 360) — Dodaj

* Karta propozycji: rząd czynności `[Zatwierdź, włóż i drukuj] [Popraw] [⋯]` = 3 elementy; G ma długi napis (≈ 200 px) → **G na całą szerokość w pierwszym wierszu (44 px), pod nim [Popraw] ... [⋯] po prawej**. Przycisk czatu zasłania dolny prawy róg właśnie dla **ostatniej karty na stronie** (pomiar 360 px: `way pri` i dolne wiersze w strefie czatu). Poprawka: `.prop:last-child{margin-bottom:calc(var(--chat-fab,52px)+24px)}` i na wąskich ekranach `⋯` NIE przy prawej krawędzi, tylko zaraz za „Popraw” (`.prop .btn.more{margin-left:0}`); `#view` dolny `padding` jak w §3.4.
* Rząd miejsca: [Włóż do D21] [Wybierz pudełko…] [⋯] — dwa napisy po 150 px zawijają się; kolejność zawijania: C pod C, `⋯` zostaje w drugim wierszu po lewej.
* Pole zaznaczenia głównego, nie dwa przyciski: pasek zbiorczy ma 2 C + pole — mieści się w 2 wierszach.
* Kafle `.way`: 2 kolumny × 3; ostatni kafel (`Wpisz ręcznie`) na 360 px jest pod czatem (pomiar `way pri` `under_fab`) → `.ways{padding-bottom:calc(var(--chat-fab,52px)+16px)}` tylko gdy kafel ostatni; po zdjęciu `.pri` to kosmetyka.
* Pasek zakładek dolnych + przycisk czatu: żaden przycisk G karty nie może stać w ostatnich 64 px szerokości nad paskiem zakładek — G jest z lewej.

---

### 5. Ręczne dodawanie (`#/add/manual`, `manualView` `:901`)

**5.1 Po co:** wpisać jedną część → **G = „Wyślij do weryfikacji”** (stopka formularza, prawa). Na telefonie kroki 1–5; G kroku = „Dalej”, a na ostatnim „Wyślij do weryfikacji”.

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| strzałka `back` + okruszek | bez zmian | `common.back` | |
| „Jedna część / Seria” linki `.seg` (`modeSwitch`) | `.seg` | `series.one/series.mode` | |
| szukane: wiersze `manual-supplier` `.hit` | bez zmian (lista wyboru) | | |
| „Dołóż do tej” `manual-existing` `.btn`+`plus` (≤5, w wierszu) | **C** w wierszu, bez ikony | `manual.add_to_this` | |
| „Szukaj u dostawców” `manual-search` `.btn.ghost`+`search` | **C** | `manual.search_suppliers` | |
| „To inna część” / „Inny wynik” `manual-unchoose` `.btn.quiet` (×2 miejsca) | **C** | `manual.other_part`/`manual.other_result` | |
| „Zrób zdjęcie” `<label.btn>` `manual-photo` (capture) + „Z plików” `<label.btn.ghost>` | **C** + **C** (dwie różne drogi na telefonie; drugi bez ikony `file`) | `manual.photo_camera`, `manual.photo_files` | |
| × przy ujęciu `manual-photo-del` `.btn.quiet.icon` | **I** `close` (aria `card.photo_remove`) | | zdjęcie jeszcze niewysłane — bez potwierdzenia (spis usuwania) |
| „Dokładna / Około / Jest” `manual-qkind` `.seg` | `.seg` | `card.q.*` | |
| −/+ `manual-step` `.btn.icon` | **I** (z `aria-label` „−1”/„+1” → `thing.less`/`thing.more`) | | |
| „+1 +5 +10 +50” `manual-step` / „~10 ~50 ~100 ~200” `manual-set` `.btn.quiet` (×4) | **chipy-skróty** (`.chip-btn`); **„+1” znika** (dubel ikony +) | | duble z uwag: dwa sposoby dodania 1 |
| „Wybierz pudełko” `manual-pick` `.btn`+`box` + ✕ `manual-box` (`boxField`) | **C** „Wybierz pudełko…” + **I** | decyzja 7 | |
| „Proponowane: M05” `manual-box` `.btn.quiet` | chip-skrót (`.chip-btn`) | `boxf.suggested` | |
| „Wyślij i wpisz następną” `go=next` `.btn` | **C** (stopka, przed G) | `manual.save_next` (zostaje, 4 słowa: dwa czasowniki) | |
| „Wyślij do weryfikacji” `go=done` `.btn.pri`+`check` | **G**, bez ikony | `manual.save` | |
| telefon: „Dalej” `manual-go` `.btn.pri`+`next` / `backBtn` | **G** / **I** | `manual.next` / `common.back` | |
| telefon, krok „Sprawdź”: „Zmień” `manual-go` `.btn.quiet` ×4 | **C** w wierszu podsumowania | `manual.change` | niezależne wiersze |
| ekran „gotowe”: „Przejdź do propozycji” / „Otwórz kartę” `<a class="btn">` | **C** (link) | `manual.go_review`, `manual.open_card` | |
| ekran „gotowe”: „Wpisz następną (to samo pudełko)” `manual-next` `.btn.pri`+`plus` | **G** | `manual.add_next` CHANGED „Wpisz następną” / “Type the next”; **NEW** `manual.add_next_tip` „To samo pudełko” / “Same box” | zdanie w nawiasie → podpowiedź |

Liczby 1440: z napisem 5 (Zrób zdjęcie, Z plików, Wybierz pudełko…, Wyślij i wpisz następną, Wyślij do weryfikacji) + 3 chipy-skróty; dziś 5 + 4 „+N” (`quiet`) + 2 ikony; obwódek **0** (dziś 5 z `B`); G **1** (dziś 1).

### 6. Seria (`#/add/series`, `series.js:89`)

**6.1 Po co:** wpisywać kilka części po kolei do jednego pudełka → **G stan-zależny:** brak pudełka → „Wybierz pudełko”; pudełko wybrane → „Dodaj”.

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Wybierz pudełko” `series-pick` `.btn.pri`+`box` (brak pudełka) | **G** (tylko gdy brak pudełka) | `series.pick_box` |
| „Zmień pudełko” `series-pick` `.btn` (jest pudełko) | **C** | `series.change_box` |
| pole `series-perslot` (checkbox) | bez zmian (pole) | `series.per_slot` |
| „Dodaj” `submit` `.btn.pri`+`plus` (64 px) | **G** gdy jest pudełko; gdy brak — **C `disabled`** (nie drugi bursztyn); rozmiar 32/44 z zestawu | `series.add` |
| „Cofnij” `series-undo` `.btn.quiet.icon`+`undo` (×n wierszy) | **I** | `hist.undo` |
| „Zakończ serię” `series-finish` `.btn` | **C** | `series.finish` |
| okno wyboru pudełka | jak §2.5 | |

Liczby: z napisem 3 (Wybierz/Zmień pudełko, Dodaj, Zakończ), obwódek **0** (dziś 3), główne **1** (dziś 2).

---

### 7. Odzysk (`#/recovery`, `recovery.js:356` `recoveryView`)

**7.1 Po co:** odłożyć wylutowane sztuki do właściwych pudełek → **G = „Włóż do {code}”** na karcie bieżącej sztuki (`rec-place`). Karta bieżącej sztuki to jedyna jednostka z G; reszta sztuk to **wiersze** (cichy/ikona), nie karty z własnym G.

#### 7.2 Tabela

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| nagłówek: „Następna” `rec-skip` `.btn.nophone` (`:365`) | **S** z „Pomiń” na karcie → jedno „Następna” **na karcie** (C); nagłówek bez niego | `rec.next_one` „Następna” (`rec.skip` nieużywane) | ta sama akcja w dwóch miejscach z dwoma napisami |
| nagłówek: „Dodaj płytkę z kamery” `<a class="btn" href="#/module/camera/recovery">` | **C** (link) | `rec.new_board` CHANGED „Dodaj płytkę” / “Add a board” | 4 słowa → 2 |
| kafle etapów `a.tile` (Na płytce → kamera, Do sprawdzenia → `#/add`) | **S**: kafle stają się **tekstem** (`div`), bez linku — nawigacja idzie przez „Dodaj płytkę” (kamera) i link „Przejdź do propozycji” (Dodaj) | | duble #9: dwa przyciski prowadziły do tego samego miejsca |
| pasek zbiorczy `placeBulk`: „Zaznacz widoczne (44)” `rec-sel-all` `.btn.quiet` + „Odznacz” `rec-sel-none` | **S** pole zaznaczenia głównego | `sort.select_all`/`sort.selected` | decyzja 3 |
| „Zapytaj asystenta o pudełka dla wszystkich (40)” `rec-ask-many` `.btn.multiline`+`spark` / dla zaznaczonych | **C**, jeden napis dla obu stanów (n z paska) | `rec.ask_all`, `rec.ask_sel` CHANGED „Dobierz pudełka ({n})” / “Suggest boxes ({n})” | 8 słów → 2; spójne z chipem „Dobierz pudełko” (P3.13) |
| w trakcie: „Asystent ocenia: 3 z 40 — przerwij” `rec-ask-stop` `.btn.on`+`close` | **C** z `close` | `rec.ask_running` CHANGED „Przerwij ({done} z {total})” / “Stop ({done} of {total})” | |
| „Włóż wg planu asystenta (k)” `rec-many-plan` `.btn.pri`+`spark` (n>0) | **C** | `rec.many_plan` | G należy do karty bieżącej |
| „Do jednego pudełka…” `rec-many-box` `.btn`+`box` | **C** | `rec.many_box` | |
| karta bieżącej: „Włóż do M18/01” / „Wybierz pudełko” `rec-place` `.btn.pri`+`check` | **G**, bez ikony | `rec.place_to` / `rec.choose` | |
| karta: „Zapytaj ponownie” `rec-ask-one` `.btn`+`spark` | **C** | **chip czatu `chat.job.box` „Dobierz pudełko”** jako napis przycisku (ten sam napis co na karcie części); `card.sug_again` nieużywane tu | P3.13/P3.15 |
| karta: „Pomiń” `rec-skip` `.btn.quiet` | **C** „Następna” (patrz wyżej) | `rec.next_one` | |
| karta: alternatywy `rec-choice` `.btn.quiet`+`box/spark/plus` (×4) | **chipy-wybory** (`.chip-btn`, jeden zaznaczony) | bez zmian | to wybór wartości docelowej |
| karta: „Wybierz pudełko…” `rec-other` `.btn.quiet`+`box` | **C** | `add.box.other` | |
| karta: komórki `rec-cell` `.bmini`, zdjęcie `part-peek` `.prop-photo` | bez zmian | | |
| wiersze pozostałych sztuk (×43): `part-peek` `.qopen` (cały wiersz) + „Włóż do pudełka” `rec-pick` `.btn` | **S** → **cały wiersz = `rec-pick`** (wybiera sztukę jako bieżącą i przewija na górę), ikona `next` na końcu wiersza; podgląd części przez chip `#id` (`peekBtn`) i nazwę `peek-full`; osobnego przycisku wiersza **nie ma** | aria wiersza `rec.place` „Włóż do pudełka” | 43 przyciski mniej; „rows of repeated buttons” |
| wiersze „Do sprawdzenia” `a.qopen` + pole `rec-check-sel` | bez zmian (link wiersza, pole) | | |
| pasek `checkBulk`: „Rozpoznaj zaznaczone (n)” `rec-check-recognize` `.btn`+`spark`; „Odznacz”, „Zaznacz widoczne” | **C**; zaznaczanie jak decyzja 3 | `rec.check_recognize` | |
| „Pokaż jeszcze n” `rec-all-check` `.btn.quiet` | **C** | `find.more` | |
| „Przejdź do propozycji” `<a class="btn" href="#/add">` | `.linkish` (przejście) | `rec.go_add` | |
| prawa kolumna: komórki `.slot` — zajęte do odłożenia `rec-pick` (przycisk), wolne `<button class="slot free">` **bez czynności** (spis, uwaga) | zajęte: bez zmian; **wolne i „następna wolna” → `<span>`** (nie przyciski) | | martwe przyciski |
| „Zapisz” `.btn` (form `rec-box-slots`, ×4) | **C**, obok pola „Przegródek” | `card.save` | |
| „Usuń to pudełko” `rec-remove-box` `.btn.quiet`+`trash` (ostatnie, puste) | **I** `trash` w nagłówku karty pudełka; aria+tip `rec.remove_box`; nie usuwa danych (puste, można dodać z powrotem) → bez potwierdzenia, jak dziś | `rec.remove_box` | stoi przy pudełku, którego dotyczy |
| „Dodaj pudełko odzysku” `rec-add-box` `.btn.ghost`+`plus` | **C**; okno `rec-add-box`: **C** „Anuluj” + **G** „Dodaj pudełko odzysku” | `rec.add_box` | |

#### 7.3 Liczby 1440 px (pomiar: 44 sztuki)

| | Dziś | Po |
|---|---|---|
| pełne przyciski z napisem | **57** (pomiar: 61 kontrolek z `btn`) | **11** (Dodaj płytkę, Dobierz pudełka, Włóż do M18/01, Wybierz pudełko…, Dobierz pudełko, Następna, Zapisz ×4, Dodaj pudełko odzysku) + 4 chipy wyborów |
| z obwódką | 52 | **0** |
| główne | 2 (`rec-place`, `rec-many-plan`) | **1** |
| ikony | 0 | 1 (kosz ostatniego pustego pudełka) |
| w menu | 0 | 0 (rząd sztuki ma jedną czynność — menu zbędne) |

#### 7.4 Telefon

* Wiersz sztuki: cały jest przyciskiem 80 px wysokim; chip `#id` i nazwa nad nim; strzałka `next` z prawej — **pod czatem** (pomiar: `part-peek` `.prop-photo` pod czatem). Poprawka: wiersz `.qrow` `padding-right:calc(var(--chat-fab,52px)+12px)` i chip `#id` z lewej.
* Karta bieżącej: [G Włóż do M18/01] w pierwszym wierszu na całą szerokość; [Dobierz pudełko] [Następna] po połowie. Pasek zbiorczy: pole zaznaczenia + [Dobierz pudełka (40)] — jeden przycisk w wierszu, żadnego `multiline` (pomiar 360 px: `rec-ask-many` pod czatem).
* Prawa kolumna (siatki przegródek) schodzi pod listę, jak dziś.

---

### 8. Wybór ze stanu projektu — `pick.js` (zbiórka części do projektu, `#/pick/{id}`)

**Po co:** zebrać części z półek według listy → **G = „Skanuj etykiety torebek”** (`pick-scan`), podczas skanu C „Wyłącz aparat”.

| Dziś | Po zmianie | Napis |
|---|---|---|
| „Skanuj etykiety torebek” `pick-scan` `.btn.pri`+`camera` | **G** (bez zmian) | `pick.scan` |
| „Wyłącz aparat” `pick-stop` `.btn` (podczas skanu) | **C** w miejscu G | `pick.stop` |
| „Odhacz” submit `.btn`+`check` (formularz numeru) | **C**, bez ikony (ikona powtarza napis) | `pick.tick` |
| `pick-deduct` checkbox | bez zmian (pole) | `pick.deduct` |

Liczby: z napisem 2, obwódek 0 (dziś 2), G 1.

### 9. Okna `inside.js` (z karty części — sama sekcja „W środku” jest w projekcie karty)

| Okno | Dziś | Po zmianie | Napis |
|---|---|---|---|
| `inside-add` „Co siedzi w …” | wiersze `inside-pick` `.pick`; „Dodaj linijkę” `.btn`+`plus` (submit); „Anuluj” `.btn.ghost` | wiersze bez zmian; **G** „Dodaj linijkę” (jedyna czynność formularza w oknie), bez ikony; **C** „Anuluj” w stopce | `inside.line_add`, `common.cancel` |
| `inside-amount` (ile sztuk) | „Anuluj” `.btn.ghost`; „Zamontuj” `.btn.pri`+`check` | **C**; **G** bez ikony | `inside.mount_go` |
| `inside-into` „Gdzie zamontować” | wiersze `inside-into-pick`; „Anuluj” | wiersze; **C** (bez G — lista wyborów) | `common.cancel` |
| `inside-out` „Wyjmij …” | „Anuluj” `.btn.ghost`; „Bez pudełka” `.btn`; „Do pudełka…” `.btn.pri`+`box` | **C** · **C** · **G** bez ikony; klasa (a) (od razu + „Cofnij”) bez zmian | `inside.out_loose`; `inside.out_box` CHANGED „Włóż do pudełka…” / “Put in a box…” (zgodne z kartą) |
| `inside-promote` „Dodaj kartę” | „Anuluj” `.btn.ghost`; „Dodaj kartę” `.btn.pri`+`check` | **C**; **G** bez ikony | `inside.promote_go` |
| wiersze sekcji: „Wyjmij” `inside-out`, „Dodaj kartę” `inside-promote`, kosz `inside-line-del`, „Dodaj do środka” `inside-add` | **w projekcie karty** (część (d), „Karta części i Szukaj” A.1, „W środku”) | | |

---

### 10. Wejścia do kamery i telefonu (zakres: tylko przyciski wejścia)

`phone-cam`, `vf-add`, `box-photo-bench`, `box-photo-device`, `part-photo-*`, `line-photo-*`, `thing-shot-pcam`, `thing-shot-bench`: wejścia zostają jak są (wiersze `.pick` w oknach źródła zdjęcia, kafle `.way`). Nakładki `pcam-*` (`phonecam.js:72-79`) i `vf-*` (`viewfinder.js:97-108`: „Zrób zdjęcie”, zoom, przytnij, okno, Anuluj) to sterowanie obrazem na żywo — **poza zakresem, bez zmian** (uwaga koordynatora 1). `review.js` (okno „Napisz notatkę i przeanalizuj”, „Anuluj” zlecenia) należy do projektu karty (P3.13), tu nie zmieniam.

---

### (a) Duble rozwiązane

| Para | Zostaje |
|---|---|
| „Zwiń wszystko” (`box-fold-all`) + „Zwiń wszystkie / Rozwiń wszystkie” (`box-sections-all`) | jedna ikona stan-zależna w nagłówku drzewa |
| „Dodaj pudełko” (nagłówek) + „Dodaj kuwetę / przegrodę” na stronie pudełka | nagłówek tylko na liście; na stronie pudełka — „Dodaj kuwetę” |
| „Tryb sortowania” (nagłówek) + „Włóż z „Bez pudełka”” + `a.bt-loose` | nagłówek tylko na liście; na stronie pudełka sort-into; wiersz drzewa zostaje jako link z licznikiem |
| „Zrób zdjęcie pudełka” ×2 w `box-quick` (duże zdjęcie + wiersz) | duże zdjęcie |
| „Zamknij” + × w `box-find`, `box-quick`, `thing` („Zostaw na później”) | × |
| „Otwórz D01” `.btn` + wiersze listy | `.linkish` |
| Zaznacz widoczne + Odznacz (sort, Dodaj ×2, Odzysk ×2) | pole zaznaczenia głównego |
| tytuł propozycji (`prop-edit` link) + zdjęcie + „Popraw” | zdjęcie + „Popraw” |
| „Zmień” (`add.box.change`) + „Wybierz pudełko…” (`add.box.other`) + `boxf.change` + `boxf.pick` | „Wybierz pudełko…” |
| „Dodaj ujęcie” + „Z pliku” + „Kamera stołu” (okno rzeczy i propozycji) | „Dodaj ujęcie…” → okno źródła |
| „⚡ Zmierz testerem” + „Zmień” (`thing-measure`) | „Zmierz testerem…” / „Zmierz ponownie…” |
| „+1” (chip) + ikona + | ikona + |
| `rec-skip` „Następna” (nagłówek) + „Pomiń” (karta) | „Następna” na karcie |
| „Dodaj płytkę z kamery” + kafel „Na płytce” | przycisk; kafel = tekst |
| kafel „Do sprawdzenia” + „Przejdź do propozycji” | link „Przejdź do propozycji” |
| miniatura + treść wiersza kolejki (`thing-open` ×2) | jeden przycisk wiersza |
| `part-peek` (wiersz) + `part-peek` (ilość) w wierszach listy pudełka/sortowania | wiersz (ilość nie jest przyciskiem) |
| `rec-pick` przycisk + `part-peek` wiersz w Odzysku | wiersz = `rec-pick`; podgląd = chip `#id` |
| „Włóż do pudełka” (`rec-pick`) ×43 | wiersz |
| `item-recognize` „Rozpoznaj”/„Zlecone” | stały napis + `aria-pressed` |
| „Dodaj” + „Wybierz pudełko” oba `.pri` (seria) | jeden G stan-zależny |

### (b) Klucze i18n

**NEW**

| Klucz | PL | EN |
|---|---|---|
| `boxes.unfold_all` | Rozwiń wszystko | Expand everything |
| `boxes.full_toggle` | Pełne pudełko | Full box |
| `boxes.photo_toggle` | Zdjęcie pudełka | Box photo |
| `menu.more_box` | Więcej: pudełko | More: box |
| `menu.more_proposal` | Więcej: propozycja | More: proposal |
| `menu.more_place` | Więcej: miejsce | More: place |
| `menu.more_order` | Więcej: zamówienie | More: order |
| `add.reject_go` | Odrzuć | Reject |
| `add.reject_sel_go` | Odrzuć zaznaczone ({n}) | Reject selected ({n}) |
| `thing.shot_src` | Skąd ujęcie? | Where is the shot from? |
| `thing.hold_tip` | Wróci do kolejki | Goes back to the queue |
| `thing.discard_slot_tip` | Uszkodzone albo niewarte — zwolni {slot} | Damaged or not worth it — frees {slot} |
| `manual.add_next_tip` | To samo pudełko | Same box |

**CHANGED**

| Klucz | PL przed → po | EN przed → po |
|---|---|---|
| `boxes.find_btn` | Włóż część z magazynu → Włóż część… | Put a part from the inventory → Put a part in… |
| `boxes.fill_from_loose` | Włóż części z listy „Bez pudełka” → Włóż z „Bez pudełka” | Put parts in from the “No box” list → Put in from “No box” |
| `boxf.move_box` | Przenieś pudełko → Przenieś pudełko… | Move box → Move box… |
| `boxf.pick` | Wybierz pudełko → Wybierz pudełko… | Choose a box → Choose a box… |
| `boxf.change` | Zmień → Wybierz pudełko… | Change → Choose a box… |
| `add.box.change` | Zmień → Wybierz pudełko… | Change → Choose a box… |
| `wiz.open` | Układ przegródek → Zmień układ… | Compartment layout → Change layout… |
| `wiz.reset` | Wszystkie ścianki → Przywróć ścianki | All walls → Restore walls |
| `sort.finish` | Koniec → Zakończ | Finish → Finish |
| `add.places.btn` | Zaproponuj miejsca jeszcze raz → Dobierz miejsca | Suggest places again → Suggest places |
| `add.reject` | Odrzuć → Odrzuć… | Reject → Reject… |
| `add.reject_sel` | Odrzuć zaznaczone ({n}) → Odrzuć zaznaczone ({n})… | Reject selected ({n}) → Reject selected ({n})… |
| `add.history` | Historia › → Pokaż historię | History › → Show history |
| `add.measure` | Zmierz testerem → Zmierz testerem… | Measure with tester → Measure with tester… |
| `add.measured` | Zmierz ponownie → Zmierz ponownie… | Measure again → Measure again… |
| `thing.meas_btn` | Zmierz testerem → Zmierz testerem… | Measure with the tester → Measure with tester… |
| `thing.shot_add` | Dodaj ujęcie → Dodaj ujęcie… | Add shot → Add shot… |
| `thing.slot` | Do pudełka odzysku · pierwsza wolna {slot} → Włóż do {slot} | To the recovery box · first free {slot} → Put in {slot} |
| `thing.slot_typed` | Przegródka odzysku → Przegródka odzysku… | Recovery compartment → Recovery compartment… |
| `thing.hold` | Wstrzymaj — wróci do kolejki → Wstrzymaj | Hold — back to the queue → Hold |
| `thing.discard` | Usuń tę rzecz → Usuń rzecz | Delete this item → Delete item |
| `thing.discard_slot` | Usuń — uszkodzone albo niewarte (zwolni {slot}) → Usuń rzecz | Delete — damaged or not worth it (frees {slot}) → Delete item |
| `manual.add_next` | Wpisz następną (to samo pudełko) → Wpisz następną | Type the next (same box) → Type the next |
| `rec.new_board` | Dodaj płytkę z kamery → Dodaj płytkę | Add a board from the camera → Add a board |
| `rec.ask_all` / `rec.ask_sel` | Zapytaj asystenta o pudełka dla wszystkich / zaznaczonych ({n}) → Dobierz pudełka ({n}) (oba) | Ask the assistant about boxes for all / the ticked ({n}) → Suggest boxes ({n}) (both) |
| `rec.ask_running` | Asystent ocenia: {done} z {total} — przerwij → Przerwij ({done} z {total}) | The assistant is deciding: {done} of {total} — stop → Stop ({done} of {total}) |
| `inside.out_box` | Do pudełka… → Włóż do pudełka… (jak na karcie) | Into a box… → Put in a box… |

Klucze nieużywane po zmianie (zostają w plikach, wymóg testu zgodności): `boxes.sections_shut`, `boxes.sections_open`, `boxes.full_on`, `boxes.full_off`, `boxes.photo_show`, `boxes.photo_hide` (w chipie), `boxes.find_close`, `quick.done`, `thing.later`, `add.queue.asked_btn`, `rec.skip`.

### (c) Dziennik zgodności — akcje i okna usunięte/scalone

| Akcja / okno | Powód | Gdzie osiągalne teraz | Propozycja |
|---|---|---|---|
| `box-sections-all` | scalone z `box-fold-all` | ikona w nagłówku drzewa (woła `box-sections-all` w środku) | P3.12 |
| `sort-sel-none`, `prop-tick-none`, `q-tick-none`, `rec-sel-none`, `rec-check-sel-none` (przyciski „Odznacz”) | scalone w pole zaznaczenia głównego | pole zaznaczenia (te same akcje wywoływane przez pole) | P3.12 |
| `sort-sel-all`, `prop-tick-all`, `q-tick-all`, `rec-sel-all`, `rec-check-sel-all` (przyciski) | j.w. | j.w. | P3.12 |
| `box-photo-src` jako wiersz `.pick` w oknie `box-quick` | dubel dużego zdjęcia | duże zdjęcie w tym samym oknie | P3.12 |
| przycisk `sheet-close` „Zamknij” w `box-find`, `box-quick`; „Zostaw na później” (`thing`) | dubel × | × | P3.12 |
| `box-parent-top`, `thing-box-clear`, `thing-slot-type` (przyciski w oknie) | stają się wierszami listy | okno `box-pick` (te same akcje) | P3.12 |
| `thing-shot-pcam`, `thing-shot-bench`, `<label thing-shot>` jako 3 przyciski | scalone w „Dodaj ujęcie…” | nowe okno `thing-shot-src` (akcja `thing-shot-add`, NOWA), z tymi samymi akcjami | P3.12 |
| `prop-edit` na tytule propozycji | dubel zdjęcia i „Popraw” | zdjęcie, „Popraw” | P3.12 |
| `prop-approve`, `prop-approve-print`, `prop-measure`, `prop-reject` jako przyciski w rzędzie karty | przeniesione do menu | `MENUS['prop-more']` | P3.11 |
| `prop-prev-box`, `item-loose`, `line-loose`, `prop-line-box`… jako przyciski | przeniesione do menu | `MENUS['prop-box-more']` | P3.11 |
| `item-delete` (zamówienie), `order-delivery` (wariant „Jednak w drodze”), link dokumentu | do menu | `MENUS['order-more']` | P3.11 |
| `box-rename`, `label-open-box`, `box-photo-src`, `box-parent`, `box-wizard` (układ), `box-full` jako przyciski strony pudełka | ikona / menu | `MENUS['box-more']`, ikona `edit` przy nazwie | P3.11/P3.14 |
| `rec-skip` (przycisk w nagłówku Odzysku) | dubel „Pomiń” | „Następna” na karcie | P3.12 |
| `rec-pick` (przycisk w wierszu), `part-peek` (wiersz Odzysku) | wiersz = `rec-pick` | wiersz; `part-peek` przez chip `#id` | P3.12 |
| kafle `Na płytce`/`Do sprawdzenia` jako linki | tekst | „Dodaj płytkę”, „Przejdź do propozycji” | P3.12 |
| `rec-ask-one` (napis „Zapytaj ponownie”) | napis wg chipa asystenta | przycisk „Dobierz pudełko” | P3.13/P3.15 |
| `rec-remove-box` (przycisk z napisem) | ikona | ikona `trash` w nagłówku pudełka | P3.14 |
| `queued-toggle`, `done-toggle` (wewnętrzny napis Pokaż/Zwiń) | stały napis | nagłówek zwijany | P3.15 |
| przełączniki ze zmiennym napisem: `item-recognize` („Zlecone”), `box-full` („Pełne — odznacz”), `box-photo-toggle` | stały napis + `aria-pressed` | te same akcje | P3.15 |
| `item-loose-undo` / `line-loose-undo` napis „Zmień” | „Cofnij” | te same akcje | P3.15 |
| `manual-step +1` (chip) | dubel ikony | ikona + | P3.12 |
| `.way.pri` (wypełnienie bursztynowe kafla „Wpisz ręcznie”) | decyzja 1 | kafel | P3.12 |
| `add-place` / `place-open` | nie ma wywołania z widoku (martwa ścieżka) — bez zmian, tylko stopka wg reguł | — | — |

### (d) Pytania do koordynatora

1. **Nagłówek „Dodaj pudełko” + „Tryb sortowania” znika ze strony pojedynczego pudełka** (zostaje na liście; na stronie jest „Dodaj kuwetę” i „Włóż z „Bez pudełka””). Nowe pudełko najwyższego poziomu = przez okruszek „Pudełka”. Rekomendacja: tak (strona pudełka ma wtedy czynności tego pudełka, jeden G).
2. **Wiersze list nie dostają bursztynu** (tryb sortowania „Włóż do {code}”, Odzysk) — G tylko w paskach zbiorczych/na karcie bieżącej. Rekomendacja: tak (200 bursztynowych przycisków przeczy celowi; użytkownik zaznacza kilka i klika jeden G).
3. **Okno odrzucenia propozycji bez głównego** (zatwierdzenie to cichy `.btn.danger` z koszem). Rekomendacja: tak — niebezpieczne nie może wyglądać na zachętę (część (b)).
4. **Karty pozycji w grupie zamówienia mają G tylko gdy grupa ma jedną pozycję;** przy ≥2 pozycjach G ma grupa („Zatwierdź wszystkie (n)”), a karty C „Zatwierdź”. Rekomendacja: tak (jedna jednostka pracy = grupa).
5. **„Analizuj ponownie” (`prop-reanalyse`) zostaje przyciskiem w oknie propozycji**, nie chipem czatu (ścieżka intake, nie karta części; lead zlecił chipy tylko dla karty). Rekomendacja: zostawić do osobnej decyzji o zleceniach z kolejki; w tym etapie C bez ikony.
6. **Wiersz Odzysku = `rec-pick`, podgląd części przez chip `#id`** (zmiana przypisania dotknięcia wiersza: dziś otwiera podgląd, po zmianie wybiera sztukę). Rekomendacja: tak — główna czynność wiersza to odłożenie; podgląd jest drugorzędny.
7. **Kafle etapów w Odzysku nie są już linkami.** Rekomendacja: tak (duble #9); gdyby właściciel wolał kafle-linki, wtedy usunąć przycisk „Dodaj płytkę” i zostawić kafel „Na płytce”.
8. **Pole zaznaczenia głównego zastępuje „Zaznacz widoczne” + „Odznacz” w 5 paskach.** Wymaga wspólnego komponentu (`bulkBar`, `placeBulk`, `checkBulk`, sort) i testu parytetu akcji. Rekomendacja: tak — jeden komponent `selectAll(sel, ids, actAll, actNone)` w `core.js`.

---

## Projekty, Historia, Asystent, Ustawienia, sztuka, powłoka, czat, moduły stołu

Słownik jak w część (b): **G** główny, **C** cichy, **I** ikona, **M** pozycja menu, **S** scalone, **P** przeniesione, **—** usunięty jako dubel, **BEZ ZMIANY** (sterowanie na żywo). Ścieżki plików dotyczą `pwa/hub2/`. Odniesienia `plik:linia` według stanu hub2 212. Liczby „dziś” pochodzą z `inv/v1/inv-desktop.json` (1440 px; „z napisem” = `.btn` z tekstem; „obwódka” = pole `bordered`).

### 0. Zasady własne tego pliku (wynikają z część (b), tu tylko doprecyzowane)

1. **Strona z kilkoma niezależnymi formularzami (Ustawienia): główny jest pierwszy formularz w kolejności DOM, każde następne „Zapisz” jest ciche.** Powód: czytelnik widzi zawsze jedno wyróżnione miejsce, układ nie skacze, a obok każdego cichego „Zapisz” i tak stoi jego pole. Wyjątki są nazwane przy sekcji.
2. **Ekran-lista z czynnością tylko w wierszach (Historia) nie ma przycisku głównego** (jak lista wyników w Szukaj bez „Masz to”).
3. **Okno potwierdzające czynność nieodwracalną (usuń projekt, nadpisz plik, zatrzymaj test, przywróć kopię) nie ma głównego**: stopka = [czynność niebezpieczna, cicha, z lewej] `grow` [Anuluj]. Powód: zachęcać wolno tylko do bezpiecznego wyboru.
4. **Ikona `trash` przy `.btn.danger`** wszędzie poza oknem „Odrzucić zmiany?” (tam brak ikony: odrzucenie wpisanego tekstu niczego nie kasuje).
5. **Przełącznik zachowuje napis** (`aria-pressed`): dotyczy „Śledź krok”, „Zwiń wszystko”, „Najstarsze najpierw”, „Włączony”, „Używaj”.
6. **Nie liczę** do „przycisków z napisem”: segmentów `.seg`, wierszy list (`.pick`, `.catrow`, `.boardrow`, `.prow`), chipów, kafli-linków `.settile`.

Nowe ikony (do `ICONS` w `core.js`): `copy` (Kopiuj listę zamiast `link`), `arrow-up` (Wyżej w cenach), `undo` z własnym kształtem zakrzywionej strzałki (dziś `undo`=`back`=`fold`: ta sama ścieżka `BACK_PATH`, więc „Cofnij” wyglądałoby jak „Wstecz”). Istniejące wystarczają na resztę: `recycle`, `spark`, `sort`, `edit`, `trash`, `cart`, `file`, `image`, `camera`, `check`, `plus`, `more`, `next`, `close`, `send`, `stop`, `gear`, `clock`, `back`, `theme`, `fold`.

---

### 1. Projekty — lista (`projects.js:115`, `#/projects`)

**Po co:** otworzyć projekt (karty-linki) albo założyć nowy → **G = „Dodaj projekt”**.

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| „Lista zakupów” `<a class="btn">` `projects.js:131` | **C** z `cart` (nawigacja między ekranami, ale to element nagłówka sekcji, nie zdanie) | bez zmiany | rząd: G, C, C = 3 |
| „Importuj BOM.md” `label.btn` + `data-upload="bom-import"` `:132` | **C** z `file` | bez zmiany (`proj.import`) | |
| „Dodaj projekt” `proj-new` `.btn.pri` w `.actbar` `:133` | **G**, w rzędzie pierwszy z lewej; na telefonie zostaje w `.actbar` | bez zmiany (`proj.add`) | |
| karta projektu `<a class="card proj">` | bez zmiany (wiersz-link) | | |

**Liczby 1440 px:** z napisem 3 → 3; obwódka 3 → **0**; główny 1 → 1. **Telefon:** `.actbar` przyklejony nad dolnymi zakładkami, przycisk czatu jest wtedy wyżej (`hub.css:1607`) — bez zmian. Dwa cichy przyciski nad listą zawijają się w drugi wiersz: OK (rząd = jeden rząd).

### 2. Strona projektu — widok „Tablica” i „Klasyczny” (`projects.js:139`, `projboard.js:134`, `projwork.js`, `assembly.js:106`)

**Po co:** zobaczyć, czego brakuje, i zacząć zbierać części → **G = „Zbieram części”** (`pick.open`; dziś „Zbieram”, wartość zmieniona na `pick.title`, bo „Zbieram” samo to nie czasownik+rzecz). Drugi dzisiejszy główny („Otwórz mapę montażu”) staje się cichy.

#### 2.1 Nagłówek i pasek narzędzi

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| przycisk-miniatura `cover-sheet` `.pcover-btn` (99 px, obwódka) `projwork.js:210` | bez zmiany akcji; **bez obwódki** (tło `--quiet-bg`, ikona `camera` gdy brak okładki); `aria-label`+`data-tip` = `cover.change` | „Zmień okładkę” | to zdjęcie, nie przycisk z napisem; dotyka rodzica |
| `.seg` stanu `proj-state` ×4 | `.seg` bez zmian | Pomysł / W budowie / Działa / Odłożony | |
| — (nowe, ale to przeniesiony „Edytuj”) | **C** z `edit` w wierszu tytułu, `data-act="proj-edit"` | Edytuj / Edit (`proj.edit`) | przy tym, czego dotyczy (nazwa, cel, uwagi); **S** z „Edytuj” z menu ⋯ i z bloku „Uwagi” |
| „Zbieram” `<a class="btn pri">` `projects.js:159`, `projboard.js:148` | **G** | **Zbieram części / Pick parts** (`pick.open` zmieniony) | |
| „Więcej działań projektu” `proj-more` `.btn.quiet.icon` | **I** `more`, `data-act="menu-open" data-v="project-more"` (dotychczasowe `proj-more` zostaje jako alias otwierający to menu) | `aria-label`/tip: „Więcej: projekt” / “More: project” (`proj.more` zmieniony, jak w część (b)) | okno `proj-more` → standardowe menu (3.1) |
| „Zwiń wszystko” / „Rozwiń wszystko” `pb-fold-all` `.btn.quiet` (tylko Tablica) | **C** przełącznik, stały napis, `aria-pressed` = wszystko zwinięte | **Zwiń wszystko / Fold all** (`pb.fold_all`; `pb.unfold_all` przestaje być używany) | reguła 5 |
| `.seg` układu `proj-layout` ×2 | `.seg` bez zmian | Tablica / Klasyczny | |

Rząd `.ptools`: [G Zbieram części] [⋯] … [C Zwiń wszystko] [seg układu] → przyciski z napisem: 2 (G i C), plus ⋯.

#### 2.2 Blok „Lista części” (`projects.js:91`, `:164`; `projboard.js:75`)

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| `.seg` `pb-parts` ×2 | bez zmian | | |
| „Lista zakupów” `<a class="btn quiet">` (Tablica) / `<a class="btn ghost">` w karcie „Do zdobycia” (Klasyczny) | **`.linkish`** z `next`, tylko nawigacja | „Lista zakupów” | po jednym w każdym układzie; bez obwódki |
| w wierszu: „Do kupienia” `pl-status` `.btn`/`.btn.on` `projects.js:108` | **C** przełącznik, `aria-pressed`, stały napis | „Do kupienia” | 13 obwódek → 0 |
| w wierszu: `pl-menu` `.btn.quiet.icon` z ikoną `more` | **I** z ikoną **`edit`** (akcja to okno edycji, nie menu); `data-act="pl-menu"` zostaje | `proj.line_more` zmieniony: „Edytuj pozycję” / “Edit line” | ikona ⋯ obiecuje menu; ma być to, co robi |
| formularz dodania `pl-add`: „Dodaj” submit `.btn` `:86` | **C** z `plus` | „Dodaj” (`proj.add_line`) | karta ma już G |
| formularz: „Importuj BOM.md” `label.btn.ghost` `:87` | **C** z `file` | bez zmian | obok dodawania, nie w menu (menu nie utrzyma pola pliku) |
| chipy `#id`, `part-peek`, `peek-full` | bez zmian | | |

Wiersz: [chip stanu] tekst [Do kupienia C] [✎ I] — 1 przycisk z napisem + 1 ikona.

#### 2.3 Bloki: Montaż płytki / Breadboard (hlbb) (`assembly.js:106`)

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Otwórz mapę montażu” `a.btn.pri` `:121` | **C** z `next` | bez zmian (`hlbb.map_open`) | G strony jest jedno |
| „Połączenia”, „Strona montażu” `a.btn.ghost` `:124-125` | **C** | bez zmian | rząd: mapa, połączenia, strona = 3 |
| „Użyj jako okładki” `cover-set` `.btn.quiet` `:126` | **P** → **I** `image` `onphoto` na rysunku `.hlbb-pic` (jest już w oknie okładki jako „Użyj rysunku jako okładki”) | „Użyj jako okładki” (tip) | czynność na zdjęciu; **—** dubel z oknem okładki zostaje tam |
| chip „Okładka” | bez zmian | | |
| „Kontynuuj/Zacznij montaż” `a.btn` `:133` | **C** z `next` | `asm.continue` / `asm.open` | |
| „Części spoza listy · n” `asm-parts` `.btn` `:134` | **C** z `cart` | bez zmian | |
| „Wczytaj z hlbb” `label.btn` `:110` | **C** z `file` | bez zmian | |
| „Wybierz katalog” `label.btn.ghost` (tylko `pointer:fine`) `:111` | **C** z `folder` | bez zmian | to ta sama czynność drugim wyborem; nie scalam (dwa różne `<input>`) |

#### 2.4 Blok „Pliki” (`projwork.js:101-141`)

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Wgraj plik” `pw-upload` `.btn.quiet` w nagłówku (bez repozytorium) | **C** z `plus` | bez zmian (`pw.upload`) | |
| „Wgraj plik” `pw-rupload` `.btn.ghost` na dole (z repozytorium) `:122` | **S** → ten sam przycisk **C w nagłówku** bloku (jak bez repozytorium); `data-v="||"` | | jedno miejsce w obu wariantach |
| 6 przycisków rodzajów `fbtn` (`a.btn` gdy plik jest, `.btn.ghost` z `plus` gdy go nie ma): Schemat, Płytka, Gerbery, Lista części, Modele 3D, Montaż `:56-64`, `:92-98` | **C** (jedne i drugie); to „półka” 6 stałych miejsc — **wyjątek od „najwyżej 3 w rzędzie”**, opisany jak `.seg` | `pw.kind.*` | stały zestaw, jak przełącznik |
| ikona pobrania (`<a class="btn quiet icon">` z `next`) i ikona „Wgraj nowszą wersję” `pw-rupload` z `plus` przy pliku `:97-98` | **I**; ikona pobierania dostaje ikonę `file` zamiast `next` (`next` znaczy „przejdź dalej”) | `pw.download`, `pw.newer` (aria+tip) | |
| „Sprawdź mapę plików” / „Edytuj mapę plików” `pw-map` `:118-119` | **C** | `pw.map_confirm`, `pw.map_edit` bez zmian | |
| „Przenieś pliki do repozytorium ({n})” `pw-move` `:120` | **C** | **„Przenieś pliki ({n})” / “Move files ({n})”** (`pw.move` zmieniony; tytuł okna zostaje `pw.move_title`) | 2–3 słowa |
| „Spróbuj ponownie” `pw-repo-reload` `.btn.ghost` `:110` | **C** | bez zmian | |
| „usuń” kosz `pw-file-remove` `.btn.quiet.icon` w wierszu pliku | **I** `trash` (klasa (a): od razu + „Cofnij”) | `pw.remove` (aria+tip) | |
| `<details>` „Wszystkie pliki”, link „Ustawienia” | bez zmian | | |

#### 2.5 Bloki: Zamówione/zbudowane, Zdjęcia, Linki, Uwagi

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| „Uwagi” `pw-rev-note` `.btn.quiet.icon` z `edit` | **I** | `card.notes` → aria „Uwagi rewizji” NEW `pw.rev_note_aria` / “Revision notes” | |
| „Oznacz płytkę jako zamówioną” `pw-rev ordered` `.btn` | **C** z `cart` | **„Oznacz jako zamówioną” / “Mark as ordered”** (`pw.mark_ordered` zmieniony; tytuł okna ten sam klucz) | 3 słowa |
| „Nowy egzemplarz” `pw-rev new_build` `.btn.ghost` | **C** z `plus` | **„Dodaj egzemplarz” / “Add build”** NEW `pw.new_build_btn` (tytuł okna zostaje `pw.new_build` „Nowy egzemplarz”) | reguła nazw 3 |
| „Co to jest rewizja?” `<details>` | bez zmian (to nagłówek rozwijany) | | |
| „Dołącz zdjęcie” `pw-photo-add` `.btn.quiet` | **C** z `plus` | bez zmian | |
| na kafelku: `cover-set` `.btn.quiet.icon` z `image` | **I** | `cover.set` (aria+tip) | |
| na kafelku: `pw-photo-remove` `.btn.quiet.icon` z `close` (drugie stuknięcie) | **I** z **`trash`**, `confirmTap` bez zmian | NEW `pw.photo_remove`: „Usuń z projektu” / “Delete from project” (zamiast `pw.remove`) | ikona `close` sugeruje zamknięcie; zdjęcie zostaje w kamerze |
| „Dodaj link” `pw-link-new` `.btn.quiet` | **C** z `plus` | `pw.link_add` | |
| `pw-link-edit` `.btn.quiet.icon` z `edit` | **I** | aria `pw.link_edit` („Edytuj link”) zamiast `proj.edit` | |
| „Edytuj” `proj-edit` w bloku Uwagi `projboard.js:114` | **— dubel**, dostępny przez „Edytuj” w wierszu tytułu | | **S** z nagłówkiem |
| uchwyt `data-pdrag` i „Rozciągnij blok” `pb-wide` (`dragh`) przy **każdym z 7 bloków** `projboard.js:129-130` | **P**: widoczne tylko w trybie **„Ułóż bloki”** (nowy `pb-arrange`, ten sam wzór co „Ułóż sekcje” karty); strzałki klawiszowe na uchwycie działają bez zmian | tryb: pasek „Układasz bloki: przeciągnij uchwyt albo użyj strzałek.” NEW `pb.arrange_bar` / “Arranging the blocks: drag the handle or use the arrow keys.”; wyjście: **C „Zakończ układanie” / “Finish arranging”** NEW `pb.arrange_done` | 14 ikon stale na ekranie → 0; „Gotowe” zakazane jako przycisk |
| nagłówek bloku `pb-fold` `.row.disc` | wzór nagłówka zwijanego z część (d), „Karta części i Szukaj” A.5 | | |

#### 2.6 Liczby strony projektu (Tablica, 1440 px)

Z napisem (bez list): Edytuj, Zbieram części, Zwiń wszystko, Do kupienia ×(wiersze), Dodaj, Importuj BOM.md, Otwórz mapę montażu, Połączenia/Strona montażu (jeśli są), Kontynuuj montaż, Wczytaj z hlbb, Wybierz katalog, 6 półek plików, Wgraj plik, Edytuj mapę plików, Oznacz jako zamówioną, Dodaj egzemplarz, Dołącz zdjęcie, Dodaj link ≈ **25 + wiersze** (dziś 27 + 13 wierszowych „Do kupienia”). Obwódka **0** (dziś 22 Tablica / 30 Klasyczny). Główny **1** (dziś 2). Ikony stałe: ⋯ + 13 ✎ w wierszach + ikony plików/zdjęć/linków; ikony układania 0 (dziś 14). Pozycje w menu: 4.

#### 2.7 Menu `MENUS['project-more']` (tytuł `menu.more_project` NEW „Więcej: projekt” / “More: project”)

| Pozycja | `data-act` | Ikona | Klasa usuwania |
|---|---|---|---|
| Sprawdź z magazynem | `proj-recheck` | `recycle` | — |
| Rozpisz z asystentem (podpowiedź: `pw.draft_hint`) | `pw-draft` | `spark` | — |
| Ułóż bloki (tylko Tablica) NEW `pb.arrange` „Ułóż bloki” | `pb-arrange` | `sort` | — |
| Przywróć układ bloków (tylko Tablica; `pb.reset` skrócony z „Przywróć domyślny układ bloków”) | `pb-reset` | `undo` | — |
| ── separator ── | | | |
| Usuń projekt… | `proj-delete` | `trash` | **(c) `data-arm="word"`** — otwiera istniejące okno z przepisaniem nazwy; **P** z okna edycji |

„Edytuj” z menu **—** (jest w nagłówku). `pw.draft`: „Poproś asystenta o rozpisanie” → „Rozpisz z asystentem” / “Ask the assistant to draft it” → “Draft with the assistant”.

#### 2.8 Telefon (390/360)
- Wiersz tytułu: miniatura okładki, tytuł; „Edytuj” pod tytułem obok `.seg` stanów (zawija się, w porządku).
- `.ptools` na 360 px: [Zbieram części] [⋯] w jednym wierszu, „Zwiń wszystko” i `.seg` układu w drugim; dziś `.seg` i „Zwiń wszystko” wchodzą pod przycisk czatu (pomiar 360: `board` „Zwiń wszystko” `fab 704`). Poprawka: drugi wiersz dostaje `padding-right: calc(var(--chat-fab) + 16px)` (punkt 11 listy kontrolnej).
- Ostatnie wiersze listy części (przełącznik „Do kupienia” w prawej kolumnie) i „Lista zakupów” stoją nad dolnymi zakładkami: `body.chat-on .content` ma już dolny odstęp 136 px — bez zmian.
- Wiersz pozycji: [Do kupienia][✎] obok siebie, 8 px odstępu; długi tekst pozycji zawija się nad nimi.

---

### 3. Zbieram części — `#/project/…/pick` (`pick.js`)

**Po co:** zeskanować torebki → **G = „Skanuj etykiety torebek”**.

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Skanuj etykiety torebek” `pick-scan` `.btn.pri` `:158` | **G** | bez zmian | |
| „Wyłącz aparat” `pick-stop` `.btn` (zamiast G w trakcie skanu) `:157` | **C** (stan zastępczy G; jedyna czynność) | bez zmian (`pick.stop`) | |
| „Wyłącz aparat” w nakładce `#pick-cam` `.btn` `:75` | **BEZ ZMIANY** (sterowanie przy obrazie z kamery: zostaje 44 px; kontener `#pick-cam .btn`) | | dubel celowy: nakładka zakrywa kartę |
| „Odhacz” submit `.btn` z `check` `:162` | **C** | bez zmian (`pick.tick`) | obok pola numeru |
| `input[type=checkbox]` „Odlicz ze stanu” `pick-deduct` | bez zmian (pole) | | |

Liczby: z napisem 2 → 2; obwódka 2 → 0; główny 1 → 1. Telefon: nakładka z aparatem wygrywa nad przyciskiem czatu (z-index nakładki wyższy; bez zmian).

---

### 4. Montaż — `#/project/…/assembly` (`assembly.js:236`)

**Po co:** odhaczać kroki → **G = „Zrobione, dalej”** (`asm-done-next`, w bieżącym kroku).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| `asm-box` (pole kroku, `aria-pressed`) i `asm-head` (wiersz kroku) | bez zmian (przełącznik/wiersz) | | |
| „Zrobione, dalej”/„Następny krok” `asm-done-next` `.btn.pri.big` `:223` | **G**; rozmiar **BEZ ZMIANY** (kontener `.asm-step.cur .btn`: używany z lutownicą w ręku) | bez zmian | pytanie 5 |
| „Poprzedni” `asm-move` `.btn.ghost` `:224` | **C** z `back` | bez zmian | |
| „Śledź krok” `asm-follow` `.btn`/`.on` `:262` | **C** przełącznik `aria-pressed` | bez zmian | |
| „Części spoza listy · n” `asm-parts` `:263` | **C** z `cart` | bez zmian | |
| „Wgraj nowszą wersję” `label.btn.ghost` `:264` | **M** (⋯ montażu) | bez zmian | rzadkie; rząd miał 4 |
| „Zmień obrazek płytki” / „Dodaj obrazek płytki (SVG)” `label.btn.ghost` `:265` | **M** (⋯ montażu) | bez zmian | |
| „Wgraj assembly.json” `label.btn.ghost` (stan pusty) `:244` | **G** (jedyna czynność) | bez zmian | |
| okno `asm-parts`: „Później” `.btn.ghost`, „Dodaj do listy” `.btn.pri` z `plus` | stopka: [Później — `.btn.quiet`] [**G** Dodaj do listy] | bez zmian | |

**Menu `MENUS['asm-more']`** („Więcej: montaż” NEW `menu.more_asm`): „Wgraj nowszą wersję” (`file`, `asm-pick-json`), „Zmień obrazek płytki” / „Dodaj obrazek płytki” (`image`, `asm-pick-svg`). Obie akcje wołają `.click()` na dwóch stałych, ukrytych `<input type=file>` stojących w widoku poza menu (menu zamyka się przed wyborem pliku, więc nie może zawierać pola). Brak separatora i pozycji niebezpiecznych.

Liczby: z napisem 3–4 → 3 (+⋯); obwódka 1+ → 0; główny 1. Telefon: „Zrobione, dalej” w bieżącym kroku zostaje 44 px; przycisk czatu zasłania prawy brzeg tylko, gdy krok jest przy dole — wiersz przycisków kroku dostaje `padding-right` jak wyżej.

---

### 5. Lista zakupów — `#/shopping` (`projects.js:180`)

**Po co:** skopiować listę do sklepu → **G = „Kopiuj listę”**.

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Sprawdź ceny” `shop-prices` `.btn` z `search` | **C** | bez zmian | |
| „Kopiuj listę” `shop-copy` `.btn.pri` z `link` | **G**, ikona **`copy`** (NEW) | bez zmian | `link` sugerował adres |
| nazwa projektu w wierszu `<a class="sm">` | link | | |

Liczby: 2 → 2; obwódka 2 → 0; G 1. Telefon: dwa przyciski w jednym wierszu (G pierwszy); dolne wiersze listy nad zakładkami: bez zmian.

---

### 6. Okna projektu (`projects.js:215`, `projwork.js:260`, `assembly.js:371`)

Stopka wszędzie: [niebezpieczny] `grow` [Anuluj `.btn.quiet`] [G].

| Okno | Dziś | Po zmianie |
|---|---|---|
| `proj-form` (nowy/edycja) | „Usuń projekt…” `.btn.danger` (edycja), „Anuluj” ghost, „Dodaj projekt”/„Zapisz” pri | „Usuń projekt…” **P** → menu ⋯ strony; stopka [Anuluj][**G** Dodaj projekt / Zapisz] |
| `pl-menu` (edycja pozycji) | „Wskaż część” `.btn` z `link`; „Usuń pozycję” `.btn.danger` (bez ikony); „Anuluj”; „Zapisz” pri | „Wskaż część” **C**; stopka [**danger** Usuń pozycję (quiet, `trash`, `confirmTap` — zostaje) ] `grow` [Anuluj][**G** Zapisz] |
| `pl-link` (wybór części) | „Odepnij — dopasuj znowu po nazwie” `.btn.quiet` | **C**: **„Odepnij część” / “Unlink part”** (`proj.unlink` zmieniony; reszta zdania do tipu); wiersze `.pick` bez zmian |
| `proj-import` | [Anuluj ghost][Importuj BOM.md pri] | [Anuluj][**G** „Importuj”]; NEW `proj.import_go` „Importuj” / “Import” |
| `proj-delete` | [Anuluj ghost][Usuń projekt… `.btn.danger`] | [**danger** Usuń projekt (bez „…”: to już ostatni krok), `trash`] `grow` [Anuluj]; brak G (zasada 3); klasa (c) |
| `cover` | „Wgraj zdjęcie okładki” `label.btn.pri`; „Użyj jako okładki” `.btn`/`.on`; „Usuń okładkę” `.btn.ghost` z `close`; „Zamknij” ghost | stopka: [**danger** Usuń okładkę (`trash`, `confirmTap`)] `grow` [Zamknij `.btn.quiet`] [**G** Wgraj zdjęcie okładki]; „Użyj rysunku jako okładki” zostaje w treści jako **C** przełącznik; kafelki `.pick-cover` bez zmian |
| `pw-link` | „Usuń” `.btn.danger` z `trash`, Anuluj, Zapisz | [**danger** Usuń link (`pw.remove` → NEW `pw.link_remove_btn` „Usuń link”) ] `grow` [Anuluj][**G** Zapisz] |
| `pw-photo-to` | Anuluj, „Dołącz” pri | bez zmian układu; G „Dołącz” |
| `pw-rev-confirm` | Anuluj, „Zapisz” pri | G **„Zapisz rewizję” / “Save revision”** (`pw.rev_record` zmieniony) |
| `pw-rev-note` | Anuluj, Zapisz | bez zmian |
| `pw-map` | Anuluj, „Zapisz w repozytorium” | bez zmian |
| `pw-rupload` | Anuluj, „Zapisz w repozytorium” | bez zmian |
| `pw-upload` | Anuluj, „Wgraj plik” | bez zmian |
| `pw-conflict` | Anuluj, „Nadpisz” `.btn.danger` bez ikony | [**danger** Nadpisz (`trash`→ **ikona `edit`**? nie: bez ikony, bo nie kasuje) ] `grow` [Anuluj]; brak G (zasada 3). Wyjątek od ikony kosza uzasadniony jak przy „Odrzuć zmiany” |
| `pw-move` | [Później][„Przenieś pliki (n)” pri] | G **„Przenieś pliki ({n})”** |
| `asm-parts` | zob. 4 | |
| × w rogu każdego okna | `.btn.quiet.icon.x` 44 px | zob. 12 |

---

### 7. Historia — `#/history` i `#/history/part/…` (`settings.js:905`)

**Po co:** znaleźć zmianę i ją cofnąć. Ekran-lista bez wspólnej czynności → **brak G** (zasada 2). **Wzór wiersza:** `[kafelek kto] treść zmiany … [↶ I]` — jeden **cichy przycisk-ikona `undo`** przy prawej krawędzi wiersza, 32 px (36 na palcu), `aria-label` NEW `hist.undo_row` „Cofnij zmianę z {when}” / “Undo the change from {when}” (50 identycznych „Cofnij” byłoby nie do odróżnienia dla czytnika), `data-tip` „Cofnij”. Na telefonie ikona stoi w prawym górnym rogu wiersza, nie pod tekstem (dziś zawija się do osobnego wiersza i ma 76×44 px).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| `.seg` `hist-actor` ×4, `.seg` `hist-what` ×4 | bez zmian | | |
| „Najnowsze/Najstarsze najpierw” `hist-order` `.btn.quiet` z `sort` | **C** przełącznik `aria-pressed` (=najstarsze najpierw), stały napis | **„Najstarsze najpierw” / “Oldest first”** (`hist.oldest_first`; `hist.newest_first` przestaje być używany) | reguła 5 |
| wiersz `.hist` (`part-peek`), nazwy, chipy `#id` | bez zmian | | |
| „Cofnij” `hist-undo` `.btn` w każdym wierszu (48–50) | **I** `undo` (wzór wyżej) | | 51 obwódek → 0 |
| „Pokaż jeszcze 50” `hist-more` `.btn.ghost` | **C** na szerokość listy | `find.more` | |
| `hist-all` „Wszystkie części” (`.btn.quiet` z `close`) obok chipu „Tylko #430 …” | **S** z chipem: chip `.fchip` „Tylko #430 {nazwa} ×” sam jest przyciskiem czyszczącym, `aria-label` = `hist.all_parts` | | dubel chip+przycisk |

**Liczby (1440):** z napisem 52 → **2** („Najstarsze najpierw”, „Pokaż jeszcze”); obwódka 51 → 0; G 0; ikon w wierszach 50 → 50 (ciche). **Telefon:** ikona w wierszu; filtry `.seg` zawijają się; dolne wiersze zasłaniane przez zakładki: odstęp listy `padding-bottom` jak `.content`.

---

### 8. Asystent — `#/assistant` (`settings.js:748`) i okno „Oceń całą bazę”

**Po co:** zlecić asystentowi pracę i zobaczyć, co robi → **G = „Oceń nieocenione · n”** (znika, gdy n=0; wtedy G przejmuje „Pobierz brakujące datasheety”).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Oceń nieocenione · n” `rate-unrated` `.btn` z `spark` | **G** | bez zmian (`jobs.rate_unrated`) | |
| „Oceń całą bazę · n” `rate-all-ask` `.btn.ghost` | **C** | bez zmian; okno potwierdzenia zostaje | rzadkie, kosztowne |
| „Pobierz brakujące datasheety” `ast-datasheets` `.btn` z `file` (osobny wiersz) | **C**, w jednym rzędzie z dwoma powyższymi | bez zmian | rząd: G, C, C |
| „Harmonogram i komputer” `<a class="btn quiet">` | **`.linkish`** z `next` przy wierszu stanu | `ast.to_settings` | nawigacja |
| 4 kafle: „Uruchom teraz” `ast-run` `.btn.pri.runnow` | **C** z `next` | bez zmian | cztery główne naraz |
| 4 kafle: „Nic nie czeka” `.btn.runnow[disabled]` | **S** → zwykły tekst `.sm.mut` bez przycisku | `ast.run_nothing` | wyłączony przycisk to stan |
| `.seg` `jobs-filter` ×5 | bez zmian | | |
| „Pokaż jeszcze n” `jobs-more` `.btn.ghost` ×(grupy) | **C** | `find.more` | |
| okno `rate-all`: [Anuluj][„Oceń całą bazę · n” pri] | bez zmian układu; stopka wg część (b) | | |

**Liczby (1440):** z napisem 9 → 3 + do 4 „Uruchom teraz” + „Pokaż jeszcze” (zależnie od stanu; dziś 9 z czego 4 wyłączone); obwódka 8 → 0; G 0 (dziś, wszystko wyłączone) → 1. Telefon: wiersz [G][C][C] zawija się do dwóch wierszy; kafle w jednej kolumnie.

---

### 9. Ustawienia (`settings.js`, `github-settings.js`, `modules.js`, `pins.js:113`)

#### 9.0 Ekran główny `#/settings`
Po co: wybrać grupę → kafle-linki `.settile` (7) bez zmian; **brak G** (nawigacja).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| wiersze „Wymaga uwagi”: `<a class="btn pri">` „Wpisz klucz”, „Podłącz asystenta” `settings.js:731` | **C** z `next` (wszystkie) | bez zmian | kilka głównych naraz |
| ten sam wiersz dla modułu: „Spróbuj ponownie” (`mod.retry`), choć to tylko link do Ustawień → Moduły | **C** | **NEW `set.home.check_modules`: „Sprawdź moduły” / “Check modules”** | nazwa mówiła co innego niż czynność (spis, różne nazwy 11) |
| kafel „Kreator pierwszego uruchomienia” `welcome-start` | bez zmian | | |

Liczby: 1 → 1 (gdy są wiersze: do 3); obwódka 1 → 0; G 1 → 0.

#### 9.1 Dostawcy (`supplierCard`, `pricesCard`, `githubCard`)
**Główny:** pierwsza karta (TME). Powód: zasada 0.1.

| Dziś | Po zmianie | Napis PL / EN | Powód |
|---|---|---|---|
| „Zapisz” submit `.btn.pri` w kartach TME, Mouser, GitHub | pierwsza karta **G**; reszta **C** | `card.save` | |
| „Sprawdź połączenie” `sup-test` `.btn` | **C** | `set.sup.test` | |
| „Wyłącz”/„Włącz” `sup-enable` `.btn.quiet` | **C** przełącznik `aria-pressed`, stały napis | **NEW `set.sup.on`: „Włączony” / “Enabled”** (`set.sup.enable`/`disable` przestają być używane tu i w `mod-enable`) | reguła 5 |
| GitHub: „Usuń” `gh-remove` `.btn.quiet` | **C danger** z `trash`, `confirmTap` bez zmian; w stopce po lewej | **NEW `pw.gh_remove`: „Usuń klucz” / “Delete key”** | |
| GitHub: „Sprawdź” `gh-test` `.btn` | **C** | **„Sprawdź połączenie”** (`pw.gh_test` zmieniony; to samo co `set.sup.test`) | jedna nazwa |
| „Gdzie szukać cen”: `price-up` `.btn.quiet.icon` z tekstem „↑” | **I** z ikoną `arrow-up` (NEW), aria+tip `card.arrange_up` „Wyżej” | | znak w napisie zakazany |
| `price-off` „Nie używaj” / `price-on` „Używaj” | **S**: jeden **C** przełącznik „Używaj”, `aria-pressed`; naciśnięty woła `price-off`, nienaciśnięty `price-on` | `set.prices.on` „Używaj” (`set.prices.off` przestaje być używany) | reguła 5 |

Liczby (1440): z napisem 17 → 17; obwódka 7 → 0; G 3 → 1.

#### 9.2 Asystent AI (`assistantCard`, `engineCard`, `chatCard`, `scheduleCard`)
**Główny:** „Moje instrukcje” (pierwszy formularz).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Pokaż”/„Ukryj” `ai-base` `.btn.ghost` | **S** → nagłówek karty „Instrukcje bazowe” staje się rozwijanym (wzór `.disc`, `aria-expanded`); `data-act="ai-base"` zostaje | `set.ai.base`; `set.ai.show/hide` nieużywane | zmieniający się napis |
| „Zapisz” `ai-user` | **G** | `card.save` | |
| „Zapisz” `ai-engine`, `ai-key`, `chat-settings`, `chat-prices`, `ai-schedule` | **C** (5) | | |
| „Usuń klucz” `ai-key-clear` `.btn.ghost`, `confirmTap` | **C danger**, `trash`; stopka formularza klucza [Usuń klucz] `grow` [Zapisz] | `ast.api_key_clear` | |
| `<input type=checkbox>` (czat włączony, wstrzymaj itd.) i pola | bez zmian | | |

Liczby: z napisem 8 → 8; obwódka 8 → 0; G 6 → 1.

#### 9.3 Moduły stołu (`modules.js`, `kicadCard`)
**Główny:** „Dodaj stanowisko” tylko wtedy, gdy nie ma żadnego sparowanego stanowiska; inaczej **C** (zasada zastępstwa).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Dodaj jako kamerę” / „Użyj jako drukarki etykiet” / „Dodaj jako tester układów” `bench-assign` `.btn`/`.btn.pri` (pri dla podpowiedzi) | **C** (wszystkie); podpowiedzianie przez kolejność (podpowiedziane pierwsze) | bez zmian | główne w każdym wierszu urządzenia |
| „To jest tester układów”, „To jest DL24” `bench-assign` `.btn.quiet` | **C** | bez zmian | |
| „Usuń” `bench-unassign` `.btn.quiet` | **C** | **„Odepnij” / “Unassign”** (`bench.remove_dev`) | „Usuń” zarezerwowane dla kasowania |
| „Odłącz stanowisko” `bench-forget` `.btn.quiet.danger-text` | **C danger**, `trash`, `confirmTap` z etykietą `bench.forget_sure` (zostaje), w `row end` | `bench.forget` | |
| „Dodaj stanowisko” `bench-code` `.btn.pri` z `plus` | **G** gdy brak stanowisk, inaczej **C** | `bench.add` | |
| „Moduły bez stanowiska (stary sposób…)” `mod-old` `.btn.quiet` | **S** → nagłówek rozwijany (`aria-expanded`), skrócony napis | **„Stary sposób: adres i klucz” / “Old way: address and key”** (`bench.old_show`; `bench.old_hide` nieużywany) | |
| stary sposób: „Zapisz” `module` ×n, „Włącz/Wyłącz” `mod-enable`, „Pokaż klucz” `mod-pairing` | „Zapisz” **C**; `mod-enable` **C** przełącznik „Włączony” (`set.sup.on`); „Pokaż klucz” **C** | `mod.pairing_show` | |
| „Odśwież”/„Zainstaluj biblioteki” `kicad-install` `.btn` z `file` | **C** | bez zmian | |

Liczby: z napisem 7 → 7; obwódka 2 → 0; G 1 → 0–1.

#### 9.4 Magazyn (`storageCard`, `boxNamingCard`, `boxCodesCard`, `sectionsCard`, `categoriesCard`, `approxCard`)
**Główny:** „Zapisz” formularza „Pudełka odzysku” (pierwszy na stronie).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Dodaj pudełko odzysku” `recbox-add` `.btn` z `plus` | **C** | `rec.add_box` | |
| „Usuń ostatnie pudełko” `recbox-remove` `.btn.quiet` | **C** (nie kasuje danych: zmienia listę przed „Zapisz”) | `set.store.remove_last` | |
| „Zapisz” `recbox-save` `.btn.pri` | **G** | `card.save` | |
| „Zapisz” `inv-levels`, `inv-codes`, `inv-approx`, `inv-sec` ×3, `inv-cat-rename/move/section` | **C** | | siedem głównych naraz |
| `inv-sec-del` `.btn.ghost` z `trash` | **I** `trash`, klasa (a) + `undoToast` (już jest) | `set.sec.delete` (aria+tip) | |
| „Dodaj dział” `inv-sec-new` `.btn` z `plus` | **C** | `set.sec.add` | |
| „Dodaj kategorię” `inv-cat-mode new` `.btn.quiet` z `plus` | **C** | `set.inv.new` | |
| formularz nowej kategorii: „Anuluj” `inv-cat-mode ""`, „Dodaj kategorię” pri | [Anuluj `.btn.quiet`][**C** Dodaj kategorię] | `set.inv.create` | G jest już wyżej |
| tryby wybranej kategorii: „Zmień nazwę”, „Przenieś do…”, „Scal z…”, „Dział: …” `inv-cat-mode` `.btn`/`.on` | **S** → jeden `.seg` (wybór jednego z czterech trybów) | bez zmian | to przełącznik trybu |
| podformularze: „Przenieś”, „Scal” | **C** (klasa (a): `undoToast`, już jest) | `set.inv.move_here`, `set.inv.merge_go` | |
| „Cofnij” `inv-undo` `.btn.quiet` w **dwóch** kartach (kategorie, działy) | **— dubel**: wszystkie zapisy ustawień magazynu wołają `undoToast(…, out)` (jak `inv-cat-merge`); wiersze `undoLine()` znikają | `hist.undo` w dymku | ta sama partia pokazywana dwa razy |
| wiersze `inv-cat` `.catrow` | bez zmian (lista) | | |

Liczby: z napisem 11 → ≈11; obwódka 9 → 0; G 7 → 1.

#### 9.5 Dane i kopie (`dataCards`)
**Główny:** „Pobierz kopię teraz”.

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Pobierz kopię teraz” `<a class="btn pri lg">` | **G**, bez `.lg` | `set.data.download` | |
| „Eksport CSV” `<a class="btn lg">` | **C**, bez `.lg` | `set.data.csv` | |
| „Pobierz” `<a class="btn quiet">` przy kopii na serwerze | **C** | `set.data.get` | |
| „Przywróć z pliku…” `label.btn` | **C** | bez zmian | |
| po wyborze pliku: „Anuluj” `restore-cancel` ghost, „Przywróć” `.btn.danger` submit | [**danger** Przywróć (`trash`→ **ikona `recycle`**? nie: bez zmiany ikony, `trash`) ] `grow` [Anuluj]; klasa (c) z słowem „PRZYWRÓĆ” | `set.data.restore_go` | zasada 3 |

Liczby: 3 → 3; obwódka 3 → 0; G 1 → 1.

#### 9.6 Wygląd i język (`lookCard`)
Same `.seg` (język, motyw, „A”/„A” → z `aria-label`, tryb „przy stole”, aparat) — **0 przycisków, 0 G**. Język dubluje szynę (EN/PL): zostaje celowo (skrót w szynie), kanoniczne miejsce to ta strona.

#### 9.7 Menu wspólne ustawień
Brak menu ⋯ na stronach Ustawień (żadna sekcja nie ma ≥2 rzadkich czynności).

---

### 10. Sztuka — `#/unit/A1` (`units.js:186`) i okna

**Po co:** zmienić stan sztuki i zobaczyć pomiary; **brak G** (stan to `.seg`).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| `.seg` stanu `unit-status` ×5 | bez zmian | | |
| „Edytuj” `unit-edit` `.btn` z `edit` | **C** | `unit.edit` | |
| „Etykieta” `unit-label` `.btn` z `tag` | **C** | `unit.label` | |
| „Historia zmian” `<a class="btn ghost">` | **M** (⋯ sztuki) | `card.history` | |
| „Usuń sztukę” `unit-delete` `.btn.danger` | **M** (⋯ sztuki), na dole, klasa (a) + „Cofnij” | `unit.delete` | |
| „Usuń pomiar” `unit-m-delete` `.btn.quiet` z `trash` w każdym pomiarze | **I** `trash`, klasa (a) | `unit.m_delete` (aria+tip) | |
| plik pomiaru `<a class="btn ghost">` z `file` | **C** | bez zmian | |
| `select` miejsca i modelu | bez zmian (pola) | | |
| okno `unit-edit`: [Anuluj][Zapisz pri] | stopka wg część (b) | | |
| okna `unit-new`, `unit-add-many` | **zob. część (d), „Karta części i Szukaj”** (scalone w „Dodaj sztuki…”) | | |

**Menu `MENUS['unit-more']`** („Więcej: sztuka” NEW `menu.more_unit`): „Historia zmian” (`clock`, link `#/history/part/{id}`); separator; „Usuń sztukę” (`trash`, danger, klasa **(a)**, zwykła pozycja z „Cofnij”).
Liczby: z napisem 6 → 2 (+⋯); obwódka 5 → 0; G 0. Telefon: [Edytuj][Etykieta][⋯] w jednym wierszu (dziś „Usuń sztukę” na 360 px stoi w 3. wierszu, pod przyciskiem czatu).

---

### 11. Powitanie — `#/welcome` (`welcome.js`)
**G = „Dalej”** (ostatni krok „Zacznij”).

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| „Pomiń” `welcome-next` `.btn.quiet` (nagłówek) | **— dubel** „Dalej” (ta sama akcja; na ostatnim kroku nic nie robi) | | |
| „Wstecz” `backBtn` | **C** | `common.back` | |
| „Zrobię to później” `welcome-later` `.btn.quiet` | **C** | bez zmian | |
| „Dalej”/„Zacznij” `.btn.pri` | **G** | | |
| krok 2 „Otwórz ustawienia asystenta”, krok 3 „Wpisz klucze”, krok 4 „Dodaj pierwszą część” i „Wpisz ręcznie” (`empty.type`) | **C** (linki) | bez zmian | G kroku jest „Dalej” |
| `.seg` języka `lang` | bez zmian | | |

Liczby: 3–4 → 3; obwódka 1 → 0; G 1 → 1.

### 12. Powłoka (`hub.js`, `core.js`)

| Element (plik:linia) | Dziś | Po zmianie |
|---|---|---|
| „Dodaj” `<a class="btn addbtn">` w górnym pasku `hub.js:291` | obwódka, 44 px | **C** z `plus`, 32 px; zostaje (skrót globalny; ukryty ≤700 px jak dziś). Dubel z szyną „Do dodania” i zakładką „Dodaj” zostaje celowo: trzy miejsca nawigacji, różne nazwy: pasek = czynność, szyna = kolejka z licznikiem |
| zwijanie szyny `rail` `.btn.quiet.icon.railbtn` | 36 px | **I** `fold`, `aria-pressed` (jest), 32 px |
| `.prefs`: „EN”/„PL” + motyw `theme` | przyciski 40 px | „EN|PL” jako `.seg`; motyw **I** `theme` |
| dolne zakładki `.tab` ×5 | bez zmian (to pasek nawigacji) | |
| „Więcej” `more-menu` (telefon) | otwiera okno z wierszami `.pick` | **bez zmian** (to wyrzutnia ekranów, nie czynności); NIE używa komponentu `#menu` |
| dymek: „Cofnij”/„Przenieś” `.btn.act`, × `toast-close` `.btn.quiet` | | **C quiet** w odwróconych kolorach, × → **I** (`.btn.quiet.icon`) |
| ramka okna: × `.btn.quiet.icon.x`, „Wstecz” `backBtn` | 44 px | **I** (×), **C** (Wstecz); rozmiary ze zmiennych |
| pasek „Odrzucić zmiany?” `.discard` | „Odrzuć zmiany” `.btn.danger`, „Wróć do edycji” `.btn.pri` | [**danger** Odrzuć zmiany, bez ikony] `grow` [**G** Wróć do edycji] (bezpieczny wybór ma fokus — jak dziś) |
| „Wyczyść” `clear` w polu szukania | | **I** `close` |
| link „stary interfejs” `.oldlink` | link | bez zmian |

Telefon: pasek `.discard` jest u góry okna, nie koliduje z czatem; dymki wyżej nad `.actbar` (`hub.css:1232`) — bez zmian.

### 13. Czat — panel (`chat.js`)

**Po co:** zadać pytanie → **G = „Wyślij”**. „Zrób” jest głównym **karty potwierdzenia**, nie panelu.

| Dziś | Po zmianie | Napis | Powód |
|---|---|---|---|
| `chat-new` `.btn.quiet.icon` z `plus` | **I** 32/36 px | „Nowa rozmowa” | wyjątek `width:40/44` usunięty |
| `chat-list` `.btn.quiet.icon` z `clock` (po otwarciu listy aria „Wróć do rozmowy”, ikona ta sama) | **I**; ikona zmienia się na `back` w trybie listy | „Wcześniejsze rozmowy” / „Wróć do rozmowy” | ikona zgodna z czynnością |
| `chat-close` `.btn.quiet.icon` z `close` | **I** | „Zamknij czat” | |
| `chat-send` `.btn.pri.icon` (ikona `send`, bez napisu) | **G z napisem**: `send` + „Wyślij” | `chat.send` (widoczny) | ikona nigdy nie jest głównym |
| `chat-stop` `.btn.icon` (`stop`) | **G** w stanie odpowiedzi (zastępuje „Wyślij”), ikona+napis | „Zatrzymaj” (`chat.stop`) | reguła zastępstwa |
| „Uwaga do tego ekranu” `chat-note` `.chat-quiet.chat-notebtn` (28 px) | **C** | `chat.note_open` | |
| `chat-note-off` `.chat-x` | **I** `close` | `chat.note_cancel` | |
| „Zapytaj mocniejszy model” `chat-stronger` `.chat-quiet` | **C** | `chat.stronger` | |
| karta: „Zrób” `chat-confirm` `.btn.pri` | **G karty** | `chat.card.do` | |
| karta: „Nie” `chat-reject` `.btn` | **C** | `chat.card.no` (bez zmian) | |
| karta: „Cofnij” `chat-undo` `.btn` | **C** | `chat.card.undo` | |
| karta: „Otwórz zgłoszenie” `<a class="btn">` | **`.linkish`** z `next` | `chat.card.issue` | zewnętrzne przejście |
| „Spróbuj ponownie” `chat-retry` `.btn` | **C** | `chat.retry` | |
| „Ustawienia asystenta” `<a class="btn">` w polu wyłączonego czatu | **`.linkish`** z `gear` | `chat.off.settings` | |
| `chat-pick` `.chat-conv` (lista rozmów) | wiersze listy | | |
| `chat-fab` | **BEZ ZMIAN** | | |

Telefon: panel pełnoekranowy; „Wyślij” w wierszu z polem (80 px, pole zwęża się); FAB schowany pod panelem.

### 14. Viewer (`viewer.js`)
Zero przycisków (płótno: kółko, przeciąganie, klawisze); przyciski powiększenia stoją w `cam-live.js`, `cam-photos.js`, `cam-recovery.js`, `cam-window.js` — opisane w 15. **Bez zmian.**

### 15. Moduły stołu — tylko hierarchia i napisy

Rozmiar: „zachowują 44 px wprost” **całe kontenery** poniżej; **tryb „przy stole” (`body.benchmode`) zostaje 56 px wszędzie.** Reszta ekranu modułu podlega zwykłym zasadom (32 px na myszy).

#### 15.1 Kamera — kontenery „keep size”
| Selektor | Co w środku |
|---|---|
| `#cam-tiles .camtile` | przełączniki kamer |
| `#cam-toolbar` (`.toolbar`) | narzędzia Z/C/W, powiększenie −/+/1:1, siatka, „Osobne okno” |
| `#cam-controls` | ruch (pad ▲◀▶▼, kroki), zoom, tryb/ostrość, presety i „zapisz bieżące”, ekspozycja, obrót |
| `#cam-strip` | „Zdjęcie”/shutter, „Wgraj”, „Do odzysku”, „Do Dodaj”, „Ujęcie”, miniatury, „Wszystkie zdjęcia ›” |
| `#cam-peek` | panel ekspozycji i obrazu (suwaki, „Domyślne”, „Zamknij”) |
| `.statusbar #cam-undo` | cofnięcie ostatniego zdjęcia |
| `.winbar .btn` w `cam-window.html` | −, 1:1, +, siatka okna podglądu |
| `.activec .btn` (Odzysk, `cam-recovery.js:116-119`) | „Wyjęte ✓ Enter”, „Pomiń”, „Do torebki”, „Usuń pytanie”: powtarzane przy każdym elemencie, z lutownicą w ręku (pytanie 5) |

**Zwykłe zasady** (nie live): `#cam-tiles > a.btn` „Dodaj kamerę”; `say()` w pasku stanu („kopiuj”, „wyślij do Dodaj”, „otwórz”); `cam-log`; cała lista zdjęć (`cam-photos.js`: „Wgraj zdjęcia”, „Wyczyść filtry”, `.selbar`, „Kosz”, „Otwórz katalog”, „Opróżnij kosz”, „Przywróć”); szczegół zdjęcia (`detailTop`, `detailTools`, `detailSide`); Odzysk poza `.activec` (lista płytek, „Podsumowanie dnia”, „Dodaj płytkę”, `.toolbar`, „Usuń płytkę z odzysku”, „Zapisz do analizy AI”, „Odwołaj”); Ustawienia kamery w całości.

#### 15.2 Kamera — zmiany kind/napis
| Kontrolka (plik:linia) | Dziś | Po |
|---|---|---|
| `cam-shoot` shutter | `.btn.pri.big` | **BEZ ZMIANY** (G) |
| `cam-wz`, `cam-newboard`, label „Wgraj” `.btn.stack` | zwykłe | **C**, bez zmian rozmiaru; glify „⇪”, „+” w `.stack` zostają (szerokość) |
| `cam-copy`, `cam-send`, `cam-open` w `say()` | napisy małą literą | **C quiet**: „Kopiuj”, „Wyślij do Dodaj”, „Otwórz” (`cam.copy`, `cam.send_add`, `cam.open` — zmienione wartości) |
| `cam.to_add` „Do Dodaj (asystent rozpozna)” | 4 słowa | **„Do Dodaj” / “To Add”** (dopisek do `data-tip`); `cam.to_add_sub` zostaje |
| `cam-preset-save` „+ zapisz bieżące” (znak w treści) | | **C**: „Zapisz bieżące” z ikoną `plus` (`cam.preset_save` zmieniony; kontener keep) |
| detal zdjęcia: [Płytka do odzysku][Do Dodaj][Do projektu][Ujęcie do #n][⇩ Pobierz][Do kosza] — 6 przycisków | **G** „Do Dodaj” (czynność tego ekranu); „Do projektu” **C**; „Płytka do odzysku”/„Otwórz w odzysku” **M**; „+ Ujęcie do #n” **M**; „⇩ Pobierz” **M**; „Do kosza” **M** (na dole, **(a, kamera)**, danger, bez znaku w napisie) |
| `cam-del-sel`, `cam-del-one` `.btn.danger` „Do kosza” | | **C danger** + `trash` |
| `cam-trash-empty` `.btn.danger` | | **C danger** + `trash`, `confirmTap` **(b)** (jak dziś, odporny na `quiet()`) |
| `cs-remove` `.btn.danger` | | **C danger** + `trash`, **(b)** |
| `cs-preset-del` „×” `.btn.quiet.icon` | | **I** `trash` **(b)** |
| ustawienia kamery: „Zapisz”, „Zmień”, „Zapisz siatkę” `.btn.pri` | 3 główne | pierwszy formularz w kolejności DOM **G**, reszta **C** (zasada 0.1) |
| `cs-move` „▲”/„▼” | znaki | **I** z ikonami `arrow-up` (NEW) i `arrow-down` (NEW; to nie sterowanie na żywo) |
| ekran Odzysk: „✏ Zapytaj o element Q” | znak | napis „Zapytaj o element”, ikona `edit` (poza `.activec`) |

Menu: `MENUS['photo-more']` („Więcej: zdjęcie” NEW `menu.more_photo`): „Płytka do odzysku” / „Otwórz w odzysku” (`recycle`), „Ujęcie do #n” (`plus`, gdy dostępne), „Pobierz” (`file`, link), separator, „Do kosza” (`trash`, danger, **(a, kamera)** — od razu, „Cofnij” w pasku kamery).

#### 15.3 Tester układów (`tester.js`) — kontenery „keep size”
`.tstgrid .btn.teal.big` (Rozpoznaj układ / Testuj / Zmierz), `.tlive` (Przerwij), `.tsummary` (Zmień, powtórz), `.chip.tdev` (wybór Mega/T48), `.seg` kart i pinów (`tst-tab`, `tst-pins`). **Zwykłe zasady:** `.tsettings` („Zbadaj”, „Wgraj firmware”, „Wczytaj bibliotekę”), karta pamięci (`tst-memdl`, `tst-memsize`), „Przełącz na T48”, wiersze `.hitrow`, `tlink`.
Kind: `.btn.teal` zostaje głównym modułu (jeden naraz); nic nie zmieniam w rozmiarach. Napisy (repo `ic-tester/host/ictester/i18n/pl.json`): `ui.comp.ic_details` „Szczegóły rozpoznania (…) →” → „Szczegóły rozpoznania” + ikona `next`; `ui.fw.btn` „Wgraj firmware do Megi” → „Wgraj firmware”; `ui.mem.write_btn` „Zrób próbę z zapisem” → „Próba z zapisem”; `tst.reload` → „Wczytaj bibliotekę”. Okna `tst-confirm`: stopka [danger „Wgraj”/„Zapisz do kości” z `trash`→ bez ikony, to czynność urządzenia (klasa d)] `grow` [Anuluj]; zasada 3.

#### 15.4 Tester akumulatorów (`battery.js`) — kontenery „keep size”
`[data-form="bat-start"] > .row.wrap` (Test szybki, Pełny test, Testuj mimo to), `[data-form="bat-src"] .btn` (start pomiaru, Kabel wzorcowy), `.card > .row.wrap:has(> [data-act="bat-stop"], > [data-act="bat-clear"])` (Zatrzymaj test, Następny test), `.seg[role=tablist]` (tryby), `[data-act="bat-detect"]`. **Zwykłe zasady:** „Wybierz/Zmień typ” i „Zmień model” (`bat-type`, `bat-model`), `bat-sd-start`/`bat-sd-check`, `bat-pack`, „Karta sztuki”, okna `bat-type`, `bat-model`, `bat-stop` (stopka: [danger „Zatrzymaj test”] `grow` [Anuluj], klasa d).
Kind: `bat-sd-check` `.btn.pri` (gdy termin) → **C** (jeden główny „Pełny test pojemności”); `bat-force` ghost → **C**; „Zatrzymaj test” `.btn.danger` zostaje (+ `trash`? **nie**: zatrzymanie nie kasuje; bez ikony). „Następny test” `.btn.pri` zostaje **G** w stanie po teście.

#### 15.5 Ekrany „moduł niedostępny” (`modules.js:25-44`) — zwykłe zasady
Nieustawiony: „Ustaw w Ustawieniach” **G**. Offline: „Spróbuj ponownie” `mod-retry` **G**; „Otwórz zdjęcia (kopia na hubie, n)” **C**; „Sprawdź adres” **`.linkish`** (nawigacja). Liczby: z napisem 3 → 3; obwódka 2 → 0; G 1 → 1.

### 16. Nieznany adres (`hub.js` `notfound`)
**G = „Szukaj części”** (jedyna czynność; `a.btn` → G). `notfound.back` „Wróć do szukania części” → **„Szukaj części” / “Find parts”** (nazwa jak w menu `nav.find`; rozwiązuje różne nazwy 2). Liczby: 1 → 1; obwódka 1 → 0.

---

### Końcowe zestawienia

#### (a) Duble rozwiązane (para → co zostaje)
1. „Edytuj” w nagłówku / w menu projektu / w bloku „Uwagi” → **„Edytuj” w wierszu tytułu**.
2. „Usuń projekt…” w oknie edycji / (nowe) → **menu ⋯ projektu** (okno edycji go nie ma).
3. „Wgraj plik” u góry bloku / na dole (z repozytorium) → **u góry w obu wariantach**.
4. „Użyj jako okładki” w bloku hlbb / „Użyj rysunku jako okładki” w oknie okładki → **okno okładki + ikona na rysunku** (`I`).
5. Chip „Tylko #n” + przycisk „Wszystkie części” → **sam chip z ×**.
6. „Pomiń” / „Dalej” w powitaniu → **„Dalej”**.
7. „Cofnij” w dwóch kartach magazynu (kategorie, działy) → **dymek `undoToast`**.
8. „Wyłącz/Włącz” (dostawcy, moduły) → **przełącznik „Włączony”**; „Nie używaj/Używaj” → **przełącznik „Używaj”**.
9. „Pokaż/Ukryj”, „Zwiń/Rozwiń wszystko”, „Najnowsze/Najstarsze…”, „Pokaż/Ukryj stary sposób” → **stały napis + stan**.
10. „Sprawdź” (GitHub) / „Sprawdź połączenie” → **„Sprawdź połączenie”**.
11. „Spróbuj ponownie” prowadzące do Ustawień → **„Sprawdź moduły”**.
12. „Dodaj” (pasek) / „Do dodania” (szyna) / „Dodaj” (zakładka) oraz EN/PL w szynie i w Wyglądzie → **zostają celowo** (nawigacja/skrót), zob. pytanie 3.

#### (b) Nowe i zmienione klucze i18n
**NEW**
| klucz | PL | EN |
|---|---|---|
| `menu.more_project` | Więcej: projekt | More: project |
| `menu.more_asm` | Więcej: montaż | More: assembly |
| `menu.more_unit` | Więcej: sztuka | More: unit |
| `menu.more_photo` | Więcej: zdjęcie | More: photo |
| `pb.arrange` | Ułóż bloki | Arrange blocks |
| `pb.arrange_bar` | Układasz bloki: przeciągnij uchwyt albo użyj strzałek. | Arranging the blocks: drag the handle or use the arrow keys. |
| `pb.arrange_done` | Zakończ układanie | Finish arranging |
| `pw.new_build_btn` | Dodaj egzemplarz | Add build |
| `pw.rev_note_aria` | Uwagi rewizji | Revision notes |
| `pw.photo_remove` | Usuń z projektu | Delete from project |
| `pw.link_remove_btn` | Usuń link | Delete link |
| `pw.gh_remove` | Usuń klucz | Delete key |
| `proj.import_go` | Importuj | Import |
| `set.sup.on` | Włączony | Enabled |
| `set.home.check_modules` | Sprawdź moduły | Check modules |
| `hist.undo_row` | Cofnij zmianę z {when} | Undo the change from {when} |

**CHANGED**
| klucz | PL przed → po | EN przed → po |
|---|---|---|
| `pick.open` | Zbieram → Zbieram części | (bez zmiany: Pick parts) |
| `proj.more` | Więcej działań projektu → Więcej: projekt | More project actions → More: project |
| `proj.line_more` | Powiąż, edytuj albo usuń tę pozycję → Edytuj pozycję | Link, edit or delete this line → Edit line |
| `proj.unlink` | Odepnij — dopasuj znowu po nazwie → Odepnij część | Unlink — match by name again → Unlink part |
| `pw.draft` | Poproś asystenta o rozpisanie → Rozpisz z asystentem | Ask the assistant to draft it → Draft with the assistant |
| `pw.move` | Przenieś pliki do repozytorium ({n}) → Przenieś pliki ({n}) | Move {n} files into the repository → Move files ({n}) |
| `pw.mark_ordered` | Oznacz płytkę jako zamówioną → Oznacz jako zamówioną | Mark PCB ordered → Mark as ordered |
| `pw.rev_record` | Zapisz → Zapisz rewizję | Save → Save revision |
| `pb.reset` | Przywróć domyślny układ bloków → Przywróć układ bloków | Restore the default box layout → Restore block layout |
| `pw.gh_test` | Sprawdź → Sprawdź połączenie | Test → Check the connection |
| `bench.remove_dev` | Usuń → Odepnij | Delete → Unassign |
| `bench.old_show` | Moduły bez stanowiska (stary sposób: adres i klucz) → Stary sposób: adres i klucz | …→ Old way: address and key |
| `notfound.back` | Wróć do szukania części → Szukaj części | Back to Find parts → Find parts |
| `cam.copy` / `cam.send_add` / `cam.open` | kopiuj / wyślij do Dodaj / otwórz → Kopiuj / Wyślij do Dodaj / Otwórz | copy / send to Add / open → Copy / Send to Add / Open |
| `cam.to_add` | Do Dodaj (asystent rozpozna) → Do Dodaj | To Add (assistant recognises) → To Add |
| `cam.preset_save` | zapisz bieżące → Zapisz bieżące | save current → Save current |
Klucze przestające być używane (zostają w plikach dla testu zgodności): `proj.state`‑nie; `pb.unfold_all`, `hist.newest_first`, `set.sup.enable/disable` (w tych miejscach), `set.prices.off`, `set.ai.show/hide`, `bench.old_hide`, `set.inv.undo_hint`, `welcome.skip`.

#### (c) Czynności i okna usunięte lub scalone (dla dziennika zgodności)
| nazwa | powód | gdzie dostępne | propozycja |
|---|---|---|---|
| `proj-more` (okno) | zastąpione menu | menu `project-more` (`data-act` zostaje jako alias) | P3.11 |
| „Edytuj” w menu projektu i w bloku Uwagi | dubel | wiersz tytułu | P3.12 |
| „Usuń projekt…” w oknie `proj-form` | przeniesione do menu | menu `project-more` | P3.11 |
| „Wgraj plik” (dół bloku z repozytorium) | dubel | nagłówek bloku | P3.12 |
| `cover-set` w bloku hlbb (przycisk z napisem) | dubel | ikona na rysunku + okno okładki | P3.14 |
| `hist-undo` (przycisk z napisem) | wzór wiersza | ikona `undo` w wierszu | P3.14 |
| `hist-all` (przycisk) | scalone z chipem | chip z × | P3.12 |
| `welcome-next` jako „Pomiń” | dubel | „Dalej” | P3.12 |
| `inv-undo` (linijka w kartach) | dubel | `undoToast` + Historia | P3.12 |
| `price-off`/`price-on` jako dwa przyciski | jeden przełącznik | „Używaj” | P3.12 |
| `ai-base` „Pokaż/Ukryj” | nagłówek rozwijany | nagłówek karty | P3.15 |
| `mod-old` jako przycisk | nagłówek rozwijany | | P3.15 |
| `asm-upload`/`asm-svg` w nagłówku | do menu | menu `asm-more` | P3.11 |
| `inv-cat-mode` ×4 jako przyciski | `.seg` | | P3.12 |
| ukryte do trybu układania: `pb-wide`, `data-pdrag` | P3.14 | tryb „Ułóż bloki” | P3.14 |
| `cam` szczegół: „Pobierz”, „Płytka do odzysku”, „Ujęcie do #n”, „Do kosza” | rzadkie | menu `photo-more` | P3.11 |
| `proj-state` itd. | bez zmian | | |

#### (d) Moduły stołu — kontenery „keep size” i lista zmian
- **Kamera:** `#cam-tiles .camtile`, `#cam-toolbar`, `#cam-controls`, `#cam-strip`, `#cam-peek`, `.statusbar #cam-undo`, `.winbar .btn` (`cam-window.html`), `.activec .btn` (Odzysk). **Zwykłe:** `#cam-tiles > a.btn`, `say()`, `cam-log`, cała galeria, szczegół zdjęcia, Odzysk poza `.activec`, Ustawienia kamery.
  Zmienione kind/napisy: tabela 15.2.
- **Tester układów:** `.tstgrid .btn.teal.big`, `.tlive`, `.tsummary`, `.chip.tdev`, `.seg` w `.tstgrid`/nagłówku. Zmiany: napisy 15.3 (4 klucze w repo `ic-tester`); okna `tst-confirm` wg zasady 3.
- **Tester akumulatorów:** `[data-form="bat-start"] > .row.wrap`, `[data-form="bat-src"] .btn`, `.card > .row.wrap:has(> [data-act="bat-stop"], > [data-act="bat-clear"])`, `.seg[role=tablist]`, `[data-act="bat-detect"]`. Zmiany: `bat-sd-check` pri→C, `bat-force` ghost→C.
- **`modules.js` ekrany „niedostępny”:** zwykłe zasady.
- **Pick (`#pick-cam .btn`)** i **Montaż (`.asm-step.cur .btn`)** — spoza listy modułów, ale z tego samego powodu zachowują rozmiar (pytania 5 i 4).

#### (e) Pytania do koordynatora (rekomendacja przy każdym)
1. **Główny w Ustawieniach = pierwszy formularz strony.** Alternatywa: formularz „brudny” (zmieniony) dostaje G dynamicznie. *Rekomendacja:* statyczne teraz, dynamiczne jako osobny etap (wymaga śledzenia zmian w formularzach, jest tylko dla okien).
2. **Historia bez G i z samymi ikonami „Cofnij”** (50 identycznych ikon). *Rekomendacja:* tak; powód: czytelność, brak obwódek; zabezpieczenie: aria z datą, podpowiedź i zdanie `hist.hint` nad listą. Wymaga własnej ikony `undo`.
3. **Dubel „Dodaj” (pasek) / „Do dodania” (szyna) / zakładka i EN/PL (szyna + Wygląd) zostają.** *Rekomendacja:* zostawić; to nawigacja i skrót, nie dwie czynności tego samego przycisku.
4. **Montaż: „Zrobione, dalej” zachowuje `.btn.big`/44 px** (lutownica w ręku), choć ekran nie jest modułem stołu. *Rekomendacja:* zachować; inaczej przy `body.benchmode` i tak będzie 56 px.
5. **Odzysk: `.activec .btn` jako „keep size”** (Wyjęte/Pomiń/Do torebki). *Rekomendacja:* zachować (Enter, ręce zajęte), cała reszta Odzysku zwykła.
6. **Wyślij w czacie z napisem** (reguła „ikona nigdy nie jest głównym”) zamiast samej ikony; panel jest wąski. *Rekomendacja:* z napisem „Wyślij”, bo reguła jest wiążąca i 80 px mieści się nawet na 360 px.
7. **„Usuń projekt…” wyjęte z okna edycji do menu ⋯** — osoba edytująca nie znajdzie go w oknie. *Rekomendacja:* tak (zasada 4: niebezpieczne w menu), ewentualnie krótka notka w oknie nie jest potrzebna.
8. **Ukrycie `pb-wide` i uchwytów bloków poza trybem „Ułóż bloki”** zmienia sposób przestawiania (dziś jednym ruchem). *Rekomendacja:* tak, jak karta części; układ jest zapamiętany, więc przestawia się go rzadko; strzałki na uchwycie działają tylko w tym trybie.

## P6.8 — ekran „Dodaj” na telefonie i wysyłanie zdjęć w tle (2026-11-26)

**Warunek telefonu** jest ten sam co w całym ekranie Dodaj i w arkuszu stylów: `(max-width: 700px)` (`PHONE` w `add.js`, ten sam zapis w `choose-photo.js`). Biurko (powyżej 700 px) zostaje bez zmian: cztery kafle (od P8D.5 bez „Zdjęcia z telefonu”, bo na komputerze robiło to samo co „Z galerii”): „Z galerii”, „Kamera stołu”, „Opisz tekstem”, „Wpisz ręcznie”.

**Telefon:**
- **Jeden główny przycisk „Zrób zdjęcie”** (`.btn.pri.big`, 56 px) w pasku `.actbar.addbar` przyklejonym nad dolnym paskiem kart (ten sam wzorzec co „Włóż do…” w Pudełkach): zostaje na ekranie, gdy kolejka pod nim rośnie, a przycisk czatu jest podniesiony ponad niego. Otwiera aparat od razu (`<input type=file accept="image/*" capture="environment">`; przy włączonym „Aparacie w aplikacji” — jak dotąd `phone-cam`).
- **Trzy ciche sposoby w jednym rzędzie** pod nagłówkiem: „Z galerii” (kilka zdjęć naraz), „Opisz tekstem”, „Wpisz ręcznie” — każdy otwiera to samo co kafel na biurku; każdy ma 44 px wysokości.
- **Bez „Kamery stołu”** — ani na ekranie Dodaj, ani w oknie „Skąd zdjęcie” (`choose-photo`): na telefonie okno ma tylko aparat tego urządzenia i plik. Okno „Zdjęcia ze stołu” (`choose-bench`) nadal otwierają wołający, którzy go chcą (projekty).

**Wysyłanie w tle.** Zdjęcie z aparatu albo galerii trafia od razu do kolejki wysyłania (`queuePhotos` w `outbox-hub.js`) i jest wysyłane po kolei, a osoba robi następne. Pod przyciskami pojawia się wiersz z miniaturą (ok. 112 px, robiona przez `createImageBitmap` poza głównym wątkiem, nigdy pełne 12 Mpx jako `<img>`), paskiem postępu i napisem „wysyłanie… 40%” → „wysłano” (i numer do napisania na torebce w powiadomieniu). **Okno rzeczy nie otwiera się samo** — zasłoniłoby przycisk następnego zdjęcia; rzecz otwiera się z wiersza w kolejce. Oryginał jedzie na serwer bajt w bajt (serwer nie ma być odbiorcą pomniejszonej kopii; wycinki i powiększenia dla asystenta biorą się z oryginału).

**Gdy wysyłanie się nie uda**, zdjęcie nie ginie: trafia do poczekalni telefonu (IndexedDB, ta sama co dotąd, `outbox.js`) z napisem „czeka na wysłanie” i przyciskiem „Ponów”; wysyła się też samo, gdy wraca sieć. Jeśli nawet poczekalnia jest niedostępna, wiersz zostaje na ekranie z „Ponów” i „Usuń”, a plik w pamięci. Przy zamykaniu karty, gdy coś jeszcze jedzie, przeglądarka pyta (`beforeunload`).

**Pozostałe zmiany tego kroku:** listy kolejki (pięć zapytań) przy zimnym otwarciu ładują się raz, a nie dwa razy (`add.asked`); `number()` w `i18n.js` używa jednego formatera na język zamiast budowania nowego przy każdym liczniku; podgląd zdjęć w formularzu ręcznym jest miniaturą, nie pełnym zdjęciem; na telefonie wiersze i karty poza ekranem mają `content-visibility:auto`.

**Zgodność ze starym interfejsem:** żaden `data-act` ani klucz i18n używany na biurku nie zniknął; `vf-add` i kafle zostają w kodzie biurka.
