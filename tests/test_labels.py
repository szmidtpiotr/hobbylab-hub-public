"""Bag labels: templates and the default texts taken from a part (spec 2026-11-18)."""

from bom_agent.labels import TEMPLATES, LabelFields, default_fields, lines
from bom_agent.store.types import CategoryRef, LocationRef, Param, Part, Stock


def fuse() -> Part:
    return Part(
        id=499,
        name="Bezpiecznik polimerowy PTC 60V 1.10A (X60 XF110)",
        category=CategoryRef(id=7, name="Bezpieczniki", path=("Zabezpieczenia", "Bezpieczniki")),
        stock=(Stock(id=1, amount=10, label="P36"),),
    )


def test_default_fields_for_part_499():
    f = default_fields(fuse(), "bag")
    assert f.number == "499"
    assert f.legacy_p == "P36"
    assert f.category == "Bezpieczniki"
    assert f.name == "Bezpiecznik polimerowy PTC 60V 1.10A (X60 XF110)"
    assert f.place == ""  # loose, no box


def test_place_is_box_code_with_compartment():
    part = Part(id=5, name="BC547", stock=(Stock(id=1, location=LocationRef(id=3, path=("M07 TRANZYSTORY NPN", "03"))),))
    assert default_fields(part, "bag").place == "M07/03"


def test_params_take_at_most_three_values():
    params = tuple(Param(name=n, value=v) for n, v in [("Napięcie", "45 V"), ("Prąd", "100 mA"), ("Obudowa", "TO-92"), ("hFE", "200")])
    f = default_fields(Part(id=5, name="BC547", params=params), "bag")
    assert f.params == ("45 V", "100 mA", "TO-92")


def test_blank_fields_are_dropped():
    f = default_fields(Part(id=8, name="Coś"), "bag")
    assert f.params == () and f.place == "" and f.category == "" and f.legacy_p == ""
    out = lines(f)
    assert out == ["Coś"]
    assert all(line.strip() and "None" not in line for line in out)


def test_note_is_a_line():
    f = LabelFields(number="1", category="", name="X", params=(), place="", note="tylko 3,3 V", legacy_p="")
    assert lines(f) == ["X", "tylko 3,3 V"]


def test_widths_match_brother_ql():
    # Printable widths reported by `brother_ql info labels` on .170 (2026-11-18).
    # The "12 mm" roll is two 12 mm strips on one 29 mm liner: the strip label
    # is printed as a 29 mm job, the same text on both strips (Piotr, 2026-11-18).
    assert {k: (t.tape_mm, t.width_px) for k, t in TEMPLATES.items()} == {
        "strip": (12, 306),
        "bag": (29, 306),
        "large": (62, 696),
    }
