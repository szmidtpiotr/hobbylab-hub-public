# 16 — Funkcje Kadru do odwzorowania w hubie (spis z 2026-11-16)

Spis zrobiony przez agenta z kodu Kadru (`bench-cam/kadr/assets/*.js`, `bench_cam.py`) po uwadze Piotra,
że ekran kamery w hubie ma umieć wszystko, co Kadr. To lista kontrolna przenosin — stan w `PLAN.md`
(„Etap 7 — kamera: pełne odwzorowanie Kadru”).

I read all four Kadr files in full (`app.js`, `api.js`, `viewer.js`, `index.html`, plus `i18n.js`) and the server handlers and helpers in `bench_cam.py`. Below is the full inventory. Paths are relative to the page: the UI calls `state`, not `/state`, so it also works when mounted under a prefix such as `/modules/camera/`. When the UI says "GET /state", read it as `<base>/state`.

**Files**
- ~/projects/electronics-DIY/bench-cam/kadr/index.html
- ~/projects/electronics-DIY/bench-cam/kadr/assets/app.js
- ~/projects/electronics-DIY/bench-cam/kadr/assets/api.js
- ~/projects/electronics-DIY/bench-cam/kadr/assets/viewer.js
- ~/projects/electronics-DIY/bench-cam/kadr/assets/i18n.js
- ~/projects/electronics-DIY/bench-cam/bench_cam.py (HTTP handlers at lines 1529–2002; helpers at 257–470 and 723–1430)

======================================================================
## 0. Startup, routing, global behaviour
======================================================================

**Choosing real or mock mode**
- `?mock=1` or a `file:` URL forces mock mode.
- Otherwise the app sends `GET state` with a 1.5 s timeout. If the response is OK and its JSON has a `camera` key, it uses the real API; if not, mock mode.

**Initial load (all in parallel)**
- `GET /cameras`. If that fails, it builds the camera list from `/state.cameras` using hard-coded fallback capabilities.
- `GET /state`, `GET /photos`, `GET /recovery`, `GET /recovery/locations`, `GET /photos/dir`.
- The last three fall back to empty values if they fail.
- Photos are sorted newest first by the number in the id. Any photo without `view` gets `view = [0,0,1,1]`.

**Routes (hash)**

| Hash | View |
|---|---|
| `#/na-zywo` | live |
| `#/zdjecia` | gallery |
| `#/zdjecia/Z12` | photo detail |
| `#/odzysk` | recovery |
| `#/odzysk/Z9` | recovery, that board |
| `#/ustawienia` | settings |
| `#/pomoc` | help |
| `#Z12` (old format) | photo detail |

- Changing views calls `pushState`. Both `popstate` and `hashchange` re-route and close any open modal (but not the wizard).
- A photo id that doesn't exist sends you to the gallery.

**Wizard trigger**
- Opens if `localStorage kadr.setupDone` is not set and there are zero cameras, or if the URL contains `?setup`.

**Background polling (real mode only, skipped while the tab is hidden)**
- Every 3 s:
  - On the live view: `GET /state`. It replaces `S.st`, redraws the overlay if the markers changed, and re-renders the controls.
  - Always: `GET /photos`. For each id it hasn't seen before, it shows "Nowe zdjęcie Zx (spoza tej karty — może od asystenta)" and refreshes the strip.
- Every 15 s: `GET /version` → `{kadr:<mtime int>}`. The first value is remembered. If it changes, the page reloads — unless a modal or overlay is open, or a Warsztat send is in progress.
- Every 15 s while on the recovery view (not while storing): `GET /recovery/locations`. It only overwrites the compartment field if the field still holds the old suggestion or is empty, and isn't focused.

**Stream connection cleanup**
- A MutationObserver watches for removed `<img>` elements whose src contains `/stream` and sets their src to `data:,`.
- `Viewer.destroy` does the same.
- Reason: Chrome allows only 6 connections per host. The server also limits each IP to 3 streams and closes the oldest.

**Mock-only events**
- `api.on(fn)` delivers `{type:'answer', id, k}` events, but only in mock mode. The real API never emits any.
- `api.events()` (`GET /events?since=`) is defined but never called, and the server has no `/events` route (it returns 404).
- So the "Dziennik" (log) is purely client-side.

======================================================================
## 1. Screens, panels and dialogs
======================================================================

### 1.1 Shell (always visible)

**Header**
- Logo + "Kadr" → live view.
- Tabs: "Na żywo", "Zdjęcia", and "Odzysk" (only if `settings.recoveryOn`).
- The Odzysk tab shows an amber badge = number of boards where `status==='waiting'` OR `proposed>0`.
- The Zdjęcia tab stays highlighted in the photo detail view too.

**Search box `#q`**
- Placeholder "Szukaj: Z14, „zasilacz”, mikroskop…", with a `/` key hint.
- Typing sets `S.f.q`. If you are not on the gallery, it switches to the gallery (grid mode) and keeps focus and caret.
- Hidden at widths ≤1024 px.

**Other header items**
- "tryb pokazowy" label in mock mode.
- "?" button → help view.
- Gear button → settings.

**Footer status bar**
- Current message (HTML; may contain action buttons, see below). Default: "Gotowe. Spacja robi zdjęcie."
- "Dziennik (N)" button → log popover.
- "↶ Cofnij: <label> Ctrl+Z" — shown only when the current view's undo stack is non-empty.
- On the right:
  - live view: `resolution W×H · fps kl./s · pan° / tilt°` (pan/tilt only if the camera can pan);
  - always: photo dir, with `/home/<user>` shown as `~`.
- Hidden at ≤640 px.

**Mobile bottom nav (≤640 px)**
- ◆ Na żywo, ▦ Zdjęcia, ♻ Odzysk (if enabled), ⋯ Więcej (settings).

**Clickable buttons inside status messages**
Every `data-a` element works anywhere, including inside the status message: "otwórz" (open photo), "wyślij do Warsztatu", "kopiuj" (copy text), "cofnij" (undo).

### 1.2 Live view ("Na żywo")

**Left column: camera tiles (one per camera, in config order)**
- Thumbnail: `GET cameras/<id>/thumb.jpg` (404 hides it).
- "NA ŻYWO" tally on the active camera.
- Name, kind text, and the key number 1..n.
- Kind text: network → "sieć · 720p"; can pan → "4K · gimbal"; otherwise "1080p".
- Disconnected cameras show as a dashed, non-clickable tile labelled "brak".
- Clicking a tile → switch camera (see 2.1).
- "+ Dodaj kamerę" button → Add camera dialog.
- Assistant card: shown if `aiOn` and some board has `status==='waiting'`. Text: "<Zx> czeka na analizę. Napisz w terminalu:", plus a copy button for `/odzysk Zx` (the first waiting board).

**Centre toolbar**
- Tool segment:
  - "◆ Znacznik [Z]"
  - "⌖ Celuj tutaj [C]" — only if `capabilities.pan`
  - "⬚ Wycinek [W]"
- If the current tool isn't available, it falls back to marker.
- Tip text depends on the tool, or shows the Warsztat-mode tip (highlighted teal).
- Preview zoom: "−" (×0.8), percentage readout, "+" (×1.25), "1:1" (reset).
- "Siatka C×R" toggle button.

**Centre viewer** (see 1.9 for mechanics)
- Source: `stream?fps=8&_=<counter>` — always the active camera; the id is ignored.
- Aspect ratio from the camera's resolution. `S.st.rotate` is applied as a CSS rotation of the image.
- Rulers: column letters A.. on top, row numbers 1.. on the left; the hovered column/row is highlighted.
- HUD top-left: camera name in upper case; "Z GÓRY"/"ZWYKŁY" if the camera has modes; "ZOOM x,x×" if it has zoom; "↻ N°" if rotated.
- HUD top-right: "kursor C4" (the cell under the cursor).
- Overlay, drawn when `S.overlays` is on:
  - grid, if `gridOn`;
  - live markers `S.st.markers` as amber diamonds with the number;
  - the Warsztat rectangle (teal, labelled "do Warsztatu — spacja") — drawn even when overlays are off.
- If there is no source: "<name> nie odpowiada / Sprawdź kabel…".

**Clicking or dragging on the image**
- Marker tool: tap toggles a marker (see 2.2).
- Aim tool: tap = aim (see 2.3).
- Crop tool, or Warsztat mode active: drag a rectangle (more than 8 px each way).
  - Warsztat mode: the rectangle is stored as `S.wz.rect`.
  - Otherwise: immediate capture of that region (see 2.6).

**Right column: controls**
Only the controls the camera's capabilities allow are shown.
- Header: "Sterowanie · <model>".
- No hardware controls at all → card "Bez sterowania z programu" with `c.notes`, or a default text (an extra line for the microscope).
- **pan/tilt:**
  - D-pad ▲◀⌂▶▼. Arrows are disabled at range ends; ⌂ = home.
  - Two position bars, OBRÓT (pan) and POCHYLENIE (tilt), showing the angle; they turn red with a "koniec zakresu w lewo/prawo/dół/górę" text at the ends.
  - Step segment 1° / 5° / 15° (client state `S.step`, default 5).
- **zoom:** range slider from `caps.zoom[0]` to `[1]`, step 0.1, labelled "Zoom kamery x,x×". Note under it: "Zoom kamery przesuwa kadr — znaczniki znikną."
- **modes:** segment "Z góry na biurko" (overhead) / "Zwykły" (normal). With overhead and pan, it adds a hint that pan rotates the picture.
- **focus:**
  - Segment "Ostrość auto" / "Ręczna".
  - When manual: a slider over `focus_range` (default 0–100) labelled "Ostrość ręczna".
- **image / exposure / white balance:** an "Obraz" section with:
  - preset buttons, per camera, from `settings.presets[camId]`; default list `[{name:'Ring LED'},{name:'Dzień'}]`;
  - "+ zapisz bieżące" (save preset);
  - "Ekspozycja i obraz ›" button, which also shows the current summary: "ISO x · 1/y" when manual, otherwise "auto <comp>". It opens the exposure dialog.
- **software_rotate:** "Obrót obrazu w programie N°" with buttons ↺5°, ↺90°, 0°, ↻90°, ↻5°, and the note "Pamiętany osobno dla każdej kamery."

**Bottom strip**
- Big shutter "Zdjęcie · spacja". It flashes on success. In Warsztat mode it does the Warsztat send instead.
- "⇪ Wgraj / z telefonu" → file picker (`accept=image/*`, multiple).
- "Do odzysku / zdjęcie płytki" (if `recoveryOn`) → New board dialog.
- "Do Warsztatu" toggle (`aria-pressed`). Subtitle "zdjęcie części", or "WŁĄCZONY · spacja" when on.
- "+ Ujęcie" toggle — only shown when `lastIntake` exists. Subtitle "do #n (Zid)" or "WŁĄCZONY · spacja".
- Last 10 photos as thumbnails, labelled with the id plus short meta:
  - "odzysk" for recovery boards;
  - "wycinek Zparent" for crops;
  - otherwise camera name + " · ◆N" if it has markers.
  - New photos are outlined in teal for 10 s.
  - Click → photo detail.
- "Wszystkie zdjęcia ›" → gallery.

### 1.3 Gallery ("Zdjęcia")

**Left filter panel** (hidden on mobile until "Filtry" is toggled)
- Kamera: one chip per camera, multi-select (`S.f.cams`).
- Rodzaj (single select, `S.f.kind`):
  - Wszystko = all
  - Zdjęcia = `source=='camera'`
  - Wycinki = `source=='crop'`
  - Z telefonu = `source=='upload'`
  - Odzysk = `p.recovery` is truthy
  - Warsztat = `warsztat[]` is non-empty
  - Od asystenta = `author=='assistant'`
- Ma: Znaczniki (has markers), Notatkę (has a note) — toggles.
- Kiedy:
  - Zawsze;
  - Dziś (the date equals today);
  - Ten tydzień (within 7 days of `max(now, newest photo)`).
- Bottom:
  - "Kosz N" chip — toggles trash mode; the count comes from `GET /photos/trash`;
  - "Otwórz katalog w plikach ↗";
  - the current directory path.

**Search rules**
- Every whitespace-separated word must appear in this text: id, note, camera name, "wycinek <parent>", the recovery board description, the created timestamp, and the marker labels.

**Warsztat photos hidden by default**
- Photos that were sent to Warsztat are hidden unless one of these holds: kind is "warsztat", `localStorage kadr.showWz` is true, or the query equals the photo id in upper case.
- A notice line reads "Ukryto N zdjęć wysłanych do Warsztatu…" with a "Pokaż" / "Ukryj je" toggle.

**Header**
- "Zdjęcia", "<shown> z <total>".
- "⇪ Wgraj zdjęcia" (upload).
- On mobile: "Filtry ●" and "Kosz" chips.
- "Wyczyść filtry" when any filter is active (it also clears the search box).

**Photo grid**
- Grouped by day: "<weekday> <day> <month in genitive> · rano/popołudnie/wieczór" (before 12 / before 18 / later). Each header shows the time range.
- Each card shows:
  - the thumbnail;
  - a tag: "ODZYSK · stored/(stored+proposed)" for recovery boards, otherwise "WARSZTAT", or "wycinek Zp";
  - the id badge;
  - a ✓ checkbox (toggles selection without opening the photo);
  - meta: camera name (or "wycinek" / "z telefonu"), time, "◆ N", and the note — or the board description for recovery boards.
- Clicking a card opens the photo.

**Empty states**
- "Nic tu nie pasuje" when filters hide everything.
- "Pudełko jeszcze puste" when there are no photos.

**Selection bar** (when `S.sel` is non-empty)
- "N zaznaczone" plus the list of ids.
- "Porównaj przed / po" — only when exactly 2 are selected.
- "Do kosza Del".
- "×" clears the selection.

**Trash mode**
- Header "Kosz", "N zdjęć · numery nigdy się nie powtórzą…", "← Wróć do zdjęć".
- "Opróżnij kosz": the first click turns it into "Na pewno? Kliknij jeszcze raz" for 4 s; the second click empties.
- Cards: thumbnail at 60 % opacity, id, "usunięte HH:MM" (see the bugs list), and a "Przywróć" button.
- Empty: "Kosz jest pusty".

### 1.4 Photo detail

**Top bar**
- "← Zdjęcia".
- "‹ <older id>" and "<newer id> ›" (disabled at the ends).
- The id as the title.
- Info: camera name (or "wycinek"), weekday, date, time, W×H.
- Buttons:
  - "Płytka do odzysku" — if `recoveryOn` and this isn't already a board → dialog.
  - "Otwórz w odzysku ›" — if `p.recovery`.
  - "Do Warsztatu", with a "✓ " prefix if already sent.
  - "+ Ujęcie do #n" — only if `lastIntake` exists, `lastIntake.id !== p.id`, and this photo was never sent.
  - "⇩ Pobierz" (real mode): a link to `photos/<id>.jpg?raw=1` with `download="<id>.jpg"`.
  - "Do kosza" (danger).

**Toolbar**
- Tool segment "◆ Znacznik [Z]" / "⬚ Wycinek [W]".
- "Siatka" toggle.
- "↶ Cofnij Ctrl+Z".
- Zoom percentage.
- "Całość" (reset zoom).

**Viewer**
- Source `photos/<id>.jpg?raw=1&scale=0.5`; at zoom >1.6 it switches once to the hi-res `photos/<id>.jpg?raw=1`.
- Uses the photo's own `cols`/`rows` (default 12×8) for the grid and rulers.
- HUD top-right "pole C4"; bottom-right shows the big id.
- Markers are drawn with labels; the selected marker gets a white outline.

**Right panel**
- **Notatka:** a textarea that saves itself (debounce 700 ms). Status text: "Piszesz…" → "Zapisana HH:MM". Placeholder "Co tu widać? Asystent też to przeczyta."
- **Znaczniki · N:** "Usuń wszystkie" button. Each row has a diamond with the number, a label input (saved on `change`), and the cell name. Quick-label buttons for the selected marker (or the last one): "zimny lut", "mostek", "brak elementu", "do sprawdzenia". With no markers: a hint.
- **"Zapytaj asystenta"** card (if `aiOn`): a copy button with the text `/kamera co to jest przy <id> <target>?`, where target = "znacznik <selected n>", else "znacznik <last n>", else "pole C4".
- **"Historia tego zdjęcia":** this photo's undo stack, newest first ("HH:MM · label").
- **"Plik":**
  - "<id>.jpg · oryginał bez nakładek";
  - "Wycinek z <parent>" link;
  - "Wycinki: <child ids>" links (children = photos whose `parent === id`);
  - "Pokaż w katalogu ↗" (open folder).

### 1.5 Recovery ("Odzysk")

If `recoveryOn` is off, the view redirects to live. With no boards: an empty state with a "Do kamery" button.

Selected board = `S.recId`, or the first in the list. Board detail = `GET photos/<id>.json`, followed by `GET recovery/<id>/status`.

**Session bar**
- "Sesja odzysku", "<id> · <board>".
- Segmented progress bar: stored (teal), proposed (amber), questions (dashed), skipped (grey).
- Counts: "N w pudełku (M szt.)", "do wylutowania", "pytania", "pominięte".
- "Następna przegródka" = `loc.suggestion` (default P1-01).
- "Podsumowanie dnia" button.

**Left column**
- Board list: thumbnail, id, and either "czeka na analizę" (waiting with no candidates) or "stored z stored+proposed" + " · pytanie".
- "+ Nowa płytka" → New board dialog.
- Hint text and a frame legend: propozycja / w pudełku / twoje pytanie / pominięte.

**Centre**
- "✏ Zapytaj o element [Q]" toggle (ask tool ↔ select tool).
- Tip text.
- Zoom percentage, "Pokaż elementy" (fit the bounding box of all candidates, 5 % margin), "Cała płytka" (reset).
- Viewer: the board photo with candidate frames:
  - colour/style by status: proposed amber solid; stored teal with fill; skipped grey dashed; question white dashed;
  - the active one drawn last, thicker, with an amber tint;
  - each frame labelled "K<k>" with a status diamond.
- The pending ask rectangle is drawn labelled "pytanie".
- Tapping a frame selects the smallest frame containing the point (tolerance 0.004).
- Ask tool: drag → `askRect`.
- Below: "Asystent: <recovery.summary>".
- On redraw the viewer keeps its zoom and pan (`S.recZoom`); otherwise it auto-fits to the candidates.

**Right column**
- **Ask card** (when `askRect` is set): "Zaznaczony element", an optional question textarea, "Zapisz do analizy AI (Enter)", "Anuluj". Drawing another rectangle quietly saves the previous one with its text.
- **Waiting card:** if there are no candidates and the status is waiting — "Czeka na analizę", plus a copy button for `/odzysk <id>`.
- **"Do wylutowania · N":**
  - the active proposed candidate as a full card (see below);
  - other proposed candidates as rows: K#, name, stars, cell.
- **"Pytania · N":** dashed rows with "czeka".
- **"Gotowe i pominięte":**
  - stored rows show the location ×qty;
  - skipped rows show "przywróć" — clicking a skipped row un-skips it.
- **Active non-proposed candidate → info card:**
  - stored: "W pudełku: P1-04 × n", or in a bag "W torebce <intake_label> — ten numer napisz na torebce"; plus "· Part-DB #id";
  - Warsztat stage text (from `/status`) and links:
    - "Otwórz kolejkę w Warsztacie" → `https://warsztat.example.com/#dodaj` (stage check, or no stage);
    - "Karta części #p w Warsztacie" → `…/#c/<partId>`;
  - why text;
  - "Przywróć do propozycji" (if skipped);
  - "Usuń pytanie" (if question, or `asked_by=='piotr'` and skipped).
- **Proposed candidate card:**
  - K#, name;
  - pills: "pole <cell>", package, "? niepewne — notes";
  - why text; error text in red;
  - a warning when `loc.full`;
  - stars ★☆ (out of 3) + `rating_why` + project;
  - inputs: Przegródka (`#loc`, pre-filled with the suggestion; placeholder "pełne" when full) and Szt. (`#qty`, number, min 1, default `c.qty || 1`);
  - buttons: "Wyjęte ✓ Enter" (primary), "Pomiń", "Do torebki", and "Usuń pytanie" if `asked_by==='piotr'`;
  - a help line listing the occupied compartments (`loc.used`), which also hosts the error and join prompts.
- At the bottom: "Usuń płytkę z odzysku". The first click changes it to "Na pewno? Zdjęcie zostaje w galerii."; the second click executes.

**Stage texts (from `/status`)**
- `check`: "W Warsztacie: do sprawdzenia — …"
- `place`: "Rozpoznane — … Do odłożenia"
- `placed`: "Odłożone do pudełka docelowego — przegródka wolna"
- `rejected`: "Wyrzucone przy weryfikacji — przegródka wolna"
- No stage: "Wysłane do Warsztatu"

### 1.6 Settings ("Ustawienia")

Left nav sections: Kamery; Zdjęcia i kosz; Siatka i znaczniki; Obraz i presety; Odzysk i magazyn (opcjonalne); Asystent AI (opcjonalne); Wygląd i wielkość; Skróty. Plus "Uruchom kreator od nowa".

**Kamery**
- "+ Dodaj kamerę" button.
- Per camera row:
  - ▲/▼ reorder;
  - key number; thumbnail (greyed if disconnected); name and model;
  - connected status;
  - resolution;
  - capability summary (ruch, zoom a–b×, tryby, ostrość, ekspozycja, obraz — or "tylko podgląd i zdjęcia");
  - "Edytuj"/"Zamknij". The edit area holds:
    - Nazwa input;
    - "Domyślny obrót" segment 0/90/180/270 (client-side until saved);
    - "Zapisz";
    - "Usuń kamerę" — two clicks: "Na pewno? Zdjęcia zostają."

**Zdjęcia i kosz**
- Directory input + "Zmień" + "Otwórz w plikach ↗".
- "Ostatnio:" buttons for recent directories (click = set immediately).
- "Jakość JPG" 85/90/95/100 — client setting only.
- Checkbox "Przy przybliżonym podglądzie zapisuj też pełną klatkę" (`fullFrame`) — client setting only.
- Kosz card with a count and an "Otwórz kosz" button (goes to the gallery in trash mode).

**Siatka i znaczniki**
- Kolumny (2–26) and Wiersze (2–20) number inputs + "Zapisz siatkę".
- "Wielkość rombów i etykiet": Małe / Średnie / Duże (`labelSize` s/m/l → diamond half-size 14/18/24 px).

**Obraz i presety**
- Per camera with image controls: preset pills, each with × to delete. Default list: Ring LED, Dzień.

**Odzysk i magazyn**
- Checkbox `recoveryOn` (hides the tab and the buttons).
- Part-DB card: status text + "Sprawdź połączenie".
- Read-only "P{pudełko}-{przegródka}" field, and "Następna podpowiedź: <suggestion>".

**Asystent AI**
- Checkbox `aiOn` (shows the assistant hints and copy buttons).
- A static card explaining `/kamera` and `/odzysk Z9`.

**Wygląd i wielkość**
- Motyw: Ciemny / Jasny / Jak system (`theme` dark / light / auto).
- Wielkość przycisków: Zwykłe / Duże (`size` normal / big; big sets button height to 56 px).

**Skróty**
- The keys table, plus a tip about a USB foot pedal mapped to Space.

Toggling a checkbox saves the settings and re-renders the tabs (badge, Odzysk visibility).

### 1.7 Help ("Pomoc")
- `GET /help.json` → `{base, endpoints:[{group, method, path, desc}]}`, grouped by `group`.
- Above it:
  - an "Jak rozmawiać z asystenten" card explaining the vocabulary: photo Z14, cell C4, marker 1, candidate K3, compartment P1-04;
  - the keys table;
  - a static table "Nowe adresy, których potrzebuje ten interfejs".

### 1.8 Dialogs and overlays (rendered into `#layer`)
- **Generic modal:** scrim + side sheet on the right (default), or a centred box. Clicking the backdrop closes it. Esc closes it. The first input or button is focused.
- **Peek modal** (exposure dialog only): no dimming and no backdrop, so the live picture stays visible and usable.
- **Add camera** (centre-right sheet)
  - Tabs "Wykryte w USB" / "Strumień sieciowy (adres)".
  - **USB tab:** `GET /cameras/detect`. One radio row per device: name · dev · resolution, with "NOWA" or "już dodana jako „X”" (disabled). The first free device is preselected.
  - With a device selected:
    - a preview image (currently a hard-coded mock path, see bugs);
    - Nazwa input (default "Kamerka boczna");
    - Obrót obrazu 0/90/180/270;
    - a "Co ta kamera umie" card with ✓ / — pills;
    - "Anuluj", "Dodaj i zrób zdjęcie próbne".
  - **URL tab:** stream address input (placeholder `http://192.0.2.200:8080/?action=stream`), Nazwa (default "Drukarka"), "Sprawdź adres" with a result message, "Anuluj", "Dodaj kamerę".
- **Exposure & image** (peek) — "Ekspozycja i obraz · <cam>". See 2.13.
- **Save preset** (centre): Nazwa input (placeholder "np. mata nocą"), Anuluj / Zapisz. Enter saves.
- **New board** (centre): "Nowa płytka do odzysku". The text explains it photographs the camera, or the visible fragment if zoomed. "Opis płytki — jedno zdanie" (`#board`), "Anuluj", "Zdjęcie do odzysku". Enter submits.
- **Mark existing photo as board** (centre): "<id> jako płytka do odzysku", a description input (`#board2`), Anuluj / Oznacz.
- **Compare before/after** (centre, 1100 px wide)
  - The older id (by number) is "PRZED", the newer is "PO".
  - Two stacked images (`api.img`); the top one is clipped by `clip-path inset(0 0 0 X%)`, with a split line.
  - A slider 0–100 (default 50) moves the clip and the line. HUD labels PRZED / PO.
- **Log popover ("Dziennik"):** anchored above the status-bar button. Lists `S.log` (time HH:MM + text; errors in red), newest first, max 200 entries. A transparent backdrop or × closes it.
- **Day summary** (centre): fetches `GET photos/<id>.json` for every recovery board. Lists all stored candidates as "Zx · Kk | name | location ×qty", with totals.
- **First-run wizard** (full screen, `.wiz`): the left aside has the logo, a heading, a 4-step list, and "Pomiń — znam to".
  - Step 1 "Którą kamerę widzisz?": radio list = connected configured cameras (`dev = 'cam:<id>'`) + detected untaken USB devices. "Dalej: nazwa →".
  - Step 2 "Jak ją nazwiemy?": live preview with a grid overlay (CSS 12×8). Name input plus quick buttons Stół / Mata / Mikroskop / Drukarka. Wstecz / Dalej.
    - Default name: "Mata" for a new device, otherwise the existing name.
  - Step 3 "Gdzie trzymać zdjęcia?": directory input plus quick buttons `~/kadr/zdjecia`, `~/Obrazy/warsztat`, `~/projekty/zdjecia`. "Dalej: pierwsze zdjęcie" then:
    - for a new device: `POST /cameras {...raw detect entry, name, model}`;
    - for an existing camera: `PATCH /cameras/<id> {name}`;
    - then `POST photos/dir?path=` (errors ignored) → `GET /cameras` + `GET /photos/dir` → `POST camera?name=<id>` → `GET /state` → step 4.
  - Step 4: preview + a shutter button (Space works too) → `POST /photos/capture` → "Jest! To twoje Zx." → "Zaczynamy →" sets `kadr.setupDone` and goes to live. "Pomiń" also sets `setupDone`.

### 1.9 Viewer component (shared by live, photo and recovery)
- The image and a canvas overlay sit in one layer, which is CSS-transformed by `translate(tx,ty) scale(z)`.
- Zoom limits: 1 to `maxZoom` (default 16), clamped so the image always covers the viewport.
- The image can show a sub-rectangle `view [x0,y0,x1,y1]` of the source (via CSS sizing). Rotation is a CSS rotate.

**Input**
- Wheel: zoom around the cursor (`exp(-deltaY*0.0015)`).
- Double-click: reset.
- Right or middle drag: pan.
- Two-finger pinch: zoom.
- One finger: pans when zoomed and not in rectangle mode.
- Left button in rectangle mode: drag a rectangle. It must be more than 8 px each way; it is reported in 0–1 fractions of the full frame, as `[x0,y0,x1,y1]` normalised min/max.
- Tap = pointerup with less than 5 px of movement.
- Context menu is suppressed.
- Pointer hover reports a fraction for the cursor HUD and ruler highlighting.

**Helpers**
- `visible()` = the currently visible fraction rectangle.
- `focus(rect, margin)` zooms to a rectangle (max 6×).

**Drawing**
- Grid: dark line offset by 1 px plus a light line.
- Marker: diamond of half-size `s/z`, amber fill, number inside, optional label box to the right (flips left at the edge).
- Candidate frame: centre (x,y) with half-sizes (w,h), style by status, a "K#" label tag above the box (below if no room).
- Temp rectangle: dashed white.
- Canvas resolution = devicePixelRatio × min(z, 3).

**Cell naming:** letter A.. by column + (row+1); e.g. "C4".

======================================================================
## 2. Actions → HTTP
======================================================================

In real mode every request goes through one helper. A response is an error if its status is not OK or the JSON has an `error` key; the error message is `d.error`. Errors are shown in red in the status bar and the log.

**2.1 Switch camera** (tile click, keys 1–9, M = next connected camera)
- `POST camera?name=<id>`, then `GET state`.
- Server: rejects an unknown id (400); switches the grabber; saves it to config; **clears the live markers**; returns the state.
- Disconnected camera → client error "<name> jest odłączona", no request.
- Re-selecting the already-active camera on the live view does nothing.

**2.2 Live markers** (marker tool, tap)
- Hit test: Manhattan distance in screen pixels < (`sizePx`+4)/z × 1.2.
- Tapping an existing marker removes it. Otherwise it adds `{x:round4, y:round4, n:max(n)+1}`.
- `POST markers/set`, JSON body = the full array `[{x,y,n},...]`.
- Server keeps only `x`, `y`, `n` and returns the state.
- An undo entry restores the previous array via `markers/set`.
- The server also has `POST /marker?x=&y=`, `/markers/clear` and `/markers/delete?n=`; the UI doesn't use them.

**2.3 Aim** (aim tool, tap; only when the camera can pan)
- `POST aim?x=&y=` (fractions, 4 decimals), then `GET state`.
- Server: un-rotates the point by the software rotation, computes the spherical aim, **and zooms ×2 by default** (the `zoom` query defaults to 2 relative to the current zoom, max 4). Clears the markers.

**2.4 Move** (D-pad, arrow keys)
- `POST move?pan=<dp*step>&tilt=<dt*step>&raw=1`, then `GET state`.
- The client refuses (red message) at the range end; one move at a time (`moving` lock).
- Server snaps to whole degrees, clamps, and clears the markers.

**2.5 Home:** `POST home` → pan 0, tilt 0, zoom 1, markers cleared; then `GET state`.

**2.6 Capture photo** (shutter, Space)
- If no explicit rectangle and the viewer is zoomed (z > 1.01), it adds `view = V.visible()`.
- `POST photos/capture[?x0=&y0=&x1=&y1=][&via=crop|wz]`. `via` is only for the server log.
- Server: takes a frame newer than the click (wakes the camera, up to 15 s), applies the software rotation, and saves the full frame.
  - Saved meta: `source:'camera'`, camera, the current live markers, cols/rows, author, and `pan_deg`/`tilt_deg`/`zoom`/`mode` for the "stol" camera.
  - With a rectangle it also creates a crop child (`source:'crop'`, `parent`) and **returns the crop**.
  - 503 `{error}` if there is no frame.
- Client:
  - reloads `/photos`;
  - marks the new id and its parent as "new" for 10 s;
  - flashes the shutter;
  - status: "Zx zapisane HH:MM [· widoczny fragment, całość w Zparent] · [wyślij do Warsztatu] · [otwórz]";
  - undo deletes `[id]` or `[id, parent]`.
- `capture.via='crop'` comes from the crop tool's rectangle on live. The Wycinek tool on live is simply "capture this region".

**2.7 Crop an existing photo** (photo view, Wycinek tool, drag)
- `POST photos/<id>/crop?x0=&y0=&x1=&y1=` (fractions of that photo).
- Server: sorts and clamps; rejects a region smaller than 0.01 per side; saves a new photo `source:'crop'`, `parent:id`, `crop:[..]`, carrying the markers inside the crop (re-mapped).
- Client: reloads photos; undo = delete the crop; status "Zn — wycinek z Zid · otwórz"; stays on the parent photo.

**2.8 Photo markers and labels** (photo view)
- Tapping an existing marker the first time selects it (`S.selMarker`, no request). Tapping the selected marker again deletes it. Tapping empty space adds `n=max+1` and selects it.
- `POST photos/<id>/markers-set`, JSON body = the full array (including `label`).
- **The server keeps only `x`, `y`, `n` — labels are dropped** (see bugs).
- Label input `change` or a quick-label button → `setLabel` → `markers-set` with the label changed. An empty label removes it.
- "Usuň wszystkie" → `markers-set []`.
- Every change pushes onto the photo's undo stack.

**2.9 Note:** `POST photos/<id>/note`, raw text body (Content-Type unset, string). The server stores up to 2000 chars and returns the meta. Debounce 700 ms; undo restores the previous text.

**2.10 Send to Warsztat**
- Photo-view "Do Warsztatu", or "wyślij do Warsztatu" in a status message:
  - `POST photos/<id>/to-warsztat`
- "+ Ujęcie do #n" (extra shot):
  - `POST photos/<id>/to-warsztat?parent=<lastIntake.n>`
- Server: multipart upload to `<warsztat_url>/api/intake/photo` (`photo`, optional `location_hint` from `?note=` — which the UI never sends, optional `parent_id`). It appends `{intake_id, sent_at, extra_shot?}` to `meta.warsztat`.
  - Returns `{id, intake_id, shots, warsztat:<base url>}`.
  - 502 `{error}` on failure.
- Client:
  - pushes onto `p.warsztat`;
  - sets `lastIntake = {n: intake_id, id: (parent ? previous id : this id), shots}` in `localStorage kadr.lastIntake`;
  - status "Zid wysłane do Warsztatu — pozycja #n w kolejce" or "…dołączone do pozycji #n — ujęć: k".
  - If an extra-shot send fails, it clears `lastIntake`.
- **Warsztat mode on live** (the strip toggles):
  - "Do Warsztatu" arms `S.wz={extra:false}`; "+ Ujęcie" arms `{extra:true}` (needs `lastIntake`). Clicking the same button again disarms.
  - Persisted in `localStorage kadr.wz` (only the `extra` flag).
  - While armed: dragging on the image draws `S.wz.rect` (no capture). Esc clears the rectangle.
  - Space (or the shutter) → capture (with `view=rect` if one is set, `via=wz`) → `to-warsztat` (with `parent` if `extra`, or if Shift+Space).
  - It keeps one send in flight at a time (`busy`). The rectangle is cleared after each send; the mode stays armed.
  - The tip text explains these options.

**2.11 Upload from phone**
- Hidden `<input type=file accept=image/* multiple>`.
- Files are uploaded one after another: `POST photos/upload?name=<filename>`, body = raw file bytes, Content-Type = the file type.
- Server: max 40 MB (413/400). Decodes with PIL (HEIC fails with a message), applies the EXIF rotation, strips EXIF, re-encodes JPEG q92.
  - Meta: `source:'upload'`, `camera:'telefon'`, `filename`, `author:'user'`, the grid cols/rows, no markers.
  - Also accepts `?note=` (UI doesn't send it).
- Client: progress "Wgrywam a z b: name"; per-file errors in red; at the end reloads photos and goes to the gallery (kind=all) with "Wgrane: Z…".

**2.12 Download / raw / thumbnails**
- Download link: `photos/<id>.jpg?raw=1`.
- Viewer: `photos/<id>.jpg?raw=1&scale=0.5`, hi-res `photos/<id>.jpg?raw=1`. Note: with `raw=1` the server returns the original and ignores `scale`.
- Without `raw`, the server renders the grid, markers and id label; params `grid=0`, `markers=0`, `label=0`, `scale`, `cols`, `rows`. Kadr never uses this mode.
- Thumbnail: `photos/thumbs/<id>.jpg` (480 px; the server falls back to the trash thumbnail).
- Trash image: `photos/trash/<id>.jpg` (exists, unused by the UI).
- Camera thumbnail: `cameras/<id>/thumb.jpg`.
- Live: `stream?fps=8`.
- `GET /snapshot.jpg?scale=&grid=&settle=&cols=&rows=` exists; the UI doesn't use it.

**2.13 Exposure & image dialog** (peek modal)
- **Exposure** (if `caps.exposure`):
  - Segment "Auto z korektą" / "Ręcznie: ISO i czas" (the latter only if `caps.exposure` contains "manual").
  - Switching: `POST exposure?auto=1&comp=<c|50>` or `POST exposure?auto=0&iso=<iso|400>&shutter=<s|100>`, then the dialog re-renders.
  - Auto: slider "Korekta jasności" 0–100 (default 50). Manual: slider ISO `caps.iso`, and "Czas 1/N s" `caps.shutter_1_over`.
  - Slider input is debounced 200 ms: `POST exposure?<key>=v&auto=1&comp=…` or `&auto=0&iso=…&shutter=…` (it always resends the whole group).
  - Server: auto via XU register (2=auto, 1=manual); comp 0–100 mapped to (v−50)×6; ISO clamped 50–6400; shutter 1–10000.
- **Image:** one slider per `caps.image` entry (brightness → Jasność, contrast → Kontrast, saturation → Nasycenie, sharpness → Ostrość konturów), 0–100, default 50.
  - `POST image?<key>=v`, debounced 200 ms.
- **White balance** (if `caps.white_balance`):
  - Segment "Balans bieli: auto" / "Ręcznie" → `POST image?white_balance_automatic=1|0`, then `GET state`.
  - Slider "Balans bieli (K)" over the `caps.white_balance` range (default 4000) → `POST image?white_balance_temperature=v`. The server switches auto WB off on its own when only the temperature is sent.
  - Auto mode is detected as `st.image.white_balance_automatic !== 0`.
- "Domyślne" → `POST image?reset=1`. Server: brightness, contrast, saturation, sharpness = 50; WB auto; auto exposure; compensation 0. Then `GET state`.
- "Gotowe" closes.

**2.14 Presets (client-only storage)**
- Stored in `localStorage kadr.settings.presets[camId]` = `[{name, image?, exposure?}]`. Default `[{name:'Ring LED'},{name:'Dzień'}]`, which has no values.
- "+ zapisz bieżące" → name dialog → pushes:
  - `{name, image: copy of S.st.image, exposure: auto===false ? {auto:0,iso,shutter} : {auto:1,comp}}`.
- Clicking a preset: if it has `image` → `POST image?<all image keys>`; then if it has `exposure` → `POST exposure?<keys>`. Status "Preset „X”".
- Settings › Obraz: × deletes a preset (from the list, defaults included).
- There is no "Mata" preset in the code. "Mata" is only the wizard's default camera name.

**2.15 Software rotation** (per camera)
- Buttons d ∈ {−5, −90, 0, +90, +5}: new value = 0 if d==0, else `(cur+d) mod 360`, then mapped to the range −180..180.
- `POST rotate?deg=<nv>`. Server normalises, stores it in `CFG.rotate[activeCam]`, **clears the live markers**, returns the state.
- Client: `V.setRotate` (CSS rotation of the image).
- The server rotates the stream, captures and thumbnails itself. So with a non-zero angle, the stream frames are already rotated server-side; the CSS rotation is applied on top. Replicate the existing UI's behaviour carefully here.
- Server alternative: `?by=` (relative); the UI doesn't use it.

**2.16 Pan / tilt / zoom / mode / focus**
- Zoom slider: input debounced 250 ms → `POST zoom?z=<v>` (server clamps 1–4 and clears the markers) → client clears its local markers. The HUD updates immediately.
- Mode: `POST mode?name=overhead|normal` (server clears the markers).
- Autofocus: `POST autofocus?on=1|0`.
- Manual focus: slider debounced 150 ms → `POST focus?value=<v>` (the server also turns autofocus off; clamp 0–100).
- Pan/tilt are shown as position bars only — there are no pan/tilt sliders; movement is by the D-pad, arrows, or aim.

**2.17 Grid**
- Toggle (button or G): client-only `S.gridOn` — draws or hides the grid on all viewers.
- H: client-only `S.overlays` — hides the grid and markers, but not the Warsztat rectangle or the recovery frames.
- Settings: `POST grid?cols=<2..26>&rows=<2..20>` (client clamp; the server clamps 1–52 and saves to config).
  - Applies to new photos; old photos keep their own `cols`/`rows`.
  - Status "Siatka c×r: pola A1…<L><r>".

**2.18 Delete / trash / restore**
- Gallery selection "Do kosza" or the Del/Backspace key, and photo-view "Do kosza" or Del:
  - `POST photos/delete-many`, JSON body `["Z1",…]` → `{deleted:[…], refused:[…]}`.
  - A photo is refused if any of its candidates has `status=='stored'`.
  - Undo = restore. Status "Do kosza: … · cofnij".
  - Refused ids show an error: "części z tej płytki są w Part-DB — zdjęcie zostaje".
  - From the photo view, it then opens the next photo at the same index (or the previous one), else the gallery.
- Restore: `POST photos/restore`, JSON body `[id]` → `{restored:[…]}`. Moves the jpg, json and thumbnail back.
- Trash list: `GET photos/trash` → an array of photo metas plus `deleted_at`.
- Empty trash: `POST photos/trash/empty` → `{removed_files:n}` (two-click confirm).
- The server also has `POST photos/<id>/delete` (single); the UI uses `delete-many`.
- Ids are never reused (`next_id` in config, plus the ids found in the trash).

**2.19 Recovery flows**
- **New board from the camera:** New board dialog → capture with `{recovery:true, board}`:
  - `POST recovery/new?board=<text>[&x0..y1]`. If the active viewer is zoomed, `view` is added (see bugs).
  - Server: capture (+ crop) → then the request logic on the resulting id → returns the meta.
  - Default text "płytka bez opisu".
  - Status "Zx czeka na analizę · napisz /odzysk Zx · kopiuj". If started outside the live view, it opens the recovery view on that board.
- **Mark an existing photo:** `POST recovery/<id>/request?board=<text>`.
  - Server: sets `recovery.status='waiting'` (unless it is already 'analyzed'), `requested_at`, `board` (max 200 chars).
  - Client goes to the recovery view on it.
- **Board list:** `GET recovery` → summaries (see 3).
- **Board detail:** `GET photos/<id>.json` (full meta with `candidates[]` and `recovery{}`).
- **Warsztat stages:** `GET recovery/<id>/status` → `{photo, items:[{k, stage, part_ids?}], error?}` (proxied from bom-agent `/api/recovery/source/<id>`). Redraws only if something changed.
- **Compartments:** `GET recovery/locations` → `{used:[…], suggestion, slots:[{slot,name,…}], full, boxes, error?}`. Fetched on load, after each store, when a candidate row is clicked, and every 15 s.
- **Ask about an element:** `POST recovery/<id>/ask?x0=&y0=&x1=&y1=&text=<q or "Co to jest i czy warto wylutować?">`.
  - Server appends a candidate: `{k:max+1, status:'question', asked_by:'piotr', question, name:'Pytanie: …', cell, x,y (centre), w,h (half, min 0.005), asked_at}`. Sets `recovery.status='waiting'`.
  - Client: reloads the recovery list and detail; selects the new k (unless saving quietly); status "Zapisane do analizy… /odzysk id · kopiuj".
- **Wyjęte (store):**
  - Client: `normLoc` accepts `P1-4`, `1-4`, `1/4`, `#P1.04` → `P1-04`. It also normalises on the field's `change`.
  - Invalid input → red message "„x” to nie przegródka…".
  - If the compartment is in `loc.used` and this isn't a join: shows "W P1-04 leży już: <slot name>." with a button "To ta sama rzecz — dołóż do P1-04" (= store with `join`), or the user types a free compartment.
  - Request: `POST recovery/<id>/<k>/store?location=P1-04&qty=N[&join=1]`.
  - Server:
    - marks the candidate 'storing' (blocks re-entry for 120 s);
    - sends a crop of the candidate (1.6× margin) to Warsztat — either `/api/intake/photo` (fields `location_hint`, and `recovery` JSON with name, mpn, package, why, stars, etc.; plus a note "N sztuk" if qty > 1), or for join `/api/recovery/join`;
    - updates the candidate: `status:'stored'`, `location`, `qty`, `intake_id`, `intake_label`, `stored_at`, `bag`, `joined`, `partdb_id`;
    - on failure it reverts to `status:'proposed'` with an `error` field and returns 400.
  - Returns the meta; the client reads `candidates[k]`, and a status of 'error' is treated as a failure.
  - Guards: `S.storing` lock, then a 1.5 s cooldown during which the next card's "Wyjęte" is disabled.
  - Undo = unstore.
  - Status: "Kk w P1-04 · wysłane do Warsztatu do sprawdzenia · <intake_label>", or "dołożone do P1-04 (ta sama rzecz)".
- **Do torebki (bag):** `…/store?location=&qty=N&bag=1` (no compartment). Status "Kk do torebki — napisz na niej <intake_label>" (big, red).
- **Unstore** (undo): `POST recovery/<id>/<k>/unstore`. The server deletes the intake from Warsztat (only while it is pending). It errors for joined items and for legacy Part-DB items.
- **Skip / unskip:** `POST recovery/<id>/<k>/skip` / `…/unskip` (ignored when the candidate is stored). Undo of skip = unskip.
- **Delete a question:** `POST recovery/<id>/<k>/delete` — removes a question, or a candidate with `asked_by=='piotr'` in proposed/skipped status.
- **Remove a board:** `POST recovery/<id>/remove`. Refused (400) if anything is stored. Drops `candidates` and `recovery` from the meta; the photo stays.
- **Agent analysis** (not used by the UI): `POST recovery/<id>/candidates`, JSON `{board?, summary?, candidates:[…]}`, merged by k.
- **Copy-able command:** `/odzysk Zx` in three places — the live assistant card, the waiting card, and status messages.

**2.20 Copy to clipboard** (`data-a="copy" data-text=…`)
- `navigator.clipboard.writeText` in a secure context, otherwise a textarea + `execCommand('copy')`.
- Status "Skopiowane: …".
- Texts: `/odzysk Zx`, and `/kamera co to jest przy Zx znacznik N?` (or "pole C4").

**2.21 Camera list management**
- List: `GET cameras`.
- Detect: `GET cameras/detect` (errors → `[]`).
- Probe a URL: `POST cameras/probe?url=` (http, https or rtsp; ffmpeg grabs one frame, 12 s timeout) → `{resolution:[w,h], fps:null}`, or 400 `{error}`.
- **Add USB:** `POST cameras`, JSON `{name, model, dev, kind:'usb-uvc', resolution, fps, capabilities, rotate}`.
  - Server uses only `name` (max 40), `kind`, `model` (max 60), `dev` (must exist), `rotate`. The id is a slug of the name (ąćęł… transliterated; `-2`, `-3` on collision).
  - Returns `cam_public`.
- **Add URL:** the client probes first, then `POST cameras {name, model:'strumień <host>', kind:'network-mjpeg', url, resolution, fps, capabilities:{software_rotate:true}}`. The server probes again.
- After adding: `GET cameras` → `POST camera?name=<new>` → `GET state` → live view → test capture → status "Kamera „X” dodana. Zdjęcie próbne: Zn".
- **Rename / default rotation:** `PATCH cameras/<id>`, JSON `{name, rotate}`.
- **Reorder:** `PATCH cameras/<id>`, JSON `{move:-1|1}`.
- **Remove:** `DELETE cameras/<id>` (two-click confirm).
  - Server refuses to remove the last camera ("Zostaw przynajmniej jedną kamerę").
  - If the removed camera was active, the server switches to the first remaining one.
  - Returns `cameras_list`.
- Each is followed by `GET cameras`.

**2.22 Photo directory**
- `GET photos/dir` → `{path, default, home, recent:[…]}`.
- `POST photos/dir?path=<p>` → `{path}`. Must be inside the user's home (400 otherwise). Creates the `.bench-cam/{thumbs,trash}` layout. Keeps up to 8 recent dirs.
- Then reloads photos.
- Open folder: `POST photos/open-folder` → `{path}` (runs `gio open` on the 192.0.2.170 desktop). Status "Katalog otwarty na ekranie komputera z kamerą".

**2.23 Part-DB test:** `GET partdb/test` → `{ok:true, url, token, level}`, or `{ok:false, error}` / `{ok:false, url, error}`. The error is surfaced in red.

**2.24 Version reload:** `GET version` → `{kadr:<int>}` (see section 0).

**2.25 Server routes the UI never calls**
- `POST /goto?pan=&tilt=`, `/sync?pose=`, `/work-pose`, `/wake`, `/config?hfov=&vfov=&pan_sign=&tilt_sign=&idle_sleep_s=`.
- `GET /snapshot.jpg`.
- `POST /photos/<id>/marker|markers-clear|marker-delete|delete`.
- `/marker`, `/markers/clear`, `/markers/delete`.
- `GET /photos/trash/<id>.jpg`.
- Old paths `/kadr`, `/kadr/`, `/stary` → 301 to `/`.

======================================================================
## 3. Data shapes
======================================================================

**GET /state**
- `camera` (active id)
- `cameras {id: {label, connected}}`
- `camera_error`, `sleeping`, `viewers`, `idle_sleep_s`
- `rotate` (degrees, active camera)
- `work_pose {pan, tilt, zoom}`, `gimbal_lock` (bool)
- `pan_deg`, `tilt_deg`, `zoom` (1–4), `autofocus` (bool), `focus` (0–100)
- `cols`, `rows`
- `markers [{x, y, n}]`
- `mode` ("normal" | "overhead")
- `exposure {auto: bool, comp: 0–100, iso, shutter}` (or null)
- `image {brightness, contrast, saturation, sharpness, white_balance_automatic: 0|1, white_balance_temperature}`
- `frame_age_s`
- Note: pan/tilt/zoom/exposure/image always come from the Insta360 device, whichever camera is active.

**GET /cameras**
- `{active, cameras:[{id, name, kind: 'usb-uvc'|'network-mjpeg', model, connected, resolution:[w,h], capabilities, rotate, dev | url}]}`
- `capabilities` for the Insta360: `{pan:[-145,145], tilt:[-90,100], zoom:[1,4], focus:'auto|manual', focus_range:[0,100], exposure:'auto|manual|compensation', iso:[100,3200], shutter_1_over:[30,2000], white_balance:[2000,10000], image:[brightness, contrast, saturation, sharpness], modes:[normal, overhead], software_rotate:true}`
- Any other camera: `{software_rotate:true}`.
- The UI also reads `c.fps` and `c.notes`, which the server doesn't send.

**GET /cameras/detect:** `[{dev, name, resolution, capabilities, taken: false | "<camera name>"}]`

**GET /photos** (newest first) — items are the full photo meta:
- `id` "Zn", `created` "YYYY-MM-DD HH:MM:SS", `width`, `height`
- `source` 'camera' | 'crop' | 'upload'
- `camera` (camera id, or 'telefon'); absent on crops
- `parent` (id or null), `crop` [x0,y0,x1,y1] or null
- `note`, `rotate`, `author` 'user' | 'assistant' (absent on crops)
- `filename` (uploads)
- `cols`, `rows`, `markers [{x, y, n, label?}]`
- `pan_deg`, `tilt_deg`, `zoom`, `mode` (stol captures only)
- `warsztat [{intake_id, sent_at, extra_shot?}]`
- `recovery {status 'waiting'|'analyzed', board, summary?, requested_at, analyzed_at?}`
- `candidates [...]` (see below)
- The client adds `view` ([0,0,1,1]); the mock uses `file` and `deleted`.

**GET /photos/<id>.json:** the same full meta.

**Candidate**
- `k`; `status` 'proposed' | 'stored' | 'skipped' | 'question' (transient: 'storing')
- `name`, `x`, `y` (centre), `w`, `h` (half-sizes, fractions), `cell`
- `package`, `mpn`, `description`, `category_id`
- `why`, `notes`, `uncertain`
- `stars` (0–3), `rating_why`, `project`
- `qty`, `location`, `bag`, `joined`
- `intake_id`, `intake_label` ("P692"), `partdb_id`
- `stored_at`, `error`
- `asked_by` ('piotr'), `question`, `asked_at`

**GET /recovery:** `[{id, created, status, board, proposed, stored, questions, skipped}]`

**GET /recovery/<id>/status:** `{photo, items:[{k, stage: 'check'|'place'|'placed'|'rejected', part_ids:[…]}], error?}`

**GET /recovery/locations:** `{used:[…], suggestion, slots:[{slot, name, …}], full, boxes}`, or `{used:[], suggestion:'', error}`

**GET /photos/dir:** `{path, default, home, recent}`

**GET /photos/trash:** `[photo meta + deleted_at]`

**Other responses**
- `POST to-warsztat` → `{id, intake_id, shots, warsztat}`
- `delete-many` → `{deleted, refused}`
- `restore` → `{restored}`
- `trash/empty` → `{removed_files}`
- `GET /help.json` → `{base, endpoints:[{group, method, path, desc}]}`
- `GET /version` → `{kadr}`
- `GET /events`: **does not exist on the server** (404). The mock-only event shape is `{type:'answer', id, k}`.

======================================================================
## 4. Client-only state a re-implementation must replicate
======================================================================

**In-memory (`S`)**
- `view`, `active` camera, `photoId`, `recId`, `activeK` (selected candidate), `askRect`, `selMarker`.
- `tool`: marker | aim | crop on live; marker | crop on photo; select | ask on recovery.
  - Entering the photo view resets the tool to marker unless it was crop.
  - Recovery always starts with select.
  - Leaving recovery for live turns 'ask' into marker.
  - The tool keys only work in their own views: Q only in recovery; Z/C/W not in recovery; C only if the camera can pan.
- `overlays` (H), `gridOn` (G), `step` (1/5/15).
- `sel` (gallery selection; cleared when leaving the gallery).
- `f` filters `{q, cams[], kind, marks, note, when}`, `galMode` ('grid'|'trash'), `showFilt` (mobile).
- `newIds` (10 s highlight).
- `hist`: undo stacks per key — `live:<camId>`, `photo:<id>`, `rec:<id>`, `gallery`.
  - Ctrl+Z (not while typing) pops the stack for the current view.
  - A delete done from the photo view is pushed to the 'gallery' stack.
- `log` (max 200), `status`, `recZoom` (preserve zoom on recovery redraws), `storing` / `storeArmAt` (1.5 s cooldown).
- `wz` (Warsztat mode `{extra, rect, busy}`), `lastIntake {n, id, shots}`.
- `editCam`, `addPick`, `addRot`, `detected`, `setSec`, wizard state `W`.

**localStorage (prefix `kadr.`)**
- `settings` `{theme, size, recoveryOn, aiOn, labelSize, quality, fullFrame, presets}`
- `lastIntake`, `wz` (`{extra}` or null), `showWz`, `setupDone`, `lang` (i18n; only a tiny English dictionary exists)

**Look**
- `data-theme` = dark | light (auto follows `prefers-color-scheme`); `data-size` = big. The favicon swaps with the theme.

**Mobile ("desktop site" on a phone)**
- Detected when pointer is coarse, `screen.width ≤ 600` and `innerWidth ≥ 1.3×screen`. The page is then CSS-zoomed and the matching `@media` rules are injected (`KADR_NARROW`).
- The viewer uses full width at ≤1024 px.

**Keyboard (none of these fire while typing, except Esc and the Enter cases)**

| Key | Action |
|---|---|
| Space | live: capture, or Warsztat send if armed (auto-repeat ignored); wizard step 4: capture |
| Shift+Space | Warsztat mode: send as an extra shot to the last item |
| 1–9 | switch camera by list position |
| M | next connected camera |
| Z / C / W / Q | tools (marker / aim / crop / ask) |
| G | grid toggle |
| H | overlays toggle (status message) |
| / | focus search, or go to the gallery |
| Arrows | live: gimbal by step (up = tilt +); photo: ←/→ older/newer photo |
| Enter | recovery: "Wyjęte" for the active proposed candidate. In `#loc`: store. In `#board`: new-board shoot. In `#askq` (no Shift): save the ask. In `#pname`: save the preset |
| Del / Backspace | gallery: delete the selection (Del also deletes the open photo in the photo view) |
| Ctrl/Cmd+Z | undo |
| Esc | in order: close modal (not the wizard) → clear the Warsztat rectangle → clear `askRect` → leave ask tool → clear the gallery selection → blur the focused input |

Keys are ignored while a modal is open, apart from Esc and the Enter-in-field cases.

**Mouse/touch:** wheel or pinch to zoom, double-click to reset, right/middle drag to pan, one-finger pan when zoomed.

======================================================================
## 5. Server/UI mismatches a re-implementation should know about
======================================================================

1. **Marker labels are lost.** `markers-set`, both live (`/markers/set`) and per photo (`/photos/<id>/markers-set`), keeps only `{x, y, n}`, so labels typed in the photo view vanish on reload (bench_cam.py lines 1888 and 1984). Searching by label only works until then.
2. **Trash shows no deletion time.** The trash card reads `p.deleted`, but the server sends `deleted_at`.
3. **Part-DB test shows nothing useful on success.** The UI prints `r.server`, but the server returns `url`, `token` and `level`.
4. **Two settings do nothing.** `quality` (JPG quality) and `fullFrame` are never sent to the server. Zoomed captures always save the full frame plus a crop.
5. **Presets live only in the browser.** Presets are per-browser in localStorage. The two defaults (Ring LED, Dzień) have no values, so clicking them only shows a status message.
6. **The live stream ignores the camera id** — it always shows the active camera.
7. **New boards from the Recovery tab can be cropped wrongly.** `recNewDialog` → `capture()` uses the current viewer, so if the board view is zoomed, the new board photo is cropped using the recovery viewer's visible rectangle.
8. **Add-camera USB preview** uses the hard-coded `mock/photos/Z16.jpg` even in real mode.
9. **Aiming also zooms ×2** (server default for `zoom`).
10. **Live markers get cleared** by the server on move, zoom, home, mode, rotate, camera switch and aim. The client relies on the 3 s state poll to show this.
11. **`raw=1` ignores `scale`**, so the "half-size" viewer image is actually full resolution.
12. **The status bar shows "undefined kl./s"** — it reads `c.fps`, which the real `/cameras` doesn't provide.
13. **The day summary says "Wszystko jest już w Part-DB"**, but since ADR-027 pieces go to the Warsztat queue first, so this is out of date.
14. **`GET /events` doesn't exist**, so the "assistant answered" notifications happen only in mock mode. In real mode, new assistant photos are only noticed through the 3 s `/photos` poll.
15. **Note encoding:** `POST note` is sent as a plain string body with no Content-Type. The server decodes UTF-8 and caps it at 2000 chars.