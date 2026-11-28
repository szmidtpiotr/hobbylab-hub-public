"""Module descriptions — pins, row pitch, KiCad symbol and footprint (ADR-034).

A description is its own record; parts only point at it, so an Arduino Nano
from Botland and a clone from Allegro share one description, checked once.
The fields follow ADR-034 point 2; `hlbb` reads them 1:1 as its `ModuleDef`
(`pins`, `width` = `row_pitch`, `kicad_symbol`, `kicad_footprint`).

This module checks what comes in (from the app, the agent or the KiCad
resolver) and says which parts a description is meant for; storing is the
store's job (`SqliteStore.save_module_def`).
"""

from __future__ import annotations

import re
from typing import Any

from .store.errors import StoreRefused

STATUSES = ("draft", "verified")
SOURCE_KINDS = ("kicad:", "datasheet:", "measured:", "manual")
MAX_PINS = 400
TEXT_FIELDS = ("name", "kicad_symbol", "kicad_footprint", "source", "verified_by", "notes")
# Categories whose parts have pins worth describing (ADR-034 pt 10: modules and ICs).
_CATEGORY_WORDS = ("modul", "module", "uklady scalone", "integrated circuit", "mikrokontroler")


def _fold(text: str) -> str:
    from unicodedata import combining, normalize

    text = (text or "").casefold().replace("ł", "l")
    return "".join(ch for ch in normalize("NFKD", text) if not combining(ch))


def wants_pins(category_path: str, mount: str = "") -> bool:
    """Is this the kind of part that gets a pin description (modules, ICs)?"""
    folded = _fold(category_path)
    return mount == "MODULE" or any(word in folded for word in _CATEGORY_WORDS)


def clean(fields: dict[str, Any], *, partial: bool = False) -> dict[str, Any]:
    """Fields for the `module_def` table, checked. `partial` = an update: only
    the fields given. Raises `StoreRefused` with a reason a person can act on."""
    unknown = set(fields) - {*TEXT_FIELDS, "pins", "row_pitch", "status", "verified_at"}
    if unknown:
        raise StoreRefused(f"Nieznane pola opisu modułu: {', '.join(sorted(unknown))}")
    out: dict[str, Any] = {}
    for key in TEXT_FIELDS:
        if key in fields:
            out[key] = str(fields[key] if fields[key] is not None else "").strip()
    if "name" in out and not out["name"]:
        raise StoreRefused("Opis modułu musi mieć nazwę")
    if not partial and not out.get("name"):
        raise StoreRefused("Opis modułu musi mieć nazwę")
    if "pins" in fields:
        pins = fields["pins"]
        if not isinstance(pins, list) or not all(isinstance(p, str) for p in pins):
            raise StoreRefused("pins: lista nazw pinów (tekst), w kolejności numeracji")
        if len(pins) > MAX_PINS:
            raise StoreRefused(f"pins: najwyżej {MAX_PINS} pinów")
        import json

        out["pins_json"] = json.dumps([p.strip() for p in pins], ensure_ascii=False)
    if "row_pitch" in fields:
        pitch = fields["row_pitch"]
        if pitch in (None, ""):
            out["row_pitch"] = None
        else:
            try:
                pitch = int(pitch)
            except (TypeError, ValueError) as exc:
                raise StoreRefused("row_pitch: liczba dziurek (2,54 mm) albo null") from exc
            if not 1 <= pitch <= 40:
                raise StoreRefused("row_pitch: od 1 do 40 dziurek albo null")
            out["row_pitch"] = pitch
    if "source" in out and out["source"] and not out["source"].startswith(SOURCE_KINDS):
        raise StoreRefused("source: kicad:<lib>:<symbol>, datasheet:<adres>, measured:<zdjęcie> albo manual")
    if "status" in fields:
        if fields["status"] not in STATUSES:
            raise StoreRefused("status: draft albo verified")
        out["status"] = fields["status"]
    if "verified_at" in fields:
        out["verified_at"] = fields["verified_at"] or None
    if "kicad_symbol" in out and out["kicad_symbol"] and not re.fullmatch(r"[^:\s]+:[^:]+", out["kicad_symbol"]):
        raise StoreRefused("kicad_symbol: <biblioteka>:<symbol>, np. MCU_Module:Arduino_Nano_v3.x")
    if "kicad_footprint" in out and out["kicad_footprint"] and not re.fullmatch(r"[^:\s]+:[^:]+", out["kicad_footprint"]):
        raise StoreRefused("kicad_footprint: <biblioteka>:<obudowa>, np. Module:Arduino_Nano")
    return out


def public(definition: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the API and `hlbb` get: the ADR-034 fields plus `id` and `parts`."""
    if definition is None:
        return None
    keys = ("id", "name", "pins", "row_pitch", "kicad_symbol", "kicad_footprint", "source",
            "status", "verified_by", "verified_at", "notes", "version", "parts",
            "created_at", "updated_at")
    return {k: definition.get(k) for k in keys}


def as_text(definition: dict[str, Any], part_id: int | None = None) -> str:
    """The description for an agent: pins numbered, two columns like the module."""
    d = definition
    head = f"Opis modułu nr {d['id']} — {d['name']} (wersja {d['version']}, "
    head += "SPRAWDZONY" if d["status"] == "verified" else "NIEZWERYFIKOWANY (draft)"
    head += f", źródło {d['source'] or '—'})"
    pitch = (
        f"rozstaw rzędów {d['row_pitch']} dziurek ({d['row_pitch'] * 2.54:.2f} mm)"
        if d["row_pitch"]
        else "nie na płytkę stykową (rozstaw nieznany albo nie pasuje)"
    )
    lines = [head, pitch]
    if d["kicad_symbol"] or d["kicad_footprint"]:
        lines.append(f"KiCad: {d['kicad_symbol'] or '—'} / {d['kicad_footprint'] or '—'}")
    pins = d["pins"]
    half = (len(pins) + 1) // 2
    for i in range(half):
        left = f"{i + 1:>3} {pins[i]}"
        j = len(pins) - 1 - i
        right = f"{pins[j]} {j + 1}" if j >= half else ""
        lines.append(f"  {left:<22}{right}")
    others = [p for p in d.get("parts") or [] if p != part_id]
    if others:
        lines.append("Ten sam opis mają części: " + ", ".join(f"#{p}" for p in others))
    if d["notes"]:
        lines.append(f"Uwagi: {d['notes']}")
    return "\n".join(lines)
