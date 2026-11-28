"""Jobs for the AI assistant — one queue, one way in (stage 5 of the plan).

The app queues work; the assistant (any model, any user) takes it through MCP:
`jobs_pending()` → `take_jobs(kind)` → does it with the tools named in the batch
→ `finish_job(job_id, note)`. Three kinds:

* `recognize` — photos the user asked to recognize (the "Rozpoznaj" button);
  the requests themselves live in the intake queue.
* `rate` — usefulness ratings ("Oceń ponownie", "Oceń całą bazę"); the requests
  live in `rating_request`.
* `enrich` — supplier data for chosen parts; requested here (`create`).
* `pinout` — a module description (pins, row pitch) for a part KiCad does not
  know (ADR-034); requested from the part card, now or for a chosen moment
  (`run_at`). A job waiting for its moment is not handed out before it.
* `project_draft` — "Ask the assistant to draft it" on a project card (ADR-032
  pt 3): the assistant adds a parts list and questions to the project.
* `review` — "Analyse again" on a part card: the person leaves a note for the
  assistant (`payload.note`) and the assistant looks at the part again — its
  photos, its data — taking the note as a fact, and corrects the card.
* `recovery` — "Order analysis" on a scrap-board photo (Recovery screen): the
  assistant (API engine only) looks at the saved photo and posts candidates to
  the bench. The job never writes the inventory.

Every batch taken leaves a row in the `job` table of our database: who took
it, when, what came out — that is what the app's "Assistant" screen lists.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

KINDS = ("recognize", "rate", "enrich", "pinout", "project_draft", "review", "recovery")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _utc(moment: str | datetime) -> str:
    """A moment as UTC ISO text — the form `run_at` is compared in."""
    if isinstance(moment, str):
        try:
            moment = datetime.fromisoformat(moment.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Zły czas {moment!r}: oczekuję ISO, np. 2026-11-17T02:00") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat(timespec="seconds")


class JobBoard:
    def __init__(self, hub_db_path: str | Path) -> None:
        self.path = Path(hub_db_path)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        out = dict(row)
        out["payload"] = json.loads(out.pop("payload_json") or "{}")
        return out

    def create(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        priority: int = 0,
        run_at: str | datetime | None = None,
    ) -> dict:
        """A job waiting for the assistant (state `open`). `run_at` = not before
        this moment (ISO time; without a zone it is UTC)."""
        if kind not in KINDS:
            raise ValueError(f"Nieznany rodzaj zlecenia {kind!r}: {', '.join(KINDS)}")
        when = _utc(run_at) if run_at else None
        with self._conn() as conn:
            cursor = conn.execute(
                "INSERT INTO job (kind, payload_json, priority, state, created_at, updated_at, run_at) "
                "VALUES (?, ?, ?, 'open', ?, ?, ?)",
                (
                    kind,
                    json.dumps(payload, ensure_ascii=False),
                    priority,
                    _now(),
                    _now(),
                    when,
                ),
            )
            return self.get(cursor.lastrowid, conn)

    def get(self, job_id: int, conn: sqlite3.Connection | None = None) -> dict:
        if conn is None:
            with self._conn() as own:
                return self.get(job_id, own)
        row = conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(f"Nie ma zlecenia #{job_id}")
        return self._row(row)

    def open(self, kind: str, now: datetime | None = None) -> list[dict]:
        """Open jobs of a kind that may run now (no `run_at`, or it has come)."""
        moment = _utc(now or datetime.now(UTC))
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM job WHERE kind = ? AND state = 'open' "
                "AND (run_at IS NULL OR run_at <= ?) ORDER BY priority DESC, id",
                (kind, moment),
            ).fetchall()
        return [self._row(r) for r in rows]

    def active(self, kind: str) -> list[dict]:
        """Jobs of a kind that are open or taken (not yet finished), oldest first.
        A `run_at` that has not come yet does not matter here."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM job WHERE kind = ? AND state IN ('open', 'taken') ORDER BY id",
                (kind,),
            ).fetchall()
        return [self._row(r) for r in rows]

    def waiting(self, kind: str, now: datetime | None = None) -> list[dict]:
        """Open jobs of a kind still waiting for their `run_at`, soonest first."""
        moment = _utc(now or datetime.now(UTC))
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM job WHERE kind = ? AND state = 'open' AND run_at > ? "
                "ORDER BY run_at, id",
                (kind, moment),
            ).fetchall()
        return [self._row(r) for r in rows]

    def cancel(self, job_id: int) -> dict:
        """Drop an open job (a planned description no longer wanted)."""
        with self._conn() as conn:
            job = self.get(job_id, conn)
            if job["state"] != "open":
                raise ValueError(f"Zlecenie #{job_id} jest już {job['state']}")
            conn.execute(
                "UPDATE job SET state = 'failed', result = 'odwołane', updated_at = ? WHERE id = ?",
                (_now(), job_id),
            )
            return self.get(job_id, conn)

    def take(self, job_ids: list[int], taken_by: str) -> None:
        with self._conn() as conn:
            conn.executemany(
                "UPDATE job SET state = 'taken', taken_by = ?, updated_at = ? "
                "WHERE id = ? AND state = 'open'",
                [(taken_by, _now(), job_id) for job_id in job_ids],
            )

    def record(self, kind: str, payload: dict[str, Any], taken_by: str) -> dict:
        """A batch taken right away (recognize, rate): the request lives elsewhere,
        the journal entry lives here."""
        job = self.create(kind, payload)
        self.take([job["id"]], taken_by)
        return self.get(job["id"])

    def finish(self, job_id: int, *, ok: bool = True, note: str = "") -> dict:
        with self._conn() as conn:
            job = self.get(job_id, conn)
            if job["state"] not in ("taken", "open"):
                raise ValueError(f"Zlecenie #{job_id} jest już {job['state']}")
            conn.execute(
                "UPDATE job SET state = ?, result = ?, updated_at = ? WHERE id = ?",
                ("done" if ok else "failed", note[:2000], _now(), job_id),
            )
            linked = job["payload"].get("jobs") or []
            if linked:  # an enrich batch closes the jobs it was made of
                conn.executemany(
                    "UPDATE job SET state = ?, result = ?, updated_at = ? "
                    "WHERE id = ? AND state = 'taken'",
                    [
                        ("done" if ok else "failed", f"w paczce #{job_id}", _now(), j)
                        for j in linked
                    ],
                )
            return self.get(job_id, conn)

    def for_part(self, kind: str, part_id: int, limit: int = 5) -> list[dict]:
        """The person's own jobs of a kind for one part, newest first (not the
        batches the assistant took them in). A finished job carries the
        batch's note in `batch_result`."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM job WHERE kind = ? ORDER BY id DESC LIMIT 500",
                (kind,),
            ).fetchall()
            out = []
            for row in rows:
                job = self._row(row)
                if "jobs" in job["payload"]:  # a batch, not the person's request
                    continue
                if part_id not in (job["payload"].get("part_ids") or []):
                    continue
                result = job.get("result") or ""
                if result.startswith("w paczce #"):
                    try:
                        batch = self.get(int(result.removeprefix("w paczce #")), conn)
                        job["batch_result"] = batch.get("result") or ""
                    except (KeyError, ValueError):
                        pass
                out.append(job)
                if len(out) >= limit:
                    break
        return out

    def recent(self, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM job ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row(r) for r in rows]
