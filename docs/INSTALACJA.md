# Instalacja HobbyLab Hub — krok po kroku

Ta instrukcja jest dla osoby, która zna się na elektronice, a nie na serwerach. Każdy krok mówi,
co kliknąć albo co wkleić, i co powinno się pojawić. Polecenia kopiuj w całości — nie musisz
rozumieć, co znaczą.

**Ile to trwa:** serwer ok. 10 minut (z czego większość to czekanie), program przy stole 5 minut.

## Z czego się to składa

HobbyLab Hub to dwa programy:

| Część | Gdzie działa | Do czego |
|---|---|---|
| **Hub** (serwer) | komputer z Linuksem, który jest włączony cały czas: mini PC, stary laptop, maszyna wirtualna, serwer domowy | magazyn części, zdjęcia, projekty; otwierasz go w przeglądarce na komputerze i telefonie |
| **Program stanowiska** (HobbyLab Bench) | komputer przy stole warsztatowym, **Windows albo Linux** | łączy hub z asystentem AI (Claude Code), drukarką etykiet i testerem akumulatorów |

Program stanowiska jest **opcjonalny**. Bez niego hub działa jako magazyn, tylko bez asystenta.
Hub i program mogą stać na jednym komputerze z Linuksem.

## Czego potrzebujesz

- **Komputer na serwer:** Debian 12 lub 13 albo Ubuntu 22.04 lub 24.04, procesor 64-bitowy,
  co najmniej 2 GB pamięci i 5 GB wolnego miejsca, połączenie z internetem. Na tym komputerze
  potrzebujesz konta z prawem do `sudo` (administratora).
- **Do asystenta AI:** konto Claude (claude.ai) z planem, który obejmuje Claude Code (Pro lub Max).
- **Sieć:** telefon i komputery w tej samej sieci domowej co serwer.

---

## Część 1. Serwer (hub)

### Krok 1. Połącz się z serwerem

Jeśli siedzisz przy serwerze z monitorem i klawiaturą, otwórz na nim **Terminal** i przejdź
do kroku 2.

Jeśli serwer stoi gdzie indziej (np. maszyna wirtualna), łączysz się z nim przez **SSH**,
czyli zdalny terminal:

- **Windows 10/11:** kliknij Start, wpisz `PowerShell`, otwórz go.
- **Linux / macOS:** otwórz program **Terminal**.

Wpisz (zamień `uzytkownik` i adres na swoje — dostajesz je od osoby, która postawiła serwer,
albo z panelu routera):

```
ssh uzytkownik@192.168.1.50
```

Przy pierwszym połączeniu pojawi się pytanie `Are you sure you want to continue connecting`.
Wpisz `yes` i Enter. Potem wpisz hasło (litery nie pojawiają się na ekranie — to normalne)
i Enter. Udało się, gdy widzisz linię zakończoną znakiem `$`, np. `uzytkownik@serwer:~$`.

### Krok 2. Wklej polecenie instalacji

Skopiuj tę linię w całości i wklej do terminala (w PowerShellu i w większości terminali:
prawy przycisk myszy albo `Ctrl+Shift+V`), potem Enter:

```
curl -fsSL https://raw.githubusercontent.com/szmidtpiotr/hobbylab-hub-public/main/install.sh | sudo bash
```

Jeśli system zapyta o hasło, wpisz hasło swojego konta.

> Jeśli pojawi się `curl: command not found`, wpisz najpierw
> `sudo apt update && sudo apt install -y curl` i powtórz polecenie.

Skrypt sam instaluje Dockera (program, w którym działa hub), pobiera hub z GitHuba i go
uruchamia. Na ekranie przewijają się komunikaty zaczynające się od `==>`. Pierwsza instalacja
trwa zwykle 3–10 minut, zależnie od internetu i komputera.

### Krok 3. Sprawdź, że działa

Na końcu zobaczysz:

```
  ✔ HobbyLab Hub działa / is running.

    Otwórz w przeglądarce / open in a browser:
        http://192.168.1.50:8091/hub/
```

**Zapisz ten adres.** Otwórz go w przeglądarce na dowolnym komputerze w domu. Powinien pojawić
się ekran „Your inventory is empty”.

Jeśli zamiast tego widzisz `BŁĄD / ERROR`, przejdź do sekcji [Gdy coś nie działa](#gdy-coś-nie-działa).

### Krok 4. Pierwsze ustawienia w hubie

1. W lewym dolnym rogu kliknij **PL** — interfejs przełączy się na polski.
2. Kliknij **Ustawienia** (na dole menu) → **Kreator pierwszego uruchomienia** i przejdź go.
3. Ostrzeżenia „TME: brak klucza” i „Mouser: brak klucza” możesz na razie zostawić. Klucze
   sklepów dają ceny i parametry części; bez nich hub działa, a LCSC działa bez klucza.

### Krok 5. Telefon

Na telefonie (w tej samej sieci Wi-Fi) otwórz w przeglądarce ten sam adres, np.
`http://192.168.1.50:8091/hub/`. Przycisk **Dodaj → Zdjęcie** otwiera aparat telefonu.

Dwie rzeczy wymagają szyfrowanego adresu (`https://`), którego ta podstawowa instalacja nie
daje: **dyktowanie głosem** w czacie i **instalacja huba jako aplikacji** na ekranie
telefonu. Zdjęcia działają bez tego. Jak dodać `https://`, opisuje
[`deploy/bom-agent/README.md`](../deploy/bom-agent/README.md) — to zadanie dla kogoś, kto
zna serwery.

---

## Część 2. Program stanowiska — Windows

### Krok 1. Pobierz paczkę

1. Otwórz <https://github.com/szmidtpiotr/hobbylab-hub-public>.
2. Kliknij zielony przycisk **Code** → **Download ZIP**.
3. Otwórz folder **Pobrane**, kliknij pobrany plik prawym przyciskiem → **Wyodrębnij wszystkie…**
   → **Wyodrębnij**.

### Krok 2. Uruchom instalator

1. W rozpakowanym folderze wejdź do `hobbylab-hub-public-main` → `bench`.
2. Kliknij dwukrotnie plik **`INSTALUJ`** (`INSTALUJ.cmd`).
3. Windows może pokazać ostrzeżenie, bo plik pochodzi z internetu i nie ma podpisu firmy:
   - okno **„Otwórz plik — ostrzeżenie o zabezpieczeniach”** → kliknij **Uruchom**,
   - albo niebieskie okno **„System Windows ochronił ten komputer”** → **Więcej informacji** →
     **Uruchom mimo to**.
4. Otworzy się czarne okno z komunikatami `==>`. Instalator sam pobiera Pythona i potrzebne
   pakiety. **Nie potrzebuje uprawnień administratora.** Trwa to 2–5 minut.
5. Pytanie `Claude Code is not installed... Install it now? [Y/n]` — naciśnij **Enter** (tak).
6. Otworzy się drugie okno z Claude Code. Zaloguj się kontem Claude: jeśli nie zapyta samo,
   wpisz `/login` i Enter, potem postępuj według wskazówek w przeglądarce.
7. Gdy w czarnym oknie pojawi się `Done.`, naciśnij dowolny klawisz, żeby je zamknąć.

W zasobniku (prawy dolny róg, obok zegara; czasem pod strzałką `^`) pojawia się ikona
z literą **H**, a w przeglądarce otwiera się **okno programu** z prośbą o kod.

### Krok 3. Połącz program z hubem

1. Na dowolnym komputerze otwórz hub → **Ustawienia** → **Moduły stołu** → **Dodaj stanowisko**.
2. Hub pokaże **kod** (6 znaków, ważny 10 minut) i **adres huba**.
3. W oknie programu stanowiska wpisz adres huba i kod, zatwierdź.
4. W hubie, w **Modułach stołu**, stanowisko pojawi się samo z zieloną kropką.

Program startuje sam po zalogowaniu do Windows. Okno programu otworzysz z menu Start:
**HobbyLab Bench**.

---

## Część 3. Program stanowiska — Linux

Dotyczy Ubuntu, Debiana, Minta i podobnych.

### Krok 1. Pobierz paczkę

Otwórz **Terminal** i wklej:

```
sudo apt update && sudo apt install -y git && git clone --depth 1 https://github.com/szmidtpiotr/hobbylab-hub-public.git ~/hobbylab-hub-public
```

### Krok 2. Uruchom instalator

Wklej (bez `sudo` — skrypt sam zapyta o hasło, gdy będzie potrzebne):

```
bash ~/hobbylab-hub-public/bench/install-linux.sh
```

Skrypt instaluje program dla twojego konta, ustawia jego start razem z komputerem i dodaje
**HobbyLab Bench** do menu aplikacji. Na końcu zobaczysz `✔ HobbyLab Bench działa`, a w
przeglądarce otworzy się okno programu (`http://127.0.0.1:8094/`).

Jeśli skrypt napisze, że dodał cię do grup `video` i `dialout`, wyloguj się i zaloguj
ponownie — dopiero wtedy program zobaczy kamery i urządzenia USB.

### Krok 3. Claude Code (asystent)

```
curl -fsSL https://claude.ai/install.sh | bash
```

Potem wpisz `claude`, Enter, i zaloguj się kontem Claude (polecenie `/login`, jeśli nie zapyta
samo). Program stanowiska zauważy Claude Code w ciągu 5 minut.

### Krok 4. Połącz program z hubem

Tak samo jak na Windows: hub → **Ustawienia** → **Moduły stołu** → **Dodaj stanowisko**, a kod
i adres wpisz w oknie programu.

Komputer bez pulpitu (sam terminal): kliknij w hubie **Bez pulpitu** — pokaże gotowe polecenie
do wklejenia.

---

## Część 4. Asystent AI

Asystent może działać na dwa sposoby. Wybierasz w hubie: **Ustawienia** → **Asystent AI** →
**Kto wykonuje zadania asystenta**.

- **Asystent na Twoim komputerze (subskrypcja)** — Claude Code na komputerze stanowiska, w ramach
  planu Claude. Komputer stanowiska musi być włączony. Niżej, w polu **Komputer, na którym działa
  asystent**, wybierz swoje stanowisko.
- **Sam hub, przez API Claude** — działa bez komputera stanowiska, ale każde zadanie kosztuje
  (płatny klucz API z console.anthropic.com, wpisywany w tym samym ekranie).

Sprawdzenie: **Dodaj** → **Zdjęcie**, zrób zdjęcie torebki z częściami. Po chwili w **Do dodania**
pojawi się propozycja nazwy i ilości. Zapisuje się dopiero, gdy klikniesz **Zatwierdź** —
asystent sam niczego nie zapisuje.

---

## Codzienna obsługa

| Co | Jak |
|---|---|
| **Kopia zapasowa** | Hub → Ustawienia → **Dane i kopie** → **Pobierz kopię teraz**. Plik `.zip` trzymaj poza serwerem. Zawiera klucze sklepów — nie wysyłaj go nikomu. |
| **Aktualizacja huba** | na serwerze wklej jeszcze raz polecenie z części 1, kroku 2. Dane zostają. |
| **Aktualizacja programu stanowiska** | Windows: pobierz nowy ZIP i uruchom `INSTALUJ` jeszcze raz. Linux: `git -C ~/hobbylab-hub-public pull && bash ~/hobbylab-hub-public/bench/install-linux.sh`. |
| **Restart huba** | na serwerze: `cd /opt/hobbylab-hub/deploy/bom-agent && sudo docker compose restart` |

## Gdy coś nie działa

| Objaw | Co zrobić |
|---|---|
| Przeglądarka: „Nie można połączyć się z witryną” | Sprawdź, czy serwer jest włączony i czy adres jest dobry. Na serwerze: `sudo docker ps` — na liście ma być `bom-agent` ze stanem `healthy`. |
| `BŁĄD: uruchom przez sudo` | Polecenie z części 1 musi kończyć się na `| sudo bash`. |
| `BŁĄD: obsługiwane są Debian i Ubuntu` | Skrypt działa tylko na tych systemach. |
| `BŁĄD: hub nie odpowiada po 2 minutach` | Wklej `cd /opt/hobbylab-hub/deploy/bom-agent && sudo docker compose logs --tail 50` i pokaż wynik komuś, kto zna serwery. |
| W dzienniku huba ostrzeżenie o `PARTDB_API_TOKEN` | Można zignorować — to pozostałość starszej wersji. |
| Program stanowiska: kod nie działa | Kod jest ważny 10 minut i tylko raz. Wygeneruj nowy (**Dodaj stanowisko**). Sprawdź, czy adres huba zaczyna się od `http://` i ma `:8091`. |
| Program stanowiska na Linuksie nie działa | `journalctl --user -u hobbylab-bench -n 50` pokaże dziennik. |
| Program stanowiska na Windows nie działa | Dziennik: `%LOCALAPPDATA%\HobbyLabBench\data\bench.log` (wklej tę ścieżkę w pasek adresu Eksploratora plików). |

## Ograniczenia tej wersji

- Kamera stanowiska i tester układów scalonych potrzebują osobnych programów, których to repo
  jeszcze nie zawiera. Działają: połączenie z hubem i asystent (Windows i Linux) oraz drukarka
  etykiet Brother QL i tester akumulatorów Atorch DL24 (sprawdzone tylko na Linuksie).
- Rozpoznawanie mowy (dyktowanie) wymaga osobnej usługi z kartą graficzną i nie jest
  częścią tego repo.
- To projekt hobbystyczny, bez wsparcia.
