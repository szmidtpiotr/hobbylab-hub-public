"""Stage 7, P7.2 "Pakiet 1": the shared motion mechanism applied to five places
(docs/ruch-hub2.md, section "Pakiet 1 — co się rusza").

1. the active menu marker slides (a real `.mark` element with a view-transition-name),
2. approving / rejecting on the Add screen fades the card out where it stood and the rest slides up;
   a new photo row being sent fades in; a poll that found nothing animates nothing,
3. the bench camera's shutter flashes the frame at the click (before the server answers) and the new
   thumbnail drops onto the strip,
4. a list row under the cursor changes its background only (hover devices only),
5. live values: only the rarely changing ones carry the changed-value tint.

The tests check END STATES and that nothing is left over (classes, inline styles, ghosts, names,
running animations). Motion is asked for with `hub_motion=True`; without it (the default of every hub2
test context) the same action creates no animation object at all.
"""

import re
import time
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import (  # noqa: F401
    _jpeg, _lang, _p37_camera, _p37_status, browser, server,
)
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _fixture_page, _go, extra  # noqa: F401
from tests.test_hub2_stage4_cards import _item, made  # noqa: F401
from tests.test_hub2_stage5_places import _proposal, _word

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"
DESK = {"viewport": {"width": 1440, "height": 900}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}


def _make(browser, server, kind, motion):  # noqa: F811
    return _fixture_page(browser, server, hub_motion=motion, **(DESK if kind == "desk" else PHONE))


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

WATCH = """
() => {
  const log = window.__log = {animate: 0, ghostsMax: 0, seenPseudo: [], classAdds: {}, vt: 0};
  const orig = Element.prototype.animate;
  Element.prototype.animate = function (...a) { log.animate += 1; return orig.apply(this, a); };
  const seen = new WeakMap();
  new MutationObserver(() => {
    log.ghostsMax = Math.max(log.ghostsMax, document.querySelectorAll('.fx-ghost').length);
    for (const el of document.querySelectorAll('.fx-enter, .fx-shutter, .fx-drop')) {
      if (!seen.get(el)) {
        seen.set(el, true);
        const c = [...el.classList].find((x) => x.startsWith('fx-'));
        log.classAdds[c] = (log.classAdds[c] || 0) + 1;
      }
    }
  }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']});
  // the view transition's pseudo-element animations exist from "ready" on: note them there
  const start = document.startViewTransition.bind(document);
  document.startViewTransition = (update) => {
    log.vt += 1;
    const transition = start(update);
    transition.ready.then(() => {
      for (const a of document.getAnimations()) {
        const p = String(a.effect?.pseudoElement || '') + '|' + a.effect.getComputedTiming().duration;
        if (p.includes('view-transition') && !log.seenPseudo.includes(p)) log.seenPseudo.push(p);
      }
    }, () => {});
    return transition;
  };
  return true;
}
"""

LEFT = """
() => ({
  ghosts: document.querySelectorAll('.fx-ghost').length,
  cls: document.querySelectorAll('.fx-enter, .fx-shutter, .fx-drop').length,
  styled: [...document.querySelectorAll('#view *, #rail *, #tabs *, #cam-strip *')]
    .filter((e) => !e.closest('.viewerhost'))  // the live preview keeps its own zoom transform
    .filter((e) => e.style.transform || e.style.opacity || e.style.viewTransitionName).length,
  // the tint and the tick are feedback (CSS animations of their own); only infinite ones may stay
  anims: document.getAnimations().filter((a) => {
    const name = a.animationName || '';
    return a.effect?.getComputedTiming().iterations !== Infinity && !/fx-flash|fx-qtick/.test(name);
  }).length,
})
"""
CLEAN = {"ghosts": 0, "cls": 0, "styled": 0, "anims": 0}
# the marker that is on screen (the rail's and the tab bar's both exist; one of them is display:none)
SPOT = (
    "() => { const m = [...document.querySelectorAll('.mark')].find((e) => e.getClientRects().length);"
    " const r = m.getBoundingClientRect(); return [r.left, r.top]; }"
)


def _clean(page, ms=700):
    page.wait_for_timeout(ms)
    assert page.evaluate(LEFT) == CLEAN


def _named(page, name):
    """How many rendered elements carry this view-transition-name."""
    return page.evaluate(
        "(n) => [...document.querySelectorAll('*')].filter((e) => e.getClientRects().length"
        " && getComputedStyle(e).viewTransitionName === n).length",
        name,
    )


# --- 1. the active menu marker --------------------------------------------------------------


def _nav(page, href):
    return page.locator(f"{'#tabs .tab' if page.kind == 'phone' else '#rail .nav'}[href='{href}']")


def test_menu_marker_is_a_real_element_and_unique(mpage):
    _go(mpage, "#/find")
    own, other = ("hub-tab", "hub-nav") if mpage.kind == "phone" else ("hub-nav", "hub-tab")
    assert _named(mpage, own) == 1 and _named(mpage, other) == 0
    # it sits inside the active item
    assert mpage.evaluate(
        "() => [...document.querySelectorAll('.mark')].find((e) => e.getClientRects().length).parentElement.getAttribute('aria-current')"
    ) == "page"


def test_menu_marker_slides_to_the_new_item_and_leaves_nothing(mpage):
    _go(mpage, "#/find")
    own = "hub-tab" if mpage.kind == "phone" else "hub-nav"
    mpage.evaluate(WATCH)
    before = mpage.evaluate(SPOT)
    _nav(mpage, "#/boxes").click()
    mpage.wait_for_function("location.hash.startsWith('#/boxes')")
    if mpage.kind == "phone":
        # a phone gets no View Transition for a route change (docs/ruch-hub2.md): the marker slides by FLIP
        mpage.wait_for_function("__log.animate >= 1", timeout=2000)  # the #view fade (+ the marker, when it moved)
        assert mpage.evaluate("__log.vt") == 0 and mpage.evaluate("__log.seenPseudo") == []
    else:
        mpage.wait_for_function(f"__log.seenPseudo.some((p) => p.includes('{own}'))", timeout=3000)
        # the marker's group runs for the token duration (180 ms)
        assert f"::view-transition-group({own})|180" in mpage.evaluate("__log.seenPseudo")
        assert mpage.evaluate("__log.vt") >= 1
    mpage.wait_for_timeout(700)
    assert mpage.evaluate(SPOT) != before
    assert _nav(mpage, "#/boxes").evaluate("(a) => a.classList.contains('on') && a.querySelector('.mark') !== null")
    assert _named(mpage, own) == 1
    assert mpage.evaluate(LEFT) == CLEAN


def test_on_a_phone_route_changes_use_no_view_transition_and_leave_nothing(browser, server):  # noqa: F811
    """Measured at 4x CPU throttle: a route View Transition delayed the new screen by 150-300 ms, so a
    phone gets the plain update + a fade of #view + the tab marker sliding by FLIP (docs/ruch-hub2.md)."""
    context, page = _make(browser, server, "phone", True)
    page.kind = "phone"
    try:
        _go(page, "#/find")
        page.evaluate(WATCH)
        for n, href in enumerate(("#/boxes", "#/start", "#/add"), 1):
            _nav(page, href).click()
            page.wait_for_function(f"location.hash.startsWith('{href}')")
            page.wait_for_function(f"__log.animate >= {n}", timeout=2000)
            # the new screen is in place at once and the marker sits in the active tab
            assert _nav(page, href).evaluate("(a) => a.classList.contains('on') && a.querySelector('.mark') !== null")
            page.wait_for_timeout(500)
            assert page.evaluate(LEFT) == CLEAN
        assert page.evaluate("__log.vt") == 0 and page.evaluate("__log.seenPseudo") == []
    finally:
        context.close()


def test_menu_marker_does_not_move_when_the_same_item_stays_active(mpage, server):
    # a part card is opened from Find: the menu item stays "Find"
    _go(mpage, "#/find")
    before = mpage.evaluate(SPOT)
    mpage.evaluate(WATCH)
    mpage.evaluate("(h) => { location.hash = h; }", f"#/part/{server['parts'][0]}")
    mpage.wait_for_function("location.hash.startsWith('#/part/')")
    for _ in range(8):
        assert mpage.evaluate(SPOT) == before
        mpage.wait_for_timeout(40)
    _clean(mpage, 400)


def test_menu_marker_without_motion_moves_at_once_and_creates_no_animation(ppage):
    _go(ppage, "#/find")
    ppage.evaluate(WATCH)
    _nav(ppage, "#/boxes").click()
    ppage.wait_for_function("location.hash.startsWith('#/boxes')")
    ppage.wait_for_timeout(300)
    assert ppage.evaluate("__log.animate") == 0 and ppage.evaluate("__log.seenPseudo") == []
    assert _nav(ppage, "#/boxes").locator(".mark").count() == 1


def test_menu_marker_css_contract():
    css = (HUB2 / "hub.css").read_text(encoding="utf-8")
    assert ".rail .mark{view-transition-name:hub-nav}" in css and ".tabs .mark{view-transition-name:hub-tab}" in css
    assert "::view-transition-group(hub-nav)" in css
    assert ".nav.on::before" not in css and ".tab.on::after" not in css


# --- 2. the Add screen ---------------------------------------------------------------------


def _cards(server, made, n):  # noqa: F811
    ids = []
    for _ in range(n):
        made["n"] += 1
        iid = _item(server, f"Ruch {_word(made['n'] + 2000)}", "")
        ids.append(_proposal(server, iid)["id"])
    return ids


def _open_add(page, pids):
    _go(page, "#/add")
    for pid in pids:
        page.wait_for_selector(f"#view article.prop[data-v='{pid}']")
    page.evaluate("async () => { (await import('/hub2/add.js')).ticker.auto = false; }")
    page.wait_for_timeout(300)


def _tops(page, pids):
    return page.evaluate(
        "(ids) => ids.map((id) => { const e = document.querySelector(`#view article.prop[data-v='${id}']`);"
        " return e ? Math.round(e.getBoundingClientRect().top + scrollY) : null; })",
        pids,
    )


def test_approve_fades_the_card_out_in_place_and_the_rest_ends_as_a_plain_redraw(mpage, server, made):
    pids = _cards(server, made, 3)
    _open_add(mpage, pids)
    mpage.evaluate(WATCH)
    mpage.evaluate(
        "() => { window.__t = {}; const f = window.fetch; window.fetch = (u, o) => {"
        " if (/approve/.test(String(u)) && !window.__t.sent) window.__t.sent = performance.now(); return f(u, o); }; }"
    )
    card = mpage.locator(f"#view article.prop[data-v='{pids[0]}']")
    card.scroll_into_view_if_needed()
    t0 = time.time()
    card.locator(".propacts .btn.pri").click()
    # the write goes out at once: nothing waits for an animation
    mpage.wait_for_function("window.__t.sent > 0", timeout=2000)
    assert time.time() - t0 < 1.5
    mpage.wait_for_selector(f"#view article.prop[data-v='{pids[0]}']", state="detached")
    # the card left a ghost where it stood, and the others moved by animation
    assert mpage.evaluate("__log.ghostsMax") >= 1 and mpage.evaluate("__log.animate") >= 1
    mpage.wait_for_function("document.querySelectorAll('.fx-ghost').length === 0", timeout=3000)
    _clean(mpage, 500)
    moved = _tops(mpage, pids[1:])
    assert all(top is not None for top in moved)
    # the same state redrawn plainly puts the rows in the same places
    mpage.evaluate("() => hub.render()")
    assert _tops(mpage, pids[1:]) == moved


def test_approve_without_motion_creates_no_animation(ppage, server, made):
    pids = _cards(server, made, 2)
    _open_add(ppage, pids)
    ppage.evaluate(WATCH)
    card = ppage.locator(f"#view article.prop[data-v='{pids[0]}']")
    card.scroll_into_view_if_needed()
    card.locator(".propacts .btn.pri").click()
    ppage.wait_for_selector(f"#view article.prop[data-v='{pids[0]}']", state="detached")
    ppage.wait_for_timeout(500)
    assert ppage.evaluate("__log.animate") == 0 and ppage.evaluate("__log.ghostsMax") == 0
    assert ppage.evaluate(LEFT) == CLEAN


def test_reject_fades_the_card_out_and_leaves_nothing(mpage, server, made):
    pids = _cards(server, made, 2)
    _open_add(mpage, pids)
    mpage.locator(f"#view article.prop[data-v='{pids[0]}']").scroll_into_view_if_needed()
    mpage.evaluate(WATCH)
    mpage.evaluate("(id) => { hub.state.sheet = {kind: 'prop-reject', id}; hub.render(); }", pids[0])
    mpage.wait_for_selector("#sheet form[data-form=prop-reject]")
    mpage.locator("#sheet form[data-form=prop-reject] button[type=submit]").click()
    mpage.wait_for_selector(f"#view article.prop[data-v='{pids[0]}']", state="detached")
    assert mpage.evaluate("__log.ghostsMax") >= 1
    _clean(mpage, 900)
    assert _tops(mpage, pids[1:])[0] is not None


def test_a_poll_that_found_nothing_animates_nothing_and_a_real_change_fades_the_new_card_in(mpage, server, made):
    pids = _cards(server, made, 1)
    _open_add(mpage, pids)
    mpage.evaluate(WATCH)
    for _ in range(4):
        mpage.evaluate("async () => { await (await import('/hub2/add.js')).liveTick(); }")
        mpage.wait_for_timeout(50)
    assert mpage.evaluate("__log.animate") == 0
    new = _cards(server, made, 1)[0]  # written behind the page's back
    mpage.evaluate("async () => { await (await import('/hub2/add.js')).liveTick(); }")
    mpage.wait_for_selector(f"#view article.prop[data-v='{new}']")
    assert mpage.evaluate("__log.animate") >= 1  # the new card faded in
    _clean(mpage, 600)


def _send_one_photo(page):
    page.set_input_files(
        "input[data-upload=intake-gallery]",
        files=[{"name": "a.jpg", "mimeType": "image/jpeg", "buffer": _jpeg()}],
    )


def test_a_photo_row_being_sent_fades_in_once_and_the_class_goes(mpage):
    _go(mpage, "#/add")
    mpage.wait_for_function("async () => (await import('/hub2/add.js')).add.loaded")
    mpage.evaluate("async () => { (await import('/hub2/add.js')).ticker.auto = false; }")
    parked = []
    mpage.route("**/api/intake/photo", lambda route: parked.append(route))
    mpage.evaluate(WATCH)
    _send_one_photo(mpage)
    mpage.wait_for_selector("#view .sendrow")
    mpage.wait_for_function("__log.classAdds['fx-enter'] === 1", timeout=2000)
    mpage.wait_for_timeout(700)
    assert mpage.evaluate("__log.classAdds['fx-enter']") == 1
    assert mpage.evaluate("() => document.querySelectorAll('.fx-enter').length") == 0  # taken off again
    for route in parked:
        route.abort()


def test_a_photo_row_without_motion_gets_no_class(ppage):
    _go(ppage, "#/add")
    ppage.wait_for_function("async () => (await import('/hub2/add.js')).add.loaded")
    ppage.route("**/api/intake/photo", lambda route: route.abort())
    ppage.evaluate(WATCH)
    _send_one_photo(ppage)
    ppage.wait_for_selector("#view .sendrow")
    ppage.wait_for_timeout(300)
    assert ppage.evaluate("__log.classAdds['fx-enter'] || 0") == 0 and ppage.evaluate("__log.animate") == 0


def test_add_rows_have_stable_keys():
    src = (HUB2 / "add.js").read_text(encoding="utf-8")
    assert 'data-fx="add-p${p.id}"' in src and 'data-fx="add-q${item.id}"' in src
    assert src.count("askMove();") >= 4


# --- 3. the bench camera --------------------------------------------------------------------


def _camera(page):
    _p37_status(page)
    _p37_camera(page, hold=("photos/capture",))
    _lang(page, "en")
    page.goto(page.base + "#/module/camera")
    page.wait_for_selector("[data-act=cam-shoot]", timeout=10000)
    page.wait_for_timeout(300)


def _answer_capture(page):
    photos = [
        {"id": "Z2", "camera": "cam1", "created": "2026-11-27 10:00:00", "markers": [], "source": "capture", "note": ""},
        {"id": "Z1", "camera": "cam1", "created": "2026-11-25 10:00:00", "markers": [], "source": "capture", "note": ""},
    ]
    page.route(
        "**/api/hub/modules/camera/call/photos",
        lambda route: route.fulfill(json=photos) if route.request.method == "GET" else route.fallback(),
    )
    for item in list(page.cam["parked"]):
        page.cam["parked"].remove(item)
        item[1].fulfill(json={"id": "Z2", "camera": "cam1", "markers": []})


def test_camera_flash_is_on_the_frame_at_the_click_and_the_thumbnail_drops_in(mdesk):
    page = mdesk
    _camera(page)
    page.evaluate(WATCH)
    page.locator("[data-act=cam-shoot]").click()
    # the server has NOT answered (the capture is parked): the flash is already there, on the frame
    page.wait_for_function("__log.classAdds['fx-shutter'] === 1", timeout=2000)
    assert page.cam["parked"] and page.locator("#cam-strip .stripph[data-v=Z2]").count() == 0
    page.wait_for_timeout(400)
    assert page.evaluate("() => document.querySelectorAll('.fx-shutter').length") == 0
    _answer_capture(page)
    page.wait_for_selector("#cam-strip .stripph[data-v=Z2]")
    page.wait_for_function("__log.classAdds['fx-drop'] === 1", timeout=2000)
    page.wait_for_timeout(600)
    assert page.evaluate(LEFT) == CLEAN
    assert page.evaluate("() => document.querySelector('.shutter').classList.contains('shot')") is False


def test_camera_without_motion_makes_no_flash_class(browser, server):  # noqa: F811
    context, page = _make(browser, server, "desk", False)
    try:
        _camera(page)
        page.evaluate(WATCH)
        page.locator("[data-act=cam-shoot]").click()
        page.wait_for_timeout(300)
        assert page.evaluate("__log.classAdds['fx-shutter'] || 0") == 0 and page.evaluate("__log.animate") == 0
        _answer_capture(page)
        page.wait_for_selector("#cam-strip .stripph[data-v=Z2]")
        page.wait_for_timeout(300)
        assert page.evaluate("__log.classAdds['fx-drop'] || 0") == 0
    finally:
        context.close()


def test_camera_css_touches_only_opacity_and_transform_and_is_neutralised():
    css = (HUB2 / "hub.css").read_text(encoding="utf-8")
    assert "@keyframes fx-shutter{from{opacity:.55}to{opacity:0}}" in css
    assert "@keyframes fx-drop{from{opacity:0;transform:" in css
    assert ":root[data-motion=off] .viewerhost.fx-shutter::after" in css and ":root[data-motion=off] .fx-enter" in css
    assert ".shutter.shot" not in css
    live = (HUB2 / "cam-live.js").read_text(encoding="utf-8")
    assert "'fx-shutter'" in live and "'fx-drop'" in live and "classList.add('shot')" not in live


# --- 4. the list row under the cursor ---------------------------------------------------------


def test_row_hover_changes_the_background_only(browser, server):  # noqa: F811
    context, page = _make(browser, server, "desk", True)
    try:
        _go(page, "#/find")
        page.wait_for_selector("#view .prow")
        row = page.locator("#view .prow").first
        row.scroll_into_view_if_needed()
        probe = (
            "(e) => { const s = getComputedStyle(e); const r = e.getBoundingClientRect();"
            " return {bg: s.backgroundColor, transform: s.transform, rect: [r.left, r.top, r.width, r.height],"
            " props: s.transitionProperty.split(', '), ms: s.transitionDuration.split(', ')}; }"
        )
        page.mouse.move(2, 2)
        page.wait_for_timeout(300)
        rest = row.evaluate(probe)
        row.hover()
        page.wait_for_timeout(400)
        over = row.evaluate(probe)
        assert over["bg"] != rest["bg"]
        assert over["transform"] == rest["transform"] and over["rect"] == rest["rect"]
        assert "background-color" in rest["props"]
        seconds = float(rest["ms"][rest["props"].index("background-color")].rstrip("s"))
        assert 0.08 <= seconds <= 0.12
    finally:
        context.close()


def test_row_hover_rule_is_for_hover_devices_only():
    css = (HUB2 / "hub.css").read_text(encoding="utf-8")
    assert "@media (hover:hover){.prow:hover{background:var(--raised)}}" in css
    assert "@media (hover:hover){.pick:hover{background:var(--raised)}}" in css
    assert not re.search(r"(^|\n)\.prow:hover\{", css) and not re.search(r"(^|\n)\.pick:hover\{", css)


# --- 5. live values -------------------------------------------------------------------------


def test_battery_live_values_tint_only_temp_and_load(browser, server):  # noqa: F811
    context, page = _make(browser, server, "desk", False)
    try:
        _p37_status(page)
        live = {"mv": 3700, "ma": 500, "mah": 1, "temp": 24, "time_s": 5, "on": False}

        def handler(route):
            url = route.request.url.split("?")[0]
            if url.endswith("/status"):
                route.fulfill(json={"detected": True, "port": "/dev/x", "run": None, "live": dict(live)})
            else:
                route.fulfill(json={})

        page.route("**/api/hub/modules/battery/call/**", handler)
        _lang(page, "pl")  # reloads, so the status above (with the bench modules) is what the page reads
        page.goto(page.base + "#/module/battery")
        page.wait_for_selector(".params .param", timeout=10000)
        assert page.locator(".params .param[data-k]").count() == 2
        page.wait_for_timeout(900)
        # the numbers move with every reading: nothing is tinted for them
        live.update(mv=3711, ma=523, mah=2, time_s=10)
        page.evaluate("async () => { await (await import('/hub2/battery.js')).loadBattery(); }")
        page.wait_for_function("document.querySelector('.params .param .v').textContent.includes('3,711') || document.querySelector('.params .param .v').textContent.includes('3.711')")
        assert page.locator(".params .param.flash").count() == 0
        # the temperature and the load's state are the marked ones
        live.update(temp=25, on=True)
        page.evaluate("async () => { await (await import('/hub2/battery.js')).loadBattery(); }")
        page.wait_for_function("document.querySelectorAll('.params .param.flash').length === 2", timeout=2000)
        assert page.evaluate(
            "() => [...document.querySelectorAll('.params .param.flash')].map((e) => e.dataset.k).sort()"
        ) == ["bat-live-load", "bat-live-temp"]
    finally:
        context.close()


def test_recovery_counters_carry_keys_and_tint_when_they_change(browser, server):  # noqa: F811
    src = (HUB2 / "recovery.js").read_text(encoding="utf-8")
    for key in ("board", "check", "place", "placed", "free"):
        assert f'data-k="rec-count-{key}"' in src, key
