"""One place for a whole order in hub2 Add (P8.12a, docs/pudelko-projektu-hub2.md):

"The parcel came" asks one question (each line to its own place / one box for everything);
the shared place window lists project boxes first; one toast "N lines → K05" with Undo
(places and delivery back); the same window from the order card's "⋯" menu; Escape does nothing.
Real server from the fixtures, Chromium at 1440x900 and 390x844 (touch).
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.projects import ProjectBoard
from tests.test_hub2_stage3 import browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, ldesk, lphone  # noqa: F401

K05 = "K05 KARTON PROJEKTU IC-TESTER"


@pytest.fixture(scope="module")
def pbox(server):
    """A project box K05 linked to a project, the way the hub marks it."""
    made = _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": K05})
    box = made["created"]
    project = ProjectBoard(Path(server["hub_db"])).create("IC-Tester", state="building")
    _call(server, "POST", "/api/hub/project-boxes", {"box": box, "project": project["id"]})
    return {"box": box, "project": project["id"]}


@pytest.fixture
def order(server, pbox):
    """A fresh order on the way with three lines, each with its own box hint."""
    root = Path(server["hub_db"]).parent
    out: dict = {}

    async def make():
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        item = await queue.add_order(b"%PDF-1.4 x", suffix=".pdf", filename="Zam IC.pdf", delivery="in_transit")
        await ProposalStore(db).create(item.id, [
            ({"name": f"IC line {k}", "amount": 2, "category": "Czujniki", "box_hint": hint}, {})
            for k, hint in enumerate(("Karton S3", "Nowy karton A", "Nowy karton B"))
        ])
        out["id"] = item.id

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, make()).result()
    return out["id"]


def _watch(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # a resource of another host (no network in the sandbox) is not the page's error
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "ERR_NAME_NOT_RESOLVED" not in m.text else None)
    page.on("requestfailed", lambda r: errors.append(r.url) if r.url.startswith(page.base) else None)
    return errors


def _group(page, iid):
    _go(page, "#/add/orders")
    group = page.locator(f"#view section#order-{iid}")
    group.wait_for()
    return group


def _lines(server, iid):
    got = _call(server, "GET", f"/api/proposals?item_id={iid}&status=pending")["proposals"]
    return {p["payload"]["name"]: p["payload"].get("location") for p in got}


def _delivery(server, iid):
    return next(i for i in _call(server, "GET", "/api/intake?status=pending&limit=200")["items"] if i["id"] == iid)["delivery"]


def _until(page, check, what, seconds=15):
    """Poll a server-side condition (the page's own follow-up requests take longer under load)."""
    for _ in range(int(seconds * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"timed out waiting for: {what}")


def _chip_is(page, iid, text):
    page.wait_for_function(
        "([id, t]) => document.querySelector(`#order-${id} .chip`)?.textContent.trim() === t", arg=[iid, text], timeout=15000)


def _tap(page, loc):
    loc.click()
    page.wait_for_timeout(250)


def _ask(page, group):
    _tap(page, group.locator("[data-act=order-delivery]"))
    page.wait_for_selector("#sheet [data-act=order-arrive-each]")
    assert page.locator("#sheet .pick").count() == 2
    assert page.locator("#sheet .btn.pri").count() == 0
    assert page.locator("#sheet h2").inner_text() == "Gdzie leży paczka?"


def _window(page):
    page.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    page.wait_for_selector("#sheet #ch-place-list .pick")


def _full_flow(page, server, iid, errors):
    group = _group(page, iid)
    sent = []
    page.on("request", lambda r: sent.append((r.method, r.url, r.post_data)) if r.method != "GET" else None)
    assert _delivery(server, iid) == "in_transit"
    _ask(page, group)
    assert _delivery(server, iid) == "in_transit"  # asked, not marked
    _tap(page, page.locator("#sheet [data-act=order-arrive-box]"))
    _window(page)
    first = page.locator("#sheet #ch-place-list .pick").first
    assert "K05" in first.inner_text() and "projekt IC-Tester" in first.inner_text()
    _tap(page, first)
    page.wait_for_selector("#toast:not([hidden])")
    assert "3 pozycji → K05" in page.locator("#toast").inner_text()
    assert page.locator("#toast [data-act=undo-local]").count() == 1
    assert set(_lines(server, iid).values()) == {"K05"}
    assert _delivery(server, iid) == "arrived"
    paths = [u.split("/api/")[1] for m, u, _ in sent]
    assert paths.index(f"intake/{iid}/order-place") < paths.index(f"intake/{iid}/delivery")
    # every open line card shows the box
    page.wait_for_selector(f"#order-{iid} article.prop")
    cards = page.locator(f"#order-{iid} article.prop")
    page.wait_for_function("(id) => document.querySelectorAll(`#order-${id} article.prop`).length === 3", arg=iid)
    assert cards.count() == 3
    assert all("K05" in cards.nth(i).inner_text() for i in range(3))
    _chip_is(page, iid, "Przyszło")
    assert page.locator(f"#order-{iid} .chip").first.inner_text() == "Przyszło"
    # Undo: places and delivery come back
    _tap(page, page.locator("#toast [data-act=undo-local]"))
    _until(page, lambda: set(_lines(server, iid).values()) == {None} and _delivery(server, iid) == "in_transit",
           "undo restores the places and the delivery")
    assert set(_lines(server, iid).values()) == {None}
    assert _delivery(server, iid) == "in_transit"
    _chip_is(page, iid, "W drodze")
    assert page.locator(f"#order-{iid} .chip").first.inner_text() == "W drodze"
    assert errors == []


def test_orders_place_one_box_for_the_whole_order_then_undo_desktop(ldesk, server, order):
    errors = _watch(ldesk)
    _full_flow(ldesk, server, order, errors)


def test_orders_place_one_box_for_the_whole_order_then_undo_phone(lphone, server, order):
    errors = _watch(lphone)
    _full_flow(lphone, server, order, errors)
    assert lphone.evaluate("document.documentElement.scrollWidth") <= 390


def test_orders_place_each_line_to_its_own_place_only_marks_arrival(ldesk, server, order):
    errors = _watch(ldesk)
    group = _group(ldesk, order)
    sent = []
    ldesk.on("request", lambda r: sent.append((r.url.split("/api/")[-1], r.post_data)) if r.method == "POST" else None)
    _ask(ldesk, group)
    _tap(ldesk, ldesk.locator("#sheet [data-act=order-arrive-each]"))
    ldesk.wait_for_selector("#toast:not([hidden])")
    assert [(p, json.loads(b)) for p, b in sent] == [(f"intake/{order}/delivery", {"delivery": "arrived"})]
    assert _delivery(server, order) == "arrived"
    assert set(_lines(server, order).values()) == {None}
    assert errors == []


def test_orders_place_escape_does_nothing(ldesk, server, order):
    errors = _watch(ldesk)
    group = _group(ldesk, order)
    _ask(ldesk, group)
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_timeout(300)
    assert ldesk.evaluate("hub.state.sheet") is None
    _tap(ldesk, group.locator("[data-act=order-delivery]"))
    _tap(ldesk, ldesk.locator("#sheet [data-act=order-arrive-box]"))
    _window(ldesk)
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_timeout(300)
    assert ldesk.evaluate("hub.state.sheet") is None
    assert _delivery(server, order) == "in_transit"
    assert set(_lines(server, order).values()) == {None}
    assert errors == []


def test_orders_place_menu_entry_works_on_an_arrived_order_and_keeps_delivery(ldesk, server, order, pbox):
    errors = _watch(ldesk)
    _call(server, "POST", f"/api/intake/{order}/delivery", {"delivery": "arrived"})
    group = _group(ldesk, order)
    _tap(ldesk, group.locator(":scope > .row [data-act=menu-open]"))
    ldesk.wait_for_selector("#menu .menu")
    assert "Miejsce dla całego zamówienia…" in ldesk.locator("#menu .menu-item").all_inner_texts()
    _tap(ldesk, ldesk.locator("#menu [data-act=order-place]"))
    _window(ldesk)
    _tap(ldesk, ldesk.locator("#sheet #ch-place-list .pick").first)
    ldesk.wait_for_selector("#toast:not([hidden])")
    assert "3 pozycji → K05" in ldesk.locator("#toast").inner_text()
    assert set(_lines(server, order).values()) == {"K05"}
    assert _delivery(server, order) == "arrived"
    _tap(ldesk, ldesk.locator("#toast [data-act=undo-local]"))
    _until(ldesk, lambda: set(_lines(server, order).values()) == {None}, "undo restores the places")
    assert set(_lines(server, order).values()) == {None}
    assert _delivery(server, order) == "arrived"  # the menu entry never touched delivery
    assert errors == []


# The texts this piece added to hub2 (the key registry in test_hub2_ui.py).
ORDER_PLACE_TEXTS = (
    "add.order.where_title",
    "add.order.each_own",
    "add.order.one_box",
    "add.order.place_menu",
    "add.order.box_title",
    "add.order.place_toast",
    "add.order.project_of",
)
