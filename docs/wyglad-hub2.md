# Wygląd Hubu 2 — etap 6, część A (projekt)

Dokument projektowy etapu 6 planu `docs/PLAN-WDROZENIA-2026-11.md` (P6.1–P6.6; P6.7, czyli
lżejsze przyciski, jest już zrobione i tu się go nie rusza). Kierunek zgodnie z decyzją 6
planu: **odświeżenie obecnego ciemnego, ciepłego stylu**, nie nowa tożsamość. Ta sama marka
Colorbox (Inter + Space Grotesk, bursztyn / morski / cynober), te same nazwy zmiennych CSS.

Dla Piotra najważniejsza jest sekcja 5 (lista, Pudełka i Start — jak wyglądają, przy każdym opis zwykłym
językiem). Sekcja 6 mówi, że przełącznik wariantów już nie istnieje. Reszta jest dla wykonawców.

**Zasady stałe, których żaden wariant nie zmienia:** na karcie części zdjęcie jest głównym
elementem (duże zdjęcie z lewej, „Gdzie leży” i „Ilość” u góry prawej kolumny, równo ze
zdjęciem); „Wziąłem 1” zostaje na swoim miejscu; tryb „przy stole” (`body.benchmode`) ma duże
kontrolki; moduły stołu (kamera, testery, bieżąca sztuka w Odzysku) mają przyciski 44 px.
Hub jest magazynem: na ekranie startowym nie ma „gdzie skończyliśmy” ani „mam 10 minut”.
**Etap nie wymaga zmian w serwerze** — każdy blok niżej ma podane źródło danych, które już
istnieje.

---

## 1. Tokeny

Zmienne w `pwa/hub2/hub.css`, blok `.hl{…}` / `.hl.light{…}` (linia ~30) oraz blok ruchu
(~993) i przycisków (~1607). Stare nazwy zostają (`--paper`, `--surface`, `--raised`, `--ink`,
`--muted`, `--line`, `--line-strong`, `--amber`, `--teal`, `--verm`, `--*-t`, `--*-fill`,
`--on-*`, `--photo-bg`, `--hover`, `--press`, `--quiet-bg*`), dochodzą nowe (oznaczone ★).
Zmiana wartości zaznaczona „było …”.

### 1.1 Powierzchnie (trzy tony + pole + warstwa pływająca)

| Token | Rola | Ciemny | Jasny |
|---|---|---|---|
| `--paper` | tło strony, pasek boczny, górny pasek | `#262420` | `#E9E5DD` (było `#F3F1EC`) |
| `--surface` | karty, wiersze listy, panele | `#302D29` | `#FFFFFF` (było `#E9E6E0`) |
| `--raised` | element **na** karcie: chip, najechanie, zaznaczenie, kafelek w kafelku | `#3A3732` | `#F3F0EA` (było `#FFFFFF`) |
| ★`--field` | wnętrze pól (input, textarea, select, szukajka, tor przełącznika `.seg`) | `#1F1D1A` | `#FFFFFF` |
| ★`--pop` | to, co pływa nad stroną: okno (`#sheet .sheet`), menu `.menu`, podgląd `.peek`, dymek `.tip`, panel czatu | `#3C3833` | `#FFFFFF` |
| ★`--sheet` | tło **okna z treścią** (`#sheet .sheet`: karta części w oknie, formularze, okna wyboru) — ton strony, żeby karty i pola w oknie były blokami o ton jaśniejszymi, tak samo jak na stronie | `#262420` (= `--paper`) | `#E9E5DD` (= `--paper`) |

Jasny motyw to teraz **białe karty na przyciemnionym ciepłym tle** (karta/tło 1,26:1). W jasnym
`--raised` jest o ton *ciemniejszy* od karty (tak wygląda „zaznaczone” na białym), w ciemnym
o ton jaśniejszy — znaczenie to samo: „krok ku oku na tej karcie”. Różnice tonu w ciemnym:
karta/tło 1,13:1, raised/karta 1,16:1, pop/karta 1,18:1 — ciche, ale widoczne bez obwódek.

**Poprawka po pierwszej uwadze Piotra (2026-11-26, wersja 224):** okno z treścią miało tło `--pop` (w jasnym motywie biel), a sekcje karty części też są białe — „cała karta biała, brak kontrastu między blokami”. Reguła: `--pop` zostaje tylko dla małych warstw bez kart w środku (menu, dymek, podgląd, czat); okno z treścią ma ton strony `--sheet`, a wszystko w nim układa się jak na stronie: blok `--surface`, w bloku kontrolki `--raised`, pola `--field`. Na karcie części blokiem jest też opis i „Parametry”. Kontrast okno/blok w jasnym 1,26:1, w ciemnym 1,13:1 — te same wartości co strona/karta.

### 1.2 Tekst

| Token | Rola | Ciemny | Jasny |
|---|---|---|---|
| `--ink` | tekst główny | `#EDE9E2` | `#17181A` |
| `--muted` | tekst pomocniczy, liczniki, etykiety, placeholder | `#BFB9AF` | `#4A4E55` |
| ★`--faint` | **tylko** wyłączone kontrolki i dekoracja; nigdy informacja | `#8F897F` | `#6F6A62` |

Kontrast tekstu (WCAG, policzony skryptem, nie zgadywany; wymóg 4,5:1):

| Para | paper | surface | raised | field | pop |
|---|--:|--:|--:|--:|--:|
| ciemny `--ink` | 12,80 | 11,32 | 9,79 | 13,90 | 9,61 |
| ciemny `--muted` | 7,95 | 7,03 | 6,08 | 8,63 | 5,97 |
| ciemny `--faint` (wyłączone) | 4,46 | 3,95 | 3,41 | 4,85 | 3,35 |
| jasny `--ink` | 14,14 | 17,77 | 15,62 | 17,77 | 17,77 |
| jasny `--muted` | 6,65 | 8,36 | 7,35 | 8,36 | 8,36 |
| jasny `--faint` (wyłączone) | 4,27 | 5,37 | 4,72 | 5,37 | 5,37 |

`--faint` w ciemnym nie spełnia 4,5:1 na kartach i dlatego nie wolno nim pisać niczego, co
trzeba przeczytać. Placeholder w polach = `--muted`.

### 1.3 Linie — kiedy linia jeszcze wolno

| Token | Kiedy | Ciemny | Jasny |
|---|---|---|---|
| `--line` | podział **wewnątrz jednej powierzchni** (`.hr`, wiersze historii, wiersze tabel, dolna krawędź `.top`) | `#45403A` (było `#57524A`) | `#DCD6CC` (było `#CFCAC2`) |
| `--line-strong` | obrys pól i kontrolek, które bez niego nie byłyby widać (3:1) | `#928B80` (było `#8A8378`) | `#857E74` |
| fokus | `outline:2px solid var(--teal-t); outline-offset:2px` (bez zmian) | | |

`--line-strong` ma ≥3:1 do każdej sąsiedniej powierzchni: ciemny 4,59 / 4,06 / 3,51 / 4,99 / 3,45
(paper / surface / raised / field / pop), jasny 3,19 / 4,01 / 3,53 / 4,01 / 4,01.

### 1.4 Akcenty

Trzy role każdego akcentu: **wypełnienie** (kształt na tle strony/karty), **znak UI** (obrys
chipa ilości, romb, trójkąt — musi mieć 3:1 na każdej powierzchni, też `--raised` i `--pop`),
**tekst** (4,5:1).

| Token | Ciemny | Jasny | Uwagi |
|---|---|---|---|
| `--amber` / `--teal` / `--verm` | `#E2A33B` / `#2E8C86` / `#D4553A` | jak ciemny | wypełnienia; kolory marki bez zmian |
| ★`--amber-ui` | `#E2A33B` | `#9C6610` | znak „kończy się”, gwiazdki oceny, pierścień celu |
| ★`--teal-ui` | `#3E9F98` | `#2E8C86` | obrys chipów ilości, kropki stanu |
| ★`--verm-ui` | `#E0674D` | `#D4553A` | romb „do sprawdzenia”, znak błędu |
| `--amber-t` / `--teal-t` / `--verm-t` | `#E2A33B` / `#6CC3BB` / `#F6A08B` (było `#F08E76`, 4,2:1 na przycisku w oknie) | `#8A5A0B` / `#1F6B66` / `#A93C25` (było `#B8432B`) | tekst w kolorze |
| `--blue-t`, `--sig-in`, `--sig-out` | bez zmian | bez zmian | tester układów |
| `--teal-fill` / `--verm-fill` + `--on-fill` | `#257571` / `#B9452C` + `#FFFFFF` | jak ciemny | przycisk główny, przycisk „usuń” |
| `--on-amber` | `#17181A` | jak ciemny | tekst na bursztynie |
| ★`--amber-soft` / `--teal-soft` / `--verm-soft` | `rgba(226,163,59,.16)` / `rgba(46,140,134,.18)` / `rgba(212,85,58,.14)` | te same | tło „włączonego” chipa, stanu, ostrzeżenia |

Kontrasty (znak UI wymaga 3:1, tekst 4,5:1):

| Para | paper | surface | raised | pop |
|---|--:|--:|--:|--:|
| ciemny `--teal-ui` | 4,88 | 4,32 | 3,73 | 3,66 |
| ciemny `--verm-ui` | 4,59 | 4,06 | 3,51 | 3,44 |
| ciemny `--amber-ui` | 7,03 | 6,22 | 5,38 | 5,28 |
| jasny `--teal-ui` | 3,21 | 4,03 | 3,54 | 4,03 |
| jasny `--verm-ui` | 3,24 | 4,07 | 3,58 | 4,07 |
| jasny `--amber-ui` | 3,87 | 4,86 | 4,27 | 4,86 |
| ciemny `--teal-t` / `--verm-t` / `--amber-t` | 7,50 / 6,52 / 7,03 | 6,63 / 5,76 / 6,22 | 5,73 / 4,99 / 5,38 | 5,63 / 4,89 / 5,28 |
| jasny `--teal-t` / `--verm-t` / `--amber-t` | 4,99 / 4,98 / 4,71 | 6,26 / 6,25 / 5,92 | 5,51 / 5,49 / 5,20 | 6,26 / 6,25 / 5,92 |
| `--on-fill` na `--teal-fill` / `--verm-fill` | 5,44 / 5,32 | | | |
| `--on-amber` na `--amber` | 8,07 | | | |
| tekst na „soft” (na karcie): ciemny ink / własny `-t` | morski 9,25 / 5,42 · bursztyn 8,36 / 4,59 · cynober 9,77 / 4,97 | | | |
| jasny ink / własny `-t` | morski 14,29 / 5,04 · bursztyn 15,74 / 5,24 · cynober 14,86 / 5,23 | | | |

Dlaczego nowe `-ui`: dziś obrys `--teal` na tle `--raised` ma w ciemnym 2,94:1, a bursztyn
w jasnym 1,75–2,2:1 — znaczek „kończy się” jest w jasnym motywie praktycznie niewidoczny.

### 1.5 Cienie (tylko to, co pływa)

Karty i wiersze **nie mają cienia** — poziom pokazuje ton. Cień dostaje wyłącznie warstwa
pływająca, w obu motywach tą samą zmienną:

| Token | Ciemny | Jasny | Gdzie |
|---|---|---|---|
| ★`--shadow-pop` | `0 16px 40px rgba(0,0,0,.45), 0 0 0 1px rgba(237,233,226,.06)` | `0 12px 32px rgba(60,45,25,.16), 0 1px 3px rgba(60,45,25,.10), 0 0 0 1px rgba(60,45,25,.06)` | okno, menu, podgląd, panel czatu, `.pick-cam` |
| ★`--shadow-float` | `0 6px 18px rgba(0,0,0,.35)` | `0 6px 18px rgba(60,45,25,.18)` | toast, dymek `.tip`, przycisk czatu `.chat-fab` |

Cienka linia 1 px w `--shadow-pop` zastępuje obwódkę okna (w ciemnym cień słabo widać).

### 1.6 Nakładki — rozrzucone `rgba` stają się tokenami

| Token | Wartość (oba motywy, chyba że podano) | Zastępuje (linie hub.css) |
|---|---|---|
| ★`--scrim` | ciemny `rgba(23,24,26,.62)`, jasny `rgba(23,24,26,.40)` | `#sheet .scrim` 242, `#menu .menuscrim` 1720 |
| ★`--hud-bg` | `rgba(23,24,26,.86)` | `.hud span` 494, `.compare .hud*` 551, `.ptag`/`.pid` 531–532 (.88), `.livebadge .chip` 434 (.75), `.btn.onphoto` 1651–1652 |
| ★`--hud-bg-soft` | `rgba(23,24,26,.6)` | `.pcheck` 533 (.5), `.tbadge,.tdel` 664, `.vf-tag` 680, `.btn.onphoto:focus-visible` 1656 |
| ★`--hud-ink` | `#EDE9E2` | 7× `#EDE9E2` na zdjęciach i w kamerze |
| ★`--hud-grid` | `rgba(237,233,226,.22)` / mocny `.75` | `.livewrap .gridov` 432 |
| ★`--dim` | `rgba(0,0,0,.45)` | maska celownika `.vf-rect` 939 |
| ★`--sel` | `rgba(226,163,59,.35)` | `::selection` 998 |
| ★`--ring-pulse` | `rgba(226,163,59,.38)` | `bcell-pulse` 1583, `.st.busy` 93 (.3) |
| `--amber-soft` / `--teal-soft` / `--verm-soft` | jak w 1.4 | 1762 (.14), 564/616/619 (.3/.2/.12), 619/1659/1710 (.12) |
| `--shadow-pop` / `--shadow-float` | jak w 1.5 | 243, 261, 514, 953, 1104, 1478, 1486, 1592, 1701, 1722 |
| `--quiet-bg`, `--hover`, `--press`, `--flash` | bez zmian | — |

**Zostają dosłowne:** kolory pasków rezystora (`.bands`, `#742` itd.), `.dip`, `#000` jako tło
wideo, `#fff` jako tło zdjęć (→ `--photo-bg`) i tekst na wypełnieniu (→ `--on-fill`).
`rgba(127,127,127,…)` w 986 i 1057 → `--hover`. Warstwa kamery i znaczniki na zdjęciach są
**ciemne w obu motywach** (`--hud-*` nie zmienia się w `.light`).

---

## 2. Zasada powierzchni (P6.1)

**Reguła:** granicę elementu pokazuje ton, nie obwódka. Element leży o jeden ton wyżej niż to,
na czym leży: strona `--paper` → karta/wiersz `--surface` → chip/zaznaczenie `--raised`. Okno z treścią
ma ton strony (`--sheet`) i w środku układa się tak samo jak strona (2.1); `--pop` (+ cień)
mają tylko małe warstwy pływające. Linia zostaje tylko tam, gdzie niesie informację albo gdzie bez niej
kontrolki nie widać.

**Stany tonem:**

| Stan | Jak |
|---|---|
| spoczynek | ton swojego poziomu |
| najechanie | o poziom wyżej (`--surface` → `--raised`); na `--raised` i `--pop`: `background-image:linear-gradient(var(--hover),var(--hover))` |
| wciśnięcie | to samo z `--press` |
| wybrane / bieżące | `--raised` + znacznik kształtem (romb bursztynowy przy `.nav.on`, jak dziś) albo `--teal-soft` dla chipów filtrów |
| fokus | pierścień `--teal-t` (bez zmian) |
| cel upuszczenia | pierścień 2 px `--amber-ui` (`.bcell.drop`) |
| wyłączone | `--faint`, bez tła |

**Tracą obwódkę i dostają ton** (lista roboczą dla wykonawcy; numery linii z dzisiejszego pliku):

| Grupa | Selektory | Po zmianie |
|---|---|---|
| chip pudełka | `.bx` 70, `.prow .bx,.card .bx` 71 | tło `--raised` (na karcie) / `--surface` (na stronie), bez linii; `.bx.loose` — tekst `--muted`, ikonka przerywana zostaje (kształt) |
| chipy-przyciski, filtry | `.chip-btn` 519, `.fchip` 1208, `.wlchip` 1453, `.rail .prefs button` 126, `.kbd` 56 | `--quiet-bg`; włączony `--teal-soft` + tekst `--teal-t` |
| przełącznik segmentowy | `.seg` 150 | tor `--field`, bez linii; włączony segment `--raised` |
| puste miejsca | `.empty` 160, `.th.none` 104, `.bmini>.free` 697, `.bcell.free`, `.th.txt` 706 | ton `--raised` (na karcie) lub `--surface`; w miniaturze ikona części/pudełka w `--muted` zamiast przerywanego kwadratu |
| kafle, wiersze, karty | `.btile` 771, `.asm-step` 861, `.sortbar.bulk` 1180, `.tlive` 601, 589, 604, 618, `.prow`, `.boxrow` | `--surface`, najechanie `--raised` |
| okna i pływające | `#sheet .sheet` | `--sheet` + `--shadow-pop`, bez `border` (od wersji 224, zob. 2.1) |
| | `.peek`, `.menu`, `.tip`, panel czatu 1486, `.pick-cam` 953 | `--pop` + `--shadow-pop`, bez `border` |
| pasek boczny | `.rail` 110 (`border-right`) | bez linii; ten sam `--paper` co strona |
| chipy czatu, `.chat-jobchip` 1761, `.chip.gives` 903, `.chip.holds` 1394 | | ton `--amber-soft` / `--teal-soft` / `--raised` |

**Zostają z linią (i dlaczego):**

| Co | Dlaczego |
|---|---|
| pola `.inp`, `textarea`, `select`, `.search` (1828, 133) — `--field` + 1 px `--line-strong` | kontrolka musi mieć granicę 3:1 (WCAG 1.4.11); białe pole na białej karcie bez linii znika |
| chipy ilości `.q-x` (pełna), `.q-a` (przerywana), `.q-low` (bursztyn), `.q-0` (kropkowana) | linia **jest** znaczeniem (kształt, nie tylko kolor); grubość 2 → 1,5 px, kolory `--teal-ui` / `--amber-ui` |
| `.hr`, wiersze historii, tabele testera, dolna krawędź `.top` | podział w jednej powierzchni |
| pierścienie: fokus, `.prop.sel`, `.bcell.hl`, `.bcell.drop`, `.mrow.on` | stan |
| moduły stołu (kamera, testery, akumulatory) | zmieniają się tylko kolory przez tokeny; układu i linii nie ruszamy |

Po etapie w pliku ma zostać ≤ 12 wystąpień `border:1px solid` (dziś 42) — to jest kryterium
odbioru P6.1.
Stan po części 6B (zasada okien, 2.1): **8** wystąpień — zasada okien nie dodała żadnej
obwódki, bloki pokazuje ton. Test `tests/test_hub2_stage6_look.py` pilnuje górnej granicy 12.

### 2.1 Jedna zasada dla okien, arkuszy i grup ustawień (część 6B)

**Reguła:** okno z treścią ma ton strony, a wszystko, co w nim leży, jest blokiem o ton
jaśniejszym — dokładnie tak jak na stronie. Wiersz do wyboru, rozwinięte pudełko i formularz
to blok `--surface`; najechanie i wybrany wiersz `--raised`; pola `--field` z obrysem
`--line-strong`. W bloku (karta, formularz) wiersze wracają do przezroczystych, jak wiersze na
karcie. Napisy (tytuł, „Ostatnio używane”, „Wszystkie pudełka”) leżą wprost na tonie okna.
Małe warstwy bez bloków w środku zostają `--pop`.

Dlaczego: w jasnym motywie biel na bieli zlewała bloki („cała karta biała”); w oknach wyboru
wiersze leżały wprost na tonie okna, bez granic. Jedna reguła w `hub.css` (sekcja „stage 6B:
one surface rule”), bez łatek pod ekran i bez zmian w znacznikach.

| Co | Selektor | Ton |
|---|---|---|
| okno z treścią (karta części, formularze, pięć okien wyboru, kreator pudełka, „Więcej” na telefonie, pytanie „Odrzucić zmiany?”) | `#sheet .sheet` | `--sheet` (= `--paper`) |
| wiersz do wyboru w oknie | `#sheet .sheet .pick` (bez `.oldlink`) | `--surface`, odstęp 4 px (`.picks`) |
| wiersz z przyciskiem obok (wyszukiwarka części, proponowane miejsce) | `.chprow`, `.chplace-sug` | `--surface` cały wiersz; najechanie zapala cały wiersz |
| kafel zdjęcia ze stołu | `.chtile` | `--surface`, zdjęcie bez pliku `--raised` |
| rozwinięte pudełko (przegródki) | `#sheet .sheet .chplace-grid` | `--surface`; przegródki `--raised`, wolne `--paper` (jak na stronie pudełka) |
| formularz w oknie (Edytuj pola, kreator, nowa kategoria, nowy projekt, usuwanie…) | `#sheet .sheet form.form` | `--surface`, 16 px (telefon 12 px) |
| najechanie, wybrany / rozwinięty wiersz | `.pick:hover`, `.pick.on` (też na stronie) | `--raised` (wybrany dodatkowo obrys `--teal`) |
| wiersz w bloku (karta, formularz) | `:is(.card,form.form) .pick` | przezroczysty, najechanie `--raised` |
| pola | `.inp`, `.search`, `textarea`, `select` | `--field` + 1 px `--line-strong` |
| małe warstwy pływające | `.menu`, `.peek` (kamera), panel czatu, `.pick-cam` | `--pop` + `--shadow-pop` |
| dymek, komunikat | `.tip`, `.toast` | odwrócone: tło `--ink`, tekst `--paper` |
| grupy Ustawień | `.settile`, `.setnav.card`, karty grup | `--surface` na `--paper`; wybrana `--raised` + bursztynowy znacznik |

Kontrast (sprawdzony testem `tests/test_hub2_stage6b_surfaces.py` w obu motywach, ustawionych
wprost): tekst wiersza na bloku ≥ 4,5:1, licznik `--muted` na bloku ≥ 4,5:1, obrys pola na
bloku formularza ≥ 3:1, okno/blok > 1,08:1 (jasny 1,26:1, ciemny 1,13:1 — jak strona/karta).
Słowo akcji w wierszu wyszukiwarki („Włóż do …”) jest tekstem, więc ma `--teal-t`, nie
`--teal` (biały blok + `--teal` dawał 4,03:1).

---

## 3. Typografia (P6.4)

### 3.1 Jedna skala

Siedem stopni jako zmienne na `.hl` (rozmiar i interlinia osobno, żeby `bigtext` mógł podmienić):

| Token | Rozmiar / interlinia | Do czego |
|---|---|---|
| `--fs-xs` / `--lh-xs` | 12 / 16 | liczniki, `.kbd`, podpis pod kafelkiem, numer w przegródce |
| `--fs-sm` / `--lh-sm` | 14 / 20 | tekst pomocniczy `.sm`, chipy, etykiety `.lbl`, okruszki, przyciski na komputerze (`--ctl-font` 14 zostaje) |
| `--fs-md` / `--lh-md` | 16 / 22 | tekst główny, nazwa części w wierszu, pozycje menu bocznego (akapity: `line-height:1.5`) |
| `--fs-lg` / `--lh-lg` | 18 / 24 | nagłówek sekcji karty `.h3`, (dawniej także nazwa części w kafelku wariantu B, usuniętego w 6B) |
| `--fs-xl` / `--lh-xl` | 22 / 28 | `.h2`, kod pudełka w „Masz to” |
| `--fs-2xl` / `--lh-2xl` | 28 / 34 | tytuł strony `.h1` (było 32/38 — „duży ciężki tekst”) |
| `--fs-num` / `--lh-num` | 36 / 40 | wielkie odczyty modułów (`.tile .big` 40, `.loccode` 30 → num/2xl) |

**Przypisanie dzisiejszych rozmiarów:** 9–12 px → `xs`; 13–14 → `sm`; 15–16 → `md`; 17–18 → `lg`;
20–22 → `xl`; 26–32 → `2xl`; 34–40 → `num`. Wyjątek bez zmian: pola na telefonie mają 16 px
(`@media (pointer:coarse)`, test w `test_hub2_stage3b_forms.py:77`), bo inaczej iOS powiększa
stronę.

### 3.2 Kroje

- **Space Grotesk** tylko w dwóch rolach: (1) tytuł strony `.h1` (700, `letter-spacing:-.3px`);
  (2) **kody i liczby**: kod pudełka (`.bx`, `.bsec-code`, kod na kafelku), numer na torebce
  (`.pt`), `#id`, liczby w chipach ilości i licznikach, odczyty modułów — zawsze z
  `font-variant-numeric:tabular-nums`. Nowa klasa pomocnicza `.code` (Space Grotesk 500).
  To jest charakter Hubu: kody wyglądają jak napisy na pudełkach.
- **Inter** wszędzie indziej: `.h2`, `.h3` (600), `.lbl`, `.navh`, `.src`, chipy tekstowe,
  przyciski, menu boczne. Wagi: 400 tekst, 500 nazwy i etykiety, 600 nagłówki.

### 3.3 Etykiety zwykłym zdaniem

`.lbl`, `.navh`, `.src`, `.chat-tag`, `.th.txt`, nagłówki tabel: **bez** `text-transform:uppercase`
i bez rozstrzelenia. Nowy wygląd etykiety: Inter 500, `--fs-sm`/`--lh-sm`, `--muted`,
`letter-spacing:0`. Teksty w `i18n/*.json` już są pisane zdaniem („Masz to”, „Listy robocze”),
więc zmiana jest tylko w CSS. `.lbl.tt` („Masz to”) zostaje w `--teal-t`.

### 3.4 `body.bigtext`

Zamiast pojedynczych reguł (836–838, 1558–1560) `body.bigtext` podmienia skalę:
`--fs-xs:13px/18`, `--fs-sm:16px/22`, `--fs-md:18px/26`, `--fs-lg:20px/28`; `xl`, `2xl`, `num`
bez zmian. Ponieważ po etapie cały CSS używa zmiennych, duży tekst działa wszędzie, a stare
reguły można usunąć.

---

## 4. Motyw (P6.5)

1. **Domyślnie „Systemowy”.** Gdy `localStorage['hub-theme']` jest pusty, `applyTheme('system')`
   (dziś `'dark'`: `hub.js` ~1318 i `settings.js` `lookCard()` ~617). Klucz `hub-theme` jest
   wspólny ze starym frontendem — nie zmieniamy jego nazwy ani wartości (`dark|light|system`).
2. **Ustawienia → Wygląd** (`lookCard`): przełącznik Ciemny / Jasny / Systemowy już jest
   (`set-theme`), zostaje. **Szybki przełącznik w menu bocznym** (`data-act="theme"`) zostaje:
   przełącza na przeciwny do *aktualnie widocznego* i zapisuje wybór jawnie.
3. **`meta theme-color`**: ciemny `#262420`, jasny `#E9E5DD` (nowy `--paper`; w `applyTheme`).
   `index.html` startowo zostaje `#262420`.
4. **Do sprawdzenia w jasnym** (zrzuty desk + telefon przed odbiorem):
   - zdjęcia części z przezroczystym tłem leżą na `--photo-bg` (biały) — na białej karcie
     miniatura musi dostać ton `--raised` jako ramkę 4 px albo zaokrąglenie z tłem, inaczej
     zlewa się z kartą;
   - chipy ilości (`--teal-ui`, `--amber-ui`), romb „do sprawdzenia”, gwiazdki oceny;
   - wykresy testera akumulatorów (`battery.js`: `--teal`, `--verm` na `--surface` = biały:
     4,03 / 4,07 — spełnia 3:1) i tester układów (`--sig-*`, `--blue-t`);
   - warstwa kamery, celownik, znaczniki na zdjęciach (`.ptag`, `.pid`, `.hud`, `.vf-*`) —
     **zostają ciemne** (`--hud-*`), sprawdzić, że nic nie przejęło `--ink` z jasnego;
   - `cam-live.js` ma wpisany `#2E8C86` — zamienić na `var(--teal)`;
   - siatka przegródek i miniatury pudełek (białe kafle na `#E9E5DD`).

---

## 5. Trzy ekrany: lista, Pudełka, Start

> **Historia:** etap 6A zrobił po dwa warianty (A i B) tych trzech rzeczy z tymczasowym przełącznikiem.
> Piotr wybrał A wszędzie (2026-11-26). Warianty B usunięto w etapie 6B (2026-11-26); ich opis
> (kafle ze zdjęciem, spis pudełek z lewej, Start z dużym polem szukania) zostaje w historii:
> `git show 148c898:hobbylab-hub/docs/wyglad-hub2.md`. Poniżej jest tylko to, co działa teraz.

### 5.0 Wspólne

- Nowe dane tylko z przeglądarki: `hub2-seen-parts` (ostatnio otwarte karty/podglądy, 12 id)
  i `hub2-seen-boxes` (ostatnio otwarte strony pudełek, 8 id) w `localStorage`. Zapis:
  `openCard` i akcja `part-peek` → `seenPart(id)`; `boxView(id)` → `seenBox(id)` (obie funkcje
  w `core.js`). Nie mylić z istniejącym `hub-recent-boxes` (= pudełka, *do których* coś
  włożono; używa go okno wyboru miejsca) — tamtego nie ruszamy. Po usunięciu wariantów B
  **nic już nie czyta** tych dwóch list (czytały je „Ostatnio oglądane” i „Ostatnio otwierane
  pudełka” ze Startu B); zapis zostaje, bo jest tani, a lista może jeszcze posłużyć.
- Większa miniatura: `bigThumb(url, w)` w `core.js` — gdy adres ma `w=…`, podmienia na `w`
  (serwer zna 160, 480, 1024); adres bez `w=` (pełny plik) zostaje.
- Klasa kontenera listy części to `.partlist`, nie `.plist` — `.plist` należy do tablicy
  projektów (`projboard.js`, `.pzone .plist`).
- Na telefonie pierwsza zakładka dolnego paska to „Start”, szukanie zostaje w górnym pasku.

### 5.1 Wiersz listy (P6.2)

Jeden znacznik wszędzie (Szukaj, Dodaj `hitrow`, strona pudełka `dragrow`, scalanie na karcie,
Start) — `partRow(p)` w `core.js`, bez żadnych opcji:

```
<div class="prow" data-act="part-peek" data-v="ID">
  <span class="th">…img…</span>
  <span class="grow prow-main">
    <a class="nm" href="#/part/ID" data-act="peek-full"><i class="ckdot"></i>Nazwa</a>
    <span class="prow-sub">P412 · #126 · zawiera 3</span>
  </span>
  <span class="prow-where">[jeden chip miejsca]</span>
  <button class="prow-q" data-act="part-peek" …>[chip ilości]</button>
</div>
```

- **Dwa znaczki:** ilość (w `.prow-q`) i miejsce (pierwszy kod pudełka; gdy pudełek więcej:
  „D15 +1”, w dymku pełna lista; brak pudełka, a jest zamontowane: chip „w: CineLog”; brak
  miejsca przy stanie > 0: „luzem”; brak stanu: bez chipu miejsca).
- **Co jest tekstem, nie znaczkiem:** `#id` i pierwszy numer torebki, „zawiera N” → zwykły
  tekst w `.prow-sub` (drugi numer jako „+1”); „Do sprawdzenia” → romb `.ckdot` (`--verm-ui`,
  8 px, z `aria-label`) przed nazwą, a pełny chip `chip ck` zostaje w podglądzie i na karcie.
- **Jedna reguła dotyku (2026-11-26, etap 6B).** Na urządzeniu dotykowym (`pointer: coarse`,
  sprawdzane w chwili kliknięcia w `peek-full` w `pwa/hub2/card.js`, nie w CSS) cały wiersz,
  razem z nazwą, otwiera podgląd; nazwa nie jest osobnym celem, bo na telefonie leży w środku
  wiersza i dotknięcie „mniej więcej w środek” trafiało raz w nią, raz obok. Pełna karta jest
  o jedno dotknięcie dalej: tytuł w podglądzie (`.ptitle`) jest linkiem do niej. Myszą i z
  klawiatury bez zmian: wiersz = podgląd, nazwa = link do karty, `.prow-q` = podgląd z
  klawiatury (z tym samym `aria-label`). Nazwa zostaje prawdziwym `<a href>` (długie
  przytrzymanie, nowa karta przeglądarki, czytnik ekranu). Reguła nie obejmuje wierszy w
  oknach wyboru (mają własne „wybierz”) ani chipów z nazwą (`pchip`) w krokach i projektach.
  Wysokość w trybie „przy stole” 88 px, `.prow-q` 56 px.

```
komputer                                                     telefon (390)
┌──────────────────────────────────────────────────────┐     ┌──────────────────────────────┐
│ [foto] LM358 wzmacniacz operacyjny SO-8     D15  ×12 │     │ [foto] LM358 wzmacniacz   ×12│
│  64px  P412 · #126                                   │     │  56px  operacyjny SO-8   D15 │
├──────────────────────────────────────────────────────┤     │        P412 · #126           │
│ [foto] ◆ Rezystor 10k 0805                  M03 ~200 │     └──────────────────────────────┘
└──────────────────────────────────────────────────────┘
```

Wiersz `--surface`, odstęp 4 px, wysokość 76 px, zdjęcie 64 px (telefon 56 px, `bigThumb(…,160)`),
nazwa w jednej linii (telefon: do dwóch, `line-clamp:2`), pod nią `.prow-sub` w `--muted`
`--fs-sm`. Na telefonie chip miejsca stoi pod chipem ilości (prawa kolumna).

*Dla Piotra:* „Lista jak dziś, ale spokojniejsza — większe zdjęcie, nazwa wyraźnie pierwsza,
a z prawej tylko dwie rzeczy: gdzie leży i ile jest. Numer części i numer torebki są zwykłym
szarym tekstem pod nazwą.”

### 5.2 Ekran Pudełek (P6.3) — „Półka”

Bez drzewa. `#/boxes` to **półka**: sekcje literowe jako nagłówki (`secHead`,
`data-act="box-section"`, klasa `.bsec-head .sectog`), pod nimi siatka kafli `auto-fill
minmax(168px,1fr)` (telefon 2 kolumny), potem sekcja „Odzysk” z kaflami pudełek odzysku i kafel
„Bez pudełka · N do odłożenia”. Strona jednego pudełka (`detailPane`) ma **pełną szerokość**,
bez listy z lewej (`.bxwrap.solo`), nawigacja okruszkami.

```
komputer                                                       telefon
Pudełka · 102 pudełka                [+ Dodaj] [Tryb sortowania] [−]   Pudełka   [+] [Sortuj]
M  Moduły  (12) ▾                                               M Moduły ▾
┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐    ┌──────────┐┌──────────┐
│ [foto] ││[mozai.]││[układ] ││  [ikon]││        ││        │    │  [foto]  ││ [mozaika]│
│▬▬▬▬▬░░░││        ││▬▬▬░░░░░││        ││        ││        │    │▬▬▬▬░░░░░ ││          │
│M01     ││M02     ││M03     ││M04     ││        ││        │    │M01       ││M02       │
│Arduino ││Czujniki││Sterow. ││Zasila. ││        ││        │    │Arduino   ││Czujniki  │
│2 pudełka w środku (notka, gdy są kuwety)                │    └──────────┘└──────────┘
D  Drobne  (7) ▸ (zwinięte)                                    Odzysk
Odzysk                                                          [P1 ▬▬░░] [P2 ▬░░░]
[P1 ▬▬▬░] [P2 ▬░░░]                                             [Bez pudełka · 37 ▸]
[▲ Bez pudełka — 37 do odłożenia ▸]
```

**Skąd obraz kafla** (kolejność, pierwszy dostępny):
1. `box.photo` → `bigThumb(…,480)`;
2. mozaika do 4 zdjęć części z wnętrza (`boxThumbs()`);
3. miniatura układu przegródek (`boxMap`, nieklikalna) dla pudełek z układem i pudełek odzysku;
4. ikona pudełka (`icon('box')`) na tle `--raised`.

**Zdjęcie, które się nie wczytało.** Obrazy powstają jako tekst HTML, więc jeden nasłuch
`error` w fazie przechwytywania (`document.addEventListener('error', …, true)` w `boxes.js`)
obsługuje wszystkie kafle: nieczytelne zdjęcie pudełka zastępuje obraz z pozycji 2–4 powyżej;
zepsuty obrazek w mozaice jest wyrzucany (gdy nic nie zostanie — pozycja 3 albo 4). Kafel nigdy
nie zostaje pusty.

**Zapełnienie:** tylko pudełka z przegródkami/kuwetami — pasek 4 px na dole obrazu, `--teal`
na `--field`, szerokość = zajęte/wszystkie. Liczby tylko w `aria-label` i dymku. `box.full` →
mały napis „pełne” w `--muted`.

**Czy coś nie ginie z półki.** Nagłówek strony liczy `ownBoxes()`: pudełka, które nie są
odzyskiem i nie są przegródkami układu. Półka rysuje kafle tylko pudełkom najwyższego poziomu,
więc pudełka zagnieżdżone (kuwety w pudełku bez układu przegródek) mają **notkę na kaflu
pudełka nadrzędnego**: „N pudełka w środku” (`boxes.subboxes`, drobny szary tekst pod nazwą).
Liczba w nagłówku sekcji literowej obejmuje te zagnieżdżone, więc suma liczb sekcji = liczba w
nagłówku strony = kafle + notki. Sekcja zwinięta ręcznie (`shutSections`, pamiętane) chowa
kafle celowo, ale jej nagłówek dalej pokazuje liczbę. Pudełka odzysku nie wchodzą do liczby w
nagłówku — mają własną sekcję „Odzysk” z kaflem każdego.

| Czynność (`data-act` / link) | Gdzie |
|---|---|
| Dodaj pudełko (`box-wizard`, `data-v=""`) | nagłówek, pusty stan, menu „⋯” pudełka |
| Tryb sortowania (`#/sort`) | przycisk główny w nagłówku, „⋯” pudełka |
| Zwiń/rozwiń wszystko (`box-fold-all`) | ikona w nagłówku strony; zwija i otwiera same sekcje literowe |
| Sekcje literowe (`box-section`, `box-sections-all`) | nagłówki nad kaflami |
| Bez pudełka (`#/sort`) | kafel na końcu półki |
| Strona pudełka: zmiana nazwy, „Włóż tu część”, „Uzupełnij z luzem”, dodanie kuwety/przegródki, menu „⋯”, zdjęcie, dział, przeciąganie wiersz → przegródka, podgląd części, sztuki czekające, podświetlenie z czatu | `detailPane`, pełna szerokość |

**Pusty stan:** brak pudełek → jedna karta „Nie masz jeszcze pudełek” + „Dodaj pudełko”.

**Co zniknęło razem z drzewem** (wpisy w `docs/zgodnosc-hub2-celowe.json`, powód: wybór Piotra
2026-11-26): akcja `box-fold` (zwijanie gałęzi), napisy `boxes.tree` i `boxes.no_box`. Kod drzewa
(`treePane`, `treeNode`, `folded`) usunięty z `boxes.js`; style `.btree`, `.bt-row`, `.bt-fold`,
`.bt-link` zostają, bo korzysta z nich drzewo kategorii w Szukaj (`catNode`).

*Dla Piotra:* „Pudełka wyglądają jak na półce — każde ma kafelek ze zdjęciem (albo ze zdjęciami
tego, co w środku), kodem i nazwą, a cienki pasek pokazuje, ile przegródek jest zajętych.
Kuwety w pudełku nie mają własnych kafli — na kaflu pudełka jest dopisek ‚2 pudełka w środku’.”

### 5.3 Ekran startowy (P6.6) — „Co czeka”

**Trasa:** `#/start` w `pwa/hub2/start.js` (`startView`, `actions`). Puste `''`, `#`, `#/`
prowadzą na `#/start`. **`#/find` zostaje jak było** (najnowsze najpierw, listy robocze, „Masz
to”, kategorie, pudełka); Start linkuje do niego. Pisanie w górnej szukajce przenosi na `#/find`,
skrót `/` działa na każdym ekranie i kieruje do szukajki górnego paska. Pusty magazyn →
`emptyInventory()` (z `find.js`). Menu boczne: „Start” pierwsze (ikona `home`), „Szukaj części”
pod nim; na telefonie pierwsza zakładka dolnego paska to „Start”, podświetlona także na `#/find`.

```
komputer                                                          telefon
Magazyn                                                            Magazyn
1 234 części · 87 pudełek                                          1 234 części · 87 pudełek
┌ Czeka na Ciebie ─────────────────────────────┐ ┌ Listy robocze ──┐ [Do zatwierdzenia 3][Odzysk 9]
│ [▣▣▣▣] Do zatwierdzenia: 3              ▸    │ │ Kończy się   12 │ [Asystent: 2 wyniki]
│ [▣▣]   Odzysk: 9 czeka                  ▸    │ │ Bez pudełka  37 │ Ostatnio ruszane
│ [✦]    Asystent: 2 do przejrzenia       ▸    │ │ Bez zdjęcia  41 │ [wiersz] ×5
└──────────────────────────────────────────────┘ │ Do sprawdz. 294 │ Listy robocze (chipy, przewijane)
┌ Ostatnio ruszane ────────────────────────────┐ │ …               │ [Dodaj zdjęciem][Wpisz ręcznie]
│ [wiersz części] × 6                          │ └─────────────────┘ [Wszystkie części ▸]
│ Wszystkie części (1 234) ▸                   │ ┌ Sortowanie ─────┐
└──────────────────────────────────────────────┘ │ 1 197/1 234 ▬▬▬ │
[+ Dodaj zdjęciem] [Wpisz ręcznie]                │ [Tryb sortowania]│
                                                  └─────────────────┘
```

| Blok | Dane (istniejące) | Pusty stan |
|---|---|---|
| Nagłówek + liczby | `state.snap.parts.length`, `ownBoxes().length` | — |
| Czeka: do zatwierdzenia | `state.status.counts.add_queue`; do 4 zdjęć z `GET /api/intake?status=pending&limit=4` → `#/add` | wiersz znika |
| Czeka: odzysk | `state.status.counts.recovery` (zajęte przegródki) → `#/recovery` | wiersz znika |
| Czeka: asystent | liczba z `state.status.assistant.pending` → `#/assistant` | wiersz znika |
| (cała karta) | | wszystko 0 → jedno zdanie „Nic nie czeka.”, bez karty |
| Ostatnio ruszane | `GET /api/history?limit=60&actor=person` → `histPart(e)` → do 6 różnych części → `partRow` w `.partlist` | „Tu pojawią się części, które ostatnio brałeś albo zmieniałeś.” |
| Listy robocze | `LISTS` z `find.js`; liczniki w dziale, który link otwiera → `#/find?list=…&sec=…`; „Do sprawdzenia” ostatnia | lista z zerem wyszarzona, nie znika |
| Sortowanie | jak `sort-card` w Szukaj | — |
| Szybkie czynności | `#/add`, `#/add/manual` | — |

Dane z historii i kolejki są czytane po pierwszym rysunku (błąd = blok pomijany); ekran
rysuje się też ponownie, gdy przyjdzie status. Na telefonie „Czeka na Ciebie” zostaje kartą (dwie
miniatury), kolejność: czeka, ostatnio ruszane, listy (przewijane chipy), szybkie czynności,
sortowanie.

*Dla Piotra:* „Start pokazuje stan magazynu — co czeka na zatwierdzenie, co leży w odzysku,
czym ostatnio się zajmowałeś, i listy porządkowe z boku. Szukanie jest w górnym pasku i pod
klawiszem /.”

---

## 6. Przełącznik wariantów — usunięty

Etap 6B (2026-11-26) usunął tymczasowy przełącznik razem z wariantami B:

- nie ma bloku „Na czas wyboru wyglądu” w Ustawieniach → Wygląd ani akcji `set-variant`;
- nie ma `variant()`, `setVariant()`, `readVariants()`, `VARIANTS` w `core.js` ani klas
  `body.var-*-b` i `body.route-start`;
- parametry adresu `?var-list=`, `?var-boxes=`, `?var-start=` są ignorowane;
- klucze `hub2-var-list`, `hub2-var-boxes`, `hub2-var-start` są kasowane z `localStorage` przy
  starcie (`dropStaleLookKeys()` w `core.js`, wołane z `hub.js` obok `applyTheme`; błąd
  magazynu nie przeszkadza). Te same parametry znikają z paska adresu (`history.replaceState`).

Przeglądarka, która miała zapisane „b” albo otwiera stary adres z parametrami, dostaje po prostu
zwykłe ekrany, bez błędów w konsoli (test w `tests/test_hub2_stage6_look.py`).

---

## 7. Kolejność prac i ryzyka

*(Plan z etapu 6A, zostaje jako zapis; punkty o wariantach i przełączniku są od 6B nieaktualne.)*

**Kolejność (każdy krok osobny commit, testy hub2 zielone przed następnym):**

1. **Fundament** (jedna osoba): tokeny z sekcji 1 (stare nazwy, nowe wartości, nowe zmienne,
   zamiana `rgba`/hex z 1.6), skala `--fs-*` i przepięcie wszystkich `font`/`font-size`, etykiety
   zdaniem, zasada powierzchni z sekcji 2, `body.bigtext` przez skalę, motyw „Systemowy” i
   `theme-color`, `variant()`/`readVariants()`/`setVariant()`, `seenPart`/`seenBox`, `bigThumb`,
   przełącznik w Ustawieniach, ikona `home`. Po tym kroku wszystkie ekrany wyglądają nowo,
   a warianty A = wygląd domyślny.
2. **Wiersz listy** (P6.2): nowy `partRow` (wspólny), klasa `.partlist` w trzech kontenerach,
   CSS wariantu B.
3. **Pudełka** (P6.3): kafel pudełka i obraz (wspólne), `overviewPane` A, spis + prawa kolumna B,
   `.bxwrap.solo` dla A, restyl strony pudełka.
4. **Start** (P6.6): `start.js`, trasa i nawigacja, oba warianty.
5. Zrzuty obu motywów × obu szerokości × wariantów do porównania dla Piotra.

**Wspólne elementy, których nie wolno zepsuć:**
- okna wyboru `choose-*` (`docs/okna-wyboru-hub2.md`) — używają `.prow`, `.bmini`, `.th`,
  `.seg`, `--raised`; po zmianie `--raised` w jasnym (biały → `#F3F0EA`) sprawdzić podświetlenie
  wiersza i propozycji w „wyborze miejsca”; okna przechodzą na `--pop`;
- formularz części (`docs/formularz-czesci-hub2.md`) — pola `.inp` dostają `--field` i linię
  `--line-strong`; wysokości z `--ctl-*` bez zmian;
- przyciski (`docs/przyciski-hub2.md`) — rodzaje i `--ctl-*` bez zmian; `.btn` już nie ma
  obwódki; tryb „przy stole” i reguły `.keepsize` dla modułów nietknięte.

**Skrypt zgodności** (`scripts/parity_hub2.py`, rejestr `docs/zgodnosc-hub2-celowe.json`):
żaden `data-act` ani klucz `i18n` nie jest usuwany, więc błędów „brak w nowym interfejsie” być
nie powinno. Pojawią się jako nowe (tylko liczone): trasa `start`, akcja `set-variant`, klucze
`i18n` z sekcji 6 i etykiety ekranu startowego (`start.*`). Po zmianach uruchomić
`python scripts/parity_hub2.py --write-ledger`, bo `--check-ledger` wymaga świeżego
`docs/zgodnosc-hub2.md`. Uwaga: klucze `boxes.parts`, `boxes.subboxes`, `boxes.pick_one`,
`boxes.levels` przestają być widoczne w przeglądzie A — **nie kasować ich** z JSON-ów (spis B i
okna nadal ich używają albo stary frontend ma je w rejestrze).

**Testy, które prawdopodobnie trzeba będzie dostosować:**

| Plik | Co przypina | Co zrobić |
|---|---|---|
| `tests/test_hub2_stage3b_lists.py` 333–352 | `#view .btree .bsec-head .sectog` (zwijanie sekcji w drzewie) | zawęzić do `#view .bsec-head .sectog` — sekcje są w obu wariantach |
| `tests/test_hub2_stage3b_lists.py` 213, 224–247 | `.cats-card .catshead`, `.tophit` na `#/find` | bez zmian, jeśli test otwiera `#/find`; sprawdzić |
| `tests/test_hub2_stage1.py` 276–277, 368–375 | `.prow a.nm`, `.wlrow .wlchip` po wejściu na `/hub2/` | wejście na `/hub2/` pokaże teraz Start — zmienić adres na `#/find` |
| `tests/test_hub2_stage3.py`, `test_hub2_stage3b.py`, `test_hub2_stage3b_rest.py` (`goto(page.base)` bez hasha, łącznie 9 miejsc) | Szukaj jako ekran domyślny | dopisać `#/find` |
| `tests/test_hub2_stage3b.py` 974 | `class="chip ck"` (karta) | zostaje na karcie; w wierszu jest `.ckdot` — sprawdzić, czy test patrzy na kartę |
| `tests/test_hub2_chat.py` 717 | `#view .bxwrap` na stronie pudełka | `.bxwrap` zostaje w obu wariantach (`.bxwrap.solo` w A) |
| `tests/test_hub2_stage4_place.py`, `test_hub2_chat*.py` | `.bcell` | klasa zostaje |
| `tests/test_hub2_stage3b_forms.py` 77, 92, 281 | rozmiar 16 px pól na telefonie, lista selektorów kontrolek, `hub-theme=light` | zachować; selektor `.wlchip`/`.fchip`/`.chip` bez zmian nazw |
| `tests/test_hub2_ui.py` 205–230 | jedna wersja `?v=` w `index.html`; klucze `localStorage` | podbić wersję; nowe klucze tylko z `hub2-` |
| `tests/test_hub2_stage1.py` 142 | brak `opacity` dla `body.busy .prow` | nie dodawać |

Ryzyko główne: **jasny motyw zmienia znaczenie `--raised`** (z „najjaśniejszy” na „o ton
ciemniejszy od białej karty”). 69 miejsc używa `--raised`; większość to chipy i najechanie
(dobrze), ale okna, menu, podgląd i czat muszą przejść na `--pop` w kroku 1, inaczej w jasnym
będą beżowe zamiast białych. Lista tych selektorów jest w sekcji 2 („okna i pływające”).

## 8. Przegląd na prawdziwych danych (6B)

Ekrany obejrzane na żywym magazynie (tylko odczyt) w obu motywach, 1440 i 390 px, także w trybie
„przy stole” i z dużym tekstem. Poprawione regułami wspólnymi, nie łatami na ekran:

- **Chip z długim tekstem zawija się w swoim wierszu** (`.sortmeta>.chip`, `.chips>.chip.st`, `.chip.ai`;
  tylko te — pozostałe chipy mają stałą wysokość, na której zmierzona jest karta części). Wcześniej port
  szeregowy w statusie sterownika („Tester akumulatorów”), „nowe pudełko: …” w sortowaniu i chip planu
  asystenta w Odzysku poszerzały stronę.
- **Okno wyboru części na telefonie**: akcja („Włóż do Z20”) ma własną linię pod nazwą i chipami.
- **Ile / pole liczby** w oknie projektu: etykieta i pole w jednej linii (`.fld.row`), po lewej.
- **Historia**: kreska rozdzielająca to `::after`, więc wiersz z zaokrąglonym najechaniem rysuje
  ją tak samo jak pozostałe.
- **„nowy” na telefonie** leży w pustym końcu pola szukania, nie na jego ramce; w jasnym motywie
  tekst ma 4,5:1; podczas pisania znika (miejsce potrzebuje przycisk „wyczyść”).
- **Podgląd na dotyk**: widoczny cichy przycisk „Otwórz kartę” (`.peek-open`, tylko `pointer:coarse`),
  bo nazwa w wierszu otwiera teraz podgląd, a nie kartę.
- Opis w podglądzie na telefonie nie pokazuje urwanej czwartej linii (odstęp to obramowanie
  w kolorze karty), `--verm-t` w ciemnym motywie jaśniejszy (4,2:1 → 4,9:1), listy wyboru
  („Sortuj”, „Dla działu”) nie ucinają tekstu przy dużej czcionce, pasek zbiorczy odzysku nie
  przykleja się przy dużym tekście i w trybie „przy stole”.
- **Uwaga do narzędzi pomiarowych**: na telefonie (`is_mobile`) przeglądarka powiększa układ do
  szerokości treści, więc `scrollWidth - innerWidth` zawsze daje 0. Poziomy zasięg mierzyć względem
  `visualViewport.width`.
