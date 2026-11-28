#!/usr/bin/env python3
"""Measure the three animated transitions of hub2 (stage 7) on an emulated mid-range phone.

How to run (from hobbylab-hub/):

    .venv/bin/python scripts/measure_motion_hub2.py [--runs 8] [--json out.json]

Safe by construction: it starts the throw-away fake server of tests/test_hub2_stage3.py
(temp directory, random local port, fake data) and drives headless Chromium against it.
It never talks to a live hub.

Profile: 390x844, touch, is_mobile, CPU throttled 4x (CDP Emulation.setCPUThrottlingRate).
Transitions (each with motion ON and, as baseline, motion OFF = window.__hubNoMotion):
  list_card  Find list (48 rows with photos) -> tap row -> pop-up -> "Open card"  (shareNext)
  approve    Add screen (~14 proposals): approve the first card                   (animateNext move)
  move       Sort mode (~45 loose rows): put the first row into a box             (animateNext move)

Three kinds of runs per transition and condition, kept apart so that one measurement does not
disturb another:
  A  timing:   long tasks, rAF frames, input -> first frame showing the new DOM
  B  profile:  CDP Profiler; time attributed to hub2/fx.js (self + natives it calls such as
               getBoundingClientRect / animate, but not the hub code the update callback calls)
  C  tap:      a second real tap ~60 ms after the first; did it register?

What it cannot tell: real device GPU/compositor behaviour (headless software rendering),
real touch latency, thermal throttling; CPU throttling is a uniform slow-down, not a real SoC.
rAF gaps show main-thread jank only (transform/opacity animations run on the compositor).
"""

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

from bom_agent.intake.proposals import ProposalStore  # noqa: E402,F401
from bom_agent.store.base import Accuracy  # noqa: E402
from bom_agent.store.sqlite import SqliteStore  # noqa: E402
from tests.test_hub2_stage3 import _multipart, server as server_fixture  # noqa: E402
from tests.test_hub2_stage4_cards import _item  # noqa: E402

DESK = {"viewport": {"width": 1440, "height": 900}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}
THROTTLE = 4
WINDOW_MS = 600  # observation window after the input event
LIST_ROWS = 48
LOOSE_ROWS = 46
PROPOSALS = 14

# --- injected into every document of the context (before the app) -------------------------------
INSTRUMENT = """
(() => {
  const m = window.__m = {lt: [], t0: null, frames: [], first: null, cond: null, armed: false, clicks: []};
  try {
    new PerformanceObserver((l) => { for (const e of l.getEntries()) m.lt.push([e.startTime, e.duration]); })
      .observe({type: 'longtask', buffered: true});
  } catch (e) {}
  window.__arm = (src) => {
    m.t0 = null; m.frames = []; m.first = null; m.armed = true; m.lt = []; m.clicks = [];
    m.cond = new Function('return (' + src + ')');
  };
  addEventListener('click', (e) => {
    if (!m.armed) return;
    m.clicks.push(e.timeStamp);
    if (m.t0 !== null) return;
    m.t0 = e.timeStamp;
    const loop = (ts) => {
      m.frames.push(ts);
      if (m.first === null) { try { if (m.cond()) m.first = ts; } catch (err) {} }
      if (ts - m.t0 < %d + 100) requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }, true);
})();
""" % WINDOW_MS


def run_async(coro):
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def call(base, method, path, body=None, raw=None, headers=None):
    request = urllib.request.Request(  # noqa: S310
        base + path,
        data=raw if raw is not None else (None if body is None else json.dumps(body).encode()),
        method=method,
        headers=headers or {"content-type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)


# --- seeding -----------------------------------------------------------------------------------


def big_jpeg():
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.effect_noise((1200, 900), 60).convert("RGB").save(out, "JPEG")
    return out.getvalue()


class Seed:
    def __init__(self, srv):
        self.srv = srv
        self.base = srv["base"]
        self.n_loose = 0
        self.n_prop = 0
        self.bare = call(self.base, "POST", "/api/warsztat/boxes", {"parent": None, "name": "Pomiar skrzynka"})["created"]

    def list_parts(self, count=LIST_ROWS):
        photo = big_jpeg()

        async def go():
            store = SqliteStore(self.srv["hub_db"])
            cat = (await store.list_categories())[0].id
            box = await store.create_location("Pomiar karton", None)
            slot = await store.create_location("Pomiar kuweta", box.id)
            ids = []
            for i in range(count):
                part = await store.create_part(f"Pomiar czesc {i:02d}", cat)
                await store.add_stock(part.id, amount=5, accuracy=Accuracy.EXACT, location_id=slot.id)
                ids.append(part.id)
            return ids

        ids = run_async(go())
        for pid in ids:
            body, kind = _multipart({}, "p.jpg", photo)
            call(self.base, "POST", f"/api/warsztat/parts/{pid}/photos", raw=body, headers={"content-type": kind})
        return ids

    def top_up_loose(self, want=LOOSE_ROWS):
        snap = call(self.base, "GET", "/api/warsztat/snapshot")
        have = sum(1 for p in snap["parts"] if not p["locs"] and p["name"].startswith("Luzem pomiar"))
        need = want - have
        if need <= 0:
            return have

        async def go():
            store = SqliteStore(self.srv["hub_db"])
            cat = (await store.list_categories())[0].id
            for _ in range(need):
                self.n_loose += 1
                part = await store.create_part(f"Luzem pomiar {self.n_loose:03d}", cat)
                await store.add_stock(part.id, amount=3, accuracy=Accuracy.EXACT, location_id=None)

        run_async(go())
        return want

    def top_up_proposals(self, want=PROPOSALS):
        pending = len(call(self.base, "GET", "/api/proposals?status=pending&limit=500")["proposals"])
        for _ in range(max(0, want - pending)):
            self.n_prop += 1
            _item(self.srv, f"Pomiar propozycja {self.n_prop:03d}", "")
        return max(want, pending)


# --- page helpers ------------------------------------------------------------------------------


def make_page(browser, srv, motion, desk=False):
    context = browser.new_context(color_scheme="dark", **(DESK if desk else PHONE))
    context.add_init_script("try { localStorage.setItem('hub-theme', 'dark'); localStorage.setItem('hub-lang', 'pl'); } catch (e) {}")
    if not motion:
        context.add_init_script("window.__hubNoMotion = true;")
    context.add_init_script(INSTRUMENT)
    page = context.new_page()
    page.base = srv["base"] + "/hub2/"
    page.posts = []
    page.on("request", lambda r: page.posts.append((time.time(), r.method, r.url)) if r.method != "GET" else None)
    page.cdp = context.new_cdp_session(page)
    page.desk = desk
    if not desk:  # the desktop profile is the unthrottled reference
        page.cdp.send("Emulation.setCPUThrottlingRate", {"rate": THROTTLE})
    page.on("dialog", lambda d: d.dismiss())
    return context, page


def goto(page, hash_):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")
    page.evaluate("() => { if (hub.state.sheet) { hub.state.sheet = null; hub.render(); } }")
    page.wait_for_timeout(500)


def center(page, sel, nth=0):
    box = page.evaluate(
        """([sel, nth]) => { const e = document.querySelectorAll(sel)[nth]; if (!e) return null;
          const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.top, r.bottom]; }""",
        [sel, nth],
    )
    return box


def ptap(page, x, y):
    """A real touch tap on the phone profile, a mouse click on the desktop one."""
    if page.desk:
        page.mouse.click(x, y)
    else:
        page.touchscreen.tap(x, y)


def tap(page, sel, nth=0):
    c = center(page, sel, nth)
    assert c, f"nothing to tap: {sel}"
    ptap(page, c[0], c[1])


# --- the three scenarios ------------------------------------------------------------------------
# prep(page, seed): put the page in the state just before the input (no instrumentation armed yet)
# cond: JS expression, true when the NEW DOM is on screen
# fire(page): the input (the last tap), returns once the tap is dispatched
# second(page): the second tap ~60 ms later; returns a function verifying it registered


def prep_list_card(page, seed):
    goto(page, "#/find?q=Pomiar%20czesc")
    page.wait_for_selector("#view .prow[data-v]")
    page.wait_for_function("document.querySelector('#view .prow .th:not(.none)')")
    # a user scrolls the list until the row is on screen (the first rows start below the fold)
    page.evaluate("() => document.querySelector('#view .prow[data-v]').scrollIntoView({block: 'center'})")
    page.wait_for_timeout(300)
    tap(page, "#view .prow[data-v] .nm", 0)  # touch: the whole row opens the pop-up
    page.wait_for_selector("#sheet .peek-open")
    page.wait_for_timeout(600)  # the pop-up photo and data settle
    return {"rows": page.locator("#view .prow[data-v]").count()}


COND_CARD = "location.hash.startsWith('#/part/') && !!document.querySelector('#view .pbig')"


def fire_list_card(page):
    tap(page, "#sheet .peek-open")


def second_list_card(page):
    tap(page, "#tabs .tab[href='#/boxes']")

    def verify():
        page.wait_for_timeout(900)
        return page.evaluate("() => location.hash.startsWith('#/boxes')")

    return verify


def prep_approve(page, seed):
    seed.top_up_proposals()
    goto(page, "#/add")
    page.wait_for_selector("#view article.prop[data-v]")
    page.evaluate("async () => { (await import('/hub2/add.js')).ticker.auto = false; }")
    page.wait_for_timeout(300)
    # put the first card at the top of the screen so the next card's approve is as visible as it can be
    page.evaluate("() => document.querySelector('#view article.prop[data-v]').scrollIntoView({block: 'start'})")
    page.wait_for_timeout(200)
    ids = page.evaluate("() => [...document.querySelectorAll('#view article.prop[data-v]')].map((e) => e.dataset.v)")
    page.first_id, page.second_id = ids[0], ids[1]
    return {"cards": len(ids)}


def cond_approve(page):
    return f"!document.querySelector(\"#view article.prop[data-v='{page.first_id}']\")"


def fire_approve(page):
    tap(page, f"#view article.prop[data-v='{page.first_id}'] .propacts .btn.pri")


def second_approve(page):
    # the next card's own approve button is below the fold on a 390x844 phone (cards are tall),
    # so the second tap goes to another actionable element: the "Boxes" tab of the bottom bar
    return second_list_card(page)


def prep_move(page, seed):
    seed.top_up_loose()
    goto(page, "#/sort")
    page.evaluate("(id) => { hub.state.q = ''; hub.state.sortBox = id; hub.render(); }", seed.bare)
    page.wait_for_selector("#view .sortrow[data-fx]")
    page.wait_for_timeout(400)
    # (a ghost copy of a leaving row keeps the class but loses data-fx: count real rows only)
    rows = page.evaluate("() => [...document.querySelectorAll('#view .sortrow[data-fx]')].map((e) => e.dataset.fx)")
    page.sort_ids = rows
    return {"rows": len(rows)}


def cond_move(page):
    return "!document.querySelector('#view .sortrow[data-fx=\"%s\"]')" % page.sort_ids[0]


def fire_move(page):
    tap(page, "#view .sortrow [data-act=sort-put]", 0)


def second_move(page):
    n_before = page.evaluate("() => document.querySelectorAll('#view .sortrow[data-fx]').length")
    sel = "#view .sortrow [data-act=sort-put]"
    c = center(page, sel, 0)
    if c:
        ptap(page, c[0], c[1])
    puts_before = sum(1 for _t, _m, u in page.posts if u.endswith("/api/hub/sort/put"))

    def verify():
        page.wait_for_timeout(1500)
        puts = sum(1 for _t, _m, u in page.posts if u.endswith("/api/hub/sort/put"))
        return puts >= 2 and page.evaluate("() => document.querySelectorAll('#view .sortrow[data-fx]').length") <= n_before - 1

    return verify


# --- the "route" case: plain route changes (no shared element) and the peek's "Open card" -------


def nav(page, href):
    return f"{'#rail .nav' if page.desk else '#tabs .tab'}[href='{href}']"


def make_route(src, dst, other, heavy_src=False):
    """Tap the menu item `dst` on screen `src`; the second tap goes to the item `other`."""

    def prep(page, seed):
        seed.top_up_proposals()
        goto(page, src)
        if heavy_src:
            page.wait_for_selector("#view .prow[data-v]")
        page.wait_for_timeout(400)
        return {"rows": page.locator("#view .prow[data-v]").count(), "cards": page.locator("#view article.prop").count()}

    def cond(page):
        return f"document.querySelector(\"{nav(page, dst)}\")?.getAttribute('aria-current') === 'page'"

    def fire(page):
        tap(page, nav(page, dst))

    def second(page):
        tap(page, nav(page, other))

        def verify():
            page.wait_for_timeout(900)
            return page.evaluate("(h) => location.hash.startsWith(h)", other)

        return verify

    return dict(prep=prep, cond=cond, fire=fire, second=second)


def prep_card_any(page, seed):
    if not page.desk:
        return prep_list_card(page, seed)
    goto(page, "#/find?q=Pomiar%20czesc")
    page.wait_for_selector("#view .prow[data-v]")
    page.evaluate("() => document.querySelector('#view .prow[data-v]').scrollIntoView({block: 'center'})")
    page.wait_for_timeout(300)
    return {"rows": page.locator("#view .prow[data-v]").count()}


def fire_card_any(page):
    if page.desk:
        tap(page, "#view .prow[data-v] a.nm", 0)
    else:
        fire_list_card(page)


def second_card_any(page):
    tap(page, nav(page, "#/boxes"))

    def verify():
        page.wait_for_timeout(900)
        return page.evaluate("() => location.hash.startsWith('#/boxes')")

    return verify


ROUTES = {
    "start_boxes": make_route("#/start", "#/boxes", "#/recovery"),
    "boxes_add": make_route("#/boxes", "#/add", "#/start"),
    "find48_add": make_route("#/find?q=Pomiar%20czesc", "#/add", "#/boxes", heavy_src=True),
    "add_boxes": make_route("#/add", "#/boxes", "#/start"),
    "peek_card": dict(prep=prep_card_any, cond=lambda p: COND_CARD, fire=fire_card_any, second=second_card_any),
}

SCENARIOS = {
    "list_card": dict(prep=prep_list_card, cond=lambda p: COND_CARD, fire=fire_list_card, second=second_list_card),
    "approve": dict(prep=prep_approve, cond=cond_approve, fire=fire_approve, second=second_approve),
    "move": dict(prep=prep_move, cond=cond_move, fire=fire_move, second=second_move),
}

# --- run kinds ---------------------------------------------------------------------------------


def collect(page):
    return page.evaluate(
        "() => ({t0: __m.t0, frames: __m.frames, first: __m.first, lt: __m.lt, clicks: __m.clicks})"
    )


def summarise(raw):
    t0 = raw["t0"]
    lts = [(s, d) for s, d in raw["lt"] if s + d > t0 and s < t0 + WINDOW_MS]
    frames = [f for f in raw["frames"] if t0 <= f <= t0 + WINDOW_MS]
    gaps = [b - a for a, b in zip(frames, frames[1:])]
    return {
        "lt_count": len(lts),
        "lt_longest": max((d for _s, d in lts), default=0.0),
        "lt_total": sum(d for _s, d in lts),
        "first_frame": (raw["first"] - t0) if raw["first"] is not None else None,
        "frames": len(frames),
        "gap_max": max(gaps, default=0.0),
        "gaps_50": sum(1 for g in gaps if g > 50),
    }


def run_A(page, seed, sc):
    info = sc["prep"](page, seed)
    page.evaluate("(src) => __arm(src)", sc["cond"](page))
    sc["fire"](page)
    page.wait_for_timeout(WINDOW_MS + 250)
    out = summarise(collect(page))
    out["info"] = info
    return out


def fx_ms(profile):
    nodes = {n["id"]: n for n in profile["nodes"]}
    parent = {}
    for n in profile["nodes"]:
        for c in n.get("children", []):
            parent[c] = n["id"]
    total = 0.0
    by_fn = {}
    deltas = profile["timeDeltas"]
    for i, nid in enumerate(profile["samples"]):
        dt = deltas[i + 1] if i + 1 < len(deltas) else 0
        cur = nid
        owner = None
        while cur is not None:
            cf = nodes[cur]["callFrame"]
            if cf["url"]:
                owner = cf
                break
            cur = parent.get(cur)
        if owner and owner["url"].split("?")[0].endswith("/fx.js"):
            total += dt
            by_fn[owner["functionName"] or "(anon)"] = by_fn.get(owner["functionName"] or "(anon)", 0) + dt
    return total / 1000.0, {k: v / 1000.0 for k, v in by_fn.items()}


def run_B(page, seed, sc):
    sc["prep"](page, seed)
    cdp = page.cdp
    cdp.send("Profiler.enable")
    cdp.send("Profiler.setSamplingInterval", {"interval": 100})
    page.evaluate("(src) => __arm(src)", sc["cond"](page))
    cdp.send("Profiler.start")
    sc["fire"](page)
    page.wait_for_timeout(WINDOW_MS)
    profile = cdp.send("Profiler.stop")["profile"]
    cdp.send("Profiler.disable")
    page.wait_for_timeout(300)
    total, by_fn = fx_ms(profile)
    return {"fx_ms": total, "fx_by_fn": by_fn}


def run_C(page, seed, sc):
    sc["prep"](page, seed)
    page.evaluate("(src) => __arm(src)", sc["cond"](page))
    sc["fire"](page)
    page.wait_for_timeout(45)
    verify = sc["second"](page)
    ok = verify()
    raw = collect(page)
    gap = (raw["clicks"][1] - raw["clicks"][0]) if len(raw["clicks"]) > 1 else None
    return {"second_ok": ok, "second_gap_ms": gap}


def med(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return statistics.median(vals) if vals else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=8)
    ap.add_argument("--json", default=None)
    ap.add_argument("--only", default=None, help="run one case: list_card | approve | move | route")
    args = ap.parse_args()

    class Factory:
        def __init__(self, root):
            self.root = Path(root)

        def mktemp(self, name):
            path = self.root / name
            path.mkdir(parents=True, exist_ok=True)
            return path

    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        gen = server_fixture._get_wrapped_function()(Factory(tmp))
        srv = next(gen)
        try:
            seed = Seed(srv)
            seed.list_parts()
            seed.top_up_loose()
            seed.top_up_proposals()
            with sync_playwright() as p:
                browser = p.chromium.launch()
                if args.only == "route":
                    for name, sc in ROUTES.items():
                        for desk in (False, True):
                            for motion in (True, False):
                                context, page = make_page(browser, srv, motion, desk=desk)
                                goto(page, "#/find")
                                runs = {"A": [], "B": [], "C": []}
                                try:
                                    for kind, fn in (("A", run_A), ("B", run_B), ("C", run_C)):
                                        for i in range(args.runs + 1):
                                            r = fn(page, seed, sc)
                                            if i:
                                                runs[kind].append(r)
                                finally:
                                    context.close()
                                key = f"{name}:{'desk' if desk else 'phone'}"
                                results.setdefault(key, {})["on" if motion else "off"] = runs
                                print(f"done {key} motion={'on' if motion else 'off'}", flush=True)
                for name, sc in ([] if args.only == "route" else SCENARIOS.items()):
                    if args.only and name != args.only:
                        continue
                    results[name] = {}
                    for motion in (True, False):
                        context, page = make_page(browser, srv, motion)
                        goto(page, "#/find")
                        runs = {"A": [], "B": [], "C": []}
                        try:
                            for kind, fn in (("A", run_A), ("B", run_B), ("C", run_C)):
                                for i in range(args.runs + 1):  # first one is a warm-up
                                    r = fn(page, seed, sc)
                                    if i:
                                        runs[kind].append(r)
                        finally:
                            context.close()
                        results[name]["on" if motion else "off"] = runs
                        print(f"done {name} motion={'on' if motion else 'off'}", flush=True)
                browser.close()
        finally:
            try:
                next(gen)
            except StopIteration:
                pass

    report(results, args)


def report(results, args):
    print()
    hdr = "%-10s %-4s %5s %8s %8s %8s %8s %6s %8s %7s %7s" % (
        "transition", "mot", "lt#", "lt-max", "lt-tot", "fx-ms", "1st-fr", "frames", "gap-max", ">50", "2nd-tap",
    )
    print(hdr)
    summary = {}
    for name, by in results.items():
        for cond in ("on", "off"):
            runs = by[cond]
            a, b, c = runs["A"], runs["B"], runs["C"]
            row = {
                "lt_count": med(a, "lt_count"),
                "lt_longest": med(a, "lt_longest"),
                "lt_longest_worst": max(r["lt_longest"] for r in a),
                "lt_total": med(a, "lt_total"),
                "fx_ms": med(b, "fx_ms"),
                "fx_ms_worst": max(r["fx_ms"] for r in b),
                "first_frame": med(a, "first_frame"),
                "frames": med(a, "frames"),
                "gap_max": med(a, "gap_max"),
                "gap_max_worst": max(r["gap_max"] for r in a),
                "gaps_50": med(a, "gaps_50"),
                "gaps_50_total": sum(r["gaps_50"] for r in a),
                "second_ok": [r["second_ok"] for r in c],
                "size": a[0]["info"],
                "n": len(a),
            }
            summary.setdefault(name, {})[cond] = row
            ok = row["second_ok"]
            tapres = "n/a" if all(x is None for x in ok) else f"{sum(1 for x in ok if x)}/{len(ok)}"
            f = lambda v: "-" if v is None else f"{v:.1f}"  # noqa: E731
            print(
                "%-10s %-4s %5s %8s %8s %8s %8s %6s %8s %7s %7s"
                % (name, cond, f(row["lt_count"]), f(row["lt_longest"]), f(row["lt_total"]), f(row["fx_ms"]),
                   f(row["first_frame"]), f(row["frames"]), f(row["gap_max"]), f(row["gaps_50"]), tapres)
            )
    print("\nworst cases / sizes")
    for name, by in summary.items():
        for cond, row in by.items():
            print(name, cond, {k: (round(v, 1) if isinstance(v, float) else v) for k, v in row.items()
                              if k in ("lt_longest_worst", "fx_ms_worst", "gap_max_worst", "gaps_50_total", "size", "n")})
    for name, by in results.items():
        agg = {}
        for r in by["on"]["B"]:
            for k, v in r["fx_by_fn"].items():
                agg.setdefault(k, []).append(v)
        print(name, "fx.js by function (ON, median over runs, ms):",
              {k: round(statistics.median(v), 2) for k, v in sorted(agg.items(), key=lambda kv: -sum(kv[1]))[:6]})
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": summary, "raw": results}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
