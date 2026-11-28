"""A photo of a whole box with compartments, cut per compartment (P8.11).

The person says "this photo is the whole box M19" and drags the four corners
of the box's grid over the photo. The hub cuts the main shot into one crop per
compartment by a perspective (homography) mapping of the grid's unit square
onto the quadrilateral of the corners, and the assistant makes one proposal
per non-empty compartment with that compartment as its place.

Design and API: docs/zdjecie-pudelka-hub2.md.

Crops are not files: like `crop=` (#72) they are recomputed on request from
the photo and a few numbers in the address (`g` = grid and cell rectangle,
`q` = corners, `v` = the shot's file name), so an address never changes its
picture when the corners or the box are edited later.

Corners are fractions (0..1) of the shot after its EXIF rotation, in the order
1 = top-left of compartment 01, 2 = top-right, 3 = bottom-right, 4 =
bottom-left — clockwise on the photo, so the box may lie at any angle.
"""

from __future__ import annotations

import io
import json
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .. import box_layout
from ..box_layout import Cell, compartment_name

Point = tuple[float, float]
Corners = tuple[Point, Point, Point, Point]

DEFAULT_CORNERS: Corners = ((0.05, 0.05), (0.95, 0.05), (0.95, 0.95), (0.05, 0.95))
# Things lying against a wall are not cut off; 4% of the compartment each side.
MARGIN = 0.04
# The assistant's batch: a 3x5 box at 800 px a crop is ~13k tokens in all.
AGENT_EDGE = 800
ZOOM_EDGE = 1568
SHEET_EDGE = 1200
CROP_EDGES = frozenset({160, 480, 800, 1024, 1568})
CORNER_SLACK = 0.05
MIN_AREA = 0.01
QUALITY = 85


class WholeBoxError(ValueError):
    """The whole-box mode cannot be set or read; the message is for the person."""


# --- geometry ---------------------------------------------------------------------


def check_corners(raw: Any) -> Corners:
    """Four [x, y] points, a convex clockwise quadrilateral inside the frame."""
    try:
        pts = [(float(p[0]), float(p[1])) for p in raw]
    except (TypeError, ValueError, IndexError, KeyError) as exc:
        raise WholeBoxError("Rogi: cztery punkty [x, y] w ułamkach zdjęcia.") from exc
    if len(pts) != 4 or not all(math.isfinite(v) for p in pts for v in p):
        raise WholeBoxError("Rogi: cztery punkty [x, y] w ułamkach zdjęcia.")
    lo, hi = -CORNER_SLACK, 1 + CORNER_SLACK
    if any(not (lo <= v <= hi) for p in pts for v in p):
        raise WholeBoxError("Róg wychodzi poza zdjęcie.")
    turns = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        turns.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    if not all(t > 0 for t in turns):
        raise WholeBoxError(
            "Rogi są zamienione albo pudełko jest wklęsłe: róg 1 to lewy górny róg "
            "przegródki 01, dalej zgodnie z ruchem wskazówek zegara."
        )
    area = 0.5 * abs(sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1]
                         for i in range(4)))
    if area < MIN_AREA:
        raise WholeBoxError("Pudełko na zdjęciu jest za małe — rogi prawie się stykają.")
    return tuple((round(x, 5), round(y, 5)) for x, y in pts)  # type: ignore[return-value]


def square_to_quad(corners: Corners) -> tuple[float, ...]:
    """Homography of the unit square onto the quad (Heckbert): (a..h) with
    x = (a u + b v + c) / (g u + h v + 1), y = (d u + e v + f) / (g u + h v + 1).
    The UI draws the grid with the same formula (docs, section 5)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = corners
    dx1, dx2, dy1, dy2 = x1 - x2, x3 - x2, y1 - y2, y3 - y2
    sx, sy = x0 - x1 + x2 - x3, y0 - y1 + y2 - y3
    den = dx1 * dy2 - dx2 * dy1
    g = (sx * dy2 - dx2 * sy) / den
    h = (dx1 * sy - sx * dy1) / den
    return (x1 - x0 + g * x1, x3 - x0 + h * x3, x0, y1 - y0 + g * y1, y3 - y0 + h * y3, y0, g, h)


def map_point(coef: tuple[float, ...], u: float, v: float) -> Point:
    a, b, c, d, e, f, g, h = coef
    w = g * u + h * v + 1
    return ((a * u + b * v + c) / w, (d * u + e * v + f) / w)


def cell_rect(rows: int, cols: int, cell: Cell, margin: float = MARGIN) -> tuple[float, float, float, float]:
    """The cell in grid units (u0, v0, u1, v1), widened by the margin, inside the grid."""
    du, dv = cell.w / cols, cell.h / rows
    u0, v0 = cell.c / cols - margin * du, cell.r / rows - margin * dv
    u1, v1 = (cell.c + cell.w) / cols + margin * du, (cell.r + cell.h) / rows + margin * dv
    return max(0.0, u0), max(0.0, v0), min(1.0, u1), min(1.0, v1)


def cell_quad(corners: Corners, rows: int, cols: int, cell: Cell) -> list[list[float]]:
    """The cell's own outline (no margin) on the photo, in fractions — for the UI."""
    coef = square_to_quad(corners)
    u0, v0 = cell.c / cols, cell.r / rows
    u1, v1 = (cell.c + cell.w) / cols, (cell.r + cell.h) / rows
    return [[round(x, 4), round(y, 4)] for x, y in
            (map_point(coef, u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))]


# --- address parameters ---------------------------------------------------------------


def q_param(corners: Corners) -> str:
    return ",".join(f"{v:.4f}".rstrip("0").rstrip(".") or "0" for p in corners for v in p)


def parse_q(raw: str) -> Corners:
    try:
        values = [float(v) for v in str(raw or "").split(",")]
    except ValueError as exc:
        raise WholeBoxError("q: osiem liczb (rogi).") from exc
    if len(values) != 8:
        raise WholeBoxError("q: osiem liczb (rogi).")
    return check_corners([values[i:i + 2] for i in range(0, 8, 2)])


def g_param(rows: int, cols: int, cell: Cell) -> str:
    return f"{rows},{cols},{cell.r},{cell.c},{cell.h},{cell.w}"


def parse_g(raw: str) -> tuple[int, int, Cell]:
    try:
        rows, cols, r, c, h, w = (int(v) for v in str(raw or "").split(","))
    except ValueError as exc:
        raise WholeBoxError("g: sześć liczb całkowitych (siatka i przegródka).") from exc
    if not (1 <= rows <= box_layout.MAX_SIDE and 1 <= cols <= box_layout.MAX_SIDE):
        raise WholeBoxError("g: zła siatka.")
    if r < 0 or c < 0 or h < 1 or w < 1 or r + h > rows or c + w > cols:
        raise WholeBoxError("g: przegródka poza siatką.")
    return rows, cols, Cell(r, c, h, w)


# --- cutting --------------------------------------------------------------------------


def open_upright(path: Path | str) -> Image.Image:
    """The shot as the assistant and the UI see it: EXIF-rotated, RGB."""
    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw)
        image = image.convert("RGB") if image.mode != "RGB" else image.copy()
    return image


def warp(image: Image.Image, corners: Corners, rect: tuple[float, float, float, float],
         max_edge: int) -> Image.Image:
    """The grid rectangle `rect` (u0, v0, u1, v1) of the quad, rectified."""
    width, height = image.size
    coef = square_to_quad(corners)
    u0, v0, u1, v1 = rect
    px = [(x * width, y * height) for x, y in
          (map_point(coef, u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))]
    out_w = (math.dist(px[0], px[1]) + math.dist(px[3], px[2])) / 2
    out_h = (math.dist(px[0], px[3]) + math.dist(px[1], px[2])) / 2
    scale = min(1.0, max_edge / max(out_w, out_h, 1))
    out_w, out_h = max(16, round(out_w * scale)), max(16, round(out_h * scale))
    a, b, c, d, e, f, g, h = coef
    su, sv = (u1 - u0) / out_w, (v1 - v0) / out_h
    # output pixel (X, Y) -> grid (u0 + su X, v0 + sv Y) -> photo pixel
    den = g * u0 + h * v0 + 1
    data = (
        width * a * su / den, width * b * sv / den, width * (a * u0 + b * v0 + c) / den,
        height * d * su / den, height * e * sv / den, height * (d * u0 + e * v0 + f) / den,
        g * su / den, h * sv / den,
    )
    return image.transform((out_w, out_h), Image.PERSPECTIVE, data, Image.BICUBIC)


def jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=QUALITY, optimize=True)
    return buffer.getvalue()


def cut(image: Image.Image, corners: Corners, rows: int, cols: int, cell: Cell,
        max_edge: int = AGENT_EDGE) -> Image.Image:
    return warp(image, corners, cell_rect(rows, cols, cell), max_edge)


def sheet(image: Image.Image, corners: Corners, rows: int, cols: int, cells: list[Cell],
          max_edge: int = SHEET_EDGE) -> Image.Image:
    """The whole box rectified, with the compartments outlined and numbered:
    the preview of the cut the person checks before "Recognize"."""
    out = warp(image, corners, (0.0, 0.0, 1.0, 1.0), max_edge)
    draw = ImageDraw.Draw(out)
    width, height = out.size
    size = max(12, round(min(width / cols, height / rows) / 5))
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover — Pillow < 10.1
        font = ImageFont.load_default()
    line = max(2, size // 6)
    for cell in cells:
        box = (cell.c * width / cols, cell.r * height / rows,
               (cell.c + cell.w) * width / cols, (cell.r + cell.h) * height / rows)
        draw.rectangle(box, outline=(255, 214, 0), width=line)
        label = compartment_name(cell.number(cols))
        x, y = box[0] + line + 2, box[1] + line + 2
        left, top, right, bottom = draw.textbbox((x, y), label, font=font)
        draw.rectangle((left - 3, top - 3, right + 3, bottom + 3), fill=(0, 0, 0))
        draw.text((x, y), label, fill=(255, 214, 0), font=font)
    return out


# --- the item's state -----------------------------------------------------------------


@dataclass
class Compartment:
    n: int
    cell: Cell
    code: str
    location_id: int | None


@dataclass
class State:
    """The whole-box mode of one queue item, resolved against the live box."""

    stored: dict[str, Any] | None
    active: bool = False
    problem: str = ""
    box: Any = None  # store Location
    rows: int = 0
    cols: int = 0
    compartments: list[Compartment] = field(default_factory=list)
    corners: Corners = DEFAULT_CORNERS
    corners_set: bool = False
    shot_path: Path | None = None
    shot_version: str = ""

    def compartment(self, n: int) -> Compartment | None:
        return next((c for c in self.compartments if c.n == n), None)

    @property
    def box_code(self) -> str:
        if self.box is None:
            return ""
        return self.box.code

    def crop_url(self, item_id: int, comp: Compartment, corners: Corners | None = None) -> str:
        return (f"/api/intake/{item_id}/box/crop?g={g_param(self.rows, self.cols, comp.cell)}"
                f"&q={q_param(corners or self.corners)}&v={self.shot_version}")

    def sheet_url(self, item_id: int) -> str:
        return f"/api/intake/{item_id}/box/sheet?q={q_param(self.corners)}&v={self.shot_version}"

    def as_dict(self, item_id: int, *, locked: str = "", photo_url: str = "") -> dict[str, Any]:
        box = None
        if self.box is not None:
            box = {"id": self.box.id, "code": self.box.code, "name": self.box.name}
        out: dict[str, Any] = {
            "active": self.active, "problem": self.problem, "locked": locked, "box": box,
            "rows": self.rows, "cols": self.cols,
            "corners": [list(p) for p in self.corners], "corners_set": self.corners_set,
            "photo_url": photo_url, "sheet_url": "", "cells": [],
        }
        if self.active:
            out["sheet_url"] = self.sheet_url(item_id)
            out["cells"] = [
                {"n": comp.n, "r": comp.cell.r, "c": comp.cell.c, "h": comp.cell.h, "w": comp.cell.w,
                 "code": comp.code, "location_id": comp.location_id,
                 "quad": cell_quad(self.corners, self.rows, self.cols, comp.cell),
                 "crop_url": self.crop_url(item_id, comp)}
                for comp in self.compartments
            ]
        return out


def grid_of(box: Any) -> tuple[int, int, list[Cell]] | None:
    """The box's compartments, or None when it has no grid (no layout, 1x1)."""
    raw = getattr(box, "layout", "") or ""
    if not raw:
        return None
    try:
        layout = json.loads(raw)
        rows, cols, cells = box_layout.parse(layout.get("rows"), layout.get("cols"), layout.get("cells"))
    except (ValueError, TypeError, AttributeError):
        return None
    return (rows, cols, cells) if len(cells) > 1 else None


def find_box(locations: list[Any], wanted: Any) -> Any:
    """A box by id or code/name ("M19")."""
    text = str(wanted if wanted is not None else "").strip()
    if not text:
        return None
    if text.isdigit():
        found = next((loc for loc in locations if loc.id == int(text)), None)
        if found is not None:
            return found
    from ..locations import match_location

    return match_location(locations, text)


def resolve(item: Any, locations: list[Any], stored: dict[str, Any] | None = None) -> State:
    """Resolve the item's whole-box mode (or `stored`, a candidate) against the live box."""
    stored = stored if stored is not None else item.whole_box
    state = State(stored=stored)
    if not stored:
        return state
    frames = item.frames
    if frames:
        state.shot_path = Path(frames[0].payload_path)
        state.shot_version = frames[0].version
    box = next((loc for loc in locations if loc.id == stored.get("box_id")), None)
    state.box = box
    if box is None:
        state.problem = "Pudełka z tego zdjęcia nie ma już w magazynie."
        return state
    grid = grid_of(box)
    if grid is None:
        state.problem = (f"Pudełko {box.code} nie ma siatki przegródek — ustaw ją w kreatorze "
                         "pudełek albo dodaj zdjęcie jako zwykłe.")
        return state
    state.rows, state.cols, cells = grid
    kids = {loc.name: loc for loc in locations if loc.parent_id == box.id}
    for cell in cells:
        n = cell.number(state.cols)
        kid = kids.get(compartment_name(n))
        state.compartments.append(Compartment(
            n=n, cell=cell, code=kid.code if kid else f"{box.code}/{compartment_name(n)}",
            location_id=kid.id if kid else None))
    corners = stored.get("corners")
    same_shot = stored.get("shot") in ("", None, state.shot_version)
    if corners and same_shot:
        try:
            state.corners = check_corners(corners)
            state.corners_set = bool(stored.get("corners_set"))
        except WholeBoxError:
            state.corners, state.corners_set = DEFAULT_CORNERS, False
    if not frames or state.shot_path is None or not state.shot_path.is_file():
        state.problem = "Zdjęcia głównego nie ma na dysku serwera."
        return state
    state.active = True
    return state


def stored_value(box_id: int, corners: Corners | None, shot_version: str) -> dict[str, Any]:
    return {
        "box_id": box_id,
        "corners": [list(p) for p in (corners or DEFAULT_CORNERS)],
        "corners_set": corners is not None,
        "shot": shot_version,
        "set_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def summary(item: Any, locations: list[Any]) -> dict[str, Any] | None:
    """What a queue listing needs for the "whole box M19" badge."""
    if not item.whole_box:
        return None
    box = next((loc for loc in locations if loc.id == item.whole_box.get("box_id")), None)
    return {"box_id": item.whole_box.get("box_id"), "box_code": box.code if box else "",
            "corners_set": bool(item.whole_box.get("corners_set"))}


async def lock_reason(item: Any, proposals: Any) -> str:
    """Why the mode may not be changed now — '' when it may (docs, section 3)."""
    if item.status != "pending":
        return f"Pozycja {item.label or item.id} jest już zamknięta — pudełka się tu nie zmienia."
    if item.recognize_requested_at:
        waiting = await proposals.list(item_id=item.id, status="pending")
        if not waiting:
            return "Rozpoznanie jest zlecone — najpierw je wycofaj, potem popraw pudełko."
    return ""


def refusal_for(item: Any) -> str:
    """Why this item can never be a whole-box photo — '' when it can."""
    if item.kind != "photo" or not item.frames:
        return "Całe pudełko da się ustawić tylko przy zdjęciu."
    if item.recovery:
        return "Sztuka z odzysku leży w przegródce tymczasowej — to nie jest zdjęcie pudełka."
    return ""


# --- the assistant's side -----------------------------------------------------------------

RULES = (
    "   ZDJĘCIE CAŁEGO PUDEŁKA (P8.11): pod zdjęciem całym dostajesz po jednym wycinku na "
    "przegródkę. Zasady:\n"
    "   · JEDNO wywołanie intake_propose dla całego pudełka: parts=[po jednym wpisie na każdą "
    "NIEPUSTĄ przegródkę], każdy z `cell` = numer przegródki. Pusta przegródka = brak wpisu.\n"
    "   · `location` i `crop` nie podawaj — miejscem karty jest kod przegródki, serwer go wpisze.\n"
    "   · Nazwa na poziomie rodziny („Rezystory THT”, „Kondensatory elektrolityczne”, „Diody LED "
    "5 mm”); konkretne oznaczenie tylko wtedy, gdy jest wyraźnie czytelne.\n"
    "   · Ilość z grubsza: `bucket` (mało/sporo/dużo) albo `amount` jako szacunek — serwer zapisze "
    "ją jako „około”. Wysokości, dokładnych ilości i danych elektrycznych NIE podawaj — zostają "
    "dla człowieka (liczenie w kupce z góry jest niewiarygodne).\n"
    "   · Przegródka mieszana = JEDNA karta z needs_review=true i rodzajami w `note` "
    "(„mieszane: rezystory THT, diody 1N4148”).\n"
    "   · Nieczytelny wycinek: intake_zoom(item_id, cell=N) daje go w pełnej rozdzielczości."
)


def prepare_parts(state: State, parts: list[dict]) -> tuple[list[dict], str]:
    """The model's parts for a whole-box item: every one names its compartment
    (`cell`), once; the place and the "about" quantity are the server's.
    Returns (parts, refusal) — a refusal refuses the whole call."""
    valid = [comp.n for comp in state.compartments]
    seen: set[int] = set()
    out: list[dict] = []
    for raw in parts:
        name = str((raw or {}).get("name") or "?")
        try:
            n = int(raw.get("cell"))
        except (TypeError, ValueError, AttributeError):
            return [], (f"„{name}” nie ma `cell` — przy zdjęciu całego pudełka {state.box_code} każda "
                        f"część to jedna przegródka. Numery przegródek: {', '.join(map(str, valid))}.")
        if n not in valid:
            return [], (f"Przegródki {n} nie ma w pudełku {state.box_code}. Numery: "
                        f"{', '.join(map(str, valid))}.")
        if n in seen:
            return [], (f"Przegródka {n} ma dwie karty — jedna karta na przegródkę; przegródka "
                        "mieszana to jedna karta z needs_review i rodzajami w `note`.")
        seen.add(n)
        clean = {k: v for k, v in raw.items() if k not in ("crop", "shot", "location")}
        clean["cell"] = n
        clean["instock_unknown"] = True
        out.append(clean)
    return out, ""
