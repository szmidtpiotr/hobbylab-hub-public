# Pamięć podręczna hub2 (P6.9, krok 2)

Cel: przy ponownym otwarciu telefon nie pobiera od nowa ~50 plików kodu (przedtem 568 kB przy każdym otwarciu), a po wdrożeniu nigdy nie zostaje na starej wersji i nigdy nie łączy starych plików z nowymi.

## Jak to działa

1. **Każdy plik kodu ma wersję w adresie.** `index.html` ładuje `hub.js?v=N` i `hub.css?v=N`, a mapa importów (`<script type="importmap">`) kieruje wszystkie moduły z `/hub2/` na `/hub2/vN/`. Moduły importują się nawzajem zwykłymi nazwami (`./core.js`), więc w 50 plikach nic nie trzeba było zmieniać. Serwer podaje `/hub2/vN/core.js` z tego samego pliku `pwa/hub2/core.js`.
2. **Serwer** (`bom_agent/web.py`, trasy `/hub2/…`):
   - adres z wersją, którą serwer właśnie podaje → `Cache-Control: public, max-age=31536000, immutable` (przeglądarka już o niego nie pyta);
   - adres z **inną** wersją → **404** (`no-store`), nigdy bieżąca treść. Dzięki temu stara strona nie dostanie nowego modułu pod starym adresem;
   - wszystko bez wersji (sama strona, tłumaczenia, czcionki, manifest, `sw.js`, okno kamery) → `no-cache` z ETagiem liczonym z treści pliku; gdy plik się nie zmienił, odpowiedź to krótkie 304. Daty modyfikacji nie są brane pod uwagę, bo cofnięcie wdrożenia przywraca pliki ze *starszą* datą.
   - Bieżącą wersję serwer czyta z `pwa/hub2/index.html` (liczba z `hub.js?v=`), ponownie przy każdej zmianie pliku.
   - Stary `/hub/` i Warsztat (`/`) zostały przy `no-cache`; doszły im tylko działające odpowiedzi 304. API (`/api/…`) bez zmian.
3. **Service worker** (`pwa/hub2/sw.js`, działa tylko przez HTTPS, czyli przez `warsztat.example.com`):
   - plik z wersją w adresie → najpierw z pamięci; zapisuje kopię tylko wtedy, gdy serwer oznaczył odpowiedź `immutable`, pod pełnym adresem z wersją;
   - strona i tłumaczenia → najpierw sieć (304), kopia na wypadek braku sieci; dlatego nowa wersja jest widoczna przy najbliższym otwarciu;
   - czcionki → od razu z pamięci, odświeżane w tle (stara czcionka przez jedno otwarcie niczego nie psuje);
   - nowa wersja workera zostawia pliki dwóch najnowszych wersji (otwarta karta poprzedniej wersji nadal ma swoje moduły), resztę kasuje.
4. **Bez service workera** (adres w sieci domowej `http://192.0.2.63:8091`) tę samą robotę robi zwykła pamięć przeglądarki dzięki nagłówkowi `immutable`.

## Dlaczego tak

Moduły ES importują się bez wersji w adresie, więc sama zmiana nagłówków albo sam service worker nie wystarczą: worker nie wie, z której wersji jest strona, która prosi o `core.js`, i mógłby podać stary plik nowej stronie. Wersja w adresie każdego modułu rozwiązuje to w jednym miejscu (mapa importów), działa tak samo z workerem i bez niego, a odpowiedź 404 dla obcej wersji wyklucza mieszanie. Lista plików do wstępnego pobrania nie jest potrzebna: pliki trafiają do pamięci przy pierwszym użyciu.

## Podbicie wersji i wdrożenie

- Podbicie wersji = zamiana **każdego** wystąpienia starej liczby w `pwa/hub2/index.html` (np. `sed -i 's/224/226/g' pwa/hub2/index.html`; dziś 6 wystąpień: `hub.css?v=`, mapa importów 3 razy, `hub.js?v=`, komentarz). Nic więcej. Test `tests/test_hub2_cache.py` pilnuje, żeby wszystkie były równe.
- Wdrożenie jak dotąd. Odwrotny pośrednik (NGINX Proxy Manager) nie może przechowywać kopii (dziś tego nie robi — brak „Cache Assets”); nic w nim nie trzeba zmieniać.
- Zasada na przyszłość: nowe moduły ładować względnie (`import('./x.js')`), wtedy dostają wersję same. Nowa strona HTML w `pwa/hub2/` (jak `cam-window.html`) bez własnej mapy importów działa jak dawniej (bez wersji, 304).

## Znane ograniczenia

- Karta otwarta przed wdrożeniem, która dopiero teraz ładuje moduł na żądanie (kamera stołu, testery), dostanie 404. Robi to jedno miejsce, `pwa/hub2/lazy.js` (`lazy(() => import(...))`): pyta serwer o bieżącą wersję (`/hub2/`, bez pamięci podręcznej) i gdy jest inna, pokazuje „Jest nowa wersja — odświeżam…” i odświeża kartę — najwyżej raz na życie strony i raz na minutę na kartę (`sessionStorage`), więc zepsute wdrożenie nie zrobi pętli. Gdy w arkuszu lub na ekranie jest wpisany tekst, zamiast odświeżać pokazuje przycisk „Odśwież”. Gdy wersja jest ta sama albo nie ma sieci, nic się nie odświeża i ekran pokazuje zwykły błąd. Mieszania wersji nie ma. Nowe ładowanie na żądanie zawsze przez `lazy()`.
- Tłumaczenia (`i18n/*.json`) nie mają wersji w adresie: zmiana języka w starej karcie po wdrożeniu pobierze nowy plik (tak jak przedtem).
- Przeglądarki bez map importów (iOS starszy niż 16.4) ładują moduły bez wersji, czyli tak jak przedtem: poprawnie, tylko z 304 przy każdym otwarciu.
