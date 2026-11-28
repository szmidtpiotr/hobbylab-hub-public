"""Bag labels: defaults, preview and print through the bench (spec 2026-11-18)."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent.bench import DRIVER_OF_MODULE, BenchUnavailable
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample


@pytest.fixture
async def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path)}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


class FakeRelay:
    def __init__(self, fail: bool = False):
        self.calls = []
        self.fail = fail

    async def __call__(self, module, method, path, query, headers, body):
        if self.fail:
            raise BenchUnavailable("Stanowisko z tym urządzeniem nie jest połączone")
        self.calls.append((module, method, path, query, body))

        async def chunks():
            yield b'{"ok": true}'

        return 200, {"content-type": "application/json"}, chunks()


def test_printer_is_a_bench_module():
    assert DRIVER_OF_MODULE["printer"] == "printer"


def test_defaults_carry_part_fields(client):
    out = client.get("/api/hub/labels/defaults", params={"part_id": 126, "template": "bag"}).json()
    assert out["fields"]["number"] == "126"
    assert {t["id"] for t in out["templates"]} == {"strip", "bag", "large"}


def test_preview_uses_edited_fields_without_changing_part(client):
    before = client.get("/api/warsztat/parts/126").json()["name"]
    body = {"part_id": 126, "template": "bag", "fields": {"name": "Inna nazwa"}}
    res = client.post("/api/hub/labels/preview", json=body)
    assert res.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(res.content)).height == 306
    plain = client.post("/api/hub/labels/preview", json={"part_id": 126, "template": "bag"}).content
    assert plain != res.content
    assert client.get("/api/warsztat/parts/126").json()["name"] == before


def test_print_sends_png_to_printer_and_marks_part(client):
    relay = FakeRelay()
    client.app.state.benches.relay = relay
    res = client.post("/api/hub/labels/print", json={"part_id": 126, "template": "bag"})
    assert res.status_code == 200 and res.json()["ok"]
    module, method, path, query, body = relay.calls[0]
    assert (module, method, path, query) == ("printer", "POST", "print", "label=29")
    assert body.startswith(b"\x89PNG")
    assert client.get("/api/warsztat/parts/126").json()["labeled"]["template"] == "bag"


def test_print_without_bench_is_502_and_part_not_marked(client):
    client.app.state.benches.relay = FakeRelay(fail=True)
    res = client.post("/api/hub/labels/print", json={"part_id": 126, "template": "bag"})
    assert res.status_code == 502 and "Stanowisko" in res.json()["detail"]
    assert client.get("/api/warsztat/parts/126").json()["labeled"] is None


def test_unknown_part_is_404(client):
    res = client.post("/api/hub/labels/preview", json={"part_id": 999999, "template": "bag"})
    assert res.status_code == 404


def test_unknown_template_is_422(client):
    assert client.post("/api/hub/labels/preview", json={"part_id": 126, "template": "huge"}).status_code == 422


class DriverError(FakeRelay):
    async def __call__(self, module, method, path, query, headers, body):
        async def chunks():
            yield '{"error": "drukarka etykiet nie jest podłączona"}'.encode()

        return 503, {"content-type": "application/json"}, chunks()


def test_driver_error_is_readable_and_part_not_marked(client):
    client.app.state.benches.relay = DriverError()
    res = client.post("/api/hub/labels/print", json={"part_id": 126, "template": "bag"})
    assert res.status_code == 502
    assert res.json()["detail"] == "Drukarka: drukarka etykiet nie jest podłączona"
    assert client.get("/api/warsztat/parts/126").json()["labeled"] is None



def test_strip_goes_out_as_a_29mm_job_without_media_check(client):
    relay = FakeRelay()
    client.app.state.benches.relay = relay
    assert client.post("/api/hub/labels/print", json={"part_id": 126, "template": "strip"}).status_code == 200
    assert relay.calls[0][3] == "label=29&media=any"


class StatusRelay(FakeRelay):
    def __init__(self, media):
        super().__init__()
        self.media = media

    async def __call__(self, module, method, path, query, headers, body):
        self.calls.append((module, method, path, query, body))

        async def chunks():
            yield json.dumps({"ok": True, "media": self.media}).encode()

        return 200, {"content-type": "application/json"}, chunks()


@pytest.mark.parametrize("media,template", [("62", "large"), ("29", "bag"), ("12", "strip"), ("29x90", "bag")])
def test_defaults_suggest_the_template_of_the_loaded_roll(client, media, template):
    relay = StatusRelay(media)
    client.app.state.benches.relay = relay
    out = client.get("/api/hub/labels/defaults", params={"part_id": 126}).json()
    assert out["printer"]["media"] == media
    assert out["suggested"] == template
    assert relay.calls[0][:3] == ("printer", "GET", "api/status")


def test_defaults_without_bench_still_open(client):
    client.app.state.benches.relay = FakeRelay(fail=True)
    out = client.get("/api/hub/labels/defaults", params={"part_id": 126}).json()
    assert out["printer"] is None and out["suggested"] == "bag"
