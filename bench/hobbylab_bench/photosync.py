"""Copy the camera's photos to the hub (ADR-030 point 5).

The camera driver (bench-cam's code) keeps writing its photos where it always
did (`~/bench-cam/photos`: `Z14.jpg`, `.bench-cam/Z14.json`, `.bench-cam/trash/`).
This copies every photo file and its metadata to the hub, so the photos are
backed up and visible when this PC is off.

Copy only: nothing here deletes or moves a file on this PC. A pass asks the
hub what it has (sha256 of image and metadata, trash state per id), sends what
is missing or changed, and reports the counts ("N of M copied"). The first pass
after an update is the one-time backfill; later passes send only new photos and
changed metadata (markers, notes, recovery, trash). Passes run on connect, a few
seconds after the hub's screens change something on the camera, and every
minute (photos taken in bench-cam's own window, or by the assistant).

Hashes are cached by (size, mtime) in `~/.local/share/hobbylab-bench/photosync.json`,
so a pass over 250 unchanged photos reads no image.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import pathlib
import re
import time
from typing import Any

import httpx

log = logging.getLogger("hobbylab-bench")
PID = re.compile(r"^Z\d+$")
PASS_EVERY_S = 60
SETTLE_S = 3  # after a change from the hub's screens: let the driver finish writing
REPORT_EVERY = 10  # uploads between progress reports during the backfill


def photo_dirs(cam_home: pathlib.Path) -> list[pathlib.Path]:
    """bench-cam's photo folders: the current one first, then the recent and the default."""
    try:
        cfg = json.loads((cam_home / "config.json").read_text())
    except (OSError, ValueError):
        cfg = {}
    names = [cfg.get("photo_dir") or "", *(cfg.get("recent_dirs") or []), str(cam_home / "photos")]
    out: list[pathlib.Path] = []
    for name in names:
        if not name:
            continue
        path = pathlib.Path(name).expanduser()
        if path not in out and (path / ".bench-cam").is_dir():
            out.append(path)
    return out


def scan(dirs: list[pathlib.Path]) -> dict[str, dict[str, Any]]:
    """id → {"jpg": path, "meta": path, "trashed": bool}. A photo counts once its
    metadata is written (bench-cam writes the image first, the JSON last)."""
    found: dict[str, dict[str, Any]] = {}
    for folder in dirs:
        meta_dir = folder / ".bench-cam"
        for where, trashed in ((meta_dir, False), (meta_dir / "trash", True)):
            try:
                names = sorted(p.name for p in where.iterdir())
            except OSError:
                continue
            for name in names:
                pid = name[:-5] if name.endswith(".json") else ""
                if not PID.match(pid) or pid in found:
                    continue
                jpg = (where if trashed else folder) / f"{pid}.jpg"
                if jpg.is_file():
                    found[pid] = {"jpg": jpg, "meta": where / name, "trashed": trashed}
    return found


class HashCache:
    def __init__(self, file: pathlib.Path) -> None:
        self.file = file
        try:
            self.data: dict[str, list] = json.loads(file.read_text())
        except (OSError, ValueError):
            self.data = {}
        self.dirty = False

    def sha(self, path: pathlib.Path) -> str:
        st = path.stat()
        key = str(path)
        hit = self.data.get(key)
        if hit and hit[0] == st.st_size and hit[1] == st.st_mtime_ns:
            return hit[2]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.data[key] = [st.st_size, st.st_mtime_ns, digest]
        self.dirty = True
        return digest

    def save(self, keep: set[str]) -> None:
        if not self.dirty and set(self.data) <= keep:
            return
        self.data = {k: v for k, v in self.data.items() if k in keep}
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data))
        tmp.replace(self.file)
        self.dirty = False


class PhotoSync:
    def __init__(self, hub_url: str, token: str, cam_home: pathlib.Path, cache_file: pathlib.Path,
                 http: httpx.AsyncClient | None = None) -> None:
        self.base = hub_url.rstrip("/") + "/api/hub/bench/photos"
        self.headers = {"Authorization": f"Bearer {token}"}
        self.cam_home = pathlib.Path(cam_home)
        self.cache = HashCache(cache_file)
        self.http = http or httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=5.0))
        self.wake = asyncio.Event()
        self.last: dict[str, Any] = {}

    def poke(self) -> None:
        """Something changed on the camera (a call from the hub's screens)."""
        self.wake.set()

    async def _status(self, **report: Any) -> None:
        try:
            await self.http.post(self.base + "/status", json=report, headers=self.headers)
        except httpx.HTTPError as exc:
            log.warning("zdjęcia: stan do huba nie doszedł: %s", exc)

    async def run_pass(self) -> dict[str, Any]:
        """One pass: compare with the hub, send what it lacks. Returns the report."""
        r = await self.http.get(self.base, headers=self.headers)
        r.raise_for_status()
        hub = r.json().get("photos") or {}
        local = await asyncio.to_thread(scan, photo_dirs(self.cam_home))
        uploaded, synced, errors = 0, 0, []
        for pid in sorted(local, key=lambda p: int(p[1:])):
            item, have = local[pid], hub.get(pid) or {}
            try:
                jsha = await asyncio.to_thread(self.cache.sha, item["jpg"])
                meta = await asyncio.to_thread(item["meta"].read_bytes)
            except OSError:  # moved to the trash this very moment: the next pass has it
                continue
            msha = hashlib.sha256(meta).hexdigest()
            try:
                if have.get("jpg") != jsha:
                    data = await asyncio.to_thread(item["jpg"].read_bytes)
                    resp = await self.http.put(f"{self.base}/{pid}/image", content=data,
                                               headers={**self.headers, "X-Sha256": hashlib.sha256(data).hexdigest(),
                                                        "Content-Type": "image/jpeg"})
                    resp.raise_for_status()
                    uploaded += 1
                if have.get("meta") != msha or bool(have.get("trashed")) != item["trashed"] or have.get("jpg") != jsha:
                    resp = await self.http.put(f"{self.base}/{pid}/meta", params={"trashed": int(item["trashed"])},
                                               content=meta, headers={**self.headers, "Content-Type": "application/json"})
                    resp.raise_for_status()
                synced += 1
            except httpx.HTTPStatusError as exc:  # the hub refused this one photo: go on
                errors.append(f"{pid}: {exc.response.status_code} {exc.response.text[:200]}")
            if uploaded and uploaded % REPORT_EVERY == 0 and have.get("jpg") != jsha:
                await self._status(total=len(local), synced=synced, uploaded=uploaded, errors=errors, running=True)
        await asyncio.to_thread(self.cache.save, {str(i["jpg"]) for i in local.values()})
        self.last = {"total": len(local), "synced": synced, "uploaded": uploaded, "errors": errors[-10:], "at": time.time()}
        await self._status(total=len(local), synced=synced, uploaded=uploaded, errors=errors[-10:], running=False)
        if uploaded or errors:
            log.info("zdjęcia: wysłane do huba %d, zgodne %d z %d, błędy %d", uploaded, synced, len(local), len(errors))
        return self.last

    async def loop(self) -> None:
        """Passes while the link is up (cancelled with the session)."""
        while True:
            try:
                await self.run_pass()
            except (httpx.HTTPError, OSError, ValueError) as exc:
                log.warning("zdjęcia: kopia do huba przerwana: %s", exc)
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=PASS_EVERY_S)
                await asyncio.sleep(SETTLE_S)
            except TimeoutError:
                pass
            self.wake.clear()
