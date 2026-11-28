"""Stage 4 of the hub2 rollout, step 5 (P4.5/P4.6, docs/okna-wyboru-hub2.md 3.5, 2d and 2e):
ONE inline place card on the "Do dodania" (Add) proposal cards, the order lines, Recovery's
current piece and the part card — `placeSummary` of `choose-place.js`, drawn with the same
`suggestRow` as the place window's "proposed" row, with two quiet buttons "Tu" and "Inne…".

The owner's rule this proves: choosing a place looks and works the same in "Odzysk" and in
"Do dodania", and a known place comes before the assistant's proposal.

Same style as `test_hub2_stage4_place`: static checks, then headless Chromium at 1440x900 and
390x844 (touch) against the throw-away server; every write is captured and compared with what
the old cards sent.
"""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import pytest

from bom_agent import recovery as rec
from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _jpeg, _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import _record, seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_cat import _body, _tap, _wait, _writes
from tests.test_hub2_stage4_photo import PRI, _bench
from tests.test_hub2_stage4_place import _kinds, _list_box, _location_texts, _window_ok

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"

NEW_KEYS = {
    "choose.place.here": ("Tu", "Here"),
    "choose.place.other": ("Inne…", "Other…"),
}

# --- static ----------------------------------------------------------------------------------------


def test_stage4_cards_old_card_code_is_gone():
    add, recovery, card = _read("add.js"), _read("recovery.js"), _read("card.js")
    for gone in (
        "function itemBoxLine", "'item-box-other'", "'prop-line-other'", "'place-to'", "'place-other'", "'add-place'",
        "'add-place-new'", "data-form=\"add-place-new\"", "pboxhint", "tap_again_add_box", "const places = new Map()",
    ):
        assert gone not in add, gone
    for gone in ("function chosenPlace", "function askCell", "'rec-cell'", "'rec-choice'", "'rec-other'", "rec.otherBox",
                 "rec.choice", "recalts", "pboxhint"):
        assert gone not in recovery, gone
    assert "data-act=\"sort-new-box\"" not in card and "card.sug_put" not in card
    # all three draw the shared card
    assert add.count("placeSummary(key") == 2 and "placeSummary(`rec:" in recovery
    assert "placeSummary(`part:" in card
    window = _read("choose-place.js")
    for export in ("export function placeSummary", "export async function inlinePick", "export function placeFirst",
                   "export function destinationSuggest"):
        assert export in window, export
    assert "inlinePick: 'ch-inline-pick', inlineOther: 'ch-inline-other'" in window
    # the card has no primary button of its own: the window's only one is the documented `doneButton`
    assert window.count("btn pri") == 1
    # sort mode picks a box at once (`cells: false`), box into box keeps "Whole box"
    boxes = _read("boxes.js")
    sort = boxes[boxes.index("'sort-pick': () => {"):][:400]
    assert "cells: false" in sort and "wholeBox" not in sort
    assert "live.opts.cells !== false" in window


def test_stage4_cards_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en
    for name in ("choose-place.js", "add.js", "recovery.js", "card.js", "boxes.js"):
        keys = set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        assert {k for k in keys if k not in pl or k not in en} == set(), name
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name


def test_stage4_cards_only_the_wizard_creates_boxes():
    """After step 5 nothing in hub2 makes a box except the creator: no `POST /api/warsztat/boxes`
    (a box by name only), `POST /api/hub/boxes/layout` only in boxwizard.js, and no `new_name`
    sent to the server (Recovery's "new box NAME" opens the creator)."""
    for path in sorted(HUB2.glob("*.js")):
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", path.read_text(encoding="utf-8"))
        assert not re.search(r"send\(\s*'POST'\s*,\s*['`]/api/warsztat/boxes['`]", code), path.name
        assert "/api/warsztat/boxes'" not in code.replace("/api/warsztat/boxes/", ""), path.name
        assert not re.search(r"\bnew_name\s*:", code), path.name
        if path.name != "boxwizard.js":
            assert "/api/hub/boxes/layout" not in code, path.name
    assert "send('POST', '/api/hub/boxes/layout'" in (HUB2 / "boxwizard.js").read_text(encoding="utf-8")


# --- data ------------------------------------------------------------------------------------------


def _run(coro):
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


@pytest.fixture(scope="module")
def made(server, seeded, extra):  # noqa: F811
    """Counters for fresh data (a test that approves or puts away uses its own) and a box
    "Karta K" (three compartments) where known parts lie."""
    shelf = _call(
        server, "POST", "/api/hub/boxes/layout",
        {"rows": 1, "cols": 3, "cells": [{"r": 0, "c": i, "h": 1, "w": 1} for i in range(3)], "parent": None, "name": "Karta K"},
    )
    cells = sorted(int(v) for v in shelf["compartments"].values())
    return {"n": 0, "slot": 10, "shelf": shelf["box"], "cells": cells}


def _grid(server, name, cols=2):
    out = _call(
        server, "POST", "/api/hub/boxes/layout",
        {"rows": 1, "cols": cols, "cells": [{"r": 0, "c": i, "h": 1, "w": 1} for i in range(cols)], "parent": None, "name": name},
    )
    return out["box"], sorted(int(v) for v in out["compartments"].values())


def _box_name(server, box_id):
    return next(b["name"] for b in _call(server, "GET", "/api/warsztat/snapshot")["boxes"] if b["id"] == box_id)


def _item(server, name, hint):
    """A queue photo with one proposal of the assistant (`box_hint` = hint); returns the item id."""
    root = Path(server["hub_db"]).parent

    async def make():
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        item = await queue.add_photo(_jpeg())
        if hint:
            await queue.set_box_hint(item.id, hint)
        await ProposalStore(db).create(
            item.id, [({"name": name, "amount": 1, "category": "Czujniki", "box_hint": hint}, {})]
        )
        return item.id

    return _run(make())


def _part(server, name, *, loose=0, at=None, plan=None, plan_new=""):
    """A part (loose pieces and/or pieces in box `at`) with the assistant's plan."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = (await store.list_categories())[0].id
        part = await store.create_part(name, category)
        if loose:
            await store.add_stock(part.id, amount=loose, accuracy=Accuracy.EXACT, location_id=None)
        if at is not None:
            await store.add_stock(part.id, amount=1, accuracy=Accuracy.EXACT, location_id=at)
        if plan is not None or plan_new:
            await store.set_placements([(part.id, plan, "plan testowy", plan_new)], actor="assistant")
        return part.id

    return _run(make())


def _piece(server, made, name, *, plan=None, plan_new="", also_at=None):
    """A recovered piece in its own temporary slot; returns the part id."""
    made["slot"] += 1
    slot = f"P1-{made['slot']:02d}"

    async def make():
        store = SqliteStore(server["hub_db"])
        category = (await store.list_categories())[0].id
        temp = await rec.ensure_slot(store, slot)
        part = await store.create_part(name, category)
        await store.add_stock(part.id, amount=2, accuracy=Accuracy.EXACT, location_id=temp.id)
        if also_at is not None:
            await store.add_stock(part.id, amount=1, accuracy=Accuracy.EXACT, location_id=also_at)
        if plan is not None or plan_new:
            await store.set_placements([(part.id, plan, "plan testowy", plan_new)], actor="assistant")
        return part.id

    return _run(make())


def _tag(page, made, word):
    made["n"] += 1
    return f"{word} {page.viewport_size['width']} {made['n']}"


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


# --- helpers ---------------------------------------------------------------------------------------

SKELETON = """(el) => {
  const walk = (n) => {
    const cls = typeof n.className === 'string' ? n.className.trim().split(/\\s+/).filter(Boolean).sort().join('.') : '';
    const act = n.dataset?.act ? `[${n.dataset.act}]` : '';
    const kind = n.dataset?.kind ? `{${n.dataset.kind}}` : '';
    return `<${n.tagName.toLowerCase()}${cls ? '.' + cls : ''}${act}${kind}>${[...n.children].map(walk).join('')}</>`;
  };
  return walk(el);
}"""

PAGE_W = "() => document.documentElement.scrollWidth"

ACTS = """(el) => [...el.querySelectorAll('.chplace-acts > [data-act^="ch-inline"]')].map((b) => [b.dataset.act, b.className, b.textContent.trim()])"""


def _add_card(page, iid):
    sel = f"#view .chplace-card[data-key='item:{iid}']"
    page.wait_for_selector(sel)
    return page.locator(sel)


def _open_add(page, iid):
    seen = _bench(page, module=False)
    _go(page, "#/add")
    card = _add_card(page, iid)
    card.scroll_into_view_if_needed()
    return seen, card


def _lot(page, part_id):
    return page.evaluate(
        "async (id) => (await (await fetch('/api/recovery/slots')).json()).slots.find((s) => s.part_id === id)?.lot_id", part_id
    )


def _open_rec(page, part_id):
    """Recovery with this piece as the current one: (requests, its place card, lot id)."""
    seen = _bench(page, module=False)
    _go(page, "#/recovery")
    page.wait_for_selector("#view article.current")
    lot = _lot(page, part_id)
    assert lot
    page.evaluate("async (v) => { await hub.actions['rec-pick'](String(v)); hub.render(); }", lot)
    sel = f"#view article.current .chplace-card[data-key='rec:{lot}']"
    page.wait_for_selector(sel)
    # the card's entrance animation (a transform) holds the phone's fixed action bar inside the card meanwhile
    page.wait_for_function("!document.querySelector('#view article.current').getAnimations({subtree: true}).length")
    return seen, page.locator(sel), lot


def _ctap(page, locator):
    """A tap on a control of a card. On the headless phone the Recovery card's fixed action
    bar is laid out over the card (also before step 5: its bottom is below innerHeight), so a
    covered control is pressed directly instead of by a touch at its coordinates."""
    locator.evaluate("(el) => el.scrollIntoView({block: 'center'})")
    covered = locator.evaluate(
        "(el) => { const b = el.getBoundingClientRect(); const at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !(at === el || el.contains(at)); }"
    )
    if covered:
        locator.evaluate("(el) => el.click()")
    else:
        _tap(page, locator)


def _row_kind(card):
    # P5.7: a card whose assistant box is full or missing shows up to two rows; the first is meant here
    return card.locator(".chplace-sug").first.get_attribute("data-kind")


def _pri_count(page, scope):
    return page.evaluate(
        "(s) => [...document.querySelectorAll(s)].map((c) => [...c.querySelectorAll('.btn.pri')].filter((e) => e.checkVisibility()).length)",
        scope,
    )


# --- 1. the same card on both screens -------------------------------------------------------------


def test_stage4_cards_add_and_recovery_draw_the_same_card(pg, server, made):
    """An item whose assistant names box E and a recovered piece planned for box E: the server
    picks the same first free compartment for both, and both cards are the same markup."""
    box, cells = _grid(server, _tag(pg, made, "Pudlo E"))
    name = _tag(pg, made, "Rownowazny")
    iid = _item(server, f"{name} A", _box_name(server, box))  # the assistant names the box
    piece = _piece(server, made, f"{name} R", plan=box)
    _seen, add_card = _open_add(pg, iid)
    assert _row_kind(add_card) == "assistant"
    add_html = add_card.locator(".chplace-sug").evaluate(SKELETON)
    add_acts = add_card.evaluate(ACTS)
    add_cell = add_card.locator(".bmini .on").get_attribute("data-cell")
    texts = [add_card.locator(".chplace-sug").text_content()]
    _seen, rec_card, _lot_id = _open_rec(pg, piece)
    texts.append(rec_card.locator(".chplace-sug").text_content())
    assert _row_kind(rec_card) == "assistant"
    rec_html = rec_card.locator(".chplace-sug").evaluate(SKELETON)
    rec_acts = rec_card.evaluate(ACTS)
    assert add_html == rec_html
    assert ".bmini" in add_html and "[ch-inline-pick]" in add_html  # the small box, its compartments pick
    assert add_acts == rec_acts == [["ch-inline-pick", "btn", "Tu"], ["ch-inline-other", "btn", "Inne…"]]
    # the first free compartment marked on both
    assert add_cell == rec_card.locator(".bmini .on").get_attribute("data-cell") == str(cells[0])
    # the badge and the compartment named the same way
    for text in texts:
        assert "Propozycja asystenta" in text and "przegródka 01" in text
    assert pg.evaluate(PAGE_W) <= pg.viewport_size["width"]


def test_stage4_cards_known_place_before_the_assistant_on_both(pg, server, made, extra):
    known_name = _tag(pg, made, "Znany")
    # a part with that name lies in compartment 01 of "Karta K": the Add card knows it
    _part(server, known_name, at=made["cells"][0])
    iid = _item(server, known_name, "Siatka L")
    piece = _piece(server, made, _tag(pg, made, "Znany R"), plan=extra["grid"], also_at=made["cells"][1])
    _seen, add_card = _open_add(pg, iid)
    assert _row_kind(add_card) == "known"
    assert "Tu już leży" in add_card.text_content() and "Karta K · przegródka 01" in add_card.text_content()
    # "Other…" opens the window with the same proposals: known first, then the assistant's
    _ctap(pg, add_card.locator(".chplace-acts [data-act=ch-inline-other]"))
    _window_ok(pg)
    assert _kinds(pg) == ["known", "assistant"]
    # the window's first proposed row is the card's row (only the action names differ)
    acts = re.compile(r"\[ch-(inline-pick|place-sug|place-cell)\]")
    first = acts.sub("[pick]", pg.locator("#sheet #ch-place-sugs .chplace-sug").first.evaluate(SKELETON))
    assert first == acts.sub("[pick]", add_card.locator(".chplace-sug").evaluate(SKELETON))
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    _seen, rec_card, _lot_id = _open_rec(pg, piece)
    assert _row_kind(rec_card) == "known"
    assert "Tu już leży" in rec_card.text_content()
    _ctap(pg, rec_card.locator(".chplace-acts [data-act=ch-inline-other]"))
    _window_ok(pg)
    kinds = _kinds(pg)
    assert kinds[:2] == ["known", "assistant"]  # Recovery's other proposals are rows of the window now
    pg.keyboard.press("Escape")


# --- 2. a compartment tap = a pick ("wybrane") with a local Undo -------------------------------------


def test_stage4_cards_compartment_tap_picks_with_undo_on_both(pg, server, made):
    box, cells = _grid(server, _tag(pg, made, "Pudlo U"), cols=3)
    box_name = _box_name(server, box)
    iid = _item(server, _tag(pg, made, "Wybor A"), box_name)
    piece = _piece(server, made, _tag(pg, made, "Wybor R"), plan=box)
    # Add: the hint is saved on the item (the same request as before), Undo writes the earlier one back
    seen, card = _open_add(pg, iid)
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", cells[2])
    _ctap(pg, card.locator(f".bmini [data-cell='{cells[2]}']"))
    for _ in range(40):
        if _location_texts(seen, iid):
            break
        pg.wait_for_timeout(100)
    assert _location_texts(seen, iid) == [code]
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")
    card = _add_card(pg, iid)
    assert "wybrane" in card.locator(".chplace-sug .src").first.inner_text().lower()
    assert card.locator(".chplace-acts [data-act=ch-inline-pick]").count() == 0  # nothing to pick again
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-local]")
    assert pg.locator("#toast").inner_text().startswith(f"Po zatwierdzeniu trafi do {code}")
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    for _ in range(40):
        if len(_location_texts(seen, iid)) >= 2:
            break
        pg.wait_for_timeout(100)
    assert _location_texts(seen, iid) == [code, ""]  # the earlier hint (none) written back
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'assistant'")
    # Recovery: the choice is remembered on the page, nothing is written until "Put away"
    seen, card, _lot_id = _open_rec(pg, piece)
    _ctap(pg, card.locator(f".bmini [data-cell='{cells[2]}']"))
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'chosen'")
    card = pg.locator("#view article.current .chplace-card")
    assert "wybrane" in card.locator(".chplace-sug .src").first.inner_text().lower()
    assert pg.locator("#view article.current [data-act=rec-place]").inner_text().strip() == f"Włóż do {code}"
    assert [w for w in seen if w[0] == "POST" and "/api/recovery/" in w[1]] == []
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-local]")
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'assistant'")
    first = pg.evaluate("(id) => hub.state.boxById.get(id).code", cells[0])
    assert pg.locator("#view article.current [data-act=rec-place]").inner_text().strip() == f"Włóż do {first}"


def test_stage4_cards_double_tap_on_here_sends_one_request(ldesk, server, made):
    box, cells = _grid(server, _tag(ldesk, made, "Pudlo D"))
    box_name = _box_name(server, box)
    iid = _item(server, _tag(ldesk, made, "Podwojny"), box_name)
    seen, card = _open_add(ldesk, iid)
    card.locator(".chplace-acts [data-act=ch-inline-pick]").evaluate("(el) => { el.click(); el.click(); }")
    ldesk.wait_for_timeout(1200)
    code = ldesk.evaluate("(id) => hub.state.boxById.get(id).code", cells[0])
    assert _location_texts(seen, iid) == [code]


# --- 3. the cards' primary buttons: the same requests as before ----------------------------------


def test_stage4_cards_add_approve_and_put_sends_what_it_sent(ldesk, server, made):
    box, cells = _grid(server, _tag(ldesk, made, "Pudlo A"))
    box_name = _box_name(server, box)
    iid = _item(server, _tag(ldesk, made, "Zatwierdz"), box_name)
    _go(ldesk, "#/add")
    ldesk.reload()  # the new box in the snapshot
    ldesk.wait_for_function("window.hub && hub.state.snap")
    card = _add_card(ldesk, iid)
    pid = ldesk.evaluate("async (id) => (await import('/hub2/add.js')).add.proposals.find((p) => p.item_id === id).id", iid)
    code = ldesk.evaluate("(id) => hub.state.boxById.get(id).code", cells[0])
    sent = _record(ldesk)
    article = ldesk.locator(f"#view article.prop[data-v='{pid}']")
    assert _pri_count(ldesk, f"#view article.prop[data-v='{pid}']") == [1]
    primary = article.locator(".propacts .btn.pri")
    # P5.8: the place is a compartment, so the primary is "Zatwierdź i włóż" (was "…, włóż i drukuj", P1.2)
    assert primary.get_attribute("data-act") == "prop-put"
    assert card.locator(".btn.pri").count() == 0
    primary.click()
    for _ in range(40):
        if any(p.endswith("/approve") for _m, p, _b in sent):
            break
        ldesk.wait_for_timeout(100)
    writes = [(m, p) for m, p, _b in sent]
    assert writes[:2] == [("POST", f"/api/intake/{iid}/location"), ("POST", f"/api/proposals/{pid}/approve")]
    assert re.search(r'name="text"\r\n\r\n' + re.escape(code), sent[0][2] or "")


def test_stage4_cards_recovery_put_away_and_its_undo(pg, server, made):
    box, cells = _grid(server, _tag(pg, made, "Pudlo O"))
    piece = _piece(server, made, _tag(pg, made, "Odloz"), plan=box)
    seen, card, lot = _open_rec(pg, piece)
    assert _pri_count(pg, "#view article.current") == [1]
    assert card.locator(".btn.pri").count() == 0
    _ctap(pg, pg.locator("#view article.current [data-act=rec-place]"))
    posts = _wait(pg, seen, "POST", rf"/api/recovery/lots/{lot}/place")
    # the compartment the server proposed: straight there, as before
    assert len(posts) == 1 and _body(posts[0]) == {"box_id": cells[0]}
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    batch = pg.locator("#toast [data-act=undo-batch]").get_attribute("data-v")
    _tap(pg, pg.locator("#toast [data-act=undo-batch]"))
    undo = _wait(pg, seen, "POST", r"/api/history/[^/]+/undo")
    assert len(undo) == 1 and undo[0][1] == f"/api/history/{batch}/undo"


def test_stage4_cards_recovery_put_many_and_its_undo(ldesk, server, made, extra):
    pieces = [_piece(server, made, _tag(ldesk, made, "Wiele")) for _ in range(2)]
    seen, _card, _lot_id = _open_rec(ldesk, pieces[0])
    lots = [_lot(ldesk, p) for p in pieces]
    ldesk.evaluate("(ids) => { for (const id of ids) hub.actions['rec-sel'](String(id)); hub.render(); }", lots)
    ldesk.wait_for_selector("#view [data-act=rec-many-box]")
    ldesk.locator("#view [data-act=rec-many-box]").click()
    _window_ok(ldesk)
    _list_box(ldesk, extra["bare"]).click()
    posts = _wait(ldesk, seen, "POST", r"/api/recovery/place-many")
    assert len(posts) == 1 and _body(posts[0]) == {"lots": lots, "box_id": extra["bare"]}
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    batch = ldesk.locator("#toast [data-act=undo-batch]").get_attribute("data-v")
    ldesk.locator("#toast [data-act=undo-batch]").click()
    undo = _wait(ldesk, seen, "POST", r"/api/history/[^/]+/undo")
    assert len(undo) == 1 and undo[0][1] == f"/api/history/{batch}/undo"


def test_stage4_cards_order_line_hint_is_a_patch_with_undo(ldesk, seeded, server):
    seen = _bench(ldesk, module=False)
    _go(ldesk, f"#/add/orders/{seeded['order_one']}")
    pid = ldesk.evaluate("async (id) => (await import('/hub2/add.js')).add.proposals.find((p) => p.item_id === id).id", seeded["order_one"])
    sel = f"#view .chplace-card[data-key='line:{pid}']"
    ldesk.wait_for_selector(sel)
    card = ldesk.locator(sel)
    # "Karton S3" (the assistant's box) has no free compartment left: P5.7 keeps it out of the rows and
    # proposes alternatives; the related box's row is picked and sends the same PATCH as "Here" did
    alts = next(p for p in _call(server, "GET", "/api/proposals")["proposals"] if p["id"] == pid)["place_alternatives"]
    assert card.locator(".chplace-blocked").count() == 1 and _row_kind(card) == "new"
    code = alts["alternatives"][1]["code"]
    card.locator(".chplace-sug[data-kind=similar] .pick").click()
    patches = _wait(ldesk, seen, "PATCH", rf"/api/proposals/{pid}")
    assert len(patches) == 1 and _body(patches[0]) == {"location": code}
    ldesk.wait_for_function(f"document.querySelector(\"{sel} .chplace-sug\")?.dataset.kind === 'chosen'")
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-local]")
    ldesk.locator("#toast [data-act=undo-local]").click()
    patches = _wait(ldesk, seen, "PATCH", rf"/api/proposals/{pid}", n=2)
    assert len(patches) == 2 and _body(patches[1]) == {"location": ""}


# --- 4. a proposed new box only through the creator ------------------------------------------------


def _wizard_1x1(page, name):
    page.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    page.wait_for_selector("#sheet form[data-form=wiz-size]")
    assert page.locator("#wiz-name").input_value() == name
    page.fill("[data-form=wiz-size] [name=rows]", "1")
    page.fill("[data-form=wiz-size] [name=cols]", "1")
    _tap(page, page.locator("#sheet form[data-form=wiz-size] [type=submit]"))
    page.wait_for_selector("#sheet [data-act=wiz-save]")
    _tap(page, page.locator("#sheet [data-act=wiz-save]"))


def test_stage4_cards_new_box_proposal_opens_the_creator_on_both(pg, server, made):
    name = _tag(pg, made, "Nowe pudlo")
    iid = _item(server, _tag(pg, made, "Nowe A"), name)
    seen, card = _open_add(pg, iid)
    assert _row_kind(card) == "new" and name in card.text_content()
    _ctap(pg, card.locator(".chplace-sug[data-kind=new] .pick"))
    _wizard_1x1(pg, name)
    made_box = _wait(pg, seen, "POST", r"/api/hub/boxes/layout")
    assert len(made_box) == 1 and _body(made_box[0])["name"] == name
    for _ in range(40):
        if _location_texts(seen, iid):
            break
        pg.wait_for_timeout(100)
    new_id = pg.evaluate("(n) => hub.state.snap.boxes.find((b) => b.name === n)?.id", name)
    code = pg.evaluate("(id) => hub.state.boxById.get(id).code", new_id)
    assert _location_texts(seen, iid) == [code]
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")
    assert code in _add_card(pg, iid).text_content()
    assert _writes(seen, "POST", r"/api/warsztat/boxes") == []  # no box by name only
    # Recovery: the assistant's plan "a new box NAME" — the creator, then the card shows it chosen
    rname = _tag(pg, made, "Nowe odzysk")
    piece = _piece(server, made, _tag(pg, made, "Nowe R"), plan_new=rname)
    seen, card, lot = _open_rec(pg, piece)
    assert _row_kind(card) == "new" and rname in card.text_content()
    _ctap(pg, card.locator(".chplace-sug[data-kind=new] .pick"))
    _wizard_1x1(pg, rname)
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'chosen'")
    rid = pg.evaluate("(n) => hub.state.snap.boxes.find((b) => b.name === n)?.id", rname)
    rcode = pg.evaluate("(id) => hub.state.boxById.get(id).code", rid)
    assert pg.locator("#view article.current [data-act=rec-place]").inner_text().strip() == f"Włóż do {rcode}"
    assert [w for w in seen if w[0] == "POST" and "/api/recovery/" in w[1]] == []
    _ctap(pg, pg.locator("#view article.current [data-act=rec-place]"))
    posts = _wait(pg, seen, "POST", rf"/api/recovery/lots/{lot}/place")
    assert len(posts) == 1 and _body(posts[0]) == {"box_id": rid}  # never `new_name`
    assert _writes(seen, "POST", r"/api/warsztat/boxes") == []


# --- 5. the recovered piece in Add, the part card, sort mode -----------------------------------------


def test_stage4_cards_add_place_sheet_is_gone_and_place_open_uses_the_window(ldesk, server, made, extra):
    piece = _piece(server, made, _tag(ldesk, made, "Z dodaj"), plan=extra["grid"])
    seen = _bench(ldesk, module=False)
    _go(ldesk, "#/add")
    acts = ldesk.evaluate("Object.keys(hub.actions)")
    assert "place-to" not in acts and "place-other" not in acts and "place-open" in acts
    lot = _lot(ldesk, piece)
    ldesk.evaluate("async (v) => { await hub.actions['place-open'](String(v)); hub.render(); }", lot)
    _window_ok(ldesk)
    assert _kinds(ldesk)[0] == "assistant"  # the server's destinations are the proposed rows
    ldesk.locator("#sheet #ch-place-sugs .chplace-sug[data-kind=assistant] .pick").click()
    posts = _wait(ldesk, seen, "POST", rf"/api/recovery/lots/{lot}/place")
    cell = ldesk.evaluate("(id) => hub.state.snap.boxes.filter((b) => b.parent === id).sort((a, b) => a.code.localeCompare(b.code)).map((b) => b.id)", extra["grid"])
    assert len(posts) == 1 and _body(posts[0])["box_id"] in cell
    ldesk.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    # the old sheet draws nothing
    ldesk.evaluate("() => { hub.state.sheet = {kind: 'add-place', lot: 1}; hub.render(); }")
    ldesk.wait_for_timeout(200)
    assert ldesk.locator("#sheet .lblbig").count() == 0 and ldesk.locator("#sheet form[data-form=add-place-new]").count() == 0


def test_stage4_cards_part_card_suggestion_is_the_same_row(pg, server, made, extra):
    part = _part(server, _tag(pg, made, "Karta luz"), loose=3, plan=extra["grid"])
    seen = _bench(pg, module=False)
    _go(pg, f"#/part/{part}")
    sel = f"#view .chplace-card[data-key='part:{part}']"
    pg.wait_for_selector(sel)
    card = pg.locator(sel)
    assert _row_kind(card) == "assistant" and card.locator(".chplace-sug .bmini").count() == 1
    assert card.evaluate(ACTS) == [["ch-inline-pick", "btn", "Tu"], ["ch-inline-other", "btn", "Inne…"]]
    # "Here" on a box with compartments: the window with its grid unfolded (no write yet)
    _ctap(pg, card.locator(".chplace-acts [data-act=ch-inline-pick]"))
    _window_ok(pg)
    pg.wait_for_selector("#sheet #ch-place-grid")
    assert pg.evaluate("hub.state.sheet.sel") == extra["grid"]
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert _writes(seen, "POST", rf"/api/warsztat/parts/{part}/box") == []
    # a compartment of the small box: put in at once, "Undo" from the history
    cells = pg.evaluate("(id) => hub.state.snap.boxes.filter((b) => b.parent === id).sort((a, b) => a.code.localeCompare(b.code)).map((b) => b.id)", extra["grid"])
    _ctap(pg, card.locator(f".bmini [data-cell='{cells[1]}']"))
    posts = _wait(pg, seen, "POST", rf"/api/warsztat/parts/{part}/box")
    assert len(posts) == 1 and _body(posts[0]) == {"box": cells[1]}
    pg.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")


def test_stage4_cards_sort_mode_one_tap_picks_a_box_with_compartments(pg, extra):
    _go(pg, "#/sort")
    pg.evaluate("() => { hub.state.sortBox = null; hub.render(); }")
    pg.wait_for_selector("#view [data-act=sort-pick]")
    _tap(pg, pg.locator("#view [data-act=sort-pick]").first)
    _window_ok(pg)
    _tap(pg, _list_box(pg, extra["grid"]))
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert pg.evaluate("hub.state.sortBox") == extra["grid"]
    # box into box keeps the unfolding and "Whole box"
    pg.evaluate("() => { hub.state.sortBox = null; hub.render(); }")


# --- 6. one primary per card, phone width ---------------------------------------------------------


def test_stage4_cards_one_primary_per_card_and_no_hscroll(pg, server, made, seeded):
    _go(pg, "#/add")
    pg.wait_for_selector("#view .chplace-card")
    counts = _pri_count(pg, "#view article.prop")
    assert counts and all(n <= 1 for n in counts)
    assert pg.locator("#view .chplace-card .btn.pri").count() == 0
    assert pg.evaluate(PAGE_W) <= pg.viewport_size["width"]
    _go(pg, "#/recovery")
    pg.wait_for_selector("#view article.current .chplace-card")
    assert _pri_count(pg, "#view article.current") == [1]
    assert pg.locator("#view .chplace-card .btn.pri").count() == 0
    assert pg.evaluate(PAGE_W) <= pg.viewport_size["width"]
    assert pg.evaluate(PRI) == 0  # no sheet open


def test_stage4_cards_box_into_box_keeps_whole_box(ldesk, server, extra):
    bag = _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": "Torba karty"})["created"]
    _go(ldesk, f"#/box/{bag}")
    ldesk.evaluate("async (v) => { await hub.actions['box-parent'](v); hub.render(); }", str(bag))
    _window_ok(ldesk)
    _list_box(ldesk, extra["grid"]).click()
    ldesk.wait_for_selector("#sheet #ch-place-grid [data-act=ch-place-whole]")
    assert urlparse(ldesk.url).fragment == f"/box/{bag}"
    ldesk.keyboard.press("Escape")
