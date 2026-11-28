"""Stage 7, P7.1: one motion mechanism (docs/ruch-hub2.md).

The tests check END STATES, not frames: after an animated redraw the elements
stand where a plain redraw puts them, nothing temporary is left (classes,
inline transforms, ghosts, view-transition names, running animations), a
throw inside the motion still leaves the plain redraw, a second redraw in the
middle ends clean, the gate creates no animation at all, and a click during a
view transition reaches its target.

Motion is off in every hub2 test by default (tests/conftest.py); these ask for
it with `hub_motion=True`. Browser tests on the small synthetic inventory of
`test_hub2_stage3`; skipped when Chromium is missing.
"""
import re
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import _page, browser, server  # noqa: F401  (fixtures are used by name)

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"

# Texts this stage adds (tests/test_hub2_ui.py checks that only hub2 has them).
NEW_KEYS = {
    "set.look.motion",
    "set.look.motion_hint",
    "set.look.motion_system",
    "set.look.motion_off",
    "set.look.motion_none",
}

# A lab inside the page: 40 keyed rows in a container of their own (the app's
# redraws do not touch it), and the motion module the page itself loaded.
LAB = """
async (n) => {
  window.fx = await import('/hub2/fx.js');
  let lab = document.getElementById('fxlab');
  if (!lab) {
    lab = document.createElement('div');
    lab.id = 'fxlab';
    lab.style.cssText = 'position:fixed;left:0;top:0;width:360px;z-index:99;background:#222';
    document.body.appendChild(lab);
  }
  window.rows = (order) => order.map((i) => `<div class="r" data-k="r${i}" style="height:18px">row ${i}</div>`).join('');
  window.labAnims = () => document.getAnimations().filter((a) => {
    const t = a.effect?.target;
    return t && (t.closest?.('#fxlab') || t.classList?.contains('fx-ghost'));
  }).length;
  window.redraw = (order, kind, opts) => {
    if (kind) fx.animateNext(kind, {root: '#fxlab', ...(opts || {})});
    const prev = fx.before();
    lab.innerHTML = rows(order);
    fx.after(prev);
  };
  window.rects = () => Object.fromEntries([...lab.querySelectorAll('[data-k]')].map((el) => {
    const r = el.getBoundingClientRect();
    return [el.dataset.k, [Math.round(r.left), Math.round(r.top)]];
  }));
  window.leftovers = () => ({
    ghosts: document.querySelectorAll('.fx-ghost').length,
    styled: [...lab.querySelectorAll('*')].filter((el) => el.style.transform || el.style.opacity || el.style.viewTransitionName).length,
    named: [...document.querySelectorAll('*')].filter((el) => el.style.viewTransitionName).length,
    anims: labAnims(),
  });
  lab.innerHTML = rows([...Array(n).keys()]);
  return true;
}
"""

CLEAN = {"ghosts": 0, "styled": 0, "named": 0, "anims": 0}


def _go(page, hash_="#/find"):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")


def _lab(page, n=40):
    page.evaluate(LAB, n)


def _settled(page):
    page.wait_for_function("labAnims() === 0 && !document.querySelector('.fx-ghost')", timeout=3000)


@pytest.fixture
def desk(browser, server):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900}, hub_motion=True)
    yield page
    context.close()


@pytest.fixture
def phone(browser, server):  # noqa: F811
    context, page = _page(
        browser, server, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, hub_motion=True
    )
    yield page
    context.close()


# --- the keyed move --------------------------------------------------------


def test_a_keyed_move_ends_where_a_plain_redraw_puts_the_rows(desk):
    _go(desk)
    _lab(desk)
    assert desk.evaluate("fx.motionOn()") is True
    order = list(range(39, -1, -1))
    desk.evaluate("(o) => redraw(o, 'move')", order)
    # motion was really there: the rows on screen are animated
    assert desk.evaluate("labAnims()") > 10
    _settled(desk)
    moved = desk.evaluate("rects()")
    assert desk.evaluate("leftovers()") == CLEAN
    # the same order drawn plainly: the same places
    desk.evaluate("(o) => redraw(o, null)", order)
    assert desk.evaluate("rects()") == moved
    assert desk.evaluate("leftovers()") == CLEAN


def test_new_rows_fade_in_and_removed_rows_leave_a_ghost_that_goes(desk):
    _go(desk)
    _lab(desk, 10)
    # rows 3 and 4 go, row 99 comes
    desk.evaluate("redraw([0,1,2,5,6,7,8,9,99], 'move', {leave: true})")
    assert desk.evaluate("document.querySelectorAll('#fxlab .fx-ghost').length") == 2
    ghost = desk.evaluate("(() => { const g = document.querySelector('.fx-ghost'); return [g.inert, g.getAttribute('aria-hidden'), g.hasAttribute('data-k')]; })()")
    assert ghost == [True, "true", False]
    assert desk.evaluate("document.querySelector('[data-k=r99]').getAnimations().length") == 1
    _settled(desk)
    assert desk.evaluate("leftovers()") == CLEAN


def test_a_ghost_stands_exactly_where_the_removed_row_was(desk):
    _go(desk)
    _lab(desk, 6)
    old = desk.evaluate("rects().r2")
    desk.evaluate("(() => { Element.prototype.__animate = Element.prototype.animate; Element.prototype.animate = function (f, o) { const a = this.__animate(f, o); a.pause(); a.currentTime = 0; return a; }; })()")
    desk.evaluate("redraw([0,1,3,4,5], 'move', {leave: true})")
    r = desk.evaluate("(() => { const r = document.querySelector('.fx-ghost').getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; })()")
    assert r == old
    desk.evaluate("fx.settle(); Element.prototype.animate = Element.prototype.__animate; 0")
    assert desk.evaluate("leftovers()") == CLEAN


def test_a_throw_inside_the_motion_still_leaves_the_plain_redraw(desk):
    _go(desk)
    _lab(desk, 12)
    errors = []
    desk.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    desk.evaluate("(() => { Element.prototype.__animate = Element.prototype.animate; Element.prototype.animate = function () { throw new Error('boom'); }; })()")
    order = [11, 10, 9, 8, 0, 1, 2, 3, 5, 6, 7]  # 4 removed: a ghost is placed before animate throws
    desk.evaluate("(o) => redraw(o, 'move', {leave: true})", order)
    assert desk.evaluate("[...document.querySelectorAll('#fxlab [data-k]')].map((e) => e.dataset.k)") == [f"r{i}" for i in order]
    assert desk.evaluate("leftovers()") == CLEAN
    assert any("boom" in e for e in errors)
    desk.evaluate("Element.prototype.animate = Element.prototype.__animate; 0")
    # and the next redraw works as usual
    desk.evaluate("redraw([0,1,2,3], 'move')")
    _settled(desk)
    assert desk.evaluate("leftovers()") == CLEAN


def test_a_second_redraw_mid_motion_cancels_the_first_and_ends_clean(desk):
    _go(desk)
    _lab(desk, 30)
    desk.evaluate("redraw([...Array(30).keys()].reverse(), 'move', {leave: true})")
    desk.evaluate("redraw([...Array(25).keys()], 'move', {leave: true})")
    # never more than one animation per element (nothing stacked)
    per = desk.evaluate("[...document.querySelectorAll('#fxlab [data-k]')].map((e) => e.getAnimations().length)")
    assert max(per) <= 1
    _settled(desk)
    final = desk.evaluate("rects()")
    desk.evaluate("redraw([...Array(25).keys()], null)")
    assert desk.evaluate("rects()") == final
    assert desk.evaluate("leftovers()") == CLEAN


def test_a_plain_redraw_does_not_measure_anything(desk):
    _go(desk)
    _lab(desk)
    # an un-asked redraw reads no positions (the cost of before/after stays as it was)
    calls = desk.evaluate(
        """(() => {
          let n = 0; const orig = Element.prototype.getBoundingClientRect;
          Element.prototype.getBoundingClientRect = function () { n += 1; return orig.call(this); };
          redraw([...Array(40).keys()].reverse(), null);
          Element.prototype.getBoundingClientRect = orig;
          return [n, labAnims()];
        })()"""
    )
    assert calls == [0, 0]


def test_above_the_cap_the_move_becomes_a_fade(desk):
    _go(desk)
    _lab(desk, 60)
    desk.evaluate("redraw([...Array(60).keys()].reverse(), 'move')")
    # one fade on the container instead of 60 moves
    assert desk.evaluate("document.getElementById('fxlab').getAnimations().length") == 1
    assert desk.evaluate("[...document.querySelectorAll('#fxlab [data-k]')].filter((e) => e.getAnimations().length).length") == 0
    _settled(desk)


def test_slide_fade_and_fold(desk):
    _go(desk)
    _lab(desk, 5)
    desk.evaluate("redraw([0,1,2,3,4], 'slide', {key: 'r2'})")
    assert desk.evaluate("document.querySelector('[data-k=r2]').getAnimations().length") == 1
    assert desk.evaluate("document.querySelectorAll('.fx-ghost').length") == 1
    _settled(desk)
    desk.evaluate("redraw([4,3], 'fade', {target: '#fxlab'})")
    assert desk.evaluate("document.getElementById('fxlab').getAnimations().length") == 1
    _settled(desk)
    # fold: a group opens, the row under it slides down, its content fades in
    desk.evaluate(
        """(() => {
          const lab = document.getElementById('fxlab');
          const draw = (open) => { lab.innerHTML = `<div data-k="g"><b>head</b>${open ? '<p style="height:40px">a</p><p style="height:40px">b</p>' : ''}</div><div data-k="below" style="height:20px">x</div>`; };
          draw(false);
          fx.animateNext('fold', {key: 'g', root: '#fxlab'});
          const prev = fx.before(); draw(true); fx.after(prev);
        })()"""
    )
    assert desk.evaluate("document.querySelector('[data-k=below]').getAnimations().length") == 1
    assert desk.evaluate("[...document.querySelectorAll('[data-k=g] p')].every((p) => p.getAnimations().length === 1)")
    _settled(desk)
    assert desk.evaluate("leftovers()") == CLEAN


def test_flip_for_moved_elements_and_play_always_takes_its_class_off(desk):
    _go(desk)
    _lab(desk, 4)
    desk.evaluate("(() => { const lab = document.getElementById('fxlab'); fx.flip(lab.children, () => lab.prepend(lab.lastElementChild)); })()")
    assert desk.evaluate("[...document.querySelectorAll('#fxlab [data-k]')].map((e) => e.dataset.k)") == ["r3", "r0", "r1", "r2"]
    assert desk.evaluate("labAnims()") == 4
    _settled(desk)
    # a class with no animation behind it: no animationend ever comes, the timeout takes it off
    desk.evaluate("fx.play(document.querySelector('[data-k=r0]'), 'fx-noanim', {ms: 150})")
    assert desk.evaluate("document.querySelector('[data-k=r0]').classList.contains('fx-noanim')")
    desk.wait_for_function("!document.querySelector('.fx-noanim')", timeout=1000)
    assert desk.evaluate("leftovers()") == CLEAN


def test_shared_element_names_are_set_only_for_the_transition(desk):
    _go(desk)
    _lab(desk, 3)
    if not desk.evaluate("Boolean(document.startViewTransition)"):
        pytest.skip("no View Transitions in this Chromium")
    desk.evaluate(
        """(() => {
          fx.shareNext(document.querySelector('[data-k=r0]'), '#fxlab .big');
          fx.viewTransition(() => { document.getElementById('fxlab').innerHTML = '<div class="big" style="height:80px">big</div>'; });
        })()"""
    )
    desk.wait_for_function("document.querySelector('#fxlab .big')?.style.viewTransitionName === 'hub-shared'", timeout=2000)
    desk.wait_for_function("![...document.querySelectorAll('*')].some((el) => el.style.viewTransitionName)", timeout=3000)
    desk.wait_for_function("document.getAnimations().length === 0 || !document.getAnimations().some((a) => String(a.effect?.pseudoElement || '').includes('view-transition'))", timeout=3000)


# --- the gate ----------------------------------------------------------------


def _no_motion_after_a_redraw(page):
    _go(page)
    _lab(page, 20)
    assert page.evaluate("fx.motionOn()") is False
    page.evaluate("redraw([...Array(20).keys()].reverse(), 'move', {leave: true})")
    assert page.evaluate("leftovers()") == CLEAN
    page.evaluate("redraw([3,2,1], 'slide', {key: 'r2'})")
    page.evaluate("fx.flip(document.getElementById('fxlab').children, () => {})")
    assert page.evaluate("leftovers()") == CLEAN
    # a one-shot class is not added; the feedback tint (always) still is
    page.evaluate("fx.play(document.querySelector('[data-k=r1]'), 'fx-enter')")
    assert not page.evaluate("document.querySelector('[data-k=r1]').classList.contains('fx-enter')")
    page.evaluate("fx.play(document.querySelector('[data-k=r1]'), 'flash', {always: true})")
    assert page.evaluate("document.querySelector('[data-k=r1]').classList.contains('flash')")


def test_gate_reduced_motion_in_the_system(browser, server):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900}, hub_motion=True, reduced_motion="reduce")
    _no_motion_after_a_redraw(page)
    assert page.evaluate("document.documentElement.dataset.motion") == "off"
    context.close()


def test_gate_the_test_flag_is_on_by_default(browser, server):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    _no_motion_after_a_redraw(page)
    # the flag is for the hub's own motion only; the CSS look is untouched
    assert page.evaluate("document.documentElement.dataset.motion") == "on"
    context.close()


def test_gate_bench_mode(desk):
    desk.add_init_script("localStorage.setItem('hub-bench', 'on')")
    _no_motion_after_a_redraw(desk)


def test_gate_and_switch_in_settings(desk):
    _go(desk, "#/settings/look")
    desk.wait_for_selector("[data-act=set-motion][data-v=system].on")
    assert desk.evaluate("document.documentElement.dataset.motion") == "on"
    # a spinner ring turns calm with the switch: the same CSS rule as the system setting
    ring = "(() => { let r = document.getElementById('ringprobe'); if (!r) { r = document.createElement('span'); r.id = 'ringprobe'; r.className = 'ring'; document.body.appendChild(r); } return getComputedStyle(r).animationName; })()"
    assert desk.evaluate(ring) == "fx-spin"
    desk.locator("[data-act=set-motion][data-v=off]").click()
    # applied at once, saved for this browser
    assert desk.evaluate("document.documentElement.dataset.motion") == "off"
    assert desk.evaluate("localStorage.getItem('hub2-motion')") == "off"
    assert desk.evaluate(ring) == "none"
    assert desk.locator("[data-act=set-motion][data-v=off].on").count() == 1
    _lab(desk, 10)
    assert desk.evaluate("fx.motionOn()") is False
    desk.evaluate("redraw([...Array(10).keys()].reverse(), 'move')")
    assert desk.evaluate("leftovers()") == CLEAN
    # it holds over a reload
    desk.reload()
    desk.wait_for_function("window.hub && hub.state.snap")
    assert desk.evaluate("document.documentElement.dataset.motion") == "off"
    desk.wait_for_selector("[data-act=set-motion][data-v=off].on")
    desk.locator("[data-act=set-motion][data-v=system]").click()
    assert desk.evaluate("document.documentElement.dataset.motion") == "on"
    assert desk.evaluate("localStorage.getItem('hub2-motion')") is None


def test_the_switch_speaks_polish(browser, server):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900}, locale="pl-PL")
    page.add_init_script("localStorage.setItem('hub-lang', 'pl')")
    _go(page, "#/settings/look")
    page.wait_for_selector("[data-act=set-motion]")
    labels = page.locator("[data-act=set-motion]").all_inner_texts()
    assert labels == ["Jak w systemie", "Wyłączony"]
    assert "Ruch" in page.locator("#view").inner_text()
    context.close()


# --- real screens --------------------------------------------------------------


def test_the_checkbox_label_tick_never_animates(desk):
    _go(desk, "#/sort")
    desk.wait_for_selector("[data-act=sort-pick]")
    desk.wait_for_selector("label.tick")
    desk.evaluate("hub.render()")
    names = desk.evaluate("[...document.querySelectorAll('label.tick')].map((l) => [getComputedStyle(l).animationName, l.getAnimations().length])")
    assert names and all(n == ["none", 0] for n in names)


def test_sort_put_slides_the_pile_and_leaves_nothing_behind(desk):
    _go(desk, "#/sort")
    desk.wait_for_selector("[data-act=sort-pick]")
    if not desk.locator("[data-act=sort-put]").count():
        desk.locator("[data-act=sort-pick]").first.click()
        desk.wait_for_selector("[data-act=ch-place-box]")
        desk.locator("[data-act=ch-place-box]", has_text="Karton S3").first.click()
        desk.wait_for_selector("[data-act=sort-put]")
    desk.evaluate(
        """(() => {
          window.moved = 0;
          const orig = Element.prototype.animate;
          Element.prototype.animate = function (f, o) {
            if (this.matches?.('.sortrow, .fx-ghost')) window.moved += 1;
            return orig.call(this, f, o);
          };
        })()"""
    )
    first = "Truncation test part 0"
    row = desk.locator(f".sortrow:has(a.nm:text-is('{first}'))").first
    row.locator("[data-act=sort-put]").click()
    gone = f"![...document.querySelectorAll('#view .sortrow a.nm')].some((a) => a.textContent.trim() === '{first}')"
    # a box with compartments asks which one first
    desk.wait_for_function(f"document.querySelector('#sheet [data-act=sort-cell]') || ({gone})", timeout=3000)
    if desk.locator("#sheet [data-act=sort-cell]").count():
        desk.locator("#sheet [data-act=sort-cell]").first.click()
    desk.wait_for_function(gone, timeout=3000)
    # the rest of the pile slid up and the put row faded out as a ghost
    desk.wait_for_function("window.moved >= 2", timeout=2000)
    desk.wait_for_function("!document.querySelector('.fx-ghost') && !document.getAnimations().some((a) => a.effect?.target?.closest?.('.sortrow'))", timeout=3000)
    assert desk.evaluate("[...document.querySelectorAll('#view .sortrow, #view .sortrow *')].filter((e) => e.style.transform || e.style.opacity).length") == 0


def test_a_click_during_a_view_transition_reaches_its_target(desk):
    _go(desk, "#/find")
    if not desk.evaluate("Boolean(document.startViewTransition)"):
        pytest.skip("no View Transitions in this Chromium")
    link = desk.locator("#rail a.nav[href='#/settings']")
    box = link.bounding_box()
    # a long transition, so the click surely lands inside it
    # Count the running transitions ourselves: with the named menu marker (P7.2) `document.getAnimations()`
    # stops listing the transition's pseudo-element animations a moment after they start, though it runs on.
    desk.evaluate(
        """(() => { window.__vtLive = 0; const start = document.startViewTransition.bind(document);
          document.startViewTransition = (update) => { const t = start(update); window.__vtLive += 1;
            const done = () => { window.__vtLive -= 1; }; t.finished.then(done, done); return t; }; })()"""
    )
    desk.evaluate(
        """(() => { const s = document.createElement('style'); s.id = 'slowvt';
          s.textContent = '::view-transition-old(hub-view),::view-transition-new(hub-view){animation-duration:4s !important}';
          document.head.appendChild(s); location.hash = '#/boxes'; })()"""
    )
    desk.wait_for_function("location.hash === '#/boxes' && window.__vtLive > 0", timeout=3000)
    desk.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    desk.wait_for_function("location.hash.startsWith('#/settings')", timeout=2000)
    # the click's own route change is a transition too: let it run at its real length
    desk.evaluate("document.getElementById('slowvt')?.remove()")
    desk.wait_for_function("window.__vtLive === 0", timeout=3000)


# --- static: the bugs of the 2026-11-24 analysis -----------------------------


def test_the_known_motion_bugs_stay_fixed():
    css = (HUB2 / "hub.css").read_text(encoding="utf-8")
    fx = (HUB2 / "fx.js").read_text(encoding="utf-8")
    # (1) the checkbox label .tick has no animation; the quantity tick is .qtick
    assert not re.search(r"(^|[},\s])\.tick\{[^}]*animation", css)
    # (2) the shutter's flash is the frame's own one-shot class (P7.2), not the generic .flash
    assert ".shutter.flash" not in css and ".viewerhost.fx-shutter::after" in css
    assert "classList.add('flash')" not in (HUB2 / "cam-live.js").read_text(encoding="utf-8")
    # (3) no dimming of rows; buttons dim only for a long request
    assert not re.search(r"body\.busy [^{]*\.prow[^{]*\{[^}]*opacity", css)
    assert not re.search(r"body\.busy \.btn\{[^}]*opacity", css)
    assert "body.busy-long .btn{opacity:.7}" in css
    # (4) one spinner keyframe
    assert "@keyframes spin{" not in css and css.count("@keyframes fx-spin{") == 1
    # one set of "no motion" rules, under the attribute (system or the switch)
    assert "prefers-reduced-motion" not in css
    # only collapse() holds an end state, and it puts it back
    assert fx.count("fill: 'forwards'") == 1
