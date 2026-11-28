#!/usr/bin/env python3
"""Button inventory, measurement and screenshots of the HobbyLab Hub frontend (read-only).

Loads every screen of the hub in a headless Chromium (desktop and phone
viewport) and (a) dumps each visible clickable control with its text, labels,
action, geometry and computed style (--inventory, the default), (b) counts the
buttons per screen (--measure) and (c) takes full-page screenshots (--shots DIR).
Modes can be combined; they share one pass over the screens.

    # inventory of the NEW frontend (/hub2/), the default app:
    python3 buttons_hub.py --base http://192.0.2.63:8091 --out ./out
    # the same for the OLD frontend (/hub/, frozen):
    python3 buttons_hub.py --app hub --base http://192.0.2.63:8091 --out ./out
    # the "before/after" table (any base URL, e.g. a local test server):
    python3 buttons_hub.py --base http://127.0.0.1:8099 --out ./out --measure --label after
    # screenshots + INDEX.md (file -> screen -> hash -> click sequence):
    python3 buttons_hub.py --base http://192.0.2.63:8091 --out ./out --shots ./out/before

SAFETY (the instance holds real inventory data):
  * every request that is not GET/HEAD/OPTIONS is aborted and logged
    (key "aborted_writes" in the output; it must stay empty);
  * service workers are blocked;
  * the only clicks are those listed in SAFE_ACTS / SAFE_ACTS_HUB2 below - each
    of them was read in the code and only opens/closes a window, switches a
    tab or folds a block. The script refuses to click anything else;
  * no form is ever submitted; the bench modules are only loaded (their
    landing screens), never operated; the live camera stream is not opened.

MEASURE DEFINITION (see MEASURE_JS): per screen, the visible `.btn` elements
inside the content area (#view; for a sheet: #sheet) - so the navigation rail,
the top bar, the bottom bar, the chat button and the "nowy" badge are outside by
construction. full-size = rendered height >= 40 px; bordered = computed
border-top-width > 0 AND a non-transparent border colour; primary = has class
`pri`. Also the median height of all those buttons.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

LANG_KEY = "hub-lang"
APP = "hub2"

# OLD frontend (/hub/): actions the script may click. Handlers read in pwa/hub/*.js: each one only
# assigns state (state.sheet / state.peek / a fold flag) - no send(), no fetch.
SAFE_ACTS_HUB = {
    "more-menu",        # hub.js: state.sheet = {kind: 'more'}
    "find-filters",     # find.js: opens the filters sheet
    "part-photos",      # card.js: photo gallery sheet
    "fields",           # card.js: "fields" sheet (reads the card)
    "cat-pick",         # card.js (card chip only!): state.sheet = {kind: 'part-cat'}
    "card-cat-pick",    # the same chip after the rename (card.js)
    "part-photo-src",   # card.js: sheet with the photo sources
    "merge-open",       # card.js: merge search sheet (no write until merge-go)
    "delete-ask",       # card.js: confirmation sheet (no write until the form)
    "params-fold",      # card.js: fold flag
    "sheet-close",      # hub.js: closes the sheet
    "box-rename",       # boxes.js: state.sheet = {kind: 'box-name'} (the form is not submitted)
    "box-photo-src",    # boxes.js: sheet with the photo sources
    "box-find-open",    # boxes.js: opens the "find in box" sheet
    "box-wizard",       # boxwizard.js: openWizard() = state + one GET of the box letters
    "proj-more",        # projects.js: state.sheet = {kind: 'proj-more'}
    "proj-new",         # projects.js: state.sheet = {kind: 'proj-form'}
    "cover-sheet",      # projwork.js: state.sheet = {kind: 'cover'}
    "pw-link-new",      # projwork.js: state.sheet = {kind: 'pw-link'}
    "add-text",         # add.js: openTextSheet() = state.sheet
    "rate-all-ask",     # settings.js: state.sheet = {kind: 'rate-all'} (the write is rate-all-yes)
}



def get_json(base, path):
    with urllib.request.urlopen(base + path, timeout=20) as r:
        return json.load(r)


def discover_hub(base):
    """Pick real ids to visit, using GET requests only."""
    ids = {}
    snap = get_json(base, "/api/warsztat/snapshot")
    parts = snap["parts"]
    rich = [p for p in parts if p.get("thumb") and p.get("ds") and p["q"]["k"] == "exact" and p.get("locs")]
    ids["part"] = (rich or parts)[0]["id"]
    holder = [p for p in parts if p.get("holds")]
    ids["part_holder"] = holder[0]["id"] if holder else ids["part"]
    boxes = snap["boxes"]
    ids["box"] = next((b["id"] for b in boxes if not b.get("layout") and not b.get("recovery") and b.get("n", 0) > 5), boxes[0]["id"])
    ids["box_cells"] = next((b["id"] for b in boxes if b.get("layout")), ids["box"])
    ids["box_recovery"] = next((b["id"] for b in boxes if b.get("recovery")), ids["box"])
    try:
        projects = get_json(base, "/api/hub/projects")["projects"]
        ids["project"] = projects[0]["id"] if projects else None
    except Exception:
        ids["project"] = None
    try:
        units = get_json(base, "/api/hub/battery/units")["units"]
        ids["unit"] = units[0]["label"] if units else None
        ids["unit_part"] = units[0]["part_id"] if units else None
    except Exception:
        ids["unit"] = None
        ids["unit_part"] = None
    try:
        queue = get_json(base, "/api/intake?status=pending&limit=200")
        items = queue if isinstance(queue, list) else queue.get("items") or queue.get("intake") or []
        ids["add_item"] = items[0]["id"] if items else None
    except Exception:
        ids["add_item"] = None
    return ids


def screens_hub(ids):
    """The declared screen list: (id, hash, group, steps, viewports).

    steps = [(act, selector)] clicked in order; only SAFE_ACTS allowed.
    A step on a screen with `sheet_only` dumps the controls inside the window.
    """
    S = []

    def add(sid, h, group, steps=(), only=None, sheet=False):
        S.append({"id": sid, "hash": h, "group": group, "steps": list(steps), "only": only, "sheet": sheet})

    p, pa = ids["part"], ids["part_holder"]
    # --- Find
    add("find", "#/find", "find")
    add("find-q", "#/find?q=LM358", "find")
    add("find-cats", "#/find?tab=cats", "find")
    add("find-boxes", "#/find?tab=boxes", "find")
    add("find-list-check", "#/find?list=check", "find")
    add("find-all-sections", "#/find?sec=all", "find")
    add("find-filters-sheet", "#/find", "find", [("find-filters", "#view [data-act=find-filters]")], sheet=True)
    add("more-sheet", "#/find", "shell", [("more-menu", "#tabs [data-act=more-menu]")], only="phone", sheet=True)
    # --- Part card
    add("part", f"#/part/{p}", "card")
    add("part-holder", f"#/part/{pa}", "card")
    if ids.get("unit_part"):
        add("part-with-units", f"#/part/{ids['unit_part']}", "card")
    add("part-photos-sheet", f"#/part/{p}", "card", [("part-photos", "#view [data-act=part-photos]")], sheet=True)
    add("part-fields-sheet", f"#/part/{p}", "card", [("fields", "#view [data-act=fields]")], sheet=True)
    add("part-cat-sheet", f"#/part/{p}", "card", [("cat-pick", "#view .pcard [data-act=cat-pick]||#view .pcard [data-act=card-cat-pick]")], sheet=True)
    add("part-photo-src-sheet", f"#/part/{p}", "card", [("part-photo-src", "#view [data-act=part-photo-src]")], sheet=True)
    add("part-merge-sheet", f"#/part/{p}", "card", [("merge-open", "#view [data-act=merge-open]")], sheet=True)
    add("part-delete-sheet", f"#/part/{p}", "card", [("delete-ask", "#view [data-act=delete-ask]")], sheet=True)
    if ids.get("unit"):
        add("unit", f"#/unit/{ids['unit']}", "card")
    add("history-part", f"#/history/part/{p}", "history")
    # --- Boxes
    add("boxes", "#/boxes", "boxes")
    add("boxes-new-sheet", "#/boxes", "boxes", [("box-wizard", "#view [data-act=box-wizard]")], sheet=True)
    add("box", f"#/box/{ids['box']}", "boxes")
    add("box-cells", f"#/box/{ids['box_cells']}", "boxes")
    add("box-recovery", f"#/box/{ids['box_recovery']}", "boxes")
    add("box-rename-sheet", f"#/box/{ids['box']}", "boxes", [("box-rename", "#view [data-act=box-rename]")], sheet=True)
    add("box-photo-src-sheet", f"#/box/{ids['box']}", "boxes", [("box-photo-src", "#view [data-act=box-photo-src]")], sheet=True)
    add("box-find-sheet", f"#/box/{ids['box']}", "boxes", [("box-find-open", "#view [data-act=box-find-open]")], sheet=True)
    add("box-wizard-sheet", f"#/box/{ids['box']}", "boxes", [("box-wizard", "#view [data-act=box-wizard]")], sheet=True)
    add("sort", "#/sort", "boxes")
    # --- Add
    add("add", "#/add", "add")
    if ids.get("add_item"):
        add("add-item", f"#/add/item/{ids['add_item']}", "add")
    add("add-text-sheet", "#/add", "add", [("add-text", "#view [data-act=add-text]")], sheet=True)
    add("add-manual", "#/add/manual", "add")
    add("add-series", "#/add/series", "add")
    # --- Projects
    add("projects", "#/projects", "projects")
    add("project-new-sheet", "#/projects", "projects", [("proj-new", "#view [data-act=proj-new]")], sheet=True)
    if ids.get("project"):
        add("project", f"#/project/{ids['project']}", "projects")
        add("project-more-sheet", f"#/project/{ids['project']}", "projects", [("proj-more", "#view [data-act=proj-more]")], sheet=True)
        add("project-cover-sheet", f"#/project/{ids['project']}", "projects", [("cover-sheet", "#view [data-act=cover-sheet]")], sheet=True)
        add("project-link-sheet", f"#/project/{ids['project']}", "projects", [("pw-link-new", "#view [data-act=pw-link-new]")], sheet=True)
        add("project-pick", f"#/project/{ids['project']}/pick", "projects")
        add("project-assembly", f"#/project/{ids['project']}/assembly", "projects")
    add("shopping", "#/shopping", "projects")
    # --- Recovery, assistant, history
    add("recovery", "#/recovery", "recovery")
    add("assistant", "#/assistant", "assistant")
    add("assistant-rateall-sheet", "#/assistant", "assistant", [("rate-all-ask", "#view [data-act=rate-all-ask]")], sheet=True)
    add("history", "#/history", "history")
    # --- Settings
    add("settings", "#/settings", "settings")
    for g in ("suppliers", "assistant", "modules", "storage", "data", "look"):
        add(f"settings-{g}", f"#/settings/{g}", "settings")
    add("welcome", "#/welcome", "settings")
    # --- Bench modules (landing screens only)
    add("module-camera", "#/module/camera", "modules")
    add("module-camera-photos", "#/module/camera/photos", "modules")
    add("module-camera-recovery", "#/module/camera/recovery", "modules")
    add("module-camera-settings", "#/module/camera/settings", "modules")
    add("module-tester", "#/module/tester", "modules")
    add("module-battery", "#/module/battery", "modules")
    # --- Odd routes
    add("soon", "#/soon/history", "other")
    add("notfound", "#/nothing-here", "other")
    return S



DUMP_JS = r"""
({scope, fab, tabs}) => {
  const root = scope === 'sheet' ? document.querySelector('#sheet') : document;
  if (!root) return {controls: [], fields: []};
  const SEL = ['button', 'a[href]', '[data-act]', '[role=button]', 'summary', 'input[type=button]',
    'input[type=submit]', 'input[type=checkbox]', 'input[type=radio]', 'select',
    'label:has(input[type=file])', 'label[data-act]', 'label.btn', 'input[type=file]'].join(',');
  const HEAD = 'h1,h2,h3,h4,.h2,.lbl,legend,.navh,.sechead,.title';
  const visible = (el) => {
    if (el.type === 'file') return !!el.closest('label') && visible(el.closest('label'));
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return false;
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || n.hidden) return false;
    }
    return true;
  };
  const regionOf = (el) => {
    for (const id of ['sheet', 'rail', 'top', 'tabs', 'view', 'toast', 'offline', 'chat-host']) {
      if (el.closest('#' + id)) return id;
    }
    return el.closest('.skip') || el.id === 'skip' ? 'skip' : 'other';
  };
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const alpha = (c) => { const m = c.match(/rgba?\(([^)]*)\)/); if (!m) return c === 'transparent' ? 0 : 1;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean); return p.length > 3 ? parseFloat(p[3]) : 1; };
  const inter = (a, b) => { if (!a || !b) return 0;
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return w > 0 && h > 0 ? Math.round(w * h) : 0; };
  const vis = (sel) => { const e = document.querySelector(sel); if (!e) return null;
    const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    return (r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden' && !e.hidden) ? r : null; };
  const fabR = vis(fab), tabsR = vis(tabs);
  // all headings and controls in document order -> nearest heading above each control
  const all = [...root.querySelectorAll(SEL + ',' + HEAD)];
  let heading = '';
  let headRegion = '';
  const out = [];
  const seen = new Set();
  for (const el of all) {
    if (el.matches(HEAD) && !el.matches(SEL)) {
      if (visible(el)) { const tx = norm(el.innerText || el.textContent); if (tx) { heading = tx.slice(0, 60); headRegion = regionOf(el); } }
      continue;
    }
    if (seen.has(el) || !visible(el)) continue;
    seen.add(el);
    if (regionOf(el) !== headRegion) { heading = ''; headRegion = regionOf(el); }
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    const text = el.tagName === 'SELECT'
      ? norm(el.selectedOptions[0]?.textContent)
      : el.tagName === 'INPUT' ? norm(el.value || '') : norm(el.innerText || el.textContent);
    const bw = parseFloat(cs.borderTopWidth) || 0;
    out.push({
      region: regionOf(el),
      section: heading,
      tag: el.tagName.toLowerCase(),
      type: el.getAttribute('type') || '',
      text,
      aria: el.getAttribute('aria-label') || '',
      title: el.getAttribute('title') || '',
      tip: el.getAttribute('data-tip') || '',
      act: el.getAttribute('data-act') || '',
      v: el.getAttribute('data-v') || '',
      href: el.getAttribute('href') || '',
      upload: el.getAttribute('data-upload') || (el.querySelector && el.querySelector('[data-upload]')?.getAttribute('data-upload')) || '',
      form: el.closest('[data-form]')?.getAttribute('data-form') || '',
      name: el.getAttribute('name') || '',
      id: el.id || '',
      cls: [...el.classList].join(' '),
      parentCls: el.parentElement ? [...el.parentElement.classList].join(' ') : '',
      hasIcon: !!el.querySelector('svg'),
      disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true',
      pri: el.classList.contains('pri'),
      bordered: bw > 0 && alpha(cs.borderTopColor) > 0 && cs.borderTopStyle !== 'none',
      filled: alpha(cs.backgroundColor) > 0,
      data: [...el.attributes].map((a) => a.name).filter((n) => n.startsWith('data-') && !['data-act', 'data-v', 'data-tip'].includes(n)),
      checked: !!el.checked,
      pressed: el.getAttribute('aria-pressed') || el.getAttribute('aria-selected') || el.getAttribute('aria-current') || '',
      w: Math.round(r.width), h: Math.round(r.height),
      x: Math.round(r.x), y: Math.round(r.y + window.scrollY),
      under_fab: inter(r, fabR), under_tabs: inter(r, tabsR),
      style: {
        bg: cs.backgroundColor, borderW: cs.borderTopWidth, borderColor: cs.borderTopColor,
        borderStyle: cs.borderTopStyle, weight: cs.fontWeight, height: cs.height, color: cs.color,
        fontSize: cs.fontSize, radius: cs.borderTopLeftRadius,
      },
    });
  }
  const fields = [];
  for (const el of root.querySelectorAll('input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio]):not([type=file]):not([type=hidden]),textarea')) {
    if (!visible(el)) continue;
    fields.push({region: regionOf(el), tag: el.tagName.toLowerCase(), type: el.type, name: el.name || el.id || '',
      placeholder: el.placeholder || '', aria: el.getAttribute('aria-label') || ''});
  }
  return {controls: out, fields};
}
"""

# The reusable "number of buttons" function (the same one is run before and after a stage).
# Scope: visible `.btn` inside the content area: #view for a screen, #sheet for a sheet.
MEASURE_JS = r"""
(scope) => {
  const root = document.querySelector(scope === 'sheet' ? '#sheet' : '#view');
  if (!root) return null;
  const alpha = (c) => { const m = c.match(/rgba?\(([^)]*)\)/); if (!m) return c === 'transparent' ? 0 : 1;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean); return p.length > 3 ? parseFloat(p[3]) : 1; };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return false;
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || n.hidden) return false;
    }
    return true;
  };
  const hs = [];
  let bordered = 0, primary = 0, full = 0, icon = 0;
  for (const el of root.querySelectorAll('.btn')) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    const h = Math.round(r.height * 10) / 10;
    hs.push(h);
    if (h >= 40) full += 1;
    if ((parseFloat(cs.borderTopWidth) || 0) > 0 && alpha(cs.borderTopColor) > 0 && cs.borderTopStyle !== 'none') bordered += 1;
    if (el.classList.contains('pri')) primary += 1;
    if (el.classList.contains('icon')) icon += 1;
  }
  hs.sort((a, b) => a - b);
  const n = hs.length;
  const median = n ? (n % 2 ? hs[(n - 1) / 2] : (hs[n / 2 - 1] + hs[n / 2]) / 2) : 0;
  return {buttons: n, full_size: full, bordered, primary, icon, median_height: median,
    heights: Object.fromEntries([...new Set(hs)].map((h) => [h, hs.filter((x) => x === h).length]))};
}
"""

# Which of the controls sits under the fixed chat button / bottom bar once the page is scrolled to the end.
OVERLAP_JS = r"""
({scope, fab, tabs}) => {
  const root = scope === 'sheet' ? document.querySelector('#sheet') : document.querySelector('#view');
  if (!root) return [];
  const vis = (sel) => { const e = document.querySelector(sel); if (!e) return null;
    const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    return (r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden' && !e.hidden) ? r : null; };
  const inter = (a, b) => { if (!a || !b) return 0;
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return w > 0 && h > 0 ? Math.round(w * h) : 0; };
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim().slice(0, 40);
  const res = [];
  const fabR = vis(fab), tabsR = vis(tabs);
  const topEl = (x, y) => document.elementFromPoint(x, y);
  for (const el of root.querySelectorAll('button, a[href], [data-act], summary, select, label.btn')) {
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) continue;
    let hidden = false;
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || n.hidden) { hidden = true; break; }
    }
    if (hidden || r.bottom < 0 || r.top > innerHeight) continue;
    const a = inter(r, fabR), b = inter(r, tabsR);
    if (!a && !b) continue;
    // is the centre of the control really covered (the element on top is not the control)?
    const cx = Math.min(Math.max(r.x + r.width / 2, 1), innerWidth - 1), cy = Math.min(Math.max(r.y + r.height / 2, 1), innerHeight - 1);
    const top = topEl(cx, cy);
    res.push({act: el.getAttribute('data-act') || '', href: el.getAttribute('href') || '', text: norm(el.innerText || el.textContent) || el.getAttribute('aria-label') || '',
      fab_px: a, tabs_px: b, share: Math.round(100 * Math.max(a, b) / Math.max(1, r.width * r.height)),
      centre_covered: !(top && (top === el || el.contains(top) || top.contains(el))), rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]});
  }
  return res;
}
"""


def wait_rendered(page, extra=0.8):
    try:
        page.wait_for_function(
            "() => { const v = document.querySelector('#view'); return v && v.innerHTML.trim().length > 20"
            " && !v.querySelector('.skel'); }", timeout=15000)
    except Exception:
        pass
    try:
        page.wait_for_load_state("networkidle", timeout=3000)
    except Exception:
        pass
    time.sleep(extra)


# --------------------------------------------------------------------------
# NEW frontend (/hub2/)
# --------------------------------------------------------------------------
# Actions the script may click in hub2. Every handler below was READ in
# pwa/hub2/*.js (file:line at the time of writing); each one only assigns UI
# state (opens/closes a sheet, switches a tab, folds a block - local state or
# localStorage) and issues at most a GET. No send(), no write.
SAFE_ACTS_HUB2 = {
    "more-menu",        # hub.js: state.sheet = {kind: 'more'}
    "sheet-close",      # hub.js: closeTop() (asks first only when something was typed)
    "chat-toggle",      # chat.js: openPanel()/closePanel() - GET /api/.../state only; sends nothing
    "chat-list",        # chat.js: toggles the conversation list - GET /conversations
    "chat-close",       # chat.js: closePanel()
    "find-filters",     # find.js: state.sheet = {kind: 'find-filters'}
    "part-peek",        # card.js: state.peek = id; openCard() = GET /api/warsztat/parts/{id}
    "part-photos",      # card.js: state.sheet = photoSheet()
    "part-photo-src",   # card.js: state.sheet = {kind: 'part-photo-src'}
    "card-cat-pick",    # card.js: state.sheet = {kind: 'part-cat'} (a tap on a category inside saves - not clicked)
    "fields",           # card.js: state.sheet = {kind: 'fields'} (form not submitted)
    "merge-open",       # card.js: state.sheet = {kind: 'merge-part'} (no write until merge-pick/confirm)
    "delete-ask",       # card.js: state.sheet = {kind: 'delete-part'} (confirmation sheet)
    "params-fold",      # card.js: state.paramsOpen toggle
    "side-fold",        # card.js: fold flag in localStorage (saveSide)
    "review-note",      # review.js:141 state.sheet = {kind: 'review-note'} (the POST is the form)
    "inside-add",       # inside.js:204 state.sheet = {kind: 'inside-add'}
    "inside-into",      # inside.js:205 state.sheet = {kind: 'inside-into'}
    "unit-new",         # units.js:381 state.sheet = {kind: 'unit-new'} (the POST is the form)
    "unit-add-many",    # units.js:385 state.sheet = {kind: 'unit-add-many'}
    "unit-edit",        # units.js:392 state.sheet = {kind: 'unit-edit'}
    "move-box",         # card.js:808 openBoxPicker() = state.sheet (the move is pick-box)
    "put-box",          # card.js:789 openBoxPicker()
    "part-measure",     # thing.js:323 state.sheet + one GET /api/tester/status (no measurement)
    "box-wizard",       # boxwizard.js:260 openWizard(): state + one GET /api/settings/inventory
    "box-rename",       # boxes.js:1281 state.sheet = {kind: 'box-name'} (form not submitted)
    "box-photo-src",    # boxes.js:1105 state.sheet = {kind: 'box-photo-src'}
    "box-find-open",    # boxes.js:1205 state.sheet = {kind: 'box-find'}
    "box-parent",       # boxes.js:1141 openBoxPicker()
    "proj-more",        # projects.js:356 state.sheet = {kind: 'proj-more'}
    "proj-new",         # projects.js:339 state.sheet = {kind: 'proj-form'}
    "proj-layout",      # projboard.js:166 localStorage layout flag
    "cover-sheet",      # projwork.js:418 state.sheet = {kind: 'cover'}
    "pw-link-new",      # projwork.js:474 state.sheet = {kind: 'pw-link'}
    "rate-all-ask",     # settings.js:1164 state.sheet = {kind: 'rate-all'} (the write is rate-all-yes)
    "add-text",         # add.js:1402 openTextSheet() = state.sheet
    "prop-edit",        # add.js:1450 state.sheet = {kind: 'prop-edit'} (PATCH is the form)
    "prop-reject",      # add.js:1461 state.sheet = {kind: 'prop-reject'} (POST is the form)
    "prop-approve-all",  # add.js:1438 state.sheet = {kind: 'approve-all'} (the write is prop-approve-all-yes)
    "pf-more",          # part-form.js: the "More fields" <details> of adding by hand (no handler, opens in place)
    "manual-pick",      # add.js:1558 openBoxPicker()
    "series-pick",      # series.js:151 openBoxPicker()
    "sort-pick",        # boxes.js:1216 openBoxPicker()
}
# Typing into these fields is allowed (local state only; nothing is submitted).
SAFE_FILL_HUB2 = {"#view input[name=name]"}


def discover_hub2(base):
    """Pick real ids to visit, GET requests only."""
    ids = {}
    snap = get_json(base, "/api/warsztat/snapshot")
    parts = {p["id"]: p for p in snap["parts"]}
    boxes = snap["boxes"]
    rich = [p for p in parts.values() if p.get("thumb") and p.get("ds") and p["q"]["k"] == "exact" and p.get("locs")]
    ids["part"] = 430 if 430 in parts else (rich or list(parts.values()))[0]["id"]
    noloc = [p for p in parts.values() if not p.get("locs") and not p.get("holds") and p["q"].get("k") != "none"]
    noloc = noloc or [p for p in parts.values() if not p.get("locs") and not p.get("holds")]
    ids["part_noloc"] = noloc[0]["id"] if noloc else None
    holder = [p for p in parts.values() if p.get("holds")]
    ids["part_holder"] = holder[0]["id"] if holder else None
    ids["box"] = next((b["id"] for b in boxes if not b.get("layout") and not b.get("recovery") and b.get("n", 0) > 5), boxes[0]["id"])
    ids["box_cells"] = next((b["id"] for b in boxes if b.get("layout")), None)
    ids["box_recovery"] = next((b["id"] for b in boxes if b.get("recovery")), None)
    try:
        projects = get_json(base, "/api/hub/projects")["projects"]
        ids["project"] = projects[0]["id"] if projects else None
    except Exception:
        ids["project"] = None
    try:
        units = get_json(base, "/api/hub/units")["units"]
        ids["unit"] = units[0]["label"] if units else None
        ids["unit_part"] = units[0]["part_id"] if units else None
    except Exception:
        ids["unit"] = None
        ids["unit_part"] = None
    try:
        queue = get_json(base, "/api/intake?status=pending&limit=200")
        items = queue if isinstance(queue, list) else queue.get("items") or []
        ids["add_item"] = items[0]["id"] if items else None
    except Exception:
        ids["add_item"] = None
    return ids


def screens_hub2(ids):
    """Declared screen list for hub2. Each entry: id (= screenshot file stem), title (PL), hash,
    steps, scope (page|sheet|chat), kind (screen|sheet), only (viewport name), measure (bool).

    steps = [("click", act, selector), ("fill", selector, text)] done in order;
    a click is allowed only for acts in SAFE_ACTS_HUB2, a fill only into SAFE_FILL_HUB2.
    A selector may hold fallbacks separated by `||`."""
    S = []

    def add(sid, title, h, steps=(), scope="page", only=None, measure=True, kind=None):
        S.append({"id": sid, "title": title, "hash": h, "steps": list(steps), "scope": scope,
                  "kind": kind or ("screen" if scope == "page" else "sheet"), "only": only, "measure": measure})

    def click(act, sel=None):
        return ("click", act, sel or f"#view [data-act={act}]")

    p, pn, ph, pu = ids["part"], ids.get("part_noloc"), ids.get("part_holder"), ids.get("unit_part")
    pid = f"#/part/{p}"
    # --- Find
    add("find", "Szukaj: wyniki", "#/find")
    add("find-query", "Szukaj: wpisana fraza (LM358)", "#/find?q=LM358")
    add("find-cats", "Szukaj: zakładka Kategorie", "#/find?tab=cats")
    add("find-boxes", "Szukaj: zakładka Pudełka", "#/find?tab=boxes")
    add("find-check", "Szukaj: lista do sprawdzenia", "#/find?list=check")
    add("find-all", "Szukaj: dział Wszystko", "#/find?sec=all")
    add("sheet-find-filters", "Okno Filtry (tylko telefon)", "#/find", [click("find-filters")], "sheet", only="phone")
    add("sheet-find-peek", "Podgląd części w oknie (dotknięcie wiersza)", "#/find", [click("part-peek", "#view .row[data-act=part-peek]||#view [data-act=part-peek]")], "sheet")
    add("sheet-more", "Okno Więcej (telefon)", "#/find", [("click", "more-menu", "#tabs [data-act=more-menu]")], "sheet", only="phone")
    # --- Part card
    add(f"card-{p}", f"Karta części #{p} (bogata)", pid)
    if pn:
        add("card-noloc", f"Karta części #{pn} (leży poza pudełkiem)", f"#/part/{pn}")
    if pu:
        add("card-units", f"Karta części #{pu} (z numerowanymi sztukami)", f"#/part/{pu}")
    if ph:
        add("card-holder", f"Karta części #{ph} (rzecz ze środkiem)", f"#/part/{ph}")
    for sid, title, act, sel in (
        ("sheet-card-photos", "Karta: galeria zdjęć", "part-photos", None),
        ("sheet-card-photo-src", "Karta: skąd zdjęcie", "part-photo-src", None),
        ("sheet-card-cat", "Karta: zmiana kategorii", "card-cat-pick", None),
        ("sheet-card-fields", "Karta: Edytuj pola", "fields", None),
        ("sheet-card-merge", "Karta: Scal z inną częścią", "merge-open", None),
        ("sheet-card-delete", "Karta: Usuń część (potwierdzenie)", "delete-ask", None),
        ("sheet-card-review", "Karta: notatka dla asystenta", "review-note", None),
        ("sheet-card-inside-add", "Karta: Dodaj do środka", "inside-add", None),
        ("sheet-card-inside-into", "Karta: Zamontuj w…", "inside-into", None),
        ("sheet-card-unit-new", "Karta: Dodaj sztukę", "unit-new", None),
        ("sheet-card-unit-many", "Karta: Dodaj kilka sztuk", "unit-add-many", None),
        ("sheet-card-move", "Karta: Przenieś (wybór pudełka)", "move-box", None),
        ("sheet-card-measure", "Karta: Zmierz testerem (tylko otwarte)", "part-measure", None),
    ):
        add(sid, title, pid, [click(act, sel)], "sheet")
    if pn:
        add("sheet-card-put", f"Karta #{pn}: Włóż do pudełka (wybór pudełka)", f"#/part/{pn}", [click("put-box")], "sheet")
    if ids.get("unit"):
        add("units", f"Sztuka {ids['unit']}", f"#/unit/{ids['unit']}")
        add("sheet-unit-edit", f"Sztuka {ids['unit']}: edycja", f"#/unit/{ids['unit']}", [click("unit-edit")], "sheet")
    add("history-part", f"Historia części #{p}", f"#/history/part/{p}")
    # --- Boxes
    b = ids["box"]
    add("boxes", "Pudełka", "#/boxes")
    add("sheet-boxes-wizard", "Pudełka: kreator nowego pudełka", "#/boxes", [click("box-wizard")], "sheet")
    add("box", "Strona pudełka", f"#/box/{b}")
    if ids.get("box_cells"):
        add("box-cells", "Strona pudełka z przegródkami", f"#/box/{ids['box_cells']}")
    if ids.get("box_recovery"):
        add("box-recovery", "Strona pudełka odzysku", f"#/box/{ids['box_recovery']}")
    add("sheet-box-rename", "Pudełko: zmiana nazwy", f"#/box/{b}", [click("box-rename")], "sheet")
    add("sheet-box-photo-src", "Pudełko: skąd zdjęcie", f"#/box/{b}", [click("box-photo-src")], "sheet")
    add("sheet-box-find", "Pudełko: Znajdź w pudełku", f"#/box/{b}", [click("box-find-open")], "sheet")
    add("sheet-box-wizard", "Pudełko: kreator (nowe pod-pudełko)", f"#/box/{b}", [click("box-wizard")], "sheet")
    add("sheet-box-parent", "Pudełko: wybór nadrzędnego", f"#/box/{b}", [click("box-parent")], "sheet")
    add("sort", "Tryb sortowania", "#/sort")
    add("sheet-sort-pick", "Sortowanie: wybór pudełka", "#/sort", [click("sort-pick")], "sheet")
    # --- Add
    add("add", "Dodaj: kolejka i propozycje", "#/add")
    if ids.get("add_item"):
        add("add-item", "Dodaj: pozycja kolejki (okno rzeczy)", f"#/add/item/{ids['add_item']}", [], "sheet", measure=True)
    add("sheet-add-text", "Dodaj: opis tekstem", "#/add", [click("add-text")], "sheet")
    add("sheet-add-edit", "Dodaj: edycja propozycji", "#/add", [click("prop-edit")], "sheet")
    add("sheet-add-reject", "Dodaj: odrzucenie propozycji", "#/add", [click("prop-reject")], "sheet")
    add("sheet-add-approve-all", "Dodaj: zatwierdź wszystkie", "#/add", [click("prop-approve-all")], "sheet")
    add("add-manual", "Dodaj ręcznie", "#/add/manual")
    # (stage 5, P5.4: one screen on a phone; the rarer fields unfold under "More fields")
    add("add-manual-more", "Dodaj ręcznie, telefon: więcej pól", "#/add/manual",
        [click("pf-more", "#view details[data-pf-more] > summary")], only="phone")
    add("sheet-manual-pick", "Dodaj ręcznie: wybór pudełka", "#/add/manual", [click("manual-pick")], "sheet")
    add("add-series", "Dodaj serię", "#/add/series")
    add("sheet-series-pick", "Dodaj serię: wybór pudełka", "#/add/series", [click("series-pick")], "sheet")
    # --- Recovery
    add("recovery", "Odzysk", "#/recovery")
    # --- Projects
    add("projects", "Projekty", "#/projects")
    add("sheet-project-new", "Projekty: nowy projekt", "#/projects", [click("proj-new")], "sheet")
    pj = ids.get("project")
    if pj:
        add("board", "Projekt: układ tablicy (domyślny)", f"#/project/{pj}")
        add("project", "Projekt: układ klasyczny", f"#/project/{pj}", [click("proj-layout", "#view [data-act=proj-layout][data-v=classic]")])
        add("sheet-project-more", "Projekt: menu ⋯", f"#/project/{pj}", [click("proj-more")], "sheet")
        add("sheet-project-cover", "Projekt: okładka", f"#/project/{pj}", [click("cover-sheet")], "sheet")
        add("sheet-project-link", "Projekt: nowe łącze", f"#/project/{pj}", [click("pw-link-new")], "sheet")
        add("project-pick", "Projekt: zbieranie części", f"#/project/{pj}/pick")
        add("assembly", "Projekt: mapa montażu", f"#/project/{pj}/assembly")
    add("shopping", "Lista zakupów", "#/shopping")
    # --- Assistant, history, settings
    add("assistant", "Asystent", "#/assistant")
    add("sheet-assistant-rateall", "Asystent: oceń wszystkie", "#/assistant", [click("rate-all-ask")], "sheet")
    add("history", "Historia", "#/history")
    add("settings", "Ustawienia: ekran główny", "#/settings")
    for g in ("suppliers", "assistant", "modules", "storage", "data", "look"):
        add(f"settings-{g}", f"Ustawienia: {g}", f"#/settings/{g}")
    add("welcome", "Ekran powitalny", "#/welcome")
    # --- Bench modules (landing screens only)
    add("camera", "Moduł: kamera stołu (ekran startowy)", "#/module/camera")
    add("camera-photos", "Moduł: kamera, zdjęcia", "#/module/camera/photos")
    add("camera-recovery", "Moduł: kamera, odzysk", "#/module/camera/recovery")
    add("camera-settings", "Moduł: kamera, ustawienia", "#/module/camera/settings")
    add("tester", "Moduł: tester układów", "#/module/tester")
    add("battery", "Moduł: tester akumulatorów", "#/module/battery")
    # --- Chat panel (opened only, nothing sent)
    add("chat", "Panel czatu (otwarty)", "#/find", [("click", "chat-toggle", "#chat-fab")], "chat", measure=False)
    add("chat-list", "Panel czatu: lista rozmów", "#/find", [("click", "chat-toggle", "#chat-fab"), ("click", "chat-list", "#chat-panel [data-act=chat-list]")], "chat", measure=False)
    # --- Odd routes
    add("notfound", "Nieznany adres", "#/nie-ma-takiego-ekranu")
    return S


# --------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------
VIEWPORTS = {
    "desktop": {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1},
    "phone": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2},
    "phone360": {"viewport": {"width": 360, "height": 740}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2},
}
SHOT_DIR = {"desktop": "desk", "phone": "phone", "phone360": "phone360"}
SCOPE_ROOT = {"page": "#view", "sheet": "#sheet", "chat": "#chat-panel"}
FAB, TABS = "#chat-fab", "#tabs"
MAX_SHOT_HEIGHT = 6000  # CSS px: a longer page is cut (and the index says so)
FREEZE_CSS = "*{animation:none!important;transition:none!important;caret-color:transparent!important}"


def run_clicks(page, scr, safe_acts, safe_fill, info):
    """Execute the declared steps. Returns False when an opener was not available."""
    for step in scr["steps"]:
        if step[0] == "fill":
            _, selector, text = step
            if selector not in safe_fill:
                raise RuntimeError(f"refusing to type into {selector}")
            cand = page.locator(f"{selector} >> visible=true").first
            if not cand.count():
                info["notes"].append(f"field {selector} not visible in this state")
                info["opener_missing"] = True
                return False
            cand.fill(text)
            time.sleep(0.3)
            continue
        _, act, selector = step
        if act not in safe_acts:
            raise RuntimeError(f"refusing to click {act}")
        el = None
        for one in selector.split("||"):
            cand = page.locator(f"{one} >> visible=true").first
            if cand.count():
                el = cand
                break
        if el is None:
            info["notes"].append(f"opener {selector} not visible in this state")
            info["opener_missing"] = True
            return False
        if el.get_attribute("data-act") not in (act, "card-cat-pick"):
            raise RuntimeError(f"selector {selector} is not {act}")
        el.click(timeout=5000)
        info["clicked"].append(act)
        time.sleep(0.9)
    return True


def settle(page, scope, tries=8):
    """Wait until the content of the scope stops changing (late data, lazy modules)."""
    sel = SCOPE_ROOT[scope]
    last = None
    for _ in range(tries):
        cur = page.evaluate("(s) => (document.querySelector(s)?.innerHTML || '').length", sel)
        if cur == last:
            return
        last = cur
        time.sleep(0.6)


def scope_open(page, scope):
    if scope == "sheet":
        return page.locator("#sheet:not([hidden])").count() > 0
    if scope == "chat":
        return page.locator("#chat-panel:not([hidden])").count() > 0
    return True


def overlap_check(page, scope):
    """Controls under the fixed chat button / bottom bar: at the top of the page and scrolled to its end."""
    arg = {"scope": scope if scope != "chat" else "page", "fab": FAB, "tabs": TABS}
    out = {"top": page.evaluate(OVERLAP_JS, arg)}
    page.evaluate("""() => { window.scrollTo(0, document.documentElement.scrollHeight);
      for (const el of document.querySelectorAll('#sheet *')) { if (el.scrollHeight > el.clientHeight + 4 && /(auto|scroll)/.test(getComputedStyle(el).overflowY)) el.scrollTop = el.scrollHeight; } }""")
    time.sleep(0.4)
    out["bottom"] = page.evaluate(OVERLAP_JS, arg)
    page.evaluate("() => window.scrollTo(0, 0)")
    return out


def take_shot(page, path, vname):
    height = page.evaluate("() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)")
    width = VIEWPORTS[vname]["viewport"]["width"]
    page.evaluate("() => window.scrollTo(0, 0)")
    cut = height > MAX_SHOT_HEIGHT
    if cut:
        page.screenshot(path=str(path), full_page=True, clip={"x": 0, "y": 0, "width": width, "height": MAX_SHOT_HEIGHT})
    else:
        page.screenshot(path=str(path), full_page=True)
    return {"height": height, "cut": cut}


def drive(base, app, plan, viewport_names, want, out_dir, shots_dir, keep_going=True):
    """One pass over plan x viewports. `want` = set of {"inventory", "measure", "shots"}."""
    safe = SAFE_ACTS_HUB2 if app == "hub2" else SAFE_ACTS_HUB
    fills = SAFE_FILL_HUB2 if app == "hub2" else set()
    aborted = []
    results = {}

    def guard(route, request):
        if request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
            aborted.append({"method": request.method, "url": request.url})
            route.abort()
            return
        # The live camera stream would hold the bench camera for nothing.
        if re.search(r"/stream(\?|$)", request.url):
            route.abort()
            return
        route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--disable-gpu", "--disable-lcd-text", "--font-render-hinting=none"])
        for vname in viewport_names:
            opts = VIEWPORTS[vname]
            for scr in plan:
                if scr.get("only") and scr["only"] != vname:
                    continue
                entry = results.setdefault(scr["id"], {"hash": scr["hash"], "title": scr.get("title", ""), "kind": scr.get("kind", "screen"),
                                                       "scope": scr.get("scope", "page"), "steps": [list(s[:3]) for s in scr["steps"]], "viewports": {}})
                # A new context per screen: no fold / layout / chat state leaks from one screen into the next.
                ctx = browser.new_context(service_workers="block", locale="pl-PL", **opts)
                ctx.add_init_script(f"try{{localStorage.setItem('{LANG_KEY}','pl')}}catch(e){{}}")
                ctx.route("**/*", guard)
                page = ctx.new_page()
                errors = []
                page.on("console", lambda m, e=errors: e.append({"type": m.type, "text": m.text[:300]}) if m.type in ("error", "warning") else None)
                page.on("response", lambda r, e=errors: e.append({"type": "http", "text": f"{r.status} {r.url}"[:300]}) if r.status >= 400 else None)
                page.on("pageerror", lambda x, e=errors: e.append({"type": "pageerror", "text": str(x)[:300]}))
                info = {"clicked": [], "notes": []}
                scope = scr.get("scope", "page")
                try:
                    for attempt in range(15):  # the server may restart during a long run
                        try:
                            page.goto(f"{base}/{app}/{scr['hash']}", wait_until="domcontentloaded")
                            break
                        except Exception:
                            if attempt == 14:
                                raise
                            time.sleep(20)
                    wait_rendered(page)
                    page.add_style_tag(content=FREEZE_CSS)
                    ok = run_clicks(page, scr, safe, fills, info) if scr["steps"] else True
                    if ok and scope != "page" and not scope_open(page, scope):
                        time.sleep(1.0)
                        ok = scope_open(page, scope)
                        if not ok:
                            info["notes"].append("window did not open")
                    info["opened"] = bool(ok)
                    if ok:
                        settle(page, scope)
                        info["sheet_kind"] = page.evaluate("() => document.getElementById('sheet')?.dataset.sk || ''") if scope == "sheet" else ""
                        info["final_hash"] = page.evaluate("() => location.hash")
                        info["doc_height"] = page.evaluate("() => document.documentElement.scrollHeight")
                        info["title"] = page.evaluate(
                            "(s) => (document.querySelector(s + ' h1, ' + s + ' h2, ' + s + ' .h2')?.textContent || '').trim()", SCOPE_ROOT[scope])
                        if "inventory" in want:
                            dump = page.evaluate(DUMP_JS, {"scope": "sheet" if scope == "sheet" else "chat" if scope == "chat" else "page", "fab": FAB, "tabs": TABS})
                            if scope == "chat":
                                dump["controls"] = [c for c in dump["controls"] if c["region"] == "chat-host"]
                            info["total"] = len(dump["controls"])
                            info["controls"] = dump["controls"]
                            info["fields"] = dump["fields"]
                            if opts.get("is_mobile"):
                                info["overlap"] = overlap_check(page, scope)
                        if "measure" in want and scr.get("measure", True):
                            info["measure"] = page.evaluate(MEASURE_JS, scope if scope != "chat" else "chat")
                        if "shots" in want and shots_dir is not None:
                            d = shots_dir / SHOT_DIR[vname]
                            d.mkdir(parents=True, exist_ok=True)
                            info["shot"] = f"{SHOT_DIR[vname]}/{scr['id']}.png"
                            info["shot_info"] = take_shot(page, d / f"{scr['id']}.png", vname)
                    elif "shots" in want:
                        info["shot"] = None
                except Exception as exc:  # keep going: one broken screen must not stop the run
                    info["error"] = f"{type(exc).__name__}: {exc}"[:400]
                info["console"] = errors
                entry["viewports"][vname] = info
                m = info.get("measure") or {}
                print(f"{vname:8} {scr['id']:26} opened={info.get('opened')} total={info.get('total', '-'):>4} "
                      f"btn={m.get('buttons', '-')} console={len(errors)} {info.get('error', '')} {'; '.join(info['notes'])}", flush=True)
                ctx.close()
        browser.close()
    return results, aborted


def measure_tables(results, label):
    """Markdown + rows of the measured table."""
    rows = []
    for sid, e in results.items():
        r = {"id": sid, "title": e["title"], "kind": e["kind"], "hash": e["hash"]}
        for v, short in (("desktop", "d"), ("phone", "p"), ("phone360", "s")):
            m = e["viewports"].get(v, {}).get("measure")
            if m:
                r[v] = {k: m[k] for k in ("buttons", "full_size", "bordered", "primary", "icon", "median_height")}
        rows.append(r)
    lines = [f"# Liczby przycisków ({label})", "",
             "Definicja: widoczne `.btn` w obszarze treści (`#view`, a dla okna `#sheet`; menu boczne, górny pasek, dolne zakładki,",
             "przycisk czatu i plakietka „nowy” są poza tym obszarem). Pełnowymiarowy = wysokość >= 40 px; z obwódką = border-width > 0",
             "i kolor obwódki nieprzezroczysty; główny = klasa `pri`. Mediana = mediana wysokości wszystkich takich przycisków.", ""]
    for kind, head in (("screen", "Ekrany"), ("sheet", "Okna (arkusze)")):
        lines += [f"## {head}", "",
                  "| Ekran | Hash | komp: wszystkich | pełnych | z obwódką | głównych | mediana px | tel: wszystkich | pełnych | z obwódką | głównych | mediana px |",
                  "|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
        for r in rows:
            if r["kind"] != kind or not (r.get("desktop") or r.get("phone")):
                continue
            def cells(m):
                return [str(m[k]) for k in ("buttons", "full_size", "bordered", "primary", "median_height")] if m else ["-"] * 5
            lines.append("| " + " | ".join([f"`{r['id']}`", f"`{r['hash']}`"] + cells(r.get("desktop")) + cells(r.get("phone"))) + " |")
        lines.append("")
    return rows, "\n".join(lines)


def shots_index(results, plan, shots_dir, base, app):
    lines = ["# Zrzuty ekranu hub2 (przed zmianą)", "",
             f"Wygenerowane: {time.strftime('%Y-%m-%d %H:%M:%S')}, baza `{base}`, aplikacja `/{app}/`, język PL.",
             "Odtworzenie identycznego zestawu: `python3 scripts/buttons_hub.py --base BASE --out OUT --shots DIR` (te same ekrany i kliknięcia).",
             "Komputer = 1440x900 (katalog `desk/`), telefon = 390x844 dotyk, skala 2 (`phone/`). Każdy ekran w nowym kontekście przeglądarki.",
             "Animacje wyłączone (`animation/transition: none`), żeby zrzuty były porównywalne. Strona dłuższa niż "
             f"{MAX_SHOT_HEIGHT} px jest obcięta (kolumna `ucięty`).", "",
             "| Plik | Ekran | Hash | Kliknięcia (kolejno) | Komp. | Tel. | ucięty |", "|---|---|---|---|---|---|---|"]
    for scr in plan:
        e = results.get(scr["id"])
        if not e:
            continue
        seq = " → ".join(
            f"wpisz „{s[2]}” w `{s[1]}`" if s[0] == "fill" else f"klik `[data-act={s[1]}]` (`{s[2]}`)" for s in scr["steps"]) or "—"
        def mark(v):
            i = e["viewports"].get(v)
            if i is None:
                return "n/d"
            return "tak" if i.get("shot") else "nie otwarto"
        cut = [v for v, i in e["viewports"].items() if i.get("shot_info", {}).get("cut")]
        lines.append(f"| `{scr['id']}.png` | {scr['title']} | `{scr['hash']}` | {seq} | {mark('desktop')} | {mark('phone')} | {', '.join(cut) or '—'} |")
    (shots_dir / "INDEX.md").write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="e.g. http://192.0.2.63:8091 (any base URL, also a local test server)")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--app", choices=["hub", "hub2"], default="hub2", help="frontend: hub2 = the new one (default), hub = the old, frozen one")
    ap.add_argument("--only", nargs="*", help="screen ids to run (default: all)")
    ap.add_argument("--viewport", nargs="*", choices=list(VIEWPORTS), help="viewports (default: desktop phone)")
    ap.add_argument("--inventory", action="store_true", help="dump every control (default when no mode is given)")
    ap.add_argument("--measure", action="store_true", help="count buttons per screen (writes <label>-numbers.json/.md)")
    ap.add_argument("--shots", metavar="DIR", help="full-page screenshots into DIR/desk and DIR/phone + DIR/INDEX.md")
    ap.add_argument("--label", default="measure", help="file stem prefix of the --measure output (before / after)")
    ap.add_argument("--json", help="path of the inventory json (default OUT/buttons_<app>.json)")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    want = set()
    if a.inventory or not (a.measure or a.shots):
        want.add("inventory")
    if a.measure:
        want.add("measure")
    if a.shots:
        want.add("shots")
    if a.app == "hub" and want - {"inventory"}:
        sys.exit("--measure / --shots work for --app hub2 only")
    ids = discover_hub2(base) if a.app == "hub2" else discover_hub(base)
    plan = screens_hub2(ids) if a.app == "hub2" else [dict(s, scope="sheet" if s["sheet"] else "page", kind="sheet" if s["sheet"] else "screen", title=s["id"],
                                                          steps=[("click", act, sel) for act, sel in s["steps"]]) for s in screens_hub(ids)]
    if a.only:
        plan = [s for s in plan if s["id"] in set(a.only)]
    vps = a.viewport or ["desktop", "phone"]
    shots_dir = Path(a.shots) if a.shots else None
    if shots_dir:
        shots_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    results, aborted = drive(base, a.app, plan, vps, want, out_dir, shots_dir)
    meta = {"base": base, "app": a.app, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "viewports": vps, "ids": ids,
            "seconds": round(time.time() - t0), "screens": results, "aborted_writes": aborted}
    if "inventory" in want:
        path = Path(a.json) if a.json else out_dir / f"buttons_{a.app}.json"
        path.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
        print(f"inventory: {path}")
    if "measure" in want:
        rows, md = measure_tables(results, f"{a.label}, {base}/{a.app}/, {meta['date']}")
        (out_dir / f"{a.label}-numbers.json").write_text(json.dumps(
            {"base": base, "app": a.app, "date": meta["date"], "definition": __doc__.split("MEASURE DEFINITION")[1].strip(), "rows": rows,
             "aborted_writes": aborted}, ensure_ascii=False, indent=1))
        (out_dir / f"{a.label}-numbers.md").write_text(md + "\n")
        print(f"measure: {out_dir / (a.label + '-numbers.md')}")
    if shots_dir:
        # Several runs may fill one directory in parallel (one viewport each): every run leaves its piece,
        # the index is rebuilt from all pieces present.
        (shots_dir / f".index-{'-'.join(vps)}.json").write_text(json.dumps(results, ensure_ascii=False))
        merged = {}
        for piece in sorted(shots_dir.glob(".index-*.json")):
            for sid, e in json.loads(piece.read_text()).items():
                m = merged.setdefault(sid, dict(e, viewports={}))
                m["viewports"].update(e["viewports"])
        shots_index(merged, plan, shots_dir, base, a.app)
        print(f"shots: {shots_dir}")
    print(f"aborted writes: {len(aborted)}")
    for x in aborted:
        print("  ABORTED", x)
    return 1 if aborted else 0


if __name__ == "__main__":
    sys.exit(main())
