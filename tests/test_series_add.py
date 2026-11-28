"""Manual add, series mode (manual-add mock-up 12): a whole tray row by row."""

import pytest

from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.manual_add import series_row
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def setup(tmp_path):
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    return store, IntakeQueue(db, tmp_path / "photos")


async def test_rows_take_compartments_in_order_and_known_parts_get_stock(setup):
    store, queue = setup
    first = await series_row(
        store, queue,
        {"text": "100 nF 0805", "quantity": {"kind": "approx", "n": 200},
         "box": 11, "per_slot": True, "taken": [], "part_id": 127},
    )
    assert first["kind"] == "stock" and first["created_box"]
    slot1 = await store.get_location(first["box"])
    assert slot1.code == "A/A1/01" and slot1.name == "Przegroda 01"
    part = await store.get_part(127, full=False)
    assert any(e.location and e.location.id == first["box"] for e in part.stock)

    second = await series_row(
        store, queue,
        {"text": "1N4148 dioda", "quantity": {"kind": "exact", "n": 40},
         "box": 11, "per_slot": True, "taken": [first["box"]]},
    )
    assert second["kind"] == "review" and second["label"].startswith("P")
    assert (await store.get_location(second["box"])).code == "A/A1/02"
    item = await queue.get(second["item_id"])
    assert item.location_hint == "A/A1/02"


async def test_an_empty_compartment_is_used_before_a_new_one(setup):
    store, queue = setup
    empty = await store.create_location("Przegroda 01", 11)
    out = await series_row(
        store, queue,
        {"text": "x", "quantity": {"kind": "some"}, "box": 11, "per_slot": True},
    )
    assert out["box"] == empty.id and not out["created_box"]


async def test_undo_of_a_stock_row_takes_back_stock_and_new_compartment(setup):
    store, queue = setup
    out = await series_row(
        store, queue,
        {"quantity": {"kind": "exact", "n": 3}, "box": 11, "per_slot": True, "part_id": 126},
    )
    for entry in await store.history():
        await store.undo(entry["batch"])
    assert all(loc.id != out["box"] for loc in await store.list_locations())


async def test_web_series_row(tmp_path):
    from fastapi.testclient import TestClient

    from bom_agent.config import load_settings
    from bom_agent.web import create_app

    hub = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), hub)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite",
                       "HUB_DB_PATH": str(tmp_path / "hub.db")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as client:
        out = client.post("/api/hub/series/row", json={
            "quantity": {"kind": "exact", "n": 2}, "box": 11, "per_slot": True, "part_id": 126})
        assert out.status_code == 201
        body = out.json()
        assert body["card"]["id"] == 126 and body["boxes"] and body["batch"]
        assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
        bad = client.post("/api/hub/series/row", json={"text": "", "quantity": {"kind": "some"}})
        assert bad.status_code == 409
