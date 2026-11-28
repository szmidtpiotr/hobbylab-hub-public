"""Things inside things and what the workshop can do (ADR-044).

A thing (a drone, a printer, a synth) holds other things: stock entries of
other parts mounted in it, and plain lines of text for what has no card of
its own. Mounting and taking out move a stock entry — whole, or a counted
number of pieces split off it — so the pieces stay one part with one history.

Tools live in sections with `mode = capability`: what matters about them is
what they can do, and `capabilities()` is the list the agent reads.
"""

from __future__ import annotations

from typing import Any

from .store import Accuracy, Part, Stock, Store, StoreRefused


# What a tool can do is one plain text, a capability per line ("8 channels",
# "Bandwidth: 150 MHz"), kept as one text parameter of this name. A person and
# the agent both write it; free text says more than name/value pairs can.
CAPS_NAME = "Możliwości"


def capability_text(part: Part) -> str:
    return next((p.text or p.value for p in part.params if p.name == CAPS_NAME), "")


def capability_lines(text: str) -> list[str]:
    return [line.strip(" \t-•*") for line in (text or "").splitlines() if line.strip(" \t-•*")]


async def set_capabilities(
    store: Store, part_id: int, text: str, *, append: bool = False, source: str = "person"
) -> str:
    """Write what a tool can do. `append` adds lines that are not there yet
    (the agent filling in); otherwise the text replaces the old one (the
    person editing the field). Returns the text as saved."""
    lines = capability_lines(text)
    if append:
        old = capability_lines(capability_text(await store.get_part(part_id)))
        seen = {line.casefold() for line in old}
        lines = old + [line for line in lines if line.casefold() not in seen]
    joined = "\n".join(lines)
    await store.delete_param(part_id, CAPS_NAME)
    if joined:
        await store.add_params(
            part_id, [{"name": CAPS_NAME, "value": joined, "group": CAPS_NAME}], source=source
        )
    return joined


class ContentsError(ValueError):
    """The request cannot be done as asked; the message says why (Polish)."""


def _exact(entry: Stock) -> bool:
    return entry.accuracy is Accuracy.EXACT


def _pick_free(part: Part, stock_id: int | None, amount: float | None) -> Stock:
    """The stock entry to take pieces from: the one named, else the free entry
    that has enough, else the largest free one."""
    if stock_id is not None:
        entry = next((e for e in part.stock if e.id == stock_id), None)
        if entry is None:
            raise ContentsError(f"Część #{part.id} nie ma wpisu stanu #{stock_id}.")
        if entry.mounted:
            raise ContentsError("Te sztuki już siedzą w innej rzeczy — najpierw je wyjmij.")
        return entry
    free = list(part.free_stock)
    if not free:
        raise ContentsError(
            f"Część #{part.id} nie ma wolnych sztuk: wszystko jest już zamontowane albo stan jest pusty."
        )
    if amount is not None:
        enough = [e for e in free if _exact(e) and float(e.amount or 0) >= amount]
        if enough:
            return enough[0]
    return max(free, key=lambda e: float(e.amount or 0))


async def mount(
    store: Store,
    part_id: int,
    host_id: int,
    *,
    amount: float | None = None,
    stock_id: int | None = None,
) -> int:
    """Put pieces of `part_id` into `host_id`. `amount=None` moves the whole
    stock entry; a smaller number splits that many pieces off a counted entry.
    A part with no stock at all gets a new mounted entry (it is known to be
    in there, even if it was never counted). Returns the mounted stock id."""
    if part_id == host_id:
        raise ContentsError("Rzeczy nie da się włożyć do niej samej.")
    if amount is not None and amount <= 0:
        raise ContentsError("Podaj liczbę sztuk większą od zera.")
    part = await store.get_part(part_id, full=False)
    await store.get_part(host_id, full=False)  # 404 when there is no such host
    if not part.stock:
        ref = await store.add_stock(
            part_id, amount=amount or 1, accuracy=Accuracy.EXACT, host_part_id=host_id
        )
        return int(ref.rsplit("/", 1)[-1])
    entry = _pick_free(part, stock_id, amount)
    have = float(entry.amount or 0)
    if amount is None or not _exact(entry) or amount >= have:
        if amount is not None and _exact(entry) and amount > have:
            raise ContentsError(f"W tym wpisie jest tylko {have:g} szt., nie {amount:g}.")
        await store.update_stock(entry.id, host_part_id=host_id)
        return int(entry.id)
    await store.update_stock(entry.id, amount=have - amount)
    ref = await store.add_stock(
        part_id, amount=amount, accuracy=Accuracy.EXACT, host_part_id=host_id
    )
    return int(ref.rsplit("/", 1)[-1])


async def take_out(
    store: Store,
    stock_id: int,
    *,
    location_id: int | None = None,
    amount: float | None = None,
) -> int:
    """Take mounted pieces out — into a box, or loose when `location_id` is
    None. `amount` smaller than the entry splits it. Pieces going into a box
    where a counted entry of the same part already lies are added to it.
    Returns the stock id the pieces ended up in."""
    entry = await store.get_stock(stock_id)
    if not entry.mounted:
        raise ContentsError("Te sztuki nie są zamontowane w żadnej rzeczy.")
    have = float(entry.amount or 0)
    if amount is not None and (amount <= 0 or (_exact(entry) and amount > have)):
        raise ContentsError(f"W środku jest {have:g} szt. — podaj liczbę od 1 do {have:g}.")
    whole = amount is None or not _exact(entry) or amount >= have
    moving = have if whole else float(amount or 0)

    part = await store.get_part(entry.part_id, full=False)
    same_place = next(
        (
            e
            for e in part.free_stock
            if _exact(e)
            and _exact(entry)
            and not e.label
            and not entry.label
            and (e.location.id if e.location else None) == location_id
            and location_id is not None
        ),
        None,
    )
    if same_place is not None:
        await store.update_stock(same_place.id, amount=float(same_place.amount or 0) + moving)
        if whole:
            await store.delete_stock(entry.id)
        else:
            await store.update_stock(entry.id, amount=have - moving)
        return int(same_place.id)
    if whole:
        await store.update_stock(entry.id, location_id=location_id)
        return int(entry.id)
    await store.update_stock(entry.id, amount=have - moving)
    ref = await store.add_stock(
        entry.part_id, amount=moving, accuracy=Accuracy.EXACT, location_id=location_id
    )
    return int(ref.rsplit("/", 1)[-1])


async def promote_line(
    store: Store,
    line_id: int,
    *,
    category_id: int,
    name: str = "",
    location_id: int | None = None,
    keep_inside: bool = False,
) -> int:
    """A plain line becomes a part of its own (ADR-044 pt 4): a new card with
    the line's amount, lying in `location_id` (or loose) — or still inside the
    thing when `keep_inside`. The line goes. Returns the new part's id."""
    line = await store.get_content_line(line_id)
    title = (name or line.text).strip()
    if not title:
        raise ContentsError("Nowa część musi mieć nazwę.")
    part = await store.create_part(title, category_id, needs_review=True)
    await store.add_stock(
        part.id,
        amount=float(line.amount or 1),
        accuracy=Accuracy.EXACT,
        location_id=None if keep_inside else location_id,
        host_part_id=line.part_id if keep_inside else None,
    )
    await store.delete_content_line(line_id)
    return int(part.id)


def stock_view(entry: Stock) -> dict[str, Any]:
    return {
        "id": entry.id,
        "n": entry.amount if _exact(entry) else None,
        "k": entry.accuracy.value,
        "label": entry.label,
    }


async def inside(store: Store, part_id: int) -> dict[str, Any]:
    """What sits inside a part, as the card and the agent read it."""
    found = await store.contents(part_id)
    return {
        "parts": [
            {"part": row["part_id"], "name": row["name"], **stock_view(row["stock"])}
            for row in found["stock"]
        ],
        "lines": [
            {"id": line.id, "text": line.text, "n": line.amount} for line in found["lines"]
        ],
    }


def where_text(part: Part) -> str:
    """Where a tool is: box codes and hosts, "" when unknown."""
    places = [
        entry.location.code for entry in part.stock if entry.location and entry.location.known
    ]
    return ", ".join(dict.fromkeys(places))


async def capabilities(store: Store, section_id: int | None = None) -> list[dict[str, Any]]:
    """Everything in the capability sections (tools, instruments): what it is,
    what it can do (description + parameters), where it is. One section when
    `section_id` is given."""
    from .warsztat import PARAMS_NAME

    sections = [
        s for s in await store.list_sections()
        if s.mode == "capability" and (section_id is None or s.id == section_id)
    ]
    wanted = {s.id for s in sections}
    if not wanted:
        return []
    out = []
    for listed in await store.list_parts():
        if listed.section is None or listed.section.id not in wanted:
            continue
        part = await store.get_part(listed.id)
        out.append(
            {
                "id": part.id,
                "name": part.name,
                "section": part.section.name,
                "category": part.category.label if part.category else "",
                "what": part.description,
                "notes": part.notes,
                "maker": part.manufacturer,
                "model": part.mpn,
                "can": capability_lines(capability_text(part)),
                # Other parameters (from a shop or a catalogue), name and value.
                "params": [
                    {"name": p.name, "value": p.value}
                    for p in part.params
                    if p.name
                    and p.value
                    and p.name not in (PARAMS_NAME, CAPS_NAME)
                    and p.group != "Pomiar testerem"
                ],
                "free_text": next((p.value for p in part.params if p.name == PARAMS_NAME), ""),
                "where": where_text(part),
                "have": bool(part.stock),
            }
        )
    return sorted(out, key=lambda item: (item["category"], item["name"]))


__all__ = [
    "ContentsError",
    "StoreRefused",
    "capabilities",
    "inside",
    "mount",
    "promote_line",
    "take_out",
]
