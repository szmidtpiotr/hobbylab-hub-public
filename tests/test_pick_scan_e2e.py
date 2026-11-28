"""Picking screen: camera scan in a real browser (spec 2026-11-18, stage 2).

Not part of the normal run — it needs a running hub:

    BOM_E2E_URL=http://127.0.0.1:8191 python3 -m pytest tests/test_pick_scan_e2e.py

Chromium gets a fake camera, and `BarcodeDetector` (missing on desktop Linux)
is replaced by a stub that "sees" whatever the test puts in `window.__codes`.
Creates a project and deletes it at the end.
"""

import os
import time

import pytest

BASE_URL = os.environ.get("BOM_E2E_URL", "").rstrip("/")
CHROME = os.environ.get("BOM_E2E_CHROME", "")

pytestmark = pytest.mark.skipif(not BASE_URL, reason="ustaw BOM_E2E_URL, żeby uruchomić test przeglądarkowy")

STUB = """
window.__codes = [];
window.BarcodeDetector = class { constructor() {} async detect() { return window.__codes; } };
"""


@pytest.fixture
def page():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME or None,
            args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
        )
        context = browser.new_context(permissions=["camera"])
        context.add_init_script(STUB)
        yield context.new_page()
        browser.close()


def api(page, method, path, body=None):
    return page.evaluate(
        """async ([url, method, body]) => {
            const r = await fetch(url, {method, headers: {'Content-Type': 'application/json'},
                                        body: body ? JSON.stringify(body) : undefined});
            return r.json();
        }""",
        [BASE_URL + path, method, body],
    )


def picked(page, pid):
    return sum(1 for i in api(page, "GET", f"/api/hub/projects/{pid}")["items"] if i["picked_at"])


def test_scan_keeps_the_camera_and_ticks_once_per_showing(page):
    page.goto(BASE_URL + "/hub/", wait_until="networkidle")
    pid = api(page, "POST", "/api/hub/projects", {"name": "E2E skan", "goal": "test"})["id"]
    try:
        api(page, "POST", f"/api/hub/projects/{pid}/items",
            {"items": [{"wanted": "A", "qty": 2, "part_id": 499}, {"wanted": "B", "qty": 1, "part_id": 499}]})
        page.goto(f"{BASE_URL}/hub/#/project/{pid}/pick", wait_until="networkidle")
        page.click('[data-act="pick-scan"]')
        page.wait_for_timeout(1000)
        page.evaluate("u => { window.__codes = [{rawValue: u}]; }", f"{BASE_URL}/hub/#/part/499")
        time.sleep(4.5)  # the label stays in front of the camera
        assert picked(page, pid) == 1  # one showing, one tick
        live = page.evaluate("() => { const v = document.querySelector('#pick-video'); return !!(v && v.isConnected && v.srcObject && !v.paused); }")
        assert live, "the camera picture is gone after the screen redrew"
        page.evaluate("() => { window.__codes = []; }")  # label taken away
        page.wait_for_timeout(1200)
        page.evaluate("u => { window.__codes = [{rawValue: u}]; }", f"{BASE_URL}/hub/#/part/499")
        page.wait_for_timeout(1500)
        assert picked(page, pid) == 2  # shown again on purpose: the second line
    finally:
        api(page, "POST", f"/api/hub/projects/{pid}/delete", {"name": "E2E skan", "confirm": "E2E skan"})
