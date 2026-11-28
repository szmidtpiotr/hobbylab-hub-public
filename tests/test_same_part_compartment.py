"""The compartment of a box that already holds the same chip (Piotr, 2026-11-22):
a new HCF4069BE goes next to the CD4069UBE in M09/10, not just "into M09"."""

from bom_agent.locations import same_part_compartment
from bom_agent.naming import chip_cores
from bom_agent.store.types import Location, LocationRef, Part, Stock

BOX = Location(24, "M09 LOGIKA I EKSPANDERY", ("M09 LOGIKA I EKSPANDERY",))


def slot(loc_id: int, name: str) -> Location:
    return Location(loc_id, name, (BOX.name, name), parent_id=BOX.id)


LOCATIONS = [BOX, slot(176, "10"), slot(181, "15"), slot(180, "14"), Location(30, "M03 MOSFET", ("M03 MOSFET",))]


def part(pid: int, name: str, *loc_ids: int) -> Part:
    return Part(pid, name, stock=tuple(Stock(None, 1, location=LocationRef(i)) for i in loc_ids))


PARTS = [
    part(1, "CD4013BE", 181),
    part(2, "CD4069UBE", 181, 176),
    part(3, "SN74HCT04N", 180),
    part(4, "CD4069UBE zapas", 30),  # another box: never suggested
    part(5, "CD40106BE - przerzutnik Schmitta", 24),  # loose in the box, no compartment
]


def test_cores_drop_maker_prefix_and_package_suffix():
    assert chip_cores("HCF4069BE") == chip_cores("CD4069UBE") == {"4069"}
    assert chip_cores("SN74HCT04N") == {"74hct04"}
    assert chip_cores("LM358DR") & chip_cores("LM358N")
    assert chip_cores("Kondensator 100nF 1206 X7R 50V") == set()  # values and packages are not chips
    assert chip_cores("ESP32 DevKit") == set()  # fewer than three digits


def test_same_chip_points_at_its_compartment_lowest_first():
    hint = same_part_compartment(BOX, LOCATIONS, PARTS, "HCF4069BE")
    assert hint == {"id": 176, "code": "M09/10", "slot": "10", "part": "CD4069UBE"}


def test_other_family_or_other_box_gives_nothing():
    assert same_part_compartment(BOX, LOCATIONS, PARTS, "SN74HC04N") is None  # HC is not HCT
    assert same_part_compartment(BOX, LOCATIONS, PARTS, "CD40106BE") is None  # lies loose, not in a compartment
    assert same_part_compartment(LOCATIONS[-1], LOCATIONS, PARTS, "HCF4069BE") is None  # M03 has no compartments


# --- "where to put it" once more (Piotr, 2026-11-22) -----------------------------

from bom_agent.locations import box_for_category, place_in_box  # noqa: E402
from bom_agent.store.types import CategoryRef  # noqa: E402

LOGIC = CategoryRef(5, "Układy scalone")


def test_new_part_gets_the_first_free_compartment_not_claimed_by_another_card():
    locations = [*LOCATIONS, slot(190, "07"), slot(191, "08")]
    assert place_in_box(BOX, locations, PARTS, "NE555P") == {"id": 190, "code": "M09/07", "slot": "07", "free": True}
    assert place_in_box(BOX, locations, PARTS, "NE555P", taken={"m09/07"})["slot"] == "08"
    # the same chip still wins over a free compartment
    assert place_in_box(BOX, locations, PARTS, "HCF4069BE")["part"] == "CD4069UBE"


def test_box_without_free_compartment_has_no_place_and_another_box_of_the_category_is_found():
    assert place_in_box(BOX, LOCATIONS, PARTS, "NE555P") is None  # 10, 14, 15 all taken
    other = Location(40, "M10 LOGIKA 2", ("M10 LOGIKA 2",))
    free = Location(41, "01", ("M10 LOGIKA 2", "01"), parent_id=40)
    used = Location(42, "02", ("M10 LOGIKA 2", "02"), parent_id=40)
    full = Location(50, "M11 LOGIKA 3", ("M11 LOGIKA 3",), full=True)
    parts = [
        *(Part(p.id, p.name, category=LOGIC, stock=p.stock) for p in PARTS),
        Part(20, "CD4093BE", category=LOGIC, stock=(Stock(None, 1, location=LocationRef(42)),) * 2),  # more than M03
        Part(21, "CD4081BE", category=LOGIC, stock=(Stock(None, 1, location=LocationRef(50)),) * 9),
    ]
    locations = [*LOCATIONS, other, free, used, full]
    found = box_for_category(locations, parts, "Układy scalone", exclude={BOX.id})
    assert found is other  # M09 excluded, M11 marked full, M10 has a free compartment
    assert box_for_category(locations, parts, "Diody", exclude=set()) is None


# --- "the inventory already knows where it lies" (Piotr, 2026-11-22) -------------

from bom_agent.locations import known_place  # noqa: E402


def test_known_place_is_found_in_any_box_and_never_in_recovery():
    rec_box = Location(60, "P1-05", ("Odzysk", "Pudełko 1", "P1-05"), parent_id=59)
    parts = [*(Part(p.id, p.name, category=LOGIC, stock=p.stock) for p in PARTS if p.id != 4),
             part(30, "HCF4069BE", 60)]  # the piece itself, still in its recovery slot
    locations = [*LOCATIONS, rec_box]
    # the same chip of another maker counts only in the same category: a module
    # built on the chip (another category) is not a place for the bare chip
    assert known_place(locations, parts, "HCF4069BE", skip_part=30) is None
    assert known_place(locations, parts, "HCF4069BE", skip_part=30, category="Moduły") is None
    assert chip_cores("Klaser rezystorów R1206 1% YAGEO") == set()  # R1206 is a size, not a chip
    found = known_place(locations, parts, "HCF4069BE", skip_part=30, category="układy scalone")
    assert found == {"id": 176, "code": "M09/10", "slot": "10", "part": "CD4069UBE",
                     "box": "M09 LOGIKA I EKSPANDERY", "exact": False}
    # the very same name wins over the same chip from another maker, wherever it lies
    exact = known_place(locations, PARTS, "CD4069UBE zapas")
    assert exact["code"] == "M03" and exact["exact"] and exact["box"] == "M03 MOSFET"
    assert known_place(locations, parts, "NE555P") is None
    assert known_place(locations, [part(30, "HCF4069BE", 60)], "HCF4069BE") is None  # only in recovery
