"""ADR-048 (P8.13): a project box — a temporary container tied to a project.

Marking, the target place kept beside the real one, the project box left out
of every rule that picks places for other things, the project's view of its
box, and "unpack the box". Contract: docs/pudelko-projektu-hub2.md.
"""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.locations import (
    box_for_category,
    box_has_room,
    box_sections,
    continuation_name,
    find_box,
    known_place,
    place_walk,
    related_boxes,
)
from bom_agent.projects import ProjectBoard
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.store.types import (
    CategoryRef,
    Location,
    LocationRef,
    Part,
    Section,
    Stock,
)
from bom_agent.web import create_app
from tests.fake_partdb import sample

PROJECT_BOX = "K05 KARTON PROJEKTU IC-TESTER"


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    target.migrate()
    return target


@contextmanager
def app_client(tmp_path, store, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


async def seed(store):
    """K05 (the project box, empty), M09 STABILIZATORY with two compartments,
    M04 STABILIZATORY TO-220 full, a project IC-Tester."""
    ic = await store.create_category("Układy scalone")
    ids = {}

    async def make(name, cells=0, full=False):
        loc = await store.create_location(name, None)
        ids[name] = loc.id
        for n in range(1, cells + 1):
            ids[f"{name}/{n:02d}"] = (await store.create_location(f"{n:02d}", loc.id)).id
        if full:
            await store.set_location_full(loc.id, True)
        return loc.id

    await make(PROJECT_BOX)
    await make("M09 STABILIZATORY", 2)
    await make("M04 STABILIZATORY TO-220", full=True)
    project = ProjectBoard(store.path).create("IC-Tester", state="building")
    return ids, ic, project


async def put(store, name, at, category, amount=1):
    part = await store.create_part(name, category.id)
    await store.add_stock(part.id, amount=amount, accuracy=Accuracy.EXACT, location_id=at)
    return part.id


# --- B.1 marking -------------------------------------------------------------------------------


async def test_mark_link_unlink_and_unmark_a_box(tmp_path, store, monkeypatch):
    ids, _ic, project = await seed(store)
    k05 = ids[PROJECT_BOX]
    with app_client(tmp_path, store, monkeypatch) as client:
        out = client.post("/api/hub/project-boxes", json={"box": k05, "project": project["id"]})
        assert out.status_code == 200, out.text
        assert out.json()["box"] == {"id": k05, "code": "K05", "name": PROJECT_BOX,
                                     "project": {"id": project["id"], "name": "IC-Tester"}}
        assert out.json()["previous"] == {"marked": False, "project": None}

        boxes = {b["id"]: b for b in client.get("/api/warsztat/snapshot").json()["boxes"]}
        assert boxes[k05]["project_box"] is True and boxes[k05]["project_box_id"] == k05
        assert boxes[k05]["project"] == {"id": project["id"], "name": "IC-Tester"}
        m09 = boxes[ids["M09 STABILIZATORY"]]
        assert m09["project_box"] is False and m09["project"] is None and m09["project_box_id"] is None

        got = client.get(f"/api/hub/projects/{project['id']}").json()
        assert got["boxes"] == [{"id": k05, "code": "K05", "name": PROJECT_BOX}]
        listed = next(p for p in client.get("/api/hub/projects").json()["projects"] if p["id"] == project["id"])
        assert listed["boxes"] == got["boxes"]

        # marked, project unlinked (null) — still a project box
        out = client.post("/api/hub/project-boxes", json={"box": k05, "project": None}).json()
        assert out["box"]["project"] is None and out["previous"] == {"marked": True, "project": project["id"]}
        assert client.get(f"/api/hub/projects/{project['id']}").json()["boxes"] == []

        out = client.delete(f"/api/hub/project-boxes/{k05}").json()
        assert out == {"unmarked": k05, "previous": {"marked": True, "project": None}}
        boxes = {b["id"]: b for b in client.get("/api/warsztat/snapshot").json()["boxes"]}
        assert boxes[k05]["project_box"] is False


async def test_marking_refuses_compartments_unknown_boxes_and_projects(tmp_path, store, monkeypatch):
    ids, _ic, project = await seed(store)
    with app_client(tmp_path, store, monkeypatch) as client:
        cell = client.post("/api/hub/project-boxes", json={"box": ids["M09 STABILIZATORY/01"], "project": None})
        assert cell.status_code == 409 and "przegródka" in cell.json()["detail"]
        assert client.post("/api/hub/project-boxes", json={"box": 99999}).status_code == 404
        gone = client.post("/api/hub/project-boxes", json={"box": ids[PROJECT_BOX], "project": 99999})
        assert gone.status_code == 409 and "projektu" in gone.json()["detail"]
        assert client.post("/api/hub/project-boxes", json={"project": 1}).status_code == 400


async def test_the_mark_covers_compartments_and_survives_deleting_the_project(tmp_path, store, monkeypatch):
    ids, _ic, project = await seed(store)
    m09 = ids["M09 STABILIZATORY"]
    await store.set_project_box(m09, project["id"])
    by_id = {loc.id: loc for loc in await store.list_locations()}
    cell = by_id[ids["M09 STABILIZATORY/01"]]
    assert cell.project_box and cell.project_box_id == m09 and cell.project_name == "IC-Tester"
    assert not by_id[ids[PROJECT_BOX]].project_box

    ProjectBoard(store.path).delete(project["id"])
    by_id = {loc.id: loc for loc in await store.list_locations()}
    assert by_id[m09].project_box and by_id[m09].project_id is None
    (row,) = await store.list_project_boxes()
    assert (row["location_id"], row["project_id"], row["project_name"]) == (m09, None, "")


async def test_partdb_store_has_no_project_boxes():
    from bom_agent.store import StoreRefused

    partdb = PartDbStore(sample())
    assert await partdb.list_project_boxes() == []
    with pytest.raises(StoreRefused):
        await partdb.set_project_box(1, None)
    assert all(not loc.project_box for loc in await partdb.list_locations())


# --- B.5 exclusion: a project box is never a model for other things ----------------------------


IC = CategoryRef(5, "Układy scalone")
K05 = Location(1, PROJECT_BOX, (PROJECT_BOX,), full=True, project_box_id=1, project_id=3, project_name="IC-Tester")
K05_01 = Location(11, "01", (PROJECT_BOX, "01"), parent_id=1, project_box_id=1, project_id=3, project_name="IC-Tester")
M04 = Location(4, "M04 STABILIZATORY TO-220", ("M04 STABILIZATORY TO-220",), full=True)
M09 = Location(9, "M09 TESTERY STABILIZATORY", ("M09 TESTERY STABILIZATORY",))
K06 = Location(6, "K06 KARTON PROJEKTU IC-TESTER 2", ("K06 KARTON PROJEKTU IC-TESTER 2",),
               project_box_id=6)
LOCS = [K05, K05_01, M04, M09, K06]


def lying(pid, name, *loc_ids, section=None):
    return Part(pid, name, category=IC, section=section,
                stock=tuple(Stock(None, 1, location=LocationRef(i)) for i in loc_ids))


def test_pure_rules_leave_the_project_box_out():
    # six regulators lie in the project box, nothing anywhere else
    parts = [lying(100 + i, f"LM78{i:02d}", 1) for i in range(6)] + [lying(200, "TL431", 11)]
    assert known_place(LOCS, parts, "LM7800") is None  # not "the place of the same part"
    assert known_place(LOCS, parts, "TL431") is None
    assert box_for_category(LOCS, parts, "Układy scalone") is None  # never "the box of the category"
    assert box_has_room(K05, LOCS, parts) is True  # never full, though marked full
    assert find_box(LOCS, "IC-TESTER") is None  # never matched by words …
    assert find_box(LOCS, "K05") is K05  # … an exact name still means it (the person's choice)
    assert [r["box"].id for r in related_boxes(LOCS, parts, "M30 TESTERY")] == [9]
    assert continuation_name(LOCS, "K05 KARTON PROJEKTU IC-TESTER")["name"].endswith("IC-TESTER 2")
    walk = place_walk(LOCS, parts, hint="K05", name="LM7800")
    assert walk["reason"] == "project" and "pudełko projektu" in walk["why"]
    assert all(a.get("box_id") not in (1, 6) for a in walk["alternatives"])
    assert not any(a["kind"] == "new" for a in walk["alternatives"])


def test_a_project_box_takes_every_section_and_does_not_vote():
    tools, parts_sec = Section(2, "Narzędzia"), Section(1, "Części")
    parts = [lying(1, "Miernik", 1, section=tools), lying(2, "Miernik 2", 1, section=tools),
             lying(3, "NE555", 1, section=parts_sec)]
    of_box = box_sections(LOCS, parts)
    assert of_box[1] is None and of_box[11] is None


async def test_server_place_rules_skip_the_project_box(tmp_path, store, monkeypatch):
    """A new delivery of a part that lies only in K05: no known place in K05, and the
    walk never offers K05; the same part in an ordinary box is still known."""
    from bom_agent.intake.proposals import ProposalStore

    ids, ic, project = await seed(store)
    k05 = ids[PROJECT_BOX]
    await store.set_project_box(k05, project["id"])
    await put(store, "LM2596", k05, ic)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    item = await queue.add_photo(b"\xff\xd8\xff\xe0" + b"jpeg" * 10)
    (prop,) = await ProposalStore(db).create(item.id, [({"name": "LM2596", "amount": 1, "category": ic.name}, {})])
    with app_client(tmp_path, store, monkeypatch) as client:
        card = next(p for p in client.get("/api/proposals").json()["proposals"] if p["id"] == prop.id)
        assert "slot_hint" not in card  # K05 is not "where it lies"
        walk = client.post(f"/api/proposals/{prop.id}/place-alternatives", json={}).json()
        assert k05 not in {a.get("box_id") for a in walk["alternatives"]}
        # the assistant naming the project box: no slot in it, the reason says why
        await queue.set_box_hint(item.id, PROJECT_BOX)
        card = next(p for p in client.get("/api/proposals").json()["proposals"] if p["id"] == prop.id)
        assert "slot_hint" not in card and card["place_alternatives"]["reason"] == "project"
        # the same part in an ordinary box: known as before
        other = await put(store, "LM2596", ids["M09 STABILIZATORY/01"], ic)
        card = next(p for p in client.get("/api/proposals").json()["proposals"] if p["id"] == prop.id)
        assert card["slot_hint"]["id"] == ids["M09 STABILIZATORY/01"] and card["slot_hint"]["known"]
        assert other


async def test_recovery_destinations_skip_the_project_box(store):
    from bom_agent import recovery as rec

    ids, ic, project = await seed(store)
    k05 = ids[PROJECT_BOX]
    await store.set_project_box(k05, project["id"])
    for i in range(3):
        await put(store, f"AMS1117 v{i}", k05, ic)
    slot = await rec.ensure_slot(store, "P1-01")
    piece = await store.create_part("AMS1117 v0", ic.id)
    await store.add_stock(piece.id, amount=1, accuracy=Accuracy.EXACT, location_id=slot.id)
    lot_id = next(e.id for e in (await store.get_part(piece.id)).stock if e.location and e.location.id == slot.id)
    dest = await rec.destinations(store, lot_id)
    assert k05 not in {o.get("box_id") for o in dest["options"]}
    walk = await rec.place_alternatives(store, lot_id)
    assert k05 not in {a.get("box_id") for a in walk["alternatives"]}


async def test_assistant_box_list_names_project_boxes_apart(tmp_path, store, monkeypatch):
    from bom_agent import mcp_server
    from bom_agent.config import Settings
    from bom_agent.intake.proposals import ProposalStore

    ids, _ic, project = await seed(store)
    await store.set_project_box(ids[PROJECT_BOX], project["id"])
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    item = await queue.add_photo(b"\xff\xd8\xff\xe0" + b"jpeg" * 10)
    await queue.request_recognition(item.id)
    monkeypatch.setattr(mcp_server, "get_queue", lambda: queue)
    monkeypatch.setattr(mcp_server, "get_proposals", lambda: ProposalStore(db))
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_settings", lambda: Settings())
    result = await mcp_server.mcp.call_tool("intake_pending", {"limit": 5})
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    head, _, tail = text.partition("Pudełka projektów")
    assert "M09 STABILIZATORY" in head and PROJECT_BOX not in head
    assert PROJECT_BOX in tail and "NIE miejsce docelowe" in tail


async def test_an_ordinary_full_box_behaves_as_before(store):
    from bom_agent.sorting import BoxFull, _target, write_plan

    ids, ic, project = await seed(store)
    await store.set_project_box(ids[PROJECT_BOX], project["id"])
    await store.set_location_full(ids[PROJECT_BOX], True)
    locations = await store.list_locations()
    with pytest.raises(BoxFull):
        _target(locations, "M04 STABILIZATORY TO-220")
    box, new = _target(locations, PROJECT_BOX)  # marked full, but a project box is never full
    assert box.id == ids[PROJECT_BOX] and new == ""
    loose = await store.create_part("LM317", ic.id)
    await store.add_stock(loose.id, amount=2, accuracy=Accuracy.APPROX)
    report = await write_plan(store, [{"part": loose.id, "box": PROJECT_BOX, "reason": "x"}])
    assert not report.planned and "pudełko projektu" in report.skipped[0]
    assert await store.list_placements() == []


# --- B.2 the target place is kept ---------------------------------------------------------------

JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10


async def waiting_thing(tmp_path, name, place, hint, category):
    """A photo in the queue with one proposal: the person chose `place`, the
    assistant said `hint`."""
    from bom_agent.intake.proposals import ProposalStore

    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    item = await queue.add_photo(JPEG)
    if hint:
        await queue.set_box_hint(item.id, hint)
    (proposal,) = await ProposalStore(db).create(
        item.id, [({"name": name, "amount": 3, "category": category, "location": place}, {})])
    return item.id, proposal.id


def box_items(client, box_id):
    boxes = {b["id"]: b for b in client.get("/api/hub/project-boxes").json()["boxes"]}
    return {i["name"]: i for i in boxes[box_id]["items"]}


async def test_approval_into_the_project_box_keeps_the_assistant_hint_as_target(tmp_path, store, monkeypatch):
    ids, ic, project = await seed(store)
    k05 = ids[PROJECT_BOX]
    await store.set_project_box(k05, project["id"])
    _i1, p1 = await waiting_thing(tmp_path, "LM2596 moduł", "K05", "M09 STABILIZATORY", ic.name)
    _i2, p2 = await waiting_thing(tmp_path, "NE555", "K05", PROJECT_BOX, ic.name)  # hint = the project box
    _i3, p3 = await waiting_thing(tmp_path, "LM7805", "K05", "M04 STABILIZATORY TO-220", ic.name)  # full
    with app_client(tmp_path, store, monkeypatch) as client:
        for pid in (p1, p2, p3):
            out = client.post(f"/api/proposals/{pid}/approve")
            assert out.status_code == 200, out.text
        items = box_items(client, k05)
        assert set(items) == {"LM2596 moduł", "NE555", "LM7805"}
        lm = items["LM2596 moduł"]
        assert lm["now"] == {"box": k05, "code": "K05", "slot": None,
                             "project": {"id": project["id"], "name": "IC-Tester"}}
        assert lm["amount"] == 3 and lm["approx"] is False
        target = lm["target"]
        assert (target["box"], target["code"], target["source"], target["reason"]) == (
            ids["M09 STABILIZATORY"], "M09", "plan", "")
        assert target["slot"]["id"] == ids["M09 STABILIZATORY/01"]  # the first empty compartment
        for name in ("NE555", "LM7805"):
            t = items[name]["target"]
            assert t["box"] is None and t["source"] is None and t["reason"] == "none", name
            assert t["why"] == "docelowo: do ustalenia"
        plans = {r["part_id"] for r in await store.list_placements()}
        assert plans == {lm["part_id"]}
        # the card says the same
        card = client.get(f"/api/warsztat/parts/{lm['part_id']}").json()
        assert card["project_place"] == {"now": lm["now"], "target": target}


async def test_known_place_of_the_same_part_is_the_target(tmp_path, store, monkeypatch):
    ids, ic, project = await seed(store)
    k05 = ids[PROJECT_BOX]
    await store.set_project_box(k05, project["id"])
    pid = await put(store, "TL431", ids["M09 STABILIZATORY/02"], ic)
    await store.add_stock(pid, amount=5, accuracy=Accuracy.EXACT, location_id=k05)  # a new delivery
    other = await put(store, "TL431", k05, ic)  # the same name, another card
    with app_client(tmp_path, store, monkeypatch) as client:
        items = {i["part_id"]: i for i in client.get("/api/hub/project-boxes").json()["boxes"][0]["items"]}
        mine = items[pid]["target"]
        assert (mine["box"], mine["slot"]["id"], mine["source"]) == (ids["M09 STABILIZATORY"],
                                                                     ids["M09 STABILIZATORY/02"], "known")
        assert mine["why"] == "tu już leży ta część"
        theirs = items[other]["target"]
        assert theirs["source"] == "known" and theirs["slot"]["id"] == ids["M09 STABILIZATORY/02"]
        assert theirs["why"] == "tu leży TL431"
        # a plan for a part that already lies in an ordinary box is not written
        from bom_agent.sorting import remember_box_hint

        assert await remember_box_hint(store, [pid], "M09 STABILIZATORY", "x") == 0


async def test_put_into_the_project_box_keeps_the_plan_and_unpack_and_undo(tmp_path, store, monkeypatch):
    ids, ic, project = await seed(store)
    k05, m09 = ids[PROJECT_BOX], ids["M09 STABILIZATORY"]
    await store.set_project_box(k05, project["id"])
    loose = await store.create_part("XL4015", ic.id)
    await store.add_stock(loose.id, amount=2, accuracy=Accuracy.EXACT)
    await store.set_placements([(loose.id, m09, "stabilizatory impulsowe")], actor="agent")
    ordinary = await store.create_part("AMS1117", ic.id)
    await store.add_stock(ordinary.id, amount=2, accuracy=Accuracy.EXACT)
    await store.set_placements([(ordinary.id, m09, "x")], actor="agent")
    with app_client(tmp_path, store, monkeypatch) as client:
        # loose → project box: the plan stays (it is the target now)
        card = client.post(f"/api/warsztat/parts/{loose.id}/box", json={"box": k05}).json()
        assert card["project_place"]["target"]["box"] == m09
        assert card["project_place"]["target"]["why"] == "stabilizatory impulsowe"
        # loose → ordinary box: the plan goes, exactly as before
        client.post(f"/api/warsztat/parts/{ordinary.id}/box", json={"box": ids["M09 STABILIZATORY/02"]})
        assert {r["part_id"] for r in await store.list_placements()} == {loose.id}

        # unpack: move out of the project box to the target compartment
        target = box_items(client, k05)["XL4015"]["target"]
        moved = client.post(f"/api/warsztat/parts/{loose.id}/box",
                            json={"box": target["slot"]["id"], "from": k05})
        assert moved.status_code == 200, moved.text
        assert moved.json()["project_place"] is None
        assert box_items(client, k05) == {}
        # Undo puts it back into the project box with its target known again
        undo = client.post(f"/api/history/{moved.json()['batch']}/undo")
        assert undo.status_code == 200, undo.text
        back = box_items(client, k05)["XL4015"]
        assert back["target"]["box"] == m09 and back["target"]["source"] == "plan"


async def test_project_box_listing_is_cheap_and_follows_changes(tmp_path, store, monkeypatch):
    ids, ic, project = await seed(store)
    k05 = ids[PROJECT_BOX]
    with app_client(tmp_path, store, monkeypatch) as client:
        assert client.get("/api/hub/project-boxes").json() == {"boxes": []}
        client.post("/api/hub/project-boxes", json={"box": k05, "project": project["id"]})
        first = client.get("/api/hub/project-boxes").json()
        assert first == {"boxes": [{"id": k05, "code": "K05", "name": PROJECT_BOX,
                                    "project": {"id": project["id"], "name": "IC-Tester"}, "items": []}]}
        await put(store, "LM317", k05, ic)
        assert [i["name"] for i in client.get("/api/hub/project-boxes").json()["boxes"][0]["items"]] == ["LM317"]


# --- B.3 the project's view of its box -------------------------------------------------------------


async def test_project_box_summary_counts_partly_skip_and_only_its_own_boxes(tmp_path, store, monkeypatch):
    ids, ic, project = await seed(store)
    k05, m09 = ids[PROJECT_BOX], ids["M09 STABILIZATORY"]
    board = ProjectBoard(store.path)
    other = board.create("Inny projekt")
    await store.set_project_box(k05, project["id"])
    await store.set_project_box(m09, other["id"])  # another project's box
    board.add_items(project["id"], [{"wanted": "BC547", "qty": 10}, {"wanted": "1N4148", "qty": 4},
                                    {"wanted": "Kabel", "qty": 1, "status": "skip"}])
    await put(store, "BC547", k05, ic, amount=4)
    await put(store, "1N4148", ids["M09 STABILIZATORY/01"], ic, amount=20)  # in the other project's box
    with app_client(tmp_path, store, monkeypatch) as client:
        out = client.get(f"/api/hub/projects/{project['id']}/box").json()
        states = {line["wanted"]: (line["state"], line["in_box"]) for line in out["lines"]}
        assert states == {"BC547": ("partly", 4), "1N4148": ("elsewhere", 0), "Kabel": ("skip", 0)}
        assert out["summary"] == {"lines": 2, "in_box": 0, "partly": 1, "elsewhere": 1, "missing": 0}
        assert out["other"] == []
        assert client.get("/api/hub/projects/99999/box").status_code == 404
