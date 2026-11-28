"""One-off import (stage 14.1, ADR-041): the seven 18650 cells measured by hand
on the Atorch DL24P (2026-11-16…18) become units A1–A7 of one part, each with
its capacity test, the logged CSV and the chart.

The results are the table "Wyniki" of `electronics-DIY/battery-tests/README.md`
(the DL24's counters; for A7 the curve in the CSV is incomplete). Run once:

    python scripts/import_battery_units.py http://<hub>:8091 <part id> <battery-tests dir>

Safe to re-run: a unit that already has a measurement is skipped.
"""

from __future__ import annotations

import base64
import csv
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

CURRENT_A = 0.5
CUTOFF_V = 2.80

# (number, csv, png, taken_at, start V, capacity mAh, energy Wh, minutes, outcome, note)
CELLS = [
    ("A1", "cell-01-20261116-1910.csv", "cell-01-20261116.png", "2026-11-16T19:10:00+01:00",
     4.135, 1526, 5.3, 182, "cutoff",
     "Start nie od 4,20 V, więc pojemność może być zaniżona o kilka %."),
    ("A2", "cell-02-20261117-1405.csv", "cell-02-20261117.png", "2026-11-17T14:05:00+01:00",
     4.148, 1433, 5.0, 171, "cutoff", "Krzywa równa, bez zapaści."),
    ("A3", "cell-03-20261117-1659.csv", "cell-03-20261117.png", "2026-11-17T16:59:00+01:00",
     4.125, 1407, 4.9, 168, "cutoff", "Krzywa równa."),
    ("A4", "cell-04-20261117-2036.csv", None, "2026-11-17T20:36:00+01:00",
     4.118, 630, 2.3, 76, "unknown",
     "Test przerwany: obciążenie wyłączyło się przy 3,46 V, nie na progu 2,80 V. 630 mAh to nie "
     "jest pojemność ogniwa. Najpewniej limit czasu DL24 (hipoteza, nie sprawdzone). Do powtórzenia."),
    ("A5", "cell-05-20261117-2212.csv", "cell-05-20261117.png", "2026-11-17T22:12:00+01:00",
     4.122, 1630, 5.7, 195, "cutoff", "Krzywa równa, skończone na progu 2,80 V."),
    ("A6", "cell-06-20261118-0718.csv", "cell-06-20261118.png", "2026-11-18T07:18:00+01:00",
     4.122, 1639, 5.6, 196, "cutoff", "Krzywa równa, skończone na progu 2,80 V."),
    ("A7", "cell-07-20261118-1130.csv", "cell-07-20261118.png", "2026-11-18T11:30:00+01:00",
     4.117, 1566, 5.4, 188, "cutoff",
     "Wynik z liczników DL24. Krzywa niepełna: zapis tylko do 610 mAh (program stracił łączność "
     "po kablu o 12:44, DL24 dokończył sam)."),
]


def param(key: str, name: str, value: float, unit: str, digits: int = 0) -> dict:
    text = f"{value:.{digits}f}".replace(".", ",")
    return {"key": key, "name": name, "value_num": value, "unit": unit, "display": f"{text} {unit}"}


def call(base: str, method: str, path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"{base}{path}", data=data, method=method,
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310 — our own hub
        return json.loads(res.read())


def max_temp(path: Path) -> int | None:
    with path.open(encoding="utf-8") as f:
        temps = [int(r["temp_C"]) for r in csv.DictReader(f) if r.get("temp_C")]
    return max(temps) if temps else None


def main(base: str, part_id: int, folder: Path) -> None:
    base = base.rstrip("/")
    existing = {u["label"]: u for u in call(base, "GET", f"/api/hub/parts/{part_id}/units")["units"]}
    missing = [c[0] for c in CELLS if c[0] not in existing]
    if missing:
        added = call(base, "POST", f"/api/hub/parts/{part_id}/units", {"labels": missing})["added"]
        existing.update({u["label"]: u for u in added})
        print("dodane sztuki:", ", ".join(u["label"] for u in added))
    for label, csv_name, png_name, taken, start, cap, energy, minutes, outcome, note in CELLS:
        unit = existing[label]
        if unit.get("measurements"):
            print(f"{label}: ma już pomiar — pomijam")
            continue
        params = [
            param("capacity_mah", "Pojemność", cap, "mAh"),
            param("energy_wh", "Energia", energy, "Wh", 1),
            param("duration_min", "Czas", minutes, "min"),
            param("current_a", "Prąd", CURRENT_A, "A", 1),
            param("cutoff_v", "Odcięcie", CUTOFF_V, "V", 2),
            param("start_v", "Napięcie startowe", start, "V", 3),
        ]
        temp = max_temp(folder / csv_name)
        if temp is not None:
            params.append(param("temp_max_c", "Temperatura DL24 (najwyższa)", temp, "°C"))
        files = [{"name": csv_name, "kind": "data",
                  "data_b64": base64.b64encode((folder / csv_name).read_bytes()).decode()}]
        if png_name:
            files.insert(0, {"name": png_name, "kind": "chart",
                             "data_b64": base64.b64encode((folder / png_name).read_bytes()).decode()})
        body = {"kind": "capacity", "outcome": outcome, "note": note, "taken_at": taken,
                "source": "import", "params": params, "files": files}
        try:
            out = call(base, "POST", f"/api/hub/units/{unit['id']}/measurements", body)
        except urllib.error.HTTPError as exc:
            sys.exit(f"{label}: {exc.code} {exc.read().decode()[:300]}")
        print(f"{label}: {out['last']['result'] or 'bez wyniku (' + outcome + ')'}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]))
