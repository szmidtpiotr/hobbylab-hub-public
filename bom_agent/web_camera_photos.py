"""REST for the hub's copy of the camera photos (ADR-030 point 5).

For the bench program (its bench key in `Authorization: Bearer …`):

* `GET  /api/hub/bench/photos` — what the hub has (id → sha256 of image and
  meta, trash state), so the bench sends only what is missing or changed;
* `PUT  /api/hub/bench/photos/{id}/image` — the photo file (`X-Sha256` checked);
* `PUT  /api/hub/bench/photos/{id}/meta?trashed=0|1` — bench-cam's JSON;
* `POST /api/hub/bench/photos/status` — `{"total", "synced", "uploaded",
  "errors", "running"}` after (and during) a pass.

For the screens: `GET /api/hub/camera/photos/sync` — "N of M copied", last pass.

The camera screens' own calls keep going to `/api/hub/modules/camera/call/…`;
when the bench does not answer, `web.py` asks `offline_answer` from here.
`GET photos/Z14.jpg` is drawn on the hub either way (`photo_render`): the
bench only ever sends the clean original.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

from .camera_photos import PhotoError, PhotoStore, offline_answer, store_dir


def register(app: FastAPI, settings: Any) -> PhotoStore:
    store = PhotoStore(store_dir(settings))
    app.state.camera_photos = store

    def bench_of(request: Request) -> str:
        from .bench import bench_for_token

        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else ""
        bench_id = bench_for_token(token) if token else None
        if bench_id is None:
            raise HTTPException(401, "Nieznany klucz stanowiska")
        return bench_id

    @app.get("/api/hub/bench/photos", tags=["hub"])
    async def bench_photos_index(request: Request) -> dict[str, Any]:
        bench_of(request)
        return {"photos": store.index()}

    @app.put("/api/hub/bench/photos/{pid}/image", tags=["hub"])
    async def bench_photo_image(pid: str, request: Request) -> dict[str, Any]:
        bench_of(request)
        try:
            return store.put_image(pid, await request.body(), request.headers.get("x-sha256", ""))
        except PhotoError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.put("/api/hub/bench/photos/{pid}/meta", tags=["hub"])
    async def bench_photo_meta(pid: str, request: Request, trashed: int = 0) -> dict[str, Any]:
        bench_of(request)
        try:
            return store.put_meta(pid, await request.body(), bool(trashed))
        except PhotoError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/hub/bench/photos/status", tags=["hub"])
    async def bench_photo_status(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        return store.record_status(bench_of(request), body)

    @app.get("/api/hub/camera/photos/sync", tags=["hub"])
    async def photo_sync_view() -> dict[str, Any]:
        """How far the copy of the bench's photos is: `photos` on the hub,
        `bench_total` / `bench_synced` as the bench last counted, `last_sync`."""
        return store.sync_view()

    return store


_PHOTO_CALL = re.compile(r"^photos/(Z\d+)\.jpg$")


def camera_photo_id(path: str) -> str | None:
    """`photos/Z14.jpg` → `Z14` (the drawn photo); anything else → None."""
    match = _PHOTO_CALL.match(path.strip("/"))
    return match.group(1) if match else None


def offline_response(store: PhotoStore, request: Request, path: str) -> Response | None:
    """The camera call answered from the hub's copy (bench off), else `None`."""
    answer = offline_answer(store, request.method, path, dict(request.query_params))
    if answer is None:
        return None
    status, ctype, body = answer
    return Response(body, status_code=status, media_type=ctype, headers={"X-Hub-Copy": "1"})
