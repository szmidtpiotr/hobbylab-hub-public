"""P8.11 (hub2): the photo of a whole box — the choice of the box, the corner editor, the cut preview,
the state in the queue and in the item window (docs/zdjecie-pudelka-hub2.md section 5).

Real server from the fixture, Chromium at 1440x900 and 390x844 (touch). Synthetic grid photo made with
Pillow; the model is never called.
"""

import json
import re
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, ldesk, lphone  # noqa: F401

PL = _texts("pl")
EN = _texts("en")
CELLS = [{"r": r, "c": c, "h": 1, "w": 1} for r in range(3) for c in range(5)]


@pytest.fixture(scope="module")
def photo(tmp_path_factory) -> Path:
    """A top view of a 3x5 box: dark walls, light compartments (1200x900)."""
    img = Image.new("RGB", (1200, 900), (150, 150, 150))
    draw = ImageDraw.Draw(img)
    draw.rectangle((60, 60, 1140, 840), fill=(20, 20, 20))
    for r in range(3):
        for c in range(5):
            x0, y0 = 60 + c * 216 + 8, 60 + r * 260 + 8
            draw.rectangle((x0, y0, x0 + 200, y0 + 244), fill=(40 + r * 60, 120 + c * 20, 200 - r * 40))
    path = tmp_path_factory.mktemp("wb") / "box.jpg"
    img.save(path, "JPEG", quality=85)
    return path


@pytest.fixture(scope="module")
def boxes(server):  # noqa: F811
    grid = _call(server, "POST", "/api/hub/boxes/layout", {"rows": 3, "cols": 5, "cells": CELLS, "parent": None, "name": "M91 PUDEŁKO SIATKA"})
    other = _call(server, "POST", "/api/hub/boxes/layout", {"rows": 1, "cols": 2, "cells": CELLS[:2], "parent": None, "name": "M93 DRUGIE"})
    bare = _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": "M92 BEZ SIATKI"})
    return {"grid": grid["box"], "other": other["box"], "bare": bare["created"]}


def _upload(page, photo, **fields):
    response = page.request.post(
        page.base.replace("/hub2/", "") + "/api/intake/photo",
        multipart={"photo": {"name": "box.jpg", "mimeType": "image/jpeg", "buffer": photo.read_bytes()}, **fields},
    )
    assert response.status == 201, response.text()
    return response.json()


def _state(server, iid):
    return _call(server, "GET", f"/api/intake/{iid}/box")


def _open_thing(page, iid):
    _go(page, "#/add")
    page.evaluate("(i) => { hub.actions['thing-open'](String(i)); hub.render(); }", iid)
    page.wait_for_selector("#sheet [data-act=thing-recognize]")


def _open_editor(page, iid):
    _open_thing(page, iid)
    page.locator("#sheet [data-act=wb-fix]").click()
    page.wait_for_selector("#sheet [data-wb-stage] .wbh")
    page.wait_for_function("() => { const i = document.querySelector('#sheet [data-wb-stage] img'); return i && i.complete && i.naturalWidth > 0; }")


def _centre(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def _drag(page, i, dx, dy):
    x, y = _centre(page.locator(f"#sheet .wbh[data-wb-h='{i}']"))
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4)
    page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()


def _no_hscroll(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= Math.ceil(window.visualViewport.width) && document.body.scrollWidth <= Math.ceil(window.visualViewport.width)")


# --- static ------------------------------------------------------------------------------------------


def test_texts_in_both_languages_and_no_native_dialogs():
    used = set(re.findall(r"\bt\('(wb\.[\w.]+)'", _read("wholebox.js") + _read("add.js") + _read("outbox-hub.js")))
    assert used and not {k for k in used if k not in PL or k not in EN}
    assert all(PL[k] and EN[k] for k in PL if k.startswith("wb."))
    code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read("wholebox.js"))
    assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code)
    assert "only" in _read("choose-place.js") and "wb-add" in _read("add.js") and "wholeBoxBlock" in _read("thing.js")


# --- 1. the choice on Add, the upload and the editor ---------------------------------------------


def test_add_choice_limited_to_boxes_with_a_grid_sends_whole_box_and_opens_the_editor(ldesk, server, boxes, photo):
    page = ldesk
    _go(page, "#/add")
    page.locator("#view [data-act=wb-add]").click()
    page.wait_for_selector("#sheet [data-act=ch-place-box]")
    assert page.locator("#sheet h2").first.inner_text().strip() == "Które pudełko jest na zdjęciu?"
    names = page.locator("#sheet [data-act=ch-place-box]").all_inner_texts()
    joined = " | ".join(names)
    assert "M91" in joined and "M93" in joined and "M92" not in joined  # the bare box is not offered
    page.locator("#sheet [data-act=ch-place-box]", has_text="M91").first.click()
    page.wait_for_function("() => document.querySelector('#sheet h2')?.textContent.includes('Zdjęcie całego pudełka M91 (3×5)')")
    page.locator("#sheet input[type=file]").last.set_input_files(str(photo))
    page.wait_for_selector("#sheet [data-wb-stage] .wbh")
    assert page.locator("#sheet .wbh").count() == 4
    assert [page.locator(f"#sheet .wbh[data-wb-h='{i}'] b").inner_text() for i in range(4)] == ["1", "2", "3", "4"]
    assert page.locator("#sheet svg polygon.ln").count() == 15 and page.locator("#sheet .wbcode").count() == 15
    assert "M91/01" in page.locator("#sheet .wbcode").first.inner_text()
    for i in range(4):
        box = page.locator(f"#sheet .wbh[data-wb-h='{i}']").bounding_box()
        assert box["width"] >= 43.9 and box["height"] >= 43.9
    listing = _call(server, "GET", "/api/intake")
    items = listing["items"] if isinstance(listing, dict) else listing
    mine = [i for i in items if (i.get("whole_box") or {}).get("box_code") == "M91"]
    # the server got whole_box with the upload (the item carries the mode)
    assert mine and mine[-1]["whole_box"]["corners_set"] is False


# --- 2. drag, save, preview, disable ------------------------------------------------------------


def test_drag_a_handle_and_save_puts_the_new_corners(ldesk, server, boxes, photo):
    page = ldesk
    item = _upload(page, photo, whole_box=str(boxes["grid"]))
    assert "whole_box_error" not in item
    before = _state(server, item["id"])
    _open_thing(page, item["id"])
    assert "całe pudełko M91" in page.locator("#sheet .wbbadge").inner_text()
    assert "Rogi jeszcze nie ustawione" in page.locator("#sheet .wbblock").inner_text()
    page.locator("#sheet [data-act=wb-fix]").click()
    page.wait_for_selector("#sheet [data-wb-stage] .wbh")
    page.wait_for_function("() => { const i = document.querySelector('#sheet [data-wb-stage] img'); return i && i.complete && i.naturalWidth > 0; }")
    lines = page.locator("#sheet svg polygon.ln").first.get_attribute("points")
    _drag(page, 0, 30, 20)
    assert page.locator("#sheet svg polygon.ln").first.get_attribute("points") != lines  # the grid follows the handle at once
    page.locator("#sheet [data-act=wb-save]").click()
    page.wait_for_function("() => document.querySelector('#sheet [data-act=thing-recognize]')")
    after = _state(server, item["id"])
    assert after["corners_set"] is True and after["corners"][0] != before["corners"][0]
    assert after["corners"][0][0] > before["corners"][0][0] and after["corners"][0][1] > before["corners"][0][1]
    assert after["corners"][1:] == before["corners"][1:]


def test_preview_shows_the_cut_and_back_to_the_editor(ldesk, server, boxes, photo):
    page = ldesk
    item = _upload(page, photo, whole_box=str(boxes["grid"]))
    _open_editor(page, item["id"])
    page.locator("#sheet [data-act=wb-preview]").click()
    page.wait_for_selector("#sheet .wbsheet img")
    page.wait_for_function("() => { const i = document.querySelector('#sheet .wbsheet img'); return i && i.complete && i.naturalWidth > 100; }")
    assert _state(server, item["id"])["corners_set"] is True  # the preview is cut from saved corners
    page.locator("#sheet [data-act=wb-edit]").first.click()
    page.wait_for_selector("#sheet [data-wb-stage] .wbh")


def test_turn_off_from_the_item_window_and_undo(ldesk, server, boxes, photo):
    page = ldesk
    item = _upload(page, photo, whole_box=str(boxes["grid"]))
    _open_thing(page, item["id"])
    page.locator("#sheet [data-act=wb-plain]").click()
    page.wait_for_function("() => !document.querySelector('#sheet .wbbadge')")
    assert _state(server, item["id"])["active"] is False
    assert page.locator("#sheet [data-act=wb-set]").count() == 1  # and it can be set again
    page.locator("#toast [data-act=undo-local]").click()
    page.wait_for_function("() => document.querySelector('#sheet .wbbadge')")
    assert _state(server, item["id"])["active"] is True


def test_set_for_an_existing_item_with_the_shared_window(ldesk, server, boxes, photo):
    page = ldesk
    item = _upload(page, photo)
    assert item.get("whole_box") is None
    _open_thing(page, item["id"])
    page.locator("#sheet [data-act=wb-set]").click()
    page.wait_for_selector("#sheet [data-act=ch-place-box]")
    page.locator("#sheet [data-act=ch-place-box]", has_text="M93").first.click()
    page.wait_for_selector("#sheet [data-wb-stage] .wbh")
    assert _state(server, item["id"])["box"]["code"] == "M93"
    assert page.locator("#sheet .wbcode").count() == 2


# --- refusals --------------------------------------------------------------------------------------


def test_a_box_without_a_grid_is_refused_and_a_bad_quad_is_shown_readably(ldesk, server, boxes, photo):
    page = ldesk
    item = _upload(page, photo, whole_box=str(boxes["bare"]))
    assert item["whole_box_error"] and not item.get("whole_box")  # the photo stays, as an ordinary one
    good = _upload(page, photo, whole_box=str(boxes["grid"]))
    _open_editor(page, good["id"])
    before = _state(server, good["id"])
    # corner 1 dragged over corner 3: the quad is no longer convex and clockwise
    x1, y1 = _centre(page.locator("#sheet .wbh[data-wb-h='0']"))
    x3, y3 = _centre(page.locator("#sheet .wbh[data-wb-h='2']"))
    _drag(page, 0, x3 - x1 + 10, y3 - y1 + 10)
    page.locator("#sheet [data-act=wb-save]").click()
    page.wait_for_selector("#sheet .wbwarn[role=alert]")
    assert len(page.locator("#sheet .wbwarn").inner_text().strip()) > 10
    assert _state(server, good["id"])["corners"] == before["corners"]


def test_a_locked_item_shows_the_reason_and_disables_the_controls(ldesk, server, boxes, photo):
    page = ldesk
    item = _upload(page, photo, whole_box=str(boxes["grid"]))
    _call(server, "POST", f"/api/intake/{item['id']}/recognize?wanted=true")
    _open_thing(page, item["id"])
    assert page.locator("#sheet [data-act=wb-fix]").is_disabled()
    page.evaluate("(i) => { hub.actions['wb-fix'](); hub.render(); }", item["id"])
    page.wait_for_selector("#sheet .wbwarn[role=alert]")
    assert "zlecone" in page.locator("#sheet .wbwarn").first.inner_text()
    assert page.locator("#sheet [data-act=wb-save]").is_disabled()


# --- phone and themes ----------------------------------------------------------------------------------


def test_phone_editor_fits_390_and_handles_are_touch_sized(lphone, server, boxes, photo):
    page = lphone
    assert page.viewport_size["width"] == 390
    _go(page, "#/add")
    assert page.locator("#view .addwb [data-act=wb-add]").count() == 1 and page.locator("#view .addother [data-act=wb-add]").count() == 0  # its own quiet row below the three ways (P6.8: one primary, three quiet ways)
    assert page.locator("#view .addbar .btn.pri").count() == 1 and page.locator("#view .addother .btn.pri").count() == 0  # the one primary stays "Zrób zdjęcie"
    item = _upload(page, photo, whole_box=str(boxes["grid"]))
    _open_editor(page, item["id"])
    assert _no_hscroll(page)
    stage = page.locator("#sheet [data-wb-stage]").bounding_box()
    assert stage["width"] <= 390
    for i in range(4):
        box = page.locator(f"#sheet .wbh[data-wb-h='{i}']").bounding_box()
        assert box["width"] >= 43.9 and box["height"] >= 43.9 and box["x"] >= 0 and box["x"] + box["width"] <= 390
    _drag(page, 2, -20, -15)
    assert _no_hscroll(page)
    page.locator("#sheet [data-act=wb-preview]").click()
    page.wait_for_selector("#sheet .wbsheet img")
    assert _no_hscroll(page)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_both_themes_draw_the_overlay(browser, server, boxes, photo, theme):  # noqa: F811
    from tests.test_hub2_stage3 import _page, _pl

    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    context.add_init_script(f"localStorage.setItem('hub-theme', '{theme}')")
    _pl(page)
    try:
        item = _upload(page, photo, whole_box=str(boxes["grid"]))
        _open_editor(page, item["id"])
        colours = page.evaluate("""() => {
          const s = (q, p) => getComputedStyle(document.querySelector(q))[p];
          return {line: s('#sheet polygon.ln', 'stroke'), halo: s('#sheet polygon.halo', 'stroke'), outer: s('#sheet polygon.outer', 'stroke'),
                  handle: s('#sheet .wbh:not(.first) b', 'backgroundColor'), first: s('#sheet .wbh.first b', 'backgroundColor'), code: s('#sheet .wbcode', 'color')};
        }""")
        assert all(v and v not in ("none", "rgba(0, 0, 0, 0)") for v in colours.values()), colours
        assert colours["line"] != colours["halo"] and colours["handle"] != colours["first"]
        assert page.evaluate("() => document.documentElement.dataset.theme || ''") in (theme, "")
    finally:
        context.close()
