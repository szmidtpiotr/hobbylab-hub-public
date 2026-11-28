"""Stage 5: one queue of jobs for the assistant, and its instructions."""

import pytest
from fastapi.testclient import TestClient

from bom_agent import app_settings, mcp_server
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.instructions import base_version, full_text
from bom_agent.intake.queue import IntakeQueue
from bom_agent.jobs import JobBoard
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    return store


def test_base_instructions_have_a_version_and_the_user_layer_goes_on_top():
    assert base_version().startswith("2026-")
    text = full_text("Odpowiadaj po polsku.")
    assert text.index("## 1. Talking about parts") < text.index("Odpowiadaj po polsku.")
    assert "none yet" in full_text("")


async def test_enrich_jobs_are_taken_once_and_closed_by_their_batch(hub):
    board = JobBoard(hub.path)
    a = board.create("enrich", {"part_ids": [126]})
    board.create("enrich", {"part_ids": [127, 126]})
    assert [j["id"] for j in board.open("enrich")][0] == a["id"]
    board.take([j["id"] for j in board.open("enrich")], "agent")
    assert board.open("enrich") == []
    batch = board.record("enrich", {"jobs": [a["id"]]}, "agent")
    done = board.finish(batch["id"], note="2 uzupełnione")
    assert done["state"] == "done" and done["result"] == "2 uzupełnione"
    assert board.get(a["id"])["state"] == "done"
    with pytest.raises(ValueError):
        board.finish(batch["id"])
    with pytest.raises(ValueError):
        board.create("cook", {})


async def test_mcp_take_enrich_jobs_and_finish(hub, monkeypatch):
    monkeypatch.setattr(mcp_server, "get_store", lambda: hub)
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: JobBoard(hub.path))
    JobBoard(hub.path).create("enrich", {"part_ids": [127]})
    (text,) = await mcp_server.take_jobs("enrich")
    assert "enrich" in text and "#127 Tranzystor BC547B NPN TO-92 · MPN BC547B" in text
    job_id = int(text.split("#", 1)[1].split(" ", 1)[0])
    assert "zamknięte: done" in await mcp_server.finish_job(job_id, "1 uzupełniona")
    assert await mcp_server.take_jobs("enrich") == ["Brak zleceń: enrich."]
    assert "Nieznany" in (await mcp_server.take_jobs("cook"))[0]


async def test_agent_instructions_tool_adds_the_user_layer(hub):
    app_settings.set_user_instructions("Odpowiadaj po polsku. Nie kupuj w Mouserze.")
    text = await mcp_server.agent_instructions()
    assert "Version:" in text and text.rstrip().endswith("Nie kupuj w Mouserze.")


async def test_web_jobs_and_instructions(hub, tmp_path):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(hub.path),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as client:
        made = client.post("/api/jobs", json={"kind": "enrich", "part_ids": [126]})
        assert made.status_code == 201 and made.json()["state"] == "open"
        assert client.post("/api/jobs", json={"kind": "rate"}).status_code == 400
        assert client.get("/api/jobs/pending").json() == {
            "recognize": 0,
            "rate": 0,
            "enrich": 1,
            "pinout": 0,
            "project_draft": 0,
            "review": 0,
            "recovery": 0,
        }
        assert client.get("/api/jobs").json()["jobs"][0]["kind"] == "enrich"
        got = client.get("/api/settings/agent-instructions").json()
        assert got["version"] == base_version() and got["user"] == ""
        assert client.put(
            "/api/settings/agent-instructions", json={"user": "Po polsku."}
        ).json() == {"user": "Po polsku."}


async def test_take_jobs_can_carry_photos_like_intake_pending():
    """Regression: with structured output on, a batch with photos failed with
    "Unable to serialize unknown type: Image" (stage 5 check, clean agent)."""
    tools = {tool.name: tool for tool in await mcp_server.mcp.list_tools()}
    assert tools["take_jobs"].output_schema is None
    assert tools["intake_pending"].output_schema is None
