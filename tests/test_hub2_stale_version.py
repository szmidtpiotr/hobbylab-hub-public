"""A tab opened before a deploy recovers by itself (P6.9 follow-up, pwa/hub2/lazy.js).

The server answers a module address of any version but the current one with 404, so an
old tab that only now loads a lazy module (the bench camera) fails. The one central
handler asks the server for its version: newer -> a toast and one reload (or a button
when something typed would be lost), the same / no answer -> no reload, never a loop.
Skipped when Chromium is missing.
"""
import re

from tests.test_hub2_cache import _mark, _open, browser, hub  # noqa: F401  (fixtures are used by name)

NEW_KEYS = ["stale.reloading", "stale.unsaved", "stale.reload"]
# a click on a control of the bench camera: its code is loaded on first use
TRIGGER = """() => {
    const b = document.createElement('button');
    b.dataset.act = 'cam-probe'; b.id = 'probe'; b.textContent = 'probe';
    document.body.appendChild(b); b.click();
}"""


def _current(hub):
    index = (hub["hub2"] / "index.html").read_text(encoding="utf-8")
    return re.search(r"/hub2/hub\.js\?v=(\d+)", index).group(1)


def _deploy(hub, version):
    """The next version goes live: index.html and every module carry it."""
    old = _current(hub)
    index = hub["hub2"] / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace(old, version), encoding="utf-8")
    _mark(hub["hub2"], version)
    return version


def _context(browser):
    context = browser.new_context(viewport={"width": 1000, "height": 800}, service_workers="block")
    context.add_init_script("localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'en');")
    return context


def _navigations(page):
    return page.evaluate("() => performance.getEntriesByType('navigation').length + (window.__marker || 0)")


def test_stale_keys_exist_in_both_languages():
    import json
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent / "pwa" / "hub2" / "i18n"
    for code in ("pl", "en"):
        texts = json.loads((base / f"{code}.json").read_text(encoding="utf-8"))
        assert all(texts.get(key) for key in NEW_KEYS)
    pl = json.loads((base / "pl.json").read_text(encoding="utf-8"))
    assert pl["stale.reloading"] == "Jest nowa wersja — odświeżam…"


def test_an_old_tab_reloads_once_into_the_new_version_and_never_loops(browser, hub):  # noqa: F811
    context = _context(browser)
    current = _current(hub)
    page = _open(context, hub["base"])
    assert all(m.endswith(f"@{current}") for m in page.evaluate("() => [...globalThis.__mods]"))
    # a deploy while the tab stays open: the old module addresses are 404 from now on
    new = _deploy(hub, str(int(current) + 1))
    loads = []
    page.on("load", lambda: loads.append(1))
    page.evaluate(TRIGGER)
    page.wait_for_function("() => document.getElementById('toast')?.innerText.includes('new version')")
    page.wait_for_load_state("load")
    page.wait_for_function("(v) => (globalThis.__mods || []).length > 20 && globalThis.__mods.every((m) => m.endsWith('@' + v))", arg=new)
    page.wait_for_load_state("networkidle")
    assert len(loads) == 1
    assert page.evaluate("() => Boolean(sessionStorage.getItem('hub-stale-reload'))")
    # and the reloaded page works: the same control now loads the new camera module
    page.evaluate(TRIGGER)
    page.wait_for_function("() => globalThis.__mods.some((m) => m.startsWith('camera.js@'))")

    # a broken deploy: the reloaded page fails again against yet another version -> no second reload
    _deploy(hub, str(int(new) + 1))
    page.evaluate("() => { globalThis.__mods = ['kept@x']; }")
    page.evaluate("() => { document.getElementById('probe')?.remove(); }")
    # a module this page has not loaded yet (the tester) is refused
    page.evaluate("() => { const b = document.createElement('button'); b.dataset.act = 'tst-probe'; document.body.appendChild(b); b.click(); }")
    page.wait_for_timeout(2500)
    assert page.evaluate("() => globalThis.__mods") == ["kept@x"]  # no reload happened
    context.close()


def test_the_same_version_and_a_failing_import_is_no_reload(browser, hub):  # noqa: F811
    context = _context(browser)
    page = _open(context, hub["base"])
    page.route(re.compile(r"/camera\.js$"), lambda route: route.abort())
    page.evaluate("() => { globalThis.__alive = true; sessionStorage.clear(); }")
    page.evaluate(TRIGGER)
    page.wait_for_timeout(2000)
    assert page.evaluate("() => globalThis.__alive") is True  # the page was not reloaded
    assert "new version" not in page.evaluate("() => document.getElementById('toast')?.innerText || ''")
    assert page.evaluate("() => sessionStorage.getItem('hub-stale-reload')") is None
    context.close()


def test_a_check_that_cannot_be_made_is_no_reload(browser, hub):  # noqa: F811
    context = _context(browser)
    current = _current(hub)
    page = _open(context, hub["base"])
    _deploy(hub, str(int(current) + 1))
    # offline for the check: the index request fails, so the page cannot tell
    page.route(re.compile(r"/hub2/$"), lambda route: route.abort())
    page.evaluate("() => { globalThis.__mods = ['kept@x']; }")
    page.evaluate(TRIGGER)
    page.wait_for_timeout(2000)
    assert page.evaluate("() => globalThis.__mods") == ["kept@x"]
    context.close()


def test_typing_is_not_lost_to_the_reload_a_button_asks(browser, hub):  # noqa: F811
    context = _context(browser)
    current = _current(hub)
    page = _open(context, hub["base"])
    new = _deploy(hub, str(int(current) + 1))
    page.evaluate("""() => {
        const input = document.createElement('input');
        input.id = 'typed'; document.getElementById('view').appendChild(input);
        input.value = 'half a sentence';
        globalThis.__mods = ['kept@x'];
    }""")
    page.evaluate(TRIGGER)
    page.wait_for_selector("#toast [data-act=stale-reload]")
    page.wait_for_timeout(1500)
    assert page.evaluate("() => globalThis.__mods") == ["kept@x"]
    assert page.locator("#typed").input_value() == "half a sentence"
    assert page.evaluate("() => sessionStorage.getItem('hub-stale-reload')") is None
    page.locator("#toast [data-act=stale-reload]").click()
    page.wait_for_function("(v) => (globalThis.__mods || []).length > 20 && globalThis.__mods.every((m) => m.endsWith('@' + v))", arg=new)
    context.close()
