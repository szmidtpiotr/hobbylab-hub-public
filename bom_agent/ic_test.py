"""The result of a DIP IC test, saved with the part (stage 8C, P8.7).

It lives in the existing `measurement` table (kind `ic_test`, source
`ic-tester`), so it is undoable, belongs to a part or to one of its units and
needs no new table. The structured part sits in `params_json` as ONE dict
(`key: "ic_test"`); `note` carries the same as a readable line. A row of this
kind is never shown among the part's tester parameters (the store leaves it out
there).
"""

from __future__ import annotations

import json
from typing import Any

KIND = "ic_test"
SOURCE = "ic-tester"
VERDICTS = ("good", "bad", "unknown")
VERDICT_PL = {"good": "sprawny", "bad": "uszkodzony", "unknown": "nie rozstrzygnięto"}


def params(
    verdict: str, chip: str, *, tested_with: str = "test", summary: str = "",
    run: int | None = None, seconds: float | None = None,
) -> list[dict[str, Any]]:
    """The `params_json` of one saved test."""
    return [{
        "key": "ic_test", "name": "Test układu", "display": f"{chip} — {VERDICT_PL[verdict]}",
        "verdict": verdict, "chip": chip, "with": tested_with, "summary": summary,
        "run": run, "seconds": seconds,
    }]


def note_line(verdict: str, chip: str) -> str:
    return f"Test układu: {chip or 'nie rozpoznano'} — {VERDICT_PL[verdict]}"


def decode(row: Any, unit_label: str = "") -> dict[str, Any]:
    """A `measurement` row of kind `ic_test` → the dict the API and the card show."""
    data = next(iter(json.loads(row["params_json"] or "[]")), {}) or {}
    return {
        "id": row["id"], "part_id": row["part_id"], "unit_id": row["unit_id"], "unit": unit_label or "",
        "taken_at": row["taken_at"], "verdict": data.get("verdict", "unknown"),
        "chip": data.get("chip", ""), "with": data.get("with", "test"),
        "summary": data.get("summary", ""), "run": data.get("run"), "seconds": data.get("seconds"),
    }


def view(tests: list[dict[str, Any]], older: int = 5) -> dict[str, Any]:
    """Newest first in, `{latest, history, count}` out (`history` = the older ones, at most `older`)."""
    return {"latest": tests[0] if tests else None, "history": tests[1:1 + older], "count": len(tests)}


def line(tests: list[dict[str, Any]]) -> str:
    """One line for the assistant (`part_details`): the latest test and how many older ones there are."""
    if not tests:
        return ""
    t = tests[0]
    where = f", sztuka {t['unit']}" if t["unit"] else ""
    what = f"jako {t['chip']}" if t["chip"] else "bez rozpoznanego typu"
    when = f", {str(t['taken_at'])[:10]}" if t["taken_at"] else ""
    older = f" (+{len(tests) - 1} starszych)" if len(tests) > 1 else ""
    return f"Test układu (tester DIP): {VERDICT_PL[t['verdict']]} — {what}{where}{when}{older}"
