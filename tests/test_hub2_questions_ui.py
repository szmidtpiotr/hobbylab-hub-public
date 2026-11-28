"""P8.1 in hub2: assistant questions in the chat (badge on the button, cards above the talk).

Runs the REAL question routes of a throw-away hub (the fixture of `tests/test_hub2_chat_e2e.py`);
questions are seeded through `bom_agent.questions.ask`, the function behind the MCP tool, so no
model is involved. Skipped when Chromium is missing."""

import asyncio
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from bom_agent import questions as qs
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_chat import go, open_chat
from tests.test_hub2_chat_e2e import (  # noqa: F401  (fixtures are used by name)
    _page,
    a_test_part,
    browser,
    live,
)


def _run(coro):
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def ask(live, text, **kwargs):
    kwargs.setdefault("answers", ["Jedna taśma", "Osobne części"])

    async def go_ask():
        store = SqliteStore(live.store_path)
        deps = qs.Deps(store=store, hub_db_path=live.store_path, queue=live.app.state.queue,
                       proposals=live.app.state.proposals)
        return await qs.ask(deps, question=text, **kwargs)

    return _run(go_ask())


def question(live, qid):
    status, out = live.api("/api/hub/questions?status=all")
    assert status == 200
    return next((q for q in out["questions"] if q["id"] == qid), None)


def row(live, qid):
    conn = live.db()
    try:
        return dict(conn.execute("SELECT * FROM assistant_question WHERE id = ?", (qid,)).fetchone())
    finally:
        conn.close()


@pytest.fixture(autouse=True)
def clean_questions(live):
    def wipe():
        live.api("/api/hub/questions/count")  # makes sure the tables exist
        conn = sqlite3.connect(live.store_path)
        conn.execute("DELETE FROM assistant_question_thing")
        conn.execute("DELETE FROM assistant_question")
        conn.commit()
        conn.close()
        qs._last_sweep.clear()

    wipe()
    yield
    wipe()


@pytest.fixture
def desk(browser, live):  # noqa: F811
    page = _page(browser, live, viewport={"width": 1440, "height": 900})
    yield page
    page.context.close()


@pytest.fixture
def phone(browser, live):  # noqa: F811
    page = _page(browser, live, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    yield page
    page.context.close()


def card(page, qid):
    return page.locator(f'.chat-q[data-qid="{qid}"]')


def test_badge_counts_open_questions_and_hides_at_zero(desk, live):
    go(desk, "#/find")
    assert desk.locator("#chat-badge").is_hidden()
    assert "pytani" not in desk.locator("#chat-fab").get_attribute("aria-label")
    first = ask(live, "Czy to ta sama część co #126?", about=["#126"])["id"]
    ask(live, "Czy to druga część?", about=[f"#{a_test_part(live)}"])
    desk.reload()
    desk.wait_for_selector("#chat-badge:not([hidden])")
    assert desk.locator("#chat-badge").inner_text() == "2"
    assert "2 pytania asystenta" in desk.locator("#chat-fab").get_attribute("aria-label")
    open_chat(desk)
    desk.wait_for_selector(".chat-q")
    assert desk.locator(".chat-q").count() == 2
    assert "Pytania asystenta (2)" in desk.locator("#chat-qs").inner_text()
    card(desk, first).locator('[data-act="chat-q-skip"]').click()
    desk.wait_for_function("document.getElementById('chat-badge').textContent === '1'")
    assert "1 pytanie asystenta" in desk.locator("#chat-fab").get_attribute("aria-label")
    desk.locator(".chat-q [data-act=chat-q-skip]").click()
    desk.wait_for_selector("#chat-badge", state="hidden")
    desk.wait_for_selector("#chat-qs", state="hidden")


def test_single_question_one_tap_answer_folds_the_card(desk, live):
    qid = ask(live, "Czy to ta sama część co #126?", about=["#126"], confirms=1)["id"]
    go(desk, "#/find")
    open_chat(desk)
    c = card(desk, qid)
    c.wait_for()
    assert "ta sama część" in c.inner_text()
    chip = c.locator(".chat-q-things a.chat-link")
    assert chip.count() == 1 and chip.get_attribute("href") == "#/part/126" and "#126" in chip.inner_text()
    buttons = c.locator(".chat-q-answers .btn")
    assert [b.inner_text() for b in buttons.all()] == ["Jedna taśma", "Osobne części"]
    # plain answers are equal choices: none of them is the main button
    assert c.locator(".chat-q-answers .btn.pri").count() == 0
    buttons.nth(0).click()
    desk.wait_for_selector(f'.chat-q[data-qid="{qid}"][data-state="answered"]')
    assert "Odpowiedź: Jedna taśma" in c.inner_text()
    got = question(live, qid)
    assert got["status"] == "answered" and got["answer"] == "Jedna taśma" and got["answer_index"] == 0
    assert desk.locator("#chat-badge").is_hidden()


def test_collective_question_lists_things_collapsed_with_more(desk, live):
    ids = [p["id"] for p in live.api("/api/warsztat/snapshot")[1]["parts"]][:7]
    qid = ask(live, "Te części to jedna taśma czy osobne wartości?", about=[f"#{i}" for i in ids])["id"]
    go(desk, "#/find")
    open_chat(desk)
    c = card(desk, qid)
    c.wait_for()
    assert c.locator(".chat-q-things a.chat-link").count() == 3
    more = c.locator('[data-act="chat-q-more"]')
    assert more.inner_text() == "i jeszcze 4"
    more.click()
    assert c.locator(".chat-q-things a.chat-link").count() == 7
    assert c.locator('[data-act="chat-q-more"]').inner_text() == "mniej"
    c.locator('[data-act="chat-q-more"]').click()
    assert c.locator(".chat-q-things a.chat-link").count() == 3


def test_other_opens_a_field_and_sends_free_text(desk, live):
    qid = ask(live, "Co to za element, jeśli nie żadna z tych?", about=["#126"], allow_other=True)["id"]
    go(desk, "#/find")
    open_chat(desk)
    c = card(desk, qid)
    c.wait_for()
    assert c.locator(".chat-q-other").count() == 0
    c.locator('[data-act="chat-q-other"]').click()
    field = c.locator(".chat-q-in")
    field.wait_for()
    field.fill("Przełącznik suwakowy z drugiej szuflady")
    c.locator('[data-act="chat-q-send"]').click()
    desk.wait_for_selector(f'.chat-q[data-qid="{qid}"][data-state="answered"]')
    got = question(live, qid)
    assert got["status"] == "answered" and got["answer"] == "Przełącznik suwakowy z drugiej szuflady"
    assert got["answer_index"] is None
    assert "Odpowiedź: Przełącznik suwakowy z drugiej szuflady" in c.inner_text()


def test_dismiss_removes_the_card(desk, live):
    qid = ask(live, "Do pominięcia?", about=["#126"])["id"]
    go(desk, "#/find")
    open_chat(desk)
    card(desk, qid).locator('[data-act="chat-q-skip"]').click()
    desk.wait_for_selector(f'.chat-q[data-qid="{qid}"]', state="detached")
    assert row(live, qid)["status"] == "withdrawn" and row(live, qid)["withdrawn_reason"] == "person"
    assert desk.locator("#chat-badge").is_hidden()


def test_yes_no_with_a_change_has_a_main_button_and_undo_restores_the_question(desk, live):
    part = a_test_part(live)
    qid = ask(live, f"Oznaczyć #{part} jako sprawdzoną?", about=[], answers=["Tak", "Nie"],
              action={"kind": "mark_checked", "part": f"#{part}"})["id"]
    go(desk, "#/find")
    open_chat(desk)
    c = card(desk, qid)
    c.wait_for()
    assert c.locator(".chat-q-act b").inner_text()  # what will happen is on the card
    assert c.locator(".chat-q-answers .btn.pri").inner_text() == "Tak"
    assert c.locator(".chat-q-answers .btn").count() == 2
    c.locator(".chat-q-answers .btn.pri").click()
    desk.wait_for_selector(f'.chat-q[data-qid="{qid}"][data-state="answered"]')
    assert "Odpowiedź: Tak" in c.inner_text()
    undo = c.locator('[data-act="chat-q-undo"]')
    assert "Cofnij: " in undo.get_attribute("aria-label")
    assert question(live, qid)["status"] == "answered"
    undo.click()
    desk.wait_for_selector(f'.chat-q[data-qid="{qid}"][data-state="open"]')
    assert question(live, qid)["status"] == "open"
    assert desk.locator("#chat-badge").inner_text() == "1"


def test_history_shows_a_readable_line_for_an_answered_question(desk, live):
    qid = ask(live, "Jedna taśma czy osobne?", about=["#126"])["id"]
    status, _ = live.api(f"/api/hub/questions/{qid}/answer", "POST", {"choice": 1})
    assert status == 200
    go(desk, "#/history")
    desk.wait_for_selector("#hist-list li")
    text = desk.locator("#hist-list").inner_text()
    assert "Pytanie asystenta" in text and "Jedna taśma czy osobne?" in text and "Osobne części" in text
    assert "hist.entity" not in text


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_phone_has_no_horizontal_overflow_in_both_themes(browser, live, theme):  # noqa: F811
    ids = [p["id"] for p in live.api("/api/warsztat/snapshot")[1]["parts"]][:8]
    ask(live, "Te części to jedna taśma czy osobne wartości, bardzo długie pytanie, które musi się zawinąć?",
        about=[f"#{i}" for i in ids], allow_other=True,
        answers=["Jedna taśma ze wspólnym opisem", "Osobne części", "Nie wiem, trzeba sprawdzić"])
    ask(live, "Oznaczyć jako sprawdzoną?", about=[], answers=["Tak", "Nie"],
        action={"kind": "mark_checked", "part": f"#{a_test_part(live)}"})
    page = _page(browser, live, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    try:
        page.add_init_script(f"try {{ localStorage.setItem('hub-theme', {json.dumps(theme)}); }} catch (e) {{}}")
        go(page, "#/find")
        assert page.evaluate("document.body.classList.contains('light')") == (theme == "light")
        open_chat(page)
        page.wait_for_selector(".chat-q")
        page.locator('[data-act="chat-q-other"]').first.click()
        page.wait_for_selector(".chat-q-in")
        wide = page.evaluate("""() => {
            const vw = window.visualViewport.width;
            const over = [...document.querySelectorAll('#chat-panel *')].filter((e) => e.getClientRects().length
              && e.getBoundingClientRect().right > vw + 0.5).map((e) => e.className || e.tagName);
            return {doc: document.documentElement.scrollWidth, vw, over, qs: document.getElementById('chat-qs').scrollWidth,
                    qsw: document.getElementById('chat-qs').clientWidth};
        }""")
        if os.environ.get("HUB2_SHOT_DIR"):
            page.screenshot(path=f"{os.environ['HUB2_SHOT_DIR']}/questions-phone-{theme}.png")
        assert wide["doc"] <= wide["vw"] + 0.5, wide
        assert wide["over"] == [], wide
        assert wide["qs"] <= wide["qsw"] + 0.5, wide
    finally:
        page.context.close()
