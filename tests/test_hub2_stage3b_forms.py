"""Stage 3B / P6.7 extended to form controls: every field on the button scale
(docs/przyciski-hub2.md, "Pola formularzy na tej samej skali").

The owner's remark after looking at the card (2026-11-25): "the buttons may be
smaller, but the text fields are still huge". Fields, selects, segmented
controls, steppers and the chips in a row of buttons now take their sizes from
the same variables as the buttons (`--ctl-h`, `--ctl-hit`, `--ctl-pad`,
`--ctl-font`, ...): 32 px at a desk, 44 px for a finger (16 px text), 56 px in
bench mode; the keep-size containers keep their old 48 px fields.

Two levels, like the other stage 3B files:

* static — the CSS section, no old fixed sizes left, the card's markup;
* browser — the throw-away server of `test_hub2_stage3` (never a live one),
  headless Chromium at 1440x900 (`desk`) and 390x844 with touch (`phone`).
"""

import re

import pytest

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    _page,
    _pl,
    _read,
    browser,
    server,
)
from tests.test_hub2_stage3b_lists import CLIP_LISTS  # the working-list chip row of Find scrolls sideways on purpose

KEEP = ".keepsize,.keepfields,#cam-head,#cam-body,#tst-root,.activec,#vf,.pick-cam,.camwin"
VARS = {"--ctl-h", "--ctl-h-pri", "--ctl-hit", "--ctl-pad", "--ctl-font", "--ctl-ic", "--ctl-gap", "--ctl-space", "--ctl-r"}


# --- static --------------------------------------------------------------------------


def _css() -> str:
    return _read("hub.css")


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _drop_media(css: str, head: str) -> str:
    """Remove every `@media ...{ ... }` block that starts with `head` (balanced braces)."""
    while True:
        at = css.find(head)
        if at < 0:
            return css
        depth, i = 0, css.index("{", at)
        for i in range(i, len(css)):
            depth += css[i] == "{"
            depth -= css[i] == "}"
            if depth == 0:
                break
        css = css[:at] + css[i + 1 :]


def test_forms_section_is_inside_the_3b_block_and_uses_the_button_variables():
    css = _css()
    at = css.index("/* === Stage 3B (P3.10, P6.7): kinds of buttons")
    block = css[at:]
    assert "/* === " not in block[10:]  # still the last block of the file
    forms = block[block.index("/* --- stage 3B, form controls (P6.7)") :]
    for needle in (
        ".inp{display:block;width:100%;min-height:var(--ctl-hit);padding:0 var(--ctl-pad)",
        "font:var(--ctl-font);font-weight:400}",
        "textarea.inp,.chat-ta{min-height:var(--ctl-hit)",
        ".inp.num{width:calc(6ch + 2 * var(--ctl-pad) + 20px)",
        ".search{gap:var(--ctl-gap);min-height:var(--ctl-hit);padding:0 var(--ctl-pad);border-radius:var(--ctl-r)}",
        ".seg button,.seg a,.segopt span{position:relative;min-height:calc(var(--ctl-h) - 6px)",
        ".chip.lg{height:var(--ctl-h)",
        ".chip-btn{min-height:var(--ctl-h)",
        ".fchip{min-height:var(--ctl-h)}",
        "@media (pointer:coarse){.inp,textarea.inp,.chat-ta,.search input,.pkgsel select{font-size:16px}}",
        ".inp:focus-visible,.chat-ta:focus-visible,.search:focus-within{outline:2px solid var(--teal-t);outline-offset:2px",
        ".inp:disabled,",
        ".inp[readonly]{",
        f":where({KEEP}) .inp{{min-height:48px;padding:12px 14px;font:400 16px/22px",
        f".hl.benchmode :where({KEEP}) :is(.inp,.search,.segopt span){{min-height:56px}}",
    ):
        assert needle in forms, needle
    assert not re.search(r"[ąćęłńóśźż]", forms), "Polish text in the CSS block"
    # no second scale: every --ctl-* name in the stylesheet is one of the button variables
    assert set(re.findall(r"--ctl-[a-z-]+", css)) <= VARS, set(re.findall(r"--ctl-[a-z-]+", css)) - VARS


CONTROL = re.compile(
    r"\.inp(?![\w-])|(?<![\w-])input(?![\w-])|(?<![\w-])select(?![\w-])|textarea|\.seg(?![\w-])|\.segopt"
    r"|\.chip(?![\w-])|\.chip-btn|\.fchip|\.wlchip|\.search(?![\w-])|\.chat-ta"
)


def test_forms_no_old_fixed_height_of_40_or_more_on_a_field_seg_or_chip():
    css = _strip_comments(_css())
    css = _drop_media(css, "@media (pointer:coarse){")
    bad = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not CONTROL.search(sel) or "benchmode" in sel or "keepsize" in sel:
            continue
        for value in re.findall(r"(?<![\w-])(?:min-)?height:\s*(\d+)px", body):
            if int(value) >= 40:
                bad.append((sel.strip()[:90], value))
    assert bad == []
    # the contextual overrides that are gone for good
    for gone in (
        ".search.big{",
        ".inp.num.small{width:80px;min-height:40px",
        ".mrow .inp{min-height:48px",
        "body.benchmode .inp.num.small",
        ".seriesrow input.inp{width:100%!important}",
        ".caps textarea{",
        ".chip.lg{height:40px",
        ".chip.bx.lg{height:40px",
        ".chip-btn{min-height:38px",
    ):
        assert gone not in css, gone


def test_forms_markup_card_edit_row_and_no_big_search():
    card = _read("card.js")
    # the segmented control is the first control of the edit row (not a full-width line above it)
    # (stage 5: the row is the form `card-qty` and starts with the shared quantity control, whose
    # first element is the segmented control — qty.js)
    assert re.search(r'<form class="row wrap qedit" data-form="card-qty"[^>]*>\s*\$\{qtyControl\(', card)
    assert re.search(r'<span class="qtyc"[^>]*>\s*<span class="seg"', _read("qty.js"))
    for name in ("add.js", "series.js"):
        assert "search big" not in _read(name), name
    assert 'style="width:140px"' not in _read("series.js")


# --- browser -----------------------------------------------------------------------------

# Every visible single-line control outside the keep-size containers, with the
# buttons of its flex row that stand on the same line.
MEASURE = (
    """(scope) => {
  const KEEP = %r;
  const shown = (el) => { const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !el.closest('[hidden]') && el.checkVisibility({visibilityProperty: true}); };
  const sel = ['input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]):not([type=hidden])',
    'select', '.search', '.seg', '.chip.lg', '.chip-btn', '.fchip', '.chat-ta'].map((s) => scope + ' ' + s).join(',');
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    if (!shown(el) || el.closest(KEEP)) continue;
    if (el.matches('.search input, .pkgsel select')) continue;  // the .search box / the .btn is measured
    if (el.tagName === 'TEXTAREA' && !el.matches('.chat-ta')) continue;
    const r = el.getBoundingClientRect();
    const row = el.parentElement;
    const cs = getComputedStyle(row);
    let btns = [];
    if (cs.display.includes('flex') && !cs.flexDirection.startsWith('column')) {
      btns = [...row.querySelectorAll('.btn')].filter((b) => shown(b) && !b.contains(el) && !el.contains(b)).map((b) => b.getBoundingClientRect())
        .filter((b) => b.bottom > r.top + 1 && b.top < r.bottom - 1);
    }
    const ecs = getComputedStyle(el);
    out.push({tag: el.tagName, cls: String(el.className).slice(0, 40), id: el.id, name: el.getAttribute('name') || '', h: r.height, w: r.width,
      cy: r.y + r.height / 2, font: parseFloat(ecs.fontSize),
      btnH: btns.length ? Math.max(...btns.map((b) => b.height)) : null,
      btnCy: btns.map((b) => b.y + b.height / 2)});
  }
  return out;
}"""
    % KEEP
)


def _go(page, hash_):
    page.goto(page.base + hash_)
    page.wait_for_function("() => !document.getElementById('chat-off').hidden")
    page.wait_for_timeout(500)  # the open-questions read repaints the composer once more
    page.wait_for_function("window.hub && hub.state.snap")
    page.evaluate("() => { if (hub.state.sheet) { hub.state.sheet = null; hub.render(); } }")
    page.wait_for_timeout(350)


def _act(page, name, v=""):
    page.evaluate("async ([n, v]) => { await hub.actions[n](v, document.body); hub.render(); }", [name, v])
    page.wait_for_timeout(400)


def _click(page, selector):
    page.locator(selector).first.click()
    page.wait_for_timeout(450)


def _open_chat(page):
    page.locator("#chat-fab").click()
    page.wait_for_selector("#chat-inrow", state="attached")
    # the panel's own reads (assistant info, open questions) end by repainting the input row:
    # let them finish first, or they hide it again after the line below
    page.wait_for_function("() => !document.getElementById('chat-off').hidden")
    page.wait_for_timeout(500)  # the open-questions read repaints the composer once more
    # the assistant is not set up on the throw-away server: show the input row anyway
    page.evaluate("() => { document.getElementById('chat-inrow').hidden = false; }")
    page.wait_for_timeout(200)


# name -> (open, scope)
def _screens(server):
    part = server["parts"][0]
    return {
        "card": (lambda p: _go(p, f"#/part/{part}"), "#view"),
        "find": (lambda p: _go(p, "#/find"), "#view"),
        "manual": (lambda p: _go(p, "#/add/manual"), "#view"),
        "propedit": (lambda p: (_go(p, "#/add"), _click(p, "#view [data-act=prop-edit]")), "#sheet"),
        "fields": (lambda p: (_go(p, f"#/part/{part}"), _click(p, "#view [data-act=fields]")), "#sheet"),
        "units": (lambda p: (_go(p, f"#/part/{part}"), _act(p, "unit-add-many")), "#sheet"),
        "rename": (lambda p: (_go(p, "#/boxes"), _act(p, "box-rename", str(server["box"]))), "#sheet"),
        "wizard": (lambda p: (_go(p, "#/boxes"), _click(p, "#view [data-act=box-wizard][data-v='']")), "#sheet"),
        "storage": (lambda p: _go(p, "#/settings/storage"), "#view"),
        "assistant": (lambda p: _go(p, "#/settings/assistant"), "#view"),
        "projnew": (lambda p: (_go(p, "#/projects"), _act(p, "proj-new")), "#sheet"),
        "series": (lambda p: _go(p, "#/add/series"), "#view"),
        "history": (lambda p: _go(p, "#/history"), "#view"),
        "chat": (lambda p: (_go(p, f"#/part/{part}"), _open_chat(p)), ".chat-panel"),
        "topbar": (lambda p: _go(p, "#/find"), ".top"),
    }


@pytest.fixture
def fdesk(browser, server):
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    _pl(page)
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def fphone(browser, server):
    context, page = _page(browser, server, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    _pl(page)
    yield page
    context.close()
    assert page.dialogs == []


DESK_SCREENS = ["card", "find", "manual", "propedit", "fields", "units", "rename", "wizard", "storage", "assistant",
                "projnew", "series", "history", "chat", "topbar"]


@pytest.mark.parametrize("screen", DESK_SCREENS)
def test_forms_desk_controls_are_on_the_button_height_and_line_up(fdesk, server, screen):
    open_, scope = _screens(server)[screen]
    open_(fdesk)
    controls = fdesk.evaluate(MEASURE, scope)
    assert controls, screen
    wrong = [(c["tag"], c["cls"], c["name"], round(c["h"], 1)) for c in controls if not 28 <= c["h"] <= 34]
    assert wrong == [], screen
    rows = []
    for c in controls:
        if c["btnH"] is None:
            continue
        if c["h"] > c["btnH"] + 2:
            rows.append(("taller", c["tag"], c["cls"], c["h"], c["btnH"]))
        for cy in c["btnCy"]:
            if abs(cy - c["cy"]) > 2:
                rows.append(("centre", c["tag"], c["cls"], round(c["cy"], 1), round(cy, 1)))
    assert rows == [], screen


def test_forms_desk_card_quantity_row_is_one_line_of_controls(fdesk, server):
    _screens(server)["card"][0](fdesk)
    box = fdesk.locator("#view [data-k=qty]")
    sec = box.bounding_box()
    qn = box.locator("#qn").bounding_box()
    seg = box.locator(".qedit .seg").bounding_box()
    save = box.locator("form[data-form=card-qty] button[type=submit]").bounding_box()
    chip = box.locator(".chip.lg").bounding_box()
    take = box.locator("[data-act=take], [data-act=put-back]").first.bounding_box()
    assert qn["width"] < 120  # a number, not a block
    assert seg["width"] < sec["width"] - 60  # as wide as its three options, not the section
    for el in (qn, seg, chip):
        assert 28 <= el["height"] <= 34, el
    # segmented control, number and "Zapisz" stand on one line, centred on one another
    centres = [b["y"] + b["height"] / 2 for b in (seg, qn, save)]
    assert max(centres) - min(centres) <= 2, centres
    assert seg["x"] < qn["x"] < save["x"]
    assert abs(chip["height"] - take["height"]) <= 2


def test_forms_light_theme_fields_keep_a_visible_boundary(fdesk, server):
    fdesk.add_init_script("localStorage.setItem('hub-theme', 'light')")
    for screen in ("card", "manual", "storage", "fields"):
        open_, scope = _screens(server)[screen]
        open_(fdesk)
        fdesk.evaluate("document.body.classList.add('light')")
        fdesk.wait_for_timeout(150)
        bad = fdesk.evaluate(
            """(scope) => {
              const bg = (el) => { for (let e = el.parentElement; e; e = e.parentElement) {
                const c = getComputedStyle(e).backgroundColor; if (c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') return c; } return 'rgb(255, 255, 255)'; };
              const out = [];
              for (const el of document.querySelectorAll(scope + ' .inp, ' + scope + ' .search, ' + scope + ' .seg')) {
                if (!el.checkVisibility() || el.closest('[hidden]')) continue;
                const cs = getComputedStyle(el), around = bg(el);
                const border = parseFloat(cs.borderTopWidth) > 0 && cs.borderTopColor !== around;
                const tone = cs.backgroundColor !== around && cs.backgroundColor !== 'rgba(0, 0, 0, 0)';
                if (!border && !tone) out.push([el.tagName, String(el.className), around]);
              }
              return out;
            }""",
            scope,
        )
        assert bad == [], screen


PHONE_SCREENS = ["card", "find", "manual", "fields", "units", "rename", "wizard", "storage", "projnew", "series", "propedit"]

PHONE_MEASURE = (
    """(scope) => {
  const KEEP = %r;
  const shown = (el) => { const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !el.closest('[hidden]') && el.checkVisibility({visibilityProperty: true}); };
  const out = [];
  const fields = 'input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]):not([type=hidden]), select, textarea';
  for (const el of document.querySelectorAll(scope.split(',').map((s) => s + ' ' + fields.split(', ').join(', ' + s + ' ')).join(', '))) {
    if (!shown(el) || el.closest(KEEP)) continue;
    const box = el.closest('.search, .pkgsel') || el;
    out.push({kind: 'field', what: el.tagName + ' ' + (el.getAttribute('name') || el.id), h: box.getBoundingClientRect().height,
      font: parseFloat(getComputedStyle(el).fontSize)});
  }
  for (const el of document.querySelectorAll(scope.split(',').map((s) => s + ' .seg button, ' + s + ' .seg a, ' + s + ' .chip-btn, ' + s + ' button.chip').join(', '))) {
    if (!shown(el) || el.closest(KEEP)) continue;
    const r = el.getBoundingClientRect();
    let h = r.height, w = r.width;
    for (const p of ['::before', '::after']) {
      const c = getComputedStyle(el, p);
      if (c.content && c.content !== 'none') { h = Math.max(h, parseFloat(c.height) || 0); w = Math.max(w, parseFloat(c.width) || 0); }
    }
    out.push({kind: 'target', what: (el.textContent || '').trim().slice(0, 20), h, w});
  }
  return out;
}"""
    % KEEP
)

SEG_CLIP = """() => [...document.querySelectorAll('#view .seg button, #view .seg a, #sheet .seg button, #view .chip-btn, #sheet .chip-btn')]
  .filter((e) => e.checkVisibility() && !e.closest('[hidden]') && e.getBoundingClientRect().width)
  .filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent.trim().slice(0, 30))"""


@pytest.mark.parametrize("screen", PHONE_SCREENS)
def test_forms_phone_fields_44_with_16_px_text_targets_44_nothing_sideways(fphone, server, screen):
    open_, scope = _screens(server)[screen]
    open_(fphone)
    assert fphone.evaluate("matchMedia('(pointer:coarse)').matches")
    out = fphone.evaluate(PHONE_MEASURE, scope + ",.top")
    assert any(o["kind"] == "field" for o in out), screen
    small = [(o["what"], o["h"], o.get("font")) for o in out if o["kind"] == "field" and (o["h"] < 43.5 or o["font"] < 16)]
    assert small == [], screen
    targets = [(o["what"], o["h"], o["w"]) for o in out if o["kind"] == "target" and (o["h"] < 43.5 or o["w"] < 43.5)]
    assert targets == [], screen
    assert fphone.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), screen
    assert fphone.evaluate(CLIP_LISTS) == [], screen
    assert fphone.evaluate(SEG_CLIP) == [], screen


@pytest.mark.parametrize("screen", ["card", "manual", "storage", "fields"])
def test_forms_bench_mode_fields_are_56(fdesk, server, screen):
    open_, scope = _screens(server)[screen]
    open_(fdesk)
    fdesk.evaluate("document.body.classList.add('benchmode')")
    fdesk.wait_for_timeout(150)
    heights = fdesk.evaluate(
        """(scope) => [...document.querySelectorAll(scope + ' .inp, ' + scope + ' .search, .top .search, ' + scope + ' .seg')]
          .filter((e) => e.checkVisibility() && !e.closest('[hidden]') && e.getBoundingClientRect().width)
          .map((e) => [e.tagName + '.' + String(e.className).slice(0, 20), e.getBoundingClientRect().height])""",
        scope,
    )
    assert heights, screen
    assert [h for h in heights if h[1] < 55.5] == [], screen


def test_forms_keep_size_containers_keep_their_fields(fdesk, server):
    _go(fdesk, "#/find")
    html = "".join(
        f'<div class="{cls}" id="{i}"><input class="inp" id="t-{n}"><input class="inp num" type="number" id="n-{n}">'
        f'<div class="row"><label class="search" id="s-{n}"><input></label></div><select class="inp" id="l-{n}"><option>a</option></select></div>'
        for n, (cls, i) in enumerate([("keepsize", "k"), ("activec", "a"), ("", "tst-root"), ("", "cam-body")])
    )
    html = '<div id="kwrap" style="display:block">' + html + '<input class="inp" id="plain"><input class="inp num" type="number" id="plainnum"></div>'
    fdesk.evaluate("(html) => document.getElementById('view').insertAdjacentHTML('afterbegin', html)", html)
    sizes = fdesk.evaluate(
        """() => Object.fromEntries([...document.querySelectorAll('[id^=t-],[id^=n-],[id^=s-],[id^=l-],#plain,#plainnum')].map((el) => {
          const r = el.getBoundingClientRect(); return [el.id, [r.width, r.height, parseFloat(getComputedStyle(el).fontSize)]]; }))"""
    )
    wrong = []
    for n in range(4):
        # a field 48 px with 16 px text; the 20 px number was 50 px high before (24 px line + 12 px padding)
        for key, want in ((f"t-{n}", [None, 48, 16]), (f"n-{n}", [120, 50, 20]), (f"s-{n}", [None, 48, None]), (f"l-{n}", [None, 48, 16])):
            got = [round(v) for v in sizes[key]]
            if any(w is not None and g != w for g, w in zip(got, want)):
                wrong.append((key, got, want))
    assert wrong == []
    assert round(sizes["plain"][1]) == 32 and round(sizes["plainnum"][1]) == 32 and sizes["plainnum"][0] < 120, sizes
    fdesk.evaluate("document.body.classList.add('benchmode')")
    fdesk.wait_for_timeout(150)
    bench = fdesk.evaluate(
        """() => [...document.querySelectorAll('[id^=t-],[id^=s-],#plain')].map((el) => el.getBoundingClientRect().height)"""
    )
    assert all(round(h) == 56 for h in bench), bench


@pytest.mark.parametrize("screen", ["card", "history", "find", "manual", "storage"])
def test_forms_desk_segmented_controls_are_as_wide_as_their_options(fdesk, server, screen):
    open_, scope = _screens(server)[screen]
    open_(fdesk)
    wide = fdesk.evaluate(
        """(scope) => [...document.querySelectorAll(scope + ' .seg')].filter((e) => e.checkVisibility() && !e.closest('[hidden]'))
          .map((e) => { const r = e.getBoundingClientRect(), p = e.parentElement.getBoundingClientRect();
            const inner = [...e.children].reduce((sum, c) => sum + c.getBoundingClientRect().width, 0);
            return [e.textContent.trim().slice(0, 30), Math.round(r.width), Math.round(p.width), Math.round(inner)]; })
          .filter(([, w, pw, inner]) => w > inner + 40 && w >= pw - 1)""",
        scope,
    )
    assert wide == [], screen



