# Jedno słowo na jedną rzecz — nazwy w Hubie 2 (P3.2)

Plik jest wynikiem przeglądu tekstów w `pwa/hub2/` (nowy interfejs; stary `pwa/hub/` pominięty). Sprawdziłem wszystkie 2516 kluczy z `pwa/hub2/i18n/pl.json` i ich angielskie odpowiedniki z `en.json` skryptem: szerokimi wzorami słów (usuń/wyrzuć/odrzuć/wyczyść, zapisz/zatwierdź/gotowe, nowy/załóż/utwórz/dodaj, pojemnik/miejsce/pudełko/luzem, włóż/odłóż/przenieś/wyjmij/wskaż/przypisz, notatka/uwagi, co to jest oraz angielskie odpowiedniki) po wartościach polskich i angielskich. Każdy trafiony klucz przeczytałem, a w razie wątpliwości czytałem kod, który go używa. Nie czytałem wszystkich 2516 wartości linia po linii, więc klucz z zupełnie innym słowem, którego wzory nie obejmują, mógł mi umknąć. (Pierwotnie to była tylko lista zmian; wdrożenie opisuje sekcja „Stan po wdrożeniu”.)

Powód: ta sama czynność nazywa się dziś kilkoma słowami (analiza `docs/analiza-2026-11-24-ujednolicenie-i-przeplywy.md`, sekcje A1, B pkt 8 i C6). Czytelnik, który nie jest programistą, musi wtedy zgadywać, czy „Wyrzuć”, „Usuń” i „Odrzuć” to to samo.

Dwa pliki towarzyszące:

- `/tmp/claude-1000/-home-claude-projects-BOM-manager-BOM-Manager/f6f2767d-4f5e-46fe-8a52-7e0d6a3ec121/scratchpad/nazwy-changes.json` — lista `{key, pl, en}` tylko dla zmienianych kluczy (do automatycznego wgrania w `pl.json` i `en.json`). Klucz `sort.plan_new_n` ma wartości mnogie (obiekt z formami `one/few/many/other`), reszta to zwykłe teksty.
- `/tmp/claude-1000/-home-claude-projects-BOM-manager-BOM-Manager/f6f2767d-4f5e-46fe-8a52-7e0d6a3ec121/scratchpad/nazwy-new-keys.json` — dwa nowe klucze (`proj.add`, `set.sec.add`), potrzebne, bo jeden klucz służy dziś jednocześnie za tytuł i za przycisk albo za dwa różne przyciski. Szczegóły w rozdziale „Zmiany w kodzie, bez których część tabeli nie zadziała”.

## Stan po wdrożeniu (2026-11-25)

Tabela poniżej została wgrana do `pwa/hub2/i18n/pl.json` i `en.json` (125 kluczy z tabeli, w tym 80 zmian polskich i 115 angielskich, wartości inne niż dotąd; plus 2 nowe klucze `proj.add`, `set.sec.add` oraz 2 klucze poprawione przy przeglądzie, razem 127 zmienionych i 2 nowe). Pliki zmieniły się tylko w liniach z wartościami (sprawdzone `git diff --stat`). Wersja plików w `pwa/hub2/index.html`: 206 → 207.

**Decyzje właściciela nad tabelą (1–8):**

1. Przycisk, który wkłada część do znanego pudełka, nazywa je: „Włóż do {code}” (`sort.put` w trybie sortowania — pudełko `box.code`; `boxes.find_put` w oknie wyszukiwania w pudełku — kod z `state.boxById`; `add.box.put` na karcie propozycji — `slot?.code || known.code`, trzy miejsca w `add.js`). W żadnym z tych miejsc przycisk nie pojawia się bez znanego pudełka, więc nie było potrzeby klucza zapasowego `<klucz>_code`; wartość kluczy ma `{code}` wprost. Tam, gdzie kodu nie ma („Włóż do pudełka”): `rec.place`, `add.place.title`, `add.place.btn`. `rec.place_to` już miał `{code}`.
2. `welcome.finish` = „Zacznij” / „Start”.
3. `proj.new` zostaje tytułem „Nowy projekt”; przycisk wejścia (`projects.js:123`) używa nowego `proj.add` „Dodaj projekt”. Przejrzałem wszystkie formularze tworzące rzecz: przycisk zatwierdzający musi mówić „Dodaj + rzecz”, tytuł „Nowe …”. Poprawiłem trzy, w których zatwierdzenie nowej rzeczy nazywało się „Zapisz”: okno nowego projektu (`projects.js`, `proj-form` bez `id` → `proj.add`), okno nowego pudełka (`boxes.js`, `box-name` bez `sheet.box` → `boxes.new_top`) i ostatni krok kreatora nowego pudełka (`boxwizard.js`, `wiz.box == null` → `boxes.new_top`). Edycja (z `id`/`box`) zostaje „Zapisz”. `common.tap_again_add_box` już mówi „dodać pudełko”. Zostaje świadomie: `unit.add` („Dodaj”) i `series.add`, `proj.add_line` (reguła „Dodaj” w formularzu z jedną rzeczą, pozycja „Do decyzji” 5); `rec.add_box`, `cam.add_camera` (tytuł i przycisk w jednym kluczu, pozycja 4).
4. `set.inv.create` zostaje „Dodaj kategorię” (formularz kategorii, `settings.js:462`); formularz działu używa `set.sec.add` „Dodaj dział” (`settings.js:522`).
5. `ai_note.title` = „Uwagi” / „Notes” w obu miejscach użycia (`card.js:632`, `review.js:111`).
6. Okruszek ekranu serii (`series.js:90`) pokazywał „Wpisz ręcznie”; teraz `series.mode` („Seria” / „Series”) — to nazwa tego sposobu w przełączniku trybów.
7. Wszystko z „Do decyzji”, czego nie dotknąłem powyżej: wybór z tabeli (rekomendacje), w tym `boxf.move_box` = „Przenieś pudełko”.
8. `pins.unlink` zostaje „Usuń opis”.

**Zaległości znalezione przy przeglądzie (poza tabelą):**

- `rec.next_one` („Odłóż następną” / „Put away the next one”): przycisk tylko pokazuje następną sztukę do włożenia (`rec-skip`, `recovery.js:388`), nic nie odkłada — „Odłóż” było mylące. Teraz „Następna” / „Next one”.
- `pw.file_kind` („Co to jest” — rodzaj pliku projektu): trzecie znaczenie tych samych słów. Teraz „Rodzaj pliku” / „File type”. Zostało „Co to jest” tylko w zdaniach do asystenta (`rec2.ask_default`, `pw.rev_what` — pytanie, nie etykieta).
- Trzy formularze tworzące rzecz, w których przycisk nazywał się „Zapisz” (punkt 3 wyżej).
- Pozostałe wyniki skanu słów zakazanych to dozwolone użycia z listy „Zostaje bez zmian” (test `test_p32_no_forbidden_word_is_left_outside_the_documented_exceptions` trzyma tę listę w kodzie). Twardych napisów w kodzie `pwa/hub2/*.js` i `*.html` nie ma (tylko adresy i wzory pól).

**Obcięcia (390 px i 1440 px):** nowe napisy są dłuższe („Włóż do pudełka”, „Dodaj pudełko i włóż”, „Wybierz pudełko…”), a przyciski mają `white-space:nowrap`. Test `test_p32_no_button_or_chip_is_clipped_and_nothing_scrolls_sideways` otwiera 19 ekranów (Szukaj, karta części, okno części, Pudełka, strona pudełka, okno „Włóż część z magazynu”, tryb sortowania, kolejka Do dodania z trzema rodzajami propozycji, ręczne dodawanie — każdy z pięciu kroków na telefonie, seria, Odzysk, Projekty z oknem nowego projektu, projekt, Ustawienia → Magazyn z formularzem kategorii i działu, sztuka, powitanie) po polsku na telefonie i komputerze oraz po angielsku na telefonie, i sprawdza każdy `.btn` i `.chip`: `scrollWidth <= clientWidth + 1`, brak wystawania poza kartę i ekran, brak poziomego przewijania strony. Wynik: żaden z nowych napisów nie jest obcięty, więc nie trzeba było zmieniać CSS ani wybierać krótszych wariantów (wyjątek zapisany wcześniej: `card.sug_move` = „Przenieś”). Z kontroli wyłączone są dwie rzeczy niezwiązane z brzmieniem: chip numeru części `.chip.no` („#129”, własny padding 2 px — 2 px nadmiaru, tekst niewidocznie ucięty) oraz przyciski bez tekstu (krzyżyk okna). Zrzuty z telefonu (po polsku): `/tmp/claude-1000/-home-claude-projects-BOM-manager-BOM-Manager/f6f2767d-4f5e-46fe-8a52-7e0d6a3ec121/scratchpad/p32-shots/`. Rzędy chipów filtrów, które przewijają się w bok celowo, nie liczą się jako wystawanie.

**Dziennik zgodności:** każdy ze zmienionych starych kluczy ma wpis `i18n` „zmieniona celowo” (propozycja P3.2) w `docs/zgodnosc-hub2-celowe.json`; test `test_hub2_texts_extend_the_old_ones_and_only_hub2_has_the_new_keys` dopuszcza zmianę starego tekstu tylko z takim wpisem.

## Siedem reguł i przyjęte decyzje

1. **Usuwanie.** Przycisk i komunikat mówią „Usuń” (z rzeczą, gdy przycisk jej potrzebuje). Nigdzie nie ma „Wyrzuć”. „Odrzuć” zostaje wyłącznie przy propozycji asystenta. „Wyczyść” zostaje wyłącznie przy opróżnianiu pola albo filtra, nie przy kasowaniu danych. W angielskim jeden czasownik: „Delete” (nie „Remove”, „Drop”, „Discard”); „Reject” tylko przy propozycji asystenta; „Clear” tylko przy polu lub filtrze.
2. **Zapis.** „Zapisz” (z rzeczą, np. „Zapisz pudełko”). „Zatwierdź” tylko przy propozycji asystenta. „Gotowe” tylko jako status albo filtr, nigdy jako przycisk zapisu. Przycisk, który tylko zamyka okno, nazywa się „Zamknij”.
3. **Tworzenie.** Przycisk wejścia i przycisk zatwierdzający formularz, które tworzą rzecz, mówią „Dodaj + rzecz” („Dodaj pudełko”, „Dodaj projekt”). Tytuł okna albo strony z formularzem to rzeczownik: „Nowe pudełko”, „Nowy projekt”. Nie ma „Załóż” ani „Utwórz” na żadnym przycisku; w angielskim „Add <rzecz>” na przyciskach, „New <rzecz>” w tytułach, bez „Create”.
4. **Miejsce przechowywania.** „Pudełko” (a „przegródka” to jej część). Nie „Pojemnik”, nie „Miejsce”, gdy chodzi o to samo pudełko. „Miejsce” i „Gdzie leży” zostają tam, gdzie pojęcie jest naprawdę ogólne (pudełko z przegródką, ale też wnętrze innej rzeczy albo brak pudełka) — każde takie użycie osądziłem po przeczytaniu kodu (rozdział „Zostaje bez zmian”).
5. **Notatki części.** Pole `notes` nazywa się „Uwagi” wszędzie. Napis „Notatka Asystenta AI” zostaje tylko tam, gdzie treść naprawdę pisze asystent (dowody niżej).
6. **„Co to jest”** ma dwa znaczenia, więc dostaje dwa napisy: tytuł kroku ręcznego dodawania → „1 · Nazwa”; etykieta pola opisu → „Opis” (we wszystkich trzech formularzach, które to pole mają).
7. **Wkładanie do pudełka i pokrewne.** „Włóż do pudełka”; gdy przycisk wskazuje konkretne pudełko: „Włóż do {code}” (np. „Włóż do M03”). Przenoszenie: „Przenieś”. Brak pudełka: „Bez pudełka” (nie „Luzem”). Wybieranie: „Wybierz pudełko” (nie „Inne pudełko…”, „Przypisz pudełko”, „Włóż tam”, „Włóż tutaj”, „Odłóż do”, samo „Włóż”). „Wyjmij z pudełka” jako czasownik czynności zostaje (przycisk faktycznie wyjmuje część).

Angielskie odpowiedniki reguły 7 (zostały takie, jakie już były w `en.json`, tylko ujednolicone): „Put in a box” / „Put in {code}”, „Move”, „No box”, „Choose a box”.

Zasada krótkich wariantów: tam, gdzie z braku miejsca użyłem krótszego napisu niż wzorzec, jest to powiedziane wprost w uwagach do wiersza (jedyny taki przypadek: `card.sug_move`, przycisk w dymku powiadomienia — „Przenieś”; komunikat obok nazywa pudełko).

## Podsumowanie liczb

| Reguła | Liczba kluczy | w tym zmiana tekstu polskiego | tylko angielski |
|---|---|---|---|
| 1 Usuwanie | 47 | 8 | 39 |
| 2 Zapis / „Gotowe” | 7 | 6 | 1 |
| 3 Tworzenie | 21 | 21 | 0 |
| 4 Pudełko / Pojemnik | 8 | 4 | 4 |
| 5 Uwagi | 1 | 1 | 0 |
| 6 Co to jest | 3 | 3 | 0 |
| 7 Włóż / przenieś / bez pudełka / wybierz | 38 | 37 | 1 |
| **Razem** | **125** | | |

Jeden klucz liczę raz, w regule głównej (np. `add.box.create` jest w regule 3, ale spełnia też regułę 7). Do tego 2 nowe klucze (rozdział „Zmiany w kodzie”).


## Tabela zmian

Kolumna „Gdzie” podaje pierwsze użycia klucza w `pwa/hub2/` (plik:linia) i rodzaj elementu. „Ryzyko ucięcia” dotyczy tylko przycisków: porównuję liczbę znaków (PL→PL, a gdy EN jest dłuższe, to ono). Przyciski mają `white-space:nowrap` (`pwa/hub2/hub.css:52`), więc dłuższy napis poszerza przycisk, a nie zawija się; ucięcie grozi tam, gdzie przyciski stoją w jednym rzędzie bez zawijania.

### Reguła 1 — usuwanie: „Usuń”, nigdy „Wyrzuć”

Liczba kluczy: **47** (w tym zmiana polskiego tekstu: 8, tylko angielskiego: 39).

Pierwsze 11 wierszy to zmiany polskie lub wyjątkowe (w tym trzy poprawki samego angielskiego dla „odrzucenia” i „odznaczenia”); pozostałe 36 wierszy to wyłącznie zamiana angielskiego „Remove/Removed” na „Delete/Deleted” (polski tekst już mówił „Usuń”).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `thing.discard` | thing.js:182 — przycisk | Wyrzuć tę rzecz | Usuń tę rzecz | Discard this item | Delete this item | nie |
| `thing.discard_slot` | thing.js:182 — przycisk | Wyrzuć — uszkodzone albo niewarte (zwolni {slot}) | Usuń — uszkodzone albo niewarte (zwolni {slot}) | Discard — damaged or not worth it (frees {slot}) | Delete — damaged or not worth it (frees {slot}) | nie |
| `out.drop` | add.js:523 — przycisk | Wyrzuć | Usuń | Drop | Delete | niskie (6→4 zn.) |
| `rec2.stage.rejected` | dynamicznie `rec2.stage.…` (cam-recovery.js:99) — status / chip | Wyrzucone przy weryfikacji — przegródka wolna | Odrzucone przy weryfikacji — przegródka wolna | Thrown out at review — the compartment is free | Rejected at review — the compartment is free | — |
| `out.blocked` | add.js:521 — status / chip | odrzucone: {why} | odmowa: {why} | refused: {why} | _bez zmian_ | — |
| `out.refused` | outbox-hub.js:90 — toast | Odrzucone: {error} | Odmowa: {error} | Refused: {error} | _bez zmian_ | — |
| `set.home.key_bad` | settings.js:689 — status / chip | {name}: klucz odrzucony ({error}). | {name}: klucz nie został przyjęty ({error}). | {name}: the key was refused ({error}). | _bez zmian_ | — |
| `pw.photo_removed` | projwork.js:438 — toast | Zdjęcie zdjęte z projektu (zostaje w kamerze) | Zdjęcie usunięte z projektu (zostaje w kamerze) | Photo removed from the project (the camera keeps it) | Photo deleted from the project (the camera keeps it) | — |
| `sort.dropped` | boxes.js:1264 — toast | Propozycja odrzucona. | _bez zmian_ | Proposal dropped. | Proposal rejected. | — |
| `chat.card.rejected` | chat.js:297 — status / chip | Odrzucone. | _bez zmian_ | Declined. | Rejected. | — |
| `sort.select_none` | add.js:65, boxes.js:785, recovery.js:163, recovery.js:177 — przycisk | Odznacz | _bez zmian_ | Clear | Deselect | niskie (7→7 zn.) |
| `card.photo_remove` | add.js:874, card.js:381, card.js:399 — przycisk | Usuń zdjęcie | _bez zmian_ | Remove photo | Delete photo | nie |
| `add.queue.remove` | add.js:513, add.js:589, add.js:1757 — przycisk | Usuń z kolejki | _bez zmian_ | Remove from queue | Delete from queue | nie |
| `add.queue.remove_title` | add.js:1754 — tytuł okna | Usunąć to zdjęcie z kolejki? | _bez zmian_ | Remove this photo from the queue? | Delete this photo from the queue? | — |
| `add.queue.removed` | add.js:1510 — toast | Usunięte z kolejki. | _bez zmian_ | Removed from the queue. | Deleted from the queue. | — |
| `set.store.remove_last` | settings.js:363 — przycisk | Usuń ostatnie pudełko | _bez zmian_ | Remove the last box | Delete the last box | nie |
| `hist.removed` | settings.js:852 — status / chip | usunięte | _bez zmian_ | removed | deleted | — |
| `proj.remove_line` | projects.js:252 — przycisk | Usuń pozycję | _bez zmian_ | Remove line | Delete line | nie |
| `rec.remove_box` | recovery.js:96 — przycisk | Usuń to pudełko | _bez zmian_ | Remove this box | Delete this box | nie |
| `cam.tip.marker` | dynamicznie `cam.tip.…` (cam-live.js:38) — podpowiedź | Klik stawia znacznik, klik w romb go usuwa. | _bez zmian_ | Click places a marker, click on a diamond removes it. | Click places a marker, click on a diamond deletes it. | — |
| `cam.u.marker_del` | cam-live.js:322 — status / chip | znacznik usunięty | _bez zmian_ | marker removed | marker deleted | — |
| `cam.u.marker_del_n` | cam-photos.js:288 — status / chip | znacznik {n} usunięty | _bez zmian_ | marker {n} removed | marker {n} deleted | — |
| `cam.u.markers_clear` | cam-photos.js:362 — status / chip | wszystkie znaczniki usunięte | _bez zmian_ | all markers removed | all markers deleted | — |
| `cs.remove` | cam-settings.js:50 — przycisk | Usuń kamerę | _bez zmian_ | Remove camera | Delete camera | nie |
| `cs.removed` | cam-settings.js:213 — toast | Kamera usunięta. | _bez zmian_ | Camera removed. | Camera deleted. | — |
| `rec2.remove` | cam-recovery.js:169 — przycisk | Usuń płytkę z odzysku | _bez zmian_ | Remove the board from recovery | Delete the board from recovery | nie |
| `pins.unlink` | pins.js:98 — przycisk | Usuń opis | _bez zmian_ | Remove description | Delete description | nie |
| `pw.remove` | github-settings.js:29, projwork.js:135, projwork.js:188, projwork.js:339 — przycisk | Usuń | _bez zmian_ | Remove | Delete | nie |
| `bench.remove_dev` | modules.js:60 — przycisk | Usuń | _bez zmian_ | Remove | Delete | nie |
| `cover.remove` | projwork.js:231 — przycisk | Usuń okładkę | _bez zmian_ | Remove cover | Delete cover | nie |
| `cover.removed` | projwork.js:424 — toast | Okładka usunięta | _bez zmian_ | Cover removed | Cover deleted | — |
| `wiz.size_hint` | boxwizard.js:164 — podpowiedź | Ile przegródek jest w pionie (wiersze) i w poziomie (kolumny)? Ścianki usuniesz w następnym kroku. | _bez zmian_ | How many compartments top to bottom (rows) and left to right (columns)? You remove walls in the next step. | How many compartments top to bottom (rows) and left to right (columns)? You delete walls in the next step. | — |
| `wiz.grid_hint` | boxwizard.js:176 — podpowiedź | Kliknij ściankę między przegródkami, żeby ją usunąć. Kliknij usuniętą, żeby ją przywrócić. Przegródka bierze numer swojej pierwszej komórki. | _bez zmian_ | Tap a wall between compartments to remove it. Tap a removed one to put it back. A compartment takes the number of its first cell. | Tap a wall between compartments to delete it. Tap a deleted one to put it back. A compartment takes the number of its first cell. | — |
| `wiz.wall_take` | boxwizard.js:144, boxwizard.js:148 — przycisk | Usuń ściankę | _bez zmian_ | Remove the wall | Delete the wall | nie |
| `ast.api_key_clear` | settings.js:300 — przycisk | Usuń klucz | _bez zmian_ | Remove the key | Delete the key | nie |
| `hist.what.removed` | dynamicznie `hist.what.…` (settings.js:924) — etykieta | Usunięte | _bez zmian_ | Removed | Deleted | — |
| `card.photo_removed` | card.js:832 — toast | Zdjęcie usunięte | _bez zmian_ | Photo removed | Photo deleted | — |
| `pw.file_removed` | projwork.js:432 — toast | Usunięty plik {name} | _bez zmian_ | Removed file {name} | Deleted file {name} | — |
| `pw.link_removed` | projwork.js:477 — toast | Link usunięty | _bez zmian_ | Link removed | Link deleted | — |
| `pl.line_removed` | projects.js:356 — toast | Pozycja usunięta z listy | _bez zmian_ | Line removed from the list | Line deleted from the list | — |
| `common.tap_again` | core.js:371 — podpowiedź | Stuknij jeszcze raz, by usunąć | _bez zmian_ | Tap again to remove | Tap again to delete | — |
| `proj.line_more` | projects.js:99 — podpowiedź | Powiąż, edytuj albo usuń tę pozycję | _bez zmian_ | Link, edit or remove this line | Link, edit or delete this line | — |
| `add.bulk_q_hint` | add.js:709 — podpowiedź | Zaznacz zdjęcia, żeby poprosić o rozpoznanie albo usunąć kilka naraz. | _bez zmian_ | Tick photos to ask for recognition or remove several at once. | Tick photos to ask for recognition or delete several at once. | — |
| `add.delete_sel` | add.js:709, add.js:1750, add.js:1753 — przycisk | Usuń zaznaczone ({n}) | _bez zmian_ | Remove selected ({n}) | Delete selected ({n}) | nie |
| `add.deleted_n` | add.js:1498 — toast | Usunięte z kolejki: {n} | _bez zmian_ | Removed from the queue: {n} | Deleted from the queue: {n} | — |
| `inside.line_remove` | inside.js:46 — przycisk | Usuń linijkę | _bez zmian_ | Remove the line | Delete the line | nie |
| `inside.line_removed` | inside.js:233 — toast | Linijka usunięta. | _bez zmian_ | Line removed. | Line deleted. | — |

Uwagi do wierszy:

- `thing.discard`: Kasuje całą pozycję kolejki razem ze zdjęciami (queue.py:818 `delete()`), więc „Usuń”.
- `out.drop`: Poczekalnia zdjęć w telefonie.
- `rec2.stage.rejected`: Etap `rejected` = odrzucona propozycja asystenta (recovery.py:732), więc „Odrzucone” jest tu poprawne; znika „Wyrzucone”.
- `out.blocked`: To odmowa serwera, nie odrzucenie propozycji asystenta.
- `out.refused`: j.w.
- `set.home.key_bad`: Klucz dostawcy, nie propozycja asystenta.
- `pw.photo_removed`: Odpięcie od projektu, nie skasowanie pliku; nawias to wyjaśnia. Patrz „Do decyzji”.
- `sort.dropped`: Tylko EN: „dropped” → „rejected” (odrzucenie propozycji asystenta).
- `chat.card.rejected`: Tylko EN: „Declined” → „Rejected” (karta propozycji asystenta w czacie).
- `sort.select_none`: Tylko EN: „Clear” zarezerwowane dla pola/filtra; PL „Odznacz” już poprawne.

### Reguła 2 — zapis: „Zapisz”; „Gotowe” tylko jako status

Liczba kluczy: **7** (w tym zmiana polskiego tekstu: 6, tylko angielskiego: 1).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `quick.done` | boxes.js:1012 — przycisk | Gotowe | Zamknij | Done | Close | niskie (6→7 zn.) |
| `cam.done` | cam-live.js:186 — przycisk | Gotowe | Zamknij | Done | Close | niskie (6→7 zn.) |
| `thing.done` | thing.js:176 — przycisk | Gotowe | Zamknij | Done | Close | niskie (6→7 zn.) |
| `pick.bag_done` | boxes.js:1042 — przycisk | Gotowe | Zamknij | Done | Close | niskie (6→7 zn.) |
| `welcome.finish` | welcome.js:55 — przycisk | Gotowe | Zacznij | Finish | Start | niskie (6→7 zn.) |
| `thing.recognize` | add.js:1718, thing.js:178 — przycisk | Gotowe — rozpoznaj | Rozpoznaj | Done — recognise | Recognise | nie |
| `pw.rev_record` | projwork.js:277 — przycisk | Zapisz | _bez zmian_ | Record | Save | nie |

Uwagi do wierszy:

- `quick.done`: Zamyka okno „szybka edycja pudełka” (`sheet-close`); każda zmiana w tym oknie zapisuje się od razu.
- `cam.done`: Zamyka panel ekspozycji (`cam-exposure`); suwaki działają na żywo.
- `thing.done`: `sheet-close` po zleceniu rozpoznania; nic do zapisania.
- `pick.bag_done`: `sheet-close`; pudełko jest już zapisane (pick.bag_set).
- `welcome.finish`: Ostatni krok powitania: ustawia znacznik „obejrzane” i przechodzi do Szukaj; nic do zapisania. Decyzja właściciela: „Zacznij” (nie „Zamknij”).
- `thing.recognize`: Zleca rozpoznanie (`thing-recognize`; w oknie „Opisz tekstem” wysyła listę). „Gotowe” nie jest zapisem ani statusem.
- `pw.rev_record`: Tylko EN: „Record” → „Save”.

### Reguła 3 — tworzenie: „Dodaj + rzecz” na przyciskach, „Nowe …” w tytułach

Liczba kluczy: **21** (w tym zmiana polskiego tekstu: 21, tylko angielskiego: 0).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `boxes.new_top` | boxes.js:520, boxes.js:567 — przycisk | Nowe pudełko | Dodaj pudełko | New box | Add box | niskie (12→13 zn.) |
| `pick.new_box` | boxes.js:1046 — przycisk | Nowe pudełko | Dodaj pudełko | New box | Add box | niskie (12→13 zn.) |
| `thing.box_new` | brak użycia w kodzie — przycisk | Nowe pudełko | Dodaj pudełko | New box | Add box | niskie (12→13 zn.) |
| `wiz.new_for_piece` | brak użycia w kodzie — przycisk | Nowe pudełko (kreator) | Dodaj pudełko (kreator) | New box (creator) | Add box (wizard) | wysokie (22→23 zn.) |
| `rec.new_board` | recovery.js:290 — przycisk | Nowa płytka z kamery | Dodaj płytkę z kamery | New board from the camera | Add a board from the camera | wysokie (20→21 zn.) |
| `rec2.new_board` | cam-recovery.js:77 — przycisk | Nowa płytka | Dodaj płytkę | New board | Add board | niskie (11→12 zn.) |
| `rec2.new_board_hint` | cam-recovery.js:78 — podpowiedź | Nowa płytka = zdjęcie z kamery. Wykadruj całą płytkę i opisz ją jednym zdaniem. | Dodanie płytki to zdjęcie z kamery. Wykadruj całą płytkę i opisz ją jednym zdaniem. | A new board = a photo from the camera. Frame the whole board and describe it in one sentence. | Adding a board is a photo from the camera. Frame the whole board and describe it in one sentence. | — |
| `set.inv.new` | settings.js:494 — przycisk | Nowa | Dodaj kategorię | New | Add category | średnie (4→15 zn.) |
| `set.inv.create` | settings.js:462, settings.js:522 — przycisk | Utwórz | Dodaj kategorię | Create | Add category | średnie (6→15 zn.) |
| `card.sug_create` | card.js:349 — przycisk | Załóż pudełko „{name}” (czeka {n} części) | Dodaj pudełko „{name}” (czeka {n} części) | Create box “{name}” ({n} parts wait) | Add box “{name}” ({n} parts wait) | nie |
| `add.box.create` | add.js:369, add.js:485 — przycisk | Załóż i włóż tam | Dodaj pudełko i włóż | Create and put it there | Add box and put in | średnie (16→20 zn.) |
| `add.box.create_q` | add.js:1359, add.js:1384 — okno potwierdzenia | Założyć nowe pudełko „{name}”? | Dodać nowe pudełko „{name}”? | Create a new box “{name}”? | Add a new box “{name}”? | — |
| `add.place.new_btn` | add.js:1732 — przycisk | Załóż to pudełko i odłóż | Dodaj pudełko i włóż | Create this box and put it away | Add box and put in | nie |
| `boxes.none_hint` | boxes.js:519 — podpowiedź | Załóż pierwszy karton; kuwety i przegrody dodasz w środku. | Dodaj pierwszy karton; kuwety i przegrody dodasz w środku. | Make the first carton; trays and compartments go inside it. | Add the first carton; trays and compartments go inside it. | — |
| `proj.none` | projects.js:126, projwork.js:265 — podpowiedź | Nie ma jeszcze projektów. Załóż nowy albo zaimportuj docs/BOM.md projektu. | Nie ma jeszcze projektów. Dodaj nowy albo zaimportuj docs/BOM.md projektu. | No projects yet. Create one, or import a project's docs/BOM.md. | No projects yet. Add one, or import a project’s docs/BOM.md. | — |
| `manual.same_part_hint` | add.js:769 — podpowiedź | To ta sama część? Dołóż stan zamiast tworzyć nową. | To ta sama część? Dołóż stan zamiast dodawać nową. | The same part? Add stock to it instead of making a new one. | The same part? Add stock to it instead of adding a new one. | — |
| `sort.new_title` | boxes.js:748 — etykieta | Pudełka, które asystent proponuje założyć | Pudełka, które asystent proponuje dodać | Boxes the assistant proposes to create | Boxes the assistant proposes to add | — |
| `sort.plan_new_n` | boxes.js:761 — etykieta | one: {n} nowe pudełko do założenia ‖ few: {n} nowe pudełka do założenia ‖ many: {n} nowych pudełek do założenia ‖ other: {n} nowego pudełka do założenia | one: {n} nowe pudełko do dodania ‖ few: {n} nowe pudełka do dodania ‖ many: {n} nowych pudełek do dodania ‖ other: {n} nowego pudełka do dodania | one: {n} new box worth making ‖ other: {n} new boxes worth making | one: {n} new box to add ‖ other: {n} new boxes to add | — |
| `inside.promote` | inside.js:45 — przycisk | Zrób kartę | Dodaj kartę | Make a card | Add a card | niskie (10→11 zn.) |
| `inside.promote_go` | inside.js:157 — przycisk | Zrób kartę | Dodaj kartę | Make the card | Add the card | niskie (10→11 zn.) |
| `unit.new_title` | units.js:270 — tytuł okna | Dodaj sztukę | Nowa sztuka | Add a piece | New unit | — |

Uwagi do wierszy:

- `boxes.new_top`: Przycisk wejścia (tytuł okna `boxes.new_title` zostaje „Nowe pudełko”).
- `thing.box_new`: Brak użycia w kodzie (martwy klucz) — zmiana dla spójności.
- `wiz.new_for_piece`: Brak użycia w kodzie (martwy klucz). EN „creator” → „wizard” tylko jeśli właściciel chce; na razie zostawiam „creator”.
- `rec.new_board`: Link-przycisk do Odzysku z kamery.
- `rec2.new_board`: Przycisk z plusem „+ …”.
- `rec2.new_board_hint`: Podpowiedź nazywa przycisk, więc idzie za nim.
- `set.inv.new`: Przycisk otwierający formularz nowej kategorii.
- `set.inv.create`: Ten sam klucz jest użyty dwa razy: formularz kategorii (settings.js:462) i formularz działu (settings.js:522). Dział wymaga nowego klucza `set.sec.add`.
- `add.box.create`: Także reguła 7.
- `add.box.create_q`: `window.confirm` (add.js:1359, 1384).
- `add.place.new_btn`: Także reguła 7.
- `sort.plan_new_n`: Wartość mnoga (obiekty plural). Uwaga: „do dodania” brzmi jak nazwa zakładki „Do dodania” — patrz „Do decyzji”.
- `inside.promote`: „Zrób kartę” nie jest na liście zakazanych, ale tworzy rzecz — stosuję wzorzec „Dodaj + rzecz”. Patrz „Do decyzji”.
- `inside.promote_go`: j.w.
- `unit.new_title`: Tytuł formularza tworzenia (units.js:270) — rzeczownik „Nowa …”; przycisk `unit.add_one` zostaje „Dodaj sztukę”.

### Reguła 4 — „Pudełko”, nie „Pojemnik”

Liczba kluczy: **8** (w tym zmiana polskiego tekstu: 4, tylko angielskiego: 4).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `set.inv.bags_title` | settings.js:395 — etykieta | Pojemniki zbiorcze na torebki | Pudełka zbiorcze na torebki | Collecting containers for bags | Collecting boxes for bags | — |
| `boxes.bags` | boxes.js:377 — status / chip | zbiorczy na torebki | zbiorcze na torebki | container for bags | collecting box for bags | — |
| `tip.box` | core.js:219 — podpowiedź | Pudełko {code}: kod z etykiety pudełka. Litera to rodzaj pojemnika (objaśnienie w Ustawienia → Magazyn), liczba mówi które; liczba po „/” albo „-” to przegródka. | Pudełko {code}: kod z etykiety pudełka. Litera to rodzaj pudełka (objaśnienie w Ustawienia → Magazyn), liczba mówi które; liczba po „/” albo „-” to przegródka. | Box {code}: the code on the box label. The letter is the kind of container (legend in Settings → Inventory), the number says which one; a number after “/” or “-” is the compartment. | Box {code}: the code on the box label. The letter is the kind of box (legend in Settings → Inventory), the number says which one; a number after “/” or “-” is the compartment. | — |
| `manual.step.where` | add.js:900, add.js:935 — tytuł okna | 3 · Gdzie | 3 · Pudełko | 3 · Where | 3 · Box | — |
| `pb.narrow` | projboard.js:128 — podpowiedź | Wstaw blok z powrotem do kolumny | _bez zmian_ | Put this box back in a column | Put this block back in a column | — |
| `pb.drag` | projboard.js:135 — podpowiedź | Przeciągnij, żeby przestawić blok (działają też strzałki) | _bez zmian_ | Drag to move this box (arrow keys work too) | Drag to move this block (arrow keys work too) | — |
| `pb.drop_top` | projboard.js:143 — podpowiedź | Upuść tutaj — blok zajmie całą szerokość | _bez zmian_ | Drop here — the box takes the full width | Drop here — the block takes the full width | — |
| `pb.wide` | projboard.js:128 — podpowiedź | Rozciągnij blok na całą szerokość | _bez zmian_ | Make this box full width | Make this block full width | — |

Uwagi do wierszy:

- `set.inv.bags_title`: To typ pudełka (litera kodu), nie osobny rodzaj „pojemnika” (settings.js:388-395).
- `boxes.bags`: Chip obok kodu pudełka (boxes.js:377); „zbiorcze” odnosi się do pudełka.
- `manual.step.where`: Krok zawiera tylko wybór pudełka (`boxChoices()`, add.js:935), więc nie jest „ogólnym miejscem”.
- `pb.narrow`: Tylko EN: „box” oznaczało tu blok układu tablicy projektu (PL „blok”) i kolidowało z „box” = pudełko magazynowe.
- `pb.drag`: Tylko EN: „box” oznaczało tu blok układu tablicy projektu (PL „blok”) i kolidowało z „box” = pudełko magazynowe.
- `pb.drop_top`: Tylko EN: „box” oznaczało tu blok układu tablicy projektu (PL „blok”) i kolidowało z „box” = pudełko magazynowe.
- `pb.wide`: Tylko EN: „box” oznaczało tu blok układu tablicy projektu (PL „blok”) i kolidowało z „box” = pudełko magazynowe.

### Reguła 5 — pole `notes` zawsze „Uwagi”

Liczba kluczy: **1** (w tym zmiana polskiego tekstu: 1, tylko angielskiego: 0).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `ai_note.title` | card.js:632, review.js:111 — etykieta | Notatka Asystenta AI | Uwagi | AI assistant note | Notes | — |

Uwagi do wierszy:

- `ai_note.title`: Użyte w card.js:632 (pole `notes` w „Edytuj pola”) i w review.js:111 (nagłówek sekcji, która pokazuje `card.notes`). Dowody w rozdziale „Uwagi”.

### Reguła 6 — „Co to jest” ma dwa znaczenia, więc dwa napisy

Liczba kluczy: **3** (w tym zmiana polskiego tekstu: 3, tylko angielskiego: 0).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `field.what` | add.js:927, add.js:1671, card.js:627 — etykieta | Co to jest | Opis | What it is | Description | — |
| `manual.step.what` | add.js:898, add.js:945, add.js:968 — tytuł okna | 1 · Co to jest | 1 · Nazwa | 1 · What is it | 1 · Name | — |
| `manual.name_first` | add.js:1555 — toast | Najpierw wpisz, co to jest. | Najpierw wpisz nazwę. | Type what it is first. | Type the name first. | — |

Uwagi do wierszy:

- `field.what`: Etykieta pola opisu: add.js:927, add.js:1671, card.js:627 (backend: `what` → `description`, warsztat_edit.py:50-51).
- `manual.step.what`: Krok 1 to wyszukiwanie + nazwa (add.js:898, 945, 968); podsumowanie kroku pokazuje nazwę.
- `manual.name_first`: Komunikat po próbie przejścia dalej bez nazwy (add.js:1555).

### Reguła 7 — włóż / przenieś / bez pudełka / wybierz pudełko

Liczba kluczy: **38** (w tym zmiana polskiego tekstu: 37, tylko angielskiego: 1).

| Klucz | Gdzie (plik:linia) i rodzaj | PL teraz | PL nowe | EN teraz | EN nowe | Ryzyko ucięcia |
|---|---|---|---|---|---|---|
| `box.loose` | add.js:857, add.js:892, add.js:980, boxes.js:239, boxes.js:909, core.js:225, find.js:357, pick.js:145, series.js:81 — status / chip | luzem | bez pudełka | loose | no box | — |
| `boxes.loose_hint` | find.js:358 — etykieta | Luzem — części bez pudełka | Bez pudełka | Loose — parts without a box | No box | — |
| `card.lot_loose` | card.js:633 — etykieta | luzem | bez pudełka | loose | no box | — |
| `unit.loose` | units.js:194, units.js:195, units.js:257 — etykieta | luzem | bez pudełka | loose | no box | — |
| `add.box.loose` | add.js:321, add.js:477 — przycisk | Luzem | Bez pudełka | Loose | No box | niskie (5→11 zn.) |
| `add.box.stays_loose` | add.js:344, add.js:482 — podpowiedź | Zostaje luzem — zatwierdź i wydrukuj etykietę; do pudełka później | Zostaje bez pudełka — zatwierdź i wydrukuj etykietę; do pudełka później | Stays loose — approve and print the bag label; sort it later | Stays without a box — approve and print the bag label; put it in a box later | — |
| `card.unboxed` | card.js:821 — toast | Wyjęte z {code} — teraz luzem | Wyjęte z {code} — teraz bez pudełka | Taken out of {code} — now loose | Taken out of {code} — now without a box | — |
| `sort.taken_out` | boxes.js:1256 — toast | Wróciło do części luzem | Wróciło do części bez pudełka | Back in the loose pile | Back among the parts with no box | — |
| `sort.undone` | boxes.js:1144 — toast | Cofnięte — części znów leżą luzem. | Cofnięte — części znów są bez pudełka. | Taken back — the parts are loose again. | Taken back — the parts have no box again. | — |
| `inside.out_loose` | inside.js:140 — przycisk | Luzem, bez pudełka | Bez pudełka | Loose, no box | No box | nie |
| `inside.taken` | inside.js:173 — toast | Wyjęte — leży luzem. | Wyjęte — jest bez pudełka. | Taken out — it lies loose. | Taken out — it has no box. | — |
| `inside.out_hint` | inside.js:138 — podpowiedź | Do pudełka albo na razie luzem — tryb sortowania zapyta o to później. | Do pudełka albo na razie bez pudełka — tryb sortowania zapyta o to później. | Into a box, or loose for now — sort mode will ask about it later. | Into a box, or no box for now — sort mode will ask about it later. | — |
| `boxes.fill_from_loose` | boxes.js:391 — przycisk | Włóż części z listy „luzem” | Włóż części z listy „Bez pudełka” | Put parts in from the “loose” list | Put parts in from the “No box” list | wysokie (27→33 zn.) |
| `tip.loose` | core.js:225 — podpowiedź | Jeszcze w żadnym pudełku — leży luzem. Tryb sortowania (Pudełka → Sortuj) odkłada części luzem. | Ta część nie ma jeszcze pudełka. Tryb sortowania (Pudełka → Sortuj) pomaga włożyć części do pudełek. | Not in any box yet — it lies loose. Sort mode (Boxes → Sort) puts loose parts away. | This part has no box yet. Sort mode (Boxes → Sort) helps put parts into boxes. | — |
| `boxes.empty` | boxes.js:401 — podpowiedź | Pusto. Wrzuć tu części z kupki „Bez pudełka”. | Pusto. Włóż tu części z kupki „Bez pudełka”. | Empty. Put parts here from the “No box” pile. | _bez zmian_ | — |
| `boxes.find_put` | boxes.js:427 — przycisk | Włóż tutaj | Włóż do {code} | Put here | Put in {code} | średnie (10→15 zn.) |
| `add.box.put` | add.js:358, add.js:369, add.js:485 — przycisk | Włóż tam | Włóż do {code} | Put it there | Put in {code} | średnie (8→15 zn.) |
| `card.sug_move` | card.js:900 — przycisk | Przenieś tam | Przenieś | Move there | Move | nie |
| `add.assign_box` | add.js:1145 — przycisk | Przypisz pudełko | Wybierz pudełko | Assign a box | Choose a box | nie |
| `thing.box_pick` | brak użycia w kodzie — przycisk | Wskaż pudełko | Wybierz pudełko | Choose a box | _bez zmian_ | średnie (13→15 zn.) |
| `thing.slot_hint` | thing.js:168 — podpowiedź | Element z płytki, który odkładasz do przegródki tymczasowej. Inna przegródka: „Wskaż pudełko” → „Przegródka odzysku”. | Element z płytki, który wkładasz do przegródki tymczasowej. Inna przegródka: „Wybierz pudełko” → „Przegródka odzysku”. | A part from a board that you put into a temporary compartment. Another compartment: Choose a box → Recovery compartment. | _bez zmian_ | — |
| `add.box.other` | add.js:358, add.js:361, add.js:369, add.js:485, recovery.js:329 — przycisk | Inne pudełko… | Wybierz pudełko… | Other box… | Choose a box… | średnie (13→16 zn.) |
| `rec.other_box` | add.js:1740 — przycisk | Inne pudełko… | Wybierz pudełko… | Other box… | Choose a box… | średnie (13→16 zn.) |
| `manual.box_other` | brak użycia w kodzie — przycisk | Inne pudełko… | Wybierz pudełko… | Other box… | Choose a box… | średnie (13→16 zn.) |
| `boxf.move_box` | boxes.js:384 — przycisk | Włóż do innego pudełka | Przenieś pudełko | Put into another box | Move box | nie |
| `pick.title_parent` | boxes.js:1031 — tytuł okna | Włóż to pudełko do… | Przenieś to pudełko do… | Put this box into… | Move this box into… | — |
| `sort.put` | boxes.js:673 — przycisk | Włóż | Włóż do {code} | Put in | Put in {code} | średnie (4→15 zn.) |
| `rec.place` | recovery.js:308 — przycisk | Odłóż | Włóż do pudełka | Put away | Put in a box | średnie (5→15 zn.) |
| `rec.place_to` | recovery.js:266 — przycisk | Odłóż do {code} | Włóż do {code} | Put away to {code} | Put in {code} | nie |
| `rec.many_plan` | recovery.js:161 — przycisk | Odłóż wg planu asystenta ({n}) | Włóż wg planu asystenta ({n}) | Put away as the assistant planned ({n}) | Put in as the assistant planned ({n}) | nie |
| `add.place.btn` | brak użycia w kodzie — przycisk | Odłóż | Włóż do pudełka | Put away | Put in a box | średnie (5→15 zn.) |
| `add.place.title` | add.js:1724 — tytuł okna | Odłóż · {slot} | Włóż do pudełka · {slot} | Put away · {slot} | Put in a box · {slot} | — |
| `boxes.moved` | boxes.js:453, boxes.js:502 — toast | Przełożone do {code} | Przeniesione do {code} | Moved to {code} | _bez zmian_ | — |
| `sort.moved` | boxes.js:844, card.js:913 — toast | Przełożone do {code} | Przeniesione do {code} | Moved to {code} | _bez zmian_ | — |
| `boxes.drag_hint` | boxes.js:399 — podpowiedź | Przeciągnij część z listy na przegródkę, żeby ją tam przełożyć. | Przeciągnij część z listy na przegródkę, żeby ją tam przenieść. | Drag a part from the list onto a compartment to move it there. | _bez zmian_ | — |
| `add.place.body` | add.js:1725 — podpowiedź | {name} — przełóż z tej przegródki i wskaż, dokąd trafiło. | {name} — przenieś z tej przegródki i wybierz, dokąd trafiło. | {name} — take it out of this slot and say where it went. | {name} — move it from this slot and choose where it went. | — |
| `add.place.hint` | brak użycia w kodzie — podpowiedź | Rozpoznane sztuki z odzysku. Przełóż z przegródki do pudełka i potwierdź — przegródka się zwolni. | Rozpoznane sztuki z odzysku. Przenieś z przegródki do pudełka i potwierdź — przegródka się zwolni. | Recognised pieces from recovery. Move each from its slot to a box and confirm — the slot becomes free. | _bez zmian_ | — |
| `add.approve_put_print` | add.js:438 — przycisk | Zatwierdź, włóż i drukuj | _bez zmian_ | Approve, put away and print | Approve, put in and print | nie |

Uwagi do wierszy:

- `box.loose`: Chip stanu (core.js:225, add.js:857, boxes.js:239, units).
- `boxes.loose_hint`: Wiersz na liście „Pudełka” (find.js:358) z licznikiem części.
- `card.lot_loose`: Podstawiane do etykiety „Notatka przy pudełku: {where}”.
- `unit.loose`: Opcja listy miejsc sztuki (units.js:194, 257).
- `add.box.loose`: Przycisk w propozycji (add.js:321, 477): zostaw bez pudełka.
- `inside.out_loose`: Przycisk w oknie wyjmowania z rzeczy (inside.js:140).
- `boxes.fill_from_loose`: Nazwa listy jest ta sama co `lists.no_box`.
- `tip.loose`: Podpowiedź do chipa „bez pudełka”.
- `boxes.empty`: PL „Wrzuć” → „Włóż”; EN już „Put”.
- `boxes.find_put`: Przycisk w każdym wierszu listy (boxes.js:427). Opcjonalnie `{code}` — kod jest tam znany.
- `add.box.put`: add.js:358, 369, 485; nazwa pudełka stoi tuż nad przyciskiem. Opcjonalnie `{code}` (wymaga zmiany wywołania).
- `card.sug_move`: KRÓTKI WARIANT ZE WZGLĘDU NA MIEJSCE: akcja w toaście (card.js:900); komunikat obok nazywa pudełko.
- `add.assign_box`: Akcja w toaście po zatwierdzeniu (add.js:1145).
- `thing.box_pick`: EN już „Choose a box”. Brak użycia w kodzie (martwy klucz).
- `thing.slot_hint`: Nazwa przycisku w cudzysłowie idzie za zmianą; „odkładasz” → „wkładasz”.
- `add.box.other`: add.js:358-485, recovery.js:329.
- `rec.other_box`: add.js:1740.
- `manual.box_other`: Brak użycia w kodzie (martwy klucz).
- `boxf.move_box`: To przenosi pudełko do innego pudełka (zagnieżdżenie), więc „Przenieś”, nie „Wybierz”. Patrz „Do decyzji”.
- `pick.title_parent`: Tytuł okna wyboru rodzica.
- `sort.put`: Przycisk w każdym wierszu trybu sortowania (boxes.js:673) — najwięcej powtórzeń na ekranie.
- `rec.place`: recovery.js:308 (przycisk przy każdej sztuce).
- `rec.place_to`: recovery.js:266, kod jest znany.
- `rec.many_plan`: Zbiorczy przycisk w Odzysku.
- `add.place.btn`: Brak użycia w kodzie (martwy klucz).
- `add.place.title`: Tytuł okna (add.js:1724).
- `boxes.moved`: PL „Przełożone” → „Przeniesione” (reguła: przenoszenie = Przenieś).
- `sort.moved`: j.w.
- `add.approve_put_print`: Tylko EN: „put away” → „put in”.

## Reguła 5 — dowody: które pole to które

Wszystkie ścieżki: `192.0.2.19:~/projects/electronics-DIY/hobbylab-hub/…` (lokalny dysk `192.0.2.19`).

**Jedno pole `notes` występuje pod dwoma różnymi napisami — to ten sam kawałek danych.**

- Karta części, okno „Edytuj pola”: `pwa/hub2/card.js:632` — `field('notes', t('ai_note.title'), c.notes, 'area')`. Napis to dziś „Notatka Asystenta AI”.
- Ręczne dodawanie: `pwa/hub2/add.js:928` — `field('notes', t('card.notes'), 'area')` → „Uwagi”.
- Poprawianie propozycji: `pwa/hub2/add.js:1672` — `f('note', t('card.notes'), pay.note, 'area')` → „Uwagi”.
- Zapis z karty: `bom_agent/warsztat_edit.py:50-54` — `what` → `description`, `notes` → `notes` (to samo pole części `part.notes`, odczyt `bom_agent/warsztat.py:381`, `bom_agent/contents.py:255`).
- Nagłówek sekcji w głównej kolumnie karty: `pwa/hub2/review.js:97-120` (`aiNoteSection`) pokazuje `card.notes` i pod nim notatkę człowieka dla asystenta oraz odpowiedź asystenta; nagłówek to ten sam klucz `ai_note.title`. Komentarz w kodzie (`review.js:93-96`) mówi, że stoi „w miejsce dawnych Uwag”.

**Czy pole `notes` pisze asystent?** Częściowo, więc nie jest to „notatka asystenta”:

- Przy zatwierdzeniu propozycji `note` z propozycji staje się `notes` części (`bom_agent/intake/commit.py:645`, `notes=spec.note`) — a `note` w propozycji pisze asystent (`bom_agent/mcp_server.py:387`: „napisz to w `note`, ustaw `needs_review=true`”).
- Przy ponownej analizie asystent nie nadpisuje uwag, tylko dopisuje akapit „Asystent (data): …” (`bom_agent/mcp_server.py:397-399`, reguły `REVIEW_RULES`).
- Ale człowiek też je pisze: przy ręcznym dodawaniu (`add.js:928`; `bom_agent/manual_add.py:97` przekazuje je asystentowi jako „Notes”) i przy każdej edycji karty.
- Wniosek: to wspólne pole „Uwagi”, mieszane (człowiek + asystent). Napis „Notatka Asystenta AI” w oknie edycji był nieprawdziwy — człowiek edytuje tam własny tekst.

**Osobne pola, które naprawdę zapisuje asystent (tu etykieta z „asystentem” jest uzasadniona):**

| Pole | Dowód | Napis dziś | Decyzja |
|---|---|---|---|
| `note` w propozycji (do zatwierdzenia) | `add.js:416` wyświetla `pay.note` ze znaczkiem `src ai`; pisze je asystent (`mcp_server.py:387`) | `add.assistant_note` = „Uwaga” | zostaje; patrz „Do decyzji” (może „Uwagi asystenta”) |
| odpowiedź asystenta na notatkę człowieka | `bom_agent/web.py:2504-2507` (`answer` = notatka paczki zadań), `pwa/hub2/review.js:75-76` | `review.answer` = „Asystent:” | zostaje |
| powód oceny przydatności (`why`) | `bom_agent/store/sqlite.py:1557`, `card.js:470` | `card.rating.by` = „Asystent · {data}” | zostaje |
| notatka przy stanie / pudełku (`stock_note`, `desc` stanu) | `mcp_server.py:1240` („to, co zapisano przy przyjęciu”), `card.js:633`, `warsztat_edit.py:74-79` | `card.lot_note` = „Notatka przy pudełku: {gdzie}” | osobne pole, nie `notes` — zostaje (patrz „Do decyzji”) |
| notatka człowieka dla asystenta (zlecenie ponownej analizy) | `web.py:2507` (`note`), `review.js:73`, `add.again_title` | „Notatka dla asystenta”, „Twoja notatka:” | to wiadomość, nie pole części — zostaje |

**Co wynika dla tabeli:** jedyna zmiana to wartość klucza `ai_note.title` → „Uwagi” / „Notes”. Ten klucz jest użyty w dwóch miejscach (okno edycji `card.js:632` i nagłówek sekcji `review.js:111`), więc jedna zmiana wartości naprawia oba i nie trzeba ruszać kodu. Jeśli właściciel zechce zachować w nagłówku sekcji odniesienie do asystenta (bo sekcja zawiera też rozmowę z asystentem), trzeba będzie rozdzielić klucze — patrz „Do decyzji”.

## Zostaje bez zmian i dlaczego

**Reguła 1 — słowa, które pasują.**

- `add.reject`, `add.reject_title`, `add.reject_sel`, `add.rejected`, `add.rejected_n`, `add.reject_body`, `sort.dropped` (PL), `chat.card.rejected` (PL), `rec2.stage.rejected` (po zmianie): „Odrzuć/Odrzucone” stoi tylko przy propozycji asystenta.
- `find.category.clear`, `find.package.clear`, `find.clear_filters`, `cam.f.clear`, `a11y.clear_search`: „Wyczyść” opróżnia filtr albo pole wyszukiwania.
- `cam.to_trash`, `cam.trash`, `cam.trash_empty`: „Do kosza / Opróżnij kosz” to osobny, odwracalny mechanizm kosza kamery, nie kasowanie wprost.
- `unit.outcome.removed` („ogniwo wyjęte” / „cell removed”): chodzi o wyjęcie ogniwa z urządzenia, nie o kasowanie danych.
- `pb.drop_top` („Upuść tutaj”), `vf.crop_hint` („to drop it”): „drop” w sensie przeciągnij-upuść / porzuć wycinek.

**Dopisane przy wdrożeniu (P3.2).**

- `rec.next_one` zmieniony (patrz „Stan po wdrożeniu”). Zostają „Odłóż / Odłożone / Put away” w nazwach etapów Odzysku (`rec.tile.placed`, `rec.placed`, `rec.many_done`, `rec.many_some`, `rec2.stage.placed`, `add.place.done`, `add.place.done_merged`) — nazwy etapów potoku, nie przyciski; decyzja z „Do decyzji” 1 wciąż do potwierdzenia.
- `sort.finish` („Koniec” / „Finish”), `series.finish` („Zakończ serię”): wychodzą z trybu, niczego nie zapisują ani nie zamykają okna — nie są „Gotowe”.
- `asm.done_next` („Zrobione, dalej”), `chat.card.done` („Zrobione.”): postęp montażu i status karty, nie zapis.
- `card.photo_main`, `thing.shot_main` (EN „Make it the main photo”): „make” ustawia zdjęcie główne, nie tworzy rzeczy.
- `vf.crop_hint`, `chat.err.network` (EN „drop”/„dropped”): upuszczanie i zerwane połączenie.
- `a11y.clear_selection` („Wyczyść zaznaczenie”): opróżnianie zaznaczenia (dozwolone razem z polem i filtrem).
- `add.reject_sel`, `add.approve*`, `sheet.discard_yes`: propozycje asystenta i pytanie o niezapisane zmiany (P3.3).

**Reguła 2.**

- Status albo filtr „Gotowe”: `jobs.f.done`, `jobs.g.done` (filtr i grupa zleceń), `rec2.done` (nagłówek „Gotowe i pominięte”), `add.sec.done` („Gotowe dziś”), `add.strip.ready` (licznik), `proj.ready` („Gotowe do budowy” — chip statusu), `cam.ready` („Gotowe. Spacja robi zdjęcie.” — linia stanu), `ast.ready`.
- „Zatwierdź” przy propozycjach asystenta: `add.approve`, `add.approve_all`, `add.approve_sel`, `add.approve_print`, `add.approve_put_print`, `add.approve_put` („Zatwierdź i włóż”, P5.8), `add.approve_bare` („Zatwierdź bez miejsca”, P5.8), `add.save_approve` („Zapisz i zatwierdź”), `add.order.arrived_toast`, `rec.tile.check_hint`, `manual.sent_hint` i pokrewne. Nie znalazłem przycisku „Zatwierdź”, który zapisywałby coś innego niż propozycję.
- „Zapisz …” z rzeczą (`wiz.save` „Zapisz pudełko”, `thing.note_save`, `thing.qty_save`, `cs.grid_save`, `pw.commit` i inne) — zgodne z regułą.
- `welcome.finish` zmieniam; `manual.save` („Wyślij do weryfikacji”) to osobny rodzaj czynności (wysyła do asystenta), poza siedmioma regułami.

**Reguła 3.**

- Tytuły okien z rzeczownikiem: `boxes.new_title`, `wiz.title_new`, `manual.title`, `proj.new` (jako tytuł — `projects.js:214`), `cam.newboard_title`; plakietki `add.new_part` (chip „Nowa część”), `rec.new_box`, `add.place.new`, `sort.plan_new` (nazwy w propozycjach — rzeczowniki, nie przyciski); `set.sec.new` (tekst podpowiedzi w polu wpisywania).
- „Dodaj + rzecz” już jest: `rec.add_box`, `cam.add_camera`, `bench.add`, `unit.add_one`, `card.photo_add`, `pw.link_add`, `thing.shot_add`, `boxes.add_tray`, `boxes.add_compartment`, `find.add_this`, `empty.add`, `asm.parts_add`.
- `pw.gh_hint` („Utwórz go na github.com”): to instrukcja dla strony GitHub, nie przycisk huba.

**Reguła 4 — „miejsce” użyte słusznie, bo pojęcie jest ogólne.**

- `card.where` („Gdzie leży”), `unit.place`, `card.strip_label`: sekcja pokazuje wszystkie stany części, a stan może leżeć w pudełku, **wewnątrz innej rzeczy** (zamontowany: `card.js:213`, `s.host`) albo nigdzie (`card.js:212`, `s.box != null`).
- `card.pieces_in_boxes` („{n} szt. w {b} miejscu”) i `card.q.per_box` („w kilku miejscach”): liczone są stany (`stock.length`, `card.js:113`), nie tylko pudełka.
- `add.places.btn`, `add.places.tip`, `add.places.no_room`, `add.box.full`: „miejsca” to para pudełko + przegródka plus wolne miejsce w środku.
- `label.place` („Miejsce”, `labels.js:118`): pole starego, ręcznie wpisywanego opisu miejsca na etykiecie części, nie kod pudełka.
- `pick.title_where` („Gdzie będzie leżeć?”), `rec.where_to`, `add.place.where`, `wiz.choose_title`: pytania w oknach wyboru — tytuły, nie nazwy przycisków.

**Reguła 5 — inne „notatki”, które nie są polem `notes` części.**

- `thing.note`, `thing.note_add`, `thing.note_save` (notatka do pozycji w kolejce Dodaj, informacja dla asystenta), `cam.note` (opis zdjęcia), `unit.note` (notatka sztuki), `label.note` (tekst na etykiecie), `review.title` / `add.again_title` (notatka człowieka dla asystenta), `chat.note_*` i `set.chat.notes` („uwaga do ekranu” = zgłoszenie błędu na GitHub).

**Reguła 6.**

- `pw.file_kind` („Co to jest” — rodzaj pliku projektu) to trzecie, osobne użycie. Po zmianie `field.what` zostaje jedyne znaczenie „co to za plik”. Można doprecyzować na „Rodzaj pliku”, ale to już poza dwoma znaczeniami z polecenia.
- `cam.ask_default` („Co to jest i czy warto wylutować?”) i `cam.ask_what` to treść pytania do asystenta, nie etykiety.

**Reguła 7.**

- „Wyjmij z pudełka” jako czynność: `card.unbox` (podpowiedź przycisku), `card.take_out` / `sort.take_out` („Wyjmij” — skrócony napis tej samej czynności; przycisk faktycznie wyjmuje część z pudełka i stoi obok „Przenieś”, `card.js:212`, `boxes.js:714`). `inside.take_out` / `inside.out_title`: wyjmowanie z **rzeczy** (zamontowane), nie z pudełka.
- `card.put_back` / `card.put_back_one` („Odłożyłem 1”): zwrot zabranej sztuki, nie wkładanie do pudełka.
- `card.put_in_box` („Włóż do pudełka”), `card.sug_put` („Włóż do {code}”), `sort.put_sel`, `boxes.find_title`, `add.box.assigned`, `card.put_in`: już zgodne.
- `sort.put_all` („Włóż wszystkie ({n})”) i `boxes.find_btn` („Włóż część z magazynu”): nazywają obiekt czynności (wszystkie zaplanowane części; część z magazynu), a pudełko jest w nagłówku tuż obok (`sort.plan_box`, tytuł okna `boxes.find_title`). Zostawiam.
- Etapy odzysku „Do odłożenia / Odłożone / czeka na odłożenie” (`rec.title`, `rec.tile.place`, `rec.tile.placed`, `rec.legend.place`, `rec.nothing_to_place`, `rec.next_one`, `rec.placed`, `rec.many_done`, `rec.many_some`, `rec2.stage.place`, `rec2.stage.placed`, `rec2.summary_none`, `add.sec.place`, `add.slots_line`, `add.place.done`, `add.place.done_merged`, `thing.rec_manual`): to nazwa etapu potoku Odzysku (kolumny, liczniki, stany), a nie czasownik na przycisku. Czasowniki na przyciskach zmieniłem na „Włóż do pudełka”; nazwy etapów zostawiam do decyzji.
- `sort.change`, `series.change_box`, `add.box.change` („Zmień pudełko” / „Zmień”): zmiana już wybranego pudełka roboczego, nie pierwszy wybór. Zostawiam (patrz „Do decyzji”).
- `boxes.find_here`, `card.sug_same`, `add.box.same_here` („już tu / tam leży”): komunikaty stanu, nie nazwy czynności.

## Teksty wpisane na sztywno w kodzie

**Interfejs `pwa/hub2/` (pliki `*.js`, `*.html`): nic do poprawy.** Szukałem polskich liter poza komentarzami (jedyny wynik: `core.js:64`, usuwanie ogonków przy wyszukiwaniu) oraz angielskich słów w `placeholder`, `aria-label`, `title`, `alt`, `textContent`, `toast(…)`, `confirm(…)`. Zostały tylko napisy techniczne: adresy i wzory pól (`cam-settings.js:121`, `modules.js:124`, `github-settings.js:27`, `settings.js:250`, `settings.js:298`, `projwork.js:268`, `projwork.js:336`, `thing.js:245`, `units.js:293`).

**Poza `pwa/hub2/`, ale pokazywane użytkownikowi lub asystentowi (do osobnego zadania — nie ma ich w `pl.json`):**

- `bom_agent/chat_actions.py:477`, `:567`, `:573` — karta akcji czatu pisze „luzem” / „loose” (powinno być „bez pudełka” / „no box”; reguła 7).
- `bom_agent/chat.py:279` — polecenie dla asystenta czatu każe mówić „luzem” („lying in no box at all”). Jeśli „luzem” znika z interfejsu, asystent nadal będzie go używał w rozmowie.
- `bom_agent/intake/queue.py:836` — komunikat błędu „… wyrzuć całą rzecz” (powinno być „usuń całą rzecz”); w opisie funkcji `queue.py:818` też „Wyrzuć tę rzecz”, `web.py:659`.
- Teksty dla agenta przez MCP (`bom_agent/digest.py:35,304`, `assign.py:89-224`, `locations.py:23,262-268`, `reasoning.py:389`): „leży luzem”, „pojemnik”. To rozmowa asystenta z magazynem, ale odpowiedzi asystenta cytują te słowa człowiekowi.

**Poza zakresem (teksty testera układów, własny serwer, `tt()`):** plik `192.0.2.19:~/projects/electronics-DIY/ic-tester/host/ictester/i18n/pl.json`. Widziałem: `ui.set.regen` („Nowy klucz”) i `ui.set.regen_confirm` („Utworzyć nowy klucz?” — „Utwórz”, reguła 3); `ui.rejected` („Odrzuceni kandydaci”), `fp.skipped`, `fp.fallback`, `ui.hyst.plain` („odrzucone” przy kandydatach układów — to nie propozycje asystenta, reguła 1). `ui.live.done` („gotowe”) jest statusem, a `ui.set.hub_save` („Zapisz”) jest poprawne.

## Zmiany w kodzie, bez których część tabeli nie zadziała

Wszystko poza tym punktem to wyłącznie zmiana wartości w `pl.json` i `en.json`.

1. **Dwa nowe klucze** (plik `nazwy-new-keys.json`):
   - `proj.add` = „Dodaj projekt” / „Add project” — przycisk w `pwa/hub2/projects.js:123`. Dziś ten przycisk używa klucza `proj.new`, który jest też tytułem okna (`projects.js:214`); tytuł ma zostać „Nowy projekt”.
   - `set.sec.add` = „Dodaj dział” / „Add section” — przycisk w `pwa/hub2/settings.js:522`. Dziś używa `set.inv.create`, który po zmianie znaczy „Dodaj kategorię” (`settings.js:462`). **Dopóki kod nie zostanie poprawiony, formularz działu pokaże „Dodaj kategorię”.**
2. **Opcjonalnie „Włóż do {code}”** zamiast „Włóż do pudełka”, gdzie kod pudełka jest tuż pod ręką: `sort.put` (`boxes.js:673`, zmienna `box`), `boxes.find_put` (`boxes.js:427`, `boxId`), `add.box.put` (`add.js:358/369/485`, `have.code` / `hint`). Wymaga dopisania `{code}` w wywołaniu `t()` — bez tego tekst pokazałby dosłownie „{code}”, więc w pliku JSON dałem wariant bez zmiennej.

## Do decyzji / niepewne

1. **Nazwy etapów odzysku „Do odłożenia / Odłożone”.** Przyciski mówią już „Włóż do pudełka”, ale kolumny i liczniki Odzysku zostały przy „odłożenie”. Wtedy ekran ma dwa słowa na tę samą czynność w jednym miejscu. Rekomendacja: zmienić też te nazwy (np. „Do włożenia”, „Włożone”). Kosztuje 17 kluczy, wymienionych w rozdziale „Zostaje bez zmian”.
2. **„Zmień pudełko” / „Zmień”.** Reguła mówi „Wybierz pudełko”. Zostawiłem „Zmień”, bo przycisk zmienia już wybrane pudełko (stan), ale mogłoby być „Wybierz inne pudełko”. Rekomendacja: zostawić.
3. **Przyciski „Nowa rozmowa” (`chat.new`), „Nowy test pojemności” (`bat.new_test`, tu to nagłówek karty), „Nowy egzemplarz” (`pw.new_build`).** Nie dodają pozycji do listy, tylko zaczynają czynność. „Dodaj rozmowę” brzmiałoby sztucznie. Zostawiam; do potwierdzenia przez właściciela.
4. **Tytuł okna = napis przycisku w jednym kluczu.** `rec.add_box`, `cam.add_camera` (też `bench.add`) są tytułem „Dodaj …”, a reguła chce „Nowe …” w tytułach. Rozdzielenie wymaga nowych kluczy i zmian w kodzie; rekomendacja: zostawić, bo różnica jest kosmetyczna. (`unit.new_title` ma własny klucz, więc zmieniłem.)
5. **Gołe „Dodaj” w formularzach** (`series.add`, `proj.add_line`, `unit.add`, a także `nav.add` / `top.add` jako nazwa działu). Reguła mówi „Dodaj + rzecz”; tu rzecz wynika z formularza. Zostawiłem, bo to „restrukturyzacja przycisków” (późniejszy etap); opcja: „Dodaj pozycję”, „Dodaj sztukę”.
6. **`boxf.move_box`** (zagnieżdżanie pudełka w innym): na liście reguły stoi „Włóż do innego pudełka” jako wariant wyboru, ale ten przycisk przenosi pudełko, więc dałem „Przenieś pudełko” (i `pick.title_parent` → „Przenieś to pudełko do…”). Jeśli właściciel woli „Wybierz pudełko”, to ten przycisk straci sens.
7. **`pw.photo_removed`, `pins.unlink`** (odpięcie od projektu / od opisu pinów, dane zostają w innym miejscu). Dałem „Usunięte/Usuń” zgodnie z regułą 1; angielskie „Delete” sugeruje trwałe skasowanie. Rozważyć „Odepnij” (jest już w `proj.unlink`, `meas.detach`) — to nowe słowo, więc poza zakresem.
8. **`welcome.finish`** → „Zamknij”: ostatni krok powitania tylko zapisuje znacznik i przechodzi do Szukaj. Alternatywa spoza listy: „Zacznij”.
9. **`thing.recognize`** → „Rozpoznaj”: przycisk zleca rozpoznanie (w oknie „Opisz tekstem” `add.js:1718` także wysyła listę, więc można by dać „Zapisz i rozpoznaj”). Wybrałem krótsze „Rozpoznaj”.
10. **`inside.promote` / `inside.promote_go`** („Zrób kartę” → „Dodaj kartę”): „Zrób” nie było na liście zakazanych; zmiana wynika z ducha reguły 3.
11. **„do dodania” w `sort.plan_new_n`** brzmi jak nazwa zakładki „Do dodania” (`nav.add_queue`). Alternatywa: „{n} nowe pudełko w planie”. Zostawiłem „do dodania”, bo zdanie dotyczy pudełek.
12. **Nagłówek sekcji uwag na karcie.** Po zmianie `ai_note.title` jest „Uwagi” także nad rozmową z asystentem (`review.js:111`). Jeśli to ma pozostać „Notatka Asystenta AI”, trzeba rozdzielić klucz na dwa i zmienić `card.js:632` na `card.notes`.
13. **`add.assistant_note`** („Uwaga”) przy propozycji: treść naprawdę pisze asystent, więc etykieta z „asystentem” jest uzasadniona; jedno słowo „Uwaga” jest jednak mylące (ostrzeżenie?). Propozycja opcjonalna: „Uwagi asystenta” / „Assistant’s notes”.
14. **`card.lot_note`** („Notatka przy pudełku: {gdzie}” / „Note on the stock”): trzecia „notatka” na karcie (pole stanu, nie `notes`). PL mówi „przy pudełku”, EN „przy stanie” — rozjazd; zostawiłem, bo to osobne pole.
15. **Zaznaczanie.** `a11y.clear_selection` („Wyczyść zaznaczenie”) i `sort.select_none` („Odznacz”): zaznaczenie to nie pole ani filtr, więc „Wyczyść” jest tu granicznie błędne. Zmieniłem tylko angielski „Clear” → „Deselect”; polski `a11y.clear_selection` zostawiam (etykieta dla czytnika ekranu).
16. **Martwe klucze** (brak użycia w `pwa/hub2`): `thing.box_new`, `wiz.new_for_piece`, `thing.box_pick`, `manual.box_other`, `add.place.btn`, `add.place.hint`. Zmieniłem ich wartości, żeby po ewentualnym użyciu nie wróciły stare słowa; rozważyć usunięcie kluczy.
17. **Ryzyko ucięcia (przyciski, `white-space:nowrap`).** Największe skoki: `sort.put` (4→15 znaków, w każdym wierszu sortowania; na telefonie `.sortbtns` ma 100% szerokości, `hub.css:990`), `set.inv.new` (4→15), `set.inv.create` (6→15), `add.box.put` (8→15), `rec.place` (5→15), `boxes.find_put` (10→15), `add.box.other` / `rec.other_box` (13→16), `add.box.create` (16→20), `rec.new_board` (20→21), `add.box.loose` (5→11). Nie sprawdzałem tego w przeglądarce przy 390 px — liczby to długość znaków. Najbezpieczniejsze miejsce do sprawdzenia ręcznego: ekran sortowania i propozycja w „Do dodania”.
18. **Wzorzec „Dodaj pudełko i włóż”** (`add.box.create`, `add.place.new_btn`): łączy regułę 3 i 7 w jednym krótkim napisie. Pełne „Dodaj pudełko i włóż do niego” byłoby poprawniejsze, ale 30 znaków.
