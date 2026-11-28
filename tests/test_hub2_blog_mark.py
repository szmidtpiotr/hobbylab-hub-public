"""P8.9a: "Material for the blog" marks (docs/material-na-bloga-hub2.md).

Server: toggle / list / caption / export on the real routes of a throw-away hub (the fixture of
`tests/test_hub2_chat_e2e.py`). Browser: the switch in the "⋯" menu of a part photo and of a
project, the list with its filter and export, 390 px. Skipped when Chromium is missing."""

import sqlite3

import pytest

from tests.test_hub2_chat_e2e import (  # noqa: F401  (fixtures are used by name)
    _page,
    a_test_part,
    browser,
    live,
)

API = "/api/hub/blog-marks"


@pytest.fixture(autouse=True)
def clean(live):
    def wipe():
        live.api(API)  # makes sure the table exists
        conn = sqlite3.connect(live.store_path)
        conn.execute("DELETE FROM blog_mark")
        conn.execute("DELETE FROM media WHERE name = 'blog-test.jpg'")
        conn.execute("DELETE FROM project WHERE name = 'Projekt blogowy'")
        conn.commit()
        conn.close()

    wipe()
    yield
    wipe()


def seed(live):
    """A part photo and a project; returns (part_id, media_id, project_id)."""
    part = a_test_part(live)
    conn = sqlite3.connect(live.store_path)
    media = conn.execute(
        "INSERT INTO media (owner_kind, owner_id, name, kind, url, image) VALUES ('part', ?, 'blog-test.jpg', 'photo',"
        " '/api/warsztat/photo/blog-test.jpg', 1)", (part,)).lastrowid
    project = conn.execute("INSERT INTO project (name) VALUES ('Projekt blogowy')").lastrowid
    conn.commit()
    conn.close()
    return part, media, project


def put(live, kind, ref, on=True, **extra):
    return live.api(API, "PUT", {"kind": kind, "ref": str(ref), "on": on, **extra})


# --- server ---------------------------------------------------------------------


def test_toggle_is_idempotent_and_validates_the_thing(live):
    part, media, project = seed(live)
    status, out = put(live, "part", media)
    assert status == 200 and out["on"] and f"part:{media}" in out["keys"]
    assert put(live, "part", media)[1]["id"] == out["id"]  # a second "on" changes nothing
    assert put(live, "bench", "z14")[1]["keys"].count("bench:Z14") == 1  # the bench number is upper-cased
    assert put(live, "project", project)[0] == 200
    assert put(live, "project", 999999)[0] == 404
    assert put(live, "bench", "not-a-photo")[0] == 404
    assert put(live, "nonsense", 1)[0] == 400
    status, out = put(live, "part", media, on=False)
    assert status == 200 and not out["on"] and f"part:{media}" not in out["keys"]


def test_list_filters_caption_defaults_and_edit(live):
    part, media, project = seed(live)
    put(live, "part", media)
    put(live, "bench", "Z14", caption="  Płytka   na stole ")
    put(live, "project", project)
    status, out = live.api(API)
    assert status == 200 and out["total"] == 3 and out["counts"] == {"part": 1, "bench": 1, "project": 1}
    by_kind = {m["kind"]: m for m in out["marks"]}
    assert by_kind["bench"]["caption"] == "Płytka na stole"  # whitespace collapsed
    assert by_kind["project"]["caption"] == "Projekt blogowy"  # the default is the name
    assert by_kind["part"]["caption"].startswith("Testowy rezystor")
    assert [m["kind"] for m in live.api(API + "?kind=project")[1]["marks"]] == ["project"]
    assert live.api(API + "?kind=zzz")[0] == 400
    status, edited = live.api(f"{API}/{by_kind['project']['id']}", "PATCH", {"caption": "Moja wersja"})
    assert status == 200 and edited["caption"] == "Moja wersja"
    assert [m["caption"] for m in live.api(API + "?kind=project")[1]["marks"]] == ["Moja wersja"]
    # emptying the caption goes back to the default name
    live.api(f"{API}/{by_kind['project']['id']}", "PATCH", {"caption": " "})
    assert live.api(API + "?kind=project")[1]["marks"][0]["caption"] == "Projekt blogowy"


def test_deleted_thing_drops_out_of_the_list(live):
    _, _, project = seed(live)
    put(live, "project", project)
    conn = sqlite3.connect(live.store_path)
    conn.execute("DELETE FROM project WHERE id = ?", (project,))
    conn.commit()
    conn.close()
    assert live.api(API)[1]["total"] == 0


def test_export_is_markdown_with_absolute_links_and_remembers_what_went(live):
    import urllib.request

    part, media, project = seed(live)
    put(live, "part", media, caption="Rezystor [test]")
    put(live, "bench", "Z14", caption="Płytka")
    put(live, "project", project)

    def export(query=""):
        with urllib.request.urlopen(live.base + f"{API}/export{query}") as r:  # noqa: S310
            return r.headers, r.read().decode()

    headers, text = export()
    assert headers["content-type"].startswith("text/markdown")
    base = live.settings.public_base_url
    assert text.startswith("# Materiał na bloga")
    assert f"- [Rezystor (test)]({base}/api/warsztat/photo/blog-test.jpg) — zdjęcie części: part #{part}" in text
    assert f"- [Płytka]({base}/api/hub/modules/camera/call/photos/Z14.jpg) — zdjęcie ze stołu: bench photo Z14" in text
    assert f"- [Projekt blogowy]({base}/hub2/#/project/{project}) — projekt: project #{project}" in text
    assert "[Płytka]" in export("?kind=bench")[1] and "Rezystor" not in export("?kind=bench")[1]
    _, english = export("?lang=en")
    assert english.startswith("# Material for the blog") and "bench photo: bench photo Z14" in english
    ids = headers["x-mark-ids"].split(",")
    assert live.api(f"{API}/exported", "POST", {"ids": [int(i) for i in ids[:2]]})[1]["marked"] == 2
    fresh = live.api(API + "?unexported=1")[1]["marks"]
    assert len(fresh) == 1 and str(fresh[0]["id"]) == ids[2]
    assert "Nic nie oznaczono" not in export("?unexported=1")[1]


# --- browser --------------------------------------------------------------------


@pytest.fixture
def desk(browser, live):  # noqa: F811
    page = _page(browser, live, viewport={"width": 1440, "height": 900})
    yield page
    page.context.close()


@pytest.fixture
def phone(browser, live):  # noqa: F811
    page = _page(browser, live, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    yield page
    page.context.close()


def open_card_menu(page):
    page.locator("#view [aria-controls=menu-pop][data-v^=card-more]").first.click()
    page.wait_for_selector("#menu-pop [data-act=blog-mark]")


def open_menu(page, trigger):
    page.locator(trigger).click()
    page.wait_for_selector("#menu-pop [data-act=blog-mark]")


def test_mark_from_a_part_photo_and_a_project_then_list_filter_export(desk, live, tmp_path):
    part, media, project = seed(live)
    desk.goto(desk.base + f"#/part/{part}")
    desk.wait_for_selector(".phero .pframe")
    open_card_menu(desk)
    item = desk.locator("#menu-pop [data-act=blog-mark]")
    assert item.get_attribute("aria-checked") == "false" and "Zdjęcie jako materiał na bloga" in item.inner_text()
    item.click()
    desk.wait_for_selector("#toast:not([hidden])")
    assert "Oznaczono" in desk.locator("#toast").inner_text()
    assert [m["kind"] for m in live.api(API)[1]["marks"]] == ["part"]
    # reversible from the same menu: now it is on
    open_card_menu(desk)
    assert desk.locator("#menu-pop [data-act=blog-mark]").get_attribute("aria-checked") == "true"
    desk.keyboard.press("Escape")

    desk.goto(desk.base + f"#/project/{project}")
    desk.wait_for_selector("#mt-project-more")
    open_menu(desk, "#mt-project-more")
    desk.locator("#menu-pop [data-act=blog-mark]").click()
    desk.wait_for_function("hub.state && document.querySelector('#toast') && document.querySelector('#toast').textContent.includes('Oznaczono')")
    assert sorted(m["kind"] for m in live.api(API)[1]["marks"]) == ["part", "project"]

    # the list: reachable from the Start screen's side column
    desk.goto(desk.base + "#/start")
    desk.wait_for_selector("a.startblog")
    desk.wait_for_function("document.querySelector('a.startblog').textContent.includes('(2)')")
    desk.locator("a.startblog").click()
    desk.wait_for_selector(".blog-row")
    assert desk.locator(".blog-row").count() == 2
    assert desk.locator("[data-blog-cap]").first.is_visible()
    desk.locator("[data-act=blog-kind][data-v=project]").click()
    desk.wait_for_function("document.querySelectorAll('.blog-row').length === 1")
    assert "Projekt blogowy" in desk.locator("[data-blog-cap]").input_value()
    desk.locator("[data-act=blog-kind][data-v=project]").click()  # the same chip again clears it
    desk.wait_for_function("document.querySelectorAll('.blog-row').length === 2")

    # caption edited inline reaches the server and the export
    field = desk.locator("[data-blog-cap]").nth(0)
    field.fill("Podpis z listy")
    field.blur()
    desk.wait_for_function("[...document.querySelectorAll('[data-blog-cap]')].some(i => i.value === 'Podpis z listy')")
    assert any(m["caption"] == "Podpis z listy" for m in live.api(API)[1]["marks"])

    with desk.expect_download() as info:
        desk.locator("[data-act=blog-download]").click()
    path = tmp_path / "out.md"
    info.value.save_as(path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Materiał na bloga") and "Podpis z listy" in text
    assert f"{live.settings.public_base_url}/hub2/#/project/{project}" in text
    # what went out is remembered: "only not exported" now shows nothing
    desk.locator("[data-act=blog-fresh]").click()
    desk.wait_for_selector(".empty")
    desk.locator("[data-act=blog-fresh]").click()

    # unmarking in the list: the row leaves, the toast brings it back with its caption
    desk.wait_for_selector(".blog-row")
    desk.locator(".blog-row [data-act=blog-mark]").first.click()
    desk.wait_for_function("document.querySelectorAll('.blog-row').length === 1")
    desk.locator("#toast [data-act=blog-mark]").click()
    desk.wait_for_function("document.querySelectorAll('.blog-row').length === 2")
    assert any(m["caption"] == "Podpis z listy" for m in live.api(API)[1]["marks"])


def test_list_works_at_phone_width_in_both_themes(phone, live):
    part, media, project = seed(live)
    put(live, "part", media, caption="Bardzo długi podpis zdjęcia części, który nie może rozpychać ekranu na telefonie " * 2)
    put(live, "project", project)
    for theme in ("light", "dark"):
        phone.add_init_script(f"localStorage.setItem('hub-theme','{theme}')")
        phone.goto(phone.base + "#/blog")
        phone.wait_for_selector(".blog-row")
        assert phone.locator(".blog-row").count() == 2
        assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert phone.locator("[data-act=blog-copy]").is_visible()
