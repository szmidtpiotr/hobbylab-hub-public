"""Stage 5 of the hub2 rollout, step 8 (docs/formularz-czesci-hub2.md section 7, P5.5): "To a project…"
puts a part on a project's parts list from the card's "⋯" menu, from the part preview and from the
"You have it" card of Find, through the fifth shared window (`choose-project`).

Real server from the fixture, Chromium, a desk (1440x900) and a phone (390x844). Every write is noted
as (method, path, body); the project lists are read back from the server.
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlparse

import pytest

from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_photo import NO_HSCROLL, PRI

NEW_KEYS = {
    "menu.to_project": ("Do projektu…", "To a project…"),
    "choose.project.title": ("Do projektu", "To a project"),
    "choose.project.sentence": ("Dodaj „{name}” do listy części projektu.", "Add “{name}” to a project's parts list."),
    "choose.project.qty": ("Ile", "How many"),
    "choose.project.search": ("Szukaj w projektach", "Search the projects"),
    "choose.project.new": ("Nowy projekt…", "New project…"),
    "choose.project.new_name": ("Nazwa projektu", "Project name"),
    "choose.project.create": ("Dodaj i wybierz", "Add and choose"),
    "choose.project.no_match": ("Żaden projekt nie pasuje", "No project matches"),
    "choose.project.none": ("Nie ma jeszcze projektów", "No projects yet"),
    "choose.project.added": ("Dodano do {ref} · {name}", "Added to {ref} · {name}"),
    "choose.project.added_new": ("Dodano do {ref} · {name}. Nowy projekt zostaje po „Cofnij”.", "Added to {ref} · {name}. The new project stays after “Undo”."),
}
ROW = "#sheet [data-act=ch-project-pick]"

# --- static ------------------------------------------------------------------------------------


def test_stage5_project_window_is_wired_in_the_one_place():
    window = _read("choose-project.js")
    assert "defineChooser('project'" in window and "'choose-project'" in window
    assert 'data-choose="project" data-nodirty' in window and "data-nodirty" in window.split('id="ch-project-n"')[1].split(">")[0]
    # the only primary button is the new-project form's "Add and choose"
    assert window.count("btn pri") == 1 and "choose.project.create" in window.split("btn pri")[1]
    hub = _read("hub.js")
    assert "chProjectSheets" in hub and "chProjectForms" in hub and "chProjectActions()" in hub
    assert "to-project" in _read("card.js") and "to-project" in _read("find.js")
    # not in every row of the results
    assert "to-project" not in _read("find.js").split("function partRow")[1].split("function topHit")[0] if "function partRow" in _read("find.js") else True
    choose = _read("choose.js")
    assert "undoLocal(message, () => undo(result, out))" in choose and "!out?.batch" in choose


def test_stage5_project_new_text_in_both_languages_and_no_prompt():
    pl, en = _texts("pl"), _texts("en")
    for key, (want_pl, want_en) in NEW_KEYS.items():
        assert pl[key] == want_pl and en[key] == want_en
    for name in ("choose-project.js", "card.js", "find.js"):
        keys = set(re.findall(r"\bt\('([\w.]+)'", _read(name)))
        assert {k for k in keys if k not in pl or k not in en} == set(), name
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read(name))
        assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code), name


# --- fixtures and helpers ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pparts(server):  # noqa: F811
    async def make():
        store = SqliteStore(server["hub_db"])
        category = next(c for c in await store.list_categories() if c.name == "Moduły").id
        ids = []
        for i in range(30):
            part = await store.create_part(f"Projekt test {i:02d}", category)
            await store.add_stock(part.id, amount=5, accuracy=Accuracy.EXACT, location_id=server["slot"])
            ids.append(part.id)
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        return {"ids": pool.submit(asyncio.run, make()).result(), "next": 0}


@pytest.fixture
def part(pparts):
    pparts["next"] += 1
    return pparts["ids"][pparts["next"] - 1], f"Projekt test {pparts['next'] - 1:02d}"


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _tap(page, locator):
    if page.viewport_size["width"] < 500:
        locator.tap()
    else:
        locator.click()


def _seen(page):
    seen = []
    page.on("request", lambda r: seen.append((r.method, urlparse(r.url).path, r.post_data_buffer)))
    return seen


def _writes(seen, method, path_re):
    return [(p, json.loads(b) if b else None) for m, p, b in seen if m == method and re.fullmatch(path_re, p)]


def _wait(page, seen, method, path_re, n=1):
    for _ in range(60):
        if len(_writes(seen, method, path_re)) >= n:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(200)
    return _writes(seen, method, path_re)


def _project(server, name, state="building"):
    return _call(server, "POST", "/api/hub/projects", {"name": name, "state": state})


def _items(server, project_id):
    return _call(server, "GET", f"/api/hub/projects/{project_id}")["items"]


def _card_window(page, part_id):
    seen = _seen(page)
    _go(page, f"#/part/{part_id}")
    page.wait_for_selector("#view .ptoolbar [data-act=menu-open]")
    page.locator("#view .ptoolbar [data-act=menu-open]").first.click()
    page.wait_for_selector("#menu .menu")
    _tap(page, page.locator("#menu [data-act=to-project]"))
    page.wait_for_function("hub.state.sheet?.kind === 'choose-project'")
    page.wait_for_selector(f"{ROW}, #sheet .sm.mut")
    return seen


def _pick(page, project_id):
    _tap(page, page.locator(f"{ROW}[data-v='{project_id}']"))


# --- the window ----------------------------------------------------------------------------------


def test_stage5_project_menu_item_follows_the_label_and_the_window_has_its_rows(pg, part, server):
    pid, name = part
    idea = _project(server, f"Okno pomysl {pg.viewport_size['width']}", "idea")
    shelved = _project(server, f"Okno odlozony {pg.viewport_size['width']}", "shelved")
    seen = _seen(pg)
    _go(pg, f"#/part/{pid}")
    pg.wait_for_selector("#view .ptoolbar [data-act=menu-open]")
    pg.locator("#view .ptoolbar [data-act=menu-open]").first.click()
    pg.wait_for_selector("#menu .menu")
    acts = pg.locator("#menu .menu [data-act]").evaluate_all("(els) => els.map((e) => e.dataset.act)")
    assert acts[acts.index("label-open") + 1] == "to-project"
    assert pg.locator("#menu [data-act=to-project]").inner_text().strip() == "Do projektu…"
    _tap(pg, pg.locator("#menu [data-act=to-project]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-project'")
    pg.wait_for_selector(f"{ROW}[data-v='{idea['id']}']")
    assert pg.locator("#sheet h2").inner_text() == "Do projektu"
    assert name in pg.locator("#sheet p.sm.mut").first.inner_text()
    num = pg.locator("#sheet #ch-project-n")
    assert num.input_value() == "1" and num.get_attribute("data-nodirty") is not None and "num" in num.get_attribute("class").split()
    # open projects first, a divider, the rest; each row has its code and its state
    states = pg.locator(ROW).evaluate_all("(els) => els.map((e) => e.querySelector('.ct').textContent)")
    open_ = [s for s in states if s in ("Pomysł", "W budowie")]
    assert states[: len(open_)] == open_ and open_ and len(open_) < len(states)
    assert pg.locator("#sheet #ch-project-list hr.hr").count() == 1
    row = pg.locator(f"{ROW}[data-v='{idea['id']}']")
    assert idea["ref"] in row.inner_text() and "Pomysł" in row.inner_text()
    assert idea["ref"].startswith("PR")
    assert pg.locator(f"{ROW}[data-v='{shelved['id']}'] .ct").inner_text() == "Odłożony"
    # "New project…" is the last row; no primary button until its form is open
    assert pg.locator("#sheet [data-act=ch-project-new-open]").inner_text().strip() == "Nowy projekt…"
    assert pg.evaluate(PRI) == 0
    sizes = pg.evaluate(NO_HSCROLL)
    assert sizes["page"] <= pg.viewport_size["width"] and sizes["sheet"] <= 0
    # fields on the button scale: the field is as high as --ctl-hit, not taller than the quiet buttons' hit area
    hit = pg.evaluate("() => parseFloat(getComputedStyle(document.querySelector('.hl')).getPropertyValue('--ctl-hit'))")
    for sel in ("#ch-project-n", "#ch-project-q"):
        h = pg.locator(sel).evaluate("(e) => e.getBoundingClientRect().height")
        assert abs(h - hit) <= 1, (sel, h, hit)
    # search by name and by code
    pg.fill("#ch-project-q", f"okno pomysl {pg.viewport_size['width']}")
    pg.wait_for_timeout(80)
    assert pg.locator(ROW).count() == 1 and pg.evaluate("document.activeElement.id") == "ch-project-q"
    pg.fill("#ch-project-q", idea["ref"].lower())
    pg.wait_for_timeout(80)
    assert pg.locator(f"{ROW}[data-v='{idea['id']}']").count() == 1
    pg.fill("#ch-project-q", "zzzzqq")
    pg.wait_for_timeout(80)
    assert "Żaden projekt nie pasuje" in pg.locator("#ch-project-list").inner_text()
    assert not [w for w in seen if w[0] != "GET"]
    # (the part-page's own sheet was not asked: nothing was written by merely looking)


def test_stage5_project_a_pick_adds_a_line_with_the_part_id_and_the_quantity(pg, part, server):
    pid, name = part
    project = _project(server, f"Nowa pozycja {pg.viewport_size['width']}")
    seen = _card_window(pg, pid)
    pg.fill("#ch-project-n", "3")
    pg.locator(f"{ROW}[data-v='{project['id']}']").evaluate("(el) => { el.click(); el.click(); }")  # a double tap
    posts = _wait(pg, seen, "POST", rf"/api/hub/projects/{project['id']}/items")
    assert len(posts) == 1 and posts[0][1] == {"wanted": name, "qty": 3, "part_id": pid}
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert f"Dodano do {project['ref']} · {project['name']}" in pg.locator("#toast").inner_text()
    items = _items(server, project["id"])
    assert [(i["part_id"], i["qty"], i["wanted"]) for i in items] == [(pid, 3, name)]
    assert pg.locator("#toast [data-act=undo-local]").count() == 1 and pg.locator("#toast [data-act=undo-batch]").count() == 0
    # "Undo" deletes the new line
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    assert len(_wait(pg, seen, "DELETE", r"/api/hub/projects/items/\d+")) == 1
    assert _items(server, project["id"]) == []


def test_stage5_project_the_same_part_twice_grows_one_line_and_undo_restores_the_quantity(pg, part, server):
    pid, name = part
    project = _project(server, f"Dwa razy {pg.viewport_size['width']}")
    seen = _card_window(pg, pid)
    _pick(pg, project["id"])
    _wait(pg, seen, "POST", rf"/api/hub/projects/{project['id']}/items")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    pg.wait_for_function("hub.state.sheet == null")
    # again, 2 more
    pg.locator("#view .ptoolbar [data-act=menu-open]").first.click()
    pg.wait_for_selector("#menu .menu")
    _tap(pg, pg.locator("#menu [data-act=to-project]"))
    pg.wait_for_selector(f"{ROW}[data-v='{project['id']}']")
    pg.fill("#ch-project-n", "2")
    _pick(pg, project["id"])
    patches = _wait(pg, seen, "PATCH", r"/api/hub/projects/items/\d+")
    assert len(patches) == 1 and patches[0][1] == {"qty": 3}
    assert len(_writes(seen, "POST", rf"/api/hub/projects/{project['id']}/items")) == 1  # no second line
    items = _items(server, project["id"])
    assert len(items) == 1 and items[0]["qty"] == 3 and items[0]["part_id"] == pid
    pg.wait_for_selector("#toast [data-act=undo-local]")
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    back = _wait(pg, seen, "PATCH", r"/api/hub/projects/items/\d+", n=2)
    assert back[1][1] == {"qty": 1}
    items = _items(server, project["id"])
    assert len(items) == 1 and items[0]["qty"] == 1


def test_stage5_project_new_project_is_made_then_the_part_is_added_and_undo_keeps_the_project(pg, part, server):
    pid, name = part
    seen = _card_window(pg, pid)
    title = f"Nowy z okna {pg.viewport_size['width']}"
    assert pg.evaluate(PRI) == 0
    pg.fill("#ch-project-q", "ab")
    _tap(pg, pg.locator("#sheet [data-act=ch-project-new-open]"))
    pg.wait_for_selector("#sheet form[data-form=choose-project-new]")
    # the form is the only primary button, only while open; the search text is the first name
    assert pg.evaluate(PRI) == 1 and pg.locator("#sheet [data-form=choose-project-new] .btn.pri").inner_text().strip() == "Dodaj i wybierz"
    assert pg.locator("#sheet [name=name]").input_value() == "ab"
    assert pg.locator("#sheet [data-act=ch-project-new-open]").count() == 0
    _tap(pg, pg.locator("#sheet [data-act=ch-project-new-close]"))
    pg.wait_for_selector("#sheet [data-act=ch-project-new-open]")
    assert pg.evaluate(PRI) == 0
    _tap(pg, pg.locator("#sheet [data-act=ch-project-new-open]"))
    pg.fill("#sheet [name=name]", title)
    _tap(pg, pg.locator("#sheet [data-form=choose-project-new] .btn.pri"))
    made = _wait(pg, seen, "POST", r"/api/hub/projects")
    assert len(made) == 1 and made[0][1] == {"name": title}
    listed = _call(server, "GET", "/api/hub/projects")["projects"]
    project = next(p for p in listed if p["name"] == title)
    posts = _wait(pg, seen, "POST", rf"/api/hub/projects/{project['id']}/items")
    assert len(posts) == 1 and posts[0][1] == {"wanted": name, "qty": 1, "part_id": pid}
    pg.wait_for_function("document.getElementById('sheet').hidden")
    text = pg.locator("#toast").inner_text()
    assert f"Dodano do {project['ref']} · {title}" in text and "zostaje po „Cofnij”" in text
    _tap(pg, pg.locator("#toast [data-act=undo-local]"))
    _wait(pg, seen, "DELETE", r"/api/hub/projects/items/\d+")
    assert _items(server, project["id"]) == []
    assert any(p["id"] == project["id"] for p in _call(server, "GET", "/api/hub/projects")["projects"])


def test_stage5_project_keyboard_enter_picks_the_first_row_and_escape_closes(pg, part, server):
    pid, name = part
    project = _project(server, f"Klawiatura {pg.viewport_size['width']}", "idea")
    seen = _card_window(pg, pid)
    pg.fill("#ch-project-q", "klawiatura")
    pg.wait_for_timeout(80)
    pg.focus("#ch-project-q")
    pg.keyboard.press("ArrowDown")
    assert pg.evaluate("document.activeElement.dataset.act") == "ch-project-pick"
    pg.keyboard.press("ArrowUp")
    assert pg.evaluate("document.activeElement.id") == "ch-project-q"
    pg.keyboard.press("Enter")
    posts = _wait(pg, seen, "POST", rf"/api/hub/projects/{project['id']}/items")
    assert len(posts) == 1
    pg.wait_for_function("document.getElementById('sheet').hidden")
    # Escape closes without a write (no question about the search text)
    pg.locator("#view .ptoolbar [data-act=menu-open]").first.click()
    pg.wait_for_selector("#menu .menu")
    _tap(pg, pg.locator("#menu [data-act=to-project]"))
    pg.wait_for_selector("#ch-project-q")
    pg.fill("#ch-project-q", "kla")
    pg.keyboard.press("Escape")
    pg.wait_for_function("document.getElementById('sheet').hidden")
    assert pg.locator("#sheet .discard").count() == 0
    assert len(_writes(seen, "POST", rf"/api/hub/projects/{project['id']}/items")) == 1


# --- the other two places ---------------------------------------------------------------------------


def test_stage5_project_the_part_preview_has_the_same_menu_item(pg, part, server):
    pid, name = part
    project = _project(server, f"Podglad {pg.viewport_size['width']}")
    seen = _seen(pg)
    _go(pg, f"#/find?q={quote(name)}")
    pg.wait_for_selector(f"[data-act=part-peek][data-v='{pid}']")
    # (a tap in the middle of the row may land on the name link, which goes to the full card)
    pg.locator(f"[data-act=part-peek][data-v='{pid}']").first.evaluate("(el) => el.click()")
    pg.wait_for_selector("#sheet .peekcard .ptoolbar [data-act=menu-open]")
    pg.locator("#sheet .peekcard .ptoolbar [data-act=menu-open]").first.click()
    pg.wait_for_selector("#menu .menu")
    _tap(pg, pg.locator("#menu [data-act=to-project]"))
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-project'")
    pg.wait_for_selector(f"{ROW}[data-v='{project['id']}']")
    _pick(pg, project["id"])
    posts = _wait(pg, seen, "POST", rf"/api/hub/projects/{project['id']}/items")
    assert len(posts) == 1 and posts[0][1]["part_id"] == pid


def test_stage5_project_you_have_it_card_has_a_quiet_button_and_rows_do_not(pg, part, server):
    pid, name = part
    project = _project(server, f"Masz to {pg.viewport_size['width']}")
    seen = _seen(pg)
    _go(pg, f"#/find?q={quote(name)}")
    pg.wait_for_selector(".tophit")
    button = pg.locator(".tophit [data-act=to-project]")
    assert button.count() == 1 and "quiet" in button.get_attribute("class").split() and "pri" not in button.get_attribute("class").split()
    assert button.inner_text().strip() == "Do projektu…"
    assert pg.locator("#view [data-act=to-project]").count() == 1  # nothing in any row
    pri = pg.evaluate("() => [...document.querySelectorAll('.tophit .btn.pri')].filter((e) => e.checkVisibility()).length")
    assert pri == 1
    _tap(pg, button)
    pg.wait_for_function("hub.state.sheet?.kind === 'choose-project'")
    assert name in pg.locator("#sheet p.sm.mut").first.inner_text()
    pg.wait_for_selector(f"{ROW}[data-v='{project['id']}']")
    _pick(pg, project["id"])
    posts = _wait(pg, seen, "POST", rf"/api/hub/projects/{project['id']}/items")
    assert len(posts) == 1 and posts[0][1] == {"wanted": name, "qty": 1, "part_id": pid}


# --- English, and the phone's free corner -------------------------------------------------------------


def test_stage5_project_english_texts_and_nothing_under_the_chat_button(lphone, part, server):
    pid, name = part
    _project(server, "English one")
    lphone.evaluate("() => localStorage.setItem('hub-lang', 'en')")
    lphone.reload()
    lphone.wait_for_function("() => window.hub && window.hub.t('common.back') === 'Back'")
    _go(lphone, f"#/part/{pid}")
    lphone.wait_for_selector("#view .ptoolbar [data-act=menu-open]")
    lphone.locator("#view .ptoolbar [data-act=menu-open]").first.tap()
    lphone.wait_for_selector("#menu .menu")
    assert lphone.locator("#menu [data-act=to-project]").inner_text().strip() == "To a project…"
    lphone.locator("#menu [data-act=to-project]").tap()
    lphone.wait_for_function("hub.state.sheet?.kind === 'choose-project'")
    lphone.wait_for_selector(ROW)
    assert lphone.locator("#sheet h2").inner_text() == "To a project"
    assert lphone.locator("#sheet [data-act=ch-project-new-open]").inner_text().strip() == "New project…"
    fab = lphone.evaluate("() => { const e = document.querySelector('.chat-fab'); return e && e.checkVisibility() ? e.getBoundingClientRect().toJSON() : null; }")
    if fab:
        for sel in ("#ch-project-q", "#ch-project-n", "#sheet [data-act=ch-project-new-open]"):
            r = lphone.locator(sel).evaluate("(e) => e.getBoundingClientRect().toJSON()")
            hit = not (r["right"] <= fab["left"] or fab["right"] <= r["left"] or r["bottom"] <= fab["top"] or fab["bottom"] <= r["top"])
            assert not hit, (sel, r, fab)
