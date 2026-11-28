"""ADR-030 pt 5, the bench side: `hobbylab_bench.photosync` copies bench-cam's
photos to the hub — tested against the real hub app (in process) and a fake
hub that refuses one photo."""

import hashlib
import io
import json
import os
import sys
from pathlib import Path

import httpx
import pytest
from PIL import Image

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.web import create_app

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hobbylab-bench"))
from hobbylab_bench import photosync  # noqa: E402


def jpeg(color=(10, 200, 10)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(out, "JPEG")
    return out.getvalue()


def bench_cam(home: Path) -> Path:
    """bench-cam's layout: photos/Z1.jpg, photos/.bench-cam/Z1.json, …/trash/."""
    photos = home / "photos"
    (photos / ".bench-cam" / "trash").mkdir(parents=True)
    (home / "config.json").write_text(json.dumps({"photo_dir": str(photos), "recent_dirs": [str(photos)]}))
    return photos


def add_photo(photos: Path, pid: str, trashed=False, note="", color=(10, 200, 10)) -> None:
    meta_dir = photos / ".bench-cam" / ("trash" if trashed else "")
    ((meta_dir if trashed else photos) / f"{pid}.jpg").write_bytes(jpeg(color))
    (meta_dir / f"{pid}.json").write_text(json.dumps({"id": pid, "note": note, "created": "2026-11-16 10:00:00"}))


def tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.fixture
def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(load_settings({"PARTDB_API_TOKEN": "t", "HUB_DB_PATH": str(tmp_path / "hub.db")}),
                     queue=IntakeQueue(db, tmp_path / "q"))
    code = app.state.benches.pairing.new_code()["code"]
    token = app.state.benches.pairing.redeem(code, "Stół")["token"]
    return app, token


async def test_backfill_then_only_changes_and_never_touches_the_bench(hub, tmp_path):
    app, token = hub
    photos = bench_cam(tmp_path / "bench-cam")
    for i in range(1, 13):
        add_photo(photos, f"Z{i}")
    add_photo(photos, "Z20", trashed=True)
    before = tree(tmp_path / "bench-cam")
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://hub")
    sync = photosync.PhotoSync("http://hub", token, tmp_path / "bench-cam", tmp_path / "cache.json", http=http)

    report = await sync.run_pass()
    assert report["total"] == 13 and report["synced"] == 13 and report["uploaded"] == 13 and not report["errors"]
    store = app.state.camera_photos
    assert store.count() == 12 and store.counts()["trashed"] == 1
    assert store.sync_view()["bench_synced"] == 13 and store.sync_view()["last_sync"]

    # Second pass: nothing new, nothing sent.
    assert (await sync.run_pass())["uploaded"] == 0

    # A note written, a photo moved to the trash (as bench-cam does it), a new photo.
    (photos / ".bench-cam" / "Z3.json").write_text(json.dumps({"id": "Z3", "note": "zimny lut"}))
    os.replace(photos / "Z4.jpg", photos / ".bench-cam" / "trash" / "Z4.jpg")
    os.replace(photos / ".bench-cam" / "Z4.json", photos / ".bench-cam" / "trash" / "Z4.json")
    add_photo(photos, "Z21", color=(1, 2, 3))
    before = tree(tmp_path / "bench-cam")
    report = await sync.run_pass()
    assert report["uploaded"] == 1  # only Z21's image; Z3 and Z4 needed metadata only
    assert store.meta("Z3")["note"] == "zimny lut"
    assert store.is_trashed("Z4") and store.count() == 12
    assert tree(tmp_path / "bench-cam") == before  # copy only: the bench's files untouched

    # The hub lost a file (e.g. restored an old backup): the next pass sends it again.
    store.image_path("Z5").unlink()
    assert (await sync.run_pass())["uploaded"] == 1
    await http.aclose()


async def test_a_refused_photo_does_not_stop_the_pass(tmp_path):
    photos = bench_cam(tmp_path / "bench-cam")
    add_photo(photos, "Z1")
    add_photo(photos, "Z2")
    got, reports = {}, []

    def fake_hub(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer k"
        path = request.url.path
        if path.endswith("/photos"):
            return httpx.Response(200, json={"photos": {}})
        if path.endswith("/status"):
            reports.append(json.loads(request.content))
            return httpx.Response(200, json={})
        if "/Z1/" in path:
            return httpx.Response(400, json={"detail": "nope"})
        got[path] = request.content
        return httpx.Response(200, json={})

    http = httpx.AsyncClient(transport=httpx.MockTransport(fake_hub))
    sync = photosync.PhotoSync("http://hub", "k", tmp_path / "bench-cam", tmp_path / "cache.json", http=http)
    report = await sync.run_pass()
    assert report["synced"] == 1 and report["errors"][0].startswith("Z1: 400")
    assert set(got) == {"/api/hub/bench/photos/Z2/image", "/api/hub/bench/photos/Z2/meta"}
    assert reports[-1]["total"] == 2 and reports[-1]["running"] is False
    await http.aclose()


def test_scan_reads_the_current_folder_first_and_skips_half_written_photos(tmp_path):
    photos = bench_cam(tmp_path / "bench-cam")
    add_photo(photos, "Z1")
    (photos / "Z2.jpg").write_bytes(jpeg())  # image written, metadata not yet
    other = tmp_path / "old"
    (other / ".bench-cam" / "trash").mkdir(parents=True)
    add_photo(other, "Z1", note="old copy")
    add_photo(other, "Z9")
    cfg = {"photo_dir": str(photos), "recent_dirs": [str(photos), str(other)]}
    (tmp_path / "bench-cam" / "config.json").write_text(json.dumps(cfg))
    found = photosync.scan(photosync.photo_dirs(tmp_path / "bench-cam"))
    assert sorted(found) == ["Z1", "Z9"] and found["Z1"]["jpg"].parent == photos
