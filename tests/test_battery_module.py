"""Battery tester module (stage 14.2): the bench driver's result becomes a unit
measurement in the hub — driver (with a DL24 simulator) → real hub app."""

import base64
import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent import battery as bt
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hobbylab-bench"))
sys.path.insert(0, str(ROOT / "hobbylab-bench" / "tests"))
from hobbylab_bench.drivers import battery as drv_mod  # noqa: E402
from test_battery_driver import FakeDl24, run_to_end  # noqa: E402


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    monkeypatch.setattr(drv_mod.time, "sleep", lambda s: None)
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    cat = await store.create_category("Akumulatory")
    part = await store.create_part("Ogniwo 18650 Li-ion z odzysku", cat.id)
    (a4,) = await store.add_units(part.id, labels=["A4"])
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "q"),
    )
    with TestClient(app) as client:
        code = app.state.benches.pairing.new_code()["code"]
        token = app.state.benches.pairing.redeem(code, "Stół")["token"]
        yield client, token, a4


def driver_posting_to(client, token, tmp_path, dev):
    def sender(run, data):
        body = {**run, "csv_b64": base64.b64encode(data).decode()}
        res = client.post("/api/hub/bench/battery/result", json=body, headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200, res.text

    d = drv_mod.BatteryDriver(opener=lambda p: dev, data_dir=tmp_path / "bench", sender=sender, sleep=lambda s: None)
    d.paths = ["/dev/x"]
    d.connect()
    return d


def test_finished_test_lands_on_the_unit_with_chart(hub, tmp_path):
    client, token, a4 = hub
    dev = FakeDl24()
    d = driver_posting_to(client, token, tmp_path, dev)
    run_to_end(d, dev, 2805, a4["id"])
    unit = client.get("/api/hub/units/A4").json()
    m = unit["history"][-1]
    assert m["kind"] == "capacity" and m["outcome"] == "cutoff" and m["result"] == "1500 mAh"
    assert m["source"] == "dl24"
    chart = next(f for f in m["files"] if f["kind"] == "chart")
    img = Image.open(io.BytesIO(client.get(chart["url"]).content))
    assert img.size == (bt.W, bt.H)
    # the same run sent again is not a second measurement
    body = {**d.run, "csv_b64": ""}
    again = client.post("/api/hub/bench/battery/result", json=body, headers={"Authorization": f"Bearer {token}"})
    assert again.json()["duplicate"]
    assert len(client.get("/api/hub/units/A4").json()["history"]) == 1


def test_interrupted_test_has_no_capacity(hub, tmp_path):
    client, token, _ = hub
    dev = FakeDl24()
    d = driver_posting_to(client, token, tmp_path, dev)
    run_to_end(d, dev, 3460, hub[2]["id"])
    assert d.run["sent"], d.run.get("send_error")
    m = client.get("/api/hub/units/A4").json()["last"]
    assert m["outcome"] == "unknown" and m["result"] == "" and "nie jest pojemność" in m["note"]


def test_result_needs_the_bench_key(hub):
    client, _, a4 = hub
    res = client.post("/api/hub/bench/battery/result", json={"id": "x"})
    assert res.status_code == 401


def test_units_for_the_screen(hub):
    client, _, a4 = hub
    out = client.get("/api/hub/battery/units").json()
    assert out["units"][0]["label"] == "A4" and out["units"][0]["battery"]
    assert any(p["name"].startswith("Ogniwo 18650") for p in out["parts"])


def test_battery_is_a_bench_module():
    from bom_agent.bench import DRIVER_OF_MODULE

    assert DRIVER_OF_MODULE["battery"] == "battery"
