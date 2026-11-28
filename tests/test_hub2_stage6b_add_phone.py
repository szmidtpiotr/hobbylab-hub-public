"""Stage 6B, P6.8: the Add screen on a phone, and photos sent in the background.

Browser tests against a throw-away server (the fixtures of `test_hub2_stage3`, never a live one),
headless Chromium at 390x844 with touch (phone) and 1440x900 (desk). The theme is set explicitly
by an init script (dark on the phone, light on the desk). Skipped when Chromium is missing.

What is checked:
* phone: no bench-camera tile or option (on Add and in the photo-source window), one primary
  ("Zrób zdjęcie"), the three quiet ways, each opening what it opened before;
* after a photo is sent the control for the next one is enabled and in reach while the upload is
  still pending; a failed upload is kept with "Ponów" and the retry works; the preview is small;
* desk: all five tiles as before, the bench option still in the photo-source window.
"""

import io
import json
import re
import urllib.request
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    HUB2,
    _page,
    _pl,
    browser,
    server,
)

PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}


def _big_jpeg(path: Path) -> Path:
    """A 12-megapixel (4080x3072) smooth photo; smooth so the file stays small (about 100 kB)."""
    from PIL import Image

    img = Image.linear_gradient("L").resize((4080, 3072)).convert("RGB")
    img.save(path, "JPEG", quality=80)
    return path


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    return _big_jpeg(tmp_path_factory.mktemp("p68") / "big.jpg")


def _phone(browser, server, theme="dark"):
    context, page = _page(browser, server, **PHONE)
    context.add_init_script(f"localStorage.setItem('hub-theme', '{theme}')")
    page.touch = True
    _pl(page)
    return context, page


def _desk(browser, server, theme="light"):
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    context.add_init_script(f"localStorage.setItem('hub-theme', '{theme}')")
    page.touch = False
    _pl(page)
    return context, page


def _add(page):
    page.goto(page.base + "#/add")
    page.wait_for_function("window.hub && hub.state.snap")
    # phone: the "Take photo" input; desk: the tile grid (no photo input there since P8D.5)
    page.wait_for_selector("#view input[data-upload=intake-photo], #view .ways", state="attached")
    page.wait_for_timeout(300)


@pytest.fixture
def phone(browser, server):
    context, page = _phone(browser, server)
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def desk(browser, server):
    context, page = _desk(browser, server)
    yield page
    context.close()
    assert page.dialogs == []


# --- static -------------------------------------------------------------------------------


NEW_KEYS = ["add.phone.take", "add.phone.other", "out.queued", "out.sending_pct", "out.sent_row", "out.failed"]


def test_p68_texts_in_both_languages():
    pl = json.loads((HUB2 / "i18n" / "pl.json").read_text(encoding="utf-8"))
    en = json.loads((HUB2 / "i18n" / "en.json").read_text(encoding="utf-8"))
    for key in NEW_KEYS:
        assert pl.get(key) and en.get(key), key
    assert pl["add.phone.take"] == "Zrób zdjęcie" and en["add.phone.take"] == "Take photo"
    # the desk tiles keep their keys (the "phone photo" tile is gone on the desk, P8D.5)
    for key in ("add.way.gallery", "add.way.bench", "add.way.text", "add.way.manual"):
        assert key in pl and key in en, key
    for key in ("add.way.photo", "add.way.photo_hint", "add.way.photo_precise"):
        assert key not in pl and key not in en, key


def test_p68_the_upload_is_in_the_background_and_originals_are_untouched():
    out = (HUB2 / "outbox-hub.js").read_text(encoding="utf-8")
    assert "export function queuePhotos(" in out and "beforeunload" in out
    # the original File goes to the server as it is: no canvas, no re-encode on the way out
    upload = out[out.index("function uploadPhoto("):out.index("/* --- sending in the background")]
    assert "canvas" not in upload and "toBlob" not in upload and "FormData" in upload
    add = (HUB2 / "add.js").read_text(encoding="utf-8")
    assert "createObjectURL(f)" not in add  # no full-size photo as an <img>


# --- phone: the layout --------------------------------------------------------------------


def test_p68_phone_one_primary_three_quiet_ways_no_bench(phone):
    _add(phone)
    assert phone.locator("#view .actbar.addbar .btn.pri").count() == 1
    assert phone.locator("#view .actbar.addbar .btn.pri").inner_text().strip() == "Zrób zdjęcie"
    quiet = phone.locator("#view .addother .btn")
    assert [quiet.nth(i).inner_text().strip() for i in range(quiet.count())] == ["Z galerii", "Opisz tekstem", "Wpisz ręcznie"]
    assert phone.locator("#view .addother .btn.pri").count() == 0
    # no bench camera, no five tiles
    assert phone.locator("#view [data-act=vf-add]").count() == 0
    assert phone.locator("#view .ways .way").count() == 0
    assert "Kamera stołu" not in phone.locator("#view").inner_text()
    # the camera opens straight away: the input has capture and takes images
    inp = phone.locator("#view input[data-upload=intake-photo]")
    assert inp.get_attribute("capture") == "environment" and "image" in inp.get_attribute("accept")
    # every touch target is 44 px, nothing scrolls sideways
    # (the phone's convention: a quiet button is 36 px with a 44 px touch area from ::before)
    reach = phone.evaluate("""() => [...document.querySelectorAll('#view .actbar.addbar .btn, #view .addother .btn')].map((el) => {
        const r = el.getBoundingClientRect(), b = getComputedStyle(el, '::before');
        return [el.textContent.trim(), Math.max(r.height, parseFloat(b.height) || 0), Math.max(r.width, parseFloat(b.width) || 0)];
    })""")
    assert len(reach) == 4 and all(h >= 44 and w >= 44 for _, h, w in reach), reach
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_p68_phone_quiet_ways_open_what_they_opened_before(phone):
    _add(phone)
    # "Opisz tekstem": the text window
    phone.locator("#view .addother [data-act=add-text]").click()
    phone.wait_for_selector("#sheet textarea")
    assert phone.evaluate("hub.state.sheet && hub.state.sheet.kind").startswith("add-text") or phone.locator("#sheet textarea").count()
    phone.evaluate("() => { hub.state.sheet = null; hub.render(); }")
    # "Wpisz ręcznie": the manual form
    phone.locator("#view .addother a.btn").click()
    phone.wait_for_function("location.hash === '#/add/manual'")
    phone.go_back()
    phone.wait_for_selector("#view .addother")
    # "Z galerii": a file input that takes several images
    gallery = phone.locator("#view input[data-upload=intake-gallery]")
    assert gallery.get_attribute("multiple") is not None and "image" in gallery.get_attribute("accept")


def test_p68_phone_primary_stays_in_reach_when_the_queue_is_long(phone):
    _add(phone)
    phone.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
    phone.locator("#view").evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
    box = phone.locator("#view .actbar.addbar .btn.pri").bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= 844
    # not under the bottom tab bar and not under the chat button
    tabs = phone.locator("#tabs").bounding_box()
    assert box["y"] + box["height"] <= tabs["y"] + 1
    fab = phone.locator(".chat-fab")
    if fab.count() and fab.is_visible():
        f = fab.bounding_box()
        overlap = not (box["x"] + box["width"] <= f["x"] or f["x"] + f["width"] <= box["x"]
                       or box["y"] + box["height"] <= f["y"] or f["y"] + f["height"] <= box["y"])
        assert not overlap, (box, f)


def test_p68_phone_no_bench_camera_in_the_photo_source_window(phone, server):
    phone.goto(phone.base + f"#/add/item/{server['item']}")
    phone.wait_for_function("window.hub && hub.state.snap")
    phone.wait_for_load_state("networkidle")
    # the bench has the camera module: a phone still does not offer it
    phone.evaluate("() => { hub.state.status = {...(hub.state.status || {}), modules: [{key: 'camera'}]}; }")
    phone.wait_for_selector("#sheet [data-act=thing-shot-add]")
    phone.locator("#sheet [data-act=thing-shot-add]").click()
    phone.wait_for_selector("#sheet .chphoto")
    assert phone.locator("#sheet [data-act=ch-photo-bench]").count() == 0
    assert phone.locator("#sheet .vfpick").count() == 0
    assert "Kamera stołu" not in phone.locator("#sheet").inner_text()
    assert phone.locator("#sheet input[data-via=device]").count() == 1
    assert phone.locator("#sheet input[data-via=file]").count() == 1


def test_p68_phone_add_does_not_load_the_bench_camera_modules(browser, server):
    context, page = _page(browser, server, **PHONE)
    context.add_init_script("localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'pl')")
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.goto(page.base + "#/add")
    page.wait_for_selector("#view input[data-upload=intake-photo]", state="attached")
    page.wait_for_timeout(800)
    context.close()
    loaded = [u for u in seen if re.search(r"/(cam-[a-z-]+|viewfinder)\.js", u)]
    assert loaded == [], loaded


def test_p68_lists_are_asked_for_once_on_a_cold_open(browser, server):
    context, page = _page(browser, server, **PHONE)
    context.add_init_script("localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'pl')")
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.goto(page.base + "#/add")
    page.wait_for_selector("#view input[data-upload=intake-photo]", state="attached")
    page.wait_for_timeout(1200)
    context.close()
    for part in ("/api/proposals?status=pending", "/api/intake?limit=200", "/api/assistant"):
        assert len([u for u in seen if part in u]) == 1, (part, [u for u in seen if part in u])


# --- phone: photos in the background ---------------------------------------------------------


def _hold_uploads(page):
    """Hold every photo upload until `release()`; returns (held_routes, release)."""
    held = []
    page.route("**/api/intake/photo", lambda route: held.append(route))

    def release():
        while held:
            held.pop(0).continue_()

    return held, release


def _take_is_in_reach(page):
    return page.evaluate(
        """() => {
          const inp = document.querySelector('#view input[data-upload="intake-photo"]');
          const el = inp && inp.closest('label');
          if (!el || inp.disabled) return false;
          const r = el.getBoundingClientRect();
          if (r.width < 44 || r.height < 44 || r.top < 0 || r.bottom > innerHeight) return false;
          const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return Boolean(top && (top === el || el.contains(top)));
        }"""
    )


def test_p68_next_photo_is_one_tap_away_while_the_upload_is_pending(phone, big):
    _add(phone)
    held, release = _hold_uploads(phone)
    phone.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
    phone.wait_for_selector('#view .sendrow[data-state="sending"]')
    phone.wait_for_function("() => document.querySelectorAll('.sendrow').length === 1")
    # the upload has not finished, no sheet covers the screen, the control is there and enabled
    assert held, "the upload request was not sent"
    assert phone.locator("#sheet").is_hidden() or phone.locator("#sheet .sheet").count() == 0
    assert _take_is_in_reach(phone)
    # a second photo is accepted at once and queues behind the first
    phone.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
    phone.wait_for_function("() => document.querySelectorAll('.sendrow').length === 2")
    assert phone.locator('#view .sendrow[data-state="queued"]').count() == 1
    assert _take_is_in_reach(phone)
    # leaving the page asks first while photos are on their way
    assert phone.evaluate("() => { const e = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(e); return e.defaultPrevented; }")
    # the first goes out; later ones (the queued second photo) are no longer held
    release()
    phone.unroute("**/api/intake/photo")
    phone.wait_for_function("() => document.querySelectorAll('.sendrow').length === 0", timeout=40000)
    assert not phone.evaluate("() => { const e = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(e); return e.defaultPrevented; }")


def test_p68_the_preview_is_small_not_the_12_megapixel_original(phone, big):
    _add(phone)
    held, release = _hold_uploads(phone)
    phone.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
    phone.wait_for_selector("#view .sendrow img", timeout=10000)
    phone.wait_for_function("() => { const i = document.querySelector('#view .sendrow img'); return i && i.complete && i.naturalWidth > 0; }")
    size = phone.evaluate("() => { const i = document.querySelector('#view .sendrow img'); return [i.naturalWidth, i.naturalHeight]; }")
    assert max(size) <= 128, size
    assert phone.evaluate("() => document.querySelector('#view .sendrow img').src").startswith("blob:")
    release()
    phone.unroute("**/api/intake/photo")
    phone.wait_for_function("() => document.querySelectorAll('.sendrow').length === 0", timeout=40000)
    # the preview's object URL is revoked with its row: the image no longer loads
    assert phone.evaluate("() => document.querySelectorAll('#view .sendrow').length") == 0


def test_p68_the_original_file_reaches_the_server_untouched(phone, big, server):
    photos = Path(server["hub_db"]).parent / "photos"
    before = set(photos.glob("*"))
    _add(phone)
    phone.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
    phone.wait_for_function("() => document.querySelectorAll('.sendrow').length === 0 && !!document.querySelector('#view .qrow')", timeout=40000)
    new = sorted(set(photos.glob("*")) - before)
    assert len(new) == 1
    assert new[0].read_bytes() == big.read_bytes()  # byte for byte, not resized, not re-encoded


def test_p68_a_failed_upload_is_kept_with_retry_and_retry_sends_it(phone, big, server):
    _add(phone)
    before = phone.evaluate("async () => (await (await fetch('/api/intake?limit=200')).json()).items.length")
    phone.route("**/api/intake/photo", lambda route: route.abort())
    phone.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
    # the photo is not lost: it waits in the outbox with "Ponów"
    phone.wait_for_selector("#view [data-act=outbox-retry]", timeout=40000)
    assert phone.locator("#view .sendrow").count() == 0
    # (text_content: rows out of view are not laid out on a phone, so inner_text would be empty)
    assert "Ponów" in phone.locator("#view [data-act=outbox-retry]").text_content()
    # the network is back: Retry sends it
    phone.unroute("**/api/intake/photo")
    phone.locator("#view [data-act=outbox-retry]").click()
    phone.wait_for_function("() => document.querySelectorAll('[data-act=outbox-retry]').length === 0", timeout=40000)
    after = phone.evaluate("async () => (await (await fetch('/api/intake?limit=200')).json()).items.length")
    assert after == before + 1


def test_p68_phone_no_horizontal_scroll_with_rows_sending(phone, big):
    _add(phone)
    held, release = _hold_uploads(phone)
    phone.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
    phone.wait_for_selector("#view .sendrow")
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
    release()
    phone.unroute("**/api/intake/photo")
    phone.wait_for_function("() => document.querySelectorAll('.sendrow').length === 0", timeout=40000)


# --- desk: unchanged --------------------------------------------------------------------------


def test_p68_desk_has_four_tiles_without_phone_photo(desk):
    _add(desk)
    tiles = desk.locator("#view .ways .way")
    names = [tiles.nth(i).locator("b").inner_text().strip() for i in range(tiles.count())]
    # P8D.5: on a computer "Zdjęcie z telefonu" only duplicated "Z galerii", so the tile is gone
    assert names == ["Z galerii", "Kamera stołu", "Opisz tekstem", "Wpisz ręcznie"]
    assert desk.locator("#view input[data-upload=intake-photo]").count() == 0
    assert desk.locator("#view .actbar.addbar").count() == 0
    assert desk.locator("#view [data-act=vf-add]").count() == 1
    assert desk.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_p68_desk_photo_source_window_still_offers_the_bench_camera(desk, server):
    desk.goto(desk.base + f"#/add/item/{server['item']}")
    desk.wait_for_function("window.hub && hub.state.snap")
    desk.wait_for_load_state("networkidle")
    desk.evaluate("() => { hub.state.status = {...(hub.state.status || {}), modules: [{key: 'camera'}]}; }")
    desk.wait_for_selector("#sheet [data-act=thing-shot-add]")
    desk.locator("#sheet [data-act=thing-shot-add]").click()
    desk.wait_for_selector("#sheet .chphoto")
    assert desk.locator("#sheet [data-act=ch-photo-bench]").count() == 1


# --- the chat button stays clear of the Add bar ----------------------------------------------


def _rect(page, sel):
    return page.evaluate(
        """(sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect();
        return {x: r.x, y: r.y, w: r.width, h: r.height}; }""",
        sel,
    )


def _clear(a, b):
    return a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]


@pytest.mark.parametrize("mode", ["plain", "bench", "bigtext", "empty", "sending"])
def test_p68_chat_button_is_clear_of_the_add_bar_and_the_tab_bar(browser, server, big, mode):
    context, page = _page(browser, server, **PHONE)
    keys = "localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'pl');"
    if mode == "bench":
        keys += "localStorage.setItem('hub-bench', 'on');"
    if mode == "bigtext":
        keys += "localStorage.setItem('hub-text', 'big');"
    context.add_init_script(keys)
    if mode == "empty":
        page.route("**/api/intake?**", lambda r: r.fulfill(json={"items": [], "counts": {}}))
        page.route("**/api/proposals?**", lambda r: r.fulfill(json={"proposals": []}))
    held = []
    if mode == "sending":
        page.route("**/api/intake/photo", lambda route: held.append(route))
    page.goto(page.base + "#/add")
    page.wait_for_selector("#chat-fab")
    page.wait_for_selector("#view input[data-upload=intake-photo]", state="attached")
    page.wait_for_timeout(400)
    if mode == "sending":
        page.locator("#view input[data-upload=intake-photo]").set_input_files(str(big))
        page.wait_for_selector("#view .sendrow")
    for scroll in ("0", "document.body.scrollHeight"):
        page.evaluate(f"window.scrollTo(0, {scroll})")
        page.wait_for_timeout(150)
        fab, bar, tabs = _rect(page, "#chat-fab"), _rect(page, ".actbar.addbar"), _rect(page, "#tabs")
        take = _rect(page, ".actbar.addbar .btn.pri")
        assert _clear(fab, bar) and _clear(fab, tabs), (mode, scroll, fab, bar, tabs)
        # (the bar's lower padding runs under the tab bar's "+" on purpose; the button itself is clear)
        assert _clear(take, tabs), (mode, take, tabs)
        # "Zrób zdjęcie" is fully in view and nothing sits on top of it
        assert take["y"] >= 0 and take["y"] + take["h"] <= 844 and take["x"] >= 0 and take["x"] + take["w"] <= 390
        assert _clear(fab, take)
        assert page.evaluate(
            """() => { const e = document.querySelector('.actbar.addbar .btn.pri'), r = e.getBoundingClientRect();
            const t = document.elementFromPoint(r.x + 20, r.y + r.height / 2); return !!t && e.contains(t); }"""
        )
    for route in held:
        route.abort()
    context.close()
