"""The chat role of the bench (hub2 chat, section 1 of czat-stanowisko-mowa-hub2.md).

The hub sends one chat turn

    {"t": "chat", "turn": 7, "model": "sonnet", "system": "...", "prompt": "...",
     "mcp_path": "/chat-mcp/", "token": "<key of this turn>", "max_turns": 12}

and gets back, while Claude Code runs on this PC:

    {"t": "chat_event", "turn": 7, "kind": "delta", "text": "..."}   text chunk (at most every 150 ms)
    {"t": "chat_event", "turn": 7, "kind": "tool", "name": "search_parts"}
    {"t": "chat_done", "turn": 7, "ok": true, "text": "...", "error": "", "seconds": 8}

`{"t": "chat_stop", "turn": 7}` kills the session; chat_done still follows with
whatever text there is. One turn at a time, independent of the job rounds.

`--max-turns` is NOT passed: it is not listed by `claude --help` (2.1.332 here,
2.1.325 on the bench PC), so the turn is bounded by CHAT_TIMEOUT_S instead.
The session has no built-in tools (`--tools ""`) and only the hub's chat tools.
"""

import asyncio
import json
import logging
import os
import pathlib
import tempfile
import time

from . import assistant

log = logging.getLogger("hobbylab-bench")

CHAT_TIMEOUT_S = 300
DELTA_EVERY_S = 0.15
CHAT_TOOLS = ["hub_lookup", "boxes", "show_photo", "search_parts", "part_details", "inventory_digest",
              "list_categories", "project_list", "project_details", "check_bom", "recent_changes",
              "unit_list", "workshop_tools", "module_def", "part_photos", "propose_action", "escalate"]
BUSY = "Asystent na komputerze odpowiada na inne pytanie."
PREFIX = "mcp__chat__"


def write_mcp_config(directory: pathlib.Path, cfg: dict, mcp_path: str, token: str) -> pathlib.Path:
    """The turn's MCP config (server `chat`), readable by the owner only: it holds the turn's key."""
    url = cfg["hub_url"].rstrip("/") + "/" + str(mcp_path).lstrip("/")
    body = {"mcpServers": {"chat": {"type": "http", "url": url,
                                    "headers": {"Authorization": f"Bearer {token}"}}}}
    path = directory / "mcp.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(body, indent=1))
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


class Chat:
    def __init__(self, cfg: dict, send, on_auth_failed=None) -> None:
        self.cfg = cfg
        self.send = send
        self.on_auth_failed = on_auth_failed
        self.task: asyncio.Task | None = None
        self.turn = None
        self.proc: asyncio.subprocess.Process | None = None
        self.stopped = False

    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self, msg: dict) -> None:
        if self.busy():
            asyncio.create_task(self._say({"t": "chat_done", "turn": msg.get("turn"), "ok": False, "text": "",
                                           "error": BUSY, "seconds": 0}))
            return
        self.turn = msg.get("turn")
        self.stopped = False
        self.task = asyncio.create_task(self.run(msg))

    def stop(self, msg: dict) -> None:
        if self.busy() and msg.get("turn") == self.turn:
            self.stopped = True
            self.kill()

    def kill(self) -> None:
        if self.proc is not None and self.proc.returncode is None:
            try:
                self.proc.kill()
            except ProcessLookupError:
                pass

    def shutdown(self) -> None:
        """The hub link dropped: nobody waits for this turn any more."""
        self.stopped = True
        self.kill()

    async def _say(self, msg: dict) -> None:
        try:
            await self.send(msg)
        except Exception as exc:  # noqa: BLE001 — the hub may have gone away
            log.warning("czat: wiadomość %s nie dotarła do huba: %s", msg.get("t"), exc)

    async def run(self, msg: dict) -> None:
        turn = msg.get("turn")
        started = time.monotonic()
        texts: list[str] = []
        ok, error = True, ""
        claude = assistant.find_claude()
        if not claude:
            state = await assistant.probe()
            await self._say({"t": "chat_done", "turn": turn, "ok": False, "text": "", "seconds": 0,
                             "error": state.get("error") or "Nie znaleziono Claude Code na komputerze."})
            return
        try:
            with tempfile.TemporaryDirectory(prefix="hobbylab-chat-") as cwd:
                mcp = write_mcp_config(pathlib.Path(cwd), self.cfg, msg.get("mcp_path") or "/chat-mcp/",
                                       str(msg.get("token") or ""))
                allowed = ",".join(PREFIX + t for t in CHAT_TOOLS)
                # The prompt goes in on stdin: a long history would pass Linux's 128 KB limit of one argument.
                args = [claude, "-p", "--system-prompt", str(msg.get("system") or ""),
                        "--mcp-config", str(mcp), "--strict-mcp-config", "--allowed-tools", allowed,
                        "--tools", "", "--output-format", "stream-json", "--verbose",
                        "--include-partial-messages"]
                if msg.get("model"):
                    args += ["--model", str(msg["model"])]
                ok, error = await self.session(args, cwd, turn, texts, str(msg.get("prompt") or ""))
        except Exception as exc:  # noqa: BLE001 — report instead of leaving the hub waiting
            log.exception("czat: tura %s", turn)
            ok, error = False, f"Błąd programu na komputerze: {exc}"
        finally:
            self.proc = None
        if self.stopped:
            ok, error = False, "Zatrzymano."
        seconds = int(time.monotonic() - started)
        await self._say({"t": "chat_done", "turn": turn, "ok": ok, "text": "\n\n".join(texts) if ok or texts else "",
                         "error": error, "seconds": seconds})

    async def session(self, args: list[str], cwd: str, turn, texts: list[str], prompt: str = "") -> tuple[bool, str]:
        """Run Claude Code, stream events to the hub; returns (ok, error sentence)."""
        try:
            self.proc = proc = await asyncio.create_subprocess_exec(
                *args, cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env={**os.environ, "PATH": assistant.search_path()},
                limit=16 * 1024 * 1024,
            )
        except OSError as exc:
            return False, f"Nie udało się uruchomić Claude Code: {exc}"
        try:
            proc.stdin.write(prompt.encode())
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            proc.stdin.close()
        errbuf: list[bytes] = []

        async def drain() -> None:
            while chunk := await proc.stderr.read(4096):
                errbuf.append(chunk)
                del errbuf[:-50]

        drainer = asyncio.create_task(drain())
        pending = ""       # text deltas not sent yet
        last_flush = 0.0
        result: dict | None = None
        junk: list[str] = []
        deadline = time.monotonic() + CHAT_TIMEOUT_S
        timed_out = False

        async def flush() -> None:
            nonlocal pending, last_flush
            if pending:
                text, pending = pending, ""
                await self._say({"t": "chat_event", "turn": turn, "kind": "delta", "text": text})
            last_flush = time.monotonic()

        try:
            while True:
                now = time.monotonic()
                if now >= deadline:
                    timed_out = True
                    break
                wait = deadline - now
                if pending:
                    wait = min(wait, max(0.0, last_flush + DELTA_EVERY_S - now))
                try:
                    raw = await asyncio.wait_for(proc.stdout.readline(), timeout=wait)
                except TimeoutError:
                    if pending and time.monotonic() < deadline:
                        await flush()
                        continue
                    timed_out = time.monotonic() >= deadline
                    break
                except ValueError:  # a line over the limit: skip what is buffered
                    continue
                if not raw:
                    break
                line = raw.decode(errors="replace").strip()
                try:
                    event = json.loads(line)
                except ValueError:
                    if line:
                        junk.append(line)
                    continue
                if not isinstance(event, dict):
                    continue
                kind = event.get("type")
                if kind == "stream_event":
                    delta = (event.get("event") or {}).get("delta") or {}
                    if (event.get("event") or {}).get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                        pending += delta.get("text") or ""
                        if time.monotonic() - last_flush >= DELTA_EVERY_S:
                            await flush()
                elif kind == "assistant":
                    blocks = (event.get("message") or {}).get("content") or []
                    if not isinstance(blocks, list):
                        continue
                    part = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
                    if part.strip():
                        texts.append(part.strip())
                    for b in blocks:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            await flush()
                            name = str(b.get("name") or "")
                            await self._say({"t": "chat_event", "turn": turn, "kind": "tool",
                                             "name": name.removeprefix(PREFIX)})
                elif kind == "result":
                    result = event
                    break
            await flush()
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=10)
            except TimeoutError:
                pass
            drainer.cancel()
        err = b"".join(errbuf).decode(errors="replace")
        seen = "\n".join([*junk, err, *texts, str((result or {}).get("result") or "")])
        if any(sign in seen for sign in assistant.AUTH_FAILED):
            if self.on_auth_failed is not None:
                try:
                    await self.on_auth_failed()
                except Exception:  # noqa: BLE001
                    log.exception("czat: zgłoszenie utraty logowania")
            return False, assistant.NOT_SIGNED_IN
        if self.stopped:
            return False, "Zatrzymano."
        if timed_out:
            return False, f"Asystent na komputerze nie odpowiedział w ciągu {CHAT_TIMEOUT_S} s i został przerwany."
        if result is None:
            code = proc.returncode
            if code not in (0, None) or not texts:
                tail = (err.strip() or "\n".join(junk)).splitlines()[-1:] or [""]
                return False, f"Claude Code zakończył się bez odpowiedzi (kod {code}). {tail[0][:300]}".strip()
            return True, ""
        if result.get("is_error"):
            return False, f"Claude Code zgłosił błąd: {str(result.get('result') or '')[:300]}".strip()
        if not texts and result.get("result"):
            texts.append(str(result["result"]).strip())
        return True, ""
