"""HTTP routes of the whole-box photo (P8.11) — contract in docs/zdjecie-pudelka-hub2.md §4."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from .intake import whole_box as wb
from .intake.queue import IntakeError

CACHE = {"Cache-Control": "public, max-age=86400"}


async def set_mode(app: FastAPI, item_id: int, box: Any, corners: Any = None) -> wb.State:
    """Set (or adjust) the item's whole-box mode; WholeBoxError / IntakeError for the person."""
    queue, store = app.state.queue, app.state.store
    item = await queue.get(item_id)
    if item.parent_id is not None:
        item = await queue.get(item.parent_id)
    refusal = wb.refusal_for(item)
    if refusal:
        raise wb.WholeBoxError(refusal)
    locked = await wb.lock_reason(item, app.state.proposals)
    if locked:
        raise wb.WholeBoxError(locked)
    locations = await store.list_locations()
    found = wb.find_box(locations, box)
    if found is None:
        raise wb.WholeBoxError(f"Nie ma pudełka {box!r}.")
    if wb.grid_of(found) is None:
        raise wb.WholeBoxError(
            f"Pudełko {found.code} nie ma siatki przegródek — całe pudełko da się pociąć tylko "
            "według siatki. Ustaw ją w kreatorze pudełek."
        )
    shot = item.frames[0].version
    if corners is not None:
        checked: wb.Corners | None = wb.check_corners(corners)
    else:
        # The same box keeps the corners the person set; another box starts afresh.
        before = wb.resolve(item, locations)
        same = item.whole_box and item.whole_box.get("box_id") == found.id
        checked = before.corners if same and before.corners_set else None
    value = wb.stored_value(found.id, checked, shot)
    item = await queue.set_whole_box(item.id, value)
    if (item.location_hint or "") != found.code:
        item = await queue.set_location_hint(item.id, found.code)
    return wb.resolve(item, locations)


def register(app: FastAPI, settings: Any) -> None:
    async def item_of(item_id: int) -> Any:
        try:
            item = await app.state.queue.get(item_id)
            return await app.state.queue.get(item.parent_id) if item.parent_id else item
        except IntakeError as exc:
            raise HTTPException(404, str(exc)) from exc

    async def view(item: Any) -> dict[str, Any]:
        state = wb.resolve(item, await app.state.store.list_locations())
        locked = await wb.lock_reason(item, app.state.proposals) or wb.refusal_for(item)
        photo = item.as_dict().get("photo_url", "")
        return state.as_dict(item.id, locked=locked, photo_url=photo)

    @app.get("/api/intake/{item_id}/box", tags=["intake"])
    async def whole_box_state(item_id: int) -> dict[str, Any]:
        """The item's whole-box mode: box, grid, corners, compartments with crop addresses."""
        return await view(await item_of(item_id))

    @app.put("/api/intake/{item_id}/box", tags=["intake"])
    async def whole_box_set(item_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"box": id | code, "corners": [[x,y]×4]?}` — set or adjust the mode."""
        item = await item_of(item_id)
        if body.get("box") in (None, ""):
            raise HTTPException(400, "Podaj pudełko („box”).")
        try:
            await set_mode(app, item.id, body["box"], body.get("corners"))
        except (wb.WholeBoxError, IntakeError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return await view(await item_of(item.id))

    @app.delete("/api/intake/{item_id}/box", tags=["intake"])
    async def whole_box_clear(item_id: int) -> dict[str, Any]:
        """Back to an ordinary photo (the box stays the item's place)."""
        item = await item_of(item_id)
        locked = await wb.lock_reason(item, app.state.proposals)
        if locked:
            raise HTTPException(409, locked)
        try:
            await app.state.queue.set_whole_box(item.id, None)
        except IntakeError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"active": False}

    def shot_path(item: Any, version: str | None) -> Path:
        frames = item.frames
        if not frames:
            raise HTTPException(404, "Ta pozycja nie ma zdjęcia")
        frame = next((f for f in frames if f.version == version), None) if version else frames[0]
        if frame is None:
            raise HTTPException(404, "Nie ma takiego ujęcia tej pozycji")
        path = Path(frame.payload_path)
        if not path.is_file():
            raise HTTPException(410, "Plik zdjęcia zniknął z dysku serwera")
        return path

    @app.get("/api/intake/{item_id}/box/crop", tags=["intake"])
    async def whole_box_crop(item_id: int, g: str, q: str, v: str | None = None,
                             w: int | None = None) -> Response:
        """One compartment, rectified: `g` = rows,cols,r,c,h,w; `q` = the corners (8 numbers)."""
        item = await item_of(item_id)
        if w is not None and w not in wb.CROP_EDGES:
            raise HTTPException(400, f"w={w} — dozwolone: {', '.join(map(str, sorted(wb.CROP_EDGES)))}")
        try:
            rows, cols, cell = wb.parse_g(g)
            corners = wb.parse_q(q)
        except wb.WholeBoxError as exc:
            raise HTTPException(400, str(exc)) from exc
        path = shot_path(item, v)

        def make() -> bytes:
            image = wb.open_upright(path)
            return wb.jpeg(wb.cut(image, corners, rows, cols, cell, w or wb.AGENT_EDGE))

        return Response(await asyncio.to_thread(make), media_type="image/jpeg", headers=CACHE)

    @app.get("/api/intake/{item_id}/box/sheet", tags=["intake"])
    async def whole_box_sheet(item_id: int, q: str, v: str | None = None,
                              w: int | None = None) -> Response:
        """The whole box rectified with its live grid outlined and numbered — the preview."""
        item = await item_of(item_id)
        state = wb.resolve(item, await app.state.store.list_locations())
        if not state.rows:
            raise HTTPException(409, state.problem or "Ta pozycja nie jest zdjęciem całego pudełka.")
        try:
            corners = wb.parse_q(q)
        except wb.WholeBoxError as exc:
            raise HTTPException(400, str(exc)) from exc
        edge = max(160, min(int(w or wb.SHEET_EDGE), 2048))
        path = shot_path(item, v)
        cells = [comp.cell for comp in state.compartments]

        def make() -> bytes:
            image = wb.open_upright(path)
            return wb.jpeg(wb.sheet(image, corners, state.rows, state.cols, cells, edge))

        return Response(await asyncio.to_thread(make), media_type="image/jpeg", headers=CACHE)
