"""LCSC — our own connection (stage 4). No API key: the same public queries the
lcsc.com website makes (`wmsc.lcsc.com`), as Part-DB's LCSC provider did.
Unofficial: LCSC may change it or block an address that asks too often —
keep the volume at the level of a person browsing.

The sixth module allowed to talk HTTP (see tests/test_layering.py).
"""

from __future__ import annotations

import re
from typing import Any

import httpx

# What this supplier gives the hub (Settings → Suppliers, mock-ups 24-25):
# price, stock, datasheet, params, photo. Read by `app_settings.suppliers_view`
# and by the catalogue's `provider()`; change it here when the client changes.
CAPABILITIES = ("price", "stock", "datasheet", "params", "photo")
# No key: the public queries of the lcsc.com website — unofficial.
UNOFFICIAL = True

BASE_URL = "https://wmsc.lcsc.com/ftps/wm"
PRODUCT_CODE = re.compile(r"^C\d+$", re.IGNORECASE)


class LcscError(RuntimeError):
    """LCSC did not answer as expected."""


class LcscClient:
    def __init__(
        self,
        *,
        currency: str = "PLN",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=timeout,
            transport=transport,
            headers={
                "Cookie": f"currencyCode={currency}",
                "User-Agent": "HobbyLab-Hub/1.0",
            },
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _result(self, response: httpx.Response) -> Any:
        if response.status_code >= 400:
            raise LcscError(f"LCSC: {response.status_code}")
        try:
            return response.json().get("result")
        except ValueError as exc:
            raise LcscError("LCSC oddało coś innego niż JSON") from exc

    async def detail(self, code: str) -> dict[str, Any]:
        try:
            response = await self._http.get(
                "/product/detail", params={"productCode": code}
            )
        except httpx.HTTPError as exc:
            raise LcscError(f"LCSC nie odpowiada: {exc}") from exc
        return await self._result(response) or {}

    async def search(self, keyword: str) -> list[dict[str, Any]]:
        keyword = keyword.strip()
        if PRODUCT_CODE.match(keyword):
            product = await self.detail(keyword.upper())
            if product:
                return [product]
        try:
            response = await self._http.post(
                "/search/v3/global", json={"keyword": keyword}
            )
            result = await self._result(response) or {}
            products = result.get("exactMatchResult") or (
                (result.get("productSearchResultVO") or {}).get("productList") or []
            )
            if not products:
                response = await self._http.post(
                    "/search/third",
                    json={"keyword": keyword, "currentPage": 1, "pageSize": 10},
                )
                products = ((await self._result(response)) or {}).get(
                    "productList"
                ) or []
        except httpx.HTTPError as exc:
            raise LcscError(f"LCSC nie odpowiada: {exc}") from exc
        return list(products)
