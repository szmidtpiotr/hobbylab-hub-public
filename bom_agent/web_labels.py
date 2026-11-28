"""Bag labels in the hub (spec 2026-11-18): the texts a label starts with,
a preview, and printing through the bench's `printer` driver.

The preview and the print render the same image from the same fields, so
what the person sees is what comes out. Fields changed in the popup are for
that print only — they never change the part.

Registered by `create_app`.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict, replace
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator

from .bench import BenchUnavailable
from .labels import TEMPLATES, LabelFields, default_box_fields, default_fields, render_png
from .store import StoreNotFound

TemplateId = Literal["strip", "bag", "large"]


# Which template fits the roll the printer reports (brother_ql's names).
TEMPLATE_OF_MEDIA = {"62": "large", "29": "bag", "12": "strip"}
STATUS_TIMEOUT_S = 5


class FieldsIn(BaseModel):
    # Limits keep one preview from rendering a metre of tape (or worse).
    category: str | None = Field(None, max_length=80)
    name: str | None = Field(None, max_length=200)
    params: list[Annotated[str, Field(max_length=60)]] | None = Field(None, max_length=6)
    place: str | None = Field(None, max_length=40)
    note: str | None = Field(None, max_length=600)
    legacy_p: str | None = Field(None, max_length=20)


class LabelIn(BaseModel):
    # A part's bag label or a box label — exactly one of the two.
    part_id: int | None = None
    box_id: int | None = None
    template: TemplateId = "bag"
    fields: FieldsIn | None = None

    @model_validator(mode="after")
    def one_target(self) -> "LabelIn":
        if (self.part_id is None) == (self.box_id is None):
            raise ValueError("podaj part_id albo box_id")
        return self


async def printer_status(app: FastAPI) -> dict[str, Any] | None:
    """The bench driver's status (`media` = the loaded roll), or None when
    the bench or the printer does not answer in time."""

    async def ask() -> dict[str, Any] | None:
        status, _h, chunks = await app.state.benches.relay("printer", "GET", "api/status", "", {}, b"")
        raw = b"".join([c async for c in chunks])
        return json.loads(raw) if status == 200 else None

    try:
        return await asyncio.wait_for(ask(), STATUS_TIMEOUT_S)
    except (BenchUnavailable, TimeoutError, ValueError):
        return None


def register(app: FastAPI, settings: Any) -> None:
    async def fields_of(part_id: int | None, template: str, edits: FieldsIn | None,
                        box_id: int | None = None) -> LabelFields:
        if box_id is not None:
            try:
                fields = default_box_fields(await app.state.store.get_location(box_id))
            except StoreNotFound as exc:
                raise HTTPException(404, f"Nie ma takiego pudełka: {box_id}") from exc
        else:
            try:
                part = await app.state.store.get_part(part_id)
            except StoreNotFound as exc:
                raise HTTPException(404, f"Nie ma takiego numeru: #{part_id}") from exc
            fields = default_fields(part, template)
        if edits:
            changes = {k: v for k, v in edits.model_dump().items() if v is not None}
            if "params" in changes:
                changes["params"] = tuple(p for p in changes["params"] if p.strip())
            fields = replace(fields, **changes)
        return fields

    async def png(body: LabelIn) -> bytes:
        fields = await fields_of(body.part_id, body.template, body.fields, body.box_id)
        return await asyncio.to_thread(render_png, body.template, fields, settings.hub_public_url)

    @app.get("/api/hub/labels/defaults", tags=["hub"])
    async def label_defaults(part_id: int | None = None, box_id: int | None = None,
                             template: TemplateId = "bag") -> dict[str, Any]:
        if (part_id is None) == (box_id is None):
            raise HTTPException(422, "podaj part_id albo box_id")
        fields = await fields_of(part_id, template, None, box_id)
        printer = await printer_status(app)
        media = str((printer or {}).get("media") or "")
        # "29x90" (die-cut) and unknown rolls: start from the bag label.
        suggested = TEMPLATE_OF_MEDIA.get(media, "bag")
        return {
            "fields": {**asdict(fields), "params": list(fields.params)},
            "templates": [{"id": t.id, "tape_mm": t.tape_mm} for t in TEMPLATES.values()],
            "labeled": await app.state.store.labeled(part_id) if part_id is not None else None,
            "printer": printer,
            "suggested": suggested,
        }

    @app.post("/api/hub/labels/preview", tags=["hub"])
    async def label_preview(body: LabelIn) -> Response:
        return Response(await png(body), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/api/hub/labels/print", tags=["hub"])
    async def label_print(body: LabelIn) -> dict[str, Any]:
        image = await png(body)
        template = TEMPLATES[body.template]
        query = f"label={template.print_tape}" + ("&media=any" if template.pair else "")
        try:
            status, _headers, chunks = await app.state.benches.relay(
                "printer", "POST", "print", query, {"content-type": "image/png"}, image
            )
            answer = b"".join([c async for c in chunks])
        except BenchUnavailable as exc:
            raise HTTPException(502, str(exc)) from exc
        if status >= 400:
            text = answer.decode("utf-8", "replace")
            try:
                text = str(json.loads(text).get("error") or text)
            except (ValueError, AttributeError):
                pass  # not the driver's JSON: show what came
            raise HTTPException(502, f"Drukarka: {text[:300]}")
        if body.part_id is None:  # a box label: nothing to remember on a part
            return {"ok": True, "labeled": None}
        await app.state.store.mark_labeled(body.part_id, body.template)
        return {"ok": True, "labeled": await app.state.store.labeled(body.part_id)}
