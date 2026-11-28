"""ADR-031: the hub decides when the assistant on the user's computer runs."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from bom_agent import app_settings
from bom_agent.assistant import (
    Assistant,
    RunLog,
    in_window,
    is_due,
    next_time,
    parts_missing_datasheets,
    update,
)
from bom_agent.jobs import JobBoard
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    monkeypatch.setenv("HUB_TZ", "UTC")
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    return store


def at(hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(2026, 11, 17, h, m, tzinfo=UTC)


def test_windows_inside_a_day_across_midnight_and_all_day():
    assert in_window(at("03:00"), "02:00", "06:00")
    assert not in_window(at("06:00"), "02:00", "06:00")
    assert in_window(at("23:30"), "22:00", "06:00") and in_window(at("01:00"), "22:00", "06:00")
    assert not in_window(at("12:00"), "22:00", "06:00")
    assert in_window(at("12:00"), "00:00", "00:00")


def test_due_respects_every_and_enabled(monkeypatch):
    monkeypatch.setenv("HUB_TZ", "UTC")
    row = {"enabled": True, "start": "02:00", "end": "06:00", "every_min": 60, "limit": 10}
    assert is_due(row, at("02:10"), None)
    assert not is_due(row, at("02:10"), at("01:50"))
    assert is_due(row, at("02:50"), at("01:50"))
    assert not is_due({**row, "enabled": False}, at("03:00"), None)
    assert next_time(row, at("12:00"), None) == at("02:00") + timedelta(days=1)


def test_settings_are_validated(hub):
    out = update({"schedule": {"enrich": {"start": "1:30", "limit": 5}}}, set())
    assert out["schedule"]["enrich"]["start"] == "01:30" and out["schedule"]["enrich"]["limit"] == 5
    for bad in ({"schedule": {"enrich": {"start": "25:00"}}}, {"schedule": {"cook": {}}},
                {"schedule": {"rate": {"limit": 0}}}, {"bench_id": "nope"}):
        with pytest.raises(ValueError):
            update(bad, set())
    assert update({"bench_id": "b1", "paused": True}, {"b1"})["paused"] is True


class FakeConn:
    def __init__(self, ok=True):
        self.bench_id = "b1"
        self.hello = {"assistant": {"ok": ok}}
        self.sent = []

    async def send(self, msg):
        self.sent.append(msg)


async def test_tick_sends_one_run_only_when_work_waits_and_logs_the_answer(hub):
    app_settings.save({"assistant_bench": "b1", "assistant_sweep": False})
    counts = {"recognize": 0, "rate": 0, "enrich": 3}
    conn = FakeConn()

    async def pending():
        return dict(counts)

    a = Assistant(RunLog(hub.path), pending, lambda b: conn if b == "b1" else None)
    assert await a.tick(at("12:00")) is None  # enrich only at night
    run = await a.tick(at("03:00"))
    assert run["kind"] == "enrich" and conn.sent[-1] == {"t": "run", "run": run["id"], "kind": "enrich", "limit": 10}
    assert await a.tick(at("03:01")) is None  # one at a time
    counts["enrich"] = 1
    await a.on_message("b1", {"t": "run_done", "run": run["id"], "ok": True, "summary": "2 z 3"})
    done = a.log.get(run["id"])
    assert done["state"] == "done" and done["pending_after"] == 1 and done["summary"] == "2 z 3"
    assert await a.tick(at("03:30")) is None  # every 60 min
    # a button runs outside the window
    counts["recognize"] = 2
    a.want("recognize")
    run2 = await a.tick(at("03:31"))
    assert run2["kind"] == "recognize" and run2["trigger"] == "button"


async def test_no_agent_offline_and_lost_runs(hub):
    app_settings.save({"assistant_bench": "b1", "assistant_sweep": False})

    async def pending():
        return {"recognize": 1, "rate": 0, "enrich": 0}

    a = Assistant(RunLog(hub.path), pending, lambda b: FakeConn(ok=False))
    assert await a.tick(at("12:00")) is None
    conn = FakeConn()
    a = Assistant(RunLog(hub.path), pending, lambda b: conn)
    run = await a.tick(at("12:00"))
    a.lost_bench("b1")
    assert a.log.get(run["id"])["state"] == "lost"
    run = await a.tick(at("13:00"))
    a.give_up_stale(at("14:00"))
    assert a.log.get(run["id"])["state"] == "lost"


async def test_missing_datasheets_only_with_mpn_and_not_tried(hub):
    parts = await hub.list_parts()
    ids = parts_missing_datasheets(parts, set())
    assert ids and all(p.mpn for p in parts if p.id in ids)
    assert parts_missing_datasheets(parts, set(ids)) == []


async def test_api_datasheet_button_creates_jobs_once(hub, tmp_path):
    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(hub.path)}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as client:
        first = client.post("/api/assistant/datasheets", json={}).json()
        assert first["created"] > 0 and first["status"] == "no_bench"
        assert client.post("/api/assistant/datasheets", json={}).json()["created"] == 0
        assert len(JobBoard(hub.path).open("enrich")) == first["created"]
        view = client.get("/api/assistant").json()
        assert view["pending"]["enrich"] == first["created"] and view["online"] is False
        assert client.put("/api/assistant", json={"schedule": {"rate": {"end": "99:00"}}}).status_code == 400
        assert client.post("/api/assistant/run", json={"kind": "cook"}).status_code == 400


async def test_mcp_over_http_only_for_paired_benches(hub, tmp_path):
    from bom_agent.bench import Pairing
    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(hub.path)}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    pairing = Pairing()
    token = pairing.redeem(pairing.new_code()["code"], "PC")["token"]
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    head = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    with TestClient(app) as client:
        assert client.post("/mcp/", json=hello, headers=head).status_code == 401
        assert client.post("/mcp/", json=hello, headers={**head, "Authorization": "Bearer nope"}).status_code == 401
        ok = client.post("/mcp/", json=hello, headers={**head, "Authorization": f"Bearer {token}"})
        assert ok.status_code == 200 and ok.json()["result"]["serverInfo"]
        tools = client.post("/mcp/", headers={**head, "Authorization": f"Bearer {token}"},
                            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert "take_jobs" in {t["name"] for t in tools.json()["result"]["tools"]}


async def test_parts_are_found_by_hash_number_as_jobs_write_them(hub):
    from bom_agent.selection import select_parts

    parts = await hub.list_parts()
    one = parts[0]
    for written in (f"#{one.id}", str(one.id), f"parts/{one.id}", f"part/{one.id}"):
        assert [p.id for p in select_parts(parts, [written]).chosen] == [one.id], written


async def test_bench_commands_over_its_socket(hub, tmp_path):
    from bom_agent.bench import Pairing
    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(hub.path)}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    pairing = Pairing()
    paired = pairing.redeem(pairing.new_code()["code"], "PC")
    with TestClient(app) as client, client.websocket_connect(
        "/api/hub/bench/ws", headers={"Authorization": f"Bearer {paired['token']}"}
    ) as ws:
        ws.send_json({"t": "hello", "name": "PC", "assistant": {"ok": False, "error": "x"}})
        assert ws.receive_json()["t"] == "attach"

        def cmd(**kw):
            ws.send_json({"t": "cmd", "id": 7, **kw})
            return ws.receive_json()

        assert cmd(op="use_me", on=True)["data"]["is_assistant"] is True
        assert cmd(op="pause", paused=True)["data"]["paused"] is True
        out = cmd(op="datasheets")
        assert out["ok"] and out["data"]["created"] > 0 and out["data"]["status"] == "paused"
        assert cmd(op="cook") == {"t": "cmd_res", "id": 7, "ok": False, "error": "Nieznane polecenie 'cook'"}
        assert client.get("/api/assistant").json()["bench_id"] == paired["bench_id"]


async def test_daily_limit_of_rounds_stops_schedule_and_buttons(hub):
    app_settings.save({"assistant_bench": "b1", "assistant_sweep": False,
                       "assistant_schedule": {"recognize": {"per_day": 2, "every_min": 5,
                                                            "start": "00:00", "end": "00:00"}}})
    conn = FakeConn()

    async def pending():
        return {"recognize": 5, "rate": 0, "enrich": 0, "pinout": 0, "project_draft": 0}

    a = Assistant(RunLog(hub.path), pending, lambda b: conn)
    # A fixed noon (the hub fixture sets HUB_TZ=UTC), not the wall clock: the cap counts rounds since local midnight, so a run of the
    # suite within 20 minutes before midnight would see "now + 20 min" on the next day (a fresh count).
    now = at("12:00")
    for minutes in (0, 10):
        run = await a.tick(now + timedelta(minutes=minutes))
        assert run is not None
        await a.on_message("b1", {"t": "run_done", "run": run["id"], "ok": True})
    assert a.over_daily("recognize", now + timedelta(minutes=20))
    a.want("recognize")
    assert await a.tick(now + timedelta(minutes=20)) is None and a.wanted == []
    with pytest.raises(ValueError):
        update({"schedule": {"recognize": {"per_day": 0}}}, set())


async def test_api_engine_recognises_on_the_hub_without_a_bench(hub):
    """ADR-039: with engine=api and a key, a button runs recognition on the hub."""
    import asyncio

    app_settings.save({"assistant_engine": "api", "assistant_sweep": False})
    counts = {"recognize": 2, "rate": 0, "enrich": 0}
    seen = []

    async def pending():
        return dict(counts)

    async def fake_api(limit):
        seen.append(limit)
        counts["recognize"] = 0
        return {"ok": True, "summary": "2 rozpoznane", "log": "→ intake_pending", "usage": {"input": 10, "output": 5}}

    a = Assistant(RunLog(hub.path), pending, lambda b: None,
                  local={"recognize": fake_api}, local_ready=lambda: True)
    a.want("recognize")
    run = await a.tick(at("03:00"))
    assert run["bench_id"] == "api" and run["trigger"] == "button"
    await asyncio.gather(*a.tasks)
    done = a.log.get(run["id"])
    assert done["state"] == "done" and done["pending_after"] == 0 and seen == [15]
    assert "Tokeny" in done["log"]
    # a button on the API engine is not held back by the daily cap
    app_settings.save({"assistant_engine": "api", "assistant_sweep": False,
                       "assistant_schedule": {"recognize": {"per_day": 1}}})
    counts["recognize"] = 1
    a.want("recognize")
    again = await a.tick(at("03:10"))
    assert again is not None and again["trigger"] == "button"
    await asyncio.gather(*a.tasks)
    # without a key the bench is required again
    b = Assistant(RunLog(hub.path), pending, lambda b: None,
                  local={"recognize": fake_api}, local_ready=lambda: False)
    counts["recognize"] = 1
    b.want("recognize")
    assert await b.tick(at("03:05")) is None


async def test_api_button_chains_rounds_until_the_queue_is_empty(hub):
    """A button on the API engine runs round after round (Piotr 2026-11-20):
    "rate the whole base" means all of it, not 40 parts and wait for the night.
    The chain stops when nothing waits, a round fails, or a round did nothing."""
    import asyncio

    app_settings.save({"assistant_engine": "api", "assistant_sweep": False})
    counts = {"rate": 100}
    rounds = []
    script = {"ok": True, "take": 40}

    async def pending():
        return dict(counts)

    async def fake_api(limit):
        rounds.append(limit)
        counts["rate"] = max(0, counts["rate"] - script["take"])
        return {"ok": script["ok"], "summary": "ocenione", "log": ""}

    a = Assistant(RunLog(hub.path), pending, lambda b: None,
                  local={"rate": fake_api}, local_ready=lambda: True)
    a.want("rate")
    for minute in range(3):
        run = await a.tick(at(f"12:0{minute}"))
        assert run is not None and run["trigger"] == "button"
        await asyncio.gather(*a.tasks)
    assert counts["rate"] == 0 and rounds == [40, 40, 40]
    assert "rate" not in a.wanted and await a.tick(at("12:05")) is None

    # a round that took nothing ends the chain — no paying for the same empty answer
    counts["rate"] = 50
    script["take"] = 0
    a.want("rate")
    await a.tick(at("13:00"))
    await asyncio.gather(*a.tasks)
    assert "rate" not in a.wanted

    # a failed round ends the chain too
    script.update(ok=False, take=10)
    a.want("rate")
    await a.tick(at("14:00"))
    await asyncio.gather(*a.tasks)
    assert "rate" not in a.wanted

    # a scheduled round is not chained: the schedule keeps its daily cap
    script.update(ok=True, take=10)
    app_settings.save({"assistant_engine": "api", "assistant_sweep": False,
                       "assistant_schedule": {"rate": {"start": "00:00", "end": "00:00", "per_day": 50}}})
    run = await a.tick(at("15:00"))
    assert run is not None and run["trigger"] == "schedule"
    await asyncio.gather(*a.tasks)
    assert "rate" not in a.wanted
