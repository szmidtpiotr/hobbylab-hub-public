"""Stage 8C, P8.7: the result of a DIP IC test is saved with the part.

* server: the `measurement` table holds it (kind `ic_test`), for a part or one of its units; the card payload
  and `part_details` (assistant) mention the latest result and how many older ones there are;
* browser: the card's "IC test" block, and "Save with a part…" on the tester screen (the tester module is
  faked the way the other tester tests do it): through the shared part finder, through the unit question,
  and in one tap when the tester was opened for a part.
"""

import pytest
from fastapi.testclient import TestClient

from bom_agent import mcp_server
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample
from tests.test_hub2_stage3 import browser, server  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, ldesk  # noqa: F401
from tests.test_hub2_stage7_pkg3 import _tester_rig

GOOD = {"verdict": "good", "chip": "74HC00", "tested_with": "test", "summary": "74HC00 działa", "run": 3, "seconds": 2.5}
BAD = {"verdict": "bad", "chip": "74HC00", "tested_with": "test", "run": 4}


# --- server -------------------------------------------------------------------------------


@pytest.fixture
async def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    with TestClient(app) as client:
        yield client, store


def test_nothing_saved_means_nothing_shown(rig):
    client, _ = rig
    assert client.get("/api/hub/parts/126/ic-tests").json() == {"latest": None, "history": [], "count": 0}
    assert client.get("/api/warsztat/parts/126").json()["ic_tests"]["count"] == 0
    assert client.get("/api/hub/parts/99999/ic-tests").status_code == 404


def test_save_for_a_part_and_read_it_back(rig):
    client, _ = rig
    out = client.post("/api/hub/parts/126/ic-tests", json=GOOD)
    assert out.status_code == 200
    body = out.json()
    assert body["count"] == 1 and body["batch"]
    latest = body["latest"]
    assert (latest["verdict"], latest["chip"], latest["unit"], latest["run"]) == ("good", "74HC00", "", 3)
    client.post("/api/hub/parts/126/ic-tests", json=BAD)
    got = client.get("/api/hub/parts/126/ic-tests").json()
    assert got["latest"]["verdict"] == "bad" and got["count"] == 2
    assert [x["verdict"] for x in got["history"]] == ["good"]
    # the card carries it, and it is not mixed into the part's tester parameters
    card = client.get("/api/warsztat/parts/126").json()
    assert card["ic_tests"]["latest"]["verdict"] == "bad"
    assert not any("układu" in p["name"] or "74HC00" in str(p.get("value")) for p in card["params"])
    # a wrong verdict is refused
    assert client.post("/api/hub/parts/126/ic-tests", json={**GOOD, "verdict": "great"}).status_code == 422


def test_save_for_a_unit_and_the_wrong_unit(rig):
    client, _ = rig
    unit = client.post("/api/hub/parts/126/units", json={"count": 1}).json()["added"][0]
    other = client.post("/api/hub/parts/127/units", json={"count": 1}).json()["added"][0]
    out = client.post("/api/hub/parts/126/ic-tests", json={**GOOD, "unit_id": unit["id"]}).json()
    assert out["latest"]["unit_id"] == unit["id"] and out["latest"]["unit"] == unit["label"]
    # a unit of another part is refused, nothing is saved
    assert client.post("/api/hub/parts/126/ic-tests", json={**GOOD, "unit_id": other["id"]}).status_code == 409
    assert client.get("/api/hub/parts/126/ic-tests").json()["count"] == 1
    # the unit's own card lists it as a measurement of its kind
    history = client.get(f"/api/hub/units/{unit['id']}").json()["history"]
    assert [m["kind"] for m in history] == ["ic_test"]


def test_save_is_undoable(rig):
    client, _ = rig
    batch = client.post("/api/hub/parts/126/ic-tests", json=GOOD).json()["batch"]
    assert client.post(f"/api/history/{batch}/undo").status_code in (200, 204)
    assert client.get("/api/hub/parts/126/ic-tests").json()["count"] == 0


async def test_part_details_tells_the_assistant(rig):
    client, _ = rig
    before = await mcp_server.mcp.call_tool("part_details", {"part": "#126"})
    assert "Test układu" not in "\n".join(b.text for b in before.content if hasattr(b, "text"))
    client.post("/api/hub/parts/126/ic-tests", json=GOOD)
    client.post("/api/hub/parts/126/ic-tests", json=BAD)
    result = await mcp_server.mcp.call_tool("part_details", {"part": "#126"})
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    assert "Test układu (tester DIP): uszkodzony — jako 74HC00" in text
    assert "(+1 starszych)" in text


# --- browser ------------------------------------------------------------------------------


def _saved(server, part):
    return _call(server, "GET", f"/api/hub/parts/{part}/ic-tests")


def test_the_card_block_shows_latest_and_folded_history(ldesk, server):
    part, bare = server["parts"][1], server["parts"][2]
    for n in range(7):  # more than the five older ones the card keeps
        _call(server, "POST", f"/api/hub/parts/{part}/ic-tests", {**GOOD, "verdict": "good" if n else "bad", "run": n})
    _call(server, "POST", f"/api/hub/parts/{part}/ic-tests", {**BAD, "chip": "74HC02"})
    _go(ldesk, f"#/part/{part}")
    box = ldesk.locator("#view [data-side=ictest]")
    box.wait_for()
    assert "uszkodzony" in box.locator(".ictest-row.big").inner_text()
    assert "jako 74HC02" in box.locator(".ictest-row.big").inner_text()
    old = box.locator("details.ictest-old")
    assert old.get_attribute("open") is None  # folded
    assert "(7)" in old.locator("summary").inner_text()
    assert old.locator(".ictest-row").count() == 5
    assert old.locator("p.mut").count() == 1  # "...and 2 more"
    # a part with no result has no block
    _go(ldesk, f"#/part/{bare}")
    ldesk.wait_for_selector("#view .pcard")
    assert ldesk.locator("#view [data-side=ictest]").count() == 0


def _run_identify(page, hash_="#/module/tester"):
    _tester_rig(page, True)
    page.goto(page.base + hash_)
    page.reload()
    page.wait_for_function("window.hub && hub.state.snap")
    page.wait_for_selector("[data-act=tst-identify]", timeout=8000)
    page.locator("[data-act=tst-identify]").click()
    page.wait_for_selector("#tst-right [data-verdict='7']")


def test_save_with_a_part_through_the_shared_finder(ldesk, server):
    part = server["parts"][2]
    name = "Etap trzy opornik 2"
    _run_identify(ldesk)
    save = ldesk.locator("#tst-right [data-act=tst-save]")
    assert save.inner_text() == "Zapisz przy części…"
    save.click()
    ldesk.wait_for_selector("#ch-part-q")
    ldesk.fill("#ch-part-q", name)
    ldesk.locator("[data-act=ch-part-pick]").first.click()
    ldesk.wait_for_selector("#tst-right [data-tst-saved]")
    assert "#%d" % part in ldesk.locator("#tst-right [data-tst-saved]").inner_text()
    assert ldesk.locator("#tst-right [data-act=tst-save]").count() == 0
    assert "Wynik zapisany" in ldesk.locator("#toast").inner_text()
    got = _saved(server, part)
    assert got["count"] == 1
    assert (got["latest"]["verdict"], got["latest"]["chip"], got["latest"]["with"], got["latest"]["run"]) == ("good", "74HC00", "identify", 7)
    assert ldesk.evaluate("hub.state.sheet") is None


def test_a_part_with_units_asks_which_unit(ldesk, server):
    part = server["parts"][0]
    added = _call(server, "POST", f"/api/hub/parts/{part}/units", {"count": 2})["added"]
    _run_identify(ldesk)
    ldesk.locator("#tst-right [data-act=tst-save]").click()
    ldesk.fill("#ch-part-q", "Etap trzy opornik 0")
    ldesk.locator("[data-act=ch-part-pick]").first.click()
    ldesk.wait_for_selector("#sheet [data-act=tst-unit-pick]")
    ldesk.locator(f"#sheet [data-act=tst-unit-pick][data-v='{added[1]['id']}']").click()
    ldesk.wait_for_selector("#tst-right [data-tst-saved]")
    latest = _saved(server, part)["latest"]
    assert latest["unit_id"] == added[1]["id"] and latest["unit"] == added[1]["label"]


def test_opened_for_a_part_saving_is_one_tap(ldesk, server):
    part = server["parts"][1]
    before = _saved(server, part)["count"]
    _run_identify(ldesk, f"#/module/tester?part={part}")
    save = ldesk.locator("#tst-right [data-act=tst-save]")
    assert save.inner_text() == f"Zapisz przy #{part}"
    save.click()
    ldesk.wait_for_selector("#tst-right [data-tst-saved]")
    assert ldesk.evaluate("hub.state.sheet") is None  # no window in between
    assert _saved(server, part)["count"] == before + 1
    # the card reads it when opened next
    _go(ldesk, f"#/part/{part}")
    ldesk.wait_for_selector("#view [data-side=ictest]")


def test_undo_from_the_toast_brings_the_save_button_back(ldesk, server):
    part = server["parts"][1]
    before = _saved(server, part)["count"]
    _run_identify(ldesk, f"#/module/tester?part={part}")
    ldesk.locator("#tst-right [data-act=tst-save]").click()
    ldesk.wait_for_selector("#tst-right [data-tst-saved]")
    ldesk.locator("#toast [data-act=undo-batch]").click()
    ldesk.wait_for_selector("#tst-right [data-act=tst-save]")
    assert ldesk.locator("#tst-right [data-tst-saved]").count() == 0
    assert _saved(server, part)["count"] == before


def test_card_menu_opens_the_tester_only_when_the_module_is_on(ldesk, server):
    part = server["parts"][1]
    _go(ldesk, f"#/part/{part}")
    ldesk.wait_for_selector("#view .pcard")
    ldesk.locator("#view [aria-controls=menu-pop][data-v^=card-more]").first.click()
    ldesk.wait_for_selector("[role=menuitem]")
    assert ldesk.locator("[role=menuitem][href*='#/module/tester?part=']").count() == 0  # module not configured
    ldesk.keyboard.press("Escape")
    _tester_rig(ldesk, True)
    ldesk.reload()
    ldesk.wait_for_selector("#view .pcard")
    ldesk.locator("#view [aria-controls=menu-pop][data-v^=card-more]").first.click()
    link = ldesk.locator(f"[role=menuitem][href='#/module/tester?part={part}']")
    link.wait_for(state="attached")
    assert link.inner_text().strip() == "Sprawdź w testerze układów"
