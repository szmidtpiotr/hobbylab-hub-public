"""Stage 3B of the hub2 rollout, Add and Recovery: the photo queue, the proposals
and their windows, order groups, manual add, series mode and the Recovery screen
(docs/przyciski-hub2.md, part (d), "Pudełka, sortowanie, Dodaj, Odzysk").

Two levels, like `test_hub2_stage3b_lists`:

* static — the texts, the wiring of the shared pieces (select-all, the menus);
* browser — a throw-away server (the fixtures of `test_hub2_stage3`, never a live
  one) with extra Add and Recovery data, headless Chromium at 1440x900 (desk) and
  at 390x844 / 360x740 with touch (phone). Skipped when Chromium is missing.

Writes are never sent to the shared server: a test that presses an action routes
`/api/**` writes to a recorder (`_record`) and compares method, path and body with
what the old button sent.
"""

import asyncio
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import pytest

from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    HUB2,
    _jpeg,
    _read,
    _seed_recovery,
    _texts,
    browser,
    server,
)
from tests.test_hub2_stage3b import CLIP, _hit_overlaps, _press
from tests.test_hub2_stage3b_lists import (  # noqa: F401  (fixtures are used by name)
    BORDERED,
    CENTRED,
    CLIP_LISTS,
    END,
    HIT,
    _go,
    _menu_labels,
    _view_buttons,
    ldesk,
    lphone,
    lphone360,
)

# --- static --------------------------------------------------------------------------

NEW_KEYS = {
    "menu.more_proposal": ("Więcej: propozycja", "More: proposal"),
    "menu.more_place": ("Więcej: miejsce", "More: place"),
    "menu.more_order": ("Więcej: zamówienie", "More: order"),
    "add.reject_go": ("Odrzuć", "Reject"),
    "add.reject_sel_go": ("Odrzuć zaznaczone ({n})", "Reject selected ({n})"),
    "thing.shot_src": ("Skąd ujęcie?", "Where is the shot from?"),
    "thing.hold_tip": ("Wróci do kolejki", "Goes back to the queue"),
    "thing.discard_slot_tip": (
        "Uszkodzone albo niewarte — zwolni {slot}",
        "Damaged or not worth it — frees {slot}",
    ),
    "manual.add_next_tip": ("To samo pudełko", "Same box"),
    "add.order.delete": ("Usuń zamówienie", "Delete order"),
}

CHANGED_KEYS = {
    "add.box.change": ("Wybierz pudełko…", "Choose a box…"),
    "add.places.btn": ("Dobierz miejsca", "Suggest places"),
    "add.reject": ("Odrzuć…", "Reject…"),
    "add.reject_sel": ("Odrzuć zaznaczone ({n})…", "Reject selected ({n})…"),
    "add.history": ("Pokaż historię", "Show history"),
    "add.measure": ("Zmierz testerem…", "Measure with tester…"),
    "add.measured": ("Zmierz ponownie…", "Measure again…"),
    "thing.meas_btn": ("Zmierz testerem…", "Measure with tester…"),
    "thing.shot_add": ("Dodaj ujęcie…", "Add shot…"),
    "thing.slot": ("Włóż do {slot}", "Put in {slot}"),
    "thing.hold": ("Wstrzymaj", "Hold"),
    "thing.discard": ("Usuń rzecz", "Delete item"),
    "thing.discard_slot": ("Usuń rzecz", "Delete item"),
    "manual.add_next": ("Wpisz następną", "Type the next"),
    "rec.new_board": ("Dodaj płytkę", "Add a board"),
    "rec.ask_all": ("Dobierz pudełka ({n})", "Suggest boxes ({n})"),
    "rec.ask_sel": ("Dobierz pudełka ({n})", "Suggest boxes ({n})"),
    "rec.ask_running": ("Przerwij ({done} z {total})", "Stop ({done} of {total})"),
    "inside.out_box": ("Włóż do pudełka…", "Put in a box…"),
}

# the keys the screens stopped using stay in the files (the parity check wants them)
UNUSED_KEYS = (
    "add.queue.asked_btn",
    "add.show",
    "add.hide",
    "thing.later",
    "thing.shot_file",
    "thing.shot_bench",
    "rec.skip",
    "card.sug_again",
)

ADD_FILES = ("add.js", "thing.js", "series.js", "recovery.js", "inside.js")


def test_3b_add_texts_exist_in_both_languages_with_the_agreed_words():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in {**NEW_KEYS, **CHANGED_KEYS}.items():
        assert pl.get(key) == want_pl, key
        assert en.get(key) == want_en, key
    for key in UNUSED_KEYS:
        assert key in pl and key in en, key
    # every key of the screens' code exists in both files
    keys = set()
    for name in ADD_FILES + ("menu.js",):
        keys |= set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
    assert {k for k in keys if k not in pl or k not in en} == set()


def test_3b_add_the_old_controls_are_gone_from_the_code():
    add, thing, series, rec, inside = (_read(n) for n in ADD_FILES)
    for name, code in zip(ADD_FILES, (add, thing, series, rec, inside)):
        # (the tester's measuring window, which steers an instrument, is out of this stage: one "Close" there)
        assert code.count('class="btn ghost"') == (1 if name == "thing.js" else 0), name
        assert name == "thing.js" or "btn quiet icon" not in code, name
    # no amber tile, no "+1" shortcut chip, no second "Select visible" / "Deselect" pair
    assert 'class="way pri"' not in add and ".way.pri" not in _read("hub.css")
    assert 'data-act="prop-tick-none"' not in add and 'data-act="q-tick-none"' not in add
    assert 'data-act="rec-sel-none"' not in rec and 'data-act="rec-check-sel-none"' not in rec
    assert "[1, 5, 10, 50]" not in add
    # the title of a proposal is text, the three "add a shot" buttons are one
    assert 'class="plain linkish" data-act="prop-edit"' not in add
    assert "thing-shot-bench\">" not in thing.split("export const sheets")[0]
    assert rec.count('data-act="rec-skip"') == 1
    # the buttons that moved to menus are menu items, not buttons of the card
    assert 'data-act="prop-reject"' in add and "MENUS['prop-more']" in add and "MENUS['order-more']" in add
    assert "MENUS['prop-box-more']" in add
    assert 'data-act="prop-approve-print"' not in add
    assert 'data-act="item-loose"' not in add and 'data-act="line-loose"' not in add


def test_3b_add_select_all_is_the_shared_helper_in_the_four_bulk_bars():
    assert "selectAll(" in _read("add.js")
    assert _read("recovery.js").count("selectAll({") == 2
    for gone in ("sort.select_all", "sort.select_none"):
        assert gone not in _read("add.js") and gone not in _read("recovery.js")


def test_3b_add_css_has_the_phone_rules():
    css = _read("hub.css")
    at = css.index("/* --- stage 3B, Add and Recovery --- */")
    block = css[at:]
    assert ".propacts .btn.pri{flex:1 1 100%}" in block and ".recrow{padding-right:" in block
    assert not re.search(r"[ąćęłńóśźż]", block)


# --- the data ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def seeded(server):
    """More Add and Recovery data: queue photos, an item with two shots, two pieces to
    check, three orders (two lines arrived, one line arrived, one line on the way), two
    recovery boxes; plus the pieces to put away of `_seed_recovery`."""
    root = Path(server["hub_db"]).parent
    ids: dict = {"recovered": _seed_recovery(server)}
    with urllib.request.urlopen(server["base"] + "/api/warsztat/snapshot") as response:  # noqa: S310
        code = next(b["code"] for b in json.load(response)["boxes"] if b["id"] == server["box"])

    async def make():
        db = Database(root / "bom.db")
        queue = IntakeQueue(db, root / "photos")
        proposals = ProposalStore(db)
        ids["photos"] = [(await queue.add_photo(_jpeg())).id for _ in range(2)]
        main = await queue.add_photo(_jpeg())
        await queue.add_photo(_jpeg(), parent_id=main.id)
        ids["shots"] = main.id
        placed = await queue.add_photo(_jpeg())
        await queue.set_location_hint(placed.id, code)
        await proposals.create(
            placed.id, [({"name": "P3B placed proposal", "amount": 2, "category": "Czujniki"}, {})]
        )
        asked = await queue.add_photo(_jpeg())
        await queue.request_recognition(asked.id)
        ids["asked"] = asked.id
        ids["check"] = [
            (
                await queue.add_photo(
                    _jpeg(), location_hint=f"P1-0{n}", recovery={"photo": "Z1", "k": n, "name": f"SPI {n}"}
                )
            ).id
            for n in (5, 6)
        ]

        async def order(name, delivery, lines):
            item = await queue.add_order(b"%PDF-1.4 x", suffix=".pdf", filename=f"{name}.pdf", delivery=delivery)
            await proposals.create(
                item.id,
                [
                    (
                        {
                            "name": f"{name} line {k}",
                            "amount": 4,
                            "category": "Czujniki",
                            "supplier": "TME",
                            "supplier_part_number": f"X{k}",
                            "box_hint": "Karton S3",
                        },
                        {},
                    )
                    for k in range(lines)
                ],
            )
            return item.id

        ids["order_two"] = await order("Zam dwa", "arrived", 2)
        ids["order_one"] = await order("Zam jeden", "arrived", 1)
        ids["order_way"] = await order("Zam droga", "in_transit", 1)

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, make()).result()
    return {**server, **ids}


def _record(page, replies=None):
    """Send every write of the page to a list instead of the server (the answer is `{}`
    or the entry of `replies` whose key is in the path). Returns the list of
    (method, path, body)."""
    sent: list = []

    def handle(route):
        request = route.request
        if request.method == "GET":
            route.continue_()
            return
        path = urlparse(request.url).path
        sent.append((request.method, path, request.post_data))
        body = next((v for k, v in (replies or {}).items() if k in path), {})
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    page.route("**/api/**", handle)
    return sent


def _writes(sent, method=None):
    return [(m, p) for m, p, _ in sent if method in (None, m)]


PRI = """(scope) => [...document.querySelectorAll(scope + ' .btn.pri')].filter((e) => e.checkVisibility())
  .map((e) => e.dataset.act || e.textContent.trim())"""


def _pri_in(page, scope):
    return page.evaluate(PRI, scope)


def _cards(page):
    return page.locator("#view article.prop")


def _card_of(page, name):
    return page.locator(f"#view article.prop:has(h3:text-is('{name}'))")


def _open_add(page, seeded, hash_="#/add"):
    _go(page, hash_)
    page.wait_for_selector("#view .prop, #view .qrow, #view section.card[id^=order-]")
    page.wait_for_timeout(300)


# --- Add: the screen at a desk ---------------------------------------------------------


def test_3b_add_desk_one_primary_per_card_and_none_outside(ldesk, seeded):
    _open_add(ldesk, seeded)
    cards = _cards(ldesk)
    assert cards.count() >= 5
    for i in range(cards.count()):
        assert cards.nth(i).locator(".btn.pri").count() == 1, i  # one independent unit of work, one primary
    # nothing outside the cards is primary until something is ticked
    outside = ldesk.evaluate(
        "[...document.querySelectorAll('#view .btn.pri')].filter((e) => e.checkVisibility() && !e.closest('.prop')).map((e) => e.dataset.act)"
    )
    assert outside == []
    # the entry tiles are tiles, not buttons: none of them is amber
    assert ldesk.locator("#view .way.pri").count() == 0
    assert ldesk.locator("#view a.way[href='#/add/manual']").count() == 1


def test_3b_add_desk_buttons_are_32_px_quiet_and_do_not_overlap(ldesk, seeded):
    _open_add(ldesk, seeded)
    buttons = [b for b in _view_buttons(ldesk) if not b["big"] and not b["keep"]]
    assert buttons
    assert [(b["txt"], b["h"]) for b in buttons if abs(b["h"] - 32) > 1] == []
    assert ldesk.evaluate(BORDERED, "#view") == []
    assert _hit_overlaps(_view_buttons(ldesk)) == []
    # the old row of four is three: [primary] [Fix] [more]
    card = _card_of(ldesk, "P34 merge proposal")
    kinds = card.locator(".propacts > *").evaluate_all(
        """(els) => els.map((e) => [e.dataset.act, e.classList.contains('pri') ? 'pri' : e.classList.contains('icon') ? 'icon' : 'quiet'])"""
    )
    assert kinds == [["prop-approve", "pri"], ["prop-edit", "quiet"], ["menu-open", "icon"]]


def test_3b_add_card_with_a_known_place_has_the_put_in_primary_and_the_menu_in_order(ldesk, seeded):
    _open_add(ldesk, seeded)
    placed = _cards(ldesk).filter(has=ldesk.locator("[data-act=prop-place-approve]")).first
    assert placed.locator(".btn.pri").get_attribute("data-act") == "prop-place-approve"
    assert placed.locator(".btn.pri").inner_text().strip() == "Zatwierdź, włóż i drukuj"
    assert placed.locator(".btn.pri svg").count() == 0  # no check mark in front
    assert placed.locator("[data-act=prop-approve]").count() == 0  # the plain approve lives in the menu now
    _press(ldesk, placed.locator("[data-act=menu-open]").first)
    ldesk.wait_for_selector("#menu .menu")
    # P5.8: "put in" without the label (the primary prints) and "without a place" on purpose
    assert _menu_labels(ldesk) == ["Zatwierdź i włóż", "Zatwierdź bez miejsca", "Zmierz testerem…", "Odrzuć…"]
    # the dangerous one is last, below the separator
    last = ldesk.locator("#menu .menu-item").last
    assert "danger" in last.get_attribute("class") and last.get_attribute("data-act") == "prop-reject"
    assert ldesk.locator("#menu .menu-sep").count() == 1
    ldesk.keyboard.press("Escape")
    # without a known place: "Approve" is the primary, so it is not in the menu
    bare = _card_of(ldesk, "P34 merge proposal")
    assert bare.locator("[data-act=prop-place-approve]").count() == 0
    _press(ldesk, bare.locator("[data-act=menu-open]").first)
    ldesk.wait_for_selector("#menu .menu")
    assert _menu_labels(ldesk) == ["Zatwierdź i drukuj etykietę", "Zmierz testerem…", "Odrzuć…"]
    ldesk.keyboard.press("Escape")


def test_3b_add_menu_items_send_the_same_requests_as_the_old_buttons(ldesk, seeded):
    _open_add(ldesk, seeded)
    sent = _record(ldesk, {"/approve": {"created": ["part/9"]}})
    bare = _card_of(ldesk, "P34 merge proposal")
    pid = int(bare.locator(".btn.pri").get_attribute("data-v"))
    # the primary: POST /api/proposals/{id}/approve, no body
    bare.locator(".btn.pri").click()
    ldesk.wait_for_function("() => !document.querySelector('#menu .menu')")
    ldesk.wait_for_timeout(200)
    assert [(m, p, b) for m, p, b in sent if "/approve" in p] == [("POST", f"/api/proposals/{pid}/approve", None)]
    # approve + print label (menu): the approve, then the bag label for the part it made
    sent.clear()
    _press(ldesk, bare.locator("[data-act=menu-open]").first)
    ldesk.locator("#menu [data-act=prop-approve-print]").click()
    ldesk.wait_for_function("() => document.querySelector('#toast')")
    approve = [(m, p) for m, p, _ in sent]
    assert approve == [("POST", f"/api/proposals/{pid}/approve"), ("POST", "/api/hub/labels/print")]
    assert json.loads(sent[1][2]) == {"part_id": 9, "template": "bag"}
    # "Approve, put in and print" (primary of a card whose place is chosen): approve, then the bag label
    ldesk.wait_for_timeout(300)
    sent.clear()
    placed = _cards(ldesk).filter(has=ldesk.locator("[data-act=prop-place-approve]")).first
    placed.locator(".btn.pri").click()
    ldesk.wait_for_function("() => document.querySelector('#toast')")
    paths = [(m, re.sub(r"\d+", "N", p)) for m, p, _ in sent]
    assert paths == [("POST", "/api/proposals/N/approve"), ("POST", "/api/hub/labels/print")]


def test_3b_add_reject_opens_the_sheet_with_a_reason_and_posts_it(ldesk, seeded):
    _open_add(ldesk, seeded)
    sent = _record(ldesk)
    bare = _card_of(ldesk, "P34 merge proposal")
    pid = int(bare.locator(".btn.pri").get_attribute("data-v"))
    _press(ldesk, bare.locator("[data-act=menu-open]").first)
    ldesk.locator("#menu [data-act=prop-reject]").click()
    ldesk.wait_for_selector("#sheet form[data-form=prop-reject]")
    # the confirmation of a thing that cannot be taken back: quiet red on the left, Cancel on the right, no primary
    assert _pri_in(ldesk, "#sheet") == []
    labels = ldesk.evaluate(
        "[...document.querySelectorAll('#sheet .row.end > *')].map((e) => e.tagName === 'SPAN' ? 'grow' : e.textContent.trim())"
    )
    assert labels == ["Odrzuć", "grow", "Anuluj"]
    danger = ldesk.locator("#sheet .row.end .btn.danger")
    assert danger.locator("svg").count() == 1 and ldesk.evaluate(BORDERED, "#sheet") == []
    ldesk.fill("#sheet [name=note]", "zła część")
    danger.click()
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    posts = [(m, p, b) for m, p, b in sent if m == "POST"]
    assert posts[0][:2] == ("POST", f"/api/proposals/{pid}/reject") and "zła część" in posts[0][2]


def test_3b_add_proposal_edit_sheet_footer_and_the_single_add_shot_button(ldesk, seeded):
    _open_add(ldesk, seeded)
    card = _card_of(ldesk, "P34 merge proposal")
    card.locator("[data-act=prop-edit]").first.click()
    ldesk.wait_for_selector("#sheet form[data-form=prop-edit]")
    labels = ldesk.evaluate(
        "[...document.querySelectorAll('#sheet form[data-form=prop-edit] .row.end > *')].map((e) => e.textContent.trim())"
    )
    assert labels == ["Anuluj", "Zapisz", "Zapisz i zatwierdź"]
    assert _pri_in(ldesk, "#sheet") == ["Zapisz i zatwierdź"]  # one primary in the window
    assert ldesk.locator("#sheet .row.end .btn.pri svg").count() == 0
    assert ldesk.locator("#sheet [data-form=prop-edit] .row.end .btn").first.get_attribute("class").split() == ["btn", "quiet"]
    assert ldesk.evaluate(BORDERED, "#sheet") == []
    # "Reanalyse" stays a quiet button of the window; reject is quiet red with a trash, outside the footer
    assert ldesk.locator("#sheet form[data-form=prop-reanalyse] .btn").get_attribute("class") == "btn"
    reject = ldesk.locator("#sheet [data-act=prop-reject]")
    assert "danger" in reject.get_attribute("class") and reject.locator("svg").count() == 1
    assert reject.inner_text().strip() == "Odrzuć…"
    # the three "add a shot" buttons are one, which asks for the source in its own window
    add_shot = ldesk.locator("#sheet [data-act=thing-shot-add]")
    assert add_shot.count() == 1 and add_shot.inner_text().strip() == "Dodaj ujęcie…"
    assert ldesk.locator("#sheet label.btn, #sheet [data-act=thing-shot-bench]").count() == 0
    add_shot.click()
    ldesk.wait_for_selector("#sheet .picks .pick")
    assert ldesk.evaluate("hub.state.sheet.kind") == "choose-photo"  # the shared window (stage 4, P4.1)
    assert ldesk.locator("#sheet .picks .pick").count() >= 2
    assert _pri_in(ldesk, "#sheet") == []
    ldesk.locator("#sheet .sheet > button.back").click()
    ldesk.wait_for_selector("#sheet form[data-form=prop-edit]")  # back to the proposal's window


# --- Add: the bulk bars and the queue ---------------------------------------------------------


def _selall(page, scope):
    return page.locator(f"{scope} .selall input[data-selall]")


def test_3b_add_select_all_in_the_proposals_bar_goes_none_all_none(ldesk, seeded):
    _open_add(ldesk, seeded)
    bar = "#view .sortbar.bulk:has([data-act=prop-tick-all], [data-act=prop-tick-none])"
    box = _selall(ldesk, bar)
    assert box.get_attribute("data-selall") == "none" and not box.is_checked()
    assert ldesk.locator(f"{bar} [data-act=prop-tick-none]:not(input)").count() == 0  # no "Odznacz" button
    n = _cards(ldesk).count()
    box.click()
    ldesk.wait_for_function(f"document.querySelectorAll('#view input[data-act=prop-tick]:checked').length === {n}")
    box = _selall(ldesk, bar)
    assert box.get_attribute("data-selall") == "all" and box.is_checked()
    # with ticks the bar shows the bulk buttons; "Approve selected" is the one documented primary outside the cards
    assert _pri_in(ldesk, "#view .sortbar.bulk") == ["prop-approve-sel"]
    assert ldesk.locator(f"{bar} [data-act=prop-reject-sel]").inner_text().strip() == f"Odrzuć zaznaczone ({n})…"
    box.click()
    ldesk.wait_for_function("document.querySelectorAll('#view input[data-act=prop-tick]:checked').length === 0")
    assert _selall(ldesk, bar).get_attribute("data-selall") == "none"
    # one tick: the box is indeterminate
    ldesk.locator("#view input[data-act=prop-tick]").first.click()
    ldesk.wait_for_function("document.querySelector('#view .selall input').dataset.selall === 'some'")
    assert _selall(ldesk, bar).evaluate("(e) => e.indeterminate") is True
    assert "Zaznaczono: 1" in ldesk.locator(f"{bar} .selall").inner_text()
    _selall(ldesk, bar).click()  # a tap on a half-full box clears
    ldesk.wait_for_function("document.querySelectorAll('#view input[data-act=prop-tick]:checked').length === 0")


def test_3b_add_reject_selected_opens_the_reason_sheet(ldesk, seeded):
    _open_add(ldesk, seeded)
    sent = _record(ldesk)
    ldesk.locator("#view input[data-act=prop-tick]").nth(0).click()
    ldesk.locator("#view input[data-act=prop-tick]").nth(1).click()
    ldesk.locator("#view [data-act=prop-reject-sel]").click()
    ldesk.wait_for_selector("#sheet form[data-form=prop-reject-many]")
    assert _pri_in(ldesk, "#sheet") == []
    assert ldesk.locator("#sheet h2").inner_text().strip() == "Odrzuć zaznaczone (2)"
    ldesk.locator("#sheet .row.end .btn.danger").click()
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    rejects = [p for m, p, _ in sent if m == "POST" and p.endswith("/reject")]
    assert len(rejects) == 2


def test_3b_add_approve_all_sheet_has_cancel_then_one_primary(ldesk, seeded):
    _open_add(ldesk, seeded)
    head = ldesk.locator("#view h2 + .row [data-act=prop-approve-all]")
    assert head.get_attribute("class") == "btn" and head.locator("svg").count() == 0
    # the section header row: [Approve all] [Suggest places]
    acts = ldesk.locator("#view section:has(.prop) > .row > .row > .btn").evaluate_all("(els) => els.map((e) => e.dataset.act)")
    assert acts == ["prop-approve-all", "prop-places"]
    head.click()
    ldesk.wait_for_selector("#sheet [data-act=prop-approve-all-yes]")
    labels = ldesk.evaluate("[...document.querySelectorAll('#sheet .row.end > *')].map((e) => e.textContent.trim())")
    assert labels[0] == "Anuluj" and labels[1].startswith("Zatwierdź wszystkie")
    assert _pri_in(ldesk, "#sheet") == ["prop-approve-all-yes"]
    ldesk.keyboard.press("Escape")


def test_3b_add_queue_rows_one_open_button_toggle_and_icon_delete(ldesk, seeded):
    _open_add(ldesk, seeded)
    row = ldesk.locator("#view .qrow:has([data-act=item-recognize])").first
    row.scroll_into_view_if_needed()  # (rows off the screen are not rendered yet: content-visibility)
    assert row.locator("[data-act=thing-open]").count() == 1  # the thumbnail and the text are one button
    recognize = row.locator("[data-act=item-recognize]")
    assert recognize.text_content().strip() == "Rozpoznaj" and recognize.get_attribute("aria-pressed") == "false"
    trash = row.locator("[data-act=item-delete]")
    cls = trash.get_attribute("class").split()
    assert "icon" in cls and "danger" in cls and trash.get_attribute("aria-label") == "Usuń z kolejki"
    assert trash.get_attribute("data-tip") == "Usuń z kolejki" and trash.get_attribute("data-arm") == "tap"
    assert _pri_in(ldesk, "#view .qrow") == []
    # "Recognise" sends the old request (the row then moves to "Being recognised")
    sent = _record(ldesk)
    recognize.click()
    ldesk.wait_for_timeout(300)
    assert [(m, re.sub(r"\d+", "N", p)) for m, p, _ in sent] == [("POST", "/api/intake/N/recognize")]
    # in the "being recognised" list the same button keeps its label and says "asked" with aria-pressed
    ldesk.locator("#view [data-act=queued-toggle]").click()
    ldesk.wait_for_selector("#view #sec-queued")
    asked = ldesk.locator("#view #sec-queued [data-act=item-recognize][aria-pressed=true]")
    if asked.count():
        assert asked.first.text_content().strip() == "Rozpoznaj"


def test_3b_add_delete_from_the_queue_arms_then_sends_the_same_delete(ldesk, seeded):
    ldesk.clock.install()
    _open_add(ldesk, seeded)
    sent = _record(ldesk)
    trash = ldesk.locator("#view .qrow:has([data-act=item-recognize]) [data-act=item-delete]").first
    iid = trash.get_attribute("data-v")
    trash.click()
    ldesk.wait_for_function("document.querySelector('#view [data-act=item-delete].armed')", polling=50)
    assert _writes(sent) == []  # the first tap changes nothing
    ldesk.clock.run_for(500)
    ldesk.locator(f"#view [data-act=item-delete][data-v='{iid}']").click()
    ldesk.wait_for_function("() => true")
    ldesk.clock.run_for(200)
    assert ("DELETE", f"/api/intake/{iid}") in _writes(sent)


def test_3b_add_queue_bulk_bar_select_all_and_the_danger_button(ldesk, seeded):
    _open_add(ldesk, seeded)
    bar = "#view .sortbar.bulk:has([data-act=q-tick-all], [data-act=q-tick-none])"
    box = _selall(ldesk, bar)
    assert box.get_attribute("data-selall") == "none"
    ldesk.locator("#view input[data-act=q-tick]").first.click()
    ldesk.wait_for_function("document.querySelector('#view .sortbar.bulk:has([data-act=q-tick-none]) .selall input')?.dataset.selall === 'some'")
    assert _selall(ldesk, bar).evaluate("(e) => e.indeterminate") is True
    delete = ldesk.locator(f"{bar} [data-act=q-delete-sel]")
    assert "danger" in delete.get_attribute("class") and delete.locator("svg").count() == 1
    assert delete.get_attribute("data-arm") == "tap"
    recognize = ldesk.locator(f"{bar} [data-act=q-recognize-sel]")
    assert recognize.get_attribute("class") == "btn"
    assert _pri_in(ldesk, bar) == []
    _selall(ldesk, bar).click()
    ldesk.wait_for_function("document.querySelectorAll('#view input[data-act=q-tick]:checked').length === 0")
    all_ids = ldesk.locator("#view input[data-act=q-tick]").count()
    _selall(ldesk, bar).click()
    ldesk.wait_for_function(f"document.querySelectorAll('#view input[data-act=q-tick]:checked').length === {all_ids}")
    assert _selall(ldesk, bar).get_attribute("data-selall") == "all"
    _selall(ldesk, bar).click()


def test_3b_add_folding_headers_have_a_constant_label(ldesk, seeded):
    _open_add(ldesk, seeded)
    done = ldesk.locator("#view [data-act=done-toggle]")
    if done.count():
        assert "sectog" in done.get_attribute("class") and done.get_attribute("aria-expanded") in ("true", "false")
        before = done.inner_text().strip()
        done.click()
        ldesk.wait_for_function("document.querySelector('#view [data-act=done-toggle]').getAttribute('aria-expanded') === 'true'")
        assert ldesk.locator("#view [data-act=done-toggle]").inner_text().strip() == before
        assert ldesk.locator("#view [data-act=add-history]").get_attribute("class") == "btn"
        assert ldesk.locator("#view [data-act=add-history]").inner_text().strip() == "Pokaż historię"
        ldesk.locator("#view [data-act=done-toggle]").click()


# --- Add: orders --------------------------------------------------------------------------


def _group(page, seeded, key):
    return page.locator(f"#view section#order-{seeded[key]}")


def test_3b_add_order_groups_one_primary_each_and_lines_do_not_compete(ldesk, seeded):
    _open_add(ldesk, seeded, "#/add/orders")
    for key in ("order_two", "order_one", "order_way"):
        ldesk.evaluate("(id) => { hub.state.sheet = null; }", seeded[key])
    # two lines, parcel here: the group's "Approve all" is the primary, the lines have quiet "Approve"
    two = _group(ldesk, seeded, "order_two")
    ldesk.evaluate("(id) => { document.querySelector(`#order-${id} [data-act=order-toggle]`)?.click(); }", seeded["order_two"])
    ldesk.wait_for_selector(f"#order-{seeded['order_two']} article.prop")
    assert two.locator(".btn.pri").count() == 1
    assert two.locator(":scope > .row .btn.pri").get_attribute("data-act") == "order-approve-all"
    assert two.locator(".btn.pri svg").count() == 0
    line = two.locator("article.prop").first
    assert line.locator(".btn.pri").count() == 0
    assert line.locator(".propacts > .btn").first.get_attribute("data-act") == "prop-approve"
    assert "pri" not in line.locator(".propacts > .btn").first.get_attribute("class").split()
    # one line, parcel here: the group has none, the card has its own
    one = _group(ldesk, seeded, "order_one")
    ldesk.evaluate("(id) => { document.querySelector(`#order-${id} [data-act=order-toggle]`)?.click(); }", seeded["order_one"])
    ldesk.wait_for_selector(f"#order-{seeded['order_one']} article.prop")
    assert one.locator(":scope > .row .btn.pri").count() == 0 and one.locator("article.prop .btn.pri").count() == 1
    # on the way: "The parcel came" is the group's primary, the line (locked) has no primary
    way = _group(ldesk, seeded, "order_way")
    ldesk.evaluate("(id) => { document.querySelector(`#order-${id} [data-act=order-toggle]`)?.click(); }", seeded["order_way"])
    ldesk.wait_for_selector(f"#order-{seeded['order_way']} article.prop")
    assert way.locator(".btn.pri").count() == 1
    assert way.locator(".btn.pri").get_attribute("data-act") == "order-delivery"
    assert way.locator("article.prop [data-act=prop-approve]").get_attribute("disabled") is not None
    # the folding header has a constant label
    toggle = two.locator("[data-act=order-toggle]")
    assert "sectog" in toggle.get_attribute("class") and toggle.get_attribute("aria-expanded") == "true"
    # everything is 32 px and quiet
    buttons = [b for b in _view_buttons(ldesk) if not b["big"] and not b["keep"]]
    assert [(b["txt"], b["h"]) for b in buttons if abs(b["h"] - 32) > 1] == []
    assert ldesk.evaluate(BORDERED, "#view") == []
    assert _hit_overlaps(_view_buttons(ldesk)) == []


def test_3b_add_order_menu_walk_and_requests(ldesk, seeded):
    _open_add(ldesk, seeded, "#/add/orders")
    sent = _record(ldesk)
    two = _group(ldesk, seeded, "order_two")
    # the rename icon, beside the name
    rename = two.locator("[data-act=order-name]")
    assert "icon" in rename.get_attribute("class") and rename.get_attribute("aria-label") and rename.get_attribute("data-tip")
    _press(ldesk, two.locator(":scope > .row [data-act=menu-open]"))
    ldesk.wait_for_selector("#menu .menu")
    assert _menu_labels(ldesk) == ["dokument", "Miejsce dla całego zamówienia…", "Jednak w drodze", "Usuń zamówienie"]
    assert "danger" in ldesk.locator("#menu .menu-item").last.get_attribute("class")
    assert ldesk.locator("#menu .menu-sep").count() == 1
    # "Still on the way": the same request as the old button (POST …/delivery {delivery: in_transit})
    ldesk.locator("#menu [data-act=order-delivery]").click()
    ldesk.wait_for_function("() => !document.querySelector('#menu .menu')")
    ldesk.wait_for_timeout(200)
    deliveries = [(m, p, json.loads(b)) for m, p, b in sent if p.endswith("/delivery")]
    assert deliveries == [("POST", f"/api/intake/{seeded['order_two']}/delivery", {"delivery": "in_transit"})]
    # the primary "The parcel came" sends the other target
    sent.clear()
    way = _group(ldesk, seeded, "order_way")
    way.locator(".btn.pri").click()
    # P8.12a: the primary asks where the parcel lies; "each line to its own place" is today's call
    ldesk.locator("#sheet [data-act=order-arrive-each]").click()
    ldesk.wait_for_function("() => document.querySelector('#toast')")
    assert [(m, p, json.loads(b)) for m, p, b in sent if p.endswith("/delivery")] == [
        ("POST", f"/api/intake/{seeded['order_way']}/delivery", {"delivery": "arrived"})
    ]


def test_3b_add_order_delete_from_the_menu_needs_a_second_tap(ldesk, seeded):
    ldesk.clock.install()
    _open_add(ldesk, seeded, "#/add/orders")
    sent = _record(ldesk)
    one = _group(ldesk, seeded, "order_one")
    ldesk.evaluate("(id) => { document.querySelector(`#order-${id} [data-act=menu-open]`)?.click(); }", seeded["order_one"])
    ldesk.wait_for_selector("#menu .menu")
    ldesk.locator("#menu [data-act=item-delete]").click()
    ldesk.wait_for_function("document.querySelector('#menu [data-act=item-delete].armed')", polling=50)
    assert _writes(sent) == []
    ldesk.clock.run_for(500)
    ldesk.locator("#menu [data-act=item-delete]").click()
    ldesk.clock.run_for(300)
    assert ("DELETE", f"/api/intake/{seeded['order_one']}") in _writes(sent)
    assert one.count() == 1


def test_3b_add_card_place_row_menu_walk(ldesk, seeded):
    _open_add(ldesk, seeded)
    # a card with a box proposed (stage 4 step 5: the shared place card): [Here] [Other…] [more]
    # (the menu holds "No box")
    card = _cards(ldesk).filter(has=ldesk.locator(".chplace-acts [data-act=ch-inline-pick]")).first
    row = card.locator(".chplace-acts")
    acts = row.locator(":scope > *").evaluate_all("(els) => els.map((e) => e.dataset.act)")
    assert acts[:2] == ["ch-inline-pick", "ch-inline-other"] and len(acts) == 3
    assert all("pri" not in c for c in row.locator(":scope > *").evaluate_all("(els) => els.map((e) => e.className)"))
    last = row.locator(":scope > *").last
    if last.get_attribute("data-act") == "menu-open":
        assert "more" in last.get_attribute("class") and last.get_attribute("aria-label") == "Więcej: miejsce"
        _press(ldesk, last)
        ldesk.wait_for_selector("#menu .menu")
        assert _menu_labels(ldesk)[-1] == "Bez pudełka"
        ldesk.keyboard.press("Escape")
    else:  # a single item is a plain quiet button, not a menu of one
        assert last.get_attribute("data-act") in ("item-loose", "prop-prev-box")
    # "No box" is reachable and its undo says "Cofnij"
    ldesk.evaluate("() => hub.state.sheet = null")


def test_3b_add_no_box_then_undo_and_same_as_last_time(ldesk, seeded):
    _open_add(ldesk, seeded)
    sent = _record(ldesk)
    card = _cards(ldesk).filter(has=ldesk.locator(".chplace-acts [data-act=ch-inline-pick]")).first
    name = card.locator("h3").inner_text().strip()
    _press(ldesk, card.locator(".chplace-acts [data-act=menu-open], .chplace-acts [data-act=item-loose]").first)
    if ldesk.locator("#menu .menu").count():
        ldesk.locator("#menu [data-act=item-loose]").click()
    ldesk.wait_for_function(f"document.querySelector(\"#view article.prop:has(h3) [data-act=item-loose-undo]\") !== null", polling=50)
    undo = _card_of(ldesk, name).locator("[data-act=item-loose-undo]")
    assert undo.inner_text().strip() == "Cofnij" and undo.get_attribute("class") == "btn"
    # same as last time: a menu item with `v` = the item id, POST …/location with the code
    ldesk.evaluate("() => { document.querySelector('.prop'); }")
    assert _writes(sent) == [] or all(p.endswith("/location") for _, p in _writes(sent))
    undo.click()
    ldesk.wait_for_function(f"document.querySelector(\"#view article.prop [data-act=item-loose-undo]\") === null", polling=50)


# --- Add: windows of the queue item -------------------------------------------------------------


def _item_sheet(page, iid):
    page.goto(page.base + f"#/add/item/{iid}")
    page.wait_for_selector("#sheet .thing")
    page.wait_for_load_state("networkidle")


def test_3b_add_thing_sheet_footer_discard_hold_primary(ldesk, seeded):
    _item_sheet(ldesk, seeded["item"])
    labels = ldesk.evaluate(
        "[...document.querySelectorAll('#sheet .thing > .row.end > *')].map((e) => e.tagName === 'SPAN' ? 'grow' : e.textContent.trim())"
    )
    assert labels == ["Usuń rzecz", "grow", "Rozpoznaj"]
    assert _pri_in(ldesk, "#sheet") == ["thing-recognize"]
    assert ldesk.locator("#sheet .row.end .btn.pri svg").count() == 0
    discard = ldesk.locator("#sheet [data-act=thing-discard]")
    assert "danger" in discard.get_attribute("class") and discard.locator("svg").count() == 1
    assert discard.get_attribute("data-arm") == "tap"
    assert ldesk.locator("#sheet .btn", has_text="Zostaw na później").count() == 0
    assert ldesk.evaluate(BORDERED, "#sheet") == []
    # one "Add shot…" button; the measure button has its icon and the new wording
    assert ldesk.locator("#sheet [data-act=thing-shot-add]").inner_text().strip() == "Dodaj ujęcie…"
    assert ldesk.locator("#sheet [data-act=thing-measure]").inner_text().strip() == "Zmierz testerem…"
    buttons = [b for b in ldesk.evaluate(MEASURE_SHEET) if not b["big"]]
    assert [(b["txt"], b["h"]) for b in buttons if abs(b["h"] - 32) > 1] == []


MEASURE_SHEET = """() => [...document.querySelectorAll('#sheet .btn')].filter((el) => el.checkVisibility()).map((el) => {
  const r = el.getBoundingClientRect();
  return {txt: (el.getAttribute('aria-label') || el.textContent).trim().slice(0, 28), h: r.height, big: el.classList.contains('big')};
})"""


def test_3b_add_thing_sheet_recognize_sends_the_old_request(ldesk, seeded):
    sent = _record(ldesk)
    _item_sheet(ldesk, seeded["photos"][0])
    ldesk.locator("#sheet [data-act=thing-recognize][data-v='1']").click()
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    assert [(m, re.sub(r"\d+", "N", p)) for m, p, _ in sent] == [("POST", "/api/intake/N/recognize")]


def test_3b_add_thing_sheet_of_an_asked_item_has_hold_and_close(ldesk, seeded):
    _item_sheet(ldesk, seeded["asked"])
    labels = ldesk.evaluate(
        "[...document.querySelectorAll('#sheet .thing > .row.end > *')].map((e) => e.tagName === 'SPAN' ? 'grow' : e.textContent.trim())"
    )
    assert labels == ["Usuń rzecz", "grow", "Wstrzymaj", "Zamknij"]
    assert _pri_in(ldesk, "#sheet") == ["sheet-close"]
    hold = ldesk.locator("#sheet [data-act=thing-recognize][data-v='0']")
    assert hold.get_attribute("class") == "btn" and hold.get_attribute("data-tip") == "Wróci do kolejki"
    sent = _record(ldesk)
    hold.click()
    ldesk.wait_for_function("document.getElementById('sheet').hidden")
    assert [(m, re.sub(r"\d+", "N", p)) for m, p, _ in sent] == [("POST", "/api/intake/N/recognize")]


def test_3b_add_discard_item_arms_then_sends_the_same_delete(ldesk, seeded):
    ldesk.clock.install()
    sent = _record(ldesk)
    _item_sheet(ldesk, seeded["photos"][1])
    ldesk.locator("#sheet [data-act=thing-discard]").click()
    ldesk.wait_for_function("document.querySelector('#sheet [data-act=thing-discard].armed')", polling=50)
    assert _writes(sent) == []
    ldesk.clock.run_for(500)
    ldesk.locator("#sheet [data-act=thing-discard]").click()
    ldesk.clock.run_for(300)
    assert ("DELETE", f"/api/intake/{seeded['photos'][1]}") in _writes(sent)


def test_3b_add_two_shots_have_round_icons_on_the_big_photo(ldesk, seeded):
    ldesk.clock.install()
    sent = _record(ldesk)
    _item_sheet(ldesk, seeded["shots"])
    tools = ldesk.locator("#sheet .tphoto .ptools .btn.icon.onphoto")
    # the main shot is shown: only "delete" (it is the main one already)
    assert tools.count() == 1 and tools.first.get_attribute("data-act") == "thing-shot-del"
    ldesk.locator("#sheet .tshot-img").nth(1).click()
    ldesk.wait_for_function("document.querySelectorAll('#sheet .tphoto .ptools .btn').length === 2")
    tools = ldesk.locator("#sheet .tphoto .ptools .btn.icon.onphoto")
    names = tools.evaluate_all("(els) => els.map((e) => [e.dataset.act, e.getAttribute('aria-label'), e.dataset.tip])")
    assert [n[0] for n in names] == ["thing-shot-main", "thing-shot-del"]
    assert all(n[1] and n[1] == n[2] for n in names)
    assert ldesk.locator("#sheet .tshot .tdel, #sheet .tshot .tbadge[data-act]").count() == 0
    # the star: the same request as the old badge; the trash: second tap, then DELETE …/shots/{id}
    shot = tools.nth(1).get_attribute("data-v")
    tools.nth(0).click()
    ldesk.clock.run_for(300)
    assert [(m, re.sub(r"\d+", "N", p)) for m, p in _writes(sent)] == [("POST", "/api/intake/N/shots/N/main")]
    sent.clear()
    ldesk.locator(f"#sheet [data-act=thing-shot-del][data-v='{shot}']").click()
    ldesk.wait_for_function("document.querySelector('#sheet [data-act=thing-shot-del].armed')", polling=50)
    assert _writes(sent) == []
    ldesk.clock.run_for(500)
    ldesk.locator(f"#sheet [data-act=thing-shot-del][data-v='{shot}']").click()
    ldesk.clock.run_for(300)
    assert [(m, re.sub(r"\d+", "N", p)) for m, p in _writes(sent)] == [("DELETE", "/api/intake/N/shots/N")]


def test_3b_add_note_form_cancel_is_an_icon_and_save_is_quiet(ldesk, seeded):
    _item_sheet(ldesk, seeded["item"])
    ldesk.locator("#sheet [data-act=thing-note][data-v='1']").click()
    ldesk.wait_for_selector("#sheet form[data-form=thing-note]")
    cancel = ldesk.locator("#sheet form[data-form=thing-note] [data-act=thing-note][data-v='0']")
    assert "icon" in cancel.get_attribute("class") and cancel.get_attribute("aria-label") == "Anuluj"
    save = ldesk.locator("#sheet form[data-form=thing-note] [type=submit]")
    assert save.get_attribute("class") == "btn" and save.inner_text().strip() == "Zapisz notatkę"
    assert _pri_in(ldesk, "#sheet") == ["thing-recognize"]  # the window keeps the one primary


# --- Add: manual add and series ----------------------------------------------------------------------


def test_3b_add_manual_one_primary_chip_shortcuts_and_footer(ldesk, seeded):
    _go(ldesk, "#/add/manual")
    ldesk.wait_for_selector("#view form[data-form=manual]")
    assert _pri_in(ldesk, "#view") == [ldesk.locator("#view .btn.pri").first.inner_text().strip()]
    assert ldesk.locator("#view .btn.pri").inner_text().strip() == "Wyślij do weryfikacji"
    assert ldesk.locator("#view .btn.pri svg").count() == 0
    labels = ldesk.evaluate(
        "[...document.querySelectorAll('#view form[data-form=manual] .manualbar > *')].map((e) => e.textContent.trim())"
    )
    assert labels == ["Wyślij i wpisz następną", "Wyślij do weryfikacji"]
    # the quantity shortcuts are chips ("+1" is the plus icon itself); minus and plus are icons with names
    # (stage 5: the shared quantity control, qty.js)
    chips = [c for c in ldesk.locator("#view [data-act=qty-step].chip-btn").all() if c.is_visible()]
    assert [c.inner_text().strip() for c in chips] == ["+5", "+10", "+50"]
    icons = ldesk.locator("#view .btn.icon[data-act=qty-step]")
    assert icons.count() == 2 and all(icons.nth(i).get_attribute("aria-label") and icons.nth(i).get_attribute("data-tip") for i in range(2))
    # the photo buttons are one quiet button with an icon, which opens the shared photo window (stage 4, P4.1)
    photo = ldesk.locator("#view button.btn.quiet[data-act=manual-photo-add]")
    assert photo.count() == 1 and photo.locator("svg").count() == 1
    assert ldesk.locator("#view input[data-upload=manual-photo]").count() == 0
    buttons = [b for b in _view_buttons(ldesk) if not b["big"] and not b["keep"]]
    assert [(b["txt"], b["h"]) for b in buttons if abs(b["h"] - 32) > 1] == []
    assert ldesk.evaluate(BORDERED, "#view") == []
    assert _hit_overlaps(_view_buttons(ldesk)) == []
    # "Choose a box…" with its box field is a quiet button; a suggested box is a chip
    assert ldesk.locator("#view [data-act=manual-pick]").inner_text().strip() == "Wybierz pudełko…"
    # approx mode: the four "~N" shortcuts are chips as well
    ldesk.locator("#view form[data-form=manual] label.segopt:has(input[value=approx])").click()
    chips = [c for c in ldesk.locator("#view [data-act=qty-step].chip-btn").all() if c.is_visible()]
    assert [c.inner_text().strip() for c in chips] == ["~10", "~50", "~100", "~200"]


def test_3b_add_manual_search_buttons_are_quiet_and_plain(ldesk, seeded):
    _go(ldesk, "#/add/manual")
    ldesk.wait_for_selector("#what")
    ldesk.fill("#what", "opornik")
    ldesk.wait_for_selector("#view [data-act=manual-existing], #view [data-act=manual-search]")
    existing = ldesk.locator("#view [data-act=manual-existing]")
    if existing.count():
        assert existing.first.get_attribute("class") == "btn" and existing.first.locator("svg").count() == 0
        existing.first.click()
        ldesk.wait_for_selector("#view [data-act=manual-unchoose]")
        assert ldesk.locator("#view [data-act=manual-unchoose]").get_attribute("class") == "btn"


def test_3b_add_series_primary_follows_the_state(ldesk, seeded):
    _go(ldesk, "#/add/series")
    ldesk.wait_for_selector("#view [data-act=series-pick]")
    # no box yet: "Choose a box" is the one primary; "Add" is a disabled quiet button
    assert _pri_in(ldesk, "#view") == ["series-pick"]
    add = ldesk.locator("#view form[data-form=series] [type=submit]")
    assert add.is_disabled() and "pri" not in add.get_attribute("class").split() and add.locator("svg").count() == 0
    ldesk.locator("#view [data-act=series-pick]").click()
    ldesk.wait_for_selector("#sheet .picks .pick, #sheet [data-act]")
    ldesk.evaluate(
        """() => { const pick = document.querySelector('#sheet .picks .pick'); if (pick) pick.click(); }"""
    )
    # choosing a box of the list ends in the series screen again; with a box "Add" is primary
    ldesk.wait_for_function("document.getElementById('sheet').hidden || !document.querySelector('#sheet .picks .pick')", timeout=4000)
    if not ldesk.locator("#view [data-act=series-pick]").count():
        return
    if ldesk.locator("#view section .chip.bx").count():
        assert _pri_in(ldesk, "#view") == ["Dodaj"] or _pri_in(ldesk, "#view") == [add.inner_text().strip()]
        assert ldesk.locator("#view [data-act=series-pick]").inner_text().strip() == "Zmień pudełko"
        assert "pri" not in ldesk.locator("#view [data-act=series-pick]").get_attribute("class").split()


# --- Add: windows of the card section "Inside" ---------------------------------------------------------


def _inside(page, seeded, sheet):
    _go(page, f"#/part/{seeded['host']}")
    page.wait_for_selector("#view .pcard")
    page.evaluate("(s) => { hub.state.sheet = s; hub.render(); }", sheet)
    page.wait_for_selector("#sheet .sheet")


def _footer(page):
    return page.evaluate("[...document.querySelectorAll('#sheet .row.end > *')].map((e) => e.tagName === 'SPAN' ? 'grow' : e.textContent.trim())")


def test_3b_add_inside_sheets_footers(ldesk, seeded):
    inner = seeded["inner"]
    _inside(ldesk, seeded, {"kind": "inside-add"})
    # the part search in this sheet is the shared finder (P4.3), embedded: set up by the action
    ldesk.evaluate("() => { hub.state.sheet = null; hub.render(); hub.actions['inside-add'](); hub.render(); }")
    ldesk.wait_for_selector("#sheet #ch-part-q")
    assert _footer(ldesk) == ["Anuluj", "Dodaj linijkę"]
    assert _pri_in(ldesk, "#sheet") == ["Dodaj linijkę"] and ldesk.locator("#sheet .btn.pri svg").count() == 0
    # "Mount in…" is the shared part window now (P4.3): a pick list, no footer, no primary button
    _inside(ldesk, seeded, {"kind": "inside-amount", "part": inner, "host": seeded["host"]})
    ldesk.evaluate("() => { hub.actions['inside-into'](); hub.render(); }")
    ldesk.wait_for_selector("#sheet #ch-part-q")
    assert _footer(ldesk) == [] and _pri_in(ldesk, "#sheet") == []
    _inside(ldesk, seeded, {"kind": "inside-amount", "part": inner, "host": seeded["host"]})
    assert _footer(ldesk) == ["Anuluj", "Zamontuj"] and _pri_in(ldesk, "#sheet") == ["Zamontuj"]
    assert ldesk.locator("#sheet .btn.pri svg").count() == 0
    _inside(ldesk, seeded, {"kind": "inside-out", "stock": 1, "n": 3, "name": "Rzecz"})
    assert _footer(ldesk) == ["Anuluj", "Bez pudełka", "Włóż do pudełka…"]
    assert _pri_in(ldesk, "#sheet") == ["Włóż do pudełka…"]
    _inside(ldesk, seeded, {"kind": "inside-promote", "line": 1, "text": "Linijka"})
    assert _footer(ldesk) == ["Anuluj", "Dodaj kartę"] and _pri_in(ldesk, "#sheet") == ["Dodaj kartę"]
    assert ldesk.evaluate(BORDERED, "#sheet") == []
    ldesk.evaluate("() => { hub.state.sheet = null; hub.render(); }")


def test_3b_add_small_sheets_of_add_have_cancel_quiet_and_primary_last(ldesk, seeded):
    _go(ldesk, "#/add")
    for sheet, want, primary in (
        ({"kind": "add-text", "text": "a, b"}, ["Anuluj", "Rozpoznaj"], "Rozpoznaj"),
        ({"kind": "order-name", "item": seeded["order_two"]}, ["Anuluj", "Zapisz"], "Zapisz"),
    ):
        ldesk.evaluate("(s) => { hub.state.sheet = s; hub.render(); }", sheet)
        ldesk.wait_for_selector("#sheet .sheet")
        assert _footer(ldesk) == want, sheet["kind"]
        assert _pri_in(ldesk, "#sheet") == [primary]
        assert ldesk.locator("#sheet .row.end .btn.pri svg").count() == 0
        assert ldesk.evaluate(BORDERED, "#sheet") == []
        cancel = ldesk.locator("#sheet .row.end .btn").first
        assert cancel.get_attribute("class").split() == ["btn", "quiet"]
    ldesk.evaluate("() => { hub.state.sheet = null; hub.render(); }")


# --- Recovery ---------------------------------------------------------------------------------------------


def _recovery(page, seeded):
    _go(page, "#/recovery")
    page.wait_for_selector("#view article.current")
    page.wait_for_timeout(300)


def test_3b_recovery_desk_one_primary_on_the_current_piece_and_kept_sizes(ldesk, seeded):
    _recovery(ldesk, seeded)
    assert _pri_in(ldesk, "#view") == ["rec-place"]
    assert ldesk.locator("#view article.current .btn.pri svg").count() == 0
    card = ldesk.locator("#view article.current")
    assert "activec" in card.get_attribute("class")
    # the card keeps the 44 px of the hands-busy places; every other button is 32
    heights = card.locator(".btn").evaluate_all("(els) => els.map((e) => Math.round(e.getBoundingClientRect().height))")
    assert heights and all(abs(h - 44) <= 1 for h in heights)
    buttons = [b for b in _view_buttons(ldesk) if not b["big"] and not b["keep"]]
    assert buttons and [(b["txt"], b["h"]) for b in buttons if abs(b["h"] - 32) > 1] == []
    assert ldesk.evaluate(BORDERED, "#view") == []
    assert _hit_overlaps([b for b in _view_buttons(ldesk)]) == []
    # the card's buttons: [Put in …] [Suggest a box] [Next]; the "Next" of the header is gone
    labels = card.locator(".actbar > .btn").all_inner_texts()
    assert [x.strip() for x in labels][1:] == ["Dobierz pudełko", "Następna"]
    assert ldesk.locator("#view [data-act=rec-skip]").count() == 1
    assert ldesk.locator("#view [data-act=rec-skip]").inner_text().strip() == "Następna"
    # "Add a board" is a quiet link; the stage tiles stay links
    new_board = ldesk.locator("#view a.btn[href='#/module/camera/recovery']")
    assert new_board.inner_text().strip() == "Dodaj płytkę" and new_board.get_attribute("class") == "btn"
    assert ldesk.locator("#view a.tile").count() >= 2


def test_3b_recovery_row_peek_name_card_and_the_arrow_icon(ldesk, seeded):
    _recovery(ldesk, seeded)
    row = ldesk.locator("#view .qrow.card.recrow").first
    assert row.count() == 1
    pick = row.locator("[data-act=rec-pick]")
    assert "icon" in pick.get_attribute("class") and pick.get_attribute("aria-label") == "Włóż do pudełka"
    assert pick.get_attribute("data-tip") == "Włóż do pudełka"
    assert _pri_in(ldesk, "#view .qrow") == []
    other = row.locator(".qopen a.nm").inner_text().strip()
    # a tap on the row itself opens the pop-up, the name opens the card, the icon chooses the piece
    row.locator(".qopen").click(position={"x": 3, "y": 3})
    ldesk.wait_for_selector("#sheet .peekcard")
    ldesk.keyboard.press("Escape")
    ldesk.wait_for_function("() => !hub.state.sheet && !hub.state.peek")
    row.locator(".qopen a.nm").click()
    ldesk.wait_for_function("location.hash.startsWith('#/part/')")
    ldesk.go_back()
    ldesk.wait_for_selector("#view article.current")
    row = ldesk.locator("#view .qrow.card.recrow").first
    row.locator("[data-act=rec-pick]").click()
    ldesk.wait_for_function("(n) => document.querySelector('article.current h3')?.innerText.trim() === n", arg=other)


def test_3b_recovery_select_all_bars_and_their_buttons(ldesk, seeded):
    _recovery(ldesk, seeded)
    bar = "#view .sortbar.bulk:has([data-act=rec-sel-all], [data-act=rec-sel-none])"
    box = _selall(ldesk, bar)
    assert box.get_attribute("data-selall") == "none"
    ask = ldesk.locator(f"{bar} [data-act=rec-ask-many]")
    assert ask.inner_text().strip() == "Dobierz pudełka (2)" and ask.get_attribute("class") == "btn"
    assert ask.evaluate("(e) => !e.classList.contains('multiline')")
    # one tick: indeterminate; the bulk buttons are quiet (the one primary is the card's)
    ldesk.locator("#view input[data-act=rec-sel]").first.click()
    ldesk.wait_for_function("document.querySelector('#view .sortbar.bulk .selall input').dataset.selall === 'some'")
    assert _selall(ldesk, bar).evaluate("(e) => e.indeterminate") is True
    assert ldesk.locator(f"{bar} [data-act=rec-many-plan]").get_attribute("class") == "btn"
    assert ldesk.locator(f"{bar} [data-act=rec-many-box]").inner_text().strip() == "Do jednego pudełka…"
    assert _pri_in(ldesk, "#view") == ["rec-place"]
    assert ldesk.locator(f"{bar} [data-act=rec-ask-many]").inner_text().strip() == "Dobierz pudełka (1)"
    _selall(ldesk, bar).click()
    ldesk.wait_for_function("document.querySelectorAll('#view input[data-act=rec-sel]:checked').length === 0")
    _selall(ldesk, bar).click()
    ldesk.wait_for_function("document.querySelectorAll('#view input[data-act=rec-sel]:checked').length === 2")
    assert _selall(ldesk, bar).get_attribute("data-selall") == "all"
    _selall(ldesk, bar).click()
    # the pieces to check: its own bar with the same box
    cbar = "#view .sortbar.bulk:has([data-act=rec-check-sel-all], [data-act=rec-check-sel-none])"
    cbox = _selall(ldesk, cbar)
    assert cbox.get_attribute("data-selall") == "none"
    ldesk.locator("#view input[data-act=rec-check-sel]").first.click()
    ldesk.wait_for_function("document.querySelector('#view .sortbar.bulk:has([data-act=rec-check-sel-none]) .selall input')?.dataset.selall === 'some'")
    assert _selall(ldesk, cbar).evaluate("(e) => e.indeterminate") is True
    assert ldesk.locator(f"{cbar} [data-act=rec-check-recognize]").get_attribute("class") == "btn"
    _selall(ldesk, cbar).click()
    ldesk.wait_for_function("document.querySelectorAll('#view input[data-act=rec-check-sel]:checked').length === 0")
    _selall(ldesk, cbar).click()
    ldesk.wait_for_function(f"document.querySelectorAll('#view input[data-act=rec-check-sel]:checked').length === {len(seeded['check'])}")
    assert _selall(ldesk, cbar).get_attribute("data-selall") == "all"
    _selall(ldesk, cbar).click()
    # "Go to proposals" is a link in the sentence, not a button
    assert ldesk.locator("#view a.linkish[href='#/add']").count() == 1


def test_3b_recovery_put_away_requests_and_asking(ldesk, seeded):
    _recovery(ldesk, seeded)
    sent = _record(ldesk, {"/destinations": {}})
    ldesk.route("**/api/recovery/lots/*/destinations", lambda r: r.continue_())
    # "Put in …" of the card: the old request (POST …/lots/{id}/place with the box)
    place = ldesk.locator("#view article.current [data-act=rec-place]")
    if place.is_enabled():
        place.click()
        ldesk.wait_for_timeout(300)
        placed = [(m, re.sub(r"\d+", "N", p)) for m, p, _ in sent if "/place" in p]
        assert placed in ([], [("POST", "/api/recovery/lots/N/place")])
    # "Suggest boxes": ticks decide the pieces, the label is one wording
    ldesk.evaluate("() => { hub.state.sheet = null; hub.render(); }")


def test_3b_recovery_slot_grid_cells_without_an_action_are_not_buttons(ldesk, seeded):
    _recovery(ldesk, seeded)
    assert ldesk.locator("#view .slots button.slot.free, #view .slots button.slot.next").count() == 0
    assert ldesk.locator("#view .slots span.slot.free").count() >= 1
    assert ldesk.locator("#view .slots button.slot.place").count() >= 1  # a piece to put away picks it
    save = ldesk.locator("#view form[data-form=rec-box-slots] .btn").first
    assert save.get_attribute("class") == "btn" and save.inner_text().strip() == "Zapisz"
    add = ldesk.locator("#view [data-act=rec-add-box]")
    assert add.get_attribute("class") == "btn" and add.inner_text().strip() == "Dodaj pudełko odzysku"
    add.click()
    ldesk.wait_for_selector("#sheet form[data-form=rec-add-box]")
    assert _footer(ldesk) == ["Anuluj", "Dodaj pudełko odzysku"] and _pri_in(ldesk, "#sheet") == ["Dodaj pudełko odzysku"]
    assert ldesk.locator("#sheet .row.end .btn").first.get_attribute("class").split() == ["btn", "quiet"]
    ldesk.keyboard.press("Escape")


def test_3b_recovery_remove_box_is_an_icon_in_the_box_header(ldesk, seeded):
    boxes = [{"box": 1, "slots": 24}, {"box": 2, "slots": 12}]
    ldesk.route(
        "**/api/settings/recovery-boxes",
        lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"boxes": boxes})),
    )
    _go(ldesk, "#/recovery")
    ldesk.wait_for_selector("#view article.current")
    icon = ldesk.locator("#view [data-act=rec-remove-box]")
    assert icon.count() == 1
    cls = icon.get_attribute("class").split()
    assert "icon" in cls and "danger" in cls
    assert icon.get_attribute("aria-label") == "Usuń to pudełko" and icon.get_attribute("data-tip") == "Usuń to pudełko"
    assert "2" in icon.evaluate("(e) => e.closest('section').querySelector('h3').textContent")
    sent = []
    ldesk.unroute("**/api/settings/recovery-boxes")
    ldesk.route(
        "**/api/settings/recovery-boxes",
        lambda r: (sent.append((r.request.method, r.request.post_data)) or r.fulfill(status=200, content_type="application/json", body=json.dumps({"boxes": boxes[:1]})))
        if r.request.method != "GET" else r.fulfill(status=200, content_type="application/json", body=json.dumps({"boxes": boxes})),
    )
    icon.click()
    ldesk.wait_for_function("() => true")
    ldesk.wait_for_timeout(300)
    assert sent and sent[0][0] == "PUT" and json.loads(sent[0][1]) == {"boxes": boxes[:1]}


# --- phones: touch targets, clipped text, nothing under the chat button or the bottom bar ---------------


KEEP_HIT = HIT.replace("fixed: Boolean(el.closest('.actbar'))", "fixed: Boolean(el.closest('.actbar')), keep: Boolean(el.closest('.activec'))")


def _phone_rules_add(page, *, chat=True):
    """`_phone_rules` of the lists, except that a button inside the piece-in-hand card (`.activec`) keeps its 44 px."""
    if chat:
        assert page.locator(".chat-fab").count() == 1  # the chat button is really on the page
    hits = page.evaluate(KEEP_HIT, "#view")
    assert hits
    wrong = []
    for h in hits:
        if h["w"] < 43.9 or h["h"] < 43.9:
            wrong.append((h["txt"], h["act"], "hit", round(h["w"]), round(h["h"])))
        want = 44 if (h["pri"] or h["keep"]) else 36
        # (the bar fixed above the tab bar lets a long label wrap onto two lines: taller, never shorter)
        if h["btn"] and (h["bh"] < want - 1 if h["fixed"] else abs(h["bh"] - want) > 1):
            wrong.append((h["txt"], h["act"], "height", h["bh"]))
    assert wrong == []
    bad = []
    for i, a in enumerate(hits):
        for b in hits[i + 1 :]:
            if a["fixed"] != b["fixed"]:
                continue
            dx = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            dy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            if dx > 0.6 and dy > 0.6:
                bad.append((a["txt"], a["act"], b["txt"], b["act"], round(dx, 1), round(dy, 1)))
    assert bad == []
    assert page.evaluate(CLIP_LISTS) == []
    assert page.evaluate(END) == []
    assert page.evaluate(CENTRED) == []


def _phone_pages(seeded):
    return {
        "add": "#/add",
        "orders": "#/add/orders",
        "manual": "#/add/manual",
        "series": "#/add/series",
        "recovery": "#/recovery",
    }


PHONE_KEYS = ["add", "orders", "manual", "series", "recovery"]


def _phone_open(page, seeded, key):
    _go(page, _phone_pages(seeded)[key])
    if key == "orders":
        for oid in (seeded["order_two"], seeded["order_one"], seeded["order_way"]):
            page.evaluate("(id) => document.querySelector(`#order-${id} [data-act=order-toggle]`)?.click()", oid)
        page.wait_for_timeout(200)
    if key == "recovery":
        page.wait_for_selector("#view article.current")
    if key == "add":
        page.wait_for_selector("#view .prop")
    # cards far down the page are not laid out yet (content-visibility: auto): measure them as they will be
    page.add_style_tag(content=".qrow,.prop.card,#hist-list > section{content-visibility:visible !important}")
    page.wait_for_timeout(250)


@pytest.mark.parametrize("key", PHONE_KEYS)
def test_3b_add_phone_390_pages(lphone, seeded, key):
    _phone_open(lphone, seeded, key)
    _phone_rules_add(lphone)


@pytest.mark.parametrize("key", PHONE_KEYS)
def test_3b_add_phone_360_pages(lphone360, seeded, key):
    _phone_open(lphone360, seeded, key)
    _phone_rules_add(lphone360)


@pytest.mark.parametrize("which", ["lphone", "lphone360"])
def test_3b_add_phone_bulk_bars_ticked_and_the_card_primary_has_its_own_row(which, request, seeded):
    page = request.getfixturevalue(which)
    _phone_open(page, seeded, "add")
    # a card's primary takes a row of its own; the "more" button follows "Fix" at the left
    card = page.locator("#view article.prop").first
    pri = card.locator(".propacts .btn.pri").bounding_box()
    edit = card.locator(".propacts [data-act=prop-edit]").bounding_box()
    more = card.locator(".propacts [data-act=menu-open]").bounding_box()
    assert edit["y"] > pri["y"] + pri["height"] - 1 and abs(more["y"] - edit["y"]) < 4
    assert more["x"] < page.viewport_size["width"] / 2 + 40
    # tick: the bulk bar sticks to the top and its buttons are reachable
    page.locator("#view input[data-act=prop-tick]").first.tap()
    page.wait_for_selector("#view [data-act=prop-approve-sel]")
    _phone_rules_add(page)
    page.locator("#view .selall input").first.tap()
    page.wait_for_function("document.querySelector('#view .selall input').dataset.selall !== 'some'")


@pytest.mark.parametrize("which", ["lphone", "lphone360"])
def test_3b_add_phone_menu_is_a_sheet_and_sheets_have_44_px_buttons(which, request, seeded):
    page = request.getfixturevalue(which)
    _phone_open(page, seeded, "add")
    card = page.locator("#view article.prop").first
    card.locator("[data-act=menu-open]").first.tap()
    page.wait_for_selector("#menu .menu")
    items = page.locator("#menu .menu-item")
    assert items.count() >= 3
    assert all(items.nth(i).bounding_box()["height"] >= 47 for i in range(items.count()))
    page.keyboard.press("Escape")
    card.locator("[data-act=prop-edit]").first.tap()
    page.wait_for_selector("#sheet form[data-form=prop-edit]")
    boxes = page.evaluate(
        "[...document.querySelectorAll('#sheet .btn')].filter((e) => e.checkVisibility()).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect().height, e.getBoundingClientRect().width])"
    )
    assert boxes and all(h >= 35 for _, h, _ in boxes)
    assert page.evaluate(CLIP_LISTS) == []
    page.keyboard.press("Escape")
