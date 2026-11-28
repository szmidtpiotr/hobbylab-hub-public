"""Stage 6B: one surface rule for every window (docs/wyglad-hub2.md, section 2.1).

A window with content (#sheet .sheet) has the page tone; what lies in it is a block one
tone lighter, as on a page: the rows of the shared pickers, the unfolded box, every form.
The owner's complaint ("the whole card is white, no contrast between blocks") is pinned
in both themes, set explicitly, and the row text keeps 4.5:1 on its block.
"""
import re
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import _page, browser, server  # noqa: F401  (fixtures are used by name)
from tests.test_hub2_stage3b_lists import _call

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"
THEMES = ["light", "dark"]

# computed colours of the window, the first row block in it and that row's text
TONES = """(sel) => {
  const win = document.querySelector('#sheet .sheet');
  const block = document.querySelector(sel);
  if (!win || !block) return null;
  const text = block.querySelector('.grow, b, .fld > span') || block;
  return {win: getComputedStyle(win).backgroundColor, block: getComputedStyle(block).backgroundColor,
          ink: getComputedStyle(text).color};
}"""


def _rgb(css):
    nums = [float(x) for x in re.findall(r"[\d.]+", css)]
    assert len(nums) == 3 or nums[3] == 1, f"expected an opaque colour, got {css}"
    return nums[:3]


def _lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(a, b):
    la, lb = sorted((_lum(_rgb(a)), _lum(_rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.fixture(scope="module")
def grid_box(server):  # noqa: F811
    """A box with four compartments (made through the API, not by the page under test)."""
    return _call(server, "POST", "/api/hub/boxes/layout", {
        "rows": 2, "cols": 2, "cells": [{"r": r, "c": c, "h": 1, "w": 1} for r in range(2) for c in range(2)],
        "parent": None, "name": "Siatka 6B"})


@pytest.fixture(params=THEMES)
def themed(request, browser, server, grid_box):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    context.add_init_script(
        f"localStorage.setItem('hub-theme', '{request.param}'); localStorage.setItem('hub-lang', 'pl');"
    )
    page.theme = request.param
    yield page
    assert page.writes == [], "looking at windows must not write"
    context.close()


def _go(page, hash_):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")
    page.wait_for_timeout(250)
    want = "light" if page.theme == "light" else "dark"
    assert page.evaluate("document.body.classList.contains('light')") == (want == "light")


def _open_card(page):
    _go(page, "#/find")
    _go(page, f"#/part/{page.evaluate('hub.state.snap.parts[0].id')}")
    page.wait_for_selector("#view [data-act=fields]")


def _block_ok(page, sel):
    page.wait_for_selector(sel)
    got = page.evaluate(TONES, sel)
    assert got, sel
    assert got["win"] != got["block"], f"{page.theme}: {sel} has the window's tone {got['win']}"
    assert _ratio(got["win"], got["block"]) > 1.08, f"{page.theme}: {sel} hardly differs from the window"
    assert _ratio(got["ink"], got["block"]) >= 4.5, f"{page.theme}: text on {sel} under 4.5:1"
    return got


def _open_place(page):
    _open_card(page)
    put = page.locator("#view .lotbtns [data-act=put-box]")
    if put.count():
        put.first.click()
    else:
        page.locator("#view [data-act=menu-open][data-v^='place']").first.click()
        page.locator("#menu [data-act=move-box]").click()
    page.wait_for_selector("#sheet:not([hidden]) #ch-place-list")


def test_stage6b_place_window_rows_are_blocks(themed):
    _open_place(themed)
    got = _block_ok(themed, "#sheet #ch-place-list .pick[data-act=ch-place-box]")
    # the window keeps the page tone, so its blocks look like the page's
    assert got["win"] == themed.evaluate("getComputedStyle(document.body).backgroundColor")
    # the count on the right is muted text and still reads (4.5:1) on the block
    ct = themed.evaluate("""() => { const r = [...document.querySelectorAll('#sheet .pick .ct')].find((e) => e.textContent.trim());
      return r ? [getComputedStyle(r).color, getComputedStyle(r.closest('.pick')).backgroundColor] : null; }""")
    if ct:
        assert _ratio(*ct) >= 4.5


def test_stage6b_unfolded_box_is_a_block(themed):
    _open_place(themed)
    box = themed.evaluate("hub.state.snap.boxes.find((b) => b.name.endsWith('Siatka 6B') && b.layout).id")
    themed.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{box}']").first.click()
    themed.wait_for_selector("#sheet #ch-place-grid")
    tones = themed.evaluate("""() => ({win: getComputedStyle(document.querySelector('#sheet .sheet')).backgroundColor,
      grid: getComputedStyle(document.querySelector('#sheet #ch-place-grid')).backgroundColor,
      on: getComputedStyle(document.querySelector('#sheet .pick.on')).backgroundColor})""")
    assert _ratio(tones["grid"], tones["win"]) > 1.08, "the unfolded box is a block of its own"
    assert tones["on"] not in (tones["win"], tones["grid"]), "the unfolded row is one tone up"


def test_stage6b_category_window_rows_are_blocks(themed):
    _open_card(themed)
    themed.locator("#view [data-act=card-cat-pick]").first.click()
    _block_ok(themed, "#sheet [data-act=ch-cat-pick]")


def test_stage6b_part_finder_rows_are_blocks(themed):
    _go(themed, "#/boxes")
    box = themed.evaluate("hub.state.snap.boxes.find((b) => b.parent == null && !b.recovery).id")
    _go(themed, f"#/box/{box}")
    themed.locator("#view .bdetail [data-act=box-find-open]").first.click()
    themed.wait_for_selector("#ch-part-q")
    name = themed.evaluate("hub.state.snap.parts[0].name")
    themed.fill("#ch-part-q", name[:6])
    themed.wait_for_selector("#sheet .chprow")
    _block_ok(themed, "#sheet .chprow")
    # the action word on the right is text, so it takes the text tone of the accent (4.5:1)
    act = themed.evaluate("""() => { const a = document.querySelector('#sheet .chprow .chact');
      return [getComputedStyle(a).color, getComputedStyle(a.closest('.chprow')).backgroundColor]; }""")
    assert _ratio(*act) >= 4.5


def test_stage6b_edit_form_is_a_block(themed):
    _open_card(themed)
    themed.locator("#view [data-act=fields]").first.click()
    _block_ok(themed, "#sheet form.form[data-form=fields]")
    # fields keep their own edge (3:1) on the block
    edge = themed.evaluate("""() => { const i = document.querySelector('#sheet form.form .inp');
      return [getComputedStyle(i).borderTopColor, getComputedStyle(i.closest('form')).backgroundColor]; }""")
    assert _ratio(*edge) >= 3


def test_stage6b_settings_groups_are_blocks_on_the_page(themed):
    _go(themed, "#/settings")
    page_bg = themed.evaluate("getComputedStyle(document.body).backgroundColor")
    tile = themed.evaluate("getComputedStyle(document.querySelector('#view .settile')).backgroundColor")
    assert tile != page_bg and _ratio(tile, page_bg) > 1.08
    _go(themed, "#/settings/look")
    card = themed.evaluate("getComputedStyle(document.querySelector('#set-look .card')).backgroundColor")
    assert card != page_bg and _ratio(card, page_bg) > 1.08


def test_stage6b_small_floating_layers_stay_pop():
    css = re.sub(r"/\*.*?\*/", "", (HUB2 / "hub.css").read_text(encoding="utf-8"), flags=re.S)
    assert re.search(r"\.menu\{[^}]*background:var\(--pop\)", css)
    assert re.search(r"\.chat-panel\{[^}]*background:var\(--pop\)", css)
    assert re.search(r"#sheet \.sheet\{[^}]*background:var\(--sheet\)", css)
    assert "#sheet .sheet form.form{background:var(--surface)" in css
