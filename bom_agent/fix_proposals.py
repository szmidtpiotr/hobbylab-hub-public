"""Card fixes proposed by external agents (P9.5, ADR-049), read as "was -> will be" rows.

An external agent's `propose_part_fix` stores an ordinary assistant question (source `ext:<key id>`,
action kind `card_fix`). Nothing here stores anything: this module only READS those open questions
and works out, for each, what the card says now and what it would say after "Zrób". The answer,
the History batch and "Cofnij" are the questions' own (`questions.answer` / `questions.undo`), so
the hub2 card, the chat review and the old UI all go through one mechanism."""

from __future__ import annotations

import re
import sqlite3
from typing import Any
from urllib.parse import urlsplit

from . import questions as qs

SOURCE_PREFIX = "Źródło: "
NOTE_PREFIX = "Uwaga agenta: "
_AT_END = re.compile(r"(https?://\S+)\s*$")
DETAIL_MAX = 200
DETAIL_HARD = 1000


def is_fix(q: dict[str, Any]) -> bool:
    """An OPEN or answered question that is an external agent's card fix."""
    action = q.get("action") or {}
    return str(q.get("source") or "").startswith("ext:") and action.get("kind") == "card_fix"


def domain_of(url: str) -> str:
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def source_of(q: dict[str, Any]) -> dict[str, str] | None:
    """The source address: the full one stored with the proposal, else the cut copies (older rows)."""
    action = q.get("action") or {}
    lines = [str(x) for x in action.get("lines") or []]
    tail = _AT_END.search(str(q.get("text") or ""))
    found = [action.get("source_url"),
             next((x[len(SOURCE_PREFIX):] for x in lines if x.startswith(SOURCE_PREFIX)), None),
             tail.group(1) if tail else None]
    urls = sorted((str(u) for u in found if u and re.match(r"^https?://[^\s/?#]+", str(u))), key=len, reverse=True)
    return {"url": urls[0], "domain": domain_of(urls[0])} if urls else None


async def _categories(deps: qs.Deps) -> dict[int, str]:
    from .chat_actions import category_label
    from .store import StoreError

    try:
        return {c.id: category_label(c) for c in await deps.store.list_categories()}
    except StoreError:
        return {}


def _row(field: str, label: str, before: str, after: str, kind: str, **extra: Any) -> dict[str, Any]:
    return {"field": field, "label": label, "before": before, "after": after, "kind": kind, **extra}


async def rows_for(deps: qs.Deps, q: dict[str, Any], part: Any, cats: dict[int, str], lang: str) -> list[dict[str, Any]]:
    """What changes, one row per field. `kind` is "change" (a card field: before -> after) or "add"
    (a datasheet link, a shop, substitutes: shown as additions, `before` is empty)."""
    from .chat_actions import EDIT_FIELDS
    from .warsztat import PARAMS_NAME

    params = dict((q["action"] or {}).get("params") or {})
    current = {
        "name": part.name, "what": part.description, "mpn": part.mpn, "manufacturer": part.manufacturer,
        "package": part.package, "mount": part.mount,
        "category": part.category.label if part.category else "",
        "params": next(((p.text or p.value) for p in part.params if p.name == PARAMS_NAME), ""),
    }
    out: list[dict[str, Any]] = []
    for key, (label_pl, label_en, _limit, _multi) in EDIT_FIELDS.items():
        if key not in params:
            continue
        after = cats.get(params[key], str(params[key])) if key == "category" else str(params[key])
        out.append(_row(key, label_en if lang == "en" else label_pl, str(current[key] or ""), after, "change"))
    pick = (lambda pl, en: en if lang == "en" else pl)
    if params.get("datasheet_url"):
        out.append(_row("datasheet_url", pick("Karta katalogowa", "Datasheet"), "", str(params["datasheet_url"]), "add",
                        url=str(params["datasheet_url"])))
    for shop in params.get("shops") or []:
        text = str(shop.get("shop") or "") + (f" ({shop['sku']})" if shop.get("sku") else "")
        out.append(_row("shops", pick("Sklep", "Shop"), "", text, "add", url=str(shop.get("url") or "")))
    if params.get("substitutes"):
        out.append(_row("substitutes", pick("Zamienniki", "Substitutes"), "", "; ".join(map(str, params["substitutes"])), "add"))
    return out


def _agent(deps: qs.Deps, q: dict[str, Any]) -> dict[str, Any]:
    origin = qs.origin_of(deps, q) or {"name": "agent zewnętrzny", "prefix": ""}
    return {"key": int(str(q["source"])[4:]) if str(q["source"])[4:].isdigit() else 0,
            "name": origin["name"], "prefix": origin["prefix"]}


def open_fixes(deps: qs.Deps, part_id: int | None = None) -> list[dict[str, Any]]:
    """Open external card fixes, oldest first (the stable order of the review)."""
    try:
        rows = deps.book.rows("open", limit=DETAIL_HARD)
    except sqlite3.Error:
        return []
    return [q for q in rows if is_fix(q) and (part_id is None or q["part_id"] == part_id)]


def _note(q: dict[str, Any]) -> str:
    return next((str(x)[len(NOTE_PREFIX):] for x in (q["action"] or {}).get("lines") or []
                 if str(x).startswith(NOTE_PREFIX)), "")


async def item(deps: qs.Deps, q: dict[str, Any], parts: dict[int, Any], cats: dict[int, str], lang: str) -> dict[str, Any]:
    part = parts.get(q["part_id"])
    pid = q["part_id"]
    return {
        "id": q["id"], "created_at": q["created_at"], "agent": _agent(deps, q),
        "part": {"id": pid, "code": f"#{pid}", "href": f"#/part/{pid}", "gone": part is None,
                 "name": part.name if part is not None else "", "labels": list(part.labels) if part is not None else []},
        "source": source_of(q), "note": _note(q),
        "rows": await rows_for(deps, q, part, cats, lang) if part is not None else [],
        "answers": list(q["answers"]),
    }


async def _load_parts(deps: qs.Deps, ids: list[int]) -> dict[int, Any]:
    from .store import StoreError

    parts: dict[int, Any] = {}
    for pid in dict.fromkeys(ids):
        try:
            parts[pid] = await deps.store.get_part(int(pid), full=True)
        except StoreError:
            continue
    return parts


async def for_part(deps: qs.Deps, part_id: int, lang: str = "pl") -> dict[str, Any]:
    qsx = open_fixes(deps, part_id)
    parts = await _load_parts(deps, [part_id]) if qsx else {}
    cats = await _categories(deps) if qsx else {}
    return {"part": part_id, "proposals": [await item(deps, q, parts, cats, lang) for q in qsx]}


async def overview(deps: qs.Deps, lang: str = "pl", *, detail: bool = True, limit: int = DETAIL_MAX) -> dict[str, Any]:
    """`agents` (a count per key), `part_ids` (every part with an open fix) and, with `detail`, the
    proposals with their rows, oldest first (at most `limit`)."""
    qsx = open_fixes(deps)
    agents: dict[int, dict[str, Any]] = {}
    for q in qsx:
        who = _agent(deps, q)
        agents.setdefault(who["key"], {**who, "count": 0})["count"] += 1
    out: dict[str, Any] = {
        "total": len(qsx), "agents": list(agents.values()),
        "part_ids": sorted({q["part_id"] for q in qsx if q["part_id"]}),
        "ids": [q["id"] for q in qsx],
    }
    if detail:
        shown = qsx[:limit]
        parts = await _load_parts(deps, [q["part_id"] for q in shown])
        cats = await _categories(deps) if shown else {}
        out["proposals"] = [await item(deps, q, parts, cats, lang) for q in shown]
    return out
