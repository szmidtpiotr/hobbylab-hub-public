"""Stage 9 of hub2, chat window (P9.2 microphone, P9.3 questions look, P9.4 move and resize, off reasons).

Browser tests against the throw-away server of stage 1; the chat routes are mocked in the browser
(`ChatMock`), and so are the question routes (a realistic external card fix, shaped like the
server's `questions.view`). Skipped when Chromium is missing."""

import json
import re
from pathlib import Path

import pytest

from tests.test_hub2_chat import ChatMock, go, open_chat
from tests.test_hub2_stage1 import browser, server  # noqa: F401  (fixtures are used by name)

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"

NEW_KEYS = [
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
]

LONG_URL = (
    "https://www.tme.eu/pl/details/ecr-100-25-pan-long-product-code-with-a-very-long-slug/"
    "kondensatory-elektrolityczne-tht/panasonic/ee-fr1e101p-extra-long-tail-segment-0123456789abcdef/"
    "?utm_source=hub&utm_medium=agent&utm_campaign=card-fix"
)
PART_NAME = "Kondensator elektrolityczny 100 uF 25 V Panasonic FR serii low ESR z bardzo długą nazwą handlową"


def texts(code):
    return json.loads((HUB2 / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


def fix_question(qid=7, url=LONG_URL):
    lines = [
        f"{PART_NAME} · #1771 · P412",
        "Nazwa: „Kondensator 100u” → „Kondensator elektrolityczny 100 uF 25 V”",
        "Producent: (puste) → „Panasonic”",
        "Obudowa: (puste) → „Radial D6.3 x 11 mm”",
        "Karta katalogowa: dodać link " + url[:150],
        "Uwaga agenta: " + "Dane z karty katalogowej producenta, sprawdzone w dwóch sklepach. " * 2,
        "Źródło: " + url[:191],
    ]
    return {
        "id": qid, "created_at": "2026-11-27T12:00:00+00:00", "source": "ext:1", "job_id": None,
        "origin": {"kind": "external", "name": "Perplexity", "prefix": "hlk_abc"},
        "text": f"Propozycja od „Perplexity”: poprawić kartę #1771 {PART_NAME[:60]}? Źródło: {url}"[:300],
        "answers": ["Zrób", "Nie"], "allow_other": False, "confirms": None, "status": "open",
        "answer": None, "answer_index": None, "answered_at": None, "withdrawn_reason": None,
        "things": [{"kind": "part", "id": 1771, "code": "#1771", "label": PART_NAME + " · #1771 · P412",
                    "href": "#/part/1771", "gone": False}],
        "collective": False,
        "action": {"kind": "card_fix", "title": "Poprawić kartę części (propozycja agenta)", "lines": lines},
        "effect": None, "can_undo": False,
    }


def install_questions(page, items):
    def handle(route):
        path = route.request.url.split("/api/hub/questions", 1)[1].split("?")[0]
        body = {"open": len(items)} if path == "/count" else {"questions": items, "open": len(items)}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    page.route("**/api/hub/questions**", handle)


def make_page(browser, server, scheme="light", phone=False):  # noqa: F811
    opts = ({"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True} if phone
            else {"viewport": {"width": 1440, "height": 900}})
    page = browser.new_context(locale="pl-PL", color_scheme=scheme, **opts).new_page()
    page.base = server["base"] + "/hub2/"
    return page


def rect(page, sel):
    return page.evaluate(
        """(s) => { const r = document.querySelector(s).getBoundingClientRect();
          return {x: r.x, y: r.y, w: r.width, h: r.height, r: r.right, b: r.bottom}; }""", sel)


# --- static ---------------------------------------------------------------------------------------


def test_texts_are_in_both_languages_and_the_code_knows_the_new_reasons():
    pl, en = texts("pl"), texts("en")
    for key in NEW_KEYS:
        assert key in pl and key in en, key
    assert "Komputer z asystentem jest wyłączony albo niepołączony" in pl["chat.off.bench_offline"]
    assert "Claude Code na komputerze nie jest gotowy albo zalogowany" in pl["chat.off.bench_claude"]
    assert "Program na komputerze jest za stary — zaktualizuj hobbylab-bench" in pl["chat.off.bench_old"]
    for key in ("bench_offline", "bench_claude", "bench_old"):
        assert "„API”" in pl[f"chat.off.{key}"] and "Asystent" in pl[f"chat.off.{key}"]
    js = (HUB2 / "chat.js").read_text(encoding="utf-8")
    assert re.search(r"OFF_REASONS = \[[^\]]*bench_offline[^\]]*bench_claude[^\]]*bench_old", js)
    assert "'hub2.chat.window'" in js


# --- off reasons ------------------------------------------------------------------------------------


@pytest.mark.parametrize("reason", ["bench_offline", "bench_claude", "bench_old"])
def test_the_new_off_reasons_say_why_and_point_to_settings(browser, server, reason):  # noqa: F811
    page = make_page(browser, server)
    go(page, "#/find", ChatMock(state={"ready": False, "reason": reason, "via": "bench"}))
    open_chat(page)
    page.wait_for_selector("#chat-off:not([hidden])")
    assert page.locator("#chat-off p").inner_text() == texts("pl")[f"chat.off.{reason}"]
    assert page.locator('#chat-off a[href="#/settings/assistant"]').count() == 1
    page.context.close()


# --- P9.3 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("is_phone", [False, True], ids=["desk", "phone"])
def test_p93_one_proposal_is_short_readable_and_its_buttons_are_in_view(browser, server, scheme, is_phone):  # noqa: F811
    # Since P9.5 an external agent's proposal is no card of its own: the chat shows a summary line and
    # "Przejrzyj" opens the review. The P9.3 look (short title, domain link, readable rows, buttons in
    # view without scrolling) now belongs to that review card.
    from tests.test_hub2_fix_proposals_ui import FixMock, proposal

    page = make_page(browser, server, scheme, is_phone)
    FixMock([proposal(7, part=1771, name=PART_NAME, url=LONG_URL)]).install(page)
    go(page, "#/find", ChatMock())
    open_chat(page)
    assert page.locator(".chat-q").count() == 0  # not a card in the questions list
    page.locator(".chat-fixsum").get_by_role("button", name="Przejrzyj").click()
    card = page.locator(".chat-review")
    card.wait_for()
    # the title is built from the fields; the long text and the address are not in it
    assert card.locator(".chat-card-t").inner_text() == "Perplexity proponuje poprawki karty #1771"
    part = card.locator(".chat-q-part .chat-link")
    assert part.inner_text().startswith("Kondensator elektrolityczny 100 uF")
    assert part.evaluate("e => getComputedStyle(e).whiteSpace") == "nowrap"
    assert part.evaluate("e => e.scrollWidth > e.clientWidth")  # cut with an ellipsis, one line
    assert part.evaluate("e => e.getBoundingClientRect().height") < 40
    # the source: its own line, the domain only, the link goes to the whole address
    src = card.locator(".fix-src a")
    assert src.inner_text() == "tme.eu"
    assert src.get_attribute("target") == "_blank" and "noopener" in src.get_attribute("rel")
    assert src.get_attribute("href").startswith("https://www.tme.eu/pl/details/")
    assert "http" not in card.locator(".fix-src").inner_text()
    # one row per change; a long value is clamped to three lines
    rows = card.locator(".fix-row")
    assert rows.count() == 5
    assert rows.nth(1).locator(".f").inner_text() == "Producent"
    for i in range(rows.count()):
        v = rows.nth(i).locator(".fix-chg")
        assert v.evaluate("e => getComputedStyle(e).overflowWrap") == "anywhere"
        lh = v.evaluate("e => parseFloat(getComputedStyle(e).lineHeight)")
        assert v.evaluate("e => e.getBoundingClientRect().height") <= 3 * lh + 1
    # nothing scrolls sideways; the section has no scroll of its own
    m = page.evaluate(
        """() => { const q = (s) => document.querySelector(s);
          return {panel: [q('#chat-panel').scrollWidth, q('#chat-panel').clientWidth],
                  qs: [q('#chat-qs').scrollWidth, q('#chat-qs').clientWidth],
                  qsY: [q('#chat-qs').scrollHeight, q('#chat-qs').clientHeight],
                  qsOverflow: getComputedStyle(q('#chat-qs')).overflowY,
                  page: [document.documentElement.scrollWidth, innerWidth]}; }""")
    assert m["panel"][0] <= m["panel"][1] and m["qs"][0] <= m["qs"][1] and m["page"][0] <= m["page"][1], m
    assert m["qsY"][0] <= m["qsY"][1] and m["qsOverflow"] == "visible", m
    # "Zrób" / "Nie" are inside the view and inside the window without scrolling anything
    vw, vh = page.evaluate("[innerWidth, innerHeight]")
    panel = rect(page, "#chat-panel")
    boxes = {}
    for name in ("Zrób", "Nie", "Pomiń"):
        b = card.get_by_role("button", name=name, exact=True).bounding_box()
        boxes[name] = b
        assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= vw and b["y"] + b["height"] <= vh, (name, b)
        assert b["y"] + b["height"] <= panel["b"] + 0.5 and b["x"] + b["width"] <= panel["r"] + 0.5, (name, b, panel)
    print(f"P9.3 {scheme} {'phone' if is_phone else 'desk'}: panel {panel['w']:.0f}x{panel['h']:.0f}, "
          f"Zrob y={boxes['Zrób']['y']:.0f}..{boxes['Zrób']['y'] + boxes['Zrób']['height']:.0f}, "
          f"view {vw}x{vh}, scrollW panel/qs {m['panel']}/{m['qs']}")
    page.context.close()


def test_p93_other_questions_keep_their_plain_look(browser, server):  # noqa: F811
    page = make_page(browser, server)
    plain = fix_question(8)
    plain.update(origin=None, source="mcp", action=None, answers=["Jedna taśma", "Osobne części"],
                 text="Czy to ta sama część co #126?")
    install_questions(page, [plain])
    go(page, "#/find", ChatMock())
    open_chat(page)
    card = page.locator('.chat-q[data-qid="8"]')
    card.wait_for()
    assert card.locator(".chat-card-t").inner_text() == "Czy to ta sama część co #126?"
    assert card.locator(".chat-q-src").count() == 0
    page.context.close()


# --- P9.4 -----------------------------------------------------------------------------------------

KEY = "hub2.chat.window"


def stored(page):
    return page.evaluate("(k) => JSON.parse(localStorage.getItem(k) || 'null')", KEY)


def inside(page, margin=0):
    p = rect(page, "#chat-panel")
    vw, vh = page.evaluate("[innerWidth, innerHeight]")
    assert (p["x"] >= margin - 0.5 and p["y"] >= margin - 0.5
            and p["r"] <= vw - margin + 0.5 and p["b"] <= vh - margin + 0.5), (p, vw, vh)
    return p


def drag(page, x0, y0, x1, y1):
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=5)
    page.mouse.up()


def test_p94_drag_resize_clamp_persist_and_restore(browser, server):  # noqa: F811
    page = make_page(browser, server)
    go(page, "#/find", ChatMock())
    open_chat(page)
    start = rect(page, "#chat-panel")
    assert stored(page) is None
    # drag by the title bar
    hd = rect(page, ".chat-hd")
    drag(page, hd["x"] + 60, hd["y"] + 20, hd["x"] - 340, hd["y"] - 180)
    moved = rect(page, "#chat-panel")
    assert abs(moved["x"] - (start["x"] - 400)) <= 2 and abs(moved["y"] - (start["y"] - 200)) <= 2, (start, moved)
    assert abs(moved["w"] - start["w"]) <= 1 and abs(moved["h"] - start["h"]) <= 1
    assert stored(page) == {"x": round(moved["x"]), "y": round(moved["y"]), "w": round(moved["w"]), "h": round(moved["h"])}
    # a title button does not drag
    new = rect(page, '.chat-hd [data-act="chat-new"]')
    drag(page, new["x"] + 10, new["y"] + 10, new["x"] + 60, new["y"] + 60)
    assert rect(page, "#chat-panel")["x"] == moved["x"]
    # dragging far outside stops at the view (8 px margin)
    hd = rect(page, ".chat-hd")
    drag(page, hd["x"] + 60, hd["y"] + 20, -500, -500)
    corner = inside(page, 8)
    assert corner["x"] == 8 and corner["y"] == 8
    # resize from the bottom right corner
    r = rect(page, "#chat-panel")
    drag(page, r["r"] - 4, r["b"] - 4, r["r"] + 120, r["b"] + 90)
    grown = rect(page, "#chat-panel")
    assert abs(grown["w"] - (r["w"] + 124)) <= 2 and abs(grown["h"] - (r["h"] + 94)) <= 2, (r, grown)
    assert grown["x"] == 8 and grown["y"] == 8
    # the left edge pushed far to the right stops at the minimum width, the right edge stays
    drag(page, grown["x"] + 3, grown["y"] + grown["h"] / 2, grown["x"] + 900, grown["y"] + grown["h"] / 2)
    small = rect(page, "#chat-panel")
    assert abs(small["w"] - 320) <= 1 and abs(small["r"] - grown["r"]) <= 1, (grown, small)
    # the right edge pulled far to the right stops at the view
    drag(page, small["r"] - 3, small["y"] + small["h"] / 2, 3000, small["y"] + small["h"] / 2)
    wide = inside(page, 8)
    assert abs(wide["r"] - (1440 - 8)) <= 1
    # the bottom edge pulled far up stops at the minimum height
    drag(page, wide["x"] + wide["w"] / 2, wide["b"] - 3, wide["x"] + wide["w"] / 2, 0)
    short = rect(page, "#chat-panel")
    assert abs(short["h"] - 360) <= 1, short
    # the browser window gets smaller: the panel is pulled back into the view
    page.set_viewport_size({"width": 701, "height": 500})
    pulled = inside(page, 8)
    page.set_viewport_size({"width": 1440, "height": 900})
    # persisted: a reload gives the same place and size
    saved = stored(page)
    assert saved and saved["w"] >= 320 and saved["h"] >= 360
    page.reload()
    page.wait_for_selector("#chat-panel:not([hidden])")
    again = inside(page, 8)
    assert abs(again["x"] - saved["x"]) <= 1 and abs(again["w"] - saved["w"]) <= 1 and abs(again["h"] - saved["h"]) <= 1
    # restore defaults from the title bar's menu, by keyboard
    page.locator('[data-act="chat-win-reset"]').focus()
    page.keyboard.press("Enter")
    back = rect(page, "#chat-panel")
    assert all(abs(back[k] - start[k]) <= 1 for k in ("x", "y", "w", "h")), (start, back)
    assert stored(page) is None
    print(f"P9.4 start {start['w']:.0f}x{start['h']:.0f}@{start['x']:.0f},{start['y']:.0f}; moved {moved['x']:.0f},{moved['y']:.0f}; "
          f"grown {grown['w']:.0f}x{grown['h']:.0f}; min {small['w']:.0f}x{short['h']:.0f}; "
          f"701x500 -> {pulled['w']:.0f}x{pulled['h']:.0f}@{pulled['x']:.0f},{pulled['y']:.0f}")
    page.context.close()


def test_p94_a_saved_position_outside_the_view_is_clamped_on_load(browser, server):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script(
        "try { localStorage.setItem('hub2.chat.window', JSON.stringify({x: 5000, y: -300, w: 3000, h: 100})); } catch (e) {}")
    go(page, "#/find", ChatMock())
    open_chat(page)
    p = inside(page, 8)
    assert p["w"] <= 1440 - 16 + 1 and p["h"] >= 360 - 1
    page.context.close()


def test_p94_broken_storage_leaves_the_default_window(browser, server):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script("try { localStorage.setItem('hub2.chat.window', '{not json'); } catch (e) {}")
    go(page, "#/find", ChatMock())
    open_chat(page)
    p = rect(page, "#chat-panel")
    assert abs(p["w"] - 400) <= 1 and abs(p["r"] - (1440 - 24)) <= 1
    page.context.close()


def test_p94_the_phone_stays_a_full_screen_sheet(browser, server):  # noqa: F811
    page = make_page(browser, server, phone=True)
    page.add_init_script(
        "try { localStorage.setItem('hub2.chat.window', JSON.stringify({x: 40, y: 60, w: 330, h: 400})); } catch (e) {}")
    go(page, "#/find", ChatMock())
    open_chat(page)
    p = rect(page, "#chat-panel")
    assert p["x"] == 0 and p["w"] == 390 and p["h"] >= 800, p
    assert not page.locator('[data-act="chat-win-reset"]').is_visible()
    assert page.locator(".chat-grip").first.is_hidden()
    page.context.close()


# --- P9.2 -----------------------------------------------------------------------------------------

MIC_STUB = """
(() => {
  window.__mic = {tracksStopped: 0, asked: 0, starts: 0, type: null, deny: false};
  const track = {stop() { window.__mic.tracksStopped += 1; }};
  const media = navigator.mediaDevices || {};
  media.getUserMedia = async () => {
    window.__mic.asked += 1;
    if (window.__mic.deny) throw new DOMException('no', 'NotAllowedError');
    return {getTracks: () => [track]};
  };
  try { Object.defineProperty(navigator, 'mediaDevices', {value: media, configurable: true}); } catch (e) {}
  window.MediaRecorder = class {
    static isTypeSupported(t) { return t === 'audio/ogg;codecs=opus' || t === 'audio/mp4'; }
    constructor(stream, opts) { this.mimeType = (opts && opts.mimeType) || ''; window.__mic.type = this.mimeType; }
    start() { window.__mic.starts += 1; }
    stop() {
      if (this.ondataavailable) this.ondataavailable({data: new Blob(['abc'], {type: this.mimeType})});
      setTimeout(() => this.onstop && this.onstop(), 0);
    }
  };
})();
"""


def transcribe_route(page, calls, status=200, body=None):
    def handle(route):
        req = route.request
        calls.append({"type": req.headers.get("content-type"), "size": len(req.post_data_buffer or b"")})
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body or {"text": "wpisz to"}))

    page.route("**/api/chat/transcribe", handle)


def test_p92_no_microphone_button_without_stt_or_without_the_browser_parts(browser, server):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script(MIC_STUB)
    go(page, "#/find", ChatMock(state={"stt": False}))
    open_chat(page)
    page.wait_for_selector("#chat-input")
    assert page.locator("#chat-mic").count() == 0
    page.context.close()
    # stt true but no MediaRecorder: still nothing, and no empty slot
    page = make_page(browser, server)
    page.add_init_script("delete window.MediaRecorder;")
    go(page, "#/find", ChatMock(state={"stt": True}))
    open_chat(page)
    page.wait_for_selector("#chat-input")
    assert page.locator("#chat-mic").count() == 0
    assert page.locator("#chat-inrow > *:not([hidden])").count() == 2  # field and Send
    page.context.close()


def test_p92_record_stop_transcribe_appends_text_and_stops_the_tracks(browser, server):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script(MIC_STUB)
    calls = []
    go(page, "#/find", ChatMock(state={"stt": True}))
    transcribe_route(page, calls)
    open_chat(page)
    mic = page.locator("#chat-mic")
    mic.wait_for()
    page.locator("#chat-input").fill("Ile mam")
    mic.click()
    page.wait_for_selector("#chat-mic.rec")
    assert page.locator("#chat-input").get_attribute("placeholder") == "Mów…"
    page.wait_for_function("document.querySelector('#chat-mic .chat-mic-t').textContent.trim() === '1 s'")
    assert page.evaluate("window.__mic.type") == "audio/ogg;codecs=opus"  # the first supported one
    mic.click()
    page.wait_for_function("document.querySelector('#chat-input').value === 'Ile mam wpisz to'")
    assert calls == [{"type": "audio/ogg;codecs=opus", "size": 3}], calls
    assert page.evaluate("window.__mic.tracksStopped") == 1
    assert page.evaluate("document.activeElement.id") == "chat-input"
    assert page.evaluate("document.querySelector('#chat-input').selectionStart") == len("Ile mam wpisz to")
    assert "rec" not in (page.locator("#chat-mic").get_attribute("class") or "").split()
    assert page.locator("#chat-send").is_enabled()
    assert not page.locator("#chat-micerr").is_visible()
    page.context.close()


def test_p92_errors_show_a_short_message_under_the_field(browser, server):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script(MIC_STUB)
    calls = []
    go(page, "#/find", ChatMock(state={"stt": True}))
    transcribe_route(page, calls, status=503,
                     body={"detail": "Rozpoznawanie mowy działa, gdy komputer przy stole jest włączony."})
    open_chat(page)
    page.locator("#chat-mic").click()
    page.wait_for_selector("#chat-mic.rec")
    page.locator("#chat-mic").click()
    page.wait_for_selector("#chat-micerr:not([hidden])")
    assert "komputer przy stole" in page.locator("#chat-micerr").inner_text()
    assert page.locator("#chat-input").input_value() == ""
    # permission denied
    page.evaluate("window.__mic.deny = true")
    page.locator("#chat-mic").click()
    page.wait_for_function("document.querySelector('#chat-micerr').textContent.includes('Brak dostępu do mikrofonu')")
    assert page.evaluate("window.__mic.starts") == 1  # the second tap never recorded
    page.context.close()


def test_p92_recording_stops_by_itself_after_120_seconds(browser, server):  # noqa: F811
    page = make_page(browser, server)
    page.add_init_script(MIC_STUB)
    calls = []
    go(page, "#/find", ChatMock(state={"stt": True}))
    transcribe_route(page, calls)
    open_chat(page)
    page.locator("#chat-mic").click()
    page.wait_for_selector("#chat-mic.rec")
    page.clock.install()
    page.clock.run_for(121_000)
    page.wait_for_function("document.querySelector('#chat-input').value === 'wpisz to'")
    assert len(calls) == 1 and page.evaluate("window.__mic.tracksStopped") == 1
    page.context.close()
