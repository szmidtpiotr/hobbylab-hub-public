"""What the hub knows about one unit before and after a test (stage 14.3).

`context()` gathers it: the type profile (the person's choice for the part,
else a guess from the category and name), the number of cells, the known cell
model and its factory capacity, the best capacity among the part's other units,
the last capacity and the last internal resistance. `plan()` and `judge()`
turn that into a test plan and a verdict (`battery_profiles`).

Hub settings used (kept with history):
* `battery_types`   {part id: {"type": key, "cells": n}} — the person's choice;
* `battery_lead_mohm` the leads' and holder's own resistance; unset = the
  measured resistance does not judge (see `battery_profiles.verdict`).
"""

from __future__ import annotations

from typing import Any

from . import battery_profiles as bp

TYPES_SETTING = "battery_types"
LEAD_SETTING = "battery_lead_mohm"


def _value(m: dict[str, Any], key: str) -> float | None:
    p = next((p for p in m.get("params") or [] if p.get("key") == key), None)
    return p.get("value_num") if p else None


def capacity_of(m: dict[str, Any]) -> float | None:
    """A capacity that counts: a capacity test that ended at the cut-off."""
    if m.get("kind") != "capacity" or m.get("outcome") not in ("", "cutoff"):
        return None
    return _value(m, "capacity_mah")


async def context(store: Any, unit_id: int) -> dict[str, Any]:
    unit = await store.get_unit(unit_id)
    part = await store.get_part(unit["part_id"])
    settings = await store.hub_settings()
    chosen = (settings.get(TYPES_SETTING) or {}).get(str(part.id)) or {}
    category = part.category.label if part.category else ""
    guessed = bp.guess_type(category, part.name)
    type_key = chosen.get("type") or guessed
    profile = bp.PROFILES.get(type_key) if type_key else None
    cells = int(chosen.get("cells") or (bp.guess_cells(type_key, part.name) if profile else 1))
    model = unit.get("model") or bp.guess_model(part.name, part.mpn, unit.get("note") or "") or ""
    nominal = bp.KNOWN_CELLS.get(model, {}).get("mah") if model else None

    history = unit.get("history") or []
    last_cap = next((c for m in reversed(history) if (c := capacity_of(m))), None)
    quick = next((m for m in reversed(history)
                  if m.get("kind") == "resistance" and _value(m, "ir_mohm") is not None), None)
    last_ir = _value(quick, "ir_mohm") if quick else None
    last_quick = ({"ir_mohm": last_ir, "rest_v": _value(quick, "rest_v"), "at": quick.get("taken_at"),
                   "note": quick.get("note") or ""} if quick else None)
    best = None
    for other in await store.list_units(part.id):
        full = await store.get_unit(other["id"])
        for m in full.get("history") or []:
            cap = capacity_of(m)
            if cap and (best is None or cap > best):
                best = cap
    return {
        "unit": unit, "part": {"id": part.id, "name": part.name, "category": category},
        "type": type_key, "type_source": "person" if chosen.get("type") else ("guess" if guessed else None),
        "cells": cells, "model": model, "model_source": "unit" if unit.get("model") else ("guess" if model else None),
        "nominal_mah": nominal, "best_mah": best, "last_mah": last_cap, "last_ir_mohm": last_ir, "last_quick": last_quick,
        "lead_mohm": settings.get(LEAD_SETTING),
    }


def plan(ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Current and cut-off for a capacity test of this unit; None without a type."""
    if not ctx["type"]:
        return None
    reference = ctx["nominal_mah"] or ctx["last_mah"] or ctx["best_mah"]
    return bp.test_plan(ctx["type"], ctx["cells"], reference)


def judge(ctx: dict[str, Any], *, capacity_mah: float | None = None, ir_mohm: float | None = None) -> dict[str, Any] | None:
    """The verdict from the newest values (a fresh one passed in wins over the stored)."""
    if not ctx["type"]:
        return None
    v = bp.verdict(
        ctx["type"], cells=ctx["cells"],
        capacity_mah=capacity_mah if capacity_mah is not None else ctx["last_mah"],
        nominal_mah=ctx["nominal_mah"], best_mah=max(filter(None, [ctx["best_mah"], capacity_mah]), default=None),
        ir_mohm=ir_mohm if ir_mohm is not None else ctx["last_ir_mohm"],
        lead_mohm=ctx["lead_mohm"],
    )
    if v:
        v["text"] = bp.verdict_text(v)
    return v


async def set_part_type(store: Any, part_id: int, type_key: str | None, cells: int | None) -> dict[str, Any]:
    """The person's choice of type (and cells) for a part; None = back to the guess."""
    if type_key is not None and type_key not in bp.PROFILES:
        raise ValueError(f"Nieznany typ akumulatora: {type_key}")
    if cells is not None and not 1 <= int(cells) <= 24:
        raise ValueError("Liczba ogniw 1–24")
    settings = await store.hub_settings()
    types = dict(settings.get(TYPES_SETTING) or {})
    if type_key is None:
        types.pop(str(part_id), None)
    else:
        types[str(part_id)] = {"type": type_key, "cells": int(cells or bp.PROFILES[type_key].cells)}
    await store.set_hub_setting(TYPES_SETTING, types)
    return types.get(str(part_id)) or {}
