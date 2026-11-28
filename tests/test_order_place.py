"""P8.12a (ADR-048): one place for a whole order, with undo — and the whole
chain into a project box: order → one place → approve → each part in the
project box with its target → unpack one → the project sees its box."""

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.projects import ProjectBoard
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample
from tests.test_order_import import text_pdf

K05 = "K05 KARTON PROJEKTU IC-TESTER"


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
                       "MEDIA_DIR": str(tmp_path / "media")}),
        queue=queue,
    )
    with TestClient(app) as client:
        yield client, store, ProposalStore(db)


async def boxes(store):
    ic = await store.create_category("Układy scalone")
    ids = {}
    for name, cells in ((K05, 0), ("M09 STABILIZATORY", 2), ("M12 WZMACNIACZE", 0), ("M20 TIMERY", 0)):
        loc = await store.create_location(name, None)
        ids[name] = loc.id
        for n in range(1, cells + 1):
            ids[f"{name}/{n:02d}"] = (await store.create_location(f"{n:02d}", loc.id)).id
    return ids, ic


def order(client, ref="WM1"):
    """An order document in the queue (its lines are added by the caller)."""
    made = client.post("/api/intake/order", files={"document": (f"{ref}.pdf", text_pdf([ref]), "application/pdf")})
    assert made.status_code == 201, made.text
    return made.json()["id"]


async def make_order(client, proposals, lines, ref="WM1"):
    item_id = order(client, ref)
    created = await proposals.create(item_id, [(line, {}) for line in lines])
    return item_id, [p.id for p in created]


def payloads(client, item_id):
    return {p["id"]: p["payload"] for p in client.get("/api/proposals", params={"item_id": item_id,
                                                                                 "status": "all"}).json()["proposals"]}


async def test_one_place_for_the_order_and_undo_restores_each_line(hub):
    client, store, proposals = hub
    ids, ic = await boxes(store)
    lines = [{"name": f"Część {n}", "amount": 1, "category": ic.name, "box_hint": hint}
             for n, hint in enumerate(("M09 STABILIZATORY", "M12 WZMACNIACZE", "M20 TIMERY", ""))]
    item_id, (a, b, c, d) = await make_order(client, proposals, lines)
    # the person chose a place for one line, rejected another
    assert client.patch(f"/api/proposals/{b}", json={"location": "M12"}).status_code == 200
    assert client.post(f"/api/proposals/{d}/reject").status_code == 200

    out = client.post(f"/api/intake/{item_id}/order-place", json={"location": K05})
    assert out.status_code == 200, out.text
    out = out.json()
    assert out["location"] == "K05" and out["changed"] == 3
    assert out["previous"] == [{"proposal_id": a, "location": None}, {"proposal_id": b, "location": "M12"},
                               {"proposal_id": c, "location": None}]
    now = payloads(client, item_id)
    assert [now[x].get("location") for x in (a, b, c)] == ["K05", "K05", "K05"]
    assert "location" not in now[d]  # the rejected line is untouched
    assert [now[x]["box_hint"] for x in (a, b, c)] == ["M09 STABILIZATORY", "M12 WZMACNIACZE", "M20 TIMERY"]

    undo = client.post(f"/api/intake/{item_id}/order-place", json={"restore": out["previous"]}).json()
    assert undo["changed"] == 3 and undo["location"] is None
    now = payloads(client, item_id)
    assert "location" not in now[a] and now[b]["location"] == "M12" and "location" not in now[c]


async def test_order_place_refuses_what_it_should(hub):
    client, store, proposals = hub
    await boxes(store)
    item_id, _ = await make_order(client, proposals, [{"name": "X", "amount": 1}])
    assert client.post(f"/api/intake/{item_id}/order-place", json={"location": "Nie ma"}).status_code == 404
    assert client.post(f"/api/intake/{item_id}/order-place", json={}).status_code == 400
    assert client.post(f"/api/intake/{item_id}/order-place", json={"restore": "x"}).status_code == 422
    assert client.post("/api/intake/99999/order-place", json={"location": "K05"}).status_code == 404
    photo = client.post("/api/intake/photo", files={"photo": ("a.jpg", b"\xff\xd8\xff\xe0" + b"j" * 50,
                                                              "image/jpeg")})
    if photo.status_code == 201:
        refused = client.post(f"/api/intake/{photo.json()['id']}/order-place", json={"location": "K05"})
        assert refused.status_code == 409


async def test_the_whole_chain_into_a_project_box(hub):
    client, store, proposals = hub
    ids, ic = await boxes(store)
    k05, m09 = ids[K05], ids["M09 STABILIZATORY"]
    project = ProjectBoard(store.path).create("IC-Tester", state="building")
    ProjectBoard(store.path).add_items(project["id"], [
        {"wanted": "LM2596S", "qty": 2}, {"wanted": "NE555P", "qty": 1}, {"wanted": "ATmega328P", "qty": 1}])
    assert client.post("/api/hub/project-boxes", json={"box": k05, "project": project["id"]}).status_code == 200
    # NE555P already lies in an ordinary box: its known place is the target, no plan row
    timer = await store.create_part("NE555P", ic.id)
    await store.add_stock(timer.id, amount=4, accuracy=Accuracy.EXACT, location_id=ids["M20 TIMERY"])

    lines = [
        {"name": "LM2596S", "amount": 2, "category": ic.name, "box_hint": "M09 STABILIZATORY"},
        {"name": "NE555P", "amount": 1, "category": ic.name, "box_hint": "M20 TIMERY",
         "merge_into": timer.ref},
        {"name": "LM358P", "amount": 3, "category": ic.name, "box_hint": "M12 WZMACNIACZE"},
    ]
    item_id, pids = await make_order(client, proposals, lines)
    assert client.post(f"/api/intake/{item_id}/delivery", json={"delivery": "arrived"}).status_code == 200
    assert client.post(f"/api/intake/{item_id}/order-place", json={"location": "K05"}).json()["changed"] == 3
    for pid in pids:
        out = client.post(f"/api/proposals/{pid}/approve")
        assert out.status_code == 200, out.text

    parts = {p.name: p for p in await store.list_parts()}
    for name in ("LM2596S", "LM358P"):
        assert [s.location.id for s in parts[name].stock] == [k05], name
    assert k05 in {s.location.id for s in parts["NE555P"].stock}

    (box,) = client.get("/api/hub/project-boxes").json()["boxes"]
    items = {i["name"]: i for i in box["items"]}
    assert set(items) == {"LM2596S", "NE555P", "LM358P"}
    assert items["LM2596S"]["target"]["box"] == m09 and items["LM2596S"]["target"]["source"] == "plan"
    assert items["LM358P"]["target"]["code"] == "M12" and items["LM358P"]["target"]["source"] == "plan"
    assert items["NE555P"]["target"]["box"] == ids["M20 TIMERY"] and items["NE555P"]["target"]["source"] == "known"
    plans = {r["part_id"]: r["location_id"] for r in await store.list_placements()}
    assert plans == {parts["LM2596S"].id: m09, parts["LM358P"].id: ids["M12 WZMACNIACZE"]}

    # the project sees what lies in its box and what is missing
    summary = client.get(f"/api/hub/projects/{project['id']}/box").json()
    assert summary["boxes"] == [{"id": k05, "code": "K05", "name": K05}]
    lines_by = {line["wanted"]: line for line in summary["lines"]}
    assert lines_by["LM2596S"]["state"] == "in_box" and lines_by["LM2596S"]["in_box"] == 2
    assert lines_by["NE555P"]["state"] == "in_box"
    assert lines_by["ATmega328P"]["state"] == "missing"
    assert [o["name"] for o in summary["other"]] == ["LM358P"]
    assert summary["summary"] == {"lines": 3, "in_box": 2, "partly": 0, "elsewhere": 0, "missing": 1}

    # unpack one: LM2596S goes to its target; it leaves the project box listing
    target = items["LM2596S"]["target"]
    moved = client.post(f"/api/warsztat/parts/{parts['LM2596S'].id}/box",
                        json={"box": target["slot"]["id"], "from": k05})
    assert moved.status_code == 200, moved.text
    left = {i["name"] for i in client.get("/api/hub/project-boxes").json()["boxes"][0]["items"]}
    assert left == {"NE555P", "LM358P"}
    after = client.get(f"/api/hub/projects/{project['id']}/box").json()
    assert {line["wanted"]: line["state"] for line in after["lines"]}["LM2596S"] == "elsewhere"
    # the place for a part: the unpack walk when the target is not known
    walk = client.post(f"/api/hub/parts/{parts['LM358P'].id}/place-alternatives", json={}).json()
    assert walk["part_id"] == parts["LM358P"].id and walk["hint"] == "M12 WZMACNIACZE"
    assert walk["next"]["box_id"] == ids["M12 WZMACNIACZE"]
    assert k05 not in {a.get("box_id") for a in walk["alternatives"]}
