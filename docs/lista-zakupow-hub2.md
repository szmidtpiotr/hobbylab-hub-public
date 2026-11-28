# Lista zakupów z projektów (hub2, P8.9b)

Ekran `#/shopping` (Projekty → „Lista zakupów") łączy braki wielu projektów w jedną listę.
To rozszerzenie istniejącego ekranu z etapu 6; stary endpoint `GET /api/hub/projects/shopping`
działa bez zmian (używa go stary interfejs).

## Jak liczymy
- Bierzemy projekty w fazie „pomysł" i „w budowie" (odłożone i działające pomijamy).
  Domyślnie zaznaczone są te, w których czegoś brakuje; resztę można zaznaczyć.
- Każdą linię liczy to samo `projects.evaluate`, co reszta aplikacji (część przypięta do linii
  albo jednoznacznie dopasowana). Pomijamy linie „pomiń" i „zamiennik".
- Ta sama część z kilku projektów jest **sumowana**, a stan magazynu odejmowany **raz**:
  `do kupienia = max(0, suma potrzeb − wolny stan)`. Stan jest wspólny, więc dwa projekty po 3 szt.
  przy 4 szt. na stanie dają 2 do kupienia, nie 0. Sztuki zamontowane w innej rzeczy nie są wolne.
- Część policzona tylko „jest, nie liczona" uznajemy za pokrytą. Linie bez dopasowania łączymy po
  nazwie (bez wielkości liter i polskich znaków), stan = 0.

## Numery w sklepach i wybór sklepu
Numery bierzemy z wpisów zakupowych części (`Offer.part_number`, dostawca zawierający „TME" / „LCSC").
**TME ma pierwszeństwo**, LCSC jest drugi (gdy TME części nie ma). Linia bez żadnego numeru ma pustą
kolumnę „Sklep" i trafia do sekcji „bez numeru w sklepie".

## Formaty (endpoint `GET /api/hub/shopping-list?projects=1,2`, pole `exports`)
- **TME** (`tme`): jedna linia na pozycję, `SYMBOL;ILOŚĆ`. Szybkie zamówienie TME przyjmuje wklejone
  linie „symbol ilość" z separatorem średnik, tabulator lub spacja; średnik jest jednoznaczny.
  Tylko pozycje, dla których sklepem jest TME.
- **LCSC** (`lcsc`): CSV z nagłówkiem `LCSC Part Number,Quantity` (kolumny, które rozpoznaje narzędzie
  BOM LCSC). Tylko pozycje, dla których sklepem jest LCSC. Format jest ścisły, więc nie dopisujemy
  tu żadnych komentarzy.
- **Tekst** (`text`): czytelna lista `2x Nazwa (numer)`, z nagłówkami `# TME`, `# LCSC` i
  `# bez numeru w sklepie`. To „Kopiuj listę" (główny przycisk).
- **CSV** (`csv`): wszystko, w tym pozycje bez numeru: `Part,Needed,In stock,To buy,TME,LCSC,Shop,Projects`.
  To „Pobierz CSV" (plik `lista-zakupow.csv`, z BOM-em dla Excela).

Pozycje bez numeru są więc w tekście i w CSV; pliki dla TME i LCSC zawierają tylko to, co sklep
przyjmie.

## Czego NIE robi
Nic nie zamawia i nie wypełnia koszyka na stronie sklepu, nie łączy się ze sklepami (poza
istniejącym, ręcznym „Sprawdź ceny"). Tylko kopiowanie do schowka i pobranie pliku.

## Pliki
`bom_agent/shopping.py` (scalanie i eksporty), endpoint w `bom_agent/web.py`, ekran
`pwa/hub2/projects.js`, testy `tests/test_hub2_shopping_list.py`.
