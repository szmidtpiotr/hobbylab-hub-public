"""Stage 6B: look fixes found by looking at the real screens (docs/wyglad-hub2.md).

Browser tests on the small synthetic inventory of `test_hub2_stage3` (never a live server);
skipped when Chromium is missing. The theme is set explicitly in every test.

* Settings > Modules: no horizontal scroll with a long serial-port path in a driver status
  and in a device row, at 1440 and at 390;
* the part finder row on a phone with bench mode and big text: nothing overlaps;
* the peek has one visible quiet control to the full card on touch (and none with a mouse);
* the project chooser: "Ile" and its field stand on one line, left;
* History: every divider is drawn the same (a straight line of the same width);
* the "nowy" badge on a phone sits inside the search field, not across its border.
"""
import json
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import _page, browser, server  # noqa: F401  (fixtures are used by name)

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}
DESK = {"viewport": {"width": 1440, "height": 900}}
NAME = "Etap trzy opornik 0"
LONG = "/dev/serial/by-id/usb-1a86_USB_Serial_Adapter_with_a_very_long_name_0123456789-if00-port0"


def _make(browser, server, options, theme="light", bench=False, big=False):  # noqa: F811
    context, page = _page(browser, server, **options)
    page.touch = bool(options.get("has_touch"))
    init = f"localStorage.setItem('hub-theme', '{theme}');localStorage.setItem('hub-lang', 'pl');"
    if bench:
        init += "localStorage.setItem('hub-bench', 'on');"
    if big:
        init += "localStorage.setItem('hub-text', 'big');"
    context.add_init_script(f"try {{ {init} }} catch (e) {{}}")
    return context, page


def _go(page, hash_):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")


def _part_id(page):
    return page.evaluate(f"hub.state.snap.parts.find((p) => p.name === {NAME!r}).id")


# --- Settings > Modules ------------------------------------------------------------

BENCH = {
    "id": "b1",
    "name": "Stół testowy",
    "host": "bench-1",
    "version": "1.0",
    "online": True,
    "last_seen": "2026-11-26T10:00:00",
    "drivers": {
        "battery": {"ok": False, "error": f"could not open {LONG}"},
        "tester": {"ok": True},
    },
    "devices": [{"name": "USB Serial", "path": LONG, "kind": "serial", "module": None, "suggest": None}],
}


@pytest.mark.parametrize("options,label", [(DESK, "1440"), (PHONE, "390")])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_modules_settings_do_not_scroll_sideways(browser, server, options, label, theme):  # noqa: F811
    context, page = _make(browser, server, options, theme)
    page.route(
        "**/api/hub/benches",
        lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"benches": [BENCH]})),
    )
    try:
        _go(page, "#/settings/modules")
        page.wait_for_selector(".chips .chip.st")
        assert page.locator(".chips .chip.st", has_text="could not open").count() == 1
        extra = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert extra <= 0, f"{label}: the page scrolls sideways by {extra}px"
        chip = page.locator(".chips .chip.st", has_text="could not open").bounding_box()
        assert chip["x"] + chip["width"] <= options["viewport"]["width"] + 0.5
    finally:
        context.close()


# --- part finder on a phone with bench mode and big text ---------------------------

def test_part_finder_row_has_no_overlap_on_a_phone_with_bench_and_big_text(browser, server):  # noqa: F811
    context, page = _make(browser, server, PHONE, "dark", bench=True, big=True)
    try:
        _go(page, "#/start")
        box = page.evaluate("hub.state.snap.boxes.find((b) => b.name.includes('Karton S3')).id")
        _go(page, f"#/box/{box}")
        page.locator("#view [data-act=box-find-open]").first.click()
        page.wait_for_selector("#ch-part-q")
        page.fill("#ch-part-q", "Etap trzy")
        page.wait_for_selector(".chprow")
        # the live data has chips like "~1 · kończy się": put such a long one into every row
        page.evaluate(
            """() => document.querySelectorAll('#sheet .chprow .meta').forEach((m) => m.insertAdjacentHTML(
                'beforeend', '<span class="chip q-h">~1 · kończy się ▲ i jeszcze dłuższy opis</span>'))"""
        )
        page.wait_for_timeout(300)
        found = page.evaluate(
            """() => {
              const bad = [];
              const hit = (a, b) => {
                const A = a.getBoundingClientRect(), B = b.getBoundingClientRect();
                return Math.min(A.right, B.right) - Math.max(A.left, B.left) > 1
                  && Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top) > 1;
              };
              for (const row of document.querySelectorAll('#sheet .chprow')) {
                const pick = row.querySelector('.pick').getBoundingClientRect();
                const parts = [...row.querySelectorAll('.pick > *, .pick .meta > *, .chprow > a.pq')];
                for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
                  if (parts[i].contains(parts[j]) || parts[j].contains(parts[i])) continue;
                  if (hit(parts[i], parts[j])) bad.push(parts[i].className + ' x ' + parts[j].className);
                }
                for (const p of parts) if (p.getBoundingClientRect().right > pick.right + 1 && !p.matches('a.pq')) bad.push('outside ' + p.className);
              }
              return {bad, rows: document.querySelectorAll('#sheet .chprow').length,
                      sideways: document.documentElement.scrollWidth - innerWidth};
            }"""
        )
        assert found["rows"] >= 1
        assert found["bad"] == []
        assert found["sideways"] <= 0
    finally:
        context.close()


# --- the peek: a visible way to the full card on touch -----------------------------

def _open_peek(page):
    _go(page, "#/find?q=Etap trzy")
    page.wait_for_selector(".prow")
    row = page.locator(".prow", has=page.locator(f"a.nm:text-is('{NAME}')")).first
    row.evaluate("(el) => el.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(150)
    return row


def test_peek_on_touch_has_one_visible_quiet_control_to_the_full_card(browser, server):  # noqa: F811
    context, page = _make(browser, server, PHONE, "light")
    try:
        row = _open_peek(page)
        box = row.locator(".th").bounding_box()
        page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.wait_for_selector("#sheet .peekcard .ptoolbar")
        control = page.locator("#sheet .peekcard .peek-open")
        assert control.count() == 1
        assert control.is_visible()
        assert "quiet" in control.get_attribute("class")
        assert control.inner_text().strip() != ""
        # nothing of the toolbar runs off the screen (four controls, one of them the "more" menu)
        edge = page.evaluate(
            "[...document.querySelectorAll('#sheet .peekcard .ptoolbar > *')].map((e) => e.getBoundingClientRect().right)"
        )
        assert edge and max(edge) <= 390 + 0.5, edge
        # the one-primary rule of the peek is not touched: no primary button was added
        assert page.locator("#sheet .peekcard .ptoolbar .btn.pri").count() == 0
        part = _part_id(page)
        control.tap()
        page.wait_for_function(f"location.hash === '#/part/{part}'")
        page.wait_for_function("!document.querySelector('#sheet .peekcard')")
        page.wait_for_selector("#view .pcard")
    finally:
        context.close()


def test_peek_with_a_mouse_keeps_the_title_link_and_hides_the_extra_control(browser, server):  # noqa: F811
    context, page = _make(browser, server, DESK, "light")
    try:
        row = _open_peek(page)
        row.locator(".th").click()
        page.wait_for_selector("#sheet .peekcard .ptoolbar")
        assert page.locator("#sheet .peekcard .peek-open").count() == 1
        assert not page.locator("#sheet .peekcard .peek-open").is_visible()
        assert page.locator("#sheet .peekcard a.ptitle").is_visible()
    finally:
        context.close()


# --- the project chooser ----------------------------------------------------------

@pytest.mark.parametrize("options", [DESK, PHONE], ids=["1440", "390"])
def test_project_chooser_quantity_label_and_field_share_a_line(browser, server, options):  # noqa: F811
    context, page = _make(browser, server, options, "light")
    try:
        _go(page, "#/start")
        part = _part_id(page)
        _go(page, f"#/part/{part}")
        page.locator("#view .ptoolbar [data-act=menu-open]").first.click()
        page.locator("#menu [data-act=to-project]").click()
        page.wait_for_selector("#ch-project-n")
        page.wait_for_timeout(600)  # the sheet slides in on a phone
        label = page.locator("label.fld.row:has(#ch-project-n) > span").bounding_box()
        field = page.locator("#ch-project-n").bounding_box()
        sheet = page.locator("#sheet .sheet").bounding_box()
        assert field["x"] > label["x"] + label["width"] - 1, "the field is not beside its label"
        assert abs((label["y"] + label["height"] / 2) - (field["y"] + field["height"] / 2)) < 8
        assert label["x"] - sheet["x"] < 60, "the label is centred instead of on the left"
    finally:
        context.close()


# --- History dividers ------------------------------------------------------------

ENTRIES = [
    {
        "batch": f"b{i}",
        "at": f"2026-11-25T1{i}:00:00",
        "actor": "person",
        "reason": "",
        "changes": [change],
    }
    for i, change in enumerate(
        [
            {"entity": "part", "id": "PART", "op": "insert", "after": {"name": NAME}},
            {"entity": "location", "id": 999999, "op": "insert", "after": {"name": "Pudełko bez części"}},
            {"entity": "part", "id": "PART", "op": "insert", "after": {"name": NAME}},
            {"entity": "location", "id": 999998, "op": "insert", "after": {"name": "Inne pudełko"}},
        ],
        start=1,
    )
]


def test_history_dividers_are_all_drawn_the_same(browser, server):  # noqa: F811
    context, page = _make(browser, server, DESK, "light")
    try:
        _go(page, "#/start")
        part = _part_id(page)
        entries = json.loads(json.dumps(ENTRIES).replace('"PART"', str(part)))
        page.route(
            "**/api/history?*",
            lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"entries": entries})),
        )
        _go(page, "#/history")
        page.wait_for_selector(".hist")
        rows = page.evaluate(
            """() => [...document.querySelectorAll('.hist')].map((el, i, all) => {
              const r = el.getBoundingClientRect(), p = getComputedStyle(el, '::after');
              return {open: el.classList.contains('open'), last: el === el.parentElement.lastElementChild,
                      border: getComputedStyle(el).borderBottomWidth, radius: getComputedStyle(el).borderBottomLeftRadius,
                      left: r.left + parseFloat(p.left), right: r.right - parseFloat(p.right), h: p.height, content: p.content,
                      group: [...document.querySelectorAll('.hist')].indexOf(el)};
            })"""
        )
        assert any(r["open"] for r in rows) and any(not r["open"] for r in rows), rows
        lines = [r for r in rows if not r["last"]]
        assert lines, rows
        for r in lines:
            assert r["border"] == "0px", r
            assert r["h"] == "1px", r
        assert len({round(r["left"]) for r in lines}) == 1, lines
        assert len({round(r["right"]) for r in lines}) == 1, lines
    finally:
        context.close()


# --- the "nowy" badge on a phone -------------------------------------------------

@pytest.mark.parametrize("theme", ["light", "dark"])
def test_new_badge_on_a_phone_sits_inside_the_search_field(browser, server, theme):  # noqa: F811
    context, page = _make(browser, server, PHONE, theme)
    try:
        _go(page, "#/start")
        page.wait_for_selector(".newbadge.phone")
        badge = page.locator(".newbadge.phone").bounding_box()
        field = page.locator("#top label.search").bounding_box()
        assert badge["y"] >= field["y"] + 1 and badge["y"] + badge["height"] <= field["y"] + field["height"] - 1
        assert badge["x"] >= field["x"] and badge["x"] + badge["width"] <= field["x"] + field["width"]
        # once something is typed the badge steps aside (the clear button needs the room)
        page.fill("#q", "abc")
        assert not page.locator(".newbadge.phone").is_visible()
    finally:
        context.close()


# --- the department switch on a phone, the rail button in bench mode, the drag hint --------------

def _with_sections(page, n):
    """Give the snapshot `n` departments with long names and redraw."""
    page.evaluate(
        """(n) => {
          const s = hub.state.snap, base = s.sections[0];
          const names = ['Części', 'Narzędzia', 'Drony FPV', 'Modele drukowane 3D', 'Materiały eksploatacyjne', 'Kable i złącza'];
          s.sections = Array.from({length: n}, (_, i) => ({...base, id: 9000 + i, name: names[i % names.length]}));
          hub.state.sec = 'all';
          hub.render();
        }""",
        n,
    )
    page.wait_for_selector(".secbar button")


def _switch_problems(page, selector):
    return page.evaluate(
        """(sel) => {
          const bar = document.querySelector(sel), bad = [];
          const R = (e) => e.getBoundingClientRect();
          const kids = [...bar.children].filter((e) => e.getClientRects().length);
          const B = R(bar);
          for (const k of kids) {
            const r = R(k);
            if (r.right > B.right + 0.5 || r.left < B.left - 0.5) bad.push('outside ' + k.textContent.trim());
            if (k.scrollWidth > k.clientWidth + 1) bad.push('clipped ' + k.textContent.trim());
            if (r.height < 43.5 && matchMedia('(pointer: coarse)').matches) bad.push('short ' + r.height);
            const lines = Math.round(r.height / parseFloat(getComputedStyle(k).lineHeight));
            if (lines > 2 && r.height > 60) bad.push('wrapped ' + k.textContent.trim());
          }
          for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) {
            const a = R(kids[i]), b = R(kids[j]);
            if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) bad.push('overlap');
          }
          return {bad, sideways: document.documentElement.scrollWidth - visualViewport.width,
                  text: kids.every((k) => k.querySelector('.ct') ? true : true)};
        }""",
        selector,
    )


@pytest.mark.parametrize("n", [4, 6])
@pytest.mark.parametrize("mode", [(False, False), (True, True)], ids=["plain", "bench-big"])
def test_department_switch_fits_a_phone(browser, server, n, mode):  # noqa: F811
    context, page = _make(browser, server, PHONE, "light", bench=mode[0], big=mode[1])
    try:
        _go(page, "#/find")
        page.wait_for_selector(".prow")
        _with_sections(page, n)
        found = _switch_problems(page, ".secbar")
        assert found["bad"] == [], found
        assert found["sideways"] <= 0, found
        # every label keeps a gap from its count: the count is a separate box inside the button
        gaps = page.evaluate(
            """() => [...document.querySelectorAll('.secbar button')].map((b) => {
              const c = b.querySelector('.ct').getBoundingClientRect();
              const r = document.createRange(); r.selectNodeContents(b.firstChild);
              return c.left - r.getBoundingClientRect().right;
            })"""
        )
        assert all(g >= 4 for g in gaps), gaps
    finally:
        context.close()


@pytest.mark.parametrize("n", [4, 6])
def test_department_choice_in_manual_add_fits_a_phone(browser, server, n):  # noqa: F811
    context, page = _make(browser, server, PHONE, "light", bench=True, big=True)
    try:
        _go(page, "#/start")
        page.evaluate(
            """(n) => { const s = hub.state.snap, base = s.sections[0];
              s.sections = Array.from({length: n}, (_, i) => ({...base, id: 9000 + i, name: ['Części', 'Narzędzia', 'Drony FPV', 'Modele drukowane 3D', 'Materiały eksploatacyjne', 'Kable i złącza'][i]})); }""",
            n,
        )
        page.goto(page.base + "#/add/manual")
        page.wait_for_selector("[role=radiogroup] .segopt")
        page.wait_for_timeout(400)
        found = page.evaluate(
            """() => {
              const g = document.querySelector('[role=radiogroup]'), G = g.getBoundingClientRect(), bad = [];
              for (const k of g.children) { const r = k.getBoundingClientRect();
                if (r.right > G.right + 0.5 || r.right > visualViewport.width + 0.5) bad.push('outside ' + k.textContent.trim()); }
              return {bad, sideways: document.documentElement.scrollWidth - visualViewport.width};
            }"""
        )
        assert found["bad"] == [] and found["sideways"] <= 0, found
    finally:
        context.close()


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("narrow", [False, True], ids=["wide", "folded"])
def test_rail_fold_button_is_inside_the_rail_in_bench_mode(browser, server, theme, narrow):  # noqa: F811
    context, page = _make(browser, server, DESK, theme, bench=True)
    try:
        _go(page, "#/start")
        if narrow:
            page.evaluate("document.body.classList.add('narrow')")
        page.wait_for_timeout(300)
        rail = page.locator("#rail").bounding_box()
        btn = page.locator("#rail .railbtn").bounding_box()
        assert btn["x"] >= rail["x"] - 0.5 and btn["x"] + btn["width"] <= rail["x"] + rail["width"] - 4, (rail, btn)
        assert btn["y"] >= rail["y"] and btn["width"] >= 36
        clipped = page.evaluate("(() => { const r = document.querySelector('#rail').getBoundingClientRect(); const b = document.querySelector('#rail .railbtn').getBoundingClientRect(); return b.right > r.right; })()")
        assert not clipped
    finally:
        context.close()


def test_drag_hint_is_hidden_on_touch_and_shown_with_a_mouse(browser, server):  # noqa: F811
    for options, shown in ((PHONE, False), (DESK, True)):
        context, page = _make(browser, server, options, "light")
        try:
            _go(page, "#/start")
            # the hint's class is what the stylesheet keys on; the box page draws it for boxes with compartments
            page.evaluate("document.getElementById('view').insertAdjacentHTML('beforeend', '<p class=\"sm mut drag-hint\">x</p>')")
            assert page.locator(".drag-hint").is_visible() is shown
        finally:
            context.close()
    assert 'class="sm mut drag-hint"' in (HUB2 / "boxes.js").read_text(encoding="utf-8")
