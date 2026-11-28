# 06 — Intake, czyli jak części trafiają do bazy

Najważniejszy proces w systemie. Jeśli intake jest wolny, reszta nie ma znaczenia, bo baza nigdy nie powstanie.

## Zasada zero — zmieniona przez ADR-017

Pierwotnie brzmiała: *„Nie wprowadzasz kartonu do bazy. Wprowadzasz pojemniki"* — najpierw sortowanie fizyczne, potem baza. Zakładała, że wiadomo już, jakie pojemniki i kategorie są potrzebne. **Nie wiadomo**, dopóki zbiór nie jest spisany.

Obowiązująca kolejność (ADR-017):

1. **Spisz, co masz** — zdjęcie po zdjęciu, bez wymyślania podziału. Części lądują w bazie **bez lokalizacji**.
2. **Zobacz całość** — `inventory_digest()` pokazuje sekcję „mam, ale bez przypisania". Dopiero teraz widać, czego jest dużo, a czego trzy sztuki.
3. **Zaprojektuj podział** na realnym zbiorze i nadaj pojemnikom nazwy.
4. **Rozłóż fizycznie za bazą**: bierzesz rzecz, baza mówi, do której kuwety idzie, wkładasz i naklejasz etykietę.

Zasada, która została w mocy: **nie katalogujesz w trakcie sortowania**. To nadal dwie czynności naraz. Zmieniło się to, że etapem pierwszym jest spis, a nie sortowanie.

Gdy pojemniki już istnieją, wraca pierwotny tryb: sortujesz do kuwety, fotografujesz kuwetę, podajesz jej kod.

## Cztery ścieżki wejścia

Wszystkie wybrane przez użytkownika. Po ADR-015 **dwie z nich realizuje Part-DB**, a nasze zostają zdjęcia i dyktowanie.

### 1. Zdjęcie pojemnika — moduły i czujniki

Najszybsza droga dla rzeczy z nadrukiem.

```
telefon → PWA → [skan QR pojemnika] → [zdjęcie] → kolejka intake
                                                        |
                                      sesja z agentem   v
                                  intake_pending() → agent widzi zdjęcie
                                                        |
                                          rozpoznanie   v
                                  intake_commit() → części w Part-DB
```

Działa dobrze, bo moduły hobbystyczne mają czytelny sitodruk: `HC-SR04`, `MPU6050`, `ESP32-WROOM-32`, `L298N`. Agent to rozpoznaje.

Zasady:
- Jedno zdjęcie na pojemnik, nie na sztukę.
- Rozłóż zawartość, nie fotografuj stosu — moduł pod spodem nie istnieje.
- Skanuj QR pojemnika **przed** zdjęciem: `location_hint` wypełni się sam i agent nie musi pytać, gdzie to leży.
- Rozpoznanie niepewne → oznaczenie przez `PartCustomState`, nie zgadywanie po cichu.

### 2. Skan DataMatrix — oryginalne woreczki dostawców

Najdokładniejsza droga. Zero pisania, zero zgadywania — i **zero naszego kodu**.

Skanujesz kod **skanerem wbudowanym w UI Part-DB** (kamera telefonu, `@part-db/html5-qrcode`). Part-DB parsuje go w rdzeniu:

| Parser | Obsługuje |
|---|---|
| `EIGP114BarcodeScanResult` | ANSI MH10.8.2 — DigiKey, Mouser |
| `TMEBarcodeScanResult` | TME |
| `LCSCBarcodeScanResult` | LCSC |
| `GTINBarcodeScanResult` | kody towarowe |

Potem info provider dociąga opis, parametry, datasheet i zdjęcie. **LCSC działa bez klucza API** — sprawdzone.

Pisanie własnego parsera MH10.8.2 i skanera w PWA odpadło wraz z ADR-015.

### 3. Dyktowanie — części bierne i rzeczy bez oznaczeń

```
"kuweta B3, dużo setek nanofaradów 0805, ze dwadzieścia elektrolitów 470 mikro na 25 wolt"
```

Wpisujesz to dyktowaniem z klawiatury telefonu do pola tekstowego w PWA (ADR-006 — nie stawiamy własnego STT). Trafia do kolejki jako `kind='voice'`, agent parsuje na rekordy klasy B — czyli `PartLot` z `instock_unknown=true` (ADR-007).

Tu właśnie kubełki z ADR-007 zarabiają na siebie: `"dużo"` to legalna wartość, nie brak danych.

**Przelicznik kubełków jest wspólny dla całego systemu** (`bom_agent/quantity.py`, #29). Pozycja podaje `bucket` zamiast `amount`:

| Słowo | Zapisana ilość | `instock_unknown` |
|---|---|---|
| `mało` (<10) | 5 | `true` |
| `sporo` (10–100) | 50 | `true` |
| `dużo` (>100) | 200 | `true` |
| `brak` | 0 | **`false`** — „nie ma" wiem dokładnie, to nie oszacowanie |

Liczba przy kubełku jest środkiem przedziału, nie pomiarem. Gdyby każda sesja agenta wymyślała własną (raz 100, raz 500 pod „dużo"), zrzut stanu przestałby być porównywalny między pozycjami — a wtedy nie odpowiada już na pytanie „czy mam czym to zbudować".

Słowo spoza tabeli **zatrzymuje zapis**, zamiast po cichu stać się zerem. Ciche zero zapisałoby brak części, która leży w kuwecie.

Stan bez oszacowania (`amount = 0` przy `instock_unknown`) zrzut pokazuje jako **`jest`** — tak wygląda segregator-próbnik, gdzie liczy się sam fakt posiadania wartości. Wcześniejsze `~0` czytało się odwrotnie do prawdy.

### 4. Formularz ręczny

Formularze edycji części są w UI Part-DB — responsywne, działają na telefonie. Nie budujemy własnych.

Zostają do korekt i pojedynczych dorzutek. Jeśli okaże się, że to główny tryb pracy, znaczy że pozostałe ścieżki są zepsute i jest to błąd do zgłoszenia.

## Stan wykonania (2026-08-14)

Ścieżki 1 i 3 mają już klienta: **https://warsztat.example.com** — aplikacja instalowalna na telefonie (#20, #21). Potwierdzone na Pixelu 10 Pro XL: zdjęcie 4080×3072 z aparatu ląduje w kolejce jako `pending`.

| Element | Stan |
|---|---|
| Kolejka (SQLite, WAL) i jej stany | działa (#18, #19) |
| PWA: zdjęcie, galeria, dyktowanie, podgląd kolejki | działa (#20, #21) |
| Kilka ujęć jednej rzeczy w jednej pozycji | działa (#66) |
| „Udostępnij → Warsztat" z Lensa i Zdjęć | działa (#65) |
| Pole lokalizacji zapamiętywane między zdjęciami | działa |
| `intake_pending()` / `intake_commit()` — rozpoznawanie i zapis do Part-DB | **brak** (#22, #23) |
| Skan QR pojemnika wypełniający `location_hint` | **brak** (M3, #—) |
| Kolejka przetrwająca brak zasięgu po zamknięciu karty | działa (#60) — poczekalnia w IndexedDB, wysyłka sama po powrocie zasięgu |

Aparat uruchamiamy przez `capture="environment"`, czyli **natywną aplikacją aparatu telefonu**, a nie podglądem w przeglądarce. Zdjęcie wychodzi lepsze, obsługa jest znajoma, a `getUserMedia()` zostaje tam, gdzie jest naprawdę potrzebne — w skanerze kodów Part-DB.

## Kolejka intake

Kolejka jest **trwała i asynchroniczna**. Fotografujesz w sobotę przy sortowaniu, przetwarzasz z agentem w niedzielę. Telefon nie czeka na agenta.

Stany: `pending` → `processing` → `committed` albo `rejected`.

### Kilka ujęć jednej rzeczy (#66)

Moduł bywa nieczytelny z jednej strony: oznaczenie jest na spodzie, wersja przy złączu, a numer partii pod kondensatorem. Dlatego wiersz kolejki w aplikacji ma dwa przyciski — **＋◉** (kolejne ujęcie migawką) i **＋▤** (dokładka z galerii, można zaznaczyć kilka naraz). Zdjęcia dołożone tą drogą wchodzą do **tej samej pozycji**.

| Co robisz | Co powstaje |
|---|---|
| „Zrób zdjęcie" u góry | nowa pozycja = nowa rzecz |
| „Wybierz z galerii" u góry, kilka plików | tyle pozycji, ile plików |
| **＋ w wierszu** | kolejne ujęcie **tej samej** rzeczy |

Konsekwencje, wszystkie z jednego założenia „to jeden element":

- kolejka i licznik pokazują pozycje, nie zdjęcia — cztery ujęcia to jedna rzecz do rozpoznania;
- `intake_pending()` oddaje wszystkie ujęcia pozycji w jednym bloku, `intake_commit()` zapisuje raz i podpina je wszystkie do części (pierwsze jako miniaturę);
- zatwierdzenie albo odrzucenie pozycji obejmuje jej ujęcia — inaczej wróciłyby do kolejki jako osobne moduły i dołożyły do magazynu sztuki, których nie ma;
- usunięcie pozycji kasuje wszystkie jej ujęcia; jedno nieudane (poruszone) kasuje się osobno, przez własny numer;
- ujęcie dziedziczy lokalizację swojej pozycji, bo opisuje tę samą rzecz.

### Numer rzeczy na torebce

Każda torebka, kuweta albo pasek z częścią ma numer **`P` + liczba**, np. `P612`. Numer służy do opisania pojemnika ręcznie, żeby potem nie odczytywać drobnych oznaczeń na obudowach.

**Jeden licznik dla starego i nowego.**

- Stany, które były w Part-DB przed 2026-11-12, dostały numery wstecz skryptem `scripts/backfill_labels.py`: każdy stan (`PartLot`) własny numer, kolejno pudełkami (lokalizacja, w niej nazwa części), stany bez pudełka na końcu.
- Nowa rzecz w Warsztacie dostaje następny wolny numer z licznika `label_seq` (SQLite, migracja 6) w chwili dodania, **przed** rozpoznaniem. Widać go w arkuszu „Ta rzecz”, na liście „Do dokończenia” i na propozycji agenta.
- Dodatkowe ujęcia tej samej rzeczy nie zużywają numeru. Zdjęcie czekające w telefonie na zasięg dostaje numer dopiero po wysłaniu.
- Pozycje kolejki sprzed licznika nie mają numeru — ich stany numer już mają.

**Gdzie numer jest zapisany.** W komentarzu stanu (`PartLot.comment`). Przy zatwierdzeniu numer pozycji trafia do każdego stanu z niej utworzonego — także stanu dokładanego do części, która już istniała. Część i stan są nadal tylko w Part-DB (ADR-004).

**Szukanie.** W Warsztacie wpisanie `P612` w „Szukaj” pokazuje dokładnie części z tej torebki (bez podciągów — `P61` to inna torebka), a karta części pokazuje „Na torebce: P612”. Wbudowana wyszukiwarka Part-DB komentarza stanu nie przeszukuje. Agent widzi numery na końcu wierszy `inventory_digest()`, a `inventory_digest(scope="P412")` zwraca dokładnie tę torebkę; „Kopiuj link” w karcie części dokleja numer torebki do tekstu dla agenta.

**`P` nie zastępuje `#`.** `#126` to numer części w Part-DB (jedna część = jeden numer, także gdy leży w kilku torebkach), `P412` to numer pojemnika z tą częścią. Agent wskazując część podaje oba.

Dlaczego osobny numer, a nie numer części `#126`: jedna część może leżeć w kilku torebkach, a jedna rzecz z kolejki może dać kilka części. Litera `P` odróżnia oba numery.

Dlaczego komentarz, a nie pole kodu kreskowego stanu (`user_barcode`): Part-DB wymaga, żeby ten kod był unikalny, a jedna torebka z kilkoma płytkami daje kilka stanów z tym samym numerem.

### Kilka różnych płytek na jednym ujęciu (#72)

Sytuacja odwrotna do powyższej i równie częsta: wysypujesz paczkę na blat i robisz **jedno** zdjęcie ośmiu modułów. To osiem części w magazynie, więc każda ma dostać **swój** obraz — nie ten sam kadr blatu powtórzony osiem razy, bo wtedy lista części w Part-DB przestaje pełnić swoją jedyną funkcję: rozpoznanie sztuki wzrokiem, bez otwierania rekordu.

Agent podaje przy każdej części **ramkę wokół jej płytki**:

```
intake_commit(item_id=17, parts=[
  {"name": "HC-SR04",  "crop": [0.05, 0.10, 0.40, 0.35]},
  {"name": "DHT22",    "crop": [0.55, 0.10, 0.35, 0.35]},
])
```

| | Znaczenie |
|---|---|
| `crop` | `[x, y, szerokość, wysokość]` w **ułamkach krawędzi kadru** (0–1); `0,0` to lewy górny róg. Procenty (`[5, 10, 40, 35]`) są rozumiane. |
| `shot` | numer ujęcia, z którego bierzemy wycinek, licząc od 1. Pozycja może mieć i kilka ujęć (#66), i kilka płytek w jednym z nich. |

Cztery rzeczy warte zapamiętania (pełne uzasadnienie w ADR-020):

- **Ułamki, nie piksele.** Agent widzi kadr zmniejszony do 1568 px i nie zna wymiaru oryginału; ułamek jest ten sam w obu rozdzielczościach.
- **Wycinek to adres, nie plik.** Załącznik w Part-DB wskazuje na `…/api/intake/{id}/photo?crop=x,y,w,h`, a serwer odtwarza fragment z oryginału. Zła ramka poprawia się podmianą adresu, nie sprzątaniem osieroconych plików.
- **Część z wycinkiem dostaje tylko wycinek.** Dołożenie obok niego całego kadru wróciłoby do ośmiu identycznych zdjęć blatu.
- **Ramkę sprawdza się przed zapisem** przez `intake_zoom(item_id, crop)`. Zła ramka podpina do części zdjęcie sąsiedniego modułu, a tego nie widać po liczbach — widać po obrazie. Plan `intake_commit()` wypisuje adresy wycinków obok nazw części, więc dwie części z tą samą ramką da się zauważyć przed zapisem.

To samo narzędzie służy do **doczytania nieczytelnego nadruku**: wycinek idzie z oryginału (4080 px), nie ze zmniejszonej kopii, więc ćwiartka kadru ma pełne 1000 px szczegółu. `AMS1117-3.3` nieczytelne w całym kadrze bywa czytelne w wycinku — i to jest właściwa reakcja na „nie widzę oznaczenia", przed odrzuceniem pozycji.

### Zatwierdzanie z telefonu (#73, #74)

Do #73 rozpoznanie i zapis były jedną operacją, więc akceptacja odbywała się w rozmowie z agentem — przy komputerze, nad tekstowym planem. Rola użytkownika miała się kończyć na zdjęciu, a kończyła się na czytaniu planu. Teraz między nimi stoi **etap propozycji** (ADR-021):

```
zdjęcie → kolejka → [rozpoznanie] → PROPOZYCJE → [✓ z telefonu] → Part-DB
```

Aplikacja ma trzecią zakładkę **„Do zatwierdzenia"**. Każda propozycja to karta:

| Element karty | Po co |
|---|---|
| miniatura **wycinka** (#72) | przy pięciu płytkach z jednego kadru karty z całym blatem byłyby nierozróżnialne |
| nazwa, ilość, kategoria, lokalizacja — **edytowalne** | poprawka literówki albo ilości nie wymaga wracania do agenta |
| werdykt: „utworzy nową część" / „dołoży stan do *X*" | bez tego nie wiadomo, czy ✓ tworzy rzecz, czy dokłada stan do istniejącej |
| ✓ Zatwierdź · ✕ Odrzuć | dopiero ✓ rusza magazyn |
| **✓ wszystkie (N)** w nagłówku grupy | jedno zdjęcie daje kilka propozycji; klikanie pięć razy jest pracą bez treści |

Czego karta **nie** pozwala zmienić: wycinka, numeru ujęcia i rozstrzygnięć deduplikacji. To wyniki rozpoznania — ich zmiana palcem znaczyłaby, że całe rozpoznanie jest do wyrzucenia, a nie do poprawki. Niejednoznaczna deduplikacja wraca do agenta, bo wybór między `merge_into` a `force_new` wymaga porównania dwóch rekordów w bazie.

Zatwierdzanie **wymaga zasięgu**. Poczekalnia (#60) trzyma zdjęcia, nie dowolne żądania; kolejka ponowień dla zatwierdzeń oznaczałaby powtarzanie operacji, która mogła się już udać — a to jest ten sam wyścig, który przy podwójnym dotknięciu ✓ zrobił dwa stany magazynowe (naprawione atomowym zabraniem propozycji przed zapisem).

### Zamówienie ze sklepu z pliku (ADR-042, BOM_Manager#79)

Hub → Dodaj → **Zamówienie ze sklepu**: faktura albo lista pakowania w PDF, albo zrzut ekranu zamówienia. Pozycja kolejki ma rodzaj `order`, nie dostaje numeru torebki i od razu jest zlecona do rozpoznania.

| Krok | Kto | Co |
|---|---|---|
| odczyt | serwer | z PDF-a warstwa tekstowa stron (`pypdfium2`), strona bez tekstu (skan) i zrzut ekranu jako obraz |
| propozycje | agent | jedna na pozycję dokumentu: nazwa, `mpn`, ilość wysłana, `supplier`, `supplier_part_number`, cena i waluta (jeśli są); `order_ref` = numer zamówienia; długie zamówienie partiami po ok. 30 |
| sprawdzenie | serwer | numer sklepu w katalogu TME/LCSC/Mouser: „zgodne z katalogiem”, „sprawdź: katalog podaje …”, „sprawdź: sklep nie zna numeru” |
| numer torebki | serwer | każda pozycja dostaje własny `P…` już na karcie — każda torebka z paczki to osobny pojemnik |
| zatwierdzenie | człowiek | karty jak przy zdjęciach, także „Zatwierdź wszystkie”; stan bez pudełka (plan sortowania) |
| po zatwierdzeniu | serwer | oferta przy części (sklep, numer, link, cena, waluta); nowa część dostaje w tle zdjęcie, notę i parametry z katalogu |

Ten sam numer zamówienia drugi raz nie dostanie propozycji (obrona przed podwojeniem stanu). Hub nie czyta poczty — dokument wrzuca człowiek.

Zmierzone 2026-11-19 na liście pakowania LCSC (12 stron, 94 pozycje): Sonnet bez błędu z tekstu PDF-a i z obrazów stron.

### Rozpoznawanie zlecone przyciskiem (#75)

Przycisk **⟳** w wierszu kolejki znaczy „rozpoznaj to". Zadanie cykliczne na maszynie Claude (`192.0.2.19`, **raz na godzinę**) uruchamia bezgłową sesję, która bierze **wyłącznie oznaczone** pozycje i pisze propozycje. Paczka to 15 pozycji na przebieg — rzadziej, ale większymi porcjami.

Dlaczego tylko oznaczone: zdjęcie nieoznaczone bywa niekompletne — właśnie zamierzasz dołożyć do niego ujęcie spodu (#66) — a rozpoznanie połowy modułu kosztuje tyle samo, co całego.

Sesja jest zamknięta z trzech stron, i to jest granica bezpieczeństwa, nie wygoda:

1. **Trzy narzędzia** — `intake_pending`, `intake_zoom`, `intake_propose`. Bez `intake_commit` nie ma czym zapisać do magazynu; bez `intake_reject` nie może odrzucić zdjęcia, bo o powtórzeniu decyduje ten, kto trzyma rzecz w ręce.
2. **Własna konfiguracja MCP** z `--strict-mcp-config` — bez serwera Part-DB, więc magazyn jest niedostępny także do odczytu.
3. **`INTAKE_ONLY_REQUESTED=1`** w kontenerze — zawężenie do zleconych jest właściwością `intake_pending`, nie prośbą w argumencie. Sprawdzone wrogim promptem: sesja poproszona wprost o wszystkie 34 oczekujące pozycje zwróciła 3 zlecone.

### Dlaczego świeża sesja na przebieg, a nie jedna wspólna

Rozważone i odrzucone: jedna dedykowana sesja wznawiana przez `--resume`, z `/compact`, gdy kontekst się zapełni. `--resume`, `--session-id` i `--autocompact` istnieją, więc było to wykonalne.

Zmierzone na realnym przebiegu, który rozpoznał 8 pozycji: transkrypt **35 MB, z czego 15,6 MB to same obrazy**, szczyt kontekstu w jednym żądaniu **845 tys. tokenów**. We wspólnej sesji ten stan jest punktem startowym następnego przebiegu — dziesiąty płaciłby za zdjęcia z dziewięciu poprzednich. `/compact` tego nie ratuje: wyrzuca właśnie zdjęcia i odczyty nadruków, czyli to, co ma wartość, zostawiając streszczenie.

Stan trzymamy w SQLite, nie w rozmowie, więc zadanie jest bezstanowe i chce bezstanowej sesji. Zaśmiecanie, które było prawdziwym powodem pytania, rozwiązuje co innego: **przy pustej kolejce cron nie budzi sesji wcale** — jedno zapytanie REST i koniec. Wcześniej przez siedem godzin zapisywał 45 transkryptów tylko po to, żeby napisać „brak zleceń".

Zmierzone: rozpoznanie jednej pozycji zajmuje 25–45 s. Automat nie ma jak zaśmiecić magazynu, bo jego wynikiem jest propozycja — najgorszy skutek pomyłki to karta do odrzucenia jednym kliknięciem.

### Pomiar elementu ic-testerem (ADR-026, wcześniej ADR-023)

Na arkuszu „Ta rzecz” przycisk **⚡ Zmierz testerem** otwiera okienko pomiaru: element w styki 1–3 podstawki ic-testera, **Zmierz**, wynik (np. „NPN, B=2 C=1 E=3, hFE 271, Vbe 0,65 V”) z rysunkiem, **Dołącz do tej rzeczy**. Pomiar leży przy pozycji (`measurement`), agent widzi tę samą linijkę w `intake_pending`, a zatwierdzenie propozycji zapisuje go jako parametry części w grupie „Pomiar testerem” — wielkości jako liczby z jednostką (hFE, Vbe, Vf, R, C).

Gdy ic-tester nic nie znajdzie na stykach 1–3, okienko nie pozwala dołączyć wyniku i podpowiada: jeśli to układ scalony, rozpoznaj go w ic-testerze funkcją „Rozpoznaj układ” (pomiar elementu scalaków nie rozpoznaje).

Konfiguracja: `TESTER_URL` w `deploy/bom-agent/docker-compose.yml`, token `TESTER_TOKEN` w `.env` na hoście (`/opt/bom/agent/.env`). Stary tester LCR-T4 nie jest już używany; pomiary zrobione nim wcześniej nadal się wyświetlają.

### Udostępnianie z innych aplikacji (#65)

Zainstalowana aplikacja pojawia się w androidowym menu **Udostępnij** jako „Warsztat". Z Obiektywu Google, ze Zdjęć albo ze sklepu: *Udostępnij → Warsztat* i zdjęcie jest w kolejce. Znika krok „otwórz aplikację, kliknij aparat", a do kolejki wchodzą też zrzuty ekranu ze stron sklepów.

Mechanizm: `share_target` w manifeście kieruje POST na `/share`, a przechwytuje go **service worker** — żądanie nigdy nie wychodzi z telefonu. Zdjęcia lądują w tej samej poczekalni co nieudane wysyłki, więc **udostępnianie działa bez zasięgu**; aplikacja wyśle je przy najbliższej okazji.

Gdy przyjdzie sam tekst albo adres (tak wygląda udostępnienie ze sklepu), trafia do pola dyktowania, a nie do kolejki. Powód jest ten sam co zawsze: nie zgadujemy, jaka to część — decyduje człowiek.

> **Warunek:** działa wyłącznie dla aplikacji **zainstalowanej** na ekranie głównym. W zwykłej karcie przeglądarki Android nie zna takiego celu udostępniania.

### Poczekalnia w telefonie (#60)

W warsztacie zasięg bywa żaden, a zdjęcie pokazane w kolejce użytkownik ma prawo uważać za bezpieczne. Nieudane wysyłki leżą więc w **IndexedDB**, nie w pamięci karty: przeżywają zamknięcie aplikacji i restart telefonu.

Wysyłka rusza sama przy starcie aplikacji, po zdarzeniu `online` i po powrocie do karty. **Background Sync świadomie nie jest jedynym mechanizmem** — nie ma go na iOS, więc byłby obietnicą bez pokrycia.

Rozróżnienie, na którym to stoi:

| Rodzaj niepowodzenia | Co robi aplikacja |
|---|---|
| brak zasięgu, serwer nie odpowiada, 5xx, 408, 429 | zdjęcie czeka i idzie samo, gdy wróci sieć |
| 4xx — zły format, za duże, pozycja zniknęła | zdjęcie **zostaje** w poczekalni z powodem, ale nie jest ponawiane w kółko; użytkownik ponawia ręcznie albo wyrzuca |

Dwie decyzje warte zapamiętania:

- **Zdjęcie nie znika nigdy bez słowa.** Nawet odrzucone przez serwer zostaje widoczne z powodem. Jedyny przypadek utraty — niedostępna IndexedDB (prywatne okno, brak miejsca) — kończy się jawnym komunikatem „NIE ZAPISANO", a nie ciszą.
- **Ujęcie, którego pozycja zniknęła** (została w międzyczasie zatwierdzona albo skasowana), jest wysyłane jako **osobna pozycja**, a nie kasowane. Osobny wiersz do scalenia ręką jest tańszy niż utracone zdjęcie.

### Odrzucenie a usunięcie — dwie różne rzeczy

| | Kto | Co ze zdjęciem | Po co |
|---|---|---|---|
| **Odrzucenie** (`intake_reject`) | agent, w trakcie rozpoznawania | **zostaje na dysku** | „tego ujęcia nie da się odczytać" — chcesz zobaczyć, co poszło nie tak, zanim zrobisz drugie |
| **Usunięcie** (`DELETE /api/intake/{id}`, przycisk ✕ w aplikacji) | użytkownik, na telefonie | **kasowane razem z wpisem** | „to w ogóle nie powinno tu trafić" — palec przed obiektywem, przypadkowy plik z galerii, podwójna wysyłka |

**Pozycji `committed` nie da się usunąć.** Wskazuje na części utworzone w Part-DB (`partdb_refs`) i jest jedynym śladem pozwalającym ten zapis cofnąć. Skasowanie zostawiłoby w magazynie części bez informacji, skąd się wzięły.

Zasada „brak narzędzi kasujących" z [`05-mcp-tools.md`](05-mcp-tools.md) dotyczy **magazynu** — części usuwa się wyłącznie w UI Part-DB. Kolejka intake to nasz brudnopis; wyrzucenie z niego nieudanego zdjęcia niczego nie traci.

## Deduplikacja

Problem realny: ten sam typ modułu leży w trzech pojemnikach, bo kupowany trzykrotnie.

Zasada (ADR-019): tożsamością części jest jej **znormalizowana nazwa**, nie numer katalogowy (MPN).
- Zgodna nazwa → **dokłada pozycję stanu w nowej lokalizacji**, nie tworzy drugiej części.
- Nie znaleziona → nowa część.
- Podobna, ale niepewna → agent pyta. Nie zgaduje.
- **Sam zgodny MPN przy rozbieżnej nazwie → pytanie, nie scalenie** (ADR-019). MPN identyfikuje układ scalony, nie moduł: dziesiątki płytek dzielą jeden `TP4056`/`MAX7219`. Zgodny MPN zostaje silnym sygnałem podobieństwa, więc taka pozycja trafia „do rozstrzygnięcia" (`merge_into`/`force_new`), a nie dokleja się po cichu.

Bez tego po trzech kartonach masz w bazie `ESP32 DevKit`, `ESP32-WROOM-32 DevKit v1` i `esp32 devkit` jako trzy różne części, a `check_bom` przestaje działać. A bez poprawki MPN-owej (#70) dwie różne ładowarki na tym samym `TP4056` scalają się w jedną — gorszy błąd, bo niewidoczny w liczbie sztuk.

## Wydajność — cel

| Ścieżka | Cel |
|---|---|
| zdjęcie pojemnika (10–20 modułów) | poniżej 2 min łącznie z sesją agenta |
| skan DataMatrix (skanerem Part-DB) | poniżej 10 s na woreczek |
| dyktowanie kuwety biernych | poniżej 60 s |
| formularz ręczny | ~30 s — dlatego nie jest trybem głównym |

Metryka nadrzędna z wizji: **cały pierwszy karton w jedną sesję.** Jeśli po pierwszym prawdziwym kartonie okaże się to nierealne, wracamy do projektu intake'u zamiast brnąć dalej.
