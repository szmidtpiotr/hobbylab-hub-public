"""Bag labels: the PNG that goes to the printer and to the preview (spec 2026-11-18)."""

import io

import pytest
from PIL import Image

from bom_agent.config import load_settings
from bom_agent.labels import BAG_MAX_PX, TEMPLATES, LabelFields, glyph_differs_from_missing, qr_url, render_png

BASE = "https://hobbylab.example.com/hub"


def fields(**kw) -> LabelFields:
    base = dict(number="499", category="Bezpieczniki", name="PTC 60V 1,10A", params=("60 V", "1,1 A"),
                place="M07/03", note="", legacy_p="P36")
    base.update(kw)
    return LabelFields(**base)


def img(template: str, f: LabelFields) -> Image.Image:
    return Image.open(io.BytesIO(render_png(template, f, BASE)))


@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_one_side_equals_tape_width(template):
    # strip/bag: landscape, text along the tape (the driver turns it);
    # large: text across the 62 mm tape, as wide as the tape (Piotr, 2026-11-18).
    out = img(template, fields())
    if TEMPLATES[template].across:
        assert out.width == TEMPLATES[template].width_px
    else:
        assert out.height == TEMPLATES[template].width_px


def test_large_label_text_is_bag_sized_and_short():
    # The big one was "too big": the same letters as on a bag, ~30 mm of tape.
    out = img("large", fields())
    assert out.height <= 420  # ≈ 36 mm at 300 dpi


def test_qr_corner_per_template():
    # bag (29 mm): top-right, so the label can be cut short under the code for a
    # narrow box (Piotr, 2026-11-19); large (62 mm): bottom-right (2026-11-18).
    from bom_agent.labels import qr_image

    side = qr_image(qr_url(fields(), BASE)).width
    for template, top in (("bag", True), ("large", False)):
        out = img(template, fields()).convert("L")
        w, h = out.size
        y0 = 8 if top else h - 8 - side
        assert out.crop((w - 8 - side, y0, w - 8, y0 + side)).getextrema()[0] == 0  # the code is there
        if top:  # under the code, down to the edge: nothing — that is where it can be cut
            assert out.crop((w - 8 - side, 8 + side + 2, w, h)).getextrema()[0] == 255
        else:
            assert out.crop((w - 8 - side // 2, 0, w, 4)).getextrema()[0] == 255


def test_qr_points_to_part_card():
    assert qr_url(fields(), BASE) == "https://hobbylab.example.com/hub/#/part/499"
    assert qr_url(fields(), BASE + "/") == "https://hobbylab.example.com/hub/#/part/499"


def test_qr_side_is_about_19_mm():
    # Bigger than the first 13 mm, at Piotr's request (2026-11-18).
    from bom_agent.labels import qr_image

    side = qr_image(qr_url(fields(), BASE)).width
    assert 210 <= side <= 235


def test_long_name_wraps_not_cut():
    short = img("bag", fields(name="BC547"))
    long = img("bag", fields(name="Bardzo długa nazwa modułu " * 5))
    assert long.width <= BAG_MAX_PX  # wraps into more lines instead of a longer label
    for edge in (long.convert("L").crop((0, 0, long.width, 3)), long.convert("L").crop((0, long.height - 3, long.width, long.height))):
        assert edge.getextrema()[0] == 255  # nothing printed into the top or bottom margin
    assert short.width <= long.width


@pytest.mark.parametrize("name,note", [
    ("BC547", ""),
    ("Bezpiecznik polimerowy PTC 60V 1.10A (X60 XF110)", "tylko 60 V DC"),
    ("Moduł zabezpieczenia akumulatora przed głębokim rozładowaniem z przekaźnikiem i wyświetlaczem", "słowo " * 80),
    ("X" * 120, ""),  # one long word
])
def test_bag_label_never_longer_than_75_mm(name, note):
    # Piotr, 2026-11-19: on 29 mm tape the label is at most 75 mm long. The printer
    # adds ~3 mm of feed on each end (brother_ql feed_margin 35 dots), so the
    # image may be 816 px (69 mm).
    out = img("bag", fields(name=name, note=note, params=("60 V", "1,1 A", "TO-92")))
    assert out.width <= BAG_MAX_PX == 816
    bottom = out.convert("L").crop((0, out.height - 3, out.width, out.height))
    assert bottom.getextrema()[0] == 255

def test_strip_truncates_with_ellipsis():
    from bom_agent.labels import strip_text

    out = strip_text(fields(name="Bardzo długa nazwa modułu " * 5))
    assert out.endswith("…") and out.startswith("#499")


def test_strip_has_a_length_limit():
    from bom_agent.labels import STRIP_MAX_PX

    assert img("strip", fields(name="Bardzo długa nazwa " * 10)).width <= STRIP_MAX_PX


@pytest.mark.parametrize("char", list("µΩłż°"))
def test_glyphs_have_no_tofu(char):
    assert glyph_differs_from_missing(char)


def test_note_is_printed():
    def ink(i):
        return sum(i.convert("L").histogram()[:128])

    assert ink(img("bag", fields(note="tylko 3,3 V"))) > ink(img("bag", fields()))


def test_hub_public_url_setting():
    assert load_settings({"PARTDB_API_TOKEN": "t"}).hub_public_url == "http://localhost:8091/hub"
    assert load_settings({"PARTDB_API_TOKEN": "t", "HUB_PUBLIC_URL": "https://x.example/hub/"}).hub_public_url == "https://x.example/hub"


def test_too_much_text_never_leaves_the_label_and_keeps_the_place():
    from bom_agent.labels import MIN_FONT_PX, plan_block

    f = fields(params=("60 V", "1,1 A", "TO-92"), note="słowo " * 400)
    plan = plan_block(f, TEMPLATES["bag"].width_px)
    assert plan.bottom <= TEMPLATES["bag"].width_px
    assert min(font.size for _, font in plan.rows) >= MIN_FONT_PX
    assert plan.rows[-1][0] == "M07/03   P36"  # where the bag lives is never dropped
    out = img("bag", f)
    bottom = out.convert("L").crop((0, out.height - 3, out.width, out.height))
    assert bottom.getextrema()[0] == 255


def test_label_fields_have_length_limits():
    from pydantic import ValidationError

    from bom_agent.web_labels import FieldsIn

    with pytest.raises(ValidationError):
        FieldsIn(name="x" * 1000)
    with pytest.raises(ValidationError):
        FieldsIn(note="x" * 5000)



def test_strip_prints_the_same_text_on_both_halves():
    out = img("strip", fields()).convert("L")
    w, h = out.size
    top, bottom = out.crop((0, 0, w, h // 2)), out.crop((0, h // 2, w, h))
    assert top.getextrema()[0] == 0 and bottom.getextrema()[0] == 0
    assert top.tobytes() == bottom.tobytes()  # the same strip twice
    # nothing printed on the slit between the strips
    assert out.crop((0, h // 2 - 4, w, h // 2 + 4)).getextrema()[0] == 255


def test_enter_in_name_and_note_starts_a_new_line():
    from bom_agent.labels import plan_block, strip_text

    f = fields(name="POTENCJOMETRY\nOBROTOWE", params=(), note="góra\n\ndół")
    texts = [t for t, _ in plan_block(f, TEMPLATES["large"].width_px, scale=1.0, max_line=2000).rows]
    assert texts[:5] == ["POTENCJOMETRY", "OBROTOWE", "góra", "", "dół"]  # a blank line is a spacer (2026-11-22)
    assert "\n" not in strip_text(f)  # the one-line strip joins the lines
    img("bag", f)  # renders


def test_blank_line_in_name_moves_the_text_down():
    # Piotr, 2026-11-22: an Enter (or a line of spaces) in the field is a spacer
    # on the label; only empty lines after the last text are dropped.
    from bom_agent.labels import _font, _wrap

    font = _font(34, bold=True)
    assert _wrap("\nKLASER\nREZYSTORY", font, 500) == ["", "KLASER", "REZYSTORY"]
    assert _wrap("  \nKLASER\n\nREZYSTORY\n\n", font, 500) == ["", "KLASER", "", "REZYSTORY"]

    def first_ink_under_code(name: str) -> int:
        out = img("bag", LabelFields(number="Z20", category="", name=name, params=(), place="", note="",
                                     legacy_p="", link="box/1")).convert("L")
        col = out.crop((0, 70, 200, out.height))  # below the big code, left of the QR
        return col.point(lambda v: 255 if v < 128 else 0).getbbox()[1]

    assert first_ink_under_code("\nKLASER") > first_ink_under_code("KLASER") + 20
