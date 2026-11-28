"""Assembly steps from `hlbb` inside a project (stage 12, ADR-033).

`hlbb` (repository HomeLab-breadboard) turns a circuit description into a
breadboard picture and `assembly.json` — the build as data, format
`hlbb-assembly` version 1. The hub only takes the file in when someone
uploads it (a button on the project card or the REST endpoint) and keeps the
progress in its own database, so the computer and the phone show the same
checked steps.

Rules (ADR-033):

* An assembly belongs to a project revision (ADR-032 pt 9); a project can
  have several, one per revision. Before the first checked step it may have
  none yet.
* A newer `hash` replaces the current revision's assembly. Checks of steps
  whose text did not change carry over; new steps start unchecked. Adding
  things on the breadboard is ordinary work, not a new revision.
* `ok=false` means the circuit failed hlbb's own check — such a file has no
  steps and is refused.
* The first checked step makes (or takes) the revision for the event
  "assembly" and moves the project from idea to building. Nothing marks it
  done automatically. (The web layer does that: it owns the GitHub tag.)
* The `parts` of the file are matched against the project's lines and the
  stock with the same matching the project list uses (`availability`); the
  person confirms which become project lines.

The format belongs to hlbb: a change is agreed in that repository, not here.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .projects import ProjectBoard, ProjectError, _fold, availability
from .reasoning import BomItem, _item_passive
from .store import Part

FORMAT = "hlbb-assembly"
VERSION = 1
# The order hlbb builds in: gather, modules, low parts, tall parts, jumpers,
# cables, final check.
GROUPS = ("zbierz", "moduly", "niskie", "wysokie", "przewody", "kable", "kontrola")
KINDS = ("resistor", "cap", "cap_e", "diode", "led", "dip", "header", "button", "module")
# Kinds whose value alone names the part ("330 Ω", "Arduino Nano", "BC547B");
# for the others the value is a colour or a label ("czerwona", "BOOT").
_VALUE_NAMES = {"resistor", "cap", "cap_e", "diode", "dip", "header", "module"}
MAX_STEPS = 2000


class AssemblyError(ProjectError):
    """The file or the request cannot be taken — the reason is in the message."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --- the file ------------------------------------------------------------------------


def parse_assembly(raw: bytes | str | dict[str, Any]) -> dict[str, Any]:
    """Check an `assembly.json` and return its normalised content
    (`hash`, `title`, `board`, `notes`, `parts`, `steps`)."""
    if isinstance(raw, dict):
        data = raw
    else:
        try:
            text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
            data = json.loads(text)
        except (UnicodeDecodeError, ValueError) as exc:
            raise AssemblyError(f"To nie jest poprawny plik JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AssemblyError("Plik montażu musi być obiektem JSON.")
    if data.get("format") != FORMAT:
        raise AssemblyError(
            f"To nie jest plik montażu z hlbb (format {data.get('format')!r}, "
            f"oczekiwany {FORMAT!r})."
        )
    if data.get("version") != VERSION:
        raise AssemblyError(
            f"Wersja formatu {data.get('version')!r} — hub zna tylko wersję {VERSION}."
        )
    if data.get("ok") is False:
        raise AssemblyError(
            "Układ nie przeszedł sprawdzenia w hlbb (ok=false), więc plik nie ma kroków. "
            "Popraw układ, wygeneruj montaż jeszcze raz i wgraj nowy plik."
        )
    steps_raw = data.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise AssemblyError("Plik montażu nie ma kroków (steps).")
    if len(steps_raw) > MAX_STEPS:
        raise AssemblyError(f"Za dużo kroków ({len(steps_raw)}), najwyżej {MAX_STEPS}.")
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    for n, step in enumerate(steps_raw, start=1):
        if not isinstance(step, dict):
            raise AssemblyError(f"Krok {n} nie jest obiektem.")
        text = str(step.get("text") or "").strip()
        title = str(step.get("title") or "").strip()
        if not text and not title:
            raise AssemblyError(f"Krok {n} nie ma ani tytułu, ani treści.")
        step_id = str(step.get("id") or f"s{n:02d}").strip()
        if step_id in seen:
            raise AssemblyError(f"Dwa kroki mają ten sam identyfikator {step_id!r}.")
        seen.add(step_id)
        group = str(step.get("group") or "").strip()
        steps.append(
            {
                "id": step_id,
                "n": int(step.get("n") or n),
                "group": group if group in GROUPS else "kontrola",
                "title": title,
                "text": text,
                "details": [str(d) for d in step.get("details") or [] if str(d).strip()],
                "hl": [str(h) for h in step.get("hl") or [] if str(h).strip()],
            }
        )
    parts: list[dict[str, Any]] = []
    for part in data.get("parts") or []:
        if not isinstance(part, dict) or not str(part.get("ref") or "").strip():
            continue
        bands = part.get("bands")
        parts.append(
            {
                "ref": str(part["ref"]).strip(),
                "kind": str(part.get("kind") or "").strip(),
                "kind_pl": str(part.get("kind_pl") or "").strip(),
                "value": str(part.get("value") or "").strip(),
                "bands": [str(b) for b in bands] if isinstance(bands, list) else None,
            }
        )
    digest = str(data.get("hash") or "").strip()
    if not digest:
        # An older hlbb without the field: the content decides.
        canon = json.dumps({"parts": parts, "steps": steps}, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()[:12]
    board = data.get("board")
    return {
        "hash": digest[:64],
        "title": str(data.get("title") or "").strip()[:300],
        "board": str(board).strip()[:200] if board else None,
        "notes": str(data.get("notes") or "").strip(),
        "parts": parts,
        "steps": steps,
    }


# --- parts of the file as project lines --------------------------------------------


def wanted_of(part: dict[str, Any]) -> str:
    """What a project line would say for this part: the value when it names
    the part ("330 Ω", "Arduino Nano"), otherwise the kind and the value
    ("dioda LED czerwona", "przycisk BOOT")."""
    value = part.get("value") or ""
    kind_pl = part.get("kind_pl") or part.get("kind") or ""
    if part.get("kind") in _VALUE_NAMES and value:
        return value
    if not value:
        return kind_pl or part.get("ref", "")
    if _fold(value).startswith(_fold(kind_pl)):
        return value
    return f"{kind_pl} {value}".strip()


def _same_thing(a: str, b: str) -> bool:
    """Two line texts mean the same part: equal after folding, or the same
    passive value ("330 Ω" and "330R")."""
    if _fold(a) == _fold(b):
        return True
    pa = _item_passive(BomItem(value=a, qty=1))
    pb = _item_passive(BomItem(value=b, qty=1))
    return bool(pa and pb and pa[0] == pb[0] and abs(pa[1] - pb[1]) <= 1e-6 * max(pa[1], pb[1]))


def _key(wanted: str) -> str:
    text = _fold(wanted).replace("ω", "ohm").replace("µ", "u").replace("μ", "u")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def part_lines(parts: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The file's parts merged into lines: `R1` and `R2` (both 330 Ω) are one
    line of two. `key` is stable for the same file."""
    lines: list[dict[str, Any]] = []
    for part in parts:
        wanted = wanted_of(part)
        line = next((ln for ln in lines if _same_thing(ln["wanted"], wanted)), None)
        if line is None:
            line = {
                "key": _key(wanted) or part["ref"].lower(),
                "wanted": wanted,
                "qty": 0,
                "refs": [],
                "kind": part.get("kind") or "",
            }
            while any(ln["key"] == line["key"] for ln in lines):
                line["key"] += "-x"
            lines.append(line)
        line["qty"] += 1
        line["refs"].append(part["ref"])
    return lines


def place(part: Part) -> dict[str, Any]:
    """Where a part is: name, number, bag numbers (P412), boxes."""
    boxes: list[str] = []
    for entry in part.stock:
        if entry.location is not None and entry.location.known:
            code = entry.location.code
            if code not in boxes:
                boxes.append(code)
    return {"id": part.id, "name": part.name, "labels": part.labels, "boxes": boxes}


def _covered(state: str) -> bool:
    return state == "have"


def proposal(
    project: dict[str, Any], assembly: dict[str, Any], stock: list[Part]
) -> list[dict[str, Any]]:
    """Each line of the file's parts with what the project and the stock say:
    `on_list` (the project line it already is), `state` (have / partly /
    maybe / missing), the parts that match and the status a new line would
    get (`to_buy` only when the stock does not cover it)."""
    by_id = {p.id: p for p in stock}
    out = []
    for line in part_lines(assembly["parts"]):
        item = next(
            (i for i in project.get("items", []) if _same_thing(i["wanted"], line["wanted"])),
            None,
        )
        info = availability(item or {"wanted": line["wanted"], "qty": line["qty"]}, stock)
        out.append(
            {
                **line,
                "on_list": item["id"] if item else None,
                "list_status": item["status"] if item else None,
                "state": info["state"],
                "have": info["have"],
                "places": [place(by_id[i]) for i in info["parts"] if i in by_id],
                "candidates": [place(by_id[i]) for i in info["candidates"] if i in by_id],
                "status": "" if _covered(info["state"]) or info["state"] == "maybe" else "to_buy",
            }
        )
    return out


def confirmed_items(
    lines: list[dict[str, Any]],
    keys: Iterable[str] | None,
    choices: dict[str, Any] | None,
    stock: list[Part],
) -> list[dict[str, Any]]:
    """Project lines for the confirmed proposal lines (`keys` None = all not
    on the list yet). `choices[key] = part_id` links the line to the part the
    person picked; its status is then worked out for that part."""
    wanted_keys = None if keys is None else set(keys)
    choices = choices or {}
    items = []
    for line in lines:
        if line["on_list"] is not None:
            continue
        if wanted_keys is not None and line["key"] not in wanted_keys:
            continue
        part_id = choices.get(line["key"])
        status = line["status"]
        if part_id not in (None, ""):
            part_id = int(part_id)
            info = availability(
                {"wanted": line["wanted"], "qty": line["qty"], "part_id": part_id}, stock
            )
            status = "" if _covered(info["state"]) else "to_buy"
        else:
            part_id = None
        items.append(
            {
                "wanted": line["wanted"],
                "qty": line["qty"],
                "part_id": part_id,
                "status": status,
                "notes": "Montaż: " + ", ".join(line["refs"]),
            }
        )
    return items


# --- the database --------------------------------------------------------------------


class AssemblyBoard:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.projects = ProjectBoard(path)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _row(row: sqlite3.Row, checks: list[sqlite3.Row]) -> dict[str, Any]:
        data = dict(row)
        data["parts"] = json.loads(data.pop("parts_json") or "[]")
        data["steps"] = json.loads(data.pop("steps_json") or "[]")
        data["checks"] = {
            c["step_id"]: {"checked_at": c["checked_at"], "by": c["by"]} for c in checks
        }
        return data

    def get(self, assembly_id: int) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM project_assembly WHERE id = ?", (assembly_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Nie ma montażu #{assembly_id}.")
            checks = conn.execute(
                "SELECT * FROM project_assembly_check WHERE assembly_id = ?", (assembly_id,)
            ).fetchall()
        return self._row(row, checks)

    def list(self, project_id: int) -> list[dict[str, Any]]:
        """Every assembly of the project, oldest first, without the steps."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT a.id, a.revision_id, a.hash, a.title, a.uploaded_at, a.started_at, "
                "json_array_length(a.steps_json) AS total, "
                "(SELECT COUNT(*) FROM project_assembly_check c WHERE c.assembly_id = a.id) AS done, "
                "r.letter FROM project_assembly a "
                "LEFT JOIN project_revision r ON r.id = a.revision_id "
                "WHERE a.project_id = ? ORDER BY a.id",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def current(self, project_id: int) -> dict[str, Any] | None:
        """The assembly of the current revision — or the one not tied to any
        revision yet (uploaded, nothing checked)."""
        self.projects.get(project_id)
        revision = self.projects.current_revision(project_id)
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM project_assembly WHERE project_id = ? "
                "AND (revision_id IS ? OR revision_id IS NULL) ORDER BY id DESC LIMIT 1",
                (project_id, revision["id"] if revision else None),
            ).fetchone()
        return self.get(row["id"]) if row else None

    def upload(
        self, project_id: int, data: dict[str, Any], *, file_id: int | None = None
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Take a parsed file in; `(assembly, what happened)`. Same hash as the
        current assembly = nothing changes; another hash replaces it and
        carries the checks of unchanged steps; no current assembly = a new one
        for the current revision."""
        existing = self.current(project_id)
        steps_json = json.dumps(data["steps"], ensure_ascii=False)
        parts_json = json.dumps(data["parts"], ensure_ascii=False)
        if existing is not None and existing["hash"] == data["hash"]:
            return existing, {"same": True, "replaced": False, "carried": len(existing["checks"]),
                              "new_steps": 0, "dropped": 0}
        if existing is None:
            revision = self.projects.current_revision(project_id)
            with self._conn() as conn:
                cursor = conn.execute(
                    "INSERT INTO project_assembly (project_id, revision_id, hash, title, board, "
                    "notes, parts_json, steps_json, file_id, uploaded_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (project_id, revision["id"] if revision else None, data["hash"],
                     data["title"], data["board"], data["notes"], parts_json, steps_json,
                     file_id, _now()),
                )
            return self.get(cursor.lastrowid), {
                "same": False, "replaced": False, "carried": 0,
                "new_steps": len(data["steps"]), "dropped": 0,
            }
        # A newer version of the same build: checks follow the step's text.
        with self._conn() as conn:
            old = conn.execute(
                "SELECT * FROM project_assembly_check WHERE assembly_id = ? ORDER BY checked_at",
                (existing["id"],),
            ).fetchall()
        free: dict[str, list[str]] = {}
        for step in data["steps"]:
            free.setdefault(step["text"] or step["title"], []).append(step["id"])
        carried = []
        for check in old:
            ids = free.get(check["text"])
            if ids:
                carried.append((ids.pop(0), check))
        with self._conn() as conn:
            conn.execute(
                "UPDATE project_assembly SET hash = ?, title = ?, board = ?, notes = ?, "
                "parts_json = ?, steps_json = ?, file_id = COALESCE(?, file_id), "
                "uploaded_at = ? WHERE id = ?",
                (data["hash"], data["title"], data["board"], data["notes"], parts_json,
                 steps_json, file_id, _now(), existing["id"]),
            )
            conn.execute(
                "DELETE FROM project_assembly_check WHERE assembly_id = ?", (existing["id"],)
            )
            conn.executemany(
                "INSERT INTO project_assembly_check (assembly_id, step_id, text, checked_at, by) "
                "VALUES (?, ?, ?, ?, ?)",
                [(existing["id"], sid, c["text"], c["checked_at"], c["by"]) for sid, c in carried],
            )
        carried_ids = {sid for sid, _ in carried}
        return self.get(existing["id"]), {
            "same": False,
            "replaced": True,
            "carried": len(carried),
            "new_steps": sum(1 for s in data["steps"] if s["id"] not in carried_ids),
            "dropped": len(old) - len(carried),
        }

    def set_check(
        self, assembly_id: int, step_id: str, done: bool, by: str = "person"
    ) -> tuple[dict[str, Any], bool]:
        """Check or uncheck a step; `(assembly, first)` — `first` is true when
        this is the first step ever checked in this assembly (the build starts)."""
        assembly = self.get(assembly_id)
        step = next((s for s in assembly["steps"] if s["id"] == step_id), None)
        if step is None:
            raise KeyError(f"Montaż #{assembly_id} nie ma kroku {step_id!r}.")
        if by not in ("person", "agent"):
            raise AssemblyError("by: person albo agent.")
        first = False
        with self._conn() as conn:
            if done:
                conn.execute(
                    "INSERT OR IGNORE INTO project_assembly_check "
                    "(assembly_id, step_id, text, checked_at, by) VALUES (?, ?, ?, ?, ?)",
                    (assembly_id, step_id, step["text"] or step["title"], _now(), by),
                )
                if not assembly["started_at"]:
                    first = True
                    conn.execute(
                        "UPDATE project_assembly SET started_at = ? WHERE id = ?",
                        (_now(), assembly_id),
                    )
            else:
                conn.execute(
                    "DELETE FROM project_assembly_check WHERE assembly_id = ? AND step_id = ?",
                    (assembly_id, step_id),
                )
        return self.get(assembly_id), first

    def attach_revision(self, assembly_id: int, revision_id: int) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE project_assembly SET revision_id = ? WHERE id = ?",
                (revision_id, assembly_id),
            )

    def delete(self, assembly_id: int) -> dict[str, Any]:
        assembly = self.get(assembly_id)
        with self._conn() as conn:
            conn.execute("DELETE FROM project_assembly WHERE id = ?", (assembly_id,))
        return assembly


# --- what the screen gets ------------------------------------------------------------


def view(
    assembly: dict[str, Any], project: dict[str, Any], stock: list[Part]
) -> dict[str, Any]:
    """The assembly with progress, steps grouped in build order, and for
    each part where it lies and whether the stock has it (ADR-033 pt 9)."""
    lines = proposal(project, assembly, stock)
    by_ref: dict[str, dict[str, Any]] = {}
    for part in assembly["parts"]:
        line = next(ln for ln in lines if part["ref"] in ln["refs"])
        by_ref[part["ref"]] = {
            **part,
            "wanted": line["wanted"],
            "state": line["state"],
            "on_list": line["on_list"],
            "places": line["places"][:3],
        }
    checks = assembly["checks"]
    steps = []
    for step in assembly["steps"]:
        refs = [h[2:] for h in step["hl"] if h.startswith("p-") and h[2:] in by_ref]
        steps.append({**step, "done": step["id"] in checks, "refs": refs})
    order = {g: n for n, g in enumerate(GROUPS)}
    groups = []
    for group in sorted({s["group"] for s in steps}, key=lambda g: order.get(g, len(GROUPS))):
        groups.append({"group": group, "steps": [s["id"] for s in steps if s["group"] == group]})
    done = sum(1 for s in steps if s["done"])
    following = next((s["id"] for s in steps if not s["done"]), None)
    return {
        **{k: v for k, v in assembly.items() if k not in ("steps", "checks", "parts")},
        "steps": steps,
        "groups": groups,
        "parts": by_ref,
        "progress": {"done": done, "total": len(steps)},
        "next": following,
        "missing_lines": sum(1 for ln in lines if ln["on_list"] is None),
    }
