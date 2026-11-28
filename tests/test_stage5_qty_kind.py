"""Stage 5, change 2: the shape of a quantity on a queue item
(design: docs/formularz-czesci-hub2.md 4.3).

`POST /api/intake/{id}/qty` takes an optional `kind` (`exact` default, `approx`,
`some`); the queue keeps it in `qty_kind` (migration 15); the proposal and the
text for the assistant follow it. Without `kind` everything is as before.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from bom_agent import mcp_server
from bom_agent.config import Settings, load_settings
from bom_agent.db import MIGRATIONS, SCHEMA_VERSION, Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample
from tests.test_issue73_proposals import JPEG, FakePartDb, payload

FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10


# --- migration -----------------------------------------------------------------


def test_migration_15_adds_a_nullable_qty_kind_and_keeps_items(tmp_path):
    path = tmp_path / "bom.db"
    conn = sqlite3.connect(path)
    for version, statements in MIGRATIONS:
        if version > 14:
            break
        for statement in statements:
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version={version}")
    conn.execute(
        "INSERT INTO intake_item (id, kind, payload_path, created_at, qty)"
        " VALUES (7, 'photo', '/x.jpg', '2026-11-01', 4)"
    )
    conn.commit()
    conn.close()

    assert Database(path).migrate() == SCHEMA_VERSION >= 15

    conn = sqlite3.connect(path)
    row = conn.execute("SELECT qty, qty_kind FROM intake_item WHERE id = 7").fetchone()
    conn.close()
    assert row == (4, None)  # an old item stays "counted exactly"


# --- the route -------------------------------------------------------------------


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
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
                "MEDIA_DIR": str(tmp_path / "media"),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def a_photo(client):
    return client.post(
        "/api/intake/photo", files={"photo": ("k.jpg", FAKE_JPEG, "image/jpeg")}
    ).json()["id"]


def test_the_item_json_has_qty_kind_null_by_default(client):
    item_id = a_photo(client)
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 3}).json()
    assert out["qty"] == 3 and out["qty_kind"] is None


def test_without_kind_it_is_exactly_as_before(client):
    item_id = a_photo(client)
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 5})
    assert out.status_code == 200
    assert (out.json()["qty"], out.json()["qty_kind"]) == (5, None)
    cleared = client.post(f"/api/intake/{item_id}/qty", json={"qty": None}).json()
    assert (cleared["qty"], cleared["qty_kind"]) == (None, None)


def test_exact_kind_is_the_same_as_no_kind(client):
    item_id = a_photo(client)
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 5, "kind": "exact"})
    assert (out.json()["qty"], out.json()["qty_kind"]) == (5, None)


def test_approx_keeps_the_number_and_the_kind(client):
    item_id = a_photo(client)
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 40, "kind": "approx"})
    assert out.status_code == 200
    assert (out.json()["qty"], out.json()["qty_kind"]) == (40, "approx")


def test_approx_without_a_number_is_refused(client):
    item_id = a_photo(client)
    out = client.post(f"/api/intake/{item_id}/qty", json={"kind": "approx"})
    assert out.status_code == 400


def test_some_drops_the_number(client):
    item_id = a_photo(client)
    client.post(f"/api/intake/{item_id}/qty", json={"qty": 9})
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 9, "kind": "some"})
    assert out.status_code == 200
    assert (out.json()["qty"], out.json()["qty_kind"]) == (None, "some")


def test_an_exact_number_afterwards_clears_an_earlier_kind(client):
    item_id = a_photo(client)
    client.post(f"/api/intake/{item_id}/qty", json={"kind": "some"})
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 2})
    assert (out.json()["qty"], out.json()["qty_kind"]) == (2, None)


def test_unknown_kind_is_refused_and_changes_nothing(client):
    item_id = a_photo(client)
    client.post(f"/api/intake/{item_id}/qty", json={"qty": 3})
    out = client.post(f"/api/intake/{item_id}/qty", json={"qty": 8, "kind": "lots"})
    assert out.status_code == 400
    assert "lots" in out.json()["error"]
    again = client.post(f"/api/intake/{item_id}/qty", json={"qty": 3}).json()
    assert again["qty"] == 3


async def one_proposal(client, item_id, **extra):
    (proposal,) = await client.app.state.proposals.create(
        item_id,
        [({"name": "Nowa część", "amount": 1, "category": "Czujniki", **extra}, {})],
    )
    return proposal


async def test_the_waiting_proposal_follows_the_kind(client):
    item_id = a_photo(client)
    proposal = await one_proposal(client, item_id, bucket="dużo")

    client.post(f"/api/intake/{item_id}/qty", json={"qty": 40, "kind": "approx"})
    got = await client.app.state.proposals.get(proposal.id)
    assert got.payload["amount"] == 40
    assert got.payload["instock_unknown"] is True
    assert got.payload["bucket"] == ""

    client.post(f"/api/intake/{item_id}/qty", json={"kind": "some"})
    got = await client.app.state.proposals.get(proposal.id)
    assert got.payload["amount"] == 0 and got.payload["instock_unknown"] is True

    client.post(f"/api/intake/{item_id}/qty", json={"qty": 6, "kind": "exact"})
    got = await client.app.state.proposals.get(proposal.id)
    assert got.payload["amount"] == 6 and got.payload["instock_unknown"] is False


async def test_without_kind_the_proposal_edit_is_as_before(client):
    item_id = a_photo(client)
    proposal = await one_proposal(client, item_id, bucket="dużo")
    client.post(f"/api/intake/{item_id}/qty", json={"qty": 7})
    got = await client.app.state.proposals.get(proposal.id)
    assert got.payload["amount"] == 7 and got.payload["instock_unknown"] is False
    assert got.payload["bucket"] == "dużo"  # untouched, as today


@pytest.mark.parametrize(
    "body, accuracy, amount",
    [
        ({"qty": 40, "kind": "approx"}, Accuracy.APPROX, 40),
        ({"kind": "some"}, Accuracy.PRESENT, 0),
        ({"qty": 6, "kind": "exact"}, Accuracy.EXACT, 6),
    ],
)
async def test_approval_after_the_kind_writes_that_stock(client, body, accuracy, amount):
    item_id = a_photo(client)
    proposal = await one_proposal(client, item_id)
    client.post(f"/api/intake/{item_id}/qty", json=body)
    assert client.post(f"/api/proposals/{proposal.id}/approve").status_code == 200
    parts = await client.app.state.store.list_parts()
    (found,) = [p for p in parts if p.name == "Nowa część"]
    part = await client.app.state.store.get_part(found.id)
    assert (part.stock[0].accuracy, part.stock[0].amount) == (accuracy, amount)


# --- the assistant's side (MCP) ----------------------------------------------------


@pytest.fixture
def mcp_env(monkeypatch, tmp_path):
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


async def call(name, arguments):
    result = await mcp_server.mcp.call_tool(name, arguments)
    return "\n".join(b.text for b in result.content if hasattr(b, "text"))


@pytest.mark.parametrize(
    "kind, qty, unknown, amount, said",
    [
        (None, 12, False, 12, "ILOŚĆ podana przez użytkownika: 12 szt."),
        ("exact", 12, False, 12, "ILOŚĆ podana przez użytkownika: 12 szt."),
        ("approx", 12, True, 12, "około 12 szt."),
        ("some", None, True, 0, "jest, nie liczone"),
    ],
)
async def test_the_assistant_hears_and_proposes_the_kind(
    mcp_env, kind, qty, unknown, amount, said
):
    queue, store = mcp_env
    item = await queue.add_photo(JPEG, location_hint="A/A1")
    await queue.set_qty(item.id, qty, kind)

    pending = await call("intake_pending", {"limit": 5})
    assert said in pending

    await call(
        "intake_propose",
        {"item_id": item.id, "parts": [payload(amount=1, instock_unknown=False)]},
    )
    (saved,) = await store.list(item_id=item.id)
    assert saved.payload["amount"] == amount
    assert saved.payload["instock_unknown"] is unknown


async def test_no_user_quantity_leaves_the_assistants_own_count(mcp_env):
    queue, store = mcp_env
    item = await queue.add_photo(JPEG, location_hint="A/A1")
    await call("intake_propose", {"item_id": item.id, "parts": [payload(amount=3)]})
    (saved,) = await store.list(item_id=item.id)
    assert saved.payload["amount"] == 3
