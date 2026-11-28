"""`part_update` — the assistant corrects a part card itself (2026-11-19: the
germanium diode P890 was identified as Д9М, but there was no tool for it)."""

import pytest

from bom_agent import mcp_server
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


async def _no_network(url):
    return b"file", "application/pdf"


@pytest.fixture
async def store(tmp_path, monkeypatch):
    target = SqliteStore(tmp_path / "hub.db", downloader=_no_network)
    await import_inventory(PartDbStore(sample()), target)
    monkeypatch.setattr(mcp_server, "get_store", lambda: target)
    return target


async def call(arguments):
    result = await mcp_server.mcp.call_tool("part_update", arguments)
    assert not result.is_error, result.content
    return "\n".join(b.text for b in result.content if hasattr(b, "text"))


async def test_fields_and_stock_note_are_corrected(store):
    text = await call(
        {
            "part": "P412",
            "name": "Dioda Д9М",
            "mpn": "Д9М",
            "stock_note": "Д9М z kodu barwnego",
        }
    )
    assert "Zapisane" in text
    part = await store.get_part(126)
    assert part.name == "Dioda Д9М" and part.mpn == "Д9М"
    assert part.stock[0].description == "Д9М z kodu barwnego"


async def test_unknown_part_is_reported(store):
    assert "Nie wiem" in await call({"part": "P999", "name": "x"})


async def test_nothing_to_change(store):
    assert "Nic do zmiany" in await call({"part": "P412"})
