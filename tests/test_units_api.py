"""Units API and unit labels (ADR-041, stage 14.1)."""

import base64
import io
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.labels import render_unit_png, unit_qr_url
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample
from tests.test_labels_api import FakeRelay


@pytest.fixture
async def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def test_part_without_units_lists_none(client):
    assert client.get("/api/hub/parts/126/units").json() == {"units": []}
    assert client.get("/api/hub/parts/999/units").status_code == 404


def test_add_update_measure_and_read_a_unit(client):
    out = client.post("/api/hub/parts/126/units", json={"count": 2}).json()
    assert [x["label"] for x in out["added"]] == ["S1", "S2"]
    s1 = out["added"][0]["id"]
    res = client.patch(f"/api/hub/units/{s1}", json={"status": "good", "note": "ok"})
    assert res.json()["status"] == "good"
    assert client.patch(f"/api/hub/units/{s1}", json={"label": "S2"}).status_code == 409
    assert client.patch(f"/api/hub/units/{s1}", json={"color": "x"}).status_code == 422
    png = base64.b64encode(b"\x89PNG-chart").decode()
    body = {
        "kind": "capacity", "outcome": "cutoff", "source": "import",
        "params": [{"key": "capacity_mah", "name": "Capacity", "value_num": 1630, "unit": "mAh", "display": "1630 mAh"}],
        "files": [{"name": "chart.png", "kind": "chart", "data_b64": png}],
    }
    unit = client.post(f"/api/hub/units/{s1}/measurements", json=body).json()
    assert unit["last"]["result"] == "1630 mAh"
    url = unit["history"][0]["files"][0]["url"]
    assert client.get(url).content == b"\x89PNG-chart"
    by_label = client.get("/api/hub/units/s1").json()
    assert by_label["id"] == s1 and by_label["part"]["id"] == 126
    assert client.get("/api/hub/units").json()["units"][0]["label"] == "S1"
    assert client.get("/api/hub/units/Q77").status_code == 404
    # the part's own card does not show the unit's values as parameters
    card = client.get("/api/warsztat/parts/126").json()
    assert "1630" not in str(card.get("params"))


def test_short_unit_link_redirects(client):
    for path in ("/U/A5", "/u/a5"):
        res = client.get(path, follow_redirects=False)
        assert res.status_code == 302 and res.headers["location"] == "/hub/#/unit/A5"


def test_unit_qr_is_short_and_small():
    assert unit_qr_url("A5", "https://hobbylab.example.com/hub") == "HTTPS://HOBBYLAB.EXAMPLE.COM/U/A5"
    strip = Image.open(io.BytesIO(render_unit_png("strip", "A5", "x", "https://hobbylab.example.com/hub")))
    assert strip.width < 280  # the code is about 7.4 mm, not 10.5


def test_unit_label_preview_and_print(client):
    (unit,) = client.post("/api/hub/parts/126/units", json={"labels": ["S9"]}).json()["added"]
    res = client.post(f"/api/hub/units/{unit['id']}/label/preview", json={"template": "strip"})
    assert Image.open(io.BytesIO(res.content)).height == 306
    relay = FakeRelay()
    client.app.state.benches.relay = relay
    assert client.post(f"/api/hub/units/{unit['id']}/label/print", json={"template": "strip"}).json()["ok"]
    assert relay.calls[0][3] == "label=29&media=any"


@pytest.mark.parametrize("template", ["strip", "bag"])
def test_unit_label_qr_decodes(template, tmp_path):
    zbarimg = shutil.which("zbarimg")
    if not zbarimg:
        pytest.skip("zbarimg not installed")
    url = "https://hobbylab.example.com/hub"
    path = tmp_path / "label.png"
    path.write_bytes(render_unit_png(template, "A5", "Ogniwo 18650 Li-ion z odzysku", url))
    out = subprocess.run([zbarimg, "--raw", "-q", str(path)], capture_output=True, text=True).stdout
    # the split 12 mm roll prints the code twice, once per strip
    assert out.split() == [unit_qr_url("A5", url)] * (2 if template == "strip" else 1)
