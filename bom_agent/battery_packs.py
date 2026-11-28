"""Self-discharge and choosing cells for a pack (stage 14.4, ADR-041). Pure.

**Self-discharge.** A charged cell's rest voltage is written down ("start"),
the cell lies, and after 7 and 14 days the voltage is read again ("check").
A cell damaged by a deep discharge loses voltage much faster than a healthy
one. Start after the cell rested an hour off the charger — straight from the
charger the voltage falls by itself (surface charge) and looks like a fault.

**Packs.** From the units of one part with a finished capacity test: groups
of cells close in capacity (and in resistance, when measured), e.g. three
cells for a 3S pack. Cells in series must match, or the weakest one is
over-discharged first. With parallel cells (3S2P) the parallel groups are
built first so that their sums match.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .battery_profiles import PROFILES

CHECK_DAYS = (7, 14)
# Voltage loss per cell per day at rest, mV: up to `good` good, up to `weak` weak.
SELF_DISCHARGE = {
    "liion": (3.0, 7.0),
    "lifepo4": (2.0, 5.0),
    "nimh": (12.0, 25.0),  # plain NiMH loses ~1 %/day; low-self-discharge ones far less
    "lead6": (3.0, 8.0),
    "lead12": (3.0, 8.0),
}
# Spread of capacity in a group: up to 5 % fine, up to 10 % acceptable.
SPREAD_OK, SPREAD_MAX = 0.05, 0.10


def _when(text: str) -> datetime:
    at = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return at if at.tzinfo else at.replace(tzinfo=datetime.now().astimezone().tzinfo)


def phase(m: dict[str, Any]) -> str:
    p = next((p for p in m.get("params") or [] if p.get("key") == "phase"), None)
    return str((p or {}).get("text") or "")


def _v(m: dict[str, Any], key: str) -> float | None:
    p = next((p for p in m.get("params") or [] if p.get("key") == key), None)
    return p.get("value_num") if p else None


def self_discharge_state(history: list[dict[str, Any]], now: datetime) -> dict[str, Any] | None:
    """The last self-discharge series of a unit: start, checks, what is due.
    None = never started."""
    series = [m for m in history if m.get("kind") == "self_discharge"]
    starts = [m for m in series if phase(m) == "start"]
    if not starts:
        return None
    start = starts[-1]
    began = _when(start["taken_at"])
    checks = [m for m in series if phase(m) == "check" and _when(m["taken_at"]) > began]
    done_days = [(_when(m["taken_at"]) - began).days for m in checks]
    due = None
    for day in CHECK_DAYS:
        if not any(d >= day for d in done_days):
            due = {"day": day, "at": (began + timedelta(days=day)).isoformat(timespec="minutes")}
            break
    return {
        "start_id": start["id"], "started_at": start["taken_at"], "start_v": _v(start, "start_v"),
        "checks": [{"id": m["id"], "at": m["taken_at"], "days": d, "v": _v(m, "now_v"),
                    "drop_mv_day": _v(m, "drop_mv_day")} for m, d in zip(checks, done_days)],
        "due": due, "due_now": bool(due) and now >= _when(due["at"]), "finished": due is None,
    }


def check_values(type_key: str, cells: int, start_v: float, now_v: float, days: float) -> dict[str, Any]:
    """The drop since the start and its verdict."""
    n = cells or PROFILES[type_key].cells
    drop_mv = (start_v - now_v) * 1000
    per_day = max(0.0, drop_mv) / max(days, 0.5) / n
    good, weak = SELF_DISCHARGE[type_key]
    state = "good" if per_day <= good else "weak" if per_day <= weak else "bad"
    return {"drop_mv": round(drop_mv), "drop_mv_day": round(per_day, 1), "state": state}


def check_text(values: dict[str, Any], days: float) -> str:
    head = {"good": "Dobra", "weak": "Słaba", "bad": "Do wymiany"}[values["state"]]
    return (f"{head}: samorozładowanie {values['drop_mv']} mV w {round(days)} dni "
            f"({values['drop_mv_day']} mV na dobę na ogniwo).")


# --- packs -----------------------------------------------------------------------------


def _spread(caps: list[float]) -> float:
    return (max(caps) - min(caps)) / (sum(caps) / len(caps)) if caps else 0.0


def _best_group(cells: list[dict[str, Any]], size: int, key: str = "mah") -> list[dict[str, Any]] | None:
    """`size` cells with the smallest capacity spread (sorted window), then the
    smallest resistance spread among equal ones."""
    ordered = sorted(cells, key=lambda c: c[key])
    best, best_score = None, None
    for i in range(len(ordered) - size + 1):
        window = ordered[i:i + size]
        irs = [c["ir"] for c in window if c.get("ir") is not None]
        score = (round(_spread([c[key] for c in window]), 3), _spread(irs) if len(irs) == size else 0,
                 -sum(c[key] for c in window))
        if best_score is None or score < best_score:
            best, best_score = window, score
    return best


def _parallel_groups(cells: list[dict[str, Any]], series: int, parallel: int) -> list[list[dict[str, Any]]] | None:
    """`series` groups of `parallel` cells with sums as equal as possible:
    the strongest cells first, each to the group with the smallest sum so far."""
    need = series * parallel
    if len(cells) < need:
        return None
    # Take the `need` cells closest to each other (smallest overall spread).
    pool = _best_group(cells, need) or []
    groups: list[list[dict[str, Any]]] = [[] for _ in range(series)]
    for cell in sorted(pool, key=lambda c: -c["mah"]):
        open_groups = [g for g in groups if len(g) < parallel]
        target = min(open_groups, key=lambda g: sum(c["mah"] for c in g))
        target.append(cell)
    return groups


def _series_packs(cells: list[dict[str, Any]], size: int) -> list[list[dict[str, Any]]]:
    """The most packs of `size` cells whose capacity spread stays within
    SPREAD_MAX; among those, the smallest worst spread. Cells sorted by
    capacity: a good group is a run of neighbours, so a walk over the sorted
    list (take the next `size` cells as a pack, or skip one) finds the best."""
    ordered = sorted(cells, key=lambda c: c["mah"])
    n = len(ordered)
    memo: dict[int, tuple[tuple, list]] = {}

    def best(i: int) -> tuple[tuple, list]:
        if i in memo:
            return memo[i]
        result = ((0, 0.0, 0.0), [])  # (packs, -worst spread, -sum of spreads)
        if i < n:
            result = best(i + 1)
            if i + size <= n:
                window = ordered[i:i + size]
                spread = _spread([c["mah"] for c in window])
                if spread <= SPREAD_MAX:
                    (count, worst, total), rest = best(i + size)
                    option = ((count + 1, min(worst, -spread), total - spread), [window, *rest])
                    if option[0] > result[0]:
                        result = option
        memo[i] = result
        return result

    return best(0)[1]


def packs(cells: list[dict[str, Any]], series: int, parallel: int = 1) -> dict[str, Any]:
    """As many packs as the cells allow (series: only those within 10 % spread). `cells`: dicts with
    `label`, `mah` and optional `ir` (mΩ). Each pack: its cells (or parallel
    groups), the capacity spread and whether it is fine / acceptable / poor."""
    if series < 1 or parallel < 1:
        raise ValueError("Pakiet: co najmniej 1S1P")
    left = [c for c in cells if c.get("mah")]
    out = []
    if parallel == 1:
        for group in sorted(_series_packs(left, series), key=lambda g: -min(c["mah"] for c in g)):
            spread = _spread([c["mah"] for c in group])
            pack = {"cells": [c["label"] for c in group], "mah": round(min(c["mah"] for c in group)),
                    "spread_pct": round(spread * 100, 1),
                    "fit": "fine" if spread <= SPREAD_OK else "acceptable"}
            irs = [c["ir"] for c in group if c.get("ir") is not None]
            if len(irs) == len(group):
                pack["ir_spread_mohm"] = round(max(irs) - min(irs))
            out.append(pack)
            names = {id(c) for c in group}
            left = [c for c in left if id(c) not in names]
        return {"series": series, "parallel": parallel, "packs": out, "left": [c["label"] for c in left]}
    while True:
        groups = _parallel_groups(left, series, parallel)
        if not groups:
            break
        sums = [sum(c["mah"] for c in g) for g in groups]
        spread = _spread(sums)
        if spread > SPREAD_MAX:
            break  # the cells left do not make a pack worth building
        used = [c for g in groups for c in g]
        pack = {"groups": [[c["label"] for c in g] for g in groups], "mah": round(min(sums)),
                "spread_pct": round(spread * 100, 1), "fit": "fine" if spread <= SPREAD_OK else "acceptable"}
        irs = [c["ir"] for c in used if c.get("ir") is not None]
        if len(irs) == len(used):
            pack["ir_spread_mohm"] = round(max(irs) - min(irs))
        out.append(pack)
        names = {id(c) for c in used}
        left = [c for c in left if id(c) not in names]
    return {"series": series, "parallel": parallel, "packs": out, "left": [c["label"] for c in left]}

