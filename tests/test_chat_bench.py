"""Stage 9 (P9.1, P9.2) server side: the chat through the bench PC and dictation
(docs/czat-stanowisko-mowa-hub2.md, ADR-050, ADR-051).

The bench is a fake `Connection` whose socket runs a script inside the app's own event loop. The
script plays the program at the PC: it answers `chat` with `chat_event` / `chat_done` and calls the
chat's tools over real HTTP (httpx on the ASGI app) at `/chat-mcp/` with the turn key, exactly like
`claude -p` would. No network, no Claude, no live system."""

from __future__ import annotations

import asyncio
import base64
import json
import struct
import threading
from typing import Any

import httpx
import pytest

from bom_agent import app_settings, assistant_api, chat, chat_actions, chat_bench
from bom_agent.bench import Connection
from tests.test_chat import HAIKU, OPUS, SONNET, hub, kinds, streamed  # noqa: F401 — `hub` is a fixture

HEAD = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


class Bench:
    """A connected bench: records what the hub sent, runs `script(bench, chat_msg)` per `chat`."""

    def __init__(self, app: Any, script: Any = None, *, stt: dict | None = None, chat: int | None = 1,
                 claude_ok: bool = True) -> None:
        self.app, self.script = app, script
        self.sent: list[dict[str, Any]] = []
        self.chats: list[dict[str, Any]] = []
        self.stops: list[str] = []
        self.reqs: list[dict[str, Any]] = []
        self.stt_reply: Any = None
        self.started = threading.Event()
        self.finished: set[str] = set()
        self.tasks: list[Any] = []
        self.conn = Connection("b1", self)
        self.conn.hello = {"t": "hello", "assistant": {"ok": claude_ok}, "stt": stt if stt is not None else {"ok": True}}
        if chat is not None:
            self.conn.hello["chat"] = chat
        self.conn.on_chat = chat_bench.on_message

    # the socket the hub writes to
    async def send_text(self, text: str) -> None:
        msg = json.loads(text)
        self.sent.append(msg)
        loop = asyncio.get_running_loop()
        if msg["t"] == "chat":
            self.chats.append(msg)
            self.started.set()
            if self.script is not None:
                self.tasks.append(loop.create_task(self.script(self, msg)))
        elif msg["t"] == "chat_stop":
            self.stops.append(msg["turn"])
            if msg["turn"] not in self.finished:
                self.tasks.append(loop.create_task(self.done(msg, ok=True, text="")))
        elif msg["t"] == "req":
            self.reqs.append(msg)
            self.tasks.append(loop.create_task(self.answer_req(msg)))

    async def answer_req(self, req: dict[str, Any]) -> None:
        reply = self.stt_reply
        if isinstance(reply, str):  # a bench error
            await self.conn.handle(json.dumps({"t": "err", "id": req["id"], "error": reply}))
            return
        status, body = reply or (200, b'{"text": " Dwa rezystory po sto om. "}')
        await self.conn.handle(json.dumps({"t": "res", "id": req["id"], "status": status, "headers": {}}))
        await self.conn.handle(struct.pack(">I", req["id"]) + body)
        await self.conn.handle(json.dumps({"t": "end", "id": req["id"]}))

    # what the program says
    async def event(self, msg: dict[str, Any], kind: str, **fields: Any) -> None:
        await self.conn.handle(json.dumps({"t": "chat_event", "turn": msg["turn"], "kind": kind, **fields}))

    async def done(self, msg: dict[str, Any], ok: bool = True, text: str = "", error: str = "") -> None:
        self.finished.add(msg["turn"])
        await self.conn.handle(json.dumps({"t": "chat_done", "turn": msg["turn"], "ok": ok, "text": text,
                                           "error": error, "seconds": 1.0}))

    async def mcp(self, token: str | None, method: str, params: dict | None = None, path: str = "/chat-mcp/",
                  **headers: str) -> httpx.Response:
        head = {**HEAD, **headers}
        if token is not None:
            head["Authorization"] = f"Bearer {token}"
        body = {"jsonrpc": "2.0", "id": 1, "method": method, **({"params": params} if params else {})}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://hub") as client:
            return await client.post(path, json=body, headers=head)

    async def call(self, msg: dict[str, Any], name: str, args: dict[str, Any]) -> str:
        """The program calls a tool on `/chat-mcp/` with the turn's key; the tool event goes first."""
        await self.event(msg, "tool", name=name)
        out = await self.mcp(msg["token"], "tools/call", {"name": name, "arguments": args})
        assert out.status_code == 200, out.text
        result = out.json()["result"]
        return "\n".join(c["text"] for c in result["content"] if c.get("type") == "text")


def connect(hub, script: Any = None, **kwargs: Any) -> Bench:
    """Engine "agent" with this bench as the assistant."""
    bench = Bench(hub.c.app, script, **kwargs)
    data = app_settings.load()
    data.update(assistant_engine="agent", assistant_bench="b1")
    app_settings.save(data)
    hub.c.app.state.benches.live["b1"] = bench.conn
    return bench


def proposals(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e["proposal"] for e in events if e["t"] == "proposal"]


TAKE = {"kind": "take", "part": "P412", "n": 1}


# --- readiness -------------------------------------------------------------------------------


def test_state_reasons_and_via(hub):
    st = hub.c.get("/api/chat/state").json()
    assert st["via"] == "api" and st["ready"] is True and st["stt"] is False
    data = app_settings.load()
    data.update(assistant_engine="agent", assistant_bench="b1")
    app_settings.save(data)
    st = hub.c.get("/api/chat/state").json()
    assert st["engine"] == "agent" and st["via"] == "bench"
    assert st["ready"] is False and st["reason"] == "bench_offline"
    cid = hub.new()
    r = hub.c.post(f"/api/chat/conversations/{cid}/messages", json={"text": "hej"})
    assert r.status_code == 409 and r.json()["reason"] == "bench_offline" and "komputer" in r.json()["detail"].lower()

    bench = connect(hub, claude_ok=False)
    assert hub.c.get("/api/chat/state").json()["reason"] == "bench_claude"
    bench.conn.hello["assistant"] = {"ok": True}
    del bench.conn.hello["chat"]
    assert hub.c.get("/api/chat/state").json()["reason"] == "bench_old"
    bench.conn.hello["chat"] = 1
    assistant_api.save_key(hub.tmp, "")  # no API key: the subscription does not need one
    st = hub.c.get("/api/chat/state").json()
    assert st["ready"] is True and st["reason"] == "" and st["via"] == "bench" and st["stt"] is True
    # speech recognition comes and goes with the `stt` message
    asyncio.run(bench.conn.handle(json.dumps({"t": "stt", "stt": {"ok": False, "error": "brak CUDA"}})))
    assert hub.c.get("/api/chat/state").json()["stt"] is False
    asyncio.run(bench.conn.handle(json.dumps({"t": "stt", "stt": {"ok": True, "model": "large-v3-turbo"}})))
    assert hub.c.get("/api/chat/state").json()["stt"] is True


# --- a whole turn ----------------------------------------------------------------------------------


def test_turn_streams_makes_a_card_through_chat_mcp_and_the_card_works(hub):
    seen: dict[str, Any] = {}

    async def script(b: Bench, msg: dict[str, Any]) -> None:
        seen["msg"] = msg
        names = await b.mcp(msg["token"], "tools/list")
        seen["names"] = {t["name"] for t in names.json()["result"]["tools"]}
        seen["tools"] = {t["name"]: t for t in names.json()["result"]["tools"]}
        await b.event(msg, "delta", text="Zerkam. ")
        seen["search"] = await b.call(msg, "search_parts", {"query": "PIR"})
        seen["lookup"] = await b.call(msg, "hub_lookup", {"query": "P412"})
        seen["card"] = await b.call(msg, "propose_action", TAKE)
        seen["bad"] = await b.call(msg, "propose_action", {"kind": "nope"})
        seen["on_mcp"] = (await b.mcp(msg["token"], "tools/list", path="/mcp/")).status_code
        seen["on_agent"] = (await b.mcp(msg["token"], "tools/list", path="/agent-mcp/")).status_code
        await b.event(msg, "delta", text="Karta czeka.")
        await b.done(msg, text="Zerkam. Karta czeka.")

    bench = connect(hub, script)
    cid = hub.new()
    events = hub.send(cid, "wziąłem jeden PIR", context={"lang": "pl"})
    assert kinds(events) == ["start", "delta", "tool", "tool", "tool", "proposal", "tool", "delta", "done"]
    assert [e["name"] for e in events if e["t"] == "tool"] == ["search_parts", "hub_lookup", "propose_action",
                                                                 "propose_action"]
    msg = events[-1]["message"]
    assert msg["text"] == "Zerkam. Karta czeka." and msg["tier"] == "fast" and msg["model"] == HAIKU
    assert msg["cost_usd"] == 0 and msg["stopped"] is False and msg["escalated"] is None
    card = proposals(events)[0]
    assert card["kind"] == "take" and card["state"] == "pending" and card["conversation_id"] == cid
    assert msg["proposals"] == [card]
    # What the hub sent: the doc's shape, the fast model, history as text, the paragraph, a PATH.
    sent = bench.chats[0]
    assert set(sent) == {"t", "turn", "model", "system", "prompt", "mcp_path", "token", "max_turns"}
    assert sent["model"] == HAIKU and sent["mcp_path"] == "/chat-mcp/" and sent["max_turns"] == 10
    assert len(sent["token"]) >= 40 and sent["turn"]
    assert sent["prompt"].startswith(chat_bench.PROMPT_LEAD + "### Person:\n")
    assert sent["prompt"].rstrip().endswith("wziąłem jeden PIR")
    assert sent["system"].endswith("Write your answer as plain text in your final message; the hub shows it in the chat.")
    assert "\n\nHow you run here\n" in sent["system"]
    # The tool list: read tools + chat tools + propose_action + escalate; nothing that writes the inventory.
    assert seen["names"] == {*chat.READ_TOOLS, "hub_lookup", "boxes", "show_photo", "escalate", "propose_action"}
    schema = seen["tools"]["propose_action"]["inputSchema"]
    assert schema == chat_actions.propose_tool()["input_schema"]
    assert "PIR" in seen["search"] or "HC-SR501" in seen["search"]
    assert "126" in seen["lookup"]
    assert f"Card #{card['id']}" in seen["card"] and "NOT done" in seen["card"] and "Zrób/Nie" in seen["card"]
    assert seen["bad"].startswith("ERROR: Nieznany rodzaj zmiany")
    assert seen["on_mcp"] == 401 and seen["on_agent"] == 401  # a turn key opens only /chat-mcp/
    # Nothing was written, and nothing was priced.
    assert hub.q() == {"k": "exact", "n": 2}
    assert hub.db().execute("SELECT COUNT(*) FROM chat_usage").fetchone()[0] == 0
    # The key died with the turn.
    after = asyncio.run(Bench(hub.c.app).mcp(sent["token"], "tools/list"))
    assert after.status_code == 401
    # "Zrób" and "Cofnij" work through the ordinary endpoints.
    url = f"/api/chat/conversations/{cid}/proposals/{card['id']}"
    done = hub.c.post(url + "/confirm")
    assert done.status_code == 200 and done.json()["proposal"]["state"] == "done"
    assert hub.q() == {"k": "exact", "n": 1}
    undone = hub.c.post(url + "/undo")
    assert undone.json()["proposal"]["state"] == "undone" and hub.q() == {"k": "exact", "n": 2}
    # Second question: the history is in the prompt, oldest first.
    bench.script = _answer("Jeszcze raz.")
    hub.send(cid, "a drugi?")
    prompt = bench.chats[1]["prompt"]
    assert prompt.index("### Person:") < prompt.index("### Assistant:") < prompt.rindex("### Person:")
    assert "Zerkam. Karta czeka." in prompt and "a drugi?" in prompt


def _answer(text: str):
    async def script(b: Bench, msg: dict[str, Any]) -> None:
        await b.event(msg, "delta", text=text)
        await b.done(msg, text=text)

    return script


def test_tokens_and_keys_are_not_interchangeable(hub):
    seen: dict[str, Any] = {}

    async def script(b: Bench, msg: dict[str, Any]) -> None:
        seen["token"] = msg["token"]
        seen["nobody"] = (await b.mcp(None, "tools/list")).status_code
        seen["garbage"] = (await b.mcp("x" * 43, "tools/list")).status_code
        seen["bench_key"] = (await b.mcp(seen["bench_key_secret"], "tools/list")).status_code
        seen["agent_key"] = (await b.mcp(seen["agent_secret"], "tools/list")).status_code
        # a client cannot choose the turn by sending the server-set header itself
        seen["spoof"] = (await b.mcp(None, "tools/list", **{chat_bench.TURN_HEADER: msg["token"]})).status_code
        seen["ok"] = (await b.mcp(msg["token"], "tools/list")).status_code
        await b.done(msg, text="ok")

    code = hub.c.post("/api/hub/bench/code").json()["code"]
    seen["bench_key_secret"] = hub.c.post("/api/hub/bench/pair", json={"code": code, "name": "x"}).json()["token"]
    seen["agent_secret"] = hub.c.post("/api/hub/agent-keys", json={"name": "P", "scope": "propose"}).json()["secret"]
    connect(hub, script)
    hub.send(hub.new(), "hej")
    assert (seen["nobody"], seen["garbage"], seen["bench_key"], seen["agent_key"], seen["spoof"], seen["ok"]) == (
        401, 401, 401, 401, 401, 200)
    # and the other way round: the bench key and the agent key do not open /mcp/ ... with a turn key
    out = asyncio.run(Bench(hub.c.app).mcp(seen["token"], "tools/list", path="/mcp/"))
    assert out.status_code == 401


# --- hand-up --------------------------------------------------------------------------------------


def test_escalate_hands_up_drops_cards_and_reruns_on_the_stronger_model(hub):
    seen: dict[str, Any] = {}

    async def script(b: Bench, msg: dict[str, Any]) -> None:
        if msg["model"] == HAIKU:
            seen["first_token"] = msg["token"]
            await b.event(msg, "delta", text="Sprawdzę… ")
            await b.call(msg, "propose_action", TAKE)  # a card of the weak model: dropped
            seen["esc"] = await b.call(msg, "escalate", {"tier": "design", "reason": "dobór zamiennika"})
        else:
            seen["second"] = msg
            seen["old_dead"] = (await b.mcp(seen["first_token"], "tools/list")).status_code
            seen["again"] = await b.call(msg, "escalate", {"tier": "design", "reason": "jeszcze raz"})
            await b.event(msg, "delta", text="Weź BC548 [[part:127]].")
            await b.done(msg, text="Weź BC548 [[part:127]].")

    bench = connect(hub, script)
    events = hub.send(hub.new(), "czym zastąpić BC547?")
    assert kinds(events) == ["start", "delta", "tool", "proposal", "escalate", "delta", "done"]
    esc = next(e for e in events if e["t"] == "escalate")
    assert esc == {"t": "escalate", "tier": "design", "model": OPUS, "reason": "dobór zamiennika"}
    assert [e["name"] for e in events if e["t"] == "tool"].count("escalate") == 0  # like the API path
    msg = events[-1]["message"]
    assert msg["text"] == "Weź BC548 [[part:127]]." and msg["tier"] == "design" and msg["model"] == OPUS
    assert msg["escalated"] == {"from": "fast", "reason": "dobór zamiennika"}
    assert msg["proposals"] == []
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal WHERE state = 'pending'").fetchone()[0] == 0
    assert seen["esc"] == chat_bench.HANDED
    # The weak model was stopped at once, the strong one got a fresh key and the same handover text.
    assert bench.stops == [bench.chats[0]["turn"]]
    first, second = bench.chats
    assert second["model"] == OPUS and second["token"] != first["token"] and second["turn"] != first["turn"]
    assert second["prompt"].rstrip().endswith("[handed up from the fast model: dobór zamiennika. "
                                              "You are the stronger model now — answer it yourself.]")
    assert seen["old_dead"] == 401
    assert seen["again"] == chat_bench.ESCALATE_REFUSED  # once per question


def test_fast_tier_guard_photos_and_careful_cards_hand_up_without_running(hub):
    seen: dict[str, Any] = {"calls": []}

    async def script(b: Bench, msg: dict[str, Any]) -> None:
        seen["calls"].append(msg["model"])
        if msg["model"] == HAIKU:
            seen["token"] = msg["token"]
            seen["photo"] = await b.call(msg, name_of(seen), {"part": "#126"} if name_of(seen) == "part_photos"
                                         else {"what": "Z14"})
            await asyncio.sleep(0.2)  # the model would go on; the hub must not wait for it
        else:
            await b.event(msg, "delta", text="Oto zdjęcie.")
            await b.done(msg, text="Oto zdjęcie.")

    def name_of(state: dict[str, Any]) -> str:
        return state["tool"]

    for tool in ("part_photos", "show_photo"):
        seen["tool"] = tool
        bench = connect(hub, script)
        events = hub.send(hub.new(), "pokaż zdjęcie")
        esc = next(e for e in events if e["t"] == "escalate")
        assert esc["tier"] == "careful" and esc["reason"] == "photo" and esc["model"] == SONNET
        assert seen["photo"] == chat_bench.HANDED
        assert bench.stops == [bench.chats[0]["turn"]]  # chat_stop right away
        assert events[-1]["message"]["model"] == SONNET and events[-1]["message"]["text"] == "Oto zdjęcie."
    # a card kind that needs the careful model
    seen["tool"] = "x"

    async def card_script(b: Bench, msg: dict[str, Any]) -> None:
        if msg["model"] == HAIKU:
            seen["edit"] = await b.call(msg, "propose_action", {"kind": "edit_part", "part": "#126", "name": "X"})
        else:
            await b.done(msg, text="Dobrze.")

    bench = connect(hub, card_script)
    events = hub.send(hub.new(), "popraw kartę")
    esc = next(e for e in events if e["t"] == "escalate")
    assert esc["tier"] == "careful" and esc["reason"] == chat_actions.kind_of("edit_part").handup_reason
    assert seen["edit"] == chat_bench.HANDED
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == 0
    # The careful tier may look at photos itself (no guard there).

    async def careful(b: Bench, msg: dict[str, Any]) -> None:
        seen["careful_photo"] = await b.call(msg, "show_photo", {"what": "Z14"})
        await b.done(msg, text="Widzę.")

    bench = connect(hub, careful)
    events = hub.send(hub.new(), "zdjęcie", tier="careful")
    assert bench.stops == [] and seen["careful_photo"] != chat_bench.HANDED
    assert not any(e["t"] == "escalate" for e in events)


# --- stop, failures -----------------------------------------------------------------------------


def test_stop_sends_chat_stop_and_keeps_the_partial_text(hub):
    async def script(b: Bench, msg: dict[str, Any]) -> None:
        await b.event(msg, "delta", text="Zaczynam od ")
        await asyncio.sleep(30)  # killed by chat_stop (the fake answers it with chat_done)

    bench = connect(hub, script)
    cid = hub.new()
    out: dict[str, Any] = {}

    def talk() -> None:
        out["events"] = hub.send(cid, "opowiedz długo")

    thread = threading.Thread(target=talk)
    thread.start()
    assert bench.started.wait(10)
    for _ in range(100):  # until the first delta is stored
        if hub.engine.busy(cid) and bench.chats:
            break
    import time

    time.sleep(0.3)
    assert hub.c.post(f"/api/chat/conversations/{cid}/stop").json() == {"stopped": True}
    thread.join(10)
    assert not thread.is_alive()
    events = out["events"]
    assert bench.stops == [bench.chats[0]["turn"]]
    msg = events[-1]["message"]
    assert events[-1]["t"] == "done" and msg["stopped"] is True and msg["text"] == "Zaczynam od "
    assert hub.engine.busy(cid) is False
    for t in bench.tasks:
        t.cancel()


def test_bench_error_disconnect_and_timeout_give_one_sentence_and_keep_cards(hub, monkeypatch):
    # chat_done ok=false: the bench's own sentence
    async def failing(b: Bench, msg: dict[str, Any]) -> None:
        await b.call(msg, "propose_action", TAKE)
        await b.done(msg, ok=False, error="Asystent na komputerze odpowiada na inne pytanie.")

    connect(hub, failing)
    cid = hub.new()
    events = hub.send(cid, "wziąłem PIR")
    err = events[-1]
    assert err["t"] == "error"
    assert err["message"]["kind"] == "notice" and err["message"]["code"] == "error"
    assert err["detail"] == err["message"]["text"]
    assert err["detail"] == ("Komputer z asystentem przestał odpowiadać (Asystent na komputerze odpowiada na inne "
                             "pytanie.). Spróbuj ponownie albo przełącz silnik na API (Ustawienia → Asystent).")
    assert len(err["message"]["proposals"]) == 1  # the card made before stays, like after Stop
    assert hub.engine.busy(cid) is False

    # the socket closes in the middle of a turn
    async def vanishing(b: Bench, msg: dict[str, Any]) -> None:
        await b.event(msg, "delta", text="Zaraz ")
        chat_bench.lost("b1")

    connect(hub, vanishing)
    events = hub.send(hub.new(), "hej")
    assert events[-1]["t"] == "error" and "połączenie ze stanowiskiem zerwane" in events[-1]["detail"]
    assert events[-1]["message"]["code"] == "error"
    assert chat_bench._BY_TOKEN == {} and chat_bench._BY_TURN == {}

    # no chat_done in time
    monkeypatch.setattr(chat_bench, "CHAT_TURN_MAX_S", 0.4)
    monkeypatch.setattr(chat_bench, "HALT_WAIT_S", 0.2)
    bench = connect(hub, _silent)
    events = hub.send(hub.new(), "halo")
    assert events[-1]["t"] == "error" and "Komputer z asystentem przestał odpowiadać (brak odpowiedzi przez" in events[-1]["detail"]
    assert bench.stops == [bench.chats[0]["turn"]]
    assert chat_bench._BY_TOKEN == {}


async def _silent(b: Bench, msg: dict[str, Any]) -> None:
    await asyncio.sleep(30)


def test_turn_key_expires(hub, monkeypatch):
    seen: dict[str, Any] = {}

    async def script(b: Bench, msg: dict[str, Any]) -> None:
        monkeypatch.setattr(chat_bench, "CHAT_TURN_MAX_S", -1)  # the key is older than its life
        seen["late"] = (await b.mcp(msg["token"], "tools/list")).status_code
        monkeypatch.setattr(chat_bench, "CHAT_TURN_MAX_S", 360)
        await b.done(msg, text="ok")

    connect(hub, script)
    hub.send(hub.new(), "hej")
    assert seen["late"] == 401


# --- dictation ------------------------------------------------------------------------------------


def test_transcribe_returns_the_text(hub):
    bench = connect(hub)
    audio = b"RIFF....WEBM"
    r = hub.c.post("/api/chat/transcribe", content=audio, headers={"Content-Type": "audio/webm;codecs=opus"})
    assert r.status_code == 200 and r.json() == {"text": "Dwa rezystory po sto om."}
    req = bench.reqs[0]
    assert (req["driver"], req["method"], req["path"], req["query"]) == ("stt", "POST", "transcribe", "lang=pl")
    assert req["headers"] == {"content-type": "audio/webm;codecs=opus"}
    assert base64.b64decode(req["body"]) == audio
    # works with the API engine too
    app_settings.save({**app_settings.load(), "assistant_engine": "api"})
    assert hub.c.post("/api/chat/transcribe", content=audio, headers={"Content-Type": "audio/ogg"}).status_code == 200


def test_transcribe_refusals(hub):
    audio = b"x" * 100
    ok = {"Content-Type": "audio/webm"}
    r = hub.c.post("/api/chat/transcribe", content=audio, headers=ok)  # nobody connected
    assert r.status_code == 503 and r.json()["detail"] == (
        "Rozpoznawanie mowy działa, gdy komputer przy stole jest włączony.")
    bench = connect(hub, stt={"ok": False, "error": "brak CUDA"})
    assert hub.c.post("/api/chat/transcribe", content=audio, headers=ok).status_code == 503
    bench.conn.hello["stt"] = {"ok": True}
    assert hub.c.post("/api/chat/transcribe", content=audio, headers={"Content-Type": "application/json"}).status_code == 415
    assert hub.c.post("/api/chat/transcribe", content=audio, headers={"Content-Type": "text/plain"}).status_code == 415
    big = hub.c.post("/api/chat/transcribe", content=b"\0" * (10 * 1024 * 1024 + 1), headers=ok)
    assert big.status_code == 413
    assert hub.c.post("/api/chat/transcribe", content=b"", headers=ok).status_code == 400
    assert bench.reqs == []
    bench.stt_reply = "model się nie załadował"
    r = hub.c.post("/api/chat/transcribe", content=audio, headers=ok)
    assert r.status_code == 502 and "model się nie załadował" in r.json()["detail"]
    bench.stt_reply = (500, b'{"error": "boom"}')
    assert hub.c.post("/api/chat/transcribe", content=audio, headers=ok).status_code == 502
    bench.stt_reply = (200, b"not json")
    assert hub.c.post("/api/chat/transcribe", content=audio, headers=ok).status_code == 502
    # the assistant's bench is preferred, another live bench with stt is the fallback
    other = Bench(hub.c.app)
    other.conn.bench_id = "b2"
    hub.c.app.state.benches.live["b2"] = other.conn
    bench.conn.hello["stt"] = {"ok": False}
    bench.stt_reply = None
    assert hub.c.post("/api/chat/transcribe", content=audio, headers=ok).status_code == 200
    assert len(other.reqs) == 1
