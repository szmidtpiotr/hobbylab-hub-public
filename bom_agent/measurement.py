"""Pomiar elementu z ic-testera (ADR-026): jeden format, trzy widoki.

Ten sam słownik opisuje pomiar w kolejce intake'u (`measurement_json`), w opisie
dla agenta (`summary`) i w parametrach części w Part-DB (`parameters`). Rysunek
(`schematic.py`) też powstaje stąd, więc żaden z widoków nie może się rozjechać
z pozostałymi.

Wynik ic-testera (`POST /api/component`) to dane, nie tekst: rodzaj (`part`),
nóżki podstawki (`pins`, np. `{"B": 2, "C": 1, "E": 3}`) i liczby w jednostkach
podstawowych (`hfe`, `vbe_mv`, `r_ohm`, `c_f`, …). Starsze pomiary z testera
LCR-T4 (ADR-023) zapisywały linijki tekstu (`lines`) — te nadal czytamy, ale
nowych w tym formacie już nie przyjmujemy.

Moduł jest czysty: żadnego HTTP ani bazy, sama zamiana danych.
"""

from __future__ import annotations

import math
import time
from datetime import UTC, datetime
from typing import Any

SOURCE = "ic-tester"
MEASUREMENT_GROUP = "Pomiar testerem"

# Rodzaj elementu → nazwa dla człowieka. Ta nazwa trafia do parametru
# „Typ (tester)”, więc z niej odczytujemy rodzaj z powrotem przy rysunku.
PARTS = {
    "npn": "Tranzystor NPN",
    "pnp": "Tranzystor PNP",
    "diode": "Dioda",
    "resistor": "Rezystor",
    "capacitor": "Kondensator",
    "short": "Zwarcie",
    "none": "Nic nie znaleziono",
    "ic": "Układ scalony",
}
PART_OF_NAME = {name: part for part, name in PARTS.items()}

# Pola wyniku, które coś znaczą dla części. Reszta odpowiedzi ic-testera
# (czas trwania, język, urządzenie) jest jego sprawą.
VALUE_FIELDS = (
    "hfe",
    "vbe_mv",
    "ic_ma",
    "ib_ua",
    "diode_mv",
    "vf_mv",
    "r_ohm",
    "c_f",
    "vcc_mv",
)

# ic-tester zwraca `part=none`, gdy na stykach 1–3 nic nie przewodzi —
# w tym dla układu scalonego, którego pomiar elementu nie rozpozna.
# ic-tester (od 0.13.4) sprawdza, czy styki 1–3 łączą się z innymi nóżkami
# gniazda — wtedy w podstawce jest układ scalony, a nie pojedynczy element.
IC_HINT = (
    "W podstawce jest układ scalony (styki 1–3 łączą się z innymi nóżkami "
    "gniazda). Rozpoznaj go w ic-testerze funkcją „Rozpoznaj układ”."
)
NOT_A_PART = ("none", "ic")

NONE_HINT = (
    "Nic nie znaleziono na stykach 1–3 podstawki. Jeśli to układ scalony, "
    "rozpoznaj go w ic-testerze funkcją „Rozpoznaj układ” — pomiar "
    "elementu go nie rozpozna."
)

_PREFIXES = (
    (1e9, "G"),
    (1e6, "M"),
    (1e3, "k"),
    (1.0, ""),
    (1e-3, "m"),
    (1e-6, "µ"),
    (1e-9, "n"),
    (1e-12, "p"),
)


def is_structured(measurement: dict[str, Any] | None) -> bool:
    """Nowy format (ic-tester), a nie linijki starego testera."""
    return bool(measurement) and "part" in measurement  # type: ignore[operator]


def from_tester(result: dict[str, Any]) -> dict[str, Any]:
    """Odpowiedź `POST /api/component` → to, co trzymamy i pokazujemy."""
    part = str(result.get("part") or "none")
    pins = {
        str(k): int(v)
        for k, v in (result.get("pins") or {}).items()
        if str(v).isdigit()
    }
    # Idempotentne: telefon odsyła przy „Dołącz” to, co sam dostał z
    # `/api/tester/measure` (wartości już w `values`), a ic-tester podaje je
    # na wierzchu odpowiedzi.
    nested = result.get("values") if isinstance(result.get("values"), dict) else {}
    values = {
        k: v
        for k in VALUE_FIELDS
        if (v := result.get(k, nested.get(k))) is not None
        and isinstance(v, (int, float, dict))
    }
    ts = result.get("ts")
    # układ scalony rozpoznany przez ic-tester od razu (identify_ic=1)
    ident = (
        result.get("identified") if isinstance(result.get("identified"), dict) else None
    )
    if ident is None and isinstance(
        result.get("chip_names"), list
    ):  # już przerobiony wynik
        ident = {
            "ok": bool(result["chip_names"]),
            "names": result["chip_names"],
            "id": result.get("identify_id"),
            "pins": result.get("chip_pins"),
        }
    chip_names = (
        [str(n) for n in (ident or {}).get("names") or []]
        if (ident or {}).get("ok")
        else []
    )
    clean: dict[str, Any] = {
        "source": SOURCE,
        "part": part,
        "ok": (bool(result.get("ok")) and part not in NOT_A_PART) or bool(chip_names),
        "pins": pins,
        "values": values,
        "tester_id": result.get("tester_id", result.get("id")),
        "ts": int(ts) if isinstance(ts, (int, float)) else int(time.time()),
    }
    if part == "ic" and ident:
        clean["chip_names"] = chip_names
        clean["identify_id"] = ident.get("id")
        clean["chip_pins"] = ident.get("pins")
    clean["summary"] = summary(clean)
    if part == "none":
        clean["hint"] = NONE_HINT
    elif part == "ic" and not chip_names:
        clean["hint"] = IC_HINT
    if result.get("warning"):
        clean["warning"] = str(result["warning"])
    return clean


# --- liczby ------------------------------------------------------------------


def _round3(value: float) -> float:
    """Trzy cyfry znaczące — tyle ma sens przy pomiarze dzielnikiem."""
    if value == 0:
        return 0.0
    digits = 2 - int(math.floor(math.log10(abs(value))))
    return round(value, digits)


def si(value: float, unit: str) -> tuple[float, str]:
    """4700 Ω → (4.7, „kΩ”); 1e-7 F → (100.0, „nF”)."""
    if value == 0:
        return 0.0, unit
    # Najpierw zaokrąglenie, potem przedrostek: 999,96 Ω ma wyjść „1 kΩ”,
    # a nie „1000 Ω”.
    rounded = _round3(value)
    for scale, prefix in _PREFIXES:
        if abs(rounded) >= scale * (1 - 1e-9):
            return _round3(rounded / scale), f"{prefix}{unit}"
    scale, prefix = _PREFIXES[-1]
    return _round3(rounded / scale), f"{prefix}{unit}"


def pl_number(value: float) -> str:
    """Liczba po polsku: przecinek dziesiętny, bez zbędnych zer."""
    if value == int(value):
        return str(int(value))
    text = f"{value:.3g}"
    if "e" in text:
        text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _shown(number: float, unit: str) -> str:
    return f"{pl_number(number)} {unit}".strip()


def quantities(measurement: dict[str, Any]) -> list[tuple[str, float, str]]:
    """Wielkości zmierzone: (nazwa, liczba, jednostka), od najważniejszej."""
    part = measurement.get("part")
    v = measurement.get("values") or {}
    out: list[tuple[str, float, str]] = []

    def put(
        name: str, raw: Any, unit: str, scale: float = 1.0, prefixed: bool = False
    ) -> None:
        if not isinstance(raw, (int, float)):
            return
        if prefixed:
            number, unit = si(raw * scale, unit)
        else:
            number = _round3(float(raw))
        out.append((name, number, unit))

    if part in ("npn", "pnp"):
        put("hFE", v.get("hfe"), "")
        put("Vbe", v.get("vbe_mv"), "mV")
        put("Ic", v.get("ic_ma"), "mA")
        put("Ib", v.get("ib_ua"), "µA")
    elif part == "diode":
        put("Vf", v.get("vf_mv"), "mV")
    elif part in ("resistor", "short"):
        put("R", v.get("r_ohm"), "Ω", prefixed=True)
    elif part == "capacitor":
        put("C", v.get("c_f"), "F", prefixed=True)
    return out


def pin_pairs(measurement: dict[str, Any]) -> list[tuple[int, str]]:
    """Nóżki jako (numer styku, rola), po numerze styku."""
    pins = measurement.get("pins") or {}
    return sorted((int(n), str(role)) for role, n in pins.items())


def pins_text(measurement: dict[str, Any]) -> str:
    """„1=C 2=B 3=E” dla tranzystora i diody, „1–3” dla elementu dwukońcówkowego."""
    pairs = pin_pairs(measurement)
    if not pairs:
        return ""
    if measurement.get("part") in ("npn", "pnp", "diode"):
        return " ".join(f"{n}={role}" for n, role in pairs)
    return "–".join(str(n) for n, _ in pairs)


def summary(measurement: dict[str, Any]) -> str:
    """Jedna linijka dla człowieka i agenta.

    Np. „NPN, B=2 C=1 E=3, hFE 271, Vbe 0,65 V”.
    """
    if not is_structured(measurement):
        return " | ".join(str(x) for x in measurement.get("lines") or [])
    part = measurement.get("part")
    if part == "none":
        return "Nic nie znaleziono w podstawce (styki 1–3)"
    if part == "ic":
        names = measurement.get("chip_names") or []
        if names:
            size = (
                f"DIP-{measurement['chip_pins']}, "
                if measurement.get("chip_pins")
                else ""
            )
            return (
                f"Układ scalony ({size}rozpoznany przez ic-tester): "
                + " albo ".join(names)
            )
        return "Układ scalony w podstawce — rozpoznaj go w ic-testerze"
    pins = measurement.get("pins") or {}
    values = measurement.get("values") or {}
    found = {name: (number, unit) for name, number, unit in quantities(measurement)}

    def volts(mv: Any) -> str:
        return f"{pl_number(round(mv / 1000, 2))} V"

    if part in ("npn", "pnp"):
        bits = [
            part.upper(),
            " ".join(f"{r}={pins[r]}" for r in ("B", "C", "E") if r in pins),
        ]
        if "hFE" in found:
            bits.append(f"hFE {pl_number(found['hFE'][0])}")
        if isinstance(values.get("vbe_mv"), (int, float)):
            bits.append(f"Vbe {volts(values['vbe_mv'])}")
        return ", ".join(b for b in bits if b)
    if part == "diode":
        bits = ["Dioda", " ".join(f"{r}={pins[r]}" for r in ("A", "K") if r in pins)]
        if isinstance(values.get("vf_mv"), (int, float)):
            bits.append(f"Vf {volts(values['vf_mv'])}")
        return ", ".join(b for b in bits if b)
    where = f"styki {pins_text(measurement)}" if pins else ""
    name = PARTS.get(str(part), str(part))
    value = next(iter(found.values()), None)
    head = f"{name} {_shown(*value)}" if value else name
    return f"{head} ({where})" if where else head


def parameters(measurement: dict[str, Any]) -> list[dict[str, Any]]:
    """An ic-tester measurement → parameters (`Store.add_params`) in the group
    "Pomiar testerem".

    Numbers as `typical` + `unit` (the store formats them, e.g. "654 mV"), so
    they can be filtered and sorted. Kind, pins and the measurement stamp are
    text — they are not quantities.
    """

    def text(name: str, value: str) -> dict[str, Any]:
        return {"name": name, "value": value, "group": MEASUREMENT_GROUP}

    part = str(measurement.get("part") or "")
    params = [text("Typ (tester)", PARTS.get(part, part))]
    if part == "ic" and measurement.get("chip_names"):
        params.append(
            text("Rozpoznany układ (tester)", " albo ".join(measurement["chip_names"]))
        )
    pins = pins_text(measurement)
    if pins:
        params.append(text("Wyprowadzenia (tester)", pins))
    for name, number, unit in quantities(measurement):
        params.append(
            {
                "name": name,
                "typical": number,
                "unit": unit,
                "group": MEASUREMENT_GROUP,
            }
        )
    params.append(text("Pomiar (tester)", stamp(measurement)))
    return params


def stamp(measurement: dict[str, Any]) -> str:
    """„ic-tester #90, 2026-11-14 09:12 UTC” — skąd i kiedy pomiar.

    Przedrostek „ic-tester” odróżnia w Part-DB nowe pomiary od starych
    (LCR-T4 zapisywał „#6, …”), bo wartości jednych i drugich czyta się inaczej.
    """
    when = ""
    if measurement.get("ts"):
        when = datetime.fromtimestamp(measurement["ts"], UTC).strftime(
            "%Y-%m-%d %H:%M UTC"
        )
    tester_id = measurement.get("tester_id")
    head = f"{SOURCE} #{tester_id}" if tester_id else SOURCE
    return ", ".join(x for x in (head, when) if x)


def is_structured_parameters(params: dict[str, str]) -> bool:
    """Parametry części zapisane z ic-testera (a nie ze starego LCR-T4)."""
    return params.get("Pomiar (tester)", "").startswith(SOURCE)
