"""Stage 3B, P3.13: the part card's "Asystent" control (docs/przyciski-hub2.md, A.6).

One quiet button in the card's header replaces the six old assistant buttons. When the chat
can work it opens the chat with this part's jobs as one-tap chips; a chip shows a "Zrób / Nie"
card at once (no model is called) and "Zrób" queues the SAME job as the old button. When the
chat cannot work (switched off, no key, over the daily limit) the same button opens a plain
menu of the old actions.

A throw-away hub with its own fixture parts runs in a uvicorn thread (never a live server).
The chat's model is `tests/fake_anthropic.py` and must never be called here; the one outbound
call of "suggest a box" is replaced by a stub. Chromium at 1440x900 and 390x844 (touch).

Every job is proved equal to its old button the same way: the chip + "Zrób" on one part with
the chat working, the old action (through the fallback menu) on a twin part with the chat off,
then the job kind and payload left behind are compared (part id and note).
"""

from __future__ import annotations

import asyncio
import json
import re
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest

from bom_agent import app_settings, assistant_api
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store import PartChanges
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests import fake_anthropic as fa
from tests.fake_partdb import sample
from tests.test_hub2_chat import HUB2, PL, _read, browser  # noqa: F401  (browser is a fixture)

KEY = "sk-ant-api03-assistant-test-key"
ANSWER = {"box": "A/A1", "new_box": "", "reason": "małe rzeczy idą do A1"}

# key -> (name, where: "box" | "loose", extra fields sent once through the card's own endpoint)
PARTS = {
    "rev_c": ("Asystent R czat", "box", {}),
    "rev_m": ("Asystent R menu", "box", {}),
    "rate_c": ("Asystent O czat", "box", {}),
    "rate_m": ("Asystent O menu", "box", {}),
    "ds_c": ("Asystent D czat", "box", {}),
    "ds_m": ("Asystent D menu", "box", {}),
    "ds_busy": ("Asystent D zajety", "box", {}),
    "ds_has": ("Asystent D ma plik", "box", {"datasheet_url": "https://example.com/x.pdf"}),
    "ds_none": ("Asystent D nie dotyczy", "box", {"datasheet_na": True}),
    "pins_c": ("Asystent P czat", "box", {"mount": "MODULE"}),
    "pins_m": ("Asystent P menu", "box", {"mount": "MODULE"}),
    "box_c": ("Asystent B czat", "loose", {}),
    "box_m": ("Asystent B menu", "loose", {}),
    "box_in": ("Asystent B w pudelku", "box", {}),
    "link": ("Asystent L linki", "box", {"mount": "MODULE"}),
    "other": ("Asystent inna czesc", "box", {}),
    "nostock": ("Asystent bez stanu", "none", {}),
    "rated": ("Asystent oceniona", "box", {}),
}
JOBS = ["review", "rate", "datasheet", "pins", "box"]
OLD_ACTS = ["review-note", "rate-again", "ast-datasheet-one", "pins-describe", "part-suggest"]


# --- the hub ----------------------------------------------------------------------------


class Hub:
    def __init__(self, base, root, app, ids, hub_db, bom_db):
        self.base, self.root, self.app, self.ids = base, root, app, ids
        self.hub_db, self.bom_db = hub_db, bom_db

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

    # what the old frontend reads back after its buttons
    def jobs(self, part, kind=None):
        """Assistant jobs for a part, as the Assistant screen reads them (GET /api/jobs)."""
        rows = self.api("/api/jobs?limit=500")[1]["jobs"]
        return [
            {"kind": j["kind"], "payload": j["payload"], "state": j["state"]}
            for j in sorted(rows, key=lambda j: j["id"])
            if part in (j["payload"] or {}).get("part_ids", []) and (kind is None or j["kind"] == kind)
        ]

    def ratings(self, part):
        """Open rating requests that name this part (the rating_request table)."""
        conn = sqlite3.connect(self.bom_db)
        try:
            rows = conn.execute("SELECT scope, part_ids, total FROM rating_request WHERE done_at IS NULL").fetchall()
        finally:
            conn.close()
        return [{"scope": s, "part_ids": json.loads(p), "total": n} for s, p, n in rows if part in json.loads(p)]

    def plan(self, part):
        """The sorting plan's line for this part (GET /api/hub/placements)."""
        return [
            {k: v for k, v in p.items() if k != "part"}
            for p in self.api("/api/hub/placements")[1]["placements"]
            if p["part"] == part
        ]

    def left(self, part):
        """Everything a job of this part can leave behind."""
        return {"jobs": self.jobs(part), "ratings": self.ratings(part), "plan": self.plan(part)}

    # chat states
    def ready(self):
        app_settings.save({**app_settings.load(), "assistant_engine": "api"})
        assistant_api.save_key(self.root, KEY)
        status, view = self.api("/api/chat/settings")
        assert status == 200, view
        self.api("/api/chat/settings", "PUT", {"enabled": True, "daily_limit_usd": 1.0, "models": view["defaults"]["models"]})
        conn = sqlite3.connect(self.hub_db)
        try:
            conn.execute("DELETE FROM chat_usage")
            conn.commit()
        finally:
            conn.close()
        assert self.api("/api/chat/state")[1]["ready"] is True

    def off(self, how):
        if how == "disabled":
            self.api("/api/chat/settings", "PUT", {"enabled": False})
        elif how == "no_key":
            assistant_api.save_key(self.root, "")
        elif how == "limit":
            self.api("/api/chat/settings", "PUT", {"daily_limit_usd": 0.01})
            self.app.state.chat.chat.add_usage(
                message_id=None, conversation_id=None, model="claude-haiku-5-5", tier="fast",
                input=1, cache_read=0, cache_write=0, output=1, cost_usd=0.5,
            )
        else:
            raise AssertionError(how)
        state = self.api("/api/chat/state")[1]
        assert not (state["ready"] and not state["spend"]["over"]), state


def _never(kwargs, index):
    raise AssertionError("the model must not be called by a job chip")


@pytest.fixture(scope="module")
def hub(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("assistant")
    patch = pytest.MonkeyPatch()
    patch.setenv("BOM_DB_PATH", str(root / "bom.db"))  # the settings file follows it
    patch.delenv("ANTHROPIC_API_KEY", raising=False)
    patch.delenv("GITHUB_TOKEN", raising=False)
    patch.delenv("KICAD_DIR", raising=False)
    patch.setenv("HUB_TZ", "Europe/Warsaw")
    ids: dict[str, int] = {}

    async def seed():
        store = SqliteStore(root / "hub.db")
        await import_inventory(PartDbStore(sample()), store)
        category = (await store.list_categories())[0].id
        box = await store.create_location("Karton Asystenta", None)
        slot = await store.create_location("Kuweta Asystenta", box.id)
        for key, (name, where, _extra) in PARTS.items():
            made = await store.create_part(name, category)
            if where != "none":
                await store.add_stock(made.id, amount=5, accuracy=Accuracy.EXACT,
                                      location_id=slot.id if where == "box" else None)
            ids[key] = made.id
        await store.set_rating(ids["rated"], {"stars": 2, "why": "Przyda się czasem."})
        db = Database(root / "bom.db")
        db.migrate()
        return store, IntakeQueue(db, root / "photos")

    with ThreadPoolExecutor(max_workers=1) as pool:
        store, queue = pool.submit(asyncio.run, seed()).result()
    settings = load_settings({
        "PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
        "BOM_DB_PATH": str(root / "bom.db"), "MEDIA_DIR": str(root / "media"),
    })
    app_settings.save({"assistant_engine": "api"})
    assistant_api.save_key(root, KEY)

    async def fake_suggest(api_key, model, part, boxes, legend):
        assert api_key == KEY
        return dict(ANSWER)

    # "Suggest a box" is one API call: answered here, nothing leaves the machine.
    patch.setattr(assistant_api, "suggest_box", fake_suggest)
    app = create_app(settings, queue=queue)
    fake = fa.FakeAnthropic(_never)
    app.state.chat_client = fake.factory()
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
    h = Hub(f"http://127.0.0.1:{port}", root, app, ids, store.path, root / "bom.db")
    h.fake = fake
    for key, (_name, _where, extra) in PARTS.items():
        if extra:
            status, body = h.api(f"/api/warsztat/parts/{ids[key]}", "POST", extra)
            assert status == 200, body
    yield h
    srv.should_exit = True
    thread.join(timeout=10)
    patch.undo()


@pytest.fixture(autouse=True)
def ready_chat(hub):
    hub.ready()
    yield
    hub.ready()
    assert hub.fake.calls == []  # no job chip ever reached the model


def _new_page(browser, hub, **options):
    context = browser.new_context(locale="pl-PL", **options)
    page = context.new_page()
    page.base = hub.base + "/hub2/"
    page.add_init_script("try { localStorage.setItem('hub-lang', 'pl'); } catch (e) {}")
    page.touch = bool(options.get("has_touch"))
    return page


@pytest.fixture
def desk(browser, hub):
    page = _new_page(browser, hub, viewport={"width": 1440, "height": 900})
    yield page
    page.context.close()


@pytest.fixture
def phone(browser, hub):
    page = _new_page(browser, hub, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    yield page
    page.context.close()


# --- helpers ------------------------------------------------------------------------------


def card(page, part, ready=True):
    """Open a part card and wait until the chat state is known (the button follows it).
    The page is loaded afresh: the chat reads its state at start (and when the panel opens)."""
    page.goto(page.base + f"#/part/{part}")
    page.reload()
    page.wait_for_selector("#view .pcard .ptoolbar")
    page.wait_for_load_state("networkidle")
    want = "dialog" if ready else "menu"
    page.wait_for_function(
        "(w) => document.querySelector('#view .ptoolbar [data-act=assistant]')?.getAttribute('aria-haspopup') === w", arg=want
    )


def press(page, locator):
    if page.touch:
        locator.tap()
    else:
        locator.click()


def button(page):
    return page.locator("#view .ptoolbar [data-act=assistant]")


def open_assistant(page):
    press(page, button(page))
    page.wait_for_selector("#chat-panel:not([hidden])")
    page.wait_for_selector("#chat-chips:not([hidden])")


def chips(page):
    return [c.strip() for c in page.locator("#chat-chips .chat-jobchip").all_inner_texts()]


def chip(page, job):
    return page.locator(f"#chat-chips .chat-jobchip[data-v={job}]")


def last_card(page):
    page.wait_for_selector("#chat-log .chat-card")
    return page.locator("#chat-log .chat-card").last


def open_menu(page):
    press(page, button(page))
    page.wait_for_selector("#menu .menu")


def menu_labels(page):
    return [x.strip() for x in page.locator("#menu .menu-item").all_inner_texts()]


def menu_item(page, act):
    return page.locator(f"#menu .menu-item[data-act='{act}']")


def wait_toast(page):
    page.wait_for_selector("#toast:not([hidden]), .toast:not([hidden])")


def same_job(chat_side, menu_side, chat_part, menu_part):
    """Job kind and payload, with the part id of each side put to one name."""
    def norm(rows, part):
        text = json.dumps(rows, sort_keys=True)
        return json.loads(text.replace(f"[{part}]", "[\"PART\"]"))
    assert norm(chat_side, chat_part) == norm(menu_side, menu_part)


def chip_to_card(page, job, title_start, note=None):
    """Tap a chip (typing the note for "review") and return the card it showed."""
    before = page.locator("#chat-log .chat-card").count()
    if note is not None:
        press(page, chip(page, job))
        page.wait_for_selector("#chat-jobmark:not([hidden])")
        page.locator("#chat-input").fill(note)
        press(page, page.locator("#chat-send"))
    else:
        press(page, chip(page, job))
    page.wait_for_function("(n) => document.querySelectorAll('#chat-log .chat-card').length > n", arg=before)
    made = page.locator("#chat-log .chat-card").last
    assert made.locator(".chat-card-t").inner_text().startswith(title_start)
    assert made.get_attribute("data-state") == "pending"
    return made


def decide(page, made, what):
    press(page, made.locator(f"[data-act=chat-{what}]"))
    pid = made.get_attribute("data-pid")
    page.wait_for_function(
        "(p) => document.querySelector(`#chat-log .chat-card[data-pid='${p}']`)?.dataset.state !== 'pending'", arg=pid
    )
    return page.locator(f"#chat-log .chat-card[data-pid='{pid}']")


# --- static -------------------------------------------------------------------------------


def test_assistant_static_wiring():
    card_js, chat_js, menu_js = _read("card.js"), _read("chat.js"), _read("menu.js")
    assert "export function assistantJobs(card)" in card_js
    assert "MENUS.assistant" in card_js and "hooks.chatDone" in card_js
    assert "export const chatReady" in chat_js and "export async function openChat" in chat_js
    assert 'id="chat-chips" role="group"' in chat_js
    assert "menu.anchor.act || OPEN" in menu_js
    # the old buttons are gone from the card's markup; their actions stay for the fallback menu
    for act in OLD_ACTS:
        for name in ("card.js", "review.js", "pins.js"):
            assert f'data-act="{act}"' not in _read(name), (act, name)
    assert "card.sug_check" not in card_js and "'review.ask'" not in _read("review.js")
    # "Describe later" is not a chat job (coordinator's decision 4): it stays
    assert "act: 'pins-plan'" in _read("pins.js")  # now an item of "⋯ More: pins"
    # waiting jobs are called off with "Odwołaj"
    assert "t('common.call_off')" in _read("review.js") and "t('common.call_off')" in _read("pins.js")
    css = _read("hub.css")
    assert ".chat-chips{flex:none;display:flex;flex-wrap:wrap" in css
    assert "@media (pointer:coarse){.chat-jobchip{min-height:44px" in css
    pl, en = PL, json.loads((HUB2 / "i18n" / "en.json").read_text(encoding="utf-8"))
    for key in ("card.assistant", "card.assistant_tip", "card.ask_assistant", "menu.assistant_off",
                "menu.assistant_review", "card.datasheet_missing", "chat.job.note_cancel", "common.call_off",
                *[f"chat.job.{j}" for j in ("review", "rate", "rate_again", "datasheet", "pins", "box",
                                             "ask_note", "note_ph", "chips")]):
        assert pl.get(key) and en.get(key), key


# --- chat works: the button, the chips ---------------------------------------------------------


def test_card_has_one_assistant_button_and_no_old_assistant_buttons(desk, hub):
    card(desk, hub.ids["link"])
    bar = desk.locator("#view .pheadline .ptoolbar")
    assert bar.evaluate("(e) => [...e.children].map((c) => c.dataset.act)") == ["fields", "assistant", "menu-open"]
    b = button(desk)
    assert b.inner_text().strip() == "Asystent" and b.get_attribute("data-tip") == PL["card.assistant_tip"]
    assert b.locator("svg").count() == 1 and "pri" not in b.get_attribute("class")
    assert b.get_attribute("aria-haspopup") == "dialog" and b.get_attribute("aria-expanded") == "false"
    for act in OLD_ACTS:
        assert desk.locator(f"#view [data-act='{act}']").count() == 0, act
    assert desk.locator("#view .recheck").count() == 0
    assert desk.locator("#view [data-act=assistant]").count() >= 3  # the button + the "Ask the Assistant" links


def test_peek_has_the_same_assistant_button(desk, hub):
    desk.goto(desk.base + "#/find?q=Asystent L linki")
    desk.wait_for_selector("[data-act=part-peek]")
    desk.locator("[data-act=part-peek]").first.click()
    desk.wait_for_selector("#sheet .peekcard .ptoolbar [data-act=assistant]")
    desk.locator("#sheet .peekcard .ptoolbar [data-act=assistant]").click()
    desk.wait_for_selector("#chat-chips:not([hidden])")
    assert desk.locator("#chat-ctx").inner_text().startswith(f"część #{hub.ids['link']}")


def test_assistant_opens_the_chat_with_the_part_and_the_chips_of_its_state(desk, hub):
    card(desk, hub.ids["link"])
    open_assistant(desk)
    assert desk.locator("#chat-ctx").inner_text().startswith(f"część #{hub.ids['link']}")
    group = desk.locator("#chat-chips")
    assert group.get_attribute("role") == "group" and group.get_attribute("aria-label") == PL["chat.job.chips"]
    desk.wait_for_function("document.querySelectorAll('#chat-chips .chat-jobchip').length === 5")
    assert chips(desk) == [PL["chat.job.review"], PL["chat.job.rate"], PL["chat.job.datasheet"],
                           PL["chat.job.pins"], PL["chat.job.box"]]
    # nothing was asked of anyone by opening it
    assert hub.left(hub.ids["link"]) == {"jobs": [], "ratings": [], "plan": []}


def test_chips_follow_the_card_state(desk, hub):
    # a datasheet on file: no datasheet chip; marked "not applicable": none either
    for key in ("ds_has", "ds_none"):
        card(desk, hub.ids[key])
        open_assistant(desk)
        assert PL["chat.job.datasheet"] not in chips(desk), key
        desk.locator("[data-act=chat-close]").click()
    # no stock: no "Suggest a box"
    card(desk, hub.ids["nostock"])
    open_assistant(desk)
    assert PL["chat.job.box"] not in chips(desk)
    desk.locator("[data-act=chat-close]").click()


def test_a_rated_part_offers_rate_again_in_the_chat_and_in_the_menu(desk, hub):
    part = hub.ids["rated"]
    card(desk, part)
    assert desk.locator(f"#view .linkish[data-v='{part}:rate']").count() == 0  # rated: no empty-section link
    open_assistant(desk)
    assert PL["chat.job.rate_again"] in chips(desk) and PL["chat.job.rate"] not in chips(desk)
    hub.off("disabled")
    card(desk, part, ready=False)
    open_menu(desk)
    assert PL["chat.job.rate_again"] in menu_labels(desk)


def test_navigating_to_another_part_hides_the_chips(desk, hub):
    card(desk, hub.ids["link"])
    open_assistant(desk)
    desk.goto(desk.base + f"#/part/{hub.ids['other']}")
    desk.wait_for_function(f"document.querySelector('#chat-ctx').textContent.startsWith('część #{hub.ids['other']}')")
    desk.wait_for_selector("#chat-chips", state="hidden")
    # and back on the first part the chips do not come back on their own
    desk.goto(desk.base + f"#/part/{hub.ids['link']}")
    desk.wait_for_function(f"document.querySelector('#chat-ctx').textContent.startsWith('część #{hub.ids['link']}')")
    assert desk.locator("#chat-chips").is_hidden()


# --- chat works: each job, "Nie" then "Zrób", proved equal to the old button ---------------------


def test_review_chip_asks_for_the_note_and_zrob_queues_the_old_review_job(desk, hub):
    rc, rm = hub.ids["rev_c"], hub.ids["rev_m"]
    card(desk, rc)
    desk.wait_for_function("hub.state.card && document.querySelectorAll('#view .ptoolbar [data-act=assistant]').length === 1")
    open_assistant(desk)
    desk.wait_for_function("(t) => [...document.querySelectorAll('#chat-chips .chat-jobchip')].some((c) => c.textContent === t)",
                           arg=PL["chat.job.review"])
    posts = []
    desk.on("request", lambda r: posts.append(r.url) if r.method == "POST" and r.url.endswith("/job") else None)
    # the chip asks for the note: the assistant's line, the mark with the chip's name, the placeholder
    press(desk, chip(desk, "review"))
    desk.wait_for_selector("#chat-jobmark:not([hidden])")
    assert desk.locator("#chat-jobmark span").inner_text() == PL["chat.job.review"]
    assert desk.locator("#chat-input").get_attribute("placeholder") == PL["chat.job.note_ph"]
    assert desk.locator(".chat-msg.n.code-ask_note").inner_text().strip() == PL["chat.job.ask_note"]
    assert "on" in chip(desk, "review").get_attribute("class")
    # an empty note is not sent
    assert desk.locator("#chat-send").is_disabled()
    desk.locator("#chat-input").fill("   ")
    assert desk.locator("#chat-send").is_disabled()
    desk.locator("#chat-input").press("Enter")
    desk.wait_for_timeout(300)
    assert posts == []
    # × leaves the mode
    desk.locator("[data-act=chat-job-off]").click()
    assert desk.locator("#chat-jobmark").is_hidden() and desk.locator("#chat-notebtn").is_visible()
    assert desk.locator("#chat-input").get_attribute("placeholder") == PL["chat.input_ph"]
    # "Nie" queues nothing
    made = chip_to_card(desk, "review", "Przeanalizować ponownie:", note="To jest LM2596, nie LM2576")
    assert desk.locator("#chat-jobmark").is_hidden()  # the mode ends with the card
    assert "Twoja notatka:" in made.inner_text() and "LM2596" in made.inner_text()
    assert decide(desk, made, "reject").get_attribute("data-state") == "rejected"
    assert hub.jobs(rc) == []
    assert hub.api(f"/api/hub/parts/{rc}/review")[1]["jobs"] == []
    # "Zrób" queues the job; the card shows "the assistant is analysing" as after the old button
    made = chip_to_card(desk, "review", "Przeanalizować ponownie:", note="To jest LM2596, nie LM2576")
    assert decide(desk, made, "confirm").get_attribute("data-state") == "done"
    desk.wait_for_selector("#view .aibusy")
    assert PL["review.st.open"] in desk.locator("#view .aibusy").first.inner_text()
    chat_side = hub.jobs(rc, "review")
    assert len(chat_side) == 1 and chat_side[0]["payload"]["note"] == "To jest LM2596, nie LM2576"
    # the old way on the twin part: the fallback menu's item opens the old sheet
    hub.off("disabled")
    card(desk, rm, ready=False)
    desk.wait_for_function("document.querySelectorAll('#view [data-act=assistant]').length >= 1")
    open_menu(desk)
    desk.wait_for_function("(t) => [...document.querySelectorAll('#menu .menu-item')].some((i) => i.textContent.trim() === t)",
                           arg=PL["menu.assistant_review"])
    press(desk, menu_item(desk, "review-note"))
    desk.wait_for_function("hub.state.sheet?.kind === 'review-note'")
    desk.locator("#sheet textarea[name=note]").fill("To jest LM2596, nie LM2576")
    desk.locator("#sheet [type=submit]").click()
    desk.wait_for_function("!hub.state.sheet")
    desk.wait_for_selector("#view .aibusy")
    same_job(chat_side, hub.jobs(rm, "review"), rc, rm)


def test_rate_chip_zrob_queues_the_old_rating_request(desk, hub):
    rc, rm = hub.ids["rate_c"], hub.ids["rate_m"]
    card(desk, rc)
    open_assistant(desk)
    made = chip_to_card(desk, "rate", "Ocenić przydatność:")
    assert decide(desk, made, "reject").get_attribute("data-state") == "rejected"
    assert hub.ratings(rc) == []
    made = chip_to_card(desk, "rate", "Ocenić przydatność:")
    assert decide(desk, made, "confirm").get_attribute("data-state") == "done"
    chat_side = hub.ratings(rc)
    assert chat_side == [{"scope": "ids", "part_ids": [rc], "total": 1}]
    # the card watches the part as after the old button (the rating shows when it lands)
    assert hub.api("/api/rating/requests")[1]["requests"]
    hub.off("no_key")
    card(desk, rm, ready=False)
    open_menu(desk)
    assert PL["chat.job.rate"] in menu_labels(desk)
    press(desk, menu_item(desk, "rate-again"))
    wait_toast(desk)
    desk.wait_for_function("document.getElementById('menu').hidden")
    same_job(chat_side, hub.ratings(rm), rc, rm)


def test_datasheet_chip_zrob_queues_the_old_enrich_job(desk, hub):
    dc, dm = hub.ids["ds_c"], hub.ids["ds_m"]
    card(desk, dc)
    open_assistant(desk)
    made = chip_to_card(desk, "datasheet", "Poszukać datasheetu:")
    assert decide(desk, made, "reject").get_attribute("data-state") == "rejected"
    assert hub.jobs(dc) == []
    made = chip_to_card(desk, "datasheet", "Poszukać datasheetu:")
    assert decide(desk, made, "confirm").get_attribute("data-state") == "done"
    chat_side = hub.jobs(dc, "enrich")
    assert len(chat_side) == 1 and chat_side[0]["state"] == "open"
    hub.off("limit")
    card(desk, dm, ready=False)
    open_menu(desk)
    press(desk, menu_item(desk, "ast-datasheet-one"))
    wait_toast(desk)
    same_job(chat_side, hub.jobs(dm, "enrich"), dc, dm)


def test_datasheet_already_asked_shows_in_progress_since_and_queues_nothing(desk, hub):
    """P8.8: while the assistant has the datasheet job, the chip is inert and says since when
    (it used to be tappable and answer with a sentence); the server refuses a duplicate too."""
    part = hub.ids["ds_busy"]
    assert hub.api("/api/assistant/datasheets", "POST", {"part_ids": [part]})[0] == 200
    card(desk, part)
    open_assistant(desk)
    desk.wait_for_function(
        "document.querySelector('#chat-chips [data-v=datasheet]')?.textContent.includes('w toku od')")
    busy = chip(desk, "datasheet")
    assert busy.is_disabled()
    assert re.search(r"Znajdź datasheet — w toku od \d\d:\d\d", busy.inner_text())
    assert not chip(desk, "rate").is_disabled()  # another job of the same part stays available
    status, out = hub.api("/api/assistant/datasheets", "POST", {"part_ids": [part]})
    assert status == 409 and out["detail"].startswith("Asystent już ma to zlecenie: szukanie datasheetu")
    assert len(hub.jobs(part, "enrich")) == 1  # nothing more


def test_the_card_shows_the_assistants_last_change_as_a_quiet_stamp(desk, hub):
    part = hub.ids["other"]
    card(desk, part)
    assert desk.locator("#view .phead .aistamp").count() == 0
    agent = SqliteStore(hub.hub_db, actor="agent")
    with ThreadPoolExecutor(1) as pool:  # the test's own loop is running (Playwright)
        pool.submit(lambda: asyncio.run(agent.update_part(part, PartChanges(description="po poprawce asystenta")))).result()
    card(desk, part)
    desk.wait_for_selector("#view .phead .aistamp")
    assert re.fullmatch(r"asystent: \d\d\.\d\d, \d\d:\d\d", desk.locator("#view .phead .aistamp").inner_text().strip())


def test_pins_chip_zrob_queues_the_old_pinout_job_and_the_pins_section_shows_it(desk, hub):
    pc, pm = hub.ids["pins_c"], hub.ids["pins_m"]
    card(desk, pc)
    open_assistant(desk)
    desk.wait_for_function("document.querySelector('#chat-chips [data-v=pins]')")
    made = chip_to_card(desk, "pins", "Opisać piny:")
    assert decide(desk, made, "reject").get_attribute("data-state") == "rejected"
    assert hub.jobs(pc) == []
    made = chip_to_card(desk, "pins", "Opisać piny:")
    assert decide(desk, made, "confirm").get_attribute("data-state") == "done"
    chat_side = hub.jobs(pc, "pinout")
    assert len(chat_side) == 1
    # the pins section reloads with the waiting job, as after the old button
    desk.wait_for_function("(t) => [...document.querySelectorAll('#view .chip')].some((c) => c.textContent === t)", arg=PL["pins.job"])
    hub.off("disabled")
    card(desk, pm, ready=False)
    desk.wait_for_function("document.querySelector('#view [data-act=\"assistant\"][data-v$=\":pins\"]')")
    open_menu(desk)
    press(desk, menu_item(desk, "pins-describe"))
    desk.wait_for_function("(t) => [...document.querySelectorAll('#view .chip')].some((c) => c.textContent === t)", arg=PL["pins.job"])
    same_job(chat_side, hub.jobs(pm, "pinout"), pc, pm)


def test_box_chip_zrob_saves_the_old_plan_line_and_shows_the_proposal(desk, hub):
    bc, bm = hub.ids["box_c"], hub.ids["box_m"]
    card(desk, bc)
    open_assistant(desk)
    made = chip_to_card(desk, "box", "Zapytać asystenta o pudełko:")
    assert decide(desk, made, "reject").get_attribute("data-state") == "rejected"
    assert hub.plan(bc) == []
    made = chip_to_card(desk, "box", "Zapytać asystenta o pudełko:")
    done = decide(desk, made, "confirm")
    assert done.get_attribute("data-state") == "done" and "Asystent: A/A1" in done.inner_text()
    chat_side = hub.plan(bc)
    assert len(chat_side) == 1 and chat_side[0]["why"] == ANSWER["reason"]
    # a loose part shows the proposal on the card, as after the old button
    # (since stage 4 step 5 it is the shared place card: the assistant's row, "Here" and "Other…")
    desk.wait_for_selector("#view .chplace-card[data-key^='part:'] .chplace-sug[data-kind=assistant]")
    hub.off("disabled")  # the key stays: the question still goes out (stubbed)
    card(desk, bm, ready=False)
    open_menu(desk)
    press(desk, menu_item(desk, "part-suggest"))
    desk.wait_for_selector("#view .chplace-card[data-key^='part:'] .chplace-sug[data-kind=assistant]")
    assert hub.plan(bm) == chat_side


def test_box_chip_for_a_part_in_another_box_offers_the_same_move(desk, hub):
    part = hub.ids["box_in"]
    card(desk, part)
    open_assistant(desk)
    made = chip_to_card(desk, "box", "Zapytać asystenta o pudełko:")
    assert decide(desk, made, "confirm").get_attribute("data-state") == "done"
    # the same toast as the old "?" by the box code: the answer and "Przenieś"
    # (since P4.5 the toast's "Przenieś" is move-box "from:to": the place window, the box unfolded)
    desk.wait_for_selector("#toast [data-act=move-box]")
    move = desk.locator("#toast [data-act=move-box]")
    assert move.inner_text().strip() == PL["card.sug_move"] and re.fullmatch(r"\d+:\d+", move.get_attribute("data-v"))
    # The target box here has no compartments, so the window opens on it and the move is picked at once:
    # the window is on screen for a moment only. Sampling `hub.state.sheet` could miss it under load, so
    # every assignment to it is recorded and the test looks at the record.
    desk.evaluate(
        """() => {
          window.__sheets = [];
          let value = hub.state.sheet;
          Object.defineProperty(hub.state, 'sheet', {
            configurable: true, enumerable: true,
            get: () => value,
            set: (v) => { value = v; window.__sheets.push(v ? {kind: v.kind, sel: v.sel ?? null} : null); },
          });
        }"""
    )
    move.click()
    desk.wait_for_function("window.__sheets.some((s) => s && s.kind === 'choose-place' && s.sel != null)")


# --- chat cannot work: the fallback menu ------------------------------------------------------------


@pytest.mark.parametrize("how", ["disabled", "no_key", "limit"])
def test_fallback_menu_has_the_note_and_the_old_actions(desk, hub, how):
    hub.off(how)
    card(desk, hub.ids["link"], ready=False)
    b = button(desk)
    assert b.get_attribute("aria-haspopup") == "menu"
    open_menu(desk)
    assert b.get_attribute("aria-expanded") == "true"
    note = desk.locator("#menu .menu-note").inner_text()
    reason = {"disabled": "czat jest wyłączony", "no_key": "brakuje klucza API", "limit": PL["chat.spend_over"]}[how]
    assert note == PL["menu.assistant_off"].replace("{reason}", reason)
    desk.wait_for_function("document.querySelectorAll('#menu .menu-item').length === 5")
    assert menu_labels(desk) == [PL["menu.assistant_review"], PL["chat.job.rate"], PL["chat.job.datasheet"],
                                 PL["chat.job.pins"], PL["chat.job.box"]]
    acts = desk.locator("#menu .menu-item").evaluate_all("(els) => els.map((e) => e.dataset.act)")
    assert acts == OLD_ACTS
    assert desk.locator("#menu .menu-item[data-act=part-suggest]").get_attribute("data-v") == str(hub.ids["link"])
    assert desk.locator("#chat-panel").is_hidden()


def test_fallback_menu_works_by_keyboard(desk, hub):
    hub.off("disabled")
    card(desk, hub.ids["link"], ready=False)
    desk.wait_for_function("document.querySelector('#view [data-act=\"assistant\"][data-v$=\":pins\"]')")
    b = button(desk)
    b.focus()
    desk.keyboard.press("Enter")
    desk.wait_for_selector("#menu .menu")
    active = "document.activeElement.textContent.trim()"
    assert desk.evaluate(active) == PL["menu.assistant_review"]
    desk.keyboard.press("ArrowDown")
    assert desk.evaluate(active) == PL["chat.job.rate"]
    desk.keyboard.press("End")
    assert desk.evaluate(active) == PL["chat.job.box"]
    desk.keyboard.press("Escape")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert desk.evaluate("document.activeElement.dataset.act") == "assistant"
    assert desk.evaluate("document.activeElement.dataset.v") == str(hub.ids["link"])
    assert b.get_attribute("aria-expanded") == "false"
    # Enter on an item runs the old action (here: the old review sheet)
    b.focus()
    desk.keyboard.press("Enter")
    desk.wait_for_selector("#menu .menu")
    desk.keyboard.press("Enter")
    desk.wait_for_function("hub.state.sheet?.kind === 'review-note'")


def test_the_button_follows_the_chat_state_without_a_reload(desk, hub):
    card(desk, hub.ids["link"])
    hub.off("disabled")
    # the chat reads its state when the panel opens: open and close it once
    desk.locator("#chat-fab").click()
    desk.wait_for_selector("#chat-off:not([hidden])")
    desk.wait_for_function("document.querySelector('#view .ptoolbar [data-act=assistant]').getAttribute('aria-haspopup') === 'menu'")
    desk.locator("[data-act=chat-close]").click()
    open_menu(desk)
    assert desk.locator("#menu .menu-note").count() == 1


# --- "Ask the Assistant" links -------------------------------------------------------------------


def test_ask_links_open_the_same_control_with_the_job_highlighted_and_queue_nothing(desk, hub):
    part = hub.ids["link"]
    card(desk, part)
    desk.wait_for_function("document.querySelector('#view [data-act=\"assistant\"][data-v$=\":pins\"]')")
    for job in ("rate", "datasheet", "pins"):
        link = desk.locator(f"#view .linkish[data-act=assistant][data-v='{part}:{job}']")
        assert link.inner_text().strip() == PL["card.ask_assistant"], job
        link.click()
        desk.wait_for_selector("#chat-chips:not([hidden])")
        desk.wait_for_function("(j) => document.activeElement?.dataset.v === j", arg=job)
        on = desk.locator("#chat-chips .chat-jobchip.on")
        assert on.count() == 1 and on.get_attribute("data-v") == job
        desk.locator("[data-act=chat-close]").click()
    assert desk.locator("#chat-log .chat-card").count() == 0
    assert hub.left(part) == {"jobs": [], "ratings": [], "plan": []}
    # with the chat off: the fallback menu opens on the button, the job's item focused
    hub.off("disabled")
    card(desk, part, ready=False)
    desk.wait_for_function("document.querySelector('#view [data-act=\"assistant\"][data-v$=\":pins\"]')")
    desk.locator(f"#view .linkish[data-v='{part}:pins']").click()
    desk.wait_for_selector("#menu .menu")
    assert desk.evaluate("document.activeElement.dataset.act") == "pins-describe"
    desk.keyboard.press("Escape")
    desk.wait_for_function("document.getElementById('menu').hidden")
    assert hub.left(part) == {"jobs": [], "ratings": [], "plan": []}


def test_waiting_jobs_are_called_off_with_odwolaj(desk, hub):
    part = hub.ids["link"]
    planned = hub.api(f"/api/hub/parts/{part}/module-def/describe", "POST", {"at": "2030-01-01T10:00:00+00:00"})[1]
    try:
        card(desk, part)
        desk.wait_for_selector("#view [data-act=pins-cancel]")
        assert desk.locator("#view [data-act=pins-cancel]").inner_text().strip() == PL["common.call_off"]
        # "Describe later" stays where it is (decision 4)
        assert desk.locator("#view [data-act=pins-plan]").count() == 1
    finally:
        hub.api(f"/api/hub/module-def-jobs/{planned['job']['id']}", "DELETE")


# --- phone ---------------------------------------------------------------------------------------


HIT = """(el) => { const r = el.getBoundingClientRect(); const b = getComputedStyle(el, '::before');
  return {w: r.width, h: r.height, bw: parseFloat(b.width) || 0, bh: parseFloat(b.height) || 0, right: r.right, left: r.left,
          clipped: el.scrollWidth > el.clientWidth + 1}; }"""


def test_phone_button_and_chips_are_big_enough_and_nothing_is_clipped(phone, hub):
    card(phone, hub.ids["link"])
    m = button(phone).evaluate(HIT)
    assert max(m["h"], m["bh"]) >= 43.9 and max(m["w"], m["bw"]) >= 43.9, m
    assert m["left"] >= 0 and m["right"] <= 390 and not m["clipped"], m
    assert phone.evaluate("document.documentElement.scrollWidth") <= 391
    open_assistant(phone)
    phone.wait_for_function("document.querySelectorAll('#chat-chips .chat-jobchip').length === 5")
    for c in phone.locator("#chat-chips .chat-jobchip").all():
        r = c.evaluate(HIT)
        assert r["h"] >= 43.9 and r["w"] >= 43.9 and r["left"] >= 0 and r["right"] <= 390 and not r["clipped"], r
    # the review chip's note mode on a phone: the mark fits, sending is a tap
    press(phone, chip(phone, "review"))
    phone.wait_for_selector("#chat-jobmark:not([hidden])")
    mark = phone.locator("#chat-jobmark").bounding_box()
    assert mark["x"] >= 0 and mark["x"] + mark["width"] <= 390


def test_phone_fallback_menu_is_a_sheet_with_the_note(phone, hub):
    hub.off("no_key")
    card(phone, hub.ids["link"], ready=False)
    open_menu(phone)
    assert phone.locator("#menu .menu-note").is_visible()
    phone.wait_for_function("document.querySelectorAll('#menu .menu-item').length === 5")
    for item in phone.locator("#menu .menu-item").all():
        box = item.bounding_box()
        assert box["height"] >= 44 and box["x"] >= 0 and box["x"] + box["width"] <= 390


SLOW_JOB = """(() => {
  const original = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    if (/\\/api\\/chat\\/conversations\\/\\d+\\/job$/.test(url)) return new Promise((ok) => setTimeout(ok, 1500)).then(() => original(input, init));
    return original(input, init);
  };
})();"""


def test_chips_are_disabled_while_a_job_is_being_posted(desk, hub):
    desk.add_init_script(SLOW_JOB)
    card(desk, hub.ids["other"])
    open_assistant(desk)
    press(desk, chip(desk, "rate"))
    desk.wait_for_function("[...document.querySelectorAll('#chat-chips .chat-jobchip')].every((c) => c.disabled)")
    made = last_card(desk)
    desk.wait_for_function("[...document.querySelectorAll('#chat-chips .chat-jobchip')].every((c) => !c.disabled)")
    assert made.get_attribute("data-state") == "pending"
    decide(desk, made, "reject")
    assert hub.ratings(hub.ids["other"]) == []
