"""The program's own window: a small page on this PC's loopback (ADR-031).

A browser page instead of a GUI toolkit, so the same window works on Linux and
Windows. Only `127.0.0.1` is bound, and the Host header must be the loopback
(a web page elsewhere cannot rebind its name onto it). The tray icon reads
`/api/status` and sends its buttons here too.

  GET  /              the window (first run: pairing; then state and buttons)
  GET  /api/status    link, assistant, devices — and what the hub says
  POST /api/pair      {hub_url, code, name}
  POST /api/hub       {op: pause|run|datasheets|use_me|status, …} → the hub, over the bench link
  POST /api/autostart {on}
  POST /api/recheck   look for Claude Code again
"""

import asyncio
import logging
import pathlib

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from . import __version__, config, pairing

log = logging.getLogger("hobbylab-bench")
DEFAULT_PORT = 8094
HUB_OPS = {"pause", "run", "datasheets", "use_me", "status"}
PAGE = pathlib.Path(__file__).with_name("window.html")


def port() -> int:
    return int(config.load().get("local_port") or DEFAULT_PORT)


def make_app(link) -> FastAPI:
    app = FastAPI(title="hobbylab-bench", docs_url=None, redoc_url=None, openapi_url=None)
    allowed = {f"127.0.0.1:{port()}", f"localhost:{port()}"}

    @app.middleware("http")
    async def loopback_only(request: Request, call_next):
        if request.headers.get("host", "") not in allowed:
            return JSONResponse({"detail": "only from this computer"}, status_code=403)
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    async def window() -> str:
        # "language" in config.json wins over the browser's (the hub may be set to Polish
        # while the system is in English).
        lang = str(config.load().get("language") or "")[:5]
        return PAGE.read_text(encoding="utf-8").replace("__LANG__", lang)

    @app.get("/api/status")
    async def status() -> dict:
        cfg = link.cfg
        hub = None
        hub_error = ""
        if link.connected:
            try:
                hub = await asyncio.wait_for(link.command("status"), timeout=5)
            except Exception as exc:  # noqa: BLE001 — shown in the window, not fatal
                hub_error = str(exc) or type(exc).__name__
        run = link.assistant.current
        return {
            "version": __version__,
            "paired": bool(cfg.get("token")),
            "hub_url": cfg.get("hub_url", ""),
            "name": cfg.get("name") or config.default_name(),
            "connected": link.connected,
            "link_error": link.last_error,
            "assistant": link.assistant.state,
            "running": run,
            "devices": link.seen_devices,
            "drivers": link.drivers_state(),
            "autostart": pairing.autostart_on(),
            "autostart_supported": pairing.autostart_supported(),
            "hub": hub,
            "hub_error": hub_error,
        }

    @app.post("/api/pair")
    async def pair(body: dict) -> dict:
        try:
            cfg = await asyncio.to_thread(
                pairing.pair, str(body.get("hub_url") or ""), str(body.get("code") or ""), str(body.get("name") or "")
            )
        except pairing.PairError as exc:
            raise HTTPException(400, str(exc)) from exc
        link.cfg.clear()
        link.cfg.update(cfg)
        link.repaired()
        log.info("sparowano z %s jako %s", cfg["hub_url"], cfg["bench_id"])
        return {"ok": True}

    @app.post("/api/hub")
    async def hub(body: dict) -> dict:
        op = str(body.get("op") or "")
        if op not in HUB_OPS:
            raise HTTPException(400, f"unknown op {op!r}")
        fields = {k: v for k, v in body.items() if k in ("paused", "kind", "on")}
        try:
            return await link.command(op, **fields)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(409, str(exc) or type(exc).__name__) from exc

    @app.post("/api/autostart")
    async def autostart(body: dict) -> dict:
        try:
            return {"autostart": pairing.set_autostart(bool(body.get("on")))}
        except pairing.PairError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/recheck")
    async def recheck() -> dict:
        await link.assistant.recheck()
        return {"assistant": link.assistant.state}

    return app


async def serve(link) -> None:
    import uvicorn

    # log_config=None: uvicorn's own logging setup asks the console about colours,
    # and under pythonw (Windows, no console) there is none — the window never
    # came up (2026-11-17). Its messages go to our log instead.
    server = uvicorn.Server(uvicorn.Config(make_app(link), host="127.0.0.1", port=port(),
                                           log_level="warning", log_config=None))
    server.install_signal_handlers = lambda: None  # the main loop owns the signals
    log.info("okno programu: http://127.0.0.1:%s/", port())
    await server.serve()
