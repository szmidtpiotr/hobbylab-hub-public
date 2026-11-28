"""One shopping list from projects (P8.9b, docs/lista-zakupow-hub2.md): the server merge
(shared stock, TME first / LCSC second, export formats) and the screen at #/shopping."""

import asyncio
import csv
import io
from concurrent.futures import ThreadPoolExecutor

import pytest

from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, ldesk, lphone  # noqa: F401


@pytest.fixture(scope="module")
def shop(server):  # noqa: F811
    """Alfa: stock 4, TME + LCSC number. Beta: stock 0, LCSC only. Gamma: stock 1, no shop
    number. Project P1 needs Alfa 3, Beta 2, Gamma 1 and an unknown part x2; P2 needs Alfa 3,
    Beta 1. Project P3 is shelved and needs a lot of Alfa (must be ignored)."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = next(c for c in await store.list_categories() if c.name == "Moduły").id
        ids = {}
        for key, name, amount in (("a", "SL Alfa", 4), ("b", "SL Beta", 0), ("c", "SL Gamma", 1)):
            part = await store.create_part(name, category)
            if amount:
                await store.add_stock(part.id, amount=amount, accuracy=Accuracy.EXACT, location_id=None)
            ids[key] = part.id
        await store.add_offer(ids["a"], None, "TME", part_number="SL-ALFA-TME")
        await store.add_offer(ids["a"], None, "LCSC", part_number="C111")
        suppliers = {x.name: x for x in await store.list_suppliers()}
        await store.add_offer(ids["b"], suppliers["LCSC"], "LCSC", part_number="C222")
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        ids = pool.submit(asyncio.run, make()).result()

    def project(name, lines, state=None):
        made = _call(server, "POST", "/api/hub/projects", {"name": name})
        if state:
            _call(server, "PATCH", f"/api/hub/projects/{made['id']}", {"state": state})
        for part_id, wanted, qty in lines:
            _call(server, "POST", f"/api/hub/projects/{made['id']}/items", {"wanted": wanted, "qty": qty})
        items = _call(server, "GET", f"/api/hub/projects/{made['id']}")["items"]
        for item, (part_id, _, _) in zip(items, lines):
            if part_id:
                _call(server, "PATCH", f"/api/hub/projects/items/{item['id']}", {"part_id": part_id})
        return made["id"]

    out = {"ids": ids}
    out["p1"] = project("SL Projekt Jeden", [(ids["a"], "alfa", 3), (ids["b"], "beta", 2), (ids["c"], "gamma", 1), (None, "SL Nieznany", 2)])
    out["p2"] = project("SL Projekt Dwa", [(ids["a"], "alfa", 3), (ids["b"], "beta", 1)])
    out["p3"] = project("SL Odłożony", [(ids["a"], "alfa", 50)], state="shelved")
    return out


def _lines(server, projects=None):
    q = "" if projects is None else f"?projects={','.join(map(str, projects))}"
    data = _call(server, "GET", f"/api/hub/shopping-list{q}")
    return data, {l["wanted"]: l for l in data["lines"]}


def test_merge_sums_projects_and_subtracts_shared_stock_once(server, shop):  # noqa: F811
    data, by = _lines(server, [shop["p1"], shop["p2"]])
    alfa = by["SL Alfa"]
    # 3 + 3 needed, 4 in stock once (not 4 per project): buy 2
    assert (alfa["needed"], alfa["stock"], alfa["to_buy"]) == (6, 4, 2)
    assert sorted((p["name"], p["qty"]) for p in alfa["projects"]) == [("SL Projekt Dwa", 3), ("SL Projekt Jeden", 3)]
    assert by["SL Beta"]["to_buy"] == 3
    assert "SL Gamma" not in by  # covered by stock
    assert by["SL Nieznany"]["to_buy"] == 2


def test_shelved_project_ignored_and_single_project_covered(server, shop):  # noqa: F811
    data, by = _lines(server, [shop["p1"]])
    assert "SL Alfa" not in by  # 3 <= 4
    assert shop["p3"] not in [p["id"] for p in data["projects"]]
    _, by_all = _lines(server)  # default: every active project with something missing
    assert by_all["SL Alfa"]["to_buy"] == 2


def test_tme_first_lcsc_second_and_unnumbered(server, shop):  # noqa: F811
    _, by = _lines(server, [shop["p1"], shop["p2"]])
    assert (by["SL Alfa"]["shop"], by["SL Alfa"]["tme"], by["SL Alfa"]["lcsc"]) == ("tme", "SL-ALFA-TME", "C111")
    assert (by["SL Beta"]["shop"], by["SL Beta"]["tme"], by["SL Beta"]["lcsc"]) == ("lcsc", "", "C222")
    assert by["SL Nieznany"]["shop"] == ""


def test_export_formats(server, shop):  # noqa: F811
    data, _ = _lines(server, [shop["p1"], shop["p2"]])
    ex = data["exports"]
    assert ex["tme"] == "SL-ALFA-TME;2"
    assert ex["lcsc"].splitlines() == ["LCSC Part Number,Quantity", "C222,3"]
    rows = list(csv.reader(io.StringIO(ex["csv"])))
    assert rows[0][:4] == ["Part", "Needed", "In stock", "To buy"] and len(rows) == 4
    text = ex["text"]
    assert "# TME\n2x SL Alfa (SL-ALFA-TME)" in text
    assert "# bez numeru w sklepie\n2x SL Nieznany" in text
    # the lines of the TME file never contain the part that goes to LCSC
    assert "C222" not in ex["tme"]


def test_screen_copy_download_and_phone(ldesk, lphone, shop, server):  # noqa: F811
    page = ldesk
    foreign = []
    page.on("request", lambda r: foreign.append(r.url) if not r.url.startswith(page.base[: page.base.index("/hub2")]) else None)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    _go(page, "#/shopping")
    page.wait_for_selector("[data-shop-line]")
    assert page.locator("input[data-shop-proj]").count() >= 2
    # untick project two: Alfa (3 <= 4) drops out of the list
    page.locator(f"input[data-shop-proj='{shop['p2']}']").uncheck()
    page.wait_for_function("() => ![...document.querySelectorAll('[data-shop-line] b')].some((b) => b.textContent === 'SL Alfa')")
    page.locator(f"input[data-shop-proj='{shop['p2']}']").check()
    page.wait_for_function("() => [...document.querySelectorAll('[data-shop-line] b')].some((b) => b.textContent === 'SL Alfa')")
    heads = page.locator(".shl.shh span").all_inner_texts()
    assert [h.lower() for h in heads[1:]] == ["potrzeba", "na stanie", "do kupienia", "tme", "lcsc", "sklep"]
    hx = page.locator(".shl.shh span").evaluate_all("(e) => e.map((x) => Math.round(x.getBoundingClientRect().left))")
    rx = page.locator("[data-shop-line]").first.locator(".shc").evaluate_all("(e) => e.map((x) => Math.round(x.getBoundingClientRect().left))")
    assert hx[1:] == rx
    assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('.content')).paddingBottom)") >= 100
    assert page.locator("#view .btn.pri").count() == 1
    page.locator("[data-act=shop-copy-tme]").click()
    page.wait_for_timeout(300)
    assert page.evaluate("navigator.clipboard.readText()") == "SL-ALFA-TME;2"
    page.locator("[data-act=shop-copy-lcsc]").click()
    page.wait_for_timeout(300)
    assert page.evaluate("navigator.clipboard.readText()").startswith("LCSC Part Number,Quantity")
    with page.expect_download() as dl:
        page.locator("[data-act=shop-csv]").click()
    assert dl.value.suggested_filename == "lista-zakupow.csv"
    assert foreign == [] and [w for w in page.writes if "/shopping" in w] == []
    # phone: stacked rows, no horizontal scroll, labels visible
    ph = lphone
    _go(ph, "#/shopping")
    ph.wait_for_selector("[data-shop-line]")
    assert ph.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert ph.locator("[data-shop-line] .shc .lbl").first.is_visible()
    assert not ph.locator(".shl.shh").is_visible()
