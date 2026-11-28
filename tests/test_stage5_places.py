"""Stage 5, P5.6 and P5.7 (ADR-047): another place for one waiting thing, and
honest alternatives when the proposed box is full.

Measured on live 2026-11-26: a switching regulator LT1370CT7 was proposed for
"M04 STABILIZATORY TO-220" (full); "Dobierz miejsca" replaced the hint with
"M10 PAMIĘCI" — the box with most parts of the broad category "Układy
scalone". Now: a new box continuing the family, a related existing box by
NAME words, never the category-count box; the hint is never overwritten.
"""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from bom_agent import recovery as rec
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.locations import (
    card_alternatives,
    continuation_name,
    name_words,
    next_box_code,
    place_walk,
    related_boxes,
)
from bom_agent.store.base import Accuracy
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.store.types import CategoryRef, Location, LocationRef, Part, Stock
from bom_agent.web import create_app
from tests.fake_partdb import sample

# --- pure rules -------------------------------------------------------------------------

IC = CategoryRef(5, "Układy scalone")


def box(loc_id, name, full=False):
    return Location(loc_id, name, (name,), full=full)


def cell(loc_id, parent, name):
    return Location(loc_id, name, (parent.name, name), parent_id=parent.id)


M01 = box(1, "M01 TRANZYSTORY NPN")
M04 = box(4, "M04 STABILIZATORY TO-220")
M05 = box(5, "M05 STABILIZATORY SMD / PWM")
M10 = box(10, "M10 PAMIĘCI")
M29 = box(29, "M29 MODUŁY RÓŻNE")
M04_01, M04_02 = cell(41, M04, "01"), cell(42, M04, "02")
M05_01, M05_02, M05_03 = cell(51, M05, "01"), cell(52, M05, "02"), cell(53, M05, "03")
M10_01, M10_02 = cell(101, M10, "01"), cell(102, M10, "02")
LOCS = [M01, M04, M05, M10, M29, M04_01, M04_02, M05_01, M05_02, M05_03, M10_01, M10_02]


def part(pid, name, *loc_ids, category=IC):
    return Part(pid, name, category=category, stock=tuple(Stock(None, 1, location=LocationRef(i)) for i in loc_ids))


# M04 full (both compartments taken); M10 holds most "Układy scalone" and has room.
PARTS = [
    part(1, "LM7805", 41), part(2, "LM317T", 42), part(3, "MC34063", 51),
    *(part(10 + i, f"24C0{i}", 10) for i in range(5)),
]


def test_name_words_drop_code_stop_and_catch_all_words():
    assert name_words("M04 STABILIZATORY TO-220") == ({"stabilizatory"}, {"to220"}, set())
    assert name_words("M05 STABILIZATORY SMD / PWM") == ({"stabilizatory", "pwm"}, set(), {"smd"})
    assert name_words("M29 MODUŁY RÓŻNE") == (set(), set(), set())
    assert name_words("M30 TRANZYSTORY NPN 2")[0] == {"tranzystory", "npn"}


def test_continuation_takes_the_next_free_code_of_the_letter():
    assert next_box_code(LOCS, "M") == "M30"
    assert continuation_name(LOCS, M01.name) == {"code": "M30", "name": "M30 TRANZYSTORY NPN 2"}
    assert continuation_name(LOCS, M04.name) == {"code": "M30", "name": "M30 STABILIZATORY TO-220 2"}
    # "...NPN 2" exists: the family goes on with 3, whichever box is the reference
    locs = [*LOCS, box(30, "M30 TRANZYSTORY NPN 2")]
    assert continuation_name(locs, M01.name)["name"] == "M31 TRANZYSTORY NPN 3"
    assert continuation_name(locs, "M30 TRANZYSTORY NPN 2")["name"] == "M31 TRANZYSTORY NPN 3"
    # a number that is part of a name (no box without it) is not a continuation number
    assert continuation_name([box(7, "D07 DIODY LED 5")], "D07 DIODY LED 5")["name"] == "D08 DIODY LED 5 2"
    # no code: no code proposed, the wizard offers the letters
    assert continuation_name(LOCS, "Interfejsy i izolatory") == {"code": "", "name": "Interfejsy i izolatory 2"}


def test_related_boxes_by_name_words_never_by_category_count():
    found = related_boxes(LOCS, PARTS, M04.name)
    assert [r["box"].id for r in found] == [M05.id]  # M10 (most "Układy scalone") is no relative
    assert found[0]["shared"] == ["stabilizatory"]
    # nothing shares a family word: no row at all
    assert related_boxes(LOCS, PARTS, "M40 PRZEKAŹNIKI") == []
    # catch-all words never relate
    assert related_boxes(LOCS, PARTS, "M41 MODUŁY ZASILANIA") == []


def test_related_boxes_continuation_first_then_package_only_boxes():
    locs = [*LOCS, box(30, "M30 STABILIZATORY TO-220 2"), box(20, "M20 TO-220"), box(21, "M21 TRANZYSTORY TO-220")]
    found = [r["box"].id for r in related_boxes(locs, PARTS, M04.name)]
    # the family's own continuation, then shared word, then a box named by the package alone;
    # a transistor box sharing only the package is not a relative
    assert found == [30, M05.id, 20]


def test_full_box_walk_card_shows_new_continuation_and_related_box():
    walk = place_walk(LOCS, PARTS, hint=M04.name, name="LT1370CT7", package="TO-220-7")
    assert walk["reason"] == "full" and walk["why"] == "M04 pełne"
    card = card_alternatives(walk)
    new, existing = card["alternatives"]
    assert new["kind"] == "new" and new["source"] == "continuation"
    assert new["name"] == "M30 STABILIZATORY TO-220 2" and new["code"] == "M30"
    assert existing["kind"] == "existing" and existing["source"] == "related"
    assert existing["box_id"] == M05.id and existing["id"] == M05_02.id and existing["free"]
    assert all(row.get("box_id") != M10.id for row in walk["alternatives"])


def test_nothing_related_gives_only_the_new_box():
    locs = [box(1, "M01 PRZEKAŹNIKI", full=True), M10, M10_01]
    card = card_alternatives(place_walk(locs, PARTS, hint="M01 PRZEKAŹNIKI", name="RM50"))
    assert [r["kind"] for r in card["alternatives"]] == ["new"]
    assert card["alternatives"][0]["name"] == "M11 PRZEKAŹNIKI 2"


def test_assistant_named_a_missing_box_new_box_keeps_its_name():
    walk = place_walk(LOCS, PARTS, hint="Stabilizatory LDO", name="AMS1117")
    assert walk["reason"] == "missing" and walk["box_id"] is None
    rows = card_alternatives(walk)["alternatives"]
    assert rows[0] == {"kind": "new", "source": "assistant", "code": "", "name": "Stabilizatory LDO", "of": "",
                       "why": "nowe pudełko — nazwa od asystenta"}
    assert {r.get("box_id") for r in rows[1:]} == {M05.id}  # the first related box with room (M04 is full)


def test_usable_box_has_no_card_alternatives():
    walk = place_walk(LOCS, PARTS, hint=M05.name, name="TL494")
    assert walk["reason"] == "" and card_alternatives(walk) is None
    assert walk["alternatives"][0]["id"] == M05_02.id and walk["alternatives"][0]["source"] == "assistant"


def test_exclude_walks_forward_through_compartments_then_boxes():
    """"Inne miejsce": the next free compartment of the same box, then the new
    box, then related boxes — never anything excluded, never back."""
    locs = [*LOCS, box(6, "M06 STABILIZATORY LDO"), cell(61, box(6, "M06 STABILIZATORY LDO"), "01")]
    seen, exclude = [], []
    walk = place_walk(locs, PARTS, hint=M05.name, name="TL494")
    for _ in range(6):
        first = walk["alternatives"][0] if walk["alternatives"] else None
        if first is None:
            break
        seen.append(first["code"] if first["kind"] == "existing" else first["name"])
        exclude.append(first["id"] if first["kind"] == "existing" else first["name"])
        walk = place_walk(locs, PARTS, hint=M05.name, name="TL494", exclude=exclude)
        assert not any((r.get("id") in exclude or r.get("name") in exclude) for r in walk["alternatives"])
    assert seen == ["M05/02", "M05/03", "M30 STABILIZATORY SMD / PWM 2", "M06/01"]
    assert len(set(seen)) == len(seen)


def test_exclude_a_whole_box_and_same_box_first_after_a_taken_compartment():
    walk = place_walk(LOCS, PARTS, hint=M04.name, name="LT1370CT7", exclude=[M05.id])
    assert [r["kind"] for r in walk["alternatives"]] == ["new"]
    # the person rejected the related box's compartment: its next compartment comes before anything else
    walk = place_walk(LOCS, PARTS, hint=M04.name, name="LT1370CT7", exclude=[M05_02.id])
    assert walk["alternatives"][0]["id"] == M05_03.id


def test_known_place_leads_the_walk():
    known = {"id": 41, "code": "M04/01", "slot": "01", "part": "LM7805", "box": M04.name, "exact": True}
    walk = place_walk(LOCS, PARTS, hint=M05.name, name="LM7805", known=known)
    assert walk["alternatives"][0]["source"] == "known" and walk["alternatives"][0]["id"] == 41
    walk = place_walk(LOCS, PARTS, hint=M05.name, name="LM7805", known=known, exclude=[41])
    assert walk["alternatives"][0]["id"] == M05_02.id


def test_section_keeps_other_section_boxes_out():
    of_box = {M05.id: 3}
    found = related_boxes(LOCS, PARTS, M04.name, section=1, of_box=of_box)
    assert found == []
    walk = place_walk([*LOCS], PARTS, hint=M04.name, name="X", section=1)
    assert walk["reason"] == "full"


# --- the endpoints ----------------------------------------------------------------------

JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def seed_boxes(store):
    """M04 full, M05 related with room, M10 holding most of the category with room."""
    ic = await store.create_category("Układy scalone")
    ids = {}

    async def make(name, cells=0):
        loc = await store.create_location(name, None)
        ids[name] = loc.id
        for n in range(1, cells + 1):
            ids[f"{name}/{n:02d}"] = (await store.create_location(f"{n:02d}", loc.id)).id
        return loc.id

    async def put(name, at):
        p = await store.create_part(name, ic.id)
        await store.add_stock(p.id, amount=1, accuracy=Accuracy.EXACT, location_id=at)

    await make("M04 STABILIZATORY TO-220", 2)
    await make("M05 STABILIZATORY SMD / PWM", 3)
    await make("M10 PAMIĘCI", 2)
    await put("LM7805", ids["M04 STABILIZATORY TO-220/01"])
    await put("LM317T", ids["M04 STABILIZATORY TO-220/02"])
    await put("MC34063", ids["M05 STABILIZATORY SMD / PWM/01"])
    for i in range(5):
        await put(f"24C0{i}", ids["M10 PAMIĘCI"])
    return ids, ic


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


async def waiting(tmp_path, name, hint, category="Układy scalone"):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    item = await queue.add_photo(JPEG)
    if hint:
        await queue.set_box_hint(item.id, hint)
    (proposal,) = await ProposalStore(db).create(item.id, [({"name": name, "amount": 1, "category": category}, {})])
    return item.id, proposal.id, queue


def card_of(client, proposal_id):
    return next(p for p in client.get("/api/proposals").json()["proposals"] if p["id"] == proposal_id)


async def test_full_box_card_gets_alternatives_and_bulk_keeps_the_hint(tmp_path, store, monkeypatch):
    ids, _ic = await seed_boxes(store)
    item_id, pid, queue = await waiting(tmp_path, "LT1370CT7", "M04 STABILIZATORY TO-220")
    with app_client(tmp_path, store, monkeypatch) as client:
        card = card_of(client, pid)
        assert card["box_state"] == "full" and "slot_hint" not in card
        alt = card["place_alternatives"]
        assert alt["reason"] == "full" and alt["why"] == "M04 pełne" and alt["hint"] == "M04 STABILIZATORY TO-220"
        new, existing = alt["alternatives"]
        assert new["kind"] == "new" and new["name"].endswith("STABILIZATORY TO-220 2") and new["code"].startswith("M")
        assert existing["box_id"] == ids["M05 STABILIZATORY SMD / PWM"]
        assert existing["id"] == ids["M05 STABILIZATORY SMD / PWM/02"]

        out = client.post("/api/proposals/places").json()
        assert out == {"checked": 1, "moved": 0, "no_room": 1, "with_alternatives": 1}
        assert (await queue.get(item_id)).box_hint == "M04 STABILIZATORY TO-220"  # never overwritten
        # the category-count box is never proposed
        walk = client.post(f"/api/proposals/{pid}/place-alternatives", json={}).json()
        assert ids["M10 PAMIĘCI"] not in {r.get("box_id") for r in walk["alternatives"]}


async def test_bulk_endpoint_without_anything_to_do_keeps_its_answer_shape(tmp_path, store, monkeypatch):
    await seed_boxes(store)
    await waiting(tmp_path, "TL494", "M05 STABILIZATORY SMD / PWM")
    await waiting(tmp_path, "Nowość", "Pudełko którego nie ma")
    with app_client(tmp_path, store, monkeypatch) as client:
        out = client.post("/api/proposals/places").json()
        assert {k: out[k] for k in ("checked", "moved", "no_room")} == {"checked": 2, "moved": 0, "no_room": 0}


async def test_place_alternatives_walks_forward_and_never_returns_an_excluded_place(tmp_path, store, monkeypatch):
    """A compartment the hub thinks is free is taken in reality: "Inne miejsce"."""
    ids, _ic = await seed_boxes(store)
    item_id, pid, queue = await waiting(tmp_path, "TL494", "M05 STABILIZATORY SMD / PWM")
    with app_client(tmp_path, store, monkeypatch) as client:
        card = card_of(client, pid)
        assert card["slot_hint"]["id"] == ids["M05 STABILIZATORY SMD / PWM/02"] and "place_alternatives" not in card
        exclude = [card["slot_hint"]["id"]]
        walk = client.post(f"/api/proposals/{pid}/place-alternatives", json={"exclude": exclude}).json()
        assert walk["reason"] == "" and walk["next"]["id"] == ids["M05 STABILIZATORY SMD / PWM/03"]
        assert walk["next"]["source"] == "assistant" and walk["next"]["free"]
        exclude.append(walk["next"]["id"])
        walk = client.post(f"/api/proposals/{pid}/place-alternatives", json={"exclude": exclude}).json()
        assert walk["next"]["kind"] == "new" and walk["next"]["name"].endswith("STABILIZATORY SMD / PWM 2")
        exclude.append(walk["next"]["name"])
        walk = client.post(f"/api/proposals/{pid}/place-alternatives", json={"exclude": exclude}).json()
        # M04 is full, M10 is no relative: nothing left — the person chooses or leaves it loose
        assert walk["next"] is None and walk["alternatives"] == []
        # reading only: the hint and the place stay as they were
        item = await queue.get(item_id)
        assert item.box_hint == "M05 STABILIZATORY SMD / PWM" and not item.location_hint
        assert client.post(f"/api/proposals/{pid}/place-alternatives", json={"exclude": "x"}).status_code == 422
        assert client.post("/api/proposals/99999/place-alternatives", json={}).status_code == 404


async def test_already_overwritten_hint_824_shape(tmp_path, store, monkeypatch):
    """The stored hint was replaced on live before this change ("M10 PAMIĘCI"); the
    original is not stored anywhere in the hub. The card shows what is stored —
    the memory box, without alternatives — and "Inne miejsce" walks on from it."""
    ids, _ic = await seed_boxes(store)
    item_id, pid, queue = await waiting(tmp_path, "LT1370CT7", "M10 PAMIĘCI")
    with app_client(tmp_path, store, monkeypatch) as client:
        card = card_of(client, pid)
        assert card["slot_hint"]["id"] == ids["M10 PAMIĘCI/01"] and "place_alternatives" not in card
        walk = client.post(f"/api/proposals/{pid}/place-alternatives", json={"exclude": [ids["M10 PAMIĘCI"]]}).json()
        assert [r["kind"] for r in walk["alternatives"]] == ["new"]  # "M.. PAMIĘCI 2" only, nothing invented
        assert (await queue.get(item_id)).box_hint == "M10 PAMIĘCI"


async def test_recovery_destinations_and_place_alternatives(tmp_path, store, monkeypatch):
    ids, ic = await seed_boxes(store)
    temp = await rec.ensure_slot(store, "P1-01")
    piece = await store.create_part("LT1084", ic.id)
    lot = await store.add_stock(piece.id, amount=1, accuracy=Accuracy.EXACT, location_id=temp.id)
    await store.set_placements([(piece.id, ids["M04 STABILIZATORY TO-220"], "plan testowy", "")], actor="assistant")
    with app_client(tmp_path, store, monkeypatch) as client:
        lot_id = lot.id if hasattr(lot, "id") else next(
            e.id for e in (await store.get_part(piece.id)).stock if e.location and e.location.id == temp.id)
        dest = client.get(f"/api/recovery/lots/{lot_id}/destinations").json()
        agent = next(o for o in dest["options"] if o.get("agent"))
        assert agent["box_id"] == ids["M04 STABILIZATORY TO-220"] and agent["full"]  # options as before
        alt = dest["place_alternatives"]
        assert alt["reason"] == "full" and [r["kind"] for r in alt["alternatives"]] == ["new", "existing"]
        assert alt["alternatives"][1]["box_id"] == ids["M05 STABILIZATORY SMD / PWM"]
        walk = client.post(f"/api/recovery/lots/{lot_id}/place-alternatives",
                           json={"exclude": [alt["alternatives"][1]["id"]]}).json()
        assert walk["next"]["id"] == ids["M05 STABILIZATORY SMD / PWM/03"]
        assert walk["lot_id"] == lot_id


async def test_recovery_without_an_assistant_word_is_unchanged(tmp_path, store, monkeypatch):
    _ids, ic = await seed_boxes(store)
    temp = await rec.ensure_slot(store, "P1-02")
    piece = await store.create_part("Coś", ic.id)
    await store.add_stock(piece.id, amount=1, accuracy=Accuracy.EXACT, location_id=temp.id)
    with app_client(tmp_path, store, monkeypatch) as client:
        lot_id = next(e.id for e in (await store.get_part(piece.id)).stock if e.location and e.location.id == temp.id)
        dest = client.get(f"/api/recovery/lots/{lot_id}/destinations").json()
        assert "place_alternatives" not in dest
