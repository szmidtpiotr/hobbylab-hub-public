# Projekt wyglądu HobbyLab Hub (Claude Design, 2026-11-16)

Nowy układ od zera, wspólny dla huba i modułów stanowiska — zrobiony w Claude Design na podstawie
promptów `../docs/13-prompt-claude-design-hobbylab.md` (całe okno) i
`../docs/14-prompt-claude-design-ustawienia.md` (ustawienia i konfiguracja).

- **`HobbyLab-Hub-makiety.html`** — wszystkie makiety w jednym samodzielnym pliku (33 ekrany, marka
  Colorbox, przełącznik jasnego motywu, „Dopasuj do okna”). Otwiera się w przeglądarce bez sieci.
  Źródło: rozmowa w claude.ai
  (`27a2af4f-2e4c-4167-9a0a-7c72a061029f`, artefakt `32daebbd-056a-4789-b930-f54b96745f76`),
  pobrane przez Piotra na `192.0.2.170` i przeniesione tu przez agenta.
- **`screens/`** — zrzut każdej sekcji makiet (Playwright na `192.0.2.170`, 1600 px, bez przyklejonego paska
  narzędzi makiety). Numer = kolejność w pliku; sekcje bez nagłówka mają nazwę `sekcja-N`.

## Co jest w projekcie

1. Zasady i komponenty: jedno narzędzie / wiele modułów, cztery stałe elementy powłoki, trzy akcenty
   (bursztyn, morski, cynober), szablon ekranu modułu (cztery strefy), angielski bazowo z polskim,
   „jedna rzecz naraz”; komponenty: przyciski, pięć postaci ilości, numer / torebka / pudełko /
   sprawdzenie / źródło, ocena, chipy stanu, arkusz akcji, wiersz i karta części, podgląd zdjęcia,
   karta wyniku modułu, karta zlecenia, wpis historii z cofnięciem.
2. Powłoka w trzech szerokościach (komputer, zwinięta szyna, tablet, telefon).
3. Hub: szukanie, karta części, Dodaj z propozycjami, odzysk, pudełka i sortowanie, kategorie.
4. Hub: projekty, kolejka zleceń asystenta, historia, kreator.
5. Stół: kamera, tester układów, tester elementów; stany pusty / offline / zajęty / błąd.
6. Ustawienia: ekran główny ze stanem grup, dostawcy, asystent AI, moduły, magazyn, dane i kopie,
   wygląd i język, dostęp, stany błędów — telefon i komputer.

## Dodawanie ręczne (osobny plik, 2026-11-16)

- **`HobbyLab-Hub-dodawanie-reczne.html`** — 12 ekranów, przepływ „Wpisz ręcznie” z arkusza Dodaj:
  1 Co to jest? (szukanie naraz w magazynie i w katalogach dostawców, „to ta sama część? dołożę
  stan”), 2 Ile? (policzę / mniej więcej / jest), 3 Gdzie? (podpowiedź pudełka, ostatnio używane,
  drzewo, luzem; numer na torebkę — pierwszy wolny P), 4 Szczegóły (opcjonalne, dane z TME,
  zdjęcie z telefonu albo kamery stołu), 5 Sprawdź, Dodane, Dołóż do tego, co masz; stany; komputer
  („Nowa część”, „Wpisuję całą kuwetę”). Zrzuty: `screens-dodawanie-reczne/`.
- **Potrzebne API (nie ma go jeszcze):** wyszukiwanie u dostawców z aplikacji (dziś tylko przez MCP),
  założenie części ze stanem, pudełkiem i numerem P jedną operacją (z historią), „pierwszy wolny P”
  poza kolejką zdjęć, podpowiedź pudełka dla wybranej części (jak przy odłożeniu odzysku).

## Do poprawienia przy wdrażaniu ekranów

- **LCSC** w makiecie ma „brak klucza”. Od 2026-11-16 LCSC działa **bez klucza** (publiczne
  zapytania strony lcsc.com, nieoficjalne) — stan dostawcy: „działa bez klucza (tryb nieoficjalny)”.
  Klucz potrzebny jest TME (token + sekret) i Mouserowi.
- Liczby i nazwy w makietach są przykładowe; wdrożenie bierze je z API (`/api/settings/suppliers`,
  `/api/history`, `/health` — `store`, `parts`).

## Zrzuty
- `screens/00-zasady-i-komponenty.png`
- `screens/01-buttons.png`
- `screens/02-quantity-five-shapes.png`
- `screens/03-number-bag-box-check-source.png`
- `screens/04-usefulness-rating.png`
- `screens/05-status-chips.png`
- `screens/06-action-sheet.png`
- `screens/07-part-row.png`
- `screens/08-part-card.png`
- `screens/09-photo-preview.png`
- `screens/10-module-result-card.png`
- `screens/11-job-card.png`
- `screens/12-history-entry-undo-toast.png`
- `screens/13-pow-oka-w-trzech-szeroko-ciach.png`
- `screens/14-hub-magazyn-dodaj-odzysk.png`
- `screens/15-sekcja-15.png`
- `screens/16-sekcja-16.png`
- `screens/17-hub-projekty-asystent-historia.png`
- `screens/18-st-modu-y-i-stany.png`
- `screens/19-uszkodzony.png`
- `screens/20-sekcja-20.png`
- `screens/21-sekcja-21.png`
- `screens/22-npn-transistor.png`
- `screens/23-sekcja-23.png`
- `screens/24-sekcja-24.png`
- `screens/25-ustawienia-i-konfiguracja.png`
- `screens/26-sekcja-26.png`
- `screens/27-sekcja-27.png`
- `screens/28-sekcja-28.png`
- `screens/29-sekcja-29.png`
- `screens/30-sekcja-30.png`
- `screens/31-sekcja-31.png`
- `screens/32-sekcja-32.png`
- `screens/33-sekcja-33.png`
- `screens/34-sekcja-34.png`
- `screens/35-sekcja-35.png`
- `screens/36-sekcja-36.png`
- `screens/37-sekcja-37.png`
- `screens/38-sekcja-38.png`
- `screens/39-sekcja-39.png`
- `screens/40-sekcja-40.png`
- `screens/41-sekcja-41.png`
- `screens/42-sekcja-42.png`
- `screens/43-sekcja-43.png`
- `screens/44-sekcja-44.png`
- `screens/45-sekcja-45.png`
