"""Bag labels printed on the Brother QL at the bench (spec 2026-11-18).

A label says which part is in the bag: a big number (`#id`), the category,
the name, a few parameters, where the bag lives (`M07/03`) and a QR code
that opens the part's card. The texts come from the part, the person may
change them before printing; the changes are for that print only.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .store.types import Location, Part

MAX_PARAMS = 3


@dataclass(frozen=True)
class Template:
    id: str
    tape_mm: int
    width_px: int  # printable width at 300 dpi, as brother_ql wants the image
    # False: text along the tape (image height = tape width, turned when printed).
    # True: text across the tape (image width = tape width, printed as is).
    across: bool = False
    # The roll sold as 12 mm (Specmark DK-22214) is two 12 mm strips on one
    # 29 mm liner: print a 29 mm job, the same text on both strips, without the
    # printer's roll check (it reports "12 mm"). Checked on .170, 2026-11-18.
    pair: bool = False

    @property
    def print_tape(self) -> int:
        """The tape size the printer job is made for."""
        return 29 if self.pair else self.tape_mm


# Widths from `brother_ql info labels` on .170 (2026-11-18), continuous tape.
TEMPLATES: dict[str, Template] = {
    "strip": Template("strip", 12, 306, pair=True),
    "bag": Template("bag", 29, 306),
    # Across the 62 mm tape, letters as on a bag: "the big one is too big",
    # the ~30 mm one is right (Piotr, 2026-11-18, photo of both).
    "large": Template("large", 62, 696, across=True),
}


@dataclass(frozen=True)
class LabelFields:
    number: str  # the part's id, without "#"
    category: str
    name: str
    params: tuple[str, ...]
    place: str  # box code with compartment, e.g. "M07/03"
    note: str
    legacy_p: str  # bag number written by hand before labels ("P36")
    # What the big number is shown with ("#499"; a box code "M07" has none) and
    # where the QR leads inside the hub ('' = the part's card, from `number`).
    prefix: str = "#"
    link: str = ""


def default_fields(part: Part, template_id: str) -> LabelFields:
    """The texts a label of `part` starts with. Every template starts from the
    same texts; what fits is the renderer's business."""
    del template_id  # same defaults for every template today
    place = next((s.location.code for s in part.stock if s.location and s.location.known), "")
    params = tuple(p.value.strip() for p in part.params if p.value and p.value.strip())[:MAX_PARAMS]
    return LabelFields(
        number=str(part.id),
        category=(part.category.name if part.category else "").strip(),
        name=part.name.strip(),
        params=params,
        place=place,
        note="",
        legacy_p=part.labels[0] if part.labels else "",
    )


UNIT_STATE_WORDS = {"weak": "słaba", "bad": "uszkodzona", "retired": "wycofana"}


def unit_fields(part: Part, unit: dict) -> LabelFields:
    """A unit's bag label: the part's own label (owner, 2026-11-24) with the
    unit's number after the part's ("#1620 S6"), its state when it is not
    fine and its note; the QR opens the unit's card."""
    base = default_fields(part, "bag")
    label = str(unit.get("label") or "")
    state = UNIT_STATE_WORDS.get(str(unit.get("status") or ""), "")
    note = " · ".join(x for x in (state.upper() if state else "", str(unit.get("note") or "").strip()) if x)
    return replace(base, number=f"{base.number} {label}".strip(), note=note, link=f"unit/{label}")


def default_box_fields(box: Location) -> LabelFields:
    """A box label: its code big ("M07"), the rest of its name under it, a QR
    that opens the box. A name without a code keeps the whole name."""
    code = box.code
    name = box.name.strip()
    rest = name[len(code):].strip() if code and name.startswith(code) else name
    return LabelFields(number=code if rest != name else "", category="", name=rest, params=(),
                       place="", note="", legacy_p="", prefix="", link=f"box/{box.id}")


def lines(fields: LabelFields) -> list[str]:
    """The text lines under the number, empty ones left out."""
    out = [*fields.name.splitlines(), " · ".join(p for p in fields.params if p.strip()), *fields.note.splitlines()]
    return [line.strip() for line in out if line and line.strip()]


# --- rendering ----------------------------------------------------------------
#
# The image is landscape: its height is the tape's printable width and the
# label grows in length with the text, so the text runs along the tape. The
# bench's driver rotates it for the printer (brother_ql `rotate="auto"`).
# The preview shows this same image — one rendering for both.

FONT_DIR = "/usr/share/fonts/truetype/dejavu"  # fonts-dejavu-core (Dockerfile)
FONT = f"{FONT_DIR}/DejaVuSans.ttf"
FONT_BOLD = f"{FONT_DIR}/DejaVuSans-Bold.ttf"
QR_BOX_PX = 6  # 6 px per module ≈ 19 mm (Piotr, 2026-11-18: bigger); bag: top-right, large: bottom-right
QR_BORDER = 2
MARGIN = 8
GAP = 6
LINE_PER_HEIGHT = 2  # a line longer than 2× the tape width wraps (bag ≈ 52 mm)
STRIP_MAX_PX = 700


def qr_url(fields: LabelFields, base_url: str) -> str:
    return f"{base_url.rstrip('/')}/#/{fields.link or f'part/{fields.number}'}"


def qr_image(url: str):
    import qrcode

    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=QR_BOX_PX, border=QR_BORDER)
    code.add_data(url)
    code.make(fit=True)
    return code.make_image().get_image().convert("1")


def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    return ImageFont.truetype(FONT_BOLD if bold else FONT, size)


def glyph_differs_from_missing(char: str) -> bool:
    """True when the label font has a real glyph for `char` (not a box)."""
    font = _font(40)
    def bitmap(text: str) -> tuple:
        mask = font.getmask(text)
        return mask.size, bytes(mask)

    return bitmap(char) != bitmap("\uffff")


def _width(text: str, font) -> int:
    left, _, right, _ = font.getbbox(text)
    return right - left


def _wrap(text: str, font, max_px: int) -> list[str]:
    """Words onto lines no wider than max_px; an Enter typed in the field
    always starts a new line (Piotr, 2026-11-20). A blank line is a spacer
    that moves the text below it down (Piotr, 2026-11-22); blank lines after
    the last text are dropped."""
    out: list[str] = []
    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
            trial = f"{line} {word}".strip()
            if line and _width(trial, font) > max_px:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out or [""]


def _fit(text: str, font, max_px: int) -> str:
    if _width(text, font) <= max_px:
        return text
    lo, hi = 0, len(text)  # the longest prefix that fits with "…"
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _width(text[:mid] + "…", font) <= max_px:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "…"


def strip_text(fields: LabelFields) -> str:
    name = " ".join(fields.name.split())  # one line: Enters become spaces
    return _fit(f"{fields.prefix}{fields.number} {name}".strip(), _font(64, bold=True), STRIP_MAX_PX - 2 * MARGIN)


def _render_strip(fields: LabelFields, height: int):
    """The same strip twice, one per half of the split 29 mm roll."""
    from PIL import Image, ImageDraw

    font = _font(64, bold=True)
    text = strip_text(fields)
    img = Image.new("1", (_width(text, font) + 2 * MARGIN, height), 1)
    draw = ImageDraw.Draw(img)
    half = height // 2
    left, top, _, bottom = font.getbbox(text)
    for y0 in (0, half):
        draw.text((MARGIN - left, y0 + (half - (bottom + top)) // 2), text, font=font, fill=0)
    return img


MIN_FONT_PX = 20  # ≈ 1.7 mm at 300 dpi: smaller is not readable on a bag
MAX_LINE_FACTOR = 6  # wrap no wider than 6× the tape width before cutting
# A bag label (29 mm tape) is at most 75 mm long (Piotr, 2026-11-19). The
# printer feeds ~3 mm before and after the image (brother_ql feed_margin 35
# dots each), so the image itself may be 75 mm − 6 mm = 69 mm = 816 px.
BAG_MAX_PX = 816


@dataclass
class BlockPlan:
    fonts: dict
    rows: list  # (text, font); the last row is the place / old bag number
    head_h: int
    bottom: int  # y below the last row


def _line_h(font) -> int:
    return font.getbbox("Ąg")[3]


def plan_block(fields: LabelFields, height: int, *, scale: float | None = None,
               max_line: int | None = None, widen: bool = True) -> BlockPlan:
    """Fonts and rows that fit the tape. Too much text: first smaller fonts
    (never below MIN_FONT_PX), then longer lines (the tape is continuous),
    and only then the last text lines are cut with "…" — the place stays."""
    sizes = {"number": 64, "category": 26, "name": 34, "text": 28, "small": 24}
    base = height / TEMPLATES["bag"].width_px
    room = height - 2 * MARGIN
    params = " · ".join(p for p in fields.params if p.strip())
    foot = "   ".join(x for x in (fields.place, fields.legacy_p) if x.strip())

    def build(scale: float, max_line: int) -> BlockPlan:
        f = {k: _font(max(MIN_FONT_PX, round(v * scale)), bold=k in ("number", "name")) for k, v in sizes.items()}
        rows = [(p, f["name"]) for p in _wrap(fields.name, f["name"], max_line)] if fields.name.strip() else []
        rows += [(p, f["text"]) for p in (_wrap(params, f["text"], max_line) if params else [])]
        rows += [(p, f["text"]) for p in (_wrap(fields.note, f["text"], max_line) if fields.note.strip() else [])]
        if foot:
            rows.append((foot, f["small"]))
        head_h = f["number"].getbbox("#0")[3]
        bottom = MARGIN + head_h + GAP + sum(_line_h(font) + GAP for _, font in rows)
        return BlockPlan(f, rows, head_h, bottom)

    max_line = max_line or LINE_PER_HEIGHT * height
    scale = scale or base
    plan = build(scale, max_line)
    while plan.bottom - MARGIN > room and min(s * scale for s in sizes.values()) > MIN_FONT_PX:
        scale *= 0.9
        plan = build(scale, max_line)
    while widen and plan.bottom - MARGIN > room and max_line < MAX_LINE_FACTOR * height:
        max_line = int(max_line * 1.5)
        plan = build(scale, max_line)
    if plan.bottom - MARGIN > room:
        keep_foot = plan.rows[-1:] if foot else []
        body = plan.rows[:-1] if foot else plan.rows
        used = MARGIN + plan.head_h + GAP + sum(_line_h(font) + GAP for _, font in keep_foot)
        kept = []
        for text, font in body:
            if used + _line_h(font) + GAP > height - MARGIN:
                break
            kept.append((text, font))
            used += _line_h(font) + GAP
        if kept and len(kept) < len(body):
            text, font = kept[-1]
            kept[-1] = (_fit(text + " …", font, max_line), font)
        plan = BlockPlan(plan.fonts, kept + keep_foot, plan.head_h, used)
    return plan


def _render_block(fields: LabelFields, height: int, base_url: str):
    from PIL import Image, ImageDraw

    qr = qr_image(qr_url(fields, base_url))
    # The text column ends where the code starts; the label never grows past
    # BAG_MAX_PX — more text wraps, shrinks, and only then is cut with "…".
    column = BAG_MAX_PX - 2 * MARGIN - 2 * GAP - qr.width
    plan = plan_block(fields, height, max_line=column, widen=False)
    f, rows, head_h = plan.fonts, plan.rows, plan.head_h
    head = f"{fields.prefix}{fields.number}"
    category = _fit(fields.category, f["category"], max(0, column - _width(head, f["number"]) - GAP)) if fields.category.strip() else ""
    rows = [(_fit(t, font, column), font) for t, font in rows]  # a single word longer than the column
    text_w = max([_width(head, f["number"]) + (GAP + _width(category, f["category"]) if category else 0)]
                 + [_width(t, font) for t, font in rows])
    width = min(BAG_MAX_PX, MARGIN + text_w + 2 * GAP + qr.width + MARGIN)
    img = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(img)
    y = MARGIN
    draw.text((MARGIN, y), head, font=f["number"], fill=0)
    if category:
        draw.text((MARGIN + _width(head, f["number"]) + GAP, y + head_h - _line_h(f["category"])),
                  category, font=f["category"], fill=0)
    y += head_h + GAP
    for text, font in rows:
        draw.text((MARGIN, y), text, font=font, fill=0)
        y += _line_h(font) + GAP
    img.paste(qr, (width - MARGIN - qr.width, MARGIN))  # top-right: the label can be cut short under it
    return img


def _render_across(fields: LabelFields, width: int, base_url: str):
    """Text across the tape (62 mm): bag-sized letters in a column left of the
    code, the label as long as the text needs (at least the code's height)."""
    from PIL import Image, ImageDraw

    qr = qr_image(qr_url(fields, base_url))
    column = width - 2 * MARGIN - 2 * GAP - qr.width
    plan = plan_block(fields, 10_000, scale=1.0, max_line=column)
    f, rows, head_h = plan.fonts, plan.rows, plan.head_h
    height = max(plan.bottom, qr.height + 2 * MARGIN) + MARGIN
    img = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(img)
    head = f"{fields.prefix}{fields.number}"
    y = MARGIN
    draw.text((MARGIN, y), head, font=f["number"], fill=0)
    if fields.category.strip():
        cat = _fit(fields.category, f["category"], width - 2 * MARGIN - _width(head, f["number"]) - GAP)
        draw.text((MARGIN + _width(head, f["number"]) + GAP, y + head_h - _line_h(f["category"])), cat, font=f["category"], fill=0)
    y += head_h + GAP
    for text, font in rows:
        draw.text((MARGIN, y), _fit(text, font, column), font=font, fill=0)
        y += _line_h(font) + GAP
    img.paste(qr, (width - MARGIN - qr.width, height - MARGIN - qr.height))  # bottom-right
    return img


def render_png(template_id: str, fields: LabelFields, base_url: str) -> bytes:
    """The label as a 1-bit PNG. One side is the tape's printable width: the
    height for text along the tape, the width for `across` templates."""
    import io

    template = TEMPLATES[template_id]
    if template_id == "strip":
        img = _render_strip(fields, template.width_px)
    elif template.across:
        img = _render_across(fields, template.width_px, base_url)
    else:
        img = _render_block(fields, template.width_px, base_url)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


# --- unit labels (ADR-041, stage 14.1) ------------------------------------------
#
# A unit's label is its number and a QR code that opens the unit's card. It
# has to fit an 18650 cell (about 57 mm around): on the split 12 mm roll each
# strip gets the code on the left and the number beside it; on 29 mm the
# part's name goes under the number.

UNIT_TEMPLATES = ("strip", "bag")


def unit_qr_url(label: str, base_url: str) -> str:
    """The shortest address that opens the unit: `HTTPS://HOST/U/A5`, all upper
    case, so the QR code uses its alphanumeric mode — version 2 (25 × 25)
    instead of 3 (29 × 29). The hub redirects `/U/<label>` to the unit's card.
    A smaller code bends less around a cell (Piotr, 2026-11-18: the first one
    was too big to read on an 18650)."""
    scheme, _, rest = base_url.partition("://")
    host = rest.split("/", 1)[0]
    return f"{scheme}://{host}/U/{label}".upper()


# Pixels per QR module at 300 dpi: 3 px ≈ 0.25 mm (code ≈ 7.4 mm with its
# margin) on the strip that goes on a cell, 4 px ≈ 0.34 mm on the bag label.
UNIT_QR_BOX = {"strip": 3, "bag": 4}
UNIT_QR_BORDER = 2


def _unit_qr(url: str, box: int):
    import qrcode

    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=box, border=UNIT_QR_BORDER)
    code.add_data(url)
    code.make(fit=True)
    return code.make_image().get_image().convert("1")


def render_unit_png(template_id: str, label: str, part_name: str, base_url: str) -> bytes:
    """A unit's label as a 1-bit PNG (landscape, like the bag labels)."""
    import io

    from PIL import Image, ImageDraw

    if template_id not in UNIT_TEMPLATES:
        raise ValueError(f"Etykieta sztuki: szablon {template_id} nie pasuje (strip albo bag)")
    template = TEMPLATES[template_id]
    height = template.width_px
    url = unit_qr_url(label, base_url)
    if template_id == "strip":
        half = height // 2
        qr = _unit_qr(url, UNIT_QR_BOX["strip"])
        font = _font(min(110, half - 20), bold=True)
        width = MARGIN + qr.width + GAP * 2 + _width(label, font) + MARGIN
        img = Image.new("1", (width, height), 1)
        draw = ImageDraw.Draw(img)
        left, top, _, bottom = font.getbbox(label)
        for y0 in (0, half):
            img.paste(qr, (MARGIN, y0 + (half - qr.height) // 2))
            draw.text((MARGIN + qr.width + GAP * 2 - left, y0 + (half - (bottom + top)) // 2), label, font=font, fill=0)
    else:
        qr = _unit_qr(url, UNIT_QR_BOX["bag"])
        big = _font(150, bold=True)
        small = _font(26)
        name = _fit(part_name.strip(), small, 2 * height)
        text_w = max(_width(label, big), _width(name, small) if name else 0)
        width = MARGIN + qr.width + 2 * GAP + text_w + MARGIN
        img = Image.new("1", (width, height), 1)
        draw = ImageDraw.Draw(img)
        img.paste(qr, (MARGIN, (height - qr.height) // 2))
        x = MARGIN + qr.width + 2 * GAP
        left, top, _, bottom = big.getbbox(label)
        draw.text((x - left, MARGIN - top), label, font=big, fill=0)
        if name:
            draw.text((x, height - MARGIN - _line_h(small)), name, font=small, fill=0)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
