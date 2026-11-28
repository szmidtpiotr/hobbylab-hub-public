"""REST API of module descriptions (ADR-034) and of the hub's KiCad libraries.

`/api/hub/module-defs` — the descriptions themselves (not `/api/hub/modules`,
which are the bench's hardware modules). `/api/hub/parts/{part}/module-def` —
the description a part uses; `hlbb` reads it with `hub("#152")`. `{part}` is
the part's number (`152`, `#152` URL-encoded) or its bag number (`P507`).

Registered by `web.create_app` (`register`), which hands in how to wake the
assistant and where the job board is.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, HTTPException

from . import assistant_jobs as aj
from . import kicad
from .module_defs import public, wants_pins
from .store import StoreError, StoreNotFound, StoreRefused

logger = logging.getLogger("bom_agent.pins")


async def find_part_id(store: Any, ref: str) -> int:
    """`152`, `#152` or `P507` → the part's number; 404 when there is none."""
    from .intake.queue import LABEL_RE

    wanted = (ref or "").strip().lstrip("#")
    if wanted.isdigit():
        return int(wanted)
    if LABEL_RE.match(wanted.upper()):
        found = [p.id for p in await store.list_parts() if wanted.upper() in p.labels]
        if len(found) == 1:
            return found[0]
    raise HTTPException(404, f"Nie ma części „{ref}” — podaj numer (#152) albo numer torebki (P507).")


def register(
    app: FastAPI,
    settings: Any,
    *,
    wake: Callable[[str], Awaitable[dict[str, Any]]],
    job_board: Callable[[], Any],
) -> None:
    root = kicad.library_root(settings.hub_db_path)
    installer = kicad.Installer(root, _download)
    app.state.kicad = installer

    def store() -> Any:
        if settings.inventory_store != "sqlite":
            raise HTTPException(409, "Opisy modułów wymagają własnej bazy (INVENTORY_STORE=sqlite).")
        app.state.store.migrate()
        return app.state.store

    async def call(work: Awaitable[Any]) -> Any:
        try:
            return await work
        except StoreNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except StoreRefused as exc:
            raise HTTPException(400, str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(502, f"Magazyn odrzucił zapis: {exc}") from exc

    # --- the descriptions ----------------------------------------------------------

    @app.get("/api/hub/module-defs", tags=["opisy modułów"])
    async def module_defs_list() -> dict[str, Any]:
        """Every module description, each with the parts that use it."""
        return {"module_defs": [public(d) for d in await call(store().list_module_defs())]}

    @app.get("/api/hub/module-defs/{def_id}", tags=["opisy modułów"])
    async def module_defs_get(def_id: int) -> dict[str, Any]:
        return public(await call(store().get_module_def(def_id)))

    @app.post("/api/hub/module-defs", status_code=201, tags=["opisy modułów"])
    async def module_defs_create(body: dict[str, Any]) -> dict[str, Any]:
        """New description: `{"name", "pins": [...], "row_pitch", "kicad_symbol",
        "kicad_footprint", "source", "status", "notes", "part_id"?}`; with
        `part_id` the part uses it at once."""
        fields = dict(body)
        part_ref = fields.pop("part_id", None)
        s = store()
        made = await call(s.save_module_def(None, fields))
        if part_ref not in (None, ""):
            made = await call(s.link_module_def(await find_part_id(s, str(part_ref)), made["id"]))
        return public(made)

    @app.patch("/api/hub/module-defs/{def_id}", tags=["opisy modułów"])
    async def module_defs_update(def_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Change fields; `version` grows. New pins or pitch make it a draft again."""
        return public(await call(store().save_module_def(def_id, body)))

    @app.post("/api/hub/module-defs/{def_id}/verify", tags=["opisy modułów"])
    async def module_defs_verify(def_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """„Sprawdzone”: `{"by": "Piotr", "note": "porównane z płytką"}` (both optional)."""
        body = body or {}
        by = str(body.get("by") or "person")
        return public(await call(store().verify_module_def(def_id, by, str(body.get("note") or ""))))

    # --- a part's description ---------------------------------------------------------

    @app.get("/api/hub/parts/{part}/module-def", tags=["opisy modułów"])
    async def part_module_def(part: str) -> dict[str, Any]:
        """The description the part uses, with `part_id`. 404 when it has none.
        A `draft` is usable but unverified (hlbb draws it beside the board)."""
        s = store()
        part_id = await find_part_id(s, part)
        found = await call(s.module_def_for_part(part_id))
        if found is None:
            raise HTTPException(404, f"Część #{part_id} nie ma opisu modułu.")
        return {"part_id": part_id, **public(found)}

    @app.put("/api/hub/parts/{part}/module-def", tags=["opisy modułów"])
    async def part_module_def_link(part: str, body: dict[str, Any]) -> dict[str, Any]:
        """The part uses description `{"module_def_id": 3}`; `null` = none
        („tak samo jak #120” = the id of #120's description)."""
        s = store()
        part_id = await find_part_id(s, part)
        def_id = body.get("module_def_id")
        linked = await call(s.link_module_def(part_id, int(def_id) if def_id is not None else None))
        return {"part_id": part_id, "module_def": public(linked)}

    @app.get("/api/hub/parts/{part}/pins", tags=["opisy modułów"])
    async def part_pins(part: str) -> dict[str, Any]:
        """Everything the card's Pins section shows: the description, whether
        the part is a module/IC, planned assistant jobs, the KiCad library state."""
        s = store()
        part_id = await find_part_id(s, part)
        item = await call(s.get_part(part_id, full=False))
        found = await call(s.module_def_for_part(part_id))
        board = job_board()
        jobs = [
            {"id": j["id"], "run_at": j.get("run_at"), "state": j["state"]}
            for j in [*board.open("pinout"), *board.waiting("pinout")]
            if part_id in (j["payload"].get("part_ids") or [])
        ]
        category = item.category.label if item.category else ""
        return {
            "part_id": part_id,
            "eligible": wants_pins(category, item.mount or "") or found is not None,
            "module_def": public(found),
            "jobs": jobs,
            "kicad": {"installed": kicad.library(root).installed()},
        }

    # --- KiCad first --------------------------------------------------------------------

    @app.get("/api/hub/parts/{part}/module-def/kicad", tags=["opisy modułów"])
    async def part_kicad_candidates(part: str, q: str = "") -> dict[str, Any]:
        """Symbols from the installed KiCad libraries that may be this part
        (by MPN and name, or by `q`), each with pins and row pitch. `exact` =
        one symbol named like the MPN or name — taken without asking."""
        s = store()
        part_id = await find_part_id(s, part)
        lib = kicad.library(root)
        if not lib.installed():
            return {"part_id": part_id, "installed": False, "exact": False, "candidates": []}
        if q.strip():
            out = await _resolve(lib, name=q.strip())
        else:
            item = await call(s.get_part(part_id, full=False))
            out = await _resolve(lib, name=item.name, mpn=item.mpn)
        return {"part_id": part_id, **out}

    async def use_kicad_symbol(s: Any, part_id: int, symbol: str, by: str) -> dict[str, Any]:
        """The part uses the description of KiCad `symbol`: an existing one with
        the same symbol when there is one (shared), else a new verified one."""
        try:
            return await call(aj.use_kicad_symbol(s, root, part_id, symbol, by))
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc

    @app.post("/api/hub/parts/{part}/module-def/kicad", tags=["opisy modułów"])
    async def part_kicad_accept(part: str, body: dict[str, Any]) -> dict[str, Any]:
        """Take the KiCad symbol a person chose: `{"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"}`.
        Verified at once (ADR-034 pt 3) — the person confirmed the match."""
        s = store()
        part_id = await find_part_id(s, part)
        symbol = str(body.get("kicad_symbol") or "")
        if ":" not in symbol:
            raise HTTPException(400, "Podaj kicad_symbol w postaci biblioteka:symbol")
        linked = await use_kicad_symbol(s, part_id, symbol, "person (KiCad)")
        return {"part_id": part_id, "module_def": public(linked)}

    # --- the assistant, for modules KiCad does not know --------------------------------

    @app.post("/api/hub/parts/{part}/module-def/describe", tags=["opisy modułów"])
    async def part_describe(part: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """„Opisz piny”: `{"at": null}` = now, `{"at": "2026-11-17T02:00:00+01:00"}`
        = at that moment. KiCad first: an exact symbol match is taken at once
        and no job is made (`status: "kicad"`)."""
        body = body or {}
        s = store()
        part_id = await find_part_id(s, part)
        at = body.get("at") or None
        try:
            how, found = await call(aj.ask_pinout(s, job_board(), root, part_id, at))
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        if how == "kicad":
            return {"status": "kicad", "module_def": public(found)}
        if at:
            return {"status": "planned", "job": found}
        return {**await wake("pinout"), "job": found}

    @app.delete("/api/hub/module-def-jobs/{job_id}", tags=["opisy modułów"])
    async def part_describe_cancel(job_id: int) -> dict[str, Any]:
        """Call off a planned description that has not started."""
        try:
            return aj.cancel_pinout(job_board(), job_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0])) from exc
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc

    # --- installing the libraries -------------------------------------------------------

    @app.get("/api/settings/kicad", tags=["ustawienia"])
    async def kicad_status() -> dict[str, Any]:
        """State of the hub's KiCad libraries: none / running / done / failed."""
        return installer.status()

    @app.post("/api/settings/kicad/install", status_code=202, tags=["ustawienia"])
    async def kicad_install() -> dict[str, Any]:
        """Install or update the libraries from KiCad's GitLab in the background
        (two archives of about 12 MB, then an index — a minute or two)."""
        if settings.inventory_store != "sqlite":
            raise HTTPException(409, "Biblioteki KiCada wymagają własnej bazy (INVENTORY_STORE=sqlite).")
        logger.info("KiCad: instalacja bibliotek do %s", root)
        return installer.start()


async def _resolve(lib: kicad.KicadLibrary, **kwargs: str) -> dict[str, Any]:
    import asyncio

    return await asyncio.to_thread(lambda: lib.resolve(**kwargs))


async def _download(url: str, path: Any) -> int:
    from .files_client import download_to_file

    return await download_to_file(url, path)
