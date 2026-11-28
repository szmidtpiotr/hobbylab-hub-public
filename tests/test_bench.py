"""ADR-030: a bench connects to the hub and the hub relays screen calls to it."""

import json
import struct
import threading

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.web import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "HUB_DB_PATH": str(tmp_path / "hub.db")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def pair(client):
    code = client.post("/api/hub/bench/code").json()["code"]
    out = client.post("/api/hub/bench/pair", json={"code": code, "name": "Stół"}).json()
    assert client.post("/api/hub/bench/pair", json={"code": code}).status_code == 400  # one-time
    return out


def test_pairing_hello_attach_and_relay(client):
    bench = pair(client)
    cam = "/dev/v4l/by-id/usb-Insta360_Insta360_Link-video-index0"
    with client.websocket_connect("/api/hub/bench/ws", headers={"Authorization": f"Bearer {bench['token']}"}) as ws:
        ws.send_text(json.dumps({"t": "hello", "name": "Stół", "version": "0.1.0",
                                 "devices": [{"path": cam, "kind": "camera", "name": "Insta360 Link"}], "drivers": ["camera"]}))
        assert json.loads(ws.receive_text()) == {"t": "attach", "drivers": {}}
        view = client.get("/api/hub/benches").json()["benches"][0]
        assert view["online"] and view["devices"][0]["path"] == cam and view["version"] == "0.1.0"

        client.put(f"/api/hub/benches/{bench['bench_id']}/modules/camera", json={"paths": [cam]})
        assert json.loads(ws.receive_text()) == {"t": "attach", "drivers": {"camera": {"paths": [cam]}}}
        ws.send_text(json.dumps({"t": "drivers", "drivers": {"camera": {"ok": True}}}))

        got = {}

        def screen():
            got["r"] = client.get("/api/hub/modules/camera/call/state?x=1")

        th = threading.Thread(target=screen)
        th.start()
        req = json.loads(ws.receive_text())
        assert req["t"] == "req" and req["driver"] == "camera" and req["path"] == "state" and req["query"] == "x=1"
        ws.send_text(json.dumps({"t": "res", "id": req["id"], "status": 200, "headers": {"content-type": "application/json"}}))
        ws.send_bytes(struct.pack(">I", req["id"]) + b'{"camera": ')
        ws.send_bytes(struct.pack(">I", req["id"]) + b'"stol"}')
        ws.send_text(json.dumps({"t": "end", "id": req["id"]}))
        th.join(5)
        assert got["r"].status_code == 200 and got["r"].json() == {"camera": "stol"}
        status = client.get("/api/hub/status").json()["modules"]
        assert {"key": "camera", "online": True, "bench": True} in status


def test_wrong_key_is_refused_and_offline_bench_answers_502(client):
    bench = pair(client)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/hub/bench/ws", headers={"Authorization": "Bearer nope"}) as ws:
            ws.receive_text()
    client.put(f"/api/hub/benches/{bench['bench_id']}/modules/tester", json={"paths": ["/dev/ttyACM0"]})
    assert client.get("/api/hub/modules/tester/call/api/status").status_code == 502
    assert client.delete(f"/api/hub/benches/{bench['bench_id']}").json() == {"benches": []}
