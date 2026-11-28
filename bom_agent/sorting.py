"""The sorting plan (ADR-038): the assistant proposes a box, a person puts away.

A proposal says "this loose part belongs in that box, because …". It changes
no stock: the part becomes "in a box" only when a person puts it there in
sort mode, choosing the compartment as they do it.

Two helpers serve the screen besides the plan:

* **Photo group.** Parts registered from one queue photo (a resistor kit
  photographed once, read as 20 values) lie together on the table. Their
  photo address names the queue item (`/api/intake/77/photo`), so the group
  is read from the photo, with no extra column.
* **Put away many at once.** A whole photo group, or every proposal of a kit
  box, goes to one place in one request.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .locations import find_box, match_location
from .recovery import ROOT as RECOVERY_ROOT
from .store import Accuracy, Location, Part, Store, StoreError
from .warsztat_edit import EditError, assign_box

INTAKE_PHOTO = re.compile(r"/api/intake/(\d+)/photo")
MAX_REASON = 200


class PlanError(RuntimeError):
    """The plan cannot be written — the reason is in the message."""


def photo_group(part: Part) -> int | None:
    """The queue item whose photo this part was registered from, or None."""
    for media in [part.main_photo, *part.media]:
        address = media.address if media is not None else None
        if address:
            found = INTAKE_PHOTO.search(address)
            if found:
                return int(found.group(1))
    return None


def is_loose(part: Part) -> bool:
    """Has stock, and some of it lies in no box — what sort mode works on.
    An exact zero is used up (built into a device), nothing to put away."""
    return any(
        entry.location is None
        and not (entry.accuracy is Accuracy.EXACT and not entry.amount)
        for entry in part.stock
    )


def in_recovery(part: Part) -> bool:
    """Some stock still lies in a temporary recovery slot (Odzysk › Pudełko N ›
    PN-MM) — it waits for its real box just like a loose part does."""
    return any(
        entry.location is not None
        and entry.location.path
        and entry.location.path[0] == RECOVERY_ROOT
        and not (entry.accuracy is Accuracy.EXACT and not entry.amount)
        for entry in part.stock
    )


def needs_box(part: Part) -> bool:
    """What the plan is for: loose parts and pieces in recovery slots."""
    return is_loose(part) or in_recovery(part)


def needs_target(part: Part, locations: Iterable[Location]) -> bool:
    """`needs_box`, or the part lies only in a project box (ADR-048): its plan
    is the target place kept for "unpack the box". A separate predicate:
    `needs_box` also means "loose, to be sorted" on the screens."""
    from .project_box import waits_in_project_box

    if needs_box(part):
        return True
    by_id = {loc.id: loc for loc in locations}
    return waits_in_project_box(part, by_id)


def _part_id(ref: Any) -> int | None:
    text = str(ref).strip().lstrip("#")
    if text.startswith("parts/"):
        text = text[len("parts/") :]
    return int(text) if text.isdigit() else None


@dataclass
class PlanReport:
    planned: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def as_text(self) -> str:
        lines = [f"Zaplanowane: {len(self.planned)}"]
        lines += [f"  · {line}" for line in self.planned]
        if self.skipped:
            lines.append(f"Pominięte: {len(self.skipped)}")
            lines += [f"  · {line}" for line in self.skipped]
        return "\n".join(lines)


# A proposed new box is shown as "worth creating" from this many parts on;
# fewer parts are a hint to use an existing box instead (ADR-038 pt 8) — a
# box with one part in it is what nobody wants.
MIN_NEW_BOX = 5
MAX_BOX_NAME = 60


class BoxFull(PlanError):
    """The box is marked full — propose another one or a new one."""

    def __init__(self, code: str) -> None:
        super().__init__(f"{code} jest oznaczone jako pełne")
        self.code = code


def _target(
    locations: list[Location], wanted: str
) -> tuple[Location | None, str]:
    """(existing box, "") or (None, name of a box to create). A project box
    (ADR-048) is returned as it is — never full; the callers decide."""
    parents = {loc.id: loc.full for loc in locations}
    wanted = " ".join(wanted.split())
    if not wanted:
        raise PlanError("Brak pudełka w propozycji.")
    box = find_box(locations, wanted)
    if box is not None:
        if _recovery(box):
            raise PlanError(f"{box.code} to przegródka odzysku — tam plan nie trafia.")
        if box.project_box:
            return box, ""
        if box.full or (box.parent_id is not None and parents.get(box.parent_id, False)):
            raise BoxFull(box.code)
        return box, ""
    if len(wanted) > MAX_BOX_NAME:
        raise PlanError(f"Nazwa nowego pudełka za długa: {wanted!r}.")
    return None, wanted


async def write_plan(
    store: Store, entries: Iterable[Mapping[str, Any]], *, actor: str = "agent"
) -> PlanReport:
    """Write proposals `{part, box, reason}`. `part` is the part number (#id),
    `box` a code, name or path of an existing box — or the name of a box to
    create (a family of parts, not one type). Loose parts, pieces lying in
    recovery slots and parts lying only in a project box (ADR-048) are
    planned; parts already in a real box and unknown parts are skipped with a
    reason. A project box is never a target."""
    entries = list(entries)
    if not entries:
        raise PlanError("Pusty plan — podaj części i pudełka.")
    locations = await store.list_locations()
    parts = {part.id: part for part in await store.list_parts()}
    from .locations import box_fits, box_sections

    # A box is for one section (ADR-044): a tool or a drone part is not
    # planned into a box of ordinary parts, whatever the proposal says.
    of_box = box_sections(locations, parts.values())

    report = PlanReport()
    rows: list[tuple[int, int | None, str, str]] = []
    new_boxes: dict[str, int] = {}
    for entry in entries:
        part_id = _part_id(entry.get("part"))
        part = parts.get(part_id) if part_id is not None else None
        if part is None:
            report.skipped.append(f"{entry.get('part')!r}: nie ma takiej części")
            continue
        if not needs_target(part, locations):
            where = "nie ma stanu" if not part.stock else "już leży w pudełku"
            report.skipped.append(f"#{part.id} {part.name}: {where}")
            continue
        try:
            box, new_name = _target(locations, str(entry.get("box") or ""))
        except BoxFull as exc:
            report.skipped.append(
                f"#{part.id} {part.name}: {exc} — zaproponuj inne albo nowe pudełko"
            )
            continue
        if box is not None and box.project_box:
            report.skipped.append(
                f"#{part.id} {part.name}: {box.code} to pudełko projektu — miejsce tymczasowe, "
                "podaj pudełko docelowe"
            )
            continue
        if box is not None and part.section is not None and not box_fits(of_box.get(box.id), part.section.id):
            report.skipped.append(
                f"#{part.id} {part.name}: {box.code} to pudełko innego działu niż "
                f"„{part.section.name}” — podaj pudełko tego działu albo nazwę nowego"
            )
            continue
        reason = str(entry.get("reason") or "").strip()[:MAX_REASON]
        assert part.id is not None
        rows.append((part.id, box.id if box else None, reason, new_name))
        if box:
            report.planned.append(f"#{part.id} {part.name} → {box.code}")
        else:
            new_boxes[new_name] = new_boxes.get(new_name, 0) + 1
            report.planned.append(f"#{part.id} {part.name} → NOWE „{new_name}”")
    if rows:
        await store.set_placements(rows, actor=actor)
    for name, count in new_boxes.items():
        if count < MIN_NEW_BOX:
            report.skipped.append(
                f"uwaga: nowe pudełko „{name}” ma tylko {count} części — rozważ "
                f"istniejące (od {MIN_NEW_BOX} części hub proponuje je założyć)"
            )
    return report


async def relink_new_boxes(store: Store) -> int:
    """Proposals naming a box that the person has created since then point
    at that box now. Returns how many were relinked."""
    rows = [r for r in await store.list_placements() if r["location_id"] is None]
    if not rows:
        return 0
    locations = [loc for loc in await store.list_locations() if not _recovery(loc)]
    relinked = []
    for row in rows:
        box = find_box(locations, row["box_name"])
        if box is not None and box.id is not None:
            relinked.append((row["part_id"], box.id, row["reason"]))
    if relinked:
        await store.set_placements(relinked, actor="agent")
    return len(relinked)


async def remember_box_hint(
    store: Store, part_ids: Iterable[int], hint: str, reason: str
) -> int:
    """The box the assistant named while recognising a part (`box_hint`)
    becomes its proposal, if the part stayed loose after approval — or went
    into a project box and lies nowhere else (ADR-048: the target place is
    kept). A hint naming a project box is no target."""
    hint = " ".join((hint or "").split())
    if not hint:
        return 0
    locations = await store.list_locations()
    try:
        box, new_name = _target(locations, hint)
    except PlanError:
        # Unknown recovery slot or a full box: no proposal rather than a wrong one.
        return 0
    if box is not None and box.project_box:
        return 0
    rows = []
    for part_id in part_ids:
        part = await store.get_part(part_id, full=False)
        if needs_target(part, locations):
            rows.append((part_id, box.id if box else None, reason, new_name))
    if rows:
        await store.set_placements(rows, actor="agent")
    return len(rows)


def _recovery(location: Location) -> bool:
    return bool(location.path) and location.path[0] == RECOVERY_ROOT


@dataclass
class PutResult:
    done: list[int] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)


async def put_away(store: Store, part_ids: Iterable[int], box_id: int) -> PutResult:
    """Put loose parts into one box or compartment. A part that is not loose
    any more (put away meanwhile) is skipped. Proposals stay: the screens use
    them only for loose parts, and after "Undo" the part is back with its plan."""
    result = PutResult()
    for part_id in dict.fromkeys(part_ids):
        try:
            part = await store.get_part(part_id, full=False)
            if not is_loose(part):
                why = "Ta część już leży w pudełku."
                result.skipped.append({"id": part_id, "why": why})
                continue
            await assign_box(store, part_id, box_id)
        except (EditError, StoreError) as exc:
            result.skipped.append({"id": part_id, "why": str(exc)})
            continue
        result.done.append(part_id)
    return result
