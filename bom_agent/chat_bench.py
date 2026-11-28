"""The chat through the bench PC: one turn = one `claude -p` run on the owner's subscription
(stage 9, P9.1, ADR-050, docs/czat-stanowisko-mowa-hub2.md §1).

The hub does NOT run the tool loop here; the program at the bench does. What stays on the hub:

* the turn key (`secrets.token_urlsafe(32)`, in memory, one turn, at most `CHAT_TURN_MAX_S`) that
  opens `/chat-mcp/` — a separate MCP address with only the chat's tools (the same read functions as
  the API chat, `propose_action` through `chat_actions.propose`, `escalate`);
* the cards: they are made and executed by the hub with the same code as in the API chat;
* the hand-up to a stronger model and the fast-tier guard (the model's judgement is not trusted);
* the events for the window — the very same dicts as the API path (`delta`, `tool`, `proposal`,
  `escalate`), so the window has no second path.

Messages on the bench socket (hub → bench `chat`, `chat_stop`; bench → hub `chat_event`,
`chat_done`) are in the design document §1.3. `attempt()` is one model run (one tier); the hand-up
loop is in `ChatEngine.run`, shared with the API path.
"""

from __future__ import annotations

import asyncio
import inspect
import secrets
import time
import typing
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from . import __version__

CHAT_TURN_MAX_S = 360  # one turn's key lives this long; no `chat_done` by then = the bench is lost
HALT_WAIT_S = 5.0  # after `chat_stop`: how long to wait for the bench to confirm (it kills a process)
MCP_PATH = "/chat-mcp/"
TURN_HEADER = "x-hub-chat-turn"  # set by the door, never trusted from the client
MCP_PREFIX = "mcp__chat__"
HANDED = "Handed up to a stronger model. Stop now and write nothing more."
ESCALATE_REFUSED = ("Escalation is not available now (only once per question, only to a stronger "
                    "model). Answer the question yourself now.")
UNAUTHORIZED = "Klucz tury czatu jest nieprawidłowy albo wygasł"

# Appended to `chat.system_text()` (document §1.5).
HOW_YOU_RUN = """How you run here
- You run as Claude Code on the owner's computer. Your only tools are the hub's tools listed
  for this chat (prefix mcp__chat__). You have no files, no shell and no web here.
- Write your answer as plain text in your final message; the hub shows it in the chat."""

PROMPT_LEAD = "The conversation so far, oldest first. Answer the last Person message.\n\n"


class BenchFailed(Exception):
    """The turn cannot be finished through the bench; `ChatEngine.run` turns it into a notice."""

    def __init__(self, pl: str, en: str = "") -> None:
        super().__init__(pl)
        self.pl, self.en = pl, en or pl

    def text(self, lang: str) -> str:
        reason = self.en if lang == "en" else self.pl
        if lang == "en":
            return (f"The computer with the assistant stopped answering ({reason}). Try again or switch "
                    "the engine to the API (Settings → Assistant).")
        return (f"Komputer z asystentem przestał odpowiadać ({reason}). Spróbuj ponownie albo przełącz "
                "silnik na API (Ustawienia → Asystent).")


# --- the turn registry -------------------------------------------------------------------


@dataclass
class BenchTurn:
    """One run on one tier: its key, what it is bound to and the queue everything arrives on.

    Queue items: ("bench", message) from the bench socket, ("ui", event) from a tool of
    `/chat-mcp/` (a card), ("handup", None), ("stop", None), ("gone", None)."""

    engine: Any
    run: Any  # chat._Run
    bench_id: str
    escalated: bool  # this run already is the result of a hand-up
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    turn_id: str = field(default_factory=lambda: secrets.token_hex(6))
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    started: float = field(default_factory=time.monotonic)
    handup: tuple[str, str] | None = None
    over: bool = False  # the bench confirmed the end (done or stopped)

    @property
    def cid(self) -> int:
        return self.run.cid

    @property
    def mid(self) -> int:
        return self.run.mid

    @property
    def user(self) -> dict[str, Any]:
        return self.run.user

    @property
    def lang(self) -> str:
        return self.run.lang

    @property
    def tier(self) -> str:
        return self.run.tier

    def expired(self) -> bool:
        return time.monotonic() - self.started > CHAT_TURN_MAX_S


_BY_TOKEN: dict[str, BenchTurn] = {}
_BY_TURN: dict[str, BenchTurn] = {}


def register(turn: BenchTurn) -> None:
    _BY_TOKEN[turn.token] = turn
    _BY_TURN[turn.turn_id] = turn


def unregister(turn: BenchTurn) -> None:
    _BY_TOKEN.pop(turn.token, None)
    _BY_TURN.pop(turn.turn_id, None)


def lookup(token: str) -> BenchTurn | None:
    """The live turn of a key, None for an unknown, finished or expired one."""
    turn = _BY_TOKEN.get(token or "")
    if turn is None:
        return None
    return None if turn.expired() else turn  # the turn's own run removes it when it ends


async def on_message(bench_id: str, msg: dict[str, Any]) -> None:
    """`chat_event` / `chat_done` from a bench (set as `Connection.on_chat`)."""
    turn = _BY_TURN.get(str(msg.get("turn")))
    if turn is not None and turn.bench_id == bench_id:
        turn.queue.put_nowait(("bench", msg))


def lost(bench_id: str) -> None:
    """The bench's socket closed: its turns will never get a `chat_done`."""
    for turn in list(_BY_TURN.values()):
        if turn.bench_id == bench_id:
            turn.queue.put_nowait(("gone", None))


# --- the run on the hub side ---------------------------------------------------------------


def flatten(messages: list[dict[str, Any]]) -> str:
    """The history (`ChatEngine.history`) as one text: `### Person:` / `### Assistant:` blocks."""
    blocks = [f"### {'Person' if m['role'] == 'user' else 'Assistant'}:\n{m['content']}" for m in messages]
    return PROMPT_LEAD + "\n\n".join(blocks)


def system_for_bench() -> str:
    from . import chat

    return chat.system_text() + "\n\n" + HOW_YOU_RUN


async def _halt(conn: Any, turn: BenchTurn) -> None:
    """`chat_stop`, then wait (briefly) for the bench to say the process is gone — so that the next
    turn does not find the bench busy."""
    try:
        await conn.send({"t": "chat_stop", "turn": turn.turn_id})
    except Exception:  # noqa: BLE001 — the socket may be gone already
        return
    try:
        async with asyncio.timeout(HALT_WAIT_S):
            while True:
                kind, payload = await turn.queue.get()
                if kind == "gone" or (kind == "bench" and payload.get("t") == "chat_done"):
                    break
    except TimeoutError:
        pass
    turn.over = True


async def attempt(engine: Any, run: Any, handover: str = "") -> typing.AsyncIterator[dict[str, Any]]:
    """One model run on `run.tier` through the bench: yields the window's events. Ends with an
    answer (`run.text`), a hand-up (`run.restart_to`), a stop (`run.stopped`) or raises `BenchFailed`."""
    from . import chat

    conn = engine.bench_conn()
    if conn is None:
        raise BenchFailed("komputer przy stole jest wyłączony", "the bench computer is off")
    run.text = ""
    if run.tier not in run.tiers:
        run.tiers.append(run.tier)
    turn = BenchTurn(engine=engine, run=run, bench_id=conn.bench_id, escalated=run.escalated is not None)
    register(turn)
    run.turn.wake = lambda: turn.queue.put_nowait(("stop", None))
    try:
        if run.turn.stop:
            run.stopped = True
            return
        prompt = flatten(engine.history(run.cid, run.user, handover))
        try:
            await conn.send({
                "t": "chat", "turn": turn.turn_id, "model": run.models[run.tier], "system": system_for_bench(),
                "prompt": prompt, "mcp_path": MCP_PATH, "token": turn.token, "max_turns": chat.MAX_CALLS,
            })
        except Exception as exc:  # noqa: BLE001 — the socket closed just now
            raise BenchFailed("połączenie ze stanowiskiem zerwane", "the connection to the bench dropped") from exc
        while True:
            left = CHAT_TURN_MAX_S - (time.monotonic() - turn.started)
            try:
                if left <= 0:
                    raise TimeoutError
                kind, payload = await asyncio.wait_for(turn.queue.get(), left)
            except TimeoutError:
                await _halt(conn, turn)
                raise BenchFailed(f"brak odpowiedzi przez {CHAT_TURN_MAX_S} s",
                                  f"no answer for {CHAT_TURN_MAX_S} s") from None
            if kind == "ui":
                yield payload
            elif kind == "stop":
                run.stopped = True
                await _halt(conn, turn)
                return
            elif kind == "handup":
                run.restart_to, run.restart_reason = turn.handup  # type: ignore[misc]
                await _halt(conn, turn)
                return
            elif kind == "gone":
                turn.over = True
                raise BenchFailed("połączenie ze stanowiskiem zerwane", "the connection to the bench dropped")
            elif kind == "bench":
                if payload.get("t") == "chat_event":
                    what = payload.get("kind")
                    if what == "delta" and payload.get("text"):
                        text = str(payload["text"])
                        run.text += text
                        yield {"t": "delta", "text": text}
                    elif what == "tool":
                        name = str(payload.get("name") or "").removeprefix(MCP_PREFIX)
                        if name and name != "escalate":
                            run.tools.append(name)
                            yield {"t": "tool", "name": name}
                elif payload.get("t") == "chat_done":
                    turn.over = True
                    if not payload.get("ok"):
                        why = chat.clean(payload.get("error") or "", 200) or "nieznany błąd"
                        raise BenchFailed(why)
                    final = str(payload.get("text") or "")
                    if final.strip():
                        run.text = final
                    return
    finally:
        run.turn.wake = None
        if not turn.over:  # the person went away (or an error): do not leave the process running
            try:
                await conn.send({"t": "chat_stop", "turn": turn.turn_id})
            except Exception:  # noqa: BLE001 — best effort
                pass
        unregister(turn)


# --- the tools of /chat-mcp/ ---------------------------------------------------------------


def _turn_of(ctx: Context) -> BenchTurn | None:
    """The LIVE turn that made this very request, from the header the door set."""
    headers = ctx.headers
    raw = headers.get(TURN_HEADER) if headers is not None else None
    return lookup(str(raw)) if raw else None


def guard(turn: BenchTurn, name: str, args: dict[str, Any]) -> bool:
    """The fast tier's hand-up rules (same as `ChatEngine._handup`). True = handed up: the call
    must not run, the turn is cut short by the hub."""
    from . import chat_actions

    if turn.handup is not None:
        return True  # one hand-up per question; whatever else the model calls meanwhile does nothing
    if turn.tier != "fast" or turn.escalated:
        return False
    target: tuple[str, str] | None = None
    if name in ("part_photos", "show_photo"):  # the fast tier never gets images
        target = ("careful", "photo")
    elif name == "propose_action":
        kind = chat_actions.kind_of(args.get("kind"))
        if kind is not None and kind.needs_careful:
            target = ("careful", kind.handup_reason)
    if target is None:
        return False
    turn.handup = target
    turn.queue.put_nowait(("handup", None))
    return True


def cap(out: Any) -> Any:
    """Text of one tool result cut like `chat.cap_blocks` (12000 characters, a visible mark);
    images pass untouched."""
    from . import chat

    left = chat.TOOL_RESULT_MAX
    items = out if isinstance(out, list) else [out]
    done: list[Any] = []
    for item in items:
        if not isinstance(item, str):
            done.append(item)
        elif left <= 0:
            continue
        elif len(item) > left:
            done.append(item[:left] + chat.CUT_MARK)
            left = 0
        else:
            done.append(item)
            left -= len(item)
    return done if isinstance(out, list) else (done[0] if done else "")


def _tool(name: str, description: str, params: list[inspect.Parameter], impl: Any) -> Any:
    """A function MCPServer can register: `params` (+ `ctx`), the docstring as description. All
    calls go through `impl(turn, kwargs)` with the turn already looked up."""

    async def fn(**kwargs: Any) -> Any:
        ctx = kwargs.pop("ctx")
        turn = _turn_of(ctx)
        if turn is None:
            return "ERROR: " + UNAUTHORIZED + "."
        return await impl(turn, {k: v for k, v in kwargs.items() if v is not None})

    full = [*params, inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, annotation=Context)]
    fn.__signature__ = inspect.Signature(full)  # type: ignore[attr-defined]
    fn.__annotations__ = {p.name: p.annotation for p in full}
    fn.__name__ = name
    fn.__doc__ = description
    return fn


def _from_schema(schema: dict[str, Any]) -> list[inspect.Parameter]:
    """Parameters of a tool defined by an API-style JSON schema. Typed as `Any` (the hub's own code
    checks the values and answers the model with a sentence); the real schema is put on the tool."""
    required = set(schema.get("required") or [])
    out = []
    for pname, spec in schema["properties"].items():
        note = Annotated[Any, Field(description=str(spec.get("description") or ""))]
        out.append(inspect.Parameter(pname, inspect.Parameter.KEYWORD_ONLY, annotation=note,
                                     default=inspect.Parameter.empty if pname in required else None))
    return out


def _from_function(fn: Any) -> list[inspect.Parameter]:
    """Parameters of one of the hub's read tools (resolved annotations, so the schema is the same)."""
    hints = typing.get_type_hints(fn, include_extras=True)
    return [p.replace(annotation=hints.get(p.name, p.annotation), kind=inspect.Parameter.KEYWORD_ONLY)
            for p in inspect.signature(fn).parameters.values()]


def _read_impl(name: str, fn: Any) -> Any:
    async def run(turn: BenchTurn, args: dict[str, Any]) -> Any:
        if guard(turn, name, args):
            return HANDED
        try:
            out = fn(**args)
            if inspect.isawaitable(out):
                out = await out
        except Exception as exc:  # noqa: BLE001 — the model reads the error and decides
            from .chat_actions import clean

            return f"ERROR: {clean(exc, 500)}"
        return cap(out)

    return run


def _chat_read_impl(name: str) -> Any:
    async def run(turn: BenchTurn, args: dict[str, Any]) -> Any:
        from . import chat_read
        from .chat_actions import clean

        if guard(turn, name, args):
            return HANDED
        try:
            out = await chat_read.call(name, turn.engine.read_deps(), args)
        except Exception as exc:  # noqa: BLE001 — the model reads the error and decides
            return f"ERROR: {clean(exc, 500)}"
        return cap(out)

    return run


async def _propose(turn: BenchTurn, args: dict[str, Any]) -> Any:
    if guard(turn, "propose_action", args):
        return HANDED
    # The very code of the API chat: the same card, the same sentence back, the same event.
    content, _is_error, events = await turn.engine._tool(turn.run, SimpleNamespace(name="propose_action", input=args), {})
    for event in events:
        turn.queue.put_nowait(("ui", event))
    return content if isinstance(content, str) else "\n".join(b.get("text", "") for b in content)


async def _escalate(turn: BenchTurn, args: dict[str, Any]) -> Any:
    from . import chat
    from .chat_actions import clean

    if turn.handup is not None:
        return HANDED
    target = str(args.get("tier") or "")
    if not turn.escalated and target in chat.TIERS and chat.rank(target) > chat.rank(turn.tier):
        turn.handup = (target, clean(args.get("reason") or "", 200))
        turn.queue.put_nowait(("handup", None))
        return HANDED
    return ESCALATE_REFUSED


def build_server() -> MCPServer:
    """Only the chat's tools. Read tools are the hub's own functions (wrapped to see the turn);
    `/mcp/`, `/agent-mcp/` and the bench keys have nothing to do with this server."""
    from . import chat, chat_actions, chat_read

    server = MCPServer(name="hobbylab-hub-chat", version=__version__)
    tools: list[tuple[Any, dict[str, Any]]] = []
    defs, funcs = chat.read_tools()
    for d in defs:
        fn = funcs[d["name"]]
        tools.append((_tool(d["name"], d["description"], _from_function(fn), _read_impl(d["name"], fn)), d))
    for d in chat_read.tool_defs():
        tools.append((_tool(d["name"], d["description"], _from_schema(d["input_schema"]),
                            _chat_read_impl(d["name"])), d))
    for d, impl in ((chat.ESCALATE_TOOL, _escalate), (chat_actions.propose_tool(), _propose)):
        tools.append((_tool(d["name"], d["description"], _from_schema(d["input_schema"]), impl), d))
    for fn, d in tools:
        tool = server._tool_manager.add_tool(fn, structured_output=False)
        tool.parameters = d["input_schema"]  # the schema the API chat gives its model, as it is
    return server


def _reply(status: int, text: str) -> Any:
    async def send_it(send: Any) -> None:
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
        await send({"type": "http.response.body", "body": text.encode()})

    return send_it


def mount(app: Any, settings: Any) -> None:  # noqa: ARG001 — same shape as agent_mcp.mount
    """Mount `/chat-mcp` and register its session manager for the app's lifespan."""
    from mcp.server.transport_security import TransportSecuritySettings

    server = build_server()
    asgi = server.streamable_http_app(
        streamable_http_path="/", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    app.state.chat_mcp_managers = [server.session_manager]

    async def door(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await send({"type": "websocket.close"} if scope["type"] == "websocket"
                        else {"type": "http.response.start", "status": 404, "headers": []})
            return
        raw_headers = list(scope.get("headers") or [])
        auth = dict(raw_headers).get(b"authorization", b"").decode(errors="replace")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not token or lookup(token) is None:
            await _reply(401, UNAUTHORIZED)(send)
            return
        clean = [(k, v) for k, v in raw_headers if k.lower() not in (b"authorization", TURN_HEADER.encode())]
        clean.append((TURN_HEADER.encode(), token.encode()))
        await asgi({**scope, "headers": clean}, receive, send)

    app.mount("/chat-mcp", door)
