# Czat widzi to, co człowiek — zasięg czatu w hub2 (etap 8A: P8.5, P8.10, P8.12, P8.13)

Projekt spisany przed pierwszą zmianą kodu. Dotyczy tylko silnika czatu przez API
(`bom_agent/chat.py`, `bom_agent/chat_actions.py`) i okienka `pwa/hub2/chat.js`. Stary interfejs
`pwa/hub/` się nie zmienia, a zmiany na serwerze są dopiskami.

## 1. Co się stało 26.11 i dlaczego (przyczyny z dowodami)

Wiersze rozmów sprawdzone w `192.0.2.63:/opt/bom/agent/data/hub.db`, tabela `chat_message` (tylko odczyt):
10:42 UTC „p1193 zrobiłem zdjęcie…”, 11:25 „pudełko K05…”, 11:49 „/odzysk Z345”. Których narzędzi
model wtedy użył, nie wiadomo, bo hub nie zapisuje nazw wywołanych narzędzi (`chat_usage` ma tylko
tokeny). Przyczyny niżej wynikają z kodu i z treści odpowiedzi.

### 1.1. „K05 nie istnieje”

- Czat nie ma żadnego narzędzia, które wypisuje pudełka. `READ_TOOLS` (`chat.py:76-80`) to narzędzia
  o częściach i projektach. Jedyne, co mówi o pudełkach, to `inventory_digest(scope=…)`.
- `inventory_digest` buduje zrzut **wyłącznie z części** (`digest.py:363-367` → `build_digest`).
  Zakres „K05” filtruje części, których stan leży w miejscu o kodzie zawierającym „k05”
  (`digest.py:198-204`, `:218-221`). Puste pudełko nie ma części, więc wynik to sam nagłówek i zdanie
  „Magazyn pusty albo zakres nic nie objął.” (`digest.py:337-338`). Model wywnioskował z tego, że
  pudełka nie ma; jego odpowiedź mówi wprost „a przynajmniej nie widzę w nim żadnych części”.
- Pudełko istniało: `location` id 720 „K05 KARTON PROJEKTU IC-TESTER”, kod `K05`
  (`store/types.py:100-110`, pierwszy wyraz nazwy jest kodem). Oznaczenie jako pudełko projektu
  powstało dopiero 20:37, więc w chwili pytania było to zwykłe puste pudełko.
- Co działało, a czego model nie mógł użyć: link `[[box:K05]]` sprawdza kod na pełnej liście miejsc
  (`chat.py:660-671`, `store.list_locations()`), a `find_location` w akcjach też widzi puste pudełka
  (`chat_actions.py:437-472`). Oba są jednak osiągalne dopiero przy pisaniu odpowiedzi albo karty,
  nie przy czytaniu.
- Druga część tej samej odpowiedzi („podaj numery LCSC”) ma tę samą przyczynę: zamówienie żyło
  w kolejce `intake_item` (id 507, `order_ref` WM2611160869, 94 propozycje linii z numerami LCSC),
  a czat nie ma narzędzia do kolejki ani do zamówień.

**Poprawka u przyczyny:** (a) `inventory_digest` z zakresem, który jest kodem istniejącego miejsca,
mówi o samym miejscu także wtedy, gdy jest puste (dopisek w `mcp_server.inventory_digest`, bo tam jest
dostęp do `list_locations`); (b) nowe narzędzie `boxes` (pkt 3.2) i rozpoznawanie kodów (pkt 3.4);
(c) zdanie w instrukcji, że puste pudełko istnieje i że „nic w zrzucie” nie znaczy „nie ma pudełka”.

### 1.2. „P1193 nie ma w magazynie” i „Z345 nieznane”

- Numer P szukany jest tylko na torebkach części przyjętych do magazynu: `_find_part`
  (`mcp_server.py:178-181`) porównuje z `part.labels`, a zrzut z zakresem „P…” robi to samo
  (`digest.py:200-201`). Rzecz w kolejce ma numer w `intake_item.label_no`, a funkcja
  `IntakeQueue.get_by_label` (`intake/queue.py:423-433`) istnieje, ale czat jej nie woła. Uwaga:
  numer P to licznik, nie numer pozycji — P1193 to pozycja kolejki **842** (sprawdzone na `192.0.2.63`).
- „Z345” i „K05” mają kształt numeru sztuki (litera + liczba, `units.py:20-21`; zakazana jest tylko
  litera P), więc `_find_part` szuka sztuki „Z345” (`mcp_server.py:182-188`) i nic nie znajduje.
  Zdjęć stołu czat nie zna w ogóle, choć hub trzyma ich kopię z opisem i stanem odzysku
  (`camera_photos.py:213-224`, `PhotoStore.meta`; np. `Z345.json` ma `recovery.status`
  i `candidates`). W chwili pytania (11:49 UTC) Z345 czekało na analizę; przeanalizowane 11:51 UTC.
- Do tego instrukcja podsuwa zmyślone kody: „A/A3”, „A/A3/07” (`chat.py:285`, `:291`) i opis
  parametru `box` w akcjach (`chat_actions.py:246`). Stąd „Podaj inny kod (pudełko, np. A/A3…)”.

### 1.3. Jak dziś działa analiza odzysku

- Płytkę oznacza program stanowiska (`hobbylab-bench` na `192.0.2.170`, wcześniej Kadr):
  `POST recovery/<id>/request?board=…` ustawia `recovery.status = 'waiting'`
  (`docs/16-kadr-funkcje.md:629-630`). Hub przekazuje te wywołania przez
  `/api/hub/modules/camera/call/…` (`web.py:3026-3070`, przekaźnik `app.state.benches.relay`).
- Samą analizę robi **tylko** sesja Claude Code ze skillem `/odzysk` (`~/.claude/skills/odzysk/SKILL.md`
  na `192.0.2.19`): czyta zdjęcie, wysyła kandydatów `POST recovery/<id>/candidates`
  (`docs/16-kadr-funkcje.md:658`). Ekran pokazuje polecenie do skopiowania (`cam-recovery.js:145-148`).
- Nie ma rodzaju zlecenia „odzysk”: `KINDS` silnika subskrypcyjnego (`assistant.py:36`) i `KIND_TOOLS`
  silnika API (`assistant_api.py:36-45`) go nie znają. Na serwerze nie ma więc funkcji, którą mógłby
  wywołać przycisk „Zleć analizę”, i żaden silnik takiego zlecenia nie podejmie.

**Wniosek (decyzja koordynatora 2026-11-26):** powstaje nowy rodzaj zlecenia `recovery` dla
silnika API (pkt 11). Przycisk „Zleć analizę” na ekranie Odzysku i karta czatu `analyse_board`
wołają jedną funkcję `assistant_jobs.ask_recovery`, a zlecenie podejmuje silnik API hubu.
Polecenie `/odzysk Z345` w sesji Claude Code działa dalej jak dotąd, obok.

### 1.4. Funkcje, których używają ekrany (do ponownego użycia w akcjach)

| Czynność na ekranie | Adres | Funkcja serwera | Cofnij dziś |
|---|---|---|---|
| Poprawka pól karty propozycji | `PATCH /api/proposals/{id}` (`web.py:1334-1345`) | `ProposalStore.edit` (`intake/proposals.py:480-526`) | brak w Historii; ekran zapisuje poprzednią wartość i pisze ją z powrotem |
| Miejsce rzeczy codziennej | `POST /api/intake/{id}/location` (`web.py:814-840`) | `IntakeQueue.set_location_hint` | jak wyżej (`add.js:1560-1600`) |
| Miejsce linii zamówienia | `PATCH /api/proposals/{id}` `{location}` | `ProposalStore.edit` | jak wyżej (`add.js:603-630`) |
| Rozpoznaj ponownie ze wskazówką | `POST /api/intake/{id}/reanalyse` (`web.py:1454-1465`) | `ProposalReviewer.reanalyse` (`proposals.py:918-934`) + `wake("recognize")` | **brak**: czekające propozycje zostają odrzucone na stałe |
| Paczka przyszła | `POST /api/intake/{id}/delivery` (`web.py:492-502`) | `IntakeQueue.set_delivery` (`queue.py:630-639`) | ten sam adres z `in_transit` |
| Jedno miejsce dla zamówienia | `POST /api/intake/{id}/order-place` (`web.py:504-538`) | `ProposalStore.set_item_locations` (`proposals.py:528-569`) | ten sam adres z `restore: previous` |

Żadna z tych zmian nie przechodzi przez historię magazynu (to baza kolejki, nie magazyn), więc
nie będzie jej w ekranie Historia. Cofnięcie karty czatu robi to samo co „Cofnij” w dymku ekranu.
Akcje dostają te obiekty przez `ChatEngine.job_deps` (`web.py:2936-2939`), dopisując klucze
`queue`, `proposals`, `reviewer`, `place_hints`, `camera_photos`, `assistant`, `bench_relay`.

## 2. Zasady projektu

1. Mało narzędzi, krótkie opisy po angielsku: każdy opis jest płacony w stałej części polecenia.
2. Stała część polecenia (instrukcja + lista narzędzi) jest taka sama dla każdego poziomu i każdej
   tury; znacznik pamięci podręcznej zostaje na ostatnim narzędziu (`chat.py:399-405`). Nic z żywego
   magazynu nie trafia do instrukcji ani do opisów narzędzi.
3. Prawdziwe kody pojawiają się tylko w wynikach narzędzi i w notce ekranu danej tury.
4. Każde narzędzie ma sztywne limity i przy braku wyniku wymienia rodzaje, które sprawdziło.
5. Akcje wołają te same funkcje co ekrany (tabela 1.4), bez drugiej kopii logiki.

## 3. Narzędzia do czytania (bez potwierdzenia)

Nowy moduł `bom_agent/chat_read.py`. Narzędzia są tylko dla czatu (nie trafiają do serwera MCP),
mają ręcznie napisane schematy i dostają zależności z `job_deps`. W `tool_defs()` stoją po
`READ_TOOLS`, przed `escalate`; `propose_action` zostaje ostatnie z `cache_control`.

### 3.1. `hub_lookup(query: str, page: int = 1)`

Opis dla modelu: *"Find what a code or words mean in the hub outside the stocked parts: things
waiting in the Add queue (P numbers), orders (own name, shop, order number), boxes and compartments
(empty ones too), bench photos (Z…). Also says when a code is a stocked part. Use it before saying
something does not exist."*

Kolejność rozpoznawania kodu (każdy pasujący rodzaj jest podany, nie tylko pierwszy):
`#126` część; `P1193` torebka części na stanie **i** rzecz w kolejce (`get_by_label`); `item 842`
pozycja kolejki po numerze; `Z345` zdjęcie stołu; `M19/07`, `K05` miejsce (`match_location`);
litera+liczba także sztuka (`A5`); `WM2611160869` i słowa — zamówienia (nazwa, sklep, `order_ref`).
Słowa bez kodu: rzeczy w kolejce (nazwy propozycji, notatka), zamówienia, nazwy pudełek.

Limity: najwyżej 8 wierszy na rodzaj przy szukaniu słowami; jedna rzecz dokładnie — szczegóły;
linie zamówienia po 20 na stronę (`page`); cały wynik do 4000 znaków (resztę obcina `cap_blocks`).

Stan rzeczy w kolejce, ta sama reguła co ekran (`add.js:299-309`, `:720-735`):
`waiting` (czeka, rozpoznania nie zlecono), `recognition asked HH:MM` (zlecone; gdy trwa przebieg
`recognize`, dopisek „a recognition round is running since HH:MM”), `proposals waiting`, `done`
(z powstałymi częściami), `rejected`. Hub nie wie, którą rzecz przebieg właśnie bierze — tekst mówi
tylko to, co wiadomo.

Miejsce przy propozycji: `chosen` (wybrane przez człowieka: `payload.location` albo `location_hint`),
`assistant` (`box_hint`), `known` (ta sama część już leży — `known_place`), `substitute` (zastępcze
z `place_alternatives`, gdy propozycja asystenta jest pełna albo z innego działu). Zastępcze liczy
dziś zamknięta funkcja `add_slot_hints` w `web.py:1143-1233`; dostaje się ją przez `job_deps`
(`place_hints`), więc wynik jest ten sam co na karcie i korzysta z tej samej pamięci podręcznej.

Przykład (stan z 10:42 UTC):

```
P1193 — a thing in the Add queue, NOT in stock yet [[item:P1193]]
  queue item 842 · photo, 2 shots · added 26.11 11:40
  state: recognition asked 11:42; a recognition round is running since 11:42
  place: chosen M19/01 · assistant's box: M19 PRZEŁĄCZNIKI MAŁE
  proposals: none yet
  photos: show_photo("P1193") (careful model)
also checked: stocked parts (no bag P1193)
```

Przykład zamówienia (stan z 11:25 UTC):

```
ORDER [[order:507]] "SCLC - zmaoiwnei do iC-TESTER" · LCSC · no. WM2611160869
  parcel: in transit · lines: 94 waiting, 0 approved, 0 rejected
  place for the whole order: not set (76 lines have the assistant's box, 18 none)
  lines 1–20 of 94 (page=2 for more):
   line 10231 · C2040 · RP2040 · x2 · assistant M21
   line 10232 · C14663 · 10µF 0805 · x50 · known C07/03
   …
```

Przykład pudełka i zdjęcia:

```
BOX [[box:K05]] "K05 KARTON PROJEKTU IC-TESTER" · carton, no compartments · EMPTY (0 parts)
BENCH PHOTO [[photo:Z345]] · 26.11 12:48 · table camera, from above · note: —
  recovery board "avid1 lewa — karta wejść/wyjść wideo i audio Avid (2003)…" · waiting for analysis
  candidates: none yet · image: show_photo("Z345")
```

Brak wyniku:

```
"Q77": nothing found. Checked: parts (#id, bag P-numbers), units, Add queue (P numbers, item
numbers, names), orders (name, shop, number), boxes and compartments (empty ones too), bench photos (Z…).
```

### 3.2. `boxes(query: str = "", only_empty: bool = False)`

Opis: *"Every box of the inventory, empty ones too: code, name, kind (compartments or not, project
box and its project), how full. Filter by code letters or words."*

Wiersz: `M19 "M19 PRZEŁĄCZNIKI MAŁE" · 3×5 compartments, 11/15 used · 23 parts`, `K05 "K05 KARTON
PROJEKTU IC-TESTER" · carton · project box of IC-Tester (PR5) · empty`. Bez zapytania: liczby
(101 pudełek, 683 miejsc, 13 pustych — stan `192.0.2.63`), lista pustych i pudełek projektu, potem pierwsze
40 pudełek po kodzie z dopiskiem „narrow with query”. Limity: 40 wierszy, 4000 znaków. Przegródki
odzysku są jednym wierszem zbiorczym („Odzysk: 2 boxes, 9/30 slots taken”). Pełność liczy ta sama
funkcja co „wolne przegródki” w `Place.check` (`chat_actions.py:509-518`).

### 3.3. `show_photo(what: str)` — jedyne narzędzie z obrazami

Opis: *"Show the photos of a queue thing (P1193, item 842), an order line's own photo (line 10231)
or a bench photo (Z345) as images, with a short text header."*

Obrazy przez `prepare_for_agent` (`intake/images.py:50`, dłuższy bok 1568 px), najwyżej 3 obrazy na
wywołanie (ok. 1800–2200 tokenów każdy). Zdjęcie stołu: cały kadr plus tekst z kandydatami odzysku
(K1… z nazwą i polem siatki). Źródło zdjęcia stołu: kopia hubu (`PhotoStore`), bo działa też przy
wyłączonym stanowisku.

### 3.4. Rozpoznanie kodów z wiadomości w notce ekranu (zero wywołań)

Rekomendacja: **oba** — narzędzie `hub_lookup` dla słów i szczegółów oraz rozpoznanie kodów przez
serwer. W `ChatEngine.prepare` funkcja `chat_read.codes_note(text)` wyłuskuje z wiadomości do 5 kodów
(`#\d+`, `P\d+`, `Z\d+`, `[A-Z]{1,2}\d{1,3}(/\d{1,3})*`, numery zamówień `[A-Z]{2}\d{8,}`; bez
względu na wielkość liter, bo Piotr pisze „p1193”) i dopisuje do notki jedną linię na kod, do 700
znaków:

```
codes in the message: P1193 = Add-queue thing (item 842, photo, recognition asked 11:42), not in
stock; K05 = box "K05 KARTON PROJEKTU IC-TESTER", empty; Z345 = bench photo, recovery board
waiting for analysis
```

Powód: przypadki 1, 3 i 5 dostają odpowiedź z pierwszego wywołania Haiku, bez narzędzia. Notka jest
w wiadomości tej tury, więc nie rusza stałej części polecenia. Notka zapisana przy wiadomości opisuje
stan z chwili pytania; w późniejszych turach model widzi ją jako historię (tak jak dziś notkę ekranu).

### 3.5. Poprawki istniejących narzędzi

- `inventory_digest(scope)`: gdy zakres to kod istniejącego miejsca — linia o miejscu (nazwa, rodzaj,
  „puste”); gdy zakres to numer P, którego nie ma na torebkach, a jest w kolejce — linia „P1193 nie
  jest jeszcze w magazynie: rzecz w kolejce Do dodania (pozycja 842, …)”. Zmiana w
  `mcp_server.inventory_digest`, bo z niego korzystają też asystenci; tekst zrzutu bez zakresu bez zmian.
- `resolve_part` (`chat_actions.py:219-223`): komunikat o nieznanej części dopisuje „może to rzecz
  w kolejce albo zdjęcie — sprawdź hub_lookup”.

## 4. Akcje przez kartę „Zrób / Nie”

Pięć nowych rodzajów w `chat_actions.py`, w stylu istniejących 14. Wspólne parametry nowe:
`item` (string: „P1193”, „item 842”), `line` (integer, numer propozycji/linii), `order` (string:
nazwa, sklep albo numer), `photo` (string „Z345”). Istniejące: `box`, `name`, `mpn`, `what`,
`category`, `note`, `n`, `mode` (bez zmiany typów).

| Rodzaj | Parametry | Karta PL / EN | Sprawdzenie przy „Zrób” | Cofnij |
|---|---|---|---|---|
| `fix_queue_card` (needs_careful) | `item`, `line`?, `name`, `mpn`, `what`, `category`, `n`+`mode`, `note` | „Poprawić propozycję P1193: nazwa „…” → „…”” / "Correct the proposal of P1193: …" | propozycja dalej `pending`, nie zabrana (`claimed_at`); kategoria istnieje | `ProposalStore.edit` z poprzednimi wartościami z `handle`; odmowa, gdy propozycja zatwierdzona albo pole zmienione od tamtej pory. Karta mówi: „po zmianie nazwy hub policzy podobne części od nowa przy zatwierdzaniu” |
| `place_queue_item` | `item` albo `line`, `box` | „Ustawić miejsce P1193: M19/01 → M19/03” / "Set the place of P1193: …" | `find_location` jak w `Place`; odmowa dla przegródki odzysku i pudełka z przegródkami bez przegródki; rzecz nie jest odzyskiem | poprzednia wartość (`location_hint` albo `payload.location`) z `handle` |
| `reanalyse_queue_item` | `item`, `note` (słowa człowieka) | „Rozpoznać P1193 jeszcze raz z Twoją wskazówką?” + „Obecne propozycje (2) zostaną odrzucone — tego nie da się cofnąć.” | pozycja `pending` (inaczej błąd: „P1193 jest odrzucone/przyjęte”) | **brak** (`can_undo = False`) — ta sama funkcja co ekran: `reviewer().reanalyse` + `wake("recognize")` |
| `order_arrived` | `order`, `box`? | „Oznaczyć „SCLC - zmaoiwnei do iC-TESTER” jako dostarczone i ustawić K05 dla 94 pozycji?” / "Mark … as arrived and set K05 for all 94 lines?" Bez `box`: tylko „Oznaczyć … jako dostarczone?” | zamówienie, linie czekające policzone od nowa; pudełko całe (nie przegródka), nie odzysk; przy już dostarczonym — sama zmiana miejsca | `set_item_locations(restore=previous)` i `set_delivery('in_transit')`, gdy karta zmieniła stan; linie zatwierdzone w międzyczasie zostają (funkcja pomija nie-`pending`) |
| `analyse_board` | `photo`, `note`? | patrz 4.1 | jak w `ask_recovery` (pkt 11.1) | odwołanie zlecenia, dopóki silnik go nie wziął (`cancel_open_job`) |

Wykonanie `order_arrived` naśladuje `add.js:640-660`: najpierw miejsca, potem stan dostawy; gdy stan
się nie zapisze, miejsca wracają. Zatwierdzanie linii zostaje na ekranie zamówienia; czat linkuje
`[[order:507]]`.

Teksty dla modelu po wykonaniu są takie jak dziś: wynik karty („Zrobione. 94 pozycji → K05.”) wraca
w historii (`history_line`).

### 4.1. Karta odzysku (P8.5)

- Karta „Zlecić analizę Z345 asystentowi?” / "Ask the assistant to analyse Z345?". Linie: opis
  płytki, liczba pytań Piotra (ramek „question”), zdanie o ograniczeniu z pkt 11.3.
- `check` woła te same sprawdzenia co `ask_recovery` bez zapisu (`recovery_refusal`, pkt 11.1).
  Odmowy, które nie są błędem, idą jako `NoCard` z tekstem z pkt 11.5: zlecenie już czeka albo
  trwa; silnik nie jest API.
- `execute`: `ask_recovery(...)` + `wake("recovery")`, `Result(text, handle={"job": id, "wake": status})`;
  tekst z `wake_text` albo z pkt 11.5. `undo`: `cancel_open_job(ctx, proposal, "recovery")`.
- Zdjęcie już przeanalizowane, bez pytań Piotra: karta i tak powstaje (ponowna analiza jest
  dozwolona, kandydaci łączą się po `k`), z linią „Z345 było już analizowane 26.11 12:51 (5 kandydatów)”.
- Przycisk „Zleć analizę” w `cam-recovery.js` stoi na karcie „czeka na analizę” obok polecenia do
  skopiowania i woła `POST /api/assistant/recovery` — tę samą funkcję.

### 4.2. Linki w odpowiedziach

`LINK_RE` (`chat.py:601`) dostaje trzy rodzaje; serwer sprawdza każdy i sam pisze podpis.
Okienko rysuje dowolny rodzaj z adresem `#/…` (`chat.js:219-226`), więc zmiana w JS nie jest potrzebna.

| Znacznik | Adres (sprawdzony w `pwa/hub2`) | Podpis |
|---|---|---|
| `[[item:P1193]]` albo `[[item:842]]` | `#/add/item/842` (`hub.js:233-234`, arkusz rzeczy `hub.js:1319`) | „P1193 · zdjęcie · czeka na rozpoznanie” |
| `[[order:507]]` | `#/add/orders/507` (`add.js:828-832`) | „SCLC - zmaoiwnei do iC-TESTER · LCSC” |
| `[[photo:Z345]]` | płytka: `#/module/camera/recovery/Z345`, inne: `#/module/camera/photo/Z345` (`camera.js:24-31`) | „Z345 · płytka do odzysku” |

## 5. Zmiany w instrukcji (stała część polecenia)

Usunąć z `SYSTEM_PROMPT` zdanie o „A/A3” (`chat.py:285`) i przykład `[[box:A/A3]]` (`:291`);
w `BOX_PARAM` (`chat_actions.py:246`) zastąpić przykład opisem formatu. Przykładów z żywego magazynu
w stałej części nie będzie: prawdziwe kody przynoszą `boxes`, `hub_lookup`, notka z kodami i błędy
`find_location`, które już dziś wymieniają istniejące kody.

Nowe akapity (dosłownie):

```
- "#126" is the part's id in the inventory. "P412" is the number written on a bag: the bag of a
  stocked part, OR a thing still waiting in the Add queue (photographed or typed in, not in stock
  yet). A letter and a number like "A5" can be a unit of a part, and the same shape is also used by
  box codes. "Z345" is a photo of the bench camera. A box code is its letters and number as shown
  in the hub; a compartment adds "/" and its number. Never make up an example code; use only codes
  from tool results or the screen note.
```

```
- [[box:CODE]] opens a box by its location code; a compartment code opens the box with that
  compartment highlighted.
- [[item:P412]] opens a thing in the Add queue, [[order:ID]] an order, [[photo:Z345]] a bench photo.
```

```
Things that are not in stock yet
- Not everything is a stocked part. Things also exist in the Add queue (waiting for recognition,
  being recognised, or with proposals waiting for the person), as orders (in transit or arrived,
  with their lines), as empty boxes, and as bench photos (recovery boards waiting for analysis or
  analysed). The screen note lists what the codes in the person's message are.
- Before you say that something does not exist, look it up with hub_lookup. "Nothing in the
  digest" means only that no stocked part lies there: an empty box still exists.
- Never ask the person to type data the hub already has (order lines, shop numbers, places,
  photos). Read it.
- "/odzysk Z345" means: analyse bench photo Z345 for parts worth desoldering. Propose
  analyse_board for it.
```

W akapicie „Which model answers” do tieru „careful” dopisać „looking at a photo (show_photo,
part_photos)”. Długość: około +330 tokenów, −40 za usunięte przykłady.

## 6. Notka ekranu (`pwa/hub2/chat.js` → `screen_context`)

`context()` (`chat.js:139-165`) dosyła:

- `item_id` — z trasy `{name: 'add', item}` dla `#/add/item/842`;
- `order_id` — z adresu `#/add/orders/507` (trasa go nie niesie, więc odczyt z `location.hash`);
- `add_tab` — `daily` albo `orders` na ekranie Do dodania;
- `proposal_id` — gdy otwarty jest arkusz `prop-edit` (`state.sheet.id`);
- `photo` — z trasy modułu kamery `photo/Z345` albo `recovery/Z345`.

`screen_context` (`chat.py:482-592`) sprawdza każdy numer w kolejce i kopii zdjęć i pisze, np.:
`screen add; queue item P1193 (item 842, photo, recognition asked 11:42); open card line 9871
"Przełącznik suwakowy SS12D00"`, `order "SCLC - zmaoiwnei do iC-TESTER" (LCSC, in transit, 94 lines
waiting)`, `bench photo Z345 (recovery board, waiting for analysis)`. Na zakładce zamówień bez
otwartego zamówienia: `orders tab: 1 in transit "SCLC - zmaoiwnei do iC-TESTER"` (do 3 nazw), żeby
„ta paczka” wskazywała jedyną paczkę w drodze. Instrukcja („The screen”) dostaje słowa „ta rzecz,
ta paczka, to zamówienie, to zdjęcie”. Znaczki nad polem tekstu: nowe teksty `chat.chip.item`,
`chat.chip.order`, `chat.chip.photo` (PL i EN). Poza `chat.js` i jego tekstami w UI zmienia się
tylko przycisk „Zleć analizę” w `cam-recovery.js` (pkt 11.6).

## 7. Poziomy modeli i zdjęcia

- Lista narzędzi jest ta sama dla każdego poziomu i tury; nowe narzędzia mają stałą kolejność.
- `show_photo` dopisane do strażnika w `_handup` obok `part_photos` (`chat.py:1005-1013`): Haiku,
  który je wywoła, oddaje pytanie Sonnetowi, zanim narzędzie się wykona — obrazów nigdy nie dostaje.
- Haiku dostaje z `hub_lookup` tylko tekst z dopiskiem „photos: show_photo(…) (careful model)”.
- `fix_queue_card` ma `needs_careful = True` (jak `edit_part`); `place_queue_item`, `order_arrived`,
  `reanalyse_queue_item` i `analyse_board` może zaproponować Haiku.
- Limit obrazów: 3 na wywołanie, dłuższy bok 1568 px. Koszt na Sonnecie: ok. 2000 tokenów za obraz,
  czyli ok. 0,004 USD (cena wejścia 2 USD za milion).

## 8. Budżet tokenów i koszt

Stała część dziś: ok. 6000 tokenów (pomiar z etapu 2). Dochodzi (szacunek z długości tekstów):
`hub_lookup` ~190, `boxes` ~120, `show_photo` ~110, pięć rodzajów i cztery nowe parametry w
`propose_action` ~380, instrukcja ~+290. **Razem ok. +1100, czyli ok. 7100 tokenów.** Odczyt z
pamięci: Haiku 0,00007 USD na wywołanie, Sonnet 0,0007; zapis do pamięci (pierwsze wywołanie w
5 minut): Haiku 0,0009 (było 0,00075), Sonnet 0,018 (było 0,015).

| Przypadek | Dziś | Po zmianie (szacunek, pamięć ciepła) |
|---|---|---|
| 1. P1193 w kolejce | Haiku, 2 wywołania, zła odpowiedź; ok. 0,0004 | Haiku, 1 wywołanie z notki: ok. 0,0002. Z obejrzeniem zdjęcia: Sonnet ok. 0,011 |
| 2. Paczka SCLC do K05 | Haiku, 2–3 wywołania, zła odpowiedź; ok. 0,0006 | Haiku: notka + `hub_lookup` na zamówienie + karta `order_arrived`: 3 wywołania, ok. 0,0005 |
| 3. „/odzysk Z345” | ok. 0,0003, zła odpowiedź | 1–2 wywołania Haiku, ok. 0,0003 |
| 4. Zmyślone „A/A3” | — | znika (instrukcja i opis `box` bez przykładów) |
| 5. Rzecz w trakcie rozpoznania | „nie ma” | 1 wywołanie z notki, ok. 0,0002 |

## 9. Podział na kawałki dla pomocnika (każdy da się zatwierdzić osobno)

Wszystkie testy na udawanym modelu (`tests/fake_anthropic.py`), bez prawdziwego API.

1. **Czytanie bez zdjęć.** `bom_agent/chat_read.py` (`hub_lookup`, `boxes`, `codes_note`), wpięcie
   w `chat.py` (`tool_defs`, `_tool` z `job_deps`, notka z kodami w `prepare`, `LINK_RE` +
   `parse_links` dla `item/order/photo`), `job_deps` w `web.py` (`queue`, `proposals`,
   `place_hints`, `camera_photos`, `assistant`), poprawka `inventory_digest`, instrukcja z pkt 5.
   Testy: nowy `tests/test_chat_read.py` (P1193 jako pozycja 842, puste K05, Z345 z kopii, brak
   wyniku z listą sprawdzonych rodzajów, strona 2 z 94 linii, limity znaków), `tests/test_chat.py`
   (lista narzędzi identyczna dla trzech poziomów i dwóch tur, `cache_control` tylko na ostatnim,
   „A/A3” nie występuje w instrukcji ani w opisach, linki z odrzuceniem nieznanych numerów).
   Do tego (decyzja 3) jedna linia `logger.info` na turę czatu: poziom i nazwy wywołanych narzędzi,
   bez zmiany bazy.
2. **Zdjęcia.** `show_photo` w `chat_read.py`, strażnik w `_handup`. Testy w `tests/test_chat.py`:
   Haiku woła `show_photo` → przekazanie do careful przed wykonaniem; careful dostaje najwyżej
   3 obrazy; zdjęcie stołu z kopii przy wyłączonym stanowisku.
3. **Akcje kolejki i zamówień.** `fix_queue_card`, `place_queue_item`, `reanalyse_queue_item`,
   `order_arrived` w `chat_actions.py`; `reviewer` w `job_deps`. Testy w `tests/test_chat_actions.py`:
   karta → „Zrób” → stan jak po adresie ekranu (porównanie z wywołaniem tej samej funkcji),
   sprawdzenie od nowa przy „Zrób” (propozycja zatwierdzona w międzyczasie → karta `failed`),
   „Cofnij” przywraca dokładnie (94 linie i stan „w drodze”), `reanalyse` bez „Cofnij”.
4. **Notka ekranu.** `chat.js` (nowe pola kontekstu, znaczki, teksty PL/EN), `screen_context`.
   Testy: `tests/test_chat.py` (walidacja `item_id`, `order_id`, `photo`; nieznane numery znikają),
   `tests/test_hub2_chat.py` (kontekst na `#/add/item/…`, `#/add/orders/…`,
   `#/module/camera/recovery/…`).
5. **Zlecenie odzysku (decyzja 1).** Wszystko z pkt 11: rodzaj `recovery`, trzy narzędzia MCP,
   `ask_recovery` / `cancel_recovery`, adresy, karta `analyse_board`, przycisk w `cam-recovery.js`,
   teksty `jobs.kind.recovery` i przycisku w `pwa/hub2/i18n/*.json`. Testy w pkt 11.8.
   Zależy od kawałka 1 (`hub_lookup` pokazuje stan zlecenia), od 2–4 nie zależy.

## 10. Ryzyka i rzeczy nieustalone

- Hub nie loguje, które narzędzia czat wywołał; przyczyna 1.1 opiera się na kodzie i treści odpowiedzi.
  Od kawałka 1 będzie to jedna linia w dzienniku serwera na turę (decyzja 3), bez zmiany bazy.
- Analiza odzysku przez API pracuje tylko na zapisanym zdjęciu: nie ruszy kamerą, nie zrobi zbliżenia
  mikroskopem. Drobne nadruki będą częściej „nieczytelne” niż w sesji `/odzysk` (pkt 11.3).
- Stary interfejs `pwa/hub/` pokaże przebiegi `recovery` z surowym kluczem `jobs.kind.recovery`
  w liście przebiegów Ustawień (pkt 11.6). Nie poprawiamy, bo jest zamrożony i znika w etapie 10.
- Kontrakt `POST recovery/<id>/candidates` znam z `bench-cam` (`bench_cam.py:1184-1210`) i z
  `docs/16-kadr-funkcje.md`. Kodu sterownika kamery w `hobbylab-bench` pod tym kątem nie czytałem;
  test kawałka 5 używa udawanego stanowiska.
- Kopia zdjęć stołu może się spóźniać za stanowiskiem (synchronizacja przebiegami); stan odzysku przy
  włączonym stanowisku lepiej czytać z `recovery` przez przekaźnik, a kopię brać tylko zapasowo.
- „Rozpoznawane właśnie teraz” jest przybliżeniem: hub wie, że trwa przebieg `recognize`, nie wie,
  którą rzecz bierze.
- Kody się nakładają: `K05` i `Z345` mają też kształt numeru sztuki; numer P bywa jednocześnie torebką
  części i pozycją kolejki, z której powstała. Narzędzie podaje wszystkie trafienia.
- Arkusz `#/add/item/842` dla rzeczy odrzuconej albo przyjętej — nie sprawdzono, co pokazuje.
- Zmiany kolejki nie trafiają do ekranu Historia; jedynym „Cofnij” jest karta czatu (tak jak dymek ekranu).
- Ciągnięcie `add_slot_hints` przez `job_deps` zależy od zamknięcia w `web.py`; gdyby to było kłopotliwe
  w testach, kawałek 1 może zacząć od `chosen`/`assistant`/`known` i dodać `substitute` osobno.
- Oszacowania tokenów są z długości tekstów, nie z pomiaru; po kawałku 1 zmierzyć w `chat_usage`.


## 11. Zlecenie odzysku (rodzaj `recovery`)

Decyzja 2026-11-26: „Zleć analizę” i karta `analyse_board` wołają jedną funkcję, a zlecenie bierze
silnik API hubu. Wzór: `pinout`/`review` (tabela `job`, `take_jobs`, `finish_job`). Bez migracji.

### 11.1. Zlecenie, funkcje, adresy

- `recovery` dochodzi do `jobs.KINDS` i `assistant.KINDS`. Payload: `{"photo": "Z345", "board": opis
  z meta, "note": słowa Piotra albo ""}`. Nowa `JobBoard.active(kind)` (stany `open` i `taken`); na
  zdjęcie najwyżej jedno aktywne (`payload.photo == pid` albo `pid in payload.photos` paczki).
- `assistant_jobs.recovery_refusal(board, photos, photo, engine) -> JobError | None` sprawdza bez zapisu,
  kolejno: zły numer (400); brak w kopii hubu, `PhotoStore.meta(pid) is None` (404); brak
  `meta["recovery"]` (409 „Z345 nie jest płytką do odzysku — oznacz je na ekranie zdjęcia.”);
  `engine != "api"` (409, tekst 11.5 b); aktywne zlecenie (409 „Analiza Z345 już jest zlecona
  (zlecenie #311, 14:02).”).
- `async ask_recovery(board, photos, photo, note="", *, engine) -> dict`: odmowa → `JobError`, notatka
  do 2000 znaków (400), `board.create("recovery", payload)`. Nie budzi asystenta (jak cały moduł).
  `cancel_recovery(board, job_id)` jak `cancel_pinout` (`KeyError` / 400 / 409).
- `web.py` obok `/api/assistant/datasheets`: `POST /api/assistant/recovery` `{photo, note?}` →
  `{job, wake}`; `DELETE /api/assistant/recovery/{job_id}`; `GET /api/assistant/recovery/{photo}` →
  `{job: najnowsze albo null, bench_online}`.
- Harmonogram: `{"enabled": True, "start": "00:00", "end": "00:00", "every_min": 5, "limit": 1,
  "per_day": 20}`, `LIMIT_MAX = 3` (jedna płytka na przebieg, obrazy są ciężkie).
- `assistant.API_ONLY = ("recovery",)`: `tick` nie wysyła tego rodzaju na stanowisko, bo program
  stanowiska odpowiada „Nieznany rodzaj” (`hobbylab_bench/assistant.py:189-190`). `wake` przy innym
  silniku zwraca `engine`.
- `_pending_counts`: `recovery` = liczba otwartych zleceń, ale 0, gdy stanowisko kamery nie odpowiada
  (`bench_relay_ready()`). Przebieg wtedy nie rusza, a zlecenie czeka. Nowe wpisy dostają też
  `jobs_pending` i `take_jobs` (paczka jak `_take_review_jobs`: `take` + `record`).

### 11.2. Narzędzia (nowe narzędzia MCP w `mcp_server.py`)

Narzędzia MCP, nie tylko dla silnika, bo `assistant_api.tools(kind)` bierze funkcje z `mcp_server`
(`assistant_api.py:132-146`), a skill `/odzysk` może potem użyć ich zamiast surowego HTTP. Liczby
narzędzi nie pilnuje żaden test (sprawdzana jest obecność nazw: `test_check_bom.py:270`,
`test_jobs.py:105`). `KIND_TOOLS["recovery"] = ("recovery_board", "recovery_zoom",
"recovery_propose", "search_parts", "part_details", "list_categories")`.

- `recovery_board(photo)` (`structured_output=False`):
  - tekst: opis płytki, stan, siatka `cols`×`rows` (pola „F3”), kandydaci (`k`, stan, nazwa, pole,
    gotowy `crop`), osobno PYTANIA PIOTRA (`status == "question"`), następny wolny `k`, na końcu
    `_rating_profile()` — ten sam profil, który dostaje `rate` (`mcp_server.py:631-642`);
  - obraz: cały kadr z kopii hubu z siatką (`photo_render.photo(pid, raw, meta, {})`) przez
    `_prepare_bytes` (1568 px).
- `recovery_zoom(photo, crop)`: wycinek jak w `intake_zoom` (`CropBox.parse`: róg i rozmiar w ułamkach),
  z oryginału w kopii hubu przez `prepare_for_agent(path, crop=box)`. `PhotoStore.image_path` to plik ze
  stanowiska bajt w bajt (Z345: 3840×2160), więc przekaźnik nie jest potrzebny. Najwyżej 8 wycinków od
  ostatniego `recovery_board`; potem tekst „limit”.
- `recovery_propose(photo, candidates: list[dict], board="", summary="")`:
  - pola jak w skillu: `k, name, mpn, package, cell, x, y, w, h, qty, category_id, description, why,
    notes, uncertain, tags, stars, rating_why, project, status?`. Tu `x, y` to środek, a `w, h`
    połowa rozmiaru, inaczej niż w `crop`; opis narzędzia musi to mówić;
  - sprawdza: `k ≥ 1`, nazwa, współrzędne 0–1, `qty ≥ 1`, `stars` 1–3, istniejące `category_id`,
    `status` tylko `skipped`;
  - wysyła `POST recovery/{pid}/candidates` przez hak `mcp_server.bench_relay`. Hak `web.py` ustawia
    przy starcie na drogę `module_call` (`benches.relay` albo `module_proxy.forward`,
    `web.py:2997-3005`). Stanowisko łączy po `k` i samo ustawia `analyzed`
    (`bench-cam/bench_cam.py:1184-1210`);
  - stanowisko offline: „ERROR: stanowisko kamery jest offline — kandydaci NIE zapisani. Zamknij
    finish_job(ok=false).”

### 11.3. Zasady w nagłówku paczki (`RECOVERY_RULES`, dosłownie)

```
Recovery analysis of a scrap board photographed on the bench. You work from the saved photo only:
you cannot move the camera or take a close-up. Look with recovery_board, read markings with
recovery_zoom (at most 8 crops). Propose: MCU and Wi-Fi modules, regulators and converters,
interface ICs, relays, optocouplers, connectors, power inductors with a known use, sensors,
displays, anything rare or expensive. Do not propose, unless the person asked: electrolytic
capacitors, tiny SMD passives, transistors and diodes, pin headers, tact switches, damaged or glued
parts. One kind of part = one candidate with qty. Check the inventory first with search_parts (MPN
and a short name); if it is in stock, say so in notes ("w magazynie: #id, N szt.") and weigh it in
why. Never guess a marking: if unread, say so in the name and set uncertain=true. Give every
candidate stars 1-3, rating_why (one sentence) and project from the project profile; 3 stars only
with a concrete reason. Answer each of the person's questions with its own k: a proposal, or status
"skipped" with the reason in why. Use category_id from list_categories. Post once with
recovery_propose (board, summary "Warto: ... Nie warto: ...", candidates), then finish_job. Never
write the inventory. Write names, notes and the summary in Polish.
```

### 11.4. Stan po zleceniu

`hub_lookup("Z345")` i notka z kodami: „analysis ordered 14:02 (waiting)” (`open`), „analysis running
since 14:03” (`taken`), „analysed 14:06, 5 candidates” (`meta.recovery`), „last analysis failed: …”
(`failed`). Karta „czeka na analizę” na ekranie Odzysku pyta `GET /api/assistant/recovery/{photo}` przy
rysowaniu i co 15 s: przycisk „Zleć analizę” (brak zlecenia albo nieudane), „Zlecone 14:02 — czeka na
asystenta” + „Odwołaj” (`open`), „Asystent analizuje od 14:03” (`taken`).

### 11.5. Uczciwe teksty (karta czatu i dymek przycisku)

a) Silnik API: zdanie z `wake_text` + „Kandydaci pojawią się na ekranie Odzysku przy Z345.” / "The
   candidates will appear on the Recovery screen at Z345." Bez wybudzenia: „Asystent sprawdza
   zlecenia co 5 minut.” / "The assistant checks for jobs every 5 minutes."
b) Inny silnik: bez zlecenia, „Zlecenie analizy płytki działa tylko z silnikiem API (Ustawienia →
   Asystent AI). Przy silniku na komputerze wpisz w sesji asystenta „/odzysk Z345”.” / "Ordering a
   board analysis works only with the API engine (Settings → AI assistant). With the computer engine,
   type "/odzysk Z345" in the assistant's session."
c) Stanowisko offline (zlecenie zapisane, `wake` = `nothing`): „Zlecone. Stanowisko kamery jest teraz
   wyłączone, a wynik zapisuje się na nim — asystent zacznie, gdy stanowisko się połączy.” /
   "Ordered. The camera bench is off right now and the result is saved there — the assistant starts
   once the bench connects."

### 11.6. Interfejs

`cam-recovery.js:145-148`: przycisk, stan, „Odwołaj”; polecenie `/odzysk` do skopiowania zostaje.
Teksty `rec2.order*` i `jobs.kind.recovery` („Analiza płytek do odzysku” / "Analyse boards for
recovery") w `pwa/hub2/i18n/{pl,en}.json`. Listy rodzajów w Ustawieniach są wpisane na sztywno
(`pwa/hub2/settings.js:40`, `pwa/hub/settings.js:41`), więc wiersz harmonogramu nie dochodzi. Listy
przebiegów pokazują `t('jobs.kind.' + kind)`: stary, zamrożony hub pokaże tam surowy klucz.

### 11.7. Koszt jednej płytki (Sonnet 5.5, szacunek)

8–12 wywołań: plansza (obraz ok. 1850 tokenów + tekst z profilem ok. 2000), 3–6 wycinków po ok. 1500,
2–5 wyszukiwań, zapis; kontekst do ok. 20 tys. Odczyt z pamięci ok. 0,01 USD, zapis ok. 0,05, wyjście
ok. 0,05: **razem ok. 0,10 USD (0,05–0,20)**. Zlecenie z przycisku na API nie ma limitu dziennego (`capped`).

### 11.8. Testy (udawany model)

- Nowy `tests/test_recovery_jobs.py`: jedno aktywne zlecenie na zdjęcie, odmowy, `cancel_recovery`,
  trzy adresy, paczka `take_jobs("recovery")`, `_pending_counts` ze stanowiskiem i bez, `tick` przy
  silniku `agent` nie wysyła `recovery`, `wake` zwraca `engine`.
- `tests/test_assistant_api.py`: `tools("recovery")`; `run` z podmienionym `anthropic.AsyncAnthropic`
  (`take_jobs` → `recovery_board` → `recovery_zoom` → `recovery_propose` → `finish_job`, udawany
  przekaźnik dostaje JSON); przekaźnik offline → zlecenie `failed`.
- `tests/test_chat_actions.py`: `analyse_board` (zlecenie, `NoCard` dla 11.5 b i aktywnego zlecenia,
  Cofnij = odwołanie, odmowa po wzięciu). Nowy `tests/test_hub2_recovery_order.py`: przycisk, stan, „Odwołaj”.
