"""Rysunek elementu z pomiaru testerem (ADR-023): symbol + numery nóżek + parametry.

Jeden rysownik dla trzech miejsc: okienko pomiaru w Warsztacie (przed „Dołącz”),
karta części w Warsztacie i załącznik w Part-DB. Rysunek powstaje zawsze z danych
— z linijek testera albo z parametrów części w grupie „Pomiar testerem” — więc
nie może się rozjechać z tym, co zapisane. Żadnych plików na dysku.

Dwa źródła danych. Nowe pomiary pochodzą z ic-testera (ADR-026) i są danymi:
rodzaj, nóżki, liczby (`measurement.py`). Stare — z testera LCR-T4 (ADR-023),
format ComponentTester 1.57m (VT100): „BJT PNP”, „123=CBE”, „hFE 298 c”,
dwukońcówkowe „1->|-3”, „1-[]-2-[]-3”, „1-||-3”, oraz „->|- 4” (wiele złączy —
układ scalony). Starych już nie tworzymy, ale części w Part-DB je mają, więc
rysujemy oba.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any

from . import measurement as meas
from .measurement import MEASUREMENT_GROUP

__all__ = ["MEASUREMENT_GROUP", "model_from_lines", "model_from_measurement",
           "model_from_parameters", "render_svg"]

INK = "#17181A"
MUTED = "#4A4E55"
TEAL = "#2E8C86"
VALUE = "#B8432B"
PAPER = "#FFFFFF"
LINE = "#CFCAC2"

LETTERS = {
    "C": "Kolektor", "B": "Baza", "E": "Emiter", "G": "Bramka", "D": "Dren",
    "S": "Źródło", "A": "Anoda", "K": "Katoda", "x": "nieustalony",
}
HINTS = {
    "hFE": "wzmocnienie prądowe", "Vbe": "napięcie baza–emiter",
    "Ic": "prąd kolektora w pomiarze", "Ib": "prąd bazy w pomiarze",
    "Iceo": "prąd upływu C–E", "Cbe": "pojemność baza–emiter",
    "Vf": "napięcie przewodzenia", "C": "pojemność", "I_R": "prąd wsteczny",
    "Vth": "napięcie progowe bramki", "Cgs": "pojemność bramki",
    "Rds": "rezystancja kanału", "Idss": "prąd nasycenia JFET",
    "V_GS(off)": "napięcie odcięcia", "I_l": "prąd upływu", "ESR": "rezystancja szeregowa",
    "Vloss": "strata napięcia", "VT": "napięcie przełączenia", "R": "rezystancja",
    "L": "indukcyjność",
}


# --- model -------------------------------------------------------------------

def model_from_lines(lines: list[str]) -> dict[str, Any]:
    """Linijki testera → rodzaj, tytuł, nóżki, parametry, łańcuch dwukońcówkowy."""
    rows = [str(x).strip() for x in lines if str(x).strip()]
    m: dict[str, Any] = {"kind": "unknown", "title": "", "pins": {}, "params": [],
                         "chain": None, "note": ""}
    if not rows:
        return m
    head = " ".join(rows[:2])
    if re.search(r"No component", head, re.I):
        m.update(kind="none", title="Nie znaleziono elementu")
        return m
    many = re.fullmatch(r"->\|-\s*(\d+)", rows[0])
    if many:
        m.update(kind="many", title=f"{many.group(1)} złącza diodowe — układ scalony?",
                 note="Tester nie rozpoznaje układów scalonych — liczy się nadruk.")
        return m

    pin_line = next((r for r in rows if re.fullmatch(r"\d{3}=\S{3}", r)), None)
    if pin_line:
        nums, letters = pin_line.split("=")
        m["pins"] = dict(zip(nums, letters, strict=True))
    chain_line = next((r for r in rows if re.fullmatch(r"\d-.+-\d", r)), None)
    used = {pin_line, chain_line}

    if rows[0].startswith("BJT"):
        pol = "PNP" if "PNP" in head else "NPN"
        m.update(kind="bjt", pol=pol, title=f"Tranzystor bipolarny {pol}")
    elif "IGBT" in head:
        m.update(kind="igbt", pol="P" if "P-ch" in head else "N", title="Tranzystor IGBT")
    elif "MOS" in head:
        pol = "P" if "P-ch" in head else "N"
        dep = "dep" in head
        m.update(kind="mosfet", pol=pol, dep=dep,
                 title=f"MOSFET z kanałem {pol} ({'zubożany' if dep else 'wzbogacany'})")
    elif "FET" in head:
        pol = "P" if "P-ch" in head else "N"
        m.update(kind="jfet", pol=pol, title=f"JFET z kanałem {pol}")
    elif rows[0].startswith("SCR"):
        m.update(kind="scr", title="Tyrystor")
    elif rows[0].startswith("Triac"):
        m.update(kind="triac", title="Triak")
    elif chain_line:
        m.update(kind="chain", chain=_parse_chain(chain_line))
        m["title"] = _chain_title(m["chain"])
    else:
        m["title"] = rows[0]

    if m["kind"] not in ("chain", "unknown"):
        used.add(rows[0])
        if len(rows) > 1 and rows[1] != pin_line and re.search(r"-ch|enh|dep|NPN|PNP", rows[1]):
            used.add(rows[1])
    bare: list[str] = []
    for row in rows:
        if row in used:
            continue
        name, _, value = row.partition(" ")
        if value and not re.match(r"^[\d.]", name):
            m["params"].append((name, value, ""))
        else:
            bare += row.split()
    if m["chain"]:
        for part, value in zip(m["chain"]["parts"], bare, strict=False):
            part["value"] = value
        named = {"res": "R", "cap": "C", "ind": "L"}
        m["params"] = [
            (named.get(p["type"], p["type"]), p["value"], f"styki {p['a']}–{p['b']}")
            for p in m["chain"]["parts"] if p.get("value")
        ] + m["params"]
    if "x" in m["pins"].values():
        m["note"] = "„x” = styk nieustalony — przy dziwnym typie to zwykle układ scalony."
    return m


def model_from_measurement(measurement: dict[str, Any]) -> dict[str, Any]:
    """Pomiar z kolejki intake'u — nowy (ic-tester) albo stary (linijki)."""
    if meas.is_structured(measurement):
        values = [
            (name, f"{meas.pl_number(number)} {unit}".strip(), "")
            for name, number, unit in meas.quantities(measurement)
        ]
        return _model_ic(str(measurement.get("part")), meas.pin_pairs(measurement), values)
    return model_from_lines([str(x) for x in measurement.get("lines") or []][:20])


def _model_ic(part: str, pins: list[tuple[int, str]],
              values: list[tuple[str, str, str]]) -> dict[str, Any]:
    """Model rysunku z danych ic-testera: rodzaj, (styk, rola), wartości."""
    m: dict[str, Any] = {"kind": "unknown", "title": meas.PARTS.get(part, part),
                         "pins": {}, "params": list(values), "chain": None, "note": ""}
    if part in ("npn", "pnp"):
        m.update(kind="bjt", pol=part.upper(), title=f"Tranzystor bipolarny {part.upper()}",
                 pins={str(n): role for n, role in pins})
    elif part in ("diode", "resistor", "capacitor", "short") and len(pins) == 2:
        if part == "diode":
            role_pin = {role: str(n) for n, role in pins}
            nodes = [role_pin.get("A", "?"), role_pin.get("K", "?")]
        else:
            nodes = [str(n) for n, _ in pins]
        kind = {"diode": "diode", "resistor": "res", "capacitor": "cap"}.get(part, "box")
        main = values[0][1] if values else ""
        m["chain"] = {"nodes": nodes,
                      "parts": [{"type": kind, "a": nodes[0], "b": nodes[1], "value": main}]}
        m["kind"] = "chain"
        if part != "diode":
            m["params"] = [(n, v, f"styki {nodes[0]}–{nodes[1]}") for n, v, _ in values]
    elif part in ("none", "ic"):
        m.update(kind="none", note="Układ scalony? Rozpoznaj go w ic-testerze („Rozpoznaj układ”).")
    return m


def model_from_parameters(params: dict[str, str]) -> dict[str, Any]:
    """Parametry części z grupy „Pomiar testerem” → ten sam model co z danych."""
    if meas.is_structured_parameters(params):
        part = meas.PART_OF_NAME.get(params.get("Typ (tester)", ""), "unknown")
        text = params.get("Wyprowadzenia (tester)", "")
        pins = [(int(n), r) for n, r in re.findall(r"(\d+)=(\w+)", text)]
        if not pins:
            pins = [(int(n), str(i)) for i, n in enumerate(re.findall(r"\d+", text), 1)]
        skip = {"Typ (tester)", "Wyprowadzenia (tester)", "Pomiar (tester)"}
        order = list(HINTS)
        values = sorted(
            ((k, v, "") for k, v in params.items() if k not in skip and v),
            key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order),
        )
        return _model_ic(part, pins, values)
    lines: list[str] = []
    kind = params.get("Typ (tester)", "")
    if kind:
        lines.append(kind)
    pins = params.get("Wyprowadzenia (tester)", "")
    pairs = re.findall(r"(\d)=(\S)", pins)
    if len(pairs) == 3:
        lines.append("".join(n for n, _ in pairs) + "=" + "".join(p for _, p in pairs))
    skip = {"Typ (tester)", "Wyprowadzenia (tester)", "Pomiar (tester)", "Wynik (tester)"}
    if params.get("Wynik (tester)"):
        lines.append(params["Wynik (tester)"])
    # Part-DB oddaje parametry alfabetycznie; tester podaje je w kolejności
    # ważności (hFE przed Vbe przed Cbe) — wracamy do niej.
    order = list(HINTS)
    rest = sorted(
        ((k, v) for k, v in params.items() if k not in skip and v),
        key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order),
    )
    lines += [f"{k} {v}" for k, v in rest]
    return model_from_lines(lines)


def _parse_chain(text: str) -> dict[str, Any]:
    nodes: list[str] = []
    parts: list[dict[str, Any]] = []
    pending: dict[str, Any] | None = None
    for digit, seg in re.findall(r"(\d)|(-[^\d]+-)", text):
        if digit:
            nodes.append(digit)
            if pending:
                pending["b"] = digit
                parts.append(pending)
                pending = None
        else:
            kind = "box"
            if "->|" in seg:
                kind = "diode"
            elif "|<-" in seg:
                kind = "diodeR"
            elif "[]" in seg:
                kind = "res"
            elif "||" in seg:
                kind = "cap"
            elif re.search(r"ww|~|\(\)", seg):
                kind = "ind"
            pending = {"type": kind, "a": nodes[-1] if nodes else "?"}
    return {"nodes": nodes, "parts": parts}


def _chain_title(chain: dict[str, Any]) -> str:
    names = {"diode": "Dioda", "diodeR": "Dioda", "res": "Rezystor",
             "cap": "Kondensator", "ind": "Cewka", "box": "Element"}
    kinds = [names[p["type"]] for p in chain["parts"]]
    if len(kinds) == 1:
        return kinds[0]
    if all(k == "Dioda" for k in kinds):
        return "Dwie diody"
    if all(k == "Rezystor" for k in kinds):
        return "Dwa rezystory (lub potencjometr)"
    return " + ".join(kinds)


# --- rysunek -----------------------------------------------------------------

def _w(x1: float, y1: float, x2: float, y2: float, width: float = 2.4, extra: str = "") -> str:
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK}" '
            f'stroke-width="{width}" stroke-linecap="round" {extra}/>')


def _pin(x: float, y: float, n: str) -> str:
    return (f'<circle cx="{x}" cy="{y}" r="15" fill="{PAPER}" stroke="{TEAL}" stroke-width="2.6"/>'
            f'<text x="{x}" y="{y + 6}" text-anchor="middle" font-size="17" font-weight="700" '
            f'fill="{INK}">{escape(n)}</text>')


def _label(x: float, y: float, text: str, size: int = 15, color: str = MUTED,
           anchor: str = "start", weight: int = 500) -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" '
            f'text-anchor="{anchor}">{escape(text)}</text>')


def _three(m: dict[str, Any]) -> str:
    roles = {"bjt": "BCE", "igbt": "GCE", "mosfet": "GDS", "jfet": "GDS", "scr": "GAK"}
    left, top, bottom = roles.get(m["kind"], "".join(m["pins"].values()) or "???")
    pin_of = {letter: num for num, letter in m["pins"].items()}
    out = []
    if m["kind"] in ("bjt", "igbt"):
        out.append(f'<circle cx="230" cy="190" r="70" fill="none" stroke="{INK}" stroke-width="2.4"/>')
        out += [_w(105, 190, 205, 190), _w(205, 148, 205, 232, 6),
                _w(205, 168, 258, 128), _w(258, 128, 258, 82),
                _w(205, 212, 258, 252), _w(258, 252, 258, 300)]
        if m.get("pol") in ("PNP", "P"):
            out.append(f'<polygon points="211,216 229,214 222,230" fill="{INK}"/>')
        else:
            out.append(f'<polygon points="258,252 238,250 248,235" fill="{INK}"/>')
    elif m["kind"] in ("mosfet", "jfet"):
        gy = 190 if m["kind"] == "jfet" else 218
        dash = ' stroke-dasharray="15 9"' if m["kind"] == "mosfet" and not m.get("dep") else ""
        out.append(f'<circle cx="230" cy="190" r="70" fill="none" stroke="{INK}" stroke-width="2.4"/>')
        out += [_w(105, gy, 194, gy), _w(210, 150, 210, 230, 6, dash),
                _w(210, 160, 258, 160), _w(258, 160, 258, 82),
                _w(210, 220, 258, 220), _w(258, 220, 258, 300)]
        if m["kind"] == "mosfet":
            out += [_w(194, 155, 194, 225), _w(210, 190, 258, 190), _w(258, 190, 258, 220)]
        tip = "212,190 228,182 228,198" if m.get("pol") == "N" else "246,190 230,182 230,198"
        out.append(f'<polygon points="{tip}" fill="{INK}"/>')
    elif m["kind"] in ("scr", "triac"):
        out += [_w(258, 82, 258, 160), _w(222, 210, 294, 210), _w(258, 210, 258, 300),
                _w(105, 240, 236, 240), _w(236, 240, 248, 212)]
        out.append(f'<polygon points="222,160 294,160 258,210" fill="none" stroke="{INK}" stroke-width="2.4"/>')
    else:
        out.append(f'<rect x="190" y="140" width="110" height="100" rx="8" fill="none" stroke="{INK}" stroke-width="2.4"/>')
        out += [_w(105, 190, 190, 190), _w(258, 82, 258, 140), _w(258, 240, 258, 300)]
    out += [_pin(88, 190, pin_of.get(left, "?")), _label(70, 166, left),
            _pin(258, 64, pin_of.get(top, "?")), _label(282, 70, top),
            _pin(258, 318, pin_of.get(bottom, "?")), _label(282, 324, bottom)]
    return "".join(out)


def _chain(chain: dict[str, Any]) -> str:
    nodes = chain["nodes"]
    if len(nodes) < 2:
        return ""
    x0, x1, y = 60, 400, 190
    step = (x1 - x0) / (len(nodes) - 1)
    out = []
    for i, p in enumerate(chain["parts"]):
        xa = x0 + i * step
        xb = xa + step
        xm = (xa + xb) / 2
        out += [_w(xa + 15, y, xm - 26, y), _w(xm + 26, y, xb - 15, y)]
        if p["type"] == "res":
            out.append(f'<rect x="{xm - 26}" y="{y - 12}" width="52" height="24" rx="2" fill="none" stroke="{INK}" stroke-width="2.4"/>')
        elif p["type"] == "cap":
            out += [_w(xm - 26, y, xm - 7, y), _w(xm + 7, y, xm + 26, y),
                    _w(xm - 7, y - 28, xm - 7, y + 28, 4.5), _w(xm + 7, y - 28, xm + 7, y + 28, 4.5)]
        elif p["type"] in ("diode", "diodeR"):
            d = 1 if p["type"] == "diode" else -1
            out += [_w(xm - 26, y, xm + 26, y),
                    f'<polygon points="{xm - 16 * d},{y - 18} {xm - 16 * d},{y + 18} {xm + 14 * d},{y}" fill="{INK}"/>',
                    _w(xm + 14 * d, y - 19, xm + 14 * d, y + 19, 4)]
            a, k = ("A", "K") if d == 1 else ("K", "A")
            out += [_label(xa, y - 34, a, anchor="middle"), _label(xb, y - 34, k, anchor="middle")]
        elif p["type"] == "ind":
            arcs = " ".join("a6.5 8 0 0 1 13 0" for _ in range(4))
            out.append(f'<path d="M{xm - 26} {y} {arcs}" fill="none" stroke="{INK}" stroke-width="2.4"/>')
        else:
            out.append(f'<rect x="{xm - 26}" y="{y - 18}" width="52" height="36" rx="6" fill="none" stroke="{INK}" stroke-width="2.4"/>')
        if p.get("value"):
            out.append(_label(xm, y + 58, p["value"], 16, VALUE, "middle", 600))
    out += [_pin(x0 + i * step, y, n) for i, n in enumerate(nodes)]
    return "".join(out)


def render_svg(m: dict[str, Any], footer: str = "") -> str:
    """Rysunek 860×400: symbol po lewej, nazwa, nóżki i parametry po prawej."""
    if m["kind"] in ("bjt", "igbt", "mosfet", "jfet", "scr", "triac") or (
        m["kind"] == "unknown" and m["pins"]
    ):
        symbol = _three(m)
    elif m["kind"] == "chain":
        symbol = _chain(m["chain"])
    else:
        text = "Tester nic nie widzi" if m["kind"] == "none" else "Brak symbolu — układ scalony?"
        symbol = _label(230, 196, text, 18, MUTED, "middle")

    title = m["title"] or "Pomiar testerem"
    size = 24 if len(title) <= 24 else 19 if len(title) <= 31 else 16
    right = [_label(470, 58, title, size, INK, weight=700)]
    y = 98
    for num in sorted(m["pins"]):
        letter = m["pins"][num]
        right.append(_pin(484, y - 6, num))
        right.append(_label(510, y, f"{LETTERS.get(letter, letter)} ({letter})", 17, INK))
        y += 38
    if m["pins"]:
        y += 6
    for name, value, label in m["params"][:7]:
        hint = label or HINTS.get(name, "")
        right.append(_label(470, y, name, 17, INK, weight=600))
        right.append(_label(838, y, value, 17, VALUE, "end", 600))
        if hint:
            right.append(_label(470, y + 18, hint, 13, MUTED))
        right.append(f'<line x1="470" y1="{y + 28}" x2="838" y2="{y + 28}" stroke="{LINE}" stroke-width="1"/>')
        y += 44
    if m.get("note"):
        right.append(_label(470, y + 6, m["note"], 13, MUTED))
        y += 24
    height = max(400, y + 30)
    foot = _label(30, height - 14, footer, 12, MUTED) if footer else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 {height}" '
        f'width="860" height="{height}" '
        'font-family="Inter, Segoe UI, Helvetica, Arial, sans-serif">'
        f'<rect width="860" height="{height}" rx="14" fill="{PAPER}"/>'
        '<rect x="20" y="20" width="420" height="340" rx="10" fill="#F3F1EC"/>'
        f"{symbol}{''.join(right)}{foot}</svg>"
    )
