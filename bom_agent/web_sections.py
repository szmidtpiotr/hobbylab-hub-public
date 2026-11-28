"""REST API of sections and of things inside things (ADR-044, stage 15).

Sections group categories above the category tree (parts, tools, models, the
user's own). A thing may hold other things: parts mounted in it and plain
lines of text. Every write returns the fresh list rows of the parts it
touched, so the browser swaps them without reloading the inventory.

Registered by `create_app`.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import contents
from .store import KEEP, StoreError, StoreNotFound, StoreRefused
from .store.action import current_batch


class SectionIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    mode: Literal["quantity", "capability"] = "quantity"
    for_projects: bool = True


class SectionPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=40)
    mode: Literal["quantity", "capability"] | None = None
    for_projects: bool | None = None
    position: int | None = None


class CategorySectionIn(BaseModel):
    section: int | None = None  # None = inherit from the parent


class PutInsideIn(BaseModel):
    """Either a part to mount (`part`, optionally `amount` and `stock`) or a
    plain line (`text`, optionally `amount`)."""

    part: int | None = None
    stock: int | None = None
    amount: float | None = Field(None, gt=0)
    text: str | None = Field(None, max_length=200)


class TakeOutIn(BaseModel):
    box: int | None = None  # None = loose
    amount: float | None = Field(None, gt=0)


class LinePatch(BaseModel):
    text: str | None = Field(None, max_length=200)
    amount: float | None = Field(None, gt=0)


class BoxSectionIn(BaseModel):
    section: int | None = None  # None = not said: read from what lies in the box


class CapabilitiesIn(BaseModel):
    text: str = Field("", max_length=4000)


class PromoteIn(BaseModel):
    category: int
    name: str = Field("", max_length=200)
    box: int | None = None
    keep_inside: bool = False


def register(app: FastAPI, settings: Any) -> None:
    async def call(action: Any) -> Any:
        try:
            return await action
        except contents.ContentsError as exc:
            raise HTTPException(409, str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except StoreRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(502, f"Magazyn odrzucił zapis: {exc}") from exc

    store = lambda: app.state.store  # noqa: E731 — tests swap the store on app.state

    async def sections_out() -> dict[str, Any]:
        from .warsztat import section_view

        cats = await store().list_categories()
        return {
            "sections": [section_view(s) for s in await store().list_sections()],
            "categories": [
                {"id": c.id, "sec": c.section_id, "own_sec": c.own_section_id} for c in cats
            ],
            "batch": current_batch(),
        }

    async def after(host_id: int, *part_ids: int) -> dict[str, Any]:
        """The host's contents and fresh rows of every part touched."""
        from .warsztat import low_threshold, part_row

        low_at = await low_threshold(store())
        rows = []
        for pid in dict.fromkeys((host_id, *part_ids)):
            rows.append(
                part_row(await store().get_part(pid, full=False), settings.public_base_url, low_at)
            )
        return {
            "inside": await contents.inside(store(), host_id),
            "rows": rows,
            "batch": current_batch(),
        }

    # --- sections ------------------------------------------------------------------

    @app.get("/api/hub/sections", tags=["hub"])
    async def sections_list() -> dict[str, Any]:
        return await call(sections_out())

    @app.post("/api/hub/sections", tags=["hub"])
    async def sections_create(body: SectionIn) -> dict[str, Any]:
        await call(
            store().create_section(body.name, mode=body.mode, for_projects=body.for_projects)
        )
        return await sections_out()

    @app.patch("/api/hub/sections/{section_id}", tags=["hub"])
    async def sections_update(section_id: int, body: SectionPatch) -> dict[str, Any]:
        given = body.model_dump(exclude_unset=True)
        await call(
            store().update_section(
                section_id, **{key: (KEEP if value is None else value) for key, value in given.items()}
            )
        )
        return await sections_out()

    @app.delete("/api/hub/sections/{section_id}", tags=["hub"])
    async def sections_delete(section_id: int) -> dict[str, Any]:
        await call(store().delete_section(section_id))
        return await sections_out()

    @app.put("/api/hub/categories/{category_id}/section", tags=["hub"])
    async def category_section(category_id: int, body: CategorySectionIn) -> dict[str, Any]:
        """Which section a category belongs to; `null` = like its parent."""
        await call(store().set_category_section(category_id, body.section))
        return await sections_out()

    @app.put("/api/hub/boxes/{box_id}/section", tags=["hub"])
    async def box_section(box_id: int, body: BoxSectionIn) -> dict[str, Any]:
        """Which section a box is for ("this box is for the drones"); `null` =
        not said — the hub reads it from what lies in the box. Returns the
        fresh boxes of the snapshot."""
        from .warsztat import snapshot

        await call(store().set_location_section(box_id, body.section))
        snap = await snapshot(store(), settings.public_base_url)
        return {"boxes": snap["boxes"], "batch": current_batch()}

    # --- what the workshop can do --------------------------------------------------

    @app.get("/api/hub/capabilities", tags=["hub"])
    async def capabilities(section: int | None = None) -> dict[str, Any]:
        """Tools and instruments (sections with mode `capability`): what each
        can do and where it is."""
        return {"tools": await call(contents.capabilities(store(), section))}

    async def fresh_card(part_id: int) -> dict[str, Any]:
        from .warsztat import part_card

        card = await part_card(store(), part_id, settings.public_base_url)
        return {**card, "batch": current_batch()}

    @app.put("/api/hub/parts/{part_id}/capabilities", tags=["hub"])
    async def capabilities_set(part_id: int, body: CapabilitiesIn) -> dict[str, Any]:
        """What a tool can do, a line per capability; replaces the old text
        (empty = none). Returns the fresh card."""
        await call(contents.set_capabilities(store(), part_id, body.text))
        return await fresh_card(part_id)

    # --- things inside a thing -----------------------------------------------------

    @app.get("/api/hub/parts/{part_id}/inside", tags=["hub"])
    async def inside_list(part_id: int) -> dict[str, Any]:
        return {"inside": await call(contents.inside(store(), part_id))}

    @app.post("/api/hub/parts/{part_id}/inside", tags=["hub"])
    async def inside_put(part_id: int, body: PutInsideIn) -> dict[str, Any]:
        """Mount a part in this thing, or note a plain line of what is in it."""
        if body.part is not None:
            await call(
                contents.mount(
                    store(), body.part, part_id, amount=body.amount, stock_id=body.stock
                )
            )
            return await after(part_id, body.part)
        if body.text and body.text.strip():
            await call(store().add_content_line(part_id, body.text, body.amount or 1))
            return await after(part_id)
        raise HTTPException(400, "Podaj `part` (część do zamontowania) albo `text` (wpis).")

    @app.post("/api/hub/inside/stock/{stock_id}/take-out", tags=["hub"])
    async def inside_take_out(stock_id: int, body: TakeOutIn) -> dict[str, Any]:
        """Take mounted pieces out: into a box, or loose without one."""
        entry = await call(store().get_stock(stock_id))
        host = entry.location.host_part_id if entry.location else None
        if host is None:
            raise HTTPException(409, "Te sztuki nie są zamontowane w żadnej rzeczy.")
        await call(
            contents.take_out(store(), stock_id, location_id=body.box, amount=body.amount)
        )
        return await after(host, entry.part_id)

    @app.patch("/api/hub/inside/lines/{line_id}", tags=["hub"])
    async def inside_line_update(line_id: int, body: LinePatch) -> dict[str, Any]:
        given = body.model_dump(exclude_unset=True)
        line = await call(
            store().update_content_line(
                line_id, **{key: (KEEP if value is None else value) for key, value in given.items()}
            )
        )
        return await after(line.part_id)

    @app.delete("/api/hub/inside/lines/{line_id}", tags=["hub"])
    async def inside_line_delete(line_id: int) -> dict[str, Any]:
        line = await call(store().get_content_line(line_id))
        await call(store().delete_content_line(line_id))
        return await after(line.part_id)

    @app.post("/api/hub/inside/lines/{line_id}/promote", tags=["hub"])
    async def inside_line_promote(line_id: int, body: PromoteIn) -> dict[str, Any]:
        """The line becomes a part with a card of its own — taken out into a
        box (or loose), or still inside the thing with `keep_inside`."""
        line = await call(store().get_content_line(line_id))
        new_id = await call(
            contents.promote_line(
                store(),
                line_id,
                category_id=body.category,
                name=body.name,
                location_id=body.box,
                keep_inside=body.keep_inside,
            )
        )
        return {**(await after(line.part_id, new_id)), "part": new_id}
