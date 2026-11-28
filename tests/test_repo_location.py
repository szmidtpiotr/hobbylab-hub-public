"""Kod mieszka w repo hobbylab-hub (od etapu 11, 2026-11-27).

Stare drzewa (BOM_Manager, electronics-DIY/hobbylab-hub) są archiwum. Skrypt, instrukcja wdrożenia albo
konfiguracja, która nadal wskazuje starą ścieżkę, uruchamiałaby automat
albo wdrożenie z nieaktualnego drzewa — po cichu, bo stare drzewo istnieje.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_PATHS = ("BOM-manager/BOM_Manager", "electronics-DIY/hobbylab-hub")

# Miejsca, z których coś się uruchamia albo wdraża. Dokumenty historyczne
# (ADR-y, archiwum promptów, plan opisujący przeprowadzkę) mogą starą ścieżkę
# wspominać — tu sprawdzamy tylko to, co wykonuje się naprawdę.
CHECKED = [
    "bom_agent",
    "scripts",
    "deploy",
    "pwa",
    "Dockerfile",
    ".mcp.json",
    "CLAUDE.md",
    "docs/05-mcp-tools.md",
]


def _files():
    for entry in CHECKED:
        path = ROOT / entry
        if path.is_file():
            yield path
        elif path.is_dir():
            for f in path.rglob("*"):
                skip = "__pycache__" in f.parts or f.suffix in {".png", ".jpg"}
                if f.is_file() and not skip:
                    yield f


def test_no_runnable_file_points_at_archived_repo():
    offenders = []
    for f in _files():
        text = f.read_text(encoding="utf-8", errors="ignore")
        for no, line in enumerate(text.splitlines(), 1):
            if any(p in line for p in OLD_PATHS) and "archiwum" not in line.lower():
                offenders.append(f"{f.relative_to(ROOT)}:{no}: {line.strip()}")
    msg = "stara ścieżka repo w plikach wykonywanych:\n" + "\n".join(offenders)
    assert not offenders, msg


def test_cron_scripts_resolve_repo_from_their_own_location():
    # Automaty na .19 liczą katalog repo względem siebie, więc działają
    # z nowego miejsca bez wpisanej ścieżki — pilnujemy, żeby tak zostało.
    for name in ("rate_requested.sh", "recognize_requested.sh", "run_jobs.sh"):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert 'REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"' in text
        assert "/opt/hobbylab-hub/scripts/" in text
