"""Battery types, known cells and the verdict (stage 14.3, ADR-041).

A person without battery knowledge picks a unit and presses one button. What
they would otherwise have to know comes from here:

* the **type profile** (Li-ion, LiFePO4, NiMH, lead-acid) — per cell: the test
  cut-off, which rest voltage means "charged", "flat", "deeply discharged"
  and "not this type", the default test current (0.2C) and a temperature
  limit; a pack multiplies the voltages by its number of cells;
* the **known cells** with their factory capacity, for "state as % of new";
* the **verdict**: one sentence and a state (`good` / `weak` / `bad`) from the
  capacity (against the factory capacity, or against the best unit of the same
  part when the model is unknown) and the internal resistance.

Pure: no HTTP, no database. Thresholds are deliberately round — a workshop
verdict, not a lab certificate; the sentence says what it was compared with.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Profile:
    key: str
    cells: int  # default number of cells in series
    nominal_v: float  # per cell
    cutoff_v: float  # per cell, end of a capacity test
    charged_v: float  # per cell at rest: at least this = charged
    flat_v: float  # per cell at rest: at most this = flat (nothing to test)
    deep_v: float  # per cell at rest: below this = deeply discharged, do not test
    max_v: float  # per cell at rest: above this = not this type
    typical_mah: int  # when nothing better is known (default current only)
    temp_max_c: int  # stop when the load gets this hot
    # internal resistance per cell, mΩ: up to `ir_good` good, up to `ir_weak` weak
    ir_good: float
    ir_weak: float


PROFILES: dict[str, Profile] = {
    "liion": Profile("liion", 1, 3.6, 2.80, 4.10, 3.30, 2.50, 4.35, 2500, 60, 80, 150),
    "lifepo4": Profile("lifepo4", 1, 3.2, 2.50, 3.35, 3.00, 2.00, 3.70, 1500, 60, 50, 100),
    "nimh": Profile("nimh", 1, 1.2, 1.00, 1.35, 1.15, 0.90, 1.55, 2000, 50, 60, 150),
    "lead6": Profile("lead6", 3, 2.0, 1.75, 2.10, 1.95, 1.75, 2.35, 4500, 50, 15, 40),
    "lead12": Profile("lead12", 6, 2.0, 1.75, 2.10, 1.95, 1.75, 2.35, 7000, 50, 10, 25),
}

# Factory capacity of cells a hobbyist meets (datasheet minimum/typical, mAh).
KNOWN_CELLS: dict[str, dict[str, Any]] = {
    "samsung-30q": {"name": "Samsung INR18650-30Q", "type": "liion", "mah": 3000, "match": ("30q",)},
    "samsung-25r": {"name": "Samsung INR18650-25R", "type": "liion", "mah": 2500, "match": ("25r",)},
    "samsung-35e": {"name": "Samsung INR18650-35E", "type": "liion", "mah": 3400, "match": ("35e",)},
    "samsung-29e": {"name": "Samsung INR18650-29E", "type": "liion", "mah": 2750, "match": ("29e",)},
    "lg-mj1": {"name": "LG INR18650 MJ1", "type": "liion", "mah": 3500, "match": ("mj1",)},
    "lg-hg2": {"name": "LG INR18650 HG2", "type": "liion", "mah": 3000, "match": ("hg2",)},
    "lg-he4": {"name": "LG INR18650 HE4", "type": "liion", "mah": 2500, "match": ("he4",)},
    "panasonic-ncr18650b": {"name": "Panasonic NCR18650B", "type": "liion", "mah": 3350, "match": ("ncr18650b",)},
    "panasonic-ncr18650ga": {"name": "Panasonic NCR18650GA", "type": "liion", "mah": 3450, "match": ("ncr18650ga",)},
    "sony-vtc6": {"name": "Sony/Murata US18650VTC6", "type": "liion", "mah": 3000, "match": ("vtc6",)},
    "sony-vtc5a": {"name": "Sony/Murata US18650VTC5A", "type": "liion", "mah": 2500, "match": ("vtc5a",)},
    "molicel-p26a": {"name": "Molicel INR18650-P26A", "type": "liion", "mah": 2600, "match": ("p26a",)},
    "eneloop-aa": {"name": "Panasonic Eneloop AA", "type": "nimh", "mah": 1900, "match": ("eneloop",)},
    "eneloop-pro-aa": {"name": "Panasonic Eneloop Pro AA", "type": "nimh", "mah": 2450, "match": ("eneloop pro",)},
    "eneloop-aaa": {"name": "Panasonic Eneloop AAA", "type": "nimh", "mah": 750, "match": ("eneloop aaa",)},
}

# Capacity against the reference: at least `good` = good, at least `weak` = weak.
CAP_AGAINST_NEW = (0.80, 0.60)
CAP_AGAINST_BEST = (0.85, 0.70)
STATES = ("good", "weak", "bad")


def _fold(text: str) -> str:
    text = (text or "").lower().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def guess_type(category: str, name: str) -> str | None:
    """The profile from a part's category path and name; None = ask the person."""
    text = _fold(f"{category} {name}")
    if "lifepo" in text or "lfp" in text.split():
        return "lifepo4"
    if re.search(r"ni-?mh|eneloop|ni-?cd", text):
        return "nimh"
    # Whole words only: "zel" is inside "przelacznik", "olow" inside "nieizolowane".
    if re.search(r"\b(zelow\w*|olowiow\w*|kwasow\w*|agm|sla|vrla|lead[- ]acid)\b", text):
        return "lead6" if re.search(r"\b6 ?v\b", text) else "lead12"
    if re.search(r"li-?ion|18650|21700|14500|26650|li-?po|ogniw|akumulator li", text):
        return "liion"
    return None


# Things named after batteries that are not batteries: chargers, protection
# boards, modules with a battery socket, testers.
NOT_A_BATTERY = re.compile(r"modu|ladowark|charger|\bbms\b|przetwornic|tester|koszyk|holder|gniazd|tp4056|peltier")


def is_battery_part(category: str, name: str) -> bool:
    """A part that can have battery units: a known type, and not a charger,
    protection board or module (their names mention Li-ion too)."""
    return guess_type(category, name) is not None and not NOT_A_BATTERY.search(_fold(f"{category} {name}"))


def guess_cells(type_key: str, name: str) -> int:
    """Cells in series from a voltage in the name ("Ni-MH 2,4 V" → 2); the
    type's usual number when the name gives none."""
    p = PROFILES[type_key]
    found = re.search(r"(\d+(?:[.,]\d+)?)\s*v\b", _fold(name))
    if found:
        volts = float(found.group(1).replace(",", "."))
        n = round(volts / p.nominal_v)
        if n >= 1 and abs(volts - n * p.nominal_v) <= 0.25 * n * p.nominal_v:
            return n
    return p.cells


def guess_model(*texts: str) -> str | None:
    """A known cell from the part's name, MPN or the unit's note."""
    text = _fold(" ".join(t for t in texts if t))
    # Longer names first: "eneloop pro" before "eneloop".
    for key, cell in sorted(KNOWN_CELLS.items(), key=lambda kv: -max(len(m) for m in kv[1]["match"])):
        if any(m in text for m in cell["match"]):
            return key
    return None


def test_plan(type_key: str, cells: int | None = None, reference_mah: float | None = None) -> dict[str, Any]:
    """Current (0.2C, rounded to 0.05 A, 0.1–5 A) and cut-off for a capacity test."""
    p = PROFILES[type_key]
    n = cells or p.cells
    mah = reference_mah or p.typical_mah
    current = min(5.0, max(0.1, round(mah * 0.2 / 1000 / 0.05) * 0.05))
    return {
        "type": type_key, "cells": n, "current_a": round(current, 2), "cutoff_v": round(p.cutoff_v * n, 2),
        "reference_mah": mah, "temp_max_c": p.temp_max_c,
    }


def precheck(type_key: str, cells: int | None, rest_mv: int | None) -> list[dict[str, str]]:
    """What stands in the way of a test, in plain words. `block` = do not start,
    `warn` = can start, but the result will say less."""
    p = PROFILES[type_key]
    n = cells or p.cells
    if rest_mv is None:
        return [{"level": "block", "code": "no_reading"}]
    v = rest_mv / 1000 / n
    if rest_mv < 500:
        return [{"level": "block", "code": "no_contact"}]
    if v > p.max_v:
        return [{"level": "block", "code": "wrong_type"}]
    if v < p.deep_v * 0.6:
        # Far below anything this type rests at: another type, fewer cells, or dead.
        return [{"level": "block", "code": "wrong_type_low"}]
    if v < p.deep_v:
        return [{"level": "block", "code": "deep"}]
    if v <= p.flat_v:
        return [{"level": "block", "code": "flat"}]
    if v < p.charged_v:
        return [{"level": "warn", "code": "not_charged"}]
    return []


def _band(value: float, good: float, weak: float, higher_is_better: bool) -> str:
    if higher_is_better:
        return "good" if value >= good else "weak" if value >= weak else "bad"
    return "good" if value <= good else "weak" if value <= weak else "bad"


def verdict(
    type_key: str,
    *,
    cells: int | None = None,
    capacity_mah: float | None = None,
    nominal_mah: float | None = None,
    best_mah: float | None = None,
    ir_mohm: float | None = None,
    lead_mohm: float | None = None,
) -> dict[str, Any] | None:
    """State and the facts behind it; None when there is nothing to judge.
    The worse of capacity and resistance wins.

    The DL24 reads the voltage at its own terminals, so `ir_mohm` includes the
    leads and the holder. Only with `lead_mohm` (the leads' own resistance,
    measured once) is it compared with the type's limits; without it the
    resistance is shown, compared between units, and does not judge."""
    p = PROFILES[type_key]
    n = cells or p.cells
    parts: list[dict[str, Any]] = []
    if capacity_mah:
        if nominal_mah:
            share = capacity_mah / nominal_mah
            parts.append({"what": "capacity_new", "state": _band(share, *CAP_AGAINST_NEW, True),
                          "percent": round(share * 100)})
        elif best_mah and best_mah > 0:
            share = capacity_mah / best_mah
            parts.append({"what": "capacity_best", "state": _band(share, *CAP_AGAINST_BEST, True),
                          "percent": round(share * 100)})
    if ir_mohm is not None:
        if lead_mohm is None:
            parts.append({"what": "ir_raw", "state": None, "mohm": round(ir_mohm)})
        else:
            own = max(0.0, ir_mohm - lead_mohm)
            parts.append({"what": "ir", "state": _band(own / n, p.ir_good, p.ir_weak, False), "mohm": round(own)})
    judged = [x["state"] for x in parts if x["state"]]
    if not judged:
        return {"state": None, "parts": parts} if parts else None
    state = max(judged, key=STATES.index)
    return {"state": state, "parts": parts}


def verdict_text(v: dict[str, Any]) -> str:
    """One sentence for the unit card and the measurement note (Polish, as the
    notes are; the screen translates from `parts`)."""
    head = {"good": "Dobra", "weak": "Słaba", "bad": "Do wymiany", None: "Bez werdyktu"}[v["state"]]
    bits = []
    for x in v["parts"]:
        if x["what"] == "capacity_new":
            bits.append(f"pojemność {x['percent']}% nowego ogniwa")
        elif x["what"] == "capacity_best":
            bits.append(f"pojemność {x['percent']}% najlepszej sztuki tej części (model nieznany)")
        elif x["what"] == "ir":
            bits.append(f"opór wewnętrzny {x['mohm']} mΩ")
        elif x["what"] == "ir_raw":
            bits.append(f"opór {x['mohm']} mΩ razem z przewodami i koszykiem (do porównania sztuk)")
    return f"{head}: " + ", ".join(bits) + "."
