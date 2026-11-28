# 04 — Model danych

Zasada z ADR-004: **Part-DB jest jedynym źródłem prawdy o częściach i stanach.** SQLite `bom-agent` trzyma wyłącznie to, czego Part-DB nie modeluje — czyli **tylko kolejkę intake**.

## Podział

| Dane | Gdzie mieszkają |
|---|---|
| części, kategorie, obudowy, producenci, dostawcy | Part-DB |
| parametry części z jednostkami, załączniki, datasheety, zdjęcia | Part-DB |
| drzewo lokalizacji | Part-DB — `StorageLocation` |
| stany magazynowe | Part-DB — `PartLot` |
| klasa dokładności ilości (ADR-007) | Part-DB — `PartLot.instock_unknown`, `needs_refill` |
| zamienniki | Part-DB — `PartAssociation` |
| projekty i ich BOM | Part-DB — `Project`, `ProjectBOMEntry` |
| pewność rozpoznania z intake'u | Part-DB — `PartCustomState` |
| **kolejka intake (zdjęcia, dyktowanie)** | **bom-agent** |

> **Zakres naszego SQLite skurczył się po ADR-015.** Pierwotnie planowaliśmy tabele `substitute_rule`, `project`, `reservation` i `stock_op_log`. Part-DB ma na to własne encje, więc trzymanie tego u siebie łamałoby ADR-004 i produkowałoby drugie źródło prawdy — dokładnie tę porażkę, którą projekt ma wyeliminować.

## Encje Part-DB, których używamy

| Encja | Do czego |
|---|---|
| `Part` | część: nazwa, opis, MPN, kategoria, obudowa, producent, masa |
| `Parameter` | parametry z jednostką, wartością min/typ/max lub tekstową, pogrupowane |
| `Attachment` | datasheet, zdjęcie — plik lokalny albo `external_path` |
| `StorageLocation` | drzewo lokalizacji |
| `PartLot` | stan: `amount`, `storage_location`, `instock_unknown`, `needs_refill`, `expiration_date` |
| `PartAssociation` | powiązania między częściami — u nas zamienniki |
| `Project`, `ProjectBOMEntry` | projekty i ich BOM |
| `PartCustomState` | stany własne — u nas pewność rozpoznania z intake'u |
| `ApiToken` | dostęp dla `bom-agent` |

### Klasy dokładności (ADR-007) w `PartLot`

| Klasa | Zapis |
|---|---|
| **A — dokładna** (moduły, układy, czujniki) | `amount` = liczba sztuk, `instock_unknown = false` |
| **B — kubełkowa** (rezystory, kondensatory, LED) | orientacyjny `amount` + `instock_unknown = true`; `needs_refill = true` gdy się kończy |

Part-DB modeluje „nie wiem ile dokładnie, ale jest" jako pierwszorzędny stan, bo to realny przypadek w warsztacie. Nie musieliśmy nic dokładać.

## Taksonomia lokalizacji

Drzewo `StorageLocation`, trzy poziomy, nazwy krótkie i wypowiadalne:

```
Karton A
  └── Kuweta A3
        └── Przegroda A3-07
```

Identyfikator = ścieżka skrócona: `A/A3/07`. To ten string idzie w kod QR (Part-DB obsługuje `STORELOCATION` jako typ etykiety).

Zasady:
- Maksymalnie trzy poziomy. Głębiej robi się nieużywalne.
- Nazwy nadaje **układ fizyczny**, nie kategoria części. Pojemnik nie nazywa się „czujniki", bo za pół roku będą w nim rezystory.
- Jedna część może leżeć w wielu lokalizacjach — od tego są osobne `PartLot`.

**OTWARTE (O-5):** ostateczna głębokość i schemat nazw zapadają po obejrzeniu fizycznych pojemników.

## Schemat SQLite bom-agent

Jedna tabela. Tyle wystarczy.

```sql
-- Kolejka intake: zdjęcia i teksty czekające na rozpoznanie przez agenta.
-- Jedyne dane, których Part-DB nie modeluje.
CREATE TABLE intake_item (
    id            INTEGER PRIMARY KEY,
    kind          TEXT NOT NULL CHECK (kind IN ('photo','voice','manual')),
    payload_path  TEXT,             -- ścieżka do pliku dla kind='photo'
    payload_text  TEXT,             -- treść dla voice/manual
    location_hint TEXT,             -- np. 'A/A3/07' zeskanowane przed zdjęciem
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','processing','committed','rejected')),
    result_json   TEXT,             -- co agent rozpoznał
    partdb_refs   TEXT,             -- IRI utworzonych części, do cofnięcia
    note          TEXT,             -- powód odrzucenia lub uwaga
    created_at    TEXT NOT NULL,
    processed_at  TEXT
);
CREATE INDEX idx_intake_status ON intake_item(status, created_at);

-- Log operacji zapisu do Part-DB — żeby dało się cofnąć błędne consume().
-- Nie duplikuje stanu: trzyma wyłącznie ślad po tym, co zmieniliśmy.
CREATE TABLE op_log (
    id          INTEGER PRIMARY KEY,
    partdb_iri  TEXT NOT NULL,      -- czego dotyczyło
    operation   TEXT NOT NULL,      -- adjust_stock | consume | intake_commit
    before_json TEXT,               -- stan sprzed zmiany, do odtworzenia
    after_json  TEXT,
    reason      TEXT NOT NULL,
    session     TEXT,
    created_at  TEXT NOT NULL,
    reverted    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_oplog_time ON op_log(created_at);
```

### Dlaczego `op_log` nie łamie ADR-004

Nie przechowuje stanu magazynu, tylko **ślad po naszych zapisach**. Part-DB ma własną historię zmian, ale my potrzebujemy odpowiedzi na inne pytanie: *„co agent zmienił w tej sesji i jak to cofnąć jednym ruchem"*.

Bez tego pierwsze błędne `consume()` na dwudziestu pozycjach oznacza ręczne prostowanie po kolei — a to jeden z szybszych sposobów na zniechęcenie się do systemu.

## Zrzut stanu (digest)

Format zwracany przez `inventory_digest()` — zwięzły tekst, nie JSON, bo agent czyta go jako kontekst:

```
=== MAGAZYN — stan na 2026-08-14 18:30 ===

MIKROKONTROLERY I PŁYTKI
  ESP32-WROOM-32 DevKit v1     x6    A/A1/01
  ESP8266 Wemos D1 mini        x3    A/A1/02
  Arduino Nano (klon CH340)    x4    A/A1/03
  RPi Pico                     x2    A/A1/04   [do-sprawdzenia]

CZUJNIKI
  HC-SR04 ultradźwiękowy       x5    A/A2/01
  DHT22 temp/wilgotność        x2    A/A2/02
  MPU6050 IMU i2c              x3    A/A2/03
  ...

BIERNE  (klasa B — ilości przybliżone)
  Rezystory 10k 1/4W THT       ~200    B/B1/01
  Kondensatory 100nF 0805      ~300    B/B2/01
  Elektrolity 470uF 25V        ~25     B/B2/07   [kończy się]
  ...

W PROJEKTACH
  ESP32 DevKit x1  →  "czujnik wilgotności gleby"
```

Cel: cały magazyn w kilku kB. Przy skali hobbystycznej bije to bazę wektorową — agent zna te układy, wystarczy mu lista. Semantyczne wyszukiwanie byłoby rozwiązaniem problemu, którego nie mamy.

## Działy i rzeczy w rzeczach (ADR-044, migracja 18)

- `section` — dział nad kategoriami: `name`, `mode` (`quantity` | `capability`), `for_projects`, `position`.
  Na start: Części, Narzędzia, Modele; własne zakłada użytkownik.
- `category.section_id` — dział ustawiony na kategorii; `NULL` = jak kategoria nadrzędna, a na górze drzewa pierwszy dział.
  Część nie ma własnego działu — wynika z kategorii.
- `stock.host_part_id` — sztuki siedzą w innej rzeczy (zamontowane); `location_id` jest wtedy `NULL`.
  Takie sztuki nie liczą się jako wolne dla projektów.
- `part_content` — linijka tekstu o zawartości rzeczy bez własnej karty: `part_id` (gospodarz), `text`, `amount`.
