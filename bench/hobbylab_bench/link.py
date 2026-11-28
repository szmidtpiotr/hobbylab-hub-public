"""The bench's line to the hub: one WebSocket, kept open, reconnecting.

Messages (JSON text frames; binary frames carry answer bodies):
  bench → hub   hello {name, host, version, devices, drivers}
                devices {devices}        when something is plugged in / out
                drivers {drivers}        what runs, with errors
                res {id, status, headers} · binary [4-byte id + chunk] · end {id} · err {id, error}
                ping                      every 30 s (the hub's "seen")
  hub → bench   attach {drivers: {camera: {paths}, ictester: {paths}}}
                req {id, driver, method, path, query, headers, body(base64)}
                cancel {id}               the screen closed a stream
                run {run, kind, limit}    start a round of the assistant (ADR-031)
  bench → hub   assistant {assistant}     Claude Code found / lost on this PC
                run_state {run, state} · run_done {run, ok, summary, log}
                chat {turn, model, system, prompt, mcp_path, token, max_turns} · chat_stop {turn}   (chat.py)
  bench → hub   chat_event {turn, kind: delta|tool, text|name} · chat_done {turn, ok, text, error, seconds}
                stt {stt}                 the speech service on this PC changed (hello carries it too)

Camera photos go to the hub over plain HTTP with the bench key, not over the
socket (photosync.py, ADR-030 pt 5).
"""

import asyncio
import base64
import json
import logging
import socket
import struct
import time

import httpx
import websockets
import websockets.exceptions

from . import __version__, config, discover
from .assistant import NOT_SIGNED_IN, Assistant
from .chat import Chat
from .drivers import registry

log = logging.getLogger("hobbylab-bench")
# The hub answered the handshake with an HTTP error: old and new websockets name it differently.
REJECTED = tuple(
    getattr(websockets.exceptions, name)
    for name in ("InvalidStatus", "InvalidStatusCode")
    if hasattr(websockets.exceptions, name)
)
CHUNK = 64 * 1024


class Link:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.drivers: dict = {}
        self.tasks: dict[int, asyncio.Task] = {}
        self.ws = None
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5.0))
        self.seen_devices: list = []
        self.assistant = Assistant(cfg, self.send)
        self.chat = Chat(cfg, self.send, self.chat_auth_failed)
        self.stt_state: dict = {}
        self.connected = False
        self.last_error = ""
        self.commands: dict[int, asyncio.Future] = {}
        self.next_cmd = 1
        self.paired = asyncio.Event()
        self.photos = None  # PhotoSync, once the camera driver runs
        if cfg.get("token"):
            self.paired.set()

    async def command(self, op: str, **fields) -> dict:
        """Ask the hub (tray / window buttons): status, pause, run, datasheets, use_me."""
        if not self.connected:
            raise ConnectionError("brak połączenia z hubem")
        cid = self.next_cmd
        self.next_cmd += 1
        fut = asyncio.get_running_loop().create_future()
        self.commands[cid] = fut
        try:
            await self.send({"t": "cmd", "id": cid, "op": op, **fields})
            reply = await asyncio.wait_for(fut, timeout=30)
        finally:
            self.commands.pop(cid, None)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error") or "hub odmówił")
        return reply.get("data") or {}

    def repaired(self) -> None:
        """New hub or new key from the window: drop the old link, connect again."""
        self.assistant.cfg = self.cfg
        self.chat.cfg = self.cfg
        self.paired.set()
        if self.ws is not None:
            asyncio.ensure_future(self.ws.close())

    def url(self) -> str:
        base = self.cfg["hub_url"].rstrip("/")
        return base.replace("https://", "wss://", 1).replace("http://", "ws://", 1) + "/api/hub/bench/ws"

    async def send(self, msg: dict) -> None:
        await self.ws.send(json.dumps(msg))

    def drivers_state(self) -> dict:
        return {name: d.state() for name, d in self.drivers.items()}

    async def attach(self, plan: dict) -> None:
        kinds = registry()
        for name, spec in plan.items():
            paths = spec.get("paths") or []
            if name not in kinds:
                continue
            drv = self.drivers.get(name)
            if drv is None:
                drv = kinds[name]()
                self.drivers[name] = drv
                await asyncio.to_thread(drv.start, paths)
                log.info("driver %s: %s", name, "ok" if drv.ok else drv.error)
            else:
                await asyncio.to_thread(drv.update, paths)
        await self.send({"t": "drivers", "drivers": self.drivers_state()})

    async def chat_auth_failed(self) -> None:
        """A chat turn found Claude Code signed out: tell the hub like a failed round does."""
        self.assistant.state = {**self.assistant.state, "ok": False, "error": NOT_SIGNED_IN}
        await self.send({"t": "assistant", "assistant": self.assistant.state})

    def stt_url(self) -> str:
        return str(self.cfg.get("stt_url") or "http://127.0.0.1:8310").rstrip("/")

    async def stt_probe(self) -> dict:
        """GET /health of the local speech service (hobbylab-stt), 2 s at most."""
        try:
            resp = await self.http.get(self.stt_url() + "/health", timeout=2.0)
            data = resp.json()
            if resp.status_code != 200 or not data.get("ok"):
                return {"ok": False, "error": str(data.get("error") or f"HTTP {resp.status_code}")}
            return {"ok": True, "model": data.get("model"), "device": data.get("device"),
                    "loaded": bool(data.get("loaded"))}
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            return {"ok": False, "error": str(exc) or type(exc).__name__}

    async def stt_recheck(self) -> None:
        now = await self.stt_probe()
        if now != self.stt_state:
            self.stt_state = now
            await self.send({"t": "stt", "stt": now})

    async def serve(self, msg: dict) -> None:
        rid = int(msg["id"])
        if msg.get("driver") == "stt":  # not a device driver: the speech service on this PC
            base = self.stt_url()
        else:
            drv = self.drivers.get(msg.get("driver"))
            if drv is None or not drv.ok:
                await self.send({"t": "err", "id": rid, "error": f"sterownik {msg.get('driver')} nie działa" + (f": {drv.error}" if drv and drv.error else "")})
                return
            base = drv.base_url
        url = f"{base}/{msg.get('path', '').lstrip('/')}"
        if msg.get("query"):
            url += "?" + msg["query"]
        body = base64.b64decode(msg["body"]) if msg.get("body") else None
        try:
            req = self.http.build_request(msg.get("method", "GET"), url, headers=msg.get("headers") or {}, content=body)
            resp = await self.http.send(req, stream=True)
        except httpx.HTTPError as exc:
            await self.send({"t": "err", "id": rid, "error": str(exc) or type(exc).__name__})
            return
        try:
            headers = {k: v for k, v in resp.headers.items() if k.lower() in ("content-type", "content-disposition", "cache-control", "content-encoding")}
            await self.send({"t": "res", "id": rid, "status": resp.status_code, "headers": headers})
            async for chunk in resp.aiter_raw(CHUNK):
                await self.ws.send(struct.pack(">I", rid) + chunk)
            await self.send({"t": "end", "id": rid})
        finally:
            await resp.aclose()
            if msg.get("driver") == "camera" and msg.get("method", "GET") != "GET" and self.photos is not None:
                self.photos.poke()  # a photo taken / marked / trashed from the hub: copy it soon

    def start_request(self, msg: dict) -> None:
        rid = int(msg["id"])
        task = asyncio.create_task(self.serve(msg))
        self.tasks[rid] = task
        task.add_done_callback(lambda _t, r=rid: self.tasks.pop(r, None))

    async def heartbeat(self) -> None:
        beats = 0
        while True:
            await asyncio.sleep(30)
            await self.send({"t": "ping"})
            beats += 1
            if beats % 10 == 0:  # every 5 minutes: is Claude Code still there and signed in?
                await self.assistant.recheck()
                await self.stt_recheck()

    async def watch_devices(self) -> None:
        while True:
            await asyncio.sleep(10)
            now = discover.devices()
            if now != self.seen_devices:
                self.seen_devices = now
                await self.send({"t": "devices", "devices": now})

    async def photo_copy(self) -> None:
        """Copy the camera's photos to the hub while connected (copy only)."""
        from .photosync import PhotoSync

        while not (self.drivers.get("camera") and self.drivers["camera"].ok):
            await asyncio.sleep(5)
        if self.photos is None or self.photos.headers.get("Authorization") != f"Bearer {self.cfg.get('token')}":
            self.photos = PhotoSync(self.cfg["hub_url"], self.cfg["token"], self.drivers["camera"].home,
                                    config.DATA / "photosync.json")
        await self.photos.loop()

    async def session(self) -> None:
        headers = {"Authorization": f"Bearer {self.cfg['token']}"}
        # websockets ≥ 14 renamed the argument (a fresh install on Windows gets the new one)
        major = int(websockets.__version__.split(".")[0])
        auth = {"additional_headers" if major >= 14 else "extra_headers": headers}
        async with websockets.connect(self.url(), **auth, max_size=None, ping_interval=20) as ws:
            self.ws = ws
            self.seen_devices = discover.devices()
            self.stt_state = await self.stt_probe()
            await self.send({"t": "hello", "name": self.cfg.get("name") or config.default_name(), "host": socket.gethostname(),
                             "version": __version__, "devices": self.seen_devices, "drivers": sorted(registry()),
                             "assistant": await self.assistant.hello(), "chat": 1, "stt": self.stt_state})
            log.info("połączono z %s", self.cfg["hub_url"])
            self.connected, self.last_error = True, ""
            side = [asyncio.create_task(self.heartbeat()), asyncio.create_task(self.watch_devices()),
                    asyncio.create_task(self.photo_copy())]
            try:
                async for raw in ws:
                    msg = json.loads(raw)
                    kind = msg.get("t")
                    if kind == "attach":
                        await self.attach(msg.get("drivers") or {})
                    elif kind == "req":
                        self.start_request(msg)
                    elif kind == "run":
                        self.assistant.start(msg)
                    elif kind == "chat":
                        self.chat.start(msg)
                    elif kind == "chat_stop":
                        self.chat.stop(msg)
                    elif kind == "cmd_res":
                        fut = self.commands.get(int(msg.get("id") or 0))
                        if fut is not None and not fut.done():
                            fut.set_result(msg)
                    elif kind == "cancel":
                        task = self.tasks.get(int(msg.get("id", 0)))
                        if task:
                            task.cancel()
            finally:
                self.connected = False
                self.chat.shutdown()
                for fut in self.commands.values():
                    if not fut.done():
                        fut.set_result({"ok": False, "error": "połączenie z hubem przerwane"})
                for t in side + list(self.tasks.values()):
                    t.cancel()

    async def run_forever(self) -> None:
        delay = 2
        while True:
            await self.paired.wait()  # unpaired: the window asks for a code first
            began = time.monotonic()
            try:
                await self.session()
                delay = 2
            except REJECTED as exc:
                log.warning("hub odrzucił połączenie: %s", exc)
                self.last_error = f"hub odrzucił połączenie: {exc}"
                delay = 30
            except (OSError, websockets.exceptions.WebSocketException) as exc:
                if getattr(exc, "code", None) == 4001:
                    log.error("hub nie zna klucza tego stanowiska — sparuj je ponownie (hobbylab-bench pair)")
                    self.last_error = "unpaired"
                    delay = 60
                else:
                    log.warning("brak połączenia z hubem: %s", exc)
                    self.last_error = str(exc) or type(exc).__name__
                    # A hub restart closes a long-lived link: come back quickly,
                    # back off only when connecting itself keeps failing.
                    if time.monotonic() - began > 60:
                        delay = 2
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
