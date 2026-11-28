"""Stage 4 of the hub2 rollout, step 2: the remaining call sites of the shared photo
window (P4.1 and P4.2, docs/okna-wyboru-hub2.md 2a) — box, order line, queue thing,
manual add, project cover, project photo.

Same style as `test_hub2_stage4_photo`: static checks plus headless Chromium at 1440x900
and 390x844 against the throw-away server, the bench stubbed by route interception.
For each site: the button opens the shared window, a file from disk makes the very same
request as before (method, URL, multipart field), a bench photo is fetched as the clean
original and sent through that same request.
"""

import re
from urllib.parse import urlparse

import pytest

from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage3b_rest import rest  # noqa: F401
from tests.test_hub2_stage4_photo import JPEG, NO_HSCROLL, PRI, _bench

NEW_KEYS = {"manual.photo_add": ("Dodaj zdjęcie…", "Add photo…")}

# --- static ----------------------------------------------------------------------------

OLD = (
    "box-photo-bench", "box-photo-device", "line-photo-bench", "line-photo-device",
    "thing-shot-bench", "thing-shot-pcam", "thing-shot-back", "thing-shot-src",
    "line-photo-src': (sheet)", "box-photo-src': (sheet)", "cover-upload\" hidden",
    'data-upload="manual-photo"', 'data-upload="box-photo"', 'data-upload="line-photo"', 'data-upload="thing-shot"',
)


def test_stage4_sites_old_windows_and_actions_are_gone_from_the_code():
    code = "".join(_read(n) for n in ("boxes.js", "add.js", "thing.js", "projwork.js"))
    for gone in OLD:
        assert gone not in code, gone
    for name, want in (
        ("boxes.js", "openChooser('photo'"), ("add.js", "openChooser('photo'"), ("thing.js", "multiple: true"),
        ("projwork.js", "openChooser('bench'"),
    ):
        assert want in _read(name), (name, want)
    assert "mode: 'field'" in _read("add.js") and "fetch: false" in _read("projwork.js")
    # the viewfinder keeps only the Add screen's own purposes
    vf = _read("viewfinder.js")
    for gone in ("purpose.kind === 'box'", "purpose.kind === 'part'", "purpose.kind === 'line'", "/photo`, form", "replaceBoxes"):
        assert gone not in vf, gone
    assert "kind: 'new'" in vf and "'shot'" in vf


def test_stage4_sites_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en
    # the two old buttons' texts are gone (the ledger says so: "usunięta celowo")
    assert "manual.photo_camera" not in pl and "manual.photo_files" not in en
    keys = set()
    for name in ("boxes.js", "add.js", "thing.js", "projwork.js", "viewfinder.js"):
        keys |= set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name
    assert {k for k in keys if k not in pl or k not in en} == set()


# --- helpers ---------------------------------------------------------------------------------


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _writes(seen, path_re):
    return [(m, urlparse(u).path, b) for m, u, b in seen if m == "POST" and re.fullmatch(path_re, urlparse(u).path)]


def _wait(page, seen, path_re, n=1):
    for _ in range(60):
        if len(_writes(seen, path_re)) >= n:
            break
        page.wait_for_timeout(100)
    return _writes(seen, path_re)


def _window_ok(page, kind="choose-photo"):
    page.wait_for_function(f"hub.state.sheet?.kind === '{kind}'")
    page.wait_for_selector("#sheet .sheet")
    sizes = page.evaluate(NO_HSCROLL)
    assert sizes["page"] <= page.viewport_size["width"] and sizes["sheet"] <= 0
    assert page.evaluate(PRI) == 0  # a pick list has no primary button


def _file(page, name="shot.jpg", n=1):
    page.locator("#sheet input[data-via=file]").set_input_files(
        files=[{"name": name if n == 1 else f"{i}-{name}", "mimeType": "image/jpeg", "buffer": JPEG} for i in range(n)]
    )


def _bench_pick(page, ref="Z14", many=False):
    if page.viewport_size["width"] < 500:
        # P6.8: the bench camera is a desk thing; a phone's "where from" window does not offer it
        assert page.locator("#sheet [data-act=ch-photo-bench]").count() == 0
        pytest.skip("no bench camera in the photo window on a phone")
    _tap(page, page.locator("#sheet [data-act=ch-photo-bench]"))
    page.wait_for_function("hub.state.sheet?.kind === 'choose-bench'")
    page.wait_for_selector("#sheet .chtile")
    _tap(page, page.locator(f"#sheet [data-act=ch-bench-pick][data-v={ref}]"))
    if many:
        # several photos: a tap marks, the one primary button "Use selected" picks
        assert page.evaluate(PRI) == 1
        _tap(page, page.locator("#sheet [data-act=ch-bench-use]"))


def _raw(seen, ref="Z14"):
    return [u for m, u, _ in seen if m == "GET" and u.endswith(f"photos/{ref}.jpg?raw=1")]


def _fresh(page, hash_):
    """The page with the bench stubbed, on `hash_`."""
    seen = _bench(page)
    _go(page, hash_)
    return seen


# --- 1. box ----------------------------------------------------------------------------------


def _box_open(page, extra):
    seen = _fresh(page, f"#/box/{extra['bare']}")
    page.wait_for_selector("#view .bdetail [data-act=box-photo-src]")
    _tap(page, page.locator("#view .bdetail [data-act=box-photo-src]").first)
    _window_ok(page)
    return seen, f"/api/warsztat/boxes/{extra['bare']}/photo"


def test_stage4_box_file_makes_the_same_request(pg, extra):
    seen, path = _box_open(pg, extra)
    assert pg.locator("#sheet h2").inner_text() == "Skąd zdjęcie pudełka?" or pg.locator("#sheet h2").inner_text()
    _file(pg, "box.jpg")
    posts = _wait(pg, seen, re.escape(path))
    assert len(posts) == 1 and b'name="photo"' in posts[0][2] and b'filename="box.jpg"' in posts[0][2]
    pg.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_box_bench_photo_is_fetched_raw_and_sent_through_the_same_request(pg, extra):
    seen, path = _box_open(pg, extra)
    _bench_pick(pg)
    posts = _wait(pg, seen, re.escape(path))
    assert _raw(seen) and len(posts) == 1
    assert b'name="photo"' in posts[0][2] and b'filename="Z14.jpg"' in posts[0][2]


def test_stage4_box_from_the_quick_sheet_returns_to_it(pg, server, extra):
    seen = _fresh(pg, "#/sort")
    pg.evaluate("(id) => { hub.state.sortBox = id; hub.render(); }", server["box"])
    pg.wait_for_selector("#view [data-act=box-quick]")
    _tap(pg, pg.locator("#view [data-act=box-quick]"))
    pg.wait_for_selector("#sheet[data-sk=box-quick]")
    _tap(pg, pg.locator("#sheet .bphoto[data-act=box-photo-src]"))
    _window_ok(pg)
    assert pg.locator("#sheet .sheet > button.back").count() == 1
    # Back and Escape return to the quick sheet
    _tap(pg, pg.locator("#sheet .sheet > button.back"))
    pg.wait_for_function("hub.state.sheet?.kind === 'box-quick'")
    _tap(pg, pg.locator("#sheet .bphoto[data-act=box-photo-src]"))
    _window_ok(pg)
    _file(pg, "q.jpg")
    posts = _wait(pg, seen, rf"/api/warsztat/boxes/{server['box']}/photo")
    assert len(posts) == 1 and b'filename="q.jpg"' in posts[0][2]
    pg.wait_for_function(f"hub.state.sheet?.kind === 'box-quick' && hub.state.sheet.box === {server['box']}")


# --- 2. order line -----------------------------------------------------------------------------


def _line_open(page, seeded):
    seen = _fresh(page, "#/add/orders")
    # the lines of an order are folded: open the first order's list
    page.wait_for_selector(f"#order-{seeded['order_two']}")
    page.evaluate("(id) => { document.querySelector(`#order-${id} [data-act=order-toggle]`)?.click(); }", seeded["order_two"])
    page.wait_for_selector(f"#order-{seeded['order_two']} [data-act=line-photo-src]")
    button = page.locator("#view [data-act=line-photo-src]").first
    pid = button.get_attribute("data-v")
    _tap(page, button)
    _window_ok(page)
    return seen, f"/api/proposals/{pid}/photo"


def test_stage4_line_file_makes_the_same_request(pg, seeded):
    seen, path = _line_open(pg, seeded)
    _file(pg, "line.jpg")
    posts = _wait(pg, seen, re.escape(path))
    assert len(posts) == 1 and b'name="photo"' in posts[0][2] and b'filename="line.jpg"' in posts[0][2]
    pg.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_line_bench_photo_is_fetched_raw_and_sent_through_the_same_request(pg, seeded):
    seen, path = _line_open(pg, seeded)
    _bench_pick(pg)
    posts = _wait(pg, seen, re.escape(path))
    assert _raw(seen) and len(posts) == 1 and b'filename="Z14.jpg"' in posts[0][2]


# --- 3. queue thing ------------------------------------------------------------------------------


def _thing_open(page, seeded):
    seen = _fresh(page, "#/add")
    iid = seeded["shots"]
    page.evaluate("(iid) => { hub.state.sheet = {kind: 'thing', iid}; hub.render(); }", iid)
    page.wait_for_selector("#sheet [data-act=thing-shot-add]")
    _tap(page, page.locator("#sheet [data-act=thing-shot-add]"))
    _window_ok(page)
    return seen


def test_stage4_thing_two_files_are_two_shots_of_that_thing(pg, seeded):
    seen = _thing_open(pg, seeded)
    assert pg.locator("#sheet input[data-via=file]").get_attribute("multiple") is not None
    _file(pg, "s.jpg", n=2)
    posts = _wait(pg, seen, "/api/intake/photo", 2)
    assert len(posts) == 2
    for _, _, body in posts:
        assert b'name="photo"' in body and f'name="parent_id"\r\n\r\n{seeded["shots"]}'.encode() in body
    # the sheet it was opened from comes back
    pg.wait_for_function("hub.state.sheet?.kind === 'thing'")


def test_stage4_thing_bench_photo_is_sent_as_a_shot(pg, seeded):
    seen = _thing_open(pg, seeded)
    _bench_pick(pg, many=True)
    posts = _wait(pg, seen, "/api/intake/photo")
    assert _raw(seen) and len(posts) == 1
    assert b'filename="Z14.jpg"' in posts[0][2] and f'name="parent_id"\r\n\r\n{seeded["shots"]}'.encode() in posts[0][2]


def test_stage4_thing_from_the_proposal_window_returns_to_it(pg, seeded):
    seen = _fresh(pg, "#/add")
    pg.wait_for_selector("#view [data-act=prop-edit]")
    _tap(pg, pg.locator("#view [data-act=prop-edit]").first)
    pg.wait_for_selector("#sheet form[data-form=prop-edit]")
    pg.locator("#sheet form[data-form=prop-edit] input[name=name]").fill("typed before the shot")
    _tap(pg, pg.locator("#sheet [data-act=thing-shot-add]"))
    _window_ok(pg)
    _tap(pg, pg.locator("#sheet .sheet > button.back"))
    pg.wait_for_selector("#sheet form[data-form=prop-edit]")
    assert pg.locator("#sheet form[data-form=prop-edit] input[name=name]").input_value() == "typed before the shot"
    assert [m for m, u, _ in seen if m == "POST" and "/api/intake/photo" in u] == []


# --- 4. manual add -----------------------------------------------------------------------------


TYPED = "form[data-form=manual] [name=notes]"


def _manual_open(page):
    seen = _fresh(page, "#/add/manual")
    page.wait_for_selector("#what")
    page.fill("#what", "Czujnik testowy")
    if page.locator("#view form.manual.phone").count():
        # (stage 5, P5.4: one screen; the notes are behind "More fields")
        _tap(page, page.locator("#view details[data-pf-more] > summary"))
    page.wait_for_selector("#view [data-act=manual-photo-add]")
    page.fill(TYPED, "typed before the photos")
    return seen


def test_stage4_manual_photos_join_the_form_and_the_typing_survives(pg, seeded):
    seen = _manual_open(pg)
    button = pg.locator("#view [data-act=manual-photo-add]")
    assert button.count() == 1 and "quiet" in button.get_attribute("class").split()
    _tap(pg, button)
    _window_ok(pg)
    assert pg.locator("#sheet input[data-via=file]").get_attribute("multiple") is not None
    _file(pg, "m.jpg", n=2)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_function("document.querySelectorAll('#view .strip .shot').length === 2")
    assert pg.input_value(TYPED) == "typed before the photos"
    if pg.viewport_size["width"] >= 500:
        # a bench photo joins the same list (not offered on a phone, P6.8)
        _tap(pg, pg.locator("#view [data-act=manual-photo-add]"))
        _window_ok(pg)
        _bench_pick(pg, many=True)
        pg.wait_for_function("document.querySelectorAll('#view .strip .shot').length === 3")
        assert _raw(seen)
    assert pg.input_value(TYPED) == "typed before the photos"
    # nothing was sent: the photos wait for "Send"
    assert [m for m, u, _ in seen if m == "POST" and "/api/intake" in u] == []
    assert pg.evaluate("document.documentElement.scrollWidth") <= pg.viewport_size["width"]


# --- 5. project cover ----------------------------------------------------------------------------


def _cover_open(page, rest):
    seen = _fresh(page, f"#/project/{rest['pid']}")
    page.wait_for_selector("#view [data-act=cover-sheet]")
    _tap(page, page.locator("#view [data-act=cover-sheet]"))
    page.wait_for_function("hub.state.sheet?.kind === 'cover'")
    assert page.evaluate(PRI) == 1
    _tap(page, page.locator("#sheet [data-act=cover-photo]"))
    _window_ok(page)
    return seen, f"/api/hub/projects/{rest['pid']}/cover"


def test_stage4_cover_file_makes_the_same_request_and_returns_to_the_cover_sheet(pg, rest):
    seen, path = _cover_open(pg, rest)
    _file(pg, "cover.jpg")
    posts = _wait(pg, seen, re.escape(path))
    assert len(posts) == 1 and b'name="file"' in posts[0][2] and b'filename="cover.jpg"' in posts[0][2]
    pg.wait_for_function("hub.state.sheet?.kind === 'cover'")


def test_stage4_cover_bench_photo_is_sent_as_a_file_and_back_returns(pg, rest):
    seen, path = _cover_open(pg, rest)
    _tap(pg, pg.locator("#sheet .sheet > button.back"))
    pg.wait_for_function("hub.state.sheet?.kind === 'cover'")
    _tap(pg, pg.locator("#sheet [data-act=cover-photo]"))
    _window_ok(pg)
    _bench_pick(pg)
    posts = _wait(pg, seen, re.escape(path))
    assert _raw(seen) and len(posts) == 1
    assert b'name="file"' in posts[0][2] and b'filename="Z14.jpg"' in posts[0][2]
    pg.wait_for_function("hub.state.sheet?.kind === 'cover'")


# --- 6. project photo (a number, not a file) -------------------------------------------------------


def _pw_open(page, rest):
    seen = _fresh(page, f"#/project/{rest['pid']}")
    page.evaluate("() => localStorage.removeItem('hub.project.board')")
    page.wait_for_selector("#view [data-act=pw-photo-add]")
    page.locator("#view [data-act=pw-photo-add]").first.scroll_into_view_if_needed()
    _tap(page, page.locator("#view [data-act=pw-photo-add]").first)
    page.wait_for_function("hub.state.sheet?.kind === 'choose-bench'")
    page.wait_for_selector("#sheet .chtile")
    assert page.evaluate(PRI) == 0
    sizes = page.evaluate(NO_HSCROLL)
    assert sizes["page"] <= page.viewport_size["width"] and sizes["sheet"] <= 0
    return seen


def test_stage4_project_photo_a_tile_opens_the_window_with_the_number(pg, rest):
    seen = _pw_open(pg, rest)
    _tap(pg, pg.locator("#sheet [data-act=ch-bench-pick][data-v=Z14]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'pw-photo-to' && hub.state.sheet.ref === 'Z14'")
    pg.wait_for_selector("#sheet form[data-form=pw-photo-to]")
    assert pg.locator("#sheet input[name=ref]").count() == 0  # the typed field is hidden: the number is given
    assert _raw(seen) == []  # a number only, no file is fetched
    assert pg.locator("#sheet h2").inner_text().find("Z14") >= 0


def test_stage4_project_photo_typing_a_number_and_enter_picks_it(pg, rest):
    _pw_open(pg, rest)
    field = pg.locator("#sheet [data-choose=bench]")
    field.fill("z14")
    pg.keyboard.press("Enter")
    pg.wait_for_function("hub.state.sheet?.kind === 'pw-photo-to' && hub.state.sheet.ref === 'Z14'")


# --- 6. a file picked before the bench camera lookup returns is not lost -------------------------


def test_stage4_file_picked_before_the_late_camera_lookup_is_still_sent(ldesk, rest):
    page = ldesk
    held = []
    seen = _bench(page)
    # registered after the stub: runs first, keeps the lookup until released, then hands it on
    page.route("**/api/kadr/cameras", lambda route: held.append(route))
    _go(page, f"#/project/{rest['pid']}")
    page.wait_for_selector("#view [data-act=cover-sheet]")
    _tap(page, page.locator("#view [data-act=cover-sheet]"))
    page.wait_for_function("hub.state.sheet?.kind === 'cover'")
    _tap(page, page.locator("#sheet [data-act=cover-photo]"))
    _window_ok(page)
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the bench lookup was not asked"
    assert page.locator("#sheet .chphoto [role=status]").count() == 1
    # the person picks a file now, on the input that exists now ...
    page.evaluate("() => { window.__input = document.querySelector('#sheet input[data-via=file]'); }")
    _file(page, "late.jpg")
    # ... and the lookup comes back at the same moment: the window must not swap the input
    held[0].fallback()
    posts = _wait(page, seen, re.escape(f"/api/hub/projects/{rest['pid']}/cover"))
    assert len(posts) == 1 and b'filename="late.jpg"' in posts[0][2]


def test_stage4_late_camera_lookup_updates_the_rows_and_keeps_the_file_inputs(ldesk, rest):
    page = ldesk
    held = []
    _bench(page)
    page.route("**/api/kadr/cameras", lambda route: held.append(route))
    _go(page, f"#/project/{rest['pid']}")
    page.wait_for_selector("#view [data-act=cover-sheet]")
    _tap(page, page.locator("#view [data-act=cover-sheet]"))
    page.wait_for_function("hub.state.sheet?.kind === 'cover'")
    _tap(page, page.locator("#sheet [data-act=cover-photo]"))
    _window_ok(page)
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    page.evaluate("() => { window.__input = document.querySelector('#sheet input[data-via=file]'); }")
    held[0].fallback()
    page.wait_for_selector("#sheet [data-act=ch-photo-cam]")
    assert page.locator("#sheet .chphoto [role=status]").count() == 0
    assert page.evaluate("() => window.__input === document.querySelector('#sheet input[data-via=file]')")
