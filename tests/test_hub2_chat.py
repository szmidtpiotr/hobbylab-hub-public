"""Stage 2 of the hub2 rollout, front end: the chat panel (P2.1-P2.7).

Two levels, like `tests/test_hub2_stage1.py`:

* static: the wiring is there (actions in one table with the `chat-` prefix,
  texts in both languages, storage keys, the stylesheet rules that keep the
  button clear of the tab bar);
* browser: the panel really behaves, driven by headless Chromium against the
  throw-away server of stage 1. The chat API is mocked in the browser
  (`ChatMock`) because the server routes are written by someone else at the
  same time; a later end-to-end file can reuse `ChatMock.install` or skip it
  and talk to the real routes with a fake model.
"""

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from scripts.hub_inventory import js_action_tables_of
from tests.test_hub2_stage1 import (  # noqa: F401  (fixtures are used by name)
    _api,
    _api_post,
    _hash,
    _rules,
    browser,
    server,
)

HUB = Path(__file__).resolve().parent.parent / "pwa" / "hub"
HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"


def _read(name: str) -> str:
    return (HUB2 / name).read_text(encoding="utf-8")


def _texts(code: str) -> dict:
    return json.loads((HUB2 / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


PL = _texts("pl")

# --- static: wiring ----------------------------------------------------------

NEW_TEXTS = [
    "chat.q.title",
    "chat.q.fab",
    "chat.q.card_label",
    "chat.q.more",
    "chat.q.fewer",
    "chat.q.gone",
    "chat.q.other",
    "chat.q.other_label",
    "chat.q.send",
    "chat.q.skip",
    "chat.q.undo",
    "chat.q.undo_what",
    "chat.q.answered",
    "chat.q.failed",
    "chat.q.src_api",
    "chat.q.src_mcp",
    "chat.q.from_external",
    "chat.off.bench_offline",
    "chat.off.bench_claude",
    "chat.off.bench_old",
    "chat.q.fix_title",
    "chat.win.reset",
    "chat.win.reset_tip",
    "chat.win.drag",
    "chat.mic.start",
    "chat.mic.stop",
    "chat.mic.ph",
    "chat.mic.working",
    "chat.mic.secs",
    "chat.mic.denied",
    "chat.mic.failed",
    "chat.mic.empty",
    "chat.mic.nospeech",
    "chat.mic.listening",
    "chat.mic.hearing",
    "chat.title",
    "chat.open",
    "chat.open_unread",
    "chat.close",
    "chat.new",
    "chat.history",
    "chat.history_back",
    "chat.history_title",
    "chat.history_empty",
    "chat.conv_untitled",
    "chat.conv_count",
    "chat.hint_empty",
    "chat.input_label",
    "chat.input_ph",
    "chat.send",
    "chat.stop",
    "chat.note_open",
    "chat.note_ph",
    "chat.note_mode",
    "chat.note_cancel",
    "chat.note_tag",
    "chat.ctx_aria",
    "chat.chip.part",
    "chat.chip.unit",
    "chat.chip.box",
    "chat.chip.project",
    "chat.chip.pick",
    "chat.chip.assembly",
    "chat.chip.find",
    "chat.chip.find_all",
    "chat.chip.filters",
    "chat.chip.screen",
    "chat.screen.find",
    "chat.screen.boxes",
    "chat.screen.sort",
    "chat.screen.projects",
    "chat.screen.shopping",
    "chat.screen.module",
    "chat.screen.settings",
    "chat.screen.welcome",
    "chat.screen.assistant",
    "chat.screen.history",
    "chat.screen.recovery",
    "chat.screen.manual",
    "chat.screen.series",
    "chat.screen.add",
    "chat.screen.soon",
    "chat.screen.notfound",
    "chat.screen.other",
    "chat.status.tool",
    "chat.status.think",
    "chat.status.wait",
    "chat.status.remote",
    "chat.status.stopping",
    "chat.status.loading",
    "chat.err.api",
    "chat.err.auth",
    "chat.err.overloaded",
    "chat.err.rate",
    "chat.err.network",
    "chat.err.offline",
    "chat.err.not_ready",
    "chat.err.note",
    "chat.retry",
    "chat.stronger",
    "chat.stopped_tag",
    "chat.model.haiku",
    "chat.model.sonnet",
    "chat.model.opus",
    "chat.tier.fast",
    "chat.tier.careful",
    "chat.tier.design",
    "chat.model_tip",
    "chat.escalated",
    "chat.card.do",
    "chat.card.no",
    "chat.card.undo",
    "chat.card.expires",
    "chat.card.done",
    "chat.card.rejected",
    "chat.card.expired",
    "chat.card.failed",
    "chat.card.undone",
    "chat.card.issue",
    "chat.off.disabled",
    "chat.off.engine",
    "chat.off.no_key",
    "chat.off.store",
    "chat.off.unavailable",
    "chat.off.settings",
    "chat.spend",
    "chat.spend_free",
    "chat.spend_over",
    "set.chat.title",
    "set.chat.hint",
    "set.chat.enabled",
    "set.chat.limit",
    "set.chat.limit_hint",
    "set.chat.models",
    "set.chat.model_fast",
    "set.chat.model_fast_hint",
    "set.chat.model_careful",
    "set.chat.model_careful_hint",
    "set.chat.model_design",
    "set.chat.model_design_hint",
    "set.chat.models_hint",
    "set.chat.prices",
    "set.chat.prices_hint",
    "set.chat.price_input",
    "set.chat.price_output",
    "set.chat.price_cache_read",
    "set.chat.price_cache_write",
    "set.chat.price_incomplete",
    "set.chat.repo",
    "set.chat.repo_hint",
    "set.chat.usage",
    "set.chat.usage_total",
    "set.chat.usage_none",
    "set.chat.usage_row",
    "set.chat.usage_hint",
    "set.chat.notes",
    "set.chat.notes_hint",
    "set.chat.unavailable",
    # stage 3B, P3.13: the part card's jobs as chips in the chat
    "chat.job.ask_note",
    "chat.job.note_ph",
    "chat.job.chips",
    "chat.job.note_cancel",
    # stage 8A, piece 4: the chip of a queue thing, an order and a bench photo
    "chat.chip.item",
    "chat.chip.order",
    "chat.chip.photo",
]


def test_every_new_chat_text_exists_in_polish_and_english():
    pl, en = _texts("pl"), _texts("en")
    assert len(NEW_TEXTS) == len(set(NEW_TEXTS))
    for key in NEW_TEXTS:
        assert pl.get(key) and en.get(key), key
        # Same placeholders in both languages ({name}, {n}, {code}); plural forms
        # are a dict of strings (one / few / many / other).
        flat = lambda v: " ".join(v.values()) if isinstance(v, dict) else v
        assert set(re.findall(r"{(\w+)}", flat(pl[key]))) == set(
            re.findall(r"{(\w+)}", flat(en[key]))
        ), key
        assert key.startswith(("chat.", "set.chat.")), key
        assert re.fullmatch(r"[a-z0-9_.]+", key), key


def test_every_chat_text_used_in_the_code_is_in_the_list():
    # A key the code uses must be a new key of this stage (the list is what the
    # UI test expects hub2 to have beyond the old frontend).
    code = _read("chat.js") + _read("settings.js")
    used = set(re.findall(r"""['"`]((?:set\.)?chat\.[a-z_.0-9]+)['"`]""", code))
    prefixes = set(re.findall(r"""t\(`((?:set\.)?chat\.[a-z_.]+)\$\{""", code))
    assert used - set(NEW_TEXTS) == set()
    for prefix in prefixes:
        assert any(k.startswith(prefix) for k in NEW_TEXTS), prefix
    # ...and every listed key is really used somewhere (no dead texts).
    for key in NEW_TEXTS:
        assert key in used or any(key.startswith(p) for p in prefixes), key


def test_chat_actions_live_in_one_table_with_the_chat_prefix():
    source = _read("chat.js")
    tables = js_action_tables_of(source)
    assert len(tables) == 1 and tables[0][0] == "actions"
    names = [name for name, _ in tables[0][1]]
    assert len(names) >= 14 and len(names) == len(set(names))
    for name in names:
        assert re.fullmatch(r"chat-[a-z0-9-]+", name), name
        assert not name.startswith(("cam-", "cs-", "rec2-", "tst-", "bat-")), name
    # Written as a quoted key followed by `(` or `async (`, like the other tables.
    key = re.compile(r"^\s*'([a-z0-9-]+)':\s*(?:async\s*)?\(", re.M)
    assert sorted(key.findall(source)) == sorted(names)
    # The shell spreads it into ACTIONS, and no other module owns these names.
    assert "...chatActions," in _read("hub.js")
    for path in HUB2.glob("*.js"):
        if path.name != "chat.js":
            for _label, entries in js_action_tables_of(path.read_text(encoding="utf-8")):
                for other, _line in entries:
                    assert not other.startswith("chat-"), (path.name, other)
    # Every data-act the panel writes has an action.
    acts = set(re.findall(r'data-act="(chat-[a-z0-9-]+)"', source))
    assert acts and acts <= set(names), acts - set(names)


def test_chat_code_has_no_polish_letters_and_no_old_location():
    # (the stage-wide check in test_hub2_ui.py covers the other modules)
    code = _read("chat.js")
    assert not re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", code)
    assert "/hub/" not in _read("chat.js").replace("/api/hub/", "")
    assert "/hub/" not in _rules(_read("hub.css"))


def test_chat_storage_keys_are_new_hub2_keys():
    source = _read("chat.js")
    keys = re.findall(
        r"""(?:_KEY|LS|PREFIX|KEY)\w*\s*=\s*['"]([\w.-]+)['"]""", source
    )
    assert sorted(keys) == [
        "hub2-chat-conversation",
        "hub2-chat-draft",
        "hub2-chat-open",
        "hub2.chat.window",  # P9.4: the desk window's {x, y, w, h}
    ]
    # No other literal key goes to storage.
    assert not re.search(r"""localStorage\.(?:get|set)Item\(\s*['"]""", source)


def test_index_version_is_current_in_both_places():
    index = _read("index.html")
    assert re.findall(r"\?v=(\d+)", index) == ["235", "235"]


def test_chat_host_is_created_in_the_body_outside_the_redrawn_roots():
    index, source = _read("index.html"), _read("chat.js")
    assert "chat" not in index.lower().replace("chat-", "x")
    assert "document.body.append(host)" in source
    shell = _read("hub.js")
    # The shell's roots are the only things hub.js redraws with innerHTML.
    roots = re.search(r"const FOCUS_ROOTS = '([^']+)'", shell).group(1)
    assert "chat" not in roots
    # The panel's own actions never ask for a redraw of the page.
    block = source[source.index("export const actions = {") :]
    block = block[: block.index("\n};")]
    assert "return true" not in block
    assert block.count("return false") >= 14


def test_old_frontend_got_none_of_the_chat():
    for path in HUB.glob("*"):
        if path.suffix in {".js", ".css", ".html", ".json"}:
            text = path.read_text(encoding="utf-8")
            assert "chat-host" not in text and "chat.js" not in text, path.name


def test_chat_button_is_clear_of_the_tab_bar_in_the_stylesheet():
    css = _rules(_read("hub.css"))
    # The tab bar's height: 6 px padding + 52 px tab + max(10 px, safe area).
    assert re.search(r"\.tabs\{[^}]*padding:6px 6px max\(10px,env\(safe-area-inset-bottom\)\)", css)
    assert re.search(r"\.tab\{[^}]*min-height:52px", css)
    assert "--chat-tabs:calc(58px + max(10px,env(safe-area-inset-bottom)))" in css
    phone = css[css.rindex("@media (max-width:700px){\n  .chat-fab") :]
    assert re.search(r"\.chat-fab\{[^}]*bottom:var\(--chat-bottom,calc\(var\(--chat-tabs\) \+ 10px\)\)", phone)
    # Above a screen's sticky action bar the button moves up.
    assert re.search(r"body:has\(\.content \.actbar\) \.chat-fab\{bottom:var\(--chat-bottom,calc\(var\(--chat-tabs\) \+ var\(--actbar-lift,90px\)\)\)", phone)
    # Stacking: over the tab bar (10) and the action bar (9), under the page's
    # own sheet (30); the phone sheet is over it and under a toast (40).
    assert re.search(r"\.chat-fab\{[^}]*z-index:20", css)
    assert re.search(r"\.chat-panel\{[^}]*z-index:20", css)
    assert re.search(r"\.chat-panel\{[^}]*z-index:35", phone)
    assert re.search(r"\.chat-panel\{[^}]*env\(safe-area-inset-top\)", phone)
    assert ":root[data-motion=off] .bcell.hl.pulse{animation:none}" in css


# --- the mocked chat API -----------------------------------------------------


def user_msg(mid=30, text="gdzie lezy ta czesc?", chip="część #126 · P412", **kw):
    return {
        "id": mid, "role": "user", "kind": "text", "text": text, "at": "2026-11-24T18:03:11+00:00",
        "chip": chip, "tier": "", "model": "", "links": [], "proposals": [], "cost_usd": 0,
        "stopped": False, "superseded": False, "code": "", "escalated": None, **kw,
    }  # fmt: skip


def answer_msg(mid=31, text="Gotowe.", tier="fast", model="claude-haiku-5-5", **kw):
    return {
        "id": mid, "role": "assistant", "kind": "answer", "text": text, "at": "2026-11-24T18:03:12+00:00",
        "chip": "", "tier": tier, "model": model, "links": [], "proposals": [], "cost_usd": 0.0004,
        "stopped": False, "superseded": False, "code": "", "escalated": None, **kw,
    }  # fmt: skip


def notice_msg(mid=40, text="Notatka.", code="", **kw):
    return {**answer_msg(mid, text, tier="", model="", cost_usd=0), "kind": "notice", "code": code, **kw}


def link(raw, kind, label, href):
    return {"raw": raw, "kind": kind, "label": label, "href": href}


def proposal(pid=12, state="pending", **kw):
    return {
        "id": pid, "conversation_id": 8, "kind": "take", "title": "Wziąć 3 szt.",
        "lines": ["HC-SR501 czujnik ruchu PIR · #126 · P412", "Ilość: 10 → 7"], "state": state,
        "expires_at": "2026-11-24T18:33:11+00:00", "result": {"text": "", "url": ""},
        "can_undo": False, **kw,
    }  # fmt: skip


def start(user=None, tier="fast", model="claude-haiku-5-5"):
    return {"t": "start", "user_message": user or user_msg(), "message_id": 31, "tier": tier, "model": model}


def delta(text):
    return {"t": "delta", "text": text}


def done(message=None, spend=None):
    return {"t": "done", "message": message or answer_msg(), "spend": spend or SPEND}


SPEND = {"today_usd": 0.0313, "limit_usd": 1.0, "over": False}
STATE_OK = {
    "enabled": True, "ready": True, "reason": "", "engine": "api",
    "models": {"fast": "claude-haiku-5-5", "careful": "claude-sonnet-5-5", "design": "claude-opus-5-5"},
    "spend": SPEND, "github": {"configured": True, "repo": "szmidtpiotr/BOM_Manager"}, "proposal_ttl_s": 1800,
}  # fmt: skip
SETTINGS = {
    "enabled": True, "daily_limit_usd": 1.0,
    "models": {"fast": "claude-haiku-5-5", "careful": "claude-sonnet-5-5", "design": "claude-opus-5-5"},
    "prices": {
        "claude-haiku-5-5": {"input": 0.1, "output": 0.5, "cache_read": 0.01, "cache_write": 0.125},
        "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.1, "cache_write": 2.5},
        "claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.2, "cache_write": 5.0},
    },
    "issue_repo": "szmidtpiotr/BOM_Manager",
    "spend": SPEND,
    "usage_today": [
        {"model": "claude-haiku-5-5", "answers": 12, "input": 34000, "cache_read": 120000,
         "cache_write": 9000, "output": 2100, "cost_usd": 0.0061},
    ],
}  # fmt: skip
SETTINGS["defaults"] = {k: SETTINGS[k] for k in ("enabled", "daily_limit_usd", "models", "prices", "issue_repo")}


class ChatMock:
    """The chat routes of the contract, answered inside the browser.

    `stream` is a queue: each POST .../messages takes the next entry, which is a
    list of events (an NDJSON body) or `(status, json)` for an HTTP refusal;
    when the queue is empty it answers with a short normal answer.
    """

    def __init__(self, **opts):
        self.state = {**STATE_OK, **opts.pop("state", {})}
        self.stream = list(opts.pop("stream", []))
        self.conversations = opts.pop("conversations", {})  # id -> {"conversation", "messages", "busy"}
        self.listing = opts.pop("listing", [])
        self.proposals = opts.pop("proposals", {})  # (pid, verb) -> (status, json)
        self.settings = json.loads(json.dumps(opts.pop("settings", SETTINGS)))
        self.settings_status = opts.pop("settings_status", 200)
        self.notes = opts.pop("notes", [])
        self.note_reply = opts.pop("note_reply", None)
        self.busy_polls = opts.pop("busy_polls", 0)  # GET conversation says busy this many times
        self.calls = []  # (method, path, body)
        self.next_id = 8
        assert not opts, opts

    # -- helpers for tests
    def posts(self, suffix):
        return [b for m, p, b in self.calls if m == "POST" and p.endswith(suffix)]

    def count(self, method, suffix):
        return sum(1 for m, p, _ in self.calls if m == method and p.endswith(suffix))

    def install(self, page):
        page.route("**/api/chat/**", self._handle)
        return self

    # -- the routes
    def _json(self, route, data, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(data))

    def _handle(self, route):
        req = route.request
        path = urlparse(req.url).path[len("/api/chat") :]
        body = json.loads(req.post_data) if req.post_data else None
        self.calls.append((req.method, path, body))
        m = req.method
        if path == "/state":
            return self._json(route, self.state)
        if path == "/notes":
            return self._json(route, {"notes": self.notes})
        if path == "/settings":
            if self.settings_status != 200:
                return self._json(route, {"detail": "nope"}, self.settings_status)
            if m == "PUT":
                for key, value in body.items():
                    if key == "prices":
                        self.settings["prices"].update(value)
                    else:
                        self.settings[key] = value
            return self._json(route, self.settings)
        if path == "/conversations":
            if m == "GET":
                return self._json(route, {"conversations": self.listing})
            conv = {"id": self.next_id, "title": "", "created_at": "2026-11-24T18:00:00+00:00",
                    "updated_at": "2026-11-24T18:00:00+00:00", "messages": 0}  # fmt: skip
            self.conversations[self.next_id] = {"conversation": conv, "messages": [], "busy": False}
            self.next_id += 1
            return self._json(route, conv, 201)
        found = re.fullmatch(r"/conversations/(\d+)(?:/(.*))?", path)
        if not found:
            return self._json(route, {"detail": "unknown"}, 404)
        cid, rest = int(found.group(1)), found.group(2) or ""
        conv = self.conversations.get(cid)
        if conv is None:
            return self._json(route, {"detail": "Nie ma takiej rozmowy."}, 404)
        if rest == "" and m == "GET":
            busy = conv["busy"]
            if self.busy_polls > 0:
                self.busy_polls -= 1
                busy = True
            return self._json(route, {"conversation": conv["conversation"], "messages": conv["messages"], "busy": busy})
        if rest == "stop":
            return self._json(route, {"stopped": True})
        if rest == "screen-note":
            reply = self.note_reply or [
                user_msg(50, body["text"], body["context"].get("title", ""), kind="screen_note"),
                notice_msg(51, "Zapisane jako zgłoszenie.", "screen_note", proposals=[proposal(60, kind="screen_note", title="Zgłoszenie: uwaga do ekranu")]),
            ]  # fmt: skip
            conv["messages"] += reply
            return self._json(route, {"messages": reply})
        if rest == "messages":
            return self._messages(route, conv, body)
        verb = re.fullmatch(r"proposals/(\d+)/(confirm|reject|undo)", rest)
        if verb:
            pid = int(verb.group(1))
            status, data = self.proposals.get((pid, verb.group(2)), (404, {"detail": "unknown"}))
            return self._json(route, data, status)
        return self._json(route, {"detail": "unknown"}, 404)

    def _messages(self, route, conv, body):
        item = self.stream.pop(0) if self.stream else [start(), delta("Dobrze."), done()]
        if isinstance(item, tuple):
            return self._json(route, item[1], item[0])
        for ev in item:
            if ev["t"] == "start" and not body.get("regenerate") and not body.get("retry"):
                conv["messages"].append(ev["user_message"])
            if ev["t"] in {"done", "error"} and ev.get("message"):
                conv["messages"].append(ev["message"])
        route.fulfill(
            status=200,
            content_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache"},
            body="".join(json.dumps(ev) + "\n" for ev in item),
        )


# Lets a test push the lines of a stream one by one (the mocked route above
# delivers a whole body at once), and fail or end it on purpose.
LIVE_STREAM = """
(() => {
  const original = window.fetch.bind(window);
  window.__liveOn = false;
  window.__live = null;
  window.fetch = (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    if (window.__liveOn && /\\/api\\/chat\\/conversations\\/\\d+\\/messages$/.test(url)) {
      let ctrl;
      const encoder = new TextEncoder();
      const stream = new ReadableStream({start(c) { ctrl = c; }});
      window.__live = {
        body: JSON.parse(init.body),
        push: (ev) => ctrl.enqueue(encoder.encode(JSON.stringify(ev) + '\\n')),
        end: () => ctrl.close(),
        fail: () => ctrl.error(new TypeError('network')),
      };
      init.signal?.addEventListener('abort', () => {
        try { ctrl.error(new DOMException('Aborted', 'AbortError')); } catch (e) { /* closed */ }
      });
      return Promise.resolve(new Response(stream, {status: 200, headers: {'Content-Type': 'application/x-ndjson'}}));
    }
    return original(input, init);
  };
  // Every element that ever got the "flash" class, by part id.
  window.__flashed = [];
  new MutationObserver((records) => {
    for (const r of records) if (r.target.classList?.contains('flash') && r.target.dataset?.v) window.__flashed.push(r.target.dataset.v);
  }).observe(document, {subtree: true, attributes: true, attributeFilter: ['class']});
})();
"""


@pytest.fixture
def desk(browser, server):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="pl-PL")
    page = context.new_page()
    page.base = server["base"] + "/hub2/"
    page.add_init_script(LIVE_STREAM)
    yield page
    context.close()


@pytest.fixture
def phone(browser, server):
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, locale="pl-PL"
    )
    page = context.new_page()
    page.base = server["base"] + "/hub2/"
    page.add_init_script(LIVE_STREAM)
    yield page
    context.close()


def go(page, hash_, mock=None):
    if mock is not None:
        mock.install(page)
    page.goto(page.base + hash_)
    page.wait_for_selector("#chat-fab")
    return mock


def open_chat(page):
    page.locator("#chat-fab").click()
    page.wait_for_selector("#chat-panel:not([hidden])")


def say(page, text):
    page.locator("#chat-input").fill(text)
    page.locator("#chat-send").click()


def log_text(page) -> str:
    return page.locator("#chat-log").inner_text()


def rects(page, selectors):
    return page.evaluate(
        """(sels) => sels.flatMap((s) => [...document.querySelectorAll(s)]
            .filter((e) => e.getClientRects().length)
            .map((e) => { const r = e.getBoundingClientRect();
              return {s, x: r.x, y: r.y, w: r.width, h: r.height, text: (e.textContent || '').trim().slice(0, 30)}; }))""",
        selectors,
    )


def overlap(a, b) -> bool:
    return a["x"] < b["x"] + b["w"] - 0.5 and b["x"] < a["x"] + a["w"] - 0.5 and a["y"] < b["y"] + b["h"] - 0.5 and b["y"] < a["y"] + a["h"] - 0.5


def box_ids(server):
    boxes = _api(server, "/api/warsztat/snapshot")["boxes"]
    karton = next(b for b in boxes if b["name"] == "Karton K")
    slot = next(b for b in boxes if b["name"] == "Kuweta 1")
    return karton["id"], slot["id"]


def a_test_part(server):
    return next(p["id"] for p in _api(server, "/api/warsztat/snapshot")["parts"] if p["name"].startswith("Testowy rezystor"))


# --- the button and the panel ------------------------------------------------


@pytest.mark.parametrize("hash_", ["#/find", "#/boxes", "#/part/126", "#/projects", "#/settings/assistant", "#/history", "#/add"])
def test_the_button_is_on_every_screen_and_lives_outside_the_app(desk, hash_):
    go(desk, hash_, ChatMock())
    assert desk.locator("#chat-fab").is_visible()
    assert desk.locator("#chat-fab").get_attribute("aria-label") == PL["chat.open"]
    assert desk.evaluate("document.getElementById('chat-host').parentElement === document.body")
    assert desk.evaluate("!document.getElementById('app').contains(document.getElementById('chat-host'))")


def test_open_and_close_keep_focus_where_it_belongs(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    panel = desk.locator("#chat-panel")
    assert panel.get_attribute("role") == "dialog" and panel.get_attribute("aria-label") == PL["chat.title"]
    assert desk.locator("#chat-log").get_attribute("aria-live") == "polite"
    assert desk.evaluate("document.activeElement.id") == "chat-input"
    assert desk.locator("#chat-fab").get_attribute("aria-expanded") == "true"
    desk.keyboard.press("Escape")
    desk.wait_for_selector("#chat-panel", state="hidden")
    assert desk.evaluate("document.activeElement.id") == "chat-fab"
    open_chat(desk)
    desk.locator("[data-act=chat-close]").click()
    assert not desk.locator("#chat-panel").is_visible()
    assert desk.evaluate("document.activeElement.id") == "chat-fab"
    # The button toggles on a desk, too.
    desk.locator("#chat-fab").click()
    desk.locator("#chat-fab").click()
    assert not desk.locator("#chat-panel").is_visible()


def test_icon_buttons_have_names(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    for act in ("chat-new", "chat-list", "chat-close", "chat-send"):
        assert desk.locator(f"[data-act={act}]").get_attribute("aria-label"), act
    assert desk.locator("#chat-input").get_attribute("aria-label") == PL["chat.input_label"]


def test_typed_text_survives_close_navigation_redraw_and_reload(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    desk.locator("#chat-input").fill("pierwszy wiersz")
    desk.locator("#chat-input").press("Shift+Enter")
    desk.locator("#chat-input").type("drugi")
    typed = "pierwszy wiersz\ndrugi"
    # closed and opened again
    desk.locator("[data-act=chat-close]").click()
    open_chat(desk)
    assert desk.locator("#chat-input").input_value() == typed
    # navigation: other screens redraw rail, top bar and view
    for hash_ in ("#/boxes", "#/part/126", "#/find?q=100n"):
        desk.evaluate(f"location.hash = '{hash_}'")
        desk.wait_for_function("(h) => location.hash.startsWith(h)", arg=hash_.split("?")[0])
        desk.wait_for_timeout(200)
        assert desk.locator("#chat-panel").is_visible()
        assert desk.locator("#chat-input").input_value() == typed
    # a forced redraw of everything: the language switch
    desk.locator("[data-act=lang][data-v=en]").click()
    desk.wait_for_function("document.documentElement.lang === 'en'")
    assert desk.locator("#chat-input").input_value() == typed
    assert desk.locator("#chat-fab").get_attribute("aria-label") == _texts("en")["chat.close"]
    assert desk.locator("#chat-input").get_attribute("aria-label") == _texts("en")["chat.input_label"]
    desk.locator("[data-act=lang][data-v=pl]").click()
    desk.wait_for_function("document.documentElement.lang === 'pl'")
    # a reload keeps the draft and (on a desk) the open panel
    desk.reload()
    desk.wait_for_selector("#chat-panel:not([hidden])")
    assert desk.locator("#chat-input").input_value() == typed
    assert desk.evaluate("localStorage.getItem('hub2-chat-draft')") == typed


def test_the_scroll_position_is_kept_when_the_panel_is_closed_and_reopened(desk):
    long = "\n".join(f"- wiersz {i}" for i in range(80))
    mock = ChatMock(stream=[[start(), delta("Lista:\n" + long), done(answer_msg(text="Lista:\n" + long))]])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "lista")
    desk.wait_for_selector(".chat-msg.a ul")
    desk.locator("#chat-log").evaluate("(el) => { el.scrollTop = 40; el.dispatchEvent(new Event('scroll')); }")
    desk.locator("[data-act=chat-close]").click()
    open_chat(desk)
    assert abs(desk.locator("#chat-log").evaluate("(el) => el.scrollTop") - 40) <= 2


def test_enter_sends_and_shift_enter_makes_a_new_line(desk):
    mock = ChatMock()
    go(desk, "#/find", mock)
    open_chat(desk)
    ta = desk.locator("#chat-input")
    assert desk.locator("#chat-send").is_disabled()  # nothing to send
    ta.type("a")
    ta.press("Shift+Enter")
    ta.type("b")
    assert ta.input_value() == "a\nb"
    assert not mock.posts("/messages")
    ta.press("Enter")
    desk.wait_for_selector(".chat-msg.a")
    sent = mock.posts("/messages")
    assert len(sent) == 1 and sent[0]["text"] == "a\nb"
    assert ta.input_value() == ""
    assert desk.evaluate("localStorage.getItem('hub2-chat-draft')") in (None, "")
    # a blank message is never sent
    ta.fill("   ")
    ta.press("Enter")
    desk.wait_for_timeout(150)
    assert len(mock.posts("/messages")) == 1


def test_the_context_goes_with_the_message_and_the_chip_follows_the_route(desk):
    mock = ChatMock()
    go(desk, "#/part/126", mock)
    open_chat(desk)
    assert "#126" in desk.locator("#chat-ctx").inner_text()
    say(desk, "co to jest?")
    desk.wait_for_selector(".chat-msg.a")
    ctx = mock.posts("/messages")[0]["context"]
    assert ctx["route"] == "#/part/126" and ctx["name"] == "part" and ctx["part_id"] == 126
    assert ctx["box_id"] is None and ctx["project_id"] is None and ctx["find"] is None
    assert ctx["lang"] == "pl" and ctx["version"] == "235" and ctx["sheet"] == ""
    assert ctx["viewport"] == {"w": 1440, "h": 900} and ctx["title"]
    assert "buttons" not in ctx
    desk.evaluate("location.hash = '#/boxes'")
    desk.wait_for_function("(t) => document.getElementById('chat-ctx').textContent.includes(t)", arg=PL["chat.screen.boxes"])
    # (the chip follows the address at once; the next address is set only after the
    # screen itself was drawn, as a person would)
    desk.wait_for_selector("#view .bxwrap")
    desk.evaluate("location.hash = '#/find?q=Testowy'")
    desk.wait_for_function("document.getElementById('chat-ctx').textContent.includes('Testowy')")
    say(desk, "a tu?")
    desk.wait_for_function("() => document.querySelectorAll('.chat-msg.a').length === 2")
    find = mock.posts("/messages")[1]["context"]["find"]
    assert find["q"] == "Testowy" and find["count"] == 4 and len(find["ids"]) == 4
    assert find["list"] is None and find["mount"] == "all" and find["cat"] is None


def test_the_context_names_the_queue_thing_the_order_the_tab_the_card_and_the_bench_photo(desk):
    mock = ChatMock()
    go(desk, "#/add/item/842", mock)
    desk.evaluate("document.getElementById('chat-fab').click()")  # the thing's sheet covers the page
    desk.wait_for_selector("#chat-panel:not([hidden])")
    desk.wait_for_function("document.getElementById('chat-ctx').textContent.includes('842')")
    assert desk.locator("#chat-ctx").inner_text() == "rzecz #842"
    answers = 0

    def send_now(text):  # the thing's sheet covers the page: press the button from the script
        desk.locator("#chat-input").fill(text)
        desk.evaluate("document.getElementById('chat-send').click()")

    def ask(hash_, text):
        nonlocal answers
        desk.evaluate(f"location.hash = '{hash_}'")
        desk.wait_for_timeout(150)
        send_now(text)
        answers += 1
        desk.wait_for_function("(n) => document.querySelectorAll('.chat-msg.a').length === n", arg=answers)
        return mock.posts("/messages")[answers - 1]["context"]

    send_now("pierwsze")
    answers += 1
    desk.wait_for_function("(n) => document.querySelectorAll('.chat-msg.a').length === n", arg=answers)
    ctx = mock.posts("/messages")[0]["context"]
    assert ctx["item_id"] == 842 and ctx["order_id"] is None and ctx["add_tab"] == "daily"
    assert ctx["proposal_id"] is None and ctx["photo"] == ""
    ctx = ask("#/add/orders/507", "drugie")
    assert (ctx["item_id"], ctx["order_id"], ctx["add_tab"]) == (None, 507, "orders")
    assert desk.locator("#chat-ctx").inner_text() == "zamówienie #507"
    ctx = ask("#/add/orders", "trzecie")
    assert (ctx["item_id"], ctx["order_id"], ctx["add_tab"]) == (None, None, "orders")
    ctx = ask("#/module/camera/recovery/Z345", "czwarte")
    assert (ctx["photo"], ctx["add_tab"], ctx["name"]) == ("Z345", "", "module")
    assert desk.locator("#chat-ctx").inner_text() == "zdjęcie Z345"
    ctx = ask("#/module/camera/photo/Z14", "piąte")
    assert ctx["photo"] == "Z14"
    ctx = ask("#/module/camera/photos", "szóste")
    assert ctx["photo"] == "" and ctx["item_id"] is None and ctx["order_id"] is None


def test_the_answer_draws_item_order_and_photo_links_as_chips(desk):
    go(desk, "#/boxes", ChatMock())
    html = desk.evaluate("""async () => {
      const {format} = await import('./chat.js');
      const links = [
        {raw: '[[item:P1193]]', kind: 'item', label: 'P1193 · zdjecie', href: '#/add/item/842'},
        {raw: '[[order:507]]', kind: 'order', label: 'SCLC', href: '#/add/orders/507'},
        {raw: '[[photo:Z345]]', kind: 'photo', label: 'Z345', href: '#/module/camera/recovery/Z345'},
      ];
      return format('A [[item:P1193]] B [[order:507]] C [[photo:Z345]] D [[item:P7]]', links);
    }""")
    for kind, href in (("item", "#/add/item/842"), ("order", "#/add/orders/507"), ("photo", "#/module/camera/recovery/Z345")):
        assert f'class="chat-link k-{kind}" href="{href}" data-act="chat-link"' in html, kind
    assert " D item:P7</p>" in html  # a token the server did not validate stays plain text


def test_the_chip_names_a_box_a_project_and_the_pick_screen(desk, server):
    karton, _slot = box_ids(server)
    project = _api_post(server, "/api/hub/projects", {"name": "Projekt czatu"})
    go(desk, f"#/box/{karton}", ChatMock())
    open_chat(desk)
    desk.wait_for_function("document.getElementById('chat-ctx').textContent.startsWith('pudełko')")
    desk.evaluate(f"location.hash = '#/project/{project['id']}'")
    # the project's own reference shows once the project is loaded
    desk.wait_for_function("(r) => document.getElementById('chat-ctx').textContent === 'projekt ' + r", arg=project["ref"])
    desk.evaluate(f"location.hash = '#/project/{project['id']}/pick'")
    desk.wait_for_function("document.getElementById('chat-ctx').textContent.startsWith('pobieranie')")


# --- answers -----------------------------------------------------------------


def test_a_streamed_answer_has_link_chips_that_navigate(desk, server):
    karton, slot = box_ids(server)
    part = a_test_part(server)
    text = (
        "Leży w [[where:%d]] i jest też [[part:126]]. Zła: [[part:999]] <b>x</b>.\n\n"
        "**Gotowe**\n- jeden\n- dwa" % part
    )
    where = link("[[where:%d]]" % part, "where", "gdzie leży: Karton K / Kuweta 1", f"#/box/{karton}?hl={slot}&part={part}")
    pt = link("[[part:126]]", "part", "HC-SR501 · #126 · P412", "#/part/126")
    mock = ChatMock(stream=[[start(), delta("Leży w [[wh"), {"t": "tool", "name": "search_parts"}, delta(text[len("Leży w [[wh") :]), done(answer_msg(text=text, links=[where, pt]))]])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "gdzie to leży?")
    desk.wait_for_selector(".chat-link")
    chips = desk.locator("#chat-log .chat-link")
    assert chips.count() == 2
    assert chips.nth(0).inner_text() == where["label"] and chips.nth(1).inner_text() == pt["label"]
    html = desk.locator("#chat-log .chat-text").inner_html()
    assert "<b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html  # escaped
    assert "part:999" in log_text(desk) and "[[" not in log_text(desk)
    assert desk.locator("#chat-log strong").inner_text() == "Gotowe"
    assert desk.locator("#chat-log .chat-text li").count() == 2
    # the user's own message carries its context chip
    assert desk.locator("#chat-log .chat-msg.u .chat-chip").inner_text() == "część #126 · P412"
    # a part chip opens the card; the panel stays (desk)
    chips.nth(1).click()
    desk.wait_for_function("location.hash === '#/part/126'")
    assert desk.locator("#chat-panel").is_visible()
    # a where chip opens the box with the compartment lit and the row flashing
    desk.locator("#chat-log .chat-link").first.click()
    desk.wait_for_selector(".bcell.hl")
    assert _hash(desk) == f"/box/{karton}?hl={slot}&part={part}"
    assert desk.locator(".bcell.hl").get_attribute("href") == f"#/box/{slot}"
    assert desk.locator(".bcell.hl.pulse").count() == 1
    desk.wait_for_function("(id) => window.__flashed.includes(String(id))", arg=part)
    assert desk.locator("#chat-panel").is_visible()


def test_the_highlight_is_calm_after_the_pulse_and_does_not_replay_on_redraws(desk, server):
    karton, slot = box_ids(server)
    part = a_test_part(server)
    go(desk, f"#/box/{karton}?hl={slot}&part={part}")
    desk.wait_for_selector(".bcell.hl")
    first = desk.evaluate("window.__flashed.length")
    desk.wait_for_timeout(1500)
    desk.evaluate("window.dispatchEvent(new HashChangeEvent('hashchange'))")
    desk.wait_for_timeout(300)
    assert desk.locator(".bcell.hl").count() == 1
    assert desk.locator(".bcell.hl.pulse").count() == 0  # calm outline only
    assert desk.evaluate("window.__flashed.length") == first  # the row did not flash again
    outline = desk.locator(".bcell.hl").evaluate("(el) => getComputedStyle(el).outlineStyle")
    assert outline == "solid"
    # leaving and coming back plays it again
    desk.evaluate("location.hash = '#/boxes'")
    desk.wait_for_function("location.hash === '#/boxes'")
    desk.evaluate(f"location.hash = '#/box/{karton}?hl={slot}&part={part}'")
    desk.wait_for_selector(".bcell.hl.pulse")


def test_the_box_screen_without_parameters_is_as_before(desk, server):
    karton, slot = box_ids(server)
    go(desk, f"#/box/{karton}")
    desk.wait_for_selector(".bcell")
    assert desk.locator(".bcell.hl").count() == 0
    assert desk.locator("a[data-old-link]").first.get_attribute("href") == f"/hub/#/box/{karton}"
    # unknown parameters do no harm
    desk.evaluate(f"location.hash = '#/box/{karton}?hl=999999&part=abc'")
    desk.wait_for_timeout(300)
    assert desk.locator(".bcell").count() >= 1 and desk.locator(".bcell.hl").count() == 0
    # a plain box link with only a part flashes the row
    part = a_test_part(server)
    desk.evaluate(f"location.hash = '#/box/{slot}?part={part}'")
    desk.wait_for_function("(id) => window.__flashed.includes(String(id))", arg=part)


def test_escalate_clears_the_partial_text_and_the_final_message_names_the_model(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    desk.evaluate("window.__liveOn = true")
    say(desk, "dobierz zamiennik")
    desk.wait_for_function("window.__live")
    live = lambda ev: desk.evaluate("(ev) => window.__live.push(ev)", ev)  # noqa: E731
    live(start())
    live(delta("pierwsza wersja odpowiedzi"))
    live({"t": "tool", "name": "search_parts"})
    desk.wait_for_function("document.querySelector('.chat-msg.streaming')?.textContent.includes('pierwsza wersja')")
    assert desk.locator("#chat-status").inner_text() == PL["chat.status.tool"]
    live({"t": "escalate", "tier": "design", "model": "claude-opus-5-5", "reason": "dobór zamiennika"})
    desk.wait_for_function("(t) => document.querySelector('.chat-msg.streaming')?.textContent.includes(t)", arg=PL["chat.status.think"])
    assert "pierwsza wersja" not in log_text(desk)
    live(delta("Lepsza odpowiedź."))
    desk.wait_for_function("document.querySelector('.chat-msg.streaming')?.textContent.includes('Lepsza')")
    assert PL["chat.status.think"] not in log_text(desk)
    final = answer_msg(text="Lepsza odpowiedź.", tier="design", model="claude-opus-5-5", escalated={"from": "fast", "reason": "dobór zamiennika"})
    live(done(final))
    desk.wait_for_selector(".chat-msg.a:not(.streaming) .chat-model")
    assert desk.locator(".chat-msg.a .chat-model").inner_text() == "Opus"
    assert "Haiku" in log_text(desk)  # "przełączono z Haiku"
    # the strongest model has no "ask a stronger one"
    assert desk.locator("[data-act=chat-stronger]").count() == 0
    # the panel does not wait for the connection to close after `done`
    assert desk.locator("#chat-send").is_visible() and not desk.locator("#chat-stop").is_visible()


def test_the_last_answer_can_be_asked_again_on_a_stronger_model(desk):
    mock = ChatMock(stream=[
        [start(), delta("Szybka."), done(answer_msg(31, "Szybka."))],
        [start(), delta("Dokładna."), done(answer_msg(32, "Dokładna.", tier="careful", model="claude-sonnet-5-5"))],
    ])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "pytanie")
    desk.wait_for_selector("[data-act=chat-stronger]")
    assert desk.locator(".chat-msg.a .chat-model").inner_text() == "Haiku"
    desk.locator("[data-act=chat-stronger]").click()
    desk.wait_for_function("document.querySelector('.chat-msg.a .chat-model')?.textContent === 'Sonnet'")
    assert mock.posts("/messages")[1]["regenerate"] is True
    assert desk.locator(".chat-msg.a").count() == 1  # the replaced answer is hidden
    assert "Szybka" not in log_text(desk) and "Dokładna" in log_text(desk)
    assert desk.locator("[data-act=chat-stronger]").count() == 1  # still not the top tier


def test_an_error_event_shows_a_human_message_and_retry_asks_again(desk):
    secret = 'sk-ant-api03-SECRET {"type":"error","trace":"Traceback (most recent call last)"}'
    bad = {"t": "error", "code": "overloaded", "detail": secret, "spend": SPEND,
           "message": notice_msg(33, secret, "error")}  # fmt: skip
    mock = ChatMock(stream=[
        [start(user_msg(30, "pytanie")), delta("Zaczęta odpow"), bad],
        [start(user_msg(30, "pytanie")), delta("Teraz działa."), done(answer_msg(34, "Teraz działa."))],
    ])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "pytanie")
    desk.wait_for_selector("[data-act=chat-retry]")
    text = log_text(desk)
    assert PL["chat.err.overloaded"] in text
    assert "sk-ant" not in text and "{" not in text and "Traceback" not in text
    assert "Zaczęta odpow" in text  # what had arrived is kept
    desk.locator("[data-act=chat-retry]").click()
    desk.wait_for_function("document.getElementById('chat-log').textContent.includes('Teraz działa.')")
    second = mock.posts("/messages")[1]
    assert second["retry"] is True and second["text"] == "pytanie"
    assert desk.locator("[data-act=chat-retry]").count() == 0
    assert PL["chat.err.overloaded"] not in log_text(desk)


def test_a_server_that_does_not_know_retry_gets_regenerate(desk):
    bad = {"t": "error", "code": "api", "detail": "x", "spend": SPEND, "message": notice_msg(33, "x", "error")}
    mock = ChatMock(stream=[
        [start(), bad],
        (422, {"detail": "extra fields not permitted"}),
        [start(), delta("Po drugiej próbie."), done(answer_msg(35, "Po drugiej próbie.", tier="careful", model="claude-sonnet-5-5"))],
    ])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "pytanie")
    desk.locator("[data-act=chat-retry]").click()
    desk.wait_for_function("document.getElementById('chat-log').textContent.includes('Po drugiej próbie.')")
    bodies = mock.posts("/messages")
    assert bodies[1].get("retry") is True and bodies[2]["regenerate"] is True


def test_a_dropped_connection_keeps_what_arrived_and_offers_retry(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    desk.evaluate("window.__liveOn = true")
    say(desk, "pytanie")
    desk.wait_for_function("window.__live")
    desk.evaluate("(ev) => window.__live.push(ev)", start())
    desk.evaluate("(ev) => window.__live.push(ev)", delta("Połowa odpowiedzi"))
    desk.wait_for_function("document.querySelector('.chat-msg.streaming')?.textContent.includes('Połowa')")
    desk.evaluate("window.__live.fail()")
    desk.wait_for_selector("[data-act=chat-retry]")
    text = log_text(desk)
    assert "Połowa odpowiedzi" in text and PL["chat.err.network"] in text
    assert desk.locator("#chat-send").is_visible()


def test_stop_aborts_the_fetch_tells_the_server_and_shows_the_stored_partial(desk):
    stored = [user_msg(), answer_msg(31, "Część odpow", stopped=True)]
    mock = ChatMock()
    go(desk, "#/find", mock)
    open_chat(desk)
    desk.evaluate("window.__liveOn = true")
    say(desk, "pytanie")
    desk.wait_for_function("window.__live")
    desk.evaluate("(ev) => window.__live.push(ev)", start())
    desk.evaluate("(ev) => window.__live.push(ev)", delta("Część odpow"))
    desk.wait_for_selector("#chat-stop")
    assert desk.locator("#chat-stop").is_visible() and not desk.locator("#chat-send").is_visible()
    mock.conversations[8]["messages"] = stored
    desk.locator("#chat-stop").click()
    desk.wait_for_function("document.querySelector('.chat-msg.a .chat-tag, .chat-msg.a.stopped')")
    assert mock.count("POST", "/stop") == 1
    assert "Część odpow" in log_text(desk) and PL["chat.stopped_tag"] in log_text(desk)
    assert desk.locator("#chat-send").is_visible()


# --- proposals ---------------------------------------------------------------


def _proposal_answer(p):
    return [start(), {"t": "proposal", "proposal": p}, delta("Mogę to zrobić."), done(answer_msg(text="Mogę to zrobić.", proposals=[p]))]


def test_a_proposal_card_confirms_once_and_can_be_undone_and_refreshes_the_hub(desk, server):
    pending = proposal()
    done_p = proposal(state="done", result={"text": "Zrobione: stan 7 szt.", "url": ""}, can_undo=True)
    undone = proposal(state="undone", result={"text": "Cofnięte: stan 10 szt.", "url": ""})
    mock = ChatMock(stream=[_proposal_answer(pending)], proposals={(12, "confirm"): (200, {"proposal": done_p}), (12, "undo"): (200, {"proposal": undone})})
    go(desk, "#/part/126", mock)
    snapshots = []
    desk.on("request", lambda r: snapshots.append(r.url) if r.url.endswith("/api/warsztat/snapshot") else None)
    open_chat(desk)
    say(desk, "weź 3")
    desk.wait_for_selector(".chat-card")
    card = desk.locator(".chat-card")
    assert card.locator(".chat-card-t").inner_text() == "Wziąć 3 szt."
    assert card.locator("li").count() == 2 and "Ilość: 10 → 7" in card.inner_text()
    assert card.locator("[data-act=chat-confirm]").inner_text() == PL["chat.card.do"]
    assert card.locator("[data-act=chat-reject]").inner_text() == PL["chat.card.no"]
    assert "ważne do" in card.inner_text()
    seen = len(snapshots)
    card.locator("[data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-state=done]")
    assert mock.count("POST", "/proposals/12/confirm") == 1
    assert "Zrobione: stan 7 szt." in card.inner_text()
    assert card.locator("[data-act=chat-undo]").inner_text() == PL["chat.card.undo"]
    assert card.locator("[data-act=chat-confirm]").count() == 0
    desk.wait_for_timeout(300)
    assert len(snapshots) > seen  # the hub reloaded its own data
    seen = len(snapshots)
    card.locator("[data-act=chat-undo]").click()
    desk.wait_for_selector(".chat-card[data-state=undone]")
    assert mock.count("POST", "/proposals/12/undo") == 1
    assert "Cofnięte" in card.inner_text() and card.locator("button").count() == 0
    desk.wait_for_timeout(300)
    assert len(snapshots) > seen
    # the state survives a reload of the conversation
    assert desk.locator(".chat-card").count() == 1


def test_a_proposal_can_be_declined_and_a_conflict_shows_the_servers_reason(desk):
    a, b = proposal(12), proposal(13, title="Odłożyć 1 szt.")
    mock = ChatMock(
        stream=[[start(), done(answer_msg(text="Dwie rzeczy.", proposals=[a, b]))]],
        proposals={(12, "reject"): (200, {"proposal": proposal(12, state="rejected")}), (13, "confirm"): (409, {"detail": "Ta propozycja już wygasła."})},
    )
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "dwie")
    desk.wait_for_selector(".chat-card[data-pid='13']")
    desk.locator(".chat-card[data-pid='12'] [data-act=chat-reject]").click()
    desk.wait_for_selector(".chat-card[data-pid='12'][data-state=rejected]")
    assert PL["chat.card.rejected"] in desk.locator(".chat-card[data-pid='12']").inner_text()
    assert desk.locator(".chat-card[data-pid='12'] button").count() == 0
    mock.conversations[8]["messages"][-1]["proposals"][1] = proposal(13, state="expired")
    desk.locator(".chat-card[data-pid='13'] [data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-pid='13'][data-state=expired]")
    assert "Ta propozycja już wygasła." in desk.locator(".chat-card[data-pid='13']").inner_text()
    assert PL["chat.card.expired"] in desk.locator(".chat-card[data-pid='13']").inner_text()


def test_a_failed_proposal_says_why_and_a_screen_note_card_links_to_the_issue(desk):
    failed = proposal(12, state="failed", result={"text": "Nie ma tylu sztuk.", "url": ""})
    issue = proposal(13, kind="screen_note", title="Zgłoszenie", state="done", result={"text": "Zgłoszenie założone.", "url": "https://github.com/szmidtpiotr/BOM_Manager/issues/9"})
    mock = ChatMock(stream=[[start(), done(answer_msg(text="x", proposals=[proposal(12), proposal(13, kind="screen_note", title="Zgłoszenie")]))]],
                    proposals={(12, "confirm"): (200, {"proposal": failed}), (13, "confirm"): (200, {"proposal": issue})})  # fmt: skip
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "x")
    desk.wait_for_selector(".chat-card[data-pid='13']")
    desk.locator(".chat-card[data-pid='12'] [data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-pid='12'][data-state=failed]")
    assert "Nie ma tylu sztuk." in desk.locator(".chat-card[data-pid='12']").inner_text()
    desk.locator(".chat-card[data-pid='13'] [data-act=chat-confirm]").click()
    desk.wait_for_selector(".chat-card[data-pid='13'][data-state=done]")
    anchor = desk.locator(".chat-card[data-pid='13'] a")
    assert anchor.get_attribute("href").endswith("/issues/9") and anchor.get_attribute("target") == "_blank"
    assert "noopener" in anchor.get_attribute("rel")
    assert desk.locator(".chat-card[data-pid='13'] [data-act=chat-undo]").count() == 0


# --- states the chat cannot work in ----------------------------------------


@pytest.mark.parametrize("reason", ["disabled", "engine", "no_key", "store"])
def test_a_chat_that_cannot_work_explains_what_to_set(desk, reason):
    mock = ChatMock(state={"ready": False, "reason": reason})
    go(desk, "#/find", mock)
    open_chat(desk)
    desk.wait_for_selector("#chat-off:not([hidden])")
    assert desk.locator("#chat-off p").inner_text() == PL[f"chat.off.{reason}"]
    link_ = desk.locator("#chat-off a")
    if reason == "store":
        assert link_.count() == 0
    else:
        assert link_.get_attribute("href") == "#/settings/assistant"
    assert not desk.locator("#chat-input").is_visible()
    # the note to a screen needs no model and still works
    desk.locator("[data-act=chat-note]").click()
    assert desk.locator("#chat-input").is_visible()
    assert desk.locator("#chat-input").get_attribute("placeholder") == PL["chat.note_ph"]


def test_the_settings_link_of_the_explanation_opens_the_settings_and_the_state_is_rechecked_on_open(desk):
    mock = ChatMock(state={"ready": False, "reason": "no_key"})
    go(desk, "#/find", mock)
    open_chat(desk)
    desk.locator("#chat-off a").click()
    desk.wait_for_function("location.hash === '#/settings/assistant'")
    assert desk.locator("#chat-panel").is_visible()
    before = mock.count("GET", "/state")
    mock.state.update({"ready": True, "reason": ""})
    desk.locator("[data-act=chat-close]").click()
    open_chat(desk)
    desk.wait_for_selector("#chat-inrow:not([hidden])")
    assert mock.count("GET", "/state") > before
    assert desk.locator("#chat-off").is_hidden()


def test_a_missing_chat_api_does_not_break_the_panel(desk):
    desk.route("**/api/chat/**", lambda route: route.fulfill(status=404, content_type="application/json", body='{"detail":"Not Found"}'))
    go(desk, "#/find")
    open_chat(desk)
    desk.wait_for_selector("#chat-off:not([hidden])")
    assert desk.locator("#chat-off p").inner_text() == PL["chat.off.unavailable"]


def test_the_daily_limit_notice_is_a_quiet_system_message_and_the_footer_shows_spend(desk):
    over = {"today_usd": 1.0, "limit_usd": 1.0, "over": True}
    mock = ChatMock(stream=[[start(), done(notice_msg(33, "Na dziś wystarczy: dzienny limit został wykorzystany.", "limit"), spend=over)]])
    go(desk, "#/find", mock)
    open_chat(desk)
    assert desk.locator("#chat-spend").inner_text() == "dziś: 0,03 USD z 1,00"
    say(desk, "jeszcze jedno")
    desk.wait_for_selector(".chat-msg.n.code-limit")
    assert "Na dziś wystarczy" in log_text(desk)
    assert desk.locator("#chat-spend").inner_text().endswith(PL["chat.spend_over"])
    assert desk.locator("[data-act=chat-retry]").count() == 0


def test_no_limit_shows_only_the_spend(desk):
    free = {"today_usd": 0.004, "limit_usd": 0, "over": False}
    go(desk, "#/find", ChatMock(state={"spend": free}))
    open_chat(desk)
    assert desk.locator("#chat-spend").inner_text() == "dziś: <0,01 USD"


# --- screen notes ------------------------------------------------------------


def test_a_screen_note_posts_the_visible_buttons_and_title_and_shows_the_issue_card(desk):
    mock = ChatMock()
    go(desk, "#/part/126", mock)
    desk.wait_for_selector("#view h1")
    heading = desk.locator("#view h1").first.inner_text().strip()
    open_chat(desk)
    desk.locator("[data-act=chat-note]").click()
    assert desk.locator("#chat-notemark").is_visible() and desk.locator("[data-act=chat-note]").is_hidden()
    assert desk.locator("#chat-input").get_attribute("placeholder") == PL["chat.note_ph"]
    desk.locator("#chat-input").fill("ten przycisk jest za mały")
    desk.locator("#chat-input").press("Enter")
    desk.wait_for_selector(".chat-msg.u.note")
    body = mock.posts("/screen-note")[0]
    assert body["text"] == "ten przycisk jest za mały"
    ctx = body["context"]
    assert ctx["title"] == heading and ctx["name"] == "part"
    assert 1 <= len(ctx["buttons"]) <= 40 and len(set(ctx["buttons"])) == len(ctx["buttons"])
    assert all(b == b.strip() and b for b in ctx["buttons"])
    assert not any("Wyślij" in b or "Zamknij czat" in b for b in ctx["buttons"])  # not the panel's own
    assert mock.count("POST", "/messages") == 0  # no model call
    assert desk.locator(".chat-card[data-state=pending]").count() == 1
    assert "Zapisane jako zgłoszenie." in log_text(desk)
    assert desk.locator("#chat-notemark").is_hidden() and desk.locator("[data-act=chat-note]").is_visible()


def test_note_mode_keeps_its_own_text_and_can_be_cancelled(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    desk.locator("#chat-input").fill("pytanie w toku")
    desk.locator("[data-act=chat-note]").click()
    assert desk.locator("#chat-input").input_value() == ""  # the question is not turned into a note
    desk.locator("#chat-input").fill("uwaga w toku")
    desk.locator("[data-act=chat-note-off]").click()
    assert desk.locator("#chat-input").input_value() == "pytanie w toku"
    desk.locator("[data-act=chat-note]").click()
    assert desk.locator("#chat-input").input_value() == "uwaga w toku"


def test_a_note_without_github_says_it_was_stored_locally(desk):
    reply = [user_msg(50, "coś", "ekran", kind="screen_note"), notice_msg(51, "Zapisane tylko tutaj, bo nie ma repozytorium.", "note_saved")]
    go(desk, "#/find", ChatMock(note_reply=reply))
    open_chat(desk)
    desk.locator("[data-act=chat-note]").click()
    desk.locator("#chat-input").fill("coś")
    desk.locator("#chat-send").click()
    desk.wait_for_selector(".chat-msg.n.code-note_saved")
    assert "Zapisane tylko tutaj" in log_text(desk) and desk.locator(".chat-card").count() == 0


# --- conversations -----------------------------------------------------------


def test_older_conversations_open_from_a_list(desk):
    conv = lambda i, title: {"id": i, "title": title, "created_at": "2026-11-23T10:00:00+00:00", "updated_at": "2026-11-23T10:05:00+00:00", "messages": 2}  # noqa: E731
    mock = ChatMock(
        listing=[conv(7, "Gdzie leży P412"), conv(6, "Stary wątek")],
        conversations={7: {"conversation": conv(7, "Gdzie leży P412"), "messages": [user_msg(1, "Gdzie leży P412"), answer_msg(2, "W pudełku A.")], "busy": False}},
    )
    go(desk, "#/find", mock)
    open_chat(desk)
    desk.locator("[data-act=chat-list]").click()
    desk.wait_for_selector(".chat-conv")
    rows = desk.locator(".chat-conv")
    assert rows.count() == 2 and "Gdzie leży P412" in rows.nth(0).inner_text()
    assert "2026" in rows.nth(0).inner_text()
    assert desk.locator("#chat-log").is_hidden()
    rows.nth(0).click()
    desk.wait_for_selector(".chat-msg.a")
    assert "W pudełku A." in log_text(desk) and desk.locator(".chat-conv").count() == 0 or desk.locator("#chat-convs").is_hidden()
    assert desk.evaluate("localStorage.getItem('hub2-chat-conversation')") == "7"
    # "new" starts a fresh one without creating anything on the server yet
    desk.locator("[data-act=chat-new]").click()
    assert desk.locator(".chat-msg").count() == 0
    assert mock.count("POST", "/conversations") == 0
    assert desk.evaluate("localStorage.getItem('hub2-chat-conversation')") is None


def test_the_current_conversation_is_reloaded_and_a_gone_one_is_forgotten_silently(desk):
    conv = {"id": 5, "title": "t", "created_at": "x", "updated_at": "x", "messages": 2}
    mock = ChatMock(conversations={5: {"conversation": conv, "messages": [user_msg(1, "Pytanie wcześniej"), answer_msg(2, "Odpowiedź wcześniej")], "busy": False}})
    desk.add_init_script("if (!localStorage.getItem('seeded')) { localStorage.setItem('seeded', '1'); localStorage.setItem('hub2-chat-conversation', '5'); }")
    go(desk, "#/find", mock)
    open_chat(desk)
    desk.wait_for_function("document.getElementById('chat-log').textContent.includes('Odpowiedź wcześniej')")
    # the stored id is gone on the server: start fresh without a word
    mock.conversations.clear()
    desk.locator("[data-act=chat-close]").click()
    open_chat(desk)
    desk.wait_for_function("document.querySelectorAll('.chat-msg').length === 0")
    assert PL["chat.err.api"] not in log_text(desk) and desk.evaluate("localStorage.getItem('hub2-chat-conversation')") is None
    say(desk, "od nowa")
    desk.wait_for_selector(".chat-msg.a")
    assert mock.count("POST", "/conversations") == 1


def test_a_conversation_that_is_busy_elsewhere_is_polled_until_it_is_done(desk):
    conv = {"id": 5, "title": "t", "created_at": "x", "updated_at": "x", "messages": 1}
    mock = ChatMock(conversations={5: {"conversation": conv, "messages": [user_msg(1, "Pytanie")], "busy": False}}, busy_polls=1)
    desk.add_init_script("if (!localStorage.getItem('seeded')) { localStorage.setItem('seeded', '1'); localStorage.setItem('hub2-chat-conversation', '5'); }")
    go(desk, "#/find", mock)
    open_chat(desk)
    desk.wait_for_function("(t) => document.getElementById('chat-status').textContent === t", arg=PL["chat.status.remote"])
    assert desk.locator("#chat-send").is_disabled()
    mock.conversations[5]["messages"].append(answer_msg(2, "Odpowiedź z drugiego urządzenia."))
    desk.wait_for_function("document.getElementById('chat-log').textContent.includes('z drugiego urządzenia')", timeout=8000)
    assert desk.locator("#chat-status").inner_text() == ""


def test_a_busy_refusal_returns_the_text_to_the_field(desk):
    mock = ChatMock(stream=[(409, {"detail": "Ta rozmowa już odpowiada.", "code": "busy"})])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "moje pytanie")
    desk.wait_for_function("(t) => document.getElementById('chat-status').textContent === t", arg=PL["chat.status.remote"])
    assert desk.locator("#chat-input").input_value() == "moje pytanie"
    assert desk.locator("#chat-log .chat-msg.u").count() == 0


def test_a_not_ready_refusal_rechecks_the_state(desk):
    mock = ChatMock(stream=[(409, {"detail": "x", "code": "not_ready"})])
    go(desk, "#/find", mock)
    open_chat(desk)
    before = mock.count("GET", "/state")
    mock.state.update({"ready": False, "reason": "no_key"})
    say(desk, "pytanie")
    desk.wait_for_selector("#chat-off:not([hidden])")
    assert mock.count("GET", "/state") > before
    assert desk.locator("#chat-input").is_hidden()


# --- keys --------------------------------------------------------------------


def test_slash_focuses_the_search_outside_the_chat_and_types_a_slash_inside_it(desk):
    go(desk, "#/find", ChatMock())
    desk.locator("#view").click(position={"x": 5, "y": 5})
    desk.keyboard.press("/")
    assert desk.evaluate("document.activeElement.id") == "q"
    open_chat(desk)
    desk.locator("#chat-input").fill("a")
    desk.keyboard.press("/")
    assert desk.locator("#chat-input").input_value() == "a/"
    assert desk.evaluate("document.activeElement.id") == "chat-input"
    desk.keyboard.press("[")  # the rail shortcut is ignored while typing, too
    assert desk.locator("#chat-input").input_value() == "a/["


def test_escape_closes_a_page_sheet_first_and_leaves_the_chat_open(desk):
    go(desk, "#/find", ChatMock())
    desk.wait_for_selector(".prow-q")
    open_chat(desk)
    desk.evaluate("document.querySelector('.prow-q').click()")  # the part pop-up (a sheet)
    desk.wait_for_selector("#sheet .sheet")
    desk.wait_for_selector("#sheet .peekcard h1")  # the card has arrived: no redraw is pending
    desk.locator("#chat-input").focus()
    desk.wait_for_function("document.activeElement.id === 'chat-input'")
    desk.keyboard.press("Escape")
    desk.wait_for_selector("#sheet", state="hidden")
    assert desk.locator("#chat-panel").is_visible()
    # the shell gave the focus back to what opened the sheet; in the chat, Escape closes it
    desk.locator("#chat-input").focus()
    desk.wait_for_function("document.activeElement.id === 'chat-input'")
    desk.keyboard.press("Escape")
    desk.wait_for_selector("#chat-panel", state="hidden")


def test_escape_leaves_the_conversation_list_before_closing(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    desk.locator("[data-act=chat-list]").click()
    desk.wait_for_selector("#chat-convs:not([hidden])")
    desk.locator("#chat-input").focus()
    desk.keyboard.press("Escape")
    assert desk.locator("#chat-panel").is_visible() and desk.locator("#chat-log").is_visible()


# --- layout ------------------------------------------------------------------


def test_desk_panel_does_not_block_the_page_behind_it(desk):
    go(desk, "#/find", ChatMock())
    open_chat(desk)
    box = desk.locator("#chat-panel").bounding_box()
    assert 380 <= box["width"] <= 420 and 560 <= box["height"] <= 610
    assert box["x"] + box["width"] <= 1440 - 20 and box["y"] + box["height"] <= 900
    assert desk.locator("#sheet").is_hidden()  # no scrim
    # the rail still works with the panel open, and the page still scrolls
    desk.locator("a.nav[href='#/boxes']").click()
    desk.wait_for_function("location.hash === '#/boxes'")
    assert desk.locator("#chat-panel").is_visible()
    desk.locator("#q").click()
    desk.keyboard.type("abc")
    desk.wait_for_function("location.hash.startsWith('#/find')")
    assert desk.locator("#q").input_value() == "abc"
    top = desk.evaluate("window.scrollTo(0, 400), window.scrollY")
    assert top >= 0
    # a click just left of the panel reaches the page
    hit = desk.evaluate(f"document.elementFromPoint({box['x'] - 12}, {box['y'] + 100}).closest('#chat-host') === null")
    assert hit


def test_desk_button_does_not_cover_a_button_at_the_end_of_a_page(desk):
    go(desk, "#/settings/assistant", ChatMock(settings_status=404))
    desk.wait_for_selector("form[data-form=ai-user]")
    # the other sections arrive later: scroll only when the page is whole (with the
    # smaller fields of stage 3B the first part of the page fits in the window, so
    # scrolling earlier left a mid-page button in the corner, not the end of the page)
    desk.wait_for_load_state("networkidle")
    desk.wait_for_timeout(300)
    desk.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    desk.wait_for_timeout(200)
    fab = rects(desk, ["#chat-fab"])[0]
    for item in rects(desk, ["#view .btn", "#view [data-act]"]):
        assert not overlap(fab, item), item


def test_the_panel_works_in_light_theme_and_with_big_text(desk):
    mock = ChatMock(stream=[[start(), delta("x"), done(answer_msg(text="Odpowiedź w jasnym motywie."))]])
    go(desk, "#/find", mock)
    open_chat(desk)
    say(desk, "pytanie")
    desk.wait_for_selector(".chat-msg.a")
    desk.evaluate("document.body.classList.add('light')")
    colors = desk.evaluate(
        """() => { const p = getComputedStyle(document.getElementById('chat-panel'));
          const t = getComputedStyle(document.querySelector('.chat-msg.a .chat-text'));
          const lum = (c) => { const [r, g, b] = c.match(/\\d+/g).map(Number); return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255; };
          return {bg: lum(p.backgroundColor), ink: lum(t.color)}; }"""
    )
    assert colors["bg"] > 0.8 and colors["ink"] < 0.3
    desk.evaluate("document.body.classList.add('bigtext')")
    assert desk.locator(".chat-msg.a").evaluate("(el) => parseFloat(getComputedStyle(el).fontSize)") >= 17


def test_reduced_motion_removes_the_pulse(browser, server):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce", locale="pl-PL")
    page = context.new_page()
    page.base = server["base"] + "/hub2/"
    karton, slot = box_ids(server)
    page.goto(page.base + f"#/box/{karton}?hl={slot}")
    page.wait_for_selector(".bcell.hl")
    page.wait_for_load_state("networkidle")  # the screen is redrawn when the snapshot arrives
    # (queried inside the page: a locator may hold the element that the redraw replaced)
    assert page.evaluate("() => { const el = document.querySelector('.bcell.hl'); return [getComputedStyle(el).animationName, el.getAnimations().length]; }") == ["none", 0]
    context.close()


# --- phone -------------------------------------------------------------------


@pytest.mark.parametrize("hash_", ["#/find", "#/part/126", "#/boxes", "#/add", "#/projects", "#/recovery", "#/history", "#/settings"])
def test_phone_button_is_clear_of_the_tab_bar_the_plus_and_primary_buttons(phone, hash_):
    go(phone, hash_, ChatMock())
    phone.wait_for_timeout(400)
    for scroll in ("0", "document.body.scrollHeight"):
        phone.evaluate(f"window.scrollTo(0, {scroll})")
        phone.wait_for_timeout(150)
        fab = rects(phone, ["#chat-fab"])[0]
        assert fab["w"] < 56 and fab["w"] >= 44
        assert fab["y"] + fab["h"] <= 844 and fab["x"] + fab["w"] <= 390
        for item in rects(phone, ["#tabs", ".tab.add .b", ".tab", ".actbar", ".cardstrip", "#view .btn.pri", ".actbar .btn", ".cardstrip .btn", ".toast:not([hidden])"]):
            assert not overlap(fab, item), (hash_, scroll, item)


def test_phone_button_is_clear_of_the_pick_camera_box_and_a_project_pick_screen(phone, server):
    project = _api_post(server, "/api/hub/projects", {"name": "Projekt do pobrania"})
    go(phone, f"#/project/{project['id']}/pick", ChatMock())
    phone.wait_for_timeout(300)
    phone.evaluate(
        """() => { const box = document.createElement('div'); box.id = 'pick-cam'; box.className = 'pick-cam';
          box.innerHTML = '<video></video><button class="btn">Stop</button>'; document.body.append(box); }"""
    )
    phone.wait_for_timeout(300)
    fab = rects(phone, ["#chat-fab"])[0]
    cam = rects(phone, [".pick-cam"])[0]
    assert not overlap(fab, cam)
    for item in rects(phone, ["#tabs", ".tab.add .b", ".actbar", "#view .btn.pri"]):
        assert not overlap(fab, item), item
    phone.evaluate("document.getElementById('pick-cam').remove()")
    phone.wait_for_timeout(300)
    assert rects(phone, ["#chat-fab"])[0]["y"] > fab["y"]  # back down above the tab bar


def test_phone_button_is_clear_of_a_box_and_the_toast(phone, server):
    karton, _slot = box_ids(server)
    go(phone, f"#/box/{karton}", ChatMock())
    phone.wait_for_selector(".bcell")
    fab = rects(phone, ["#chat-fab"])[0]
    for item in rects(phone, ["#tabs", ".tab.add .b", ".actbar"]):
        assert not overlap(fab, item), item
    # a toast sits above the button (and may hide it for a moment), never under it
    phone.evaluate("document.getElementById('toast').hidden = false; document.getElementById('toast').textContent = 'x'")
    assert int(phone.evaluate("getComputedStyle(document.getElementById('toast')).zIndex")) > int(phone.evaluate("getComputedStyle(document.getElementById('chat-fab')).zIndex"))


def test_phone_chat_is_a_full_height_sheet_with_a_clear_close_button(phone):
    go(phone, "#/find", ChatMock())
    phone.locator("#chat-fab").tap()
    phone.wait_for_selector("#chat-panel:not([hidden])")
    box = phone.locator("#chat-panel").bounding_box()
    assert box["x"] == 0 and box["y"] == 0 and abs(box["width"] - 390) <= 1 and abs(box["height"] - 844) <= 2
    assert phone.evaluate("document.body.classList.contains('chat-sheet')")
    # stage 3B: the visible shape of a finger-size icon button is 36 px, its touch
    # target (the invisible `::before`) is 44 px, and a tap on the edge of that
    # target must land on the button itself, not on a neighbour
    hit = """(sel) => { const b = document.querySelector(sel), r = b.getBoundingClientRect(),
      s = getComputedStyle(b, '::before'), w = Math.max(r.width, parseFloat(s.width) || 0),
      h = Math.max(r.height, parseFloat(s.height) || 0), cx = r.x + r.width / 2, cy = r.y + r.height / 2,
      at = (x, y) => { const e = document.elementFromPoint(x, y); return !!e && (e === b || b.contains(e)); };
      return {w, h, ok: [[-1, -1], [1, -1], [-1, 1], [1, 1]].every(([a, c]) => at(cx + a * (w / 2 - 1), cy + c * (h / 2 - 1)))}; }"""
    for sel in ("[data-act=chat-close]", "[data-act=chat-new]", "[data-act=chat-list]", "#chat-send"):
        size = phone.evaluate(hit, sel)
        assert size["w"] >= 43.5 and size["h"] >= 43.5 and size["ok"], (sel, size)
    z = int(phone.evaluate("getComputedStyle(document.getElementById('chat-panel')).zIndex"))
    assert 30 < z < 40
    # Enter on the phone keyboard is a new line; the Send button sends
    phone.locator("#chat-input").fill("a")
    phone.locator("#chat-input").press("Enter")
    assert phone.locator("#chat-input").input_value() == "a\n"
    phone.locator("[data-act=chat-close]").tap()
    assert not phone.locator("#chat-panel").is_visible()
    assert phone.evaluate("document.activeElement.id") == "chat-fab"


def test_phone_link_chip_closes_the_sheet_so_the_screen_is_visible(phone, server):
    karton, slot = box_ids(server)
    part = a_test_part(server)
    where = link(f"[[where:{part}]]", "where", "gdzie leży: Karton K / Kuweta 1", f"#/box/{karton}?hl={slot}&part={part}")
    mock = ChatMock(stream=[[start(), done(answer_msg(text=f"Jest tu: [[where:{part}]]", links=[where]))]])
    go(phone, "#/find", mock)
    phone.locator("#chat-fab").tap()
    phone.wait_for_selector("#chat-panel:not([hidden])")
    phone.locator("#chat-input").fill("gdzie?")
    phone.locator("#chat-send").tap()
    phone.wait_for_selector(".chat-link")
    assert phone.locator(".chat-link").bounding_box()["height"] >= 43.5
    phone.locator(".chat-link").tap()
    phone.wait_for_selector(".bcell.hl")
    assert not phone.locator("#chat-panel").is_visible()
    assert phone.evaluate("(r) => { const e = document.querySelector('.bcell.hl').getBoundingClientRect(); return e.top >= 0 && e.bottom <= innerHeight; }", None)
    # reopening shows the conversation as it was
    phone.locator("#chat-fab").tap()
    phone.wait_for_selector("#chat-panel:not([hidden])")
    assert "Jest tu:" in log_text(phone)
    assert phone.locator("#chat-input").input_value() == ""


def test_phone_panel_follows_the_visible_viewport_when_the_keyboard_is_up(phone):
    go(phone, "#/find", ChatMock())
    phone.locator("#chat-fab").tap()
    phone.wait_for_selector("#chat-panel:not([hidden])")
    phone.evaluate("document.getElementById('chat-panel').style.setProperty('--chat-vh', '400px')")
    assert abs(phone.locator("#chat-panel").bounding_box()["height"] - 400) <= 1
    assert phone.locator("#chat-input").bounding_box()["y"] + phone.locator("#chat-input").bounding_box()["height"] <= 400


# --- the formatter -----------------------------------------------------------


def test_the_formatter_escapes_first_and_only_links_known_tokens(desk):
    go(desk, "#/find", ChatMock())
    out = desk.evaluate(
        """async () => {
          const {format} = await import('/hub2/chat.js');
          const links = [
            {raw: '[[where:5]]', kind: 'where', label: 'A / A1', href: '#/box/1?part=5'},
            {raw: '[[where:5]]', kind: 'where', label: 'B / B2', href: '#/box/2?part=5'},
            {raw: '[[part:7]]', kind: 'part', label: 'Rez <i>', href: 'javascript:alert(1)'},
          ];
          return {
            multi: format('Jest: [[where:5]]', links),
            evil: format('<img src=x onerror=alert(1)> **b** [[part:7]] [[part:8]]', links),
            list: format('Intro\\n- a **b**\\n- c\\n\\nKoniec\\nrazem', []),
            partial: format('Tekst [[part:1', [], true),
            pending: format('Tekst [[part:1]]', [], true),
            bold: format('2 * 3 ** 4', []),
          };
        }"""
    )
    assert out["multi"].count('class="chat-link') == 2 and "A / A1" in out["multi"] and "B / B2" in out["multi"]
    assert "<img" not in out["evil"] and "&lt;img" in out["evil"] and "<strong>b</strong>" in out["evil"]
    assert 'href="javascript' not in out["evil"] and "chat-link off" in out["evil"] and "Rez &lt;i&gt;" in out["evil"]
    assert "[[" not in out["evil"] and "part:8" in out["evil"]
    assert out["list"] == "<p>Intro</p><ul><li>a <strong>b</strong></li><li>c</li></ul><p>Koniec<br>razem</p>"
    assert out["partial"] == "<p>Tekst</p>"
    assert "chat-pending" in out["pending"]
    assert "<strong>" not in out["bold"]


# --- settings ----------------------------------------------------------------


def test_the_settings_card_shows_edits_and_saves_the_chat_settings(desk):
    notes = [{"id": 1, "at": "2026-11-24T10:00:00+00:00", "text": "Przycisk za mały", "route": "#/part/126", "issue_url": ""}]
    mock = ChatMock(notes=notes)
    go(desk, "#/settings/assistant", mock)
    desk.wait_for_selector("form[data-form=chat-settings]")
    desk.wait_for_load_state("networkidle")  # the settings screen redraws as its data arrives
    desk.wait_for_timeout(300)
    form = desk.locator("form[data-form=chat-settings]")
    assert form.locator("h3").inner_text() == PL["set.chat.title"]
    assert form.locator("input[name=enabled]").is_checked()
    assert form.locator("input[name=limit]").input_value() == "1"
    assert PL["set.chat.limit"] in form.inner_text() and "USD" in form.inner_text()
    assert form.locator("input[name=model_fast]").get_attribute("placeholder") == "claude-haiku-5-5"
    assert form.locator("input[name=model_fast]").input_value() == ""  # the factory model shows as a hint
    assert PL["set.chat.model_design_hint"] in form.inner_text()
    assert "szmidtpiotr/BOM_Manager" == form.locator("input[name=issue_repo]").input_value()
    page_text = desk.locator("#view").inner_text()
    assert "claude-opus-5-5" in page_text and "12" in page_text and "0,0313" in page_text  # usage
    assert "Przycisk za mały" in page_text and PL["set.chat.notes"] in page_text
    assert desk.locator("form[data-form=chat-prices] input[type=number]").count() == 12
    assert "24.11.2026" in desk.locator("form[data-form=chat-prices]").inner_text()
    form.locator("input[name=limit]").fill("2.5")
    form.locator("input[name=model_careful]").fill("claude-sonnet-5-6")
    form.locator("input[name=enabled]").uncheck()
    form.locator("button[type=submit]").click()
    desk.wait_for_function("() => !document.querySelector('form[data-form=chat-settings] input[name=enabled]').checked")
    put = next(b for m, p, b in mock.calls if m == "PUT" and p == "/settings")
    assert put["daily_limit_usd"] == 2.5 and put["enabled"] is False
    assert put["models"] == {"fast": "claude-haiku-5-5", "careful": "claude-sonnet-5-6", "design": "claude-opus-5-5"}
    assert put["issue_repo"] == "szmidtpiotr/BOM_Manager"
    # the prices: one model's four numbers
    prices = desk.locator("form[data-form=chat-prices]")
    prices.locator("input[name='p.0.input']").fill("0.2")
    prices.locator("button[type=submit]").click()
    desk.wait_for_function("() => document.querySelector(\"form[data-form=chat-prices] input[name='p.0.input']\").value === '0.2'")
    put = [b for m, p, b in mock.calls if m == "PUT" and p == "/settings"][-1]
    assert put["prices"]["claude-haiku-5-5"] == {"input": 0.2, "output": 0.5, "cache_read": 0.01, "cache_write": 0.125}
    assert len(put["prices"]) == 3


def test_the_settings_card_says_so_when_the_server_has_no_chat_yet(desk):
    go(desk, "#/settings/assistant", ChatMock(settings_status=404))
    desk.wait_for_selector("form[data-form=ai-engine]")
    desk.wait_for_function("(t) => document.getElementById('view').textContent.includes(t)", arg=PL["set.chat.unavailable"])
    assert desk.locator("form[data-form=ai-user]").count() == 1
    assert desk.locator("form[data-form=chat-settings]").count() == 0


def test_a_redraw_before_the_hashchange_does_not_overwrite_a_new_find_address(desk):
    # The cause of a flaky test: the shell redraws in a view transition, a little
    # after the address changed. If a new "#/find?q=..." arrives in that gap, the
    # old redraw used to rewrite it to "#/find" and the search was lost.
    go(desk, "#/find", ChatMock())
    desk.wait_for_selector(".prow")
    out = desk.evaluate(
        """async () => {
          const {syncFindUrl} = await import('/hub2/find.js');
          location.hash = '#/find?q=Testowy';   // changed from outside; its event has not run yet
          syncFindUrl();                        // a redraw that still holds the old (empty) search
          return location.hash;
        }"""
    )
    assert out == "#/find?q=Testowy"
    desk.wait_for_function("hub.state.q === 'Testowy'")
    assert _hash(desk) == "/find?q=Testowy"
