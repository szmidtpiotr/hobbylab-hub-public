"""Picking a project's parts by scanning bag labels (spec 2026-11-18, stage 2)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    asyncio.run(import_inventory(PartDbStore(sample()), store))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


@pytest.fixture
def project(client):
    pid = client.post("/api/hub/projects", json={"name": "Czujnik", "goal": "test"}).json()["id"]
    client.post(f"/api/hub/projects/{pid}/items", json={"items": [
        {"wanted": "PIR", "qty": 2, "part_id": 126},
        {"wanted": "BC547", "qty": 3, "part_id": 127},
    ]})
    return pid


def pick(client, pid, part_id, deduct=False):
    res = client.post(f"/api/hub/projects/{pid}/pick", json={"part_id": part_id, "deduct": deduct})
    assert res.status_code == 200, res.text
    return res.json()


def amount(client, part_id):
    return client.get(f"/api/warsztat/parts/{part_id}").json()["row"]["q"]


def test_first_scan_ticks_the_item_and_says_how_many(client, project):
    out = pick(client, project, 126)
    assert out["status"] == "picked" and out["take"] == 2 and out["item"]["part_id"] == 126
    items = client.get(f"/api/hub/projects/{project}").json()["items"]
    assert [bool(i["picked_at"]) for i in items] == [True, False]


def test_second_scan_of_same_bag_does_not_deduct_again(client, project):
    before = amount(client, 126)
    assert pick(client, project, 126, deduct=True)["deducted"] is True
    after_first = amount(client, 126)
    out = pick(client, project, 126, deduct=True)
    assert out["status"] == "already" and out["deducted"] is False
    assert amount(client, 126) == after_first != before


def test_deduct_takes_qty_from_counted_stock(client, project):
    pick(client, project, 126, deduct=True)
    assert amount(client, 126)["n"] == 0  # 2 on stock, 2 needed


def test_deduct_is_ignored_for_approximate_stock(client, project):
    before = amount(client, 127)
    out = pick(client, project, 127, deduct=True)
    assert out["status"] == "picked" and out["deducted"] is False and out["why_not"]
    assert amount(client, 127) == before


def test_part_not_on_the_list(client, project):
    out = pick(client, project, 128)
    assert out["status"] == "not_on_list" and out["item"] is None


def test_number_that_does_not_exist(client, project):
    assert pick(client, project, 999999)["status"] == "no_such_part"



def _total(store, part_id):
    return sum(float(e.amount or 0) for e in asyncio.run(store.get_part(part_id)).stock)


def test_deduct_spreads_over_counted_entries(client, project):
    from bom_agent.store.types import Accuracy

    store = client.app.state.store
    first = asyncio.run(store.get_part(126)).stock[0]
    asyncio.run(store.update_stock(first.id, amount=3))
    asyncio.run(store.add_stock(126, amount=3, accuracy=Accuracy.EXACT))
    item = client.get(f"/api/hub/projects/{project}").json()["items"][0]
    client.patch(f"/api/hub/projects/items/{item['id']}", json={"qty": 5})
    out = pick(client, project, 126, deduct=True)
    assert out["deducted"] is True and out["why_not"] == ""
    assert _total(store, 126) == 1


def test_deduct_short_says_so(client, project):
    store = client.app.state.store
    item = client.get(f"/api/hub/projects/{project}").json()["items"][0]
    client.patch(f"/api/hub/projects/items/{item['id']}", json={"qty": 5})  # 2 on stock
    out = pick(client, project, 126, deduct=True)
    assert out["deducted"] is True and out["why_not"] == "short"
    assert _total(store, 126) == 0
