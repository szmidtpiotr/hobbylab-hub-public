"""Inventory settings (mock-up 28): categories, box levels, thresholds — each
write in the history, each undoable."""

import pytest
from fastapi.testclient import TestClient

from bom_agent import inventory_admin as inv
from bom_agent import warsztat
from bom_agent import warsztat_edit as edit
from bom_agent.store import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def _cats(store):
    return {c.name: c for c in await store.list_categories()}


async def test_create_rename_and_move_a_category(store):
    top = (await _cats(store))["Moduły"]
    made = await inv.create_category(store, "Wyświetlacze", top.id)
    assert made.path == ("Moduły", "Wyświetlacze")
    await inv.rename_category(store, made.id, "Ekrany")
    await inv.move_category(store, made.id, None)
    cats = await _cats(store)
    assert cats["Ekrany"].parent_id is None
    with pytest.raises(inv.AdminError, match="Obok"):
        await inv.create_category(store, "ekrany", None)
    with pytest.raises(inv.AdminError, match="samej"):
        await inv.move_category(store, top.id, cats["Czujniki"].id)


async def test_merge_moves_parts_and_subcategories_and_undo_brings_all_back(store):
    cats = await _cats(store)
    source = cats["Czujniki"]
    target = await inv.create_category(store, "Sensory", None)
    child = await inv.create_category(store, "PIR", source.id)
    before = {p.id: p.category.id for p in await store.list_parts() if p.category}
    moved_ids = [pid for pid, cid in before.items() if cid == source.id]
    assert moved_ids

    moved = await inv.merge_categories(store, source.id, target.id)

    assert moved == len(moved_ids)
    cats = await _cats(store)
    assert "Czujniki" not in cats and cats["PIR"].parent_id == target.id
    parts = {p.id: p for p in await store.list_parts()}
    assert all(parts[pid].category.id == target.id for pid in moved_ids)
    assert await store.search("sensory")  # search follows the new name

    batch = (await store.history())[0]["batch"]
    await store.undo(batch)
    cats = await _cats(store)
    assert cats["Czujniki"].id == source.id and cats["PIR"].parent_id == source.id
    parts = {p.id: p for p in await store.list_parts()}
    assert all(parts[pid].category.id == source.id for pid in moved_ids)
    del child


async def test_merge_into_own_subcategory_is_refused(store):
    cats = await _cats(store)
    with pytest.raises(inv.AdminError):
        await inv.merge_categories(store, cats["Moduły"].id, cats["Czujniki"].id)


async def test_box_levels_name_new_boxes_and_can_be_undone(store):
    assert (await inv.settings(store))["box_levels"] == inv.DEFAULT_BOX_LEVELS
    await inv.set_box_levels(store, ["Regał", "Szuflada", "Pole"])
    locations = await store.list_locations()
    name, _code = edit.next_box_name(locations, None, await edit.box_levels(store))
    assert name.startswith("Regał ")
    with pytest.raises(inv.AdminError):
        await inv.set_box_levels(store, ["Dwa słowa", "B", "C"])
    await store.undo((await store.history())[0]["batch"])
    assert (await inv.settings(store))["box_levels"] == inv.DEFAULT_BOX_LEVELS


async def test_low_threshold_marks_approximate_amounts_as_running_low(store):
    entry = (await store.get_part(127, full=False)).stock[0]
    await store.update_stock(entry.id, amount=6, accuracy=Accuracy.APPROX)
    snap = await warsztat.snapshot(store, "")
    row = next(r for r in snap["parts"] if r["id"] == 127)
    assert row["low"] is True  # ~6 ≤ 8 (default)
    await inv.set_approx(store, {"low": 5})
    snap = await warsztat.snapshot(store, "")
    assert next(r for r in snap["parts"] if r["id"] == 127)["low"] is False
    with pytest.raises(inv.AdminError):
        await inv.set_approx(store, {"few": 200, "lots": 100})


async def test_partdb_store_refuses_category_admin():
    with pytest.raises(Exception, match="naszej bazie"):
        await PartDbStore(sample()).merge_categories(1, 2)


async def test_web_inventory_settings(tmp_path):
    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    hub = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), hub)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(tmp_path / "hub.db"),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as client:
        got = client.get("/api/settings/inventory").json()
        assert got["box_levels"] == inv.DEFAULT_BOX_LEVELS and got["approx"]["low"] == 8
        out = client.put("/api/settings/inventory", json={"approx": {"low": 3}}).json()
        assert out["approx"]["low"] == 3 and out["batch"]
        made = client.post("/api/settings/categories", json={"name": "Nowa", "parent": None})
        assert made.status_code == 200
        new_id = made.json()["result"]["id"]
        cats = {c.name: c for c in await hub.list_categories()}
        merged = client.post(
            f"/api/settings/categories/{cats['Czujniki'].id}/merge", json={"into": new_id}
        )
        assert merged.status_code == 200 and merged.json()["result"]["moved"] >= 1
        assert client.post(f"/api/history/{merged.json()['batch']}/undo").status_code == 200
        bad = client.post(f"/api/settings/categories/{new_id}", json={"name": ""})
        assert bad.status_code == 409


def test_migration_8_upgrades_a_database_at_7_and_a_fresh_one_gets_1_to_8(tmp_path):
    """Stage 12 shipped migration 7 (`project_assembly`) to the live database
    before this one; the inventory settings table is migration 8."""
    import sqlite3

    from bom_agent.store.sqlite_schema import MIGRATIONS, hub_settings, project_assembly

    from bom_agent import backup

    assert MIGRATIONS[6] is project_assembly and MIGRATIONS[7] is hub_settings
    # The newest schema (9 = project cover, ADR-035): a backup made at 7 or 8
    # restores and migrates; a newer one is refused.
    latest = len(MIGRATIONS)
    assert latest >= 9 and backup.store_schema() == latest

    def tables(path):
        conn = sqlite3.connect(path)
        try:
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
            return names, conn.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conn.close()

    fresh = SqliteStore(tmp_path / "fresh.db")
    assert fresh.migrate() == latest
    names, version = tables(fresh.path)
    assert version == latest and "hub_setting" in names and "history_hub_setting_update" in names

    # A database as it is live today: migrations 1..7 applied, 8 not yet.
    live = tmp_path / "live.db"
    conn = sqlite3.connect(live)
    with conn:
        for number, statements in enumerate(MIGRATIONS[:7], start=1):
            if callable(statements):
                statements(conn)
            else:
                for statement in statements:
                    conn.execute(statement)
            conn.execute(f"PRAGMA user_version={number}")
    conn.close()
    names, version = tables(live)
    assert version == 7 and "hub_setting" not in names
    assert SqliteStore(live).migrate() == latest
    names, version = tables(live)
    assert version == latest and "hub_setting" in names


async def test_settings_written_after_upgrade_from_7_can_be_undone(tmp_path):
    store = SqliteStore(tmp_path / "hub.db")
    store.migrate()
    await inv.set_box_levels(store, ["Regał", "Półka", "Pole"])
    await store.undo((await store.history())[0]["batch"])
    assert (await inv.settings(store))["box_levels"] == inv.DEFAULT_BOX_LEVELS


async def test_box_code_letter_can_be_a_collecting_container_for_bags(store):
    """ADR-043: `bags` marks a letter (K = carton) whose boxes hold bags found
    by their `#`; the flag survives a save and stays off for other letters."""
    saved = await inv.set_box_codes(store, [
        {"code": "k", "text": "karton na duże elementy", "bags": True},
        {"code": "M", "text": "małe pudełko 3×5", "bags": False},
    ])
    assert saved == [
        {"code": "K", "text": "karton na duże elementy", "bags": True},
        {"code": "M", "text": "małe pudełko 3×5"},
    ]
    assert (await inv.settings(store))["box_codes"] == saved
