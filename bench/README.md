# HobbyLab Bench — program przy stole

Program na komputerze przy stole warsztatowym. **Sam łączy się z HobbyLab Hub** (jedno stałe połączenie
WebSocket wychodzące z komputera — żadnego otwartego portu), pokazuje hubowi, co jest podłączone (kamery,
porty szeregowe), uruchamia sterowniki wybrane w hubie i odpowiada na wywołania ekranów huba. Decyzja:
ADR-030 w `hobbylab-hub/docs/03-decyzje.md`.

## Sterowniki

| Sterownik | Urządzenia | Kod |
|---|---|---|
| `camera` | kamery UVC (`/dev/v4l/by-id/*-video-index0`) | kod Kadru (`bench_cam.py` z katalogu `~/bench-cam`, z jego zdjęciami i ustawieniami) |
| `ictester` | Arduino Mega testera układów (`/dev/serial/by-id/…`) | pakiet `ictester` (ic-tester), dane w `~/.local/share/hobbylab-bench/ictester` |
| `printer` | drukarka etykiet Brother QL (USB) | `drivers/printer.py` |
| `battery` | obciążenie Atorch DL24P (CH340, `/dev/serial/by-path/…`) — test pojemności akumulatorów | `drivers/battery.py`, przebieg testu w `~/.local/share/hobbylab-bench/battery/` (`run.json` + CSV) |

Płytki z układem CH340 (DL24, Riden na USB, ESP, Arduino) mają wspólną nazwę w `/dev/serial/by-id`,
więc program pokazuje je po gnieździe USB (`/dev/serial/by-path/…`). Sterownik `battery` otwiera tylko
port wybrany w hubie, rozpoznaje DL24 po odpowiedzi protokołu i portu, który nie odpowiedział jak DL24,
więcej nie dotyka (do kliknięcia „Sprawdź ponownie”).

Sterownik słucha tylko na `127.0.0.1` (losowy port); z zewnątrz dostępny jest wyłącznie przez hub.

Jedna Mega ma jednego właściciela. Jeśli na komputerze działa już usługa ic-tester (jej okno
„IC Tester” z niej korzysta), sterownik `ictester` nie otwiera Megi drugi raz, tylko przekazuje
zapytania do tej usługi — hub i okno widzą wtedy ten sam tester, historię i ustawienia.

## Asystent (ADR-031)

Wybrane w hubie stanowisko uruchamia też asystenta: hub wysyła „przebieg” (rozpoznanie, ocena,
dane od dostawców), program uruchamia `claude -p` tylko z narzędziami tego rodzaju i odsyła wynik.
Harmonogram i przyciski są w hubie; tu nie ma crona. Potrzebny zainstalowany i **zalogowany**
Claude Code (`claude`, potem `/login`). Narzędzia sesja dostaje z huba (`<hub>/mcp/`) z kluczem
stanowiska. Zapis przebiegów: `~/.local/share/hobbylab-bench/assistant/rounds.log`.

## Okno i ikona (ADR-031)

- **Okno programu:** `http://127.0.0.1:8094/` (port: `local_port` w konfiguracji) — przy pierwszym
  uruchomieniu wpisujesz tu kod z huba; potem stan połączenia i Claude Code, „Ten komputer uruchamia
  asystenta”, wstrzymanie, przyciski („Sprawdź nowe części”, „Pobierz brakujące datasheety”), urządzenia.
- **Ikona w pasku:** `python3 -m hobbylab_bench tray` (potrzebny `pystray`; na Ubuntu z GNOME
  rozszerzenie AppIndicator). Kolor: zielony gotowy, bursztynowy pracuje, szary wstrzymany / asystent
  na innym komputerze, czerwony brak połączenia albo Claude Code niegotowy. Start z pulpitem włącza się
  w oknie programu. Język: `"language": "pl"` w konfiguracji, inaczej język systemu.

## Instalacja na Windows

1. Skopiuj katalog programu na komputer (albo pobierz paczkę) i kliknij dwukrotnie **`INSTALUJ.cmd`**.
   Uprawnienia administratora nie są potrzebne. Instalator (`install-windows.ps1`) stawia Pythona 3.13
   z python.org dla tego użytkownika, prywatne środowisko z pakietami, program w
   `%LOCALAPPDATA%\HobbyLabBench\app`, skrót „HobbyLab Bench” w menu Start i start przy logowaniu.
2. Ikona pojawia się w zasobniku, a okno programu prosi o kod z huba.
3. Asystent: zainstaluj Claude Code (`irm https://claude.ai/install.ps1 | iex`), uruchom raz `claude`
   i zaloguj się. Program sam to zauważy w ciągu 5 minut.

Na Windows wszystko działa w jednym procesie (`hobbylab-bench desktop`): połączenie z hubem, okno i ikona.
Zamknięcie programu z menu ikony zatrzymuje też połączenie; wraca z menu Start. Dziennik:
`%LOCALAPPDATA%\HobbyLabBench\data\bench.log`. Kamera i tester układów na razie tylko na Linuksie.

## Instalacja (Linux) — skryptem

`bash install-linux.sh` (z tego katalogu, bez `sudo`): środowisko Pythona w
`~/.local/share/hobbylab-bench/venv`, program w `~/.local/share/hobbylab-bench/app`, usługa
użytkownika `hobbylab-bench` (systemd), wpis w menu, grupy `video` i `dialout`. Ponowne
uruchomienie aktualizuje program. Potem kod z huba wpisujesz w oknie `http://127.0.0.1:8094/`.

## Instalacja (Linux, ręcznie; użytkownik z grupami `video` i `dialout`)

1. Skopiuj katalog do `~/hobbylab-bench`. Potrzebne pakiety Pythona: `websockets`, `httpx`
   (+ `fastapi`, `uvicorn` dla okna programu i `ictester` dla testera; `pystray` dla ikony:
   `pip3 install --user --break-system-packages pystray`).
2. W hubie: Ustawienia → Moduły stołu → **Dodaj stanowisko** — hub pokaże polecenie z kodem:
   `python3 -m hobbylab_bench pair http://<hub> <KOD> [nazwa]` (uruchom w `~/hobbylab-bench`).
3. Usługa: `cp hobbylab-bench.service ~/.config/systemd/user/ && systemctl --user enable --now hobbylab-bench`.
4. W hubie przy stanowisku: „Dodaj jako kamerę” / „Dodaj jako tester układów” przy wykrytych urządzeniach.

Inne polecenia: `python3 -m hobbylab_bench devices` (co jest podłączone),
`python3 -m hobbylab_bench migrate-ictester [katalog]` (jednorazowa kopia historii starego ic-testera).

Konfiguracja: `~/.config/hobbylab-bench/config.json` (adres huba, klucz stanowiska — plik 600).
Dziennik: `journalctl --user -u hobbylab-bench`.

## Powrót do starych usług (gdyby coś nie działało)

`systemctl --user disable --now hobbylab-bench`, potem `systemctl --user enable --now bench-cam`
i `sudo systemctl enable --now ic-tester.socket`. Hub przełączy się na nie, gdy w Ustawieniach odłączysz
stanowisko (wtedy wraca „stary sposób”: adres i klucz modułu).

## Drukarka etykiet (sterownik `printer`)

Brother QL na USB (sprawdzone: QL-700). Hub renderuje etykietę i wysyła PNG; sterownik zamienia go
biblioteką `brother_ql_next` na język drukarki i zapisuje do `/dev/usb/lpN`. Numer `N` zmienia się po
przepięciu, więc sterownik szuka drukarki po identyfikatorze producenta USB (`04f9`) przy każdym druku.

- Biblioteka dla tego samego `python3`, którym działa program: `python3 -m pip install --user --break-system-packages brother_ql_next`.
- Dostęp bez roota: reguła udev `/etc/udev/rules.d/60-brother-ql.rules` (`MODE=0666` dla `idVendor 04f9`).
- Przycisk „Editor Lite” na drukarce musi być wyłączony (lampka zgaszona).
- W hubie: Ustawienia → Moduły → stanowisko → urządzenie „Brother QL-700” → „Użyj jako drukarki etykiet”.

## Czat (hub2)

Okienko czatu w hubie może odpowiadać przez Claude Code z tego komputera (subskrypcja zalogowana tutaj).
Hub przysyła pytanie, program uruchamia `claude -p` w pustym katalogu tymczasowym, tylko z narzędziami czatu
huba (`mcp__chat__*`, bez plików, powłoki i internetu; klucz tury w pliku 600 kasowanym po odpowiedzi) i na
bieżąco odsyła tekst. Jedna tura naraz; przycisk „Stop” w czacie przerywa sesję. Limit jednej tury: 300 s
(opcji `--max-turns` nie używamy — nie ma jej w `claude --help`). Kod: `hobbylab_bench/chat.py`.

## Dyktowanie

Przycisk mikrofonu w czacie wysyła nagranie przez hub do tego programu, a ten do lokalnej usługi
`hobbylab-stt` (`http://127.0.0.1:8310`, zmiana: `stt_url` w konfiguracji). Instalacja usługi:
`stt/README.md`. Program sprawdza ją przy połączeniu i co 5 minut; bez usługi czat działa, tylko bez mikrofonu.
