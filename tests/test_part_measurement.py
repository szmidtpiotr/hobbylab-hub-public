"""Measuring a part that is already in stock (2026-11-19): the new tester
result replaces the part's previous measurement; queue items still take one."""

import pytest

from bom_agent import mcp_server
from bom_agent import warsztat_edit as edit
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample

DIODE = {"kind": "component", "part": "diode", "ok": True, "pins": {"A": 2, "K": 3},
         "vf_mv": 431, "vcc_mv": 5091, "id": 246, "ts": 1795116274.6}
DIODE_AGAIN = {**DIODE, "vf_mv": 455, "id": 250}
NOTHING = {"kind": "component", "part": "none", "ok": False, "id": 251}


async def _no_network(url):
    return b"file", "application/pdf"


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db", downloader=_no_network)
    await import_inventory(PartDbStore(sample()), target)
    return target


def _vf(part):
    return [p.value for p in part.params if p.name == "Vf"]


async def test_second_measurement_replaces_the_first(store):
    await edit.set_measurement(store, 126, DIODE, "https://w.example/s.svg")
    await edit.set_measurement(store, 126, DIODE_AGAIN, "https://w.example/s.svg")
    part = await store.get_part(126)
    assert part.measured
    assert _vf(part) == ["455 mV"]
    drawings = [m for m in part.media if m.name == edit.SCHEMATIC_NAME]
    assert len(drawings) == 1


async def test_empty_socket_is_not_saved(store):
    with pytest.raises(edit.EditError):
        await edit.set_measurement(store, 126, NOTHING)
    assert not (await store.get_part(126)).measured


async def test_mcp_tool_measures_into_a_part(store, monkeypatch):
    from bom_agent import tester_client

    async def fake_measure(self):
        return DIODE

    monkeypatch.setattr(tester_client.TesterClient, "measure", fake_measure)
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    result = await mcp_server.mcp.call_tool("measure_with_tester", {"part": "P412"})
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    assert "zapisane przy #126" in text
    assert _vf(await store.get_part(126)) == ["431 mV"]


async def test_mcp_tool_wants_exactly_one_target(store, monkeypatch):
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    result = await mcp_server.mcp.call_tool("measure_with_tester", {})
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    assert "dokładnie jedno" in text
