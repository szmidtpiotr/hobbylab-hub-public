"""USB chargers, power banks and cables (stage 14.6): rules and the hub API with
the bench driver on a simulator."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bom_agent import power_sources as ps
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
from test_battery_driver import Charger  # noqa: E402


def test_nominal_of():
    assert ps.nominal_of(4.97) == 5 and ps.nominal_of(20.3) == 20 and ps.nominal_of(7.0) == 0


def test_charger_voltage_detected(hub):
    client, dev, driver, s1 = hub
    job = charger_done(client, s1["id"], {})
    assert job["state"] == "done" and job["nominal_v"] == 5 and job["max_a"] == 3.0


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def test_min_voltage():
    assert ps.min_voltage(5) == 4.75 and ps.min_voltage(9) == 8.55


def test_charger_result_against_label():
    pts = [[500, 500, 5050], [1000, 1000, 4950], [1500, 1500, 4800], [2000, 1990, 4700]]
    r = ps.charger_result(pts, "voltage_drop", 5, 2.0)
    assert r["held_a"] == 1.5 and r["state"] == "weak" and "75%" in r["text"]
    assert ps.charger_result(pts, "voltage_drop", 5, None)["state"] is None


def test_charger_not_judged_beyond_what_the_test_reached():
    pts = [[1000, 1000, 20000], [2000, 2000, 19950], [3000, 3000, 19900]]
    r = ps.charger_result(pts, "power_limit", 20, 5.0)
    assert r["state"] is None and "co najmniej 3,00 A" in r["text"]


def test_charger_declared_power():
    pts = [[1000, 1000, 5050], [2000, 2000, 4950], [3000, 3000, 4800]]
    r = ps.charger_result(pts, "max_current", 5, None, 100)
    assert r["share_w"] == 14 and "z 100 W z naklejki" in r["text"]
    r = ps.charger_result(pts[:2], "voltage_drop", 5, None, 15)  # 15 W at 5 V = 3 A
    assert r["state"] == "bad" and r["share"] == 67  # 2 A of 3 A


def test_current_from_power_stays_within_usb():
    assert ps.current_from_power(100, 5) == 3.0
    assert ps.current_from_power(100, 20) == 5.0
    assert ps.current_from_power(10, 5) == 2.0
    pts = [[1000, 1000, 5050], [2000, 2000, 4950], [3000, 3000, 4800]]
    r = ps.charger_result(pts, "max_current", 5, None, 100)
    assert r["state"] == "good" and r["share"] == 100  # 100 W at 5 V promises 3 A, it held 3 A


def test_powerbank_needs_the_switch_off_to_judge():
    run = {"current_a": 1.0, "outcome": "source_off", "result": {"wh": 20.0, "mah": 4000}}
    assert ps.powerbank_result(run, 10000)["state"] == "weak"  # 20 / 37 Wh = 54 %
    run["outcome"] = "user_stop"
    assert ps.powerbank_result(run, 10000)["state"] is None


def test_cable_needs_the_reference():
    assert ps.cable_result(420, 180)["r_cable"] == 240
    assert ps.cable_result(420, None)["state"] is None
    assert ps.cable_result(700, 180)["state"] == "bad"


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    monkeypatch.setattr(drv_mod.time, "sleep", lambda s: None)
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    cat = await store.create_category("Zasilanie")
    charger = await store.create_part("Ładowarka USB 5 V 2 A", cat.id)
    (s1,) = await store.add_units(charger.id, labels=["S1"])
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "q"),
    )
    dev = Charger(limit_ma=1600)
    driver = drv_mod.BatteryDriver(opener=lambda p: dev, data_dir=tmp_path / "bench", sender=lambda r, d: None,
                                   sleep=lambda s: None)
    driver.paths = ["/dev/x"]
    driver.connect()

    async def relay(module, method, path, query, headers, body):
        payload = json.loads(body) if body else {}
        status, data = {
            "api/sweep": lambda: driver.sweep(payload), "api/quick": lambda: driver.quick(payload),
            "api/start": lambda: driver.begin(payload),
            "api/status": lambda: (200, {**driver.status(), "live": {**driver.port.live(), "at": _now()}}),
        }[path]()

        async def chunks():
            yield json.dumps(data).encode()

        return status, {"content-type": "application/json"}, chunks()

    with TestClient(app) as client:
        app.state.benches.relay = relay
        yield client, dev, driver, s1


def charger_done(client, unit_id, body):
    """Start a charger test and wait for the background job."""
    import time

    out = client.post(f"/api/hub/battery/units/{unit_id}/charger", json=body)
    assert out.status_code == 200, out.text
    for _ in range(100):
        job = client.get(f"/api/hub/battery/units/{unit_id}/charger").json()
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("charger test did not finish")


def test_sweep_plan():
    assert ps.sweep_plan(5) == {"max_a": 3.0, "step_a": 0.2, "dwell_s": 1.5}
    assert ps.sweep_plan(20)["max_a"] == 3.25 and ps.sweep_plan(20)["step_a"] == 0.25
    assert ps.sweep_plan(5, 1.0)["step_a"] == 0.1


def test_charger_test_saves_result_and_chart(hub):
    client, dev, driver, s1 = hub
    job = charger_done(client, s1["id"], {"nominal_v": 5, "max_a": 3, "label_a": 2})
    assert job["state"] == "done", job
    assert job["result"]["held_a"] == 1.6 and job["result"]["state"] == "weak"  # 80 % of the label
    unit = client.get(f"/api/hub/units/{s1['id']}").json()
    m = unit["history"][-1]
    assert m["kind"] == "charger" and m["result"] == "1,60 A"
    assert {f["kind"] for f in m["files"]} == {"chart", "data"}


def test_charger_wrong_voltage_on_the_trigger(hub):
    client, dev, driver, s1 = hub
    res = client.post(f"/api/hub/battery/units/{s1['id']}/charger", json={"nominal_v": 9, "max_a": 2})
    assert res.status_code == 409 and "wyzwalacz" in res.json()["detail"]


def test_cable_with_reference(hub):
    client, dev, driver, s1 = hub
    dev.r_mohm = 200
    assert client.post("/api/hub/battery/cable", json={"phase": "reference"}).json()["reference_mohm"] == 200
    dev.r_mohm = 500
    out = client.post("/api/hub/battery/cable", json={"phase": "cable", "unit_id": s1["id"]}).json()
    assert out["result"]["r_cable"] == 300 and out["result"]["state"] == "weak"


def test_powerbank_start(hub):
    client, dev, driver, s1 = hub
    out = client.post(f"/api/hub/battery/units/{s1['id']}/powerbank", json={"label_mah": 10000})
    assert out.status_code == 200, out.text
    assert driver.run["kind"] == "powerbank" and driver.run["label_mah"] == 10000


def test_stale_reading_is_not_a_running_test(hub):
    client, dev, driver, s1 = hub
    import bom_agent.web_battery  # noqa: F401

    old = {**driver.port.live(), "on": 1, "at": "2026-11-19T10:24:31+00:00"}

    async def relay(module, method, path, query, headers, body):
        async def chunks():
            yield json.dumps({**driver.status(), "live": old}).encode()

        return 200, {"content-type": "application/json"}, chunks()

    client.app.state.benches.relay = relay
    res = client.post(f"/api/hub/battery/units/{s1['id']}/charger", json={"max_a": 3})
    assert res.status_code == 409 and "Brak świeżego odczytu" in res.json()["detail"]
