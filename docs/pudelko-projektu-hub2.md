# Pudełko projektu i jedno miejsce dla całego zamówienia (P8.12a, P8.13) — strona serwera

Decyzja: ADR-048 w `docs/03-decyzje.md`. Ten plik to kontrakt dla ekranów `pwa/hub2/`.
Wszystkie zmiany na serwerze są dopiskami: stare adresy odpowiadają jak dotąd, najwyżej z nowymi kluczami.

## 1. Model danych

- Nowa tabela `project_box` w bazie magazynu (migracja 22): `location_id` (klucz, pudełko),
  `project_id` (może być puste), `created_at`. Usunięcie pudełka kasuje oznaczenie; usunięcie projektu
  zostawia pudełko oznaczone, ale bez projektu („pudełko projektu, projekt nie wybrany”).
- Oznacza się **pudełko**, nie przegródkę i nie przegródkę odzysku. Oznaczenie obejmuje wszystko,
  co w nim leży (przegródki, torebki w kartonie).
- Pudełko może być oznaczone bez projektu. Powód: człowiek najpierw oznacza karton, a projekt zakłada
  albo wybiera później. Projekt może mieć kilka pudełek; pudełko należy najwyżej do jednego projektu.
- Tabela nie jest w historii (jak plan sortowania): oznaczenie cofa się osobnym wywołaniem (pkt 4).
- Magazyn Part-DB (`PartDbStore`) pudełek projektu nie ma: lista pusta, zapis odmawia.

## 2. Miejsce docelowe rzeczy w pudełku projektu

Rzecz w pudełku projektu ma dwa miejsca: **teraz** (pudełko projektu) i **docelowo**. Docelowe jest
liczone przy odczycie, w tej kolejności:

1. Ta sama część leży już w zwykłym pudełku → to pudełko (`source: "known"`).
2. Ta sama nazwa albo ten sam układ innego producenta leży w zwykłym pudełku (`known_place`) →
   to miejsce (`source: "known"`).
3. Plan sortowania tej części (`placement`, np. z `box_hint` asystenta) → to pudełko albo nazwa
   nowego (`source: "plan"`). Plan wskazujący pudełko pełne daje `reason: "full"` („M04 pełne”),
   wskazujący pudełko projektu — `reason: "project"`; w obu wypadkach bez pudełka docelowego.
4. Nic z tego → „docelowo: do ustalenia” (`source: null`, `reason: "none"`).

Zapis: przy zatwierdzeniu propozycji (także linii zamówienia) do pudełka projektu podpowiedź
asystenta `box_hint` zostaje zapamiętana jako plan, choć rzecz nie leży luzem — chyba że ta sama
część leży już w zwykłym pudełku (wtedy plan niepotrzebny, pkt 1). Podpowiedź wskazująca samo
pudełko projektu albo pudełko pełne planu nie tworzy. Włożenie luźnej części do pudełka projektu
(`POST /api/warsztat/parts/{id}/box` bez `from`) **nie** zdejmuje planu.

Przeniesienie z pudełka projektu do zwykłego pudełka (`POST /api/warsztat/parts/{id}/box` z `from`)
planu nie kasuje — tak jak dotąd przy każdym przenoszeniu. Plan przestaje się liczyć sam, bo część
leży już w zwykłym pudełku (pkt 1). Dzięki temu „Cofnij” (cofnięcie operacji w historii) przywraca
także cel: część wraca do pudełka projektu i znów ma „docelowo: M09”.

## 3. Wykluczenia — pudełko projektu nie jest wzorem

Pudełko projektu (i to, co w nim) nie jest brane pod uwagę, gdy hub dobiera miejsce dla czegoś innego:
„znane miejsce tej samej części” (`known_place`), pudełko kategorii (`box_for_category`), „Podobne
pudełko” (`related_boxes`), nazwa ciągu dalszego (`continuation_name`), dopasowanie nazwy po słowach
(`find_box`), „Inne miejsce” (`place_walk`, powód `"project"`), podpowiedzi w Odzysku, lista pudełek dla
asystenta przy rozpoznawaniu (pudełka projektu są tam wymienione osobno jako „nie miejsce docelowe”)
i przy „Zapytaj asystenta, do którego pudełka”. Plan asystenta
(`plan_placement`) do pudełka projektu jest pomijany z powodem.

Dział (ADR-044): pudełko projektu przyjmuje rzeczy z każdego działu, a jego zawartość nie ustala działu
pudełka. Nigdy nie jest „pełne”: `full` jest pomijane (także w odpowiedzi `boxes`), `BoxFull` nie
występuje. Wybór człowieka działa zawsze.

## 4. Adresy (kontrakt dla ekranów)

**Oznaczenie**
- `POST /api/hub/project-boxes` `{"box": 12, "project": 3}` (`project: null` = oznacz bez projektu albo
  odepnij projekt) → `{"box": {id, code, name, project: {id, name} | null}, "previous": {"marked": bool,
  "project": id | null}}`. 409: przegródka, przegródka odzysku, nie ma projektu. 404: nie ma pudełka.
- `DELETE /api/hub/project-boxes/{box_id}` → `{"unmarked": 12, "previous": {"marked": bool, "project": id | null}}`.
  Cofnięcie = to samo wywołanie z wartościami z `previous`.

**Zawartość i cele (jeden tani odczyt dla listy i karty)**
- `GET /api/hub/project-boxes` → `{"boxes": [{id, code, name, project: {id, name} | null, "items": [ITEM]}]}`.
  `ITEM = {part_id, name, label, amount, approx, now: {box, code, project: {id, name} | null},
  target: TARGET}`, `TARGET = {box: id | null, code, slot: {id, code} | null, new: "nazwa nowego" | "",
  why, source: "known" | "plan" | null, reason: "" | "full" | "project" | "none"}`. `slot` — przegródka
  w pudełku docelowym (ta z tą samą częścią albo pierwsza wolna). Wynik jest pamiętany do następnej
  zmiany w bazie, więc odpytywanie po `GET /api/hub/changes` jest tanie.
- Karta części `GET /api/warsztat/parts/{id}` i odpowiedzi zapisów z karty mają nowy klucz
  `project_place`: `{now, target}` jak wyżej, albo `null`, gdy część nie leży w pudełku projektu.

**Rozłóż pudełko**
- Ekran idzie po `items` z `GET /api/hub/project-boxes`. Gdy `target.box` jest puste,
  `POST /api/hub/parts/{id}/place-alternatives` `{"exclude": [...], "limit": 10}` → ten sam kształt co
  `POST /api/proposals/{id}/place-alternatives` (`hint, box_id, box, reason, why, alternatives, next`),
  plus `part_id`. „Słowem asystenta” (`hint`) jest plan sortowania części. Czyta tylko.
- Przeniesienie: `POST /api/warsztat/parts/{id}/box` `{"box": cel, "from": pudełko_projektu}` (bez zmian,
  z `batch` do „Cofnij”). Zużyte w projekcie: dotychczasowe `take` / `quantity`.

**Projekt**
- `GET /api/hub/projects` i `GET /api/hub/projects/{id}` (i inne odpowiedzi z projektem) mają nowy klucz
  `boxes: [{id, code, name}]`.
- `GET /api/hub/projects/{id}/box` → `{project_id, boxes: [{id, code, name}], lines: [{item_id, wanted, qty,
  status, in_box, approx, parts: [id], state}], other: [{part_id, name, amount, approx}], summary: {lines,
  in_box, partly, elsewhere, missing}}`. `state`: `in_box` (w pudełku tyle, ile trzeba), `partly` (część
  w pudełku), `elsewhere` (jest w magazynie, nie w pudełku), `missing`, `skip`. Dopasowanie linii do
  części to to samo co na liście projektu (`availability`). `other` — rzeczy w pudełku, których nie ma na
  liście.

**Jedno miejsce dla całego zamówienia (P8.12a)**
- `POST /api/intake/{item_id}/order-place` `{"location": "K05"}` → ustawia `payload.location` (to samo
  pole co `PATCH /api/proposals/{id}` z karty linii) wszystkim liniom zamówienia, które czekają; linie
  zatwierdzone i odrzucone zostają. Odpowiedź: `{item_id, location: kod, changed: n, previous:
  [{proposal_id, location | null}]}`. `box_hint` linii zostaje nietknięty (to cel z pkt 2).
  Działa dla każdego pudełka. 404: nie ma takiego pudełka albo pozycji; 400: brak `location`; 409: to nie
  zamówienie albo przegródka odzysku. Linia, którą ktoś właśnie zatwierdza, zostaje bez zmian.
- Cofnięcie: `POST /api/intake/{item_id}/order-place` `{"restore": previous}` — przywraca dokładnie
  poprzednie wybory, także „brak” (`null` usuwa klucz). Odpowiedź jak wyżej, `location: null`.
- „Paczka przyszła” to nadal `POST /api/intake/{id}/delivery`; ekran woła oba.

**Pudełka w liście magazynu** (`/api/warsztat/snapshot` → `boxes`, i odpowiedzi zmian pudełek): nowe
klucze `project_box` (bool: to pudełko projektu albo leży w nim), `project_box_id` (id oznaczonego
pudełka albo `null`), `project` (`{id, name}` albo `null`). `full` jest `false` dla pudełek projektu.

## 5. Co widzi stary interfejs (`pwa/hub/`)

Pudełko projektu wygląda jak zwykłe pudełko (bez plakietki „pełne”). Plan sortowania części leżących
w pudełku projekcie jest w `GET /api/hub/placements`, ale stary ekran pokazuje plan tylko dla części
leżących luzem, więc nic nowego się nie pojawia. Podpowiedzi miejsc dla nowych rzeczy nie proponują już
pudełka projektu jako „tu leży ta część”.
