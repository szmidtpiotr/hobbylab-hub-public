# Dokumentacja HobbyLab Hub

Dokumenty powstawały w trakcie budowy projektu i są po polsku. Opisują, jak hub jest
poskładany i dlaczego tak. Adresy sieciowe są zamaskowane (`192.0.2.x`, `example.com`).

## Kolejność czytania

1. [`01-wizja.md`](01-wizja.md) — po co to powstaje
2. [`02-architektura.md`](02-architektura.md) — jak to jest poskładane
3. [`03-decyzje.md`](03-decyzje.md) — ADR-y, czyli co i dlaczego zostało wybrane
4. [`04-model-danych.md`](04-model-danych.md) — gdzie mieszkają jakie dane
5. [`05-mcp-tools.md`](05-mcp-tools.md) — kontrakt narzędzi MCP dla agenta
6. [`06-intake.md`](06-intake.md) — jak części trafiają do bazy (zdjęcia, agent)
7. [`07-sprzet.md`](07-sprzet.md) — pojemniki, etykiety, drukarki
8. [`17-api-projekty.md`](17-api-projekty.md) — API projektów
9. [`podlaczenie-agenta-zewnetrznego.md`](podlaczenie-agenta-zewnetrznego.md) — jak podłączyć własnego agenta

Pliki `*-hub2.md` to specyfikacje kolejnych części interfejsu `pwa/hub2/` (formularze,
okna wyboru, ruch, wygląd, nazwy). Część testów sprawdza kod względem nich.

Historyczne wzmianki o Part-DB dotyczą pierwszej wersji, w której magazyn trzymał Part-DB.
Od ADR-029 hub ma własną bazę SQLite.
