"""One-off (ADR-038): turn the box hints of already approved queue items into
sorting proposals for parts that are still loose.

Run inside the bom-agent container:
    ssh claude@192.0.2.63 "docker exec -i bom-agent python -" < scripts/backfill_placements.py
(scripts/ is not in the image, so the file goes in on stdin; done 2026-11-17: 7)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3

from bom_agent.config import load_settings
from bom_agent.sorting import is_loose, remember_box_hint
from bom_agent.store.sqlite import SqliteStore


def hints(bom_db: str) -> dict[str, list[int]]:
    """box hint → part ids made from items carrying it."""
    conn = sqlite3.connect(f"file:{bom_db}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT i.box_hint, p.partdb_refs FROM intake_proposal p "
        "JOIN intake_item i ON i.id = p.item_id "
        "WHERE p.status = 'approved' AND COALESCE(i.box_hint, '') != ''"
    ).fetchall()
    conn.close()
    out: dict[str, list[int]] = {}
    for hint, refs in rows:
        for ref in json.loads(refs or "[]"):
            if ref.startswith("part/"):
                out.setdefault(hint.strip(), []).append(int(ref.split("/")[1]))
    return out


async def main(dry_run: bool) -> None:
    settings = load_settings()
    store = SqliteStore(settings.hub_db_path, actor="agent")
    store.migrate()
    taken = {r["part_id"] for r in await store.list_placements()}
    total = 0
    for hint, part_ids in sorted(hints(str(settings.bom_db_path)).items()):
        todo = []
        for pid in dict.fromkeys(part_ids):
            if pid in taken:
                continue
            try:
                part = await store.get_part(pid, full=False)
            except Exception:  # noqa: BLE001 — a deleted part is simply skipped
                continue
            if is_loose(part):
                todo.append(pid)
        if not todo:
            continue
        print(f"{hint}: {len(todo)}")
        if not dry_run:
            total += await remember_box_hint(store, todo, hint, "podpowiedź z rozpoznania")
    print(f"zapisane propozycje: {total}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main(parser.parse_args().dry_run))
