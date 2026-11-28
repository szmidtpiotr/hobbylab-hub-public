# Wspólny formularz części i ilość w hub2 — projekt etapu 5 (P5.1–P5.5)

Projekt spisany przed pierwszą zmianą kodu (2026-11-26). Dotyczy tylko `pwa/hub2/` i dopisków po stronie
serwera; stary `/hub/` i jego adresy działają jak dotąd. Numery linii odnoszą się do stanu po etapie 4
(wersja hub2 221). Kolejność prac jest w rozdziale 9; każdy krok można zatwierdzić i sprawdzić osobno.

## 1. Pola części dziś i docelowo

Trzy miejsca: **R** = ręczne dodawanie (`add.js:974` `manualView`), **P** = poprawianie propozycji (okno
`prop-edit`, `add.js:1760`, zapis `add.js:1843`), **K** = karta → „Edytuj pola” (okno `fields`,
`card.js:701`, zapis `card.js:752`).

| Pole | R dziś | P dziś | K dziś | Docelowo (wszędzie) |
|---|---|---|---|---|
| Nazwa | jest, `add.js:988-989` (+ pole szukania `#what`) | jest, `add.js:1776` | jest, `card.js:707` | `name`, wymagane |
| Dział | `<select name=section>` `add.js:867-872` | **brak** (tylko żetony w oknie kategorii) | **brak** (dział wynika z kategorii) | przełącznik `section` (żetony działów), gdy działów ≥ 2 |
| Kategoria | `catField` `add.js:860`, akcja `manual-cat-pick` `:1690` | `propCategoryField` `add.js:1730`, akcja `prop-cat-pick` `:1542` (tekst „Dział → Nazwa”) | `catField` `card.js:709`, akcja `fields-cat-pick` `:952` | jedno pole `catField` + jedna akcja `pf-cat-pick` |
| Opis | `description`, `add.js:996` | `description`, `add.js:1782` | **inna nazwa pola**: `what`, `card.js:708` | `description` (karta tłumaczy na `what` przy zapisie) |
| Producent | jest, `add.js:993` | jest, `add.js:1781` (**ginie przy zatwierdzeniu**, rozdz. 4.2) | jest, `card.js:710` | `manufacturer` |
| Nr katalogowy | jest, `add.js:993` | jest, `add.js:1781` | jest, `card.js:710` | `mpn` |
| Obudowa | jest, `add.js:994` | **brak** | jest, `card.js:711` | `package` |
| Montaż | `<select>` `add.js:995` | **brak** | `<select>` `card.js:712` | `mount` (lista: Nieznany / SMD / THT / Moduł) |
| Uwagi | `notes`, napis `card.notes` | **inna nazwa pola**: `note`, napis `card.notes` | `notes`, **inny klucz napisu** `ai_note.title` (tekst ten sam: „Uwagi”) | `notes`, napis `card.notes` „Uwagi” |
| Link do datasheetu | **brak** | **brak** | `datasheet_url`, tylko dopisanie, `card.js:715` | `datasheet_url` („Dodaj link do datasheetu”) |
| Link do sklepu | **brak** | **brak** | `shop_url`, `card.js:716` | `shop_url` („Dodaj link do sklepu”) |
| Ilość | własna kontrolka `qtyEditor` `add.js:896` | sama liczba `amount` `add.js:1777` | osobny blok `quantityBlock` `card.js:169` | wspólna kontrolka ilości (rozdz. 3) — stoi przy formularzu, nie w nim |
| Pudełko | `boxField` `add.js:891` (id pudełka) | `boxField` + ukryte `location` `add.js:1778` (kod) | osobny blok „Gdzie leży” | **zostaje u wołającego** (różne znaczenie: id / kod / zapis od razu) |
| Zdjęcia | `photosBlock` `add.js:942` | `shotsBlock` z `thing.js:83` | zdjęcie na karcie | **zostaje u wołającego** |
| Notatka przy pudełku, „datasheet nie dotyczy” | — | — | `card.js:714`, `:717` | tylko karta (`opts.after`) |

Wniosek: wspólny zestaw to 11 pól (`name`…`shop_url`). Ilość, pudełko i zdjęcia są wspólne jako osobne
kontrolki (okno miejsca i okno zdjęcia z etapu 4, kontrolka ilości z etapu 5), ale ich zapis zależy od
wołającego, więc nie wchodzą do `partFieldsHtml`.

## 2. Komponent: `pwa/hub2/part-form.js`

```js
// Kolejność pól jest jedna dla wszystkich wołających.
export const MAIN = ['name', 'section', 'category'];
export const MORE = ['description', 'manufacturer', 'mpn', 'package', 'mount', 'notes', 'datasheet_url', 'shop_url'];

/** Pola części jako HTML (bez <form> — formularz należy do wołającego). */
export function partFieldsHtml(values, opts)
/** Odczyt wysłanego formularza: zawsze pełny kształt `values`, teksty przycięte. */
export function readPartFields(data /* FormData */)
/** Tylko zmienione klucze (porównanie tekstowe, jak dziś `card.js:755-757`). */
export function partChanges(before, after)
/** Wołający mówi, skąd wziąć i gdzie odłożyć szkic (dla okna kategorii w trybie 'field'). */
export function registerPartForm(form, {get, set, cat})
export const actions   // 'pf-cat-pick', łączone w hub.js jak inne `makeActions`
```

**`values`** (jeden kształt w trzech miejscach):

```js
{name: '', section: '' /* id działu albo '' */, category: '' /* id albo '' */,
 categoryText: '' /* tylko P: tekst asystenta, gdy kategorii jeszcze nie ma */,
 description: '', manufacturer: '', mpn: '', package: '', mount: '' /* '', SMD, THT, MODULE */,
 notes: '', datasheet_url: '', shop_url: ''}
```

**`opts`:**

| Opcja | Znaczenie | R | P | K |
|---|---|---|---|---|
| `form` | nazwa formularza (`data-form`) — klucz rejestru | `manual` | `prop-edit` | `fields` |
| `group` | `'main'`, `'more'` albo `'all'` | `main` i `more` osobno | `all` | `all` |
| `fold` | `MORE` za rozwijanym „Więcej pól” (`<details>`) | tylko telefon | nie | nie |
| `open` | czy „Więcej pól” jest rozwinięte (wołający pamięta) | `manual.more` | — | — |
| `nameField` | `false` = nazwę rysuje wołający | `true` (pole pod `#what`) | `true` | `true` |
| `catAssistant` | wiersz „Niech asystent zaproponuje”, pusto = asystent | tak | nie | nie |
| `catProposed` | wiersz „Proponowana” w oknie kategorii | — | `p.payload.category` | — |
| `orig` | wartości z chwili otwarcia (znacznik „zmienione”, niżej) | — | payload | karta |
| `hide` | pola ukryte | `[]` | `[]` | `[]` |
| `after` | HTML doklejony na końcu | — | — | notatki przy pudełkach, „datasheet nie dotyczy” |

Rysowanie: dwa pola obok siebie w `.two` tak jak dziś (Producent | Nr katalogowy, Obudowa | Montaż), na
telefonie jedno pod drugim (`hub.css:285`). Pola wieloliniowe (Opis, Uwagi) mają 2 wiersze. Wszystkie pola
mają rozmiar z `--ctl-*` (32 px mysz, 44 px palec, napis 16 px na palcu) — bez nowych reguł rozmiaru.
**Dział** to przełącznik jedno-z-kilku na radiach (`<label class="segopt"><input type=radio name=section>`),
bo działów jest 3–4 i jedno dotknięcie wystarcza; przy ponad 5 działach rysuje się `<select>`.

**Okna wyboru.** Kategoria idzie wyłącznie przez `openChooser('cat', {mode: 'field', …})` z etapu 4
(`choose-cat.js`); nie ma własnej listy. Jedna akcja `pf-cat-pick` (data-v = nazwa formularza):
1) `set(readPartFields(form))` — wpisane wartości trafiają do szkicu wołającego, 2) otwiera okno z
`section`, `current`, `allowNew: true`, `assistant`/`proposed` z `opts`, 3) `onPick` ustawia w szkicu
`category` (dla P: `catLabel` jako tekst, jak dziś) i **dział z kategorii** (dziś `add.js:1698-1700`).
Zmiana działu na przełączniku zdejmuje kategorię z innego działu — jedna funkcja `sectionChanged(form)`
w `part-form.js` (zastępuje `manualCategoryChanged`, `add.js:1715`, i gałąź w `hub.js:1087`), działa
w miejscu na DOM: czyści ukryte `category` i napis pola, bez przerysowania. Pudełko i zdjęcie zostają przy
oknach `choose-place` i `choose-photo`, jak w etapie 4.

**Szkic i przerysowania.** Każdy wołający ma jeden szkic: R — `manual.fields` (już jest), P — `sheet.draft`
(już jest, dziś tylko część kluczy), K — nowe `sheet.draft` zamiast `sheet.cat` (`card.js:703`, `:957`).
Formularz rysuje się zawsze ze szkicu; przed każdą akcją otwierającą okno wyboru szkic jest odczytywany
z formularza. Po powrocie z okna `choose.js` oddaje wpisane wartości (`hooks.keepTyped(typed)`), a
`putBack` nie nadpisuje pola, którego narysowana wartość się zmieniła — wybór wygrywa z wpisanym. Nic się
tu nie zmienia w `hub.js` poza jednym punktem:

**Strażnik niezapisanych zmian.** Ukryte `category` (i ukryte `location` w P) nie jest polem danych
(`hub.js:540`), więc dziś kategoria wybrana oknem nie robi okna „brudnym” i Escape zamyka je bez pytania.
`partFieldsHtml` dostaje `opts.orig`; gdy `values.category !== orig.category`, pole kategorii ma
`data-changed`. `sheetDirty()` (`hub.js:614`) dostaje jeden warunek: `openBox()?.querySelector('[data-changed]')`
→ brudne. Ten sam znacznik stawia P przy zmienionym pudełku.

**Odczyt.** `readPartFields(data)` zwraca `values` (section/category jako tekst id albo `''`; dla P
`categoryText` z ukrytego pola, jak dziś). Mapowanie na serwer robi wołający (rozdz. 4), bo każdy ma inny
adres i inne nazwy kluczy (`what`/`description`, `note`/`notes`).

## 3. Kontrolka ilości: `pwa/hub2/qty.js`

```js
/** value: {kind: 'exact'|'approx'|'some', n: number|''}; zwraca HTML (bez <form>). */
export function qtyControl(value, {chips = true, stepper = true, empty = false, label = t('card.quantity')} = {})
/** Odczyt: {kind, n} — n = null przy 'some' albo pustym polu (gdy empty). */
export function readQty(data /* FormData */)
/** Kształt z ładunku propozycji: amount + instock_unknown (+ bucket). */
export function qtyFromPayload(pay), qtyToPayload(q)   // → {amount, instock_unknown, bucket: ''}
export const actions   // 'qty-step' (± i skróty), bez przerysowania
```

Znaczniki (jedna grupa, wszystko w jednej linii, zawija się na telefonie):

```html
<div class="qtyc" role="group" aria-label="Ilość">
  <div class="seg" role="radiogroup" aria-label="Rodzaj ilości">
    <label class="segopt"><input type="radio" name="qkind" value="exact" checked><span>Dokładna</span></label>
    <label class="segopt"><input type="radio" name="qkind" value="approx"><span>Około</span></label>
    <label class="segopt"><input type="radio" name="qkind" value="some"><span>Jest</span></label></div>
  <span class="qnum"><button type="button" class="btn icon" data-act="qty-step" data-v="-1">−</button>
    <input class="inp num" name="n" type="number" min="0" step="1" inputmode="numeric">
    <button type="button" class="btn icon" data-act="qty-step" data-v="1">+</button></span>
  <span class="qchips qx">+5 +10 +50</span><span class="qchips qa">~10 ~50 ~100 ~200</span>
  <span class="qsome sm mut">Nie liczysz — karta powie „jest”.</span>
</div>
```

- **Rodzaj to radia, nie stan strony.** Znika `state.qKind` (`card.js:31`, `:847`, klucz okna w
  `hub.js:736`), `manual.qty.kind` jako źródło rysowania i trzy akcje przerysowujące. Radio jest polem
  danych, więc strażnik zmian, `keepTyped` i przechodzenie strzałkami działają same. Widoczność liczby
  i skrótów rozstrzyga CSS: `.qtyc:has([value=some]:checked) .qnum, … .qchips {display:none}`,
  `.qtyc:has([value=approx]:checked) .qx {display:none}` itd. Przy „Około” i pustej albo ≤ 1 liczbie
  zmiana rodzaju wpisuje 10 (dziś `add.js:1652`) — jedyny kawałek JS przy zmianie (`change` na `qkind`).
- **`qty-step`** zmienia wartość pola w miejscu (`+5` dodaje, `~50` wstawia) i wysyła zdarzenie `input`;
  akcja zwraca `false` (bez przerysowania). Zmieniona liczba jest więc „wpisana” dla strażnika.
- **Klawiatura:** Tab: radia (strzałki zmieniają rodzaj) → pole liczby (strzałki ±1) → skróty. Enter
  w polu liczby wysyła formularz wołającego. **Do poprawy:** `.segopt input{display:none}` (`hub.css:575`)
  zabiera radiom fokus — zmiana na ukrycie wizualne (`position:absolute; opacity:0; inset:0`) i obwódka
  fokusu na `input:focus-visible + span`. Przy okazji naprawia to obrót w ustawieniach kamery.
- **Rozmiary:** przełącznik `.seg` 32 px (palec 44, opcja z polem dotyku 44), `.inp.num` na 6 cyfr,
  ikony ± `--ctl-h`, skróty `.chip-btn` 32/44 px, odstępy `--ctl-space`. Przy stole 56 px. Żadnej nowej
  zmiennej. Przełącznik ma szerokość swoich trzech opcji.

| Wołający | `opts` | Zapis | Kiedy |
|---|---|---|---|
| Karta (`quantityBlock`, `card.js:169`) | `chips: false, stepper: false` | nowy `<form data-form="card-qty">` → `POST /api/warsztat/parts/{id}/quantity` `{kind, n, low}` — ten sam adres i treść co `q-save` (`card.js:848`) | „Zapisz” albo Enter w liczbie |
| Propozycja (`prop-edit`) | domyślne | z formularzem: `PATCH /api/proposals/{id}` `{amount, instock_unknown, bucket: ''}` tylko przy zmianie | „Zapisz” / „Zapisz i zatwierdź” |
| Rzecz z kolejki (`thing.js:124`) | `empty: true` | `<form data-form="thing-qty">` → `POST /api/intake/{id}/qty` `{qty, kind}` (rozdz. 4.3) | „Zapisz” (napis zamiast ikony ✓), Enter; przed „Rozpoznaj” zapisuje się sama, gdy jest zmieniona |
| Ręczne dodawanie | domyślne | z formularzem `manual` (`spec.quantity`) | przy wysłaniu |

Karta: górny rząd bloku „Ilość” (chip, „Wziąłem 1”, „Odłożyłem 1”) **zostaje bez zmian, w tym samym
miejscu**; zmienia się tylko rząd edycji: `[przełącznik][liczba][Zapisz][Kończy się]`. Przy kilku miejscach
dalej zdanie `card.q.per_box` zamiast kontrolki. Seria (`series.js`) i odzysk przy stole (`cam-recovery.js`)
**zostają bez zmian** (decyzja 4 planu). Rzecz z kolejki traci zapis po każdym dotknięciu ± (dziś
`thing.js:349`), bo przy skrótach „+50” dawałoby to serię zapisów; zapis jest jeden, a strażnik zmian
pilnuje, żeby liczba nie zginęła przy zamknięciu.

## 4. Czym różnią się trzy miejsca

### 4.1 Wspólne i własne

| | Ręczne dodawanie | Propozycja | Karta „Edytuj pola” |
|---|---|---|---|
| Wymagane | nazwa (albo zdjęcie) | nazwa; kategoria do zatwierdzenia | nazwa; kategoria, gdy zmieniono dział |
| Wypełnione z góry | dział i pudełko z poprzedniego dodania (`freshManual(keep)`), dane z trafienia u dostawcy | ładunek propozycji + szkic | karta |
| Własne | szukanie `#what` (magazyn + dostawcy), „Dołóż do tej”, zdjęcia, pudełko (id), numer P, podgląd | ujęcia, tester, „Przeanalizuj ponownie”, „Odrzuć”, pudełko (kod), szkic przy przejściu do ujęć i testera (`thing.js:70` `sheetOf` → `propDraft()`), podobna część (`prop-similar`, 409) | notatki przy pudełkach, „datasheet nie dotyczy” |
| Główny przycisk | „Dodaj do magazynu” albo „Wyślij do weryfikacji” (rozdz. 5) | „Zapisz i zatwierdź” | „Zapisz” |

`propDraft()` zostaje pod tą nazwą (importuje go `thing.js`) i zwraca `{...readPartFields(form), ...readQty(form), location}`.

### 4.2 Zapis — dziś i po zmianie

| Miejsce | Dziś | Po zmianie |
|---|---|---|
| K | `POST /api/warsztat/parts/{id}` ze zmienionymi `name, what, notes, manufacturer, mpn, package, mount, category, datasheet_na, datasheet_url, shop_url, stock_notes` | ten sam adres i te same klucze (`description` → `what`); bez zmian na serwerze |
| P | `PATCH /api/proposals/{id}` ze zmienionymi `name, category, manufacturer, mpn, description, note, location, amount` | to samo + `instock_unknown`, `bucket: ''` (rodzaj ilości) + **nowy klucz `fields`** `{manufacturer, package, mount, datasheet_url, shop_url}` |
| R, nowa część | `POST /api/hub/parts` (spec + zdjęcia) → kolejka i asystent | bez zmian, gdy brakuje nazwy, działu albo pudełka; inaczej `POST /api/hub/parts/direct` (rozdz. 5). `spec` dostaje `datasheet_url`, `shop_url` |
| R, istniejąca | `POST /api/hub/parts/{id}/stock` `{quantity, box, label}` | bez zmian |

**Dopisek na serwerze dla P (krok 3):** `EDITABLE` (`intake/proposals.py:160`) += `fields` (słownik,
sprawdzane klucze). Po `committer.execute` w `ProposalReviewer._write` (`proposals.py:583`) nowa metoda
`_extra_fields`: gdy ładunek ma `fields` i powstała **nowa** część — `warsztat_edit.update_fields`
(`warsztat_edit.py:43`, waliduje linki, `add_link` `:100`) z tymi polami; błąd = ostrzeżenie, nie cofnięcie.
Ścisły dopisek: stary interfejs i asystent nie wysyłają `fields`, więc ich zatwierdzenia działają jak dziś.
Przy okazji: `create_part` (`commit.py:639`) nie dostaje producenta, więc **producent wpisany w propozycji
dziś ginie** (wg kodu; krok 3 zaczyna od testu, który to potwierdza). Hub2 wysyła producenta w `fields`,
więc od etapu 5 się zapisuje; stary interfejs zostaje przy dawnym zachowaniu.

### 4.3 Dopisek na serwerze dla rzeczy z kolejki (krok 5)

`POST /api/intake/{id}/qty` przyjmuje opcjonalne `kind` (`exact` domyślnie, `approx`, `some`). Migracja bazy
kolejki (`db.py:23`): `ALTER TABLE intake_item ADD COLUMN qty_kind TEXT` (NULL = dokładna, jak dziś;
`some` = `qty` NULL i `qty_kind='some'`). `queue.set_qty` (`queue.py:353`) dostaje `kind`. Dwa miejsca, które
dziś wstawiają `amount=qty, instock_unknown=False` — trasa (`web.py:673-678`) i `intake_propose`
(`mcp_server.py:2251-2252`) — biorą `instock_unknown` z rodzaju; tekst dla asystenta (`mcp_server.py:1822`)
mówi „około N” albo „jest, nie liczone”. Bez `kind` wszystko działa jak dziś (stary `/hub/`).

## 5. P5.3 — dodanie od razu, asystent uzupełnia później

**Warunek po stronie strony:** nowa część (nie „Dołóż do tej”), nazwa niepusta, pudełko wybrane i dział
wybrany (albo magazyn ma jeden dział, albo wybrana kategoria — ona wyznacza dział). Inaczej zostaje
dzisiejsza droga przez kolejkę. Przycisk główny i zdanie nad nim zmieniają się w miejscu przy wpisywaniu
nazwy i zmianie działu (łatka DOM, bez przerysowania); pudełko i kategoria przychodzą z okien i tak
przerysowują stronę.

**Trasa:** `POST /api/hub/parts/direct`, multipart jak `/api/hub/parts`: `spec` (JSON: `name, section,
category, description, manufacturer, mpn, package, mount, notes, datasheet_url, shop_url, quantity, box,
supplier`, opcjonalnie `decision`) i `photos`. Nowa funkcja `manual_add.commit_direct(store, queue, reviewer,
spec, photos)`. Krok po kroku, każdy z istniejącą funkcją:

1. Sprawdzenie: ta sama walidacja co `submit_for_review` (`manual_add.py:154-178`) — wydzielona do
   `_checked(store, spec)` bez zmiany zachowania; plus wymóg nazwy, pudełka i działu → inaczej 409
   „Brakuje nazwy, działu albo pudełka” i nic nie jest zapisane.
2. Pozycja w kolejce dla numeru P i zdjęć: wydzielone z `submit_for_review` `_queue_item(...)` (`:181-201`:
   `add_photo`/`add_text`, `set_photo_note` z `review_note`, `set_qty`, `set_supplier`) — **bez**
   `request_recognition`, więc asystent nie dostaje rozpoznania.
3. Propozycja z tego, co wpisano: `ProposalStore.create(item.id, [(payload, {"action": "create"})])`
   (`proposals.py:253`). Ładunek: `name, amount, instock_unknown` (z rodzaju ilości), `category` = ścieżka
   wybranej kategorii albo — gdy jest tylko dział — `"<Dział> → Do uporządkowania"`, `mpn, description,
   note` (= uwagi), `location` = kod pudełka, `fields` (4.2), `enrich_after: true`.
4. Zatwierdzenie tą samą drogą co palec na ekranie Dodaj: `reviewer.approve(proposal.id, decision)`
   (`proposals.py:477`) → `IntakeCommitter.plan/execute` (`commit.py:542`, `:603`): deduplikacja, kategoria
   „Do uporządkowania” zakładana raz w swoim dziale przez istniejące `split_section` (`commit.py:524`, `:629`),
   zdjęcia do nowej części, stan z numerem P, zamknięcie pozycji, jedna operacja w Historii.
5. Dane od dostawcy, gdy wybrano trafienie: `picked_supplier` (`web.py:1157`) jak po zwykłym zatwierdzeniu.
6. Pola spoza zatwierdzenia: `_extra_fields` z 4.2.
7. Zlecenie dla asystenta: w `ProposalReviewer._write`, gdy ładunek ma `enrich_after` i powstała nowa
   część, nowe wywołanie zwrotne `after_direct` (jak istniejące `after_order_line`, wpięte w `reviewer()`,
   `web.py:690`) woła `assistant_jobs.ask_review(board, store, part_id, note)` (`assistant_jobs.py:41`) —
   zlecenie `review`, którego asystent ma narzędzia `part_update`, `list_categories`, `enrich_part`,
   `record_source` (`assistant_api.py:42`). Notatka: „Dodane ręcznie i od razu zapisane w magazynie.
   Uzupełnij kartę: kategoria (gdy »Do uporządkowania«), opis, numer katalogowy, datasheet, link. Nazwy,
   pudełka i ilości nie zmieniaj bez wyraźnego powodu.” + wiersze z `review_note` (do 2000 znaków). Potem
   `wake("review")` (`web.py:2392`), błąd budzenia = ostrzeżenie.

**Podobna część (409, ADR-036):** odpowiedź `{detail, similar, proposal_id}`; propozycja zostaje
oczekująca. Strona otwiera istniejące okno `prop-similar` z `id = proposal_id`; „To ta sama” / „To nowa
część” wołają dzisiejsze `POST /api/proposals/{id}/approve` z decyzją — kroki 6–7 dzieją się wtedy w tym
samym `_write`. Anulowanie okna zostawia propozycję na ekranie Dodaj (dymek to mówi).

**Odpowiedź (201):** kształt jak `run_add` (`web.py:1842`): `{part_id, label, merged, warnings, card,
batch, job, wake}`. Strona pokazuje ekran „Dodane” (`doneView`, wariant karty) z dopiskiem „Asystent
uzupełni dane”, dymek z „Cofnij” (`batch` — cofa część, stan i zdjęcia; pozycja kolejki zostaje zamknięta,
a zlecenie dla usuniętej części asystent pomija, `mcp_server.py:426`). Część scalona z istniejącą po nazwie
(`merged`) nie dostaje zlecenia.

**Dlaczego stare trasy są nietknięte:** `/api/hub/parts`, `/api/proposals/{id}/approve`,
`/api/hub/parts/{id}/stock` i `intake_commit` dostają te same dane i zachowują się tak samo; nowe gałęzie
(`fields`, `enrich_after`, `qty_kind`) działają tylko, gdy klucz jest w ładunku, a wysyła go wyłącznie hub2.
Jedyne zmiany w istniejącym kodzie to wydzielenie `_checked` i `_queue_item` (refaktoryzacja bez zmiany
zachowania) i dwa haki w `_write`.

**Testy serwera** (`tests/test_stage5_direct.py`, bez przeglądarki): część powstaje w pudełku z numerem P,
ilością i rodzajem; zdjęcia przy nowej części; brak pudełka albo działu → 409 i zero zapisów (porównanie
liczby części, pozycji, propozycji); sam dział → „Do uporządkowania” w tym dziale, drugie dodanie jej nie
dubluje; podobna część → 409 z `proposal_id`, potem zatwierdzenie z decyzją → część i zlecenie; zlecenie
`review` z notatką i budzeniem (podstawiony `wake`); `batch` cofa całość; `/api/hub/parts` dalej tylko
zakłada pozycję w kolejce (istniejące testy `test_intake_api.py`, `test_intake_commit.py` przechodzą bez
zmian); `fields` w `PATCH` i zatwierdzeniu, brak `fields` = stare zachowanie.

## 6. P5.4 — ręczne dodawanie na telefonie

Kreator pięciu ekranów (`phoneSteps` `add.js:951`, `checkStep` `:956`, nawigacja `manual-go` `:1669`,
pasek kroków `.stage`) znika. Telefon dostaje **jeden ekran**; rzadkie pola rozwijają się w miejscu.

```
390 px                                     po „Dołóż do tej” (część, którą masz)
‹ Dodaj › Ręcznie                          ‹ Dodaj › Ręcznie
┌ Nazwa ──────────────────────────┐        ┌ Nazwa ──────────────────────────┐
│ 🔍 [BC547…                    ] │        │ [▣] BC547B  #412  P233   ×20    │
│ W magazynie · 2   (wiersze)     │        │ (To inna część)                 │
│ Z katalogów  (Szukaj u dostawców)│       └─────────────────────────────────┘
│ Nazwa [BC547B NPN TO-92       ] │        ┌ Ilość ──────────────────────────┐
│ Dział [Części|Narzędzia|Modele] │        │ [Dokładna|Około|Jest] [−][ 10][+]│
│ Kategoria  Tranzystory   (Zmień)│        │ (+5) (+10) (+50)   Razem 30     │
└─────────────────────────────────┘        └─────────────────────────────────┘
┌ Ilość ──────────────────────────┐        ┌ Pudełko ────────────────────────┐
│ [Dokładna|Około|Jest] [−][ 10][+]│       │ M05/03 Tranzystory   (Zmień)(×) │
│ (+5) (+10) (+50)                │        │ [✓] Numer na torebkę P812       │
└─────────────────────────────────┘        └─────────────────────────────────┘
┌ Pudełko ────────────────────────┐
│ M05/03 Tranzystory   (Zmień)(×) │        Sztuki dojdą od razu; cofniesz.
│ Dostanie numer P812 — na torebkę│        (Dołóż i następna)   [ Dołóż ]
└─────────────────────────────────┘
(📷 Dodaj zdjęcie…)  [min][min]
▸ Więcej pól — producent, nr kat., obudowa, montaż, opis, uwagi, linki
────────── przyklejony dół ──────────
Trafi do magazynu od razu · asystent uzupełni resztę
(Dodaj i następna)      [ Dodaj do magazynu ]
```

- Bez pudełka albo działu zdanie mówi „Brakuje pudełka — część pójdzie do asystenta”, a przyciski to
  „Wyślij i następna” / „Wyślij do weryfikacji” (dzisiejsze napisy).
- „Więcej pól” to `<details>`; stan w `manual.more` (pamiętany do końca sesji), rozwija się samo, gdy
  któreś z tych pól ma wartość (np. po wyborze trafienia u dostawcy). Zdarzenie `toggle` (nie bąbelkuje)
  łapie jeden nasłuch w `hub.js` w fazie przechwytywania.
- Przyklejony dół nie może leżeć pod przyciskiem czatu ani dolnym paskiem (zasada z etapu 3B; ten sam
  test geometrii).
- Ekran „Wszystko się zgadza?” zastępuje zdanie nad przyciskami i ekran „Dodane” z „Cofnij”.
- **Komputer:** układ zostaje (formularz + podgląd z prawej, `.manual`). Zmienia się: Dział jako
  przełącznik, karta „Szczegóły” rysowana przez `partFieldsHtml(group: 'more')` (doszły dwa linki), napisy
  przycisków jak wyżej, w podglądzie wiersz „Od razu do magazynu” albo „Do weryfikacji”.
- **Klawiatura (bez zmian):** Enter w `#what` szuka u dostawców (`hub.js:1149`); Enter w innym polu wysyła
  formularz pierwszym przyciskiem w kolejności, czyli „…i następna” — zostawiamy tę kolejność, bo to szybki
  tryb „wpisz, Enter, następna”. Pudełko i dział zostają na następną część (`freshManual(keep)`).

## 7. P5.5 — „Do projektu…”

**Gdzie:** menu „⋯” karty (`MENUS['card-more']`, `card.js:309`), pozycja „Do projektu…” zaraz po
„Etykieta…” — działa też w podglądzie części otwieranym z każdego wiersza wyników. W wynikach Szukaj:
cichy przycisk „Do projektu…” w karcie „Masz to” (`topHit`, `find.js:453`) obok „Wziąłem 1” /
„Odłożyłem 1”. **Nie** dokładamy ikony do każdego wiersza `partRow` — wiersz ma być lżejszy (P6.2), a
dotknięcie wiersza i tak otwiera podgląd z tym menu.

**Okno:** piąty rodzaj w `choose.js` — `choose-project.js`, `defineChooser('project')`, okno
`choose-project`, tryb `save`. Od góry: nagłówek „Do projektu”, zdanie (nazwa części), małe pole „Ile”
(`.inp.num`, domyślnie 1, `data-nodirty`), pole szukania (`data-choose="project"`), projekty „Pomysł” i
„W budowie” (nazwa, `PR3`, stan), pod kreską pozostałe, na końcu „Nowy projekt…” (mały formularz z nazwą,
jedyny przycisk główny okna „Dodaj i wybierz”, jak w oknie kategorii). Enter = pierwszy wiersz, strzałki,
Escape — z `choose.js`.

**Zapis (bez zmian na serwerze):** `onPick` → `GET /api/hub/projects/{id}`; gdy lista ma już pozycję z tym
`part_id` → `PATCH /api/hub/projects/items/{item}` `{qty: stara + n}`, inaczej
`POST /api/hub/projects/{id}/items` `{wanted: nazwa części, qty: n, part_id}` (`web.py:2091`,
`projects.py:152`). Dubla nie robimy, bo „Zbieram części” odhacza pozycje po kolei. „Nowy projekt…” najpierw
`POST /api/hub/projects`. Dymek „Dodano do PR3 · Nazwa” z „Cofnij”: `DELETE /api/hub/projects/items/{id}`
albo przywrócenie starej ilości. Projekty nie są w Historii (brak `batch`), więc `choose.js` dostaje drobną
zmianę: tryb `save` z `opts.undo` i bez `out.batch` → `undoLocal` (`core.js:511`).

## 8. Spis zgodności (`docs/zgodnosc-hub2-celowe.json`)

Wpisy tylko dla nazw, które zna stary `/hub/` (sprawdzone grepem w `pwa/hub/`); nazwy istniejące tylko
w hub2 znikają bez wpisu, chyba że `scripts/parity_hub2.py` je zgłosi.

| Typ | Nazwa | Status | Propozycja | Co w zamian |
|---|---|---|---|---|
| action | `manual-go` | usunięta celowo | P5.4 | jeden ekran, „Więcej pól” |
| action | `manual-qkind`, `manual-step`, `manual-set` | usunięta celowo | P5.2 | radia `qkind`, `qty-step` |
| action | `q-kind` | usunięta celowo | P5.2 | radia `qkind` |
| action | `q-save` | zmieniona celowo | P5.2 | `replaced_by: card-qty` (formularz) |
| action | `thing-qty` | usunięta celowo | P5.2 | `qty-step` + zapis formularzem `thing-qty` |
| form | `thing-qty` | zmieniona celowo | P5.2 | rodzaj ilości, napis „Zapisz” zamiast ikony |
| form | `manual`, `prop-edit`, `fields` | zmieniona celowo | P5.1 | wspólne pola (nazwy `description`, `notes`) |
| i18n | `manual.step_of`, `manual.check_title`, `manual.check_kicker`, `manual.check_hint`, `manual.check_existing`, `manual.change`, `manual.nothing_more`, `manual.to_check`, `manual.next`, `manual.photos_n`, `manual.name_first` | usunięta celowo (o ile grep nie znajdzie innego użycia) | P5.4 | ekran jednej strony |
| i18n | `thing.qty` „Ilość sztuk”, `thing.qty_save` | usunięta celowo | P5.2 | `card.quantity`, `card.save` |
| i18n | `manual.step.what/qty/where/details` | zmieniona celowo | P5.4 | bez numerów: „Nazwa”, „Ilość”, „Pudełko”, „Więcej pól · opcjonalne” |

Nowe akcje i okna (bez wpisu, bo nowe): `pf-cat-pick`, `qty-step`, `card-qty`, `to-project`,
`choose-project`, `ch-proj-new`. Nowe napisy (PL i EN razem): `pf.more`, `qty.kind`, `manual.save_direct`,
`manual.save_direct_next`, `manual.direct_hint`, `manual.review_hint`, `manual.done_direct`,
`manual.save_existing`, `manual.save_existing_next`, `card.to_project`, `choose.project.*`,
`find.to_project`. Wersja hub2: 222.

## 9. Kolejność prac

Każdy krok to osobny commit z własnym plikiem testów (Chromium na serwerze tymczasowym z danymi próbnymi,
1440×900 i 390×844, jak `tests/test_hub2_stage4_cat.py`: część statyczna — stare nazwy zniknęły, napisy
w obu językach, brak `prompt()` — i przeglądarkowa, z przechwyceniem żądań zapisu i porównaniem z dzisiejszymi).

| Krok | Co | Testy |
|---|---|---|
| 1 | `part-form.js` + `qty.js` + CSS (radia z fokusem, `:has`), `data-changed` w `sheetDirty` | `test_hub2_stage5_form.py`: rysowanie wszystkich pól, rozmiary pól = przycisków, klawiatura w przełącznikach, strażnik przy zmienionej kategorii |
| 2 | Karta: „Edytuj pola” na komponencie, blok „Ilość” na `qtyControl` + `card-qty` | `test_hub2_stage5_card.py`: to samo żądanie `POST …/parts/{id}` i `…/quantity` co dziś; „Wziąłem 1” w tym samym miejscu (pozycja względem chipa i zdjęcia); Enter zapisuje |
| 3 | Propozycja: komponent + kontrolka; serwer: `fields`, `_extra_fields` (najpierw test „producent ginie”) | `test_stage5_fields.py` (serwer), `test_hub2_stage5_prop.py`: szkic przeżywa okno kategorii, miejsca, ujęcie i tester; „Zapisz i zatwierdź”; podobna część dalej otwiera `prop-similar` |
| 4 | Ręczne dodawanie: komponent, kontrolka, jeden ekran na telefonie | `test_hub2_stage5_manual.py`: te same żądania `/api/hub/parts` i `…/stock`; zapamiętane pudełko i dział; dostawcy (Enter w `#what`); brak `.stage` i `manual-go`; przyklejony dół nie pod czatem |
| 5 | Rzecz z kolejki: kontrolka; serwer `qty_kind` | `test_stage5_qty_kind.py` (serwer: bez `kind` jak dziś, z `kind` w propozycji i w `intake_propose`), `test_hub2_stage5_thing.py` |
| 6 | P5.3 serwer: `/api/hub/parts/direct`, `after_direct` | `test_stage5_direct.py` (rozdz. 5) |
| 7 | P5.3 strona: warunek, napisy w miejscu, ekran „Dodane”, 409 → `prop-similar` | `test_hub2_stage5_direct.py`: obie drogi zależnie od pól, „Cofnij”, ten sam kształt `spec` |
| 8 | P5.5: `choose-project.js`, menu karty, „Masz to”; `undoLocal` w trybie `save` | `test_hub2_stage5_project.py`: nowa pozycja z `part_id`, druga raz = większa ilość, „Nowy projekt…”, „Cofnij” |
| 9 | Spis zgodności, napisy, wersja 222, wpis w dzienniku planu | `scripts/parity_hub2.py` „Bez błędów”, pełny przebieg testów |

## 10. Decyzje i sprzeczności z ADR

Decyzje podjęte tutaj (każda z powodem):

1. **Dział jako przełącznik na radiach**, nie lista — działów jest 3–4, jedno dotknięcie i strzałki z klawiatury.
2. **Pudełko i zdjęcia zostają poza `partFieldsHtml`** — w każdym miejscu znaczą co innego (id, kod, zapis od razu), a okna są już wspólne z etapu 4.
3. **Rodzaj ilości w radiach**, nie w stanie strony — strażnik zmian, `keepTyped` i klawiatura działają bez kodu.
4. **Karta bez skrótów „+5”** — tam poprawia się policzoną liczbę, a rząd ma zostać jedną linią obok „Wziąłem 1”.
5. **Rzecz z kolejki zapisuje ilość jednym „Zapisz”**, nie po każdym ±; „Rozpoznaj” zapisuje zmienioną sama.
6. **P5.3 idzie przez propozycję i `approve`**, a nie przez nowy zapis — „zero drugiej ścieżki zapisu” z ADR-021 zostaje, a deduplikacja, numer P, zdjęcia i Historia działają tak samo.
7. **Sam dział bez kategorii → „Do uporządkowania” w tym dziale** — część bez kategorii trafiałaby do pierwszego działu (`store/sqlite.py:477-481`), więc narzędzie pokazałoby się jako część; zbiorcza kategoria jest też listą do przejrzenia.
8. **Dodatkowe pola propozycji w kluczu `fields`** — tylko hub2 go wysyła, więc zatwierdzenia starego interfejsu i asystenta zostają takie same.
9. **Okno projektu jako piąty rodzaj `choose.js`** — dostaje za darmo powrót, klawiaturę, blokadę podwójnego dotknięcia i „Cofnij”.
10. **Bez dubli na liście projektu** — ta sama część drugi raz zwiększa ilość istniejącej pozycji.
11. **„Do projektu…” w wynikach tylko w „Masz to” i w podglądzie**, nie w każdym wierszu — wiersz ma się odchudzać (P6.2).

Sprzeczności z wcześniejszymi ustaleniami (do nowego ADR):

| Ustalenie | Co mówi | Co zmienia etap 5 |
|---|---|---|
| `PLAN.md`, „Krok U3 — poprawka po uwagach Piotra” (2026-11-16) i nagłówek `manual_add.py` | nowa część dodana ręcznie zawsze idzie do weryfikacji asystenta | przy nazwie, dziale i pudełku trafia do magazynu od razu; asystent dostaje zlecenie uzupełnienia (P5.3, przyjęte w planie 2026-11-24) |
| ADR-021 | nic nie trafia do magazynu bez propozycji zatwierdzonej przez człowieka | propozycję tworzy i zatwierdza od razu wysłanie formularza przez człowieka; zatwierdzenie dalej robi `IntakeCommitter` |
| ADR-044 | kategoria należy do działu; brak „zbiorczych” kategorii | jedna kategoria „Do uporządkowania” w każdym dziale, zakładana przy pierwszym użyciu |
| ADR-045 | cztery wspólne okna wyboru | piąte: projekt |

Pytań do Piotra nie zostawiam. Do obejrzenia po wdrożeniu: czy „Do uporządkowania” to dobra nazwa i czy
jeden ekran na telefonie nie jest za długi przy rozwiniętych wynikach dostawców.

## 11. Ryzyka

- `:has()` w CSS: działa w Chromium i Safari 15.4+; starszy telefon pokazałby liczbę także przy „Jest”
  (zapis i tak wysyła `n: null` przy `some`, więc dane się nie psują).
- Strona karty (nie okno) przy przerysowaniu traci niezapisany rodzaj ilości — tak samo jak dziś traci
  wpisaną liczbę; nie pogarszamy, ale też nie naprawiamy.
- Podobna część przy P5.3 zostawia oczekującą propozycję, gdy człowiek zamknie okno — widoczna na Dodaj.
- Wydzielenie `_checked` i `_queue_item` z `submit_for_review` dotyka ścieżki używanej przez stary
  interfejs i serię (`series_row`) — chroni to pełny przebieg istniejących testów przed i po.
- Znane chwiejne testy z etapu 4 (`test_hub2_stage4_cat.py`, „nowa kategoria w dziale”) mogą się
  powtórzyć, bo okno kategorii dostaje nowych wołających.

## Jak to zbudowano (kroki 1 i 2, 2026-11-26)

- **`readPartFields` nie przycina tekstów.** Projekt mówił „teksty przycięte”; zostawiłem tekst tak, jak
  jest w polu, bo karta porównuje i wysyła go bez przycinania — inaczej żądanie `POST
  /api/warsztat/parts/{id}` nie byłoby bajt w bajt takie jak dotąd. Przycina wołający, gdy chce.
- **Szkic karty to tylko to, co przychodzi z okna kategorii** (`sheet.draft` z `category`, `section`),
  nałożone na wartości karty. Resztę wpisanych pól oddaje `keepTyped`, jak w etapie 4. Gdy okno
  kategorii zmienia dział, `pf-cat-pick` usuwa z oddawanych wartości wpisany wcześniej dział — inaczej
  `putBack` zaznaczyłby z powrotem stary dział obok kategorii z innego.
- **Karta: kontrolka ilości bez skrótów, bez ± i bez zdania „Nie liczysz…”** (`chips`, `stepper`, `hint`
  wyłączone). Pole liczby zachowało `id="qn"`. „Kończy się” jest przyciskiem `type=button` w tym samym
  formularzu, na końcu rzędu.
- **Zmiana działu bez wybrania kategorii tego działu** w „Edytuj pola”: „Zapisz” nie wysyła nic i pokazuje
  dymek „Wybierz kategorię” (`choose.cat.required`). Dział części wynika z kategorii, więc sam dział nie
  ma czego zapisać.
- **Grupa radiów ma wysokość pola** (44 px na palcu, nie 50 px): ogólna reguła `label:has(>input[type=radio])
  {min-height:44px}` jest wyłączona tylko w `.qtyc` i w polu działu. Obrót w ustawieniach kamery i
  przełącznik PL/EN wyglądają jak przedtem (test porównuje wymiary i kolory zmierzone przed zmianą).
- **Kolejność pól na karcie:** notatki przy pudełkach stoją teraz po linkach (przed „Datasheet nie
  dotyczy”), bo wspólne pola kończą się linkami.
- **Spis zgodności:** `q-save` ma status „usunięta celowo”, nie „zmieniona celowo” — automat przyjmuje w
  `replaced_by` tylko czynność, a zastępcą jest formularz `card-qty`.
- `sectionChanged` zastąpi `manualCategoryChanged` dopiero w kroku 4 (ręczne dodawanie ma jeszcze listę).

## Jak to zbudowano (krok 3, strona, 2026-11-26)

- **Producent idzie dwa razy:** jak dotąd jako `manufacturer` na górze ładunku (gdy się zmienił) i
  w `fields` razem z obudową, montażem i linkami. `fields` jest wysyłane w całości (pięć kluczy), gdy
  zmieniło się którekolwiek z nich — serwer podmienia słownik, nie scala go.
- **Ilość:** zmieniona liczba albo rodzaj wysyła `amount`, `instock_unknown` i `bucket: ''` (także przy
  zmianie samej liczby w ilości dokładnej — dawniej szło samo `amount`). Puste pole przy „Dokładna” /
  „Około” niczego nie zmienia, jak dawniej puste `amount`.
- **Kategoria zapisana samą nazwą** („Moduły”) wraca przy pierwszym zapisie jako „Dział → Nazwa”, bo pole
  trzyma etykietę znanej kategorii — tak było przed etapem 5, zostawione bez zmian (test to pilnuje).
- Okno kategorii propozycji to wspólne `pf-cat-pick`; rejestr formularza podaje mu wiersz „Proponowana”
  (tekst asystenta) i bieżącą kategorię odczytaną z etykiety (`current`). Zmiana działu zdejmuje kategorię
  także wtedy, gdy pole trzyma etykietę, nie numer.
- Zmienione pudełko w szkicu oznacza pole `data-changed`, więc Escape pyta przed zamknięciem.

## Jak to zbudowano (krok 4, 2026-11-26)

- **Dział w ręcznym dodawaniu ma żeton „Asystent”** (wartość pusta) przed działami — odpowiednik
  pierwszego wiersza dawnej listy „Niech asystent zaproponuje”. Wybór „Asystent” nie zdejmuje kategorii.
- **Enter w polu formularza** naciska teraz pierwszy przycisk wysyłania („…i wpisz następną”). Dotąd
  przechwytywały go przyciski listy wyników bez `type` („Szukaj u dostawców”, trafienie dostawcy, „Dołóż do
  tej”, przycisk ilości w wierszu części) — rozdział 6 opisywał to zachowanie jako dzisiejsze, a tak nie
  było. Te przyciski mają teraz `type="button"` (także `.prow-q` we wspólnym `partRow`, core.js). Enter
  w „Co to jest?” dalej pyta dostawców.
- **Napisy przycisków zależą od drogi** (`submitPath()`): część, którą masz — „Dołóż i wpisz następną” /
  „Dołóż” (nowe klucze `manual.save_existing*`); nowa — jak dotąd. Zdanie nad przyciskami to dawne
  zdania ekranu „Wszystko się zgadza?” (`manual.check_hint`, `manual.check_existing`). Krok 7 dopisze
  w `submitPath()` drogę `direct` i jej napisy.
- **Przyciski na telefonie** stoją w istniejącym pasku `.actbar` (nad dolnymi zakładkami; przycisk czatu
  przesuwa się nad pasek tą samą regułą co w Odzysku). Na komputerze pasek nie istnieje (`display:contents`).
- **„Razem N w tym pudełku”** zmienia się w miejscu przy wpisywaniu liczby i zmianie rodzaju
  (`manualLive()`), bez przerysowania.
- Pola tekstowe wspólnego formularza nie mają atrybutu `type` (domyślnie tekst), jak dawne pola
  ręcznego dodawania; karta miała `type="text"` — bez różnicy w działaniu.
- Klucze, których już nic nie używa (ekran sprawdzenia, kroki kreatora, `manual.some_hint`), są usunięte
  z plików tekstów, z wpisami w spisie zgodności.

## Jak to zbudowano (krok 5, strona, 2026-11-26)

- Ilość rzeczy z kolejki to wspólna kontrolka w formularzu `thing-qty`: rodzaj, liczba (od 1), ±, skróty,
  „Zapisz” (napis zamiast ikony ✓) i Enter. Pusta liczba przy „Dokładna” / „Około” = „nie podano”
  (`qty: null`), „Jest” = `{qty: null, kind: 'some'}`. Nad kontrolką zostaje zdanie o zapisanej ilości
  („12 szt.”, „~40 szt.”, „Jest”, „nie podano — agent policzy ze zdjęcia”).
- „Rozpoznaj” najpierw zapisuje ilość, jeśli w polu jest zmiana (porównanie z narysowaną wartością),
  i dopiero potem zleca rozpoznanie; nieudany zapis ilości zatrzymuje zlecenie.
- „Około” zaczyna od 10, jak w ręcznym dodawaniu.
- Krótki skrót („+5”) ma na palcu szerokość co najmniej 44 px (`.qtyc .chip-btn`), bo test pól dotyku
  z etapu 3B wymaga 44 px; poprawka dotyczy też ręcznego dodawania i propozycji z kroków 3–4.
- Skrypt pomiaru przycisków (`scripts/buttons_hub.py`): bez `q-kind` i `manual-go`; zamiast ekranów
  kreatora jeden pomiar „więcej pól” na telefonie.

## Jak to zbudowano (krok 7, 2026-11-26)

- **Trzy drogi w `submitPath()`:** `existing`, `direct` (nazwa — z pola „Nazwa” albo z „Co to jest?” — pudełko
  i dział znany) oraz `review` (dzisiejsza kolejka, to samo żądanie co dotąd). Dział jest „znany”, gdy
  wybrano żeton działu, wybrano kategorię albo magazyn ma jeden dział; przy jednym dziale strona sama
  wpisuje jego id do `spec.section` (serwer wymaga działu albo kategorii).
- **Łatka w miejscu:** `patchSubmitBar()` zmienia napisy obu przycisków, zdanie nad nimi (`#manual-path`)
  i wiersz podglądu (`#manual-mode`, tylko komputer). Woła ją `manualLive()` (pole „Nazwa” dostało
  zdarzenie `input` w `hub.js`, obok pola ilości), `onWhatInput` i `patch` formularza (zmiana żetonu
  działu). Pole nazwy nie jest przerysowywane, więc fokus zostaje.
- **Zdanie, gdy brakuje danych:** „Brakuje {co} — część pójdzie do asystenta” (nazwy, pudełka, działu,
  łączone „ i ”). Zastąpiło ono dawne `manual.check_hint` na tej ścieżce; klucz jest usunięty z plików tekstów (wpis w spisie zgodności, P5.3).
- **Odpowiedź 201:** `finishDirect()` — `replaceRow(card.row)`, `undoToast` z `batch`, ekran „Dodane”
  z dopiskiem „Asystent uzupełni dane” (nie przy `merged`) albo świeży formularz z pudełkiem i działem.
- **Podobna część (409):** okno `prop-similar` z `proposal_id`; nazwa idzie w `sheet.name`, bo propozycji nie
  ma na liście ekranu Dodaj. Przyciski wołają istniejące `approve()`; gdy odpowiedź ma `direct` i strona
  to wciąż ręczne dodawanie (`pendingHere`), kończy ją `finishDirect()` (ten sam ekran i dymek).
  Zamknięcie okna (`hooks.sheetClosing` wołane z `closeTop` w `hub.js`) daje dymek „Czeka na ekranie Dodaj”.
- **Odstępstwa:** zdarzenie `sheetClosing` nie obejmuje zmiany strony przy otwartym oknie (wtedy bez dymka;
  propozycja i tak czeka na ekranie Dodaj, a zatwierdzona stamtąd idzie zwykłą drogą).
- **Poprawka po kroku 8:** zamknięcie okna `prop-similar` bez odpowiedzi czyści formularz jak „Dodaj i wpisz
  następną” (`freshManual`: zostaje pudełko i dział, znikają nazwa, pola i zdjęcia), bo część żyje już na
  ekranie Dodaj. Wcześniej formularz trzymał wszystko i drugie wysłanie tworzyło drugą oczekującą propozycję
  (z ponownie wysłanymi zdjęciami).

## Jak to zbudowano (krok 8, 2026-11-26)

- **Okno:** `pwa/hub2/choose-project.js`, piąty rodzaj `choose.js` (`defineChooser('project')`, okno
  `choose-project`, tryb `save`). Wołają je karta („⋯” → „Do projektu…” zaraz po „Etykieta…”, więc także
  podgląd części) i karta „Masz to” w Szukaj (cichy przycisk obok „Wziąłem 1” / „Odłożyłem 1”); oba przez
  akcję `to-project` z numerem części. Wiersze wyników nie dostały nic.
- **Lista projektów** idzie z `loadProjects()` z `projects.js` (to samo żądanie, którego używa ekran
  Projekty); okno rysuje się od razu z tym, co jest, i jeszcze raz po odpowiedzi. Szukanie obejmuje nazwę i
  kod („PR3”). „Pomysł” i „W budowie” są na górze, pod kreską `hr.hr` reszta.
- **Zapis:** `GET /api/hub/projects/{id}` → pozycja z tym `part_id` dostaje `PATCH {qty: stara + n}`, inaczej
  `POST …/items {wanted, qty, part_id}`. Id nowej pozycji wyznacza różnica list przed i po. „Nowy projekt…”
  zapamiętuje utworzony projekt na czas okna, żeby nieudane dodanie pozycji nie zrobiło drugiego projektu
  przy ponowieniu.
- **„Cofnij”:** `choose.js` w trybie `save` z `opts.undo` i bez `out.batch` woła `undoLocal`. Usuwa nową
  pozycję albo przywraca starą ilość. Projekt założony z okna zostaje; mówi o tym dymek („Nowy projekt
  zostaje po „Cofnij””).
- **Odstępstwa od projektu:** (1) przycisk w „Masz to” nie ma ikony (cichy, sam napis), bo wiersz przycisków
  jest już pełny; (2) pozycja menu ma ikonę `plus`, bo nie ma osobnej ikony „projekt”; (3) po zapisie
  odświeża się tylko lista projektów (`loadProjects()`), strona projektu ładuje się przy wejściu, więc nic
  więcej nie trzeba odświeżać; (4) brak zmian w spisie zgodności — `scripts/parity_hub2.py` niczego nie zgłosił
  (nazwy `to-project`, `choose-project*` i `choose.project.*` istnieją tylko w hub2).
