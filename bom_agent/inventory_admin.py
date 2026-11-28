"""Inventory settings (mock-up 28): categories, box level names, thresholds.

Every change goes through the store, so it lands in the history and "Undo"
takes it back — merging two categories moves parts, which must never be a
one-way street. This module checks what the store cannot know by itself
(names, loops in the category tree) and fills in defaults.
"""

from __future__ import annotations

from typing import Any

from .store import Category, Store

# What the inventory reads like before anyone changes it: the box scheme the
# workshop has used from the start (ADR-022) and the ADR-007 buckets.
DEFAULT_BOX_LEVELS = ["Karton", "Kuweta", "Przegroda"]
DEFAULT_APPROX = {"few": 10, "lots": 100, "low": 8}

MAX_NAME = 80


class AdminError(ValueError):
    """The change is impossible or ambiguous — the reason is in the message."""


async def settings(store: Store) -> dict[str, Any]:
    reader = getattr(store, "hub_settings", None)  # test doubles may lack it
    saved = await reader() if reader else {}
    levels = saved.get("box_levels")
    approx = saved.get("approx")
    codes = saved.get("box_codes")
    return {
        # What the letters of the box codes mean ("M" = small box 3x5…),
        # shown as a legend on the boxes screen (ADR-038 pt 12).
        "box_codes": codes if isinstance(codes, list) else [],
        "box_levels": list(levels) if isinstance(levels, list) and len(levels) == 3
        else list(DEFAULT_BOX_LEVELS),
        "approx": {**DEFAULT_APPROX, **approx} if isinstance(approx, dict)
        else dict(DEFAULT_APPROX),
    }


def _name(text: Any) -> str:
    name = str(text or "").strip()
    if not name:
        raise AdminError("Nazwa nie może być pusta.")
    if len(name) > MAX_NAME:
        raise AdminError(f"Nazwa jest za długa (najwyżej {MAX_NAME} znaków).")
    return name


async def set_box_levels(store: Store, levels: Any) -> list[str]:
    if not isinstance(levels, list) or len(levels) != 3:
        raise AdminError("Podaj trzy nazwy poziomów pudełek.")
    clean = [_name(level) for level in levels]
    if any(" " in level for level in clean):
        # The box code is the last word of the name ("Kuweta A1" → A1); a
        # level name with a space would break that.
        raise AdminError("Nazwa poziomu to jedno słowo (kod pudełka idzie po spacji).")
    await store.set_hub_setting("box_levels", clean)
    return clean


async def set_box_codes(store: Store, codes: Any) -> list[dict[str, Any]]:
    """`[{"code": "M", "text": "małe pudełko 3×5"}, …]` — the legend of box codes.

    `"bags": true` marks a letter as a collecting container for bags (ADR-043):
    a part put in it is found by the `#` on its bag label, not by a compartment.
    """
    if not isinstance(codes, list) or len(codes) > 30:
        raise AdminError("Lista oznaczeń pudełek: najwyżej 30 pozycji.")
    clean = []
    for item in codes:
        code = str((item or {}).get("code") or "").strip().upper()
        text = str((item or {}).get("text") or "").strip()
        if not code and not text:
            continue
        if not (1 <= len(code) <= 3) or not code.isalpha():
            raise AdminError(f"Oznaczenie {code!r}: od 1 do 3 liter.")
        entry: dict[str, Any] = {"code": code, "text": _name(text)}
        if (item or {}).get("bags"):
            entry["bags"] = True
        clean.append(entry)
    await store.set_hub_setting("box_codes", clean)
    return clean


async def set_approx(store: Store, values: Any) -> dict[str, int]:
    if not isinstance(values, dict):
        raise AdminError("Progi ilości: few, lots, low.")
    current = (await settings(store))["approx"]
    try:
        merged = {k: int(values.get(k, current[k])) for k in DEFAULT_APPROX}
    except (TypeError, ValueError) as exc:
        raise AdminError("Progi ilości muszą być liczbami całkowitymi.") from exc
    if not 1 <= merged["few"] < merged["lots"] <= 100000:
        raise AdminError("Próg „mało” musi być mniejszy niż próg „dużo”.")
    if not 0 <= merged["low"] <= merged["lots"]:
        raise AdminError("Próg „kończy się” od 0 do progu „dużo”.")
    await store.set_hub_setting("approx", merged)
    return merged


# --- categories -------------------------------------------------------------------


def _by_id(categories: list[Category]) -> dict[int, Category]:
    return {c.id: c for c in categories if c.id is not None}


def _sibling_taken(
    categories: list[Category], parent_id: int | None, name: str, skip: int | None
) -> bool:
    return any(
        c.id != skip and c.parent_id == parent_id and c.name.casefold() == name.casefold()
        for c in categories
    )


async def create_category(store: Store, name: Any, parent_id: int | None) -> Category:
    name = _name(name)
    categories = await store.list_categories()
    if parent_id is not None and parent_id not in _by_id(categories):
        raise AdminError("Nie ma takiej kategorii nadrzędnej.")
    if _sibling_taken(categories, parent_id, name, None):
        raise AdminError(f"Obok jest już kategoria „{name}”.")
    return await store.create_category(name, parent_id)


async def rename_category(store: Store, category_id: int, name: Any) -> None:
    name = _name(name)
    categories = await store.list_categories()
    found = _by_id(categories).get(category_id)
    if found is None:
        raise AdminError("Nie ma takiej kategorii.")
    if _sibling_taken(categories, found.parent_id, name, category_id):
        raise AdminError(f"Obok jest już kategoria „{name}”.")
    await store.rename_category(category_id, name)


async def move_category(store: Store, category_id: int, parent_id: int | None) -> None:
    categories = await store.list_categories()
    by_id = _by_id(categories)
    found = by_id.get(category_id)
    if found is None:
        raise AdminError("Nie ma takiej kategorii.")
    step = parent_id
    while step is not None:
        if step == category_id:
            raise AdminError("Kategorii nie da się włożyć do niej samej ani do jej podkategorii.")
        parent = by_id.get(step)
        if parent is None:
            raise AdminError("Nie ma takiej kategorii nadrzędnej.")
        step = parent.parent_id
    if _sibling_taken(categories, parent_id, found.name, category_id):
        raise AdminError(f"Tam jest już kategoria „{found.name}” — scal je zamiast przenosić.")
    await store.move_category(category_id, parent_id)


async def merge_categories(store: Store, source_id: int, target_id: int) -> int:
    categories = await store.list_categories()
    by_id = _by_id(categories)
    if source_id not in by_id or target_id not in by_id:
        raise AdminError("Nie ma takiej kategorii.")
    if source_id == target_id:
        raise AdminError("Kategorii nie da się scalić z nią samą.")
    step: int | None = target_id
    while step is not None:
        if step == source_id:
            raise AdminError("Nie da się scalić kategorii z jej własną podkategorią.")
        step = by_id[step].parent_id
    return await store.merge_categories(source_id, target_id)
