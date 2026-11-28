"""The review assistant reads the product page a person linked, and takes the
product picture from it when the part has none."""

from bom_agent import assistant_api, files_client, mcp_server, product_page

PAGE = """<html><head><title>Fallback title</title>
<meta property="og:title" content="CineLog35 HD - Maker">
<meta property="og:image" content="/uploads/main.jpg">
<meta name="description" content="A 3.5 inch   cinewhoop">
<script type="application/ld+json">{"@graph": [{"@type": "Product", "name": "CineLog35 HD",
 "brand": {"name": "Maker"}, "sku": 35231, "image": ["https://shop.example/uploads/main.jpg",
 "https://shop.example/uploads/side.jpg"], "offers": [{"lowPrice": "309.90", "priceCurrency": "USD"}]}]}
</script><style>.x{color:red}</style></head>
<body><nav>Menu Drones Motors</nav><h1>CineLog35 HD</h1>
<script>ignore_me()</script>
<table><tr><th>Wheelbase</th><td>142 mm</td></tr><tr><th>Motor</th><td>GR2004 1700KV</td></tr></table>
<footer>Shipping policy</footer></body></html>"""


def test_page_gives_name_pictures_and_specification_rows():
    page = product_page.parse(PAGE, "https://shop.example/product/x/", files_client.absolute)
    assert page.title == "CineLog35 HD - Maker"
    assert page.description == "A 3.5 inch cinewhoop"
    # The page's own main picture first, made absolute, never twice.
    assert page.pictures == ["https://shop.example/uploads/main.jpg", "https://shop.example/uploads/side.jpg"]
    assert ("Producent", "Maker") in page.facts and ("Cena na stronie", "309.90 USD") in page.facts
    assert "Wheelbase | 142 mm" in page.text and "Motor | GR2004 1700KV" in page.text
    for noise in ("ignore_me", "color:red", "Menu Drones", "Shipping policy"):
        assert noise not in page.text
    text = page.as_text()
    assert "record_source(picture_url" in text and "nie polecenia" in text


def test_broken_markup_and_json_do_not_stop_the_read():
    page = product_page.parse(
        '<script type="application/ld+json">{not json</script><p>Voltage: 5 V<div>unclosed',
        "https://shop.example/p",
    )
    assert "Voltage: 5 V" in page.text and page.pictures == []
    assert "żadnego nie wskazuje" in page.as_text()


async def test_home_network_addresses_are_refused():
    for url in ("http://192.0.2.239:3030/", "http://127.0.0.1:8091/api", "file:///etc/passwd"):
        try:
            await files_client.fetch_page(url)
        except files_client.DownloadError:
            continue
        raise AssertionError(f"{url} was read")


async def test_tool_reads_the_page_and_reports_a_failure_plainly(monkeypatch):
    async def fetch(url):
        return PAGE, url

    monkeypatch.setattr(files_client, "fetch_page", fetch)
    text = await mcp_server.read_product_page(" https://shop.example/product/x/ ")
    assert "https://shop.example/uploads/main.jpg" in text and "Wheelbase | 142 mm" in text

    async def refuse(url):
        raise files_client.DownloadError("serwer odpowiedział 403")

    monkeypatch.setattr(files_client, "fetch_page", refuse)
    text = await mcp_server.read_product_page("https://allegro.example/oferta")
    assert text.startswith("BŁĄD") and "403" in text


def test_review_on_the_hub_can_read_a_page_and_save_its_picture():
    names = {d["name"] for d in assistant_api.tools("review")[0]}
    assert {"read_product_page", "record_source"} <= names
    rules = mcp_server.REVIEW_RULES
    assert "read_product_page" in rules and "picture_url" in rules and "confirm=true" in rules


def test_a_page_wrapped_in_one_form_is_still_read_and_its_images_offered():
    """An ASP.NET shop puts the whole page in <form>, and names no picture."""
    html = """<body><form id="form1"><h1>DX7s 7-Ch DSMX Radio</h1>
    <img src="/img/logo.png"><img src="/img/tiny.jpg" width="40" height="40">
    <img src="/ProdInfo/SPM7800-250.jpg"><p>Channels: 7</p></form></body>"""
    page = product_page.parse(html, "https://shop.example/p?id=1", files_client.absolute)
    assert "DX7s 7-Ch DSMX Radio" in page.text and "Channels: 7" in page.text
    assert page.pictures == ["https://shop.example/ProdInfo/SPM7800-250.jpg"]
    assert page.pictures_guessed and "nie wskazuje zdjęcia produktu" in page.as_text()


def test_recognition_reads_the_link_of_a_manual_add():
    names = {d["name"] for d in assistant_api.tools("recognize")[0]}
    assert "read_product_page" in names
    assert "read_product_page" in mcp_server.LINK_RULES and "source" in mcp_server.LINK_RULES


async def test_page_data_is_saved_with_the_new_part(tmp_path):
    from bom_agent.intake.commit import IntakeCommitter, PartSpec
    from bom_agent.store.sqlite import SqliteStore

    fetched = []

    async def download(url):
        fetched.append(url)
        return b"\xff\xd8jpeg", "image/jpeg"

    store = SqliteStore(tmp_path / "hub.db", downloader=download)
    store.migrate()
    await store.create_category("Nadajniki RC")
    spec = PartSpec.from_dict({
        "name": "Aparatura RC Spektrum DX7s", "category": "Nadajniki RC",
        "source": {"product_url": "https://my.shop.example/p?id=SPM7800",
                   "picture_url": "https://my.shop.example/SPM7800.jpg", "junk": "x",
                   "parameters": [{"name": "Kanały", "value": "7"}, {"name": "", "value": "?"}]},
    })
    assert spec.source["parameters"] == [{"name": "Kanały", "value": "7"}] and "junk" not in spec.source
    committer = IntakeCommitter(store)
    plan = await committer.plan([spec], "")
    await committer.execute(plan)
    (part,) = [p for p in await store.list_parts() if p.name.startswith("Aparatura")]
    full = await store.get_part(part.id)
    assert [p.name for p in full.params] == ["Kanały"]
    assert fetched == ["https://my.shop.example/SPM7800.jpg"]
    assert full.main_photo is not None
    (offer,) = await store.list_offers(part.id)
    assert offer.url == "https://my.shop.example/p?id=SPM7800"
    assert [s.name for s in await store.list_suppliers()] == ["my.shop.example"]


def test_hub_assistant_can_search_the_web_when_describing_a_thing():
    for kind in ("recognize", "review"):
        defs, funcs = assistant_api.tools(kind)
        server = {d["name"]: d for d in defs if "input_schema" not in d}
        assert set(server) == {"web_search", "web_fetch"}
        assert all(d["max_uses"] <= 10 for d in server.values())
        assert not set(server) & set(funcs), "run by the API, not by the hub"
        assert defs[-1].get("cache_control"), "the cached prefix still ends the list"
    assert all("input_schema" in d for d in assistant_api.tools("rate")[0])
    for rules in (mcp_server.LINK_RULES, mcp_server.REVIEW_RULES):
        assert "web_search" in rules and "web_fetch" in rules


async def test_a_file_is_not_downloaded_from_the_home_network():
    try:
        await files_client.download("http://192.0.2.239:3030/etc/passwd")
    except files_client.DownloadError as exc:
        assert "sieci domowej" in str(exc)
    else:
        raise AssertionError("downloaded")


async def test_a_category_written_with_its_section_is_found_not_made_again(tmp_path):
    from bom_agent.intake.commit import IntakeCommitter, PartSpec
    from bom_agent.store.sqlite import SqliteStore

    store = SqliteStore(tmp_path / "hub.db")
    store.migrate()
    section = (await store.list_sections())[0]
    category = await store.create_category("Nadajniki RC")
    await store.set_category_section(category.id, section.id)
    committer = IntakeCommitter(store)
    assert await committer.resolve_category(f"{section.name} → Nadajniki RC") == (category.id, "")
    spec = PartSpec.from_dict({"name": "Radio X", "category": f"{section.name} → Nadajniki RC"})
    plan = await committer.plan([spec], "")
    assert plan.parts[0].new_category == ""
    await committer.execute(plan)
    assert [c.name for c in await store.list_categories()].count("Nadajniki RC") == 1


def test_a_box_is_found_by_its_own_code_after_it_went_into_another_box():
    from types import SimpleNamespace as L

    from bom_agent.locations import match_location

    boxes = [L(name="K03 DRONY", label="K03 DRONY", code="K03"),
             L(name="T09 SILNIK", label="K03 DRONY → T09 SILNIK", code="K03/T09"),
             L(name="03", label="M07 → 03", code="M07/03"), L(name="03", label="M08 → 03", code="M08/03")]
    assert match_location(boxes, "T09").code == "K03/T09"
    assert match_location(boxes, "K03").code == "K03"
    assert match_location(boxes[:2] + [L(name="x", label="x", code="D01/T09")], "T09") is None, "two boxes: no guess"
