"""Stage 5 of the hub2 rollout, step 2 (docs/formularz-czesci-hub2.md): the part card on the
shared components — "Edit fields" drawn by `part-form.js`, the "Quantity" block's edit row by
`qty.js` with its own form `card-qty`.

Pinned here: the top row of the "Quantity" block (amount chip, "Took one", "Put one back") stays
exactly where it was before the stage (positions measured on the code of 25a8ebd, relative to the
photo); the requests of "Edit fields" and of saving the amount are the same bytes as before.
"""

import asyncio
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import pytest

from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, ldesk, lphone  # noqa: F401

RECORD = os.environ.get("STAGE5_RECORD") == "1"

# Measured with STAGE5_RECORD=1 on the code before step 2 (commit 25a8ebd): the top row of the
# "Quantity" block relative to the card's photo, in CSS pixels.
TOP_ROW = {
    # Re-measured after stage 6A (type scale, 1.5 px chip outline): the same column and sizes,
    # the row sits 1 px higher on the desktop and 3 px lower on the phone, the chip is 2 px narrower.
    "desk": {"chip": {"dx": 701, "dy": 286, "w": 54, "h": 32}, "take": {"dx": 869, "dy": 326, "w": 117, "h": 32},
             "back": {"dx": 994, "dy": 326, "w": 130, "h": 32}},
    "phone": {"chip": {"dx": 20, "dy": 430, "w": 58, "h": 36}, "take": {"dx": 66, "dy": 474, "w": 129, "h": 44},
              "back": {"dx": 203, "dy": 478, "w": 143, "h": 36}},
}


@pytest.fixture(scope="module")
def cparts(server):  # noqa: F811
    """Parts of this file: counted in a box (several, so each test gets a fresh one), about
    some, there are some, and one in two boxes."""

    async def make():
        store = SqliteStore(server["hub_db"])
        cats = await store.list_categories()
        category = next(c for c in cats if c.name == "Moduły").id
        slot = server["slot"]
        out = {"exact": []}
        for i in range(24):
            part = await store.create_part(f"Etap piec karta {i:02d}", category)
            await store.add_stock(part.id, amount=7, accuracy=Accuracy.EXACT, location_id=slot)
            out["exact"].append(part.id)
        approx = await store.create_part("Etap piec okolo", category)
        await store.add_stock(approx.id, amount=40, accuracy=Accuracy.APPROX, location_id=slot)
        out["approx"] = approx.id
        some = await store.create_part("Etap piec jest", category)
        await store.add_stock(some.id, amount=0, accuracy=Accuracy.PRESENT, location_id=slot)
        out["some"] = some.id
        model = await store.create_category("Etap piec model")
        await store.set_category_section(model.id, 3)
        out["model_cat"] = model.id
        out["moduly"] = category
        return out

    with ThreadPoolExecutor(max_workers=1) as pool:
        made = pool.submit(asyncio.run, make()).result()
    made["next"] = 0
    return made


@pytest.fixture
def part(cparts):
    cparts["next"] += 1
    return cparts["exact"][cparts["next"]]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _card(page, part_id):
    seen = []

    def handle(route):
        request = route.request
        seen.append((request.method, request.url, request.post_data_buffer))
        route.continue_()

    page.route("**/api/**", handle)
    _go(page, f"#/part/{part_id}")
    page.wait_for_selector("#view [data-k=qty] .chip.lg")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)
    return seen


TOP = """() => {
  const r = (sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect();
    return {x: b.x + scrollX, y: b.y + scrollY, w: b.width, h: b.height}; };
  const photo = r('#view .phero .pframe') || r('#view .pbig');
  const out = {};
  for (const [k, sel] of [['chip', '#view [data-k=qty] .chip.lg'], ['take', '#view [data-k=qty] [data-act=take]'],
                          ['back', '#view [data-k=qty] [data-act=put-back]'], ['lbl', '#view [data-k=qty] > .lbl, #view [data-k=qty] .secbody > .lbl']]) {
    const b = r(sel);
    out[k] = b && {dx: Math.round(b.x - photo.x), dy: Math.round(b.y - photo.y), w: Math.round(b.w), h: Math.round(b.h)};
  }
  return out;
}"""


def test_stage5_card_top_row_of_the_quantity_block_does_not_move(pg, cparts):
    _card(pg, cparts["exact"][0])
    now = pg.evaluate(TOP)
    key = "desk" if pg.viewport_size["width"] > 500 else "phone"
    if RECORD:
        print(f"\nTOP_ROW[{key!r}] = {json.dumps(now)}")
        return
    want = TOP_ROW[key]
    for name in ("chip", "take", "back"):
        assert now[name] is not None, name
        for dim in ("dx", "dy", "w", "h"):
            assert abs(now[name][dim] - want[name][dim]) <= 1, (name, dim, now[name], want[name])


# --- helpers -----------------------------------------------------------------------------------


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _posts(seen, path_re):
    return [b for m, u, b in seen if m == "POST" and re.fullmatch(path_re, urlparse(u).path)]


def _wait_posts(page, seen, path_re, n=1):
    for _ in range(60):
        if len(_posts(seen, path_re)) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(150)
    return _posts(seen, path_re)


def _js(body):
    """The bytes JSON.stringify sends (no spaces), key order as given."""
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()


QTY = "#view [data-k=qty]"


# --- static ------------------------------------------------------------------------------------


def test_stage5_card_uses_the_shared_components_and_old_controls_are_gone():
    card = _read("card.js")
    assert "partFieldsHtml(" in card and "registerPartForm('fields'" in card
    assert "qtyControl(" in card and 'data-form="card-qty"' in card and "'card-qty':" in card
    for gone in ("'q-kind'", "'q-save'", "state.qKind", "'fields-cat-pick'", "data-act=\"q-kind\"", "t('ai_note.title')"):
        assert gone not in card, gone
    assert "state.qKind" not in _read("hub.js")


# --- the quantity block ------------------------------------------------------------------------


def test_stage5_card_quantity_saves_the_same_bytes_with_the_button_and_with_enter(pg, part):
    seen = _card(pg, part)
    box = pg.locator(QTY)
    assert box.locator("form[data-form=card-qty] .qtyc input[name=qkind][value=exact]").is_checked()
    num = box.locator("#qn")
    assert num.input_value() == "7"
    num.fill("9")
    _tap(pg, box.locator("form[data-form=card-qty] button[type=submit]"))
    posts = _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}/quantity")
    assert posts == [_js({"kind": "exact", "n": 9, "low": False})]
    pg.wait_for_function("document.querySelector('#qn')?.defaultValue === '9'")
    # Enter in the number saves too (the keyboard way of the old "Save")
    pg.locator("#qn").fill("11")
    pg.locator("#qn").press("Enter")
    posts = _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}/quantity", 2)
    assert posts[1] == _js({"kind": "exact", "n": 11, "low": False})


def test_stage5_card_quantity_kind_is_a_radio_that_draws_nothing(pg, part):
    seen = _card(pg, part)
    box = pg.locator(QTY)
    pg.locator("#qn").fill("30")
    marker = pg.evaluate("() => { const f = document.querySelector('form[data-form=card-qty]'); f.dataset.probe = '1'; return 1; }")
    assert marker == 1
    _tap(pg, box.locator("label.segopt", has_text="Około"))
    assert box.locator("input[name=qkind][value=approx]").is_checked()
    # no redraw: the same element, the typed number stays, nothing was sent
    assert pg.evaluate("() => document.querySelector('form[data-form=card-qty]').dataset.probe") == "1"
    assert pg.locator("#qn").input_value() == "30"
    assert _posts(seen, rf"/api/warsztat/parts/{part}/quantity") == []
    _tap(pg, box.locator("form[data-form=card-qty] button[type=submit]"))
    assert _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}/quantity") == [_js({"kind": "approx", "n": 30, "low": False})]
    pg.wait_for_function("document.querySelector('#view [data-k=qty] .chip.lg')?.className.includes('q-a')")
    # "There are some": the number goes out of sight, the request carries n null
    _tap(pg, pg.locator(QTY).locator("label.segopt", has_text="Jest"))
    assert not pg.locator("#qn").is_visible()
    _tap(pg, pg.locator(QTY).locator("form[data-form=card-qty] button[type=submit]"))
    posts = _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}/quantity", 2)
    assert posts[1] == _js({"kind": "some", "n": None, "low": False})


def test_stage5_card_quantity_radios_take_the_keyboard(ldesk, part):
    _card(ldesk, part)
    radio = ldesk.locator(f"{QTY} input[name=qkind][value=exact]")
    radio.focus()
    assert ldesk.evaluate("() => document.activeElement.name") == "qkind"
    ldesk.keyboard.press("ArrowRight")
    assert ldesk.locator(f"{QTY} input[name=qkind][value=approx]").is_checked()
    ring = ldesk.evaluate("() => getComputedStyle(document.activeElement.nextElementSibling).outlineStyle")
    assert ring == "solid"


def test_stage5_card_quantity_row_is_one_line_and_fields_are_not_taller_than_buttons(pg, part):
    _card(pg, part)
    box = pg.locator(QTY)
    seg = box.locator(".qtyc > .seg").bounding_box()
    num = box.locator("#qn").bounding_box()
    save = box.locator("form[data-form=card-qty] button[type=submit]").bounding_box()
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    for el in (seg, num):
        assert el["height"] <= max(save["height"], hit) + 1, (el, save)
    assert abs(num["height"] - hit) <= 1
    if pg.viewport_size["width"] > 500:
        centres = [b["y"] + b["height"] / 2 for b in (seg, num, save)]
        assert max(centres) - min(centres) <= 2, centres
        assert seg["x"] < num["x"] < save["x"]
    # "Running low" is still the last control of the row
    kids = box.locator(".qedit").evaluate("(e) => [...e.children].map((c) => c.dataset.act || c.type || c.className)")
    assert kids[-1] == "low" and kids[-2] == "submit"


def test_stage5_card_quantity_about_is_drawn_from_the_part(ldesk, cparts):
    # an amount "about": the radio and the number come from the part
    _card(ldesk, cparts["approx"])
    assert ldesk.locator(f"{QTY} input[name=qkind][value=approx]").is_checked()
    assert ldesk.locator("#qn").input_value() == "40"


# --- "Edit fields" -----------------------------------------------------------------------------


def _fields(page, part_id):
    seen = _card(page, part_id)
    _tap(page, page.locator("#view [data-act=fields]").first)
    page.wait_for_selector("#sheet form[data-form=fields]")
    return seen


F = "#sheet form[data-form=fields]"


def _save(page):
    _tap(page, page.locator(f"{F} button[type=submit]"))


def test_stage5_card_fields_are_the_shared_set_in_the_shared_order(pg, part):
    _fields(pg, part)
    names = pg.evaluate(
        "(f) => [...document.querySelectorAll(f + ' [name]')].map((e) => e.name).filter((n, i, a) => a.indexOf(n) === i)", F
    )
    shared = ["name", "section", "category", "description", "manufacturer", "mpn", "package", "mount", "notes",
              "datasheet_url", "shop_url"]
    assert names[: len(shared)] == shared, names
    assert names[len(shared):][:1][0].startswith("lot_") and names[-1] == "datasheet_na"
    labels = pg.locator(f"{F} .fld > span").all_inner_texts()
    assert "Uwagi" in labels and "Dział" in labels and "Opis" in labels
    assert pg.locator(f"{F} [data-pf-section] input[name=section]:checked").get_attribute("value") == "1"


def test_stage5_card_fields_send_the_same_bytes_as_before(pg, part):
    seen = _fields(pg, part)
    pg.fill(f"{F} [name=name]", "Etap piec nowa nazwa")
    pg.fill(f"{F} [name=description]", "opis")
    pg.fill(f"{F} [name=notes]", "uwaga")
    pg.fill(f"{F} [name=package]", "TO-92")
    pg.select_option(f"{F} [name=mount]", "THT")
    pg.fill(f"{F} [name=shop_url]", "https://botland.com.pl/x")
    _save(pg)
    posts = _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}")
    # the key order of the old loop: name, what, notes, manufacturer, mpn, package, mount, ...
    assert posts == [_js({"name": "Etap piec nowa nazwa", "what": "opis", "notes": "uwaga", "package": "TO-92",
                          "mount": "THT", "shop_url": "https://botland.com.pl/x"})]


def test_stage5_card_fields_nothing_changed_sends_nothing(ldesk, part):
    seen = _fields(ldesk, part)
    _save(ldesk)
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    assert _posts(seen, rf"/api/warsztat/parts/{part}") == []


def test_stage5_card_fields_category_from_the_window_marks_the_sheet_changed(pg, part, cparts):
    seen = _fields(pg, part)
    pg.fill(f"{F} [name=name]", "Etap piec kat")
    _tap(pg, pg.locator(f"{F} [data-act=pf-cat-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    tranz = pg.evaluate("() => hub.state.snap.categories.find((c) => c.name === 'Tranzystory').id")
    _tap(pg, pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{tranz}']"))
    pg.wait_for_function("hub.state.sheet?.kind === 'fields'")
    assert pg.locator(f"{F} [name=name]").input_value() == "Etap piec kat"
    assert pg.locator(f"{F} input[name=category]").input_value() == str(tranz)
    assert pg.locator(f"{F} [data-pf-cat][data-changed]").count() == 1
    # the category alone makes the sheet "changed": Escape asks first
    pg.fill(f"{F} [name=name]", pg.evaluate(f"() => hub.state.card.name"))
    pg.keyboard.press("Escape")
    pg.wait_for_selector("#sheet .discard")
    pg.locator("#sheet .discard [data-act=sheet-keep]").click()
    _save(pg)
    posts = _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}")
    assert posts == [_js({"category": tranz})]


def test_stage5_card_fields_department_drops_a_category_of_another_one(pg, part, cparts):
    seen = _fields(pg, part)
    _tap(pg, pg.locator(f"{F} [data-pf-section] label.segopt", has_text="Modele"))
    assert pg.locator(f"{F} input[name=category]").input_value() == ""
    assert pg.locator(f"{F} [data-pf-cat][data-changed]").count() == 1
    # another department and no category of it: no request, the reason in a toast
    _save(pg)
    pg.wait_for_selector(".toast", state="visible")
    assert "Wybierz kategorię" in pg.locator(".toast").inner_text()
    assert _posts(seen, rf"/api/warsztat/parts/{part}") == []
    # the window starts in that department and the pick comes back with it
    _tap(pg, pg.locator(f"{F} [data-act=pf-cat-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    _tap(pg, pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{cparts['model_cat']}']"))
    pg.wait_for_function("hub.state.sheet?.kind === 'fields'")
    assert pg.locator(f"{F} [data-pf-section] input[value='3']").is_checked()
    _save(pg)
    assert _wait_posts(pg, seen, rf"/api/warsztat/parts/{part}") == [_js({"category": cparts["model_cat"]})]


def test_stage5_card_fields_picked_category_brings_its_department(ldesk, part, cparts):
    seen = _fields(ldesk, part)
    # the department typed first, then a category of yet another one: the category's wins
    ldesk.locator(f"{F} [data-pf-section] label.segopt", has_text="Narzędzia").click()
    ldesk.locator(f"{F} [data-act=pf-cat-pick]").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    # (the window starts in the typed department; a search looks in all of them)
    ldesk.fill("#ch-cat-q", "Etap piec model")
    ldesk.wait_for_timeout(80)
    ldesk.locator(f"#sheet [data-act=ch-cat-pick][data-v='{cparts['model_cat']}']").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'fields'")
    assert ldesk.locator(f"{F} [data-pf-section] input[value='3']").is_checked()
    assert not ldesk.locator(f"{F} [data-pf-section] input[value='2']").is_checked()
    _save(ldesk)
    assert _wait_posts(ldesk, seen, rf"/api/warsztat/parts/{part}") == [_js({"category": cparts["model_cat"]})]


def test_stage5_card_fields_are_on_the_control_scale(pg, part):
    _fields(pg, part)
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    heights = pg.evaluate(
        "(f) => [...document.querySelectorAll(f + ' input.inp, ' + f + ' select.inp')].filter((e) => e.checkVisibility()).map((e) => [e.name, Math.round(e.getBoundingClientRect().height)])",
        F,
    )
    assert heights and all(abs(h - hit) <= 1 for _, h in heights), heights
    seg = pg.locator(f"{F} [data-pf-section] .seg").bounding_box()
    assert seg["height"] <= hit + 1
    # the category row: "Change" and the name on one line, nothing taller than the button
    row = pg.locator(f"{F} [data-pf-cat] .row").first
    btn = row.locator("[data-act=pf-cat-pick]").bounding_box()
    assert row.bounding_box()["height"] <= max(btn["height"], hit) + 2
