"""The planner sees the box sizes: the legend of box codes opens the digest
and closes every plan_placement answer (16 jack sockets planned into a 30×30 mm
compartment, 2026-11-20)."""

import pytest

from bom_agent import mcp_server
from bom_agent.digest import box_legend, inventory_digest
from bom_agent.inventory_admin import set_box_codes
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def hub(tmp_path):
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    return store


async def test_digest_starts_with_the_box_legend_and_plan_repeats_it(hub, monkeypatch):
    assert await box_legend(hub) == ""
    await set_box_codes(hub, [
        {"code": "M", "text": "małe pudełko 3×5 (przegródki 30×30 mm)"},
        {"code": "K", "text": "karton na duże elementy", "bags": True},
    ])
    text = await inventory_digest(hub)
    assert text.startswith("OZNACZENIA PUDEŁEK")
    assert "M = małe pudełko 3×5 (przegródki 30×30 mm)" in text and "szuka się po #" in text
    assert "OZNACZENIA" not in await inventory_digest(hub, scope="czujniki")
    monkeypatch.setattr(mcp_server, "get_store", lambda: hub)
    out = await mcp_server.plan_placement([{"part": 127, "box": "Tranzystory", "reason": "x"}])
    assert "przegródki 30×30 mm" in out and "zmieści" in out
