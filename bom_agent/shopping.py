"""One shopping list from many projects (P8.9b, docs/lista-zakupow-hub2.md).

Reuses `projects.evaluate` for each project's lines (that is where stock and the
"which part is meant" matching already live) and merges them: the same part
across projects is summed, and stock — which is shared — is subtracted once:
`to_buy = max(0, sum(needed) - free_stock)`. Nothing here talks to a shop: it
only builds text for the clipboard or a downloaded file.
"""

from __future__ import annotations

import csv
import io
import math
from typing import Any

from .projects import _fold, evaluate
from .store.types import Part

ACTIVE_STATES = ("idea", "building")


def _shop_numbers(part: Part | None) -> dict[str, str]:
    """TME symbol and LCSC C-number from the part's shop entries (offers)."""
    found = {"tme": "", "lcsc": ""}
    if part is None:
        return found
    for offer in part.offers:
        name = _fold(offer.supplier)
        number = (offer.part_number or "").strip()
        if not number:
            continue
        for shop in found:
            if shop in name and not found[shop]:
                found[shop] = number
    return found


def _qty(value: float) -> int:
    return max(1, math.ceil(value - 1e-9))


async def build(board: Any, store: Any, selected: list[int] | None = None) -> dict[str, Any]:
    parts = await store.list_parts()
    by_id = {p.id: p for p in parts}
    evaluated = []
    for project in board.list():
        if project["state"] not in ACTIVE_STATES:
            continue
        evaluated.append(evaluate(board.get(project["id"]), parts))

    # Per project: does it have anything missing on its own? (the default selection)
    groups: dict[Any, dict[str, Any]] = {}
    project_info = []
    for full in evaluated:
        own_missing = 0
        for line in full["items"]:
            info = line["availability"]
            if line["status"] in ("skip", "substitute"):
                continue
            if info["state"] != "have":
                own_missing += 1
            if selected is not None and full["id"] not in selected:
                continue
            matched = info["parts"]
            if line.get("part_id") is not None:
                key: Any = ("part", line["part_id"])
            elif len(matched) == 1 and info["state"] in ("have", "partly"):
                key = ("part", matched[0])
            else:
                key = ("name", _fold(line["wanted"]))
            group = groups.setdefault(
                key,
                {"wanted": line["wanted"], "part_id": key[1] if key[0] == "part" else None,
                 "needed": 0.0, "stock": 0.0, "covered": False, "projects": {}},
            )
            group["needed"] += float(line["qty"] or 1)
            has_stock = info["state"] in ("have", "partly")
            group["stock"] = max(group["stock"], float(info["have"]) if has_stock else 0.0)
            # "present, not counted" stock: it counts as covering the need
            if info["state"] == "have" and float(info["have"]) < float(line["qty"] or 1):
                group["covered"] = True
            entry = group["projects"].setdefault(full["id"], {"id": full["id"], "name": full["name"], "qty": 0.0})
            entry["qty"] += float(line["qty"] or 1)
        project_info.append({"id": full["id"], "name": full["name"], "missing_lines": own_missing})

    lines: list[dict[str, Any]] = []
    for group in groups.values():
        to_buy = 0.0 if group["covered"] else max(0.0, group["needed"] - group["stock"])
        if to_buy <= 0:
            continue
        pid = group["part_id"]
        part = None
        if pid is not None and pid in by_id:
            try:
                part = await store.get_part(pid)
            except Exception:  # noqa: BLE001 — a vanished part: no shop numbers
                part = None
        nums = _shop_numbers(part)
        shop = "tme" if nums["tme"] else "lcsc" if nums["lcsc"] else ""
        lines.append(
            {
                "wanted": part.name if part else group["wanted"],
                "part_id": pid,
                "needed": _qty(group["needed"]),
                "stock": group["stock"],
                "to_buy": _qty(to_buy),
                "tme": nums["tme"],
                "lcsc": nums["lcsc"],
                "shop": shop,
                "projects": [
                    {"id": p["id"], "name": p["name"], "qty": _qty(p["qty"])}
                    for p in group["projects"].values()
                ],
            }
        )
    lines.sort(key=lambda l: (l["shop"] == "", l["shop"], _fold(l["wanted"])))
    for p in project_info:
        p["selected"] = (
            p["id"] in selected if selected is not None else p["missing_lines"] > 0
        )
    return {"projects": project_info, "lines": lines, "exports": exports(lines)}


def exports(lines: list[dict[str, Any]]) -> dict[str, str]:
    """Texts for the clipboard / a file. Formats are in docs/lista-zakupow-hub2.md."""
    tme = [f"{l['tme']};{l['to_buy']}" for l in lines if l["shop"] == "tme"]
    lcsc_rows = io.StringIO()
    writer = csv.writer(lcsc_rows, lineterminator="\n")
    writer.writerow(["LCSC Part Number", "Quantity"])
    for l in lines:
        if l["shop"] == "lcsc":
            writer.writerow([l["lcsc"], l["to_buy"]])
    full = io.StringIO()
    writer = csv.writer(full, lineterminator="\n")
    writer.writerow(["Part", "Needed", "In stock", "To buy", "TME", "LCSC", "Shop", "Projects"])
    for l in lines:
        writer.writerow(
            [l["wanted"], l["needed"], f"{l['stock']:g}", l["to_buy"], l["tme"], l["lcsc"],
             l["shop"].upper(), "; ".join(f"{p['name']} x{p['qty']}" for p in l["projects"])]
        )
    text: list[str] = []
    for title, shop in (("TME", "tme"), ("LCSC", "lcsc")):
        chosen = [l for l in lines if l["shop"] == shop]
        if chosen:
            text.append(f"# {title}")
            text += [f"{l['to_buy']}x {l['wanted']} ({l[shop]})" for l in chosen]
            text.append("")
    loose = [l for l in lines if not l["shop"]]
    if loose:
        text.append("# bez numeru w sklepie")
        text += [f"{l['to_buy']}x {l['wanted']}" for l in loose]
    return {
        "tme": "\n".join(tme),
        "lcsc": lcsc_rows.getvalue().rstrip("\n"),
        "csv": full.getvalue(),
        "text": "\n".join(text).strip(),
    }
