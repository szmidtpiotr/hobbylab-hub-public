"""Stage 4 of the hub2 rollout, step 0 and step 1 on the part card: the shared picker
machinery (`choose.js`) and the photo windows (`choose-photo.js`) — "Where is the photo
from" (P4.1) and "Bench photos" (P4.2), docs/okna-wyboru-hub2.md sections 2, 3.1, 3.2.

Two levels, like `test_hub2_stage3b_add`:

* static — the texts in both languages, the wiring, no `window.prompt/confirm/alert`;
* browser — the throw-away server of `test_hub2_stage3` (never a live one), headless
  Chromium at 1440x900 and at 390x844 with touch. The bench (its status, cameras,
  photo list, thumbnails, originals, the viewfinder's endpoints) is stubbed by route
  interception: no hardware, no network. Every request is captured; the photo upload
  itself goes on to the throw-away server.
"""

import json
import re
from urllib.parse import urlparse

import pytest
from tests.route_util import fetch_route

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    _jpeg,
    _read,
    _texts,
    browser,
    server,
)
from tests.test_hub2_stage3b_lists import _go, ldesk, lphone  # noqa: F401

# --- static --------------------------------------------------------------------------

NEW_KEYS = {
    "choose.photo.title": ("Skąd zdjęcie?", "Where is the photo from?"),
    "choose.photo.cam": ("Kamera stołu — {name}", "Bench camera — {name}"),
    "choose.photo.bench": ("Ze zdjęć stołu", "From bench photos"),
    "choose.photo.bench_sub": ("Zdjęcia zrobione wcześniej (Z…)", "Photos taken earlier (Z…)"),
    "choose.bench.title": ("Zdjęcia stołu", "Bench photos"),
    "choose.bench.search_ph": ("Z14, notatka…", "Z14, note…"),
    "choose.bench.empty": ("Na stanowisku nie ma jeszcze zdjęć", "There are no bench photos yet"),
    "choose.bench.hub_copy": (
        "Stanowisko wyłączone — zdjęcia z kopii huba",
        "The bench is off — photos from the hub's copy",
    ),
    "choose.bench.retry": ("Spróbuj ponownie", "Try again"),
    "choose.bench.search": ("Szukaj w zdjęciach stołu", "Search the bench photos"),
    "choose.bench.no_match": ("Żadne zdjęcie nie pasuje", "No photo matches"),
    "choose.bench.more": ("Pokaż więcej ({n})", "Show more ({n})"),
    "choose.bench.use": ("Użyj zaznaczonych ({n})", "Use selected ({n})"),
}

FILES = ("choose.js", "choose-photo.js")


def test_stage4_photo_texts_exist_in_both_languages():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl.get(key) == want_pl, key
        assert en.get(key) == want_en, key
    keys = set()
    for name in FILES + ("card.js",):
        keys |= set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
    assert {k for k in keys if k not in pl or k not in en} == set()
    # the old window's texts stay (the box, the order line and the item still use them)
    for key in ("card.photo_src", "boxes.photo_bench", "boxes.photo_device", "boxes.photo_file"):
        assert key in pl and key in en


def test_stage4_choose_contract_and_wiring():
    choose = _read("choose.js")
    for name in ("openChooser", "embedChooser", "choose", "chooserBack", "chooserStep"):
        assert re.search(rf"export (async )?function {name}\(", choose), name
    assert "export let live" in choose and "hooks.sheetBack" in choose
    assert "export function undoLocal(" in _read("core.js")
    hub = _read("hub.js")
    assert "...chPhotoSheets" in hub and "...chPhotoUploads" in hub and "...chPhotoActions()" in hub
    assert "hooks.sheetBack?.(state.sheet)" in hub and "chooserKey(event)" in hub and "el.dataset.choose != null" in hub
    assert "'undo-local'" in hub
    # the part card has no photo window of its own any more
    card = _read("card.js")
    for gone in ("'part-photo-src': () => `", "part-photo-bench", "part-photo-device", "benchPhoto", "openPhoneCamera"):
        assert gone not in card, gone
    assert "openChooser('photo'" in card
    # the viewfinder hands the photo over when asked to
    assert "onShot" in _read("viewfinder.js")


def test_stage4_no_prompt_confirm_alert_in_the_pickers():
    for name in FILES + ("hub.js", "core.js", "card.js", "viewfinder.js"):
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name


# --- the bench, stubbed ----------------------------------------------------------------

JPEG = _jpeg()
PHOTOS = [
    {
        "id": f"Z{n}",
        "created": f"2026-11-{1 + n % 25:02d} 10:00:00",
        "note": "Zasilacz ATX\ndruga linia" if n == 14 else ("" if n % 3 else f"notatka {n}"),
        "camera": "cam1",
        "source": "camera",
    }
    for n in range(1, 66)
]


def _bench(page, *, module=True, offline=False, empty=False):
    """Route the whole API through one handler: the bench and the camera are answered
    here, everything else goes to the throw-away server. Returns the list of every
    request as (method, url, body bytes)."""
    seen: list = []

    def handle(route):
        request = route.request
        url = request.url
        path = urlparse(url).path
        seen.append((request.method, url, request.post_data_buffer))
        if path == "/api/hub/status" and request.method == "GET":
            response = fetch_route(route)
            body = response.json()
            body["modules"] = [{"key": "camera", "online": not offline}] if module else []
            route.fulfill(response=response, json=body)
            return
        if path == "/api/kadr/cameras":
            route.fulfill(json={"available": True, "cameras": [{"id": "cam1", "name": "Insta360", "connected": True}]})
            return
        if path.startswith("/api/kadr/") and path.endswith(".jpg"):
            route.fulfill(body=JPEG, content_type="image/jpeg")
            return
        if path == "/api/kadr/open":
            route.fulfill(json={"previous": ""})
            return
        if path == "/api/kadr/shot":
            route.fulfill(body=JPEG, content_type="image/jpeg")
            return
        if path.startswith("/api/kadr/"):
            route.fulfill(json={})
            return
        if path.startswith("/api/hub/modules/camera/call/"):
            rest = path[len("/api/hub/modules/camera/call/"):]
            if rest == "photos":
                headers = {"X-Hub-Copy": "1"} if offline else {}
                route.fulfill(json=[] if empty else PHOTOS, headers=headers)
            elif rest.startswith("photos/") and rest.endswith(".jpg"):
                route.fulfill(body=JPEG, content_type="image/jpeg")
            elif rest == "stream":
                route.fulfill(status=404, json={"error": "no stream here"})
            else:
                route.fulfill(json={})
            return
        route.continue_()

    page.route("**/api/**", handle)
    # the page was loaded before the routes: load it again so the status has the bench
    page.reload()
    page.wait_for_function("window.hub && hub.state.snap && hub.state.status")
    return seen


def _posts(seen, part):
    return [b for m, u, b in seen if m == "POST" and urlparse(u).path == f"/api/warsztat/parts/{part}/photos"]


def _open(page, part):
    _go(page, f"#/part/{part}")
    page.wait_for_selector("#view [data-act=part-photo-src]")
    if page.locator("#view .pframe").count():
        page.locator("#view .pframe").hover()
    page.locator("#view [data-act=part-photo-src]").first.click()
    page.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")


ROW_KINDS = """() => [...document.querySelectorAll('#sheet [data-chrow]')].map((e) =>
  e.dataset.act || ('upload:' + e.querySelector('input').dataset.via))"""

PRI = "() => [...document.querySelectorAll('#sheet .btn.pri')].filter((e) => e.checkVisibility()).length"


def _wait_posts(page, seen, part, n=1):
    for _ in range(50):
        if len(_posts(seen, part)) >= n:
            break
        page.wait_for_timeout(100)
    return _posts(seen, part)


# --- 3.1 where from ------------------------------------------------------------------------


def test_stage4_window_has_four_kinds_with_the_bench_camera_two_without(ldesk, server):
    part = server["parts"][0]
    _bench(ldesk, module=False)
    _open(ldesk, part)
    assert ldesk.evaluate(ROW_KINDS) == ["upload:device", "upload:file"]
    assert ldesk.locator("#sheet h2").inner_text() == "Skąd zdjęcie części?"
    assert ldesk.evaluate(PRI) == 0  # a pick list has no primary button
    assert ldesk.locator("#sheet .sheet > button.back").count() == 0  # opened from the card, not a sheet
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_function("document.getElementById('sheet').hidden")

    ldesk.unroute("**/api/**")
    _bench(ldesk, module=True)
    _open(ldesk, part)
    ldesk.wait_for_selector("#sheet [data-act=ch-photo-cam]")
    assert ldesk.evaluate(ROW_KINDS) == ["ch-photo-cam", "ch-photo-bench", "upload:device", "upload:file"]
    assert "Kamera stołu — Insta360" in ldesk.locator("#sheet [data-act=ch-photo-cam]").inner_text()
    assert ldesk.evaluate(PRI) == 0


def test_stage4_file_from_disk_posts_multipart_to_the_part(ldesk, server):
    part = server["parts"][1]
    seen = _bench(ldesk, module=False)
    _open(ldesk, part)
    ldesk.locator("#sheet input[data-via=file]").set_input_files(
        files=[{"name": "board.jpg", "mimeType": "image/jpeg", "buffer": JPEG}]
    )
    posts = _wait_posts(ldesk, seen, part)
    assert len(posts) == 1
    assert b'name="photo"' in posts[0] and b'filename="board.jpg"' in posts[0]
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    assert "Zapisane" in ldesk.locator("#toast").inner_text()
    ldesk.wait_for_function("hub.state.card.photos.length >= 1")


# --- 3.2 bench photos ----------------------------------------------------------------------


def _bench_window(page):
    page.locator("#sheet [data-act=ch-photo-bench]").click()
    page.wait_for_function("hub.state.sheet?.kind === 'choose-bench'")
    page.wait_for_selector("#sheet .chtile")


def test_stage4_bench_photo_fetches_the_clean_original_then_the_same_upload(ldesk, server):
    part = server["parts"][2]
    seen = _bench(ldesk)
    _open(ldesk, part)
    _bench_window(ldesk)
    assert ldesk.evaluate(PRI) == 0
    # newest first, 60 at a time
    assert ldesk.locator("#sheet .chtile").first.get_attribute("data-v") == "Z65"
    assert ldesk.locator("#sheet .chtile").count() == 60
    assert ldesk.locator("#sheet [data-act=ch-bench-more]").count() == 1
    assert ldesk.locator("#sheet .chcopy").count() == 0
    ldesk.locator("#sheet [data-act=ch-bench-pick][data-v=Z14]").click()
    posts = _wait_posts(ldesk, seen, part)
    raw = [u for m, u, _ in seen if m == "GET" and "/camera/call/photos/Z14.jpg" in u]
    assert raw and raw[0].endswith("photos/Z14.jpg?raw=1")
    # the original came first, then the card's own upload with a file named after the photo
    order = [i for i, (m, u, _) in enumerate(seen) if u in raw or (m == "POST" and f"/parts/{part}/photos" in u)]
    assert seen[order[0]][1] in raw
    assert len(posts) == 1 and b'filename="Z14.jpg"' in posts[0]
    ldesk.wait_for_function("document.getElementById('sheet').hidden")


def test_stage4_enter_in_the_search_picks_the_exact_number_and_arrows_move(ldesk, server):
    part = server["resistor"]
    seen = _bench(ldesk)
    _open(ldesk, part)
    _bench_window(ldesk)
    field = ldesk.locator("#sheet [data-choose=bench]")
    field.click()
    field.type("Z14")
    # the field kept its focus (only the grid was redrawn), the exact number is first
    assert ldesk.evaluate("document.activeElement.dataset.choose") == "bench"
    assert ldesk.locator("#sheet .chtile").first.get_attribute("data-v") == "Z14"
    field.press("ArrowDown")
    assert ldesk.evaluate("document.activeElement.dataset.v") == "Z14"
    ldesk.keyboard.press("ArrowUp")
    assert ldesk.evaluate("document.activeElement.dataset.choose") == "bench"
    field.press("Enter")
    posts = _wait_posts(ldesk, seen, part)
    assert len(posts) == 1 and b'filename="Z14.jpg"' in posts[0]


def test_stage4_bench_offline_says_the_photos_are_the_hub_copy(ldesk, server):
    _bench(ldesk, offline=True)
    _open(ldesk, server["parts"][0])
    _bench_window(ldesk)
    note = ldesk.locator("#sheet .chcopy")
    assert note.count() == 1
    assert note.inner_text() == "Stanowisko wyłączone — zdjęcia z kopii huba"


def test_stage4_no_bench_photos_says_so(ldesk, server):
    _bench(ldesk, empty=True)
    _open(ldesk, server["parts"][0])
    ldesk.locator("#sheet [data-act=ch-photo-bench]").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-bench'")
    ldesk.wait_for_selector("#sheet #ch-bench-grid p")
    assert "Na stanowisku nie ma jeszcze zdjęć" in ldesk.locator("#ch-bench-grid").inner_text()


def test_stage4_back_from_bench_photos_returns_to_where_from(ldesk, server):
    _bench(ldesk)
    _open(ldesk, server["parts"][0])
    _bench_window(ldesk)
    back = ldesk.locator("#sheet .sheet > button.back")
    assert back.count() == 1
    back.click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")
    ldesk.wait_for_selector("#sheet [data-act=ch-photo-bench]")
    # and the window opened from the card has no Back of its own: Escape closes it
    assert ldesk.locator("#sheet .sheet > button.back").count() == 0
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_function("document.getElementById('sheet').hidden && hub.state.sheet === null")


def test_stage4_double_tap_uploads_once(ldesk, server):
    part = server["series_part"]
    seen = _bench(ldesk)
    _open(ldesk, part)
    _bench_window(ldesk)
    # two taps in the same moment: the second comes while the first is fetching
    ldesk.evaluate("() => { const el = document.querySelector('#sheet [data-v=Z14]'); el.click(); el.click(); }")
    _wait_posts(ldesk, seen, part)
    ldesk.wait_for_timeout(600)
    assert len(_posts(seen, part)) == 1
    assert len([u for m, u, _ in seen if m == "GET" and "photos/Z14.jpg?raw=1" in u]) == 1


# --- opened from another sheet ---------------------------------------------------------------


def test_stage4_opened_from_a_sheet_escape_close_and_back_return_with_the_typing(ldesk, server):
    """A tiny test-only caller: the card's "Edit fields" form, a name typed into it, then
    the photo window opened over it. Escape, the close button and Back go back to the
    form with the typed name still there; nothing is saved."""
    part = server["parts"][0]
    seen = _bench(ldesk)
    _go(ldesk, f"#/part/{part}")
    ldesk.wait_for_function("hub.state.card")
    for way in ("Escape", "close", "back", "scrim"):
        ldesk.evaluate("() => { hub.state.sheet = {kind: 'fields'}; hub.render(); }")
        name = ldesk.locator("#sheet form[data-form=fields] input[name=name]")
        name.fill(f"typed before the picker {way}")
        ldesk.evaluate("""() => import('/hub2/choose.js').then((m) => {
            m.openChooser('photo', {title: 'Test caller', onPick: async () => true}); hub.render(); })""")
        ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")
        assert ldesk.locator("#sheet .sheet > button.back").count() == 1
        if way == "Escape":
            ldesk.keyboard.press("Escape")
        elif way == "close":
            ldesk.locator("#sheet .sheet > button.x").click()
        elif way == "back":
            ldesk.locator("#sheet .sheet > button.back").click()
        else:
            ldesk.locator("#sheet .scrim").click(position={"x": 5, "y": 5})
        ldesk.wait_for_function("hub.state.sheet?.kind === 'fields'")
        assert name.input_value() == f"typed before the picker {way}", way
        # the form still knows it was typed in: closing it asks first
        ldesk.keyboard.press("Escape")
        ldesk.wait_for_selector("#sheet .discard")
        ldesk.locator("#sheet [data-act=sheet-discard]").click()
        ldesk.wait_for_function("hub.state.sheet === null")
    assert [m for m, u, _ in seen if m != "GET" and "/api/kadr/" not in u] == []


def test_stage4_gallery_opens_the_window_with_back_and_returns_after_the_upload(ldesk, server):
    part = server["boxpart"]
    seen = _bench(ldesk, module=False)
    _go(ldesk, f"#/part/{part}")
    ldesk.wait_for_function("hub.state.card")
    # a first photo, so the card has the gallery
    ldesk.evaluate("() => { hub.state.sheet = {kind: 'part-photos'}; hub.render(); }")
    ldesk.locator("#sheet [data-act=part-photo-src]").first.click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")
    assert ldesk.locator("#sheet .sheet > button.back").count() == 1
    ldesk.locator("#sheet input[data-via=file]").set_input_files(
        files=[{"name": "g.jpg", "mimeType": "image/jpeg", "buffer": JPEG}]
    )
    _wait_posts(ldesk, seen, part)
    ldesk.wait_for_function("hub.state.sheet?.kind === 'part-photos'")


# --- the viewfinder hands the shot over ----------------------------------------------------


def test_stage4_bench_camera_row_opens_the_viewfinder_and_the_shot_goes_to_the_part(ldesk, server):
    part = server["done"]
    seen = _bench(ldesk)
    _open(ldesk, part)
    ldesk.wait_for_selector("#sheet [data-act=ch-photo-cam]")
    ldesk.locator("#sheet [data-act=ch-photo-cam]").click()
    ldesk.wait_for_selector("#vf:not([hidden]) [data-act=vf-shoot]")
    assert [u for m, u, _ in seen if m == "POST" and "/api/kadr/open" in u]
    # Cancel goes back to the photo window, not to nothing
    ldesk.locator("#vf [data-act=vf-cancel]").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'choose-photo'")
    ldesk.wait_for_selector("#sheet [data-act=ch-photo-cam]")
    ldesk.locator("#sheet [data-act=ch-photo-cam]").click()
    ldesk.wait_for_selector("#vf:not([hidden]) [data-act=vf-shoot]")
    ldesk.locator("#vf [data-act=vf-shoot]").click()
    posts = _wait_posts(ldesk, seen, part)
    assert len(posts) == 1 and b'filename="kadr-cam1.jpg"' in posts[0]
    ldesk.wait_for_function("hub.state.sheet === null && hub.state.card.photos.length >= 1")


# --- the phone ----------------------------------------------------------------------------------


NO_HSCROLL = """() => {
  const sheet = document.querySelector('#sheet .sheet');
  return {page: document.documentElement.scrollWidth, sheet: sheet.scrollWidth - sheet.clientWidth};
}"""


def test_stage4_phone_windows_fit_390_with_three_columns(lphone, server):
    _bench(lphone)
    _open(lphone, server["parts"][0])
    lphone.wait_for_selector("#sheet .chphoto")
    sizes = lphone.evaluate(NO_HSCROLL)
    assert sizes["page"] <= 390 and sizes["sheet"] <= 0
    heights = lphone.evaluate("() => [...document.querySelectorAll('#sheet [data-chrow]')].map((e) => e.getBoundingClientRect().height)")
    # P6.8: a phone's window offers this device's camera and a file only: no bench camera, no bench photos
    assert len(heights) == 2 and min(heights) >= 44
    assert lphone.locator("#sheet [data-act=ch-photo-bench], #sheet [data-act=ch-photo-cam]").count() == 0
    assert lphone.evaluate(PRI) == 0
    # the bench photo grid itself (opened by a caller that wants it) still fits and has three in a row
    lphone.evaluate("""() => import('/hub2/choose.js').then((m) => {
        m.openChooser('bench', {title: 'Bench', onPick: async () => true}); hub.render(); })""")
    lphone.wait_for_function("hub.state.sheet?.kind === 'choose-bench'")
    lphone.wait_for_selector("#sheet .chtile")
    sizes = lphone.evaluate(NO_HSCROLL)
    assert sizes["page"] <= 390 and sizes["sheet"] <= 0
    tops = lphone.evaluate("() => [...document.querySelectorAll('#sheet .chtile')].slice(0, 4).map((e) => Math.round(e.getBoundingClientRect().top))")
    assert tops[0] == tops[1] == tops[2] and tops[3] > tops[0]  # three in a row
    assert lphone.evaluate(PRI) == 0
    # the search field does not take the focus by itself on a phone (the keyboard would hide the list)
    assert lphone.evaluate("document.activeElement?.dataset?.choose") is None


def test_stage4_window_with_many_offers_use_selected_as_the_one_primary(ldesk, server):
    """`opts.multiple`: tiles are marked, one "Use selected (n)" picks them all."""
    seen = _bench(ldesk)
    _go(ldesk, f"#/part/{server['parts'][0]}")
    ldesk.evaluate("""() => import('/hub2/choose.js').then((m) => {
        window.__picked = null;
        m.openChooser('bench', {title: 'Many', multiple: true, onPick: async (r) => { window.__picked = r.files.map((f) => f.name); return true; }});
        hub.render(); })""")
    ldesk.wait_for_selector("#sheet .chtile")
    assert ldesk.evaluate(PRI) == 0
    ldesk.locator("#sheet [data-v=Z14]").click()
    ldesk.locator("#sheet [data-v=Z15]").click()
    assert ldesk.evaluate(PRI) == 1
    ldesk.locator("#sheet [data-act=ch-bench-use]").click()
    ldesk.wait_for_function("window.__picked")
    assert sorted(ldesk.evaluate("window.__picked")) == ["Z14.jpg", "Z15.jpg"]
    raws = [u for m, u, _ in seen if "?raw=1" in u]
    assert len(raws) == 2


def test_stage4_numbers_only_when_fetch_is_false(ldesk, server):
    seen = _bench(ldesk)
    _go(ldesk, f"#/part/{server['parts'][0]}")
    ldesk.evaluate("""() => import('/hub2/choose.js').then((m) => {
        window.__picked = null;
        m.openChooser('bench', {title: 'Project', fetch: false, onPick: async (r) => { window.__picked = r; return true; }});
        hub.render(); })""")
    ldesk.wait_for_selector("#sheet .chtile")
    ldesk.locator("#sheet [data-v=Z14]").click()
    ldesk.wait_for_function("window.__picked")
    assert ldesk.evaluate("window.__picked") == {"ref": "Z14"}
    assert [u for m, u, _ in seen if "?raw=1" in u] == []
    ldesk.wait_for_function("hub.state.sheet === null")


def test_stage4_failed_upload_keeps_the_window(ldesk, server):
    part = server["parts"][0]

    seen = _bench(ldesk, module=False)

    def refuse(route):
        seen.append((route.request.method, route.request.url, None))
        route.fulfill(status=413, content_type="application/json", body=json.dumps({"detail": "too big"}))

    ldesk.route(f"**/api/warsztat/parts/{part}/photos", refuse)
    _open(ldesk, part)
    ldesk.locator("#sheet input[data-via=file]").set_input_files(
        files=[{"name": "big.jpg", "mimeType": "image/jpeg", "buffer": JPEG}]
    )
    ldesk.wait_for_selector("#toast.err")
    assert "too big" in ldesk.locator("#toast").inner_text()
    assert ldesk.evaluate("hub.state.sheet?.kind") == "choose-photo"
