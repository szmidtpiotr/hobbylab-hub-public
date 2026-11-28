"""Stage 4 of the hub2 rollout, P4.4: ONE category window (`choose-cat`,
docs/okna-wyboru-hub2.md 3.4 and 2c) instead of the card's window and four <select> lists.

Same style as `test_hub2_stage4_part`: static checks plus headless Chromium at 1440x900 and
390x844 (touch) against the throw-away server; every write is captured and compared with what
the old controls sent. Call sites: the part card (save), "Edit fields" (field), manual add
(field, assistant row), a proposal's edit (field, proposed row), "Make a part of it" in the
contents of a thing (field, must refuse without a category).
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import pytest

from bom_agent.intake.queue import IntakeQueue
from bom_agent.intake.proposals import ProposalStore
from bom_agent.db import Database
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _jpeg, _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_photo import NO_HSCROLL, PRI, _bench

NEW_KEYS = {
    "choose.cat.title": ("Kategoria", "Category"),
    "choose.cat.search": ("Szukaj w kategoriach", "Search the categories"),
    "choose.cat.proposed": ("Proponowana", "Proposed"),
    "choose.cat.new": ("Nowa kategoria…", "New category…"),
    "choose.cat.create": ("Dodaj i wybierz", "Add and choose"),
    "choose.cat.top": ("(główna)", "(top level)"),
    "choose.cat.change": ("Zmień", "Change"),
    "choose.cat.no_match": ("Żadna kategoria nie pasuje", "No category matches"),
    "choose.cat.created": ("Dodano kategorię „{name}”", "Category “{name}” added"),
    "choose.cat.required": ("Wybierz kategorię", "Choose a category"),
}

# --- static ----------------------------------------------------------------------------


def test_stage4_cat_old_controls_are_gone_from_the_code():
    code = "".join(_read(n) for n in ("card.js", "add.js", "inside.js", "hub.js"))
    for gone in (
        "'part-cat':", "'cat-set'", "fieldsCategoryOptions", "manualCategoryOptions", "name=\"category_new\"", "get('category_new')",
        "add.category_other", "categoryPaths", "function categoryLabel", 'data-act="cat-set"',
    ):
        assert gone not in code, gone
    # no <select name="category"> is left in any call site
    for name in ("card.js", "add.js", "inside.js"):
        assert not re.search(r"<select[^>]*name=\"category\"", _read(name)), name
    # (stage 5: the category field of adding by hand and of a proposal is the shared part-form.js)
    for name, want in (("card.js", "openChooser('cat'"), ("part-form.js", "openChooser('cat'"), ("inside.js", "openChooser('cat'")):
        assert want in _read(name), (name, want)
    # "Edit fields" of the card draws the shared part fields (stage 5, P5.1), which hold the field
    assert "partFieldsHtml(" in _read("card.js") and "catField(" in _read("part-form.js")
    assert "partFieldsHtml(" in _read("add.js") and "catField(" in _read("inside.js")
    window = _read("choose-cat.js")
    assert 'data-choose="cat" data-nodirty' in window
    # the only primary button is the new-category form's "Create and choose"
    assert window.count("btn pri") == 1 and "choose.cat.create" in window.split("btn pri")[1]
    assert "defineChooser('cat'" in window and "'choose-cat'" in window


def test_stage4_cat_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en
    assert "add.category_other" not in pl and "add.category_other_ph" not in en
    for name in ("choose-cat.js", "card.js", "add.js", "inside.js"):
        keys = set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        assert {k for k in keys if k not in pl or k not in en} == set(), name
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name


# --- fixtures and helpers ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def cparts(server):  # noqa: F811
    """Forty parts of their own (in a box, so a category change asks about the box)."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = next(c for c in await store.list_categories() if c.name == "Moduły").id
        ids = []
        for i in range(40):
            part = await store.create_part(f"Kategoria test {i}", category)
            await store.add_stock(part.id, amount=4, accuracy=_exact(), location_id=server["slot"])
            ids.append(part.id)
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        return {"ids": pool.submit(asyncio.run, make()).result(), "next": 0}


def _exact():
    from bom_agent.store.base import Accuracy

    return Accuracy.EXACT


@pytest.fixture
def part(cparts):
    cparts["next"] += 1
    return cparts["ids"][cparts["next"] - 1]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _writes(seen, method, path_re):
    return [(m, urlparse(u).path, b) for m, u, b in seen if m == method and re.fullmatch(path_re, urlparse(u).path)]


def _wait(page, seen, method, path_re, n=1):
    for _ in range(200):  # up to 20 s: the condition, not a fixed pause, ends the wait
        if len(_writes(seen, method, path_re)) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(150)  # a short grace period only so that a duplicate write would show up
    return _writes(seen, method, path_re)


def _body(write):
    return json.loads(write[2])


def _cat_made(page, name):
    """A category the app just created: wait until the reloaded snapshot has it, then its id."""
    page.wait_for_function("(n) => hub.state.snap.categories.some((c) => c.name === n)", arg=name)
    return _cat(page, name)


def _cat(page, name):
    return page.evaluate("(n) => hub.state.snap.categories.find((c) => c.name === n)?.id", name)


def _label(page, name):
    """"Section → Name" (the departments exist from the start), as the proposal form submits it."""
    return page.evaluate(
        "async (n) => { const m = await import('/hub2/choose-cat.js'); return m.catLabel(hub.state.snap.categories.find((c) => c.name === n)); }",
        name,
    )


def _window_ok(page, *, primary=0):
    page.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    page.wait_for_selector("#sheet #ch-cat-q")
    sizes = page.evaluate(NO_HSCROLL)
    assert sizes["page"] <= page.viewport_size["width"] and sizes["sheet"] <= 0
    assert page.evaluate(PRI) == primary
    assert page.locator("#sheet #ch-cat-q[data-nodirty]").count() == 1


def _rows(page):
    return page.locator("#sheet [data-act=ch-cat-pick]")


def _row_ids(page):
    return page.evaluate("() => [...document.querySelectorAll('#sheet [data-act=ch-cat-pick]')].map((e) => Number(e.dataset.v))")


def _pick(page, cat_id):
    _tap(page, page.locator(f"#sheet [data-act=ch-cat-pick][data-v='{cat_id}']"))


def _type(page, text):
    page.fill("#ch-cat-q", text)
    page.wait_for_timeout(80)


def _card(page, part_id):
    seen = _bench(page, module=False)
    _go(page, f"#/part/{part_id}")
    page.wait_for_selector("#view .pcard [data-act=card-cat-pick]")
    return seen


def _open_card_window(page):
    _tap(page, page.locator("#view [data-act=card-cat-pick]").first)
    _window_ok(page)


def _card_path(page):
    return page.locator("#view .pcat .chip-btn").first.inner_text().strip()


def _fields(page, part_id):
    seen = _card(page, part_id)
    page.evaluate("() => { hub.state.sheet = {kind: 'fields'}; hub.render(); }")
    page.wait_for_selector("#sheet form[data-form=fields]")
    return seen


def _fields_value(page):
    return page.locator("#sheet form[data-form=fields] input[name=category]").input_value()


# --- 1. the part card: a tap saves ------------------------------------------------------------------


def test_stage4_cat_card_window_has_the_rows_and_a_tap_saves_with_the_same_request(pg, part):
    seen = _card(pg, part)
    moduly, tranz = _cat(pg, "Moduły"), _cat(pg, "Tranzystory")
    _open_card_window(pg)
    assert pg.locator("#sheet h2").inner_text() == "Kategoria"
    assert pg.locator("#sheet .sheet > button.back").count() == 0  # opened from the card, not a sheet
    assert f"Kategoria test" in pg.locator("#sheet p.mut").first.inner_text()
    # no assistant row, no proposed row; "New category…" is there
    assert pg.locator("#sheet [data-act=ch-cat-assistant], #sheet [data-act=ch-cat-proposed]").count() == 0
    assert pg.locator("#sheet [data-act=ch-cat-new-open]").count() == 1
    # the path "Parent › Child", the count of parts, and a check at the current one
    paths = pg.locator("#sheet [data-act=ch-cat-pick] .grow").all_inner_texts()
    assert "Moduły › Czujniki" in paths
    current = pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{moduly}']")
    assert current.get_attribute("aria-current") == "true" and current.locator("svg").count() == 1
    assert int(current.locator(".ct").inner_text()) >= 40
    # a tap on the current category saves nothing and closes
    _tap(pg, current)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_timeout(300)
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}") == []
    # a tap on another one: one request, as `cat-set` sent it
    _open_card_window(pg)
    pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{tranz}']").evaluate("(el) => { el.click(); el.click(); }")
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}")
    assert len(posts) == 1 and _body(posts[0]) == {"category": tranz}
    pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    assert "Kategoria: Tranzystory" in pg.locator("#toast").inner_text()
    assert _card_path(pg) == "Tranzystory"
    # "Undo" takes it back through the history
    _tap(pg, pg.locator("#toast [data-act=undo-batch]"))
    undo = _wait(pg, seen, "POST", r"/api/history/[^/]+/undo")
    assert len(undo) == 1
    pg.wait_for_function("document.querySelector('#view .pcat .chip-btn')?.innerText.trim().startsWith('Moduły')")


def test_stage4_cat_card_search_filters_in_place_and_enter_picks_the_first_row(pg, part):
    seen = _card(pg, part)
    tranz = _cat(pg, "Tranzystory")
    _open_card_window(pg)
    all_rows = len(_row_ids(pg))
    pg.focus("#ch-cat-q")
    pg.keyboard.type("tranz")
    pg.wait_for_function("document.querySelectorAll('#sheet [data-act=ch-cat-pick]').length < " + str(all_rows))
    assert pg.evaluate("document.activeElement.id") == "ch-cat-q"  # only the list was redrawn
    assert _row_ids(pg) == [tranz]
    _type(pg, "czuj")
    assert pg.locator("#sheet [data-act=ch-cat-pick] .grow").all_inner_texts() == ["Moduły › Czujniki"]
    _type(pg, "zzzzqq")
    assert "Żadna kategoria nie pasuje" in pg.locator("#ch-cat-list").inner_text()
    _type(pg, "TRANZ")  # no matter the case
    pg.focus("#ch-cat-q")
    pg.keyboard.press("Enter")
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}")
    assert len(posts) == 1 and _body(posts[0]) == {"category": tranz}
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")


def test_stage4_cat_card_arrow_keys_move_over_the_rows(ldesk, part):
    _card(ldesk, part)
    _open_card_window(ldesk)
    ldesk.focus("#ch-cat-q")
    ldesk.keyboard.press("ArrowDown")
    assert ldesk.evaluate("document.activeElement.dataset.act") == "ch-cat-pick"
    ldesk.keyboard.press("ArrowUp")
    assert ldesk.evaluate("document.activeElement.id") == "ch-cat-q"


def test_stage4_cat_card_escape_and_the_close_button_never_ask_about_the_search(pg, part):
    _card(pg, part)
    _open_card_window(pg)
    _type(pg, "tra")
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert pg.locator("#sheet .discard").count() == 0
    _open_card_window(pg)
    _type(pg, "tra")
    _tap(pg, pg.locator("#sheet .sheet > .x"))
    pg.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_cat_card_new_category_is_created_then_picked(pg, part):
    seen = _card(pg, part)
    name = f"Nowa z karty {pg.viewport_size['width']}"
    _open_card_window(pg)
    assert pg.evaluate(PRI) == 0
    _type(pg, "ab")
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-new-open]"))
    pg.wait_for_selector("#sheet form[data-form=choose-cat-new]")
    # the form is the only primary button, and only while it is open; the search text is the first name
    assert pg.evaluate(PRI) == 1 and pg.locator("#sheet [data-form=choose-cat-new] .btn.pri").count() == 1
    assert pg.locator("#sheet [data-form=choose-cat-new] [name=name]").input_value() == "ab"
    assert pg.locator("#sheet [data-act=ch-cat-new-open]").count() == 0
    assert pg.evaluate(NO_HSCROLL)["page"] <= pg.viewport_size["width"]
    # "Cancel" folds it away again
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-new-close]"))
    pg.wait_for_selector("#sheet [data-act=ch-cat-new-open]")
    assert pg.evaluate(PRI) == 0
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-new-open]"))
    pg.fill("#sheet [data-form=choose-cat-new] [name=name]", name)
    _tap(pg, pg.locator("#sheet [data-form=choose-cat-new] .btn.pri"))
    made = _wait(pg, seen, "POST", r"/api/settings/categories")
    assert len(made) == 1 and _body(made[0]) == {"name": name, "parent": None}
    new_id = _cat_made(pg, name)
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}")
    assert len(posts) == 1 and _body(posts[0]) == {"category": new_id}
    pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_function(f"document.querySelector('#view .pcat .chip-btn')?.innerText.trim() === {json.dumps(name)}")


# --- 2. "Edit fields": a form field ------------------------------------------------------------------


def test_stage4_cat_edit_fields_choose_returns_to_the_form_and_the_submit_carries_it(pg, part):
    seen = _fields(pg, part)
    moduly, tranz = _cat(pg, "Moduły"), _cat(pg, "Tranzystory")
    assert pg.locator("#sheet form[data-form=fields] select[name=category]").count() == 0
    assert _fields_value(pg) == str(moduly)
    button = pg.locator("#sheet [data-act=pf-cat-pick]")
    assert button.inner_text() == "Zmień" and "quiet" in button.get_attribute("class").split()
    typed = f"Kat wpisane {pg.viewport_size['width']}"
    pg.fill("#sheet form[data-form=fields] [name=name]", typed)
    _tap(pg, button)
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 1  # opened from a sheet
    _pick(pg, tranz)
    pg.wait_for_function("hub.state.sheet?.kind === 'fields'")
    assert pg.locator("#sheet form[data-form=fields] [name=name]").input_value() == typed  # the typing survived
    assert _fields_value(pg) == str(tranz)
    assert "Tranzystory" in pg.locator("#sheet form[data-form=fields] .fld", has_text="Kategoria").inner_text()
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}") == []  # a field: nothing saved yet
    _tap(pg, pg.locator("#sheet form[data-form=fields] button[type=submit]"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}")
    assert len(posts) == 1 and _body(posts[0]) == {"name": typed, "category": tranz}


def test_stage4_cat_edit_fields_unchanged_category_is_not_submitted(pg, part):
    seen = _fields(pg, part)
    pg.fill("#sheet form[data-form=fields] [name=notes]", "tylko notatka")
    _tap(pg, pg.locator("#sheet form[data-form=fields] button[type=submit]"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}")
    assert len(posts) == 1 and "category" not in _body(posts[0])


def test_stage4_cat_edit_fields_escape_and_close_return_to_the_form_with_the_typing(pg, part):
    _fields(pg, part)
    typed = "wpisane przed oknem"
    pg.fill("#sheet form[data-form=fields] [name=name]", typed)
    for close in ("escape", "x"):
        _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
        _window_ok(pg)
        _type(pg, "tra")  # a search is not data: nothing is asked
        if close == "escape":
            pg.keyboard.press("Escape")
        else:
            _tap(pg, pg.locator("#sheet .sheet > .x"))
        pg.wait_for_function("hub.state.sheet?.kind === 'fields'")
        assert pg.locator("#sheet .discard").count() == 0
        assert pg.locator("#sheet form[data-form=fields] [name=name]").input_value() == typed
    # "Back" too
    _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet .sheet > button.back"))
    pg.wait_for_function("hub.state.sheet?.kind === 'fields'")
    assert pg.locator("#sheet form[data-form=fields] [name=name]").input_value() == typed


def test_stage4_cat_edit_fields_new_category_returns_to_the_form(pg, part):
    seen = _fields(pg, part)
    name = f"Nowa z pola {pg.viewport_size['width']}"
    typed = "Kat nowe pole"
    pg.fill("#sheet form[data-form=fields] [name=name]", typed)
    _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-new-open]"))
    pg.fill("#sheet [data-form=choose-cat-new] [name=name]", name)
    _tap(pg, pg.locator("#sheet [data-form=choose-cat-new] .btn.pri"))
    made = _wait(pg, seen, "POST", r"/api/settings/categories")
    assert len(made) == 1 and _body(made[0]) == {"name": name, "parent": None}
    pg.wait_for_function("hub.state.sheet?.kind === 'fields'")
    assert _fields_value(pg) == str(_cat_made(pg, name))
    assert pg.locator("#sheet form[data-form=fields] [name=name]").input_value() == typed
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}") == []


# --- 3. manual add -----------------------------------------------------------------------------------


def _manual(page):
    seen = _bench(page, module=False)

    def reply(route):
        if route.request.method == "POST":
            seen.append(("POST", route.request.url, route.request.post_data_buffer))
            route.fulfill(json={"label": "P9", "id": 1})
        else:
            route.fallback()

    page.route("**/api/hub/parts", reply)
    _go(page, "#/add/manual")
    page.wait_for_selector("#what")
    page.fill("#what", "Czujnik kategoria")
    page.wait_for_selector("#view [data-act=pf-cat-pick]")
    return seen


def _spec(write):
    match = re.search(rb'name="spec"\r\n\r\n(.*?)\r\n--', write[2], re.S)
    return json.loads(match.group(1))


def _submit_manual(page):
    page.evaluate("() => document.querySelector('form[data-form=manual]').requestSubmit()")


def test_stage4_cat_manual_add_assistant_row_leaves_the_value_empty(pg):
    seen = _manual(pg)
    tranz = _cat(pg, "Tranzystory")
    assert pg.locator("#view form[data-form=manual] select[name=category]").count() == 0
    hidden = pg.locator("#view form[data-form=manual] input[name=category]")
    assert hidden.input_value() == ""  # empty = the assistant proposes, as today
    assert "Niech asystent zaproponuje" in pg.locator("#view .fld", has_text="Kategoria").first.inner_text()
    pg.fill("#view form[data-form=manual] [name=name]", "wpisana nazwa")
    _tap(pg, pg.locator("#view [data-act=pf-cat-pick]"))
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 0  # a page, not a sheet
    assistant = pg.locator("#sheet [data-act=ch-cat-assistant]")
    assert assistant.count() == 1 and assistant.locator("svg").count() == 2  # its icon and the check (nothing chosen)
    _pick(pg, tranz)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert hidden.input_value() == str(tranz)
    assert pg.locator("#view form[data-form=manual] [name=name]").input_value() == "wpisana nazwa"
    # a chosen category goes to the server as before
    _submit_manual(pg)
    posts = _wait(pg, seen, "POST", r"/api/hub/parts")
    assert len(posts) == 1 and _spec(posts[0])["category"] == tranz and _spec(posts[0])["name"] == "wpisana nazwa"


def test_stage4_cat_manual_add_assistant_choice_submits_null(pg):
    seen = _manual(pg)
    tranz = _cat(pg, "Tranzystory")
    _tap(pg, pg.locator("#view [data-act=pf-cat-pick]"))
    _window_ok(pg)
    _pick(pg, tranz)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    _tap(pg, pg.locator("#view [data-act=pf-cat-pick]"))
    _window_ok(pg)
    assert pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{tranz}']").get_attribute("aria-current") == "true"
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-assistant]"))
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert pg.locator("#view form[data-form=manual] input[name=category]").input_value() == ""
    pg.fill("#view form[data-form=manual] [name=name]", "bez kategorii")
    _submit_manual(pg)
    posts = _wait(pg, seen, "POST", r"/api/hub/parts")
    assert len(posts) == 1 and _spec(posts[0])["category"] is None


# --- 4. a proposal's edit ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def own_proposal(server):  # noqa: F811
    """A proposal whose category does not exist yet (the assistant's own new one)."""
    root = Path(server["hub_db"]).parent

    async def make():
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        shot = await queue.add_photo(_jpeg())
        made = await ProposalStore(db).create(
            shot.id, [({"name": "Kat własna propozycja", "amount": 2, "category": "Zupełnie nowa T"}, {})]
        )
        return made[0].id

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, make()).result()


def _proposal(page, pid=None):
    seen = _bench(page, module=False)
    patches = []

    def reply(route):
        if route.request.method == "PATCH":
            patches.append(json.loads(route.request.post_data))
            route.fulfill(json={})
        else:
            route.fallback()

    page.route(re.compile(r".*/api/proposals/\d+$"), reply)
    _go(page, "#/add")
    sel = f"#view [data-act=prop-edit][data-v='{pid}']" if pid else "#view [data-act=prop-edit]"
    page.wait_for_selector(sel)
    _tap(page, page.locator(sel).first)
    page.wait_for_selector("#sheet form[data-form=prop-edit]")
    return seen, patches


def _prop_value(page):
    return page.locator("#sheet form[data-form=prop-edit] input[name=category]").input_value()


def test_stage4_cat_proposal_field_has_no_separate_new_category_input(pg, seeded):
    _proposal(pg)
    assert pg.locator("#sheet form[data-form=prop-edit] [name=category_new]").count() == 0
    assert pg.locator("#sheet form[data-form=prop-edit] select[name=category]").count() == 0
    assert _prop_value(pg) != ""


def test_stage4_cat_proposal_result_lands_in_category_and_the_proposed_row_is_on_top(pg, seeded, own_proposal):
    seen, patches = _proposal(pg, own_proposal)
    assert _prop_value(pg) == "Zupełnie nowa T"
    assert "(nowa)" in pg.locator("#sheet form[data-form=prop-edit] .fld", has_text="Kategoria").inner_text()
    tranz = _cat(pg, "Tranzystory")
    tranz_label = _label(pg, "Tranzystory")
    typed = f"Kat wpisane propozycja {pg.viewport_size['width']}"
    pg.fill("#sheet form[data-form=prop-edit] [name=name]", typed)
    _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 1
    # the assistant's own category: first under the title, with the badge and "new"
    proposed = pg.locator("#sheet [data-act=ch-cat-proposed]")
    assert proposed.count() == 1
    text = proposed.inner_text()
    assert "Zupełnie nowa T" in text and "(nowa)" in text and "Asystent" in text
    assert pg.evaluate(
        "() => { const p = document.querySelector('#sheet [data-act=ch-cat-proposed]'); const q = document.getElementById('ch-cat-q');"
        " return Boolean(p.compareDocumentPosition(q) & Node.DOCUMENT_POSITION_FOLLOWING); }"
    )
    assert pg.locator("#sheet [data-act=ch-cat-assistant]").count() == 0 and pg.locator("#sheet [data-act=ch-cat-new-open]").count() == 1
    # taking it keeps the string (no category is made)
    _tap(pg, proposed)
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    assert _prop_value(pg) == "Zupełnie nowa T"
    assert pg.locator("#sheet form[data-form=prop-edit] [name=name]").input_value() == typed
    assert _writes(seen, "POST", r"/api/settings/categories") == []
    # an existing one lands in `category` as the label the form submitted before
    _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet #ch-cat-secs [data-v=all]"))
    _pick(pg, tranz)
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    assert _prop_value(pg) == tranz_label
    assert pg.locator("#sheet form[data-form=prop-edit] [name=name]").input_value() == typed
    _tap(pg, pg.locator("#sheet form[data-form=prop-edit] button[type=submit]").first)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert patches == [{"name": typed, "category": tranz_label}]


def test_stage4_cat_proposal_new_category_is_created_at_once(pg, seeded, own_proposal):
    seen, patches = _proposal(pg, own_proposal)
    name = f"Nowa z propozycji {pg.viewport_size['width']}"
    _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-new-open]"))
    pg.fill("#sheet [data-form=choose-cat-new] [name=name]", name)
    _tap(pg, pg.locator("#sheet [data-form=choose-cat-new] .btn.pri"))
    made = _wait(pg, seen, "POST", r"/api/settings/categories")
    assert len(made) == 1 and _body(made[0]) == {"name": name, "parent": None}
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    assert _prop_value(pg) == _label(pg, name)  # the label of the category that exists now


# --- 5. "Make a part of it" in the contents of a thing -------------------------------------------------


def test_stage4_cat_promote_default_is_the_things_category_and_it_refuses_without_one(pg, server):
    seen = _bench(pg, module=False)
    promoted = []

    def reply(route):
        if route.request.method == "POST":
            promoted.append(json.loads(route.request.post_data))
            route.fulfill(json={})
        else:
            route.fallback()

    pg.route(re.compile(r".*/api/hub/inside/lines/\d+/promote$"), reply)
    _go(pg, f"#/part/{server['host']}")
    pg.wait_for_selector("#view .pcard")
    host_cat = pg.evaluate("hub.state.card.cat")
    tranz = _cat(pg, "Tranzystory")
    pg.evaluate("() => { hub.state.sheet = {kind: 'inside-promote', line: 999, text: 'Linijka'}; hub.render(); }")
    pg.wait_for_selector("#sheet form[data-form=inside-promote]")
    form = "#sheet form[data-form=inside-promote]"
    assert pg.locator(f"{form} select").count() == 0
    assert pg.locator(f"{form} input[name=category]").input_value() == str(host_cat)
    typed = "Linijka zmieniona"
    pg.fill(f"{form} [name=name]", typed)
    _tap(pg, pg.locator("#sheet [data-act=promote-cat-pick]"))
    _window_ok(pg)
    assert pg.locator("#sheet [data-act=ch-cat-assistant]").count() == 0  # no assistant row here
    _pick(pg, tranz)
    pg.wait_for_function("hub.state.sheet?.kind === 'inside-promote'")
    assert pg.locator(f"{form} [name=name]").input_value() == typed
    assert pg.locator(f"{form} input[name=category]").input_value() == str(tranz)
    # without a category the form refuses: no request, a reason
    pg.evaluate("() => { document.querySelector('#sheet form[data-form=inside-promote] input[name=category]').value = ''; "
                "document.querySelector('#sheet form[data-form=inside-promote]').requestSubmit(); }")
    pg.wait_for_selector("#toast:not([hidden])")
    assert "Wybierz kategorię" in pg.locator("#toast").inner_text()
    pg.wait_for_timeout(250)
    assert promoted == [] and pg.evaluate("hub.state.sheet?.kind") == "inside-promote"
    # with one it sends what it always sent
    pg.evaluate(f"() => {{ document.querySelector('#sheet form[data-form=inside-promote] input[name=category]').value = '{tranz}'; "
                "document.querySelector('#sheet form[data-form=inside-promote]').requestSubmit(); }")
    for _ in range(40):
        if promoted:
            break
        pg.wait_for_timeout(100)
    assert promoted == [{"category": tranz, "name": typed, "keep_inside": True}]


# --- departments (ADR-044) ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def depts(server):  # noqa: F811
    """Two of the departments that exist from the start; "Tranzystory" goes to the second one,
    "Moduły" (the test parts' category) stays in the first."""
    snap = _call(server, "GET", "/api/warsztat/snapshot")
    moduly = next(c for c in snap["categories"] if c["name"] == "Moduły")
    second = next(s for s in snap["sections"] if s["id"] != moduly["sec"])
    tranz = next(c["id"] for c in snap["categories"] if c["name"] == "Tranzystory")
    _call(server, "PUT", f"/api/hub/categories/{tranz}/section", {"section": second["id"]})
    return {"second": second["id"], "second_name": second["name"], "first": moduly["sec"], "tranz": tranz, "n": len(snap["sections"])}


def test_stage4_cat_department_chips_default_to_the_callers_department(pg, part, depts):
    _card(pg, part)
    _open_card_window(pg)
    chips = pg.locator("#sheet #ch-cat-secs [data-act=ch-cat-sec]")
    assert chips.count() == depts["n"] + 1  # the departments and "everything"
    pressed = pg.evaluate("() => [...document.querySelectorAll('#sheet #ch-cat-secs [aria-pressed=true]')].map((e) => e.dataset.v)")
    assert pressed == [str(depts["first"])]
    assert depts["tranz"] not in _row_ids(pg)  # the other department is not listed
    _tap(pg, pg.locator("#sheet #ch-cat-secs [data-v=all]"))
    pg.wait_for_function(f"document.querySelector('#sheet [data-act=ch-cat-pick][data-v=\"{depts['tranz']}\"]')")
    _tap(pg, pg.locator(f"#sheet #ch-cat-secs [data-v='{depts['second']}']"))
    pg.wait_for_function("document.querySelectorAll('#sheet [data-act=ch-cat-pick]').length === 1")
    assert _row_ids(pg) == [depts["tranz"]]
    # a search looks in every department (the chips fold away meanwhile)
    _type(pg, "czuj")
    assert pg.locator("#sheet #ch-cat-secs").is_hidden()
    assert pg.locator("#sheet [data-act=ch-cat-pick] .grow").all_inner_texts() == ["Moduły › Czujniki"]
    assert pg.evaluate(NO_HSCROLL)["page"] <= pg.viewport_size["width"]


def test_stage4_cat_department_new_category_sets_its_department(pg, part, depts):
    seen = _card(pg, part)
    name = f"Nowa w dziale {pg.viewport_size['width']}"
    _open_card_window(pg)
    _tap(pg, pg.locator("#sheet [data-act=ch-cat-new-open]"))
    pg.wait_for_selector("#sheet [data-form=choose-cat-new] select[name=section]")
    assert pg.locator("#sheet [data-form=choose-cat-new] select[name=section]").input_value() == str(depts["first"])
    # with a parent the department is the parent's: the field goes away
    pg.select_option("#sheet [data-form=choose-cat-new] select[name=parent]", str(_cat(pg, "Moduły")))
    pg.wait_for_function("!document.querySelector('#sheet [data-form=choose-cat-new] select[name=section]')")
    pg.select_option("#sheet [data-form=choose-cat-new] select[name=parent]", "")
    pg.wait_for_selector("#sheet [data-form=choose-cat-new] select[name=section]")
    pg.fill("#sheet [data-form=choose-cat-new] [name=name]", name)
    pg.select_option("#sheet [data-form=choose-cat-new] select[name=section]", str(depts["second"]))
    assert pg.locator("#sheet [data-form=choose-cat-new] [name=name]").input_value() == name  # kept over the redraw
    _tap(pg, pg.locator("#sheet [data-form=choose-cat-new] .btn.pri"))
    made = _wait(pg, seen, "POST", r"/api/settings/categories")
    assert len(made) == 1 and _body(made[0]) == {"name": name, "parent": None}
    new_id = _cat_made(pg, name)
    sec = _wait(pg, seen, "PUT", rf"/api/hub/categories/{new_id}/section")
    assert len(sec) == 1 and _body(sec[0]) == {"section": depts["second"]}
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}")
    assert len(posts) == 1 and _body(posts[0]) == {"category": new_id}


def test_stage4_cat_department_proposal_label_has_the_department(pg, seeded, own_proposal, depts):
    _proposal(pg, own_proposal)
    tranz = _cat(pg, "Tranzystory")
    _tap(pg, pg.locator("#sheet [data-act=pf-cat-pick]"))
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet #ch-cat-secs [data-v=all]"))
    pg.wait_for_selector(f"#sheet [data-act=ch-cat-pick][data-v='{tranz}']")
    _pick(pg, tranz)
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    assert _prop_value(pg) == f"{depts['second_name']} → Tranzystory"  # "Section → Name", as the form submitted before
    assert f"{depts['second_name']} → Tranzystory" in pg.locator("#sheet form[data-form=prop-edit] .fld", has_text="Kategoria").inner_text()
