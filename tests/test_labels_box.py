"""Box labels: the box code and name, a QR to the box (Piotr, 2026-11-19)."""

import asyncio
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.labels import default_box_fields, qr_url, render_png, strip_text
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.store.types import Location
from bom_agent.web import create_app
from tests.fake_partdb import sample

BASE = "https://hobbylab.example.com/hub"


def test_box_fields_split_code_and_name():
    f = default_box_fields(Location(id=42, name="M07 TRANZYSTORY NPN", path=("M07 TRANZYSTORY NPN",)))
    assert (f.number, f.name, f.prefix, f.link) == ("M07", "TRANZYSTORY NPN", "", "box/42")
    assert f.params == () and f.place == "" and f.legacy_p == "" and f.category == ""


def test_box_qr_opens_the_box():
    f = default_box_fields(Location(id=42, name="M07 TRANZYSTORY NPN"))
    assert qr_url(f, BASE) == "https://hobbylab.example.com/hub/#/box/42"


def test_box_strip_has_no_hash():
    f = default_box_fields(Location(id=42, name="M07 TRANZYSTORY NPN"))
    assert strip_text(f).startswith("M07 TRANZ")


@pytest.mark.parametrize("template", ["strip", "bag", "large"])
def test_box_label_renders_on_every_template(template):
    f = default_box_fields(Location(id=42, name="M07 TRANZYSTORY NPN"))
    assert Image.open(io.BytesIO(render_png(template, f, BASE))).size[0] > 0


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    asyncio.run(import_inventory(PartDbStore(sample()), store))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path)}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        c.box = asyncio.run(store.create_location("M07 TRANZYSTORY NPN", None))
        yield c


class Relay:
    def __init__(self):
        self.calls = []

    async def __call__(self, module, method, path, query, headers, body):
        self.calls.append((method, path, query, body))

        async def chunks():
            yield b'{"ok": true, "media": "12"}'

        return 200, {"content-type": "application/json"}, chunks()


def test_box_defaults(client):
    client.app.state.benches.relay = Relay()
    out = client.get("/api/hub/labels/defaults", params={"box_id": client.box.id}).json()
    assert out["fields"]["number"] == "M07" and out["fields"]["name"] == "TRANZYSTORY NPN"
    assert out["suggested"] == "strip"


def test_box_print_goes_to_the_printer(client):
    relay = Relay()
    client.app.state.benches.relay = relay
    res = client.post("/api/hub/labels/print", json={"box_id": client.box.id, "template": "strip"})
    assert res.status_code == 200
    assert relay.calls[-1][:2] == ("POST", "print") and relay.calls[-1][3].startswith(b"\x89PNG")


def test_unknown_box_is_404(client):
    assert client.post("/api/hub/labels/preview", json={"box_id": 999999, "template": "bag"}).status_code == 404


def test_part_or_box_is_required(client):
    assert client.post("/api/hub/labels/preview", json={"template": "bag"}).status_code == 422
