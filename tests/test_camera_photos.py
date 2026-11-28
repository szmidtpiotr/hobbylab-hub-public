"""ADR-030 pt 5: the hub keeps a copy of the bench camera's photos and shows
them when the bench is off (read only)."""

import hashlib
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent import backup
from bom_agent.camera_photos import PhotoError, PhotoStore, store_dir
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app


def jpeg(color=(200, 30, 30), size=(64, 36)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


def meta(pid, **extra) -> bytes:
    return json.dumps({"id": pid, "source": "camera", "camera": "stol", "created": "2026-11-16 10:00:00",
                       "markers": [{"x": 0.5, "y": 0.5, "n": 1}], "note": "", **extra}).encode()


# --- the store --------------------------------------------------------------------


def test_store_keeps_files_index_and_thumbnail(tmp_path):
    store = PhotoStore(tmp_path / "camera")
    data = jpeg(size=(1200, 800))
    store.put_image("Z14", data, hashlib.sha256(data).hexdigest())
    assert store.photos() == []  # no metadata yet: not shown
    store.put_meta("Z14", meta("Z14"), trashed=False)
    assert store.image_path("Z14").read_bytes() == data
    assert max(Image.open(store.thumb_path("Z14")).size) == 480
    assert [p["id"] for p in store.photos()] == ["Z14"] and store.photos()[0]["hub_copy"]
    assert store.index() == {"Z14": {"jpg": hashlib.sha256(data).hexdigest(),
                                     "meta": hashlib.sha256(meta("Z14")).hexdigest(), "trashed": False}}
    assert store.count() == 1


def test_store_refuses_bad_input(tmp_path):
    store = PhotoStore(tmp_path)
    with pytest.raises(PhotoError):
        store.put_image("../x", jpeg())
    with pytest.raises(PhotoError):
        store.put_image("Z1", b"not an image")
    with pytest.raises(PhotoError):
        store.put_image("Z1", jpeg(), "0" * 64)  # checksum mismatch
    with pytest.raises(PhotoError):
        store.put_meta("Z1", meta("Z2"), trashed=False)


def test_trash_mirrors_state_and_only_empty_deletes(tmp_path):
    store = PhotoStore(tmp_path)
    for pid in ("Z1", "Z2"):
        store.put_image(pid, jpeg())
        store.put_meta(pid, meta(pid), trashed=False)
    store.put_meta("Z2", meta("Z2"), trashed=True)
    assert [p["id"] for p in store.photos()] == ["Z1"]
    assert [p["id"] for p in store.photos(trashed=True)] == ["Z2"]
    assert store.image_path("Z2").exists()  # in the trash, the file stays
    assert store.empty_trash() == 1
    assert not store.image_path("Z2").exists() and "Z2" not in store.index()
    assert store.image_path("Z1").exists()


def test_missing_file_shows_as_not_here(tmp_path):
    store = PhotoStore(tmp_path)
    store.put_image("Z1", jpeg())
    store.put_meta("Z1", meta("Z1"), trashed=False)
    store.image_path("Z1").unlink()
    assert store.index()["Z1"]["jpg"] == "" and store.photos() == []


# --- the app: bench upload, offline reads ------------------------------------------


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
        code = c.post("/api/hub/bench/code").json()["code"]
        c.bench = c.post("/api/hub/bench/pair", json={"code": code, "name": "Stół"}).json()
        c.key_headers = {"Authorization": f"Bearer {c.bench['token']}"}
        yield c


def upload(client, pid, data, trashed=0):
    r = client.put(f"/api/hub/bench/photos/{pid}/image", content=data,
                   headers={**client.key_headers, "X-Sha256": hashlib.sha256(data).hexdigest()})
    assert r.status_code == 200, r.text
    r = client.put(f"/api/hub/bench/photos/{pid}/meta?trashed={trashed}", content=meta(pid), headers=client.key_headers)
    assert r.status_code == 200, r.text


def test_bench_endpoints_need_the_bench_key(client):
    assert client.get("/api/hub/bench/photos").status_code == 401
    assert client.put("/api/hub/bench/photos/Z1/image", content=jpeg(),
                      headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/hub/bench/photos", headers=client.key_headers).json() == {"photos": {}}


def test_offline_bench_reads_come_from_the_hub_copy(client):
    data = jpeg(size=(800, 600))
    upload(client, "Z5", data)
    upload(client, "Z7", jpeg((0, 0, 255)))
    upload(client, "Z6", jpeg(), trashed=1)
    # The camera is assigned to the bench, which is not connected.
    client.put(f"/api/hub/benches/{client.bench['bench_id']}/modules/camera", json={"paths": ["/dev/video0"]})
    api = "/api/hub/modules/camera/call/"
    listing = client.get(api + "photos")
    assert listing.status_code == 200 and listing.headers["x-hub-copy"] == "1"
    assert [p["id"] for p in listing.json()] == ["Z7", "Z5"] and all(p["hub_copy"] for p in listing.json())
    assert client.get(api + "photos/Z5.jpg?raw=1").content == data
    half = Image.open(io.BytesIO(client.get(api + "photos/Z5.jpg?scale=0.5").content))
    assert half.size == (400, 300)
    assert client.get(api + "photos/Z5.json").json()["markers"][0]["n"] == 1
    assert client.get(api + "photos/thumbs/Z5.jpg").headers["content-type"] == "image/jpeg"
    assert [p["id"] for p in client.get(api + "photos/trash").json()] == ["Z6"]
    assert client.get(api + "photos/trash/Z6.jpg").status_code == 200
    assert client.get(api + "photos/Z6.jpg").status_code == 404  # trashed: not in the gallery
    assert client.get(api + "photos/Z99.jpg").status_code == 404
    # Editing needs the bench: a clear read-only answer, not a silent failure.
    refused = client.post(api + "photos/Z5/marker?x=0.1&y=0.1")
    assert refused.status_code == 503 and refused.json()["read_only"]
    # Anything other than photos keeps the usual "bench unavailable".
    assert client.get(api + "state").status_code == 502
    assert client.get("/api/hub/status").json()["camera_photos"] == 2


def test_offline_reads_without_any_camera_set(client):
    upload(client, "Z1", jpeg())
    assert client.get("/api/hub/modules/camera/call/photos/thumbs/Z1.jpg").status_code == 200


def test_status_report_shows_in_the_sync_view(client):
    upload(client, "Z1", jpeg())
    r = client.post("/api/hub/bench/photos/status", headers=client.key_headers,
                    json={"total": 3, "synced": 1, "uploaded": 1, "running": True})
    assert r.status_code == 200
    view = client.get("/api/hub/camera/photos/sync").json()
    assert view["photos"] == 1 and view["bench_total"] == 3 and view["running"] and not view["last_sync"]
    client.post("/api/hub/bench/photos/status", headers=client.key_headers, json={"total": 3, "synced": 3})
    view = client.get("/api/hub/camera/photos/sync").json()
    assert view["bench_synced"] == 3 and view["last_sync"]


# --- backup ---------------------------------------------------------------------------


def test_backup_carries_the_photo_copy_and_restore_brings_it_back(tmp_path, monkeypatch):
    root = tmp_path / "data"
    settings = load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite",
                              "HUB_DB_PATH": str(root / "hub.db"), "BOM_DB_PATH": str(root / "bom.db"),
                              "MEDIA_DIR": str(root / "media"), "INTAKE_PHOTO_DIR": str(root / "intake")})
    monkeypatch.setenv("BOM_DB_PATH", str(settings.bom_db_path))
    SqliteStore(settings.hub_db_path, settings.media_dir).migrate()
    Database(settings.bom_db_path).migrate()
    store = PhotoStore(store_dir(settings))
    data = jpeg()
    store.put_image("Z3", data)
    store.put_meta("Z3", meta("Z3"), trashed=False)

    zip_path = tmp_path / "copy.zip"
    manifest = backup.make_backup(settings, zip_path)
    assert manifest["counts"]["camera_photo"] == 1 and manifest["files"]["camera"]["files"] == 4
    with zipfile.ZipFile(zip_path) as archive:
        assert {"files/camera/images/Z3.jpg", "files/camera/meta/Z3.json", "files/camera/index.json"} <= set(archive.namelist())

    store.empty_trash()
    store.put_meta("Z3", meta("Z3"), trashed=True)
    store.empty_trash()
    assert store.count() == 0
    out = backup.restore(settings, zip_path, confirm="RESTORE")
    assert out["after"]["camera_photo"] == 1
    assert PhotoStore(store_dir(settings)).image_path("Z3").read_bytes() == data


# --- the hub draws grid, markers and number (the bench sends only the original) --------


def magenta(im, x, y, r=3):
    """Is there marker colour (bright magenta) near (x, y)?"""
    px = im.convert("RGB").load()
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            red, green, blue = px[x + dx, y + dy]
            if red > 180 and blue > 180 and green < 90:
                return True
    return False


def yellow(im, x, y):
    """Grid colour (yellow, softened by JPEG on a 1 px line) at (x, y)?"""
    red, _, blue = im.convert("RGB").load()[x, y]
    return red > 180 and red - blue > 60


def test_render_matches_bench_cam_query():
    from bom_agent import photo_render

    data = jpeg((128, 128, 128), size=(1200, 800))
    m = {"cols": 4, "rows": 2, "markers": [{"x": 0.5, "y": 0.5, "n": 1}]}
    assert photo_render.photo("Z1", data, m, {"raw": "1"}) == data
    drawn = Image.open(io.BytesIO(photo_render.photo("Z1", data, m, {})))
    assert yellow(drawn, 300, 600)  # line between columns A and B of 4
    assert not yellow(drawn, 150, 600)  # nothing in the middle of a cell
    ring = round(800 // 60)  # marker radius at this height
    assert magenta(drawn, 600 + ring, 400)
    clean = Image.open(io.BytesIO(photo_render.photo("Z1", data, m, {"grid": "0", "markers": "0", "label": "0"})))
    assert not magenta(clean, 600 + ring, 400) and not yellow(clean, 300, 600)
    # cols/rows from the query win over the metadata; nonsense falls back, never crashes
    assert photo_render.photo("Z1", data, m, {"cols": "x", "rows": "-3", "scale": "nan"})
    assert Image.open(io.BytesIO(photo_render.photo("Z1", data, m, {"scale": "0.25"}))).size == (300, 200)


def test_offline_copy_photo_has_grid_and_markers(client):
    upload(client, "Z14", jpeg((128, 128, 128), size=(1200, 800)))
    client.put(f"/api/hub/benches/{client.bench['bench_id']}/modules/camera", json={"paths": ["/dev/video0"]})
    r = client.get("/api/hub/modules/camera/call/photos/Z14.jpg")
    assert r.status_code == 200 and r.headers["x-hub-copy"] == "1"
    assert magenta(Image.open(io.BytesIO(r.content)), 600 + 800 // 60, 400)


def test_online_bench_sends_original_and_the_hub_draws(client):
    """With the bench on, the hub asks only for ?raw=1 and the metadata."""
    original = jpeg((128, 128, 128), size=(1200, 800))
    asked = []

    async def body(data):
        yield data

    async def relay(module, method, path, query, headers, payload):
        asked.append((path, query))
        if path == "photos/Z20.jpg":
            return 200, {"content-type": "image/jpeg"}, body(original)
        if path == "photos/Z20.json":
            return 200, {"content-type": "application/json"}, body(meta("Z20", cols=6, rows=4))
        return 404, {"content-type": "application/json"}, body(b'{"error":"no such photo"}')

    client.put(f"/api/hub/benches/{client.bench['bench_id']}/modules/camera", json={"paths": ["/dev/video0"]})
    client.app.state.benches.relay = relay
    api = "/api/hub/modules/camera/call/"
    r = client.get(api + "photos/Z20.jpg?label=0")
    assert r.status_code == 200 and "x-hub-copy" not in r.headers
    assert ("photos/Z20.jpg", "raw=1") in asked and ("photos/Z20.json", "") in asked
    im = Image.open(io.BytesIO(r.content))
    assert im.size == (1200, 800) and magenta(im, 600 + 800 // 60, 400)
    assert yellow(im, 200, 600)  # 6 columns from the metadata: line at x=200
    asked.clear()
    assert client.get(api + "photos/Z20.jpg?raw=1").content == original
    assert asked == [("photos/Z20.jpg", "raw=1")]  # raw passes straight through
    assert client.get(api + "photos/Z21.jpg").status_code == 404  # the bench's answer stands
