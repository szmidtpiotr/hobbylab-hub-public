"""Backup, restore and CSV export (Settings → Data, mock-up 29)."""

import json
import zipfile

import pytest

from bom_agent import backup
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.export import parts_csv
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


def _settings(root):
    return load_settings({
        "PARTDB_API_TOKEN": "t",
        "INVENTORY_STORE": "sqlite",
        "HUB_DB_PATH": str(root / "hub.db"),
        "BOM_DB_PATH": str(root / "bom.db"),
        "MEDIA_DIR": str(root / "media"),
        "INTAKE_PHOTO_DIR": str(root / "intake" / "photos"),
    })


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    root = tmp_path / "data"
    settings = _settings(root)
    monkeypatch.setenv("BOM_DB_PATH", str(settings.bom_db_path))
    store = SqliteStore(settings.hub_db_path, settings.media_dir)
    await import_inventory(PartDbStore(sample()), store)
    Database(settings.bom_db_path).migrate()
    (settings.media_dir / "parts").mkdir(parents=True)
    (settings.media_dir / "parts" / "a.jpg").write_bytes(b"jpeg-a")
    settings.intake_photo_dir.mkdir(parents=True)
    (settings.intake_photo_dir / "1.jpg").write_bytes(b"photo-1")
    (root / "settings.json").write_text('{"price_sources": ["tme"]}')
    return settings, store


async def test_round_trip_backup_then_restore(hub, tmp_path):
    settings, store = hub
    zip_path = tmp_path / "out" / "copy.zip"
    manifest = backup.make_backup(settings, zip_path)
    assert manifest["counts"]["part"] == 3 and manifest["store_schema"] == backup.store_schema()
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
    assert {"hub.db", "bom.db", "settings.json", "manifest.json",
            "files/media/parts/a.jpg", "files/intake/1.jpg"} <= names

    # Things change after the backup …
    await store.delete_part(126)
    (settings.media_dir / "parts" / "a.jpg").unlink()
    (settings.media_dir / "new.jpg").write_bytes(b"later")

    out = backup.restore(settings, zip_path, confirm="PRZYWRÓĆ")

    assert out["before"]["part"] == 2 and out["after"]["part"] == 3
    restored = SqliteStore(settings.hub_db_path, settings.media_dir)
    assert (await restored.get_part(126)).name
    assert (settings.media_dir / "parts" / "a.jpg").read_bytes() == b"jpeg-a"
    assert not (settings.media_dir / "new.jpg").exists()
    # … and the state from before the restore is kept on the server.
    kept = backup.list_kept(settings)
    assert [k["name"] for k in kept] == [out["safety_backup"]]
    with zipfile.ZipFile(backup.kept_path(settings, out["safety_backup"])) as archive:
        assert "files/media/new.jpg" in archive.namelist()
        assert json.loads(archive.read("manifest.json"))["counts"]["part"] == 2


async def test_a_backup_from_a_newer_hub_is_refused(hub, tmp_path):
    settings, _store = hub
    zip_path = tmp_path / "copy.zip"
    backup.make_backup(settings, zip_path)
    newer = tmp_path / "newer.zip"
    with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(newer, "w") as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == "manifest.json":
                manifest = json.loads(data)
                manifest["store_schema"] = backup.store_schema() + 1
                data = json.dumps(manifest).encode()
            dst.writestr(item, data)
    with pytest.raises(backup.BackupError, match="nowszego"):
        backup.restore(settings, newer, confirm="RESTORE")
    assert backup.list_kept(settings) == []  # refused before anything happened


async def test_restore_needs_the_confirmation_word(hub, tmp_path):
    settings, _store = hub
    zip_path = tmp_path / "copy.zip"
    backup.make_backup(settings, zip_path)
    with pytest.raises(backup.BackupError, match="potwierdzenia"):
        backup.restore(settings, zip_path, confirm="tak")


async def test_restore_on_a_fresh_machine_and_migrate_an_older_backup(hub, tmp_path):
    settings, _store = hub
    zip_path = tmp_path / "copy.zip"
    backup.make_backup(settings, zip_path)
    fresh = _settings(tmp_path / "fresh")
    out = backup.restore(fresh, zip_path, confirm="RESTORE")
    assert out["safety_backup"] is None and out["after"]["part"] == 3
    assert (fresh.intake_photo_dir / "1.jpg").read_bytes() == b"photo-1"
    assert json.loads((tmp_path / "fresh" / "settings.json").read_text())["price_sources"] == ["tme"]


async def test_cli_restore(hub, tmp_path, monkeypatch, capsys):
    from bom_agent.__main__ import main

    settings, _store = hub
    zip_path = tmp_path / "copy.zip"
    backup.make_backup(settings, zip_path)
    fresh = tmp_path / "cli"
    for key, value in {
        "PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite",
        "HUB_DB_PATH": str(fresh / "hub.db"), "BOM_DB_PATH": str(fresh / "bom.db"),
        "MEDIA_DIR": str(fresh / "media"), "INTAKE_PHOTO_DIR": str(fresh / "intake" / "photos"),
    }.items():
        monkeypatch.setenv(key, value)
    assert main(["restore", str(zip_path), "--yes"]) == 0
    assert "part" in capsys.readouterr().out
    assert SqliteStore(fresh / "hub.db").counts()["part"] == 3


async def test_csv_export(hub):
    _settings_, store = hub
    text = await parts_csv(store)
    lines = text.lstrip("﻿").splitlines()
    assert lines[0].startswith("id,name,category")
    assert any(line.startswith("126,") and "A/A1" in line and "P412" in line for line in lines)
    assert any(line.startswith("128,") and ",none," in line for line in lines)


async def test_web_backup_restore_and_export(hub, tmp_path):
    from fastapi.testclient import TestClient

    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    settings, store = hub
    app = create_app(settings, queue=IntakeQueue(Database(settings.bom_db_path), settings.intake_photo_dir))
    with TestClient(app) as client:
        got = client.get("/api/settings/backup")
        assert got.status_code == 200 and got.headers["content-type"] == "application/zip"
        assert not list(backup.backups_dir(settings).glob(".download-*"))  # removed after sending
        await store.delete_part(127)
        up = client.post("/api/settings/restore/upload",
                         files={"file": ("copy.zip", got.content, "application/zip")})
        assert up.status_code == 200
        assert up.json()["manifest"]["counts"]["part"] == 3 and up.json()["now"]["counts"]["part"] == 2
        bad = client.post("/api/settings/restore", json={"upload": up.json()["upload"], "confirm": "no"})
        assert bad.status_code == 409
        done = client.post("/api/settings/restore", json={"upload": up.json()["upload"], "confirm": "RESTORE"})
        assert done.status_code == 200 and done.json()["after"]["part"] == 3
        listed = client.get("/api/settings/backups").json()
        assert [k["name"] for k in listed["kept"]] == [done.json()["safety_backup"]]
        assert client.get(f"/api/settings/backups/{listed['kept'][0]['name']}").status_code == 200
        assert client.get("/api/settings/backups/..%2Fhub.db").status_code == 404
        assert client.get("/api/warsztat/parts/127").status_code == 200
        junk = client.post("/api/settings/restore/upload", files={"file": ("x.zip", b"nope", "application/zip")})
        assert junk.status_code == 409
        csv = client.get("/api/settings/export.csv")
        assert csv.status_code == 200 and "attachment" in csv.headers["content-disposition"]
