"""hub2 Recovery: "Order analysis" on the waiting card (docs/czat-zasieg-hub2.md, 11.4-11.6).

Static: the texts in both languages, the wiring, no styling added. Browser: the real hub2 files
against a throw-away server, with the camera bench and the assistant's endpoints answered by
the test (no bench, no model). Skipped when Chromium is missing."""

import json
import subprocess
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import HUB2, _page, _pl, _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _go
from tests.test_hub2_stage3b_rest import CAM, CAM_PHOTOS, CAM_STATE, _toast_text, mock_bench

ROOT = Path(__file__).resolve().parent.parent

KEYS = {
    "rec2.order": ("Zleć analizę", "Order analysis"),
    "rec2.order_ordered": ("Zlecone {time} — czeka na asystenta", "Ordered {time} — waiting for the assistant"),
    "rec2.order_cancel": ("Odwołaj", "Cancel"),
    "rec2.order_running": ("Asystent analizuje od {time}", "The assistant has been analysing since {time}"),
    "rec2.order_failed": ("Ostatnia analiza się nie udała: {why}", "The last analysis failed: {why}"),
    "rec2.order_appear": ("Kandydaci pojawią się na ekranie Odzysku przy {id}.",
                          "The candidates will appear on the Recovery screen at {id}."),
    "rec2.order_poll": ("Asystent sprawdza zlecenia co 5 minut.", "The assistant checks for jobs every 5 minutes."),
    "rec2.order_off": (
        "Zlecone. Stanowisko kamery jest teraz wyłączone, a wynik zapisuje się na nim — asystent zacznie, gdy stanowisko się połączy.",
        "Ordered. The camera bench is off right now and the result is saved there — the assistant starts once the bench connects."),
    "rec2.order_engine": (
        "Zlecenie analizy płytki działa tylko z silnikiem API (Ustawienia → Asystent AI). Przy silniku na komputerze wpisz w sesji asystenta „/odzysk {id}”.",
        'Ordering a board analysis works only with the API engine (Settings → AI assistant). With the computer engine, type "/odzysk {id}" in the assistant\'s session.'),
    "rec2.order_nokey": ("Brak klucza API — zlecenie czeka (Ustawienia → Asystent AI).",
                         "No API key — the order waits (Settings → AI assistant)."),
    "rec2.order_cancelled": ("Zlecenie odwołane.", "Order cancelled."),
    "jobs.kind.recovery": ("Analiza płytek do odzysku", "Analyse boards for recovery"),
}

# Registered in tests/test_hub2_ui.py: the keys only hub2 has.
RECOVERY_ORDER_TEXTS = tuple(KEYS)


def test_the_order_texts_exist_in_both_languages_with_the_agreed_words():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en, key
    assert set(pl) == set(en)


def test_the_card_is_wired_to_the_three_endpoints_and_keeps_the_command():
    js = _read("cam-recovery.js")
    assert "/api/assistant/recovery/${encodeURIComponent(id)}" in js
    assert "send('POST', '/api/assistant/recovery', {photo: board.id})" in js
    assert "send('DELETE', `/api/assistant/recovery/${Number(v)}`)" in js
    assert 'data-act="rec2-order"' in js and 'data-act="rec2-order-cancel"' in js
    assert "<code class=\"pre grow\">/odzysk ${esc(board.id)}</code>" in js, "the copyable command stays"
    assert "rec2-order" in js.split("export function makeActions")[1]


def test_no_css_no_old_frontend_and_no_version_bump_in_this_piece():
    # the old frozen frontend is untouched (relative to the commit this work started from)
    base = subprocess.run(["git", "merge-base", "HEAD", "7ec482a"], cwd=ROOT, capture_output=True, text=True)
    if base.returncode == 0:
        diff = subprocess.run(["git", "diff", "7ec482a", "--", "pwa/hub"], cwd=ROOT, capture_output=True, text=True)
        assert diff.stdout == ""
    assert "style=" not in _read("cam-recovery.js").split("function orderBlock")[1].split("function sideColumn")[0]


# --- browser ---------------------------------------------------------------------------------

BOARD = {"id": "Z9", "status": "waiting", "board": "zasilacz impulsowy", "proposed": 0, "stored": 0, "questions": 0}
META = {"id": "Z9", "width": 640, "height": 360, "cols": 12, "rows": 8, "candidates": [],
        "recovery": {"status": "waiting", "board": "zasilacz impulsowy"}}
def _jpeg() -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (640, 360), (40, 90, 40)).save(out, "JPEG")
    return out.getvalue()


JPEG = _jpeg()


def _screen(browser, server, order, **options):
    """The Recovery screen of board Z9; `order` is the dict the page's GET returns and may be changed."""
    context, page = _page(browser, server, **options)
    _pl(page)
    calls = {"post": [], "delete": []}
    mock_bench(page)

    def camera(route):
        tail = route.request.url.split("/call/", 1)[1].split("?", 1)[0]
        if tail.endswith(".jpg"):
            return route.fulfill(body=JPEG, content_type="image/jpeg")
        body = {
            "state": CAM_STATE, "cameras": {"cameras": [CAM]}, "photos": CAM_PHOTOS, "recovery": [BOARD],
            "recovery/locations": {"used": [], "suggestion": "P1-01", "slots": []},
            "photos/Z9.json": META, "recovery/Z9/status": {"items": []}, "photos/trash": [],
            "photos/dir": {"path": "/home/x", "home": "/home/x", "recent": []},
        }.get(tail)
        return route.fulfill(json=body) if body is not None else route.fulfill(status=404, body="")

    def assistant(route):
        request = route.request
        if request.method == "GET":
            return route.fulfill(json=order)
        if request.method == "POST":
            calls["post"].append(json.loads(request.post_data or "{}"))
            return route.fulfill(json=calls.get("answer") or {})
        calls["delete"].append(request.url.rsplit("/", 1)[1])
        order["job"] = {**order["job"], "state": "failed", "cancelled": True, "answer": ""}
        return route.fulfill(json={"job": order["job"]})

    page.route("**/api/hub/modules/camera/call/**", camera)
    page.route("**/api/assistant/recovery**", assistant)
    page.reload()
    page.wait_for_function("window.hub && hub.state.snap")
    _go(page, "#/module/camera/recovery/Z9")
    page.wait_for_selector("#rec2-side")
    page.wait_for_timeout(500)
    return context, page, calls


def _tap(page, selector):
    """A real touch on the button: scrolled to the middle of the screen first (Playwright's own
    minimal scroll leaves it under the bottom bar on a phone), then tapped where it is."""
    page.evaluate("(s) => document.querySelector(s).scrollIntoView({block: 'center'})", selector)
    page.wait_for_timeout(400)
    box = page.locator(selector).bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def _side(page):
    return page.locator("#rec2-side").inner_text()


def test_button_orders_then_shows_the_state_and_cancel_brings_it_back(browser, server):
    order = {"job": None, "bench_online": True, "engine": "api"}
    context, page, calls = _screen(browser, server, order, viewport={"width": 1440, "height": 900})
    try:
        assert "Czeka na analizę" in _side(page) and "/odzysk Z9" in _side(page)
        button = page.locator('#rec2-side [data-act="rec2-order"]')
        assert button.inner_text() == "Zleć analizę" and "pri" in button.get_attribute("class")
        # ordered: the page asks the server, which answers with the open job
        calls["answer"] = {"job": {"id": 7}, "wake": {"status": "started", "pending": 1}, "bench_online": True}
        order["job"] = {"id": 7, "state": "open", "created_at": "2026-11-26T14:02:00+00:00",
                        "updated_at": "2026-11-26T14:02:00+00:00", "note": "", "answer": "", "cancelled": False}
        button.click()
        assert _toast_text(page) == "Asystent ruszył. Kandydaci pojawią się na ekranie Odzysku przy Z9."
        assert calls["post"] == [{"photo": "Z9"}]
        page.wait_for_selector('#rec2-side [data-act="rec2-order-cancel"]')
        text = _side(page)
        assert "Zlecone " in text and " — czeka na asystenta" in text and "Odwołaj" in text
        assert "/odzysk Z9" in text, "the command stays as a secondary line"
        # taken by the assistant: running since, no cancel (the poll picks it up)
        order["job"] = {**order["job"], "state": "taken", "updated_at": "2026-11-26T14:03:00+00:00"}
        page.wait_for_selector("text=Asystent analizuje od", timeout=20000)
        assert page.locator('#rec2-side [data-act="rec2-order-cancel"]').count() == 0
        # failed: the reason and the button again
        order["job"] = {**order["job"], "state": "failed", "answer": "stanowisko offline"}
        page.wait_for_selector("text=Ostatnia analiza się nie udała: stanowisko offline", timeout=20000)
        assert page.locator('#rec2-side [data-act="rec2-order"]').count() == 1
        # ordered once more, then called off: back to the button
        order["job"] = {**order["job"], "id": 8, "state": "open", "answer": ""}
        page.locator('#rec2-side [data-act="rec2-order"]').click()
        page.wait_for_selector('#rec2-side [data-act="rec2-order-cancel"]')
        page.locator('#rec2-side [data-act="rec2-order-cancel"]').click()
        page.wait_for_selector('#rec2-side [data-act="rec2-order"]')
        assert calls["delete"] == ["8"]
    finally:
        context.close()


def test_honest_toasts_for_the_bench_off_and_for_the_other_engine(browser, server):
    order = {"job": None, "bench_online": False, "engine": "api"}
    context, page, calls = _screen(browser, server, order, viewport={"width": 390, "height": 844},
                                   has_touch=True, is_mobile=True)
    try:
        calls["answer"] = {"job": {"id": 7}, "wake": {"status": "nothing", "pending": 0}, "bench_online": False}
        _tap(page, '#rec2-side [data-act="rec2-order"]')
        assert _toast_text(page) == (
            "Zlecone. Stanowisko kamery jest teraz wyłączone, a wynik zapisuje się na nim — "
            "asystent zacznie, gdy stanowisko się połączy.")
        context.close()
        order = {"job": None, "bench_online": True, "engine": "agent"}
        context, page, calls = _screen(browser, server, order, viewport={"width": 390, "height": 844},
                                       has_touch=True, is_mobile=True)
        _tap(page, '#rec2-side [data-act="rec2-order"]')
        assert _toast_text(page) == (
            "Zlecenie analizy płytki działa tylko z silnikiem API (Ustawienia → Asystent AI). "
            "Przy silniku na komputerze wpisz w sesji asystenta „/odzysk Z9”.")
        assert calls["post"] == [], "the other engine orders nothing"
    finally:
        context.close()
