"""P8B.1 in hub2: external agents' keys in Settings -> Assistant, the origin label on external questions.

The key routes are stubbed in the page (the backend is written separately); the rest is the hub of
`tests/test_hub2_chat_e2e.py`. Skipped when Chromium is missing."""

import json

import pytest

from tests.test_hub2_chat import go, open_chat
from tests.test_hub2_questions_ui import ask  # noqa: F401
from tests.test_hub2_chat_e2e import (  # noqa: F401  (fixtures are used by name)
    _page,
    browser,
    live,
)

# Every new text of this stage (P8B.1); `tests/test_hub2_ui.py` registers them as stage texts.
AGENT_KEYS_TEXTS = tuple(
    f"agk.{k}" for k in (
        "title", "hint", "unavailable", "none", "scope_read", "scope_propose", "scope_read_hint",
        "scope_propose_hint", "last", "never", "open", "revoked", "revoke", "revoke_confirm",
        "revoked_toast", "new", "new_title", "name", "name_ph", "scope", "create", "done_title",
        "once", "secret", "address", "copy", "copied", "guide", "finish",
    )
)

SECRET = "hlk_TESTSECRET_abcdefghijklmnopqrstuvwxyz0123456789"


def key(i, name, scope="read", **kw):
    row = {"id": i, "name": name, "scope": scope, "prefix": f"hlk_{i}abcd", "created_at": "2026-11-20T10:00:00",
           "last_used_at": None, "revoked_at": None, "uses": 0, "open_proposals": 0}
    row.update(kw)
    return row


class Keys:
    """The stubbed routes; `calls` records what the page sent."""

    def __init__(self, rows):
        self.rows, self.calls, self.fail = rows, [], None

    def install(self, page):
        page.route("**/api/hub/agent-keys**", self.handle)

    def handle(self, route):
        req = route.request
        path = req.url.split("/api/hub/agent-keys", 1)[1].split("?")[0]
        body = json.loads(req.post_data) if req.post_data else None
        self.calls.append((req.method, path, body))
        if req.method == "GET":
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"keys": self.rows, "endpoint_path": "/agent-mcp/"}))
        if path.endswith("/revoke"):
            i = int(path.strip("/").split("/")[0])
            for r in self.rows:
                if r["id"] == i:
                    r["revoked_at"] = "2026-11-27T12:00:00"
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"key": {}}))
        if self.fail:
            return route.fulfill(status=422, content_type="application/json", body=json.dumps({"detail": self.fail}))
        new = key(9, body["name"], body["scope"])
        self.rows.insert(0, new)
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"key": new, "secret": SECRET}))


def rows():
    return [
        key(1, "Perplexity", "propose", last_used_at="2026-11-26T14:05:00", open_proposals=2),
        key(2, "Claude web", "read"),
        key(3, "Stary", "read", revoked_at="2026-11-20T09:00:00"),
    ]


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


def open_block(page, keys):
    keys.install(page)
    page.goto(page.base + "#/settings/assistant")
    page.wait_for_selector("#agent-keys .agk-row")
    return page.locator("#agent-keys")


def no_hscroll(page):
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def test_list_renders_keys(desk):
    keys = Keys(rows())
    block = open_block(desk, keys)
    first = block.locator('.agk-row[data-key="1"]').inner_text()
    assert "Perplexity" in first and "odczyt i propozycje" in first and "hlk_1abcd…" in first
    assert "ostatnio: 26.11, 14:05" in first and "2" in first
    assert "jeszcze nieużyty" in block.locator('.agk-row[data-key="2"]').inner_text()
    assert "tylko odczyt" in block.locator('.agk-row[data-key="2"]').inner_text()
    gone = block.locator('.agk-row[data-key="3"]')
    assert "odwołany 20.11" in gone.inner_text() and gone.locator("[data-act=agk-revoke]").count() == 0
    assert block.locator("[data-act=agk-revoke]").count() == 2
    no_hscroll(desk)


def test_phone_no_horizontal_scroll_both_themes(phone):
    keys = Keys(rows())
    open_block(phone, keys)
    no_hscroll(phone)
    phone.evaluate("localStorage.setItem('hub-theme', 'dark')")
    phone.reload()
    phone.wait_for_selector("#agent-keys .agk-row")
    no_hscroll(phone)


def test_create_shows_secret_once_and_closing_clears_it(desk):
    keys = Keys(rows())
    block = open_block(desk, keys)
    block.locator("[data-act=agk-new]").click()
    sheet = desk.locator("#sheet")
    sheet.locator("input[name=name]").wait_for()
    assert sheet.locator("input[name=scope][value=read]").is_checked()
    sheet.locator("input[name=name]").fill("Nowy agent")
    sheet.locator("input[name=scope][value=propose]").check()
    sheet.locator("button[type=submit]").click()
    secret = sheet.locator("#agk-secret")
    secret.wait_for()
    assert secret.input_value() == SECRET and secret.get_attribute("readonly") is not None
    assert "Ten klucz widzisz tylko teraz. Hub przechowuje tylko jego skrót." in sheet.inner_text()
    assert sheet.locator("#agk-address").input_value() == desk.evaluate("location.origin") + "/agent-mcp/"
    assert "podlaczenie-agenta-zewnetrznego.md" in sheet.inner_text()
    assert ("POST", "", {"name": "Nowy agent", "scope": "propose"}) in keys.calls
    no_hscroll(desk)
    sheet.locator(".btn.pri[data-act=sheet-close]").click()
    desk.wait_for_selector("#sheet", state="hidden")
    assert SECRET not in desk.content()
    assert desk.locator("#agent-keys .agk-row").count() == 4
    block.locator("[data-act=agk-new]").click()
    desk.locator("#sheet input[name=name]").wait_for()
    assert desk.locator("#agk-secret").count() == 0 and SECRET not in desk.content()


def test_create_error_shows_server_detail(desk):
    keys = Keys(rows())
    keys.fail = "Najwyżej 20 aktywnych kluczy."
    block = open_block(desk, keys)
    block.locator("[data-act=agk-new]").click()
    desk.locator("#sheet input[name=name]").fill("X")
    desk.locator("#sheet button[type=submit]").click()
    desk.wait_for_selector("#sheet [role=alert]")
    assert "Najwyżej 20 aktywnych kluczy." in desk.locator("#sheet").inner_text()
    assert desk.locator("#agk-secret").count() == 0


def test_revoke_needs_confirmation_and_calls_the_right_url(desk):
    keys = Keys(rows())
    block = open_block(desk, keys)
    btn = block.locator('[data-act=agk-revoke][data-v="2"]')
    btn.click()
    desk.wait_for_selector('[data-act=agk-revoke].armed')
    desk.wait_for_timeout(600)
    assert not [c for c in keys.calls if c[0] == "POST"]
    btn.click()
    desk.wait_for_selector('.agk-row[data-key="2"].gone')
    assert ("POST", "/2/revoke", {}) in keys.calls
    assert "odwołany 27.11" in desk.locator('.agk-row[data-key="2"]').inner_text()


def test_external_question_card_says_from_whom(desk, live):
    ask(live, "Czy to ta sama część co #126?", about=["#126"])

    def patch(route):
        response = route.fetch()
        data = response.json()
        for q in data.get("questions", []):
            q["origin"] = {"kind": "external", "name": "Perplexity", "prefix": "hlk_1abcd"}
        route.fulfill(response=response, json=data)

    desk.route("**/api/hub/questions?*", patch)
    desk.route("**/api/hub/questions", patch)
    go(desk, "#/find")
    open_chat(desk)
    card = desk.locator(".chat-q")
    card.first.wait_for()
    text = card.first.inner_text()
    assert "od: Perplexity" in text
    assert card.first.locator(".chat-q-answers .btn").count() >= 1
