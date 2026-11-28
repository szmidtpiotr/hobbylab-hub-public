"""Stage 5, change 3: adding a NEW part at once
(design: docs/formularz-czesci-hub2.md section 5).

`POST /api/hub/parts/direct` writes the part, its bag-numbered stock and its
photos now, through the same approval as a tap on the Add screen, and queues a
`review` job so the assistant completes the card. The old route
`/api/hub/parts` is untouched (still only a queue item).
"""

import json

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.jobs import JobBoard
from bom_agent.manual_add import DIRECT_NOTE, direct_review_note
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10
BOX = 11  # "A/A1"
SECTION_PARTS, SECTION_TOOLS = 1, 2
CAT_SENSORS = 2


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
        c.woken = []

        async def wake(kind):
            c.woken.append(kind)
            return {"status": "started"}

        app.state.wake = wake
        yield c


def add(client, spec, photos=()):
    files = [("photos", (f"p{i}.jpg", JPEG, "image/jpeg")) for i, _ in enumerate(photos)]
    return client.post(
        "/api/hub/parts/direct", data={"spec": json.dumps(spec)}, files=files or None
    )


def base(**extra):
    return {"name": "Nowa część", "section": SECTION_PARTS, "box": BOX, "quantity": {"kind": "exact", "n": 4}, **extra}


async def snapshot(client):
    """What a refused add must not change: parts, queue items, proposals, jobs."""
    return (
        len(await client.app.state.store.list_parts()),
        len(await client.app.state.queue.list(limit=500)),
        len(await client.app.state.proposals.list(status=None)),
        len(JobBoard(client.app.state.store.path).open("review")),
        len(await client.app.state.store.list_categories()),
    )


async def part_named(client, name):
    parts = await client.app.state.store.list_parts()
    (found,) = [p for p in parts if p.name == name]
    return await client.app.state.store.get_part(found.id)


# --- the happy path -----------------------------------------------------------------


async def test_a_new_part_is_written_now_with_bag_number_box_and_amount(client):
    out = add(client, base(mpn="XYZ-1", description="Opis", notes="uwaga"))
    assert out.status_code == 201, out.text
    body = out.json()
    assert set(body) >= {"part_id", "label", "merged", "warnings", "card", "batch", "job", "wake"}
    assert body["merged"] is False and body["warnings"] == []
    assert body["label"].startswith("P") and body["batch"]
    assert body["card"]

    part = await part_named(client, "Nowa część")
    assert part.id == body["part_id"]
    assert part.mpn == "XYZ-1" and part.description == "Opis"
    (stock,) = part.stock
    assert (stock.amount, stock.accuracy) == (4, Accuracy.EXACT)
    assert stock.location.id == BOX and stock.label == body["label"]
    assert part.notes == "uwaga"
    # the queue item that carries the bag number is closed, nothing waits for recognition
    item = (await client.app.state.queue.list(limit=500))[0]
    assert item.status == "committed" and item.recognize_requested_at is None


@pytest.mark.parametrize(
    "quantity, accuracy, amount",
    [
        ({"kind": "approx", "n": 40}, Accuracy.APPROX, 40),
        ({"kind": "some"}, Accuracy.PRESENT, 0),
    ],
)
async def test_the_kind_of_quantity_is_kept(client, quantity, accuracy, amount):
    assert add(client, base(quantity=quantity)).status_code == 201
    (stock,) = (await part_named(client, "Nowa część")).stock
    assert (stock.accuracy, stock.amount) == (accuracy, amount)


async def test_photos_go_to_the_new_part(client):
    out = add(client, base(), photos=[1, 2])
    assert out.status_code == 201, out.text
    part = await part_named(client, "Nowa część")
    shots = [m for m in part.media if m.kind == "photo"]
    assert len(shots) == 2 and part.main_photo is not None
    assert "/api/intake/" in shots[0].url


async def test_fields_reach_the_part(client):
    out = add(
        client,
        base(
            manufacturer="Acme",
            package="SOT-23",
            mount="smd",
            datasheet_url="https://acme.example/ds.pdf",
            shop_url="https://botland.com.pl/p/1",
        ),
    )
    assert out.status_code == 201 and out.json()["warnings"] == []
    part = await part_named(client, "Nowa część")
    assert (part.manufacturer, part.package, part.mount) == ("Acme", "SOT-23", "SMD")
    assert any(m.kind == "datasheet" for m in part.media)
    assert any(o.url == "https://botland.com.pl/p/1" for o in part.offers)


async def test_a_bad_link_is_a_warning_the_part_stays(client):
    out = add(client, base(shop_url="ftp://nope"))
    assert out.status_code == 201
    assert any("Link musi" in w for w in out.json()["warnings"])
    assert (await part_named(client, "Nowa część")).stock


# --- category -----------------------------------------------------------------------


async def test_a_chosen_category_is_used(client):
    out = add(client, {**base(), "category": CAT_SENSORS})
    assert out.status_code == 201, out.text
    assert (await part_named(client, "Nowa część")).category.id == CAT_SENSORS


async def test_only_a_section_makes_unsorted_in_that_section_once(client):
    spec = {**base(), "section": SECTION_TOOLS}
    assert add(client, spec).status_code == 201
    assert add(client, {**spec, "name": "Druga rzecz"}).status_code == 201

    store = client.app.state.store
    unsorted = [c for c in await store.list_categories() if c.name == "Do uporządkowania"]
    assert len(unsorted) == 1, "the second add must reuse the category"
    assert unsorted[0].section_id == SECTION_TOOLS
    for name in ("Nowa część", "Druga rzecz"):
        assert (await part_named(client, name)).category.id == unsorted[0].id


async def test_unsorted_is_made_per_section(client):
    add(client, {**base(), "section": SECTION_TOOLS})
    add(client, {**base(name="W częściach"), "section": SECTION_PARTS})
    unsorted = [
        c for c in await client.app.state.store.list_categories() if c.name == "Do uporządkowania"
    ]
    assert sorted(c.section_id for c in unsorted) == [SECTION_PARTS, SECTION_TOOLS]


# --- refusals write nothing ----------------------------------------------------------


@pytest.mark.parametrize(
    "spec",
    [
        {"name": "X", "section": SECTION_PARTS},  # no box
        {"name": "X", "box": BOX},  # no section, no category
        {"name": "  ", "section": SECTION_PARTS, "box": BOX},  # no name
        {"section": SECTION_PARTS, "box": BOX},
    ],
)
async def test_missing_name_section_or_box_is_409_and_writes_nothing(client, spec):
    before = await snapshot(client)
    out = add(client, spec, photos=[1])
    assert out.status_code == 409
    assert out.json()["detail"] == "Brakuje nazwy, działu albo pudełka"
    assert await snapshot(client) == before


async def test_an_unknown_box_or_category_writes_nothing(client):
    before = await snapshot(client)
    assert add(client, base(box=9999)).status_code == 404
    assert add(client, {**base(), "category": 9999}).status_code == 409
    assert add(client, {**base(), "section": 77}).status_code == 409
    assert add(client, base(quantity={"kind": "exact", "n": -1})).status_code == 409
    assert await snapshot(client) == before


async def test_bad_spec_json_is_400(client):
    out = client.post("/api/hub/parts/direct", data={"spec": "{nope"})
    assert out.status_code == 400


# --- the assistant ---------------------------------------------------------------------


async def test_a_review_job_with_a_note_is_queued_and_the_assistant_woken(client):
    out = add(client, base(description="Czujnik", notes="z biurka"))
    body = out.json()
    jobs = JobBoard(client.app.state.store.path).open("review")
    assert len(jobs) == 1
    assert jobs[0]["payload"]["part_ids"] == [body["part_id"]]
    note = jobs[0]["payload"]["note"]
    assert note.startswith(DIRECT_NOTE)
    assert "Name: Nowa część" in note and "Box: A/A1" in note
    assert body["job"]["id"] == jobs[0]["id"]
    assert body["wake"] == "started" and client.woken == ["review"]


async def test_a_failing_wake_is_a_warning_not_a_failure(client):
    async def boom(kind):
        raise RuntimeError("asystent śpi")

    client.app.state.wake = boom
    out = add(client, base())
    assert out.status_code == 201
    assert any("asystent śpi" in w for w in out.json()["warnings"])
    assert out.json()["job"] is not None and out.json()["wake"] == ""
    assert await part_named(client, "Nowa część")


def test_the_note_is_cut_to_the_jobs_limit():
    long = "x" * 5000
    note = direct_review_note(long)
    assert len(note) <= 2000 and note.startswith(DIRECT_NOTE)
    assert direct_review_note("") == DIRECT_NOTE


# --- same name: merged, no job ----------------------------------------------------------


async def test_the_same_name_adds_stock_to_the_part_and_asks_nothing(client):
    out = add(client, base(name="HC-SR501 czujnik ruchu PIR"))
    assert out.status_code == 201, out.text
    body = out.json()
    assert body["merged"] is True and body["part_id"] == 126
    assert body["job"] is None and client.woken == []
    assert JobBoard(client.app.state.store.path).open("review") == []
    part = await part_named(client, "HC-SR501 czujnik ruchu PIR")
    assert len(part.stock) == 2  # the old bag and the new one


# --- a similar part ----------------------------------------------------------------------

SIMILAR = "HC-SR501 czujnik ruchu PIR v2"  # contains the name of a part we have


async def test_a_similar_part_is_409_with_the_proposal_and_nothing_else_written(client):
    parts_before = len(await client.app.state.store.list_parts())
    out = add(client, base(name=SIMILAR, manufacturer="Acme"))
    assert out.status_code == 409
    body = out.json()
    assert body["proposal_id"] and body["detail"] == body["error"]
    assert [s["id"] for s in body["similar"]] == [126]
    assert len(await client.app.state.store.list_parts()) == parts_before
    (proposal,) = await client.app.state.proposals.list(status="pending")
    assert proposal.id == body["proposal_id"]
    assert proposal.payload["enrich_after"] is True
    assert JobBoard(client.app.state.store.path).open("review") == []


async def test_answering_new_part_creates_it_fields_and_job_included(client):
    pending = add(client, base(name=SIMILAR, manufacturer="Acme")).json()
    done = client.post(
        f"/api/proposals/{pending['proposal_id']}/approve", json={"force_new": True}
    )
    assert done.status_code == 200, done.text
    direct = done.json()["direct"]
    assert direct["merged"] is False and direct["batch"] and direct["card"]
    assert direct["job"]["payload"]["part_ids"] == [direct["part_id"]]
    assert direct["wake"] == "started"
    part = await part_named(client, SIMILAR)
    assert part.id == direct["part_id"] and part.manufacturer == "Acme"


async def test_answering_same_part_merges_without_a_job(client):
    pending = add(client, base(name=SIMILAR, manufacturer="Acme")).json()
    done = client.post(
        f"/api/proposals/{pending['proposal_id']}/approve",
        json={"merge_into": "part/126"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["direct"]["merged"] is True
    assert done.json()["direct"]["job"] is None
    assert JobBoard(client.app.state.store.path).open("review") == []
    assert (await part_named(client, "HC-SR501 czujnik ruchu PIR")).manufacturer == ""


async def test_the_decision_can_come_with_the_first_request(client):
    out = add(client, {**base(name=SIMILAR), "decision": {"force_new": True}})
    assert out.status_code == 201, out.text
    assert out.json()["merged"] is False


# --- undo -----------------------------------------------------------------------------------


async def test_the_batch_undoes_the_whole_add(client):
    before = (
        len(await client.app.state.store.list_parts()),
        len(await client.app.state.store.list_categories()),
    )
    body = add(client, {**base(), "section": SECTION_TOOLS}, photos=[1]).json()
    assert len(await client.app.state.store.list_parts()) == before[0] + 1
    assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
    parts = await client.app.state.store.list_parts()
    assert len(parts) == before[0]
    assert body["part_id"] not in [p.id for p in parts]
    # the job for the vanished part stays; the assistant skips a part that is gone
    assert len(JobBoard(client.app.state.store.path).open("review")) == 1


# --- the old route and the old approval are untouched ---------------------------------------


async def test_the_old_route_still_only_queues_an_item(client):
    before = len(await client.app.state.store.list_parts())
    out = client.post(
        "/api/hub/parts",
        data={"spec": json.dumps({"name": "Stara droga", "box": BOX, "quantity": {"kind": "exact", "n": 1}})},
    )
    assert out.status_code == 201, out.text
    assert out.json()["status"] == "pending" and out.json()["kind"] == "manual"
    assert len(await client.app.state.store.list_parts()) == before
    assert await client.app.state.proposals.list(status=None) == []
    assert JobBoard(client.app.state.store.path).open("review") == []


async def test_a_plain_approval_has_no_direct_key_and_no_job(client):
    item = await client.app.state.queue.add_text("a thing", kind="manual")
    (proposal,) = await client.app.state.proposals.create(
        item.id, [({"name": "Zwykła", "amount": 2, "category": "Czujniki"}, {})]
    )
    done = client.post(f"/api/proposals/{proposal.id}/approve")
    assert done.status_code == 200
    assert "direct" not in done.json()
    assert JobBoard(client.app.state.store.path).open("review") == []
