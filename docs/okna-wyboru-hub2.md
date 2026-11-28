# Wspólne okna wyboru w hub2 — projekt etapu 4 (P4.1–P4.6)

Dokument projektowy etapu 4 planu `docs/PLAN-WDROZENIA-2026-11.md`. Powstał 2026-11-26, **przed** zmianą
kodu. Dotyczy tylko `pwa/hub2/` (stary `pwa/hub/` jest zamrożony) i addytywnych zmian w `bom_agent/`.
Odniesienia `plik:linia` to stan `pwa/hub2/` z 2026-11-26 (po etapie 3B). Każde okno trzyma się zasad
z `docs/przyciski-hub2.md` cz. (b): lista wyboru nie ma przycisku głównego, rząd ma najwyżej trzy
widoczne przyciski, rozmiary biorą się ze zmiennych `--ctl-*`.

## 1. Stan dziś w hub2

**Skąd zdjęcie (P4.1, P4.2)** — pięć kopii tego samego okna i dwa miejsca bez okna.

| Miejsce | Okno / czynności | Czym się różni |
|---|---|---|
| Karta części | `card.js:712` okno `part-photo-src`, czynności `card.js:836-840`, zapis `card.js:1059` | kamera stołu zawsze (nawet bez stanowiska) |
| Pudełko | `boxes.js:1057` `box-photo-src`, `boxes.js:1145-1150`, zapis `saveBoxPhoto` `boxes.js:1133` | jak wyżej, plus `back` do `box-quick` |
| Linia zamówienia | `add.js:1712` `line-photo-src`, `add.js:1325-1330`, zapis `linePhoto` `add.js:1156` | jak wyżej |
| Rzecz z kolejki | `thing.js:238` `thing-shot-src`, `thing.js:317-324`, zapis `thing.js:434` | inne nazwy i kolejność, kamera stołu tylko ze stanowiskiem, wiele plików, kolejka wysyłania |
| Ręczne dodawanie | `add.js:925` `photosBlock` — dwa przyciski na ekranie | brak kamery stołu |
| Okładka projektu | `projwork.js:233` przycisk „Wgraj” w oknie `cover` | tylko plik |
| Zdjęcie projektu | `projwork.js:262` okno `pw-photo-to` z polem „Z14” | numer wpisywany ręcznie |
| Kamera stołu | `viewfinder.js:40` `benchPhoto(purpose)` → okno `vf-pick` → wizjer; wysyłka `viewfinder.js:301-360` | sama wysyła plik dla każdego `purpose.kind` (box/part/line/shot/new) |
| Aparat urządzenia | `phonecam.js:53` `openPhoneCamera(purpose, onShot)` | już oddaje `File` do `onShot` |

Zdjęcia zrobionego wcześniej kamerą stołu nie da się dziś przypiąć do części ani pudełka:
biblioteka (`cam-photos.js:169-170`) ma tylko „Do Dodaj” i „Do projektu”.

**Wskaż istniejącą część (P4.3)** — cztery kopie wyszukiwarki.

| Miejsce | Kod | Różnice |
|---|---|---|
| Pudełko → „Włóż tutaj” | `boxes.js:457` `findHits`, `:473` `onBoxFind`, `:484` `putFound`, okno `box-find` `:1013`, czynności `box-put`/`box-find-open` `:1251-1252` | wiersz `partRow` + przycisk; „już tu leży” bez przycisku |
| Zawartość rzeczy / „Zamontuj w…” | `inside.js:57` `finderHits`, `:75`, `:84` `finderBlock`, okna `inside-add` `:105` i `inside-into` `:130`, czynności `:207`, `:215` | cały wiersz jest przyciskiem `.pick`; wpis `#123` = dokładnie ta część; osadzone w oknie z drugim formularzem |
| Scalanie | `card.js:686` `mergeHits`, `:700`, okno `merge-part` `:752`, `merge-pick` `:984` | puste pole pokazuje „podobne” (`lookalikes`) |
| Pozycja projektu „Wskaż część” | `projects.js:208` `partPickRows`, okno `pl-link` `:229`, `pl-link-to` `:338` | 400 wierszy filtrowanych w miejscu, „dostępne” na górze, „Odłącz” |
| Wejście tekstu | `hub.js:1106-1117` — trzy osobne gałęzie po `id` pola | |

Poza zakresem zostają: wyszukiwanie w ręcznym dodawaniu (`add.js:796` `localHits`, szuka też u dostawców
i decyduje, czy formularz dodaje nową część) i lista kandydatów w montażu (`assembly.js:375`) — patrz
rozdz. 7.

**Kategoria (P4.4)** — okno z wyszukiwaniem tylko na karcie (`card.js:722` `part-cat`, `card-cat-pick`
`:974`, `cat-set` `:975`); zwykłe listy rozwijane w „Edytuj pola” (`card.js:738`), ręcznym dodawaniu
(`add.js:834`, `:976`, wartość pusta = „niech asystent”), propozycji (`add.js:1674`, wartość to
**napis** „Dział → Nazwa” plus osobne pole „nowa kategoria”) i „Zrób z tego część” w zawartości rzeczy
(`inside.js:153`). Drzewa w `find.js` i `settings.js` nie są oknami wyboru i zostają.

**Miejsce (P4.5)** — rdzeń to `openBoxPicker` (`boxes.js:978`), okno `box-pick` (`:1064`), `chooseBox`
(`:1204`) → osobne okno przegródki `cell-pick` (`:1035`, siatka `cellGrid` `:922`) → `finishPick`
(`:1217`), który rozdziela wynik po napisie `purpose` (rejestr `pickers` `:939`, plus trzy
`if`-y na `recovery`, `thing`, `manual`, `sort`). Celów (`purpose`) jest 17, wszystkie w tabeli 3.5. Poza nim:

- karty „Do dodania” (`add.js:325` `itemBoxLine`, `:500` `orderLine`) i Odzysku (`recovery.js:216`
  `currentCard`, `:323` `chosenPlace`) rysują to samo podobnie, ale dotknięcie przegródki w małym
  pudełku w „Do dodania” od razu zapisuje (`prop-box` `add.js:1447`), a w Odzysku tylko zaznacza
  (`rec-cell` `recovery.js:380`); Odzysk pokazuje inne propozycje jako żetony (`recovery.js:259`);
- karta części ma własny blok propozycji (`card.js:471` `suggestion`) i własne skróty do `cell-pick`
  (`card.js:931-946`), Odzysk też (`recovery.js:365` `askCell`);
- „Cofnij” brak w „Do dodania”, Odzysku i przy przenoszeniu pudełka do pudełka;
- pole formularza `boxField` (`boxes.js:954`) jest wspólne i zostaje.

**Nowe pudełko (P4.6)** — kreator `openWizard` (`boxwizard.js:24`) i obok niego cztery drogi „z samą
nazwą”: okno `box-name` w trybie zakładania (`boxes.js:1097`, `:1108`, czynność `box-new` `:1324`,
przycisk `:433`), `prop-box` i `prop-line-box` (`add.js:1447`, `:1423`, `POST /api/warsztat/boxes`
po drugim dotknięciu) oraz formularz `add-place-new` (`add.js:1873`, `new_name` do serwera).
`window.prompt` w hub2 już nie występuje.

## 2. Wspólny kontrakt

Nowy moduł `pwa/hub2/choose.js` (maszyneria, bez wyglądu) i cztery moduły okien: `choose-photo.js`
(źródło zdjęcia i zdjęcia stołu), `choose-part.js`, `choose-cat.js`, `choose-place.js`. Nazwa `pick.js`
jest zajęta (zbieranie części projektu), a `pickers` w `boxes.js` znika razem z `purpose`. Każdy moduł
okna eksportuje `sheets`, `makeActions()` i ewentualnie `uploads`, łączone w `hub.js:89-91` jak reszta.

```js
// choose.js — jedno żądanie wyboru naraz (okno jest modalne)
export function openChooser(kind, opts)      // kind: 'photo' | 'bench' | 'part' | 'cat' | 'place'
export function embedChooser(kind, opts)     // to samo, ale okno należy do wołającego (inside-add); zwraca token
export async function choose(result)         // wołają wiersze okna; patrz „Zakończenie”
export function chooserBack()                // „Wstecz”, × , tło, Escape — powrót do okna wołającego
export function chooserStep(kind, extra)     // krok w tym samym żądaniu: 'photo' → 'bench' i z powrotem
export const live                            // {token, kind, step, opts, back, typed, q, sel} | null (tylko do odczytu)

// Opcje wspólne dla wszystkich okien:
// {
//   mode:   'save' | 'hint' | 'field',  // zapis stanu teraz | wskazówka do późniejszego zatwierdzenia | pole formularza
//   title:  string,                     // nagłówek, już przetłumaczony
//   note:   string?,                    // jedno zdanie pod nagłówkiem
//   onPick: async (result) => out | null | undefined,
//                                       // null = nie wyszło (wołający już pokazał błąd), okno zostaje
//   done:   (result, out) => string?,   // tekst dymka po sukcesie; z „Cofnij”, gdy jest jak cofnąć
//   undo:   async (result, out) => void // tylko 'hint': przywraca poprzednią wartość (bez historii)
// }

// Kształt okna w state.sheet — zwykłe dane, bez funkcji (klucz odświeżania to JSON.stringify):
// {kind: 'choose-photo'|'choose-bench'|'choose-part'|'choose-cat'|'choose-place', token: 'c7', rev: 3,
//  ...dane do narysowania (np. sel: 412 — rozwinięte pudełko, busy: 'Z14')}

// Wyniki (result) poszczególnych okien:
// photo/bench: {files: File[], via: 'bench-live'|'bench-photo'|'device'|'file', ref?: 'Z14'}
// bench (sam, projekt): {ref: 'Z14'}                    — gdy opts.fetch === false
// part:  {part: row}                                    — wiersz ze state.byId
// cat:   {id, path, label} | {assistant: true}          — label = „Dział → Nazwa” dla propozycji
// place: {box: id|null, cell: id|null, code: 'M05/03'|'', created: bool}
//        box === null = „bez pudełka”; cel zapisu to cell ?? box
```

**Gdzie żyje funkcja zwrotna.** `state.sheet` jest czystymi danymi i jest porównywany przez
`JSON.stringify`, więc funkcje trzymamy poza nim — tak jak `openWizard` trzyma `then` w zmiennej
modułu `wiz` (`boxwizard.js:24`). `openChooser` zapisuje całe `opts` w `live` i daje oknu numer `token`;
okno i jego czynności czytają `live`, a gdy `live.token !== state.sheet.token` (okno zamknięte
i otwarte inne), czynność nic nie robi. Jedno żądanie naraz wystarcza, bo okna są modalne; przejście
„skąd zdjęcie → zdjęcia stołu” to `chooserStep`, ten sam token. Kreator wywołany z okna miejsca ma własny
`wiz` i wraca przez `then.done` / nowe `then.back` (3.5).

**Powrót do okna wołającego.** `openChooser` zapamiętuje `back = state.sheet` (o ile było otwarte i nie
jest podglądem `part-peek`) i to, co wpisano: `typed = hooks.typedSheet()`. Okno z `back` ma `backBtn`
(`core.js:162`). Po `chooserBack()` albo po wyborze w trybie `field`: `state.sheet = back`,
`hooks.keepTyped(typed)`. Wymaga to drobnej zmiany w `renderSheet` (`hub.js:778`): mapa z
`keepTyped(map)` ma wracać do okna także wtedy, gdy rodzaj okna się zmienił (dziś tylko przy tym samym
rodzaju). `putBack` i tak nie nadpisuje pola, którego narysowana wartość się zmieniła — więc wybrana
wartość wygrywa z wpisaną wcześniej. Krzyżyk, tło i Escape w oknie wyboru z `back` działają jak
„Wstecz” (nowy `hooks.sheetBack` sprawdzany w `closeTop`, `hub.js:683`), żeby nie zgubić formularza
propozycji jednym Escape.

**Niezapisany tekst (P3.3).** Pola wyszukiwania w oknach mają `data-nodirty`, więc okno wyboru nigdy nie
pyta „Odrzucić zmiany?”. Formularz wołającego pyta dalej sam, bo wraca z wpisanymi wartościami. Pole
„Nowa kategoria” w oknie kategorii jest daną (bez `data-nodirty`).

**Zakończenie `choose(result)`.** 1) `runWrite(…, {lock: 'choose'})` — drugie dotknięcie w trakcie nic nie
robi, dotknięty wiersz kręci się; zapisy w `onPick` idą jak dziś przez `guarded`/`write`. 2) `null` →
okno zostaje. 3) Sukces: `field` → powrót do `back` i dopiero potem `onPick` (wołający zmienia np.
`draft`); `save`/`hint` → okno się zamyka (albo wraca do `back`, gdy wołający był oknem). 4) Dymek:
`save` → `undoToast(done(result, out), out)` (`core.js:500`, „Cofnij” z `out.batch`); `hint` →
nowe `undoLocal(message, fn)` w `core.js` (dymek z „Cofnij” wołającym `opts.undo`, czynność
`undo-local`); `field` → bez dymka, bo nic nie zapisano.

**Klawiatura.** Wejście do pól okien rozpoznaje atrybut `data-choose` (jedna gałąź w `hub.js` zamiast
`merge-find`, `inside-find`, `box-find` w `hub.js:1106-1117`). Enter w polu szukania = pierwszy widoczny
wiersz, strzałki góra/dół przechodzą po wierszach, Escape = jak wyżej. Na palcu pole nie dostaje
fokusu samo (klawiatura zasłoniłaby listę) — to już robi `renderSheet`.

### 2a. Jak to zbudowano (krok 0 i krok 1 na karcie części, 2026-11-26)

Kontrakt wyżej obowiązuje; tu tylko to, co wykonanie doprecyzowało albo zmieniło (kod: `pwa/hub2/choose.js`,
`pwa/hub2/choose-photo.js`, testy `tests/test_hub2_stage4_photo.py`).

- **Dodatkowe eksporty `choose.js`:** `defineChooser(kind, {open(live), input(el)})` — moduł okna rejestruje
  start (np. pobranie listy) i obsługę swojego pola szukania; `chooserRedraw(token)` — przerysowanie okna,
  gdy przyszły dane; `isLive(sheet?)` — czy żądanie jest żywe; `chooserInput(el)` i `chooserKey(event)`
  woła `hub.js`; `makeActions()` daje wspólną czynność `ch-back`. `live` jest eksportowane jako `let`
  (wiązanie modułu, tylko do odczytu poza `choose.js`). `opts.mode` domyślnie `'save'`.
- **Wiersze wyboru mają atrybut `data-chrow`.** Enter w polu `data-choose` = pierwszy widoczny, aktywny
  `data-chrow`; strzałki chodzą po nich, strzałka w górę z pierwszego wraca do pola. Wiersz-etykieta
  z polem pliku (`label[data-chrow]`) ma `tabindex=0`, Enter otwiera wybór pliku.
- **Krzyżyk, tło, przeciągnięcie w dół i Escape** w oknie wyboru otwartym z innego okna odwołują całe
  żądanie i wracają **od razu do okna wołającego** (z wpisanym tekstem), także z kroku 3.2. „Wstecz” cofa
  o jeden krok (3.2 → 3.1 → wołający). Bez okna wołającego krzyżyk zamyka jak zwykle.
- **`undoLocal(message, fn)` jest w `core.js`**, a czynność `undo-local` w `hub.js` obok `undo-batch`
  (`core.js` nie importuje modułów ekranów, więc `choose.js` nie trzyma tej funkcji).
- **Okno 3.1, napisy:** nagłówek podaje wołający (karta części: istniejący `card.photo_src` — „Skąd
  zdjęcie części?”); wiersz kamery „Kamera stołu — {nazwa}” (`choose.photo.cam`), dopisek „ostatnio”
  (`vf.last`), pod spodem `boxes.photo_bench_sub`; czekanie na kamery `vf.looking`, brak kamer jeden
  wyszarzony wiersz z `vf.none`; aparat i plik — `boxes.photo_device*`, `boxes.photo_file*`. Gdy stan
  stanowiska przyjdzie dopiero po otwarciu okna, okno samo zaczyna szukać kamer.
- **Okno 3.2:** kopię huba rozpoznaje nagłówek `X-Hub-Copy: 1` **albo** pole `hub_copy` w pozycjach
  listy. `opts.multiple`: dotknięcie kafla zaznacza (`aria-pressed`), a jedyny przycisk główny okna
  „Użyj zaznaczonych (n)” (`choose.bench.use`) pobiera oryginały i woła `choose({files, via:
  'bench-photo', ref, refs})`. Przy `fetch: false` i `multiple` wynik to `{ref, refs}`.
- **`benchPhoto(purpose, {camera, onShot, prev})`:** `purpose` zostaje (rodzaje ekranu Dodaj); z `camera`
  wizjer otwiera się od razu; z `onShot(file)` wizjer oddaje `File` (`kadr-<kamera>.jpg`) i nic nie wysyła;
  „Anuluj” i nieudane zdjęcie wracają do `prev` (okno 3.1).
- **Wpis zgodności `vf-pick` (P4.1, „zmieniona celowo”) jest dopisany** (krok 2, 2026-11-26): okno wyboru kamery
  otwiera się już tylko z przycisku „Zdjęcie” ekranu Dodaj. Z `viewfinder.js` zniknęły gałęzie wysyłki
  `box`/`part`/`line`; zostały `new` i `shot`.

**Przepis dla kolejnych wołających** (każdy zostawia swoją funkcję zapisu; ta zwraca wynik albo `null`
przy błędzie i **nie** ustawia już `state.sheet` — zamknięcie i powrót robi `choose`):

```js
import {openChooser} from './choose.js';
// pudełko (boxes.js): saveBoxPhoto(boxId, file) bez `back` i bez `state.sheet = …`, z `return out;`
'box-photo-src': (v) => { const id = Number(v); openChooser('photo', {title: t('boxes.photo_src'), onPick: async ({files}) => (await saveBoxPhoto(id, files[0])) || null}); },
// linia zamówienia (add.js): linePhoto(pid, file) zwraca `out`, bez linii o 'line-photo-src'
'line-photo-src': (v) => { const pid = Number(v); openChooser('photo', {title: t('add.line_photo'), onPick: async ({files}) => (await linePhoto(pid, files[0])) || null}); },
// rzecz z kolejki (thing.js): okno wołającego (rzecz albo prop-edit) staje się `back` samo
'thing-shot-add': () => {
  const iid = state.sheet.iid;
  openChooser('photo', {title: t('thing.shot_src'), multiple: true, onPick: async ({files}) => {
    const sent = await sendPhotos(files, iid); // kolejka wysyłania zostaje
    if (sent.length) toast(t('thing.shot_added', {n: sent.length}));
    await reload();
    return sent;
  }});
},
// ręczne dodawanie (add.js photosBlock): jeden cichy przycisk zamiast dwóch pól plików
'manual-photo-add': () => {
  readForm();
  openChooser('photo', {mode: 'field', multiple: true, title: t('manual.step.photos'), onPick: ({files}) => {
    for (const f of files) manual.photos.push({file: f, url: URL.createObjectURL(f)});
    return true;
  }});
},
// okładka projektu (projwork.js): uploads['cover-upload'] zwraca `out` (albo null) i nie zamyka okna
'cover-photo': () => { openChooser('photo', {title: t('cover.title'), onPick: async ({files}) => (await uploads['cover-upload'](files[0])) || null}); },
// (przycisk w oknie `cover` zostaje jedynym głównym przyciskiem tego okna: `data-act="cover-photo"`;
//  `cover-upload` zwraca `out` albo null i nie zamyka okna — `choose` wraca do `cover`)
// zdjęcie projektu: sam numer; onPick otwiera dzisiejsze okno, `choose` je zostawia
'pw-photo-add': () => {
  const pid = pj.current.id;
  openChooser('bench', {title: t('pw.photo_add'), fetch: false, onPick: ({ref}) => { state.sheet = {kind: 'pw-photo-to', pid, ref}; return true; }});
},
```

**Poprawki przepisu po wykonaniu kroku 2 (2026-11-26):**
- `thing-shot-add` woła jeszcze `hooks.keepTyped?.()` przed `openChooser` (jak przed zmianą), żeby wpisana notatka
  przeżyła; okno wołające (rzecz albo `prop-edit`) wraca samo jako `back`, więc `sheetOf(iid)` i `OWN_SHEETS` znikają.
- Przy `multiple: true` dotknięcie zdjęcia stołu tylko zaznacza; wybiera jedyny przycisk główny „Użyj zaznaczonych (n)”
  (rzecz z kolejki, ręczne dodawanie). Zdjęcie z dysku i z aparatu oddaje wszystkie wybrane pliki od razu.
- Ręczne dodawanie: `manual-photo-add` zwraca `false` (nie zamyka okna ani nie przerysowuje przed wyborem); pola
  formularza przeżywają przez `readForm()` przed otwarciem. Teksty `manual.photo_camera` i `manual.photo_files` zniknęły
  z `i18n` (wpisy „usunięta celowo”); `tests/test_hub2_ui.py` zna teraz taki rodzaj usunięcia tekstu.
- `saveBoxPhoto` i `linePhoto` zwracają `out` albo `null`; wcześniej zamykały okno same.
- Nowy test: `tests/test_hub2_stage4_photo_sites.py` (sześć miejsc, komputer i telefon).

Po każdym przełączeniu: znika okno `*-photo-src` wołającego i jego czynności `*-bench`/`*-device`/`*-pcam`
(wpisy „usunięta celowo” w `docs/zgodnosc-hub2-celowe.json`), a w testach `hub.state.sheet?.kind ===
'choose-photo'` zamiast nazwy starego okna. Sprawdzian: `tests/test_hub2_stage4_photo.py` — funkcja
`_bench(page)` podstawia stanowisko i kamerę, `_posts(seen, …)` zbiera wysłane pliki.

### 2b. Jak zbudowano wyszukiwarkę części (krok 2, 2026-11-26)

Kod: `pwa/hub2/choose-part.js`, testy `tests/test_hub2_stage4_part.py`. Okno 3.3 jest zrobione jak w projekcie;
tu tylko to, co wykonanie doprecyzowało albo zmieniło.

- **Jedna funkcja szukania `matchParts(q, {exclude, min})`** (eksport `choose-part.js`): słowa w `state.hay`,
  `#123` albo sama liczba = ta część pierwsza, `P412` = numer torebki, krótsze nazwy wyżej. `min` to najmniej znaków
  (domyślnie 2); ręczne dodawanie (`add.js` `localHits`) woła ją z `min: 1`, żeby jego dotychczasowe zachowanie
  przy jednym znaku się nie zmieniło, i bierze pierwszych pięć.
- **Opcje okna:** `{title, note, actionLabel, exclude, initial, rowState, extra, foot, q, max, onPick}`.
  `initial()` oddaje wiersze albo `{head, rows}` (nagłówek nad listą, np. „Podobne w magazynie”);
  `extra` to tablica `{label, tip}` — cichych przycisków nad listą (wybranie daje `{part: null, extra: indeks}`);
  `foot` to gotowy kod HTML pod listą (strona pudełka daje tu link „Otwórz {kod}”); `q` to tekst na start (scalanie
  przywraca go po „Wstecz” z potwierdzenia). `onPick` dostaje `{part, q, extra?}`.
- **Osadzenie w oknie wołającego:** `embedChooser('part', …)` + `partFinder()` (pole, lista, stopka) w szablonie
  okna. `chooserKey` w `choose.js` odpowiada na Enter i strzałki także dla osadzonego wyszukiwania (wcześniej tylko
  dla okien `choose-*`). Okno `inside-add` trzeba otwierać czynnością `inside-add` (ona zakłada osadzone żądanie);
  ustawienie samego `state.sheet = {kind: 'inside-add'}` pokaże okno bez wyszukiwarki.
- **Okno wołające, które „zastępuje” okno wyboru:** `merge-open` i `pl-link` ustawiają `state.sheet = null` przed
  `openChooser`, bo stare okna zastępowały okno potwierdzenia scalania / menu linii (a nie otwierały się nad nimi):
  Escape ma je zamknąć, nie wracać do poprzedniego okna.
- **Wiersz to przycisk wyboru + osobny znaczek `#id`** — przycisk nie może zawierać przycisku. Nazwa w wierszu
  **nie jest linkiem do karty** (cały wiersz wybiera). Znaczek `#id` jest zwykłym linkiem do karty części
  (zamyka okno wyboru): podgląd nie może otworzyć się nad oknem (zasada P3.4), a martwy przycisk byłby błędem.
- **Projekt, „Wskaż część”:** pusta lista pokazuje dostępne części i kandydatów (do trzydziestu; reszta po wpisaniu),
  nie całą listę 400 pozycji jak stare okno. „Odepnij część” (`proj.unlink`) to cichy przycisk `extra`.
- **Teksty:** zostają dotychczasowe `boxes.find_*`, `inside.find_hint`, `card.merge_*`, `proj.link_*`; nowe tylko
  `choose.part.title`, `choose.part.search`, `choose.part.pick`.
- **Wpisy zgodności P4.3** są w `docs/zgodnosc-hub2-celowe.json` (cztery okna i pięć czynności usunięte celowo,
  pięć czynności zmienionych).
- `projboard.js` nie ma drugiej kopii przepływu „Wskaż część” (sprawdzone grepem) — nic tam nie zmieniono.

### 2c. Jak zbudowano okno kategorii (krok 3, 2026-11-26)

Kod: `pwa/hub2/choose-cat.js`, testy `tests/test_hub2_stage4_cat.py`. Okno 3.4 jest zrobione jak w projekcie;
tu tylko to, co wykonanie doprecyzowało albo zmieniło.

- **Opcje okna:** `{mode, title, note, current, section, assistant, allowNew, proposed, onPick}`. `current` to id
  kategorii z ✓ (puste = zaznaczony wiersz „Niech asystent zaproponuje”); `section` to dział wołającego (id albo
  puste = „Wszystko”); `proposed` to napis asystenta. Wynik: `{id, path, label}` albo `{assistant: true}`; dla
  proponowanej kategorii, której jeszcze nie ma, `{id: null, path, label}` z samym napisem (serwer założy ją przy
  zatwierdzeniu), dla istniejącej — zwykły wynik.
- **Eksporty pomocnicze:** `catField({value, label, pick, v, none, fresh})` (ukryte `category` + nazwa + cichy
  „Zmień”), `catPath`, `catLabel` („Dział → Nazwa” przy 2+ działach — to samo, co wysyłał formularz propozycji),
  `catByText` (napis propozycji → kategoria: po etykiecie, a bez flagi „nowa” także po samej nazwie).
- **Działy istnieją od początku (Części, Narzędzia, Modele…)**, więc żetony widać prawie zawsze; domyślny żeton to
  dział części (karta, ręczne dodawanie) albo dział bieżącej kategorii. **Szukanie przeszukuje wszystkie działy** i na
  czas wpisywania chowa żetony (żeton, który nic nie robi, byłby martwym przyciskiem).
- **Enter w polu szukania wybiera pierwszą kategorię z listy.** Tylko wiersze listy mają `data-chrow`; wiersze
  „Proponowana”, „Niech asystent…” i „Nowa kategoria…” są zwykłymi przyciskami nad listą (Tab je osiąga), żeby Enter
  nie wybierał asystenta zamiast kategorii.
- **„Nowa kategoria…”** zastępuje własny wiersz małym formularzem (nazwa — domyślnie wpisany tekst szukania,
  „W kategorii”, a przy 2+ działach i braku rodzica „Dział”). Zmiana rodzica przerysowuje formularz (dział pasuje
  tylko do kategorii głównej) i zachowuje wpisaną nazwę. „Dodaj i wybierz” woła `POST /api/settings/categories`,
  odświeża migawkę i tylko gdy wybrany dział różni się od tego, który kategoria dostała, `PUT
  /api/hub/categories/{id}/section`; potem od razu `choose(wynik)`. To jedyny przycisk główny okna i tylko przy
  otwartym formularzu. Pole nazwy jest daną (bez `data-nodirty`), więc zamknięcie okna z wpisaną nazwą pyta o
  odrzucenie; pole szukania nigdy.
- **Pole formularza (`field`):** wołający trzyma wybraną wartość w swoim stanie i wraca do okna z nią (`fields` i
  `inside-promote`: `sheet.cat`; propozycja: `sheet.draft.category` = `label`; ręczne dodawanie:
  `manual.fields.category`, razem z działem jak przy dawnej liście). Ukryte pole `category` nie liczy się do
  „niezapisanych zmian” (tak jak `location` w `boxField`), więc sam wybór kategorii nie wywołuje pytania o
  odrzucenie.
- **Karta (`save`):** zapis jak dawny `cat-set`; „Cofnij” z `batch` odpowiedzi `POST /api/warsztat/parts/{id}`
  (serwer go zwraca — zmiany na serwerze nie były potrzebne). Podpowiedź „sprawdź, czy część nie powinna iść do
  innego pudełka” (gdy asystent nie działa) jest doklejona do tego samego dymka, żeby drugi dymek nie zabrał „Cofnij”.
  „Edytuj pola” z pustą kategorią części nie wysyła już pierwszej kategorii z listy (dawny `<select>` robił to po
  cichu); wysyła `category` tylko przy wyborze.
- **„Zrób z tego część”:** przycisk „Dodaj kartę” zostaje włączony; bez kategorii formularz pokazuje dymek „Wybierz
  kategorię” i nic nie wysyła (ukryte pole nie ma `required`).
- **Zgodność:** wpisy P4.4 w `docs/zgodnosc-hub2-celowe.json` (okno `part-cat`, czynność `cat-set`, zmiana
  `card-cat-pick`, formularze `fields`, `prop-edit`, `inside-promote`, teksty `add.category_other(_ph)`).
  Napisy „Dodaj i wybierz” / „Dodano kategorię” zamiast „Załóż” — słowa „załóż”/„create” są zakazane w słowniku
  hubu (`test_p32_*`).

### 2d. Jak zbudowano okno miejsca (krok 4, 2026-11-26)

Kod: `pwa/hub2/choose-place.js` (okno), `pwa/hub2/boxwizard.js` (`then.back`, `wizardBack`), testy
`tests/test_hub2_stage4_place.py`. Okno 3.5 jest zrobione jak w projekcie; tu tylko to, co wykonanie
doprecyzowało albo zmieniło. Karty „Do dodania” i Odzysku (krok 5) **nie** są przerobione.

- **Opcje okna:** `{mode, title, note, suggest, current, none, wholeBox, skip, extra, doneButton, sel, onPick, done,
  undo}`. `suggest` to tablica albo funkcja (karta liczy ją przy każdym rysowaniu, bo plan asystenta przychodzi
  później). Wpis: `{kind, box?, cell?, code?, mark?, name?, why?}` — pudełko, przegródka albo sam kod. `current`
  (`{box, cell}` albo `{code}`) rysuje się jako wiersz „wybrane”. `sel` = pudełko rozwinięte na starcie. Wynik:
  `{box, cell, code, created}`, a dla wiersza „bez pudełka” `box: null`; cel zapisu to `cell ?? box`.
- **Odstępstwo: `extra` to `{label, icon?, note?}`, a nie `{act, v}`.** Wybór daje `{box: null, …, extra: indeks}`
  do `onPick` wołającego (jak w `choose-part`). Czynność wołającego wywołana wprost czytałaby `state.sheet.iid`
  (a na ekranie jest okno miejsca) i nie zamknęłaby żądania. Rzecz z kolejki: `extra[0]` = pierwsza wolna
  przegródka odzysku (zapis), `extra[1]` = „Przegródka odzysku…” (otwiera dzisiejsze okno wpisania).
- **Odstępstwo: wiersz `none: 'loose'` ma napis „Wyjmij z pudełka” (`card.place_menu.unbox`)**, nie „Luzem” —
  słownik hubu (P3.2, `test_p32_*`) zabrania „luzem” / „loose”.
- **Odstępstwo: „known” na karcie części.** Serwer odmawia włożenia części tam, gdzie już leży
  (`warsztat_edit.assign_box`), także przy przenoszeniu. Wiersz, który zawsze kończy się błędem, byłby martwy,
  więc `partSuggest` daje „Tu już leży” tylko dla przegródki: wiersz to jej pudełko z tą przegródką zaznaczoną
  (`mark`, w małym pudełku i w rozwiniętej siatce), dotknięcie rozwija siatkę. Znane pudełko bez przegródek
  jest pominięte. W „Do dodania” i Odzysku (krok 5) znane miejsce jest zwykłym celem (serwer scala), więc tam
  podaje się `cell`, nie `mark`.
- **Siatka rysuje się pod wierszem, który dotknięto** (wiersz „proponowane” albo wiersz listy; `live.selAt`), a nie
  zawsze pod pierwszym wystąpieniem pudełka. Drugie dotknięcie zwija. Pierwsza wolna przegródka ma ramkę
  (`.bcell.first`) tylko wtedy, gdy nic innego nie jest zaznaczone (`.on`).
- **Wiersz „new”**: „Nowe pudełko” (`boxes.new_title`) i żeton z nazwą; otwiera kreator z tą nazwą. Cichy
  „Dodaj pudełko” przy szukaniu podaje kreatorowi wpisany tekst szukania jako nazwę.
- **Kreator (P4.6):** `openWizard({name, then: {done, back}})`; z `then.back` krok „rozmiar” ma `backBtn('wiz-leave')`,
  a Anuluj, krzyżyk, tło i Escape idą przez `closeTop` → `wizardBack()` (`hub.js`) i wracają do okna miejsca z
  zachowanym tekstem szukania. `done(id)`: pudełko z przegródkami — okno z rozwiniętą siatką; bez przegródek
  — od razu `choose({…, created: true})`. „Zmień układ…” w rozwiniętej siatce to `ch-place-layout` (kreator
  z `box`, powrót do okna). Krok „choose”, `wiz-choose`, `box-wizard-rec` i import `recovery.js` zniknęły.
- **Karta części:** `put-suggested` → `put-box` z `data-v` (pudełko propozycji); `part-move-suggested` →
  `move-box` z `data-v="skąd:dokąd"`. Oba idą przez `openPlace(opts)`: pudełko z `sel` bez przegródek jest
  wybierane od razu (jeden dotyk jak dawniej), z przegródkami — rozwinięte.
- **Okna, które dawniej zastępowały okno wołającego** (`inside-out`, `place-other`, pytanie o pudełko torebki po
  „Inne…”) ustawiają `state.sheet = null` przed `openChooser`. Ich zapis zamyka okno wołającego, a `choose`
  wróciłby do niego po sukcesie (`back`).
- **Zmiana planu (`sort-replan`) nie ma „Cofnij”.** Poprzednia propozycja to pudełko, nazwa nowego pudełka albo
  brak; `POST /api/hub/placements` przywraca tylko pudełko i zmienia powód na „zmienione ręcznie”, a nazwy nie
  przywróci żadne pojedyncze wywołanie.
- **„Cofnij”:** `save` — dymek wołającego z `batch` (karta, przeniesienie, „Przypisz pudełko”, pudełko do pudełka,
  wyjęcie z rzeczy, Odzysk „Odłóż” i „kilka naraz”, sztuka z odzysku w Dodaj); `hint` — `undoLocal` w rzeczy
  z kolejki (poprzednia wskazówka) i w Odzysku „Inne pudełko” (poprzedni wybór na stronie); mosty „Inne…” w
  Dodaj (`item-box-other`, `prop-line-other`) mają dziś dawny dymek bez „Cofnij” — to krok 5.
- **Tryb sortowania i pudełko do pudełka mają `wholeBox`:** pudełko z przegródkami to teraz dwa dotknięcia
  (rozwiń, „Całe pudełko”), wcześniej jedno. Zmiana planu też ma `wholeBox`.
- **Przycisk „Dodaj przegródkę” strony pudełka na drugim poziomie** woła kreator z rodzicem (dawniej `box-new`
  z samą nazwą). Pudełko 1×1 nie ma przegródek; większy układ na trzecim poziomie ocenia serwer.
- **Zostało dla kroku 5 (nie ruszone):** `itemBoxLine`, `orderLine`, `chosenPlace`, `currentCard`, `prop-box`
  i `prop-line-box` (**z zakładaniem pudełka po nazwie po drugim dotknięciu** — `POST /api/warsztat/boxes`),
  `rec-cell`, `rec-choice`, okno `add-place`, `place-to` i formularz `add-place-new` (`new_name`),
  `boxMini`, `rootBox`. Ze starego okna wyboru nie zostało nic; `cellGrid` i `cell-layout` żyją dalej tylko
  dla okna `sort-cell` (poza zakresem).

**Eksporty dla kroku 5** (`choose-place.js`): `PLACE_ACTS` (nazwy czynności okna), `SUGGEST_ORDER`,
`normSuggest(s)`, `orderSuggest(list, skip)` (kolejność known → chosen → last → assistant → new, każde miejsce
raz), `suggestRow(s, {pick, cell, v})` (mały `boxMini`, nazwa, plakietka, powód; `data-kind` na wierszu),
`partSuggest(partId, {except})`, `placeOf(id)`, `placeResult(id, created)`, `openPlace(opts)`.

**Przepis na `placeSummary(key, opts)` (krok 5):**

```js
import {orderSuggest, suggestRow, placeResult} from './choose-place.js';
const cards = new Map(); // 'item:12' → opts karty (jak placeMenus)
export function placeSummary(key, opts) {
  cards.set(key, opts);
  const first = orderSuggest(opts.suggest)[0];
  return first ? suggestRow(first, {pick: 'ch-inline-pick', cell: 'ch-inline-pick', v: key})
    + `<button class="btn" data-act="ch-inline-other" data-v="${key}">…</button>` : '…';
}
// 'ch-inline-pick': (v, el) => { const o = cards.get(v); const s = orderSuggest(o.suggest)[0];
//   const id = Number(el.dataset.cell || s.cell || s.box); … o.onPick(placeResult(id)) w trybie hint + undoLocal }
//   (wiersz 'new' → openWizard jak newBox w choose-place.js)
// 'ch-inline-other': (v) => openChooser('place', {...cards.get(v), mode: 'hint'})
```

Ten sam `suggestRow` rysuje wiersz „Proponowane” okna, więc karta i okno wyglądają tak samo. Znane miejsce w
Dodaj/Odzysku podawać jako `{kind: 'known', cell}` (cel), nie `mark`.

### 2e. Jak zbudowano karty miejsca (krok 5, 2026-11-26)

Kod: `pwa/hub2/choose-place.js` (`placeSummary`, `inlinePick`, `placeFirst`, `destinationSuggest`, czynności
`ch-inline-pick` i `ch-inline-other`), `add.js` (`itemPlaceOpts`, `linePlaceOpts`, `itemPlace`, `orderLine`,
`place-open`), `recovery.js` (`placeOpts`, `currentCard`, `rec-place`, `putAway`), `card.js` (`suggestion`),
`boxes.js` (`sort-pick`), testy `tests/test_hub2_stage4_cards.py`. Przepis z 2d jest zrobiony; tu tylko to, co
wykonanie doprecyzowało albo zmieniło.

- **Karta pokazuje wybrane miejsce, a gdy go nie ma — pierwszą propozycję** (`placeFirst`). W oknie wybrane
  (`current`) stoi po „znanym”, ale na karcie po wyborze ma być widać plakietkę „wybrane”, więc karta bierze
  `current` przed listą. Wiersz wybranego miejsca nie ma „Tu” (wybrałoby to samo — martwy przycisk), a dotknięcie
  samego wiersza otwiera okno (zmiana miejsca). Przegródki małego pudełka zawsze wybierają.
- **„Tu” wybiera dokładnie to, co pokazuje wiersz**: przegródkę, gdy wiersz ją ma; samo pudełko, gdy nie ma (tak
  jak dawne „Włóż do KOD” w Dodaj — ten sam zapis). Wyjątek w trybie `save` (karta części): pudełko z przegródkami
  bez wskazanej rozwija się w oknie, jak wiersz okna. W Odzysku wybór pudełka z przegródkami bez wskazanej jest
  wskazówką, a „Włóż do …” otwiera wtedy okno z rozwiniętą siatką (dawne `askCell`, owner 2026-11-21).
- **Wiersz `new` na karcie** otwiera kreator wprost (bez okna pod spodem). Po zapisie: pudełko z przegródkami —
  okno miejsca z rozwiniętą siatką; bez przegródek — od razu wybór (`created: true`). Anuluj w kreatorze wraca
  do ekranu (karta).
- **Odstępstwo: nowy rodzaj propozycji `similar`** („pudełka z częściami tej samej kategorii”, opcje serwera
  `kind: 'similar'` w Odzysku), bez plakietki, za `new`: `SUGGEST_ORDER = known, chosen, last, assistant, new,
  similar`. Nie są to słowa asystenta, więc plakietka „Propozycja asystenta” byłaby nieprawdą. Do tego
  `late: true` dla „nowego pudełka na kategorię” bez słowa asystenta — idzie na sam koniec, jak u serwera
  (`destinationSuggest`).
- **„Cofnij” wskazówki:** Dodaj — `onPick` zwraca poprzednią wskazówkę (i stan „bez pudełka”), `undo` zapisuje ją
  z powrotem tym samym żądaniem (`POST …/location`, `PATCH {location}`); Odzysk — poprzedni wybór na stronie.
  Dymek wskazówki w Dodaj mówi „Po zatwierdzeniu trafi do KOD” (dawny dymek `guarded`, teraz z „Cofnij”).
- **`prop-box` i `prop-line-box` zostały** jako czynności „Tu” danej karty (tabela 3.5, wpis zgodności P4.6):
  liczą opcje karty same i idą przez `inlinePick`; nazwa „nowego” pudełka otwiera kreator, nic nie jest
  zakładane po nazwie. Na ekranie rysowane jest `ch-inline-pick`.
- **Sztuka z odzysku w Dodaj (`place-open`):** okno `add-place` zniknęło; `place-open` pobiera `destinations` i
  otwiera okno miejsca (`save`, `placeLot`). W hub2 nic nie rysuje tej czynności (było tak już przed krokiem 5,
  także w starym interfejsie jest tylko w tabeli czynności) — zostaje, bo jest w spisie zgodności.
- **Karta części:** blok propozycji to `placeSummary('part:ID')` z `partSuggest` (znane miejsca pierwsze, więc
  karta może pokazać „Tu już leży”, a propozycja asystenta jest w oknie). Nowe pudełko dla mniej części niż
  minimum (ADR-038 pkt 8) nie jest proponowane — karta mówi to zdaniem i ma tylko „Inne…”.
- **Tryb sortowania (decyzja koordynatora):** `sort-pick` ma `cells: false` — jedno dotknięcie wybiera pudełko,
  także z przegródkami (bez siatki i bez „Całe pudełko”); przegródkę wskazuje potem `sort-cell` przy części.
  Pudełko do pudełka zostaje przy rozwijaniu i „Całe pudełko”.
- **Tylko kreator zakłada pudełka:** test statyczny (`test_stage4_cards_only_the_wizard_creates_boxes`) — w
  `pwa/hub2/` nie ma `POST /api/warsztat/boxes` (zakładanie po nazwie), `POST /api/hub/boxes/layout` jest tylko
  w `boxwizard.js`, nic nie wysyła `new_name`. Poza tym pudełka odzysku (P1, P2…) zmienia ustawienie
  `PUT /api/settings/recovery-boxes` (Odzysk „Dodaj pudełko odzysku”, Ustawienia) — to inna rzecz (liczba
  przegródek tymczasowych) i zostaje.
- **Znane z testów (nie z kroku 5):** w Chromium z emulacją telefonu przyklejony pasek przycisków karty Odzysku
  (`.actbar`, `position: fixed`) liczy się od wyższego okna niż `innerHeight` i przykrywa kartę; tak samo przed
  krokiem 5. Testy wciskają wtedy przycisk wprost (`_ctap`). Do sprawdzenia na prawdziwym telefonie.

## 3. Okna

### 3.1 Skąd zdjęcie (`choose-photo`, P4.1)

Od góry: `backBtn` (gdy wołano z okna), nagłówek `opts.title` („Zdjęcie części”, „Zdjęcie pudełka”…),
potem lista `.picks` bez przycisku głównego:

1. **Kamera stołu — {nazwa kamery}**, po jednym wierszu na kamerę, z miniaturą; ostatnio użyta
   pierwsza z dopiskiem „ostatnio”. Wiersze są tylko, gdy stanowisko ma moduł kamery
   (`state.status.modules`); do czasu odpowiedzi `/api/kadr/cameras` (do 4 s) jeden wiersz
   „Szukam kamer…”, kamera niepodłączona — wiersz wyszarzony z powodem. Dotknięcie otwiera wizjer od
   razu (bez dzisiejszego okna `vf-pick`), `via: 'bench-live'`.
2. **Ze zdjęć stołu** — „Zdjęcia zrobione wcześniej (Z…)”; też tylko ze stanowiskiem, działa także przy
   wyłączonym stanowisku (kopia huba). Otwiera 3.2.
3. **Aparat tego urządzenia** — `openPhoneCamera` przy włączonym aparacie precyzyjnym, inaczej
   `<input type=file capture=environment>`; `via: 'device'`.
4. **Plik z dysku** — `<input type=file accept=image/*>` (z `multiple`, gdy `opts.multiple`); obsługa
   wspólna `uploads['ch-photo-file']`; `via: 'file'`.

Kolejność jest stała (rozdz. 7). Komputer i telefon wyglądają tak samo; na telefonie wiersze mają 44 px.
Błąd wysyłki zostawia okno otwarte (dymek z powodem). Klucze: istniejące `boxes.photo_*` dla napisów,
które już są, nowe pod `choose.photo.*`.

Każde źródło kończy się tak samo: `choose({files, via})` → `opts.onPick` → **dzisiejsza funkcja zapisu
wołającego**. `benchPhoto` dostaje drugi argument `{camera, onShot, prev}` i zamiast wysyłać sam
(`viewfinder.js:322-347`) oddaje `File` do `onShot`; rodzaje `new` i `shot` z ekranu Dodaj zostają.

| Wołający | Dziś (znika) | Po zmianie (`onPick`) |
|---|---|---|
| Karta części `card.js:492`, `:509` | okno `part-photo-src`, czynności `part-photo-bench`, `part-photo-device` | `part-photo-src` otwiera `choose-photo`; `uploads['part-photo']` (`card.js:1059`) |
| Pudełko `boxes.js:389`, `:415`, `:1047` | okno `box-photo-src`, `box-photo-bench`, `box-photo-device` | `box-photo-src` otwiera; `saveBoxPhoto` (`boxes.js:1133`) |
| Linia zamówienia `add.js:390` | okno `line-photo-src`, `line-photo-bench`, `line-photo-device` | `line-photo-src` otwiera; `linePhoto` (`add.js:1156`) |
| Rzecz z kolejki `thing.js:108` | okno `thing-shot-src`, `thing-shot-bench`, `thing-shot-pcam`, `thing-shot-back` | `thing-shot-add` otwiera z `multiple`; `sendPhotos` jak `thing.js:434` (kolejka wysyłania zostaje) |
| Ręczne dodawanie `add.js:925-933` | dwa przyciski z polami plików | jeden „Dodaj zdjęcie…” z `multiple`, `mode: 'field'`; `manual.photos.push` |
| Okładka projektu `projwork.js:233` | przycisk z polem pliku | „Zdjęcie…” otwiera z `back` = okno `cover`; `uploads['cover-upload']` (`projwork.js:504`) |

### 3.2 Zdjęcia stołu (`choose-bench`, P4.2)

Od góry: `backBtn` (do 3.1 albo do okna wołającego), nagłówek „Zdjęcia stołu”, pole szukania
(`data-nodirty data-choose`, podpowiedź „Z14, notatka…”), siatka miniatur — najnowsze pierwsze, 3 kolumny
na 390 px, 6 na komputerze, po 60 na raz i „Pokaż więcej”. Kafel: miniatura
`/api/hub/modules/camera/call/photos/thumbs/Z14.jpg`, numer, data, pierwsza linia notatki. Lista:
`GET …/call/photos` (zdjęcia w koszu pominięte). Wpisanie dokładnego „Z14” stawia to zdjęcie na
pierwszym miejscu; Enter je wybiera. Bez przycisku głównego.

Stany: ładowanie (`loading()`); pusto („Na stanowisku nie ma jeszcze zdjęć”); stanowisko wyłączone —
lista z kopii huba i zdanie „Stanowisko wyłączone — zdjęcia z kopii huba” (odpowiedź ma nagłówek
`X-Hub-Copy: 1`); błąd — powód z serwera i „Spróbuj ponownie”.

Wybór: kafel dostaje kręciołek, strona pobiera **czysty oryginał**
`GET /api/hub/modules/camera/call/photos/Z14.jpg?raw=1` (bez siatki, znaczników i numeru), robi z niego
`new File([blob], 'Z14.jpg', {type: 'image/jpeg'})` i woła `choose({files: [file], via: 'bench-photo',
ref: 'Z14'})`. Dalej działa ta sama funkcja zapisu co przy pliku z dysku. Przy `opts.fetch === false`
okno oddaje sam numer (`{ref}`) — tylko dla zdjęć projektu, bo serwer projektu przechowuje numer, nie
plik (ADR-032). Klucze `choose.bench.*`.

Wołający: wszyscy z 3.1 (przez wiersz 2) oraz zdjęcie projektu: `pw-photo-add` (`projwork.js:200`,
`:434`) otwiera `choose-bench` z `fetch: false`, a `onPick` otwiera dzisiejsze okno `pw-photo-to`
z `ref` (`projwork.js:262` już chowa wtedy pole „Z14”). Opcjonalnie (krok 6): w bibliotece
`cam-photos.js:170` pozycja „Do części…” otwiera 3.3 i wysyła oryginał tą samą drogą.

### 3.3 Wskaż część (`choose-part`, P4.3)

Od góry: `backBtn` (gdy trzeba), nagłówek wołającego, zdanie `note`, pole szukania, wiersze wołającego
(`opts.extra`, np. „Odłącz od części” w projekcie), wyniki. Opcje dodatkowe:

```js
// part: {actionLabel, exclude: [ids], initial: () => rows, rowState: (row) => ({disabled, note})?, max: 8}
```

Wynik szukania to jedna funkcja `matchParts(q, {exclude})` (słowa w `state.hay`, `#123` = ta część
na początku, `P412` = numer torebki, krótsze nazwy wyżej). Od dwóch znaków; przy pustym polu —
`initial()` albo podpowiedź. Wiersz: miniatura, nazwa, `#id`, P, ilość, kod pudełka; cały wiersz jest
przyciskiem wyboru z napisem `actionLabel` z prawej („Włóż tutaj”, „To ta sama”, „Wybierz”), obok ikona
podglądu (`peekBtn`). Wiersz z `rowState().disabled` ma zamiast napisu notatkę („Już tu leży”). Ponad 8
wyników: „i N więcej — zawęź”. Szukanie odświeża tylko listę (pole nie traci fokusu). Bez przycisku
głównego. Klucze: istniejące `boxes.find_*`, nowe `choose.part.*`.

| Wołający | Dziś (znika) | Po zmianie |
|---|---|---|
| Pudełko `boxes.js:287`, `:429` | okno `box-find`, `findHits`, `onBoxFind`, `box-put` | `box-find-open` otwiera; `mode: 'save'`, `onPick` = `putFound` (`boxes.js:484`, ma już „Cofnij”) |
| Zawartość rzeczy `inside.js:49` | `finderHits`, `onInsideFind`, `finderBlock`, `inside-pick` | okno `inside-add` zostaje (ma też formularz linii) i osadza `embedChooser('part')`; `onPick` = dzisiejsze `inside-pick` |
| „Zamontuj w…” (karta) | okno `inside-into`, `inside-into-pick` | `inside-into` otwiera `choose-part`; `onPick` = dzisiejsze `inside-into-pick` |
| Scalanie `card.js:323` | okno `merge-part`, `mergeHits`, `onMergeFind`, `merge-pick` | `merge-open` otwiera; `initial = lookalikes`; `onPick` otwiera `merge-confirm` (jego `backBtn('merge-open')` wraca do wyszukiwarki) |
| Pozycja projektu `projects.js:240` | okno `pl-link`, `partPickRows`, `pl-link-to` | `pl-link` otwiera; `initial` = dostępne i kandydaci; `extra` = „Odłącz”; `onPick` = dzisiejszy zapis z `pl-link-to` |

### 3.4 Kategoria (`choose-cat`, P4.4)

Od góry: `backBtn` (gdy trzeba), „Kategoria”, zdanie (nazwa części), wiersz **proponowane** (gdy jest:
kategoria asystenta z propozycji, z plakietką „Asystent” i dopiskiem „nowa”, gdy jej jeszcze nie ma),
pole szukania, żetony działów (ADR-044; tylko przy dwóch lub więcej działach, domyślnie dział wołającego),
wiersze standardowe — „Niech asystent zaproponuje” (`opts.assistant`) i „Nowa kategoria…”
(`opts.allowNew`) — i lista: ścieżka „Rodzic › Dziecko”, liczba części, ✓ przy bieżącej. Jedno
dotknięcie wybiera. „Nowa kategoria…” rozwija w tym samym oknie mały formularz (nazwa, rodzic); jego
„Załóż” jest jedynym przyciskiem głównym okna, woła istniejące `POST /api/settings/categories`
(a przy wybranym dziale bez rodzica jeszcze `PUT /api/hub/categories/{id}/section`) i od razu wybiera
nową kategorię. Filtrowanie w miejscu jak dziś (`data-filter="pick"`, `hub.js:1086`). Klucze
`choose.cat.*` (istniejące `card.cat_*`, `manual.category_assistant`, `add.category_new` zostają).

| Wołający | Dziś (znika) | `mode`, opcje, `onPick` |
|---|---|---|
| Karta `card.js:541` `categoryRow` | okno `part-cat`, `cat-set` | `save`; zapis jak `cat-set` (`card.js:975`) i `afterCategoryChange`; „Cofnij” z `batch` |
| Edytuj pola `card.js:738` | `<select name=category>`, `fieldsCategoryOptions` | `field`; pole staje się `boxField`-podobnym `catField` (ukryte `category` + nazwa + „Zmień”) |
| Ręczne dodawanie `add.js:976` | `<select>`, `manualCategoryOptions` | `field`, `assistant: true`; `onPick` ustawia `manual.fields.category` (pusto = asystent) |
| Propozycja `add.js:1741` | `propCategoryField` (lista + pole „nowa”) | `field`, `allowNew`, `proposed` = kategoria asystenta; wynik `label` do ukrytego `category`, `category_new` znika |
| „Zrób z tego część” `inside.js:153` | `<select required>` | `field`, bez „asystenta”; domyślnie kategoria rzeczy |

### 3.5 Miejsce (`choose-place`, P4.5 i P4.6)

Opcje dodatkowe okna:

```js
// place: {part?: id, suggest?: [{kind: 'known'|'chosen'|'assistant'|'last'|'new', box: id|null,
//                                 cell: id|null, name?: string, why?: string}],
//         current?: {box, cell}, none?: false|'loose'|'clear'|'top', wholeBox?: bool,
//         skip?: [ids], extra?: [{act, v, label, icon}], doneButton?: string}
```

Od góry (komputer i telefon tak samo, okno przewija się w całości):

1. `backBtn` (gdy wołano z okna), nagłówek wołającego („Gdzie położyć: BC547”), `note`.
2. **Proponowane** — wiersze z `suggest`, zawsze w kolejności `known` („Tu już leży”), `chosen`
   („Wybrane”), `last` („Tak jak ostatnio”), `assistant` („Asystent”), `new` („Nowe pudełko: NAZWA”).
   Znane miejsce stoi przed propozycją asystenta (stała zasada Piotra). Wiersz ma małe pudełko
   (`boxMini`), nazwę i powód. Wiersz `new` otwiera kreator z tą nazwą.
3. Pole szukania (filtr w miejscu) i obok cichy „Nowe pudełko” (ikona plus) — kreator.
4. Wiersze standardowe: „Bez pudełka” (`none`: `loose` — „Luzem”, `clear` — „Bez pudełka”, `top` —
   „Na wierzch”) i `extra` wołającego (np. „Przegródka odzysku P1-07” i „Wpisz przegródkę…” w rzeczy).
5. „Ostatnio” (5 pudełek, `recentBoxes`), potem „Wszystkie”.

Dotknięcie pudełka **bez** przegródek (albo pojemnika na torebki, ADR-043) od razu wybiera. Dotknięcie
pudełka **z** przegródkami rozwija pod tym wierszem, w tym samym oknie, jego siatkę (`cellGrid`
z `boxes.js:922`, przegródki z liczbą części, pierwsza wolna obwiedziona, gdy nic innego nie jest
wskazane) z cichymi „Całe pudełko” (tylko `wholeBox`) i „Zmień układ”. `state.sheet.sel` trzyma
rozwinięte pudełko, więc odświeżenie je zachowuje; wpisany filtr trzyma `live.q`. Na telefonie
rozwinięta siatka przewija się w widok. Przycisku głównego brak; wyjątkiem jest `doneButton` („Gotowe”
po wyborze torebki dla rzeczy, dzisiejsze `pick.bag_done`).

**Nowe pudełko (P4.6).** Zawsze `openWizard({name, parent, then: {done, back}})`. Nowe `then.back`
sprawia, że krok „rozmiar” ma `backBtn`, a Anuluj, krzyżyk i Escape wracają do okna miejsca. Po zapisie
`done(id)` otwiera okno miejsca ponownie z `sel: id` — gdy pudełko ma przegródki, jego siatka jest już
rozwinięta; bez przegródek pudełko jest od razu wybrane (`created: true`). Znikają: okno `box-name`
w trybie zakładania (zostaje do zmiany nazwy), `box-new` (przycisk `boxes.js:433` woła kreator
z `parent`), zakładanie po nazwie w `prop-box`/`prop-line-box` i formularz `add-place-new`. Krok
„choose” kreatora (`wiz-choose`, `box-wizard-rec`) jest w hub2 nieosiągalny i zostaje usunięty.

**Ta sama karta w „Do dodania” i w Odzysku.** Nowa funkcja `placeSummary(key, opts)` w
`choose-place.js` rysuje na karcie pierwszą propozycję tak jak wiersz 2 okna (małe pudełko, nazwa,
plakietka, powód), z dwoma cichymi przyciskami „Tu” i „Inne…”. Opcje karty rejestruje pod kluczem
(`item:12`, `line:7`, `rec:33` — jak `placeMenus`, `add.js:316`), a czynności `ch-inline-pick` (też
dotknięcie przegródki w małym pudełku) i `ch-inline-other` (otwiera okno z tymi samymi `suggest`) są
wspólne. Na obu ekranach wybór ma to samo znaczenie — **`hint`**: w „Do dodania” zapis wskazówki na
serwerze, w Odzysku zapamiętanie wyboru na stronie; stan zmienia dopiero główny przycisk karty
(„Zatwierdź”, „Odłóż do …”). „Cofnij” wskazówki przywraca poprzednią. Żetony innych propozycji Odzysku
(`recovery.js:259`) przechodzą do wiersza 2 okna. Ten sam `placeSummary` zastępuje blok propozycji na
karcie części (`card.js:471`). Plan w trybie sortowania (lista pudełek z liczbami) zostaje bez zmian.

| Wołający (dziś `purpose`) | Miejsce w kodzie | `mode` | `onPick` / uwagi |
|---|---|---|---|
| Karta: włóż (`put`, `put-suggested`) | `card.js:293`, `:303`, `:927`, `:939` | save | `cardBoxChosen` (`card.js:1042`); `known` z innych miejsc części, `assistant` z `planFor` |
| Karta: przenieś (`move`, `part-move-suggested`) | `card.js:301`, `:931`, `:947` | save | jak wyżej z `from`; `none: 'loose'` = `unbox`; `skip: [from]` |
| Tryb sortowania (`sort`) | `boxes.js:814`, `:817`, `:1263` | field | `state.sortBox = id`; `wholeBox` |
| Zmiana planu (`replan`) | `boxes.js:831`, `:965` | hint | `POST /api/hub/placements`; „Cofnij” przywraca poprzednie propozycje |
| Pudełko do pudełka (`boxparent`) | `boxes.js:392`, `:941-947`, `add.js:1316` | save | `setParent`; `none: 'top'`; `wholeBox`; `skip` = ono i potomkowie |
| Zawartość rzeczy: wyjmij (`inside-out`) | `inside.js:194` | save | `takeOut` |
| Ręczne dodawanie (`manual`) | `add.js:875`, `:1623` | field | `manual.box = id`; `assistant` = `suggestedBox` (`add.js:858`), chip `manual-box` znika |
| Propozycja: pole (`propbox`) | `add.js:1519`, `:1740` | field | `draft.location = code` (`propBoxChosen` `add.js:1695` znika) |
| Propozycja: „Inne…” (`itembox`) | `add.js:330`, `:1333` | hint | `POST /api/intake/{id}/location`, potem jak dziś pytanie o pudełko torebki |
| Linia zamówienia (`linebox`) | `add.js:511`, `:1332` | hint | `PATCH /api/proposals/{id}` `{location}` |
| Po zatwierdzeniu (`assign`) | dymek `add.js:1210`, `:1446` | save | `POST /api/warsztat/parts/{id}/box` |
| Sztuka z odzysku w Dodaj (`place`) | okno `add-place` `add.js:1794`, `:1483` | save | okno `add-place` znika: propozycje serwera idą jako `suggest`; `placeLot` |
| Rzecz z kolejki (`thing`) | `thing.js:159`, `:387` | hint | `setBox`; `none: 'clear'`; `extra` = pierwsza wolna przegródka odzysku i „Wpisz…” (`thing.js:392-393`) |
| Odzysk: inne pudełko (`recovery`, `rec-place`) | `recovery.js:324`, `:382`, `:389` | hint | `rec.otherBox`/`rec.cell`; `askCell` i drugie okno znikają |
| Odzysk: kilka naraz (`rec-many`) | `recovery.js:441` | save | `placeMany`; „Cofnij” po zmianie na serwerze (rozdz. 4) |
| Seria (`series`) | `series.js:65`, `:72`, `:151` | field | `ser.box = id`; wiersze serii mają własne „Cofnij” |

Zostają poza oknem: odzysk przy stole (`cam-recovery.js`, wpisywane „P1-01”, szybkie z klawiatury),
miejsce sztuki (`units.js:200`, wybór tylko spośród miejsc tej części) i okno przegródki w trybie
sortowania `sort-cell` (`boxes.js:1022`, pudełko jest już wybrane; rysuje tę samą `cellGrid`).
Klucze: istniejące `pick.*`, `boxf.*`, `add.box.*`, nowe `choose.place.*`.

## 4. Zmiany na serwerze

**Czysty oryginał zdjęcia stołu — bez nowego adresu.** `GET /api/hub/modules/camera/call/photos/Z14.jpg`
bez parametrów zwraca zdjęcie z dorysowaną siatką, znacznikami i numerem (`photo_render.photo`), ale
`?raw=1` jest już dostępne dla strony i oddaje oryginał bajt w bajt: przy włączonym stanowisku
`camera_drawn_photo` (`web.py:2581`) przepuszcza `raw=1` prosto do stanowiska, przy wyłączonym
`offline_answer` (`camera_photos.py:266`) oddaje plik z kopii huba (nagłówek `X-Hub-Copy: 1`). Błędy:
404 `{"error": "no such photo"}` (brak w kopii albo skasowane), 502 „Stanowisko nie odpowiada”. Oba
przypadki są już w testach (`tests/test_camera_photos.py:129`, `:266`). Oryginał 4K mieści się w limicie
`MAX_PHOTO_BYTES` = 25 MB (`web.py:79`). Przypinanie po numerze po stronie serwera odrzuciłem
(rozdz. 7), więc **nowego adresu nie ma**.

**Jedyna zmiana: numer operacji w trzech odpowiedziach** (dopisane pole, nic nie znika), żeby „Cofnij”
działało w Odzysku i przy przenoszeniu pudełka:

| Adres | Dziś zwraca | Dopisać |
|---|---|---|
| `POST /api/recovery/lots/{lot_id}/place` (`web.py:1648`) | `{part_id, box_id, box, merged}` | `"batch": current_batch()` |
| `POST /api/recovery/place-many` (`web.py:1662`) | wynik zbiorczy | `"batch": current_batch()` |
| `POST /api/warsztat/boxes/{box_id}/parent` (`web.py:3095`) | `{boxes}` | `"batch": current_batch()` |

Każde żądanie jest już jedną operacją historii (pośrednik `one_request_one_action`, `web.py:274`), więc
to jedna linia na adres. Testy (`tests/test_recovery.py` albo nowy `tests/test_stage4_batch.py`):
odpowiedź ma `batch`; `POST /api/history/{batch}/undo` wraca sztukę do przegródki odzysku (także gdy
`merged: true`) i pudełko na poprzednie miejsce; `place-many` cofa się jedną operacją.

## 5. Zgodność (`docs/zgodnosc-hub2-celowe.json`)

Wpisy tylko dla nazw, które są w starym interfejsie (sprawdzone grepem w `pwa/hub/`). Czynności, które
dalej otwierają okno (`part-photo-src`, `box-photo-src`, `line-photo-src`, `box-find-open`,
`merge-open`, `pl-link`, `card-cat-pick`, `put-box`, `move-box`, `sort-pick`, `sort-replan`,
`box-parent`, `prop-assign`, `item-box-other`, `prop-line-other`, `prop-edit-box`, `manual-pick`,
`series-pick`, `thing-box`, `rec-other`, `rec-many-box`, `pw-photo-add`, `inside-into`) zachowują nazwy
i dostają wpis „zmieniona celowo” tylko tam, gdzie zmienia się to, co widać po dotknięciu.

| P | Usunięte celowo (rodzaj: nazwa) | Zmienione celowo |
|---|---|---|
| P4.1 | sheet: `part-photo-src`, `box-photo-src`, `line-photo-src`; action: `part-photo-bench`, `part-photo-device`, `box-photo-bench`, `box-photo-device`, `line-photo-bench`, `line-photo-device`, `thing-shot-bench`, `thing-shot-pcam` | action: `part-photo-src`, `box-photo-src`, `line-photo-src` (otwierają wspólne okno); sheet `vf-pick` (tylko z ekranu Dodaj) |
| P4.2 | — | sheet `pw-photo-to` (numer z listy zamiast pola); action `pw-photo-add` |
| P4.3 | sheet: `box-find`, `merge-part`, `pl-link`; action: `box-put`, `merge-pick`, `inside-pick`, `inside-into-pick`, `pl-link-to` | action: `box-find-open`, `merge-open`, `pl-link`, `inside-add` |
| P4.4 | sheet: `part-cat`; action: `cat-set` | form `fields`, `prop-edit` i `inside-promote` (kategoria z okna); i18n `add.category_other`, `add.category_other_ph` (pole znika) |
| P4.5 | sheet: `cell-pick`, `add-place`; action: `pick-box`, `cell-pick`, `rec-cell`, `rec-choice`, `place-to`, `place-other`, `put-suggested`, `part-move-suggested`, `manual-box` | sheet `box-pick` (wiersz proponowane, siatka w środku — przemianowane na `choose-place`, `replaced_by`); action `prop-box` (bez zakładania), `prop-line-box`, `rec-place`, `thing-box-clear`, `thing-slot-type`, `cell-layout` |
| P4.6 | action: `box-new`, `pick-new-box`, `wiz-choose`, `box-wizard-rec`; form `add-place-new` | sheet `box-name` (tylko zmiana nazwy); form `box-name` |

Po każdym kroku: `uv run python scripts/parity_hub2.py --write-ledger` i `uv run python
scripts/parity_hub2.py` bez błędów. Nowe klucze tekstów — w `i18n/pl.json` i `i18n/en.json` naraz.

## 6. Kolejność prac

Kroki 1–3 dotykają różnych funkcji i mogą iść równolegle po kroku 0; krok 4 po kroku 0; krok 5 po
krokach 4 i S. Wspólne pliki (`card.js`, `add.js`, `boxes.js`) są w każdym kroku edytowane w innych
funkcjach — tabela mówi w których. Testy UI idą do nowego `tests/test_hub2_stage4_choose.py` w stylu
`tests/test_hub2_stage3b_add.py`: serwer tymczasowy z danymi próbnymi z `tests/test_hub2_stage3.py`,
Chromium 1440×900 i 390×844 z dotykiem, zapisy przechwytywane przez `_record` i porównywane
(metoda, adres, treść).

| Krok | Zakres i pliki | Testy |
|---|---|---|
| 0 | `choose.js`; `core.js`: `undoLocal`; `hub.js`: tabele (`:89-91`), `keepTyped` z mapą przy innym rodzaju okna (`:778`), `hooks.sheetBack` w `closeTop` (`:683`) i Escape (`:1166`), wejście `data-choose`, Enter i strzałki | statycznie: brak `window.prompt`/`confirm`; w przeglądarce przez pierwsze okno z kroku 1 |
| S | serwer, rozdz. 4 (`web.py` trzy odpowiedzi) | `batch` + cofnięcie (rozdz. 4) |
| 1 | P4.1/P4.2: `choose-photo.js`; `viewfinder.js` (`benchPhoto` z `onShot`); w `card.js` tylko część zdjęć (`:492-509`, `:712`, `:836-840`), w `boxes.js` `:389`, `:415`, `:1047`, `:1057`, `:1145-1150`, w `add.js` `:390`, `:925`, `:1325-1330`, `:1712`; `thing.js:238`, `:317-324`; `projwork.js:200`, `:233`, `:262`, `:434` | okno ma 4 źródła ze stanowiskiem, 2 bez; plik z dysku → `POST …/parts/{id}/photos` (multipart); zdjęcie stołu → żądanie `photos/Z14.jpg?raw=1`, potem ten sam zapis z plikiem `Z14.jpg`; wyłączone stanowisko → napis o kopii; „Wstecz” z 3.2 do 3.1; rzecz: dwa pliki → dwa ujęcia; wersja 390 px bez poziomego przewijania |
| 2 | P4.3: `choose-part.js`; `boxes.js:457-496`, `:1013`, `:1251-1252`; `inside.js:57-90`, `:105-135`, `:207-222`; `card.js:667-705`, `:752-758`, `:983-984`; `projects.js:208-235`, `:337-338`; `hub.js:1106-1117` | „#12” wybiera część 12; „już tu leży” nieaktywne; Enter = pierwszy wynik; scalanie: puste pole → podobne; projekt: „Odłącz”; zapisy jak dziś |
| 3 | P4.4: `choose-cat.js`; `card.js:541-545`, `:653-665`, `:722-738`, `:974-981`; `add.js:834-847`, `:976`, `:1674-1688`; `inside.js:143-160` | karta: dotknięcie zapisuje i „Cofnij” cofa; „Edytuj pola”: wybór wraca do formularza z wpisaną nazwą nienaruszoną; propozycja: wynik w `category`; nowa kategoria: `POST /api/settings/categories`, potem wybrana |
| 4 | P4.5/P4.6 okno: `choose-place.js`; `boxwizard.js` (`then.back`, usunięcie kroku „choose”); `boxes.js:922-1012`, `:1064-1130`, `:1161-1220`, `:1263`, `:1324-1330`; wywołania z tabeli 3.5 poza kartami Dodaj/Odzysk | proponowane w kolejności known → assistant; siatka w tym samym oknie (brak okna `cell-pick`); „Nowe pudełko” → kreator → powrót z rozwiniętą siatką; Anuluj w kreatorze wraca do okna; formularz propozycji zachowuje wpisaną nazwę po wyborze pudełka i po Escape w oknie; „Cofnij” po włożeniu z karty |
| 5 | P4.5 karty: `placeSummary` w `add.js:325-385`, `:500-525`, `:1355-1460`; `recovery.js:216-260`, `:323-420`; `card.js:471-483`; usunięcie `add-place` (`add.js:1469-1483`, `:1794-1815`, `:1873`) | ta sama karta (porównanie znaczników) w Dodaj i Odzysku; dotknięcie przegródki = wybór z plakietką „Wybrane” w obu; „Cofnij” po „Odłóż” (z `batch`) i po zmianie wskazówki; nowe pudełko z propozycji tylko przez kreator |
| 6 | opcjonalnie: „Do części…” / „Do pudełka…” w `cam-photos.js` (3.3 + 3.5 + oryginał) | zapis jak w kroku 1 |

## 7. Decyzje i odstępstwa

1. **Jeden kontrakt zdjęcia: każde źródło daje `File` do dzisiejszej funkcji zapisu.** Przypinanie po
   numerze („Z14”) po stronie serwera odrzuciłem: dałoby drugą drogę zapisu dla trzech adresów (część,
   pudełko, propozycja) i dla kolejki, a ADR-025 mówi wprost „zdjęcie wraca do telefonu jako plik
   i idzie dalej tą samą drogą”. Koszt: plik jedzie stanowisko → hub → przeglądarka → hub (kilka MB
   w sieci domowej). Wyjątek to zdjęcia projektu, które z założenia (ADR-032) są numerem — tam okno
   oddaje numer i nic nie pobiera; to nie jest druga droga zapisu, tylko inny wynik tej samej listy.
2. **Kamery stołu jako wiersze okna źródła**, bez osobnego okna `vf-pick` (zostaje tylko dla „Zdjęcie”
   na ekranie Dodaj). Jeden krok mniej przy każdym zdjęciu.
3. **Stała kolejność źródeł** z dopiskiem „ostatnio” zamiast przestawiania — przyciski nie zmieniają
   miejsca pod palcem. **Odstępstwo od ADR-025** („ostatnio wybrane źródło jest na górze”; tego hub2
   i tak już nie robi) — do nowego ADR.
4. **Okno źródła także bez stanowiska** (aparat i plik), bo to jedno miejsce na „skąd zdjęcie” w całym
   portalu. ADR-025: „bez Kadru arkusza nie ma” — **odstępstwo**, do nowego ADR.
5. **Odzysk wybiera miejsce w znaczeniu `hint`**, tak jak „Do dodania”; stan zmienia przycisk „Odłóż”.
   Dzięki temu oba ekrany zachowują się identycznie przy wyborze (stała zasada Piotra), a „Cofnij”
   po „Odłóż” daje zwykła historia.
6. **Siatka przegródek w oknie miejsca** zamiast osobnego okna `cell-pick`. **Sprzeczne z ADR-038 pkt 10**
   („okno wyboru pudełka pokazuje same pudełka; przegródkę wskazuje się w następnym kroku”) — do nowego
   ADR.
7. **Po założeniu pudełka z okna miejsca przegródkę wskazuje się w oknie miejsca, nie w kreatorze.**
   **Zmienia ADR-037 pkt 5** (krok „choose” kreatora); ten krok w hub2 i tak był nieosiągalny.
8. **Nowe pudełko wyłącznie kreatorem, także dla propozycji „nowe pudełko NAZWA”** w Odzysku i Dodaj.
   **Zmienia ADR-027** (odłożenie do „nowego pudełka nazwanego jak kategoria”, zakładanego po samej
   nazwie). Serwer dalej przyjmuje `new_name` (nic nie usuwamy), hub tylko przestaje go wysyłać.
9. **„Nowa kategoria” zakłada kategorię od razu** (istniejącym adresem), także w propozycji. Dziś
   propozycja niesie nazwę, a kategoria powstaje przy zatwierdzeniu; po zmianie odrzucona propozycja
   może zostawić pustą kategorię. Wybrałem to, bo jedno okno ma dawać jeden wynik (`id`). Wyjątek:
   kategoria zaproponowana przez asystenta (wiersz „proponowane”) zostaje napisem jak dziś.
10. **Zostają osobno:** wyszukiwanie w ręcznym dodawaniu (szuka też u dostawców i przełącza formularz
    między „nowa” a „dołóż do tej”; dostaje tylko wspólne `matchParts`, żeby kolejność wyników była ta
    sama), kandydaci w montażu (krótka, zamknięta lista w formularzu wielu linii — okno na każdą linię
    dodałoby kroki), miejsce sztuki w `units.js` (wybór z miejsc tej części), odzysk przy stole
    i `sort-cell`.
11. **Teksty:** istniejące klucze zostają tam, gdzie napis się nie zmienia, żeby nie mnożyć wpisów
    zgodności; nowe idą pod `choose.*`.

Pytania otwarte są w raporcie dla koordynatora; ADR do napisania: punkty 3, 4, 6, 7, 8.

## 8. Miejsce zastępcze i „Inne miejsce” (P5.6, P5.7, 2026-11-26)

**Skąd zmiana.** Na żywym hubie rzecz #824 „LT1370CT7” (stabilizator impulsowy TO-220-7) pokazywała miejsce
„M10 PAMIĘCI · przegródka 01” z etykietą „Propozycja asystenta”. Asystent wybrał „M04 STABILIZATORY TO-220”,
M04 było pełne, a „Dobierz miejsca” (`POST /api/proposals/places`) **nadpisało** podpowiedź pudełkiem, w którym
leży najwięcej części tej samej, szerokiej kategorii („Układy scalone”). Dwa błędy: szeroka kategoria nie mówi,
co do czego pasuje, i karta nazwała wybór automatu propozycją asystenta. Decyzja: ADR-047.

### 8.1 Reguła

1. **Podpowiedź asystenta (`box_hint`) nie jest już nadpisywana.** Alternatywy liczy serwer przy każdym odczycie
   — nic nowego nie jest zapisywane w bazie.
2. **Kiedy są alternatywy** — gdy pudełko asystenta nie nadaje się teraz (`reason`): `full` (pełne: znacznik „pełne”
   albo wszystkie przegródki zajęte), `missing` (takiego pudełka nie ma — nazwa nowego), `other_section` (pudełko
   innego działu, ADR-044). Gdy magazyn zna już miejsce tej rzeczy (`slot_hint.known`), alternatyw nie ma.
3. **Najwyżej dwa wiersze na karcie**, w tej kolejności:
   - **Nowe pudełko.** Przy `missing` — nazwa od asystenta (`source: "assistant"`). Przy `full` — ciąg dalszy pełnego
     (`source: "continuation"`): ta sama litera, **kod = najwyższy numer tej litery wśród wszystkich pudełek + 1**
     (ta sama zasada co podpowiedź kodu w kreatorze), nazwa + kolejny numer: „M04 STABILIZATORY TO-220” →
     „M31 STABILIZATORY TO-220 2”. Numer na końcu nazwy jest numerem ciągu tylko wtedy, gdy istnieje pudełko
     z tą samą nazwą bez numeru („…NPN” i „…NPN 2” → „…NPN 3”); samo „DIODY LED 5” to nazwa i daje „…LED 5 2”.
     Nazwa bez kodu nie dostaje kodu (`code: ""`) — literę wybiera się w kreatorze. Przy `other_section` nowego
     pudełka nie proponujemy (ciąg dalszy pudełka z innego działu nie ma sensu).
   - **Istniejące pudełko** — tylko gdy naprawdę pasuje (`source: "related"`), z pierwszym wolnym miejscem.
4. **„Pasuje” bez modelu** (`related_boxes` w `bom_agent/locations.py`). Punkt wyjścia to nazwa pudełka asystenta.
   Nazwę dzielimy na słowa (bez kodu, bez polskich znaków); „TO-220” to jedno słowo, „SMD / PWM” dwa. Odpadają:
   spójniki („i”, „do”, „na”…), słowa-worki („moduły”, „układy”, „elementy”, „różne”, „inne”, „mix”, „zestaw”…)
   i krótka liczba (numer ciągu). Zostają trzy grupy: **słowa rodziny**, **obudowy** (TO-220, SOT-23, DIP8, 0805…)
   i **montaż** (SMD/THT). Słowa są „te same”, gdy są równe albo jedno jest dłuższą formą drugiego przy co najmniej
   5 wspólnych literach („stabilizator”/„stabilizatory”, „to220”/„to2207”). Pudełko pasuje, gdy:
   - ma **wspólne słowo rodziny** — „M05 STABILIZATORY SMD / PWM” do „M04 STABILIZATORY TO-220” tak, „M10 PAMIĘCI” nie;
   - albo jego nazwa to **sama obudowa** („M20 TO-220”) i obudowa się zgadza (obudowa z nazwy pudełka asystenta
     albo z pola `package` rzeczy). „M21 TRANZYSTORY TO-220” nie pasuje do stabilizatora — inna rodzina.
   Do tego: ma miejsce, jest działu rzeczy (lub niczyje), nie jest odzyskiem ani wykluczone. Kolejność: ciąg dalszy
   tej samej rodziny („…TO-220 2”), więcej wspólnych słów, wspólna obudowa, zgodny montaż (niezgodny tylko
   spycha niżej), kod. **Pusta lista = brak wiersza „istniejące”** — lepiej nic niż bzdura. Liczenie części
   kategorii nie bierze w tym udziału.
5. **„Inne miejsce” dla jednej rzeczy** (`place_walk`). Pełna kolejność miejsc: (a) gdzie magazyn już trzyma tę
   rzecz, potem wolne przegródki tego pudełka; (b) w pudełku asystenta przegródka z tą samą częścią, potem wolne
   przegródki po kolei (pudełko bez przegródek = jedno miejsce); (c) nowe pudełko z pkt 3; (d) pasujące pudełka
   z pkt 4, każde ze swoimi wolnymi przegródkami. Z listy wypadają miejsca odrzucone (`exclude`). Jeśli ostatnio
   odrzucone było miejsce w jakimś pudełku, **jego następne wolne przegródki idą pierwsze**. Lista tylko się kurczy,
   więc kolejne „Inne miejsce” idzie naprzód i nie wraca do odrzuconego. Serwer nic nie zapisuje: odrzucona
   przegródka **nie** jest oznaczana jako zajęta, a listę odrzuconych trzyma przeglądarka (do przeładowania).

### 8.2 API (wszystko dopisane; stare adresy działają jak dotąd)

**Karta czekającej rzeczy** (`GET /api/proposals`): obok `slot_hint` / `box_state` nowy klucz
`place_alternatives` — tylko przy `full` / `missing` / `other_section`; `box_state` może mieć nową wartość
`"other_section"` (wtedy bez `slot_hint`). Przykład #824 (M04 pełne, M05 ma wolne 02):

```json
"box_state": "full",
"place_alternatives": {"hint": "M04 STABILIZATORY TO-220", "box_id": 412, "box": "M04 STABILIZATORY TO-220",
  "reason": "full", "why": "M04 pełne",
  "alternatives": [
    {"kind": "new", "source": "continuation", "code": "M31", "name": "M31 STABILIZATORY TO-220 2",
     "of": "M04 STABILIZATORY TO-220", "why": "nowe pudełko — ciąg dalszy „M04 STABILIZATORY TO-220”"},
    {"kind": "existing", "source": "related", "id": 517, "box_id": 415, "box": "M05 STABILIZATORY SMD / PWM",
     "code": "M05/02", "slot": "02", "free": true, "part": "", "why": "wspólne: stabilizatory"}]}
```

**„Inne miejsce”** — `POST /api/proposals/{proposal_id}/place-alternatives` oraz dla Odzysku
`POST /api/recovery/lots/{lot_id}/place-alternatives`. Ciało: `{"exclude": [517, "M31 STABILIZATORY TO-220 2"],
"limit": 10}` (liczby = id miejsca: przegródki albo całego pudełka; napisy = nazwa pudełka, także nowego; oba
pola opcjonalne). Odpowiedź: `hint, box_id, box, reason, why, alternatives` (pełna kolejność bez odrzuconych,
wiersze jak wyżej, `source` także `"known"` i `"assistant"`), `next` (= pierwszy wiersz albo `null`) oraz
`proposal_id, item_id` albo `lot_id, part_id`. Błędy: 404 brak propozycji, 409 propozycja rozstrzygnięta, 422 złe
`exclude`. Przykład „przegródka zajęta”: karta pokazuje M05/02 od asystenta, przegródka okazuje się zajęta →
`{"exclude": [517]}` → `next = {"kind": "existing", "source": "assistant", "code": "M05/03", …}`; potem
`[517, 518]` → `next = {"kind": "new", "name": "M31 STABILIZATORY SMD / PWM 2", …}`; po odrzuceniu i tego
`next = null` (wtedy zostaje „Wybierz…” i „Bez pudełka”).

**Odzysk:** `GET /api/recovery/lots/{id}/destinations` dostaje ten sam klucz `place_alternatives`, gdy pudełko
asystenta (plan albo rozpoznanie, opcja z `agent: true`) jest pełne albo nie istnieje. `options` bez zmian.

**„Dobierz miejsca”** (`POST /api/proposals/places`) niczego już nie zapisuje: `checked` jak dotąd, `moved` zawsze 0,
`no_room` = rzeczy, których pudełko jest pełne albo innego działu, nowy `with_alternatives` = ile z nich ma choć
jeden wiersz zastępczy.

**Wybór wiersza** idzie dotychczasową drogą zapisu miejsca: `POST /api/intake/{id}/location` (rzecz), `PATCH`
`{location}` (linia zamówienia), „Odłóż” (Odzysk). Nowe pudełko — kreatorem, potem ta sama droga. Zatwierdzenie
działa bez zmian.

### 8.3 Co zobaczy stary interfejs (`/hub/`)

Rzecz z pełnym pudełkiem pokazuje dalej pudełko asystenta z dopiskiem „brak wolnego miejsca w tym pudełku”
(zamiast pudełka podmienionego). Po „Dobierz miejsca” dymek mówi „pudełka bez zmian” i „Bez miejsca: n” zamiast
„nowe pudełko dla n”. Podpowiedź z pudełkiem innego działu nie jest już naprawiana przyciskiem i nie dostaje
przegródki — karta pokazuje samą nazwę pudełka. Nowych kluczy stary interfejs nie czyta.

### 8.4 Co robi nowy interfejs (zadanie dla pomocnika frontu)

1. `pwa/hub2/add.js` `itemPlaceOpts` i `pwa/hub2/recovery.js` (opcje z `destinationSuggest`): gdy jest
   `place_alternatives`, wiersz pudełka asystenta zostaje z dopiskiem `why` („M04 pełne”), ale **nie jest
   celem**; dochodzą wiersze z `alternatives`: `new` → `{kind: 'new', name, code}` z podpisem „Nowe pudełko” (przy
   `source: 'continuation'` bez znaczka asystenta), `existing/related` → `{kind: 'similar', box: id}` z podpisem
   „Podobne pudełko · {why}”. Znaczek „asystent” tylko dla `source: 'assistant'` i dla nazwy z `missing`.
2. `readyPlace` (jedno dotknięcie „Zatwierdź, włóż i drukuj”): przy `place_alternatives` nie bierze pudełka
   asystenta; może wziąć wiersz `existing`, nigdy nowe pudełko. To samo przy `box_state: 'other_section'`.
3. Wiersz „Nowe pudełko” otwiera kreator (`openWizard({name})`) z nazwą `name` (kod już w nazwie); po zapisie
   miejsce idzie zwykłą drogą (`itemBoxChosen`).
4. „Inne miejsce” w menu „⋯ Więcej: miejsce” (`placeMore`) karty w Dodaj i w Odzysku, gdy jest propozycja,
   a człowiek nie wybrał miejsca sam: dopisuje pokazane miejsce (`id`, a dla nowego `name`) do listy odrzuconych
   tej rzeczy (pamięć strony), woła adres „Inne miejsce” i pokazuje `next` jako wiersz proponowany (`source` → rodzaj wiersza: `known` →
   `known`, `assistant` → `assistant`, `related` → `similar`, `new` → `new`); `next = null`
   → komunikat „Brak innych propozycji” i zostaje „Wybierz…” / „Bez pudełka”.
5. „Dobierz miejsca”: dymek z `no_room` i `with_alternatives`; tekst „nowe pudełko dla {moved}” przestaje padać.

### 8.5 Pytania otwarte

1. **Rzeczy już nadpisane na żywym hubie (#824).** W bazie huba oryginału nie ma: `intake_item.box_hint` ma jedną
   wartość, propozycja zdjęcia nie niesie `box_hint`, a „Dobierz miejsca” nie pisał historii. Ślad jest tylko
   w dzienniku kontenera (`Intake: #824 — M04 … bez miejsca, proponuję M10 PAMIĘCI`, jeśli dziennik sięga) i w
   wolnym tekście notatki rozpoznania. Tekstu nie parsujemy automatycznie; Piotr wybiera miejsce ręcznie albo
   przez „Inne miejsce”.
2. **„Zapytaj asystenta” dla czekającej rzeczy** — dziś `ask_box` działa tylko na istniejącej części (opis,
   wymiary, plan sortowania). Dla rzeczy z kolejki trzeba by zbudować opis z propozycji i zapisać wynik do
   `box_hint` (nie do planu). Jedno wywołanie API, ale nowy adres — nie zbudowane.
3. Przy rozpoznaniu (`intake_propose` → `fit_box_hint`) pudełko innego działu wciąż jest zamieniane na pudełko
   „z największą liczbą części kategorii” w dobrym dziale. To ta sama słabość; zmiana tam zmienia odpowiedź dla
   asystenta i test `test_sections_api`, więc zostawiona do decyzji.

### 8.6 Jak to zbudowano (strona)

Kod: `pwa/hub2/choose-place.js` (`alternativeRow`, `alternativeRows`, `blockedOf`, `otherPlace`, `canWalk`,
`walkRow`, wiele wierszy w `placeSummary`), `add.js` (`placeUnusable`, `readyPlace`, `itemPlaceOpts`,
`linePlaceOpts`, `walkItem`, czynność `prop-place-walk`, dymek „Dobierz miejsca”), `recovery.js` (`placeOpts`,
`target`, `rec-place-more`, `rec-place-walk`). Testy: `tests/test_hub2_stage5_places.py`. Odstępstwa i
doprecyzowania:

- **Wiersz pudełka asystenta** nie jest wierszem: to linia `.chplace-blocked` nad wierszami („M04 STAB… · M04
  pełne”, tekst `why` z serwera, więc po polsku także w EN). Przy `missing` jest sam `why`. Opcja `blocked` dostają
  też okno i karta (okno rysuje ją w „Proponowane”).
- **Karta pokazuje dwa wiersze** (nowe, podobne) tylko przy `blocked`, bez wybranego miejsca; każdy wiersz sam
  wybiera (`data-v="klucz|numer"`), przycisku „Tu” wtedy nie ma. Poza tym karta jak dotąd: jeden wiersz.
- **Plakietka asystenta** tylko na `source: assistant` (nowe `ai` w wierszu `new`; `{kind:'new', name: hint, ai: true}`
  dla pudełka z podpowiedzi, którego nie ma).
- **Odzysk: lista `options` bez wierszy asystenta i „najwięcej części kategorii”** gdy jest `place_alternatives`
  (`destinationSuggest(options, alts)` zostawia tylko `known`): inaczej ta sama kategoria-zgadywanka wracała jako
  wiersz `similar`. Główny przycisk Odzysku jest wyłączony, dopóki nic nie wybrano, a nad nim stoi zdanie
  „M04 pełne — wybierz miejsce” (`rec.pick_first`, PL i EN, test sprawdza).
- **„Inne miejsce”:** do odrzuconych idzie tylko miejsce pokazane teraz (jedno na naciśnięcie), więc `exclude`
  rośnie o jeden. Istniejące miejsce jest zapisywane wskazówką przez `onPick` karty. **Gdy następny jest nowym
  pudełkiem, poprzednio zapisana przez „Inne miejsce” wskazówka jest cofana** (zapis „bez miejsca” tym samym
  żądaniem co „Cofnij”) — inaczej zatwierdzenie użyłoby miejsca, które człowiek odrzucił. „Cofnij” przywraca
  poprzednie miejsce i zdejmuje odrzucenie. Pamięć odrzuconych jest w module (do przeładowania strony).
- **Linie zamówienia** też mają „Inne miejsce” (ich propozycja ma ten adres), zapis przez `PATCH {location}`.
- **`add.places.moved`** usunięty z hub2 (wpis „usunięta celowo” P5.7); `add.places.no_room` przeredagowany (wpis
  „zmieniona celowo”).
- Zmienione stare testy: `test_hub2_stage4_cards.py` (karta z brakującym/pełnym pudełkiem ma dziś dwa wiersze:
  `_row_kind` bierze pierwszy; dotknięcie wiersza „nowe”/„podobne” zamiast „Tu”) i `test_hub2_ui.py` (rejestr
  nowych tekstów).
- Nie sprawdzone w przeglądarce: `other_section` (test na odpowiedzi serwera podmienionej w przeglądarce, bo
  fixture nie ma dwóch działów).

### 8.7 Zatwierdzanie z miejscem (P5.8, 2026-11-26)

Decyzja właściciela: **zatwierdzenie przyjmuje miejsce pokazane na karcie**; drukowanie jest dodatkiem.

- **Reguła:** każdy wariant zatwierdzenia na karcie najpierw zapisuje pokazane miejsce tak jak „Włóż tam”
  (`set-item`: `POST /api/intake/{id}/location`, pole `text`; `set-line`: `PATCH /api/proposals/{id}` `{location}`;
  `chosen` jest już zapisane, więc nic nie wysyła), potem zatwierdza. Warianty różnią się tylko etykietą:
  „Zatwierdź i włóż” (bez etykiety) i „Zatwierdź, włóż i drukuj”.
- **Który jest głównym** (`approveKind` w `add.js`): miejsce w przegródce (kod wskazuje przegródkę, `isCell`) →
  „Zatwierdź i włóż”, wariant z etykietą w menu „⋯”; pudełko bez przegródek → „Zatwierdź, włóż i drukuj”, wariant bez
  etykiety w menu; brak miejsca → „Zatwierdź” (jak dotąd), wariant z etykietą w menu. Zawsze jeden przycisk główny na
  karcie; pozycje zamówienia z kilkoma pozycjami mają cichy „Zatwierdź i włóż” (główny należy do grupy).
- **„Zatwierdź bez miejsca”** (menu, tylko gdy miejsce jest pokazane): niczego nie zapisuje; gdy miejsce jest już
  zapisane na karcie (`chosen`), najpierw je czyści tym samym żądaniem co „Bez pudełka” (`POST …/location` z pustym
  `text`, dla pozycji zamówienia `PATCH {location: ''}`) i dopiero zatwierdza.
- **P5.7:** miejsce nieużywalne (pełne, brak, inny dział) albo alternatywa, której człowiek nie wybrał, to „nie ma
  pokazanego miejsca” — główne jest zwykłe „Zatwierdź”, nic nie jest wkładane po cichu.
- **Błąd wydruku:** rzecz jest zatwierdzona i włożona; jeden dymek „Dodano … · etykieta nie wydrukowana: {przyczyna}”
  z przyciskiem „Drukuj etykietę” (ponawia wydruk dla tej części; etykietę można też wydrukować z karty części, „⋯ →
  Etykieta…”). Dymek błędu nie jest już zastępowany dymkiem sukcesu. Przy błędzie przycisk ponowienia zajmuje miejsce
  „Przypisz pudełko” (dymek ma jedną czynność).
- **Zbiorczo** („Zatwierdź zaznaczone”, „Zatwierdź wszystkie”, „Zatwierdź wszystkie” w zamówieniu, Enter): rzeczy z
  pokazanym miejscem (`chosen`, `set-item`, `set-line`; nigdy `placeUnusable`) idą do niego, **bez etykiet** (zbiorczo
  nigdy nie drukowano — zostaje; okno potwierdzenia to mówi). Rzeczy bez miejsca są zatwierdzane bez miejsca. Okno i
  dymek podają „{n} do pudełek, {m} bez miejsca”. Enter = główny przycisk zaznaczonej karty (czyli dla pudełka bez
  przegródek także drukuje).
- **Odstępstwa i uwagi:** „przegródka” = kod wskazuje przegródkę (`isCell`); pudełko z przegródkami wybrane w całości
  jest traktowane jak pudełko bez przegródek (główne „włóż i drukuj”). Zdjęcie z kilkoma propozycjami dzieli jedną
  wskazówkę — zapisuje się raz na rzecz; miejsce z `slot_hint` pokazuje się tylko przy jednej propozycji (`alone`),
  więc dla pozostałych zostaje dzisiejsze zachowanie.
- **Przed zmianą:** „Zatwierdź” z menu nie zapisywał miejsca tylko pokazanego; zbiorcze (zaznaczone, wszystkie) i
  Enter zatwierdzały bez zapisywania miejsc i bez etykiet (Enter: `approve(add.sel)`), więc rzecz lądowała bez pudełka.

### Opcja `first` okna miejsca (P8.12a, 2026-11-26)

- `first: (box) => bool` — pudełka, dla których predykat zwraca prawdę, idą na początek listy (także przy
  szukaniu), a lista „ostatnio użyte” znika, żeby nic ich nie wyprzedziło. Wiersz takiego pudełka dostaje
  pod ścieżką drugą linię „projekt {nazwa}” (klucz `add.order.project_of`), jeśli pudełko ma `project`.
- Używa tego „Jedno pudełko na wszystko…” na karcie zamówienia (`add.js` `orderPlace`): `cells: false`,
  `first: (b) => b.project_box`, tryb `hint`, „Cofnij” przez `order-place {restore}`.
