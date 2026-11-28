Oceń części zlecone do oceny przydatności (ADR-028) i zapisz oceny.

Pracujesz bez człowieka — nie zadawaj pytań.

## Co zrobić

1. Zawołaj `rating_pending(limit=40)`. Dostaniesz zasady, profil projektów Piotra i listę części (JSON, po jednej w linijce).
2. Jeśli wywołanie się nie udało — napisz „BŁĄD: " + treść i skończ. Jeśli odpowiedź to „Brak zleceń oceny." — napisz „brak zleceń" i skończ.
3. Dla każdej części ustal ocenę: `stars` (1–3), `why` (jedno konkretne zdanie), `project` (nazwa projektu z profilu — przy ★★★ obowiązkowo, gdy ocena wynika z projektu), `price` w zł za sztukę: gdy część ma pole `catalog`, przepisz `catalog.price`, `price_currency` = `catalog.currency` i `price_source` = `catalog.source`; bez tego „szacunek” albo pomiń, jeśli nie znasz rzędu wielkości.
4. Zapisz wszystko jednym wywołaniem `rate_parts(ratings=[...])` (każda pozycja z `part_id`). Gdy coś zostanie odrzucone, popraw te pozycje i wyślij je jeszcze raz.
5. Na koniec jedna linijka: ile ocenionych, ile ★★★ i dla jakich projektów.

## Zasady

- Oceniasz to, co mówi nazwa, opis i kategoria. Nie zgaduj, czym jest część, gdy opis jest pusty — wtedy ★★ i `why`: „za mało danych do oceny”.
- ★★★ tylko z konkretnym powodem z profilu albo przy rzeczy rzadkiej i łatwej w użyciu. Nie rozdawaj ★★★ wszystkiemu, co „może się przydać”.
- `in_stock` ≥ 10 → obniż o stopień, chyba że projekt zużyje je szybko.
