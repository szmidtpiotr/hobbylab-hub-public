"""REST API of units under a part (ADR-041, stage 14.1).

Units of a part, adding them (one by one or "add N"), a unit's card with
every measurement, changing state, note and place, measurements with files
(CSV, chart) and the unit's label on the bench printer.

Registered by `create_app`.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
from dataclasses import asdict
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field

from .bench import BenchUnavailable
from .labels import TEMPLATES, render_png, render_unit_png, unit_fields
from .units import is_battery
from .web_labels import TEMPLATE_OF_MEDIA, printer_status
from .store import KEEP, StoreError, StoreNotFound, StoreRefused

MAX_FILE = 5 * 1024 * 1024
MAX_FILES = 6
UNIT_TEMPLATES = ('strip', 'bag')  # what `UnitLabelIn` accepts


class UnitsIn(BaseModel):
    count: int = Field(1, ge=1, le=200)
    labels: list[str] | None = Field(None, max_length=200)
    note: str = Field("", max_length=2000)
    stock_id: int | None = None
    status: str = "unknown"
    grow: bool = False  # pieces that just arrived: the quantity goes up too
    existing: int = Field(0, ge=0, le=200)  # number this many pieces already on hand first


class FileIn(BaseModel):
    name: str = Field(..., max_length=200)
    kind: Literal["chart", "data", "other"] = "other"
    data_b64: str


class MeasurementIn(BaseModel):
    kind: Literal["capacity", "voltage", "resistance", "self_discharge", "charger", "powerbank", "cable", "other"] = "other"
    outcome: Literal["", "cutoff", "time_limit", "user_stop", "removed", "protection", "unknown", "source_off"] = ""
    note: str = Field("", max_length=4000)
    taken_at: str | None = Field(None, max_length=40)
    source: str = Field("person", max_length=60)
    params: list[dict[str, Any]] = Field(default_factory=list, max_length=40)
    files: list[FileIn] = Field(default_factory=list, max_length=MAX_FILES)


class IcTestIn(BaseModel):
    """A DIP IC test result from the tester screen, saved with a part (P8.7)."""

    verdict: Literal["good", "bad", "unknown"]
    chip: str = Field("", max_length=120)
    tested_with: Literal["test", "identify"] = "test"
    summary: str = Field("", max_length=2000)
    run: int | None = None
    seconds: float | None = None
    unit_id: int | None = None
    taken_at: str | None = Field(None, max_length=40)


class UnitLabelIn(BaseModel):
    template: Literal["strip", "bag"] = "strip"


def register(app: FastAPI, settings: Any) -> None:
    async def call(action: Any) -> Any:
        try:
            return await action
        except StoreNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except StoreRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(502, f"Magazyn odrzucił zapis: {exc}") from exc

    store = lambda: app.state.store  # noqa: E731 — tests swap the store on app.state

    def with_urls(item: dict[str, Any]) -> dict[str, Any]:
        for m in [item.get("last"), *item.get("history", [])]:
            for f in (m or {}).get("files", []):
                f["url"] = f"/api/hub/measurement-files/{f['id']}"
        return item

    # The address in a unit's QR code (`labels.unit_qr_url`): short and upper
    # case, so the code stays small. Any case works.
    @app.get("/U/{label}", include_in_schema=False)
    @app.get("/u/{label}", include_in_schema=False)
    async def unit_short_link(label: str) -> RedirectResponse:
        from .units import UnitError, normalize_label

        try:
            target = f"/hub/#/unit/{normalize_label(label)}"
        except UnitError:
            target = "/hub/"
        return RedirectResponse(target, status_code=302)

    @app.get("/api/hub/parts/{part_id}/units", tags=["hub"])
    async def part_units(part_id: int) -> dict[str, Any]:
        await call(store().get_part(part_id, full=False))
        return {"units": [with_urls(x) for x in await call(store().list_units(part_id))]}

    @app.post("/api/hub/parts/{part_id}/units", tags=["hub"])
    async def add_units(part_id: int, body: UnitsIn) -> dict[str, Any]:
        added = await call(
            store().add_units(
                part_id, body.count, labels=body.labels or None, note=body.note, stock_id=body.stock_id,
                status=body.status, grow=body.grow, existing=body.existing,
            )
        )
        return {"added": added, "units": await call(store().list_units(part_id))}

    @app.get("/api/hub/units", tags=["hub"])
    async def all_units() -> dict[str, Any]:
        """Every unit (number, part, state) — the search knows units by number."""
        return {"units": [
            {"label": x["label"], "part_id": x["part_id"], "status": x["status"]}
            for x in await call(store().list_units())
        ]}

    async def unit_view(unit: int | str) -> dict[str, Any]:
        item = with_urls(await call(store().get_unit(unit)))
        part = await call(store().get_part(item["part_id"], full=False))
        item["part"] = {
            "id": part.id,
            "name": part.name,
            "category": part.category.name if part.category else "",
            "battery": is_battery(part.category.label if part.category else "", part.name),
            "stock": [
                {"id": s.id, "place": s.location.code if s.location and s.location.known else "",
                 "label": s.label or ""}
                for s in part.stock
            ],
        }
        return item

    @app.get("/api/hub/units/{unit}", tags=["hub"])
    async def get_unit(unit: str) -> dict[str, Any]:
        """A unit by number ("A5") or id, with every measurement and its files."""
        return await unit_view(unit)

    @app.patch("/api/hub/units/{unit_id}", tags=["hub"])
    async def update_unit(unit_id: int, body: dict[str, Any]) -> dict[str, Any]:
        unknown = set(body) - {"label", "status", "note", "stock_id", "model"}
        if unknown:
            raise HTTPException(422, f"Nieznane pola: {', '.join(sorted(unknown))}")
        if body.get("model"):
            from .battery_profiles import KNOWN_CELLS

            if body["model"] not in KNOWN_CELLS:
                raise HTTPException(422, f"Nieznany model ogniwa: {body['model']}")
        await call(
            store().update_unit(
                unit_id,
                label=body.get("label", KEEP),
                status=body.get("status", KEEP),
                note=body.get("note", KEEP),
                stock_id=body.get("stock_id", KEEP),
                model=body.get("model", KEEP),
            )
        )
        return await unit_view(unit_id)

    @app.post("/api/hub/units/{unit_id}/measurements", tags=["hub"])
    async def add_measurement(unit_id: int, body: MeasurementIn) -> dict[str, Any]:
        unit = await call(store().get_unit(unit_id))
        files = []
        for f in body.files:
            try:
                data = base64.b64decode(f.data_b64, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise HTTPException(422, f"Plik {f.name}: zły zapis base64") from exc
            if len(data) > MAX_FILE:
                raise HTTPException(413, f"Plik {f.name} jest za duży (do 5 MB)")
            files.append((f.name, f.kind, data))
        await call(
            store().add_measurement(
                unit["part_id"], body.params, unit_id=unit_id, kind=body.kind, outcome=body.outcome,
                note=body.note, taken_at=body.taken_at, source=body.source, files=files,
            )
        )
        return await unit_view(unit_id)

    @app.get("/api/hub/parts/{part_id}/ic-tests", tags=["hub"])
    async def part_ic_tests(part_id: int) -> dict[str, Any]:
        """The saved IC tests of a part: the latest, the older ones, how many."""
        from .ic_test import view

        await call(store().get_part(part_id, full=False))
        return view(await call(store().list_ic_tests(part_id)))

    @app.post("/api/hub/parts/{part_id}/ic-tests", tags=["hub"])
    async def save_ic_test(part_id: int, body: IcTestIn) -> dict[str, Any]:
        """Save an IC test result with the part (or with one of its units)."""
        from . import ic_test
        from .store.action import current_batch

        await call(
            store().add_measurement(
                part_id,
                ic_test.params(body.verdict, body.chip, tested_with=body.tested_with,
                               summary=body.summary, run=body.run, seconds=body.seconds),
                unit_id=body.unit_id, kind=ic_test.KIND, note=ic_test.note_line(body.verdict, body.chip),
                taken_at=body.taken_at, source=ic_test.SOURCE,
            )
        )
        return {**ic_test.view(await call(store().list_ic_tests(part_id))), "batch": current_batch()}

    @app.delete("/api/hub/measurements/{measurement_id}", tags=["hub"])
    async def delete_measurement(measurement_id: int) -> dict[str, Any]:
        """Remove a measurement (undoable in the history)."""
        from .store.action import current_batch

        out = await call(store().delete_measurement(measurement_id))
        return {"ok": True, **out, "batch": current_batch()}

    @app.delete("/api/hub/units/{unit_id}", tags=["hub"])
    async def delete_unit(unit_id: int) -> dict[str, Any]:
        """Remove a unit made by mistake, with its measurements (undoable)."""
        from .store.action import current_batch

        out = await call(store().delete_unit(unit_id))
        return {"ok": True, **out, "batch": current_batch()}

    @app.get("/api/hub/measurement-files/{media_id}", tags=["hub"])
    async def measurement_file(media_id: int) -> Response:
        file = await call(store().get_measurement_file(media_id))
        data, media_type = await call(store().read_file(file["file_ref"]))
        return Response(data, media_type=media_type, headers={"Cache-Control": "private, max-age=86400"})

    # --- the unit's label -----------------------------------------------------

    async def unit_png(unit_id: int, template: str) -> tuple[dict[str, Any], bytes]:
        unit = await call(store().get_unit(unit_id))
        if template == "bag":
            # The part's own bag label with the unit's number and note (2026-11-24).
            part = await call(store().get_part(unit["part_id"]))
            fields = unit_fields(part, unit)
            image = await asyncio.to_thread(render_png, "bag", fields, settings.hub_public_url)
            return unit, image
        image = await asyncio.to_thread(
            render_unit_png, template, unit["label"], unit["part_name"], settings.hub_public_url
        )
        return unit, image

    @app.get("/api/hub/units/{unit_id}/label/defaults", tags=["hub"])
    async def unit_label_defaults(unit_id: int) -> dict[str, Any]:
        """What the shared label sheet needs for a unit: the two templates a
        unit supports (the texts come from the unit, so `fields` is read-only
        information), the loaded roll and the template that fits it."""
        unit = await call(store().get_unit(unit_id))
        part = await call(store().get_part(unit["part_id"]))
        fields = unit_fields(part, unit)
        printer = await printer_status(app)
        media = str((printer or {}).get("media") or "")
        suggested = TEMPLATE_OF_MEDIA.get(media)
        return {
            "label": unit["label"],
            "fields": {**asdict(fields), "params": list(fields.params)},
            "templates": [{"id": t.id, "tape_mm": t.tape_mm} for t in TEMPLATES.values() if t.id in UNIT_TEMPLATES],
            "labeled": None,
            "printer": printer,
            "suggested": suggested if suggested in UNIT_TEMPLATES else "strip",
        }

    @app.post("/api/hub/units/{unit_id}/label/preview", tags=["hub"])
    async def unit_label_preview(unit_id: int, body: UnitLabelIn) -> Response:
        _unit, image = await unit_png(unit_id, body.template)
        return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/api/hub/units/{unit_id}/label/print", tags=["hub"])
    async def unit_label_print(unit_id: int, body: UnitLabelIn) -> dict[str, Any]:
        _unit, image = await unit_png(unit_id, body.template)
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
        return {"ok": True}

