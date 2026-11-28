"""Backup and restore of the whole hub (Settings → Data, mock-up 29).

One .zip holds everything the hub needs to start somewhere else:

* `hub.db` — the inventory (our own store), copied with SQLite's online
  backup API, so the copy is consistent even while the app writes;
* `bom.db` — the intake queue, jobs and bag numbers (the P series lives here);
* `settings.json` — the app's settings, supplier keys included (the backup is
  as private as the database itself);
* `files/media/…` — photos and documents kept by the store (project files too);
* `files/intake/…` — photos from the phone and the camera;
* `files/camera/…` — the hub's copy of the bench camera's photos (ADR-030 pt 5);
* `manifest.json` — app version, schema versions, counts, when it was made.

The KiCad library (`kicad/`, ~200 MB) is not in it: the hub downloads it
again from KiCad's repository (Settings → Bench modules).

Restoring replaces all of the above. It always makes a backup of the current
state first and keeps it on the server (`backups/` next to hub.db), refuses a
backup made by a newer hub (a schema it does not know), and runs the
migrations after the swap when the backup is older. The same code runs from
the command line on a fresh machine before the first start:
`python -m bom_agent restore <zip>`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__
from .config import Settings
from .db import MIGRATIONS as QUEUE_MIGRATIONS
from .camera_photos import PhotoStore, store_dir
from .db import Database
from .store.sqlite import SqliteStore
from .store.sqlite_schema import MIGRATIONS as STORE_MIGRATIONS

FORMAT = 1
MANIFEST = "manifest.json"
CONFIRM_WORDS = {"RESTORE", "PRZYWRÓĆ", "PRZYWROC"}
NAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.zip$")
# Already compressed: deflating them again costs time and saves nothing.
STORED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf", ".zip", ".heic"}


class BackupError(RuntimeError):
    """The backup cannot be made or restored — the reason is in the message."""


def store_schema() -> int:
    return len(STORE_MIGRATIONS)


def queue_schema() -> int:
    return max(version for version, _ in QUEUE_MIGRATIONS)


def data_dir(settings: Settings) -> Path:
    return settings.hub_db_path.parent


def backups_dir(settings: Settings) -> Path:
    return data_dir(settings) / "backups"


def settings_file(settings: Settings) -> Path:
    # The same place `app_settings` reads it: next to the queue database.
    return settings.bom_db_path.parent / "settings.json"


def _dirs(settings: Settings) -> dict[str, Path]:
    return {
        "media": settings.media_dir,
        "intake": settings.intake_photo_dir,
        "camera": store_dir(settings),
    }


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


def current_state(settings: Settings) -> dict[str, Any]:
    """What is there now: counts and schema versions (empty on a fresh machine)."""
    out: dict[str, Any] = {"counts": {}, "store_schema": 0, "queue_schema": 0}
    if settings.hub_db_path.is_file():
        store = SqliteStore(settings.hub_db_path, settings.media_dir)
        out["counts"] = store.counts()
        out["store_schema"] = store.schema_version()
    if settings.bom_db_path.is_file():
        queue = Database(settings.bom_db_path)
        out["counts"]["intake_item"] = queue.count_items()
        out["queue_schema"] = queue.version()
    out["counts"]["camera_photo"] = PhotoStore(store_dir(settings)).counts()["photos"]
    return out


def _add_tree(archive: zipfile.ZipFile, root: Path, prefix: str) -> tuple[int, int]:
    files = size = 0
    if not root.is_dir():
        return files, size
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        method = (
            zipfile.ZIP_STORED
            if path.suffix.lower() in STORED_SUFFIXES
            else zipfile.ZIP_DEFLATED
        )
        archive.write(path, f"{prefix}/{path.relative_to(root).as_posix()}", compress_type=method)
        files += 1
        size += path.stat().st_size
    return files, size


def make_backup(settings: Settings, target: Path, *, reason: str = "manual") -> dict[str, Any]:
    """Write the whole hub into `target` (.zip); returns the manifest."""
    if not settings.hub_db_path.is_file():
        raise BackupError(f"Nie ma bazy magazynu {settings.hub_db_path}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hub-backup-", dir=target.parent) as tmp:
        tmp_dir = Path(tmp)
        store = SqliteStore(settings.hub_db_path, settings.media_dir)
        store.backup_to(tmp_dir / "hub.db")
        queue_version = 0
        if settings.bom_db_path.is_file():
            queue = Database(settings.bom_db_path)
            queue.backup_to(tmp_dir / "bom.db")
            queue_version = queue.version()
        manifest: dict[str, Any] = {
            "format": FORMAT,
            "app": "HobbyLab Hub",
            "app_version": __version__,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "reason": reason,
            "store_schema": SqliteStore(tmp_dir / "hub.db").schema_version(),
            "queue_schema": queue_version,
            "counts": SqliteStore(tmp_dir / "hub.db").counts(),
            "files": {},
            "settings_json": settings_file(settings).is_file(),
            "not_included": ["kicad (the hub downloads the KiCad library again)"],
        }
        manifest["counts"]["camera_photo"] = PhotoStore(store_dir(settings)).counts()["photos"]
        if (tmp_dir / "bom.db").is_file():
            manifest["counts"]["intake_item"] = Database(tmp_dir / "bom.db").count_items()
        partial = target.with_suffix(".part")
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(tmp_dir / "hub.db", "hub.db")
            if (tmp_dir / "bom.db").is_file():
                archive.write(tmp_dir / "bom.db", "bom.db")
            if settings_file(settings).is_file():
                archive.write(settings_file(settings), "settings.json")
            for name, root in _dirs(settings).items():
                files, size = _add_tree(archive, root, f"files/{name}")
                manifest["files"][name] = {"files": files, "bytes": size}
            archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
        partial.replace(target)
    manifest["size"] = target.stat().st_size
    return manifest


def kept_backup(settings: Settings, reason: str) -> Path:
    """A backup kept on the server (`backups/`), e.g. before a restore."""
    path = backups_dir(settings) / f"hub-{reason}-{_stamp()}.zip"
    make_backup(settings, path, reason=reason)
    return path


def list_kept(settings: Settings) -> list[dict[str, Any]]:
    folder = backups_dir(settings)
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob("hub-*.zip"), reverse=True):
        stat = path.stat()
        out.append(
            {
                "name": path.name,
                "bytes": stat.st_size,
                "at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(timespec="seconds"),
            }
        )
    return out


def kept_path(settings: Settings, name: str) -> Path:
    if not NAME_RE.match(name):
        raise BackupError("Zła nazwa kopii")
    path = backups_dir(settings) / name
    if not path.is_file():
        raise BackupError(f"Nie ma kopii {name}")
    return path


# --- restore ------------------------------------------------------------------------


def inspect(path: Path) -> dict[str, Any]:
    """Read and check a backup without touching anything. Raises
    `BackupError` when it cannot be restored here."""
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(f"To nie jest plik .zip z kopią ({exc})") from exc
    with archive:
        names = set(archive.namelist())
        if MANIFEST not in names or "hub.db" not in names:
            raise BackupError("W pliku nie ma kopii Huba (brak manifest.json albo hub.db)")
        for name in names:
            if name.startswith("/") or ".." in Path(name).parts:
                raise BackupError(f"Podejrzana ścieżka w kopii: {name}")
        try:
            manifest = json.loads(archive.read(MANIFEST))
        except ValueError as exc:
            raise BackupError("manifest.json nie jest poprawnym JSON-em") from exc
    if manifest.get("format") != FORMAT:
        raise BackupError(f"Nieznany format kopii {manifest.get('format')!r}")
    if int(manifest.get("store_schema") or 0) > store_schema():
        raise BackupError(
            f"Kopia pochodzi z nowszego Huba (schemat magazynu {manifest['store_schema']}, "
            f"ten Hub zna {store_schema()}). Najpierw zaktualizuj Hub."
        )
    if int(manifest.get("queue_schema") or 0) > queue_schema():
        raise BackupError(
            f"Kopia pochodzi z nowszego Huba (schemat kolejki {manifest['queue_schema']}, "
            f"ten Hub zna {queue_schema()}). Najpierw zaktualizuj Hub."
        )
    manifest["migrate"] = int(manifest.get("store_schema") or 0) < store_schema()
    return manifest


def _swap_file(staged: Path, live: Path) -> None:
    for suffix in ("-wal", "-shm"):
        side = live.with_name(live.name + suffix)
        if side.exists():
            side.unlink()
    live.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staged, live)


def restore(
    settings: Settings,
    path: Path,
    *,
    confirm: str,
    log: Callable[[str], None] = lambda _text: None,
) -> dict[str, Any]:
    """Replace the whole hub with the backup in `path`.

    Order: check the file → back up the current state (kept on the server)
    → unpack next to the data and check the databases → swap the files in
    → migrate. A failure before the swap leaves everything as it was."""
    if confirm.strip().upper() not in CONFIRM_WORDS:
        raise BackupError("Wpisz słowo potwierdzenia, żeby przywrócić kopię.")
    manifest = inspect(path)
    before = current_state(settings)
    safety = None
    if settings.hub_db_path.is_file():
        safety = kept_backup(settings, "before-restore")
        log(f"Kopia obecnego stanu: {safety}")
    base = data_dir(settings)
    base.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".restore-", dir=base))
    new, old = staging / "new", staging / "old"
    try:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(new)
        if not SqliteStore(new / "hub.db").integrity_ok():
            raise BackupError("Baza magazynu w kopii jest uszkodzona (integrity_check)")
        if (new / "bom.db").is_file() and not Database(new / "bom.db").integrity_ok():
            raise BackupError("Baza kolejki w kopii jest uszkodzona (integrity_check)")
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)  # nothing touched yet
        raise
    # The swap. Directories first (renames within one disk), databases last;
    # a failure halfway puts the moved directories back and keeps `staging`
    # for a person to look at — the safety backup is there in any case.
    old.mkdir()
    moved: list[tuple[Path, Path]] = []
    try:
        for name, live in _dirs(settings).items():
            fresh = new / "files" / name
            if live.exists():
                os.replace(live, old / name)
                moved.append((old / name, live))
            live.parent.mkdir(parents=True, exist_ok=True)
            if fresh.is_dir():
                os.replace(fresh, live)
            else:
                live.mkdir(parents=True, exist_ok=True)
        if (new / "settings.json").is_file():
            _swap_file(new / "settings.json", settings_file(settings))
        if (new / "bom.db").is_file():
            _swap_file(new / "bom.db", settings.bom_db_path)
        _swap_file(new / "hub.db", settings.hub_db_path)
    except BaseException:
        for saved, live in moved:
            if live.exists():
                shutil.rmtree(live, ignore_errors=True)
            os.replace(saved, live)
        log(f"Przywracanie przerwane; zostawiam {staging} do obejrzenia")
        raise
    shutil.rmtree(staging, ignore_errors=True)
    log("Pliki podmienione")
    store_version = SqliteStore(settings.hub_db_path, settings.media_dir).migrate()
    queue_version = Database(settings.bom_db_path).migrate()
    after = current_state(settings)
    log(f"Schemat po migracji: magazyn {store_version}, kolejka {queue_version}")
    return {
        "restored": path.name,
        "manifest": manifest,
        "before": before["counts"],
        "after": after["counts"],
        "safety_backup": safety.name if safety else None,
        "store_schema": store_version,
        "queue_schema": queue_version,
    }
