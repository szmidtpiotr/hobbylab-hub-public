"""The hub's copy of the bench camera's photos (ADR-030 point 5).

The camera driver on the bench PC (bench-cam's code, folder `~/bench-cam/photos`)
stays the writer: it takes photos, keeps markers, notes, crops and the trash.
The bench program copies every photo file and its metadata JSON here, over
HTTP with its bench key (`web_camera_photos.py`). Copy only — nothing is ever
deleted on the bench because of the hub, and the hub deletes its own files
only when the person empties the trash.

When the bench PC is off, the hub's camera screens read from here: the
gallery, a photo, its thumbnail, the trash, the project's photos. Read only:
markers, crops and notes need the bench.

Layout (under the hub's data folder, `camera/`; nothing else touches it):

    images/Z14.jpg     the original, byte for byte the bench's file
    meta/Z14.json      bench-cam's metadata, byte for byte
    thumbs/Z14.jpg     gallery thumbnail (made here, 480 px, like bench-cam)
    index.json         per photo: sha256 of image and meta, trash state, times
    sync.json          what the bench last reported (its count, last pass)
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import photo_render

PID = re.compile(r"^Z\d+$")
MAX_IMAGE = 60 * 1024 * 1024
MAX_META = 2 * 1024 * 1024
THUMB = 480
READ_ONLY = (
    "Stanowisko jest offline — zdjęcia pokazuje kopia na hubie, tylko do odczytu. "
    "Znaczniki, wycinki, notatki i kosz wymagają włączonego stanowiska."
)


class PhotoError(ValueError):
    """A copy the hub refuses (bad id, not an image, checksum mismatch)."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def store_dir(settings: Any) -> Path:
    """`camera/` next to hub.db — inside the hub's data folder (and its backup)."""
    return Path(settings.hub_db_path).parent / "camera"


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _check_pid(pid: str) -> str:
    if not PID.match(pid or ""):
        raise PhotoError(f"Zły numer zdjęcia {pid!r} — oczekiwany np. Z14")
    return pid


class PhotoStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.lock = threading.Lock()

    # --- files ---------------------------------------------------------------

    def image_path(self, pid: str) -> Path:
        return self.root / "images" / f"{_check_pid(pid)}.jpg"

    def meta_path(self, pid: str) -> Path:
        return self.root / "meta" / f"{_check_pid(pid)}.json"

    def thumb_path(self, pid: str) -> Path:
        return self.root / "thumbs" / f"{_check_pid(pid)}.jpg"

    def _index(self) -> dict[str, dict[str, Any]]:
        try:
            return json.loads((self.root / "index.json").read_text())
        except (OSError, ValueError):
            return {}

    def _save_index(self, index: dict[str, dict[str, Any]]) -> None:
        _write(self.root / "index.json", json.dumps(index, indent=1, sort_keys=True).encode())

    # --- writes (from the bench) ---------------------------------------------

    def put_image(self, pid: str, data: bytes, sha: str = "") -> dict[str, Any]:
        _check_pid(pid)
        if not data or len(data) > MAX_IMAGE:
            raise PhotoError("Pusty albo za duży plik zdjęcia")
        digest = sha256(data)
        if sha and sha.lower() != digest:
            raise PhotoError("Suma kontrolna zdjęcia się nie zgadza — przesłanie przerwane?")
        thumb = _thumbnail(data)
        with self.lock:
            _write(self.image_path(pid), data)
            _write(self.thumb_path(pid), thumb)
            index = self._index()
            entry = index.setdefault(pid, {})
            entry.update(jpg=digest, size=len(data), image_at=_now())
            self._save_index(index)
            return dict(entry)

    def put_meta(self, pid: str, data: bytes, trashed: bool) -> dict[str, Any]:
        _check_pid(pid)
        if len(data) > MAX_META:
            raise PhotoError("Za duży opis zdjęcia")
        try:
            meta = json.loads(data)
        except ValueError as exc:
            raise PhotoError("Opis zdjęcia nie jest JSON-em") from exc
        if not isinstance(meta, dict) or meta.get("id", pid) != pid:
            raise PhotoError("Opis zdjęcia nie pasuje do numeru")
        with self.lock:
            _write(self.meta_path(pid), data)
            index = self._index()
            entry = index.setdefault(pid, {})
            was = bool(entry.get("trashed"))
            entry.update(meta=sha256(data), trashed=bool(trashed), meta_at=_now())
            if trashed and not was:
                entry["trashed_at"] = _now()
            elif not trashed:
                entry.pop("trashed_at", None)
            self._save_index(index)
            return dict(entry)

    def empty_trash(self) -> int:
        """The person emptied the trash: drop the hub's copies of trashed photos."""
        removed = 0
        with self.lock:
            index = self._index()
            for pid in [p for p, e in index.items() if e.get("trashed")]:
                for path in (self.image_path(pid), self.meta_path(pid), self.thumb_path(pid)):
                    if path.exists():
                        path.unlink()
                index.pop(pid)
                removed += 1
            self._save_index(index)
        return removed

    def record_status(self, bench_id: str, report: dict[str, Any]) -> dict[str, Any]:
        status = {
            "bench_id": bench_id,
            "bench_total": int(report.get("total") or 0),
            "bench_synced": int(report.get("synced") or 0),
            "uploaded": int(report.get("uploaded") or 0),
            "errors": [str(e)[:300] for e in (report.get("errors") or [])][:10],
            "running": bool(report.get("running")),
            "at": _now(),
        }
        if not status["running"]:
            status["last_sync"] = status["at"]
        else:
            status["last_sync"] = self._status().get("last_sync", "")
        with self.lock:
            _write(self.root / "sync.json", json.dumps(status, indent=1).encode())
        return status

    # --- reads -----------------------------------------------------------------

    def _status(self) -> dict[str, Any]:
        try:
            return json.loads((self.root / "sync.json").read_text())
        except (OSError, ValueError):
            return {}

    def index(self) -> dict[str, dict[str, Any]]:
        """What the hub has, for the bench to compare: id → jpg/meta sha256, trashed."""
        # A file gone missing (a restore from an older backup, a hand edit)
        # shows as "not here", so the bench sends it again.
        return {
            pid: {
                "jpg": e.get("jpg", "") if self.image_path(pid).is_file() else "",
                "meta": e.get("meta", "") if self.meta_path(pid).is_file() else "",
                "trashed": bool(e.get("trashed")),
            }
            for pid, e in self._index().items()
        }

    def _complete(self) -> dict[str, dict[str, Any]]:
        return {p: e for p, e in self._index().items() if e.get("jpg") and e.get("meta")}

    def count(self) -> int:
        return sum(1 for e in self._complete().values() if not e.get("trashed"))

    def counts(self) -> dict[str, int]:
        done = self._complete()
        trashed = sum(1 for e in done.values() if e.get("trashed"))
        size = sum(int(e.get("size") or 0) for e in done.values())
        return {"photos": len(done) - trashed, "trashed": trashed, "bytes": size}

    def sync_view(self) -> dict[str, Any]:
        """For the settings screen: "N of M photos copied to the hub", last pass."""
        return {**self.counts(), **self._status()}

    def meta(self, pid: str) -> dict[str, Any] | None:
        entry = self._complete().get(pid)
        if entry is None or not self.image_path(pid).is_file():
            return None
        try:
            meta = json.loads(self.meta_path(pid).read_text())
        except (OSError, ValueError):
            return None
        meta["hub_copy"] = True
        if entry.get("trashed"):
            meta["deleted_at"] = entry.get("trashed_at", "")
        return meta

    def is_trashed(self, pid: str) -> bool:
        return bool(self._index().get(pid, {}).get("trashed"))

    def photos(self, trashed: bool = False) -> list[dict[str, Any]]:
        out = []
        for pid, entry in self._complete().items():
            if bool(entry.get("trashed")) != trashed:
                continue
            meta = self.meta(pid)
            if meta is not None:
                out.append(meta)
        out.sort(key=lambda m: int(str(m.get("id", "Z0"))[1:] or 0), reverse=True)
        return out


def _thumbnail(data: bytes) -> bytes:
    from PIL import Image, UnidentifiedImageError

    try:
        image = Image.open(io.BytesIO(data))
        image.draft("RGB", (THUMB * 2, THUMB * 2))
        image = image.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise PhotoError("To nie jest obraz, który hub umie odczytać") from exc
    image.thumbnail((THUMB, THUMB))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    return out.getvalue()


# --- the camera screens' calls, answered from the copy -----------------------------

Answer = tuple[int, str, bytes]
JSON = "application/json"


def _json(status: int, body: Any) -> Answer:
    return status, JSON, json.dumps(body, ensure_ascii=False).encode()


def offline_answer(store: PhotoStore, method: str, path: str, query: dict[str, str]) -> Answer | None:
    """The camera module's API (bench-cam's paths) answered from the hub's copy,
    for when the bench is off. `None` = not a photo call: the caller keeps its
    usual "bench unavailable" answer."""
    path = path.strip("/")
    if not (path == "photos" or path.startswith("photos/")):
        return None
    if method != "GET":
        return _json(503, {"error": READ_ONLY, "detail": READ_ONLY, "read_only": True})
    parts = path.split("/")
    if path == "photos":
        return _json(200, store.photos())
    if path == "photos/trash":
        return _json(200, store.photos(trashed=True))
    try:
        if len(parts) == 3 and parts[1] in ("thumbs", "trash") and parts[2].endswith(".jpg"):
            pid = parts[2][:-4]
            if store.meta(pid) is None or (parts[1] == "trash" and not store.is_trashed(pid)):
                return _json(404, {"error": "no such photo"})
            source = store.thumb_path(pid) if parts[1] == "thumbs" else store.image_path(pid)
            return 200, "image/jpeg", source.read_bytes()
        if len(parts) == 2 and parts[1].endswith((".jpg", ".json")):
            pid, ext = os.path.splitext(parts[1])
            meta = store.meta(pid)
            if meta is None or meta.get("deleted_at") is not None:
                return _json(404, {"error": "no such photo"})
            if ext == ".json":
                return _json(200, meta)
            # The copy is the clean original: grid, markers and number are drawn here.
            return 200, "image/jpeg", photo_render.photo(pid, store.image_path(pid).read_bytes(), meta, query)
    except PhotoError:
        return _json(404, {"error": "no such photo"})
    except OSError:
        return _json(404, {"error": "no such photo"})
    return None  # photos/dir and the like: only the bench knows
