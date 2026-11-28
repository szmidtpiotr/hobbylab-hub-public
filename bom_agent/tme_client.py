"""TME API v2 — our own connection to the supplier (stage 4 of the HobbyLab Hub plan).

Authentication: OAuth client credentials. `POST /auth/token` with HTTP Basic
(token:secret) gives an access token for ~5 minutes (plus a refresh token);
every call is a GET with `Authorization: Bearer …`. Array parameters use
bracket names (`symbols[]=NE555P`, `sort[property]=ACCURACY`).

The fifth module allowed to talk HTTP (see tests/test_layering.py).
"""

from __future__ import annotations

import time
from typing import Any

import httpx

# What this supplier gives the hub (Settings → Suppliers, mock-ups 24-25):
# price, stock, datasheet, params, photo. Read by `app_settings.suppliers_view`
# and by the catalogue's `provider()`; change it here when the client changes.
CAPABILITIES = ("price", "stock", "datasheet", "params", "photo")

BASE_URL = "https://api.tme.eu"


class TmeError(RuntimeError):
    """TME refused or did not answer; the message says why."""


class TmeClient:
    def __init__(
        self,
        token: str,
        secret: str,
        *,
        country: str = "PL",
        language: str = "pl",
        currency: str = "PLN",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.token = token
        self.secret = secret
        self.country = country
        self.language = language
        self.currency = currency
        self._http = httpx.AsyncClient(
            base_url=BASE_URL, timeout=timeout, transport=transport
        )
        self._access: str | None = None
        self._refresh: str | None = None
        self._expires = 0.0

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _token(self) -> str:
        if self._access and time.monotonic() < self._expires - 30:
            return self._access
        body = (
            {"grant_type": "refresh_token", "refresh_token": self._refresh}
            if self._refresh
            else {"grant_type": "client_credentials"}
        )
        try:
            response = await self._http.post(
                "/auth/token", data=body, auth=(self.token, self.secret)
            )
            if response.status_code >= 400 and self._refresh:
                self._refresh = None
                response = await self._http.post(
                    "/auth/token",
                    data={"grant_type": "client_credentials"},
                    auth=(self.token, self.secret),
                )
        except httpx.HTTPError as exc:
            raise TmeError(f"TME nie odpowiada: {exc}") from exc
        if response.status_code >= 400:
            raise TmeError(f"TME odrzuciło klucze ({response.status_code})")
        data = response.json()
        self._access = data["access_token"]
        self._refresh = data.get("refresh_token")
        self._expires = time.monotonic() + float(data.get("expires_in") or 300)
        return self._access

    async def get(self, path: str, params: list[tuple[str, Any]]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {await self._token()}",
            "Accept-Language": self.language,
        }
        try:
            response = await self._http.get(
                f"/{path}", params=[("country", self.country), *params], headers=headers
            )
        except httpx.HTTPError as exc:
            raise TmeError(f"TME nie odpowiada: {exc}") from exc
        if response.status_code >= 400:
            raise TmeError(f"TME: {response.status_code} {response.text[:200]}")
        body = response.json()
        if body.get("status") not in (None, "OK"):
            raise TmeError(f"TME: {body.get('status')}")
        return body.get("data") or {}

    async def search(self, phrase: str) -> list[dict[str, Any]]:
        data = await self.get(
            "products/search",
            [
                ("phrase", phrase),
                ("sort[property]", "ACCURACY"),
                ("sort[direction]", "desc"),
                ("scope[]", "products"),
            ],
        )
        return list((data.get("products") or {}).get("elements") or [])

    async def _one(
        self, path: str, symbol: str, extra: list[tuple[str, Any]] = ()
    ) -> dict:
        data = await self.get(path, [("symbols[]", symbol), *extra])
        elements = data.get("elements") or []
        return elements[0] if elements else {}

    async def product(self, symbol: str) -> dict[str, Any]:
        return await self._one("products", symbol)

    async def files(self, symbol: str) -> dict[str, Any]:
        return await self._one("products/files", symbol)

    async def prices_and_stock(self, symbol: str) -> dict[str, Any]:
        return await self._one(
            "products/data",
            symbol,
            [("currency", self.currency), ("scope[]", "prices"), ("scope[]", "stock")],
        )

    async def parameters(self, symbol: str) -> dict[str, Any]:
        return await self._one("products/parameters", symbol)
