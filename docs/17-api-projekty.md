# API projektów (etap 11, ADR-032)

Projekt w hubie to miejsce pracy: lista części, linki, pliki (na serwerze huba albo w repozytorium
GitHub), rewizje i zdjęcia z kamery. ADR-032 pkt 2 mówi: najpierw pełne API, potem MCP. Ten plik
opisuje to API. Każda funkcja karty projektu ma tu swój adres, więc agent albo inny program może
zrobić wszystko to, co człowiek w przeglądarce.

Wszystkie adresy zaczynają się od `/api/hub/projects`. Odpowiedzi to JSON. Błąd ma pole `detail`
z opisem po polsku: **404** — nie ma takiej rzeczy, **409** — prośba niewykonalna (zły rodzaj,
brak klucza GitHub, brak repozytorium), **413** — plik za duży (powyżej 50 MB), **502** — GitHub
nie odpowiada.

Większość zapisów zwraca **cały projekt** w tej samej postaci co `GET /api/hub/projects/{id}`, żeby
strona od razu miała aktualny stan.

## Numer projektu

Projekt ma numer `PR<id>`, np. `PR3` (pole `ref`). Litery są zajęte: `#` to część, `P` torebka,
`Z` zdjęcie kamery. Wyszukiwarka huba po wpisaniu `PR3` proponuje otwarcie projektu, a narzędzia
MCP (`project_details`, `project_add_items`) przyjmują `PR3`, `#3`, `3` albo nazwę.

## Projekt i lista części

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/projects` | Lista projektów z podsumowaniem listy części względem dzisiejszego magazynu (bez pozycji). |
| `POST /api/hub/projects` | Nowy projekt: `{"name", "goal"?, "state"?, "notes"?}`. |
| `GET /api/hub/projects/find?q=PR3` | Jeden projekt po numerze albo nazwie. |
| `GET /api/hub/projects/{id}` | Projekt z pozycjami listy (każda z dostępnością), linkami, rewizjami, zdjęciami i plikami z serwera. |
| `PATCH /api/hub/projects/{id}` | Zmiana `name`, `goal`, `state` (`idea`, `building`, `works`, `shelved`), `notes`. |
| `POST /api/hub/projects/{id}/delete` | Usunięcie; wymaga `{"confirm": "<nazwa projektu>"}`. Agent tego nie robi (ADR-032 pkt 2). |
| `POST /api/hub/projects/{id}/items` | Dopisanie pozycji: `{"items": [{"wanted", "qty"?, "part_id"?, "status"?, "notes"?}]}`. |
| `PATCH /api/hub/projects/items/{line}` | Zmiana pozycji (`wanted`, `qty`, `part_id`, `status`: `to_buy`, `substitute`, `skip`, `""`; `notes`). |
| `DELETE /api/hub/projects/items/{line}` | Usunięcie pozycji. |
| `POST /api/hub/projects/import` | `docs/BOM.md` projektu jako lista (formularz: `file`, `name`?, `project_id`?). |
| `GET /api/hub/projects/shopping` | Lista zakupów ze wszystkich projektów w planach i w budowie. |
| `POST /api/hub/projects/shopping/prices` | Ceny dla do 10 pozycji listy zakupów. |
| `POST /api/hub/projects/{id}/draft` | „Poproś asystenta o rozpisanie”: zlecenie `project_draft` w kolejce asystenta (jedno otwarte na projekt) i budzenie asystenta. Asystent dopisuje listę części i pytania w notatkach. |

## Linki

Rodzaje: `repo` (kod i pliki projektu na GitHubie — z niego hub czyta pliki), `shop` (gdzie kupić
część albo zestaw), `forum` (wątek, artykuł, z którego korzysta projekt), `other`.

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/projects/{id}/links` | Linki projektu. |
| `POST /api/hub/projects/{id}/links` | `{"kind", "url", "label"?}`. Adres bez `https://` dostaje go sam. Gdy to pierwsze repozytorium projektu, który ma pliki na serwerze, odpowiedź ma `offer_move` (ile plików można przenieść). |
| `PATCH /api/hub/projects/links/{link}` | Zmiana `kind`, `url`, `label`, `position`. |
| `DELETE /api/hub/projects/links/{link}` | Usunięcie linku. |

## Pliki na serwerze huba (projekt bez repozytorium)

Rodzaje plików, czyli stałe przyciski karty: `schematic` (schemat), `pcb` (płytka), `gerbers`,
`bom` (lista części), `3d` (modele 3D), `assembly` (montaż), oraz `other`. Karta pokazuje
najnowszy plik każdego rodzaju.

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/projects/{id}/files` | `files` (najstarsze pierwsze), `latest` (najnowszy plik każdego rodzaju), `kinds`. |
| `POST /api/hub/projects/{id}/files` | Formularz: `file`, `kind` (puste = zgadnij po nazwie: `.kicad_sch`, `.kicad_pcb`, `.zip`/`.gbr`, `.csv`/`.xlsx`, `.stl`/`.3mf`/`.step`, `assembly.json`), `for_order` (Gerbery do zamówienia — robi nową rewizję), `revision_id`. |
| `GET /api/hub/projects/files/{file}` | Pobranie pliku (`?inline=true` — do podglądu). |
| `PATCH /api/hub/projects/files/{file}` | `{"revision_id": 3 \| null}` — do której rewizji należy plik. |
| `DELETE /api/hub/projects/files/{file}` | Usunięcie (zapisane w historii, da się cofnąć). |

## Pliki w repozytorium GitHub

Działa, gdy projekt ma link rodzaju `repo` do `github.com/<właściciel>/<nazwa>`. Odczyt publicznego
repozytorium działa bez klucza; zapis i repozytoria prywatne wymagają klucza użytkownika
(Ustawienia → GitHub). Co jest czym, mówi plik `hobbylab.json` w katalogu głównym repozytorium:

```json
{"schematic": "hardware/sterownik.kicad_sch", "pcb": "hardware/sterownik.kicad_pcb",
 "gerbers": "hardware/gerbers/*.zip", "bom": "hardware/BOM.csv",
 "3d": ["obudowa/*.stl", "obudowa/*.3mf"], "assembly": "assembly/assembly.json",
 "branch": "main"}
```

Hub zawsze czyta mapę i nie zgaduje ścieżek. Bez mapy pokazuje propozycję zbudowaną z rozszerzeń
plików, którą człowiek zatwierdza.

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/projects/{id}/repo` | Repozytorium: `branch`, `map_found`, `map`, `proposal` (gdy mapy brak), `files` (dla każdego rodzaju: `path`, `sha`, `html_url`), `folders` (dokąd trafi nowy plik), `server_files`, `can_write`. |
| `PUT /api/hub/projects/{id}/repo/map` | Zapis `hobbylab.json`: `{"map": {"schematic": "…", "3d": ["…"]}, "branch"?}`. |
| `GET /api/hub/projects/{id}/repo/file?path=…&ref=…` | Pobranie pliku przez hub (klucz zostaje na serwerze). |
| `POST /api/hub/projects/{id}/repo/files` | „Wgraj nowszą wersję” = zapis zmian (commit). Formularz: `file`, `path` + `expected_sha` (plik, który pokazała strona), `message`, `kind`, `for_order`, `force`. Bez `path` plik trafia do katalogu swojego rodzaju, a rodzaj dopisuje się do mapy. Jeśli plik zmienił się w repozytorium od chwili, gdy strona go pokazała: **409** z `{"conflict": true, "path", "current_sha"}` — strona pyta, a zgoda to ponowne wysłanie z `force=true`. |
| `POST /api/hub/projects/{id}/repo/move-files` | Przeniesienie plików z serwera huba do repozytorium (każdy do katalogu swojego rodzaju); pliku, który w repozytorium już jest, nie nadpisuje (`skipped`). |

Klucz GitHub:

| Metoda i adres | Co robi |
|---|---|
| `GET /api/settings/github` | `{"configured", "token": "…abcd"}` — klucz nigdy nie wychodzi w całości. |
| `PUT /api/settings/github` | `{"token": "github_pat_…"}`; pusty tekst usuwa klucz. |
| `POST /api/settings/github/test` | Czy klucz działa (`login` właściciela). |

## Rewizje

Rewizja to zapis stanu projektu w chwili, gdy stał się czymś fizycznym. Tworzą je zdarzenia, nie
człowiek: `ordered` (płytka zamówiona albo Gerbery wgrane „do zamówienia”), `assembly` (pierwszy
odhaczony krok montażu — późniejsze kroki należą do tej samej rewizji), `new_build` („Nowy
egzemplarz”). Litery A, B, C… po kolei. W projekcie z repozytorium nowa rewizja dostaje etykietę
`rev-A` na końcu gałęzi; gdy się nie da (brak klucza, błąd GitHuba), rewizja zostaje, a odpowiedź
ma `tag_error`.

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/projects/{id}/revisions` | Rewizje projektu (najstarsza pierwsza). |
| `POST /api/hub/projects/{id}/revisions` | Zdarzenie: `{"reason": "ordered" \| "new_build" \| "assembly"}`. Odpowiedź: projekt + `revision_event` (`created` = czy powstała nowa). Drugie „zamówione” w ciągu 10 minut to to samo zamówienie. |
| `PATCH /api/hub/projects/revisions/{rev}` | `{"notes": "…"}` — opis egzemplarza. |

Dla etapu 12 (montaż): `ProjectBoard.ensure_revision(project_id, "assembly")` daje rewizję bez
etykiety w repozytorium; `app.state.project_revision_event(project_id, "assembly")` robi to samo
razem z etykietą `rev-X`.

## Zdjęcia z kamery

Zdjęcie zostaje w kamerze stanowiska; projekt zapisuje tylko jego numer (`Z14`).

| Metoda i adres | Co robi |
|---|---|
| `GET /api/hub/projects/{id}/photos` | Zdjęcia projektu. |
| `POST /api/hub/projects/{id}/photos` | `{"photo_ref": "Z14", "revision_id"?, "note"?, "added_by"?: "person" \| "agent"}`. Bez `revision_id` — bieżąca rewizja; `"revision_id": ""` — poza rewizjami. |
| `PATCH /api/hub/projects/photos/{photo}` | Zmiana `note` albo `revision_id`. |
| `DELETE /api/hub/projects/photos/{photo}` | Odpięcie zdjęcia od projektu (w kamerze zostaje). |
| `GET /api/hub/photos/{Z14}/projects` | W których projektach jest dane zdjęcie. |

## Montaż z `hlbb` (etap 12, ADR-033)

Plik `assembly.json` z narzędzia `hlbb` (format `hlbb-assembly`, wersja 1) to kroki budowy na płytce
stykowej. Hub go czyta, pilnuje postępu (odhaczenia w bazie huba — ten sam stan na komputerze
i telefonie) i pokazuje, gdzie w magazynie leży każda część. Ekran: karta projektu → „Montaż” →
`#/project/<id>/assembly`.

Zasady:

* **Plik z `ok=false` jest odrzucany** (409 z wyjaśnieniem) — układ nie przeszedł sprawdzenia w hlbb,
  więc nie ma kroków. Tak samo inny `format` albo `version`.
* **Montaż należy do rewizji.** Ten sam `hash` co bieżący montaż = nic się nie zmienia. Inny `hash`
  zastępuje montaż bieżącej rewizji; odhaczenia kroków o identycznym tekście przechodzą, nowe kroki
  są do zrobienia. To nie tworzy nowej rewizji — tę robi tylko „Zamówiona płytka” albo „Nowy egzemplarz”;
  po „Nowym egzemplarzu” wgrany plik zaczyna nowy montaż od zera.
* **Pierwszy odhaczony krok** zapisuje rewizję ze zdarzenia „montaż” (etykieta `rev-X` w repozytorium,
  jeśli projekt je ma) i przestawia projekt z „pomysł” na „w budowie”. Nic nie przestawia go na „działa”.
* Wgrany plik zostaje też w plikach projektu (rodzaj `assembly`). Stały przycisk „Montaż” w karcie
  i `POST …/files` z rodzajem `assembly` idą tą samą drogą.
* **Części.** `parts` z pliku są łączone w pozycje (R1 i R2 po 330 Ω = jedna pozycja × 2) i dopasowane
  do listy projektu i do magazynu tym samym mechanizmem co lista. Człowiek zatwierdza, które dopisać;
  „do kupienia” dostaje tylko to, czego magazyn nie pokrywa.
* **Obrazek z podświetlaniem** — opcjonalny plik rodzaju `assembly-svg` (np. `breadboard-bare.svg`
  z atrybutami `data-hl`); ekran podświetla elementy bieżącego kroku (`[data-hl~="p-R1"]`). Bez niego
  ekran pokazuje same kroki.

| Wywołanie | Co robi |
|---|---|
| `POST /api/hub/projects/{id}/assembly` | Wgranie: treść `assembly.json` jako ciało JSON albo formularz z polem `file`. Odpowiedź: `assembly` (widok), `upload` (`same`, `replaced`, `carried`, `new_steps`, `dropped`), `proposal` (części), `project`. |
| `POST /api/hub/projects/{id}/assembly/from-repo` | To samo z repozytorium GitHub projektu: `{"path"?: "…"}`, bez ścieżki — plik zmapowany w `hobbylab.json` jako `assembly`. |
| `GET /api/hub/projects/{id}/assembly` | Montaż bieżącej rewizji (`null`, gdy brak) i lista wszystkich montaży projektu (`assemblies`: rewizja, kroki zrobione / wszystkie). |
| `GET /api/hub/projects/assembly/{a}` | Jeden montaż: `steps` (z `done`, `refs`), `groups` w kolejności zbierz → moduły → niskie → wysokie → przewody → kable → kontrola, `parts` (po oznaczeniu: stan mam/brakuje, `places` z numerem P i pudełkiem), `progress`, `next`, `svg_file_id`. |
| `POST /api/hub/projects/assembly/{a}/steps/{krok}` | `{"done": true \| false, "by"?: "person" \| "agent"}`. Przy pierwszym kroku w odpowiedzi `first: true`, `revision_event` i `state_changed`. |
| `GET /api/hub/projects/assembly/{a}/parts` | Propozycja pozycji: `key`, `wanted`, `qty`, `refs`, `on_list`, `state`, `places`, `candidates`, `status`. |
| `POST /api/hub/projects/assembly/{a}/parts` | Zatwierdzenie: `{"keys": ["330-ohm", …]}` albo `{"all": true}`, opcjonalnie `"choices": {"330-ohm": 127}` (wybrana część). Pozycje już na liście są pomijane. |
| `DELETE /api/hub/projects/assembly/{a}` | Usuwa montaż i odhaczenia (plik źródłowy zostaje w plikach projektu). |

Tabele: `project_assembly` i `project_assembly_check` (migracja 7).

## Wynik `hlbb` jednym wywołaniem i okładka (ADR-035)

`POST /api/hub/projects/{id}/hlbb` — formularz z wieloma polami `files` (pliki z katalogu `out/` hlbb, ścieżki
dozwolone, np. `out/wiring.png`) albo jednym `.zip` tego katalogu (rozpakowany w pamięci, ścieżki spłaszczone,
pliki ukryte i `__pycache__` pominięte, razem do 100 MB). Rozpoznanie po nazwie:

| Plik | Rodzaj | Co się dzieje |
|---|---|---|
| `assembly.json` (albo najniższe `assembly-N.json`) | `assembly` | wczytany jak w `POST …/assembly`; pozostałe `assembly-N.json` zapisane jako `other` |
| `breadboard-bare*.svg` | `assembly-svg` | obrazek do podświetlania na ekranie montażu |
| `breadboard*.svg/.png`, `wiring*.svg/.png` | `drawing` | rysunki; karta pokazuje płytkę (PNG przed SVG) |
| `*.py` | `circuit` | opis układu dla hlbb |
| `check*.txt`, `montaz*.html`, `*.kicad_pro` | `other` | zachowane do otwarcia |
| `*.kicad_sch`, `*.kicad_pcb`, Gerbery, STL… | jak `guess_file_kind` | zachowane |
| cokolwiek innego | — | pominięte (`skipped`) |

Plik zastępuje starszy plik projektu o tej samej nazwie (źródło montażu — tylko w tej samej rewizji). Okładka
wskazująca zastąpiony rysunek przechodzi na nowy. Także projekt z repozytorium GitHub trzyma te pliki na hubie.
Odpowiedź: cały projekt + `report` (`[{name, kind, action, error?, note?}]`, `action`: `imported`, `replaced`,
`same`, `added`, `skipped`, `failed`), a gdy był montaż — `assembly`, `upload`, `proposal` jak przy `…/assembly`.
**409**, gdy nie ma żadnego pliku; **413** przy przekroczeniu rozmiaru.

Każdy projekt (lista i szczegóły) ma teraz pola:

* `cover` — wybór człowieka: `photo:Z14`, `file:<id>` albo `null`;
* `cover_url` — miniatura (`…/cover?size=thumb&v=<znacznik zmieniany razem z okładką>`) albo `null`;
* `cover_source` — co jest pokazywane: `{"kind": "photo", "ref": "Z14", "chosen"}` albo
  `{"kind": "file", "file_id", "chosen"}`; `chosen: false` = okładka zastępcza (pierwsze zdjęcie z kamery,
  a bez niego `breadboard.png`);
* `hlbb` (tylko szczegóły) — `drawing`, `drawing_png`, `drawing_svg`, `wiring`, `montaz`, `check`, `circuit`
  (`{id, name, kind}` albo `null`) i `files` (wszystkie pliki z hlbb).

| Wywołanie | Co robi |
|---|---|
| `PUT /api/hub/projects/{id}/cover` | `{"cover": "photo:Z14" \| "file:12" \| null}`; plik musi być obrazkiem tego projektu (409). |
| `DELETE /api/hub/projects/{id}/cover` | Kasuje wybór (wraca okładka zastępcza). |
| `POST /api/hub/projects/{id}/cover` | Formularz z `file` (JPEG, PNG, WebP…): zapisany jako plik rodzaju `image` i ustawiony jako okładka. Nieczytelny obraz — 409. |
| `GET /api/hub/projects/{id}/cover?size=thumb\|full` | JPEG (ok. 480 px albo do 2000 px); wybrany ręcznie SVG — wysłany jako SVG. 404 bez okładki. |

`POST …/files` przyjmuje też rodzaje `drawing`, `circuit`, `image`. Usunięcie pliku (`DELETE …/files/{f}`) albo
odpięcie zdjęcia (`DELETE …/photos/{p}`), które było okładką, kasuje wybór. Kolumna `project.cover` — migracja 9.

## Pudełko projektu (ADR-048)

Projekt w odpowiedziach ma klucz `boxes: [{id, code, name}]` — pudełka projektu z nim powiązane. Oznaczanie
pudełek i zawartość z miejscami docelowymi: `docs/pudelko-projektu-hub2.md`.

| Adres | Co robi |
|---|---|
| `GET /api/hub/projects/{id}/box` | Co z listy leży już w pudełku projektu (`state`: `in_box`, `partly`, `elsewhere`, `missing`, `skip`; `in_box` = ile sztuk), `other` = rzeczy w pudełku spoza listy, `summary`. |

## MCP

Na razie bez nowych narzędzi (ADR-032 pkt 2). Zmiany w istniejących:

* `project_list` i `project_details` pokazują numer `PR3`; `project_details` i `project_add_items`
  przyjmują `PR3`.
* `project_add_items(project, items?, notes_append?)` — `notes_append` dopisuje akapit na końcu
  notatek projektu (ustalenia z rozmowy, pytania asystenta).
* `take_jobs("project_draft")` — paczka projektów do rozpisania; narzędzia tego rodzaju zleceń:
  `project_details`, `project_add_items`, `inventory_digest`, `check_bom`, `search_parts`.
