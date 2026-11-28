"""Data for the "Warsztat" front end (ADR-022): inventory snapshot and part card.

The front end searches in the browser, so it gets the whole inventory at once,
trimmed to what a list row shows. At ~600 parts that is a few dozen kilobytes —
less than one photo — and search-as-you-type does not wait for the server.

Details (description, notes, media, parameters, shop) arrive only when a card
opens; gathering them for every part at once would cost hundreds of requests.

Reads go through the inventory interface (`store`); this module does not know
how the store keeps the data. Three translations must be the same everywhere:

* **Amount**: exact, approximate (the ADR-007 bucket) or "there are some". A
  part with no stock entry at all is a catalogue entry — "don't have", not "zero".
* **Box code** is the short code of the box path ("Karton A → Kuweta A3" →
  `A/A3`), the same one the agent's digest uses.
* **Media address**: our own photos are handed out as relative addresses (they
  work under the LAN address too); files kept by the store go through the narrow
  passage `/api/warsztat/media`.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from .facets import facets
from .recovery import ROOT as RECOVERY_ROOT
from .sorting import photo_group
from .store import Accuracy, Category, Location, Media, MediaKind, Part, Stock, Store
from .store.errors import StoreError

PARAMS_NAME = "Parametry"
SCHEMATIC_NAME = "Schemat z pomiaru"

# Width of the list thumbnail and of the card photo. The thumbnail is 64 px on
# screen, so 160 px covers a ×2.5 screen; the 4 MB original from the phone in a
# 400-row list would bring any phone down.
THUMB_EDGE = 160
CARD_EDGE = 1024

# Categories where a datasheet does not exist. A "search the web" button next
# to Dupont wires would be a promise without cover.
NO_DATASHEET_CATEGORIES = {
    "przewody i złącza",
    "elementy mechaniczne",
    "płytki prototypowe",
    "narzędzia pomiarowe",
    "narzędzia i drobne",
    "radiatory",
}


def media_url(
    media: Media | None, public_base_url: str, edge: int | None = None
) -> str | None:
    """An address the phone's browser can open."""
    if media is None:
        return None
    if media.file_ref:
        # File names in the store are already slugs (no spaces, no diacritics),
        # so the address needs no encoding.
        return f"/api/warsztat/media?path={media.file_ref}"
    if not media.url:
        return None
    url = media.url
    base = public_base_url.rstrip("/")
    if base and url.startswith(base + "/"):
        url = url[len(base) :]
    if url.startswith(("/api/intake/", "/api/warsztat/photo/")) and edge:
        url += ("&" if "?" in url else "?") + f"w={edge}"
    return url


def quantity(stock: Iterable[Stock]) -> dict[str, Any]:
    """Amount in one of three shapes, plus "none" for a catalogue entry."""
    stock = list(stock)
    if not stock:
        return {"k": "none", "n": None}
    total = sum(float(entry.amount or 0) for entry in stock)
    number = int(total) if total == int(total) else total
    if any(entry.accuracy is not Accuracy.EXACT for entry in stock):
        return {"k": "approx", "n": number} if total > 0 else {"k": "some", "n": None}
    return {"k": "exact", "n": number}


def lot_labels(stock: Iterable[Stock]) -> list[str]:
    """Bag numbers ("P367") of the given stock entries, no repeats."""
    found: list[str] = []
    for entry in stock:
        if entry.label and entry.label not in found:
            found.append(entry.label)
    return found


def _search_text(part: Part) -> str:
    """Text the browser searches, besides the name and the category."""
    bits = [
        # Bag numbers go first so trimming a long description cannot cut them.
        " ".join(part.labels),
        part.description,
        part.mpn,
        ",".join(part.tags),
    ]
    return " ".join(bit for bit in bits if bit)[:400]


def _layout(raw: str) -> dict[str, Any] | None:
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def build_boxes(
    locations: Iterable[Location], public_base_url: str
) -> list[dict[str, Any]]:
    boxes = [
        {
            "id": location.id,
            "code": location.code,
            "name": location.name,
            "path": " › ".join(location.path),
            "parent": location.parent_id,
            "photo": media_url(location.photo, public_base_url, THUMB_EDGE),
            # Recovery slots are filled and emptied by the recovery flow; the
            # box pickers leave them out.
            "recovery": bool(location.path) and location.path[0] == RECOVERY_ROOT,
            # The grid from the box creator (ADR-037); None = no layout.
            "layout": _layout(location.layout),
            # Marked full (ADR-038 pt 11). A project box is never full (ADR-048).
            "full": location.full and not location.project_box,
            "own_sec": location.section_id,
            # ADR-048: a temporary project container (or a place inside one).
            "project_box": location.project_box,
            "project_box_id": location.project_box_id,
            "project": (
                {"id": location.project_id, "name": location.project_name}
                if location.project_id is not None
                else None
            ),
        }
        for location in locations
    ]
    return sorted(boxes, key=lambda box: box["code"])


def no_datasheet(part: Part) -> bool:
    """A datasheet does not exist (wires, heatsinks, or marked by hand), so the
    part stays off the "no datasheet" list."""
    category = (part.category.name if part.category else "").casefold()
    return category in NO_DATASHEET_CATEGORIES or part.datasheet_na


def running_low(stock: Iterable[Stock], low_at: float | None = None) -> bool:
    """Marked "running low" by hand, or an approximate amount at or under the
    threshold from the inventory settings (mock-up 28) — nobody counts those
    parts, so nobody would think of marking them."""
    stock = list(stock)
    if any(entry.low for entry in stock):
        return True
    if low_at is None or not stock:
        return False
    q = quantity(stock)
    return q["k"] == "approx" and q["n"] is not None and float(q["n"]) <= low_at


def part_row(
    part: Part, public_base_url: str, low_at: float | None = None
) -> dict[str, Any]:
    """One part as a list row. The same shape in the snapshot and in the
    answer to a card edit — the phone swaps one row without reloading."""
    locs = [
        {
            "box": entry.location.id,
            "n": entry.amount if entry.accuracy is Accuracy.EXACT else None,
        }
        for entry in part.stock
        if entry.location is not None and entry.location.id is not None
    ]
    return {
        "id": part.id,
        "name": part.name,
        "cat": part.category.id if part.category else None,
        "q": quantity(part.stock),
        "low": running_low(part.stock, low_at),
        "locs": locs,
        "lbl": part.labels,
        "thumb": media_url(part.main_photo, public_base_url, THUMB_EDGE),
        "chk": part.needs_review,
        # The section of the part's category (ADR-044); None on a store without sections.
        "sec": part.section.id if part.section else None,
        # Pieces mounted inside other things: which thing, how many. Kept apart
        # from `locs`, which stays "boxes only" for everything that counts boxes.
        "in": [
            {
                "host": entry.location.host_part_id,
                "name": entry.location.path[0] if entry.location.path else "",
                "n": entry.amount if entry.accuracy is Accuracy.EXACT else None,
            }
            for entry in part.stock
            if entry.mounted
        ],
        # How many things sit inside this one.
        "holds": part.holds,
        # Rated at all (ADR-028); the stars are on the card.
        "rt": part.rated,
        "ds": any(m.kind is MediaKind.DATASHEET for m in part.media),
        "dsn": no_datasheet(part),
        "s": _search_text(part),
        # The queue photo this part was registered from (ADR-038): parts with
        # the same number came from one package and lie together.
        "grp": photo_group(part),
        # Mount (SMD/THT), package and value for filters and sorting.
        **facets(part.name, part.description, part.package, ",".join(part.tags)),
    }


def build_snapshot(
    parts: Iterable[Part],
    categories: Iterable[Category],
    locations: Iterable[Location],
    public_base_url: str,
    low_at: float | None = None,
    sections: Iterable[Any] = (),
) -> dict[str, Any]:
    """The whole inventory as list rows — see the module docstring."""
    parts = list(parts)
    rows = [part_row(part, public_base_url, low_at) for part in parts]
    per_category: Counter[int] = Counter(r["cat"] for r in rows if r["cat"] is not None)
    per_box: Counter[int] = Counter(loc["box"] for r in rows for loc in r["locs"])

    cats = [
        {
            "id": category.id,
            "name": category.name,
            "parent": category.parent_id,
            "n": per_category.get(category.id if category.id is not None else -1, 0),
            # The section it belongs to, and the one set on it (None = inherited).
            "sec": category.section_id,
            "own_sec": category.own_section_id,
        }
        for category in categories
    ]
    # A parent category also counts the parts of its subcategories — like the
    # "Moduły · 33" tile in the design, which covers communication and converters.
    children: dict[int | None, list[dict[str, Any]]] = {}
    for cat in cats:
        children.setdefault(cat["parent"], []).append(cat)

    def total(cat: dict[str, Any]) -> int:
        return cat["n"] + sum(total(child) for child in children.get(cat["id"], []))

    for cat in cats:
        cat["total"] = total(cat)
    cats.sort(key=lambda cat: (-cat["total"], cat["name"]))

    locations = list(locations)
    boxes = build_boxes(locations, public_base_url)
    from .locations import box_sections

    of_box = box_sections(locations, parts)
    for box in boxes:
        box["n"] = per_box.get(box["id"], 0)
        # The section the box is for (ADR-044): `sec` as it works out (set by
        # the person, inherited, or read from what lies in it), `own_sec` as set.
        box["sec"] = of_box.get(box["id"])

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "parts": rows,
        "categories": cats,
        "boxes": boxes,
        # Sections in display order; the first is the default view (ADR-044).
        "sections": [section_view(section) for section in sections],
    }


def section_view(section: Any) -> dict[str, Any]:
    return {
        "id": section.id,
        "name": section.name,
        "mode": str(section.mode),
        "for_projects": section.for_projects,
    }


async def low_threshold(store: Store) -> float | None:
    from .inventory_admin import settings as inventory_settings

    return float((await inventory_settings(store))["approx"]["low"])


async def snapshot(store: Store, public_base_url: str) -> dict[str, Any]:
    parts, categories, locations, low_at, sections = await asyncio.gather(
        store.list_parts(),
        store.list_categories(),
        store.list_locations(),
        low_threshold(store),
        store.list_sections(),
    )
    return build_snapshot(parts, categories, locations, public_base_url, low_at, sections)


def param_source(source: str) -> dict[str, str] | None:
    """The label under a parameter on the card (mock-up 08): a supplier by
    name, the tester, a person, the assistant. Old values (imported, or a
    supplier we did not name yet) carry none."""
    if source.startswith("supplier:") and source[9:].strip():
        return {"kind": "supplier", "name": source[9:].strip()}
    if source in {"tester", "person", "agent"}:
        return {"kind": source, "name": ""}
    return None


def _known(location: Any) -> bool:
    return location is not None and location.known


def build_card(
    part: Part, public_base_url: str, low_at: float | None = None
) -> dict[str, Any]:
    """Everything the part card shows beyond what the snapshot already has."""
    # The drawing from a measurement (ADR-023) has its own block on the card —
    # in the gallery it would show twice, and a "main photo" made of a drawing
    # helps nobody find the part in a box.
    pictures = [
        m
        for m in part.media
        if m.kind is MediaKind.PHOTO and not m.name.startswith(SCHEMATIC_NAME)
    ]
    # The thumbnail chosen in the store goes first — it is what the list shows,
    # so the card opens on the same image.
    pictures.sort(key=lambda m: 0 if m.main else 1)
    photos = [
        {
            "id": m.id,
            "url": media_url(m, public_base_url, CARD_EDGE),
            "name": m.name,
            "main": m.main,
        }
        for m in pictures
        if m.address
    ]
    datasheets = [
        {"url": media_url(m, public_base_url), "name": m.name}
        for m in part.media
        if m.kind is MediaKind.DATASHEET and m.address
    ]

    tech: list[dict[str, str]] = []
    if part.manufacturer:
        tech.append({"k": "Producent", "v": part.manufacturer})
    if part.mpn:
        tech.append({"k": "Nr katalogowy", "v": part.mpn})
    if part.package:
        tech.append({"k": "Obudowa", "v": part.package})
    params_text = ""
    for param in part.params:
        if param.name == PARAMS_NAME:
            params_text = param.value
        if param.name and param.value:
            tech.append({"k": param.name, "v": param.value})
    row = part_row(part, public_base_url, low_at)

    shops = [
        {"url": offer.url, "name": offer.supplier or "Sklep"}
        for offer in part.offers
        if offer.url
    ]
    if not shops and part.manufacturer_url:
        shops.append({"url": part.manufacturer_url, "name": "Producent"})

    if datasheets:
        datasheet = "file"
    elif row["dsn"]:
        datasheet = "none"
    else:
        datasheet = "search"

    return {
        "id": part.id,
        "name": part.name,
        "what": part.description,
        "notes": part.notes,
        "chk": part.needs_review,
        "rating": part.rating,
        "cat": part.category.id if part.category else None,
        "cat_path": " › ".join(part.category.path) if part.category else "",
        "photos": photos,
        "datasheet": datasheet,
        "datasheets": datasheets,
        "shops": shops,
        "tech": tech,
        # Language-neutral copies for the HobbyLab Hub screens, which translate
        # their own labels (`tech` above carries Polish keys for the old front end).
        "params": [
            {"name": prm.name, "value": prm.value, "src": param_source(prm.source)}
            for prm in part.params
            if prm.name and prm.value and prm.name != PARAMS_NAME
        ],
        "stock": [
            {
                "id": entry.id,
                "box": entry.location.id if entry.location else None,
                "code": entry.location.code if _known(entry.location) else "",
                "path": entry.location.label if entry.location else "",
                # Mounted inside another thing (ADR-044): that thing's id and name.
                "host": entry.location.host_part_id if entry.location else None,
                "host_name": entry.location.path[0]
                if entry.mounted and entry.location.path
                else "",
                "q": quantity([entry]),
                "label": entry.label,
                "note": entry.note,
                "desc": entry.description,
                "low": entry.low,
            }
            for entry in part.stock
        ],
        "offers": [
            {
                "supplier": offer.supplier,
                "url": offer.url,
                "number": offer.part_number,
                "price": offer.price,
                "currency": offer.currency,
            }
            for offer in part.offers
        ],
        # Drawing of the element from a tester measurement (ADR-023).
        "schematic": (
            f"/api/warsztat/parts/{part.id}/schematic.svg" if part.measured else None
        ),
        # Raw values for the edit sheets (stage 2 of ADR-022).
        "edit": {
            "manufacturer": part.manufacturer,
            "mpn": part.mpn,
            "package": part.package,
            "mount": part.mount,
            "params": params_text,
            "datasheet_na": part.datasheet_na,
        },
        "row": row,
    }


async def part_card(store: Store, part_id: int, public_base_url: str) -> dict[str, Any]:
    part, low_at, labeled = await asyncio.gather(
        store.get_part(part_id), low_threshold(store), store.labeled(part_id)
    )
    from .contents import inside

    card = build_card(part, public_base_url, low_at)
    # What sits inside this thing (ADR-044): parts mounted in it and plain lines.
    card["inside"] = await inside(store, part_id)
    card["section"] = section_view(part.section) if part.section else None
    # What a tool can do: one text, a line per capability — not a parameter tile.
    from .contents import CAPS_NAME, capability_text

    card["capabilities"] = capability_text(part)
    card["params"] = [p for p in card["params"] if p["name"] != CAPS_NAME]
    # Saved DIP IC tests (P8.7): the latest, the older ones, the count.
    from .ic_test import view as ic_view

    try:
        card["ic_tests"] = ic_view(await store.list_ic_tests(part_id))
    except StoreError:
        card["ic_tests"] = ic_view([])
    return {**card, "labeled": labeled}
