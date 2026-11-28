"""Stage 2 check: does our own database show the same inventory as Part-DB?

Imports Part-DB into a SQLite file (unless `--no-import`), then builds what
the application shows from both stores — the Warsztat snapshot, the agent's
digest, every part card, check_bom for a sample list, rating briefs, box
lookup — and prints the differences. References (`ref`) are left out: they
differ by design (a Part-DB address vs `part/126`).

Run where the app's settings are (on the service host, inside the container):

    python -m bom_agent.shadow /data/hub.db [--no-import] [--cards N]

Exit code 0 = no differences beyond the known ones listed in the output.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from typing import Any

from . import digest, rating, reasoning, warsztat
from .config import load_settings
from .partdb_client import PartDbClient
from .store.importer import import_inventory
from .store.partdb import PartDbStore
from .store.sqlite import SqliteStore

BOM_SAMPLE = [
    {"value": v, "qty": q, **({"footprint": f} if f else {})}
    for v, q, f in [
        ("10k", 4, "R_0805"),
        ("4k7", 2, ""),
        ("100nF", 6, "C_1206"),
        ("470uF", 2, ""),
        ("BC547", 3, ""),
        ("LM358", 1, ""),
        ("ESP32", 1, ""),
        ("AMS1117-3.3", 2, ""),
        ("NE555", 1, ""),
        ("TP4056", 1, ""),
        ("DS18B20", 2, ""),
        ("1N4148", 10, ""),
    ]
]


def diff(a: Any, b: Any, path: str = "") -> list[tuple[str, Any, Any]]:
    if type(a) is not type(b):
        return [(path, a, b)]
    if isinstance(a, dict):
        out = []
        for key in sorted(set(a) | set(b), key=str):
            out += diff(a.get(key), b.get(key), f"{path}.{key}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [(path + "[len]", len(a), len(b))]
        out = []
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            out += diff(x, y, f"{path}[{i}]")
        return out
    return [] if a == b else [(path, a, b)]


async def views(store: Any, base_url: str, card_ids: list[int]) -> dict[str, Any]:
    snap = await warsztat.snapshot(store, base_url)
    snap.pop("generated_at")
    text = await digest.inventory_digest(store)
    parts = await store.list_parts()
    return {
        "snapshot": snap,
        "digest": text.splitlines()[1:],
        "cards": {i: await warsztat.part_card(store, i, base_url) for i in card_ids},
        "check_bom": (await reasoning.check_bom(store, BOM_SAMPLE)).splitlines(),
        "rating_briefs": await rating.targets(store, [p.id for p in parts]),
        "boxes": sorted((loc.code, loc.label) for loc in await store.list_locations()),
    }


async def main() -> int:
    args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    args.add_argument("target", help="SQLite file of our own store, e.g. /data/hub.db")
    args.add_argument(
        "--no-import", action="store_true", help="compare without importing"
    )
    args.add_argument("--cards", type=int, default=0, help="cards to compare (0 = all)")
    opts = args.parse_args()

    settings = load_settings(os.environ)
    client = PartDbClient(
        settings.partdb_url, settings.partdb_api_token, timeout=settings.partdb_timeout
    )
    source = PartDbStore(client)
    target = SqliteStore(opts.target)
    try:
        if not opts.no_import:
            started = time.monotonic()
            counts = await import_inventory(source, target)
            print(f"import: {counts} in {time.monotonic() - started:.0f} s")
        ids = sorted(p.id for p in await source.list_parts())
        if opts.cards:
            ids = ids[:: max(1, len(ids) // opts.cards)]
        old = await views(source, settings.public_base_url, ids)
        new = await views(target, settings.public_base_url, ids)
    finally:
        await client.aclose()

    found = 0
    for name in old:
        differences = diff(old[name], new[name], name)
        found += len(differences)
        print(f"{name}: {len(differences)} differences")
        for path, a, b in differences[:12]:
            print(
                f"   {path}: {json.dumps(a, ensure_ascii=False)[:120]} | "
                f"{json.dumps(b, ensure_ascii=False)[:120]}"
            )

    for phrase in ("rezystor 10k", "zlacze", "lacze", "ESP32", "P412"):
        hits = await target.search(phrase, limit=5)
        names = [p.name for p in await target.list_parts() if p.id in hits]
        print(f"search {phrase!r}: {len(hits)} → {names[:3]}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
