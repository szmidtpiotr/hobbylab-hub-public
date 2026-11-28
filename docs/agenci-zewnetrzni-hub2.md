# Zewnętrzni agenci — klucze, zakresy, propozycje (etap 8B, ADR-049)

Projekt i kontrakt dla P8B.1, P8B.2, P8B.5 (serwer i interfejs). Instrukcja dla użytkownika:
`docs/podlaczenie-agenta-zewnetrznego.md` (P8B.4). Decyzja: ADR-049 w `docs/03-decyzje.md`.

## 1. Dostęp z internetu

Zewnętrzny agent (np. konektor MCP w chmurze) łączy się ze swojej chmury, więc adres `/agent-mcp/`
musi być osiągalny z internetu. Jeśli hub stoi za bramką logowania (reverse proxy z 2FA), trzeba dla tej
jednej ścieżki zrobić wyjątek. Wtedy `/agent-mcp/` chroni wyłącznie klucz (32 losowe bajty), limit 120
żądań/min na klucz i blokada adresu po 10 złych kluczach w 10 min. Klucz „tylko odczyt” pokazuje cały
spis magazynu (nazwy, ilości, miejsca, zdjęcia części). Zdjęcia części mogą pokazywać tło, w którym je
zrobiono — podawaj klucz tylko agentom, którym ufasz.

## 2. Klucze (P8B.1)

Tabela `agent_key` w `hub.db` (migracja tylko dodająca):

| pole | znaczenie |
|---|---|
| `id` | numer |
| `name` | nazwa podana przez osobę (1–60 znaków), np. „Perplexity” |
| `scope` | `read` \| `propose` |
| `prefix` | pierwsze 8 znaków klucza (do rozpoznania na liście i w Historii) |
| `key_sha256` | skrót klucza (hex) |
| `created_at`, `last_used_at`, `revoked_at` | ISO; `last_used_at` zapisywane najwyżej raz na minutę |
| `uses` | liczba żądań (orientacyjnie, razem z `last_used_at`) |

Klucz: `hlk_` + `secrets.token_urlsafe(32)`. Porównanie skrótu `secrets.compare_digest`.

### Adresy (dla hub2; tylko na własnej bazie — inaczej 409 `not_ready`)

- `GET /api/hub/agent-keys` → `{"keys": [{"id", "name", "scope", "prefix", "created_at", "last_used_at",
  "revoked_at", "uses", "open_proposals"}], "endpoint_path": "/agent-mcp/"}` — najnowsze pierwsze,
  odwołane na końcu. Nigdy skrót ani klucz.
- `POST /api/hub/agent-keys` body `{"name": "...", "scope": "read"|"propose"}` (`scope` domyślnie
  `read`) → `{"key": {...jak wyżej}, "secret": "hlk_…"}` — **jedyny raz, kiedy klucz wychodzi**.
  Błędy 422 z `detail` po polsku (pusta nazwa, zły zakres, ponad 20 aktywnych kluczy).
- `POST /api/hub/agent-keys/{id}/revoke` → `{"key": {...}}`; drugi raz — bez zmian, 200.
  Odwołanie nie usuwa otwartych propozycji tego klucza (osoba je widzi i rozstrzyga).

## 3. Adres `/agent-mcp/` i zakresy (P8B.2)

- Ten sam transport co `/mcp/` (Streamable HTTP, bez stanu, odpowiedzi JSON). Bez nagłówka albo zły /
  odwołany klucz → 401 `Klucz agenta jest nieprawidłowy albo odwołany`. Klucz stanowiska → 401.
- Dwa serwery MCP: `read` i `propose`; wybór po zakresie klucza. Nazwa serwera `hobbylab-hub`.
  Instrukcje serwera (pole `instructions`): krótko, po polsku, czym jest magazyn, numery `#id` / `P…`,
  że zapis to tylko propozycja do zatwierdzenia przez osobę, i sposób pracy: `parts_to_complete` →
  szukanie w sieci → `propose_part_fix` z linkiem źródła.
- **Zakres `read`:** `search_parts`, `part_details`, `inventory_digest`, `list_categories`,
  `workshop_tools`, `unit_list`, `project_list`, `project_details`, `check_bom`, `part_photos`,
  `parts_to_complete`.
- **Zakres `propose`:** to samo + `propose_part_fix`.
- Narzędzia wspólne z `/mcp/` to te same funkcje (bez kopii kodu).
- Limit 120 żądań/min na klucz → 429; ponad 10 złych kluczy w 10 min z adresu (`X-Forwarded-For`
  pierwszy, inaczej adres połączenia) → 429 na 10 min.

## 4. `parts_to_complete` (P8B.5)

`parts_to_complete(page: int = 1, page_size: int = 15, missing: str = "")` — części działu „Części”
(nie narzędzia, nie modele), którym czegoś brakuje: brak pliku karty katalogowej, brak obudowy,
`needs_review`. `missing` zawęża: `datasheet` | `package` | `review` (puste = dowolny brak).
`page_size` 1–20. Pomija części, dla których jest otwarta propozycja agenta zewnętrznego. Kolejność
stała (rosnąco po `id`), żeby strony się nie przesuwały. Wynik tekstowy: nagłówek „Strona N z M, razem K”,
potem po linii na część: `#id P… nazwa · MPN · producent · kategoria · brak: karta katalogowa, obudowa,
do przeglądu`, na końcu „Następna strona: parts_to_complete(page=N+1)”.

## 5. `propose_part_fix` (P8B.5) i rodzaj zmiany `card_fix`

`propose_part_fix(part: int, changes: dict, source_url: str, note: str = "")`:

- `changes` — co najmniej jedno z: pola `edit_part` (`name`, `what`, `mpn`, `manufacturer`, `package`,
  `mount`, `category`, `params`) oraz `datasheet_url` (adres `http(s)://`), `shops` (lista do 5
  `{"shop": "TME", "url": "https://…", "sku": "…"}`), `substitutes` (lista do 10 krótkich tekstów).
- `source_url` wymagany (`http(s)://`) — skąd agent wziął dane; trafia do treści pytania.
- Tworzy pytanie asystenta (`questions`) z odpowiedziami „Zrób”, „Nie”, rzecz = ta część, źródło
  `ext:<id klucza>`, zmiana `{"kind": "card_fix", …}` sprawdzona od razu (`check`). Tekst pytania:
  „Propozycja od „<nazwa klucza>”: poprawić kartę #id <nazwa>? Źródło: <adres>”. Linie zmiany to tekst
  huba („Obudowa: — → SOT-23”, „Karta katalogowa: dodać link …”, „Sklep: TME … ”, „Zamienniki: …”).
- Odmowy (tekst po polsku, model go czyta): część nie istnieje, nic się nie zmienia, zły adres, ponad
  50 otwartych propozycji tego klucza, ta sama propozycja już czeka, klucz „tylko odczyt” (narzędzia nie
  ma, więc nie dojdzie).
- `card_fix` **nie** jest na liście `ACTION_KINDS` dla `ask_question` — przyjmuje go tylko
  `propose_part_fix`.
- „Zrób”: jak każda odpowiedź 0 z P8.1 — ponowne sprawdzenie na bieżącym stanie, wykonanie jako osoba
  w jednej partii Historii z odpowiedzią. Pola karty — ta sama droga co `edit_part`; karta katalogowa —
  plik rodzaju „datasheet” tą samą drogą co P8D.1 (jeśli część już ma taki sam link — pomija);
  sklepy — `add_offer` (dostawca tworzony, gdy go nie ma; pomija ofertę o tym samym adresie);
  zamienniki — linia „Zamienniki (od <nazwa>): …” w uwagach karty (jak `add_note`).
  Powód partii w Historii: „Propozycja agenta zewnętrznego: <nazwa> (klucz <prefix>)”.
- „Cofnij” — przez Historię, cała partia.

## 6. Interfejs hub2

- **Ustawienia → Asystent → „Zewnętrzni agenci”** (pod istniejącymi ustawieniami asystenta): lista kluczy
  (nazwa, zakres słowami „tylko odczyt” / „odczyt i propozycje”, `prefix…`, „ostatnio: dd.mm, HH:MM” albo
  „jeszcze nieużyty”, liczba otwartych propozycji), przy aktywnym cichy przycisk „Odwołaj” z potwierdzeniem;
  odwołane wyszarzone z „odwołany dd.mm”. Przycisk „Nowy klucz…” → okno: nazwa, zakres (domyślnie „tylko
  odczyt”), „Utwórz”; potem w tym samym oknie klucz w polu tylko do odczytu, „Kopiuj”, zdanie „Ten klucz
  widzisz tylko teraz. Hub przechowuje tylko jego skrót.”, adres serwera (`<origin>/agent-mcp/`) z „Kopiuj”
  i link do instrukcji. Zamknięcie okna czyści klucz z pamięci strony.
- **Propozycje poprawek (P9.5, 2026-11-27):** propozycja agenta zewnętrznego **nie jest już osobną kartą
  w czacie** (przy 50 propozycjach czat byłby nimi zawalony). Te same otwarte pytania (źródło `ext:<id>`,
  zmiana `card_fix`) widać w trzech miejscach:
  * **karta części** — blok „Propozycja poprawek od <agent>”: dla każdego pola „było → będzie” (link do
    karty katalogowej, sklepy i zamienniki jako dopiski), źródło jako krótki link (sama domena, cały adres
    w linku), „Zrób” / „Nie”. Rozstrzygnięta propozycja znika z karty, po „Zrób” jest „Cofnij”;
  * **czat** — jedna linia na agenta: „<agent>: N propozycji poprawek kart” + „Przejrzyj”. Przegląd idzie
    po kolei: nazwa części i #id, było → będzie, źródło, „Zrób” / „Nie” / „Pomiń”, na końcu „Gotowe”.
    Pytania własnego asystenta (`ask_question`) zostają w czacie jak były;
  * **lista magazynu** — filtr „Z propozycją poprawek” (widoczny, gdy jakaś część ma otwartą propozycję).

  Odpowiedź („Zrób” = `choice` 0, „Nie” = 1) i „Cofnij” idą tym samym endpointem pytań co zawsze
  (`POST /api/hub/questions/{id}/answer|undo`), więc partia Historii jest ta sama. Nowe odczyty (nic nie
  zapisują): `GET /api/hub/parts/{id}/fix-proposals` i `GET /api/hub/fix-proposals` (`detail=0` bez
  wierszy; pola: `total`, `agents`, `part_ids`, `ids`, `proposals[]` z `rows` „było/będzie”, `source`
  `{url, domain}`, `agent`, `part`, `note`). `GET /api/hub/questions` bez zmian; z `exclude=fix_proposals`
  pomija te propozycje i dodaje pole `fixes`. `GET /api/hub/questions` dodaje do pytania pole `origin`:
  `{"kind": "external", "name": "...", "prefix": "..."}` albo `null`.
