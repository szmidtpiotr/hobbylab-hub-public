# Drugi interfejs obok starego (`/hub2/`)

Ten dokument opisuje, czym jest kopia interfejsu pod adresem `/hub2/`, czym różni się od
oryginału i co trzeba pamiętać przy kolejnych etapach. Stan: etap 0, 2026-11-24.

## Co to jest

- **Stary interfejs:** `https://hobbylab.example.com/hub/` — pliki w
  `192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/pwa/hub/`. **Zamrożony.** Nie zmieniamy
  go (poza poprawkami błędów uzgodnionymi z Piotrem).
- **Nowy interfejs:** `.../hub2/` — pliki w
  `192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/pwa/hub2/`. Na starcie jest dokładną
  kopią starego. Kolejne etapy zmieniają tylko tę kopię.
- Oba korzystają z **tego samego serwera i tych samych danych**. To, co zapiszesz w nowym,
  jest zapisane naprawdę i widać to w starym.
- Serwer podaje nowy interfejs trasami `/hub2/`, `/hub2/{plik}` i `/hub2` (przekierowanie
  na `/hub2/`) w `192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/bom_agent/web.py`.
  To trasy dołożone; żadna istniejąca się nie zmieniła.

## Czym kopia różni się od oryginału

Wszystko poniżej dotyczy wyłącznie katalogu `pwa/hub2/`.

| Plik | Co zmieniono |
|---|---|
| `index.html` | Adresy manifestu, czcionki, `hub.css` i `hub.js` wskazują na `/hub2/`; własny numer wersji `?v=…` (zaczął od 200; stary ma 199); tytuł karty „HobbyLab Hub (new)”. |
| `manifest.webmanifest` | `id`, `start_url`, `scope` i adres udostępniania to `/hub2/…`; nazwa „HobbyLab Hub (new)”, krótka „HobbyLab new”. |
| `sw.js` | Własny zakres `/hub2/`, adres udostępniania `/hub2/share`, powrót po udostępnieniu na `/hub2/`, własna rodzina pamięci podręcznej `hub2-shell-v…` i własna reguła `ours()`. |
| `outbox-hub.js` | Rejestracja procesu w tle: `/hub2/sw.js`, zakres `/hub2/`; wersja czytana z `script[src*="/hub2/hub.js"]`; po udostępnieniu adres `/hub2/#/add`. |
| `i18n.js` | Tłumaczenia pobierane z `/hub2/i18n/…`. |
| `cam-core.js` | Okno podglądu kamery: strona `/hub2/cam-window.html` i **własna nazwa okna `hub2-cam-window`** (stare ma `hub-cam-window`), żeby oba interfejsy nie przejmowały sobie nawzajem okna. |
| `cam-window.html` | Style i skrypt z `/hub2/`. |
| `card.js` | Skopiowany link do części prowadzi na `/hub2/#/part/…`. |
| `hub.js` | Plakietka „nowy” w pasku bocznym i na telefonie; link „stary interfejs” (pasek boczny i menu „Więcej” na telefonie). |
| `hub.css` | Kilka reguł na końcu pliku (plakietka, link). |
| `i18n/pl.json`, `i18n/en.json` | Dwa nowe klucze: `shell.new_badge` („nowy” / „new”) i `shell.open_old` („stary interfejs” / „old interface”). |

Adresy `/api/hub/…` to trasy serwera i zostają bez zmian.

### Plakietka i link do starego interfejsu

- Plakietka „nowy”: na komputerze obok nazwy w pasku bocznym (także w zwiniętym, pod logo);
  na telefonie na lewo od pola szukania.
- Link „stary interfejs”: na komputerze na dole paska bocznego (pod Ustawieniami), na
  telefonie w oknie „Więcej”. Otwiera **ten sam ekran** w starym: `/hub/` plus bieżący
  fragment adresu po `#`. Adres jest odświeżany tuż przed kliknięciem, bo Szukaj zmienia
  adres bez przerysowania paska. To zwykłe przejście, nic nie zapisuje.

## Okienko czatu (etap 2, 2026-11-25)

Od etapu 2 nowy interfejs ma okienko czatu z asystentem; stary go nie ma.

- Kod okienka: `192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/pwa/hub2/chat.js`, style
  na końcu `pwa/hub2/hub.css`. Okienko i jego przycisk leżą **poza** elementami, które strona
  przerysowuje (`#app`, `#sheet`), więc przerysowanie ekranu ich nie kasuje.
- Serwer: `bom_agent/chat.py` (rozmowa z modelem), `bom_agent/chat_actions.py` (propozycje
  zmian z „Zrób / Nie”), `bom_agent/chat_issue.py` (treść zgłoszenia), `bom_agent/chat_store.py`
  (tabele `chat_*` w `hub.db`), `bom_agent/web_chat.py` (adresy `/api/chat/…`). Wszystko dołożone;
  stary interfejs z niczego z tego nie korzysta.
- Pamięć przeglądarki: `hub2-chat-open` (czy okienko jest otwarte), `hub2-chat-conversation`
  (numer bieżącej rozmowy), `hub2-chat-draft` (niewysłany tekst). Rozmowy są na serwerze.
- Adres pudełka przyjmuje dwa dopiski: `#/box/<pudełko>?hl=<przegródka>&part=<część>` —
  podświetla przegródkę i wiersz części. Bez dopisków ekran działa jak dotąd.
- Poprawka przy okazji (tylko w nowym): gdy adres wyszukiwarki zmienił się z zewnątrz
  (`#/find?q=…`), wcześniejsze przerysowanie nie nadpisuje go już starym zapytaniem
  (`pwa/hub2/find.js`, `syncFindUrl`). W starym interfejsie ten wyścig został.

## Zasady wspólne dla całego portalu (etap 3, 2026-11)

Od etapu 3 nowy interfejs różni się od starego także zachowaniem, nie tylko dodatkami. Najważniejsze
rzeczy, o których musi wiedzieć następny etap:

- **Numer strony w historii przeglądarki.** Każdy wpis historii nowego interfejsu niesie swój numer
  w `history.state.i` (pisze go tylko `pwa/hub2/hub.js`, czyta `navIndex()` z `pwa/hub2/core.js`).
  Korzystają z niego „Wróć” na ekranach i wstrzymanie zmiany strony, gdy w oknie jest niezapisany
  tekst. Kto woła `history.replaceState`, musi podać dotychczasowe `history.state`, inaczej numer
  ginie. To nie jest klucz pamięci przeglądarki — nowych kluczy etap 3 nie dodał.
- **Okno z niezapisanym tekstem pyta przed zamknięciem** (`pwa/hub2/hub.js`, sekcja P3.3). Pole, które
  nie jest daną (wyszukiwarka w oknie, filtr, wpisanie słowa przy usuwaniu, przełącznik działający od
  razu), oznacza się w szablonie atrybutem `data-nodirty`.
- **Usuwanie** idzie według `docs/usuwanie-hub2.md`: `undoToast` gdy serwer odsyła `batch`,
  `confirmTap(el)` gdy cofnąć się nie da, okno z wpisaniem słowa tylko dla części, projektu
  i przywracania kopii. `window.confirm` jest zabronione (pilnuje tego test).
- **Wspólne klocki w `pwa/hub2/core.js`:** `runWrite` / `guarded` (zapis z blokadą drugiego
  dotknięcia i dymkiem), `partLink` / `partChipLink` / `peekBtn` (nazwa części → karta, wiersz →
  podgląd), `backBtn` (krok wstecz w oknie) i `backLink` („Wróć” na ekranie), `copyText`, `when`,
  `isToday`, `tickBox`, `field`. Nowy kod używa ich zamiast własnych kopii.
- **Nazwy** według `docs/nazwy-hub2.md`. Zmiana wartości istniejącego tekstu wymaga wpisu w
  `docs/zgodnosc-hub2-celowe.json` (pilnuje tego `tests/test_hub2_ui.py`).

## Co jest wspólne, a co osobne (pamięć przeglądarki)

Przeglądarka trzyma pamięć lokalną osobno dla każdego serwera (domeny), nie dla ścieżki. `/hub/` i `/hub2/` są na tym samym serwerze, więc `localStorage` i IndexedDB są **wspólne** z natury. Osobne muszą być rzeczy związane ze ścieżką.

| Nazwa | Co trzyma | Wspólne / osobne | Dlaczego |
|---|---|---|---|
| `hub-lang`, `hub-theme`, `hub-text`, `hub-bench`, `hub-rail`, `hub-welcome-done` | język, motyw, wielkość tekstu, tryb stanowiska, zwinięty pasek, ekran powitalny | wspólne | Ustawienia mają być takie same w obu; Piotr nie ustawia ich dwa razy. |
| `hub-snapshot` | kopia magazynu do pracy bez sieci | wspólne | Te same dane z tego samego serwera; druga kopia podwoiłaby zużycie limitu ok. 5 MB. |
| `hub.card.side`, `hub-recent-boxes`, `hub-box-photo`, `hub-box-sections-shut`, `hub.project.layout`, `hub.project.board`, `hub-vf-camera`, `hub-battery-unit`, `hub-battery-mode`, `tst-device`, `tst-live`, `tst-pins`, `tst-tab` | układ karty, ostatnie pudełka i inne drobne preferencje | wspólne | Preferencje; wspólne z tego samego powodu co wyżej. |
| `hub-cam-…` | ustawienia kamery stanowiska | wspólne | Preferencje urządzenia. |
| `bom.precise_camera`, `bom.camera_zoom`, `bom.camera_device` | wybór aparatu telefonu (dzielone też z Warsztatem) | wspólne | Preferencje urządzenia. |
| IndexedDB `bom-outbox` | zdjęcia czekające na wysłanie | wspólne | Wysyłają na ten sam adres serwera; już dziś dzielą je Warsztat i stary interfejs. Patrz uwaga niżej. |
| Pamięć podręczna `hub-shell-v…` / `hub2-shell-v…` | kopia plików do pracy bez sieci | **osobne** | Każdy proces w tle kasuje „swoje” stare kopie; przy wspólnej nazwie kasowałyby sobie nawzajem. |
| Proces w tle (service worker): zakres `/hub/` / `/hub2/` | udostępnianie z telefonu, praca bez sieci | **osobne** | Zakres wynika ze ścieżki; dwa interfejsy to dwa procesy. |
| Okno podglądu kamery: `hub-cam-window` / `hub2-cam-window` | okno z obrazem na drugim ekranie | **osobne** | Inaczej drugi interfejs podmieniałby zawartość okna pierwszego. |
| Manifest: `id` i `scope` `/hub/` / `/hub2/` | tożsamość zainstalowanej aplikacji | **osobne** | Dzięki temu na telefonie da się zainstalować obie. |

Nie ma w kodzie `sessionStorage` ani `BroadcastChannel`.

### Uwaga o kolejce wysyłania (`bom-outbox`)

Sprawdzone w kodzie (`pwa/outbox.js`, `pwa/hub2/outbox-hub.js`, `pwa/app.js`): kolejka nie ma
żadnej blokady ani „zajmowania” wpisu. Każda otwarta strona (Warsztat, stary interfejs, nowy)
przy powrocie sieci czyta całą kolejkę i wysyła po kolei zdjęcia, kasując wpis po sukcesie.
Znacznik „już wysyłam” jest tylko w pamięci jednej strony. Jeśli dwie strony są otwarte
jednocześnie, a zdjęcia czekały, **obie mogą wysłać to samo zdjęcie** i w kolejce do
przejrzenia pojawią się dwie sztuki. To ryzyko istnieje już dziś (Warsztat plus stary
interfejs); drugi interfejs go nie tworzy, ale zwiększa liczbę okien. Proces w tle tylko
dokłada wpisy (udostępnianie), sam nie wysyła.
Skutek jest niegroźny (duplikat do odrzucenia, nic nie ginie), więc zostawiamy kolejkę
wspólną, zgodnie z decyzją. Bezpieczniejszy wariant na później: blokada między kartami
(`navigator.locks`) w obu kopiach `flushOutbox`; to zmiana w starym interfejsie, więc tylko
za zgodą Piotra.

## Zasada na kolejne etapy

**Etap, który zmienia FORMAT albo ZNACZENIE zapisanej wartości w nowym interfejsie, musi
nadać tej wartości nową nazwę z przedrostkiem `hub2-`** (np. `hub2-snapshot`). Dzięki temu
stary interfejs nigdy nie przeczyta wartości, której nie rozumie. Stare nazwy zostają
wspólne, dopóki format się nie zmienia. Test `tests/test_hub2_ui.py` dopuszcza klucze z
przedrostkiem `hub2-`.

## Jak podnieść wersję nowego interfejsu przy wdrożeniu

W `pwa/hub2/index.html` zmień **obie** liczby `?v=…` (przy `hub.css` i przy `hub.js`) na
tę samą, o jeden większą (np. z 201 na 202). Strona rejestruje proces w tle z tą liczbą
(`sw.js?v=202`), więc powstaje nowa pamięć `hub2-shell-v202`, a poprzednia jest czyszczona. Numeracja
nowego interfejsu (od 200) jest niezależna od starego (199). Test sprawdza, że obie liczby
są równe.

## Odnośniki generowane przez serwer, które nadal prowadzą do STAREGO interfejsu

Do etapu 10 te adresy otwierają `/hub/`, nie `/hub2/`:

- Skrócony link w kodach QR sztuk: `/U/{etykieta}` i `/u/{etykieta}` przekierowują na
  `/hub/#/unit/…` (`192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/bom_agent/web_units.py`, wiersz 88 i 90).
- Adres publiczny w etykietach i kodach QR: `HUB_PUBLIC_URL`, domyślnie
  `https://hobbylab.example.com/hub` (`bom_agent/config.py`, wiersz 23), używany przy
  druku etykiet (`web_labels.py`, `web_units.py`).
- Stare etykiety już wydrukowane i zakładki w przeglądarkach.

Niczego z tego nie zmieniano.

## Dwie zainstalowane aplikacje na telefonie

| | Stara | Nowa |
|---|---|---|
| Nazwa pod ikoną | HobbyLab | HobbyLab new |
| Pełna nazwa | HobbyLab Hub | HobbyLab Hub (new) |
| Adres startowy i zakres | `/hub/` | `/hub2/` |
| Udostępnianie zdjęć z innych aplikacji | `/hub/share` | `/hub2/share` |

Obie mogą być zainstalowane naraz. Przy udostępnianiu zdjęcia z innej aplikacji Android
zapyta, której użyć.

## Co trzeba zmienić przy przełączeniu w etapie 10

To samo co wyżej, w drugą stronę:

1. Stary interfejs przenieść pod `/hub-stary/` (trasy w `web.py`, katalog, wszystkie adresy
   z listy „Czym kopia się różni”, ale w starym), nowy pod `/hub/`.
2. W nowym zamienić z powrotem `/hub2/` na `/hub/` we wszystkich miejscach z tabeli różnic,
   w tym manifest (`id`, `start_url`, `scope`, udostępnianie), `sw.js`, nazwę okna kamery i
   rodzinę pamięci (pozostawić `hub2-shell` do wyczyszczenia przez nowy proces; stary `ours()`
   musi kasować `hub-shell…`).
3. Zamienić nazwy `hub2-…` w pamięci przeglądarki z powrotem na zwykłe albo zaplanować
   migrację wartości.
4. Usunąć plakietkę „nowy”, a link „stary interfejs” skierować na `/hub-stary/`.
5. Odnośniki z serwera (QR, `HUB_PUBLIC_URL`) wskazują na `/hub/`, więc zaczną działać
   z nowym bez zmian.
6. Pamiętać, że zainstalowana „nowa” aplikacja na telefonie ma inny `id`: Piotr
   zainstaluje ją od nowa, a starą usunie.

## Pary zrzutów

Te same ekrany starego i nowego interfejsu, zrobione jeden po drugim i ułożone obok siebie,
żeby po każdym etapie dało się zobaczyć, co się zmieniło, bez klikania po dwóch kartach.

- **Adres:** `http://192.0.2.63:8091/hub2-shots/` (strona działa po wdrożeniu aplikacji z trasą
  `/hub2-shots/`; do tego czasu pliki już leżą na serwerze).
- **Jedno polecenie odświeżające**, uruchamiane na `192.0.2.19`:
  `192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/scripts/shots_hub2.sh`
  Trwa kilkanaście minut. Skrypt robi wszystko sam: wysyła program do `192.0.2.170` (tam jest
  przeglądarka), robi zrzuty żywej aplikacji, ściąga wynik na `192.0.2.19`, wgrywa go na `192.0.2.63` i
  posprząta po sobie. Na końcu wypisuje adres. Odświeżaj po każdym etapie wdrożenia.
- **Gdzie leżą pliki:** `192.0.2.63:/opt/bom/agent/data/hub2-shots/` (strona `index.html`, `data.json`
  i obrazy w `img/`). To katalog poza kopią zapasową aplikacji, więc nic tam nie jest ważne:
  zawsze można wygenerować od nowa. **Zrzutów nie ma w gicie** (to obrazy, które się zmieniają
  po każdym etapie); w gicie jest tylko program, `scripts/shots_hub2.py`, i skrypt
  `scripts/shots_hub2.sh`.
- **Co jest na zrzutach:** każdy ekran w dwóch rozmiarach, komputer 1440×900 i telefon 390×844,
  po polsku, w starym (`/hub/`) i nowym (`/hub2/`). Dla każdego jest zrzut okna i zrzut całej
  strony. Ekrany: Szukaj (zwykły, z wpisanym „100n”, zakładki Kategorie i Pudełka, wybrana
  kategoria), karta części, historia części, Pudełka, jedno pudełko, Sortowanie, Dodaj, Dodaj
  ręcznie, Dodaj serię, Projekty, jeden projekt (zbieranie części i montaż), Lista zakupów,
  Odzysk, Asystent, Historia, sztuka (np. A1), Ustawienia i każda z sześciu jego części (Sklepy,
  Asystent, Stanowisko, Magazyn, Dane i kopie, Wygląd), ekran powitalny, nieznany adres, ekrany
  startowe modułów stanowiska (kamera, tester układów, akumulatory) i, tylko na telefonie, okno
  „Więcej”. Konkretna część, pudełko i projekt są wybierane z żywych danych według stałej reguły
  (np. najniższy numer części, która ma zdjęcie i leży w pudełku), a w starym i nowym zawsze
  ta sama. Listę ekranów (z adresem, pod którym leżą) ma funkcja `screen_list()` na początku
  `scripts/shots_hub2.py`. Prawie wszystkie ekrany otwiera się adresem; wyjątek to okno „Więcej”
  na telefonie, które wymaga dotknięcia zakładki „Więcej”.
- **„identyczne” i „różnica”:** porównanie idzie piksel po pikselu. „Identyczne” znaczy, że
  żaden piksel nie różni się od odpowiadającego (poza szumem renderowania przeglądarki: różnice
  o 12 poziomów jasności lub mniej oraz przesunięcie tekstu o jeden piksel, które przeglądarka
  robi sama między dwoma otwarciami tej samej strony, nie liczą się). „Różnica” znaczy, że coś
  się różni; to **nie jest błąd**, bo kolejne etapy zmieniają nowy interfejs celowo. Przy każdej
  różnicy strona podaje procent zmienionych pikseli, obszary zmian (współrzędne w pikselach) i
  pozwala pokazać obraz różnic na czerwono. Gdy jakaś zmiana przesuwa całą
  zawartość w dół (plakietka „nowy” tego nie robi — leży poza układem strony), podaje też wynik po cofnięciu
  tego przesunięcia, żeby było widać, czy poza przesunięciem coś jeszcze się zmieniło.
  Obok są błędy konsoli i nieudane żądania z obu interfejsów.
- **Reguła bezpieczeństwa: tylko odczyt.** Program nigdy nic nie zapisuje w magazynie: każde
  żądanie inne niż odczyt (GET, HEAD, OPTIONS) jest przerywane i liczone (na stronie i w
  `data.json` pole „zablokowane zapisy”; oczekiwane 0), procesy w tle strony (service worker) są zablokowane,
  nie wysyła się żadnych formularzy, a ekrany stanowiska (kamera, tester, akumulatory) tylko się
  otwiera na ekranie startowym, niczego na nich nie klikając. Ekrany wybiera się adresem
  (np. `#/find?tab=cats&cat=15` ustawia to samo, co kliknięcie kategorii w drzewie), a jedyne
  kliknięcie to zakładka „Więcej” na telefonie, która tylko otwiera okno.
- **Czego zrzuty nie pokazują:** okien i formularzy otwieranych przyciskami (np. „Dodaj
  pudełko”), stanów po wpisaniu danych oraz podekranów stanowiska (galeria kamery, wyniki
  testera). Od tego jest spis funkcji i automat porównujący z planu wdrożenia; zrzuty są
  uzupełnieniem dla oka.
