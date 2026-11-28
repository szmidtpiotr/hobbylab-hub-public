# Zdjęcie całego pudełka z przegródkami (P8.11, etap 8C)

Człowiek robi jedno zdjęcie z góry całego pudełka z siatką przegródek (np. M19, 3×5) i mówi
„to zdjęcie całego pudełka M19”. Hub tnie zdjęcie na jeden wycinek na przegródkę według siatki
pudełka, a rozpoznanie daje **jedną propozycję na każdą niepustą przegródkę**: miejsce = kod
przegródki (`M19/07`), nazwa na poziomie rodziny, ilość „około”. Puste przegródki nie dają nic.

Skąd taki kształt — próba właściciela (Sonnet, M19 3×5): wycinki per przegródka wygrały z całym
zdjęciem, sąsiednie przegródki się nie myliły; liczenie sztuk w kupce jest niewiarygodne (18 zamiast
30–35), a wysokości wyprowadzeń z góry nie da się odczytać. Dlatego ilość jest zawsze „około”,
a wysokości, dokładne ilości i dane elektryczne zostają dla człowieka.

## 1. Model danych

Nowa kolumna w kolejce (baza kolejki `bom.db`, migracja **17**, addytywna, NULL = zwykłe zdjęcie):

```
intake_item.whole_box_json TEXT
  {"box_id": 41,
   "corners": [[x,y],[x,y],[x,y],[x,y]],   // ułamki 0..1 kadru zdjęcia głównego, po obrocie z EXIF
   "corners_set": true,                    // false = domyślne, człowiek ich jeszcze nie ustawił
   "shot": "20261127-101500-123456",        // nazwa pliku zdjęcia głównego, dla którego są rogi
   "set_at": "2026-11-27T10:15:00+00:00"}
```

- **Kolejność rogów:** 1 = lewy górny róg przegródki 01 (tak jak numeruje kreator pudełek: wiersz po
  wierszu od lewej górnej), 2 = prawy górny, 3 = prawy dolny, 4 = lewy dolny — zgodnie z ruchem
  wskazówek zegara **na zdjęciu**. Dzięki temu pudełko może leżeć na zdjęciu obrócone o dowolny kąt,
  także do góry nogami. Ta sama konwencja współrzędnych co `crop` w `intake_zoom` (0,0 = lewy górny
  róg kadru, orientacja po EXIF).
- **Domyślne rogi:** prostokąt 5% od krawędzi kadru (`[[.05,.05],[.95,.05],[.95,.95],[.05,.95]]`) —
  zdjęcie pudełka zwykle je wypełnia, a uchwyt przy samej krawędzi trudno złapać palcem.
  Automatycznego wykrywania pudełka nie ma (może kiedyś).
- **Walidacja rogów:** cztery punkty w zakresie −0,05…1,05, czworokąt wypukły, zgodny z ruchem
  wskazówek zegara (inaczej rogi są zamienione albo obraz byłby lustrzany), pole ≥ 1% kadru.
  Odmowa = 409 z czytelnym zdaniem.
- `location_hint` pozycji ustawia się na kod pudełka (`M19`) — rzecz leży w tym pudełku, a zwykła
  ścieżka (zatwierdzenie, podpowiedzi miejsca) dostaje sensowną wartość. Zdjęcie się nie zmienia:
  **niepocięte zdjęcie zostaje zdjęciem pozycji**.
- Tryb wchodzi na pozycję główną (ujęcie dołożone przyciskiem `+` nie ma własnego). Tnie się zawsze
  **zdjęcie główne**; dodatkowe ujęcia idą do asystenta jak zwykle, bez cięcia.

### Wycinki: liczone na żądanie, nie pliki

Wycinek jest deterministyczny (zdjęcie + rogi + prostokąt przegródki), więc — tak jak `crop` (#72) —
**nie zapisujemy plików**. Adres wycinka niesie wszystko, co potrzebne:

```
/api/intake/{id}/box/crop?g=R,C,r,c,h,w&q=x1,y1,x2,y2,x3,y3,x4,y4&v=<nazwa pliku zdjęcia>
```

`g` = wymiary siatki i prostokąt przegródki, `q` = rogi. Adres jest samowystarczalny: późniejsza
poprawka rogów albo przebudowa pudełka nie zmienia zdjęcia już zapisanej części ani karty, która
już czeka. Cięcie: homografia (odwzorowanie perspektywiczne) kwadratu jednostkowego siatki na
czworokąt rogów, `PIL.Image.transform(..., Image.PERSPECTIVE)` — Pillow jest już w zależnościach,
nic nowego. Przegródka scalona (`h`/`w` > 1) to jeden wycinek. Każdy wycinek ma margines 4%
rozmiaru przegródki (rzeczy leżące przy ściance nie są ucinane); rozmiar z długości boków na
zdjęciu, dłuższy bok najwyżej 800 px dla asystenta w paczce (koszt tokenów), do 1568 px
w `intake_zoom(cell=…)`.

### Kiedy pudełko się zmieni

- Siatkę i kody przegródek bierze się **z bieżącego** układu pudełka przy każdym odczycie; rogi
  opisują zewnętrzną ramkę pudełka, więc nowy podział rzędów i kolumn dalej się zgadza.
- Pudełko bez siatki (1×1, układ skasowany) albo skasowane: tryb jest **nieaktywny** z powodem
  (`problem`), asystent dostaje zwykłe zdjęcie z ostrzeżeniem. Zapisany stan zostaje — po
  przywróceniu siatki znowu działa.
- Zmieniło się zdjęcie główne („ustaw jako główne”): rogi wracają do domyślnych
  (`corners_set: false`), bo opisywały inny kadr.

## 2. Asystent (oba silniki)

Oba silniki (API w hubie i asystent na komputerze) czytają przez te same narzędzia MCP, więc
zmiana jest tylko w narzędziach — listy narzędzi silników zostają bez zmian.

- **`intake_pending` / `take_jobs("recognize")`:** pozycja w trybie całego pudełka dostaje nagłówek
  `CAŁE PUDEŁKO M19 (3×5, 15 przegródek)` z zasadami (niżej), potem zdjęcie całe (zmniejszone),
  a potem **po jednym wycinku na przegródkę**, każdy poprzedzony linijką
  `przegródka 07 → cell=7, miejsce M19/07`.
- **`intake_zoom(item_id, cell=7)`** — nowy, opcjonalny argument: wycinek tej przegródki w pełnej
  rozdzielczości (do 1568 px). Z `crop` naraz: fragment tego wycinka (ułamki wycinka).
  `crop` staje się opcjonalny (addytywnie: dotychczasowe wywołania działają jak dawniej).
- **`intake_propose`:** w trybie całego pudełka każda część **musi** mieć `cell` (numer przegródki).
  Serwer:
  - odmawia całego wywołania, gdy `cell` brak, jest spoza siatki albo powtarza się (jedna karta na
    przegródkę — przegródka mieszana to jedna karta z `needs_review`);
  - ustawia miejsce karty na kod przegródki (`payload.location = "M19/07"`), ignoruje `location`
    i `crop` z wywołania;
  - ustawia ilość jako „około”: `instock_unknown = true` przy każdej karcie (liczba albo kubełek
    od asystenta zostaje jako szacunek);
  - nie stosuje ilości podanej przy pozycji (`qty` dotyczy jednej rzeczy, nie pudełka);
  - `box_hint` = to pudełko, jeśli asystent nie podał innego;
  - miniatura karty = wycinek przegródki; przy zatwierdzeniu część dostaje **najpierw wycinek
    przegródki, potem całe zdjęcie** (`payload.cell_photo`);
  - klucz dokładania (`part_key`) obejmuje przegródkę, więc dwie przegródki z tą samą nazwą to dwie
    karty, a ponowienie wywołania niczego nie dubluje.
- **Jedno wywołanie.** Serwer od d8e69f8 dokłada brakujące karty przy ponownym wywołaniu, ale zasadą
  jest JEDNO `intake_propose` z wszystkimi niepustymi przegródkami — mówi to nagłówek pozycji
  i instrukcje bazowe (`base.md`, wersja 2026-11-27.2).
- **Zasady dla modelu** (nagłówek + `base.md` §5): pusta przegródka = brak wpisu; nazwa na poziomie
  rodziny („Rezystory THT”, „Kondensatory elektrolityczne”, „Diody LED 5 mm”), konkretne oznaczenie
  tylko gdy wyraźnie czytelne na etykiecie; ilość z grubsza (`amount` albo `bucket`); wysokości,
  dokładne ilości i dane elektryczne pomijać; przegródka mieszana = jedna karta z
  `needs_review: true` i rodzajami w `note` („mieszane: rezystory THT, diody 1N4148”).
  Nieczytelną przegródkę można dodatkowo zgłosić pytaniem `ask_question` (P8.1,
  `docs/pytania-asystenta-hub2.md`) — opcjonalnie, karta z `needs_review` wystarcza.

## 3. Blokada i ponowne rozpoznanie

- Zmiana trybu (ustawienie, rogi, wyłączenie) jest **zablokowana, gdy rozpoznanie jest zlecone
  i jeszcze nie dało propozycji** (`recognize_requested_at` ustawione, brak czekających kart) —
  wtedy asystent może właśnie ciąć to zdjęcie. 409: „Rozpoznanie jest zlecone — najpierw je
  wycofaj, potem popraw pudełko.” Wycofanie to istniejące `POST /api/intake/{id}/recognize?wanted=false`.
  To ta sama reguła co blokada zleceń (`docs/blokada-zlecen-hub2.md`): „Rozpoznaj” w kolejce ma
  własny stan i nie wchodzi do tabeli `job`.
- Gdy karty już czekają, rogi wolno poprawić (karty mają własne adresy wycinków i się nie
  zmieniają), a potem „Analizuj ponownie” (`/reanalyse`) rozpoznaje według nowych rogów.
- Pozycja zatwierdzona albo odrzucona: zmiana odmówiona (jak notatka i ilość).
- Tryb nie działa dla: pozycji nie-zdjęciowej, sztuki z odzysku (`recovery`), dodatkowego ujęcia
  (wtedy dotyczy pozycji głównej).

## 4. Endpointy

Wszystkie odpowiedzi błędów: `{"detail": "<zdanie po polsku>"}`; 404 = nie ma pozycji, 409 = nie
wolno teraz / nie da się (powód w `detail`), 400 = złe dane.

| Metoda i adres | Ciało / parametry | Odpowiedź |
|---|---|---|
| `POST /api/intake/photo` | nowe pole formularza `whole_box` = id pudełka (opcjonalne; bez `parent_id` i `recovery`) | jak dotąd `item`; gdy trybu nie dało się ustawić, zdjęcie i tak zostaje, a w odpowiedzi jest `whole_box_error` |
| `GET /api/intake/{id}/box` | — | **stan** (niżej) |
| `PUT /api/intake/{id}/box` | JSON `{"box": 41 \| "M19", "corners": [[x,y]×4]?}` | stan; bez `corners`: te same rogi, gdy pudełko to samo, inaczej domyślne |
| `DELETE /api/intake/{id}/box` | — | `{"active": false}` |
| `GET /api/intake/{id}/box/crop` | `g`, `q`, `v`, opcjonalnie `w` ∈ {160, 480, 800, 1024, 1568} (domyślnie 800) | JPEG jednej przegródki |
| `GET /api/intake/{id}/box/sheet` | `q`, `v`, opcjonalnie `w` (domyślnie 1200) | JPEG: wyprostowane pudełko z narysowaną siatką i numerami — podgląd cięcia |

Pozycja kolejki dostaje pole `whole_box`: `null` albo `{"box_id", "corners_set"}`; w liście
`GET /api/intake` dodatkowo `"box_code": "M19"` — wystarczy, żeby narysować znaczek „całe pudełko
M19”. Karty propozycji z takiego zdjęcia mają w `payload` pola `cell` (numer przegródki) i
`cell_photo` (adres wycinka), `location` = kod przegródki, `instock_unknown: true` (ilość „około”);
miniatura karty (`photo_url`) to wycinek przegródki.

**Stan** (`GET`/`PUT`):

```json
{
  "active": true,
  "problem": "",
  "locked": "",
  "box": {"id": 41, "code": "M19", "name": "M19 REZYSTORY THT"},
  "rows": 3, "cols": 5,
  "corners": [[0.05,0.05],[0.95,0.05],[0.95,0.95],[0.05,0.95]],
  "corners_set": false,
  "photo_url": "/api/intake/842/photo?v=…",
  "sheet_url": "/api/intake/842/box/sheet?q=…&v=…",
  "cells": [
    {"n": 1, "r": 0, "c": 0, "h": 1, "w": 1, "code": "M19/01", "location_id": 512,
     "quad": [[x,y]×4], "crop_url": "/api/intake/842/box/crop?g=3,5,0,0,1,1&q=…&v=…"}
  ]
}
```

Nieaktywny: `{"active": false, "problem": "<powód albo pusty>", "box": {…} | null, …}` z kodem 200.
`locked` = powód, dla którego `PUT`/`DELETE` są teraz odmówione (pusty = wolno) — przycisk
„Popraw rogi” jest wtedy nieaktywny z tym zdaniem w podpowiedzi.

## 5. Dla interfejsu (hub2)

Wszystko w `pwa/hub2/` (stary `pwa/hub/` zamrożony). Teksty w `i18n/pl.json` i `en.json`.
Przyciski według `docs/przyciski-hub2.md`, pojawianie się według `docs/ruch-hub2.md`.

1. **Wybór przy dodawaniu (ekran Dodaj).** Obok zwykłego zdjęcia cicha opcja „Zdjęcie całego
   pudełka…”. Otwiera wspólne okno miejsca (`openChooser('place', …)` z `choose-place.js`)
   **ograniczone do pudełek z siatką** (`box.layout?.cells.length > 1`, bez pudełek odzysku
   i projektów), `cells: false` (tap w pudełko wybiera je, nie rozwija przegródek), tytuł
   „Które pudełko jest na zdjęciu?”. Po wyborze aparat/galeria; wysłanie
   `POST /api/intake/photo` z `whole_box=<id>`. Gdy odpowiedź ma `whole_box_error` — dymek z tym
   zdaniem (zdjęcie zostało jako zwykłe). Po wysłaniu od razu otwiera się edytor rogów (pkt 3).
2. **Okno pozycji.** Pozycja ze zdjęciem (nie z odzysku, czekająca) ma w menu „To zdjęcie całego
   pudełka…” (ten sam wybór pudełka → `PUT /box` bez rogów → edytor). Pozycja w trybie ma znaczek
   „całe pudełko M19” (z `item.whole_box`), a pod zdjęciem dwa ciche przyciski: „Popraw rogi”
   i „Zwykłe zdjęcie” (`DELETE /box`, z cofnięciem przez `PUT` poprzedniego stanu). Gdy
   `GET /box` zwraca `problem` — ten tekst pod znaczkiem. Gdy `locked` — przyciski nieaktywne
   z podpowiedzią.
3. **Edytor rogów** (arkusz na całą wysokość): zdjęcie główne (`photo_url`, `w=1568`) dopasowane do
   ekranu; 4 przeciągane uchwyty z numerami 1–4 (1 wyróżniony: „róg przegródki 01”); na bieżąco
   rysowane linie siatki tą samą homografią co serwer (SVG albo canvas nad zdjęciem), numery
   przegródek w środkach komórek. Mysz i dotyk przez Pointer Events (`setPointerCapture`), uchwyt
   44 px; klawiatura opcjonalnie: Tab między uchwytami, strzałki = 0,5% (z Shift 2%). Rogi
   w ułamkach względem **wyświetlanego** zdjęcia (obrazek z `photo_url` jest już po obrocie EXIF).
   Główny przycisk „Gotowe” = `PUT /box {box, corners}`; ciche „Podgląd cięcia” i „Anuluj”.
4. **Podgląd cięcia:** `sheet_url` (wyprostowane pudełko z siatką) albo siatka miniatur z
   `cells[].crop_url&w=160` w układzie pudełka. Z niego „Popraw rogi” wraca do edytora.
5. Potem zwykłe „Rozpoznaj” (`POST /api/intake/{id}/recognize`) — bez zmian. Karty wracają jak
   zwykle, jedna na przegródkę, z miejscem `M19/07`, ilością „około” i miniaturą przegródki.

Homografia w JS (ta sama co serwer) — z rogów `p1..p4` (TL, TR, BR, BL) punkt siatki
`(u, v)` ∈ [0,1]² (u = kolumna/cols, v = wiersz/rows):

```js
// Square-to-quad (Heckbert): returns (u, v) -> [x, y] in the same units as the corners.
function squareToQuad([[x0,y0],[x1,y1],[x2,y2],[x3,y3]]) {
  const dx1 = x1 - x2, dx2 = x3 - x2, dy1 = y1 - y2, dy2 = y3 - y2;
  const sx = x0 - x1 + x2 - x3, sy = y0 - y1 + y2 - y3;
  const den = dx1 * dy2 - dx2 * dy1;
  const g = (sx * dy2 - dx2 * sy) / den, h = (dx1 * sy - sx * dy1) / den;
  const a = x1 - x0 + g * x1, b = x3 - x0 + h * x3, d = y1 - y0 + g * y1, e = y3 - y0 + h * y3;
  return (u, v) => { const w = g * u + h * v + 1; return [(a * u + b * v + x0) / w, (d * u + e * v + y0) / w]; };
}
```

Linia siatki = odcinek między obrazami dwóch punktów siatki (homografia zachowuje proste).
Przy przegródkach scalonych rysuje się tylko obwódki komórek z `cells` (`quad` z serwera po
`PUT`, na żywo z funkcji wyżej).

## 6. Czego nie ma

- Automatycznego wykrywania rogów pudełka.
- Liczenia sztuk — ilość jest zawsze „około”, do poprawy przez człowieka.
- Zmian w starym froncie `pwa/hub/` i w listach narzędzi silników.
