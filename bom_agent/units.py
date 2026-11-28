"""Units: single pieces under a part (ADR-041, stage 14.1).

A unit is one physical piece the person can tell apart — an 18650 cell with
"A5" written on it. Units are optional: a part without units works as before.

This module is pure: label rules, states, how a measurement reads. The
store keeps the rows (`store/sqlite.py`), the API and MCP tools call both.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

STATUSES = ("unknown", "good", "weak", "bad", "retired")

# A unit's number: one letter and a number ("A5", "S12"). "P…" is a bag
# number written on a bag, "#126" a part — neither may look like a unit.
LABEL_RE = re.compile(r"^([A-Z])(\d{1,6})$")
FORBIDDEN_LETTERS = {"P"}

DEFAULT_LETTERS = {"battery": "A", "other": "S"}
LETTERS_SETTING = "unit_letters"

# Words in a part's category path or name that make it a battery or a cell.
_BATTERY_WORDS = ("akumul", "bater", "batter", "ogniw", "18650", "li-ion", "lipo", "li-po", "nimh")

# What a measurement of a unit can be (stage 14.2+ adds more).
KINDS = ("capacity", "voltage", "resistance", "self_discharge", "charger", "powerbank", "cable", "ic_test", "other")

# Why a capacity test ended (stage 14.2). Only `cutoff` gives a capacity.
OUTCOMES = ("cutoff", "time_limit", "user_stop", "removed", "protection", "unknown", "source_off")


class UnitError(ValueError):
    """Bad input for a unit (label shape, state) — shown to the person."""


def normalize_label(label: str) -> str:
    """"a5" → "A5"; raises `UnitError` for anything that is not letter+number."""
    text = (label or "").strip().upper().replace(" ", "")
    found = LABEL_RE.match(text)
    if not found:
        raise UnitError(
            f"Numer sztuki to litera i liczba, np. A5 — nie „{label}”."
        )
    if found.group(1) in FORBIDDEN_LETTERS:
        raise UnitError("Litera P jest zajęta przez numery torebek (P412) — wybierz inną.")
    return f"{found.group(1)}{int(found.group(2))}"


def is_unit_label(text: str) -> bool:
    try:
        normalize_label(text)
    except UnitError:
        return False
    return True


def check_status(status: str) -> str:
    if status not in STATUSES:
        raise UnitError(f"Nieznany stan sztuki: {status} (dozwolone: {', '.join(STATUSES)})")
    return status


def letters(setting: Any) -> dict[str, str]:
    """The letters from the hub setting, with defaults for what is missing."""
    out = dict(DEFAULT_LETTERS)
    if isinstance(setting, dict):
        for key in out:
            value = str(setting.get(key) or "").strip().upper()
            if len(value) == 1 and value.isalpha() and value not in FORBIDDEN_LETTERS:
                out[key] = value
    return out


def _fold(text: str) -> str:
    text = text.lower().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def is_battery(category_path: str, name: str = "") -> bool:
    text = _fold(f"{category_path} {name}")
    return any(word in text for word in _BATTERY_WORDS)


def next_labels(letter: str, taken: list[str], count: int) -> list[str]:
    """`count` new numbers with `letter`, after the highest one taken."""
    highest = 0
    for label in taken:
        found = LABEL_RE.match(label.upper())
        if found and found.group(1) == letter:
            highest = max(highest, int(found.group(2)))
    return [f"{letter}{highest + i}" for i in range(1, count + 1)]


# The value a list row shows, per kind of measurement.
HEADLINE_KEY = {"resistance": "ir_mohm", "charger": "held_a", "powerbank": "energy_wh", "cable": "r_cable_mohm"}


def headline(measurement: dict[str, Any]) -> str:
    """The one value a list row shows for a measurement: the capacity of a
    finished test, else the first value. '' when the test gave no result."""
    params = measurement.get("params") or []
    if measurement.get("kind") == "capacity":
        if measurement.get("outcome") not in ("", "cutoff"):
            return ""
        cap = next((p for p in params if p.get("key") == "capacity_mah"), None)
        return str(cap.get("display") or "") if cap else ""
    key = HEADLINE_KEY.get(str(measurement.get("kind") or ""))
    main = next((p for p in params if key and p.get("key") == key), None)
    if main:
        return str(main.get("display") or "")
    return str(params[0].get("display") or "") if params else ""


def param(key: str, name: str, value: float | None, unit: str, digits: int = 0) -> dict[str, Any]:
    """One value of a unit measurement, in the shape `measurement.params_json` keeps."""
    if value is None:
        display = ""
    else:
        text = f"{value:.{digits}f}"
        if digits:
            text = text.replace(".", ",")
        display = f"{text} {unit}".strip()
    return {"key": key, "name": name, "value_num": value, "unit": unit, "display": display}
