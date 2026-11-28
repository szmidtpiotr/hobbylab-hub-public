"""Switching the main address /hub/ from the frozen frontend to hub2 (stage 10,
setting HUB_FRONTEND = old (default) | new, read on every request.

* old: nothing changes (bytes and headers), /hub-stary/ does not exist;
* new: /hub/ serves pwa/hub2 with hub2's caching rules (text rewritten only in the page,
  the manifest and the camera window), /hub-stary/ serves the frozen pwa/hub rewritten on
  the fly, /hub2/... redirects (302) to /hub/...;
* a real browser: the flag flips on a running app, an installed old worker is replaced by
  hub2's on the next load, and flipping back is a complete rollback.
"""

import asyncio
import json
import re
import shutil
import socket
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent import web
from bom_agent.config import ConfigError, load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample
from tests.test_hub2_cache import Recorder
from tests.test_hub_ui import client  # noqa: F401  (client is a fixture, used by name)

PWA = Path(__file__).resolve().parent.parent / "pwa"
INDEX = (PWA / "hub2" / "index.html").read_text(encoding="utf-8")
VERSION = re.search(r"/hub2/hub\.js\?v=(\d+)", INDEX).group(1)
STALE = str(int(VERSION) - 1)
FOREVER = "public, max-age=31536000, immutable"
OLD_ADDRESS = re.compile(r"(?<![\w/.-])/hub/")


def flip(client, value):
    """Change the flag of the running app (the settings object is frozen on purpose)."""
    object.__setattr__(client.app.state.settings, "hub_frontend", value)


@pytest.fixture
def flag(client):  # noqa: F811
    return lambda value: flip(client, value)


# --- the setting ----------------------------------------------------------------


def test_the_setting_defaults_to_old_and_rejects_anything_else():
    assert load_settings({"PARTDB_API_TOKEN": "t"}).hub_frontend == "old"
    assert load_settings({"HUB_FRONTEND": "NEW"}).hub_frontend == "new"
    assert load_settings({"HUB_FRONTEND": " "}).hub_frontend == "old"
    for bad in ("hub2", "yes", "1"):
        with pytest.raises(ConfigError, match="HUB_FRONTEND"):
            load_settings({"HUB_FRONTEND": bad})


# --- flag old: today's behaviour --------------------------------------------------


def test_old_flag_changes_nothing(client):  # noqa: F811
    page = client.get("/hub/")
    assert page.content == (PWA / "hub" / "index.html").read_bytes()
    assert page.headers["cache-control"] == "no-cache" and page.headers["etag"]
    assert client.get("/hub/manifest.webmanifest").content == (PWA / "hub" / "manifest.webmanifest").read_bytes()
    assert client.get("/hub/sw.js").content == (PWA / "hub" / "sw.js").read_bytes()
    assert client.get("/hub-stary/").status_code == 404
    assert client.get("/hub-stary/core.js").status_code == 404
    assert client.get("/hub2/").content == INDEX.encode()
    got = client.get(f"/hub2/v{VERSION}/core.js")
    assert got.headers["cache-control"] == FOREVER
    assert client.get("/hub2", follow_redirects=False).status_code == 301
    assert client.get("/hub2/manifest.webmanifest").json()["scope"] == "/hub2/"


# --- flag new ---------------------------------------------------------------------


def test_new_flag_serves_hub2_at_hub(client, flag):  # noqa: F811
    flag("new")
    page = client.get("/hub/")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-cache" and page.headers["etag"]
    assert "/hub2/" not in page.text and "<title>HobbyLab Hub</title>" in page.text
    assert f'{{"/hub/": "/hub/v{VERSION}/", "/hub/v{VERSION}/": "/hub/v{VERSION}/"}}' in page.text
    assert f'src="/hub/hub.js?v={VERSION}"' in page.text and 'href="/hub/manifest.webmanifest"' in page.text
    assert client.get("/hub/index.html").content == page.content
    # the ETag follows the rewritten bytes and revalidates
    assert client.get("/hub/", headers={"If-None-Match": page.headers["etag"]}).status_code == 304
    assert page.headers["etag"] != client.get("/hub2/", follow_redirects=False).headers.get("etag", "")

    manifest = client.get("/hub/manifest.webmanifest").json()
    assert manifest["id"] == manifest["start_url"] == manifest["scope"] == "/hub/"
    assert manifest["share_target"]["action"] == "/hub/share"
    assert manifest["name"] == "HobbyLab Hub" and manifest["short_name"] == "HobbyLab"
    assert "/hub2/" not in client.get("/hub/cam-window.html").text
    assert "/hub/cam-window.js" in client.get("/hub/cam-window.html").text


def test_new_flag_keeps_hub2_caching_rules_under_hub(client, flag):  # noqa: F811
    flag("new")
    for address in (f"/hub/v{VERSION}/core.js", f"/hub/hub.js?v={VERSION}", f"/hub/hub.css?v={VERSION}"):
        got = client.get(address)
        assert got.status_code == 200 and got.headers["cache-control"] == FOREVER, address
    assert client.get(f"/hub/v{VERSION}/core.js").content == (PWA / "hub2" / "core.js").read_bytes()
    for address in (f"/hub/v{STALE}/core.js", f"/hub/hub.js?v={STALE}", "/hub/core.js?v=x"):
        got = client.get(address)
        assert got.status_code == 404 and got.headers["cache-control"] == "no-store", address
    for address in ("/hub/sw.js", f"/hub/sw.js?v={VERSION}", f"/hub/sw.js?v={STALE}", "/hub/core.js", "/hub/i18n/pl.json"):
        got = client.get(address)
        assert got.status_code == 200 and got.headers["cache-control"] == "no-cache", address
        assert client.get(address, headers={"If-None-Match": got.headers["etag"]}).status_code == 304, address
    assert client.get("/hub/sw.js").content == (PWA / "hub2" / "sw.js").read_bytes()  # JS is never rewritten
    assert client.get("/hub/../../bom_agent/web.py").status_code == 404
    assert client.get(f"/hub/v{VERSION}/../../bom_agent/web.py").status_code == 404
    assert client.get("/hub/nope.js").status_code == 404
    assert client.get("/hub", follow_redirects=False).headers["location"] == "/hub/"


def old_text_files():
    return [p for p in sorted((PWA / "hub").rglob("*")) if p.is_file() and p.suffix in (".html", ".js", ".css", ".webmanifest")]


def test_frozen_frontend_lives_at_hub_stary_with_its_api_untouched(client, flag):  # noqa: F811
    flag("new")
    files = old_text_files()
    assert len(files) > 30
    for path in files:
        original = path.read_text(encoding="utf-8")
        got = client.get(f"/hub-stary/{path.relative_to(PWA / 'hub').as_posix()}")
        assert got.status_code == 200 and got.headers["cache-control"] == "no-cache" and got.headers["etag"], path
        assert not OLD_ADDRESS.search(got.text), path
        assert got.text.count("/api/hub/") == original.count("/api/hub/"), path
        assert got.text.count("/hub-stary/") == len(OLD_ADDRESS.findall(original)), path
    index = client.get("/hub-stary/").text
    assert "<title>HobbyLab Hub (old)</title>" in index and 'src="/hub-stary/hub.js?v=' in index
    manifest = client.get("/hub-stary/manifest.webmanifest").json()
    assert manifest["scope"] == manifest["start_url"] == manifest["id"] == "/hub-stary/"
    assert manifest["share_target"]["action"] == "/hub-stary/share"
    assert manifest["name"] == "HobbyLab Hub (old)" and manifest["short_name"] == "HobbyLab old"
    assert "/hub-stary/share" in client.get("/hub-stary/sw.js").text
    again = client.get("/hub-stary/core.js")
    assert client.get("/hub-stary/core.js", headers={"If-None-Match": again.headers["etag"]}).status_code == 304
    assert client.get("/hub-stary", follow_redirects=False).headers["location"] == "/hub-stary/"
    # non-text files are the files themselves; the i18n merge of the frozen tree stays
    font = "fonts/inter-latin-400-normal.woff2"
    assert client.get(f"/hub-stary/{font}").content == (PWA / "hub" / font).read_bytes()
    assert "hist.entity.assistant_question" in client.get("/hub-stary/i18n/en.json").json()
    assert client.get("/hub-stary/../../bom_agent/web.py").status_code == 404


def test_hub2_address_redirects_to_hub_with_a_302(client, flag):  # noqa: F811
    flag("new")
    for source, target in (("/hub2/foo?x=1", "/hub/foo?x=1"), ("/hub2", "/hub/"), ("/hub2/", "/hub/"),
                           ("/hub2/?shared=2", "/hub/?shared=2"), (f"/hub2/v{VERSION}/core.js", f"/hub/v{VERSION}/core.js")):
        got = client.get(source, follow_redirects=False)
        assert got.status_code == 302 and got.headers["location"] == target, source
    assert client.get("/hub2-shots/", follow_redirects=False).status_code != 302


def test_labels_and_the_rest_keep_pointing_at_hub(client, flag):  # noqa: F811
    flag("new")
    got = client.get("/U/a5", follow_redirects=False)
    assert got.headers["location"].endswith("/hub/#/unit/A5")
    assert client.get("/api/hub/status").status_code == 200


def test_blog_links_follow_the_flag(client, flag):  # noqa: F811
    from bom_agent.blog_mark import to_markdown

    mark = [{"url": "", "link": "#/part/1", "caption": "c", "kind": "part", "source": "s", "created_at": "2026-11-27T00:00:00"}]
    assert "/hub2/#/part/1" in to_markdown(mark, "http://x")
    assert "http://x/hub/#/part/1" in to_markdown(mark, "http://x", "en", "/hub/")


def test_the_flag_is_read_per_request(client, flag):  # noqa: F811
    old = client.get("/hub/").content
    flag("new")
    assert client.get("/hub/").content != old
    flag("old")
    assert client.get("/hub/").content == old
    assert client.get("/hub-stary/").status_code == 404


# --- a real browser ---------------------------------------------------------------


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("hub_switch")
    patch = pytest.MonkeyPatch()
    patch.setenv("BOM_DB_PATH", str(root / "bom.db"))

    async def seed():
        store = SqliteStore(root / "hub.db")
        await import_inventory(PartDbStore(sample()), store)
        db = Database(root / "bom.db")
        db.migrate()
        return store, IntakeQueue(db, root / "photos")

    with ThreadPoolExecutor(max_workers=1) as pool:
        store, queue = pool.submit(asyncio.run, seed()).result()
    settings = load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite",
                              "HUB_DB_PATH": str(store.path), "BOM_DB_PATH": str(root / "bom.db"),
                              "MEDIA_DIR": str(root / "media")})
    app = Recorder(create_app(settings, queue=queue))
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
    yield {"base": f"http://127.0.0.1:{port}", "app": app, "settings": settings}
    srv.should_exit = True
    thread.join(timeout=10)
    patch.undo()


@pytest.fixture
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except Exception as exc:  # no browser installed
            pytest.skip(f"Chromium is not available: {exc}")
        yield chromium
        chromium.close()


def _watch(context, errors):
    """Console errors and page errors of every page; no writes leave the browser."""
    def on_page(page):
        page.on("console", lambda m: errors.append(f"{page.url} {m.text}") if m.type == "error" and "Failed to load resource" not in m.text else None)
        # the sample data points a photo at a host that does not exist: not a fault of the app
        page.on("requestfailed", lambda r: errors.append(f"failed {r.url}") if "w.example" not in r.url else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url} {e}"))
    context.on("page", on_page)
    context.route("**/*", lambda route: route.abort() if route.request.method != "GET" else route.fallback())


def _settle(page):
    page.wait_for_function("() => document.querySelector('#view, .view, main')?.children.length > 0")
    page.wait_for_load_state("networkidle")


def _controller(page):
    return page.evaluate("() => navigator.serviceWorker.controller?.scriptURL ?? null")


def _wait_controller(page, predicate_js, arg=None):  # returns the page to use from now on
    """Wait until the page's controlling worker satisfies `predicate_js`.

    A freshly installed worker takes over by skipWaiting() + clients.claim(), but
    Chromium holds the activation back for as long as the *old* active worker has
    work in flight. Measured: when the old worker was idle-stopped just as the new
    one finished installing, it was restarted by the page's own requests and then
    never went idle again (the page keeps making requests), so the new worker sat
    in `waiting` for 120+ s while the page was open; closing the page and opening
    it again let it through (a reload in place can hang on the busy old worker)
    (versions seen over CDP: old `stopped` -> `starting` -> `running`, new stuck
    `installed`). That is browser timing, not the app. What the app promises is
    "the very next load is served by the new worker", so: give the takeover a
    short, honest chance, and if the page is still under the old worker, close it
    and open the address again like a user would (the waiting worker activates
    when no page is left under the old one), then wait for the real condition.
    """
    try:
        page.wait_for_function(predicate_js, arg=arg, timeout=8000)
        return page
    except Exception:
        url = page.url
        context = page.context
        page.close()
        page = context.new_page()
        page.goto(url)
        _settle(page)
        page.wait_for_function(predicate_js, arg=arg, timeout=30000)
        return page


def test_the_flag_flips_on_a_running_app_and_an_installed_old_worker_gives_way(browser, live):
    app, base, settings = live["app"], live["base"], live["settings"]
    object.__setattr__(settings, "hub_frontend", "old")
    errors: list[str] = []
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script("localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'en');")
    _watch(context, errors)

    # 1. the old frontend, its own worker in charge
    page = context.new_page()
    page.goto(base + "/hub/#/find")
    _settle(page)
    page.wait_for_function("() => navigator.serviceWorker.getRegistration('/hub/').then((r) => !!r?.active)")
    page.close()
    page = context.new_page()
    page.goto(base + "/hub/#/find")
    _settle(page)
    page.wait_for_function("() => navigator.serviceWorker.controller !== null")
    assert re.search(r"/hub/sw\.js\?v=\d+$", _controller(page))
    assert not re.search(rf"v={VERSION}$", _controller(page))
    assert page.locator(".newbadge").count() == 0 and page.locator("script[src*='/hub/hub.js']").count() == 1
    assert page.evaluate("() => document.title") == "HobbyLab Hub"
    page.close()

    # 2. flip to new on the running app: the very next load is the new frontend
    object.__setattr__(settings, "hub_frontend", "new")
    app.hits.clear()
    page = context.new_page()
    page.goto(base + "/hub/#/find")
    _settle(page)
    page = _wait_controller(page, "(v) => navigator.serviceWorker.controller?.scriptURL.endsWith('/hub/sw.js?v=' + v)", VERSION)
    sources = page.evaluate("() => performance.getEntriesByType('resource').map((e) => new URL(e.name).pathname).filter((p) => p.endsWith('.js'))")
    assert any(p == f"/hub/v{VERSION}/core.js" for p in sources), sources
    assert page.locator("script[src*='hub.js']").get_attribute("src") == f"/hub/hub.js?v={VERSION}"
    assert page.locator(".newbadge").count() == 0
    assert page.locator('a[data-old-link]').first.get_attribute("href").startswith("/hub-stary/#/")
    assert page.evaluate("() => document.title") == "HobbyLab Hub"
    manifest = page.evaluate("() => fetch(document.querySelector('link[rel=manifest]').href).then((r) => r.json())")
    assert manifest["id"] == "/hub/"
    assert not [a for a, _ in app.hits if a.startswith("/hub2/")], app.hits
    page.close()

    # the same address and the old /hub2/ address land in the same place
    part = json.loads(urllib.request.urlopen(base + "/api/warsztat/snapshot").read())["parts"][0]["id"]
    page = context.new_page()
    page.goto(base + f"/hub2/#/part/{part}")
    _settle(page)
    assert page.url == f"{base}/hub/#/part/{part}"
    page.close()

    # 3. the frozen frontend next to it, under its own address and scope
    page = context.new_page()
    page.goto(base + "/hub-stary/#/find")
    _settle(page)
    page.wait_for_function("() => navigator.serviceWorker.getRegistration('/hub-stary/').then((r) => !!r?.active)")
    scope = page.evaluate("() => navigator.serviceWorker.getRegistration('/hub-stary/').then((r) => r.scope)")
    assert scope == base + "/hub-stary/"
    assert page.evaluate("() => document.title") == "HobbyLab Hub (old)"
    assert not [a for a, s in app.hits if a.startswith("/hub-stary/") and s >= 400], app.hits
    page.close()

    # 4. one-step rollback: flag old, reload -> the old frontend and its old worker again
    object.__setattr__(settings, "hub_frontend", "old")
    page = context.new_page()
    page.goto(base + "/hub/#/find")
    _settle(page)
    page = _wait_controller(page, f"() => /\\/hub\\/sw\\.js\\?v=/.test(navigator.serviceWorker.controller?.scriptURL || '') && !navigator.serviceWorker.controller.scriptURL.endsWith('v={VERSION}')")
    old_src = re.search(r'src="(/hub/hub\.js\?v=\d+)"', (PWA / "hub" / "index.html").read_text(encoding="utf-8")).group(1)
    assert page.locator("script[src*='hub.js']").get_attribute("src") == old_src
    assert page.locator(".newbadge").count() == 0
    page.close()
    errors = [e for e in errors if not e.startswith("about:blank")]
    assert errors == [], "\n".join(errors)
    context.close()
