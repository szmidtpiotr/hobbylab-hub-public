"""Battery types, known cells, verdict (stage 14.3) — pure rules and the hub API
with the bench driver on a DL24 simulator."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bom_agent import battery_profiles as bp
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.units import param
from bom_agent.web import create_app
from tests.fake_partdb import sample

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hobbylab-bench"))
sys.path.insert(0, str(ROOT / "hobbylab-bench" / "tests"))
from hobbylab_bench.drivers import battery as drv_mod  # noqa: E402
from test_battery_driver import FakeDl24  # noqa: E402


# --- pure rules --------------------------------------------------------------------


@pytest.mark.parametrize(("cat", "name", "want"), [
    ("Zasilanie", "Ogniwo 18650 Li-ion z odzysku", "liion"),
    ("Akumulatory", "Akumulator żelowy 12V 7Ah", "lead12"),
    ("Akumulatory", "Akumulator AGM 6 V 4,5 Ah", "lead6"),
    ("Akumulatory", "Eneloop AA", "nimh"),
    ("Akumulatory", "Ogniwo LiFePO4 32700", "lifepo4"),
    ("Moduły", "ESP32", None),
])
def test_guess_type(cat, name, want):
    assert bp.guess_type(cat, name) == want


def test_chargers_and_modules_are_not_battery_parts():
    assert bp.is_battery_part("Zasilanie", "Ogniwo 18650 Li-ion z odzysku")
    assert not bp.is_battery_part("Zasilanie", "Moduł ładowarki Li-Ion TP4056 z zabezpieczeniem (micro-USB)")
    assert not bp.is_battery_part("Zasilanie", "Płytka BMS/ładowania USB-C")
    assert not bp.is_battery_part("Zasilanie", "Moduł zabezpieczenia akumulatora przed głębokim rozładowaniem")
    assert bp.is_battery_part("Zasilanie", "Ogniwo Li-Po Akyga LP753636 3,7V 1000mAh (z zabezpieczeniem)")
    assert not bp.is_battery_part("Zasilanie", "Ogniwo Peltiera TEC1-12706")
    for name in ("Przełącznik kołyskowy KCD3", "Zestaw konektorów nieizolowanych 120 szt.", "Termostat bimetalowy B120"):
        assert not bp.is_battery_part("Przełączniki", name), name


def test_guess_cells_from_the_voltage_in_the_name():
    assert bp.guess_cells("nimh", "Akumulator Ni-MH 2,4 V 15 mAh (2/V15H)") == 2
    assert bp.guess_cells("liion", "Ogniwo Li-Po Akyga LP753636 3,7V 1000mAh") == 1
    assert bp.guess_cells("lead12", "Akumulator żelowy 12V 7Ah") == 6
    assert bp.guess_cells("liion", "Pakiet 11,1 V 3S") == 3
    assert bp.guess_cells("liion", "Ogniwo 18650 z odzysku") == 1


def test_guess_model():
    assert bp.guess_model("Samsung INR18650-30Q") == "samsung-30q"
    assert bp.guess_model("Eneloop Pro AA") == "eneloop-pro-aa"
    assert bp.guess_model("Ogniwo 18650 z odzysku") is None


def test_plan_is_02c_with_type_cutoff():
    assert bp.test_plan("liion", 1, 3000)["current_a"] == 0.6
    assert bp.test_plan("liion", 1, None)["current_a"] == 0.5  # 2500 mAh typical
    lead = bp.test_plan("lead12", None, 7000)
    assert lead["cutoff_v"] == 10.5 and lead["current_a"] == 1.4


@pytest.mark.parametrize(("mv", "code"), [
    (None, "no_reading"), (100, "no_contact"), (4500, "wrong_type"), (1300, "wrong_type_low"),
    (2300, "deep"), (3200, "flat"), (3900, "not_charged"), (4150, None),
])
def test_precheck_liion(mv, code):
    out = bp.precheck("liion", 1, mv)
    assert (out[0]["code"] if out else None) == code


def test_precheck_pack_voltage_scales_with_cells():
    assert bp.precheck("lead12", None, 12900) == []
    assert bp.precheck("lead12", None, 3000)[0]["code"] == "wrong_type_low"


def test_verdict_against_new_and_best_and_resistance():
    v = bp.verdict("liion", capacity_mah=2700, nominal_mah=3000)
    assert v["state"] == "good" and "90% nowego" in bp.verdict_text(v)
    assert bp.verdict("liion", capacity_mah=1700, nominal_mah=3000)["state"] == "bad"
    assert bp.verdict("liion", capacity_mah=1300, best_mah=1640)["state"] == "weak"
    # resistance without the leads' value: shown, does not judge
    raw = bp.verdict("liion", capacity_mah=1600, best_mah=1640, ir_mohm=210)
    assert raw["state"] == "good" and "razem z przewodami" in bp.verdict_text(raw)
    # with it: it judges, and the worse one wins
    assert bp.verdict("liion", capacity_mah=1600, best_mah=1640, ir_mohm=210, lead_mohm=40)["state"] == "bad"
    assert bp.verdict("liion", ir_mohm=90)["state"] is None


# --- hub API with the driver on a simulator ------------------------------------------


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    monkeypatch.setattr(drv_mod.time, "sleep", lambda s: None)
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    cat = await store.create_category("Zasilanie")
    part = await store.create_part("Ogniwo 18650 Li-ion z odzysku", cat.id)
    a1, a2 = await store.add_units(part.id, labels=["A1", "A2"])
    await store.add_measurement(part.id, [param("capacity_mah", "Pojemność", 1640, "mAh")],
                                unit_id=a1["id"], kind="capacity", outcome="cutoff")
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "q"),
    )
    dev = FakeDl24(mv=4150)
    dev.r_mohm = 150
    driver = drv_mod.BatteryDriver(opener=lambda p: dev, data_dir=tmp_path / "bench", sender=lambda r, d: None,
                                   sleep=lambda s: None)
    driver.paths = ["/dev/x"]
    driver.connect()

    async def relay(module, method, path, query, headers, body):
        payload = json.loads(body) if body else {}
        if path == "api/status":
            driver.last = {**driver.port.live(), "at": datetime.now(UTC).isoformat(timespec="seconds")}
            status, data = 200, driver.status()
        elif path == "api/quick":
            status, data = driver.quick(payload)
        elif path == "api/start":
            status, data = driver.begin(payload)
        else:
            status, data = 404, {}

        async def chunks():
            yield json.dumps(data).encode()

        return status, {"content-type": "application/json"}, chunks()

    with TestClient(app) as client:
        app.state.benches.relay = relay
        yield client, dev, a1, a2, part


def test_plan_from_the_category_alone(hub):
    client, dev, a1, a2, part = hub
    out = client.get(f"/api/hub/battery/units/{a2['id']}/plan").json()
    assert out["type"] == "liion" and out["type_source"] == "guess"
    assert out["plan"]["current_a"] == 0.35 and out["plan"]["cutoff_v"] == 2.8  # 0.2C of the best (1640)
    assert out["rest_mv"] == 4150 and out["precheck"] == []


def test_quick_assessment_saves_and_judges(hub):
    client, dev, a1, a2, part = hub
    out = client.post(f"/api/hub/battery/units/{a1['id']}/quick").json()
    assert abs(out["quick"]["ir_mohm"] - 150) < 3
    unit = client.get(f"/api/hub/units/{a1['id']}").json()
    m = unit["history"][-1]
    assert m["kind"] == "resistance" and "razem z przewodami" in m["note"]
    assert unit["status"] == "good"  # 100% of the best, resistance does not judge yet
    assert dev.on == 0


def test_flat_cell_refused_before_start(hub):
    client, dev, a1, a2, part = hub
    dev.mv = 3200
    res = client.post(f"/api/hub/battery/units/{a2['id']}/start", json={})
    assert res.status_code == 409 and res.json()["detail"]["precheck"][0]["code"] == "flat"
    assert dev.on == 0


def test_not_charged_needs_force(hub):
    client, dev, a1, a2, part = hub
    dev.mv = 3900
    assert client.post(f"/api/hub/battery/units/{a2['id']}/start", json={}).status_code == 409
    res = client.post(f"/api/hub/battery/units/{a2['id']}/start", json={"force": True})
    assert res.status_code == 200 and res.json()["run"]["current_a"] == 0.35
    assert res.json()["run"]["temp_max_c"] == 60


def test_type_chosen_by_the_person(hub):
    client, dev, a1, a2, part = hub
    assert client.put(f"/api/hub/battery/parts/{part.id}/type", json={"type": "nimh"}).status_code == 200
    out = client.get(f"/api/hub/battery/units/{a2['id']}/plan").json()
    assert out["type"] == "nimh" and out["type_source"] == "person"
    assert out["precheck"][0]["code"] == "wrong_type"  # 4.15 V is no NiMH cell
    assert client.put(f"/api/hub/battery/parts/{part.id}/type", json={"type": "x"}).status_code == 422


def test_unit_model_gives_percent_of_new(hub):
    client, dev, a1, a2, part = hub
    assert client.patch(f"/api/hub/units/{a1['id']}", json={"model": "nope"}).status_code == 422
    client.patch(f"/api/hub/units/{a1['id']}", json={"model": "samsung-30q"})
    out = client.get(f"/api/hub/battery/units/{a1['id']}/plan").json()
    assert out["nominal_mah"] == 3000 and out["percent_new"] == 55
    assert out["verdict"]["state"] == "bad"
