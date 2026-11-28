# HobbyLab Hub

*[English below](#english)*

Magazyn części elektronicznych, projekty i przyrządy stanowiska dla hobbysty, który pracuje
z własnym agentem AI. Jedno okno aplikacji (PWA na telefon i komputer), jedna baza SQLite
i serwer [MCP](https://modelcontextprotocol.io), dzięki któremu agent projektujący układ
wie, co leży w pudełkach, i nie proponuje kupna rzeczy, które już są.

**To projekt hobbystyczny.** Powstał na potrzeby jednego domowego warsztatu, z pomocą agenta
AI. Działa u autora na co dzień, ale nie jest produktem: brak wsparcia, dokumentacja jest po
polsku i opisuje drogę, jaką projekt przeszedł. Ta publiczna kopia nie ma historii commitów.

## Co umie

- magazyn części z miejscami (pudełka, przegródki), zdjęciami i etykietami z kodem QR,
- dodawanie części ze zdjęcia: zdjęcie trafia do kolejki, rozpoznaje je agent przez MCP,
  a człowiek zatwierdza propozycję („Zrób / Nie” z „Cofnij”),
- projekty z listą części (BOM) i sprawdzaniem, czego brakuje,
- narzędzia MCP dla agenta (`/mcp/`) i dla agentów zewnętrznych (`/agent-mcp/`, z kluczami),
- program stanowiska (`bench/`, Windows i Linux): łączy hub z asystentem (Claude Code),
  drukarką etykiet i testerem akumulatorów.

## Instalacja

**Instrukcja krok po kroku dla osoby nietechnicznej: [`docs/INSTALACJA.md`](docs/INSTALACJA.md)**
(serwer, program stanowiska na Windows i Linux, asystent AI).

Skrót — na serwerze z Debianem lub Ubuntu:

```bash
curl -fsSL https://raw.githubusercontent.com/szmidtpiotr/hobbylab-hub-public/main/install.sh | sudo bash
```

Program stanowiska (komputer przy stole): katalog [`bench/`](bench/) — Windows `INSTALUJ.cmd`,
Linux `bash bench/install-linux.sh`.

## Uruchomienie ręczne (Docker Compose)

```bash
git clone https://github.com/szmidtpiotr/hobbylab-hub-public.git
cd hobbylab-hub-public/deploy/bom-agent
cp ../../.env.example .env      # przejrzyj wartości; domyślne działają na localhost
docker compose up -d --build
curl -s localhost:8091/health
```

Aplikacja: <http://localhost:8091/hub/>. Dane (bazy, zdjęcia) lądują w
`deploy/bom-agent/data/`. Aparat w PWA na telefonie wymaga HTTPS, więc do pracy z
telefonu postaw przed usługą reverse proxy z certyfikatem i ustaw `PUBLIC_BASE_URL`.

Więcej: [`deploy/bom-agent/README.md`](deploy/bom-agent/README.md).

## Uruchomienie bez Dockera (do rozwoju)

```bash
cp .env.example .env
uv sync --group dev
.venv/bin/python -m pytest -n 12 -q      # testy offline
set -a; . ./.env; set +a
uv run python -m bom_agent               # HTTP na :8091
uv run python -m bom_agent.mcp_server    # serwer MCP przez stdio
```

Ścieżki w `.env.example` (`/data/...`) są pod kontener; przy uruchomieniu lokalnym
zmień je na katalog roboczy.

## Dokumentacja

[`docs/README.md`](docs/README.md) — wizja, architektura, decyzje (ADR), model danych,
narzędzia MCP. W kodzie zostały resztki pierwszej wersji opartej na Part-DB
(`bom_agent/partdb_client.py`, `bom_agent/store/partdb.py`); nie są potrzebne przy
`INVENTORY_STORE=sqlite`.

## Licencja

Licencja nie jest jeszcze wybrana. Do czasu jej dodania obowiązują domyślne prawa autorskie.

---

## English

HobbyLab Hub is an electronics parts inventory, project and workbench app for a hobbyist
who works with their own AI agent. One app (a PWA for phone and desktop), one SQLite
database, and an [MCP](https://modelcontextprotocol.io) server, so the agent designing a
circuit knows what is already in the boxes and does not suggest buying it again.

**This is a hobby project.** It was built for one home workshop, with the help of an AI
agent. It is in daily use there, but it is not a product: no support, and the documentation
is in Polish and describes how the project evolved. This public copy has no commit history.

### Features

- parts inventory with locations (boxes, compartments), photos and QR labels,
- adding parts from a photo: the photo goes to a queue, the agent recognises it over MCP,
  and a human approves the proposal (approve / reject, with undo),
- projects with a bill of materials and a check of what is missing,
- MCP tools for the agent (`/mcp/`) and for external agents (`/agent-mcp/`, with keys),
- a bench program (`bench/`, Windows and Linux) that links the hub with the assistant
  (Claude Code), a label printer and a battery tester.

### Install

On a Debian or Ubuntu server:

```bash
curl -fsSL https://raw.githubusercontent.com/szmidtpiotr/hobbylab-hub-public/main/install.sh | sudo bash
```

Running it again updates the hub. The bench program (the PC at the workbench) is in
[`bench/`](bench/): `INSTALUJ.cmd` on Windows, `bash bench/install-linux.sh` on Linux.
The step-by-step guide [`docs/INSTALACJA.md`](docs/INSTALACJA.md) is in Polish.

### Running with Docker Compose manually

```bash
git clone https://github.com/szmidtpiotr/hobbylab-hub-public.git
cd hobbylab-hub-public/deploy/bom-agent
cp ../../.env.example .env      # review it; defaults work on localhost
docker compose up -d --build
curl -s localhost:8091/health
```

Open <http://localhost:8091/hub/>. Data (databases, photos) goes to
`deploy/bom-agent/data/`. The phone camera in the PWA needs HTTPS, so for phone use put a
reverse proxy with a certificate in front and set `PUBLIC_BASE_URL`.

### Development without Docker

```bash
cp .env.example .env
uv sync --group dev
.venv/bin/python -m pytest -n 12 -q      # offline tests
set -a; . ./.env; set +a
uv run python -m bom_agent               # HTTP on :8091
uv run python -m bom_agent.mcp_server    # MCP server over stdio
```

The `/data/...` paths in `.env.example` are for the container; change them for local runs.
The user interface is Polish for now.

### License

No license has been chosen yet. Until one is added, default copyright applies.
