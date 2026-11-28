"""Rysunek elementu z pomiaru: ic-tester (ADR-026) i stary LCR-T4 (ADR-023)."""

import json

from bom_agent.measurement import from_tester, parameters
from bom_agent.schematic import (
    model_from_lines,
    model_from_measurement,
    model_from_parameters,
    render_svg,
)

BC547 = {"part": "npn", "ok": True, "pins": {"B": 2, "C": 1, "E": 3},
         "hfe": 271, "vbe_mv": 654, "ic_ma": 2.51, "ib_ua": 9.26, "id": 90,
         "ts": 1794657600}


def as_partdb(params):
    """Parametry tak, jak oddaje je Part-DB: tekst albo `formatted` z liczby."""
    out = {}
    for p in params:
        if "value" in p:
            out[p["name"]] = p["value"]
        else:
            number = p["typical"]
            number = int(number) if number == int(number) else number
            out[p["name"]] = f"{number} {p['unit']}".strip()
    return out


def test_ic_tester_transistor_model():
    m = model_from_measurement(from_tester(BC547))
    assert m["kind"] == "bjt" and m["pol"] == "NPN"
    assert m["pins"] == {"1": "C", "2": "B", "3": "E"}
    assert ("hFE", "271", "") in m["params"]
    assert ("Vbe", "654 mV", "") in m["params"]


def test_ic_tester_parameters_give_the_same_drawing():
    stored = from_tester(BC547)
    a = model_from_parameters(as_partdb(parameters(stored)))
    b = model_from_measurement(stored)
    assert (a["kind"], a["pol"], a["pins"]) == (b["kind"], b["pol"], b["pins"])
    assert [n for n, _, _ in a["params"]] == ["hFE", "Vbe", "Ic", "Ib"]


def test_ic_tester_two_terminal_parts_draw_as_chain():
    r = model_from_measurement(from_tester(
        {"part": "resistor", "ok": True, "pins": {"1": 1, "2": 3}, "r_ohm": 4700}))
    assert r["kind"] == "chain" and r["chain"]["nodes"] == ["1", "3"]
    assert r["chain"]["parts"][0]["type"] == "res"
    assert r["params"][0] == ("R", "4,7 kΩ", "styki 1–3")
    d = model_from_measurement(from_tester(
        {"part": "diode", "ok": True, "pins": {"A": 3, "K": 1}, "vf_mv": 612}))
    assert d["chain"]["nodes"] == ["3", "1"]
    assert d["chain"]["parts"][0]["type"] == "diode"
    stored = from_tester({"part": "diode", "ok": True, "pins": {"A": 3, "K": 1},
                          "vf_mv": 612, "id": 1})
    back = model_from_parameters(as_partdb(parameters(stored)))
    assert back["chain"]["nodes"] == ["3", "1"]


def test_ic_tester_nothing_suggests_identify():
    m = model_from_measurement(from_tester({"part": "none", "ok": False}))
    assert m["kind"] == "none" and "Rozpoznaj układ" in m["note"]
    assert "<svg" in render_svg(m)


def test_legacy_measurement_dict_still_draws():
    m = model_from_measurement({"type": "BJT NPN", "lines": NPN})
    assert m["kind"] == "bjt" and m["pins"] == {"1": "E", "2": "B", "3": "C"}

NPN = ["BJT NPN", "123=EBC", "hFE 340 e", "Vbe 611mV", "Cbe 13pF"]


def test_transistor_pins_and_params():
    m = model_from_lines(NPN)
    assert m["kind"] == "bjt" and m["pol"] == "NPN"
    assert m["pins"] == {"1": "E", "2": "B", "3": "C"}
    assert ("hFE", "340 e", "") in m["params"]


def test_parameters_give_the_same_model_as_lines():
    params = {
        "Typ (tester)": "BJT NPN",
        "Wyprowadzenia (tester)": "1=E 2=B 3=C",
        "hFE": "340 e",
        "Vbe": "611mV",
        "Cbe": "13pF",
        "Pomiar (tester)": "#6, 2026-11-12 09:52 UTC",
    }
    a, b = model_from_parameters(params), model_from_lines(NPN)
    assert (a["kind"], a["pins"], sorted(a["params"])) == (
        b["kind"],
        b["pins"],
        sorted(b["params"]),
    )


def test_two_resistors_get_values_per_pin_pair():
    m = model_from_lines(["1-[]-2-[]-3", "4.70k 10.0k"])
    assert m["kind"] == "chain"
    assert m["params"][:2] == [("R", "4.70k", "styki 1–2"), ("R", "10.0k", "styki 2–3")]


def test_integrated_circuit_is_named_as_such():
    m = model_from_lines(["->|- 4"])
    assert m["kind"] == "many" and "scalony" in m["title"]


def test_svg_is_well_formed_and_escapes_text():
    svg = render_svg(model_from_lines(["<script>", "x 1"]), "a & b")
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "<script>" not in svg and "a &amp; b" in svg


def test_schematic_endpoint(tmp_path):
    from fastapi.testclient import TestClient

    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.partdb_client import PartDbStatus
    from bom_agent.web import create_app

    class Stub:
        async def ping(self):
            return PartDbStatus(reachable=True, authorized=True, total_parts=1)

        async def aclose(self):  # pragma: no cover
            pass

    db = Database(tmp_path / "b.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t"}),
        client=Stub(),
        queue=IntakeQueue(db, tmp_path / "p"),
    )
    with TestClient(app) as tc:
        ok = tc.get("/api/schematic.svg", params={"lines": json.dumps(NPN)})
        assert ok.status_code == 200
        assert ok.headers["content-type"].startswith("image/svg+xml")
        assert "Kolektor" in ok.text
        assert (
            tc.get("/api/schematic.svg", params={"lines": "nie-json"}).status_code
            == 400
        )
        new = tc.get(
            "/api/schematic.svg",
            params={"measurement": json.dumps(from_tester(BC547))},
        )
        assert new.status_code == 200 and "Tranzystor bipolarny NPN" in new.text
        assert (
            tc.get("/api/schematic.svg", params={"measurement": "{"}).status_code
            == 400
        )
