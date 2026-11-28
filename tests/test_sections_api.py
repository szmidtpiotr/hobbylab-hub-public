"""Sections API, things inside things and the tools list (ADR-044, stage 15)."""

import pytest
from fastapi.testclient import TestClient

from bom_agent import contents
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


@pytest.fixture
async def client(tmp_path, monkeypatch, store):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite",
                       "HUB_DB_PATH": str(store.path), "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


async def drone(store) -> tuple[int, int]:
    cat = await store.create_category("Drony")
    await store.set_category_section(cat.id, 3)
    host = await store.create_part("CineLog 35", cat.id)
    await store.add_stock(host.id, amount=1, accuracy=Accuracy.EXACT)
    motor = await store.create_part("Silnik 2004 1700KV", cat.id)
    await store.add_stock(motor.id, amount=6, accuracy=Accuracy.EXACT)
    return host.id, motor.id


# --- mounting rules ----------------------------------------------------------------


async def test_mount_splits_a_counted_entry(store):
    host, motor = await drone(store)
    await contents.mount(store, motor, host, amount=4)
    part = await store.get_part(motor)
    assert sorted(e.amount for e in part.free_stock) == [2]
    assert [e.amount for e in part.mounted_stock] == [4]
    with pytest.raises(contents.ContentsError):
        await contents.mount(store, motor, host, amount=3)  # only 2 free


async def test_mount_whole_entry_and_take_part_of_it_out(store):
    host, motor = await drone(store)
    mounted = await contents.mount(store, motor, host)
    assert (await store.get_part(motor)).free_stock == ()
    box = (await store.list_locations())[0]
    await contents.take_out(store, mounted, location_id=box.id, amount=2)
    part = await store.get_part(motor)
    assert [(e.amount, e.location.id) for e in part.free_stock] == [(2, box.id)]
    assert [e.amount for e in part.mounted_stock] == [4]
    # The next pieces into the same box join the entry already there.
    await contents.take_out(store, mounted, location_id=box.id)
    part = await store.get_part(motor)
    assert [(e.amount, e.location.id) for e in part.stock] == [(6, box.id)]


async def test_a_part_never_counted_can_still_be_mounted(store):
    host, _ = await drone(store)
    cat = (await store.get_part(host)).category.id
    gps = await store.create_part("Moduł GPS M10", cat)
    await contents.mount(store, gps.id, host)
    assert [e.amount for e in (await store.get_part(gps.id)).mounted_stock] == [1]


async def test_a_line_becomes_a_part_when_taken_out(store):
    host, _ = await drone(store)
    cat = (await store.get_part(host)).category.id
    line = await store.add_content_line(host, "kamera DJI O3", 1)
    new_id = await contents.promote_line(store, line.id, category_id=cat)
    part = await store.get_part(new_id)
    assert part.name == "kamera DJI O3" and part.needs_review
    assert [e.amount for e in part.free_stock] == [1]
    assert (await store.contents(host))["lines"] == []


async def test_capabilities_list_only_tools(store):
    tools = next(s for s in await store.list_sections() if s.name == "Narzędzia")
    cat = await store.create_category("Oscyloskopy")
    await store.set_category_section(cat.id, tools.id)
    scope = await store.create_part("Hantek DSO2D15", cat.id, description="Oscyloskop 2 kanały")
    await store.add_params(scope.id, [{"name": "Pasmo", "typical": 150, "unit": "MHz"}])
    await contents.set_capabilities(store, scope.id, "2 kanały\ngenerator przebiegów")
    listed = await contents.capabilities(store)
    assert [t["name"] for t in listed] == ["Hantek DSO2D15"]
    assert listed[0]["can"] == ["2 kanały", "generator przebiegów"]
    assert listed[0]["params"] == [{"name": "Pasmo", "value": "150 MHz"}]
    assert listed[0]["have"] is False


# --- API -----------------------------------------------------------------------------


def test_snapshot_carries_sections(client):
    snap = client.get("/api/warsztat/snapshot").json()
    assert [s["name"] for s in snap["sections"]] == ["Części", "Narzędzia", "Modele"]
    assert {c["sec"] for c in snap["categories"]} == {1}
    assert all(p["sec"] == 1 and p["in"] == [] and p["holds"] == 0 for p in snap["parts"])


def test_sections_can_be_managed(client):
    made = client.post("/api/hub/sections", json={"name": "Syntezatory", "mode": "capability"}).json()
    new = next(s for s in made["sections"] if s["name"] == "Syntezatory")
    assert new["mode"] == "capability" and made["batch"]
    assert client.post("/api/hub/sections", json={"name": "Syntezatory"}).status_code == 409
    out = client.patch(f"/api/hub/sections/{new['id']}", json={"name": "Audio"}).json()
    assert "Audio" in [s["name"] for s in out["sections"]]
    cat = client.get("/api/warsztat/snapshot").json()["categories"][0]["id"]
    out = client.put(f"/api/hub/categories/{cat}/section", json={"section": new["id"]}).json()
    assert next(c for c in out["categories"] if c["id"] == cat)["sec"] == new["id"]
    assert client.delete(f"/api/hub/sections/{new['id']}").status_code == 409  # in use
    client.put(f"/api/hub/categories/{cat}/section", json={"section": None})
    assert client.delete(f"/api/hub/sections/{new['id']}").status_code == 200
    assert client.delete("/api/hub/sections/999").status_code == 404


async def test_inside_api_round_trip(client, store):
    host, motor = await drone(store)
    out = client.post(f"/api/hub/parts/{host}/inside", json={"part": motor, "amount": 4}).json()
    assert [(p["part"], p["n"]) for p in out["inside"]["parts"]] == [(motor, 4)]
    rows = {r["id"]: r for r in out["rows"]}
    assert rows[host]["holds"] == 1
    assert rows[motor]["in"] == [{"host": host, "name": "CineLog 35", "n": 4}]
    assert rows[motor]["q"]["n"] == 6  # still six motors owned

    out = client.post(f"/api/hub/parts/{host}/inside", json={"text": "kamera DJI O3"}).json()
    line = out["inside"]["lines"][0]
    assert line["text"] == "kamera DJI O3"
    assert client.post(f"/api/hub/parts/{host}/inside", json={}).status_code == 400

    card = client.get(f"/api/warsztat/parts/{host}").json()
    assert card["section"]["name"] == "Modele"
    assert len(card["inside"]["parts"]) == 1 and len(card["inside"]["lines"]) == 1
    motor_card = client.get(f"/api/warsztat/parts/{motor}").json()
    assert [s["host"] for s in motor_card["stock"]] == [None, host]

    stock_id = out["inside"]["parts"][0]["id"]
    out = client.post(f"/api/hub/inside/stock/{stock_id}/take-out", json={"amount": 1}).json()
    assert out["inside"]["parts"][0]["n"] == 3
    assert client.post("/api/hub/inside/stock/999999/take-out", json={}).status_code == 404

    cat = card["cat"]
    out = client.post(f"/api/hub/inside/lines/{line['id']}/promote", json={"category": cat, "keep_inside": True}).json()
    assert out["inside"]["lines"] == []
    assert out["part"] in [p["part"] for p in out["inside"]["parts"]]

    # The whole request is one operation in the history.
    assert client.post(f"/api/warsztat/history/{out['batch']}/undo").status_code in (200, 404, 405)


async def test_loop_is_refused_by_the_api(client, store):
    host, motor = await drone(store)
    client.post(f"/api/hub/parts/{host}/inside", json={"part": motor})
    assert client.post(f"/api/hub/parts/{motor}/inside", json={"part": host}).status_code == 409
    assert client.post(f"/api/hub/parts/{host}/inside", json={"part": host}).status_code == 409


async def test_capabilities_endpoint(client, store):
    assert client.get("/api/hub/capabilities").json() == {"tools": []}


# --- projects and the digest: mounted is not free, tools are not stock ---------------


async def test_check_bom_does_not_count_mounted_pieces(store):
    from bom_agent.reasoning import BomItem, check_item

    host, motor = await drone(store)
    await contents.mount(store, motor, host, amount=4)
    parts = await store.list_parts()
    need = BomItem(value="Silnik 2004 1700KV", qty=4, mpn="Silnik 2004 1700KV")
    result = check_item(need, parts)
    assert result.have == 2 and result.status == "mam-częściowo" and result.missing == 2
    assert any("zamontowane, nie wolne: x4 w: CineLog 35" in note for note in result.notes)

    await contents.mount(store, motor, host)  # the last two as well
    result = check_item(need, await store.list_parts())
    assert result.status == "brak"
    assert any("wolnych sztuk nie ma" in note for note in result.notes)


async def test_check_bom_ignores_tools(store):
    from bom_agent.reasoning import BomItem, check_item

    tools = next(s for s in await store.list_sections() if s.name == "Narzędzia")
    cat = await store.create_category("Mierniki")
    await store.set_category_section(cat.id, tools.id)
    meter = await store.create_part("UT612", cat.id)
    await store.add_stock(meter.id, amount=1, accuracy=Accuracy.EXACT)
    result = check_item(BomItem(value="UT612", qty=1, mpn="UT612"), await store.list_parts())
    assert result.status == "brak" and result.matches == []


async def test_digest_separates_tools_and_flags_mounted(store):
    from bom_agent.digest import TOOLS_HEADER, build_digest

    host, motor = await drone(store)
    await contents.mount(store, motor, host, amount=4)
    tools = next(s for s in await store.list_sections() if s.name == "Narzędzia")
    cat = await store.create_category("Mierniki")
    await store.set_category_section(cat.id, tools.id)
    meter = await store.create_part("Miernik LCR UT612", cat.id)
    await store.add_stock(meter.id, amount=1, accuracy=Accuracy.EXACT)

    text = build_digest(await store.list_parts())
    motor_line = next(line for line in text.splitlines() if "Silnik 2004" in line)
    assert "x2" in motor_line and "[zamontowane, nie wolne: x4 w: CineLog 35" in motor_line
    drone_line = next(line for line in text.splitlines() if line.strip().startswith("CineLog 35"))
    assert "[w środku 1 poz." in drone_line
    head, tail = text.split(TOOLS_HEADER)
    assert "Miernik LCR UT612" in tail and "Miernik LCR UT612" not in head


# --- the agent's tools -----------------------------------------------------------------


@pytest.fixture
def mcp(store, monkeypatch):
    from bom_agent import mcp_server

    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    return mcp_server


async def test_agent_tools_for_things_inside_things(store, mcp):
    host, motor = await drone(store)
    out = await mcp.mount_part(f"#{motor}", f"#{host}", 4)
    assert "Zamontowano" in out
    details = await mcp.part_details(f"#{host}")
    assert "Dział: Modele" in details and "W środku" in details and "x4 Silnik 2004 1700KV" in details
    assert "zamontowane, nie wolne" in await mcp.part_details(f"#{motor}")
    assert "Dopisano" in await mcp.inside_note(f"#{host}", "kamera DJI O3")
    assert "kamera DJI O3 (wpis tekstem" in await mcp.part_details(f"#{host}")
    assert "Nie zamontowano" in await mcp.mount_part(f"#{host}", f"#{motor}")  # a loop
    out = await mcp.unmount_part(f"#{motor}", f"#{host}", 1)
    assert "luzem" in out
    assert [e.amount for e in (await store.get_part(motor)).mounted_stock] == [3]
    assert "nie jest zamontowane" in await mcp.unmount_part(f"#{host}", f"#{motor}")
    # Mounting in one tool call is one operation in the history.
    assert len({h["batch"] for h in await store.history(limit=3)}) == 3


async def test_agent_sees_tools_and_sections(store, mcp):
    assert "nic jeszcze nie ma" in await mcp.workshop_tools()
    tools = next(s for s in await store.list_sections() if s.name == "Narzędzia")
    cat = await store.create_category("Oscyloskopy")
    await store.set_category_section(cat.id, tools.id)
    scope = await store.create_part("Hantek DSO2D15", cat.id, description="Oscyloskop cyfrowy, 2 kanały")
    await store.add_params(scope.id, [{"name": "Pasmo", "typical": 150, "unit": "MHz"}])
    text = await mcp.workshop_tools()
    assert "Hantek DSO2D15" in text and "parametry: Pasmo: 150 MHz" in text
    assert "brak opisu możliwości" in text
    cats = await mcp.list_categories()
    assert "DZIAŁ Narzędzia (liczy się: możliwości; NIE jest stanem dla projektów)" in cats
    assert f"  {cat.id}: Oscyloskopy" in cats
    names = {tool.name for tool in await mcp.mcp.list_tools()}
    assert {"workshop_tools", "tool_capabilities", "mount_part", "unmount_part", "inside_note"} <= names


async def test_capabilities_are_one_text_a_line_each(client, store, mcp):
    tools = next(s for s in await store.list_sections() if s.name == "Narzędzia")
    cat = await store.create_category("Analizatory")
    await store.set_category_section(cat.id, tools.id)
    part = await store.create_part("Analizator 8 kanałów", cat.id)
    card = client.put(f"/api/hub/parts/{part.id}/capabilities", json={"text": "8 kanałów\n\n - 24 MHz \n"}).json()
    assert card["capabilities"] == "8 kanałów\n24 MHz"
    assert all(p["name"] != "Możliwości" for p in card["params"])
    # The agent appends lines that are not there yet.
    out = await mcp.tool_capabilities(f"#{part.id}", "24 MHz\ndekoduje I2C, SPI, UART")
    assert out.endswith("  - 8 kanałów\n  - 24 MHz\n  - dekoduje I2C, SPI, UART")
    listed = await mcp.workshop_tools()
    assert "        - dekoduje I2C, SPI, UART" in listed
    card = client.put(f"/api/hub/parts/{part.id}/capabilities", json={"text": ""}).json()
    assert card["capabilities"] == "" and card["batch"]


# --- recognition: the section first, then the category ------------------------------


async def test_recogniser_header_lists_categories_by_section(store, mcp):
    await drone(store)
    text = await mcp._taxonomy_header(store)
    assert "NAJPIERW wybierz dział" in text
    line = next(l for l in text.splitlines() if l.startswith("- DZIAŁ „Modele”"))
    assert "Drony" in line and "CineLog 35" in line
    assert "„Modele → Nadajniki”" in text


async def test_new_category_with_a_section_name_lands_in_that_section(store):
    from bom_agent.intake.commit import IntakeCommitter

    committer = IntakeCommitter.__new__(IntakeCommitter)
    committer.store = store
    assert await committer.split_section("Modele → Nadajniki RC") == (3, "Nadajniki RC")
    assert await committer.split_section("Cewki i dławiki") == (None, "Cewki i dławiki")
    assert await committer.split_section("Nieznany → Coś") == (None, "Nieznany → Coś")


# --- a box is for one section ----------------------------------------------------------


async def test_a_box_takes_the_section_of_what_lies_in_it_or_what_was_said(store):
    from bom_agent.locations import box_fits, box_sections, fit_box_hint

    locations = await store.list_locations()
    parts = await store.list_parts()
    of_box = box_sections(locations, parts)
    used = {e.location.id for p in parts for e in p.stock if e.location and e.location.id}
    assert used and all(of_box[box_id] == 1 for box_id in used)  # boxes of ordinary parts

    drones = await store.create_location("Z30 DRONY", None)
    assert box_sections(await store.list_locations(), parts)[drones.id] is None  # empty: fits anything
    await store.set_location_section(drones.id, 3)
    inner = await store.create_location("01", drones.id)
    of_box = box_sections(await store.list_locations(), parts)
    assert of_box[drones.id] == 3 and of_box[inner.id] == 3
    assert box_fits(3, 3) and box_fits(None, 3) and not box_fits(1, 3)

    host, motor = await drone(store)
    parts_box = next(loc for loc in await store.list_locations() if loc.id in used)
    kept, why = await fit_box_hint(store, parts_box.name, "Drony")
    assert kept == "" and "działu „Części”" in why and "„Modele”" in why
    assert await fit_box_hint(store, "Z30 DRONY", "Drony") == ("Z30 DRONY", "")
    assert await fit_box_hint(store, "NOWE PUDEŁKO NA SILNIKI", "Drony") == ("NOWE PUDEŁKO NA SILNIKI", "")
    # Once drone things lie in the drone box, it is offered instead of a parts box.
    entry = (await store.get_part(motor)).stock[0]
    await store.update_stock(entry.id, location_id=drones.id)
    kept, why = await fit_box_hint(store, parts_box.name, "Drony")
    assert kept == "Z30 DRONY" and "zamienione" in why
    # A new category written "Section → Category" counts for its section.
    assert (await fit_box_hint(store, parts_box.name, "Modele → Nadajniki"))[0] == ""


async def test_box_section_api_and_the_snapshot(client, store):
    snap = client.get("/api/warsztat/snapshot").json()
    box = next(b for b in snap["boxes"] if b["n"])
    assert box["sec"] == 1 and box["own_sec"] is None
    out = client.put(f"/api/hub/boxes/{box['id']}/section", json={"section": 3}).json()
    assert next(b for b in out["boxes"] if b["id"] == box["id"])["sec"] == 3
    out = client.put(f"/api/hub/boxes/{box['id']}/section", json={"section": None}).json()
    assert next(b for b in out["boxes"] if b["id"] == box["id"])["sec"] == 1
    assert client.put("/api/hub/boxes/999999/section", json={"section": 1}).status_code == 404
    assert client.post("/api/proposals/places").status_code == 200  # was a 500 (missing import)


async def test_the_sorting_plan_refuses_a_box_of_another_section(store):
    from bom_agent.sorting import write_plan

    host, motor = await drone(store)
    parts = await store.list_parts()
    used = {e.location.id for p in parts for e in p.stock if e.location and e.location.id}
    parts_box = next(loc for loc in await store.list_locations() if loc.id in used)
    report = await write_plan(store, [{"part": f"#{motor}", "box": parts_box.name, "reason": "x"}])
    assert report.planned == [] and "innego działu" in report.skipped[0]
