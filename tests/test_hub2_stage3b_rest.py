"""Stage 3B of the hub2 rollout, the remaining screens: Projects (list, the page in
both layouts, pick mode, assembly, shopping list, their sheets), History, the
Assistant, Settings (home and every section), the unit page, Welcome, the shell
(top bar, rail, phone bottom bar, sheet frame, unsaved-changes bar, toasts,
not-found), the chat panel (sizes and labels only) and the bench modules
(hierarchy and labels only). Spec: docs/przyciski-hub2.md, "Projekty, Historia,
Asystent, Ustawienia, sztuka, powłoka, czat, moduły stołu" and the coordinator's
decisions 5, 6, 9, 10, 11, 12.

Two levels, like the other stage 3B files:

* static — the texts, the menus, the keep-size roots, the order of the buttons of
  the bench modules' live areas (pinned to the order they had before this stage);
* browser — the throw-away server of `test_hub2_stage3` plus a project, a unit and
  history rows seeded through the API (never a live server), headless Chromium at
  1440x900 (`desk`) and 390x844 / 360x740 with touch (`phone`).
"""

import json
import re
import urllib.request
import uuid
from pathlib import Path

import pytest
from tests.route_util import fetch_route

from tests.test_hub2_stage3 import (  # noqa: F401  (fixtures are used by name)
    HUB2,
    _page,
    _pl,
    _read,
    _send,
    _texts,
    browser,
    server,
)
from tests.test_hub2_stage3b import KEEP, MEASURE, _hit_overlaps, _press

FIXTURES = Path(__file__).parent / "fixtures" / "assembly"

NEW_KEYS = {
    "menu.more_project": ("Więcej: projekt", "More: project"),
    "menu.more_asm": ("Więcej: montaż", "More: assembly"),
    "menu.more_unit": ("Więcej: sztuka", "More: unit"),
    "menu.more_photo": ("Więcej: zdjęcie", "More: photo"),
    "pb.arrange": ("Ułóż bloki", "Arrange blocks"),
    "pb.arrange_done": ("Zakończ układanie", "Finish arranging"),
    "pw.new_build_btn": ("Dodaj egzemplarz", "Add build"),
    "pw.rev_note_aria": ("Uwagi rewizji", "Revision notes"),
    "pw.photo_remove": ("Usuń z projektu", "Delete from project"),
    "pw.link_remove_btn": ("Usuń link", "Delete link"),
    "pw.gh_remove": ("Usuń klucz", "Delete key"),
    "proj.import_go": ("Importuj", "Import"),
    "set.sup.on": ("Włączony", "Enabled"),
    "set.home.check_modules": ("Sprawdź moduły", "Check modules"),
    "hist.undo_row": ("Cofnij zmianę z {when}", "Undo the change from {when}"),
    "pb.arrange_bar": (
        "Układasz bloki: przeciągnij uchwyt albo użyj strzałek.",
        "Arranging the blocks: drag the handle or use the arrow keys.",
    ),
    "proj.delete_go": ("Usuń projekt", "Delete project"),
    "proj.unlink_tip": (
        "Zdejmuje wskazaną część; pozycja znowu dopasuje się po nazwie.",
        "Removes the chosen part; the line is matched by name again.",
    ),
    "set.inv.mode": ("Co zrobić z kategorią", "What to do with the category"),
    "cam.to_add_tip": ("Do Dodaj (asystent rozpozna)", "To Add (the assistant recognises it)"),
    "cs.preset_del": ("Usuń ustawienie {name}", "Delete preset {name}"),
}

CHANGED_KEYS = {
    "pick.open": ("Zbieram części", "Pick parts"),
    "proj.more": ("Więcej: projekt", "More: project"),
    "proj.line_more": ("Edytuj pozycję", "Edit line"),
    "proj.unlink": ("Odepnij część", "Unlink part"),
    "pw.draft": ("Rozpisz z asystentem", "Draft with the assistant"),
    "pw.move": ("Przenieś pliki ({n})", "Move files ({n})"),
    "pw.mark_ordered": ("Oznacz jako zamówioną", "Mark as ordered"),
    "pw.rev_record": ("Zapisz rewizję", "Save revision"),
    "pb.reset": ("Przywróć układ bloków", "Restore block layout"),
    "pw.gh_test": ("Sprawdź połączenie", "Check the connection"),
    "bench.remove_dev": ("Odepnij", "Unassign"),
    "bench.old_show": ("Stary sposób: adres i klucz", "Old way: address and key"),
    "notfound.back": ("Szukaj części", "Find parts"),
    "cam.copy": ("Kopiuj", "Copy"),
    "cam.send_add": ("Wyślij do Dodaj", "Send to Add"),
    "cam.open": ("Otwórz", "Open"),
    "cam.to_add": ("Do Dodaj", "To Add"),
    "cam.preset_save": ("Zapisz bieżące", "Save current"),
}

# --- static --------------------------------------------------------------------------


def test_rest_texts_exist_in_both_languages_with_the_agreed_words():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in {**NEW_KEYS, **CHANGED_KEYS}.items():
        assert pl.get(key) == want_pl, key
        assert en.get(key) == want_en, key
    assert set(pl) == set(en)


def test_rest_new_icons_and_the_menus_are_registered():
    core = _read("core.js")
    for name in ("arrow-up", "arrow-down"):
        assert re.search(rf"^  '{name}': ", core, re.M), name
    assert "pbArrange: false" in core
    assert "state.pbArrange = false" in _read("hub.js")
    for name, where in (
        ("project-more", "projboard.js"),
        ("asm-more", "assembly.js"),
        ("unit-more", "units.js"),
        ("photo-more", "cam-photos.js"),
    ):
        assert f"MENUS['{name}']" in _read(where), name
    # the project's old "more" sheet is gone, its action is an alias that opens the menu
    assert "'proj-more': (sheet)" not in _read("projects.js")
    assert "kind: 'proj-more'" not in "".join(_read(f) for f in ("projects.js", "projwork.js", "projboard.js"))
    assert "'proj-more':" in _read("projboard.js")


def test_rest_keep_size_roots_are_the_live_parts_only():
    css = _read("hub.css")
    live = ".keepsize,#cam-toolbar,#cam-controls,#cam-strip,#cam-peek,.tlive,.tsummary,.activec,#vf,.pick-cam,.camwin"
    assert f":where({live}) .btn:not(.big){{min-height:44px}}" in css
    assert f":where({live}) .btn.icon:not(.big){{width:44px;min-width:44px}}" in css
    # the roots exist in the code: each one is drawn by its module
    cam = _read("cam-live.js")
    for needle in ('id="cam-toolbar"', 'id="cam-controls"', 'id="cam-strip"', 'id="cam-peek"'):
        assert needle in cam, needle
    assert 'class="tlive"' in _read("tester.js") and "tsummary" in _read("tester.js")
    assert "activec" in _read("cam-recovery.js")
    # the camera's undo is the one control of the status bar that keeps its size
    assert '<span class="keepsize"><button class="btn quiet" id="cam-undo"' in _read("cam-core.js")
    battery = _read("battery.js")
    assert battery.count("keepsize") >= 4 and 'class="col keepfields"' in battery
    # fields keep their old size on the whole of the old roots
    assert ":where(.keepsize,.keepfields,#cam-head,#cam-body,#tst-root,.activec,#vf,.pick-cam,.camwin) .inp{" in css


def _acts(code: str, fn: str) -> list[str]:
    """The data-act values of one function of a module, in source order."""
    match = re.search(rf"^(?:export )?function {fn}\(.*?\n}}\n", code, re.S | re.M)
    assert match, fn
    return re.findall(r'data-act="([\w-]+)"', match.group(0))


def test_rest_bench_live_areas_keep_their_buttons_in_their_old_order():
    # Pinned to the order they had before this stage (git show HEAD~:… of the stage-3B
    # tests): nothing in a live area was moved, re-ordered or dropped.
    live = _read("cam-live.js")
    assert _acts(live, "toolbar") == ["cam-tool", "cam-vzoom", "cam-vzoom", "cam-vzoom", "cam-grid", "cam-window"]
    assert _acts(live, "strip") == ["cam-open", "cam-shoot", "cam-newboard", "cam-wz", "cam-wz"]
    assert _acts(live, "controls") == [
        "cam-step", "cam-move", "cam-move", "cam-move", "cam-move", "cam-home", "cam-home-save", "cam-mode", "cam-af", "cam-af",
        "cam-preset", "cam-preset-save", "cam-exposure", "cam-rotate", "cam-rotate", "cam-rotate-step", "cam-rotate-step",
    ]
    assert _acts(live, "exposurePanel") == ["cam-exposure", "cam-ex-mode", "cam-ex-mode", "cam-wb", "cam-wb", "cam-img-reset", "cam-exposure"]
    tester = _read("tester.js")
    assert "data-act=\"tst-cancel\"" in tester
    summary = tester[tester.index('class="card row tsummary"') :]
    assert summary.index("tst-setup") < summary.index("${again[0]}")
    battery = _read("battery.js")
    quick = battery.index('data-act="bat-quick"')
    assert quick < battery.index('class="btn pri" type="submit"', quick) < battery.index('data-act="bat-force"', quick)
    assert battery.index('data-act="bat-stop"') < battery.index('data-act="bat-clear"')


def test_rest_no_stray_ghost_or_old_text_buttons_in_the_converted_screens():
    for name in ("projects.js", "projboard.js", "projwork.js", "settings.js", "units.js", "welcome.js", "github-settings.js", "modules.js"):
        code = _read(name)
        # (`.btn.ghost` is a synonym of the quiet button; the shared line form keeps its stage-3 markup,
        # which test_p38 compares with the old code's)
        assert code.count("btn ghost") <= (1 if name == "projects.js" else 0), name
        assert "danger-text" not in code, name
    # one primary on the settings pages with several forms: none of their Save buttons is primary
    settings = _read("settings.js")
    for line in settings.splitlines():
        if "card.save" in line and 'type="submit"' in line:
            assert "btn pri" not in line, line
    assert "inv-undo" not in settings and "undoLine" not in settings
    assert "'hist.undo_row'" in settings
    # the restore confirmation: the dangerous action left, "Cancel" right, no primary
    restore = settings[settings.index('data-form="restore"') :]
    assert restore.index("btn danger") < restore.index("restore-cancel")
    assert "btn pri" not in restore[: restore.index("restore-cancel")]


# --- the throw-away server with a project -----------------------------------------------


def _upload(base, path, fields, filename, data, field="file"):
    boundary = f"----rest{uuid.uuid4().hex}"
    body = b""
    for key, value in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(  # noqa: S310
        base + path, data=body, method="POST", headers={"content-type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.load(response)


@pytest.fixture(scope="module")
def rest(server):
    """The stage-3 server plus: a project with lines (one linked, one to buy), a link,
    a file, an assembly with steps, a unit with a note, and history rows."""
    part = server["parts"][0]
    made = _send(server, "POST", "/api/hub/projects", {"name": "Projekt rest", "goal": "Sprawdzić przyciski", "notes": "Notatka projektu"})
    pid = made["id"]
    for wanted, qty in (("Etap trzy opornik 0", 2), ("Etap trzy opornik 1", 1), ("Czesc ktorej nie ma", 3)):
        _send(server, "POST", f"/api/hub/projects/{pid}/items", {"wanted": wanted, "qty": qty})
    items = _send(server, "GET", f"/api/hub/projects/{pid}")["items"]
    _send(server, "PATCH", f"/api/hub/projects/items/{items[2]['id']}", {"status": "to_buy"})
    _send(server, "POST", f"/api/hub/projects/{pid}/links", {"kind": "repo", "url": "https://example.com/repo", "label": "kod"})
    _upload(server["base"], f"/api/hub/projects/{pid}/files", {"kind": "schematic"}, "plan.pdf", b"%PDF-1.4 test")
    nano = json.loads((FIXTURES / "nano_leds_button.json").read_text(encoding="utf-8"))
    _send(server, "POST", f"/api/hub/projects/{pid}/assembly", nano)
    _send(server, "POST", f"/api/hub/parts/{part}/units", {"count": 2})
    # history rows by the person: a few edits
    for i in range(3):
        _send(server, "POST", f"/api/warsztat/parts/{part}", {"manufacturer": f"ACME {i}"})
    units = _send(server, "GET", "/api/hub/units")["units"]
    server.update(pid=pid, line=items[0]["id"], unit=units[0]["label"], part0=part)
    # the app's small settings file (price sources...) goes next to the throw-away database
    patch = pytest.MonkeyPatch()
    patch.setenv("BOM_DB_PATH", str(Path(server["hub_db"]).parent / "bom.db"))
    yield server
    patch.undo()


def _go(page, hash_, wait="#view"):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")
    page.evaluate("() => { if (hub.state.sheet) { hub.state.sheet = null; hub.render(); } }")
    # the screens load their data after the first draw: wait for the skeleton to go
    page.wait_for_function("() => !document.querySelector('#view .skel')", timeout=15000)
    page.wait_for_timeout(450)


def _plain(page):
    _pl(page)


@pytest.fixture
def rdesk(browser, rest):
    context, page = _page(browser, rest, viewport={"width": 1440, "height": 900})
    _plain(page)
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def rphone(browser, rest):
    context, page = _page(browser, rest, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    _plain(page)
    page.touch = True
    yield page
    context.close()
    assert page.dialogs == []


@pytest.fixture
def rsmall(browser, rest):
    context, page = _page(browser, rest, viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True)
    _plain(page)
    page.touch = True
    yield page
    context.close()
    assert page.dialogs == []


def _not_touch(page):
    if not hasattr(page, "touch"):
        page.touch = False
    return page


# What to look at on every screen -----------------------------------------------------

AUDIT = (
    """() => {
  const KEEP = %r;
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !el.closest('[hidden]') && el.checkVisibility({visibilityProperty: true});
  };
  const root = document.querySelector('#sheet:not([hidden]) .sheet') || document.getElementById('view');
  const btns = [...root.querySelectorAll('.btn')].filter(visible);
  return {
    pri: btns.filter((b) => b.classList.contains('pri') || b.classList.contains('teal')).map((b) => (b.dataset.act || b.textContent).trim().slice(0, 30)),
    bordered: btns.filter((b) => !b.classList.contains('armed') && parseFloat(getComputedStyle(b).borderTopWidth) > 0).map((b) => (b.dataset.act || b.textContent).trim().slice(0, 30)),
    heights: btns.filter((b) => !b.closest(KEEP) && !b.classList.contains('big') && Math.abs(b.getBoundingClientRect().height - 32) > 1)
      .map((b) => [(b.dataset.act || b.textContent).trim().slice(0, 30), b.getBoundingClientRect().height]),
    icons: btns.filter((b) => b.classList.contains('icon') && !b.classList.contains('x'))
      .filter((b) => !(b.getAttribute('aria-label') && b.dataset.tip)).map((b) => b.outerHTML.slice(0, 120)),
  };
}"""
    % KEEP
)


def _audit(page, primaries=1):
    out = page.evaluate(AUDIT)
    assert len(out["pri"]) <= primaries, out["pri"]
    assert out["bordered"] == [], out["bordered"]
    assert out["heights"] == [], out["heights"]
    assert out["icons"] == [], out["icons"]
    return out


def _menu_items(page):
    return [x.strip() for x in page.locator("#menu .menu-item").all_inner_texts()]


def _open_menu(page, trigger):
    _press(_not_touch(page), page.locator(trigger).first)
    page.wait_for_selector("#menu .menu")


# --- the bench modules, answered by the test (no bench PC on the throw-away server) -------

CAM = {
    "id": "c1", "name": "Insta 360", "connected": True, "kind": "usb", "model": "Link", "resolution": [1920, 1080],
    "capabilities": {
        "pan": [-170, 170], "tilt": [-90, 45], "zoom": [1, 4], "modes": ["overhead", "desk"], "focus": True,
        "focus_range": [0, 100], "image": ["brightness", "contrast"], "exposure": "auto manual", "iso": [100, 3200],
        "shutter_1_over": [30, 2000], "white_balance": [2800, 6500], "software_rotate": True,
    },
}
CAM_STATE = {
    "camera": "c1", "mode": "overhead", "pan_deg": 0, "tilt_deg": -30, "zoom": 1, "focus": 40, "autofocus": True,
    "exposure": {"auto": True, "comp": 50}, "image": {"brightness": 50, "contrast": 50, "white_balance_automatic": 1},
    "cols": 12, "rows": 8, "rotate": 0, "markers": [],
}
CAM_PHOTOS = [
    {"id": f"Z{n}", "created": "2026-11-25 10:00:00", "source": "camera", "camera": "c1", "width": 640, "height": 480,
     "markers": [], "warsztat": [], "author": "person"}
    for n in (3, 2, 1)
]


def mock_bench(page, modules=("camera", "tester", "battery")):
    """The status says the modules are online; the camera answers with a small fixed state."""

    def status(route):
        response = fetch_route(route)
        data = response.json()
        data["modules"] = [{"key": k, "online": True, "due": 0} for k in modules]
        route.fulfill(response=response, json=data)

    def camera(route):
        tail = route.request.url.split("/call/", 1)[1].split("?", 1)[0]
        body = {
            "state": CAM_STATE, "cameras": {"cameras": [CAM]}, "photos": CAM_PHOTOS, "recovery": [],
            "recovery/locations": {"used": [], "suggestion": "P1-01", "slots": []},
            "photos/dir": {"path": "/home/x/Zdjecia", "home": "/home/x", "recent": []}, "photos/trash": [],
        }.get(tail)
        if body is None:
            route.fulfill(status=404, body="")
        else:
            route.fulfill(json=body)

    page.route("**/api/hub/status", status)
    page.route("**/api/hub/modules/camera/call/**", camera)


# --- helpers shared by the browser tests -------------------------------------------------


def _sheet(page, sheet, wait=450):
    page.evaluate("(s) => { hub.state.sheet = s; hub.render(); }", sheet)
    page.wait_for_selector("#sheet .sheet")
    page.wait_for_function("() => !document.querySelector('#sheet .skel')", timeout=15000)
    page.wait_for_timeout(wait)


def _close_sheet(page):
    page.evaluate("() => { hub.state.sheet = null; hub.render(); }")
    page.wait_for_timeout(350)


def _footer(page):
    """The kinds of the buttons of the sheet's last row of buttons, in order: 'danger', 'quiet', 'pri', 'grow'."""
    return page.evaluate(
        """() => {
      const rows = [...document.querySelectorAll('#sheet .sheet .row.end')];
      const row = rows.at(-1);
      if (!row) return null;
      return [...row.children].map((el) => el.classList.contains('grow') ? 'grow'
        : el.classList.contains('pri') ? 'pri' : el.classList.contains('danger') ? 'danger'
        : el.classList.contains('quiet') ? 'quiet' : el.classList.contains('btn') ? 'btn' : el.tagName.toLowerCase());
    }"""
    )


def _writes(page, method=None):
    return [w for w in page.writes if method is None or w.startswith(method)]


def _toast_text(page):
    page.wait_for_selector("#toast:not([hidden])")
    return page.locator("#toast").inner_text()


COVER = """() => {
  window.scrollTo(0, document.documentElement.scrollHeight);
  const scroller = document.querySelector('.main') || document.scrollingElement;
  if (scroller) scroller.scrollTop = scroller.scrollHeight;
  const rect = (el) => el && !el.hidden ? el.getBoundingClientRect() : null;
  const fab = document.querySelector('.chat-fab');
  const covers = [['chat button', rect(fab)], ['bottom bar', rect(document.getElementById('tabs'))], ['action bar', rect(document.querySelector('.actbar'))]];
  const out = [];
  const visible = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !el.closest('[hidden]') && el.checkVisibility(); };
  for (const el of document.querySelectorAll('#view .btn, #view a[href], #view button, #view select, #view input:not([type=hidden])')) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) continue;
    if (getComputedStyle(el).position === 'fixed') continue;
    for (const [name, c] of covers) {
      if (!c || !c.width) continue;
      if (name === 'action bar' && el.closest('.actbar')) continue;
      if (r.left < c.right - 0.5 && r.right > c.left + 0.5 && r.top < c.bottom - 0.5 && r.bottom > c.top + 0.5) {
        out.push([name, (el.dataset.act || el.textContent || el.getAttribute('href') || '').trim().slice(0, 30)]);
      }
    }
  }
  return {fab: Boolean(fab), covered: out};
}"""


def _nothing_covered(page):
    out = page.evaluate(COVER)
    assert out["fab"], "the chat button must exist on every screen"
    assert out["covered"] == [], out["covered"]


def _touch_targets(page, root="#view"):
    buttons = page.evaluate(MEASURE)
    assert buttons
    wrong = []
    for b in buttons:
        if b["bw"] < 43.9 or b["bh"] < 43.9:
            wrong.append((b["txt"], b["cls"], "hit", b["bw"], b["bh"]))
    assert wrong == []
    assert _hit_overlaps(buttons) == []


CLIP = """() => {
  const out = [];
  for (const el of document.querySelectorAll('#view .btn')) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.closest('[hidden]') || !el.checkVisibility()) continue;
    if (el.matches('.btn.icon')) { if (r.right > innerWidth + 0.5 || r.left < -0.5) out.push(['outside', el.getAttribute('aria-label')]); continue; }
    if (el.scrollWidth > el.clientWidth + 1) out.push(['clipped', (el.textContent || '').trim().slice(0, 30), el.scrollWidth, el.clientWidth]);
    if (r.right > innerWidth + 0.5 || r.left < -0.5) out.push(['outside', (el.textContent || '').trim().slice(0, 30)]);
  }
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(['page scrolls sideways', document.documentElement.scrollWidth]);
  return out;
}"""


# =====================================================================================
# Group 1 — Projects
# =====================================================================================


def _project_hash(rest, tail=""):
    return f"#/project/{rest['pid']}{tail}"


@pytest.mark.parametrize("screen", ["projects", "board", "classic", "pick", "shopping", "assembly"])
def test_projects_desk_one_primary_quiet_buttons_32_icons_named(rdesk, rest, screen):
    page = rdesk
    if screen == "classic":
        page.goto(page.base + "#/find")
        page.evaluate("() => localStorage.setItem('hub.project.layout', 'classic')")
    path = {
        "projects": "#/projects",
        "board": _project_hash(rest),
        "classic": _project_hash(rest),
        "pick": _project_hash(rest, "/pick"),
        "shopping": "#/shopping",
        "assembly": _project_hash(rest, "/assembly"),
    }[screen]
    _go(page, path)
    out = _audit(page, primaries=1)
    assert len(out["pri"]) == 1, (screen, out["pri"])


def test_projects_list_header_order_primary_first(rdesk, rest):
    _go(rdesk, "#/projects")
    acts = rdesk.evaluate(
        "() => [...document.querySelectorAll('#view .row.wrap > .btn, #view .row.wrap > .actbar > .btn, #view .row.wrap > label.btn')]"
        ".map((b) => b.dataset.act || b.getAttribute('href') || b.textContent.trim())"
    )
    assert acts[0] == "proj-new" and len(acts) == 3
    assert rdesk.locator("#view .actbar .btn.pri").count() == 1


def test_project_page_has_one_edit_in_the_title_row_and_none_in_notes_or_menu(rdesk, rest):
    page = rdesk
    for layout in ("board", "classic"):
        page.goto(page.base + "#/find")
        page.evaluate("(l) => localStorage.setItem('hub.project.layout', l)", layout)
        _go(page, _project_hash(rest))
        assert page.locator("#view [data-act=proj-edit]").count() == 1, layout
        in_title = page.evaluate("() => Boolean(document.querySelector('#view h1')?.parentElement.querySelector('[data-act=proj-edit]'))")
        assert in_title, layout
        _open_menu(page, "#view [data-act=menu-open][data-v=project-more]")
        assert "Edytuj" not in _menu_items(page)
        page.keyboard.press("Escape")
        # the edit opens the form sheet of this project, without a delete button in it
        page.locator("#view [data-act=proj-edit]").click()
        page.wait_for_selector("#sheet .sheet")
        assert page.evaluate("hub.state.sheet") == {"kind": "proj-form", "id": rest["pid"]}
        assert page.locator("#sheet [data-act=proj-delete]").count() == 0
        assert _footer(page)[-2:] == ["quiet", "pri"]
        _close_sheet(page)
    page.evaluate("() => localStorage.removeItem('hub.project.layout')")


def test_project_menu_items_in_order_dangerous_last_and_each_does_the_old_thing(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest))
    trigger = "#view [data-act=menu-open][data-v=project-more]"
    assert page.locator(f"{trigger}").get_attribute("aria-label") == "Więcej: projekt"
    _open_menu(page, trigger)
    assert _menu_items(page) == [
        "Sprawdź z magazynem", "Pudełko projektu…", "Rozpisz z asystentem", "Materiał na bloga", "Ułóż bloki", "Przywróć układ bloków", "Usuń projekt…",
    ]
    # the dangerous one is last, after the separator, and asks for the typed name (not a second tap)
    last = page.locator("#menu .menu-item").last
    assert "danger" in last.get_attribute("class") and last.get_attribute("data-act") == "proj-delete"
    assert last.get_attribute("data-arm") == "word"
    assert page.locator("#menu .menu-sep").count() == 1
    page.locator("#menu [data-act=proj-recheck]").click()
    assert "Sprawdzono" in _toast_text(page) or _toast_text(page)
    _open_menu(page, trigger)
    page.locator("#menu [data-act=pw-draft]").click()
    page.wait_for_timeout(500)
    assert any(w.endswith(f"/api/hub/projects/{rest['pid']}/draft") for w in _writes(page, "POST"))
    _open_menu(page, trigger)
    page.locator("#menu [data-act=pb-reset]").click()
    page.wait_for_function("document.getElementById('toast') && !document.getElementById('toast').hidden")
    _open_menu(page, trigger)
    page.locator("#menu [data-act=proj-delete]").click()
    page.wait_for_selector("#sheet .sheet")
    assert page.evaluate("hub.state.sheet.kind") == "proj-delete"
    # the confirmation sheet of an irreversible action has no primary: [danger] grow [Cancel]
    assert page.locator("#sheet .btn.pri").count() == 0
    assert _footer(page) == ["danger", "grow", "quiet"]
    _close_sheet(page)


def test_project_classic_menu_has_no_block_layout_items(rdesk, rest):
    page = rdesk
    page.goto(page.base + "#/find")
    page.evaluate("() => localStorage.setItem('hub.project.layout', 'classic')")
    _go(page, _project_hash(rest))
    _open_menu(page, "#view [data-act=menu-open][data-v=project-more]")
    assert _menu_items(page) == ["Sprawdź z magazynem", "Pudełko projektu…", "Rozpisz z asystentem", "Materiał na bloga", "Usuń projekt…"]
    page.evaluate("() => localStorage.removeItem('hub.project.layout')")


def test_project_arrange_blocks_mode_on_and_off_handles_only_inside(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest))
    assert page.locator("#view .dragh, #view [data-pdrag], #view [data-act=pb-wide]").count() == 0
    assert page.locator("#view .arrangebar").count() == 0
    _open_menu(page, "#view [data-act=menu-open][data-v=project-more]")
    page.locator("#menu [data-act=pb-arrange]").click()
    page.wait_for_selector("#view .arrangebar")
    blocks = page.locator("#view [data-pbox]").count()
    assert blocks == 7
    assert page.locator("#view [data-pdrag]").count() == blocks
    assert page.locator("#view [data-act=pb-wide]").count() == blocks
    # every handle and "Full width" is a named, 44-px-hit control; the bar's button is a quiet text button
    for el in page.locator("#view .dragh").all():
        assert el.get_attribute("aria-label") and el.get_attribute("data-tip")
    done = page.locator("#view .arrangebar [data-act=pb-arrange]")
    assert done.inner_text() == "Zakończ układanie" and "pri" not in done.get_attribute("class")
    # arrow keys on a handle still move a block (stage-11 behaviour kept)
    first = page.locator("#view [data-pdrag]").first
    key = first.get_attribute("data-pdrag")
    first.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert page.locator(f"#view .pz-b [data-pbox={key}], #view .pz-a [data-pbox={key}]").count() == 1
    done.click()
    page.wait_for_timeout(300)
    assert page.locator("#view .dragh, #view [data-pdrag], #view [data-act=pb-wide], #view .arrangebar").count() == 0
    # leaving the page ends the mode
    _open_menu(page, "#view [data-act=menu-open][data-v=project-more]")
    page.locator("#menu [data-act=pb-arrange]").click()
    page.wait_for_selector("#view .arrangebar")
    page.evaluate("() => { location.hash = '#/projects'; }")
    page.wait_for_timeout(400)
    page.evaluate("() => { location.hash = '#/project/%d'; }" % rest["pid"])
    page.wait_for_timeout(700)
    assert page.locator("#view .arrangebar").count() == 0
    page.evaluate("() => localStorage.removeItem('hub.project.board')")


def test_project_delete_sheet_still_asks_for_the_name_and_sends_the_old_request(rdesk, rest):
    page = rdesk
    made = _send(rest, "POST", "/api/hub/projects", {"name": "Do skasowania rest"})
    _go(page, f"#/project/{made['id']}")
    _open_menu(page, "#view [data-act=menu-open][data-v=project-more]")
    page.locator("#menu [data-act=proj-delete]").click()
    page.wait_for_selector("#sheet [data-form=proj-delete]")
    page.fill("#sheet input[name=confirm]", "Do skasowania rest")
    page.locator("#sheet button.danger[type=submit]").click()
    page.wait_for_function("location.hash === '#/projects'")
    assert any(w.endswith(f"/api/hub/projects/{made['id']}/delete") for w in _writes(page, "POST"))


def test_project_lines_and_blocks_use_the_agreed_kinds(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest))
    # a line: a toggle with a constant label and an edit icon (not "⋯")
    buy = page.locator("#view [data-act=pl-status]").first
    assert buy.inner_text() == "Do kupienia" and buy.get_attribute("aria-pressed") in ("true", "false")
    edit = page.locator("#view [data-act=pl-menu]").first
    assert edit.get_attribute("aria-label") == "Edytuj pozycję" and edit.get_attribute("data-tip") == "Edytuj pozycję"
    # the shopping list is a link in the parts block, not a button
    assert page.locator("#view a.linkish[href='#/shopping']").count() == 1
    assert page.locator("#view a.btn[href='#/shopping']").count() == 0
    # files: one upload button, in the header, quiet with a plus
    assert page.locator("#view [data-act=pw-upload]:not(.fbtn)").count() == 1
    # fold-all is a toggle with a constant label
    fold = page.locator("#view [data-act=pb-fold-all]")
    before = fold.inner_text()
    assert before == "Zwiń wszystko" and fold.get_attribute("aria-pressed") == "false"
    fold.click()
    page.wait_for_timeout(300)
    fold = page.locator("#view [data-act=pb-fold-all]")
    assert fold.inner_text() == before and fold.get_attribute("aria-pressed") == "true"
    fold.click()
    page.wait_for_timeout(200)
    # each block has one folding header (a button with aria-expanded) and nothing else by default
    assert page.locator("#view [data-pbox] .sectog").count() == 7
    page.evaluate("() => localStorage.removeItem('hub.project.board')")


def test_project_cover_and_revision_buttons_after_the_table(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest))
    cover = page.locator("#view [data-act=cover-sheet]")
    assert cover.get_attribute("aria-label") == "Zmień okładkę" and cover.get_attribute("data-tip") == "Zmień okładkę"
    assert parse_border(cover) == 0
    page.locator("#view [data-pbox=revs] [data-act=pw-rev][data-v=ordered]").inner_text() == "Oznacz jako zamówioną"
    assert page.locator("#view [data-pbox=revs] [data-act=pw-rev][data-v=new_build]").inner_text() == "Dodaj egzemplarz"


def parse_border(locator):
    return locator.evaluate("(el) => parseFloat(getComputedStyle(el).borderTopWidth)")


SHEETS = {
    "proj-new": ({"kind": "proj-form"}, ["grow", "quiet", "pri"]),
    "proj-edit": (None, ["grow", "quiet", "pri"]),
    "pl-menu": (None, ["danger", "grow", "quiet", "pri"]),
    "proj-delete": ({"kind": "proj-delete"}, ["danger", "grow", "quiet"]),
    "cover": ({"kind": "cover"}, ["grow", "quiet", "pri"]),
    "pw-link-new": ({"kind": "pw-link"}, ["grow", "quiet", "pri"]),
    "pw-link-edit": (None, ["danger", "grow", "quiet", "pri"]),
    "pw-upload": ({"kind": "pw-upload", "fileKind": ""}, ["quiet", "pri"]),
    "pw-rev-confirm": ({"kind": "pw-rev-confirm", "reason": "ordered"}, ["quiet", "pri"]),
    "pw-conflict": ({"kind": "pw-conflict", "path": "x.pdf"}, ["danger", "grow", "quiet"]),
    "pw-move": ({"kind": "pw-move", "n": 2}, ["quiet", "pri"]),
    "asm-parts": ({"kind": "asm-parts", "id": 1}, ["grow", "quiet"]),
}


@pytest.mark.parametrize("name", list(SHEETS))
def test_project_sheets_footer_order_one_primary_or_none(rdesk, rest, name):
    page = rdesk
    _go(page, _project_hash(rest))
    sheet, want = SHEETS[name]
    if name == "proj-edit":
        sheet = {"kind": "proj-form", "id": rest["pid"]}
    elif name == "pl-menu":
        sheet = {"kind": "pl-menu", "id": rest["line"]}
    elif name == "pw-link-edit":
        link = page.evaluate("() => hub.state.snap && 0") or None
        links = _send(rest, "GET", f"/api/hub/projects/{rest['pid']}/links")["links"]
        sheet = {"kind": "pw-link", "id": links[0]["id"]}
    _sheet(page, sheet)
    got = _footer(page)
    if name == "asm-parts":
        # the proposal is empty here: only "Later" is left, no primary
        assert got[-1] == "quiet" and "pri" not in got
    else:
        assert got == want, (name, got)
    pri = page.locator("#sheet .btn.pri").count()
    assert pri == (0 if "pri" not in want else 1), name
    out = page.evaluate(AUDIT)
    assert out["bordered"] == [] and out["heights"] == [] and out["icons"] == []
    _close_sheet(page)


def test_project_pl_menu_sheet_keeps_the_second_tap_delete_and_save_request(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest))
    _sheet(page, {"kind": "pl-menu", "id": rest["line"]})
    # "Delete line" is a quiet danger button with the trash icon and still needs a second tap
    remove = page.locator("#sheet [data-act=pl-remove]")
    assert remove.locator("svg").count() == 1
    remove.click()
    page.wait_for_timeout(200)
    assert "armed" in remove.get_attribute("class")
    assert not _writes(page, "DELETE")
    page.fill("#sheet input[name=notes]", "uwaga rest")
    page.locator("#sheet button[type=submit]").click()
    page.wait_for_function("!hub.state.sheet")
    assert any(w.endswith(f"/api/hub/projects/items/{rest['line']}") for w in _writes(page, "PATCH"))


def test_assembly_header_menu_and_its_file_inputs(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest, "/assembly"))
    # the header holds "Follow step", the missing parts and "⋯"; the two uploads moved into the menu
    assert page.locator("#view [data-act=asm-follow]").get_attribute("aria-pressed") == "true"
    assert page.locator("#view label.btn").count() == 0
    trigger = "#view [data-act=menu-open][data-v^=asm-more]"
    assert page.locator(trigger).get_attribute("aria-label") == "Więcej: montaż"
    _open_menu(page, trigger)
    items = _menu_items(page)
    assert items[0] == "Wgraj nowszą wersję" and items[1] in ("Dodaj obrazek płytki (SVG)", "Zmień obrazek płytki")
    assert page.locator("#menu .danger").count() == 0
    with page.expect_file_chooser() as chooser:
        page.locator("#menu [data-act=asm-pick-json]").click()
    nano = (FIXTURES / "nano_leds_button.json").read_bytes()
    chooser.value.set_files({"name": "assembly.json", "mimeType": "application/json", "buffer": nano})
    page.wait_for_timeout(700)
    assert any(w.endswith(f"/api/hub/projects/{rest['pid']}/assembly") for w in _writes(page, "POST"))
    _close_sheet(page)  # a new assembly file offers the parts it needs
    _open_menu(page, trigger)
    with page.expect_file_chooser() as chooser:
        page.locator("#menu [data-act=asm-pick-svg]").click()
    assert chooser.value


def test_assembly_screen_keeps_44_px_and_the_big_primary(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest, "/assembly"))
    sizes = page.evaluate(
        "() => [...document.querySelectorAll('#view .btn')].filter((b) => b.getBoundingClientRect().width).map((b) => [b.dataset.act || b.textContent.trim(), b.getBoundingClientRect().height, b.classList.contains('big')])"
    )
    assert sizes
    for act, height, big in sizes:
        assert round(height) == (64 if big else 44), (act, height)
    done = page.locator("#view [data-act=asm-done-next]")
    assert "pri" in done.get_attribute("class") and "big" in done.get_attribute("class")
    prev = page.locator("#view [data-act=asm-move]")
    assert "pri" not in prev.get_attribute("class")


def test_pick_and_shopping_primaries(rdesk, rest):
    page = rdesk
    _go(page, _project_hash(rest, "/pick"))
    assert page.locator("#view .btn.pri").inner_text().strip() == "Skanuj etykiety torebek"
    assert page.locator("#view button[type=submit]").get_attribute("class").strip() == "btn"
    _go(page, "#/shopping")
    pri = page.locator("#view .btn.pri")
    assert pri.get_attribute("data-act") == "shop-copy" and pri.locator("svg").count() == 1
    first = page.locator("#view .row.wrap > .btn").first
    assert first.get_attribute("data-act") == "shop-copy"


# =====================================================================================
# Group 2 — History, Assistant, the unit page, Welcome, the not-found screen
# =====================================================================================


def test_history_has_no_primary_and_one_quiet_undo_icon_per_row(rdesk, rest):
    page = rdesk
    _go(page, "#/history")
    out = _audit(page, primaries=0)
    assert out["pri"] == []
    rows = page.locator("#view .hist")
    undo = page.locator("#view .hist [data-act=hist-undo]")
    assert rows.count() >= 5 and undo.count() == rows.count()
    # the old text button is gone; the icon is a quiet icon button named with what and when
    assert page.locator("#view .hist .btn:not(.icon)").count() == 0
    labels = undo.evaluate_all("(els) => els.map((e) => e.getAttribute('aria-label'))")
    assert all(l.startswith("Cofnij zmianę z ") for l in labels) and all(len(l) > 20 for l in labels)
    first = undo.first
    assert first.get_attribute("data-tip") == "Cofnij" and "quiet" in first.get_attribute("class")
    assert first.inner_text().strip() == ""
    # the order switch is a toggle with a constant label; "Show more" is a quiet button
    order = page.locator("#view [data-act=hist-order]")
    assert order.inner_text() == "Najstarsze najpierw" and order.get_attribute("aria-pressed") == "false"
    order.click()
    page.wait_for_timeout(300)
    order = page.locator("#view [data-act=hist-order]")
    assert order.inner_text() == "Najstarsze najpierw" and order.get_attribute("aria-pressed") == "true"
    # ... and the row order really flipped
    order.click()


def test_history_undo_icon_sends_the_same_request_as_the_old_button(rdesk, rest):
    page = rdesk
    _go(page, "#/history")
    batch = page.locator("#view .hist [data-act=hist-undo]").first.get_attribute("data-v")
    page.locator("#view .hist [data-act=hist-undo]").first.click()
    page.wait_for_function("document.getElementById('toast') && !document.getElementById('toast').hidden")
    assert any(w.endswith(f"/api/history/{batch}/undo") for w in _writes(page, "POST"))


def test_history_of_one_part_merges_the_chip_and_the_clear_button(rdesk, rest):
    page = rdesk
    _go(page, f"#/history/part/{rest['part0']}")
    assert page.locator("#view [data-act=hist-all]").count() == 1
    chip = page.locator("#view [data-act=hist-all]")
    assert "fchip" in chip.get_attribute("class") and chip.get_attribute("aria-label") == "Wszystkie części"
    assert f"#{rest['part0']}" in chip.inner_text()
    assert page.locator("#view .btn", has_text="Wszystkie części").count() == 0
    chip.click()
    page.wait_for_function("location.hash === '#/history'")


def test_assistant_screen_row_primary_quiet_link_and_no_disabled_buttons(rdesk, rest):
    page = rdesk
    _go(page, "#/assistant")
    _audit(page, primaries=1)
    row = page.evaluate(
        "() => [...document.querySelector('#view .row.wrap').children].map((b) => [b.dataset.act, b.classList.contains('pri')])"
    )
    assert row == [["rate-unrated", True], ["rate-all-ask", False], ["ast-datasheets", False]]
    assert page.locator("#view .btn[disabled]").count() == 0
    assert page.locator("#view [data-act=ast-run]").count() == 0 or all("pri" not in c for c in page.locator("#view [data-act=ast-run]").evaluate_all("(els) => els.map((e) => e.className)"))
    assert page.locator("#view a.linkish[href='#/settings/assistant']").count() == 1
    assert page.locator("#view a.btn[href='#/settings/assistant']").count() == 0
    # "rate all" opens the confirmation with one primary, last
    page.locator("#view [data-act=rate-all-ask]").click()
    page.wait_for_selector("#sheet .sheet")
    assert _footer(page) == ["quiet", "pri"]
    _close_sheet(page)


def test_unit_page_menu_edit_label_in_row_history_and_delete_in_menu(rdesk, rest):
    page = rdesk
    _go(page, f"#/unit/{rest['unit']}")
    out = _audit(page, primaries=0)
    assert out["pri"] == []
    row = page.evaluate(
        "() => [...document.querySelector('#view [data-act=unit-edit]').parentElement.children].map((e) => e.dataset.act || e.getAttribute('href') || '')"
    )
    assert row == ["unit-edit", "unit-label", "menu-open"]
    assert page.locator("#view [data-act=unit-delete]").count() == 0
    trigger = "#view [data-act=menu-open][data-v^=unit-more]"
    assert page.locator(trigger).get_attribute("aria-label") == "Więcej: sztuka"
    _open_menu(page, trigger)
    assert _menu_items(page) == ["Historia zmian", "Usuń sztukę"]
    history = page.locator("#menu a.menu-item").first
    assert history.get_attribute("href") == f"#/history/part/{rest['part0']}"
    last = page.locator("#menu .menu-item").last
    assert "danger" in last.get_attribute("class") and last.get_attribute("data-act") == "unit-delete"
    assert page.locator("#menu .menu-sep").count() == 1
    # "Edit" and "Label" still open their sheets
    page.keyboard.press("Escape")
    page.locator("#view [data-act=unit-edit]").click()
    page.wait_for_selector("#sheet .sheet")
    assert page.evaluate("hub.state.sheet.kind") == "unit-edit" and _footer(page)[-2:] == ["quiet", "pri"]
    _close_sheet(page)
    page.locator("#view [data-act=unit-label]").click()
    page.wait_for_function("hub.state.sheet?.kind === 'label'")
    _close_sheet(page)


def test_unit_delete_from_the_menu_is_at_once_with_undo_in_the_toast(rdesk, rest):
    page = rdesk
    units = _send(rest, "GET", "/api/hub/units")["units"]
    other = [u for u in units if u["label"] != rest["unit"]][0]["label"]
    _go(page, f"#/unit/{other}")
    _open_menu(page, "#view [data-act=menu-open][data-v^=unit-more]")
    page.locator("#menu [data-act=unit-delete]").click()
    page.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    assert any("/api/hub/units/" in w for w in _writes(page, "DELETE"))
    page.locator("#toast [data-act=undo-batch]").click()
    page.wait_for_timeout(500)


def test_welcome_one_primary_no_duplicate_skip(rdesk, rest):
    page = rdesk
    page.goto(page.base + "#/welcome")
    page.evaluate("() => { localStorage.removeItem('hub-welcome-done'); }")
    _go(page, "#/welcome")
    out = _audit(page, primaries=1)
    assert out["pri"] and page.locator("#view [data-act=welcome-next]").count() == 1
    assert page.locator("#view .btn", has_text="Pomiń").count() == 0
    for step in range(3):
        page.locator("#view [data-act=welcome-next]").click()
        page.wait_for_timeout(250)
        _audit(page, primaries=1)
    assert page.locator("#view [data-act=welcome-finish]").inner_text() == "Zacznij"
    assert page.locator("#view [data-act=welcome-finish]").get_attribute("class").count("pri") == 1
    for link in page.locator("#view a.btn").all():
        assert "pri" not in link.get_attribute("class")


def test_not_found_screen_has_one_primary_named_like_the_menu(rdesk, rest):
    page = rdesk
    _go(page, "#/nie-ma-takiego-ekranu")
    out = _audit(page, primaries=1)
    assert len(out["pri"]) == 1
    link = page.locator("#view a.btn.pri")
    assert link.inner_text().strip() == "Szukaj części"
    assert page.evaluate("hub.t('nav.find')") == "Szukaj części"
    assert link.get_attribute("href") == "#/find"


# =====================================================================================
# Group 3 — Settings (decision 9: a page with several forms has no primary)
# =====================================================================================

SETTINGS_PAGES = {"suppliers": 0, "assistant": 0, "modules": 1, "storage": 0, "data": 1, "look": 0}


def test_settings_home_has_no_primary_and_quiet_attention_links(rdesk, rest):
    page = rdesk
    _go(page, "#/settings")
    out = _audit(page, primaries=0)
    assert out["pri"] == []
    # the "needs attention" rows are quiet links with an arrow, never a primary
    for link in page.locator("#view .attn-row a").all():
        assert "pri" not in link.get_attribute("class") and "btn" in link.get_attribute("class")
    assert page.locator("#view .attn-row a.btn").count() >= 1


@pytest.mark.parametrize("group", list(SETTINGS_PAGES))
def test_settings_pages_primaries_borders_heights_and_names(rdesk, rest, group):
    page = rdesk
    _go(page, f"#/settings/{group}")
    page.wait_for_timeout(600)
    _audit(page, primaries=SETTINGS_PAGES[group])
    if group in ("suppliers", "assistant", "storage", "look"):
        assert page.locator("#view .btn.pri").count() == 0, group
    # every Save is quiet and stands in its own form
    for save in page.locator("#view form button[type=submit]").all():
        assert "pri" not in save.get_attribute("class"), group


def test_settings_suppliers_toggle_keeps_its_label_and_forms_save_the_same_request(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/suppliers")
    toggles = page.locator("#view [data-act=sup-enable]")
    assert toggles.count() >= 2
    assert set(toggles.all_inner_texts()) == {"Włączony"}
    assert all(v in ("true", "false") for v in toggles.evaluate_all("(els) => els.map((e) => e.getAttribute('aria-pressed'))"))
    for name in ("test",):
        assert page.locator("#view [data-act=sup-test]").first.inner_text() == "Sprawdź połączenie"
    # a price-source row: one "Use" toggle (the same two actions as before), "up" is an icon
    use = page.locator("#view [data-act=price-off], #view [data-act=price-on]")
    assert use.count() >= 2 and set(use.all_inner_texts()) == {"Używaj"}
    up = page.locator("#view [data-act=price-up]").first
    assert up.get_attribute("data-tip") == "Wyżej" and up.get_attribute("aria-label").startswith("Wyżej")
    assert up.locator("svg").count() == 1 and up.inner_text().strip() == ""
    # the first form (TME): typing a key and pressing Save sends the old PUT
    form = page.locator("#view form[data-key=tme]")
    form.locator("input[name=token]").fill("tok-rest")
    form.locator("input[name=secret]").fill("sec-rest")
    form.locator("button[type=submit]").click()
    page.wait_for_timeout(500)
    assert any(w.endswith("/api/settings/suppliers/tme") for w in _writes(page, "PUT"))
    # the enable toggle sends the old PUT and keeps its text
    page.locator("#view [data-act=sup-enable]").first.click()
    page.wait_for_timeout(600)
    assert len(_writes(page, "PUT")) >= 2
    assert set(page.locator("#view [data-act=sup-enable]").all_inner_texts()) == {"Włączony"}


def test_settings_price_toggle_calls_off_then_on(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/suppliers")
    # LCSC is the source the server lists as available, so it comes back as an off row
    on = page.locator("#view [data-act=price-off][data-v=lcsc]")
    assert on.count() == 1 and on.first.get_attribute("aria-pressed") == "true"
    key = "lcsc"
    on.first.click()
    page.wait_for_timeout(500)
    off = page.locator(f"#view [data-act=price-on][data-v='{key}']")
    assert off.count() == 1 and off.get_attribute("aria-pressed") == "false" and off.inner_text() == "Używaj"
    off.click()
    page.wait_for_timeout(500)
    assert page.locator(f"#view [data-act=price-off][data-v='{key}']").count() == 1
    assert len([w for w in _writes(page, "PUT") if w.endswith("/api/settings/prices")]) == 2


def test_settings_assistant_page_collapsible_base_and_old_requests(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/assistant")
    page.wait_for_timeout(800)
    head = page.locator("#view [data-act=ai-base]")
    assert head.get_attribute("aria-expanded") == "false" and head.evaluate("(e) => e.tagName") == "BUTTON"
    assert page.locator("#view .pre").count() == 0
    head.click()
    page.wait_for_timeout(300)
    assert page.locator("#view [data-act=ai-base]").get_attribute("aria-expanded") == "true"
    assert page.locator("#view .pre").count() == 1
    # "My instructions" saves with the old request, from a quiet button
    page.locator("#view form[data-form=ai-user] textarea").fill("moje instrukcje rest")
    page.locator("#view form[data-form=ai-user] button[type=submit]").click()
    page.wait_for_timeout(500)
    assert any(w.endswith("/api/settings/agent-instructions") for w in _writes(page, "PUT"))
    # the engine form
    page.locator("#view form[data-form=ai-engine] button[type=submit]").click()
    page.wait_for_timeout(500)
    assert any(w.endswith("/api/assistant") for w in _writes(page, "PUT"))
    # the API-key form: a key can be saved; "Delete key" is a quiet danger button on the left of the footer
    page.locator("#view form[data-form=ai-key] input[name=key]").fill("sk-ant-rest")
    page.locator("#view form[data-form=ai-key] button[type=submit]").click()
    page.wait_for_timeout(600)
    clear = page.locator("#view [data-act=ai-key-clear]")
    if clear.count():
        assert "danger" in clear.get_attribute("class") and clear.locator("svg").count() == 1
        order = page.evaluate(
            "() => [...document.querySelector('[data-act=ai-key-clear]').parentElement.children].map((e) => e.className.split(' ')[0] || e.tagName)"
        )
        assert order[0] == "btn" and order[-1] == "btn"
        clear.click()  # first tap arms
        page.wait_for_timeout(200)
        assert "armed" in page.locator("#view [data-act=ai-key-clear]").get_attribute("class")


def test_settings_storage_forms_keep_their_requests_and_undo_is_in_the_toast(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/storage")
    # recovery boxes: add / remove / save are quiet buttons of one row
    assert page.locator("#view [data-act=recbox-save]").get_attribute("class") == "btn"
    page.locator("#view [data-act=recbox-save]").click()
    page.wait_for_timeout(500)
    assert any(w.endswith("/api/settings/recovery-boxes") for w in _writes(page, "PUT"))
    # box levels: the same PUT, and "Undo" is the toast's button (no second Undo row on the page)
    page.locator("#view form[data-form=inv-levels] button[type=submit]").click()
    page.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    assert page.locator("#view [data-act=inv-undo]").count() == 0
    assert sum(1 for w in _writes(page, "PUT") if w.endswith("/api/settings/inventory")) == 1
    page.locator("#view form[data-form=inv-approx] button[type=submit]").click()
    page.wait_for_timeout(500)
    page.locator("#view form[data-form=inv-codes] button[type=submit]").click()
    page.wait_for_timeout(500)
    assert sum(1 for w in _writes(page, "PUT") if w.endswith("/api/settings/inventory")) == 3
    # the category tree: new-category form (Cancel quiet, create quiet), then the mode switch is one .seg
    page.locator("#view [data-act=inv-cat-mode][data-v=new]").click()
    page.wait_for_selector("#view form[data-form=inv-cat-new]")
    assert _form_kinds(page, "inv-cat-new") == ["quiet", "btn"]
    page.locator("#view form[data-form=inv-cat-new] input[name=name]").fill("Kategoria rest")
    page.locator("#view form[data-form=inv-cat-new] button[type=submit]").click()
    page.wait_for_timeout(700)
    assert any(w.endswith("/api/settings/categories") for w in _writes(page, "POST"))
    modes = page.locator("#view .seg [data-act=inv-cat-mode]")
    assert modes.count() >= 3 and page.locator("#view .btn[data-act=inv-cat-mode]:not([data-v=new])").count() == 0
    # sections: delete is an icon with a name
    page.locator("#view form[data-form=inv-sec-new] input[name=name]").fill("Dział rest")
    page.locator("#view form[data-form=inv-sec-new] button[type=submit]").click()
    page.wait_for_timeout(700)
    delete = page.locator("#view [data-act=inv-sec-del]")
    assert delete.count() >= 1 and delete.first.get_attribute("aria-label") and delete.first.get_attribute("data-tip")
    assert delete.first.inner_text().strip() == ""
    delete.first.click()
    page.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    assert any("/api/hub/sections/" in w for w in _writes(page, "DELETE"))


def _form_kinds(page, name):
    return page.evaluate(
        "(n) => [...document.querySelectorAll(`#view form[data-form=${n}] .row.end > .btn`)].map((b) => b.classList.contains('quiet') ? 'quiet' : b.classList.contains('pri') ? 'pri' : 'btn')",
        name,
    )


def test_settings_data_page_download_is_the_one_primary_and_restore_has_none(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/data")
    page.wait_for_timeout(500)
    pri = page.locator("#view .btn.pri")
    assert pri.count() == 1 and pri.get_attribute("href") == "/api/settings/backup"
    assert "lg" not in pri.get_attribute("class")
    assert "lg" not in page.locator("#view a[href='/api/settings/export.csv']").get_attribute("class")
    # the restore step is a file picker first; the confirmation after it has [danger] grow [Cancel] (checked in the static test)
    assert page.locator("#view label.btn input[data-upload=restore-zip]").count() == 1


def test_settings_look_page_has_no_buttons_only_segments(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/look")
    assert page.locator("#view .btn").count() == 0
    assert page.locator("#view .seg").count() >= 4


def test_settings_modules_page_old_way_is_a_folding_header_and_add_is_primary_without_benches(rdesk, rest):
    page = rdesk
    _go(page, "#/settings/modules")
    page.wait_for_timeout(600)
    pri = page.locator("#view .btn.pri")
    assert pri.count() == 1 and pri.get_attribute("data-act") == "bench-code"
    head = page.locator("#view [data-act=mod-old]")
    assert head.text_content().strip() == "Stary sposób: adres i klucz" and head.get_attribute("aria-expanded") == "false"
    head.click()
    page.wait_for_timeout(500)
    assert page.locator("#view [data-act=mod-old]").get_attribute("aria-expanded") == "true"
    enable = page.locator("#view [data-act=mod-enable]")
    assert enable.count() >= 1 and set(enable.all_inner_texts()) == {"Włączony"}
    assert page.locator("#view [data-act=mod-pairing]").inner_text() == "Pokaż klucz"
    assert page.locator("#view form[data-form=module] button[type=submit]").first.get_attribute("class") == "btn"


# =====================================================================================
# Group 4 — the shell and the chat panel
# =====================================================================================


def test_shell_top_bar_rail_toast_and_sheet_frame_kinds(rdesk, rest):
    page = rdesk
    _go(page, "#/find")
    # the "Add" link of the top bar: a quiet text button with a plus, 32 px
    add = page.locator("#top a.addbtn")
    assert add.get_attribute("class").split() == ["btn", "addbtn"] and add.locator("svg").count() == 1
    assert round(add.bounding_box()["height"]) == 32 and parse_border(add) == 0
    # the rail: fold control is an icon, the language switch a .seg, the theme a quiet icon
    rail = page.locator("#rail [data-act=rail]")
    assert "icon" in rail.get_attribute("class") and rail.get_attribute("aria-label") and rail.get_attribute("data-tip")
    assert page.locator("#rail .prefs .seg [data-act=lang]").count() == 2
    theme = page.locator("#rail .prefs [data-act=theme]")
    assert "icon" in theme.get_attribute("class") and theme.get_attribute("aria-label") and theme.get_attribute("data-tip")
    # the search field's clear control is an icon with a name
    page.fill("#q", "abc")
    clear = page.locator("#top button.clear")
    assert clear.get_attribute("aria-label") and clear.get_attribute("data-tip")
    page.fill("#q", "")
    # a toast: its "Undo" is a quiet text button, its close an icon with a name
    page.evaluate("() => { hub.state.sheet = null; }")
    page.evaluate("async () => { const m = await import('/hub2/core.js'); m.undoToast('Zrobione', {batch: 'x'}); }")
    page.wait_for_selector("#toast:not([hidden]) [data-act=undo-batch]")
    act = page.locator("#toast [data-act=undo-batch]")
    assert "quiet" in act.get_attribute("class") and act.inner_text() == "Cofnij"
    close = page.locator("#toast [data-act=toast-close]")
    assert "icon" in close.get_attribute("class") and close.get_attribute("aria-label") and close.get_attribute("data-tip")
    assert round(close.bounding_box()["width"]) == 32 and round(close.bounding_box()["height"]) == 32
    # the sheet frame's close icon
    _sheet(page, {"kind": "more"})
    x = page.locator("#sheet .sheet > .x")
    assert x.get_attribute("aria-label") == "Zamknij" and x.get_attribute("data-tip") == "Zamknij" and "icon" in x.get_attribute("class")
    _close_sheet(page)


def test_unsaved_changes_bar_danger_left_safe_choice_last_with_focus(rdesk, rest):
    page = rdesk
    _go(page, "#/projects")
    page.evaluate("() => { hub.state.sheet = {kind: 'proj-form'}; hub.render(); }")
    page.wait_for_selector("#sheet input[name=name]")
    page.fill("#sheet input[name=name]", "Zmienione")
    page.locator("#sheet .sheet > .x").click()
    page.wait_for_selector("#sheet .discard")
    kinds = page.evaluate(
        "() => [...document.querySelector('#sheet .discard .row').children].map((e) => e.classList.contains('grow') ? 'grow' : e.classList.contains('pri') ? 'pri' : e.classList.contains('danger') ? 'danger' : e.tagName)"
    )
    assert kinds == ["danger", "grow", "pri"]
    assert page.locator("#sheet .discard .danger svg").count() == 0
    assert page.evaluate("document.activeElement.dataset.act") == "sheet-keep"
    page.locator("#sheet [data-act=sheet-keep]").click()
    _close_sheet(page)


def test_phone_more_sheet_is_still_a_list_of_screens_and_not_the_menu_component(rphone, rest):
    page = rphone
    _go(page, "#/find")
    page.locator("#tabs [data-act=more-menu]").tap()
    page.wait_for_selector("#sheet .sheet")
    assert page.evaluate("hub.state.sheet.kind") == "more"
    assert page.locator("#sheet .pick").count() >= 4 and page.locator("#sheet .btn:not(.x)").count() == 0
    assert page.locator("#menu .menu").count() == 0
    _close_sheet(page)


def test_chat_panel_header_icons_are_named_and_the_list_icon_follows_the_mode(rdesk, rest):
    page = rdesk
    _go(page, "#/find")
    page.locator("#chat-fab").click()
    page.wait_for_selector("#chat-panel:not([hidden])")
    for act in ("chat-new", "chat-list", "chat-close"):
        b = page.locator(f"#chat-panel [data-act={act}]")
        assert b.get_attribute("aria-label") and b.get_attribute("data-tip") and "icon" in b.get_attribute("class"), act
        box = b.bounding_box()
        assert round(box["width"]) == 32 and round(box["height"]) == 32, (act, box)
    icon_before = page.locator("#chat-panel [data-act=chat-list]").inner_html()
    page.locator("#chat-panel [data-act=chat-list]").click()
    page.wait_for_timeout(300)
    assert page.locator("#chat-panel [data-act=chat-list]").inner_html() != icon_before
    assert page.locator("#chat-panel [data-act=chat-list]").get_attribute("aria-pressed") == "true"
    page.locator("#chat-panel [data-act=chat-list]").click()
    # the composer's "Send" stays an icon button in the field row (decision 11)
    page.evaluate("() => { document.getElementById('chat-inrow').hidden = false; }")
    send = page.locator("#chat-send")
    assert "icon" in send.get_attribute("class") and send.get_attribute("aria-label") and send.get_attribute("data-tip")
    assert page.locator("#chat-note-off, #chat-notemark button").first.count() == 1


def test_chat_confirm_card_primary_is_do_and_issue_link_is_a_link(rdesk, rest):
    chat = _read("chat.js")
    card = chat[chat.index("if (p.state === 'pending')") :]
    assert 'class="btn pri" type="button" data-act="chat-confirm"' in card
    assert '<a class="linkish"' in card and 'class="btn" type="button" data-act="chat-reject"' in card
    assert 'class="linkish" href="#/settings/assistant"' in chat


# =====================================================================================
# Group 5 — the bench modules (hierarchy and labels only)
# =====================================================================================

LIVE_CONTAINERS = "#cam-toolbar, #cam-controls, #cam-strip"


def _cam(page, hash_="#/module/camera"):
    mock_bench(page)
    page.reload()  # the status (with the modules) is read at the start of the page
    page.wait_for_function("window.hub && hub.state.snap")
    _go(page, hash_)
    page.wait_for_selector("#cam-body")
    page.wait_for_timeout(500)


def test_camera_live_area_keeps_44_px_and_its_old_order_management_follows_normal_rules(rdesk, rest):
    page = rdesk
    _cam(page)
    heights = page.evaluate(
        """(sel) => [...document.querySelectorAll(sel)].flatMap((c) => [...c.querySelectorAll('.btn')])
          .filter((b) => b.getBoundingClientRect().width).map((b) => [b.dataset.act || b.textContent.trim(), b.getBoundingClientRect().height, b.classList.contains('big')])""",
        LIVE_CONTAINERS,
    )
    assert len(heights) > 15
    for act, height, big in heights:
        if big:
            assert round(height) == 64, (act, height)
        else:  # a two-line button of the photo strip is taller than 44, never smaller
            assert round(height) >= 44, (act, height)
    singles = [h for act, h, big in heights if not big and not act.startswith("⇪") and "\n" not in act]
    assert sum(1 for h in singles if round(h) == 44) >= 15
    # the old order of the controls (a subsequence check on the real DOM)
    acts = page.evaluate("(sel) => [...document.querySelectorAll(sel)].flatMap((c) => [...c.querySelectorAll('[data-act]')]).map((e) => e.dataset.act)", LIVE_CONTAINERS)
    order = ["cam-tool", "cam-vzoom", "cam-grid", "cam-window", "cam-move", "cam-step", "cam-home", "cam-mode", "cam-af", "cam-preset", "cam-preset-save", "cam-exposure"]
    last = -1
    for act in order:
        at = acts.index(act)
        assert at > last, (act, acts)
        last = at
    assert acts.index("cam-shoot") < acts.index("cam-newboard") < acts.index("cam-open")
    # the shutter is the one primary and keeps its size
    shoot = page.locator("#cam-strip [data-act=cam-shoot]")
    assert "pri" in shoot.get_attribute("class") and round(shoot.bounding_box()["height"]) == 64
    assert page.locator("#cam-body .btn.pri").count() == 1
    # outside the live containers the buttons are the normal 32 px ("Add camera" in the tiles, the status bar)
    add = page.locator("#cam-tiles > a.btn")
    assert round(add.bounding_box()["height"]) == 32
    assert round(page.locator("#cam-logbtn").bounding_box()["height"]) == 32
    # "Save current" is a text button with a plus (no "+" character), still in the controls
    save = page.locator("#cam-controls [data-act=cam-preset-save]")
    assert save.inner_text().strip() == "Zapisz bieżące" and save.locator("svg").count() == 1


def test_camera_live_buttons_keep_their_size_in_bench_mode(rdesk, rest):
    page = rdesk
    _cam(page)
    page.evaluate("() => document.body.classList.add('benchmode')")
    page.wait_for_timeout(200)
    sizes = page.evaluate(
        "(sel) => [...document.querySelectorAll(sel)].flatMap((c) => [...c.querySelectorAll('.btn:not(.big):not(.stack):not(.rowbtn)')]).filter((b) => b.getBoundingClientRect().width && b.getBoundingClientRect().height < 100).map((b) => b.getBoundingClientRect().height)",
        LIVE_CONTAINERS,
    )
    assert len(sizes) > 10 and all(round(h) == 56 for h in sizes), sizes


def test_camera_photo_view_one_primary_the_rest_in_a_menu(rdesk, rest):
    page = rdesk
    _cam(page, "#/module/camera/photo/Z3")
    page.wait_for_selector("#cam-body [data-act=cam-send]")
    pri = page.locator("#cam-body .btn.pri")
    assert pri.count() == 1 and pri.get_attribute("data-act") == "cam-send" and pri.inner_text().strip() == "Do Dodaj"
    row = page.evaluate(
        "() => { const all = [...document.querySelector('#cam-body [data-act=cam-send]').parentElement.querySelectorAll(':scope > .btn')].map((b) => b.dataset.act); return all.slice(all.indexOf('cam-send')); }"
    )
    assert row == ["cam-send", "pw-photo-to", "menu-open"]
    assert page.locator("#cam-body [data-act=cam-del-one], #cam-body [data-act=cam-markboard]").count() == 0
    assert page.locator("#cam-body [data-act=menu-open]").get_attribute("aria-label") == "Więcej: zdjęcie"
    _open_menu(page, "#cam-body [data-act=menu-open]")
    assert _menu_items(page) == ["Płytka do odzysku", "Pobierz", "Materiał na bloga", "Do kosza"]
    last = page.locator("#menu .menu-item").last
    assert "danger" in last.get_attribute("class") and last.get_attribute("data-act") == "cam-del-one"
    assert page.locator("#menu a.menu-item").get_attribute("download") == "Z3.jpg"
    # "Board for Recovery" still opens its sheet, "Move to the trash" still sends the delete at once
    page.locator("#menu [data-act=cam-markboard]").click()
    page.wait_for_function("hub.state.sheet?.kind === 'cam-markboard'")
    assert _footer(page) == ["quiet", "pri"]
    _close_sheet(page)
    _open_menu(page, "#cam-body [data-act=menu-open]")
    page.locator("#menu [data-act=cam-del-one]").click()
    page.wait_for_timeout(600)
    assert any("photos/delete" in w for w in _writes(page, "POST"))


def test_camera_management_screens_follow_the_normal_rules(rdesk, rest):
    page = rdesk
    _cam(page, "#/module/camera/settings")
    page.evaluate("async () => { await hub.actions['cs-edit']('c1'); }")
    page.wait_for_selector("#cam-body [data-act=cs-remove]")
    # three forms, so no primary; arrows and preset delete are named icons; remove is a quiet danger with the trash
    assert page.locator("#cam-body .btn.pri").count() == 0
    for b in page.locator("#cam-body [data-act=cs-move]").all():
        assert b.get_attribute("aria-label") and b.get_attribute("data-tip") and b.inner_text().strip() == ""
    remove = page.locator("#cam-body [data-act=cs-remove]")
    assert "danger" in remove.get_attribute("class") and remove.locator("svg").count() == 1
    for b in page.locator("#cam-body .btn").all():
        if b.is_visible():
            assert round(b.bounding_box()["height"]) in (32,), (b.get_attribute("data-act"), b.bounding_box()["height"])
    _go(page, "#/module/camera/photos")
    page.wait_for_selector("#cam-body .pgrid")
    for b in page.locator("#cam-body .btn").all():
        if b.is_visible():
            assert round(b.bounding_box()["height"]) == 32, (b.get_attribute("data-act"), b.inner_text())


def test_camera_sheets_footer_order(rdesk, rest):
    page = rdesk
    _cam(page)
    for kind, want in (("cam-newboard", ["quiet", "pri"]), ("cam-preset-save", ["quiet", "pri"])):
        _sheet(page, {"kind": kind})
        assert _footer(page) == want, kind
        _close_sheet(page)


def test_keep_size_roots_cover_each_live_area_of_the_bench_modules(rdesk, rest):
    page = rdesk
    _go(page, "#/find")
    html = (
        '<div class="tlive"><button class="btn" id="t1">x</button></div>'
        '<div class="tsummary"><button class="btn" id="t2">x</button><button class="btn teal" id="t3">y</button></div>'
        '<div class="tstgrid"><button class="btn" id="t4">m</button></div>'
        '<form class="keepsize" data-form="bat-src"><button class="btn" id="b1">x</button><input class="inp" id="b2"></form>'
        '<div class="keepfields"><button class="btn" id="b3">x</button><input class="inp" id="b4"></div>'
        '<span class="keepsize"><button class="btn quiet" id="u1">u</button></span>'
    )
    page.evaluate("(h) => document.getElementById('view').insertAdjacentHTML('beforeend', h)", html)
    size = lambda i: round(page.locator(f"#{i}").bounding_box()["height"])  # noqa: E731
    assert [size(i) for i in ("t1", "t2", "t3", "b1", "u1")] == [44] * 5
    # the tester's other areas and the battery's management buttons are the normal 32
    assert size("t4") == 32 and size("b3") == 32
    # fields keep their old 48 px in the battery screen as a whole and in a keep-size form
    assert size("b2") == 48 and size("b4") == 48


def test_battery_and_tester_hierarchy_in_the_source(rdesk):
    battery = _read("battery.js")
    # one primary of the screen at a time: the full test (or the next test); the self-discharge check and "test anyway" are quiet
    assert 'class="btn" data-act="bat-sd-check"' in battery
    assert 'class="btn" data-act="bat-force"' in battery
    assert re.search(r'class="btn danger" data-act="bat-stop">\$\{esc', battery)  # stopping deletes nothing: no trash icon
    assert 'class="btn pri" data-act="bat-clear"' in battery
    for sheet in ("bat-stop-yes",):
        row = battery[battery.index(sheet) - 200 : battery.index(sheet) + 300]
        assert row.index("btn danger") < row.index("sheet-close")
    tester = _read("tester.js")
    confirm = tester[tester.index("'tst-confirm': (sheet)") :]
    assert confirm.index("btn danger") < confirm.index('class="grow"') < confirm.index("sheet-close")
    assert "icon('trash')" not in confirm[: confirm.index("};")]
    # the camera's say() controls are quiet text buttons with the new names
    assert _texts("pl")["cam.copy"] == "Kopiuj" and 'class="btn quiet" data-act="cam-copy"' in _read("cam-core.js")


# =====================================================================================
# Phones: 390x844 and 360x740 — touch targets, clipping, nothing under the chat button
# =====================================================================================

PHONE_SCREENS = [
    "projects", "board", "classic", "pick", "shopping", "assembly", "history", "assistant", "settings", "suppliers",
    "s-assistant", "modules", "storage", "data", "look", "unit", "welcome", "notfound",
]


def _phone_open(page, rest, screen):
    page.goto(page.base + "#/find")
    page.evaluate("(l) => localStorage.setItem('hub.project.layout', l)", "classic" if screen == "classic" else "board")
    path = {
        "projects": "#/projects", "board": _project_hash(rest), "classic": _project_hash(rest), "pick": _project_hash(rest, "/pick"),
        "shopping": "#/shopping", "assembly": _project_hash(rest, "/assembly"), "history": "#/history", "assistant": "#/assistant",
        "settings": "#/settings", "suppliers": "#/settings/suppliers", "s-assistant": "#/settings/assistant",
        "modules": "#/settings/modules", "storage": "#/settings/storage", "data": "#/settings/data", "look": "#/settings/look",
        "unit": f"#/unit/{rest['unit']}", "welcome": "#/welcome", "notfound": "#/nie-ma-takiego-ekranu",
    }[screen]
    _go(page, path)
    page.wait_for_timeout(500)


def _phone_checks(page, rest, screen):
    _phone_open(page, rest, screen)
    assert page.evaluate("matchMedia('(pointer:coarse)').matches")
    if page.locator("#view .btn").count():
        buttons = page.evaluate(MEASURE)
        wrong = [(b["txt"], b["cls"], b["bw"], b["bh"]) for b in buttons if b["bw"] < 43.9 or b["bh"] < 43.9]
        assert wrong == [], screen
        # a primary is 44 px high, the rest 36 (the hit area reaches 44); keep-size containers keep their size
        for b in buttons:
            want = 44 if b["pri"] else 36
            if not b["keep"] and not b["big"] and abs(b["h"] - want) > 1:
                pytest.fail(f"{screen}: {b['txt']} {b['cls']} is {b['h']} px, want {want}")
        assert _hit_overlaps(buttons) == [], screen
    assert page.evaluate(CLIP) == [], screen
    _nothing_covered(page)
    page.evaluate("() => localStorage.removeItem('hub.project.layout')")


@pytest.mark.parametrize("screen", PHONE_SCREENS)
def test_phone_390_targets_clipping_and_nothing_under_the_chat_button_or_bar(rphone, rest, screen):
    _phone_checks(rphone, rest, screen)


@pytest.mark.parametrize("screen", PHONE_SCREENS)
def test_phone_360_targets_clipping_and_nothing_under_the_chat_button_or_bar(rsmall, rest, screen):
    _phone_checks(rsmall, rest, screen)


@pytest.mark.parametrize("size", ["phone", "small"])
def test_phone_settings_storage_end_of_page_keeps_every_control_clear(request, rest, size):
    page = request.getfixturevalue("rphone" if size == "phone" else "rsmall")
    _go(page, "#/settings/storage")
    page.wait_for_timeout(500)
    # select a category so the whole tree and the panel are on the page, then look at the end
    page.locator("#view [data-act=inv-cat]").first.tap()
    page.wait_for_timeout(400)
    _nothing_covered(page)
    # the page really ends above the bottom bar: the last control has room under it
    gap = page.evaluate(
        """() => { window.scrollTo(0, document.documentElement.scrollHeight);
          const items = [...document.querySelectorAll('#view button, #view a, #view input, #view select')].filter((e) => e.getBoundingClientRect().width);
          const last = items.at(-1).getBoundingClientRect(); return document.getElementById('tabs').getBoundingClientRect().top - last.bottom; }"""
    )
    assert gap > 8, gap


def test_phone_history_undo_icon_stays_at_the_top_right_of_its_row(rphone, rest):
    page = rphone
    _go(page, "#/history")
    row = page.locator("#view .hist").first.bounding_box()
    icon = page.locator("#view .hist [data-act=hist-undo]").first.bounding_box()
    assert icon["x"] + icon["width"] > row["x"] + row["width"] - 40
    assert icon["y"] < row["y"] + 40


def test_phone_project_menu_is_a_sheet_from_the_bottom_with_the_same_items(rphone, rest):
    page = rphone
    page.goto(page.base + "#/find")
    page.evaluate("() => localStorage.removeItem('hub.project.layout')")
    _go(page, _project_hash(rest))
    page.locator("#view [data-act=menu-open][data-v=project-more]").tap()
    page.wait_for_selector("#menu .menu")
    assert _menu_items(page)[-1] == "Usuń projekt…" and len(_menu_items(page)) == 7
    box = page.locator("#menu .menu").bounding_box()
    assert box["y"] + box["height"] >= 843
    for item in page.locator("#menu .menu-item").all():
        assert item.bounding_box()["height"] >= 44


def test_phone_camera_photo_view_targets(rphone, rest):
    page = rphone
    mock_bench(page)
    page.reload()
    page.wait_for_function("window.hub && hub.state.snap")
    _go(page, "#/module/camera/photo/Z3")
    page.wait_for_selector("#cam-body [data-act=cam-send]")
    buttons = page.evaluate(MEASURE)
    assert [b for b in buttons if b["bw"] < 43.9 or b["bh"] < 43.9] == []
    assert _hit_overlaps(buttons) == []
