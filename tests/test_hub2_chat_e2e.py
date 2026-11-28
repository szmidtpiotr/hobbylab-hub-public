"""The hub2 chat panel against the REAL chat routes with a scripted fake model.

A throw-away hub (same fixture data as `tests/test_hub2_stage1.py`) runs in a
uvicorn thread; the model is `tests/fake_anthropic.py`. Nothing here touches
the network or a live hub. Each test types a question that is unique to it;
the fake model finds its script by that text (`live.on(key, [responses])`), so
tests stay independent of each other and of the order they run in.

Everything that the module changes outside the page (the assistant engine,
the key, the daily limit...) is put back before the next test, and the
module's environment is restored when the fixture ends.
"""

import asyncio
import contextlib
import json
import os
import re
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent import app_settings, assistant_api, mcp_server
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests import fake_anthropic as fa
from tests.fake_github import FakeGitHub
from tests.fake_partdb import sample
from tests.test_hub2_chat import (  # noqa: F401  (browser is a fixture, used by name)
    LIVE_STREAM,
    PL,
    browser,
    go,
    log_text,
    open_chat,
    overlap,
    rects,
    say,
)

KEY = "sk-ant-api03-e2e-test-key"
HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"
SHOTS = os.environ.get("HUB2_SHOT_DIR")

# Records every text the streaming bubble ever showed (the page redraws it on
# each delta; a test cannot catch a short-lived state by polling).
RECORD = """
(() => {
  window.__stream_texts = [];
  const seen = () => {
    const el = document.querySelector('#chat-log .chat-msg.streaming');
    const text = el ? el.textContent : null;
    if (text !== null && window.__stream_texts[window.__stream_texts.length - 1] !== text) window.__stream_texts.push(text);
    const status = document.getElementById('chat-status');
    if (status && status.textContent) (window.__status_texts ||= new Set()).add(status.textContent);
  };
  new MutationObserver(seen).observe(document, {subtree: true, childList: true, characterData: true});
})();
"""


# --- the live hub ------------------------------------------------------------


class Live:
    """The running hub, its fake model and a few helpers for the tests."""

    def __init__(self, base, root, settings, store_path):
        self.base, self.root, self.settings, self.store_path = base, root, settings, store_path
        self.fake = fa.FakeAnthropic(self._answer)
        self.gh = FakeGitHub()
        self.scripts: dict[str, list] = {}
        self.used: dict[str, int] = {}

    # -- the scripted model
    def on(self, key: str, responses):
        """`responses` = the model's answers to `key`, one per API call, in order
        (or a callable `(kwargs, n) -> response`)."""
        self.scripts[key] = responses
        self.used[key] = 0
        return key

    @staticmethod
    def question(kwargs) -> str:
        for message in reversed(kwargs["messages"]):
            if message["role"] != "user":
                continue
            content = message["content"]
            if isinstance(content, str):
                return content
            texts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
            if texts:
                return "\n".join(texts)
        return ""

    def _answer(self, kwargs, _index):
        question = self.question(kwargs)
        # Two questions in a row without an answer between them (after a limit
        # notice) reach the model as one user turn: the newest key wins.
        found = [(question.rfind(key), key) for key in self.scripts if key in question]
        if found:
            key = max(found)[1]
            n = self.used[key]
            self.used[key] += 1
            script = self.scripts[key]
            return script(kwargs, n) if callable(script) else script[n]
        raise AssertionError(f"the fake model has no script for: {question[-120:]!r}")

    def calls(self, key: str):
        return [c for c in self.fake.calls if key in self.question(c)]

    # -- the real API
    def api(self, path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(  # noqa: S310
            self.base + path, data=data, method=method, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request) as response:  # noqa: S310
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def db(self):
        conn = sqlite3.connect(self.store_path)
        conn.row_factory = sqlite3.Row
        return conn

    def quantity(self, part=126):
        return self.api(f"/api/warsztat/parts/{part}")[1]["row"]["q"]["n"]

    def reset(self):
        """Everything a test may have changed outside its own page."""
        app_settings.save({**app_settings.load(), "assistant_engine": "api"})
        assistant_api.save_key(self.root, KEY)
        status, view = self.api("/api/chat/settings")
        assert status == 200, view
        app_settings.set_github_token("")
        self.gh.issues.clear()
        self.gh.calls.clear()
        self.api("/api/chat/settings", "PUT", {
            "enabled": True, "daily_limit_usd": 1.0, "models": view["defaults"]["models"], "issue_repo": "o/r",
        })
        while self.quantity() < 2:  # a failed test may have left a card half done
            self.api("/api/warsztat/parts/126/put-back", "POST")
        while self.quantity() > 2:
            self.api("/api/warsztat/parts/126/take", "POST")
        self.scripts.clear()
        self.used.clear()


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("chat_e2e")
    patch = pytest.MonkeyPatch()
    # The app reads its settings file from this path; nothing outlives the module.
    patch.setenv("BOM_DB_PATH", str(root / "bom.db"))
    patch.delenv("ANTHROPIC_API_KEY", raising=False)
    patch.delenv("GITHUB_TOKEN", raising=False)
    patch.setenv("HUB_TZ", "Europe/Warsaw")

    async def seed():
        store = SqliteStore(root / "hub.db")
        await import_inventory(PartDbStore(sample()), store)
        category = (await store.list_categories())[0].id
        box = await store.create_location("Karton K", None)
        slot = await store.create_location("Kuweta 1", box.id)
        for i in range(4):
            part = await store.create_part(f"Testowy rezystor {i}", category, needs_review=True)
            await store.add_stock(part.id, amount=5 + i, accuracy=Accuracy.EXACT, location_id=slot.id)
        # a shelf with a drawn layout: its compartments are what a chat link lights up
        shelf = await store.create_location("Regał L", None)
        await store.set_location_layout(shelf.id, json.dumps({"rows": 1, "cols": 2, "cells": [
            {"n": 1, "r": 0, "c": 0, "h": 1, "w": 1}, {"n": 2, "r": 0, "c": 1, "h": 1, "w": 1}]}))
        first = await store.create_location("01", shelf.id)
        await store.create_location("02", shelf.id)
        cap = await store.create_part("Kondensator regału", category)
        await store.add_stock(cap.id, amount=3, accuracy=Accuracy.EXACT, location_id=first.id)
        db = Database(root / "bom.db")
        db.migrate()
        return store, IntakeQueue(db, root / "photos")

    with ThreadPoolExecutor(max_workers=1) as pool:
        store, queue = pool.submit(asyncio.run, seed()).result()
    settings = load_settings({
        "PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
        "BOM_DB_PATH": str(root / "bom.db"), "MEDIA_DIR": str(root / "media"),
    })
    # The model's read tools use the same files as the app.
    patch.setattr(mcp_server, "_settings", settings)
    patch.setattr(mcp_server, "_queue", None)
    app_settings.save({"assistant_engine": "api"})
    assistant_api.save_key(root, KEY)
    app = create_app(settings, queue=queue)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    assert srv.started
    hub = Live(f"http://127.0.0.1:{port}", root, settings, store.path)
    app.state.chat_client = hub.fake.factory()  # before the first chat request
    hub.app = app
    app.state.github_client = lambda token: hub.gh.client(token)  # looked up at each call
    yield hub
    srv.should_exit = True
    thread.join(timeout=10)
    patch.undo()


@pytest.fixture(autouse=True)
def clean(live):
    live.reset()
    yield
    live.reset()


def _page(browser, live, **opts):
    context = browser.new_context(locale="pl-PL", **opts)
    page = context.new_page()
    page.base = live.base + "/hub2/"
    page.add_init_script(LIVE_STREAM)
    page.add_init_script(RECORD)
    return page


@pytest.fixture
def desk(browser, live):
    page = _page(browser, live, viewport={"width": 1440, "height": 900})
    yield page
    page.context.close()


@pytest.fixture
def phone(browser, live):
    page = _page(browser, live, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    yield page
    page.context.close()


def shot(page, name):
    if SHOTS:
        page.screenshot(path=str(Path(SHOTS) / f"e2e-{name}.png"))


def ask(page, text):
    say(page, text)


def final_answer(page):
    """The finished (not streaming) assistant answer."""
    page.wait_for_selector(".chat-msg.a:not(.streaming)")
    return page.locator(".chat-msg.a:not(.streaming)").last


def conv_id(page) -> int:
    return int(page.evaluate("localStorage.getItem('hub2-chat-conversation')"))


def part_name(live, part=126) -> str:
    return live.api(f"/api/warsztat/parts/{part}")[1]["row"]["name"]


def box_ids(live):
    boxes = live.api("/api/warsztat/snapshot")[1]["boxes"]
    return (next(b["id"] for b in boxes if b["name"] == "Karton K"),
            next(b["id"] for b in boxes if b["name"] == "Kuweta 1"))


def shelf_ids(live):
    """(shelf, compartment 01, the part lying in it)."""
    snap = live.api("/api/warsztat/snapshot")[1]
    shelf = next(b["id"] for b in snap["boxes"] if b["name"] == "Regał L")
    cell = next(b["id"] for b in snap["boxes"] if b["parent"] == shelf and b["name"] == "01")
    return shelf, cell, next(p["id"] for p in snap["parts"] if p["name"] == "Kondensator regału")


def a_test_part(live):
    return next(p["id"] for p in live.api("/api/warsztat/snapshot")[1]["parts"] if p["name"].startswith("Testowy rezystor"))


# --- streaming, reload, conversations ----------------------------------------


def test_the_answer_streams_incrementally_and_the_conversation_survives_a_reload(desk, live):
    key = live.on("pytanie-strumien", [fa.reply(fa.text("Pierwsza część odpowiedzi. Druga część odpowiedzi. Trzecia część.", chunks=12), delay=0.25)])
    live.on("pytanie-druga", [fa.reply("Krótka odpowiedź.")])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    # partial text is on screen while the answer is still being written
    desk.wait_for_function("(document.querySelector('.chat-msg.streaming')?.textContent || '').includes('Pierwsza')")
    assert desk.locator("#chat-stop").is_visible() and not desk.locator("#chat-send").is_visible()
    assert "Trzecia" not in desk.locator(".chat-msg.streaming").inner_text()
    shot(desk, "stream-partial")
    answer = final_answer(desk)
    assert "Trzecia część." in answer.inner_text()
    assert answer.locator(".chat-model").inner_text() == "Haiku"
    assert desk.locator("#chat-send").is_visible() and not desk.locator("#chat-stop").is_visible()
    texts = desk.evaluate("window.__stream_texts")
    assert len(texts) > 3 and all(a != b for a, b in zip(texts, texts[1:], strict=False))  # it grew in steps
    first = conv_id(desk)
    # a reload brings the same conversation back from the server
    desk.reload()
    desk.wait_for_selector("#chat-panel:not([hidden])")
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Trzecia część.')")
    assert key in log_text(desk) and conv_id(desk) == first
    assert desk.locator(".chat-msg.a .chat-model").inner_text() == "Haiku"
    # "new conversation" starts a fresh one; the old one is listed and opens again
    desk.locator("[data-act=chat-new]").click()
    assert desk.locator(".chat-msg").count() == 0
    ask(desk, "pytanie-druga")
    final_answer(desk)
    second = conv_id(desk)
    assert second != first
    desk.locator("[data-act=chat-list]").click()
    desk.wait_for_selector(f".chat-conv[data-v='{first}']")
    rows = desk.locator(".chat-conv")
    assert rows.first.get_attribute("data-v") == str(second)  # newest first
    assert key in desk.locator(f".chat-conv[data-v='{first}']").inner_text()
    desk.locator(f".chat-conv[data-v='{first}']").click()
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Trzecia część.')")
    assert "Krótka" not in log_text(desk) and conv_id(desk) == first


def test_stop_keeps_the_partial_answer_the_server_stored(desk, live):
    key = live.on("pytanie-stop", [fa.reply(fa.text("Zaczynam odpowiadać na to pytanie i piszę dalej i dalej.", chunks=20), delay=0.3)])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_function("(document.querySelector('.chat-msg.streaming')?.textContent || '').includes('Zaczynam')")
    desk.locator("#chat-stop").click()
    desk.wait_for_function("document.querySelector('.chat-msg.a.stopped')")
    assert PL["chat.stopped_tag"] in log_text(desk) and "Zaczynam" in log_text(desk)
    assert desk.locator("#chat-send").is_visible()
    # and it is what the server kept
    cid = conv_id(desk)
    stored = [m for m in live.api(f"/api/chat/conversations/{cid}")[1]["messages"] if m["role"] == "assistant"]
    assert stored and stored[-1]["stopped"] is True and stored[-1]["text"].startswith("Zaczynam")
    live.api(f"/api/chat/conversations/{cid}")  # not busy any more
    assert live.api(f"/api/chat/conversations/{cid}")[1]["busy"] is False


def test_the_screen_context_reaches_the_model_and_the_chip_matches_the_server(desk, live):
    key = live.on("pytanie-kontekst", [fa.reply("Dobrze.")])
    go(desk, "#/part/126")
    desk.wait_for_selector("#view h1")
    open_chat(desk)
    ask(desk, key)
    final_answer(desk)
    turn = live.question(live.calls(key)[-1])
    assert turn.startswith("[screen: ") and key in turn
    note = turn.split("]\n", 1)[0]
    assert "#126" in note and "P412" in note and part_name(live) in note and "screen part" in note
    cid = conv_id(desk)
    stored = live.api(f"/api/chat/conversations/{cid}")[1]["messages"]
    user = next(m for m in stored if m["role"] == "user")
    assert user["chip"] == "część #126 · P412"
    assert desk.locator(".chat-msg.u .chat-chip").inner_text() == user["chip"]
    assert desk.locator("#chat-ctx").inner_text() == user["chip"]  # what the panel announced is what the server kept
    # on the Find screen the context is a search
    key2 = live.on("pytanie-szukanie", [fa.reply("Tak.")])
    desk.evaluate("location.hash = '#/find?q=Testowy'")
    desk.wait_for_function("document.getElementById('chat-ctx').textContent.includes('Testowy')")
    ask(desk, key2)
    desk.wait_for_function("document.querySelectorAll('.chat-msg.a:not(.streaming)').length === 2")
    note2 = live.question(live.calls(key2)[-1]).split("]\n", 1)[0]
    assert 'search "Testowy"' in note2 and "4 results" in note2 and "Testowy rezystor" in note2


# --- links ---------------------------------------------------------------------


def test_link_chips_of_a_real_answer_open_the_card_and_the_box_with_the_compartment_lit(desk, live):
    shelf, cell, cap = shelf_ids(live)
    key = live.on("pytanie-linki", [fa.reply(
        f"Karta: [[part:126]]. Leży tu: [[where:{cap}]]. Zły: [[part:999999]] i [[box:Z/Z9]]."
    )])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    answer = final_answer(desk)
    desk.wait_for_selector(".chat-link")
    text = answer.inner_text()
    assert "[[" not in text and "part:999999" in text and "box:Z/Z9" in text  # invalid: plain text, no brackets
    chips = desk.locator("#chat-log .chat-link")
    assert chips.count() == 2
    hrefs = chips.evaluate_all("(els) => els.map((e) => e.getAttribute('href'))")
    assert hrefs == ["#/part/126", f"#/box/{shelf}?hl={cell}&part={cap}"]  # the real server's addresses
    shot(desk, "stream-where-chip")
    chips.nth(0).click()
    desk.wait_for_function("location.hash === '#/part/126'")
    desk.wait_for_selector("#view h1")
    assert part_name(live) in desk.locator("#view h1").inner_text()
    assert desk.locator("#chat-panel").is_visible()
    chips.nth(1).click()
    desk.wait_for_selector(".bcell.hl")
    assert desk.locator(".bcell.hl").get_attribute("href") == f"#/box/{cell}"
    row = desk.locator(f".dragrow[data-part='{cap}']")
    row.wait_for()
    # the page scrolls to the row (smoothly): it ends up fully in view
    desk.wait_for_function("(id) => { const r = document.querySelector(`.dragrow[data-part='${id}']`).getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }", arg=cap)
    desk.wait_for_function("(id) => window.__flashed.includes(String(id))", arg=cap)
    assert desk.locator(".bcell.hl.pulse").count() == 1


def test_a_where_link_to_a_plain_box_flashes_the_row_without_a_compartment(desk, live):
    karton, slot = box_ids(live)
    part = a_test_part(live)
    key = live.on("pytanie-gdzie", [fa.reply(f"Leży tu: [[where:{part}]] i tu: [[box:K/1]].")])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    final_answer(desk)
    desk.wait_for_selector(".chat-link")
    hrefs = desk.locator("#chat-log .chat-link").evaluate_all("(els) => els.map((e) => e.getAttribute('href'))")
    assert hrefs[0] == f"#/box/{slot}?part={part}"
    desk.locator("#chat-log .chat-link").first.click()
    desk.wait_for_selector(f".dragrow[data-part='{part}']")
    assert desk.locator(".bcell.hl").count() == 0
    desk.wait_for_function("(id) => window.__flashed.includes(String(id))", arg=part)


# --- tools and escalation ------------------------------------------------------


def test_a_tool_call_shows_a_quiet_status_and_the_two_rounds_are_two_paragraphs(desk, live):
    key = live.on("pytanie-narzedzie", [
        fa.reply(fa.text("Szukam w magazynie."), fa.tool("search_parts", {"query": "PIR"})),
        fa.reply(fa.text("Znalazłem czujnik PIR.", chunks=4), delay=0.4),
    ])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    answer = final_answer(desk)
    assert PL["chat.status.tool"] in desk.evaluate("[...window.__status_texts]")
    # the server's "\n\n" between the rounds is a paragraph break
    assert answer.locator(".chat-text p").count() == 2
    assert answer.locator(".chat-text p").nth(1).inner_text() == "Znalazłem czujnik PIR."
    calls = live.calls(key)
    assert len(calls) == 2 and any(b.get("type") == "tool_result" for b in calls[1]["messages"][-1]["content"])
    assert desk.locator("#chat-status").inner_text() == ""


def test_escalation_drops_the_first_text_and_the_card_of_the_weaker_model(desk, live):
    key = live.on("pytanie-eskalacja", [
        fa.reply(fa.text("Pierwsza wersja haiku.", chunks=4), fa.tool("escalate", {"tier": "design", "reason": "dobór zamiennika"}), delay=0.1),
        fa.reply(fa.text("Odpowiedź mocnego modelu.", chunks=4), delay=0.3),
    ])
    go(desk, "#/part/126")
    open_chat(desk)
    ask(desk, key)
    answer = final_answer(desk)
    texts = desk.evaluate("window.__stream_texts")
    assert any("Pierwsza" in t for t in texts)  # the weaker model's text was shown...
    assert any(PL["chat.status.think"] in t for t in texts)  # ...then the notice...
    assert "Pierwsza wersja" not in log_text(desk)  # ...and nothing of it is left
    assert "Odpowiedź mocnego modelu." in answer.inner_text()
    assert answer.locator(".chat-model").inner_text() == "Opus"
    assert "Haiku" in answer.inner_text()  # "przełączono z Haiku"
    assert [c["model"] for c in live.calls(key)] == [HAIKU, OPUS]
    assert desk.locator("[data-act=chat-stronger]").count() == 0  # nothing is above the design tier
    shot(desk, "escalation")
    # after a reload the stored message says the same
    desk.reload()
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('mocnego modelu')")
    assert desk.locator(".chat-msg.a .chat-model").inner_text() == "Opus"


def test_a_card_proposed_before_an_escalation_is_not_shown(desk, live):
    key = live.on("pytanie-eskalacja-karta", [
        fa.reply(fa.tool("propose_action", {"kind": "take", "part": "#126", "n": 1}), fa.tool("escalate", {"tier": "design", "reason": "x"})),
        fa.reply("Po zastanowieniu: nic nie zmieniam."),
    ])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    final_answer(desk)
    assert "nic nie zmieniam" in log_text(desk)
    assert desk.locator(".chat-card").count() == 0
    desk.reload()
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('nic nie zmieniam')")
    assert desk.locator(".chat-card").count() == 0


def test_ask_a_stronger_model_reasks_on_the_next_tier_and_hides_the_old_answer(desk, live):
    key = live.on("pytanie-mocniej", [fa.reply("Szybka odpowiedź."), fa.reply("Dokładna odpowiedź."), fa.reply("Najmocniejsza odpowiedź.")])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    final_answer(desk)
    assert desk.locator(".chat-msg.a .chat-model").inner_text() == "Haiku"
    desk.locator("[data-act=chat-stronger]").click()
    desk.wait_for_function("document.querySelector('.chat-msg.a .chat-model')?.textContent === 'Sonnet'")
    assert [c["model"] for c in live.calls(key)] == [HAIKU, SONNET]
    assert desk.locator(".chat-msg.a").count() == 1
    assert "Szybka" not in log_text(desk) and "Dokładna" in log_text(desk)
    # a reload: the server marked the old one as replaced, the panel hides it, too
    desk.reload()
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Dokładna')")
    assert desk.locator(".chat-msg.a").count() == 1 and "Szybka" not in log_text(desk)
    assert desk.locator("[data-act=chat-stronger]").count() == 1  # one more step up exists
    desk.locator("[data-act=chat-stronger]").click()
    desk.wait_for_function("document.querySelector('.chat-msg.a .chat-model')?.textContent === 'Opus'")


# --- cards ---------------------------------------------------------------------


def _take_script(live, key, n=1):
    return live.on(key, [
        fa.reply(fa.tool("propose_action", {"kind": "take", "part": "#126", "n": n})),
        fa.reply("Przygotowałem kartę."),
    ])


def _card_qty(page):
    return page.evaluate("document.querySelector('#view .chip.q-x.lg, #view .chip.q-x')?.textContent.trim()")


def test_a_card_changes_the_quantity_behind_the_panel_and_undo_restores_it(desk, live):
    assert live.quantity() == 2
    key = _take_script(live, "pytanie-weź")
    go(desk, "#/part/126")
    desk.wait_for_selector("#view h1")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector(".chat-card[data-state=pending]")
    card = desk.locator(".chat-card")
    assert part_name(live) in card.inner_text() and "2 → 1" in card.inner_text()
    assert card.locator("[data-act=chat-confirm]").inner_text() == PL["chat.card.do"]
    shot(desk, "card-pending")
    assert _card_qty(desk) == "2"
    card.locator("[data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-state=done]")
    assert live.quantity() == 1
    desk.wait_for_function("document.querySelector('#view .chip.q-x.lg, #view .chip.q-x')?.textContent.trim() === '1'")  # no reload
    assert card.locator("[data-act=chat-confirm]").count() == 0 and card.locator("[data-act=chat-undo]").count() == 1
    shot(desk, "card-done-undo")
    # executing again is refused by the server, and there is no button for it
    status, body = live.api(f"/api/chat/conversations/{conv_id(desk)}/proposals/{card.get_attribute('data-pid')}/confirm", "POST")
    assert status == 409 and body["detail"] and live.quantity() == 1
    # History knows the change
    desk.evaluate("location.hash = '#/history'")
    # The list arrives after the route changes (a same-page address change fires no new
    # "networkidle"), and a list section that has not been painted yet (content-visibility)
    # has no `innerText`: wait for, and read, the page's `textContent`.
    desk.wait_for_function("(n) => document.getElementById('view').textContent.includes(n)", arg=part_name(live)[:12])
    assert part_name(live)[:12] in desk.locator("#view").text_content()
    desk.evaluate("location.hash = '#/part/126'")
    desk.wait_for_selector("#view h1")
    card.locator("[data-act=chat-undo]").click()
    desk.wait_for_selector(".chat-card[data-state=undone]")
    assert live.quantity() == 2
    desk.wait_for_function("document.querySelector('#view .chip.q-x.lg, #view .chip.q-x')?.textContent.trim() === '2'")
    assert card.locator("button").count() == 0


def test_no_declines_a_card_and_changes_nothing(desk, live):
    key = _take_script(live, "pytanie-odrzuć")
    go(desk, "#/part/126")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector(".chat-card[data-state=pending]")
    desk.locator(".chat-card [data-act=chat-reject]").click()
    desk.wait_for_selector(".chat-card[data-state=rejected]")
    assert live.quantity() == 2 and desk.locator(".chat-card button").count() == 0
    desk.reload()
    desk.wait_for_selector(".chat-card[data-state=rejected]")


def test_an_expired_card_answers_with_the_servers_reason_and_shows_as_expired(desk, live):
    key = _take_script(live, "pytanie-wygasa")
    go(desk, "#/part/126")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector(".chat-card[data-state=pending]")
    pid = int(desk.locator(".chat-card").get_attribute("data-pid"))
    with contextlib.closing(live.db()) as conn, conn:
        conn.execute("UPDATE chat_proposal SET expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (pid,))
    desk.locator(".chat-card [data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-state=expired]")
    assert live.quantity() == 2
    status, body = live.api(f"/api/chat/conversations/{conv_id(desk)}/proposals/{pid}/confirm", "POST")
    assert status == 409
    desk.reload()
    desk.wait_for_selector(".chat-card[data-state=expired]")
    assert PL["chat.card.expired"] in desk.locator(".chat-card").inner_text()
    assert desk.locator(".chat-card button").count() == 0


def test_the_servers_reason_for_a_refused_card_is_shown_in_the_card(desk, live):
    key = _take_script(live, "pytanie-konflikt")
    go(desk, "#/part/126")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector(".chat-card[data-state=pending]")
    pid = int(desk.locator(".chat-card").get_attribute("data-pid"))
    # someone else rejects it first (another device)
    live.api(f"/api/chat/conversations/{conv_id(desk)}/proposals/{pid}/reject", "POST")
    desk.locator(".chat-card [data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-state=rejected]")
    assert live.quantity() == 2


# --- errors and the limit ------------------------------------------------------


def test_an_api_error_is_a_human_message_and_retry_works(desk, live):
    key = live.on("pytanie-błąd", [fa.error(fa.overloaded_error()), fa.reply("Teraz działa.")])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector("[data-act=chat-retry]")
    text = log_text(desk)
    assert PL["chat.err.overloaded"] in text or "przeciążony" in text.lower()
    assert "Overloaded" not in text and "529" not in text and "Traceback" not in text and "{" not in text
    shot(desk, "error-retry")
    desk.locator("[data-act=chat-retry]").click()
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Teraz działa.')")
    assert desk.locator("[data-act=chat-retry]").count() == 0
    assert "przeciążony" not in log_text(desk).lower()
    assert len(live.calls(key)) == 2
    # the same after a reload: one question, one answer, no error notice
    desk.reload()
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Teraz działa.')")
    assert "przeciążony" not in log_text(desk).lower() and desk.locator(".chat-msg.u").count() == 1


def test_an_auth_error_names_the_key_and_a_rate_error_asks_to_wait(desk, live):
    k1 = live.on("pytanie-klucz", [fa.error(fa.auth_error())])
    k2 = live.on("pytanie-tempo", [fa.error(fa.rate_error())])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, k1)
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Klucz')")
    assert "sk-ant" not in log_text(desk)
    desk.locator("[data-act=chat-new]").click()
    ask(desk, k2)
    desk.wait_for_selector("[data-act=chat-retry]")
    assert "za dużo" in log_text(desk).lower() or "Za dużo" in log_text(desk)


def test_the_daily_limit_stops_the_model_and_the_footer_shows_the_spend(desk, live):
    big = live.on("pytanie-duże", [fa.reply("Duża odpowiedź.", usage=fa.usage(input=1_000_000, output=10))])
    live.on("pytanie-po-limicie", [fa.reply("TEGO NIE POWINNO BYĆ.")])
    assert live.api("/api/chat/settings", "PUT", {"daily_limit_usd": 0.01})[0] == 200
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, big)
    final_answer(desk)
    desk.wait_for_function("document.getElementById('chat-spend').classList.contains('over')")
    calls_before = len(live.fake.calls)
    ask(desk, "pytanie-po-limicie")
    desk.wait_for_selector(".chat-msg.n.code-limit")
    assert len(live.fake.calls) == calls_before and not live.calls("pytanie-po-limicie")
    assert "TEGO NIE" not in log_text(desk)
    footer = desk.locator("#chat-spend").inner_text()
    assert footer.startswith("dziś: 0,10 USD z 0,01") and PL["chat.spend_over"] in footer
    shot(desk, "limit")
    # the state endpoint agrees, and a higher limit lets the chat go on
    assert live.api("/api/chat/state")[1]["spend"]["over"] is True
    live.api("/api/chat/settings", "PUT", {"daily_limit_usd": 100})
    live.on("pytanie-dalej", [fa.reply("Działa dalej.")])
    ask(desk, "pytanie-dalej")
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Działa dalej.')")


def test_stop_before_any_text_leaves_just_the_question(desk, live):
    key = live.on("pytanie-stop-wczesny", [fa.reply(fa.text("Dopiero po długiej chwili.", chunks=4), delay=30.0)])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector("#chat-stop")
    desk.wait_for_function("(t) => document.getElementById('chat-status').textContent === t", arg=PL["chat.status.wait"])
    desk.locator("#chat-stop").click()
    desk.wait_for_function("document.getElementById('chat-stop').hidden")
    assert desk.locator(".chat-msg.a").count() == 0  # the server kept nothing: no empty bubble
    assert desk.locator(".chat-msg.u").count() == 1 and key in log_text(desk)
    desk.wait_for_function("document.getElementById('chat-status').textContent === ''")
    # and the chat is not stuck
    live.on("pytanie-po-stopie", [fa.reply("Działa.")])
    ask(desk, "pytanie-po-stopie")
    desk.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('Działa.')")


def test_a_second_window_sees_the_busy_conversation_and_gets_the_answer_when_it_is_done(desk, live):
    key = live.on("pytanie-dwa-okna", [fa.reply(fa.text("Odpowiedź po dłuższej chwili pisania.", chunks=6), delay=0.8)])
    go(desk, "#/find")
    open_chat(desk)
    ask(desk, key)
    desk.wait_for_selector("#chat-stop")
    other = desk.context.new_page()
    other.base = desk.base
    other.goto(other.base + "#/find")
    other.wait_for_selector("#chat-panel:not([hidden])")  # the desk restores the open panel
    other.wait_for_function("(t) => document.getElementById('chat-status').textContent === t", arg=PL["chat.status.remote"])
    assert other.locator("#chat-send").is_disabled()
    # sending from there anyway is refused by the server with the contract's 409 "busy"
    status, body = live.api(f"/api/chat/conversations/{conv_id(desk)}/messages", "POST", {"text": "x", "context": None})
    assert status == 409 and body["code"] == "busy" and body["detail"]
    final_answer(desk)
    other.wait_for_function("(document.getElementById('chat-log')?.textContent || '').includes('pisania.')", timeout=15000)
    assert other.locator("#chat-status").inner_text() == "" and other.locator("#chat-send").is_disabled()  # empty field
    other.close()


# --- states the chat cannot work in -----------------------------------------


# "engine" = the computer engine with no bench connected: since stage 9 (ADR-050) the chat runs
# there too, so the state says what is missing ("bench_offline") instead of "needs the API engine".
@pytest.mark.parametrize("reason", ["no_key", "engine", "disabled"])
def test_a_chat_that_cannot_work_explains_itself_from_the_real_state(desk, live, reason):
    if reason == "no_key":
        assistant_api.save_key(live.root, "")
    elif reason == "engine":
        app_settings.save({**app_settings.load(), "assistant_engine": "agent"})
    else:
        live.api("/api/chat/settings", "PUT", {"enabled": False})
    if reason == "engine":
        reason = "bench_offline"
    assert live.api("/api/chat/state")[1]["reason"] == reason
    go(desk, "#/find")
    open_chat(desk)
    desk.wait_for_selector("#chat-off:not([hidden])")
    assert desk.locator("#chat-off p").inner_text() == PL[f"chat.off.{reason}"]
    assert desk.locator("#chat-off a").get_attribute("href") == "#/settings/assistant"
    assert not desk.locator("#chat-input").is_visible()
    shot(desk, f"not-ready-{reason}")
    desk.locator("#chat-off a").click()
    desk.wait_for_function("location.hash === '#/settings/assistant'")
    # fixed in the settings: the panel is rechecked when it opens again
    live.reset()
    desk.locator("[data-act=chat-close]").click()
    open_chat(desk)
    desk.wait_for_selector("#chat-inrow:not([hidden])")
    assert desk.locator("#chat-off").is_hidden()


# --- the settings card -----------------------------------------------------------


def test_the_settings_card_saves_to_the_real_endpoint_and_shows_the_servers_reason(desk, live):
    go(desk, "#/settings/assistant")
    desk.wait_for_selector("form[data-form=chat-settings]")
    desk.wait_for_load_state("networkidle")
    desk.wait_for_timeout(300)
    form = desk.locator("form[data-form=chat-settings]")
    assert form.locator("input[name=limit]").input_value() == "1"
    assert form.locator("input[name=model_careful]").get_attribute("placeholder") == SONNET
    form.locator("input[name=limit]").fill("2.5")
    form.locator("input[name=model_careful]").fill("claude-sonnet-5-6")
    form.locator("button[type=submit]").click()
    desk.wait_for_function("() => document.getElementById('toast') && !document.getElementById('toast').hidden")
    view = live.api("/api/chat/settings")[1]
    assert view["daily_limit_usd"] == 2.5 and view["models"]["careful"] == "claude-sonnet-5-6"
    desk.reload()
    desk.wait_for_selector("form[data-form=chat-settings]")
    desk.wait_for_function("document.querySelector('form[data-form=chat-settings] input[name=model_careful]').value === 'claude-sonnet-5-6'")
    assert desk.locator("form[data-form=chat-settings] input[name=limit]").input_value() == "2.5"
    assert desk.locator("form[data-form=chat-prices] input[name='p.0.input']").input_value() != ""
    # a bad model id: the server's own sentence is shown
    desk.wait_for_load_state("networkidle")
    desk.wait_for_timeout(300)
    desk.locator("form[data-form=chat-settings] input[name=model_fast]").fill("gpt-4")
    desk.locator("form[data-form=chat-settings] button[type=submit]").click()
    desk.wait_for_selector("#toast.err")
    status, body = live.api("/api/chat/settings", "PUT", {"models": {"fast": "gpt-4", "careful": SONNET, "design": OPUS}})
    assert status == 400
    assert body["detail"] in desk.locator("#toast").inner_text()
    assert live.api("/api/chat/settings")[1]["models"]["fast"] == HAIKU  # nothing was saved


# --- phone ---------------------------------------------------------------------


def test_phone_send_receive_and_a_part_chip_closes_the_sheet(phone, live):
    key = live.on("pytanie-telefon", [fa.reply("Zobacz [[part:126]].")])
    go(phone, "#/find")
    phone.locator("#chat-fab").tap()
    phone.wait_for_selector("#chat-panel:not([hidden])")
    phone.locator("#chat-input").fill(key)
    phone.locator("#chat-send").tap()
    phone.wait_for_selector(".chat-link")
    shot(phone, "phone-answer")
    phone.locator(".chat-link").tap()
    phone.wait_for_function("location.hash === '#/part/126'")
    assert not phone.locator("#chat-panel").is_visible()
    phone.wait_for_selector("#view h1")
    assert part_name(live) in phone.locator("#view h1").inner_text()
    phone.locator("#chat-fab").tap()
    phone.wait_for_selector("#chat-panel:not([hidden])")
    assert key in log_text(phone)


def test_phone_button_is_clear_of_the_bars_on_the_part_card_with_real_data(phone, live):
    go(phone, "#/part/126")
    phone.wait_for_selector("#view h1")
    phone.wait_for_timeout(300)
    for scroll in ("0", "document.body.scrollHeight"):
        phone.evaluate(f"window.scrollTo(0, {scroll})")
        phone.wait_for_timeout(150)
        fab = rects(phone, ["#chat-fab"])[0]
        for item in rects(phone, ["#tabs", ".tab.add .b", ".tab", ".cardstrip", "#view .btn.pri", ".cardstrip .btn"]):
            assert not overlap(fab, item), (scroll, item)


# --- screen notes ----------------------------------------------------------------
# (written last: they need the routes of the second half of the server work)


NOTE = "ten przycisk jest za mały"


def _write_note(page, text=NOTE):
    posted = []
    page.on("request", lambda r: posted.append(r.post_data) if r.url.endswith("/screen-note") else None)
    page.locator("[data-act=chat-note]").click()
    page.locator("#chat-input").fill(text)
    page.locator("#chat-input").press("Enter")
    return posted


def test_a_screen_note_becomes_one_issue_after_zrob(desk, live):
    app_settings.set_github_token("tok")
    go(desk, "#/part/126")
    desk.wait_for_selector("#view h1")
    open_chat(desk)
    calls = len(live.fake.calls)
    posted = _write_note(desk)
    desk.wait_for_selector(".chat-card[data-state=pending]")
    assert desk.locator(".chat-msg.u.note").count() == 1 and NOTE in desk.locator(".chat-msg.u.note").inner_text()
    card = desk.locator(".chat-card")
    assert PL["chat.card.do"] == card.locator("[data-act=chat-confirm]").inner_text() and "o/r" in card.inner_text()
    shot(desk, "screen-note-card")
    context = json.loads(posted[0])["context"]
    assert context["buttons"] and context["title"] and context["viewport"] == {"w": 1440, "h": 900}
    assert live.gh.issues == []  # nothing yet: the card asks first
    card.locator("[data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-state=done]")
    anchor = desk.locator(".chat-card a")
    assert anchor.get_attribute("href") == "https://github.com/o/r/issues/1" and anchor.get_attribute("target") == "_blank"
    assert card.locator("[data-act=chat-undo]").count() == 0 and card.locator("[data-act=chat-confirm]").count() == 0
    [issue] = live.gh.issues
    body = issue["body"]
    assert NOTE in body and "#/part/126" in body and "1440" in body and "900" in body
    for label in context["buttons"][:3]:
        assert label in body, label
    # a second confirm cannot open a second issue; a reload shows the same finished card
    status, _ = live.api(f"/api/chat/conversations/{conv_id(desk)}/proposals/{card.get_attribute('data-pid')}/confirm", "POST")
    assert status == 409 and len(live.gh.issues) == 1
    assert len(live.fake.calls) == calls  # no model was asked
    desk.reload()
    desk.wait_for_selector(".chat-card[data-state=done] a")
    assert len(live.gh.issues) == 1


def test_a_screen_note_works_even_when_the_chat_cannot(desk, live):
    app_settings.set_github_token("tok")
    assistant_api.save_key(live.root, "")
    go(desk, "#/find")
    open_chat(desk)
    desk.wait_for_selector("#chat-off:not([hidden])")
    _write_note(desk)
    desk.wait_for_selector(".chat-card[data-state=pending]")
    desk.locator(".chat-card [data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-state=done]")
    assert len(live.gh.issues) == 1


def test_a_screen_note_without_github_is_kept_here_and_listed_in_the_settings(desk, live):
    assert live.api("/api/chat/state")[1]["github"]["configured"] is False
    go(desk, "#/part/126")
    open_chat(desk)
    _write_note(desk, "zapisz to tylko u mnie")
    desk.wait_for_selector(".chat-msg.n.code-note_saved")
    assert desk.locator(".chat-card").count() == 0 and live.gh.issues == []
    shot(desk, "screen-note-saved-locally")
    notes = live.api("/api/chat/notes")[1]["notes"]
    assert notes[0]["text"] == "zapisz to tylko u mnie" and notes[0]["route"] == "#/part/126"
    desk.evaluate("location.hash = '#/settings/assistant'")
    desk.wait_for_function("(t) => document.getElementById('view').textContent.includes(t)", arg=PL["set.chat.notes"])
    assert "zapisz to tylko u mnie" in desk.locator("#view").inner_text()
