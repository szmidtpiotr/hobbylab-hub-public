"""Stage 4 of the hub2 rollout, P4.5 and P4.6: ONE place window (`choose-place`,
docs/okna-wyboru-hub2.md 3.5 and 2d) instead of the box list plus the compartment window,
and a new box made only by the box creator.

Same style as `test_hub2_stage4_cat`: static checks plus headless Chromium at 1440x900 and
390x844 (touch) against the throw-away server; every write is captured and compared with what
the old windows sent. Call sites: the part card (put, move, the assistant's "Put in X"), sort
mode, box into box, manual add, a proposal's edit (a form field), series, a queue thing.
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import pytest

from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_cat import _body, _manual, _proposal, _spec, _submit_manual, _tap, _wait, _writes
from tests.test_hub2_stage4_photo import NO_HSCROLL, PRI, _bench

NEW_KEYS = {
    "choose.place.proposed": ("Proponowane", "Proposed"),
    "choose.place.search": ("Szukaj w pudełkach", "Search the boxes"),
    "choose.place.no_match": ("Żadne pudełko nie pasuje", "No box matches"),
    "choose.place.known": ("Tu już leży", "Already lies here"),
    "choose.place.last": ("Tak jak ostatnio", "Same as last time"),
    "choose.place.why_category": ("Tu leży najwięcej części tej kategorii", "Most parts of this category lie here"),
}

# --- static ----------------------------------------------------------------------------


def test_stage4_place_old_controls_are_gone_from_the_code():
    names = ("boxes.js", "card.js", "add.js", "recovery.js", "thing.js", "series.js", "inside.js", "boxwizard.js", "hub.js")
    code = "".join(_read(n) for n in names)
    for gone in (
        "openBoxPicker", "pickers", "'box-pick'", "'cell-pick'", "'pick-box'", "'pick-new-box'", "'box-new'",
        'data-act="box-new"', "'wiz-choose'", "'box-wizard-rec'", "'put-suggested'", "'part-move-suggested'",
        "chooseBox", "finishPick", "BOX_ONLY", "recoveryBoxChosen(Number", "manualBoxChosen", "thingBoxChosen",
        "'box-parent-top'", "'thing-slot-type'", "data-filter=\"pick\"", "boxf.suggested", "wiz.choose_title",
        "POST', '/api/warsztat/boxes', {parent: sheet.parent",
    ):
        assert gone not in code, gone
    for name in ("card.js", "add.js", "recovery.js", "thing.js", "series.js", "inside.js", "boxes.js"):
        assert "openChooser('place'" in _read(name) or "openPlace(" in _read(name), name
    window = _read("choose-place.js")
    assert 'data-choose="place" data-nodirty' in window and "defineChooser('place'" in window
    # the only primary button is the documented `doneButton`
    assert window.count("btn pri") == 1 and "doneButton" in window.split("btn pri")[0][-200:]
    # the exports the inline cards of step 5 need
    for export in ("export function suggestRow", "export function orderSuggest", "export function normSuggest",
                   "export function partSuggest", "export const PLACE_ACTS", "export const SUGGEST_ORDER"):
        assert export in window, export
    # (step 5 added `similar`, Recovery's "boxes of the same category", after the assistant's word)
    assert "['known', 'chosen', 'last', 'assistant', 'new', 'similar']" in window
    # the creator: `then.back`, no "choose" step, no import of Recovery
    wizard = _read("boxwizard.js")
    assert "then.back" in wizard and "export function wizardBack" in wizard and "recovery.js" not in wizard
    assert "wizardBack()" in _read("hub.js")


def test_stage4_place_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en
    for gone in ("boxes.created", "boxes.new_code", "boxf.suggested", "wiz.choose_hint", "wiz.choose_title"):
        assert gone not in pl and gone not in en
    for name in ("choose-place.js", "boxes.js", "card.js", "add.js", "recovery.js", "thing.js", "series.js", "inside.js", "boxwizard.js"):
        keys = set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        assert {k for k in keys if k not in pl or k not in en} == set(), name
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name


# --- fixtures and helpers ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pparts(server, extra):  # noqa: F811
    """Parts that lie in compartment 01 of "Półka P45" (three compartments) AND have a
    loose piece the assistant planned for the box with compartments "Siatka L"."""
    shelf = _call(
        server, "POST", "/api/hub/boxes/layout",
        {"rows": 1, "cols": 3, "cells": [{"r": 0, "c": i, "h": 1, "w": 1} for i in range(3)], "parent": None, "name": "Półka P45"},
    )
    known = shelf["compartments"]["1"] if "1" in shelf["compartments"] else shelf["compartments"][1]

    async def make():
        from bom_agent.store.base import Accuracy

        store = SqliteStore(server["hub_db"])
        category = next(c for c in await store.list_categories() if c.name == "Moduły").id
        ids = []
        for i in range(30):
            part = await store.create_part(f"Miejsce test {i}", category)
            await store.add_stock(part.id, amount=4, accuracy=Accuracy.EXACT, location_id=known)
            await store.add_stock(part.id, amount=2, accuracy=Accuracy.EXACT, location_id=None)
            ids.append(part.id)
        await store.set_placements([(pid, extra["grid"], "pasuje do siatki") for pid in ids], actor="assistant")
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        return {"ids": pool.submit(asyncio.run, make()).result(), "next": 0, "shelf": shelf["box"], "known": known}


@pytest.fixture
def part(pparts):
    pparts["next"] += 1
    return pparts["ids"][pparts["next"] - 1]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _window_ok(page, *, primary=0):
    page.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    page.wait_for_selector("#sheet #ch-place-q")
    sizes = page.evaluate(NO_HSCROLL)
    assert sizes["page"] <= page.viewport_size["width"] and sizes["sheet"] <= 0
    assert page.evaluate(PRI) == primary
    assert page.locator("#sheet #ch-place-q[data-nodirty]").count() == 1


def _kinds(page):
    return page.evaluate("() => [...document.querySelectorAll('#sheet #ch-place-sugs .chplace-sug')].map((e) => e.dataset.kind)")


def _list_box(page, box_id):
    return page.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{box_id}']").first


def _cells(page, box_id):
    return page.evaluate("(id) => hub.state.snap.boxes.filter((b) => b.parent === id).sort((a, b) => a.code.localeCompare(b.code)).map((b) => b.id)", box_id)


def _card(page, part_id):
    seen = _bench(page, module=False)
    _go(page, f"#/part/{part_id}")
    page.wait_for_selector("#view .lotbtns [data-act=put-box]")
    return seen


def _open_put(page):
    _tap(page, page.locator("#view .lotbtns [data-act=put-box]").first)
    _window_ok(page)


def _gone(page):
    page.wait_for_function("document.getElementById('sheet').hidden")


def _new_bare(server, name):
    return _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": name})["created"]


# --- 1. the part card: put in (save) -------------------------------------------------------------


def test_stage4_place_card_proposed_rows_known_before_the_assistant(pg, part, pparts, server, extra):
    _card(pg, part)
    _open_put(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 0  # opened from the card, not a sheet
    assert pg.locator("#sheet h2").inner_text() == "Do którego pudełka?"
    # the part lies in "Półka P45" 01 and the assistant planned "Siatka L": known first
    assert _kinds(pg) == ["known", "assistant"]
    rows = pg.locator("#sheet #ch-place-sugs .chplace-sug")
    assert "Tu już leży" in rows.nth(0).text_content() and "Propozycja asystenta" in rows.nth(1).text_content()
    assert "Półka P45 · przegródka 01" in rows.nth(0).text_content()
    assert "pasuje do siatki" in rows.nth(1).text_content()
    # both boxes have compartments: the small box is drawn in each row, the known compartment marked
    assert rows.nth(0).locator(".bmini").count() == 1 and rows.nth(1).locator(".bmini").count() == 1
    assert rows.nth(0).locator(f".bmini .on[data-cell='{pparts['known']}']").count() == 1
    # quiet "Add box" next to the search, both lists below
    new = pg.locator("#sheet [data-act=ch-place-new]")
    assert new.get_attribute("class") == "btn" and "Dodaj pudełko" in new.inner_text()
    assert "Wszystkie pudełka" in pg.locator("#sheet #ch-place-list").text_content()


def test_stage4_place_card_grid_unfolds_in_the_same_window_and_a_compartment_saves(pg, part, server, extra):
    seen = _card(pg, part)
    _open_put(pg)
    _tap(pg, _list_box(pg, extra["grid"]))
    pg.wait_for_selector("#sheet #ch-place-list #ch-place-grid")
    # still the same window: no second sheet for the compartment
    assert pg.evaluate("hub.state.sheet.kind") == "choose-place"
    assert pg.evaluate("hub.state.sheet.sel") == extra["grid"]
    assert _list_box(pg, extra["grid"]).get_attribute("aria-expanded") == "true"
    assert pg.locator("#sheet .bgrid .bcell.first").count() == 1  # the first free compartment is outlined
    assert pg.locator("#sheet #ch-place-grid [data-act=ch-place-layout]").inner_text() == "Zmień układ…"
    assert pg.locator("#sheet #ch-place-grid [data-act=ch-place-whole]").count() == 0  # not for a part
    assert pg.evaluate(PRI) == 0
    assert pg.evaluate(NO_HSCROLL)["page"] <= pg.viewport_size["width"]
    # a second tap folds it again, a third unfolds it
    _tap(pg, _list_box(pg, extra["grid"]))
    pg.wait_for_function("!document.querySelector('#sheet #ch-place-grid')")
    _tap(pg, _list_box(pg, extra["grid"]))
    pg.wait_for_selector("#sheet #ch-place-grid")
    cell = _cells(pg, extra["grid"])[1]
    # a double tap sends one request — the same one the compartment window sent
    pg.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{cell}']").evaluate("(el) => { el.click(); el.click(); }")
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": cell}
    _gone(pg)
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    assert "Włożone do" in pg.locator("#toast").inner_text()
    # "Undo" takes it back through the history
    _tap(pg, pg.locator("#toast [data-act=undo-batch]"))
    assert len(_wait(pg, seen, "POST", r"/api/history/[^/]+/undo")) == 1


def test_stage4_place_card_tap_on_the_assistant_row_and_its_small_box(pg, part, server, extra):
    seen = _card(pg, part)
    _open_put(pg)
    # the proposed row of a box with compartments unfolds its grid under that row
    _tap(pg, pg.locator("#sheet #ch-place-sugs .chplace-sug[data-kind=assistant] .pick"))
    pg.wait_for_selector("#sheet #ch-place-sugs #ch-place-grid")
    # a compartment of the small box picks at once
    cell = _cells(pg, extra["grid"])[0]
    _tap(pg, pg.locator(f"#sheet .chplace-sug[data-kind=assistant] .bmini [data-cell='{cell}']"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": cell}
    _gone(pg)


def test_stage4_place_card_known_row_unfolds_its_box_with_the_compartment_marked(pg, part, pparts):
    seen = _card(pg, part)
    _open_put(pg)
    # a put into the very place it lies is refused by the server: the known row unfolds
    # its box instead, the known compartment marked, the next one is a tap away
    _tap(pg, pg.locator("#sheet .chplace-sug[data-kind=known] .pick"))
    pg.wait_for_selector("#sheet #ch-place-sugs #ch-place-grid")
    assert pg.locator(f"#sheet #ch-place-grid .bcell.on[data-v='{pparts['known']}']").count() == 1
    assert pg.locator("#sheet #ch-place-grid .bcell.first").count() == 0  # something is marked already
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}/box") == []
    other = _cells(pg, pparts["shelf"])[1]
    _tap(pg, pg.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{other}']"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": other}
    _gone(pg)


def test_stage4_place_card_assistant_put_button_unfolds_that_box(ldesk, part, pparts, extra):
    seen = _card(ldesk, part)
    # the proposal block (step 5: the shared place card) shows the known place first (owner's rule);
    # its "Here" is the window's own row: the box with compartments unfolds in the window
    card = ldesk.locator(f"#view .chplace-card[data-key='part:{part}']")
    assert card.locator(".chplace-sug").get_attribute("data-kind") == "known"
    button = card.locator(".chplace-acts [data-act=ch-inline-pick]")
    assert button.inner_text().strip() == "Tu" and button.get_attribute("class") == "btn"
    button.click()
    _window_ok(ldesk)
    ldesk.wait_for_selector("#sheet #ch-place-sugs #ch-place-grid")
    assert ldesk.evaluate("hub.state.sheet.sel") == pparts["shelf"]
    ldesk.keyboard.press("Escape")
    _gone(ldesk)
    # put-box with a box (the assistant's answer) still unfolds that box
    ldesk.evaluate("(id) => hub.actions['put-box'](String(id))", extra["grid"])
    _window_ok(ldesk)
    ldesk.wait_for_selector("#sheet #ch-place-grid")
    assert ldesk.evaluate("hub.state.sheet.sel") == extra["grid"]
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}/box") == []


def test_stage4_place_search_filters_in_place_and_enter_unfolds_or_picks(pg, part, extra):
    seen = _card(pg, part)
    _open_put(pg)
    pg.focus("#ch-place-q")
    pg.keyboard.type("siatka")
    pg.wait_for_function("document.getElementById('ch-place-sugs').hidden")
    assert pg.evaluate("document.activeElement.id") == "ch-place-q"  # only the lists were redrawn
    shown = pg.evaluate("() => [...document.querySelectorAll('#sheet #ch-place-list [data-act=ch-place-box]')].map((e) => Number(e.dataset.v))")
    assert shown == [extra["grid"]]
    pg.keyboard.press("Enter")  # the first row has compartments: it unfolds
    pg.wait_for_selector("#sheet #ch-place-grid")
    assert pg.evaluate("hub.state.sheet.kind") == "choose-place"
    pg.fill("#ch-place-q", "zzzqqq")
    pg.wait_for_function("document.getElementById('ch-place-list').innerText.includes('Żadne pudełko nie pasuje')")
    pg.fill("#ch-place-q", "Pusty karton")
    pg.focus("#ch-place-q")
    pg.keyboard.press("Enter")  # no compartments: picked
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": extra["bare"]}
    _gone(pg)


def test_stage4_place_arrow_keys_move_over_the_rows(ldesk, part):
    _card(ldesk, part)
    _open_put(ldesk)
    ldesk.focus("#ch-place-q")
    ldesk.keyboard.press("ArrowDown")
    assert ldesk.evaluate("document.activeElement.dataset.act") in ("ch-place-sug", "ch-place-box")
    ldesk.keyboard.press("ArrowUp")
    assert ldesk.evaluate("document.activeElement.id") == "ch-place-q"
    ldesk.keyboard.press("Escape")
    _gone(ldesk)


# --- 2. the part card: move (with "loose") --------------------------------------------------------


def _open_move(page, frm, to=None):
    v = f"{frm}:{to}" if to else str(frm)
    page.evaluate("async (v) => { await hub.actions['move-box'](v); hub.render(); }", v)
    _window_ok(page)


def test_stage4_place_move_has_the_loose_row_and_skips_the_old_place(pg, part, pparts, extra):
    seen = _card(pg, part)
    _open_move(pg, pparts["known"])
    assert pg.locator("#sheet h2").inner_text() == "Przenieść do którego pudełka?"
    assert _kinds(pg) == ["assistant"]  # the place it comes from is not proposed
    loose = pg.locator("#sheet [data-act=ch-place-none]")
    assert loose.inner_text().strip() == "Wyjmij z pudełka"  # the hub's words avoid "luzem" (P3.2)
    _tap(pg, loose)
    gone = _wait(pg, seen, "DELETE", rf"/api/warsztat/parts/{part}/box/{pparts['known']}")
    assert len(gone) == 1
    _gone(pg)
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")


def test_stage4_place_move_into_a_compartment_sends_from(ldesk, part, pparts, extra):
    seen = _card(ldesk, part)
    _open_move(ldesk, pparts["known"], to=extra["grid"])  # the assistant's "Move" in its toast
    ldesk.wait_for_selector("#sheet #ch-place-grid")
    cell = _cells(ldesk, extra["grid"])[0]
    ldesk.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{cell}']").click()
    posts = _wait(ldesk, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": cell, "from": pparts["known"]}
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")


# --- 3. a new box only through the creator (P4.6) ------------------------------------------------


def _wizard(page, name, rows, cols):
    _tap(page, page.locator("#sheet [data-act=ch-place-new]"))
    page.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    page.wait_for_selector("#sheet form[data-form=wiz-size]")
    assert page.locator("#sheet .sheet > button.back").count() == 1  # back to the place window
    page.fill("#wiz-name", name)
    page.fill("[data-form=wiz-size] [name=rows]", str(rows))
    page.fill("[data-form=wiz-size] [name=cols]", str(cols))
    _tap(page, page.locator("#sheet form[data-form=wiz-size] [type=submit]"))
    page.wait_for_selector("#sheet [data-act=wiz-save]")
    _tap(page, page.locator("#sheet [data-act=wiz-save]"))


def test_stage4_place_new_box_goes_through_the_creator_and_comes_back_unfolded(pg, part):
    seen = _card(pg, part)
    _open_put(pg)
    name = f"Nowe z okna {pg.viewport_size['width']}"
    _wizard(pg, name, 1, 3)
    made = _wait(pg, seen, "POST", r"/api/hub/boxes/layout")
    assert len(made) == 1
    body = _body(made[0])
    assert body["name"] == name and body["parent"] is None and body["rows"] == 1 and body["cols"] == 3
    _window_ok(pg)
    new_id = pg.evaluate("(n) => hub.state.snap.boxes.find((b) => b.name === n)?.id", name)
    pg.wait_for_function(f"hub.state.sheet.sel === {new_id}")
    pg.wait_for_selector("#sheet #ch-place-grid")
    assert pg.locator("#sheet #ch-place-grid .bcell").count() == 3
    # nothing was put in yet; a compartment does it
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}/box") == []
    cell = _cells(pg, new_id)[2]
    _tap(pg, pg.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{cell}']"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": cell}
    _gone(pg)
    # no box was made by name only
    assert _writes(seen, "POST", r"/api/warsztat/boxes") == []


def test_stage4_place_new_box_without_compartments_is_picked_at_once(ldesk, part):
    seen = _card(ldesk, part)
    _open_put(ldesk)
    name = "Nowe 1x1 z okna"
    _wizard(ldesk, name, 1, 1)
    posts = _wait(ldesk, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    new_id = ldesk.evaluate("(n) => hub.state.snap.boxes.find((b) => b.name === n)?.id", name)
    assert len(posts) == 1 and _body(posts[0]) == {"box": new_id}
    _gone(ldesk)


def test_stage4_place_cancel_and_escape_in_the_creator_return_to_the_window(pg, part):
    _card(pg, part)
    _open_put(pg)
    pg.fill("#ch-place-q", "abc")
    for leave in ("cancel", "escape", "back", "x"):
        _tap(pg, pg.locator("#sheet [data-act=ch-place-new]"))
        pg.wait_for_selector("#sheet form[data-form=wiz-size]")
        assert pg.locator("#wiz-name").input_value() == "abc"  # the search text is the first name
        if leave == "cancel":
            _tap(pg, pg.locator("#sheet form[data-form=wiz-size] [data-act=sheet-close]"))
        elif leave == "escape":
            pg.keyboard.press("Escape")
        elif leave == "back":
            _tap(pg, pg.locator("#sheet .sheet > button.back"))
        else:
            _tap(pg, pg.locator("#sheet .sheet > .x"))
        pg.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
        pg.wait_for_selector("#sheet #ch-place-q")
        assert pg.locator("#ch-place-q").input_value() == "abc"
    # the place window itself still closes
    pg.keyboard.press("Escape")
    _gone(pg)


def test_stage4_place_no_box_by_name_only_is_left(ldesk, server, extra):
    _go(ldesk, f"#/box/{server['box']}")
    # the "add a box inside" button of a box page opens the creator with the parent
    ldesk.wait_for_selector("#view .boxacts")
    assert ldesk.locator("[data-act=box-new]").count() == 0
    # the name sheet only renames: without a box it draws nothing
    ldesk.evaluate("() => { hub.state.sheet = {kind: 'box-name', parent: null, name: 'x'}; hub.render(); }")
    ldesk.wait_for_timeout(200)
    assert ldesk.locator("#sheet form[data-form=box-name]").count() == 0
    ldesk.evaluate("() => { hub.state.sheet = null; hub.render(); }")
    assert "box-new" not in ldesk.evaluate("Object.keys(hub.actions).join(' ')").split()
    assert "pick-new-box" not in ldesk.evaluate("Object.keys(hub.actions).join(' ')").split()


# --- 4. a form field: the proposal's edit, manual add, series ------------------------------------


def test_stage4_place_proposal_field_keeps_the_typing(pg, seeded, extra):
    _seen, patches = _proposal(pg)
    typed = f"Nazwa wpisana {pg.viewport_size['width']}"
    pg.fill("#sheet form[data-form=prop-edit] [name=name]", typed)
    # Escape in the window: back to the form with the typing
    _tap(pg, pg.locator("#sheet [data-act=prop-edit-box]"))
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 1
    assert pg.locator("#sheet [data-act=ch-place-none]").count() == 1
    pg.keyboard.press("Escape")
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    assert pg.locator("#sheet .discard").count() == 0
    assert pg.locator("#sheet form[data-form=prop-edit] [name=name]").input_value() == typed
    # a compartment: back to the form, its code in the hidden field, the name kept
    _tap(pg, pg.locator("#sheet [data-act=prop-edit-box]"))
    _window_ok(pg)
    _tap(pg, _list_box(pg, extra["grid"]))
    pg.wait_for_selector("#sheet #ch-place-grid")
    cell = _cells(pg, extra["grid"])[1]
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", cell)
    _tap(pg, pg.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{cell}']"))
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    assert pg.locator("#sheet form[data-form=prop-edit] input[name=location]").input_value() == code
    assert pg.locator("#sheet form[data-form=prop-edit] [name=name]").input_value() == typed
    assert patches == []  # a field: nothing saved yet


def test_stage4_place_manual_add_field_gets_the_compartment(ldesk, extra):
    pg = ldesk  # the box field is on the form's last step on a phone; the window is the same
    seen = _manual(pg)
    pg.fill("#view form[data-form=manual] [name=name]", "miejsce ręcznie")
    _tap(pg, pg.locator("#view [data-act=manual-pick]"))
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 0  # a page, not a sheet
    _tap(pg, _list_box(pg, extra["grid"]))
    cell = _cells(pg, extra["grid"])[0]
    _tap(pg, pg.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{cell}']"))
    _gone(pg)
    assert pg.locator("#view form[data-form=manual] [name=name]").input_value() == "miejsce ręcznie"
    assert pg.locator("#view [data-act=manual-box]").count() == 1  # the field's ✕
    assert pg.locator("#view .chip-btn[data-act=manual-box]").count() == 0  # no suggestion chip any more
    _submit_manual(pg)
    posts = _wait(pg, seen, "POST", r"/api/hub/parts")
    assert len(posts) == 1 and _spec(posts[0])["box"] == cell


def test_stage4_place_series_field_gets_the_box(ldesk, extra):
    _go(ldesk, "#/add/series")
    ldesk.wait_for_selector("#view [data-act=series-pick]")
    ldesk.locator("#view [data-act=series-pick]").click()
    _window_ok(ldesk)
    _list_box(ldesk, extra["bare"]).click()
    _gone(ldesk)
    ldesk.wait_for_function("document.querySelector('#view .chip.bx')?.textContent.trim().length > 0")
    code = ldesk.evaluate("(id) => hub.state.boxById.get(id).code", extra["bare"])
    assert ldesk.locator("#view .chip.bx").first.inner_text().strip() == code
    # the current box is the "chosen" row next time
    ldesk.locator("#view [data-act=series-pick]").click()
    _window_ok(ldesk)
    assert _kinds(ldesk)[0] == "chosen"


# --- 5. sort mode (field, whole box) --------------------------------------------------------------


def test_stage4_place_sort_mode_box_choice(pg, extra):
    _go(pg, "#/sort")
    pg.evaluate("() => { hub.state.sortBox = null; hub.render(); }")
    pg.wait_for_selector("#view [data-act=sort-pick]")
    _tap(pg, pg.locator("#view [data-act=sort-pick]").first)
    _window_ok(pg)
    assert pg.locator("#sheet h2").inner_text() == "Które pudełko wypełniasz?"
    # step 5 (coordinator): one tap picks a box with compartments too — no grid, no "Whole box";
    # the compartment is chosen per part later (sort-cell)
    assert _list_box(pg, extra["grid"]).get_attribute("aria-expanded") is None
    _tap(pg, _list_box(pg, extra["grid"]))
    _gone(pg)
    assert pg.evaluate("hub.state.sortBox") == extra["grid"]
    _tap(pg, pg.locator("#view [data-act=sort-pick]").first)
    _window_ok(pg)
    _tap(pg, _list_box(pg, extra["bare"]))
    _gone(pg)
    assert pg.evaluate("hub.state.sortBox") == extra["bare"]
    pg.evaluate("() => { hub.state.sortBox = null; hub.render(); }")


# --- 6. box into box: "top" row and Undo --------------------------------------------------------


def test_stage4_place_box_into_box_with_top_row_and_undo(pg, server, extra):
    bag = _new_bare(server, f"Torba P45 {pg.viewport_size['width']}")
    seen = _bench(pg, module=False)
    _go(pg, f"#/box/{bag}")
    pg.wait_for_selector("#view .boxacts [data-act=menu-open]")
    _tap(pg, pg.locator("#view .boxacts [data-act=menu-open]"))
    pg.wait_for_selector("#menu .menu")
    _tap(pg, pg.locator("#menu [data-act=box-parent]"))
    _window_ok(pg)
    assert pg.locator("#sheet h2").inner_text() == "Przenieś to pudełko do…"
    top = pg.locator("#sheet [data-act=ch-place-none]")
    assert top.inner_text().strip() == "Na wierzch (w żadnym pudełku)"
    assert _list_box(pg, bag).count() == 0  # not into itself
    _tap(pg, _list_box(pg, server["box"]))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/boxes/{bag}/parent")
    assert len(posts) == 1 and _body(posts[0]) == {"parent": server["box"]}
    _gone(pg)
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    _tap(pg, pg.locator("#toast [data-act=undo-batch]"))
    assert len(_wait(pg, seen, "POST", r"/api/history/[^/]+/undo")) == 1
    pg.wait_for_function(f"hub.state.boxById.get({bag})?.parent == null")
    # put it in again, then "top" takes it out
    pg.evaluate("async (v) => { await hub.actions['box-parent'](v); hub.render(); }", str(bag))
    _window_ok(pg)
    assert _kinds(pg) == []
    _tap(pg, _list_box(pg, server["box"]))
    _wait(pg, seen, "POST", rf"/api/warsztat/boxes/{bag}/parent", n=2)
    pg.wait_for_function(f"hub.state.boxById.get({bag})?.parent === {server['box']}")
    pg.evaluate("async (v) => { await hub.actions['box-parent'](v); hub.render(); }", str(bag))
    _window_ok(pg)
    assert _kinds(pg) == ["chosen"]  # where it is now
    _tap(pg, pg.locator("#sheet [data-act=ch-place-none]"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/boxes/{bag}/parent", n=3)
    assert len(posts) == 3 and _body(posts[2]) == {"parent": None}


# --- 7. a queue thing: hint, extra rows, local Undo ---------------------------------------------


def _location_texts(seen, iid):
    out = []
    for method, url, body in seen:
        if method == "POST" and urlparse(url).path == f"/api/intake/{iid}/location":
            match = re.search(rb'name="text"\r\n\r\n(.*?)\r\n--', body or b"", re.S)
            out.append(match.group(1).decode() if match else None)
    return out


def test_stage4_place_queue_thing_extra_rows_and_undo(pg, seeded):
    iid = seeded["photos"][0]
    seen = _bench(pg, module=False)
    pg.goto(pg.base + f"#/add/item/{iid}")
    pg.wait_for_selector("#sheet [data-act=thing-box]")
    _tap(pg, pg.locator("#sheet [data-act=thing-box]").first)
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 1  # back to the thing
    assert pg.locator("#sheet [data-act=ch-place-none]").inner_text().strip() == "Bez pudełka"
    extras = pg.locator("#sheet [data-act=ch-place-extra]")
    assert extras.count() == 2
    assert extras.nth(0).inner_text().startswith("Włóż do P") and extras.nth(1).inner_text().strip() == "Przegródka odzysku…"
    # the first free recovery compartment: saved as the hint, back to the thing, Undo in the toast
    _tap(pg, extras.nth(0))
    pg.wait_for_function("hub.state.sheet?.kind === 'thing'")
    for _ in range(40):
        if _location_texts(seen, iid):
            break
        pg.wait_for_timeout(100)
    first = _location_texts(seen, iid)
    assert len(first) == 1 and re.fullmatch(r"P\d+-\d+", first[0])
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-local]")
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    for _ in range(40):
        if len(_location_texts(seen, iid)) >= 2:
            break
        pg.wait_for_timeout(100)
    assert _location_texts(seen, iid)[1] == ""  # the earlier hint (none) is back
    # "Recovery compartment…" opens the typed form, which goes back to the thing
    pg.wait_for_selector("#sheet [data-act=thing-box]")
    _tap(pg, pg.locator("#sheet [data-act=thing-box]").first)
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet [data-act=ch-place-extra]").nth(1))
    pg.wait_for_function("hub.state.sheet?.kind === 'thing-slot-typed'")
    assert len(_location_texts(seen, iid)) == 2  # nothing saved by opening it


# --- 8. phone layout ------------------------------------------------------------------------------


def test_stage4_place_phone_fits_390_with_the_grid_open(lphone, part, extra):
    _card(lphone, part)
    _open_put(lphone)
    _tap(lphone, _list_box(lphone, extra["grid"]))
    lphone.wait_for_selector("#sheet #ch-place-grid")
    sizes = lphone.evaluate(NO_HSCROLL)
    assert sizes["page"] <= 390 and sizes["sheet"] <= 0
    # the unfolded grid is scrolled into view
    lphone.wait_for_timeout(500)
    inside = lphone.evaluate(
        "() => { const g = document.getElementById('ch-place-grid').getBoundingClientRect(); return g.top < innerHeight && g.bottom > 0; }"
    )
    assert inside


# --- 9. "Other…" of the Add and Recovery place cards (step 5: ch-inline-other) ------------------


def _item_card(page):
    """The first everyday item's place card on the Add screen: (key, item id)."""
    page.wait_for_selector("#view .chplace-card[data-key^='item:']")
    key = page.locator("#view .chplace-card[data-key^='item:']").first.get_attribute("data-key")
    return key, int(key.split(":")[1])


def test_stage4_place_item_other_box_then_the_bag_window_with_its_close_button(ldesk, server, seeded):
    bag = _new_bare(server, "Torebka T P45")
    seen = _bench(ldesk, module=False)
    _go(ldesk, "#/add")
    key, iid = _item_card(ldesk)
    ldesk.locator(f"#view .chplace-card[data-key='{key}'] .chplace-acts [data-act=ch-inline-other]").click()
    _window_ok(ldesk)
    _list_box(ldesk, bag).click()
    for _ in range(40):
        if _location_texts(seen, iid):
            break
        ldesk.wait_for_timeout(100)
    code = ldesk.evaluate("(id) => hub.state.boxById.get(id).code", bag)
    assert _location_texts(seen, iid) == [code]  # the same request as the old "Other box…"
    # a bag in nothing yet: the same window once more, "Close" its one primary button
    ldesk.wait_for_function(f"document.querySelector('#sheet h2')?.textContent === 'Torebka T P45'")
    _window_ok(ldesk, primary=1)
    done = ldesk.locator("#sheet [data-act=ch-place-done]")
    assert done.inner_text().strip() == "Zamknij" and "pri" in done.get_attribute("class").split()
    assert ldesk.locator("#sheet [data-act=ch-place-none]").count() == 0
    assert _list_box(ldesk, bag).count() == 0  # not into itself
    _list_box(ldesk, server["box"]).click()
    posts = _wait(ldesk, seen, "POST", rf"/api/warsztat/boxes/{bag}/parent")
    assert len(posts) == 1 and _body(posts[0]) == {"parent": server["box"]}
    _gone(ldesk)
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    # "Close" just closes
    bag2 = _new_bare(server, "Torebka T2 P45")
    ldesk.reload()
    ldesk.wait_for_function(f"window.hub && hub.state.snap && hub.state.boxById.get({bag2})")
    key, iid = _item_card(ldesk)
    ldesk.locator(f"#view .chplace-card[data-key='{key}'] .chplace-acts [data-act=ch-inline-other]").click()
    _window_ok(ldesk)
    _list_box(ldesk, bag2).click()
    ldesk.wait_for_selector("#sheet [data-act=ch-place-done]")
    ldesk.locator("#sheet [data-act=ch-place-done]").click()
    _gone(ldesk)
    assert len(_writes(seen, "POST", rf"/api/warsztat/boxes/{bag2}/parent")) == 0


def test_stage4_place_recovery_other_box_is_a_hint_and_put_away_has_undo(ldesk, server, seeded, extra):
    seen = _bench(ldesk, module=False)
    _go(ldesk, "#/recovery")
    other = "#view article.current .chplace-acts [data-act=ch-inline-other]"
    ldesk.wait_for_selector(other)
    ldesk.locator(other).click()
    _window_ok(ldesk)
    _list_box(ldesk, extra["bare"]).click()
    _gone(ldesk)
    code = ldesk.evaluate("(id) => hub.state.boxById.get(id).code", extra["bare"])
    # nothing written yet: the choice is remembered on the page, Undo in the toast
    assert [w for w in seen if w[0] == "POST" and "/api/recovery/" in w[1]] == []
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-local]")
    assert ldesk.locator("#toast").inner_text().startswith(f"Trafi do pudełka {code}")
    place = ldesk.locator("#view article.current [data-act=rec-place]")
    assert place.inner_text().strip() == f"Włóż do {code}"
    ldesk.locator("#toast [data-act=undo-local]").click()
    ldesk.wait_for_function(f"!document.querySelector('#view article.current [data-act=rec-place]')?.textContent.includes({json.dumps(code)})")
    # again, then "Put away": the old request, and "Undo" from the history
    ldesk.locator(other).click()
    _window_ok(ldesk)
    _list_box(ldesk, extra["bare"]).click()
    _gone(ldesk)
    ldesk.locator("#view article.current [data-act=rec-place]").click()
    posts = _wait(ldesk, seen, "POST", r"/api/recovery/lots/\d+/place")
    assert len(posts) == 1 and _body(posts[0]) == {"box_id": extra["bare"]}
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    ldesk.locator("#toast [data-act=undo-batch]").click()
    assert len(_wait(ldesk, seen, "POST", r"/api/history/[^/]+/undo")) == 1
