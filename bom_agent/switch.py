"""Stage 3: move the application onto our own database (one-off, repeatable).

    docker exec bom-agent python -m bom_agent.switch

1. Imports the whole inventory from Part-DB into `hub_db_path` (same importer
   as stage 2; ids kept).
2. Copies files kept by Part-DB (`Media.file_ref`, e.g. downloaded datasheets)
   into `media_dir`, where our store serves them from.
3. Rewrites references in the intake history (`bom.db`): Part-DB addresses
   (a stock entry's address) become ours (`stock/708`), so Kadr's status and the
   approved-items archive keep finding their parts. `bom.db` is copied aside
   first (`bom.db.before-switch-<time>`).

Afterwards `INVENTORY_STORE=sqlite` in the service's `.env` and a restart
switch the app over. Going back: `INVENTORY_STORE=partdb` and
`back_to_partdb()` on `bom.db` — changes made after the switch are then lost (Part-DB keeps the
state of the switch day).
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import load_settings
from .partdb_client import PartDbClient
from .store.importer import import_inventory
from .store.partdb import PartDbStore, our_ref, partdb_ref
from .store.sqlite import SqliteStore


def rewrite_refs(db_path: Path, convert: Any = our_ref) -> dict[str, int]:
    """Part-DB addresses in the intake history → our references."""
    changed = {"intake_item": 0, "intake_proposal": 0}
    conn = sqlite3.connect(db_path)
    try:
        with conn:
            for table in changed:
                rows = conn.execute(
                    f"SELECT id, partdb_refs FROM {table} WHERE partdb_refs IS NOT NULL"  # noqa: S608
                ).fetchall()
                for row_id, raw in rows:
                    refs = json.loads(raw)
                    new = [convert(r) for r in refs]
                    if new != refs:
                        conn.execute(
                            f"UPDATE {table} SET partdb_refs = ? WHERE id = ?",  # noqa: S608
                            (json.dumps(new, ensure_ascii=False), row_id),
                        )
                        changed[table] += 1
            for row_id, raw in conn.execute(
                "SELECT id, preview_json FROM intake_proposal WHERE preview_json LIKE '%iri%'"
            ).fetchall():
                preview = json.loads(raw)
                existing = preview.get("existing") or {}
                if existing.get("iri"):
                    existing["iri"] = convert(existing["iri"])
                    conn.execute(
                        "UPDATE intake_proposal SET preview_json = ? WHERE id = ?",
                        (json.dumps(preview, ensure_ascii=False), row_id),
                    )
    finally:
        conn.close()
    return changed


async def copy_files(
    client: PartDbClient, target: SqliteStore
) -> tuple[int, list[str]]:
    """Files Part-DB keeps for us → `media_dir`; returns (copied, failures)."""
    conn = target.connect()
    try:
        refs = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT file_ref FROM media WHERE file_ref IS NOT NULL"
            )
        ]
    finally:
        conn.close()
    copied, failed = 0, []
    for ref in refs:
        destination = target.media_dir / ref.lstrip("/")
        try:
            data, _ = await client.fetch_media(ref)
        except Exception as exc:  # noqa: BLE001 — report, keep going
            failed.append(f"{ref}: {exc}")
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        copied += 1
    return copied, failed


async def main() -> int:
    settings = load_settings(os.environ)
    client = PartDbClient(
        settings.partdb_url, settings.partdb_api_token, timeout=settings.partdb_timeout
    )
    target = SqliteStore(settings.hub_db_path, settings.media_dir)
    try:
        counts = await import_inventory(PartDbStore(client), target)
        print(f"1. import: {counts}")
        copied, failed = await copy_files(client, target)
        print(f"2. pliki: skopiowane {copied}, nieudane {len(failed)}")
        for line in failed:
            print(f"   ! {line}")
    finally:
        await client.aclose()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = settings.bom_db_path.with_name(
        f"{settings.bom_db_path.name}.before-switch-{stamp}"
    )
    # SQLite's backup, not a file copy: the queue runs in WAL mode, and a plain
    # copy of bom.db misses what still sits in bom.db-wal (happened 2026-11-16).
    source = sqlite3.connect(settings.bom_db_path)
    copy = sqlite3.connect(backup)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    print(f"3. kopia kolejki: {backup}")
    print(f"   odnośniki przepisane: {rewrite_refs(settings.bom_db_path)}")
    return 1 if failed else 0


def back_to_partdb(db_path: Path) -> dict[str, int]:
    """Going back to Part-DB: our references in the intake history → Part-DB
    addresses again (the mapping is one to one)."""
    return rewrite_refs(db_path, partdb_ref)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
