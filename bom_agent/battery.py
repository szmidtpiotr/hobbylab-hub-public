"""Capacity test results from the bench's battery driver (stage 14.2, ADR-041).

The driver (hobbylab-bench `drivers/battery.py`) runs the test on the DL24 and
sends one result: the run (unit, current, cut-off, start voltage, why it
ended, the load's counters) and the CSV it logged every 5 s. This turns it
into a unit measurement: values in the shape `units.param` makes, the CSV as
a data file and a chart drawn here (Pillow — the hub has no plotting library).

Pure apart from Pillow: no HTTP, no database.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from .units import param

OUTCOMES = ("cutoff", "time_limit", "user_stop", "removed", "protection", "unknown", "source_off")


class ResultError(ValueError):
    pass


def curve(csv_bytes: bytes) -> list[tuple[int, int]]:
    """(mAh, mV) points while the load was on."""
    out = []
    for row in csv.DictReader(io.StringIO(csv_bytes.decode("utf-8", "replace"))):
        try:
            if int(row.get("on") or 0) != 1:
                continue
            out.append((int(row["mAh"]), int(row["mV"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def params_of(run: dict[str, Any]) -> list[dict[str, Any]]:
    result = run.get("result") or {}
    out = [param("run_id", "run", None, "")]
    out[0]["text"] = str(run.get("id") or "")
    if result.get("mah") is not None:
        out.append(param("capacity_mah", "Pojemność", float(result["mah"]), "mAh"))
    if result.get("wh") is not None:
        out.append(param("energy_wh", "Energia", float(result["wh"]), "Wh", 2))
    if result.get("duration_s") is not None:
        out.append(param("duration_min", "Czas", round(result["duration_s"] / 60), "min"))
    out.append(param("current_a", "Prąd", float(run["current_a"]), "A", 2))
    out.append(param("cutoff_v", "Odcięcie", float(run["cutoff_v"]), "V", 2))
    if run.get("start_mv") is not None:
        out.append(param("start_v", "Napięcie startowe", run["start_mv"] / 1000, "V", 3))
    if result.get("max_temp"):
        out.append(param("temp_max_c", "Temperatura DL24 (najwyższa)", float(result["max_temp"]), "°C"))
    return out


def check(run: dict[str, Any]) -> None:
    for key in ("id", "unit_id", "current_a", "cutoff_v", "outcome"):
        if run.get(key) in (None, ""):
            raise ResultError(f"brak pola {key}")
    if run["outcome"] not in OUTCOMES:
        raise ResultError(f"nieznany powód końca: {run['outcome']}")


NOTES = {
    "cutoff": "",
    "time_limit": "Test przerwał limit czasu DL24 — to nie jest pojemność ogniwa.",
    "user_stop": "Test zatrzymany ręcznie — to nie jest pojemność ogniwa.",
    "removed": "Ogniwo wyjęte albo zerwany styk w trakcie testu.",
    "protection": "Test przerwało zabezpieczenie DL24 (temperatura albo prąd).",
    "unknown": "Obciążenie wyłączyło się przed progiem odcięcia, przyczyna nieznana — to nie jest pojemność ogniwa.",
    "source_off": "Powerbank wyłączył się sam — tyle oddał.",
}


def note_of(run: dict[str, Any]) -> str:
    return NOTES.get(run["outcome"], "")


# --- chart -------------------------------------------------------------------------

W, H = 1000, 560
LEFT, RIGHT, TOP, BOTTOM = 80, 30, 50, 60


def _nice_step(span: float, ticks: int) -> float:
    raw = span / max(1, ticks)
    for step in (1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000):
        if step >= raw:
            return step
    return raw


def chart_png(points: list[tuple[int, int]], title: str, cutoff_v: float, *,
              x_label: str = "Pojemność oddana [mAh]", line_label: str = "odcięcie") -> bytes:
    """Voltage under load over the capacity given out (or over the current, for
    a charger), the cut-off / lower limit as a dashed line."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
        bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 17)
    except OSError:
        font = bold = ImageFont.load_default()
    max_mah = max([p[0] for p in points] + [100])
    volts = [p[1] / 1000 for p in points] or [cutoff_v, cutoff_v + 1]
    v_lo = min(min(volts), cutoff_v) - 0.1
    v_hi = max(volts) + 0.1
    x_step = _nice_step(max_mah, 8)
    x_hi = x_step * (int(max_mah / x_step) + 1)
    v_step = 0.2 if v_hi - v_lo <= 2 else 0.5 if v_hi - v_lo <= 6 else 1.0
    v_lo = v_step * int(v_lo / v_step)

    def xy(mah: float, v: float) -> tuple[float, float]:
        return (LEFT + (W - LEFT - RIGHT) * mah / x_hi,
                H - BOTTOM - (H - TOP - BOTTOM) * (v - v_lo) / (v_hi - v_lo))

    grid = (225, 225, 225)
    tick = 0.0
    while tick <= x_hi + 1e-9:
        x, _ = xy(tick, v_lo)
        draw.line([(x, TOP), (x, H - BOTTOM)], fill=grid)
        draw.text((x, H - BOTTOM + 8), f"{tick:g}", fill="black", font=font, anchor="mt")
        tick += x_step
    v = v_lo
    while v <= v_hi + 1e-9:
        _, y = xy(0, v)
        draw.line([(LEFT, y), (W - RIGHT, y)], fill=grid)
        draw.text((LEFT - 8, y), f"{v:.1f}", fill="black", font=font, anchor="rm")
        v += v_step
    draw.rectangle([LEFT, TOP, W - RIGHT, H - BOTTOM], outline="black")
    # cut-off
    _, yc = xy(0, cutoff_v)
    x = LEFT
    while x < W - RIGHT:
        draw.line([(x, yc), (min(x + 8, W - RIGHT), yc)], fill=(200, 40, 40), width=1)
        x += 14
    draw.text((LEFT + 10, yc - 4), f"{line_label} {cutoff_v:.2f} V".replace(".", ","), fill=(200, 40, 40), font=font, anchor="lb")
    if len(points) >= 2:
        draw.line([xy(m, mv / 1000) for m, mv in points], fill=(40, 100, 190), width=3)
    draw.text((W / 2, 18), title, fill="black", font=bold, anchor="mt")
    draw.text((W / 2, H - 18), x_label, fill="black", font=font, anchor="mb")
    label = Image.new("RGB", (250, 22), "white")
    ImageDraw.Draw(label).text((125, 11), "Napięcie pod obciążeniem [V]", fill="black", font=font, anchor="mm")
    img.paste(label.rotate(90, expand=True), (8, TOP + (H - TOP - BOTTOM) // 2 - 125))
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def title_of(run: dict[str, Any]) -> str:
    try:
        day = datetime.fromisoformat(run["started_at"]).date().isoformat()
    except (KeyError, ValueError):
        day = ""
    return f"{run.get('unit_label') or 'Sztuka'} — rozładowanie {run['current_a']:g} A, {day}".replace(".", ",", 1)
