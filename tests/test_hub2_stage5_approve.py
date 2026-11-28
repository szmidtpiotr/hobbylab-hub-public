"""Stage 5 of the hub2 rollout, P5.8 (docs/okna-wyboru-hub2.md section 8.7): approving puts the
thing into the place the card shows; printing is the optional part.

Every approve variant of a card saves the place shown on it (proposed or picked) first, then
approves. They differ in the label only: "Zatwierdź i włóż" (no label) and "Zatwierdź, włóż i
drukuj". The primary is the first for a compartment, the second for a box without compartments, plain
"Zatwierdź" when no place is shown (nothing, or an unusable place with alternatives). "Zatwierdź
bez miejsca" is the explicit way out. A failed print is one toast with the reason and a retry.
Bulk approval and Enter follow the same rule; bulk never prints.

Real server from the fixtures, Chromium at 1440x900 and 390x844 (touch); the bench printer is a stub.
"""

import json
import re
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse

import pytest

from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from tests.test_hub2_stage3 import _jpeg, _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_cards import _grid, _item, _pri_count, _run, made  # noqa: F401
from tests.test_hub2_stage4_cat import _tap
from tests.test_hub2_stage4_photo import _bench
from tests.test_hub2_stage5_places import _family, _proposal, _word

NEW_KEYS = {
    "add.approve_put": ("Zatwierdź i włóż", "Approve and put in"),
    "add.approve_put_tip": ("Zatwierdzi i włoży do {code}; etykiety nie drukuje", "Approves and puts it in {code}; prints no label"),
    "add.approve_bare": ("Zatwierdź bez miejsca", "Approve without a place"),
    "add.label_failed": ("etykieta nie wydrukowana: {reason}", "label not printed: {reason}"),
    "add.label_later": (
        "Wydrukujesz ją przyciskiem obok albo z karty części (⋯ → Etykieta…).",
        "Print it with the button here or from the part card (⋯ → Label…).",
    ),
    "add.label_retry": ("Drukuj etykietę", "Print label"),
    "add.where_counts": ("{placed} do pudełek, {bare} bez miejsca", "{placed} into boxes, {bare} without a place"),
    "add.approve_all_where": (
        "Do pudełek trafi: {placed}, bez miejsca zostanie: {bare}. Etykiet przy zatwierdzaniu zbiorczym nie drukujemy.",
        "Going into boxes: {placed}, staying without a place: {bare}. Bulk approval prints no labels.",
    ),
}

# --- static ------------------------------------------------------------------------------------


def test_stage5_approve_text_in_both_languages_and_the_actions_exist():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en, key
    add = _read("add.js")
    for act in ("prop-put", "prop-approve-bare", "prop-print-retry", "prop-place-approve", "prop-approve-print"):
        assert f"'{act}':" in add, act
    keys = set(re.findall(r"\bt\('([\w.]+)'", add))
    assert {k for k in keys if k not in pl or k not in en} == set()


# --- data --------------------------------------------------------------------------------------


def _bare_box(server, name):
    return _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": name})["created"]


def _boxes(server):
    return _call(server, "GET", "/api/warsztat/snapshot")["boxes"]


def _box_code(server, box_id):
    return next(b["code"] for b in _boxes(server) if b["id"] == box_id)


def _box_name(server, box_id):
    return next(b["name"] for b in _boxes(server) if b["id"] == box_id)


def _set_hint(server, iid, code):
    """The picked place: what the card's "Put it there" writes (`POST /api/intake/{id}/location`)."""
    boundary = uuid.uuid4().hex
    body = f'--{boundary}\r\nContent-Disposition: form-data; name="text"\r\n\r\n{code}\r\n--{boundary}--\r\n'.encode()
    request = urllib.request.Request(  # noqa: S310
        server["base"] + f"/api/intake/{iid}/location", data=body, method="POST",
        headers={"content-type": f"multipart/form-data; boundary={boundary}"})
    urllib.request.urlopen(request).read()  # noqa: S310


def _kit(server, made, pg, kind):
    """A queue photo with one proposal and a place of the given kind: `cells` (the assistant names a
    box with compartments), `whole` (a box without), `picked` (a whole box chosen on the card), `none`,
    `full` (the assistant's box is full: alternatives, no place). Returns (item id, proposal id, box id, part name)."""
    made["n"] += 1
    # one made-up word per card: the server calls names that differ only in digits "similar" (409)
    tag = f"{kind} {_word(made['n'] + 1000)}"
    name = f"Zat {tag}"
    box = None
    if kind == "cells":
        box, _cells = _grid(server, f"Siatka {tag}", cols=3)
        iid = _item(server, name, _box_name(server, box))
    elif kind in ("whole", "picked"):
        box = _bare_box(server, f"Pudlo {tag}")
        iid = _item(server, name, f"Pudlo {tag}")
        if kind == "picked":
            _set_hint(server, iid, _box_code(server, box))
    elif kind == "none":
        iid = _item(server, name, "")
    else:
        fam = _family(server, made)
        name = f"LT {fam['word']}"
        iid = _item(server, name, fam["a_name"])
    return iid, _proposal(server, iid)["id"], box, name


def _stub_print(page, seen):
    """The bench printer: answers 200, or 502 "Drukarka: {fail}" once `state['fail']` is set; notes the request in `seen`."""
    state = {"fail": ""}

    def handle(route):
        request = route.request
        seen.append((request.method, request.url, request.post_data_buffer))
        if state["fail"]:
            route.fulfill(status=502, json={"detail": f"Drukarka: {state['fail']}"})
        else:
            route.fulfill(json={"ok": True, "labeled": None})

    page.route("**/api/hub/labels/print", handle)
    return state


def _open(page, pid):
    seen = _bench(page, module=False)
    prints = _stub_print(page, seen)
    _go(page, "#/add")
    sel = f"#view article.prop[data-v='{pid}']"
    page.wait_for_selector(sel)
    page.locator(sel).scroll_into_view_if_needed()
    return seen, page.locator(sel), prints


def _seq(seen, iid, pid):
    """The writes of one card in the order they were sent: `loc:<text>`, `line:<text>`, `approve`, `print`."""
    out = []
    for method, url, body in seen:
        path = urlparse(url).path
        if method == "POST" and path == f"/api/intake/{iid}/location":
            match = re.search(rb'name="text"\r\n\r\n(.*?)\r\n--', body or b"", re.S)
            out.append(f"loc:{match.group(1).decode() if match else None}")
        elif method == "PATCH" and path == f"/api/proposals/{pid}":
            out.append(f"line:{json.loads(body).get('location')}")
        elif method in ("POST",) and path in (f"/api/proposals/{pid}/approve", f"/api/intake/{iid}/approve"):
            out.append("approve")
        elif method == "POST" and path == "/api/hub/labels/print":
            out.append("print")
    return out


def _wait_seq(page, seen, iid, pid, until):
    for _ in range(300):  # up to 30 s: the condition ends the wait, the limit only stops a hang
        if until in _seq(seen, iid, pid):
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(300)  # a short grace period only so that a stray extra request would show up
    return _seq(seen, iid, pid)


def _placed_wait(page, server, name, *, want=None, any_place=False):
    """Where the server has the part once the approval has gone through: a request leaving the browser
    is not yet the server's answer, so wait for the part (and, with `want`, for that place; with
    `any_place`, for some place)."""
    placed = None
    for _ in range(300):
        placed = _placed_in(server, name)
        if placed is not None and (want is None or placed == want) and (placed or not any_place):
            break
        page.wait_for_timeout(100)
    return placed


def _kinds(seq):
    return [s.split(":")[0] for s in seq]


def _menu_acts(page, card):
    page.keyboard.press("Escape")
    more = card.locator(".propacts [data-act=menu-open]")
    more.evaluate("(el) => el.scrollIntoView({block: 'center'})")
    _tap(page, more)
    page.wait_for_selector("#menu .menu")
    acts = page.locator("#menu .menu-item").evaluate_all("(els) => els.map((e) => e.dataset.act || null)")
    return [a for a in acts if a]


def _menu_press(page, card, act):
    _menu_acts(page, card)
    _tap(page, page.locator(f"#menu [data-act={act}]"))


def _placed_in(server, name):
    parts = _call(server, "GET", "/api/warsztat/snapshot")["parts"]
    part = next((p for p in parts if p["name"] == name), None)
    return None if part is None else [loc["box"] for loc in part["locs"]]


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _primary(card):
    return card.locator(".propacts .btn.pri")


APPROVES = {"prop-put", "prop-place-approve", "prop-approve", "prop-approve-print", "prop-approve-bare"}

# --- the primary and the menu, by kind of place -----------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "primary", "label", "menu"),
    [
        ("cells", "prop-put", "Zatwierdź i włóż", ["prop-place-approve", "prop-approve-bare"]),
        ("whole", "prop-place-approve", "Zatwierdź, włóż i drukuj", ["prop-put", "prop-approve-bare"]),
        ("picked", "prop-place-approve", "Zatwierdź, włóż i drukuj", ["prop-put", "prop-approve-bare"]),
        ("none", "prop-approve", "Zatwierdź", ["prop-approve-print"]),
        ("full", "prop-approve", "Zatwierdź", ["prop-approve-print"]),
    ],
)
def test_stage5_approve_primary_and_menu_by_kind_of_place(pg, server, made, kind, primary, label, menu):
    _iid, pid, _box, _name = _kit(server, made, pg, kind)
    _seen, card, _prints = _open(pg, pid)
    assert _pri_count(pg, f"#view article.prop[data-v='{pid}']") == [1]
    assert _primary(card).get_attribute("data-act") == primary
    assert _primary(card).inner_text().strip() == label
    assert [a for a in _menu_acts(pg, card) if a in APPROVES] == menu
    pg.keyboard.press("Escape")
    # the tooltip names the place and says whether a label is printed
    if kind in ("cells", "whole", "picked"):
        assert "etykiet" in _primary(card).get_attribute("data-tip")


# --- sequences -----------------------------------------------------------------------------------------


def test_stage5_approve_compartment_primary_saves_the_place_then_approves_without_a_label(pg, server, made):
    iid, pid, box, name = _kit(server, made, pg, "cells")
    seen, card, _prints = _open(pg, pid)
    code = _box_code(server, box)
    _tap(pg, _primary(card))
    seq = _wait_seq(pg, seen, iid, pid, "approve")
    assert len(seq) == 2 and re.fullmatch(rf"loc:{re.escape(code)}/\d+", seq[0]) and seq[1] == "approve"  # no label
    placed = _placed_wait(pg, server, name, any_place=True)
    assert placed and len(placed) == 1 and placed[0] != box  # in a compartment of the box


def test_stage5_approve_whole_box_primary_saves_approves_and_prints(pg, server, made):
    iid, pid, box, name = _kit(server, made, pg, "whole")
    seen, card, _prints = _open(pg, pid)
    _tap(pg, _primary(card))
    assert _wait_seq(pg, seen, iid, pid, "print") == [f"loc:{_box_code(server, box)}", "approve", "print"]
    assert _placed_wait(pg, server, name, want=[box]) == [box]


def test_stage5_approve_menu_variants_whole_box_without_label_and_compartment_with_label(pg, server, made):
    iid, pid, box, _name = _kit(server, made, pg, "whole")
    seen, card, _prints = _open(pg, pid)
    _menu_press(pg, card, "prop-put")
    assert _wait_seq(pg, seen, iid, pid, "approve") == [f"loc:{_box_code(server, box)}", "approve"]
    iid, pid, _box, _name = _kit(server, made, pg, "cells")
    seen, card, _prints = _open(pg, pid)
    _menu_press(pg, card, "prop-place-approve")
    assert _kinds(_wait_seq(pg, seen, iid, pid, "print")) == ["loc", "approve", "print"]


def test_stage5_approve_a_picked_place_is_not_written_again(pg, server, made):
    iid, pid, box, name = _kit(server, made, pg, "picked")
    seen, card, _prints = _open(pg, pid)
    _tap(pg, _primary(card))
    assert _wait_seq(pg, seen, iid, pid, "print") == ["approve", "print"]  # already saved on the card
    assert _placed_wait(pg, server, name, want=[box]) == [box]


def test_stage5_approve_without_a_place_is_explicit_and_saves_nothing(pg, server, made):
    iid, pid, _box, name = _kit(server, made, pg, "whole")
    seen, card, _prints = _open(pg, pid)
    _menu_press(pg, card, "prop-approve-bare")
    assert _wait_seq(pg, seen, iid, pid, "approve") == ["approve"]  # the shown place is not saved
    assert _placed_wait(pg, server, name) == []  # the part exists, in no place


def test_stage5_approve_without_a_place_clears_a_place_already_on_the_card(pg, server, made):
    iid, pid, _box, name = _kit(server, made, pg, "picked")
    seen, card, _prints = _open(pg, pid)
    _menu_press(pg, card, "prop-approve-bare")
    # the same request "Without a box" sends (an empty text), then the approval
    assert _wait_seq(pg, seen, iid, pid, "approve") == ["loc:", "approve"]
    assert _placed_wait(pg, server, name) == []  # the part exists, in no place


def test_stage5_approve_no_place_and_unusable_place_approve_plain_and_save_nothing(pg, server, made):
    for kind in ("none", "full"):
        iid, pid, _box, _name = _kit(server, made, pg, kind)
        seen, card, _prints = _open(pg, pid)
        assert _primary(card).get_attribute("data-act") == "prop-approve"
        _tap(pg, _primary(card))
        assert _wait_seq(pg, seen, iid, pid, "approve") == ["approve"]
    # the label variant of a card with no place: approve, then print (as before)
    iid, pid, _box, _name = _kit(server, made, pg, "none")
    seen, card, _prints = _open(pg, pid)
    _menu_press(pg, card, "prop-approve-print")
    assert _wait_seq(pg, seen, iid, pid, "print") == ["approve", "print"]


# --- print failure ---------------------------------------------------------------------------------------


def test_stage5_approve_failed_print_is_one_toast_with_the_reason_and_a_retry(pg, server, made):
    iid, pid, box, name = _kit(server, made, pg, "whole")
    seen, card, prints = _open(pg, pid)
    prints["fail"] = "wlozona inna rolka"
    _tap(pg, _primary(card))
    assert _wait_seq(pg, seen, iid, pid, "print") == [f"loc:{_box_code(server, box)}", "approve", "print"]
    pg.wait_for_selector("#toast:not([hidden])")
    pg.wait_for_timeout(500)
    toast = pg.locator("#toast")
    text = toast.inner_text()
    # one toast: approved, and why the label was not printed; the success text did not replace it
    assert "Dodano" in text and "etykieta nie wydrukowana: Drukarka: wlozona inna rolka" in text
    assert "Etykieta torebki poszła" not in text and "Etykieta…" in text
    assert "err" in toast.get_attribute("class").split()
    retry = toast.locator("[data-act=prop-print-retry]")
    assert retry.count() == 1 and retry.inner_text().strip() == "Drukuj etykietę"
    assert _placed_wait(pg, server, name, want=[box]) == [box]  # approved and in its place all the same
    # the printer is fine now: "Drukuj etykietę" prints for that part, one more request, a success toast
    prints["fail"] = ""
    before = _seq(seen, iid, pid).count("print")
    _tap(pg, retry)
    pg.wait_for_function("document.querySelector('#toast .grow')?.textContent.includes('Etykieta torebki')")
    assert _seq(seen, iid, pid).count("print") == before + 1
    sent = [json.loads(b) for m, u, b in seen if m == "POST" and urlparse(u).path == "/api/hub/labels/print"]
    assert sent[0] == sent[-1] and sent[0]["template"] == "bag"


# --- bulk and Enter ------------------------------------------------------------------------------------------


def _tick(page, pid):
    page.evaluate(
        "(id) => document.querySelector(`#view article.prop[data-v='${id}'] input[data-act=prop-tick]`).click()", pid)


def _count_approves(seen):
    return sum(1 for m, u, _b in seen if m == "POST" and re.fullmatch(r"/api/(proposals|intake)/\d+/approve", urlparse(u).path))


def test_stage5_approve_selected_puts_shown_places_and_never_prints(ldesk, server, made):
    cells = _kit(server, made, ldesk, "cells")
    whole = _kit(server, made, ldesk, "whole")
    none = _kit(server, made, ldesk, "none")
    full = _kit(server, made, ldesk, "full")
    seen, _card, _prints = _open(ldesk, cells[1])
    for kit in (cells, whole, none, full):
        _tick(ldesk, kit[1])
    _tap(ldesk, ldesk.locator("#view [data-act=prop-approve-sel]"))
    for _ in range(300):
        if _count_approves(seen) >= 4:
            break
        ldesk.wait_for_timeout(100)
    ldesk.wait_for_timeout(400)
    # the one toast comes when the whole bulk run is over (after the redraw): wait for it, do not sample it
    ldesk.wait_for_function(
        "() => document.getElementById('toast').textContent.includes('2 do pudełek, 2 bez miejsca')", timeout=30000)
    assert _kinds(_seq(seen, *cells[:2])) == ["loc", "approve"]
    assert _kinds(_seq(seen, *whole[:2])) == ["loc", "approve"]  # a whole box: no label in bulk either
    assert _seq(seen, *none[:2]) == ["approve"]
    assert _seq(seen, *full[:2]) == ["approve"]  # an unusable place is nothing to put into
    assert "print" not in [s for kit in (cells, whole, none, full) for s in _seq(seen, *kit[:2])]
    assert "2 do pudełek, 2 bez miejsca" in ldesk.locator("#toast").inner_text()
    assert _placed_wait(ldesk, server, whole[3], want=[whole[2]]) == [whole[2]]
    assert _placed_wait(ldesk, server, none[3]) == []


def test_stage5_approve_selected_keeps_what_needs_a_decision_ticked(ldesk, server, made):
    made["n"] += 1
    word = _word(made["n"] + 2000)
    root = Path(server["hub_db"]).parent

    async def make(name, approved):
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        item = await queue.add_photo(_jpeg())
        await ProposalStore(db).create(item.id, [({"name": name, "amount": 1, "category": "Czujniki", "box_hint": ""}, {})])
        return item.id

    # a part that exists, and a proposal whose name differs from it only in a digit: the server asks "same or new?" (409)
    first = _proposal(server, _run(make(f"Podobna {word} 4", True)))["id"]
    _call(server, "POST", f"/api/proposals/{first}/approve")
    pid = _proposal(server, _run(make(f"Podobna {word} 48", False)))["id"]
    ok = _kit(server, made, ldesk, "whole")
    seen, _card, _prints = _open(ldesk, pid)
    _tick(ldesk, pid)
    _tick(ldesk, ok[1])
    _tap(ldesk, ldesk.locator("#view [data-act=prop-approve-sel]"))
    assert _kinds(_wait_seq(ldesk, seen, *ok[:2], "approve")) == ["loc", "approve"]
    # the similar part answered 409: it stays on the screen, ticked; the other one went through
    ldesk.wait_for_selector(f"#view article.prop[data-v='{pid}']")
    assert ldesk.locator(f"#view article.prop[data-v='{pid}'] input[data-act=prop-tick]").is_checked()
    ldesk.wait_for_selector(f"#view article.prop[data-v='{ok[1]}']", state="detached")
    assert ldesk.locator(f"#view article.prop[data-v='{ok[1]}']").count() == 0
    assert "Czeka na Twoją decyzję: 1" in ldesk.locator("#toast").inner_text()
    _call(server, "POST", f"/api/proposals/{pid}/reject", {"note": "test"})  # it would stop the bulk approval of a later test


def _select_and_enter(page, pid):
    page.locator(f"#view article.prop[data-v='{pid}'] h3").click()  # select the card
    page.wait_for_selector(f"#view article.prop.sel[data-v='{pid}']")
    page.evaluate("() => document.activeElement?.blur?.()")
    page.keyboard.press("Enter")


def test_stage5_approve_enter_runs_the_selected_cards_primary(ldesk, server, made):
    cells = _kit(server, made, ldesk, "cells")
    whole = _kit(server, made, ldesk, "whole")
    seen, _card, _prints = _open(ldesk, cells[1])
    _select_and_enter(ldesk, cells[1])
    assert _kinds(_wait_seq(ldesk, seen, *cells[:2], "approve")) == ["loc", "approve"]  # a compartment: no label
    ldesk.wait_for_selector(f"#view article.prop[data-v='{cells[1]}']", state="detached")  # the first approval is over
    ldesk.wait_for_function("!document.body.classList.contains('busy')")
    _select_and_enter(ldesk, whole[1])
    # the primary of a box without compartments prints, so Enter does: it is that card's primary
    assert _kinds(_wait_seq(ldesk, seen, *whole[:2], "print")) == ["loc", "approve", "print"]


def test_stage5_approve_order_line_follows_the_same_rule_and_keeps_its_quiet_button(ldesk, server, made):
    made["n"] += 1
    n = made["n"]
    box = _bare_box(server, f"Pudlo zamowienia {n}")
    root = Path(server["hub_db"]).parent

    async def make():
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        item = await queue.add_order(b"%PDF-1.4 x", suffix=".pdf", filename="zam.pdf", delivery="arrived")
        await ProposalStore(db).create(item.id, [
            ({"name": f"Linia zam {n} {k}", "amount": 2, "category": "Czujniki", "supplier": "TME",
              "supplier_part_number": f"Z{k}", "box_hint": f"Pudlo zamowienia {n}"}, {}) for k in range(2)])
        return item.id

    iid = _run(make())
    lines = [p for p in _call(server, "GET", "/api/proposals")["proposals"] if p["item_id"] == iid]
    seen = _bench(ldesk, module=False)
    _stub_print(ldesk, seen)
    _go(ldesk, f"#/add/orders/{iid}")
    ldesk.evaluate(
        "(id) => { if (!document.querySelector(`#order-${id} article.prop`)) document.querySelector(`#order-${id} [data-act=order-toggle]`)?.click(); }",
        iid)
    ldesk.wait_for_selector(f"#order-{iid} article.prop")
    line = ldesk.locator(f"#order-{iid} article.prop[data-v='{lines[0]['id']}']")
    # the group keeps the primary; the line has a quiet "put in" and the label variant in the menu
    assert ldesk.locator(f"#order-{iid} .btn.pri").count() == 1
    quiet = line.locator(".propacts > .btn").first
    assert quiet.get_attribute("data-act") == "prop-put" and "pri" not in quiet.get_attribute("class").split()
    assert quiet.inner_text().strip() == "Zatwierdź i włóż"
    assert "prop-place-approve" in _menu_acts(ldesk, line)
    ldesk.keyboard.press("Escape")
    _tap(ldesk, quiet)
    assert _wait_seq(ldesk, seen, iid, lines[0]["id"], "approve") == [f"line:{_box_code(server, box)}", "approve"]


def test_stage5_approve_all_says_how_many_go_into_boxes_and_how_many_stay_without(ldesk, server, made):
    """Last in the file: it approves everything that is waiting on this module's server."""
    cells = _kit(server, made, ldesk, "cells")
    whole = _kit(server, made, ldesk, "whole")
    none = _kit(server, made, ldesk, "none")
    seen, _card, _prints = _open(ldesk, cells[1])
    daily = {i["id"] for i in _call(server, "GET", "/api/intake?limit=200")["items"] if i["kind"] != "order"}
    mine = [p for p in _call(server, "GET", "/api/proposals?status=pending&limit=500")["proposals"] if p["item_id"] in daily]
    _tap(ldesk, ldesk.locator("#view [data-act=prop-approve-all]"))
    ldesk.wait_for_selector("#sheet [data-act=prop-approve-all-yes]")
    sheet = ldesk.locator("#sheet").inner_text()
    match = re.search(r"Do pudełek trafi: (\d+), bez miejsca zostanie: (\d+)\. Etykiet przy zatwierdzaniu zbiorczym nie drukujemy", sheet)
    assert match and int(match.group(1)) + int(match.group(2)) == len(mine)
    assert int(match.group(1)) >= 2 and int(match.group(2)) >= 1
    assert _pri_count(ldesk, "#sheet") == [1]
    _tap(ldesk, ldesk.locator("#sheet [data-act=prop-approve-all-yes]"))
    for _ in range(300):
        if _count_approves(seen) >= len({p["item_id"] for p in mine}):
            break
        ldesk.wait_for_timeout(100)
    ldesk.wait_for_timeout(500)
    assert not [s for s in seen if urlparse(s[1]).path == "/api/hub/labels/print"]
    assert _kinds(_seq(seen, *cells[:2])) == ["loc", "approve"]
    assert _kinds(_seq(seen, *whole[:2])) == ["loc", "approve"]
    assert _seq(seen, *none[:2]) == ["approve"]
    assert f"{match.group(1)} do pudełek, {match.group(2)} bez miejsca" in ldesk.locator("#toast").inner_text()
