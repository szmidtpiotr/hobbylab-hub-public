# bom-agent — wdrożenie / deployment

Usługa (FastAPI + MCP) w jednym kontenerze. Kontekst budowania to katalog główny repo.

```bash
cd deploy/bom-agent
cp ../../.env.example .env     # uprawnienia 600, NIE do repo
docker compose up -d --build
curl -s localhost:8091/health
```

`status: ok` oznacza, że usługa stoi i czyta własny magazyn (`store: sqlite`, liczba części).
Pole `partdb` jest tylko informacyjne (pozostałość pierwszej wersji); `reachable: false` jest
stanem prawidłowym.

## Układ

```
deploy/bom-agent/
  docker-compose.yml
  .env        sekrety, 600, nie w repo
  data/       bazy (hub.db, bom.db), zdjęcia, ustawienia — to jest do backupu
```

Port 8091 jest wystawiony na sieć lokalną, żeby reverse proxy (np. na innej maszynie) mogło
go dosięgnąć. HTTPS jest potrzebny dla aparatu w PWA na telefonie.

## HTTPS (opcjonalnie)

Bez HTTPS działa wszystko poza dyktowaniem głosem w czacie i instalacją huba jako aplikacji na
telefonie (przeglądarka pozwala na mikrofon i service worker tylko pod `https://` albo
`localhost`). Najprościej: reverse proxy z certyfikatem (np. Caddy albo Nginx Proxy Manager)
na domenę lub poddomenę wskazującą serwer, przekierowanie na `http://<serwer>:8091`, a w `.env`
`PUBLIC_BASE_URL=https://twoja-domena` i `HUB_PUBLIC_URL=https://twoja-domena/hub`, potem
`docker compose up -d`.

## `.env`

Pełna lista z opisem: [`../../.env.example`](../../.env.example). Najważniejsze:

```
INVENTORY_STORE=sqlite
HUB_FRONTEND=new
PUBLIC_BASE_URL=https://hub.example.com   # adres widoczny z telefonu
MCP_HTTP_TOKEN=                           # transport HTTP MCP; stdio go nie używa
TESTER_URL= / TESTER_TOKEN=               # opcjonalny tester elementów (ADR-026)
KADR_URL=                                 # opcjonalna kamera stanowiska (ADR-025)
```

## Kopia i przeniesienie na nową maszynę

Cały Hub mieści się w jednym pliku `.zip`: baza magazynu (`hub.db`), kolejka
i numery P (`bom.db`), ustawienia z kluczami dostawców (`settings.json`),
zdjęcia i pliki (`media/`, `intake/`) oraz `manifest.json` (wersja aplikacji,
numer schematu, liczby części, data). Bazy kopiowane są przez API kopii SQLite,
więc kopia jest spójna także wtedy, gdy Hub w tym czasie zapisuje. Biblioteki
KiCada (`data/kicad/`) w kopii nie ma — Hub pobiera ją od nowa
(Ustawienia → Moduły stanowiska).

**Plik kopii trzymaj jak samą bazę:** są w nim klucze dostawców.

### Zrobienie kopii

- W aplikacji: Ustawienia → Dane i kopie → „Pobierz kopię teraz”.
- Z wiersza poleceń:

  ```bash
  docker compose exec bom-agent python -m bom_agent backup /data/backups/reczna.zip
  ```

### Przywrócenie w działającym Hubie

Ustawienia → Dane i kopie → „Przywróć z pliku…”. Hub pokaże, z kiedy jest
kopia i co zostanie zastąpione, i poprosi o wpisanie słowa `PRZYWRÓĆ` (albo
`RESTORE`). Przed podmianą **zawsze** robi kopię obecnego stanu w
`data/backups/`. Kopia z nowszego Huba (wyższy numer schematu) jest odrzucana;
kopia ze starszego jest po przywróceniu aktualizowana (migracje).

### Przeniesienie na nową maszynę

1. Na starej maszynie pobierz kopię i skopiuj plik `.zip` na nową.
2. Na nowej maszynie sklonuj repo i przygotuj `.env` — jeszcze bez uruchamiania usługi.
3. Zbuduj obraz i przywróć kopię jednorazowym kontenerem:

   ```bash
   mkdir -p data && cp ~/hobbylab-hub-RRRRMMDD-GGMMSS.zip data/kopia.zip
   docker compose build
   docker compose run --rm bom-agent python -m bom_agent restore /data/kopia.zip
   ```

   `--yes` pomija pytanie o potwierdzenie.
4. `docker compose up -d`, potem `curl -s localhost:8091/health` — `parts`
   ma się zgadzać z liczbą części w kopii.
