"""CSV export of the inventory (Settings → Data, mock-up 29).

One row per stock entry — a part in two boxes is two rows, so a spreadsheet
can sum and filter by box. A part with no stock (a catalogue entry) is one row
with an empty amount. UTF-8 with a BOM, so Excel opens Polish letters right.
"""

from __future__ import annotations

import csv
import io

from .store import Accuracy, Store

COLUMNS = [
    "id", "name", "category", "manufacturer", "mpn", "package", "mount",
    "quantity_kind", "amount", "box", "box_path", "bag", "running_low", "to_check",
]
KINDS = {Accuracy.EXACT: "exact", Accuracy.APPROX: "approx", Accuracy.PRESENT: "some"}


async def parts_csv(store: Store) -> str:
    out = io.StringIO()
    out.write("﻿")
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    for part in sorted(await store.list_parts(), key=lambda p: p.id or 0):
        common = [
            part.id,
            part.name,
            " › ".join(part.category.path) if part.category and part.category.path
            else (part.category.name if part.category else ""),
            part.manufacturer,
            part.mpn,
            part.package,
            part.mount,
        ]
        if not part.stock:
            writer.writerow([*common, "none", "", "", "", "", "", int(part.needs_review)])
            continue
        for entry in part.stock:
            known = entry.location is not None and entry.location.known
            writer.writerow([
                *common,
                KINDS.get(entry.accuracy, str(entry.accuracy)),
                "" if entry.accuracy is Accuracy.PRESENT else f"{float(entry.amount or 0):g}",
                entry.location.code if known else "",
                entry.location.label if known else "",
                entry.label or "",
                int(entry.low),
                int(part.needs_review),
            ])
    return out.getvalue()
