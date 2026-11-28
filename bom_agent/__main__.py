"""Uruchomienie usługi: `python -m bom_agent`.

Bez argumentów startuje warstwa HTTP (PWA, `/health`). Dwa polecenia
serwisowe działają bez uruchomionej usługi — także na świeżej maszynie przed
pierwszym startem (przeniesienie Huba, `deploy/bom-agent/README.md`):

    python -m bom_agent backup <plik.zip>
    python -m bom_agent restore <plik.zip> [--yes]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .config import load_settings


def _serve() -> int:
    import uvicorn

    settings = load_settings()
    uvicorn.run(
        "bom_agent.web:create_app",
        factory=True,
        host=os.environ.get("BOM_HTTP_HOST", "0.0.0.0"),  # noqa: S104 — LAN, za NPM
        # 8091 — port zapisany dla bom-agent w docs/08-infrastruktura.md.
        port=int(os.environ.get("BOM_HTTP_PORT", "8091")),
        log_level=settings.log_level.lower(),
    )
    return 0


def _counts(counts: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "pusto"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return _serve()
    from . import backup

    parser = argparse.ArgumentParser(prog="python -m bom_agent")
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("backup", help="kopia całego Huba do pliku .zip")
    make.add_argument("target", type=Path)
    back = sub.add_parser("restore", help="przywróć Hub z kopii .zip (zastępuje wszystko)")
    back.add_argument("source", type=Path)
    back.add_argument("--yes", action="store_true", help="bez pytania o słowo potwierdzenia")
    args = parser.parse_args(argv)
    settings = load_settings()

    try:
        if args.command == "backup":
            manifest = backup.make_backup(settings, args.target, reason="cli")
            print(f"Kopia: {args.target} ({manifest['size']} B) — {_counts(manifest['counts'])}")
            return 0
        manifest = backup.inspect(args.source)
        now = backup.current_state(settings)
        print(f"Kopia z {manifest.get('created_at')}, Hub {manifest.get('app_version')}, "
              f"schemat magazynu {manifest.get('store_schema')} (ten Hub: {backup.store_schema()})")
        print(f"  w kopii: {_counts(manifest.get('counts') or {})}")
        print(f"  teraz:   {_counts(now['counts'])}")
        print(f"  dane:    {settings.hub_db_path.parent}")
        word = "RESTORE"
        if not args.yes:
            word = input("Wszystko powyżej zostanie zastąpione. Wpisz PRZYWROC, żeby kontynuować: ")
        out = backup.restore(settings, args.source, confirm=word, log=print)
    except backup.BackupError as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        return 1
    print(f"Przywrócono: {_counts(out['after'])}")
    if out["safety_backup"]:
        print(f"Poprzedni stan zachowany w {backup.backups_dir(settings) / out['safety_backup']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
