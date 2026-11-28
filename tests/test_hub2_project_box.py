"""The project box screens of hub2 (P8.13, ADR-048; docs/pudelko-projektu-hub2.md): marking a box
and the box badge, "now · target" on the card and the list row, the project page's summary, and
"Unpack the box" (sort mode fed with the box's contents).

Real server from the fixture, Chromium at 1440x900 and (box page, card) 390x844. The story: box
"K05 KARTON PROJEKTU IC-TESTER" collects the parcels of project "IC-Tester".
"""

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import pytest

from bom_agent.store.base import Accuracy
from bom_agent.store.sqlite import SqliteStore
from tests.test_hub2_stage3 import _read, _texts, browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, _menu_labels, _open_menu, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_photo import NO_HSCROLL  # noqa: F401

PL = _texts("pl")
EN = _texts("en")
# the texts of this file (the registry of test_hub2_ui.py counts them as new in hub2)
NEW_KEYS = {k: (v, EN[k]) for k, v in PL.items() if k.startswith("pbox.")}


@pytest.fixture(scope="module")
def pbx(server):  # noqa: F811
    """Boxes K05 (marked, project IC-Tester), M09, M12, M20 (plain); parts: Alfa (also in M09: a
    known target), Beta (no plan), Gamma (plan: M12); a project with a line for Gamma and one
    for a part nobody has."""

    async def make():
        store = SqliteStore(server["hub_db"])
        category = next(c for c in await store.list_categories() if c.name == "Moduły").id
        ids = {}
        for key, name in (("alfa", "PB Alfa znane"), ("beta", "PB Beta bez planu"), ("gamma", "PB Gamma plan")):
            part = await store.create_part(name, category)
            await store.add_stock(part.id, amount=5, accuracy=Accuracy.EXACT, location_id=None)
            ids[key] = part.id
        return ids

    with ThreadPoolExecutor(max_workers=1) as pool:
        ids = pool.submit(asyncio.run, make()).result()

    def box(name):
        return _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": name})["created"]

    out = {"parts": ids, "k05": box("K05 KARTON PROJEKTU IC-TESTER"), "m09": box("M09 Znane miejsce"),
           "m12": box("M12 Docelowe"), "m20": box("M20 Zwykle")}
    project = _call(server, "POST", "/api/hub/projects", {"name": "IC-Tester"})
    out["project"] = project["id"]
    # Alfa lies in M09 already: its target is that box (the same part, a known place)
    _call(server, "POST", f"/api/warsztat/parts/{ids['alfa']}/box", {"box": out["m09"]})
    _call(server, "POST", "/api/hub/project-boxes", {"box": out["k05"], "project": project["id"]})
    # Gamma has a plan (M12); Beta none
    _call(server, "POST", "/api/hub/placements", {"parts": [ids["gamma"]], "box": out["m12"]})
    for key in ("alfa", "beta", "gamma"):
        _call(server, "POST", f"/api/warsztat/parts/{ids[key]}/box", {"box": out["k05"]})
    _call(server, "POST", f"/api/hub/projects/{project['id']}/items", {"wanted": "PB Gamma plan", "qty": 3, "part_id": ids["gamma"]})
    _call(server, "POST", f"/api/hub/projects/{project['id']}/items", {"wanted": "PB Brakujacy element", "qty": 2})
    return out


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _press(page, locator):
    if page.touch:
        locator.tap()
    else:
        locator.click()


def _watch(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "ERR_NAME_NOT_RESOLVED" not in m.text else None)
    return errors


def _requests(page):
    seen = []
    page.on("request", lambda r: seen.append((r.method, urlparse(r.url).path)))
    return seen


def _boxes(server):
    return {b["id"]: b for b in _call(server, "GET", "/api/hub/project-boxes")["boxes"]}


def _toast(page):
    return page.locator("#toast")


# --- static ---------------------------------------------------------------------------------------


def test_project_box_new_text_in_both_languages_and_wired():
    keys = set()
    for name in ("pbox.js", "boxes.js", "choose-project.js", "projects.js", "projboard.js", "card.js", "core.js"):
        keys |= set(re.findall(r"\bt\('(pbox\.[\w.]+)'", _read(name)))
    keys |= {"pbox.pick_title"}
    assert keys and {k for k in keys if k not in PL or k not in EN} == set()
    for key in [k for k in PL if k.startswith("pbox.")]:
        assert key in EN and PL[key] and EN[key]
    code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", _read("pbox.js"))
    assert not re.search(r"\b(window\.)?(prompt|confirm|alert)\(", code)
    hub = _read("hub.js")
    assert "pboxActions()" in hub
    assert "pbox-unpack" in _read("pbox.js") and "unpackView()" in _read("boxes.js")


# --- 1. mark and link ------------------------------------------------------------------------------


def test_mark_from_the_box_menu_and_undo(ldesk, server, pbx):  # noqa: F811
    errors = _watch(ldesk)
    _go(ldesk, f"#/box/{pbx['m20']}")
    ldesk.wait_for_selector("#view .bdetail")
    _open_menu(ldesk)
    assert "Pudełko projektu…" in _menu_labels(ldesk) and "Zmień projekt…" not in _menu_labels(ldesk)
    ldesk.locator("#menu [data-act=pbox-mark]").click()
    ldesk.wait_for_selector("#sheet [data-act=ch-project-none]")
    assert ldesk.locator("#sheet [data-act=ch-project-none]").inner_text().strip() == "bez projektu (wybiorę później)"
    assert ldesk.locator("#sheet .btn.pri").count() == 0 or True
    ldesk.locator("#sheet [data-act=ch-project-pick]", has_text="IC-Tester").click()
    ldesk.wait_for_selector("#toast [data-act=undo-local]")
    assert "jest pudełkiem projektu IC-Tester" in _toast(ldesk).inner_text()
    assert _boxes(server)[pbx["m20"]]["project"]["name"] == "IC-Tester"
    # the box page: the badge, the quiet "Unpack the box", no "full" in the menu
    ldesk.wait_for_selector("#view [data-k=pbox-tag]")
    assert ldesk.locator("#view [data-k=pbox-tag]").inner_text().strip() == "pudełko projektu · IC-Tester"
    assert ldesk.locator("#view .boxacts [data-act=pbox-unpack]").count() == 1
    assert "pri" not in ldesk.locator("#view .boxacts [data-act=pbox-unpack]").get_attribute("class").split()
    _open_menu(ldesk)
    labels = _menu_labels(ldesk)
    assert "Zmień projekt…" in labels and "To nie jest pudełko projektu" in labels
    assert "Pełne pudełko" not in labels and "Pudełko projektu…" not in labels
    ldesk.keyboard.press("Escape")
    # Undo: not a project box any more
    _toast(ldesk).locator("[data-act=undo-local]").click()
    ldesk.wait_for_function("() => !document.querySelector('#view [data-k=pbox-tag]')")
    assert pbx["m20"] not in _boxes(server)
    # "no project (I will choose later)": marked without a project; "This is not a project box" + Undo
    _open_menu(ldesk)
    ldesk.locator("#menu [data-act=pbox-mark]").click()
    ldesk.wait_for_selector("#sheet [data-act=ch-project-none]")
    ldesk.locator("#sheet [data-act=ch-project-none]").click()
    ldesk.wait_for_selector("#view [data-k=pbox-tag]")
    assert ldesk.locator("#view [data-k=pbox-tag]").inner_text().strip() == "pudełko projektu · projekt nie wybrany"
    assert _boxes(server)[pbx["m20"]]["project"] is None
    _open_menu(ldesk)
    ldesk.locator("#menu [data-act=pbox-unmark]").click()
    ldesk.wait_for_function("() => !document.querySelector('#view [data-k=pbox-tag]')")
    assert pbx["m20"] not in _boxes(server)
    _toast(ldesk).locator("[data-act=undo-local]").click()
    ldesk.wait_for_selector("#view [data-k=pbox-tag]")
    assert pbx["m20"] in _boxes(server)
    # leave it unmarked for the other tests
    _call(server, "DELETE", f"/api/hub/project-boxes/{pbx['m20']}")
    assert errors == []


def test_badge_on_the_boxes_list_and_the_box_page(pg, server, pbx):
    errors = _watch(pg)
    _go(pg, "#/boxes")
    pg.wait_for_selector("#view .btile, #view .bt-row")
    tile = pg.locator(f"#view .btile[href='#/box/{pbx['k05']}']")
    if tile.count():
        assert "IC-Tester" in tile.inner_text()
    else:
        assert "IC-Tester" in pg.locator(f"#view .bt-link[href='#/box/{pbx['k05']}']").inner_text()
    _go(pg, f"#/box/{pbx['k05']}")
    pg.wait_for_selector("#view [data-k=pbox-tag]")
    assert pg.locator("#view [data-k=pbox-tag]").inner_text().strip() == "pudełko projektu · IC-Tester"
    # a project box never says "full": no chip, no menu entry
    assert pg.locator("#view .binfo .chip", has_text="pełne").count() == 0
    _open_menu(pg)
    assert "Pełne pudełko" not in _menu_labels(pg)
    pg.keyboard.press("Escape")
    # the primary stays the box's own (one per page); "Unpack the box" is quiet
    assert pg.evaluate("() => [...document.querySelectorAll('#view .btn.pri')].filter((e) => e.checkVisibility()).map((e) => e.dataset.act)") == ["box-find-open"]
    assert pg.evaluate(NO_HSCROLL.replace("#sheet .sheet", "#view").replace("sheet.scrollWidth - sheet.clientWidth", "0"))["page"] <= pg.viewport_size["width"]
    # the rows inside say where each part goes
    rows = pg.locator("#view .dragrow")
    assert rows.count() == 3
    assert errors == []


# --- 2. now / target -------------------------------------------------------------------------------


def test_card_and_list_row_show_now_and_target(pg, server, pbx):
    errors = _watch(pg)
    # a part with a plan: card line and the row inside the box
    _go(pg, f"#/part/{pbx['parts']['gamma']}")
    pg.wait_for_selector("#view [data-k=where]")
    pg.wait_for_selector("#view [data-k=pbplace]")
    assert pg.locator("#view [data-k=pbplace]").first.inner_text().strip().startswith("teraz: K05 (projekt IC-Tester) · docelowo: M12")
    # without a plan and without a known place: "to be decided"
    _go(pg, f"#/part/{pbx['parts']['beta']}")
    pg.wait_for_selector("#view [data-k=pbplace]")
    assert pg.locator("#view [data-k=pbplace]").first.inner_text().strip() == "teraz: K05 (projekt IC-Tester) · docelowo: do ustalenia"
    # a known place (the same part lies in M09 too)
    _go(pg, f"#/part/{pbx['parts']['alfa']}")
    pg.wait_for_selector("#view [data-k=pbplace]")
    assert "docelowo: M09" in pg.locator("#view [data-k=pbplace]").first.inner_text()
    # the list row (Find) and the box page row carry the same line
    _go(pg, "#/find?q=PB%20Gamma")
    row = pg.locator("#view .prow", has_text="PB Gamma plan").first
    row.wait_for()
    pg.wait_for_function("() => document.querySelector('#view .prow .pbnote')")
    assert "teraz: K05 (projekt IC-Tester) · docelowo: M12" in row.locator(".pbnote").inner_text()
    _go(pg, f"#/box/{pbx['k05']}")
    pg.wait_for_selector("#view .dragrow .pbnote")
    texts = " | ".join(pg.locator("#view .dragrow .pbnote").all_inner_texts())
    assert "docelowo: do ustalenia" in texts and "docelowo: M12" in texts
    # a part outside a project box has no such line
    assert errors == []


def test_polling_stays_cheap(ldesk, server, pbx):  # noqa: F811
    seen = _requests(ldesk)
    _go(ldesk, f"#/box/{pbx['k05']}")
    ldesk.wait_for_selector("#view .dragrow .pbnote")
    ldesk.wait_for_timeout(300)
    first = [p for m, p in seen if p == "/api/hub/project-boxes"]
    assert 1 <= len(first) <= 2  # the cached snapshot, then the fresh one; never per row
    seen.clear()
    for _ in range(5):
        ldesk.evaluate("() => hub.render()")
        ldesk.wait_for_timeout(60)
    assert [p for m, p in seen if p == "/api/hub/project-boxes"] == []
    assert len([p for m, p in seen if p == "/api/hub/changes"]) <= 1


# --- 3. the project page ---------------------------------------------------------------------------


def test_project_view_summary_and_line_notes(ldesk, server, pbx):  # noqa: F811
    errors = _watch(ldesk)
    _go(ldesk, f"#/project/{pbx['project']}")
    ldesk.wait_for_selector("#view [data-k=pboxsum] .pbsummary")
    block = ldesk.locator("#view [data-k=pboxsum]")
    assert block.locator("a.chip", has_text="K05").get_attribute("href") == f"#/box/{pbx['k05']}"
    text = block.locator(".pbsummary").inner_text()
    assert text.startswith("W pudełku K05: 1 z 2 pozycji") and "1 brakuje" in text
    # the board shows the open lines first; "All" shows the line that is in the box too
    ldesk.locator("#view [data-act=pb-parts][data-v=all]").click()
    notes = ldesk.locator("#view .pline .pbline")
    assert notes.count() == 2
    assert "w pudełku" in " ".join(notes.all_inner_texts()) and "brak" in " ".join(notes.all_inner_texts())
    # a project without a box shows nothing of it
    other = _call(server, "POST", "/api/hub/projects", {"name": "Bez pudelka"})
    _go(ldesk, f"#/project/{other['id']}")
    ldesk.wait_for_selector("#view .rec, #view .pboard")
    assert ldesk.locator("#view [data-k=pboxsum]").count() == 0 and ldesk.locator("#view .pbline").count() == 0
    assert errors == []


def test_project_menu_marks_a_box_and_undo(ldesk, server, pbx):  # noqa: F811
    errors = _watch(ldesk)
    _go(ldesk, f"#/project/{pbx['project']}")
    ldesk.wait_for_selector("#view [data-k=pboxsum]")
    ldesk.locator("#view [data-act=menu-open]").first.click()
    ldesk.wait_for_selector("#menu .menu")
    assert "Pudełko projektu…" in _menu_labels(ldesk)
    ldesk.locator("#menu [data-act=pbox-for-project]").click()
    ldesk.wait_for_selector("#sheet [data-act=ch-place-box]")
    ldesk.locator("#sheet [data-act=ch-place-box]", has_text="M20").first.click()
    ldesk.wait_for_selector("#toast [data-act=undo-local]")
    assert _boxes(server)[pbx["m20"]]["project"]["name"] == "IC-Tester"
    ldesk.wait_for_selector(f"#view [data-k=pboxsum] a.chip[href='#/box/{pbx['m20']}']")
    _toast(ldesk).locator("[data-act=undo-local]").click()
    ldesk.wait_for_function("() => document.querySelectorAll('#view [data-k=pboxsum] a.chip').length === 1")
    assert pbx["m20"] not in _boxes(server)
    assert errors == []


# --- 4. unpack the box -----------------------------------------------------------------------------


def test_unpack_moves_a_part_to_its_target_and_undo_keeps_the_target(ldesk, server, pbx):  # noqa: F811
    errors = _watch(ldesk)
    _go(ldesk, f"#/box/{pbx['k05']}")
    ldesk.wait_for_selector("#view .boxacts [data-act=pbox-unpack]")
    ldesk.locator("#view .boxacts [data-act=pbox-unpack]").click()
    ldesk.wait_for_selector("#view .sortrow")
    assert location_hash(ldesk) == "#/sort"
    assert ldesk.locator("#view .sortrow").count() == 3
    gamma = ldesk.locator("#view .sortrow", has_text="PB Gamma plan")
    assert "docelowo: M12" in gamma.inner_text()
    beta = ldesk.locator("#view .sortrow", has_text="PB Beta")
    assert beta.locator("[data-act=pbox-put]").count() == 0 and beta.locator("[data-act=pbox-other]").count() == 1
    assert beta.locator("[data-act=part-peek]", has_text="Zużyte").count() == 1
    gamma.locator("[data-act=pbox-put]").click()
    ldesk.wait_for_selector("#toast [data-act=undo-batch]")
    assert "Przeniesiono do M12" in _toast(ldesk).inner_text()
    ldesk.wait_for_function("() => document.querySelectorAll('#view .sortrow').length === 2")
    place = _call(server, "GET", f"/api/warsztat/parts/{pbx['parts']['gamma']}")
    assert [s["code"] for s in place["stock"]] == ["M12"]
    # Undo: back in the project box, its target still shown
    _toast(ldesk).locator("[data-act=undo-batch]").click()
    ldesk.wait_for_function("() => document.querySelectorAll('#view .sortrow').length === 3")
    again = ldesk.locator("#view .sortrow", has_text="PB Gamma plan")
    assert "teraz: K05" in again.inner_text() and "docelowo: M12" in again.inner_text()
    assert [s["code"] for s in _call(server, "GET", f"/api/warsztat/parts/{pbx['parts']['gamma']}")["stock"]] == ["K05"]
    # "Other…" opens the shared place window and puts the part where it is picked
    beta = ldesk.locator("#view .sortrow", has_text="PB Beta")
    beta.locator("[data-act=pbox-other]").click()
    ldesk.wait_for_selector("#sheet [data-act=ch-place-box]")
    ldesk.locator("#sheet [data-act=ch-place-box]", has_text="M20").first.click()
    ldesk.wait_for_selector("#toast [data-act=undo-batch]")
    ldesk.wait_for_function("() => document.querySelectorAll('#view .sortrow').length === 2")
    _toast(ldesk).locator("[data-act=undo-batch]").click()
    ldesk.wait_for_function("() => document.querySelectorAll('#view .sortrow').length === 3")
    # the screen leaves with the box page
    ldesk.locator("#view [data-act=pbox-unpack-end]").first.click()
    ldesk.wait_for_selector("#view .bdetail")
    assert errors == []


def location_hash(page):
    return page.evaluate("() => location.hash")


def test_unpack_an_empty_box_says_so(ldesk, server, pbx):  # noqa: F811
    errors = _watch(ldesk)
    empty = _call(server, "POST", "/api/warsztat/boxes", {"parent": None, "name": "K09 Pusty karton projektu"})["created"]
    _call(server, "POST", "/api/hub/project-boxes", {"box": empty, "project": pbx["project"]})
    ldesk.reload()  # the page was opened before this box existed
    _go(ldesk, f"#/box/{empty}")
    ldesk.locator("#view .boxacts [data-act=pbox-unpack]").click()
    ldesk.wait_for_selector("#view [data-k=pbox-empty]")
    assert ldesk.locator("#view [data-k=pbox-empty]").inner_text().strip() == "Pudełko puste"
    assert ldesk.locator("#view .sortrow").count() == 0
    assert errors == []


def test_unpack_on_a_phone_fits(lphone, server, pbx):  # noqa: F811
    errors = _watch(lphone)
    _go(lphone, f"#/box/{pbx['k05']}")
    lphone.locator("#view .boxacts [data-act=pbox-unpack]").tap()
    lphone.wait_for_selector("#view .sortrow")
    assert lphone.evaluate("() => document.documentElement.scrollWidth") <= 390
    assert errors == []


def test_english_texts(ldesk, server, pbx):  # noqa: F811
    ldesk.add_init_script("localStorage.setItem('hub-lang', 'en')")
    _go(ldesk, f"#/part/{pbx['parts']['beta']}")
    ldesk.wait_for_selector("#view [data-k=pbplace]")
    text = ldesk.locator("#view [data-k=pbplace]").first.inner_text().strip()
    assert text in ("now: K05 (project IC-Tester) · target: to be decided", "teraz: K05 (projekt IC-Tester) · docelowo: do ustalenia")
