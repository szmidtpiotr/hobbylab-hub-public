"""P5.9 (2026-11-26): the Add screen's polling must not saturate the hub.

Measured on a copy of live data: `GET /api/proposals?status=pending` took
~2 s of pure Python per call (place hints worked out per card over ~1600
parts and ~660 places), `/api/hub/status` and `/api/recovery/slots` loaded
the whole parts list every time. Now the parts and places lists and the
place hints are kept per *data stamp* (`bom_agent.data_stamp`: SQLite's
`PRAGMA data_version` + the file's inode), which moves on every commit by
any connection or process.

These tests prove:
(a) the answers are byte-for-byte the same with the caches on and off, also
    right after a write through every kind of write path — so a cache never
    serves stale data (including a write from another process and an MCP tool);
(b) `/api/hub/changes` moves on every such write and stays put while idle;
(c) a coarse timing guard on ~1500 synthetic parts.
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bom_agent import mcp_server
from bom_agent import recovery as rec
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

ROOT = Path(__file__).resolve().parent.parent

# What the Add screen polls (pwa/hub2/add.js `load`) plus the shell's status.
ENDPOINTS = (
    "/api/proposals?status=pending&limit=500",
    "/api/proposals?status=pending&limit=200",
    "/api/proposals?status=all&limit=200",
    "/api/intake?status=pending&limit=200",
    "/api/intake?limit=200",
    "/api/recovery/slots",
    "/api/hub/status",
)


def _id(ref: str) -> int:
    return int(str(ref).rsplit("/", 1)[-1])


async def _seed(store: SqliteStore, queue: IntakeQueue, proposals) -> dict:
    """Boxes with compartments (one full, one with room, one holding a part
    the queue knows) and waiting things that hit every hint branch."""
    category = (await store.list_categories())[0]
    ids: dict = {}

    async def box(name: str, cells: int) -> tuple[int, list[int]]:
        b = await store.create_location(name, None)
        return b.id, [(await store.create_location(f"{i:02d}", b.id)).id for i in range(1, cells + 1)]

    async def part(name: str, where: int | None, amount: int = 3) -> tuple[int, int]:
        p = await store.create_part(name, category.id)
        ref = await store.add_stock(p.id, amount=amount, accuracy=Accuracy.EXACT, location_id=where)
        return p.id, _id(ref)

    ids["m04"], m04 = await box("M04 STABILIZATORY TO-220", 2)
    ids["m05"], ids["m05_cells"] = await box("M05 STABILIZATORY SMD", 3)
    ids["kp"], kp = await box("K01 KARTON PERF", 2)
    await part("LM7805", m04[0])
    await part("LM317T", m04[1])
    ids["mc34063"], ids["mc34063_stock"] = await part("MC34063", ids["m05_cells"][0])
    ids["ne555"], _ = await part("NE555 perf", kp[0])

    async def waiting(payload: dict, hint: str = "") -> tuple[int, int]:
        item = await queue.add_text(payload["name"], kind="manual")
        if hint:
            await queue.set_box_hint(item.id, hint)
        (proposal,) = await proposals.create(item.id, [({"amount": 2, "category": category.name, **payload}, {})])
        return item.id, proposal.id

    ids["full"] = await waiting({"name": "LT1370CT7", "package": "TO-220-7", "box_hint": "M04 STABILIZATORY TO-220"},
                                "M04 STABILIZATORY TO-220")
    ids["room"] = await waiting({"name": "TL494", "box_hint": "M05 STABILIZATORY SMD"}, "M05 STABILIZATORY SMD")
    ids["room2"] = await waiting({"name": "UC3843", "box_hint": "M05 STABILIZATORY SMD"}, "M05 STABILIZATORY SMD")
    ids["known"] = await waiting({"name": "NE555 perf"})
    ids["missing"] = await waiting({"name": "AMS1117", "box_hint": "Stabilizatory LDO"}, "Stabilizatory LDO")
    ids["chosen"] = await waiting({"name": "BC547 perf", "location": "K01 KARTON PERF"})
    return ids


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    settings = load_settings(
        {
            "PARTDB_API_TOKEN": "t",
            "INVENTORY_STORE": "sqlite",
            "HUB_DB_PATH": str(store.path),
            "BOM_DB_PATH": str(tmp_path / "bom.db"),
            "MEDIA_DIR": str(tmp_path / "media"),
        }
    )
    app = create_app(settings, queue=queue)
    with TestClient(app) as client:
        ids = await _seed(store, queue, app.state.proposals)

        async def wake(kind):
            return {"status": "started"}

        app.state.wake = wake
        client.ids = ids
        client.settings = settings
        yield client


def _set_cache(client, on: bool) -> None:
    client.app.state.store.read_cache = on


def _snap(client) -> dict[str, str]:
    out = {}
    for url in ENDPOINTS:
        response = client.get(url)
        assert response.status_code == 200, (url, response.text)
        out[url] = json.dumps(response.json(), sort_keys=True)
    return out


def _cached_equals_uncached(client) -> dict[str, str]:
    """The cached answers (first a fill, then a hit) equal the uncached ones."""
    _set_cache(client, True)
    filled = _snap(client)
    hit = _snap(client)
    _set_cache(client, False)
    plain = _snap(client)
    _set_cache(client, True)
    for url in ENDPOINTS:
        assert filled[url] == plain[url], url
        assert hit[url] == plain[url], url
    return plain


def _stamp(client) -> str:
    return client.get("/api/hub/changes").json()["stamp"]


async def test_hints_are_there_and_cached_answers_equal_uncached(hub):
    plain = _cached_equals_uncached(hub)
    cards = {c["id"]: c for c in json.loads(plain["/api/proposals?status=pending&limit=500"])["proposals"]}
    ids = hub.ids
    assert cards[ids["full"][1]]["box_state"] == "full"
    assert cards[ids["full"][1]]["place_alternatives"]["reason"] == "full"
    # the full card's related-box row claims M05/02, so the next cards get the next ones
    assert cards[ids["full"][1]]["place_alternatives"]["alternatives"][1]["code"] == "M05/02"
    assert cards[ids["room"][1]]["slot_hint"]["code"] == "M05/03"
    assert cards[ids["room2"][1]].get("box_state") == "full"
    assert cards[ids["known"][1]]["slot_hint"]["known"] is True
    assert cards[ids["missing"][1]]["place_alternatives"]["reason"] == "missing"
    assert "slot_hint" not in cards[ids["chosen"][1]]


async def _write_and_check(client, write) -> None:
    """Warm the caches, write, and the very next cached answer must already
    show the write — equal to the uncached one and different from before."""
    before = _cached_equals_uncached(client)
    stamp = _stamp(client)
    await write()
    after = _cached_equals_uncached(client)
    assert after != before, "the write should change what the Add screen shows"
    assert _stamp(client) != stamp


async def test_new_stock_from_another_process_invalidates(hub):
    """The assistant writes through MCP in another process (docker exec)."""
    cell = hub.ids["m05_cells"][1]  # where TL494 was going
    path = hub.app.state.store.path
    code = textwrap.dedent(f"""
        import asyncio
        from bom_agent.store.base import Accuracy
        from bom_agent.store.sqlite import SqliteStore
        async def main():
            s = SqliteStore({str(path)!r}, actor="agent")
            p = await s.create_part("Other process part", None)
            await s.add_stock(p.id, amount=1, accuracy=Accuracy.EXACT, location_id={cell})
        asyncio.run(main())
    """)

    async def write():
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)  # noqa: S603 — our own code

    await _write_and_check(hub, write)


async def test_move_in_the_apps_own_store_invalidates(hub):
    store = hub.app.state.store

    async def write():
        await store.update_stock(hub.ids["mc34063_stock"], location_id=hub.ids["m05_cells"][2])

    await _write_and_check(hub, write)


async def test_approve_invalidates(hub):
    async def write():
        response = hub.post(f"/api/proposals/{hub.ids['room'][1]}/approve")
        assert response.status_code == 200, response.text

    await _write_and_check(hub, write)


async def test_set_place_hint_invalidates(hub):
    async def write():
        response = hub.post(f"/api/intake/{hub.ids['missing'][0]}/location", data={"text": "M05 STABILIZATORY SMD"})
        assert response.status_code == 200, response.text

    await _write_and_check(hub, write)


async def test_recovery_place_invalidates(hub):
    store = hub.app.state.store

    async def lot():
        slot = await rec.ensure_slot(store, "P1-05")
        part = await store.create_part("TL431 perf", None)
        return _id(await store.add_stock(part.id, amount=1, accuracy=Accuracy.EXACT, location_id=slot.id))

    lot_id = await lot()

    async def write():  # the write itself goes through the HTTP route
        response = hub.post(f"/api/recovery/lots/{lot_id}/place", json={"box_id": hub.ids["m05_cells"][1]})
        assert response.status_code == 200, response.text

    await _write_and_check(hub, write)


async def test_mcp_tool_write_invalidates(hub, monkeypatch):
    agent = SqliteStore(hub.app.state.store.path, actor="agent")  # another store, as in the MCP process
    monkeypatch.setattr(mcp_server, "get_store", lambda: agent)

    async def write():
        out = await mcp_server.part_update(f"#{hub.ids['ne555']}", name="NE555 perf renamed")
        assert "name" in out, out

    await _write_and_check(hub, write)


async def test_changes_stamp_stays_put_while_polling_and_is_cheap(hub):
    first = hub.get("/api/hub/changes").json()
    assert set(first) == {"stamp", "inventory", "queue", "settings"}
    for _ in range(3):
        _snap(hub)
        hub.get("/api/assistant")
    assert hub.get("/api/hub/changes").json() == first
    started = time.perf_counter()
    for _ in range(50):
        hub.get("/api/hub/changes")
    assert (time.perf_counter() - started) / 50 < 0.05  # ≪ 10 ms on a quiet machine


async def test_changes_stamp_moves_on_queue_and_settings_writes(hub):
    queue_before = hub.get("/api/hub/changes").json()
    await hub.app.state.queue.add_text("a new waiting thing", kind="manual")
    queue_after = hub.get("/api/hub/changes").json()
    assert queue_after["queue"] != queue_before["queue"] and queue_after["stamp"] != queue_before["stamp"]
    assert queue_after["inventory"] == queue_before["inventory"]
    response = hub.put("/api/settings/recovery-boxes", json={"boxes": [{"box": 1, "slots": 12}]})
    assert response.status_code == 200, response.text
    after = hub.get("/api/hub/changes").json()
    assert after["settings"] != queue_after["settings"] and after["stamp"] != queue_after["stamp"]


async def test_restore_swap_of_the_file_moves_the_stamp(hub, tmp_path):
    """A restore replaces hub.db with another file (os.replace)."""
    import os

    store = hub.app.state.store
    before = hub.get("/api/hub/changes").json()["inventory"]
    copy = tmp_path / "swap.db"
    store.backup_to(copy)
    for side in ("-wal", "-shm"):
        Path(f"{store.path}{side}").unlink(missing_ok=True)
    os.replace(copy, store.path)
    assert hub.get("/api/hub/changes").json()["inventory"] != before
    _cached_equals_uncached(hub)


# --- (c) a coarse timing guard ---------------------------------------------------------


async def test_listing_on_1500_parts_is_fast_when_nothing_changed(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    store.migrate()
    category = await store.create_category("Układy scalone perf", None)
    boxes = []
    for b in range(40):
        box = await store.create_location(f"M{b + 1:02d} RODZINA{b % 7} TO-220", None)
        boxes.append([(await store.create_location(f"{i:02d}", box.id)).id for i in range(1, 16)])
    with store._tx() as conn:  # 1500 parts in one go (the store's API would take minutes)
        for n in range(1500):
            pid = conn.execute(
                "INSERT INTO part (name, category_id) VALUES (?, ?)", (f"CHIP{n} perf", category.id)
            ).lastrowid
            conn.execute(
                "INSERT INTO stock (part_id, location_id, amount, accuracy, position) VALUES (?, ?, 1, 'exact', 1)",
                (pid, boxes[n % 40][n % 15]),
            )
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "BOM_DB_PATH": str(tmp_path / "bom.db"), "MEDIA_DIR": str(tmp_path / "media")}),
        queue=queue,
    )
    with TestClient(app) as client:
        for k in range(30):  # waiting things on full boxes: the expensive branch
            item = await queue.add_text(f"NEW{k}", kind="manual")
            hint = f"M{k % 40 + 1:02d} RODZINA{k % 7} TO-220"
            await queue.set_box_hint(item.id, hint)
            await app.state.proposals.create(item.id, [({"name": f"NEW{k}", "amount": 1, "box_hint": hint,
                                                          "category": category.name}, {})])
        url = "/api/proposals?status=pending&limit=500"
        started = time.perf_counter()
        cold = client.get(url)
        cold_s = time.perf_counter() - started
        assert cold.status_code == 200
        times = []
        for _ in range(5):
            started = time.perf_counter()
            assert client.get(url).json() == cold.json()
            times.append(time.perf_counter() - started)
        assert cold_s < 30  # the uncached work, generous for a loaded machine
        assert statistics.median(times) < 1.0, times  # ~20 ms on a quiet machine
        started = time.perf_counter()
        client.get("/api/recovery/slots")
        client.get("/api/hub/status")
        assert time.perf_counter() - started < 2.0
