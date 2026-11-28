"""HTTP routes of the chat assistant (plan 2026-11, stage 2) — own module.

The contract between this backend and the hub2 frontend is fixed; see
`chat.py` for the engine and `chat_actions.py` for the action cards.
Tests replace `app.state.chat_client` (`api_key -> AsyncAnthropic`-like)
with `tests/fake_anthropic.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from . import app_settings, chat_actions, chat_issue
from .bench import BenchUnavailable
from .chat import ChatEngine, NotReady, message_view, screen_context, update_settings
from .github_client import GitHubClient
from .store import StoreError


def _client(api_key: str) -> Any:
    from anthropic import AsyncAnthropic

    return AsyncAnthropic(api_key=api_key)


def register(app: FastAPI, settings: Any) -> None:
    # Tests hand in a fake client before the first request.
    if not hasattr(app.state, "chat_client"):
        app.state.chat_client = _client
    def github(token: str) -> Any:
        # Looked up at the call: web_projects installs it, tests swap it for a fake on a mock transport.
        make = getattr(app.state, "github_client", None) or GitHubClient
        return make(token)

    engine = ChatEngine(settings, Path(settings.bom_db_path).parent, lambda: app.state.chat_client, github)
    app.state.chat = engine
    engine.benches = lambda: getattr(app.state, "benches", None)  # created later in `create_app`

    def not_ready(reason: str) -> JSONResponse:
        texts = {
            "store": "Czat działa tylko na własnej bazie huba.",
            "disabled": "Czat jest wyłączony w Ustawieniach → Asystent.",
            "bench_offline": "Komputer z asystentem jest wyłączony albo niepołączony. Włącz go albo przełącz "
                             "silnik na API (Ustawienia → Asystent).",
            "bench_claude": "Na komputerze z asystentem Claude Code nie jest gotowy albo niezalogowany. "
                            "Zaloguj go albo przełącz silnik na API (Ustawienia → Asystent).",
            "bench_old": "Program na komputerze z asystentem jest za stary i nie obsługuje czatu. "
                         "Zaktualizuj go albo przełącz silnik na API (Ustawienia → Asystent).",
            "no_key": "Brak klucza API Anthropic (Ustawienia → Asystent).",
        }
        return JSONResponse(status_code=409, content={
            "detail": texts.get(reason, "Czat nie jest gotowy."), "code": "not_ready", "reason": reason})

    def tables() -> JSONResponse | None:
        try:
            engine.ensure()
        except NotReady as exc:
            return not_ready(exc.reason)
        return None

    def conversation_or_404(cid: int) -> dict[str, Any]:
        try:
            return engine.chat.conversation(cid)
        except KeyError:
            raise HTTPException(404, "Nie ma takiej rozmowy.") from None

    @app.get("/api/chat/state", tags=["czat"])
    async def chat_state() -> dict[str, Any]:
        if engine.settings.inventory_store == "sqlite":
            engine.ensure()
        return engine.state()

    @app.get("/api/chat/conversations", tags=["czat"])
    async def chat_conversations() -> Any:
        refused = tables()
        if refused:
            return refused
        return {"conversations": engine.chat.conversations(50)}

    @app.post("/api/chat/conversations", tags=["czat"])
    async def chat_new_conversation() -> Any:
        refused = tables()
        if refused:
            return refused
        return engine.chat.create_conversation()

    @app.get("/api/chat/conversations/{cid}", tags=["czat"])
    async def chat_conversation(cid: int) -> Any:
        refused = tables()
        if refused:
            return refused
        conversation = conversation_or_404(cid)
        return {"conversation": conversation, "messages": engine.messages(cid), "busy": engine.busy(cid)}

    @app.post("/api/chat/conversations/{cid}/messages", tags=["czat"])
    async def chat_send(cid: int, body: dict[str, Any]) -> Any:
        """Streams the answer as NDJSON: start, delta…, tool, escalate, proposal, done | error."""
        refused = tables()
        if refused:
            return refused
        conversation_or_404(cid)
        state = engine.state()
        if not state["ready"]:
            return not_ready(state["reason"])
        turn = engine.claim(cid)
        if turn is None:
            return JSONResponse(status_code=409, content={
                "detail": "Ta rozmowa właśnie dostaje odpowiedź — poczekaj albo zatrzymaj ją.",
                "code": "busy"})
        try:
            prepared = await engine.prepare(cid, body)
        except ValueError as exc:
            engine.release(cid, turn)
            raise HTTPException(400, str(exc)) from exc
        except BaseException:
            engine.release(cid, turn)
            raise

        async def lines():
            try:
                async for event in engine.run(prepared, turn):
                    yield (json.dumps(event, ensure_ascii=False) + "\n").encode()
            finally:
                engine.release(cid, turn)

        return StreamingResponse(
            lines(), media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/chat/conversations/{cid}/stop", tags=["czat"])
    async def chat_stop(cid: int) -> Any:
        refused = tables()
        if refused:
            return refused
        conversation_or_404(cid)
        return {"stopped": engine.stop(cid)}

    async def card(cid: int, pid: int, action: str) -> Any:
        refused = tables()
        if refused:
            return refused
        conversation_or_404(cid)
        try:
            if action == "confirm":
                proposal = await chat_actions.confirm(engine.chat, engine.store(), cid, pid,
                                                      ctx_factory=engine.action_context)
            elif action == "reject":
                proposal = await chat_actions.reject(engine.chat, cid, pid)
            else:
                proposal = await chat_actions.undo(engine.chat, engine.store(), cid, pid,
                                                   ctx_factory=engine.action_context)
        except chat_actions.ProposalMissing:
            raise HTTPException(404, "Nie ma takiej propozycji w tej rozmowie.") from None
        except chat_actions.ProposalConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"proposal": proposal}

    @app.post("/api/chat/conversations/{cid}/proposals/{pid}/confirm", tags=["czat"])
    async def chat_confirm(cid: int, pid: int) -> Any:
        """"Zrób": executes the card once, as one History batch (actor "agent")."""
        return await card(cid, pid, "confirm")

    @app.post("/api/chat/conversations/{cid}/proposals/{pid}/reject", tags=["czat"])
    async def chat_reject(cid: int, pid: int) -> Any:
        return await card(cid, pid, "reject")

    @app.post("/api/chat/conversations/{cid}/proposals/{pid}/undo", tags=["czat"])
    async def chat_undo(cid: int, pid: int) -> Any:
        return await card(cid, pid, "undo")

    # --- dictation (stage 9, ADR-051): the recording goes through the bench socket to its speech
    # recognition. Works with both chat engines: the text only lands in the message box.

    TRANSCRIBE_MAX = 10 * 1024 * 1024

    @app.post("/api/chat/transcribe", tags=["czat"])
    async def chat_transcribe(request: Request) -> Any:
        """Raw body = the recording (`Content-Type: audio/*`, at most 10 MB) → `{"text": "…"}`."""
        content_type = request.headers.get("content-type", "")
        if not content_type.lower().startswith("audio/"):
            raise HTTPException(415, "Nagranie musi mieć typ audio/… (Content-Type).")
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > TRANSCRIBE_MAX:
            raise HTTPException(413, "Nagranie jest za duże (najwyżej 10 MB).")
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > TRANSCRIBE_MAX:
                raise HTTPException(413, "Nagranie jest za duże (najwyżej 10 MB).")
        if not body:
            raise HTTPException(400, "Puste nagranie.")
        conn = engine.stt_conn()
        if conn is None:
            raise HTTPException(503, "Rozpoznawanie mowy działa, gdy komputer przy stole jest włączony.")
        try:
            status, _head, chunks = await conn.request(
                "stt", "POST", "transcribe", "lang=pl", {"content-type": content_type}, bytes(body))
            data = b"".join([c async for c in chunks])
        except BenchUnavailable as exc:
            raise HTTPException(502, f"Rozpoznawanie mowy nie odpowiedziało: {str(exc)[:150]}") from exc
        if status != 200:
            raise HTTPException(502, "Rozpoznawanie mowy nie udało się. Spróbuj nagrać jeszcze raz.")
        try:
            text = json.loads(data)["text"]
            if not isinstance(text, str):
                raise TypeError
        except (ValueError, KeyError, TypeError):
            raise HTTPException(502, "Rozpoznawanie mowy zwróciło coś niezrozumiałego.") from None
        return {"text": text.strip()}

    # --- screen notes (P2.7) ----------------------------------------------------------
    # No model is called and the chat need not be ready: only the hub's own database is.

    @app.post("/api/chat/conversations/{cid}/screen-note", tags=["czat"])
    async def chat_screen_note(cid: int, body: dict[str, Any]) -> Any:
        """"Uwaga do tego ekranu": the sentence and the screen it is about. With a GitHub key the
        answer carries one pending card that opens an issue; without it the note is kept here."""
        refused = tables()
        if refused:
            return refused
        conversation_or_404(cid)
        text = chat_issue.sentence_text(body.get("text"))
        if not text:
            raise HTTPException(400, "Pusta uwaga.")
        raw = body.get("context")
        if raw is not None and not isinstance(raw, dict):
            raise HTTPException(400, "„context” ma być obiektem.")
        screen = await screen_context(engine.store(), settings.hub_db_path, raw)
        kept = dict(screen.raw)
        if "buttons" in kept:
            kept["buttons"] = chat_issue.buttons_of(kept)
        raw_json = json.dumps(kept, ensure_ascii=False, default=str)
        if len(raw_json) > 20000:  # kept as sent, but never a megabyte of it
            raw_json = json.dumps({"truncated": True, "route": chat_issue.route_of(kept)})
        user = engine.chat.add_message(
            cid, role="user", kind="screen_note", text=text, context_json=raw_json,
            note=screen.note, chip=screen.chip, lang=screen.lang,
        )
        ctx = engine.action_context(screen.lang, cid, user["id"])
        cards: list[dict[str, Any]] = []
        if app_settings.github_token():
            notice = engine.chat.add_message(
                cid, role="assistant", kind="notice", code="screen_note", lang=screen.lang,
                reply_to=user["id"],
                text=ctx.t("Mogę to zgłosić — sprawdź kartę.", "I can report this — check the card."),
            )
            try:
                cards.append(await chat_actions.propose(
                    engine.chat, ctx, cid, notice["id"], {"kind": "screen_note", "text": text}))
            except chat_actions.NoCard as exc:  # the key went away in this very moment
                notice = engine.chat.update_message(notice["id"], code="note_saved", text=str(exc))
            except Exception as exc:
                engine.chat.delete_message(notice["id"])
                engine.chat.delete_message(user["id"])
                if isinstance(exc, (chat_actions.ActionError, StoreError)):
                    raise HTTPException(409, str(exc)) from exc
                raise
        else:
            number = int(engine.chat.add_note(text, kept, route=chat_issue.route_of(kept))["id"])
            notice = engine.chat.add_message(
                cid, role="assistant", kind="notice", code="note_saved", lang=screen.lang,
                reply_to=user["id"], text=chat_actions.not_configured_text(ctx, number),
            )
        return {"messages": [message_view(engine.chat.message_row(user["id"])),
                             message_view(engine.chat.message_row(notice["id"]), cards)]}

    # --- job chips (the part card's assistant buttons) ---------------------------------------
    # Like a screen note: no model is called, so the chat need not be ready (no key, no spend
    # limit) — only the conversation and the hub's own database. The answer is one card that
    # queues the job when the person taps "Zrób" (`chat_actions`: review_part, rate_part, …).

    job_kinds = {"review": "review_part", "rate": "rate_part", "datasheet": "find_datasheet",
                 "pins": "describe_pins", "box": "suggest_box"}
    job_labels = {
        "review": ("Przeanalizuj ponownie", "Re-analyse"),
        "rate": ("Oceń przydatność", "Rate usefulness"),
        "datasheet": ("Znajdź datasheet", "Find the datasheet"),
        "pins": ("Opisz piny", "Describe the pins"),
        "box": ("Zapytaj o pudełko", "Ask for a box"),
    }

    @app.post("/api/chat/conversations/{cid}/job", tags=["czat"])
    async def chat_job(cid: int, body: dict[str, Any]) -> Any:
        """`{"job": "review"|"rate"|"datasheet"|"pins"|"box", "part_id", "note"?, "context"?}`: adds the
        person's chip and one card with "Zrób" / "Nie". 400 for a bad request, 409 when the job
        cannot be queued now (the reason is in `detail`); then nothing stays stored."""
        refused = tables()
        if refused:
            return refused
        conversation_or_404(cid)
        job = body.get("job")
        if job not in job_kinds:
            raise HTTPException(400, f"Nieznane zlecenie: wybierz jedno z {', '.join(job_kinds)}.")
        part_id = body.get("part_id")
        if isinstance(part_id, bool) or not isinstance(part_id, int) or part_id < 1:
            raise HTTPException(400, "„part_id” ma być numerem części.")
        note = str(body.get("note") if body.get("note") is not None else "").strip()
        if job == "review":
            if not note:
                raise HTTPException(400, "Napisz notatkę dla asystenta.")
            if len(note) > 2000:
                raise HTTPException(400, "Notatka dłuższa niż 2000 znaków.")
        raw = body.get("context")
        if raw is not None and not isinstance(raw, dict):
            raise HTTPException(400, "„context” ma być obiektem.")
        try:
            await engine.store().get_part(part_id, full=False)
        except StoreError:
            raise HTTPException(400, f"Nie ma części #{part_id}.") from None
        screen = await screen_context(engine.store(), settings.hub_db_path, {**(raw or {}), "part_id": part_id})
        ctx = engine.action_context(screen.lang, cid)
        label = ctx.t(*job_labels[job])
        proposal_args = {"kind": job_kinds[job], "part": f"#{part_id}"}
        if job == "review":
            proposal_args["note"] = note
        try:  # refused now = no messages at all (not even a conversation title)
            await chat_actions.REGISTRY[job_kinds[job]].check(ctx, {k: v for k, v in proposal_args.items() if k != "kind"})
        except (chat_actions.ActionError, StoreError) as exc:
            raise HTTPException(409, str(exc)) from exc
        kept = {k: v for k, v in screen.raw.items() if k != "buttons"}
        raw_json = json.dumps(kept, ensure_ascii=False, default=str)
        if len(raw_json) > 20000:
            raw_json = json.dumps({"truncated": True, "route": chat_issue.route_of(kept)})
        user = engine.chat.add_message(
            cid, role="user", kind="job", text=f"{label}: {note}" if job == "review" else label,
            context_json=raw_json, note=screen.note, chip=screen.chip, lang=screen.lang,
        )
        ctx = engine.action_context(screen.lang, cid, user["id"])
        notice = engine.chat.add_message(
            cid, role="assistant", kind="notice", code="job", lang=screen.lang, reply_to=user["id"],
            text=ctx.t("Sprawdź kartę.", "Check the card."),
        )
        try:
            card = await chat_actions.propose(engine.chat, ctx, cid, notice["id"], proposal_args)
        except Exception as exc:
            engine.chat.delete_message(notice["id"])
            engine.chat.delete_message(user["id"])
            if isinstance(exc, (chat_actions.ActionError, StoreError)):
                raise HTTPException(409, str(exc)) from exc
            raise
        return {"messages": [message_view(engine.chat.message_row(user["id"])),
                             message_view(engine.chat.message_row(notice["id"]), [card])]}

    @app.get("/api/chat/notes", tags=["czat"])
    async def chat_notes() -> Any:
        """Screen notes kept here (GitHub was not set or refused them), newest first."""
        refused = tables()
        if refused:
            return refused
        return {"notes": [{"id": n["id"], "at": n["at"], "text": n["text"], "route": n["route"],
                           "issue_url": n["issue_url"]} for n in engine.chat.notes(100)]}

    # -----------------------------------------------------------------------------------

    @app.get("/api/chat/settings", tags=["czat"])
    async def chat_settings_get() -> dict[str, Any]:
        return engine.settings_view()

    @app.put("/api/chat/settings", tags=["czat"])
    async def chat_settings_put(body: dict[str, Any]) -> dict[str, Any]:
        try:
            update_settings(body)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return engine.settings_view()
