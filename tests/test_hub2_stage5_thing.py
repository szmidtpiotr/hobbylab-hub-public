"""Stage 5 of the hub2 rollout, step 5 (UI; docs/formularz-czesci-hub2.md sections 3 and 4.3): the
amount of a queue item ("This item") on the shared quantity control (`qty.js`), in its own form
`thing-qty` with one "Save"; "Recognise" saves a changed amount first.

The request is `POST /api/intake/{id}/qty` `{qty, kind}`. The server side of `kind` is another step,
so the answer is stubbed here and only the request is checked.
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from tests.test_hub2_stage3 import _jpeg, _read, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_photo import _bench

FORM = "#sheet form[data-form=thing-qty]"


@pytest.fixture(scope="module")
def items(server):  # noqa: F811
    root = Path(server["hub_db"]).parent

    async def make():
        queue = IntakeQueue(Database(root / "bom.db"), root / "photos")
        out = []
        for _ in range(24):
            out.append((await queue.add_photo(_jpeg())).id)
        counted = await queue.add_photo(_jpeg())
        await queue.set_qty(counted.id, 7)
        return {"fresh": out, "counted": counted.id, "next": 0}

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, make()).result()


@pytest.fixture
def item(items):
    items["next"] += 1
    return items["fresh"][items["next"] - 1]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _open(page, iid):
    _bench(page, module=False)
    sent = []

    def reply(route):
        request = route.request
        path = request.url.split("?")[0]
        if request.method == "POST" and path.endswith("/qty"):
            sent.append(("qty", request.post_data))
            route.fulfill(json={"id": iid})
        elif request.method == "POST" and path.endswith("/recognize"):
            sent.append(("recognize", request.url.split("?")[1]))
            route.fulfill(json={"id": iid, "recognize_requested_at": "2026-11-26T12:00:00"})
        else:
            route.fallback()

    page.route(re.compile(r".*/api/intake/\d+/(qty|recognize)(\?.*)?$"), reply)
    _go(page, "#/add")
    page.wait_for_function("hub.state.snap")
    page.evaluate("async (iid) => { const m = await import('/hub2/thing.js'); m.openThing(iid); hub.render(); }", iid)
    page.wait_for_selector(FORM)
    page.wait_for_timeout(150)
    return sent


def _wait(page, sent, kind, n=1):
    for _ in range(50):
        if len([s for s in sent if s[0] == kind]) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(100)
    return [b for k, b in sent if k == kind]


def _save(page):
    _tap(page, page.locator(f"{FORM} button[type=submit]"))


# --- static ------------------------------------------------------------------------------------


def test_stage5_thing_uses_the_shared_quantity_control():
    thing = _read("thing.js")
    assert "qtyControl(" in thing and 'data-form="thing-qty"' in thing and "readQty(" in thing
    assert "'thing-qty': async (v)" not in thing and "data-act=\"thing-qty\"" not in thing
    assert "t('thing.qty_save')" not in thing and "t('thing.qty')" not in thing


# --- the request ---------------------------------------------------------------------------------


def test_stage5_thing_counted_amount_is_saved_with_one_save(pg, item):
    sent = _open(pg, item)
    button = pg.locator(f"{FORM} button[type=submit]")
    assert button.inner_text().strip() == "Zapisz" and "pri" not in button.get_attribute("class").split()
    pg.fill(f"{FORM} [name=n]", "12")
    # the shortcuts change the field only
    _tap(pg, pg.locator(f"{FORM} [data-act=qty-step][data-v='+5']"))
    _tap(pg, pg.locator(f"{FORM} [data-act=qty-step][data-v='1']"))
    assert pg.locator(f"{FORM} [name=n]").input_value() == "18"
    assert _wait(pg, sent, "qty", 0) == []
    _save(pg)
    assert _wait(pg, sent, "qty") == ['{"qty":18,"kind":"exact"}']


def test_stage5_thing_about_and_there_are_some(ldesk, items):
    sent = _open(ldesk, items["fresh"][-1])
    ldesk.locator(f"{FORM} label.segopt:has(input[value=approx])").click()
    assert ldesk.locator(f"{FORM} [name=n]").input_value() == "10"  # "about" starts at 10, as adding by hand
    ldesk.locator(f"{FORM} [data-act=qty-step][data-v='=100']").click()
    _save(ldesk)
    ldesk.wait_for_selector(FORM)
    ldesk.locator(f"{FORM} label.segopt:has(input[value=some])").click()
    _save(ldesk)
    assert _wait(ldesk, sent, "qty", 2) == ['{"qty":100,"kind":"approx"}', '{"qty":null,"kind":"some"}']


def test_stage5_thing_empty_number_clears_the_amount(ldesk, items):
    sent = _open(ldesk, items["counted"])
    assert ldesk.locator(f"{FORM} [name=n]").input_value() == "7"
    ldesk.fill(f"{FORM} [name=n]", "")
    ldesk.locator(f"{FORM} [name=n]").press("Enter")  # Enter saves too
    assert _wait(ldesk, sent, "qty") == ['{"qty":null,"kind":"exact"}']


def test_stage5_thing_recognise_saves_a_changed_amount_first(pg, item):
    sent = _open(pg, item)
    pg.fill(f"{FORM} [name=n]", "4")
    _tap(pg, pg.locator("#sheet [data-act=thing-recognize][data-v='1']"))
    _wait(pg, sent, "recognize")
    assert [k for k, _ in sent] == ["qty", "recognize"]
    assert sent[0][1] == '{"qty":4,"kind":"exact"}'


def test_stage5_thing_recognise_without_a_change_sends_no_amount(ldesk, item):
    sent = _open(ldesk, item)
    ldesk.locator("#sheet [data-act=thing-recognize][data-v='1']").click()
    _wait(ldesk, sent, "recognize")
    assert [k for k, _ in sent] == ["recognize"]


def test_stage5_thing_kind_from_the_server_is_drawn(ldesk, items):
    _open(ldesk, items["counted"])
    ldesk.evaluate(
        "async (iid) => { const m = await import('/hub2/add.js'); const it = m.itemOf(iid); it.qty = 40; it.qty_kind = 'approx';"
        " hub.state.sheet = {kind: 'thing', iid, r: 1}; hub.render(); }",
        items["counted"],
    )
    ldesk.wait_for_function("document.querySelector('#sheet form[data-form=thing-qty] input[value=approx]')?.checked")
    assert ldesk.locator(f"{FORM} [name=n]").input_value() == "40"


def test_stage5_thing_typed_amount_asks_before_closing(ldesk, item):
    sent = _open(ldesk, item)
    ldesk.fill(f"{FORM} [name=n]", "9")
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_selector("#sheet .discard")
    ldesk.locator("#sheet .discard [data-act=sheet-discard]").click()
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    assert _wait(ldesk, sent, "qty", 0) == []


def test_stage5_thing_row_fields_not_taller_than_its_buttons(pg, item):
    _open(pg, item)
    sizes = pg.evaluate(
        """(f) => { const box = document.querySelector(f); const h = (e) => Math.round(e.getBoundingClientRect().height);
        return {seg: h(box.querySelector('.seg')), num: h(box.querySelector('input[name=n]')),
                buttons: [...box.querySelectorAll('.btn, .chip-btn')].filter((e) => e.checkVisibility()).map(h)}; }""",
        FORM,
    )
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    top = max(sizes["buttons"] + [hit])
    assert sizes["seg"] <= top + 1 and sizes["num"] <= top + 1 and abs(sizes["num"] - hit) <= 1, sizes
