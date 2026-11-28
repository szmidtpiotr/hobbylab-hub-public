"""Stage 5 of the hub2 rollout, step 7 (docs/formularz-czesci-hub2.md section 5, P5.3): adding by
hand writes a NEW part at once (`POST /api/hub/parts/direct`) when the name, a box and a department
are known; otherwise the old queue path (`POST /api/hub/parts`) stays exactly as it was.

Real server from the fixture (it has the endpoint), Chromium, a desk (1440x900) and a phone (390x844).
"""

import json
import re
from urllib.parse import urlparse

import pytest

from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage5_manual import FORM, _cat, _spec_raw, _tap

NEW_KEYS = {
    "manual.direct_hint": ("Trafi do magazynu od razu · asystent uzupełni resztę", "Goes into the inventory at once · the assistant fills in the rest"),
    "manual.direct_next": ("Dodaj i wpisz następną", "Add and type the next"),
    "manual.direct_save": ("Dodaj do magazynu", "Add to the inventory"),
    "manual.missing": ("Brakuje {what} — część pójdzie do asystenta", "Missing {what} — the part goes to the assistant"),
    "manual.missing_name": ("nazwy", "the name"),
    "manual.missing_box": ("pudełka", "a box"),
    "manual.missing_section": ("działu", "a department"),
    "manual.missing_join": (" i ", " and "),
    "manual.preview_direct": ("Od razu do magazynu", "Straight into the inventory"),
    "manual.preview_review": ("Do weryfikacji", "For review"),
    "manual.done_assistant": ("Asystent uzupełni dane", "The assistant will fill in the details"),
    "manual.waits": ("Czeka na ekranie Dodaj", "Waiting on the Add screen"),
}
DIRECT = "/api/hub/parts/direct"
KEYS = ["name", "section", "category", "mpn", "manufacturer", "package", "mount", "description", "notes",
        "datasheet_url", "shop_url", "quantity", "box", "supplier"]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _open(page):
    """The manual form on the real server; every request is noted as (method, path, body)."""
    seen = []
    page.on("request", lambda r: seen.append((r.method, urlparse(r.url).path, r.post_data_buffer)))
    _go(page, "#/add/manual")
    page.wait_for_selector("#what")
    return seen


def _section(page, name):
    _tap(page, page.locator(f"{FORM} [data-pf-section] label.segopt", has_text=name))


def _box(page, box):
    _tap(page, page.locator(f"{FORM} [data-act=manual-pick]"))
    page.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    _tap(page, page.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{box}']").first)
    page.wait_for_function("document.getElementById('sheet').hidden")


def _posts(seen, path):
    return [b for m, p, b in seen if m == "POST" and p == path]


def _wait(page, seen, path, n=1):
    for _ in range(60):
        if len(_posts(seen, path)) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(200)
    return _posts(seen, path)


def _buttons(page):
    return [b.inner_text().strip() for b in page.locator(f"{FORM} .manualbar > .btn").all()]


def _status(page, part):
    return page.evaluate("async (id) => (await fetch('/api/warsztat/parts/' + id)).status", part)


def _fill_direct(page, name, extra):
    page.fill(f"{FORM} [name=name]", name)
    _section(page, "Części")
    _box(page, extra["bare"])


# --- static ------------------------------------------------------------------------------------


def test_stage5_direct_is_wired_in_the_one_place():
    add = _read("add.js")
    assert "'/api/hub/parts/direct'" in add and "function submitPath()" in add and "function patchSubmitBar()" in add
    assert "hooks.sheetClosing" in _read("hub.js")


def test_stage5_direct_new_text_in_both_languages():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en, key


# --- the request ---------------------------------------------------------------------------------


def test_stage5_direct_goes_to_the_direct_route_and_undo_removes_the_part(pg, extra):
    seen = _open(pg)
    name = f"Direct add {pg.viewport_size['width']}"
    _fill_direct(pg, name, extra)
    assert _buttons(pg) == ["Dodaj i wpisz następną", "Dodaj do magazynu"]
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    body = _wait(pg, seen, DIRECT)[0]
    assert _posts(seen, "/api/hub/parts") == []
    spec = json.loads(_spec_raw(body))
    assert list(spec) == KEYS
    assert spec["name"] == name and spec["section"] == 1 and spec["category"] is None and spec["box"] == extra["bare"]
    assert spec["quantity"] == {"kind": "exact", "n": 1} and spec["supplier"] is None and "decision" not in spec
    pg.wait_for_selector("#view .done")
    assert "Asystent uzupełni dane" in pg.locator("#view .done").inner_text()
    link = pg.locator("#view .done a[href^='#/part/']").first
    part = int(link.get_attribute("href").split("/")[-1])
    assert pg.evaluate("(id) => hub.state.byId.get(id).locs.map((l) => l.box)", part) == [extra["bare"]]
    assert _status(pg, part) == 200
    _tap(pg, pg.locator("#toast [data-act=undo-batch]"))
    pg.wait_for_function("(id) => fetch('/api/warsztat/parts/' + id).then((r) => r.status !== 200)", arg=part)


def test_stage5_direct_without_a_box_keeps_the_queue_request_as_it_was(pg):
    seen = _open(pg)
    pg.fill(f"{FORM} [name=name]", "Direct no box")
    _section(pg, "Części")
    assert "Brakuje pudełka — część pójdzie do asystenta" in pg.locator("#manual-path").inner_text()
    assert _buttons(pg) == ["Wyślij i wpisz następną", "Wyślij do weryfikacji"]
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    body = _wait(pg, seen, "/api/hub/parts")[0]
    assert _posts(seen, DIRECT) == []
    spec = json.loads(_spec_raw(body))
    # the shape test_hub2_stage5_manual.py pins
    assert list(spec) == KEYS and spec["box"] is None and spec["section"] == 1 and spec["name"] == "Direct no box"
    pg.wait_for_selector("#view .done")
    assert "Asystent uzupełni dane" not in pg.locator("#view .done").inner_text()


def test_stage5_direct_label_and_sentence_switch_in_place_while_typing(pg, extra):
    _open(pg)
    _section(pg, "Części")
    _box(pg, extra["bare"])
    field = pg.locator(f"{FORM} [name=name]")
    field.click()
    pg.evaluate("() => { window.__field = document.querySelector('form[data-form=manual] [name=name]'); }")
    assert "Brakuje nazwy" in pg.locator("#manual-path").inner_text()
    assert _buttons(pg) == ["Wyślij i wpisz następną", "Wyślij do weryfikacji"]
    pg.keyboard.type("Typed in place")
    assert pg.locator("#manual-path").inner_text() == "Trafi do magazynu od razu · asystent uzupełni resztę"
    assert _buttons(pg) == ["Dodaj i wpisz następną", "Dodaj do magazynu"]
    same = "() => document.activeElement === window.__field && document.activeElement.isConnected"
    assert pg.evaluate(same)
    if pg.viewport_size["width"] > 700:
        assert pg.locator("#manual-mode").inner_text() == "Od razu do magazynu"
    # emptying the name and switching the department patch the same way, the field stays
    pg.keyboard.press("Control+A")
    pg.keyboard.press("Backspace")
    assert "Brakuje nazwy" in pg.locator("#manual-path").inner_text() and pg.evaluate(same)
    pg.keyboard.type("x")
    _section(pg, "Asystent")
    assert "Brakuje działu" in pg.locator("#manual-path").inner_text()
    assert _buttons(pg) == ["Wyślij i wpisz następną", "Wyślij do weryfikacji"]
    assert pg.evaluate("() => window.__field.isConnected")
    _section(pg, "Modele")
    assert _buttons(pg) == ["Dodaj i wpisz następną", "Dodaj do magazynu"]
    if pg.viewport_size["width"] > 700:
        assert pg.locator("#manual-mode").inner_text() == "Od razu do magazynu"
        _section(pg, "Asystent")
        assert pg.locator("#manual-mode").inner_text() == "Do weryfikacji"


def test_stage5_direct_a_category_stands_in_for_the_department(pg, extra):
    seen = _open(pg)
    cat = _cat(pg, "Tranzystory")
    pg.fill(f"{FORM} [name=name]", "Direct by category")
    _box(pg, extra["bare"])
    assert _buttons(pg)[1] == "Wyślij do weryfikacji"  # no department yet
    _tap(pg, pg.locator(f"{FORM} [data-act=pf-cat-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    pg.fill("#ch-cat-q", "Tranzystory")
    pg.wait_for_timeout(80)
    _tap(pg, pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{cat}']"))
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert _buttons(pg)[1] == "Dodaj do magazynu"
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    spec = json.loads(_spec_raw(_wait(pg, seen, DIRECT)[0]))
    assert spec["category"] == cat and spec["name"] == "Direct by category"
    pg.wait_for_selector("#view .done")


def test_stage5_direct_a_failed_add_keeps_the_form(pg, extra):
    _open(pg)
    _fill_direct(pg, "Direct refused", extra)
    pg.route("**/api/hub/parts/direct", lambda r: r.fulfill(status=409, json={"detail": "Brakuje nazwy, działu albo pudełka"}))
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    pg.wait_for_function("document.getElementById('toast').classList.contains('err')")
    assert "Brakuje nazwy, działu albo pudełka" in pg.locator("#toast").inner_text()
    assert pg.locator(f"{FORM} [name=name]").input_value() == "Direct refused"
    assert pg.locator("#view .done").count() == 0
    # a double tap sends once
    pg.unroute("**/api/hub/parts/direct")
    sent = []
    pg.route("**/api/hub/parts/direct", lambda r: (sent.append(1), r.fulfill(status=409, json={"detail": "x"})))
    pg.evaluate("() => { const b = document.querySelector('form[data-form=manual] button[value=done]'); b.click(); b.click(); }")
    pg.wait_for_timeout(500)
    assert len(sent) == 1


# --- a similar part ---------------------------------------------------------------------------


def test_stage5_direct_similar_part_opens_the_window_and_new_part_finishes(pg, extra):
    seen = _open(pg)
    name = f"Etap trzy opornik 1 v{pg.viewport_size['width']}"  # contains the name of a part we have
    _fill_direct(pg, name, extra)
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-similar'")
    assert "Etap trzy opornik 1" in pg.locator("#sheet").inner_text()
    pid = pg.evaluate("hub.state.sheet.id")
    assert pg.locator("#view .done").count() == 0
    _tap(pg, pg.locator("#sheet [data-act=prop-new]"))
    approve = _wait(pg, seen, f"/api/proposals/{pid}/approve")
    assert json.loads(approve[0]) == {"force_new": True}
    pg.wait_for_selector("#view .done")
    assert "Asystent uzupełni dane" in pg.locator("#view .done").inner_text()
    assert pg.locator("#toast [data-act=undo-batch]").count() == 1


def test_stage5_direct_closing_the_similar_window_says_the_part_waits(pg, extra):
    seen = _open(pg)
    name = f"Etap trzy opornik 2 w{pg.viewport_size['width']}"
    _fill_direct(pg, name, extra)
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'prop-similar'")
    _tap(pg, pg.locator("#sheet button[data-act=sheet-close]").first)
    pg.wait_for_function("!hub.state.sheet")
    assert "Czeka na ekranie Dodaj" in pg.locator("#toast").inner_text()
    assert _posts(seen, "/api/hub/parts") == []
    # the part waits on the Add screen, so the form is fresh: box and department kept, the rest gone
    pg.wait_for_function("document.querySelector('form[data-form=manual] [name=name]')?.value === ''")
    assert pg.locator(f"{FORM} [data-pf-section] label.segopt:has(input:checked)").inner_text().strip() == "Części"
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", extra["bare"])
    assert code in pg.locator(f"{FORM} .chip.bx.lg").first.inner_text()
    assert pg.evaluate("() => hub.state.sheet") is None
    # a second submit is not possible with the old data (no name any more)...
    assert "Brakuje nazwy" in pg.locator("#manual-path").inner_text()
    # ...and exactly one pending proposal carries the name
    pend = pg.evaluate("async () => (await (await fetch('/api/proposals?status=pending&limit=500')).json())")
    rows = pend.get("proposals", pend) if isinstance(pend, dict) else pend
    assert sum(1 for r in rows if json.dumps(r).count(name) ) == 1


# --- the next one ---------------------------------------------------------------------------------


def test_stage5_direct_add_and_type_the_next_keeps_box_and_department(pg, extra):
    seen = _open(pg)
    _fill_direct(pg, f"Direct next {pg.viewport_size['width']}", extra)
    _section(pg, "Modele")
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=next]"))
    _wait(pg, seen, DIRECT)
    pg.wait_for_selector("#toast [data-act=undo-batch]")
    pg.wait_for_function("document.querySelector('form[data-form=manual] [name=name]')?.value === ''")
    assert pg.locator(f"{FORM} [data-pf-section] input[value='3']").is_checked()
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", extra["bare"])
    assert code in pg.locator(f"{FORM} .chip.bx.lg").first.inner_text()
    assert "Brakuje nazwy" in pg.locator("#manual-path").inner_text()


# --- the screen rules ------------------------------------------------------------------------------


def test_stage5_direct_one_primary_button_and_the_phone_bar_is_clear(pg, extra):
    _open(pg)
    for ready in (False, True):
        if ready:
            _fill_direct(pg, "Direct rules", extra)
        pri = pg.evaluate("() => [...document.querySelectorAll('#view .btn.pri')].filter((e) => e.checkVisibility()).length")
        assert pri == 1, ready
    if pg.viewport_size["width"] < 500:
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.wait_for_timeout(200)
        boxes = pg.evaluate(
            """() => { const r = (e) => e && e.checkVisibility() ? e.getBoundingClientRect().toJSON() : null;
            return {buttons: [...document.querySelectorAll('.manualbar > .btn')].map(r),
                    tabs: r(document.querySelector('.tabs')), fab: r(document.querySelector('.chat-fab'))}; }"""
        )
        meet = lambda a, b: a and b and not (a["right"] <= b["left"] or b["right"] <= a["left"] or a["bottom"] <= b["top"] or b["bottom"] <= a["top"])  # noqa: E731
        for button in boxes["buttons"]:
            assert button and not meet(button, boxes["tabs"]) and not meet(button, boxes["fab"]), boxes
