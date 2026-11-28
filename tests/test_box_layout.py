"""The box creator (ADR-037): rows x columns, merged compartments."""

import json

import pytest

from bom_agent import box_layout as bl
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


def test_no_cells_means_every_grid_cell_is_a_compartment():
    rows, cols, cells = bl.parse(2, 3, None)
    assert (rows, cols) == (2, 3)
    assert [c.number(cols) for c in cells] == [1, 2, 3, 4, 5, 6]


def test_merged_compartment_keeps_the_number_of_its_first_cell():
    _, cols, cells = bl.parse(2, 3, [
        {"r": 0, "c": 0, "w": 2}, {"r": 0, "c": 2}, {"r": 1, "c": 0}, {"r": 1, "c": 1, "w": 2},
    ])
    assert [c.number(cols) for c in cells] == [1, 3, 4, 5]


@pytest.mark.parametrize(
    ("cells", "message"),
    [
        ([{"r": 0, "c": 0, "w": 2}, {"r": 0, "c": 1}], "zachodzą"),
        ([{"r": 0, "c": 0}], "nie należy"),
        ([{"r": 0, "c": 0, "w": 5}], "poza"),
    ],
)
def test_bad_layouts_are_refused(cells, message):
    with pytest.raises(bl.LayoutError, match=message):
        bl.parse(1, 2, cells)


async def test_new_box_gets_its_compartments_and_layout(store):
    box, numbers = await bl.apply(
        store, box_id=None, parent_id=None, name="Organizer", rows=2, cols=2,
        cells=[{"r": 0, "c": 0, "w": 2}, {"r": 1, "c": 0}, {"r": 1, "c": 1}], occupied=set(),
    )
    kids = sorted(loc.name for loc in await store.list_locations() if loc.parent_id == box.id)
    assert kids == ["01", "03", "04"]
    assert set(numbers) == {1, 3, 4}
    assert json.loads(box.layout)["cells"][0] == {"n": 1, "r": 0, "c": 0, "h": 1, "w": 2}


async def test_one_by_one_is_a_box_without_compartments(store):
    box, numbers = await bl.apply(
        store, box_id=None, parent_id=None, name="Karton", rows=1, cols=1, cells=None,
        occupied=set(),
    )
    assert numbers == {} and box.layout == ""
    assert not [loc for loc in await store.list_locations() if loc.parent_id == box.id]


async def test_reshaping_removes_only_empty_compartments(store):
    box, numbers = await bl.apply(
        store, box_id=None, parent_id=None, name="Org", rows=1, cols=3, cells=None, occupied=set(),
    )
    merged = [{"r": 0, "c": 0, "w": 2}, {"r": 0, "c": 2}]
    with pytest.raises(bl.LayoutError, match="02"):
        await bl.apply(store, box_id=box.id, parent_id=None, name="", rows=1, cols=3,
                       cells=merged, occupied={numbers[2]})
    assert len([loc for loc in await store.list_locations() if loc.parent_id == box.id]) == 3

    _, after = await bl.apply(store, box_id=box.id, parent_id=None, name="", rows=1, cols=3,
                              cells=merged, occupied=set())
    assert after == {1: numbers[1], 3: numbers[3]}, "kept compartments keep their ids"


async def test_layout_change_has_undo(store):
    box, _ = await bl.apply(
        store, box_id=None, parent_id=None, name="Org", rows=1, cols=2, cells=None, occupied=set(),
    )
    await bl.apply(store, box_id=box.id, parent_id=None, name="", rows=1, cols=2,
                   cells=[{"r": 0, "c": 0, "w": 2}], occupied=set())
    await store.undo((await store.history())[0]["batch"])
    restored = await store.get_location(box.id)
    assert json.loads(restored.layout)["cols"] == 2


async def test_a_deleted_compartment_id_is_never_handed_out_again(store):
    box, first = await bl.apply(
        store, box_id=None, parent_id=None, name="Org", rows=1, cols=3, cells=None, occupied=set(),
    )
    await bl.apply(store, box_id=box.id, parent_id=None, name="", rows=1, cols=1,
                   cells=None, occupied=set())
    _, again = await bl.apply(store, box_id=box.id, parent_id=None, name="", rows=1, cols=3,
                              cells=None, occupied=set())
    assert not set(again.values()) & set(first.values())
