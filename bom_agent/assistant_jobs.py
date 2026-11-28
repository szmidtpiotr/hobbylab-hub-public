"""The jobs a person can queue for the assistant from a part card — as plain functions.

Two callers share them: the web UI's own endpoints (`web.py`, `pins_api.py`) and the chat's
action cards (`chat_actions.py`: review_part, rate_part, find_datasheet, describe_pins,
suggest_box). Both must queue exactly the same job, so the logic lives here once and takes
its dependencies explicitly (job board, stores, paths) instead of reaching into the app.

The functions do NOT wake the assistant and do not shape an HTTP answer: the caller does
that (the endpoint adds the wake status to its JSON, the chat card puts it in its result
text). `JobError` carries the HTTP status the old endpoints answered with.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from . import assistant_api, kicad
from .store import StoreError

logger = logging.getLogger("bom_agent.assistant_jobs")

REVIEW_NOTE_MAX = 2000


class JobError(Exception):
    """A job cannot be queued; `status` is the HTTP code the old endpoint answers with."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


# --- one open job per thing (P8.8 "simple lock") -----------------------------------------------------
#
# While the assistant has an open job of a kind for a part, the same kind is not queued again
# (409, a readable sentence in `detail` — the frozen old frontend toasts `detail` as it is).
# What counts as "open": state `open` (also a planned one) or `taken`, unless stale:
#   * taken and untouched for RECOVERY_STALE_MIN minutes  — a run that crashed (the same
#     rule recovery always had; `finish_job` / a failed run end the job, so it frees at once);
#   * open and older than OPEN_STALE_H hours (for a planned job: older than its `run_at`) —
#     the assistant is off or never came; the job still waits, but no longer blocks a new ask.
# `review` is the exception: a *waiting* note is replaced by a new one (the card lets the person
# edit it), so only a review the assistant has TAKEN locks.

OPEN_STALE_H = 24

LOCK_LABELS = {  # kind of lock -> "the assistant already has ... "
    "review": "analizę z notatką",
    "rate": "ocenę",
    "datasheet": "szukanie datasheetu",
    "pins": "opis pinów",
}
LOCK_LABELS_EN = {
    "review": "an analysis with a note",
    "rate": "a rating",
    "datasheet": "a datasheet search",
    "pins": "a pin description",
}
_BOARD_KIND = {"review": "review", "datasheet": "enrich", "pins": "pinout"}


def _moment(stamp: Any) -> Any:
    from datetime import UTC, datetime

    try:
        moment = datetime.fromisoformat(str(stamp or "").strip().replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _stale(job: dict[str, Any], open_hours: float | None = OPEN_STALE_H) -> bool:
    """A job that no longer holds a lock: a taken one nobody finished, an open one that waited
    too long. `open_hours=None`: open jobs never go stale (recovery's rule)."""
    from datetime import UTC, datetime, timedelta

    if job["state"] == "taken":
        moment = _moment(job.get("updated_at"))
        return moment is not None and datetime.now(UTC) - moment > timedelta(minutes=RECOVERY_STALE_MIN)
    if job["state"] == "open" and open_hours is not None:
        moment = max(filter(None, (_moment(job.get("created_at")), _moment(job.get("run_at")))), default=None)
        return moment is not None and datetime.now(UTC) - moment > timedelta(hours=open_hours)
    return False


def job_lock(board: Any, kind: str, part_id: int) -> dict[str, Any] | None:
    """The open job of `kind` (a lock name: review | datasheet | pins) for this part, if any:
    `{kind, id, state, since}` (`since` = UTC ISO time it was asked)."""
    for job in board.active(_BOARD_KIND[kind]):
        if "jobs" in job["payload"] or part_id not in (job["payload"].get("part_ids") or []):
            continue
        if kind == "review" and job["state"] != "taken":
            continue
        if _stale(job):
            continue
        return {"kind": kind, "id": job["id"], "state": job["state"], "since": job.get("created_at") or ""}
    return None


async def rating_lock(db: Any, part_id: int) -> dict[str, Any] | None:
    """The open rating request that still holds this part (a request is not a board job: it
    lives in `rating_request`). Stale after OPEN_STALE_H hours, like an open job."""
    from . import rating as rt

    for req in await rt.RatingRequests(db).open():
        if not _rating_stale(req) and part_id in req["part_ids"]:
            return {"kind": "rate", "id": req["id"], "state": "open", "since": req["created_at"]}
    return None


def lock_sentence(lock: dict[str, Any], english: bool = False) -> str:
    """„Asystent już ma to zlecenie: ocenę (od 14:02, zlecenie #12).”"""
    at = _local_hhmm(lock.get("since") or "")
    tail = (f"od {at}, " if at else "") + f"zlecenie #{lock['id']}"
    if english:
        tail = (f"since {at}, " if at else "") + f"job #{lock['id']}"
        return f"The assistant already has this job: {LOCK_LABELS_EN[lock['kind']]} ({tail})."
    return f"Asystent już ma to zlecenie: {LOCK_LABELS[lock['kind']]} ({tail})."


def lock_error(lock: dict[str, Any]) -> JobError:
    return JobError(409, lock_sentence(lock))


async def part_locks(board: Any, db: Any, part_id: int) -> dict[str, dict[str, Any]]:
    """Every lock held on a part, by the card's job names — what the card draws as "w toku od …"."""
    found = {k: job_lock(board, k, part_id) for k in ("review", "datasheet", "pins")}
    found["rate"] = await rating_lock(db, part_id) if db is not None else None
    return {k: v | {"hhmm": _local_hhmm(v["since"])} for k, v in found.items() if v}


# --- re-analyse with a note (review) -----------------------------------------------------


async def ask_review(board: Any, store: Any, part_id: int, note: str) -> dict[str, Any]:
    """Queue a `review` job with the person's note; a second note for the same part
    replaces the waiting one. Returns the job."""
    note = str(note or "").strip()
    if not note:
        raise JobError(400, "Napisz notatkę dla asystenta.")
    if len(note) > REVIEW_NOTE_MAX:
        raise JobError(400, "Notatka dłuższa niż 2000 znaków.")
    try:
        await store.get_part(part_id, full=False)
    except StoreError as exc:
        raise JobError(404, f"Nie ma części #{part_id}") from exc
    held = job_lock(board, "review", part_id)  # the assistant is on it now
    if held is not None:
        raise lock_error(held)
    for job in board.open("review"):  # a second note replaces the waiting one
        if job["payload"].get("part_ids") == [part_id]:
            board.cancel(job["id"])
    return board.create("review", {"part_ids": [part_id], "note": note})


def cancel_review(board: Any, job_id: int) -> dict[str, Any]:
    """Call off an analysis the assistant has not taken yet. Returns the job as it was.
    KeyError: no such job; JobError 400 / 409."""
    job = board.get(job_id)
    if job["kind"] != "review":
        raise JobError(400, "To nie jest zlecenie analizy")
    try:
        board.cancel(job_id)
    except ValueError as exc:
        raise JobError(409, str(exc)) from exc
    return job


# --- rate ------------------------------------------------------------------------------------


async def ask_rating(
    db: Any,
    store: Any,
    scope: str,
    part_ids: list[int] | None,
    wake: Callable[[str], Awaitable[dict[str, Any]]] | None = None,
) -> tuple[dict[str, Any], int]:
    """Queue a rating request (`scope` all | unrated | stale | ids). Returns
    (`{"scope", "total"[, "wake"]}`, request id). `wake` given: the assistant is started now
    (a failure to start is only logged — the request itself is saved).
    `rating.RatingError` is raised as is."""
    from . import rating as rt

    if scope == "ids" and part_ids:
        # Parts already in an open request are not asked again; nothing left = refused.
        ids = [int(i) for i in dict.fromkeys(part_ids)]
        locks = [await rating_lock(db, i) for i in ids]
        if all(locks):
            raise lock_error(locks[0])
        part_ids = [i for i, lock in zip(ids, locks, strict=True) if not lock]
    elif scope in ("all", "unrated", "stale"):
        for req in await rt.RatingRequests(db).open():  # one bulk request of a scope at a time
            if req["scope"] == scope and not _rating_stale(req):
                raise lock_error({"kind": "rate", "id": req["id"], "since": req["created_at"]})
    made, request_id = await rt.RatingRequests(db).create_with_id(store, scope, part_ids)
    logger.info("Ocena: zlecono %s (%s)", made["total"], made["scope"])
    if wake is not None:
        try:
            made = {**made, "wake": await wake("rate")}
        except Exception as exc:  # noqa: BLE001 — the request itself is saved
            logger.info("Ocena: asystent nie ruszył od razu (%s)", exc)
    return made, request_id


def _rating_stale(req: dict[str, Any]) -> bool:
    from datetime import UTC, datetime, timedelta

    moment = _moment(req["created_at"])
    return moment is not None and datetime.now(UTC) - moment > timedelta(hours=OPEN_STALE_H)


async def cancel_rating(db: Any, request_id: int) -> None:
    from . import rating as rt

    await rt.RatingRequests(db).cancel(request_id)


async def rating_waiting(db: Any, request_id: int, part_id: int) -> bool:
    """True while the request is still open and the part has not been rated from it."""
    from . import rating as rt

    return any(r["id"] == request_id and part_id in r["part_ids"] for r in await rt.RatingRequests(db).open())


# --- datasheets --------------------------------------------------------------------------------


async def ask_datasheets(
    board: Any, hub_db_path: Any, store: Any, part_ids: list[int] | None = None
) -> tuple[dict[str, int], list[int]]:
    """Enrich jobs for parts without a datasheet. With `part_ids`: those parts (a button on a
    card — asked even if tried before); without: every part with an MPN and no datasheet,
    minus those in a job or tried within the sweep's retry days. Returns
    (`{"created", "already"}`, ids of the created jobs)."""
    from .assistant import (
        SWEEP_RETRY_DAYS,
        enrich_parts_in_jobs,
        parts_missing_datasheets,
    )

    busy = enrich_parts_in_jobs(hub_db_path, None)
    if part_ids:
        locks = {i: job_lock(board, "datasheet", i) for i in dict.fromkeys(part_ids)}
        if all(locks.values()):  # every asked part already has an open job
            raise lock_error(next(iter(locks.values())))
        ids = [i for i, lock in locks.items() if not lock]
    else:
        tried = enrich_parts_in_jobs(hub_db_path, SWEEP_RETRY_DAYS)
        ids = parts_missing_datasheets(await store.list_parts(), tried | busy)
    # One job per part: the assistant takes `limit` of them per run.
    job_ids = [board.create("enrich", {"part_ids": [part_id], "why": "datasheet"})["id"] for part_id in ids]
    return {"created": len(ids), "already": len(part_ids or []) - len(ids) if part_ids else 0}, job_ids


def datasheet_busy(board: Any, part_id: int) -> bool:
    """The part is already in an open (not stale) enrich job."""
    return job_lock(board, "datasheet", part_id) is not None


# --- pins ------------------------------------------------------------------------------------------


async def use_kicad_symbol(store: Any, kicad_root: Any, part_id: int, symbol: str, by: str) -> dict[str, Any]:
    """The part uses the description of KiCad `symbol`: an existing one with the same symbol
    when there is one (shared), else a new verified one. JobError 404 when KiCad lacks it."""
    existing = [d for d in await store.list_module_defs() if d["kicad_symbol"] == symbol]
    if existing:
        return await store.link_module_def(part_id, existing[0]["id"])
    lib_name, _, name = symbol.partition(":")
    lib = kicad.library(kicad_root)
    described = await asyncio.to_thread(lib.describe, lib_name, name)
    if described is None:
        raise JobError(404, f"Nie ma symbolu {symbol} w zainstalowanych bibliotekach KiCada.")
    described.pop("description", None)
    made = await store.save_module_def(None, {**described, "status": "verified", "verified_by": by})
    return await store.link_module_def(part_id, made["id"])


async def ask_pinout(
    store: Any, board: Any, kicad_root: Any, part_id: int, at: str | None = None
) -> tuple[str, dict[str, Any]]:
    """„Opisz piny”. KiCad first: an exact symbol match is taken at once and no job is made
    → ("kicad", the linked module description). Otherwise a `pinout` job (now, or not before
    `at`) → ("job", job). Store errors are raised as is; JobError 400 for a bad `at`."""
    item = await store.get_part(part_id, full=False)
    lib = kicad.library(kicad_root)
    if lib.installed():
        found = await asyncio.to_thread(lambda: lib.resolve(name=item.name, mpn=item.mpn))
        if found["exact"]:
            symbol = found["candidates"][0]["kicad_symbol"]
            linked = await use_kicad_symbol(store, kicad_root, part_id, symbol, "kicad (exact match)")
            return "kicad", linked
    if at:  # a bad time is a 400 before anything else, locked or not
        from .jobs import _utc

        try:
            _utc(at)
        except ValueError as exc:
            raise JobError(400, str(exc)) from exc
    held = job_lock(board, "pins", part_id)
    if held is not None:
        raise lock_error(held)
    try:
        job = board.create("pinout", {"part_ids": [part_id]}, run_at=at or None)
    except ValueError as exc:
        raise JobError(400, str(exc)) from exc
    return "job", job


def cancel_pinout(board: Any, job_id: int) -> dict[str, Any]:
    """Call off a planned description that has not started. KeyError: no such job;
    JobError 400 / 409."""
    job = board.get(job_id)
    if job["kind"] != "pinout":
        raise JobError(400, "To nie jest zlecenie opisu modułu")
    try:
        return board.cancel(job_id)
    except ValueError as exc:
        raise JobError(409, str(exc)) from exc


# --- recovery analysis (a scrap-board photo) ------------------------------------------------------

RECOVERY_NOTE_MAX = 2000
# A batch the engine took and never closed (a crashed run) must not block the board for good.
RECOVERY_STALE_MIN = 45

ENGINE_ONLY_API = (
    "Zlecenie analizy płytki działa tylko z silnikiem API (Ustawienia → Asystent AI). "
    "Przy silniku na komputerze wpisz w sesji asystenta „/odzysk {photo}”."
)


def _local_hhmm(stamp: str) -> str:
    """UTC ISO time as the person's local HH:MM (empty when unreadable)."""
    from datetime import UTC, datetime

    from .assistant import local_zone

    try:
        moment = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(local_zone()).strftime("%H:%M")


def _recovery_stale(job: dict[str, Any]) -> bool:
    return job["state"] == "taken" and _stale(job, None)


def _recovery_names(job: dict[str, Any], photo: str) -> bool:
    payload = job["payload"]
    return payload.get("photo") == photo or photo in (payload.get("photos") or [])


def recovery_active(board: Any, photo: str) -> dict[str, Any] | None:
    """The job (or the batch) in which this photo is waiting or being analysed, if any."""
    for job in board.active("recovery"):
        if _recovery_names(job, photo) and not _recovery_stale(job):
            return job
    return None


def recovery_refusal(board: Any, photos: Any, photo: str, engine: str) -> JobError | None:
    """Why an analysis of `photo` cannot be ordered — checked without saving anything."""
    from .camera_photos import PID

    if not PID.match(photo or ""):
        return JobError(400, f"Zły numer zdjęcia „{photo}” — oczekiwany np. Z345.")
    meta = photos.meta(photo) if photos is not None else None
    if meta is None:
        return JobError(404, f"Nie ma zdjęcia {photo} w kopii huba.")
    if not meta.get("recovery"):
        return JobError(409, f"{photo} nie jest płytką do odzysku — oznacz je na ekranie zdjęcia.")
    if engine != "api":
        return JobError(409, ENGINE_ONLY_API.format(photo=photo))
    job = recovery_active(board, photo)
    if job is not None:
        at = _local_hhmm(job.get("created_at") or "")
        return JobError(409, f"Analiza {photo} już jest zlecona (zlecenie #{job['id']}{', ' + at if at else ''}).")
    return None


async def ask_recovery(board: Any, photos: Any, photo: str, note: str = "", *, engine: str) -> dict[str, Any]:
    """„Zleć analizę”: queue a `recovery` job for a scrap-board photo. Does not wake the
    assistant (the caller does). JobError 400 / 404 / 409 as `recovery_refusal`; 400 for a
    note over 2000 characters. Returns the job."""
    refusal = recovery_refusal(board, photos, photo, engine)
    if refusal is not None:
        raise refusal
    note = str(note or "").strip()
    if len(note) > RECOVERY_NOTE_MAX:
        raise JobError(400, "Notatka dłuższa niż 2000 znaków.")
    meta = photos.meta(photo) or {}
    described = str((meta.get("recovery") or {}).get("board") or "")[:200]
    return board.create("recovery", {"photo": photo, "board": described, "note": note})


def cancel_recovery(board: Any, job_id: int) -> dict[str, Any]:
    """Call off an analysis the assistant has not taken yet. KeyError: no such job;
    JobError 400 / 409."""
    job = board.get(job_id)
    if job["kind"] != "recovery":
        raise JobError(400, "To nie jest zlecenie analizy płytki")
    try:
        return board.cancel(job_id)
    except ValueError as exc:
        raise JobError(409, str(exc)) from exc


def recovery_latest(board: Any, photo: str) -> dict[str, Any] | None:
    """The newest job the person made for this photo (not the engine's batch), as the card shows
    it: `{id, state, created_at, updated_at, note, answer, cancelled}`. `answer` is the batch's
    closing note (why it failed, or what came of it)."""
    batches = {}
    mine = None
    for job in board.recent(200):  # newest first
        if job["kind"] != "recovery":
            continue
        if "jobs" in job["payload"]:
            batches[job["id"]] = job
            continue
        if mine is None and job["payload"].get("photo") == photo:
            mine = job
    if mine is None:
        return None
    result = mine.get("result") or ""
    cancelled = mine["state"] == "failed" and result == "odwołane"
    answer = "" if cancelled else result
    if result.startswith("w paczce #"):
        try:
            answer = (batches.get(int(result.removeprefix("w paczce #"))) or {}).get("result") or ""
        except ValueError:
            answer = ""
    state = "failed" if _recovery_stale(mine) else mine["state"]
    return {"id": mine["id"], "state": state, "created_at": mine["created_at"],
            "updated_at": mine["updated_at"], "note": mine["payload"].get("note") or "",
            "answer": answer, "cancelled": cancelled}


# --- suggest a box -----------------------------------------------------------------------------------


async def ask_box(store: Any, data_dir: Path, part_id: int) -> dict[str, Any]:
    """„Zapytaj asystenta, do którego pudełka” (ADR-038 pt 15): one API call, the answer saved
    as a plan proposal when the part lies loose or in a recovery slot. Returns the answer with
    `saved`, `box_id`, `in_box`, `from`, `same`. JobError 409 (no key) / 502 (the API failed)."""
    from . import inventory_admin as inv
    from .assistant import config as assistant_config
    from .intake.commit import SIZE_PARAM
    from .locations import match_location
    from .recovery import ROOT as RECOVERY_ROOT
    from .sorting import PlanError, needs_target, write_plan

    key = assistant_api.load_key(data_dir)
    if not key:
        raise JobError(409, "Podpowiedź na żądanie działa przez API — dodaj klucz w Ustawienia → Asystent.")
    part = await store.get_part(part_id, full=False)
    every_place = await store.list_locations()
    # Recovery slots and project boxes (ADR-048: temporary containers) are no target.
    locations = [loc for loc in every_place
                 if not (loc.path and loc.path[0] == RECOVERY_ROOT) and not loc.project_box]
    if part.section is not None:
        from .locations import box_fits, box_sections

        of_box = box_sections(locations, await store.list_parts())
        # Only boxes of the part's own section (ADR-044), and empty ones.
        locations = [loc for loc in locations if box_fits(of_box.get(loc.id), part.section.id)]
    by_id = {loc.id: loc for loc in locations}
    cells = {loc.id for loc in locations if loc.parent_id in by_id and by_id[loc.parent_id].layout}
    # What lies in each box (a compartment counts for its box): a few names,
    # so the model sees what "D13 MODUŁY RÓŻNE" really holds.
    samples: dict[int, list[str]] = {}
    for other in await store.list_parts():
        for entry in other.stock:
            if entry.location is None or entry.location.id not in by_id:
                continue
            box_id = entry.location.id
            if box_id in cells:
                box_id = by_id[box_id].parent_id
            names = samples.setdefault(box_id, [])
            if len(names) < 6 and other.name[:60] not in names:
                names.append(other.name[:60])
    lines = [
        f"{loc.code} — {loc.name}{' — PEŁNE' if loc.full else ''} — " + "; ".join(samples.get(loc.id, [])[:6])
        for loc in sorted(locations, key=lambda x: x.code) if loc.id not in cells
    ]
    legend = "\n".join(f"{c['code']} = {c['text']}" for c in (await inv.settings(store))["box_codes"])
    about = f"{part.name}\nKategoria: {part.category.name if part.category else '-'}\n{part.description[:600]}"
    # Size read from the mat at recognition, and how many pieces wait for a box.
    full = await store.get_part(part_id)
    size = next((p.value for p in full.params if p.name == SIZE_PARAM and p.value), "")
    if size:
        about += f"\nWymiary ok.: {size}"
    pieces = sum(float(e.amount or 0) for e in part.stock)
    if pieces > 1:
        about += f"\nSztuk: {pieces:g}"
    model = assistant_config()["api_model"] or assistant_api.DEFAULT_MODEL
    try:
        out = await assistant_api.suggest_box(key, model, about, "\n".join(lines), legend)
    except Exception as exc:  # noqa: BLE001 — shown to the person as is
        raise JobError(502, f"API nie odpowiedziało: {exc}") from exc

    target = out["box"] or out["new_box"]
    found = match_location(locations, out["box"]) if out["box"] else None
    saved = False
    if target and needs_target(part, every_place):
        try:
            report = await write_plan(store, [{"part": part_id, "box": target, "reason": out["reason"]}])
            saved = bool(report.planned)
        except PlanError:
            saved = False
    # A part already in a box: the answer is advice — "move it there?" is the person's call.
    # A recovery slot is not "in a box" — the piece waits there for one.
    here = sorted({e.location.id for e in part.stock if e.location is not None and e.location.id
                   and not (e.location.path and e.location.path[0] == RECOVERY_ROOT)})
    inside = found is not None and any(
        found.id == h or (by_id.get(h) and by_id[h].parent_id == found.id) for h in here)
    return {**out, "saved": saved, "box_id": found.id if found else None,
            "in_box": bool(here), "from": here[0] if len(here) == 1 else None, "same": inside}
