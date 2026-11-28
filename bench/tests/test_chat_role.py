"""Chat role: a fake `claude` executable prints stream-json lines; the scenario comes from the prompt."""

import asyncio
import json
import os
import stat
import sys

import pytest

from hobbylab_bench import chat as chat_mod
from hobbylab_bench import assistant

FAKE = r'''#!{py}
import json, os, stat, sys, time
a = sys.argv[1:]
prompt = sys.stdin.read().strip()
mcp = a[a.index("--mcp-config") + 1]
def out(o):
    print(json.dumps(o), flush=True)
def delta(t):
    out({{"type": "stream_event", "event": {{"type": "content_block_delta", "delta": {{"type": "text_delta", "text": t}}}}}})
def msg(blocks):
    out({{"type": "assistant", "message": {{"content": blocks}}}})
if prompt == "normal":
    mode = oct(stat.S_IMODE(os.stat(mcp).st_mode))
    cfg = json.load(open(mcp))
    open(os.environ["FAKE_LOG"], "w").write(json.dumps({{"argv": a, "mode": mode, "cfg": cfg, "cwd": os.getcwd(), "mcp": mcp}}))
    for t in ("Czesc", " ", "swiecie"):
        delta(t)
    msg([{{"type": "tool_use", "name": "mcp__chat__search_parts"}}])
    delta("Drugi")
    msg([{{"type": "text", "text": "Pierwszy"}}])
    msg([{{"type": "text", "text": "Drugi"}}])
    out({{"type": "result", "is_error": False, "result": "Drugi"}})
elif prompt == "slow":
    delta("partial")
    msg([{{"type": "text", "text": "partial"}}])
    time.sleep(60)
elif prompt == "auth":
    out({{"type": "result", "is_error": True, "result": "Please run /login"}})
elif prompt == "error":
    out({{"type": "result", "is_error": True, "result": "boom"}})
'''


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = tmp_path / "claude"
    fake.write_text(FAKE.format(py=sys.executable))
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("HOBBYLAB_CLAUDE", str(fake))
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "log.json"))
    sent = []

    async def send(m):
        sent.append(m)

    return sent, send, tmp_path


def msg(prompt, turn=1):
    return {"t": "chat", "turn": turn, "model": "sonnet", "system": "SYS", "prompt": prompt,
            "mcp_path": "/chat-mcp/", "token": "TURNKEY", "max_turns": 8}


async def finish(c):
    await asyncio.wait_for(c.task, 20)


def done(sent):
    return [m for m in sent if m["t"] == "chat_done"]


def test_normal_turn(env):
    sent, send, tmp = env
    auth = []

    async def go():
        c = chat_mod.Chat({"hub_url": "https://hub.example/"}, send)
        c.start(msg("normal"))
        await finish(c)

    asyncio.run(go())
    events = [m for m in sent if m["t"] == "chat_event"]
    deltas = [m for m in events if m["kind"] == "delta"]
    assert "".join(d["text"] for d in deltas) == "Czesc swiecieDrugi"
    assert [m for m in events if m["kind"] == "tool"] == [{"t": "chat_event", "turn": 1, "kind": "tool", "name": "search_parts"}]
    d = done(sent)
    assert len(d) == 1 and d[0]["ok"] is True and d[0]["text"] == "Pierwszy\n\nDrugi" and d[0]["turn"] == 1
    info = json.loads((tmp / "log.json").read_text())
    assert info["mode"] == "0o600"
    assert info["cfg"]["mcpServers"]["chat"] == {"type": "http", "url": "https://hub.example/chat-mcp/",
                                                 "headers": {"Authorization": "Bearer TURNKEY"}}
    argv = info["argv"]
    assert argv[argv.index("--system-prompt") + 1] == "SYS" and argv[argv.index("--model") + 1] == "sonnet"
    assert argv[argv.index("--tools") + 1] == "" and "--strict-mcp-config" in argv and "--max-turns" not in argv
    allowed = argv[argv.index("--allowed-tools") + 1].split(",")
    assert "mcp__chat__escalate" in allowed and len(allowed) == len(chat_mod.CHAT_TOOLS)
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert not os.path.exists(info["cwd"]) and not os.path.exists(info["mcp"])


def test_busy(env):
    sent, send, _ = env

    async def go():
        c = chat_mod.Chat({"hub_url": "http://h"}, send)
        c.start(msg("slow", 1))
        await asyncio.sleep(0.5)
        c.start(msg("normal", 2))
        await asyncio.sleep(0.2)
        c.stop({"turn": 1})
        await finish(c)

    asyncio.run(go())
    busy = [m for m in done(sent) if m["turn"] == 2]
    assert busy and busy[0]["ok"] is False and busy[0]["error"] == chat_mod.BUSY


def test_stop_keeps_text(env):
    sent, send, _ = env

    async def go():
        c = chat_mod.Chat({"hub_url": "http://h"}, send)
        c.start(msg("slow"))
        await asyncio.sleep(1.0)
        c.stop({"turn": 99})  # other turn: ignored
        assert c.busy()
        c.stop({"turn": 1})
        await finish(c)

    asyncio.run(go())
    d = done(sent)
    assert len(d) == 1 and d[0]["ok"] is False and d[0]["text"] == "partial" and d[0]["error"] == "Zatrzymano."
    assert any(m.get("kind") == "delta" and m["text"] == "partial" for m in sent)


def test_timeout(env, monkeypatch):
    sent, send, _ = env
    monkeypatch.setattr(chat_mod, "CHAT_TIMEOUT_S", 1)

    async def go():
        c = chat_mod.Chat({"hub_url": "http://h"}, send)
        c.start(msg("slow"))
        await finish(c)

    asyncio.run(go())
    d = done(sent)[0]
    assert d["ok"] is False and "1 s" in d["error"] and d["text"] == "partial"


def test_auth_failure(env):
    sent, send, _ = env
    called = []

    async def on_auth():
        called.append(1)

    async def go():
        c = chat_mod.Chat({"hub_url": "http://h"}, send, on_auth)
        c.start(msg("auth"))
        await finish(c)

    asyncio.run(go())
    d = done(sent)[0]
    assert d["ok"] is False and d["error"] == assistant.NOT_SIGNED_IN and called == [1]


def test_error_result(env):
    sent, send, _ = env

    async def go():
        c = chat_mod.Chat({"hub_url": "http://h"}, send)
        c.start(msg("error"))
        await finish(c)

    asyncio.run(go())
    d = done(sent)[0]
    assert d["ok"] is False and "boom" in d["error"]


def test_no_claude(env, monkeypatch):
    sent, send, tmp = env
    monkeypatch.setenv("HOBBYLAB_CLAUDE", str(tmp / "missing"))
    monkeypatch.setattr(assistant, "find_claude", lambda: None)

    async def go():
        c = chat_mod.Chat({"hub_url": "http://h"}, send)
        c.start(msg("normal"))
        await finish(c)

    asyncio.run(go())
    assert done(sent)[0]["ok"] is False
