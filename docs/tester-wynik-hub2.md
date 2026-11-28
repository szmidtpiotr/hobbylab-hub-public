# Wynik testu układu zapisany przy części (etap 8C, P8.7)

Wynik testu układu DIP (ekran testera, moduł `ic-tester`) da się zapisać przy części, żeby nie
zostawał tylko na ekranie testera. Asystent też go widzi.

## Gdzie to leży

- **Dane:** istniejąca tabela `measurement` (rodzaj `ic_test`, źródło `ic-tester`). Nie ma nowej
  tabeli ani kolumny. Szczegóły (werdykt `good` / `bad` / `unknown`, „jako jaki układ”, numer
  przebiegu, krótki opis) siedzą w `params_json` jako jedna pozycja, a `note` ma ten sam
  tekst czytelnie. Wynik należy do części albo, gdy wskazano sztukę, do sztuki (`unit_id`).
  Kod pomocniczy: `bom_agent/ic_test.py`.
- **Na karcie części te wiersze nie wchodzą do „Parametrów z testera”** — sklep ich tam pomija.
- **Zapis można cofnąć** (Historia / „Cofnij” w komunikacie), bo to zwykły zapis pomiaru.

## Interfejs

- Ekran testera, po wyniku testu albo rozpoznania: cichy przycisk **„Zapisz przy części…”**. Otwiera
  wspólne okno wyboru części (`choose-part`); jeśli część ma sztuki, pyta jeszcze o sztukę
  (można „Bez wskazania sztuki”).
- Gdy tester otwarto z karty części (`#/module/tester?part=123`, przycisk „Testuj ponownie” w bloku
  na karcie), przycisk brzmi **„Zapisz przy #123”** i zapisuje jednym dotknięciem.
  Opcjonalnie `&unit=<id sztuki>`.
- Karta części: blok **„Test układu”** (tylko gdy jest choć jeden wynik) — ostatni wynik
  (werdykt, „jako 74HC00”, data, sztuka) i zwinięta lista starszych (do pięciu).
- Nie zapisuje się wyniku „części 2–3 nóżkowej” (zakładka Część) — to osobny, istniejący zapis pomiaru.

## Werdykt

- Test wybranego układu: przeszedł → `good`, nie przeszedł → `bad`.
- Rozpoznawanie: rozpoznano → `good` (układ z tej listy działa), nie rozpoznano → `unknown`.

## API

- `POST /api/hub/parts/{id}/ic-tests` — `{verdict, chip, tested_with, summary, run, seconds, unit_id?}`;
  zwraca `{latest, history, count, batch}`.
- `GET /api/hub/parts/{id}/ic-tests` — to samo bez `batch`. Karta (`/api/warsztat/parts/{id}`) niesie
  to samo jako `ic_tests`.
- Asystent: `part_details` dopisuje linię „Test układu (tester DIP): … (+N starszych)”.

Testy: `tests/test_hub2_ic_test_save.py`.
