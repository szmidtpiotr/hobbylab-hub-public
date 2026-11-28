# Usuwanie w nowym interfejsie (hub2): przegląd i jedna zasada

Stan na 2026-11-25. Dotyczy tylko nowego interfejsu `pwa/hub2/`. Stary `pwa/hub/` jest zamrożony i
pominięty. Reszta tego dokumentu to przegląd sprzed wdrożenia (opisuje, co było i co zmienić); stan po wdrożeniu jest w sekcji niżej.

## Stan po wdrożeniu (2026-11-25)

Wdrożono punkt P3.1 planu: jedna zasada usuwania zależna od odwracalności. Poniższy przegląd zostaje
bez zmian jako uzasadnienie; tu jest tylko to, co zrobiono i czym zrobiony stan różni się od propozycji.

**Co zrobiono**

- `confirmTap` (`pwa/hub2/core.js`) jest odporny na to, co wcześniej go psuło: drugie stuknięcie w
  ciągu 400 ms po uzbrojeniu nie potwierdza (dwuklik), uzbrojony przycisk jest pamiętany w zmiennej
  modułu (czynność, `data-v`, numer wystąpienia, termin), więc przeżywa każde przerysowanie, także te,
  które robią kamera i tester poza `render()`; wygasa po 4 s, przy zmianie strony i gdy przycisk znika.
  Naraz uzbrojony jest jeden przycisk. Przyjmuje napis i ikonę (`opts.label`, `opts.icon`).
- Własne kopie „stuknij drugi raz” (`md.forget`, `emptyArmed`, `removeArmed` w dwóch plikach) zastąpione
  wspólnym mechanizmem; wszystkie 6 okien `window.confirm` usunięte (4 z nich to nie usuwanie:
  zatwierdzenie zamówienia i dwa założenia pudełka dostały drugie stuknięcie z własnym napisem; dwa w
  testerze to klasa d).
- Okna potwierdzeń `item-delete`, `q-delete-many`, `unit-delete`, `unit-m-delete` usunięte.
- Klasa (d): tester ma okno `tst-confirm` (jak `bat-stop` w baterii): mówi, co się stanie (tym samym
  tekstem, który pokazywało okno przeglądarki), a czynność rusza dopiero z jego przycisku.
- Błąd z klawiszem Enter w polu klucza API naprawiony: Enter zapisuje, „Usuń klucz” to osobny przycisk
  z drugim stuknięciem. Pozostałe formularze sprawdzone skryptem: żaden inny nie ma przycisku
  usuwającego jako pierwszego przycisku wysyłki.
- Serwer (tylko dopisek): `DELETE /api/hub/units/{id}` i `DELETE /api/hub/measurements/{id}` odsyłają
  teraz `batch`.

**Klasa każdej czynności tam, gdzie wyszło inaczej niż w propozycji**

- `unit-delete`, `unit-m-delete`: **(a)**, nie (b). Dowód: `tests/test_stage3_undo.py` usuwa sztukę
  i pomiar przez prawdziwe adresy, cofa przez `batch` i porównuje całość: pola sztuki, numer (np. A5),
  oba pomiary z wartościami i pliki. Pliki pomiarów nie są kasowane z dysku, więc wracają. Po
  usunięciu sztuki ze swojej strony przechodzi się na kartę części, a dymek „Cofnij” zostaje.
- `inv-sec-del`: **(a)**, jak w propozycji. „Niepewne 1” rozstrzygnięte testem: SQLite zapisuje w
  Historii także zmianę zrobioną przez klucz obcy, więc cofnięcie przywraca dział razem z
  wskazaniami pudełek (`test_deleting_a_section_with_boxes_undoes_whole`).
- `prop-reject`, `prop-reject-many`: **zostają jako okna**, wbrew propozycji. Okno nie jest zwykłym
  potwierdzeniem: zbiera opcjonalny powód („dlaczego”), który czyta asystent; otwarcie okna i
  naciśnięcie jego przycisku to wyraźny drugi krok. Rozstrzygnięcie koordynatora.
- Klasa (b) przez `confirmTap` obejmuje teraz też `pins-unlink`, `pins-cancel`, `review-cancel`,
  `sort-plan-drop`, `meas-detach`, `outbox-drop`, `cover-clear`, `gh-remove`, `rec2-delq`,
  `cs-preset-del`, `ai-key-clear` (nowa) oraz `item-delete`, `q-delete-sel`, `thing-discard`,
  `thing-shot-del`.
- Napis „Usuń opis” przy `pins-unlink` zostaje: test `test_hub2_texts_extend_the_old_ones...` zabrania
  po cichu zmieniać istniejące teksty. Klucze usuniętych okien (`add.queue.remove_title` i pięć
  innych) też zostają w plikach tekstów, bo ten sam test wymaga, żeby hub2 miał wszystkie klucze
  starego interfejsu; w spisie zgodności mają status „zmieniona celowo”.

**Liczby po wdrożeniu** (43 czynności, z (d))

| Klasa | Przed | Po |
|---|---|---|
| (a) od razu z „Cofnij” | 11 | 13 |
| (b) drugie stuknięcie | 26 | 22 |
| (b) okno z powodem odrzucenia (zostają) | 0 | 2 |
| (c) przepisanie słowa | 3 | 3 |
| (d) czynność na urządzeniu | 3 | 3 (wszystkie w aplikacji) |

## Jedna zasada

Dziś aplikacja chroni usuwanie na siedem różnych sposobów. Zamiast tego ma obowiązywać jedna
zasada, zależna od tego, czy usunięcie da się cofnąć:

- **(a) Da się cofnąć w Historii** → aplikacja usuwa od razu i pokazuje na dole dymek z przyciskiem
  „Cofnij” (funkcja `undoToast` w `pwa/hub2/core.js:354`). Pytanie przed usunięciem jest zbędne,
  bo pomyłkę naprawia jedno stuknięcie.
- **(b) Nie da się cofnąć, skutek mały** → drugie stuknięcie w ten sam przycisk (funkcja
  `confirmTap` w `pwa/hub2/core.js:363`). Pierwsze stuknięcie zamienia napis na „Stuknij jeszcze
  raz, by usunąć” na 4 sekundy.
- **(c) Nie da się cofnąć, skutek duży** → okno, w którym trzeba przepisać nazwę albo słowo.
- **(d) Czynność na urządzeniu przy stole** (zapis do kości, wgranie firmware, zatrzymanie testu
  baterii) → to nie jest usuwanie. Potrzebne jest potwierdzenie wewnątrz aplikacji, które mówi, co
  się stanie, i osobny, wyraźny drugi krok.

### Jak powstała klasyfikacja

1. Przeczytałem tablice czynności (`data-act`), formularze (`data-form`) i okna (`SHEETS`) we
   wszystkich modułach `pwa/hub2/*.js` oraz wyszukałem słowa usuwające (DELETE, remove, reject,
   clear, forget, trash, `confirm(`, `armed`, `confirmTap`, `undoToast` i polskie „Usuń”, „Wyrzuć”,
   „Odrzuć”, „Wyczyść”, „Odłącz”, „Opróżnij”).
2. Dla każdej czynności przeczytałem kod serwera, który ona woła (`bom_agent/`), a dla modułów
   stanowiska także kod stanowiska w tym samym repozytorium `electronics-DIY` (kamera:
   `bench-cam/bench_cam.py`, bateria: `hobbylab-bench/hobbylab_bench/drivers/battery.py`).
3. Rozstrzygnąłem, czy zmiana trafia do Historii. Historia działa tak: przy każdym zapisie do
   bazy magazynu (`hub.db`) wyzwalacze dopisują wiersz „przed/po”, ale **tylko dla tabel z listy
   śledzonych**: part, part_param, stock, location, media, offer, measurement, rating, category,
   supplier (`bom_agent/store/sqlite_schema.py:22-33`), a później dołączone: module_def,
   part_module_def (`:144`), unit, measurement, media (`:301`), section, part_content, category,
   stock (`:384`), hub_setting (`:412`). **Nie są śledzone**: projekty i wszystko pod nimi (lista,
   linki, zdjęcia, rewizje, montaż), plan rozkładania (`placement`), zapis o etykiecie
   (`part_label`), kolejka Dodaj (osobna baza `bom.db`), ustawienia w `settings.json`, dane na
   stanowisku przy stole.
4. Przycisk „Cofnij” w dymku pojawia się tylko wtedy, gdy serwer odeśle numer operacji (`batch`).
   Każde żądanie zapisu jest jedną operacją (`bom_agent/web.py:273-280`), a cofnięcie to
   `POST /api/history/{batch}/undo` (`bom_agent/web.py:2713`, `bom_agent/store/sqlite.py:1991`).
   Jeśli serwer nie odsyła `batch`, a dodanie go byłoby zmianą serwera, czynność dostaje klasę (b)
   z dopiskiem „po dodaniu batch byłoby (a)”.
5. Sprawdziłem, czy pliki znikają z dysku. W magazynie usuwanie zdjęć i plików usuwa tylko wiersz
   w bazie; plik zostaje na dysku, więc cofnięcie przywraca wszystko
   (`bom_agent/store/sqlite.py:1332`, `:2588`; w całym `store/` nie ma kasowania plików).
   Kasowanie plików jest w kolejce Dodaj (`bom_agent/intake/queue.py:802`, `:868`), przy
   opróżnianiu kosza kamery (`bench-cam/bench_cam.py:1393`, `bom_agent/camera_photos.py:144`),
   przy usuwaniu klucza API (`bom_agent/assistant_api.py:91`) i przy przywracaniu kopii.

## Podsumowanie w liczbach

| | Ile |
|---|---|
| Czynności, które naprawdę coś usuwają albo zastępują | **40** |
| — klasa (a): od razu z „Cofnij” | 11 |
| — klasa (b): drugie stuknięcie | 26 |
| — klasa (c): przepisanie słowa | 3 |
| Czynności na urządzeniu, klasa (d) | 3 |

Jak te 40 czynności są chronione dziś:

| Zabezpieczenie dziś | Ile czynności |
|---|---|
| Żadne (usuwa od razu, bez cofnięcia) | 11 |
| Systemowe okno przeglądarki (`window.confirm`) | 1 (plus 2 w testerze, klasa d, i 3 w Dodaj, które nie są usuwaniem) |
| Własna kopia „stuknij drugi raz” napisana w module | 4 |
| `confirmTap` | 3 |
| Okno z potwierdzeniem | 7 czynności w 6 oknach |
| Przepisanie słowa | 3 |
| Od razu, z „Cofnij” w dymku | 6 |
| Od razu, z własnym cofnięciem (linijka „Cofnij” w Ustawieniach albo cofnięcie w module kamery) | 5 |

Po zmianie **znika 6 okien z potwierdzeniem**: `prop-reject`, `prop-reject-many`,
`q-delete-many`, `item-delete` (`pwa/hub2/add.js:1690`, `:1743`, `:1750`, `:1754`) oraz
`unit-m-delete`, `unit-delete` (`pwa/hub2/units.js:284`, `:287`). Znikają też wszystkie 4 własne
kopie „stuknij drugi raz” i wszystkie 6 systemowych okien przeglądarki (jedno to usuwanie, dwa to
klasa d, trzy w Dodaj to nie usuwanie, ale też powinny odejść; patrz „Nie są usuwaniem danych”).

Zostają, z podanego niżej powodu: dwa okna z przepisaniem nazwy (część, projekt), formularz
przywracania kopii, okno wyboru kierunku scalania części, okno zatrzymania testu baterii i okno
konfliktu pliku w repozytorium.

**Klasa (c)** to usunięcie części, usunięcie projektu i jedna czynność dodana: **przywrócenie
kopii zapasowej** (Ustawienia → Dane). Uzasadnienie: zastępuje całą bazę magazynu, kolejkę,
ustawienia i katalogi plików (`bom_agent/backup.py:250-310`), nie trafia do Historii, a wrócić do
stanu sprzed można tylko kolejnym przywróceniem z kopii „before-restore”, którą serwer robi
automatycznie (`bom_agent/backup.py:266-269`). Ma już okno z wpisaniem słowa „PRZYWRÓĆ”, więc nic
się nie zmienia.

## Tabela główna

Skróty w kolumnie „Klasa”: (a), (b), (c) jak wyżej. „(a, kamera)” znaczy: odwracalne, ale przez kosz
albo cofnięcie modułu kamery, nie przez Historię huba.

### Karta części (`card.js`, `inside.js`, `pins.js`, `review.js`, `units.js`)

| Gdzie (plik:linia, czynność) | Przycisk | Co usuwa | Zabezpieczenie dziś | Historia i „Cofnij” (dowód) | Klasa | Co zmienić |
|---|---|---|---|---|---|---|
| `pwa/hub2/card.js:818` `unbox` | „Wyjmij” | Część wychodzi z pudełka: ostatni wpis stanu zostaje bez miejsca, a przy kilku wpisach ten jeden wpis (z ilością) jest kasowany | Od razu, „Cofnij” w dymku | Tak. `bom_agent/web.py:2981` → `bom_agent/warsztat_edit.py:216-229`; tabela stock śledzona; `batch` z `run_edit` (`bom_agent/web.py:2753-2765`) | (a) | Nic, już zgodne. |
| `pwa/hub2/card.js:827` `photo-del` | „Usuń zdjęcie” | Wiersz zdjęcia części w bazie | Od razu, „Cofnij” | Tak. `bom_agent/web.py:3076-3081` → `bom_agent/warsztat_edit.py:312`, `bom_agent/store/sqlite.py:1332` (tylko wiersz, plik zostaje na dysku), `batch` z `run_edit` | (a) | Nic. |
| `pwa/hub2/card.js:856` `merge-go` (okno `merge-confirm` `:651`) | „Scal” | Jedna z dwóch części znika, jej stany, zdjęcia, sztuki, linki przechodzą do drugiej | Okno wyboru, potem od razu, „Cofnij” | Częściowo. `bom_agent/web.py:3095`, `bom_agent/store/sqlite.py:907-1050`, odsyła `batch`. Cofnięcie **nie przywraca** planu rozkładania, zapisu o wydrukowanej etykiecie ani przypięcia linii projektów do starej części (tabele placement, part_label, project_item nie są śledzone, `sqlite.py:1004-1025`) | (a) | Zostawić okno `merge-confirm`: ono nie pyta „czy na pewno”, tylko pokazuje, która część zostaje, i pozwala zamienić kierunek. Po scaleniu bez zmian. |
| `pwa/hub2/card.js:851` `delete-ask` → okno `delete-part` `:665`, formularz `:709` | „Usuń część…” | Całą część z magazynu, jej zdjęcia, stany, parametry | Przepisanie nazwy | Serwer nie odsyła `batch` (`bom_agent/web.py:3084-3093`, `bom_agent/store/sqlite.py:877-897`). Część wierszy trafia do Historii, ale plan, etykieta i linie projektów nie | (c) | Nic, zostaje okno z nazwą. |
| `pwa/hub2/inside.js:231` `inside-line-del` | ikona kosza, opis „Usuń linijkę” | Jedną linijkę opisu „co jest w środku” | Od razu, „Cofnij” w dymku (przez `done()`, `inside.js:20-26`). Analiza C1 błędnie wpisała to do „bez niczego” | Tak. `bom_agent/web_sections.py:227-231`, odpowiedź z `batch` (`:102-116`), `bom_agent/store/sqlite.py:1487-1491`, part_content śledzone (`sqlite_schema.py:384`) | (a) | Nic. |
| `pwa/hub2/pins.js:204` `pins-unlink` | „Usuń opis” | Tylko powiązanie części z opisem wyprowadzeń; sam opis zostaje | Żadne | W Historii tak (part_module_def śledzone, `sqlite_schema.py:144`; `bom_agent/store/sqlite.py:1837-1847`), ale odpowiedź nie ma `batch` (`bom_agent/pins_api.py:117-125`) | (b) | Dodać `confirmTap(el)` i `return false` po uzbrojeniu. Po dodaniu `batch` do odpowiedzi serwera byłoby (a). Napis „Usuń opis” jest mylący: lepiej „Odłącz opis”. |
| `pwa/hub2/pins.js:208` `pins-cancel` | „Anuluj” (przy zaplanowanym opisie) | Zaplanowane zlecenie dla asystenta (zlecenie dostaje stan „odwołane”, wiersz zostaje) | Żadne | Nie. `bom_agent/pins_api.py:225-237` → `bom_agent/jobs.py:133-143` | (b) | Dodać `confirmTap(el)`. |
| `pwa/hub2/review.js:148` `review-cancel` | „Anuluj” (przy analizie części) | Zlecenie analizy dla asystenta (stan „odwołane”) | Żadne | Nie. `bom_agent/web.py:2537-2552` → `bom_agent/jobs.py:133-143` | (b) | Dodać `confirmTap(el)`. Uwaga: ten przycisk widać tylko podczas czekania na analizę, a wtedy karta przerysowuje się co 3 s (`review.js:42-57`), więc zwykły `confirmTap` straci uzbrojenie; patrz „Ryzyko przypadkowego wywołania”. |
| `pwa/hub2/units.js:387-388` `unit-m-delete` / `unit-m-delete-yes` (okno `:284`) | „Usuń pomiar” | Pomiar sztuki i wiersze jego plików (wykres, CSV) | Okno z potwierdzeniem | W Historii tak (`bom_agent/store/sqlite.py:2456-2466`, pliki zostają na dysku), ale odpowiedź bez `batch` (`bom_agent/web_units.py:179-183`) | (b) | Usunąć okno `unit-m-delete`, na przycisku `confirmTap(el)`, potem DELETE od razu; w dymku po usunięciu dopisać, że można przywrócić w Historii. Po dodaniu `batch` do odpowiedzi byłoby (a). |
| `pwa/hub2/units.js:396-397` `unit-delete` / `unit-delete-yes` (okno `:287`) | „Usuń sztukę” | Sztukę (np. ogniwo A5) ze wszystkimi jej pomiarami | Okno z potwierdzeniem | W Historii tak (`bom_agent/store/sqlite.py:2491-2503`), odpowiedź bez `batch` (`bom_agent/web_units.py:185-189`) | (b) | Jak wyżej: usunąć okno `unit-delete`, `confirmTap`, dymek z informacją o Historii. Po dodaniu `batch` byłoby (a). |

### Pudełka i rozkładanie (`boxes.js`)

| Gdzie | Przycisk | Co usuwa | Zabezpieczenie dziś | Historia i „Cofnij” | Klasa | Co zmienić |
|---|---|---|---|---|---|---|
| `pwa/hub2/boxes.js:1252` `sort-takeout` | „Wyjmij” | Jak `unbox` na karcie (ten sam adres) | Od razu, „Cofnij” | Tak, jak `unbox` (`bom_agent/web.py:2981-2985`) | (a) | Nic. |
| `pwa/hub2/boxes.js:1262` `sort-plan-drop` | „Nie tu” | Propozycję asystenta, do którego pudełka włożyć część | Żadne | Nie. `bom_agent/web.py:2872-2875` → `bom_agent/store/sqlite.py:1904-1915`; tabela placement nie jest śledzona | (b) | Dodać `confirmTap(el)`. Skutek jest bardzo mały (propozycję można zamówić ponownie), ale zasada jest mechaniczna. |

### Dodaj: kolejka, propozycje, zamówienia (`add.js`, `thing.js`)

| Gdzie | Przycisk | Co usuwa | Zabezpieczenie dziś | Historia i „Cofnij” | Klasa | Co zmienić |
|---|---|---|---|---|---|---|
| `pwa/hub2/add.js:1507-1508` `item-delete` / `item-delete-yes` (okno `:1754`), przyciski w `:513` i `:589` | ikona kosza „Usuń z kolejki” | Pozycję kolejki razem ze wszystkimi ujęciami; **pliki zdjęć są kasowane z dysku**; propozycje tej pozycji też | Okno z potwierdzeniem | Nie. `bom_agent/web.py:644-655` → `bom_agent/intake/queue.py:746-806` (kasowanie plików `:802`); baza `bom.db` bez Historii | (b) | Usunąć okno `item-delete`; na ikonie kosza `confirmTap(el)`, potem DELETE od razu i `loadAdd()`. |
| `pwa/hub2/thing.js:385` `thing-discard` (przycisk `:182`) | „Wyrzuć tę rzecz” / „Wyrzuć — uszkodzone albo niewarte (zwolni {slot})” | To samo co wyżej | Otwiera to samo okno `item-delete` | Jak wyżej | (b) | `confirmTap(el)` na przycisku, potem DELETE `/api/intake/{iid}`, zamknąć okno, `loadAdd()`. |
| `pwa/hub2/add.js:1489-1490` `q-delete-sel` / `q-delete-many-yes` (okno `:1750`, przycisk `:709`) | „Usuń zaznaczone ({n})” | Kilka pozycji kolejki naraz, z plikami | Okno z potwierdzeniem | Nie (jak wyżej) | (b) | Usunąć okno `q-delete-many`; `confirmTap(el)` na przycisku z liczbą, potem pętla usuwania. |
| `pwa/hub2/add.js:1451` + formularz `:1826` `prop-reject` (okno `:1690`, przyciski `:422` i `:1687`) | „Odrzuć” | Propozycja asystenta dostaje stan „odrzucona” (wiersz zostaje); gdy była ostatnia, pozycja kolejki może się zamknąć | Okno z polem „dlaczego” | Nie. `bom_agent/web.py:1191-1197` → `bom_agent/intake/proposals.py:683-690`; w aplikacji nie ma przywrócenia | (b) | Usunąć okno `prop-reject`; na obu przyciskach „Odrzuć” `confirmTap(el)`, potem POST od razu. **Do decyzji właściciela:** okno zbierało opcjonalny powód dla asystenta; bez okna powód znika. Propozycja: powód wpisuje się w oknie edycji propozycji (tam jest już pole uwag i „Analizuj ponownie”). |
| `pwa/hub2/add.js:1473` + formularz `:1812` `prop-reject-sel` / `prop-reject-many` (okno `:1743`, przycisk `:700`) | „Odrzuć zaznaczone ({n})” | Kilka propozycji naraz, jak wyżej | Okno z polem „dlaczego” | Nie (jak wyżej) | (b) | Usunąć okno `prop-reject-many`; `confirmTap(el)` na przycisku. Ta sama decyzja o powodzie. |
| `pwa/hub2/thing.js:289` `thing-shot-del` (przycisk `:98`) | „×”, opis „Usuń to ujęcie” | Jedno ujęcie rzeczy w kolejce; **plik zdjęcia kasowany z dysku** | Systemowe okno przeglądarki | Nie. `bom_agent/web.py:657-663` → `bom_agent/intake/queue.py:809-872` (plik `:868`) | (b) | Zamienić `window.confirm` na `confirmTap(el)` (czynność już zwraca `false`). |
| `pwa/hub2/thing.js:360` `meas-detach` (przycisk `:218`) | „Odepnij pomiar” | Pomiar testerem dołączony do rzeczy w kolejce | Żadne | Nie. `bom_agent/web.py:922-935` (pusta treść = odpięcie), baza `bom.db` | (b) | Dodać `confirmTap(el)`. |
| `pwa/hub2/add.js:1415` `outbox-drop` (przycisk `:523`) | „Wyrzuć” | Zdjęcie czekające w telefonie (IndexedDB), które serwer odrzucił na stałe | Żadne | Nie. `pwa/hub2/outbox-hub.js:141-144`, dane tylko w przeglądarce | (b) | Dodać `confirmTap(el)`. Uwaga na odświeżanie ekranu Dodaj co 5 s (patrz niżej). |

### Projekty (`projects.js`, `projwork.js`)

| Gdzie | Przycisk | Co usuwa | Zabezpieczenie dziś | Historia i „Cofnij” | Klasa | Co zmienić |
|---|---|---|---|---|---|---|
| `pwa/hub2/projects.js:336` `proj-delete` → okno `:263`, formularz `:318` | „Usuń projekt…” | Projekt z listą, linkami, rewizjami, zdjęciami i montażem; wiersze jego plików | Przepisanie nazwy | Nie. `bom_agent/web.py:2080-2090` → `bom_agent/projects.py:145-148`; tabele projektu nie są śledzone (wiersze plików są, ale sam projekt nie wraca) | (c) | Nic. |
| `pwa/hub2/projects.js:353` `pl-remove` (przycisk `:252`) | „Usuń pozycję” | Jedną linię listy części projektu | `confirmTap` | Nie. `bom_agent/web.py:2104-2107` → `bom_agent/projects.py:245-253` | (b) | Nic, już zgodne. |
| `pwa/hub2/projwork.js:428` `pw-file-remove` (przycisk `:135`) | ikona kosza „Usuń” | Wiersz pliku projektu na serwerze huba (plik zostaje na dysku) | Od razu, „Cofnij” | Tak. `bom_agent/web_projects.py:301-309` (odsyła `batch`), `bom_agent/store/sqlite.py:2588-2592`. Cofnięcie nie przywraca wyboru okładki, jeśli ten plik nią był (`bom_agent/projects.py:514-522`, nieśledzone) | (a) | Nic. |
| `pwa/hub2/projwork.js:435` `pw-photo-remove` (przycisk `:188`) | „×”, opis „Usuń” | Przypięcie zdjęcia z kamery do projektu (zdjęcie w kamerze zostaje) | `confirmTap` | Nie. `bom_agent/web_projects.py:747-755` → `bom_agent/projects.py:471-475` | (b) | Nic. |
| `pwa/hub2/projwork.js:475` `pw-link-remove` (przycisk `:339`) | „Usuń” | Link projektu (repozytorium, sklep itp.) | `confirmTap` | Nie. `bom_agent/web_projects.py:173-177` → `bom_agent/projects.py:307-311` | (b) | Nic. |
| `pwa/hub2/projwork.js:423` `cover-clear` (przycisk `:231`) | „Usuń okładkę” | Wybór okładki. Obrazek nie znika, ale okładki wgranej z telefonu nie da się potem wybrać z okna okładki (okno pokazuje tylko zdjęcia z kamery i rysunek, `projwork.js:213-233`); trzeba wgrać ponownie | Żadne | Nie. `bom_agent/web_projects.py:413-417` → `bom_agent/projects.py:490`; plik wgranej okładki zostaje (`bom_agent/web_projects.py:419-434`) | (b) | Dodać `confirmTap(el)`. |

### Ustawienia (`settings.js`, `github-settings.js`, `modules.js`)

| Gdzie | Przycisk | Co usuwa | Zabezpieczenie dziś | Historia i „Cofnij” | Klasa | Co zmienić |
|---|---|---|---|---|---|---|
| `pwa/hub2/settings.js:1060` formularz `inv-cat-merge` (widok `:485`) | „Scal” | Kategoria znika, jej części i podkategorie przechodzą do innej | Od razu, potem linijka „Cofnij” pod listą (`settings.js:369-372`) | Tak. `bom_agent/web.py:1378-1395`, `batch` z `inventory_write` (`:1300-1313`), `bom_agent/store/sqlite.py:1375-1401` | (a) | Po zapisie wywołać `undoToast(…, out)` (odpowiedź już ma `batch`, `invWrite` go czyta w `settings.js:560`). Linijka „Cofnij” może zostać albo zniknąć; dymek ujednolica wygląd. |
| `pwa/hub2/settings.js:1134` `inv-sec-del` (przycisk `:513`) | ikona kosza „Usuń dział” | Pusty dział (bez kategorii) | Od razu, linijka „Cofnij” | Tak. `bom_agent/web_sections.py:141-144`, `batch` w `sections_out` (`:90-100`), `bom_agent/store/sqlite.py:612-629`. Zastrzeżenie w „Niepewne” | (a) | Jak wyżej: `undoToast` z `out` w `secWrite` (`settings.js:526-540`). |
| `pwa/hub2/settings.js:1065` formularz `restore` (widok `:594-602`) | „Przywróć” | Cały stan huba zastąpiony kopią | Wpisanie słowa „PRZYWRÓĆ” | Nie w Historii. `bom_agent/web.py:1486-1509` → `bom_agent/backup.py:250-310`; przed podmianą serwer robi kopię „before-restore” (`:266-269`) | (c) | Nic. |
| `pwa/hub2/settings.js:974` formularz `ai-key`, przycisk `name="clear"` (`:300`) | „Usuń klucz” | Klucz API asystenta; **plik klucza kasowany z dysku** | Żadne. Do tego błąd: patrz „Ryzyko przypadkowego wywołania” | Nie. `bom_agent/web.py:2393-2401` → `bom_agent/assistant_api.py:87-91` | (b) | Zmienić „Usuń klucz” na `type="button"` z własnym `data-act` i `confirmTap(el)`, wysyłać `{key: ''}`. To naprawia też błąd z klawiszem Enter. |
| `pwa/hub2/github-settings.js:49` `gh-remove` (przycisk `:29`) | „Usuń” | Zapisany klucz GitHub (GitHub pokazuje klucz tylko raz, więc może go już nie być skąd wziąć) | Żadne | Nie. `bom_agent/web_projects.py:534-538`, zapis w `settings.json` | (b) | Dodać `confirmTap(el)`. |
| `pwa/hub2/modules.js:182` `bench-forget` (przycisk `:78`) | „Odłącz stanowisko” | Parowanie stanowiska i przypisania jego urządzeń; klucz stanowiska przestaje działać | Własna kopia „stuknij drugi raz” (`md.forget`) | Nie. `bom_agent/web.py:2228-2238` → `bom_agent/bench.py:83-89` (`settings.json`) | (b) | Zastąpić własną kopię przez `confirmTap(el)` z `return false`. Uwaga: podczas parowania ekran przeładowuje się co 5 s (`modules.js:164`). |

### Moduł kamery (`cam-photos.js`, `cam-recovery.js`, `cam-settings.js`)

Wszystkie wywołania idą przez hub do stanowiska (`bom_agent/web.py:2642-2690`), a kamerę obsługuje
kod `bench-cam/bench_cam.py` (podpięty w `hobbylab-bench/hobbylab_bench/drivers/camera.py:1-8`).
Historia huba tych zmian nie zna.

| Gdzie | Przycisk | Co usuwa | Zabezpieczenie dziś | Historia i „Cofnij” | Klasa | Co zmienić |
|---|---|---|---|---|---|---|
| `pwa/hub2/cam-photos.js:340` `cam-del-sel` (przycisk `:116`), też klawisze Delete i Backspace (`:415`) | „Do kosza” | Zaznaczone zdjęcia trafiają do kosza kamery | Od razu, „Cofnij” w pasku komunikatów kamery | Odwracalne koszem: `bench-cam/bench_cam.py:844-850` (przeniesienie do kosza), przywrócenie `:1855-1870` | (a, kamera) | Nic koniecznego. Dla jednolitego wyglądu można pokazać dymek `toast(…, false, {label: 'Cofnij', act: 'cam-undo-gallery'})`. |
| `pwa/hub2/cam-photos.js:341` `cam-del-one` (przycisk `:158`), też klawisz Delete (`:412`) | „Do kosza” | Jedno zdjęcie do kosza | Jak wyżej | Jak wyżej | (a, kamera) | Jak wyżej. |
| `pwa/hub2/cam-photos.js:362` `cam-markers-clear` (przycisk `:197`) | „Usuń wszystkie” (znaczniki) | Wszystkie znaczniki na zdjęciu | Od razu, cofnięcie kamery (Ctrl+Z, „Cofnij”) | Odwracalne: `cam-photos.js:271-281` zapisuje stan sprzed i kładzie go na stos cofania | (a, kamera) | Nic. |
| `pwa/hub2/cam-photos.js:347` `cam-trash-empty` (przycisk `:127`) | „Opróżnij kosz” | **Pliki wszystkich zdjęć z kosza na stanowisku i ich kopie na hubie** | Własna kopia „stuknij drugi raz” (`emptyArmed`) | Nie. `bench-cam/bench_cam.py:1393-1400`, `bom_agent/web.py:2668-2669` → `bom_agent/camera_photos.py:144-156` | (b) | Zastąpić wspólnym mechanizmem, ale **nie gołym `confirmTap(el)`**: każda czynność kamery przechodzi przez `quiet()`, które po niej od razu przerysowuje ekran (`cam-photos.js:330`), więc uzbrojenie w samym przycisku zginie natychmiast. Patrz „Ryzyko…”, punkt 3. |
| `pwa/hub2/cam-recovery.js:333` `rec2-remove` (przycisk `:169`) | „Usuń płytkę z odzysku” | Wyniki analizy płytki (kandydaci do wylutowania, pytania); zdjęcie zostaje. Serwer odmawia, gdy coś z płytki jest już w magazynie | Własna kopia (`removeArmed`) | Nie. `bench-cam/bench_cam.py:1793-1800` | (b) | Jak wyżej: wspólny mechanizm odporny na przerysowanie (`quiet()` w `cam-recovery.js:313`). |
| `pwa/hub2/cam-recovery.js:332` `rec2-delq` (przyciski `:120`, `:133`) | „Usuń pytanie” | Jedno pytanie zadane przez Piotra przy płytce | Żadne | Nie. `bench-cam/bench_cam.py:1814-1823` | (b) | Dodać potwierdzenie drugim stuknięciem (z tym samym zastrzeżeniem o `quiet()`). |
| `pwa/hub2/cam-settings.js:210` `cs-remove` (przycisk `:50`) | „Usuń kamerę” | Kamerę z listy stanowiska z jej ustawieniami; zdjęcia zostają | Własna kopia (`removeArmed`) | Nie. `bench-cam/bench_cam.py:1343-1356` | (b) | Jak wyżej (`quiet()` w `cam-settings.js:202`). |
| `pwa/hub2/cam-settings.js:220` `cs-preset-del` (przycisk `:77`) | „×” przy nazwie ustawienia | Zapisane ustawienie obrazu kamery (trzymane w przeglądarce, `cam-core.js:14-18`) | Żadne | Nie | (b) | Dodać potwierdzenie drugim stuknięciem (to samo zastrzeżenie). |

## Czynności na urządzeniu, klasa (d)

To nie jest usuwanie danych w hubie, tylko zmiana stanu sprzętu przy stole. Zasada: potwierdzenie
wewnątrz aplikacji (nie okno przeglądarki), które mówi, co się stanie, i osobny, wyraźny drugi
krok.

| Gdzie | Przycisk | Co robi | Dziś | Co zmienić |
|---|---|---|---|---|
| `pwa/hub2/tester.js:1022` `tst-memsize` | próba rozmiaru pamięci | Zapisuje jeden bajt do kości w programatorze T48 i przywraca go (`ic-tester/host/ictester/memory.py:219-276`); tekst „Próba zapisze do kości w T48 (jeden bajt, potem przywrócony). Kontynuować?” | `window.confirm` | Zamienić na okno w aplikacji (`state.sheet`) z tym tekstem i przyciskami „Anuluj” / „Zapisz do kości”. Okno, a nie drugie stuknięcie, bo ekran testera przerysowuje się po każdej czynności (`quiet()`) i co 15 s (`tester.js:1103`). |
| `pwa/hub2/tester.js:1059` `tst-flash` | wgranie firmware | Wgrywa firmware do Arduino Mega (ok. 30 s, nie odłączać USB) | `window.confirm` | Jak wyżej: okno w aplikacji z tekstem „Wgrać firmware do Arduino Mega? Trwa ok. 30 s, nie odłączaj USB.” |
| `pwa/hub2/battery.js:686-687` `bat-stop` / `bat-stop-yes` (okno `:555`) | „Zatrzymaj test” | Wyłącza obciążenie; trwający test pojemności przepada | Okno z potwierdzeniem, mówi „Obciążenie wyłączy się od razu. Test nie da pojemności.” | Nic. Już spełnia (d). Dopisane przeze mnie do klasy (d), bo to też czynność na urządzeniu. |

Poza zakresem, ale warte uwagi: `pwa/hub2/battery.js:647` `bat-force` uruchamia test mimo
ostrzeżeń sprawdzenia wstępnego, bez dodatkowego pytania.

## bat-clear

`pwa/hub2/battery.js:693` `bat-clear`, przycisk „Następny test” (`battery.js:325`).

**Nie usuwa żadnych danych, których nie ma w hubie.** Przycisk pojawia się tylko, gdy test się
skończył i wynik jest już zapisany przy sztuce (`!running && run.sent`, `battery.js:325`). Wywołanie
idzie przez hub do stanowiska (`/api/hub/modules/battery/call/api/clear`), a tam
`hobbylab-bench/hobbylab_bench/drivers/battery.py:655-666` kasuje tylko zapis bieżącego testu na
stanowisku (`run.json`) i to tylko wtedy, gdy test nie trwa i wynik dotarł do huba; inaczej
odmawia. Plik CSV z próbkami zostaje na stanowisku (`clear()` go nie rusza). Hub ma już wtedy
pełny wynik: wartości, CSV i wykres jako pomiar sztuki (`bom_agent/web_battery.py`, obsługa
`/api/hub/bench/battery/result`, zapis plików `files = [... .csv ...]` i wykresu `.png`).

Klasyfikacja: to nie jest usuwanie. Zmiana: żadna. Analiza C1 słusznie kazała to sprawdzić; wynik
jest uspokajający.

## Ryzyko przypadkowego wywołania

1. **Enter w polu klucza API usuwa zapisany klucz.** Formularz `ai-key`
   (`pwa/hub2/settings.js:295-301`) ma dwa przyciski wysyłki, a pierwszy z nich to „Usuń klucz”
   (`type="submit" name="clear"`), widoczny, gdy klucz jest zapisany. Enter w polu tekstowym
   wysyła formularz przyciskiem domyślnym, czyli pierwszym przyciskiem wysyłki, więc
   `event.submitter.name === 'clear'` (`settings.js:975`) i serwer kasuje plik klucza
   (`bom_agent/assistant_api.py:91`). Kto wklei nowy klucz i naciśnie Enter, traci stary, a nowego
   nie zapisuje. To prawdziwy błąd. Poprawka: „Usuń klucz” jako `type="button"` z `data-act` i
   `confirmTap`, opisana w tabeli.
2. **Podwójne stuknięcie potwierdza `confirmTap` od razu.** `confirmTap` (`core.js:363-380`)
   uznaje za potwierdzenie każde drugie stuknięcie w ciągu 4 s, także po kilku milisekundach.
   Dwuklik myszą albo „podwójne” zdarzenie dotyku usuwa bez świadomego drugiego kroku. To samo
   dotyczy własnych kopii w kamerze i w `modules.js`. Zalecenie: w `confirmTap` ignorować drugie
   stuknięcie w ciągu ok. 400 ms od uzbrojenia.
3. **Przerysowanie gubi uzbrojenie.** `confirmTap` trzyma stan w samym przycisku, a widoki są
   rysowane od nowa przez `innerHTML` (`hub.js:339-379`). Uzbrojenie przepada (bez szkody, ale
   trzeba stuknąć trzeci raz), gdy ekran przerysuje się w ciągu 4 s:
   - ekran Dodaj: co 5 s (`add.js:179-184`, a `load()` zawsze woła `hooks.render()`, `add.js:165`);
     dotyczy `item-delete`, `q-delete-sel`, `prop-reject`, `prop-reject-sel`, `outbox-drop`;
     okna nad tym ekranem przerysowują się tylko przy zmianie pozycji (`add.js:150-155`);
   - karta części w trakcie analizy asystenta: co 3 s (`review.js:42-57`), więc `review-cancel`
     praktycznie nie da się uzbroić;
   - moduł kamery: po **każdej** czynności przez `quiet()` (`cam-photos.js:330`,
     `cam-recovery.js:313`, `cam-settings.js:202`) i co 5 s (`camera.js:106-109`). Tu goły
     `confirmTap(el)` nie zadziała wcale; dlatego kamera ma własne kopie trzymane w zmiennych
     modułu;
   - tester: po każdej czynności (`quiet()`, `tester.js:993`) i co 15 s (`tester.js:1103`);
   - ekran baterii: co 5 s (`battery.js:54-57`);
   - Ustawienia → Stanowiska podczas parowania: co 5 s (`modules.js:164`).
   Zalecenie (tylko interfejs): `confirmTap` zapamiętuje uzbrojony przycisk w zmiennej modułu
   (nazwa czynności + `data-v` + termin), a po każdym rysowaniu (`hooks.afterRender`, a w kamerze
   po `paint()`/`update()`) przywraca wygląd „Stuknij jeszcze raz” pasującemu przyciskowi. Wtedy
   własne kopie w kamerze i w `modules.js` można zastąpić jednym mechanizmem.
4. **Klawisze w galerii kamery.** Delete i Backspace wysyłają zaznaczone zdjęcia do kosza bez
   pytania (`cam-photos.js:412-415`). Backspace łatwo nacisnąć przypadkiem, ale zdjęcia trafiają do
   kosza i wracają przez „Cofnij”, więc to zgodne z klasą (a).
5. **Podwójne zdarzenia przy zapisie są zablokowane.** `guarded()` odrzuca drugi zapis, dopóki
   trwa pierwszy (`core.js:391`), więc podwójne stuknięcie w „Usuń” w oknie nie usunie dwa razy.
   Moduł kamery używa `run()` bez takiej blokady (`cam-core.js:100-109`), ale jego czynności
   usuwające albo są odwracalne, albo mają uzbrojenie.
6. **Przyciski usuwające w formularzach.** Wszystkie pozostałe przyciski usuwające w
   formularzach mają `type="button"` i nie są przyciskiem domyślnym (sprawdzone skryptem na całym
   `pwa/hub2`; także te wstawiane funkcjami pomocniczymi, np. `boxField` w `boxes.js:909-917`).
   Tam, gdzie usuwanie jest celem formularza (`prop-reject`, `delete-part`, `proj-delete`,
   `restore`), Enter w polu powodu albo słowa wysyła je świadomie; to w porządku.
7. **Okna nie przerysowują się same.** Okno jest rysowane od nowa tylko przy zmianie jego opisu
   (`hub.js:565-567`), więc `confirmTap` wewnątrz okna (np. `pl-remove`, `pw-link-remove`) nie
   gubi uzbrojenia.

## Nie są usuwaniem danych

Sprawdzone i pominięte w zasadzie, każde z powodem:

- `add.js:1339` `order-approve-all`: zatwierdza zamówienie, `window.confirm` „Zatwierdzić {n}
  propozycji?”. Nie usuwanie, ale systemowe okno też powinno zniknąć (np. `confirmTap` albo
  istniejące okno `approve-all`).
- `add.js:1353` `prop-line-box` i `add.js:1377` `prop-box`: `window.confirm` „Założyć nowe pudełko
  „{name}”?”. Tworzenie, nie usuwanie; okno przeglądarki do zastąpienia osobno.
- `add.js:1428` okno `approve-all`, `projwork.js:274` okno `pw-rev-confirm`, okno `rate-all` w
  Ustawieniach: potwierdzają zatwierdzenie, zapis rewizji i zlecenie ocen, nie usuwanie.
- `add.js:1304`, `:1315` `item-loose`, `line-loose`; `thing.js:372` `thing-box-clear`;
  `add.js:1448` `prop-edit-box-clear`: zmieniają lub czyszczą wybrane pudełko, można wybrać znowu.
- `add.js:1561` `manual-photo-del`, `add.js:1549` `manual-next`: zdjęcia jeszcze niewysłane z
  formularza ręcznego.
- `inside.js:221` `inside-out`, `card.js:213`: wyjęcie z rzeczy do pudełka albo luzem, z „Cofnij”.
- `series.js:152` `series-undo`: to jest „Cofnij” własnego, przed chwilą dodanego wpisu serii.
- `battery.js:693` `bat-clear`: patrz sekcja wyżej.
- `recovery.js:466` `rec-remove-box` i `settings.js:1127` `recbox-remove`: usuwają z ustawień
  ostatnie, puste pudełko odzysku (przycisk jest tylko przy pustym, `recovery.js:96`); da się dodać
  z powrotem.
- `settings.js:1105` `price-off`: kolejność źródeł cen. `modules.js` `bench-unassign`:
  przypisanie urządzenia, do przywrócenia jednym stuknięciem.
- `cam-live.js:465` `cam-img-reset` („Domyślne”), `cam-live.js:424` `cam-home-save`: ustawienia
  kamery na stanowisku.
- `projwork.js:458` `pw-overwrite` (okno `pw-conflict`, `projwork.js:308`): zapis do repozytorium
  mimo nowszej wersji; poprzednia wersja zostaje w historii git na GitHubie. Okno zostaje, bo
  tłumaczy konflikt.
- `projwork.js:465` `pw-move-yes`: przenosi pliki do repozytorium; pliki na dysku huba zostają
  (`bom_agent/web_projects.py:685-711`).
- `boxwizard.js:254` `wiz-save`: nowy układ przegródek; serwer odmawia, gdy usuwana przegródka nie
  jest pusta (`bom_agent/box_layout.py:113-123`).
- `chat.js:1063` `chat-new`, `:1094` `chat-stop`, `:1098` `chat-reject`, `:1099` `chat-undo`:
  nowa rozmowa (stara zostaje na liście), zatrzymanie odpowiedzi, odrzucenie propozycji asystenta,
  cofnięcie jego zmiany. Czat sam niczego nie usuwa (`bom_agent/chat_actions.py:32`).
- `undo-batch`, `sort-undo`, `hist-undo`, `inv-undo`, `cam-undo`: to są cofnięcia.
- Czynności tylko w widoku: `hub.js:721` `clear` (pole szukania), `find.js:506` `find-reset`,
  `find.js:508` `pkg-clear`, `cam-photos.js:336` `cam-f-clear`, `:339` `cam-sel-clear`,
  `boxes.js:1231` `sort-stop`, `boxwizard.js:253` `wiz-reset`, `projboard.js:194` `pb-reset`
  (układ bloków w przeglądarce), `pick.js` `pick-stop`, `phonecam.js` `pcam-cancel`,
  `viewfinder.js` `vf-cancel`, `cam-recovery.js:320` `rec2-askcancel`, `recovery.js:441`
  `rec-ask-stop`, `settings.js:1133` `restore-cancel`, `tester.js:1034` `tst-cancel`,
  `chat.js:1062` `chat-close`.

## Niepewne

1. **Usunięcie działu a pudełka.** `delete_section` sprawdza tylko kategorie
   (`bom_agent/store/sqlite.py:612-629`), a pudełka wskazujące dział mają `ON DELETE SET NULL`
   (`bom_agent/store/sqlite_schema.py:396`). Nie sprawdziłem w działaniu, czy SQLite zapisuje w
   Historii zmianę wywołaną przez klucz obcy. Jeśli nie, cofnięcie przywróci dział, ale pudełka
   zostaną bez działu. Warto sprawdzić testem przed oparciem się na „Cofnij”.
2. **Scalanie części cofa się częściowo** (plan rozkładania, zapis o etykiecie, linie projektów,
   `bom_agent/store/sqlite.py:1004-1025`). Pewne z kodu; nie wiem, czy to w praktyce przeszkadza.
3. **Powód odrzucenia propozycji.** Usunięcie okien `prop-reject` i `prop-reject-many` likwiduje
   pole „dlaczego”, które asystent czyta. Gdzie ma się wpisywać powód, decyduje właściciel.
4. **Odpowiednik numerów linii z C1.** Numery w analizie C1 dotyczą starego `pwa/hub`. Sprawdziłem
   je w starym kodzie: `settings.js:1020` = `recbox-remove`, `:1027` = `inv-sec-del`,
   `add.js:1324` = `outbox-drop`, `boxes.js:1201` = `sort-plan-drop`, `add.js:1250/1268/1293` =
   zatwierdzenie zamówienia i dwa razy zakładanie pudełka. Wiersz „od razu, bez niczego” był
   niepełny i częściowo błędny: `inside-line-del` ma „Cofnij”, `bat-clear` i `rec-remove-box` nie
   usuwają danych, a brakowało w nim `meas-detach`, `pins-unlink`, `review-cancel`, `gh-remove`,
   usuwania klucza API, `cs-preset-del` i `rec2-delq`.
5. **Usunięcie części użytej w projekcie.** Linia projektu wskazuje część kluczem obcym bez
   `ON DELETE` (`bom_agent/store/sqlite_schema.py:575`), a baza ma włączone klucze obce
   (`bom_agent/store/sqlite.py:153`). Z kodu wynika, że usunięcie takiej części skończy się
   błędem bazy zamiast czytelnego komunikatu. Nie sprawdzone w działaniu; poza zakresem tego
   przeglądu.
6. **Kod stanowiska poza katalogiem huba.** Odwracalność czynności kamery i baterii ustaliłem z
   `bench-cam/bench_cam.py` i `hobbylab-bench/` w tym samym repozytorium `electronics-DIY`.
   Zakładam, że na stanowisku działa ta sama wersja kodu; tego nie da się sprawdzić bez łączenia
   się ze stanowiskiem.
