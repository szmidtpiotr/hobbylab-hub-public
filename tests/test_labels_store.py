"""Bag labels: the inventory remembers which parts have a printed label."""

import pytest

from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.warsztat import part_card
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    s = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), s)
    return s


async def test_part_without_label(store):
    assert await store.labeled(126) is None


async def test_mark_labeled_remembers_template_and_time(store):
    await store.mark_labeled(126, "bag")
    got = await store.labeled(126)
    assert got["template"] == "bag" and got["printed_at"]


async def test_second_print_updates_not_duplicates(store):
    await store.mark_labeled(126, "bag")
    await store.mark_labeled(126, "large")
    assert (await store.labeled(126))["template"] == "large"
    with store._tx() as conn:
        assert conn.execute("SELECT COUNT(*) FROM part_label WHERE part_id = 126").fetchone()[0] == 1


async def test_card_says_labeled(store):
    assert (await part_card(store, 126, "https://x"))["labeled"] is None
    await store.mark_labeled(126, "bag")
    assert (await part_card(store, 126, "https://x"))["labeled"]["template"] == "bag"


async def test_partdb_store_has_no_labels():
    assert await PartDbStore(sample()).labeled(126) is None
