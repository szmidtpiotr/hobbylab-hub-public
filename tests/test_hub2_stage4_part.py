"""Stage 4 of the hub2 rollout, P4.3: ONE "pick an existing part" window
(`choose-part`, docs/okna-wyboru-hub2.md 3.3 and 2b) instead of four copies.

Same style as `test_hub2_stage4_photo_sites`: static checks plus headless Chromium at
1440x900 and 390x844 (touch) against the throw-away server; every request is captured
and compared with what the old windows sent. Call sites: the box page ("put a part
here"), the contents of a thing (the finder embedded in `inside-add`), "Mount in…",
merge, a project line ("Wskaż część"), and the manual-add search (shared ranking only).
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import pytest

from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage3b_rest import _go as _project_go
from tests.test_hub2_stage3b_rest import rest  # noqa: F401
from tests.test_hub2_stage4_photo import NO_HSCROLL, PRI, _bench

NEW_KEYS = {
    "choose.part.title": ("Wskaż część", "Choose a part"),
    "choose.part.search": ("Szukaj w magazynie", "Search the inventory"),
    "choose.part.pick": ("Wybierz", "Choose"),
}

# --- static ----------------------------------------------------------------------------


def test_stage4_part_old_finders_are_gone_from_the_code():
    code = "".join(_read(n) for n in ("boxes.js", "card.js", "inside.js", "projects.js", "hub.js"))
    for gone in (
        "id=\"box-find\"", "id=\"merge-find\"", "id=\"inside-find\"", "'box-find':", "'merge-part':",
        "'box-put'", "'merge-pick'", "'inside-pick'", "'inside-into-pick'", "'pl-link-to'", "findHits", "mergeHits",
        "finderHits", "partPickRows", "onMergeFind", "onInsideFind", "onBoxFind", "el.id === 'merge-find'",
        "el.id === 'inside-find'", "el.id === 'box-find'",
    ):
        assert gone not in code, gone
    for name, want in (
        ("boxes.js", "openChooser('part'"), ("card.js", "openChooser('part'"), ("projects.js", "openChooser('part'"),
        ("inside.js", "embedChooser('part'"), ("inside.js", "openChooser('part'"),
        ("add.js", "matchParts("),
    ):
        assert want in _read(name), (name, want)
    # every call site goes through the one search
    assert "'pl-link': (sheet)" not in _read("projects.js")
    assert "export function matchParts" in _read("choose-part.js")
    assert "data-choose=\"part\" data-nodirty" in _read("choose-part.js")
    # no primary button in the window
    assert "btn pri" not in _read("choose-part.js")


def test_stage4_part_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en
    keys = set(re.findall(r"\bt\('([\w.]+)'", _read("choose-part.js")))
    assert {k for k in keys if k not in pl or k not in en} == set()
    code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read("choose-part.js"))
    assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code)


# --- fixtures and helpers ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def alike(server):  # noqa: F811
    """A part whose name is a look-alike of the seeded "BC547B" transistor."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = (await store.list_categories())[0].id
        part = await store.create_part("Tranzystor BC547 NPN uniwersalny", category)
        return part.id

    with ThreadPoolExecutor(max_workers=1) as pool:
        return {"id": pool.submit(asyncio.run, make()).result()}


@pytest.fixture(scope="module")
def many(server):  # noqa: F811
    """Eleven parts that all match one search (more than the window shows)."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = (await store.list_categories())[0].id
        for i in range(11):
            await store.create_part(f"Zebra uniwersalna {i}", category)

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, make()).result()


@pytest.fixture(params=["desk", "phone"])
def pg(request, alike):  # noqa: F811
    page = request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")
    page.idx = 0 if request.param == "desk" else 1  # each run uses its own parts: the server is shared
    return page


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _writes(seen, method, path_re):
    return [(m, urlparse(u).path, b) for m, u, b in seen if m == method and re.fullmatch(path_re, urlparse(u).path)]


def _wait(page, seen, method, path_re, n=1):
    for _ in range(60):
        if len(_writes(seen, method, path_re)) >= n:
            break
        page.wait_for_timeout(100)
    return _writes(seen, method, path_re)


def _body(write):
    return json.loads(write[2])


def _window_ok(page):
    page.wait_for_function("hub.state.sheet?.kind === 'choose-part'")
    page.wait_for_selector("#sheet #ch-part-q")
    sizes = page.evaluate(NO_HSCROLL)
    assert sizes["page"] <= page.viewport_size["width"] and sizes["sheet"] <= 0
    assert page.evaluate(PRI) == 0  # a pick list has no primary button
    assert page.locator("#sheet #ch-part-q[data-nodirty]").count() == 1


def _type(page, text):
    page.fill("#ch-part-q", text)
    page.wait_for_timeout(80)


def _rows(page):
    return page.locator("#sheet .chprow [data-act=ch-part-pick]")


def _row_ids(page):
    return page.evaluate("() => [...document.querySelectorAll('#sheet [data-act=ch-part-pick]')].map((e) => Number(e.dataset.v))")


def _part(page, name):
    return page.evaluate("(n) => hub.state.snap.parts.find((p) => p.name === n)?.id", name)


def _fresh(page, hash_):
    seen = _bench(page)
    _go(page, hash_)
    return seen


def _click_twice(page, locator):
    # a double tap: the second one must do nothing (one request)
    locator.evaluate("(el) => { el.click(); el.click(); }")


def _no_hscroll_in_the_window(page):
    sizes = page.evaluate(NO_HSCROLL)
    assert sizes["page"] <= page.viewport_size["width"]


# --- the one search ------------------------------------------------------------------------------


def test_stage4_part_match_parts_ranking(ldesk, server):
    _go(ldesk, "#/find")
    out = ldesk.evaluate(
        """async () => {
          const {matchParts} = await import('/hub2/choose-part.js');
          const ids = (list) => list.map((p) => p.id);
          const a = hub.state.snap.parts.find((p) => p.name === 'Etap trzy opornik 1');
          return {
            one: ids(matchParts('e')), exact: ids(matchParts('#' + a.id))[0], bare: ids(matchParts(String(a.id)))[0],
            text: matchParts('opornik').map((p) => p.name.length),
            skip: ids(matchParts('#' + a.id, {exclude: [a.id]})).includes(a.id),
            lone: ids(matchParts('e', {min: 1})).length > 0, id: a.id,
          };
        }"""
    )
    assert out["one"] == [] and out["lone"]  # from two characters (the manual add asks for one)
    assert out["exact"] == out["id"] == out["bare"]
    assert out["text"] == sorted(out["text"])  # shorter names higher
    assert out["skip"] is False


def test_stage4_part_bag_number_finds_that_part(ldesk, server):
    _go(ldesk, "#/find")
    got = ldesk.evaluate(
        """async () => {
          const {matchParts} = await import('/hub2/choose-part.js');
          const withBag = hub.state.snap.parts.find((p) => (p.lbl || []).length);
          if (!withBag) return null;
          return {want: withBag.id, got: matchParts(withBag.lbl[0]).map((p) => p.id)};
        }"""
    )
    if got is not None:  # the sample data may carry no bag labels
        assert got["want"] in got["got"]


def test_stage4_part_manual_add_ranks_like_the_window(ldesk, server):
    """The manual-add search uses the same function, so the same order comes out."""
    assert "matchParts(q, {min: 1}).slice(0, 5)" in _read("add.js")


# --- 1. box page: "put a part here" ---------------------------------------------------------------


def _box_find(page, box_id):
    seen = _fresh(page, f"#/box/{box_id}")
    page.wait_for_selector("#view .bdetail [data-act=box-find-open]")
    _tap(page, page.locator("#view .bdetail [data-act=box-find-open]").first)
    _window_ok(page)
    return seen


def test_stage4_part_box_put_makes_the_same_request_and_offers_undo(pg, extra, server):
    seen = _box_find(pg, extra["bare"])
    loose = _part(pg, f"Truncation test part {pg.idx}")
    assert pg.locator("#sheet h2").inner_text().startswith("Włóż część")
    assert pg.locator("#sheet a.linkish").get_attribute("href") == f"#/box/{extra['bare']}"
    _type(pg, f"Truncation test part {pg.idx}")
    assert _row_ids(pg) == [loose]
    row = _rows(pg).first
    assert "Włóż do" in row.inner_text()
    assert pg.locator("#sheet .chprow .chip.no").first.inner_text() == f"#{loose}"  # the quiet #id button
    _no_hscroll_in_the_window(pg)
    _click_twice(pg, row)
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{loose}/box")
    pg.wait_for_timeout(300)
    posts = _writes(seen, "POST", rf"/api/warsztat/parts/{loose}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": extra["bare"]}  # a loose part: no "from"
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    pg.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_part_box_put_moves_from_the_one_place_and_enter_picks_the_first_row(pg, extra, server):
    seen = _box_find(pg, extra["bare"])
    part = server["parts"][pg.idx]
    _type(pg, f"#{part}")
    assert _row_ids(pg)[0] == part  # "#id" puts exactly that part first
    pg.focus("#ch-part-q")
    pg.keyboard.press("Enter")
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": extra["bare"], "from": server["slot"]}
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")


def test_stage4_part_box_part_already_here_is_a_disabled_row(pg, server):
    seen = _box_find(pg, server["slot"])
    here = server["boxpart"]
    _type(pg, f"#{here}")
    row = _rows(pg).first
    assert row.is_disabled() and "już tu leży" in pg.locator("#sheet .chprow").first.inner_text()
    pg.focus("#ch-part-q")
    pg.keyboard.press("Enter")  # no enabled row: nothing is sent
    pg.wait_for_timeout(300)
    assert _writes(seen, "POST", r"/api/warsztat/parts/\d+/box") == []
    assert pg.evaluate("hub.state.sheet.kind") == "choose-part"
    # closing never asks "discard changes?"
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_part_box_window_shows_a_hint_then_none_and_typing_keeps_the_focus(pg, extra, server):
    _box_find(pg, extra["bare"])
    assert _rows(pg).count() == 0 and "Wpisz" in pg.locator("#ch-part-list").inner_text()
    pg.focus("#ch-part-q")
    pg.keyboard.type("Etap")
    pg.wait_for_selector("#sheet [data-act=ch-part-pick]")
    assert pg.evaluate("document.activeElement.id") == "ch-part-q"  # only the list is redrawn
    _type(pg, "zzzzqq")
    assert "Nie ma takiej części" in pg.locator("#ch-part-list").inner_text()
    _type(pg, "o")
    assert _rows(pg).count() == 0  # one character is not a search


def test_stage4_part_window_caps_the_list_at_eight(ldesk, extra, server, many):
    _box_find(ldesk, extra["bare"])
    _type(ldesk, "Zebra uniwersalna")
    assert _rows(ldesk).count() == 8
    assert "jeszcze 3" in ldesk.locator("#ch-part-list > p").inner_text()  # "…and 3 more"


# --- 2. contents of a thing: the finder embedded in "inside-add" -----------------------------------


def _inside_add(page, host):
    seen = _fresh(page, f"#/part/{host}")
    page.wait_for_selector("#view .pcard")
    page.evaluate("() => { hub.actions['inside-add'](); hub.render(); }")
    page.wait_for_function("hub.state.sheet?.kind === 'inside-add'")
    page.wait_for_selector("#sheet #ch-part-q")
    assert page.locator("#sheet form[data-form=inside-line]").count() == 1  # the line form stays
    assert page.locator("#sheet #ch-part-q[data-nodirty]").count() == 1
    return seen


def test_stage4_part_inside_add_embeds_the_finder_and_mounts_as_before(pg, server):
    host = server["host"]
    seen = _inside_add(pg, host)
    part = server["parts"][2]
    _type(pg, "Etap trzy opornik 2")
    assert _row_ids(pg) == [part]
    _no_hscroll_in_the_window(pg)
    _tap(pg, _rows(pg).first)
    # more than one piece: the amount is asked, as before
    pg.wait_for_function("hub.state.sheet?.kind === 'inside-amount'")
    pg.fill("#sheet [name=amount]", "1")
    _tap(pg, pg.locator("#sheet [data-form=inside-mount] button[type=submit]"))
    posts = _wait(pg, seen, "POST", rf"/api/hub/parts/{host}/inside")
    assert len(posts) == 1 and _body(posts[0]) == {"part": part, "amount": 1}


def test_stage4_part_inside_add_finder_leaves_out_the_open_thing_and_enter_picks(pg, server):
    host = server["host"]
    _inside_add(pg, host)
    _type(pg, "P34 host thing")
    assert host not in _row_ids(pg)
    _type(pg, f"#{server['parts'][1]}")
    assert _row_ids(pg)[0] == server["parts"][1]
    pg.focus("#ch-part-q")
    pg.keyboard.press("Enter")
    pg.wait_for_function("hub.state.sheet?.kind === 'inside-amount'")


# --- 3. "Mount in…" from the card ---------------------------------------------------------------------


def test_stage4_part_mount_in_opens_the_window_and_mounts_as_before(pg, server):
    part = server["resistor"]
    seen = _fresh(pg, f"#/part/{part}")
    pg.wait_for_selector("#view .pcard")
    pg.evaluate("() => hub.actions['inside-into']()")
    pg.evaluate("() => hub.render()")
    _window_ok(pg)
    assert "W której rzeczy" in pg.locator("#sheet h2").inner_text()
    _type(pg, "P34 host thing")
    assert server["host"] in _row_ids(pg) and part not in _row_ids(pg)  # the open part is left out
    _type(pg, f"#{server['host']}")
    pg.focus("#ch-part-q")
    pg.keyboard.press("Enter")
    pg.wait_for_function("hub.state.sheet?.kind === 'inside-amount'")
    assert pg.evaluate("hub.state.sheet.host") == server["host"] and pg.evaluate("hub.state.sheet.part") == part
    pg.fill("#sheet [name=amount]", "1")
    _tap(pg, pg.locator("#sheet [data-form=inside-mount] button[type=submit]"))
    posts = _wait(pg, seen, "POST", rf"/api/hub/parts/{server['host']}/inside")
    assert len(posts) == 1 and _body(posts[0]) == {"part": part, "amount": 1}


# --- 4. merge ---------------------------------------------------------------------------------------------


def _merge_open(page, name):
    seen = _fresh(page, "#/find")
    part = _part(page, name)
    _go(page, f"#/part/{part}")
    page.wait_for_selector("#view .pcard")
    page.evaluate("() => hub.actions['merge-open']()")
    page.evaluate("() => hub.render()")
    _window_ok(page)
    return seen, part


def test_stage4_part_merge_empty_field_shows_lookalikes_and_pick_opens_the_confirmation(pg, server, alike):
    seen, boxed = _merge_open(pg, "Tranzystor BC547B NPN TO-92")
    assert pg.locator("#sheet .sheet > button.back").count() == 0
    # an empty field: the look-alikes, with their heading
    assert _row_ids(pg) == [alike["id"]]
    assert "podobne w magazynie" in pg.locator("#ch-part-list").inner_text().lower()
    assert "To ta sama" in _rows(pg).first.inner_text()
    _type(pg, "Tranzystor")
    assert alike["id"] in _row_ids(pg) and boxed not in _row_ids(pg)
    _tap(pg, _rows(pg).first)
    pg.wait_for_function("hub.state.sheet?.kind === 'merge-confirm'")
    assert pg.evaluate("[hub.state.sheet.from, hub.state.sheet.into]") == [boxed, alike["id"]]
    # Back returns to the finder with what was typed
    _tap(pg, pg.locator("#sheet .sheet > button.back"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-part'")
    assert pg.input_value("#ch-part-q") == "Tranzystor"
    assert pg.locator("#sheet .sheet > button.back").count() == 0
    assert _writes(seen, "POST", r"/api/warsztat/parts/\d+/merge") == []  # nothing was merged
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_part_merge_hash_id_first_and_enter_picks(pg, server, alike):
    _merge_open(pg, "Tranzystor BC547B NPN TO-92")
    _type(pg, f"#{alike['id']}")
    assert _row_ids(pg)[0] == alike["id"]
    pg.focus("#ch-part-q")
    pg.keyboard.press("Enter")
    pg.wait_for_function("hub.state.sheet?.kind === 'merge-confirm'")
    assert pg.evaluate("hub.state.sheet.into") == alike["id"]


# --- 5. project line: "Wskaż część" ------------------------------------------------------------------------


def _link_open(page, rest):
    seen = _bench(page)
    _project_go(page, f"#/project/{rest['pid']}")
    page.evaluate("(id) => { hub.actions['pl-link'](String(id)); hub.render(); }", rest["line"])
    _window_ok(page)
    return seen


def test_stage4_part_project_link_picks_and_unlinks_with_the_same_request(pg, rest):
    seen = _link_open(pg, rest)
    line = rest["line"]
    path = rf"/api/hub/projects/items/{line}"
    assert pg.locator("#sheet .sheet > button.back").count() == 0
    # an empty field: the available parts and the candidates (not a bare hint)
    assert _rows(pg).count() >= 1 and "Wpisz" not in pg.locator("#ch-part-list").inner_text()
    assert pg.locator("#sheet [data-act=ch-part-extra]").count() == 0  # not linked yet: no unlink row
    target = rest["parts"][1]
    _type(pg, f"#{target}")
    assert _row_ids(pg)[0] == target
    _click_twice(pg, _rows(pg).first)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_timeout(300)
    patches = _writes(seen, "PATCH", path)
    assert len(patches) == 1 and _body(patches[0]) == {"part_id": target}
    # linked now: "Odepnij część" is the quiet row above the list, and it unlinks
    pg.evaluate("(id) => { hub.actions['pl-link'](String(id)); hub.render(); }", line)
    _window_ok(pg)
    extra_row = pg.locator("#sheet [data-act=ch-part-extra]")
    assert extra_row.count() == 1 and extra_row.inner_text() == "Odepnij część"
    assert "pri" not in extra_row.get_attribute("class").split()
    _tap(pg, extra_row)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    patches = _writes(seen, "PATCH", path)
    assert len(patches) == 2 and _body(patches[1]) == {"part_id": None}


def test_stage4_part_project_link_enter_picks_the_first_row(pg, rest):
    seen = _link_open(pg, rest)
    line = rest["line"]
    _type(pg, "Etap trzy opornik 0")
    first = _row_ids(pg)[0]
    pg.focus("#ch-part-q")
    pg.keyboard.press("Enter")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    patches = _writes(seen, "PATCH", rf"/api/hub/projects/items/{line}")
    assert len(patches) == 1 and _body(patches[0]) == {"part_id": first}
    # leave the line as it was
    pg.evaluate("async (id) => { await fetch(`/api/hub/projects/items/${id}`, {method: 'PATCH', headers: {'content-type': 'application/json'}, body: JSON.stringify({part_id: null})}); }", line)


# --- the window itself ------------------------------------------------------------------------------------------


def test_stage4_part_escape_with_a_caller_sheet_is_not_asked(ldesk, server, extra):
    """The search field is not data (`data-nodirty`): closing a window with typed text never asks."""
    _box_find(ldesk, extra["bare"])
    _type(ldesk, "Etap")
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    assert ldesk.locator("#sheet .discard").count() == 0
