"""HTTP routes of the external agents' keys (P8B.1, docs/agenci-zewnetrzni-hub2.md §2). They work
without a model, only on the hub's own database."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from .agent_keys import AgentKeyError, AgentKeys

ENDPOINT_PATH = "/agent-mcp/"


def register(app: FastAPI, settings: Any) -> None:
    def not_ready() -> JSONResponse | None:
        if settings.inventory_store != "sqlite":
            return JSONResponse(status_code=409, content={
                "detail": "Klucze agentów działają tylko na własnej bazie huba.", "code": "not_ready"})
        app.state.store.migrate()
        return None

    def keys() -> AgentKeys:
        return AgentKeys(settings.hub_db_path)

    @app.get("/api/hub/agent-keys", tags=["agenci"])
    async def agent_keys_list() -> Any:
        """The keys, newest first, revoked ones last. Never the key or its hash."""
        refused = not_ready()
        if refused:
            return refused
        return {"keys": keys().listing(), "endpoint_path": ENDPOINT_PATH}

    @app.post("/api/hub/agent-keys", tags=["agenci"])
    async def agent_keys_create(body: dict[str, Any]) -> Any:
        """`{"name": "...", "scope": "read"|"propose"}` → the key and, ONCE, its secret."""
        refused = not_ready()
        if refused:
            return refused
        try:
            key, secret = keys().create(body.get("name"), body.get("scope", "read"))
        except AgentKeyError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return JSONResponse({"key": key, "secret": secret}, headers={"Cache-Control": "no-store"})

    @app.post("/api/hub/agent-keys/{key_id}/revoke", tags=["agenci"])
    async def agent_keys_revoke(key_id: int) -> Any:
        """Revoke: the next request of that key gets 401. Open proposals stay."""
        refused = not_ready()
        if refused:
            return refused
        try:
            return {"key": keys().revoke(key_id)}
        except AgentKeyError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
