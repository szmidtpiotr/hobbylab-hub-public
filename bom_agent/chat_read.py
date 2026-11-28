"""What the chat can read outside the stocked parts (stage 8A, piece 1).

The assistant's MCP tools know parts, projects and units. The hub holds more:
things waiting in the Add queue (P numbers), supplier orders with their lines,
boxes that are still empty, and the bench camera's photos (Z numbers). The
chat reads those through the tools here. They are chat-only: they are NOT
registered as MCP tools, they take their dependencies from `ReadDeps` (filled
from `ChatEngine.job_deps`), they never write, and every answer is plain text
with fixed caps (design: `docs/czat-zasieg-hub2.md`, section 3).

* `hub_lookup(query, page)` — what a code or some words mean in the hub.
* `boxes(query, only_empty)` — every box, empty ones too.
* `codes_note(text)` — the codes found in the person's message, one short line
  each, for the screen note of that turn (zero model calls).
* `link_for(...)` — the validated link behind `[[item:…]]`, `[[order:…]]`,
  `[[photo:…]]`.
* `digest_scope_note(...)` — the extra line `inventory_digest(scope)` gives for
  an empty place or a thing that waits in the Add queue.

Nothing from the live inventory is ever put into a tool description or the
system text: they are the cached prefix of every request.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .chat_actions import clean, part_label
from .locations import _fold, _is_box, _slot_order, match_location
from .store import Accuracy, StoreError

logger = logging.getLogger(__name__)

TEXT_CAP = 4000  # characters of one tool answer
ROWS_PER_KIND = 8  # rows per kind when words are searched
BOX_ROWS = 40
LINES_PAGE = 20  # order lines per page
NOTE_CAP = 700  # characters of the codes note
NOTE_CODES = 5
CUT_MARK = "\n…(cut, narrow the query)"
PROPOSAL_ROWS = 6  # waiting proposals listed for one queue thing

TOOL_NAMES = ("hub_lookup", "boxes", "show_photo")
MAX_IMAGES = 3  # images of one show_photo call (about 2000 tokens each)

CHECKED_ALL = (
    "parts (#id, bag P-numbers), units, Add queue (P numbers, item numbers, names), orders "
    "(name, shop, number), boxes and compartments (empty ones too), bench photos (Z…)"
)

TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "hub_lookup",
        "description": (
            "Find what a code or words mean in the hub outside the stocked parts: things waiting in "
            "the Add queue (P numbers), orders (own name, shop, order number), boxes and compartments "
            "(empty ones too), bench photos (Z…). Also says when a code is a stocked part. Use it "
            "before saying something does not exist."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string",
                          "description": "A code (#126, P412, item 842, Z14, a box or compartment code, an "
                                         "order number) or words. Empty: an overview."},
                "page": {"type": "integer", "minimum": 1,
                         "description": "Order lines come 20 per page; 2 gives the next 20."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "boxes",
        "description": (
            "Every box of the inventory, empty ones too: code, name, kind (compartments or not, project "
            "box and its project), how full. Filter by code letters or words."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Code letters (such as the first letters of a "
                                                           "code) or words of the name. Empty: all."},
                "only_empty": {"type": "boolean", "description": "Only boxes with nothing in them."},
            },
        },
    },
    {
        "name": "show_photo",
        "description": (
            "Show the photos of a queue thing (P412, item 842), an order line's own photo (line 10231) "
            "or a bench photo (Z345) as images, with a short text header. At most 3 images."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "what": {"type": "string",
                         "description": "P number or 'item N' of a queue thing, 'line N' of an order line, "
                                        "or a bench photo number 'Z…'."},
            },
            "required": ["what"],
        },
    },
)


def tool_defs() -> list[dict[str, Any]]:
    """Fresh copies, same text and order every time (the prompt cache)."""
    return json.loads(json.dumps(list(TOOLS)))


# --- dependencies ----------------------------------------------------------------------


@dataclass
class ReadDeps:
    """What reading needs. Every field but the store may be None: the answer then
    says which kind it could not check."""

    store: Any
    hub_db_path: Any = None
    queue: Any = None  # IntakeQueue
    proposals: Any = None  # ProposalStore
    # `add_slot_hints` of the Add screen: fills `slot_hint` / `place_alternatives` on proposal dicts.
    place_hints: Callable[[list[dict[str, Any]]], Awaitable[None]] | None = None
    camera_photos: Any = None  # PhotoStore, the hub's copy of the bench photos
    assistant: Any = None  # for "a recognition round is running"
    job_board: Callable[[], Any] | None = None  # the assistant's jobs: the state of a board analysis

    @classmethod
    def from_extra(cls, store: Any, hub_db_path: Any, extra: dict[str, Any] | None) -> ReadDeps:
        extra = extra or {}
        return cls(store=store, hub_db_path=hub_db_path, queue=extra.get("queue"),
                   proposals=extra.get("proposals"), place_hints=extra.get("place_hints"),
                   camera_photos=extra.get("camera_photos"), assistant=extra.get("assistant"),
                   job_board=extra.get("job_board"))


# --- small helpers -----------------------------------------------------------------------


def _d(value: Any, limit: int = 80) -> str:
    """Inventory text inside an answer: one line, clipped, no brackets (it cannot forge a link)."""
    return clean(str(value if value is not None else "").replace("[", "(").replace("]", ")"), limit)


def _t(lang: str, pl: str, en: str) -> str:
    return en if lang == "en" else pl


def _when(iso: Any, with_date: bool = False) -> str:
    """A stored UTC time in the hub's zone: "11:42" or "26.11 11:42"; "" when unreadable."""
    try:
        moment = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    from .assistant import local_zone

    return moment.astimezone(local_zone()).strftime("%d.%m %H:%M" if with_date else "%H:%M")


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - len(CUT_MARK)].rstrip() + CUT_MARK


def _present(entry: Any) -> bool:
    """Stock that is really there — an exact zero is used up."""
    return not (entry.accuracy is Accuracy.EXACT and not entry.amount)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


# --- the state of a thing in the queue (the Add screen's rule) -------------------------------

STATE_WORDS = {
    "waiting": ("czeka", "waiting; recognition not asked yet"),
    "asked": ("rozpoznanie zlecone", "recognition asked"),
    "processing": ("rozpoznawane", "being recognised"),
    "proposals": ("propozycje czekają", "proposals waiting for the person"),
    "done": ("dodane", "done, added to stock"),
    "rejected": ("odrzucone", "rejected"),
}


def item_state(item: Any, pending: int) -> str:
    """`waiting` / `asked` / `processing` / `proposals` / `done` / `rejected` — the rule of the
    Add screen: proposals waiting beat everything; a thing nobody asked recognition for waits."""
    if item.status == "committed":
        return "done"
    if item.status == "rejected":
        return "rejected"
    if pending > 0:
        return "proposals"
    if item.recognize_requested_at:
        return "asked"
    if item.status == "processing":
        return "processing"
    return "waiting"


def state_text(item: Any, pending: int, lang: str = "en", running_since: str = "") -> str:
    code = item_state(item, pending)
    pl, en = STATE_WORDS[code]
    text = _t(lang, pl, en)
    if code == "asked":
        at = _when(item.recognize_requested_at)
        if at:
            text += f" {at}"
    if code in ("asked", "processing") and running_since:
        text += _t(lang, f"; trwa przebieg rozpoznawania od {running_since}",
                   f"; a recognition round is running since {running_since}")
    if code == "proposals":
        text = _t(lang, f"{pending} propozycji czeka na decyzję", f"{_plural(pending, 'proposal')} waiting for the person")
    return text


# --- boxes -----------------------------------------------------------------------------------


class BoxIndex:
    """Boxes, their compartments and what lies in them — one pass over the inventory."""

    def __init__(self, locations: list[Any], parts: list[Any]) -> None:
        from .recovery import ROOT

        self.root = ROOT
        self.locations = locations
        self.by_id = {loc.id: loc for loc in locations}
        self.kids: dict[Any, list[Any]] = defaultdict(list)
        for loc in locations:
            if loc.parent_id is not None:
                self.kids[loc.parent_id].append(loc)
        self.holds: dict[int, set[int]] = defaultdict(set)  # location id -> part ids lying there
        for part in parts:
            for entry in part.stock:
                where = entry.location
                if where is None or where.id is None or where.mounted or not _present(entry):
                    continue
                self.holds[where.id].add(part.id)

    def recovery(self, loc: Any) -> bool:
        return bool(loc.path and loc.path[0] == self.root)

    def is_box(self, loc: Any) -> bool:
        return not self.recovery(loc) and _is_box(loc, self.by_id)

    def boxes(self) -> list[Any]:
        return sorted((loc for loc in self.locations if self.is_box(loc)), key=lambda b: _slot_order(b.code))

    def cells(self, box: Any) -> list[Any]:
        return sorted((k for k in self.kids.get(box.id, []) if not self.is_box(k)),
                      key=lambda c: _slot_order(c.code))

    def parts_in(self, loc: Any) -> set[int]:
        ids = {loc.id, *(c.id for c in self.cells(loc))} if self.is_box(loc) else {loc.id}
        return set().union(*(self.holds.get(i, set()) for i in ids))

    def info(self, box: Any) -> dict[str, Any]:
        cells = self.cells(box)
        grid = ""
        try:
            data = json.loads(box.layout) if box.layout else None
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("rows"), int) and isinstance(data.get("cols"), int):
            grid = f"{data['rows']}×{data['cols']} "
        parts = self.parts_in(box)
        project = None
        if box.project_box and box.project_box_id == box.id:
            from .projects import project_ref

            project = {"id": box.project_id, "name": box.project_name,
                       "ref": project_ref(box.project_id) if box.project_id is not None else ""}
        return {"box": box, "code": box.code, "name": box.name, "cells": len(cells), "grid": grid,
                "used": sum(1 for c in cells if self.holds.get(c.id)), "parts": sorted(parts),
                "empty": not parts, "full": bool(box.full), "marked": box.project_box and box.project_box_id == box.id,
                "project": project}

    def row(self, info: dict[str, Any], loud: bool = False) -> str:
        bits = [f'{info["code"]} "{_d(info["name"], 50)}"']
        if info["cells"]:
            bits.append((f'{info["grid"]}compartments' if info["grid"] else _plural(info["cells"], "compartment"))
                        + f', {info["used"]}/{info["cells"]} used')
        else:
            bits.append("no compartments")
        if info["marked"]:
            project = info["project"] or {}
            bits.append(f'project box of {_d(project["name"], 40)} ({project["ref"]})' if project.get("ref")
                        else "project box, not linked to a project")
        if info["full"]:
            bits.append("marked full")
        if info["empty"]:
            bits.append("EMPTY (0 parts)" if loud else "empty")
        else:
            bits.append(_plural(len(info["parts"]), "part"))
        return " · ".join(bits)


def _match_words(text: str, words: list[str]) -> bool:
    folded = _fold(text)
    return all(w in folded for w in words)


def recovery_state(deps: ReadDeps, meta: dict[str, Any], lang: str = "en") -> str:
    """Where a recovery board stands: analysed (how many candidates), analysis ordered / running, or a
    failed last analysis (docs/czat-zasieg-hub2.md 11.4). "" for a photo that is not a board."""
    recovery = meta.get("recovery") if isinstance(meta.get("recovery"), dict) else None
    if not recovery:
        return ""
    if recovery.get("status") == "analyzed":
        n = len([c for c in (meta.get("candidates") or []) if isinstance(c, dict)])
        when = _when(recovery.get("analyzed_at"), True)
        return _t(lang, f"przeanalizowana{(' ' + when) if when else ''}, kandydatów: {n}",
                  f"analysed{(' ' + when) if when else ''}, {_plural(n, 'candidate')}")
    waiting = _t(lang, "czeka na analizę", "waiting for analysis")
    job = None
    if deps.job_board is not None and meta.get("id"):
        try:
            from .assistant_jobs import recovery_latest

            job = recovery_latest(deps.job_board(), str(meta["id"]))
        except Exception:  # noqa: BLE001 — the state is a note, never a failure
            job = None
    if job and job["state"] == "open":
        return _t(lang, f"analiza zlecona {_when(job['created_at'])} (czeka)",
                  f"analysis ordered {_when(job['created_at'])} (waiting)")
    if job and job["state"] == "taken":
        return _t(lang, f"analiza trwa od {_when(job['updated_at'])}", f"analysis running since {_when(job['updated_at'])}")
    if job and job["state"] == "failed" and not job.get("cancelled"):
        why = _d(job.get("answer"), 100) or "?"
        return waiting + _t(lang, f"; ostatnia analiza nieudana: {why}", f"; last analysis failed: {why}")
    return waiting


# --- one lookup ---------------------------------------------------------------------------------


@dataclass
class Hit:
    kind: str  # "part", "bag", "unit", "queue", "order", "box", "photo"
    short: str  # one line, for the codes note and for rows
    detail: str  # the block `hub_lookup` shows for one exact thing


_PART = re.compile(r"^#(\d+)$")
_BAG = re.compile(r"^[Pp](\d+)$")
_PHOTO = re.compile(r"^[Zz](\d+)$")
_ITEM = re.compile(r"^(?:item|pozycja)\s*#?(\d+)$", re.IGNORECASE)
_DIGITS = re.compile(r"^\d{1,7}$")
_LINE = re.compile(r"^(?:line|linia)\s*#?(\d+)$", re.IGNORECASE)


class Reader:
    """One lookup session: lazy, cached reads of the inventory and the queue."""

    def __init__(self, deps: ReadDeps, page: int = 1) -> None:
        self.d = deps
        self.page = max(1, page)
        self.unavailable: list[str] = []
        self._locations: list[Any] | None = None
        self._parts: list[Any] | None = None
        self._index: BoxIndex | None = None
        self._orders: list[Any] | None = None
        self._cards: dict[int, dict[str, Any]] | None = None
        self._running: str | None = None

    # reads

    async def locations(self) -> list[Any]:
        if self._locations is None:
            self._locations = await self.d.store.list_locations()
        return self._locations

    async def parts(self) -> list[Any]:
        if self._parts is None:
            self._parts = await self.d.store.list_parts()
        return self._parts

    async def index(self) -> BoxIndex:
        if self._index is None:
            self._index = BoxIndex(await self.locations(), await self.parts())
        return self._index

    async def orders(self) -> list[Any]:
        if self._orders is None:
            self._orders = await self.d.queue.orders() if self.d.queue is not None else []
        return self._orders

    def need(self, name: str, ok: bool) -> bool:
        if not ok and name not in self.unavailable:
            self.unavailable.append(name)
        return ok

    def running_since(self) -> str:
        """When a recognition round started, if one is running (the hub does not know which thing it takes)."""
        if self._running is None:
            self._running = ""
            log = getattr(self.d.assistant, "log", None)
            try:
                runs = [r for r in (log.active() if log is not None else []) if r.get("kind") == "recognize"]
            except Exception:  # noqa: BLE001 — a note, never a failure
                runs = []
            if runs:
                self._running = _when(runs[0].get("started_at"))
        return self._running

    async def proposals_of(self, item_id: int) -> list[Any]:
        if self.d.proposals is None:
            return []
        return await self.d.proposals.list(item_id=item_id, status=None, limit=500)

    async def cards(self) -> dict[int, dict[str, Any]]:
        """Every waiting proposal as the Add screen's listing makes it, with the place hints."""
        if self._cards is None:
            self._cards = {}
            if self.d.proposals is not None:
                cards = [p.as_dict() for p in await self.d.proposals.list(status="pending", limit=500)]
                if self.d.place_hints is not None:
                    try:
                        await self.d.place_hints(cards)
                    except Exception:  # noqa: BLE001 — a hint only; the rest still reads
                        logger.info("Chat read: the place hints did not come", exc_info=True)
                self._cards = {c["id"]: c for c in cards}
        return self._cards

    # --- the pieces ---

    async def part_by_id(self, number: int) -> list[Hit]:
        from .mcp_server import _part_line

        try:
            part = await self.d.store.get_part(number, full=False)
        except StoreError:
            return []
        line = _d(_part_line(part), 220)
        return [Hit("part", f"part {line}", f"STOCKED PART #{part.id} [[part:{part.id}]] {line}")]

    async def bag(self, label: str) -> list[Hit]:
        from .mcp_server import _part_line

        out = []
        for part in await self.parts():
            if label.upper() in part.labels:
                line = _d(_part_line(await self.d.store.get_part(part.id, full=False)), 220)
                out.append(Hit("bag", f"bag of {line}",
                               f"STOCKED BAG {label.upper()} [[part:{part.id}]] {line}"))
        return out

    async def unit(self, label: str) -> list[Hit]:
        from .units import is_unit_label

        if not is_unit_label(label):
            return []
        try:
            found = await self.d.store.get_unit(label)
            owner = await self.d.store.get_part(int(found["part_id"]), full=False)
        except (StoreError, KeyError, TypeError, ValueError):
            return []
        text = (f'unit {_d(found.get("label") or label, 12)} of {_d(owner.name, 60)} #{owner.id}'
                + (f' ({_d(found["status"], 20)})' if found.get("status") else ""))
        return [Hit("unit", text, f"UNIT {text.removeprefix('unit ')} [[part:{owner.id}]]")]

    async def place(self, code: str) -> list[Hit]:
        index = await self.index()
        loc = match_location(index.locations, code)
        if loc is None or index.recovery(loc):
            return []
        held = index.parts_in(loc)
        by_id = {p.id: p for p in await self.parts()}
        names = [part_label(by_id[pid]) for pid in sorted(held)[:6] if pid in by_id]
        if index.is_box(loc):
            info = index.info(loc)
            short = f'box "{_d(loc.name, 50)}", ' + ("empty" if info["empty"] else _plural(len(held), "part"))
            head = f"BOX [[box:{loc.code}]] {index.row(info, loud=True)}"
        else:
            parent = index.by_id.get(loc.parent_id)
            where = f' of {parent.code} "{_d(parent.name, 50)}"' if parent is not None else ""
            state = "empty" if not held else _plural(len(held), "part")
            short = f"compartment{where}, {state}"
            head = (f"COMPARTMENT [[box:{loc.code}]] {loc.code} (compartment {_d(loc.name, 20)}{where}) · "
                    + ("EMPTY (0 parts)" if not held else state))
        detail = head
        if names:
            detail += "\n  holds: " + "; ".join(names) + (" …" if len(held) > len(names) else "")
        return [Hit("box", short, detail)]

    async def photo(self, pid: str) -> list[Hit]:
        store = self.d.camera_photos
        if not self.need("bench photos", store is not None):
            return []
        try:
            meta = store.meta(pid)
        except Exception:  # noqa: BLE001 — a bad id or an unreadable copy is "not found"
            meta = None
        if meta is None:
            return []
        recovery = meta.get("recovery") if isinstance(meta.get("recovery"), dict) else None
        candidates = [c for c in (meta.get("candidates") or []) if isinstance(c, dict)]
        board_state = recovery_state(self.d, meta)
        short = "bench photo" + (f", recovery board {board_state}" if recovery else "")
        if meta.get("deleted_at") is not None:
            short += " (in the trash)"
        created = str(meta.get("created") or "")
        stamp = f"{created[8:10]}.{created[5:7]} {created[11:16]}" if len(created) >= 16 else ""
        source = str(meta.get("source") or "")
        how = " ".join(x for x in ("" if source == "camera" else source,
                                   f'camera {_d(meta["camera"], 20)}' if meta.get("camera") else "",
                                   str(meta.get("mode") or "")) if x)
        if meta.get("parent"):
            how += f' (crop of {_d(meta["parent"], 8)})'
        lines = [f'BENCH PHOTO [[photo:{pid}]] · {" · ".join(x for x in (stamp, how) if x)}'
                 f' · note: {_d(meta.get("note"), 120) or "—"}']
        if meta.get("deleted_at") is not None:
            lines.append("  in the trash")
        if recovery:
            lines.append(f'  recovery board "{_d(recovery.get("board"), 120)}" · {board_state}')
            if recovery.get("summary"):
                lines.append(f'  summary: {_d(recovery["summary"], 200)}')
        if candidates:
            counts = Counter(str(c.get("status") or "?") for c in candidates)
            rows = [f'K{c.get("k")} {c.get("status")} "{_d(c.get("name"), 40)}"'
                    + (f' at {_d(c["cell"], 6)}' if c.get("cell") else "") for c in candidates[:8]]
            lines.append("  candidates: " + ", ".join(f"{n} {s}" for s, n in counts.items())
                         + " — " + "; ".join(rows) + (" …" if len(candidates) > 8 else ""))
        elif recovery:
            lines.append("  candidates: none yet")
        lines.append(f'  image: show_photo("{pid}")')
        return [Hit("photo", short, "\n".join(lines))]

    # --- the queue ---

    async def queue_by_label(self, label: str) -> list[Hit]:
        if not self.need("Add queue", self.d.queue is not None):
            return []
        item = await self.d.queue.get_by_label(label.upper())
        return [await self.item_hit(item)] if item is not None else []

    async def queue_by_id(self, number: int) -> list[Hit]:
        from .intake.queue import IntakeError

        if not self.need("Add queue", self.d.queue is not None):
            return []
        try:
            item = await self.d.queue.get(number)
            if item.parent_id is not None:
                item = await self.d.queue.get(item.parent_id)
        except IntakeError:
            return []
        return [await self.item_hit(item)]

    def place_origin(self, payload: dict[str, Any], item: Any, card: dict[str, Any] | None) -> str:
        """Where a waiting thing goes and who said so: chosen / assistant / known / substitute."""
        chosen = str(payload.get("location") or item.location_hint or "").strip()
        if chosen:
            return f"chosen {_d(chosen, 30)}"
        card = card or {}
        slot = card.get("slot_hint") if isinstance(card.get("slot_hint"), dict) else None
        alt = card.get("place_alternatives") if isinstance(card.get("place_alternatives"), dict) else None
        box = str(payload.get("box_hint") or item.box_hint or (item.recovery or {}).get("box_hint") or "").strip()
        if slot and slot.get("known"):
            return f'known {_d(slot.get("code"), 30)} (the same part already lies there)'
        if alt and alt.get("alternatives"):
            first = alt["alternatives"][0]
            target = first.get("code") or first.get("name") or "?"
            reason = {"full": "is full", "missing": "does not exist", "other_section": "is of another section",
                      "project": "is a project box"}.get(str(alt.get("reason")), "is no place now")
            return f"substitute {_d(target, 40)} (the assistant's box {_d(alt.get('box') or alt.get('hint') or box, 40)} {reason})"
        if slot:
            return f"assistant {_d(box or slot.get('code'), 40)}, compartment {_d(slot.get('code'), 30)}"
        if box:
            return f"assistant {_d(box, 40)}"
        return "none"

    @staticmethod
    def amount_text(payload: dict[str, Any]) -> str:
        if payload.get("bucket"):
            return _d(payload["bucket"], 20)
        raw = payload.get("amount")
        if raw in (None, ""):
            return ""
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            return f"x{raw:g}"
        return f"x{_d(raw, 12)}"

    def proposal_row(self, p: Any, item: Any, cards: dict[int, dict[str, Any]], with_place: bool = True) -> str:
        pay = p.payload if isinstance(p.payload, dict) else {}
        bits = [f"proposal {p.id}" if item.kind != "order" else f"line {p.id}"]
        if pay.get("supplier_part_number"):
            bits.append(_d(pay["supplier_part_number"], 24))
        bits.append(f'"{_d(pay.get("name"), 60)}"' if item.kind != "order" else _d(pay.get("name"), 60))
        if pay.get("mpn"):
            bits.append(f'mpn {_d(pay["mpn"], 30)}')
        if self.amount_text(pay):
            bits.append(self.amount_text(pay))
        if pay.get("category") and item.kind != "order":
            bits.append(f'category {_d(pay["category"], 40)}')
        if p.status != "pending":
            bits.append(p.status)
        elif with_place:
            bits.append("place " + self.place_origin(pay, item, cards.get(p.id)))
        if pay.get("needs_review"):
            bits.append("needs review" + (f': {_d(pay.get("note"), 100)}' if pay.get("note") else ""))
        return " · ".join(bits)

    async def item_hit(self, item: Any) -> Hit:
        if item.kind == "order":
            return await self.order_hit(item)
        props = await self.proposals_of(item.id)
        pending = [p for p in props if p.status == "pending"]
        code = item_state(item, len(pending))
        label = item.label or f"item {item.id}"
        token = item.label or str(item.id)
        kind_text = {"photo": f"photo, {_plural(len(item.frames), 'shot')}", "voice": "voice note",
                     "manual": f'typed in: "{_d(item.payload_text, 60)}"'}.get(item.kind, item.kind)
        if item.recovery:
            kind_text = "piece from a recovery board"
        running = self.running_since() if code in ("asked", "processing") else ""
        state = state_text(item, len(pending), "en", running)
        in_stock = {"done": "a thing from the Add queue, already added to stock",
                    "rejected": "a thing in the Add queue, rejected"}.get(code, "a thing in the Add queue, NOT in stock yet")
        kind_word = "piece from a recovery board" if item.recovery else item.kind
        short = (("queue item" if code in ("done", "rejected") else "Add-queue thing")
                 + f" (item {item.id}, {kind_word}, {state})"
                 + (", not in stock" if code not in ("done", "rejected") else ""))
        lines = [f"{label} — {in_stock} [[item:{token}]]",
                 f'  queue item {item.id} · {kind_text} · added {_when(item.created_at, True)}',
                 f"  state: {state}"]
        if code == "rejected" and item.note:
            lines.append(f'  reason: {_d(item.note, 160)}')
        if code == "done":
            made = [f'{_d(r["name"], 50)}' + (f' #{r["part_id"]}' if r.get("part_id") else "")
                    for r in item.part_records()]
            if made:
                lines.append("  made: " + "; ".join(made[:6]))
        counts = Counter(p.status for p in props)
        if props:
            lines.append(f'  proposals: {counts.get("pending", 0)} waiting, {counts.get("approved", 0)} approved, '
                         f'{counts.get("rejected", 0)} rejected')
        if pending:
            cards = await self.cards()
            lines += [f"   {self.proposal_row(p, item, cards)}" for p in pending[:PROPOSAL_ROWS]]
            if len(pending) > PROPOSAL_ROWS:
                lines.append(f"   …and {len(pending) - PROPOSAL_ROWS} more waiting")
        elif code in ("waiting", "asked", "processing"):
            chosen = (item.location_hint or "").strip()
            box = (item.box_hint or "").strip()
            lines.append("  place: " + (f"chosen {_d(chosen, 30)}" if chosen else "not chosen")
                         + (f" · assistant's box: {_d(box, 40)}" if box else ""))
            lines.append("  proposals: none yet")
        if item.kind == "photo" and item.frames:
            lines.append(f'  photos: show_photo("{label if item.label else f"item {item.id}"}") (careful model)')
        return Hit("queue", short, "\n".join(lines))

    async def order_hit(self, item: Any) -> Hit:
        props = await self.proposals_of(item.id)
        counts = Counter(p.status for p in props)
        pending = [p for p in props if p.status == "pending"]
        shops = Counter(str((p.payload or {}).get("supplier") or "").strip() for p in props)
        shops.pop("", None)
        shop = shops.most_common(1)[0][0] if shops else ""
        name = _d(item.order_name or item.payload_text or "", 60)
        parcel = "arrived" if item.delivery == "arrived" else "in transit"
        short = (f'order "{name}" (item {item.id}, {parcel}, {_plural(counts.get("pending", 0), "line")} waiting)')
        head = (f'ORDER [[order:{item.id}]] "{name}"' + (f" · {_d(shop, 30)}" if shop else "")
                + (f" · no. {_d(item.order_ref, 40)}" if item.order_ref else ""))
        lines = [head, f'  parcel: {parcel} · lines: {counts.get("pending", 0)} waiting, '
                       f'{counts.get("approved", 0)} approved, {counts.get("rejected", 0)} rejected']
        chosen = Counter(str((p.payload or {}).get("location") or "").strip() for p in pending)
        set_for = sum(n for place, n in chosen.items() if place)
        if pending and set_for == len(pending) and len([c for c in chosen if c]) == 1:
            lines.append(f"  place for the whole order: {_d(next(iter(chosen)), 30)} (all {len(pending)} waiting lines)")
        elif set_for:
            lines.append(f"  place for the whole order: not one for all — {set_for} of {len(pending)} waiting lines "
                         f"have a chosen place ({', '.join(_d(c, 20) for c in list(chosen)[:3] if c)})")
        elif pending:
            assistant_box = sum(1 for p in pending if (p.payload or {}).get("box_hint"))
            lines.append(f"  place for the whole order: not set ({assistant_box} lines have the assistant's box, "
                         f"{len(pending) - assistant_box} none)")
        if props:
            pages = max(1, -(-len(props) // LINES_PAGE))
            page = min(self.page, pages)
            first = (page - 1) * LINES_PAGE
            shown = props[first:first + LINES_PAGE]
            cards = await self.cards() if any(p.status == "pending" for p in shown) else {}
            more = f" (page={page + 1} for more)" if page < pages else ""
            lines.append(f"  lines {first + 1}–{first + len(shown)} of {len(props)}{more}:")
            lines += [f"   {self.proposal_row(p, item, cards)}" for p in shown]
        else:
            lines.append("  no lines yet (the assistant has not read the document)")
        return Hit("order", short, "\n".join(lines))

    async def orders_by_text(self, text: str) -> list[Hit]:
        if not self.need("orders", self.d.queue is not None):
            return []
        want = text.strip().casefold()
        out = []
        for item in await self.orders():
            ref = (item.order_ref or "").casefold()
            if want and (ref == want or (len(want) >= 6 and want in ref)):
                out.append(await self.order_hit(item))
        return out

    # --- words ---

    async def queue_words(self, words: list[str]) -> list[tuple[Any, str]]:
        """Queue things (not orders) whose note, text or a proposal's name holds all the words."""
        if not self.need("Add queue", self.d.queue is not None):
            return []
        by_item: dict[int, list[str]] = defaultdict(list)
        if self.d.proposals is not None:
            for p in await self.d.proposals.list(status=None, limit=5000):
                pay = p.payload if isinstance(p.payload, dict) else {}
                if _match_words(" ".join(str(pay.get(k) or "") for k in ("name", "mpn", "note", "category", "supplier_part_number")), words):
                    by_item[p.item_id].append(_d(pay.get("name"), 40))
        found: dict[int, tuple[Any, str]] = {}
        for item in await self.d.queue.list(limit=500):
            if item.kind == "order":
                continue
            text = " ".join(str(x or "") for x in (item.note, item.payload_text, item.location_hint, item.box_hint))
            if item.id in by_item or _match_words(text, words):
                found[item.id] = (item, "; ".join(by_item.get(item.id, [])[:3]))
        for item_id in by_item:
            if item_id not in found:
                try:
                    item = await self.d.queue.get(item_id)
                except Exception:  # noqa: BLE001, S112 — a proposal of a vanished item
                    continue
                if item.kind != "order":
                    found[item_id] = (item, "; ".join(by_item[item_id][:3]))
        return sorted(found.values(), key=lambda pair: -pair[0].id)

    async def order_words(self, words: list[str]) -> list[Any]:
        if not self.need("orders", self.d.queue is not None):
            return []
        out = []
        for item in await self.orders():
            shops: set[str] = set()
            for p in await self.proposals_of(item.id) if self.d.proposals is not None else []:
                shops.add(str((p.payload or {}).get("supplier") or ""))
            text = " ".join([item.order_name or "", item.payload_text or "", item.order_ref or "",
                             "in transit" if item.delivery != "arrived" else "arrived", *shops])
            if _match_words(text, words):
                out.append(item)
        return out

    async def box_words(self, words: list[str]) -> list[dict[str, Any]]:
        index = await self.index()
        out = []
        for box in index.boxes():
            if _match_box(box, words):
                out.append(index.info(box))
        return out

    # --- a code ---

    async def lookup_code(self, token: str, loose: bool = False) -> tuple[list[Hit], list[tuple[str, int]]]:
        """Every kind a code can be, with what was checked. `loose`: a bare number counts as a
        part id and an item id too (the model asked by hand; the codes note never does)."""
        hits: list[Hit] = []
        checked: list[tuple[str, int]] = []

        async def run(label: str, work: Awaitable[list[Hit]]) -> None:
            try:
                found = await work
            except Exception:  # noqa: BLE001 — a failed check is "nothing", never an exception
                logger.info("Chat read: the check of %s failed", label, exc_info=True)
                found = []
            checked.append((label, len(found)))
            hits.extend(found)

        t = token.strip()
        if m := _PART.match(t):
            await run("stocked parts (#id)", self.part_by_id(int(m[1])))
        elif m := _ITEM.match(t):
            await run("Add queue (item number)", self.queue_by_id(int(m[1])))
        elif _DIGITS.match(t) and loose:
            await run("stocked parts (#id)", self.part_by_id(int(t)))
            await run("Add queue (item number)", self.queue_by_id(int(t)))
        elif _BAG.match(t):
            await run(f"stocked parts (no bag {t.upper()})", self.bag(t))
            await run("Add queue (P number)", self.queue_by_label(t))
        else:
            if _PHOTO.match(t):
                await run("bench photos", self.photo(t.upper()))
            await run("boxes and compartments", self.place(t))
            await run("units", self.unit(t))
            await run("orders (number)", self.orders_by_text(t))
        return hits, checked


def _match_box(box: Any, words: list[str]) -> bool:
    """Every word must hit: a short letter word is a code prefix ("m" = M01…), others are in code or name."""
    code, folded = box.code.casefold(), _fold(f"{box.code} {box.name}")
    for word in words:
        if len(word) <= 2 and word.isalpha():
            if not code.startswith(word):
                return False
        elif word not in folded:
            return False
    return True


# --- hub_lookup --------------------------------------------------------------------------------


async def hub_lookup(deps: ReadDeps, query: str, page: int = 1) -> str:
    """What a code or words mean in the hub — see TOOLS["hub_lookup"]."""
    try:
        number = max(1, int(page))
    except (TypeError, ValueError):
        number = 1
    reader = Reader(deps, number)
    q = " ".join(str(query or "").split())
    if not q:
        return _cut(await _overview(reader), TEXT_CAP)
    hits: list[Hit] = []
    checked: list[tuple[str, int]] = []
    if " " not in q or _ITEM.match(q):
        hits, checked = await reader.lookup_code(q, loose=True)
    sections: list[str] = []
    exact_code = bool(_PART.match(q) or _BAG.match(q) or _PHOTO.match(q) or _ITEM.match(q))
    if not exact_code and not hits:  # a code that explains itself needs no word search
        words = [w for w in _fold(q).split() if w]
        found: dict[str, list[Any]] = {}
        for label, work in (("queue", reader.queue_words), ("orders", reader.order_words),
                            ("boxes", reader.box_words)):
            try:
                found[label] = await work(words)
            except Exception:  # noqa: BLE001 — a failed search is "nothing", never an exception
                logger.info("Chat read: the word search in %s failed", label, exc_info=True)
                found[label] = []
            checked.append((f"{label} (words)", len(found[label])))
        total = sum(len(v) for v in found.values())
        if not hits and total == 1:
            # Exactly one thing matched the words: show it in full instead of as a row.
            if found["queue"]:
                sections.append((await reader.item_hit(found["queue"][0][0])).detail)
            elif found["orders"]:
                sections.append((await reader.order_hit(found["orders"][0])).detail)
            else:
                sections += [h.detail for h in await reader.place(found["boxes"][0]["code"])]
        elif total:
            index = await reader.index()
            rows = {
                "queue": [await _queue_row(reader, item, names) for item, names in found["queue"]],
                "orders": [f"{(await reader.order_hit(item)).short} [[order:{item.id}]]" for item in found["orders"]],
                "boxes": [index.row(info) for info in found["boxes"]],
            }
            known = {h.short for h in hits}
            for label, kind_rows in rows.items():
                kind_rows = [r for r in kind_rows if r not in known]
                if kind_rows:
                    sections.append(
                        f'{label.upper()} ({len(kind_rows)} for "{_d(q, 40)}"):\n'
                        + "\n".join(f"  {r}" for r in kind_rows[:ROWS_PER_KIND])
                        + (f"\n  …and {len(kind_rows) - ROWS_PER_KIND} more, narrow the query"
                           if len(kind_rows) > ROWS_PER_KIND else ""))
    if not hits and not sections:
        text = f'"{_d(q, 60)}": nothing found. Checked: {CHECKED_ALL}.'
        if reader.unavailable:
            text += f' Not available here: {", ".join(reader.unavailable)}.'
        return _cut(text, TEXT_CAP)
    body = [h.detail for h in hits] + sections
    empty = [label for label, n in checked if n == 0 and "(words)" not in label]
    if hits and empty:
        body.append("also checked: " + "; ".join(empty))
    if reader.unavailable:
        body.append("not available here: " + ", ".join(reader.unavailable))
    return _cut("\n".join(body), TEXT_CAP)


async def _queue_row(reader: Reader, item: Any, names: str) -> str:
    props = await reader.proposals_of(item.id)
    pending = sum(1 for p in props if p.status == "pending")
    code = item_state(item, pending)
    running = reader.running_since() if code in ("asked", "processing") else ""
    label = item.label or f"item {item.id}"
    return (f"{label} · item {item.id} · {state_text(item, pending, 'en', running)}"
            + (f' · "{names}"' if names else ""))


async def _overview(reader: Reader) -> str:
    lines = ["The Add queue and the orders now:"]
    if reader.d.queue is None:
        return "The Add queue is not available here."
    counts = await reader.d.queue.counts()
    lines.append(f'  queue: {counts.get("pending", 0)} pending, {counts.get("processing", 0)} processing, '
                 f'{counts.get("committed", 0)} added, {counts.get("rejected", 0)} rejected')
    orders = await reader.orders()
    transit = [o for o in orders if o.delivery != "arrived"]
    lines.append(f"  orders: {len(orders)}, {len(transit)} in transit")
    for item in transit[:3]:
        lines.append("   " + (await reader.order_hit(item)).short)
    lines.append('Ask hub_lookup with a code or words for more, or use the boxes tool for boxes.')
    return "\n".join(lines)


# --- boxes ----------------------------------------------------------------------------------------


async def boxes(deps: ReadDeps, query: str = "", only_empty: bool = False) -> str:
    """Every box with its fullness — see TOOLS["boxes"]."""
    reader = Reader(deps)
    index = await reader.index()
    everything = [index.info(b) for b in index.boxes()]
    q = " ".join(str(query or "").split())
    words = [w for w in _fold(q).split() if w]
    rows = [i for i in everything if (not words or _match_box(i["box"], words)) and (not only_empty or i["empty"])]
    out: list[str] = []
    slots = [loc for loc in index.locations if index.recovery(loc) and len(loc.path) >= 3]
    if not q and not only_empty:
        empty = [i for i in everything if i["empty"]]
        places = sum(i["cells"] for i in everything)
        out.append(f"{len(everything)} boxes, {places} compartments, {len(empty)} empty boxes.")
        if empty:
            out.append("empty: " + ", ".join(i["code"] for i in empty[:BOX_ROWS])
                       + (" …" if len(empty) > BOX_ROWS else ""))
        marked = [i for i in everything if i["marked"]]
        if marked:
            out.append("project boxes: " + "; ".join(index.row(i) for i in marked[:8]))
        if slots:
            taken = sum(1 for s in slots if index.holds.get(s.id))
            kids = {s.parent_id for s in slots}
            out.append(f"Recovery (Odzysk): {_plural(len(kids), 'box')}, {taken}/{len(slots)} slots taken")
    elif not rows:
        out.append(f'No box matches "{_d(q, 60)}"' + (" and is empty" if only_empty else "")
                   + f" (checked all {len(everything)} boxes, empty ones too).")
    if rows:
        shown = rows[:BOX_ROWS]
        out.append(("boxes" if not q else f'boxes for "{_d(q, 60)}"') + (" (empty only)" if only_empty else "")
                   + f" — {len(shown)} of {len(rows)}:")
        out += [f"  {index.row(i)}" for i in shown]
        if len(rows) > len(shown):
            out.append(f"  …{len(rows) - len(shown)} more, narrow with query")
    return _cut("\n".join(out), TEXT_CAP)


# --- the codes in the person's message -----------------------------------------------------------

_CANDIDATE = re.compile(
    r"(?<![\w/#])(?:"
    r"#\d{1,7}"
    r"|[A-Za-z]{1,2}\d{1,3}(?:/\d{1,3})+"  # M19/07
    r"|[Pp]\d{1,7}"
    r"|[Zz]\d{1,7}"
    r"|[A-Za-z]{2}\d{8,}"  # an order number
    r"|[A-Za-z]{1,2}\d{1,3}"  # K05, A5
    r"|(?:item|pozycja)\s*#?\d{1,7}"
    r")(?![\w/])",
    re.IGNORECASE,
)
_UNAMBIGUOUS = re.compile(r"^(?:#\d+|[PZ]\d+|[A-Z]{1,2}\d{1,3}(?:/\d{1,3})+|(?:ITEM|POZYCJA)\s*#?\d+)$")
_UNKNOWN_KIND = {
    "#": "no part with that id",
    "P": "not a stocked bag, not an Add queue thing",
    "Z": "not a bench photo, unit or place",
    "/": "no such box or compartment",
    "I": "no such queue item",
}


def code_candidates(text: str) -> list[str]:
    """Up to five code-shaped words of the message, upper case, in order, each once."""
    seen: dict[str, None] = {}
    for m in _CANDIDATE.finditer(text or ""):
        seen.setdefault(re.sub(r"\s+", " ", m.group(0)).upper(), None)
        if len(seen) >= NOTE_CODES:
            break
    return list(seen)


async def codes_note(deps: ReadDeps, text: str) -> str:
    """One line per code in the message, for the turn's screen note — at most 700
    characters. Never raises; "" when there is nothing to say."""
    try:
        candidates = code_candidates(text)
        if not candidates:
            return ""
        reader = Reader(deps)
        lines: list[str] = []
        for token in candidates:
            hits, _checked = await reader.lookup_code(token)
            if hits:
                lines.append(f'{token} = {" / ".join(h.short for h in hits)}')
            elif _UNAMBIGUOUS.match(token):
                key = ("#" if token[0] == "#" else "/" if "/" in token
                       else "I" if token[0] in "IP" and token[1:2] != "" and not token[1:].isdigit() else token[0])
                lines.append(f'{token} = unknown ({_UNKNOWN_KIND.get(key, "no such thing")})')
        if not lines:
            return ""
        out = "codes in the message: " + "; ".join(_d(line, 220) for line in lines)
        return out if len(out) <= NOTE_CAP else out[: NOTE_CAP - 1].rstrip() + "…"
    except Exception:  # noqa: BLE001 — a note must never break the turn
        logger.info("Chat read: the codes note failed", exc_info=True)
        return ""


# --- links -------------------------------------------------------------------------------------------

_KIND_PL_EN = {"photo": ("zdjęcie", "photo"), "manual": ("wpis ręczny", "typed in"), "voice": ("głos", "voice")}


async def link_for(deps: ReadDeps, kind: str, value: str, lang: str) -> dict[str, str] | None:
    """`{"label", "href"}` of an item / order / photo link, or None when it is unknown."""
    from .intake.queue import IntakeError

    try:
        if kind == "photo":
            pid = value.upper()
            if deps.camera_photos is None or not _PHOTO.match(pid):
                return None
            meta = deps.camera_photos.meta(pid)
            if meta is None:
                return None
            if isinstance(meta.get("recovery"), dict) and meta["recovery"]:
                state = recovery_state(deps, meta, lang)
                return {"label": clean(f"{pid} · " + _t(lang, "płytka do odzysku", "recovery board")
                                       + (f" · {state}" if state else ""), 90),
                        "href": f"#/module/camera/recovery/{pid}"}
            return {"label": f"{pid} · " + _t(lang, "zdjęcie stołu", "bench photo"),
                    "href": f"#/module/camera/photo/{pid}"}
        if deps.queue is None:
            return None
        if kind == "item":
            item = (await deps.queue.get_by_label(value.upper()) if _BAG.match(value)
                    else await deps.queue.get(int(value)) if value.isdigit() else None)
            if item is not None and item.parent_id is not None:
                item = await deps.queue.get(item.parent_id)
            if item is None or item.kind == "order":
                return None
            pending = len(await deps.proposals.list(item_id=item.id, status="pending", limit=50)) if deps.proposals else 0
            word = _KIND_PL_EN.get(item.kind, (item.kind, item.kind))
            state = state_text(item, pending, lang)
            return {"label": clean(f"{item.label or '#' + str(item.id)} · {_t(lang, *word)} · {state}", 70),
                    "href": f"#/add/item/{item.id}"}
        if kind == "order":
            item = await deps.queue.get(int(value)) if value.isdigit() else None
            if item is None or item.kind != "order":
                return None
            shops = Counter(str((p.payload or {}).get("supplier") or "").strip()
                            for p in (await deps.proposals.list(item_id=item.id, status=None, limit=500)
                                      if deps.proposals else []))
            shops.pop("", None)
            shop = shops.most_common(1)[0][0] if shops else ""
            name = item.order_name or item.payload_text or _t(lang, f"zamówienie #{item.id}", f"order #{item.id}")
            return {"label": clean(name + (f" · {shop}" if shop else ""), 60), "href": f"#/add/orders/{item.id}"}
    except (IntakeError, StoreError, ValueError, KeyError):
        return None
    except Exception:  # noqa: BLE001 — an unreadable thing is an unknown link
        logger.info("Chat read: a link could not be checked", exc_info=True)
        return None
    return None


# --- inventory_digest(scope) ---------------------------------------------------------------------------


async def digest_scope_note(store: Any, queues: Callable[[], tuple[Any, Any]], scope: str | None) -> str:
    """The extra line (Polish, like the digest) when the scope is an existing EMPTY place, or a P number
    that is on no bag but belongs to a thing in the Add queue. "" otherwise — and the digest without a
    scope never gets one. `queues()` gives (queue, proposals); it is called only for a P number."""
    wanted = (scope or "").strip()
    if not wanted:
        return ""
    try:
        from .intake.queue import LABEL_RE

        if LABEL_RE.match(wanted):
            if any(wanted.upper() in p.labels for p in await store.list_parts()):
                return ""
            queue, proposals = queues()
            item = await queue.get_by_label(wanted.upper())
            if item is None or item.kind == "order":
                return ""
            pending = len(await proposals.list(item_id=item.id, status="pending", limit=50)) if proposals else 0
            return (f"{wanted.upper()} nie jest jeszcze w magazynie: to rzecz w kolejce Do dodania "
                    f"(pozycja {item.id}, {state_text(item, pending, 'pl')}). Zajrzyj do niej przez hub_lookup.")
        index = BoxIndex(await store.list_locations(), await store.list_parts())
        loc = match_location(index.locations, wanted)
        if loc is None or index.recovery(loc) or index.parts_in(loc):
            return ""
        if index.is_box(loc):
            info = index.info(loc)
            kind = (f'{info["grid"]}przegródek: {info["cells"]}' if info["cells"] else "pudełko bez przegródek")
            return f'Miejsce {loc.code} „{_d(loc.name, 60)}” istnieje: {kind}, puste (0 części).'
        return f'Miejsce {loc.code} (przegródka „{_d(loc.name, 20)}”) istnieje i jest puste (0 części).'
    except Exception:  # noqa: BLE001 — the digest itself still comes
        logger.info("Chat read: the digest scope note failed", exc_info=True)
        return ""


# --- the tool call ---------------------------------------------------------------------------------------


async def show_photo(deps: ReadDeps, what: str) -> list[Any]:
    """Photos as images (at most 3) after a text header; plain text when there is nothing to show.
    Only the careful and design tiers ever get here (`chat._handup` hands the fast tier up first)."""
    import asyncio
    from pathlib import Path

    from mcp.server.mcpserver import Image

    from .intake.images import prepare_for_agent
    from .intake.queue import IntakeError

    q = " ".join(str(what or "").split())
    reader = Reader(deps)
    paths: list[Path] = []
    names: list[str] = []
    header = ""
    try:
        if m := _PHOTO.match(q):
            pid = m[0].upper()
            hits = await reader.photo(pid)
            if hits and deps.camera_photos is not None:
                # The hub's own copy of the clean original: it works with the bench switched off.
                header = hits[0].detail
                paths, names = [deps.camera_photos.image_path(pid)], [pid]
        elif _LINE.match(q) or _BAG.match(q) or _ITEM.match(q) or _DIGITS.match(q):
            if deps.queue is None:
                reader.need("Add queue", False)
            elif m := _LINE.match(q):
                proposal = await deps.proposals.get(int(m[1])) if deps.proposals is not None else None
                file = Path(str((proposal.payload if proposal else {}).get("photo_file") or "")).name
                if proposal is not None and not file:
                    return [f"Line {proposal.id} has no photo of its own."]
                if proposal is not None:
                    paths, names = [deps.queue.photo_dir / "lines" / file], [f"line {proposal.id}"]
                    header = f'ORDER LINE {proposal.id} "{_d(proposal.payload.get("name"), 60)}" — its own photo'
            else:
                if _BAG.match(q):
                    item = await deps.queue.get_by_label(q.upper())
                else:
                    wanted = _ITEM.match(q)
                    item = await deps.queue.get(int(wanted[1] if wanted else q))
                if item is not None and item.parent_id is not None:
                    item = await deps.queue.get(item.parent_id)
                if item is not None and item.kind == "order":
                    return [f'Item {item.id} is an order document, not a photo. Use hub_lookup for its lines; '
                            'a line\'s own photo is "line N".']
                if item is not None:
                    shots = list(item.frames)
                    if not shots:
                        return [f'{item.label or f"item {item.id}"} (item {item.id}) has no photos.']
                    paths = [Path(shot.payload_path) for shot in shots[:MAX_IMAGES]]
                    names = [f"shot {n}" for n in range(1, len(paths) + 1)]
                    header = (f'{item.label or f"item {item.id}"} — queue item {item.id}, {_plural(len(shots), "shot")}'
                              + (f", showing the first {MAX_IMAGES}" if len(shots) > MAX_IMAGES else ""))
    except (IntakeError, StoreError, ValueError, KeyError, RuntimeError):
        paths = []  # an unknown code is "no photo", with the list of what was checked below
    except Exception:  # noqa: BLE001 — a lookup that breaks is also "no photo"
        logger.info("Chat read: show_photo lookup failed", exc_info=True)
        paths = []
    if not paths:
        text = (f'"{_d(q, 60)}": no photo found. Checked: queue things (P numbers, item numbers), '
                "order lines (line N), bench photos (Z…).")
        if reader.unavailable:
            text += f' Not available here: {", ".join(reader.unavailable)}.'
        return [text]
    images: list[Any] = []
    lines = [header]
    for path, name in zip(paths[:MAX_IMAGES], names, strict=False):
        try:
            prepared = await asyncio.to_thread(prepare_for_agent, path)
        except (OSError, ValueError):
            lines.append(f"  {name}: the file cannot be read")
            continue
        lines.append(f"  {name} → image {len(images) + 1} ({prepared.width}×{prepared.height})")
        images.append(Image(data=prepared.data, format="jpeg"))
    return ["\n".join(lines), *images]


async def call(name: str, deps: ReadDeps, args: dict[str, Any]) -> Any:
    """Run one of the chat's read tools: text, or (show_photo) text and images. TypeError (a bad
    argument) goes to the model as an error."""
    if name == "hub_lookup":
        return await hub_lookup(deps, **args)
    if name == "boxes":
        return await boxes(deps, **args)
    if name == "show_photo":
        return await show_photo(deps, **args)
    raise KeyError(name)


# --- the screen note: what the Add screen and the bench camera show (stage 8A, piece 4) ------------------------


def _number(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().lstrip("#").isdigit():
        return int(value.strip().lstrip("#")) or None
    return None


async def queue_screen(deps: ReadDeps, ctx: dict[str, Any], lang: str) -> tuple[list[str], dict[str, str]]:
    """Note bits and chips for `item_id`, `order_id`, `add_tab`, `proposal_id` and `photo` of the
    screen context, each checked against the queue and the photo copy. An unknown id is dropped
    silently; nothing here raises."""
    bits: list[str] = []
    chips: dict[str, str] = {}
    reader = Reader(deps)
    try:
        item_id, order_id = _number(ctx.get("item_id")), _number(ctx.get("order_id"))
        proposal = None
        if (proposal_id := _number(ctx.get("proposal_id"))) and deps.proposals is not None:
            try:
                proposal = await deps.proposals.get(proposal_id)
            except Exception:  # noqa: BLE001 — an unknown card is dropped
                proposal = None
        if proposal is not None and not item_id and not order_id:
            item_id = proposal.item_id  # the open card says which thing it belongs to
        item = None
        if item_id and deps.queue is not None:
            try:
                item = await deps.queue.get(item_id)
                if item.parent_id is not None:
                    item = await deps.queue.get(item.parent_id)
            except Exception:  # noqa: BLE001 — an unknown thing is dropped
                item = None
        if item is not None and item.kind == "order":
            order_id, item = item.id, None
        if item is not None:
            props = await reader.proposals_of(item.id)
            pending = sum(1 for p in props if p.status == "pending")
            code = item_state(item, pending)
            running = reader.running_since() if code in ("asked", "processing") else ""
            kind_word = "piece from a recovery board" if item.recovery else item.kind
            label = item.label or f"#{item.id}"
            bits.append(f"queue item {label} (item {item.id}, {kind_word}, {state_text(item, pending, 'en', running)})")
            chips["item"] = _t(lang, "rzecz", "thing") + f" {label}"
        if proposal is not None:
            name = _d((proposal.payload or {}).get("name"), 60)
            status = "" if proposal.status == "pending" else f", {proposal.status}"
            bits.append(f'open card line {proposal.id} "{name}"{status}')
        order = None
        if order_id and deps.queue is not None:
            try:
                got = await deps.queue.get(order_id)
                order = got if got.kind == "order" else None
            except Exception:  # noqa: BLE001
                order = None
        if order is not None:
            props = await reader.proposals_of(order.id)
            shops = Counter(str((p.payload or {}).get("supplier") or "").strip() for p in props)
            shops.pop("", None)
            shop = shops.most_common(1)[0][0] if shops else ""
            waiting = sum(1 for p in props if p.status == "pending")
            parcel = "arrived" if order.delivery == "arrived" else "in transit"
            bits.append(f'order "{_d(order.order_name or order.payload_text, 60)}" ('
                        + ", ".join(x for x in (_d(shop, 30), parcel, f"{_plural(waiting, 'line')} waiting") if x) + ")")
            chips["order"] = _t(lang, "zamówienie", "order") + f" #{order.id}"
        elif ctx.get("add_tab") == "orders" and deps.queue is not None:
            transit = [o for o in await reader.orders() if o.delivery != "arrived"]
            if transit:
                names = ", ".join(f'"{_d(o.order_name or o.payload_text, 40)}"' for o in transit[:3])
                bits.append(f"orders tab: {len(transit)} in transit {names}" + (" …" if len(transit) > 3 else ""))
            else:
                bits.append("orders tab: none in transit")
        pid = str(ctx.get("photo") or "").strip().upper()
        if _PHOTO.match(pid) and deps.camera_photos is not None:
            try:
                meta = deps.camera_photos.meta(pid)
            except Exception:  # noqa: BLE001
                meta = None
            if meta is not None:
                state = recovery_state(deps, meta)
                bits.append(f"bench photo {pid} (" + (f"recovery board, {state}" if state else "plain photo") + ")")
                chips["photo"] = _t(lang, "zdjęcie", "photo") + f" {pid}"
    except Exception:  # noqa: BLE001 — a note must never break the turn
        logger.info("Chat read: the queue screen note failed", exc_info=True)
    return bits, chips
