"""Copy the whole inventory from one store into our SQLite store (stage 2).

The importer reads through the inventory interface — today from the Part-DB
adapter — and writes our database in one transaction (`SqliteStore.replace_all`).
It can run any number of times: every run replaces the inventory tables with
a fresh copy. Ids are kept, so "#126" and the bag numbers mean the same in
both stores.

What it unpacks on the way (the reason for the new schema):

* the rating and the tester measurement go to their own tables instead of
  posing as parameters;
* the box kind follows from the tree: everything under "Odzysk" is a
  temporary recovery slot or box;
* parameter order is kept (`position`), so the part card reads the same.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from ..measurement import MEASUREMENT_GROUP
from .sqlite import SqliteStore
from .types import Media, Part

RECOVERY_ROOT = "Odzysk"
CONCURRENCY = 8


def _media_row(
    media: Media, owner_kind: str, owner_id: int, position: int
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "owner_kind": owner_kind,
        "owner_id": owner_id,
        "name": media.name,
        "kind": media.kind.value,
        "url": media.url,
        "file_ref": media.file_ref,
        "source_url": media.source_url,
        "image": int(media.image),
        "is_main": int(media.main),
        "position": position,
    }
    if media.id is not None:
        row["id"] = media.id
    return row


def _param_row(param: Any, position: int) -> dict[str, Any]:
    return {
        "name": param.name,
        "display": param.value,
        "text_value": param.text,
        "value_num": param.typical,
        "value_min": param.min,
        "value_max": param.max,
        "unit": param.unit,
        "grp": param.group,
        "position": position,
    }


def part_rows(
    part: Part, supplier_ids: dict[str, int]
) -> dict[str, list[dict[str, Any]]]:
    """Rows of every table for one detailed part."""
    out: dict[str, list[dict[str, Any]]] = {
        "part": [
            {
                "id": part.id,
                "name": part.name,
                "description": part.description,
                "notes": part.notes,
                "category_id": part.category.id if part.category else None,
                "manufacturer": part.manufacturer,
                "mpn": part.mpn,
                "package": part.package,
                "mount": part.mount,
                "tags": ",".join(part.tags),
                "needs_review": int(part.needs_review),
                "datasheet_na": int(part.datasheet_na),
                "manufacturer_url": part.manufacturer_url,
            }
        ],
        "part_param": [],
        "stock": [],
        "media": [],
        "offer": [],
        "measurement": [],
        "rating": [],
    }
    measured = []
    for position, param in enumerate(part.params, start=1):
        row = _param_row(param, position)
        if param.group == MEASUREMENT_GROUP:
            row.pop("grp")
            measured.append(row)
        else:
            out["part_param"].append({"part_id": part.id, **row, "source": "import"})
    if measured:
        out["measurement"].append(
            {
                "part_id": part.id,
                "params_json": json.dumps(measured, ensure_ascii=False),
                "source": "import",
            }
        )
    for position, entry in enumerate(part.stock, start=1):
        out["stock"].append(
            {
                "position": position,
                "id": entry.id,
                "part_id": part.id,
                "location_id": entry.location.id if entry.location else None,
                "amount": entry.amount,
                "accuracy": entry.accuracy.value,
                "label": entry.label,
                "note": entry.note,
                "description": entry.description,
                "low": int(entry.low),
            }
        )
    for position, media in enumerate(part.media, start=1):
        out["media"].append(_media_row(media, "part", part.id, position))
    for offer in part.offers:
        out["offer"].append(
            {
                "part_id": part.id,
                "supplier_id": supplier_ids.get(offer.supplier),
                "part_number": offer.part_number,
                "url": offer.url,
                "price": offer.price,
                "currency": offer.currency,
            }
        )
    if part.rating:
        rating = part.rating
        out["rating"].append(
            {
                "part_id": part.id,
                "stars": rating["stars"],
                "why": rating.get("why") or "",
                "project": rating.get("project") or "",
                "rated_on": rating.get("when") or "",
                "price": rating.get("price"),
                "price_currency": rating.get("price_currency") or "",
                "price_source": rating.get("price_source") or "",
            }
        )
    return out


async def collect(source: Any) -> dict[str, list[dict[str, Any]]]:
    """Everything from `source` as table rows for `SqliteStore.replace_all`."""
    categories = await source.list_categories()
    locations = await source.list_locations()
    suppliers = await source.list_suppliers()
    summaries = await source.list_parts()

    gate = asyncio.Semaphore(CONCURRENCY)

    async def detailed(part_id: int) -> Part:
        async with gate:
            return await source.get_part(part_id)

    parts = await asyncio.gather(*(detailed(p.id) for p in summaries))

    data: dict[str, list[dict[str, Any]]] = {
        "category": [
            {"id": c.id, "name": c.name, "parent_id": c.parent_id} for c in categories
        ],
        "location": [
            {
                "id": loc.id,
                "name": loc.name,
                "parent_id": loc.parent_id,
                "kind": "recovery" if loc.path[:1] == (RECOVERY_ROOT,) else "box",
            }
            for loc in locations
        ],
        "supplier": [{"id": s.id, "name": s.name} for s in suppliers],
    }
    supplier_ids = {s.name: s.id for s in suppliers}
    for part in parts:
        for table, rows in part_rows(part, supplier_ids).items():
            data.setdefault(table, []).extend(rows)
    # Box photos last: a photo without an id takes the next free one, which
    # must not collide with ids copied from the source.
    data["media"].extend(
        _media_row(loc.photo, "location", loc.id, 1) for loc in locations if loc.photo
    )
    data["media"].sort(key=lambda row: "id" not in row)
    return data


async def import_inventory(source: Any, target: SqliteStore) -> dict[str, int]:
    """Replace `target`'s inventory with a copy of `source`; returns row counts."""
    target.migrate()
    return target.replace_all(await collect(source))
