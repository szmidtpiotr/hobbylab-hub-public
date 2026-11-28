"""Benches: the program at the bench PC that connects to the hub (ADR-030).

A bench ("Stanowisko", program `hobbylab-bench`) keeps one WebSocket open to
the hub (`/api/hub/bench/ws`). The hub never calls the PC — no open port there,
and it works through HTTPS from outside. Over that socket:

* the bench says hello: its name, version, the devices it sees (cameras,
  serial ports) and the drivers it has;
* the hub tells it which drivers to run on which devices (what the person
  chose in the hub: "this Insta360 is the camera, this Arduino the IC tester");
* the hub's screens call a driver's API through the hub (`relay`): a request
  goes down as JSON, the answer comes back as a head + binary chunks, so a
  camera stream or an event feed flows until the screen closes it.

Pairing: the hub shows a one-time code (10 minutes); the bench trades it for
its own key, which the hub keeps only as a SHA-256. Unpairing forgets the key.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import secrets
import struct
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from . import app_settings

CODE_TTL_S = 600
# How long the hub waits for the head of an answer. A tester identifying an
# unknown chip answers only when it is done — with the size unknown that can
# take minutes; a dead bench is noticed sooner (the socket closes, fail_all).
ANSWER_TIMEOUT_S = 600
# Which driver serves which hub module (the hub's screens are per module).
DRIVER_OF_MODULE = {"camera": "camera", "tester": "ictester", "printer": "printer", "battery": "battery"}
MODULE_OF_DRIVER = {v: k for k, v in DRIVER_OF_MODULE.items()}


class BenchUnavailable(RuntimeError):
    """No bench connected for this module, or the bench did not answer."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --- registry (in the app's settings file) -----------------------------------------


def benches() -> dict[str, dict[str, Any]]:
    return dict(app_settings.load().get("benches") or {})


def assignments() -> dict[str, dict[str, Any]]:
    """Module key → `{"bench": id, "paths": [...]}` — what the person chose."""
    return dict(app_settings.load().get("bench_devices") or {})


def assign(module: str, bench_id: str, paths: list[str]) -> dict[str, Any]:
    if module not in DRIVER_OF_MODULE:
        raise ValueError(f"Nieznany moduł {module!r}")
    if bench_id not in benches():
        raise ValueError("Nie ma takiego stanowiska")
    data = app_settings.load()
    devices = data.setdefault("bench_devices", {})
    if paths:
        devices[module] = {"bench": bench_id, "paths": list(dict.fromkeys(paths))}
    else:
        devices.pop(module, None)
    app_settings.save(data)
    return devices.get(module, {})


def forget(bench_id: str) -> None:
    data = app_settings.load()
    (data.get("benches") or {}).pop(bench_id, None)
    for module, dev in list((data.get("bench_devices") or {}).items()):
        if dev.get("bench") == bench_id:
            data["bench_devices"].pop(module)
    app_settings.save(data)


class Pairing:
    """One-time codes shown in the hub; kept in memory (a restart drops them)."""

    def __init__(self) -> None:
        self.codes: dict[str, float] = {}

    def new_code(self) -> dict[str, Any]:
        self.codes = {c: t for c, t in self.codes.items() if t > time.time()}
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
        self.codes[code] = time.time() + CODE_TTL_S
        return {"code": code, "expires_in": CODE_TTL_S}

    def redeem(self, code: str, name: str) -> dict[str, str]:
        code = (code or "").strip().upper().replace("-", "")
        expires = self.codes.pop(code, 0)
        if expires < time.time():
            raise ValueError("Kod nieważny albo przeterminowany — wygeneruj nowy w hubie")
        bench_id = secrets.token_hex(4)
        token = secrets.token_urlsafe(32)
        data = app_settings.load()
        data.setdefault("benches", {})[bench_id] = {
            "name": (name or "Stanowisko")[:60],
            "token_sha256": _hash(token),
            "paired_at": _now(),
            "last_seen": "",
            "version": "",
            "devices_seen": [],
        }
        app_settings.save(data)
        return {"bench_id": bench_id, "token": token}


def bench_for_token(token: str) -> str | None:
    digest = _hash(token or "")
    for bench_id, info in benches().items():
        if secrets.compare_digest(info.get("token_sha256", ""), digest):
            return bench_id
    return None


def _remember(bench_id: str, **fields: Any) -> None:
    data = app_settings.load()
    info = (data.get("benches") or {}).get(bench_id)
    if info is None:
        return
    info.update(fields)
    app_settings.save(data)


# --- the live connection -----------------------------------------------------------


class Connection:
    """One connected bench. `ws` is a Starlette WebSocket."""

    def __init__(self, bench_id: str, ws: Any) -> None:
        self.bench_id = bench_id
        self.ws = ws
        self.hello: dict[str, Any] = {}
        self.drivers: dict[str, dict[str, Any]] = {}  # driver -> {"ok", "error"}
        self.pending: dict[int, asyncio.Queue] = {}
        self.next_id = 1
        self.send_lock = asyncio.Lock()
        # Runs of the assistant report back here (ADR-031); set by the app.
        self.on_run: Any = None
        self.on_cmd: Any = None
        # Chat turns on the subscription report back here (stage 9, ADR-050).
        self.on_chat: Any = None

    async def send(self, message: dict[str, Any]) -> None:
        async with self.send_lock:
            await self.ws.send_text(json.dumps(message))

    async def attach(self) -> None:
        """Tell the bench which drivers to run on which devices."""
        plan: dict[str, dict[str, Any]] = {}
        for module, dev in assignments().items():
            if dev.get("bench") == self.bench_id:
                plan[DRIVER_OF_MODULE[module]] = {"paths": dev.get("paths") or []}
        await self.send({"t": "attach", "drivers": plan})

    async def handle(self, raw: str | bytes) -> None:
        if isinstance(raw, bytes):
            (rid,) = struct.unpack(">I", raw[:4])
            queue = self.pending.get(rid)
            if queue is not None:
                await queue.put(("chunk", raw[4:]))
            return
        msg = json.loads(raw)
        kind = msg.get("t")
        if kind == "hello":
            self.hello = msg
            _remember(
                self.bench_id,
                last_seen=_now(),
                version=str(msg.get("version") or "")[:40],
                host=str(msg.get("host") or "")[:80],
                devices_seen=msg.get("devices") or [],
                drivers_available=msg.get("drivers") or [],
                assistant=msg.get("assistant") or {},
            )
            await self.attach()
        elif kind == "devices":
            self.hello["devices"] = msg.get("devices") or []
            _remember(self.bench_id, devices_seen=self.hello["devices"], last_seen=_now())
        elif kind == "drivers":
            self.drivers = msg.get("drivers") or {}
        elif kind == "ping":
            _remember(self.bench_id, last_seen=_now())
            await self.send({"t": "pong"})
        elif kind == "assistant":  # Claude Code found / lost on the PC (ADR-031)
            self.hello["assistant"] = msg.get("assistant") or {}
            _remember(self.bench_id, assistant=self.hello["assistant"])
        elif kind == "stt":  # speech recognition came up / went down on the PC (ADR-051)
            self.hello["stt"] = msg.get("stt") or {}
        elif kind in ("run_state", "run_done"):
            if self.on_run is not None:
                await self.on_run(self.bench_id, msg)
        elif kind in ("chat_event", "chat_done"):
            if self.on_chat is not None:
                await self.on_chat(self.bench_id, msg)
        elif kind == "cmd":  # the program's tray / window asks the hub (ADR-031)
            reply: dict[str, Any] = {"t": "cmd_res", "id": msg.get("id")}
            try:
                if self.on_cmd is None:
                    raise ValueError("hub nie obsługuje poleceń stanowiska")
                reply.update(ok=True, data=await self.on_cmd(self.bench_id, msg))
            except Exception as exc:  # noqa: BLE001 — the answer goes back to the bench
                reply.update(ok=False, error=str(exc) or type(exc).__name__)
            await self.send(reply)
        elif kind in ("res", "end", "err"):
            queue = self.pending.get(int(msg.get("id", 0)))
            if queue is not None:
                await queue.put((kind, msg))

    async def request(
        self, driver: str, method: str, path: str, query: str, headers: dict[str, str], body: bytes
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        rid = self.next_id
        self.next_id += 1
        queue: asyncio.Queue = asyncio.Queue()
        self.pending[rid] = queue
        keep = {k: v for k, v in headers.items() if k.lower() in ("content-type", "accept", "range", "x-ic-source")}
        await self.send(
            {
                "t": "req",
                "id": rid,
                "driver": driver,
                "method": method,
                "path": path,
                "query": query,
                "headers": keep,
                "body": base64.b64encode(body).decode() if body else "",
            }
        )
        try:
            kind, head = await asyncio.wait_for(queue.get(), timeout=ANSWER_TIMEOUT_S)
        except TimeoutError as exc:
            self.pending.pop(rid, None)
            raise BenchUnavailable(f"Stanowisko nie odpowiedziało w {ANSWER_TIMEOUT_S} s") from exc
        if kind == "err":
            self.pending.pop(rid, None)
            raise BenchUnavailable(str(head.get("error") or "błąd stanowiska"))

        async def chunks() -> AsyncIterator[bytes]:
            finished = kind == "end"
            try:
                while not finished:
                    kind2, item = await queue.get()
                    if kind2 == "chunk":
                        yield item
                    else:
                        finished = True
            finally:
                self.pending.pop(rid, None)
                if not finished:  # the screen closed a stream: tell the bench to stop
                    try:
                        await self.send({"t": "cancel", "id": rid})
                    except Exception:  # noqa: BLE001 — the socket may be gone already
                        pass

        if kind == "end":  # a head-less end: empty answer
            return 200, {}, chunks()
        return int(head.get("status") or 200), dict(head.get("headers") or {}), chunks()

    def fail_all(self, reason: str) -> None:
        for queue in self.pending.values():
            queue.put_nowait(("err", {"error": reason}))
        self.pending.clear()


class BenchHub:
    """All connected benches of this hub."""

    def __init__(self) -> None:
        self.pairing = Pairing()
        self.live: dict[str, Connection] = {}

    def connection_for(self, module: str) -> Connection | None:
        dev = assignments().get(module)
        if not dev:
            return None
        return self.live.get(dev.get("bench", ""))

    def configured(self, module: str) -> bool:
        return module in assignments()

    async def relay(
        self, module: str, method: str, path: str, query: str, headers: dict[str, str], body: bytes
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        conn = self.connection_for(module)
        if conn is None:
            raise BenchUnavailable("Stanowisko z tym urządzeniem nie jest połączone")
        return await conn.request(DRIVER_OF_MODULE[module], method, path, query, headers, body)

    def view(self) -> list[dict[str, Any]]:
        """Benches for the settings screen, with what each sees and runs."""
        assigned = assignments()
        out = []
        for bench_id, info in benches().items():
            conn = self.live.get(bench_id)
            used = {p: m for m, d in assigned.items() if d.get("bench") == bench_id for p in d.get("paths") or []}
            devices = [
                {**d, "module": used.get(d.get("path"))}
                for d in (conn.hello.get("devices") if conn else info.get("devices_seen")) or []
            ]
            out.append(
                {
                    "id": bench_id,
                    "name": info.get("name", ""),
                    "host": info.get("host", ""),
                    "version": info.get("version", ""),
                    "online": conn is not None,
                    "last_seen": info.get("last_seen", ""),
                    "paired_at": info.get("paired_at", ""),
                    "devices": devices,
                    "drivers": conn.drivers if conn else {},
                    "modules": [m for m, d in assigned.items() if d.get("bench") == bench_id],
                }
            )
        return out
