"""Stage 7: bench modules set in the app and shown through the hub."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from bom_agent import app_settings
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.web import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    monkeypatch.setenv("KADR_URL", "http://cam.local:8097")
    monkeypatch.setenv("TESTER_URL", "http://tester.local:8098")
    monkeypatch.setenv("TESTER_TOKEN", "secret-token-1234")
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "HUB_DB_PATH": str(tmp_path / "hub.db")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    seen = []

    def module(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "down.local":
            raise httpx.ConnectError("refused")
        if request.url.path == "/go-home":
            return httpx.Response(302, headers={"location": "/"}, stream=httpx.ByteStream(b""))
        body = json.dumps({"path": request.url.path, "q": request.url.query.decode()})
        # A stream, like a real module's answer (the proxy reads it raw).
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=httpx.ByteStream(body.encode()),
        )

    app.state.module_proxy._client = httpx.AsyncClient(transport=httpx.MockTransport(module))
    with TestClient(app) as c:
        c.seen = seen
        yield c


def test_env_gives_starting_values_and_the_app_overrides_them(client):
    conf = app_settings.module_config()
    assert conf["camera"]["url"] == "http://cam.local:8097"
    assert conf["tester"]["token"] == "secret-token-1234"
    view = {m["key"]: m for m in app_settings.modules_view()}
    assert view["tester"]["token"] == "…1234"  # never the whole key
    changed = client.put("/api/hub/modules/camera", json={"url": "http://other:9000/"}).json()
    camera = next(m for m in changed["modules"] if m["key"] == "camera")
    assert camera["url"] == "http://other:9000" and camera["online"]
    assert client.put("/api/hub/modules/camera", json={"url": "ftp://x"}).status_code == 400
    assert client.put("/api/hub/modules/fridge", json={"url": "http://x"}).status_code == 400


def test_module_pages_pass_through_with_the_key_added(client):
    got = client.get("/api/hub/modules/tester/call/api/status?lang=pl")
    assert got.status_code == 200 and got.json() == {"path": "/api/status", "q": "lang=pl"}
    forwarded = client.seen[-1]
    assert forwarded.headers["authorization"] == "Bearer secret-token-1234"
    assert forwarded.url.host == "tester.local"
    # The browser's own cookies and credentials do not reach the module.
    client.get("/api/hub/modules/camera/call/state", headers={"Cookie": "a=b", "Authorization": "Bearer x"})
    assert "cookie" not in client.seen[-1].headers and "authorization" not in client.seen[-1].headers


def test_unavailable_and_unset_modules(client):
    client.put("/api/hub/modules/tester", json={"url": "http://down.local:1"})
    assert client.get("/api/hub/modules/tester/call/api/status").status_code == 502
    client.put("/api/hub/modules/tester", json={"url": ""})
    assert client.get("/api/hub/modules/tester/call/api/status").status_code == 404
    assert client.get("/api/hub/modules/fridge/call/x").status_code == 404
    # The modules' own pages are not shown in a frame any more.
    assert client.get("/modules/camera/").status_code == 404


def test_module_announces_itself_with_the_pairing_key(client):
    key = client.get("/api/hub/modules/pairing").json()["key"]
    body = {"key": "camera", "url": "http://bench:8097/", "name": "Kadr", "version": "2026.11"}
    assert client.post("/api/hub/modules/announce", json=body).status_code == 401
    bad = {"Authorization": "Bearer nope"}
    assert client.post("/api/hub/modules/announce", json=body, headers=bad).status_code == 401
    ok = client.post(
        "/api/hub/modules/announce", json=body, headers={"Authorization": f"Bearer {key}"}
    )
    assert ok.status_code == 200 and ok.json()["last_seen"]
    camera = next(m for m in client.get("/api/hub/modules").json()["modules"] if m["key"] == "camera")
    assert camera["url"] == "http://bench:8097" and camera["name"] == "Kadr"
    assert camera["version"] == "2026.11" and camera["last_seen"]
    client.get("/api/hub/modules/camera/call/state")
    assert client.seen[-1].url.host == "bench"
    wrong = {"key": "camera", "url": "bench:8097"}
    headers = {"Authorization": f"Bearer {key}"}
    assert client.post("/api/hub/modules/announce", json=wrong, headers=headers).status_code == 400
