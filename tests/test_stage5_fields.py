"""Stage 5, change 1: `fields` on a proposal (design: docs/formularz-czesci-hub2.md 4.2).

`PATCH /api/proposals/{id}` accepts `fields` (manufacturer, package, mount,
datasheet_url, shop_url). After approval they go to a NEW part through the
Warsztat edit path; a failure there is a warning, not an undo. Without
`fields` nothing changes — the first test pins what a manufacturer typed into
a proposal does today (it is lost: `create_part` does not receive it).
"""

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10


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


async def a_proposal(client, **payload):
    """A pending proposal on a fresh queue item (what the assistant would leave)."""
    item = await client.app.state.queue.add_text("a thing", kind="manual")
    body = {"name": "Nowa część", "amount": 3, "category": "Czujniki", **payload}
    (proposal,) = await client.app.state.proposals.create(
        item.id, [(body, {"action": "create"})]
    )
    return proposal


async def part_named(client, name):
    parts = await client.app.state.store.list_parts()
    (found,) = [p for p in parts if p.name == name]
    return await client.app.state.store.get_part(found.id)


# --- what happens today ----------------------------------------------------------


async def test_manufacturer_typed_in_a_proposal_is_lost_without_fields(client):
    """FINDING (design 4.2): `create_part` is not given the manufacturer, so the
    one typed into a proposal is dropped on approval. Pinned as the behaviour
    of a payload without `fields` — the old interface keeps it."""
    proposal = await a_proposal(client, manufacturer="Acme")
    assert client.patch(
        f"/api/proposals/{proposal.id}", json={"manufacturer": "Acme"}
    ).status_code == 200
    ok = client.post(f"/api/proposals/{proposal.id}/approve")
    assert ok.status_code == 200, ok.text
    part = await part_named(client, "Nowa część")
    assert part.manufacturer == ""
    assert ok.json()["warnings"] == []


async def test_without_fields_the_payload_and_the_part_are_as_before(client):
    proposal = await a_proposal(client)
    edited = client.patch(f"/api/proposals/{proposal.id}", json={"amount": 7})
    assert edited.status_code == 200
    assert "fields" not in edited.json()["payload"]
    assert client.post(f"/api/proposals/{proposal.id}/approve").status_code == 200
    part = await part_named(client, "Nowa część")
    assert (part.manufacturer, part.package, part.mount) == ("", "", "")
    assert part.offers == () and not [m for m in part.media if m.kind == "datasheet"]


# --- PATCH ------------------------------------------------------------------------


async def test_patch_keeps_fields_in_the_payload(client):
    proposal = await a_proposal(client)
    fields = {"manufacturer": " Acme ", "package": "SOT-23", "mount": "smd"}
    out = client.patch(f"/api/proposals/{proposal.id}", json={"fields": fields})
    assert out.status_code == 200, out.text
    assert out.json()["payload"]["fields"] == {
        "manufacturer": "Acme",
        "package": "SOT-23",
        "mount": "smd",
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"price": "1"},  # unknown key
        {"manufacturer": 5},  # wrong value type
        {"manufacturer": None},
        ["manufacturer"],  # not a dict
        "Acme",
    ],
)
async def test_patch_refuses_bad_fields_like_other_bad_keys(client, bad):
    proposal = await a_proposal(client)
    out = client.patch(f"/api/proposals/{proposal.id}", json={"fields": bad})
    assert out.status_code == 409
    assert "fields" in out.json()["error"]
    # nothing was written
    again = client.get("/api/proposals").json()["proposals"]
    assert all("fields" not in p["payload"] for p in again)


async def test_patch_with_fields_still_refuses_unknown_proposal_keys(client):
    proposal = await a_proposal(client)
    out = client.patch(
        f"/api/proposals/{proposal.id}", json={"fields": {}, "shot": 3}
    )
    assert out.status_code == 409


# --- approval ---------------------------------------------------------------------


async def test_approval_writes_fields_to_the_new_part(client):
    proposal = await a_proposal(client)
    fields = {
        "manufacturer": "Acme",
        "package": "SOT-23",
        "mount": "smd",
        "datasheet_url": "https://acme.example/ds.pdf",
        "shop_url": "https://botland.com.pl/p/1",
    }
    client.patch(f"/api/proposals/{proposal.id}", json={"fields": fields})
    ok = client.post(f"/api/proposals/{proposal.id}/approve")
    assert ok.status_code == 200, ok.text
    assert ok.json()["warnings"] == []
    part = await part_named(client, "Nowa część")
    assert part.manufacturer == "Acme"
    assert part.package == "SOT-23"
    assert part.mount == "SMD"  # update_fields upper-cases it
    assert any(
        m.kind == "datasheet" and m.url == "https://acme.example/ds.pdf"
        for m in part.media
    )
    assert any(o.url == "https://botland.com.pl/p/1" for o in part.offers)


async def test_a_failed_link_is_a_warning_not_a_rollback(client):
    proposal = await a_proposal(client)
    client.patch(
        f"/api/proposals/{proposal.id}",
        json={"fields": {"manufacturer": "Acme", "shop_url": "ftp://nope"}},
    )
    ok = client.post(f"/api/proposals/{proposal.id}/approve")
    assert ok.status_code == 200, ok.text
    assert any("Link musi" in w for w in ok.json()["warnings"])
    part = await part_named(client, "Nowa część")  # the part and its stock are there
    assert part.manufacturer == "Acme"
    assert part.stock and part.stock[0].amount == 3
    stored = client.get("/api/proposals", params={"status": "approved"}).json()
    assert any(p["status"] == "approved" for p in stored["proposals"])


async def test_fields_are_not_written_to_a_part_that_already_existed(client):
    """The name matches a part we have: stock goes onto it, its card is left alone."""
    proposal = await a_proposal(client, name="HC-SR501 czujnik ruchu PIR")
    client.patch(
        f"/api/proposals/{proposal.id}", json={"fields": {"manufacturer": "Acme"}}
    )
    assert client.post(f"/api/proposals/{proposal.id}/approve").status_code == 200
    part = await part_named(client, "HC-SR501 czujnik ruchu PIR")
    assert part.manufacturer == ""
