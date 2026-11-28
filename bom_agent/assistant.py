"""The assistant runs on the user's computer; the hub decides when (ADR-031).

The assistant is a Claude Code session on the user's own subscription, so it
cannot run on the hub's server. The bench program (`hobbylab-bench`) on the
user's computer already keeps a socket open to the hub (ADR-030); one bench is
chosen as "the assistant". Over that socket the hub sends

    {"t": "run", "run": <id>, "kind": "enrich", "limit": 10}

and the bench starts `claude -p` with the tools of that one kind, then reports

    {"t": "run_state", "run": <id>, "state": "running"}
    {"t": "run_done", "run": <id>, "ok": true, "summary": "…", "log": "…"}

No cron anywhere: the schedule lives here (Settings → Assistant), a button in
the hub wakes the assistant at once, and every run leaves a row in
`assistant_run` — that is the log the hub shows.

Rules kept from the cron era (`scripts/run_jobs.sh`): never wake a model when
nothing waits; one run at a time; a run that hangs is given up after a time.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import app_settings

KINDS = ("recognize", "rate", "enrich", "pinout", "project_draft", "review", "recovery")
# Kinds only the API engine on the hub can do: the bench program answers "Nieznany rodzaj"
# (`hobbylab_bench/assistant.py`), so `tick` never sends them to a bench.
API_ONLY = ("recovery",)

# Photos are dropped in during the day and the person waits for the answer;
# ratings and supplier data are not urgent and there are many of them, so they
# go at night, away from the person's own daytime sessions.
DEFAULT_SCHEDULE: dict[str, dict[str, Any]] = {
    "recognize": {"enabled": True, "start": "08:00", "end": "23:00", "every_min": 60, "limit": 15, "per_day": 15},
    "rate": {"enabled": True, "start": "02:00", "end": "06:00", "every_min": 60, "limit": 40, "per_day": 4},
    "enrich": {"enabled": True, "start": "02:00", "end": "06:00", "every_min": 60, "limit": 10, "per_day": 4},
    # Module descriptions run only on demand (ADR-034 pt 6): a job exists only
    # when the person asked for one, "now" or for a chosen moment (`run_at`,
    # counted as pending only once it has come). So the window is the whole
    # day and the check frequent — the moment chosen is the schedule.
    "pinout": {"enabled": True, "start": "00:00", "end": "00:00", "every_min": 5, "limit": 5, "per_day": 10},
    # Asked for with a button on a project card; the person waits for it.
    "project_draft": {"enabled": True, "start": "08:00", "end": "23:00", "every_min": 30, "limit": 3, "per_day": 10},
    # "Analyse again" with a note on a part card: on demand only, the person
    # waits for the answer — so the whole day and a frequent check.
    "review": {"enabled": True, "start": "00:00", "end": "00:00", "every_min": 5, "limit": 5, "per_day": 20},
    # "Order analysis" of a scrap board (Recovery screen): on demand, the person waits. One board
    # per round — the photos are heavy.
    "recovery": {"enabled": True, "start": "00:00", "end": "00:00", "every_min": 5, "limit": 1, "per_day": 20},
}
# Rounds a day, buttons included — the brake on the person's subscription: a
# round is one Claude session, so "per_day × limit" is the most a kind can take
# in a day however often someone presses "run now" (Piotr, 2026-11-16).
PER_DAY_MAX = 100
LIMIT_MAX = {"recognize": 50, "rate": 200, "enrich": 40, "pinout": 20, "project_draft": 10, "review": 20, "recovery": 3}
# The bench gives a session 15 minutes; past this the hub stops waiting.
RUN_GIVE_UP = timedelta(minutes=30)
# A part the assistant already tried and found nothing for is not asked about
# again by the nightly sweep for this long (a button still asks at once).
SWEEP_RETRY_DAYS = 30
ACTIVE = ("sent", "running")


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _parse(text: str) -> datetime | None:
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def local_zone() -> ZoneInfo:
    try:
        return ZoneInfo(os.environ.get("HUB_TZ") or os.environ.get("TZ") or "Europe/Warsaw")
    except Exception:  # noqa: BLE001 — a typo in TZ must not stop the hub
        return ZoneInfo("Europe/Warsaw")


# --- settings ----------------------------------------------------------------------


def _hhmm(text: Any) -> str:
    try:
        hours, minutes = (int(x) for x in str(text).strip().split(":"))
    except ValueError as exc:
        raise ValueError(f"Godzina w postaci GG:MM, nie {text!r}") from exc
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f"Nie ma takiej godziny: {text!r}")
    return f"{hours:02d}:{minutes:02d}"


def schedule() -> dict[str, dict[str, Any]]:
    saved = app_settings.load().get("assistant_schedule") or {}
    return {k: {**DEFAULT_SCHEDULE[k], **(saved.get(k) or {})} for k in KINDS}


def _engine(data: dict[str, Any]) -> str:
    saved = data.get("assistant_engine")
    if isinstance(saved, dict):  # first version kept it per kind
        saved = saved.get("recognize")
    return "api" if saved == "api" else "agent"


def config() -> dict[str, Any]:
    data = app_settings.load()
    return {
        "schedule": schedule(),
        "bench_id": data.get("assistant_bench") or "",
        "paused": bool(data.get("assistant_paused")),
        "sweep": data.get("assistant_sweep", True) is not False,
        # Who does the jobs (ADR-039): "agent" = Claude Code on the bench
        # computer (subscription), "api" = the hub itself with an API key.
        "engine": _engine(data),
        "api_model": data.get("assistant_api_model") or "",
    }


def update(body: dict[str, Any], known_benches: set[str]) -> dict[str, Any]:
    """Partial update from the settings screen; validates before saving anything."""
    data = app_settings.load()
    sched = schedule()
    for kind, fields in (body.get("schedule") or {}).items():
        if kind not in KINDS:
            raise ValueError(f"Nieznany rodzaj zadań {kind!r}")
        row = sched[kind]
        if "enabled" in fields:
            row["enabled"] = bool(fields["enabled"])
        for key in ("start", "end"):
            if key in fields:
                row[key] = _hhmm(fields[key])
        if "every_min" in fields:
            every = int(fields["every_min"])
            if not 5 <= every <= 24 * 60:
                raise ValueError("Co ile: od 5 minut do doby")
            row["every_min"] = every
        if "per_day" in fields:
            per_day = int(fields["per_day"])
            if not 1 <= per_day <= PER_DAY_MAX:
                raise ValueError(f"Przebiegów na dobę: od 1 do {PER_DAY_MAX}")
            row["per_day"] = per_day
        if "limit" in fields:
            limit = int(fields["limit"])
            if not 1 <= limit <= LIMIT_MAX[kind]:
                raise ValueError(f"Ile naraz: od 1 do {LIMIT_MAX[kind]}")
            row["limit"] = limit
    if "bench_id" in body:
        bench_id = str(body["bench_id"] or "")
        if bench_id and bench_id not in known_benches:
            raise ValueError("Nie ma takiego stanowiska")
        data["assistant_bench"] = bench_id
    if "paused" in body:
        data["assistant_paused"] = bool(body["paused"])
    if "sweep" in body:
        data["assistant_sweep"] = bool(body["sweep"])
    if "engine" in body:
        value = body["engine"]
        if isinstance(value, dict):
            value = value.get("recognize")
        if value not in {"agent", "api"}:
            raise ValueError("Silnik: agent albo api")
        data["assistant_engine"] = value
    if "api_model" in body:
        model = str(body.get("api_model") or "").strip()
        if model and not model.startswith("claude-"):
            raise ValueError("Model: identyfikator zaczyna się od „claude-”")
        data["assistant_api_model"] = model
    data["assistant_schedule"] = sched
    app_settings.save(data)
    return config()


# --- when ---------------------------------------------------------------------------


def _minutes(hhmm: str) -> int:
    hours, minutes = (int(x) for x in hhmm.split(":"))
    return hours * 60 + minutes


def in_window(local: datetime, start: str, end: str) -> bool:
    """`start == end` = all day; `start > end` = the window crosses midnight."""
    now, a, b = local.hour * 60 + local.minute, _minutes(start), _minutes(end)
    if a == b:
        return True
    return a <= now < b if a < b else (now >= a or now < b)


def is_due(row: dict[str, Any], now: datetime, last_start: datetime | None) -> bool:
    if not row.get("enabled"):
        return False
    if not in_window(now.astimezone(local_zone()), row["start"], row["end"]):
        return False
    return last_start is None or now - last_start >= timedelta(minutes=int(row["every_min"]))


def next_time(row: dict[str, Any], now: datetime, last_start: datetime | None) -> datetime | None:
    """The first minute from now on when the kind may run (shown in the hub)."""
    if not row.get("enabled"):
        return None
    moment = now.replace(second=0, microsecond=0)
    if last_start is not None:
        moment = max(moment, last_start + timedelta(minutes=int(row["every_min"])))
    for _ in range(2 * 24 * 60 // 5):
        if in_window(moment.astimezone(local_zone()), row["start"], row["end"]):
            return moment
        moment += timedelta(minutes=5)
    return None


# --- the log -------------------------------------------------------------------------


class RunLog:
    """Rows of `assistant_run` in the hub's database."""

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

    def start(
        self, kind: str, trigger: str, bench_id: str, pending: int, now: datetime | None = None
    ) -> dict[str, Any]:
        with self._conn() as conn:
            cursor = conn.execute(
                "INSERT INTO assistant_run (kind, trigger, bench_id, state, started_at, pending_before) "
                "VALUES (?, ?, ?, 'sent', ?, ?)",
                (kind, trigger, bench_id, _iso(now or _now()), pending),
            )
            return self.get(cursor.lastrowid, conn)

    def get(self, run_id: int, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
        if conn is None:
            with self._conn() as own:
                return self.get(run_id, own)
        row = conn.execute("SELECT * FROM assistant_run WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(f"Nie ma przebiegu #{run_id}")
        return dict(row)

    def mark(self, run_id: int, state: str, **fields: Any) -> None:
        allowed = {"summary", "log", "pending_after", "finished_at"}
        sets = ["state = ?"] + [f"{k} = ?" for k in fields if k in allowed]
        values = [state] + [v for k, v in fields.items() if k in allowed]
        with self._conn() as conn:
            conn.execute(f"UPDATE assistant_run SET {', '.join(sets)} WHERE id = ?", (*values, run_id))

    def active(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM assistant_run WHERE state IN ('sent', 'running') ORDER BY id"
            ).fetchall()
        return [dict(r) for r in rows]

    def last_start(self, kind: str) -> datetime | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT started_at FROM assistant_run WHERE kind = ? ORDER BY id DESC LIMIT 1", (kind,)
            ).fetchone()
        return _parse(row["started_at"]) if row else None

    def started_since(self, kind: str, since: datetime) -> int:
        """Rounds of a kind sent since a moment (failed ones too — they cost a session)."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM assistant_run WHERE kind = ? AND started_at >= ?",
                (kind, _iso(since)),
            ).fetchone()
        return int(row[0])

    def recent(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM assistant_run ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


# --- the scheduler ---------------------------------------------------------------------


class Assistant:
    """Decides when to wake the assistant bench and keeps the log.

    `pending()` → how much waits per kind (the same count the cron script used);
    `connection(bench_id)` → the live bench connection or None.
    """

    def __init__(
        self,
        log: RunLog,
        pending: Callable[[], Awaitable[dict[str, int]]],
        connection: Callable[[str], Any],
        sweep: Callable[[], Awaitable[int]] | None = None,
        local: dict[str, Callable[[int], Awaitable[dict[str, Any]]]] | None = None,
        local_ready: Callable[[], bool] | None = None,
    ) -> None:
        self.log = log
        self.pending = pending
        self.connection = connection
        self.sweep = sweep
        # Kinds the hub can run itself (ADR-039: recognition through the API).
        self.local = local or {}
        self.local_ready = local_ready or (lambda: False)
        self.tasks: set[Any] = set()
        # A hub restart ends the API rounds that ran inside it; left "running"
        # they would block every next round until the give-up time.
        try:
            active = self.log.active()
        except sqlite3.OperationalError:  # a fresh database: no tables before the first migration
            active = []
        for run in active:
            if run["bench_id"] == "api":
                self.log.mark(run["id"], "lost", finished_at=_iso(_now()),
                              summary="Hub uruchomiony ponownie w trakcie przebiegu API — przerwany.")
        self.wanted: list[str] = []  # kinds asked for by a button, oldest first
        self.last_sweep_day = ""

    def runs_here(self, kind: str) -> bool:
        """This kind goes to the API engine on the hub, not to the bench."""
        return kind in self.local and config()["engine"] == "api" and self.local_ready()

    async def _run_here(self, run: dict[str, Any], kind: str, limit: int) -> None:
        self.log.mark(run["id"], "running")
        try:
            out = await self.local[kind](limit)
        except Exception as exc:  # noqa: BLE001 — the log tells the person what broke
            out = {"ok": False, "summary": f"Błąd API: {exc}", "log": repr(exc)}
        counts = await self.pending()
        usage = out.get("usage") or {}
        tail = (f"\n\nTokeny: wejście {usage.get('input', 0)}, z pamięci {usage.get('cache_read', 0)}, "
                f"wyjście {usage.get('output', 0)}") if usage else ""
        self.log.mark(
            run["id"], "done" if out.get("ok") else "failed", finished_at=_iso(_now()),
            summary=str(out.get("summary") or "")[:2000],
            log=(str(out.get("log") or "") + tail)[-20000:],
            pending_after=counts.get(kind, 0),
        )
        # A button on the API engine means "all of it" (Piotr 2026-11-20): the
        # next round is queued at once instead of waiting for the night. The
        # chain ends when nothing waits, a round fails or a round did nothing,
        # so a stuck queue cannot keep spending from the key.
        left = counts.get(kind, 0)
        before = run.get("pending_before")
        progressed = before is None or left < before
        if run.get("trigger") == "button" and out.get("ok") and left > 0 and progressed:
            self.want(kind)

    def bench(self) -> Any:
        bench_id = config()["bench_id"]
        return self.connection(bench_id) if bench_id else None

    def give_up_stale(self, now: datetime) -> None:
        for run in self.log.active():
            started = _parse(run["started_at"])
            if started is not None and now - started > RUN_GIVE_UP:
                self.log.mark(
                    run["id"], "lost", finished_at=_iso(now),
                    summary="Stanowisko nie zgłosiło końca przebiegu — uznany za przerwany.",
                )

    def lost_bench(self, bench_id: str) -> None:
        """The bench went away: its unfinished runs will not report back."""
        for run in self.log.active():
            if run["bench_id"] == bench_id:
                self.log.mark(run["id"], "lost", finished_at=_iso(_now()),
                              summary="Stanowisko rozłączyło się w trakcie przebiegu.")

    def today(self, now: datetime | None = None) -> dict[str, int]:
        """Rounds started today (local midnight) per kind."""
        local = (now or _now()).astimezone(local_zone())
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        return {kind: self.log.started_since(kind, midnight) for kind in KINDS}

    def over_daily(self, kind: str, now: datetime | None = None) -> bool:
        per_day = int(schedule()[kind].get("per_day") or PER_DAY_MAX)
        return self.today(now)[kind] >= per_day

    def want(self, kind: str) -> None:
        if kind not in KINDS:
            raise ValueError(f"Nieznany rodzaj zadań {kind!r}")
        if kind not in self.wanted:
            self.wanted.append(kind)

    async def tick(self, now: datetime | None = None) -> dict[str, Any] | None:
        """One look: start at most one run. Returns the run started, if any."""
        now = now or _now()
        self.give_up_stale(now)
        cfg = config()
        sched = cfg["schedule"]
        if cfg["sweep"] and self.sweep is not None and sched["enrich"]["enabled"]:
            local = now.astimezone(local_zone())
            day = local.date().isoformat()
            if self.last_sweep_day != day and in_window(local, sched["enrich"]["start"], sched["enrich"]["end"]):
                self.last_sweep_day = day
                await self.sweep()
        if cfg["paused"] or self.log.active():
            return None
        conn = self.bench()
        bench_ok = conn is not None and bool((conn.hello.get("assistant") or {}).get("ok"))
        here = {k for k in KINDS if self.runs_here(k)}
        if not bench_ok and not here:
            return None
        counts = await self.pending()
        order = [*self.wanted, *(k for k in KINDS if k not in self.wanted)]
        for kind in order:
            if kind not in here and (not bench_ok or kind in API_ONLY):
                if kind in API_ONLY and kind in self.wanted:
                    self.wanted.remove(kind)  # nothing here can run it; the job waits in the board
                continue
            asked = kind in self.wanted
            if not asked and not is_due(sched[kind], now, self.log.last_start(kind)):
                continue
            # The daily cap guards the subscription; a person's tap on the API
            # engine pays per token from their key and is not held back.
            capped = self.over_daily(kind, now) and not (asked and kind in here)
            if counts.get(kind, 0) == 0 or capped:
                if asked:
                    self.wanted.remove(kind)
                continue
            if asked:
                self.wanted.remove(kind)
            if kind in here:
                import asyncio

                run = self.log.start(
                    kind, "button" if asked else "schedule", "api", counts.get(kind, 0), now
                )
                task = asyncio.create_task(self._run_here(run, kind, sched[kind]["limit"]))
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)
                return run
            run = self.log.start(
                kind, "button" if asked else "schedule", conn.bench_id, counts.get(kind, 0), now
            )
            try:
                await conn.send({"t": "run", "run": run["id"], "kind": kind, "limit": sched[kind]["limit"]})
            except Exception as exc:  # noqa: BLE001 — the socket may have just closed
                self.log.mark(run["id"], "failed", finished_at=_iso(now), summary=f"Nie wysłano: {exc}")
                return None
            return run
        return None

    async def on_message(self, bench_id: str, msg: dict[str, Any]) -> None:
        """`run_state` / `run_done` from the bench."""
        try:
            run = self.log.get(int(msg.get("run") or 0))
        except (KeyError, ValueError):
            return
        if run["bench_id"] != bench_id:
            return
        if msg.get("t") == "run_state" and run["state"] in ACTIVE:
            state = str(msg.get("state") or "running")
            if state in ACTIVE:
                self.log.mark(run["id"], state)
        elif msg.get("t") == "run_done":
            counts = await self.pending()
            self.log.mark(
                run["id"],
                "done" if msg.get("ok") else "failed",
                finished_at=_iso(_now()),
                summary=str(msg.get("summary") or "")[:2000],
                log=str(msg.get("log") or "")[-20000:],
                pending_after=counts.get(run["kind"], 0),
            )

    async def view(self, benches: list[dict[str, Any]]) -> dict[str, Any]:
        cfg = config()
        now = _now()
        conn = self.bench()
        nexts = {}
        for kind in KINDS:
            moment = next_time(cfg["schedule"][kind], now, self.log.last_start(kind))
            nexts[kind] = _iso(moment) if moment else ""
        active = self.log.active()
        return {
            **cfg,
            "timezone": str(local_zone()),
            "online": conn is not None,
            "agent": (conn.hello.get("assistant") if conn else None) or {},
            "busy": active[0] if active else None,
            "wanted": list(self.wanted),
            "pending": await self.pending(),
            "next": nexts,
            "today": self.today(now),
            "runs": self.log.recent(30),
            "benches": [{"id": b["id"], "name": b["name"], "online": b["online"]} for b in benches],
        }


# --- what the "missing datasheets" button and the nightly sweep ask for ------------------


def parts_missing_datasheets(parts: list[Any], recently_tried: set[int]) -> list[int]:
    """Parts with a manufacturer number and no datasheet, where one should exist.

    Only parts with an MPN: a hit by catalogue number is taken without asking,
    a hit by name needs a person (enrich.py, rule 1) — a night of name searches
    would only fill the approval queue.
    """
    from .store import MediaKind
    from .warsztat import no_datasheet

    out = []
    for part in parts:
        if part.id is None or not (part.mpn or "").strip() or no_datasheet(part):
            continue
        if any(m.kind is MediaKind.DATASHEET for m in part.media):
            continue
        if part.id in recently_tried:
            continue
        out.append(part.id)
    return out


def enrich_parts_in_jobs(hub_db_path: str | Path, days: int | None) -> set[int]:
    """Part ids already in an enrich job: open/taken always, finished within `days`
    (`None` = only the open and taken ones)."""
    import json

    since = _iso(_now() - timedelta(days=days)) if days is not None else None
    conn = sqlite3.connect(Path(hub_db_path))
    try:
        rows = conn.execute(
            "SELECT payload_json, state, updated_at FROM job WHERE kind = 'enrich'"
        ).fetchall()
    finally:
        conn.close()
    seen: set[int] = set()
    for payload, state, updated in rows:
        if state not in ("open", "taken") and (since is None or (updated or "") < since):
            continue
        try:
            seen.update(int(i) for i in json.loads(payload or "{}").get("part_ids") or [])
        except (TypeError, ValueError):
            continue
    return seen
