"""Stage 5 of the hub2 rollout, step 4 (docs/formularz-czesci-hub2.md sections 4 and 6): adding by
hand on the shared part fields (`part-form.js`) and the shared quantity control (`qty.js`); on a phone
one screen with "More fields" instead of the five-step wizard.

The requests stay what they were: `POST /api/hub/parts` (multipart `spec` + photos, the spec gaining
`datasheet_url` and `shop_url`) and `POST /api/hub/parts/{id}/stock` `{quantity, box, label}`.
Remembered box and department, the supplier search (Enter in "What is it?") and "Add to this one"
keep working. The direct add (P5.3) is not wired here.
"""

import json
import re
from urllib.parse import urlparse

import pytest

from tests.test_hub2_stage3 import _read, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_photo import _bench

FORM = "#view form[data-form=manual]"
NEW_KEYS = {
    "manual.save_existing": ("Dołóż", "Add to it"),
    "manual.save_existing_next": ("Dołóż i wpisz następną", "Add to it and type the next"),
}
DIRECT_OR_QUEUE = r"/api/hub/parts(/direct)?"  # step 7: name + department + box go to the direct route
HIT = {"supplier": "tme", "supplier_name": "TME", "id": "BC547B-TME", "name": "BC547B", "mpn": "BC547B",
       "manufacturer": "ON Semi", "description": "NPN 45V", "category": "", "url": "https://tme.eu/x", "image": ""}


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _open(page, what="Etap piec ręcznie"):
    """The manual form; new parts are answered here (the queue is not the point), more pieces of a
    part go to the server; the suppliers answer with one hit."""
    seen = _bench(page, module=False)

    def parts(route):
        if route.request.method == "POST":
            seen.append(("POST", route.request.url, route.request.post_data_buffer))
            route.fulfill(status=201, json={"label": "P9", "id": 1, "wake": ""})
        else:
            route.fallback()

    page.route("**/api/hub/parts", parts)
    page.route("**/api/hub/suppliers/search*", lambda r: r.fulfill(json={"hits": [HIT], "errors": []}))
    _go(page, "#/add/manual")
    page.wait_for_selector("#what")
    if what:
        page.fill("#what", what)
    return seen


def _posts(seen, path_re):
    return [b for m, u, b in seen if m == "POST" and re.fullmatch(path_re, urlparse(u).path)]


def _wait(page, seen, path_re, n=1):
    for _ in range(60):
        if len(_posts(seen, path_re)) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(150)
    return _posts(seen, path_re)


def _spec_raw(body):
    return re.search(rb'name="spec"\r\n\r\n(.*?)\r\n--', body, re.S).group(1).decode()


def _more(page):
    """On a phone the rarer fields are folded: unfold them."""
    fold = page.locator(f"{FORM} details[data-pf-more]")
    if fold.count() and not fold.evaluate("(d) => d.open"):
        _tap(page, fold.locator("summary"))
    page.wait_for_selector(f"{FORM} [name=package]")


def _cat(page, name):
    return page.evaluate("(n) => hub.state.snap.categories.find((c) => c.name === n).id", name)


# --- static ------------------------------------------------------------------------------------


def test_stage5_manual_uses_the_shared_components_and_the_wizard_is_gone():
    add = _read("add.js")
    assert "partFieldsHtml(manual.fields" in add and "registerPartForm('manual'" in add and "qtyControl(manual.qty" in add
    assert "function submitPath()" in add  # the one place step 7 adds the direct add
    for gone in ("phoneSteps", "checkStep", "qtyEditor", "manualCatField", "'manual-go'", "'manual-qkind'", "'manual-step'",
                 "'manual-set'", "'manual-cat-pick'", "manualCategoryChanged", "manual.step = "):
        assert gone not in add, gone
    assert "manualCategoryChanged" not in _read("hub.js")


# --- the request ---------------------------------------------------------------------------------


def test_stage5_manual_new_part_sends_the_spec_as_before_plus_the_links(pg, extra):
    seen = _open(pg)
    tranz = _cat(pg, "Tranzystory")
    tranz_sec = pg.evaluate("(id) => hub.state.catById.get(id).sec", tranz)
    pg.fill(f"{FORM} [name=name]", "Etap piec BC547")
    _tap(pg, pg.locator(f"{FORM} [data-act=pf-cat-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    pg.fill("#ch-cat-q", "Tranzystory")
    pg.wait_for_timeout(80)
    _tap(pg, pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{tranz}']"))
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert pg.locator(f"{FORM} [name=name]").input_value() == "Etap piec BC547"
    assert pg.locator(f"{FORM} [data-pf-section] input[value='{tranz_sec}']").is_checked()  # the department follows
    _tap(pg, pg.locator(f"{FORM} label.segopt:has(input[value=approx])"))
    _tap(pg, pg.locator(f"{FORM} [data-act=qty-step][data-v='=50']"))
    _tap(pg, pg.locator(f"{FORM} [data-act=manual-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    _tap(pg, pg.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{extra['bare']}']").first)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    _more(pg)
    pg.fill(f"{FORM} [name=package]", "TO-92")
    pg.fill(f"{FORM} [name=datasheet_url]", "https://example.com/bc547.pdf")
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    # (a name, a department and a box: the add is direct since step 7; the spec is the same one)
    raw = _spec_raw(_wait(pg, seen, DIRECT_OR_QUEUE)[0])
    spec = json.loads(raw)
    assert list(spec) == ["name", "section", "category", "mpn", "manufacturer", "package", "mount", "description", "notes",
                          "datasheet_url", "shop_url", "quantity", "box", "supplier"]
    assert spec == {"name": "Etap piec BC547", "section": tranz_sec, "category": tranz, "mpn": "", "manufacturer": "",
                    "package": "TO-92", "mount": "", "description": "", "notes": "", "datasheet_url": "https://example.com/bc547.pdf",
                    "shop_url": "", "quantity": {"kind": "approx", "n": 50}, "box": extra["bare"], "supplier": None}
    pg.wait_for_selector("#view .done")


def test_stage5_manual_department_left_to_the_assistant_and_name_from_the_search(ldesk):
    seen = _open(ldesk, "Etap piec z pola szukania")
    assert ldesk.locator(f"{FORM} [data-pf-section] input[value='']").is_checked()  # "Asystent"
    ldesk.locator(f"{FORM} button[type=submit][value=done]").click()
    spec = json.loads(_spec_raw(_wait(ldesk, seen, r"/api/hub/parts")[0]))
    assert spec["name"] == "Etap piec z pola szukania" and spec["section"] is None and spec["category"] is None
    assert spec["quantity"] == {"kind": "exact", "n": 1}


def test_stage5_manual_next_keeps_box_and_department(pg, extra):
    seen = _open(pg)
    _tap(pg, pg.locator(f"{FORM} [data-pf-section] label.segopt", has_text="Modele"))
    _tap(pg, pg.locator(f"{FORM} [data-act=manual-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    _tap(pg, pg.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{extra['bare']}']").first)
    pg.wait_for_function("document.getElementById('sheet').hidden")
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=next]"))
    _wait(pg, seen, DIRECT_OR_QUEUE)
    pg.wait_for_function("document.getElementById('what')?.value === ''")
    assert pg.locator(f"{FORM} [data-pf-section] input[value='3']").is_checked()
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", extra["bare"])
    assert code in pg.locator(f"{FORM} .chip.bx.lg").first.inner_text()
    # Enter in a field presses the first submit button: "… and type the next" (the buttons of the
    # supplier list are plain buttons now, so they no longer catch it)
    pg.fill("#what", "Etap piec drugi")
    pg.locator(f"{FORM} [name=name]").press("Enter")
    spec = json.loads(_spec_raw(_wait(pg, seen, DIRECT_OR_QUEUE, 2)[1]))
    assert spec["section"] == 3 and spec["box"] == extra["bare"] and spec["name"] == "Etap piec drugi"


def test_stage5_manual_supplier_search_with_enter_fills_the_fields(pg):
    seen = _open(pg, "BC547")
    pg.locator("#what").press("Enter")
    hit = pg.locator("#view [data-act=manual-supplier]").first
    hit.wait_for()
    _tap(pg, hit)
    _more(pg)
    assert pg.locator(f"{FORM} [name=mpn]").input_value() == "BC547B"
    assert pg.locator(f"{FORM} [name=manufacturer]").input_value() == "ON Semi"
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    spec = json.loads(_spec_raw(_wait(pg, seen, r"/api/hub/parts")[0]))
    assert spec["supplier"] == {"key": "tme", "id": "BC547B-TME", "url": "https://tme.eu/x", "name": "TME"}
    assert spec["mpn"] == "BC547B" and spec["description"] == "NPN 45V"


def test_stage5_manual_supplier_fields_unfold_more_on_a_phone(lphone):
    _open(lphone, "BC547")
    lphone.locator("#what").press("Enter")
    lphone.locator("#view [data-act=manual-supplier]").first.tap()
    lphone.wait_for_selector(f"{FORM} details[data-pf-more][open]")


def test_stage5_manual_more_pieces_of_a_part_you_have(pg, server):
    part = server["parts"][1]
    seen = _open(pg, "Etap trzy opornik 1")
    button = pg.locator(f"#view [data-act=manual-existing][data-v='{part}']")
    button.wait_for()
    _tap(pg, button)
    pg.wait_for_selector("#view [data-act=manual-unchoose]")
    assert pg.locator(f"{FORM} [data-pf-section]").count() == 0 and pg.locator(f"{FORM} [name=package]").count() == 0
    labels = [b.inner_text().strip() for b in pg.locator(f"{FORM} .manualbar > .btn").all()]
    assert labels == ["Dołóż i wpisz następną", "Dołóż"]
    have = pg.evaluate("(id) => hub.state.byId.get(id).q.n", part)
    pg.fill(f"{FORM} [name=n]", "3")
    # "together N in this box" follows the typed amount without a redraw
    pg.wait_for_function("(n) => document.getElementById('manual-total')?.textContent.includes(String(n))", arg=have + 3)
    _tap(pg, pg.locator(f"{FORM} button[type=submit][value=done]"))
    body = _wait(pg, seen, rf"/api/hub/parts/{part}/stock")[0]
    slot = pg.evaluate("(id) => hub.state.byId.get(id).locs[0].box", part)
    assert json.loads(body) == {"quantity": {"kind": "exact", "n": 3}, "box": slot, "label": True}
    assert list(json.loads(body)) == ["quantity", "box", "label"]


# --- the phone: one screen ---------------------------------------------------------------------------


def test_stage5_manual_phone_is_one_screen_with_more_fields(lphone):
    _open(lphone)
    assert lphone.locator("#view .stage").count() == 0 and lphone.locator("[data-act=manual-go]").count() == 0
    for name in ("name", "category", "qkind", "n"):
        assert lphone.locator(f"{FORM} [name={name}]").count() >= 1, name
    assert lphone.locator(f"{FORM} [data-pf-section]").count() == 1
    assert lphone.locator(f"{FORM} [data-act=manual-pick]").is_visible()
    assert lphone.locator(f"{FORM} [data-act=manual-photo-add]").is_visible()
    fold = lphone.locator(f"{FORM} details[data-pf-more]")
    assert fold.count() == 1 and not fold.evaluate("(d) => d.open")
    assert not lphone.locator(f"{FORM} [name=package]").is_visible()
    _more(lphone)
    assert lphone.locator(f"{FORM} [name=package]").is_visible()
    assert lphone.evaluate("document.documentElement.scrollWidth") <= 390


def test_stage5_manual_phone_buttons_stick_above_the_tabs_and_clear_of_the_chat(lphone):
    _open(lphone)
    lphone.evaluate("() => window.scrollTo(0, 0)")
    lphone.wait_for_timeout(200)
    boxes = lphone.evaluate(
        """() => { const r = (e) => e && e.checkVisibility() ? e.getBoundingClientRect().toJSON() : null;
        return {bar: r(document.querySelector('.manualbar')), buttons: [...document.querySelectorAll('.manualbar > .btn')].map(r),
                tabs: r(document.querySelector('.tabs')), fab: r(document.querySelector('.chat-fab')),
                pos: getComputedStyle(document.querySelector('.manualbar')).position, h: innerHeight}; }"""
    )
    assert boxes["pos"] == "fixed" and boxes["bar"]["bottom"] <= boxes["h"]
    meet = lambda a, b: a and b and not (a["right"] <= b["left"] or b["right"] <= a["left"] or a["bottom"] <= b["top"] or b["bottom"] <= a["top"])  # noqa: E731
    for button in boxes["buttons"]:
        assert button and not meet(button, boxes["tabs"]) and not meet(button, boxes["fab"]), boxes
    # the last field can be scrolled out from under the bar
    _more(lphone)
    lphone.locator(f"{FORM} [name=shop_url]").scroll_into_view_if_needed()
    last = lphone.locator(f"{FORM} [name=shop_url]").bounding_box()
    assert last["y"] + last["height"] <= boxes["bar"]["top"] + 1


def test_stage5_manual_fields_are_on_the_control_scale(pg):
    _open(pg)
    _more(pg)
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    heights = pg.evaluate(
        "(f) => [...document.querySelectorAll(f + ' input.inp, ' + f + ' select.inp')].filter((e) => e.checkVisibility()).map((e) => [e.name, Math.round(e.getBoundingClientRect().height)])",
        FORM,
    )
    assert heights and all(abs(h - hit) <= 1 for _, h in heights), heights
    sizes = pg.evaluate(
        """(f) => { const box = document.querySelector(f + ' .qtyc'); const h = (e) => Math.round(e.getBoundingClientRect().height);
        return {seg: h(box.querySelector('.seg')), num: h(box.querySelector('input[name=n]')),
                buttons: [...box.querySelectorAll('.btn, .chip-btn')].filter((e) => e.checkVisibility()).map(h)}; }""",
        FORM,
    )
    assert sizes["seg"] <= max(sizes["buttons"] + [hit]) + 1 and sizes["num"] <= max(sizes["buttons"] + [hit]) + 1, sizes


def test_stage5_manual_desk_keeps_its_layout(ldesk):
    _open(ldesk)
    assert ldesk.locator("#view form.manual > aside.preview").is_visible()
    assert ldesk.locator("#view form.manual .blocks > section").count() == 2  # amount | box
    assert ldesk.locator(f"{FORM} details[data-pf-more]").count() == 0  # nothing folded on a desk
    assert ldesk.locator(f"{FORM} [name=shop_url]").is_visible()
    assert ldesk.locator("#view .seg a[href='#/add/series']").count() == 1  # one / series switch


def test_stage5_manual_new_text_in_both_languages():
    from tests.test_hub2_stage3 import _texts

    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en, key
    assert pl["manual.step.qty"] == "Ilość" and en["manual.step.details"] == "More fields · optional"
