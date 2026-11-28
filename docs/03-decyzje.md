# 03 — Decyzje architektoniczne (ADR)

Format: kontekst → decyzja → uzasadnienie → konsekwencje. Data w formacie ISO.

Statusy: `Przyjęty`, `Otwarty`, `Wycofany`.

---

## ADR-001 — Binner jako baza magazynowa

**Data:** 2026-08-14 · **Status:** ~~Wycofany~~ — zastąpiony przez **ADR-015**

> **Dlaczego wycofany.** Trzy fakty, ustalone już po podjęciu tej decyzji, obaliły jej podstawy: upstream jest uśpiony od kwietnia 2026 i maintainer zniknął z GitHuba, Binner nie ma trwałych tokenów API do własnego REST-a, a jego najlepsza funkcja — automatyczne uzupełnianie danych części — działa przez **hostowaną** usługę Swarm poza repozytorium, więc jest nie do uratowania forkiem. Zapis zostaje, żeby było widać, co i na jakiej podstawie zmieniono.

**Kontekst.** Rozważane: InvenTree, Part-DB, Binner, budowa od zera.

**Decyzja.** Binner jako warstwa magazynowa.

**Uzasadnienie.**
- Użytkownik już z niego korzystał — znajomość UI to realna oszczędność.
- Celuje w makerów i hobbystów, nie w produkcję. InvenTree to model ERP (zamówienia zakupu, firmy, build ordery) — cała ta maszyneria byłaby przeszkodą, nie pomocą.
- Ma integrację **TME**, czyli polskiego dostawcy. InvenTree i Part-DB tego nie mają out of the box.
- Ma KiCad HTTP Library — schemat ciągnie części wprost z bazy.
- Ma custom fields, czyli miejsce na nasze metadane bez dotykania schematu.
- Ma edytor i druk etykiet.

**Konsekwencje.**
- Backend to .NET/C# — obcy dla reszty naszego stacku (Python). Akceptowalne, bo go nie piszemy.
- Wersja darmowa ogranicza do 3 użytkowników. Nas jest jeden. Bez znaczenia.
- Zależymy od tempa upstreamu w sprawie poprawek. Łagodzone przez ADR-002.

---

## ADR-002 — Nie forkujemy warstwy magazynowej

**Data:** 2026-08-14 · **Status:** Przyjęty · **Zaktualizowany po ADR-015** · **Zastąpiony przez ADR-029 od przełączenia silnika (etap 3 planu)**

> Zasada sformułowana pierwotnie dla Binnera. Obowiązuje **niezmieniona** dla Part-DB — zmienia się tylko nazwa produktu i konkrety poniżej.

**Kontekst.** Pierwszy pomysł: odforkować bazę magazynową i dobudować funkcje w środku.

**Decyzja.** Zero zmian w kodzie warstwy magazynowej. Używamy oficjalnego obrazu. Nasze funkcje żyją w osobnej usłudze nad jej REST API.

**Uzasadnienie.**
- Repo ma ponad tysiąc commitów w C#/.NET plus React SPA. Zmiany w środku oznaczają konflikt merge przy każdym wydaniu upstreamu.
- Realny scenariusz: po trzech miesiącach przestajesz ciągnąć update'y i zostajesz z martwym forkiem, który sam utrzymujesz.
- **Nic z tego, co chcemy dodać, nie musi być w środku Binnera.** MCP, intake foto, zamienniki i rezerwacje to warstwy nad danymi, nie zmiany w modelu danych.
- Aktualizacja sprowadza się do `docker pull`. Nasz kod nietknięty.

**Konsekwencje.**
- Wszystko, czego potrzebujemy, musi być osiągalne przez REST API Binnera. Weryfikacja tego założenia to pierwsze zadanie w M1 — jeśli API ma luki, dowiemy się na starcie, nie w połowie projektu.
- Gdy API czegoś nie odda: jeden cienki kontroler jako patch w `patches/`, nakładany przy budowie obrazu. Nie fork całości.
- Licencja warstwy magazynowej nie przenosi się na nasz kod, bo go nie modyfikujemy ani nie redystrybuujemy. Po ADR-015 chodzi o **AGPL-3.0 Part-DB**, nie GPL-3.0 Binnera — wniosek jest ten sam, bo obowiązki obu licencji uruchamia dopiero dystrybucja.

---

## ADR-003 — bom-agent w Pythonie, SQLite jako baza pomocnicza

**Data:** 2026-08-14 · **Status:** Przyjęty

**Decyzja.** Usługa satelitarna w Pythonie: FastMCP (serwer MCP) + FastAPI (API dla PWA) + SQLite w trybie WAL.

**Uzasadnienie.**
- Python to najdojrzalszy ekosystem MCP i stack, w którym pracujemy na co dzień.
- Skala hobbystyczna: rzędu 10 tys. rekordów, jeden użytkownik. SQLite wystarcza z ogromnym zapasem, a backup to skopiowanie jednego pliku.
- Jeden proces obsługuje MCP i HTTP — bez brokera, kolejki i workerów.

**Konsekwencje.** SQLite `bom-agent` przechowuje wyłącznie dane spoza modelu Part-DB (ADR-004) — po ADR-015 sprowadza się to do kolejki intake. Nie jest to druga baza magazynowa.

---

## ADR-004 — Warstwa magazynowa jest jedynym źródłem prawdy o częściach

**Data:** 2026-08-14 · **Status:** Przyjęty · **Zaktualizowany po ADR-015** · **Zastąpiony przez ADR-029 od przełączenia silnika (etap 3 planu)**

**Decyzja.** Wszystko, co dotyczy części i stanów, mieszka w **Part-DB** — łącznie z naszymi metadanymi, które idą w jego `Parameter` i `PartCustomState`. SQLite `bom-agent` trzyma tylko **kolejkę intake**.

> **Zakres SQLite skurczył się po ADR-015.** Pierwotnie miał trzymać także reguły zamienników, projekty i rezerwacje. Part-DB ma na to własne encje — `PartAssociation`, `Project`, `ProjectBOMEntry` — więc trzymanie tego u siebie łamałoby tę właśnie zasadę. Zostaje wyłącznie kolejka intake, bo Part-DB nie modeluje niczego podobnego.

**Uzasadnienie.** Dwa źródła prawdy o stanie magazynu zawsze się rozjeżdżają. Rozjazd oznacza utratę zaufania do bazy, a to jest dokładnie ta porażka, którą projekt ma wyeliminować.

**Konsekwencje.**
- Każdy odczyt stanu idzie do Part-DB. Dopuszczalny cache w pamięci z krótkim TTL i jawnym unieważnianiem po zapisie.
- Web UI Part-DB pokazuje komplet informacji o części, także te dodane przez agenta.

---

## ADR-005 — Rozpoznawanie wykonuje agent, nie osobna usługa wizyjna

**Data:** 2026-08-14 · **Status:** Przyjęty

**Kontekst.** Intake fotograficzny wymaga rozpoznania modułu ze zdjęcia (sitodruk typu `HC-SR04`, `MPU6050`, `ESP32-WROOM`).

**Decyzja.** Domyślnie: PWA wrzuca zdjęcia do kolejki, agent pobiera je narzędziem MCP `intake_pending()` jako obrazy i rozpoznaje sam. Opcjonalnie, jeśli kiedyś będzie potrzebny tryb bezobsługowy, można dołożyć wywołanie API z kluczem — ale to nie jest ścieżka domyślna.

**Uzasadnienie.**
- MCP przenosi obrazy w wynikach narzędzi, więc agent dosłownie widzi zdjęcie pojemnika.
- Zero dodatkowego kosztu API i zero modelu do utrzymywania.
- Agent w pętli jest tu **zaletą, nie obejściem**: przy niepewnym rozpoznaniu dopytuje zamiast po cichu zapisać śmieci. Rozpoznanie modułu z rozmytego zdjęcia bywa niejednoznaczne i wtedy człowiek musi rozstrzygnąć.

**Konsekwencje.**
- Intake fotograficzny wymaga sesji z agentem. To sesja wsadowa raz na karton, nie operacja na każdą sztukę — więc nie boli.
- Kolejka intake musi być trwała: zdjęcia z telefonu czekają, aż zaczniesz sesję.

### Który model czyta zdjęcia (2026-08-14)

Skoro rozpoznaje agent, „model wizyjny" to po prostu model prowadzący sesję. **Rekomendacja: Sonnet.**

Test na tym samym kadrze — zdjęcie z telefonu, drobny tekst (klawiatura laptopa), polecenie „nie zgaduj, pisz «nieczytelne»":

| | Haiku 4.5 | Sonnet 5 |
|---|---|---|
| Urządzenie (prawda: Dell, logo poza kadrem) | „**MacBook**, metal srebrny" — zmyślone | „laptop, marka **nie widać**" |
| Klawisze (prawda: `tab`, `caps lock`, `shift`, `ctrl`, `fn`, `alt`, Windows) | Ctrl, Shift, Caps Lock, **„cmd"** — klawisza `cmd` na zdjęciu nie ma | tab, caps lock, shift, ctrl, fn, alt, ikona Windows |

Haiku zobaczyło srebrny laptop i dopowiedziało markę razem z nieistniejącym klawiszem. To najgorszy możliwy tryb awarii dla magazynu: nie „nie wiem", tylko **pewne siebie zmyślenie prawdopodobnej nazwy**. W bazie zamieni się to w `ESP32-WROVER` zamiast `ESP32-WROOM`, a błąd wyjdzie dopiero przy budowie układu.

Opus jest tu **niepotrzebny i drogi** — odczyt sitodruku to percepcja, nie rozumowanie. Zostaje do sesji projektowych (`check_bom`, `find_substitute`), gdzie waży dobór zamienników.

Zastrzeżenie: jedna próbka, na zdjęciu laptopa, nie kuwety z modułami. Do potwierdzenia na pierwszym realnym zdjęciu pojemnika.

**Zabezpieczenie niezależne od modelu.** `intake_commit()` zapisuje dopiero po pokazaniu listy rozpoznanych części i potwierdzeniu przez użytkownika; niepewne pozycje idą do Part-DB oznaczone przez `PartCustomState`. Dzięki temu wybór modelu jest pokrętłem kosztu — słabszy model oznacza więcej poprawek przy zatwierdzaniu, a nie ciche śmieci w magazynie.

### Lokalny model zamiast agenta (Part-DB „AI Web Extractor") — zmierzone i odłożone

Part-DB v2.15 ma provider **AI Web Extractor** (`AIWebProvider.php`): wkleja się adres sklepu, on ściąga stronę i każe modelowi wyciągnąć z niej dane części. Obsługuje trzy platformy — **OpenRouter** (klucz API, płatne), **Ollama** i **LM Studio** (lokalne). Anthropic nie ma na liście, a subskrypcja Claude Code i tak nie jest poświadczeniem API: to licencja na klienta, nie klucz do wklejenia w cudzy serwer.

Wariant lokalny sprawdzony **na działającej Ollamie** (`192.0.2.170:11434`, wersja 0.30.6), na realnej stronie sklepu. Prawda ze strony: *Raspberry Pi 27W USB-C Power Supply*, producent **Raspberry Pi**, sprzedawca Botland.

| Model | Czas | Producent | Ocena |
|---|---|---|---|
| `gemma4:12b` | **366 s** | Raspberry Pi | poprawnie, ale nie do użycia |
| `qwen3:8b` | **84 s** | **Botland** | szybko i **błędnie** — wziął sklep za producenta |
| `qwen3.6:27b` | >600 s (przerwane) | — | poza zasięgiem |

**Przyczyna jest sprzętowa, nie programowa.** Na `192.0.2.170` model 12B waży 8,9 GB, a w pamięci karty mieści się 2,6 GB — reszta liczy się na CPU. GPU na `192.0.2.16` to GTX 1660 z 6 GB, czyli też za mało na tę klasę modelu. Zostaje wybór: poprawnie w sześć minut albo błędnie w półtorej.

**Decyzja: zostawiamy wyłączone.** Agent w sesji robi to samo w sekundy i — inaczej niż provider — **pyta przy niepewności** (ADR-005). Wpisanie sprzedawcy w pole producenta to dokładnie ta klasa cichego błędu, którą ten projekt ma eliminować: wyjdzie dopiero przy szukaniu zamiennika.

**Pułapka Ollamy, gdyby ktoś wracał do tematu.** Domyślne okno kontekstu jest mniejsze niż strona sklepu. Przy przekroczeniu model **nie zgłasza błędu** — zwraca pustą treść z `done_reason: length` po jednym tokenie. Wygląda to na awarię providera, a jest ucięciem wejścia; `num_ctx` trzeba podnieść albo obniżyć „Max. Website Content length" (domyślnie 50 000 znaków) do rozmiaru okna.

**Kiedy wrócić:** gdy pojawi się karta z co najmniej 10–12 GB VRAM, na której model klasy 12B liczy się w całości na GPU. Wtedy pomiar warto powtórzyć — issue **#63**.

### Rozmiar zdjęć przekazywanych przez MCP

Zdjęcie z Pixela to 4080×3072 i **~16 700 tokenów** na sztukę — dziesięć takich zjadłoby 167 tys. tokenów kontekstu na samych obrazach. Zmierzone warianty po przeskalowaniu (dłuższy bok, JPEG q80):

| dłuższy bok | plik | tokeny |
|---|---|---|
| 2048 | 220 kB | 4 210 |
| **1568** | **150 kB** | **2 469** |
| 1024 | 83 kB | 1 052 |
| 768 | 54 kB | 591 |

`intake_pending()` skaluje do **1568 px** — poniżej tego drobny sitodruk (`HC-SR04`, `AMS1117-3.3`) zaczyna ginąć, a to jedyna informacja, po której rozpoznaje się moduł. Oryginał zostaje nietknięty na dysku, więc powiększenie fragmentu pozostaje możliwe, gdyby kiedyś było potrzebne.

---

## ADR-006 — Bez własnego rozpoznawania mowy

**Data:** 2026-08-14 · **Status:** Przyjęty

**Decyzja.** Dyktowanie realizuje klawiatura telefonu (Gboard / iOS dictation) wpisując tekst do pola w PWA. Nie stawiamy Whispera ani żadnego STT.

**Uzasadnienie.** Dyktowanie systemowe jest darmowe, działa dobrze po polsku i nie wymaga żadnej infrastruktury. Parsowanie `"kuweta B3, dużo 100nF 0805, ze dwadzieścia elektrolitów 470u"` na rekordy i tak robi agent — a on dostaje tekst niezależnie od tego, kto go wyprodukował.

### Whisper w sieci lokalnej — sprawdzony i odłożony (2026-08-14)

Na `192.0.2.16:8300` stoi `voice-service`: Whisper **`small`** (`stt_language=pl`) plus TTS Piper, STT po WebSockecie `/voice/stt` — wysyła się kompletne nagranie, wraca `{text, language, confidence}`. Wydajność bez zarzutu: **0,9 s** na 9 s materiału.

Test na słownictwie warsztatowym (mowa wygenerowana TTS-em tej samej usługi):

| Powiedziane | Rozpoznane |
|---|---|
| Kuweta B3, dużo kondensatorów sto nanofaradów 0805 | „Kuwe tabecze, dużo **konnetatorów stąd** nanofaradów **0805**” |
| pięćdziesiąt diod 1N4148 | „**52,1 E4148**” |
| Trzy sztuki ESP32 WROOM | „3 sztuki **ST32 VRO**” |
| dwa czujniki HC-SR04 | „2 czujniki **HCS-04**” |
| Kuweta A1, sześć płytek ESP32 DevKit | „KUVETA i 1, **3 płyta KS-132 w kit**” |

Liczby normalizuje dobrze (`0805`, `470 mikrofaradów`, `25V`). Rozjeżdżają się **oznaczenia części i ilości** — „sześć płytek” wyszło jako „3 płyta”. Zły stan magazynowy jest gorszy niż brak stanu, więc to dyskwalifikuje tę ścieżkę jako domyślną.

**Decyzja: ADR-006 zostaje bez zmian.** Trzy powody, w kolejności wagi:

1. **Dyktowanie z klawiatury pokazuje tekst przed wysłaniem.** Gboard myli się podobnie, ale człowiek widzi wynik i poprawia go na miejscu. Przy STT po stronie serwera błąd jest niewidoczny aż do zatwierdzania.
2. **Największy dostępny zysk jest poza naszym zasięgiem.** Domenowy `initial_prompt` (biasowanie na „ESP32”, „HC-SR04”, „kondensator”) dałby najwięcej, a `voice-service` nie wystawia takiego parametru — `POST /voice/config` zna tylko `stt_model`, `stt_language`, `stt_beam_size`, `vad_filter` i progi VAD. Dołożenie go oznacza zmianę w kodzie **projektu AI-GM**, nie naszego.
3. **To zależność od cudzej maszyny**, spoza topologii tego projektu. Awaria `192.0.2.16` zabijałaby intake głosowy bez przyczyny związanej z magazynem.

Zastrzeżenie do pomiaru: testowana była **mowa syntetyczna**, a Whisper trenowano na ludzkiej — na realnym głosie wynik może być lepszy. Szybkiego testu z telefonu nie da się zrobić od ręki, bo konsola `voice-service` chodzi po gołym HTTP, a mikrofon w przeglądarce wymaga bezpiecznego kontekstu (ten sam warunek co przy aparacie, ADR-009).

**Kiedy wrócić.** Po `#32` (test na żywym kartonie). Jeśli dyktowanie z klawiatury okaże się męczące przy realnej skali, warunki powrotu są konkretne: model `medium`/`large-v3`, `initial_prompt` ze słownictwem warsztatowym i test na prawdziwym głosie. Wtedy nowy ADR — a nie ciche dołożenie usługi.

---

## ADR-007 — Dwie klasy dokładności stanu

**Data:** 2026-08-14 · **Status:** Przyjęty

**Decyzja.**

| Klasa | Co obejmuje | Jak liczymy |
|---|---|---|
| **A — dokładna** | moduły, płytki, mikrokontrolery, czujniki, układy scalone, złącza specjalne | sztuka po sztuce, dokładna ilość |
| **B — kubełkowa** | rezystory, kondensatory, diody, tranzystory ogólnego przeznaczenia, przewody, śruby | przedział: `brak` / `mało` (<10) / `sporo` (10–100) / `dużo` (>100) |

**Uzasadnienie.** Udawanie, że policzymy rezystory co do sztuki, to najpewniejszy sposób na porzucenie projektu. Do decyzji „czy mam czym to zbudować" przedział wystarcza w zupełności. Dla modułów dokładna liczba ma znaczenie, bo są drogie i jest ich mało.

**Konsekwencje — po ADR-015 realizowane natywnie w Part-DB, bez żadnych pól własnych.** Encja `PartLot` ma dokładnie to, czego potrzebujemy:

| Klasa | Jak zapisujemy w `PartLot` |
|---|---|
| **A — dokładna** | `amount` = liczba sztuk, `instock_unknown = false` |
| **B — kubełkowa** | `instock_unknown = true` + orientacyjny `amount`; `needs_refill = true` gdy się kończy |

To był miły zbieg okoliczności, nie projektowanie pod narzędzie: Part-DB modeluje „nie wiem ile dokładnie, ale jest" jako pierwszorzędny stan, bo to realny przypadek w warsztacie.

`consume()` odejmuje sztuki tylko dla klasy A. Dla klasy B nie rusza `amount`, tylko ustawia `needs_refill` przy dużym zużyciu — udawanie precyzji tam, gdzie jej nie ma, byłoby gorsze niż jej brak.

---

## ADR-008 — Osobna VM, nie kontener LXC

**Data:** 2026-08-14 · **Status:** ~~Wycofany~~ — zastąpiony przez **ADR-012**

**Decyzja (nieaktualna).** Maszyna wirtualna na Proxmoxie, Debian 12, Docker Compose.

**Uzasadnienie (nieaktualne).** Docker w LXC wymaga `nesting=1` i potrafi się gryźć z .NET, a oszczędność RAM jest znikoma. Ewentualne przepuszczanie USB (drukarka etykiet) w LXC to dodatkowe pole minowe.

**Dlaczego wycofany.** Oba argumenty okazały się słabe — szczegóły w ADR-012. Zapis zostaje, żeby było widać, co i na jakiej podstawie zostało zmienione.

---

## ADR-009 — PWA wymaga HTTPS, więc idzie przez NPM

**Data:** 2026-08-14 · **Status:** Przyjęty

**Decyzja.** PWA wystawiona przez NGINX Proxy Manager (`192.0.2.4`) z certyfikatem. Dostęp ograniczony do LAN.

**Uzasadnienie.** Przeglądarkowe `getUserMedia()` — aparat i skaner QR — działa **wyłącznie w bezpiecznym kontekście**: HTTPS albo `localhost`. Po gołym `http://192.0.2.65` intake fotograficzny fizycznie nie zadziała. Tego nie da się obejść flagą ani konfiguracją serwera.

**Konsekwencje.** Reverse proxy jest wymaganiem funkcjonalnym, nie wygodą. Wchodzi do zakresu M0.

**Potwierdzone na sprzęcie 2026-08-14 (issue #5).** Skaner Part-DB pod `https://partdb.example.com/pl/scan` uruchamia podgląd z aparatu na **Google Pixel 10 Pro XL**. Założenie ADR-009 przestało być założeniem.

Przy okazji ustalone, bo upraszcza kolejne testy i sam intake:

- **strona skanera działa bez logowania** — anonimowy użytkownik dostaje pełny `reader-box`, więc test kamery nie wymaga wpisywania hasła na telefonie;
- serwer nie wysyła `Permissions-Policy` ani `Feature-Policy`, które blokowałyby kamerę;
- CSP Part-DB (`default-src 'self'`, `script-src 'self' 'wasm-unsafe-eval'`) nie przeszkadza: dekoder zxing jest serwowany **lokalnie** z `/build/assets/`, a nie z CDN, mimo że biblioteka ma w kodzie zapasową ścieżkę do jsdelivr. Gdyby kiedyś z niej skorzystała, CSP by ją zablokował — warto o tym pamiętać przy aktualizacji obrazu.

**~~OTWARTE (O-2b)~~ — zamknięte 2026-08-14: `warsztat.example.com`.** Host w NPM (id 100) kieruje na `192.0.2.63:8091`, certyfikat Let's Encrypt ważny do 12.11.2026, `ssl_forced`, HTTP/2, `client_max_body_size 25m` pod wysyłkę zdjęć z telefonu.

Nazwa wybrana świadomie inna niż `partdb.` — pod tamtym adresem siedzi panel administracyjny magazynu, a `warsztat.` ma być tym, co wpisuje się na telefonie w warsztacie. Jedno spojrzenie na adres ma wystarczyć, żeby wiedzieć, gdzie się jest.

---

## ADR-010 — Etykiety: start na papierze A4

**Data:** 2026-08-14 · **Status:** Przyjęty

**Decyzja.** Pierwszy miesiąc: arkusze QR na zwykłej drukarce A4, naklejane taśmą. Zakup drukarki etykiet dopiero po potwierdzeniu, że skanowanie weszło w nawyk.

**Uzasadnienie.** Kupienie sprzętu przed sprawdzeniem, czy w ogóle będziesz skanował, to klasyczny zakup, który potem leży w kartonie — czyli dokładnie ten problem, który ten projekt zwalcza.

**Konsekwencje — po ADR-015 nie piszemy generatora.** Part-DB ma wbudowany system etykiet (`LabelProfile`, `BarcodeType`) obsługujący **`PART`, `PART_LOT` i `STORELOCATION`**, z kodami QR. Zadanie sprowadza się do **skonfigurowania profilu** pod arkusz A4, a nie napisania generatora PDF od zera.

Wybór drukarki nadal w M5, po zebraniu doświadczeń. Rekomendacje i pułapki w [`07-sprzet.md`](07-sprzet.md).

---

## ADR-011 — Gałęzie: `develop` robocza, `main` wydaniowa

**Data:** 2026-08-14 · **Status:** Przyjęty

**Decyzja.** Praca na `develop` i gałęziach zadaniowych. `main` dostaje wyłącznie merge z `develop`. Commit bezpośrednio na `main` nie występuje.

**Uzasadnienie.** Globalna zasada środowiska użytkownika. Przy jednoosobowym projekcie to lekka ceremonia, ale chroni przed wypchnięciem połowicznego stanu.

**Konsekwencje.** Pierwszy commit powstał na `develop`, a `main` został z niego utworzony po stronie GitHuba — dzięki temu żadna operacja nie zapisała bezpośrednio na `main`.

---

## ADR-012 — Host to kontener LXC `binner` na `192.0.2.63`

**Data:** 2026-08-14 · **Status:** Przyjęty · **Zastępuje ADR-008**

**Kontekst.** ADR-008 wymagał maszyny wirtualnej. Postawiona maszyna okazała się **uprzywilejowanym kontenerem LXC** o parametrach dokładnie zgodnych z resztą specyfikacji.

**Decyzja.** Zostajemy przy LXC. Adres `192.0.2.63`, nazwa hosta `binner`. Zamyka to pytanie otwarte O-1.

| Parametr | Wartość — zweryfikowana na maszynie |
|---|---|
| Typ | LXC, uprzywilejowany (`systemd-detect-virt` → `lxc`, `uid_map` `0 0 4294967295`) |
| System | Debian 13 (trixie), kernel 6.8.12-16-pve |
| vCPU / RAM / dysk | 2 / 4 GB / 32 GB (476 MB zajęte) |
| Sieć | `192.0.2.63/24`, brama `192.0.2.1` |
| Docker | 29.7.2, Compose v5.4.0, z oficjalnego repo (`trixie` jest wspierany) |
| Dostęp | `claude` uid 1000, klucz SSH z `192.0.2.19`, sudo NOPASSWD, grupa `docker` |

**Uzasadnienie.** Oba argumenty z ADR-008 nie wytrzymały zderzenia z faktami:

1. **„Docker w LXC się gryzie".** Nie gryzie się. Zweryfikowane praktycznie, nie teoretycznie: `hello-world`, kontener długożyjący, mapowanie portu (HTTP 200) i wolumen nazwany — wszystko działa. Nesting jest już włączony.
2. **„Przepuszczanie USB do LXC to pole minowe".** Argument nieaktualny, bo w `07-sprzet.md` i tak wybraliśmy drukarkę **sieciową** właśnie po to, by USB ominąć. Sam siebie unieważnił.

Do tego LXC startuje szybciej, zużywa mniej pamięci i łatwiej go backupować. Przebudowa na VM byłaby kosztem bez korzyści.

**Konsekwencje.**
- W logach `dockerd` pojawiają się dwa nieszkodliwe ostrzeżenia: `failed check for fsverity support` (LXC nie wystawia tego ioctl) oraz próba usunięcia nieistniejących tabel nftables przy starcie. Nie wpływają na działanie — odnotowane, żeby nikt ich potem nie diagnozował od zera.
- Kontener jest **uprzywilejowany**, więc izolacja od hosta Proxmox jest słabsza niż przy VM. Przy zamknięciu w LAN i braku ekspozycji do internetu (`08-infrastruktura.md`) uznajemy to za akceptowalne. Gdyby system kiedykolwiek miał być wystawiony szerzej, ta decyzja wraca na stół.
- `hostname -f` zwraca `binner.google.com`, bo brak domeny wyszukiwania, a resolver to 8.8.8.8. Kosmetyka, ale przy konfiguracji certyfikatów łatwo się na tym potknąć.

---

## ADR-013 — Lookup u dostawców przenosimy do `bom-agent`

**Data:** 2026-08-14 · **Status:** ~~Wycofany~~ — unieważniony przez **ADR-015**

> **Dlaczego wycofany.** Cała ta decyzja opierała się na jednym założeniu: *„upstream jest uśpiony, więc integracje z dostawcami zgniją i awaria będzie cicha"*. Przy Part-DB założenie nie zachodzi — upstream jest żywy (commit dzień przed decyzją), a providery są w rdzeniu i biją **naszymi kluczami** wprost w API dystrybutorów, więc nie ma zależności od cudzej usługi hostowanej. Pisanie własnego modułu `suppliers/` byłoby dublowaniem 12 gotowych, utrzymywanych providerów. Zamyka to issue #54.
>
> Poniższy zapis zostaje jako historia rozumowania.

**Kontekst.** Przegląd stanu upstreamu Binnera na 2026-08-14 (dane, nie wrażenia):

| Sygnał | Stan |
|---|---|
| Ostatni commit | 2026-04-10 — 4 miesiące |
| Ostatnie wydanie | v2.6.25, 2026-03-22 — blisko 5 miesięcy |
| Obraz na Docker Hub | 2026-03-22 |
| Aktywność maintainera na GitHubie | **zero publicznych zdarzeń przez ~90 dni** |
| Zgłoszenia bez odpowiedzi | #523 i #524 z 2026-08-14, #519 z 2026-05-17 |
| PR od społeczności | #522 z 2026-08-04, nieprzejrzany |
| PR-y dependabota (npm, tar, axios) | otwarte od lutego 2026 |
| Bus factor | **1** — `replaysMike` 868 commitów, drugi kontrybutor 11 |
| Repo archiwalne? | Nie |

Projekt jest **uśpiony, nie martwy**. Ma na to precedens: od sierpnia do grudnia 2025 powstało 8 commitów przez pięć miesięcy, po czym w styczniu wrócił i dowiózł 116 commitów w kwartał. Obecna cisza mieści się w historycznym wzorcu — ale planów na niej budować nie można.

**Decyzja.** Odpytywanie API dostawców (TME, DigiKey, Mouser, LCSC) implementujemy w `bom-agent`, w module `suppliers/`. Nie korzystamy z integracji wbudowanych w Binnera. Binner zostaje **czystym magazynem**.

**Uzasadnienie.**

1. **To jest ta część, która zgnije najszybciej.** W marcu 2026 upstream miał commit *„Fixes an issue with Digikey responses no longer adhering to their own [spec]"*. Dostawcy zmieniają API i ktoś musi za tym nadążać. Przy uśpionym maintainerze lookup przestanie działać **po cichu** — dostaniesz puste wyniki, nie komunikat o awarii. A to fundament M2.
2. **Koszt napisania jest niski.** REST do TME i DigiKey to kilkaset linii. Nieproporcjonalnie mało wobec ryzyka.
3. **Magazyn nie gnije.** Schemat części, lokalizacji i stanów jest stabilny — Binner może stać uśpiony latami i nadal poprawnie przechowywać dane. Ryzyko jest skupione w integracjach zewnętrznych, więc to je izolujemy.

**Konsekwencje.**
- Klucze API dostawców trafiają do `.env` `bom-agent`, nie do ustawień Binnera.
- Issue #27 („Lookup u dostawcy przez Binnera") traci sens i zostaje zastąpione.
- Rośnie nasz zakres kodu, ale maleje zależność od cudzego tempa prac.
- Architektura satelitarna (ADR-002) już nas zabezpiecza od strony magazynu: `binner_client.py` jest jedynym punktem styku, więc wymiana backendu to jeden plik.

**Czego ta decyzja NIE zmienia.** Nie uciekamy z Binnera. Uśpiony upstream to argument **przeciw** forkowi, nie za nim — fork oznaczałby przejęcie utrzymania ~900 commitów C# i React. Decyzja o ewentualnej zmianie backendu pozostaje tania także za pół roku, gdy będziemy wiedzieć więcej.

---

## ADR-014 — Polityka wobec upstreamu Binnera

**Data:** 2026-08-14 · **Status:** ~~Wycofany~~ — bezprzedmiotowy po **ADR-015**

> **Dlaczego wycofany.** Dotyczył wyłącznie Binnera, którego już nie używamy. Pytanie „czy przejmować utrzymanie" nie stoi, bo upstream Part-DB jest aktywny.
>
> **Co z niego zostaje w mocy** — ogólna zasada, przeniesiona do ADR-015: poprawki na własny użytek trzymamy w `patches/` i nie uruchamiają one żadnych obowiązków licencyjnych, bo obowiązki zaczynają się dopiero przy dystrybucji. Ostrzeżenie też zostaje aktualne: przejęcie utrzymania cudzego projektu to praca, nie gest, a celem tego projektu jest budowanie układów, nie pisanie oprogramowania magazynowego.
>
> Zamyka issue #55 i pytanie otwarte O-7.

**Kontekst.** Pytanie użytkownika: czy gdy nasz system już zadziała, możemy zająć się zgłoszeniami w oryginalnym repo i wydawać wydania.

**Rozdzielenie pojęć.** To są trzy różne rzeczy o bardzo różnym koszcie:

| Poziom | Co oznacza | Czego wymaga | Koszt |
|---|---|---|---|
| **A. Zgłaszanie i PR-y** | otwieramy issues, wysyłamy poprawki | nic — repo jest publiczne | niski |
| **B. Współmaintainer** | scalanie PR-ów, wydawanie wersji w `replaysMike/Binner` | **zgoda właściciela**, nadanie uprawnień zapisu | zależny od cudzej decyzji |
| **C. Twardy fork** | własna dystrybucja pod inną nazwą | tylko GPL-3.0 | wysoki i trwały |

**Czego nie da się obejść.** Wydawanie wersji w cudzym repozytorium (poziom B) wymaga uprawnień zapisu od `replaysMike`. Nie ma technicznej drogi na skróty. Jeśli nie odpowie, poziom B jest niedostępny — kropka.

**GPL-3.0 — co wolno.**
- Modyfikować na własny użytek: **wolno bez żadnych obowiązków.** Obowiązki GPL uruchamia dopiero *dystrybucja*, a nie używanie u siebie. Nasz katalog `patches/` (ADR-002) mieści się tutaj w całości.
- Forkować i redystrybuować: wolno, pod warunkiem zachowania GPL-3.0, udostępnienia źródeł, zachowania not o prawach autorskich i **oznaczenia wprowadzonych zmian**.
- Zmienić licencję na zamkniętą: **nie wolno.**

**Dwie pułapki, o których łatwo zapomnieć.**
1. **Nazwa i marka.** Licencja na kod nie daje praw do nazwy „Binner" ani logo. Publiczny fork musi nazywać się inaczej.
2. **Część komercyjna.** Ostatnie commity upstreamu mówią o `licensing service`, `licensed provider` i synchronizacji z Binner.io, a wersja darmowa ma limit 3 użytkowników. Projekt ma więc płatną warstwę. Przed jakąkolwiek redystrybucją trzeba sprawdzić, które komponenty są faktycznie na GPL, a które nie — inaczej fork wchodzi w spór licencyjny.

**Rekomendowane etapowanie.**

1. **Teraz do M4:** nie dotykamy upstreamu. Poprawki, jeśli będą, trzymamy w `patches/` na własny użytek. Zero obowiązków prawnych, zero rozproszenia.
2. **Po M4, jeśli uzbierają się realne poprawki:** wysyłamy je jako PR-y (poziom A). Tanie, a przy okazji **testuje, czy maintainer żyje** — to najlepszy dostępny sygnał.
3. **Jeśli odpowie:** pytamy o uprawnienia współmaintainera (poziom B). Wtedy nowy ADR.
4. **Jeśli nadal cisza, a zależność zacznie boleć:** wybór między twardym forkiem a wymianą backendu. Wtedy trzeba policzyć uczciwie — patrz niżej.

**Ostrzeżenie, które musi tu paść.** Przejęcie utrzymania Binnera to **praca, nie hobbystyczny gest**: ~900 commitów w C#/.NET i React, obce technologie względem naszego stacku, do tego cudzy dług techniczny i cudzy użytkownicy z oczekiwaniami. Celem tego projektu jest, żebyś **budował układy elektroniczne**, a nie utrzymywał oprogramowanie magazynowe dla obcych ludzi. Jeśli kiedykolwiek staniemy przed wyborem „utrzymywać fork" kontra „wymienić backend za `binner_client.py`" — drugie będzie prawie na pewno tańsze.

**OTWARTE (O-7):** decyzja zapada po M4, na podstawie tego, ile realnych poprawek uzbieramy i czy maintainer wróci.

---

## ADR-015 — Part-DB jako warstwa magazynowa

**Data:** 2026-08-14 · **Status:** Przyjęty · **Zastępuje ADR-001, unieważnia ADR-013 i ADR-014** · **Zastąpiony przez ADR-029 od przełączenia silnika (etap 3 planu)**

**Kontekst.** Trzeci i ostatni wybór backendu. Dwa poprzednie odpadły z konkretnych, sprawdzonych powodów:

| Kandydat | Dlaczego odpadł |
|---|---|
| **Binner** | upstream uśpiony od 2026-04-10, maintainer bez aktywności ~90 dni, brak tokenów API, auto-uzupełnianie przez **hostowaną** usługę Swarm poza repo |
| **InvenTree** | żywy i dobrze zrobiony, ale **kształt ERP**: strona części eksponuje flagi produkcyjne (`Testable`, `Trackable`, `Saleable`, `Virtual`) i przydziały do zamówień, a specyfikację elektroniczną chowa w zakładkach. Brak auto-uzupełniania w rdzeniu |

**Decyzja.** **Part-DB** (`jbtronics/part-db1`), obraz przypięty tagiem, SQLite.

**Uzasadnienie — zweryfikowane pomiarem, nie deklaracją.** Instancja postawiona i zasilona 21 częściami warsztatowymi plus 4 zaciągniętymi automatycznie:

| Sprawdzone | Wynik |
|---|---|
| Auto-uzupełnianie z LCSC | opis, producent, MPN, obudowa, kategoria, masa, **datasheet PDF**, zdjęcie, 5–12 parametrów — **bez klucza API** |
| Providery w rdzeniu | 12+, w tym **TME**, DigiKey, Mouser, LCSC, Farnell, Reichelt, Conrad, Pollin |
| Wbudowany serwer MCP | **21 narzędzi**, streamable HTTP, autoryzacja tokenem — potwierdzone end-to-end |
| Parsery kodów dostawców | `EIGP114` (czyli ANSI MH10.8.2 — DigiKey/Mouser), `TME`, `LCSC`, `GTIN` |
| Skaner z kamery w UI web | `@part-db/html5-qrcode` + `barcode-detector` |
| Etykiety z QR | dla `PART`, `PART_LOT` i **`STORELOCATION`** |
| Projekty | `Project`, `ProjectBOMEntry`, `ProjectBuildHelper` — BOM i budowanie ze stanu |
| Tokeny API | `ApiToken` z poziomami + OAuth2 |
| Zużycie RAM | **345 MB** (InvenTree: 5 kontenerów, ok. 1 GB) |

**Konsekwencje — zakres naszego kodu mocno maleje.** Rzeczy, które planowaliśmy pisać, a które Part-DB ma w rdzeniu: lookup u dostawców, parser kodów kreskowych, skaner z kamery, generator etykiet QR, projekty z BOM, zamienniki (`PartAssociation`), odczytowe narzędzia MCP.

Zostaje nam dokładnie to, czego Part-DB nie robi — patrz **ADR-016**.

**Ryzyko, którego nie zamiatamy.** **Bus factor 1**: `jbtronics` ma 4978 commitów, następny kontrybutor 43. Ta sama liczba co u Binnera. Różni się **tryb awarii**, nie liczba:

- Binner: maintainer **już** zniknął, a kluczowa funkcja żyła na jego serwerach — nie do odzyskania.
- Part-DB: aktywny (commit dzień przed decyzją, wydanie 4 dni wcześniej), a providery działają na **naszych** kluczach. Jego zniknięcie zatrzymuje rozwój, ale nie psuje działania.

Zabezpieczenie pozostaje architektoniczne: ADR-002 (nie forkujemy) plus jeden moduł styku `partdb_client.py`, więc wymiana backendu to jeden plik, nie przepisanie projektu.

**Licencja.** AGPL-3.0. Użytek własny i modyfikacje u siebie nie rodzą żadnych obowiązków — te zaczynają się przy dystrybucji. Nie modyfikujemy kodu, więc temat jest zamknięty. Ewentualne poprawki awaryjne trafiają do `patches/`.

---

## ADR-016 — Podział MCP: wbudowany do odczytu, `bom-agent` do zapisu i wnioskowania

**Data:** 2026-08-14 · **Status:** Przyjęty

> **Zmienione przez ADR-024 (2026-11-12):** od Part-DB 2.16 wbudowany MCP zapisuje, agent ma token `EDIT`.

**Kontekst.** Part-DB ma własny serwer MCP, ale jest **wyłącznie do odczytu** (przełącznik `MCP_READ_ONLY`, domyślnie włączony) i wystawia surowe zasoby, nie odpowiedzi na pytania.

**Decyzja.** Dwa serwery MCP, z jasnym podziałem:

| | Wbudowany MCP Part-DB | `bom-agent` (nasz) |
|---|---|---|
| Rola | odczyt danych, wyszukiwanie u dostawców | zapis, intake, wnioskowanie |
| Narzędzia | `search_parts`, `get_part_details`, `list_storage_locations`, `search_info_providers`, `list_projects`… (21) | `inventory_digest`, `check_bom`, `find_substitute`, `intake_pending`, `intake_commit`, `consume`, `undo_last` |
| Transport | streamable HTTP, `/mcp` | stdio + HTTP |

**Uzasadnienie.**
1. **Nie dublujemy odczytu.** `search_parts` i `get_part_details` już są i są utrzymywane. Pisanie własnych byłoby pracą bez wartości.
2. **Zapis musi być nasz.** Wbudowany MCP nie zapisuje z założenia, a intake, korekty stanu i zużycie to operacje zapisu.
3. **Wnioskowanie to nie CRUD.** `check_bom` („mam / brakuje / zamiennik") i `find_substitute` to pytania, na które odpowiada się łącząc dane z wiedzą o elektronice. Żaden generyczny wrapper na REST tego nie da.
4. **`inventory_digest` to zwięzły zrzut całego magazynu** w kilku kB, budowany pod jedno zadanie: żebym na starcie sesji projektowej znał stan bez dwudziestu zapytań.

**Konsekwencje.** Klient MCP konfiguruje **oba** serwery. Zakres `bom-agent` spada z ~1,5 tys. linii do szacunkowo 600–900. Pytanie, czy warto scalić oba w jeden serwer pośredniczący, zostaje otwarte jako **O-8** — rozstrzygnięcie dopiero po realnym użyciu, nie z góry.

---

## ADR-017 — Rejestracja przed przypisaniem: część może istnieć bez pojemnika

**Data:** 2026-08-14 · **Status:** Przyjęty · **Zmienia „zasadę zero" z [`06-intake.md`](06-intake.md)**

**Kontekst.** `06-intake.md` otwierał się regułą: *„Nie wprowadzasz kartonu do bazy. Wprowadzasz pojemniki"* — najpierw sortowanie fizyczne, potem baza. Reguła zakłada, że w momencie sortowania **wiadomo już, jakie kategorie i pojemniki są potrzebne**.

Zderzenie z rzeczywistością (2026-08-14, słowa użytkownika): *„nie wiem, ile mam rzeczy i w jakich kategoriach, więc ciężko mi zbudować strukturę"*. Nie da się zaprojektować podziału na pudła dla zbioru, którego się nie zna — a żeby go poznać, trzeba go najpierw spisać.

**Decyzja.** Rozdzielamy dwa kroki, które dotąd były sklejone:

| Krok | Co się dzieje | Kiedy |
|---|---|---|
| **1. Rejestracja** | część trafia do Part-DB ze stanem, **bez lokalizacji** | od razu, przy intake'u |
| **2. Przypisanie** | część dostaje kategorię docelową i pojemnik, pojemnik dostaje etykietę | później, gdy widać całość zbioru |

`PartLot.storage_location` jest w Part-DB **polem opcjonalnym** (`PartLot-Write.required = ["part"]` — sprawdzone w wyeksportowanym schemacie API). „Mam, ale jeszcze nie wiem gdzie" jest więc pełnoprawnym stanem, a nie brakiem danych do obejścia.

**Uzasadnienie.**

1. **Taksonomia wyłania się ze zbioru, nie odwrotnie.** Podział wymyślony przed spisem będzie zły — albo za drobny, albo z kategoriami na trzy sztuki. Po spisie widać, czego jest dużo i co faktycznie warto rozdzielić.
2. **Sortowanie idzie za bazą, nie przed nią.** Zamierzony przebieg: *biorę rzecz z pudła → baza mówi, do której kuwety trafia → wkładam i naklejam etykietę*. To odwrotność pierwotnej reguły i jedyna kolejność, w której etykiety mogą powstać wcześniej niż fizyczny bałagan zostanie ruszony.
3. **Alternatywa byłaby kłamstwem w danych.** Wymuszanie lokalizacji przy zapisie kończyłoby się pojemnikiem „różne" albo wpisaniem pierwszego z brzegu — czyli częścią „leżącą" tam, gdzie jej nie ma. Nieznana lokalizacja zapisana wprost jest uczciwsza i **da się po niej filtrować**.

**Konsekwencje.**

- `intake_commit()` przyjmuje pustą lokalizację. Nieznany kod nadal jest błędem — pusty to co innego niż zmyślony.
- `inventory_digest()` ma sekcję **„MAM, ALE BEZ PRZYPISANIA (leży luzem — do rozłożenia)"**. To jest lista robocza na sesję sortowania i miara postępu: system jest „ułożony", gdy sekcja jest pusta.
- Wpis katalogowy (`partLots == []`) pozostaje trzecim, osobnym stanem. Trzy odpowiedzi na pytanie „czy mam": *mam i wiem gdzie*, *mam, nie wiem gdzie*, *znam, ale nie mam*.
- **O-5 przestaje blokować intake.** Taksonomia lokalizacji nie musi istnieć, żeby zacząć spisywać; rozstrzygnie się w trakcie, na realnym zbiorze.
- Dochodzi narzędzie przypisujące lokalizację istniejącym stanom — **`assign_location()`, zrobione** (#62). Rusza wyłącznie stany bez pojemnika; przeprowadzka rzeczy już położonej to osobna operacja (#38).

**Czego ta decyzja NIE zmienia.** Sortowanie fizyczne nadal poprzedza *fotografowanie kuwety* — zdjęcie rozłożonej zawartości pojemnika to wciąż najszybsza ścieżka, gdy pojemniki już są. ADR-017 dotyczy okresu, w którym ich jeszcze nie ma.

---

## ADR-018 — Allegro API: sprawdzone i odrzucone jako źródło danych

**Data:** 2026-08-15 · **Status:** Przyjęty

**Kontekst.** Duża część modułów w tym warsztacie pochodzi z Allegro, a strona oferty odpowiada **403** na automatyczny odczyt (#68). Allegro ma jednak publiczne REST API, więc pytanie brzmiało: czy da się nim czytać aukcje.

**Sprawdzone na żywej aplikacji** (`PartsDB`, uprawnienie `allegro:api:sale:offers:read`), oboma rodzajami tokenu:

| Zasób | Token aplikacji | Token użytkownika |
|---|---|---|
| `/sale/categories` | **200 OK** | 200 OK |
| `/offers/listing` — wyszukiwanie ofert | **403 `VerificationRequired`** | **403 `VerificationRequired`** |
| `/sale/product-offers/{id}` — cudza oferta | 401 | **403 `OfferAccessDeniedException`** |
| `/sale/offers` — własne oferty | 403 | 200 (pusto — użytkownik nie sprzedaje) |
| `/me` | 403 | 403 (wymaga `profile:read`) |

Trzy wnioski, każdy zamyka jedną drogę:

1. **Wyszukiwarka ofert jest za weryfikacją aplikacji przez Allegro.** Komunikat mówi wprost: *„Access is possible only for verified applications"*. To bariera regulaminowa dla programu partnerskiego, nie kwestia uprawnień w formularzu — token użytkownika nic tu nie zmienia.
2. **Szczegóły oferty czyta tylko jej sprzedawca.** Cudza oferta to `OfferAccessDeniedException`, mimo poprawnego tokenu użytkownika i właściwego uprawnienia. Sprawdzone na dwóch realnych ofertach.
3. **Historia zakupów kupującego nie istnieje w API.** Sekcja zamówień jest po stronie sprzedawcy.

**Decyzja.** Nie integrujemy się z API Allegro. Aplikacja `PartsDB` w panelu deweloperskim zostaje **bez zastosowania** — do usunięcia albo z sekretem wygenerowanym na nowo.

**Co zostaje dla rzeczy z Allegro.** Ścieżka z #65 i #68, w całości działająca: **udostępnij zdjęcie oferty do Warsztatu**, a link i cenę podaj raz w rozmowie — `record_source()` zapisze sklep, link, cenę i zdjęcie. Różnica wobec Botlandu jest jedna: nazwy i parametrów nie przeczytam ze strony, więc opieram się na tym, co widać na zdjęciu.

**Dlaczego to jest tu zapisane.** Żeby nikt nie powtarzał tej drogi. Rejestracja aplikacji, generowanie User-Agenta i autoryzacja urządzenia zajęły realny czas użytkownika, a odpowiedź brzmi „nie da się" — z powodu, którego nie widać w dokumentacji, tylko w odpowiedziach serwera.


## ADR-019 — MPN nie jest tożsamością modułu; sam zgodny MPN nie scala części

**Data:** 2026-08-15 · **Status:** Przyjęty · **Zastępuje regułę z 06-intake**

**Kontekst.** Deduplikacja intake'u (06-intake, ADR-004) uznawała za pewne trafienie **albo** zgodny numer katalogowy (MPN), **albo** zgodną znormalizowaną nazwę. Na realnym zbiorze to scaliło dwie różne rzeczy (#70): zdjęcie #43 (ładowarka TP4056 **z zabezpieczeniem DW01A**) utworzyło `parts/126`, a zdjęcie #42 (mini ładowarka FC-75, **sam TP4056**) nie utworzyło własnej części — dopisało się jako drugi stan do `parts/126`, bo w obu wpisano `mpn: TP4056`. Baza pokazała „2 szt. ładowarki z zabezpieczeniem", a w rzeczywistości są to dwie różne rzeczy po jednej sztuce. Przy projektowaniu układu to pomyłka kosztowna: wersja bez zabezpieczenia na ogniwie bez BMS rozładuje je poniżej progu.

**Przyczyna.** MPN identyfikuje **układ scalony**, nie **moduł**. Dziesiątki różnych płytek dzielą jeden MPN: `TP4056`, `MAX7219`, `LM2596`, `HW-xxx`. To samo w rodzinie ESP: płytka z ESP8266 to nie `ESP8266EX`. Datasheet chipu jest wart podpięcia do modułu (korzysta z niego `enrich_part()`), ale nie może być kluczem tożsamości.

**Decyzja.** Tożsamością części jest jej **znormalizowana nazwa**, nie MPN.

- Zgodna znormalizowana nazwa → pewne trafienie, dokładamy stan (bez zmian).
- Sam zgodny MPN przy **rozbieżnej** nazwie → **nie scala po cichu**. Część trafia do „podobnych, do rozstrzygnięcia": plan pokazuje ją jako kandydata, a `intake_commit(confirm=true)` odmawia, dopóki człowiek nie poda `merge_into=<IRI>` (to ta sama rzecz) albo `force_new=true` (inna). Mechanizm rozstrzygania z 06-intake już istniał — zmienia się tylko to, że MPN-owy zbieg trafia teraz do tej ścieżki, zamiast decydować sam.
- Zgodny MPN pozostaje **silnym sygnałem podobieństwa** (obok wspólnego członu nazwy), więc dwie różne płytki z tym samym chipem nadal się zauważą i zapytają — nie przejdą jako dwie nieznane części.

To jest punkt 2 z #70 („plan pyta, zamiast decydować") — minimalna poprawka, która sama zdejmuje ryzyko. Punkt 1 (scalanie po MPN tylko przy zgodnej kategorii) i punkt 3 (osobne pole na „MPN układu na płytce") zostają jako możliwe rozszerzenia, nieblokujące.

**Konsekwencja.** Więcej pozycji trafi „do rozstrzygnięcia" — dwa intake'y tej samej części z różnie zapisaną nazwą, ale tym samym MPN, teraz zapytają zamiast scalić. To świadomy kompromis: fałszywe scalenie dwóch różnych rzeczy jest droższe niż jedno pytanie. `check_bom` liczy na to, że jeden rekord = jedna rzecz.

**Poza zakresem (#70, obserwacja poboczna).** Wyścig przy równoległych planach — sześć `intake_commit()` czytało listę części sprzed zapisu, więc plan pozycji #42 pokazał „utworzy część", a wykonanie dopisało stan do części powstałej w międzyczasie. Powtórna weryfikacja dedupu przy `confirm=true` to osobne zadanie; ten ADR dotyczy samej reguły tożsamości.


## ADR-020 — Wycinek zdjęcia to adres, nie plik; jedna płytka = jeden obraz

**Data:** 2026-08-20 · **Status:** Przyjęty · **Uzupełnia ADR-005, #64, #66**

**Kontekst.** Zdjęcia z intake'u dzielą się na dwa rodzaje i do #72 system znał tylko jeden. #66 obsłużył **kilka ujęć jednej rzeczy** (moduł z wierzchu, od spodu, z bliska na sitodruk) — to jedna pozycja i jedna część. Realny materiał przyniósł sytuację odwrotną: **jedno ujęcie kilku różnych rzeczy**, bo tak się fotografuje wysypaną na blat paczkę. Osiem modułów na blacie to osiem części w magazynie, a każda dostawała ten sam kadr jako miniaturę. Lista części w Part-DB pokazywała wtedy osiem identycznych obrazów blatu i przestawała pełnić swoją jedyną funkcję: rozpoznanie sztuki wzrokiem, bez otwierania rekordu.

**Decyzja.** Część może dostać **wycinek** kadru, opisany czterema liczbami: `intake_commit(parts=[{…, "crop": [x, y, w, h], "shot": 1}])`.

- **Współrzędne w ułamkach krawędzi (0–1), nie w pikselach.** Agent widzi kadr zmniejszony do 1568 px i nie zna wymiaru oryginału; ułamek jest ten sam w obu rozdzielczościach. Procenty (`[10, 20, 30, 40]`) rozpoznajemy same — ułamek nie może mieć składowej większej od 1, więc te dwa zapisy są rozróżnialne bez pytania.
- **Liczone po obrocie z EXIF**, czyli w orientacji, w której agent zdjęcie widział. Wycinanie przed obrotem zamieniłoby `x` z `y` i podpięło do części zdjęcie sąsiedniego modułu.
- **Wycinek nie jest plikiem.** To query w adresie załącznika: `…/api/intake/{id}/photo?crop=x,y,w,h`. Serwer odtwarza fragment z oryginału na żądanie.
- **Część z wycinkiem dostaje tylko wycinek.** Doklejenie obok niego całego kadru wyglądałoby na hojność, a odebrałoby miniaturze sens — wracamy do ośmiu identycznych zdjęć blatu.
- **Wycinek robimy z oryginału, nie ze zmniejszonej kopii.** Ćwiartka kadru 4080 px to nadal 1000 px szczegółu, więc to samo narzędzie służy do **doczytania nadruku**: `AMS1117-3.3` nieczytelne w całym kadrze bywa czytelne w wycinku. Stąd `intake_zoom()` — ósme narzędzie serwera, obraz dla agenta, nic nie zapisuje.

**Dlaczego nie zapisujemy wycinków jako plików.** Rozważane i odrzucone. Materializacja daje osiem plików na każdą paczkę, drugie miejsce do backupu, drugie do skasowania przy usuwaniu pozycji i osierocone pliki przy każdej poprawce ramki. Cztery liczby w adresie nie mają żadnego z tych kosztów: zła ramka poprawia się podmianą adresu załącznika, oryginał zostaje jedynym plikiem na dysku i w kopii zapasowej, a usunięcie pozycji nadal usuwa dokładnie jedno zdjęcie. Koszt: fragment przelicza się przy każdym żądaniu — dlatego adres jest niezmienny i cacheowalny (`Cache-Control: max-age=86400`), a to samo `?crop=` zawsze daje ten sam obraz.

**Warunek techniczny.** `?crop=` nie zmienia **ścieżki** adresu, tylko dokłada query. Part-DB rozpoznaje załącznik jako obraz po ścieżce; obecny `…/photo` (bez rozszerzenia) już działa jako miniatura na v2.15, więc query tego nie psuje.

**Konsekwencja.** Wycinek dostaje **tylko nowa część** — zdjęcie dokładamy przy pierwszym zapisie (#64). Wskazanie `crop` przy części, która już jest w bazie, wraca jako `UWAGI:`, a nie po cichu przepada. Utrata oryginału (usunięta pozycja kolejki) zabiera i wycinki; to samo ryzyko, które cały mechanizm z #64 ma od początku, bo Part-DB trzyma odnośnik, nie kopię.


## ADR-021 — Rozpoznanie oddzielone od zapisu: etap propozycji

**Data:** 2026-08-20 · **Status:** Przyjęty · **Uzupełnia ADR-005, ADR-017, #64, #72**

**Kontekst.** Do #73 rozpoznanie i zapis były jedną operacją: `intake_commit(confirm=true)` tworzył części w Part-DB od razu, a akceptacja człowieka odbywała się **w rozmowie z agentem**. Po pierwszym realnym intake'u (31 pozycji, 206 części) widać dwa skutki tego sklejenia:

* **Nic nie da się zatwierdzić z telefonu.** Rola użytkownika miała kończyć się na zdjęciu (05-mcp-tools), ale akceptacja planu wymaga siedzenia przy komputerze i czytania tekstowego planu — czyli dokładnie tego, czego PWA miała oszczędzić.
* **Nic nie może rozpoznać się bez nadzoru.** Skoro rozpoznanie od razu pisze do magazynu, każde uruchomienie bez człowieka jest ryzykiem. Zatwierdzenie „na ślepo" 130 rezystorów albo błędnie scalonego modułu kosztuje ręczne sprzątanie w UI Part-DB, bo agent nie ma narzędzi kasujących (05-mcp-tools).

**Decyzja.** Wprowadzamy **etap propozycji** między rozpoznaniem a zapisem:

```
zdjęcie → kolejka → [rozpoznanie] → PROPOZYCJE → [OK człowieka] → Part-DB
```

* **`intake_propose(item_id, parts)` zapisuje propozycje, nie części.** Wiersz w `intake_proposal` niesie to samo, co dziś `parts` w `intake_commit` (nazwa, ilość, kategoria, MPN, wycinek, `merge_into`/`force_new`) plus **werdykt deduplikacji z chwili rozpoznania** — żeby telefon mógł pokazać „utworzy część" albo „dołoży stan do *Ładowarka TP4056*" bez ponownego pytania Part-DB.
* **Zatwierdzenie wykonuje istniejący `IntakeCommitter`.** Zero drugiej ścieżki zapisu: kategorie, deduplikacja, wycinki i stany zachowują się identycznie, niezależnie od tego, czy zatwierdza agent w czacie, czy palec na telefonie.
* **Deduplikację rozstrzyga agent przy propozycji**, nie użytkownik przy zatwierdzaniu. Wybór między `merge_into=<IRI>` a `force_new` wymaga porównania dwóch rekordów w bazie — na ekranie telefonu to nie jest pytanie, na które da się odpowiedzieć uczciwie.
* **Pozycja kolejki nie dostaje nowego stanu.** Zostaje `pending`, dopóki propozycji nie zatwierdzono; „czeka" i „do zatwierdzenia" różnią się **istnieniem propozycji**, nie statusem. Nowy stan wymagałby przebudowy tabeli (`CHECK` w SQLite jest niemodyfikowalny) na żywej bazie z 91 zatwierdzonymi pozycjami — koszt bez zysku.
* **Rozpoznanie automatyczne obejmuje wyłącznie pozycje oznaczone przez człowieka** (`recognize_requested_at`, przycisk „Rozpoznaj" w PWA). Nie przemielamy kolejki: zdjęcie nieoznaczone bywa niekompletne, bo użytkownik zamierza dołożyć ujęcie spodu (#66), a rozpoznanie kosztuje tokeny.

**Kto rozpoznaje.** ADR-005 zostaje bez zmian — rozpoznaje agent, nie usługa wizyjna. Dochodzi druga droga uruchomienia: **zadanie cykliczne na `192.0.2.19` odpala sesję `claude -p`** (#75), która czyta wyłącznie pozycje oznaczone i pisze propozycje. Odrzucone: worker w `bom-agent` wołający Anthropic API — wymagałby klucza i płatności od zdjęcia, a przede wszystkim **drugiego miejsca, w którym żyją reguły rozpoznawania**; dziś siedzą w opisach narzędzi MCP i to jest jedyne miejsce, które agent na pewno czyta.

**Konsekwencja.** Propozycja nie rusza magazynu, więc rozpoznanie bez nadzoru przestaje być ryzykiem — najgorszy skutek to wiersz do odrzucenia jednym kliknięciem. Cena: dwa kroki tam, gdzie był jeden, i trzeci stan do ogarnięcia w PWA. Ścieżka „agent w czacie zatwierdza od razu" **zostaje** (`intake_commit`) — przy dwóch modułach droga przez propozycje byłaby ceremonią bez wartości.

**Czego to nie zmienia.** Zdjęcie nadal dostaje tylko **nowa** część (#64), wycinek nadal jest adresem, nie plikiem (ADR-020), a stan bez pojemnika nadal jest pełnoprawny (ADR-017).


## ADR-022 — Własny front „Warsztat” nad Part-DB

**Data:** 2026-11-03 · **Status:** Przyjęty · **Uzupełnia ADR-002, ADR-004, ADR-015, ADR-017**

**Kontekst.** Po intake'u magazyn ma 570 części, z czego 400+ ma własne zdjęcie, a żadna nie ma jeszcze pudełka. Codzienne pytanie przy regale brzmi „czy to mam, jak wygląda i gdzie leży". UI Part-DB odpowiada na nie tabelą z kilkunastoma kolumnami i drzewem kategorii w bocznym panelu: na telefonie trzymanym jedną ręką jest nieczytelne, a dla użytkownika z ADHD za gęste. Projekt ekranów powstał w Claude Design według `11-prompt-claude-design.md` (prototyp `Warsztat.dc.html`).

**Decyzja.** Pod `https://warsztat.example.com/` (w etapie 1 tymczasowo pod `/warsztat/`) stawiamy własny interfejs przeglądania magazynu: Szukaj, Przeglądaj (kategorie i pudełka), Listy robocze, karta części. Ekran „Dodaj" to istniejąca PWA intake'u.

* **Part-DB zostaje jedynym źródłem prawdy (ADR-004) i nie jest modyfikowany (ADR-002).** Front czyta i pisze wyłącznie przez API `bom-agent` (`/api/warsztat/*`), a to woła Part-DB tylko przez `partdb_client.py`. UI Part-DB zostaje panelem administracyjnym, nie znika.
* **Odczyt to jeden zwięzły zrzut, a szukanie odbywa się w przeglądarce.** `/api/warsztat/snapshot` oddaje wszystkie części w okrojonej postaci (nazwa, ilość, pudełka, miniatura, znaczniki), kategorie i drzewo pudełek. Przy 570 częściach to kilkadziesiąt kilobajtów, a szukanie w trakcie pisania bez pytania serwera o każdą literę jest natychmiastowe. Szczegóły części (opis, uwagi, załączniki, dane techniczne) przychodzą osobno, przy otwarciu karty. Wyszukiwarka REST Part-DB nie nadaje się do tego: porównuje fragmenty tekstu z jednym polem naraz i nie zna polskich znaków bez ogonków.
* **Ilość ma trzy postaci, wyprowadzone z `PartLot`:** `instock_unknown=false` → dokładna („×4"), `instock_unknown=true` z liczbą → przybliżona („~200", kubełki z ADR-007), `instock_unknown=true` bez liczby → „jest". Flaga „kończy się" to `needs_refill`. Nowego pola nie wprowadzamy.
* **Kod pudełka to skrót ścieżki lokalizacji** (`short_location`: „Karton A → Kuweta A3 → Przegroda 07" → `A/A3/07`). Kodu nie trzymamy osobno, więc nie ma dwóch prawd o nazwie pudełka.
* **Zdjęcia idą adresem, nie kopią.** Zdjęcia własne z intake'u mają w Part-DB adres naszej kolejki, więc front bierze je wprost. Pliki trzymane w Part-DB (`/media/…`) przechodzą przez wąskie przejście w `bom-agent`, ograniczone do ścieżek `/media/`, żeby telefon nie potrzebował tokenu Part-DB.
* **Zapisy z frontu robi człowiek, nie agent.** Przypisanie pudełka, zmiana ilości, „sprawdzone" i **założenie nowego pudełka** to czynności kogoś, kto stoi przy regale. ADR-017 („pojemników nie wymyślamy") dotyczy agenta i zostaje dla niego w mocy: agent nadal nie ma narzędzia, które tworzy lokalizację. Człowiek z pudełkiem w ręce niczego nie wymyśla.
* **Bez frameworka i bez budowania**, jak istniejąca PWA: HTML, CSS i JS w `pwa/warsztat/`. Środowisko prototypu Claude Design (`support.js`, React w przeglądarce) nie trafia do produkcji, bo służy tylko podglądowi.

**Etapy.** Zakres jest duży, więc wchodzi w kawałkach, a każdy działa samodzielnie:

1. Odczyt: zrzut, szukanie, karta części, przeglądanie kategorii i pudełek, liczniki list, motyw jasny i ciemny, układ dwukolumnowy na komputerze.
2. Zapis: przypisanie pudełka (arkusz), tryb sortowania listy „Bez pudła", zmiana ilości, „sprawdzone", nowe pudełko.
3. Zdjęcia i kody: zdjęcie pudełka i części z aparatu, przeglądarka zdjęć, skan QR etykiety.
4. Jedna aplikacja: Warsztat staje się stroną startową, a intake jego zakładką „Dodaj". **Zrobione 2026-11-03, przed etapem 2** (na prośbę użytkownika): `/` oddaje Warsztat, a intake żyje pod `/dodaj` z tym samym paskiem zakładek i wyglądem. Intake został osobną stroną, a nie został przepisany: ma poczekalnię offline, cel udostępniania i aparat z zoomem, sprawdzone na sprzęcie, a przepisanie ich pod nowy układ byłoby ryzykiem bez zysku dla użytkownika. Jego pliki zostają w korzeniu `pwa/`, bo service worker i manifest muszą leżeć w zasięgu `/`. Stary adres `/warsztat/` przekierowuje na `/`.

**Stan 2026-11-03 (projekt „Warsztat v2” z Claude Design, #77).** Etap 2 i ekran „Dodaj” zrobione:

* Karta części: każdy obszar osobnym blokiem z własnym arkuszem edycji (nazwa, opis, uwagi, kategoria z listy, dokumenty, dane techniczne, ilość, „−1 wziąłem”, „Sprawdzone”, zdjęcia, pudełka, usunięcie z przepisaniem nazwy). Zapisy w `bom_agent/warsztat_edit.py`, wszystkie przez `partdb_client`.
* Gdzie to leży w Part-DB: montaż (SMD/THT) i „datasheet nie dotyczy” to **tagi** części, obudowa to `footprint`, parametry wolnym tekstem to jeden parametr `Parametry`, zdjęcie z aparatu leży u nas (katalog zdjęć intake'u, objęty kopią) i jest w Part-DB adresem. Ilość części leżącej w kilku pudełkach naraz **nie jest** rozdzielana z jednej liczby — zapis odmawia.
* „Dodaj” jest zakładką Warsztatu: sekcje Do zatwierdzenia / Do dokończenia / Rozpoznaje agent / Gotowe dziś, arkusze „Ta rzecz”, „Opisz tekstem”, „Popraw propozycję”, aparat precyzyjny, ta sama poczekalnia offline (`outbox.js`). `/dodaj` przekierowuje na `/#dodaj`; stary ekran zostaje pod `/index.html`.
* **Świadome odstępstwo od projektu:** arkusz „Popraw propozycję” nie ma przełącznika „nowa część / dołóż do istniejącej”. Ten wybór należy do agenta (ADR-021) — na telefonie nie da się uczciwie porównać dwóch rekordów.
* **Jeszcze nie ma:** zdjęcia pudełka i skanu QR (etap 3) oraz godziny następnego przebiegu automatu („następne rozpoznanie około 15:00”) — serwer jej nie zna.

**Konsekwencja.** Mamy drugi interfejs do utrzymania obok UI Part-DB, ale nie drugą bazę: wszystko, co widać w Warsztacie, jest w Part-DB i odwrotnie. Zrzut jest cache'owany tak samo jak `list_parts` (`LIST_CACHE_TTL`), więc zmiana zrobiona w UI Part-DB pojawia się w Warsztacie z opóźnieniem do tego czasu; zapis z Warsztatu czyści cache od razu.


## ADR-023 — Pomiar testerem elementów dołączany do zdjęcia w intake'u

**Data:** 2026-11-12 · **Status:** Przyjęty, **urządzenie i format wyniku zastąpione przez ADR-026** (2026-11-14) — przepływ (pomiar przy zdjęciu, serwer pośredniczy, parametry w grupie „Pomiar testerem”, rysunek z danych) obowiązuje dalej · **Uzupełnia ADR-004, ADR-005, ADR-021**

**Kontekst.** W warsztacie stoi tester elementów (klon LCR-T4 z mostkiem ESP32, repozytorium `component-tester-esp32`) z API HTTP: wkładasz element do podstawki, `POST /measure` zwraca rodzaj, rozkład nóżek i parametry (np. „BJT PNP, 123=CBE, hFE 298”). Zdjęcie mówi „jaki to numer” (nadruk), pomiar mówi „jaki to rodzaj i która nóżka jest która”. Razem dają rozpoznanie pewniejsze niż każde z osobna, a parametry z pomiaru są wartością samą w sobie przy części w magazynie.

**Decyzja.**

* **Pomiar dołącza człowiek, przy zdjęciu w kolejce.** Na arkuszu „Ta rzecz” (Warsztat → Dodaj) przycisk „Zmierz testerem” otwiera okienko: sprawdza tester, mierzy, pokazuje wynik i pyta „Dołącz do tej rzeczy?”. Dopiero potwierdzenie zapisuje wynik w kolumnie `intake_item.measurement_json` (migracja v5). Części w Part-DB w tej chwili jeszcze nie ma — powstaje przy zatwierdzeniu propozycji (ADR-021).
* **Serwer pośredniczy.** Telefon nie pyta testera sam: Warsztat działa przez HTTPS, tester przez zwykłe HTTP w sieci domowej, więc przeglądarka zablokowałaby takie połączenie. `bom-agent` ma trasy `GET /api/tester/status` i `POST /api/tester/measure`, a adres testera bierze z `TESTER_URL` (pusty = funkcja wyłączona, okienko mówi „tester niedostępny”).
* **Drugi moduł HTTP: `tester_client.py`.** Reguła 4 z `02-architektura.md` dotyczy Part-DB i nadal obowiązuje — tester to inne urządzenie, więc dostaje własny, osobny klient. `test_layering.py` dopuszcza dokładnie te dwa moduły.
* **Agent widzi pomiar przy rozpoznaniu.** `intake_pending` dopisuje do pozycji linijkę „pomiar testerem: …”. Tester nie rozpoznaje układów scalonych („->|- 4”, FET z nóżkami „x” = scalak, nie tranzystor) — to jest napisane w opisie dla agenta.
* **Zatwierdzenie zapisuje pomiar jako parametry Part-DB** (ADR-004: metadane części w `Parameter`), w grupie „Pomiar testerem”, wartości tekstem dokładnie jak z testera („298 c”, „626mV”). Tylko gdy pozycja ma **jedną** propozycję (przy zdjęciu grupowym nie wiadomo, którego elementu dotyczy pomiar). Nowa część dostaje pomiar zawsze; **istniejąca — gdy nie ma jeszcze grupy „Pomiar testerem”** (poprawka 2026-11-12: pierwsza wersja zapisywała tylko przy nowej części, a 2N5088 scalony z istniejącą #521 został bez pomiaru i bez zdjęcia). Na tej samej zasadzie istniejąca część **bez zdjęcia** dostaje ujęcia z pozycji. Błąd zapisu parametrów nie cofa części.

* **Rysunek elementu z pomiaru** (uzupełnienie 2026-11-12): symbol z numerami nóżek, nazwami wyprowadzeń i parametrami z podpowiedziami. Rysuje go jeden moduł `schematic.py` (SVG), zawsze **z danych**, bez plików na dysku: okienko pomiaru — z linijek testera (`GET /api/schematic.svg?lines=…`), karta części w Warsztacie i załącznik w Part-DB — z parametrów grupy „Pomiar testerem” (`GET /api/warsztat/parts/{id}/schematic.svg`). Załącznik „Schemat z pomiaru testerem” w Part-DB jest odnośnikiem do tej trasy, więc zmiana parametru zmienia rysunek; w galerii zdjęć Warsztatu go nie pokazujemy, bo ma własny blok.

**Odrzucone.**
* *Zapis pomiaru od razu do Part-DB* — w chwili zdjęcia nie ma jeszcze części.
* *Telefon pyta tester bezpośrednio* — blokada HTTPS→HTTP w przeglądarce i tester wystawiony poza LAN.
* *Pomiar jako tekst w notatce* — agent musiałby go przepisywać, a parametry w Part-DB byłyby zgadywane z prozy.

**Konsekwencja.** Nowa zależność: urządzenie w LAN pod stałym adresem. Adres testera pochodzi z DHCP — bez rezerwacji na routerze może się zmienić i wtedy trzeba poprawić `TESTER_URL`. Funkcja jest opcjonalna: bez testera wszystko inne działa bez zmian.

## ADR-024 — Agent dostaje zapis przez wbudowany MCP Part-DB

**Data:** 2026-11-12 · **Status:** Przyjęty · **Zmienia:** ADR-016 (punkt 2)

**Kontekst.** ADR-016 zakładał, że wbudowany MCP Part-DB jest wyłącznie do odczytu. Od Part-DB 2.16 (u nas 2.20.5) serwer ma 45 narzędzi, w tym zapis: `create/update/delete_part`, `add_part_stock`, `withdraw_part_stock`, `stocktake_part_lot`, CRUD kategorii, lokalizacji, producentów, dostawców i footprintów oraz `search_info_providers` / `get_info_provider_part_details`. Token `claude-code-mcp` miał poziom `READ_ONLY`, więc agent widział tylko 21 narzędzi do odczytu (wyszukiwanie u dostawców wymaga prawa `info_providers.create_parts`, którego `READ_ONLY` nie daje).

**Decyzja.** Token `claude-code-mcp` (id 2) podniesiony do poziomu `EDIT` i przemianowany na `claude-code-mcp (edit)`. Sam sekret się nie zmienił, `.mcp.json` i `~/.bashrc` na `192.0.2.19` bez zmian. Po zmianie `tools/list` zwraca wszystkie 45 narzędzi. Kopia bazy sprzed zmiany: `/var/backups/bom/app.db.pre-mcp-edit-20261112-1158`.

**Podział po zmianie.**
- Part-DB MCP: odczyt, drobne korekty stanu (zużycie, dostawa, inwentaryzacja), poprawki pól części, wyszukiwanie w katalogach dostawców.
- `bom`: wszystko, co dotyka plików i naszych konwencji — `intake_commit` (zdjęcia), `enrich_part` (załączniki, karty katalogowe), `assign_location` (numeracja pudełek), `record_source`, oraz `inventory_digest`. MCP Part-DB nie przyjmuje plików binarnych.

**Zabezpieczenia.** `delete_*` w Part-DB kasuje bez potwierdzenia — agent woła je tylko na wyraźne polecenie użytkownika. Każda zmiana ląduje w dzienniku Part-DB z `access_method = MCP`; nocna kopia bazy 03:00. Cofnięcie: `update api_tokens set level=1 where id=2`.

**Uzupełnienie 2026-11-14.** Token `EDIT` nie wystarczył: Part-DB 2.20.5 ma osobny wyłącznik „Enable part-editing MCP tools” (Ustawienia → AI, `McpSettings::editingEnabled`), domyślnie wyłączony. `tools/list` pokazywał 45 narzędzi, ale każde wywołanie zapisu kończyło się „Editing via MCP tools is disabled”, a w dzienniku do tego dnia nie było ani jednego wpisu z `access_method = MCP`. Wyłącznik włączony zmienną `MCP_EDITING_ENABLED: 1` w `deploy/partdb/docker-compose.yml` (zmienna nadpisuje ustawienie z bazy, więc przetrwa odtworzenie kontenera i przywrócenie bazy). Sprawdzone `update_part` na części #663. Cofnięcie: usunąć zmienną i `docker compose up -d partdb`.

## ADR-025 — Zdjęcie z kamer stanowiska (Kadr) w Warsztacie

**Data:** 2026-11-13 · **Status:** Przyjęty · **Uzupełnia ADR-022, ADR-023**

**Kontekst.** Przy stole lutowniczym działa Kadr (usługa `bench-cam` na `192.0.2.170:8097`, repozytorium electronics-DIY): kamera Insta360 nad matą i mikroskop USB, z API HTTP. Warsztat robił zdjęcia tylko aparatem urządzenia, na którym jest otwarty. Na komputerze przy stole aparat w aplikacji brał pierwszą kamerę USB — mikroskop — i nie dało się sfotografować pudełka ani elementu kamerą nad matą.

**Decyzja.**

* **Wybór źródła przy każdym zdjęciu.** Gdy Kadr odpowiada, przycisk zdjęcia (część, pudełko, „Dodaj”, kolejne ujęcie) otwiera arkusz „Skąd zdjęcie?”: własny aparat (na komputerze — plik z dysku) albo kamery Kadru z miniaturą. Ostatnio wybrane źródło jest na górze. Bez Kadru arkusza nie ma, wszystko działa jak dotąd.
* **Serwer pośredniczy**, jak przy testerze: Warsztat idzie przez HTTPS, Kadr przez HTTP w LAN. Trasy `GET /api/kadr/cameras`, `GET /api/kadr/cameras/{id}/thumb.jpg`, `POST /api/kadr/shot?camera=`. Adres z `KADR_URL` (pusty = wyłączone).
* **Trzeci moduł HTTP: `kadr_client.py`.** Reguła 4 z `02-architektura.md` dotyczy Part-DB; Kadr to inne urządzenie. `test_layering.py` dopuszcza te trzy moduły.
* **Zdjęcie wraca do telefonu jako plik** i idzie dalej tą samą drogą co zdjęcie z aparatu — żadnej nowej ścieżki zapisu.
* **Kadr ma otwartą jedną kamerę naraz.** Zdjęcie z innej kamery przełącza ją na chwilę i po zdjęciu wraca do poprzedniej, żeby nie zmienić widoku w oknie Kadru.
* **Wizjer z kadrem cyfrowym** (uzupełnienie 2026-11-13): wybór kamery Kadru otwiera podgląd na żywo (klatki `GET /api/kadr/frame.jpg` co ok. 0,3 s, bez siatki) z przybliżaniem jak w aplikacji Kadr — kółko, dwa palce, przeciąganie, przyciski 1–4×. „Zrób zdjęcie” wysyła widoczny prostokąt jako ułamki 0–1, a serwer wycina go z pełnej klatki 4K (`POST /api/kadr/shot?camera=&x0=&y0=&x1=&y1=`). Przełączenie kamery trwa przez cały podgląd: `POST /api/kadr/open` zwraca poprzednią, `POST /api/kadr/close` ją przywraca.
* **Aparat precyzyjny dostał przycisk „Zmień kamerę”** (gdy przeglądarka widzi więcej niż jedną) i pamięta wybór.

**Odrzucone.**
* *Przeglądarka pyta Kadr wprost* — blokada HTTPS→HTTP i Kadr wystawiony poza LAN.
* *Wysyłka z Kadru do Warsztatu* (`POST /photos/Z12/to-warsztat`) jako jedyna droga — działa tylko dla „Dodaj”, nie dla zdjęcia części czy pudełka, i wymaga przejścia do innego okna.

**Konsekwencja.** Nowa, opcjonalna zależność od komputera `192.0.2.170`. Gdy jest wyłączony, arkusz wyboru się nie pokazuje.

## ADR-026 — Pomiar elementu robi ic-tester zamiast LCR-T4

**Data:** 2026-11-14 · **Status:** Przyjęty · **Zastępuje ADR-023 w części o urządzeniu i formacie wyniku**

**Kontekst.** ADR-023 podpiął do intake'u klon LCR-T4 z mostkiem ESP32: osobne urządzenie na stole, z adresem z DHCP, oddające wynik jako linijki tekstu z wyświetlacza („BJT PNP”, „123=CBE”, „hFE 298 c”). Od tego czasu powstał nasz własny tester, ic-tester (Arduino Mega + program na komputerze `192.0.2.170`, repozytorium electronics-DIY, `ic-tester/`). Oprócz rozpoznawania układów scalonych mierzy pojedynczy element w stykach 1–3 podstawki (`POST /api/component`) i oddaje wynik jako **dane**: rodzaj, nóżki, liczby w jednostkach.

**Decyzja.**

* **Intake mierzy ic-testerem.** `TESTER_URL` wskazuje ic-tester (`http://192.0.2.170:8098`); `tester_client.py` woła `GET /api/status` i `POST /api/component?lang=pl` z nagłówkiem `X-IC-Source: bom-agent`. LCR-T4 może dalej stać na stole, ale intake z niego nie korzysta. Bez przełącznika „który tester” — dwa formaty w kodzie zapisu to dwa razy więcej przypadków za nic.
* **Token.** Spoza `192.0.2.170` ic-tester wymaga `Authorization: Bearer <token>`. Token leży w `.env` `bom-agent` na `192.0.2.63` jako `TESTER_TOKEN` (jak `PARTDB_API_TOKEN`), nie w repo ani w compose. Odrzucony token daje komunikat „ic-tester odrzucił token (TESTER_TOKEN)”.
* **Wynik przechowujemy jako dane, nie tekst** (`measurement.py`): `{source, part, ok, pins, values, summary, tester_id, ts}` w `intake_item.measurement_json`. Z tego jednego słownika powstają: linijka dla agenta w `intake_pending` (`summary`, np. „NPN, B=2 C=1 E=3, hFE 271, Vbe 0,65 V”), parametry Part-DB i rysunek.
* **Parametry Part-DB z liczbami.** Grupa zostaje „Pomiar testerem” — po niej Warsztat rozpoznaje część z pomiarem, a zmiana nazwy odcięłaby części zmierzone wcześniej. Rodzaj („Typ (tester)”), nóżki („Wyprowadzenia (tester)”, np. „1=C 2=B 3=E” albo „1–3”) i znacznik („Pomiar (tester)” = „ic-tester #90, 2026-11-14 …”) są tekstem; wielkości (hFE, Vbe, Ic, Ib, Vf, R, C) idą jako `value_typical` + `unit` z przedrostkiem SI (np. 4,68 kΩ, 102 nF), więc da się po nich filtrować. Przedrostek „ic-tester” w znaczniku odróżnia nowe pomiary od starych przy rysowaniu.
* **„Nic nie znaleziono” to wynik, nie błąd.** ic-tester oddaje `part=none` (`ok=false`), gdy na stykach 1–3 nic nie przewodzi — tak wygląda też układ scalony. `POST /api/tester/measure` zwraca wtedy 200 z podpowiedzią „rozpoznaj go w ic-testerze funkcją Rozpoznaj układ”, a Warsztat nie pokazuje „Dołącz”. 503 zostaje dla awarii (brak usługi, brak Mega, zły token).
* **Stare pomiary dalej działają.** Kolejka nie przyjmuje już linijek LCR-T4, ale pozycje, które je mają, dają parametry po staremu, a rysunek (`schematic.py`) czyta oba formaty — z kolejki i z parametrów części.

**Odrzucone.**
* *Zostawić LCR-T4 z przełącznikiem w konfiguracji* — dwa urządzenia na stole i dwa formaty w kodzie, a ic-tester mierzy to samo (tranzystory, diody, rezystory, kondensatory) i do tego scalaki.
* *Zmienić nazwę grupy na „Pomiar (ic-tester)”* — Warsztat i `_attach_measurement` szukają części z pomiarem po nazwie grupy; nowa nazwa wymagałaby szukania po dwóch albo migracji parametrów w Part-DB.
* *Wartości dalej jako tekst* — ic-tester podaje liczby, więc zgadywanie z tekstu nie jest już potrzebne, a liczba z jednostką daje filtrowanie w Part-DB.

**Konsekwencja.** Pomiar zależy od komputera `192.0.2.170` (jak Kadr, ADR-025); gdy jest wyłączony, okienko mówi „tester niedostępny”. Usługa startuje na żądanie, więc pierwszy pomiar po przerwie trwa ok. 2 s dłużej — `TESTER_TIMEOUT` (domyślnie 25 s) ma zapas. Zmiana tokenu w ic-testerze wymaga zmiany `TESTER_TOKEN` w `.env` na `192.0.2.63` i restartu `bom-agent`.

## ADR-027 — Odzysk z płytek idzie przez weryfikację w Warsztacie; pudełka „Odzysk” są tymczasowe

**Data:** 2026-11-15 · **Status:** Przyjęty · **Uzupełnia ADR-017, ADR-021, ADR-025**

**Kontekst.** Zakładka „Odzysk” w Kadrze (bench-cam na `192.0.2.170`) po kliknięciu „Wyjęte” zakładała część w Part-DB od razu, z opisem z analizy całej płytki. Pierwszy realny odzysk (2026-11-15, płytka Dell WD15) pokazał trzy skutki:

* **Do bazy trafiały rzeczy niezweryfikowane.** „Pamięć SPI flash SOIC-8 (oznaczenie nieodczytane)” stała się częścią #676, choć nie wiadomo, jaki to układ. Potem trudno odróżnić, co sprawdzono, a co nie.
* **Kadr pisał do Part-DB sam**, z pominięciem `partdb_client.py` i `IntakeCommitter` — druga ścieżka zapisu bez deduplikacji z ADR-019 (podwójne kliknięcie dało dwie identyczne części #673/#674).
* **Pudełko odzysku stawało się magazynem docelowym.** Przegródki P1-xx tylko przybywały; nic nie mówiło, że rzecz trzeba przełożyć tam, gdzie leżą podobne.

**Decyzja.** Sztuka z odzysku przechodzi cztery stany:

| Stan | Fizycznie | Part-DB | Gdzie widać |
|---|---|---|---|
| 1. Na płytce | na płytce | nic | Kadr, kandydat K |
| 2. Do sprawdzenia | przegródka tymczasowa `P1-04` | **nic** — pozycja kolejki intake z `recovery_json` | Warsztat › Dodaj (pozycja z odzysku) |
| 3. Rozpoznana, do odłożenia | wciąż `P1-04` | część ze stanem w `Odzysk › Pudełko 1 › P1-04` | Warsztat › Dodaj › „Do odłożenia” |
| 4. Odłożona | pudełko docelowe | stan przeniesiony; przegródka wolna | zwykły magazyn |

* **„Wyjęte” w Kadrze wysyła do kolejki, nie do Part-DB.** `POST /api/intake/photo` z polami `location_hint=P1-04` i `recovery` (JSON: źródło `Z263`/`K11`, płytka, wstępna nazwa, MPN, obudowa, uzasadnienie, niepewność, ilość). Wycinek zdjęcia płytki jest pierwszym ujęciem; mikroskop i pomiar dokłada się w Warsztacie jak przy każdej pozycji (ADR-025, ADR-026). Kadr nie ma już dostępu do Part-DB.
* **Przegródki tymczasowe śledzi `bom-agent`** (`GET /api/recovery/slots`). Zajęta = jest w niej pozycja kolejki w stanie 2 **albo** stan Part-DB w stanie 3. Podpowiedź to **pierwsza wolna** przegródka, nie „ostatnia + 1”, więc zwolnione miejsca wracają do obiegu. Wysłanie do zajętej przegródki serwer odrzuca (409).
* **Przegródki tymczasowe zakłada system.** `Odzysk › Pudełko N › PN-MM` powstają przy wysyłce, jeśli ich nie ma. To świadomy wyjątek od ADR-017 („pojemników nie wymyślamy”): to numerowane miejsca jednego fizycznego pudełka, a nie decyzja o taksonomii.
* **Zatwierdzenie propozycji kładzie część w przegródce tymczasowej** — tam, gdzie leży naprawdę. Dla pozycji z odzysku `location` z propozycji jest ignorowane; o docelowym pudełku decyduje dopiero krok 4. Deduplikacja bez zmian (ADR-019): ta sama nazwa dokłada stan do istniejącej części (nowym stanem w przegródce), sam zgodny MPN pyta.
* **Odłożenie to osobne potwierdzenie** (`POST /api/recovery/lots/{id}/place`). Warsztat podpowiada: (a) pudełko, w którym ta część już leży; (b) pudełka z częściami tej samej kategorii; (c) nowe pudełko nazwane jak kategoria. Nowe pudełko powstaje dopiero po kliknięciu (ADR-017). Gdy część ma już stan w pudełku docelowym, sztuki się sumują, a stan tymczasowy znika; inaczej stan zmienia tylko miejsce.
* **Odrzucenie w stanie 2** (uszkodzone, niewarte) zwalnia przegródkę i niczego nie zapisuje.

**Dlaczego dwa potwierdzenia (3 i 4), a nie jedno.** „To jest X” i „przełożyłem do Y” dzieją się w różnym czasie. Jedno potwierdzenie zapisałoby część w pudełku docelowym, zanim tam trafi. Rozdzielone — baza w każdej chwili mówi prawdę, a rozpoznana część jest widoczna dla `inventory_digest()` już w stanie 3.

**Odrzucone.**
* *Części w Part-DB od razu z `needs_review`* — to był stan przed tym ADR; trudno potem ustalić, co zweryfikowano.
* *Osobna zakładka weryfikacji w Kadrze* — powielałaby ujęcia, pomiar, propozycje i deduplikację, które są w Warsztacie.
* *Dopasowanie „już masz w magazynie” w Kadrze* (dodane 2026-11-15, usunięte tym ADR) — druga deduplikacja obok ADR-019.

**Konsekwencje.** Kadr traci `partdb.env`. Instrukcja `/odzysk` i opisy narzędzi intake mówią agentowi, że pozycja z `recovery` to sztuka z płytki: wstępny opis jest hipotezą, a nie odczytem. Weryfikacja na żywo i szukanie słabych punktów — po wdrożeniu.

## ADR-028 — Ocena przydatności części dla projektów Piotra

**Data:** 2026-11-15 · **Status:** Przyjęty · **Uzupełnia ADR-021, ADR-027**

**Kontekst.** Przy odzysku z płytek i przy spisywaniu magazynu brakuje odpowiedzi na pytanie „czy to mi się przyda”. Asystent zna projekty Piotra (vault), ale ta wiedza nie trafiała do bazy, więc asystent projektujący układ nie odróżnia „perełki” od zapchajdziury.

**Decyzja.**

* **Skala trzystopniowa z powodem.** ★★★ = przyda się w konkretnym projekcie (nazwa projektu obowiązkowa) albo rzadkie i łatwe w użyciu; ★★ = ogólnie użyteczne; ★ = mało przydatne. Zawsze jedno zdanie „dlaczego”. Pięć stopni odrzucone: różnicy między 3 a 4 nie da się uzasadnić jednym zdaniem.
* **Profil projektów to plik w repo** (`docs/profil-projektow.md`), poprawiany przez Piotra, z datą wersji. Bez profilu ocena byłaby zgadywaniem. Plik jedzie w obrazie `bom-agent`, a narzędzia MCP podają go agentowi razem z listą części.
* **Ocena żyje w Part-DB** jako parametry w grupie „Ocena” (ADR-004: metadane części → Part-DB): „Przydatność” (liczba 1–3 + tekst z powodem), „Projekt”, „Wartość rynkowa” (liczba + waluta + źródło), „Ocena z dnia” (data + wersja profilu). Ponowna ocena zastępuje te cztery parametry, niczego innego nie rusza.
* **Wartość rynkowa jest opcjonalna i zawsze ze źródłem**: „LCSC C179739” albo „szacunek”. Szacunek bez źródła byłby udawaniem wiedzy.
* **Gdzie powstaje ocena:** (1) analiza płytki w Kadrze — gwiazdki przy kandydatach K, żeby zdecydować, co wylutować; przechodzi z wysyłką do Warsztatu; (2) rozpoznanie w intake'u — `intake_propose(rating=…)`, zapis przy zatwierdzeniu (jak pomiar testerem); (3) ponowna ocena na zlecenie.
* **Ponowna ocena na zlecenie.** Warsztat (karta części: „Oceń ponownie”; Listy → Oceny: „nieocenione” / „cała baza”) zapisuje zlecenie w SQLite (`rating_request` z listą części do zrobienia). Automat na `192.0.2.19` (`scripts/rate_requested.sh`, raz na godzinę, paczka części) bierze zlecenia narzędziem `rating_pending` i zapisuje `rate_parts`. Ma tylko te dwa narzędzia — nie zmieni niczego poza grupą „Ocena”.

**Odrzucone.**
* *Ocena w SQLite `bom-agent`* — druga baza o częściach (łamie ADR-004).
* *Liczenie oceny regułami w kodzie* (kategoria → gwiazdki) — przydatność zależy od projektów, nie od kategorii; to ocena, nie odczyt.

**Konsekwencje.** Oceny starzeją się razem z profilem — dlatego zapisujemy wersję profilu i Warsztat pokazuje oceny starsze niż profil. Przeliczenie całej bazy (~640 części) to kilka przebiegów automatu.

---

## ADR-029 — Własny silnik zamiast Part-DB; produkt „HobbyLab Hub”

**Data:** 2026-11-16 · **Status:** Przyjęty · **Zastępuje ADR-002, ADR-004, ADR-015 i ADR-016 — ale dopiero od przełączenia w etapie 3 planu; do tego dnia tamte reguły obowiązują**

**Kontekst.** Po trzech miesiącach Part-DB pełni u nas trzy role: trzyma dane, szuka u dostawców i wystawia drugi serwer MCP. Interfejs (Warsztat), intake, odzysk, pomiary, oceny i narzędzia agenta są nasze. Stan zmierzony 2026-11-16 na kopii bazy Part-DB:

| Zmierzone | Wynik |
|---|---|
| Rozmiar danych | 643 części, 669 stanów, 584 załączniki, 506 parametrów, 34 lokalizacje, 23 kategorie |
| Załączniki | 577 z 584 to adresy **naszych** zdjęć z intake'u, nie pliki Part-DB |
| Parametry | ok. 370 to nasza ocena (ADR-028), ok. 35 nasz pomiar testerem; reszta to ok. 100 parametrów katalogowych |
| Funkcje Part-DB nieużyte ani razu | projekty, zamienniki (`PartAssociation`), stany własne, IPN, kody dostawców, minimalny stan |
| Obejścia | montaż SMD/THT w tagach, parametry wolnym tekstem w jednym parametrze, numer torebki (P…) w komentarzu stanu, szukanie w przeglądarce, bo wyszukiwarka REST się nie nadaje (ADR-022) |
| Zależność kodu | 9 modułów `bom_agent` (ok. 4 tys. z 11 tys. linii) zna kształt danych Part-DB — „wymiana backendu to jeden plik” z ADR-015 nie jest prawdą |

Do tego dochodzi cel, którego w sierpniu nie było: **produkt dla hobbystów** pracujących z własnym agentem AI. Produkt z Part-DB w środku oznacza dwa interfejsy, dwa serwery MCP, drugi kontener i dystrybucję cudzego kodu na AGPL-3.0.

**Decyzja.**

1. **Własny silnik danych** (SQLite, schemat pod naszą pracę) zastępuje Part-DB. Wymiana idzie etapami pod działającą aplikacją: najpierw wspólny interfejs magazynu, potem druga implementacja, import, praca równoległa, przełączenie. Plan: `electronics-DIY/hobbylab-hub/docs/PLAN.md`.
2. **Dostawcy przez własne połączenia** — TME i LCSC (oba mają API). Do czasu ich uruchomienia wyszukiwanie zostaje na Part-DB, który po przełączeniu działa już tylko w tej roli, a potem jest zatrzymany. Kontenera i jego danych nie kasujemy bez polecenia.
3. **Jeden serwer MCP** z narzędziami pod zadania (szukaj, opisz, zapisz, oceń), zamiast pary „wbudowany Part-DB + nasz”. Zamyka O-8.
4. **Silnik + moduły w jednym oknie.** Moduły sprzętowe (Kadr, ic-tester) to małe programy lokalne przy stole; zgłaszają się do serwera po API, a ich ekrany są zakładkami aplikacji.
5. **Agent należy do użytkownika i pracuje przez zlecenia.** Aplikacja odkłada zadania do jednej kolejki (rozpoznaj, oceń, uzupełnij), agent odbiera je przez MCP. Wykonawca na klucz API (Claude, GPT, Gemini) przyjdzie później i będzie czytał tę samą kolejkę.
6. **Instrukcje dla agenta w trzech warstwach:** reguły egzekwowane przez narzędzia serwera; instrukcje bazowe wydawane z wersją; osobny plik użytkownika doklejany na wierzch (bazy się nie edytuje, żeby aktualizacja nie nadpisała zmian).
7. **Dział projektów** w modelu danych od początku: projekt, lista części (mam / brakuje / zamiennik / do kupienia), ocena przydatności per projekt, lista zakupów. Rezerwacje części — później. Profil z ADR-028 powstaje z działu projektów zamiast z ręcznie pisanego pliku.
8. **Repozytorium.** Roboczo katalog `hobbylab-hub/` w `szmidtpiotr/electronics-DIY` (obok `bench-cam/` i `ic-tester/`); docelowo publiczne repo `HobbyLab-Hub`. Upublicznienie tylko na polecenie Piotra.

**Uzasadnienie.** Dane są małe, a z Part-DB używamy wąskiego wycinka, więc przenosiny danych są tanie; drogi jest kod, który trzeba odkleić od kształtu Part-DB — i ten koszt rośnie z każdą nową funkcją pisaną na obejściach. Własny schemat daje agentowi to, czego na Part-DB nie zrobimy: szukanie pełnotekstowe i po parametrach z jednostkami, zapis części jedną operacją (dziś kilkanaście wywołań REST i ryzyko zapisu w połowie), pochodzenie każdej informacji (zdjęcie, tester, dostawca, człowiek) oraz historię z cofaniem.

**Odrzucone.**
* *Zostać na Part-DB i spakować całość* — najtańsze dziś, ale produkt dziedziczy dwa interfejsy, obejścia i zależność od jednego autora.
* *Własna baza, a Part-DB na stałe do dostawców* — instalacja nadal ciągnie drugi kontener i AGPL; dobre jako stan przejściowy, nie cel.
* *Napisać nowy system obok i przełączyć jednego dnia* — tygodnie bez działającego magazynu i brak porównania starego z nowym.
* *Fork Part-DB* — PHP/Symfony, kod pochodny na AGPL, model danych nadal nie nasz.

**Konsekwencje.** Tracimy gotowe rzeczy z rdzenia Part-DB: 12 dostawców (zostają dwa nasze, kolejne w miarę potrzeb), etykiety QR, skaner kodów, panel administracyjny. Sami utrzymujemy połączenia z dostawcami. W okresie przejściowym każda nowa funkcja idzie przez interfejs magazynu, nigdy wprost do Part-DB.

---

## ADR-030 — „Stanowisko”: jeden program przy stole sam łączy się z hubem, urządzenia dodaje się w hubie

**Data:** 2026-11-16 · **Status:** Przyjęty (wybór Piotra 2026-11-16) · **Doprecyzowuje ADR-029 pkt 4**

**Kontekst.** Po etapie 7 hub rysuje ekrany kamery i testera sam, ale na komputerze przy stole działają
nadal dwa osobne programy (Kadr `:8097`, ic-tester `:8098`), każdy z własnym oknem, portem, kluczem
i ustawieniami. Hub woła je po sieci domowej, więc komputer musi mieć otwarte porty, a z internetu to nie
działa. Nowe urządzenie (oscyloskop, obciążenie DL24, druga kamera) oznaczałoby kolejny program.
Piotr: „usługi na 192.0.2.170 można wyłączyć, a w zamian programik, który połączy lokalny komputer z serwerem,
i potem dodawać urządzenia po portach USB albo w innej formie”.

**Decyzja.**

1. **Jeden program „Stanowisko” (`hobbylab-bench`)** na komputerze przy stole zastępuje Kadr i ic-tester
   jako usługi. Ich kod przechodzi do programu jako **sterowniki** (`drivers/camera`, `drivers/ictester`);
   API sterownika zostaje takie, jakie było (ekrany huba go już znają).
2. **Program sam łączy się z hubem** — stałe połączenie WebSocket wychodzące z komputera
   (`/api/hub/bench/ws`). Żadnego otwartego portu na komputerze; działa z sieci domowej i przez HTTPS
   z internetu. Hub przekazuje wywołania ekranów przez to połączenie (zapytanie → odpowiedź w kawałkach;
   strumień obrazu i zdarzenia płyną kawałkami, aż ekran je zamknie).
3. **Parowanie kodem:** hub pokazuje jednorazowy kod (ważny 10 minut), człowiek wpisuje go raz w programie;
   program dostaje własny klucz stanowiska i trzyma go u siebie. Odłączenie stanowiska w hubie unieważnia klucz.
4. **Urządzenia dodaje się w hubie:** program wykrywa, co jest podłączone (kamery UVC, porty szeregowe
   `/dev/serial/by-id`; później Bluetooth i urządzenia w sieci) i zgłasza to hubowi. W hubie przy stanowisku
   widać „nowe urządzenie: Insta360 Link” → „Dodaj jako kamerę” / „jako tester układów”. Hub zapamiętuje,
   które urządzenie jest czym, i przy każdym połączeniu każe programowi uruchomić sterowniki.
5. **Zdjęcia docelowo na serwerze huba** (kopia zapasowa, widoczne przy wyłączonym komputerze). Pierwszy
   krok zostawia je w dotychczasowym katalogu Kadru; przeniesienie — osobny krok, kopią, bez kasowania.
6. **Kadr i ic-tester jako usługi wyłączamy dopiero po przejściu sterowników** na żywym sprzęcie; ich pakiety
   i dane zostają do odwołania (powrót = włączenie usług).

**Odrzucone.**
* *Hub dzwoni do programów (jak dotąd)* — wymaga otwartych portów i sieci domowej; nie zadziała u obcego
  hobbysty za routerem ani z internetu.
* *Owinąć istniejące programy* — zostają trzy programy i dwa sposoby dodawania urządzeń.

**Konsekwencje.** Hub dostaje przekaźnik zapytań przez WebSocket i rejestr stanowisk/urządzeń. Program przy
stole to nowy pakiet (Linux najpierw; Windows później). Przy wyłączonym komputerze ekrany stołu pokazują
„stanowisko offline”, reszta huba działa jak dotąd.

**Punkt 5, zrobione 2026-11-17.** Stanowisko kopiuje zdjęcia kamery do huba (plik + metadane bench-cam)
przez HTTP z kluczem stanowiska, porównując sumy kontrolne — dogrywa tylko nowe i zmienione, nigdy nie
usuwa na stanowisku. Kopia (`bom_agent/camera_photos.py`) jest w kopii zapasowej huba. Gdy stanowisko jest
offline, galeria i jedno zdjęcie czytają z kopii — tylko do odczytu, znaczniki/wycinki/notatki/kosz
wymagają stanowiska. Siatkę, znaczniki i numer na zdjęciu rysuje od tej zmiany sam hub
(`bom_agent/photo_render.py`), więc stanowisko wysyła zawsze czysty oryginał i obraz wygląda tak samo
offline i online. Szczegóły i stan testów: `docs/PLAN.md`, etap 7b.

---

## ADR-031 — Asystent uruchamia się na komputerze użytkownika, przez program Stanowiska; hub decyduje kiedy

**Data:** 2026-11-16 · **Status:** Przyjęty (wybór Piotra 2026-11-16) · **Rozszerza ADR-030, zastępuje cron z etapu 5**

**Kontekst.** Zlecenia dla agenta (rozpoznanie, ocena, dane od dostawców) obsługuje dziś cron na `192.0.2.19`
(`scripts/run_jobs.sh`, minuty :07, :37, :52). Godziny są wpisane na sztywno, użytkownik ich nie widzi,
dziennik leży na `192.0.2.19`, a przycisk w hubie czeka do najbliższego przebiegu. Agent to sesja Claude Code
na subskrypcji użytkownika, więc musi działać na jego komputerze, nie na serwerze huba. U obcego
hobbysty nie będzie `192.0.2.19` ani crona; będzie Linux albo Windows z zainstalowanym Claude Code.

**Decyzja.**

1. **Program Stanowiska (`hobbylab-bench`) dostaje drugą rolę: „asystent”.** Ma już parowanie
   i stałe połączenie z hubem (ADR-030), więc nie powstaje drugi program.
2. **Bez crona.** Hub wysyła przez istniejące połączenie polecenie „uruchom zadania rodzaju X”;
   program uruchamia `claude -p` z narzędziami tylko dla tego rodzaju (jak `run_jobs.sh`) i odsyła
   wynik. Przycisk w hubie działa po sekundzie, harmonogram liczy hub.
3. **Ustawienia w hubie (Ustawienia → Asystent):** dla każdego rodzaju — włączone, okno godzin,
   co ile w oknie, limit zadań na przebieg, „uruchom teraz”; dziennik przebiegów (start, koniec,
   wynik, błąd). Program na komputerze nie ma własnych godzin.
4. **Przyciski „na żądanie”** w Warsztacie i na karcie części tworzą zlecenia i od razu budzą
   asystenta: sprawdź nowe części, pobierz brakujące datasheety (części z MPN bez datasheetu),
   pobierz datasheet tej części, oceń przydatność.
5. **Hub wybiera jedno stanowisko jako „asystenta”.** Gdy jest offline, zlecenia czekają;
   ekran pokazuje „asystent offline”.
6. **Na komputerze — tylko to, czego nie da się zrobić w przeglądarce:** ikona w pasku (stan,
   „otwórz hub”, „wstrzymaj asystenta”, skróty przycisków) i okno pierwszego uruchomienia
   (kod parowania, sprawdzenie, że Claude Code jest zainstalowany i zalogowany, próbne wywołanie,
   start z systemem). Konfigurację MCP dla agenta program pisze sam.
7. **U Piotra asystentem jest `192.0.2.170`** — to scenariusz prawdziwego użytkownika. Cron na `192.0.2.19`
   zostaje do chwili, aż asystent na `192.0.2.170` przejdzie sprawdzian; potem go usuwamy.
8. **Linux najpierw, Windows potem** — ten sam kod Pythona; na Windows dochodzi instalator
   i autostart, do zmierzenia, jak tam działa `claude -p` w tle.

**Odrzucone.**
* *Cron/Harmonogram zadań na komputerze, który pyta hub* — dwa mechanizmy (Linux, Windows),
  przycisk czeka do przebiegu, a połączenie z hubem i tak już istnieje.
* *Agent na serwerze huba* — wymaga logowania subskrypcji na serwerze; u obcego użytkownika
  serwer i jego konto Claude to różne miejsca.
* *Ustawienia harmonogramu w programie na komputerze* — dwa miejsca ustawień i drugi interfejs
  do zbudowania dla dwóch systemów.

**Konsekwencje.** Gdy komputer asystenta jest wyłączony, nocne zadania czekają do włączenia.
Usługa systemd nie ma `~/.local/bin` w `PATH` (sprawdzone na `192.0.2.170`) — program szuka `claude` sam
i pokazuje w hubie, gdy go nie znajdzie. Dziennik przebiegów przechodzi z `192.0.2.19` do huba.

---

## ADR-032 — Projekt jako miejsce pracy: numer PR, linki, pliki przez GitHub, rewizje ze zdarzeń, zdjęcia

**Data:** 2026-11-16 · **Status:** Przyjęty (Piotr, 2026-11-16) · **Rozszerza etap 6 (dział projektów)**

**Kontekst.** Projekt w hubie ma dziś nazwę, cel, stan, notatki i listę części (`project`, `project_item`).
Piotr chce, żeby karta projektu była miejscem, gdzie leży wszystko, czego się używa przy pracy: schemat,
płytka, Gerbery, lista części, modele 3D do druku, zdjęcia z kamery, montaż — i żeby agent mógł to
uaktualniać. Projekty zwykle rodzą się w rozmowie z agentem. Pracujemy w szybkich iteracjach (płytka
ic-testera: schemat do wersji D i 28 zapisów zmian w `ic-tester/pcb/`, żadna z tych wersji nie była
fizycznym egzemplarzem), więc ręczne numerowanie wersji zamęczyłoby użytkownika.

**Decyzja.**

1. **Numer projektu `PR<id>`** (np. PR3), pokazywany w karcie i na liście, rozumiany przez wyszukiwarkę
   i przez agenta. Litery są zajęte: `#` część, `P` torebka, `Z` zdjęcie kamery.
2. **Najpierw pełne API, potem MCP.** Każda funkcja projektu dostaje punkt REST (`/api/hub/projects/…`).
   Kiedy API jest kompletne i działa w jakiejś wersji, MCP staje się jego odbiciem; wtedy osobno ustalamy,
   czego agentowi nie wolno. Start: **agent nie usuwa projektów.** Do tego czasu działa obecne 5 narzędzi.
3. **Jak powstaje projekt.**
   * *Z rozmowy:* „załóż z tego projekt w hubie” → agent woła `project_create`. Instrukcje bazowe
     (`agent_instructions`) mówią, co przenieść: nazwę, cel jednym zdaniem, wstępną listę części sprawdzoną
     z magazynem, a w notatkach ustalenia z rozmowy.
   * *W hubie:* „Nowy projekt” — krótki formularz (nazwa, cel), bez kreatora. Przycisk „Poproś asystenta
     o rozpisanie” robi zlecenie w kolejce (ADR-031): agent dopisuje listę części i pytania.
4. **Usuwanie** przenosi się do okna „Edytuj” (dziś leży na dole prawej kolumny i ginie). Nadal z ponownym
   wpisaniem nazwy.
5. **Linki z rodzajem:** `repo`, `sklep`, `forum`, `inne` — lista, nie jedno pole. Instrukcje dla agenta
   opisują, do czego służy każdy rodzaj.
6. **Pliki projektu leżą na GitHubie, hub pokazuje je jako stałe przyciski:** Schemat, Płytka, Gerbery,
   Lista części, Modele 3D, Montaż (ADR-033). Co jest czym, mówi plik **`hobbylab.json`** w repozytorium
   (mapa: rodzaj → ścieżka albo wzorzec, np. `"pcb": "hardware/sterownik.kicad_pcb"`, `"3d": "obudowa/*.stl"`).
   Hub zawsze czyta mapę, nigdy nie zgaduje ścieżek.
   * *Repozytorium zakłada hub:* wzorcowy układ katalogów + `hobbylab.json` od razu.
   * *Repozytorium już istnieje (np. założył je agent):* przy podpięciu hub przegląda pliki, rozpoznaje je
     po rozszerzeniach (`.kicad_sch`, `.kicad_pcb`, paczka Gerberów, `.stl`/`.3mf`, `assembly.json`, `BOM*.csv`)
     i pokazuje mapę do zatwierdzenia; potem zapisuje `hobbylab.json`. Nic nie trzeba przenosić.
   * Instrukcje dla agenta zawierają wzorcowy układ, żeby nowe repozytoria od początku były spójne.
7. **„Wgraj nowszą wersję” przez stronę** = commit do repozytorium (dla użytkownika bez znajomości gita).
   Każdy użytkownik podaje **własny klucz GitHub** (w ustawieniach huba, jak klucze dostawców). Kolizje
   są rzadkie (zmienia albo agent, albo świadomie człowiek), więc wystarcza ostrzeżenie: jeśli plik
   zmienił się w repozytorium od chwili, gdy strona go pokazała, hub pyta przed nadpisaniem.
8. **Projekt bez repozytorium trzyma pliki na serwerze huba** (`media` z `owner_kind = project`);
   po podpięciu repozytorium hub przenosi je do niego.
9. **Rewizje tworzą zdarzenia w świecie fizycznym, nie człowiek.** Hub sam zapisuje stały stan plików
   jako rewizję A, B, C… gdy:
   * płytka zostaje oznaczona jako zamówiona albo wgrana paczka Gerberów „do zamówienia”,
   * zostaje odhaczony pierwszy krok montażu (ADR-033); późniejsze zmiany tego samego montażu
     (dokładane elementy na płytce stykowej) uaktualniają tę rewizję zamiast tworzyć nową.
   W repozytorium rewizja to etykieta `rev-A`; linki starej rewizji wskazują pliki z tej etykiety, więc się
   nie zmieniają. Poprawki pomiędzy to zwykłe commity — użytkownik niczego nie numeruje. Karta pokazuje
   bieżące pliki i krótką listę „zamówione / zbudowane” z datami. Do rewizji należą też jej lista części,
   montaż i zdjęcia. Opis dla użytkownika (co to rewizja, kiedy powstaje) trafia do pomocy huba —
   to nasz pomysł na pracę, więc musi być napisany jasno.
10. **Zdjęcia przy projekcie.** Zdjęcia kamery mają leżeć na serwerze huba (ADR-030 pkt 5) — to warunek.
    Przypisanie trzema drogami: przy zdjęciu „Do projektu” (wybór projektu i rewizji), w karcie projektu
    galeria z podziałem na rewizje, oraz przez agenta (API, potem MCP).

**Odrzucone.**
* *Pliki KiCada przechowywane w hubie obok repozytorium* — dwa źródła prawdy, rozjeżdżają się po pierwszej poprawce.
* *Ręczne rewizje z wersjami w środku (A.1, A.2)* — przy naszym tempie iteracji nikt by tego nie prowadził.
* *Sztywny układ katalogów w repozytorium* — nie pasuje do repozytoriów, które już istnieją (np. `eBusDThermostat/hardware/prototyp-98/`).
* *Kreator nowego projektu z pytaniami* — spowalnia zapisanie pomysłu; pytania lepiej zadaje agent.

**Konsekwencje.** Hub dostaje klienta GitHub API (odczyt drzewa, plik, commit, etykieta) — nowy moduł,
jedyny, który rozmawia z GitHubem. Klucz GitHub to sekret w ustawieniach aplikacji, nie w repozytorium.
Etykiety `rev-*` w repozytoriach Piotra pojawią się same przy pierwszym zamówieniu albo montażu.

---

## ADR-033 — Montaż z `hlbb` w karcie projektu

**Data:** 2026-11-16 · **Status:** Przyjęty (Piotr, 2026-11-16) · **Wejście:** `192.0.2.19:~/projects/HomeLab-breadboard/docs/hub-montaz-przekazanie.md`

**Kontekst.** Narzędzie `hlbb` (repo `HomeLab-breadboard`) z opisu układu robi obrazek płytki stykowej,
sprawdzenie połączeń, stronę `montaz.html` i dane kroków `assembly.json` (format `hlbb-assembly`, wersja 1).
Postęp w `montaz.html` żyje w przeglądarce, więc komputer i telefon go nie dzielą.

**Decyzja.**

1. `hlbb` zostaje niezależne; hub tylko przyjmuje montaż, gdy ktoś go wgra.
2. Dwie drogi wgrania: przycisk w karcie projektu i punkt API (potem narzędzie MCP, ADR-032 pkt 2).
3. **Montaż należy do rewizji projektu (ADR-032 pkt 9).** Projekt może mieć kilka montaży — po jednym na rewizję.
4. **Nowy `hash` zastępuje montaż bieżącej rewizji.** Odhaczenia kroków o tym samym tekście przechodzą;
   nowe kroki są do zrobienia. Dotyczy to też rewizji już rozpoczętej: płytka stykowa żyje, dokładanie
   elementów to jej zwykła praca, a nie nowa rewizja (historię i tak trzyma repozytorium). Nowa rewizja
   powstaje dopiero przy zamówieniu płytki albo gdy użytkownik zaczyna budowę od nowa
   („Nowy egzemplarz” w karcie projektu).
5. **`ok=false` jest odrzucane z komunikatem** — taki plik nie ma kroków.
6. Postęp (odhaczenia) w bazie huba — ten sam na komputerze i telefonie.
7. **Pierwszy odhaczony krok przestawia projekt z „pomysł” na „w budowie”.** Nic nie przestawia go
   automatycznie na „gotowy”.
8. Części z `parts`, których nie ma na liście projektu, przy wgraniu stają się pozycjami projektu;
   dopasowanie wartości pokazane człowiekowi do zatwierdzenia. Na listę zakupów trafia tylko to, czego
   nie pokrywa magazyn (lista zakupów i tak to odfiltrowuje).
9. Krok pokazuje miejsce w magazynie (P412) i stan mam/brakuje — tym samym dopasowaniem co pozycje projektu.
10. Ekran montażu rysuje hub w swoim wyglądzie (jak Kamera i Tester), nie `montaz.html` w ramce.
    Podświetlanie elementów wymaga osobnego `breadboard-bare.svg` z `data-hl` — prośba do agenta `hlbb`.

**Konsekwencje.** Zmiany formatu `assembly.json` uzgadniamy w repozytorium `HomeLab-breadboard`. Nowe tabele:
montaż (rewizja, hash, plik) i odhaczenia kroków.

---

## ADR-034 — Opisy modułów (rozkład pinów) w hubie; biblioteki KiCada instalowane przez hub

**Data:** 2026-11-16 · **Status:** Przyjęty (Piotr, 2026-11-16) · **Wejście:** `192.0.2.19:~/projects/HomeLab-breadboard/docs/hub-moduly-przekazanie.md`

**Kontekst.** `hlbb` potrzebuje opisu modułu (piny po kolei, rozstaw rzędów, symbol i obudowa KiCada),
żeby wpiąć go w płytkę. Dziś opisy są wpisane na sztywno w `hlbb/boards.py`. Opisy mają powstawać dla
rzeczy, które są w magazynie, docelowo trafić do publicznej biblioteki.

**Decyzja.**

1. **Opis modułu to osobny rekord z własnym numerem; części tylko na niego wskazują.** Arduino Nano
   z Botlandu i klon z Allegro to dwie części, ale jeden opis — raz sprawdzony działa dla obu.
2. Pola: `name`, `pins` (kolejność numeracji KiCada / DIP przeciwnie do zegara), `row_pitch` (w dziurkach
   2,54 mm; `null` = nie mieści się na płytce stykowej), `kicad_symbol`, `kicad_footprint`, `source`
   (`kicad:` / `datasheet:` / `measured:` / `manual`), `status` (`draft` → `verified`), `verified_by`,
   `verified_at`, `notes`, `version` (rośnie przy każdej zmianie).
3. **Najpierw biblioteka KiCada, automatycznie.** Rozstaw rzędów liczony z pozycji padów obudowy.
   Wynik z KiCada od razu `verified`; niejednoznaczne dopasowanie część ↔ symbol pokazane człowiekowi.
4. **Biblioteki KiCada instaluje hub** z oficjalnego repozytorium KiCada na serwer użytkownika
   (Ustawienia → „Zainstaluj biblioteki KiCada”, potem odświeżanie). Nie trzymamy ich w swoim repozytorium
   i nie rozsyłamy, więc licencja KiCada (CC-BY-SA 4.0) nie dotyczy naszego kodu. Nie zależymy od `192.0.2.170`.
5. **Brak w KiCadzie → zadanie agenta „opis modułu”** (kolejka zleceń, ADR-031), model Sonnet (odczyt
   pinów z karty katalogowej to percepcja). Wynik `draft`, źródło `datasheet:`.
6. **Uruchamianie na żądanie:** „teraz” albo zaplanowane na datę i godzinę — harmonogram trzyma hub (ADR-031).
7. **Weryfikacja draftu:** przycisk „Sprawdzone” w karcie części. Pomiar kamerą odłożony na później.
8. `hlbb` używa opisu `draft` z oznaczeniem „niezweryfikowany” i rysuje taki moduł tylko obok płytki.
9. **Publiczna biblioteka:** dla modułów z KiCada tylko nazwa symbolu + rozstaw (każdy hub liczy resztę
   z własnej kopii bibliotek); opisy z kart katalogowych są nasze w całości. Publikacja tylko na polecenie.
10. Kolejność: moduły i układy scalone z aktywnych projektów, potem reszta kategorii Moduły i Układy scalone.
11. API + MCP do odczytu opisu po numerze części — na tym rusza strona `hlbb` (`hub("#152")`).

**Odrzucone.**
* *Opis przypięty do jednej części* — dubluje pracę dla każdego egzemplarza tego samego modułu.
* *Czytanie bibliotek z `192.0.2.170`* — komputer nie zawsze włączony, a u innych użytkowników go nie ma.
* *Kopia bibliotek KiCada w naszym repozytorium* — licencja i rozmiar.

---

## ADR-035 — Wynik `hlbb` jednym przyciskiem; okładka projektu

**Data:** 2026-11-17 · **Status:** Przyjęty (Piotr, 2026-11-17: „jeden przycisk, który bierze wszystko naraz”)

**Kontekst.** Piotr nie mógł znaleźć, gdzie wgrać wynik `hlbb`: karta „Montaż” stała nisko w prawej
kolumnie, a każdy plik (`assembly.json`, `breadboard-bare.svg`) miał osobny przycisk. Rysunek płytki
i `montaz.html` nie miały w hubie miejsca wcale. Lista projektów to same napisy — projektów nie da się
rozpoznać na oko.

**Decyzja.**

1. **Jedna karta „Płytka stykowa (hlbb)”, pierwsza w prawej kolumnie projektu**, zastępuje kartę
   „Montaż”. Przycisk „Wczytaj z hlbb” bierze wszystkie pliki z katalogu `out/` naraz (na komputerze
   także „Wybierz katalog”; można też dać `.zip` katalogu). Ekran montażu zachowuje swoje osobne przyciski.
2. **Hub sam rozpoznaje pliki po nazwie** (`POST /api/hub/projects/{id}/hlbb`): `assembly*.json` → montaż
   (przy kilku układach z jednego opisu wczytany pierwszy, reszta zostaje jako pliki), `breadboard-bare*.svg`
   → obrazek do podświetlania, `breadboard*`/`wiring*` → nowy rodzaj pliku „rysunek” (`drawing`), `*.py` →
   „opis układu” (`circuit`), `check*.txt` i `montaz*.html` → „inne”, pliki KiCada według dotychczasowych
   reguł. Plików, których nie umie nazwać, nie zapisuje (wybrany za wysoko katalog nie zaśmieci projektu).
3. **Ponowne wczytanie zastępuje pliki o tej samej nazwie** zamiast je mnożyć. Źródło montażu
   (`assembly.json`) zastępowane jest tylko w obrębie tej samej rewizji — montaże starszych rewizji
   zachowują swoje pliki.
4. **Projekt z repozytorium GitHub też trzyma wynik `hlbb` na serwerze huba**, nie w repozytorium.
   Powód: wczytanie ma działać tak samo w każdym projekcie, bez klucza GitHub i bez commitów przy każdej
   poprawce układu (źródłem prawdy o układzie jest `circuit.py` w repozytorium `hlbb`/projektu, a obrazki
   to wynik). Karta `hlbb` pokazuje własną listę plików, bo karta „Pliki” w takim projekcie pokazuje
   repozytorium. „Przenieś pliki do repozytorium” pomija wynik `hlbb` i zdjęcie okładki.
5. **Okładka projektu** — kolumna `project.cover` (migracja 9): `photo:Z14` (zdjęcie z kamery stołu, z kopii
   na hubie) albo `file:<id>` (plik projektu na hubie: wgrane zdjęcie — nowy rodzaj `image` — albo rysunek
   `hlbb`). Ustawia się ją z kafelka zdjęcia, z karty `hlbb` albo z okienka po kliknięciu miniatury obok
   nazwy projektu („Wgraj zdjęcie okładki” — na telefonie otwiera aparat).
6. **Bez wybranej okładki** hub pokazuje pierwsze zdjęcie z kamery dołączone do projektu, a bez niego rysunek
   płytki w PNG. Hub nie rysuje SVG na serwerze: sam SVG nie jest okładką zastępczą; wybrany ręcznie jest
   wysyłany bez zmian.
7. Miniatury (ok. 480 px, JPEG) robi hub na żądanie (Pillow); adres w danych projektu (`cover_url`) zmienia się
   razem z okładką, więc przeglądarka nie pokazuje starej. Usunięcie pliku albo odpięcie zdjęcia, które było
   okładką, kasuje wybór — wraca okładka zastępcza.

**Konsekwencje.** Tabela `project` dalej nie jest w historii (jak od migracji 6), więc zmiana okładki nie ma
„cofnij”; pliki (`media`) mają, a cofnięcie wgrania zdjęcia okładki zostawia okładkę zastępczą. Nowe rodzaje
plików: `drawing`, `circuit`, `image`. `montaz.html` otwiera się z huba w nowej karcie, jak każdy plik
w trybie podglądu.

## ADR-036 — Podobną część rozstrzyga człowiek na ekranie zatwierdzania

**Data:** 2026-11-17 · **Status:** Przyjęty (Piotr, 2026-11-17, punkt A poprawek) · **Zmienia:** ADR-021, punkt „Deduplikację rozstrzyga agent”

**Kontekst.** Gniazdo HDMI z odzysku (P683) nie dało się zatwierdzić: w bazie jest #689 „Gniazdo HDMI
typ A (żeńskie, do druku)”, podobne, ale nie takie samo. Serwer odmawiał (409) i kazał prosić agenta
o ponowne rozpoznanie, a ekran pokazywał sam numer błędu. Przy stole to ślepa uliczka: człowiek trzyma
rzecz w ręku i jako jedyny wie, czy to ta sama część.

**Decyzja.** Gdy zatwierdzenie trafia na części podobne, serwer odpowiada 409 z listą kandydatów
(`similar`: numer, nazwa), a karta pokazuje przyciski „to ta sama część (#id)” dla każdego kandydata
i „to nowa część”. Wybór idzie tym samym `POST /api/proposals/{id}/approve` z treścią
`{"merge_into": "<ref>"}` albo `{"force_new": true}` — dalej pracuje ten sam `IntakeCommitter`,
bez drugiej ścieżki zapisu. Agent nadal może rozstrzygać sam przy propozycji (`merge_into`/`force_new`
w treści propozycji); ekran jest drogą zapasową, nie zamiast.

**Konsekwencje.** Decyzja z ADR-021, że na telefonie nie da się uczciwie porównać dwóch rekordów, zostaje
złagodzona: karta pokazuje nazwy i numery kandydatów, a człowiek ma rzecz przed sobą.

## ADR-037 — Kreator pudełek: siatka wierszy i kolumn, łączenie przegródek

**Data:** 2026-11-17 · **Status:** Przyjęty (Piotr, 2026-11-17, punkty B i C poprawek)

**Kontekst.** Pudełko w hubie rysowało tyle przegródek, ile było już założonych miejsc, w liczbie kolumn
zgadywanej z ich liczby. Niewypełnione pudełko wyglądało jak kawałek pudełka, a organizer z przegródkami
różnej wielkości nie dał się opisać wcale. Przy odkładaniu z odzysku nie dało się założyć nowego pudełka.

**Decyzja.**

1. **Układ pudełka zapisany w pudełku** — nowa kolumna `location.layout` (migracja 10), JSON
   `{"rows": R, "cols": C, "cells": [{"n": 1, "r": 0, "c": 0, "h": 1, "w": 2}, …]}`. Każda pozycja
   `cells` to jedna przegródka: prostokąt od wiersza `r`, kolumny `c`, wysoki na `h`, szeroki na `w`
   komórek. Pudełko bez układu rysuje się jak dotąd.
2. **Kreator pyta przy każdym pudełku o liczbę wierszy i kolumn**, potem pokazuje siatkę, w której
   kliknięcie ścianki między dwiema przegródkami ją usuwa (łączy przegródki). Połączenie musi dać prostokąt —
   tak wyglądają przegródki w organizerach i tylko taki kształt da się narysować w siatce. Kliknięcie
   usuniętej ścianki rozdziela przegródkę z powrotem na pojedyncze komórki.
3. **Numer przegródki = numer jej pierwszej komórki** liczony wierszami od 1 (`01`, `02`, …). Połączenie
   nie przesuwa pozostałych numerów, więc etykiety na pudełku zostają ważne. Każda przegródka to miejsce
   (`location`) pod pudełkiem, nazwane tym numerem; układ 1×1 nie zakłada przegródek.
4. **Kreator na istniejącym pudełku** zakłada brakujące przegródki i usuwa te, które zniknęły, ale **tylko
   puste** (bez części i bez pudełek w środku). Gdy w znikającej przegródce coś leży, zapis jest odrzucany
   z listą zajętych przegródek. Ruchome przegródki: na razie przez ponowne uruchomienie kreatora.
5. **„Odłóż → inne pudełko → nowe pudełko”** otwiera kreator; po zapisie ta sama siatka służy do wskazania
   przegródki, do której trafia sztuka (albo całe pudełko).
6. **Pudełka odzysku** (`P1-07`, ustawienia `recovery_boxes`) zostają przy liczbie przegródek z ustawień:
   ich numeracja musi być ciągła, bo „pierwsza wolna” liczy się po kolei. Hub rysuje je teraz w pełnej
   siatce z ustawień, także przegródki jeszcze niezałożone w bazie. Łączenia przegródek odzysku nie ma.

**Konsekwencje.** `location` jest w historii, więc migracja odbudowuje jej wyzwalacze, a zmiana układu
i usunięcie przegródki mają „Cofnij”. Magazyn Part-DB (`PartDbStore`) układu nie obsługuje — jest już tylko
kopią z dnia przełączenia.

---

## ADR-038 — Plan sortowania od asystenta, wkładanie do przegródki i całej grupy ze zdjęcia

**Data:** 2026-11-17 · **Status:** Przyjęty (Piotr, 2026-11-17: „buduj, będziemy sprawdzać")

**Kontekst.** W magazynie leży ~630 pozycji bez pudełka. Tryb sortowania (`#/sort`) pozwala wybrać
pudełko i stukać części, ale człowiek musi sam wymyślić, co gdzie trafia, i przejrzeć całą kupkę.
Jedno zdjęcie opakowania (np. zestaw rezystorów, intake #77) daje kilkanaście–kilkadziesiąt części,
które fizycznie leżą razem, a trzeba je wkładać po jednej. Gotowe zestawy w pudełkach (kondensatory,
złącza) nie wymagają przekładania — trzeba tylko w bazie powiedzieć, że ich zawartość tam leży.

**Decyzja.**

1. **Plan rozłożenia to propozycja, nie zapis stanu.** Nowa tabela `placement` (migracja 11):
   część → pudełko docelowe + jedno zdanie powodu. Jedna propozycja na część. Plan nie rusza `stock`,
   więc nie jest w historii; o tym, gdzie część leży, nadal decyduje człowiek przy stole.
2. **Plan pisze asystent narzędziem MCP `plan_placement`.** Najpierw istniejące pudełka; nowe tylko jako
   propozycja (pkt 8) — asystent nadal nie zakłada pojemników (ADR-022). Propozycja dla części, która już leży w pudełku, jest pomijana.
3. **Tryb sortowania pokazuje plan pudełkami**: „M05 TRANZYSTORY NPN — 14 do włożenia”. Wybór pudełka
   zawęża listę do jego propozycji; reszta kupki („bez planu”) zostaje jak dotąd.
4. **Włożenie do pudełka z przegródkami pyta o przegródkę** (siatka z kreatora, ADR-037); pudełko bez
   przegródek przyjmuje część od razu. Włożenie zdejmuje propozycję. „Nie tu” odrzuca propozycję.
5. **Grupa ze zdjęcia**: części, których zdjęcie pochodzi z tej samej pozycji kolejki
   (`/api/intake/<id>/photo`), tworzą grupę. Przy części z grupy jest „Włóż całą grupę (N)” — wszystkie
   luźne części grupy idą do tego samego miejsca jednym ruchem.
6. **Gotowy zestaw = pudełko**, do którego asystent planuje pasujące części; „Włóż wszystkie” przy
   pudełku bez przegródek zatwierdza całą listę naraz, a odrzucone wcześniej pozycje do niej nie wchodzą.
7. **Kod pudełka z pierwszego słowa**: nazwa zaczynająca się od kodu w postaci litery i cyfr
   (`M07 TRANZYSTORY NPN`) daje kod `M07`. Dotąd kod brał się z ostatniego słowa (`Kuweta A1` → `A1`)
   i ta zasada zostaje dla pozostałych nazw.

8. **Propozycja nowego pudełka** (uzupełnienie po pierwszym użyciu, Piotr 2026-11-17). Gdy żadne pudełko
   nie pasuje, asystent podaje nazwę nowego dla rodziny części (migracja 12: `location_id` NULL +
   `box_name`). Asystent nadal nic nie zakłada. Hub pokazuje „Załóż pudełko” dopiero, gdy na to samo nowe
   pudełko czeka **co najmniej 5 części** (`MIN_NEW_BOX`); mniej = podpowiedź „lepiej do istniejącego”,
   żeby nie powstawały pudełka z jedną częścią. Po założeniu pudełka o tej nazwie propozycje same się do
   niego przepinają.
9. **Podpowiedź z rozpoznania zostaje.** `box_hint`, który asystent podaje przy `intake_propose`, po
   zatwierdzeniu staje się propozycją dla części, która została luzem. Karta luźnej części pokazuje
   „Asystent proponuje: …” z przyciskiem „Włóż do …” (z wyborem przegródki) albo „Załóż pudełko …”.
   Wcześniejsze zatwierdzenia uzupełnia jednorazowo `scripts/backfill_placements.py`.
10. **Okno wyboru pudełka pokazuje same pudełka**, bez przegródek; przegródkę wskazuje się w następnym
    kroku na siatce (karta części, dodawanie ręczne, tryb sortowania).

11. **Pudełko „pełne”** (Piotr 2026-11-17): przełącznik na karcie pudełka, kolumna `location.full`
    (migracja 13, w historii). Do pełnego pudełka i jego przegródek asystent nie planuje nic nowego —
    `plan_placement` pomija takie pozycje z adnotacją, a lista pudełek dla `box_hint` ich nie zawiera.
    Człowiek nadal może tam włożyć, co chce.

12. **Cofnięcie w trybie sortowania i legenda kodów** (Piotr 2026-11-17). Włożenie (pojedyncze, grupa,
    zaznaczone) to jedna operacja w historii; komunikat po włożeniu ma „Cofnij”. Propozycja nie jest
    już kasowana przy włożeniu — ekrany i tak czytają ją tylko dla luźnych części, więc po cofnięciu
    część wraca z planem. Znaczenie liter kodów (M, D, T…) to ustawienie magazynu `box_codes`
    (Ustawienia → Magazyn), pokazywane jako legenda na ekranach Pudełka i Sortowanie.

13. **Jeden sposób wyboru pudełka na wszystkich ekranach** (Piotr 2026-11-17): zawsze to samo okno —
    szukaj → pudełko → przegródka (siatka), „Nowe pudełko” przez kreator i powrót do tego, co się
    robiło; w formularzach jedno pole „pudełko” (kod + ścieżka, „Wybierz/Zmień”, ✕). Całe pudełko
    bez przegródki wybiera się celowo tylko w trybie sortowania, zmianie planu i przenoszeniu pudełek.
14. **Pudełko w pudełku**: „Włóż do innego pudełka” na karcie pudełka (np. torebka T do kartonu K).
    Kod idzie za ścieżką (`K01/T03`), więc propozycja „T03” od razu mówi, w którym kartonie szukać.

**Konsekwencje.** Magazyn Part-DB (`PartDbStore`) planu nie obsługuje (jest tylko kopią). Propozycja
dla części, która trafiła do pudełka inną drogą (karta, przeciąganie), przestaje się wyświetlać,
bo ekran pokazuje tylko luźne części; usuwa ją dopiero kolejne włożenie albo nowy plan.

---

## ADR-039 — Drugi silnik rozpoznawania: sam hub przez API Claude; „Rozpoznaj” budzi od razu

**Data:** 2026-11-17 · **Status:** Przyjęty (Piotr, 2026-11-17) · **Rozszerza ADR-031**

**Kontekst.** Rozpoznawanie zdjęć robi asystent na komputerze użytkownika (Claude Code na subskrypcji,
ADR-031). Przycisk „Rozpoznaj” tylko oznaczał pozycję, a przebieg czekał na harmonogram (co 60 min).
Piotr ma też klucz API Anthropic i chce wybierać w ustawieniach, czym rozpoznawać.

**Decyzja.**

1. **„Rozpoznaj” budzi asystenta od razu** (to samo co „Uruchom teraz”), harmonogram zostaje dla
   zaległości. Kto nie chce przebiegów godzinowych, wyłącza rodzaj „rozpoznawanie” w harmonogramie —
   przycisk działa dalej.
2. **Silnik rozpoznawania do wyboru** (Ustawienia → Asystent): `agent` (komputer, subskrypcja) albo
   `api` (sam hub). Silnik API to pętla narzędzi Messages API na serwerze huba, z tymi samymi
   narzędziami (`intake_pending`, `intake_zoom`, `intake_propose`, `list_categories`, `search_parts`,
   `part_details` — wywoływane jako funkcje `mcp_server`) i tą samą instrukcją
   (`scripts/recognize_requested.md`). Pisze tylko propozycje; zatwierdza człowiek, jak dotąd.
3. **Model domyślny: Sonnet** (`claude-sonnet-5-5`, zmienialny w ustawieniach) — ADR-005: to percepcja.
4. **Klucz w osobnym pliku** `<data>/secrets/anthropic.key` (600) albo w zmiennej `ANTHROPIC_API_KEY`;
   nie w `settings.json`, nie w historii, ekran dostaje tylko cztery ostatnie znaki. Plik jest objęty
   kopią katalogu `data/` — tak samo jak inne dane huba.
5. Przebieg API ma w dzienniku stanowisko `api` i liczbę tokenów; limity „ile naraz” i „na dobę”
   z harmonogramu obowiązują dla przebiegów z harmonogramu.
6. **Uzupełnienie (Piotr, 2026-11-17): silnik dotyczy wszystkich zadań**, nie tylko rozpoznawania.
   Silnik API odtwarza stanowisko 1:1 — ta sama instrukcja zadań (`take_jobs` → praca → `finish_job`)
   i te same wąskie zestawy narzędzi na rodzaj (rozpoznawanie, ocena, dane od dostawców, szkice
   projektów). Opisy pinów zostają na komputerze, bo potrzebują internetu. **Przycisk na silniku API
   nie podlega dziennemu limitowi** — limit chroni subskrypcję, a tokeny API człowiek płaci świadomie.

**Odrzucone.** *Managed Agents* — narzędzia i dane są na hubie, a i tak potrzebna by była własna pętla
na narzędzia huba. *Klucz w ustawieniach huba (baza)* — trafiłby do historii zmian i eksportu.

---

## ADR-040 — Etykiety torebek: druk z karty części przez sterownik stanowiska

**Data:** 2026-11-18. **Status:** przyjęte. Spec: `docs/superpowers/specs/2026-11-18-etykiety-torebek-design.md`.

**Kontekst.** Agent podaje listę części do zebrania; Piotr chce szybciej znajdować torebki i mieć pewność,
że wziął wszystko. Numery P pisane ręcznie bywają nieczytelne. Kupiona drukarka: Brother QL-700 (USB) przy
`192.0.2.170` — tańsza od QL-810W, a USB nie jest problemem, bo przy `192.0.2.170` działa już program stanowiska.

**Decyzja.**
1. **Hub renderuje etykietę** (PNG 1-bit, `bom_agent/labels.py`): duży `#id`, kategoria, nazwa, do 3 parametrów,
   miejsce `M07/03`, stary numer P, notatka i **kod QR ok. 13 mm** z adresem karty
   `https://hobbylab.example.com/hub/#/part/<id>` (`HUB_PUBLIC_URL`). Obraz poziomy: wysokość = szerokość
   taśmy (12/29/62 mm → 106/306/696 px), długość rośnie z tekstem.
2. **Druk przez sterownik `printer` w `hobbylab-bench`** (ten sam most co kamera i tester, ADR-030):
   `brother_ql_next`, backend `linux_kernel`, urządzenie `/dev/usb/lpN` szukane po `idVendor 04f9` przy każdym druku.
3. **Okno na karcie części** z podglądem, który jest tym samym obrazem co wydruk; poprawki tekstów dotyczą tylko
   tego wydruku. Po udanym druku część dostaje znacznik `part_label` (szablon, czas).
4. **Kod QR zamiast kodu kreskowego** — aparat telefonu sam nie czyta Code 128 (próba 2026-11-18, zdjęcie Z297).
5. **Numer P zostaje** jako tymczasowy znacznik torebki czekającej na rozpoznanie (Piotr pisze go przy zdjęciu);
   na wydrukowanej etykiecie rządzi `#id`.

**Odrzucone.** PDF i okno drukowania przeglądarki (klikanie przy każdej etykiecie); kod kreskowy (j.w.);
drukarka sieciowa QL-810W (droższa, a USB przy `192.0.2.170` i tak jest obsłużone).

**Konsekwencje.** Druk działa tylko przy włączonym `192.0.2.170` z działającym `hobbylab-bench`. Na `192.0.2.170` potrzebna reguła
udev (`60-brother-ql.rules`) i `brother_ql_next` dla systemowego `python3`. Przycisk „Editor Lite” musi być wyłączony.

## ADR-041 — Sztuki: opcjonalny poziom pod częścią; tester akumulatorów jako sterownik stanowiska

**Data:** 2026-11-18. **Status:** przyjęte (Piotr: zgoda na sztuki, potem „akceptuję, rób” dla etapu 14).
Plan: `docs/PLAN.md`, „Etap 14”.

**Kontekst.** Piotr zmierzył ręcznie na Atorch DL24P siedem ogniw 18650 z odzysku i numerował je markerem
(#1–#7). Baza zna część i stan (ile sztuk gdzie leży), a pomiar przypina do części, więc nie da się zapisać,
że 1630 mAh ma konkretne ogniwo. Piotr chce testować akumulatory z huba i przypisywać testy do pozycji w bazie,
także jako użytkownik bez wiedzy o akumulatorach.

**Decyzja.**
1. **Tabela `unit`** — sztuka pod częścią: numer, stan, miejsce (`stock_id`), notatka; `measurement.unit_id`
   opcjonalne. Sztuki są opcjonalne: część bez sztuk działa jak dotąd.
2. **Numer sztuki = litera + liczba** (`A1`, `A2`… dla akumulatorów, `S…` dla reszty), unikalny w hubie. Samo `#5`
   koliduje z numerem części `#id`, a `P…` to torebki.
3. **Tester akumulatorów to sterownik `battery` w `hobbylab-bench`** (ADR-030), ekran rysuje hub. DL24 rozpoznawany
   po odpowiedzi protokołu, nie po porcie, bo przy stole jest kilka urządzeń CH340.
4. **Ładowanie (zasilacz Riden) poza tą decyzją** — osobna rozmowa i osobna decyzja.

**Odrzucone.** Każde ogniwo jako osobna część (zaśmieca magazyn, psuje liczenie „ile mam 18650”); każde ogniwo
jako osobny wpis `stock` (stan to „kupka w miejscu”, nie egzemplarz); osobna usługa testera obok stanowiska
(wracałyby problemy, które ADR-030 rozwiązał).

**Konsekwencje.** Migracja bazy i nowe narzędzia MCP; instrukcje bazowe agenta dostają akapit o sztukach.
Test pojemności działa tylko przy włączonym `192.0.2.170` z `hobbylab-bench`; trwa godzinami, więc przebieg zbiera
stanowisko, a hub dostaje wynik.

## ADR-042 — Zamówienie ze sklepu do magazynu z pliku: PDF albo zrzut ekranu czyta agent

**Data:** 2026-11-19. **Status:** przyjęte (Piotr: „wrzucanie screena z zamówieniem jako pliku lub faktury PDF
z pozycjami, agent rozpoznaje i pyta”, potem „wdrażaj”).

**Kontekst.** Części zamówione w TME, LCSC i Mouserze trzeba było wpisywać ręcznie albo fotografować torebka po
torebce. Paczka z LCSC to dziesiątki pozycji (lista pakowania z 2026-11-19: 94 pozycje, 4765 sztuk, 12 stron).
Rozważone trzy wejścia: API sklepów, automatyczne czytanie poczty, plik wrzucony do huba.

**Decyzja.**
1. **Nowy rodzaj pozycji kolejki: `order`** — dokument zamówienia (faktura, lista pakowania, potwierdzenie) jako
   PDF albo obraz. Wrzucany w hubie przyciskiem „Zamówienie”; rozpoznanie zlecane od razu.
2. **Czyta agent, ten sam co przy zdjęciach (Sonnet).** Z PDF-a serwer podaje agentowi warstwę tekstową stron
   (`pypdfium2`), a stronę bez tekstu (skan) — jako obraz. Zrzut ekranu idzie jako obraz. Zmierzone 2026-11-19 na
   liście pakowania LCSC: Sonnet bez błędu w obu wariantach (94/94 pozycje, 0 błędów na 376 polach: numer LCSC,
   symbol producenta, ilość zamówiona i wysłana).
3. **Jedna propozycja na pozycję zamówienia**, z polami sklepu: `supplier`, `supplier_part_number`, `price`,
   `currency`. Zatwierdza człowiek na zwykłych kartach (ADR-021), także „zatwierdź wszystkie”.
4. **Sprawdzenie w katalogu przy propozycji.** Dla TME, LCSC i Mousera serwer szuka numeru sklepu w katalogu i
   porównuje symbol producenta. Karta mówi „zgodne z katalogiem” albo „sprawdź”, więc człowiek patrzy tylko na
   wątpliwe wiersze. Odczyt ze zrzutu może pomylić znak; to sprawdzenie go łapie.
5. **Po zatwierdzeniu** część powstaje albo dostaje stan jak przy zdjęciu (deduplikacja ADR-019), stan bez
   pudełka (trafia do planu sortowania, ADR-038) i z **własnym numerem torebki `P` na każdą pozycję** — każda
   torebka z paczki to osobny pojemnik. Do części dopisuje się oferta (sklep, numer, link, cena), a nowa część
   dostaje z katalogu zdjęcie, notę katalogową i parametry.
6. **Numer zamówienia jest zapamiętany.** Drugi dokument z tym samym numerem nie dostaje propozycji — to obrona
   przed podwojeniem stanu, gdy ta sama faktura trafi do huba dwa razy.

**Odrzucone.**
- *API sklepów* — historię zamówień udostępnia tylko Mouser; TME i LCSC nie. Trzy integracje, z których pewna jedna.
- *Automatyczne czytanie skrzynki pocztowej przez hub* — decyzja Piotra: hub nie dostaje dostępu do poczty.
  Agent w rozmowie może z niej skorzystać na wyraźną prośbę, ale to nie jest funkcja huba.
- *Własny parser faktur każdego sklepu* — każdy sklep ma inny układ i zmienia go bez uprzedzenia; agent czyta
  dowolny układ, także sklepów bez API.
- *Stan „zamówione, w drodze”* — odłożone. Do huba trafia dokument paczki, która przyszła; gdy pojawi się potrzeba
  wpisywania zamówień przed dostawą, osobna decyzja.

**Konsekwencje.** Migracja 12 kolejki (przebudowa `intake_item`: rodzaj `order`, kolumna `order_ref`). Nowa
zależność `pypdfium2` (licencja BSD/Apache, bez programów systemowych). Non-goal „zamówień i faktur” w
`01-wizja.md` zawężony: nadal nie prowadzimy księgowości ani zamówień, ale dokument zamówienia jest wejściem do
magazynu. Instrukcje bazowe agenta dostają akapit o zamówieniach.

---

## ADR-043 — Pojemnik zbiorczy na torebki: litera kodu mówi, jak się do niego wkłada

**Data:** 2026-11-20. **Status:** przyjęte (Piotr: „wdrażaj co ustaliliśmy i zobaczymy, jak działa w praktyce”).
Spec: `docs/superpowers/specs/2026-11-20-pojemnik-zbiorczy-design.md`.

**Kontekst.** Karton (K01) mieści torebki, każda z innym typem części. Hub przy wkładaniu znał tylko dwa
przypadki: pudełko z przegródkami (pyta o przegródkę) i bez (przyjmuje od razu). Przy kartonie trzeba wiedzieć,
której torebki w nim szukać. Jedna torebka = jeden numer `#` = jeden typ części (Piotr, 2026-11-20); liczba sztuk
w torebce to ilość na karcie części.

**Decyzja.**
1. **Litera kodu ma rodzaj** w ustawieniu `box_codes` (Ustawienia → Magazyn): pole `bags: true` = pojemnik
   zbiorczy na torebki. Rodzaj wynika z litery, więc nowy karton K03 działa od razu, bez ustawiania pudełka.
   Litera to wszystkie litery na początku ostatniego członu kodu (`SD04` → `SD`, `K01/T03` → `T`).
2. **Torebka to nie osobne miejsce**, tylko część z wydrukowaną etykietą (`#id` + kod QR, ADR-040). Nie powstaje
   nowa tabela ani numeracja; numer P zostaje numerem tymczasowym sprzed rozpoznania.
3. **Wkładanie do pojemnika zbiorczego** nie pokazuje siatki przegródek. Po włożeniu z karty części, gdy część nie
   ma jeszcze wydrukowanej etykiety, hub proponuje wydruk — luźna torebka bez numeru w kartonie jest nie do
   znalezienia.
4. **Wyświetlanie:** karta części pokazuje `K01 → torebka #770`; ekran pojemnika zbiorczego pokazuje listę torebek
   po numerach `#` zamiast siatki.

**Odrzucone.** *Torebka jako osobne miejsce (T23) pod kartonem* — dublowałaby numer `#`, a w torebce zawsze leży
jeden typ części. *Rodzaj ustawiany przy każdym pudełku* — każdy nowy karton trzeba by pamiętać ustawić.
*Osobny rodzaj „bez podziału”* — zachowanie pudełek bez przegródek już tak wygląda, nie trzeba go nazywać.

**Konsekwencje.** Zmiana tylko w ustawieniu (JSON) i na ekranach; bez migracji bazy.

---

## ADR-044 — Działy nad kategoriami i rzecz, która zawiera inne rzeczy

**Data:** 2026-11-23. **Status:** przyjęte (Piotr: „dobry pomysł”, po rozpisce kroków „możesz wdrażać”).

**Kontekst.** Magazyn znał tylko części elektroniczne. Piotr ma też narzędzia (mierniki, oscyloskop, zasilacz),
które nie są „stanem do zużycia”, ale agent powinien wiedzieć, czym warsztat dysponuje. Ma też elektronikę
modelarską: złożone drony (CineLog 35: kontroler lotu, kamera DJI, odbiornik, silniki, czasem GPS), gotowe
modele (dron DJI) i luźne rzeczy (silnik, sterownik, kamera). Nie pasuje to między kondensatory i diody.
Wymóg Piotra: pomysł nie może pasować tylko do dronów, bo hobby bywają różne.

**Decyzja.**
1. **Dział (`section`) to grupa kategorii.** Każda kategoria należy do działu (własny wpis albo dziedziczony po
   kategorii nadrzędnej; bez wpisu — pierwszy dział). Część nie ma własnego pola działu: jej dział wynika
   z kategorii, więc agent przy dodawaniu ze zdjęcia wybiera dział, wybierając kategorię.
2. **Działy zakłada użytkownik** (Ustawienia). Na start trzy: Części, Narzędzia, Modele. Dział ma dwie cechy:
   `mode` — `quantity` (liczy się ilość) albo `capability` (liczy się, co rzecz potrafi), oraz `for_projects` —
   czy rzeczy z działu są stanem, z którego projekt może brać.
3. **Rzecz może zawierać inne rzeczy.** Wpis stanu (`stock`) leży w pudełku **albo w innej rzeczy**
   (`stock.host_part_id`). Model złożony, model gotowy i luźna rzecz to ta sama karta; różni je tylko to, czy
   coś w niej siedzi. Zamontowanie i wyjęcie to przeniesienie wpisu stanu, z historią i cofaniem.
4. **Zawartość można wpisać skrótowo** — linijka tekstu przy rzeczy (`part_content`), bez osobnej karty.
   Linijka staje się kartą dopiero wtedy, gdy rzecz się wyjmuje.
5. **Zamontowane nie jest wolne.** Sprawdzanie listy części i zrzut stanu odróżniają „w pudełku” od
   „zamontowane w …”; zamontowanych sztuk nie dolicza się do stanu dostępnego dla projektu.
6. **Narzędzia dla agenta:** osobne narzędzie MCP z listą tego, czym warsztat dysponuje (nazwa, możliwości,
   miejsce). Rzeczy z działu bez `for_projects` nie są proponowane jako części do projektu.
7. **Dla reszty kodu miejsce „w rzeczy” wygląda jak miejsce.** `Stock.location` dostaje odnośnik bez numeru
   pudełka, ale z nazwą rzeczy-gospodarza, więc każde „gdzie leży” pokazuje „w: CineLog 35”, a plan sortowania
   nie uznaje takich sztuk za luźne.

**Odrzucone.**
- *Osobna baza albo osobna tabela modeli* — zdjęcia, miejsca, szukanie, etykiety i dodawanie ze zdjęć trzeba by
  zbudować drugi raz.
- *Model jako projekt* — projekt to rzecz, którą się buduje, z listą potrzeb; model to rzecz, którą się ma.
  Zmieszanie psuje „co mogę zbudować”.
- *Model jako pudełko (`location`)* — lista pudełek jest czytana w około trzydziestu miejscach (etykiety, plan
  sortowania, kreator pudełek, odzysk); pseudo-pudełka trzeba by odfiltrowywać w każdym.
- *Dział jako pole części* — dwa źródła prawdy (kategoria i dział) rozjeżdżałyby się przy każdej zmianie kategorii.
- *Sztywna lista działów (części / narzędzia / drony)* — nie pasuje do innych hobby ani do produktu dla obcych ludzi.

**Konsekwencje.** Migracja 18 bazy magazynu: tabele `section` i `part_content`, kolumny `category.section_id`
i `stock.host_part_id`; kategorie „Narzędzia pomiarowe” i „Narzędzia” trafiają do działu Narzędzia. Typy
`Section`, `Content`; dział na `Part` i `Category`. Zmiany tylko w nowym wyglądzie (`/hub/`); stary Warsztat
pokazuje wszystko po staremu. Akumulatory modelarskie korzystają ze sztuk i testera (ADR-041) bez zmian.
Plan: etap 15 w `PLAN.md`.

**Uzupełnienia z 2026-11-23 (po pierwszym użyciu przez Piotra).**
- **Możliwości narzędzia to jedno pole tekstowe**, jedna możliwość w linii (parametr tekstowy „Możliwości”); pisze je
  człowiek na karcie i agent narzędziem `tool_capabilities`, które domyślnie tylko dopisuje brakujące linie.
- **Sztuki poza działem Części są proponowane wprost** na karcie („Ponumeruj wszystkie N”), bo cztery odbiorniki to
  cztery rzeczy z własnym stanem.
- **Rozpoznawanie wybiera najpierw dział.** Nagłówek partii podaje kategorie i pudełka według działów; nową kategorię
  agent pisze jako „Dział → Kategoria” i hub zakłada ją w tym dziale.
- **Pudełko jest dla jednego działu** (migracja 19, `location.section_id`): ustawione na pudełku, odziedziczone po
  pudełku nadrzędnym, a bez tego odczytane z tego, co w nim leży; puste i nieopisane pasuje do każdego. Hub sam
  pilnuje, żeby propozycja pudełka nie przekraczała działu — przy `intake_propose`, „Zaproponuj miejsca jeszcze raz”,
  w planie sortowania i w „Zapytaj asystenta o pudełko”. Nie polegamy tu na ocenie modelu.

---

## ADR-045 — Wspólne okna wyboru w nowym interfejsie (zdjęcie, część, kategoria, miejsce)

**Data:** 2026-11-26. **Status:** przyjęte w ramach etapu 4 planu `docs/PLAN-WDROZENIA-2026-11.md` (plan
zaakceptowany przez Piotra 2026-11-24; zasada Piotra: wcześniejsze decyzje nie są argumentem przeciw lepszemu
rozwiązaniu, ale dokumentacja ma zostać prawdziwa). Dotyczy tylko nowego interfejsu `pwa/hub2/`; stary `/hub/`
działa według dotychczasowych decyzji aż do przełączenia (etap 10).

**Kontekst.** Te same wybory — skąd wziąć zdjęcie, którą część wskazać, jaka kategoria, gdzie położyć — miały
w interfejsie po kilka kopii, które różniły się wyglądem i zachowaniem (analiza
`docs/analiza-2026-11-24-ujednolicenie-i-przeplywy.md`, punkty A3, A4, A5, B). Etap 4 zastąpił je czterema
wspólnymi oknami na jednym mechanizmie (`pwa/hub2/choose.js`); pełny opis jest w `docs/okna-wyboru-hub2.md`.
Kilka wcześniejszych decyzji mówiło inaczej, więc ten wpis je zmienia.

**Decyzja.**
1. **Okno „skąd zdjęcie” jest jedno i otwiera się zawsze**, także gdy stanowisko z kamerą nie odpowiada — wtedy
   pokazuje aparat urządzenia i plik. *Zmienia ADR-025* („bez Kadru arkusza nie ma”).
2. **Kolejność źródeł zdjęcia jest stała** (kamera stołu, zdjęcia stołu, aparat urządzenia, plik); ostatnio
   używana kamera ma dopisek „ostatnio”, ale nie zmienia miejsca. Powód: przycisk nie przeskakuje pod palcem.
   *Zmienia ADR-025* („ostatnio wybrane źródło jest na górze”).
3. **Zdjęcie zrobione wcześniej kamerą stołu można przypiąć wszędzie tam, gdzie przypina się zdjęcie.** Strona
   pobiera czysty oryginał (bez siatki i numeru) i wysyła go tą samą drogą co plik z dysku; zdjęcie staje się
   kopią. Wyjątek: zdjęcia projektu pozostają numerem „Z14” (ADR-032).
4. **Przegródkę wskazuje się w tym samym oknie co pudełko** — siatka przegródek rozwija się pod wierszem
   pudełka. *Zmienia ADR-038 pkt 10* („okno wyboru pudełka pokazuje same pudełka; przegródkę wskazuje się
   w następnym kroku”). W trybie sortowania wybór pudełka to nadal jedno dotknięcie, a przegródkę wybiera się
   potem dla każdej części.
5. **Nowe pudełko powstaje wyłącznie w kreatorze** — także wtedy, gdy propozycja brzmi „nowe pudełko NAZWA”
   (Odzysk, „Do dodania”); kreator otwiera się z tą nazwą. Po założeniu pudełka z okna miejsca przegródkę
   wskazuje się w oknie miejsca, nie w kreatorze. *Zmienia ADR-037 pkt 5* (krok wyboru przegródki w kreatorze)
   *i ADR-027* (pudełko „nazwane jak kategoria” zakładane po samej nazwie). Serwer nadal przyjmuje `new_name`,
   bo korzysta z niego stary interfejs; nowy go nie wysyła.
6. **Wybór miejsca na karcie „Do dodania” i w Odzysku znaczy to samo: wskazówkę.** Stan magazynu zmienia
   dopiero główny przycisk karty („Zatwierdź…”, „Włóż do …”). Obie karty rysuje ta sama funkcja, a znane
   miejsce stoi przed propozycją asystenta. Wskazówkę i odłożenie da się cofnąć („Cofnij” w dymku).
7. **„Nowa kategoria” w oknie kategorii zakłada kategorię od razu**, także w poprawianiu propozycji. Odrzucona
   potem propozycja może zostawić pustą kategorię (do usunięcia w Ustawieniach). Kategoria zaproponowana przez
   asystenta, której jeszcze nie ma, powstaje jak dotąd — przy zatwierdzeniu.

**Konsekwencje.** Po cofnięciu odłożenia sztuki z Odzysku wraca stan magazynu, ale nie wraca plan asystenta dla
tej części (plan nie jest w Historii, ADR-038) — asystent zaproponuje miejsce ponownie. Zmiana planu sortowania
nie ma „Cofnij”. Po stronie serwera doszło tylko pole `batch` w trzech odpowiedziach (odłożenie sztuki, odłożenie
wielu, przeniesienie pudełka do pudełka).

---

## ADR-046 — Wspólny formularz części, jedna kontrolka ilości i dodanie od razu w nowym interfejsie

**Data:** 2026-11-26. **Status:** przyjęte w ramach etapu 5 planu `docs/PLAN-WDROZENIA-2026-11.md` (plan
zaakceptowany przez Piotra 2026-11-24; zasada Piotra: wcześniejsze decyzje nie są argumentem przeciw lepszemu
rozwiązaniu, ale dokumentacja ma zostać prawdziwa). Dotyczy nowego interfejsu `pwa/hub2/` i dopisków na
serwerze; stary `/hub/` i jego adresy działają według dotychczasowych decyzji aż do przełączenia (etap 10).

**Kontekst.** Pola części miały trzy osobne formularze (ręczne dodawanie, poprawianie propozycji, „Edytuj pola”
na karcie) z różnym zestawem pól, a ilość — kilka różnych kontrolek (analiza
`docs/analiza-2026-11-24-ujednolicenie-i-przeplywy.md`, punkty A1, A2, część 2 pkt 4, 9, 10). Etap 5 zastąpił je
jednym zestawem pól (`pwa/hub2/part-form.js`) i jedną kontrolką ilości (`pwa/hub2/qty.js`); pełny opis jest
w `docs/formularz-czesci-hub2.md`. Kilka wcześniejszych ustaleń mówiło inaczej, więc ten wpis je zmienia.

**Decyzja.**
1. **Nowa część wpisana ręcznie trafia do magazynu od razu, gdy ma nazwę, dział i pudełko**; asystent dostaje
   zlecenie uzupełnienia karty (zadanie `review` z notatką) i robi to później. Gdy któregoś z trzech pól brakuje,
   zostaje dotychczasowa droga: kolejka, propozycja asystenta, zatwierdzenie. *Zmienia „Krok U3” z `docs/PLAN.md`
   (2026-11-16)*, według którego nowa część dodana ręcznie zawsze czekała na weryfikację asystenta.
2. **Dodanie od razu idzie tą samą drogą zapisu co zatwierdzenie propozycji** (`POST /api/hub/parts/direct`
   tworzy pozycję kolejki i propozycję z wpisanych danych i od razu ją zatwierdza). *Doprecyzowuje ADR-021*:
   nadal nic nie trafia do magazynu bez propozycji i zatwierdzenia przez człowieka — zatwierdzeniem jest
   wysłanie formularza. Deduplikacja (ADR-036), numer P, zdjęcia i Historia działają tak samo; przy podobnej
   części propozycja czeka na odpowiedź „to ta sama / to nowa”.
3. **Sam dział bez kategorii → kategoria „Do uporządkowania” w tym dziale**, zakładana przy pierwszym użyciu.
   Powód: część bez kategorii trafiłaby do pierwszego działu, więc narzędzie pokazałoby się jako część.
   *Zmienia ADR-044* w punkcie, że nie ma kategorii zbiorczych; asystent ma w zleceniu przenieść część do
   właściwej kategorii.
4. **Propozycja może nieść pola spoza dotychczasowego ładunku** — producent, obudowa, montaż, link do
   datasheetu i do sklepu — w kluczu `fields`; trafiają do NOWEJ części po zatwierdzeniu. Bez tego klucza
   zatwierdzenie działa jak dotąd (w tym: producent wpisany w propozycji starego interfejsu nadal się nie
   zapisuje — zachowanie sprzed etapu, potwierdzone testem, celowo niezmienione).
5. **Rzecz z kolejki pamięta rodzaj ilości** (dokładna / około / jest): nowa kolumna `qty_kind` (migracja 15)
   i opcjonalne `kind` w `POST /api/intake/{id}/qty`. Ilość zapisuje się jednym „Zapisz”, a nie po każdym
   dotknięciu ±. Bez `kind` adres działa jak dotąd.
6. **Ręczne dodawanie na telefonie to jeden ekran**, rzadkie pola za „Więcej pól”; pięcioetapowy kreator znika.
7. **Piąte wspólne okno wyboru: projekt** („Do projektu…” na karcie części i w „Masz to”). *Uzupełnia ADR-045*
   (cztery okna). Ta sama część dodana drugi raz do projektu zwiększa ilość istniejącej pozycji.
8. **Seria i odzysk przy stole zachowują własne, klawiaturowe wpisywanie ilości** (decyzja 4 planu) — wspólna
   kontrolka ich nie obejmuje.

**Konsekwencje.** Po „Cofnij” dodania od razu znikają część, stan, zdjęcia i ewentualna nowa kategoria „Do
uporządkowania”, ale zlecenie dla asystenta zostaje w kolejce — asystent pomija zlecenie dla części, której
już nie ma. Projekty nie są w Historii, więc „Cofnij” po „Do projektu…” działa tylko z dymka (usuwa pozycję albo
przywraca ilość); projekt założony z okna zostaje. Kategorie „Do uporządkowania” są listą rzeczy do przejrzenia
— jeśli asystent ich nie opróżnia, trzeba to robić ręcznie.

---

## ADR-047 — Miejsce zastępcze bez liczenia kategorii i „Inne miejsce” dla jednej rzeczy

**Data:** 2026-11-26. **Status:** przyjęte w ramach etapu 5 planu `docs/PLAN-WDROZENIA-2026-11.md` (punkty P5.6
i P5.7). Opis reguły, kontrakt API i zadania dla frontu: `docs/okna-wyboru-hub2.md`, sekcja 8.

**Kontekst.** Decyzja z 2026-11-22 (docstring `POST /api/proposals/places`, przycisk „Dobierz miejsca”): czekająca
rzecz, której proponowane pudełko nie ma już miejsca, dostaje pudełko z największą liczbą części tej samej
kategorii, które ma miejsce — **zapisane w miejsce podpowiedzi asystenta**. Na żywym hubie (2026-11-26) dało to
stabilizator impulsowy w „M10 PAMIĘCI” zamiast w pełnym „M04 STABILIZATORY TO-220”, bo oba są „Układami
scalonymi”, a karta nazwała to „propozycją asystenta”. Oryginalna podpowiedź przepadła. Osobno brakowało sposobu,
żeby poprosić o inne miejsce dla jednej rzeczy, gdy proponowana przegródka jest w rzeczywistości zajęta.

**Decyzja.**
1. **Podpowiedź asystenta (`box_hint`) nie jest nadpisywana.** „Dobierz miejsca” tylko sprawdza i liczy: klucze
   `checked`, `moved` (odtąd zawsze 0), `no_room` zostają, dochodzi `with_alternatives`. *Zmienia decyzję z
   2026-11-22.* Dotyczy też pudełka innego działu: przycisk nie zamienia go już na pudełko kategorii.
2. **Zastępstwo liczone przy odczycie, nie zapisywane.** Gdy pudełko asystenta jest pełne, nie istnieje albo jest
   innego działu, karta dostaje `place_alternatives`: powód („M04 pełne”) i najwyżej dwa wiersze — nowe pudełko
   (nazwa od asystenta albo ciąg dalszy pełnego: następny wolny kod tej litery i kolejny numer w nazwie) oraz
   istniejące pudełko, które naprawdę pasuje. Wybrałem liczenie przy odczycie zamiast osobnej kolumny na zastępstwo,
   bo zastępstwo zmienia się z każdym włożeniem i każdym nowym pudełkiem — zapisane szybko by kłamało, a odczyt
   i tak liczy przegródki (decyzja z 2026-11-22).
3. **„Pasuje” znaczy wspólne słowo rodziny w nazwie pudełka** (albo pudełko nazwane samą obudową, ta sama obudowa),
   ten sam dział (ADR-044), wolne miejsce — **nigdy liczba części szerokiej kategorii**. Słowa-worki („moduły”,
   „różne”…) się nie liczą. Gdy nic nie pasuje, wiersza „istniejące” nie ma.
4. **Etykieta mówi, czyje to słowo** (`source`: `assistant`, `continuation`, `related`, `known`). „Propozycja
   asystenta” tylko dla tego, co asystent naprawdę nazwał.
5. **„Inne miejsce” dla jednej rzeczy** w Dodaj i w Odzysku (`POST /api/proposals/{id}/place-alternatives`,
   `POST /api/recovery/lots/{id}/place-alternatives`): następne miejsce z jednej stałej kolejności (miejsce znane
   magazynowi, przegródki pudełka asystenta, nowe pudełko, pasujące pudełka) bez miejsc odrzuconych. Serwer niczego
   nie zapisuje i nie oznacza odrzuconej przegródki jako zajętej; listę odrzuconych trzyma przeglądarka. Wybór
   wiersza idzie dotychczasową drogą zapisu miejsca, więc zatwierdzenie działa bez zmian.

*Zmienia* opis „Dobierz miejsca” z 2026-11-22 i *doprecyzowuje ADR-038 pkt 9* („podpowiedź z rozpoznania
zostaje”): zostaje także wtedy, gdy pudełko się zapełni. Funkcja `box_for_category` zostaje — używa jej jeszcze
sprawdzenie działu przy rozpoznaniu (`fit_box_hint`), co jest otwartym pytaniem w sekcji 8.5.

**Konsekwencje.** Stary interfejs przy pełnym pudełku pokazuje pudełko asystenta z dopiskiem o braku miejsca
(jak dotąd przy `no_room`), a „Dobierz miejsca” nie zgłasza już „nowe pudełko dla n”. Rzeczy nadpisane przed tą
zmianą (np. #824 z „M10 PAMIĘCI”) mają w bazie tylko nadpisaną wartość — oryginału hub nie odzyska, miejsce
wybiera się ręcznie albo przez „Inne miejsce”. Zatwierdzenie rzeczy bez wybranego miejsca działa jak dotąd przy
`no_room`: pudełko oznaczone jako pełne nie staje się planem sortowania (ADR-038 pkt 11), a pudełko tylko bez
wolnych przegródek — staje się (ADR-038 pkt 9).

---

## ADR-048 — Pudełko projektu: pojemnik tymczasowy, który zachowuje miejsce docelowe

**Data:** 2026-11-26. **Status:** przyjęte w ramach punktów P8.12a i P8.13 planu
`docs/PLAN-WDROZENIA-2026-11.md` (opis Piotra z 2026-11-26). Kontrakt API: `docs/pudelko-projektu-hub2.md`.

**Kontekst.** Piotr składa projekt (IC-Tester) z części z kilku zamówień (TME, LCSC, JLCPCB). Paczki wrzuca
do jednego kartonu („K05 KARTON PROJEKTU IC-TESTER”), żeby przy składaniu nie szukać pojedynczych części, a
po złożeniu rozkłada resztę do zwykłych pudełek. Dotąd hub traktował taki karton jak każde pudełko: część
w nim „leży w pudełku”, więc traciła propozycję miejsca (ADR-038: plan jest tylko dla luźnych części,
włożenie zdejmuje propozycję), karton stawał się „znanym miejscem tej samej części” dla następnych dostaw,
wzorem działu i kategorii, a po zapełnieniu — „pełny”.

**Decyzja.**
1. **Oznaczenie na pudełku.** Tabela `project_box` (migracja 22): pudełko → projekt (może być pusty —
   pudełko oznaczone, projekt wybierze się później). Oznacza się pudełko, nie przegródkę; oznaczenie
   obejmuje wszystko w środku. Projekt może mieć kilka pudełek. Poza historią, jak plan sortowania.
2. **Miejsce docelowe zostaje i jest liczone przy odczycie**: ta sama część w zwykłym pudełku, potem
   znane miejsce tej samej nazwy lub układu, potem plan sortowania, inaczej „do ustalenia”. Plan
   (`placement`) obowiązuje więc także dla części, której jedyny stan leży w pudełku projektu: przy
   zatwierdzeniu do pudełka projektu `box_hint` asystenta zostaje zapamiętany. *Rozszerza ADR-038 pkt 4
   i 9*: włożenie luźnej części do pudełka projektu nie zdejmuje propozycji. Osobny warunek
   (`needs_target`) zamiast zmiany `needs_box`, bo `needs_box` wyznacza też, co jest „luzem do
   posortowania”.
3. **Wyjęcie z pudełka projektu nie kasuje planu.** Plan przestaje się liczyć sam, bo część leży
   w zwykłym pudełku (pkt 2). Wybrałem to zamiast kasowania, bo „Cofnij” cofa tylko stan magazynu
   (historia), a plan w historii nie jest: po skasowaniu cofnięta część wróciłaby do kartonu bez celu.
4. **Pudełko projektu nie jest wzorem** przy dobieraniu miejsc dla innych rzeczy (znane miejsce,
   pudełko kategorii, podobne pudełko, ciąg dalszy nazwy, dopasowanie po słowach, „Inne miejsce”,
   Odzysk, lista pudełek dla asystenta), przyjmuje rzeczy każdego działu (ADR-044), a jego zawartość
   nie ustala działu. Nigdy nie jest „pełne”. Wybór człowieka działa zawsze.
5. **Jedno miejsce dla całego zamówienia** (`POST /api/intake/{id}/order-place`): to samo pole
   `payload.location` co wybór na karcie linii, dla wszystkich czekających linii, z cofnięciem przez
   listę poprzednich wartości. `box_hint` linii zostaje — to jej miejsce docelowe.

**Odrzucone.**
- *Kolumna `location.project_id`* — oznaczenie musiałoby wejść do historii pudełek albo wyłamać się z niej;
  osobna tabela niczego w historii nie rusza.
- *Kasowanie planu przy wyjęciu z kartonu* — psuje „Cofnij” (pkt 3).
- *Zapisanie celu przy części (nowa kolumna)* — drugie źródło prawdy obok planu sortowania; cel zmienia się
  z każdym włożeniem, więc liczony przy odczycie nie kłamie (ta sama racja co ADR-047 pkt 2).

**Konsekwencje.** Stary interfejs pokazuje pudełko projektu jak zwykłe (bez „pełne”); plan części
w kartonie widzą tylko nowe ekrany. Magazyn Part-DB pudełek projektu nie obsługuje.

---

## ADR-049 — Zewnętrzni agenci (np. Perplexity) przez osobny adres MCP, własne klucze i propozycje „Tak / Nie”

**Data:** 2026-11-27. **Status:** przyjęte w ramach etapu 8B planu `docs/PLAN-WDROZENIA-2026-11.md`
(P8B.1–P8B.5). Kontrakt: `docs/agenci-zewnetrzni-hub2.md`. **Rozszerza ADR-031** (ten zostaje bez zmian:
`/mcp/` tylko dla sparowanego stanowiska).

**Kontekst.** Piotr chce, żeby Perplexity (konto Pro) uzupełniało dane rzeczy już rozpoznanych: kartę
katalogową, obudowę, producenta, parametry, linki do sklepów, zamienniki. Perplexity łączy się z własnym
serwerem MCP ze swojej chmury (konektor zdalny, Streamable HTTP); w trybie „API Key” wysyła stały
`Authorization: Bearer` — sprawdzone 2026-11-10 na serwerze MCP strony `example.com`.
Dziś `/mcp/` huba wpuszcza tylko klucz stanowiska i ma 42 narzędzia, w tym zapisy do magazynu,
sterowanie testerem i pobieranie dowolnych stron przez serwer. Z internetu cały host jest za Authelią
(2FA), więc i tak jest nieosiągalny (sprawdzone odczytem 2026-11-27: `/mcp/` z adresu spoza LAN → 401).

**Decyzja.**
1. **Osobny adres `/agent-mcp/`** z osobnym serwerem MCP, nie `/mcp/`. Klucz stanowiska tam nie działa,
   klucz agenta nie działa na `/mcp/`. Dzięki temu ewentualne otwarcie na internet (decyzja Piotra na
   `.4`) obejmuje tylko ten adres, a pełny zestaw narzędzi asystenta zostaje zamknięty.
2. **Klucz na agenta** w tabeli `agent_key` (`hub.db`): nazwa, zakres, pierwsze 8 znaków do rozpoznania,
   **skrót SHA-256** (klucz to 32 losowe bajty, więc wolny skrót typu bcrypt nic nie dodaje), data
   utworzenia, ostatniego użycia (zapis najwyżej raz na minutę), odwołania. Pełny klucz pokazany raz.
   Odwołanie działa od następnego żądania. Tylko nagłówek `Authorization: Bearer` — klucz w adresie
   trafiałby do dzienników serwerów pośrednich.
3. **Dwa zakresy**, lista narzędzi wynika z zakresu (dwa osobne serwery MCP pod jednym adresem —
   narzędzia spoza zakresu nie są nawet widoczne):
   * „tylko odczyt” (domyślny): wyszukiwanie, karta części, zrzut stanu, kategorie, narzędzia warsztatu,
     sztuki, projekty, sprawdzenie listy BOM, zdjęcia części, nowa lista `parts_to_complete`;
   * „odczyt i propozycje”: to samo + `propose_part_fix`.
   Nigdy dla zewnętrznych: zlecenia i ich kończenie, kolejka i zatwierdzanie, odzysk, sztuki
   (zapis), montaż, tester (sprzęt), pobieranie stron przez serwer (`read_product_page`, `enrich_part`,
   `record_source` — serwer huba nie może być narzędziem do pobierania cudzych adresów), projekty
   (zapis), oceny, instrukcje asystenta stanowiska.
4. **Zapis zewnętrznego agenta to zawsze propozycja.** `propose_part_fix` tworzy pytanie asystenta
   (mechanizm P8.1, `docs/pytania-asystenta-hub2.md`) z odpowiedziami „Zrób” / „Nie” i nowym rodzajem
   zmiany `card_fix`: pola karty jak `edit_part` + link do karty katalogowej (plik rodzaju „datasheet”)
   + linki do sklepów (oferty) + zamienniki (notatka na karcie). Hub sprawdza zmianę od razu i pokazuje
   swoim tekstem, co się stanie; „Zrób” wykonuje ją jako człowiek, w jednej partii Historii z „Cofnij”.
   `card_fix` nie jest dostępny dla własnego asystenta przez `ask_question` (bez zmian w P8.1).
5. **Historia mówi, kto zaproponował:** partia zmiany ma powód „Propozycja agenta zewnętrznego:
   <nazwa> (klucz <8 znaków>)”, a pytanie ma źródło `ext:<id klucza>`.
6. **Limity:** 120 żądań/min na klucz; ponad 10 złych kluczy w 10 min z jednego adresu → 429;
   najwyżej 50 otwartych propozycji na klucz; `parts_to_complete` po 15 (najwyżej 20) na stronę.

**Odrzucone.**
- *Wydanie zewnętrznym klucza stanowiska* — pełny zapis do magazynu i sterowanie sprzętem.
- *Filtrowanie narzędzi na `/mcp/` po rodzaju klucza* — jeden błąd w filtrze otwiera zapis; osobny
  adres daje też osobną regułę Authelii.
- *OAuth* — Perplexity działa z kluczem w nagłówku; OAuth wymagałby serwera autoryzacji w hubie.
- *Bezpośredni zapis poprawek karty z „Cofnij”* — Piotr chce decydować przed zapisem (P8B.2).

**Konsekwencje.** Działa od razu w LAN (Claude Code, inne programy). Dla Perplexity potrzebna jest
osobna decyzja Piotra na `.4`: reguła Authelii `bypass` tylko dla `^/agent-mcp(/.*)?$` na jednej
domenie — opis i ryzyko w `docs/agenci-zewnetrzni-hub2.md`. Bez niej klucze działają tylko w LAN.

**Zmiana 2026-11-27 (P9.5).** Propozycje zewnętrznych agentów nie trafiają do czatu jako osobne karty
(przy 50 propozycjach czat byłby nimi zawalony — Piotr). Mechanizm zapisu zostaje: to nadal pytania
asystenta, „Zrób” / „Nie” i „Cofnij” idą tym samym endpointem pytań, partia Historii bez zmian. Zmienia się
tylko miejsce pokazania: blok „Propozycja poprawek od <agent>” z zestawieniem było → będzie na karcie części,
w czacie jedna linia na agenta „<agent>: N propozycji poprawek kart → Przejrzyj” z przeglądem po kolei
(Zrób / Nie / Pomiń) oraz filtr „Z propozycją poprawek” na liście magazynu. Nowe odczyty
`GET /api/hub/parts/{id}/fix-proposals` i `GET /api/hub/fix-proposals`; `GET /api/hub/questions` bez zmian
(opcjonalne `exclude=fix_proposals`). Istniejące otwarte propozycje bez migracji. Stary interfejs `/hub/`
dalej pokazuje je jako karty w swoim czacie. Pytania własnego asystenta (`ask_question`) bez zmian.

## ADR-050 — Czat przez program na komputerze (subskrypcja) tym samym przełącznikiem silnika

**Data:** 2026-11-27. **Status:** przyjęte w ramach etapu 9 (P9.1). Projekt:
`docs/czat-stanowisko-mowa-hub2.md` rozdz. 1. **Rozszerza ADR-031 i ADR-039.**

**Kontekst.** Czat (etap 2, 8) działa tylko z silnikiem API: hub sam liczy pętlę narzędzi na
kluczu Piotra. Przy silniku „komputer” (ADR-031) okienko pokazuje „czat wymaga silnika API”.
Piotr chce rozmawiać na subskrypcji, tak jak działają zlecenia na komputerze.

**Decyzja.**
1. Ten sam przełącznik `assistant_engine`: `api` → czat jak dziś, `agent` → tura czatu idzie przez
   gniazdo stanowiska wybranego jako asystent, które uruchamia `claude -p` (wiadomości `chat`,
   `chat_event`, `chat_done`, `chat_stop`).
2. Narzędzia sesja dostaje z **osobnego adresu `/chat-mcp/`** z **kluczem jednej tury** (losowy,
   tylko w pamięci huba, ważny do końca tury, najdłużej 6 min). Tam są tylko narzędzia czatu:
   odczyt (te same funkcje co w czacie API), `propose_action` i `escalate`. Karty „Zrób / Nie”
   tworzy i wykonuje hub tym samym kodem co w czacie API — zasady (odczyt bez pytania, zapis tylko
   przez kartę z „Cofnij”) są w jednym miejscu.
3. Zdarzenia dla interfejsu te same co w czacie API, więc okienko czatu nie ma drugiej ścieżki.
4. Poziomy modeli i przekazanie w górę jak w API (model poziomu jako `--model`); strażnik zdjęć
   i kart „careful” po stronie huba. Limit dzienny w USD nie dotyczy subskrypcji.
5. Przy okazji: przebiegi zleceń z komputera dostają `ask_question` (jak silnik API od etapu 8C).

**Odrzucone.**
- *Klucz stanowiska dla sesji czatu (`/mcp/`)* — dałby sesji czatu wszystkie narzędzia zapisujące
  zleceń; czat zapisuje wyłącznie przez kartę.
- *Karty wyczytywane z tekstu odpowiedzi na końcu tury* — model nie dostaje odpowiedzi „karta
  zrobiona / błąd”, a zła karta po cichu znika; narzędzie daje tę samą pętlę co w API.
- *Sesja Claude Code wznawiana między turami (`--resume`)* — stan rozmowy na dwóch maszynach;
  historia budowana przez hub jest jedna dla obu silników.

**Konsekwencje.** Czat na subskrypcji działa tylko wtedy, gdy komputer z programem jest włączony
i Claude Code zalogowany; okienko mówi wtedy wprost, czego brakuje, i podpowiada silnik API.
Pierwsza odpowiedź jest wolniejsza niż przez API (start `claude -p` i połączenie MCP, kilka sekund).

## ADR-051 — Rozpoznawanie mowy na `192.0.2.170` przez program stanowiska

**Data:** 2026-11-27. **Status:** przyjęte w ramach etapu 9 (P9.2). Projekt:
`docs/czat-stanowisko-mowa-hub2.md` rozdz. 2.

**Kontekst.** Plan (A3) przewidywał Whisper na `192.0.2.170` i mikrofon w czacie. Whisper `:8300` z
`192.0.2.16` już nie istnieje (od 2026-09-16 `192.0.2.16` to węzeł Proxmox, zwykle uśpiony). `192.0.2.170` ma RTX 3060
12 GB z działającą CUDA, ale ufw blokuje ruch przychodzący, a sudo wymaga hasła. Piotr dyktuje,
siedząc przy biurku, więc `192.0.2.170` jest wtedy włączony.

**Decyzja.**
1. Usługa użytkownika `hobbylab-stt` na `192.0.2.170`: `faster-whisper`, model `large-v3-turbo`, GPU
   (`int8_float16`), awaryjnie CPU; własny `venv`, `systemctl --user`, bez sudo.
2. Słucha tylko `127.0.0.1:8310`. Hub dociera do niej **przez istniejące gniazdo programu
   stanowiska** (`req` do sterownika `stt`, jak do kamery) — bez otwierania portu, bez nowego
   klucza, bez zmian na `.4`.
3. Model ładowany przy pierwszym nagraniu, zwalniany po 20 min bezczynności (karta służy też
   pulpitowi, Resolve i ComfyUI).
4. Hub: `POST /api/chat/transcribe`; czat dostaje przycisk mikrofonu, gdy rozpoznawanie jest
   dostępne i przeglądarka pozwala nagrywać (HTTPS). Tekst trafia do pola wiadomości, nie jest
   wysyłany sam.

**Odrzucone.**
- *Whisper na `192.0.2.16`* — nie istnieje, a maszyna śpi poza nocnymi kopiami.
- *Port 8310 otwarty w sieci* — reguła ufw wymaga sudo i nowego uwierzytelnienia; gniazdo stanowiska
  już jest uwierzytelnione.
- *Rozpoznawanie w przeglądarce (Web Speech API)* — Chrome wysyła nagranie do Google, Firefox go
  nie ma; jakość po polsku nieprzewidywalna.
- *Whisper w kontenerze huba na `192.0.2.63`* — bez GPU; `large-v3-turbo` na CPU kontenera byłby za wolny,
  a mniejszy model gorzej rozumie polski.
- *Wczytanie modelu w procesie `hobbylab-bench`* — awaria CUDA położyłaby kamerę i tester.

**Konsekwencje.** Dyktowanie działa, gdy `192.0.2.170` jest włączony; inaczej przycisku nie ma.
Pierwsze nagranie po przerwie czeka na załadowanie modelu.

---

## ADR-052 — Przełączenie: nowy interfejs pod `/hub/`, stary pod `/hub-stary/`, jedną flagą

**Data:** 2026-11-27. **Status:** przyjęte w ramach etapu 10 (P10.2); kod gotowy, **przełączenie
czeka na zgodę Piotra**. Plan: `docs/PLAN-WDROZENIA-2026-11.md`, etap 10.

**Kontekst.** Od etapu 0 nowy interfejs żyje w `pwa/hub2/` pod `/hub2/`, a stary, zamrożony,
w `pwa/hub/` pod `/hub/`. Pod `/hub/` prowadzą: kody QR na etykietach
(`https://hobbylab.example.com/hub/#/part/N`, `#/box/N`, `/U/<sztuka>` →
`/hub/#/unit/<sztuka>`), przekierowanie korzenia domeny w NPM (`location = /` → `/hub/`)
i aplikacja zainstalowana na telefonie (manifest `id`/`scope`/`start_url` = `/hub/`, cel
udostępniania `/hub/share`, service worker `/hub/sw.js` z zasięgiem `/hub/`). Część osób ma też
zakładki do `/hub2/`. Stary interfejs ma zostać na okres próbny, a cofnięcie ma być jednym
krokiem.

**Decyzja.**
1. **Flaga serwera** `HUB_FRONTEND` w `192.0.2.63:/opt/bom/agent/.env`: `old` (domyślnie, stan dzisiejszy)
   albo `new`. Serwer czyta ją przy każdym żądaniu z ustawień; zmiana = edycja `.env` +
   `docker compose up -d` (bez przebudowy obrazu).
2. **Przy `new`:** `/hub/` podaje drzewo `pwa/hub2/` z tymi samymi zasadami pamięci podręcznej co
   `/hub2/` (adresy z wersją `/hub/v<N>/…` na stałe, inna wersja → 404). W `index.html`,
   `manifest.webmanifest` i `cam-window.html` serwer podmienia `/hub2/` na `/hub/` i zdejmuje
   „(new)” z nazwy. Manifest dostaje więc `id` `/hub/` — **ten sam co zainstalowana aplikacja**,
   żeby telefon uznał nowy interfejs za tę samą aplikację. Kod JS nowego interfejsu sam ustala
   swój adres bazowy (`/hub/` albo `/hub2/`), więc nie jest przepisywany w locie. Znaczek „nowy”
   znika, a link „stary interfejs” prowadzi do `/hub-stary/`.
3. **`/hub-stary/`** podaje zamrożone `pwa/hub/` bez zmian w plikach; serwer w locie zamienia
   w nich adres `/hub/` na `/hub-stary/` (z pominięciem `/api/hub/`). Stary interfejs ma tam własny
   service worker o zasięgu `/hub-stary/` i nazwę „HobbyLab Hub (old)”.
4. **`/hub2/…` → 302 na `/hub/…`** (z zachowaniem ścieżki, zapytania i — po stronie
   przeglądarki — części po `#`). Celowo 302, nie 301: przeglądarka zapamiętuje 301 na stałe,
   co popsułoby cofnięcie.
5. **Telefony z zainstalowaną aplikacją.** Stary service worker pod `/hub/` pobiera pliki
   najpierw z sieci (kopia tylko na brak sieci), więc przy pierwszym otwarciu po przełączeniu
   dostaje nową stronę; ta rejestruje `/hub/sw.js?v=<N>` (worker nowego interfejsu), który
   przejmuje zasięg od razu (`skipWaiting` + `clients.claim`). Nic nie trzeba czyścić ręcznie.
   Stare kopie `hub-shell-v*` zostają (nazwy pamięci podręcznej są wspólne dla całej domeny,
   a używa ich `/hub-stary/`).
   **Zauważone w testach (Chromium):** nowy worker bywa zainstalowany, ale czeka, aż stara
   karta zostanie zamknięta i otwarta ponownie. W tym czasie strona i tak jest nowa (stary worker
   pobiera ją z sieci); do zamknięcia aplikacji udostępnianie zdjęć i kopię na brak sieci obsługuje
   jeszcze stary worker, zgodnie z nowym interfejsem (te same parametry `?shared=`). Po ponownym
   otwarciu aplikacji nowy worker przejmuje stronę.
6. **Cofnięcie jednym krokiem:** `HUB_FRONTEND=old` + `docker compose up -d`. `/hub/` wraca do
   starego interfejsu, jego strona rejestruje z powrotem stary worker, `/hub2/` znowu działa,
   `/hub-stary/` odpowiada 404. Dane są wspólne, więc cofnięcie niczego nie traci.
7. **Bez zmian na `.4`.** NPM przekazuje całą domenę do `192.0.2.63:8091`, a Authelia ma reguły na
   domenę (LAN bez logowania, internet z 2FA, `/agent-mcp/` osobno), więc nowe adresy
   `/hub-stary/` dostają te same zasady bez żadnej zmiany konfiguracji.

**Odrzucone.**
- *Zamiana katalogów (`pwa/hub` ↔ `pwa/hub2`)* — cofnięcie wymagałoby nowego obrazu i ruszałoby
  zamrożone pliki, które są wzorcem porównania.
- *Przełączenie na osobnej gałęzi zamiast flagi* — wtedy kod przełączenia trafiłby na serwer
  dopiero w dniu przełączenia, nieprzetestowany na żywo; z flagą jest wdrożony wcześniej,
  wyłączony, i `/hub2/` sprawdza go na co dzień.
- *Nowy `id` manifestu dla nowego interfejsu* — telefon traktowałby go jak inną aplikację, a stara
  ikona prowadziłaby donikąd.
- *Przepisywanie w locie także plików JS nowego interfejsu* — wyrażenia regularne z adresem
  (`\/hub2\/`) nie dałyby się bezpiecznie podmienić; adres bazowy liczony w kodzie jest prostszy.

**Konsekwencje.** Okres próbny: dwa interfejsy na tych samych danych, stary dostępny pod
`/hub-stary/` (link z nowego). Aplikacja „HobbyLab new” zainstalowana z `/hub2/` po przełączeniu
otwiera się przekierowaniem na `/hub/` (w okienku przeglądarki) — trzeba ją odinstalować i używać
głównej. Usunięcie starego to osobna decyzja (P10.3).

---

## Decyzje otwarte

| # | Pytanie | Blokuje |
|---|---|---|
| ~~O-1~~ | ~~IP maszyny~~ — **zamknięte:** `192.0.2.63`, host `binner` (ADR-012) | — |
| ~~O-2a~~ | ~~Subdomena Part-DB~~ — **zamknięte:** `partdb.example.com`, proxy w NPM na `192.0.2.63:8090` (zweryfikowane w bazie NPM) | — |
| ~~O-2b~~ | ~~Subdomena PWA~~ — **zamknięte:** `warsztat.example.com`, host w NPM na `192.0.2.63:8091`, certyfikat LE do 12.11.2026 (ADR-009) | — |
| ~~O-3~~ | ~~Baza warstwy magazynowej~~ — **zamknięte:** SQLite. Po ADR-015 to baza Part-DB w `uploads/app.db`, nie `/data/binner.db`. Czysta instalacja, brak danych do migracji | — |
| O-4 | Klucze API do TME i DigiKey — czy użytkownik ma konta deweloperskie | M2 (lookup po barcode) |
| ~~O-4~~ | Klucze API dostawców — **przeniesione:** nie do `.env` `bom-agent`, tylko do ustawień Part-DB. LCSC działa **bez klucza**, więc to już nie blokuje M2 | otwarte, ale niekrytyczne |
| O-5 | Taksonomia lokalizacji: głębokość drzewa i schemat nazw. **Po ADR-017 nie blokuje już intake'u** — rozstrzygnie się na realnym zbiorze, po spisaniu | M3 |
| O-6 | Model drukarki etykiet | M5 |
| ~~O-7~~ | ~~Polityka wobec upstreamu Binnera~~ — **bezprzedmiotowe**, nie używamy Binnera (ADR-014 wycofany) | — |
| ~~O-8~~ | ~~Czy scalić wbudowany MCP Part-DB i `bom-agent`~~ — **zamknięte:** jeden własny serwer MCP (ADR-029) | — |
