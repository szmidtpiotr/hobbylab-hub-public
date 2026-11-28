"""Stage 7, P7.3 "Pakiet 2 — ciągłość": the shared motion mechanism applied to five places
(docs/ruch-hub2.md, section "Pakiet 2 — co się rusza").

1. a list thumbnail grows into the card's photo (a shared element over the route change),
2. a filter / tab / section / order change in Search fades the list (never typing),
3. a folding group opens and closes with what is below it sliding,
4. a moved part slides to its place (box page, sort mode, Undo),
5. Recovery: the next piece slides in (a quick second click does not wait for it).

As in package 1 the tests check END STATES and that nothing is left over (classes, inline styles,
ghosts, view-transition names, running animations). Motion is asked for with `hub_motion=True`;
without it (the default of every hub2 test context) the same action creates no animation object.
"""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent import recovery as rec
from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import (  # noqa: F401
    _api, _multipart, browser, server,
)
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _fixture_page, _go, extra  # noqa: F401
from tests.test_hub2_stage4_cards import made  # noqa: F401
from tests.test_hub2_stage7_pkg1 import CLEAN, LEFT, WATCH

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"
DESK = {"viewport": {"width": 1440, "height": 900}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}


def _make(browser, server, kind, motion):  # noqa: F811
    context, page = _fixture_page(browser, server, hub_motion=motion, **(DESK if kind == "desk" else PHONE))
    page.kind = kind
    return context, page


@pytest.fixture(params=["desk", "phone"])
def mpage(request, browser, server):  # noqa: F811
    """A page WITH motion."""
    context, page = _make(browser, server, request.param, True)
    page.kind = request.param
    yield page
    context.close()


@pytest.fixture(params=["desk", "phone"])
def ppage(request, browser, server):  # noqa: F811
    """A page WITHOUT motion (the default of the hub2 tests)."""
    context, page = _make(browser, server, request.param, False)
    page.kind = request.param
    yield page
    context.close()


@pytest.fixture
def mdesk(browser, server):  # noqa: F811
    context, page = _make(browser, server, "desk", True)
    page.kind = "desk"
    yield page
    context.close()


# --- helpers ------------------------------------------------------------------------------


def _big_jpeg() -> bytes:
    """A photo much bigger than the list thumbnail, so thumbnail and full photo are different files."""
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.effect_noise((1200, 900), 60).convert("RGB").save(out, "JPEG")
    return out.getvalue()


def _post_photo(base, part):
    import json
    import urllib.request

    body, kind = _multipart({}, "big.jpg", _big_jpeg())
    request = urllib.request.Request(  # noqa: S310
        f"{base}/api/warsztat/parts/{part}/photos", data=body, method="POST", headers={"content-type": kind}
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)


@pytest.fixture(scope="module")
def shot(server):  # noqa: F811
    """Two stocked parts with a photo and one without (server["parts"][2])."""
    _post_photo(server["base"], server["parts"][0])
    _post_photo(server["base"], server["parts"][1])
    return {"with": server["parts"][0], "also": server["parts"][1], "without": server["parts"][2]}


def _clean(page, ms=700):
    page.wait_for_timeout(ms)
    assert page.evaluate(LEFT) == CLEAN


def _named(page):
    """Every element with an inline view-transition-name (there must be none outside a transition)."""
    return page.evaluate("() => [...document.querySelectorAll('*')].filter((e) => e.style.viewTransitionName).length")


RECT = (
    "(sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect();"
    " return [Math.round(r.left), Math.round(r.top + scrollY), Math.round(r.width), Math.round(r.height)]; }"
)


def _find_row(page, part, name):
    _go(page, f"#/find?q={name.replace(' ', '%20')}")
    page.wait_for_selector(f"#view .prow[data-v='{part}']")
    page.evaluate("() => window.scrollTo(0, 0)")
    page.wait_for_timeout(100)


def _open_from_row(page, part):
    """A plain click on the part's name in the list row (a mouse; on a phone: the pop-up's "Open card")."""
    row = page.locator(f"#view .prow[data-v='{part}']")
    if page.kind == "phone":
        row.locator(".nm").click()  # a touch: the whole row opens the pop-up
        page.wait_for_selector("#sheet .peek-open")
        page.locator("#sheet .peek-open").click()
    else:
        row.locator("a.nm").click()
    page.wait_for_function(f"location.hash === '#/part/{part}'")


def _card_loaded(page, part):
    page.wait_for_function(
        f"() => hub.state.card && hub.state.card.id === {part} && document.querySelector('#view .pbig img')"
        " && !document.querySelector('#view .pbig.wait') && document.querySelector('#view .pbig img').complete",
        timeout=8000,
    )


PHOTO_NAME = "Etap trzy opornik 0"


def _final_photo(page, part, name=PHOTO_NAME):
    _find_row(page, part, name)
    _open_from_row(page, part)
    _card_loaded(page, part)
    page.wait_for_timeout(700)
    return page.evaluate(RECT, "#view .pbig"), page.evaluate("() => document.querySelector('#view .pbig img').getAttribute('src')")


# --- 1. list thumbnail -> card photo ----------------------------------------------------------


def test_the_card_shows_the_row_thumbnail_in_its_first_frame_and_the_photo_box_does_not_move(ppage, server, shot):  # noqa: F811
    page = ppage
    part = shot["with"]
    _find_row(page, part, PHOTO_NAME)
    thumb = page.evaluate("(id) => hub.state.byId.get(id).thumb", part)
    assert thumb
    held = []
    page.route(f"**/api/warsztat/parts/{part}", lambda route: held.append(route))
    page.evaluate("(id) => { location.hash = `#/part/${id}`; }", part)
    page.wait_for_selector("#view .pbig img")
    assert held, "the card's own data is still on its way"
    first_src = page.evaluate("() => document.querySelector('#view .pbig img').getAttribute('src')")
    assert first_src.replace("&amp;", "&") == re.sub(r"w=\d+", "w=160", thumb)  # the very address the row loaded
    assert page.evaluate("() => document.querySelector('#view .pbig').classList.contains('wait')")
    first = page.evaluate(RECT, "#view .pbig")
    assert first and first[2] > 150 and first[3] > 100  # a real box, not a 64 px thumbnail
    for route in held:
        route.continue_()
    page.unroute(f"**/api/warsztat/parts/{part}")
    _card_loaded(page, part)
    page.wait_for_timeout(300)
    last = page.evaluate(RECT, "#view .pbig")
    # the full photo has replaced it in the same box: the first frame reserves the strip, the name row,
    # the toolbar and the category row of the real card, so nothing moved
    assert last == first, (first, last)
    full = page.evaluate("() => document.querySelector('#view .pbig img').getAttribute('src')")
    assert full != first_src and "w=160" not in full  # the final photo is the full one
    # and the thumbnail stays visible behind it until it has loaded: no blank flash
    assert page.evaluate("() => getComputedStyle(document.querySelector('#view .pbig img')).backgroundImage") != "none"


def test_a_part_without_a_photo_keeps_the_old_first_frame(ppage, server, shot):  # noqa: F811
    page = ppage
    part = shot["without"]
    _find_row(page, part, "Etap trzy opornik 2")
    held = []
    page.route(f"**/api/warsztat/parts/{part}", lambda route: held.append(route))
    page.evaluate("(id) => { location.hash = `#/part/${id}`; }", part)
    page.wait_for_selector("#view .skel")
    assert page.locator("#view .pbig").count() == 0
    for route in held:
        route.continue_()
    page.unroute(f"**/api/warsztat/parts/{part}")
    page.wait_for_selector("#view .pbig.none")


def test_the_thumbnail_grows_into_the_card_photo_and_leaves_nothing(mdesk, server, shot):  # noqa: F811
    page = mdesk
    part = shot["with"]
    _find_row(page, part, PHOTO_NAME)
    page.evaluate(WATCH)
    # note which elements carry the shared name while the transition runs
    page.evaluate(
        """() => {
          window.__named = [];
          const start = document.startViewTransition.bind(document);
          document.startViewTransition = (update) => {
            const src = [...document.querySelectorAll('*')].filter((e) => e.style.viewTransitionName === 'hub-shared');
            window.__named.push(['before', src.map((e) => e.className || e.tagName)]);
            return start(() => {
              const r = update();
              window.__named.push(['after', [...document.querySelectorAll('*')].filter((e) => e.style.viewTransitionName === 'hub-shared').map((e) => e.tagName)]);
              return r;
            });
          };
        }"""
    )
    _open_from_row(page, part)
    page.wait_for_function("window.__named.length >= 2", timeout=3000)
    named = page.evaluate("window.__named")
    assert named[0][0] == "before" and len(named[0][1]) == 1  # the thumbnail (row) or the pop-up photo
    assert named[1] == ["after", ["IMG"]]  # the card's photo box landed in the same redraw
    page.wait_for_function("__log.seenPseudo.some((p) => p.includes('hub-shared'))", timeout=3000)
    # one group for the shared element, 260 ms (--dur-slow)
    assert "::view-transition-group(hub-shared)|260" in page.evaluate("__log.seenPseudo")
    _card_loaded(page, part)
    _clean(page, 700)
    assert _named(page) == 0
    # the same end state as a plain run
    got = page.evaluate(RECT, "#view .pbig")
    context, plain = _make(page.context.browser, server, page.kind, False)
    try:
        want, _src = _final_photo(plain, part)
    finally:
        context.close()
    assert got == want, (got, want)


def test_on_a_phone_the_thumbnail_does_not_grow_into_the_card_photo(browser, server, shot):  # noqa: F811
    """Measured at 4x CPU throttle: the shared-element transition delayed the card by ~300 ms on a
    phone, so a phone (<= 700 px) gets the plain redraw even with motion on (docs/ruch-hub2.md)."""
    context, page = _make(browser, server, "phone", True)
    try:
        part = shot["with"]
        _find_row(page, part, PHOTO_NAME)
        page.evaluate(WATCH)
        _open_from_row(page, part)
        _card_loaded(page, part)
        page.wait_for_timeout(500)
        # no View Transition at all on a phone (route change = plain update + a fade of #view)
        assert page.evaluate("__log.seenPseudo") == []
        assert _named(page) == 0
    finally:
        context.close()


def test_the_thumbnail_to_card_without_motion_creates_no_animation(ppage, server, shot):  # noqa: F811
    page = ppage
    part = shot["with"]
    _find_row(page, part, PHOTO_NAME)
    page.evaluate(WATCH)
    _open_from_row(page, part)
    _card_loaded(page, part)
    page.wait_for_timeout(400)
    assert page.evaluate("__log.animate") == 0 and page.evaluate("__log.seenPseudo") == []
    assert _named(page) == 0


def test_a_part_without_a_photo_crossfades_only(mpage, server, shot):  # noqa: F811
    page = mpage
    part = shot["without"]
    _find_row(page, part, "Etap trzy opornik 2")
    page.evaluate(WATCH)
    _open_from_row(page, part)
    page.wait_for_selector("#view .pbig.none", timeout=8000)
    assert not any("hub-shared" in p for p in page.evaluate("__log.seenPseudo"))
    _clean(page, 700)
    assert _named(page) == 0


def test_a_modified_click_on_the_name_asks_for_no_shared_element(mdesk, server, shot):  # noqa: F811
    page = mdesk
    part = shot["with"]
    _find_row(page, part, PHOTO_NAME)
    page.evaluate("() => { window.__r = []; const a = document.querySelector('#view .prow a.nm'); a.addEventListener('click', (e) => e.preventDefault()); }")
    page.locator(f"#view .prow[data-v='{part}'] a.nm").click(modifiers=["Control"])
    assert _named(page) == 0
    page.evaluate("() => hub.state.peek = null")
    assert page.evaluate("async () => { const fx = await import('/hub2/fx.js'); fx.viewTransition(() => {}); return document.querySelectorAll('[style*=hub-shared]').length; }") == 0


# --- 2. filters and tabs in Search --------------------------------------------------------------


def _fade_log(page):
    page.evaluate(
        """() => {
          window.__fades = [];
          const orig = Element.prototype.animate;
          Element.prototype.animate = function (frames, opts) {
            window.__fades.push([this.className, JSON.stringify(opts && opts.duration)]);
            return orig.call(this, frames, opts);
          };
        }"""
    )


def test_a_filter_change_fades_the_list_for_120_ms_and_leaves_nothing(mdesk):
    page = mdesk
    _go(page, "#/find")
    page.wait_for_selector("#view .partlist .prow")
    _fade_log(page)
    page.locator("#view .seg button[data-act=mount][data-v=SMD]").first.click()
    page.wait_for_function("window.__fades.length > 0", timeout=2000)
    fades = page.evaluate("window.__fades")
    assert len(fades) == 1 and "partlist" in fades[0][0] and fades[0][1] == "120"
    _clean(page, 500)
    # the end state is the plain redraw: the list shows exactly the filtered parts
    assert page.evaluate("() => hub.state.mount") == "SMD"
    shown = page.evaluate("() => [...document.querySelectorAll('#view .partlist .prow')].map((r) => r.dataset.v)")
    page.evaluate("() => hub.render()")
    assert page.evaluate("() => [...document.querySelectorAll('#view .partlist .prow')].map((r) => r.dataset.v)") == shown


def test_the_other_changes_of_the_list_fade_too(mdesk):
    page = mdesk
    _go(page, "#/find")
    page.wait_for_selector("#view .partlist .prow")
    _fade_log(page)
    # a tab, a category, the order, a working list, a package, clearing
    page.locator("#view .findtabs button[data-v=cats]").first.click()
    page.wait_for_function("window.__fades.length >= 1")
    page.wait_for_timeout(200)
    page.evaluate("() => { window.__fades.length = 0; }")
    page.evaluate("() => { const s = document.querySelector('select[data-sort]'); s.value = s.options[s.options.length - 1].value; s.dispatchEvent(new Event('change', {bubbles: true})); }")
    page.wait_for_function("window.__fades.length >= 1")
    assert "partlist" in page.evaluate("window.__fades")[0][0]
    page.wait_for_timeout(200)
    page.evaluate("() => { window.__fades.length = 0; }")
    page.evaluate("async () => { hub.actions.list('check'); hub.render(); }")
    page.wait_for_function("window.__fades.length >= 1")
    page.wait_for_timeout(200)
    page.evaluate("() => { window.__fades.length = 0; hub.actions['find-reset'](); hub.render(); }")
    page.wait_for_function("window.__fades.length >= 1")
    _clean(page, 500)


def test_typing_in_the_search_field_never_animates_even_with_motion_on(mdesk):
    page = mdesk
    _go(page, "#/find")
    page.wait_for_selector("#q")
    page.evaluate(WATCH)
    page.locator("#q").click()
    page.keyboard.type("opornik", delay=40)
    page.wait_for_timeout(500)
    assert page.evaluate("document.querySelectorAll('#view .partlist .prow').length") >= 1
    assert page.evaluate("__log.animate") == 0 and page.evaluate("__log.seenPseudo") == []
    assert page.evaluate("document.activeElement.id") == "q"


def test_a_filter_change_without_motion_creates_no_animation(browser, server):  # noqa: F811
    context, page = _make(browser, server, "desk", False)
    try:
        _go(page, "#/find")
        page.wait_for_selector("#view .partlist .prow")
        page.evaluate(WATCH)
        page.locator("#view .seg button[data-act=mount][data-v=THT]").first.click()
        page.wait_for_timeout(400)
        assert page.evaluate("__log.animate") == 0
    finally:
        context.close()


def test_find_actions_ask_for_the_fade_and_the_typing_path_does_not():
    src = (HUB2 / "find.js").read_text(encoding="utf-8")
    assert "export function fadeList" in src and "animateNext('fade', {target: '#view .partlist, #view .boxtree'})" in src
    assert src.count("fadeList();") >= 8
    hub = (HUB2 / "hub.js").read_text(encoding="utf-8")
    # no motion request near the search field's input handler
    typing = hub.split("event.target.id === 'q'")[1][:600] if "event.target.id === 'q'" in hub else ""
    assert "animateNext" not in typing and "fadeList" not in typing


# --- 3. folding groups -------------------------------------------------------------------------


def _shelf(page):
    _go(page, "#/boxes")
    page.wait_for_selector("#view .shelf .bsec")


def _tops(page, sel):
    return page.evaluate(
        "(s) => [...document.querySelectorAll(s)].map((e) => Math.round(e.getBoundingClientRect().top + scrollY))", sel
    )


def test_a_shelf_section_folds_and_unfolds_and_the_groups_below_make_room(mpage):
    page = mpage
    _shelf(page)
    if page.locator("#view .bsec[data-fx^=grp-bsec-]").count() < 2:
        pytest.skip("the fixture has a single letter section")
    first = page.locator("#view .bsec[data-fx^=grp-bsec-] .sectog").first
    page.evaluate(WATCH)
    before = _tops(page, "#view [data-fx^=grp-]")
    first.click()
    page.wait_for_function("__log.animate >= 1", timeout=2000)
    key = page.evaluate("() => document.querySelector('#view .bsec[data-fx^=grp-bsec-]').dataset.fx")
    assert key.startswith("grp-bsec-")
    _clean(page, 600)
    folded = _tops(page, "#view [data-fx^=grp-]")
    assert folded[1] < before[1]  # what is below moved up
    # the end state equals a plain redraw
    page.evaluate("() => hub.render()")
    assert _tops(page, "#view [data-fx^=grp-]") == folded
    # open again: the tiles fade in, the group below goes back
    page.evaluate("() => { window.__log.animate = 0; }")
    page.locator("#view .bsec[data-fx^=grp-bsec-] .sectog").first.click()
    page.wait_for_function("__log.animate >= 1", timeout=2000)
    _clean(page, 600)
    assert _tops(page, "#view [data-fx^=grp-]") == before


def test_fold_all_slides_the_sections_and_ends_as_a_plain_redraw(mdesk):
    page = mdesk
    _shelf(page)
    page.evaluate(WATCH)
    page.locator("#view [data-act=box-fold-all]").click()
    _clean(page, 600)
    folded = _tops(page, "#view [data-fx^=grp-]")
    page.evaluate("() => hub.render()")
    assert _tops(page, "#view [data-fx^=grp-]") == folded
    page.locator("#view [data-act=box-fold-all]").click()
    _clean(page, 600)


def test_a_big_shelf_stays_within_the_cap(mdesk):
    """100 tiles in one open section: the mechanism looks at the keyed groups, never at the tiles."""
    page = mdesk
    _shelf(page)
    page.evaluate(
        """() => {
          const grid = document.querySelector('#view .btiles');
          for (let i = 0; i < 100; i += 1) grid.insertAdjacentHTML('beforeend', '<a class="btile" href="#/boxes"><span class="btile-img"></span><span class="btile-info">x</span></a>');
          window.__n = 0; const o = Element.prototype.animate; Element.prototype.animate = function (...a) { window.__n += 1; return o.apply(this, a); };
        }"""
    )
    page.locator("#view .bsec[data-fx^=grp-bsec-] .sectog").first.click()
    page.wait_for_timeout(300)
    assert page.evaluate("window.__n") <= 45
    _clean(page, 500)


def test_folding_without_motion_creates_no_animation(ppage):
    page = ppage
    _shelf(page)
    page.evaluate(WATCH)
    page.locator("#view [data-act=box-fold-all]").click()
    page.wait_for_timeout(400)
    assert page.evaluate("__log.animate") == 0


def test_the_card_sections_fold_with_a_key(mdesk, server, shot):  # noqa: F811
    page = mdesk
    _go(page, f"#/part/{shot['with']}")
    page.wait_for_selector("#view .sbox")
    keys = page.evaluate("() => [...document.querySelectorAll('#view .sbox')].map((e) => e.dataset.fx)")
    assert keys and all(k.startswith("grp-side-") for k in keys)
    page.evaluate(WATCH)
    page.locator("#view .sbox .sectog").first.click()
    page.wait_for_timeout(100)
    _clean(page, 500)
    page.locator("#view .sbox .sectog").first.click()  # put it back
    page.wait_for_timeout(500)


# --- 4. moving a part ---------------------------------------------------------------------------


def _row_tops(page):
    return page.evaluate(
        "() => Object.fromEntries([...document.querySelectorAll('#view .partlist .prow[data-v]')].map((e) => [e.dataset.v, Math.round(e.getBoundingClientRect().top + scrollY)]))"
    )


def _put(server, part, cell):  # noqa: F811
    """Move the part (one place) into `cell` the way the page does: from where it lies now."""
    locs = next(p for p in _api(server, "/api/warsztat/snapshot")["parts"] if p["id"] == part)["locs"]
    body = {"box": cell}
    if len(locs) == 1 and locs[0]["box"] != cell:
        body["from"] = locs[0]["box"]
    return _call(server, "POST", f"/api/warsztat/parts/{part}/box", body)


def _at(page, part, cell):
    """The page has been told about a change made behind its back: a hash-only `_go` does not reload
    the app, so reload, then wait until the refreshed snapshot has the part in `cell`."""
    page.reload()
    page.wait_for_function(f"window.hub && hub.state.byId && hub.state.byId.get({part})?.locs.some((l) => l.box === {cell})", timeout=8000)


def test_a_part_put_into_the_box_page_list_fades_in_and_ends_as_a_plain_redraw(mdesk, server, extra):  # noqa: F811
    page = mdesk
    _go(page, f"#/box/{extra['bare']}")
    page.wait_for_selector("#view [data-act=box-find-open]")
    page.evaluate(WATCH)
    page.locator("#view [data-act=box-find-open]").click()
    page.fill("#ch-part-q", "Truncation test part 0")
    page.wait_for_selector("#sheet [data-act=ch-part-pick]")
    page.locator("#sheet [data-act=ch-part-pick]").first.click()
    page.wait_for_selector("#view .dragrow", timeout=5000)
    assert page.evaluate("__log.animate") >= 1  # the new row faded in
    _clean(page, 600)
    tops = _row_tops(page)
    page.evaluate("() => hub.render()")
    assert _row_tops(page) == tops


def test_sort_mode_put_still_fades_the_row_out(mdesk, server):  # noqa: F811
    page = mdesk
    _go(page, "#/sort")
    page.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
    page.wait_for_selector("#view .sortrow")
    page.wait_for_timeout(300)
    page.evaluate(WATCH)
    page.locator("#view .sortrow [data-act=sort-put]").first.click()
    page.wait_for_function("__log.ghostsMax >= 1", timeout=5000)
    page.wait_for_function("document.querySelectorAll('.fx-ghost').length === 0", timeout=3000)
    _clean(page, 500)


def test_a_dragged_part_slides_to_its_place_and_the_map_cells_do_not_move(mdesk, server, made):  # noqa: F811
    page = mdesk
    shelf, cells = made["shelf"], made["cells"]
    part = server["parts"][2]
    # put a part in compartment 1 of the creator box (the server fixture), then drag it to compartment 2
    _put(server, part, cells[0])
    _go(page, f"#/box/{shelf}")
    _at(page, part, cells[0])
    page.wait_for_selector(f"#view .dragrow[data-part='{part}']")
    cell_before = page.evaluate("() => [...document.querySelectorAll('#view .bcell')].map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width)]; })")
    page.evaluate(WATCH)
    page.evaluate(
        """async ([part, to]) => {
          const row = document.querySelector(`#view .dragrow[data-part='${part}']`);
          const cell = document.querySelector(`#view [data-drop='${to}']`);
          const dt = new DataTransfer();
          row.dispatchEvent(new DragEvent('dragstart', {bubbles: true, dataTransfer: dt}));
          cell.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));
          cell.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
        }""",
        [part, cells[1]],
    )
    page.wait_for_function(f"hub.state.byId.get({part}).locs.some((l) => l.box === {cells[1]})", timeout=5000)
    _clean(page, 600)
    after_cells = page.evaluate("() => [...document.querySelectorAll('#view .bcell')].map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width)]; })")
    assert after_cells == cell_before  # the compartment map did not jiggle
    tops = _row_tops(page)
    page.evaluate("() => hub.render()")
    assert _row_tops(page) == tops


def test_on_a_phone_a_sort_mode_put_creates_no_animation(browser, server):  # noqa: F811
    """Measured at 4x CPU throttle: the FLIP of a long sort list cost ~350 ms on a phone and ate
    a quick second tap, so a phone (<= 700 px) gets the plain redraw even with motion on."""
    context, page = _make(browser, server, "phone", True)
    try:
        _go(page, "#/sort")
        page.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
        page.wait_for_selector("#view .sortrow[data-fx]")
        page.wait_for_timeout(300)
        n = page.locator("#view .sortrow[data-fx]").count()
        page.evaluate(WATCH)
        page.evaluate(
            "() => { window.__what = []; const o = Element.prototype.animate; Element.prototype.animate = function (f, ...r) {"
            " window.__what.push(this.className + '|' + JSON.stringify(f)); return o.call(this, f, ...r); }; }"
        )
        page.locator("#view .sortrow [data-act=sort-put]").first.tap()
        page.wait_for_function(f"document.querySelectorAll('#view .sortrow[data-fx]').length < {n}", timeout=5000)
        page.wait_for_timeout(400)
        # nothing moves and no ghost is made (the toast may enter by its own animation)
        what = page.evaluate("__what")
        assert not any("sortrow" in w or "translate" in w for w in what), what
        assert page.evaluate("__log.ghostsMax") == 0
    finally:
        context.close()


def test_a_part_taken_out_of_its_box_leaves_the_box_list_by_a_ghost(mdesk, server, made):  # noqa: F811
    page = mdesk
    part = server["parts"][1]
    cell = made["cells"][2]
    _put(server, part, cell)
    _go(page, f"#/box/{made['shelf']}")
    _at(page, part, cell)
    page.wait_for_selector(f"#view .dragrow[data-part='{part}']")
    page.evaluate(WATCH)
    # the part's pop-up over the box page, then its "take out of the box"
    page.evaluate("async (id) => { await hub.actions['part-peek'](String(id)); }", part)
    page.wait_for_function(f"hub.state.card && hub.state.card.id === {part}", timeout=5000)
    page.evaluate("async (box) => { await hub.actions.unbox(String(box)); hub.render(); }", cell)
    page.wait_for_selector(f"#view .dragrow[data-part='{part}']", state="detached", timeout=5000)
    assert page.evaluate("__log.ghostsMax") >= 1  # it left by a ghost where it stood
    page.wait_for_function("document.querySelectorAll('.fx-ghost').length === 0", timeout=3000)
    _clean(page, 500)


def test_undo_brings_the_row_back_with_motion_and_clean(mdesk, server, made):  # noqa: F811
    page = mdesk
    part = server["parts"][0]
    _put(server, part, made["cells"][0])
    _go(page, f"#/box/{made['shelf']}")
    _at(page, part, made["cells"][0])
    page.wait_for_selector(f"#view .dragrow[data-part='{part}']")
    out = _call(server, "DELETE", f"/api/warsztat/parts/{part}/box/{made['cells'][0]}")
    page.reload()
    page.wait_for_function(f"window.hub && hub.state.byId && hub.state.byId.get({part}) && !hub.state.byId.get({part}).locs.some((l) => l.box === {made['cells'][0]})", timeout=8000)
    page.wait_for_selector(f"#view .dragrow[data-part='{part}']", state="detached")
    page.evaluate(WATCH)
    page.evaluate("async (b) => { await hub.actions['undo-batch'](b); }", out["batch"])
    page.wait_for_selector(f"#view .dragrow[data-part='{part}']", timeout=5000)
    assert page.evaluate("__log.animate") >= 1
    _clean(page, 600)


def test_moves_without_motion_create_no_animation(browser, server, made):  # noqa: F811
    context, page = _make(browser, server, "desk", False)
    try:
        part = server["parts"][2]
        _put(server, part, made["cells"][0])
        _go(page, f"#/box/{made['shelf']}")
        _at(page, part, made["cells"][0])
        page.wait_for_selector(f"#view .dragrow[data-part='{part}']")
        page.evaluate(WATCH)
        page.evaluate(
            """async ([part, to]) => {
              const row = document.querySelector(`#view .dragrow[data-part='${part}']`);
              const cell = document.querySelector(`#view [data-drop='${to}']`);
              const dt = new DataTransfer();
              row.dispatchEvent(new DragEvent('dragstart', {bubbles: true, dataTransfer: dt}));
              cell.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
            }""",
            [part, made["cells"][1]],
        )
        page.wait_for_function(f"hub.state.byId.get({part}).locs.some((l) => l.box === {made['cells'][1]})", timeout=5000)
        page.wait_for_timeout(400)
        assert page.evaluate("__log.animate") == 0 and page.evaluate("__log.ghostsMax") == 0
    finally:
        context.close()


def test_the_move_actions_ask_for_motion_and_keep_the_flash():
    src = (HUB2 / "boxes.js").read_text(encoding="utf-8")
    assert src.count("animateNext('move'") >= 6
    assert "flashAfterRender('inbox')" in src and "flashAfterRender(`p${part}`)" in src
    card = (HUB2 / "card.js").read_text(encoding="utf-8")
    assert card.count("moveMotion()") == 2


# --- 5. Recovery: the next piece ------------------------------------------------------------------

REC = {"n": 0}


def _recovery_pieces(server, n):  # noqa: F811
    """`n` pieces in temporary Recovery slots (unique slot names for this module)."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = (await store.list_categories())[0].id
        ids = []
        for _ in range(n):
            REC["n"] += 1
            temp = await rec.ensure_slot(store, f"P1-{40 + REC['n']}")
            piece = await store.create_part(f"Ruch odzysk {REC['n']}", category)
            await store.add_stock(piece.id, amount=2, accuracy=Accuracy.EXACT, location_id=temp.id)
            ids.append(piece.id)
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, make()).result()


@pytest.fixture(scope="module")
def pieces(server):  # noqa: F811
    return _recovery_pieces(server, 3)


def _open_recovery(page):
    _go(page, "#/recovery")
    page.wait_for_selector("#view article.current")
    page.wait_for_selector("#view article.current .chplace-card", timeout=8000)
    page.wait_for_timeout(300)


CURRENT = "() => { const c = document.querySelector('#view article.current .chplace-card'); return c ? Number(c.dataset.key.split(':')[1]) : null; }"


def _current(page):
    return page.evaluate(CURRENT)


def test_next_slides_the_card_in_without_a_tint_and_leaves_nothing(mdesk, pieces):  # noqa: F811
    page = mdesk
    _open_recovery(page)
    first = _current(page)
    page.evaluate(WATCH)
    page.evaluate(
        "() => { window.__tint = 0; new MutationObserver(() => { if (document.querySelector('#view article.current.flash')) window.__tint += 1; })"
        ".observe(document.body, {subtree: true, attributes: true, attributeFilter: ['class']}); }"
    )
    page.locator("#view [data-act=rec-skip]").first.click()
    page.wait_for_function(f"() => ({CURRENT})() !== {first}", timeout=5000)
    page.wait_for_function("__log.animate >= 1", timeout=2000)
    assert page.evaluate("window.__tint") == 0  # the slide says it; no tint on top
    _clean(page, 700)
    # the end state is the plain redraw's
    now = _current(page)
    html = page.evaluate("() => document.querySelector('#view article.current').outerHTML")
    page.evaluate("() => hub.render()")
    assert page.evaluate("() => document.querySelector('#view article.current').outerHTML") == html
    assert _current(page) == now != first


def test_two_quick_next_clicks_both_register_and_end_clean(mdesk, pieces):  # noqa: F811
    page = mdesk
    _open_recovery(page)
    order = page.evaluate("async () => (await (await fetch('/api/recovery/slots')).json()).slots.filter((s) => s.stage === 'place').map((s) => s.lot_id)")
    assert len(order) >= 3
    first = _current(page)
    at = order.index(first)
    want = order[(at + 2) % len(order)]
    btn = page.locator("#view [data-act=rec-skip]").first
    btn.click()
    btn.click()  # no wait between: the slide does not stand in the way of the second click
    page.wait_for_function(f"() => ({CURRENT})() === {want}", timeout=5000)
    _clean(page, 800)
    assert _current(page) == want
    assert page.evaluate("() => document.querySelectorAll('#view article.current').length") == 1


def test_next_without_motion_creates_no_animation(browser, server, pieces):  # noqa: F811
    context, page = _make(browser, server, "desk", False)
    try:
        _open_recovery(page)
        first = _current(page)
        page.evaluate(WATCH)
        page.locator("#view [data-act=rec-skip]").first.click()
        page.wait_for_function(f"() => ({CURRENT})() !== {first}", timeout=5000)
        page.wait_for_timeout(500)
        assert page.evaluate("__log.animate") == 0 and page.evaluate("__log.ghostsMax") == 0
        # without motion the change is still shown by the tint, as before stage 7
        assert page.evaluate("() => document.querySelector('#view article.current') !== null")
    finally:
        context.close()


def test_the_card_and_the_counters_keep_their_keys():
    src = (HUB2 / "recovery.js").read_text(encoding="utf-8")
    assert 'data-k="rec-current"' in src and "animateNext('slide', {key: 'rec-current', dir: 1})" in src


# --- a throw in the motion step still gives the plain redraw ----------------------------------


def test_a_throw_in_the_motion_still_gives_the_plain_redraw(mdesk):
    page = mdesk
    _shelf(page)
    page.evaluate("() => { Element.prototype.animate = function () { throw new Error('no animations today'); }; }")
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.locator("#view [data-act=box-fold-all]").click()
    page.wait_for_timeout(400)
    folded_state = page.evaluate("() => document.querySelectorAll('#view .bsec[data-fx^=grp-bsec-] .btiles').length")
    assert folded_state == 0  # every section is folded: the plain redraw is on screen
    assert any("no animations today" in e for e in errors)
    page.evaluate("() => hub.render()")
    assert page.evaluate("() => document.querySelectorAll('#view .bsec[data-fx^=grp-bsec-] .btiles').length") == 0
    assert page.evaluate(LEFT)["ghosts"] == 0


# --- CSS contract ---------------------------------------------------------------------------------


def test_the_shared_element_css_uses_literal_values_and_only_the_slow_token_time():
    css = (HUB2 / "hub.css").read_text(encoding="utf-8")
    assert "::view-transition-group(hub-shared){animation-duration:260ms" in css
    assert "var(--dur" not in " ".join(re.findall(r"::view-transition[^{]*\{[^}]*\}", css))
    assert ".pbig.wait{cursor:default}" in css
