"""The sorting plan (ADR-038): proposals, putting away, photo groups."""

import pytest

from bom_agent import box_layout as bl
from bom_agent.sorting import (
    PlanError,
    photo_group,
    put_away,
    relink_new_boxes,
    remember_box_hint,
    write_plan,
)
from bom_agent.store import Accuracy, Media, MediaKind
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.store.types import location_code
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def loose_part(store, name="Rezystor 22k"):
    cat = (await store.list_categories())[0]
    part = await store.create_part(name, cat.id)
    await store.add_stock(part.id, amount=20, accuracy=Accuracy.APPROX)
    return part.id


async def new_box(store, name, rows=1, cols=1):
    box, numbers = await bl.apply(
        store, box_id=None, parent_id=None, name=name, rows=rows, cols=cols,
        cells=None, occupied=set(),
    )
    return box, numbers


@pytest.mark.parametrize(
    ("path", "code"),
    [
        (("M07 TRANZYSTORY NPN",), "M07"),
        (("Karton A", "Kuweta A1"), "A/A1"),
        (("M07 TRANZYSTORY NPN", "03"), "M07/03"),
        (("Gniazda",), "Gniazda"),
        (("Pudełko 1",), "1"),
        (("Odzysk", "Pudełko 1", "P1-07"), "Odzysk/1/P1-07"),
    ],
)
def test_a_name_starting_with_a_box_code_keeps_that_code(path, code):
    assert location_code(path) == code


async def test_plan_lists_and_replaces_proposals(store):
    part = await loose_part(store)
    box, _ = await new_box(store, "M05 REZYSTORY")
    other, _ = await new_box(store, "M06 INNE")
    report = await write_plan(store, [{"part": part, "box": "M05", "reason": "1% THT"}])
    assert len(report.planned) == 1
    await write_plan(store, [{"part": f"#{part}", "box": "M06"}])
    rows = await store.list_placements()
    assert [(r["part_id"], r["location_id"]) for r in rows] == [(part, other.id)]


async def test_plan_skips_parts_in_a_box_and_refuses_recovery(store):
    parts = await store.list_parts()
    placed = next(p for p in parts if p.stock and p.stock[0].location)
    await new_box(store, "M05 REZYSTORY")
    report = await write_plan(store, [{"part": placed.id, "box": "M05"}])
    assert not report.planned and "już leży" in report.skipped[0]
    await new_box(store, "Odzysk")
    with pytest.raises(PlanError, match="odzysku"):
        await write_plan(store, [{"part": await loose_part(store), "box": "Odzysk"}])


async def test_an_unknown_box_becomes_a_proposed_new_box_until_created(store):
    a = await loose_part(store, "L7805")
    b = await loose_part(store, "L7812")
    report = await write_plan(store, [
        {"part": a, "box": "Stabilizatory TO-220"}, {"part": b, "box": "Stabilizatory TO-220"},
    ])
    assert "NOWE" in report.planned[0]
    assert any("tylko 2 części" in line for line in report.skipped)
    rows = await store.list_placements()
    assert {(r["location_id"], r["box_name"]) for r in rows} == {(None, "Stabilizatory TO-220")}
    box, _ = await new_box(store, "Stabilizatory TO-220")
    assert await relink_new_boxes(store) == 2
    assert {r["location_id"] for r in await store.list_placements()} == {box.id}


async def test_box_hint_from_recognition_becomes_a_proposal_for_loose_parts(store):
    a = await loose_part(store)
    placed = next(p for p in await store.list_parts() if p.stock and p.stock[0].location)
    await new_box(store, "M05 REZYSTORY")
    assert await remember_box_hint(store, [a, placed.id], "M05", "z rozpoznania") == 1
    [row] = await store.list_placements()
    assert row["part_id"] == a and row["reason"] == "z rozpoznania"


async def test_put_away_into_a_compartment_keeps_the_proposal(store):
    a = await loose_part(store, "Rezystor 22k")
    b = await loose_part(store, "Rezystor 47k")
    box, numbers = await new_box(store, "M05 REZYSTORY", rows=1, cols=2)
    await write_plan(store, [{"part": a, "box": "M05"}, {"part": b, "box": "M05"}])
    result = await put_away(store, [a, b], numbers[2])
    assert result.done == [a, b]
    assert len(await store.list_placements()) == 2, "kept for undo"
    part = await store.get_part(a, full=False)
    assert part.stock[0].location.code == "M05/02"
    again = await put_away(store, [a], numbers[1])
    assert not again.done and "już leży" in again.skipped[0]["why"]


def test_photo_group_comes_from_the_queue_photo_address():
    from bom_agent.store import Part

    photo = Media(id=1, name="x", kind=MediaKind.PHOTO,
                  url="https://warsztat.example/api/intake/77/photo")
    assert photo_group(Part(id=1, name="R", main_photo=photo)) == 77
    assert photo_group(Part(id=2, name="R")) is None


async def test_a_full_box_gets_no_new_proposals(store):
    part = await loose_part(store)
    box, numbers = await new_box(store, "M21 DIODY LED THT", rows=1, cols=2)
    await store.set_location_full(box.id, True)
    assert (await store.get_location(box.id)).full
    report = await write_plan(store, [{"part": part, "box": "M21"}])
    assert not report.planned and "pełne" in report.skipped[0]
    report = await write_plan(store, [{"part": part, "box": "M21/02"}])
    assert not report.planned, "a compartment of a full box is full too"
    assert await remember_box_hint(store, [part], "M21", "x") == 0


async def test_a_used_up_part_is_not_loose(store):
    part_id = await loose_part(store)
    entry = (await store.get_part(part_id, full=False)).stock[0]
    await store.update_stock(entry.id, amount=0, accuracy=Accuracy.EXACT)
    await new_box(store, "M05 REZYSTORY")
    report = await write_plan(store, [{"part": part_id, "box": "M05"}])
    assert not report.planned


async def test_a_bag_goes_into_a_carton_and_its_code_follows(store):
    carton, _ = await new_box(store, "K01 DUŻE ELEMENTY")
    bag, _ = await new_box(store, "T03 PRZEKAŹNIKI")
    await store.set_location_parent(bag.id, carton.id)
    assert (await store.get_location(bag.id)).code == "K01/T03"
    from bom_agent.store import StoreRefused
    with pytest.raises(StoreRefused):
        await store.set_location_parent(carton.id, bag.id)


async def recovery_piece(store, slot="P1-03", name="LM358 z płytki"):
    from bom_agent import recovery

    cat = (await store.list_categories())[0]
    part = await store.create_part(name, cat.id)
    where = await recovery.ensure_slot(store, slot)
    await store.add_stock(part.id, amount=2, accuracy=Accuracy.EXACT, location_id=where.id)
    full = await store.get_part(part.id, full=False)
    return part.id, full.stock[0].id


async def test_plan_covers_pieces_in_recovery_slots(store):
    from bom_agent import recovery

    part, lot = await recovery_piece(store)
    box, _ = await new_box(store, "M09 WZMACNIACZE")
    report = await write_plan(store, [{"part": part, "box": "M09", "reason": "op-ampy"}])
    assert report.planned and not report.skipped
    dest = await recovery.destinations(store, lot)
    first = dest["options"][0]
    assert first["box_id"] == box.id and first["agent"] and "op-ampy" in first["why"]
    slots = await recovery.slots(_Queue(), store)
    entry = next(e for e in slots["slots"] if e["lot_id"] == lot)
    assert entry["plan"]["box_id"] == box.id
    await recovery.place(store, lot, box.id)
    assert await store.list_placements() == []


async def test_place_many_by_plan_and_into_one_box(store):
    from bom_agent import recovery

    a, lot_a = await recovery_piece(store, "P1-01", "Kondensator 100n z płytki")
    b, lot_b = await recovery_piece(store, "P1-02", "Kondensator 10u z płytki")
    c, lot_c = await recovery_piece(store, "P1-04", "Dioda z płytki")
    await write_plan(store, [
        {"part": a, "box": "Kondensatory z odzysku"},
        {"part": b, "box": "Kondensatory z odzysku"},
    ])
    out = await recovery.place_many(store, [lot_a, lot_b, lot_c], by_plan=True)
    assert [d["lot_id"] for d in out["done"]] == [lot_a, lot_b]
    assert out["skipped"][0]["lot_id"] == lot_c
    boxes = [loc for loc in await store.list_locations() if loc.name == "Kondensatory z odzysku"]
    assert len(boxes) == 1  # created once, both pieces went there
    target, _ = await new_box(store, "M10 DIODY")
    out = await recovery.place_many(store, [lot_c], box_id=target.id)
    assert out["done"] and not out["skipped"]


class _Queue:
    async def recovery_items(self, open_only=False):
        return []


async def test_digest_lists_recovery_pieces_with_part_number(store):
    from bom_agent.digest import RECOVERY_HEADER, build_digest

    part, _ = await recovery_piece(store)
    text = build_digest(await store.list_parts())
    section = text.split(RECOVERY_HEADER, 1)[1]
    assert f"#{part}" in section.split("\n\n", 1)[0]


async def test_box_name_matches_by_its_words(store):
    from bom_agent.locations import find_box

    m03, _ = await new_box(store, "M03 MOSFET / TRIAKI")
    await new_box(store, "M10 PAMIĘCI")
    await new_box(store, "M06 OP-AMP DIP-8")
    await new_box(store, "M07 OP-AMP 14-PIN / AUDIO")
    locations = await store.list_locations()
    assert find_box(locations, "MOSFET").id == m03.id
    assert find_box(locations, "mosfet triaki").id == m03.id
    assert find_box(locations, "Pamieci").name == "M10 PAMIĘCI"
    assert find_box(locations, "OP-AMP") is None  # two boxes: no guess
    assert find_box(locations, "Stabilizatory") is None
    part = await loose_part(store)
    report = await write_plan(store, [{"part": part, "box": "Mosfet"}])
    assert report.planned == [f"#{part} Rezystor 22k → M03"]


async def test_recovery_hint_points_at_the_existing_box_and_the_plan_wins(store):
    from bom_agent import recovery

    m03, _ = await new_box(store, "M03 MOSFET / TRIAKI")
    part, lot = await recovery_piece(store, name="IRF7904 MOSFET")
    dest = await recovery.destinations(store, lot)  # no plan, no queue hint
    await write_plan(store, [{"part": part, "box": "MOSFET"}])
    dest = await recovery.destinations(store, lot)
    assert dest["options"][0]["box_id"] == m03.id
    assert not any(o.get("new_name") == "MOSFET" for o in dest["options"])


async def test_no_category_box_proposal_when_the_assistant_planned(store):
    from bom_agent import recovery

    m03, _ = await new_box(store, "M03 MOSFET / TRIAKI")
    part, lot = await recovery_piece(store, name="AO4433 MOSFET P")
    await write_plan(store, [{"part": part, "box": "M03"}])
    dest = await recovery.destinations(store, lot)
    assert [o["box_id"] for o in dest["options"]][0] == m03.id
    assert not any(o["kind"] == "new" for o in dest["options"])
