"""Caching of hub2's files (P6.9, docs/pamiec-podreczna-hub2.md).

Two halves:
* the server's headers: the address of the version it serves now is cached for
  good, an address of any other version is a 404 (never the current bytes),
  everything else is "no-cache" with a content ETag and a working 304; the old
  frontend /hub/ and the API keep their old headers;
* a real browser (the service worker needs a secure context, and
  http://127.0.0.1 is one): a warm open takes the shell from the worker's cache
  (the server sees the page, translations and the API, no module), and after a
  version bump the next open runs only the new version's modules, with no
  cache clearing by hand.
"""

import asyncio
import re
import shutil
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bom_agent import web
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample
from tests.test_hub_ui import client  # noqa: F401  (client is a fixture, used by name)

PWA = Path(__file__).resolve().parent.parent / "pwa"
INDEX = (PWA / "hub2" / "index.html").read_text(encoding="utf-8")
VERSION = re.search(r"/hub2/hub\.js\?v=(\d+)", INDEX).group(1)
STALE = str(int(VERSION) - 1)
FOREVER = "public, max-age=31536000, immutable"


# --- the server's headers -------------------------------------------------------


def test_the_version_is_one_number_in_index_html():
    """A bump is one change: every version mark in index.html is the same."""
    assert web.hub2_version() == VERSION
    marks = re.findall(r"\?v=(\d+)|/hub2/v(\d+)/", INDEX)
    numbers = {a or b for a, b in marks}
    assert numbers == {VERSION} and len(marks) >= 4
    assert f'{{"/hub2/": "/hub2/v{VERSION}/", "/hub2/v{VERSION}/": "/hub2/v{VERSION}/"}}' in INDEX
    # the map comes before the first module, or the browser ignores it
    assert INDEX.index('type="importmap"') < INDEX.index('type="module"')


def test_the_current_version_is_cached_for_good(client):  # noqa: F811
    for address in (f"/hub2/v{VERSION}/core.js", f"/hub2/hub.js?v={VERSION}",
                    f"/hub2/hub.css?v={VERSION}", f"/hub2/v{VERSION}/i18n.js"):
        got = client.get(address)
        assert got.status_code == 200, address
        assert got.headers["cache-control"] == FOREVER, address
        assert got.headers["etag"]
    module = client.get(f"/hub2/v{VERSION}/core.js")
    assert module.content == (PWA / "hub2" / "core.js").read_bytes()
    assert module.headers["content-type"].startswith("text/javascript")


def test_another_version_is_never_answered_with_the_current_bytes(client):  # noqa: F811
    for address in (f"/hub2/v{STALE}/core.js", f"/hub2/hub.js?v={STALE}",
                    f"/hub2/hub.css?v={int(VERSION) + 1}", "/hub2/v1/hub.js", "/hub2/core.js?v=x"):
        got = client.get(address)
        assert got.status_code == 404, address
        assert got.headers["cache-control"] == "no-store", address
    # the version folder is not a way out of pwa/hub2
    assert client.get(f"/hub2/v{VERSION}/../../bom_agent/web.py").status_code == 404
    assert client.get(f"/hub2/v{VERSION}/%2e%2e/%2e%2e/bom_agent/web.py").status_code == 404
    assert client.get(f"/hub2/v{VERSION}/nope.js").status_code == 404


def test_unversioned_files_revalidate_with_a_304(client):  # noqa: F811
    for address in ("/hub2/", "/hub2/core.js", "/hub2/i18n/en.json",
                    "/hub2/fonts/inter-latin-400-normal.woff2", "/hub2/manifest.webmanifest"):
        first = client.get(address)
        assert first.status_code == 200 and first.headers["cache-control"] == "no-cache", address
        etag = first.headers["etag"]
        again = client.get(address, headers={"If-None-Match": etag})
        assert again.status_code == 304 and again.content == b"", address
        assert again.headers["etag"] == etag and again.headers["cache-control"] == "no-cache"
        assert client.get(address, headers={"If-None-Match": '"other"'}).status_code == 200
        # a weak validator (a proxy that gzipped the answer) still matches
        assert client.get(address, headers={"If-None-Match": f"W/{etag}"}).status_code == 304


def test_the_etag_follows_the_content_not_the_clock(client, tmp_path, monkeypatch):  # noqa: F811
    """A rollback puts back files with OLDER times: only the content decides."""
    copy = tmp_path / "pwa"
    shutil.copytree(PWA / "hub2", copy / "hub2")
    monkeypatch.setattr(web, "PWA_DIR", copy)
    first = client.get("/hub2/core.js")
    module = copy / "hub2" / "core.js"
    stamp = module.stat()
    module.write_bytes(module.read_bytes() + b"\n// changed\n")
    import os
    os.utime(module, ns=(stamp.st_atime_ns, stamp.st_mtime_ns - 10**10))
    again = client.get("/hub2/core.js", headers={"If-None-Match": first.headers["etag"],
                                                 "If-Modified-Since": "Fri, 01 Jan 2100 00:00:00 GMT"})
    assert again.status_code == 200 and again.content.endswith(b"// changed\n")
    assert again.headers["etag"] != first.headers["etag"]


def test_a_bump_moves_the_version_without_a_restart(client, tmp_path, monkeypatch):  # noqa: F811
    copy = tmp_path / "pwa"
    shutil.copytree(PWA / "hub2", copy / "hub2")
    monkeypatch.setattr(web, "PWA_DIR", copy)
    index = copy / "hub2" / "index.html"
    new = str(int(VERSION) + 2)
    index.write_text(index.read_text(encoding="utf-8").replace(VERSION, new), encoding="utf-8")
    assert web.hub2_version() == new
    assert client.get(f"/hub2/v{VERSION}/core.js").status_code == 404
    assert client.get(f"/hub2/v{new}/core.js").headers["cache-control"] == FOREVER
    assert f"/hub2/v{new}/" in client.get("/hub2/").text


def test_the_worker_script_is_never_pinned(client):  # noqa: F811
    for address in ("/hub2/sw.js", f"/hub2/sw.js?v={VERSION}", f"/hub2/sw.js?v={STALE}"):
        got = client.get(address)
        assert got.status_code == 200 and got.headers["cache-control"] == "no-cache", address


def test_old_frontend_and_warsztat_keep_no_cache_and_gain_304(client):  # noqa: F811
    for address in ("/hub/", "/hub/core.js", "/hub/i18n/pl.json", "/"):
        got = client.get(address)
        assert got.status_code == 200 and got.headers["cache-control"] == "no-cache", address
        assert client.get(address, headers={"If-None-Match": got.headers["etag"]}).status_code == 304
    # /hub/ knows nothing of versions: a ?v= changes nothing there
    assert client.get("/hub/core.js?v=1").headers["cache-control"] == "no-cache"
    assert client.get("/hub/../../bom_agent/web.py").status_code == 404


def test_api_answers_are_untouched(client):  # noqa: F811
    for address in ("/api/hub/status", "/api/warsztat/snapshot", "/health"):
        got = client.get(address)
        assert got.status_code == 200, address
        assert "immutable" not in got.headers.get("cache-control", ""), address
        assert "etag" not in got.headers, address
    assert "immutable" not in client.get(f"/api/hub/status?v={VERSION}").headers.get("cache-control", "")


def test_the_worker_keeps_only_what_the_server_marked_immutable():
    sw = (PWA / "hub2" / "sw.js").read_text(encoding="utf-8")
    assert "/\\bimmutable\\b/.test(response.headers.get('cache-control')" in sw
    assert "url.pathname.startsWith('/api/') || url.pathname === '/health'" in sw
    # an old page must not get a copy of another version's file in its place
    assert "cache.match(url.href)" in sw


# --- a real browser -------------------------------------------------------------


class Recorder:
    """ASGI wrapper that notes every request the server gets."""

    def __init__(self, app):
        self.app = app
        self.hits: list[tuple[str, int]] = []

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        address = scope["path"] + (f"?{scope['query_string'].decode()}" if scope["query_string"] else "")

        async def noting(message):
            if message["type"] == "http.response.start":
                self.hits.append((address, message["status"]))
            await send(message)

        return await self.app(scope, receive, noting)


MARK = "\n;(globalThis.__mods ||= []).push({name!r} + '@{version}');\n"


def _mark(hub2: Path, version: str) -> None:
    """Each module reports its name and version when it runs."""
    for module in hub2.glob("*.js"):
        if module.name == "sw.js":
            continue
        text = re.sub(r"\n;\(globalThis\.__mods \|\|= \[\]\)\.push\(.*\);\n$", "", module.read_text(encoding="utf-8"))
        module.write_text(text + MARK.format(name=module.name, version=version), encoding="utf-8")


@pytest.fixture(scope="module")
def hub(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    root = tmp_path_factory.mktemp("hub2_cache")
    patch = pytest.MonkeyPatch()
    patch.setenv("BOM_DB_PATH", str(root / "bom.db"))
    copy = root / "pwa"
    shutil.copytree(PWA, copy, ignore=shutil.ignore_patterns("hub"))
    _mark(copy / "hub2", VERSION)
    patch.setattr(web, "PWA_DIR", copy)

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
    yield {"base": f"http://127.0.0.1:{port}", "app": app, "hub2": copy / "hub2"}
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


def _open(context, base):
    page = context.new_page()
    page.goto("about:blank")
    page.goto(base + "/hub2/#/find")
    page.wait_for_function("() => (globalThis.__mods || []).length > 20 && document.querySelector('#view')?.children.length > 0")
    page.wait_for_load_state("networkidle")
    return page


def _shell_hits(hits):
    """What the server served of the shell's code (modules, CSS)."""
    return [(a, s) for a, s in hits if re.match(r"/hub2/(v\d+/.*|.*\?v=\d+)$", a) and not a.startswith("/hub2/sw.js")]


def test_warm_open_comes_from_the_worker_and_a_bump_runs_only_new_modules(browser, hub):
    app, base = hub["app"], hub["base"]
    context = browser.new_context(viewport={"width": 390, "height": 844})
    context.add_init_script("localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'en');")

    # 1. first visit: the worker installs and takes the page over
    first = _open(context, base)
    first.wait_for_function("() => navigator.serviceWorker.controller !== null")
    cold = first.evaluate("() => [...globalThis.__mods]")
    assert cold and all(m.endswith(f"@{VERSION}") for m in cold)
    # the modules came from the versioned addresses
    assert any(a == f"/hub2/v{VERSION}/core.js" for a, _ in app.hits)
    first.close()
    first = _open(context, base)  # the first page the worker controls from its start

    # 2. warm open, the HTTP cache emptied: only the worker can have the shell
    cdp = context.new_cdp_session(first)
    cdp.send("Network.clearBrowserCache")
    app.hits.clear()
    warm = _open(context, base)
    assert warm.evaluate("() => navigator.serviceWorker.controller !== null")
    mods = warm.evaluate("() => [...globalThis.__mods]")
    assert sorted(mods) == sorted(cold)
    assert _shell_hits(app.hits) == [], _shell_hits(app.hits)
    others = sorted({a for a, _ in app.hits if not a.startswith("/api/")})
    # the page itself, translations, manifest, the outbox script, fonts refreshed in the background
    assert "/hub2/" in others
    assert all(a == "/hub2/" or a.startswith(("/hub2/i18n/", "/hub2/fonts/", "/hub2/manifest", "/outbox.js",
                                              "/icons/", "/hub2/sw.js")) for a in others), others
    warm.close()

    # 3. a deploy while a tab of the old version stays open
    new = str(int(VERSION) + 2)
    index = hub["hub2"] / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace(VERSION, new), encoding="utf-8")
    _mark(hub["hub2"], new)
    app.hits.clear()
    after = _open(context, base)
    mods = after.evaluate("() => [...globalThis.__mods]")
    assert mods and all(m.endswith(f"@{new}") for m in mods), mods
    assert sorted(m.split("@")[0] for m in mods) == sorted(m.split("@")[0] for m in cold)
    assert not any(f"v{VERSION}" in a or f"v={VERSION}" in a for a, _ in app.hits)
    assert any(a == f"/hub2/v{new}/core.js" for a, _ in app.hits)

    # the old tab still gets ITS files from the cache, and a file it never
    # loaded is refused, never answered with the new version's bytes
    old = first.evaluate("""async (v) => {
        const own = await fetch(`/hub2/v${v}/core.js`);
        const missing = await fetch(`/hub2/v${v}/tester.js`);
        return [own.status, (await own.text()).includes(`'@${v}'`), missing.status];
    }""", VERSION)
    assert old == [200, True, 404]

    # 4. once the old tabs are gone the new version's worker is in charge
    # (with an old tab open it may wait: correctness does not depend on which
    # worker runs, every address names its version), and the next open of the
    # new version is warm again
    first.close()
    after.close()
    app.hits.clear()
    again = _open(context, base)
    again.wait_for_function("(v) => navigator.serviceWorker.controller?.scriptURL.endsWith('v=' + v)", arg=new)
    assert all(m.endswith(f"@{new}") for m in again.evaluate("() => [...globalThis.__mods]"))
    assert _shell_hits(app.hits) == [], _shell_hits(app.hits)
    context.close()


def test_without_a_worker_the_http_cache_keeps_the_shell(browser, hub):
    """The LAN address (http://192.0.2.63:8091) has no service worker: the
    browser's own cache does the same job thanks to the immutable headers."""
    app, base = hub["app"], hub["base"]
    context = browser.new_context(service_workers="block")
    context.add_init_script("localStorage.setItem('hub-theme', 'light'); localStorage.setItem('hub-lang', 'en');")
    _open(context, base).close()
    app.hits.clear()
    page = _open(context, base)
    assert page.evaluate("() => navigator.serviceWorker?.controller ?? null") is None
    assert _shell_hits(app.hits) == [], _shell_hits(app.hits)
    statuses = {a: s for a, s in app.hits if a.startswith("/hub2/i18n/") or a == "/hub2/"}
    assert statuses and set(statuses.values()) <= {200, 304}
    context.close()
