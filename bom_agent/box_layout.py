"""The box creator (ADR-037): a grid of rows and columns, merged compartments.

A layout is `{"rows": R, "cols": C, "cells": [{"n", "r", "c", "h", "w"}]}`.
Each cell is one compartment: a rectangle from row `r`, column `c`, `h` rows
high and `w` columns wide. Its number `n` is the number of its first (top-left)
grid cell counted row by row from 1, so merging never renumbers the others and
the labels on the box stay valid. Every compartment is a location under the
box named with that number ("01", "02", ...); a 1x1 layout has none.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .store import Location, Store

MAX_SIDE = 20  # the biggest organiser on the shelf is far smaller


class LayoutError(ValueError):
    """The layout cannot be stored; the message is for the person."""


@dataclass(frozen=True)
class Cell:
    r: int
    c: int
    h: int = 1
    w: int = 1

    def number(self, cols: int) -> int:
        return self.r * cols + self.c + 1


def parse(rows: Any, cols: Any, cells: Any) -> tuple[int, int, list[Cell]]:
    """Check the layout: every grid cell covered exactly once by rectangles.

    No `cells` = every grid cell is its own compartment."""
    try:
        rows, cols = int(rows), int(cols)
    except (TypeError, ValueError) as exc:
        raise LayoutError("Podaj liczbę wierszy i kolumn.") from exc
    if not (1 <= rows <= MAX_SIDE and 1 <= cols <= MAX_SIDE):
        raise LayoutError(f"Wiersze i kolumny: od 1 do {MAX_SIDE}.")
    if not cells:
        return rows, cols, [Cell(r, c) for r in range(rows) for c in range(cols)]
    out: list[Cell] = []
    taken: set[tuple[int, int]] = set()
    for raw in cells:
        try:
            cell = Cell(int(raw["r"]), int(raw["c"]), int(raw.get("h", 1)), int(raw.get("w", 1)))
        except (TypeError, ValueError, KeyError) as exc:
            raise LayoutError("Zły opis przegródki.") from exc
        if cell.h < 1 or cell.w < 1 or cell.r < 0 or cell.c < 0:
            raise LayoutError("Zły opis przegródki.")
        if cell.r + cell.h > rows or cell.c + cell.w > cols:
            raise LayoutError("Przegródka wychodzi poza pudełko.")
        for r in range(cell.r, cell.r + cell.h):
            for c in range(cell.c, cell.c + cell.w):
                if (r, c) in taken:
                    raise LayoutError("Dwie przegródki zachodzą na siebie.")
                taken.add((r, c))
        out.append(cell)
    if len(taken) != rows * cols:
        raise LayoutError("Część siatki nie należy do żadnej przegródki.")
    out.sort(key=lambda cell: (cell.r, cell.c))
    return rows, cols, out


def to_json(rows: int, cols: int, cells: list[Cell]) -> str:
    return json.dumps(
        {
            "rows": rows,
            "cols": cols,
            "cells": [
                {"n": cell.number(cols), "r": cell.r, "c": cell.c, "h": cell.h, "w": cell.w}
                for cell in cells
            ],
        },
        separators=(",", ":"),
    )


def compartment_name(n: int) -> str:
    return f"{n:02d}"


async def apply(
    store: Store,
    *,
    box_id: int | None,
    parent_id: int | None,
    name: str,
    rows: Any,
    cols: Any,
    cells: Any,
    occupied: set[int],
) -> tuple[Location, dict[int, int]]:
    """Create or reshape a box. Returns the box and `{number: location id}`.

    `occupied` = location ids that hold stock; such a compartment is never
    removed (the whole change is refused, nothing is written)."""
    rows, cols, grid = parse(rows, cols, cells)
    wanted = {compartment_name(cell.number(cols)) for cell in grid} if len(grid) > 1 else set()
    locations = await store.list_locations()

    if box_id is None:
        name = (name or "").strip()
        if not name:
            raise LayoutError("Podaj nazwę pudełka.")
        kids: list[Location] = []
    else:
        box = next((loc for loc in locations if loc.id == box_id), None)
        if box is None:
            raise LayoutError(f"Nie ma pudełka #{box_id}.")
        kids = [loc for loc in locations if loc.parent_id == box_id]
        has_kids = {loc.parent_id for loc in locations}
        gone = [k for k in kids if k.name not in wanted]
        busy = [k.name for k in gone if k.id in occupied or k.id in has_kids]
        if busy:
            raise LayoutError(
                "W tych przegródkach coś leży, a nowy układ je usuwa: "
                f"{', '.join(sorted(busy))}. Najpierw je opróżnij."
            )

    if box_id is None:
        box = await store.create_location(name, parent_id)
        assert box.id is not None
        box_id = box.id
    else:
        for kid in kids:
            if kid.name not in wanted:
                assert kid.id is not None
                await store.delete_location(kid.id)
    existing = {k.name: k.id for k in kids if k.name in wanted}
    numbers: dict[int, int] = {}
    for cell in grid if len(grid) > 1 else []:
        n = cell.number(cols)
        loc_id = existing.get(compartment_name(n))
        if loc_id is None:
            loc_id = (await store.create_location(compartment_name(n), box_id)).id
        assert loc_id is not None
        numbers[n] = loc_id
    await store.set_location_layout(box_id, to_json(rows, cols, grid) if len(grid) > 1 else "")
    return await store.get_location(box_id), numbers
