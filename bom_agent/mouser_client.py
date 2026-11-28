"""Mouser Search API v2 — our own connection (stage 4). Needs the user's API key
(Ustawienia → Dostawcy).

The seventh module allowed to talk HTTP (see tests/test_layering.py).
"""

from __future__ import annotations

from typing import Any

import httpx

# What this supplier gives the hub (Settings → Suppliers, mock-ups 24-25):
# price, stock, datasheet, params, photo. Read by `app_settings.suppliers_view`
# and by the catalogue's `provider()`; change it here when the client changes.
CAPABILITIES = ("price", "stock", "datasheet", "params", "photo")

BASE_URL = "https://api.mouser.com/api/v2/search"


class MouserError(RuntimeError):
    """Mouser refused or did not answer; the message says why."""


class MouserClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self._http = httpx.AsyncClient(
            base_url=BASE_URL, timeout=timeout, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _parts(self, path: str, body: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            response = await self._http.post(
                path, params={"apiKey": self.api_key}, json=body
            )
        except httpx.HTTPError as exc:
            raise MouserError(f"Mouser nie odpowiada: {exc}") from exc
        if response.status_code >= 400:
            raise MouserError(f"Mouser: {response.status_code}")
        data = response.json()
        errors = data.get("Errors") or []
        if errors:
            raise MouserError(
                "Mouser: " + "; ".join(str(e.get("Message") or e) for e in errors)
            )
        return list((data.get("SearchResults") or {}).get("Parts") or [])

    async def search(self, keyword: str, records: int = 10) -> list[dict[str, Any]]:
        return await self._parts(
            "/keyword",
            {
                "SearchByKeywordRequest": {
                    "keyword": keyword,
                    "records": records,
                    "startingRecord": 0,
                }
            },
        )

    async def part(self, mouser_part_number: str) -> dict[str, Any]:
        parts = await self._parts(
            "/partnumber",
            {
                "SearchByPartRequest": {
                    "mouserPartNumber": mouser_part_number,
                    "partSearchOptions": "Exact",
                }
            },
        )
        return parts[0] if parts else {}
