"""Stage 5 of the hub2 rollout, step 3 (UI): the proposal's edit sheet `prop-edit` on the shared part
fields (`part-form.js`) and the shared quantity control (`qty.js`), docs/formularz-czesci-hub2.md 4.1-4.2.

`PATCH /api/proposals/{id}` keeps what it sent before for the old fields (same keys, same order) and
adds `instock_unknown` + `bucket: ''` when the amount changes, and `fields` (manufacturer, package,
mount, links) only when one of those changed. The server's answer is stubbed here: the server side
of `fields` is another step. The draft survives the category and place windows, a shot and the tester.
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from tests.test_hub2_stage3 import _jpeg, _read, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_photo import _bench

FORM = "#sheet form[data-form=prop-edit]"


@pytest.fixture(scope="module")
def props(server):  # noqa: F811
    """Fresh proposals for each test (counted 4, category written the assistant's way "Części →
    Moduły"), one "about" by a bucket word, one with two shots, one with a bare category name."""
    root = Path(server["hub_db"]).parent

    async def make():
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        store = ProposalStore(db)
        out = {"plain": []}
        for i in range(30):
            shot = await queue.add_photo(_jpeg())
            made = await store.create(shot.id, [({"name": f"Etap piec propozycja {i:02d}", "amount": 4, "category": "Części → Moduły",
                                                  "manufacturer": "Producent", "mpn": "MPN1", "description": "opis", "note": "uwaga"}, {})])
            out["plain"].append(made[0].id)
        shot = await queue.add_photo(_jpeg())
        made = await store.create(shot.id, [({"name": "Etap piec kubełek", "amount": 100, "bucket": "dużo", "category": "Moduły"}, {})])
        out["bucket"] = made[0].id
        shot = await queue.add_photo(_jpeg())
        made = await store.create(shot.id, [({"name": "Etap piec sama nazwa kategorii", "amount": 2, "category": "Moduły"}, {})])
        out["bare_cat"] = made[0].id
        main = await queue.add_photo(_jpeg())
        await queue.add_photo(_jpeg(), parent_id=main.id)
        made = await store.create(main.id, [({"name": "Etap piec dwa ujęcia", "amount": 3, "category": "Moduły"}, {})])
        out["shots"] = made[0].id
        out["shots_item"] = main.id
        return out

    with ThreadPoolExecutor(max_workers=1) as pool:
        made = pool.submit(asyncio.run, make()).result()
    made["next"] = 0
    return made


@pytest.fixture
def prop(props):
    props["next"] += 1
    return props["plain"][props["next"] - 1]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _open(page, pid):
    """The Add screen with the proposal's sheet open; PATCH and approve are answered here."""
    _bench(page, module=False)
    sent = []

    def reply(route):
        request = route.request
        if request.method == "PATCH":
            sent.append(("PATCH", request.post_data))
            route.fulfill(json={})
        elif request.method == "POST" and request.url.endswith("/approve"):
            sent.append(("APPROVE", request.post_data))
            route.fulfill(json={"proposal": {}, "created": [], "warnings": []})
        else:
            route.fallback()

    page.route(re.compile(r".*/api/proposals/\d+(/approve)?$"), reply)
    _go(page, "#/add")
    sel = f"#view [data-act=prop-edit][data-v='{pid}']"
    page.wait_for_selector(sel)
    _tap(page, page.locator(sel).first)
    page.wait_for_selector(FORM)
    page.wait_for_timeout(150)
    return sent


def _save(page, approve=False):
    _tap(page, page.locator(f"{FORM} button[type=submit][value=approve]" if approve else f"{FORM} button[type=submit]:not([value])"))


def _patches(page, sent, n=1):
    for _ in range(50):
        if len([s for s in sent if s[0] == "PATCH"]) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(150)
    return [json.loads(b) for k, b in sent if k == "PATCH"]


def _raw(page, sent):
    _patches(page, sent)
    return [b for k, b in sent if k == "PATCH"]


# --- static ------------------------------------------------------------------------------------


def test_stage5_prop_uses_the_shared_components():
    add = _read("add.js")
    assert "partFieldsHtml(values, {form: 'prop-edit'" in add and "registerPartForm('prop-edit'" in add
    assert "qtyControl(qty)" in add and "export function propDraft()" in add
    for gone in ("propCategoryField", "'prop-cat-pick'", "field('amount'", "field('note'"):
        assert gone not in add, gone
    assert "propDraft" in _read("thing.js")


# --- the fields ------------------------------------------------------------------------------------


def test_stage5_prop_has_the_shared_fields_amount_and_place(pg, prop):
    _open(pg, prop)
    names = pg.evaluate("(f) => [...document.querySelectorAll(f + ' [name]')].map((e) => e.name).filter((n, i, a) => a.indexOf(n) === i)", FORM)
    assert names == ["name", "section", "category", "qkind", "n", "location", "description", "manufacturer", "mpn", "package",
                     "mount", "notes", "datasheet_url", "shop_url", "then"], names
    assert pg.locator(f"{FORM} input[name=qkind][value=exact]").is_checked()
    assert pg.locator(f"{FORM} input[name=n]").input_value() == "4"
    labels = pg.locator(f"{FORM} .fld > span").all_inner_texts()
    assert "Uwagi" in labels and "Dział" in labels and "Obudowa" in labels and "Montaż" in labels
    moduly_sec = pg.evaluate("() => String(hub.state.snap.categories.find((c) => c.name === 'Moduły').sec)")
    assert pg.locator(f"{FORM} [data-pf-section] input:checked").get_attribute("value") == moduly_sec
    hit = 44 if pg.viewport_size["width"] < 500 else 32
    heights = pg.evaluate(
        "(f) => [...document.querySelectorAll(f + ' input.inp, ' + f + ' select.inp')].filter((e) => e.checkVisibility()).map((e) => Math.round(e.getBoundingClientRect().height))",
        FORM,
    )
    assert heights and all(abs(h - hit) <= 1 for h in heights), heights


def test_stage5_prop_bucket_word_is_drawn_as_about(ldesk, props):
    _open(ldesk, props["bucket"])
    assert ldesk.locator(f"{FORM} input[name=qkind][value=approx]").is_checked()
    assert ldesk.locator(f"{FORM} input[name=n]").input_value() == "100"


# --- what PATCH sends --------------------------------------------------------------------------------


def test_stage5_prop_old_fields_send_the_same_bytes(pg, prop):
    sent = _open(pg, prop)
    pg.fill(f"{FORM} [name=name]", "Nowa nazwa")
    pg.fill(f"{FORM} [name=notes]", "nowa uwaga")
    pg.fill(f"{FORM} [name=mpn]", "MPN2")
    pg.fill(f"{FORM} [name=n]", "6")
    _save(pg)
    # the old order (name, …, mpn, …, note), then the amount — with the kind it now carries
    assert _raw(pg, sent) == ['{"name":"Nowa nazwa","mpn":"MPN2","note":"nowa uwaga","amount":6,"instock_unknown":false,"bucket":""}']


def test_stage5_prop_new_fields_go_in_fields_only_when_one_changed(pg, prop):
    sent = _open(pg, prop)
    pg.fill(f"{FORM} [name=package]", "TO-92")
    pg.select_option(f"{FORM} [name=mount]", "THT")
    pg.fill(f"{FORM} [name=datasheet_url]", "https://example.com/ds.pdf")
    _save(pg)
    assert _patches(pg, sent) == [{"fields": {"manufacturer": "Producent", "package": "TO-92", "mount": "THT",
                                              "datasheet_url": "https://example.com/ds.pdf", "shop_url": ""}}]


def test_stage5_prop_manufacturer_goes_both_ways(ldesk, prop):
    sent = _open(ldesk, prop)
    ldesk.fill(f"{FORM} [name=manufacturer]", "Inny")
    _save(ldesk)
    assert _patches(ldesk, sent) == [{"manufacturer": "Inny", "fields": {"manufacturer": "Inny", "package": "", "mount": "",
                                                                         "datasheet_url": "", "shop_url": ""}}]


def test_stage5_prop_kind_of_amount(pg, prop):
    sent = _open(pg, prop)
    _tap(pg, pg.locator(f"{FORM} label.segopt:has(input[value=approx])"))
    pg.fill(f"{FORM} [name=n]", "30")
    _save(pg)
    assert _patches(pg, sent) == [{"amount": 30, "instock_unknown": True, "bucket": ""}]


def test_stage5_prop_there_are_some(ldesk, prop):
    sent = _open(ldesk, prop)
    ldesk.locator(f"{FORM} label.segopt:has(input[value=some])").click()
    assert not ldesk.locator(f"{FORM} input[name=n]").is_visible()
    _save(ldesk)
    assert _patches(ldesk, sent) == [{"amount": 0, "instock_unknown": True, "bucket": ""}]


def test_stage5_prop_nothing_changed_sends_nothing_and_save_and_approve_still_approves(ldesk, prop):
    sent = _open(ldesk, prop)
    _save(ldesk, approve=True)
    for _ in range(50):
        if any(k == "APPROVE" for k, _ in sent):
            break
        ldesk.wait_for_timeout(100)
    assert [k for k, _ in sent] == ["APPROVE"]


def test_stage5_prop_save_and_approve_patches_first(ldesk, prop):
    sent = _open(ldesk, prop)
    ldesk.fill(f"{FORM} [name=name]", "Przed zatwierdzeniem")
    _save(ldesk, approve=True)
    for _ in range(50):
        if any(k == "APPROVE" for k, _ in sent):
            break
        ldesk.wait_for_timeout(100)
    assert [k for k, _ in sent] == ["PATCH", "APPROVE"]


# --- the draft over round trips ------------------------------------------------------------------------


def _type_draft(page):
    page.fill(f"{FORM} [name=name]", "Szkic nazwa")
    page.fill(f"{FORM} [name=package]", "SOT-23")
    _tap(page, page.locator(f"{FORM} label.segopt:has(input[value=approx])"))
    page.fill(f"{FORM} [name=n]", "25")


def _draft_kept(page):
    page.wait_for_function("hub.state.sheet?.kind === 'prop-edit'")
    page.wait_for_selector(FORM)
    assert page.locator(f"{FORM} [name=name]").input_value() == "Szkic nazwa"
    assert page.locator(f"{FORM} [name=package]").input_value() == "SOT-23"
    assert page.locator(f"{FORM} input[name=qkind][value=approx]").is_checked()
    assert page.locator(f"{FORM} [name=n]").input_value() == "25"


def test_stage5_prop_draft_survives_the_category_window(pg, prop):
    sent = _open(pg, prop)
    _type_draft(pg)
    _tap(pg, pg.locator(f"{FORM} [data-act=pf-cat-pick]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-cat'")
    tranz = pg.evaluate("() => hub.state.snap.categories.find((c) => c.name === 'Tranzystory').id")
    pg.fill("#ch-cat-q", "Tranzystory")
    pg.wait_for_timeout(80)
    _tap(pg, pg.locator(f"#sheet [data-act=ch-cat-pick][data-v='{tranz}']"))
    _draft_kept(pg)
    label = pg.evaluate("async () => { const m = await import('/hub2/choose-cat.js'); return m.catLabel(hub.state.snap.categories.find((c) => c.name === 'Tranzystory')); }")
    assert pg.locator(f"{FORM} input[name=category]").input_value() == label
    assert pg.locator(f"{FORM} [data-pf-cat][data-changed]").count() == 1
    _save(pg)
    body = _patches(pg, sent)[0]
    assert body["name"] == "Szkic nazwa" and body["category"] == label and body["amount"] == 25 and body["fields"]["package"] == "SOT-23"


def test_stage5_prop_draft_survives_the_place_window_and_the_place_counts_as_a_change(pg, prop, extra):
    sent = _open(pg, prop)
    _type_draft(pg)
    _tap(pg, pg.locator(f"{FORM} [data-act=prop-edit-box]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-place'")
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", extra["bare"])
    _tap(pg, pg.locator(f"#sheet #ch-place-list [data-act=ch-place-box][data-v='{extra['bare']}']").first)
    _draft_kept(pg)
    location = pg.locator(f"{FORM} input[name=location]").input_value()
    assert location == code
    pg.keyboard.press("Escape")
    pg.wait_for_selector("#sheet .discard")
    pg.locator("#sheet .discard [data-act=sheet-keep]").click()
    _save(pg)
    assert _patches(pg, sent)[0]["location"] == location


def test_stage5_prop_draft_survives_the_tester(ldesk, prop):
    _open(ldesk, prop)
    _type_draft(ldesk)
    ldesk.locator(f"#sheet [data-act=prop-measure]").click()
    ldesk.wait_for_function("hub.state.sheet?.kind === 'thing-measure'")
    ldesk.locator("#sheet [data-act=meas-back]").click()
    _draft_kept(ldesk)


def test_stage5_prop_draft_survives_another_shot(ldesk, props):
    _open(ldesk, props["shots"])
    _type_draft(ldesk)
    second = ldesk.locator("#sheet .tshot:not(.on) [data-act=thing-shot-view]").first
    second.click()
    ldesk.wait_for_function("hub.state.sheet?.shot != null")
    _draft_kept(ldesk)


def test_stage5_prop_bare_category_name_is_saved_as_its_label_as_before(ldesk, props):
    # (before stage 5 the field already held the label of a known category, so a bare name
    # went back as "Department → Name" with the first save — kept as it was)
    sent = _open(ldesk, props["bare_cat"])
    ldesk.fill(f"{FORM} [name=name]", "Inna")
    _save(ldesk)
    assert _patches(ldesk, sent) == [{"name": "Inna", "category": "Części → Moduły"}]
