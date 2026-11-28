# Czat przez komputer przy stole i dyktowanie (etap 9: P9.1, P9.2, P9.3)

Projekt spisany przed kodem (2026-11-27). Decyzje: ADR-050 (czat przez stanowisko) i ADR-051
(rozpoznawanie mowy) w `docs/03-decyzje.md`. Stary interfejs `pwa/hub/` się nie zmienia.

## 0. Stan wyjściowy (sprawdzony w kodzie i na `192.0.2.170` 2026-11-27)

- **Przełącznik silnika** to jedno ustawienie `assistant_engine` (`bom_agent/assistant.py`,
  `_engine()`): `"api"` = asystent na kluczu API w hubie (ADR-039), wszystko inne = `"agent"` =
  program `hobbylab-bench` na komputerze wybranym w Ustawieniach (`assistant_bench`, ADR-031).
  Dotyczy dziś tylko zleceń (rozpoznanie, oceny, dane od dostawców…).
- **Czat działa tylko z silnikiem API**: `ChatEngine.state()` (`bom_agent/chat.py`) przy
  `engine != "api"` zwraca `ready=false, reason="engine"`, a okienko czatu pokazuje „czat wymaga
  silnika API”. Czat liczy pętlę narzędzi w hubie (`_attempt`), z trzema poziomami modeli i
  przekazaniem w górę (`escalate`), zapis tylko przez `propose_action` → karta „Zrób / Nie”.
- **`hobbylab-bench` 0.6.2** na `192.0.2.170` (`~/hobbylab-bench`, identyczny z repo, sprawdzone `diff`):
  jedno gniazdo WebSocket do huba (`http://192.0.2.63:8091`), wiadomości `run` → `claude -p` z
  narzędziami jednego rodzaju zleceń przez `<hub>/mcp/` z kluczem stanowiska. Claude Code 2.1.325.
  Nie ma `ask_question` w `BASE_TOOLS` ani zdania o nim w poleceniu (`assistant_prompt.md`), więc
  przebiegi z komputera nie mogą zadać pytania; silnik API może (etap 8C).
- **Rozpoznawanie mowy:** `192.0.2.16` nie ma już Whispera (od 2026-09-16 to węzeł Proxmox; nota
  `infra/host-16-gpu-voice.md`). Na `192.0.2.170` jest RTX 3060 12 GB (karta pulpitu, CUDA działa,
  ok. 1,5 GB zajęte), Python 3.12 z `venv`, `ffmpeg`. Port 8310 wolny. ufw na `192.0.2.170` blokuje ruch
  przychodzący (nota `192.0.2.170`, sekcja Packet), a sudo wymaga hasła.

## 1. P9.1 — czat przez program na komputerze

### 1.1. Zasada

Ten sam przełącznik: silnik `api` → czat jak dziś; silnik `agent` → każda tura czatu idzie do
programu stanowiska wybranego jako asystent. Program uruchamia `claude -p` na subskrypcji Piotra.
Zasady czatu bez zmian: **odczyt bez pytania, każdy zapis to karta „Zrób / Nie” z „Cofnij”** —
karty tworzy hub, tym samym kodem co dziś (`chat_actions.propose`), a „Zrób” wykonuje hub.
Sesja na komputerze nie dostaje żadnego narzędzia zapisującego do magazynu.

### 1.2. Osobny adres narzędzi czatu `/chat-mcp/` z kluczem jednej tury

- Hub przed turą tworzy **klucz tury**: `secrets.token_urlsafe(32)`, tylko w pamięci procesu,
  związany z (`cid`, `mid` — wiadomość odpowiedzi, `user`, `lang`, `tier`, numer stanowiska).
  Ważny do końca tury, najdłużej `CHAT_TURN_MAX_S = 360` s. Po turze kasowany.
- `/chat-mcp/` (wzór: `agent_mcp.py`, osobny serwer MCP, nagłówek ustawiany przez otoczkę ASGI,
  nigdy od klienta) wpuszcza tylko ważny klucz tury. Klucz stanowiska i klucze agentów nie działają;
  klucz tury nie działa na `/mcp/` ani `/agent-mcp/`.
- Narzędzia (te same funkcje co w czacie API):
  - `READ_TOOLS` z `chat.py` (12 narzędzi `mcp_server` tylko do odczytu),
  - narzędzia czatu z `chat_read` (`hub_lookup`, `boxes`, `show_photo` — `chat_read.TOOL_NAMES`),
  - `propose_action(kind, params…)` — ten sam schemat i ten sam kod co w czacie API
    (`chat_actions.propose(self.chat, ctx, cid, mid, args)`), odpowiedź tym samym tekstem
    („Card #… is now shown… It is NOT done yet.”). Karta trafia do strumienia tury (zdarzenie
    `proposal`) przez kolejkę tury,
  - `escalate(tier, reason)` — jak w API, raz na pytanie, tylko w górę.
- **Strażnik poziomu** jak `_handup` w API: na poziomie `fast` wywołanie `show_photo`/`part_photos`
  albo `propose_action` z rodzajem `needs_careful` nie wykonuje się; narzędzie odpowiada
  „Handed up to a stronger model. Stop now and write nothing more.” i ustawia przekazanie.
- Wynik narzędzia przycinany jak w API (`cap_blocks`, 12000 znaków). Obrazy idą jako obrazy MCP.

### 1.3. Wiadomości na gnieździe stanowiska (rozszerzenie ADR-030/031)

```
hub → bench   chat {turn, model, system, prompt, mcp_path, token, max_turns}
              chat_stop {turn}
bench → hub   chat_event {turn, kind: "delta", text}      kawałek tekstu odpowiedzi
              chat_event {turn, kind: "tool", name}       nazwa narzędzia (bez mcp__chat__)
              chat_done {turn, ok, text, error, seconds}  koniec (ok=false: error = zdanie)
hello         … "chat": 1, "stt": {ok, model, device, error}   (nowe pola; brak = stara wersja)
stt {stt}     zmiana stanu rozpoznawania mowy (sprawdzane co 5 min)
```

- `system`: `chat.system_text()` + akapit dla programu (rozdz. 1.5). `prompt`: historia rozmowy
  zbudowana jak `ChatEngine.history()` (te same 30 wiadomości, ta sama notka ekranu), złożona
  w jeden tekst: `### Person:` / `### Assistant:` na przemian, ostatnia wiadomość osoby na końcu.
- Program: `claude -p <prompt> --system-prompt <system> --model <model> --mcp-config <plik>
  --strict-mcp-config --allowed-tools mcp__chat__* (wyliczone) --max-turns <max_turns>
  --output-format stream-json --verbose --include-partial-messages`, wbudowane narzędzia Claude
  Code wyłączone (`--tools ""`, jeśli wersja zna tę opcję; inaczej `--disallowed-tools` z listą),
  w pustym katalogu tymczasowym (jak przebiegi). Plik MCP z kluczem tury: 600, w tym katalogu,
  kasowany po turze. Nazwa serwera w pliku: `chat`.
- Program czyta strumień JSON: tekst z `stream_event`/`content_block_delta`/`text_delta` →
  `chat_event delta` (zbierane, wysyłane najwyżej co 150 ms); `tool_use` → `chat_event tool`;
  wynik końcowy z wiadomości `result` (`result`, `is_error`). Gdy przyszło kilka wiadomości
  asystenta, tekst odpowiedzi to tekst wszystkich bloków tekstu, z pustą linią między turami.
- Jedna tura czatu naraz na stanowisku (druga → `chat_done ok=false` „Asystent na komputerze
  odpowiada na inne pytanie.”); tura czatu może iść równolegle z przebiegiem zleceń.
- `chat_stop` zabija proces (`proc.kill()`), program odsyła `chat_done` z tym, co ma.
- Limit czasu programu: `CHAT_TIMEOUT_S = 300`.
- Błąd logowania (`AUTH_FAILED`) → jak w przebiegach: zgłoszenie `assistant` z `ok=false`.

### 1.4. Hub: tura przez stanowisko (`bom_agent/chat_bench.py`, wołane z `ChatEngine.run`)

- `ChatEngine.state()`: przy silniku `agent` gotowość zależy od stanowiska asystenta:
  brak/rozłączone → `reason="bench_offline"`; Claude Code niegotowy/niezalogowany →
  `"bench_claude"`; program bez `chat` w `hello` → `"bench_old"`. Pole `engine` jak dziś;
  nowe pole `via`: `"api"` albo `"bench"`. Brak klucza API przy silniku `agent` nie przeszkadza.
- `ChatEngine.run`: przy `via == "bench"` zamiast `_attempt` → tura przez stanowisko. Zdarzenia
  dla interfejsu **te same** co dziś (`start`, `delta`, `tool`, `proposal`, `escalate`, `done`,
  `error`), więc okienko czatu nie potrzebuje innej ścieżki. Limit dzienny w USD nie dotyczy
  (subskrypcja), koszt wiadomości 0, w `chat_usage` nic nie przybywa. Model w wiadomości = model
  poziomu (jak dziś).
- Przekazanie w górę: po `chat_done` z ustawionym przekazaniem hub kasuje karty tej tury
  (`drop_pending`), wysyła `escalate`, robi nowy klucz tury i nową turę z `handover` (ten sam tekst
  co w API). Najwyżej jedno przekazanie na pytanie. Strażnik po stronie huba ustawia przekazanie i od
  razu wysyła `chat_stop` (nie czekamy, aż słabszy model skończy).
- Stop osoby (`ChatEngine.stop`) → `chat_stop` do programu; zapis częściowy jak `_save_partial`.
- Rozłączenie stanowiska albo brak `chat_done` w `CHAT_TURN_MAX_S` → wiadomość `notice`
  (kod `error`) z tekstem „Komputer z asystentem przestał odpowiadać (…). Spróbuj ponownie albo
  przełącz silnik na API (Ustawienia → Asystent).” Karty już utworzone zostają (jak przy Stop).
- Linki w odpowiedzi (`parse_links`) i zastępowanie przy „Odpowiedz jeszcze raz” — bez zmian.
- Dziennik: ta sama linia „Chat: turn finished … tiers=… tools=…” z dopiskiem `via=bench`.

### 1.5. Akapit polecenia dla programu (dopisywany do `system_text()`)

```
How you run here
- You run as Claude Code on the owner's computer. Your only tools are the hub's tools listed
  for this chat (prefix mcp__chat__). You have no files, no shell and no web here.
- Write your answer as plain text in your final message; the hub shows it in the chat.
```

### 1.6. `ask_question` w przebiegach z komputera

- `hobbylab_bench/assistant.py`: `BASE_TOOLS = ["agent_instructions", "take_jobs", "finish_job",
  "ask_question"]`.
- `assistant_prompt.md`: pierwszy akapit słowo w słowo jak w `assistant_api.PROMPT` (pytanie przez
  `ask_question`, nigdy nie czekać na odpowiedź). Komentarz w `assistant_api.py` o „bench gets the
  same sentence” staje się prawdą.
- Hub: `ask_question` na `/mcp/` już jest (źródło `mcp`); tylko test, że stanowisko może go wołać.

## 2. P9.2 — rozpoznawanie mowy i mikrofon w czacie

### 2.1. Usługa `hobbylab-stt` na `192.0.2.170`

- Katalog w repo: `hobbylab-bench/stt/` (`server.py`, `requirements.txt`, `hobbylab-stt.service`,
  `README.md`). Na `192.0.2.170`: `~/hobbylab-stt/` z własnym `venv`, usługa `systemctl --user`.
- `faster-whisper` (CTranslate2) z bibliotekami CUDA z pip (`nvidia-cublas-cu12`,
  `nvidia-cudnn-cu12`), model `large-v3-turbo` (`compute_type="int8_float16"`, ok. 1,6 GB pobrane,
  ok. 2–3 GB VRAM). Brak CUDA → CPU, `int8`, ten sam model (wolniej, ale działa).
- Słucha **tylko `127.0.0.1:8310`** — bez otwierania portu w ufw, bez sudo.
- `GET /health` → `{ok, model, device, loaded}`. `POST /transcribe?lang=pl` — treść = nagranie
  (`audio/webm`, `audio/ogg`, `audio/mp4`, `audio/wav`; dekoduje PyAV z faster-whisper), najwyżej
  10 MB i 120 s → `{text, seconds, device}`. Jedno rozpoznanie naraz (blokada). Filtr ciszy (VAD).
- Model ładowany przy pierwszym nagraniu, zwalniany po 20 min bezczynności (VRAM wraca dla Resolve,
  ComfyUI). Pierwsze dyktowanie po przerwie trwa dłużej (ładowanie, kilka–kilkanaście sekund).

### 2.2. Droga nagrania: telefon/przeglądarka → hub → gniazdo stanowiska → `127.0.0.1:8310`

- `hobbylab-bench`: w `Link.serve` sterownik `stt` nie jest urządzeniem — jego adres to
  `cfg.get("stt_url", "http://127.0.0.1:8310")`. `hello` niesie `stt` (wynik `GET /health`,
  krótki limit czasu), sprawdzane ponownie co 5 min; zmiana → wiadomość `stt`.
- Hub: `POST /api/chat/transcribe` (treść = nagranie, `Content-Type: audio/*`, najwyżej 10 MB):
  wybiera połączone stanowisko z `stt.ok` (najpierw stanowisko asystenta), woła
  `conn.request("stt", "POST", "transcribe", "lang=pl", …)`, zwraca `{text}`. Brak stanowiska →
  503 „Rozpoznawanie mowy działa, gdy komputer przy stole jest włączony.” Błąd → 502 ze zdaniem.
- `GET /api/chat/state` dostaje pole `stt: true|false` (jest stanowisko z działającym `stt`).
- Działa przy **obu** silnikach czatu — dyktowanie tylko wpisuje tekst do pola wiadomości.

### 2.3. Przycisk mikrofonu w okienku czatu (hub2)

- Widoczny, gdy `stt` z `state` jest prawdą i przeglądarka ma `navigator.mediaDevices.getUserMedia`
  i `MediaRecorder` (czyli przez HTTPS: `https://hobbylab.example.com/hub2/`). Inaczej
  ukryty (bez pustego miejsca).
- Stuknięcie → nagrywanie (przycisk czerwony, licznik sekund, pole „Mów…”); drugie stuknięcie →
  stop → „Rozpoznaję…” → tekst dopisany do pola wiadomości (nie wysyłany sam), kursor na końcu.
  Limit 120 s (zatrzymanie samo). Odmowa dostępu do mikrofonu / błąd → krótki komunikat pod polem.
- Format: pierwszy obsługiwany z `audio/webm;codecs=opus`, `audio/ogg;codecs=opus`, `audio/mp4`.

## 3. P9.3 — wygląd „Pytań asystenta” w okienku czatu

Opis problemu w `docs/PLAN-WDROZENIA-2026-11.md` (P9.3). Wymagania:

- Tytuł propozycji agenta zewnętrznego krótki: „Perplexity proponuje poprawki karty #1771” (+ nazwa
  części, obcięta wielokropkiem w jednej linii). Długi adres źródła **nie** w tytule.
- Źródło: osobna linia „Źródło: <a>domena</a>” (sama domena, np. `tme.eu`, link do pełnego adresu,
  `target=_blank rel=noopener`), łamanie słów tylko na odstępach; adresy nigdy nie rozpychają karty
  (`overflow-wrap:anywhere` dla długich tokenów w liście zmian).
- Lista zmian czytelna: pole — wartość, po linii; długa wartość zwijana do 2 linii.
- Sekcja pytań bez własnego przewijania i bez poziomego paska; przewija się całe okienko czatu.
  Przy jednej otwartej propozycji „Zrób / Nie” widoczne bez przewijania (okienko ~400 px na
  komputerze 1440×900 i telefon 390×844).
- Pomiar w teście: `scrollWidth <= clientWidth` dla okienka czatu i sekcji pytań; prostokąt
  przycisków „Zrób”/„Nie” w widoku okna przy otwartej jednej propozycji, w obu szerokościach.

## 3B. P9.4 — okienko czatu na komputerze: rozmiar i przesuwanie (Piotr, 2026-11-27)

- Tylko układ komputerowy (ten sam próg szerokości, przy którym dziś czat jest okienkiem, a nie
  pełnym ekranem). Telefon bez zmian.
- Przesuwanie: chwyt za pasek tytułu „Czat” (nie za przyciski w nim), myszą i dotykiem
  (Pointer Events, `setPointerCapture`).
- Zmiana rozmiaru: uchwyt w prawym dolnym rogu i na krawędziach (lewa, prawa, górna, dolna, rogi);
  najmniej 320×360 px, najwięcej rozmiar okna przeglądarki minus 16 px marginesu.
- Okno nigdy nie wychodzi poza ekran: po przesunięciu, zmianie rozmiaru, `resize` okna przeglądarki
  i przy wczytaniu zapamiętanego położenia pozycja i rozmiar są przycinane do widoku.
- Zapamiętane w tej przeglądarce: `localStorage` klucz `hub2.chat.window` = `{x, y, w, h}`, każdy
  odczyt i zapis w `try/catch` (bez pamięci okno działa z domyślnym rozmiarem).
- „Przywróć domyślne” w menu okienka (to samo menu co dziś; dostępne z klawiatury), kasuje zapis
  i wraca do domyślnego miejsca i rozmiaru.
- P9.3 musi działać w rozmiarze domyślnym (pomiar z rozdz. 3 robimy na domyślnym).

## 4. Granice

- Nic nie zapisujemy do żywego magazynu przy sprawdzaniu; pozycja kolejki 842 nietknięta.
- `pwa/hub/` bez zmian (`git diff 7ec482a -- hobbylab-hub/pwa/hub` puste).
- NPM/Authelia na `.4` bez zmian (mikrofon działa przez istniejący adres HTTPS).
