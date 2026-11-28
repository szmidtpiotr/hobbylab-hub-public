"""USB chargers, power banks and cables on the DL24 (stage 14.6, ADR-041). Pure.

* **Charger** — the bench driver raises the current in steps (`/api/sweep`).
  What counts is the largest current at which the voltage stays at least
  95 % of nominal (USB 5 V: 4.75 V, the USB limit). Compared with the label.
  Above 5 V the voltage comes from the USB PD trigger #139 (set by its
  button), Quick Charge later from LCT-358.
* **Power bank** — a capacity test at 5 V until the bank switches its output
  off. Its label gives mAh of its 3.7 V cells, so the energy out is compared
  with label mAh × 3.7 V: 65 % and more is good (conversion and cable losses).
* **Cable** — resistance from a current step (`/api/quick`), once with a short
  reference cable, once with the cable tested: the difference is the cable.
"""

from __future__ import annotations

import math
from typing import Any

from .units import param

USB_MIN_V = 4.75
CELL_V = 3.7
CHARGER_BANDS = (0.95, 0.75)  # share of the label's current: good / weak
POWERBANK_BANDS = (0.65, 0.50)  # share of label mAh × 3.7 V delivered at 5 V
# Cable resistance (both wires), mΩ: up to 150 good for 2 A charging (0.3 V lost),
# up to 300 weak, above that: data only.
CABLE_BANDS = (150, 300)


def min_voltage(nominal_v: float) -> float:
    return USB_MIN_V if nominal_v <= 5.0 else round(nominal_v * 0.95, 2)


def _band(value: float, good: float, weak: float, higher_is_better: bool = True) -> str:
    if higher_is_better:
        return "good" if value >= good else "weak" if value >= weak else "bad"
    return "good" if value <= good else "weak" if value <= weak else "bad"


HEAD = {"good": "Dobra", "weak": "Słaba", "bad": "Do wymiany"}


# What a USB port may give at most: up to 15 V 3 A, 20 V up to 5 A (with a
# 5 A cable). So "100 W" on the box means 3 A at 5 V, not 20 A.
USB_MAX_A = {5.0: 3.0, 9.0: 3.0, 12.0: 3.0, 15.0: 3.0, 20.0: 5.0}


def nominal_of(volts: float) -> float:
    """The USB voltage a charger gives (5/9/12/15/20 V, ±10 %); 0 = none of them.
    A PD charger starts at 5 V and goes higher only when asked over PD — the
    adapter on the DL24 does not ask, the PD trigger #139 does."""
    for nominal in USB_MAX_A:
        if abs(volts - nominal) <= nominal * 0.1:
            return nominal
    return 0.0


TEST_MAX_W = 65.0  # the bench driver's limit (SWEEP_MAX_W)
SWEEP_STEPS = 15
SWEEP_DWELL_S = 1.5


def sweep_plan(nominal_v: float, max_a: float | None = None) -> dict[str, float]:
    """How far and in what steps a charger test goes. Without `max_a`: up to
    what USB allows at this voltage (5 V: 3 A — a USB-C port gives no more at
    5 V, however many watts the charger has), within the test's 65 W. About 15
    steps, so a test takes ~25 s whatever the range."""
    top = max_a or min(USB_MAX_A.get(float(nominal_v), 3.0), TEST_MAX_W / nominal_v)
    step = max(0.1, math.ceil(top / SWEEP_STEPS / 0.05) * 0.05)
    return {"max_a": round(top, 2), "step_a": round(step, 2), "dwell_s": SWEEP_DWELL_S}


def current_from_power(label_w: float, nominal_v: float) -> float:
    """The current a charger's label power promises at this voltage, within
    what USB allows."""
    return round(min(label_w / nominal_v, USB_MAX_A.get(float(nominal_v), 3.0)), 2)


def charger_result(points: list[list[int]], reason: str, nominal_v: float, label_a: float | None,
                   label_w: float | None = None) -> dict[str, Any]:
    """Points: [set mA, measured mA, mV]. `label_w`: the power on the charger's
    label (e.g. 100 W) — without a current on the label, the current it
    promises is power / voltage within the USB limit (`current_from_power`):
    100 W at 5 V = 3 A, at 20 V = 5 A. Neither field is required."""
    floor = min_voltage(nominal_v) * 1000
    held = [p for p in points if p[2] >= floor and p[1] >= p[0] * 0.8]
    best = max(held, key=lambda p: p[1]) if held else None
    held_a = best[1] / 1000 if best else 0.0
    v_at = best[2] / 1000 if best else None
    out: dict[str, Any] = {"held_a": round(held_a, 2), "v_at_held": v_at, "power_w": round(held_a * (v_at or 0), 1),
                           "reason": reason, "state": None}
    label_given_a = label_a
    if not label_a and label_w:
        label_a = current_from_power(label_w, nominal_v)
    capped = reason in ("max_current", "power_limit")  # the test stopped, not the charger
    out["capped"] = capped
    if label_a and capped and held_a < label_a * CHARGER_BANDS[0]:
        # It held everything the test asked for: no verdict against a label the
        # test could not reach (e.g. 20 V × 5 A on a 65 W test).
        label_a = None
    if label_a:
        out["share"] = round(held_a / label_a * 100)
        out["state"] = _band(held_a / label_a, *CHARGER_BANDS)
    why = {"voltage_drop": f"napięcie spadło poniżej {min_voltage(nominal_v):.2f} V".replace(".", ","),
           "current_limit": "ładowarka przestała podawać więcej prądu",
           "source_off": "ładowarka się wyłączyła",
           "max_current": "osiągnięty największy prąd testu", "power_limit": "osiągnięty limit mocy testu (65 W)"}
    text = f"{held_a:.2f} A przy {v_at or 0:.2f} V ({out['power_w']} W); koniec: {why.get(reason, reason)}".replace(".", ",")
    watts = ""
    if label_w:
        out["share_w"] = round(out["power_w"] / label_w * 100)
        watts = f" Moc {out['power_w']} W z {label_w:g} W z naklejki ({out['share_w']}%).".replace(".", ",", 1)
    if out["state"]:
        text = f"{HEAD[out['state']]}: {text}, {out['share']}% prądu z naklejki ({label_a:.2f} A)".replace(".", ",") + "."
    if not out["state"] and capped:
        text = f"Trzyma co najmniej {held_a:.2f} A przy {v_at or 0:.2f} V ({out['power_w']} W) — więcej test nie sprawdza".replace(".", ",")
    out["text"] = (text if out["state"] else f"{text}.") + watts
    out["params"] = [
        param("nominal_v", "Napięcie znamionowe", nominal_v, "V", 1),
        param("held_a", "Prąd utrzymany", out["held_a"], "A", 2),
        param("v_at_held", "Napięcie przy tym prądzie", v_at or 0.0, "V", 2),
        param("power_w", "Moc", out["power_w"], "W", 1),
    ] + ([param("label_a", "Prąd z naklejki", label_given_a, "A", 2)] if label_given_a else []) \
      + ([param("label_w", "Moc z naklejki", label_w, "W")] if label_w else []) \
      + ([param("share_w", "Moc zmierzona / z naklejki", out["share_w"], "%")] if label_w else [])
    return out


def powerbank_result(run: dict[str, Any], label_mah: float | None) -> dict[str, Any]:
    result = run.get("result") or {}
    wh = float(result.get("wh") or 0)
    out: dict[str, Any] = {"wh": wh, "state": None}
    params = [param("energy_wh", "Energia oddana (5 V)", wh, "Wh", 2),
              param("capacity_mah", "Pojemność przy 5 V", float(result.get("mah") or 0), "mAh")]
    if result.get("duration_s") is not None:
        params.append(param("duration_min", "Czas", round(result["duration_s"] / 60), "min"))
    params.append(param("current_a", "Prąd", float(run["current_a"]), "A", 2))
    text = f"Oddał {wh:.2f} Wh przy 5 V".replace(".", ",")
    if label_mah and run.get("outcome") == "source_off":
        label_wh = label_mah * CELL_V / 1000
        share = wh / label_wh
        out["state"] = _band(share, *POWERBANK_BANDS)
        out["share"] = round(share * 100)
        params.append(param("label_mah", "Pojemność z naklejki", label_mah, "mAh"))
        params.append(param("share_pct", "Oddane / naklejka", out["share"], "%"))
        text = f"{HEAD[out['state']]}: {text[0].lower() + text[1:]}, {out['share']}% z naklejki ({label_mah:g} mAh × 3,7 V)"
    out["text"] = text + "."
    out["params"] = params
    return out


def cable_result(r_total: float, r_reference: float | None) -> dict[str, Any]:
    cable = r_total - r_reference if r_reference is not None else None
    out: dict[str, Any] = {"r_total": round(r_total), "r_reference": None if r_reference is None else round(r_reference),
                           "r_cable": None if cable is None else round(max(0.0, cable)), "state": None}
    params = [param("r_total_mohm", "Opór z ładowarką i nakładką", r_total, "mΩ")]
    if cable is None:
        out["text"] = (f"Opór {round(r_total)} mΩ razem z ładowarką i nakładką — bez kabla wzorcowego nie da się "
                       "wydzielić samego kabla (porównuj kable między sobą).")
    else:
        out["state"] = _band(out["r_cable"], *CABLE_BANDS, higher_is_better=False)
        params.append(param("r_cable_mohm", "Opór kabla", out["r_cable"], "mΩ"))
        params.append(param("drop_2a_v", "Spadek przy 2 A", out["r_cable"] * 2 / 1000, "V", 2))
        use = {"good": "nadaje się do ładowania", "weak": "ładuje wolniej", "bad": "tylko do danych"}[out["state"]]
        out["text"] = f"{HEAD[out['state']]}: kabel {out['r_cable']} mΩ — {use}."
    out["params"] = params
    return out
