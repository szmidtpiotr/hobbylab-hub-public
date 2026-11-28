"""Project boxes (ADR-048): a temporary container tied to a project.

Parts for a project arrive from several suppliers and go into one box, so
nobody hunts for single parts while building; afterwards the rest is put
away. A part in a project box keeps its target place, worked out on read:

1. the same part already lies in an ordinary box → that box ("known");
2. the same name, or the same chip of another maker, lies in an ordinary box
   (`known_place`) → that place ("known");
3. the part's sorting plan (`placement`, e.g. the assistant's `box_hint`
   remembered at approval) → that box or the name of a new one ("plan");
4. otherwise "to be decided".

The store marks every location inside a marked box (`Location.project_box`),
so the rules elsewhere ask one attribute.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .store import Accuracy, Location, Part

NO_TARGET = "docelowo: do ustalenia"


def _present(entry: Any) -> bool:
    """Stock that is really there — an exact zero is used up."""
    return not (entry.accuracy is Accuracy.EXACT and not entry.amount)


def _recovery(loc: Location | None) -> bool:
    from .recovery import ROOT

    return bool(loc is not None and loc.path and loc.path[0] == ROOT)


def ordinary(loc: Location | None) -> bool:
    """A final place: a box that is neither a recovery slot nor a project box."""
    return loc is not None and not loc.project_box and not _recovery(loc)


def _loc_of(entry: Any, by_id: Mapping[int | None, Location]) -> Location | None:
    if getattr(entry, "host_part_id", None):
        return None  # mounted in another thing (ADR-044): not in a box
    return by_id.get(entry.location.id if entry.location else None)


def project_entries(part: Part, by_id: Mapping[int | None, Location]) -> list[tuple[Any, Location]]:
    """The part's present stock entries lying in a project box, with their place."""
    out = []
    for entry in part.stock:
        loc = _loc_of(entry, by_id)
        if loc is not None and loc.project_box and _present(entry):
            out.append((entry, loc))
    return out


def ordinary_entries(part: Part, by_id: Mapping[int | None, Location]) -> list[tuple[Any, Location]]:
    out = []
    for entry in part.stock:
        loc = _loc_of(entry, by_id)
        if ordinary(loc) and _present(entry):
            out.append((entry, loc))
    return out


def waits_in_project_box(part: Part, by_id: Mapping[int | None, Location]) -> bool:
    """Lies in a project box and nowhere in an ordinary box: its target place
    is not known from its own stock, so a plan is worth keeping (ADR-048)."""
    return bool(project_entries(part, by_id)) and not ordinary_entries(part, by_id)


def _slot_order(code: str) -> tuple:
    return tuple((0, int(b), "") if b.isdigit() else (1, 0, b) for b in code.split("/"))


def _root(loc: Location, by_id: Mapping[int | None, Location]) -> Location:
    """The box a compartment belongs to (a box with a layout holds compartments)."""
    parent = by_id.get(loc.parent_id)
    if parent is not None and (parent.layout or loc.name.strip().isdigit()):
        return parent
    return loc


def _project(loc: Location) -> dict[str, Any] | None:
    return {"id": loc.project_id, "name": loc.project_name} if loc.project_id is not None else None


def target_of(
    part: Part,
    locations: list[Location],
    parts: list[Part],
    plan: Mapping[str, Any] | None,
    *,
    by_id: Mapping[int | None, Location] | None = None,
    room: dict[int, bool] | None = None,
) -> dict[str, Any]:
    """Where a part lying in a project box goes afterwards (module docstring).
    `plan`: the part's `placement` row or None. `room`: a cache box id → has
    room, shared by the callers of one listing."""
    from .locations import box_has_room, known_place, place_in_box

    by_id = by_id if by_id is not None else {loc.id: loc for loc in locations}
    room = room if room is not None else {}

    def slot_in(box: Location) -> dict[str, Any] | None:
        if not any(loc.parent_id == box.id for loc in locations):
            return None
        found = place_in_box(box, locations, parts, part.name, part.mpn)
        return {"id": found["id"], "code": found["code"]} if found else None

    def has_room(box: Location) -> bool:
        if box.id not in room:
            room[box.id] = box_has_room(box, locations, parts)
        return room[box.id]

    own = sorted(ordinary_entries(part, by_id), key=lambda hit: _slot_order(hit[1].code))
    if own:
        loc = own[0][1]
        box = _root(loc, by_id)
        return {"box": box.id, "code": box.code, "slot": {"id": loc.id, "code": loc.code} if loc is not box else None,
                "new": "", "why": "tu już leży ta część", "source": "known", "reason": ""}
    category = part.category.name if part.category else ""
    known = known_place(locations, parts, part.name, part.mpn, skip_part=part.id, category=category)
    if known:
        loc = by_id.get(known["id"])
        box = _root(loc, by_id) if loc is not None else None
        return {"box": box.id if box else known["id"], "code": box.code if box else known["code"],
                "slot": {"id": known["id"], "code": known["code"]} if loc is not None and loc is not box else None,
                "new": "", "why": f"tu leży {known['part']}", "source": "known", "reason": ""}
    if plan:
        why = str(plan.get("reason") or "").strip() or "plan sortowania"
        loc_id = plan.get("location_id")
        if loc_id is not None:
            loc = by_id.get(loc_id)
            if loc is not None:
                box = _root(loc, by_id)
                if loc.project_box:
                    return {"box": None, "code": "", "slot": None, "new": "",
                            "why": f"{box.code} to pudełko projektu — {NO_TARGET}", "source": None,
                            "reason": "project"}
                if not has_room(box):
                    return {"box": None, "code": box.code, "slot": None, "new": "",
                            "why": f"{box.code} pełne", "source": None, "reason": "full"}
                slot = {"id": loc.id, "code": loc.code} if loc is not box else slot_in(box)
                return {"box": box.id, "code": box.code, "slot": slot, "new": "", "why": why,
                        "source": "plan", "reason": ""}
        elif str(plan.get("box_name") or "").strip():
            return {"box": None, "code": "", "slot": None, "new": str(plan["box_name"]).strip(),
                    "why": why, "source": "plan", "reason": ""}
    return {"box": None, "code": "", "slot": None, "new": "", "why": NO_TARGET, "source": None, "reason": "none"}


def project_place(
    part: Part, locations: list[Location], parts: list[Part], plans: Mapping[int, Mapping[str, Any]],
    *, by_id: Mapping[int | None, Location] | None = None, room: dict[int, bool] | None = None,
) -> dict[str, Any] | None:
    """`{now, target}` for a part lying in a project box, else None. `now` is
    the first project box it lies in."""
    by_id = by_id if by_id is not None else {loc.id: loc for loc in locations}
    inside = project_entries(part, by_id)
    if not inside:
        return None
    _entry, loc = min(inside, key=lambda hit: _slot_order(hit[1].code))
    box = by_id.get(loc.project_box_id) or loc
    return {
        "now": {"box": box.id, "code": box.code, "slot": {"id": loc.id, "code": loc.code} if loc is not box else None,
                "project": _project(box)},
        "target": target_of(part, locations, parts, plans.get(part.id), by_id=by_id, room=room),
    }


def contents(
    locations: list[Location], parts: Iterable[Part], plans: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Every marked box with what lies in it and where each thing goes after."""
    parts = list(parts)
    by_id = {loc.id: loc for loc in locations}
    room: dict[int, bool] = {}
    boxes = {
        loc.id: {"id": loc.id, "code": loc.code, "name": loc.name, "project": _project(loc), "items": []}
        for loc in locations
        if loc.project_box and loc.project_box_id == loc.id
    }
    for part in parts:
        inside = project_entries(part, by_id)
        if not inside:
            continue
        target = target_of(part, locations, parts, plans.get(part.id), by_id=by_id, room=room)
        per_box: dict[int, list[tuple[Any, Location]]] = {}
        for entry, loc in inside:
            per_box.setdefault(loc.project_box_id, []).append((entry, loc))
        for box_id, hits in per_box.items():
            box = boxes.get(box_id)
            if box is None:
                continue
            first = min(hits, key=lambda hit: _slot_order(hit[1].code))[1]
            box["items"].append({
                "part_id": part.id,
                "name": part.name,
                "label": ", ".join(e.label for e, _ in hits if getattr(e, "label", "")),
                "amount": sum(float(e.amount or 0) for e, _ in hits),
                "approx": any(e.accuracy is not Accuracy.EXACT for e, _ in hits),
                "now": {"box": box_id, "code": box["code"],
                        "slot": {"id": first.id, "code": first.code} if first.id != box_id else None,
                        "project": box["project"]},
                "target": target,
            })
    out = sorted(boxes.values(), key=lambda b: b["code"])
    for box in out:
        box["items"].sort(key=lambda item: item["name"].casefold())
    return out


def project_boxes_of(locations: Iterable[Location], project_id: int) -> list[dict[str, Any]]:
    """The marked boxes linked to a project: `[{id, code, name}]`."""
    return sorted(
        ({"id": loc.id, "code": loc.code, "name": loc.name}
         for loc in locations
         if loc.project_box and loc.project_box_id == loc.id and loc.project_id == project_id),
        key=lambda b: b["code"],
    )


def project_summary(project: Mapping[str, Any], locations: list[Location], parts: list[Part]) -> dict[str, Any]:
    """What of a project's list already lies in its project box(es), and what is
    missing. `project` is `projects.evaluate(...)` output: each line has its
    `availability` (the same matching the project list uses)."""
    boxes = project_boxes_of(locations, project["id"])
    mine = {b["id"] for b in boxes}
    by_id = {loc.id: loc for loc in locations}
    by_part = {p.id: p for p in parts}

    def in_box(part_ids: Iterable[int]) -> tuple[float, bool, bool]:
        total, approx, uncounted = 0.0, False, False
        for pid in part_ids:
            part = by_part.get(pid)
            if part is None:
                continue
            for entry, loc in project_entries(part, by_id):
                if loc.project_box_id not in mine:
                    continue
                total += float(entry.amount or 0)
                if entry.accuracy is not Accuracy.EXACT:
                    approx = True
                    uncounted = uncounted or entry.accuracy is Accuracy.PRESENT
        return total, approx, uncounted

    lines, listed = [], set()
    summary = {"lines": 0, "in_box": 0, "partly": 0, "elsewhere": 0, "missing": 0}
    for line in project.get("items", []):
        info = line.get("availability") or {}
        ids = list(info.get("parts") or [])
        listed.update(ids)
        qty = float(line.get("qty") or 1)
        have, approx, uncounted = in_box(ids)
        if line.get("status") == "skip":
            state = "skip"
        elif have >= qty or (uncounted and have == 0):
            state = "in_box"
        elif have > 0 or uncounted:
            state = "partly"
        elif info.get("state") in ("have", "partly"):
            state = "elsewhere"
        else:
            state = "missing"
        if state != "skip":
            summary["lines"] += 1
            summary[state] += 1
        lines.append({"item_id": line.get("id"), "wanted": line.get("wanted"), "qty": qty,
                      "status": line.get("status") or "", "in_box": have, "approx": approx,
                      "parts": ids, "state": state})
    other = []
    for part in parts:
        if part.id in listed:
            continue
        hits = [(e, loc) for e, loc in project_entries(part, by_id) if loc.project_box_id in mine]
        if hits:
            other.append({"part_id": part.id, "name": part.name,
                          "amount": sum(float(e.amount or 0) for e, _ in hits),
                          "approx": any(e.accuracy is not Accuracy.EXACT for e, _ in hits)})
    other.sort(key=lambda o: o["name"].casefold())
    return {"project_id": project["id"], "boxes": boxes, "lines": lines, "other": other, "summary": summary}
