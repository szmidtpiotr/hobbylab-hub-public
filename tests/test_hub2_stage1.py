"""Stage 1 of the hub2 rollout (P1.1-P1.8): shortcuts in daily work.

Two levels, like `test_issue74_review_ui`:

* static — the wiring is there (actions, endpoints, texts in both languages,
  the stylesheet rules of the visual fixes);
* browser — the screens really behave: a throw-away server on a free port with
  a small synthetic inventory (never a live one), driven by headless Chromium
  at 1440x900 and 390x844. Skipped when Chromium is not installed.
"""

import asyncio
import json
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

HUB = Path(__file__).resolve().parent.parent / "pwa" / "hub"
HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"


def _read(name: str) -> str:
    return (HUB2 / name).read_text(encoding="utf-8")


def _texts(code: str) -> dict:
    return json.loads((HUB2 / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


def _rules(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


# --- static: wiring ----------------------------------------------------------

NEW_TEXTS = [
    "card.put_back_one",
    "card.put_back",
    "card.mark_checked_next",
    "card.mark_checked_end",
    "card.checked_next",
    "card.checked_last",
    "card.strip_label",
    "card.strip_more",
    "find.list_off",
    "nav.add_waiting",
    "add.approve_put_print",
    "add.approve_put_print_tip",
    "add.box.same_as_prev",
]


def test_every_new_text_exists_in_polish_and_english():
    pl, en = _texts("pl"), _texts("en")
    for key in NEW_TEXTS:
        assert pl.get(key) and en.get(key), key
        # Same placeholders in both languages ({name}, {n}, {code}).
        assert set(re.findall(r"{(\w+)}", pl[key])) == set(
            re.findall(r"{(\w+)}", en[key])
        ), key


def test_put_back_is_wired_on_the_card_and_in_find():
    card, find = _read("card.js"), _read("find.js")
    assert "'/put-back'" in card and "'put-back':" in card
    assert 'data-act="put-back"' in card
    assert "/put-back`" in find and "'find-put-back':" in find
    assert 'data-act="find-put-back"' in find


def test_the_old_frontend_got_none_of_it():
    # pwa/hub is frozen: nothing of stage 1 may appear there.
    for path in HUB.glob("*"):
        if path.suffix in {".js", ".css", ".html"}:
            text = path.read_text(encoding="utf-8")
            assert "put-back" not in text and "qtick" not in text, path.name


def test_checked_goes_on_to_the_next_part_of_the_list():
    card, find = _read("card.js"), _read("find.js")
    assert "export function workingList" in find
    assert "workingList" in card and "nextInList" in card
    # Without a list the old behaviour stays: a plain write and a "Saved" toast.
    assert "write('POST', '', {checked: true}, t('card.saved'))" in card
    # Where the card was reached from is tracked on every address change.
    assert "state.fromFind" in _read("hub.js")


def test_phone_strip_chip_row_and_tab_count_exist():
    card, find, shell = _read("card.js"), _read("find.js"), _read("hub.js")
    assert 'class="cardstrip"' in card and "placeStrip" in card
    assert 'class="wlrow"' in find and 'data-act="list"' in find
    assert "tabct" in shell and "counts?.add_queue" in shell
    css = _rules(_read("hub.css"))
    assert re.search(r"\.cardstrip\{display:none\}", css)  # desk: hidden
    assert "position:sticky;top:var(--top-h" in css


def test_add_appears_once_on_the_phone():
    shell = _read("hub.js")
    more = re.search(r"const MORE_SHEET = \{.*?\n\};", shell, flags=re.S).group(0)
    assert "'#/add'" not in more
    # The bottom bar and the desktop rail still lead there.
    assert 'href="#/add"' in shell
    assert "href: '#/add'" in shell


def test_one_primary_button_when_the_place_is_known():
    add = _read("add.js")
    assert "function readyPlace" in add and "function propActions" in add
    assert "'prop-place-approve':" in add and "'prop-prev-box':" in add
    # The old separate approve actions are all still there.
    for name in ("prop-approve", "prop-approve-print", "prop-box"):
        assert f"'{name}':" in add
    # ... and the variants that are not the primary are items of the card's "⋯" menu (stage 3B)
    assert "MENUS['prop-more']" in add and "gated('prop-approve-print'" in add


def test_visual_fixes_are_in_the_stylesheet():
    css = _rules(_read("hub.css"))
    # (a) the checkbox label `.tick` never animates; the quantity tick is `.qtick`.
    assert not re.search(r"\.tick\{[^}]*animation", css)
    assert re.search(r"\.qtick\{animation:fx-qtick", css)
    assert "play(chip, 'qtick'" in _read("fx.js")
    # (b) the list is not dimmed while a request runs.
    assert not re.search(r"body\.busy [^{]*\.prow[^{]*\{[^}]*opacity", css)
    # (c) a long label wraps inside its button.
    assert re.search(r"\.btn\.multiline\{white-space:normal", css)
    # (stage 3B: the Recovery bar's "Suggest boxes" is one short label, so it no longer needs the wrapping class)
    assert "btn multiline" not in _read("recovery.js")


# --- browser: a throw-away server -------------------------------------------


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("stage1")

    async def seed():
        store = SqliteStore(root / "hub.db")
        await import_inventory(PartDbStore(sample()), store)
        category = (await store.list_categories())[0].id
        box = await store.create_location("Karton K", None)
        slot = await store.create_location("Kuweta 1", box.id)
        for i in range(4):
            part = await store.create_part(
                f"Testowy rezystor {i}", category, needs_review=True
            )
            await store.add_stock(
                part.id, amount=5 + i, accuracy=Accuracy.EXACT, location_id=slot.id
            )
        db = Database(root / "bom.db")
        db.migrate()
        queue = IntakeQueue(db, root / "photos")
        proposals = ProposalStore(db)
        for i in range(3):
            item = await queue.add_text(f"dioda {i}", kind="manual")
            if i == 0:
                await queue.set_location_hint(item.id, slot.code)
            await proposals.create(
                item.id,
                [
                    (
                        {
                            "name": f"Dioda testowa {i}",
                            "category": "Czujniki",
                            "amount": 5,
                        },
                        {},
                    )
                ],
            )
        return store, queue, slot.code

    # In a thread of its own: the browser fixture may already run a loop here.
    with ThreadPoolExecutor(max_workers=1) as pool:
        store, queue, slot_code = pool.submit(asyncio.run, seed()).result()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
                "BOM_DB_PATH": str(root / "bom.db"),
            }
        ),
        queue=queue,
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    srv = uvicorn.Server(config)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    assert srv.started
    yield {"base": f"http://127.0.0.1:{port}", "slot": slot_code}
    srv.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except Exception as exc:  # no browser installed
            pytest.skip(f"Chromium is not available: {exc}")
        yield chromium
        chromium.close()


@pytest.fixture
def desk(browser, server):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.base = server["base"] + "/hub2/"
    yield page
    context.close()


@pytest.fixture
def phone(browser, server):
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    page = context.new_page()
    page.base = server["base"] + "/hub2/"
    yield page
    context.close()


def _api(server, path):
    import urllib.request

    with urllib.request.urlopen(server["base"] + path) as response:  # noqa: S310
        return json.load(response)


def _hash(page) -> str:
    return page.url.split("#", 1)[1]


def _ids_to_check(server) -> list[int]:
    parts = _api(server, "/api/warsztat/snapshot")["parts"]
    return sorted(p["id"] for p in parts if p["chk"])


def test_checked_walks_the_list_and_returns_at_its_end(desk, server):
    todo = _ids_to_check(server)
    assert len(todo) >= 4
    desk.goto(desk.base + "#/find?list=check")
    desk.wait_for_selector(".prow")
    desk.locator(".prow a.nm").first.click()
    desk.wait_for_selector("[data-act=checked]")
    seen = [int(_hash(desk).rsplit("/", 1)[1])]
    for _ in range(len(todo) + 2):
        before = "#" + _hash(desk)
        desk.locator("[data-act=checked]").first.click()
        desk.wait_for_function("(prev) => location.hash !== prev", arg=before)
        desk.wait_for_timeout(150)
        if not _hash(desk).startswith("/part/"):
            break
        seen.append(int(_hash(desk).rsplit("/", 1)[1]))
    # Every part of the list was visited once, in the order of the list, and the
    # end of the list returned to Find (the list filter is still on).
    assert sorted(seen) == todo and len(seen) == len(set(seen))
    assert _hash(desk).startswith("/find") and "list=check" in _hash(desk)
    assert _ids_to_check(server) == []
    assert desk.locator("#toast [data-act=undo-batch]").count() == 1


def test_checked_without_a_list_stays_on_the_card(desk, server):
    part = _api(server, "/api/warsztat/snapshot")["parts"][0]["id"]
    _api_post(server, f"/api/warsztat/parts/{part}", {"checked": False})
    desk.goto(desk.base + f"#/part/{part}")
    desk.wait_for_selector("[data-act=checked]")
    desk.locator("[data-act=checked]").click()
    desk.wait_for_timeout(500)
    assert _hash(desk) == f"/part/{part}"


def _api_post(server, path, body=None):
    import urllib.request

    request = urllib.request.Request(  # noqa: S310
        server["base"] + path,
        data=json.dumps(body).encode() if body is not None else b"",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)


def test_put_back_on_the_card_and_the_find_top_hit(desk, server):
    part = next(
        p
        for p in _api(server, "/api/warsztat/snapshot")["parts"]
        if p["name"] == "Testowy rezystor 1"
    )
    before = part["q"]["n"]
    desk.goto(desk.base + "#/find?q=Testowy rezystor 1")
    desk.wait_for_selector("[data-act=find-put-back]")
    desk.locator("[data-act=find-put-back]").click()
    desk.wait_for_selector("#toast [data-act=undo-batch]")
    assert (
        _api(server, f"/api/warsztat/parts/{part['id']}")["row"]["q"]["n"] == before + 1
    )
    desk.goto(desk.base + f"#/part/{part['id']}")
    desk.wait_for_selector("[data-act=put-back]")
    desk.locator("[data-act=put-back]").click()
    desk.wait_for_timeout(500)
    assert (
        _api(server, f"/api/warsztat/parts/{part['id']}")["row"]["q"]["n"] == before + 2
    )
    # An approximate amount offers neither button (the same rule as taking).
    desk.goto(desk.base + "#/part/127")
    desk.wait_for_selector("[data-k=qty]")
    assert desk.locator("[data-act=put-back], [data-act=take]").count() == 0


def test_phone_card_strip_stays_under_the_top_bar(phone, server):
    phone.goto(phone.base + "#/part/126")
    phone.wait_for_selector(".cardstrip")
    assert phone.locator(".cardstrip [data-act=take]").is_visible()
    phone.evaluate("window.scrollTo(0, 900)")
    phone.wait_for_timeout(200)
    top, bar = phone.evaluate(
        "[document.querySelector('.cardstrip').getBoundingClientRect().top,"
        " document.getElementById('top').getBoundingClientRect().bottom]"
    )
    assert abs(top - bar) <= 1


def test_desktop_card_has_no_strip(desk, server):
    desk.goto(desk.base + "#/part/126")
    desk.wait_for_selector(".pcard")
    assert not desk.locator(".cardstrip").is_visible()


def test_phone_find_has_working_list_chips(phone, server):
    phone.goto(phone.base + "#/find")
    phone.wait_for_selector(".wlrow")
    chips = phone.locator(".wlrow .wlchip")
    assert chips.count() == 6
    chips.nth(1).tap()
    phone.wait_for_timeout(300)
    assert "list=check" in _hash(phone)
    assert phone.locator(".wlrow .wlchip.on").count() == 1
    # The same chip turns it off again.
    phone.locator(".wlrow .wlchip.on").tap()
    phone.wait_for_timeout(300)
    assert "list=" not in _hash(phone)
    # The lists stay in the filters sheet too.
    phone.locator("[data-act=find-filters]").tap()
    phone.wait_for_selector("#sheet .lists .wl")
    assert phone.locator("#sheet .lists .wl").count() == 6


def test_phone_add_tab_counts_the_queue_and_more_has_no_second_entry(phone, server):
    waiting = _api(server, "/api/hub/status")["counts"]["add_queue"]
    assert waiting >= 3
    phone.goto(phone.base + "#/find")
    phone.wait_for_selector(".tab.add")
    assert phone.locator(".tab.add .tabct").inner_text().strip() == str(waiting)
    phone.locator(".tab[data-act=more-menu]").tap()
    phone.wait_for_selector("#sheet .pick")
    hrefs = phone.locator("#sheet .pick").evaluate_all(
        "els => els.map(e => e.getAttribute('href'))"
    )
    assert "#/add" not in hrefs


def test_one_primary_button_and_same_box_as_last_time(desk, server):
    desk.goto(desk.base + "#/add")
    desk.wait_for_selector(".prop")
    desk.wait_for_timeout(500)
    cards = desk.locator(".prop")

    def card(name):
        return cards.filter(has=desk.locator("h3", has_text=name))

    placed = card("Dioda testowa 0")  # its place is chosen
    assert placed.locator("[data-act=prop-place-approve].pri").count() == 1
    # P5.8: the variant without the label ("Zatwierdź i włóż") and "Zatwierdź bez miejsca" are items
    # of the card's menu, not a second button; the plain "Zatwierdź" is gone from a card with a place
    assert placed.locator("[data-act=prop-approve]").count() == 0
    placed.locator("[data-act=menu-open]").first.click()
    desk.wait_for_selector("#menu [data-act=prop-put]")
    assert desk.locator("#menu [data-act=prop-approve-bare]").count() == 1
    assert desk.locator("#menu [data-act=prop-approve]").count() == 0
    desk.keyboard.press("Escape")
    # No place yet: the plain approve stays primary, and no "same as last time".
    bare = card("Dioda testowa 1")
    assert bare.locator("[data-act=prop-approve].pri").count() == 1
    assert bare.locator("[data-act=prop-place-approve]").count() == 0
    assert bare.locator("[data-act=prop-prev-box]").count() == 0
    # Approve the first one: the part goes into its box.
    placed.locator("[data-act=prop-place-approve]").click()
    made = None
    for _ in range(50):
        parts = _api(server, "/api/warsztat/snapshot")["parts"]
        made = next((p for p in parts if p["name"] == "Dioda testowa 0"), None)
        if made:
            break
        desk.wait_for_timeout(100)
    assert made and made["locs"]
    # The next card offers the box of the previous approval in one tap ...
    desk.wait_for_selector("[data-act=prop-prev-box]")
    bare = card("Dioda testowa 1")
    bare.locator("[data-act=prop-prev-box]").click()
    # ... and with a place chosen it gets the one primary button too.
    desk.wait_for_selector(
        ".prop:has(h3:has-text('Dioda testowa 1')) [data-act=prop-place-approve]"
    )
