#!/usr/bin/env python3
"""Screenshot pairs of the OLD hub frontend (/hub/) and the NEW one (/hub2/).

Runs on the browser host with the system python3 + Playwright (sync API,
Chromium headless) + Pillow. No other dependencies.

    python3 shots_hub2.py --base http://192.0.2.63:8091 --out DIR [--only ID ...]

For every screen x viewport it opens the old and then the new frontend back to
back, takes a viewport shot and a full-page shot, compares old and new pixel
by pixel, and writes into DIR: the images (lossless WebP), data.json and one
self-contained index.html (Polish) for the owner to flip through.

SAFETY (the app holds the owner's real inventory): the script never writes.
  * every request whose method is not GET/HEAD/OPTIONS is aborted and logged;
  * service workers are blocked;
  * screens are reached by hash navigation only (the app's own routes, incl.
    "#/find?q=...&tab=...&cat=..." which restores a search from the address);
    the only clicks are the phone "More" tab (handler `more-menu` in
    pwa/hub/hub.js, just opens a read-only sheet) and the chat button of the NEW
    frontend (`chat-toggle` in pwa/hub2/chat.js: opening the window only issues
    GETs - state, open questions, the stored conversation; POSTs happen only on
    sending a message, which this script never does);
  * bench modules (camera, tester, battery): landing screen only, no clicks.
Exit code: 0 when every screen was captured (differences are expected in later
rollout stages and are NOT a failure), 1 when a screen could not be captured.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import json
import sys
import time
import urllib.request
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

FRONTENDS = (("old", "/hub/"), ("new", "/hub2/"))
VIEWPORTS = {
    "desktop": dict(viewport={"width": 1440, "height": 900}, device_scale_factor=1, is_mobile=False, has_touch=False),
    "phone": dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True),
}
FIXED_BOTTOM = {"phone": 90}  # CSS px: the tab bar fixed to the bottom of the phone viewport
VIEWPORT_PL = {"desktop": "komputer 1440×900", "phone": "telefon 390×844"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
TALL_LIMIT = 16000  # device px: up to this a page is shot in one go in a viewport as tall as the page
MAX_FULL_HEIGHT = 12000  # CSS px; a longer page is cut (and says so)
# Chromium's rasteriser is not bit-exact between two loads of the SAME page
# (measured old vs old: a few dozen pixels off by 1-2 levels at rounded corners
# and anti-aliased text). A pixel counts as changed only above this per-channel
# level difference; the exact count is kept too ("exact_differing").
TOLERANCE = 12
CHROMIUM_ARGS = ["--disable-gpu", "--disable-lcd-text", "--font-render-hinting=none", "--disable-font-subpixel-positioning"]
BLOCK = 16  # px; grid cell for grouping the changed pixels into regions


# --- screens ----------------------------------------------------------------
# id, Polish title, hash (may use {placeholders} resolved at run time), how it is
# reached (documented), viewports. `steps` = extra read-only clicks. `old_hash` = the
# address the OLD frontend is opened at when it has no such screen (default: the same).
# `steps_new` = read-only clicks done on the NEW frontend only (the old one has no such control).

def screen_list(ctx: dict) -> list[dict]:
    """The declared screens. `ctx` holds ids resolved from the live data."""
    S = []

    def add(sid, title, hash_, how="adres (hash)", viewports=("desktop", "phone"), steps=None, module=False, old_hash=None, steps_new=None):
        S.append(dict(id=sid, title=title, hash=hash_, how=how, viewports=list(viewports), steps=steps or [], module=module,
                      old_hash=old_hash or hash_, steps_new=steps_new or []))

    q = ctx["query"]
    add("start", "Start (nowy ekran)", "#/start",
        "adres (hash); nowy ekran — w starym interfejsie nie ma Startu, jego odpowiednikiem jest Szukaj, więc stara strona otwiera `#/find`",
        old_hash="#/find")
    add("find", "Szukaj", "#/find")
    add("find-query", f"Szukaj: „{q}”", f"#/find?q={q}", "adres z zapytaniem (to samo, co wpisanie w polu szukania)")
    add("find-cats", "Szukaj: zakładka Kategorie", "#/find?tab=cats", "adres z zakładką (to samo, co kliknięcie zakładki)")
    add("find-boxes", "Szukaj: zakładka Pudełka", "#/find?tab=boxes", "adres z zakładką (to samo, co kliknięcie zakładki)")
    if ctx.get("cat"):
        add("find-cat", f"Szukaj: kategoria „{ctx['cat_name']}”", f"#/find?tab=cats&cat={ctx['cat']}",
            "adres z kategorią (to samo, co wybranie kategorii w drzewie; obsługa `cat-pick` tylko filtruje)")
    if ctx.get("part"):
        add("part", f"Karta części #{ctx['part']}", f"#/part/{ctx['part']}")
        add("history-part", f"Historia części #{ctx['part']}", f"#/history/part/{ctx['part']}")
    add("boxes", "Pudełka", "#/boxes")
    if ctx.get("box"):
        add("box", f"Pudełko {ctx['box_code']}", f"#/box/{ctx['box']}")
    add("sort", "Sortowanie: ekran wejściowy", "#/sort")
    add("add", "Dodaj (kolejka)", "#/add")
    add("add-manual", "Dodaj ręcznie", "#/add/manual")
    add("add-series", "Dodaj serię", "#/add/series")
    add("projects", "Projekty", "#/projects")
    if ctx.get("project"):
        add("project", f"Projekt #{ctx['project']}", f"#/project/{ctx['project']}")
        add("project-pick", f"Projekt #{ctx['project']}: zbieranie części", f"#/project/{ctx['project']}/pick")
        add("project-assembly", f"Projekt #{ctx['project']}: montaż", f"#/project/{ctx['project']}/assembly")
    add("shopping", "Lista zakupów", "#/shopping")
    add("recovery", "Odzysk", "#/recovery")
    add("assistant", "Asystent", "#/assistant")
    add("chat", "Czat (okno rozmowy)", "#/find",
        "kliknięcie przycisku czatu (`chat-toggle`: otwarcie okna tylko pobiera dane, nic nie zapisuje); w starym interfejsie nie ma okna czatu, "
        "więc stara strona otwiera najbliższy odpowiednik, ekran `#/assistant`",
        old_hash="#/assistant", steps_new=[("click", "#chat-fab"), ("wait", "#chat-panel:not([hidden])")])
    add("history", "Historia", "#/history")
    if ctx.get("unit"):
        add("unit", f"Sztuka {ctx['unit']}", f"#/unit/{ctx['unit']}")
    add("settings", "Ustawienia", "#/settings")
    for group, pl in (("suppliers", "Sklepy"), ("assistant", "Asystent"), ("modules", "Stanowisko"),
                      ("storage", "Magazyn"), ("data", "Dane i kopie"), ("look", "Wygląd")):
        add(f"settings-{group}", f"Ustawienia: {pl}", f"#/settings/{group}")
    add("welcome", "Ekran powitalny", "#/welcome")
    add("notfound", "Nieznany adres", "#/nie-ma-takiego-ekranu")
    for key in ctx["modules"]:
        add(f"module-{key}", f"Moduł stanowiska: {key} (ekran startowy)", f"#/module/{key}",
            "adres modułu; tylko ekran startowy, bez klikania", module=True)
    add("more-sheet", "Okno „Więcej” (telefon)", "#/find",
        "kliknięcie zakładki „Więcej” (`more-menu`: tylko otwiera okno)", ("phone",),
        steps=[("click", '#tabs [data-act="more-menu"]'), ("wait", "#sheet:not([hidden]) .pick")])
    return S


def get_json(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=30) as r:  # noqa: S310 - GET, http(s) base from the command line
        return json.loads(r.read().decode("utf-8"))


def resolve_context(base: str, query: str) -> dict:
    """Ids that exist today, picked deterministically; the same for old and new."""
    ctx: dict = {"query": query}
    snap = get_json(base, "/api/warsztat/snapshot")
    parts = sorted(snap["parts"], key=lambda p: p["id"])
    good = [p for p in parts if p.get("thumb") and p.get("locs")]
    ctx["part"] = (good or parts or [{"id": None}])[0]["id"]
    if not any(query.lower() in (p.get("name") or "").lower() or query.lower() in (p.get("s") or "").lower() for p in parts):
        print(f"WARN: no part matches the search text {query!r}", file=sys.stderr)
    cats = sorted((c for c in snap["categories"] if 10 <= (c.get("n") or 0) <= 120), key=lambda c: c["id"])
    if cats:
        ctx["cat"], ctx["cat_name"] = cats[0]["id"], cats[0]["name"]
    boxes = sorted((b for b in snap["boxes"] if (b.get("n") or 0) >= 3 and not b.get("recovery")), key=lambda b: b["id"])
    with_photo = [b for b in boxes if b.get("photo")]
    chosen = (with_photo or boxes or [None])[0]
    if chosen:
        ctx["box"], ctx["box_code"] = chosen["id"], chosen["code"]
    projects = get_json(base, "/api/hub/projects")["projects"]
    if projects:
        ctx["project"] = min(p["id"] for p in projects)
    try:
        units = get_json(base, "/api/hub/units")["units"]
        if units:
            ctx["unit"] = sorted(u["label"] for u in units)[0]
    except Exception:  # noqa: S110 - optional data
        pass
    keys = ["camera", "tester", "battery"]
    try:
        keys += [m["key"] for m in get_json(base, "/api/hub/modules")["modules"] if m["key"] not in keys]
    except Exception:  # noqa: S110 - optional data
        pass
    ctx["modules"] = keys
    return ctx


# --- browser ---------------------------------------------------------------

READY_JS = """() => {
  const v = document.getElementById('view'), r = document.getElementById('rail'), s = document.getElementById('status');
  return !!v && v.children.length > 0 && !v.querySelector('.skel') && !!r && r.children.length > 0 && !!s && s.children.length > 0;
}"""
IMAGES_JS = """() => [...document.images].every(i => i.complete)"""
SIGN_JS = """() => document.body.innerText.length + ':' + document.body.getElementsByTagName('*').length"""
SCROLL_JS = """() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)"""
VIEW_INFO_JS = """() => { const v = document.getElementById('view'); return v ? v.innerText.replace(/\\s+/g, ' ').slice(0, 160) : ''; }"""


def _settle(page, spec: dict) -> dict:
    notes = {"network_quiet": True, "ready": True}
    try:
        page.wait_for_function(READY_JS, timeout=25000)
    except Exception:
        notes["ready"] = False
    try:
        page.wait_for_load_state("networkidle", timeout=6000 if spec["module"] else 12000)
    except Exception:
        notes["network_quiet"] = False
    # Images below the fold are lazy: scroll down in steps so they load, wait
    # for them (and for their decoding), then back to the top (the screenshots
    # start there).
    try:
        height = min(page.evaluate(SCROLL_JS), MAX_FULL_HEIGHT)
        step = max(300, page.viewport_size["height"] - 100)
        for y in range(0, height, step):
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(80)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_function(IMAGES_JS, timeout=8000)
        page.evaluate("Promise.all([...document.images].map(i => i.decode().catch(() => 0)))")
    except Exception:
        notes["images_loaded"] = False
    page.evaluate("window.scrollTo(0, 0)")
    try:
        page.evaluate("document.fonts.ready")
    except Exception:  # noqa: S110 - best effort
        pass
    # Settled = the page signature did not change over two checks 400 ms apart.
    last = None
    for _ in range(8):
        sig = page.evaluate(SIGN_JS)
        if sig == last:
            break
        last = sig
        page.wait_for_timeout(400)
    return notes


def wait_ready(page, spec: dict) -> dict:
    """Wait until the screen is drawn from complete data, then settled.

    The app draws a screen as soon as the route is known and only some screens
    redraw when the status (bench modules, counts) arrives a moment later, so a
    first capture can show "no modules" where a second one shows them. After the
    first wait the route is therefore drawn once more (the same `hashchange` the
    browser fires on navigation; no request of its own) and waited for again."""
    notes = _settle(page, spec)
    if not spec["module"]:
        page.evaluate("window.dispatchEvent(new HashChangeEvent('hashchange'))")
        page.wait_for_timeout(200)
        notes.update({k: v for k, v in _settle(page, spec).items() if k != "network_quiet"})
    return notes


def tall_viewport_shot(page, vp_name: str, height: int) -> bytes:
    """Full page as an ordinary screenshot of a viewport as tall as the page.
    (Playwright's own full-page mode sometimes leaves a large image blank.)
    The app redraws on the resize, so settle again before the shot."""
    base = VIEWPORTS[vp_name]["viewport"]
    page.set_viewport_size({"width": base["width"], "height": height})
    page.wait_for_timeout(500)
    try:
        page.wait_for_function(IMAGES_JS, timeout=8000)
        page.evaluate("Promise.all([...document.images].map(i => i.decode().catch(() => 0)))")
    except Exception:  # noqa: S110 - best effort
        pass
    last = None
    for _ in range(6):
        sig = page.evaluate(SIGN_JS)
        if sig == last:
            break
        last = sig
        page.wait_for_timeout(400)
    png = page.screenshot(full_page=False)
    page.set_viewport_size(base)
    return png


def stable_full_page(page, tries: int = 4) -> bytes:
    """A full-page capture resizes the viewport, and the app may redraw on that
    (an image can then be painted a moment too late and come out blank). Capture
    until two consecutive captures are identical."""
    previous = None
    png = b""
    for _ in range(tries):
        png = page.screenshot(full_page=True)
        if previous is not None and png == previous:
            break
        previous = png
        page.wait_for_timeout(500)
    return png


def shoot(browser, base, side, prefix, spec, vp_name, out_dir: Path, stats: dict):
    """One frontend, one screen, one viewport: returns the record (PNG bytes in-memory)."""
    context = browser.new_context(
        service_workers="block", reduced_motion="reduce", locale="pl-PL", timezone_id="Europe/Warsaw",
        **VIEWPORTS[vp_name],
    )
    own_aborts: set = set()
    rec = {"side": side, "console_errors": [], "failed_requests": [], "error": None}

    def guard(route):
        method = route.request.method.upper()
        if method not in SAFE_METHODS:
            stats["aborted"].append({"screen": spec["id"], "viewport": vp_name, "side": side, "method": method, "url": route.request.url})
            own_aborts.add(route.request.url)
            route.abort()
        else:
            route.continue_()

    context.route("**/*", guard)
    context.add_init_script("try { localStorage.setItem('hub-lang','pl'); localStorage.setItem('hub-welcome-done','1'); } catch (e) {}")
    page = context.new_page()
    page.on("console", lambda m: rec["console_errors"].append(m.text[:300]) if m.type == "error" else None)
    page.on("pageerror", lambda e: rec["console_errors"].append(f"pageerror: {str(e)[:300]}"))

    def on_failed(request):
        if request.url not in own_aborts:
            rec["failed_requests"].append(f"{request.method} {request.url} ({(request.failure or '')})")

    def on_response(resp):
        if resp.status >= 400:
            rec["failed_requests"].append(f"{resp.request.method} {resp.url} -> {resp.status}")

    page.on("requestfailed", on_failed)
    page.on("response", on_response)
    try:
        page.goto(f"{base}{prefix}{spec['old_hash'] if side == 'old' else spec['hash']}", wait_until="load", timeout=30000)
        notes = wait_ready(page, spec)
        steps = spec["steps"] + (spec["steps_new"] if side == "new" else [])
        for kind, arg in steps:
            if kind == "click":
                page.click(arg, timeout=8000)
            elif kind == "wait":
                page.wait_for_selector(arg, timeout=8000)
            page.wait_for_timeout(300)
        if steps:
            wait_ready_after = wait_ready(page, {**spec, "module": True})
            notes.update({k: v for k, v in wait_ready_after.items() if k != "network_quiet"})
        rec.update(notes)
        rec["view_text"] = page.evaluate(VIEW_INFO_JS)
        view_png = page.screenshot(full_page=False)
        height = page.evaluate(SCROLL_JS)
        rec["page_height"] = height
        dsf = VIEWPORTS[vp_name]["device_scale_factor"]
        view_h = VIEWPORTS[vp_name]["viewport"]["height"]
        if height <= view_h:
            full_png = view_png
        elif height * dsf <= TALL_LIMIT:
            full_png = tall_viewport_shot(page, vp_name, height)
        elif height * dsf < MAX_FULL_HEIGHT * 2:
            full_png = stable_full_page(page)
        else:
            full_png = view_png
        rec["view_png"], rec["full_png"] = view_png, full_png
    except Exception as exc:  # noqa: BLE001 — recorded and reported, the run goes on
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    finally:
        context.close()
    return rec


# --- comparison -------------------------------------------------------------

def _level(x: Image.Image, y: Image.Image) -> Image.Image:
    """Per pixel: the largest channel difference."""
    r, g, bl = ImageChops.difference(x, y).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), bl)


def _fuzzy_level(x: Image.Image, y: Image.Image, radius: int) -> Image.Image:
    """Like _level, but each pixel of `x` may match any pixel of `y` within
    `radius` px (Chromium nudges anti-aliased text, e.g. a <select>'s label, by
    one pixel between two loads of the same page; that is not a change)."""
    w, h = x.size
    best = None
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            shifted = Image.new("RGB", (w, h), (255, 0, 255))
            shifted.paste(y, (dx, dy))
            level = _level(x, shifted)
            best = level if best is None else ImageChops.darker(best, level)
    return best


def _pad(a: Image.Image, b: Image.Image) -> tuple[Image.Image, Image.Image]:
    w, h = max(a.width, b.width), max(a.height, b.height)
    ca = Image.new("RGB", (w, h), (255, 0, 255))
    cb = Image.new("RGB", (w, h), (255, 0, 255))
    ca.paste(a, (0, 0))
    cb.paste(b, (0, 0))
    return ca, cb


def vertical_shift(a: Image.Image, b: Image.Image, limit: int = 400) -> int:
    """Rows of `b` that equal rows of `a` shifted by dy: returns the dominant dy
    (new = old + dy) or 0. A badge above the content pushes everything down."""
    rows_a = [hash(a.crop((0, y, a.width, y + 1)).tobytes()) for y in range(a.height)]
    rows_b = [hash(b.crop((0, y, b.width, y + 1)).tobytes()) for y in range(b.height)]
    blank = max(set(rows_a), key=rows_a.count)
    where: dict = {}
    for y, hsh in enumerate(rows_a):
        if hsh != blank:
            where.setdefault(hsh, []).append(y)
    votes: dict = {}
    for y, hsh in enumerate(rows_b):
        if hsh == blank:
            continue
        ys = where.get(hsh)
        if ys and len(ys) <= 3:
            for y0 in ys:
                if abs(y - y0) <= limit:
                    votes[y - y0] = votes.get(y - y0, 0) + 1
    if not votes:
        return 0
    dy, n = max(votes.items(), key=lambda kv: kv[1])
    return dy if dy and n >= max(20, 0.05 * len(rows_a)) else 0


def compare(a_png: bytes, b_png: bytes, dsf: int = 1, fixed_bottom: int = 0) -> dict:
    """Pixel comparison of two screenshots (sizes may differ: the missing area
    counts as changed). A pixel is "changed" when no pixel within `dsf` px in the
    other image is within TOLERANCE levels (see the notes at TOLERANCE).
    `fixed_bottom` = height in CSS px of a bar fixed to the bottom of the
    viewport (the phone tab bar): after the content is moved back by a shift,
    that bar is compared in place instead (it did not move with the content)."""
    a = Image.open(io.BytesIO(a_png)).convert("RGB")
    b = Image.open(io.BytesIO(b_png)).convert("RGB")
    ca, cb = _pad(a, b)
    w, h = ca.size
    exact = sum(_level(ca, cb).histogram()[1:])
    mask = _fuzzy_level(ca, cb, dsf).point(lambda v: 255 if v > TOLERANCE else 0)
    n = sum(mask.histogram()[1:])
    out = {
        "differing": n, "exact_differing": exact, "total": w * h,
        "percent": round(100.0 * n / (w * h), 4) if w * h else 0.0,
        "bbox": list(mask.getbbox()) if n else None, "regions": regions_of(mask, w, h) if n else [],
        "size_old": [a.width, a.height], "size_new": [b.width, b.height],
        "same_size": a.size == b.size, "identical": n == 0,
        "shift_px": 0, "aligned_percent": None, "aligned_regions": [], "diff_image": None,
    }
    if n:
        dy = vertical_shift(a, b)
        shown_mask = mask
        if dy:
            # Compare again with the new screenshot moved back by dy rows.
            top = max(0, dy)
            sa = a.crop((0, 0, a.width, a.height)).crop((0, max(0, -dy), a.width, a.height))
            sb = b.crop((0, top, b.width, b.height))
            sa2, sb2 = _pad(sa, sb)
            amask = _fuzzy_level(sa2, sb2, dsf).point(lambda v: 255 if v > TOLERANCE else 0)
            if dy > 0 and fixed_bottom:
                y0, y1 = a.height - fixed_bottom * dsf, a.height
                amask.paste(mask.crop((0, y0, amask.width, y1)), (0, y0))
            an = sum(amask.histogram()[1:])
            out.update(shift_px=dy, aligned_percent=round(100.0 * an / (sa2.width * sa2.height), 4),
                       aligned_regions=regions_of(amask, *sa2.size) if an else [])
            base, shown_mask = sb2, amask
        else:
            base = cb
        dim = base.point(lambda v: v // 3)
        out["diff_image"] = Image.composite(Image.new("RGB", base.size, (255, 40, 40)), dim, shown_mask)
    return out


def regions_of(mask: Image.Image, w: int, h: int, limit: int = 8) -> list[list[int]]:
    """Group changed pixels into a few boxes [x0, y0, x1, y1] (cells of BLOCK px, 8-connected)."""
    gw, gh = (w + BLOCK - 1) // BLOCK, (h + BLOCK - 1) // BLOCK
    small = mask.resize((gw, gh), Image.BOX).point(lambda v: 255 if v else 0)
    cells = small.load()
    seen = set()
    out = []
    for y in range(gh):
        for x in range(gw):
            if cells[x, y] and (x, y) not in seen:
                q = deque([(x, y)])
                seen.add((x, y))
                x0 = x1 = x
                y0 = y1 = y
                while q:
                    cx, cy = q.popleft()
                    x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            nx, ny = cx + dx, cy + dy
                            if 0 <= nx < gw and 0 <= ny < gh and cells[nx, ny] and (nx, ny) not in seen:
                                seen.add((nx, ny))
                                q.append((nx, ny))
                out.append([x0 * BLOCK, y0 * BLOCK, min(w, (x1 + 1) * BLOCK), min(h, (y1 + 1) * BLOCK)])
    out.sort(key=lambda r: (r[1], r[0]))
    return out[:limit]


def save_img(image: Image.Image, stem: Path) -> str:
    """Lossless WebP (small); PNG when WebP cannot hold it (limit 16383 px).
    Returns the file name written."""
    if max(image.size) <= 16383:
        path = stem.with_suffix(".webp")
        try:
            image.save(path, "WEBP", lossless=True, quality=90, method=4)
            return path.name
        except (ValueError, OSError):
            path.unlink(missing_ok=True)
    path = stem.with_suffix(".png")
    image.save(path, "PNG", optimize=True)
    return path.name


def png_to_img(png: bytes, stem: Path) -> str:
    return save_img(Image.open(io.BytesIO(png)).convert("RGB"), stem)


# --- page -------------------------------------------------------------------

PAGE_CSS = """
:root{--bg:#161512;--panel:#1f1d19;--line:#34312b;--tx:#ece8df;--mut:#a39d90;--ok:#6fbf8a;--bad:#e8a04c;--err:#e5655d;--acc:#7cb4e8}
*{box-sizing:border-box}html{background:var(--bg)}
body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--acc)}header.top{padding:20px 24px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:5}
h1{margin:0 0 6px;font-size:22px}.mut{color:var(--mut)}.sm{font-size:13px}
.totals{display:flex;flex-wrap:wrap;gap:8px 22px;margin:10px 0}.totals b{font-size:18px}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
button{font:inherit;color:var(--tx);background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:7px 12px;cursor:pointer}
button.on{background:#2d4a63;border-color:var(--acc)}
main{padding:16px 24px 60px;max-width:1700px;margin:0 auto}
.row{background:var(--panel);border:1px solid var(--line);border-radius:12px;margin:0 0 18px;padding:14px 16px}
.row.diff{border-color:var(--bad)}.row.err{border-color:var(--err)}
.rh{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;margin-bottom:10px}
.rh h2{font-size:17px;margin:0}.tag{font-size:12px;padding:2px 8px;border-radius:99px;border:1px solid var(--line);color:var(--mut)}
.same{color:var(--ok);border-color:var(--ok)}.dif{color:var(--bad);border-color:var(--bad)}.bad{color:var(--err);border-color:var(--err)}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.pair.phone{grid-template-columns:repeat(2,minmax(0,420px));justify-content:start}
.side h3{margin:0 0 6px;font-size:13px;color:var(--mut);font-weight:600}
.side img{width:100%;height:auto;display:block;border:1px solid var(--line);border-radius:6px;background:#000}
.links{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:10px;font-size:13px}
.diffbox{margin-top:10px}.diffbox[hidden]{display:none}
details{margin-top:8px;font-size:13px}pre{white-space:pre-wrap;word-break:break-all;margin:6px 0;color:var(--mut)}
.order{background:var(--panel);border:1px solid var(--acc);border-radius:12px;margin:0 0 22px;padding:14px 16px}
.order h2{margin:0 0 6px;font-size:18px}.order .oi{margin:0 0 10px}.order ol{margin:0;padding-left:26px}
.order li{padding:6px 0;border-top:1px solid var(--line)}.order li:first-child{border-top:0}
.order .ot{font-weight:600}.order .on{color:var(--mut);font-size:14px}
@media(max-width:760px){header.top{position:static;padding:14px}main{padding:12px 12px 50px}.pair,.pair.phone{grid-template-columns:1fr}.row{padding:10px}}
"""

PAGE_JS = """
const rows=[...document.querySelectorAll('.row')];let f1='all',f2='all';
function apply(){let n=0;for(const r of rows){const ok=(f1==='all'||(f1==='diff'&&r.dataset.status!=='same'))&&(f2==='all'||r.dataset.vp===f2);r.hidden=!ok;if(ok)n++}
document.getElementById('shown').textContent=n;
for(const b of document.querySelectorAll('[data-f]'))b.classList.toggle('on',b.dataset.f===(b.dataset.g==='1'?f1:f2))}
for(const b of document.querySelectorAll('[data-f]'))b.addEventListener('click',()=>{if(b.dataset.g==='1')f1=b.dataset.f;else f2=b.dataset.f;apply()});
for(const b of document.querySelectorAll('[data-toggle]'))b.addEventListener('click',()=>{const box=document.getElementById(b.dataset.toggle);box.hidden=!box.hidden;b.textContent=box.hidden?'pokaż różnice':'ukryj różnice'});
for(const a of document.querySelectorAll('a[data-go]'))a.addEventListener('click',()=>{f1='all';f2='all';apply()});
apply();
"""


# --- viewing order ("Kolejność przeglądania") ---------------------------------
# Static Polish text for the owner, keyed by screen id (see screen_list). Ids that
# carry live data keep a stable prefix: an id with no entry of its own takes the
# entry of its longest prefix ("module-camera" -> "module"). Based on
# docs/PLAN-WDROZENIA-2026-11.md and docs/zgodnosc-hub2-celowe.json; proposal
# numbers are in brackets. NONE = nothing was changed on purpose on that screen.
NONE = "Bez celowych zmian — powinno wyglądać tak samo."
ORDER_NOTES = {
    "add": "Jeden przycisk „Zatwierdź, włóż i drukuj”, nowe okno wyboru miejsca; telefon ma duży „Zrób zdjęcie”, komputer nie ma kafla „Zdjęcie z telefonu” (P1.2, P4.5, P6.8, P8D.5).",
    "part": "Główny „Wziąłem 1” i nowy „Odłożyłem 1”, rzadkie czynności w menu „⋯”, jeden „Asystent” zamiast trzech przycisków; telefon ma pasek z miejscem u góry (P1.3, P1.4, P3.11, P3.13).",
    "box": "Główny przycisk „Włóż część…”, reszta czynności (zdjęcie, etykieta, układ, przeniesienie) w menu „⋯”, zmiana nazwy ikoną przy kodzie (P3.10, P3.11).",
    "chat": "Nowość: okienko czatu z asystentem, który zna otwarty ekran; stary interfejs nie ma czatu, więc po lewej jest ekran Asystent (P2.1, P2.2).",
    "find": "Zniknęły przyciski „Otwórz” i „Drzewo” (kartę otwiera nazwa lub miniatura); na telefonie listy robocze to rząd znaczków (P3.10, P1.5).",
    "find-query": "Pierwszy wynik „Masz to” ma przyciski „Wziąłem 1” i „Odłożyłem 1”, a nie ma „Otwórz” i „Drzewo” (P1.3, P3.10).",
    "find-cats": NONE,
    "find-cat": NONE,
    "find-boxes": NONE,
    "boxes": "Ekran zrobiony od nowa: bez powtórzonego drzewa i liczników, kafle z miniaturą zdjęcia lub układu przegródek, jeden przełącznik zwijania (P6.3, P3.12).",
    "sort": "Jeden główny przycisk zależny od stanu, jedno pole „zaznacz widoczne”, pudełka planu jako przełączniki; „Nie tu” wymaga drugiego stuknięcia (P3.10, P3.12).",
    "recovery": "Dużo mniej przycisków na ekranie; „Zleć analizę” zastąpiło kopiowanie polecenia, a w wierszu jest ikona „włóż do pudełka” (P3.10, P8.5).",
    "add-manual": "Ten sam zestaw pól i ta sama kontrolka ilości co na karcie; gdy jest nazwa, dział i pudełko, „Dodaj do magazynu” dodaje od razu (P5.1, P5.2, P5.3).",
    "add-series": "Skróty ilości jako znaczki i jeden przycisk główny (P3.10).",
    "projects": NONE,
    "project": "Główny przycisk „Zbieram części”, „Edytuj” przy tytule, rzadkie czynności w menu „⋯”; część do pozycji wybiera się we wspólnej wyszukiwarce (P3.10, P3.11, P4.3).",
    "project-pick": "Te same czynności; doszedł przycisk „Wróć” obok ścieżki u góry, a przyciski mają nowy, lżejszy wygląd (P3.5, P6).",
    "project-assembly": "„Zrobione, dalej” zostaje duże, wgrywanie plików przeniesione do menu (P3.10).",
    "shopping": "Jedna lista zakupów ze wszystkich projektów: zaznaczasz projekty, ta sama część jest zsumowana, magazyn odjęty raz; zamówienia składasz sam (P8.9b).",
    "history": "W każdym wierszu cicha ikona „Cofnij” zamiast przycisku z obwódką (P3.14).",
    "history-part": "Cicha ikona „Cofnij” w wierszach, przycisk „Wróć do karty”, „Wszystkie części” jako znaczek z „×” (P3.14, P3.5, P3.12).",
    "settings": "Strony z kilkoma formularzami nie mają przycisku głównego, każde „Zapisz” jest ciche przy swoim polu (P3.10).",
    "settings-suppliers": "Włączniki dostawców to przełączniki zamiast przycisków (P3.10).",
    "settings-assistant": "Doszły dzienny limit kosztu czatu i klucze dla zewnętrznych agentów (np. Perplexity): tylko odczyt albo odczyt i propozycje (P2.6, P8B.1).",
    "settings-modules": NONE,
    "settings-storage": NONE,
    "settings-data": NONE,
    "settings-look": "Motyw domyślnie idzie za systemem, a pod przełącznikiem jest zdanie mówiące, który obowiązuje (P6.5).",
    "start": "Nowy ekran, w starym go nie ma (po lewej jest Szukaj): części, to, co czeka na Ciebie, i „Materiał na bloga” (P6.6, P8.9a).",
    "assistant": "Jeden główny przycisk „Oceń nieocenione”; rozmowa z asystentem o części jest teraz w czacie (P3.10, P3.13).",
    "unit": "„Edytuj”, „Etykieta” i menu „⋯” (Historia zmian, Usuń sztukę); usunięcie działa od razu z dymkiem „Cofnij” (P3.1, P3.6, P3.11).",
    "more-sheet": "W „Więcej” nie ma już wpisu „Do dodania”; wejście jest jedno, przycisk „Dodaj” na dolnym pasku z licznikiem (P1.6).",
    "welcome": "Zniknął drugi przycisk „Dalej” (dawne „Pomiń”), „Wstecz” ma wspólny wygląd (P3.12, P3.5).",
    "notfound": "Link nazywa się „Szukaj części” zamiast „Wróć do szukania części” (P3.14).",
    "module": "Ekrany stołu: zmieniona tylko ważność i napisy przycisków, sterowanie przy obrazie i pomiarze zostało w tym samym miejscu (P3.10).",
}
NOTE_FALLBACK = "Ten ekran nie ma opisu w tym spisie — porównaj go ogólnie ze stroną po lewej."
# First the most used, then the rest; ids missing from a run are skipped, ids not listed go last.
ORDER_IDS = [
    "add", "part", "box", "chat", "find", "find-query", "find-cats", "find-cat", "find-boxes",
    "boxes", "sort", "recovery", "add-manual", "add-series",
    "projects", "project", "project-pick", "project-assembly", "shopping",
    "history", "history-part",
    "settings", "settings-suppliers", "settings-assistant", "settings-modules", "settings-storage", "settings-data", "settings-look",
    "start", "assistant", "unit", "more-sheet", "welcome", "notfound", "module",
]
ORDER_INTRO = ("Zacznij od góry i idź po kolei. Patrz na jedno: czy nowy ekran (prawa strona) pokazuje te same informacje co stary i niczego nie brakuje. "
               "Czerwone piksele w „różnicach” są normalne tam, gdzie coś zmieniono celowo; wszędzie jest też zamierzony nowy wygląd "
               "(lżejsze przyciski, ikonka czatu, plakietka „nowy”, motyw jak w systemie).")


def note_key(sid: str) -> str | None:
    """Entry of the id itself, else of its longest prefix ("module-camera" -> "module")."""
    if sid in ORDER_NOTES:
        return sid
    best = None
    for key in ORDER_NOTES:
        if sid.startswith(key + "-") and (best is None or len(key) > len(best)):
            best = key
    return best


def order_entries(pairs: list[dict]) -> list[dict]:
    """The screens in viewing order: [{id, title, note, vps: {viewport: row id}}]."""
    screens: dict[str, dict] = {}
    for item in pairs:
        sc = screens.setdefault(item["id"], {"id": item["id"], "title": item["title"], "vps": {}})
        sc["vps"][item["viewport"]] = f"{item['id']}-{item['viewport']}"

    def rank(sid: str) -> int:
        key = note_key(sid)
        want = key if key in ORDER_IDS else None
        if sid in ORDER_IDS:
            return ORDER_IDS.index(sid)
        return ORDER_IDS.index(want) if want else len(ORDER_IDS)

    ordered = sorted(screens.values(), key=lambda sc: (rank(sc["id"]), list(screens).index(sc["id"])))
    for sc in ordered:
        key = note_key(sc["id"])
        sc["note"] = ORDER_NOTES[key] if key else NOTE_FALLBACK
    return ordered


def build_order(pairs: list[dict]) -> str:
    """The "Kolejność przeglądania" section: numbered, one line per screen."""
    e = html.escape
    items = []
    for sc in order_entries(pairs):
        if "desktop" in sc["vps"]:
            head = f'<a data-go href="#{e(sc["vps"]["desktop"])}">{e(sc["title"])}</a>'
            if "phone" in sc["vps"]:
                head += f' <span class="mut sm">(<a data-go href="#{e(sc["vps"]["phone"])}">telefon</a>)</span>'
        else:
            head = f'<a data-go href="#{e(sc["vps"]["phone"])}">{e(sc["title"])}</a> <span class="mut sm">(tylko telefon)</span>'
        items.append(f'<li><div class="ot">{head}</div><div class="on">{e(sc["note"])}</div></li>')
    return (f'<section class="order" id="kolejnosc"><h2>Kolejność przeglądania</h2><p class="oi">{e(ORDER_INTRO)}</p>'
            f'<ol>{"".join(items)}</ol></section>')


def fmt_regions(regions: list[list[int]], dsf: int) -> str:
    return "; ".join(f"x {r[0] // dsf}–{r[2] // dsf}, y {r[1] // dsf}–{r[3] // dsf}" for r in regions) or "—"


def build_index(data: dict) -> str:
    e = html.escape
    t = data["totals"]
    rows = []
    for item in data["pairs"]:
        vp = item["viewport"]
        dsf = VIEWPORTS[vp]["device_scale_factor"]
        rid = f"{item['id']}-{vp}"
        if item.get("error"):
            rows.append(f'<section class="row err" data-status="error" data-vp="{vp}" id="{rid}"><div class="rh"><h2>{e(item["title"])}</h2>'
                        f'<span class="tag">{e(VIEWPORT_PL[vp])}</span><span class="tag bad">nie udało się zrobić zrzutu</span></div>'
                        f'<pre>{e(item["error"])}</pre></section>')
            continue
        cmp_ = item["compare"]
        status = "same" if cmp_["identical"] else "diff"
        label = "identyczne" if cmp_["identical"] else "różnica"
        pct = f'{cmp_["view"]["percent"]:.3f}% okno, {cmp_["full"]["percent"]:.3f}% cała strona'
        shift = cmp_["full"]["shift_px"] or cmp_["view"]["shift_px"]
        if shift:
            fa = cmp_["full"]["aligned_percent"]
            va = cmp_["view"]["aligned_percent"]
            pct += f' · po przesunięciu zawartości o {abs(shift) // dsf} px: {va if va is not None else 0:.3f}% okno, {fa if fa is not None else 0:.3f}% cała strona'
        errs = {s: len(item[s]["console_errors"]) for s in ("old", "new")}
        fails = {s: len(item[s]["failed_requests"]) for s in ("old", "new")}
        old_live, new_live = f'{data["base"]}/hub/{item.get("old_hash") or item["hash"]}', f'{data["base"]}/hub2/{item["hash"]}'
        def img(side, kind, item=item):
            return 'img/' + item["img"][f"{side}_{kind}"]

        diff_block = ""
        if "diff_view" in item["img"]:
            diff_block = (f'<div class="diffbox" id="d-{rid}" hidden><div class="side"><h3>różnice (czerwone = zmienione piksele) · okno</h3>'
                          f'<img loading="lazy" src="img/{item["img"]["diff_view"]}" alt="różnice"></div></div>')
        reg = ""
        if not cmp_["identical"]:
            vr = cmp_["view"]["aligned_regions"] if cmp_["view"]["shift_px"] else cmp_["view"]["regions"]
            fr = cmp_["full"]["aligned_regions"] if cmp_["full"]["shift_px"] else cmp_["full"]["regions"]
            reg = (f'<div class="sm mut">Obszary różnic (px CSS{", po przesunięciu zawartości" if shift else ""}): okno: {e(fmt_regions(vr, dsf))}'
                   f' · cała strona: {e(fmt_regions(fr, dsf))}</div>')
        size_note = ""
        if not cmp_["full"]["same_size"]:
            size_note = (f'<span class="tag dif">inna wysokość strony: stary {cmp_["full"]["size_old"][1] // dsf} px, '
                         f'nowy {cmp_["full"]["size_new"][1] // dsf} px</span>')
        toggle = f'<button data-toggle="d-{rid}">pokaż różnice</button>' if "diff_view" in item["img"] else ""
        rows.append(f"""<section class="row {status if status == 'diff' else ''}" data-status="{status}" data-vp="{vp}" id="{rid}">
<div class="rh"><h2>{e(item['title'])}</h2><span class="tag">{e(VIEWPORT_PL[vp])}</span>
<span class="tag {'same' if status == 'same' else 'dif'}">{label}</span><span class="tag">{e(pct)}</span>{size_note}
<span class="tag {'bad' if errs['old'] or errs['new'] else ''}">błędy konsoli: stary {errs['old']}, nowy {errs['new']}</span>
<span class="tag {'bad' if fails['old'] or fails['new'] else ''}">nieudane żądania: stary {fails['old']}, nowy {fails['new']}</span></div>
<div class="sm mut">jak dojść: {e(item['how'])} · <code>{e(item['hash'])}</code>{f" · stary: <code>{e(item['old_hash'])}</code>" if item.get('old_hash') not in (None, item['hash']) else ''}</div>
<div class="pair {vp}" style="margin-top:10px">
<div class="side"><h3>stary /hub/</h3><a href="{img('old', 'view')}"><img loading="lazy" src="{img('old', 'view')}" alt="stary: {e(item['title'])}"></a></div>
<div class="side"><h3>nowy /hub2/</h3><a href="{img('new', 'view')}"><img loading="lazy" src="{img('new', 'view')}" alt="nowy: {e(item['title'])}"></a></div></div>
{diff_block}{reg}
<div class="links">{toggle}
<a href="{img('old', 'full')}" target="_blank">cała strona: stary</a><a href="{img('new', 'full')}" target="_blank">cała strona: nowy</a>
{'<a href="img/' + item["img"]["diff_full"] + '" target="_blank">cała strona: różnice</a>' if 'diff_full' in item['img'] else ''}
<a href="{e(old_live)}" target="_blank" rel="noopener">otwórz teraz w starym</a><a href="{e(new_live)}" target="_blank" rel="noopener">otwórz teraz w nowym</a></div>
{detail_block(item)}</section>""")
    return f"""<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pary zrzutów: stary i nowy interfejs</title><style>{PAGE_CSS}</style></head><body>
<header class="top"><h1>Pary zrzutów: stary i nowy interfejs</h1>
<div class="sm mut">Wygenerowano {e(data['generated_pl'])} · stary: <a href="{e(data['base'])}/hub/">{e(data['base'])}/hub/</a> · nowy: <a href="{e(data['base'])}/hub2/">{e(data['base'])}/hub2/</a></div>
<div class="totals"><span><b>{t['pairs']}</b> par</span><span><b>{t['identical']}</b> identycznych</span><span><b>{t['different']}</b> z różnicą</span>
<span><b>{t['failed']}</b> nieudanych</span><span><b>{t['console_errors']}</b> błędów konsoli</span><span>zablokowane zapisy: <b>{t['aborted_writes']}</b></span></div>
<div class="filters"><button data-f="all" data-g="1">wszystkie</button><button data-f="diff" data-g="1">tylko różnice</button>
<span class="mut">·</span><button data-f="all" data-g="2">oba widoki</button><button data-f="desktop" data-g="2">komputer</button><button data-f="phone" data-g="2">telefon</button>
<span class="sm mut" style="align-self:center">widocznych: <span id="shown">0</span></span></div></header>
<main>{build_order(data["pairs"])}{''.join(rows)}</main><script>{PAGE_JS}</script></body></html>"""


def detail_block(item: dict) -> str:
    e = html.escape
    parts = []
    for side, pl in (("old", "stary"), ("new", "nowy")):
        r = item[side]
        if r["console_errors"] or r["failed_requests"]:
            parts.append(f"<b>{pl}</b>\n" + "\n".join(e(x) for x in r["console_errors"] + r["failed_requests"]))
    if not parts:
        return ""
    return "<details><summary>błędy i nieudane żądania</summary><pre>" + "\n\n".join(parts) + "</pre></details>"


def finish_pair(item: dict, recs: dict, rid: str, vp: str, img_dir: Path) -> None:
    """Save the images of a captured pair, compare them, print one line."""
    cmp_ = {}
    files = {}
    for kind in ("view", "full"):
        for side in ("old", "new"):
            files[f"{side}_{kind}"] = png_to_img(recs[side][f"{kind}_png"], img_dir / f"{rid}__{side}__{kind}")
        c = compare(recs["old"][f"{kind}_png"], recs["new"][f"{kind}_png"], VIEWPORTS[vp]["device_scale_factor"], FIXED_BOTTOM.get(vp, 0) if kind == "view" else 0)
        diff = c.pop("diff_image")
        if diff is not None:
            files[f"diff_{kind}"] = save_img(diff, img_dir / f"{rid}__diff__{kind}")
        cmp_[kind] = c
    item["img"] = files
    cmp_["identical"] = cmp_["view"]["identical"] and cmp_["full"]["identical"]
    item["compare"] = cmp_
    print(f"{'same' if cmp_['identical'] else 'DIFF'} {rid}: view {cmp_['view']['percent']}% full {cmp_['full']['percent']}% "
          f"errs old/new {len(recs['old']['console_errors'])}/{len(recs['new']['console_errors'])}")


# --- main -------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", required=True, help="e.g. http://192.0.2.63:8091")
    ap.add_argument("--out", required=True, help="output directory (created; old files in it are removed)")
    ap.add_argument("--only", nargs="*", default=[], help="screen ids to capture (default: all)")
    ap.add_argument("--query", default="100n", help="search text for the 'find with a query' screen")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    out = Path(args.out)
    img_dir = out / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    for old in list(img_dir.glob("*.webp")) + list(img_dir.glob("*.png")) + [out / "index.html", out / "data.json"]:
        old.unlink(missing_ok=True)

    ctx = resolve_context(base, args.query)
    screens = screen_list(ctx)
    if args.only:
        unknown = set(args.only) - {s["id"] for s in screens}
        if unknown:
            print(f"unknown screen ids: {sorted(unknown)}; known: {[s['id'] for s in screens]}", file=sys.stderr)
            return 2
        screens = [s for s in screens if s["id"] in args.only]
    print(f"{len(screens)} screens, context: { {k: v for k, v in ctx.items() if k != 'modules'} } modules={ctx['modules']}")

    stats: dict = {"aborted": []}
    pairs = []
    started = time.time()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=CHROMIUM_ARGS)
        for spec in screens:
            for vp in spec["viewports"]:
                rid = f"{spec['id']}-{vp}"
                recs = {}
                for side, prefix in FRONTENDS:  # old then new, back to back
                    recs[side] = shoot(browser, base, side, prefix, spec, vp, out, stats)
                item = {"id": spec["id"], "title": spec["title"], "hash": spec["hash"], "old_hash": spec["old_hash"], "how": spec["how"], "viewport": vp}
                bad = [s for s in ("old", "new") if recs[s]["error"]]
                for side in ("old", "new"):
                    item[side] = {k: v for k, v in recs[side].items() if k not in ("view_png", "full_png")}
                if bad:
                    item["error"] = "; ".join(f"{s}: {recs[s]['error']}" for s in bad)
                    print(f"FAIL {rid}: {item['error']}")
                else:
                    try:
                        finish_pair(item, recs, rid, vp, img_dir)
                    except Exception as exc:  # noqa: BLE001 - reported, the run goes on
                        item["error"] = f"comparison failed: {type(exc).__name__}: {exc}"
                        print(f"FAIL {rid}: {item['error']}")
                pairs.append(item)
        browser.close()

    ok = [p for p in pairs if not p.get("error")]
    totals = {
        "pairs": len(pairs), "identical": sum(1 for p in ok if p["compare"]["identical"]),
        "different": sum(1 for p in ok if not p["compare"]["identical"]), "failed": len(pairs) - len(ok),
        "console_errors": sum(len(p[s]["console_errors"]) for p in ok for s in ("old", "new")),
        "failed_requests": sum(len(p[s]["failed_requests"]) for p in ok for s in ("old", "new")),
        "aborted_writes": len(stats["aborted"]),
    }
    now = dt.datetime.now()
    data = {
        "generated": now.isoformat(timespec="seconds"), "generated_pl": now.strftime("%d.%m.%Y, %H:%M"),
        "base": base, "context": {k: v for k, v in ctx.items()}, "totals": totals, "aborted_writes": stats["aborted"],
        "seconds": round(time.time() - started), "pairs": pairs,
    }
    (out / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "index.html").write_text(build_index(data), encoding="utf-8")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"\nDone in {data['seconds']} s: {totals['pairs']} pairs, {totals['identical']} identical, {totals['different']} different, "
          f"{totals['failed']} failed, {totals['console_errors']} console errors, {totals['aborted_writes']} aborted non-GET requests, "
          f"{size / 1e6:.1f} MB in {out}")
    return 1 if totals["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
