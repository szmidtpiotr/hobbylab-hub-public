"""P3.1: the deletions the new interface now does at once (with an Undo toast)
must really come back whole through the history. Proofs against the real
endpoints: delete, take the `batch` from the answer, undo, compare."""

import base64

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


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_deleting_a_section_with_boxes_undoes_whole(client, store):
    """The audit's "Niepewne 1": boxes point at a section with ON DELETE SET NULL;
    does undo bring the pointer back? (Decides Undo vs a second tap.)"""
    section = client.post(
        "/api/hub/sections",
        json={"name": "Drony", "mode": "quantity", "for_projects": True},
    ).json()
    sid = next(s["id"] for s in section["sections"] if s["name"] == "Drony")
    boxes = client.get("/api/warsztat/snapshot").json()["boxes"]
    pointed = [boxes[0]["id"], boxes[1]["id"]]
    for bid in pointed:
        assert (
            client.put(
                f"/api/hub/boxes/{bid}/section", json={"section": sid}
            ).status_code
            == 200
        )
    import sqlite3

    def sec_of(bid):
        con = sqlite3.connect(store.path)
        try:
            return con.execute(
                "SELECT section_id FROM location WHERE id = ?", (bid,)
            ).fetchone()[0]
        finally:
            con.close()

    before = {bid: sec_of(bid) for bid in pointed}
    assert set(before.values()) == {sid}, "fixture: the boxes must point at the section"
    out = client.delete(f"/api/hub/sections/{sid}")
    assert out.status_code == 200, out.text
    assert all(s["id"] != sid for s in out.json()["sections"])
    batch = out.json()["batch"]
    assert batch
    assert {bid: sec_of(bid) for bid in pointed} == {
        bid: None for bid in pointed
    }  # the pointer was cleared
    assert client.post(f"/api/history/{batch}/undo").status_code == 200
    assert any(
        s["id"] == sid for s in client.get("/api/hub/sections").json()["sections"]
    )
    assert {bid: sec_of(bid) for bid in pointed} == before


PART = 126  # a part of the fixture inventory


def a_unit_with_two_measurements(client):
    unit = client.post(
        f"/api/hub/parts/{PART}/units",
        json={"labels": ["A5"], "note": "from a drone pack", "status": "good"},
    ).json()["added"][0]
    for kind, name, data in (
        ("capacity", "run.csv", b"t,v\n0,4.1\n"),
        ("voltage", "v.png", b"\x89PNG-fake"),
    ):
        out = client.post(
            f"/api/hub/units/{unit['id']}/measurements",
            json={
                "kind": kind,
                "outcome": "cutoff",
                "note": f"note {kind}",
                "params": [
                    {
                        "key": "capacity_mah",
                        "name": "Capacity",
                        "value": 1630,
                        "unit": "mAh",
                    }
                ],
                "files": [
                    {
                        "name": name,
                        "kind": "data" if kind == "capacity" else "chart",
                        "data_b64": b64(data),
                    }
                ],
            },
        )
        assert out.status_code == 200, out.text
    return unit["id"]


def test_deleting_a_unit_undoes_with_measurements_files_and_label(client):
    uid = a_unit_with_two_measurements(client)
    before = client.get(f"/api/hub/units/{uid}").json()
    assert before["label"] == "A5" and len(before["history"]) == 2
    files = [f for m in before["history"] for f in m["files"]]
    assert len(files) == 2
    out = client.delete(f"/api/hub/units/{uid}")
    assert out.status_code == 200 and out.json()["ok"] is True
    batch = out.json()["batch"]
    assert batch
    assert client.get(f"/api/hub/units/{uid}").status_code == 404
    assert client.get("/api/hub/units/A5").status_code == 404
    for f in files:  # the rows are gone ...
        assert client.get(f["url"]).status_code == 404
    assert client.post(f"/api/history/{batch}/undo").status_code == 200
    after = client.get(f"/api/hub/units/{uid}").json()
    assert after == before  # every field, both measurements, their values and files
    assert client.get("/api/hub/units/A5").json()["id"] == uid
    for f in files:  # ... and the files themselves were never deleted from disk
        assert client.get(f["url"]).status_code == 200


def test_deleting_a_measurement_undoes_with_its_values_and_files(client):
    uid = a_unit_with_two_measurements(client)
    before = client.get(f"/api/hub/units/{uid}").json()
    target = before["history"][0]
    out = client.delete(f"/api/hub/measurements/{target['id']}")
    assert out.status_code == 200
    batch = out.json()["batch"]
    assert batch
    assert len(client.get(f"/api/hub/units/{uid}").json()["history"]) == 1
    assert client.post(f"/api/history/{batch}/undo").status_code == 200
    after = client.get(f"/api/hub/units/{uid}").json()
    assert after == before
    assert (
        after["history"][0]["params"] == target["params"]
        and after["history"][0]["files"]
    )
    assert client.get(after["history"][0]["files"][0]["url"]).status_code == 200


def test_the_answers_still_carry_what_the_old_interface_reads(client):
    uid = a_unit_with_two_measurements(client)
    mid = client.get(f"/api/hub/units/{uid}").json()["history"][0]["id"]
    out = client.delete(f"/api/hub/measurements/{mid}").json()
    assert {"ok", "id", "part_id", "unit_id"} <= set(out)
    out = client.delete(f"/api/hub/units/{uid}").json()
    assert {"ok", "id", "label", "part_id"} <= set(out)
