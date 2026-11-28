"""HTTP routes of the assistant's questions (P8.1) — the contract is in
docs/pytania-asystenta-hub2.md §7. No model is called: they work without an API key, but only on
the hub's own database."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from . import fix_proposals as fx
from . import questions as qs


def register(app: FastAPI, settings: Any) -> None:
    def deps() -> qs.Deps:
        engine = getattr(app.state, "chat", None)
        extra = engine.job_deps() if engine is not None and engine.job_deps is not None else {}
        extra = {**extra, "queue": app.state.queue, "proposals": app.state.proposals}
        return qs.Deps.from_extra(app.state.store, settings.hub_db_path, extra)

    def not_ready() -> JSONResponse | None:
        if settings.inventory_store != "sqlite":
            return JSONResponse(status_code=409, content={
                "detail": "Pytania asystenta działają tylko na własnej bazie huba.", "code": "not_ready"})
        app.state.store.migrate()
        return None

    def lang_of(value: Any) -> str:
        return "en" if str(value or "").lower().startswith("en") else "pl"

    async def one(d: qs.Deps, q: dict[str, Any], lang: str) -> dict[str, Any]:
        return {"question": await qs.view(d, q, lang), "open": d.book.count_open()}

    @app.get("/api/hub/questions/count", tags=["asystent"])
    async def questions_count() -> Any:
        """How many questions wait: `{"open": n}` — cheap enough for the chat button's badge."""
        refused = not_ready()
        if refused:
            return refused
        d = deps()
        await qs.sweep(d)
        return {"open": d.book.count_open()}

    @app.get("/api/hub/questions", tags=["asystent"])
    async def questions_list(status: str = "open", lang: str = "pl", limit: int = 50, exclude: str = "") -> Any:
        """The questions as cards: `status` open | answered (last 7 days) | all. `exclude=fix_proposals`
        leaves out external agents' card fixes (hub2 shows them on the card and in a review, P9.5);
        only then the answer also has `fixes`, the number of open card fixes. Without it: as ever."""
        refused = not_ready()
        if refused:
            return refused
        if status not in ("open", "answered", "all"):
            raise HTTPException(400, "„status”: open, answered albo all.")
        if exclude not in ("", "fix_proposals"):
            raise HTTPException(400, "„exclude”: fix_proposals albo puste.")
        d = deps()
        rows = await qs.listing(d, status, lang_of(lang), max(1, min(limit, 200)), skip_fixes=bool(exclude))
        out: dict[str, Any] = {"open": d.book.count_open(), "questions": rows}
        if exclude:
            out["fixes"] = len(fx.open_fixes(d))
        return out

    @app.get("/api/hub/fix-proposals", tags=["asystent"])
    async def fix_proposals(lang: str = "pl", detail: int = 1, limit: int = fx.DETAIL_MAX) -> Any:
        """Open card fixes of external agents (P9.5): `total`, `agents` (count per key), `part_ids`,
        `ids` and, with `detail=1`, `proposals` oldest first (at most `limit`) with their was -> will be
        `rows`. Answer one with `POST /api/hub/questions/{id}/answer` (`choice` 0 = Zrób, 1 = Nie)."""
        refused = not_ready()
        if refused:
            return refused
        d = deps()
        await qs.sweep(d)
        return await fx.overview(d, lang_of(lang), detail=bool(detail), limit=max(1, min(limit, fx.DETAIL_HARD)))

    @app.get("/api/hub/parts/{part_id}/fix-proposals", tags=["asystent"])
    async def part_fix_proposals(part_id: int, lang: str = "pl") -> Any:
        """The open card fixes of external agents for one part, with was -> will be rows."""
        refused = not_ready()
        if refused:
            return refused
        d = deps()
        await qs.sweep(d)
        return await fx.for_part(d, part_id, lang_of(lang))

    @app.post("/api/hub/questions/{qid}/answer", tags=["asystent"])
    async def questions_answer(qid: int, body: dict[str, Any]) -> Any:
        """`{"choice": 0}` or `{"other": "…"}` (when allowed), `"lang"` optional."""
        refused = not_ready()
        if refused:
            return refused
        d, lang = deps(), lang_of(body.get("lang"))
        try:
            q = await qs.answer(d, qid, choice=body.get("choice"), other=body.get("other"), lang=lang)
        except qs.QuestionError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return await one(d, q, lang)

    @app.post("/api/hub/questions/{qid}/dismiss", tags=["asystent"])
    async def questions_dismiss(qid: int, body: dict[str, Any] | None = None) -> Any:
        """"Pomiń": the question goes; the assistant will not ask it again."""
        refused = not_ready()
        if refused:
            return refused
        d = deps()
        try:
            q = await qs.dismiss(d, qid)
        except qs.QuestionError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return await one(d, q, lang_of((body or {}).get("lang")))

    @app.post("/api/hub/questions/{qid}/undo", tags=["asystent"])
    async def questions_undo(qid: int, body: dict[str, Any] | None = None) -> Any:
        """Undo the change of a "Yes"; the question is open again."""
        refused = not_ready()
        if refused:
            return refused
        d, lang = deps(), lang_of((body or {}).get("lang"))
        try:
            q = await qs.undo(d, qid, lang)
        except qs.QuestionError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return await one(d, q, lang)
