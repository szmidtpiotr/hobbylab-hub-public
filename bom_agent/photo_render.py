"""Grid, markers and the photo number drawn onto a bench camera photo — on the hub.

The bench sends only the clean original (`photos/Z14.jpg?raw=1`) and its
metadata; the hub draws the rest, so a photo looks the same whether the bench
is on (fresh original from the bench) or off (the hub's copy, `camera_photos`).

Port of bench-cam's `render_snapshot()` / `photo_render()`
(`~/bench-cam/bench_cam.py` on the bench PC), same drawing and the same query:

    ?raw=1        the original, byte for byte
    ?scale=0.5    smaller picture (0.05–1)
    ?grid=0       no grid
    ?markers=0    no markers
    ?label=0      no photo number in the corner
    ?cols= &rows= grid size (default: the photo's metadata, else 12 × 8)
"""

from __future__ import annotations

import io
import string
from functools import cache
from pathlib import Path
from typing import Any

COLS, ROWS = 12, 8  # bench-cam's defaults
FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",  # Debian: fonts-dejavu-core
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
)


@cache
def font(size: int) -> Any:
    from PIL import ImageFont

    for path in FONTS:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def col_label(i: int) -> str:
    letters = string.ascii_uppercase
    return letters[i] if i < 26 else letters[i // 26 - 1] + letters[i % 26]


def _int(value: Any, default: int) -> int:
    try:
        return min(max(int(value), 1), 60)
    except (TypeError, ValueError):
        return default


def _scale(value: Any) -> float:
    try:
        scale = float(value)
    except (TypeError, ValueError):
        return 1.0
    return min(max(scale, 0.05), 1.0) if scale == scale else 1.0


def render(
    jpg: bytes,
    grid: bool = True,
    scale: float = 1.0,
    cols: int = COLS,
    rows: int = ROWS,
    markers: list[dict[str, Any]] | None = None,
    label: str | None = None,
) -> bytes:
    """Draw grid, markers and a label onto a JPEG (bench-cam's render_snapshot)."""
    from PIL import Image, ImageDraw

    im = Image.open(io.BytesIO(jpg))
    if scale < 0.999:
        target = (max(1, int(im.width * scale)), max(1, int(im.height * scale)))
        im.draft("RGB", target)  # JPEG decodes straight at 1/2, 1/4… — far less work
        im = im.convert("RGB").resize(target, Image.LANCZOS)
    else:
        im = im.convert("RGB")
    w, h = im.size
    d = ImageDraw.Draw(im)
    if grid:
        lw = max(1, w // 1000)
        f = font(max(12, h // 45))
        for c in range(1, cols):
            x = round(c * w / cols)
            d.line([(x, 0), (x, h)], fill=(255, 255, 0), width=lw)
        for r in range(1, rows):
            y = round(r * h / rows)
            d.line([(0, y), (w, y)], fill=(255, 255, 0), width=lw)
        for c in range(cols):
            for r in range(rows):
                text = f"{col_label(c)}{r + 1}"
                x0 = round(c * w / cols) + lw + 3
                y0 = round(r * h / rows) + lw + 2
                d.rectangle(d.textbbox((x0, y0), text, font=f), fill=(0, 0, 0))
                d.text((x0, y0), text, fill=(255, 255, 0), font=f)
    rr = max(8, h // 60)
    fm = font(max(14, h // 35))
    for m in markers or []:
        try:
            cx, cy = float(m["x"]) * w, float(m["y"]) * h
        except (KeyError, TypeError, ValueError):
            continue
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(255, 0, 255), width=max(2, rr // 3))
        d.text(
            (cx + rr + 4, cy - rr - 4), str(m.get("n", "")), fill=(255, 0, 255), font=fm,
            stroke_width=2, stroke_fill=(0, 0, 0),
        )
    if label:
        fl = font(max(16, h // 22))
        tb = d.textbbox((0, 0), label, font=fl)
        x0, y0 = w - (tb[2] - tb[0]) - 12, h - (tb[3] - tb[1]) - 14
        d.rectangle([x0 - 6, y0 - 4, w - 4, h - 4], fill=(0, 0, 0))
        d.text((x0, y0 - tb[1]), label, fill=(0, 255, 255), font=fl)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


def wants_raw(query: dict[str, str]) -> bool:
    return query.get("raw") == "1"


def photo(pid: str, raw: bytes, meta: dict[str, Any], query: dict[str, str]) -> bytes:
    """`GET photos/Z14.jpg` with bench-cam's query (bench-cam's photo_render)."""
    if wants_raw(query):
        return raw
    markers = meta.get("markers") or []
    return render(
        raw,
        grid=query.get("grid", "1") != "0",
        scale=_scale(query.get("scale", "1")),
        cols=_int(query.get("cols", meta.get("cols")), COLS),
        rows=_int(query.get("rows", meta.get("rows")), ROWS),
        markers=markers if query.get("markers", "1") != "0" and isinstance(markers, list) else [],
        label=pid if query.get("label", "1") != "0" else None,
    )
