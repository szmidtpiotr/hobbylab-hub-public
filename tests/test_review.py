"""'Note for the assistant' on the part card: a `review` job with the person's
note, taken through MCP with the part's photos, its state back on the card."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent import mcp_server
from bom_agent.config import load_settings
from bom_agent.db import Database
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


@pytest.fixture
def queue(tmp_path):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    return IntakeQueue(db, tmp_path / "photos")


@pytest.fixture
def client(hub, queue):
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(hub.path)}),
        queue=queue,
    )
    with TestClient(app) as c:
        yield c


def _jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 48), "red").save(out, "JPEG")
    return out.getvalue()


async def test_for_part_lists_the_persons_requests_with_the_batch_note(hub):
    board = JobBoard(hub.path)
    mine = board.create("review", {"part_ids": [126], "note": "to LM2596"})
    board.create("review", {"part_ids": [127], "note": "inna"})
    board.take([mine["id"]], "agent")
    batch = board.record("review", {"jobs": [mine["id"]], "part_ids": [126]}, "agent")
    board.finish(batch["id"], note="#126: nazwa poprawiona na LM2596")
    (got,) = board.for_part("review", 126)
    assert got["id"] == mine["id"] and got["state"] == "done"
    assert got["batch_result"] == "#126: nazwa poprawiona na LM2596"


async def test_mcp_review_batch_carries_the_note_and_rules(hub, monkeypatch):
    monkeypatch.setattr(mcp_server, "get_store", lambda: hub)
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: JobBoard(hub.path))
    JobBoard(hub.path).create("review", {"part_ids": [127], "note": "To BC557, nie BC547"})
    (text,) = await mcp_server.take_jobs("review")
    assert "review" in text and "#127" in text and "NOTATKA CZŁOWIEKA: To BC557, nie BC547" in text
    assert "part_photos" in text and "finish_job(" in text
    assert await mcp_server.take_jobs("review") == ["Brak zleceń: review."]


async def test_part_photos_shows_own_photo_and_skips_foreign_address(hub, queue, monkeypatch):
    monkeypatch.setattr(mcp_server, "get_store", lambda: hub)
    monkeypatch.setattr(mcp_server, "get_queue", lambda: queue)
    folder = queue.photo_dir / "parts"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "126-a.jpg").write_bytes(_jpeg())
    await hub.add_part_photo(126, "https://hub.example/api/warsztat/photo/126-a.jpg", "własne")
    await hub.add_part_photo(126, "https://elsewhere.example/x.jpg", "obce")
    head, *images = await mcp_server.part_photos("#126")
    assert len(images) == 1 and images[0].data[:2] == b"\xff\xd8"
    assert "obraz nr 1" in head and "poza hubem" in head


async def test_part_update_can_change_the_category(hub, monkeypatch):
    monkeypatch.setattr(mcp_server, "get_store", lambda: hub)
    current = (await hub.get_part(127)).category.id
    other = next(c for c in await hub.list_categories() if c.id != current)
    out = await mcp_server.part_update("#127", category_id=other.id)
    assert "category" in out
    assert (await hub.get_part(127)).category.id == other.id


def test_api_review_note_makes_a_job_replaces_a_waiting_one_and_cancels(client):
    assert client.post("/api/hub/parts/126/review", json={"note": "  "}).status_code == 400
    first = client.post("/api/hub/parts/126/review", json={"note": "to LM2596"}).json()
    assert first["job"]["kind"] == "review" and first["jobs"][0]["note"] == "to LM2596"
    second = client.post("/api/hub/parts/126/review", json={"note": "jednak LM2576"}).json()
    assert client.get("/api/jobs/pending").json()["review"] == 1
    jobs = client.get("/api/hub/parts/126/review").json()["jobs"]
    assert jobs[0]["id"] == second["job"]["id"] and jobs[0]["state"] == "open"
    assert jobs[1]["cancelled"] and jobs[1]["answer"] == ""
    after = client.delete(f"/api/hub/review-jobs/{second['job']['id']}").json()
    assert after["jobs"][0]["state"] == "failed"
    assert client.get("/api/jobs/pending").json()["review"] == 0
    assert client.post("/api/hub/parts/999999/review", json={"note": "x"}).status_code == 404
