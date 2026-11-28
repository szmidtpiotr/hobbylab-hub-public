"""Supplier catalogue: search a part at suppliers, read its data and price (stage 4).

Rating (`rating.catalog_price`) and enrichment (`enrich.PartEnricher`) ask a
`catalog` with three questions — which suppliers, search a phrase, details of
one record — and get answers in one shape (search results with `provider_key`,
`provider_id`, `name`, `mpn`…; details with `images`, `datasheets`,
`parameters` in our format, `vendor_infos` with prices).

`TmeCatalog` answers for TME through our own connection (`tme_client`).
`SupplierCatalog` puts suppliers together: the ones we connect to ourselves,
and the rest through Part-DB's providers (LCSC, Mouser… — until our own
connections replace them; LCSC waits for API keys).
"""

from __future__ import annotations

from typing import Any

from .lcsc_client import CAPABILITIES as LCSC_CAPABILITIES
from .lcsc_client import LcscClient, LcscError
from .mouser_client import CAPABILITIES as MOUSER_CAPABILITIES
from .mouser_client import MouserClient, MouserError
from .store.errors import StoreError
from .tme_client import CAPABILITIES as TME_CAPABILITIES
from .tme_client import TmeClient, TmeError

TME_DATASHEET_TYPES = {"DTE"}


# Our capability names → the provider vocabulary the catalogue speaks
# (inherited from Part-DB's info providers).
_PROVIDER_NAMES = {
    "photo": "PICTURE",
    "datasheet": "DATASHEET",
    "price": "PRICE",
    "params": "PARAMETERS",
    "stock": "STOCK_LEVEL",
}


def provider_capabilities(capabilities: tuple[str, ...]) -> list[str]:
    return ["BASIC", *(_PROVIDER_NAMES[c] for c in capabilities)]


def _https(url: str | None) -> str:
    url = url or ""
    return f"https:{url}" if url.startswith("//") else url


class TmeCatalog:
    key = "tme"

    def __init__(self, client: TmeClient) -> None:
        self.client = client

    def provider(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": "TME",
            "capabilities": provider_capabilities(TME_CAPABILITIES),
        }

    def _url(self, symbol: str) -> str:
        return f"https://www.tme.eu/{self.client.language}/details/{symbol}/"

    async def search(self, phrase: str) -> list[dict[str, Any]]:
        try:
            products = await self.client.search(phrase)
        except TmeError as exc:
            raise StoreError(str(exc)) from exc
        out = []
        for product in products:
            symbols = product.get("manufacturer_symbols") or []
            photo = (product.get("assets") or {}).get("primary_photo") or {}
            out.append(
                {
                    "provider_key": self.key,
                    "provider_id": product.get("symbol") or "",
                    "name": product.get("symbol") or "",
                    "description": product.get("description") or "",
                    "category": (product.get("category") or {}).get("name") or "",
                    "manufacturer": (product.get("manufacturer") or {}).get("name")
                    or "",
                    "mpn": symbols[0] if symbols else product.get("symbol") or "",
                    "provider_url": self._url(product.get("symbol") or ""),
                    "preview_image_url": _https(photo.get("prime")),
                }
            )
        return out

    async def details(self, symbol: str) -> dict[str, Any]:
        try:
            files = await self.client.files(symbol)
            data = await self.client.prices_and_stock(symbol)
            params = await self.client.parameters(symbol)
        except TmeError as exc:
            raise StoreError(str(exc)) from exc
        assets = files.get("assets") or {}
        images = []
        primary = assets.get("primary_photo") or {}
        if primary.get("high_resolution") or primary.get("prime"):
            images.append(
                {"url": _https(primary.get("high_resolution") or primary.get("prime"))}
            )
        for extra in (assets.get("additional") or {}).get("elements") or []:
            url = extra.get("high_resolution") or extra.get("prime")
            if url:
                images.append({"url": _https(url)})
        documents = (files.get("documents") or {}).get("elements") or []
        datasheets = [
            {"url": _https(d.get("url")), "name": d.get("file_name") or ""}
            for d in documents
            if d.get("type") in TME_DATASHEET_TYPES and d.get("url")
        ]
        prices = data.get("prices") or {}
        gross = prices.get("type") == "GROSS"
        currency = prices.get("currency") or self.client.currency
        return {
            "images": images,
            "datasheets": datasheets,
            "parameters": [
                {
                    "name": p.get("name") or "",
                    "value": ", ".join(
                        v.get("value") or "" for v in p.get("values") or []
                    ),
                }
                for p in (params.get("parameters") or {}).get("elements") or []
            ],
            "vendor_infos": [
                {
                    "distributor_name": "TME",
                    "order_number": symbol,
                    "product_url": self._url(symbol),
                    "available_amount": data.get("stock_quantity"),
                    "prices": [
                        {
                            "minimum_discount_amount": p.get("amount"),
                            "price": str(p.get("price")),
                            "currency_iso_code": currency,
                            "includes_tax": gross,
                        }
                        for p in (prices.get("elements") or [])
                    ],
                }
            ],
        }


CURRENCY_SYMBOLS = {
    "$": "USD",
    "US$": "USD",
    "€": "EUR",
    "£": "GBP",
    "zł": "PLN",
    "¥": "CNY",
}


class LcscCatalog:
    key = "lcsc"

    def __init__(self, client: LcscClient) -> None:
        self.client = client

    def provider(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": "LCSC",
            "capabilities": provider_capabilities(LCSC_CAPABILITIES),
        }

    @staticmethod
    def _url(code: str) -> str:
        return f"https://www.lcsc.com/product-detail/{code}.html"

    @staticmethod
    def _images(product: dict[str, Any]) -> list[str]:
        images = [u for u in product.get("productImages") or [] if u]
        if product.get("productImageUrl") and product["productImageUrl"] not in images:
            images.insert(0, product["productImageUrl"])
        return images

    async def search(self, phrase: str) -> list[dict[str, Any]]:
        try:
            products = await self.client.search(phrase)
        except LcscError as exc:
            raise StoreError(str(exc)) from exc
        out = []
        for product in products:
            code = product.get("productCode") or ""
            images = self._images(product)
            out.append(
                {
                    "provider_key": self.key,
                    "provider_id": code,
                    "name": product.get("productModel") or code,
                    "description": product.get("productIntroEn") or "",
                    "category": product.get("catalogName") or "",
                    "manufacturer": product.get("brandNameEn") or "",
                    "mpn": product.get("productModel") or "",
                    "provider_url": self._url(code),
                    "preview_image_url": images[0] if images else "",
                }
            )
        return out

    async def details(self, code: str) -> dict[str, Any]:
        try:
            product = await self.client.detail(code)
        except LcscError as exc:
            raise StoreError(str(exc)) from exc
        if not product:
            raise StoreError(f"LCSC nie zna {code}")
        return {
            "images": [{"url": u} for u in self._images(product)],
            "datasheets": [{"url": product["pdfUrl"], "name": f"{code}.pdf"}]
            if product.get("pdfUrl")
            else [],
            "parameters": [
                {
                    "name": p.get("paramNameEn") or "",
                    "value": p.get("paramValueEn") or "",
                }
                for p in product.get("paramVOList") or []
                if (p.get("paramValueEn") or "").strip() not in ("", "-")
            ],
            "vendor_infos": [
                {
                    "distributor_name": "LCSC",
                    "order_number": code,
                    "product_url": self._url(code),
                    "available_amount": product.get("stockNumber"),
                    "prices": [
                        {
                            "minimum_discount_amount": p.get("ladder"),
                            "price": str(p.get("productPrice")),
                            "currency_iso_code": CURRENCY_SYMBOLS.get(
                                p.get("currencySymbol") or "",
                                p.get("currencySymbol") or "",
                            ),
                            "includes_tax": False,
                        }
                        for p in product.get("productPriceList") or []
                    ],
                }
            ],
        }


class MouserCatalog:
    key = "mouser"

    def __init__(self, client: MouserClient) -> None:
        self.client = client

    def provider(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": "Mouser",
            "capabilities": provider_capabilities(MOUSER_CAPABILITIES),
        }

    def _result(self, part: dict[str, Any]) -> dict[str, Any]:
        return {
            "provider_key": self.key,
            "provider_id": part.get("MouserPartNumber") or "",
            "name": part.get("ManufacturerPartNumber") or "",
            "description": part.get("Description") or "",
            "category": part.get("Category") or "",
            "manufacturer": part.get("Manufacturer") or "",
            "mpn": part.get("ManufacturerPartNumber") or "",
            "provider_url": part.get("ProductDetailUrl") or "",
            "preview_image_url": part.get("ImagePath") or "",
        }

    async def search(self, phrase: str) -> list[dict[str, Any]]:
        try:
            return [self._result(p) for p in await self.client.search(phrase)]
        except MouserError as exc:
            raise StoreError(str(exc)) from exc

    async def details(self, number: str) -> dict[str, Any]:
        try:
            part = await self.client.part(number)
        except MouserError as exc:
            raise StoreError(str(exc)) from exc
        if not part:
            raise StoreError(f"Mouser nie zna {number}")
        try:
            stock = int(part.get("AvailabilityInStock") or 0)
        except ValueError:
            stock = None
        return {
            "images": [{"url": part["ImagePath"]}] if part.get("ImagePath") else [],
            "datasheets": [{"url": part["DataSheetUrl"], "name": f"{number}.pdf"}]
            if part.get("DataSheetUrl")
            else [],
            "parameters": [
                {
                    "name": a.get("AttributeName") or "",
                    "value": a.get("AttributeValue") or "",
                }
                for a in part.get("ProductAttributes") or []
                if a.get("AttributeName")
            ],
            "vendor_infos": [
                {
                    "distributor_name": "Mouser",
                    "order_number": number,
                    "product_url": part.get("ProductDetailUrl") or "",
                    "available_amount": stock,
                    "prices": [
                        {
                            "minimum_discount_amount": p.get("Quantity"),
                            "price": str(
                                p.get("RawPrice")
                                if p.get("RawPrice") is not None
                                else str(p.get("Price") or "").replace(",", ".")
                            ),
                            "currency_iso_code": p.get("Currency") or "",
                            "includes_tax": False,
                        }
                        for p in part.get("PriceBreaks") or []
                    ],
                }
            ],
        }


class SupplierCatalog:
    """Our own supplier connections first; everything else through `fallback`
    (Part-DB's providers), with the same answers."""

    def __init__(self, own: list[Any], fallback: Any = None) -> None:
        self.own = {catalog.key: catalog for catalog in own}
        self.fallback = fallback

    async def list_info_providers(self) -> list[dict[str, Any]]:
        others = []
        if self.fallback is not None:
            try:
                others = [
                    p
                    for p in await self.fallback.list_info_providers()
                    if p.get("key") not in self.own
                ]
            except StoreError:
                others = []
        return [c.provider() for c in self.own.values()] + others

    async def search_info_providers(
        self, keyword: str, providers: list[str] | None = None
    ) -> list[dict[str, Any]]:
        wanted = providers or [p["key"] for p in await self.list_info_providers()]
        results: list[dict[str, Any]] = []
        for key in [k for k in wanted if k in self.own]:
            results += await self.own[key].search(keyword)
        rest = [k for k in wanted if k not in self.own]
        if rest and self.fallback is not None:
            results += await self.fallback.search_info_providers(keyword, rest)
        return results

    async def info_provider_details(self, provider_key: str, provider_id: str) -> dict:
        if provider_key in self.own:
            return await self.own[provider_key].details(provider_id)
        if self.fallback is None:
            raise StoreError(f"Brak połączenia z dostawcą {provider_key}")
        return await self.fallback.info_provider_details(provider_key, provider_id)
