"""One photo with several parts must end up with all its proposals, even when
the assistant sends them in several (or parallel) `intake_propose` calls."""

import re
import asyncio

import pytest

from bom_agent import mcp_server
from bom_agent.config import Settings
from bom_agent.db import Database
from bom_agent.instructions import base_text
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue

from tests.test_issue73_proposals import JPEG, FakePartDb


def part(name, crop="0.0,0.0,0.3,0.3"):
    return {"name": name, "amount": 1, "category": "Czujniki", "force_new": True, "crop": crop, "shot": 1}


PARTS = [
    part("ISO1540", "0.0,0.0,0.3,0.3"),
    part("TCA9548A", "0.3,0.0,0.3,0.3"),
    part("PCA9306", "0.6,0.0,0.3,0.3"),
]


@pytest.fixture
def env(monkeypatch, tmp_path):
    database = Database(tmp_path / "bom.db")
    database.migrate()
    queue = IntakeQueue(database, tmp_path / "photos")
    store = ProposalStore(database)
    client = FakePartDb()
    monkeypatch.setattr(mcp_server, "get_queue", lambda: queue)
    monkeypatch.setattr(mcp_server, "get_proposals", lambda: store)
    monkeypatch.setattr(mcp_server, "get_client", lambda: client)
    monkeypatch.setattr(mcp_server, "get_settings", lambda: Settings())
    return queue, store


async def call(arguments):
    result = await mcp_server.mcp.call_tool("intake_propose", arguments)
    return "\n".join(b.text for b in result.content if hasattr(b, "text"))


async def names(store, item_id):
    return sorted(p.name for p in await store.list(item_id=item_id))


ALL = sorted(p["name"] for p in PARTS)


async def test_three_parts_in_one_call(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    await call({"item_id": item.id, "parts": PARTS})
    assert await names(store, item.id) == ALL


async def test_three_sequential_single_calls(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    for p in PARTS:
        text = await call({"item_id": item.id, "parts": [p]})
        assert "Nie zapisano" not in text, text
    # the same part sent once more is not duplicated
    await call({"item_id": item.id, "parts": [PARTS[1]]})
    assert await names(store, item.id) == ALL


async def test_concurrent_calls_lose_nothing_and_duplicate_nothing(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    await asyncio.gather(
        *(call({"item_id": item.id, "parts": [p]}) for p in PARTS),
        call({"item_id": item.id, "parts": [PARTS[0]]}),
    )
    assert await names(store, item.id) == ALL


async def test_retry_with_complete_set_after_partial_save(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    await call({"item_id": item.id, "parts": [PARTS[0]]})
    text = await call({"item_id": item.id, "parts": PARTS})
    assert "Nie zapisano" not in text, text
    assert await names(store, item.id) == ALL


async def test_same_name_different_crop_are_two_parts(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    await call({"item_id": item.id, "parts": [part("ISO1540", "0,0,.3,.3")]})
    await call({"item_id": item.id, "parts": [part("ISO1540", "0.5,0,.3,.3")]})
    assert len(await store.list(item_id=item.id)) == 2


async def test_edited_proposal_refuses_and_changes_nothing(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    await call({"item_id": item.id, "parts": [PARTS[0]]})
    (first,) = await store.list(item_id=item.id)
    await store.edit(first.id, {"name": "ISO1540DWR"})
    text = await call({"item_id": item.id, "parts": PARTS})
    assert "człowiek już dotknął" in text and "finish_job" in text
    (only,) = await store.list(item_id=item.id)
    assert only.name == "ISO1540DWR"


async def test_decided_proposal_refuses_and_changes_nothing(env):
    queue, store = env
    item = await queue.add_photo(JPEG)
    await call({"item_id": item.id, "parts": PARTS[:2]})
    first, second = await store.list(item_id=item.id)
    await store.decide(first.id, "rejected", note="nie")
    text = await call({"item_id": item.id, "parts": PARTS})
    assert "człowiek już dotknął" in text
    assert [p.id for p in await store.list(item_id=item.id)] == [second.id]
    assert len(await store.list(item_id=item.id, status=None)) == 2


async def test_rerecognition_after_analyse_again_is_not_blocked(env):
    """'Analyse again' rejects the old cards first; the new run starts clean."""
    queue, store = env
    item = await queue.add_photo(JPEG)
    await call({"item_id": item.id, "parts": [PARTS[0]]})
    (old,) = await store.list(item_id=item.id)
    await store.decide(old.id, "rejected", note="ponowna analiza")
    await call({"item_id": item.id, "parts": PARTS})
    assert await names(store, item.id) == ALL


def test_instructions_state_the_one_call_rule():
    text = base_text()
    assert "ONE `intake_propose` call" in text
    # the instruction text is versioned; each change bumps it (the exact value is pinned elsewhere)
    assert re.search(r"^Version: \d{4}-\d{2}-\d{2}\.\d+$", text, re.M)
