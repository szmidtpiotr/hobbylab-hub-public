"""Stage 3 of the hub2 rollout: one section per item (P3.x).

Two levels, like `test_hub2_stage1`:

* static — the wiring is there (texts in both languages, markers, helpers);
* browser — the screens really behave: a throw-away server on a free port with
  a small synthetic inventory (never a live one), driven by headless Chromium
  at 1440x900 (`desk`) and 390x844 with touch (`phone`). Skipped when Chromium
  is not installed.

Every page fixture records the writes the page sends (`page.writes`) and fails
the test when a browser dialog (confirm/alert/prompt) appears.
"""

import asyncio
import json
import os
import re
import socket
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from tests.route_util import fetch_route

from bom_agent import contents
from bom_agent import recovery as rec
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

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"


def _read(name: str) -> str:
    return (HUB2 / name).read_text(encoding="utf-8")


def _texts(code: str) -> dict:
    return json.loads((HUB2 / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


# --- the throw-away server and the pages -------------------------------------


def _jpeg() -> bytes:
    """A small real photo for an Add-queue item."""
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 120, 40)).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("stage3")

    extra: dict = {}

    async def seed():
        store = SqliteStore(root / "hub.db")
        await import_inventory(PartDbStore(sample()), store)
        category = (await store.list_categories())[0].id
        box = await store.create_location("Karton S3", None)
        slot = await store.create_location("Kuweta S3", box.id)
        parts = []
        for i in range(3):
            part = await store.create_part(f"Etap trzy opornik {i}", category)
            await store.add_stock(
                part.id, amount=5, accuracy=Accuracy.EXACT, location_id=slot.id
            )
            parts.append(part.id)
        db = Database(root / "bom.db")
        db.migrate()
        queue = IntakeQueue(db, root / "photos")
        item = await queue.add_photo(_jpeg())
        # P3.2: two parts that lie in no box (Sort mode, the box's own search),
        # and three Add-queue items with the assistant's proposals (a known box,
        # a box that does not exist yet, two proposals on one photo).
        for i in range(2):
            loose = await store.create_part(f"Truncation test part {i}", category)
            await store.add_stock(
                loose.id, amount=3, accuracy=Accuracy.EXACT, location_id=None
            )
        proposals = ProposalStore(db)
        for hint, count in (("Karton S3", 1), ("Nowy karton P32", 1), ("Karton S3", 2)):
            shot = await queue.add_photo(_jpeg())
            await queue.set_box_hint(shot.id, hint)
            await proposals.create(
                shot.id,
                [
                    (
                        {
                            "name": f"P32 proposal {hint} {k}",
                            "amount": 5,
                            "category": "Czujniki",
                            "box_hint": hint,
                        },
                        {},
                    )
                    for k in range(count)
                ],
            )
        # P3.4: a part put away today (the Add "done" list), a thing with a part
        # mounted inside it, a resistor
        # the assembly file asks for.
        made = await store.create_part("P34 done part", category)
        await store.add_stock(
            made.id, amount=4, accuracy=Accuracy.EXACT, location_id=slot.id
        )
        shot = await queue.add_photo(_jpeg())
        await queue.commit(
            shot.id,
            result=[{"name": "P34 done part"}],
            partdb_refs=[f"/api/hub/parts/{made.id}"],
        )
        host = await store.create_part("P34 host thing", category)
        inner = await store.create_part("P34 inner part", category)
        await contents.mount(store, inner.id, host.id, amount=None)
        resistor = await store.create_part("Rezystor 330 Ω", category)
        await store.add_stock(
            resistor.id, amount=20, accuracy=Accuracy.EXACT, location_id=slot.id
        )
        series_part = await store.create_part("P34 series part", category)
        boxpart = await store.create_part("P34 box part", category)
        await store.add_stock(
            boxpart.id, amount=6, accuracy=Accuracy.EXACT, location_id=slot.id
        )
        # an Add proposal that merges into a part we have ("You have it: …")
        merge_shot = await queue.add_photo(_jpeg())
        await proposals.create(
            merge_shot.id,
            [
                (
                    {"name": "P34 merge proposal", "amount": 3, "category": "Czujniki"},
                    {
                        "action": "merge",
                        "existing": {
                            "name": "P34 box part",
                            "iri": f"/api/hub/parts/{boxpart.id}",
                        },
                    },
                )
            ],
        )
        extra.update(
            boxpart=boxpart.id,
            series_part=series_part.id,
            slot=slot.id,
            done=made.id,
            host=host.id,
            inner=inner.id,
            resistor=resistor.id,
        )
        return store, queue, box.id, parts, item.id

    # In a thread of its own: the browser fixture may already run a loop here.
    with ThreadPoolExecutor(max_workers=1) as pool:
        store, queue, box_id, parts, item = pool.submit(asyncio.run, seed()).result()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
                "BOM_DB_PATH": str(root / "bom.db"),
                "MEDIA_DIR": str(root / "media"),
            }
        ),
        queue=queue,
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    assert srv.started
    yield {
        "base": f"http://127.0.0.1:{port}",
        "box": box_id,
        "parts": parts,
        "item": item,
        "hub_db": store.path,
        **extra,
    }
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


def _page(browser, server, **options):
    context = browser.new_context(**options)
    page = context.new_page()
    page.base = server["base"] + "/hub2/"
    page.writes = []
    page.dialogs = []
    page.on(
        "request",
        lambda r: (
            page.writes.append(f"{r.method} {r.url}") if r.method != "GET" else None
        ),
    )

    def dialog(d):
        page.dialogs.append(f"{d.type}: {d.message}")
        d.dismiss()

    page.on("dialog", dialog)
    return context, page


@pytest.fixture
def desk(browser, server):
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    yield page
    context.close()
    assert page.dialogs == []  # never window.confirm / alert / prompt


@pytest.fixture
def phone(browser, server):
    context, page = _page(
        browser,
        server,
        viewport={"width": 390, "height": 844},
        has_touch=True,
        is_mobile=True,
    )
    yield page
    context.close()
    assert page.dialogs == []


def _api(server, path):
    with urllib.request.urlopen(server["base"] + path) as response:  # noqa: S310
        return json.load(response)


def _card_menu(page, act, scope="#view"):
    """Open the card's "⋯" menu and return the locator of its item `act`."""
    page.wait_for_selector(f"{scope} .ptoolbar [data-act=menu-open]")
    page.locator(f"{scope} .ptoolbar [data-act=menu-open]").first.click()
    page.wait_for_selector("#menu .menu")
    return page.locator(f"#menu [data-act={act}]")


def _hash(page) -> str:
    return page.url.split("#", 1)[1] if "#" in page.url else ""


# --- P3.3 — typed text is never lost silently --------------------------------

# The texts each item adds to hub2 (test_hub2_ui checks that only these are new).
NEW_TEXTS = [
    "sheet.discard_q",
    "sheet.discard_body",
    "sheet.discard_nav",
    "sheet.discard_yes",
    "sheet.discard_no",
    # P3.1 — one deletion rule
    "common.tap_again_approve",
    "common.tap_again_add_box",
    "set.sec.deleted",
    "tst.confirm_title",
    "tst.confirm_memsize",
    "tst.confirm_flash",
    # P3.2 — one word for one thing
    "proj.add",
    "set.sec.add",
    # P3.4 — a name opens the card, the rest of the row the pop-up
    "a11y.part_peek",
    # P3.5 — one back
    "common.back",
    "common.back_page",
]

BAR = "#sheet .sheet > .discard"
FIELDS_NAME = "#sheet form[data-form=fields] [name=name]"


def test_p33_texts_exist_in_both_languages():
    pl, en = _texts("pl"), _texts("en")
    for key in NEW_TEXTS:
        assert pl.get(key) and en.get(key), key
    assert pl["sheet.discard_q"] == "Odrzucić zmiany?"
    assert pl["sheet.discard_yes"] == "Odrzuć zmiany"
    assert pl["sheet.discard_no"] == "Wróć do edycji"


def test_p33_history_index_is_kept_by_every_replace_state():
    # hub.js is the only writer of the index; everybody else passes the state on.
    for name in ("outbox-hub.js", "units.js", "find.js"):
        for call in re.findall(r"history\.replaceState\(([^,]*),", _read(name)):
            assert call.strip() == "history.state", (name, call)
    shell = _read("hub.js")
    assert "history.replaceState({...(history.state || {}), i}, '')" in shell
    assert "export const navIndex" in _read("core.js")
    # No browser dialog in the new code paths.
    assert "window.confirm" not in shell


def test_p33_search_and_confirmation_fields_are_marked_not_data():
    # box, merge and contents search share one window now (P4.3): one field, marked once
    assert 'data-choose="part" data-nodirty' in _read("choose-part.js")
    assert 'id="order-find" data-nodirty' in _read("add.js")
    # the category window (P4.4) and the place window (P4.5) have their own marked fields
    assert 'data-choose="cat" data-nodirty' in _read("choose-cat.js")
    assert 'data-choose="place" data-nodirty' in _read("choose-place.js")
    assert 'name="confirm" type="text" value="" data-nodirty' in _read("card.js")
    assert 'name="confirm" data-nodirty' in _read("projects.js")
    assert "<select data-pkg data-nodirty" in _read("find.js")
    assert "<select data-sort data-nodirty" in _read("find.js")


def _open_fields(page, server, part=None):
    part = part or server["parts"][0]
    if _hash(page) != f"/part/{part}":
        page.goto(page.base + f"#/part/{part}")
    page.wait_for_selector("[data-act=fields]")
    page.locator("[data-act=fields]").first.click()
    page.wait_for_selector(FIELDS_NAME)
    return page.locator(FIELDS_NAME)


def _scrim(page):
    # A tap outside the sheet, on the dimmed page.
    page.mouse.click(12, 450)


def _closed(page):
    page.wait_for_function("document.getElementById('sheet').hidden")


def _bar_shown(page):
    page.wait_for_selector(BAR)
    # The safe choice has the focus, the question is announced.
    assert page.evaluate("document.activeElement.dataset.act") == "sheet-keep"
    assert page.locator(BAR).get_attribute("role") == "alertdialog"
    assert page.locator(BAR).is_visible()


def _keep(page):
    page.locator(f"{BAR} [data-act=sheet-keep]").click()
    page.wait_for_selector(BAR, state="detached")


def _writes(page):
    return [w for w in page.writes if "/api/" in w and "/api/hub/status" not in w]


def test_p33_untouched_sheets_close_at_once(desk, server):
    # A form sheet nobody typed in: the scrim, the "x" and Escape close it.
    for close in ("scrim", "x", "escape"):
        _open_fields(desk, server)
        if close == "scrim":
            _scrim(desk)
        elif close == "x":
            desk.locator("#sheet .sheet > .x").click()
        else:
            desk.keyboard.press("Escape")
        _closed(desk)
    # A search inside a sheet is not data: the category list closes with a filter typed.
    desk.locator("[data-act=card-cat-pick]").first.click()
    desk.wait_for_selector("#sheet #ch-cat-q")
    desk.locator("#sheet #ch-cat-q").fill("rez")
    desk.keyboard.press("Escape")
    _closed(desk)
    # A typed confirmation word is not data either.
    desk.evaluate("window.hub.state.sheet = {kind: 'delete-part'}; window.hub.render()")
    desk.wait_for_selector("#sheet [name=confirm]")
    desk.locator("#sheet [name=confirm]").fill("usuń")
    _scrim(desk)
    _closed(desk)
    # Typed and typed back: no change, no question.
    name = _open_fields(desk, server)
    was = name.input_value()
    name.fill(was + " zmiana")
    name.fill(was)
    desk.keyboard.press("Escape")
    _closed(desk)
    assert desk.locator(BAR).count() == 0
    assert _writes(desk) == []


def test_p33_typed_fields_sheet_asks_on_scrim_x_and_escape(desk, server):
    part = server["parts"][0]
    name = _open_fields(desk, server)
    was = name.input_value()
    name.fill(was + " nowa")
    notes = desk.locator("#sheet form[data-form=fields] [name=notes]")
    notes.fill("notatka w toku")
    name.click()
    desk.keyboard.press("End")
    for attempt in ("scrim", "x", "escape"):
        if attempt == "scrim":
            _scrim(desk)
        elif attempt == "x":
            desk.locator("#sheet .sheet > .x").click(force=True)
        else:
            desk.locator(FIELDS_NAME).focus()
            desk.keyboard.press("Escape")
        _bar_shown(desk)
        assert _hash(desk) == f"/part/{part}"
        # A second tap outside does not discard; Escape keeps editing.
        _scrim(desk)
        assert desk.locator(BAR).count() == 1
        desk.keyboard.press("Escape")
        desk.wait_for_selector(BAR, state="detached")
        # Everything typed is still there, and the focus is back in the field.
        assert desk.locator(FIELDS_NAME).input_value() == was + " nowa"
        assert notes.input_value() == "notatka w toku"
        assert desk.evaluate("document.activeElement.name") == "name"
    # "Keep editing" by its button, then "Discard changes" closes.
    _scrim(desk)
    _bar_shown(desk)
    _keep(desk)
    assert desk.evaluate("document.activeElement.name") == "name"
    _scrim(desk)
    desk.locator(f"{BAR} [data-act=sheet-discard]").click()
    _closed(desk)
    assert _writes(desk) == []
    assert _api(server, f"/api/warsztat/parts/{part}")["row"]["name"] == was


def test_p33_cancel_closes_at_once_and_save_closes_and_writes(desk, server):
    part = server["parts"][1]
    name = _open_fields(desk, server, part)
    name.fill("Przemianowany opornik")
    desk.locator("#sheet form[data-form=fields] [data-act=sheet-close]").click()
    _closed(desk)
    assert desk.locator(BAR).count() == 0
    name = _open_fields(desk, server, part)
    name.fill("Przemianowany opornik")
    desk.locator("#sheet form[data-form=fields] [type=submit]").click()
    _closed(desk)
    assert desk.locator(BAR).count() == 0
    assert (
        _api(server, f"/api/warsztat/parts/{part}")["row"]["name"]
        == "Przemianowany opornik"
    )


def _open_rename(page, server):
    page.wait_for_selector("[data-act=box-rename]")
    page.locator("[data-act=box-rename]").first.click()
    field = page.locator("#sheet form[data-form=box-name] [name=name]")
    field.wait_for()
    return field


def test_p33_route_change_by_code_is_held_and_repeated_after_discard(desk, server):
    box = server["box"]
    desk.goto(desk.base + f"#/box/{box}")
    field = _open_rename(desk, server)
    was = field.input_value()
    field.fill("Karton po zmianie")
    index = desk.evaluate("history.state.i")
    desk.evaluate("location.hash = '#/boxes'")
    _bar_shown(desk)
    # The address went back to the box, the page behind did not change.
    desk.wait_for_function(f"location.hash === '#/box/{box}'")
    assert desk.evaluate("history.state.i") == index
    assert desk.locator("#view [data-act=box-rename]").count() == 1
    _keep(desk)
    assert field.input_value() == "Karton po zmianie"
    # A link inside the page (here: set by code again), then "Discard changes".
    desk.evaluate("location.hash = '#/boxes'")
    _bar_shown(desk)
    desk.locator(f"{BAR} [data-act=sheet-discard]").click()
    desk.wait_for_function("location.hash === '#/boxes'")
    _closed(desk)
    assert desk.evaluate("history.state.i") == index + 1
    assert _writes(desk) == []
    names = {
        b["id"]: b["name"] for b in _api(server, "/api/warsztat/snapshot")["boxes"]
    }
    assert names[box] == was


def test_p33_browser_back_is_held_and_repeated_after_discard(desk, server):
    box = server["box"]
    desk.goto(desk.base + "#/find")
    desk.wait_for_selector("#view")
    desk.evaluate(f"location.hash = '#/box/{box}'")
    field = _open_rename(desk, server)
    field.fill("Karton z Wstecz")
    index = desk.evaluate("history.state.i")
    assert index >= 1
    desk.go_back(wait_until="commit")
    _bar_shown(desk)
    desk.wait_for_function(f"location.hash === '#/box/{box}'")
    assert desk.evaluate("history.state.i") == index
    _keep(desk)
    assert field.input_value() == "Karton z Wstecz"
    # Back again, this time discard: the browser goes back to Find.
    desk.go_back(wait_until="commit")
    _bar_shown(desk)
    desk.wait_for_function(f"location.hash === '#/box/{box}'")
    desk.locator(f"{BAR} [data-act=sheet-discard]").click()
    desk.wait_for_function("location.hash.startsWith('#/find')")
    _closed(desk)
    assert desk.evaluate("history.state.i") == index - 1
    assert _writes(desk) == []


def test_p33_saving_then_navigating_asks_nothing(desk, server):
    # "New box" (the creator — the only way since P4.6) saves and opens the new
    # box's page: no question on the way.
    desk.goto(desk.base + "#/boxes")
    desk.wait_for_function("window.hub && window.hub.state.snap")
    desk.locator("#view [data-act=box-wizard][data-v='']").first.click()
    field = desk.locator("#sheet form[data-form=wiz-size] [name=name]")
    field.wait_for()
    field.fill("Karton zapisany")
    desk.fill("#sheet [data-form=wiz-size] [name=rows]", "1")
    desk.fill("#sheet [data-form=wiz-size] [name=cols]", "1")
    desk.locator("#sheet form[data-form=wiz-size] [type=submit]").click()
    desk.locator("#sheet [data-act=wiz-save]").click()
    desk.wait_for_function("/^#\\/box\\/\\d+/.test(location.hash)")
    _closed(desk)
    assert desk.locator(BAR).count() == 0
    assert any("/api/hub/boxes/layout" in w for w in _writes(desk))


def _open_peek(page, server, part):
    page.goto(page.base + "#/find?q=" + "Etap trzy opornik")
    page.wait_for_selector(f".prow-q[data-v='{part}']")
    page.locator(f".prow-q[data-v='{part}']").click()
    page.wait_for_selector("#sheet #qn")
    # The box suggestion and the card arrive after the pop-up opens and redraw
    # it; typing starts once it is settled (a number field has no caret to restore).
    page.wait_for_load_state("networkidle")
    return page.locator("#sheet #qn")


def test_p33_part_popup_quantity_asks_and_survives_a_background_redraw(desk, server):
    part = server["parts"][2]
    qn = _open_peek(desk, server, part)
    stored = qn.input_value()
    qn.fill("42")
    _scrim(desk)
    _bar_shown(desk)
    _keep(desk)
    assert qn.input_value() == "42"
    # The card arrives again from the server (a job finished): a new key, the
    # pop-up is redrawn, the typed amount stays and is still a change.
    desk.evaluate(
        "() => { const s = window.hub.state; s.card = {...s.card, what: (s.card.what || '') + ' (nowe)'}; window.hub.render(); }"
    )
    desk.wait_for_function(
        "document.querySelector('#sheet .peekcard').textContent.includes('(nowe)')"
    )
    assert desk.locator("#sheet #qn").input_value() == "42"
    desk.keyboard.press("Escape")
    _bar_shown(desk)
    # A background redraw while the question is shown keeps the question.
    desk.evaluate(
        "() => { const s = window.hub.state; s.card = {...s.card, what: (s.card.what || '') + '!'}; window.hub.render(); }"
    )
    desk.wait_for_function(
        "document.querySelector('#sheet .peekcard').textContent.includes('(nowe)!')"
    )
    assert desk.locator(BAR).count() == 1
    _keep(desk)
    assert desk.locator("#sheet #qn").input_value() == "42"
    # The server changed the amount meanwhile: its value wins over the typing.
    desk.evaluate(
        "() => { const s = window.hub.state; s.card = {...s.card, row: {...s.card.row, q: {...s.card.row.q, n: 9}}}; window.hub.render(); }"
    )
    desk.wait_for_function("document.querySelector('#sheet #qn').defaultValue === '9'")
    assert desk.locator("#sheet #qn").input_value() == "9"
    desk.keyboard.press("Escape")
    _closed(desk)
    # Another kind of amount (stage 5: a radio of the shared quantity control) draws
    # nothing: the typed number stays, and the kind is a change of its own too.
    qn = _open_peek(desk, server, part)
    qn.fill("77")
    desk.locator("#sheet [data-k=qty] label.segopt:has(input[value=approx])").click()
    assert desk.locator("#sheet [data-k=qty] input[name=qkind][value=approx]").is_checked()
    assert desk.locator("#sheet #qn").input_value() == "77"
    qn.fill(stored)
    desk.keyboard.press("Escape")
    _bar_shown(desk)
    desk.locator(f"{BAR} [data-act=sheet-discard]").click()
    _closed(desk)
    assert _writes(desk) == []


def test_p33_link_from_the_popup_asks_when_an_amount_is_typed(desk, server):
    part = server["parts"][2]
    qn = _open_peek(desk, server, part)
    qn.fill("13")
    start = _hash(desk)
    desk.locator("#sheet a.ptitle").first.click()
    _bar_shown(desk)
    desk.wait_for_function("(h) => location.hash === '#' + h", arg=start)
    _keep(desk)
    assert desk.locator("#sheet #qn").input_value() == "13"
    desk.locator("#sheet a.ptitle").first.click()
    _bar_shown(desk)
    desk.locator(f"{BAR} [data-act=sheet-discard]").click()
    desk.wait_for_function(f"location.hash === '#/part/{part}'")
    _closed(desk)
    assert _writes(desk) == []


def _pull_down(page):
    """A real finger drag from the sheet's handle down the screen."""
    handle = page.locator("#sheet .sheet .hd").bounding_box()
    x, y = handle["x"] + handle["width"] / 2, handle["y"] + 2
    cdp = page.context.new_cdp_session(page)

    def touch(kind, ty):
        points = [] if kind == "touchEnd" else [{"x": x, "y": ty}]
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    touch("touchStart", y)
    for step in range(1, 9):
        touch("touchMove", y + step * 30)
    touch("touchEnd", y + 240)
    cdp.detach()


def test_p33_phone_pull_down_closes_untouched_and_asks_when_typed(phone, server):
    box = server["box"]
    phone.goto(phone.base + f"#/box/{box}")
    field = _open_rename(phone, server)
    _pull_down(phone)
    _closed(phone)
    field = _open_rename(phone, server)
    field.fill("Karton z telefonu")
    _pull_down(phone)
    _bar_shown(phone)
    # The bar sits inside the sheet at its top, whole on the phone screen.
    bar = phone.locator(BAR).bounding_box()
    sheet = phone.locator("#sheet .sheet").bounding_box()
    assert bar["y"] >= sheet["y"] - 1 and bar["y"] + bar["height"] <= 844
    assert bar["x"] >= 0 and bar["x"] + bar["width"] <= 391
    # A second pull does not discard either.
    _pull_down(phone)
    assert phone.locator(BAR).count() == 1
    phone.locator(f"{BAR} [data-act=sheet-keep]").tap()
    phone.wait_for_selector(BAR, state="detached")
    assert field.input_value() == "Karton z telefonu"
    _pull_down(phone)
    _bar_shown(phone)
    phone.locator(f"{BAR} [data-act=sheet-discard]").tap()
    _closed(phone)
    assert _writes(phone) == []


def test_p33_item_sheet_keeps_typing_over_the_note_toggle_and_a_status_redraw(
    desk, server
):
    item = server["item"]
    desk.goto(desk.base + f"#/add/item/{item}")
    qty = desk.locator("#sheet form[data-form=thing-qty] [name=n]")  # (stage 5: the shared quantity control)
    qty.wait_for()
    desk.wait_for_load_state("networkidle")
    qty.fill("4")
    # Opening the note editor redraws the sheet: the typed amount stays.
    desk.locator("#sheet [data-act=thing-note][data-v='1']").click()
    note = desk.locator("#sheet form[data-form=thing-note] textarea")
    note.wait_for()
    assert qty.input_value() == "4"
    note.fill("dwie sztuki w torebce")
    # The 60-second status check redraws the item sheet (as `loadStatus` does).
    desk.evaluate(
        "document.getElementById('sheet').dataset.kind = ''; window.hub.render()"
    )
    desk.wait_for_function(
        "document.querySelector('#sheet form[data-form=thing-note] textarea')"
    )
    assert qty.input_value() == "4"
    assert note.input_value() == "dwie sztuki w torebce"
    # Cancel of the note editor drops the note on purpose, the amount stays.
    desk.locator(
        "#sheet form[data-form=thing-note] [data-act=thing-note][data-v='0']"
    ).click()
    desk.wait_for_selector("#sheet form[data-form=thing-note]", state="detached")
    assert qty.input_value() == "4"
    desk.keyboard.press("Escape")
    _bar_shown(desk)
    desk.locator(f"{BAR} [data-act=sheet-discard]").click()
    _closed(desk)
    assert _writes(desk) == []


# --- P3.1 — one deletion rule, by reversibility -------------------------------
#
#  (a) in the history -> at once, with an "Undo" toast;
#  (b) not undoable, small -> a second tap on the same button (`confirmTap`);
#  (c) not undoable, large -> the type-the-word sheet (delete-part, proj-delete, restore);
#  (d) a device action -> a sheet in the app that says what happens.

ARMED = "armed"


def _code(name: str) -> str:
    """The source of a hub2 module without comments (strings kept)."""
    return re.sub(r"(?m)(^|\s)//[^\n]*|/\*[\s\S]*?\*/", " ", _read(name))


def test_p31_no_browser_dialog_is_left_in_hub2():
    call = re.compile(r"(?<![\w.$])(?:window\.)?(?:confirm|alert|prompt)\s*\(")
    for path in sorted(HUB2.glob("*.js")):
        assert not call.search(_code(path.name)), path.name
    # the shared helper is the way (and it does not match the pattern above)
    assert "export function confirmTap(el, opts = {})" in _read("core.js")
    assert not call.search("confirmTap(el)")


def test_p31_every_file_that_calls_the_shared_helpers_imports_them():
    for path in sorted(HUB2.glob("*.js")):
        if path.name == "core.js":
            continue
        source = _code(path.name)
        imported = " ".join(
            re.findall(r"import\s*\{([^}]*)\}\s*from\s*'./core.js'", source)
        )
        for name in ("confirmTap", "disarm", "undoToast"):
            if re.search(rf"(?<![\w.$]){name}\(", source):
                assert re.search(rf"\b{name}\b", imported), (path.name, name)


def test_p31_the_private_armed_copies_are_gone():
    everything = "\n".join(_code(p.name) for p in HUB2.glob("*.js"))
    for gone in ("emptyArmed", "removeArmed", "md.forget"):
        assert gone not in everything, gone
    # every one of them now asks through the shared helper
    for name, act in (
        ("cam-photos.js", "cam-trash-empty"),
        ("cam-recovery.js", "rec2-remove"),
        ("cam-settings.js", "cs-remove"),
        ("modules.js", "bench-forget"),
    ):
        source = _code(name)
        assert re.search(rf"'{act}':[^\n]*\n?[^\n]*confirmTap\(", source), act


def test_p31_removed_confirm_sheets_and_their_buttons_are_gone():
    add, units = _code("add.js"), _code("units.js")
    for gone in (
        "'item-delete-yes'",
        "'q-delete-many-yes'",
        "'q-delete-many':",
        "'item-delete': ()",
    ):
        assert gone not in add, gone
    for gone in (
        "unit-delete-yes",
        "unit-m-delete-yes",
        "'unit-delete': ()",
        "'unit-m-delete': (",
    ):
        assert gone not in units, gone
    # the two reject sheets stay: they collect the reason the assistant reads
    assert "'prop-reject':" in add and "'prop-reject-many':" in add


def test_p31_the_ai_key_form_cannot_delete_the_key_with_enter():
    source = _code("settings.js")
    assert 'name="clear"' not in source and "submitter" not in source
    assert 'type="button" data-act="ai-key-clear"' in source


def test_p31_texts_exist_in_both_languages_with_the_same_placeholders():
    pl, en = _texts("pl"), _texts("en")
    for key in [
        k
        for k in NEW_TEXTS
        if k.startswith(("common.tap_again", "set.sec.deleted", "tst.confirm"))
    ]:
        assert pl.get(key) and en.get(key), key
        assert sorted(re.findall(r"\{\w+\}", pl[key])) == sorted(
            re.findall(r"\{\w+\}", en[key])
        ), key
    assert pl["common.tap_again_approve"] == "Stuknij jeszcze raz, by zatwierdzić"
    assert pl["common.tap_again_add_box"] == "Stuknij jeszcze raz, by dodać pudełko"


# -- browser helpers --


def _multipart(fields: dict, filename: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----p31boundary"
    out = b""
    for key, value in fields.items():
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
    out += (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="{filename}"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return out, f"multipart/form-data; boundary={boundary}"


def _send(server, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(  # noqa: S310
        server["base"] + path,
        data=data,
        method=method,
        headers={"content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request) as response:  # noqa: S310
            return json.load(response)
    except urllib.error.HTTPError as exc:
        return {"_status": exc.code}


def _new_item(server) -> int:
    body, kind = _multipart({}, "p31.jpg", _jpeg())
    request = urllib.request.Request(  # noqa: S310
        server["base"] + "/api/intake/photo",
        data=body,
        method="POST",
        headers={"content-type": kind},
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)["id"]


def _item_ids(server) -> set:
    return {i["id"] for i in _api(server, "/api/intake?limit=200")["items"]}


def _deletes(page):
    return [w for w in page.writes if w.startswith("DELETE ")]


def _is_armed(page, selector) -> bool:
    return page.evaluate(
        "(s) => { const e = document.querySelector(s); return !!e && e.classList.contains('armed'); }",
        selector,
    )


def _wait_armed(page, selector, armed=True):
    page.wait_for_function(
        "([s, a]) => { const e = document.querySelector(s); return !!e && e.classList.contains('armed') === a; }",
        arg=[selector, armed],
        polling=50,
    )


def _toast_has_undo(page):
    page.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")


def _undo(page):
    page.locator("#toast [data-act=undo-batch]").click()
    page.wait_for_selector("#toast [data-act=undo-batch]", state="detached")


def _unit_with_measurement(server, label, part=None):
    part = part or server["parts"][0]
    unit = _send(
        server,
        "POST",
        f"/api/hub/parts/{part}/units",
        {"labels": [label], "note": "p31"},
    )["added"][0]
    out = _send(
        server,
        "POST",
        f"/api/hub/units/{unit['id']}/measurements",
        {
            "kind": "capacity",
            "outcome": "cutoff",
            "note": "p31 measurement",
            "params": [
                {
                    "key": "capacity_mah",
                    "name": "Capacity",
                    "value": 1630,
                    "unit": "mAh",
                }
            ],
            "files": [
                {"name": "run.csv", "kind": "data", "data_b64": "dCx2CjAsNC4xCg=="}
            ],
        },
    )
    return unit["id"], out["history"][0]["id"], part


# -- (a) at once, with Undo --


def test_p31_deleting_a_unit_goes_at_once_and_undo_brings_it_back(desk, server):
    uid, _mid, part = _unit_with_measurement(server, "Q1")
    before = _api(server, f"/api/hub/units/{uid}")
    desk.goto(desk.base + "#/unit/Q1")
    # "Delete unit" lives in the unit page's "⋯" menu now (stage 3B)
    desk.locator("#view [data-act=menu-open]").click()
    desk.locator("#menu [data-act=unit-delete]").click()
    _toast_has_undo(desk)
    assert desk.locator("#sheet .sheet").count() == 0  # no confirm sheet
    assert _api_missing(server, f"/api/hub/units/{uid}")
    desk.wait_for_function(f"location.hash === '#/part/{part}'")
    _undo(desk)  # the toast survived the navigation
    assert (
        _api(server, f"/api/hub/units/{uid}") == before
    )  # note, label, measurement, its file


def _api_missing(server, path) -> bool:
    try:
        _api(server, path)
    except urllib.error.HTTPError as exc:
        return exc.code == 404
    return False


def test_p31_deleting_a_measurement_goes_at_once_and_undo_brings_it_back(desk, server):
    uid, _mid, _part = _unit_with_measurement(server, "Q2")
    before = _api(server, f"/api/hub/units/{uid}")
    desk.goto(desk.base + "#/unit/Q2")
    desk.locator("[data-act=unit-m-delete]").click()
    _toast_has_undo(desk)
    assert desk.locator("#sheet .sheet").count() == 0
    assert _api(server, f"/api/hub/units/{uid}")["history"] == []
    desk.wait_for_selector("[data-act=unit-m-delete]", state="detached")
    _undo(desk)
    assert _api(server, f"/api/hub/units/{uid}") == before
    desk.wait_for_selector("[data-act=unit-m-delete]")  # the unit page shows it again


def test_p31_an_existing_undo_still_works_card_unbox(desk, server):
    part = server["parts"][1]
    desk.goto(desk.base + f"#/part/{part}")
    desk.wait_for_selector("#view .lotbtns [data-act=menu-open]")
    before = _api(server, f"/api/warsztat/parts/{part}")
    desk.locator("#view .lotbtns [data-act=menu-open]").first.click()
    desk.locator("#menu [data-act=unbox]").click()
    _toast_has_undo(desk)
    assert _api(server, f"/api/warsztat/parts/{part}") != before
    _undo(desk)
    assert _api(server, f"/api/warsztat/parts/{part}") == before


def test_p31_merging_categories_offers_undo(desk, server):
    a = _send(server, "POST", "/api/settings/categories", {"name": "P31 scalana"})
    b = _send(server, "POST", "/api/settings/categories", {"name": "P31 docelowa"})
    ids = {
        c["name"]: c["id"] for c in _api(server, "/api/warsztat/snapshot")["categories"]
    }
    assert a and b and "P31 scalana" in ids
    desk.goto(desk.base + "#/settings/storage")
    desk.locator(f"[data-act=inv-cat][data-v='{ids['P31 scalana']}']").click()
    desk.locator("[data-act=inv-cat-mode][data-v=merge]").click()
    desk.locator("form[data-form=inv-cat-merge] select[name=into]").select_option(
        str(ids["P31 docelowa"])
    )
    desk.locator("form[data-form=inv-cat-merge] button[type=submit]").click()
    _toast_has_undo(desk)
    names = {c["name"] for c in _api(server, "/api/warsztat/snapshot")["categories"]}
    assert "P31 scalana" not in names
    _undo(desk)
    names = {c["name"] for c in _api(server, "/api/warsztat/snapshot")["categories"]}
    assert "P31 scalana" in names and "P31 docelowa" in names


# -- (b) a second tap --

DEL = "[data-act=item-delete][data-v='{}']"


def _queue_page(page, server, *ids):
    """The Add screen with the clock under the test's control (the 400 ms and 4 s windows)."""
    page.clock.install()
    page.goto(page.base + "#/add")
    for i in ids:
        page.wait_for_selector(DEL.format(i))
    page.wait_for_load_state("networkidle")


def test_p31_first_tap_arms_and_changes_nothing_second_tap_deletes(desk, server):
    a, b = _new_item(server), _new_item(server)
    _queue_page(desk, server, a, b)
    sel = DEL.format(a)
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    assert desk.locator(sel).inner_text().strip() == _texts("en")["common.tap_again"]
    assert _deletes(desk) == [] and a in _item_ids(server)
    desk.clock.run_for(500)  # past the 400 ms of a double click
    desk.locator(sel).click()
    desk.wait_for_function(f'!document.querySelector("{sel}")', polling=50)
    assert any(w.endswith(f"/api/intake/{a}") for w in _deletes(desk))
    assert a not in _item_ids(server) and b in _item_ids(server)


def test_p31_a_double_click_does_not_delete(desk, server):
    a = _new_item(server)
    _queue_page(desk, server, a)
    sel = DEL.format(a)
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    # two more taps within the same instant: a double event is not a decision
    desk.evaluate(
        "(s) => { const e = document.querySelector(s); e.click(); e.click(); }", sel
    )
    desk.wait_for_timeout(150)
    assert _deletes(desk) == [] and a in _item_ids(server)
    assert _is_armed(desk, sel)  # and it stays armed
    desk.clock.run_for(500)
    desk.locator(sel).click()
    desk.wait_for_function(f'!document.querySelector("{sel}")', polling=50)
    assert a not in _item_ids(server)


def test_p31_the_armed_state_ends_after_four_seconds(desk, server):
    a = _new_item(server)
    _queue_page(desk, server, a)
    sel = DEL.format(a)
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    desk.clock.run_for(4100)
    _wait_armed(desk, sel, armed=False)
    desk.locator(sel).click()  # one tap again only arms
    _wait_armed(desk, sel)
    assert _deletes(desk) == [] and a in _item_ids(server)


def test_p31_the_armed_state_survives_a_redraw(desk, server):
    a = _new_item(server)
    _queue_page(desk, server, a)
    sel = DEL.format(a)
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    desk.evaluate(
        "(s) => { document.querySelector(s).dataset.old = '1'; window.hub.render(); }",
        sel,
    )
    desk.wait_for_function(
        "(s) => !document.querySelector(s).dataset.old", arg=sel, polling=50
    )  # a new node ...
    _wait_armed(desk, sel)  # ... that looks armed again
    desk.clock.run_for(500)
    desk.locator(sel).click()
    desk.wait_for_function(f'!document.querySelector("{sel}")', polling=50)
    assert a not in _item_ids(server)


def _wait_refresh(page, sel, step, limit_ms):
    """Step the fake clock until the Add screen redraws by itself (its 5 s tick
    redraws only when the queue changed — the caller changes it first)."""
    page.evaluate("(s) => document.querySelector(s).dataset.old = '1'", sel)
    for _ in range(limit_ms // step):
        page.clock.run_for(step)
        page.wait_for_timeout(60)
        if page.evaluate("(s) => !document.querySelector(s).dataset.old", sel):
            return
    pytest.fail("the Add screen did not refresh by itself")


def test_p31_the_armed_state_survives_the_add_screens_own_refresh(desk, server):
    a = _new_item(server)
    _queue_page(desk, server, a)
    sel = DEL.format(a)
    _new_item(server)  # something new arrives: the next tick redraws
    _wait_refresh(desk, sel, 250, 7500)  # the tick found; the next one is 5 s later
    desk.clock.run_for(1400)
    desk.locator(
        sel
    ).click()  # armed 1.4 s after a tick: the next tick comes while armed
    _wait_armed(desk, sel)
    _new_item(server)
    _wait_refresh(desk, sel, 50, 3500)
    _wait_armed(desk, sel)  # the redrawn button is armed again
    desk.locator(sel).click()
    desk.wait_for_function(f'!document.querySelector("{sel}")', polling=50)
    assert a not in _item_ids(server)


def test_p31_the_armed_state_dies_with_a_route_change(desk, server):
    a = _new_item(server)
    _queue_page(desk, server, a)
    sel = DEL.format(a)
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    desk.evaluate("location.hash = '#/find'")
    desk.wait_for_selector("#q")
    desk.evaluate("location.hash = '#/add'")
    desk.wait_for_selector(sel)
    desk.clock.run_for(500)
    assert not _is_armed(desk, sel)
    desk.locator(sel).click()  # only arms
    _wait_armed(desk, sel)
    assert _deletes(desk) == [] and a in _item_ids(server)


def test_p31_arming_another_button_disarms_the_first(desk, server):
    a, b = _new_item(server), _new_item(server)
    _queue_page(desk, server, a, b)
    desk.locator(DEL.format(a)).click()
    _wait_armed(desk, DEL.format(a))
    desk.locator(DEL.format(b)).click()
    _wait_armed(desk, DEL.format(b))
    assert not _is_armed(desk, DEL.format(a))
    desk.clock.run_for(500)
    desk.locator(DEL.format(a)).click()  # a was disarmed: this only arms it again
    _wait_armed(desk, DEL.format(a))
    assert _deletes(desk) == [] and {a, b} <= _item_ids(server)


def test_p31_an_armed_button_that_disappears_confirms_nothing(desk, server):
    a, b = _new_item(server), _new_item(server)
    _queue_page(desk, server, a, b)
    desk.locator(DEL.format(a)).click()
    _wait_armed(desk, DEL.format(a))
    _send(server, "DELETE", f"/api/intake/{a}")  # the row is gone (another device)
    desk.evaluate("window.hub.render()")
    desk.clock.run_for(500)
    desk.locator(DEL.format(b)).click()  # a different row: it arms, it does not delete
    _wait_armed(desk, DEL.format(b))
    assert b in _item_ids(server)


def _arm_then_confirm(page, sel):
    """First tap arms and changes nothing; the second, after the grace, goes through."""
    page.locator(sel).click()
    _wait_armed(page, sel)
    written = len(_deletes(page))
    page.wait_for_timeout(120)
    assert len(_deletes(page)) == written
    page.clock.run_for(500)
    page.locator(sel).click()


def test_p31_bulk_queue_delete_arms_then_deletes_the_selected(desk, server):
    ids = [_new_item(server) for _ in range(3)]
    _queue_page(desk, server, *ids)
    for i in ids[:2]:
        desk.locator(f"[data-act=q-tick][data-v='{i}']").click()
    desk.wait_for_selector("[data-act=q-delete-sel]")
    sel = "[data-act=q-delete-sel]"
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    # changing the selection changes what the button would do: it is not armed any more
    desk.locator(f"[data-act=q-tick][data-v='{ids[1]}']").click()
    desk.wait_for_function(
        "!document.querySelector('[data-act=q-delete-sel]').classList.contains('armed')",
        polling=50,
    )
    desk.locator(f"[data-act=q-tick][data-v='{ids[1]}']").click()
    # the button carries the number of ticked rows (data-v): wait for the redraw that follows the tick,
    # or the next tap may arm the old button and the redraw then replaces it with a differently armed one
    desk.wait_for_function(
        "() => document.querySelector('[data-act=q-delete-sel]')?.dataset.v === '2'", polling=50
    )
    assert _deletes(desk) == [] and set(ids) <= _item_ids(server)
    _arm_then_confirm(desk, sel)
    desk.wait_for_function(
        "!document.querySelector('[data-act=q-delete-sel]')", polling=50
    )
    left = _item_ids(server)
    assert ids[2] in left and not set(ids[:2]) & left
    assert desk.locator("#sheet .sheet").count() == 0  # never a confirm sheet


def test_p31_thing_discard_arms_then_deletes_and_closes_the_sheet(desk, server):
    a = _new_item(server)
    desk.clock.install()
    desk.goto(desk.base + f"#/add/item/{a}")
    sel = "#sheet [data-act=thing-discard]"
    desk.wait_for_selector(sel)
    desk.wait_for_load_state("networkidle")
    _arm_then_confirm(desk, sel)
    desk.wait_for_function("document.getElementById('sheet').hidden", polling=50)
    assert a not in _item_ids(server)
    assert any(w.endswith(f"/api/intake/{a}") for w in _deletes(desk))


def _shots(server, item):
    return next(
        i for i in _api(server, "/api/intake?limit=200")["items"] if i["id"] == item
    )["shots"]


def test_p31_deleting_one_shot_arms_then_deletes_it(desk, server):
    a = _new_item(server)
    body, kind = _multipart({"parent_id": a}, "second.jpg", _jpeg())
    request = urllib.request.Request(  # noqa: S310
        server["base"] + "/api/intake/photo",
        data=body,
        method="POST",
        headers={"content-type": kind},
    )
    urllib.request.urlopen(request).read()  # noqa: S310
    shots = _shots(server, a)
    assert len(shots) == 2
    desk.clock.install()
    desk.goto(desk.base + f"#/add/item/{a}")
    sel = f"#sheet [data-act=thing-shot-del][data-v='{shots[1]['id']}']"
    # the delete icon stands on the big photo and acts on the shot shown there (stage 3B)
    desk.wait_for_selector("#sheet .tshot-img")
    desk.locator("#sheet .tshot-img").nth(1).click()
    desk.wait_for_selector(sel)
    desk.wait_for_load_state("networkidle")
    _arm_then_confirm(desk, sel)
    desk.wait_for_function(
        "document.querySelectorAll('#sheet [data-act=thing-shot-del]').length === 0",
        polling=50,
    )
    assert len(_shots(server, a)) == 1


def test_p31_removing_the_github_key_arms_then_removes_it(
    desk, server, tmp_path, monkeypatch
):
    monkeypatch.setenv(
        "BOM_DB_PATH", str(tmp_path / "bom.db")
    )  # settings.json goes to the temp folder
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    _send(server, "PUT", "/api/settings/github", {"token": "github_pat_p31test1234"})
    assert _api(server, "/api/settings/github")["configured"]
    desk.clock.install()
    desk.goto(desk.base + "#/settings/suppliers")
    sel = "[data-act=gh-remove]"
    desk.wait_for_selector(sel)
    desk.wait_for_load_state("networkidle")
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    assert _api(server, "/api/settings/github")[
        "configured"
    ]  # the first tap changed nothing
    desk.clock.run_for(500)
    desk.locator(sel).click()
    desk.wait_for_selector(sel, state="detached")
    assert not _api(server, "/api/settings/github")["configured"]


# -- the AI key form: Enter saves, deleting is its own button --


def _assistant_with_key(page):
    """The assistant screen as if an API key were stored; the key requests never reach the server."""
    sent = []

    def view(route):
        response = fetch_route(route)
        data = response.json()
        data["engine"] = "api"
        data["api"] = {
            **(data.get("api") or {}),
            "key": "…1234",
            "ready": True,
            "default_model": "m",
        }
        route.fulfill(json=data)

    def key(route):
        sent.append(json.loads(route.request.post_data or "{}"))
        data = {
            "engine": "api",
            "api": {"key": "…9999", "ready": True, "default_model": "m"},
        }
        route.fulfill(json=data)

    page.route(re.compile(r"/api/assistant$"), view)
    page.route("**/api/assistant/api-key", key)
    return sent


def test_p31_enter_in_the_key_field_saves_and_never_deletes(desk, server):
    sent = _assistant_with_key(desk)
    desk.goto(desk.base + "#/settings/assistant")
    field = desk.locator("form[data-form=ai-key] [name=key]")
    field.wait_for()
    assert desk.locator("form[data-form=ai-key] [data-act=ai-key-clear]").count() == 1
    field.fill("sk-ant-p31-new-key-0000")
    field.press("Enter")
    desk.wait_for_function("true")  # let the request go
    for _ in range(50):
        if sent:
            break
        desk.wait_for_timeout(50)
    assert sent == [{"key": "sk-ant-p31-new-key-0000"}]
    # Enter in an empty field sends nothing (it used to delete the stored key)
    field = desk.locator("form[data-form=ai-key] [name=key]")
    field.fill("")
    field.press("Enter")
    desk.wait_for_timeout(300)
    assert sent == [{"key": "sk-ant-p31-new-key-0000"}]


def test_p31_deleting_the_ai_key_needs_a_second_tap(desk, server):
    sent = _assistant_with_key(desk)
    desk.clock.install()
    desk.goto(desk.base + "#/settings/assistant")
    sel = "[data-act=ai-key-clear]"
    desk.wait_for_selector(sel)
    desk.wait_for_load_state("networkidle")
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    desk.wait_for_timeout(150)
    assert sent == []
    desk.clock.run_for(500)
    desk.locator(sel).click()
    for _ in range(50):
        if sent:
            break
        desk.wait_for_timeout(50)
    assert sent == [{"key": ""}]


# -- (c) the type-the-word sheets stay --


def test_p31_delete_part_and_delete_project_still_demand_the_word(desk, server):
    part = server["parts"][2]
    desk.goto(desk.base + f"#/part/{part}")
    _card_menu(desk, "delete-ask").click()
    box = desk.locator("#sheet [name=confirm]")
    box.wait_for()
    box.fill("zle slowo")
    desk.locator("#sheet form[data-form=delete-part] button[type=submit]").click()
    desk.wait_for_timeout(300)
    assert (
        _deletes(desk) == []
        and _api(server, f"/api/warsztat/parts/{part}")["id"] == part
    )
    project = _send(
        server, "POST", "/api/hub/projects", {"name": "P31 projekt do usuniecia"}
    )
    pid = project["id"]
    desk.goto(desk.base + f"#/project/{pid}")
    # "Delete project…" lives in the project's "⋯" menu now (stage 3B)
    desk.locator("#view [data-act=menu-open][data-v=project-more]").click()
    desk.locator("#menu [data-act=proj-delete]").click()
    box = desk.locator("#sheet [name=confirm]")
    box.wait_for()
    box.fill("zle slowo")
    desk.locator("#sheet form[data-form=proj-delete] button[type=submit]").click()
    desk.wait_for_timeout(300)
    assert (
        _deletes(desk) == [] and _api(server, f"/api/hub/projects/{pid}")["id"] == pid
    )


def test_p31_a_module_that_repaints_its_own_host_keeps_the_armed_look(desk, server):
    desk.goto(desk.base + "#/find")
    desk.wait_for_selector("#q")
    desk.clock.install()
    desk.evaluate("""async () => {
      const core = await import('/hub2/core.js');
      window.p31 = core;
      const host = document.createElement('div');
      host.id = 'p31host';
      document.body.append(host);
      window.p31paint = () => { host.innerHTML = '<button class="btn" data-act="zz-p31" data-v="7">Go</button>'; };
      window.p31paint();
    }""")
    sel = "#p31host [data-act=zz-p31]"
    first = desk.evaluate(
        "(s) => window.p31.confirmTap(document.querySelector(s), {label: 'Sure?', icon: 'check'})",
        sel,
    )
    assert first is False
    assert desk.locator(sel).inner_text().strip() == "Sure?"
    # the module paints again (the camera's quiet(), the tester's timer): a new node
    desk.evaluate("window.p31paint()")
    _wait_armed(desk, sel)
    assert desk.locator(sel).inner_text().strip() == "Sure?"
    # a tap on a repainted control that does not look armed is only an arming tap
    desk.clock.run_for(4100)
    _wait_armed(desk, sel, armed=False)
    assert desk.locator(sel).inner_text().strip() == "Go"
    desk.clock.run_for(10)
    assert (
        desk.evaluate("(s) => window.p31.confirmTap(document.querySelector(s))", sel)
        is False
    )


def test_p31_order_approve_all_and_new_box_need_a_second_tap_without_a_dialog(
    desk, server
):
    seen = []
    desk.route(
        "**/api/intake/9990/approve",
        lambda r: (seen.append("approve"), r.fulfill(json={"ok": True}))[1],
    )
    desk.route(
        "**/api/warsztat/boxes",
        lambda r: (
            (seen.append("box"), r.fulfill(status=500, json={"detail": "p31"}))[1]
            if r.request.method == "POST"
            else r.continue_()
        ),
    )
    desk.goto(desk.base + "#/add")
    desk.wait_for_load_state("networkidle")
    desk.clock.install()
    desk.evaluate("""async () => {
      const add = (await import('/hub2/add.js')).add;
      add.items.push({id: 9991, status: 'pending', kind: 'photo', box_hint: 'P31 nowe pudelko', shots: []});
      const host = document.createElement('div');
      host.id = 'p31buttons';
      host.innerHTML = '<button data-act="order-approve-all" data-v="9990">A</button>'
        + '<button data-act="prop-box" data-v="9991">B</button>';
      document.body.append(host);
    }""")
    # stage 4 step 5 (P4.6): a proposed new box is no longer made by name on a second tap —
    # "Put it there" opens the box creator with the name; nothing is sent
    desk.locator("#p31buttons [data-act=prop-box]").click()
    desk.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    desk.wait_for_selector("#wiz-name")
    assert desk.locator("#wiz-name").input_value() == "P31 nowe pudelko"
    assert seen == []
    desk.evaluate("() => { hub.state.sheet = null; hub.render(); }")
    for sel, label, what in (
        (
            "#p31buttons [data-act=order-approve-all]",
            "common.tap_again_approve",
            "approve",
        ),
    ):
        desk.locator(sel).click()
        _wait_armed(desk, sel)
        assert desk.locator(sel).inner_text().strip() == _texts("en")[label]
        desk.wait_for_timeout(150)
        assert seen == []  # arming sent nothing
        desk.clock.run_for(500)
        desk.locator(sel).click()
        for _ in range(60):
            if what in seen:
                break
            desk.wait_for_timeout(50)
        assert what in seen
    assert seen == ["approve"]


# -- (d) the tester: a sheet in the app, the device acts only from its button --


def test_p31_tester_device_actions_ask_in_the_app_first(desk, server):
    calls = []

    def tester_call(route):
        calls.append(
            route.request.method
            + " "
            + route.request.url.split("/api/", 2)[-1].split("?")[0]
        )
        route.fulfill(json={})

    desk.route("**/api/hub/modules/tester/call/**", tester_call)
    desk.goto(desk.base + "#/find")
    desk.wait_for_selector("#q")
    desk.evaluate("""() => {
      const host = document.createElement('div');
      host.id = 'p31tst';
      host.innerHTML = '<button data-act="tst-memsize">M</button><button data-act="tst-flash">F</button>';
      document.body.append(host);
    }""")
    for button, _text_key, yes_key, call in (
        (
            "tst-memsize",
            "tst.confirm_memsize",
            "tst.confirm_memsize",
            "memory/size_test",
        ),
        ("tst-flash", "tst.confirm_flash", "tst.confirm_flash", "firmware/flash"),
    ):
        calls.clear()
        desk.locator(f"#p31tst [data-act={button}]").click()
        desk.wait_for_selector("#sheet [data-act=tst-confirm-yes]")
        assert (
            desk.locator("#sheet [data-act=tst-confirm-yes]").inner_text().strip()
            == _texts("en")[yes_key]
        )
        assert not [c for c in calls if call in c]  # asking is not doing
        # Cancel does nothing on the device
        desk.locator("#sheet [data-act=sheet-close]").last.click()
        _closed(desk)
        desk.wait_for_timeout(200)
        assert not [c for c in calls if call in c]
        # the confirm button does it
        desk.locator(f"#p31tst [data-act={button}]").click()
        desk.locator("#sheet [data-act=tst-confirm-yes]").click()
        for _ in range(60):
            if [c for c in calls if call in c]:
                break
            desk.wait_for_timeout(50)
        assert [c for c in calls if call in c], calls
        _closed(desk)


def test_p31_phone_second_tap_works_and_the_armed_button_fits_the_screen(phone, server):
    a = _new_item(server)
    _queue_page(phone, server, a)
    sel = DEL.format(a)
    phone.locator(sel).tap()
    _wait_armed(phone, sel)
    box = phone.locator(sel).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390 + 0.5, box
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390
    phone.clock.run_for(500)
    phone.locator(sel).tap()
    phone.wait_for_function(f'!document.querySelector("{sel}")', polling=50)
    assert a not in _item_ids(server)


# --- P3.2 ---------------------------------------------------------------------
#
# One word for one thing (docs/nazwy-hub2.md). The new button names are longer
# ("Włóż do pudełka" instead of "Włóż"), and buttons do not wrap, so every
# screen that carries them is opened at 390x844 and 1440x900 and checked: no
# `.btn` / `.chip` text is clipped or sticks out of its card, and the page does
# not scroll sideways.

# Screenshots for a human to look at are written only when HUB2_STAGE3_SHOTS
# names an existing directory (one sub-directory per item).
SHOTS_ROOT = Path(os.environ.get("HUB2_STAGE3_SHOTS") or "/nonexistent")
SHOTS = SHOTS_ROOT / "p32-shots"

# Words that must not be a button / title / status any more (the doc's rules 1-7).
# Each key allowed to keep one of them is listed with the reason.
FORBIDDEN_PL = (
    "Wyrzuć",
    "Wyrzuc",
    "Załóż",
    "Założ",
    "Utwórz",
    "Stwórz",
    "ojemnik",
    "uzem",
    "Przypisz pudełko",
    "Wskaż pudełko",
    "Inne pudełko",
    "Odłóż",
    "Włóż tam",
    "Włóż tutaj",
    "Gotowe",
    "Zatwierdź",
    "Odrzuć",
    "Wyczyść",
    "Notatk",
    "Co to jest",
)
ALLOWED = {
    # "Zatwierdź" / "Odrzuć": only an assistant's proposal (or an order line)
    "add.approve": "Zatwierdź",
    "add.approve_all": "Zatwierdź",
    "add.approve_print": "Zatwierdź",
    "add.approve_sel": "Zatwierdź",
    "add.approve_put_print": "Zatwierdź",
    # stage 5, P5.8: the same approval of a proposal, with / without its place
    "add.approve_put": "Zatwierdź",
    "add.approve_bare": "Zatwierdź",
    "add.reject": "Odrzuć",
    "add.reject_sel": "Odrzuć",
    "add.reject_go": "Odrzuć",
    "add.reject_sel_go": "Odrzuć",
    # a sheet with unsaved typing: the tap that throws the typing away (P3.3)
    "sheet.discard_yes": "Odrzuć",
    # "Gotowe": a status or a filter, never a button that saves
    "proj.ready": "Gotowe",
    "cam.ready": "Gotowe",
    "rec2.done": "Gotowe",
    "add.sec.done": "Gotowe",
    "jobs.f.done": "Gotowe",
    "jobs.g.done": "Gotowe",
    "add.strip.ready": "Gotowe",
    # "Wyczyść": only emptying a field, a filter or a selection
    "find.category.clear": "Wyczyść",
    "find.package.clear": "Wyczyść",
    "cam.f.clear": "Wyczyść",
    "find.clear_filters": "Wyczyść",
    "a11y.clear_search": "Wyczyść",
    "a11y.clear_selection": "Wyczyść",
    # "Notatka": other notes than the part's `notes` field, each with its own name
    "card.lot_note": "Notatk",
    "cam.f.note": "Notatk",
    "cam.note": "Notatk",
    "thing.note": "Notatk",
    "thing.note_saved": "Notatk",
    "label.note": "Notatk",
    "unit.note": "Notatk",
    "review.title": "Notatk",
    "add.again_title": "Notatk",
    # a sentence for the assistant / an instruction for another site
    "rec2.ask_default": "Co to jest",
    "pw.rev_what": "Co to jest",
    "pw.gh_hint": "Utwórz",
}


def _flat(value) -> str:
    return " | ".join(value.values()) if isinstance(value, dict) else value


def test_p32_no_forbidden_word_is_left_outside_the_documented_exceptions():
    pl = _texts("pl")
    hits = {}
    for key, value in pl.items():
        text = _flat(value)
        for word in FORBIDDEN_PL:
            if word in text and ALLOWED.get(key) != word:
                hits.setdefault(key, []).append(word)
    assert hits == {}, hits
    # an allowed key still has the word, else the list is stale
    for key, word in ALLOWED.items():
        assert word in _flat(pl[key]), key


def test_p32_english_has_no_second_word_for_deleting_or_creating():
    en = _texts("en")
    pattern = re.compile(
        r"\b(Remove|Removed|Discard|Throw|Create|Container|Loose|Assign|Finish)\b|\bDrop\b"
    )
    # sheet.discard_* is the P3.3 question about unsaved typing; vf.crop_hint /
    # pb.drop_top are drag-and-drop; pw.gh_hint sends the reader to GitHub;
    # sort.finish / series.finish leave a mode, they close nothing; chat.err.network
    # is a dropped connection.
    allowed = {
        "sheet.discard_q",
        "sheet.discard_yes",
        "vf.crop_hint",
        "pb.drop_top",
        "pw.gh_hint",
        "sort.finish",
        "series.finish",
        "pb.arrange_done",  # leaves the arranging mode of the project page
        "chat.err.network",
    }
    hits = {
        k: _flat(v)
        for k, v in en.items()
        if k not in allowed and pattern.search(_flat(v))
    }
    assert hits == {}, hits


def test_p32_every_key_is_in_both_languages_with_the_same_placeholders():
    pl, en = _texts("pl"), _texts("en")
    assert set(pl) == set(en)

    def holes(value) -> list:
        # plural objects: the placeholders of the "other" form are the reference
        if isinstance(value, dict):
            value = value.get("other") or next(iter(value.values()))
        return sorted(set(re.findall(r"\{\w+\}", value)))

    for key in pl:
        assert holes(pl[key]) == holes(en[key]), key


def test_p32_the_named_decisions_are_in_the_texts_and_the_code():
    pl, en = _texts("pl"), _texts("en")
    assert pl["welcome.finish"] == "Zacznij" and en["welcome.finish"] == "Start"
    assert pl["proj.new"] == "Nowy projekt" and pl["proj.add"] == "Dodaj projekt"
    assert (
        pl["boxes.new_title"] == "Nowe pudełko"
        and pl["boxes.new_top"] == "Dodaj pudełko"
    )
    assert pl["set.sec.add"] == "Dodaj dział" and en["set.sec.add"] == "Add section"
    assert pl["ai_note.title"] == "Uwagi" and en["ai_note.title"] == "Notes"
    assert pl["pins.unlink"] == "Usuń opis"
    # buttons that put a part into a known box name it
    for key in ("sort.put", "boxes.find_put", "add.box.put", "rec.place_to"):
        assert "{code}" in pl[key] and "{code}" in en[key], key
    assert pl["sort.put"] == "Włóż do {code}"
    assert pl["rec.place"] == "Włóż do pudełka" and en["rec.place"] == "Put in a box"
    # the creating forms: the entry button / submit is "Add <thing>", the title "New <thing>"
    assert "t('proj.add')" in _read("projects.js")
    assert "'proj.add'" in _read("projects.js") and "'boxes.new_top'" in _read(
        "boxes.js"
    )
    assert "t('set.sec.add')" in _read(
        "settings.js"
    ) and "t('set.inv.create')" in _read("settings.js")
    assert "t('series.mode')" in _read("series.js") and "add.way.manual" not in _read(
        "series.js"
    )
    assert "t('sort.put', {code: box.code})" in _read("boxes.js")
    assert "t('boxes.find_put', {code:" in _read("boxes.js")
    # (stage 4 step 5: the Add cards' "Put in {code}" is the shared place card's "Here"; the
    # primary "Put in {code}" stays in Recovery)
    assert _read("add.js").count("t('add.box.put', {code:") == 0
    assert "t('choose.place.here')" in _read("choose-place.js")
    assert "t('rec.place_to', {code})" in _read("recovery.js")
    # one title key, one entry key: the buttons never use the title key
    assert not re.search(
        r"icon\('plus'\)\}\$\{esc\(t\('proj\.new'\)\)", _read("projects.js")
    )


def test_p32_index_loads_both_files_with_the_new_version():
    assert re.findall(r"\?v=(\d+)", _read("index.html")) == ["235", "235"]


# -- the browser walk --

CLIPPED = """() => {
  const bad = [];
  const shown = (e) => {
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    const cs = getComputedStyle(e);
    return cs.visibility !== 'hidden' && cs.display !== 'none' && e.closest('[hidden]') === null;
  };
  // a row made to scroll sideways on purpose (the filter chips) may reach past the screen
  const scroller = (e) => {
    for (let a = e.parentElement; a && a !== document.body; a = a.parentElement)
      if (['auto', 'scroll'].includes(getComputedStyle(a).overflowX) && a.scrollWidth > a.clientWidth) return true;
    return false;
  };
  for (const e of document.querySelectorAll('.btn, .chip')) {
    if (!shown(e)) continue;
    const r = e.getBoundingClientRect();
    // Not about wording: the part-number chip ("#129", 2px of its own padding) and
    // the buttons that only carry an icon (the sheet's close cross).
    if (e.classList.contains('no') || !(e.innerText || '').trim()) continue;
    const name = ((e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 50)) + ' <' + e.tagName.toLowerCase() + '.' + String(e.className).replace(/ +/g, '.') + '>';
    if (e.scrollWidth > e.clientWidth + 1) bad.push(['clipped', name, e.scrollWidth, e.clientWidth]);
    // sticking out of its card / sheet (a nowrap button wider than its box)
    const host = e.closest('.card, .sheet');
    if (scroller(e)) continue;
    if (host && r.right > host.getBoundingClientRect().right + 1.5)
      bad.push(['outside-card', name, Math.round(r.right), Math.round(host.getBoundingClientRect().right)]);
    if (r.right > innerWidth + 1) bad.push(['outside-screen', name, Math.round(r.right), innerWidth]);
  }
  if (document.documentElement.scrollWidth > innerWidth)
    bad.push(['page-scrolls-sideways', '', document.documentElement.scrollWidth, innerWidth]);
  return bad;
}"""


def _settle(page, ms=500):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)


def _check(page, name, seen):
    """What is clipped on this screen (empty when nothing); shoots it on the phone."""
    _settle(page)
    bad = page.evaluate(CLIPPED)
    if SHOTS_ROOT.exists() and page.viewport_size["width"] == 390:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f"{name}.png"))
    seen.append(name)
    return [(name, *b) for b in bad]


def _goto(page, hash_):
    page.goto(page.base + hash_)
    page.evaluate("() => { location.reload(); }") if False else None


def _walk(page, server, seen, lang):
    bad = []
    txt = _texts(lang)
    box, parts = server["box"], server["parts"]
    page.goto(page.base + "#/find")
    page.wait_for_selector("#view .prow, #view .prow-q, #view .card")
    bad += _check(page, "01-find", seen)
    page.goto(page.base + f"#/part/{parts[0]}")
    page.wait_for_selector("#view h1, #view .h1")
    bad += _check(page, "02-part-card", seen)
    page.goto(page.base + "#/boxes")
    page.wait_for_selector("#view")
    bad += _check(page, "04-boxes", seen)
    page.goto(page.base + f"#/box/{box}")
    page.wait_for_selector("[data-act=box-find-open]")
    bad += _check(page, "05-box-page", seen)
    page.locator("[data-act=box-find-open]").first.click()
    page.wait_for_selector("#ch-part-q")
    page.fill("#ch-part-q", "Truncation")
    page.wait_for_selector("[data-act=ch-part-pick]")
    bad += _check(page, "06-box-find-sheet", seen)
    # Sort mode: the box is chosen, loose parts get "Put in <code>"
    page.goto(page.base + "#/sort")
    page.wait_for_selector("[data-act=sort-pick]")
    page.locator("[data-act=sort-pick]").first.click()
    page.wait_for_selector("[data-act=ch-place-box]")
    page.locator("[data-act=ch-place-box]", has_text="Karton S3").first.click()
    page.wait_for_selector("[data-act=sort-put]")
    assert (
        txt["sort.put"].split("{code}")[0]
        in page.locator("[data-act=sort-put]").first.inner_text()
    )
    bad += _check(page, "07-sort-mode", seen)
    # Add queue: three photos with proposals
    page.goto(page.base + "#/add")
    page.wait_for_selector("[data-act=ch-inline-pick]")
    bad += _check(page, "08-add-queue", seen)
    # the same cards one by one (the card the page opens first is the selected one)
    for n, card in enumerate(page.locator("article.prop").all()[:4]):
        # on the card's left padding: a card that says "You have it: <part>" carries a link (P3.4)
        card.click(position={"x": 4, "y": 30})
        _settle(page, 300)
        bad += _check(page, f"09-proposal-{n}", seen)
    # manual add, every step
    page.goto(page.base + "#/add/manual")
    page.wait_for_selector("#what")
    bad += _check(page, "10-manual-1", seen)
    page.fill("#what", "P32 manual part")
    if page.viewport_size["width"] == 390:
        # (stage 5, P5.4: one screen; the rarer fields unfold under "More fields")
        page.locator("#view details[data-pf-more] > summary").click()
        _settle(page, 300)
        bad += _check(page, "10-manual-2", seen)
    page.goto(page.base + "#/add/series")
    page.wait_for_selector("[data-form=series]")
    bad += _check(page, "11-series", seen)
    page.goto(page.base + "#/recovery")
    page.wait_for_selector("article.current .actbar .btn")
    assert page.locator(".qrow.card").count() >= 1  # the other pieces are listed too
    bad += _check(page, "12-recovery", seen)
    # projects
    page.goto(page.base + "#/projects")
    page.wait_for_selector("[data-act=proj-new]")
    assert (
        page.locator("[data-act=proj-new]").first.inner_text().strip()
        == txt["proj.add"]
    )
    bad += _check(page, "13-projects", seen)
    page.locator("[data-act=proj-new]").first.click()
    page.wait_for_selector("[data-form=proj-form]")
    assert (
        page.locator("[data-form=proj-form] button[type=submit]").inner_text().strip()
        == txt["proj.add"]
    )
    bad += _check(page, "14-project-new-sheet", seen)
    page.goto(page.base + f"#/project/{server['project']}")
    page.wait_for_selector("#view h1, #view .h1")
    bad += _check(page, "15-project", seen)
    # Settings -> Magazyn: category and section forms
    page.goto(page.base + "#/settings/storage")
    page.wait_for_selector("[data-act=inv-cat-mode][data-v=new]")
    bad += _check(page, "16-settings-storage", seen)
    page.locator("[data-act=inv-cat-mode][data-v=new]").click()
    page.wait_for_selector("[data-form=inv-cat-new]")
    assert (
        page.locator("[data-form=inv-cat-new] button[type=submit]").inner_text().strip()
        == txt["set.inv.create"]
    )
    bad += _check(page, "17-settings-category-form", seen)
    assert (
        page.locator("[data-form=inv-sec-new] button[type=submit]").inner_text().strip()
        == txt["set.sec.add"]
    )
    # a unit page
    page.goto(page.base + f"#/unit/{server['unit']}")
    page.wait_for_selector("[data-act=unit-edit]")
    bad += _check(page, "18-unit", seen)
    # the pop-up (a part row in Find opens it)
    page.goto(page.base + "#/find?q=" + "Etap trzy opornik")
    page.wait_for_selector(".prow-q[data-act=part-peek]")
    # the row's centre is the name link on a phone (stage 6 row), so press the quantity button
    page.locator(".prow-q[data-act=part-peek]").first.click()
    page.wait_for_selector("#sheet .peekcard, .peekcard")
    bad += _check(page, "03-part-popup", seen)
    # the welcome page's last step says "Zacznij"
    page.goto(page.base + "#/welcome")
    page.wait_for_selector("#view")
    bad += _check(page, "19-welcome", seen)
    return bad


@pytest.fixture(scope="module")
def p32_data(server):
    project = _send(
        server, "POST", "/api/hub/projects", {"name": "P32 project", "goal": "labels"}
    )
    _send(
        server,
        "POST",
        f"/api/hub/projects/{project['id']}/items",
        {
            "items": [
                {"wanted": "P32 wanted part", "qty": 2, "part_id": server["parts"][0]}
            ]
        },
    )
    unit = _send(
        server,
        "POST",
        f"/api/hub/parts/{server['parts'][1]}/units",
        {"labels": ["R32"], "note": "p32"},
    )
    # P3.5: the Recovery screen is walked with pieces on it (long codes, two buttons that
    # used to be clipped on the phone)
    _seed_recovery(server)
    return {**server, "project": project["id"], "unit": unit["added"][0]["label"]}


@pytest.mark.parametrize(
    "which,lang", [("desk", "pl"), ("phone", "en"), ("phone", "pl")]
)
def test_p32_no_button_or_chip_is_clipped_and_nothing_scrolls_sideways(
    which, lang, request, p32_data
):
    page = request.getfixturevalue(which)
    page.goto(page.base + "#/find")
    page.evaluate("(l) => localStorage.setItem('hub-lang', l)", lang)
    page.reload()
    seen = []
    bad = _walk(page, p32_data, seen, lang)
    assert len(seen) >= 20
    assert bad == [], bad


# --- P3.4 ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def p34_data(server):
    project = _send(
        server, "POST", "/api/hub/projects", {"name": "P34 project", "goal": "peek"}
    )
    _send(
        server,
        "POST",
        f"/api/hub/projects/{project['id']}/items",
        {
            "items": [
                {"wanted": "P34 wanted part", "qty": 2, "part_id": server["boxpart"]}
            ]
        },
    )
    fixture = Path(__file__).parent / "fixtures" / "assembly" / "nano_leds_button.json"
    out = _send(
        server,
        "POST",
        f"/api/hub/projects/{project['id']}/assembly",
        json.loads(fixture.read_text(encoding="utf-8")),
    )
    return {
        **server,
        "project": project["id"],
        "assembly": out,
        "recovered": _seed_recovery(server),
    }


def _seed_recovery(server) -> list[int]:
    """Two pieces in temporary Recovery slots (made once per server: the P3.2 clipping
    walk and the P3.4 / P3.5 tests share them)."""
    if "_recovered" in server:
        return server["_recovered"]

    async def make():
        store = SqliteStore(server["hub_db"])
        category = (await store.list_categories())[0].id
        ids = []
        for n in (1, 2):
            temp = await rec.ensure_slot(store, f"P1-0{n}")
            piece = await store.create_part(f"P34 recovered {n}", category)
            await store.add_stock(
                piece.id, amount=2, accuracy=Accuracy.EXACT, location_id=temp.id
            )
            ids.append(piece.id)
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        server["_recovered"] = pool.submit(asyncio.run, make()).result()
    return server["_recovered"]


STATE = "() => ({peek: window.hub.state.peek, sheet: window.hub.state.sheet?.kind || null, card: window.hub.state.card?.id ?? null})"


def _st(page) -> dict:
    return page.evaluate(STATE)


def _popup_open(page) -> bool:
    return (
        page.locator("#sheet .peekcard").count() > 0
        and page.locator("#sheet .peekcard").first.is_visible()
    )


def _no_writes_reach_the_server(page):
    """Buttons inside a row must still do their own thing, but not to the shared fixture."""
    page.route(
        "**/api/**",
        lambda r: (
            r.continue_()
            if r.request.method == "GET"
            else r.fulfill(
                status=409,
                content_type="application/json",
                body='{"detail": "p34 test"}',
            )
        ),
    )


def _close_popup(page):
    page.keyboard.press("Escape")
    page.wait_for_function("() => !window.hub.state.peek && !window.hub.state.sheet")
    page.wait_for_function("() => !document.querySelector('#sheet .peekcard')")


def _row_corner(row):
    """A tap on the row itself: its left edge (padding), never a name or a button. Mid-height
    first; where a left-aligned button row (sort mode on a phone) stands there, near the top."""
    row.scroll_into_view_if_needed()
    height = row.bounding_box()["height"]
    ys = [height / 2, 4, height - 4]
    free = row.evaluate(
        """(el, ys) => ys.find((y) => {
          const r = el.getBoundingClientRect();
          const hit = document.elementFromPoint(r.left + 3, r.top + y);
          return hit && el.contains(hit) && !hit.closest('button, a, input, label, .btn');
        })""",
        ys,
    )
    row.click(position={"x": 3, "y": free if free is not None else ys[0]})


def _on_screen(page, name):
    """Screens of the walk: each returns the part it is about (id), after opening itself."""
    d = page.data
    base = page.base
    if name == "find":
        page.goto(base + "#/find?q=P34 box part")
        page.wait_for_selector("#view .prow")
        return {
            "id": d["boxpart"],
            "row": "#view .prow:has(a.nm:text-is('P34 box part'))",
            "name": "a.nm",
            "hash": "/find?q=P34 box part",
        }
    if name == "box":
        page.goto(base + f"#/box/{d['slot']}")
        page.wait_for_selector(".dragrow")
        return {
            "id": d["boxpart"],
            "row": f".dragrow[data-part='{d['boxpart']}'] .prow",
            "name": "a.nm",
        }
    if name == "sort":
        page.goto(base + "#/sort")
        page.wait_for_selector("[data-act=sort-pick]")
        if not page.locator("[data-act=sort-put]").count():
            page.locator("[data-act=sort-pick]").first.click()
            page.wait_for_selector("[data-act=ch-place-box]")
            page.locator("[data-act=ch-place-box]", has_text="Karton S3").first.click()
            page.wait_for_selector("[data-act=sort-put]")
        return {
            "row": "#view .prow:has(a.nm:text-is('Truncation test part 0'))",
            "name": "a.nm",
            "id": None,
        }
    if name == "inbox":
        _on_screen(page, "sort")
        if not page.locator(".inbox-row").count():
            page.locator("[data-act=sort-inbox]").click()
            page.wait_for_selector(".inbox-row")
        return {
            "id": d["boxpart"],
            "row": ".inbox-row:has(a.nm:text-is('P34 box part'))",
            "name": "a.nm",
        }
    if name == "done":
        page.goto(base + "#/add")
        page.wait_for_selector("[data-act=done-toggle]")
        if not page.locator(".qrow:has(a.nm)").count():
            page.locator("[data-act=done-toggle]").click()
        page.wait_for_selector(".qrow:has(a.nm)")
        return {
            "id": d["done"],
            "row": ".qrow:has(a.nm:text-is('P34 done part'))",
            "name": "a.nm",
        }
    if name == "project":
        page.goto(base + f"#/project/{d['project']}")
        page.wait_for_selector("[data-act=pb-parts][data-v=all]")
        page.click(
            "[data-act=pb-parts][data-v=all]"
        )  # the list shows what is still to sort out by default
        page.wait_for_selector(".pline .pchip")
        return {"id": d["boxpart"], "row": ".pline .pchip", "name": "a.nm"}
    if name == "assembly":
        page.goto(base + f"#/project/{d['project']}/assembly")
        page.wait_for_selector("[data-act=asm-go][data-v=s03]")
        page.click("[data-act=asm-go][data-v=s03]")
        page.wait_for_selector(".asm-part .pchip")
        return {"id": d["resistor"], "row": ".asm-part .pchip", "name": "a.nm"}
    if name == "recovery-others":
        page.goto(base + "#/recovery")
        page.wait_for_selector(".qrow.card .qopen")
        return {"id": d["recovered"][1], "row": ".qrow.card .qopen", "name": "a.nm"}
    if name == "recovery-current":
        page.goto(base + "#/recovery")
        page.wait_for_selector("article.current")
        return {
            "id": d["recovered"][0],
            "row": "article.current .prop-photo",
            "name": "article.current h3 a",
        }
    if name == "history":
        page.goto(base + "#/history")
        page.wait_for_selector("#hist-find")
        name = "a.nm:text-is('Rezystor 330 Ω')"
        page.wait_for_selector(f".hist.open {name}")
        return {"id": d["resistor"], "row": f".hist.open:has({name})", "name": name}
    raise AssertionError(name)


SCREENS = [
    "find",
    "box",
    "sort",
    "inbox",
    "done",
    "project",
    "assembly",
    "recovery-others",
    "recovery-current",
    "history",
]


def _walk_one(page, name):
    """(a) the name opens the card, (b) the row opens the pop-up, in that screen."""
    spec = _on_screen(page, name)
    row, link = page.locator(spec["row"]).first, None
    link = (
        row.locator(spec["name"]).first
        if not spec["name"].startswith("article")
        else page.locator(spec["name"]).first
    )
    # the part this row is about: the link says it
    href = link.get_attribute("href")
    pid = int(re.fullmatch(r"#/part/(\d+)", href).group(1))
    assert (
        link.evaluate("e => e.tagName") == "A"
        and link.get_attribute("data-act") == "peek-full"
    ), name
    if spec["id"] is not None:
        assert pid == spec["id"], (name, pid)
    before = _hash(page)
    # (b) the row, outside the name -> the pop-up of that part, the address stays
    _row_corner(row)
    page.wait_for_function("() => window.hub.state.peek")
    assert _st(page)["peek"] == pid and _hash(page) == before, name
    page.wait_for_selector("#sheet .peekcard")
    _close_popup(page)
    # (a) the name -> the full card, no pop-up
    link = (
        row.locator(spec["name"]).first
        if not spec["name"].startswith("article")
        else page.locator(spec["name"]).first
    )
    # (asked before the click: a name outside a list row is a plain link, and with the
    # route cross-fade off in tests the old screen is gone as soon as it is clicked)
    in_row = link.evaluate("e => !!e.closest('.prow')")
    link.click()
    if page.evaluate("matchMedia('(pointer: coarse)').matches") and in_row:
        # Stage 6B: on a touch device the name inside a list row is not a separate target — the
        # row opens the pop-up and the full card is one tap further, from the pop-up's title.
        page.wait_for_function("() => window.hub.state.peek")
        assert _st(page)["peek"] == pid and _hash(page) == before, name
        page.locator("#sheet .peekcard a.ptitle").click()
    page.wait_for_function(
        "(id) => location.hash === '#/part/' + id && window.hub.state.card?.id === id",
        arg=pid,
    )
    page.wait_for_selector("#view .h1")
    page.wait_for_function(
        "() => !window.hub.state.peek && !document.querySelector('#sheet .peekcard')"
    )
    assert _st(page)["peek"] is None and not _popup_open(page), name
    return spec, pid


@pytest.mark.parametrize("name", SCREENS)
def test_p34_name_opens_the_card_and_the_row_the_popup_desk(desk, p34_data, name):
    desk.data = p34_data
    _walk_one(desk, name)


@pytest.mark.parametrize("name", ["find", "box", "sort", "done", "project", "inbox"])
def test_p34_name_opens_the_card_and_the_row_the_popup_phone(phone, p34_data, name):
    phone.data = p34_data
    _walk_one(phone, name)
    # nothing sticks out sideways on the phone either
    phone.goto(phone.base + "#/find")


@pytest.mark.parametrize(
    "name", ["assembly", "recovery-others", "recovery-current", "history"]
)
def test_p34_name_opens_the_card_and_the_row_the_popup_phone_more(
    phone, p34_data, name
):
    phone.data = p34_data
    _walk_one(phone, name)


def _expect_quiet(page, before_hash):
    """After a click on a control inside a row: no pop-up, no card, the address is the same."""
    page.wait_for_timeout(250)
    assert _st(page)["peek"] is None and not _popup_open(page)
    assert _hash(page) == before_hash


def _inner_checks(page, name):
    """(c) a selection / tick / button inside a row does its own thing and opens neither."""
    _on_screen(page, name)
    before = _hash(page)
    if name == "sort":
        row = page.locator(".sortrow:has(a.nm:text-is('Truncation test part 0'))").first
        tick = row.locator("input[data-act=sort-sel]")
        row.locator("label.tick").click()
        assert tick.is_checked()
        _expect_quiet(page, before)
        _no_writes_reach_the_server(page)
        page.locator(
            ".sortrow:has(a.nm:text-is('Truncation test part 0')) [data-act=sort-put]"
        ).first.click()
        _expect_quiet(page, before)
        assert any("/api/" in w for w in page.writes)
    elif name == "inbox":
        _no_writes_reach_the_server(page)
        page.locator(
            ".inbox-row:has(a.nm:text-is('P34 box part')) [data-act=sort-takeout]"
        ).click()
        _expect_quiet(page, before)
        assert any("/api/" in w for w in page.writes)
    elif name == "recovery-others":
        row = page.locator(".qrow.card:has(.qopen)").first
        row.locator("label.tick, .tick").first.click()
        assert row.locator("input[data-act=rec-sel]").is_checked()
        _expect_quiet(page, before)
        other = row.locator(".qopen a.nm").inner_text()
        row.locator("[data-act=rec-pick]").click()
        page.wait_for_function(
            "(n) => document.querySelector('article.current h3')?.innerText.trim() === n",
            arg=other,
        )
        _expect_quiet(page, before)
    elif name == "recovery-current":
        tick = page.locator("article.current .tick").first
        tick.click()
        assert page.locator("article.current input[data-act=rec-sel]").is_checked()
        _expect_quiet(page, before)
    elif name == "history":
        _no_writes_reach_the_server(page)
        page.locator(
            ".hist:has(a.nm:text-is('Rezystor 330 Ω')) [data-act=hist-undo]"
        ).first.click()
        _expect_quiet(page, before)
    else:
        raise AssertionError(name)


@pytest.mark.parametrize(
    "name", ["sort", "inbox", "recovery-others", "recovery-current", "history"]
)
def test_p34_a_control_inside_a_row_opens_neither_desk(desk, p34_data, name):
    desk.data = p34_data
    _inner_checks(desk, name)


@pytest.mark.parametrize("name", ["sort", "inbox", "recovery-others"])
def test_p34_a_control_inside_a_row_opens_neither_phone(phone, p34_data, name):
    phone.data = p34_data
    _inner_checks(phone, name)


def test_p34_find_top_hit_name_is_the_card_link_and_the_block_has_no_peek(
    desk, p34_data
):
    desk.data = p34_data
    desk.goto(desk.base + "#/find?q=P34 box part")
    desk.wait_for_selector(".tophit")
    link = desk.locator(".tophit a.nm")
    assert link.get_attribute("href") == f"#/part/{p34_data['boxpart']}"
    assert link.get_attribute("data-act") == "peek-full"
    before = _hash(desk)
    desk.locator(".tophit").click(
        position={"x": 3, "y": 40}
    )  # the block itself: no pop-up
    _expect_quiet(desk, before)
    link.click()
    desk.wait_for_function(
        "(id) => location.hash === '#/part/' + id", arg=p34_data["boxpart"]
    )
    assert not _popup_open(desk) and _st(desk)["peek"] is None


def test_p34_the_host_chip_in_a_row_opens_the_host_not_the_row_part(desk, p34_data):
    desk.data = p34_data
    desk.goto(desk.base + "#/find?q=P34 inner part")
    row = desk.locator(".prow:has(a.nm:text-is('P34 inner part'))")
    row.locator("a.host").wait_for()
    assert row.locator("a.host").get_attribute("data-act") == "peek-full"
    row.locator("a.host").click()
    desk.wait_for_function(
        "(id) => location.hash === '#/part/' + id && window.hub.state.card?.id === id",
        arg=p34_data["host"],
    )
    assert _st(desk)["peek"] is None and not _popup_open(desk)


def test_p34_card_page_names_go_to_the_card_and_rows_never_open_a_popup(desk, p34_data):
    desk.data = p34_data
    desk.goto(desk.base + f"#/part/{p34_data['host']}")
    desk.wait_for_selector(".inside .irow a.nm")
    link = desk.locator(".inside .irow a.nm").first
    assert (
        link.get_attribute("href") == f"#/part/{p34_data['inner']}"
        and link.get_attribute("data-act") == "peek-full"
    )
    # the row itself is inert on a part page ...
    before = _hash(desk)
    desk.locator(".inside .irow").first.click(position={"x": 3, "y": 10})
    _expect_quiet(desk, before)
    # ... and even a stray row action cannot put the pop-up on top of the page
    desk.evaluate(
        "(id) => { const b = document.createElement('button'); b.id = 'stray'; b.dataset.act = 'part-peek'; b.dataset.v = id; b.textContent = 'x'; document.getElementById('view').append(b); }",
        p34_data["boxpart"],
    )
    desk.click("#stray")
    _expect_quiet(desk, before)
    assert _st(desk)["card"] == p34_data["host"]
    assert desk.locator("#view .h1").first.inner_text().strip() != ""
    link.click()
    desk.wait_for_function(
        "(id) => location.hash === '#/part/' + id && window.hub.state.card?.id === id",
        arg=p34_data["inner"],
    )
    assert not _popup_open(desk)


def test_p34_a_row_tap_inside_an_open_sheet_opens_nothing(desk, p34_data):
    desk.data = p34_data
    desk.goto(desk.base + f"#/box/{p34_data['box']}")
    desk.wait_for_selector("[data-act=box-find-open]")
    desk.locator("[data-act=box-find-open]").first.click()
    desk.wait_for_selector("#ch-part-q")
    desk.fill("#ch-part-q", "Truncation")
    desk.wait_for_selector("#ch-part-list .chprow")
    row = desk.locator("#ch-part-list .chprow").first
    before = _hash(desk)
    # the row holds no pop-up control at all: a pop-up cannot open over a sheet, and a
    # dead button would be a bug (stage 4) — the "#id" chip is a plain link to the card
    assert row.locator("[data-act=part-peek]").count() == 0
    assert row.locator("a.chip[href^='#/part/']").count() == 1
    assert _st(desk)["peek"] is None and _st(desk)["sheet"] == "choose-part"
    # closing the sheet shows no pop-up that was waiting underneath
    desk.keyboard.press("Escape")
    desk.wait_for_function("() => !window.hub.state.sheet")
    desk.wait_for_timeout(300)
    assert _st(desk)["peek"] is None and not _popup_open(desk) and _hash(desk) == before
    # (the finder's row picks as a whole — P4.3 — so it carries no name link to the card)
    desk.locator("[data-act=box-find-open]").first.click()
    desk.fill("#ch-part-q", "Truncation")
    desk.wait_for_selector("#ch-part-list .chprow")
    assert desk.locator("#ch-part-list .chprow a.nm").count() == 0
    # the "#id" link leaves the finder and opens that part's card
    desk.locator("#ch-part-list .chprow a.chip[href^='#/part/']").first.click()
    desk.wait_for_function("() => location.hash.startsWith('#/part/') && !window.hub.state.sheet")


def test_p34_a_sheet_opened_from_the_popup_still_returns_to_it(desk, p34_data):
    desk.data = p34_data
    spec = _on_screen(desk, "find")
    _row_corner(desk.locator(spec["row"]).first)
    desk.wait_for_selector("#sheet .peekcard [data-act=fields]")
    desk.locator("#sheet .peekcard [data-act=fields]").first.click()
    desk.wait_for_selector(FIELDS_NAME)
    assert _st(desk)["sheet"] == "fields" and _st(desk)["peek"] == spec["id"]
    desk.keyboard.press("Escape")
    desk.wait_for_function("() => !window.hub.state.sheet && window.hub.state.peek")
    desk.wait_for_selector("#sheet .peekcard")
    assert _popup_open(desk)


def test_p34_series_row_for_a_part_in_stock_name_card_row_popup(desk, p34_data):
    desk.data = p34_data
    d = p34_data
    desk.goto(desk.base + "#/add/series")
    desk.wait_for_selector("[data-act=series-pick]")
    desk.locator("[data-act=series-pick]").first.click()
    desk.wait_for_selector("[data-act=ch-place-box]")
    desk.locator("[data-act=ch-place-box]", has_text="Karton S3").first.click()
    desk.wait_for_selector("#series-text")
    desk.fill("#series-text", "P34 series part")
    desk.fill("#series-qty", "2")
    desk.keyboard.press("Enter")
    row = desk.locator(".qrow:has(a.nm:text-is('P34 series part'))").first
    row.wait_for()
    link = row.locator("a.nm")
    assert (
        link.get_attribute("href") == f"#/part/{d['series_part']}"
        and link.get_attribute("data-act") == "peek-full"
    )
    before = _hash(desk)
    _row_corner(row)
    desk.wait_for_function("(id) => window.hub.state.peek === id", arg=d["series_part"])
    assert _hash(desk) == before
    _close_popup(desk)
    # the row's own undo button is still its own
    _no_writes_reach_the_server(desk)
    row.locator("[data-act=series-undo]").click()
    _expect_quiet(desk, before)
    link.click()
    desk.wait_for_function(
        "(id) => location.hash === '#/part/' + id", arg=d["series_part"]
    )
    assert not _popup_open(desk)


def test_p34_you_already_have_chip_links_to_the_card(desk, p34_data):
    desk.data = p34_data
    desk.goto(desk.base + "#/add")
    card = desk.locator("article.prop:has-text('P34 merge proposal')").first
    card.wait_for()
    chip = card.locator("a.chip.q-h")
    assert (
        chip.get_attribute("href") == f"#/part/{p34_data['boxpart']}"
        and chip.get_attribute("data-act") == "peek-full"
    )
    chip.click()
    desk.wait_for_function(
        "(id) => location.hash === '#/part/' + id && window.hub.state.card?.id === id",
        arg=p34_data["boxpart"],
    )
    assert not _popup_open(desk) and _st(desk)["peek"] is None


def test_p34_similar_part_sheet_has_a_card_link_next_to_each_choice(desk, p34_data):
    desk.data = p34_data
    d = p34_data
    similar = [
        {
            "id": d["boxpart"],
            "name": "P34 box part",
            "ref": f"/api/hub/parts/{d['boxpart']}",
        },
        {
            "id": d["series_part"],
            "name": "P34 series part",
            "ref": f"/api/hub/parts/{d['series_part']}",
        },
    ]
    desk.route(
        "**/api/proposals/*/approve",
        lambda r: r.fulfill(
            status=409,
            content_type="application/json",
            body=json.dumps({"detail": "similar", "similar": similar}),
        ),
    )
    desk.goto(desk.base + "#/add")
    card = desk.locator("article.prop:has-text('P34 merge proposal')").first
    card.wait_for()
    card.locator("[data-act=prop-approve]").first.click()
    desk.wait_for_selector("[data-act=prop-same]")
    assert (
        desk.locator("[data-act=prop-same]").count() == 2
    )  # the choice is still the whole button
    links = desk.locator("#sheet a[data-act=peek-full]")
    assert links.count() == 2
    assert links.nth(0).get_attribute("href") == f"#/part/{d['boxpart']}"
    assert links.nth(0).inner_text().strip() == _texts("en")["manual.open_card"]
    links.nth(1).click()
    desk.wait_for_function(
        "(id) => location.hash === '#/part/' + id && !window.hub.state.sheet",
        arg=d["series_part"],
    )
    assert not _popup_open(desk)


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p34_keyboard_the_peek_button_and_the_name_are_both_reachable(
    which, request, p34_data
):
    page = request.getfixturevalue(which)
    page.data = p34_data
    for name in ("find", "project", "done", "history"):
        spec = _on_screen(page, name)
        row = page.locator(spec["row"]).first
        link = row.locator(spec["name"]).first
        link.focus()
        page.keyboard.press("Tab")
        reached = page.evaluate(
            "() => document.activeElement.className + ' ' + document.activeElement.dataset.act"
        )
        assert "part-peek" in reached and document_tag(page) == "BUTTON", (
            name,
            reached,
        )
        page.keyboard.press("Enter")
        page.wait_for_function("() => window.hub.state.peek")
        assert _popup_open(page), name
        _close_popup(page)
        row.locator(spec["name"]).first.focus()
        page.keyboard.press("Enter")
        page.wait_for_function("() => location.hash.startsWith('#/part/')")
        assert not _popup_open(page) and _st(page)["peek"] is None, name


def document_tag(page) -> str:
    return page.evaluate("() => document.activeElement.tagName")


def test_p34_static_names_are_real_links_and_no_anchor_carries_the_row_action():
    pl, en = _texts("pl"), _texts("en")
    assert "{name}" in pl["a11y.part_peek"] and "{name}" in en["a11y.part_peek"]
    for path in sorted(HUB2.glob("*.js")):
        code = path.read_text(encoding="utf-8")
        # the row action is never on an anchor (an anchor cannot hold the name link) ...
        assert not re.search(r"<a\b[^>]*data-act=\"part-peek\"", code), path.name
        # ... a link with the name action is a real address, so middle-click / a new tab work
        for tag in re.findall(r"<a\b[^>]*data-act=\"peek-full\"[^>]*>", code):
            assert re.search(r'href="#/(part/\$\{|find\?cat)', tag), (path.name, tag)
        if path.name != "chat.js":  # (chat chips are out of scope)
            assert not re.search(
                r"<button\b[^>]*>(?:(?!</button>).)*?<a\s", code, re.S
            ), path.name
    core = _read("core.js")
    assert (
        "export function partLink(" in core and "export function partChipLink(" in core
    )
    assert 'href="#/part/${id}" data-act="peek-full"' in core
    assert re.search(
        r'<a class="chip bx host" href="#/part/\$\{h\.host\}" data-act="peek-full"',
        core,
    )
    # the whole-row button variant of partRow had no caller and is gone
    assert (
        "export function partRow(p" in core
        and 'prow" data-act="${action' not in core
    )
    # every place of the P3.4 table builds its name through the shared helpers
    for name, needle in (
        ("find.js", "partLink(p.id, p.name)"),
        ("boxes.js", "partLink(p.id, p.name)"),
        ("add.js", "partLink(r.part_id"),
        ("recovery.js", "partLink(slot.part_id"),
        ("recovery.js", "partLink(s.part_id"),
        ("settings.js", "partLink(partId"),
        ("series.js", "partLink(r.part_id"),
        ("assembly.js", "partChipLink(pl"),
        ("projects.js", "partChipLink(p"),
    ):
        assert needle in _read(name), (name, needle)
    # selection targets stay whole-row buttons
    assert 'class="pick chpart" data-act="ch-part-pick"' in _read("choose-part.js")
    # the pop-up action does nothing under an open sheet or on a part page
    card = _read("card.js")
    assert (
        "if (state.sheet || /^#\\/part\\//.test(location.hash)) return false;" in card
    )


# --- P3.5 ---------------------------------------------------------------------
#
# One back. In a sheet or a step flow the control comes from `backBtn()` (one
# class, one label, the top-left slot of the sheet); on a full screen the link
# comes from `backLink()` and returns to the page the person came from.

P35_SHOTS = SHOTS_ROOT / "p35-shots"
BACK_LINK = "#view a.back[data-act=back]"
SHEET_BACK = "#sheet .sheet > button.back"


@pytest.fixture(scope="module")
def p35_data(p34_data):
    unit = _send(
        p34_data,
        "POST",
        f"/api/hub/parts/{p34_data['parts'][1]}/units",
        {"labels": ["R35"], "note": "p35"},
    )
    return {**p34_data, "unit": unit["added"][0]["label"]}


def _pl(page):
    """Polish is what the owner reads; the browser would start in English."""
    page.goto(page.base + "#/find")
    page.evaluate("() => localStorage.setItem('hub-lang', 'pl')")
    page.reload()
    page.wait_for_function(
        "() => window.hub && window.hub.t('common.back') === 'Wstecz'"
    )


def _hash_is(page, expected):
    page.wait_for_function("(h) => location.hash === h", arg=expected)


def _now_hash(page) -> str:
    return page.evaluate("() => location.hash")


def _shot(page, name):
    if SHOTS_ROOT.exists() and page.viewport_size["width"] == 390:
        P35_SHOTS.mkdir(parents=True, exist_ok=True)
        page.wait_for_timeout(450)
        page.screenshot(path=str(P35_SHOTS / f"{name}.png"))


# -- static --


def test_p35_texts_and_the_shared_helpers():
    pl, en = _texts("pl"), _texts("en")
    assert (pl["common.back"], en["common.back"]) == ("Wstecz", "Back")
    assert (pl["common.back_page"], en["common.back_page"]) == ("Wróć", "Back")
    core = _read("core.js")
    assert (
        "export const backBtn = (act, v = null)" in core
        and "export const backLink = (href, act = 'back')" in core
    )
    assert (
        'class="btn quiet back"' in core
        and "t('common.back')" in core
        and "t('common.back_page')" in core
    )


def test_p35_no_template_builds_its_own_back_button():
    for path in sorted(HUB2.glob("*.js")):
        code = path.read_text(encoding="utf-8")
        n = code.count("icon('back')")
        want = {"core.js": 2, "assembly.js": 1}.get(
            path.name, 0
        )  # helpers + assembly's "Previous step"
        assert n == want, (path.name, n)
        # no private "history.length" test: the hub's own index decides (hub.js, navIndex)
        assert "history.length" not in code, path.name
        # the old private labels are not drawn by anyone any more
        for key in (
            "thing.back",
            "wiz.back",
            "welcome.back",
            "manual.back",
            "card.merge_back",
            "card.back",
            "hist.to_part",
            "cam.back_photos",
        ):
            assert f"'{key}'" not in code, (path.name, key)
        for act in ("thing-back", "meas-back", "vf-back", "wiz-back", "welcome-back"):
            assert not re.search(rf'<button[^>]*data-act="{act}"', code), (
                path.name,
                act,
            )
    for name, helper in (
        ("choose-place.js", "backBtn('ch-back')"),  # the box list of a thing is the place window (P4.5)
        ("thing.js", "backBtn('meas-back')"),
        ("thing.js", "backBtn('thing-back')"),
        ("viewfinder.js", "backBtn('vf-back')"),
        ("boxwizard.js", "backBtn('wiz-back')"),
        ("card.js", "backBtn('merge-open')"),
        ("welcome.js", "backBtn('welcome-back')"),
    ):
        assert helper in _read(name), (name, helper)
    # the back action goes by the hub's own index
    shell = _read("hub.js")
    assert "if (navIndex() > 0) { event.preventDefault(); history.back(); }" in shell


# -- (b) full screens: "Back" returns to where the person came from --


def _open_full(page, link):
    """Open the full card from a name link. Stage 6B: on a touch device the name in a list row
    opens the pop-up (one touch rule); the card is one tap further, from the pop-up's title."""
    in_row = link.evaluate("e => !!e.closest('.prow')")
    link.click()
    if in_row and page.evaluate("matchMedia('(pointer: coarse)').matches"):
        page.wait_for_selector("#sheet .peekcard a.ptitle")
        page.locator("#sheet .peekcard a.ptitle").click()


def _name_link(page, spec):
    row = page.locator(spec["row"]).first
    return (
        row.locator(spec["name"]).first
        if not spec["name"].startswith("article")
        else page.locator(spec["name"]).first
    )


@pytest.mark.parametrize("which", ["desk", "phone"])
@pytest.mark.parametrize("name", ["find", "box", "project", "assembly", "history"])
def test_p35_a_part_opened_from_a_screen_goes_back_to_that_screen(
    which, name, request, p35_data
):
    page = request.getfixturevalue(which)
    page.data = p35_data
    spec = _on_screen(page, name)
    before = _now_hash(page)
    _open_full(page, _name_link(page, spec))
    page.wait_for_function(
        "(id) => location.hash === '#/part/' + id && window.hub.state.card?.id === id",
        arg=spec["id"],
    )
    page.wait_for_selector(BACK_LINK)
    assert page.locator("#view a.back").count() == 1
    if name == "find":
        _shot(page, "part-card-top")
    page.locator(BACK_LINK).click()
    _hash_is(page, before)
    page.wait_for_selector(spec["row"])
    if name == "project":
        assert page.locator("[data-act=pb-parts][data-v=all]").count() == 1


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_find_with_a_typed_query_comes_back_with_the_query(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    page.goto(page.base + "#/find")
    page.wait_for_selector("#q")
    page.fill("#q", "Etap trzy opornik")
    page.wait_for_selector("#view .prow a.nm")
    page.wait_for_function("() => location.hash.includes('q=')")
    before = _now_hash(page)
    _open_full(page, page.locator("#view .prow a.nm").first)
    page.wait_for_selector(BACK_LINK)
    page.locator(BACK_LINK).click()
    _hash_is(page, before)
    page.wait_for_selector("#view .prow")
    assert page.input_value("#q") == "Etap trzy opornik"


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_unit_page_back_goes_to_the_card_it_was_opened_from(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    d = p35_data
    page.goto(page.base + f"#/part/{d['parts'][1]}")
    page.wait_for_selector("a[href^='#/unit/']")
    before = _now_hash(page)
    page.locator("a[href^='#/unit/']").first.click()
    page.wait_for_selector("[data-act=unit-edit]")
    assert page.locator("#view a.back").count() == 1
    assert page.locator(BACK_LINK).get_attribute("href") == f"#/part/{d['parts'][1]}"
    # the hierarchy stays: part name > Units
    assert page.locator("#view nav.crumb a:not(.back)").count() == 1
    page.locator(BACK_LINK).click()
    _hash_is(page, before)
    # the error branch has the link too (a label that does not exist)
    page.goto(page.base + "#/unit/Z9999")
    page.wait_for_selector("#view .empty")
    assert (
        page.locator("#view a.back").count() == 1
        and page.locator(BACK_LINK).get_attribute("href") == "#/find"
    )


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_box_pages_back_to_the_box_it_came_from_and_keep_the_hierarchy(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    d = p35_data
    page.goto(page.base + f"#/box/{d['box']}")
    page.wait_for_selector("[data-act=box-find-open]")
    parent = _now_hash(page)
    assert page.locator(BACK_LINK).get_attribute("href") == "#/boxes"
    _shot(page, "box-top")
    page.locator(f"#view a[href='#/box/{d['slot']}']").first.click()
    _hash_is(page, f"#/box/{d['slot']}")
    page.wait_for_selector("[data-act=box-find-open]")
    assert page.locator("#view a.back").count() == 1
    # fallback = the parent box; the hierarchy crumb (Boxes > parent > this one) is still there
    assert page.locator(BACK_LINK).get_attribute("href") == f"#/box/{d['box']}"
    crumb = page.locator("#view nav.crumb")
    assert (
        crumb.locator("a:not(.back)[href='#/boxes']").count() == 1
        and crumb.locator(f"a:not(.back)[href='#/box/{d['box']}']").count() == 1
    )
    assert crumb.locator("span").count() >= 1
    page.locator(BACK_LINK).click()
    _hash_is(page, parent)
    # the hierarchy link works as navigation
    page.goto(page.base + f"#/box/{d['slot']}")
    page.wait_for_selector("[data-act=box-find-open]")
    page.locator("#view nav.crumb a:not(.back)[href='#/boxes']").click()
    _hash_is(page, "#/boxes")


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_project_assembly_shopping_pick_go_back_to_where_they_came_from(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    d = p35_data
    pid = d["project"]
    page.goto(page.base + "#/projects")
    page.wait_for_selector(f"a[href='#/project/{pid}']")
    page.locator(f"a[href='#/project/{pid}']").first.click()
    _hash_is(page, f"#/project/{pid}")
    page.wait_for_selector("[data-act=pb-parts][data-v=all]")
    assert (
        page.locator("#view a.back").count() == 1
        and page.locator(BACK_LINK).get_attribute("href") == "#/projects"
    )
    assert (
        page.locator("#view nav.crumb a:not(.back)[href='#/projects']").count() == 1
    )  # Projects > PRx stays
    _shot(page, "project-top")
    # project -> assembly -> back = the project; project -> picking -> back = the project
    for suffix in ("/assembly", "/pick"):
        page.locator(f"#view a[href='#/project/{pid}{suffix}']").first.click()
        _hash_is(page, f"#/project/{pid}{suffix}")
        # (the old screen stays for a moment while the new one is drawn: wait for the new link)
        page.wait_for_function(
            "(h) => document.querySelector('#view a.back')?.getAttribute('href') === h",
            arg=f"#/project/{pid}",
        )
        assert page.locator("#view a.back").count() == 1, suffix
        page.locator(BACK_LINK).click()
        _hash_is(page, f"#/project/{pid}")
        page.wait_for_selector("[data-act=pb-parts][data-v=all]")
    # the levels of the assembly crumb are still links
    page.goto(page.base + f"#/project/{pid}/assembly")
    page.wait_for_function(
        "() => document.querySelectorAll('#view nav.crumb a:not(.back)').length === 2"
    )
    # the project list's shortcut to shopping, and back
    page.goto(page.base + "#/projects")
    page.wait_for_selector("a[href='#/shopping']")
    page.locator("a[href='#/shopping']").first.click()
    _hash_is(page, "#/shopping")
    page.wait_for_selector("#view nav.crumb")
    assert page.locator("#view a.back").count() == 1
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/projects")


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_add_flows_settings_and_history_go_back(which, request, p35_data):
    page = request.getfixturevalue(which)
    d = p35_data
    # manual add
    page.goto(page.base + "#/add")
    page.wait_for_selector("a[href='#/add/manual']")
    page.locator("a[href='#/add/manual']").first.click()
    _hash_is(page, "#/add/manual")
    page.wait_for_selector("#what")
    assert (
        page.locator("#view a.back").count() == 1
        and page.locator(BACK_LINK).get_attribute("href") == "#/add"
    )
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/add")
    # series add: reached from the manual screen's switch -> back is the manual screen
    page.goto(page.base + "#/add/manual")
    page.wait_for_selector("#what")
    page.evaluate(
        "() => { location.hash = '#/add/series'; }"
    )  # (the switch to it is drawn on wide screens only)
    _hash_is(page, "#/add/series")
    page.wait_for_selector("[data-form=series]")
    assert (
        page.locator("#view a.back").count() == 1
        and page.locator(BACK_LINK).get_attribute("href") == "#/add"
    )
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/add/manual")
    # settings group, with its Settings > group crumb
    page.goto(page.base + "#/settings")
    page.wait_for_selector("a.settile[href='#/settings/storage']")
    page.locator("a.settile[href='#/settings/storage']").first.click()
    _hash_is(page, "#/settings/storage")
    page.wait_for_selector("[data-act=inv-cat-mode][data-v=new]")
    assert (
        page.locator("#view a.back").count() == 1
        and page.locator(BACK_LINK).get_attribute("href") == "#/settings"
    )
    assert page.locator("#view nav.crumb a:not(.back)[href='#/settings']").count() == 1
    _shot(page, "settings-group-top")
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/settings")
    # history of one part: the fixed "Back to the card" button is the shared link now
    page.goto(page.base + f"#/part/{d['parts'][0]}")
    before = _now_hash(page)
    page.wait_for_selector("#view .ptoolbar [data-act=menu-open]")
    page.locator("#view .ptoolbar [data-act=menu-open]").first.click()
    page.locator("#menu a[href^='#/history/part/']").first.click()
    page.wait_for_selector("#hist-find")
    assert page.locator("#view a.back").count() == 1
    assert page.locator(BACK_LINK).get_attribute("href") == f"#/part/{d['parts'][0]}"
    assert page.locator(f"#view a.btn[href='#/part/{d['parts'][0]}']").count() == 0
    page.locator(BACK_LINK).click()
    _hash_is(page, before)


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_a_direct_link_goes_to_the_fixed_parent_and_stays_in_the_app(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    d = p35_data
    page.goto(
        page.base + f"#/part/{d['parts'][0]}"
    )  # the first page of this tab (a QR code, a new tab)
    page.wait_for_selector(BACK_LINK)
    assert page.evaluate("() => history.state?.i ?? 0") == 0
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/find")
    assert page.url.startswith(page.base) and page.locator("#q").count() == 1
    # a unit page opened directly (a first page of its own): the card of its part
    other = page.context.new_page()
    other.goto(page.base + f"#/unit/{d['unit']}")
    other.wait_for_selector("[data-act=unit-edit]")
    other.locator(BACK_LINK).click()
    other.wait_for_function("() => location.hash.startsWith('#/part/')")
    assert other.url.startswith(page.base)


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_a_tab_that_came_from_another_page_never_leaves_the_hub(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    d = p35_data
    page.goto("about:blank")
    page.goto(page.base + f"#/part/{d['parts'][0]}")
    page.wait_for_selector(BACK_LINK)
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/find")
    assert page.url.startswith(page.base)
    # and one step inside the hub still goes back inside the hub
    page.wait_for_selector("#view .prow a.nm")
    _open_full(page, page.locator("#view .prow a.nm").first)
    page.wait_for_selector(BACK_LINK)
    page.locator(BACK_LINK).click()
    _hash_is(page, "#/find")
    assert page.url.startswith(page.base)


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_after_a_reload_back_still_goes_back(which, request, p35_data):
    page = request.getfixturevalue(which)
    page.data = p35_data
    spec = _on_screen(page, "box")
    before = _now_hash(page)
    _open_full(page, _name_link(page, spec))
    page.wait_for_selector(BACK_LINK)
    assert page.evaluate("() => history.state.i") == 1
    page.reload()
    page.wait_for_selector(BACK_LINK)
    assert page.evaluate("() => history.state.i") == 1
    page.locator(BACK_LINK).click()
    _hash_is(page, before)


# every screen of the list has exactly one back link, in the same place (the start of the crumb line)
LINK_SCREENS = [
    ("part/{part}", "#/find"),
    ("unit/{unit}", "#/part/{part1}"),
    ("unit/Z9999", "#/find"),
    ("box/{slot}", "#/box/{box}"),
    ("box/{box}", "#/boxes"),
    ("project/{project}", "#/projects"),
    ("project/{project}/assembly", "#/project/{project}"),
    ("project/{project}/pick", "#/project/{project}"),
    ("shopping", "#/projects"),
    ("add/manual", "#/add"),
    ("add/series", "#/add"),
    ("settings/storage", "#/settings"),
    ("history/part/{part}", "#/part/{part}"),
]
TOP_LEVEL = [
    "find",
    "boxes",
    "add",
    "recovery",
    "projects",
    "history",
    "settings",
    "sort",
]


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_every_listed_screen_has_one_back_link_in_one_place_and_top_screens_none(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    d = p35_data
    fill = {
        "part": d["parts"][0],
        "part1": d["parts"][1],
        "unit": d["unit"],
        "slot": d["slot"],
        "box": d["box"],
        "project": d["project"],
    }
    lefts = []
    for route, fallback in LINK_SCREENS:
        page.goto(page.base + "#/" + route.format(**fill))
        page.wait_for_selector("#view nav.crumb a.back")
        _settle(page, 200)
        assert page.locator("#view a.back").count() == 1, route
        link = page.locator(BACK_LINK)
        assert link.get_attribute("href") == fallback.format(**fill), route
        assert link.inner_text().strip() == page.evaluate(
            "() => window.hub.t('common.back_page')"
        ), route
        # the first thing of the crumb line, and a touch-sized target
        assert page.evaluate(
            "() => document.querySelector('#view nav.crumb').firstElementChild.classList.contains('back')"
        ), route
        page.wait_for_function(
            "() => { const l = document.querySelector('#view nav.crumb a.back'); return l && l.getBoundingClientRect().height > 0; }"
        )
        height, offset = page.evaluate(
            """() => { const l = document.querySelector('#view nav.crumb a.back'), c = l.closest('nav.crumb');
              return [l.getBoundingClientRect().height, l.getBoundingClientRect().x - c.getBoundingClientRect().x]; }"""
        )
        assert height >= 43.5, (route, height)
        lefts.append((route, round(offset, 1)))
        assert page.locator("#view button.back").count() == 0, route
    assert {x for _, x in lefts} == {0}, (
        lefts
    )  # the start of the crumb line, on every screen
    for route in TOP_LEVEL:
        page.goto(page.base + "#/" + route)
        page.wait_for_selector("#view")
        _settle(page, 200)
        assert page.locator("#view .back").count() == 0, route
    # the not-found page keeps its recovery link (a plain link, not the back control)
    page.goto(page.base + "#/no-such-page")
    page.wait_for_selector("#view a[href='#/find']")
    assert page.locator("#view .back").count() == 0


# -- (a) sheets and step flows --


def _check_slot(page, expected_label="Wstecz"):
    page.wait_for_selector(SHEET_BACK)
    page.wait_for_timeout(450)  # the sheet slides in (400 ms): measure it at rest
    back = page.locator(SHEET_BACK)
    assert back.count() == 1
    assert set(back.get_attribute("class").split()) == {"btn", "quiet", "back"}
    assert back.get_attribute("type") == "button"
    assert back.inner_text().strip() == expected_label
    assert back.locator("svg.ic").count() == 1
    box, sheet = back.bounding_box(), page.locator("#sheet .sheet").bounding_box()
    # the top-left area of the sheet, a 44 px target, level with the close cross, clear of the handle and the title
    assert box["x"] - sheet["x"] <= 30 and box["y"] - sheet["y"] <= 30, (box, sheet)
    # the touch target is the button plus its invisible `::before` hit area (stage 3B):
    # the visible shape may be 32/36 px, the target is at least 44 px on a phone
    hit = page.evaluate(
        """() => { const b = document.querySelector('#sheet .sheet > button.back'),
          s = getComputedStyle(b, '::before');
          return [parseFloat(s.width) || 0, parseFloat(s.height) || 0]; }"""
    )
    coarse = page.evaluate("() => matchMedia('(pointer:coarse)').matches")
    assert max(box["width"], hit[0]) >= (43.5 if coarse else 31.5), (box, hit)
    assert max(box["height"], hit[1]) >= (43.5 if coarse else 31.5), (box, hit)
    cross = page.locator("#sheet .sheet > .x").bounding_box()
    assert box["x"] + box["width"] <= cross["x"] and abs(box["y"] - cross["y"]) <= 2, (
        box,
        cross,
    )
    handle = page.locator("#sheet .sheet > .hd")
    if handle.is_visible():
        h = handle.bounding_box()
        assert (
            box["x"] + box["width"] <= h["x"]
            or box["x"] >= h["x"] + h["width"]
            or box["y"] + box["height"] <= h["y"]
        ), (box, h)
    title = page.locator("#sheet .sheet h1, #sheet .sheet h2").first.bounding_box()
    assert title["y"] >= box["y"] + box["height"] - 1, (title, box)
    # reachable by Tab from the sheet itself (the sheet's first focus is not on it, as before)
    assert (
        page.evaluate("() => document.activeElement?.matches('#sheet button.back')")
        is False
    )
    page.locator("#sheet .sheet").focus()
    page.keyboard.press("Tab")
    assert page.evaluate(
        "() => document.activeElement?.matches('#sheet .sheet > button.back')"
    )


def _open_item(page, server):
    page.goto(page.base + f"#/add/item/{server['item']}")
    page.wait_for_selector("#sheet [data-act=thing-box]")


def _kind(page):
    return page.evaluate("() => window.hub.state.sheet?.kind || null")


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_item_sheet_box_picker_and_measure_sheet_have_the_shared_back(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    _pl(page)
    _open_item(page, p35_data)
    page.locator("#sheet [data-act=thing-box]").first.click()
    # the shared place window (P4.5): "No box" is its row
    page.wait_for_selector("#sheet [data-act=ch-place-none]")
    _check_slot(page)
    _shot(page, "item-box-picker")
    # the old private control in the body is gone, the slot one returns to the item sheet
    assert page.locator("#sheet .row [data-act=thing-back]").count() == 0
    page.locator(SHEET_BACK).click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'thing'")
    page.wait_for_selector("#sheet [data-act=thing-measure]")
    page.locator("#sheet [data-act=thing-measure]").first.click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'thing-measure'")
    _check_slot(page)
    assert page.locator("#sheet .sheet .btn.ghost[data-act=thing-back]").count() == 0
    page.locator(SHEET_BACK).click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'thing'")


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_back_with_unsaved_typing_asks_and_discard_goes_back(
    which, request, p35_data
):
    page = request.getfixturevalue(which)
    _pl(page)
    _open_item(page, p35_data)
    page.locator("#sheet [data-act=thing-box]").first.click()
    page.wait_for_selector("#sheet [data-act=ch-place-extra][data-v='1']")
    page.locator("#sheet [data-act=ch-place-extra][data-v='1']").click()
    page.wait_for_selector("#sheet input[name=slot]")
    _check_slot(page)
    assert _kind(page) == "thing-slot-typed"
    # nothing typed: back at once, no question
    page.locator(SHEET_BACK).click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'thing'")
    assert page.locator(BAR).count() == 0
    page.locator("#sheet [data-act=thing-box]").first.click()
    page.locator("#sheet [data-act=ch-place-extra][data-v='1']").click()
    page.fill("#sheet input[name=slot]", "P1-0")
    page.locator(SHEET_BACK).click()
    page.wait_for_selector(BAR)
    assert page.locator(BAR).inner_text().startswith("Odrzucić zmiany?")
    assert _kind(page) == "thing-slot-typed"
    # "Wróć do edycji" keeps the text and the sheet
    page.locator("[data-act=sheet-keep]").click()
    page.wait_for_function("(sel) => !document.querySelector(sel)", arg=BAR)
    assert (
        page.input_value("#sheet input[name=slot]") == "P1-0"
        and _kind(page) == "thing-slot-typed"
    )
    # "Odrzuć zmiany" performs the back step (not a close)
    page.locator(SHEET_BACK).click()
    page.wait_for_selector(BAR)
    page.locator("[data-act=sheet-discard]").click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'thing'")
    assert page.locator("#sheet .sheet").count() == 1 and page.locator(BAR).count() == 0


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_box_wizard_back_keeps_the_typed_sizes(which, request, p35_data):
    page = request.getfixturevalue(which)
    _pl(page)
    d = p35_data
    page.goto(page.base + f"#/box/{d['box']}")
    page.wait_for_selector("[data-act=box-wizard]")
    page.locator("[data-act=box-wizard]").first.click()
    page.wait_for_selector("#wiz-name")
    assert page.locator(SHEET_BACK).count() == 0  # step 1 has nothing to go back to
    page.fill("#wiz-name", "S3 P35 test")
    page.fill("[data-form=wiz-size] [name=rows]", "2")
    page.fill("[data-form=wiz-size] [name=cols]", "3")
    page.locator("[data-form=wiz-size] button[type=submit]").click()
    page.wait_for_selector(".wz-grid")
    _check_slot(page)
    _shot(page, "box-wizard-step2")
    page.locator(SHEET_BACK).click()
    page.wait_for_selector("#wiz-name")
    assert page.input_value("#wiz-name") == "S3 P35 test"
    assert (
        page.input_value("[data-form=wiz-size] [name=rows]") == "2"
        and page.input_value("[data-form=wiz-size] [name=cols]") == "3"
    )
    assert not any(
        w.startswith("POST") and "/boxes" in w for w in page.writes
    )  # nothing was created


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_merge_confirm_back_returns_to_the_part_choice(which, request, p35_data):
    page = request.getfixturevalue(which)
    _pl(page)
    d = p35_data
    page.goto(page.base + f"#/part/{d['parts'][0]}")
    _card_menu(page, "merge-open").click()
    page.wait_for_selector("#ch-part-q")
    assert page.locator(SHEET_BACK).count() == 0
    page.fill("#ch-part-q", "Etap trzy")
    page.wait_for_selector("[data-act=ch-part-pick]")
    page.locator("[data-act=ch-part-pick]").first.click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'merge-confirm'")
    _check_slot(page)
    assert (
        page.locator("#sheet [data-act=merge-open]").count() == 1
    )  # only the slot one
    _shot(page, "merge-confirm")
    page.locator(SHEET_BACK).click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'choose-part'")
    page.wait_for_selector("#ch-part-q")
    assert page.input_value("#ch-part-q") == "Etap trzy"  # the typed text is kept
    assert not any(w.startswith("POST") and "merge" in w for w in page.writes)


def test_p35_welcome_step_back(desk):
    _pl(desk)
    desk.goto(desk.base + "#/welcome")
    desk.wait_for_selector(".welcome")
    assert desk.locator(".welcome .back").count() == 0  # step 1: nothing to go back to
    first = desk.locator(".welcome .lbl.grow").inner_text()
    desk.locator("[data-act=welcome-next]").first.click()
    desk.wait_for_selector(".welcome button.back[data-act=welcome-back]")
    back = desk.locator(".welcome button.back")
    assert (
        set(back.get_attribute("class").split()) == {"btn", "quiet", "back"}
        and back.inner_text().strip() == "Wstecz"
    )
    # the first button of the step row
    assert desk.evaluate(
        "() => document.querySelector('.welcome > .row.wrap').firstElementChild.matches('button.back')"
    )
    assert desk.locator(".welcome .lbl.grow").inner_text() != first
    back.click()
    desk.wait_for_function(
        "(t) => document.querySelector('.welcome .lbl.grow')?.innerText === t",
        arg=first,
    )


def test_p35_manual_add_step_back_keeps_the_typed_fields(phone):
    # Stage 5 (P5.4): adding by hand is one screen on a phone, so there is no step to go back to;
    # the typed text stays when the rarer fields are unfolded.
    _pl(phone)
    phone.goto(phone.base + "#/add/manual")
    phone.wait_for_selector("#what")
    phone.fill("#what", "P35 manual part")
    assert phone.locator("form button.back").count() == 0 and phone.locator("#view .stage").count() == 0
    phone.locator("#view details[data-pf-more] > summary").click()
    phone.wait_for_selector("#view details[data-pf-more][open] [name=notes]")
    assert phone.input_value("#what") == "P35 manual part"
    assert (
        phone.locator("#view a.back").count() == 1
    )  # the page link (top) is a different control


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p35_camera_picker_back_without_a_camera(which, request, p35_data):
    """No camera in the test server: the picker is opened the way `benchPhoto` does (its
    "no camera" branch) from the item sheet. Choosing a camera / the live view cannot run here."""
    page = request.getfixturevalue(which)
    _pl(page)
    _open_item(page, p35_data)
    page.evaluate(
        "(iid) => { window.hub.state.sheet = {kind: 'vf-pick', purpose: {kind: 'new'}, prev: {kind: 'thing', iid}, t: Date.now(), reason: 'test'}; window.hub.render(); }",
        p35_data["item"],
    )
    page.wait_for_selector(SHEET_BACK)
    _check_slot(page)
    page.locator(SHEET_BACK).click()
    page.wait_for_function("() => window.hub.state.sheet?.kind === 'thing'")


def test_p35_phone_long_title_does_not_collide_with_the_back_control(phone):
    _pl(phone)
    phone.goto(phone.base + "#/add")
    phone.wait_for_selector("#view")
    # The inventory arrives after the shell is drawn.
    phone.wait_for_function("() => window.hub?.state?.snap?.parts?.length > 1")
    phone.evaluate(
        "() => { const p = window.hub.state.snap.parts; window.hub.state.sheet = {kind: 'merge-confirm', from: p[0].id, into: p[1].id}; window.hub.render(); }"
    )
    phone.wait_for_selector(SHEET_BACK)
    phone.evaluate(
        "() => { document.querySelector('#sheet .sheet h2').textContent = 'Bardzo długi tytuł okna, który zajmuje kilka wierszy na wąskim ekranie telefonu i nie może wejść pod przycisk'; }"
    )
    _check_slot(phone)
    assert phone.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


# --- P3.6 --------------------------------------------------------------------
# One label path: every "Etykieta" button opens the ONE label sheet (part, box
# and unit), which has one "Drukuj". Nothing here reaches a printer: the print
# requests are answered by the test (page.route) and never go to the server.

P36_SHOTS = SHOTS_ROOT / "p36-shots"
PRINT_URL = re.compile(r"/api/hub/(labels|units/\d+/label)/print$")
PREVIEW_URL = re.compile(r"/api/hub/(labels|units/\d+/label)/preview$")


@pytest.fixture(scope="module")
def p36_data(server):
    unit = _send(
        server,
        "POST",
        f"/api/hub/parts/{server['parts'][2]}/units",
        {"labels": ["L36"]},
    )
    return {
        **server,
        "unit_label": unit["added"][0]["label"],
        "unit_id": unit["added"][0]["id"],
    }


def _lang(page, code):
    page.goto(page.base + "#/find")
    page.evaluate("(c) => localStorage.setItem('hub-lang', c)", code)
    page.reload()
    page.wait_for_function(
        "(c) => window.hub && window.hub.t('common.back') === c",
        arg="Wstecz" if code == "pl" else "Back",
    )


def _rig(page):
    """Answer print requests ourselves; record them and the preview requests."""
    page.prints, page.previews, page.preview_status = [], [], []

    def answer(route):
        request = route.request
        page.prints.append((request.method, request.url, request.post_data_json))
        route.fulfill(
            status=200,
            content_type="application/json",
            body='{"ok": true, "labeled": null}',
        )

    page.route(PRINT_URL, answer)
    page.on(
        "request",
        lambda r: (
            page.previews.append((r.url, r.post_data_json))
            if PREVIEW_URL.search(r.url)
            else None
        ),
    )
    page.on(
        "response",
        lambda r: (
            page.preview_status.append(
                (r.url, r.status, r.headers.get("content-type", ""))
            )
            if PREVIEW_URL.search(r.url)
            else None
        ),
    )


def _sheet_ready(page):
    page.wait_for_selector("#sheet[data-sk=label] #label-img")
    page.wait_for_function(
        "() => { const i = document.getElementById('label-img'); return i && i.complete && i.naturalWidth > 0; }"
    )
    # The request/response listeners of `_rig` run on the Python side and may lag behind the page a
    # little under load: let them catch up with the image that is already on screen.
    for _ in range(100):
        if getattr(page, "previews", None) is None or (page.previews and page.preview_status):
            break
        page.wait_for_timeout(100)


def _open_part(page, data):
    page.goto(page.base + f"#/part/{data['parts'][0]}")
    _card_menu(page, "label-open").click()
    return (
        "/api/hub/labels/preview",
        "/api/hub/labels/print",
        lambda b: b["part_id"] == data["parts"][0] and "fields" in b,
        "#view [data-act=label-open]",
    )


def _box_menu(page, act):
    """Open the "⋯ More: box" menu of a box page and return the locator of its item `act`."""
    page.wait_for_selector("#view .boxacts [data-act=menu-open]")
    page.locator("#view .boxacts [data-act=menu-open]").first.click()
    page.wait_for_selector("#menu .menu")
    return page.locator(f"#menu [data-act={act}]")


def _open_box(page, data):
    page.goto(page.base + f"#/box/{data['box']}")
    _box_menu(page, "label-open-box").click()  # stage 3B: "Label…" is an item of the box's "⋯" menu
    return (
        "/api/hub/labels/preview",
        "/api/hub/labels/print",
        lambda b: b["box_id"] == data["box"] and "part_id" not in b and "fields" in b,
        "#menu [data-act=label-open-box]",
    )


def _open_quick(page, data):
    page.goto(page.base + f"#/box/{data['box']}")
    page.wait_for_selector("#view .boxacts [data-act=menu-open]")
    page.evaluate(
        "(id) => { window.hub.state.sheet = {kind: 'box-quick', box: id}; window.hub.render(); }",
        data["box"],
    )
    page.locator("#sheet[data-sk=box-quick] [data-act=label-open-box]").click()
    return (
        "/api/hub/labels/preview",
        "/api/hub/labels/print",
        lambda b: b["box_id"] == data["box"],
        "#sheet [data-act=label-open-box]",
    )


def _open_unit(page, data):
    page.goto(page.base + f"#/unit/{data['unit_label']}")
    page.locator("#view [data-act=unit-label]").click()
    uid = data["unit_id"]
    return (
        f"/api/hub/units/{uid}/label/preview",
        f"/api/hub/units/{uid}/label/print",
        lambda b: b == {"template": "strip"},
        "#view [data-act=unit-label]",
    )


def _open_bag_ask(page, data):
    page.goto(page.base + f"#/part/{data['parts'][1]}")
    page.wait_for_selector("#view .ptoolbar")
    page.evaluate(
        "(id) => { window.hub.state.sheet = {kind: 'bag-label-ask', part: id, code: 'X1'}; window.hub.render(); }",
        data["parts"][1],
    )
    page.locator("#sheet[data-sk=bag-label-ask] [data-act=label-open]").click()
    return (
        "/api/hub/labels/preview",
        "/api/hub/labels/print",
        lambda b: b["part_id"] == data["parts"][1],
        "#sheet [data-act=label-open]",
    )


ENTRIES = {
    "part": _open_part,
    "box": _open_box,
    "quick": _open_quick,
    "unit": _open_unit,
    "bag_ask": _open_bag_ask,
}


def _entry_button_text(page, entry, data):
    """Open the entry's screen and read the opening button's text, without pressing it."""
    if entry == "part":
        page.goto(page.base + f"#/part/{data['parts'][0]}")
        _card_menu(page, "label-open")
        sel = "#menu [data-act=label-open]"
    elif entry == "box":
        page.goto(page.base + f"#/box/{data['box']}")
        _box_menu(page, "label-open-box")
        sel = "#menu [data-act=label-open-box]"
    elif entry == "quick":
        page.goto(page.base + f"#/box/{data['box']}")
        page.wait_for_selector("#view .boxacts [data-act=menu-open]")
        page.evaluate(
            "(id) => { window.hub.state.sheet = {kind: 'box-quick', box: id}; window.hub.render(); }",
            data["box"],
        )
        sel = "#sheet[data-sk=box-quick] [data-act=label-open-box] b"
    elif entry == "unit":
        page.goto(page.base + f"#/unit/{data['unit_label']}")
        sel = "#view [data-act=unit-label]"
    else:
        page.goto(page.base + f"#/part/{data['parts'][1]}")
        page.wait_for_selector("#view .ptoolbar")
        page.evaluate(
            "(id) => { window.hub.state.sheet = {kind: 'bag-label-ask', part: id, code: 'X1'}; window.hub.render(); }",
            data["parts"][1],
        )
        sel = "#sheet[data-sk=bag-label-ask] [data-act=label-open]"
    page.wait_for_selector(sel)
    return page.locator(sel).first.inner_text().strip()


@pytest.mark.parametrize("entry", list(ENTRIES))
@pytest.mark.parametrize("code,word", [("pl", "Etykieta"), ("en", "Label")])
def test_p36_every_opening_button_is_called_label(entry, code, word, desk, p36_data):
    _lang(desk, code)
    # on the card and on the box page the entry is a menu item, which carries the "…" of a window that opens
    assert _entry_button_text(desk, entry, p36_data) == (
        word + "…" if entry in ("part", "box") else word
    )


@pytest.mark.parametrize("which", ["desk", "phone"])
@pytest.mark.parametrize("entry", list(ENTRIES))
def test_p36_one_sheet_one_print_request(entry, which, request, p36_data):
    page = request.getfixturevalue(which)
    _lang(page, "pl")
    _rig(page)
    preview_path, print_path, body_ok, _sel = ENTRIES[entry](page, p36_data)
    _sheet_ready(page)
    assert page.locator("#sheet").get_attribute("data-sk") == "label"
    assert page.prints == []  # opening prints nothing
    assert page.previews and all(u.endswith(preview_path) for u, _b in page.previews)
    assert page.preview_status and all(
        s == 200 and c.startswith("image/png") for _u, s, c in page.preview_status
    )
    # one print button, called "Drukuj"; the only submit control of the sheet
    submits = page.locator("#sheet button[type=submit]")
    assert submits.count() == 1 and submits.inner_text().strip() == "Drukuj"
    assert page.locator("#sheet button", has_text=re.compile("Drukuj")).count() == 1
    if SHOTS_ROOT.exists() and which == "phone" and entry in ("part", "box", "unit"):
        P36_SHOTS.mkdir(exist_ok=True)
        page.screenshot(path=str(P36_SHOTS / f"label-{entry}.png"))
    page.locator("#label-print").dblclick()
    _closed(page)
    page.wait_for_selector("#toast:not([hidden])")
    assert "Etykieta wysłana" in page.locator("#toast").inner_text()
    page.wait_for_timeout(300)
    assert len(page.prints) == 1
    method, url, body = page.prints[0]
    assert method == "POST" and url.endswith(print_path) and body_ok(body), body
    assert body["template"] in ("strip", "bag", "large")


def test_p36_enter_then_tap_prints_once(desk, p36_data):
    _lang(desk, "pl")
    _rig(desk)
    _open_part(desk, p36_data)
    _sheet_ready(desk)
    desk.locator("#sheet input[name=category]").press("Enter")
    desk.locator("#label-print").click(force=True, no_wait_after=True)
    _closed(desk)
    desk.wait_for_timeout(300)
    assert len(desk.prints) == 1


def test_p36_unit_sheet_has_no_text_fields_and_the_template_is_not_data(desk, p36_data):
    _lang(desk, "pl")
    _rig(desk)
    _open_unit(desk, p36_data)
    _sheet_ready(desk)
    assert desk.locator("#sheet textarea, #sheet input:not([type=hidden])").count() == 0
    assert desk.locator("#sheet option").evaluate_all("o => o.map(x => x.value)") == [
        "strip",
        "bag",
    ]
    assert (
        desk.locator("#sheet h2").inner_text()
        == f"Etykieta dla {p36_data['unit_label']}"
    )
    assert desk.locator("#sheet .sm.mut", has_text="Pasek").count() >= 1  # the hint
    before = len(desk.previews)
    desk.locator("#sheet select[name=template]").select_option("bag")
    for _ in range(50):
        if len(desk.previews) > before:
            break
        desk.wait_for_timeout(100)
    url, body = desk.previews[-1]
    assert url.endswith(
        f"/api/hub/units/{p36_data['unit_id']}/label/preview"
    ) and body == {"template": "bag"}
    _sheet_ready(desk)
    # only the template changed: closing by Escape does not ask
    desk.keyboard.press("Escape")
    _closed(desk)
    assert desk.locator(BAR).count() == 0
    # again, and print the other template
    desk.locator("#view [data-act=unit-label]").click()
    _sheet_ready(desk)
    desk.locator("#sheet select[name=template]").select_option("bag")
    desk.locator("#label-print").click()
    _closed(desk)
    assert desk.prints[-1][2] == {"template": "bag"} and desk.prints[-1][1].endswith(
        f"/units/{p36_data['unit_id']}/label/print"
    )


def test_p36_part_edit_changes_the_preview_and_closing_asks(desk, p36_data):
    _lang(desk, "pl")
    _rig(desk)
    _open_part(desk, p36_data)
    _sheet_ready(desk)
    before = len(desk.previews)
    desk.locator("#sheet textarea[name=name]").fill("Inna nazwa P36")
    for _ in range(50):
        if len(desk.previews) > before:
            break
        desk.wait_for_timeout(100)
    assert desk.previews[-1][1]["fields"]["name"] == "Inna nazwa P36"
    desk.locator("#sheet textarea[name=name]").focus()
    desk.keyboard.press("Escape")
    _bar_shown(desk)
    assert desk.locator(BAR).inner_text().startswith("Odrzucić zmiany?")
    assert desk.prints == []


def test_p36_template_change_on_a_part_is_not_data_either(desk, p36_data):
    _lang(desk, "pl")
    _rig(desk)
    _open_part(desk, p36_data)
    _sheet_ready(desk)
    desk.locator("#sheet select[name=template]").select_option("strip")
    desk.keyboard.press("Escape")
    _closed(desk)
    assert desk.prints == []


@pytest.mark.parametrize("which", ["desk", "phone"])
def test_p36_back_from_the_label_returns_to_the_box_quick_sheet(
    which, request, p36_data
):
    page = request.getfixturevalue(which)
    _lang(page, "pl")
    _rig(page)
    _open_quick(page, p36_data)
    _sheet_ready(page)
    assert page.locator(SHEET_BACK).count() == 1
    assert page.locator(SHEET_BACK).get_attribute("data-act") == "label-back"
    page.locator(SHEET_BACK).click()
    page.wait_for_selector("#sheet[data-sk=box-quick]")
    # and again: the label can still be opened and printed from there
    page.locator("#sheet[data-sk=box-quick] [data-act=label-open-box]").click()
    _sheet_ready(page)
    assert page.prints == []


def test_p36_no_back_control_where_the_sheet_has_no_parent(desk, p36_data):
    _lang(desk, "pl")
    _rig(desk)
    for opener in (_open_part, _open_box, _open_unit, _open_bag_ask):
        opener(desk, p36_data)
        _sheet_ready(desk)
        assert desk.locator(SHEET_BACK).count() == 0, opener.__name__
        desk.evaluate("() => { window.hub.state.sheet = null; window.hub.render(); }")
        _closed(desk)


def test_p36_bag_ask_uses_the_part_it_names(desk, p36_data):
    """`data-v` wins over the open card: the sheet names part 2, the card is part 1."""
    _lang(desk, "pl")
    _rig(desk)
    desk.goto(desk.base + f"#/part/{p36_data['parts'][0]}")
    desk.wait_for_selector("#view .ptoolbar")
    desk.evaluate(
        "(id) => { window.hub.state.sheet = {kind: 'bag-label-ask', part: id, code: 'X1'}; window.hub.render(); }",
        p36_data["parts"][1],
    )
    desk.locator("#sheet[data-sk=bag-label-ask] [data-act=label-open]").click()
    _sheet_ready(desk)
    assert desk.previews[-1][1]["part_id"] == p36_data["parts"][1]


def test_p36_approve_and_print_still_prints_without_the_sheet(desk, p36_data):
    _lang(desk, "pl")
    _rig(desk)
    made = p36_data["parts"][0]
    desk.route(
        re.compile(r"/api/proposals/\d+/approve$"),
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"created": [f"/api/hub/parts/{made}"]}),
        ),
    )
    desk.goto(desk.base + "#/add")
    # "Approve and print the label" is an item of the card's "⋯" menu (stage 3B)
    desk.wait_for_selector(".prop [data-act=menu-open]")
    desk.locator(".prop [data-act=menu-open]").first.click()
    desk.wait_for_selector("#menu [data-act=prop-approve-print]")
    desk.locator("#menu [data-act=prop-approve-print]").click()
    for _ in range(50):
        if desk.prints:
            break
        desk.wait_for_timeout(100)
    assert len(desk.prints) == 1
    method, url, body = desk.prints[0]
    assert (
        method == "POST"
        and url.endswith("/api/hub/labels/print")
        and body == {"part_id": made, "template": "bag"}
    )
    assert desk.locator("#sheet[data-sk=label]").count() == 0


def test_p36_static_one_label_path():
    for path in HUB2.glob("*.js"):
        code = path.read_text(encoding="utf-8")
        assert "unit-label-print" not in code and "unit-label-tpl" not in code, (
            path.name
        )
        assert "kind: 'unit-label'" not in code, path.name
    units = _read("units.js")
    assert "openLabel({unitId" in units
    # only add.js (approve and print) and labels.js call a print URL
    callers = sorted(
        p.name
        for p in HUB2.glob("*.js")
        if re.search(r"/print['`\"]", p.read_text(encoding="utf-8"))
    )
    assert callers == ["add.js", "labels.js"]
    assert "t('bag.ask_print')" not in _read("boxes.js")
    pl, en = _texts("pl"), _texts("en")
    assert pl["label.button"] == "Etykieta" and en["label.button"] == "Label"
    assert pl["bag.ask_print"] == "Drukuj etykietę"  # the key stays, unused


# --- P3.7 ---------------------------------------------------------------------
# One way to say done / failed / busy: the shared runner (`runWrite` in core.js),
# a toast for the outcome of an action, the pressed button spins, a second tap
# on a running action does nothing. The bench modules have no hardware here: their
# endpoints are answered by the test (`page.route`).

CAM_CALL = "**/api/hub/modules/camera/call/**"
TST_CALL = "**/api/hub/modules/tester/call/**"
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cfc0f01f0005000201a5f645400000000049454e44ae426082"
)


def _p37_status(page, keys=("camera", "tester", "battery")):
    """The hub's status with the bench modules online (the test server has none)."""

    def handler(route):
        response = fetch_route(route)
        data = response.json()
        data["modules"] = [{"key": k, "online": True} for k in keys]
        route.fulfill(json=data)

    page.route("**/api/hub/status", handler)


def _p37_hold(page):
    """Requests parked by `hold`: answered by the test when it likes."""
    page.parked = []


def _p37_camera(page, fail=None, hold=(), trash=()):
    """The camera module answered by the test. `fail` maps a path to its error
    text (500 + detail), `hold` lists POST paths that wait in `page.cam['parked']`."""
    page.cam = {
        "posts": [],
        "parked": [],
        "fail": dict(fail or {}),
        "hold": set(hold),
        "trash": list(trash),
    }
    photo = {
        "id": "Z1",
        "camera": "cam1",
        "created": "2026-11-25 10:00:00",
        "markers": [],
        "source": "capture",
        "note": "",
    }
    caps = {"pan": [-170, 170], "tilt": [-30, 90], "zoom": [1, 4]}
    state = {
        "camera": "cam1",
        "pan_deg": 0,
        "tilt_deg": 0,
        "zoom": 1,
        "markers": [],
        "exposure": {"auto": True, "comp": 50},
        "mode": "overhead",
        "autofocus": True,
        "focus": 50,
        "rotate": 0,
        "cols": 12,
        "rows": 8,
        "image": {},
    }
    gets = {
        "state": state,
        "cameras": {
            "cameras": [
                {
                    "id": "cam1",
                    "name": "Cam One",
                    "model": "M1",
                    "connected": True,
                    "resolution": [1920, 1080],
                    "capabilities": caps,
                }
            ]
        },
        "photos": [photo],
        "recovery": [],
        "recovery/locations": {"used": [], "suggestion": "", "slots": []},
        "photos/dir": {"path": "/tmp/p"},
    }

    def handler(route):
        request = route.request
        path = request.url.split("/call/", 1)[1]
        base = path.split("?")[0]
        if request.method == "GET":
            if base == "photos/trash":
                return route.fulfill(json=page.cam["trash"])
            if base in gets:
                return route.fulfill(json=gets[base])
            return route.fulfill(body=_PNG, content_type="image/png")
        page.cam["posts"].append(base)
        if base in page.cam["hold"]:
            page.cam["parked"].append((base, route))
            return None
        if base in page.cam["fail"]:
            return route.fulfill(status=500, json={"detail": page.cam["fail"][base]})
        answers = {
            "photos/delete-many": {"deleted": ["Z1"], "refused": []},
            "photos/restore": {"restored": ["Z1"]},
            "photos/trash/empty": {"removed_files": 1},
            "photos/capture": {"id": "Z2", "camera": "cam1", "markers": []},
        }
        return route.fulfill(json=answers.get(base, {}))

    page.route(CAM_CALL, handler)


def _p37_release(page, base):
    """Answer the parked request(s) of `base` now."""
    for item in [i for i in page.cam["parked"] if i[0] == base]:
        page.cam["parked"].remove(item)
        item[1].fulfill(json={})


def _p37_toast(page):
    return page.locator("#toast")


def _p37_wait_toast(page, text=None):
    page.wait_for_function(
        "(t) => { const e = document.getElementById('toast'); return e && !e.hidden && (!t || e.textContent.includes(t)); }",
        arg=text,
        timeout=5000,
    )


def _p37_camera_page(desk, **kwargs):
    _p37_status(desk)
    _p37_camera(desk, **kwargs)
    _lang(desk, "en")
    desk.goto(desk.base + "#/module/camera")
    desk.wait_for_selector("[data-act=cam-home-save]", timeout=10000)


def test_p37_camera_one_shot_success_is_a_toast_and_goes_to_the_log(desk):
    _p37_camera_page(desk)
    desk.locator("[data-act=cam-home-save]").click()
    _p37_wait_toast(desk, _texts("en")["cam.home_saved"])
    assert "err" not in (_p37_toast(desk).get_attribute("class") or "").split()
    assert (
        desk.locator("#cam-status").inner_text().strip() == _texts("en")["cam.ready"]
    )  # not the status line
    desk.locator("[data-act=cam-log]").click()
    desk.wait_for_selector("#sheet[data-sk=cam-log]")
    assert _texts("en")["cam.home_saved"] in desk.locator("#sheet").inner_text()


def test_p37_camera_failure_is_a_red_toast_that_stays_with_the_servers_reason(desk):
    _p37_camera_page(desk, fail={"work-pose": "Camera says no"})
    desk.locator("[data-act=cam-home-save]").click()
    _p37_wait_toast(desk, "Camera says no")
    assert "err" in (_p37_toast(desk).get_attribute("class") or "").split()
    desk.wait_for_timeout(
        4200
    )  # a success toast is gone after 3.5 s; an error waits to be dismissed
    assert not desk.locator("#toast").evaluate("e => e.hidden")
    desk.locator("[data-act=cam-log]").click()
    desk.wait_for_selector("#sheet[data-sk=cam-log]")
    assert "Camera says no" in desk.locator("#sheet").inner_text()
    desk.locator("#sheet button[data-act=sheet-close]").first.click()
    _closed(desk)
    desk.locator("#toast [data-act=toast-close]").click()
    desk.wait_for_function("document.getElementById('toast').hidden", timeout=3000)


def test_p37_camera_double_tap_on_a_one_shot_sends_one_request_and_the_button_spins(
    desk,
):
    _p37_camera_page(desk, hold={"work-pose"})
    desk.locator("[data-act=cam-home-save]").dblclick()
    for _ in range(40):
        if desk.cam["posts"].count("work-pose"):
            break
        desk.wait_for_timeout(50)
    desk.wait_for_timeout(300)
    assert desk.cam["posts"].count("work-pose") == 1
    assert desk.locator("[data-act=cam-home-save]").get_attribute("aria-busy") == "true"
    assert (
        "busy" not in (desk.evaluate("document.body.className") or "").split()
    )  # the hub is not locked
    _p37_release(desk, "work-pose")
    _p37_wait_toast(desk, _texts("en")["cam.home_saved"])
    # free again: a later tap works
    desk.cam["hold"].clear()
    desk.locator("[data-act=cam-home-save]").click()
    for _ in range(40):
        if desk.cam["posts"].count("work-pose") == 2:
            break
        desk.wait_for_timeout(50)
    assert desk.cam["posts"].count("work-pose") == 2


def test_p37_camera_continuous_controls_are_not_locked_and_say_nothing(desk):
    _p37_camera_page(desk, hold={"move"})
    desk.locator("[data-act=cam-move][data-v='1,0']").click()
    desk.locator("[data-act=cam-move][data-v='1,0']").click()
    desk.locator("[data-act=cam-move][data-v='0,1']").click()
    for _ in range(40):
        if desk.cam["posts"].count("move") == 3:
            break
        desk.wait_for_timeout(50)
    assert (
        desk.cam["posts"].count("move") == 3
    )  # three taps, three requests, none refused
    assert (
        desk.locator("[data-act=cam-move][data-v='1,0']").first.get_attribute(
            "aria-busy"
        )
        is None
    )
    assert desk.locator("#toast").evaluate("e => e.hidden")
    for _base, route in list(desk.cam["parked"]):
        route.fulfill(json={})
    desk.wait_for_timeout(300)
    assert desk.locator("#toast").evaluate(
        "e => e.hidden"
    )  # a pan that worked is not announced
    # the zoom and focus sliders go through the same unlocked path
    desk.cam["hold"].clear()
    desk.evaluate("""() => {
      const el = document.querySelector('[data-cam=zoom]');
      for (const v of ['2', '3']) { el.value = v; el.dispatchEvent(new Event('input', {bubbles: true})); }
    }""")
    for _ in range(40):
        if "zoom" in desk.cam["posts"]:
            break
        desk.wait_for_timeout(50)
    assert "zoom" in desk.cam["posts"]


def test_p37_camera_message_with_one_control_is_a_toast_with_that_action(desk):
    _p37_camera_page(desk)
    desk.goto(desk.base + "#/module/camera/photo/Z1")
    # "Move to the trash" is the last item of the photo's "⋯" menu now (stage 3B)
    desk.wait_for_selector("#cam-body [data-act=menu-open]")
    desk.locator("#cam-body [data-act=menu-open]").click()
    desk.locator("#menu [data-act=cam-del-one]").click()
    _p37_wait_toast(desk, "Z1")
    undo = desk.locator("#toast [data-act=cam-undo-gallery]")
    assert undo.inner_text().strip() == _texts("en")["cam.undo"]
    undo.click()
    for _ in range(40):
        if "photos/restore" in desk.cam["posts"]:
            break
        desk.wait_for_timeout(50)
    assert "photos/restore" in desk.cam["posts"]  # the toast's button works
    _p37_wait_toast(desk, _texts("en")["cam.undone"].split("{")[0].strip())


def test_p37_camera_message_with_two_controls_stays_in_the_status_line(desk):
    _p37_camera_page(desk)
    desk.locator("[data-act=cam-shoot]").click()
    desk.wait_for_selector("#cam-status [data-act=cam-send]")
    assert desk.locator("#cam-status [data-act=cam-open]").count() == 1
    assert desk.locator("#toast").evaluate("e => e.hidden")
    desk.locator("[data-act=cam-log]").click()
    desk.wait_for_selector("#sheet[data-sk=cam-log]")
    assert "Z2" in desk.locator("#sheet").inner_text()  # the log has it all the same


def test_p37_camera_toast_link_goes_to_the_add_item(desk):
    _p37_camera_page(desk)
    desk.evaluate("""async () => {
      const core = await import('/hub2/cam-core.js');
      core.say('Sent <a class="btn quiet" href="#/add/item/77">Open item</a>');
    }""")
    _p37_wait_toast(desk, "Sent")
    desk.locator("#toast [data-act=cam-nav]").click()
    desk.wait_for_function("location.hash.startsWith('#/add/item/77')")


def test_p37_camera_polls_and_progress_stay_in_the_status_line(desk):
    _p37_camera_page(desk)
    desk.evaluate("""async () => {
      const core = await import('/hub2/cam-core.js');
      core.say('Poll news', true, true);
    }""")
    assert desk.locator("#cam-status").inner_text().strip() == "Poll news"
    assert desk.locator("#toast").evaluate("e => e.hidden")


def test_p37_camera_armed_second_tap_survives_the_repaints(desk):
    _p37_camera_page(
        desk,
        trash=[
            {
                "id": "Z9",
                "camera": "cam1",
                "created": "2026-11-25 09:00:00",
                "markers": [],
                "deleted_at": "2026-11-25 11:00:00",
            }
        ],
    )
    desk.goto(desk.base + "#/module/camera/photos")
    desk.wait_for_selector("[data-act=cam-trash-mode]")
    desk.locator("[data-act=cam-trash-mode]").click()
    desk.wait_for_selector("[data-act=cam-trash-empty]")
    sel = "[data-act=cam-trash-empty]"
    desk.locator(sel).click()
    _wait_armed(desk, sel)
    desk.evaluate(
        "async () => (await import('/hub2/cam-core.js')).hook.paint()"
    )  # the camera repaints itself
    desk.wait_for_timeout(200)
    _wait_armed(desk, sel)
    assert "photos/trash/empty" not in desk.cam["posts"]  # arming sent nothing
    desk.wait_for_timeout(500)
    desk.locator(sel).click()
    for _ in range(40):
        if "photos/trash/empty" in desk.cam["posts"]:
            break
        desk.wait_for_timeout(50)
    assert desk.cam["posts"].count("photos/trash/empty") == 1


def test_p37_detached_camera_window_has_a_toast_host_that_works(desk):
    _p37_camera(desk)
    desk.goto(desk.base + "cam-window.html")
    desk.wait_for_selector("#toast", state="attached")
    desk.wait_for_selector("#win-bar [data-act=grid]", timeout=10000)
    desk.evaluate(
        "async () => (await import('/hub2/core.js')).toast('From the window')"
    )
    _p37_wait_toast(desk, "From the window")
    desk.locator("#toast [data-act=toast-close]").click()
    desk.wait_for_function("document.getElementById('toast').hidden", timeout=3000)
    desk.evaluate(
        "async () => (await import('/hub2/core.js')).toast('Bad thing', true)"
    )
    assert "err" in (_p37_toast(desk).get_attribute("class") or "").split()
    # the window's own bar still works with a toast up
    desk.locator("#win-bar [data-act=grid]").click()


def test_p37_toast_without_a_host_does_not_throw(desk):
    desk.goto(desk.base + "#/find")
    desk.wait_for_selector("#q")
    out = desk.evaluate("""async () => {
      const core = await import('/hub2/core.js');
      document.getElementById('toast').remove();
      try { core.toast('x'); core.toast('y', true, {label: 'a', act: 'b'}); core.hideToast(); core.undoToast('z', {batch: 3}); return 'ok'; }
      catch (error) { return String(error); }
    }""")
    assert out == "ok"


# -- the tester ----------------------------------------------------------------


def _p37_tester(desk, hold=(), fail=None):
    desk.tst = {"posts": [], "parked": [], "hold": set(hold), "fail": dict(fail or {})}
    gets = {
        "status": {"mega": {"connected": True}, "t48": {"available": False}},
        "chips": [{"name": "74HC00", "pins": 14}],
    }

    def handler(route):
        request = route.request
        base = request.url.split("/call/api/", 1)[1].split("?")[0]
        if request.method == "GET":
            if base == "events":
                return route.abort()
            if base.startswith("i18n/"):
                return route.fulfill(json={})
            return route.fulfill(json=gets.get(base, []))
        desk.tst["posts"].append(base)
        if base in desk.tst["hold"]:
            desk.tst["parked"].append((base, route))
            return None
        if base in desk.tst["fail"]:
            return route.fulfill(status=500, json={"detail": desk.tst["fail"][base]})
        return route.fulfill(json={"id": 4242, "kind": "component", "ok": True})

    desk.route(TST_CALL, handler)
    _p37_status(desk)
    _lang(desk, "en")
    desk.goto(desk.base + "#/module/tester")
    desk.wait_for_selector("#tst-root", timeout=10000)
    desk.evaluate("""() => {
      const host = document.createElement('div');
      host.id = 'p37tst';
      host.innerHTML = '<button data-act="tst-component">C</button>';
      document.body.append(host);
    }""")


def test_p37_tester_action_error_is_a_red_toast_not_an_inline_line(desk):
    _p37_tester(desk, fail={"component": "Mega unplugged"})
    desk.locator("#p37tst [data-act=tst-component]").click()
    _p37_wait_toast(desk, "Mega unplugged")
    assert "err" in (_p37_toast(desk).get_attribute("class") or "").split()
    desk.wait_for_timeout(300)
    assert desk.locator("#tst-root p.vt").count() == 0
    assert "Mega unplugged" not in desk.locator("#tst-root").inner_text()
    desk.wait_for_timeout(4000)
    assert not desk.locator("#toast").evaluate("e => e.hidden")  # an error stays


def test_p37_tester_same_action_cannot_start_twice_and_cancel_stays_clickable(desk):
    _p37_tester(desk, hold={"component"})
    # two taps in one tick on a button the page does not disable: one request
    desk.evaluate(
        "() => { const b = document.querySelector('#p37tst [data-act=tst-component]'); b.click(); b.click(); }"
    )
    for _ in range(40):
        if desk.tst["posts"].count("component"):
            break
        desk.wait_for_timeout(50)
    desk.wait_for_timeout(300)
    assert desk.tst["posts"].count("component") == 1
    # the run is in flight (the faked endpoint answers late): the hub is not locked, Cancel works
    assert "busy" not in (desk.evaluate("document.body.className") or "").split()
    cancel = desk.locator("#tst-root [data-act=tst-cancel]")
    cancel.wait_for(timeout=3000)
    cancel.click()
    for _ in range(40):
        if "cancel" in desk.tst["posts"]:
            break
        desk.wait_for_timeout(50)
    assert "cancel" in desk.tst["posts"]
    for _, route in list(desk.tst["parked"]):
        route.fulfill(json={"id": 4242, "kind": "component", "ok": True})
    desk.tst["parked"].clear()
    desk.wait_for_timeout(300)
    # after it ends, the action can run again
    desk.tst["hold"].clear()
    desk.locator("#p37tst [data-act=tst-component]").click()
    for _ in range(40):
        if desk.tst["posts"].count("component") == 2:
            break
        desk.wait_for_timeout(50)
    assert desk.tst["posts"].count("component") == 2


# -- raw writes ----------------------------------------------------------------


def test_p37_pick_form_double_submit_sends_one_post(desk):
    posts = []
    parked = []
    part = 4242
    project = {
        "id": 1,
        "ref": "P1",
        "name": "Test",
        "items": [
            {
                "id": 1,
                "part_id": part,
                "wanted": "R 10k",
                "qty": 2,
                "status": "open",
                "picked_at": None,
            }
        ],
    }

    def project_handler(route):
        route.fulfill(json=project)

    def pick_handler(route):
        posts.append(route.request.post_data_json)
        parked.append(route)

    desk.route("**/api/hub/projects/1", project_handler)
    desk.route("**/api/hub/projects/1/pick", pick_handler)
    desk.goto(desk.base + "#/project/1/pick")
    desk.wait_for_selector("form[data-form=pick-number] input")
    desk.fill("form[data-form=pick-number] input", str(part))
    desk.locator("form[data-form=pick-number] [type=submit]").dblclick()
    desk.wait_for_timeout(600)
    assert len(posts) == 1 and posts[0]["part_id"] == part
    assert (
        desk.locator("form[data-form=pick-number] [type=submit]").get_attribute(
            "aria-busy"
        )
        == "true"
    )
    parked[0].fulfill(json={"status": "picked", "take": 2, "item": {"wanted": "R 10k"}})
    desk.wait_for_function(
        "document.querySelector('#view').textContent.includes('R 10k')"
    )
    # a failure is a toast now, red
    desk.unroute("**/api/hub/projects/1/pick")
    desk.route(
        "**/api/hub/projects/1/pick",
        lambda r: r.fulfill(status=500, json={"detail": "Pick refused"}),
    )
    desk.fill("form[data-form=pick-number] input", str(part))
    desk.locator("form[data-form=pick-number] [type=submit]").click()
    _p37_wait_toast(desk, "Pick refused")
    assert "err" in (_p37_toast(desk).get_attribute("class") or "").split()


def test_p37_battery_double_start_sends_one_post(desk):
    posts = []
    parked = []
    unit = {"id": 5, "label": "B1", "battery": True}

    def battery(route):
        url = route.request.url
        if route.request.method == "GET":
            if url.endswith("/battery/units"):
                return route.fulfill(json={"units": [unit], "parts": []})
            if url.endswith("/plan"):
                return route.fulfill(
                    json={
                        "plan": {"current_a": 1, "cutoff_v": 3},
                        "unit": unit,
                        "part": {"id": 1},
                        "precheck": [],
                    }
                )
            return route.fulfill(json={"run": None, "due": []})
        posts.append(url.rsplit("/api/", 1)[-1])
        parked.append(route)
        return None

    desk.route("**/api/hub/battery/**", battery)
    desk.route(
        "**/api/hub/modules/battery/call/**",
        lambda r: r.fulfill(json={"run": None, "samples": []}),
    )
    _p37_status(desk)
    _lang(desk, "en")
    desk.goto(desk.base + "#/module/battery")
    desk.wait_for_selector("#view", timeout=10000)
    desk.wait_for_timeout(800)
    out = desk.evaluate("""async () => {
      const m = await import('/hub2/battery.js');
      const a = m.forms['bat-start']();
      const b = m.forms['bat-start']();
      await new Promise((r) => setTimeout(r, 400));
      return 'ok';
    }""")
    assert out == "ok"
    assert [p for p in posts if p.endswith("/start")] == ["hub/battery/units/5/start"]
    for route in parked:
        route.fulfill(json={"run": {"state": "running"}})
    # self-discharge goes through the same guard
    posts.clear()
    parked.clear()
    desk.evaluate("""async () => {
      const m = await import('/hub2/battery.js');
      m.actions['bat-sd-start'](); m.actions['bat-sd-start']();
      await new Promise((r) => setTimeout(r, 400));
    }""")
    assert [p for p in posts if "self-discharge" in p] == [
        "hub/battery/units/5/self-discharge"
    ]
    for route in parked:
        route.fulfill(json={"values": {}})


def test_p37_add_approve_selection_runs_the_loop_once(desk):
    approved = []

    def approve(route):
        approved.append(route.request.url)
        route.fulfill(json={"created": []})

    desk.route(re.compile(r"/api/proposals/\d+/approve$"), approve)
    desk.goto(desk.base + "#/add")
    desk.wait_for_selector("[data-act=prop-tick-all]", timeout=10000)
    desk.locator("[data-act=prop-tick-all]").first.click()
    desk.wait_for_selector("[data-act=prop-approve-sel]")
    cards = desk.locator("[data-act=prop-tick]").count()
    desk.locator("[data-act=prop-approve-sel]").dblclick()
    desk.wait_for_timeout(1500)
    ids = [u.rsplit("/", 2)[-2] for u in approved]
    assert cards >= 2 and len(ids) == cards, (
        f"{cards} ticked, posted {ids}"
    )  # each once, not twice
    assert len(ids) == len(set(ids))


# -- no dialogs, static --------------------------------------------------------


def _fn_body(src, name):
    m = re.search(
        r"^(?:export )?(?:async )?function " + name + r"\(.*?\n}\n", src, re.S | re.M
    )
    return m.group(0) if m else None


def test_p37_static_camera_and_tester_runners_are_thin_wrappers():
    core = _read("cam-core.js")
    run = _fn_body(core, "run")
    assert run and "runWrite(" in run and "try" not in run and "catch" not in run
    say = _fn_body(core, "say")
    assert say and "toast(" in say
    tester = _fn_body(_read("tester.js"), "run")
    assert tester and "runWrite(" in tester
    assert "ts.error = error.message" not in tester  # the action's failure is a toast
    assert "toast(error.message, true)" in tester
    # the one runner lives in core.js; guarded is built on it, with the same signature
    base = _read("core.js")
    assert "export async function runWrite(work, {" in base
    assert re.search(
        r"export const guarded = \(work, done = ''\) => runWrite\(work, \{done, hub: true\}\);",
        base,
    )
    assert (
        "state.busy = true" in base and base.count("state.busy = true") == 1
    )  # one place sets the hub lock
    for name in (
        "cam-core.js",
        "tester.js",
        "pick.js",
        "battery.js",
        "add.js",
        "thing.js",
        "labels.js",
        "cam-live.js",
        "cam-settings.js",
    ):
        assert "runWrite" in _read(name), name


def test_p37_static_projwork_has_no_private_copy_of_guarded():
    src = _read("projwork.js")
    assert "state.busy" not in src and "classList.add('busy')" not in src
    assert "await guarded(async () => {" in _fn_body(src, "commitUpload")
    for path in HUB2.glob("*.js"):
        if path.name == "core.js":
            continue
        code = path.read_text(encoding="utf-8")
        assert "state.busy = true" not in code, path.name
        assert "classList.add('busy')" not in code, path.name


def test_p37_static_tester_stream_code_is_untouched():
    old = (HUB2.parent / "hub" / "tester.js").read_text(encoding="utf-8")
    new = _read("tester.js")
    for name in (
        "openEvents",
        "closeEvents",
        "play",
        "handle",
        "paintLive",
        "show",
        "cancel",
    ):
        assert _fn_body(old, name) is not None, name
        assert _fn_body(old, name) == _fn_body(new, name), name


def test_p37_static_camera_window_has_the_toast_host():
    html = _read("cam-window.html")
    assert 'id="toast"' in html and 'class="toast"' in html
    js = _read("cam-window.js")
    assert "toast-close" in js and js.index("toast-close") < js.index("!act || !V")
    assert "if (!el) return;" in _read("core.js")


def test_p37_static_every_toast_action_of_the_camera_is_a_known_action():
    """`say()` turns a message's one control into the toast's button: its data-act must exist."""
    acts = set()
    for name in (
        "cam-live.js",
        "cam-photos.js",
        "cam-recovery.js",
        "cam-settings.js",
        "cam-core.js",
        "camera.js",
    ):
        acts.update(re.findall(r"say\(`[^`]*?data-act=\"([\w-]+)\"", _read(name), re.S))
    defined = "".join(
        _read(n)
        for n in (
            "cam-live.js",
            "cam-photos.js",
            "cam-recovery.js",
            "cam-settings.js",
            "camera.js",
        )
    )
    for act in acts | {"cam-nav", "cam-copy"}:
        assert f"'{act}'" in defined, act


# --- P3.8 ---------------------------------------------------------------------
# One copy of every helper that was written twice: clipboard, readable dates,
# "is today", the tick box, form fields, the project "add a line" form. Nothing
# changes for the person; the proof is that the shared helper gives the OLD
# code's output for a table of inputs (the old code is embedded below, copied
# from the version before this item), and that the screens' own tests stay green.


def _p38_defs():
    """name -> list of files that define it at the top level of a module."""
    found: dict[str, list[str]] = {}
    pattern = re.compile(
        r"^(?:export )?(?:async )?function\s+(\w+)"
        r"|^(?:export )?const\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>",
        re.M,
    )
    for path in sorted(HUB2.glob("*.js")):
        for m in pattern.finditer(path.read_text(encoding="utf-8")):
            found.setdefault(m.group(1) or m.group(2), []).append(path.name)
    return found


@pytest.mark.parametrize(
    "name",
    [
        "when",
        "isToday",
        "tickBox",
        "field",
        "copyText",
        "lineAddForm",
        "suggestBox",
        "itemOf",
    ],
)
def test_p38_static_each_merged_helper_is_defined_once(name):
    where = _p38_defs().get(name, [])
    assert len(where) == 1, (name, where)


def test_p38_static_the_clipboard_is_touched_only_in_core():
    for path in HUB2.glob("*.js"):
        code = path.read_text(encoding="utf-8")
        if path.name == "core.js":
            assert (
                code.count("navigator.clipboard") == 1
                and code.count("execCommand('copy')") == 1
            )
        else:
            assert "navigator.clipboard" not in code, path.name
            assert "execCommand" not in code, path.name


def test_p38_static_no_module_redefines_a_core_export():
    core = _read("core.js")
    exported = set(
        re.findall(r"^export (?:async )?(?:function|const|let) (\w+)", core, re.M)
    )
    for name, files in _p38_defs().items():
        if name in exported:
            assert files == ["core.js"], (name, files)


def test_p38_static_pick_has_no_local_send_and_the_renamed_names_are_unique():
    pick = _read("pick.js")
    assert not re.search(r"function send\b", pick) and "sendPick(" in pick
    defs = _p38_defs()
    for old in (
        "askBox",
        "boxLine",
        "waitingRow",
        "haystack",
        "onHand",
        "sectionOf",
        "slotGrid",
        "catKids",
        "dragEnd",
    ):
        assert len(defs.get(old, [])) <= 1, (old, defs.get(old))
    # the core's own `onHand` / `sectionOf` are the only ones with that name
    assert "onHand" not in "".join(
        _read(n)
        for n in ("units.js", "boxes.js", "card.js")
        if "function onHand" in _read(n)
    )
    for name in (
        "cam-core.js",
        "pins.js",
        "review.js",
        "units.js",
        "settings.js",
        "add.js",
    ):
        assert not re.search(
            r"^(const when\b|function when\b|const isToday\b|function isToday\b)",
            _read(name),
            re.M,
        ), name


def test_p38_static_the_back_icon_path_is_written_once():
    core = _read("core.js")
    assert core.count('<path d="M15 5l-7 7 7 7"/>') == 1
    # `back` and `fold` share the one chevron; `undo` (stage 3B) has its own curved arrow
    assert "fold: BACK_PATH" in core and "back: BACK_PATH" in core
    assert not re.search(r"^\s*undo: BACK_PATH", core, re.M)
    assert re.search(r"^\s*undo: '<path d=", core, re.M)


_P38_OLD = r"""
const OLD = {
  // pins.js and review.js (identical bodies)
  whenPins: (iso, language) => {
    const date = new Date(iso || '');
    return Number.isNaN(date.getTime()) ? (iso || '') : date.toLocaleString(language(), {dateStyle: 'medium', timeStyle: 'short'});
  },
  // units.js
  whenUnits: (iso, language, time = false) => {
    const date = new Date(iso || '');
    if (Number.isNaN(date.getTime())) return iso || '';
    return date.toLocaleString(language(), time ? {dateStyle: 'medium', timeStyle: 'short'} : {dateStyle: 'medium'});
  },
  // settings.js (a timestamp without a zone is UTC)
  whenSettings: (iso, language) => {
    if (!iso) return '';
    const date = new Date(iso.includes('T') ? iso : `${iso.replace(' ', 'T')}Z`);
    return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(language(), {dateStyle: 'medium', timeStyle: 'short'});
  },
  // cam-core.js (time only)
  whenCam: (s, language) => {
    const d = new Date(String(s).replace(' ', 'T'));
    return Number.isNaN(d.getTime()) ? s : d.toLocaleTimeString(language(), {hour: '2-digit', minute: '2-digit'});
  },
  // add.js and settings.js
  isTodayAdd: (iso) => iso && new Date(iso).toDateString() === new Date().toDateString(),
  isTodaySettings: (iso) => {
    const d = new Date(iso || '');
    const now = new Date();
    return !Number.isNaN(d.getTime()) && d.toDateString() === now.toDateString();
  },
  // add.js tickBox, recovery.js tick, boxes.js (inline)
  tickBox: (act, id, on, esc, t) => `<label class="tick"><input type="checkbox" data-act="${act}" data-v="${id}"${on ? ' checked' : ''} aria-label="${esc(t('sort.select'))}"></label>`,
  tickInline: (id, on, esc, t) => `<label class="tick"><input type="checkbox" data-act="sort-sel" data-v="${id}"${on ? ' checked' : ''} aria-label="${esc(t('sort.select'))}"></label>`,
  // add.js (manual form), card.js, add.js prop-edit, labels.js
  fieldAdd: (name, label, value, type, esc) => (type === 'area'
    ? `<label class="fld"><span>${esc(label)}</span><textarea class="inp" name="${name}" rows="2">${esc(value)}</textarea></label>`
    : `<label class="fld"><span>${esc(label)}</span><input class="inp" name="${name}" value="${esc(value)}"></label>`),
  fieldCard: (name, label, value, type, esc) => {
    const input = type === 'area'
      ? `<textarea class="inp" name="${name}" rows="3">${esc(value)}</textarea>`
      : `<input class="inp" name="${name}" type="${type}" value="${esc(value)}">`;
    return `<label class="fld"><span>${esc(label)}</span>${input}</label>`;
  },
  fieldProp: (name, label, value, type, esc) => (type === 'area'
    ? `<label class="fld"><span>${esc(label)}</span><textarea class="inp" name="${name}" rows="3">${esc(value ?? '')}</textarea></label>`
    : `<label class="fld"><span>${esc(label)}</span><input class="inp" name="${name}" type="${type}" value="${esc(value ?? '')}"></label>`),
  labelArea: (name, label, value, esc) => `<label class="fld"><span>${esc(label)}</span><textarea class="inp" name="${name}" rows="2">${esc(value || '')}</textarea></label>`,
  labelInput: (name, label, value, esc) => `<label class="fld"><span>${esc(label)}</span><input class="inp" name="${name}" value="${esc(value || '')}"></label>`,
  // projects.js (classic page) and projboard.js (board)
  lineFormClassic: (p, esc, t, icon) => `<form class="card row wrap" data-form="pl-add" style="gap:8px;padding:12px">
          <input class="inp grow" name="wanted" placeholder="${esc(t('proj.add_ph'))}" aria-label="${esc(t('proj.add_label'))}" autocomplete="off" spellcheck="false" required style="flex:1 1 240px">
          <input class="inp num" name="qty" type="number" min="1" step="1" value="1" aria-label="${esc(t('card.quantity'))}">
          <button class="btn" type="submit">${icon('plus')}${esc(t('proj.add_line'))}</button>
          <label class="btn ghost">${icon('file')}${esc(t('proj.import_here'))}<input type="file" accept=".md,text/markdown,text/plain" data-upload="bom-import" data-v="${p.id}" hidden></label>
        </form>`,
  lineFormBoard: (p, esc, t, icon) => `<form class="row wrap padd" data-form="pl-add" style="gap:8px">
        <input class="inp grow" name="wanted" placeholder="${esc(t('proj.add_ph'))}" aria-label="${esc(t('proj.add_label'))}" autocomplete="off" spellcheck="false" required style="flex:1 1 200px">
        <input class="inp num" name="qty" type="number" min="1" step="1" value="1" aria-label="${esc(t('card.quantity'))}">
        <button class="btn" type="submit">${icon('plus')}${esc(t('proj.add_line'))}</button>
        <label class="btn ghost">${icon('file')}${esc(t('proj.import_here'))}<input type="file" accept=".md,text/markdown,text/plain" data-upload="bom-import" data-v="${p.id}" hidden></label>
      </form>`,
};
"""

_P38_EQUIV = (
    _P38_OLD
    + r"""
const core = await import('/hub2/core.js');
const i18n = await import('/hub2/i18n.js');
const projects = await import('/hub2/projects.js');
const {esc, when, isToday, tickBox, field} = core;
const {t, language} = i18n;
const icon = core.icon;
const bad = [];
const same = (what, a, b) => { if (a !== b) bad.push({what, old: a, now: b}); };

const dayOf = (offsetDays) => {
  const d = new Date(); d.setDate(d.getDate() + offsetDays); return d;
};
const local = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const dates = [
  '2026-11-24T10:00:00Z', '2026-11-24T10:00:00+02:00', '2026-11-24T10:00:00', '2026-11-24T10:00:00.123456',
  '2026-11-24 10:00:00', '2026-01-02 03:04:05', '2026-11-24', '2026-12-31T23:30:00Z', '2026-12-31 23:30:00',
  '', null, undefined, 'not a date', '2026-13-45', ' ',
];
for (const v of dates) {
  const k = JSON.stringify(v);
  same('pins ' + k, OLD.whenPins(v, language), when(v));
  same('units date ' + k, OLD.whenUnits(v, language), when(v, {style: 'date'}));
  same('units time ' + k, OLD.whenUnits(v, language, true), when(v));
  same('settings ' + k, OLD.whenSettings(v, language), when(v, {utc: true}));
  // the camera's old version handed a null/undefined back; every caller escapes it
  same('cam ' + k, esc(OLD.whenCam(v, language)), esc(when(v, {style: 'time'})));
}
// today / yesterday / tomorrow, as ISO with and without zone, date only, a time late at night
const nows = [];
for (const off of [-1, 0, 1]) {
  const d = dayOf(off);
  nows.push(d.toISOString(), local(d), `${local(d)}T00:00:01`, `${local(d)}T23:59:59`, `${local(d)} 12:00:00`);
}
for (const v of [...nows, ...dates]) {
  const k = JSON.stringify(v);
  same('isToday settings ' + k, OLD.isTodaySettings(v), isToday(v));
  same('isToday add ' + k, Boolean(OLD.isTodayAdd(v)), isToday(v));
  same('isToday type ' + k, typeof isToday(v), 'boolean');
}
for (const act of ['sort-sel', 'q-tick', 'rec-sel']) {
  for (const id of [1, 42, 'x"y']) {
    for (const on of [true, false]) {
      same('tickBox', OLD.tickBox(act, id, on, esc, t), tickBox(act, id, on));
    }
  }
  same('tickBox inline', OLD.tickInline(7, true, esc, t), tickBox('sort-sel', 7, true));
  same('tickBox inline off', OLD.tickInline(7, false, esc, t), tickBox('sort-sel', 7, false));
}
const values = ['abc', '', null, undefined, 0, 5, `a"b<c&'d`, 'two\nlines'];
for (const v of values) {
  const k = JSON.stringify(v);
  for (const type of ['text', 'area', 'number', 'url']) {
    same('field card ' + type + k, OLD.fieldCard('nm', 'Lbl <x>', v, type, esc), field('nm', 'Lbl <x>', v, type));
    same('field prop ' + type + k, OLD.fieldProp('nm', 'Lbl <x>', v, type, esc), field('nm', 'Lbl <x>', v, type));
  }
  // add.js manual form: the value is read as `fields[name] ?? ''`, no type attribute, two rows
  for (const type of ['text', 'area']) {
    same('field add ' + type + k, OLD.fieldAdd('nm', 'Lbl', v ?? '', type, esc), field('nm', 'Lbl', v ?? '', type === 'area' ? 'area' : null, 2));
  }
  // labels.js
  same('label area ' + k, OLD.labelArea('nm', 'Lbl', v, esc), field('nm', 'Lbl', v || '', 'area', 2));
  same('label input ' + k, OLD.labelInput('nm', 'Lbl', v, esc), field('nm', 'Lbl', v || '', null));
}
const flat = (s) => s.replace(/\s+/g, ' ').trim();
for (const p of [{id: 7}, {id: 123}]) {
  same('line form classic', flat(OLD.lineFormClassic(p, esc, t, icon)), flat(projects.lineAddForm(p)));
  same('line form board', flat(OLD.lineFormBoard(p, esc, t, icon)), flat(projects.lineAddForm(p, {cls: 'row wrap padd', style: 'gap:8px', basis: 200})));
}
return {bad, checked: dates.length * 5 + (nows.length + dates.length) * 3};
"""
)


@pytest.mark.parametrize(
    ("zone", "lang"),
    [
        ("Europe/Warsaw", "pl"),
        ("Pacific/Auckland", "en"),
        ("America/Los_Angeles", "en"),
    ],
)
def test_p38_the_shared_helpers_give_the_old_codes_output(browser, server, zone, lang):
    """`when` (4 old copies + the camera's), `isToday`, `tickBox`, `field` and the
    project line form, against the code they replaced, in a time zone where
    "UTC or local" matters and in both languages."""
    context, page = _page(
        browser,
        server,
        viewport={"width": 1440, "height": 900},
        timezone_id=zone,
        locale=lang,
    )
    try:
        _lang(page, lang)
        page.wait_for_function("window.hub")
        out = page.evaluate("(async () => {" + _P38_EQUIV + "})()")
        assert out["bad"] == [], out["bad"][:5]
        assert out["checked"] > 100
    finally:
        context.close()


def test_p38_when_reads_a_space_separated_timestamp_as_utc_only_when_told_to(desk):
    _lang(desk, "en")
    out = desk.evaluate(
        """async () => {
          const {when} = await import('/hub2/core.js');
          const z = when('2026-11-24T10:00:00Z');
          return [when('2026-11-24 10:00:00', {utc: true}) === z, when('2026-11-24 10:00:00') === when('2026-11-24T10:00:00')];
        }"""
    )
    assert out == [True, True]


# the clipboard: one helper, one toast, the old text of each caller ---------------


def _p38_clip_page(browser, server, **extra):
    context, page = _page(
        browser,
        server,
        viewport={"width": 1440, "height": 900},
        permissions=["clipboard-read", "clipboard-write"],
        **extra,
    )
    return context, page


def _p38_clip(page):
    return page.evaluate("navigator.clipboard.readText()")


def _p38_toast_text(page):
    return page.evaluate("document.querySelector('#toast .grow').textContent")


def test_p38_card_copy_number_and_link_copy_and_show_one_toast(browser, server):
    context, page = _p38_clip_page(browser, server)
    try:
        _lang(page, "en")
        pid = server["parts"][0]
        page.goto(page.base + f"#/part/{pid}")
        page.wait_for_selector("[data-act=copy-text]")
        chip = page.locator("[data-act=copy-text]").first
        number = chip.get_attribute("data-v")
        chip.click()
        page.wait_for_function(
            "(t) => document.querySelector('#toast .grow')?.textContent === t",
            arg=_texts("en")["card.copied"].replace("{text}", number),
        )
        assert _p38_clip(page) == number
        assert page.locator("#toast").count() == 1 and not page.locator(
            "#toast"
        ).evaluate("e => e.hidden")
        # "copy link" has no button on the card today: reach the action the way a button would
        page.evaluate(
            "document.body.insertAdjacentHTML('beforeend', '<button id=cl data-act=copy-link>x</button>')"
        )
        page.locator("#cl").click()
        url = f"{server['base']}/hub2/#/part/{pid}"
        page.wait_for_function(
            "(u) => document.querySelector('#toast .grow')?.textContent === u", arg=url
        )
        assert _p38_clip(page) == url
    finally:
        context.close()


def test_p38_project_shopping_list_copy(browser, server):
    project = _send(
        server, "POST", "/api/hub/projects", {"name": "P38 copy project", "goal": "x"}
    )
    _send(
        server,
        "POST",
        f"/api/hub/projects/{project['id']}/items",
        {"items": [{"wanted": "P38 buy me", "qty": 3}]},
    )
    context, page = _p38_clip_page(browser, server)
    try:
        _lang(page, "en")
        page.goto(page.base + "#/shopping")
        page.wait_for_selector("[data-act=shop-copy]")
        page.locator("[data-act=shop-copy]").click()
        page.wait_for_function(
            "(t) => document.querySelector('#toast .grow')?.textContent === t",
            arg=_texts("en")["proj.copied"],
        )
        text = _p38_clip(page)
        assert "P38 buy me\t3\t" in text
    finally:
        context.close()


def test_p38_copy_without_the_async_clipboard_uses_the_textarea_and_leaves_nothing_behind(
    browser, server
):
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    try:
        page.add_init_script(
            "Object.defineProperty(navigator, 'clipboard', {value: undefined})"
        )
        _lang(page, "en")
        pid = server["parts"][0]
        page.goto(page.base + f"#/part/{pid}")
        page.wait_for_selector("[data-act=copy-text]")
        page.evaluate(
            "window.__copied = null; document.addEventListener('copy', (e) => { window.__copied = document.getSelection().toString(); }, true)"
        )
        page.locator("[data-act=copy-text]").first.click()
        page.wait_for_function(
            "document.querySelector('#toast .grow')?.textContent.length > 0"
        )
        assert page.evaluate("window.__copied") == page.locator(
            "[data-act=copy-text]"
        ).first.get_attribute("data-v")
        assert page.locator("body > textarea").count() == 0
    finally:
        context.close()


def test_p38_camera_copy_toasts_once_and_writes_the_log(browser, server):
    context, page = _p38_clip_page(browser, server)
    try:
        _p37_camera_page(page)
        page.evaluate(
            "document.body.insertAdjacentHTML('beforeend', '<button id=cc data-act=cam-copy data-v=\"Z1-note\">x</button>')"
        )
        page.locator("#cc").click()
        _p37_wait_toast(page, "Z1-note")
        assert _p38_toast_text(page) == _texts("en")["cam.copied"].replace(
            "{text}", "Z1-note"
        )
        assert _p38_clip(page) == "Z1-note"
        page.locator("[data-act=cam-log]").click()
        page.wait_for_selector("#sheet[data-sk=cam-log]")
        assert (
            _texts("en")["cam.copied"].replace("{text}", "Z1-note")
            in page.locator("#sheet").inner_text()
        )
        assert page.locator("[data-act=cam-log]").inner_text().strip() == _texts("en")[
            "cam.log"
        ].replace("{n}", "1")
    finally:
        context.close()


def test_p38_manual_add_form_fields_keep_their_markup(desk):
    _lang(desk, "en")
    desk.goto(desk.base + "#/add/manual")
    desk.wait_for_selector("form[data-form=manual]")
    html = desk.locator("form[data-form=manual]").inner_html()
    # (the hub adds autocomplete/spellcheck attributes after drawing)
    assert re.search(r'<input class="inp" name="name" value="[^"]*"[^>]*>', html)
    assert re.search(r'<textarea class="inp" name="description" rows="2"', html)
    assert 'name="name" type=' not in html and 'name="manufacturer" type=' not in html
