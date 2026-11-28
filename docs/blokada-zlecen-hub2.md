# Blokada zleceń asystenta i pieczątka (P8.8, etap 8C)

Prosta zasada: dopóki asystent ma **otwarte** zlecenie danego rodzaju dla danej części, to samo zlecenie nie wejdzie drugi raz. Nie ma osobnego widoku „kto nad czym pracuje” — karta części po prostu mówi, co jest w toku i kiedy asystent ostatnio ją zmienił.

## Co blokuje

| Zlecenie | Gdzie żyje | Blokuje, gdy |
|---|---|---|
| Opisz piny (`pinout`) | tabela `job` | zlecenie `open` (także zaplanowane na później) albo `taken` |
| Szukaj datasheetu (`enrich`) | tabela `job` | `open` albo `taken` |
| Oceń (`rate`) | tabela `rating_request` | wniosek jest otwarty i ta część jest jeszcze na jego liście |
| Przeanalizuj z notatką (`review`) | tabela `job` | tylko gdy asystent już je **wziął** (`taken`) |

Wyjątek `review`: czekającą notatkę wolno zastąpić nową (tak było i karta pozwala ją poprawić), więc zamyka się dopiero, gdy asystent zaczął pracę. Zbiorcze oceny (`all`, `unrated`, `stale`): blokuje drugi otwarty wniosek **tego samego zakresu**. „Dobierz pudełko” to jedno synchroniczne zapytanie do API, nie zlecenie na tablicy — nie ma czego blokować. „Rozpoznaj” w kolejce Dodaj już ma własny stan (`recognize_requested_at`, przycisk wciśnięty z godziną), a „Zleć analizę” odzysku ma własną blokadę — zostają bez zmian. Zapytanie o kilka części naraz (`part_ids`): części wolne przechodzą, odmowa tylko gdy **każda** jest zajęta.

## Kiedy blokada puszcza

- zlecenie skończone (`finish_job`, `done`), nieudane (`failed`) albo odwołane — od razu;
- `taken` i nikt go nie zamknął przez **45 minut** od ostatniej zmiany (ta sama stała co w odzysku, `RECOVERY_STALE_MIN`) — przebieg się wywrócił;
- `open` i nikt go nie wziął przez **24 godziny** (`OPEN_STALE_H`; dla zaplanowanego liczy się od `run_at`) — asystent jest wyłączony. Zlecenie dalej czeka i może się wykonać, ale nie blokuje już nowego. Wniosek oceny starzeje się tak samo.

Kod: `bom_agent/assistant_jobs.py` (`job_lock`, `rating_lock`, `_stale`); odzysk używa tej samej reguły `taken`, jego własna blokada otwartych zleceń bez limitu czasu nie zmieniła się.

## Kształt błędu

`409 Conflict`, `{"detail": "Asystent już ma to zlecenie: szukanie datasheetu (od 14:02, zlecenie #12)."}`. `detail` jest zwykłym tekstem (godzina lokalna, `HUB_TZ`), bo stary frontend (`pwa/hub/`, zamrożony) pokazuje `error.message` = `detail` w dymku (`guarded` w `core.js`); obiekt w `detail` by go zepsuł. Dane strukturalne daje osobny odczyt (niżej). Zła godzina `at` w „Opisz piny” nadal wygrywa jako 400 przed blokadą. Karty czatu (`review_part`, `rate_part`, `find_datasheet`, `describe_pins`) sprawdzają blokadę już w `check`: gdy zlecenie jest otwarte, karta w ogóle nie powstaje, a czat odpowiada tym samym zdaniem (PL/EN).

## Co widać w hub2

`GET /api/hub/parts/{id}/assistant-state` → `{"locks": {"datasheet": {id, state, since, hhmm}, …}, "stamp": "2026-11-26T19:43:00Z" | null}`. Karta wczytuje to przy otwarciu i po każdym zleceniu, a gdy coś jest zablokowane, odświeża co 5 s. Pozycja w menu „Asystent” i chip w czacie zmieniają się w nieaktywne „Znajdź datasheet — w toku od 14:02”.

## Pieczątka

Mała szara linia w nagłówku karty: „asystent: 26.11, 20:43”. Źródło: Historia (`history`, kolumna `actor = 'agent'`), najnowsza operacja dotykająca tej części — to samo, co `GET /api/history?actor=agent&part=ID&limit=1`, nic nowego nie jest zapisywane. Czat i MCP zapisują jako „agent”, więc liczą się oba. Kolejka Dodaj nie ma pieczątki: pozycje kolejki nie są w Historii, a godzinę zlecenia rozpoznania pokazuje już „zlecone o …”.
