"""Calls from the hub to a bench module's API (stage 7).

Bench modules are small programs on the PC at the bench (Kadr for the
cameras, ic-tester). They announce themselves to the hub
(`/api/hub/modules/announce`) and answer API calls; the hub draws their
screens itself, in its own look, and passes the screens' calls through here
(`/api/hub/modules/<key>/call/<path>`). The browser talks only to the hub: one
address, HTTPS from NPM works (a page on HTTPS may not load a plain-HTTP
camera stream), and the module's key is added here, never sent to the browser.

Streams (the camera's MJPEG, the tester's live events) are passed through as
they come, without buffering.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import httpx

# Headers that describe one hop, not the content — never passed on.
HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
    "cookie",
    "authorization",
}


class ModuleUnavailable(RuntimeError):
    """The module did not answer."""


class ModuleProxy:
    def __init__(self) -> None:
        # No read timeout: a camera stream or an event feed lasts as long as
        # the page is open. Connecting gets 4 s — a switched-off PC says so fast.
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(None, connect=4.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def forward(
        self,
        base_url: str,
        path: str,
        method: str,
        query: str,
        headers: dict[str, str],
        body: bytes,
        token: str = "",
    ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
        if query:
            url += f"?{query}"
        out_headers = {k: v for k, v in headers.items() if k.lower() not in HOP}
        out_headers["X-IC-Source"] = "hobbylab-hub"
        if token:
            out_headers["Authorization"] = f"Bearer {token}"
        request = self._client.build_request(method, url, headers=out_headers, content=body or None)
        try:
            response = await self._client.send(request, stream=True)
        except httpx.HTTPError as exc:
            raise ModuleUnavailable(str(exc) or exc.__class__.__name__) from exc
        back = {k: v for k, v in response.headers.items() if k.lower() not in HOP | {"set-cookie"}}

        async def body_iter() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_raw():
                    yield chunk
            finally:
                await response.aclose()

        return response.status_code, back, body_iter()

    async def probe(self, base_url: str, path: str, token: str = "") -> dict[str, Any]:
        """Is the module there — `{"online", "status", "error"}`."""
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = await self._client.get(
                f"{base_url.rstrip('/')}/{path.lstrip('/')}",
                headers=headers,
                timeout=httpx.Timeout(3.0),
            )
        except httpx.HTTPError as exc:
            return {"online": False, "status": None, "error": str(exc) or exc.__class__.__name__}
        ok = response.status_code < 400
        return {
            "online": ok,
            "status": response.status_code,
            "error": "" if ok else response.text[:200],
        }
