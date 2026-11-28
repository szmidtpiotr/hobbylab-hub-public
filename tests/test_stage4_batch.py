"""Stage 4: recovery place / place-many and the box `parent` change answer with
the `batch` of their one history operation, so the new interface can offer Undo.
Proofs against the real endpoints: act, take `batch`, undo, compare state."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from bom_agent import recovery as rec
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

PART = 126


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


@pytest.fixture
async def client(tmp_path, monkeypatch, store):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
                "MEDIA_DIR": str(tmp_path / "media"),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def rows(store, sql, args=()):
    con = sqlite3.connect(store.path)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def stock_state(store, part_id):
    return rows(
        store,
        "SELECT id, location_id, amount, accuracy, label, note FROM stock "
        "WHERE part_id = ? ORDER BY id",
        (part_id,),
    )


async def piece_in_slot(store, slot, part_id=PART, amount=3.0):
    """A piece waiting in a recovery slot; returns its stock id."""
    loc = await rec.ensure_slot(store, slot)
    ref = await store.add_stock(
        part_id, amount=amount, accuracy=Accuracy.EXACT, location_id=loc.id
    )
    return int(ref.rsplit("/", 1)[-1]), loc.id


async def a_second_part(store):
    return (await store.list_parts())[1].id


def test_place_answer_has_batch_and_old_keys_and_undo_restores(client, store):
    import asyncio

    lot, slot_id = asyncio.run(piece_in_slot(store, "P1-01"))
    before = stock_state(store, PART)
    out = client.post(f"/api/recovery/lots/{lot}/place", json={"box_id": 10})
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["batch"]
    assert {"part_id", "box_id", "box", "merged"} <= set(body)
    assert body["merged"] is False and body["box_id"] == 10
    assert (lot, 10) in [(r[0], r[1]) for r in stock_state(store, PART)]
    assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
    assert stock_state(store, PART) == before
    assert (lot, slot_id) in [(r[0], r[1]) for r in stock_state(store, PART)]


def test_place_merged_undo(client, store):
    import asyncio

    async def setup():
        existing = await store.add_stock(
            PART, amount=2.0, accuracy=Accuracy.EXACT, location_id=10, label="P7"
        )
        lot, _ = await piece_in_slot(store, "P1-02", amount=3.0)
        return int(existing.rsplit("/", 1)[-1]), lot

    existing, lot = asyncio.run(setup())
    before = stock_state(store, PART)
    out = client.post(f"/api/recovery/lots/{lot}/place", json={"box_id": 10})
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["merged"] is True and body["batch"]
    after = {r[0]: r for r in stock_state(store, PART)}
    assert lot not in after and after[existing][2] == 5.0
    assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
    # Merged case: undo restores both the summed lot (amount, label) and the
    # deleted temporary lot, row by row (id, location, amount, accuracy, label, note).
    assert stock_state(store, PART) == before


def test_place_undo_does_not_bring_back_the_assistant_plan(client, store):
    """DOCUMENTS ACTUAL BEHAVIOUR: the placement plan is dropped by raw SQL
    outside the history, so place + undo leaves the plan gone."""
    import asyncio

    lot, _ = asyncio.run(piece_in_slot(store, "P1-03"))
    asyncio.run(store.set_placements([(PART, 10, "test plan")]))
    assert rows(store, "SELECT COUNT(*) FROM placement WHERE part_id = ?", (PART,))[0][0] == 1
    body = client.post(f"/api/recovery/lots/{lot}/place", json={"box_id": 10}).json()
    assert rows(store, "SELECT COUNT(*) FROM placement WHERE part_id = ?", (PART,))[0][0] == 0
    client.post(f"/api/history/{body['batch']}/undo")
    plan_after = rows(store, "SELECT COUNT(*) FROM placement WHERE part_id = ?", (PART,))[0][0]
    assert plan_after == 0  # NOT restored


def test_place_many_batch_and_one_undo(client, store):
    import asyncio

    async def setup():
        other = await a_second_part(store)
        a, _ = await piece_in_slot(store, "P1-04", PART)
        b, _ = await piece_in_slot(store, "P1-05", other)
        return other, a, b

    other, a, b = asyncio.run(setup())
    before = (stock_state(store, PART), stock_state(store, other))
    out = client.post("/api/recovery/place-many", json={"lots": [a, b], "box_id": 11})
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["batch"] and {"done", "skipped"} <= set(body)
    assert len(body["done"]) == 2 and body["skipped"] == []
    assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
    assert (stock_state(store, PART), stock_state(store, other)) == before


def test_box_parent_batch_and_undo(client, store):
    boxes = client.get("/api/warsztat/snapshot").json()["boxes"]
    child, parent = 11, 10  # fixture: "Kuweta A1" is under "Karton A"
    before = rows(store, "SELECT id, parent_id, name FROM location ORDER BY id")
    out = client.post(f"/api/warsztat/boxes/{child}/parent", json={"parent": None})
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["batch"] and "boxes" in body
    assert rows(store, "SELECT parent_id FROM location WHERE id = ?", (child,))[0][0] is None
    assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
    assert rows(store, "SELECT id, parent_id, name FROM location ORDER BY id") == before
    assert rows(store, "SELECT parent_id FROM location WHERE id = ?", (child,))[0][0] == parent
    assert boxes  # snapshot works
