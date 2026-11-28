# 02 — Architektura

## Zasada naczelna: satelita, nie fork

Part-DB zostaje **niezmieniony** (ADR-002). Wszystko nasze siada obok i rozmawia z nim przez REST API.

```
   [telefon — PWA]        [Claude Code — agent]        [KiCad]
          |                    |         |                |
     foto / dyktowanie      MCP       MCP (wbudowany)   biblioteka HTTP
          |                    |         |                |
          v                    v         |                |
   +--------------------------------------+               |
   |         bom-agent   (Python)         |               |
   |                                      |               |
   |  * MCP: ZAPIS i WNIOSKOWANIE         |               |
   |    inventory_digest, check_bom,      |               |
   |    find_substitute, intake_*,        |               |
   |    assign_location, enrich_part,     |               |
   |    record_source, consume, undo_last |               |
   |  * API dla PWA (FastAPI)             |               |
   |  * kolejka intake + rozpoznawanie    |               |
   |  * SQLite — TYLKO kolejka intake     |               |
   +------------------+-------------------+               |
                      |  REST (token API)                 |
                      v                                   v
   +--------------------------------------------------------------+
   |   Part-DB  —  obraz upstream, ZERO zmian w kodzie             |
   |                                                               |
   |  części, kategorie, obudowy, producenci, jednostki miary      |
   |  drzewo lokalizacji (StorageLocation), stany (PartLot)        |
   |  INFO PROVIDERS: TME, LCSC, DigiKey, Mouser, Farnell… (12+)   |
   |  skaner z kamery + parsery EIGP114 / TME / LCSC / GTIN        |
   |  etykiety z QR: PART, PART_LOT, STORELOCATION                 |
   |  projekty z BOM (Project, ProjectBOMEntry)                    |
   |  zamienniki (PartAssociation)                                 |
   |  wbudowany MCP — 21 narzędzi, TYLKO ODCZYT                    |
   |  KiCad, UI webowe, tokeny API                                 |
   +--------------------------------------------------------------+
```

## Podział odpowiedzialności

| Warstwa | Odpowiada za | Kto pisze |
|---|---|---|
| **Part-DB** | magazyn, dane części, lokalizacje, stany, lookup u dostawców, skan kodów, etykiety, projekty z BOM, zamienniki, odczyt przez MCP | upstream — nie dotykamy |
| **bom-agent** | intake foto i głos, zapis do magazynu, `inventory_digest`, `check_bom`, `find_substitute`, `consume` | my, Python, ~600–900 linii |
| **PWA** | telefon: aparat i dyktowanie do kolejki intake | my, cienki klient |

## Co Part-DB daje z pudełka

Zweryfikowane w źródle i na działającej instancji, nie z opisu produktu:

| Funkcja | Dowód |
|---|---|
| Auto-uzupełnianie danych części | 12+ providerów w `src/Services/InfoProviderSystem/Providers/`; LCSC zwraca opis, producenta, MPN, obudowę, kategorię, masę, **datasheet PDF**, zdjęcie i 5–12 parametrów — **bez klucza API** |
| Parsery kodów dostawców | `EIGP114BarcodeScanResult` (ANSI MH10.8.2 — DigiKey, Mouser), `TMEBarcodeScanResult`, `LCSCBarcodeScanResult`, `GTINBarcodeScanResult` |
| Skaner z kamery w przeglądarce | `@part-db/html5-qrcode` + `barcode-detector` |
| Etykiety z QR | `LabelSupportedElement`: `PART`, `PART_LOT`, `STORELOCATION` |
| Projekty z BOM i budowaniem | `Project`, `ProjectBOMEntry`, `ProjectBuildHelper` |
| Zamienniki | `PartAssociation` |
| Stan „nie wiem ile dokładnie" | `PartLot.instock_unknown`, `needs_refill` — realizuje klasę B z ADR-007 |
| Wbudowany MCP | **21** narzędzi, streamable HTTP na `/mcp`, autoryzacja tokenem — **tylko odczyt** |
| Tokeny API | `ApiToken` z poziomami (`READ_ONLY`, `EDIT`, `ADMIN`, `FULL`) + OAuth2 |

## Reguły integracji

1. **Part-DB jest jedynym źródłem prawdy o częściach i stanach** (ADR-004). `bom-agent` nie kopiuje tych danych. Cache — tak, krótki TTL i jawne unieważnianie. Duplikat trwały — nie.
2. **Metadane części idą w `Parameter` i `PartCustomState` Part-DB**, nie do naszego SQLite. Dzięki temu UI webowe pokazuje komplet, a nasza baza pozostaje wymienna.
3. **`bom-agent` trzyma u siebie wyłącznie kolejkę intake** — jedyną rzecz, której Part-DB nie modeluje.
4. **Cała komunikacja przez `partdb_client.py`.** Wymiana backendu = jeden plik.
5. **Nie dublujemy odczytu** (ADR-016). `search_parts` i `get_part_details` są już we wbudowanym MCP.
6. **Fork tylko awaryjnie.** Luka w API → cienki patch w `patches/`, nie fork.

## Moduły bom-agent

```
bom_agent/
  mcp_server.py       narzędzia MCP zapisu i wnioskowania (FastMCP), stdio + HTTP
  web.py              FastAPI dla PWA: upload zdjęć, dyktowanie
  partdb_client.py    JEDYNE miejsce dotykające REST API Part-DB
  digest.py           budowa zwięzłego zrzutu stanu
  assign.py           przypisanie pojemnika rzeczom leżącym luzem (ADR-017)
  enrich.py           zdjęcia, datasheety i parametry od dostawcy (TME, LCSC)
  sources.py          skąd część jest i po ile — sklepy spoza katalogów
  attachments.py      dopinanie plików do części (pobieranie do Part-DB)
  selection.py        wskazanie części dla operacji masowych
  locations.py        wskazywanie pojemnika po nazwie, ścieżce albo kodzie A/A1
  naming.py           reguły porównywania nazw części — wspólne dla całości
  intake/
    queue.py          kolejka: photo | voice | manual
    commit.py         zatwierdzenie rozpoznania → zapis do Part-DB
  reasoning.py        check_bom, find_substitute
  db.py               SQLite (WAL) — wyłącznie kolejka intake
  config.py           konfiguracja z env
```

Czego **nie ma** i nie będzie, bo robi to Part-DB: `suppliers/`, `barcode.py`, `substitutes.py`, `projects.py`, generator etykiet.

## Przepływ: projektowanie układu z agentem

1. `inventory_digest()` — kilka kB tekstu z całym stanem magazynu.
2. Agent projektuje **na tym, co leży w kartonie**.
3. `check_bom(...)` — rozbicie: mam / brakuje / mam zamiennik.
4. Dla braków `find_substitute(...)`, a dopiero potem `search_info_providers` z wbudowanego MCP, żeby wycenić zakup.
5. Po zbudowaniu `consume(project)` obniża stan w Part-DB.

Punkt 5 rozwiązuje P5 z wizji i jest powodem, dla którego baza nie zgnije.

## Przepływ: wprowadzanie kartonu

Szczegóły w [`06-intake.md`](06-intake.md). Skrót:

1. Sortujesz fizycznie do pojemników. **Nie do bazy.**
2. Woreczki z oryginalnymi etykietami → **skaner w UI Part-DB**, bez naszego kodu.
3. Reszta → PWA: zdjęcie pojemnika albo dyktowanie → kolejka intake.
4. `intake_pending()` — agent widzi zdjęcia jako obrazy i rozpoznaje sam (ADR-005).
5. `intake_commit()` — części lądują w Part-DB z lokalizacją.
