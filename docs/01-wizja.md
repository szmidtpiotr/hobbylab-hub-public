# 01 — Wizja

## Problem

Warsztat domowy, elektronika hobbystyczna: lutowanie, składanie, budowanie. Przez lata uzbierało się kilka dużych kartonów części — kondensatory, moduły Arduino, mikrokontrolery, czujniki, przewody, złącza.

Brak ewidencji daje konkretny, mierzalny koszt:

- **Zamawianie duplikatów.** Prościej kupić za 8 zł niż szukać 40 minut. Karton rośnie, pieniądze wyciekają.
- **Czekanie na przesyłkę zamiast budowania w weekend.** Część leżała trzy metry dalej.
- **Agent proponuje zakupy zamiast wykorzystania zapasu.** Projektując układ ze mną, agent nie wie co jest w kartonie, więc domyślnie proponuje kupno.

## Dlaczego poprzednie podejścia nie wypaliły

Nie brakuje bazy danych — brakuje **taniego wprowadzenia danych**. Kilka kartonów to tysiące pozycji. Ręczne wpisywanie przez formularz webowy to ~30 s na sztukę, czyli kilkanaście godzin roboty. Nikt tego nie kończy.

Drugi zabójca: baza rozjeżdża się z rzeczywistością. Po zbudowaniu projektu nikt nie odejmuje zużytych części, więc po dwóch miesiącach stan jest kłamstwem i przestaje się mu ufać.

Dlatego system musi rozwiązać pięć rzeczy, nie jedną:

| # | Problem | Nasze rozwiązanie |
|---|---|---|
| P1 | Wprowadzenie kartonów do bazy | intake foto / głos / barcode — nie formularze |
| P2 | Gdzie fizycznie leży dana część | drzewo lokalizacji + QR na pojemnikach |
| P3 | Czy mam *cokolwiek co zadziała* | agent czyta zrzut stanu i sam dobiera zamienniki |
| P4 | Dostęp dla agenta przy projektowaniu | serwer MCP |
| P5 | Utrzymanie bazy w zgodzie z rzeczywistością | agent odejmuje stan po zbudowaniu projektu |

**P1 i P5 są najważniejsze.** Gotowe systemy inwentaryzacyjne rozwiązują P2 i P3, a giną na P1 i P5. Tam leży cała wartość, którą dokładamy.

## Cele

1. Wprowadzenie zawartości kartonu do bazy ma być szybsze niż jego przejrzenie w poszukiwaniu jednej części.
2. Agent projektujący układ zna stan magazynu bez pytania użytkownika o cokolwiek.
3. Odnalezienie fizycznej części od pytania do trzymania jej w ręce: poniżej minuty.
4. Po zbudowaniu projektu stan magazynu aktualizuje się jedną komendą, nie ręczną korektą pozycja po pozycji.
5. Zakupy proponowane wyłącznie po sprawdzeniu, że nie ma zamiennika na stanie.

## Miary sukcesu

Sprawdzalne, nie życzeniowe:

- Pierwszy karton wprowadzony w całości w jedną sesję (docelowo poniżej 2 h).
- Trzy kolejne projekty zaprojektowane bez zamawiania części, która już była na stanie.
- Po miesiącu użytkowania stan w bazie zgadza się z losowo wybranym pojemnikiem (test wyrywkowy).

## Non-goals — czego świadomie NIE robimy

| Nie robimy | Dlaczego |
|---|---|
| Liczenia rezystorów i kondensatorów co do sztuki | Koszt wielokrotnie przewyższa wartość. Bierne idą w kubełkach ilościowych. |
| Prowadzenia zamówień, księgowości faktur, kosztorysowania | To ERP. Nie prowadzimy firmy. Wyjątek: dokument zamówienia (PDF, zrzut) jest **wejściem do magazynu** — agent przepisuje z niego pozycje (ADR-042). |
| Wielu użytkowników, ról, uprawnień | Jeden użytkownik plus agent. |
| Wystawiania systemu do internetu bez ograniczeń | Tylko LAN + reverse proxy z certyfikatem. Patrz `08-infrastruktura.md`. |
| Modyfikowania kodu Part-DB | Patrz ADR-002. Fork to dług, którego nie spłacimy. |
| Własnego rozpoznawania obrazu / STT | Wizję robi agent, dyktowanie robi klawiatura telefonu. Patrz `06-intake.md`. |
| Śledzenia narzędzi, materiałów, druku 3D | Zakres to komponenty elektroniczne. Rozszerzenie ewentualnie później. |
