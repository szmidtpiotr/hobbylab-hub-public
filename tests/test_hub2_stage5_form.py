"""Stage 5 of the hub2 rollout, step 1 (docs/formularz-czesci-hub2.md, sections 2 and 3): the
shared part fields (`part-form.js`), the shared quantity control (`qty.js`), the focus fix of the
radio segmented control (`.segopt`) and the "changed" marker of the unsaved-changes guard.

The components are drawn into a test form on a hub2 page (dynamic import), so they are checked
on their own before any caller uses them; the callers have their own files.
"""

import json
import os
import re

import pytest

from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, ldesk, lphone  # noqa: F401

RECORD = os.environ.get("STAGE5_RECORD") == "1"

NEW_KEYS = {
    "qty.kind": ("Rodzaj ilości", "Kind of amount"),
    "qty.some_hint": ("Nie liczysz — karta powie „jest”.", "You don't count them — the card says “in stock”."),
    "pf.more": ("Więcej pól", "More fields"),
}

# The radio segmented control (camera settings "rotate") and the rail's PL/EN switch, measured with
# STAGE5_RECORD=1 on the code before step 1 (commit 25a8ebd): the look must not change.
# Re-recorded in stage 6 step 1 (new tokens; the browser's default light scheme now shows
# the light theme, because an empty theme choice follows the system).
SEG_LOOK = json.loads(r'''{"desk": {"plain": [[[34, 26, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [34, 26, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "10px", "13px"]], [[42, 26, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [42, 26, "rgb(255, 255, 255)", "rgb(23, 24, 26)", "10px", "13px"]], [[47, 26, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [47, 26, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "10px", "13px"]]], "plainSeg": [133, 32, "rgb(243, 240, 234)", "rgb(23, 24, 26)", "3px", "16px"], "keep": [[[42, 40, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [42, 40, "rgb(255, 255, 255)", "rgb(23, 24, 26)", "14px", "13px"]], [[50, 40, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [50, 40, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "14px", "13px"]]], "lang": [[81, 32, "rgb(243, 240, 234)", "rgb(23, 24, 26)", "3px", "16px"], [37, 26, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "10px", "14px"], [36, 26, "rgb(255, 255, 255)", "rgb(23, 24, 26)", "10px", "14px"]]}, "phone": {"plain": [[[35, 44, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [35, 44, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "10px", "14px"]], [[44, 44, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [44, 44, "rgb(255, 255, 255)", "rgb(23, 24, 26)", "10px", "14px"]], [[50, 44, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [50, 44, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "10px", "14px"]]], "plainSeg": [139, 50, "rgb(243, 240, 234)", "rgb(23, 24, 26)", "3px", "16px"], "keep": [[[43, 44, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [43, 44, "rgb(255, 255, 255)", "rgb(23, 24, 26)", "14px", "14px"]], [[52, 44, "rgba(0, 0, 0, 0)", "rgb(23, 24, 26)", "0px", "16px"], [52, 44, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "14px", "14px"]]], "lang": [[0, 0, "rgb(243, 240, 234)", "rgb(23, 24, 26)", "3px", "16px"], [0, 0, "rgba(0, 0, 0, 0)", "rgb(74, 78, 85)", "10px", "14px"], [0, 0, "rgb(255, 255, 255)", "rgb(23, 24, 26)", "10px", "14px"]]}}''')


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


# --- static ----------------------------------------------------------------------------


def test_stage5_form_modules_exist_and_export_the_api():
    form = _read("part-form.js")
    for name in ("export const MAIN", "export const MORE", "export function partFieldsHtml", "export function readPartFields",
                 "export function partChanges", "export function registerPartForm", "export function sectionChanged",
                 "export function makeActions", "'pf-cat-pick'"):
        assert name in form, name
    assert "openChooser('cat'" in form and "catField(" in form  # the shared window, never an own list
    assert not re.search(r"<select[^>]*name=\"category\"", form)
    qty = _read("qty.js")
    for name in ("export function qtyControl", "export function readQty", "export function qtyFromPayload",
                 "export function qtyToPayload", "export function makeActions", "'qty-step'", "name = 'qkind'", 'type="radio"'):
        assert name in qty, name
    hub = _read("hub.js")
    assert "part-form.js" in hub and "qty.js" in hub
    assert "[data-changed]" in hub  # the guard knows a field changed through a picker


def test_stage5_form_css_keeps_radios_focusable():
    css = _read("hub.css")
    assert ".segopt input{display:none}" not in css
    assert re.search(r"\.segopt input:focus-visible\+span\{outline:2px solid var\(--teal-t\)", css)
    assert ".qtyc:has(" in css


def test_stage5_form_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en, key
    for name in ("part-form.js", "qty.js"):
        keys = set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        assert {k for k in keys if k not in pl or k not in en} == set(), name
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name


# --- a test form on a hub2 page --------------------------------------------------------------

MOUNT = """async ([html, sheet]) => {
  if (sheet) { hub.state.sheet = {kind: 'more'}; hub.render(); await new Promise((r) => setTimeout(r, 300)); }
  const host = document.createElement('form');
  host.className = 'col form'; host.dataset.form = 'stage5-test'; host.id = 'stage5';
  host.innerHTML = html;
  (sheet ? document.querySelector('#sheet .sheet') : document.getElementById('view')).prepend(host);
}"""


def _mount(page, js_html, *, sheet=False):
    """Draw `js_html` (a JS expression using `pf` = part-form.js and `q` = qty.js) into a test form."""
    html = page.evaluate(
        "async (code) => { const pf = await import('/hub2/part-form.js'); const q = await import('/hub2/qty.js'); return eval(code); }",
        js_html,
    )
    page.evaluate(MOUNT, [html, sheet])
    return html


def _data(page):
    return page.evaluate(
        "async () => { const pf = await import('/hub2/part-form.js'); const q = await import('/hub2/qty.js');"
        " const d = new FormData(document.getElementById('stage5')); return {f: pf.readPartFields(d), q: q.readQty(d)}; }"
    )


SEG_PROBE = """() => {
  const out = {};
  const probe = document.createElement('div');
  probe.id = 'segprobe';
  probe.innerHTML = `<div class="col"><div class="seg">${[0, 90, 180].map((d) => `<label class="segopt"><input type="radio" name="rot" value="${d}"${d === 90 ? ' checked' : ''}><span>${d}°</span></label>`).join('')}</div></div>
    <div class="col keepsize" id="cam-body"><div class="seg">${[0, 90].map((d) => `<label class="segopt"><input type="radio" name="rot2" value="${d}"${d === 0 ? ' checked' : ''}><span>${d}°</span></label>`).join('')}</div></div>`;
  document.getElementById('view').prepend(probe);
  const look = (el) => { const b = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return [Math.round(b.width), Math.round(b.height), s.backgroundColor, s.color, s.paddingLeft, s.fontSize]; };
  out.plain = [...probe.querySelectorAll('.col:first-child .segopt')].map((l) => [look(l), look(l.querySelector('span'))]);
  out.plainSeg = look(probe.querySelector('.col:first-child .seg'));
  out.keep = [...probe.querySelectorAll('#cam-body .segopt')].map((l) => [look(l), look(l.querySelector('span'))]);
  const lang = document.querySelector('.rail .prefs .seg');
  out.lang = lang ? [look(lang), ...[...lang.querySelectorAll('button')].map(look)] : null;
  probe.remove();
  return out;
}"""


def test_stage5_form_segmented_controls_look_the_same(pg):
    # SEG_LOOK was measured in the light theme (stage 6A): say so, whatever the default is.
    pg.context.add_init_script("localStorage.setItem('hub-theme', 'light')")
    pg.reload()  # the fixture's page is already open: a hash change alone would not run the script
    _go(pg, "#/find")
    now = pg.evaluate(SEG_PROBE)
    key = "desk" if pg.viewport_size["width"] > 500 else "phone"
    if RECORD:
        print(f"\nSEG_LOOK[{key!r}] = {json.dumps(now)}")
        return
    assert now == SEG_LOOK[key]


QTY_ALL = "q.qtyControl({kind: 'exact', n: 3}, {approx10: true})"


def test_stage5_form_quantity_chips_steps_and_kinds(pg):
    _go(pg, "#/find")
    _mount(pg, QTY_ALL)
    box = pg.locator("#stage5 .qtyc")
    num = box.locator("input[name=n]")
    def press(sel):
        loc = box.locator(sel)
        if pg.viewport_size["width"] < 500:
            loc.tap()
        else:
            loc.click()
    press("[data-act=qty-step][data-v='1']")
    assert num.input_value() == "4"
    press("[data-act=qty-step][data-v='+5']")
    assert num.input_value() == "9"
    press("[data-act=qty-step][data-v='-1']")
    assert num.input_value() == "8"
    # counted: "+5 +10 +50" shown, "~" chips hidden
    assert box.locator(".qx").is_visible() and not box.locator(".qa").is_visible()
    assert not box.locator(".qsome").is_visible()
    # "about" with an amount above 1 keeps it; the "~" chips set the number
    press("label.segopt:has(input[value=approx])")
    assert num.input_value() == "8"
    assert box.locator(".qa").is_visible() and not box.locator(".qx").is_visible()
    press("[data-act=qty-step][data-v='=50']")
    assert num.input_value() == "50"
    # "there are some": no number, no chips, the hint
    press("label.segopt:has(input[value=some])")
    assert not num.is_visible() and not box.locator(".qa").is_visible() and box.locator(".qsome").is_visible()
    assert _data(pg)["q"] == {"kind": "some", "n": None}
    # back to "about" from 0 or 1: 10 (the old manual form's rule)
    press("label.segopt:has(input[value=exact])")
    num.fill("1")
    press("label.segopt:has(input[value=approx])")
    assert num.input_value() == "10"
    assert _data(pg)["q"] == {"kind": "approx", "n": 10}
    # an empty number reads as null, not 0
    num.fill("")
    assert _data(pg)["q"] == {"kind": "approx", "n": None}
    assert pg.evaluate("() => document.getElementById('stage5').isConnected")  # nothing was redrawn


def test_stage5_form_quantity_payload_round_trip(ldesk):
    _go(ldesk, "#/find")
    out = ldesk.evaluate(
        """async () => { const q = await import('/hub2/qty.js');
        return [q.qtyFromPayload({amount: 5}), q.qtyFromPayload({amount: 40, instock_unknown: true}),
                q.qtyFromPayload({amount: 0, instock_unknown: true}), q.qtyFromPayload({amount: 100, bucket: 'dużo'}),
                q.qtyToPayload({kind: 'exact', n: 5}), q.qtyToPayload({kind: 'approx', n: 40}), q.qtyToPayload({kind: 'some', n: null})]; }"""
    )
    assert out == [
        {"kind": "exact", "n": 5}, {"kind": "approx", "n": 40}, {"kind": "some", "n": ""}, {"kind": "approx", "n": 100},
        {"amount": 5, "instock_unknown": False, "bucket": ""}, {"amount": 40, "instock_unknown": True, "bucket": ""},
        {"amount": 0, "instock_unknown": True, "bucket": ""},
    ]


def test_stage5_form_quantity_row_fields_not_taller_than_its_buttons(pg):
    _go(pg, "#/find")
    _mount(pg, QTY_ALL)
    sizes = pg.evaluate(
        """() => { const box = document.querySelector('#stage5 .qtyc');
        const h = (e) => Math.round(e.getBoundingClientRect().height);
        return {seg: h(box.querySelector('.seg')), num: h(box.querySelector('input[name=n]')),
                buttons: [...box.querySelectorAll('.btn, .chip-btn')].filter((e) => e.checkVisibility()).map(h)}; }"""
    )
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    tallest = max(sizes["buttons"])
    assert sizes["num"] <= max(tallest, hit) + 1 and sizes["seg"] <= max(tallest, hit) + 1, sizes
    assert abs(sizes["num"] - hit) <= 1 and abs(sizes["seg"] - hit) <= 1, sizes


def test_stage5_form_quantity_radios_take_the_keyboard(ldesk):
    _go(ldesk, "#/find")
    _mount(ldesk, QTY_ALL)
    ldesk.locator("#stage5 input[name=qkind][value=exact]").focus()
    assert ldesk.evaluate("() => document.activeElement.value") == "exact"
    ldesk.keyboard.press("ArrowRight")
    assert ldesk.evaluate("() => document.activeElement.value") == "approx"
    assert ldesk.locator("#stage5 input[value=approx]").is_checked()
    ldesk.keyboard.press("Tab")  # the "−" button, then the number
    assert ldesk.evaluate("() => document.activeElement.dataset.v") == "-1"
    ldesk.keyboard.press("Tab")
    assert ldesk.evaluate("() => document.activeElement.name") == "n"


ALL_FIELDS = """pf.partFieldsHtml({name: 'BC547', section: '1', category: '', description: 'NPN', manufacturer: 'ON', mpn: 'BC547B',
  package: 'TO-92', mount: 'THT', notes: 'Uwaga', datasheet_url: '', shop_url: ''}, {form: 'stage5-test'})"""


def test_stage5_form_part_fields_draw_and_read_back(pg):
    _go(pg, "#/find")
    _mount(pg, ALL_FIELDS)
    got = _data(pg)["f"]
    assert got == {"name": "BC547", "section": "1", "category": "", "categoryText": "", "description": "NPN",
                   "manufacturer": "ON", "mpn": "BC547B", "package": "TO-92", "mount": "THT", "notes": "Uwaga",
                   "datasheet_url": "", "shop_url": ""}
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    heights = pg.evaluate(
        "() => [...document.querySelectorAll('#stage5 input.inp, #stage5 select.inp')].map((e) => Math.round(e.getBoundingClientRect().height))"
    )
    assert heights and all(abs(h - hit) <= 1 for h in heights), heights
    assert abs(pg.locator("#stage5 [data-pf-section] .seg").bounding_box()["height"] - hit) <= 1
    # the groups: "main" holds name, department and category; "more" the rest; folded behind "More fields"
    split = pg.evaluate(
        """async () => { const pf = await import('/hub2/part-form.js'); const v = {name: 'x'};
        const names = (h) => [...h.matchAll(/name="([a-z_]+)"/g)].map((m) => m[1]).filter((n, i, a) => a.indexOf(n) === i);
        return [names(pf.partFieldsHtml(v, {form: 'a', group: 'main'})), names(pf.partFieldsHtml(v, {form: 'a', group: 'more'})),
                pf.partFieldsHtml(v, {form: 'a', group: 'more', fold: true}).includes('<details class="pfmore"')]; }"""
    )
    assert split[0] == ["name", "section", "category"]
    assert split[1] == ["description", "manufacturer", "mpn", "package", "mount", "notes", "datasheet_url", "shop_url"]
    assert split[2] is True


def test_stage5_form_changed_marker_makes_a_sheet_ask_before_closing(ldesk):
    _go(ldesk, "#/find")
    _mount(ldesk, "'<div class=\"fld\" data-changed><span>x</span></div>'", sheet=True)
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_selector("#sheet .discard")
    ldesk.locator("#sheet .discard [data-act=sheet-discard]").click()
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
