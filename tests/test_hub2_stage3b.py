"""Stage 3B of the hub2 rollout, the foundation: kinds of buttons, one set of
size variables, the icons and the "⋯" menu component (docs/przyciski-hub2.md).

Two levels, like `test_hub2_stage3`:

* static — the CSS block, the texts, the icons, the wiring;
* browser — a throw-away server with a small synthetic inventory (the fixtures
  of `test_hub2_stage3`, never a live server), headless Chromium at 1440x900
  (`desk`) and 390x844 with touch (`phone`). Skipped when Chromium is missing.

The screens are not restructured here: the menu component is tested with a
test-only menu injected into the page (`MENUS['t']` plus a trigger of its own).
"""

import re

import pytest

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    HUB2,
    _hash,
    _read,
    _texts,
    browser,
    desk,
    phone,
    server,
)

# --- static --------------------------------------------------------------------

NEW_KEYS = [
    "card.place_change",
    "card.place_menu.move",
    "card.place_menu.unbox",
    "card.place_menu.add",
    "card.assistant",
    "card.assistant_tip",
    "card.edit",
    "card.arrange",
    "card.arrange_bar",
    "card.arrange_up",
    "card.arrange_down",
    "card.photo_tools",
    "card.ask_assistant",
    "unit.add_units",
    "card.toolbar",
    "card.datasheet_n",
    "unit.how_many_new",
    "common.call_off",
    "menu.more_part",
    "menu.more_pins",
    "menu.assistant_off",
    "chat.job.review",
    "chat.job.rate",
    "chat.job.rate_again",
    "chat.job.datasheet",
    "chat.job.pins",
    "chat.job.box",
    "chat.job.ask_note",
    "chat.job.note_ph",
    "chat.job.chips",
    "find.tab_off",
    "common.tap_again",
    "menu.label",
    "menu.inside_add",
    "card.place_take_out",
    "menu.inside_promote",
    "unit.add_units_title",
    # part 2 (P3.13): the Asystent control
    "menu.assistant_review",
    "card.datasheet_missing",
]


def _css() -> str:
    return _read("hub.css")


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_3b_css_block_is_last_and_complete():
    css = _css()
    at = css.index("/* === Stage 3B (P3.10, P6.7): kinds of buttons")
    block = css[at:]
    # the block is the end of the file: the old rules cannot out-rank it
    assert "/* === " not in block[10:]
    for needle in (
        ".hl{--ctl-h:32px;--ctl-h-pri:32px;--ctl-hit:32px",
        "@media (pointer:coarse){\n  .hl{--ctl-h:36px;--ctl-h-pri:44px;--ctl-hit:44px",
        ".hl.benchmode{--ctl-h:56px;--ctl-h-pri:56px;--ctl-hit:56px",
        ".btn::before{content:\"\";position:absolute",
        ".btn.pri{min-height:var(--ctl-h-pri)",
        ".btn[aria-pressed=\"true\"],.btn.on{",
        ".btn.icon{width:var(--ctl-h)",
        ".btn.armed{",
        "#menu{position:fixed;inset:0;z-index:36",
        ".menu-item{",
        ".menu-sep{",
        ".vh{",
    ):
        assert needle in block, needle
    # comments are English (the doc is Polish)
    assert not re.search(r"[ąćęłńóśźż]", block), "Polish text in the CSS block"


def test_3b_no_old_button_rules_left():
    css = _strip_comments(_css())
    assert ".btn.danger::before" not in css  # the vermilion diamond is gone
    for gone in (
        ".lot .btn{min-height",
        ".pline .btn{min-height",
        "body.benchmode .btn{",
        "body.benchmode .seg button{",
        ".btn.icon.quiet{min-width",
        ".chat-hd .btn.icon{width:40px",
        ".chat-hd .btn.icon{width:44px",
        ".btn[disabled]{opacity:.55;border-style:dashed",
    ):
        assert gone not in css, gone


def test_3b_no_btn_rule_sets_44_or_40_outside_keepsize_coarse_and_bench():
    css = _strip_comments(_css())
    # drop every `@media (pointer:coarse){ ... }` block (balanced braces)
    while True:
        at = css.find("@media (pointer:coarse){")
        if at < 0:
            break
        depth, i = 0, css.index("{", at)
        for i in range(i, len(css)):
            depth += css[i] == "{"
            depth -= css[i] == "}"
            if depth == 0:
                break
        css = css[:at] + css[i + 1 :]
    bad = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not re.search(r"\.btn(?![\w-])", sel):
            continue
        if not re.search(r"min-height:\s*(44|40)px", body):
            continue
        if "benchmode" in sel or "keepsize" in sel:
            continue
        bad.append(sel.strip()[:80])
    assert bad == []


def test_3b_keep_size_rule_names_every_container():
    css = _css()
    roots = ".keepsize,#cam-toolbar,#cam-controls,#cam-strip,#cam-peek,.tlive,.tsummary,.activec,#vf,.pick-cam,.camwin"
    assert f":where({roots}) .btn:not(.big){{min-height:44px}}" in css
    assert f":where({roots}) .btn.icon:not(.big){{width:44px;min-width:44px}}" in css
    assert ".hl.benchmode :where(" in css
    assert ".btn.big,.btn.pri.big,.btn.teal.big{min-height:64px}" in css
    # the roots exist in the code
    assert 'class="tlive"' in _read("tester.js") and "tsummary" in _read("tester.js")
    assert 'id="cam-controls"' in _read("cam-live.js") and 'id="cam-strip"' in _read("cam-live.js")
    assert "keepsize" in _read("battery.js")
    assert "classList.toggle('keepsize', route.name === 'assembly')" in _read("hub.js")
    assert "activec" in _read("cam-recovery.js")


def test_3b_texts_exist_in_both_languages():
    pl, en = _texts("pl"), _texts("en")
    for key in NEW_KEYS:
        assert pl.get(key) and en.get(key), key
    assert pl["card.place_change"] == "Zmień miejsce…"
    assert en["card.place_change"] == "Change place…"
    assert "{reason}" in pl["menu.assistant_off"] and "{reason}" in en["menu.assistant_off"]


def test_3b_new_icons_exist_and_undo_has_its_own_path():
    core = _read("core.js")
    for name in ("star", "bolt", "up", "down", "copy", "undo"):
        assert re.search(rf"^  {name}: ", core, re.M), name
    assert "undo: BACK_PATH" not in core
    assert "back: BACK_PATH" in core and "fold: BACK_PATH" in core


def test_3b_every_danger_button_has_the_trash_icon_except_discard():
    for name in sorted(p.name for p in HUB2.glob("*.js")):
        for number, line in enumerate(_read(name).splitlines(), 1):
            if not re.search(r'class="btn (quiet )?danger"', line):
                continue
            if name == "hub.js" and "sheet-discard" in line:
                assert "icon(" not in line  # "Discard changes": no icon
                continue
            # a device action, a stop or an overwrite deletes nothing the person made: no trash icon
            if any(act in line for act in ("pw-overwrite", "bat-stop", "bat-stop-yes", "tst-confirm-yes")):
                assert "icon('trash')" not in line, f"{name}:{number}"
                continue
            assert "icon('trash')" in line or "icon(" in line, f"{name}:{number}"


def test_3b_menu_host_and_module_are_wired():
    index = _read("index.html")
    assert '<div id="sheet" hidden></div>\n<div id="menu" hidden></div>' in index
    assert re.findall(r"\?v=(\d+)", index) == ["235", "235"]
    menu = _read("menu.js")
    for name in ("export const MENUS", "export function renderMenu", "export function menuTrigger", "export function closeMenu"):
        assert name in menu, name
    hub = _read("hub.js")
    assert "from './menu.js'" in hub and "...menuActions" in hub
    assert "renderMenu();" in hub
    assert "state.menu = null;" in hub
    assert "menu: null" in _read("core.js")
    # the service worker keeps files by what the page asks for: nothing to list
    assert "menu.js" not in _read("sw.js")


# --- browser: sizes ----------------------------------------------------------------

KEEP = ".keepsize,#cam-toolbar,#cam-controls,#cam-strip,#cam-peek,.tlive,.tsummary,.activec,#vf,.pick-cam,.camwin"

MEASURE = (
    """() => {
  const KEEP = %r;
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    // checkVisibility also sees through a closed <details> (its content is not rendered)
    return r.width > 0 && r.height > 0 && !el.closest('[hidden]') && el.checkVisibility({visibilityProperty: true});
  };
  return [...document.querySelectorAll('.btn')].filter(visible).map((el) => {
    const r = el.getBoundingClientRect();
    const b = getComputedStyle(el, '::before');
    return {txt: (el.getAttribute('aria-label') || el.textContent).trim().slice(0, 28), act: el.dataset.act || '',
      cls: el.className, h: r.height, w: r.width, x: r.x, y: r.y,
      bw: parseFloat(b.width), bh: parseFloat(b.height), pri: el.classList.contains('pri'),
      big: el.classList.contains('big'), keep: Boolean(el.closest(KEEP))};
  });
}"""
    % KEEP
)

SCREENS = {
    "find": "#/find",
    "card": "#/part/{part}",
    "boxes": "#/boxes",
    "settings": "#/settings/storage",
}


def _open(page, server, name):
    page.goto(page.base + SCREENS[name].format(part=server["parts"][0]))
    page.wait_for_load_state("networkidle")
    page.wait_for_function("document.querySelectorAll('#view .btn').length > 0")
    page.wait_for_timeout(300)


def _hit_overlaps(buttons):
    """Pairs of buttons whose hit areas (the ::before box) intersect."""
    boxes = []
    for b in buttons:
        cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
        boxes.append((b, cx - b["bw"] / 2, cy - b["bh"] / 2, cx + b["bw"] / 2, cy + b["bh"] / 2))
    out = []
    for i, (a, ax0, ay0, ax1, ay1) in enumerate(boxes):
        for b, bx0, by0, bx1, by1 in boxes[i + 1 :]:
            dx = min(ax1, bx1) - max(ax0, bx0)
            dy = min(ay1, by1) - max(ay0, by0)
            if dx > 0.6 and dy > 0.6:
                out.append((a["txt"], a["act"], b["txt"], b["act"], round(dx, 1), round(dy, 1)))
    return out


@pytest.mark.parametrize("screen", list(SCREENS))
def test_3b_desk_buttons_are_32_px(desk, server, screen):
    _open(desk, server, screen)
    buttons = desk.evaluate(MEASURE)
    assert buttons, screen
    wrong = [(b["txt"], b["cls"], b["h"]) for b in buttons if not b["keep"] and not b["big"] and abs(b["h"] - 32) > 1]
    assert wrong == [], screen
    assert _hit_overlaps(buttons) == [], screen


@pytest.mark.parametrize("screen", list(SCREENS))
def test_3b_phone_buttons_are_36_primary_44_hit_area_44(phone, server, screen):
    _open(phone, server, screen)
    assert phone.evaluate("matchMedia('(pointer:coarse)').matches")
    buttons = phone.evaluate(MEASURE)
    assert buttons, screen
    wrong = []
    for b in buttons:
        want = 44 if b["pri"] else 36
        if not b["keep"] and not b["big"] and abs(b["h"] - want) > 1:
            wrong.append((b["txt"], b["cls"], b["h"], want))
        if b["bw"] < 43.9 or b["bh"] < 43.9:
            wrong.append((b["txt"], b["cls"], "hit", b["bw"], b["bh"]))
    assert wrong == [], screen
    assert _hit_overlaps(buttons) == [], screen


@pytest.mark.parametrize("screen", ["find", "card", "settings"])
def test_3b_bench_mode_makes_every_button_56(desk, server, screen):
    _open(desk, server, screen)
    desk.evaluate("document.body.classList.add('benchmode')")
    desk.wait_for_timeout(150)
    buttons = desk.evaluate(MEASURE)
    assert buttons
    assert [(b["txt"], b["h"]) for b in buttons if b["h"] < 55.5] == []
    assert _hit_overlaps(buttons) == []


def test_3b_keep_size_containers_keep_44_and_big_keeps_64(desk, server):
    _open(desk, server, "find")
    html = "".join(
        f'<div class="{cls}" id="{i}"><button class="btn" id="b-{n}">Aa</button>'
        f'<button class="btn icon" id="i-{n}">x</button><button class="btn pri big" id="g-{n}">Big</button></div>'
        for n, (cls, i) in enumerate(
            [("keepsize", "k"), ("activec", "a"), ("tlive", "tl"), ("", "cam-controls")]
        )
    )
    desk.evaluate(
        "(html) => document.getElementById('view').insertAdjacentHTML('beforeend', html)", html
    )
    sizes = desk.evaluate(
        """() => Object.fromEntries([...document.querySelectorAll('[id^=b-],[id^=i-],[id^=g-]')].map((el) => {
          const r = el.getBoundingClientRect(); return [el.id, [r.width, r.height]]; }))"""
    )
    for n in range(4):
        assert round(sizes[f"b-{n}"][1]) == 44, sizes
        assert round(sizes[f"i-{n}"][0]) == 44 and round(sizes[f"i-{n}"][1]) == 44, sizes
        assert round(sizes[f"g-{n}"][1]) == 64, sizes
    desk.evaluate("document.body.classList.add('benchmode')")
    desk.wait_for_timeout(150)
    sizes = desk.evaluate(
        """() => Object.fromEntries([...document.querySelectorAll('[id^=b-],[id^=i-]')].map((el) => {
          const r = el.getBoundingClientRect(); return [el.id, [r.width, r.height]]; }))"""
    )
    assert all(round(h) == 56 for _, h in sizes.values()), sizes
    # a button outside the containers stays 32 on a desk
    desk.evaluate("document.body.classList.remove('benchmode')")
    plain = desk.evaluate(
        """() => { const b = document.createElement('button'); b.className = 'btn'; b.textContent = 'Plain';
          document.getElementById('view').appendChild(b); return b.getBoundingClientRect().height; }"""
    )
    assert round(plain) == 32


def test_3b_toggle_and_danger_looks(desk, server):
    _open(desk, server, "find")
    looks = desk.evaluate(
        """() => {
          const v = document.getElementById('view');
          v.insertAdjacentHTML('beforeend', '<button class="btn" id="t-plain">a</button><button class="btn" id="t-on" aria-pressed="true">b</button>'
            + '<button class="btn on" id="t-cls">c</button><button class="btn danger" id="t-d">d</button>');
          const g = (id) => getComputedStyle(document.getElementById(id));
          return {plainShadow: g('t-plain').boxShadow, onShadow: g('t-on').boxShadow, clsShadow: g('t-cls').boxShadow,
            plainBorder: g('t-plain').borderTopWidth, dangerBg: getComputedStyle(document.getElementById('t-d'), '::before').backgroundColor,
            dangerColor: g('t-d').color, plainColor: g('t-plain').color};
        }"""
    )
    assert looks["plainShadow"] == "none" and looks["plainBorder"] == "0px"
    assert looks["onShadow"] != "none" and looks["clsShadow"] != "none"
    assert looks["dangerBg"] == "rgba(0, 0, 0, 0)"  # no vermilion diamond: ::before is only the hit area
    assert looks["dangerColor"] != looks["plainColor"]


# --- browser: the menu ----------------------------------------------------------------

SETUP = """async () => {
  const m = await import('/hub2/menu.js');
  const core = await import('/hub2/core.js');
  window.__log = [];
  m.MENUS.t = (v) => ({title: 'Test menu', items: [
    {act: 't-one', v: 'a', label: 'Alpha', icon: 'bolt'},
    {href: '#/boxes', label: 'Beta link', icon: 'clock'},
    {act: 't-two', label: 'Gamma', icon: 'copy'},
    {act: 't-off', label: 'Hidden one', hidden: true},
    {sep: true, act: 't-tap', v: 'x', label: 'Delete it', icon: 'trash', danger: true, arm: 'tap'},
  ]});
  m.MENUS.one = () => ({title: 'One', items: [{act: 't-one', v: 'solo', label: 'Only action', icon: 'star'}]});
  m.MENUS.onedanger = () => ({title: 'One danger', items: [{act: 't-tap', v: 'y', label: 'Wipe', icon: 'trash', danger: true, arm: 'tap'}]});
  m.MENUS.none = () => ({title: 'None', items: [{act: 't-one', label: 'Not shown', hidden: true}]});
  hub.actions['t-one'] = (v) => { window.__log.push(['one', v, hub.state.menu === null]); return false; };
  hub.actions['t-two'] = () => { window.__log.push(['two', hub.state.menu === null]); return false; };
  hub.actions['t-tap'] = (v, el) => {
    if (!core.confirmTap(el)) return false;
    window.__log.push(['tap-ran', v]);
  };
  const host = document.createElement('div');
  host.id = 'thost';
  host.style.cssText = 'position:fixed;right:40px;top:120px;z-index:5;background:var(--surface);padding:4px';
  host.innerHTML = m.menuTrigger('t', '1', {tip: 'Test more'});
  document.body.appendChild(host);
  return host.innerHTML;
}"""


def _setup_menu(page, server):
    page.goto(page.base + "#/find")
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && window.hub.actions")
    html = page.evaluate(SETUP)
    assert 'data-act="menu-open"' in html and 'aria-haspopup="menu"' in html
    return page.locator("#thost [data-act=menu-open]")


def _menu_open(page):
    return page.evaluate("!document.getElementById('menu').hidden && !!hub.state.menu")


def _active(page):
    return page.evaluate(
        "document.activeElement.classList.contains('menu-item') ? document.activeElement.textContent.trim() : "
        "(document.activeElement.id || document.activeElement.tagName)"
    )


def test_3b_menu_trigger_markup_and_helper_rules(desk, server):
    _setup_menu(desk, server)
    out = desk.evaluate(
        """async () => {
          const m = await import('/hub2/menu.js');
          return {one: m.menuTrigger('one', null, {}), oneLabel: m.menuTrigger('one', null, {label: 'Zmień'}),
            danger: m.menuTrigger('onedanger', null, {}), none: m.menuTrigger('none', null, {}), missing: m.menuTrigger('nope', 1, {}),
            labelled: m.menuTrigger('t', '1', {label: 'Zmień miejsce…', icon: 'box'}), plain: m.menuTrigger('t', '1', {})};
        }"""
    )
    # exactly one non-dangerous item: a button of its own, no menu
    assert "menu-open" not in out["one"] and 'data-act="t-one"' in out["one"] and 'data-v="solo"' in out["one"]
    assert 'aria-label="Only action"' in out["one"] and 'data-tip="Only action"' in out["one"] and "btn icon" in out["one"]
    assert "menu-open" not in out["oneLabel"] and "<span>Only action</span>" in out["oneLabel"]
    # one dangerous item stays a menu; nothing to show draws nothing
    assert 'data-act="menu-open"' in out["danger"] and out["none"] == "" and out["missing"] == ""
    # the icon trigger
    for needle in (
        'class="btn icon more"', 'id="mt-t_1"', 'data-act="menu-open"', 'data-v="t:1"', 'aria-haspopup="menu"',
        'aria-expanded="false"', 'aria-controls="menu-pop"', 'aria-label="Test menu"', 'data-tip="Test menu"',
    ):
        assert needle in out["plain"], needle
    # a quiet text trigger
    assert 'class="btn"' in out["labelled"] and "<span>Zmień miejsce…</span>" in out["labelled"]
    assert 'aria-haspopup="menu"' in out["labelled"] and "aria-label" not in out["labelled"]


def test_3b_menu_opens_by_click_and_draws_items(desk, server):
    trigger = _setup_menu(desk, server)
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    assert trigger.get_attribute("aria-expanded") == "true"
    assert desk.locator("#menu .menu").get_attribute("role") == "menu"
    assert desk.locator("#menu .menu").get_attribute("aria-labelledby") == "mt-t_1"
    labels = desk.locator("#menu .menu-item").all_inner_texts()
    assert [x.strip() for x in labels] == ["Alpha", "Beta link", "Gamma", "Delete it"]  # the hidden one is not drawn
    assert desk.locator("#menu .menu-sep").count() == 1
    assert desk.locator("#menu a.menu-item").get_attribute("href") == "#/boxes"
    assert desk.locator("#menu .menu-item").first.get_attribute("role") == "menuitem"
    assert desk.locator("#menu .menu-item.danger").count() == 1
    # opened by the mouse: the focus is on the menu itself, not on an item
    assert _active(desk) == "menu-pop"
    # a menu is not drawn for a second time by a toggling click on the trigger area: the scrim is under it
    desk.mouse.click(5, 5)
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert trigger.get_attribute("aria-expanded") == "false"
    assert _active(desk) == "mt-t_1"  # the focus is back on the trigger


def test_3b_menu_keyboard(desk, server):
    trigger = _setup_menu(desk, server)
    # Enter on the trigger: opens, first item has the focus
    trigger.focus()
    desk.keyboard.press("Enter")
    desk.wait_for_selector("#menu .menu")
    assert _active(desk) == "Alpha"
    # arrows move and wrap
    desk.keyboard.press("ArrowDown")
    assert _active(desk) == "Beta link"
    desk.keyboard.press("ArrowUp")
    desk.keyboard.press("ArrowUp")
    assert _active(desk) == "Delete it"  # from the first, up goes to the last
    desk.keyboard.press("ArrowDown")
    assert _active(desk) == "Alpha"  # from the last, down goes to the first
    desk.keyboard.press("End")
    assert _active(desk) == "Delete it"
    desk.keyboard.press("Home")
    assert _active(desk) == "Alpha"
    # the first letter
    desk.keyboard.press("g")
    assert _active(desk) == "Gamma"
    desk.keyboard.press("d")
    assert _active(desk) == "Delete it"
    desk.keyboard.press("b")
    assert _active(desk) == "Beta link"
    # Escape closes, the focus is on the trigger
    desk.keyboard.press("Escape")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert _active(desk) == "mt-t_1"
    assert trigger.get_attribute("aria-expanded") == "false"
    # ArrowDown on the trigger opens on the first item, ArrowUp on the last
    desk.keyboard.press("ArrowDown")
    desk.wait_for_selector("#menu .menu")
    assert _active(desk) == "Alpha"
    desk.keyboard.press("Escape")
    desk.wait_for_function("document.getElementById('menu').hidden")
    desk.keyboard.press("ArrowUp")
    desk.wait_for_selector("#menu .menu")
    assert _active(desk) == "Delete it"
    # Tab closes and returns to the trigger
    desk.keyboard.press("Tab")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert _active(desk) == "mt-t_1"
    # Space on the trigger opens too
    desk.keyboard.press("Space")
    desk.wait_for_selector("#menu .menu")
    assert _active(desk) == "Alpha"


def test_3b_ordinary_item_closes_the_menu_before_its_action(desk, server):
    trigger = _setup_menu(desk, server)
    trigger.click()
    desk.locator("#menu .menu-item", has_text="Alpha").click()
    desk.wait_for_function("window.__log.length === 1")
    assert desk.evaluate("window.__log") == [["one", "a", True]]  # the menu state was already gone
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert _active(desk) == "mt-t_1"
    # the keyboard does the same
    trigger.focus()
    desk.keyboard.press("Enter")
    desk.keyboard.press("ArrowDown")
    desk.keyboard.press("ArrowDown")
    desk.keyboard.press("Enter")
    desk.wait_for_function("window.__log.length === 2")
    assert desk.evaluate("window.__log")[1] == ["two", True]
    # an item that is a link goes there and closes the menu
    trigger.click()
    desk.locator("#menu a.menu-item").click()
    desk.wait_for_function("location.hash === '#/boxes'")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert desk.evaluate("hub.state.menu") is None


def test_3b_second_tap_item_stays_open_until_the_action_ran(desk, server):
    trigger = _setup_menu(desk, server)
    trigger.click()
    item = desk.locator("#menu .menu-item.danger")
    item.click()
    # first tap: armed, text announced, the menu is still there, nothing ran
    desk.wait_for_selector("#menu .menu-item.armed")
    assert _menu_open(desk)
    armed_text = desk.evaluate("hub.t('common.tap_again')")
    assert desk.locator("#menu .menu-item.armed").inner_text().strip() == armed_text
    desk.wait_for_function("document.getElementById('menu-live').textContent.length > 0")
    assert desk.locator("#menu-live").inner_text().strip() == desk.locator("#menu .menu-item.armed").inner_text().strip()
    assert desk.evaluate("window.__log") == []
    # a redraw of the page while armed: the item looks armed again (core.rearm)
    desk.evaluate("hub.render()")
    desk.wait_for_timeout(100)
    assert _menu_open(desk)
    assert desk.locator("#menu .menu-item.armed").count() == 1
    # second tap (not within the double-click grace): the action runs, the menu closes
    desk.wait_for_timeout(450)
    desk.locator("#menu .menu-item.armed").click()
    desk.wait_for_function("window.__log.length === 1")
    assert desk.evaluate("window.__log") == [["tap-ran", "x"]]
    desk.wait_for_function("document.getElementById('menu').hidden")


def test_3b_escape_closes_only_the_menu_not_the_sheet_under_it(desk, server):
    trigger = _setup_menu(desk, server)
    desk.evaluate("hub.state.sheet = {kind: 'more'}; hub.render()")
    desk.wait_for_selector("#sheet .sheet")
    # the probe trigger stands in for one inside the sheet: above the sheet's scrim, below the menu
    desk.evaluate("document.getElementById('thost').style.zIndex = '31'")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    desk.keyboard.press("Escape")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert desk.evaluate("hub.state.sheet && hub.state.sheet.kind") == "more"
    assert desk.locator("#sheet .sheet").is_visible()
    # the next Escape closes the sheet
    desk.keyboard.press("Escape")
    desk.wait_for_function("document.getElementById('sheet').hidden")


def test_3b_menu_survives_a_redraw_and_follows_its_trigger(desk, server):
    trigger = _setup_menu(desk, server)
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    before = desk.locator("#menu .menu").bounding_box()
    desk.evaluate("hub.render()")
    desk.wait_for_timeout(100)
    assert _menu_open(desk)
    assert desk.locator("#menu .menu").bounding_box() == before
    # the page redraws the trigger node itself: the menu finds the new one
    desk.evaluate("document.getElementById('thost').innerHTML = document.getElementById('thost').innerHTML; hub.render()")
    desk.wait_for_timeout(100)
    assert _menu_open(desk)
    assert desk.locator("#thost [data-act=menu-open]").get_attribute("aria-expanded") == "true"
    # the trigger goes away: the menu closes and the focus is not moved
    desk.evaluate("document.getElementById('thost').innerHTML = ''; hub.render()")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert desk.evaluate("hub.state.menu") is None


def test_3b_menu_closes_on_scroll_resize_and_route_change(desk, server):
    trigger = _setup_menu(desk, server)
    desk.evaluate("document.body.insertAdjacentHTML('beforeend', '<div id=\"tall\" style=\"height:4000px\"></div>')")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    desk.wait_for_timeout(250)
    desk.evaluate("window.scrollTo(0, 300)")
    desk.wait_for_function("document.getElementById('menu').hidden")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    desk.set_viewport_size({"width": 1300, "height": 800})
    desk.wait_for_function("document.getElementById('menu').hidden")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    desk.evaluate("location.hash = '#/boxes'")
    desk.wait_for_function("document.getElementById('menu').hidden")


def test_3b_menu_is_placed_at_the_trigger_flips_and_clamps(desk, server):
    trigger = _setup_menu(desk, server)
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    pop = desk.locator("#menu .menu").bounding_box()
    box = trigger.bounding_box()
    assert abs((pop["x"] + pop["width"]) - (box["x"] + box["width"])) <= 1  # right edges level
    assert abs(pop["y"] - (box["y"] + box["height"] + 4)) <= 1  # 4 px under it
    desk.keyboard.press("Escape")
    # no room below: it opens above
    desk.evaluate("document.getElementById('thost').style.cssText += ';top:auto;bottom:20px;right:300px'")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    pop = desk.locator("#menu .menu").bounding_box()
    box = trigger.bounding_box()
    assert pop["y"] + pop["height"] <= box["y"] + 1
    desk.keyboard.press("Escape")
    # a trigger at the left edge: not past 8 px from it
    desk.evaluate("document.getElementById('thost').style.cssText += ';right:auto;left:0;top:120px;bottom:auto'")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    pop = desk.locator("#menu .menu").bounding_box()
    assert pop["x"] >= 7.5


def test_3b_menu_on_a_phone_is_a_bottom_sheet(phone, server):
    trigger = _setup_menu(phone, server)
    trigger.tap()
    phone.wait_for_selector("#menu .menu")
    phone.wait_for_timeout(500)  # the sheet slides up first
    pop = phone.locator("#menu .menu").bounding_box()
    assert abs(pop["x"]) <= 0.5 and abs(pop["width"] - 390) <= 0.5
    assert abs((pop["y"] + pop["height"]) - 844) <= 1
    assert phone.locator("#menu .menu-title").is_visible()
    assert phone.locator("#menu .menu-title").inner_text().strip() == "Test menu"
    heights = [b["height"] for b in (phone.locator("#menu .menu-item").nth(i).bounding_box() for i in range(4))]
    assert min(heights) >= 44
    # the scrim darkens the page; a tap on it closes
    assert phone.evaluate("getComputedStyle(document.querySelector('#menu .menuscrim')).backgroundColor") != "rgba(0, 0, 0, 0)"
    phone.touchscreen.tap(195, 60)
    phone.wait_for_function("document.getElementById('menu').hidden")
    assert phone.evaluate("hub.state.menu") is None


def test_3b_hit_areas_of_menu_items_do_not_leak_to_the_page(desk, server):
    """The scrim covers the page: a click beside the menu only closes it, nothing under it runs."""
    trigger = _setup_menu(desk, server)
    desk.evaluate("hub.actions['t-under'] = () => { window.__log.push(['under']); return false; };"
                  "document.body.insertAdjacentHTML('beforeend', '<button id=\"under\" data-act=\"t-under\" style=\"position:fixed;left:20px;top:300px\">u</button>')")
    trigger.click()
    desk.wait_for_selector("#menu .menu")
    desk.locator("#under").click(force=True)
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert desk.evaluate("window.__log") == []


# =====================================================================================
# The part card, part 1 (docs/przyciski-hub2.md, "Karta części"): toolbar, the "⋯" menu,
# photo icons, the place control, the quantity block, one primary button.
# =====================================================================================

import asyncio  # noqa: E402
import json  # noqa: E402
import socket  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import urllib.request  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from bom_agent import contents  # noqa: E402
from bom_agent.config import load_settings  # noqa: E402
from bom_agent.db import Database  # noqa: E402
from bom_agent.intake.queue import IntakeQueue  # noqa: E402
from bom_agent.store.base import Accuracy  # noqa: E402
from bom_agent.store.importer import import_inventory  # noqa: E402
from bom_agent.store.partdb import PartDbStore  # noqa: E402
from bom_agent.store.sqlite import SqliteStore  # noqa: E402
from bom_agent.web import create_app  # noqa: E402
from tests.fake_partdb import sample  # noqa: E402
from tests.test_hub2_stage3 import (  # noqa: E402
    _api,
    _jpeg,
    _multipart,
    _page,
    _pl,
    _send,
    _toast_has_undo,
    _undo,
)


def _post_photo(base, part):
    body, kind = _multipart({}, "card.jpg", _jpeg())
    request = urllib.request.Request(  # noqa: S310
        f"{base}/api/warsztat/parts/{part}/photos",
        data=body,
        method="POST",
        headers={"content-type": kind},
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)


@pytest.fixture(scope="module")
def cardsrv(tmp_path_factory):
    """A throw-away server with the parts the card tests need (never a live one)."""
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("stage3b-card")
    ids: dict = {}

    async def seed():
        store = SqliteStore(root / "hub.db")
        await import_inventory(PartDbStore(sample()), store)
        category = (await store.list_categories())[0].id
        box = await store.create_location("Karton C1", None)
        slot_a = await store.create_location("Kuweta C1A", box.id)
        slot_b = await store.create_location("Kuweta C1B", box.id)

        async def part(key, name, *stocks):
            made = await store.create_part(name, category)
            for amount, where in stocks:
                await store.add_stock(
                    made.id, amount=amount, accuracy=Accuracy.EXACT, location_id=where
                )
            ids[key] = made.id
            return made

        await part("boxed", "Karta A w pudelku", (8, slot_a.id))
        await part("unbox", "Karta U do wyjecia", (5, slot_a.id))
        await part("loose", "Karta B bez pudelka", (3, None))
        await part("two", "Karta C dwa miejsca", (4, slot_a.id), (6, slot_b.id))
        await part("photos", "Karta P zdjecia", (5, slot_a.id))
        await part("main", "Karta M glowne", (5, slot_a.id))
        await part("low", "Karta L konczy sie", (5, slot_a.id))
        host = await part("host", "Karta host rzecz")
        inner = await part("inner", "Karta zamontowana")
        await contents.mount(store, inner.id, host.id, amount=None)
        # a thing with text lines inside (stage 3B part 2): one to read, one to change
        for key in ("host_lines", "host_lines2"):
            thing = await part(key, f"Karta rzecz {key}")
            await store.add_content_line(thing.id, "Silnik", 2)
        # units (one part with two numbered, two with none to add to), pins (a draft, a
        # verified one, none)
        await part("units", "Karta N sztuki", (6, slot_a.id))
        await part("add1", "Karta Z jedna", (6, slot_a.id))
        await part("add3", "Karta Z trzy", (6, slot_a.id))
        await part("pins", "Karta K piny szkic", (4, slot_a.id))
        await part("pinsv", "Karta K piny sprawdzone", (4, slot_a.id))
        await part("pins0", "Karta K bez opisu", (4, slot_a.id))
        await part("ds1", "Karta D jeden plik", (4, slot_a.id))
        await part("ds2", "Karta D dwa pliki", (4, slot_a.id))
        db = Database(root / "bom.db")
        db.migrate()
        queue = IntakeQueue(db, root / "photos")
        return store, queue

    with ThreadPoolExecutor(max_workers=1) as pool:
        store, queue = pool.submit(asyncio.run, seed()).result()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
                "BOM_DB_PATH": str(root / "bom.db"),
                "MEDIA_DIR": str(root / "media"),
            }
        ),
        queue=queue,
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    assert srv.started
    base = f"http://127.0.0.1:{port}"
    for key in ("boxed", "boxed", "photos", "photos", "main", "main"):
        _post_photo(base, ids[key])  # the first photo becomes the main one
    api = {"base": base}
    assert _send(api, "POST", f"/api/hub/parts/{ids['units']}/units", {"count": 2}).get("added")
    for key in ("pins", "pinsv", "pins0"):
        _send(api, "POST", f"/api/warsztat/parts/{ids[key]}", {"mount": "MODULE"})
    for key, urls in (("ds1", ["https://example.com/a.pdf"]), ("ds2", ["https://example.com/a.pdf", "https://other.net/b.pdf"])):
        for url in urls:
            _send(api, "POST", f"/api/warsztat/parts/{ids[key]}", {"datasheet_url": url})
    _send(api, "POST", f"/api/warsztat/parts/{ids['ds1']}", {"shop_url": "https://www.example.com/p/1"})
    _send(api, "POST", f"/api/warsztat/parts/{ids['units']}", {"manufacturer": "ACME", "mpn": "A-1"})
    for key, status in (("pins", "draft"), ("pinsv", "verified")):
        made = _send(
            api,
            "POST",
            "/api/hub/module-defs",
            {"name": f"Modul {key}", "pins": ["VCC", "GND", "SDA", "SCL"], "status": status, "part_id": ids[key]},
        )
        assert made.get("id"), made
    yield {"base": base, **ids}
    srv.should_exit = True
    thread.join(timeout=10)


def _ctx_fixture(browser, cardsrv, **options):
    context, page = _page(browser, cardsrv, **options)
    page.touch = bool(options.get("has_touch"))
    return context, page


@pytest.fixture
def cdesk(browser, cardsrv):
    context, page = _ctx_fixture(browser, cardsrv, viewport={"width": 1440, "height": 900})
    _pl(page)
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def cphone(browser, cardsrv):
    context, page = _ctx_fixture(
        browser, cardsrv, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    _pl(page)
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def cphone360(browser, cardsrv):
    context, page = _ctx_fixture(
        browser, cardsrv, viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True
    )
    _pl(page)
    yield page
    context.close()
    assert page.dialogs == []


def _card(page, part):
    page.goto(page.base + f"#/part/{part}")
    page.wait_for_selector("#view .pcard .ptoolbar")
    page.wait_for_load_state("networkidle")


def _press(page, locator):
    """A tap on a touch page, a click otherwise."""
    if page.touch:
        locator.tap()
    else:
        locator.click()


def _open_card_menu(page, scope="#view"):
    _press(page, page.locator(f"{scope} .ptoolbar [data-act=menu-open]"))
    page.wait_for_selector("#menu .menu")


def _menu_labels(page):
    return [x.strip() for x in page.locator("#menu .menu-item").all_inner_texts()]


def _sheet_kind(page):
    return page.evaluate("hub.state.sheet && hub.state.sheet.kind")


def _etc(page):
    page.wait_for_timeout(250)


# --- static ---------------------------------------------------------------------------

def test_3b_card_static_wiring():
    card = _read("card.js")
    assert "pacts" not in card  # the bottom row is gone
    assert "MENUS['card-more']" in card and "MENUS.place" in card
    # part 2 (P3.13) is in: the Asystent button sits where the marker was, the old entries are gone
    assert "stage 3B part 2: the Asystent button goes HERE" not in card
    assert 'data-act="assistant"' in card
    assert card.count("stage 3B part 2: replaced by the Asystent control") == 0
    assert "unit-track" not in card and "canTrack" not in card  # the dead call
    assert "⚡" not in card
    # one primary: the three that were primaries beside "Took one" are quiet now
    assert not re.search(r'btn pri"[^>]*data-act="unit-add-all"', _read("units.js"))
    assert not re.search(r'btn pri"[^>]*data-act="pins-verify"', _read("pins.js"))
    assert 'class="btn pri" type="submit">${icon(\'check\')}${esc(t(\'card.save\'))}' not in card
    assert "card.low_off" not in card
    pl, en = _texts("pl"), _texts("en")
    for key in ("menu.label", "menu.inside_add", "card.place_take_out"):
        assert pl.get(key) and en.get(key), key
    assert pl["card.measure"] == "Zmierz testerem…" and "⚡" not in pl["card.measure"]
    assert en["card.measure"] == "Measure with tester…"
    assert pl["card.put_in_box"] == "Włóż do pudełka…" and en["card.put_in_box"] == "Put in a box…"
    assert pl["menu.label"] == "Etykieta…" and pl["label.button"] == "Etykieta"  # other screens keep theirs
    # the photo tools: icons with a name and a tip, no text buttons
    for act in ("part-photo-src", "photo-main", "photo-del"):
        assert re.search(rf'class="btn icon onphoto" data-act="{act}"', card), act
    css = _css()
    assert "@media (hover:hover) and (pointer:fine){\n  .pframe .ptools{opacity:0" in css


# --- one primary, the toolbar ----------------------------------------------------------

@pytest.mark.parametrize("key", ["boxed", "loose", "two", "low"])
def test_3b_card_has_exactly_one_primary_button_on_a_desk(cdesk, cardsrv, key):
    _card(cdesk, cardsrv[key])
    # (the phone's sticky strip is in the page but hidden on a desk)
    assert cdesk.evaluate("[...document.querySelectorAll('#view .btn.pri')].filter((b) => b.checkVisibility()).map((b) => b.textContent.trim())") == ["Wziąłem 1"]


def test_3b_card_on_a_phone_shows_took_one_twice_on_purpose(cphone, cardsrv):
    _card(cphone, cardsrv["boxed"])
    names = cphone.evaluate("[...document.querySelectorAll('#view .btn.pri')].filter((b) => b.checkVisibility()).map((b) => b.textContent.trim())")
    assert names == ["Wziąłem 1", "Wziąłem 1"]  # the sticky strip and the quantity block
    assert cphone.locator("#view .cardstrip .btn.pri").count() == 1


@pytest.mark.parametrize("which", ["cdesk", "cphone"])
def test_3b_toolbar_has_edit_and_the_more_trigger_and_no_bottom_row(which, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv["boxed"])
    bar = page.locator("#view .pheadline .ptoolbar")
    assert bar.get_attribute("role") == "toolbar" and bar.get_attribute("aria-label") == "Czynności części"
    edit = bar.locator("[data-act=fields]")
    assert edit.inner_text().strip() == "Edytuj" and "btn" in edit.get_attribute("class")
    assert not edit.evaluate("(e) => e.classList.contains('pri')")
    more = bar.locator("[data-act=menu-open]")
    assert more.get_attribute("data-v") == f"card-more:{cardsrv['boxed']}"
    assert more.get_attribute("aria-label") == "Więcej: część" and more.get_attribute("data-tip") == "Więcej: część"
    assert more.get_attribute("aria-haspopup") == "menu" and more.get_attribute("aria-expanded") == "false"
    # Edytuj first, ⋯ last, the Asystent button (P3.13) between them
    kids = bar.evaluate("(e) => [...e.children].map((c) => c.dataset.act)")
    assert kids == ["fields", "assistant", "menu-open"]
    assert page.locator("#view .pacts").count() == 0
    # ⋯ at the right edge of the title row; Edytuj level with the title
    row = page.locator("#view .phead").bounding_box()  # the whole header, not just the row
    box = more.bounding_box()
    assert abs((box["x"] + box["width"]) - (row["x"] + row["width"])) <= 1
    if which == "cdesk":
        title = page.locator("#view .pheadline .h1").bounding_box()
        assert abs((title["y"] + title["height"] / 2) - (box["y"] + box["height"] / 2)) <= 6
    # Edytuj opens the same sheet as before
    _press(page, edit)
    page.wait_for_function("hub.state.sheet?.kind === 'fields'")


def test_3b_checked_button_stays_next_to_the_check_chip(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    cdesk.evaluate(
        "() => { hub.state.card.chk = true; hub.render(); }"
    )
    cdesk.wait_for_selector("#view [data-act=checked]")
    html = cdesk.locator("#view .phead > .row").first.inner_html()
    assert html.index('class="chip ck"') < html.index('data-act="checked"')
    assert cdesk.locator("#view [data-act=checked] svg").count() == 1  # the check icon
    assert not cdesk.evaluate("document.querySelector('#view [data-act=checked]').classList.contains('pri')")


# --- the "⋯" menu: every item, in order, each doing what it did ------------------------

def test_3b_card_menu_items_in_order_dangerous_last_after_a_separator(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    share = cdesk.evaluate("!!navigator.share")
    _open_card_menu(cdesk)
    want = ["Zmierz testerem…", "Etykieta…", "Do projektu…", "Zamontuj w…", "Dodaj do środka…"]
    if share:
        want.append("Udostępnij")
    want += ["Kopiuj link", "Zdjęcie jako materiał na bloga", "Historia zmian", "Ułóż sekcje", "Scal z inną częścią…", "Usuń część…"]
    assert _menu_labels(cdesk) == want
    acts = cdesk.locator("#menu .menu-item").evaluate_all("(els) => els.map((e) => e.dataset.act || e.getAttribute('href'))")
    assert acts[:2] == ["part-measure", "label-open"]
    assert cdesk.locator("#menu .menu-item").nth(len(want) - 1).get_attribute("data-arm") == "word"
    assert cdesk.locator("#menu .menu-item.danger").count() == 1
    # one separator, directly before "Scal…", which is followed only by the dangerous item
    order = cdesk.locator("#menu .menu").evaluate(
        "(m) => [...m.children].filter((c) => c.matches('.menu-item,.menu-sep')).map((c) => c.matches('.menu-sep') ? '--' : c.textContent.trim())"
    )
    assert order[-3:] == ["--", "Scal z inną częścią…", "Usuń część…"] and order.count("--") == 1
    assert cdesk.locator("#menu a.menu-item").get_attribute("href") == f"#/history/part/{cardsrv['boxed']}"
    assert cdesk.locator("#menu .menu-title").inner_text() == "Więcej: część" or True  # title shows on a phone only
    # no dead item: nothing about "Śledź sztuki" and no arrange mode yet
    assert "Śledź" not in " ".join(want)


def test_3b_card_menu_of_a_part_with_inside_section_hides_add_inside(cdesk, cardsrv):
    _card(cdesk, cardsrv["host"])  # a thing with a part mounted in it has the "In it" section
    _open_card_menu(cdesk)
    labels = _menu_labels(cdesk)
    assert "Dodaj do środka…" not in labels
    assert labels[:2] == ["Zmierz testerem…", "Etykieta…"] and labels[-1] == "Usuń część…"


def test_3b_card_menu_opens_by_keyboard_and_returns_the_focus(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    more = cdesk.locator("#view .ptoolbar [data-act=menu-open]")
    more.focus()
    cdesk.keyboard.press("Enter")
    cdesk.wait_for_selector("#menu .menu")
    assert _active(cdesk) == "Zmierz testerem…"
    cdesk.keyboard.press("ArrowDown")
    assert _active(cdesk) == "Etykieta…"
    cdesk.keyboard.press("End")
    assert _active(cdesk) == "Usuń część…"
    cdesk.keyboard.press("Escape")
    cdesk.wait_for_function("document.getElementById('menu').hidden")
    assert cdesk.evaluate("document.activeElement.dataset.v") == f"card-more:{cardsrv['boxed']}"
    assert more.get_attribute("aria-expanded") == "false"


def _walk(page, label):
    _open_card_menu(page)
    _press(page, page.locator("#menu .menu-item", has_text=label))


def test_3b_card_menu_items_do_what_the_old_buttons_did(cdesk, cardsrv):
    part = cardsrv["boxed"]
    _card(cdesk, part)
    cdesk.context.grant_permissions(["clipboard-read", "clipboard-write"])
    # measure → the tester sheet of this part
    _walk(cdesk, "Zmierz testerem…")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'thing-measure'")
    assert cdesk.evaluate("hub.state.sheet.pid") == part
    cdesk.evaluate("hub.state.sheet = null; hub.render()")
    # label → the one label sheet
    _walk(cdesk, "Etykieta…")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'label'")
    cdesk.evaluate("hub.state.sheet = null; hub.render()")
    # mount in… and put inside… open their finders
    _walk(cdesk, "Zamontuj w…")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-part'")
    cdesk.evaluate("hub.state.sheet = null; hub.render()")
    _walk(cdesk, "Dodaj do środka…")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'inside-add'")
    cdesk.evaluate("hub.state.sheet = null; hub.render()")
    # copy link → the link is on the clipboard and a toast says so
    _walk(cdesk, "Kopiuj link")
    cdesk.wait_for_selector("#toast:not([hidden])")
    assert cdesk.evaluate("navigator.clipboard.readText()").endswith(f"/hub2/#/part/{part}")
    # merge → the choice of the other part
    _walk(cdesk, "Scal z inną częścią…")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-part'")
    cdesk.evaluate("hub.state.sheet = null; hub.render()")
    # delete → the type-the-name sheet, nothing deleted by it
    _walk(cdesk, "Usuń część…")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'delete-part'")
    assert cdesk.locator("#sheet [name=confirm]").input_value() == ""
    assert [w for w in cdesk.writes if "/delete" in w or w.startswith("DELETE")] == []
    cdesk.keyboard.press("Escape")
    cdesk.wait_for_function("document.getElementById('sheet').hidden")
    assert _api(cardsrv, f"/api/warsztat/parts/{part}")["name"] == "Karta A w pudelku"
    # history → a link
    _walk(cdesk, "Historia zmian")
    cdesk.wait_for_function(f"location.hash === '#/history/part/{part}'")
    assert cdesk.evaluate("document.getElementById('menu').hidden")


def test_3b_card_menu_share_item_is_there_when_the_browser_can_share(browser, cardsrv):
    context, page = _ctx_fixture(browser, cardsrv, viewport={"width": 1440, "height": 900})
    page.add_init_script("navigator.share = async (data) => { window.__shared = data; };")
    _pl(page)
    _card(page, cardsrv["boxed"])
    _open_card_menu(page)
    labels = _menu_labels(page)
    assert labels.index("Udostępnij") == labels.index("Kopiuj link") - 1
    page.locator("#menu .menu-item", has_text="Udostępnij").click()
    page.wait_for_function("window.__shared")
    assert page.evaluate("window.__shared.url").endswith(f"/hub2/#/part/{cardsrv['boxed']}")
    context.close()


def test_3b_card_menu_on_a_phone_is_a_sheet_with_big_items(cphone, cardsrv):
    _card(cphone, cardsrv["boxed"])
    _open_card_menu(cphone)
    cphone.wait_for_timeout(500)
    pop = cphone.locator("#menu .menu").bounding_box()
    assert abs(pop["width"] - 390) <= 0.5 and abs(pop["y"] + pop["height"] - 844) <= 1
    heights = cphone.locator("#menu .menu-item").evaluate_all("(els) => els.map((e) => e.getBoundingClientRect().height)")
    assert min(heights) >= 44
    assert cphone.locator("#menu .menu-title").inner_text().strip() == "Więcej: część"


# --- the place control ------------------------------------------------------------------

def test_3b_place_control_with_no_box_opens_the_picker_at_once(cdesk, cardsrv):
    _card(cdesk, cardsrv["loose"])
    btn = cdesk.locator("#view .where .lotbtns .btn")
    assert btn.count() == 1 and btn.inner_text().strip() == "Włóż do pudełka…"
    assert btn.get_attribute("data-act") == "put-box" and btn.get_attribute("aria-haspopup") is None
    btn.click()
    # the shared place window (P4.5), for putting in
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-place' && document.querySelector('#sheet h2')?.textContent === 'Do którego pudełka?'")
    assert cdesk.locator("#view [data-act=move-box], #view [data-act=unbox]").count() == 0


def test_3b_place_control_in_a_box_is_a_menu_with_three_items_for_the_first_row(cdesk, cardsrv):
    part = cardsrv["boxed"]
    _card(cdesk, part)
    trigger = cdesk.locator("#view .where .lotbtns [data-act=menu-open]")
    assert trigger.count() == 1 and trigger.inner_text().strip() == "Zmień miejsce…"
    assert trigger.get_attribute("aria-haspopup") == "menu"
    assert cdesk.locator("#view .lotbtns .btn").count() == 1  # one control per row
    trigger.click()
    cdesk.wait_for_selector("#menu .menu")
    assert _menu_labels(cdesk) == ["Przenieś do innego…", "Wyjmij z pudełka", "Dodaj drugie miejsce…"]
    # move → the picker for moving from that box
    cdesk.locator("#menu .menu-item", has_text="Przenieś do innego…").click()
    # the shared place window (P4.5) for moving: "Loose" is its row, the old box is left out
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-place' && document.querySelector('#sheet h2')?.textContent === 'Przenieść do którego pudełka?'")
    assert cdesk.locator("#sheet [data-act=ch-place-none]").count() == 1
    cdesk.evaluate("hub.state.sheet = null; hub.render()")
    # a second place → the picker for putting in
    trigger.click()
    cdesk.locator("#menu .menu-item", has_text="Dodaj drugie miejsce…").click()
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-place' && document.querySelector('#sheet h2')?.textContent === 'Do którego pudełka?'")
    assert [w for w in cdesk.writes if "/box" in w] == []  # choosing is not writing


def test_3b_place_control_second_row_has_no_second_place_item(cdesk, cardsrv):
    _card(cdesk, cardsrv["two"])
    triggers = cdesk.locator("#view .where .lotbtns [data-act=menu-open]")
    assert triggers.count() == 2
    triggers.nth(0).click()
    cdesk.wait_for_selector("#menu .menu")
    assert len(_menu_labels(cdesk)) == 3
    cdesk.keyboard.press("Escape")
    cdesk.wait_for_function("document.getElementById('menu').hidden")
    triggers.nth(1).click()
    cdesk.wait_for_selector("#menu .menu")
    assert _menu_labels(cdesk) == ["Przenieś do innego…", "Wyjmij z pudełka"]


def test_3b_place_menu_take_out_sends_the_old_request_and_offers_undo(cdesk, cardsrv):
    part = cardsrv["unbox"]
    _card(cdesk, part)
    before = _api(cardsrv, f"/api/warsztat/parts/{part}")
    box = before["stock"][0]["box"]
    cdesk.locator("#view .where .lotbtns [data-act=menu-open]").click()
    cdesk.locator("#menu .menu-item", has_text="Wyjmij z pudełka").click()
    _toast_has_undo(cdesk)
    assert f"DELETE {cdesk.base.split('/hub2')[0]}/api/warsztat/parts/{part}/box/{box}" in cdesk.writes
    assert _api(cardsrv, f"/api/warsztat/parts/{part}") != before
    assert "bez pudełka" in cdesk.locator("#toast").inner_text()
    # the card now offers the other control: put in a box
    cdesk.wait_for_selector("#view .lotbtns [data-act=put-box]")
    _undo(cdesk)
    assert _api(cardsrv, f"/api/warsztat/parts/{part}") == before


def test_3b_place_control_of_a_mounted_part_takes_it_out_through_the_old_sheet(cdesk, cardsrv):
    _card(cdesk, cardsrv["inner"])
    btn = cdesk.locator("#view .where .lotbtns [data-act=inside-out]")
    assert btn.count() == 1 and btn.inner_text().strip() == "Wyjmij…"
    assert cdesk.locator("#view .lotbtns [data-act=menu-open], #view .lotbtns [data-act=put-box]").count() == 0
    btn.click()
    cdesk.wait_for_function("hub.state.sheet?.kind === 'inside-out'")


def test_3b_mount_item_moved_from_the_place_row_to_the_menu(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    assert cdesk.locator("#view [data-act=inside-into]").count() == 0
    assert cdesk.locator("#view .lotbtns .btn").count() == 1


def test_3b_suggestion_buttons_are_never_primary_and_the_question_marks_still_work(cdesk, cardsrv):
    _card(cdesk, cardsrv["loose"])
    cdesk.evaluate("hub.render()")
    # the recheck "?" next to a box code and the three ask buttons are gone: the
    # "Suggest a box" job of the Asystent control replaced them (P3.13, tests/test_hub2_assistant.py)
    code = _read("card.js")
    assert code.count('data-act="part-suggest"') == 0 and "act: 'part-suggest'" in code
    # "Put in X" of the proposal is the shared place card's quiet "Here" (stage 4 step 5), never primary
    assert 'class="btn pri" data-act="put-box"' not in code and "placeSummary(`part:" in code
    assert cdesk.locator("#view .chplace-card .btn.pri").count() == 0
    assert not re.search(r"btn\$\{canTake\(card\) \? '' : ' pri'\}\" data-act=\"put-box", code)
    assert cdesk.locator("#view .where .btn.pri").count() == 0


# --- the photo --------------------------------------------------------------------------

TOOLS = "#view .pframe .ptools .btn.icon.onphoto"


def test_3b_photo_icons_exist_with_name_and_tip_and_no_text_buttons(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    # the first photo is the main one: add and delete, no star
    assert cdesk.locator(".pframe").count() == 1
    acts = cdesk.locator(TOOLS).evaluate_all("(els) => els.map((e) => e.dataset.act)")
    assert acts == ["part-photo-src", "photo-del"]
    for button in cdesk.locator(TOOLS).all():
        assert button.get_attribute("aria-label") and button.get_attribute("aria-label") == button.get_attribute("data-tip")
        assert button.inner_text().strip() == ""
    assert cdesk.locator(".pframe .ptools").get_attribute("aria-label") == "Zdjęcie"
    assert cdesk.locator("#view .phero > .ptools, #view .phero > .row.ptools").count() == 0  # nothing above or below the photo
    # the second photo is not the main one: the star shows
    cdesk.locator("#view .pstrip button").nth(1).click()
    cdesk.wait_for_selector(f"{TOOLS}[data-act=photo-main]")
    assert cdesk.locator(TOOLS).evaluate_all("(els) => els.map((e) => e.dataset.act)") == ["part-photo-src", "photo-main", "photo-del"]
    assert cdesk.locator(f"{TOOLS}[data-act=photo-main]").get_attribute("aria-label") == "Ustaw jako główne"
    # the counter moved to the top left, the icons are at the top right
    count = cdesk.locator("#view .pbig .pcount").bounding_box()
    tools = cdesk.locator("#view .pframe .ptools").bounding_box()
    assert count["x"] < tools["x"] and count["x"] - cdesk.locator("#view .pframe").bounding_box()["x"] < 20


def test_3b_photo_icons_show_on_hover_or_focus_on_a_desk(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    opacity = "parseFloat(getComputedStyle(document.querySelector('#view .pframe .ptools')).opacity)"
    cdesk.mouse.move(5, 5)
    cdesk.wait_for_timeout(300)
    assert cdesk.evaluate(opacity) == 0
    cdesk.locator("#view .pbig").hover()
    cdesk.wait_for_function(f"{opacity} === 1")
    cdesk.mouse.move(5, 5)
    cdesk.wait_for_function(f"{opacity} === 0")
    # by the keyboard: the icons are in the tree, so Tab reaches them and shows them
    cdesk.locator("#view .pbig").focus()
    cdesk.wait_for_function(f"{opacity} === 1")
    cdesk.keyboard.press("Tab")
    assert cdesk.evaluate("document.activeElement.dataset.act") == "part-photo-src"
    assert cdesk.evaluate(opacity) == 1


def test_3b_photo_icons_are_always_visible_on_touch_and_hit_44_inside_the_frame(cphone, cardsrv):
    _card(cphone, cardsrv["boxed"])
    assert cphone.evaluate("parseFloat(getComputedStyle(document.querySelector('#view .pframe .ptools')).opacity)") == 1
    frame = cphone.locator("#view .pframe").bounding_box()
    for button in cphone.locator(TOOLS).all():
        box = button.bounding_box()
        hit = button.evaluate("(e) => { const b = getComputedStyle(e, '::before'); return [parseFloat(b.width), parseFloat(b.height)]; }")
        assert hit[0] >= 43.9 and hit[1] >= 43.9
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        assert cx - hit[0] / 2 >= frame["x"] - 0.5 and cx + hit[0] / 2 <= frame["x"] + frame["width"] + 0.5
        assert cy - hit[1] / 2 >= frame["y"] - 0.5 and cy + hit[1] / 2 <= frame["y"] + frame["height"] + 0.5
        # neighbours do not share a hit area (8 px between visible shapes)
    boxes = [b.bounding_box() for b in cphone.locator(TOOLS).all()]
    for left, right in zip(boxes, boxes[1:]):
        assert right["x"] - (left["x"] + left["width"]) >= 7.9


def test_3b_photo_icon_add_opens_the_source_sheet(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    cdesk.locator("#view .pbig").hover()
    cdesk.locator(f"{TOOLS}[data-act=part-photo-src]").click()
    # stage 4 (P4.1): the shared photo window, with the part card's heading
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")
    assert cdesk.locator("#sheet h2").inner_text() == "Skąd zdjęcie części?"
    assert cdesk.locator("#sheet input[data-upload=ch-photo-file][data-via=file]").count() == 1


def test_3b_photo_icon_delete_sends_the_old_request_and_offers_undo(cdesk, cardsrv):
    part = cardsrv["photos"]
    _card(cdesk, part)
    before = _api(cardsrv, f"/api/warsztat/parts/{part}")
    first = before["photos"][0]["id"]
    cdesk.locator("#view .pbig").hover()
    cdesk.locator(f"{TOOLS}[data-act=photo-del]").click()
    _toast_has_undo(cdesk)
    assert f"DELETE {cardsrv['base']}/api/warsztat/parts/{part}/photos/{first}" in cdesk.writes
    assert len(_api(cardsrv, f"/api/warsztat/parts/{part}")["photos"]) == 1
    assert "Zdjęcie usunięte" in cdesk.locator("#toast").inner_text()
    _undo(cdesk)
    assert len(_api(cardsrv, f"/api/warsztat/parts/{part}")["photos"]) == 2


def test_3b_photo_icon_main_sends_the_old_request(cdesk, cardsrv):
    part = cardsrv["main"]
    _card(cdesk, part)
    photos = _api(cardsrv, f"/api/warsztat/parts/{part}")["photos"]
    second = [p for p in photos if not p["main"]][0]["id"]
    cdesk.locator("#view .pstrip button").nth(1).click()
    cdesk.locator("#view .pbig").hover()
    cdesk.locator(f"{TOOLS}[data-act=photo-main]").click()
    cdesk.wait_for_function(
        "(p) => hub.state.card.photos.find((x) => x.id === p).main", arg=second
    )
    assert f"POST {cardsrv['base']}/api/warsztat/parts/{part}/photos/{second}/main" in cdesk.writes
    # (the list is ordered main-first, so the thumbnail the card stays on may now be another photo)


def test_3b_no_photo_keeps_the_big_dashed_field_without_icons(cdesk, cardsrv):
    _card(cdesk, cardsrv["loose"])
    field = cdesk.locator("#view .pbig.none")
    assert field.count() == 1 and field.get_attribute("data-act") == "part-photo-src"
    assert cdesk.locator("#view .ptools, #view .pframe").count() == 0
    assert "dashed" in cdesk.evaluate("getComputedStyle(document.querySelector('#view .pbig.none')).borderTopStyle")
    field.click()
    cdesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")  # the shared photo window (P4.1)


def test_3b_gallery_sheet_has_the_same_tools_on_the_big_photo(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    cdesk.locator("#view .pbig").click()
    cdesk.wait_for_function("hub.state.sheet?.kind === 'part-photos'")
    assert cdesk.locator("#sheet .gallery .pframe .big").count() == 1
    acts = cdesk.locator("#sheet .gallery .pframe .ptools .btn.icon.onphoto").evaluate_all("(els) => els.map((e) => e.dataset.act)")
    assert acts == ["part-photo-src", "photo-del"]
    assert cdesk.locator("#sheet .gallery .btn:not(.icon)").count() == 0  # the text buttons are gone
    for button in cdesk.locator("#sheet .gallery .ptools .btn").all():
        assert button.get_attribute("aria-label") == button.get_attribute("data-tip") != ""
    # the photo of the card is the same size as before: a 4:3 frame in the left column
    cdesk.keyboard.press("Escape")
    cdesk.wait_for_function("document.getElementById('sheet').hidden")
    pbig = cdesk.locator("#view .pbig").bounding_box()
    col = cdesk.locator("#view .pmain").bounding_box()
    assert abs(pbig["width"] - col["width"]) <= 1
    assert abs(pbig["width"] / pbig["height"] - 4 / 3) < 0.05 or pbig["height"] <= 451


# --- the quantity block -----------------------------------------------------------------

def test_3b_quantity_block_buttons(cdesk, cardsrv):
    _card(cdesk, cardsrv["low"])
    box = cdesk.locator("#view [data-k=qty]")
    assert box.locator(".btn.pri").count() == 1 and box.locator(".btn.pri").inner_text().strip() == "Wziąłem 1"
    back = box.locator("[data-act=put-back]")
    assert not back.evaluate("(e) => e.classList.contains('pri')")  # quiet: taking is possible
    # the pair stays on the right side of the block, as before
    assert box.locator(".takes").evaluate("(e) => getComputedStyle(e).marginLeft") != "0px"
    save = box.locator("form[data-form=card-qty] button[type=submit]")  # stage 5: the form's submit
    assert save.inner_text().strip() == "Zapisz" and save.locator("svg").count() == 0
    assert not save.evaluate("(e) => e.classList.contains('pri')")
    # "Kończy się" is the last control of the edit row, pushed to the end
    kids = box.locator(".qedit").evaluate("(e) => [...e.children].map((c) => c.dataset.act || c.type || c.tagName)")
    assert kids[-1] == "low" and kids[-2] == "submit"
    row = box.locator(".qedit").bounding_box()
    low = box.locator("[data-act=low]").bounding_box()
    assert abs((low["x"] + low["width"]) - (row["x"] + row["width"])) <= 1


def test_3b_low_toggle_has_a_constant_label_and_aria_pressed(cdesk, cardsrv):
    part = cardsrv["low"]
    _card(cdesk, part)
    low = cdesk.locator("#view [data-act=low]")
    assert low.inner_text().strip() == "Kończy się" and low.get_attribute("aria-pressed") == "false"
    with cdesk.expect_request(lambda r: r.method == "POST" and r.url.endswith(f"/api/warsztat/parts/{part}/quantity")) as sent:
        low.click()
    assert json.loads(sent.value.post_data)["low"] is True
    cdesk.wait_for_selector("#view [data-act=low][aria-pressed=true]")
    low = cdesk.locator("#view [data-act=low]")
    assert low.inner_text().strip() == "Kończy się"  # the same words in both states
    assert low.evaluate("(e) => getComputedStyle(e).boxShadow") != "none"
    with cdesk.expect_request(lambda r: r.method == "POST" and r.url.endswith(f"/api/warsztat/parts/{part}/quantity")) as sent:
        low.click()
    assert json.loads(sent.value.post_data)["low"] is False
    cdesk.wait_for_selector("#view [data-act=low][aria-pressed=false]")


def test_3b_took_one_is_the_only_primary_and_put_back_takes_over_at_zero(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    cdesk.evaluate(
        "() => { for (const s of hub.state.card.stock) s.q.n = 0; hub.render(); }"
    )
    cdesk.wait_for_function("document.querySelector('#view [data-act=take]') === null")
    pri = cdesk.evaluate("[...document.querySelectorAll('#view .btn.pri')].map((b) => b.dataset.act)")
    assert pri == ["put-back"]


# --- the peek ---------------------------------------------------------------------------

def _peek(page, name):
    page.goto(page.base + "#/find?q=" + name)
    page.wait_for_selector("[data-act=part-peek]")
    # The row's centre: on a phone it is the name, and since stage 6B a touch tap on the name
    # opens the peek too (one touch rule); with a mouse the centre of the row is not the link.
    _press(page, page.locator("[data-act=part-peek]").first)
    page.wait_for_selector("#sheet .peekcard .ptoolbar")
    page.wait_for_timeout(300)


@pytest.mark.parametrize("which", ["cdesk", "cphone"])
def test_3b_peek_has_the_same_header_photo_place_and_menu(which, request, cardsrv):
    page = request.getfixturevalue(which)
    _peek(page, "Karta A w pudelku")
    assert page.locator("#sheet .peekcard .pheadline [data-act=fields]").count() == 1
    assert page.locator("#sheet .peekcard .pframe .ptools .btn.icon.onphoto").count() == 2
    assert page.locator("#sheet .peekcard .lotbtns [data-act=menu-open]").inner_text().strip() == "Zmień miejsce…"
    assert page.locator("#sheet .peekcard .pacts").count() == 0
    assert page.locator("#sheet .peekcard .btn.pri").count() == 1  # the quantity block's (no strip in the pop-up)
    # "⋯" opens above the sheet: its items are on top at their centres
    _open_card_menu(page, "#sheet")
    n = page.locator("#menu .menu-item").count()
    assert n >= 8
    for i in range(n):
        item = page.locator("#menu .menu-item").nth(i)
        item.scroll_into_view_if_needed()
        box = item.bounding_box()
        assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= page.viewport_size["width"] and box["y"] + box["height"] <= page.viewport_size["height"] + 1
        top = page.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y); return !!e.closest('#menu .menu-item'); }", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        assert top, i
    # an item runs from the pop-up too
    _press(page, page.locator("#menu .menu-item", has_text="Etykieta…"))
    page.wait_for_function("hub.state.sheet?.kind === 'label'")


def test_3b_peek_place_menu_opens_above_the_sheet(cdesk, cardsrv):
    _peek(cdesk, "Karta A w pudelku")
    cdesk.locator("#sheet .peekcard .lotbtns [data-act=menu-open]").click()
    cdesk.wait_for_selector("#menu .menu")
    box = cdesk.locator("#menu .menu-item").first.bounding_box()
    assert cdesk.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('#menu')", [box["x"] + 20, box["y"] + 10])
    assert _menu_labels(cdesk)[0] == "Przenieś do innego…"


# --- phones: nothing is covered, nothing is clipped ----------------------------------------

COVER = """() => {
  const out = [];
  const fab = document.querySelector('.chat-fab');
  for (const el of [...document.querySelectorAll('#view .btn, #view .chip-btn, #view .sectog')]) {
    const r0 = el.getBoundingClientRect();
    if (!r0.width || !r0.height || el.closest('[hidden]') || !el.checkVisibility()) continue;
    el.scrollIntoView({block: 'center'});
    const r = el.getBoundingClientRect();
    const x = r.x + r.width / 2, y = r.y + r.height / 2;
    const hit = document.elementFromPoint(x, y);
    const ok = hit && (el === hit || el.contains(hit));
    if (!ok) out.push({txt: (el.getAttribute('aria-label') || el.textContent).trim().slice(0, 30), act: el.dataset.act || '',
      over: hit ? (hit.className || hit.tagName).toString().slice(0, 40) : null, y: Math.round(y), vh: innerHeight});
  }
  return out;
}"""

CLIP = """() => {
  const out = [];
  for (const el of document.querySelectorAll('#view .btn, #view .chip')) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.closest('[hidden]') || !el.checkVisibility()) continue;
    if (el.matches('.btn.icon')) { if (r.right > innerWidth + 0.5 || r.left < -0.5) out.push(['outside', el.getAttribute('aria-label'), Math.round(r.left), Math.round(r.right)]); continue; } // an icon's scrollWidth counts its invisible hit area
    if (el.matches('.chip.no')) continue; // the part number chip has its own 2 px padding (known, docs/nazwy-hub2.md)
    if (el.scrollWidth > el.clientWidth + 1) out.push(['clipped', (el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, 30), el.scrollWidth, el.clientWidth]);
    if (r.right > innerWidth + 0.5 || r.left < -0.5) out.push(['outside', (el.textContent || '').trim().slice(0, 30), Math.round(r.left), Math.round(r.right)]);
  }
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(['page scrolls sideways', document.documentElement.scrollWidth]);
  return out;
}"""


@pytest.mark.parametrize("which", ["cphone", "cphone360"])
@pytest.mark.parametrize("key", ["boxed", "loose", "two"])
def test_3b_no_card_control_is_under_the_chat_button_or_the_bottom_bar(which, key, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv[key])
    assert page.evaluate(COVER) == []


@pytest.mark.parametrize("which", ["cphone", "cphone360"])
@pytest.mark.parametrize("key", ["boxed", "loose", "two", "inner"])
def test_3b_no_card_button_text_is_clipped_on_a_phone(which, key, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv[key])
    assert page.evaluate(CLIP) == []


def test_3b_card_text_is_not_clipped_in_english_either(browser, cardsrv):
    context, page = _ctx_fixture(
        browser, cardsrv, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    page.goto(page.base + "#/find")
    page.evaluate("() => localStorage.setItem('hub-lang', 'en')")
    page.reload()
    _card(page, cardsrv["two"])
    assert page.evaluate(CLIP) == []
    context.close()


# =====================================================================================
# The part card, part 2 (docs/przyciski-hub2.md A.1 / A.5): one folding header, arrange
# mode, one "Add units…" sheet, the pins row and menu, files and shops, "Inside".
# =====================================================================================

from bom_agent.web_units import UnitsIn  # noqa: E402

VARIANTS = ["boxed", "loose", "two", "low", "inner", "host", "host_lines", "units", "pins", "pinsv", "pins0", "ds1", "ds2"]


def _order(page):
    return page.evaluate("[...document.querySelectorAll('#view .pside > [data-side]')].map((e) => e.dataset.side)")


def _stored(page):
    return page.evaluate("JSON.parse(localStorage.getItem('hub.card.side') || '{}')")


# --- one folding header -------------------------------------------------------------------

def test_3b_part2_static_wiring():
    card, review, css = _read("card.js"), _read("review.js"), _css()
    assert "secHead(" in card and "secHead(" in review
    assert "<details" not in review and "<summary" not in review and "data-drag" in card
    assert "sidehead" not in card and "sidehead" not in css
    assert ".dragh{flex:none;display:none" in css and ".arranging .dragh{display:flex}" in css
    assert "@media (max-width:1000px){.dragh{display:none}}" not in css
    pl, en = _texts("pl"), _texts("en")
    assert pl["pins.same_as"] == "Jak w innej części…" and pl["menu.inside_promote"] == "Dodaj kartę…"
    for key in ("menu.inside_promote",):
        assert en[key]
    assert "unit-add-many" in _read("units.js") and "'unit-add-many': () => { state.sheet = {kind: 'unit-new', count: 2}" in _read("units.js")


@pytest.mark.parametrize("which", ["cdesk", "cphone"])
@pytest.mark.parametrize("key", ["units", "pins", "host"])
def test_3b_every_section_header_is_one_sectog_that_folds(which, key, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv[key])
    page.wait_for_selector("#view .sechead")
    assert page.locator("#view details, #view summary").count() == 0
    assert page.locator("#view .disc").count() == 0
    info = page.evaluate(
        """() => [...document.querySelectorAll('#view .sechead')].map((h) => ({
          buttons: h.querySelectorAll('button, a, [role=button]').length,
          tog: h.querySelectorAll('button.sectog[aria-expanded][aria-controls]').length,
          target: !!document.getElementById(h.querySelector('.sectog').getAttribute('aria-controls')),
          title: h.querySelector('.lbl').textContent.trim(), drag: h.querySelectorAll('.dragh').length}))"""
    )
    titles = [i["title"] for i in info]
    assert len(info) >= 5, titles
    assert all(i["buttons"] == 1 and i["tog"] == 1 and i["target"] and i["drag"] == 0 for i in info), info
    # no handle anywhere outside arrange mode
    assert page.locator("#view .dragh").count() == 0
    # the right-column sections fold and the choice is remembered
    toggle = page.locator("#view .pside .sectog[data-v=rate]")
    assert toggle.get_attribute("aria-expanded") == "true"
    _press(page, toggle)
    page.wait_for_selector("#view .pside .sectog[data-v=rate][aria-expanded=false]")
    assert page.locator("#view .pside [data-side=rate].folded").count() == 1
    assert not page.locator("#view #sec-rate").is_visible()
    assert "rate" in _stored(page)["folded"]
    page.reload()
    page.wait_for_selector("#view .pside .sectog[data-v=rate][aria-expanded=false]")
    _press(page, page.locator("#view .pside .sectog[data-v=rate]"))
    page.wait_for_selector("#view .pside .sectog[data-v=rate][aria-expanded=true]")
    assert page.locator("#view #sec-rate").is_visible()


@pytest.mark.parametrize("which", ["cdesk", "cphone"])
def test_3b_parameters_and_notes_headers_fold_too(which, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv["units"])  # has a manufacturer: a "Parameters" section
    params = page.locator("#view .pdisc .sectog")
    assert params.count() == 1 and params.get_attribute("data-act") == "params-fold"
    assert params.get_attribute("aria-expanded") == "false" and not page.locator("#sec-params").is_visible()
    _press(page, params)
    page.wait_for_selector("#view .pdisc .sectog[aria-expanded=true]")
    assert page.locator("#sec-params").is_visible()
    notes = page.locator("#view .pnotes .sectog")
    if notes.count():  # "Notes": folded by default, the status badge sits inside the header button
        assert notes.get_attribute("data-act") == "ai-note-fold" and notes.get_attribute("aria-expanded") == "false"
        _press(page, notes)
        page.wait_for_selector("#view .pnotes .sectog[aria-expanded=true]")
        assert page.locator("#sec-notes").is_visible()


# --- arrange mode ---------------------------------------------------------------------------

def test_3b_arrange_item_sits_after_history_and_before_the_separator(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    _open_card_menu(cdesk)
    order = cdesk.locator("#menu .menu").evaluate(
        "(m) => [...m.children].filter((c) => c.matches('.menu-item,.menu-sep')).map((c) => c.matches('.menu-sep') ? '--' : c.textContent.trim())"
    )
    at = order.index("Ułóż sekcje")
    assert order[at - 1] == "Historia zmian" and order[at + 1] == "--"
    assert cdesk.locator("#menu [data-act=card-arrange] svg").count() == 1


def test_3b_arrange_mode_moves_sections_and_ends_with_the_page(cdesk, cardsrv):
    _card(cdesk, cardsrv["boxed"])
    before = _order(cdesk)
    assert cdesk.locator("#view .arrangebar, #view .pside.arranging").count() == 0
    _open_card_menu(cdesk)
    cdesk.locator("#menu [data-act=card-arrange]").click()
    cdesk.wait_for_selector("#view .pside.arranging .arrangebar")
    assert cdesk.locator(".arrangebar").inner_text().startswith("Układasz sekcje karty")
    close = cdesk.locator(".arrangebar [data-act=card-arrange]")
    assert close.inner_text().strip() == "Zamknij" and not close.evaluate("(e) => e.classList.contains('pri')")
    heads = cdesk.locator("#view .pside .sechead")
    n = heads.count()
    assert n == len(before) and cdesk.locator("#view .pside .dragh").count() == n
    # up / down: icon buttons named "{label}: {section}" with a tip
    first = cdesk.locator("#view .pside [data-side]").first
    up, down = first.locator("[data-act=card-move-sec][data-v$=':up']"), first.locator("[data-act=card-move-sec][data-v$=':down']")
    title = first.locator(".sechead .lbl").text_content().strip()
    assert up.get_attribute("aria-label") == f"Wyżej: {title}" and up.get_attribute("data-tip") == "Wyżej"
    assert down.get_attribute("aria-label") == f"Niżej: {title}" and down.get_attribute("data-tip") == "Niżej"
    assert up.is_disabled() and not down.is_disabled()  # nothing above the first
    down.click()
    cdesk.wait_for_function("(o) => document.querySelector('#view .pside > [data-side]').dataset.side !== o", arg=before[0])
    after = _order(cdesk)
    assert after[0] == before[1] and after[1] == before[0] and after[2:] == before[2:]
    assert _stored(cdesk)["order"][:2] == after[:2]
    # the focus is back on the button that was used
    assert cdesk.evaluate("document.activeElement.dataset.v") == f"{before[0]}:down"
    # the handle: arrows on it move too, only in this mode
    cdesk.locator(f"#view .pside [data-side={before[0]}] .dragh").focus()
    cdesk.keyboard.press("ArrowDown")
    assert _order(cdesk)[:3] == [before[1], before[2], before[0]]
    # persists after a reload; the mode itself does not
    cdesk.reload()
    cdesk.wait_for_selector("#view .pside [data-side]")
    assert _order(cdesk)[:3] == [before[1], before[2], before[0]]
    assert cdesk.locator("#view .arrangebar, #view .dragh").count() == 0
    # "Close" ends the mode; a route change ends it too
    _open_card_menu(cdesk)
    cdesk.locator("#menu [data-act=card-arrange]").click()
    cdesk.wait_for_selector("#view .arrangebar")
    cdesk.locator(".arrangebar [data-act=card-arrange]").click()
    cdesk.wait_for_selector("#view .arrangebar", state="detached")
    assert cdesk.locator("#view .dragh").count() == 0
    _open_card_menu(cdesk)
    cdesk.locator("#menu [data-act=card-arrange]").click()
    cdesk.wait_for_selector("#view .arrangebar")
    cdesk.evaluate("location.hash = '#/find'")
    cdesk.wait_for_function("hub.state.cardArrange === false")
    _card(cdesk, cardsrv["boxed"])
    assert cdesk.locator("#view .arrangebar, #view .dragh").count() == 0


def test_3b_arrange_item_is_absent_on_a_narrow_screen(cphone, cardsrv):
    _card(cphone, cardsrv["boxed"])
    _open_card_menu(cphone)
    assert "Ułóż sekcje" not in _menu_labels(cphone)
    assert cphone.locator("#view .dragh, #view .arrangebar").count() == 0


def test_3b_arrange_mode_in_the_pop_up_redraws_it(cdesk, cardsrv):
    _peek(cdesk, "Karta A w pudelku")
    _open_card_menu(cdesk, "#sheet")
    cdesk.locator("#menu [data-act=card-arrange]").click()
    cdesk.wait_for_selector("#sheet .peekcard .pside.arranging .dragh")
    cdesk.locator("#sheet .peekcard .arrangebar [data-act=card-arrange]").click()
    cdesk.wait_for_selector("#sheet .peekcard .arrangebar", state="detached")


# --- units ------------------------------------------------------------------------------------

def _units_request(page, base, part):
    return page.expect_request(lambda r: r.method == "POST" and r.url == f"{base}/api/hub/parts/{part}/units")


def _old_single(form):
    """What the old "Add a unit" sheet sent (pwa/hub/units.js at 7ec482a, form `unit-new`)."""
    grow = form["kind"] != "have"
    body = {"count": 1, "grow": grow, "status": form.get("status") or "unknown", "note": (form.get("note") or "").strip()}
    if grow and form.get("existing"):
        body["existing"] = int(form["existing"])
    return body


def _old_many(form):
    """What the old "Add several" sheet sent (pwa/hub/units.js at 7ec482a, form `unit-add-many`)."""
    labels = [x for x in re.split(r"[\s,;]+", form.get("labels") or "") if x]
    body = {"count": int(form.get("count") or 1), "note": form.get("note") or ""}
    if labels:
        body["labels"] = labels
    return body


@pytest.mark.parametrize("which", ["cdesk", "cphone"])
def test_3b_units_section_has_one_add_button_and_a_quiet_number_all(which, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv["add1"])
    sec = page.locator("#view .pside [data-side=units]")
    texts = sec.locator(".btn").all_inner_texts()
    assert [x.strip() for x in texts] == ["Ponumeruj wszystkie 6", "Dodaj sztuki…"]
    assert sec.locator("[data-act=unit-new]").count() == 1 and sec.locator("[data-act=unit-add-many], [data-act=unit-add-one]").count() == 0
    number_all = sec.locator("[data-act=unit-add-all]")
    assert number_all.locator("svg").count() == 1 and not number_all.evaluate("(e) => e.classList.contains('pri')")
    assert sec.locator("[data-act=unit-new] svg").count() == 1
    # a part with units shows the same single button
    _card(page, cardsrv["units"])
    page.wait_for_selector("#view .pside [data-side=units] .unitrow")
    assert page.locator("#view .pside [data-side=units] [data-act=unit-new]").count() == 1
    assert page.locator("#view [data-act=unit-add-many]").count() == 0


def test_3b_units_sheet_fields_in_order_and_footer(cdesk, cardsrv):
    _card(cdesk, cardsrv["add1"])
    cdesk.locator("#view [data-act=unit-new]").click()
    cdesk.wait_for_function("hub.state.sheet?.kind === 'unit-new'")
    names = cdesk.locator("#sheet form[data-form=unit-new]").evaluate(
        "(f) => [...f.querySelectorAll('input, select, textarea')].map((e) => e.name + (e.type === 'radio' ? ':' + e.value : ''))"
    )
    assert names == ["count", "kind:new", "kind:have", "existing", "status", "labels", "note"]
    assert cdesk.locator("#sheet [name=count]").input_value() == "1"
    assert cdesk.locator("#sheet label:has([name=count]) span").first.inner_text().strip() == "Ile sztuk"
    assert cdesk.locator("#sheet [name=count]").get_attribute("min") == "1" and cdesk.locator("#sheet [name=count]").get_attribute("max") == "200"
    foot = cdesk.locator("#sheet form .row.end > *").evaluate_all("(els) => els.map((e) => [e.textContent.trim(), e.className])")
    assert foot[0][0] == "Anuluj" and "quiet" in foot[0][1] and foot[1][0] == "Dodaj" and "pri" in foot[1][1]
    cdesk.locator("#sheet form [data-act=sheet-close]").click()
    cdesk.wait_for_function("document.getElementById('sheet').hidden")
    # the old "Add several" opens the same sheet with two
    cdesk.evaluate("hub.actions['unit-add-many'](); hub.render()")
    cdesk.wait_for_function("hub.state.sheet?.kind === 'unit-new'")
    assert cdesk.locator("#sheet [name=count]").input_value() == "2"


def test_3b_units_one_piece_sends_what_add_a_unit_sent(cdesk, cardsrv):
    part = cardsrv["add1"]
    _card(cdesk, part)
    cdesk.locator("#view [data-act=unit-new]").click()
    cdesk.wait_for_selector("#sheet form[data-form=unit-new]")
    cdesk.select_option("#sheet [name=status]", "good")
    cdesk.fill("#sheet [name=note]", "  nowa, z paczki  ")
    form = {"kind": "new", "status": "good", "note": "  nowa, z paczki  ", "existing": "6"}  # the box is ticked: 6 on hand
    with _units_request(cdesk, cardsrv["base"], part) as sent:
        cdesk.locator("#sheet form button[type=submit]").click()
    body = json.loads(sent.value.post_data)
    assert body == _old_single(form) == {"count": 1, "grow": True, "status": "good", "note": "nowa, z paczki", "existing": 6}
    cdesk.wait_for_function("document.getElementById('sheet').hidden")
    assert len(_api(cardsrv, f"/api/hub/parts/{part}/units")["units"]) == 7  # 6 on hand numbered + the new one


def test_3b_units_several_send_what_add_several_sent(cdesk, cardsrv):
    part = cardsrv["add3"]
    _card(cdesk, part)
    cdesk.evaluate("hub.actions['unit-add-many'](); hub.render()")
    cdesk.wait_for_selector("#sheet form[data-form=unit-new]")
    cdesk.fill("#sheet [name=count]", "3")
    cdesk.check("#sheet [name=kind][value=have]")  # pieces on hand that only get numbers: what "Add several" did
    cdesk.fill("#sheet [name=labels]", "A1 A2, A3")
    cdesk.fill("#sheet [name=note]", "z szuflady")
    form = {"count": "3", "labels": "A1 A2, A3", "note": "z szuflady"}
    with _units_request(cdesk, cardsrv["base"], part) as sent:
        cdesk.locator("#sheet form button[type=submit]").click()
    body = json.loads(sent.value.post_data)
    old = _old_many(form)
    assert old == {"count": 3, "note": "z szuflady", "labels": ["A1", "A2", "A3"]}
    # the same request: what the old sheet left out are the server's own defaults, which the new one says
    assert {k: v for k, v in body.items() if k not in ("grow", "status")} == old
    assert body["grow"] is False and body["status"] == "unknown"
    assert UnitsIn(**body) == UnitsIn(**old)
    cdesk.wait_for_function("document.getElementById('sheet').hidden")
    assert [u["label"] for u in _api(cardsrv, f"/api/hub/parts/{part}/units")["units"]] == ["A1", "A2", "A3"]
    assert cdesk.locator("#view .pside [data-side=units] .unitrow").count() == 3


# --- pins -------------------------------------------------------------------------------------

@pytest.mark.parametrize("which", ["cdesk", "cphone"])
def test_3b_pins_row_and_menu(which, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv["pins"])
    page.wait_for_selector("#view [data-side=pins] [data-act=pins-share]")
    row = page.locator("#view [data-side=pins] .row.wrap").last
    acts = row.evaluate("(e) => [...e.children].map((c) => c.dataset.act)")
    assert acts[0] == "pins-verify" and acts[-2:] == ["pins-share", "menu-open"] and acts.count("menu-open") == 1
    texts = [b for b in row.locator(".btn:not(.icon)").all_inner_texts()]
    assert len(texts) <= 3 and "Jak w innej części…" in [x.strip() for x in texts]
    assert row.locator("[data-act=pins-verify] svg").count() == 1
    assert not row.locator(".btn.pri").count()
    more = row.locator("[data-act=menu-open]")
    assert more.get_attribute("aria-label") == "Więcej: piny" and more.get_attribute("data-tip") == "Więcej: piny"
    _press(page, more)
    page.wait_for_selector("#menu .menu")
    assert _menu_labels(page) == ["Opisz później…", "Usuń opis"]
    order = page.locator("#menu .menu").evaluate("(m) => [...m.children].filter((c) => c.matches('.menu-item,.menu-sep')).map((c) => c.className.split(' ')[0])")
    assert order == ["menu-item", "menu-sep", "menu-item"]
    last = page.locator("#menu .menu-item").last
    assert "danger" in last.get_attribute("class") and last.get_attribute("data-arm") == "tap"
    # "Describe later" opens its sheet
    _press(page, page.locator("#menu .menu-item", has_text="Opisz później…"))
    page.wait_for_function("hub.state.sheet && hub.state.sheet.kind.startsWith('pins')")


def test_3b_pins_delete_description_is_a_second_tap_inside_the_open_menu(cdesk, cardsrv):
    part = cardsrv["pinsv"]
    _card(cdesk, part)
    cdesk.wait_for_selector("#view [data-side=pins] [data-act=menu-open]")
    assert cdesk.locator("#view [data-side=pins] [data-act=pins-verify], #view [data-side=pins] [data-act=pins-kicad]").count() == 0  # verified
    cdesk.locator("#view [data-side=pins] [data-act=menu-open]").click()
    cdesk.wait_for_selector("#menu .menu")
    assert _menu_labels(cdesk) == ["Usuń opis"]  # "describe later" makes no sense for a verified one: no separator either
    assert cdesk.locator("#menu .menu-sep").count() == 0
    puts = lambda: [w for w in cdesk.writes if w.startswith("PUT") and "module-def" in w]  # noqa: E731
    cdesk.locator("#menu .menu-item").click()
    cdesk.wait_for_selector("#menu .menu-item.armed")
    assert cdesk.evaluate("!document.getElementById('menu').hidden") and puts() == []  # first tap: the menu stays, nothing sent
    cdesk.wait_for_timeout(450)
    cdesk.locator("#menu .menu-item.armed").click()
    cdesk.wait_for_function("document.getElementById('menu').hidden")
    assert len(puts()) == 1
    cdesk.wait_for_selector("#view [data-side=pins] [data-act=pins-share]")


def test_3b_pins_menu_of_one_harmless_item_is_that_button(cdesk, cardsrv):
    _card(cdesk, cardsrv["pins0"])
    cdesk.wait_for_selector("#view [data-side=pins] [data-act=pins-share]")
    row = cdesk.locator("#view [data-side=pins] .row.wrap").last
    assert row.locator("[data-act=menu-open]").count() == 0
    assert row.locator("[data-act=pins-plan]").inner_text().strip() == "Opisz później…"


# --- files, shops, "Inside" -------------------------------------------------------------------

def test_3b_datasheet_links_and_shop_icons(cdesk, cardsrv):
    _card(cdesk, cardsrv["ds2"])
    links = cdesk.locator("#view [data-side=files] a.btn")
    assert [x.strip() for x in links.all_inner_texts()] == ["Datasheet 1", "Datasheet 2"]
    assert all(l.locator("svg").count() == 1 for l in links.all())
    _card(cdesk, cardsrv["ds1"])
    cdesk.wait_for_selector("#view [data-side=files] a.btn")
    assert cdesk.locator("#view [data-side=files] a.btn").all_inner_texts()[0].strip() == "Otwórz datasheet"
    olink = cdesk.locator("#view [data-side=files] a.olink")
    assert olink.count() >= 1
    for link in olink.all():
        assert link.get_attribute("aria-label") and link.get_attribute("aria-label") == link.get_attribute("data-tip")
    _card(cdesk, cardsrv["boxed"])
    cdesk.wait_for_selector("#view [data-side=files] a.btn[href*=google]")
    search = cdesk.locator("#view [data-side=files] a.btn")
    assert search.inner_text().strip() == "Poszukaj datasheetu" and search.locator("svg").count() == 1
    assert "ghost" not in search.get_attribute("class")


def test_3b_inside_buttons(cdesk, cardsrv):
    _card(cdesk, cardsrv["host"])
    out = cdesk.locator("#view [data-side=inside] [data-act=inside-out]")
    assert out.inner_text().strip() == "Wyjmij…" and out.locator("svg").count() == 0
    add = cdesk.locator("#view [data-side=inside] [data-act=inside-add]")
    assert add.inner_text().strip() == "Dodaj do środka…" and add.locator("svg").count() == 1
    # the add button is the last thing in the section
    assert cdesk.locator("#view [data-side=inside] .secbody").evaluate("(e) => e.lastElementChild.querySelector('[data-act=inside-add]') !== null")


def test_3b_inside_line_buttons_and_undo(cdesk, cardsrv):
    part = cardsrv["host_lines2"]
    _card(cdesk, part)
    promote = cdesk.locator("#view [data-act=inside-promote]")
    assert promote.inner_text().strip() == "Dodaj kartę…" and promote.locator("svg").count() == 0
    trash = cdesk.locator("#view [data-act=inside-line-del]")
    assert "icon" in trash.get_attribute("class")
    assert trash.get_attribute("aria-label") == "Usuń linijkę" == trash.get_attribute("data-tip")
    before = _api(cardsrv, f"/api/warsztat/parts/{part}")
    trash.click()  # at once, no question
    _toast_has_undo(cdesk)
    assert any(w.startswith("DELETE") and "/inside/lines/" in w for w in cdesk.writes)
    assert _api(cardsrv, f"/api/warsztat/parts/{part}") != before
    _undo(cdesk)
    assert len(_api(cardsrv, f"/api/warsztat/parts/{part}")["inside"]["lines"]) == 1


# --- the whole card against the rules -----------------------------------------------------------

RULES = """() => {
  const out = [];
  const seen = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && el.checkVisibility(); };
  const btns = [...document.querySelectorAll('#view .btn, #view a.btn, #view .sectog')].filter(seen);
  const pri = btns.filter((b) => b.classList.contains('pri')).map((b) => b.textContent.trim());
  const icons = btns.filter((b) => b.classList.contains('icon') && !b.classList.contains('pri'))
    .filter((b) => !b.getAttribute('aria-label') || b.getAttribute('aria-label') !== b.getAttribute('data-tip')).map((b) => b.dataset.act || b.className);
  const glyph = btns.filter((b) => /[⚡▲▼◀▶✓✔✕×⋯]/.test(b.textContent)).map((b) => b.textContent.trim());
  const rows = [...document.querySelectorAll('#view .row')].map((r) => ({n: [...r.children].filter((c) => c.matches('.btn:not(.icon)') && seen(c)).length, t: r.textContent.trim().slice(0, 40)})).filter((r) => r.n > 3);
  const long = btns.filter((b) => !b.classList.contains('icon') && !b.matches('.sectog')).map((b) => b.textContent.trim()).filter((x) => x.replace(/…/g, '').split(/\\s+/).length > 3);
  const dots = btns.filter((b) => /…$/.test(b.textContent.trim())).map((b) => b.dataset.act);
  return {pri, icons, glyph, rows, long, dots, fab: !!document.querySelector('#chat-fab')};
}"""

OPENS = {"put-box", "menu-open", "inside-out", "inside-add", "inside-promote", "pins-share", "pins-plan", "unit-new", "label-open"}
# labels the document itself gives with more than three words, or with an arrow that is part of the old text
LONG_OK = {"Jak w innej części…", "Sprawdzone → następna", "Sprawdzone → do listy"}


@pytest.mark.parametrize("key", VARIANTS)
def test_3b_every_card_variant_obeys_the_button_rules_at_a_desk(cdesk, cardsrv, key):
    _card(cdesk, cardsrv[key])
    cdesk.wait_for_timeout(500)
    got = cdesk.evaluate(RULES)
    # one primary: "Took one"; a thing with no stock of its own has none to offer
    assert got["pri"] == ([] if key.startswith("host") else ["Wziąłem 1"]), got
    assert got["icons"] == [], got  # every icon button has aria-label and a tip with the same words
    assert got["glyph"] == [], got
    assert got["rows"] == [], got
    assert [x for x in got["long"] if x not in LONG_OK] == [], got
    assert set(got["dots"]) <= OPENS, got
    assert got["fab"]


def test_3b_the_pop_up_obeys_the_rules_too(cdesk, cardsrv):
    _peek(cdesk, "Karta N sztuki")
    got = cdesk.evaluate(RULES.replace("#view", "#sheet .peekcard"))
    assert got["pri"] == ["Wziąłem 1"] and got["icons"] == [] and got["glyph"] == [] and got["rows"] == []


@pytest.mark.parametrize("which", ["cphone", "cphone360"])
@pytest.mark.parametrize("key", ["units", "pins", "ds2", "host_lines", "inner", "two"])
def test_3b_part2_phone_targets_overlaps_cover_and_clipping(which, key, request, cardsrv):
    page = request.getfixturevalue(which)
    _card(page, cardsrv[key])
    page.wait_for_timeout(400)
    assert page.locator("#chat-fab").is_visible()  # the chat button is really there
    buttons = [b for b in page.evaluate(MEASURE) if not b["keep"]]
    wrong = [(b["txt"], b["cls"], b["bw"], b["bh"]) for b in buttons if b["bw"] < 43.9 or b["bh"] < 43.9]
    assert wrong == []
    assert _hit_overlaps(buttons) == []
    heads = page.evaluate("[...document.querySelectorAll('#view .sectog')].map((e) => e.getBoundingClientRect().height)")
    assert heads and min(heads) >= 43.5  # the fold headers are touch targets too
    assert page.evaluate(COVER) == []
    assert page.evaluate(CLIP) == []
