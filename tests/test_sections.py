"""Sections above categories and things inside things (ADR-044) — our own store."""

import pytest

from bom_agent.store import Accuracy, StoreNotFound, StoreRefused
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def drone(store) -> tuple[int, int]:
    """A model category in the Models section, a drone and a loose motor (x6)."""
    models = next(s for s in await store.list_sections() if s.name == "Modele")
    cat = await store.create_category("Drony")
    await store.set_category_section(cat.id, models.id)
    host = await store.create_part("CineLog 35", cat.id)
    await store.add_stock(host.id, amount=1, accuracy=Accuracy.EXACT)
    motor = await store.create_part("Silnik 2004 1700KV", cat.id)
    await store.add_stock(motor.id, amount=6, accuracy=Accuracy.EXACT)
    return host.id, motor.id


# --- sections --------------------------------------------------------------------


async def test_three_sections_to_start_with(store):
    sections = await store.list_sections()
    assert [s.name for s in sections] == ["Części", "Narzędzia", "Modele"]
    assert [s.mode for s in sections] == ["quantity", "capability", "quantity"]
    assert [s.for_projects for s in sections] == [True, False, True]


async def test_a_category_without_a_section_is_in_the_first_one(store):
    first = (await store.list_sections())[0]
    assert {c.section_id for c in await store.list_categories()} == {first.id}
    assert all(p.section == first for p in await store.list_parts())


async def test_a_subcategory_takes_its_parents_section(store):
    tools = next(s for s in await store.list_sections() if s.name == "Narzędzia")
    top = await store.create_category("Pomiary")
    sub = await store.create_category("Oscyloskopy", top.id)
    await store.set_category_section(top.id, tools.id)
    by_id = {c.id: c for c in await store.list_categories()}
    assert by_id[sub.id].section_id == tools.id
    assert by_id[sub.id].own_section_id is None
    part = await store.create_part("Hantek DSO2D15", sub.id)
    assert (await store.get_part(part.id)).section == tools
    assert not (await store.get_part(part.id)).for_projects


async def test_tool_categories_move_to_tools_at_migration(tmp_path):
    import sqlite3

    from bom_agent.store.sqlite_schema import MIGRATIONS

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    for number, statements in enumerate(MIGRATIONS[:17], start=1):
        if callable(statements):
            statements(conn)
        else:
            for statement in statements:
                conn.execute(statement)
        conn.execute(f"PRAGMA user_version={number}")
    conn.execute("INSERT INTO category (id, name) VALUES (1, 'Rezystory'), (2, 'Narzędzia pomiarowe')")
    conn.commit()
    conn.close()
    store = SqliteStore(path)
    assert store.migrate() == len(MIGRATIONS)
    by_name = {c.name: c.section_id for c in await store.list_categories()}
    assert by_name == {"Rezystory": 1, "Narzędzia pomiarowe": 2}
    # A re-labelling by the migration is not a person's change.
    assert await store.history() == []


async def test_own_sections_can_be_made_changed_and_removed(store):
    made = await store.create_section("Syntezatory", mode="capability", for_projects=False)
    assert made.id not in {1, 2, 3} and made.mode == "capability"
    with pytest.raises(StoreRefused):
        await store.create_section("syntezatory")
    changed = await store.update_section(made.id, name="Audio", for_projects=True)
    assert (changed.name, changed.for_projects, changed.mode) == ("Audio", True, "capability")
    await store.delete_section(made.id)
    assert made.id not in {s.id for s in await store.list_sections()}
    with pytest.raises(StoreNotFound):
        await store.delete_section(made.id)


async def test_a_section_in_use_is_not_removed(store):
    first = (await store.list_sections())[0]
    with pytest.raises(StoreRefused):
        await store.delete_section(first.id)


async def test_section_changes_can_be_undone(store):
    made = await store.create_section("Syntezatory")
    batch = (await store.history(limit=1))[0]["batch"]
    await store.undo(batch)
    assert made.id not in {s.id for s in await store.list_sections()}


# --- a thing inside a thing ------------------------------------------------------


async def test_mounted_stock_reads_as_a_place(store):
    host, motor = await drone(store)
    entry = (await store.get_part(motor)).stock[0]
    await store.update_stock(entry.id, host_part_id=host)

    part = await store.get_part(motor)
    assert part.stock[0].mounted
    assert part.stock[0].location.host_part_id == host
    assert part.stock[0].location.id is None
    assert "CineLog 35" in part.stock[0].location.label
    assert part.free_stock == () and len(part.mounted_stock) == 1
    assert (await store.get_part(host)).holds == 1
    assert (await store.get_stock(entry.id)).mounted

    inside = await store.contents(host)
    assert [(row["part_id"], row["stock"].amount) for row in inside["stock"]] == [(motor, 6)]


async def test_putting_into_a_box_takes_it_out(store):
    host, motor = await drone(store)
    entry = (await store.get_part(motor)).stock[0]
    await store.update_stock(entry.id, host_part_id=host)
    box = (await store.list_locations())[0]
    await store.update_stock(entry.id, location_id=box.id)
    after = (await store.get_part(motor)).stock[0]
    assert not after.mounted and after.location.id == box.id
    assert (await store.get_part(host)).holds == 0


async def test_new_stock_can_be_added_straight_into_a_thing(store):
    host, motor = await drone(store)
    await store.add_stock(motor, amount=4, accuracy=Accuracy.EXACT, host_part_id=host)
    part = await store.get_part(motor)
    assert [e.amount for e in part.mounted_stock] == [4]
    assert [e.amount for e in part.free_stock] == [6]


async def test_a_thing_does_not_go_into_itself(store):
    host, motor = await drone(store)
    motor_entry = (await store.get_part(motor)).stock[0]
    host_entry = (await store.get_part(host)).stock[0]
    with pytest.raises(StoreRefused):
        await store.update_stock(host_entry.id, host_part_id=host)
    await store.update_stock(motor_entry.id, host_part_id=host)
    # The drone sits in nothing that sits in the motor — but the other way round is a loop.
    with pytest.raises(StoreRefused):
        await store.update_stock(host_entry.id, host_part_id=motor)
    with pytest.raises(StoreNotFound):
        await store.update_stock(motor_entry.id, host_part_id=999999)


async def test_a_thing_with_things_inside_is_not_deleted(store):
    host, motor = await drone(store)
    entry = (await store.get_part(motor)).stock[0]
    await store.update_stock(entry.id, host_part_id=host)
    with pytest.raises(StoreRefused):
        await store.delete_part(host)
    await store.update_stock(entry.id, location_id=None)
    await store.delete_part(host)


async def test_mounting_can_be_undone(store):
    host, motor = await drone(store)
    entry = (await store.get_part(motor)).stock[0]
    await store.update_stock(entry.id, host_part_id=host)
    batch = (await store.history(limit=1))[0]["batch"]
    await store.undo(batch)
    assert not (await store.get_part(motor)).stock[0].mounted


async def test_merge_carries_what_was_inside(store):
    host, motor = await drone(store)
    cat = (await store.get_part(host)).category.id
    twin = await store.create_part("Cinelog35 (duplikat)", cat)
    entry = (await store.get_part(motor)).stock[0]
    await store.update_stock(entry.id, host_part_id=twin.id)
    await store.add_content_line(twin.id, "kamera DJI O3")
    await store.merge_parts(twin.id, host)
    inside = await store.contents(host)
    assert [row["part_id"] for row in inside["stock"]] == [motor]
    assert [line.text for line in inside["lines"]] == ["kamera DJI O3"]


# --- plain lines -----------------------------------------------------------------


async def test_plain_lines_of_contents(store):
    host, _ = await drone(store)
    line = await store.add_content_line(host, " kamera DJI O3 ")
    await store.add_content_line(host, "śmigła 3.5 cala", amount=4)
    assert line.text == "kamera DJI O3" and line.amount == 1
    assert (await store.get_part(host)).holds == 2
    changed = await store.update_content_line(line.id, text="kamera DJI O3 Air Unit")
    assert changed.text == "kamera DJI O3 Air Unit"
    # A line makes the thing findable by what is in it.
    assert host in await store.search("air unit")
    await store.delete_content_line(line.id)
    assert [c.text for c in (await store.contents(host))["lines"]] == ["śmigła 3.5 cala"]
    assert host not in await store.search("air unit")
    with pytest.raises(StoreRefused):
        await store.add_content_line(host, "  ")
