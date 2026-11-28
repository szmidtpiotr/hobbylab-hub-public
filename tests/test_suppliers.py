"""Own TME connection (stage 4) and the supplier catalogue."""

import httpx

from bom_agent.rating import catalog_price
from bom_agent.suppliers import SupplierCatalog, TmeCatalog
from bom_agent.tme_client import TmeClient

PRODUCT = {
    "symbol": "NE555P",
    "manufacturer_symbols": ["NE555P"],
    "manufacturer": {"name": "TEXAS INSTRUMENTS"},
    "category": {"name": "Układy watchdog i reset"},
    "description": "IC: układ peryferyjny; astabilny",
    "assets": {"primary_photo": {"prime": "//cdn.example/852286_1.jpg?w=640"}},
}


def tme_server(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        path = request.url.path
        if path == "/auth/token":
            assert request.headers["authorization"].startswith("Basic ")
            return httpx.Response(
                200,
                json={
                    "access_token": "A",
                    "refresh_token": "R",
                    "expires_in": 300,
                    "token_type": "bearer",
                },
            )
        assert request.headers["authorization"] == "Bearer A"
        assert request.url.params["country"] == "PL"
        if path == "/products/search":
            return httpx.Response(
                200,
                json={"status": "OK", "data": {"products": {"elements": [PRODUCT]}}},
            )
        if path == "/products/files":
            return httpx.Response(
                200,
                json={
                    "status": "OK",
                    "data": {
                        "elements": [
                            {
                                "symbol": "NE555P",
                                "assets": {
                                    "primary_photo": {
                                        "high_resolution": "//cdn.example/852286_1.jpg?w=1440"
                                    },
                                    "additional": {"elements": []},
                                },
                                "documents": {
                                    "elements": [
                                        {
                                            "url": "//www.tme.eu/Document/x/ne555.pdf",
                                            "type": "DTE",
                                            "file_name": "ne555.pdf",
                                        },
                                        {
                                            "url": "//www.tme.eu/Document/y/msds.pdf",
                                            "type": "KCH",
                                            "file_name": "msds.pdf",
                                        },
                                    ]
                                },
                            }
                        ]
                    },
                },
            )
        if path == "/products/data":
            assert request.url.params.get_list("scope[]") == ["prices", "stock"]
            return httpx.Response(
                200,
                json={
                    "status": "OK",
                    "data": {
                        "elements": [
                            {
                                "symbol": "NE555P",
                                "stock_quantity": 16023,
                                "prices": {
                                    "elements": [
                                        {"amount": 1, "price": 2.15},
                                        {"amount": 5, "price": 1.83},
                                    ],
                                    "currency": "PLN",
                                    "type": "GROSS",
                                },
                            }
                        ]
                    },
                },
            )
        if path == "/products/parameters":
            return httpx.Response(
                200,
                json={
                    "status": "OK",
                    "data": {
                        "elements": [
                            {
                                "symbol": "NE555P",
                                "parameters": {
                                    "elements": [
                                        {
                                            "name": "Napięcie zasilania",
                                            "values": [
                                                {"value": "4,5V"},
                                                {"value": "16V"},
                                            ],
                                        }
                                    ]
                                },
                            }
                        ]
                    },
                },
            )
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def tme(calls):
    return TmeCatalog(TmeClient("t" * 50, "s" * 20, transport=tme_server(calls)))


async def test_search_gives_the_shape_enrichment_expects():
    calls = []
    (hit,) = await tme(calls).search("NE555")
    assert hit["provider_key"] == "tme" and hit["provider_id"] == "NE555P"
    assert hit["mpn"] == "NE555P" and hit["manufacturer"] == "TEXAS INSTRUMENTS"
    assert hit["preview_image_url"].startswith("https://cdn.example/")
    assert hit["provider_url"] == "https://www.tme.eu/pl/details/NE555P/"


async def test_details_bring_photo_datasheet_parameters_and_gross_price():
    calls = []
    details = await tme(calls).details("NE555P")
    assert details["images"] == [{"url": "https://cdn.example/852286_1.jpg?w=1440"}]
    assert details["datasheets"] == [
        {"url": "https://www.tme.eu/Document/x/ne555.pdf", "name": "ne555.pdf"}
    ]
    assert details["parameters"] == [
        {"name": "Napięcie zasilania", "value": "4,5V, 16V"}
    ]
    vendor = details["vendor_infos"][0]
    assert vendor["available_amount"] == 16023
    assert vendor["prices"][0] == {
        "minimum_discount_amount": 1,
        "price": "2.15",
        "currency_iso_code": "PLN",
        "includes_tax": True,
    }
    # One token for all the calls (it lives ~5 minutes).
    assert [c.url.path for c in calls].count("/auth/token") == 1


async def test_rating_price_comes_from_our_tme_connection():
    calls = []
    catalog = SupplierCatalog([tme(calls)])
    price = await catalog_price(catalog, "NE555P", ["tme"])
    assert price["price"] == 2.15 and price["currency"] == "zł"
    assert "brutto" in price["source"] and price["stock"] == 16023


class PartDbProviders:
    def __init__(self):
        self.asked = []

    async def list_info_providers(self):
        return [{"key": "tme"}, {"key": "lcsc"}, {"key": "mouser"}]

    async def search_info_providers(self, keyword, providers):
        self.asked.append(providers)
        return [
            {"provider_key": "lcsc", "provider_id": "C1", "name": "x", "mpn": "NE555"}
        ]

    async def info_provider_details(self, key, provider_id):
        return {"from": key}


async def test_catalogue_routes_tme_to_us_and_the_rest_to_partdb():
    calls = []
    fallback = PartDbProviders()
    catalog = SupplierCatalog([tme(calls)], fallback)
    keys = [p["key"] for p in await catalog.list_info_providers()]
    assert keys == ["tme", "lcsc", "mouser"]  # TME once, ours
    results = await catalog.search_info_providers("NE555", ["tme", "lcsc"])
    assert [r["provider_key"] for r in results] == ["tme", "lcsc"]
    assert fallback.asked == [["lcsc"]]  # Part-DB is not asked about TME
    assert await catalog.info_provider_details("lcsc", "C1") == {"from": "lcsc"}


# --- LCSC (no key) and Mouser ------------------------------------------------------

from bom_agent import app_settings  # noqa: E402
from bom_agent.lcsc_client import LcscClient  # noqa: E402
from bom_agent.mouser_client import MouserClient  # noqa: E402
from bom_agent.suppliers import LcscCatalog, MouserCatalog  # noqa: E402

LCSC_PRODUCT = {
    "productCode": "C46749",
    "productModel": "NE555P",
    "brandNameEn": "TI",
    "catalogName": "555 Timers",
    "productIntroEn": "DIP-8 timer",
    "productImages": ["https://assets.lcsc.com/a_front.jpg"],
    "productImageUrl": None,
    "pdfUrl": "https://datasheet.lcsc.com/x.pdf",
    "stockNumber": 21255,
    "productPriceList": [
        {"ladder": 5, "productPrice": "0.2545", "currencySymbol": "$"}
    ],
    "paramVOList": [
        {"paramNameEn": "Supply Current", "paramValueEn": "2mA"},
        {"paramNameEn": "Empty", "paramValueEn": "-"},
    ],
}


def lcsc_server(request: httpx.Request) -> httpx.Response:
    assert "currencyCode=PLN" in request.headers["cookie"]
    if request.url.path.endswith("/search/v3/global"):
        return httpx.Response(
            200, json={"result": {"exactMatchResult": [LCSC_PRODUCT]}}
        )
    if request.url.path.endswith("/product/detail"):
        return httpx.Response(200, json={"result": LCSC_PRODUCT})
    return httpx.Response(404)


async def test_lcsc_search_and_details_without_a_key():
    catalog = LcscCatalog(LcscClient(transport=httpx.MockTransport(lcsc_server)))
    (hit,) = await catalog.search("NE555P")
    assert (hit["provider_id"], hit["mpn"], hit["manufacturer"]) == (
        "C46749",
        "NE555P",
        "TI",
    )
    details = await catalog.details("C46749")
    assert details["datasheets"][0]["url"].endswith("x.pdf")
    assert details["parameters"] == [{"name": "Supply Current", "value": "2mA"}]
    price = details["vendor_infos"][0]["prices"][0]
    assert price["currency_iso_code"] == "USD" and price["includes_tax"] is False


MOUSER_PART = {
    "MouserPartNumber": "595-NE555P",
    "ManufacturerPartNumber": "NE555P",
    "Manufacturer": "Texas Instruments",
    "Description": "Timery",
    "Category": "Timery",
    "ImagePath": "https://www.mouser.com/images/ne555.jpg",
    "DataSheetUrl": "",
    "ProductDetailUrl": "https://www.mouser.pl/x",
    "AvailabilityInStock": "64214",
    "PriceBreaks": [
        {"Quantity": 1, "Price": "2,31 zł", "RawPrice": 2.31, "Currency": "PLN"}
    ],
    "ProductAttributes": [{"AttributeName": "Opakowanie", "AttributeValue": "Tube"}],
}


def mouser_server(request: httpx.Request) -> httpx.Response:
    assert request.url.params["apiKey"] == "KEY"
    return httpx.Response(
        200, json={"Errors": [], "SearchResults": {"Parts": [MOUSER_PART]}}
    )


async def test_mouser_search_details_and_price():
    catalog = MouserCatalog(
        MouserClient("KEY", transport=httpx.MockTransport(mouser_server))
    )
    (hit,) = await catalog.search("NE555P")
    assert hit["provider_id"] == "595-NE555P" and hit["mpn"] == "NE555P"
    price = await catalog_price(SupplierCatalog([catalog]), "NE555P", ["mouser"])
    assert (
        price["price"] == 2.31 and price["currency"] == "zł" and price["stock"] == 64214
    )


def test_supplier_keys_come_from_the_app_and_are_shown_masked(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    env = {"TME_TOKEN": "from-env-token", "TME_SECRET": "from-env-secret"}
    assert app_settings.supplier_config(env)["tme"]["token"] == "from-env-token"
    assert app_settings.supplier_config(env)["lcsc"]["configured"]  # no key needed
    assert not app_settings.supplier_config(env)["mouser"]["configured"]

    app_settings.set_supplier("mouser", {"api_key": "abcd-1234-WXYZ"})
    app_settings.set_supplier("tme", {"token": "typed-in-app"})
    config = app_settings.supplier_config(env)
    assert config["mouser"]["api_key"] == "abcd-1234-WXYZ"
    assert config["tme"]["token"] == "typed-in-app"  # the app wins over .env
    view = {s["key"]: s for s in app_settings.suppliers_view(env)}
    assert view["mouser"]["fields"]["api_key"] == "…WXYZ"
    app_settings.set_supplier("mouser", {"api_key": ""})
    assert not app_settings.supplier_config(env)["mouser"]["configured"]


def test_suppliers_say_what_they_give(tmp_path, monkeypatch):
    from bom_agent import app_settings

    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    view = {s["key"]: s for s in app_settings.suppliers_view({})}
    assert set(view["tme"]["gives"]) == {"price", "stock", "datasheet", "params", "photo"}
    assert view["lcsc"]["unofficial"] and not view["lcsc"]["needs_key"]
    assert "params" in view["mouser"]["gives"] and not view["mouser"]["unofficial"]
