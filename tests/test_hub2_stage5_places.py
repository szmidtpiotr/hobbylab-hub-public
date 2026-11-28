"""Stage 5 of the hub2 rollout, P5.7 and P5.6 (docs/okna-wyboru-hub2.md section 8, ADR-047):

P5.7 — honest alternatives. When the assistant's box is full (or missing, or of another
department) the place card keeps that box in sight with the reason, never offers it, and
proposes up to two rows: a new box (the continuation of the full one, or the assistant's own
name when no such box exists) and one related existing box. The assistant's badge is only on
what the assistant said. The one-tap primary never uses the full box nor a new box by itself.

P5.6 — "Inne miejsce" in the card's "⋯ More: place" menu (Add) and as a quiet button
(Recovery): the places rejected on this page go to the server's read-only walk, `next` becomes
the proposal, a compartment through the card's own hint write, a new box only as a row.

Real server from the fixtures, Chromium at 1440x900 and 390x844 (touch).
"""

import re
from pathlib import Path

import pytest
from tests.route_util import fetch_route

from bom_agent import recovery as rec
from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import _record, seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_cards import (  # noqa: F401
    PAGE_W,
    _add_card,
    _ctap,
    _item,
    _lot,
    _open_add,
    _open_rec,
    _pri_count,
    _run,
    _wizard_1x1,
    made,
)
from tests.test_hub2_stage4_cat import _body, _tap, _wait, _writes
from tests.test_hub2_stage4_photo import _bench
from tests.test_hub2_stage4_place import _kinds, _location_texts, _window_ok

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"

NEW_KEYS = {
    "choose.place.similar": ("Podobne pudełko · {why}", "Similar box · {why}"),
    "choose.place.other_place": ("Inne miejsce", "Another place"),
    "choose.place.no_more": ("Nie ma innych propozycji", "No other proposals"),
    "choose.place.other_shown": ("Inne miejsce: {where}", "Another place: {where}"),
    "rec.pick_first": ("{why} — wybierz miejsce", "{why} — choose a place"),
}

# --- static ------------------------------------------------------------------------------------


def test_stage5_places_new_text_in_both_languages_and_the_old_toast_is_gone():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en, key
    # "a new box for {moved}" is not said any more (ADR-047: nothing is moved): the key is gone from hub2
    assert "add.places.moved" not in pl and "add.places.moved" not in en
    assert "{with_alternatives}" in pl["add.places.no_room"] and "{with_alternatives}" in en["add.places.no_room"]
    add = _read("add.js")
    assert "add.places.moved" not in add and "out.moved" not in add
    for name in ("choose-place.js", "add.js", "recovery.js"):
        keys = set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        assert {k for k in keys if k not in pl or k not in en} == set(), name


def test_stage5_places_the_walk_uses_the_two_endpoints_and_the_wizard_stays_the_only_box_maker():
    window, add, recovery = _read("choose-place.js"), _read("add.js"), _read("recovery.js")
    assert "/api/proposals/${p.id}/place-alternatives" in add
    assert "/api/recovery/lots/${slot.lot_id}/place-alternatives" in recovery
    assert "export async function otherPlace" in window and "export function alternativeRow" in window
    # the assistant's badge only on `source: 'assistant'` of a new box (and on the rows the assistant itself named)
    assert "ai: r.source === 'assistant'" in window
    for path in sorted(HUB2.glob("*.js")):
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", path.read_text(encoding="utf-8"))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), path.name


# --- data --------------------------------------------------------------------------------------

LETTERS = "abcdefghijklmnopqrstuvwxyz"


def _word(n):
    """A 7-letter family word that is not a prefix of any other one (the server treats a longer
    form of a word as the same word)."""
    return "zq" + "".join(LETTERS[(n // 26**i) % 26] for i in range(5))


async def _cat_id(store):
    for c in await store.list_categories():
        if c.name == "Czujniki":
            return c.id
    return (await store.create_category("Czujniki")).id


def _family(server, made, *, a_cells=2, a_full=True, related=True, memory=True):
    """A box family on the throw-away server: A "M.. WORD TO-220" (full, or with free
    compartments), B "M.. WORD SMD" (related: shares the family word, has free compartments)
    and C "M.. PAMIECI WORD2" (holds most parts of the category, no relative of A). Returns
    names/ids; every name carries a word of its own so tests do not meet each other's boxes."""
    made["n"] += 1
    n = made["n"]
    word, other = _word(n), _word(n + 500)
    base = 40 + 4 * n

    def box(name, cells=0):
        """A creator box (rows x columns layout), as the hub makes them; no cells = a bare box."""
        if not cells:
            return _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": name})["created"], []
        out = _call(server, "POST", "/api/hub/boxes/layout", {
            "rows": 1, "cols": cells, "cells": [{"r": 0, "c": i, "h": 1, "w": 1} for i in range(cells)],
            "parent": None, "name": name})
        return out["box"], sorted(int(v) for v in out["compartments"].values())

    out = {"word": word, "a_name": f"M{base} {word.upper()} TO-220"}
    out["a"], out["a_cells"] = box(out["a_name"], a_cells)
    if related:
        out["b_name"] = f"M{base + 1} {word.upper()} SMD"
        out["b"], out["b_cells"] = box(out["b_name"], 3)
    if memory:
        out["c_name"] = f"M{base + 2} PAMIECI {other.upper()}"
        out["c"], _none = box(out["c_name"])

    async def fill():
        store = SqliteStore(server["hub_db"])
        cat = await _cat_id(store)

        async def put(name, at):
            part = await store.create_part(name, cat)
            await store.add_stock(part.id, amount=1, accuracy=Accuracy.EXACT, location_id=at)

        if a_full:
            for i, at in enumerate(out["a_cells"]):
                await put(f"{word} zajete {i}", at)
        if related:
            await put(f"{word} smd zajete", out["b_cells"][0])
        if memory:
            for i in range(5):
                await put(f"{other} pamiec {i}", out["c"])

    _run(fill())
    return out


def _proposal(server, iid):
    return next(p for p in _call(server, "GET", "/api/proposals")["proposals"] if p["item_id"] == iid)


def _piece_in(server, made, name, plan):
    """A recovered piece (category "Czujniki", like the family's parts) planned for box `plan`."""
    made["slot"] += 1
    slot = f"P1-{made['slot']:02d}"

    async def go():
        store = SqliteStore(server["hub_db"])
        cat = await _cat_id(store)
        temp = await rec.ensure_slot(store, slot)
        part = await store.create_part(name, cat)
        await store.add_stock(part.id, amount=2, accuracy=Accuracy.EXACT, location_id=temp.id)
        await store.set_placements([(part.id, plan, "plan testowy", "")], actor="assistant")
        return part.id

    return _run(go())


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _rows(card):
    return card.evaluate("(el) => [...el.querySelectorAll('.chplace-sug')].map((r) => [r.dataset.kind, r.innerText.replace(/\\s+/g, ' ').trim()])")


def _walk_press(page, card):
    """"Inne miejsce": the quiet button when it is alone, else the item of the "⋯ More: place" menu."""
    direct = card.locator("[data-act=prop-place-walk], [data-act=rec-place-walk]")
    if direct.count():
        _ctap(page, direct.first)
        return
    _ctap(page, card.locator("[data-act=menu-open]").first)
    page.wait_for_selector("#menu .menu")
    _tap(page, page.locator("#menu [data-act=prop-place-walk]"))


def _menu_has_walk(page, card):
    if card.locator("[data-act=prop-place-walk], [data-act=rec-place-walk]").count():
        return True
    if not card.locator("[data-act=menu-open]").count():
        return False
    _ctap(page, card.locator("[data-act=menu-open]").first)
    page.wait_for_selector("#menu .menu")
    found = page.locator("#menu [data-act=prop-place-walk]").count() > 0
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    return found


def _toast(page):
    page.wait_for_selector("#toast:not([hidden])")
    return page.locator("#toast").inner_text()


def _hint_requests(seen, iid):
    return _location_texts(seen, iid)


# --- P5.7: a full box ----------------------------------------------------------------------------


def test_stage5_places_full_box_shows_the_reason_and_two_honest_rows(pg, server, made):
    fam = _family(server, made)
    iid = _item(server, f"LT {fam['word']}", fam["a_name"])
    card_json = _proposal(server, iid)
    alts = card_json["place_alternatives"]
    new_name = alts["alternatives"][0]["name"]
    assert card_json["box_state"] == "full" and alts["reason"] == "full"
    assert [r["kind"] for r in alts["alternatives"]] == ["new", "existing"]
    _seen, card = _open_add(pg, iid)
    text = card.inner_text()
    # the assistant's box stays in sight with the server's reason, and is no row
    blocked = card.locator(".chplace-blocked")
    assert blocked.count() == 1 and alts["why"] in blocked.inner_text() and fam["a_name"] in blocked.inner_text()
    rows = _rows(card)
    assert [k for k, _t in rows] == ["new", "similar"]
    assert "Nowe pudełko" in rows[0][1] and new_name in rows[0][1]
    assert "Podobne pudełko · wspólne:" in rows[1][1] and fam["b_name"] in rows[1][1]
    # no badge of the assistant anywhere: the continuation and the related box are the hub's own guess
    assert "propozycja asystenta" not in text.lower()
    # the box holding most parts of the category is nowhere (card and window)
    assert fam["c_name"] not in text
    # nothing picks the full box: no "Tu" (two rows, each its own button), the box is not a button
    assert card.locator(".chplace-acts [data-act=ch-inline-pick]").count() == 0
    assert card.locator(".chplace-blocked [data-act]").count() == 0
    # the window opened by "Inne…" has the same rows and the reason
    _ctap(pg, card.locator(".chplace-acts [data-act=ch-inline-other]"))
    _window_ok(pg)
    assert _kinds(pg) == ["new", "similar"]
    assert alts["why"] in pg.locator("#sheet #ch-place-sugs .chplace-blocked").inner_text()
    assert fam["c_name"] not in pg.locator("#sheet #ch-place-sugs").inner_text()
    assert "propozycja asystenta" not in pg.locator("#sheet #ch-place-sugs").inner_text().lower()
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    # exactly one primary per card, and it is the plain approve (no place known)
    article = pg.locator(f"#view article.prop:has(.chplace-card[data-key='item:{iid}'])")
    assert _pri_count(pg, f"#view article.prop:has(.chplace-card[data-key='item:{iid}'])") == [1]
    assert article.locator(".propacts .btn.pri").get_attribute("data-act") == "prop-approve"
    assert pg.evaluate(PAGE_W) <= pg.viewport_size["width"]
    if pg.viewport_size["width"] < 500:
        fab = pg.evaluate("() => { const e = document.querySelector('.chat-fab'); return e && e.checkVisibility() ? e.getBoundingClientRect().toJSON() : null; }")
        if fab:
            for sel in (".chplace-sug .pick", "[data-act=ch-inline-other]"):
                rect = card.locator(sel).last.evaluate("(e) => e.getBoundingClientRect().toJSON()")
                hit = not (rect["right"] <= fab["left"] or fab["right"] <= rect["left"] or rect["bottom"] <= fab["top"] or fab["bottom"] <= rect["top"])
                assert not hit or rect["top"] < 0, (sel, rect, fab)


def test_stage5_places_picking_the_related_row_sends_the_usual_hint_and_makes_one_tap(pg, server, made):
    fam = _family(server, made)
    iid = _item(server, f"LT {fam['word']}", fam["a_name"])
    alts = _proposal(server, iid)["place_alternatives"]["alternatives"]
    existing = alts[1]
    pid = _proposal(server, iid)["id"]
    seen, card = _open_add(pg, iid)
    # nothing is written until the person picks, and the primary is the plain approve
    assert _hint_requests(seen, iid) == []
    _ctap(pg, card.locator(".chplace-sug[data-kind=similar] .pick"))
    for _ in range(40):
        if _hint_requests(seen, iid):
            break
        pg.wait_for_timeout(100)
    code = existing["code"]
    assert _hint_requests(seen, iid) == [code]  # the same `POST /api/intake/{id}/location` the card sends today
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")
    scope = f"#view article.prop[data-v='{pid}']"
    assert _pri_count(pg, scope) == [1]
    primary = pg.locator(f"{scope} .propacts .btn.pri")
    # P5.8: the picked place is a compartment of the related box, so the primary puts it in without a label
    assert primary.get_attribute("data-act") == "prop-put"  # a place-bearing primary only after the pick
    assert primary.inner_text().strip() == "Zatwierdź i włóż"


def test_stage5_places_new_box_row_opens_the_wizard_with_the_name_and_cancel_comes_back(pg, server, made):
    fam = _family(server, made)
    iid = _item(server, f"LT {fam['word']}", fam["a_name"])
    new_name = _proposal(server, iid)["place_alternatives"]["alternatives"][0]["name"]
    seen, card = _open_add(pg, iid)
    _ctap(pg, card.locator(".chplace-sug[data-kind=new] .pick"))
    pg.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    assert pg.locator("#wiz-name").input_value() == new_name  # the code is in the name
    # Cancel (Escape) goes back to the card; nothing is written
    pg.keyboard.press("Escape")
    pg.wait_for_function("!hub.state.sheet")
    card = _add_card(pg, iid)
    assert [k for k, _t in _rows(card)] == ["new", "similar"]
    assert _hint_requests(seen, iid) == [] and _writes(seen, "POST", r"/api/hub/boxes/layout") == []
    # again, and save: the new box becomes the chosen place through the usual hint write
    _ctap(pg, card.locator(".chplace-sug[data-kind=new] .pick"))
    _wizard_1x1(pg, new_name)
    made_box = _wait(pg, seen, "POST", r"/api/hub/boxes/layout")
    assert len(made_box) == 1 and _body(made_box[0])["name"] == new_name
    for _ in range(40):
        if _hint_requests(seen, iid):
            break
        pg.wait_for_timeout(100)
    code = pg.evaluate("(n) => hub.state.snap.boxes.find((b) => b.name === n)?.code", new_name)
    assert _hint_requests(seen, iid) == [code]
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")


# --- P5.7: a box that does not exist, another department ---------------------------------------------


def test_stage5_places_missing_box_new_row_carries_the_assistants_badge(pg, server, made):
    made["n"] += 1
    name = f"M{200 + made['n']} {_word(made['n']).upper()} NIEMA"
    iid = _item(server, f"Brak {made['n']}", name)
    alts = _proposal(server, iid)["place_alternatives"]
    assert alts["reason"] == "missing" and alts["alternatives"][0]["source"] == "assistant"
    _seen, card = _open_add(pg, iid)
    rows = _rows(card)
    assert rows[0][0] == "new" and name in rows[0][1] and "propozycja asystenta" in rows[0][1].lower()
    assert alts["why"] in card.locator(".chplace-blocked").inner_text()
    # a missing box is never the one-tap target: plain approve
    scope = f"#view article.prop:has(.chplace-card[data-key='item:{iid}'])"
    assert _pri_count(pg, scope) == [1]
    assert pg.locator(f"{scope} .propacts .btn.pri").get_attribute("data-act") == "prop-approve"
    # no existing row is invented: the new box, "Other…" and the menu
    assert all(k == "new" for k, _t in rows[:1]) and len(rows) <= 2


def test_stage5_places_other_department_is_no_target_either(ldesk, server, made):
    """`box_state: "other_section"` (no slot_hint): the box is named with the reason, the one-tap
    primary stays plain. The answer is shaped like the server's (docs/okna-wyboru-hub2.md 8.2)."""
    fam = _family(server, made, a_full=False, related=False, memory=False)
    iid = _item(server, f"Dzial {fam['word']}", fam["a_name"])
    box_id = fam["a"]

    def reshape(route):
        if route.request.method != "GET":
            route.fallback()
            return
        response = fetch_route(route)
        body = response.json()
        for p in body["proposals"]:
            if p["item_id"] == iid:
                p.pop("slot_hint", None)
                p["box_state"] = "other_section"
                p["place_alternatives"] = {"hint": fam["a_name"], "box_id": box_id, "box": fam["a_name"],
                                           "reason": "other_section", "why": "inny dział", "alternatives": []}
        route.fulfill(response=response, json=body)

    _bench(ldesk, module=False)
    ldesk.route(re.compile(r".*/api/proposals(\?.*)?$"), reshape)  # after the bench's handler: the later route runs first
    _go(ldesk, "#/add")
    card = _add_card(ldesk, iid)
    assert "inny dział" in card.locator(".chplace-blocked").inner_text()
    assert card.locator(".chplace-sug").count() == 0
    scope = f"#view article.prop:has(.chplace-card[data-key='item:{iid}'])"
    assert ldesk.locator(f"{scope} .propacts .btn.pri").get_attribute("data-act") == "prop-approve"


# --- P5.6: "Inne miejsce" in Add --------------------------------------------------------------------


def test_stage5_places_other_place_walks_forward_with_undo_and_hides_after_a_manual_choice(pg, server, made):
    fam = _family(server, made, a_cells=2, a_full=False, related=False, memory=False)
    c1, c2 = fam["a_cells"]
    iid = _item(server, f"Walk {fam['word']}", fam["a_name"])
    pid = _proposal(server, iid)["id"]
    seen, card = _open_add(pg, iid)
    assert _rows(card)[0][0] == "assistant"
    code2 = pg.evaluate("(id) => hub.state.boxById.get(id).code", c2)
    url = rf"/api/proposals/{pid}/place-alternatives"
    # 1st press: the shown compartment is rejected, the next one is written as the hint (the card's own write)
    _walk_press(pg, card)
    posts = _wait(pg, seen, "POST", url)
    assert len(posts) == 1 and _body(posts[0]) == {"exclude": [c1], "limit": 10}
    for _ in range(40):
        if _hint_requests(seen, iid):
            break
        pg.wait_for_timeout(100)
    assert _hint_requests(seen, iid) == [code2]
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")
    assert "Inne miejsce:" in _toast(pg)
    # Undo: the previous hint (none) is written back and the rejection is popped
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    for _ in range(40):
        if len(_hint_requests(seen, iid)) >= 2:
            break
        pg.wait_for_timeout(100)
    assert _hint_requests(seen, iid) == [code2, ""]
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'assistant'")
    card = _add_card(pg, iid)
    _walk_press(pg, card)
    posts = _wait(pg, seen, "POST", url, n=2)
    assert _body(posts[1]) == {"exclude": [c1], "limit": 10}  # the same list: Undo popped it
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")
    # 2nd press: the chosen place is added; the next proposal is the continuation, a new box — nothing is written for it
    writes_before = len(_hint_requests(seen, iid))
    card = _add_card(pg, iid)
    _walk_press(pg, card)
    posts = _wait(pg, seen, "POST", url, n=3)
    body = _body(posts[2])
    assert body["exclude"] == [c1, c2] and body["limit"] == 10
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'new'")
    card = _add_card(pg, iid)
    assert "Nowe pudełko" in card.inner_text() and "propozycja asystenta" not in card.inner_text().lower()
    # shown only (the wizard opens when it is tapped); the rejected compartment's hint is written back to none,
    # so approval cannot use a place the person turned down
    assert _hint_requests(seen, iid)[writes_before:] == [""]
    assert _writes(seen, "POST", r"/api/hub/boxes/layout") == []
    # 3rd press: the new box's name is rejected too; nothing is left → toast, "Other…" stays
    _walk_press(pg, card)
    posts = _wait(pg, seen, "POST", url, n=4)
    last = _body(posts[3])
    assert last["exclude"][:2] == [c1, c2] and len(last["exclude"]) == 3 and isinstance(last["exclude"][2], str)
    pg.wait_for_function("document.getElementById('toast').innerText.includes('Nie ma innych propozycji')")
    card = _add_card(pg, iid)
    assert card.locator(".chplace-acts [data-act=ch-inline-other]").count() == 1
    # a manual choice is never overwritten and hides the item
    _ctap(pg, card.locator(f".bmini [data-cell='{c1}']")) if card.locator(f".bmini [data-cell='{c1}']").count() else None
    if not card.locator(".chplace-sug[data-kind=chosen]").count():
        # the card still shows the new-box row: pick c1 through the window
        _ctap(pg, card.locator(".chplace-acts [data-act=ch-inline-other]"))
        _window_ok(pg)
        pg.locator("#sheet #ch-place-list [data-act=ch-place-box]", has_text=fam["a_name"]).first.click()
        pg.wait_for_selector("#sheet #ch-place-grid")
        pg.locator(f"#sheet #ch-place-grid [data-act=ch-place-cell][data-v='{c1}']").click()
        pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_function(f"document.querySelector(\"#view .chplace-card[data-key='item:{iid}'] .chplace-sug\")?.dataset.kind === 'chosen'")
    code1 = pg.evaluate("(id) => hub.state.boxById.get(id).code", c1)
    assert _hint_requests(seen, iid)[-1] == code1
    card = _add_card(pg, iid)
    assert not _menu_has_walk(pg, card)


# --- P5.6: Recovery ---------------------------------------------------------------------------------


def test_stage5_places_recovery_full_box_rows_and_the_primary_waits_for_a_pick(pg, server, made):
    fam = _family(server, made)
    piece = _piece_in(server, made, f"Odz {fam['word']}", fam["a"])
    seen, card, lot = _open_rec(pg, piece)
    dest = _call(server, "GET", f"/api/recovery/lots/{lot}/destinations")
    alts = dest["place_alternatives"]
    assert alts["reason"] == "full" and [r["kind"] for r in alts["alternatives"]] == ["new", "existing"]
    rows = _rows(card)
    assert [k for k, _t in rows] == ["new", "similar"]
    assert "Nowe pudełko" in rows[0][1] and alts["alternatives"][0]["name"] in rows[0][1]
    assert "Podobne pudełko · wspólne:" in rows[1][1]
    assert alts["why"] in card.locator(".chplace-blocked").inner_text()
    assert "propozycja asystenta" not in card.inner_text().lower() and fam["c_name"] not in card.inner_text()
    # the full box is not what "Put away" does: the primary waits until a place is picked
    primary = pg.locator("#view article.current [data-act=rec-place]")
    assert primary.is_disabled() and _pri_count(pg, "#view article.current") == [1]
    # …and the card says why, right above the button: "M.. pełne — wybierz miejsce"
    why = pg.locator("#view article.current [data-k=rec-pick-first]")
    assert why.inner_text().strip() == f"{alts['why']} — wybierz miejsce"
    assert why.evaluate("(e) => e.nextElementSibling.querySelector('[data-act=rec-place]') !== null")
    _ctap(pg, card.locator(".chplace-sug[data-kind=similar] .pick"))
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'chosen'")
    code = alts["alternatives"][1]["code"]
    assert pg.locator("#view article.current [data-act=rec-place]").inner_text().strip() == f"Włóż do {code}"
    assert [w for w in seen if w[0] == "POST" and "/api/recovery/" in w[1]] == []  # a hint on the page only
    # the person chose: "Another place" is gone
    assert pg.locator("#view article.current [data-act=rec-place-walk]").count() == 0
    # the new-box row opens the wizard with its name (another piece, same family)
    piece2 = _piece_in(server, made, f"Odz2 {fam['word']}", fam["a"])
    _seen, card, _lot2 = _open_rec(pg, piece2)
    _ctap(pg, card.locator(".chplace-sug[data-kind=new] .pick"))
    pg.wait_for_function("hub.state.sheet?.kind === 'box-wizard'")
    assert pg.locator("#wiz-name").input_value() == alts["alternatives"][0]["name"]
    pg.keyboard.press("Escape")
    pg.wait_for_function("!hub.state.sheet")


def test_stage5_places_recovery_other_place_walks_forward_and_undo_restores(pg, server, made):
    fam = _family(server, made, a_cells=2, a_full=False, related=False, memory=False)
    c1, c2 = fam["a_cells"]
    piece = _piece_in(server, made, f"Odz3 {fam['word']}", fam["a"])
    seen, card, lot = _open_rec(pg, piece)
    assert _rows(card)[0][0] == "assistant"
    url = rf"/api/recovery/lots/{lot}/place-alternatives"
    _walk_press(pg, card)
    posts = _wait(pg, seen, "POST", url)
    assert _body(posts[0]) == {"exclude": [c1], "limit": 10}
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'chosen'")
    code2 = pg.evaluate("(id) => hub.state.boxById.get(id).code", c2)
    assert pg.locator("#view article.current [data-act=rec-place]").inner_text().strip() == f"Włóż do {code2}"
    assert [w for w in seen if w[0] == "POST" and "/api/recovery/" in w[1] and "place-alternatives" not in w[1]] == []
    # Undo: the earlier proposal is back, the rejection popped
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'assistant'")
    card = pg.locator("#view article.current .chplace-card")
    _walk_press(pg, card)
    posts = _wait(pg, seen, "POST", url, n=2)
    assert _body(posts[1]) == {"exclude": [c1], "limit": 10}
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'chosen'")
    # next: the new box (a row only), then nothing → toast
    _walk_press(pg, pg.locator("#view article.current .chplace-card"))
    posts = _wait(pg, seen, "POST", url, n=3)
    assert _body(posts[2])["exclude"] == [c1, c2]
    pg.wait_for_function("document.querySelector('#view article.current .chplace-sug')?.dataset.kind === 'new'")
    _walk_press(pg, pg.locator("#view article.current .chplace-card"))
    posts = _wait(pg, seen, "POST", url, n=4)
    assert len(_body(posts[3])["exclude"]) == 3
    pg.wait_for_function("document.getElementById('toast').innerText.includes('Nie ma innych propozycji')")
    assert pg.evaluate("hub.state.sheet") is None


# --- "Dobierz miejsca", English, one primary -----------------------------------------------------------


def test_stage5_places_bulk_toast_counts_no_room_and_alternatives(ldesk, server, made):
    fam = _family(server, made)
    _item(server, f"Bulk {fam['word']}", fam["a_name"])
    _bench(ldesk, module=False)
    _go(ldesk, "#/add")
    ldesk.wait_for_selector("#view [data-act=prop-places]")
    ldesk.locator("#view [data-act=prop-places]").click()
    text = _toast(ldesk)
    assert re.search(r"Sprawdzone: \d+ · pudełka bez zmian", text), text
    assert re.search(r"Bez miejsca: \d+ \(z propozycją zastępczą: \d+\)", text), text
    assert "nowe pudełko dla" not in text
    out = ldesk.evaluate("async () => (await (await fetch('/api/proposals/places', {method: 'POST'})).json())")
    assert out["moved"] == 0 and out["no_room"] >= 1 and out["with_alternatives"] >= 1


def test_stage5_places_english_texts(lphone, server, made):
    fam = _family(server, made)
    iid = _item(server, f"En {fam['word']}", fam["a_name"])
    lphone.evaluate("() => localStorage.setItem('hub-lang', 'en')")
    seen = _bench(lphone, module=False)
    lphone.goto(lphone.base + "#/add")
    lphone.reload()
    lphone.wait_for_function("() => window.hub && window.hub.t('common.back') === 'Back'")
    card = _add_card(lphone, iid)
    rows = _rows(card)
    assert rows[0][1].startswith("New box") and "Similar box · " in rows[1][1]
    assert "Assistant's suggestion" not in card.inner_text()
    _ctap(lphone, card.locator("[data-act=menu-open]").first)
    lphone.wait_for_selector("#menu .menu")
    assert lphone.locator("#menu [data-act=prop-place-walk]").inner_text().strip() == "Another place"
    lphone.keyboard.press("Escape")
    assert seen is not None
    lphone.evaluate("() => localStorage.removeItem('hub-lang')")


def test_stage5_places_walk_item_only_with_a_proposal_and_one_primary_per_card(pg, server, made):
    """A card without any proposed place has no "Another place"; one with has it in the menu;
    every card keeps exactly one primary."""
    made["n"] += 1
    bare = _item(server, f"Bez miejsca {made['n']}", "")
    fam = _family(server, made, a_cells=2, a_full=False, related=False, memory=False)
    with_hint = _item(server, f"Z miejscem {fam['word']}", fam["a_name"])
    _seen, card_with = _open_add(pg, with_hint)
    card_bare = _add_card(pg, bare)
    assert _menu_has_walk(pg, card_with)
    assert not _menu_has_walk(pg, card_bare)
    counts = _pri_count(pg, "#view article.prop")
    assert counts and all(n == 1 for n in counts)
    assert pg.locator("#view .chplace-card .btn.pri").count() == 0
    assert pg.evaluate(PAGE_W) <= pg.viewport_size["width"]
