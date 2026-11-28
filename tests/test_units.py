"""Units under a part (ADR-041, stage 14.1) — our own store."""

import pytest

from bom_agent import units as u
from bom_agent.store import StoreNotFound, StoreRefused
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def battery(store) -> int:
    cat = await store.create_category("Akumulatory")
    part = await store.create_part("Ogniwo 18650 Li-ion z odzysku", cat.id)
    return part.id


# --- pure rules ------------------------------------------------------------------


def test_label_shape():
    assert u.normalize_label(" a5 ") == "A5"
    assert u.normalize_label("S007") == "S7"
    for bad in ("5", "#5", "AB5", "A", "P412", "A-5"):
        with pytest.raises(u.UnitError):
            u.normalize_label(bad)


def test_next_labels_follow_the_highest_of_the_letter():
    assert u.next_labels("A", ["A1", "A7", "S9"], 2) == ["A8", "A9"]
    assert u.next_labels("S", [], 1) == ["S1"]


def test_letters_setting_ignores_bad_values():
    assert u.letters({"battery": "b", "other": "P"}) == {"battery": "B", "other": "S"}


def test_headline_only_for_a_finished_capacity_test():
    cap = [u.param("capacity_mah", "Capacity", 1630, "mAh")]
    assert u.headline({"kind": "capacity", "outcome": "cutoff", "params": cap}) == "1630 mAh"
    assert u.headline({"kind": "capacity", "outcome": "time_limit", "params": cap}) == ""


# --- store -----------------------------------------------------------------------


async def test_a_part_without_units_has_none(store):
    assert await store.list_units(126) == []
    assert await store.list_units() == []


async def test_add_n_units_numbers_by_category(store):
    cell = await battery(store)
    added = await store.add_units(cell, 3)
    assert [x["label"] for x in added] == ["A1", "A2", "A3"]
    other = await store.add_units(126, 1)
    assert other[0]["label"] == "S1"
    more = await store.add_units(cell, 1)
    assert more[0]["label"] == "A4"


async def test_label_is_unique_in_the_whole_hub(store):
    cell = await battery(store)
    await store.add_units(cell, labels=["A5"])
    with pytest.raises(StoreRefused, match="A5"):
        await store.add_units(126, labels=["a5"])
    (s1,) = await store.add_units(126, 1)
    with pytest.raises(StoreRefused, match="A5"):
        await store.update_unit(s1["id"], label="A5")


async def test_update_state_note_place_and_retire(store):
    cell = await battery(store)
    stock_ref = await store.add_stock(cell, amount=7, accuracy=__import__("bom_agent.store", fromlist=["Accuracy"]).Accuracy.EXACT)
    stock_id = int(stock_ref.split("/")[1])
    (unit,) = await store.add_units(cell, 1)
    changed = await store.update_unit(unit["id"], status="good", note="fioletowe", stock_id=stock_id)
    assert (changed["status"], changed["note"], changed["stock_id"]) == ("good", "fioletowe", stock_id)
    retired = await store.update_unit(unit["id"], status="retired")
    assert retired["retired_at"]
    back = await store.update_unit(unit["id"], status="weak")
    assert back["retired_at"] is None
    with pytest.raises(StoreRefused):
        await store.update_unit(unit["id"], status="broken")
    # a place must be a stock row of the same part
    other = (await store.get_part(127, full=False)).stock[0].id
    with pytest.raises(StoreRefused):
        await store.update_unit(unit["id"], stock_id=other)


async def test_measurement_with_unit_stays_off_the_part_parameters(store, tmp_path):
    cell = await battery(store)
    (unit,) = await store.add_units(cell, labels=["A5"])
    params = [u.param("capacity_mah", "Capacity", 1630, "mAh"), u.param("energy_wh", "Energy", 5.6, "Wh", 1)]
    m = await store.add_measurement(
        cell, params, unit_id=unit["id"], kind="capacity", outcome="cutoff",
        source="import", taken_at="2026-11-17T22:12:00", files=[("cell-05.png", "chart", b"\x89PNG")],
    )
    assert m["result"] == "1630 mAh"
    assert m["files"][0]["kind"] == "chart"
    data, _ = await store.read_file(m["files"][0]["file_ref"])
    assert data == b"\x89PNG"
    part = await store.get_part(cell)
    assert not part.params and not part.measured
    got = await store.get_unit("a5")
    assert got["last"]["result"] == "1630 mAh" and len(got["history"]) == 1
    listed = await store.list_units(cell)
    assert listed[0]["measurements"] == 1


async def test_measurement_without_unit_and_wrong_unit(store):
    cell = await battery(store)
    m = await store.add_measurement(cell, [u.param("voltage_v", "Voltage", 4.1, "V", 2)], kind="voltage")
    assert m["unit_id"] is None
    (s1,) = await store.add_units(126, 1)
    with pytest.raises(StoreRefused):
        await store.add_measurement(cell, [], unit_id=s1["id"])


async def test_adding_units_is_undone_as_one(store):
    cell = await battery(store)
    await store.add_units(cell, 3)
    batch = (await store.history(part_id=cell))[0]["batch"]
    await store.undo(batch)
    assert await store.list_units(cell) == []


async def test_measurement_undo_removes_its_files_rows(store):
    cell = await battery(store)
    (unit,) = await store.add_units(cell, 1)
    await store.add_measurement(cell, [], unit_id=unit["id"], kind="capacity", files=[("a.csv", "data", b"x")])
    batch = (await store.history())[0]["batch"]
    await store.undo(batch)
    assert (await store.get_unit(unit["id"]))["history"] == []


async def test_unknown_unit(store):
    with pytest.raises(StoreNotFound):
        await store.get_unit("Z99")


async def test_partdb_store_has_no_units():
    assert await PartDbStore(sample()).list_units() == []


# --- MCP tools -------------------------------------------------------------------


async def test_mcp_unit_tools(store, monkeypatch):
    from bom_agent import mcp_server

    monkeypatch.setattr(mcp_server, "get_store", lambda: SqliteStore(store.path, actor="agent"))
    names = {t.name for t in await mcp_server.mcp.list_tools()}
    assert {"unit_list", "unit_add", "unit_update", "unit_record_measurement"} <= names
    cell = await battery(store)
    assert "nie ma sztuk" in await mcp_server.unit_list(f"#{cell}")
    assert "A1, A2" in await mcp_server.unit_add(f"#{cell}", 2)
    out = await mcp_server.unit_record_measurement(
        "a2", "capacity",
        [{"key": "capacity_mah", "name": "Pojemność", "value": 1566, "unit": "mAh"}],
        outcome="cutoff", taken_at="2026-11-18T11:30:00",
    )
    assert "1566 mAh" in out
    assert "good" in await mcp_server.unit_update("A2", status="good")
    details = await mcp_server.part_details("A2")
    assert "Sztuki (2)" in details and "A2 — good, ostatni pomiar 1566 mAh (2026-11-18)" in details
    assert "Nie ma sztuki" in await mcp_server.unit_update("A9", status="bad")
    history = await store.history(part_id=cell)
    assert history[0]["actor"] == "agent"


async def test_delete_measurement_and_unit_are_undoable(store):
    cell = await battery(store)
    (unit,) = await store.add_units(cell, 1)
    m = await store.add_measurement(cell, [], unit_id=unit["id"], kind="charger", files=[("a.png", "chart", b"x")])
    await store.delete_measurement(m["id"])
    assert (await store.get_unit(unit["id"]))["history"] == []
    await store.undo((await store.history())[0]["batch"])
    assert len((await store.get_unit(unit["id"]))["history"]) == 1
    await store.delete_unit(unit["id"])
    assert await store.list_units(cell) == []
    await store.undo((await store.history())[0]["batch"])
    back = await store.get_unit(unit["id"])
    assert back["label"] == unit["label"] and len(back["history"]) == 1 and back["history"][0]["files"]


async def test_a_piece_that_arrives_raises_the_quantity_and_numbers_the_one_on_hand(store):
    """A second receiver, maybe broken (owner, 2026-11-24): the quantity goes
    1 → 2, the one on hand gets S1, the new one S2 with its state and note."""
    part = (await store.list_parts())[0]
    full = await store.get_part(part.id)
    before = sum(s.amount for s in full.stock)
    added = await store.add_units(part.id, 1, status="bad", note="nie działa", grow=True, existing=1)
    after = await store.get_part(part.id)
    assert sum(s.amount for s in after.stock) == before + 1
    rows = await store.list_units(part.id)
    assert len(rows) == 2 and [r["status"] for r in rows] == ["unknown", "bad"]
    assert added[0]["note"] == "nie działa" and added[0]["label"] == rows[1]["label"]


async def test_numbering_a_piece_on_hand_leaves_the_quantity(store):
    part = (await store.list_parts())[0]
    before = sum(s.amount for s in (await store.get_part(part.id)).stock)
    await store.add_units(part.id, 1)
    assert sum(s.amount for s in (await store.get_part(part.id)).stock) == before


async def test_a_unit_bag_label_is_the_part_label_with_the_unit_number_and_note(store):
    from bom_agent.labels import lines, qr_url, unit_fields

    part = await store.get_part((await store.list_parts())[0].id)
    fields = unit_fields(part, {"label": "S6", "status": "bad", "note": "nie łączy się"})
    assert fields.number == f"{part.id} S6"
    assert fields.name == part.name.strip()
    assert "USZKODZONA · nie łączy się" in lines(fields)
    assert qr_url(fields, "https://hub.example").endswith("/#/unit/S6")
    assert unit_fields(part, {"label": "S1", "status": "good", "note": ""}).note == ""
