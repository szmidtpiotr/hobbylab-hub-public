# Ruch w hub2 — jeden mechanizm (etap 7, P7.1)

Ten dokument opisuje, jak w nowym interfejsie (`pwa/hub2/`) działa ruch: przesuwanie,
przenikanie i podświetlanie elementów, gdy ekran się zmienia. Kod jest w
`pwa/hub2/fx.js`; przełącznik i bramka „ogranicz ruch” w `pwa/hub2/core.js`. Pomocnicy,
którzy dokładają ruch w konkretnych miejscach (pakiety P7.2–P7.4), używają tylko funkcji
opisanych niżej. Źródło pomysłów i lista miejsc: `docs/analiza-2026-11-24-animacje.md`.

## Skąd problem

Każda czynność rysuje cały widok od nowa: kod składa tekst HTML i wstawia go w miejsce
starego (`innerHTML`). Stare elementy znikają, nowe powstają, więc przeglądarka nie wie,
że „ten wiersz” przed i po to ta sama rzecz — zwykłe przejście CSS nie ma od czego zacząć.
Tego modelu nie zmieniamy: bez frameworka, bez budowania, bez zależności.

## Jak to działa — FLIP

FLIP to skrót od angielskich słów „pierwszy, ostatni, odwróć, odtwórz”:

1. Tuż przed przerysowaniem mechanizm **mierzy**, gdzie stoją elementy z kluczem
   (`data-k`, `data-fx` albo wiersz części `.prow[data-v]`). Jeden przebieg odczytów.
2. Ekran **rysuje się od nowa od razu**, tak jak dotąd, w tym samym kroku co kliknięcie.
   Nic nie czeka na animację.
3. Mechanizm mierzy nowe położenia (drugi i ostatni przebieg odczytów).
4. Każdy element, który się przesunął, dostaje animację (Web Animations, czyli
   `element.animate()`), która **startuje ze starego miejsca i kończy w prawdziwym,
   nowym**. Animowane są tylko `transform` (przesunięcie) i `opacity` (przezroczystość),
   bo te dwie rzeczy przeglądarka liczy osobno od układu strony i nie zacina telefonu.

Ekran jest więc od pierwszej chwili w stanie końcowym, a ruch to tylko „nakładka” na nim.
Kliknięcie w trakcie ruchu trafia w prawdziwy, już nowy przycisk.

### Jak widok się zapisuje (opt-in)

Ruch jest **tylko na życzenie**. Czynność, która chce ruchu, woła `animateNext(...)` tuż
przed zwykłym przerysowaniem (po `await` zapisu na serwerze, nie przed). Przerysowanie bez
tego wywołania kosztuje tyle co dotąd: nie ma żadnego dodatkowego mierzenia.

### Zabezpieczenia

- **Błąd w animacji nie psuje ekranu.** Każdy krok jest w `try/catch`. Gdy coś rzuci
  wyjątek, ekran zostaje po zwykłym przerysowaniu, a wszystko tymczasowe (animacje,
  „duchy” starych elementów, style wpisane w element, nazwy `view-transition-name`)
  jest zdejmowane.
- **Nowe przerysowanie w trakcie ruchu** najpierw zatrzymuje cały poprzedni ruch
  (`settle()`: `animation.cancel()` na każdej zapisanej animacji, usunięcie duchów),
  dopiero potem mierzy. Ruchy się nie nakładają.
- **Animacje nie trzymają stanu końcowego** (`fill: 'forwards'` zakazane), bo wtedy ekran
  mógłby pokazywać coś innego niż prawdziwy stan. Jedyny wyjątek to `collapse()` (zwijanie
  wiersza, po którym zawsze przychodzi przerysowanie); gdy przerysowanie nie przyjdzie,
  po 1 s zwijanie jest cofane samo.
- **Limit:** najwyżej 40 przesuwanych elementów, liczone są tylko te widoczne na ekranie.
  Gdy widocznych jest więcej, zamiast przesuwania jest samo krótkie przenikanie.
- **Zagnieżdżenie:** gdy element z kluczem leży w innym elemencie z kluczem, który też się
  przesuwa, środkowy dostaje tylko własną różnicę położenia (bez podwójnego przesunięcia).

### View Transitions — tylko tam, gdzie wolno

View Transitions to wbudowany w przeglądarkę sposób: robi zdjęcie starego ekranu, podmienia
treść i płynnie przechodzi. Na czas przejścia **zamraża obraz i przechwytuje kliknięcia**.
Dlatego używamy go tylko przy zmianie ekranu (było już wcześniej), dla znacznika menu i dla
miniatury, która rośnie w zdjęcie karty. Przejście trwa najwyżej 320 ms. Gdy w jego trakcie
palec albo mysz dotknie ekranu, przejście jest natychmiast przerywane (`skipTransition()`),
a kliknięcie, które przeglądarka skierowałaby w „zdjęcie”, jest przekazywane do elementu,
który naprawdę leży pod palcem. Kliknięcie nie ginie.

## Tokeny czasu i krzywych

Jeden zestaw, zdefiniowany w `hub.css` na `.hl`; CSS używa ich przez `var()`, a JS czyta te
same wartości funkcją `dur()` / `ease()` (raz, potem z pamięci).

| Token | Wartość | Do czego |
|---|---|---|
| `--dur-fast` | 120 ms | wyjście, przenikanie listy, duch znikającego elementu |
| `--dur` | 180 ms | przesunięcie wiersza, wejście nowego elementu, zwijanie |
| `--dur-slow` | 260 ms | wjazd karty w Odzysku, okno od dołu na telefonie |
| `--ease-out` | `cubic-bezier(.16,1,.3,1)` | wszystko, co wchodzi albo się przesuwa |
| `--ease-in` | `cubic-bezier(.4,0,1,1)` | wszystko, co wychodzi |

Wartości zostały takie jak przed etapem 7 (analiza proponowała 120/200/320 — różnica jest
niewidoczna, a zmiana przestawiłaby dopracowane okna i powiadomienia). Górna granica dla
View Transitions: 320 ms.

## Gdzie ruch wolno, a gdzie nie

Wolno: przesunięcie rzeczy na nowe miejsce, wejście i wyjście jednego elementu, przenikanie
listy po zmianie filtra lub zakładki, zwinięcie grupy, przejście między ekranami, znacznik
menu, krótkie podświetlenie tego, co się zmieniło.

Nie dodawać ruchu:

- przy pisaniu w wyszukiwarce i w każdym polu tekstowym (ruch przy każdej literze);
- w podglądzie kamery, przy przybliżaniu, na suwakach i przy przeciąganiu — obraz ma iść
  za palcem, bez opóźnienia;
- przy szybkich powtarzanych czynnościach przy stole (seria, „Wziąłem 1”) — tylko
  istniejące mrugnięcie;
- w testerze układów w trakcie pomiaru; przy podglądzie etykiety odświeżanym po pauzie
  w pisaniu; przy przeciąganiu okna w dół na telefonie;
- wjeżdżanie sekcji przy przewijaniu, odbijanie, unoszenie kafelków, konfetti — nigdy.

## Kiedy ruchu nie ma (bramka `motionOn()`)

Każda funkcja ruchu pyta najpierw `motionOn()`. Gdy odpowiedź brzmi „nie”, dzieje się samo
zwykłe przerysowanie i nic więcej. Ruchu nie ma, gdy:

1. system ma włączone „ogranicz ruch” (`prefers-reduced-motion: reduce`);
2. w Ustawieniach → Wygląd i język „Ruch” jest „Wyłączony” (klucz `hub2-motion` w pamięci
   przeglądarki, wartość `off`);
3. karta jest w tle (`document.hidden`);
4. strona jest w teście, który ruchu nie zamówił (`window.__hubNoMotion`);
5. włączony jest tryb „przy stole” (`body.benchmode`) — tam liczy się szybkość.

**Zostaje zawsze** krótkie podświetlenie zmienionego wiersza (`.flash`) i „tyknięcie”
znaczka ilości (`.qtick`): to informacja, co się zmieniło, a nie ozdoba. Przy „ogranicz ruch”
i „Wyłączony” znaczek ilości tylko się rozjaśnia, bez skoku.

Punkty 1 i 2 strona łączy w jeden znacznik `<html data-motion="off">`. Wszystkie reguły CSS
„bez ruchu” (okna, powiadomienia, kółko na przycisku, dymki) są zapisane raz, pod tym
znacznikiem, więc przełącznik w Ustawieniach działa od razu i tak samo jak ustawienie systemu.

## Funkcje (API)

Wszystkie z `./fx.js`.

**`animateNext(kind, opts)`** — zamawia ruch przy następnym przerysowaniu. Rodzaje:

- `'move'` — elementy z kluczem jadą na nowe miejsce, nowe się pojawiają (przezroczystość),
  `{leave: true}` dodaje znikanie usuniętych w starym miejscu. `{root: '#sheet'}` — w oknie.
  ```js
  const out = await guarded(() => send(...));
  animateNext('move', {leave: true}); // potem zwykłe przerysowanie
  ```
- `'fade'` — krótkie przenikanie (120 ms) jednego elementu po zmianie filtra lub zakładki.
  ```js
  'cat-pick': (v) => { animateNext('fade', {target: '#view .list'}); state.cat = v; },
  ```
- `'slide'` — element o kluczu `key` wyjeżdża w bok, nowy o tym samym kluczu wjeżdża.
  ```js
  animateNext('slide', {key: 'rec-current', dir: 1}); // Odzysk: następny element
  ```
- `'fold'` — rozwinięcie lub zwinięcie grupy o kluczu `key`: to, co pod nią, jedzie na
  nowe miejsce, a odsłonięta treść się pojawia.
  ```js
  'box-fold': (v) => { animateNext('fold', {key: `grp-${v}`}); toggle(v); },
  ```

- `'swap'` — zmiana treści otwartego okna (krok kreatora): treść przenika, a okno, które urosło,
  jest odsłaniane przez `clip-path` od starego rozmiaru (`height` nie jest animowane; okno, które zmalało, tylko przenika).
  ```js
  animateNext('swap'); // tuż przed zmianą kroku i przerysowaniem okna
  ```

Element bez `data-k` dostaje klucz samego ruchu atrybutem `data-fx="…"` (nie wywołuje
podświetlenia przy zmianie tekstu, w przeciwieństwie do `data-k`).

**`play(el, cls, {always, ms})`** — jednorazowa klasa CSS: dodana, zdjęta po
`animationend` albo po `ms` (domyślnie 1200), cokolwiek pierwsze. `always: true` tylko dla
informacji zwrotnej, która ma działać także bez ruchu.
```js
play(document.querySelector('.verdict'), 'fx-enter'); // wynik testera
```

**`flip(els, mutate)`** — dla elementów **przesuwanych w drzewie strony**, a nie rysowanych
od nowa (tablica projektu): mierzy, wywołuje `mutate()`, mierzy, animuje.
```js
flip(column.children, () => column.insertBefore(box, before));
```

**`collapse(els)`** — zwija do zera wysokość najwyżej 6 małych elementów (wiersz, karta)
przed zapisem i przerysowaniem; zwraca obietnicę. Dla większej liczby tylko gaśnie. To jedyna
animacja wysokości; lepiej użyć `animateNext('move', {leave: true})`, które nie każe czekać.

**`shareNext(el, selector)`** — wspólny element przy zmianie ekranu: `el` (miniatura
w wierszu) „rośnie” w element `selector` na nowym ekranie (zdjęcie karty). Działa na
przejściu ekranu; nazwy `view-transition-name` są nadawane tylko na czas przejścia
i zawsze zdejmowane. Bez View Transitions — zwykłe przenikanie.
```js
// w obsłudze kliknięcia miniatury, zanim zmieni się adres:
shareNext(row.querySelector('.th'), '.pbig img');
```

**`viewTransition(update)`** — przejście całego ekranu (zmiana adresu, znacznik menu).

**Znacznik menu (przepis bez JS):** aktywna pozycja menu dostaje prawdziwy element znacznika
z nazwą w CSS, np. `.nav.on .mark{view-transition-name:hub-nav}` (tylko jeden widoczny
naraz: menu boczne albo dolny pasek). Przejście ekranu przesunie go samo; czas ustawia
`::view-transition-group(hub-nav){animation-duration:var(--dur)}`.

**`motionOn()`**, **`dur(name)`**, **`ease(name)`** — bramka i tokeny dla własnego kodu;
**`settle()`** — natychmiast kończy cały trwający ruch (używa go przerysowanie i testy).

Wewnętrzne, tylko dla `hub.js`: `before()`, `after(prev)`, `flashAfterRender(key)`.

## Koszt na telefonie (pomiar 2026-11-27)

Emulacja 390×844, procesor zwolniony 4×, mediana z 12 przerysowań. Przerysowanie bez
zamówionego ruchu: odczyt „przed” 4,8 ms, „po” 3,5 ms przy 40 wierszach listy — tyle co
przed etapem 7. Z ruchem `'move'` i 23 widocznymi, przesuwanymi wierszami: czas do
następnej klatki 39 ms zamiast 23 ms (ok. 0,7 ms na animowany element), bez długiego
zadania ponad 50 ms. Przy prawdziwych wierszach listy (8 widocznych z 40 albo z 200)
różnicy do następnej klatki nie widać w szumie pomiaru: drogi jest sam układ nowej listy
(120–450 ms przy 4×), który przerysowanie płaci i bez ruchu. Limit 40 zostaje.

## Pakiet 1 — co się rusza (P7.2)

| Miejsce | Gest | Co się rusza | Czas |
|---|---|---|---|
| Znacznik aktywnej pozycji menu (menu boczne `.rail`, dolny pasek `.tabs`) | zmiana ekranu (kliknięcie pozycji menu) | romb / kreska to prawdziwy element `.mark`. Komputer: z `view-transition-name` (`hub-nav`), przeglądarka przesuwa go w trakcie przejścia ekranu. **Telefon: bez View Transition** (opóźniał ekran), znacznik dolnej zakładki jedzie przez FLIP `transform` (`phoneRoute()` w `fx.js`), a `#view` przenika od 0,4 do 1 (120 ms). Gdy aktywna pozycja się nie zmienia, znacznik stoi w miejscu | 180 ms (`--dur`) |
| Zatwierdzenie lub odrzucenie propozycji na ekranie „Do dodania” (także zbiorcze) | kliknięcie, po odpowiedzi serwera | `animateNext('move', {leave: true})` tuż przed przerysowaniem: karta znika (duch w starym miejscu), karty niżej jadą w górę. Zapis idzie od razu, nic nie czeka na ruch. Klucze: `data-fx="add-p<id>"` (karta), `add-q<id>` (wiersz kolejki), `add-o<id>` (poczta) | 120 ms znikanie, 180 ms przesunięcie |
| Zmiana na ekranie „Do dodania” przyniesiona przez odpytywanie (np. nowe zdjęcie ze stołu) | ruch tylko wtedy, gdy listy naprawdę się zmieniły | nowy wiersz pojawia się przezroczystością, reszta się przesuwa; odpytywanie, które nic nie znalazło, nie rusza niczego | 180 ms |
| Nowy wiersz zdjęcia wysyłanego w tle | pojawienie się wiersza | przezroczystość (`fx-enter`, tylko dla klucza, którego wcześniej nie było); pasek postępu i odświeżenia stanu nigdy | 180 ms |
| Zdjęcie z kamery stołu | kliknięcie „Zrób zdjęcie” albo spacja | biały woal na kadrze w chwili kliknięcia, niezależnie od odpowiedzi serwera (`fx-shutter`, tylko `opacity`); nowa miniatura „wpada” na pasek (`fx-drop`: `opacity` + `transform`) | 120 ms błysk, 180 ms miniatura |
| Wiersz listy pod kursorem (`.prow`, wiersze okien wyboru `.pick`) | najechanie | tylko zmiana tła na `--raised`, bez przesunięcia; reguła tylko dla urządzeń z kursorem (`@media (hover:hover)`) | 120 ms (`--dur-fast`) |
| Żywe wartości | zmiana odczytu | moduł baterii: tylko temperatura i stan obciążenia mają `data-k` (podświetlenie przy zmianie); napięcie, prąd, pojemność i czas zmieniają się przy prawie każdym odczycie (co 5 s) i błyskałyby jak stroboskop, więc nie mają znacznika. Odzysk: cztery liczniki i „wolnych miejsc” mają `data-k`, bo zmieniają się tylko po czynności człowieka | 700 ms tint (istniejący `.flash`) |

Wszystko przechodzi przez bramkę `motionOn()` / `play()`, więc „ogranicz ruch”, przełącznik w Ustawieniach,
tryb przy stole, ukryta karta i testy bez zamówionego ruchu dają zwykłe przerysowanie. Klasy jednorazowe
(`fx-enter`, `fx-shutter`, `fx-drop`) są zdejmowane przez `play()`, a pod `:root[data-motion=off]` mają
własne reguły „bez ruchu”. Nazwy `view-transition-name` znacznika menu są w CSS i występują tylko na
elemencie widocznym (menu boczne albo dolny pasek). Czas grupy znacznika jest zapisany liczbą (180 ms),
bo pseudoelementy przejścia wiszą na `<html>`, gdzie tokeny z `.hl` nie są zdefiniowane.

## Pakiet 2 — co się rusza (P7.3)

| Miejsce | Gest | Co się rusza | Czas |
|---|---|---|---|
| Miniatura wiersza listy → zdjęcie na karcie (Szukaj, Start, „W środku” na stronie pudełka, wynik „Masz to”; z okna podglądu na telefonie przycisk „Otwórz kartę”) | zwykłe kliknięcie nazwy części (bez Ctrl / Shift / środkowego przycisku) | `shareNext(.th, '.pbig img')` w czynności `peek-full` (`card.js`, `shareThumb`): miniatura „rośnie” w zdjęcie karty jako jeden element przejścia ekranu (`view-transition-name: hub-shared`, nadawany tylko na czas przejścia). Z okna podglądu źródłem jest zdjęcie z okna. Pierwsza klatka karty (`cardFirstFrame`) ma od razu pole zdjęcia `.pbig.wait` z miniaturą wiersza (ten sam adres, więc z pamięci podręcznej) oraz zarezerwowane miejsce na pasek „gdzie leży”, nazwę, przyciski i kategorię, więc po dojściu danych pole zdjęcia **nie zmienia położenia**; pełne zdjęcie podmienia miniaturę w tym samym polu (miniatura zostaje pod nim jako tło do czasu załadowania). Część bez zdjęcia: stary szkielet i zwykłe przenikanie. **Tylko na komputerze:** na telefonie zmiana ekranu nie używa View Transition (sekcja „Pomiar na profilu telefonu”), więc miniatura nie rośnie | 260 ms (`--dur-slow`, literał w `::view-transition-group(hub-shared)`) |
| Wstecz z karty do listy | kliknięcie „Wstecz” | **bez** wspólnego elementu: zwykłe przenikanie ekranu. Wiersz listy po powrocie nie istnieje w chwili przejścia i leży w miejscu, które przywraca dopiero przewijanie, więc nie dałoby się tego zrobić niezawodnie | 120 / 180 ms |
| Lista w Szukaj po zmianie filtra | kategoria, montaż (SMD / THT), obudowa, lista robocza, dział, zakładka widoku, kolejność, „Wyczyść filtry” | `fadeList()` (`find.js`) = `animateNext('fade', {target: '#view .partlist, #view .boxtree'})`: sama lista przenika, nagłówek i filtry stoją | 120 ms |
| Pisanie w polu szukania | każda litera | **nic** — ścieżka pisania nigdy nie prosi o ruch (test to pilnuje) | — |
| Zwijanie grup | sekcja półki Pudełek (`box-section`), sekcja prawej kolumny karty (`side-fold`), „Parametry” (`params-fold`), „W tym pudełku” i plan w trybie Sortuj (`sort-inbox`, `sort-plan-fold`) | `animateNext('fold', {key})` z kluczami `data-fx="grp-bsec-<litera>"`, `grp-side-<sekcja>`, `grp-params`, `grp-inbox`, `grp-sortplan`: to, co pod grupą, jedzie na nowe miejsce (grupy niżej na półce mają własne klucze: `grp-recovery`, `grp-loose`), odsłonięta treść pojawia się przezroczystością. Zwinięcie: reszta jedzie w górę. Płytki w sekcji nie mają kluczy, więc limit 40 elementów nie dotyczy ich (liczą się tylko grupy). „Zwiń wszystko” (`box-fold-all`, `box-sections-all`) używa `'move'` | 180 ms |
| Przeniesienie części | przeciągnięcie na przegródkę; „Połóż tu część” na stronie pudełka; „Wyjmij z pudełka” i „Przenieś” z okna podglądu lub karty, gdy za nimi stoi strona pudełka albo tryb Sortuj (`moveMotion()`); przeniesienie w „W tym pudełku” w trybie Sortuj; „Cofnij” | `animateNext('move', {leave: true})` tuż przed przerysowaniem: wiersz wyjeżdża duchem tam, gdzie stał, albo wchodzi przezroczystością, reszta wierszy jedzie na miejsce. Zostaje `flashAfterRender` na miejscu docelowym (`inbox`, `p<id>`). „Cofnij” prosi o ruch w przerysowaniu, które pokazuje **nowy** stan (`loadSnapshot('move')`), nie w tym, które rysuje zapisaną kopię. Pola mapy przegródek nie mają kluczy, więc stoją w miejscu. Zapis nigdy nie czeka na ruch | 120 ms wyjście, 180 ms przesunięcie |
| Odzysk: następny element | „Następny”, wybór elementu z tablicy, po odłożeniu elementu (także zbiorczym) | `animateNext('slide', {key: 'rec-current', dir: 1})` prosi o ruch po przeczytanym „dokąd” i tuż przed przerysowaniem; po odłożeniu — w przerysowaniu, które pokazuje nową kartę, więc odpytywanie nigdy nie przesuwa karty. Stara karta odjeżdża duchem w bok, nowa wjeżdża. **Bez podświetlenia na wierzchu:** `fx.js` pomija podświetlenie klucza, który właśnie wjeżdża (przy wyłączonym ruchu, czyli w trybie przy stole i przy „ogranicz ruch”, podświetlenie zostaje jak dotąd, bo wtedy to jedyny sygnał zmiany). Dwa szybkie kliknięcia „Następny” oba się liczą: ruch jedzie po końcowym DOM-ie i niczego nie blokuje | 260 ms (`--dur-slow`) |

Czego **nie** ruszamy w tym pakiecie i dlaczego: powrót z karty do listy (wyżej), ekran rozpakowania pudełka
projektu (`pbox.js`; osobny ekran, nie lista, z której coś znika), „Wyjmij z rzeczy” w oknie rzeczy (`inside.js`;
brak listy za oknem), zwijanie drzewa kategorii w Szukaj (`cat-fold`; to nawigacja, nie grupa z treścią),
przełączniki w Dodaj (`queued-toggle`, `done-toggle`, `order-toggle`; mają własny cykl odpytywania).

## Pakiet 3 — co się rusza (P7.4)

| Miejsce | Gest | Co się rusza | Czas |
|---|---|---|---|
| Wynik testera układów (`tester.js`, karta „Wynik”) | wynik **przychodzi** (koniec Identyfikacji / Testu) | `play(karta, 'fx-verdict')`: karta wjeżdża (`opacity` + `translateY(8px)`); przy wyniku błędnym pierwszy blok `.tres.bad` dostaje jedno krótkie drgnięcie w bok (`fx-nudge`, kilka pikseli, bez pętli). Zagrywa go pierwsze przerysowanie (`paint()`), które pokazuje kartę **nowszego** wyniku niż ostatnio pokazany (`announced`; pierwsze przerysowanie po odpowiedzi jeszcze pokazuje kartę „trwa pomiar”), więc zmiana zakładki ani przerysowanie tego samego wyniku nie powtarzają ruchu. Wynik otwarty z historii nie jest zapowiadany. Funkcje strumienia zdarzeń (`handle`, `show`, …) zostają bez zmian (pilnuje tego test statyczny). **W trakcie pomiaru nic się nie rusza**; sztuczne pauzy `PACE` zostają bez zmian | 180 ms karta, 240 ms drgnięcie |
| Kreator pudełka (`boxwizard.js` → `hub.js`, wspólne przerysowanie okna) | „Dalej” (rozmiar → siatka) i „Wstecz” | `animateNext('swap')`: nowa treść okna przenika (`opacity` na dzieciach `.sheet`), a okno, które **urosło**, jest odsłaniane od starego rozmiaru przez `clip-path: inset(...)` (rysowanie bez przeliczania układu; promień rogów z okna). `height` nigdy nie jest animowane. Okno, które zmalało (siatka → rozmiar), tylko przenika: bez duchów starego tła nie da się go „zwinąć” czysto. Inne wielokrokowe okna nie używają tego kodu (każde przerysowanie otwartego okna to ta sama ścieżka, więc ruch na życzenie, nie z automatu) | 120 ms przenikanie, 180 ms odsłanianie |
| Lista kroków montażu (`assembly.js`, `.asm-box`) | zaznaczenie kroku (przycisk, „Gotowe i dalej”, spacja) | tylko **krok właśnie zaznaczony**: po przerysowaniu `play(.asm-box, 'fx-tick')` (kolor tła i ramki wchodzi od pustego pola, znacznik ptaszka `scale .4 → 1` + `opacity`). Krok jest zapisany w `asm.fresh` i zużywany przez pierwsze przerysowanie; przerysowanie nie rusza już zaznaczonych kroków. Przy stole (`benchmode`) bramka wyłącza ruch; szybkie kolejne zaznaczenia nic nie czekają | 150 ms |
| Tablica projektu (`projboard.js`) | przeciągnięcie bloku; strzałki na uchwycie; „Pełna szerokość” | przeciąganie przesuwa blok w drzewie, więc `flip(inne bloki, przesuń)`: pozostałe bloki jadą na nowe miejsca. **Przeciągany blok nie jedzie** (nie ma w nim nic poza natychmiastowym zajęciem miejsca: zakaz „ruchu za palcem”). Strzałki i „Pełna szerokość” przerysowują tablicę, więc `animateNext('move')` + klucz `data-fx="pbox-<blok>"`. `flip()` kończy najpierw własny trwający ruch tych elementów, żeby nie zmierzyć miejsca w połowie przesunięcia (poprawka w `fx.js`) | 180 ms |
| Zdjęcie na karcie (`card.js`, pasek miniatur) | wybór innego zdjęcia | `animateNext('fade', {target: '#view .pbig img'})`: samo duże zdjęcie przenika; pole zdjęcia ma stały rozmiar, więc nic się nie przesuwa. W oknie zdjęć celem jest zdjęcie z galerii | 120 ms |
| Przycisk „Drukuj” etykietę (`labels.js`) | druk | **już było**: wspólny `runWrite` daje przyciskowi `.is-busy` z kółkiem (`fx-spin`); test to sprawdza | — |
| Kropka „asystent pracuje” (Dodaj, pasek kolejki) | asystent czyta zdjęcia | kropka dostaje klasę `.working` **tylko gdy asystent naprawdę pracuje i ruch jest włączony** (sprawdzane przy rysowaniu); spokojna pętla `opacity`, okres 1,6 s. Kończy się razem ze stanem (następne przerysowanie nie nadaje klasy). Pod `data-motion=off` i w trybie przy stole kropka stoi | pętla 1,6 s |
| Wiersz skrzynki nadawczej offline (`outbox-hub.js` → `add.js`) | „Spróbuj ponownie” (wysłane), „Porzuć”, wysłanie po powrocie sieci | `animateNext('move', {leave: true})` w przerysowaniu, które zabiera wiersz (klucz `data-fx="add-o<id>"` już był): wiersz znika duchem w starym miejscu, niższe jadą w górę. Wysyłka nie czeka | 120 / 180 ms |
| Szkielet ładowania (`core.js` `loading()` + `hub.css` `.skel`) | każde ładowanie ekranu | szkielet jest w DOM od razu (testy go widzą), ale **niewidoczny przez 150 ms** (`animation-delay`, potem 120 ms pojawienia): szybkie ładowanie nie pokazuje szkieletu wcale. To nie ruch, więc zostaje także przy „ogranicz ruch”. Obejmuje **wszystkich** wołających jednym przepisem CSS; prawdziwa treść nigdy nie czeka. Widok, który pokazywał **tylko** szkielet, po dojściu treści dostaje `play(#view, 'fx-reveal')` (120 ms `opacity`); widok z czymś jeszcze na wierzchu (np. nazwa części w pierwszej klatce karty) nie jest przenikany, żeby nie migał | 150 ms zwłoka, 120 ms |

Wszystko przechodzi przez bramkę `motionOn()` / `play()`. Nowe klasy (`fx-verdict`, `fx-nudge`, `fx-tick`, `fx-reveal`)
mają reguły „bez ruchu” pod `:root[data-motion=off]` w `hub.css`; ruch Web Animations (`'swap'`, `flip`, `'move'`, `'fade'`)
w ogóle nie startuje bez bramki. Jedyny wyjątek to zwłoka szkieletu (nie jest ruchem). Czego **nie** ruszamy: pomiaru testera
w trakcie (tylko wynik na końcu), przeciąganego bloku, zwijania bloku tablicy (`pb-fold`), okna zmniejszającego się po kroku
„Wstecz” w kreatorze (samo przenikanie), kroków innych okien.

## Pomiar na profilu telefonu (etap 7)

Skrypt: `scripts/measure_motion_hub2.py` (lokalny serwer testowy z fałszywymi danymi, nic żywego).
Profil: 390×844, dotyk, procesor zwolniony 4× (`Emulation.setCPUThrottlingRate`), ruch włączony
i, jako punkt odniesienia, wyłączony (`window.__hubNoMotion`). Po 8 przebiegów każdego rodzaju
(czasy i klatki / profil kodu `fx.js` / drugie dotknięcie), mediana. Rozmiar danych: lista w Szukaj
48 wierszy ze zdjęciami; ekran Dodaj 13–14 propozycji; tryb Sortuj ok. 100 wierszy (46 luzem
w kolejce plus reszta magazynu testowego).

Mediany **przed zmianą** (ruch włączony / wyłączony). Długie zadania i klatki liczone od kliknięcia
do 600 ms później; „do klatki” = od kliknięcia do pierwszej klatki z nowym ekranem (dla „Zatwierdź”
w tym jest odpowiedź serwera); „`fx.js`” = czas kodu ruchu z profilera (z wywołaniami
`getBoundingClientRect` i `animate`), profiler go nieco zawyża.

| Przejście | zadań >50 ms | najdłuższe | razem | `fx.js` | do klatki | klatek | najdłuższa przerwa | przerw >50 ms | 2. dotyk |
|---|---|---|---|---|---|---|---|---|---|
| Lista → karta, ruch włączony | 3 | 170 ms | 369 ms | 8 ms | **349 ms** | 9,5 | 300 ms | 2 | 8/8 |
| Lista → karta, wyłączony | 2 | 57 ms | 112 ms | 6 ms | 52 ms | 27,5 | 83 ms | 2 | 8/8 |
| Zatwierdzenie propozycji, włączony | 2 | 219 ms | 277 ms | 42 ms | 422 ms | 20 | 42 ms | 0 | 8/8 |
| Zatwierdzenie propozycji, wyłączony | 2 | 204 ms | 254 ms | 4 ms | 447 ms | 22,5 | 42 ms | 0 | 8/8 |
| Przeniesienie części (Sortuj), włączony | 2 | **645 ms** | 853 ms | **390 ms** | 315 ms | 4 | 33 ms | 0 | **0/8** |
| Przeniesienie części (Sortuj), wyłączony | 2 | 334 ms | 588 ms | 15 ms | 332 ms | 3 | 33 ms | 0 | 7/8 |

Budżet: kod ruchu nie robi długiego zadania ponad 50 ms (ruch nie dodaje zadań, których nie ma wersja
bez ruchu), ekran nie jest później niż o klatkę lub dwie, kliknięcie w trakcie ruchu nie ginie.

- **Zatwierdzenie propozycji: mieści się** (na granicy: `fx.js` 42 ms z profilerem, ruch nie dodaje
  zadań, ekran nie spóźniony, dotyk 8/8). Bez zmian.
- **Lista → karta: nie mieści się.** Kod `fx.js` jest tani (8 ms), ale samo przejście widoku (zdjęcie
  starego ekranu z 48 miniaturami) opóźnia kartę o ok. 300 ms, a zadanie rośnie z 57 do 170 ms.
  To koszt przeglądarki, nie naszego kodu, i dotyczy każdej zmiany ekranu przez View Transition (patrz
  niżej: „Zmiana ekranu na telefonie”). Na telefonie (`max-width:700px`, `onPhone()` w `fx.js`) zmiana
  ekranu nie używa już View Transition, więc miniatura nie „rośnie” w zdjęcie. Po zmianie: 49–60 ms do klatki
  (bez ruchu 59 ms), najdłuższe zadanie 65–78 ms (bez ruchu 58–62 ms).
- **Przeniesienie części: nie mieści się.** `play2()` (duchy i animacje przesuwania przy ok. 100 wierszach)
  kosztuje ok. 390 ms i dokłada ok. 310 ms do długiego zadania, a szybkie drugie dotknięcie ginie (0/8).
  Na telefonie przeniesienie (Sortuj, strona pudełka, okno podglądu i karta) robi zwykłe przerysowanie:
  `if (!onPhone())` przed `animateNext('move', …)` w `boxes.js`. Po zmianie: `fx.js` 15 ms,
  najdłuższe zadanie 329 ms (jak 334 ms bez ruchu), dotyk 8/8.

### Zmiana ekranu na telefonie (pomiar 2026-11-27)

Ten sam profil (390×844, dotyk, 4×), 8 przebiegów, dotknięcia dolnych zakładek między ciężkimi ekranami
(Start → Pudełka, Pudełka → Dodaj, Szukaj z 48 wierszami → Dodaj, Dodaj → Pudełka) i „Otwórz kartę” z okna
podglądu. Mediana „do klatki” z nowym ekranem, ruch włączony / wyłączony; długie zadania: najdłuższe.

| Zmiana ekranu | Telefon, View Transition (przed) | Telefon, wyłączony | Telefon, po zmianie | Komputer 1440×900, bez spowolnienia, włączony / wyłączony |
|---|---|---|---|---|
| Start → Pudełka | 176 / 29 ms; zadanie 61 / 59 | 29 | 27 ms; zadanie 55 | 132 / 9 ms |
| Pudełka → Dodaj | 209 / 30 ms; zadanie 106 / 89 | 26 | 25 ms; zadanie 106 | 137 / 12 ms |
| Szukaj (48) → Dodaj | 306 / 27 ms; zadanie 135 / 93 | 30 | 28 ms; zadanie 113 | 236 / 7 ms |
| Dodaj → Pudełka | 215 / 41 ms; zadanie 72 / 64 | 40 | 40 ms; zadanie 70 | 263 / 20 ms |
| „Otwórz kartę” → karta | 349 (ze wspólnym elementem) / 52 ms | 59 | 49 ms; zadanie 79 / 62 | 252 / 9 ms |

(Pierwsza liczba w kolumnie „przed”: ruch włączony, druga po ukośniku: wyłączony; drugie dotknięcie
w trakcie zmiany ekranu zarejestrowane 8/8 w każdej komórce.) Przejście widoku opóźniało nowy ekran
o 150–280 ms na telefonie i **o 120–250 ms także na komputerze bez spowolnienia**. Na komputerze
zostawiono je bez zmian (poza zakresem tego pomiaru; warto zbadać osobno).

Na telefonie `viewTransition()` (`fx.js`, `phoneRoute()`) robi więc zwykłą, synchroniczną zmianę ekranu,
a potem, tylko gdy ruch jest włączony, na gotowym już DOM: przenikanie `#view` od 0,4 do 1 (120 ms,
sama `opacity`, bez `transform` na `#view`, bo przeszkadzałby elementom `fixed` i `sticky`) oraz
przesunięcie znacznika dolnej zakładki (FLIP: jeden odczyt przed, jeden po, tylko `transform`,
180 ms). Obie animacje idą przez śledzone `animate()`, więc `settle()` je kończy; wyjątek w nich zostawia
gotową zmianę ekranu. Znacznik menu bocznego na komputerze nadal jedzie przez `view-transition-name`.

Czego pomiar **nie** mówi: jak to chodzi na prawdziwym telefonie i jego GPU (headless Chromium
rysuje programowo, a spowolnienie 4× jest jednakowe dla wszystkiego, nie jak prawdziwy procesor);
przerwy klatek (`rAF`) pokazują tylko zacięcia głównego wątku, bo `transform` i `opacity` liczy
kompozytor poza nim. Czas „do klatki” przy dotknięciu zakładki liczy do pierwszej klatki z nowym ekranem,
a nie do namalowania szkieletu ładowania. Wartość `do klatki` przy „Zatwierdź” zawiera czas odpowiedzi serwera.

## Testy

Każdy kontekst przeglądarki w testach hub2 (`tests/conftest.py`) startuje z wyłączonym
ruchem: skrypt startowy ustawia `window.__hubNoMotion = true`. Podświetlenie i tyknięcie
zostają, więc istniejące testy widzą to samo co przed etapem 7. Test, który chce ruchu,
prosi o niego jawnie: `browser.new_context(..., hub_motion=True)` (także przez `_page`
z `tests/test_hub2_stage3.py`). Testy ruchu (`tests/test_hub2_stage7_motion.py`) sprawdzają
stan końcowy, a nie klatki: położenie elementów, brak resztek i brak trwających animacji.

## Jak wyłączyć ruch

Ustawienia → Wygląd i język → „Ruch”: „Jak w systemie” (domyślnie) albo „Wyłączony”.
Wybór obowiązuje w tej przeglądarce i działa od razu. Ten sam efekt daje systemowe
„ogranicz ruch” w telefonie lub komputerze.
