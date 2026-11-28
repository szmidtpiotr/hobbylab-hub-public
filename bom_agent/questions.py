"""Questions from the assistant to the person (P8.1, docs/pytania-asystenta-hub2.md).

The assistant (both engines, through the MCP tool `ask_question`) leaves a question tied to
things: a queue item, an order line, a part, a box. It has 2–4 ready answers, optionally a
free "other…" answer, and optionally ONE whitelisted change (`ACTION_KINDS`, the chat's own
action kinds) that a "Yes" applies as a normal undoable write.

An answer is the person's act: one history row (`entity = 'assistant_question'`) written by this
module, in the same batch as the change of a "Yes", so History shows and undoes both together.
Without a change the answer goes back to the assistant (`deliver`): into the queue item's note
with a new recognition when none is open, into an order line's note, or as a `review` job of a
part (respecting the one-open-job lock).

Withdrawal and expiry are computed lazily (`sweep`) instead of hooking every approve, reject and
delete in the code.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
import uuid
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .chat_store import now_iso

logger = logging.getLogger(__name__)

EXPIRE_DAYS = 14
ANSWERED_DAYS = 7  # how far back `status=answered` lists
TEXT_MAX = 300
ANSWER_MAX = 60
OTHER_MAX = 500
ANSWERS_MIN, ANSWERS_MAX = 2, 4
THINGS_MAX = 50
OPEN_MAX = 100
SWEEP_EVERY_S = 20.0
NOTE_MAX = 2000  # the review job's note limit (assistant_jobs.REVIEW_NOTE_MAX)
ACTION_KINDS = ("edit_part", "mark_checked", "place", "fix_queue_card", "place_queue_item")
THING_KINDS = ("item", "line", "part", "box")
ALIVE_ITEM = ("pending", "processing")

# Which engine is asking: the hub's API engine sets "api" for its run (`assistant_api.run`).
SOURCE: ContextVar[str] = ContextVar("question_source", default="mcp")

_last_sweep: dict[str, float] = {}
_busy: set[tuple[str, int]] = set()


class QuestionError(Exception):
    """A refusal with an HTTP status; the text is plain language (the model reads it too)."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _t(lang: str, pl: str, en: str) -> str:
    return en if lang == "en" else pl


def _clean(text: Any, limit: int) -> str:
    out = " ".join(str(text if text is not None else "").split())
    return out if len(out) <= limit else out[: limit - 1] + "…"


def _loads(text: Any, default: Any) -> Any:
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def norm(text: str) -> str:
    from .chat_actions import fold

    return fold(re.sub(r"[^\w\s#/]", " ", str(text or "")))


# --- the database --------------------------------------------------------------------------


class QuestionBook:
    """The two tables of migration 23 in the hub's database. Opens the file per call; never
    migrates (the store does)."""

    def __init__(self, hub_db_path: str | Path) -> None:
        self.path = Path(hub_db_path)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _row(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        q = dict(row)
        q["answers"] = _loads(q["answers_json"], [])
        q["action"] = _loads(q["action_json"], None)
        q["effect"] = _loads(q["effect_json"], None)
        q["things"] = [dict(t) for t in conn.execute(
            "SELECT kind, ref, code FROM assistant_question_thing WHERE question_id = ? ORDER BY rowid",
            (q["id"],))]
        return q

    def add(self, *, text: str, answers: list[str], allow_other: bool, confirms: int | None,
            action: dict[str, Any] | None, things: list[dict[str, Any]], source: str,
            job_id: int | None) -> dict[str, Any]:
        at = now_iso()
        parts = [t["ref"] for t in things if t["kind"] == "part"]
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO assistant_question (created_at, source, job_id, text, norm, things_key, "
                "answers_json, allow_other, confirms, action_json, part_id, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (at, source, job_id, text, norm(text), things_key(things), _dumps(answers),
                 int(allow_other), confirms, _dumps(action) if action else "",
                 parts[0] if len(parts) == 1 else None, at),
            )
            qid = int(cur.lastrowid)
            conn.executemany(
                "INSERT OR IGNORE INTO assistant_question_thing (question_id, kind, ref, code) VALUES (?, ?, ?, ?)",
                [(qid, t["kind"], int(t["ref"]), t.get("code") or "") for t in things],
            )
            return self._row(conn, conn.execute("SELECT * FROM assistant_question WHERE id = ?", (qid,)).fetchone())

    def get(self, qid: int) -> dict[str, Any]:
        """KeyError when unknown."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM assistant_question WHERE id = ?", (qid,)).fetchone()
            if row is None:
                raise KeyError(qid)
            return self._row(conn, row)

    def rows(self, status: str | None = "open", *, since: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM assistant_question WHERE 1 = 1", []
        if status:
            sql += " AND status = ?"
            args.append(status)
        if since:
            sql += " AND COALESCE(answered_at, updated_at) >= ?"
            args.append(since)
        order = " ORDER BY id ASC" if status == "open" else " ORDER BY COALESCE(answered_at, updated_at) DESC, id DESC"
        with self._conn() as conn:
            return [self._row(conn, r) for r in conn.execute(sql + order + " LIMIT ?", (*args, limit))]

    def same(self, text: str, things: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Earlier questions with the same words about the same things, newest first."""
        with self._conn() as conn:
            return [self._row(conn, r) for r in conn.execute(
                "SELECT * FROM assistant_question WHERE norm = ? AND things_key = ? ORDER BY id DESC",
                (norm(text), things_key(things)))]

    def count_open(self) -> int:
        with self._conn() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM assistant_question WHERE status = 'open'").fetchone()[0])

    def about(self, kind: str, ref: int, *, limit: int = 10) -> list[dict[str, Any]]:
        """Questions about one thing, open and answered, newest first."""
        with self._conn() as conn:
            return [self._row(conn, r) for r in conn.execute(
                "SELECT q.* FROM assistant_question q JOIN assistant_question_thing t ON t.question_id = q.id "
                "WHERE t.kind = ? AND t.ref = ? AND q.status IN ('open', 'answered') ORDER BY q.id DESC LIMIT ?",
                (kind, int(ref), limit))]

    def move(self, qid: int, expect: str, **fields: Any) -> bool:
        """Change a question that is in state `expect` (no history). False when it was not."""
        fields["updated_at"] = now_iso()
        for key in ("effect", "action"):
            if key in fields:
                fields[f"{key}_json"] = _dumps(fields.pop(key)) if fields[key] is not None else ""
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self._conn() as conn:
            cur = conn.execute(f"UPDATE assistant_question SET {sets} WHERE id = ? AND status = ?",  # noqa: S608
                               (*fields.values(), qid, expect))
            return cur.rowcount == 1

    def answer(self, qid: int, *, text: str, index: int | None, effect: dict[str, Any], batch: str,
               reason: str) -> bool:
        """open → answered, with ONE history row (actor person) in `batch`. False when the question
        was no longer open."""
        at = now_iso()
        with self._conn() as conn:
            before = conn.execute("SELECT * FROM assistant_question WHERE id = ?", (qid,)).fetchone()
            if before is None or before["status"] != "open":
                return False
            conn.execute(
                "UPDATE assistant_question SET status = 'answered', answer = ?, answer_index = ?, answered_at = ?, "
                "answered_by = 'person', batch = ?, effect_json = ?, updated_at = ? WHERE id = ?",
                (text, index, at, batch, _dumps(effect), at, qid),
            )
            after = conn.execute("SELECT * FROM assistant_question WHERE id = ?", (qid,)).fetchone()
            conn.execute(
                "INSERT INTO history (actor, entity, entity_id, before_json, after_json, reason, batch, op) "
                "VALUES ('person', 'assistant_question', ?, ?, ?, ?, ?, 'update')",
                (qid, json.dumps(dict(before), ensure_ascii=False), json.dumps(dict(after), ensure_ascii=False),
                 reason, batch),
            )
            return True

    def set_effect(self, qid: int, effect: dict[str, Any]) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE assistant_question SET effect_json = ? WHERE id = ?", (_dumps(effect), qid))


def things_key(things: list[dict[str, Any]]) -> str:
    return ",".join(sorted({f"{t['kind']}:{int(t['ref'])}" for t in things}))


# --- what the functions need ---------------------------------------------------------------


@dataclass
class Deps:
    """The objects of the hub a question touches. Every field but the store and the database may
    be None; what needs it then says so."""

    store: Any
    hub_db_path: Any
    queue: Any = None  # IntakeQueue
    proposals: Any = None  # ProposalStore
    job_board: Callable[[], Any] | None = None
    reviewer: Callable[[], Any] | None = None  # -> ProposalReviewer ("analyse again")
    wake: Callable[[str], Awaitable[dict[str, Any]]] | None = None
    extra: dict[str, Any] = field(default_factory=dict)  # what the chat's action kinds use (`job_deps`)

    @property
    def book(self) -> QuestionBook:
        return QuestionBook(self.hub_db_path)

    @classmethod
    def from_extra(cls, store: Any, hub_db_path: Any, extra: dict[str, Any] | None) -> Deps:
        extra = dict(extra or {})
        return cls(store=store, hub_db_path=hub_db_path, queue=extra.get("queue"),
                   proposals=extra.get("proposals"), job_board=extra.get("job_board"),
                   reviewer=extra.get("reviewer"), wake=extra.get("wake"), extra=extra)

    def action_context(self, lang: str) -> Any:
        from .chat_actions import ActionContext

        extra = {"queue": self.queue, "proposals": self.proposals, **self.extra}
        return ActionContext(store=self.store, lang=lang, hub_db_path=self.hub_db_path,
                             extra={k: v for k, v in extra.items() if v is not None})


# --- things --------------------------------------------------------------------------------

_PART = re.compile(r"^(?:part\s*)?#(\d+)$", re.IGNORECASE)
_PART_BAG = re.compile(r"^part\s*([Pp]\d+)$", re.IGNORECASE)
_ITEM = re.compile(r"^(?:item|pozycja)\s*#?(\d+)$", re.IGNORECASE)
_ITEM_BAG = re.compile(r"^(?:item\s*)?([Pp]\d+)$", re.IGNORECASE)
_LINE = re.compile(r"^(?:line|linia)\s*#?(\d+)$", re.IGNORECASE)
_BOX = re.compile(r"^(?:box|pudełko|pudelko)\s+(.+)$", re.IGNORECASE)


async def _item(deps: Deps, ref: int) -> Any:
    from .intake.queue import IntakeError

    if deps.queue is None:
        return None
    try:
        item = await deps.queue.get(int(ref))
        if item.parent_id is not None:
            item = await deps.queue.get(item.parent_id)
        return item
    except IntakeError:
        return None


async def _line(deps: Deps, ref: int) -> Any:
    from .intake.proposals import ProposalError

    if deps.proposals is None:
        return None
    try:
        return await deps.proposals.get(int(ref))
    except ProposalError:
        return None


async def _part(deps: Deps, ref: int) -> Any:
    from .store import StoreError

    try:
        return await deps.store.get_part(int(ref), full=False)
    except StoreError:
        return None


async def _box(deps: Deps, ref: int) -> Any:
    from .store import StoreError

    try:
        return next((loc for loc in await deps.store.list_locations() if loc.id == int(ref)), None)
    except StoreError:
        return None


async def resolve(deps: Deps, wanted: str) -> dict[str, Any]:
    """One thing from the assistant's words: {kind, ref, code}. QuestionError 400 when unknown."""
    from .chat_actions import ActionError, find_location, resolve_part

    text = " ".join(str(wanted or "").split())
    ctx = deps.action_context("pl")
    if m := _LINE.match(text):
        line = await _line(deps, int(m[1]))
        if line is None:
            raise QuestionError(400, f"Nie ma linii ani propozycji „{_clean(text, 30)}”.")
        return {"kind": "line", "ref": line.id, "code": f"line {line.id}"}
    if m := _ITEM.match(text):
        item = await _item(deps, int(m[1]))
        if item is None:
            raise QuestionError(400, f"Nie ma w kolejce pozycji „{_clean(text, 30)}”.")
        return {"kind": "item", "ref": item.id, "code": item.label or f"item {item.id}"}
    if (m := _ITEM_BAG.match(text)) and not _PART_BAG.match(text):
        explicit = text.lower().startswith("item")
        if deps.queue is not None:
            item = await deps.queue.get_by_label(m[1].upper())
            if item is not None:
                item = await _item(deps, item.id)
            # A bare P number of an approved thing is its part's bag now: fall through to the part.
            if item is not None and (explicit or item.status in ALIVE_ITEM):
                return {"kind": "item", "ref": item.id, "code": item.label or f"item {item.id}"}
        if explicit:
            raise QuestionError(400, f"Nie ma w kolejce rzeczy „{_clean(text, 30)}”.")
    if m := _BOX.match(text):
        try:
            loc = find_location(ctx, await deps.store.list_locations(), m[1].strip(), "box")
        except ActionError as exc:
            raise QuestionError(400, str(exc)) from None
        return {"kind": "box", "ref": loc.id, "code": loc.code}
    m = _PART.match(text) or _PART_BAG.match(text)
    try:
        part = await resolve_part(ctx, m[1] if m and m[1].upper().startswith("P") else (f"#{m[1]}" if m else text))
    except ActionError:
        raise QuestionError(400, (
            f"Nie wiem, czego dotyczy „{_clean(text, 40)}”. Podaj: „P1193” albo „item 842” (rzecz w kolejce), "
            "„#126” (część), „line 10231” (linia zamówienia), „box M19/07” (pudełko).")) from None
    return {"kind": "part", "ref": part.id, "code": f"#{part.id}"}


async def alive(deps: Deps, thing: dict[str, Any]) -> str:
    """'' = still waits; 'done' = resolved (approved, rejected); 'gone' = deleted or unreadable."""
    kind, ref = thing["kind"], int(thing["ref"])
    if kind == "item":
        if deps.queue is None:
            return ""
        item = await _item(deps, ref)
        return "gone" if item is None else "" if item.status in ALIVE_ITEM else "done"
    if kind == "line":
        if deps.proposals is None:
            return ""
        line = await _line(deps, ref)
        return "gone" if line is None else "" if line.status == "pending" else "done"
    if kind == "part":
        return "" if await _part(deps, ref) is not None else "gone"
    if kind == "box":
        return "" if await _box(deps, ref) is not None else "gone"
    return "gone"


async def thing_view(deps: Deps, thing: dict[str, Any], lang: str) -> dict[str, Any]:
    from .chat_actions import part_label

    kind, ref, code = thing["kind"], int(thing["ref"]), thing.get("code") or ""
    out = {"kind": kind, "id": ref, "code": code, "label": code, "href": "", "gone": False}
    state = await alive(deps, thing)
    out["gone"] = bool(state)
    if kind == "item":
        item = await _item(deps, ref)
        out["href"] = f"#/add/item/{ref}"
        if item is not None:
            name = ""
            if deps.proposals is not None:
                waiting = await deps.proposals.list(item_id=item.id, status="pending", limit=1)
                name = waiting[0].payload.get("name") if waiting else ""
            name = name or (item.payload_text or "").split("\n")[0]
            out["label"] = _clean(f"{item.label or code}" + (f" · {name}" if name else ""), 70)
    elif kind == "line":
        line = await _line(deps, ref)
        if line is not None:
            out["href"] = f"#/add/orders/{line.item_id}"
            out["label"] = _clean(f"{_t(lang, 'linia', 'line')} {ref} · {line.payload.get('name') or ''}", 70)
    elif kind == "part":
        part = await _part(deps, ref)
        out["href"] = f"#/part/{ref}"
        if part is not None:
            out["label"] = _clean(part_label(part), 70)
    elif kind == "box":
        from .store import StoreError

        try:
            locs = {loc.id: loc for loc in await deps.store.list_locations()}
        except StoreError:
            locs = {}
        loc = locs.get(ref)
        if loc is not None:
            parent = locs.get(loc.parent_id)
            out["href"] = (f"#/box/{parent.id}?hl={loc.id}" if parent is not None and parent.layout
                           else f"#/box/{loc.id}")
            out["label"] = _clean(f"{loc.code} · {loc.name}", 70)
    return out


# --- asking (the MCP tool) -----------------------------------------------------------------


def _action_things(params: dict[str, Any]) -> list[str]:
    """The things a change names, as words for `resolve` (duplicates of `about` are dropped later)."""
    wanted: list[str] = []
    if params.get("part") not in (None, ""):
        wanted.append(str(params["part"]))
    if params.get("line") not in (None, ""):
        wanted.append(f"line {params['line']}")
    elif params.get("item") not in (None, ""):
        wanted.append(str(params["item"]))
    return wanted


async def ask(deps: Deps, *, question: str, answers: list[str], about: list[str], allow_other: bool = False,
              confirms: int = -1, action: dict[str, Any] | None = None, job_id: int = 0,
              source: str | None = None) -> dict[str, Any]:
    """Store a question. Returns it; QuestionError (400/409) with a plain reason otherwise."""
    from .chat_actions import REGISTRY, ActionError
    from .store import StoreError

    text = _clean(question, TEXT_MAX + 1)
    if not text:
        raise QuestionError(400, "Puste pytanie.")
    if len(text) > TEXT_MAX:
        raise QuestionError(400, f"Pytanie dłuższe niż {TEXT_MAX} znaków — zapytaj krócej.")
    if action is not None and not isinstance(action, dict):
        raise QuestionError(400, "„action” ma być obiektem: {\"kind\": …, parametry}.")
    if action and not answers:
        answers = ["Tak", "Nie"]
    if not isinstance(answers, list):
        raise QuestionError(400, "„answers” ma być listą odpowiedzi.")
    answers = [_clean(a, ANSWER_MAX + 1) for a in answers]
    if not ANSWERS_MIN <= len(answers) <= ANSWERS_MAX or any(not a for a in answers):
        raise QuestionError(400, f"Podaj od {ANSWERS_MIN} do {ANSWERS_MAX} niepustych odpowiedzi.")
    if any(len(a) > ANSWER_MAX for a in answers):
        raise QuestionError(400, f"Odpowiedź dłuższa niż {ANSWER_MAX} znaków — skróć ją.")
    if len({norm(a) for a in answers}) != len(answers):
        raise QuestionError(400, "Odpowiedzi muszą się różnić.")
    if isinstance(confirms, bool) or not isinstance(confirms, int) or not -1 <= confirms < len(answers):
        raise QuestionError(400, f"„confirms” to numer odpowiedzi od 0 do {len(answers) - 1} albo -1.")
    if not isinstance(about, list):
        raise QuestionError(400, "„about” ma być listą rzeczy (np. „P1193”, „#126”).")
    stored_action: dict[str, Any] | None = None
    if action:
        if len(answers) != 2 or allow_other or confirms != -1:
            raise QuestionError(400, "Pytanie ze zmianą to proste tak/nie: dwie odpowiedzi (pierwsza wykonuje "
                                     "zmianę), bez „inne…” i bez „confirms”.")
        kind_name = str(action.get("kind") or "")
        if kind_name not in ACTION_KINDS:
            raise QuestionError(400, f"Ta zmiana nie może być w pytaniu. Dozwolone: {', '.join(ACTION_KINDS)}.")
        kind = REGISTRY[kind_name]
        raw = {k: v for k, v in action.items() if k != "kind" and v is not None}
        foreign = sorted(set(raw) - set(kind.params))
        if foreign:
            raise QuestionError(400, f"Parametry {', '.join(foreign)} nie należą do „{kind_name}” "
                                     f"(ma: {', '.join(kind.params)}).")
        missing = [k for k in kind.required if raw.get(k) in (None, "")]
        if missing:
            raise QuestionError(400, f"Brakuje parametrów zmiany: {', '.join(missing)}.")
        try:
            checked = await kind.check(deps.action_context("pl"), raw)
        except (ActionError, StoreError) as exc:
            raise QuestionError(409, f"Tej zmiany nie da się teraz zaproponować: {exc}") from exc
        stored_action = {"kind": kind_name, "params": checked.params, "title": checked.title,
                         "lines": [_clean(line, 200) for line in checked.lines]}
        about = [*about, *_action_things(checked.params)]
    if not about:
        raise QuestionError(400, "„about”: podaj rzeczy, których dotyczy pytanie (np. „P1193”, „#126”).")
    if len(about) > THINGS_MAX:
        raise QuestionError(400, f"Najwyżej {THINGS_MAX} rzeczy w jednym pytaniu.")
    things: list[dict[str, Any]] = []
    for wanted in about:
        thing = await resolve(deps, str(wanted))
        if any(t["kind"] == thing["kind"] and t["ref"] == thing["ref"] for t in things):
            continue
        state = await alive(deps, thing)
        if state:
            raise QuestionError(409, f"{thing['code']} już nie czeka na człowieka "
                                     f"({'załatwione' if state == 'done' else 'nie ma tego'}) — nie pytaj o to.")
        things.append(thing)
    book = deps.book
    for earlier in book.same(text, things):
        if earlier["status"] == "open":
            raise QuestionError(409, f"Takie pytanie o te same rzeczy już czeka na odpowiedź (#{earlier['id']}).")
        if earlier["status"] == "answered":
            raise QuestionError(409, (
                f"Na to pytanie już odpowiedziano (#{earlier['id']}, {str(earlier['answered_at'])[:10]}): "
                f"„{earlier['answer']}”. Użyj tej odpowiedzi, nie pytaj drugi raz."))
        if earlier["status"] == "withdrawn" and earlier["withdrawn_reason"] == "person":
            raise QuestionError(409, (
                f"Człowiek pominął to pytanie (#{earlier['id']}). Nie pytaj ponownie — zdecyduj sam "
                "albo zostaw needs_review z notatką."))
    if book.count_open() >= OPEN_MAX:
        raise QuestionError(409, f"Czeka już {OPEN_MAX} pytań — najpierw niech człowiek na nie odpowie.")
    return book.add(text=text, answers=answers, allow_other=bool(allow_other),
                    confirms=None if confirms < 0 else confirms, action=stored_action, things=things,
                    source=source or SOURCE.get(), job_id=job_id or None)


def asked_text(q: dict[str, Any]) -> str:
    """What the tool tells the assistant after a question is stored."""
    codes = [t["code"] for t in q["things"]]
    shown = ", ".join(codes[:6]) + (f" i {len(codes) - 6} innych" if len(codes) > 6 else "")
    kinds = {t["kind"] for t in q["things"]}
    if q["action"]:
        how = ("Gdy człowiek odpowie „" + q["answers"][0] + "”, hub sam wykona zmianę „"
               + q["action"]["title"] + "”; nic więcej nie rób w tej sprawie.")
    else:
        hows = []
        if "item" in kinds:
            hows.append("rzecz z kolejki: odpowiedź trafi do jej notatki i rzecz wróci do rozpoznania")
        if "part" in kinds:
            hows.append("część: przyjdzie zlecenie review z odpowiedzią jako notatką; part_details też ją pokaże")
        if "line" in kinds:
            hows.append("linia zamówienia: odpowiedź trafi do notatki linii")
        if "box" in kinds:
            hows.append("pudełko: odpowiedź zapisana; ask_question o to samo ją poda")
        how = "Odpowiedź dostaniesz przy następnym przebiegu (" + "; ".join(hows) + ")."
    return (f"Pytanie #{q['id']} czeka na odpowiedź człowieka ({shown}). Nie czekaj na nią — dokończ "
            f"zlecenie tym, co pewne. {how}")


# --- lazy withdrawal and expiry ------------------------------------------------------------


async def sweep(deps: Deps, *, force: bool = False, lang: str = "pl") -> None:
    """Withdraw questions whose things are all done or gone, expire old ones, re-check a change
    (`force` only: it reads the inventory), retry answers waiting for a job lock. Never raises."""
    from .chat_actions import ActionError, lookup_kind
    from .store import StoreError

    key = str(deps.hub_db_path)
    now = time.monotonic()
    if not force and now - _last_sweep.get(key, -1e9) < SWEEP_EVERY_S:
        return
    _last_sweep[key] = now
    book = deps.book
    limit = now_iso(datetime.now(UTC) - timedelta(days=EXPIRE_DAYS))
    try:
        for q in book.rows("open"):
            if q["created_at"] < limit:
                book.move(q["id"], "open", status="expired")
                continue
            states = [await alive(deps, t) for t in q["things"]]
            if states and all(states):
                book.move(q["id"], "open", status="withdrawn",
                          withdrawn_reason="done" if "done" in states else "gone")
                continue
            if force and q["action"]:
                kind = lookup_kind(q["action"]["kind"])
                try:
                    if kind is None:
                        raise ActionError("unknown kind")
                    await kind.check(deps.action_context(lang), dict(q["action"]["params"]))
                except (ActionError, StoreError) as exc:
                    book.move(q["id"], "open", status="withdrawn", withdrawn_reason="stale",
                              effect={"state": "failed", "text": str(exc)})
        for q in book.rows("answered", since=now_iso(datetime.now(UTC) - timedelta(days=1))):
            effect = q["effect"] or {}
            if effect.get("state") == "waiting":
                await _retry_waiting(deps, q, effect)
    except Exception:  # noqa: BLE001 — reading the questions must never fail because of the sweep
        logger.exception("Questions: the sweep failed")


# --- answering -----------------------------------------------------------------------------


def answer_note(q: dict[str, Any], text: str, thing: dict[str, Any] | None = None) -> str:
    note = f"Odpowiedź człowieka na pytanie asystenta: „{q['text']}” → „{text}”"
    others = [t["code"] for t in q["things"] if thing is None or (t["kind"], t["ref"]) != (thing["kind"], thing["ref"])]
    if len(q["things"]) > 1 and others:
        note += " (pytanie dotyczyło razem: " + ", ".join(others[:20]) + ("…" if len(others) > 20 else "") + ")"
    return note


async def _wake(deps: Deps, kind: str) -> None:
    if deps.wake is None:
        return
    try:
        await deps.wake(kind)
    except Exception as exc:  # noqa: BLE001 — the job is saved; the schedule picks it up
        logger.info("Questions: the assistant did not start at once (%s)", exc)


async def _ask_review(deps: Deps, part_id: int, note: str) -> str:
    """'done' (queued) | 'waiting' (the assistant holds a review of this part now)."""
    from . import assistant_jobs as aj

    board = deps.job_board()
    if aj.job_lock(board, "review", part_id) is not None:
        return "waiting"
    for job in board.open("review"):  # a waiting note is replaced by ask_review: keep it in the new one
        if job["payload"].get("part_ids") == [part_id] and job["payload"].get("note"):
            note = f"{job['payload']['note'].strip()}\n\n{note}"
    await aj.ask_review(board, deps.store, part_id, note[-NOTE_MAX:])
    return "done"


async def _retry_waiting(deps: Deps, q: dict[str, Any], effect: dict[str, Any]) -> None:
    if deps.job_board is None:
        return
    changed = False
    for row in effect.get("things") or []:
        if row.get("state") == "waiting" and row.get("kind") == "part":
            try:
                state = await _ask_review(deps, int(row["ref"]), answer_note(q, q["answer"] or "", row))
            except Exception:  # noqa: BLE001 — tried again at the next sweep
                logger.info("Questions: a waiting answer could not be queued yet", exc_info=True)
                continue
            if state == "done":
                row["state"], changed = "done", True
    if changed:
        if not any(r.get("state") == "waiting" for r in effect.get("things") or []):
            effect["state"] = "done"
        book = deps.book
        book.set_effect(q["id"], effect)
        if effect["state"] == "done":
            await _wake(deps, "review")


async def deliver(deps: Deps, q: dict[str, Any], text: str, index: int | None, lang: str) -> dict[str, Any]:
    """What an answer without a change does for each thing (docs §5). Returns the effect."""
    confirmed = index is not None and q["confirms"] is not None and index == q["confirms"]
    rows: list[dict[str, Any]] = []
    wakes: set[str] = set()
    for thing in q["things"]:
        row = {"kind": thing["kind"], "ref": thing["ref"], "code": thing["code"], "state": "recorded"}
        rows.append(row)
        if confirmed or await alive(deps, thing):
            continue
        note = answer_note(q, text, thing)
        try:
            if thing["kind"] == "item" and deps.queue is not None:
                item = await _item(deps, thing["ref"])
                if item.kind == "order":  # an order is not recognised again (the chat refuses it too)
                    continue
                waiting = (await deps.proposals.list(item_id=item.id, status="pending", limit=500)
                           if deps.proposals is not None else [])
                if waiting and deps.reviewer is not None:
                    await deps.reviewer().reanalyse(item.id, note)
                    row["state"], row["did"] = "done", "reanalyse"
                    wakes.add("recognize")
                elif not waiting and not item.recognize_requested_at:
                    await deps.queue.append_note(item.id, note)
                    await deps.queue.request_recognition(item.id, wanted=True)
                    row["state"], row["did"] = "done", "recognize"
                    wakes.add("recognize")
                else:
                    await deps.queue.append_note(item.id, note)
                    row["state"], row["did"] = "done", "note"
            elif thing["kind"] == "line" and deps.proposals is not None:
                line = await _line(deps, thing["ref"])
                old = str(line.payload.get("note") or "").strip()
                await deps.proposals.edit(line.id, {"note": f"{old}\n{note}".strip()[-1000:]})
                row["state"], row["did"] = "done", "note"
            elif thing["kind"] == "part" and deps.job_board is not None:
                row["state"] = await _ask_review(deps, int(thing["ref"]), note)
                row["did"] = "review"
                if row["state"] == "done":
                    wakes.add("review")
        except Exception as exc:  # noqa: BLE001 — one thing failing must not lose the answer
            logger.warning("Questions: delivering answer #%s to %s failed: %s", q["id"], thing["code"], exc)
            row["state"], row["error"] = "failed", str(exc)
    for kind in sorted(wakes):
        await _wake(deps, kind)
    did = {r.get("did") for r in rows if r["state"] == "done"}
    if confirmed:
        sentence = _t(lang, "Zapisane. Propozycja asystenta zostaje do zatwierdzenia.",
                      "Saved. The assistant's proposal stays for approval.")
    elif "reanalyse" in did or "recognize" in did:
        sentence = _t(lang, "Zapisane. Rzecz wróciła do rozpoznania z Twoją odpowiedzią.",
                      "Saved. The thing is back in recognition with your answer.")
    elif "review" in did:
        sentence = _t(lang, "Zapisane. Asystent przeanalizuje część jeszcze raz z Twoją odpowiedzią.",
                      "Saved. The assistant will look at the part again with your answer.")
    elif any(r["state"] == "waiting" for r in rows):
        sentence = _t(lang, "Zapisane. Asystent właśnie pracuje nad tą częścią — odpowiedź dostanie zaraz potem.",
                      "Saved. The assistant is working on this part now — it gets the answer right after.")
    elif "note" in did:
        sentence = _t(lang, "Zapisane. Odpowiedź czeka w notatce na najbliższy przebieg asystenta.",
                      "Saved. The answer waits in the note for the assistant's next run.")
    else:
        sentence = _t(lang, "Zapisane.", "Saved.")
    state = ("waiting" if any(r["state"] == "waiting" for r in rows)
             else "done" if did else "recorded")
    return {"state": state, "text": sentence, "things": rows}


def _claim(deps: Deps, qid: int) -> None:
    key = (str(deps.hub_db_path), qid)
    if key in _busy:
        raise QuestionError(409, "Ta odpowiedź właśnie się zapisuje.")
    _busy.add(key)


def _release(deps: Deps, qid: int) -> None:
    _busy.discard((str(deps.hub_db_path), qid))


def _get(deps: Deps, qid: int) -> dict[str, Any]:
    try:
        return deps.book.get(qid)
    except KeyError:
        raise QuestionError(404, "Nie ma takiego pytania.") from None


_NOT_OPEN = {"answered": "Na to pytanie już odpowiedziano.", "withdrawn": "To pytanie zostało wycofane.",
             "expired": "To pytanie wygasło."}


async def answer(deps: Deps, qid: int, *, choice: Any = None, other: Any = None, lang: str = "pl") -> dict[str, Any]:
    """The person's answer (a button or the "other…" text). Returns the question as it is now."""
    from .chat_actions import ActionError, Result, lookup_kind
    from .store import StoreError, StoreNotFound, one_action

    q = _get(deps, qid)
    if q["status"] != "open":
        raise QuestionError(409, _NOT_OPEN.get(q["status"], "To pytanie nie czeka na odpowiedź."))
    if other is not None and choice is not None:
        raise QuestionError(400, "Podaj „choice” albo „other”, nie oba.")
    if other is not None:
        if not q["allow_other"]:
            raise QuestionError(400, "To pytanie ma tylko gotowe odpowiedzi.")
        text = " ".join(str(other).split())
        if not text:
            raise QuestionError(400, "Pusta odpowiedź.")
        if len(text) > OTHER_MAX:
            raise QuestionError(400, f"Odpowiedź dłuższa niż {OTHER_MAX} znaków.")
        index = None
    else:
        if isinstance(choice, bool) or not isinstance(choice, int) or not 0 <= choice < len(q["answers"]):
            raise QuestionError(400, f"„choice” to numer odpowiedzi od 0 do {len(q['answers']) - 1}.")
        index, text = choice, q["answers"][choice]
    reason = f"odpowiedź na pytanie asystenta #{qid}"
    if q["action"] and index == 0 and q["action"].get("reason"):
        reason = str(q["action"]["reason"])  # an external agent's proposal: the History names who made it
    _claim(deps, qid)
    try:
        if q["action"] and index == 0:
            kind = lookup_kind(q["action"]["kind"])
            ctx = deps.action_context(lang)
            failure: str | None = None
            result = Result("")
            # An external agent's proposal says in the History who proposed it (stored with the change).
            with one_action(str(q["action"].get("reason") or "")) as batch:
                try:
                    if kind is None:
                        raise ActionError(_t(lang, "Nieznany rodzaj zmiany.", "Unknown kind of change."))
                    checked = await kind.check(ctx, dict(q["action"]["params"]))
                    result = await kind.execute(ctx, checked.params)
                except (ActionError, StoreError) as exc:
                    failure = str(exc)
                except Exception:  # noqa: BLE001 — the kind's own errors (warsztat_edit…) and bugs
                    logger.exception("Questions: the change of #%s failed", qid)
                    failure = _t(lang, "Nie udało się (błąd wewnętrzny huba).", "It did not work (an internal hub error).")
                if failure is None:
                    effect = {"state": "done", "text": result.text, "handle": result.handle}
                    if not deps.book.answer(qid, text=text, index=index, effect=effect, batch=batch, reason=reason):
                        failure = _t(lang, "Na to pytanie już odpowiedziano.", "This question has already been answered.")
            if failure is not None:
                try:
                    await deps.store.undo(batch)
                except StoreNotFound:
                    pass  # nothing was written
                except StoreError:
                    logger.exception("Questions: rollback of %s failed", batch)
                deps.book.move(qid, "open", status="withdrawn", withdrawn_reason="stale",
                               effect={"state": "failed", "text": failure})
        else:
            if q["action"]:
                effect = {"state": "recorded", "text": _t(lang, "Zapisane — nic nie zmieniam.", "Saved — nothing changes.")}
            else:
                effect = await deliver(deps, q, text, index, lang)
            if not deps.book.answer(qid, text=text, index=index, effect=effect, batch=uuid.uuid4().hex[:12],
                                    reason=reason):
                raise QuestionError(409, "Na to pytanie już odpowiedziano.")
    finally:
        _release(deps, qid)
    return _get(deps, qid)


async def dismiss(deps: Deps, qid: int) -> dict[str, Any]:
    q = _get(deps, qid)
    if q["status"] != "open" or not deps.book.move(qid, "open", status="withdrawn", withdrawn_reason="person"):
        raise QuestionError(409, _NOT_OPEN.get(q["status"], "To pytanie nie czeka na odpowiedź."))
    return _get(deps, qid)


def can_undo(q: dict[str, Any]) -> bool:
    from .chat_actions import lookup_kind

    kind = lookup_kind((q.get("action") or {}).get("kind", ""))
    return (q["status"] == "answered" and bool(q["action"]) and q["answer_index"] == 0 and bool(q["batch"])
            and (q["effect"] or {}).get("state") == "done" and kind is not None and kind.can_undo)


async def undo(deps: Deps, qid: int, lang: str = "pl") -> dict[str, Any]:
    """Undo the change of a "Yes" and open the question again."""
    from .chat_actions import ActionError, lookup_kind
    from .store import StoreNotFound, StoreRefused

    q = _get(deps, qid)
    if not can_undo(q):
        raise QuestionError(409, _t(lang, "Tego nie da się cofnąć.", "This cannot be undone."))
    kind = lookup_kind(q["action"]["kind"])
    _claim(deps, qid)
    try:
        card = {"batch": q["batch"], "handle": (q["effect"] or {}).get("handle"), "params": q["action"]["params"]}
        try:
            await kind.undo(deps.action_context(lang), card)
        except (StoreRefused, StoreNotFound, ActionError) as exc:
            raise QuestionError(409, str(exc)) from exc
        if _get(deps, qid)["status"] == "answered":
            # A queue kind keeps its change outside the history: only the answer is left in the batch.
            try:
                await deps.store.undo(q["batch"])
            except (StoreRefused, StoreNotFound):
                deps.book.move(qid, "answered", status="open", answer=None, answer_index=None, answered_at=None,
                               answered_by=None, batch="", effect=None)
    finally:
        _release(deps, qid)
    return _get(deps, qid)


# --- views ---------------------------------------------------------------------------------


def origin_of(deps: Deps, q: dict[str, Any]) -> dict[str, Any] | None:
    """Who asked, when it was an external agent (source `ext:<key id>`): {"kind": "external", "name",
    "prefix"}; None for the hub's own assistant."""
    source = str(q.get("source") or "")
    if not source.startswith("ext:"):
        return None
    from .agent_keys import AgentKeys

    try:
        key = AgentKeys(deps.hub_db_path).get(int(source[4:]))
    except (ValueError, sqlite3.Error):
        key = None
    return {"kind": "external", "name": key["name"] if key else "agent zewnętrzny",
            "prefix": key["prefix"] if key else ""}


async def view(deps: Deps, q: dict[str, Any], lang: str = "pl") -> dict[str, Any]:
    action = None
    if q["action"]:
        action = {"kind": q["action"]["kind"], "title": q["action"]["title"], "lines": list(q["action"]["lines"])}
        if q["status"] == "open" and lang == "en":
            from .chat_actions import ActionError, lookup_kind
            from .store import StoreError

            try:  # the card in the asked language (built by the hub, never by the model)
                checked = await lookup_kind(q["action"]["kind"]).check(deps.action_context(lang), dict(q["action"]["params"]))
                action.update(title=checked.title, lines=[_clean(line, 200) for line in checked.lines])
            except (ActionError, StoreError, KeyError, AttributeError):
                pass
    effect = q["effect"]
    return {
        "id": q["id"], "created_at": q["created_at"], "source": q["source"], "job_id": q["job_id"],
        "origin": origin_of(deps, q),
        "text": q["text"], "answers": list(q["answers"]), "allow_other": bool(q["allow_other"]),
        "confirms": q["confirms"], "status": q["status"],
        "answer": q["answer"], "answer_index": q["answer_index"], "answered_at": q["answered_at"],
        "withdrawn_reason": q["withdrawn_reason"],
        "things": [await thing_view(deps, t, lang) for t in q["things"]],
        "collective": len(q["things"]) > 1,
        "action": action,
        "effect": None if not effect else {"state": effect.get("state", ""), "text": effect.get("text", "")},
        "can_undo": can_undo(q),
    }


async def listing(deps: Deps, status: str = "open", lang: str = "pl", limit: int = 50, *,
                  skip_fixes: bool = False) -> list[dict[str, Any]]:
    """`skip_fixes`: leave out external agents' card fixes (the hub2 chat shows them elsewhere, P9.5)."""
    await sweep(deps, force=True, lang=lang)
    book = deps.book
    since = now_iso(datetime.now(UTC) - timedelta(days=ANSWERED_DAYS))
    if skip_fixes:
        from .fix_proposals import is_fix

        rows = [q for q in book.rows(None if status == "all" else status, since=since if status == "answered" else None,
                                     limit=1000) if not is_fix(q)][:limit]
    elif status == "open":
        rows = book.rows("open", limit=limit)
    elif status == "answered":
        rows = book.rows("answered", since=since, limit=limit)
    else:
        rows = book.rows(None, limit=limit)
    return [await view(deps, q, lang) for q in rows]


# --- what the assistant and the chat read --------------------------------------------------


def part_lines(book: QuestionBook, part_id: int) -> list[str]:
    """For `part_details`: the person's answers to questions about this part and the open ones."""
    try:
        rows = book.about("part", part_id, limit=10)
    except sqlite3.Error:
        return []
    answered = [q for q in rows if q["status"] == "answered"][:5]
    waiting = [q for q in rows if q["status"] == "open"]
    lines: list[str] = []
    if answered:
        lines.append("Odpowiedzi człowieka na Twoje pytania (mają wagę jego notatki):")
        lines += [f"  #{q['id']} „{q['text']}” → „{q['answer']}” ({str(q['answered_at'])[:10]})" for q in answered]
    if waiting:
        lines.append("Otwarte pytania (czekają na człowieka — nie pytaj drugi raz):")
        lines += [f"  #{q['id']} „{q['text']}”" for q in waiting]
    return lines


def turn_note(book: QuestionBook, limit: int = 300) -> str:
    """One line for the chat's turn note, "" without open questions. Codes only here (stage 8A)."""
    try:
        rows = book.rows("open", limit=50)
    except sqlite3.Error:
        return ""
    if not rows:
        return ""
    bits = []
    for q in rows[:3]:
        codes = [t["code"] for t in q["things"]]
        where = codes[0] + (f" +{len(codes) - 1}" if len(codes) > 1 else "") if codes else ""
        bits.append(f'#{q["id"]} "{_clean(q["text"], 50)}" ({where})')
    out = f"open assistant questions: {len(rows)} — " + "; ".join(bits)
    return out if len(out) <= limit else out[: limit - 1] + "…"
