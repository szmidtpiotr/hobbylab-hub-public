"""Stage 6 of the hub2 rollout, step 1 "foundation" (docs/wyglad-hub2.md).

Static checks of what the next steps build on: the tokens, the surface rule,
the one type scale, the system theme, the list row, the Boxes shelf and the Start screen
(stage 6B: the look variants are gone, one look remains).
"""
import json
import re
import struct
import zlib
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    _page,
    _pl,
    browser,
    server,
)

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"

NEW_KEYS = {
    "row.holds": ("zawiera {n}", "holds {n}"),
    "boxes.fill": ("{taken} z {all} przegródek zajętych", "{taken} of {all} compartments in use"),
    "boxes.fill_kids": ("{taken} z {all} kuwet zajętych", "{taken} of {all} trays in use"),
    "boxes.to_put": ("{n} do odłożenia", "{n} to put away"),
    "nav.start": ("Start", "Start"),
    "nav.short.start": ("Start", "Start"),
    "start.title": ("Magazyn", "Inventory"),
    "start.parts": None,
    "start.boxes": None,
    "start.waiting": ("Czeka na Ciebie", "Waiting for you"),
    "start.w.queue": None,
    "start.w.recovery": None,
    "start.w.assistant": None,
    "start.nothing": ("Nic nie czeka.", "Nothing is waiting."),
    "start.recent": ("Ostatnio ruszane", "Recently touched"),
    "start.recent_none": None,
    "start.all_parts": None,
    "start.add_photo": None,
}


def _read(name: str) -> str:
    return (HUB2 / name).read_text(encoding="utf-8")


def _css() -> str:
    return re.sub(r"/\*.*?\*/", "", _read("hub.css"), flags=re.S)


def test_stage6_texts_in_both_languages():
    pl = json.loads(_read("i18n/pl.json"))
    en = json.loads(_read("i18n/en.json"))
    for key, pair in NEW_KEYS.items():
        assert pl.get(key) and en.get(key), key
        if pair:
            assert (pl[key], en[key]) == pair, key


def test_stage6_tokens_in_both_themes():
    css = _css()
    dark = re.search(r"\.hl\{--paper:[^}]*\}", css).group(0)
    light = re.search(r"\.hl\.light\{--paper:[^}]*\}", css).group(0)
    for name in ("--paper", "--surface", "--raised", "--field", "--pop", "--ink", "--muted", "--faint",
                 "--line", "--line-strong", "--amber-ui", "--teal-ui", "--verm-ui", "--shadow-pop", "--scrim"):
        assert f"{name}:" in dark and f"{name}:" in light, name
    assert "--paper:#E9E5DD" in light and "--surface:#FFFFFF" in light
    # A window with content has the page tone (--sheet), so the cards and fields in it are
    # blocks one tone lighter, as on a page (owner, 2026-11-26: "the whole card is white").
    # Small floating layers without cards stay --pop; the camera overlay stays dark.
    assert "--sheet:#262420" in dark and "--sheet:#E9E5DD" in light
    assert re.search(r"#sheet \.sheet\{[^}]*background:var\(--sheet\)", css)
    assert re.search(r"\.pmain>\.what,\.pmain>\.pdisc\{background:var\(--surface\)", css)
    assert re.search(r"\.menu\{[^}]*background:var\(--pop\)", css)
    assert "--hud-bg" not in light


def test_stage6_surfaces_type_scale_and_labels():
    css = _css()
    assert css.count("border:1px solid") <= 12
    assert "text-transform:uppercase" not in css
    for step in ("xs", "sm", "md", "lg", "xl", "2xl", "num"):
        assert f"--fs-{step}:" in css and f"--lh-{step}:" in css
    assert re.search(r"body\.hl\.bigtext\{--fs-xs:", css)
    # outside the button scale, bench mode and the bench modules, every size is on the scale
    loose = [
        line for line in css.splitlines()
        if re.search(r"font(?:-size)?:[^;}]*\b\d+px", line)
        and not re.search(r"benchmode|keepsize|--ctl-font|pointer:coarse|@font-face", line)
    ]
    assert loose == [], loose[:5]


def test_stage6_theme_follows_the_system_by_default():
    core = _read("core.js")
    assert "localStorage.getItem('hub-theme') || 'system'" in core
    assert "THEME_COLOR = {dark: '#262420', light: '#E9E5DD'}" in core
    assert "applyTheme(localStorage.getItem(THEME_KEY) || 'system')" in _read("hub.js")
    assert "localStorage.getItem(THEME_KEY) || 'system'" in _read("settings.js")


def test_stage6_variant_switch_is_gone():
    core, hub, settings = _read("core.js"), _read("hub.js"), _read("settings.js")
    for fn in ("export function bigThumb(", "export const seenPart", "export const seenBox", "export function dropStaleLookKeys("):
        assert fn in core, fn
    for gone in ("VARIANTS", "setVariant", "readVariants", "export function variant(", "var-${name}-b"):
        assert gone not in core and gone not in hub and gone not in settings, gone
    assert "dropStaleLookKeys();" in hub
    assert "set-variant" not in settings and "variantRows" not in settings
    assert "home:" in core
    for name in ("boxes.js", "start.js", "find.js", "hub.css"):
        text = _read(name)
        assert "variant('" not in text and "var-list-b" not in text and "var-start-b" not in text and "var-boxes-b" not in text


# --- step 2: the list row (P6.2) ---------------------------------------------


def test_stage6_row_markup_and_css_are_placed_as_designed():
    core, css_raw = _read("core.js"), _read("hub.css")
    row = core[core.index("export function partRow("):core.index("export function rating(")]
    for needle in ("prow-main", "prow-sub", "prow-where", "ckdot", 'data-act="peek-full"', "prow-q",
                   "bigThumb(p.thumb, 160)"):
        assert needle in row, needle
    assert 'class="meta"' not in row and 'class="chip ck"' not in row
    assert "tile ?" not in row and "{tile" not in row and "body.var-" not in css_raw
    assert 'class="list partlist"' in _read("find.js") and "list col partlist" in _read("boxes.js")
    assert "partRow(card.row)" in _read("add.js") and "partRow(from)" in _read("card.js")


@pytest.fixture
def row_desk(browser, server):
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    _pl(page)
    yield page
    context.close()


@pytest.fixture
def row_phone(browser, server):
    context, page = _page(browser, server, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    _pl(page)
    yield page
    context.close()


def _find(page):
    page.goto(page.base + "#/find")
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap && document.querySelector('#view .prow')")
    page.evaluate("() => { hub.state.snap.parts[0].chk = true; hub.render(); }")
    page.wait_for_selector("#view .prow .ckdot")


def test_stage6_row_has_two_badges_a_name_link_and_a_check_diamond(row_desk):
    _find(row_desk)
    row = row_desk.locator("#view .partlist .prow:has(.ckdot)").first
    assert row.locator("a.nm[data-act=peek-full]").count() == 1
    assert row.locator(".ckdot[aria-label]").count() == 1
    assert row.locator(".chip.ck").count() == 0
    # the badges are the place (inside .prow-where, at most one chip) and the quantity (inside .prow-q)
    assert row.locator(".prow-where .chip").count() <= 1 and row.locator(".prow-q .chip").count() == 1
    assert row.locator(".chip").count() <= 2
    assert row.locator(".prow-q[aria-label]").count() == 1 and row.get_attribute("data-v")
    assert row_desk.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


def test_stage6_row_click_opens_the_peek(row_desk):
    _find(row_desk)
    row_desk.locator("#view .partlist .prow .th").first.click()
    row_desk.wait_for_selector(".peek, #sheet .sheet")
    assert row_desk.evaluate("hub.state.peek != null || hub.state.sheet?.kind === 'part-peek'")


def _columns(page):
    return page.evaluate(
        "() => { const t = [...document.querySelectorAll('#view .partlist .prow')].map(e => Math.round(e.getBoundingClientRect().left));"
        " return new Set(t).size; }"
    )


def test_stage6_list_is_one_column_of_rows_with_a_64px_photo(row_desk, row_phone):
    _find(row_desk)
    assert _columns(row_desk) == 1
    assert row_desk.evaluate("Math.round(document.querySelector('#view .partlist .prow .th').getBoundingClientRect().width)") == 64
    _find(row_phone)
    assert row_phone.evaluate("Math.round(document.querySelector('#view .partlist .prow .th').getBoundingClientRect().width)") == 56
    assert row_phone.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


# --- step 3: the Boxes screen (P6.3) ------------------------------------------


def _boxes(page, hash_="#/boxes"):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap && document.querySelector('#view .bxwrap')")


def _no_hscroll(page):
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


def test_stage6_boxes_is_a_shelf_of_tiles_without_a_tree(row_desk):
    _boxes(row_desk)
    assert row_desk.locator("#view .btree").count() == 0
    assert row_desk.locator("#view .bxwrap.solo").count() == 1
    tiles = row_desk.locator("#view .btile")
    assert tiles.count() >= 2
    # every tile has a picture (photo, mosaic, compartments) or the box icon — never an empty square
    for i in range(tiles.count()):
        tile = tiles.nth(i)
        assert tile.locator(".btile-img img, .btile-img .bmap, .btile-img .bicon").count() >= 1
        assert tile.locator(".btile-code").inner_text().strip()
    # the actions of the screen: add box, sort mode, fold all, a letter section, the "no box" tile
    assert row_desk.locator("#view [data-act=box-wizard][data-v='']").count() >= 1
    assert row_desk.locator("#view a[href='#/sort']").count() >= 2
    assert row_desk.locator("#view [data-act=box-fold-all]").count() == 1
    assert row_desk.locator("#view .bsec-head .sectog[data-act=box-section]").count() >= 1
    assert row_desk.locator("#view .btile.loose").count() == 1
    # numbers of the fill bar live only in its label
    bars = row_desk.locator("#view .btile .bfill")
    for i in range(bars.count()):
        assert bars.nth(i).get_attribute("aria-label")
    _no_hscroll(row_desk)


def test_stage6_box_page_is_one_box_over_the_whole_width(row_desk):
    _boxes(row_desk)
    box_id = row_desk.evaluate("hub.state.snap.boxes.find((b) => !b.parent && !b.recovery).id")
    _boxes(row_desk, f"#/box/{box_id}")
    row_desk.wait_for_selector("#view .bdetail")
    for act in ("box-find-open", "sort-into", "box-rename"):
        assert row_desk.locator(f"#view .bdetail [data-act={act}]").count() >= 1, act
    assert row_desk.locator("#view .bxwrap.solo").count() == 1
    assert row_desk.locator("#view .btree").count() == 0
    assert row_desk.locator("#view .bdetail").bounding_box()["width"] > 1000
    _no_hscroll(row_desk)


def test_stage6_boxes_phone_has_no_horizontal_scroll(row_phone):
    _boxes(row_phone)
    _no_hscroll(row_phone)
    # two columns: a tile is about half the width (the test data may hold a single box)
    assert row_phone.evaluate("document.querySelector('#view .btile').getBoundingClientRect().width") < 200


# --- step 4: the start screen (P6.6) ------------------------------------------


def _start(page, hash_="#/start"):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap && hub.state.status")
    page.wait_for_selector("#view .startscreen")


def test_stage6_start_files_and_css_are_placed_as_designed():
    hub, css = _read("hub.js"), _read("hub.css")
    assert "from './start.js'" in hub and "name: 'start'" in hub
    assert "{key: 'start', icon: 'home', href: '#/start'}" in hub
    assert "export function startView" in _read("start.js")
    assert css.index("Start (P6.6") < css.index("/* === Stage 3B")
    assert "route-start" not in css and "route-start" not in hub


def test_stage6_empty_hash_opens_start_and_find_is_unchanged(row_desk):
    row_desk.goto(row_desk.base)
    row_desk.wait_for_selector("#view .startscreen")
    assert row_desk.locator("#view .find").count() == 0
    row_desk.goto(row_desk.base + "#/find")
    row_desk.wait_for_selector("#view .find")
    assert row_desk.locator("#view .startscreen").count() == 0
    assert row_desk.locator("#view .prow").count() >= 1
    # the rail: Start first, Find under it
    items = row_desk.locator("#rail .navh ~ a.nav").evaluate_all("els => els.slice(0, 2).map(e => e.getAttribute('href'))")
    assert items == ["#/start", "#/find"]


def test_stage6_start_shows_waiting_recent_and_lists_and_hides_zero_rows(row_desk):
    _start(row_desk)
    view = row_desk.locator("#view")
    counts = row_desk.evaluate("hub.state.status.counts")
    assert counts["add_queue"] > 0
    view.locator(".startwaiting a.wrow[href='#/add']").wait_for()
    # rows at zero are gone, the card itself stays while something waits
    row_desk.evaluate("() => { hub.state.status.counts.recovery = 0; hub.render(); }")
    assert view.locator("a.wrow[href='#/recovery']").count() == 0
    assert view.locator("a.wrow[href='#/assistant']").count() == 0
    # everything at zero: one sentence, no card
    row_desk.evaluate("() => { hub.state.status.counts.add_queue = 0; hub.render(); }")
    assert view.locator(".startwaiting.card").count() == 0
    assert "Nic nie czeka" in view.locator(".startnone").inner_text()
    # the lists: six, "to check" last, a link into Find each
    links = view.locator(".startlists a.wl")
    assert links.count() == 6
    assert "list=check" in links.nth(5).get_attribute("href")
    assert view.locator(".startlists a.wl[href*='list=low']").count() == 1
    # recent: empty text without history, parts with it
    assert view.locator(".startrecent").count() == 1
    assert view.locator("a[href='#/sort']").count() >= 1 and view.locator("a[href='#/add/manual']").count() == 1


def test_stage6_start_recent_parts_come_from_the_history(row_desk):
    row_desk.route("**/api/history*", lambda route: route.fulfill(json={"entries": []}))
    _start(row_desk)
    assert row_desk.locator("#view .startrecent .prow").count() == 0
    assert "Tu pojawią się" in row_desk.locator("#view .startrecent").inner_text()
    row_desk.unroute("**/api/history*")
    pid = row_desk.evaluate("hub.state.snap.parts.find((p) => p.q.k === 'exact' && p.locs.length).id")
    entry = {"batch": 1, "changes": [{"entity": "part", "id": pid, "op": "update"}]}
    row_desk.route("**/api/history*", lambda route: route.fulfill(json={"entries": [entry, entry]}))
    row_desk.goto(row_desk.base + "#/find")
    row_desk.wait_for_selector("#view .find")
    row_desk.evaluate("() => { location.hash = '#/start'; }")
    row_desk.wait_for_selector("#view .startrecent .prow")
    assert row_desk.locator("#view .startrecent .prow").count() == 1  # distinct parts
    assert row_desk.locator("#view .startrecent .partlist").count() == 1


def test_stage6_start_phone_first_tab_is_start_and_no_horizontal_scroll(row_phone):
    _start(row_phone)
    first = row_phone.locator("#tabs .tab").first
    assert first.get_attribute("href") == "#/start"
    assert "on" in first.get_attribute("class").split()
    _no_hscroll(row_phone)
    # Find keeps the same tab lit
    row_phone.goto(row_phone.base + "#/find")
    row_phone.wait_for_selector("#view .find")
    assert "on" in row_phone.locator("#tabs .tab").first.get_attribute("class").split()


# --- stage 6B: one look, stale choices, a complete shelf, broken photos ----------

def _png() -> bytes:
    """A valid 1x1 PNG (a photo that does load)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\x00\x80\x80\x80")) + chunk(b"IEND", b"")


PNG = _png()


@pytest.fixture
def look_desk(browser, server):
    """A desk browser with the theme and the language set explicitly (not left to the machine)."""
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900}, service_workers="block")
    page.add_init_script(
        "localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'pl');"
        " if (!localStorage.getItem('hub-box-sections-shut')) localStorage.setItem('hub-box-sections-shut', '[]');"
    )
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(f"pageerror: {e}"))
    page.on("console", lambda m: page.problems.append(f"console: {m.text}") if m.type == "error" and "404" not in m.text and "ERR_NAME_NOT_RESOLVED" not in m.text else None)
    yield page
    context.close()


def test_stage6b_stale_variant_choices_are_dropped_and_screens_look_normal(look_desk):
    page = look_desk
    page.add_init_script(
        "for (const k of ['list', 'boxes', 'start']) localStorage.setItem('hub2-var-' + k, 'b');"
    )
    page.goto(page.base + "?var-list=b&var-boxes=b&var-start=b#/start")
    page.wait_for_function("window.hub && hub.state.snap && hub.state.status")
    page.wait_for_selector("#view .startscreen")
    assert page.evaluate("['list', 'boxes', 'start'].map((k) => localStorage.getItem('hub2-var-' + k))") == [None, None, None]
    assert "var-" not in page.evaluate("location.search")
    assert page.evaluate("[...document.body.classList].filter((c) => c.startsWith('var-') || c === 'route-start')") == []
    # Start: the overview, not the big search field
    assert page.locator("#view .startgrid").count() == 1 and page.locator("#start-q").count() == 0
    assert page.locator("#view .startsearch").count() == 0
    # Find: rows (a single column of 64 px photos), not tiles
    page.goto(page.base + "?var-list=b#/find")
    page.wait_for_function("document.querySelector('#view .prow')")
    assert page.evaluate("getComputedStyle(document.querySelector('#view .partlist')).display") != "grid"
    assert page.evaluate("Math.round(document.querySelector('#view .partlist .prow .th').getBoundingClientRect().width)") == 64
    # Boxes: the shelf, no tree
    page.goto(page.base + "?var-boxes=b#/boxes")
    page.wait_for_selector("#view .shelf .btile")
    assert page.locator("#view .btree").count() == 0 and page.locator("#view .bhome").count() == 0
    assert page.evaluate("location.search") == ""
    assert page.problems == []


def _boxes_with_extras(page):
    """The sample inventory plus: an empty top box, a tray inside it, a recovery root with one box."""
    page.goto(page.base + "#/boxes")
    page.wait_for_function("window.hub && hub.state.snap && document.querySelector('#view .shelf')")
    page.evaluate(
        """() => {
          const base = {photo: '', layout: null, full: false, own_sec: null, n: 0};
          const add = (b) => { hub.state.snap.boxes.push({...base, ...b}); hub.state.boxById.set(b.id, hub.state.snap.boxes.at(-1)); };
          add({id: 9001, code: 'Z90', name: 'Z90 Pusty', path: 'Z90 Pusty', parent: null, recovery: false});
          add({id: 9002, code: 'Z90/1', name: 'Kuweta', path: 'Z90 Pusty › Kuweta', parent: 9001, recovery: false});
          add({id: 9003, code: 'Odzysk', name: 'Odzysk', path: 'Odzysk', parent: null, recovery: true});
          add({id: 9004, code: 'Odzysk/9', name: 'Odzysk/9', path: 'Odzysk › Odzysk/9', parent: 9003, recovery: true});
          hub.render();
        }"""
    )


def test_stage6b_shelf_shows_every_box_and_the_count_adds_up(look_desk):
    page = look_desk
    _boxes_with_extras(page)
    data = page.evaluate(
        """() => {
          const snap = hub.state.snap;
          const tops = snap.boxes.filter((b) => b.parent == null && !b.recovery).map((b) => b.id);
          const root = snap.boxes.find((b) => b.recovery && b.parent == null);
          const rec = snap.boxes.filter((b) => b.parent === root.id).map((b) => b.id);
          const ids = (sel) => [...document.querySelectorAll(sel)].map((a) => Number(a.getAttribute('href').split('/').pop()));
          const notes = [...document.querySelectorAll('#view .shelf .btile-sub')].map((e) => Number(e.textContent.match(/\\d+/)[0]));
          return {tops, rec, shelf: ids('#view .shelf .btiles[id^=sec-bsec-] a.btile'), recShelf: ids('#view .shelf .bsec:not(:has(.btiles[id])) a.btile[href*="/box/"]'),
                  notes, header: Number(document.querySelector('#view .h1').textContent.match(/^\\s*(\\d+)/)[1]),
                  own: hub.ownBoxes ? hub.ownBoxes().length : null};
        }"""
    )
    assert data["tops"] and 9001 in data["tops"]
    assert sorted(data["shelf"]) == sorted(data["tops"]), "every top-level box has a tile, the empty one too"
    assert set(data["rec"]) <= set(data["recShelf"]) and 9004 in data["recShelf"], "every recovery box has a tile"
    assert 1 in data["notes"] and sum(data["notes"]) >= 1  # the tray inside the empty box Z90 (and the sample's) are named on tiles
    assert len(data["shelf"]) + sum(data["notes"]) == data["header"], "tiles + trays noted on tiles == the count in the title"
    # the empty box's tile says so, with a picture (icon) and no part counts
    tile = page.locator("#view a.btile[href='#/box/9001']")
    assert tile.locator(".btile-img .bicon").count() == 1
    assert "1 pudełko" in tile.locator(".btile-sub").inner_text()


def test_stage6b_folded_section_keeps_its_count_in_the_header(look_desk):
    page = look_desk
    _boxes_with_extras(page)
    head = page.locator("#view .bsec-head", has=page.locator(".bsec-code", has_text="Z")).first
    before = head.locator(".ct").inner_text()
    assert int(before) == 2  # the box Z90 and the tray inside it
    head.locator(".sectog").click()
    page.wait_for_function("!document.querySelector('#view a.btile[href=\"#/box/9001\"]')")
    folded = page.locator("#view .bsec-head", has=page.locator(".bsec-code", has_text="Z")).first
    assert folded.locator(".ct").inner_text() == before
    # the page title counts the sum of the section counts
    total = page.evaluate(
        "[...document.querySelectorAll('#view .bsec-head .ct')].reduce((n, e) => n + Number(e.textContent), 0)"
    )
    assert total == page.evaluate("Number(document.querySelector('#view .h1').textContent.match(/^\\s*(\\d+)/)[1])")


def test_stage6b_a_broken_box_photo_falls_back_to_the_picture_without_one(look_desk):
    page = look_desk
    page.route(re.compile(r"/media/broken-box\.png"), lambda r: r.fulfill(status=404, body="no"))
    page.route(re.compile(r"/media/broken-a\.png"), lambda r: r.fulfill(status=404, body="no"))
    page.route(re.compile(r"/media/good-b\.png"), lambda r: r.fulfill(status=200, content_type="image/png", body=PNG))
    _boxes_with_extras(page)
    page.evaluate(
        """() => {
          const snap = hub.state.snap;
          snap.boxes.find((b) => b.id === 9001).photo = '/media/broken-box.png?w=160';
          // a second box whose photo is broken but whose parts have photos: the mosaic comes next
          const base = {photo: '', layout: null, full: false, own_sec: null, n: 0, recovery: false};
          const add = (b) => { snap.boxes.push({...base, ...b}); hub.state.boxById.set(b.id, snap.boxes.at(-1)); };
          add({id: 9010, code: 'Z91', name: 'Z91 Zdjecia', path: 'Z91 Zdjecia', parent: null, photo: '/media/broken-box.png?w=160'});
          add({id: 9011, code: 'Z92', name: 'Z92 Mozaika', path: 'Z92 Mozaika', parent: null});
          add({id: 9012, code: 'Z93', name: 'Z93 Wszystkie zle', path: 'Z93 Wszystkie zle', parent: null});
          const src = snap.parts.find((p) => p.locs.length);
          const clone = (id, box, thumb) => { const p = JSON.parse(JSON.stringify(src)); p.id = id; p.thumb = thumb; p.locs = [{...src.locs[0], box}]; snap.parts.push(p); hub.state.byId.set(id, p); };
          clone(9101, 9010, '/media/good-b.png?w=160');
          clone(9102, 9011, '/media/broken-a.png?w=160');
          clone(9103, 9011, '/media/good-b.png?w=160');
          clone(9104, 9012, '/media/broken-a.png?w=160');
          hub.render();
        }"""
    )
    tile = lambda i: page.locator(f"#view a.btile[href='#/box/{i}'] .btile-img")  # noqa: E731
    for i in (9001, 9010, 9011, 9012):  # images are lazy: bring each tile into view so its photo is requested
        tile(i).scroll_into_view_if_needed()
    # no photo anywhere inside: the compartments drawing or the icon, never an empty square
    page.wait_for_function("document.querySelector(\"a.btile[href='#/box/9001'] .btile-img .bicon, a.btile[href='#/box/9001'] .btile-img .bmap\")")
    assert tile(9001).locator("img").count() == 0
    # photo broken, parts have photos: the mosaic
    page.wait_for_function("document.querySelector(\"a.btile[href='#/box/9010'] .btile-img .bmosaic\")")
    assert tile(9010).locator("img.bgrid-photo, .btile-img > img").count() == 0
    # one broken image inside a mosaic is dropped, the good one stays
    page.wait_for_function("document.querySelectorAll(\"a.btile[href='#/box/9011'] .bmosaic img\").length === 1")
    assert tile(9011).locator(".bmosaic").get_attribute("class").endswith("m1")
    # every image broken: down to the icon
    page.wait_for_function("document.querySelector(\"a.btile[href='#/box/9012'] .btile-img .bicon\")")
    assert tile(9012).locator("img").count() == 0
    assert page.problems == []
