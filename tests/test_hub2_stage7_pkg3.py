"""Stage 7, P7.4 "Pakiet 3 — pojedyncze momenty": the shared motion mechanism applied to single moments
(docs/ruch-hub2.md, section "Pakiet 3 — co się rusza").

1. the IC tester's verdict card enters once per result (a failed one nudges once); a repaint never replays it,
2. the box wizard's step swap cross-fades and the dialog is uncovered when it grows,
3. a ticked assembly step: only that box colours in and its mark appears,
4. the project board: the other boxes slide while a box is dragged / moved by key; the dragged one never eases,
5. small things: photo cross-fade on the card, spinner on the print button, the "assistant is working" dot,
   an outbox row leaving, the skeleton that shows only if the wait lasts (and the content fading in after it).

As in packages 1 and 2 the tests check END STATES and that nothing is left over (classes, inline styles,
ghosts, running animations). Motion is asked for with `hub_motion=True`; without it (the default of every hub2
test context) the same action creates no animation object and no one-shot class.
"""

import re

import pytest
from tests.route_util import fetch_route

from tests.test_hub2_stage3 import (  # noqa: F401
    PRINT_URL, _api, _card_menu, _open_part, _rig, _sheet_ready, browser, p34_data, p36_data, server,
)
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go  # noqa: F401
from tests.test_hub2_stage4_cards import made  # noqa: F401
from tests.test_hub2_stage7_pkg2 import (  # noqa: F401
    PHONE, RECT, _make, _post_photo, mdesk, mpage, ppage, shot,
)

# --- helpers ------------------------------------------------------------------------------

WATCH = """
() => {
  const log = window.__log = {animate: [], adds: {}, ghostsMax: 0};
  const orig = Element.prototype.animate;
  Element.prototype.animate = function (frames, opts) {
    const first = Array.isArray(frames) ? frames[0] : {};
    log.animate.push({
      who: this.dataset.pbox || this.dataset.verdict || this.className || this.tagName,
      props: Object.keys(first || {}).sort().join(','),
      dur: opts && opts.duration,
    });
    return orig.call(this, frames, opts);
  };
  const classes = ['fx-verdict', 'fx-nudge', 'fx-tick', 'fx-reveal', 'fx-enter'];
  const seen = new WeakMap();
  new MutationObserver(() => {
    log.ghostsMax = Math.max(log.ghostsMax, document.querySelectorAll('.fx-ghost').length);
    for (const c of classes) {
      for (const el of document.querySelectorAll('.' + c)) {
        const have = seen.get(el) || new Set();
        if (have.has(c)) continue;
        have.add(c);
        seen.set(el, have);
        (log.adds[c] = log.adds[c] || []).push(el.dataset.verdict || (el.closest('.asm-step') || {}).id || el.id || '');
      }
    }
  }).observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']});
  return true;
}
"""

LEFT = """
() => ({
  cls: document.querySelectorAll('.fx-verdict, .fx-nudge, .fx-tick, .fx-reveal, .fx-enter, .fx-ghost').length,
  styled: [...document.querySelectorAll('#view, #sheet, #view *, #sheet *')]
    .filter((e) => e.style.transform || e.style.opacity || e.style.clipPath || e.style.viewTransitionName).length,
  anims: document.getAnimations().filter((a) => {
    const name = a.animationName || '';
    return a.effect?.getComputedTiming().iterations !== Infinity && !/fx-flash|fx-qtick/.test(name);
  }).length,
})
"""
CLEAN = {"cls": 0, "styled": 0, "anims": 0}


def _clean(page, ms=700):
    page.wait_for_timeout(ms)
    assert page.evaluate(LEFT) == CLEAN


def _log(page):
    return page.evaluate("window.__log")


@pytest.fixture
def pdesk(browser, server):  # noqa: F811
    """A desktop page WITHOUT motion."""
    context, page = _make(browser, server, "desk", False)
    page.kind = "desk"
    yield page
    context.close()


# --- 1. the IC tester's verdict ------------------------------------------------------------


def _tester_rig(page, ok):
    """The tester module answered by the test: online, no chips, one result on Identify."""
    result = {"id": 7, "kind": "identify", "ok": ok, "pins": 14, "seconds": 2, "traces": {}, "log": [],
              "matches": [{"name": "74HC00", "desc": "NAND", "aliases": []}] if ok else []}

    def status(route):
        response = fetch_route(route)
        data = response.json()
        data["modules"] = [{"key": "tester", "online": True}]
        route.fulfill(json=data)

    def call(route):
        # .../call/api/<name>?lang=pl  ->  <name>
        name = route.request.url.split("/call/api/", 1)[-1].split("?")[0]
        if name == "events":
            route.fulfill(status=200, content_type="text/event-stream", body="")
        elif name == "status":
            route.fulfill(json={"chips": 1, "chips_verified": 1, "mega": {"connected": True}})
        elif name == "chips":
            route.fulfill(json=[])
        elif name == "identify":
            route.fulfill(json=result)
        elif name == "history/7":
            route.fulfill(json=result)
        elif name.startswith("history"):
            route.fulfill(json=[{"id": 7, "kind": "identify", "ok": ok, "at": "2026-11-27 10:00:00"}])
        else:
            route.fulfill(json={})

    page.route("**/api/hub/status", status)
    page.route("**/api/hub/modules/tester/call/**", call)


def _tester_run(page):
    # no networkidle here: the event feed of the module keeps a request open
    page.goto(page.base + "#/module/tester")
    page.reload()  # the status was read before the test's routes were in place
    page.wait_for_function("window.hub && hub.state.snap")
    page.wait_for_selector("[data-act=tst-identify]", timeout=8000)
    page.evaluate(WATCH)
    page.locator("[data-act=tst-identify]").click()
    page.wait_for_selector("#tst-right [data-verdict='7']")


@pytest.mark.parametrize("ok", [False, True])
def test_the_verdict_enters_once_and_a_repaint_does_not_replay_it(mdesk, ok):
    page = mdesk
    _tester_rig(page, ok)
    _tester_run(page)
    page.wait_for_timeout(100)
    adds = _log(page)["adds"]
    assert adds.get("fx-verdict") == ["7"]
    assert len(adds.get("fx-nudge", [])) == (0 if ok else 1)  # a failed result nudges, once
    _clean(page, 700)
    # a tab switch, back again, and a plain repaint: the same result, no new play
    page.locator("[data-act=tst-tab][data-v=settings]").click()
    page.locator("[data-act=tst-tab][data-v=identify]").click()
    page.wait_for_selector("#tst-right [data-verdict='7']")
    page.evaluate("() => hub.render()")
    page.wait_for_timeout(400)
    adds = _log(page)["adds"]
    assert adds.get("fx-verdict") == ["7"] and len(adds.get("fx-nudge", [])) == (0 if ok else 1)
    # one-shot CSS classes only (the card 180 ms, the nudge one short shake): no Web Animations of ours
    assert _log(page)["animate"] == []


def test_the_verdict_without_motion_plays_nothing(pdesk):
    page = pdesk
    _tester_rig(page, False)
    _tester_run(page)
    page.wait_for_timeout(400)
    log = _log(page)
    assert log["adds"] == {} and log["animate"] == []
    assert page.evaluate(LEFT) == CLEAN


# --- 2. the box wizard ---------------------------------------------------------------------


def _wizard_final(page, back=False):
    """Run the creator to its grid step (and back); return the dialog's rect at the end."""
    _go(page, "#/boxes")
    page.evaluate(WATCH)
    page.locator("#view [data-act=box-wizard][data-v='']").first.click()
    page.wait_for_selector("#sheet form[data-form=wiz-size] [name=name]")
    page.wait_for_timeout(500)  # the dialog's own entrance is over
    page.evaluate("() => { window.__log.animate.length = 0; }")
    page.fill("#sheet [data-form=wiz-size] [name=name]", "Kreator ruchu")
    page.fill("#sheet [data-form=wiz-size] [name=rows]", "3")
    page.fill("#sheet [data-form=wiz-size] [name=cols]", "3")
    page.locator("#sheet form[data-form=wiz-size] [type=submit]").click()
    page.wait_for_selector("#sheet .wz-grid")
    if back:
        page.wait_for_timeout(400)
        page.locator("#sheet [data-act=wiz-back]").click()
        page.wait_for_selector("#sheet form[data-form=wiz-size]")
    page.wait_for_timeout(700)
    return page.evaluate(RECT, "#sheet .sheet")


def test_the_wizard_step_crossfades_and_uncovers_the_growing_dialog(mpage, server):  # noqa: F811
    page = mpage
    got = _wizard_final(page)
    log = _log(page)
    props = {a["props"] for a in log["animate"]}
    assert "opacity" in props  # the new content cross-fades
    assert any(a["props"] == "opacity" and a["dur"] == 120 for a in log["animate"])
    assert page.evaluate("() => document.querySelector('#sheet .sheet').style.cssText") == ""
    _clean(page, 300)
    context, plain = _make(page.context.browser, server, page.kind, False)
    try:
        want = _wizard_final(plain)
        assert plain.evaluate("window.__log.animate.length") == 0
    finally:
        context.close()
    assert got == want, (got, want)


def test_the_wizard_dialog_grows_by_clip_path_only(mdesk):
    """size -> grid makes the dialog taller on a desk: the dialog is uncovered by a clip-path, height itself is untouched."""
    page = mdesk
    _go(page, "#/boxes")
    page.evaluate(WATCH)
    page.locator("#view [data-act=box-wizard][data-v='']").first.click()
    page.wait_for_selector("#sheet form[data-form=wiz-size] [name=name]")
    page.wait_for_timeout(500)
    page.evaluate("() => { window.__log.animate.length = 0; }")
    page.fill("#sheet [data-form=wiz-size] [name=name]", "Kreator ruchu 2")
    page.fill("#sheet [data-form=wiz-size] [name=rows]", "4")
    page.fill("#sheet [data-form=wiz-size] [name=cols]", "4")
    page.locator("#sheet form[data-form=wiz-size] [type=submit]").click()
    page.wait_for_selector("#sheet .wz-grid")
    page.wait_for_timeout(50)
    props = [a["props"] for a in _log(page)["animate"]]
    assert "clipPath" in props, props
    assert not any("height" in p for p in props)
    _clean(page, 700)


def test_the_wizard_step_back_and_forth_leaves_nothing(mpage):
    page = mpage
    _wizard_final(page, back=True)
    _clean(page, 300)


# --- 3. the assembly step list -------------------------------------------------------------


def _assembly_page(page, server, data):  # noqa: F811
    aid = data["assembly"]["assembly"]["id"]
    for step in ("s01", "s02", "s03"):  # untick what an earlier test left
        _call(server, "POST", f"/api/hub/projects/assembly/{aid}/steps/{step}", {"done": False})
    _go(page, f"#/project/{data['project']}/assembly")
    page.wait_for_selector("[data-act=asm-toggle][data-v=s01]")
    page.evaluate(WATCH)


def _ticked(page, step):
    page.wait_for_function(
        "(s) => document.querySelector(`[data-act=asm-toggle][data-v=${s}]`)?.getAttribute('aria-pressed') === 'true'", arg=step
    )


def test_only_the_step_just_ticked_plays_and_two_quick_ticks_both_register(mdesk, server, p34_data):  # noqa: F811
    page = mdesk
    _assembly_page(page, server, p34_data)
    page.locator("[data-act=asm-toggle][data-v=s01]").click()
    _ticked(page, "s01")
    page.locator("[data-act=asm-toggle][data-v=s02]").click()  # at once: no waiting for the first tick's motion
    _ticked(page, "s02")
    page.wait_for_timeout(100)
    adds = _log(page)["adds"].get("fx-tick", [])
    assert adds == ["asm-s01", "asm-s02"], adds  # each only once, and s01 not again with s02's redraw
    _clean(page, 700)
    # the mark is drawn in the end state too
    assert page.locator("[data-act=asm-toggle][data-v=s01] .ic").count() == 1
    # a plain redraw replays nothing
    page.evaluate("() => hub.render()")
    page.wait_for_timeout(300)
    assert _log(page)["adds"].get("fx-tick") == ["asm-s01", "asm-s02"]


def test_ticking_a_step_without_motion_plays_nothing(pdesk, server, p34_data):  # noqa: F811
    page = pdesk
    _assembly_page(page, server, p34_data)
    page.locator("[data-act=asm-toggle][data-v=s01]").click()
    _ticked(page, "s01")
    page.wait_for_timeout(300)
    assert _log(page)["adds"] == {} and _log(page)["animate"] == []
    assert page.evaluate(LEFT) == CLEAN


# --- 4. the project board ------------------------------------------------------------------

ORDER = (
    "() => [...document.querySelectorAll('.pboard > [data-pzone]')]"
    ".map((z) => [z.dataset.pzone, [...z.querySelectorAll(':scope > [data-pbox]')].map((b) => b.dataset.pbox)])"
)
POSITIONS = (
    "() => Object.fromEntries([...document.querySelectorAll('.pboard [data-pbox]')].map((b) => {"
    " const r = b.getBoundingClientRect(); return [b.dataset.pbox, [Math.round(r.left), Math.round(r.top + scrollY)]]; }))"
)


def _board(page, data):
    page.set_viewport_size({"width": 1440, "height": 1500})  # every box in view: a drag needs no scrolling
    _go(page, f"#/project/{data['project']}")
    page.wait_for_selector(".pboard [data-pbox]")
    page.evaluate("() => { localStorage.removeItem('hub.project.board'); hub.render(); }")
    page.evaluate("() => { hub.state.pbArrange = true; hub.render(); }")
    page.wait_for_selector("[data-pdrag]")
    page.evaluate(WATCH)


def _drag_links_above_parts(page):
    handle = page.locator("[data-pdrag=links]").bounding_box()
    parts = page.locator("[data-pbox=parts]").bounding_box()
    page.mouse.move(handle["x"] + handle["width"] / 2, handle["y"] + handle["height"] / 2)
    page.mouse.down()
    page.mouse.move(parts["x"] + 40, parts["y"] + 8, steps=8)
    page.wait_for_timeout(40)
    page.mouse.up()


def test_dragging_a_box_slides_the_others_and_ends_where_a_plain_run_does(mdesk, pdesk, server, p34_data):  # noqa: F811
    page = mdesk
    _board(page, p34_data)
    before = page.evaluate(ORDER)
    _drag_links_above_parts(page)
    page.wait_for_timeout(700)
    log = _log(page)
    moved = {a["who"] for a in log["animate"] if a["props"] == "transform"}
    assert moved and "links" not in moved  # others slide; the dragged box is never eased
    assert {"parts", "notes"} <= moved
    assert all(a["dur"] == 180 for a in log["animate"] if a["props"] == "transform")
    _clean(page, 100)
    got_order, got_pos = page.evaluate(ORDER), page.evaluate(POSITIONS)
    assert got_order != before
    _board(pdesk, p34_data)
    _drag_links_above_parts(pdesk)
    pdesk.wait_for_timeout(700)
    assert _log(pdesk)["animate"] == []  # no motion: no animation object
    assert (pdesk.evaluate(ORDER), pdesk.evaluate(POSITIONS)) == (got_order, got_pos)


def test_moving_a_box_by_key_slides_the_boxes_and_ends_like_a_plain_run(mdesk, pdesk, server, p34_data):  # noqa: F811
    page = mdesk
    _board(page, p34_data)
    page.locator("[data-pdrag=links]").focus()
    page.keyboard.press("ArrowUp")
    page.wait_for_timeout(700)
    moved = {a["who"] for a in _log(page)["animate"] if "transform" in a["props"]}
    assert "links" in moved or "notes" in moved  # keyed boxes moved (a redraw: FLIP by the mechanism)
    _clean(page, 100)
    got = (page.evaluate(ORDER), page.evaluate(POSITIONS))
    _board(pdesk, p34_data)
    pdesk.locator("[data-pdrag=links]").focus()
    pdesk.keyboard.press("ArrowUp")
    pdesk.wait_for_timeout(700)
    assert _log(pdesk)["animate"] == []
    assert (pdesk.evaluate(ORDER), pdesk.evaluate(POSITIONS)) == got


# --- 5a. photo cross-fade on the card ------------------------------------------------------


@pytest.fixture(scope="module")
def twophotos(server, shot):  # noqa: F811
    _post_photo(server["base"], shot["also"])  # the part has a second photo now
    return shot["also"]


def test_changing_the_photo_on_the_card_crossfades_the_picture_and_nothing_shifts(mdesk, twophotos):  # noqa: F811
    page = mdesk
    part = twophotos
    _go(page, f"#/part/{part}")
    page.wait_for_selector("#view .pstrip button")
    page.wait_for_function("() => document.querySelector('#view .pbig img')?.complete")
    page.wait_for_timeout(300)
    page.evaluate(WATCH)
    box = page.evaluate(RECT, "#view .pbig")
    page.locator("#view .pstrip button").nth(1).click()
    page.wait_for_function("() => document.querySelector('#view .pstrip button.on') === document.querySelectorAll('#view .pstrip button')[1]")
    page.wait_for_timeout(50)
    fades = [a for a in _log(page)["animate"] if a["props"] == "opacity"]
    assert len(fades) == 1 and fades[0]["dur"] == 120 and fades[0]["who"] == "IMG"
    assert page.evaluate(RECT, "#view .pbig") == box  # no layout shift
    _clean(page, 500)


def test_changing_the_photo_without_motion_creates_no_animation(pdesk, twophotos):  # noqa: F811
    page = pdesk
    part = twophotos
    _go(page, f"#/part/{part}")
    page.wait_for_selector("#view .pstrip button")
    page.evaluate(WATCH)
    page.locator("#view .pstrip button").nth(1).click()
    page.wait_for_timeout(300)
    assert _log(page)["animate"] == []
    assert page.evaluate(LEFT) == CLEAN


# --- 5b. the print button spins -----------------------------------------------------------


def test_the_print_button_spins_while_printing(pdesk, p36_data):  # noqa: F811
    page = pdesk
    _rig(page)
    held = []
    page.route(PRINT_URL, lambda route: held.append(route))
    _open_part(page, p36_data)
    _sheet_ready(page)
    page.locator("#label-print").click()
    page.wait_for_selector("#label-print.is-busy")
    assert page.evaluate("() => getComputedStyle(document.getElementById('label-print'), '::after').animationName") == "fx-spin"
    assert page.locator("#label-print").get_attribute("aria-busy") == "true"
    held[0].fulfill(status=200, content_type="application/json", body='{"ok": true, "labeled": null}')
    page.wait_for_function("() => document.getElementById('sheet').hidden || !document.getElementById('label-print')")


# --- 5c. the "assistant is working" dot ----------------------------------------------------


def _assistant(page, busy):
    body = {"runs": [], "next": {}, "paused": False}
    if busy:
        body["busy"] = {"kind": "recognize", "started_at": "2026-11-27 10:00:00"}
    page.route(re.compile(r"/api/assistant$"), lambda route: route.fulfill(json=body))


PULSES = "() => document.getAnimations().filter((a) => a.animationName === 'fx-pulse')"


def test_the_working_dot_pulses_only_while_the_assistant_works(mdesk, seeded):  # noqa: F811
    page = mdesk
    _assistant(page, True)
    _go(page, "#/add")
    page.wait_for_selector(".qstrip .st.busy.working")
    assert page.evaluate(f"({PULSES})().length") == 1
    anim = page.evaluate(f"({PULSES})().map((a) => [a.effect.getComputedTiming().iterations === Infinity, a.effect.getComputedTiming().duration])")
    assert anim == [[True, 1600]]  # opacity only, a calm 1.6 s loop
    # the state ends: no class, no running animation
    page.unroute(re.compile(r"/api/assistant$"))
    _assistant(page, False)
    page.reload()
    page.wait_for_selector(".qstrip .st.busy")
    assert page.locator(".qstrip .st.busy.working").count() == 0
    assert page.evaluate(f"({PULSES})().length") == 0


def test_the_working_dot_is_static_without_motion(pdesk, seeded):  # noqa: F811
    page = pdesk
    _assistant(page, True)
    _go(page, "#/add")
    page.wait_for_selector(".qstrip .st.busy")
    assert page.locator(".qstrip .st.busy.working").count() == 0
    assert page.evaluate(f"({PULSES})().length") == 0


# --- 5d. an outbox row leaves -------------------------------------------------------------


def _queue_offline(page):
    _go(page, "#/find")
    page.evaluate(
        """async () => {
          await import('/outbox.js');
          await self.Outbox.add({blob: new Blob(['x'], {type: 'image/jpeg'}), name: 'late.jpg', parentId: null, note: 'offline'});
        }"""
    )
    page.route("**/api/intake/photo", lambda route: route.fulfill(json={"id": 99999, "label": "X1"}))
    _go(page, "#/add")
    page.wait_for_selector("[data-act=outbox-retry]")
    page.evaluate(WATCH)


def test_an_outbox_row_fades_out_where_it_stood_after_it_was_sent(mdesk, seeded):  # noqa: F811
    page = mdesk
    _queue_offline(page)
    page.locator("[data-act=outbox-retry]").first.click()
    page.wait_for_function("() => !document.querySelector('[data-act=outbox-retry]')")
    page.wait_for_timeout(20)
    assert _log(page)["ghostsMax"] >= 1  # the row left as a ghost, in the redraw that dropped it
    _clean(page, 700)


def test_an_outbox_row_leaves_without_motion_and_without_a_ghost(pdesk, seeded):  # noqa: F811
    page = pdesk
    _queue_offline(page)
    page.locator("[data-act=outbox-retry]").first.click()
    page.wait_for_function("() => !document.querySelector('[data-act=outbox-retry]')")
    page.wait_for_timeout(300)
    assert _log(page)["ghostsMax"] == 0 and _log(page)["animate"] == []


# --- 5e. the skeleton shows only if the wait lasts; the content fades in after it --------------

# nothing saved: the first draw has no inventory (the old page saves its copy again while it unloads, so this
# runs at the start of the next load, not before the reload)
NO_SAVED_COPY = "try { localStorage.removeItem('hub-snapshot'); } catch (e) {}"

SAMPLER = """
(() => {
  const s = window.__skel = {max: 0, seen: false, reveal: 0, firstSkelAt: null, contentAt: null};
  const t0 = performance.now();
  const tick = () => {
    for (const el of document.querySelectorAll('#view .skel')) {
      s.seen = true;
      s.max = Math.max(s.max, Number(getComputedStyle(el).opacity));
      if (s.firstSkelAt === null) s.firstSkelAt = performance.now() - t0;
    }
    if (document.querySelector('#view .partlist .prow') && s.contentAt === null) s.contentAt = performance.now() - t0;
    if (document.getElementById('view')?.classList.contains('fx-reveal')) s.reveal += 1;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();
"""


def test_a_fast_load_never_shows_the_skeleton(mdesk):
    page = mdesk
    page.add_init_script(NO_SAVED_COPY)
    page.add_init_script(SAMPLER)
    page.reload()
    page.wait_for_selector("#view .partlist .prow")
    page.wait_for_timeout(500)
    skel = page.evaluate("window.__skel")
    assert skel["max"] == 0, skel  # it may have been in the DOM, never visible
    assert page.evaluate("document.querySelectorAll('#view .skel').length") == 0


def test_a_slow_load_shows_the_skeleton_after_150_ms_and_the_content_replaces_it_with_a_fade(mpage):
    page = mpage
    held = []
    page.route("**/api/warsztat/snapshot", lambda route: held.append(route))
    page.add_init_script(NO_SAVED_COPY)
    page.add_init_script(SAMPLER)
    page.reload()
    page.wait_for_selector("#view .skel")
    assert page.evaluate("getComputedStyle(document.querySelector('#view .skel')).opacity") in ("0", "0.0")
    page.wait_for_timeout(500)
    assert page.evaluate("Number(getComputedStyle(document.querySelector('#view .skel')).opacity)") == 1  # visible now
    for route in held:
        route.continue_()
    page.wait_for_selector("#view .partlist .prow")
    page.wait_for_timeout(50)
    assert page.evaluate("document.querySelectorAll('#view .skel').length") == 0
    skel = page.evaluate("window.__skel")
    assert skel["reveal"] >= 1  # the content faded in once
    page.wait_for_timeout(500)
    assert page.evaluate(LEFT) == CLEAN


def test_a_slow_load_without_motion_has_no_fade_but_the_same_content(ppage):
    page = ppage
    held = []
    page.route("**/api/warsztat/snapshot", lambda route: held.append(route))
    page.add_init_script(NO_SAVED_COPY)
    page.add_init_script(SAMPLER)
    page.reload()
    page.wait_for_selector("#view .skel")
    page.wait_for_timeout(500)
    for route in held:
        route.continue_()
    page.wait_for_selector("#view .partlist .prow")
    page.wait_for_timeout(300)
    skel = page.evaluate("window.__skel")
    assert skel["reveal"] == 0 and page.evaluate("document.querySelectorAll('#view .skel').length") == 0
