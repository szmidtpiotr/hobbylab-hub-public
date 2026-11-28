"""Temporary recovery slots and putting pieces away into boxes (ADR-027).

A piece desoldered from a board goes through four states:

1. on the board — a candidate in Kadr, nothing here;
2. **to check** — an intake queue item with `recovery`, lying in a temporary
   slot (`location_hint`); the inventory does not have it yet;
3. **to put away** — committed: the part has stock in `Odzysk › Pudełko N › PN-MM`;
4. put away — the stock moved to its target box, the slot is free.

The slot state is not stored anywhere separately: it follows from the queue
(2) and from the inventory (3), so there is no third place to drift apart.

We create the temporary slots ourselves — the exception to ADR-017 described
in ADR-027: numbered places in one physical box, not a taxonomy.

Reads and writes go through the inventory interface (`store`).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .intake.queue import IntakeQueue
from .store import Accuracy, Location, LocationRef, Part, Stock, Store, StoreError
from .warsztat_edit import EditError, create_box

JsonDict = dict[str, Any]

ROOT = "Odzysk"
SLOT_RE = re.compile(r"^\s*#?\s*P?\s*(\d+)\s*[-/ .]\s*(\d+)\s*$", re.I)


class RecoveryError(RuntimeError):
    """Invalid slot, taken place or stock outside recovery."""


class SlotTaken(RecoveryError):
    """The slot is taken — sending there would put two things in one slot."""


def normalize_slot(text: str) -> tuple[str, int, int]:
    """`1-4`, `#1-4`, `p1-04` → (`P1-04`, 1, 4)."""
    match = SLOT_RE.match(text or "")
    if not match:
        raise RecoveryError(
            f"{text!r} to nie przegródka — wpisz np. P1-04 (pudełko 1, przegródka 4)"
        )
    box, number = int(match.group(1)), int(match.group(2))
    if box < 1 or number < 1:
        raise RecoveryError("Pudełko i przegródka liczą się od 1")
    return f"P{box}-{number:02d}", box, number


def _is_recovery(where: Location | LocationRef | None) -> bool:
    return bool(where is not None and where.path and where.path[0] == ROOT)


def _not_target(where: Location | LocationRef | None) -> bool:
    """A recovery slot or a project box (ADR-048: a temporary container) — no
    place to suggest for a piece."""
    return _is_recovery(where) or bool(getattr(where, "project_box", False))


def _slot_name(where: Location | LocationRef | None) -> str | None:
    """The slot name when the box is a recovery slot."""
    if not _is_recovery(where):
        return None
    try:
        return normalize_slot(where.path[-1])[0]
    except RecoveryError:
        return None


def _present(entry: Stock) -> bool:
    return entry.accuracy is not Accuracy.EXACT or float(entry.amount or 0) > 0


def _comment(entry: Stock) -> str:
    """Bag number(s) written on the stock entry, as text."""
    return entry.label or entry.note


def _label(where: Location | None) -> str:
    return where.label if where is not None else ""


async def ensure_slot(store: Store, slot: str) -> Location:
    """`Odzysk › Pudełko N › PN-MM` — returns the slot box, creating what is missing."""
    name, box, _ = normalize_slot(slot)
    locations = await store.list_locations()

    def find(wanted: str, parent: int | None) -> Location | None:
        return next(
            (
                loc
                for loc in locations
                if loc.name == wanted and loc.parent_id == parent
            ),
            None,
        )

    root = find(ROOT, None) or await store.create_location(
        ROOT, None, comment="Pudełka tymczasowe odzysku z płytek (ADR-027)."
    )
    box_name = f"Pudełko {box}"
    box_loc = find(box_name, root.id) or await store.create_location(
        box_name,
        root.id,
        comment=f"Pudełko tymczasowe odzysku nr {box}: przegródki P{box}-01, P{box}-02…",
    )
    return find(name, box_loc.id) or await store.create_location(name, box_loc.id)


async def slots(queue: IntakeQueue, store: Store) -> JsonDict:
    """Which temporary slots are taken, and the first free one.

    Taken = a piece to check lies there (queue item) or a piece to put away
    (stock in the slot).
    """
    entries: list[JsonDict] = []
    all_items = await queue.recovery_items(open_only=False)
    for item in all_items:
        if item.status not in ("pending", "processing"):
            continue
        rec = item.recovery or {}
        if rec.get("bag") or not item.location_hint:
            continue  # in a bag, not in a slot — takes no place
        entries.append(
            {
                "slot": item.location_hint,
                "stage": "check",
                "item_id": item.id,
                "name": rec.get("name") or "",
                "source": {"photo": rec.get("photo"), "k": rec.get("k")},
                "photo_url": item.as_dict().get("photo_url"),
            }
        )
    parts = await store.list_parts()
    try:
        plans = {r["part_id"]: r for r in await store.list_placements()}
    except (AttributeError, NotImplementedError):
        plans = {}
    in_slot: set[str] = set()  # stock refs still lying in a temporary slot
    for part in parts:
        for entry in part.stock:
            slot = _slot_name(entry.location)
            if slot and _present(entry) and entry.ref:
                in_slot.add(entry.ref)
            if slot and _present(entry):
                entries.append(
                    {
                        "slot": slot,
                        "stage": "place",
                        "part_id": part.id,
                        "lot_id": entry.id,
                        "name": part.name,
                        "amount": entry.amount,
                        "unknown": entry.accuracy is not Accuracy.EXACT,
                        "label": _comment(entry),
                        "category": part.category.id if part.category else None,
                        # The assistant's sorting plan for this part, if any.
                        "plan": _plan_brief(plans.get(part.id)),
                    }
                )
    entries.sort(key=lambda e: _slot_key(e["slot"]))
    used = {e["slot"] for e in entries}
    from .app_settings import recovery_boxes

    boxes = recovery_boxes()
    suggestion = first_free(used, boxes)
    capacity = sum(b["slots"] for b in boxes)
    return {
        "slots": entries,
        "suggestion": suggestion,
        "used": sorted(used, key=_slot_key),
        "boxes": [
            {**b, "used": sum(1 for s in used if s.startswith(f"P{b['box']}-"))}
            for b in boxes
        ],
        "free": capacity - sum(1 for s in used if _in_boxes(s, boxes)),
        "full": not suggestion,
        "counts": {
            "check": sum(1 for e in entries if e["stage"] == "check"),
            "place": sum(1 for e in entries if e["stage"] == "place"),
            # Recognized pieces whose stock left the temporary slots: put away
            # for good (mock-up 11, "Put away"). The camera's "on the board"
            # count is added by the web layer — it lives in the bench module.
            "placed": sum(
                1
                for item in all_items
                if item.status == "committed"
                and item.partdb_refs
                and not any(ref in in_slot for ref in item.partdb_refs)
            ),
        },
    }


def _in_boxes(slot: str, boxes: list[dict[str, int]]) -> bool:
    box, number = _slot_key(slot)
    return any(b["box"] == box and 1 <= number <= b["slots"] for b in boxes)


def _slot_key(slot: str | None) -> tuple[int, int]:
    try:
        _, box, number = normalize_slot(slot or "")
        return box, number
    except RecoveryError:
        return 9999, 9999


def first_free(used: set[str], boxes: list[dict[str, int]] | None = None) -> str:
    """First free slot, box by box. Empty text = all full."""
    for b in boxes or [{"box": 1, "slots": 999}]:
        for number in range(1, b["slots"] + 1):
            name = f"P{b['box']}-{number:02d}"
            if name not in used:
                return name
    return ""


async def check_free(
    queue: IntakeQueue, store: Store, slot: str, ignore_item: int | None = None
) -> str:
    """Slot name after normalizing; an error when something lies there."""
    name = normalize_slot(slot)[0]
    state = await slots(queue, store)
    if not _in_boxes(name, state["boxes"]):
        have = ", ".join(
            f"pudełko {b['box']} ({b['slots']} przegródek)" for b in state["boxes"]
        )
        raise RecoveryError(
            f"{name} nie istnieje — pudełka odzysku: {have}. Nowe pudełko dodasz w Warsztacie "
            "(Listy → Pudełko odzysku → „Dodaj pudełko”)."
        )
    taken = next(
        (
            e
            for e in state["slots"]
            if e["slot"] == name
            and (ignore_item is None or e.get("item_id") != ignore_item)
        ),
        None,
    )
    if taken:
        what = taken["name"] or "rzecz bez nazwy"
        raise SlotTaken(
            f"W {name} leży już {what} — wybierz wolną przegródkę "
            f"(pierwsza wolna: {state['suggestion']})"
        )
    return name


def slot_from_hint(hint: str | None) -> str | None:
    """Recovery slot from a box hint: `P1-05`, `Odzysk/1/P1-05`,
    `Odzysk › Pudełko 1 › P1-05`. Ordinary boxes ("A/A1", "EEPROM") → None."""
    text = (hint or "").strip()
    if not text:
        return None
    last = re.split(r"[/→›]", text)[-1].strip()
    if not (
        text.casefold().startswith(ROOT.casefold())
        or re.fullmatch(r"[Pp]\s*\d+\s*-\s*\d+", text)
    ):
        return None
    try:
        return normalize_slot(last)[0]
    except RecoveryError:
        return None


async def assign_slot(queue: IntakeQueue, store: Store, item_id: int, slot: str) -> Any:
    """A thing added the ordinary way in Warsztat ("Dodaj" → photo) but lying in
    a recovery slot: from now on it is a recovered piece (ADR-027) — the slot
    counts as taken, commit puts it there, then "Do odłożenia"."""
    item = await queue.get(item_id)
    if item.parent_id is not None:
        item = await queue.get(item.parent_id)
    name = await check_free(queue, store, slot, ignore_item=item.id)
    await ensure_slot(store, name)
    item = await queue.set_location_hint(item.id, name)
    recovery = dict(item.recovery or {"manual": True})
    recovery["slot"] = name
    recovery.pop("bag", None)  # from a bag into a slot — takes a place from now on
    return await queue.update_recovery(item.id, recovery)


async def destinations(
    store: Store, lot_id: int, queue: IntakeQueue | None = None
) -> JsonDict:
    """Where to put a piece from a slot: (a) where this part already lies,
    (b) the box the agent suggested at recognition (`box_hint`), (c) boxes with
    parts of the same category, (d) a new box."""
    entry, part = await _temp_stock(store, lot_id)
    box_hint = ""
    if queue is not None and _comment(entry):
        item = await queue.get_by_label(_comment(entry).split(",")[0])
        box_hint = str(
            (item.box_hint if item else None)
            or ((item.recovery if item else None) or {}).get("box_hint")
            or ""
        ).strip()
    category_id = part.category.id if part.category else None
    category_name = ""
    if category_id:
        for category in await store.list_categories():
            if category.id == category_id:
                category_name = category.name
    locations = {loc.id: loc for loc in await store.list_locations()}

    out: list[JsonDict] = []
    seen: set[int] = set()
    for other in part.stock:
        loc_id = other.location.id if other.location else None
        if loc_id and loc_id not in seen and not _not_target(locations.get(loc_id)):
            seen.add(loc_id)
            out.append(
                {
                    "box_id": loc_id,
                    "path": _label(locations.get(loc_id)),
                    "kind": "same",
                    "why": "tu już leży ta część",
                }
            )

    def by_name(name: str) -> int | None:
        return next(
            (
                loc_id
                for loc_id, loc in locations.items()
                if loc.name.casefold() == name.casefold() and not _not_target(loc)
            ),
            None,
        )

    # The sorting plan (ADR-038, `plan_placement`) is the assistant's latest
    # word about this part — it goes first among the suggestions.
    planned = await _plan_of(store, part.id)
    if planned is not None:
        plan_box = planned.get("location_id")
        plan_name = str(planned.get("box_name") or "").strip()
        why = str(planned.get("reason") or "").strip() or "plan sortowania asystenta"
        if plan_box is not None and not _not_target(locations.get(plan_box)):
            if plan_box in seen:
                for option in out:
                    if option.get("box_id") == plan_box:
                        option["agent"] = True
                        option["why"] = f"{option['why']} · {why}"
            else:
                seen.add(plan_box)
                out.insert(0, {
                    "box_id": plan_box,
                    "path": _label(locations.get(plan_box)),
                    "kind": "plan",
                    "agent": True,
                    "why": why,
                })
        elif plan_name:
            from .locations import find_box as _find

            match = _find([loc for loc in locations.values() if not _not_target(loc)], plan_name)
            existing = match.id if match is not None else None
            if existing is not None and existing not in seen:
                seen.add(existing)
                out.insert(0, {"box_id": existing, "path": _label(locations.get(existing)),
                               "kind": "plan", "agent": True, "why": why})
            elif existing is None:
                out.insert(0, {"box_id": None, "new_name": plan_name, "kind": "plan",
                               "agent": True, "why": f"nowe pudełko · {why}"})
                box_hint = box_hint or plan_name

    from .locations import find_box

    candidates = [loc for loc in locations.values() if not _not_target(loc)]
    found = find_box(candidates, box_hint) if box_hint else None
    hinted = found.id if found is not None else None
    if planned is not None and hinted is None:
        box_hint = ""  # the plan is newer than the recognition hint
    if hinted and hinted not in seen:
        seen.add(hinted)
        out.append(
            {
                "box_id": hinted,
                "path": _label(locations.get(hinted)),
                "kind": "agent",
                "agent": True,
                "why": "podpowiedź asystenta przy rozpoznaniu",
            }
        )

    counts: Counter[int] = Counter()
    if category_id:
        for other_part in await store.list_parts():
            other_category = other_part.category.id if other_part.category else None
            if other_category != category_id or other_part.id == part.id:
                continue
            for other in other_part.stock:
                loc_id = other.location.id if other.location else None
                if loc_id and not _not_target(locations.get(loc_id)):
                    counts[loc_id] += 1
    for loc_id, n in counts.most_common(4):
        if loc_id in seen:
            continue
        seen.add(loc_id)
        out.append(
            {
                "box_id": loc_id,
                "path": _label(locations.get(loc_id)),
                "kind": "similar",
                "why": f"{n} {'część' if n == 1 else 'części'} z kategorii {category_name}",
            }
        )

    new_name = (
        box_hint if box_hint and not hinted else (category_name or "Nowe pudełko")
    )
    named = find_box(candidates, new_name)
    existing_same_name = named.id if named is not None else None
    from_category = not (box_hint and not hinted)
    if any(o.get("new_name") == new_name for o in out):
        pass  # the plan already proposes this new box
    elif from_category and not existing_same_name and any(o.get("agent") for o in out):
        pass  # the assistant has spoken: a new box named after a broad category is noise
    elif existing_same_name and existing_same_name not in seen:
        out.append(
            {
                "box_id": existing_same_name,
                "path": _label(locations.get(existing_same_name)),
                "kind": "similar",
                "why": f"pudełko nazwane jak kategoria {category_name}",
            }
        )
    elif not existing_same_name:
        option = {
            "box_id": None,
            "new_name": new_name,
            "kind": "new",
            "why": "nowe pudełko — nazwa od asystenta"
            if box_hint and not hinted
            else "nowe pudełko na tę kategorię",
        }
        if box_hint and not hinted:
            option["agent"] = True
            # The assistant's word weighs more than "same category" — that one
            # is often broad ("Układy scalone": op-amps, MCUs, memories at once).
            position = sum(1 for o in out if o["kind"] == "same")
            out.insert(position, option)
        else:
            out.append(option)

    # The same check as on the Add screen (Piotr, 2026-11-22): in a box with
    # compartments name the one to use — where the same chip lies, else the
    # first empty one — and say when the box has no room left.
    from .locations import box_has_room, known_place, place_in_box

    all_locations = list(locations.values())
    all_parts = [other for other in await store.list_parts() if other.id != part.id]
    # What the inventory already knows goes first — before the assistant's
    # plan (Piotr, 2026-11-22: "if I find something I already have, tell me
    # where to put it"): where this part lies, then the same chip of another maker.
    known = known_place(all_locations, all_parts, part.name, part.mpn, category=category_name)
    if known and known["id"] not in seen:
        seen.add(known["id"])
        out.append({
            "box_id": known["id"],
            "path": _label(locations.get(known["id"])),
            "kind": "same",
            "why": f"tu leży {known['part']}" + ("" if known["exact"] else " — ten sam układ"),
        })
    out.sort(key=lambda option: option["kind"] != "same")  # stable: the rest keeps its order
    for option in out:
        if option["kind"] == "same":
            option["known"] = True
    for option in out:
        box = locations.get(option.get("box_id"))
        if box is None:
            continue
        found_slot = place_in_box(box, all_locations, all_parts, part.name, part.mpn)
        if found_slot:
            option["slot"] = found_slot
        elif not box_has_room(box, all_locations, all_parts):
            option["full"] = True

    result = {
        "lot_id": lot_id,
        "part_id": part.id,
        "name": part.name,
        "slot": _slot_name(entry.location),
        "category": category_name,
        "box_hint": box_hint,
        "options": out,
    }
    # ADR-047 (P5.7): the assistant's box full, or a new box it named — the
    # same honest alternatives as on the Add screen (a key added; the
    # options above stay as they were).
    walk = _walk(part, all_locations, all_parts, _assistant_word(out, locations), known, category_name)
    if walk is not None:
        from .locations import card_alternatives

        alternatives = card_alternatives(walk)
        if alternatives:
            result["place_alternatives"] = alternatives
    return result


def _assistant_word(options: list[JsonDict], locations: dict[int, Any]) -> str:
    """The box the assistant named for this piece (plan or recognition): an
    existing box's name, or the name of a new one. '' = it said nothing."""
    for option in options:
        if not option.get("agent"):
            continue
        box = locations.get(option.get("box_id"))
        if box is not None:
            return box.name
        if option.get("new_name"):
            return str(option["new_name"])
    return ""


def _walk(
    part: Any, locations: list[Any], parts: list[Any], hint: str, known: JsonDict | None, category: str,
    exclude: list[int | str] | None = None, limit: int = 10,
) -> JsonDict | None:
    from .locations import place_walk

    if not hint and not known and not exclude:
        return None
    return place_walk(
        locations, parts, hint=hint, name=part.name, mpn=part.mpn,
        section=part.section.id if getattr(part, "section", None) is not None else None,
        package=part.package, mount=part.mount, known=known, exclude=exclude or [], limit=limit,
    )


async def place_alternatives(
    store: Store, lot_id: int, queue: IntakeQueue | None = None, exclude: list[int | str] | None = None,
    limit: int = 10,
) -> JsonDict:
    """„Inne miejsce” for a piece in a recovery slot (P5.6, ADR-047): the same
    walk as for a waiting thing on the Add screen, from the assistant's word in
    `destinations`. Reads only; "Odłóż" puts the piece away as before."""
    from .locations import known_place

    dest = await destinations(store, lot_id, queue)
    _entry, part = await _temp_stock(store, lot_id)
    locations = await store.list_locations()
    by_id = {loc.id: loc for loc in locations}
    parts = [other for other in await store.list_parts() if other.id != part.id]
    known = known_place(locations, parts, part.name, part.mpn, category=dest["category"])
    hint = _assistant_word(dest["options"], by_id)
    walk = _walk(part, locations, parts, hint, known, dest["category"], exclude or [], limit) or {
        "hint": "", "box_id": None, "box": "", "reason": "", "why": "", "alternatives": []}
    alternatives = walk["alternatives"]
    return {"lot_id": lot_id, "part_id": part.id, **walk, "next": alternatives[0] if alternatives else None}


def _plan_brief(row: JsonDict | None) -> JsonDict | None:
    if not row:
        return None
    return {
        "box_id": row.get("location_id"),
        "new_name": row.get("box_name") or "",
        "why": row.get("reason") or "",
    }


async def place_many(
    store: Store,
    lot_ids: list[int],
    *,
    box_id: int | None = None,
    new_name: str = "",
    by_plan: bool = False,
) -> JsonDict:
    """Put several pieces away at once: all into one box (`box_id`, or a new
    box `new_name` created once), or each into the box its sorting-plan
    proposal names (`by_plan`). A piece that cannot go is skipped with the
    reason; the rest go anyway."""
    if not by_plan and box_id is None and not (new_name or "").strip():
        raise RecoveryError("Wskaż pudełko albo podaj nazwę nowego")
    created: dict[str, int] = {}
    done: list[JsonDict] = []
    skipped: list[JsonDict] = []
    plans: dict[int, JsonDict] = {}
    if by_plan:
        try:
            plans = {r["part_id"]: r for r in await store.list_placements()}
        except (AttributeError, NotImplementedError):
            plans = {}

    async def box_named(name: str) -> int:
        key = name.casefold()
        if key not in created:
            existing = next(
                (loc for loc in await store.list_locations()
                 if loc.name.casefold() == key and not _is_recovery(loc)),
                None,
            )
            if existing is None:
                existing = await create_box(store, None, name)
            created[key] = int(existing.id)
        return created[key]

    for lot_id in dict.fromkeys(lot_ids):
        try:
            target = box_id
            if by_plan:
                entry, part = await _temp_stock(store, lot_id)
                plan = plans.get(part.id)
                if plan is None:
                    skipped.append({"lot_id": lot_id, "why": "brak propozycji asystenta"})
                    continue
                if plan.get("location_id") is not None:
                    target = int(plan["location_id"])
                else:
                    target = await box_named(str(plan.get("box_name") or ""))
            elif target is None:
                target = await box_named(new_name.strip())
            result = await place(store, lot_id, target)
        except (RecoveryError, EditError, StoreError) as exc:
            skipped.append({"lot_id": lot_id, "why": str(exc)})
            continue
        done.append({"lot_id": lot_id, **result})
    return {"done": done, "skipped": skipped}


async def _plan_of(store: Store, part_id: int | None) -> JsonDict | None:
    """The sorting-plan proposal for a part, or None."""
    if part_id is None:
        return None
    try:
        rows = await store.list_placements()
    except (AttributeError, NotImplementedError):
        return None
    return next((r for r in rows if r.get("part_id") == part_id), None)


async def _temp_stock(store: Store, lot_id: int) -> tuple[Stock, Part]:
    entry = await store.get_stock(lot_id)
    if not _slot_name(entry.location):
        raise RecoveryError(
            f"Stan {lot_id} nie leży w przegródce odzysku — nie ma czego odkładać"
        )
    part = await store.get_part(entry.part_id, full=False)
    return entry, part


async def place(
    store: Store, lot_id: int, box_id: int | None = None, new_name: str = ""
) -> JsonDict:
    """A piece moved from the slot to its target box.

    The part already has stock in that box → the pieces add up and the
    temporary entry goes. It has not → the temporary entry changes place.
    `new_name` creates a new top-level box (only now, after the click — ADR-017).
    """
    entry, part = await _temp_stock(store, lot_id)
    if box_id is None:
        if not (new_name or "").strip():
            raise RecoveryError("Wskaż pudełko albo podaj nazwę nowego")
        box = await create_box(store, None, new_name.strip())
        box_id = int(box.id)
    location = await store.get_location(box_id)
    if _is_recovery(location):
        raise RecoveryError("Pudełko docelowe nie może być przegródką odzysku")

    existing = next(
        (
            other
            for other in part.stock
            if other.location is not None
            and other.location.id == box_id
            and other.id != lot_id
        ),
        None,
    )
    if existing is not None:
        unknown = (
            existing.accuracy is not Accuracy.EXACT
            or entry.accuracy is not Accuracy.EXACT
        )
        amount = float(existing.amount or 0) + float(entry.amount or 0)
        comments = [c for c in (_comment(existing), _comment(entry)) if c]
        await store.update_stock(
            existing.id,
            amount=amount,
            accuracy=Accuracy.APPROX if unknown else Accuracy.EXACT,
            label=", ".join(dict.fromkeys(comments)),
        )
        await store.delete_stock(lot_id)
        merged = True
    else:
        await store.update_stock(lot_id, location_id=box_id)
        merged = False
    # Put away: the plan for this part is done, unless more of it still
    # waits in another slot.
    if part.id is not None:
        rest = await store.get_part(part.id, full=False)
        if not any(_slot_name(e.location) and _present(e) for e in rest.stock):
            await store.drop_placements([part.id])
    return {
        "part_id": part.id,
        "box_id": box_id,
        "box": location.label,
        "merged": merged,
    }


async def join(
    queue: IntakeQueue, store: Store, slot: str, content: bytes, source: JsonDict
) -> JsonDict:
    """Another identical piece into a taken slot (e.g. K2 = the same socket as K1).

    To check → the shot joins that item, the amount grows, the source goes to
    `extra`. To put away → the stock in the slot grows by `qty`. Whether it is
    the same thing is decided by the person at the table — they see both.
    """
    name = normalize_slot(slot)[0]
    qty = max(1, int(source.get("qty") or 1))
    state = await slots(queue, store)
    occupant = next((e for e in state["slots"] if e["slot"] == name), None)
    if occupant is None:
        raise RecoveryError(
            f"{name} jest pusta — wyślij sztukę zwyczajnie, nie dokładaj"
        )
    extra = {
        k: source.get(k)
        for k in ("photo", "k", "name", "qty")
        if source.get(k) is not None
    }
    if occupant["stage"] == "check":
        item = await queue.get(occupant["item_id"])
        if content:
            await queue.add_photo(content, parent_id=item.id)
        rec = dict(item.recovery or {})
        rec["qty"] = int(item.effective_qty or 1) + qty
        rec["extra"] = [*(rec.get("extra") or []), extra]
        item = await queue.update_recovery(item.id, rec)
        if item.qty:  # an amount typed in Warsztat grows too
            item = await queue.set_qty(item.id, rec["qty"])
        return {
            "slot": name,
            "stage": "check",
            "item_id": item.id,
            "label": item.label,
            "qty": rec["qty"],
        }
    lot_id = occupant["lot_id"]
    entry = await store.get_stock(lot_id)
    if entry.accuracy is Accuracy.EXACT:
        await store.update_stock(lot_id, amount=float(entry.amount or 0) + qty)
    return {
        "slot": name,
        "stage": "place",
        "part_id": occupant["part_id"],
        "lot_id": lot_id,
        "qty": float(entry.amount or 0) + qty,
    }


async def source_status(queue: IntakeQueue, store: Store, photo: str) -> JsonDict:
    """State of the pieces from one board photo — for Kadr: which K is at which stage.

    `check` = in the queue to check, `place` = recognized and still in a slot,
    `placed` = put away, `rejected` = rejected at verification.
    """

    def sources(item: Any) -> list[JsonDict]:
        rec = item.recovery or {}
        return [{"photo": rec.get("photo"), "k": rec.get("k")}] + [
            {"photo": e.get("photo"), "k": e.get("k")} for e in rec.get("extra") or []
        ]

    items = [
        i
        for i in await queue.recovery_items(open_only=False)
        if any(src["photo"] == photo for src in sources(i))
    ]
    # Stock entries by the reference kept in the intake history.
    by_ref: dict[str, tuple[Stock, int | None]] = {}
    if any(i.status == "committed" for i in items):
        for part in await store.list_parts():
            for entry in part.stock:
                if entry.ref:
                    by_ref[entry.ref] = (entry, part.id)
    out = []
    for item in items:
        rec = item.recovery or {}
        status: JsonDict = {
            "k": rec.get("k"),
            "item_id": item.id,
            "slot": item.location_hint,
            "label": item.label,
        }
        if item.status in ("pending", "processing"):
            status["stage"] = "check"
        elif item.status == "rejected":
            status["stage"] = "rejected"
        else:
            status["part_ids"] = [
                r["part_id"] for r in item.part_records() if r.get("part_id")
            ]
            current = [by_ref[ref] for ref in item.partdb_refs or [] if ref in by_ref]
            if not status["part_ids"]:
                status["part_ids"] = [part_id for _, part_id in current if part_id]
            still = [
                entry
                for entry, _ in current
                if _slot_name(entry.location) and _present(entry)
            ]
            status["stage"] = "place" if still else "placed"
        for src in sources(item):
            if src["photo"] == photo:
                out.append({**status, "k": src["k"]})
    return {"photo": photo, "items": out}


__all__ = [
    "EditError",
    "RecoveryError",
    "SlotTaken",
    "check_free",
    "destinations",
    "ensure_slot",
    "first_free",
    "join",
    "assign_slot",
    "slot_from_hint",
    "normalize_slot",
    "place",
    "source_status",
    "slots",
]
