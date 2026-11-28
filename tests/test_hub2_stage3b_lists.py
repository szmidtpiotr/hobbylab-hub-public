"""Stage 3B of the hub2 rollout, the lists: Find, Boxes (the list, a box page and
their windows) and sort mode (docs/przyciski-hub2.md, part (d)).

Two levels, like `test_hub2_stage3b`:

* static — the texts, the wiring of the shared pieces (select-all, the menu);
* browser — a throw-away server (the fixtures of `test_hub2_stage3`, never a
  live one), headless Chromium at 1440x900 (desk) and at 390x844 / 360x740
  with touch (phone). Skipped when Chromium is missing.

Tests that write (put a part away, mark a box full) come last in their group:
the server is shared by the whole module.
"""

import json
import urllib.request

import pytest

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    HUB2,
    _page,
    _pl,
    _read,
    _texts,
    browser,
    server,
)
from tests.test_hub2_stage3b import CLIP, MEASURE, _hit_overlaps, _press

# --- static --------------------------------------------------------------------------

NEW_KEYS = {
    "boxes.unfold_all": ("Rozwiń wszystko", "Expand everything"),
    "boxes.full_toggle": ("Pełne pudełko", "Full box"),
    "boxes.photo_toggle": ("Zdjęcie pudełka", "Box photo"),
    "menu.more_box": ("Więcej: pudełko", "More: box"),
    "common.select_visible": ("Zaznacz widoczne ({n})", "Select visible ({n})"),
    "common.selected_n": ("Zaznaczono: {n}", "Selected: {n}"),
}

CHANGED_KEYS = {
    "boxes.find_btn": ("Włóż część…", "Put a part in…"),
    "boxes.fill_from_loose": ("Włóż z „Bez pudełka”", "Put in from “No box”"),
    "boxf.move_box": ("Przenieś pudełko…", "Move box…"),
    "boxf.pick": ("Wybierz pudełko…", "Choose a box…"),
    "boxf.change": ("Wybierz pudełko…", "Choose a box…"),
    "wiz.open": ("Zmień układ…", "Change layout…"),
    "wiz.reset": ("Przywróć ścianki", "Restore walls"),
    "sort.finish": ("Zakończ", "Finish"),
    "empty.type": ("Wpisz ręcznie", "Type it in"),
}


def test_3b_lists_texts_exist_in_both_languages_with_the_agreed_words():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in {**NEW_KEYS, **CHANGED_KEYS}.items():
        assert pl.get(key) == want_pl, key
        assert en.get(key) == want_en, key
    assert pl["boxes.fold_all"] == "Zwiń wszystko"
    # the keys the screens stopped using stay in the files (the parity check wants them)
    for key in ("boxes.sections_shut", "boxes.sections_open", "boxes.full_on", "boxes.full_off",
                "boxes.photo_show", "boxes.photo_hide", "boxes.find_close", "find.open", "find.tree_open"):
        assert key in pl and key in en, key


def test_3b_lists_the_old_controls_are_gone_from_the_code():
    find, boxes = _read("find.js"), _read("boxes.js")
    assert "t('find.open')" not in find and "find.tree_open" not in find
    assert "box-sections-all" not in boxes.split("makeActions")[0]  # no button, only the action
    for gone in ('data-act="sort-sel-none"', 'data-act="sort-sel-all"', "boxes.sections_shut", "boxes.full_on",
                 "boxes.find_close", "quick.done"):
        assert gone not in boxes, gone
    assert 'class="btn ghost"' not in boxes and 'class="btn ghost"' not in find
    assert "btn quiet\" data-act=\"find-tab\"" not in find


def test_3b_lists_select_all_helper_is_shared_and_wired():
    core = _read("core.js")
    assert "export function selectAll(" in core and "export function syncIndeterminate(" in core
    hub = _read("hub.js")
    assert "syncIndeterminate();" in hub and "syncIndeterminate}" in hub
    assert "selectAll(" in _read("boxes.js")
    css = _read("hub.css")
    assert ".selall{" in css and ".listmore{" in css


def test_3b_lists_menu_supports_switch_items():
    menu = _read("menu.js")
    assert "menuitemcheckbox" in menu and "aria-checked" in menu
    assert "MENUS['box-more']" in _read("boxes.js")


# --- the pages ---------------------------------------------------------------------------


def _fixture_page(browser, server, **options):
    context, page = _page(browser, server, **options)
    page.touch = bool(options.get("has_touch"))
    _pl(page)
    return context, page


@pytest.fixture
def ldesk(browser, server):
    context, page = _fixture_page(browser, server, viewport={"width": 1440, "height": 900})
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def lphone(browser, server):
    context, page = _fixture_page(
        browser, server, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def lphone360(browser, server):
    context, page = _fixture_page(
        browser, server, viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True
    )
    yield page
    context.close()
    assert page.dialogs == []


def _call(server, method, path, body=None):
    request = urllib.request.Request(  # noqa: S310
        server["base"] + path,
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)


@pytest.fixture(scope="module")
def extra(server):
    """A bare box (no compartments), a box with a layout, one of its compartments."""
    bare = _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": "Pusty karton L"})
    grid = _call(
        server,
        "POST",
        "/api/hub/boxes/layout",
        {"rows": 1, "cols": 2, "cells": [{"r": 0, "c": 0, "h": 1, "w": 1}, {"r": 0, "c": 1, "h": 1, "w": 1}],
         "parent": None, "name": "Siatka L"},
    )
    boxes = {b["id"]: b for b in grid["boxes"]}
    cell = next(b["id"] for b in boxes.values() if b.get("parent") == grid["box"])
    return {"bare": bare["created"], "grid": grid["box"], "cell": cell}


def _go(page, hash_):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")
    # a window left open by the previous step of the test goes away with the page change
    page.evaluate("() => { if (hub.state.sheet) { hub.state.sheet = null; hub.render(); } }")
    page.wait_for_timeout(350)


def _view_buttons(page):
    return page.evaluate(MEASURE)


def _pri(page, scope="#view"):
    return page.evaluate(
        """(scope) => [...document.querySelectorAll(scope + ' .btn.pri')].filter((e) => e.checkVisibility()).map((e) => (e.dataset.act || e.getAttribute('href') || e.textContent.trim()))""",
        scope,
    )


BORDERED = """(scope) => [...document.querySelectorAll(scope + ' .btn')].filter((e) => e.checkVisibility()
  && ['Top', 'Right', 'Bottom', 'Left'].some((s) => parseFloat(getComputedStyle(e)['border' + s + 'Width']) > 0))
  .map((e) => e.textContent.trim().slice(0, 30))"""


def _desk_rules(page, scope="#view"):
    """Desk: at most one primary, every button 32 px, no bordered button, hit areas apart."""
    assert len(_pri(page, scope)) <= 1, _pri(page, scope)
    buttons = [b for b in _view_buttons(page) if not b["big"] and not b["keep"]]
    assert [(b["txt"], b["h"]) for b in buttons if abs(b["h"] - 32) > 1] == []
    assert page.evaluate(BORDERED, scope) == []
    assert _hit_overlaps(_view_buttons(page)) == []


def _menu_labels(page):
    return [x.strip() for x in page.locator("#menu .menu-item").all_inner_texts()]


def _open_menu(page, scope="#view .boxacts"):
    _press(page, page.locator(f"{scope} [data-act=menu-open]"))
    page.wait_for_selector("#menu .menu")


# --- Find ----------------------------------------------------------------------------------


def test_3b_lists_find_empty_query_desk(ldesk, server):
    _go(ldesk, "#/find")
    _desk_rules(ldesk)
    assert _pri(ldesk) == []  # no query: no primary on the screen
    # the side panel: sort mode is a quiet link with its icon; "Tree" is gone, the title is the way in
    side = ldesk.locator("#view .side")
    assert side.locator("a.btn[href='#/sort']").count() == 1
    assert side.locator(".btn", has_text="Drzewo").count() == 0
    head = ldesk.locator("#view .cats-card .catshead")
    assert head.text_content().strip() == "Kategorie" and head.locator("svg").count() == 1
    head.click()
    ldesk.wait_for_selector("#view .ctree")
    assert ldesk.evaluate("hub.state.findTab") == "cats"
    # "Show more" in the tree is a quiet button of the same kind
    assert ldesk.locator("#view .ctree [data-act=cat-all]").count() in (0, 1)


def test_3b_lists_find_hit_has_one_primary_and_no_open_button(ldesk, server):
    _go(ldesk, "#/find?q=Etap%20trzy%20opornik%201")
    ldesk.wait_for_selector("#view .tophit")
    _desk_rules(ldesk)
    assert _pri(ldesk) == ["find-take"]
    top = ldesk.locator("#view .tophit")
    assert top.locator("[data-act=find-put-back]").get_attribute("class") == "btn"
    # no "Otwórz" button: the name (with an arrow) and the thumbnail open the card
    assert top.locator("a.btn").count() == 0
    name = top.locator("h3 a.nm")
    assert ldesk.locator("#view .tophit h3 > svg").count() == 1
    assert top.locator("a.thlink").get_attribute("href") == name.get_attribute("href")
    # "Took one" sends the same request as before; "Put back" too
    with ldesk.expect_request(lambda r: r.method == "POST" and r.url.endswith("/take")):
        top.locator("[data-act=find-take]").click()
    ldesk.wait_for_selector("#toast")
    with ldesk.expect_request(lambda r: r.method == "POST" and r.url.endswith("/put-back")):
        ldesk.locator("#view .tophit [data-act=find-put-back]").click()
    # the name opens the card
    ldesk.locator("#view .tophit h3 a.nm").click()
    ldesk.wait_for_function("location.hash.startsWith('#/part/')")


def test_3b_lists_find_put_back_is_primary_when_there_is_no_took_one(ldesk, server):
    _go(ldesk, "#/find?q=Etap%20trzy%20opornik%201")
    ldesk.wait_for_selector("#view .tophit")
    ldesk.evaluate(
        "() => { const p = hub.state.snap.parts.find((x) => x.name === 'Etap trzy opornik 1'); p.q = {k: 'exact', n: 0}; hub.render(); }"
    )
    ldesk.wait_for_function("document.querySelector('#view [data-act=find-take]') === null")
    assert _pri(ldesk) == ["find-put-back"]


def test_3b_lists_find_empty_result_has_one_primary_and_the_merged_filters(ldesk, server):
    _go(ldesk, "#/find?q=zzzznothing&mount=SMD")
    ldesk.wait_for_selector("#view .empty")
    _desk_rules(ldesk)
    assert _pri(ldesk) == ["find-add-manual"]
    reset = ldesk.locator("#view [data-act=find-reset]")
    assert reset.get_attribute("class") == "btn"
    reset.click()
    ldesk.wait_for_function("hub.state.mount === 'all'")
    ldesk.locator("#view [data-act=find-add-manual]").click()
    ldesk.wait_for_function("location.hash.startsWith('#/add/manual')")


def test_3b_lists_find_active_filters_are_chips_and_each_clears(ldesk, server):
    _go(ldesk, "#/find?pkg=DIP-8&cat=1")
    for act, state in (("pkg-clear", "pkg"), ("cat", "cat")):
        chip = ldesk.locator(f"#view .filters [data-act={act}]")
        if not chip.count():
            continue
        assert "fchip" in chip.get_attribute("class") and "btn" not in chip.get_attribute("class").split()
        assert chip.get_attribute("aria-label")
    ldesk.evaluate("() => { hub.state.pkg = 'X'; hub.state.mount = 'SMD'; hub.render(); }")
    ldesk.wait_for_selector("#view .filters [data-act=pkg-clear].chip")
    ldesk.locator("#view .filters [data-act=pkg-clear]").click()
    ldesk.wait_for_function("hub.state.pkg === ''")


def test_3b_lists_find_datasheet_list_button_is_quiet_with_a_spark(ldesk, server):
    _go(ldesk, "#/find?list=no_datasheet")
    button = ldesk.locator("#view [data-act=ast-datasheets]")
    button.wait_for()
    assert button.get_attribute("class") == "btn" and button.locator("svg").count() == 1
    _desk_rules(ldesk)


def test_3b_lists_find_phone_filters_sheet(lphone, server):
    _go(lphone, "#/find")
    button = lphone.locator("#view [data-act=find-filters]")
    assert button.get_attribute("aria-pressed") == "false"
    _press(lphone, button)
    lphone.wait_for_selector("#sheet .sheet")
    # nothing narrows the search yet: one primary, no "clear"
    assert _pri(lphone, "#sheet") == ["sheet-close"]
    assert lphone.locator("#sheet [data-act=find-reset]").count() == 0
    # narrow it: "Clear filters" appears (quiet) before the primary, which stays last
    _press(lphone, lphone.locator("#sheet [data-act=mount][data-v=SMD]"))
    lphone.wait_for_selector("#sheet [data-act=find-reset]")
    foot = lphone.locator("#sheet .row.end > .btn")
    assert foot.count() == 2
    assert foot.nth(0).get_attribute("data-act") == "find-reset" and "pri" not in foot.nth(0).get_attribute("class")
    assert foot.nth(1).get_attribute("data-act") == "sheet-close" and "pri" in foot.nth(1).get_attribute("class")
    assert _pri(lphone, "#sheet") == ["sheet-close"]
    _press(lphone, foot.nth(1))
    lphone.wait_for_function("document.getElementById('sheet').hidden")
    # the "Filters (n)" button is a toggle with a constant meaning; the chip of the view says how to go back
    button = lphone.locator("#view [data-act=find-filters]")
    assert button.get_attribute("aria-pressed") == "true" and "(1)" in button.inner_text()
    lphone.evaluate("() => { hub.state.findTab = 'cats'; hub.render(); }")
    chip = lphone.locator("#view .findfold [data-act=find-tab]")
    assert chip.get_attribute("aria-label") == "Wróć do wyników" and "fchip" in chip.get_attribute("class")


# --- Boxes: the list ----------------------------------------------------------------------


def test_3b_lists_boxes_list_desk(ldesk, server, extra):
    _go(ldesk, "#/boxes")
    _desk_rules(ldesk)
    assert _pri(ldesk) == ["#/sort"]
    add = ldesk.locator("#view [data-act=box-wizard][data-v='']").first
    assert add.get_attribute("class") == "btn"
    # one fold control, no second "Fold all / Expand all" above the tiles
    assert ldesk.locator("#view [data-act=box-sections-all]").count() == 0
    assert ldesk.locator("#view [data-act=box-fold-all]").count() == 1
    fold = ldesk.locator("#view [data-act=box-fold-all]")
    assert "icon" in fold.get_attribute("class") and fold.get_attribute("aria-label") == "Zwiń wszystko"
    assert fold.get_attribute("data-tip") == "Zwiń wszystko"
    # the letter groups are foldable headers of the one pattern
    heads = ldesk.locator("#view .bsec-head .sectog")
    assert heads.count() >= 1 and heads.first.get_attribute("aria-expanded") == "true"


def test_3b_lists_boxes_fold_control_folds_and_expands(ldesk, server, extra):
    _go(ldesk, "#/boxes")
    fold = ldesk.locator("#view [data-act=box-fold-all]")
    opened = ldesk.locator("#view .sectog[aria-expanded=true]").count()
    assert opened >= 1
    fold.click()
    ldesk.wait_for_function("document.querySelectorAll('#view .sectog[aria-expanded=true]').length === 0")
    fold = ldesk.locator("#view [data-act=box-fold-all]")
    assert fold.get_attribute("aria-label") == "Rozwiń wszystko" and fold.get_attribute("data-v") == "open"
    assert ldesk.locator("#view .btree").count() == 0  # no tree: the sections stand over the tiles
    fold.click()
    ldesk.wait_for_function("document.querySelectorAll('#view .sectog[aria-expanded=true]').length > 0")
    assert ldesk.locator("#view [data-act=box-fold-all]").get_attribute("aria-label") == "Zwiń wszystko"
    # one group by hand: the same action as always
    ldesk.locator("#view .sectog").first.click()
    ldesk.wait_for_function("document.querySelector('#view .sectog').getAttribute('aria-expanded') === 'false'")
    ldesk.evaluate("() => localStorage.removeItem('hub-box-sections-shut')")


def test_3b_lists_boxes_add_box_sheet_footer_and_wizard(ldesk, server, extra):
    _go(ldesk, "#/boxes")
    ldesk.locator("#view [data-act=box-wizard][data-v='']").first.click()
    ldesk.wait_for_selector("#sheet form[data-form=wiz-size]")
    foot = ldesk.locator("#sheet .row.end > .btn")
    assert [foot.nth(i).inner_text().strip() for i in range(foot.count())] == ["Anuluj", "Dalej"]
    assert "quiet" in foot.nth(0).get_attribute("class") and "pri" in foot.nth(1).get_attribute("class")
    assert _pri(ldesk, "#sheet") == ["Dalej"]
    ldesk.fill("#wiz-name", "Karton kreator L")
    ldesk.fill("[data-form=wiz-size] [name=rows]", "2")
    ldesk.fill("[data-form=wiz-size] [name=cols]", "3")
    ldesk.locator("#sheet form[data-form=wiz-size] [type=submit]").click()
    ldesk.wait_for_selector("#sheet [data-act=wiz-save]")
    labels = ldesk.evaluate(
        "[...document.querySelectorAll('#sheet .row.end > *')].map((e) => e.tagName === 'SPAN' ? 'grow' : e.textContent.trim())"
    )
    assert labels == ["Przywróć ścianki", "grow", "Dodaj pudełko"]
    assert ldesk.locator("#sheet [data-act=wiz-save] svg").count() == 0  # no check mark in front
    assert _pri(ldesk, "#sheet") == ["wiz-save"]
    assert ldesk.evaluate(BORDERED, "#sheet") == []
    ldesk.keyboard.press("Escape")


def test_3b_lists_boxes_pick_sheet_has_the_options_as_rows(ldesk, server, extra):
    _go(ldesk, "#/box/" + str(extra["bare"]))
    ldesk.locator("#view .boxacts [data-act=menu-open]").click()
    ldesk.wait_for_selector("#menu .menu")
    ldesk.locator("#menu [data-act=box-parent]").click()
    ldesk.wait_for_selector("#sheet .sheet")
    # the first row of the lists is "Top level" (the place window's "without a box" row, P4.5);
    # "Add box" stays a quiet button; nothing is primary
    first = ldesk.locator("#sheet #ch-place-list .picks .pick").first
    assert first.get_attribute("data-act") == "ch-place-none" and first.inner_text().strip() == "Na wierzch (w żadnym pudełku)"
    assert ldesk.locator("#sheet [data-act=ch-place-new]").get_attribute("class") == "btn"
    assert _pri(ldesk, "#sheet") == []
    assert ldesk.evaluate(BORDERED, "#sheet") == []
    ldesk.keyboard.press("Escape")


# --- Boxes: a box page --------------------------------------------------------------------

FULL_MENU = ["Etykieta…", "Zmień układ…", "Przenieś pudełko…", "Pełne pudełko", "Pudełko projektu…", "Dodaj pudełko", "Tryb sortowania"]


def _box(page, extra, key):
    _go(page, f"#/box/{extra[key] if key in extra else key}")
    page.wait_for_selector("#view .bdetail")


def test_3b_lists_box_page_plain_box(ldesk, server, extra):
    _box(ldesk, extra, "bare")
    _desk_rules(ldesk)
    row = ldesk.locator("#view .boxacts")
    kinds = ldesk.evaluate(
        """() => [...document.querySelectorAll('#view .boxacts > *')].map((e) => [e.dataset.act, e.classList.contains('pri') ? 'pri' : e.classList.contains('icon') ? 'icon' : 'quiet'])"""
    )
    assert kinds == [
        ["box-find-open", "pri"], ["sort-into", "quiet"], ["box-wizard", "quiet"], ["menu-open", "icon"],
    ]
    assert _pri(ldesk) == ["box-find-open"]
    assert row.locator("[data-act=box-wizard]").inner_text().strip() == "Dodaj kuwetę"
    # the header "Add box" / "Sort mode" is not on the page: they live in the menu
    assert ldesk.locator("#view [data-act=box-wizard][data-v='']:not([data-parent])").count() == 0
    assert ldesk.locator("#view a.btn[href='#/sort']").count() == 0
    # rename is an icon beside the code
    rename = ldesk.locator("#view .binfo [data-act=box-rename]")
    assert "icon" in rename.get_attribute("class") and rename.get_attribute("aria-label") == "Zmień nazwę"
    assert rename.get_attribute("data-tip") == "Zmień nazwę"
    # a bare box has no grid: the photo is the big picture, so the menu has no photo item
    _open_menu(ldesk)
    assert _menu_labels(ldesk) == FULL_MENU
    assert ldesk.locator("#menu .menu-sep").count() == 1
    assert ldesk.locator("#menu .menu-item.danger").count() == 0  # a box cannot be deleted from here
    assert ldesk.locator("#view .bphoto").count() == 1
    ldesk.keyboard.press("Escape")


def test_3b_lists_box_page_with_trays_has_the_photo_item(ldesk, server, extra):
    _go(ldesk, f"#/box/{server['box']}")
    ldesk.wait_for_selector("#view .bdetail")
    _desk_rules(ldesk)
    assert _pri(ldesk) == ["box-find-open"]
    _open_menu(ldesk)
    assert _menu_labels(ldesk) == ["Zrób zdjęcie pudełka…", *FULL_MENU]
    ldesk.keyboard.press("Escape")
    # the photo chip is a switch with a constant label (only when there is a photo)
    assert ldesk.locator("#view [data-act=box-photo-toggle]").count() in (0, 1)


def test_3b_lists_box_page_with_a_layout_and_a_compartment(ldesk, server, extra):
    _box(ldesk, extra, "grid")
    _desk_rules(ldesk)
    kinds = ldesk.evaluate("[...document.querySelectorAll('#view .boxacts > *')].map((e) => e.dataset.act)")
    assert kinds == ["box-find-open", "sort-into", "menu-open"]  # no "Add a tray" on a box with a layout
    _open_menu(ldesk)
    assert _menu_labels(ldesk)[0] == "Zrób zdjęcie pudełka…" and len(_menu_labels(ldesk)) == 8
    ldesk.keyboard.press("Escape")
    # a compartment: G and "put in from No box", the menu holds the label, the photo and the two global items
    _box(ldesk, extra, "cell")
    _desk_rules(ldesk)
    kinds = ldesk.evaluate("[...document.querySelectorAll('#view .boxacts > *')].map((e) => e.dataset.act)")
    assert kinds == ["box-find-open", "sort-into", "menu-open"]
    _open_menu(ldesk)
    assert _menu_labels(ldesk) == ["Zrób zdjęcie pudełka…", "Etykieta…", "Dodaj pudełko", "Tryb sortowania"]
    ldesk.keyboard.press("Escape")


def test_3b_lists_every_box_menu_item_runs_its_old_action(ldesk, server, extra):
    box = extra["bare"]

    def open_item(label):
        _go(ldesk, f"#/box/{box}")
        _open_menu(ldesk)
        ldesk.locator("#menu .menu-item", has_text=label).click()

    open_item("Etykieta…")
    ldesk.wait_for_function("hub.state.sheet?.kind === 'label'")
    foot = ldesk.locator("#sheet form[data-form=label] .row.end > .btn")
    assert [foot.nth(i).inner_text().strip() for i in range(foot.count())] == ["Anuluj", "Drukuj"]
    assert ldesk.locator("#sheet #label-print svg").count() == 0
    assert _pri(ldesk, "#sheet") == ["Drukuj"]
    open_item("Zmień układ…")
    ldesk.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    open_item("Przenieś pudełko…")
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-place' && document.querySelector('#sheet h2')?.textContent === 'Przenieś to pudełko do…'")
    open_item("Dodaj pudełko")
    ldesk.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    assert "Nowe" in ldesk.locator("#sheet h2").inner_text() or ldesk.locator("#sheet h2").count() == 1
    open_item("Tryb sortowania")
    ldesk.wait_for_function("location.hash === '#/sort'")
    # the photo item opens the "Where from" window
    _go(ldesk, f"#/box/{server['box']}")
    _open_menu(ldesk)
    ldesk.locator("#menu .menu-item", has_text="Zrób zdjęcie pudełka").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")
    # rename (the icon): a form with Cancel (quiet) and Save (primary)
    _go(ldesk, f"#/box/{box}")
    ldesk.locator("#view [data-act=box-rename]").click()
    ldesk.wait_for_selector("#sheet form[data-form=box-name]")
    foot = ldesk.locator("#sheet form[data-form=box-name] .row.end > .btn")
    assert [foot.nth(i).inner_text().strip() for i in range(foot.count())] == ["Anuluj", "Zapisz"]
    assert "quiet" in foot.nth(0).get_attribute("class") and _pri(ldesk, "#sheet") == ["Zapisz"]


def test_3b_lists_box_find_sheet_has_no_close_button_and_a_link(ldesk, server, extra):
    _box(ldesk, extra, "bare")
    ldesk.locator("#view [data-act=box-find-open]").click()
    ldesk.wait_for_selector("#ch-part-q")
    ldesk.fill("#ch-part-q", "Truncation")
    ldesk.wait_for_selector("#sheet [data-act=ch-part-pick]")
    puts = ldesk.locator("#sheet [data-act=ch-part-pick]")
    assert "pick" in puts.first.get_attribute("class").split() and puts.first.locator("svg").count() == 0
    assert ldesk.locator("#sheet .btn[data-act=sheet-close]:not(.x)").count() == 0  # no "Zamknij" under the list
    link = ldesk.locator("#sheet a.linkish")
    assert link.count() == 1 and link.get_attribute("href") == f"#/box/{extra['bare']}"
    assert _pri(ldesk, "#sheet") == []
    assert ldesk.evaluate(BORDERED, "#sheet") == []
    # the old way out stays: the cross
    assert ldesk.locator("#sheet .x[data-act=sheet-close]").count() == 1


def test_3b_lists_box_quick_sheet_has_no_photo_row_and_no_close_button(ldesk, server, extra):
    _go(ldesk, "#/sort")
    ldesk.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
    ldesk.wait_for_selector("#view [data-act=box-quick]")
    ldesk.locator("#view [data-act=box-quick]").click()
    ldesk.wait_for_selector("#sheet[data-sk=box-quick]")
    # one way to the photo: the big picture; the rows are rename, layout, label
    assert ldesk.locator("#sheet .picks .pick").count() == 3
    assert ldesk.locator("#sheet .picks [data-act=box-photo-src]").count() == 0
    assert ldesk.locator("#sheet .bphoto[data-act=box-photo-src]").count() == 1
    assert ldesk.locator("#sheet .btn:not(.x)").count() == 0
    link = ldesk.locator("#sheet [data-act=box-quick-page]")
    assert "linkish" in link.get_attribute("class")
    link.click()
    ldesk.wait_for_function(f"location.hash === '#/box/{server['box']}'")


def test_3b_lists_cell_pick_sheet_buttons_are_quiet(ldesk, server, extra):
    # the compartment window is the unfolded grid of the place window now (P4.5): same quiet buttons
    # (sort mode picks a box in one tap — `cells: false`; box-into-box still unfolds the grid)
    _go(ldesk, "#/sort")
    ldesk.locator("#view [data-act=sort-pick]").first.click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    ldesk.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{extra['grid']}']").first.click()
    ldesk.wait_for_function("!hub.state.sheet")
    ldesk.evaluate("(id) => { hub.actions['box-parent'](String(id)); hub.render(); }", extra["bare"])
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    ldesk.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{extra['grid']}']").first.click()
    ldesk.wait_for_selector("#sheet .bgrid")
    kinds = ldesk.evaluate("[...document.querySelectorAll('#sheet #ch-place-grid .row.end .btn')].map((e) => [e.dataset.act, e.className])")
    assert [k[0] for k in kinds] == ["ch-place-layout", "ch-place-whole"] and all(k[1] == "btn" for k in kinds)
    assert _pri(ldesk, "#sheet") == []
    assert ldesk.locator("#sheet [data-act=ch-place-layout]").inner_text().strip() == "Zmień układ…"
    ldesk.keyboard.press("Escape")
    # the sort mode's own compartment window keeps its buttons
    ldesk.evaluate("(id) => { hub.state.sheet = {kind: 'sort-cell', box: id, parts: []}; hub.render(); }", extra["grid"])
    ldesk.wait_for_selector("#sheet .bgrid")
    kinds = ldesk.evaluate("[...document.querySelectorAll('#sheet .row.end .btn')].map((e) => [e.dataset.act, e.className])")
    assert [k[0] for k in kinds] == ["cell-layout", "sort-cell"] and all(k[1] == "btn" for k in kinds)
    assert _pri(ldesk, "#sheet") == []


def test_3b_lists_box_menu_by_keyboard(ldesk, server, extra):
    _box(ldesk, extra, "bare")
    trigger = ldesk.locator("#view .boxacts [data-act=menu-open]")
    assert trigger.get_attribute("aria-label") == "Więcej: pudełko" and trigger.get_attribute("aria-haspopup") == "menu"
    trigger.focus()
    ldesk.keyboard.press("Enter")
    ldesk.wait_for_selector("#menu .menu")

    def active():
        return ldesk.evaluate("document.activeElement.textContent.trim()")

    assert active() == "Etykieta…"
    ldesk.keyboard.press("ArrowDown")
    assert active() == "Zmień układ…"
    ldesk.keyboard.press("End")
    assert active() == "Tryb sortowania"
    ldesk.keyboard.press("ArrowDown")  # wraps
    assert active() == "Etykieta…"
    ldesk.keyboard.press("p")
    assert active() == "Przenieś pudełko…"
    # the switch item is a menuitemcheckbox with the state
    full = ldesk.locator("#menu [data-act=box-full]")
    assert full.get_attribute("role") == "menuitemcheckbox" and full.get_attribute("aria-checked") in ("true", "false")
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_function("document.getElementById('menu').hidden")
    assert ldesk.evaluate("document.activeElement.dataset.act") == "menu-open"


def test_3b_lists_full_box_is_a_switch_with_one_label(ldesk, server, extra):
    box = extra["bare"]
    _box(ldesk, extra, "bare")
    _open_menu(ldesk)
    item = ldesk.locator("#menu [data-act=box-full]")
    assert item.get_attribute("aria-checked") == "false" and item.inner_text().strip() == "Pełne pudełko"
    with ldesk.expect_request(lambda r: r.method == "POST" and r.url.endswith(f"/boxes/{box}/full")) as sent:
        item.click()
    assert json.loads(sent.value.post_data) == {"full": True}
    ldesk.wait_for_selector("#view .chip:has-text('pełne')")
    _open_menu(ldesk)
    item = ldesk.locator("#menu [data-act=box-full]")
    assert item.get_attribute("aria-checked") == "true" and item.inner_text().strip() == "Pełne pudełko"
    assert item.locator("svg").count() == 1  # the check mark
    with ldesk.expect_request(lambda r: r.method == "POST" and r.url.endswith(f"/boxes/{box}/full")) as sent:
        item.click()
    assert json.loads(sent.value.post_data) == {"full": False}


def test_3b_lists_box_find_put_sends_the_old_request(ldesk, server, extra):
    _box(ldesk, extra, "bare")
    ldesk.locator("#view [data-act=box-find-open]").click()
    ldesk.fill("#ch-part-q", "Truncation test part 0")
    ldesk.wait_for_selector("#sheet [data-act=ch-part-pick]")
    with ldesk.expect_request(lambda r: r.method == "POST" and "/box" in r.url and "/parts/" in r.url) as sent:
        ldesk.locator("#sheet [data-act=ch-part-pick]").first.click()
    assert json.loads(sent.value.post_data)["box"] == extra["bare"]


# --- sort mode ----------------------------------------------------------------------------


def _sort(page, server, box=True):
    _go(page, "#/sort")
    if box:
        page.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
    page.wait_for_selector("#view .sortrow")
    page.wait_for_timeout(300)


def _selall(page):
    return page.evaluate(
        """() => { const i = document.querySelector('#view .selall input'); return i ? {checked: i.checked, indeterminate: i.indeterminate,
          mode: i.dataset.selall, label: i.parentElement.textContent.trim(), act: i.dataset.act} : null; }"""
    )


def test_3b_lists_sort_without_a_box_has_the_one_primary(ldesk, server):
    _sort(ldesk, server, box=False)
    _desk_rules(ldesk)
    assert _pri(ldesk) == ["sort-pick"]
    state = _selall(ldesk)
    assert state["mode"] == "none" and not state["checked"] and not state["indeterminate"]
    assert state["label"].startswith("Zaznacz widoczne (") and state["act"] == "sort-sel-all"
    # no "Select visible" / "Deselect" buttons any more
    assert ldesk.locator("#view .btn[data-act=sort-sel-all], #view .btn[data-act=sort-sel-none]").count() == 0
    # the rows have no per-row buttons without a box
    assert ldesk.locator("#view .sortrow .sortbtns").count() == 0


def test_3b_lists_sort_bar_with_a_box_has_two_quiet_buttons_and_no_primary(ldesk, server):
    _sort(ldesk, server)
    _desk_rules(ldesk)
    assert _pri(ldesk) == []
    bar = ldesk.evaluate("[...document.querySelectorAll('#view .sortbar:not(.bulk) .btn')].map((e) => [e.dataset.act, e.className, e.textContent.trim()])")
    assert bar == [["sort-pick", "btn", "Zmień pudełko"], ["sort-stop", "btn", "Zakończ"]]
    row = ldesk.evaluate("[...document.querySelector('#view .sortrow .sortbtns').children].map((e) => [e.dataset.act, e.className])")
    assert row[0] == ["sort-put", "btn"]
    # the "In the box" header is a folding header of the one pattern
    head = ldesk.locator("#view .inbox-head .sectog")
    assert head.get_attribute("aria-expanded") == "false"
    head.click()
    ldesk.wait_for_selector("#view .inbox-head .sectog[aria-expanded=true]")
    _desk_rules(ldesk)
    # the inbox rows: "Other compartment" only with a layout; "Take out" is quiet
    takeout = ldesk.locator("#view .inbox-row [data-act=sort-takeout]").first
    assert takeout.get_attribute("class") == "btn"


def test_3b_lists_sort_select_all_tick_box_goes_none_all_none_and_partial(ldesk, server):
    _sort(ldesk, server)
    rows = ldesk.locator("#view .sortrow input[data-act=sort-sel]")
    n = rows.count()
    assert n >= 2
    state = _selall(ldesk)
    assert state["mode"] == "none"
    # none -> all
    ldesk.locator("#view .selall input").click()
    ldesk.wait_for_function("document.querySelector('#view .selall input').dataset.selall === 'all'")
    state = _selall(ldesk)
    assert state["checked"] and not state["indeterminate"] and state["label"] == f"Zaznaczono: {n}"
    assert ldesk.locator("#view .sortrow input[data-act=sort-sel]:checked").count() == n
    # the actions of the old buttons appear with the ticks: one primary, "Change plan…" quiet, no "Deselect"
    assert _pri(ldesk) == ["sort-put-sel"]
    assert ldesk.locator("#view [data-act=sort-replan]").get_attribute("class") == "btn"
    assert ldesk.locator("#view .btn[data-act=sort-sel-none]").count() == 0
    assert ldesk.locator("#view [data-act=sort-put-sel]").inner_text().strip().startswith("Włóż zaznaczone do ")
    _desk_rules(ldesk)
    # all -> none
    ldesk.locator("#view .selall input").click()
    ldesk.wait_for_function("document.querySelector('#view .selall input').dataset.selall === 'none'")
    assert ldesk.locator("#view .sortrow input[data-act=sort-sel]:checked").count() == 0
    assert _pri(ldesk) == []
    # one row ticked: the box is indeterminate
    rows.first.click()
    ldesk.wait_for_function("document.querySelector('#view .selall input').dataset.selall === 'some'")
    state = _selall(ldesk)
    assert state["indeterminate"] and not state["checked"] and state["label"] == "Zaznaczono: 1"
    # a tap on a partial box clears
    ldesk.locator("#view .selall input").click()
    ldesk.wait_for_function("document.querySelector('#view .selall input').dataset.selall === 'none'")
    assert ldesk.locator("#view .sortrow input[data-act=sort-sel]:checked").count() == 0


def test_3b_lists_sort_select_all_from_the_keyboard(ldesk, server):
    _sort(ldesk, server)
    box = ldesk.locator("#view .selall input")
    box.focus()
    ldesk.keyboard.press("Space")
    ldesk.wait_for_function("document.querySelector('#view .selall input').dataset.selall === 'all'")


def test_3b_lists_sort_change_box_opens_the_picker_and_replan_is_reachable(ldesk, server):
    _sort(ldesk, server)
    ldesk.locator("#view [data-act=sort-pick]").click()
    ldesk.wait_for_selector("#sheet [data-act=ch-place-box]")
    assert ldesk.locator("#sheet [data-act=ch-place-new]").get_attribute("class") == "btn"
    assert _pri(ldesk, "#sheet") == []
    ldesk.keyboard.press("Escape")
    ldesk.locator("#view .sortrow input[data-act=sort-sel]").first.click()
    ldesk.locator("#view [data-act=sort-replan]").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-place' && document.querySelector('#sheet h2')?.textContent === 'Nowy plan: które pudełko?'")
    ldesk.keyboard.press("Escape")
    ldesk.locator("#view [data-act=sort-stop]").click()
    ldesk.wait_for_function("hub.state.sortBox === null")


def _plan_the_loose_parts(server, page):
    ids = page.evaluate(
        "() => hub.state.snap.parts.filter((p) => !p.locs.length && p.q.k !== 'none').map((p) => p.id)"
    )
    _call(server, "POST", "/api/hub/placements", {"parts": ids, "box": server["box"]})
    return ids


def test_3b_lists_sort_plan_rows_have_the_not_here_icon_that_arms_first(ldesk, server):
    _go(ldesk, "#/sort")
    ids = _plan_the_loose_parts(server, ldesk)
    ldesk.reload()  # the plan is read when sort mode opens
    ldesk.wait_for_function("window.hub && hub.state.snap")
    ldesk.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
    ldesk.wait_for_function("document.querySelector('#view [data-act=sort-plan-drop]') !== null", timeout=20000)
    ldesk.wait_for_timeout(300)
    _desk_rules(ldesk)
    drop = ldesk.locator("#view [data-act=sort-plan-drop]").first
    assert "icon" in drop.get_attribute("class") and drop.get_attribute("aria-label") == "Nie tu"
    assert drop.get_attribute("data-tip") == "Nie tu" and drop.get_attribute("data-arm") == "tap"
    # the plan's header is a folding header; "Put all" is a quiet button
    assert ldesk.locator("#view .planfold .sectog").count() == 1
    all_ = ldesk.locator("#view [data-act=sort-put-all]")
    assert all_.count() == 1 and all_.get_attribute("class") == "btn"
    # the first tap only arms, the second sends the request
    drop.click()
    ldesk.wait_for_selector("#view [data-act=sort-plan-drop].armed")
    assert not [w for w in ldesk.writes if "/placements/" in w and w.startswith("DELETE")]
    ldesk.wait_for_timeout(900)  # a double click is not a decision
    with ldesk.expect_request(lambda r: r.method == "DELETE" and "/api/hub/placements/" in r.url):
        ldesk.locator("#view [data-act=sort-plan-drop].armed").click()
    assert ids


# --- phones: sizes, covered controls, clipped text -------------------------------------------

HIT = """(scope) => {
  const sel = scope + ' .btn, ' + scope + ' button.chip:not(.pt), ' + scope + ' .chip-btn, ' + scope + ' .sectog, ' + scope
    + ' .selall, ' + scope + ' .linkish, ' + scope + ' .tick, ' + scope + ' .prow-q';
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.closest('[hidden]') || !el.checkVisibility()) continue;
    let w = r.width, h = r.height;
    const pseudo = el.matches('.btn') ? '::before' : el.matches('button.chip') ? '::after' : null;
    if (pseudo) { const c = getComputedStyle(el, pseudo); w = Math.max(w, parseFloat(c.width) || 0); h = Math.max(h, parseFloat(c.height) || 0); }
    const cx = r.x + r.width / 2, cy = r.y + r.height / 2;
    out.push({txt: (el.getAttribute('aria-label') || el.textContent).trim().slice(0, 28), act: el.dataset.act || '', x: cx - w / 2, y: cy - h / 2, w, h,
      pri: el.classList.contains('pri'), btn: el.matches('.btn'), bh: r.height, fixed: Boolean(el.closest('.actbar'))});
  }
  return out;
}"""

# After the page is scrolled to its end, no control may touch the chat button or the bottom bar;
# a control that is in view when centred must be the thing under its own centre.
END = """() => {
  window.scrollTo(0, document.documentElement.scrollHeight);
  for (const s of document.querySelectorAll('.content, #view, main')) s.scrollTop = s.scrollHeight;
  const fab = document.querySelector('.chat-fab');
  const bar = document.querySelector('.tabs, #tabs, nav.tabbar, .tabbar');
  const boxes = [fab, bar].filter(Boolean).map((e) => e.getBoundingClientRect());
  const out = [];
  const sel = '#view .btn, #view .chip-btn, #view .sectog, #view .selall, #view .tick, #view .prow-q, #view a.nm, #view .linkish, #view button.chip';
  for (const el of document.querySelectorAll(sel)) {
    if (el.closest('.actbar') || el.closest('[hidden]') || !el.checkVisibility()) continue;
    const r = el.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight || !r.width) continue;
    for (const b of boxes) {
      const dx = Math.min(r.right, b.right) - Math.max(r.left, b.left);
      const dy = Math.min(r.bottom, b.bottom) - Math.max(r.top, b.top);
      if (dx > 0.5 && dy > 0.5) out.push([(el.getAttribute('aria-label') || el.textContent).trim().slice(0, 24), el.dataset.act || el.className.toString().slice(0, 20), Math.round(dx), Math.round(dy)]);
    }
  }
  return out;
}"""

CENTRED = """() => {
  const out = [];
  const sel = '#view .btn, #view .chip-btn, #view .sectog, #view .selall, #view .tick, #view .prow-q';
  for (const el of [...document.querySelectorAll(sel)]) {
    if (el.closest('[hidden]') || !el.checkVisibility() || !el.getBoundingClientRect().width) continue;
    el.scrollIntoView({block: 'center'});
    const r = el.getBoundingClientRect();
    const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    if (!(hit && (el === hit || el.contains(hit) || hit.contains(el)))) {
      out.push([(el.getAttribute('aria-label') || el.textContent).trim().slice(0, 24), el.dataset.act || '', hit ? hit.className.toString().slice(0, 30) : null]);
    }
  }
  return out;
}"""


# CLIP of test_hub2_stage3b, except for the row of working-list chips, which scrolls sideways by design
CLIP_LISTS = CLIP.replace(
    "if (!r.width || !r.height || el.closest('[hidden]') || !el.checkVisibility()) continue;",
    "if (!r.width || !r.height || el.closest('[hidden]') || el.closest('.wlrow') || !el.checkVisibility()) continue;",
)


def _phone_rules(page, *, chat=True):
    if chat:
        assert page.locator(".chat-fab").count() == 1  # the chat button is really on the page
    hits = page.evaluate(HIT, "#view")
    assert hits
    wrong = []
    for h in hits:
        if h["w"] < 43.9 or h["h"] < 43.9:
            wrong.append((h["txt"], h["act"], "hit", round(h["w"]), round(h["h"])))
        if h["btn"] and abs(h["bh"] - (44 if h["pri"] else 36)) > 1:
            wrong.append((h["txt"], h["act"], "height", h["bh"]))
    assert wrong == []
    # hit areas do not overlap (two controls of one row). The bar fixed above the tab bar is
    # compared with its own buttons only: the page scrolls under it (CENTRED checks that).
    bad = []
    for i, a in enumerate(hits):
        for b in hits[i + 1 :]:
            if a["fixed"] != b["fixed"]:
                continue
            dx = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            dy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            if dx > 0.6 and dy > 0.6:
                bad.append((a["txt"], a["act"], b["txt"], b["act"], round(dx, 1), round(dy, 1)))
    assert bad == []
    assert page.evaluate(CLIP_LISTS) == []
    assert page.evaluate(END) == []
    assert page.evaluate(CENTRED) == []


def _phone_pages(page, server, extra):
    return {
        "find": "#/find",
        "find-hit": "#/find?q=Etap%20trzy%20opornik%201",
        "find-empty": "#/find?q=zzzznothing",
        "boxes": "#/boxes",
        "box-bare": f"#/box/{extra['bare']}",
        "box-trays": f"#/box/{server['box']}",
        "box-grid": f"#/box/{extra['grid']}",
    }


PHONE_KEYS = ["find", "find-hit", "find-empty", "boxes", "box-bare", "box-trays", "box-grid"]


@pytest.mark.parametrize("key", PHONE_KEYS)
def test_3b_lists_phone_390_pages(lphone, server, extra, key):
    _go(lphone, _phone_pages(lphone, server, extra)[key])
    _phone_rules(lphone)


@pytest.mark.parametrize("key", PHONE_KEYS)
def test_3b_lists_phone_360_pages(lphone360, server, extra, key):
    _go(lphone360, _phone_pages(lphone360, server, extra)[key])
    _phone_rules(lphone360)


def _sort_states(page, server, state):
    _go(page, "#/sort")
    if state != "nobox":
        page.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
    page.wait_for_selector("#view .sortrow")
    page.wait_for_timeout(300)
    if state == "ticked":
        page.locator("#view .sortrow input[data-act=sort-sel]").first.tap()
        page.wait_for_selector("#view [data-act=sort-put-sel]")
    if state == "all":
        page.locator("#view .selall input").tap()
        page.wait_for_selector("#view [data-act=sort-put-sel]")
    if state == "inbox":
        page.locator("#view .inbox-head .sectog").tap()
        page.wait_for_selector("#view .inbox-head .sectog[aria-expanded=true]")


@pytest.mark.parametrize("state", ["nobox", "box", "ticked", "all", "inbox"])
def test_3b_lists_phone_390_sort_mode(lphone, server, state):
    _sort_states(lphone, server, state)
    _phone_rules(lphone)
    # the row's buttons are left-aligned: none stands at the right edge, where the chat button is
    assert lphone.evaluate(
        """() => [...document.querySelectorAll('#view .sortbtns')].filter((e) => {
          const last = e.lastElementChild; if (!last) return false;
          return last.getBoundingClientRect().right > innerWidth - 56; }).length"""
    ) == 0


@pytest.mark.parametrize("state", ["nobox", "box", "ticked", "all", "inbox"])
def test_3b_lists_phone_360_sort_mode(lphone360, server, state):
    _sort_states(lphone360, server, state)
    _phone_rules(lphone360)


def test_3b_lists_phone_sort_bulk_bar_is_pinned_at_the_top_and_the_last_row_clears_the_chat_button(lphone, server):
    _sort_states(lphone, server, "ticked")
    sticky = lphone.evaluate("getComputedStyle(document.querySelector('#view .sortbar.bulk')).position")
    assert sticky == "sticky"
    lphone.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    lphone.wait_for_timeout(200)
    # the bulk bar is still in view after scrolling to the end, and the primary in it is reachable
    box = lphone.locator("#view .sortbar.bulk [data-act=sort-put-sel]").bounding_box()
    assert box and box["y"] >= 0 and box["y"] + box["height"] <= 844
    # the last row's buttons are above the chat button
    last = lphone.evaluate(
        """() => { const rows = [...document.querySelectorAll('#view .sortrow')]; const r = rows[rows.length - 1].getBoundingClientRect();
          const f = document.querySelector('.chat-fab').getBoundingClientRect(); return {rowBottom: r.bottom, fabTop: f.top}; }"""
    )
    assert last["rowBottom"] <= last["fabTop"] + 0.5


def test_3b_lists_phone_text_is_not_clipped_in_english_either(browser, server, extra):
    context, page = _fixture_page(
        browser, server, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    page.evaluate("() => localStorage.setItem('hub-lang', 'en')")
    page.reload()
    for hash_ in ("#/boxes", f"#/box/{extra['bare']}", "#/find?q=Etap%20trzy%20opornik%201"):
        _go(page, hash_)
        assert page.evaluate(CLIP_LISTS) == [], hash_
    _go(page, "#/sort")
    page.evaluate("(id) => { hub.state.q = ''; hub.state.sortBox = id; hub.render(); }", server["box"])
    page.wait_for_selector("#view .sortrow")
    assert page.evaluate(CLIP_LISTS) == []
    context.close()


def test_3b_lists_english_labels_of_the_new_controls(browser, server, extra):
    context, page = _fixture_page(browser, server, viewport={"width": 1440, "height": 900})
    page.evaluate("() => localStorage.setItem('hub-lang', 'en')")
    page.reload()
    _go(page, f"#/box/{extra['bare']}")
    assert page.locator("#view .boxacts .btn.pri").inner_text().strip() == "Put a part in…"
    page.locator("#view .boxacts [data-act=menu-open]").click()
    page.wait_for_selector("#menu .menu")
    assert [x.strip() for x in page.locator("#menu .menu-item").all_inner_texts()] == [
        "Label…", "Change layout…", "Move box…", "Full box", "Project box…", "Add box", "Sort mode",
    ]
    context.close()


# --- the last tests of the module: they write -------------------------------------------------


def test_3b_lists_sort_put_selected_sends_the_old_request(ldesk, server):
    _sort(ldesk, server)
    first = ldesk.locator("#view .sortrow input[data-act=sort-sel]").first
    first.click()
    with ldesk.expect_request(lambda r: r.method == "POST" and r.url.endswith("/api/hub/sort/put")) as sent:
        ldesk.locator("#view [data-act=sort-put-sel]").click()
    body = json.loads(sent.value.post_data)
    assert body["box"] == server["box"] and len(body["parts"]) == 1
