"""The `recovery` job kind: "Order analysis" of a scrap-board photo (docs/czat-zasieg-hub2.md, 11).

A fake bench and a fake model only: nothing leaves the machine and no model is called."""

from __future__ import annotations

import asyncio
import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent import app_settings, assistant_api, mcp_server
from bom_agent import assistant_jobs as aj
from bom_agent import jobs as jobs_module
from bom_agent.assistant import API_ONLY, KINDS, LIMIT_MAX, Assistant, RunLog, update
from bom_agent.camera_photos import PhotoStore
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.jobs import JobBoard
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample


def at(hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 11, 17, h, m, tzinfo=UTC)


def seed(photos: PhotoStore, pid: str = "Z345", *, recovery: bool = True, candidates=None) -> None:
    """A photo and its metadata in the hub's copy, like the bench's sync leaves them."""
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (40, 90, 40)).save(buf, "JPEG")
    photos.put_image(pid, buf.getvalue())
    meta = {"id": pid, "cols": 12, "rows": 8, "candidates": candidates or []}
    if recovery:
        meta["recovery"] = {"status": "waiting", "board": "zasilacz impulsowy", "requested_at": "2026-11-26 14:00:00"}
    photos.put_meta(pid, json.dumps(meta).encode(), False)


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    monkeypatch.setenv("HUB_TZ", "UTC")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    return store


@pytest.fixture
def photos(tmp_path):
    store = PhotoStore(tmp_path / "camera")
    seed(store)
    return store


# --- the job and its refusals -------------------------------------------------------------------


async def test_the_kind_is_registered_and_only_the_api_engine_does_it(hub):
    assert "recovery" in KINDS and "recovery" in jobs_module.KINDS
    assert API_ONLY == ("recovery",) and LIMIT_MAX["recovery"] == 3
    assert assistant_api.KIND_TOOLS["recovery"][:3] == ("recovery_board", "recovery_zoom", "recovery_propose")
    board = JobBoard(hub.path)
    assert board.create("recovery", {"photo": "Z1"})["kind"] == "recovery"
    assert update({"schedule": {"recovery": {"limit": 3}}}, set())["schedule"]["recovery"]["limit"] == 3
    with pytest.raises(ValueError):
        update({"schedule": {"recovery": {"limit": 4}}}, set())


async def test_ask_recovery_checks_in_order_and_saves_one_job(hub, photos):
    board = JobBoard(hub.path)
    seed(photos, "Z7", recovery=False)

    def refusal(photo, engine="api"):
        err = aj.recovery_refusal(board, photos, photo, engine)
        return (err.status, err.detail) if err else None

    assert refusal("345")[0] == 400
    assert refusal("Z999")[0] == 404
    assert refusal("Z7") == (409, "Z7 nie jest płytką do odzysku — oznacz je na ekranie zdjęcia.")
    status, detail = refusal("Z345", "agent")
    assert status == 409 and "tylko z silnikiem API" in detail and "„/odzysk Z345”" in detail
    assert refusal("Z345") is None
    assert board.recent() == [], "a refusal saves nothing"

    job = await aj.ask_recovery(board, photos, "Z345", "  sprawdź przetwornicę  ", engine="api")
    assert job["state"] == "open"
    assert job["payload"] == {"photo": "Z345", "board": "zasilacz impulsowy", "note": "sprawdź przetwornicę"}
    status, detail = refusal("Z345")
    assert status == 409 and detail.startswith(f"Analiza Z345 już jest zlecona (zlecenie #{job['id']}, ")
    with pytest.raises(aj.JobError) as taken:
        await aj.ask_recovery(board, photos, "Z345", engine="api")
    assert taken.value.status == 409
    seed(photos, "Z346")  # another board is free
    assert await aj.ask_recovery(board, photos, "Z346", "x" * 2000, engine="api")
    seed(photos, "Z347")
    with pytest.raises(aj.JobError) as long:
        await aj.ask_recovery(board, photos, "Z347", "x" * 2001, engine="api")
    assert (long.value.status, long.value.detail) == (400, "Notatka dłuższa niż 2000 znaków.")


async def test_cancel_recovery_and_taken_jobs_block_until_finished(hub, photos):
    board = JobBoard(hub.path)
    job = await aj.ask_recovery(board, photos, "Z345", engine="api")
    other = board.create("pinout", {"part_ids": [126]})
    with pytest.raises(aj.JobError) as wrong:
        aj.cancel_recovery(board, other["id"])
    assert wrong.value.status == 400
    with pytest.raises(KeyError):
        aj.cancel_recovery(board, 999)
    assert aj.cancel_recovery(board, job["id"])["state"] == "failed"
    assert aj.recovery_latest(board, "Z345")["cancelled"] is True
    # ordered again, then taken by the engine: the batch (payload.photos) holds the board
    job = await aj.ask_recovery(board, photos, "Z345", engine="api")
    (text,) = await mcp_server_take(hub, board)
    with pytest.raises(aj.JobError) as busy:
        aj.cancel_recovery(board, job["id"])
    assert busy.value.status == 409
    assert aj.recovery_refusal(board, photos, "Z345", "api").status == 409
    batch_id = int(text.split("#", 1)[1].split(" ", 1)[0])
    board.finish(batch_id, ok=False, note="stanowisko offline")
    latest = aj.recovery_latest(board, "Z345")
    assert latest["state"] == "failed" and latest["answer"] == "stanowisko offline"
    assert aj.recovery_refusal(board, photos, "Z345", "api") is None, "a finished job frees the board"


async def mcp_server_take(hub, board):
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(mcp_server, "get_store", lambda: hub)
        mp.setattr(mcp_server, "get_jobs", lambda: board)
        return await mcp_server.take_jobs("recovery")
    finally:
        mp.undo()


async def test_a_batch_the_engine_never_closed_does_not_block_for_good(hub, photos):
    board = JobBoard(hub.path)
    await aj.ask_recovery(board, photos, "Z345", engine="api")
    await mcp_server_take(hub, board)
    old = (datetime.now(UTC) - timedelta(minutes=aj.RECOVERY_STALE_MIN + 5)).isoformat(timespec="seconds")
    with board._conn() as conn:
        conn.execute("UPDATE job SET updated_at = ? WHERE state = 'taken'", (old,))
    assert aj.recovery_refusal(board, photos, "Z345", "api") is None
    assert aj.recovery_latest(board, "Z345")["state"] == "failed"


# --- the batch the assistant takes -------------------------------------------------------------


async def test_take_jobs_recovery_hands_out_the_rules_and_closes_with_the_batch(hub, photos):
    board = JobBoard(hub.path)
    await aj.ask_recovery(board, photos, "Z345", "co to za układ przy złączu?", engine="api")
    (text,) = await mcp_server_take(hub, board)
    assert text.startswith("ZLECENIE #") and "recovery, 1 płytek" in text
    assert mcp_server.RECOVERY_RULES in text
    assert "Z345 — zasilacz impulsowy\n   NOTATKA CZŁOWIEKA: co to za układ przy złączu?" in text
    jobs = board.recent()
    batch = next(j for j in jobs if "jobs" in j["payload"])
    assert batch["payload"]["photos"] == ["Z345"] and batch["state"] == "taken"
    assert [j["state"] for j in jobs if "jobs" not in j["payload"]] == ["taken"]
    assert board.open("recovery") == [] and len(board.active("recovery")) == 2
    done = board.finish(batch["id"], note="3 kandydatów")
    assert done["state"] == "done"
    assert board.active("recovery") == []
    assert aj.recovery_latest(board, "Z345")["answer"] == "3 kandydatów"
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(mcp_server, "get_jobs", lambda: board)
        assert await mcp_server.take_jobs("recovery") == ["Brak zleceń: recovery."]
    finally:
        mp.undo()


# --- pending counts: no bench, no round ------------------------------------------------------------


async def test_mcp_pending_counts_recovery_only_with_a_bench(hub, tmp_path, monkeypatch):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    monkeypatch.setattr(mcp_server, "get_queue", lambda: IntakeQueue(db, tmp_path / "photos"))
    monkeypatch.setattr(mcp_server, "get_proposals", lambda: ProposalStore(db))
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: JobBoard(hub.path))
    JobBoard(hub.path).create("recovery", {"photo": "Z345"})
    monkeypatch.setattr(mcp_server, "bench_relay_ready", lambda: False)
    assert (await mcp_server._pending_counts())["recovery"] == 0
    monkeypatch.setattr(mcp_server, "bench_relay_ready", lambda: True)
    assert (await mcp_server._pending_counts())["recovery"] == 1
    assert "recovery: 1 płytek do analizy odzysku" in await mcp_server.jobs_pending()


def make_app(hub, tmp_path):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    return create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(hub.path),
                       "BOM_DB_PATH": str(tmp_path / "bom.db")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )


async def test_web_endpoints_order_cancel_and_report_the_state(hub, tmp_path, monkeypatch):
    app_settings.save({"assistant_engine": "api", "assistant_sweep": False})
    assistant_api.save_key(tmp_path, "sk-ant-api03-test-0000")
    rounds = []

    async def no_model(key, kind, limit, model=""):  # the real one would call the API
        rounds.append(kind)
        return {"ok": True, "summary": "fake", "log": ""}

    monkeypatch.setattr(assistant_api, "run", no_model)
    app = make_app(hub, tmp_path)
    with TestClient(app) as c:
        seed(app.state.camera_photos)
        got = c.get("/api/assistant/recovery/Z345").json()
        assert got == {"job": None, "bench_online": False, "engine": "api"}
        # the bench is off: the job is saved, the round does not start (11.5 c)
        made = c.post("/api/assistant/recovery", json={"photo": "z345", "note": "uwaga"})
        assert made.status_code == 200, made.text
        body = made.json()
        assert body["job"]["payload"]["photo"] == "Z345" and body["job"]["state"] == "open"
        assert body["wake"] == {"status": "nothing", "pending": 0} and body["bench_online"] is False
        assert c.post("/api/assistant/recovery", json={"photo": "Z345"}).status_code == 409
        state = c.get("/api/assistant/recovery/Z345").json()
        assert state["job"]["id"] == body["job"]["id"] and state["job"]["state"] == "open"
        assert state["job"]["note"] == "uwaga"
        assert c.post("/api/assistant/recovery", json={"photo": "Z999"}).status_code == 404
        assert c.post("/api/assistant/recovery", json={"photo": "abc"}).status_code == 400
        # cancelling
        assert c.delete("/api/assistant/recovery/9999").status_code == 404
        gone = c.delete(f"/api/assistant/recovery/{body['job']['id']}")
        assert gone.status_code == 200 and gone.json()["job"]["state"] == "failed"
        assert c.delete(f"/api/assistant/recovery/{body['job']['id']}").status_code == 409
        assert c.get("/api/assistant/recovery/Z345").json()["job"]["cancelled"] is True
        # a bench appears: the count turns to 1 and the wake would start the round
        monkeypatch.setattr(app.state.kadr, "base_url", "http://bench.invalid")
        again = c.post("/api/assistant/recovery", json={"photo": "Z345"}).json()
        assert again["bench_online"] is True and again["wake"]["status"] == "started"
        assert c.get("/api/jobs/pending").json()["recovery"] == 1
        for _ in range(50):  # the round runs as a task of the app's loop
            if rounds:
                break
            await asyncio.sleep(0.05)
        assert rounds == ["recovery"]


async def test_other_engine_refuses_and_wake_names_the_engine(hub, tmp_path):
    app_settings.save({"assistant_engine": "agent", "assistant_sweep": False})
    app = make_app(hub, tmp_path)
    with TestClient(app) as c:
        seed(app.state.camera_photos)
        refused = c.post("/api/assistant/recovery", json={"photo": "Z345"})
        assert refused.status_code == 409 and "tylko z silnikiem API" in refused.json()["detail"]
        assert JobBoard(hub.path).recent() == []
        assert c.get("/api/assistant/recovery/Z345").json()["engine"] == "agent"
        assert c.post("/api/assistant/run", json={"kind": "recovery"}).json()["status"] == "engine"
        # the API engine without a key: the job is saved, nobody can run it yet
        app_settings.save({"assistant_engine": "api", "assistant_sweep": False})
        saved = c.post("/api/assistant/recovery", json={"photo": "Z345"})
        assert saved.status_code == 200 and saved.json()["wake"]["status"] == "no_key"


# --- the scheduler never sends it to a bench --------------------------------------------------------


class FakeConn:
    bench_id = "b1"
    hello = {"assistant": {"ok": True}}

    def __init__(self):
        self.sent = []

    async def send(self, msg):
        self.sent.append(msg)


async def test_tick_never_sends_recovery_to_a_bench(hub):
    app_settings.save({"assistant_bench": "b1", "assistant_sweep": False, "assistant_engine": "agent"})
    conn = FakeConn()

    async def pending():
        return {"recognize": 0, "rate": 0, "enrich": 0, "pinout": 0, "project_draft": 0, "review": 0, "recovery": 2}

    a = Assistant(RunLog(hub.path), pending, lambda b: conn)
    a.want("recovery")
    assert await a.tick(at("12:00")) is None  # a button, due or not
    assert conn.sent == [] and "recovery" not in a.wanted
    assert await a.tick(at("12:10")) is None  # and the schedule (open all day) neither
    assert conn.sent == []


async def test_tick_runs_recovery_on_the_hub_with_the_api_engine(hub):
    app_settings.save({"assistant_engine": "api", "assistant_sweep": False})
    seen = []
    counts = {"recovery": 1}

    async def pending():
        return dict(counts)

    async def fake_api(limit):
        seen.append(limit)
        counts["recovery"] = 0
        return {"ok": True, "summary": "1 płytka", "log": ""}

    a = Assistant(RunLog(hub.path), pending, lambda b: None, local={"recovery": fake_api}, local_ready=lambda: True)
    a.want("recovery")
    run = await a.tick(at("03:00"))
    assert run["kind"] == "recovery" and run["bench_id"] == "api"
    await asyncio.gather(*a.tasks)
    assert seen == [1] and a.log.get(run["id"])["state"] == "done"
    # nothing waits (the bench is off, the count is 0): a button starts nothing
    a.want("recovery")
    assert await a.tick(at("03:10")) is None
