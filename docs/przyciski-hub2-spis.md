# Spis przycisków HobbyLab Hub 2 (hub2) — stan PRZED etapem 3B

Stan na 2026-11-25. Dokument odpowiada na pytanie: jakie przyciski i klikalne elementy ma dziś nowy interfejs (`/hub2/`), jak wyglądają (klasa, wysokość) i które się dublują. Zastępuje `docs/spis-przyciskow-hub.md` w części dotyczącej hub2 (ten starszy opisuje zamrożony `/hub/`).

## Jak to powstało

1. Skrypt `scripts/buttons_hub.py` (tryb `--app hub2`) przeszedł przez żywy hub (`http://192.0.2.63:8091/hub2/`, prawdziwy magazyn) w Chromium, po polsku, w trzech rozmiarach: komputer 1440×900, telefon 390×844 (dotyk) i telefon 360×740 (tylko do sprawdzenia zasłaniania). Dla każdego ekranu i okna zapisał każdy widoczny element klikalny z napisem, podpowiedzią, `data-act`, klasami, rozmiarem i obliczonym wyglądem.
2. **Nic nie zostało zapisane.** Skrypt odrzuca każde żądanie inne niż odczyt i zapisuje, że to zrobił: w każdym przebiegu było **0** takich żądań. Klikał tylko czynności z listy `SAFE_ACTS_HUB2`, z których każdą przeczytałem w kodzie (`pwa/hub2/*.js`): otwiera okno, przełącza zakładkę albo zwija blok. Żadnego formularza nie wysłano. W modułach stołu otwierano tylko ekran początkowy i adresy zakładek kamery.
3. Kolumna „Co robi” pochodzi z czytania obsługi czynności w kodzie, nie z klikania. **ZAPIS** = zapisuje dane na serwerze, **SPRZĘT** = steruje urządzeniem stołu, **ASYSTENT** = zleca pracę asystentowi (też zapis). Opis „do uzupełnienia” oznacza czynność, której obsługi nie czytałem.

Odtworzenie: `uv run python scripts/buttons_hub.py --base http://192.0.2.63:8091 --out DIR --viewport desktop phone --inventory`.

### Klasy wyglądu

| Klasa | Znaczenie |
|---|---|
| pri | wypełniony kolorem akcentu (`.btn.pri`) |
| zwykły z obwódką | `.btn` z widoczną ramką ≥ 1 px (także `.btn.danger`) |
| quiet | `.btn.quiet` albo `.btn` bez ramki i bez wypełnienia |
| ghost | `.btn.ghost` |
| icon | przycisk bez napisu, tylko ikona (`.icon`) |
| chip / seg | `.chip`, `.chip-btn` / przycisk w grupie `.seg` (zakładki, przełączniki) |
| link | `<a>` bez klasy `.btn` |
| wiersz-wybór | `.pick` (wiersz listy wyboru w oknie) |
Pod klasą jest w małym druku pełna lista klas CSS elementu. Kolumny wysokości podają px (zakres, gdy wiersze listy mają różną).

## Zestawienie ekranów i okien

Liczby to wszystkie widoczne elementy klikalne w obszarze treści (z powtórzeniami wierszy listy). Liczby przycisków `.btn` (do porównań przed/po) są w `before-numbers.md`.

| Id (= nazwa zrzutu) | Hash | Co to | Elementów komp. | Elementów tel. |
|---|---|---|--:|--:|
| `find` | `#/find` | Szukaj: wyniki | 217 | 192 |
| `find-query` | `#/find?q=LM358` | Szukaj: wpisana fraza (LM358) | 41 | 16 |
| `find-cats` | `#/find?tab=cats` | Szukaj: zakładka Kategorie | 206 | 204 |
| `find-boxes` | `#/find?tab=boxes` | Szukaj: zakładka Pudełka | 253 | 251 |
| `find-check` | `#/find?list=check` | Szukaj: lista do sprawdzenia | 217 | 192 |
| `find-all` | `#/find?sec=all` | Szukaj: dział Wszystko | 218 | 193 |
| `sheet-find-peek` | `#/find` | Podgląd części w oknie (dotknięcie wiersza) (okno) | 47 | 39 |
| `card-430` | `#/part/430` | Karta części #430 (bogata) | 44 | 40 |
| `card-noloc` | `#/part/109` | Karta części #109 (leży poza pudełkiem) | 48 | 43 |
| `card-units` | `#/part/737` | Karta części #737 (z numerowanymi sztukami) | 48 | 44 |
| `card-holder` | `#/part/1596` | Karta części #1596 (rzecz ze środkiem) | 54 | 49 |
| `sheet-card-photos` | `#/part/430` | Karta: galeria zdjęć (okno) | 5 | 5 |
| `sheet-card-photo-src` | `#/part/430` | Karta: skąd zdjęcie (okno) | 6 | 6 |
| `sheet-card-cat` | `#/part/430` | Karta: zmiana kategorii (okno) | 39 | 39 |
| `sheet-card-fields` | `#/part/430` | Karta: Edytuj pola (okno) | 7 | 7 |
| `sheet-card-merge` | `#/part/430` | Karta: Scal z inną częścią (okno) | 3 | 3 |
| `sheet-card-delete` | `#/part/430` | Karta: Usuń część (potwierdzenie) (okno) | 4 | 4 |
| `sheet-card-review` | `#/part/430` | Karta: notatka dla asystenta (okno) | nie otwarto | nie otwarto |
| `sheet-card-inside-add` | `#/part/430` | Karta: Dodaj do środka (okno) | 4 | 4 |
| `sheet-card-inside-into` | `#/part/430` | Karta: Zamontuj w… (okno) | 3 | 3 |
| `sheet-card-unit-new` | `#/part/430` | Karta: Dodaj sztukę (okno) | 8 | 8 |
| `sheet-card-unit-many` | `#/part/430` | Karta: Dodaj kilka sztuk (okno) | 4 | 4 |
| `sheet-card-move` | `#/part/430` | Karta: Przenieś (wybór pudełka) (okno) | 101 | 101 |
| `sheet-card-measure` | `#/part/430` | Karta: Zmierz testerem (tylko otwarte) (okno) | 4 | 4 |
| `sheet-card-put` | `#/part/109` | Karta #109: Włóż do pudełka (wybór pudełka) (okno) | 101 | 101 |
| `units` | `#/unit/A1` | Sztuka A1 | 16 | 16 |
| `sheet-unit-edit` | `#/unit/A1` | Sztuka A1: edycja (okno) | 5 | 5 |
| `history-part` | `#/history/part/430` | Historia części #430 | 25 | 25 |
| `boxes` | `#/boxes` | Pudełka | 217 | 217 |
| `sheet-boxes-wizard` | `#/boxes` | Pudełka: kreator nowego pudełka (okno) | 12 | 12 |
| `box` | `#/box/499` | Strona pudełka | 181 | 181 |
| `box-cells` | `#/box/227` | Strona pudełka z przegródkami | 177 | 177 |
| `box-recovery` | `#/box/9` | Strona pudełka odzysku | 240 | 240 |
| `sheet-box-rename` | `#/box/499` | Pudełko: zmiana nazwy (okno) | 4 | 4 |
| `sheet-box-photo-src` | `#/box/499` | Pudełko: skąd zdjęcie (okno) | 6 | 6 |
| `sheet-box-find` | `#/box/499` | Pudełko: Znajdź w pudełku (okno) | 4 | 4 |
| `sheet-box-wizard` | `#/box/499` | Pudełko: kreator (nowe pod-pudełko) (okno) | 12 | 4 |
| `sheet-box-parent` | `#/box/499` | Pudełko: wybór nadrzędnego (okno) | 101 | 101 |
| `sort` | `#/sort` | Tryb sortowania | 996 | 996 |
| `sheet-sort-pick` | `#/sort` | Sortowanie: wybór pudełka (okno) | 101 | 101 |
| `add` | `#/add` | Dodaj: kolejka i propozycje | 40 | 40 |
| `add-item` | `#/add/item/809` | Dodaj: pozycja kolejki (okno rzeczy) (okno) | 18 | 18 |
| `sheet-add-text` | `#/add` | Dodaj: opis tekstem (okno) | 4 | 4 |
| `sheet-add-edit` | `#/add` | Dodaj: edycja propozycji (okno) | 16 | 16 |
| `sheet-add-reject` | `#/add` | Dodaj: odrzucenie propozycji (okno) | 4 | 4 |
| `sheet-add-approve-all` | `#/add` | Dodaj: zatwierdź wszystkie (okno) | 4 | 4 |
| `add-manual` | `#/add/manual` | Dodaj ręcznie | 23 | 5 |
| `sheet-manual-pick` | `#/add/manual` | Dodaj ręcznie: wybór pudełka (okno) | 101 | nie otwarto |
| `add-series` | `#/add/series` | Dodaj serię | 7 | 7 |
| `sheet-series-pick` | `#/add/series` | Dodaj serię: wybór pudełka (okno) | 101 | 101 |
| `recovery` | `#/recovery` | Odzysk | 350 | 349 |
| `projects` | `#/projects` | Projekty | 6 | 6 |
| `sheet-project-new` | `#/projects` | Projekty: nowy projekt (okno) | 4 | 4 |
| `board` | `#/project/4` | Projekt: układ tablicy (domyślny) | 121 | 112 |
| `project` | `#/project/4` | Projekt: układ klasyczny (okno) | 100 | 98 |
| `sheet-project-more` | `#/project/4` | Projekt: menu ⋯ (okno) | 6 | 6 |
| `sheet-project-cover` | `#/project/4` | Projekt: okładka (okno) | 5 | 5 |
| `sheet-project-link` | `#/project/4` | Projekt: nowe łącze (okno) | 5 | 5 |
| `project-pick` | `#/project/4/pick` | Projekt: zbieranie części | 5 | 5 |
| `assembly` | `#/project/4/assembly` | Projekt: mapa montażu | 5 | 5 |
| `shopping` | `#/shopping` | Lista zakupów | 30 | 30 |
| `assistant` | `#/assistant` | Asystent | 44 | 44 |
| `sheet-assistant-rateall` | `#/assistant` | Asystent: oceń wszystkie (okno) | 4 | 4 |
| `history` | `#/history` | Historia | 285 | 285 |
| `settings` | `#/settings` | Ustawienia: ekran główny | 8 | 8 |
| `settings-suppliers` | `#/settings/suppliers` | Ustawienia: suppliers | 25 | 19 |
| `settings-assistant` | `#/settings/assistant` | Ustawienia: assistant | 26 | 20 |
| `settings-modules` | `#/settings/modules` | Ustawienia: modules | 15 | 9 |
| `settings-storage` | `#/settings/storage` | Ustawienia: storage | 72 | 66 |
| `settings-data` | `#/settings/data` | Ustawienia: data | 12 | 6 |
| `settings-look` | `#/settings/look` | Ustawienia: look | 19 | 13 |
| `welcome` | `#/welcome` | Ekran powitalny | 5 | 5 |
| `camera` | `#/module/camera` | Moduł: kamera stołu (ekran startowy) | 56 | 56 |
| `camera-photos` | `#/module/camera/photos` | Moduł: kamera, zdjęcia | 432 | 432 |
| `camera-recovery` | `#/module/camera/recovery` | Moduł: kamera, odzysk | 4 | 25 |
| `camera-settings` | `#/module/camera/settings` | Moduł: kamera, ustawienia | 0 | 19 |
| `tester` | `#/module/tester` | Moduł: tester układów | 16 | 16 |
| `battery` | `#/module/battery` | Moduł: tester akumulatorów | 2 | 2 |
| `chat` | `#/find` | Panel czatu (otwarty) (okno) | 6 | 6 |
| `chat-list` | `#/find` | Panel czatu: lista rozmów (okno) | 16 | 16 |
| `notfound` | `#/nie-ma-takiego-ekranu` | Nieznany adres | 1 | 1 |
| `sheet-find-filters` | `#/find` | Okno Filtry (tylko telefon) (okno) | — | 19 |
| `sheet-more` | `#/find` | Okno Więcej (telefon) (okno) | — | 11 |
| `add-manual-1` | `#/add/manual` | Dodaj ręcznie, telefon: krok 1 (co to jest) | — | 5 |
| `add-manual-2` | `#/add/manual` | Dodaj ręcznie, telefon: krok 2 (okno) | — | 13 |
| `add-manual-3` | `#/add/manual` | Dodaj ręcznie, telefon: krok 3 (okno) | — | 5 |

## Wspólne elementy: menu boczne, górny pasek, dolne zakładki, przycisk czatu

Widoczne na każdym ekranie (komputer: menu boczne + górny pasek; telefon: dolne zakładki). Wysokości z ekranu Szukaj.

| Napis | Gdzie | Co robi | Klasa | wys. komputer | wys. telefon |
|---|---|---|---|--:|--:|
| HobbyLab hub nowy | menu boczne | przejście: `#/find` | link `brand` | 50 | — |
| „Zwiń albo rozwiń menu” (ikona) | menu boczne | zwija lub rozwija menu boczne (zapamiętane w przeglądarce) | icon `btn quiet icon railbtn` | 36 | — |
| Szukaj części 1584 | menu boczne | przejście: `#/find` | link `nav on` | 44 | — |
| Pudełka 98 | menu boczne | przejście: `#/boxes` | link `nav` | 44 | — |
| Do dodania 4 | menu boczne | przejście: `#/add` | link `nav` | 44 | — |
| Odzysk 44 | menu boczne | przejście: `#/recovery` | link `nav` | 44 | — |
| Projekty 2 | menu boczne | przejście: `#/projects` | link `nav` | 44 | — |
| Asystent | menu boczne | przejście: `#/assistant` | link `nav` | 44 | — |
| Historia | menu boczne | przejście: `#/history` | link `nav` | 44 | — |
| Kamera stołu | menu boczne | przejście: `#/module/camera` | link `nav` | 44 | — |
| Tester układów | menu boczne | przejście: `#/module/tester` | link `nav` | 44 | — |
| Tester akumulatorów | menu boczne | przejście: `#/module/battery` | link `nav` | 44 | — |
| EN | menu boczne | zmienia język interfejsu (zapamiętane w przeglądarce) | z obwódką (button) `` | 36 | — |
| PL | menu boczne | zmienia język interfejsu (zapamiętane w przeglądarce) | z obwódką (on) `on` | 36 | — |
| „Jasny / ciemny” (ikona) | menu boczne | przełącza jasny/ciemny motyw (zapamiętane w przeglądarce) | icon (z obwódką) `` | 36 | — |
| Ustawienia | menu boczne | przejście: `#/settings` | link `nav` | 44 | — |
| stary interfejs | menu boczne | otwiera plik / adres `/hub/#/find` | link `oldlink` | 16 | — |
| Asystent bez zleceń | górny pasek | przejście: `#/assistant` | link `sbi` | 44 | — |
| Dodaj | górny pasek | przejście: `#/add` | zwykły z obwódką `btn addbtn` | 44 | — |
| „Otwórz czat” (ikona) | przycisk czatu | otwiera lub zamyka panel czatu | icon (z obwódką) `chat-fab` | 52 | — |
| Szukaj | dolna zakładka | przejście: `#/find` | link `tab on` | — | 52 |
| Pudełka | dolna zakładka | przejście: `#/boxes` | link `tab` | — | 52 |
| 4 Dodaj | dolna zakładka | przejście: `#/add` | link `tab add` | — | 53 |
| Odzysk | dolna zakładka | przejście: `#/recovery` | link `tab` | — | 52 |
| Więcej | dolna zakładka | otwiera okno „Więcej” (telefon) | quiet (tab) `tab` | — | 52 |
| „Otwórz czat” (ikona) | przycisk czatu | otwiera lub zamyka panel czatu | icon (z obwódką) `chat-fab` | — | 44 |

## Ekrany i okna

### `find` — Szukaj: wyniki

Adres: `#/find`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Części 1542 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`on` | 40 | 44 | — |
| Narzędzia 19 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Drony FPV 23 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Wszystko 1584 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| **▸ 1542 części** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | to samo co „Drzewo” |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | 40 | — | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| Obudowa dowolna 1206 (266) 0402 (234) 0805 (227) 1/4 W (150) DO-41 (36) TO-92 (31) SOT-23 (24) DIP-8 (17) SOIC-8 (16) TO-220 (16) DIP-14 (13) DIP-16 (12) QFN (8) DO-35 (7) 0603 (6) LED 5 mm (6) LED 5050 (6) SOIC-16 (5) THT (5) DIP-6 (3) QFP-32 (3) SOT-223 (3) DIP-28 (2) LED 3 mm (2) QFP-48 (2) QFP-64 (2) SOIC-20 (2) SOIC-24 (2) SSOP-8 (2) TO-252 (2) DB-1 (1) DIP-24 (1) DIP-4 (1) DO-15 (1) QFP-128 (1) SOIC-14 (1) SOIC-28 (1) SSOP-14 (1) SSOP-16 (1) SSOP-28 (1) szkło osiowe (1) THT 5mm (1) TO-263 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Moduł wyzwalacza PD/QC z wyświetlac … (×60 wierszy) `cam.n_of` | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 80–144 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Moduł wyzwalacza PD/QC z wyświetlac … (×60 wierszy) `cam.n_of` | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 1 … (×60 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Pokaż jeszcze 60 `find.more` | pokazuje kolejną porcję wyników | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ LISTY ROBOCZE** | | | | | |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez pudełka 271” |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Do sprawdzenia 292” |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez datasheetu 1407” |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez oceny 270” |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez zdjęcia 128” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Kończy się 87” |
| **▸ SORTOWANIE** | | | | | |
| Tryb sortowania `sort.start` | przejście: `#/sort` | zwykły z obwódką <br>`btn` | 44 | — | — |
| **▸ KATEGORIE** | | | | | |
| Drzewo `find.tree_open` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | quiet <br>`btn quiet` | 44 | — | to samo co „Kategorie” |
| Rezystory 662 … (×14 wierszy) | filtr kategorii (zaznacz / odznacz) | quiet (wl) <br>`wl` | 44 | — | — |
| **▸ 1542 części** | | | | | |
| Filtry `find.filters` | otwiera okno filtrów (telefon) | zwykły z obwódką <br>`btn` | — | 44 | — |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez pudełka 271” |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Do sprawdzenia 292” |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez datasheetu 1407” |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez oceny 270” |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez zdjęcia 128” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Kończy się 87” |

### `find-query` — Szukaj: wpisana fraza (LM358)

Adres: `#/find?q=LM358`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Części 1 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`on` | 40 | 44 | — |
| Narzędzia 0 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Drony FPV 0 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Wszystko 1 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| **▸ 1 wynik dla „LM358”** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | to samo co „Drzewo” |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ LM358N** | | | | | |
| LM358N | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 23 | 47 | to samo co „LM358N” |
| **▸ M06 / 07** | | | | | |
| Otwórz `find.open` | przejście: `#/part/555` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | 40 | — | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| Obudowa dowolna DIP-8 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| LM358N #555 P240 M06/07 ~1 · kończy się `find.cat_title` | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 110 | to samo co „~1 · kończy się” |
| LM358N | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | to samo co „LM358N” |
| ~1 · kończy się `find.cat_title` | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | to samo co „LM358N #555 P240 M06/07 ~1 ·” |
| **▸ LISTY ROBOCZE** | | | | | |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez pudełka 271” |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Do sprawdzenia 292” |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez datasheetu 1407” |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez oceny 270” |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez zdjęcia 128” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Kończy się 87” |
| **▸ SORTOWANIE** | | | | | |
| Tryb sortowania `sort.start` | przejście: `#/sort` | zwykły z obwódką <br>`btn` | 44 | — | — |
| **▸ KATEGORIE** | | | | | |
| Drzewo `find.tree_open` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | quiet <br>`btn quiet` | 44 | — | to samo co „Kategorie” |
| Rezystory 662 … (×14 wierszy) | filtr kategorii (zaznacz / odznacz) | quiet (wl) <br>`wl` | 44 | — | — |
| **▸ 1 wynik dla „LM358”** | | | | | |
| Filtry `find.filters` | otwiera okno filtrów (telefon) | zwykły z obwódką <br>`btn` | — | 44 | — |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez pudełka 271” |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Do sprawdzenia 292” |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez datasheetu 1407” |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez oceny 270” |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez zdjęcia 128” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Kończy się 87” |

### `find-cats` — Szukaj: zakładka Kategorie

Adres: `#/find?tab=cats`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Części 1542 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`on` | 40 | 44 | — |
| Narzędzia 19 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Drony FPV 23 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Wszystko 1584 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| **▸ 1542 części** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | to samo co „Kategorie” |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ KATEGORIE: 23 · CZĘŚCI: 1542** | | | | | |
| Rezystory 662 … (×10 wierszy) | wybiera kategorię w drzewie (filtruje listę) | quiet (bt-link) <br>`bt-link` | 44 | 44 | — |
| Pokaż jeszcze 13 `find.more` | rozwija lub zwija całe drzewo kategorii | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | 40 | — | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| Obudowa dowolna 1206 (266) 0402 (234) 0805 (227) 1/4 W (150) DO-41 (36) TO-92 (31) SOT-23 (24) DIP-8 (17) SOIC-8 (16) TO-220 (16) DIP-14 (13) DIP-16 (12) QFN (8) DO-35 (7) 0603 (6) LED 5 mm (6) LED 5050 (6) SOIC-16 (5) THT (5) DIP-6 (3) QFP-32 (3) SOT-223 (3) DIP-28 (2) LED 3 mm (2) QFP-48 (2) QFP-64 (2) SOIC-20 (2) SOIC-24 (2) SSOP-8 (2) TO-252 (2) DB-1 (1) DIP-24 (1) DIP-4 (1) DO-15 (1) QFP-128 (1) SOIC-14 (1) SOIC-28 (1) SSOP-14 (1) SSOP-16 (1) SSOP-28 (1) szkło osiowe (1) THT 5mm (1) TO-263 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Moduł wyzwalacza PD/QC z wyświetlac … (×60 wierszy) `cam.n_of` | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 80–144 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Moduł wyzwalacza PD/QC z wyświetlac … (×60 wierszy) `cam.n_of` | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 1 … (×60 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Pokaż jeszcze 60 `find.more` | pokazuje kolejną porcję wyników | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ 1542 części** | | | | | |
| Filtry `find.filters` | otwiera okno filtrów (telefon) | zwykły z obwódką <br>`btn` | — | 44 | — |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | chip (z obwódką) <br>`chip fchip` | — | 36 | to samo co „Wyniki” |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |

### `find-boxes` — Szukaj: zakładka Pudełka

Adres: `#/find?tab=boxes`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Części 1542 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`on` | 40 | 44 | — |
| Narzędzia 19 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Drony FPV 23 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Wszystko 1584 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| **▸ 1542 części** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | to samo co „Pudełka” |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | 40 | — | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| Obudowa dowolna 1206 (266) 0402 (234) 0805 (227) 1/4 W (150) DO-41 (36) TO-92 (31) SOT-23 (24) DIP-8 (17) SOIC-8 (16) TO-220 (16) DIP-14 (13) DIP-16 (12) QFN (8) DO-35 (7) 0603 (6) LED 5 mm (6) LED 5050 (6) SOIC-16 (5) THT (5) DIP-6 (3) QFP-32 (3) SOT-223 (3) DIP-28 (2) LED 3 mm (2) QFP-48 (2) QFP-64 (2) SOIC-20 (2) SOIC-24 (2) SSOP-8 (2) TO-252 (2) DB-1 (1) DIP-24 (1) DIP-4 (1) DO-15 (1) QFP-128 (1) SOIC-14 (1) SOIC-28 (1) SSOP-14 (1) SSOP-16 (1) SSOP-28 (1) szkło osiowe (1) THT 5mm (1) TO-263 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Z20 Z20 KLASER R1206 185 części … (×238 wierszy) | przejście: `#/box/647` | link <br>`boxrow` | 56 | 56 | — |
| bez pudełka Bez pudełka 271 części | przejście: `#/sort` | link <br>`boxrow` | 56 | 56 | — |
| **▸ 1542 części** | | | | | |
| Filtry `find.filters` | otwiera okno filtrów (telefon) | zwykły z obwódką <br>`btn` | — | 44 | — |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | chip (z obwódką) <br>`chip fchip` | — | 36 | to samo co „Wyniki” |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | — |

### `find-check` — Szukaj: lista do sprawdzenia

Adres: `#/find?list=check`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Części 292 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`on` | 40 | 44 | — |
| Narzędzia 11 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Drony FPV 19 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Wszystko 322 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| **▸ 292 części** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | to samo co „Drzewo” |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | 40 | — | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| Obudowa dowolna SOT-23 (23) 1206 (16) DO-41 (7) DIP-16 (5) 0402 (4) DIP-14 (4) TO-220 (4) DO-35 (3) SOIC-16 (3) QFN (2) QFP-32 (2) SOIC-8 (2) SOT-223 (2) TO-92 (2) DIP-6 (1) LED 5050 (1) QFP-64 (1) SOIC-20 (1) SOIC-24 (1) SSOP-16 (1) SSOP-28 (1) szkło osiowe (1) TO-252 (1) TO-263 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Serwo TowerPro SG90 9 g (mikroserwo … (×60 wierszy) | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 110–144 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Serwo TowerPro SG90 9 g (mikroserwo … (×60 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 1 … (×60 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Pokaż jeszcze 60 `find.more` | pokazuje kolejną porcję wyników | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ LISTY ROBOCZE** | | | | | |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez pudełka 271” |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl on` | 44 | — | to samo co „Do sprawdzenia 292” |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez datasheetu 1407” |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez oceny 270” |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez zdjęcia 128” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Kończy się 87” |
| **▸ SORTOWANIE** | | | | | |
| Tryb sortowania `sort.start` | przejście: `#/sort` | zwykły z obwódką <br>`btn` | 44 | — | — |
| **▸ KATEGORIE** | | | | | |
| Drzewo `find.tree_open` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | quiet <br>`btn quiet` | 44 | — | to samo co „Kategorie” |
| Rezystory 662 … (×14 wierszy) | filtr kategorii (zaznacz / odznacz) | quiet (wl) <br>`wl` | 44 | — | — |
| **▸ 292 części** | | | | | |
| Filtry (1) `find.filters_n` | otwiera okno filtrów (telefon) | zwykły z obwódką <br>`btn on` | — | 44 | — |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez pudełka 271” |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip on` | — | 40 | to samo co „Do sprawdzenia 292” |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez datasheetu 1407” |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez oceny 270” |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez zdjęcia 128” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Kończy się 87” |

### `find-all` — Szukaj: dział Wszystko

Adres: `#/find?sec=all`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Części 1542 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Narzędzia 19 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Drony FPV 23 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`` | 40 | 44 | — |
| Wszystko 1584 | przełącza dział magazynu (Części / Narzędzia / Modele / Wszystko) | seg <br>`on` | 40 | 44 | — |
| **▸ 1584 rzeczy** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | to samo co „Drzewo” |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | 40 | — | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | 40 | — | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | 40 | — | — |
| Obudowa dowolna 1206 (266) 0402 (234) 0805 (227) 1/4 W (150) DO-41 (36) TO-92 (31) SOT-23 (24) DIP-8 (17) SOIC-8 (16) TO-220 (16) DIP-14 (13) DIP-16 (12) QFN (8) DO-35 (7) LED 5050 (7) 0603 (6) LED 5 mm (6) SOIC-16 (5) THT (5) DIP-6 (3) QFP-32 (3) SOT-223 (3) DIP-28 (2) LED 3 mm (2) QFP-48 (2) QFP-64 (2) SOIC-20 (2) SOIC-24 (2) SSOP-8 (2) TO-252 (2) DB-1 (1) DIP-24 (1) DIP-4 (1) DO-15 (1) QFP-128 (1) SOIC-14 (1) SOIC-28 (1) SSOP-14 (1) SSOP-16 (1) SSOP-28 (1) szkło osiowe (1) THT 5mm (1) TO-263 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | 44 | — | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | 21 | — | — |
| Odbiornik TBS Crossfire Nano RX (SE … (×60 wierszy) | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 80–178 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Odbiornik TBS Crossfire Nano RX (SE … (×60 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 3 … (×60 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| w: Radiomaster TX16s `hlbb.sum_failed` | otwiera pełną kartę części (zamyka podgląd) | chip (z obwódką) <br>`chip bx host` | 28 | 28 | — |
| Pokaż jeszcze 60 `find.more` | pokazuje kolejną porcję wyników | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ LISTY ROBOCZE** | | | | | |
| Bez pudełka 287 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez pudełka 287” |
| Do sprawdzenia 322 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Do sprawdzenia 322” |
| Bez datasheetu 1436 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez datasheetu 1436” |
| Bez oceny 278 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez oceny 278” |
| Bez zdjęcia 135 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Bez zdjęcia 135” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | 44 | — | to samo co „Kończy się 87” |
| **▸ SORTOWANIE** | | | | | |
| Tryb sortowania `sort.start` | przejście: `#/sort` | zwykły z obwódką <br>`btn` | 44 | — | — |
| **▸ KATEGORIE** | | | | | |
| Drzewo `find.tree_open` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | quiet <br>`btn quiet` | 44 | — | to samo co „Kategorie” |
| Rezystory 662 … (×14 wierszy) | filtr kategorii (zaznacz / odznacz) | quiet (wl) <br>`wl` | 44 | — | — |
| **▸ 1584 rzeczy** | | | | | |
| Filtry `find.filters` | otwiera okno filtrów (telefon) | zwykły z obwódką <br>`btn` | — | 44 | — |
| Bez pudełka 287 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez pudełka 287” |
| Do sprawdzenia 322 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Do sprawdzenia 322” |
| Bez datasheetu 1436 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez datasheetu 1436” |
| Bez oceny 278 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez oceny 278” |
| Bez zdjęcia 135 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Bez zdjęcia 135” |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | chip (z obwódką) <br>`chip wlchip` | — | 40 | to samo co „Kończy się 87” |

### `sheet-find-peek` — Podgląd części w oknie (dotknięcie wiersza) (okno)

Adres: `#/find`; dojście: klik `part-peek`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| #1628 | kopiuje napis do schowka | chip <br>`chip no copyable` | 28 | 28 | — |
| P1144 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| **▸ Moduł wyzwalacza PD/QC z wyświetlaczem 3-cyfrowym (USB-C PD ** | | | | | |
| Moduł wyzwalacza PD/QC z wyświetlaczem 3-cyfrowym (USB-C PD + USB-A QC, wyjście USB-A) `cam.n_of` | otwiera pełną kartę części (zamyka podgląd) | link <br>`plain ptitle` | 74 | 132 | to samo co „Pokaż inne z tej kategorii” |
| **▸ KATEGORIA** | | | | | |
| Zasilanie | otwiera okno zmiany kategorii części | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Pokaż inne z tej kategorii `card.cat_others` | otwiera pełną kartę części (zamyka podgląd) | link <br>`linkish sm` | 24 | 48 | to samo co „Moduł wyzwalacza PD/QC z wyś” |
| „Pokaż zdjęcia w dużym rozmiarze” (ikona) `card.photo_open` | otwiera galerię zdjęć części | quiet (pbig) <br>`pbig` | 450 | 269 | — |
| Dodaj zdjęcie `card.photo_add` | otwiera okno „skąd zdjęcie” | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń zdjęcie `card.photo_remove` | ZAPIS: usuwa zdjęcie części (z możliwością cofnięcia) | quiet <br>`btn quiet` | 44 | 44 | — |
| PARAMETRY (1) | rozwija lub zwija listę parametrów | quiet (row) <br>`row disc` | 44 | 44 | — |
| **▸ PARAMETRY (1)** | | | | | |
| UWAGI `hist.field.notes` | rozwija lub zwija notatkę asystenta | quiet (summary) <br>`` | 24 | 48 | — |
| **▸ UWAGI** | | | | | |
| Napisz notatkę i przeanalizuj ponownie `review.ask` | otwiera okno notatki dla asystenta (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Edytuj pola `card.edit_fields` | otwiera okno „Edytuj pola” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno „Zmierz testerem” (sprawdza tester; sam pomiar to osobny przycisk — SPRZĘT) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Historia zmian `card.history` | przejście: `#/history/part/1628` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety części (podgląd, druk to osobny przycisk) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Drukuj etykietę” w oknie pudełka (inna nazwa) |
| Scal z inną częścią… `card.merge` | otwiera okno scalania z inną częścią | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj do środka `inside.add` | otwiera okno „Dodaj do środka” (rzecz zawierająca części) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Usuń część… `card.delete` | otwiera okno potwierdzenia usunięcia części | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |
| GDZIE LEŻY `card.where` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ GDZIE LEŻY** | | | | | |
| „Przeciągnij, żeby zmienić kolejnoś … (×5 wierszy) `card.side_drag` | uchwyt do przeciągania bloku (zmiana kolejności, zapamiętana w przeglądarce) | icon <br>`dragh` | 32 | — | — |
| „Czy to nadal dobre pudełko? Zapytaj asystenta” (ikona) `card.sug_check` | ASYSTENT: pyta asystenta, w którym pudełku to ma leżeć | icon <br>`btn quiet icon recheck` | 32 | 32 | — |
| Przenieś `card.move` | otwiera wybór pudełka, do którego przenieść | zwykły z obwódką <br>`btn` | 40 | 44 | — |
| Wyjmij `sort.take_out` | ZAPIS: wyjmuje część z pudełka (z cofnięciem) | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Włóż do pudełka `card.put_in_box` | otwiera wybór pudełka, do którego włożyć | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zamontuj w… `inside.into` | otwiera okno „Zamontuj w…” | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| ILOŚĆ `hist.field.amount` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | 44 | 44 | — |
| Odłożyłem 1 `card.put_back_one` | ZAPIS: zwiększa ilość o 1 (z cofnięciem) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dokładna `card.q.exact` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`on` | 40 | 44 | — |
| Około `card.q.approx` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Jest `card.q.some` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Zapisz `card.save` | ZAPIS: zapisuje ilość części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Kończy się `lists.low` | ZAPIS: przełącza znacznik „kończy się” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| PRZYDATNOŚĆ `card.usefulness` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ PRZYDATNOŚĆ** | | | | | |
| „Oceń ponownie” (ikona) `card.rate_again` | ASYSTENT: zleca ponowną ocenę przydatności części | icon <br>`btn quiet icon recheck` | 32 | 32 | — |
| SZTUKI `unit.title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | — | — |
| **▸ SZTUKI** | | | | | |
| Dodaj sztukę `unit.add_one` | otwiera okno „Dodaj sztukę” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | — | — |
| Dodaj kilka `unit.add_many` | otwiera okno „Dodaj kilka sztuk” (zapis dopiero z formularza) | ghost (z obwódką) <br>`btn ghost` | 44 | — | — |
| DATASHEET I SKLEPY `card.files_shops` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ DATASHEET I SKLEPY** | | | | | |
| Zleć asystentowi `ast.datasheet_one` | ASYSTENT: zleca pobranie datasheetu tej części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Poszukaj datasheetu `card.search_datasheet` | otwiera stronę zewnętrzną (sklep / dokument) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |

### `card-430` — Karta części #430 (bogata)

Adres: `#/part/430`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| #430 | kopiuje napis do schowka | chip <br>`chip no copyable` | 28 | 28 | — |
| P555 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| P556 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| **▸ KATEGORIA** | | | | | |
| Tranzystory | otwiera okno zmiany kategorii części | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Pokaż inne z tej kategorii `card.cat_others` | otwiera pełną kartę części (zamyka podgląd) | link <br>`linkish sm` | 24 | 48 | — |
| „Pokaż zdjęcia w dużym rozmiarze” (ikona) `card.photo_open` | otwiera galerię zdjęć części | quiet (pbig) <br>`pbig` | 450 | 275 | — |
| Dodaj zdjęcie `card.photo_add` | otwiera okno „skąd zdjęcie” | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń zdjęcie `card.photo_remove` | ZAPIS: usuwa zdjęcie części (z możliwością cofnięcia) | quiet <br>`btn quiet` | 44 | 44 | — |
| PARAMETRY (14) | rozwija lub zwija listę parametrów | quiet (row) <br>`row disc` | 44 | 44 | — |
| **▸ PARAMETRY (14)** | | | | | |
| UWAGI `hist.field.notes` | rozwija lub zwija notatkę asystenta | quiet (summary) <br>`` | 24 | 48 | — |
| **▸ UWAGI** | | | | | |
| Napisz notatkę i przeanalizuj ponownie `review.ask` | otwiera okno notatki dla asystenta (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Edytuj pola `card.edit_fields` | otwiera okno „Edytuj pola” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno „Zmierz testerem” (sprawdza tester; sam pomiar to osobny przycisk — SPRZĘT) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Historia zmian `card.history` | przejście: `#/history/part/430` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety części (podgląd, druk to osobny przycisk) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Drukuj etykietę” w oknie pudełka (inna nazwa) |
| Scal z inną częścią… `card.merge` | otwiera okno scalania z inną częścią | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj do środka `inside.add` | otwiera okno „Dodaj do środka” (rzecz zawierająca części) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Usuń część… `card.delete` | otwiera okno potwierdzenia usunięcia części | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |
| GDZIE LEŻY `card.where` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ GDZIE LEŻY** | | | | | |
| „Przeciągnij, żeby zmienić kolejnoś … (×5 wierszy) `card.side_drag` | uchwyt do przeciągania bloku (zmiana kolejności, zapamiętana w przeglądarce) | icon <br>`dragh` | 32 | — | — |
| P555 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| Przenieś `card.move` | otwiera wybór pudełka, do którego przenieść | zwykły z obwódką <br>`btn` | 40 | 44 | — |
| Wyjmij `sort.take_out` | ZAPIS: wyjmuje część z pudełka (z cofnięciem) | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Włóż do pudełka `card.put_in_box` | otwiera wybór pudełka, do którego włożyć | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zamontuj w… `inside.into` | otwiera okno „Zamontuj w…” | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| P556 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| Zapytaj asystenta o pudełko `card.sug_ask` | ASYSTENT: pyta asystenta, w którym pudełku to ma leżeć | quiet <br>`btn quiet` | 44 | 44 | — |
| ILOŚĆ `hist.field.amount` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | 44 | 44 | to samo co „Wziąłem 1” |
| Odłożyłem 1 `card.put_back_one` | ZAPIS: zwiększa ilość o 1 (z cofnięciem) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| PRZYDATNOŚĆ `card.usefulness` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ PRZYDATNOŚĆ** | | | | | |
| „Oceń ponownie” (ikona) `card.rate_again` | ASYSTENT: zleca ponowną ocenę przydatności części | icon <br>`btn quiet icon recheck` | 32 | 32 | — |
| SZTUKI `unit.title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ SZTUKI** | | | | | |
| Ponumeruj wszystkie 20 `unit.number_all` | ZAPIS: numeruje wszystkie sztuki części naraz | pri <br>`btn pri` | 44 | 44 | — |
| Dodaj sztukę `unit.add_one` | otwiera okno „Dodaj sztukę” (zapis dopiero z formularza) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Dodaj kilka `unit.add_many` | otwiera okno „Dodaj kilka sztuk” (zapis dopiero z formularza) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| DATASHEET I SKLEPY `card.files_shops` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ DATASHEET I SKLEPY** | | | | | |
| Otwórz datasheet `card.open_datasheet` | otwiera plik / adres `/api/warsztat/media?path=/files/part/430/datasheet--tme-bc54` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| „TME” (ikona) | otwiera stronę zewnętrzną (sklep / dokument) | icon <br>`olink` | 26 | 44 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | — | 44 | to samo co „Wziąłem 1” |

### `card-noloc` — Karta części #109 (leży poza pudełkiem)

Adres: `#/part/109`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| #109 | kopiuje napis do schowka | chip <br>`chip no copyable` | 28 | 28 | — |
| P268 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| Sprawdzone `card.mark_checked` | ZAPIS: oznacza część jako sprawdzoną (i przechodzi do następnej z listy) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ KATEGORIA** | | | | | |
| Moduły `hist.f.module` | otwiera okno zmiany kategorii części | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Pokaż inne z tej kategorii `card.cat_others` | otwiera pełną kartę części (zamyka podgląd) | link <br>`linkish sm` | 24 | 48 | — |
| Dodaj zdjęcie `card.photo_add` | otwiera okno „skąd zdjęcie” | z obwódką (pbig) <br>`pbig none` | 96 | 96 | — |
| UWAGI `hist.field.notes` | rozwija lub zwija notatkę asystenta | quiet (summary) <br>`` | 24 | 48 | — |
| **▸ UWAGI** | | | | | |
| Napisz notatkę i przeanalizuj ponownie `review.ask` | otwiera okno notatki dla asystenta (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Edytuj pola `card.edit_fields` | otwiera okno „Edytuj pola” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno „Zmierz testerem” (sprawdza tester; sam pomiar to osobny przycisk — SPRZĘT) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Historia zmian `card.history` | przejście: `#/history/part/109` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety części (podgląd, druk to osobny przycisk) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Drukuj etykietę” w oknie pudełka (inna nazwa) |
| Scal z inną częścią… `card.merge` | otwiera okno scalania z inną częścią | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj do środka `inside.add` | otwiera okno „Dodaj do środka” (rzecz zawierająca części) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Usuń część… `card.delete` | otwiera okno potwierdzenia usunięcia części | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |
| GDZIE LEŻY `card.where` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ GDZIE LEŻY** | | | | | |
| „Przeciągnij, żeby zmienić kolejnoś … (×6 wierszy) `card.side_drag` | uchwyt do przeciągania bloku (zmiana kolejności, zapamiętana w przeglądarce) | icon <br>`dragh` | 32 | — | — |
| Włóż do pudełka `card.put_in_box` | otwiera wybór pudełka, do którego włożyć | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zamontuj w… `inside.into` | otwiera okno „Zamontuj w…” | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Włóż do D13 `boxes.find_put` | ZAPIS: wkłada część do podpowiedzianego pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zapytaj ponownie `card.sug_again` | ASYSTENT: pyta asystenta, w którym pudełku to ma leżeć | quiet <br>`btn quiet` | 44 | 44 | — |
| ILOŚĆ `hist.field.amount` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | 44 | 44 | to samo co „Wziąłem 1” |
| Odłożyłem 1 `card.put_back_one` | ZAPIS: zwiększa ilość o 1 (z cofnięciem) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dokładna `card.q.exact` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`on` | 40 | 44 | — |
| Około `card.q.approx` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Jest `card.q.some` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Zapisz `card.save` | ZAPIS: zapisuje ilość części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Kończy się `lists.low` | ZAPIS: przełącza znacznik „kończy się” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| PRZYDATNOŚĆ `card.usefulness` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ PRZYDATNOŚĆ** | | | | | |
| „Oceń ponownie” (ikona) `card.rate_again` | ASYSTENT: zleca ponowną ocenę przydatności części | icon <br>`btn quiet icon recheck` | 32 | 32 | — |
| SZTUKI `unit.title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ SZTUKI** | | | | | |
| Dodaj sztukę `unit.add_one` | otwiera okno „Dodaj sztukę” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj kilka `unit.add_many` | otwiera okno „Dodaj kilka sztuk” (zapis dopiero z formularza) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| PINY `pins.title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ PINY** | | | | | |
| Szukaj w KiCadzie `pins.find_kicad` | szuka symbolu w KiCadzie (odczyt) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Opisz z asystentem `pins.describe_now` | otwiera opis wyprowadzeń części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Opisz później… `pins.describe_later` | otwiera okno planu wyprowadzeń | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Tak samo jak inna część… `pins.same_as` | otwiera okno udostępnienia wyprowadzeń | quiet <br>`btn quiet` | 44 | 44 | — |
| DATASHEET I SKLEPY `card.files_shops` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ DATASHEET I SKLEPY** | | | | | |
| Zleć asystentowi `ast.datasheet_one` | ASYSTENT: zleca pobranie datasheetu tej części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Poszukaj datasheetu `card.search_datasheet` | otwiera stronę zewnętrzną (sklep / dokument) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | — | 44 | to samo co „Wziąłem 1” |

### `card-units` — Karta części #737 (z numerowanymi sztukami)

Adres: `#/part/737`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| #737 | kopiuje napis do schowka | chip <br>`chip no copyable` | 28 | 28 | — |
| P755 | kopiuje napis do schowka | chip <br>`chip pt copyable` | 28 | 44 | — |
| **▸ KATEGORIA** | | | | | |
| Zasilanie | otwiera okno zmiany kategorii części | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Pokaż inne z tej kategorii `card.cat_others` | otwiera pełną kartę części (zamyka podgląd) | link <br>`linkish sm` | 24 | 48 | — |
| Dodaj zdjęcie `card.photo_add` | otwiera okno „skąd zdjęcie” | z obwódką (pbig) <br>`pbig none` | 96 | 96 | — |
| UWAGI `hist.field.notes` | rozwija lub zwija notatkę asystenta | quiet (summary) <br>`` | 24 | 48 | — |
| **▸ UWAGI** | | | | | |
| Napisz notatkę i przeanalizuj ponownie `review.ask` | otwiera okno notatki dla asystenta (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Edytuj pola `card.edit_fields` | otwiera okno „Edytuj pola” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno „Zmierz testerem” (sprawdza tester; sam pomiar to osobny przycisk — SPRZĘT) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Historia zmian `card.history` | przejście: `#/history/part/737` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety części (podgląd, druk to osobny przycisk) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Drukuj etykietę” w oknie pudełka (inna nazwa) |
| Scal z inną częścią… `card.merge` | otwiera okno scalania z inną częścią | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj do środka `inside.add` | otwiera okno „Dodaj do środka” (rzecz zawierająca części) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Usuń część… `card.delete` | otwiera okno potwierdzenia usunięcia części | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |
| GDZIE LEŻY `card.where` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ GDZIE LEŻY** | | | | | |
| „Przeciągnij, żeby zmienić kolejnoś … (×5 wierszy) `card.side_drag` | uchwyt do przeciągania bloku (zmiana kolejności, zapamiętana w przeglądarce) | icon <br>`dragh` | 32 | — | — |
| Włóż do pudełka `card.put_in_box` | otwiera wybór pudełka, do którego włożyć | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zamontuj w… `inside.into` | otwiera okno „Zamontuj w…” | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zapytaj asystenta o pudełko `card.sug_ask` | ASYSTENT: pyta asystenta, w którym pudełku to ma leżeć | quiet <br>`btn quiet` | 44 | 44 | — |
| ILOŚĆ `hist.field.amount` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | 44 | 44 | to samo co „Wziąłem 1” |
| Odłożyłem 1 `card.put_back_one` | ZAPIS: zwiększa ilość o 1 (z cofnięciem) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dokładna `card.q.exact` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`on` | 40 | 44 | — |
| Około `card.q.approx` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Jest `card.q.some` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Zapisz `card.save` | ZAPIS: zapisuje ilość części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Kończy się `lists.low` | ZAPIS: przełącza znacznik „kończy się” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| PRZYDATNOŚĆ `card.usefulness` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ PRZYDATNOŚĆ** | | | | | |
| „Oceń ponownie” (ikona) `card.rate_again` | ASYSTENT: zleca ponowną ocenę przydatności części | icon <br>`btn quiet icon recheck` | 32 | 32 | — |
| SZTUKI `unit.title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ SZTUKI** | | | | | |
| A1 niesprawdzona 1526 mAh 16 lis 20 … (×8 wierszy) | przejście: `#/unit/A1` | link <br>`unitrow row` | 45 | 45–65 | — |
| Dodaj sztukę `unit.add_one` | otwiera okno „Dodaj sztukę” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj kilka `unit.add_many` | otwiera okno „Dodaj kilka sztuk” (zapis dopiero z formularza) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| DATASHEET I SKLEPY `card.files_shops` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ DATASHEET I SKLEPY** | | | | | |
| Zleć asystentowi `ast.datasheet_one` | ASYSTENT: zleca pobranie datasheetu tej części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Poszukaj datasheetu `card.search_datasheet` | otwiera stronę zewnętrzną (sklep / dokument) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | — | 44 | to samo co „Wziąłem 1” |

### `card-holder` — Karta części #1596 (rzecz ze środkiem)

Adres: `#/part/1596`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| #1596 | kopiuje napis do schowka | chip <br>`chip no copyable` | 28 | 28 | — |
| Sprawdzone `card.mark_checked` | ZAPIS: oznacza część jako sprawdzoną (i przechodzi do następnej z listy) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ KATEGORIA** | | | | | |
| Drony | otwiera okno zmiany kategorii części | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Pokaż inne z tej kategorii `card.cat_others` | otwiera pełną kartę części (zamyka podgląd) | link <br>`linkish sm` | 24 | 48 | — |
| „Pokaż zdjęcia w dużym rozmiarze” (ikona) `card.photo_open` | otwiera galerię zdjęć części | quiet (pbig) <br>`pbig` | 450 | 275 | — |
| Dodaj zdjęcie `card.photo_add` | otwiera okno „skąd zdjęcie” | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń zdjęcie `card.photo_remove` | ZAPIS: usuwa zdjęcie części (z możliwością cofnięcia) | quiet <br>`btn quiet` | 44 | 44 | — |
| PARAMETRY (6) | rozwija lub zwija listę parametrów | quiet (row) <br>`row disc` | 44 | 44 | — |
| **▸ PARAMETRY (6)** | | | | | |
| UWAGI `hist.field.notes` | rozwija lub zwija notatkę asystenta | quiet (summary) <br>`` | 24 | 48 | — |
| **▸ UWAGI** | | | | | |
| Nowa notatka i ponowna analiza `review.again` | otwiera okno notatki dla asystenta (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Edytuj pola `card.edit_fields` | otwiera okno „Edytuj pola” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno „Zmierz testerem” (sprawdza tester; sam pomiar to osobny przycisk — SPRZĘT) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Historia zmian `card.history` | przejście: `#/history/part/1596` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety części (podgląd, druk to osobny przycisk) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Drukuj etykietę” w oknie pudełka (inna nazwa) |
| Scal z inną częścią… `card.merge` | otwiera okno scalania z inną częścią | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Usuń część… `card.delete` | otwiera okno potwierdzenia usunięcia części | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |
| GDZIE LEŻY `card.where` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ GDZIE LEŻY** | | | | | |
| „Przeciągnij, żeby zmienić kolejnoś … (×6 wierszy) `card.side_drag` | uchwyt do przeciągania bloku (zmiana kolejności, zapamiętana w przeglądarce) | icon <br>`dragh` | 32 | — | — |
| Włóż do pudełka `card.put_in_box` | otwiera wybór pudełka, do którego włożyć | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zamontuj w… `inside.into` | otwiera okno „Zamontuj w…” | ghost (z obwódką) <br>`btn ghost` | 40 | 44 | — |
| Zapytaj asystenta o pudełko `card.sug_ask` | ASYSTENT: pyta asystenta, w którym pudełku to ma leżeć | quiet <br>`btn quiet` | 44 | 44 | — |
| W ŚRODKU · 4 `find.cat_title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ W ŚRODKU · 4** | | | | | |
| Dodaj kartę … (×4 wierszy) `inside.promote` | otwiera okno: zwykła linia ze środka dostaje własną kartę | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| „Usuń linijkę” (ikona) … (×4 wierszy) `inside.line_remove` | ZAPIS: usuwa linię ze środka rzeczy | icon <br>`btn quiet icon` | 44 | 44 | — |
| Dodaj do środka `inside.add` | otwiera okno „Dodaj do środka” (rzecz zawierająca części) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| ILOŚĆ `hist.field.amount` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | 44 | 44 | to samo co „Wziąłem 1” |
| Odłożyłem 1 `card.put_back_one` | ZAPIS: zwiększa ilość o 1 (z cofnięciem) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dokładna `card.q.exact` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`on` | 40 | 44 | — |
| Około `card.q.approx` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Jest `card.q.some` | wybiera rodzaj ilości (dokładna / około / jest) — przed zapisem | seg <br>`` | 40 | 44 | — |
| Zapisz `card.save` | ZAPIS: zapisuje ilość części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Kończy się `lists.low` | ZAPIS: przełącza znacznik „kończy się” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| PRZYDATNOŚĆ `card.usefulness` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ PRZYDATNOŚĆ** | | | | | |
| „Zleć ocenę” (ikona) `card.rate` | ASYSTENT: zleca ponowną ocenę przydatności części | icon <br>`btn quiet icon recheck` | 32 | 32 | — |
| SZTUKI `unit.title` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ SZTUKI** | | | | | |
| Dodaj sztukę `unit.add_one` | otwiera okno „Dodaj sztukę” (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj kilka `unit.add_many` | otwiera okno „Dodaj kilka sztuk” (zapis dopiero z formularza) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| DATASHEET I SKLEPY `card.files_shops` | zwija lub rozwija blok prawej kolumny (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 32 | 32 | — |
| **▸ DATASHEET I SKLEPY** | | | | | |
| Zleć asystentowi `ast.datasheet_one` | ASYSTENT: zleca pobranie datasheetu tej części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Poszukaj datasheetu `card.search_datasheet` | otwiera stronę zewnętrzną (sklep / dokument) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| „GEPRC” (ikona) | otwiera stronę zewnętrzną (sklep / dokument) | icon <br>`olink` | 26 | 44 | — |
| **▸ ILOŚĆ** | | | | | |
| Wziąłem 1 `card.take_one` | ZAPIS: zmniejsza ilość o 1 (z cofnięciem) | pri <br>`btn pri` | — | 44 | to samo co „Wziąłem 1” |

### `sheet-card-photos` — Karta: galeria zdjęć (okno)

Adres: `#/part/430`; dojście: klik `part-photos`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Tranzystor BC547B NPN TO-92** | | | | | |
| „1” (ikona) | wybiera zdjęcie z galerii | z obwódką (on) <br>`on` | 60 | 60 | — |
| Dodaj zdjęcie `card.photo_add` | otwiera okno „skąd zdjęcie” | quiet (btn bez ramki) <br>`btn` | 60 | 60 | — |
| Usuń zdjęcie `card.photo_remove` | ZAPIS: usuwa zdjęcie części (z możliwością cofnięcia) | quiet <br>`btn quiet` | 44 | 44 | — |

### `sheet-card-photo-src` — Karta: skąd zdjęcie (okno)

Adres: `#/part/430`; dojście: klik `part-photo-src`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Skąd zdjęcie części?** | | | | | |
| Kamera stołu Podgląd na żywo z kamery przy stanowisku `cam.n_of` | robi zdjęcie kamerą stołu (SPRZĘT) i dodaje do części | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Aparat tego urządzenia Telefon albo kamerka komputera | robi zdjęcie aparatem urządzenia i ZAPISUJE je w części | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Z pliku Zdjęcie zrobione wcześniej | wybór pliku do wgrania (`part-photo`) | wiersz-wybór <br>`pick` | 52 | 52 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`part-photo`) | quiet (input) <br>`` | 0 | 0 | — |

### `sheet-card-cat` — Karta: zmiana kategorii (okno)

Adres: `#/part/430`; dojście: klik `card-cat-pick`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Kategoria** | | | | | |
| Akcesoria … (×36 wierszy) | ZAPIS: ustawia kategorię części | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Tranzystory | ZAPIS: ustawia kategorię części | wiersz-wybór <br>`pick on` | 52 | 52 | — |

### `sheet-card-fields` — Karta: Edytuj pola (okno)

Adres: `#/part/430`; dojście: klik `fields`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Edytuj pola** | | | | | |
| Tranzystory | wysyła formularz `fields` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Nieznany `mount.unknown` | wysyła formularz `fields` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| on | wysyła formularz `fields` | pole zaznaczenia <br>`` | 13 | 13 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Zapisz `card.save` | wysyła formularz `fields` | pri <br>`btn pri` | 44 | 44 | — |

### `sheet-card-merge` — Karta: Scal z inną częścią (okno)

Adres: `#/part/430`; dojście: klik `merge-open`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Scal z inną częścią** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-card-delete` — Karta: Usuń część (potwierdzenie) (okno)

Adres: `#/part/430`; dojście: klik `delete-ask`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Usunąć tę część?** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Usuń część… `card.delete` | wysyła formularz `delete-part` | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |

### `sheet-card-review` — Karta: notatka dla asystenta (okno)

Adres: `#/part/430`; dojście: klik `review-note`. Widoczne na: nie udało się otworzyć.

_Brak sterowań w obszarze treści albo okno nie otworzyło się w tym rozmiarze._

### `sheet-card-inside-add` — Karta: Dodaj do środka (okno)

Adres: `#/part/430`; dojście: klik `inside-add`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ ALBO TYLKO LINIJKA TEKSTU** | | | | | |
| Dodaj linijkę `inside.line_add` | wysyła formularz `inside-line` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-card-inside-into` — Karta: Zamontuj w… (okno)

Adres: `#/part/430`; dojście: klik `inside-into`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ W której rzeczy siedzi „Tranzystor BC547B NPN TO-92”** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-card-unit-new` — Karta: Dodaj sztukę (okno)

Adres: `#/part/430`; dojście: klik `unit-new`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Nowa sztuka** | | | | | |
| new | wysyła formularz `unit-new` | pole zaznaczenia <br>`` | 13 | 13 | — |
| have | wysyła formularz `unit-new` | pole zaznaczenia <br>`` | 13 | 13 | — |
| 20 | wysyła formularz `unit-new` | pole zaznaczenia <br>`` | 13 | 13 | — |
| niesprawdzona `unit.status.unknown` | wysyła formularz `unit-new` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Dodaj `nav.add` | wysyła formularz `unit-new` | pri <br>`btn pri` | 44 | 44 | — |

### `sheet-card-unit-many` — Karta: Dodaj kilka sztuk (okno)

Adres: `#/part/430`; dojście: klik `unit-add-many`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Dodaj kilka** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Dodaj `nav.add` | wysyła formularz `unit-add-many` | pri <br>`btn pri` | 44 | 44 | — |

### `sheet-card-move` — Karta: Przenieś (wybór pudełka) (okno)

Adres: `#/part/430`; dojście: klik `move-box`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Przenieść do którego pudełka?** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator nowego pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ WSZYSTKIE PUDEŁKA** | | | | | |
| D01 D01 PROGRAMATORY 19 … (×98 wierszy) | ZAPIS: wybiera pudełko (przenosi / wkłada część albo zapisuje wybór — zależnie od okna) | wiersz-wybór <br>`pick` | 52 | 52 | — |

### `sheet-card-measure` — Karta: Zmierz testerem (tylko otwarte) (okno)

Adres: `#/part/430`; dojście: klik `part-measure`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Pomiar testerem** | | | | | |
| ⚡ Zmierz | SPRZĘT: uruchamia pomiar testerem | pri <br>`btn big pri` | 64 | 64 | — |
| Zamknij `common.close` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-card-put` — Karta #109: Włóż do pudełka (wybór pudełka) (okno)

Adres: `#/part/109`; dojście: klik `put-box`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Do którego pudełka?** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator nowego pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ WSZYSTKIE PUDEŁKA** | | | | | |
| D01 D01 PROGRAMATORY 19 … (×98 wierszy) | ZAPIS: wybiera pudełko (przenosi / wkłada część albo zapisuje wybór — zależnie od okna) | wiersz-wybór <br>`pick` | 52 | 52 | — |

### `units` — Sztuka A1

Adres: `#/unit/A1`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ogniwo 18650 Li-ion z odzysku `cam.n_of` | przejście: `#/part/737` | link <br>`` | 24 | 48 | to samo co „#737” |
| **▸ A1** | | | | | |
| #737 | przejście: `#/part/737` | chip <br>`chip no` | 28 | 28 | to samo co „Ogniwo 18650 Li-ion z odzysk” |
| **▸ STAN** | | | | | |
| niesprawdzona `unit.status.unknown` | ZAPIS: zmienia stan sztuki | seg <br>`on` | 40 | 44 | — |
| dobra `unit.status.good` | ZAPIS: zmienia stan sztuki | seg <br>`` | 40 | 44 | — |
| słaba `unit.status.weak` | ZAPIS: zmienia stan sztuki | seg <br>`` | 40 | 44 | — |
| zła `unit.status.bad` | ZAPIS: zmienia stan sztuki | seg <br>`` | 40 | 44 | — |
| wycofana `unit.status.retired` | ZAPIS: zmienia stan sztuki | seg <br>`` | 40 | 44 | — |
| **▸ MODEL OGNIWA** | | | | | |
| nieznany `pick.st.no_such_part` | lista wyboru | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| **▸ NOTATKA** | | | | | |
| Edytuj `proj.edit` | otwiera okno edycji sztuki | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety sztuki | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Historia zmian `card.history` | przejście: `#/history/part/737` | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Usuń sztukę `unit.delete` | ZAPIS: usuwa sztukę (z cofnięciem) | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |
| **▸ 1526 mAh** | | | | | |
| (ikona bez podpisu: /api/hub/measurement-files/738) | otwiera plik / adres `/api/hub/measurement-files/738` | link <br>`` | 406 | 187 | — |
| cell-01-20261116-1910.csv | otwiera plik / adres `/api/hub/measurement-files/739` | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Usuń pomiar `unit.m_delete` | ZAPIS: usuwa zapisany pomiar sztuki | quiet <br>`btn quiet` | 44 | 44 | — |

### `sheet-unit-edit` — Sztuka A1: edycja (okno)

Adres: `#/unit/A1`; dojście: klik `unit-edit`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Edytuj** | | | | | |
| nie podano `unit.place_none` | wysyła formularz `unit-edit` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Zapisz `card.save` | wysyła formularz `unit-edit` | pri <br>`btn pri` | 44 | 44 | — |

### `history-part` — Historia części #430

Adres: `#/history/part/430`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| **▸ Historia** | | | | | |
| Wszyscy `hist.actor.all` | filtr historii: kto zmienił | seg <br>`on` | 40 | 44 | — |
| Ty `hist.actor.person` | filtr historii: kto zmienił | seg <br>`` | 40 | 44 | — |
| Asystent `nav.assistant` | filtr historii: kto zmienił | seg <br>`` | 40 | 44 | — |
| Moduły `hist.f.module` | filtr historii: kto zmienił | seg <br>`` | 40 | 44 | — |
| Wszystko `cam.kind_f.all` | filtr historii: co zmieniono | seg <br>`on` | 40 | 44 | — |
| Dodane `manual.done` | filtr historii: co zmieniono | seg <br>`` | 40 | 44 | — |
| Zmienione `hist.what.changed` | filtr historii: co zmieniono | seg <br>`` | 40 | 44 | — |
| Usunięte `hist.what.removed` | filtr historii: co zmieniono | seg <br>`` | 40 | 44 | — |
| Najnowsze najpierw `hist.newest_first` | odwraca kolejność historii | quiet <br>`btn quiet` | 44 | 44 | — |
| Wszystkie części `find.all` | przechodzi do pełnej historii | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ 22 LIS 2026** | | | | | |
| Ty 22 lis 2026, 20:02 · Ty Stan · Tranzystor BC547B NPN TO-92 #430 — pudełko: — → M01/07 Cofnij `find.cat_title` | otwiera podgląd części w oknie | quiet (hist) <br>`hist open` | 79 | 207 | to samo co „AI 20 lis 2026, 20:36 · Asys”, „AI 17 lis 2026, 05:01 · Asys” |
| Tranzystor BC547B NPN TO-92 … (×4 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 17 | 41–65 | — |
| #430 … (×4 wierszy) | otwiera podgląd części w oknie | chip <br>`chip no pq` | 28 | 28 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Cofnij `hist.undo` | ZAPIS: cofa zmianę z historii | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ 20 LIS 2026** | | | | | |
| AI 20 lis 2026, 20:36 · Asystent usunięte Ocena · Tranzystor BC547B NPN TO-92 #430 dodane Ocena · Tranzystor BC547B NPN TO-92 #430 Cofnij `find.cat_title` | otwiera podgląd części w oknie | quiet (hist) <br>`hist open` | 107 | 255 | to samo co „Ty 22 lis 2026, 20:02 · Ty S”, „AI 17 lis 2026, 05:01 · Asys” |
| Cofnij `hist.undo` | ZAPIS: cofa zmianę z historii | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ 17 LIS 2026** | | | | | |
| AI 17 lis 2026, 05:01 · Asystent dodane Plik · Zdjęcie katalogowe (TME BC547BBK-DIO) #628 Plik · Zdjęcie katalogowe (TME BC547BBK-DIO) #628 Plik · Zdjęcie katalogowe (TME BC547BBK-DIO) #628 dodane Plik · Datasheet (TME BC547BBK-DIO) #629 Plik · Datasheet (TME BC547BBK-DIO) #629 dodane Parametr · Producent #430 i jeszcze 10 zmian Cofnij `find.cat_title` | otwiera podgląd części w oknie | quiet (hist) <br>`hist open` | 199 | 387 | to samo co „Ty 22 lis 2026, 20:02 · Ty S”, „AI 20 lis 2026, 20:36 · Asys” |
| Cofnij `hist.undo` | ZAPIS: cofa zmianę z historii | zwykły z obwódką <br>`btn` | 44 | 44 | — |

### `boxes` — Pudełka

Adres: `#/boxes`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 98 pudełek · 1256 części w środku** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator pudełka (nowe / zmiana układu) | zwykły z obwódką <br>`btn` | 44 | 44 | otwiera ten sam kreator co „Dodaj kuwetę” / „Nowe pudełko” na tej stronie |
| Tryb sortowania `sort.start` | przejście: `#/sort` | pri <br>`btn pri` | 44 | 44 | to samo co „bez pudełka bez pudełka 287” |
| **▸ KARTON → KUWETA → PRZEGRODA** | | | | | |
| „Zwiń wszystko” (ikona) `boxes.fold_all` | zwija wszystkie gałęzie drzewa pudełek | icon <br>`btn quiet icon sm-ic` | 44 | 44 | — |
| M małe pudełko 3×5 (przegródki 30×3 … (×8 wierszy) | zwija lub rozwija dział listy pudełek (zapamiętane w przeglądarce) | quiet (row) <br>`row disc bsec-head` | 36 | 36 | — |
| M01 TRANZYSTORY NPN M01 13 / 15 … (×99 wierszy) | przejście: `#/box/227` | link <br>`bt-link` | 44–88 | 44–48 | — |
| „Rozwiń” (ikona) `boxes.unfold` | rozwija lub zwija gałąź drzewa pudełek | icon <br>`bt-fold` | 44 | 44 | — |
| **▸ ODZYSK** | | | | | |
| bez pudełka bez pudełka 287 | przejście: `#/sort` | link <br>`bt-row bt-loose` | 48 | 48 | to samo co „Tryb sortowania” |
| **▸ WYBIERZ PUDEŁKO** | | | | | |
| Zwiń wszystkie `boxes.sections_shut` | zwija lub rozwija wszystkie działy listy pudełek | quiet <br>`btn quiet sm` | 44 | 44 | — |
| M małe pudełko 3×5 (przegródki 30×3 … (×8 wierszy) `find.cat_title` | zwija lub rozwija dział listy pudełek (zapamiętane w przeglądarce) | quiet (row) <br>`row disc bsec-head` | 44 | 44 | — |
| M01 TRANZYSTORY NPN 13 części · 15  … (×96 wierszy) `find.cat_title` | przejście: `#/box/227` | link <br>`btile` | 80–138 | 80–95 | — |

### `sheet-boxes-wizard` — Pudełka: kreator nowego pudełka (okno)

Adres: `#/boxes`; dojście: klik `box-wizard`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Nowe pudełko — kreator** | | | | | |
| M32 … (×8 wierszy) | wstawia literę pudełka do pola nazwy | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Dalej `welcome.continue` | wysyła formularz `wiz-size` | pri <br>`btn pri` | 44 | 44 | — |

### `box` — Strona pudełka

Adres: `#/box/499`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 98 pudełek · 1256 części w środku** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator pudełka (nowe / zmiana układu) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Dodaj kuwetę” |
| Tryb sortowania `sort.start` | przejście: `#/sort` | pri <br>`btn pri` | 44 | 44 | to samo co „bez pudełka bez pudełka 287” |
| **▸ KARTON → KUWETA → PRZEGRODA** | | | | | |
| „Zwiń wszystko” (ikona) `boxes.fold_all` | zwija wszystkie gałęzie drzewa pudełek | icon <br>`btn quiet icon sm-ic` | 44 | 44 | — |
| M małe pudełko 3×5 (przegródki 30×3 … (×8 wierszy) | zwija lub rozwija dział listy pudełek (zapamiętane w przeglądarce) | quiet (row) <br>`row disc bsec-head` | 36 | 36 | — |
| M01 TRANZYSTORY NPN M01 13 / 15 … (×98 wierszy) | przejście: `#/box/227` | link <br>`bt-link` | 44–88 | 44–48 | — |
| D01 PROGRAMATORY D01 19 | przejście: `#/box/499` | link <br>`bt-link` | 44 | 44 | — |
| „Rozwiń” (ikona) `boxes.unfold` | rozwija lub zwija gałąź drzewa pudełek | icon <br>`bt-fold` | 44 | 44 | — |
| **▸ ODZYSK** | | | | | |
| bez pudełka bez pudełka 287 | przejście: `#/sort` | link <br>`bt-row bt-loose` | 48 | 48 | to samo co „Tryb sortowania” |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Pudełka `nav.boxes` | przejście: `#/boxes` | link <br>`` | 24 | 48 | — |
| „Zrób zdjęcie pudełka” (ikona) `boxes.photo_add` | otwiera okno „skąd zdjęcie pudełka” | icon <br>`bphoto` | 300 | 275 | — |
| **▸ D01 PROGRAMATORY** | | | | | |
| Zmień nazwę `boxes.rename` | otwiera okno zmiany nazwy pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Przenieś pudełko `boxf.move_box` | otwiera wybór pudełka nadrzędnego | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Oznacz jako pełne `boxes.full_on` | ZAPIS: przełącza znacznik „pudełko pełne” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ DLA DZIAŁU** | | | | | |
| według tego, co w nim leży — teraz: Części `hlbb.sum_failed` | lista wyboru | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Układ przegródek `wiz.title_edit` | otwiera kreator pudełka (nowe / zmiana układu) | zwykły z obwódką <br>`btn` | 44 | 44 | otwiera ten sam kreator co „Dodaj kuwetę” / „Nowe pudełko” na tej stronie |
| Włóż część z magazynu `boxes.find_btn` | otwiera okno „Znajdź w pudełku” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Włóż części z listy „Bez pudełka” `boxes.fill_from_loose` | wybiera pudełko do sortowania i przechodzi do trybu sortowania | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj kuwetę `boxes.add_tray` | otwiera kreator pudełka (nowe / zmiana układu) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | to samo co „Dodaj pudełko” |
| **▸ W ŚRODKU** | | | | | |
| Adapter 1.8V SOP8 na DIP8 z gniazde … (×19 wierszy) `cam.n_of` | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 80–110 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Adapter 1.8V SOP8 na DIP8 z gniazde … (×19 wierszy) `cam.n_of` | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 1 … (×19 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |

### `box-cells` — Strona pudełka z przegródkami

Adres: `#/box/227`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 98 pudełek · 1256 części w środku** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator pudełka (nowe / zmiana układu) | zwykły z obwódką <br>`btn` | 44 | 44 | otwiera ten sam kreator co „Dodaj kuwetę” / „Nowe pudełko” na tej stronie |
| Tryb sortowania `sort.start` | przejście: `#/sort` | pri <br>`btn pri` | 44 | 44 | to samo co „bez pudełka bez pudełka 287” |
| **▸ KARTON → KUWETA → PRZEGRODA** | | | | | |
| „Zwiń wszystko” (ikona) `boxes.fold_all` | zwija wszystkie gałęzie drzewa pudełek | icon <br>`btn quiet icon sm-ic` | 44 | 44 | — |
| M małe pudełko 3×5 (przegródki 30×3 … (×8 wierszy) | zwija lub rozwija dział listy pudełek (zapamiętane w przeglądarce) | quiet (row) <br>`row disc bsec-head` | 36 | 36 | — |
| M01 TRANZYSTORY NPN M01 13 / 15 | przejście: `#/box/227` | link <br>`bt-link` | 68 | 48 | — |
| M02 TRANZYSTORY PNP / JFET M02 10 / … (×98 wierszy) | przejście: `#/box/20` | link <br>`bt-link` | 44–88 | 44–48 | — |
| „Rozwiń” (ikona) `boxes.unfold` | rozwija lub zwija gałąź drzewa pudełek | icon <br>`bt-fold` | 44 | 44 | — |
| **▸ ODZYSK** | | | | | |
| bez pudełka bez pudełka 287 | przejście: `#/sort` | link <br>`bt-row bt-loose` | 48 | 48 | to samo co „Tryb sortowania” |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Pudełka `nav.boxes` | przejście: `#/boxes` | link <br>`` | 24 | 48 | — |
| 01 | otwiera okno „Znajdź w pudełku” | link <br>`bcell free` | 51 | 51 | — |
| 02 1 … (×11 wierszy) | przejście: `#/box/229` | link <br>`bcell pic` | 51 | 51 | — |
| 03 | otwiera okno „Znajdź w pudełku” | link <br>`bcell free` | 51 | 51 | — |
| 10 1 | przejście: `#/box/237` | link <br>`bcell` | 51 | 51 | — |
| 13 1 | przejście: `#/box/240` | link <br>`bcell` | 51 | 51 | — |
| **▸ M01 TRANZYSTORY NPN** | | | | | |
| Zmień nazwę `boxes.rename` | otwiera okno zmiany nazwy pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zrób zdjęcie pudełka `boxes.photo_add` | otwiera okno „skąd zdjęcie pudełka” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Przenieś pudełko `boxf.move_box` | otwiera wybór pudełka nadrzędnego | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Pełne — odznacz `boxes.full_off` | ZAPIS: przełącza znacznik „pudełko pełne” | zwykły z obwódką <br>`btn on` | 44 | 44 | — |
| **▸ DLA DZIAŁU** | | | | | |
| według tego, co w nim leży — teraz: Części `hlbb.sum_failed` | lista wyboru | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Układ przegródek `wiz.title_edit` | otwiera kreator pudełka (nowe / zmiana układu) | zwykły z obwódką <br>`btn` | 44 | 44 | otwiera ten sam kreator co „Dodaj kuwetę” / „Nowe pudełko” na tej stronie |
| Włóż część z magazynu `boxes.find_btn` | otwiera okno „Znajdź w pudełku” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Włóż części z listy „Bez pudełka” `boxes.fill_from_loose` | wybiera pudełko do sortowania i przechodzi do trybu sortowania | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ W ŚRODKU** | | | | | |
| Tranzystor 2N2222A NPN TO-92 #512 P … (×13 wierszy) | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 80–144 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Tranzystor 2N2222A NPN TO-92 … (×13 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 10 … (×13 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |

### `box-recovery` — Strona pudełka odzysku

Adres: `#/box/9`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 98 pudełek · 1256 części w środku** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator pudełka (nowe / zmiana układu) | zwykły z obwódką <br>`btn` | 44 | 44 | otwiera ten sam kreator co „Dodaj kuwetę” / „Nowe pudełko” na tej stronie |
| Tryb sortowania `sort.start` | przejście: `#/sort` | pri <br>`btn pri` | 44 | 44 | to samo co „bez pudełka bez pudełka 287” |
| **▸ KARTON → KUWETA → PRZEGRODA** | | | | | |
| „Zwiń wszystko” (ikona) `boxes.fold_all` | zwija wszystkie gałęzie drzewa pudełek | icon <br>`btn quiet icon sm-ic` | 44 | 44 | — |
| M małe pudełko 3×5 (przegródki 30×3 … (×8 wierszy) | zwija lub rozwija dział listy pudełek (zapamiętane w przeglądarce) | quiet (row) <br>`row disc bsec-head` | 36 | 36 | — |
| M01 TRANZYSTORY NPN M01 13 / 15 … (×99 wierszy) | przejście: `#/box/227` | link <br>`bt-link` | 44–88 | 44–48 | — |
| „Rozwiń” (ikona) `boxes.unfold` | rozwija lub zwija gałąź drzewa pudełek | icon <br>`bt-fold` | 44 | 44 | — |
| **▸ ODZYSK** | | | | | |
| bez pudełka bez pudełka 287 | przejście: `#/sort` | link <br>`bt-row bt-loose` | 48 | 48 | to samo co „Tryb sortowania” |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Pudełka `nav.boxes` | przejście: `#/boxes` | link <br>`` | 24 | 48 | — |
| 1 20 | przejście: `#/box/16` | link <br>`bcell` | 119 | 107 | — |
| 2 23 | przejście: `#/box/46` | link <br>`bcell` | 119 | 107 | — |
| 3 1 | przejście: `#/box/71` | link <br>`bcell` | 119 | 107 | — |
| Zmień nazwę `boxes.rename` | otwiera okno zmiany nazwy pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Etykieta `label.button` | otwiera okno etykiety pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zrób zdjęcie pudełka `boxes.photo_add` | otwiera okno „skąd zdjęcie pudełka” | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ W ŚRODKU** | | | | | |
| ISO1540 izolator I2C dwukierunkowy  … (×40 wierszy) | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80–114 | 110–212 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| ISO1540 izolator I2C dwukierunkowy  … (×40 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 1 … (×40 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |

### `sheet-box-rename` — Pudełko: zmiana nazwy (okno)

Adres: `#/box/499`; dojście: klik `box-rename`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Zmień nazwę** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Zapisz `card.save` | wysyła formularz `box-name` | pri <br>`btn pri` | 44 | 44 | — |

### `sheet-box-photo-src` — Pudełko: skąd zdjęcie (okno)

Adres: `#/box/499`; dojście: klik `box-photo-src`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Skąd zdjęcie pudełka?** | | | | | |
| Kamera stołu Podgląd na żywo z kamery przy stanowisku `cam.n_of` | robi zdjęcie kamerą stołu (SPRZĘT) i ustawia jako zdjęcie pudełka | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Aparat tego urządzenia Telefon albo kamerka komputera | robi zdjęcie aparatem urządzenia i ZAPISUJE jako zdjęcie pudełka | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Z pliku Zdjęcie zrobione wcześniej | wybór pliku do wgrania (`box-photo`) | wiersz-wybór <br>`pick` | 52 | 52 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`box-photo`) | quiet (input) <br>`` | 0 | 0 | — |

### `sheet-box-find` — Pudełko: Znajdź w pudełku (okno)

Adres: `#/box/499`; dojście: klik `box-find-open`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Włóż część z magazynu do D01** | | | | | |
| Otwórz D01 `boxes.find_open` | przejście: `#/box/499` | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Zamknij `common.close` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-box-wizard` — Pudełko: kreator (nowe pod-pudełko) (okno)

Adres: `#/box/499`; dojście: klik `box-wizard`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Nowe pudełko — kreator** | | | | | |
| M32 … (×8 wierszy) | wstawia literę pudełka do pola nazwy | chip (z obwódką) <br>`chip-btn` | 38 | — | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Dalej `welcome.continue` | wysyła formularz `wiz-size` | pri <br>`btn pri` | 44 | 44 | — |

### `sheet-box-parent` — Pudełko: wybór nadrzędnego (okno)

Adres: `#/box/499`; dojście: klik `box-parent`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Przenieś to pudełko do…** | | | | | |
| Na wierzch (w żadnym pudełku) `boxf.top` | otwiera wybór pudełka nadrzędnego (na najwyższym poziomie) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dodaj pudełko `boxes.new_top` | otwiera kreator nowego pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ WSZYSTKIE PUDEŁKA** | | | | | |
| D02 D02 LED DIODY 9 … (×97 wierszy) | ZAPIS: wybiera pudełko (przenosi / wkłada część albo zapisuje wybór — zależnie od okna) | wiersz-wybór <br>`pick` | 52 | 52 | — |

### `sort` — Tryb sortowania

Adres: `#/sort`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 287 części bez pudełka** | | | | | |
| Plan asystenta: 43 pudełka `hlbb.sum_failed` | rozwija lub zwija plan sortowania | quiet (row) <br>`row disc` | 44 | 44 | — |
| Wybierz pudełko `sort.choose` | otwiera wybór pudełka do sortowania | pri <br>`btn pri` | 44 | 44 | — |
| Zaznacz widoczne (200) `sort.select_all` | zaznacza wszystkie części na liście | quiet <br>`btn quiet` | 44 | 44 | — |
| on … (×200 wierszy) | zaznacza lub odznacza część do przeniesienia | pole zaznaczenia <br>`` | 24 | 24 | — |
| Aparatura RC Spektrum DX7s (SPM7800 … (×200 wierszy) | otwiera podgląd części w oknie | quiet (prow) <br>`prow` | 80 | 94–162 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Aparatura RC Spektrum DX7s (SPM7800 … (×200 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 22 | 46 | — |
| 1 … (×200 wierszy) | otwiera podgląd części w oknie | quiet (prow-q) <br>`prow-q` | 44 | 44 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| plan: K03 … (×193 wierszy) `sort.plan_for` | zawęża listę sortowania do jednej grupy | chip (z obwódką) <br>`chip bx` | 28 | 28 | — |

### `sheet-sort-pick` — Sortowanie: wybór pudełka (okno)

Adres: `#/sort`; dojście: klik `sort-pick`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 894 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Które pudełko wypełniasz?** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator nowego pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ WSZYSTKIE PUDEŁKA** | | | | | |
| D01 D01 PROGRAMATORY 19 … (×98 wierszy) | ZAPIS: wybiera pudełko (przenosi / wkłada część albo zapisuje wybór — zależnie od okna) | wiersz-wybór <br>`pick` | 52 | 52 | — |

### `add` — Dodaj: kolejka i propozycje

Adres: `#/add`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Dodaj do magazynu** | | | | | |
| Codzienne `add.tab.daily` | przejście: `#/add` | seg <br>`on` | 40 | 44 | — |
| Zamówienia · 97 `find.cat_title` | przejście: `#/add/orders` | seg <br>`` | 40 | 44 | — |
| Zdjęcie z telefonu Asystent rozpozna, Ty zatwierdzasz. `cam.n_of` | wybór pliku do wgrania (`intake-photo`) | quiet (way) <br>`way` | 163 | 75 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`intake-photo`) | quiet (input) <br>`` | 0 | 0 | — |
| Z galerii Kilka zdjęć naraz; każde to osobna rzecz. | wybór pliku do wgrania (`intake-gallery`) | quiet (way) <br>`way` | 163 | 75 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`intake-gallery`) | quiet (input) <br>`` | 0 | 0 | — |
| Kamera stołu Podgląd na żywo z przybliżaniem, zdjęcie trafia do kolejki. `cam.n_of` | otwiera podgląd kamery stołu, żeby sfotografować nową część (SPRZĘT) | quiet (way) <br>`way` | 163 | 94 | — |
| Opisz tekstem Nazwy i ilości; asystent je rozpozna. | otwiera okno „opisz tekstem” (zapis dopiero z formularza) | quiet (way) <br>`way` | 163 | 75 | — |
| Wpisz ręcznie Znasz nazwę albo numer katalogowy. | przejście: `#/add/manual` | pri <br>`way pri` | 163 | 75 | — |
| **▸ Do zatwierdzenia · 2** | | | | | |
| Zaproponuj miejsca jeszcze raz `add.places.btn` | ASYSTENT/ZAPIS: przelicza miejsca dla propozycji w kolejce | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zatwierdź wszystkie (2) `add.approve_all` | otwiera okno „zatwierdź wszystkie” (zapis dopiero w kolejnym kroku) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zaznacz widoczne (2) `sort.select_all` | zaznacza wszystkie propozycje | quiet <br>`btn quiet` | 44 | 44 | — |
| ASYSTENT P1151 Nowa część Moduł Bluetooth Flywoo BT-NANO V3 (FPV, FW049V3) 1 Kategoria: Drony FPV → Moduły FPV ok. 25 × 23 mm Bluetooth do konfiguracji kontrolera lotu w aplikacji, przydatny przy dronach FPV, ale nie jest niezbędny do żadnego projektu z profilu. Drony FPV D21 FPV MODULY PROPOZYCJA ASYSTENTA Włóż do D21 Wybierz pudełko… Bez pudełka Malutki moduł Bluetooth BLE 4.0 do kontrolerów lotu dronów FPV (konfiguracja przez aplikację SpeedyBee). Wersja V3: nowy MCU i oprogramowanie, szybsze i stabilniejsze łączenie z Androidem. Na opakowaniu: [A118] FLYWOO BT-NANO V3, FW049V3. Szukaj: BT-NANO ¦ BT NANO ¦ Flywoo Bluetooth ¦ moduł BT do FC ¦ FW049V3 ZE STRONY 11 parametrów MyFPV (Flywoo) Producent: Flywoo · Indeks sklepu (SKU): FW049V3 · Zasilanie: 3,3–5 V · Zasięg: 30 m … Zatwierdź, włóż i drukuj Zatwierdź Zatwierdź i drukuj etykietę Popraw ⚡ Zmierz testerem Odrzuć `quick.layout_now` | wybiera propozycję do podglądu | quiet (prop) <br>`prop card sel` | 561 | 1216 | — |
| „Otwórz kartę tej rzeczy” (ikona) `add.open_item` | otwiera okno edycji propozycji (zapis dopiero z formularza) | quiet (prop-photo) <br>`prop-photo` | 160 | 245 | to samo co „Moduł Bluetooth Flywoo BT-NA”, „Popraw” |
| on | zaznacza lub odznacza propozycję | pole zaznaczenia <br>`` | 24 | 24 | — |
| **▸ Moduł Bluetooth Flywoo BT-NANO V3 (FPV, FW049V3)** | | | | | |
| Moduł Bluetooth Flywoo BT-NANO V3 (FPV, FW049V3) | otwiera okno edycji propozycji (zapis dopiero z formularza) | quiet (plain) <br>`plain linkish` | 24 | 72 | to samo co „„Otwórz kartę tej rzeczy” (i”, „Popraw” |
| Włóż do D21 `boxes.find_put` | ZAPIS: ustawia pudełko z podpowiedzi dla propozycji | quiet <br>`btn quiet` | 44 | 44 | — |
| Wybierz pudełko… `manual.box_other` | otwiera wybór innego pudełka dla pozycji | quiet <br>`btn quiet` | 44 | 44 | — |
| Bez pudełka `lists.no_box` | ZAPIS: oznacza pozycję jako „luzem, bez pudełka” | quiet <br>`btn quiet` | 44 | 44 | — |
| MyFPV (Flywoo) | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`` | 16 | 16 | — |
| Zatwierdź, włóż i drukuj `add.approve_put_print` | ZAPIS: zapisuje miejsce i zatwierdza propozycję | pri <br>`btn pri` | 44 | 44 | — |
| Zatwierdź `add.approve` | ZAPIS: zatwierdza propozycję (część trafia do magazynu) | quiet <br>`btn quiet` | 44 | 44 | — |
| Zatwierdź i drukuj etykietę `add.approve_print` | ZAPIS: zatwierdza propozycję i drukuje etykietę torebki | quiet <br>`btn quiet` | 44 | 44 | — |
| Popraw `add.edit` | otwiera okno edycji propozycji (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „„Otwórz kartę tej rzeczy” (i”, „Moduł Bluetooth Flywoo BT-NA” |
| ⚡ Zmierz testerem | otwiera okno pomiaru testerem dla propozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Odrzuć `add.reject` | otwiera okno odrzucenia propozycji (zapis dopiero z formularza) | quiet <br>`btn quiet` | 44 | 44 | — |
| ASYSTENT P1150 Nowa część Kabel koncentryczny CADDXFPV VISTA 14 cm (C0PJ-W0014) 1 Kategoria: Drony FPV → Akcesoria Zapasowy kabel Vista 14 cm przyda się przy naprawie lub przebudowie drona z Vistą (np. CineLog35), ale to drobny akcesoryjny element. D21 FPV MODULY PROPOZYCJA ASYSTENTA Włóż do D21 Wybierz pudełko… Bez pudełka Zapasowy kabel koncentryczny 14 cm do modułu Caddx/Walksnail Vista (cyfrowy system HD FPV), łączy moduł Vista z kamerą. Fabrycznie zapakowany w woreczek antystatyczny z etykietą „CADDXFPV, Model No. C0PJ-W0014, VISTA Coaxial Cable (14cm)”. Szukaj: Vista coaxial cable ¦ kabel koncentryczny Vista ¦ C0PJ-W0014 ¦ 14cm ZE STRONY 8 parametrów · zdjęcie MEGADRON Producent: CADDXFPV · Symbol / model: C0PJ-W0014 · SKU sklepu (MEGADRON): 29224 · Długość kabla: 14 cm … UWAGA Nazwa i model z etykiety na woreczku (odczytane z powiększenia: C0PJ-W0014, zgodne ze stroną megadron.pl). Rozmiaru nie podano z maty — kabel zakrzywiony w woreczku, długość 14 cm z etykiety. Zatwierdź, włóż i drukuj Zatwierdź Zatwierdź i drukuj etykietę Popraw ⚡ Zmierz testerem Odrzuć `cam.n_of` | wybiera propozycję do podglądu | quiet (prop) <br>`prop card` | 599 | — | to samo co „Asystent P1150 Nowa część Ka” |
| „Otwórz kartę tej rzeczy” (ikona) `add.open_item` | otwiera okno edycji propozycji (zapis dopiero z formularza) | quiet (prop-photo) <br>`prop-photo` | 160 | 245 | to samo co „Kabel koncentryczny CADDXFPV”, „Popraw” |
| on | zaznacza lub odznacza propozycję | pole zaznaczenia <br>`` | 24 | 24 | — |
| **▸ Kabel koncentryczny CADDXFPV VISTA 14 cm (C0PJ-W0014)** | | | | | |
| Kabel koncentryczny CADDXFPV VISTA 14 cm (C0PJ-W0014) | otwiera okno edycji propozycji (zapis dopiero z formularza) | quiet (plain) <br>`plain linkish` | 24 | 72 | to samo co „„Otwórz kartę tej rzeczy” (i”, „Popraw” |
| Włóż do D21 `boxes.find_put` | ZAPIS: ustawia pudełko z podpowiedzi dla propozycji | quiet <br>`btn quiet` | 44 | 44 | — |
| Wybierz pudełko… `manual.box_other` | otwiera wybór innego pudełka dla pozycji | quiet <br>`btn quiet` | 44 | 44 | — |
| Bez pudełka `lists.no_box` | ZAPIS: oznacza pozycję jako „luzem, bez pudełka” | quiet <br>`btn quiet` | 44 | 44 | — |
| MEGADRON | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`` | 16 | 16 | — |
| Zatwierdź, włóż i drukuj `add.approve_put_print` | ZAPIS: zapisuje miejsce i zatwierdza propozycję | pri <br>`btn pri` | 44 | 44 | — |
| Zatwierdź `add.approve` | ZAPIS: zatwierdza propozycję (część trafia do magazynu) | quiet <br>`btn quiet` | 44 | 44 | — |
| Zatwierdź i drukuj etykietę `add.approve_print` | ZAPIS: zatwierdza propozycję i drukuje etykietę torebki | quiet <br>`btn quiet` | 44 | 44 | — |
| Popraw `add.edit` | otwiera okno edycji propozycji (zapis dopiero z formularza) | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „„Otwórz kartę tej rzeczy” (i”, „Kabel koncentryczny CADDXFPV” |
| ⚡ Zmierz testerem | otwiera okno pomiaru testerem dla propozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Odrzuć `add.reject` | otwiera okno odrzucenia propozycji (zapis dopiero z formularza) | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ Moduł Bluetooth Flywoo BT-NANO V3 (FPV, FW049V3)** | | | | | |
| Asystent P1150 Nowa część Kabel koncentryczny CADDXFPV VISTA 14 cm (C0PJ-W0014) 1 Kategoria: Drony FPV → Akcesoria Zapasowy kabel Vista 14 cm przyda się przy naprawie lub przebudowie drona z Vistą (np. CineLog35), ale to drobny akcesoryjny element. D21 FPV MODULY Propozycja asystenta Włóż do D21Wybierz pudełko…Bez pudełka Zapasowy kabel koncentryczny 14 cm do modułu Caddx/Walksnail Vista (cyfrowy system HD FPV), łączy moduł Vista z kamerą. Fabrycznie zapakowany w woreczek antystatyczny z etykietą „CADDXFPV, Model No. C0PJ-W0014, VISTA Coaxial Cable (14cm)”. Szukaj: Vista coaxial cable ¦ kabel koncentryczny Vista ¦ C0PJ-W0014 ¦ 14cm Ze strony 8 parametrów · zdjęcie MEGADRON Producent: CADDXFPV · Symbol / model: C0PJ-W0014 · SKU sklepu (MEGADRON): 29224 · Długość kabla: 14 cm … Uwaga Nazwa i model z etykiety na woreczku (odczytane z powiększenia: C0PJ-W0014, zgodne ze stroną megadron.pl). Rozmiaru nie podano z maty — kabel zakrzywiony w woreczku, długość 14 cm z etykiety. Zatwierdź, włóż i drukuj Zatwierdź Zatwierdź i drukuj etykietę Popraw ⚡ Zmierz testerem Odrzuć `cam.n_of` | wybiera propozycję do podglądu | quiet (prop) <br>`prop card` | — | 1239 | to samo co „ASYSTENT P1150 Nowa część Ka” |

### `add-item` — Dodaj: pozycja kolejki (okno rzeczy) (okno)

Adres: `#/add/item/809`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Ta rzecz · P1151** | | | | | |
| „Pokaż to ujęcie” (ikona) `thing.shot_view` | zmienia pokazywane zdjęcie pozycji | quiet (tshot-img) <br>`tshot-img` | 60 | 60 | — |
| Dodaj ujęcie `thing.shot_add` | wybór pliku do wgrania (`thing-shot`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`thing-shot`) | quiet (input) <br>`` | 0 | 0 | — |
| Z pliku `thing.shot_file` | wybór pliku do wgrania (`thing-shot`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`thing-shot`) | quiet (input) <br>`` | 0 | 0 | — |
| Kamera stołu `module.camera` | robi zdjęcie kamerą stołu (SPRZĘT) do pozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dopisz notatkę `thing.note_add` | pokazuje albo chowa pole notatki pozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| „Mniej” (ikona) `thing.less` | ZAPIS: zmienia liczbę sztuk pozycji w kolejce | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| „Więcej” (ikona) `nav.more` | ZAPIS: zmienia liczbę sztuk pozycji w kolejce | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| „Zapisz liczbę sztuk” (ikona) `thing.qty_save` | wysyła formularz `thing-qty` | icon <br>`btn quiet icon` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno pomiaru testerem dla pozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wybierz pudełko `sort.choose` | otwiera wybór pudełka dla pozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Do pudełka odzysku · pierwsza wolna P1-01 `thing.slot` | ZAPIS: ustawia podpowiedziane miejsce | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zamknij `common.close` | zamyka okno | pri <br>`btn pri big` | 64 | 64 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Wstrzymaj — wróci do kolejki `thing.hold` | ASYSTENT: zleca rozpoznanie pozycji (albo wstrzymuje) | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń tę rzecz `thing.discard` | ZAPIS: usuwa pozycję z kolejki | quiet <br>`btn quiet danger` | 44 | 44 | — |

### `sheet-add-text` — Dodaj: opis tekstem (okno)

Adres: `#/add`; dojście: klik `add-text`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Opisz tekstem** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Rozpoznaj `add.queue.ask` | wysyła formularz `add-text` (wyłączony) | pri <br>`btn pri` | 44 | 44 | — |

### `sheet-add-edit` — Dodaj: edycja propozycji (okno)

Adres: `#/add`; dojście: klik `prop-edit`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Popraw propozycję · P1151** | | | | | |
| „Pokaż to ujęcie” (ikona) `thing.shot_view` | zmienia pokazywane zdjęcie pozycji | quiet (tshot-img) <br>`tshot-img` | 60 | 60 | — |
| Dodaj ujęcie `thing.shot_add` | wybór pliku do wgrania (`thing-shot`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`thing-shot`) | quiet (input) <br>`` | 0 | 0 | — |
| Z pliku `thing.shot_file` | wybór pliku do wgrania (`thing-shot`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`thing-shot`) | quiet (input) <br>`` | 0 | 0 | — |
| Kamera stołu `module.camera` | robi zdjęcie kamerą stołu (SPRZĘT) do pozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wybierz pudełko `sort.choose` | ustawia pudełko w oknie edycji propozycji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Drony FPV → Moduły FPV | wysyła formularz `prop-edit` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Zapisz `card.save` | wysyła formularz `prop-edit` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zapisz i zatwierdź `add.save_approve` | wysyła formularz `prop-edit` | pri <br>`btn pri` | 44 | 44 | — |
| ⚡ Zmierz testerem | otwiera okno pomiaru testerem dla propozycji | quiet <br>`btn quiet` | 44 | 44 | — |
| Analizuj ponownie `add.again` | wysyła formularz `prop-reanalyse` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Odrzuć `add.reject` | otwiera okno odrzucenia propozycji (zapis dopiero z formularza) | quiet <br>`btn quiet danger` | 44 | 44 | — |

### `sheet-add-reject` — Dodaj: odrzucenie propozycji (okno)

Adres: `#/add`; dojście: klik `prop-reject`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Odrzucić tę propozycję?** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Odrzuć `add.reject` | wysyła formularz `prop-reject` | zwykły z obwódką (danger) <br>`btn danger` | 44 | 44 | — |

### `sheet-add-approve-all` — Dodaj: zatwierdź wszystkie (okno)

Adres: `#/add`; dojście: klik `prop-approve-all`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Zatwierdzić 2 propozycje?** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Zatwierdź wszystkie (2) `add.approve_all` | ZAPIS: zatwierdza wszystkie propozycje | pri <br>`btn pri` | 44 | 44 | — |

### `add-manual` — Dodaj ręcznie

Adres: `#/add/manual`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Do dodania `nav.add_queue` | przejście: `#/add` | link <br>`` | 24 | 48 | — |
| **▸ Nowa część** | | | | | |
| Jedna część `series.one` | przejście: `#/add/manual` | seg <br>`on` | 40 | — | — |
| Seria `series.mode` | przejście: `#/add/series` | seg <br>`` | 40 | — | — |
| **▸ 1 · NAZWA** | | | | | |
| Niech asystent zaproponuje `manual.category_assistant` | wysyła formularz `manual` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Niech asystent zaproponuje `manual.category_assistant` | wysyła formularz `manual` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| **▸ ZDJĘCIA · OPCJONALNE** | | | | | |
| Zrób zdjęcie `manual.photo_camera` | wybór pliku do wgrania (`manual-photo`) | zwykły z obwódką <br>`btn` | 44 | — | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`manual-photo`) | quiet (input) <br>`` | 0 | — | — |
| Z plików `manual.photo_files` | wybór pliku do wgrania (`manual-photo`) | ghost (z obwódką) <br>`btn ghost` | 44 | — | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`manual-photo`) | quiet (input) <br>`` | 0 | — | — |
| **▸ 2 · ILE** | | | | | |
| Dokładna `card.q.exact` | wybiera rodzaj ilości w formularzu | seg <br>`on` | 40 | — | — |
| Około `card.q.approx` | wybiera rodzaj ilości w formularzu | seg <br>`` | 40 | — | — |
| Jest `card.q.some` | wybiera rodzaj ilości w formularzu | seg <br>`` | 40 | — | — |
| „-1” (ikona) | zmienia ilość w formularzu o 1 | icon (z obwódką) <br>`btn icon` | 44 | — | — |
| „+1” (ikona) `card.strip_more` | zmienia ilość w formularzu o 1 | icon (z obwódką) <br>`btn icon` | 44 | — | to samo co „+1” |
| +1 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | 44 | — | to samo co „„+1” (ikona)” |
| +5 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | 44 | — | — |
| +10 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | 44 | — | — |
| +50 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | 44 | — | — |
| **▸ 3 · PUDEŁKO** | | | | | |
| Wybierz pudełko `sort.choose` | otwiera wybór pudełka w formularzu | zwykły z obwódką <br>`btn` | 44 | — | — |
| **▸ 4 · SZCZEGÓŁY · OPCJONALNE** | | | | | |
| Nieznany `mount.unknown` | wysyła formularz `manual` | pole wyboru (z obwódką) <br>`inp` | 48 | — | — |
| Wyślij i wpisz następną `manual.save_next` | wysyła formularz `manual` | zwykły z obwódką <br>`btn` | 44 | — | — |
| Wyślij do weryfikacji `manual.save` | wysyła formularz `manual` | pri <br>`btn pri` | 44 | — | — |
| **▸ 1 · NAZWA** | | | | | |
| Dalej `welcome.continue` | przechodzi do następnego / poprzedniego kroku formularza | pri <br>`btn pri` | — | 44 | — |

### `sheet-manual-pick` — Dodaj ręcznie: wybór pudełka (okno)

Adres: `#/add/manual`; dojście: klik `manual-pick`. Widoczne na: komputer.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | — | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | — | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Do którego pudełka?** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator nowego pudełka | zwykły z obwódką <br>`btn` | 44 | — | — |
| **▸ WSZYSTKIE PUDEŁKA** | | | | | |
| D01 D01 PROGRAMATORY 19 … (×98 wierszy) | ZAPIS: wybiera pudełko (przenosi / wkłada część albo zapisuje wybór — zależnie od okna) | wiersz-wybór <br>`pick` | 52 | — | — |

### `add-series` — Dodaj serię

Adres: `#/add/series`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Do dodania `nav.add_queue` | przejście: `#/add` | link <br>`` | 24 | 48 | — |
| **▸ Wpisuję całą kuwetę** | | | | | |
| Jedna część `series.one` | przejście: `#/add/manual` | seg <br>`` | 40 | 44 | — |
| Seria `series.mode` | przejście: `#/add/series` | seg <br>`on` | 40 | 44 | — |
| **▸ WYBIERZ PUDEŁKO, DO KTÓREGO IDZIE WSZYSTKO.** | | | | | |
| Wybierz pudełko `sort.choose` | otwiera wybór pudełka dla serii | pri <br>`btn pri` | 44 | 44 | — |
| Dodaj `nav.add` | wysyła formularz `series` (wyłączony) | pri <br>`btn pri` | 64 | 44 | — |
| Niech asystent zaproponuje `manual.category_assistant` | wysyła formularz `series` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |

### `sheet-series-pick` — Dodaj serię: wybór pudełka (okno)

Adres: `#/add/series`; dojście: klik `series-pick`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Do którego pudełka?** | | | | | |
| Dodaj pudełko `boxes.new_top` | otwiera kreator nowego pudełka | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ WSZYSTKIE PUDEŁKA** | | | | | |
| D01 D01 PROGRAMATORY 19 … (×98 wierszy) | ZAPIS: wybiera pudełko (przenosi / wkłada część albo zapisuje wybór — zależnie od okna) | wiersz-wybór <br>`pick` | 52 | 52 | — |

### `recovery` — Odzysk

Adres: `#/recovery`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 44 części czekają na odłożenie** | | | | | |
| Następna `rec.next_one` | pomija bieżącą część (przechodzi do następnej) | zwykły z obwódką <br>`btn nophone` | 44 | — | to samo co „Pomiń” |
| Dodaj płytkę z kamery `rec.new_board` | przejście: `#/module/camera/recovery` | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „NA PŁYTCE 24 Zaznaczone na z”, „NA PŁYTCE 24” |
| NA PŁYTCE 24 Zaznaczone na zdjęciach płytek, jeszcze nie wyjęte. | przejście: `#/module/camera/recovery` | link <br>`tile` | 156 | — | to samo co „Dodaj płytkę z kamery”, „NA PŁYTCE 24” |
| **▸ NA PŁYTCE** | | | | | |
| DO SPRAWDZENIA 0 Zatwierdzasz je na ekranie Dodaj. | przejście: `#/add` | link <br>`tile` | 156 | — | to samo co „DO SPRAWDZENIA 0” |
| **▸ ODŁOŻONE** | | | | | |
| Zapytaj asystenta o pudełka dla wszystkich (40) `rec.ask_all` | ASYSTENT: pyta o pudełka dla zaznaczonych części | zwykły z obwódką <br>`btn multiline` | 44 | 58 | — |
| Zaznacz widoczne (44) `sort.select_all` | zaznacza wszystkie części | quiet <br>`btn quiet` | 44 | 44 | — |
| „Gniazdo jack 3,5 mm na płytkę” (ikona) | otwiera podgląd części w oknie | quiet (prop-photo) <br>`prop-photo` | 160 | 242 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| on … (×44 wierszy) | zaznacza lub odznacza część do zapytania asystenta | pole zaznaczenia <br>`` | 24 | 24 | — |
| #677 … (×44 wierszy) | otwiera podgląd części w oknie | chip <br>`chip no pq` | 28 | 28 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| **▸ Gniazdo jack 3,5 mm na płytkę** | | | | | |
| Gniazdo jack 3,5 mm na płytkę | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 23 | 47 | — |
| 01 | wybiera przegródkę na rysunku pudełka | z obwódką (free) <br>`free on` | 28 | 28 | — |
| 02 … (×14 wierszy) | wybiera przegródkę na rysunku pudełka | z obwódką (free) <br>`free` | 28 | 28 | — |
| Wybierz pudełko… `manual.box_other` | otwiera wybór innego pudełka | quiet <br>`btn quiet` | 44 | 44 | — |
| K01 PUDLO ZBIORCZE | wybiera jedną z podpowiedzi miejsca | quiet <br>`btn quiet` | 36 | 36 | — |
| D17 ANTENY GSM/LTE/INNE | wybiera jedną z podpowiedzi miejsca | quiet <br>`btn quiet` | 36 | 36 | — |
| M16 ZŁĄCZA USB · 01 `find.cat_title` | wybiera jedną z podpowiedzi miejsca | quiet <br>`btn quiet` | 36 | 36 | — |
| M17 ZŁĄCZA HDMI / DP · 01 `find.cat_title` | wybiera jedną z podpowiedzi miejsca | quiet <br>`btn quiet` | 36 | 36 | — |
| Włóż do M18/01 `boxes.find_put` | ZAPIS: odkłada część do wybranego miejsca | pri <br>`btn pri` | 44 | 68 | — |
| Zapytaj ponownie `card.sug_again` | ASYSTENT: pyta o pudełko dla jednej części | zwykły z obwódką <br>`btn` | 44 | 50 | — |
| Pomiń `rec.skip` | pomija bieżącą część (przechodzi do następnej) | quiet <br>`btn quiet` | 44 | 44 | to samo co „Następna” |
| ISO1540 izolator I2C dwukierunkowy  … (×43 wierszy) `hlbb.sum_failed` | otwiera podgląd części w oknie | quiet (qopen) <br>`qopen row grow` | 56–152 | 92–200 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| ISO1540 izolator I2C dwukierunkowy  … (×43 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 20–44 | 44–116 | — |
| Włóż do pudełka … (×43 wierszy) `card.put_in_box` | wybiera partię do odłożenia | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ P1 · Odzysk** | | | | | |
| 01 | przycisk formularza `?` | quiet (slot) <br>`slot next` | 34 | 44 | — |
| 02 … (×52 wierszy) | przycisk formularza `?` | quiet (slot) <br>`slot free` | 34 | 44 | — |
| 03 … (×43 wierszy) | wybiera partię do odłożenia | quiet (slot) <br>`slot place` | 34 | 44 | — |
| Zapisz … (×4 wierszy) `card.save` | wysyła formularz `rec-box-slots` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ P4 · Odzysk** | | | | | |
| Usuń to pudełko `rec.remove_box` | ZAPIS: usuwa ostatnie pudełko odzysku | quiet <br>`btn quiet` | 44 | 44 | — |
| Dodaj pudełko odzysku `rec.add_box` | ZAPIS: dodaje pudełko odzysku | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ 44 części czekają na odłożenie** | | | | | |
| NA PŁYTCE 24 | przejście: `#/module/camera/recovery` | link <br>`tile` | — | 90 | to samo co „Dodaj płytkę z kamery”, „NA PŁYTCE 24 Zaznaczone na z” |
| **▸ NA PŁYTCE** | | | | | |
| DO SPRAWDZENIA 0 | przejście: `#/add` | link <br>`tile` | — | 90 | to samo co „DO SPRAWDZENIA 0 Zatwierdzas” |

### `projects` — Projekty

Adres: `#/projects`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ 2 projekty** | | | | | |
| Lista zakupów `proj.shopping` | przejście: `#/shopping` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Importuj BOM.md `proj.import` | wybór pliku do wgrania (`bom-import`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`bom-import`) | quiet (input) <br>`` | 0 | 0 | — |
| Dodaj projekt `proj.add` | otwiera okno „Nowy projekt” | pri <br>`btn pri` | 44 | 44 | — |
| PR4 ExpressLRS RX Nano 2.4 GHz (czerwone płytki) Pomysł Złożyć odbiorniki ExpressLRS 2,4 GHz z zapasu czerwonych płytek RX_Nano v1.2 (ESP-01F + SX1280) do dronów FPV. Mapa montażu z odhaczaniem kliknięciem w linkach projektu. 1 / 14 części na stanie brakuje 6 · do decyzji 7 `cam.n_of` | przejście: `#/project/4` | link <br>`card col proj` | 493 | 489 | — |
| **▸ PR4 ExpressLRS RX Nano 2.4 GHz (czerwone płytki)** | | | | | |
| PR3 Regualtor Temperatury Pomysł wymiana termostatu eRelax 16 / 29 części na stanie brakuje 8 · do decyzji 4 · do kupienia 9 `find.cat_title` | przejście: `#/project/3` | link <br>`card col proj` | 493 | 408 | — |

### `sheet-project-new` — Projekty: nowy projekt (okno)

Adres: `#/projects`; dojście: klik `proj-new`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Nowy projekt** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Dodaj projekt `proj.add` | wysyła formularz `proj-form` | pri <br>`btn pri` | 44 | 44 | — |

### `board` — Projekt: układ tablicy (domyślny)

Adres: `#/project/4`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Projekty `nav.projects` | przejście: `#/projects` | link <br>`` | 24 | 48 | — |
| „Zmień okładkę” (ikona) `cover.change` | otwiera okno okładki projektu | icon (z obwódką) <br>`pcover-btn none` | 99 | 66 | — |
| **▸ ExpressLRS RX Nano 2.4 GHz (czerwone płytki)** | | | | | |
| Pomysł `proj.st.idea` | ZAPIS: zmienia stan projektu | seg <br>`on` | 40 | 44 | — |
| W budowie `proj.st.building` | ZAPIS: zmienia stan projektu | seg <br>`` | 40 | 44 | — |
| Działa `proj.st.works` | ZAPIS: zmienia stan projektu | seg <br>`` | 40 | 44 | — |
| Odłożony `proj.st.shelved` | ZAPIS: zmienia stan projektu | seg <br>`` | 40 | 44 | — |
| Zbieram `pick.open` | przejście: `#/project/4/pick` | pri <br>`btn pri` | 44 | 44 | — |
| „Więcej działań projektu” (ikona) `proj.more` | otwiera menu „⋯” projektu | icon <br>`btn quiet icon` | 44 | 44 | — |
| Zwiń wszystko `boxes.fold_all` | zwija lub rozwija wszystkie bloki tablicy | quiet <br>`btn quiet` | 44 | 44 | — |
| Tablica `pb.board` | przełącza układ strony projektu (tablica / klasyczny) — zapamiętane w przeglądarce | seg <br>`on` | 40 | 44 | — |
| Klasyczny `pb.classic` | przełącza układ strony projektu (tablica / klasyczny) — zapamiętane w przeglądarce | seg <br>`` | 40 | 44 | — |
| LISTA CZĘŚCI `proj.list` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ LISTA CZĘŚCI** | | | | | |
| „Rozciągnij blok na całą szerokość” … (×7 wierszy) `pb.wide` | przesuwa blok tablicy na całą szerokość / do kolumny | icon <br>`dragh pbwide` | 32 | — | — |
| „Przeciągnij, żeby przestawić blok  … (×7 wierszy) `pb.drag` | uchwyt do przeciągania bloku (zmiana kolejności, zapamiętana w przeglądarce) | icon <br>`dragh` | 32 | 32 | — |
| Do załatwienia 13 | przełącza listę części: otwarte / wszystkie | seg <br>`on` | 40 | 44 | — |
| Wszystkie 14 | przełącza listę części: otwarte / wszystkie | seg <br>`` | 40 | 44 | — |
| Lista zakupów `proj.shopping` | przejście: `#/shopping` | quiet <br>`btn quiet` | 44 | 44 | — |
| Odbiornik ExpressLRS 2,4 GHz RX_Nan … (×8 wierszy) | otwiera podgląd części w oknie | quiet (pchip) <br>`pchip` | 124–148 | 66–90 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Odbiornik ExpressLRS 2,4 GHz RX_Nan … (×8 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 48–72 | 48–72 | — |
| #1603 … (×8 wierszy) | otwiera podgląd części w oknie | chip <br>`chip no pq` | 28 | 28 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Do kupienia … (×13 wierszy) `proj.to_buy` | ZAPIS: zmienia stan linii listy części projektu | zwykły z obwódką <br>`btn` | 40 | 44 | — |
| „Powiąż, edytuj albo usuń tę pozycj … (×13 wierszy) `proj.line_more` | otwiera menu linii projektu | icon <br>`btn quiet icon` | 40 | 44 | — |
| Dodaj `nav.add` | wysyła formularz `pl-add` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Importuj BOM.md `proj.import` | wybór pliku do wgrania (`bom-import`) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`bom-import`) | quiet (input) <br>`` | 0 | 0 | — |
| UWAGI `hist.field.notes` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ UWAGI** | | | | | |
| Edytuj `proj.edit` | otwiera okno edycji projektu | quiet <br>`btn quiet` | 44 | 44 | — |
| LINKI `pw.links` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ LINKI** | | | | | |
| Dodaj link `pw.link_add` | otwiera okno „Nowe łącze” projektu | quiet <br>`btn quiet` | 44 | 44 | — |
| Mapa montażu – klik w część = przylutowana | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`grow` | 24 | 48 | — |
| „Edytuj” (ikona) `proj.edit` | otwiera okno edycji łącza | icon <br>`btn quiet icon` | 44 | 44 | — |
| Repo drony-fpv (pcb/rx-nano) | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`grow` | 24 | 48 | — |
| „Edytuj” (ikona) `proj.edit` | otwiera okno edycji łącza | icon <br>`btn quiet icon` | 44 | 44 | — |
| Projekt RX_Nano (ExpressLRS-Hardware) | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`grow` | 24 | 48 | — |
| „Edytuj” (ikona) `proj.edit` | otwiera okno edycji łącza | icon <br>`btn quiet icon` | 44 | 44 | — |
| MONTAŻ PŁYTKI `hlbb.title_pcb` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ MONTAŻ PŁYTKI** | | | | | |
| Otwórz mapę montażu `hlbb.map_open` | otwiera plik / adres `/api/hub/projects/files/908?inline=true` | pri <br>`btn pri` | 44 | 44 | — |
| Wczytaj z hlbb `hlbb.load` | wybór pliku do wgrania (`hlbb-files`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`hlbb-files`) | quiet (input) <br>`` | 0 | 0 | — |
| Wybierz katalog `hlbb.folder` | wybór pliku do wgrania (`hlbb-files`) | ghost (z obwódką) <br>`btn ghost` | 44 | — | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`hlbb-files`) | quiet (input) <br>`` | 0 | — | — |
| Pliki z hlbb · 1 `cam.n_of` | rozwija lub zwija blok | quiet (sm) <br>`sm mut` | 19 | 43 | — |
| montaz-rx-nano-v1.2.html | otwiera plik / adres `/api/hub/projects/files/908` | link <br>`grow` | 19 | 19 | — |
| PLIKI `pw.files` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ PLIKI** | | | | | |
| szmidtpiotr/drony-fpv · main `find.cat_title` | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`sm` | 19 | 19 | — |
| Schemat `pw.kind.schematic` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Płytka `pw.kind.pcb` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Gerbery `pw.kind.gerbers` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Lista części `proj.list` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Modele 3D `pw.kind.3d` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Montaż `find.mount` | otwiera plik / adres `/api/hub/projects/files/908?inline=true` | zwykły z obwódką <br>`btn fbtn` | 44 | 44 | — |
| Sprawdź mapę plików `pw.map_confirm` | otwiera okno mapy montażu | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wgraj plik `pw.upload` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| ZAMÓWIONE / ZBUDOWANE `pw.revisions` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ B** | | | | | |
| pliki z rev-B `cam.n_of` | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`sm` | 19 | 19 | — |
| „Uwagi” (ikona) `card.notes` | otwiera okno notatki wersji | icon <br>`btn quiet icon` | 44 | 44 | — |
| **▸ A** | | | | | |
| pliki z rev-A `cam.n_of` | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`sm` | 19 | 19 | — |
| „Uwagi” (ikona) `card.notes` | otwiera okno notatki wersji | icon <br>`btn quiet icon` | 44 | 44 | — |
| Oznacz płytkę jako zamówioną `pw.mark_ordered` | otwiera okno potwierdzenia nowej wersji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Nowy egzemplarz `pw.new_build` | otwiera okno potwierdzenia nowej wersji | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Co to jest rewizja? `pw.rev_what` | rozwija lub zwija blok | quiet (sm) <br>`sm` | 19 | 43 | — |
| ZDJĘCIA `set.sup.give.photo` | zwija lub rozwija blok tablicy projektu (zapamiętane w przeglądarce) | quiet (row) <br>`row disc grow` | 36 | 36 | — |
| **▸ ZDJĘCIA** | | | | | |
| Dołącz zdjęcie `pw.photo_add` | otwiera okno: skąd zdjęcie do projektu | quiet <br>`btn quiet` | 44 | 44 | — |

### `project` — Projekt: układ klasyczny (okno)

Adres: `#/project/4`; dojście: klik `proj-layout`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Projekty `nav.projects` | przejście: `#/projects` | link <br>`` | 24 | 48 | — |
| „Zmień okładkę” (ikona) `cover.change` | otwiera okno okładki projektu | icon (z obwódką) <br>`pcover-btn none` | 66 | 66 | — |
| **▸ ExpressLRS RX Nano 2.4 GHz (czerwone płytki)** | | | | | |
| Pomysł `proj.st.idea` | ZAPIS: zmienia stan projektu | seg <br>`on` | 40 | 44 | — |
| W budowie `proj.st.building` | ZAPIS: zmienia stan projektu | seg <br>`` | 40 | 44 | — |
| Działa `proj.st.works` | ZAPIS: zmienia stan projektu | seg <br>`` | 40 | 44 | — |
| Odłożony `proj.st.shelved` | ZAPIS: zmienia stan projektu | seg <br>`` | 40 | 44 | — |
| Zbieram `pick.open` | przejście: `#/project/4/pick` | pri <br>`btn pri` | 44 | 44 | — |
| „Więcej działań projektu” (ikona) `proj.more` | otwiera menu „⋯” projektu | icon <br>`btn quiet icon` | 44 | 44 | — |
| Tablica `pb.board` | przełącza układ strony projektu (tablica / klasyczny) — zapamiętane w przeglądarce | seg <br>`` | 40 | 44 | — |
| Klasyczny `pb.classic` | przełącza układ strony projektu (tablica / klasyczny) — zapamiętane w przeglądarce | seg <br>`on` | 40 | 44 | — |
| **▸ LISTA CZĘŚCI** | | | | | |
| Odbiornik ExpressLRS 2,4 GHz RX_Nan … (×9 wierszy) | otwiera podgląd części w oknie | quiet (pchip) <br>`pchip` | 36–90 | 66–90 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Odbiornik ExpressLRS 2,4 GHz RX_Nan … (×9 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 24–48 | 48–72 | — |
| #1603 … (×9 wierszy) | otwiera podgląd części w oknie | chip <br>`chip no pq` | 28 | 28 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Do kupienia … (×13 wierszy) `proj.to_buy` | ZAPIS: zmienia stan linii listy części projektu | zwykły z obwódką <br>`btn` | 40 | 44 | — |
| „Powiąż, edytuj albo usuń tę pozycj … (×14 wierszy) `proj.line_more` | otwiera menu linii projektu | icon <br>`btn quiet icon` | 40 | 44 | — |
| Dodaj `nav.add` | wysyła formularz `pl-add` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Importuj BOM.md `proj.import` | wybór pliku do wgrania (`bom-import`) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`bom-import`) | quiet (input) <br>`` | 0 | 0 | — |
| **▸ MONTAŻ PŁYTKI** | | | | | |
| Otwórz mapę montażu `hlbb.map_open` | otwiera plik / adres `/api/hub/projects/files/908?inline=true` | pri <br>`btn pri` | 44 | 44 | — |
| Wczytaj z hlbb `hlbb.load` | wybór pliku do wgrania (`hlbb-files`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`hlbb-files`) | quiet (input) <br>`` | 0 | 0 | — |
| Wybierz katalog `hlbb.folder` | wybór pliku do wgrania (`hlbb-files`) | ghost (z obwódką) <br>`btn ghost` | 44 | — | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`hlbb-files`) | quiet (input) <br>`` | 0 | — | — |
| Pliki z hlbb · 1 `cam.n_of` | rozwija lub zwija blok | quiet (sm) <br>`sm mut` | 19 | 43 | — |
| montaz-rx-nano-v1.2.html | otwiera plik / adres `/api/hub/projects/files/908` | link <br>`grow` | 19 | 19 | — |
| **▸ DO ZDOBYCIA** | | | | | |
| Lista zakupów `proj.shopping` | przejście: `#/shopping` | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ PLIKI** | | | | | |
| szmidtpiotr/drony-fpv · main `find.cat_title` | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`sm` | 19 | 19 | — |
| Schemat `pw.kind.schematic` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Płytka `pw.kind.pcb` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Gerbery `pw.kind.gerbers` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Lista części `proj.list` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Modele 3D `pw.kind.3d` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost fbtn` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| Montaż `find.mount` | otwiera plik / adres `/api/hub/projects/files/908?inline=true` | zwykły z obwódką <br>`btn fbtn` | 44 | 44 | — |
| Sprawdź mapę plików `pw.map_confirm` | otwiera okno mapy montażu | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wgraj plik `pw.upload` | ZAPIS: wgrywa plik do projektu | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | to samo co „Brak pliku tego rodzaju — wgraj” |
| **▸ B** | | | | | |
| pliki z rev-B `cam.n_of` | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`sm` | 19 | 19 | — |
| „Uwagi” (ikona) `card.notes` | otwiera okno notatki wersji | icon <br>`btn quiet icon` | 44 | 44 | — |
| **▸ A** | | | | | |
| pliki z rev-A `cam.n_of` | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`sm` | 19 | 19 | — |
| „Uwagi” (ikona) `card.notes` | otwiera okno notatki wersji | icon <br>`btn quiet icon` | 44 | 44 | — |
| Oznacz płytkę jako zamówioną `pw.mark_ordered` | otwiera okno potwierdzenia nowej wersji | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Nowy egzemplarz `pw.new_build` | otwiera okno potwierdzenia nowej wersji | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Co to jest rewizja? `pw.rev_what` | rozwija lub zwija blok | quiet (sm) <br>`sm` | 19 | 43 | — |
| **▸ ZDJĘCIA** | | | | | |
| Dołącz zdjęcie `pw.photo_add` | otwiera okno: skąd zdjęcie do projektu | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ LINKI** | | | | | |
| Dodaj link `pw.link_add` | otwiera okno „Nowe łącze” projektu | quiet <br>`btn quiet` | 44 | 44 | — |
| Mapa montażu – klik w część = przylutowana | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`grow` | 48 | 48 | — |
| „Edytuj” (ikona) `proj.edit` | otwiera okno edycji łącza | icon <br>`btn quiet icon` | 44 | 44 | — |
| Repo drony-fpv (pcb/rx-nano) | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`grow` | 48 | 48 | — |
| „Edytuj” (ikona) `proj.edit` | otwiera okno edycji łącza | icon <br>`btn quiet icon` | 44 | 44 | — |
| Projekt RX_Nano (ExpressLRS-Hardware) | otwiera stronę zewnętrzną (sklep / dokument) | link <br>`grow` | 48 | 48 | — |
| „Edytuj” (ikona) `proj.edit` | otwiera okno edycji łącza | icon <br>`btn quiet icon` | 44 | 44 | — |

### `sheet-project-more` — Projekt: menu ⋯ (okno)

Adres: `#/project/4`; dojście: klik `proj-more`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ ExpressLRS RX Nano 2.4 GHz (czerwone płytki)** | | | | | |
| Sprawdź z magazynem `proj.recheck` | sprawdza ponownie dostępność części projektu | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Poproś asystenta o rozpisanie Asystent sprawdzi magazyn, dopisze wstępną listę części i wpisze swoje pytania do notatek. | ASYSTENT: zleca szkic projektu | wiersz-wybór <br>`pick` | 66 | 66 | — |
| Edytuj `proj.edit` | otwiera okno edycji projektu | wiersz-wybór <br>`pick` | 52 | 52 | — |
| Przywróć domyślny układ bloków `pb.reset` | przywraca domyślny układ tablicy | wiersz-wybór <br>`pick` | 52 | 52 | — |

### `sheet-project-cover` — Projekt: okładka (okno)

Adres: `#/project/4`; dojście: klik `cover-sheet`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Okładka** | | | | | |
| Wgraj zdjęcie okładki `cover.upload` | wybór pliku do wgrania (`cover-upload`) | pri <br>`btn pri` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`cover-upload`) | quiet (input) <br>`` | 0 | 0 | — |
| Zamknij `common.close` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-project-link` — Projekt: nowe łącze (okno)

Adres: `#/project/4`; dojście: klik `pw-link-new`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Dodaj link** | | | | | |
| Repozytorium `pw.link.repo` | wysyła formularz `pw-link` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Zapisz `card.save` | wysyła formularz `pw-link` | pri <br>`btn pri` | 44 | 44 | — |

### `project-pick` — Projekt: zbieranie części

Adres: `#/project/4/pick`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| PR4 ExpressLRS RX Nano 2.4 GHz (czerwone płytki) | przejście: `#/project/4` | link <br>`` | 24 | 48 | — |
| **▸ Zbieram części** | | | | | |
| Skanuj etykiety torebek `pick.scan` | włącza skaner kodów aparatem | pri <br>`btn pri` | 44 | 44 | — |
| Odhacz `pick.tick` | wysyła formularz `pick-number` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| on | przełącza „odejmij od stanu przy zbieraniu” | pole zaznaczenia <br>`` | 13 | 13 | — |

### `assembly` — Projekt: mapa montażu

Adres: `#/project/4/assembly`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Projekty `nav.projects` | przejście: `#/projects` | link <br>`` | 24 | 48 | — |
| PR4 | przejście: `#/project/4` | link <br>`` | 24 | 48 | — |
| Wgraj assembly.json `asm.upload` | wybór pliku do wgrania (`asm-upload`) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`asm-upload`) | quiet (input) <br>`` | 0 | 0 | — |

### `shopping` — Lista zakupów

Adres: `#/shopping`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Projekty `nav.projects` | przejście: `#/projects` | link <br>`` | 24 | 48 | — |
| **▸ 26 rzeczy do zdobycia** | | | | | |
| Sprawdź ceny `proj.check_prices` | ZAPIS (do pamięci cen): pobiera ceny ze sklepów | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Kopiuj listę `proj.copy_list` | kopiuje listę zakupów do schowka | pri <br>`btn pri` | 44 | 44 | — |
| ExpressLRS RX Nano 2.4 GHz (czerwon … (×26 wierszy) | przejście: `#/project/4` | link <br>`sm` | 19 | 19 | — |

### `assistant` — Asystent

Adres: `#/assistant`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Zlecenia asystenta** | | | | | |
| Oceń nieocenione · 278 `jobs.rate_unrated` | ASYSTENT: zleca ocenę nieocenionych części | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Oceń całą bazę · 1584 `jobs.rate_all` | otwiera okno „oceń wszystkie” (zapis dopiero po potwierdzeniu) | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Harmonogram i komputer `ast.to_settings` | przejście: `#/settings/assistant` | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ ROZPOZNAJ ZDJĘCIA** | | | | | |
| Nic nie czeka … (×4 wierszy) `add.empty_title` | ASYSTENT: uruchamia zlecenie od razu (wyłączony) | zwykły z obwódką <br>`btn runnow` | 44 | 44 | — |
| **▸ ROZPISANIE PROJEKTÓW** | | | | | |
| Pobierz brakujące datasheety `ast.datasheets` | ASYSTENT: zleca pobranie brakujących datasheetów | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ Przebiegi asystenta** | | | | | |
| Zapis sesji … (×30 wierszy) `ast.show_log` | rozwija lub zwija blok | quiet (sm) <br>`sm mut` | 19 | 43 | — |
| **▸ Dziennik** | | | | | |
| Wszystkie · 100 `find.cat_title` | filtruje listę zleceń asystenta | seg <br>`on` | 40 | 44 | — |
| Czeka · 0 `find.cat_title` | filtruje listę zleceń asystenta | seg <br>`` | 40 | 44 | — |
| W toku · 0 `find.cat_title` | filtruje listę zleceń asystenta | seg <br>`` | 40 | 44 | — |
| Gotowe · 99 `find.cat_title` | filtruje listę zleceń asystenta | seg <br>`` | 40 | 44 | — |
| Błąd · 1 `find.cat_title` | filtruje listę zleceń asystenta | seg <br>`` | 40 | 44 | — |
| **▸ GOTOWE — DO PRZEJRZENIA · 99** | | | | | |
| Pokaż jeszcze 89 `find.more` | pokazuje więcej zleceń | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |

### `sheet-assistant-rateall` — Asystent: oceń wszystkie (okno)

Adres: `#/assistant`; dojście: klik `rate-all-ask`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | 900 | 1050 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Ocenić wszystkie części od nowa?** | | | | | |
| Anuluj `common.cancel` | zamyka okno | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| Oceń całą bazę · 1584 `jobs.rate_all` | ASYSTENT: zleca ocenę wszystkich części | pri <br>`btn pri` | 44 | 44 | — |

### `history` — Historia

Adres: `#/history`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Historia** | | | | | |
| Wszyscy `hist.actor.all` | filtr historii: kto zmienił | seg <br>`on` | 40 | 44 | — |
| Ty `hist.actor.person` | filtr historii: kto zmienił | seg <br>`` | 40 | 44 | — |
| Asystent `nav.assistant` | filtr historii: kto zmienił | seg <br>`` | 40 | 44 | — |
| Moduły `hist.f.module` | filtr historii: kto zmienił | seg <br>`` | 40 | 44 | — |
| Wszystko `cam.kind_f.all` | filtr historii: co zmieniono | seg <br>`on` | 40 | 44 | — |
| Dodane `manual.done` | filtr historii: co zmieniono | seg <br>`` | 40 | 44 | — |
| Zmienione `hist.what.changed` | filtr historii: co zmieniono | seg <br>`` | 40 | 44 | — |
| Usunięte `hist.what.removed` | filtr historii: co zmieniono | seg <br>`` | 40 | 44 | — |
| Najnowsze najpierw `hist.newest_first` | odwraca kolejność historii | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ DZIŚ** | | | | | |
| Ty 25 lis 2026, 10:49 · Ty Część ·  … (×41 wierszy) `find.cat_title` | otwiera podgląd części w oknie | quiet (hist) <br>`hist open` | 80–292 | 208–600 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Karta programująca ESC (LED, 4 przy … (×92 wierszy) | otwiera pełną kartę części (zamyka podgląd) | link <br>`nm` | 17 | 41–85 | — |
| #1623 … (×92 wierszy) | otwiera podgląd części w oknie | chip <br>`chip no pq` | 28 | 28 | wiersz części i przycisk z liczbą sztuk robią to samo (podgląd); nazwa to osobny link do pełnej karty (`peek-full`) |
| Cofnij … (×41 wierszy) `hist.undo` | ZAPIS: cofa zmianę z historii | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ WCZORAJ** | | | | | |
| Cofnij … (×9 wierszy) `hist.undo` | ZAPIS: cofa zmianę z historii | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Pokaż jeszcze 50 `find.more` | pokazuje więcej wpisów | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |

### `settings` — Ustawienia: ekran główny

Adres: `#/settings`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ WYMAGA UWAGI · 1** | | | | | |
| Spróbuj ponownie `mod.retry` | przejście: `#/settings/modules` | zwykły z obwódką <br>`btn` | 44 | 44 | to samo co „Moduły stołu 2 online · Test” |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile` | 98 | 117 | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile` | 98 | 79 | — |
| Moduły stołu 2 online · Tester akumulatorów offline `find.cat_title` | przejście: `#/settings/modules` | link <br>`settile` | 80 | 98 | to samo co „Spróbuj ponownie” |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile` | 80 | 79 | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile` | 80 | 79 | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile` | 80 | 79 | — |
| Kreator pierwszego uruchomienia Przejdź jeszcze raz: język, asystent, klucze, pierwsza część `hlbb.sum_failed` | otwiera powitanie od początku | link <br>`settile` | 80 | 122 | — |

### `settings-suppliers` — Ustawienia: suppliers

Adres: `#/settings/suppliers`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`` | 24 | 48 | — |
| **▸ Dostawcy** | | | | | |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile compact on` | 105 | — | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile compact` | 67 | — | — |
| Moduły stołu brak modułów | przejście: `#/settings/modules` | link <br>`settile compact` | 67 | — | — |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile compact` | 67 | — | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile compact` | 67 | — | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile compact` | 67 | — | — |
| **▸ CO DAJE** | | | | | |
| Zapisz `card.save` | wysyła formularz `supplier` | pri <br>`btn pri` | 44 | 44 | — |
| Sprawdź połączenie `set.sup.test` | testuje połączenie ze sklepem (odczyt) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wyłącz `set.sup.disable` | ZAPIS: włącza lub wyłącza sklep | quiet <br>`btn quiet` | 44 | 44 | — |
| Sprawdź połączenie `set.sup.test` | testuje połączenie ze sklepem (odczyt) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wyłącz `set.sup.disable` | ZAPIS: włącza lub wyłącza sklep | quiet <br>`btn quiet` | 44 | 44 | — |
| Zapisz `card.save` | wysyła formularz `supplier` | pri <br>`btn pri` | 44 | 44 | — |
| Sprawdź połączenie `set.sup.test` | testuje połączenie ze sklepem (odczyt) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Wyłącz `set.sup.disable` | ZAPIS: włącza lub wyłącza sklep | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń `bench.remove_dev` | ZAPIS: usuwa zapisany token GitHub | quiet <br>`btn quiet` | 44 | 44 | — |
| Sprawdź `pw.gh_test` | testuje token GitHub (odczyt) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zapisz `card.save` | wysyła formularz `gh-token` | pri <br>`btn pri` | 44 | 44 | — |
| **▸ Gdzie szukać cen** | | | | | |
| ↑ | ZAPIS: przesuwa sklep wyżej w kolejności cen (wyłączony) | icon <br>`btn quiet icon` | 44 | 44 | — |
| Nie używaj `set.prices.off` | ZAPIS: wyłącza sklep w kolejności cen | quiet <br>`btn quiet` | 44 | 44 | — |
| ↑ | ZAPIS: przesuwa sklep wyżej w kolejności cen | icon <br>`btn quiet icon` | 44 | 44 | — |
| Nie używaj `set.prices.off` | ZAPIS: wyłącza sklep w kolejności cen | quiet <br>`btn quiet` | 44 | 44 | — |
| ↑ | ZAPIS: przesuwa sklep wyżej w kolejności cen | icon <br>`btn quiet icon` | 44 | 44 | — |
| Nie używaj `set.prices.off` | ZAPIS: wyłącza sklep w kolejności cen | quiet <br>`btn quiet` | 44 | 44 | — |

### `settings-assistant` — Ustawienia: assistant

Adres: `#/settings/assistant`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`` | 24 | 48 | — |
| **▸ Asystent AI** | | | | | |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile compact` | 105 | — | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile compact on` | 67 | — | — |
| Moduły stołu 2 online · Tester akumulatorów offline `find.cat_title` | przejście: `#/settings/modules` | link <br>`settile compact` | 86 | — | — |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile compact` | 67 | — | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile compact` | 67 | — | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile compact` | 67 | — | — |
| **▸ Instrukcje bazowe** | | | | | |
| Pokaż `set.ai.show` | pokazuje adres bazowy asystenta | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Zapisz … (×6 wierszy) `card.save` | wysyła formularz `ai-user` | pri <br>`btn pri` | 44 | 44 | — |
| **▸ Kto wykonuje zadania asystenta** | | | | | |
| agent … (×9 wierszy) | wysyła formularz `ai-engine` | pole zaznaczenia <br>`` | 13 | 13 | — |
| **▸ Klucz API Anthropic** | | | | | |
| Usuń klucz `ast.api_key_clear` | ZAPIS: usuwa klucz asystenta | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| **▸ Kiedy asystent pracuje** | | | | | |
| Stół `nav.section.bench` | wysyła formularz `ai-schedule` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |

### `settings-modules` — Ustawienia: modules

Adres: `#/settings/modules`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`` | 24 | 48 | — |
| **▸ Moduły stołu** | | | | | |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile compact` | 105 | — | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile compact` | 67 | — | — |
| Moduły stołu 2 online · Tester akumulatorów offline `find.cat_title` | przejście: `#/settings/modules` | link <br>`settile compact on` | 86 | — | — |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile compact` | 67 | — | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile compact` | 67 | — | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile compact` | 67 | — | — |
| **▸ PODŁĄCZONE URZĄDZENIA** | | | | | |
| Usuń `bench.remove_dev` | ZAPIS: odłącza urządzenie od stanowiska | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń `bench.remove_dev` | ZAPIS: odłącza urządzenie od stanowiska | quiet <br>`btn quiet` | 44 | 44 | — |
| Usuń `bench.remove_dev` | ZAPIS: odłącza urządzenie od stanowiska | quiet <br>`btn quiet` | 44 | 44 | — |
| Odłącz stanowisko `bench.forget` | ZAPIS: zapomina stanowisko | quiet <br>`btn quiet danger-text` | 44 | 44 | — |
| **▸ Dodaj stanowisko** | | | | | |
| Dodaj stanowisko `bench.add` | ZAPIS: generuje kod parowania stanowiska | pri <br>`btn pri` | 44 | 44 | — |
| Moduły bez stanowiska (stary sposób: adres i klucz) `bench.old_show` | pokazuje starsze moduły | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ Biblioteki KiCada** | | | | | |
| Odśwież `kicad.update` | ZAPIS: instaluje wtyczkę KiCad | zwykły z obwódką <br>`btn` | 44 | 44 | — |

### `settings-storage` — Ustawienia: storage

Adres: `#/settings/storage`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`` | 24 | 48 | — |
| **▸ Magazyn** | | | | | |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile compact` | 105 | — | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile compact` | 67 | — | — |
| Moduły stołu 2 online · Tester akumulatorów offline `find.cat_title` | przejście: `#/settings/modules` | link <br>`settile compact` | 86 | — | — |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile compact on` | 67 | — | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile compact` | 67 | — | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile compact` | 67 | — | — |
| **▸ Pudełka odzysku** | | | | | |
| Dodaj pudełko odzysku `rec.add_box` | dodaje wiersz pudełka odzysku (przed zapisem) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Usuń ostatnie pudełko `set.store.remove_last` | usuwa wiersz pudełka odzysku (przed zapisem) | quiet <br>`btn quiet` | 44 | 44 | — |
| Zapisz `card.save` | ZAPIS: zapisuje pudełka odzysku | pri <br>`btn pri` | 44 | 44 | — |
| **▸ Nazwy pudełek** | | | | | |
| Zapisz `card.save` | wysyła formularz `inv-levels` | pri <br>`btn pri` | 44 | 44 | — |
| **▸ Oznaczenia pudełek** | | | | | |
| M … (×12 wierszy) `hist.actor_short.module` | wysyła formularz `inv-codes` | pole zaznaczenia <br>`` | 13 | 13 | — |
| Zapisz `card.save` | wysyła formularz `inv-codes` | pri <br>`btn pri` | 44 | 44 | — |
| **▸ Działy · 3** | | | | | |
| ilość … (×4 wierszy) `hist.field.amount` | wysyła formularz `inv-sec` | pole wyboru (z obwódką) <br>`inp` | 48 | 48 | — |
| Zapisz `card.save` | wysyła formularz `inv-sec` | pri <br>`btn pri` | 44 | 44 | — |
| Zapisz `card.save` | wysyła formularz `inv-sec` | pri <br>`btn pri` | 44 | 44 | — |
| Zapisz `card.save` | wysyła formularz `inv-sec` | pri <br>`btn pri` | 44 | 44 | — |
| Dodaj dział `set.sec.add` | wysyła formularz `inv-sec-new` | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ Kategorie · 37** | | | | | |
| Dodaj kategorię `set.inv.new` | przełącza tryb edycji kategorii | quiet <br>`btn quiet` | 44 | 44 | — |
| Akcesoria 2 … (×37 wierszy) | wybiera kategorię do edycji w ustawieniach magazynu | quiet (catrow) <br>`catrow` | 40 | 44 | — |
| **▸ Ilości przybliżone** | | | | | |
| Zapisz `card.save` | wysyła formularz `inv-approx` | pri <br>`btn pri` | 44 | 44 | — |

### `settings-data` — Ustawienia: data

Adres: `#/settings/data`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`` | 24 | 48 | — |
| **▸ Dane i kopie** | | | | | |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile compact` | 105 | — | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile compact` | 67 | — | — |
| Moduły stołu 2 online · Tester akumulatorów offline `find.cat_title` | przejście: `#/settings/modules` | link <br>`settile compact` | 86 | — | — |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile compact` | 67 | — | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile compact on` | 67 | — | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile compact` | 67 | — | — |
| **▸ KOPIA ZAPASOWA** | | | | | |
| Pobierz kopię teraz `set.data.download` | otwiera plik / adres `/api/settings/backup` | pri <br>`btn pri lg` | 44 | 44 | — |
| Eksport CSV `set.data.csv` | otwiera plik / adres `/api/settings/export.csv` | zwykły z obwódką <br>`btn lg` | 44 | 44 | — |
| **▸ PRZYWRACANIE** | | | | | |
| Przywróć z pliku… `set.data.restore_pick` | wybór pliku do wgrania (`restore-zip`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`restore-zip`) | quiet (input) <br>`` | 0 | 0 | — |

### `settings-look` — Ustawienia: look

Adres: `#/settings/look`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`` | 24 | 48 | — |
| **▸ Wygląd i język** | | | | | |
| Dostawcy TME połączony · LCSC działa bez klucza (tryb nieoficjalny) · Mouser połączony `find.cat_title` | przejście: `#/settings/suppliers` | link <br>`settile compact` | 105 | — | — |
| Asystent AI Gotowy · Claude Code 2.1.325 `find.cat_title` | przejście: `#/settings/assistant` | link <br>`settile compact` | 67 | — | — |
| Moduły stołu 2 online · Tester akumulatorów offline `find.cat_title` | przejście: `#/settings/modules` | link <br>`settile compact` | 86 | — | — |
| Magazyn 4 pudełka odzysku · 37 kategorii `find.cat_title` | przejście: `#/settings/storage` | link <br>`settile compact` | 67 | — | — |
| Dane i kopie Co jakiś czas pobierz kopię | przejście: `#/settings/data` | link <br>`settile compact` | 67 | — | — |
| Wygląd i język Polski · Ciemny `find.cat_title` | przejście: `#/settings/look` | link <br>`settile compact on` | 67 | — | — |
| English `lang.en` | zmienia język interfejsu (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |
| Polski `_language` | zmienia język interfejsu (zapamiętane w przeglądarce) | seg <br>`on` | 40 | 44 | — |
| Ciemny `set.look.dark` | wybiera motyw (zapamiętane w przeglądarce) | seg <br>`on` | 40 | 44 | — |
| Jasny `set.look.light` | wybiera motyw (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |
| Jak system `set.look.system` | wybiera motyw (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |
| A | wybiera rozmiar tekstu (zapamiętane w przeglądarce) | seg <br>`on` | 40 | 44 | — |
| A | wybiera rozmiar tekstu (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |
| Wył. `set.look.off` | włącza lub wyłącza tryb stołu (zapamiętane w przeglądarce) | seg <br>`on` | 40 | 44 | — |
| Wł. `set.look.on` | włącza lub wyłącza tryb stołu (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |
| Zwykły `cam.mode.normal` | przełącza „dokładny aparat” (zapamiętane w przeglądarce) | seg <br>`on` | 40 | 44 | — |
| Precyzyjny `set.look.camera_precise` | przełącza „dokładny aparat” (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |

### `welcome` — Ekran powitalny

Adres: `#/welcome`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ KROK 1 Z 4** | | | | | |
| Pomiń `rec.skip` | następny krok powitania | quiet <br>`btn quiet` | 44 | 44 | to samo co „Dalej” |
| **▸ Jaki język?** | | | | | |
| English `lang.en` | zmienia język interfejsu (zapamiętane w przeglądarce) | seg <br>`` | 40 | 44 | — |
| Polski `_language` | zmienia język interfejsu (zapamiętane w przeglądarce) | seg <br>`on` | 40 | 44 | — |
| Zrobię to później `welcome.later` | pomija powitanie, przechodzi do ustawień | quiet <br>`btn quiet` | 44 | 44 | — |
| Dalej `welcome.continue` | następny krok powitania | pri <br>`btn pri` | 44 | 44 | to samo co „Pomiń” |

### `camera` — Moduł: kamera stołu (ekran startowy)

Adres: `#/module/camera`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Kamera stołu** | | | | | |
| Na żywo `cam.live` | przejście: `#/module/camera` | link <br>`tabbtn on` | 44 | 44 | — |
| Zdjęcia `cam.photos` | przejście: `#/module/camera/photos` | link <br>`tabbtn` | 44 | 44 | to samo co „Wszystkie zdjęcia ›” |
| Odzysk 5 | przejście: `#/module/camera/recovery` | link <br>`tabbtn` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/module/camera/settings` | link <br>`tabbtn` | 44 | 44 | to samo co „Dodaj kamerę” |
| NA ŻYWO Stół (Insta360) 1 4K · gimbal `find.cat_title` | SPRZĘT: przełącza kamerę | z obwódką (camtile) <br>`camtile on` | 178 | 167 | — |
| Mikroskop 2 niepodłączona | SPRZĘT: przełącza kamerę (wyłączony) | z obwódką (camtile) <br>`camtile off` | 178 | 167 | — |
| Dodaj kamerę `cam.add_camera` | przejście: `#/module/camera/settings` | ghost (z obwódką) <br>`btn ghost` | 44 | 167 | to samo co „Ustawienia” |
| ◆ Znacznik Z | wybiera narzędzie na podglądzie | seg <br>`on` | 40 | 44 | — |
| ⌖ Celuj tutaj C | wybiera narzędzie na podglądzie | seg <br>`` | 40 | 44 | — |
| ⬚ Wycinek W | wybiera narzędzie na podglądzie | seg <br>`` | 40 | 44 | — |
| − | zmienia powiększenie podglądu | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| + | zmienia powiększenie podglądu | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| 1:1 | zmienia powiększenie podglądu | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Siatka 12×8 `cam.grid` | włącza lub wyłącza siatkę | zwykły z obwódką <br>`btn on` | 44 | 44 | — |
| Osobne okno `win.open` | otwiera podgląd w osobnym oknie | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| **▸ RUCH** | | | | | |
| ▲ | SPRZĘT: porusza kamerą | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| ◀ | SPRZĘT: porusza kamerą | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| ▶ | SPRZĘT: porusza kamerą | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| ▼ | SPRZĘT: porusza kamerą (wyłączony) | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| 1° | wybiera wielkość kroku ruchu | seg <br>`` | 40 | 44 | — |
| 5° | wybiera wielkość kroku ruchu | seg <br>`on` | 40 | 44 | — |
| 15° | wybiera wielkość kroku ruchu | seg <br>`` | 40 | 44 | — |
| ⌂ Pozycja domowa | SPRZĘT: ustawia kamerę w pozycji domowej | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |
| Zapisz jako domową `cam.home_save` | SPRZĘT: zapamiętuje pozycję domową | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ TRYB I OSTROŚĆ** | | | | | |
| Z góry na biurko `cam.mode_long.overhead` | SPRZĘT: zmienia tryb kamery | seg <br>`on` | 40 | 44 | — |
| Zwykły `cam.mode.normal` | SPRZĘT: zmienia tryb kamery | seg <br>`` | 40 | 44 | — |
| Auto `cam.focus_auto` | SPRZĘT: włącza lub wyłącza autofokus | seg <br>`on` | 40 | 44 | — |
| Ręczna `cam.focus_manual` | SPRZĘT: włącza lub wyłącza autofokus | seg <br>`` | 40 | 44 | — |
| **▸ OBRAZ** | | | | | |
| Ring LED | SPRZĘT: stosuje ustawienie zapisane | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Dzień `cam.preset_day` | SPRZĘT: stosuje ustawienie zapisane | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| + zapisz bieżące `card.strip_more` | zapisuje ustawienie kamery | quiet <br>`btn quiet` | 44 | 44 | — |
| Ekspozycja i obraz auto 50 › | pokazuje panel ekspozycji | zwykły z obwódką <br>`btn rowbtn` | 44 | 44 | — |
| **▸ OBRÓT OBRAZU W PROGRAMIE** | | | | | |
| Zeruj `cam.rot_reset` | SPRZĘT: obraca obraz | quiet <br>`btn quiet` | 44 | 44 | — |
| ◀ | ustawia krok obrotu | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| ▶ | ustawia krok obrotu | icon (z obwódką) <br>`btn icon` | 44 | 44 | — |
| −90° | SPRZĘT: obraca obraz | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| −1° | SPRZĘT: obraca obraz | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| +1° `card.strip_more` | SPRZĘT: obraca obraz | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| +90° `card.strip_more` | SPRZĘT: obraca obraz | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| Zdjęcie spacja | SPRZĘT: robi zdjęcie | pri <br>`btn pri big shutter` | 64 | 64 | — |
| ⇪ Wgraj z telefonu `cam.n_of` | wybór pliku do wgrania (`cam-upload`) | zwykły z obwódką <br>`btn stack` | 64 | 64 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`cam-upload`) | quiet (input) <br>`` | 0 | 0 | — |
| Do odzysku zdjęcie płytki | ZAPIS: zakłada nową płytkę do odzysku | zwykły z obwódką <br>`btn stack` | 64 | 64 | — |
| Do Dodaj (asystent rozpozna) zdjęcie części | włącza narzędzie okna zdjęcia | zwykły z obwódką <br>`btn stack` | 64 | 64 | — |
| Z339 Mikroskop … (×10 wierszy) | otwiera zdjęcie | quiet (stripph) <br>`stripph` | 116–135 | 116–135 | — |
| Wszystkie zdjęcia › | przejście: `#/module/camera/photos` | quiet <br>`btn quiet` | 44 | 44 | to samo co „Zdjęcia” |
| Dziennik (0) `cam.log` | otwiera dziennik kamery | quiet <br>`btn quiet` | 44 | 44 | — |

### `camera-photos` — Moduł: kamera, zdjęcia

Adres: `#/module/camera/photos`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Kamera stołu** | | | | | |
| Na żywo `cam.live` | przejście: `#/module/camera` | link <br>`tabbtn` | 44 | 44 | — |
| Zdjęcia `cam.photos` | przejście: `#/module/camera/photos` | link <br>`tabbtn on` | 44 | 44 | — |
| Odzysk 5 | przejście: `#/module/camera/recovery` | link <br>`tabbtn` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/module/camera/settings` | link <br>`tabbtn` | 44 | 44 | — |
| **▸ KAMERA** | | | | | |
| Stół (Insta360) | filtr zdjęć: kamera | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Mikroskop | filtr zdjęć: kamera | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| **▸ RODZAJ** | | | | | |
| Wszystko `cam.kind_f.all` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn on` | 38 | 44 | — |
| Zdjęcia `cam.photos` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Wycinki `cam.kind_f.crops` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Z telefonu `cam.kind_f.phone` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Odzysk `nav.recovery` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Wysłane do Dodaj `cam.kind_f.add` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Od asystenta `cam.kind_f.assistant` | filtr zdjęć: rodzaj | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| **▸ MA** | | | | | |
| Znaczniki `cam.f.marks` | filtr zdjęć: z oznaczeniami / notatką | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Notatkę `cam.f.note` | filtr zdjęć: z oznaczeniami / notatką | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| **▸ KIEDY** | | | | | |
| Zawsze `cam.when.all` | filtr zdjęć: kiedy | chip (z obwódką) <br>`chip-btn on` | 38 | 44 | — |
| Dziś `cam.when.today` | filtr zdjęć: kiedy | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Ten tydzień `cam.when.week` | filtr zdjęć: kiedy | chip (z obwódką) <br>`chip-btn` | 38 | 44 | — |
| Kosz 5 | przełącza kosz zdjęć | zwykły z obwódką <br>`btn rowbtn` | 44 | 44 | — |
| Otwórz katalog ↗ `boxes.find_open` | otwiera katalog zdjęć na komputerze stołu | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ Zdjęcia** | | | | | |
| ⇪ Wgraj zdjęcia | wybór pliku do wgrania (`cam-upload`) | zwykły z obwódką <br>`btn` | 44 | 44 | — |
| (ikona bez podpisu: input) | wybór pliku do wgrania (`cam-upload`) | quiet (input) <br>`` | 0 | 0 | — |
| Pokaż `set.ai.show` | pokazuje okna zdjęć | quiet <br>`btn quiet` | 44 | 44 | — |
| **▸ PONIEDZIAŁEK, 23 LISTOPADA · POPOŁUDNIE** | | | | | |
| Z339 … (×204 wierszy) | otwiera zdjęcie | quiet (pimg) <br>`pimg` | 178 | 216 | — |
| „Zaznacz” (ikona) … (×204 wierszy) `cam.select` | zaznacza zdjęcie | z obwódką (pcheck) <br>`pcheck` | 30 | 30 | — |
| **▸ PONIEDZIAŁEK, 9 LISTOPADA · WIECZÓR** | | | | | |
| Dziennik (0) `cam.log` | otwiera dziennik kamery | quiet <br>`btn quiet` | 44 | 44 | — |

### `camera-recovery` — Moduł: kamera, odzysk

Adres: `#/module/camera/recovery`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Kamera stołu** | | | | | |
| Na żywo `cam.live` | przejście: `#/module/camera` | link <br>`tabbtn` | 44 | 44 | — |
| Zdjęcia `cam.photos` | przejście: `#/module/camera/photos` | link <br>`tabbtn` | 44 | 44 | — |
| Odzysk 5 | przejście: `#/module/camera/recovery` | link <br>`tabbtn on` | 44 | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/module/camera/settings` | link <br>`tabbtn` | 44 | 44 | — |
| **▸ P1-01** | | | | | |
| Podsumowanie dnia `rec2.summary` | otwiera podsumowanie dnia odzysku | zwykły z obwódką <br>`btn` | — | 44 | — |
| Z271 0 z 6 `cam.n_of` | otwiera płytkę odzysku | z obwódką (boardrow) <br>`boardrow on` | — | 68 | — |
| Z269 0 z 6 `cam.n_of` | otwiera płytkę odzysku | quiet (boardrow) <br>`boardrow` | — | 68 | — |
| Z267 3 z 5 `cam.n_of` | otwiera płytkę odzysku | quiet (boardrow) <br>`boardrow` | — | 68 | — |
| Z266 7 z 7 `cam.n_of` | otwiera płytkę odzysku | quiet (boardrow) <br>`boardrow` | — | 68 | — |
| Z265 1 z 6 `cam.n_of` | otwiera płytkę odzysku | quiet (boardrow) <br>`boardrow` | — | 68 | — |
| Z263 7 z 12 `cam.n_of` | otwiera płytkę odzysku | quiet (boardrow) <br>`boardrow` | — | 68 | — |
| + Dodaj płytkę `card.strip_more` | ZAPIS: zakłada nową płytkę do odzysku | zwykły z obwódką <br>`btn` | — | 44 | — |
| **▸ RAMKI** | | | | | |
| ✏ Zapytaj o element Q | włącza narzędzie „zapytaj” | zwykły z obwódką <br>`btn` | — | 44 | — |
| Pokaż elementy `rec2.show_parts` | dopasowuje widok | zwykły z obwódką <br>`btn` | — | 44 | — |
| Cała płytka `rec2.whole` | pokazuje całą płytkę | zwykły z obwódką <br>`btn` | — | 44 | — |
| **▸ K1** | | | | | |
| Wyjęte ✓ Enter | odkłada zaznaczone elementy | pri <br>`btn pri` | — | 44 | — |
| Pomiń `rec.skip` | ZAPIS: pomija element | zwykły z obwódką <br>`btn` | — | 44 | — |
| Do torebki `rec2.bag` | odkłada do torebki | zwykły z obwódką <br>`btn` | — | 44 | — |
| K2 Dioda Schottky podwójna FCQ30A04 (Nihon Inter) 30 A 40 V ★★☆ H2 | wybiera element na płytce | quiet (candrow) <br>`candrow proposed` | — | 88 | — |
| K3 Dioda Schottky podwójna 40L45CW (IR) 40 A 45 V ★★☆ J2 | wybiera element na płytce | quiet (candrow) <br>`candrow proposed` | — | 64 | — |
| K4 Dioda Schottky TO-247 (IR), prawdopodobnie jak K3 — oznaczenie częściowo nieczytelne ★★☆ H7 | wybiera element na płytce | quiet (candrow) <br>`candrow proposed` | — | 112 | — |
| K5 Dioda ultraszybka podwójna FEP16JT 16 A 600 V ★★☆ F7 | wybiera element na płytce | quiet (candrow) <br>`candrow proposed` | — | 88 | — |
| K6 Triak BT137-600 (Philips) 8 A 600 V — odczyt niepewny ★☆☆ F2 | wybiera element na płytce | quiet (candrow) <br>`candrow proposed` | — | 88 | — |
| Usuń płytkę z odzysku `rec2.remove` | ZAPIS: usuwa płytkę | quiet <br>`btn quiet danger-text` | — | 44 | — |
| Dziennik (0) `cam.log` | otwiera dziennik kamery | quiet <br>`btn quiet` | — | 44 | — |

### `camera-settings` — Moduł: kamera, ustawienia

Adres: `#/module/camera/settings`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Kamera stołu** | | | | | |
| Na żywo `cam.live` | przejście: `#/module/camera` | link <br>`tabbtn` | — | 44 | — |
| Zdjęcia `cam.photos` | przejście: `#/module/camera/photos` | link <br>`tabbtn` | — | 44 | — |
| Odzysk 5 | przejście: `#/module/camera/recovery` | link <br>`tabbtn` | — | 44 | — |
| Ustawienia `nav.settings` | przejście: `#/module/camera/settings` | link <br>`tabbtn on` | — | 44 | — |
| **▸ Kamery** | | | | | |
| Dodaj kamerę `cam.add_camera` | otwiera okno dodania kamery | zwykły z obwódką <br>`btn` | — | 44 | — |
| ▲ … (×4 wierszy) | ZAPIS: zmienia kolejność kamer (wyłączony) | icon <br>`btn quiet icon` | — | 44 | — |
| Edytuj `proj.edit` | rozwija edycję kamery | zwykły z obwódką <br>`btn` | — | 44 | — |
| Edytuj `proj.edit` | rozwija edycję kamery | zwykły z obwódką <br>`btn` | — | 44 | — |
| **▸ Siatka i znaczniki** | | | | | |
| Zapisz siatkę `cs.grid_save` | wysyła formularz `cs-grid` | pri <br>`btn pri` | — | 44 | — |
| **▸ Zdjęcia i kosz** | | | | | |
| Zmień `cs.change` | wysyła formularz `cs-dir` | pri <br>`btn pri` | — | 44 | — |
| Otwórz katalog ↗ `boxes.find_open` | otwiera katalog zdjęć na komputerze stołu | quiet <br>`btn quiet` | — | 44 | — |
| ~/bench-cam/photos | ZAPIS: ustawia katalog zdjęć | chip (z obwódką) <br>`chip-btn` | — | 44 | — |
| **▸ STÓŁ (INSTA360)** | | | | | |
| × | usuwa zapisane ustawienie kamery | icon <br>`btn quiet icon` | — | 44 | — |
| × | usuwa zapisane ustawienie kamery | icon <br>`btn quiet icon` | — | 44 | — |
| **▸ Skróty** | | | | | |
| Pokaż API modułu `cs.api_show` | pokazuje pomoc kamery | zwykły z obwódką <br>`btn` | — | 44 | — |
| Dziennik (0) `cam.log` | otwiera dziennik kamery | quiet <br>`btn quiet` | — | 44 | — |

### `tester` — Moduł: tester układów

Adres: `#/module/tester`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Tester układów** | | | | | |
| Mega: gotowa `hlbb.sum_failed` | wybiera urządzenie testera (Mega / T48) | chip (z obwódką) <br>`chip st tdev on chosen` | 28 | 28 | — |
| T48: brak `hlbb.sum_failed` | wybiera urządzenie testera (Mega / T48) | chip <br>`chip st tdev off` | 28 | 28 | — |
| Rozpoznaj `add.queue.ask` | przełącza zakładkę testera | seg <br>`on` | 40 | 44 | — |
| Testuj `tst.test_btn` | przełącza zakładkę testera | seg <br>`` | 40 | 44 | — |
| Element `tst.tab.part` | przełącza zakładkę testera | seg <br>`` | 40 | 44 | — |
| Historia `nav.history` | przełącza zakładkę testera | seg <br>`` | 40 | 44 | — |
| Ustawienia `nav.settings` | przełącza zakładkę testera | seg <br>`` | 40 | 44 | — |
| Auto `cam.focus_auto` | wybiera liczbę nóżek układu | seg <br>`on` | 40 | 44 | — |
| DIP-8 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| DIP-14 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| DIP-16 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| DIP-20 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| DIP-24 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| DIP-28 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| DIP-40 | wybiera liczbę nóżek układu | seg <br>`` | 40 | 44 | — |
| Rozpoznaj układ · testerze na Medze `find.cat_title` | SPRZĘT: rozpoznaje nieznany układ na testerze | zwykły z obwódką <br>`btn teal big` | 64 | 64 | — |

### `battery` — Moduł: tester akumulatorów

Adres: `#/module/battery`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Tester akumulatorów — offline** | | | | | |
| Spróbuj ponownie `mod.retry` | sprawdza ponownie, czy moduł stołu odpowiada | pri <br>`btn pri` | 44 | 44 | — |
| Sprawdź adres `mod.check_settings` | przejście: `#/settings/modules` | ghost (z obwódką) <br>`btn ghost` | 44 | 44 | — |

### `chat` — Panel czatu (otwarty) (okno)

Adres: `#/find`; dojście: klik `chat-toggle`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ KATEGORIE** | | | | | |
| „Zamknij czat” (ikona) `chat.close` | otwiera lub zamyka panel czatu | icon (z obwódką) <br>`chat-fab` | 52 | 44 | — |
| **▸ Czat** | | | | | |
| „Nowa rozmowa” (ikona) `chat.new` | zaczyna nową rozmowę | icon <br>`btn quiet icon` | 40 | 44 | — |
| „Wcześniejsze rozmowy” (ikona) `chat.history` | pokazuje listę rozmów | icon <br>`btn quiet icon` | 40 | 44 | — |
| „Zamknij czat” (ikona) `chat.close` | zamyka panel czatu | icon <br>`btn quiet icon` | 40 | 44 | — |
| Uwaga do tego ekranu `chat.note_open` | dołącza opis bieżącego ekranu do rozmowy | quiet (chat-quiet) <br>`chat-quiet chat-notebtn` | 28 | 44 | — |
| „Wyślij” (ikona) `chat.send` | WYSYŁA wiadomość do asystenta (ASYSTENT) (wyłączony) | icon (z obwódką) <br>`btn pri icon chat-send` | 44 | 44 | — |

### `chat-list` — Panel czatu: lista rozmów (okno)

Adres: `#/find`; dojście: klik `chat-toggle` → klik `chat-list`. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ KATEGORIE** | | | | | |
| „Zamknij czat” (ikona) `chat.close` | otwiera lub zamyka panel czatu | icon (z obwódką) <br>`chat-fab` | 52 | 44 | — |
| **▸ Rozmowy** | | | | | |
| „Nowa rozmowa” (ikona) `chat.new` | zaczyna nową rozmowę | icon <br>`btn quiet icon` | 40 | 44 | — |
| „Wróć do rozmowy” (ikona) `chat.history_back` | pokazuje listę rozmów | icon <br>`btn quiet icon` | 40 | 44 | — |
| „Zamknij czat” (ikona) `chat.close` | zamyka panel czatu | icon <br>`btn quiet icon` | 40 | 44 | — |
| gdzie lezy ta czesc? 25 lis 2026, 1 … (×10 wierszy) `find.cat_title` | otwiera wybraną rozmowę | z obwódką (chat-conv) <br>`chat-conv` | 56 | 64 | — |
| Uwaga do tego ekranu `chat.note_open` | dołącza opis bieżącego ekranu do rozmowy | quiet (chat-quiet) <br>`chat-quiet chat-notebtn` | 28 | 44 | — |
| „Wyślij” (ikona) `chat.send` | WYSYŁA wiadomość do asystenta (ASYSTENT) (wyłączony) | icon (z obwódką) <br>`btn pri icon chat-send` | 44 | 44 | — |

### `notfound` — Nieznany adres

Adres: `#/nie-ma-takiego-ekranu`; dojście: adres. Widoczne na: komputer + telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ Nie ma takiej strony** | | | | | |
| Wróć do szukania części `notfound.back` | przejście: `#/find` | zwykły z obwódką <br>`btn` | 44 | 44 | — |

### `sheet-find-filters` — Okno Filtry (tylko telefon) (okno)

Adres: `#/find`; dojście: klik `find-filters`. Widoczne na: telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | — | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | — | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ POKAŻ JAKO** | | | | | |
| Wyniki `find.tab.results` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`on` | — | 44 | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Kategorie `find.categories` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | — | 44 | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| Pudełka `nav.boxes` | przełącza zakładkę szukania (Wyniki / Kategorie / Pudełka) | seg <br>`` | — | 44 | zakładka „Kategorie” = link „Drzewo” (to samo `find-tab`=cats) |
| **▸ MONTAŻ** | | | | | |
| Wszystkie `find.mount.all` | filtr montażu (SMD / THT / moduł) | seg <br>`on` | — | 44 | — |
| SMD `mount.SMD` | filtr montażu (SMD / THT / moduł) | seg <br>`` | — | 44 | — |
| THT `mount.THT` | filtr montażu (SMD / THT / moduł) | seg <br>`` | — | 44 | — |
| Obudowa dowolna 1206 (266) 0402 (234) 0805 (227) 1/4 W (150) DO-41 (36) TO-92 (31) SOT-23 (24) DIP-8 (17) SOIC-8 (16) TO-220 (16) DIP-14 (13) DIP-16 (12) QFN (8) DO-35 (7) 0603 (6) LED 5 mm (6) LED 5050 (6) SOIC-16 (5) THT (5) DIP-6 (3) QFP-32 (3) SOT-223 (3) DIP-28 (2) LED 3 mm (2) QFP-48 (2) QFP-64 (2) SOIC-20 (2) SOIC-24 (2) SSOP-8 (2) TO-252 (2) DB-1 (1) DIP-24 (1) DIP-4 (1) DO-15 (1) QFP-128 (1) SOIC-14 (1) SOIC-28 (1) SSOP-14 (1) SSOP-16 (1) SSOP-28 (1) szkło osiowe (1) THT 5mm (1) TO-263 (1) | — | ghost (z obwódką) <br>`btn ghost pkgsel` | — | 44 | — |
| dowolna `find.package.any` | lista wyboru | pole wyboru (z obwódką) <br>`` | — | 42 | — |
| Sortuj najnowsze najpierw po nazwie po wartości po numerze części (#) po numerze P po pudełku | — | ghost (z obwódką) <br>`btn ghost pkgsel` | — | 44 | — |
| najnowsze najpierw `find.sort.new` | lista wyboru | pole wyboru (z obwódką) <br>`` | — | 42 | — |
| **▸ LISTY ROBOCZE** | | | | | |
| Bez pudełka 271 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | — | 44 | — |
| Do sprawdzenia 292 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | — | 44 | — |
| Bez datasheetu 1407 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | — | 44 | — |
| Bez oceny 270 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | — | 44 | — |
| Bez zdjęcia 128 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | — | 44 | — |
| Kończy się 87 | przełącza listę roboczą (np. „do sprawdzenia”, „kończy się”) | quiet (wl) <br>`wl` | — | 44 | — |
| Pokaż 1542 części | zamyka okno | pri <br>`btn pri` | — | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |

### `sheet-more` — Okno Więcej (telefon) (okno)

Adres: `#/find`; dojście: klik `more-menu`. Widoczne na: telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| (ikona bez podpisu: sheet-close) | zamyka okno | quiet (scrim) <br>`scrim` | — | 844 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| „Zamknij” (ikona) `common.close` | zamyka okno | icon <br>`btn quiet icon x` | — | 44 | ten sam skutek mają „×”, ciemne tło za oknem, „Anuluj/Zamknij” i (telefon) przeciągnięcie w dół |
| **▸ Więcej** | | | | | |
| Asystent bez zleceń | przejście: `#/assistant` | link <br>`sbi` | — | 36 | to samo co „Asystent” |
| Projekty `nav.projects` | przejście: `#/projects` | link <br>`pick` | — | 52 | — |
| Asystent `nav.assistant` | przejście: `#/assistant` | link <br>`pick` | — | 52 | to samo co „Asystent bez zleceń” |
| Historia `nav.history` | przejście: `#/history` | link <br>`pick` | — | 52 | — |
| Ustawienia `nav.settings` | przejście: `#/settings` | link <br>`pick` | — | 52 | — |
| Kamera stołu `module.camera` | przejście: `#/module/camera` | link <br>`pick` | — | 52 | — |
| Tester układów `module.tester` | przejście: `#/module/tester` | link <br>`pick` | — | 52 | — |
| Tester akumulatorów `module.battery` | przejście: `#/module/battery` | link <br>`pick` | — | 52 | — |
| stary interfejs `shell.open_old` | otwiera plik / adres `/hub/#/find` | link <br>`oldlink pick` | — | 44 | — |

### `add-manual-1` — Dodaj ręcznie, telefon: krok 1 (co to jest)

Adres: `#/add/manual`; dojście: adres. Widoczne na: telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | — | 44 | — |
| Do dodania `nav.add_queue` | przejście: `#/add` | link <br>`` | — | 48 | — |
| **▸ 1 · NAZWA** | | | | | |
| Niech asystent zaproponuje `manual.category_assistant` | wysyła formularz `manual` | pole wyboru (z obwódką) <br>`inp` | — | 48 | — |
| Niech asystent zaproponuje `manual.category_assistant` | wysyła formularz `manual` | pole wyboru (z obwódką) <br>`inp` | — | 48 | — |
| Dalej `welcome.continue` | przechodzi do następnego / poprzedniego kroku formularza | pri <br>`btn pri` | — | 44 | — |

### `add-manual-2` — Dodaj ręcznie, telefon: krok 2 (okno)

Adres: `#/add/manual`; dojście: wpisz w `#view input[name=name]` → klik `manual-go`. Widoczne na: telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | — | 44 | — |
| Do dodania `nav.add_queue` | przejście: `#/add` | link <br>`` | — | 48 | — |
| **▸ 2 · ILE** | | | | | |
| Dokładna `card.q.exact` | wybiera rodzaj ilości w formularzu | seg <br>`on` | — | 44 | — |
| Około `card.q.approx` | wybiera rodzaj ilości w formularzu | seg <br>`` | — | 44 | — |
| Jest `card.q.some` | wybiera rodzaj ilości w formularzu | seg <br>`` | — | 44 | — |
| „-1” (ikona) | zmienia ilość w formularzu o 1 | icon (z obwódką) <br>`btn icon` | — | 44 | — |
| „+1” (ikona) `card.strip_more` | zmienia ilość w formularzu o 1 | icon (z obwódką) <br>`btn icon` | — | 44 | to samo co „+1” |
| +1 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | — | 44 | to samo co „„+1” (ikona)” |
| +5 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | — | 44 | — |
| +10 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | — | 44 | — |
| +50 `card.strip_more` | zmienia ilość w formularzu o 1 | quiet <br>`btn quiet` | — | 44 | — |
| Wstecz `common.back` | przechodzi do następnego / poprzedniego kroku formularza | quiet <br>`btn quiet back` | — | 44 | — |
| Dalej `welcome.continue` | przechodzi do następnego / poprzedniego kroku formularza | pri <br>`btn pri` | — | 44 | — |

### `add-manual-3` — Dodaj ręcznie, telefon: krok 3 (okno)

Adres: `#/add/manual`; dojście: wpisz w `#view input[name=name]` → klik `manual-go` → klik `manual-go`. Widoczne na: telefon.

| Napis | Co robi | Klasa wyglądu | wys. komputer | wys. telefon | Dubluje |
|---|---|---|--:|--:|---|
| **▸ (bez nagłówka)** | | | | | |
| Wróć `card.back` | wraca do poprzedniej strony huba (albo do ekranu nadrzędnego) | link <br>`back` | — | 44 | — |
| Do dodania `nav.add_queue` | przejście: `#/add` | link <br>`` | — | 48 | — |
| **▸ 3 · PUDEŁKO** | | | | | |
| Wybierz pudełko `sort.choose` | otwiera wybór pudełka w formularzu | zwykły z obwódką <br>`btn` | — | 44 | — |
| Wstecz `common.back` | przechodzi do następnego / poprzedniego kroku formularza | quiet <br>`btn quiet back` | — | 44 | — |
| Dalej `welcome.continue` | przechodzi do następnego / poprzedniego kroku formularza | pri <br>`btn pri` | — | 44 | — |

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

