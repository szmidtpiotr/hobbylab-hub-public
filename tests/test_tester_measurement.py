"""Pomiar elementu ic-testerem dołączany do zdjęcia (ADR-026).

Stary format z linijkami LCR-T4 (ADR-023) nie wchodzi już do kolejki, ale
pozycje, które go mają, nadal dają parametry — stąd testy `LEGACY_*`.
"""

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.proposals import measurement_parameters
from bom_agent.intake.queue import IntakeQueue
from bom_agent.measurement import from_tester, si
from bom_agent.partdb_client import PartDbStatus
from bom_agent.tester_client import TesterClient, TesterError
from bom_agent.web import create_app

JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10
# Prawdziwa odpowiedź ic-testera (BC547 w stykach 1–3).
BC547 = {
    "kind": "component",
    "part": "npn",
    "vcc_mv": 5068,
    "pins": {"B": 2, "C": 1, "E": 3},
    "hfe": 271,
    "vbe_mv": 654,
    "ic_ma": 2.51,
    "ib_ua": 9.26,
    "diode_mv": {"BE": 794, "BC": 794},
    "ok": True,
    "device": "mega",
    "seconds": 2.33,
    "source": "bom-agent",
    "lang": "pl",
    "chip": "npn",
    "id": 90,
}
NOTHING = {"kind": "component", "part": "none", "vcc_mv": 5068, "ok": False, "id": 91}
LEGACY_BC557 = {
    "ok": True,
    "mode": "reset",
    "ms": 4893,
    "type": "BJT PNP",
    "id": 7,
    "ts": 1794424079,
    "lines": ["BJT PNP", "123=CBE", "hFE 298 c", "Vbe 626mV", "Cbe 9pF"],
    "values": {"123": "CBE", "hFE": "298 c", "Vbe": "626mV", "Cbe": "9pF"},
}


class StubPartDb:
    async def ping(self) -> PartDbStatus:
        return PartDbStatus(reachable=True, authorized=True, total_parts=1)

    async def aclose(self) -> None:  # pragma: no cover
        pass


class StubTester(TesterClient):
    def __init__(self, available: bool = True, result=None, mega: bool = True):
        super().__init__("http://tester.test", token="sekret")
        self.available = available
        self.result = result or BC547
        self.mega = mega

    async def status(self):
        if not self.available:
            raise TesterError("ic-tester nie odpowiada (ConnectError)")
        return {"version": "0.13.0", "mega": {"connected": self.mega}}

    async def measure(self):
        if not self.available:
            raise TesterError("ic-tester nie odpowiada (ConnectError)")
        return dict(self.result)


def make_client(tmp_path, tester):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "tcp_test"}),
        client=StubPartDb(),
        queue=IntakeQueue(db, tmp_path / "p"),
        tester=tester,
    )
    return TestClient(app)


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path, StubTester()) as tc:
        yield tc


def photo(client):
    return client.post(
        "/api/intake/photo", files={"photo": ("a.jpg", JPEG, "image/jpeg")}
    ).json()


def test_status_reports_available_tester(client):
    assert client.get("/api/tester/status").json() == {
        "configured": True,
        "available": True,
        "fw": "0.13.0",
    }


def test_status_without_mega_is_unavailable(tmp_path):
    with make_client(tmp_path, StubTester(mega=False)) as tc:
        body = tc.get("/api/tester/status").json()
    assert body["available"] is False and "Mega" in body["error"]


def test_status_without_configuration_is_not_an_error(tmp_path):
    with make_client(tmp_path, TesterClient("")) as tc:
        body = tc.get("/api/tester/status").json()
    assert body["configured"] is False and body["available"] is False


def test_measure_unreachable_tester_is_503(tmp_path):
    with make_client(tmp_path, StubTester(available=False)) as tc:
        response = tc.post("/api/tester/measure")
    assert response.status_code == 503
    assert "nie odpowiada" in response.json()["error"]


def test_measure_returns_structured_result_without_saving_it(client):
    item = photo(client)
    result = client.post("/api/tester/measure").json()
    assert result["part"] == "npn" and result["ok"] is True
    assert result["pins"] == {"B": 2, "C": 1, "E": 3}
    assert result["values"]["hfe"] == 271 and result["tester_id"] == 90
    assert result["summary"] == "NPN, B=2 C=1 E=3, hFE 271, Vbe 0,65 V"
    assert "lines" not in result and "chip" not in result
    listed = [
        i for i in client.get("/api/intake").json()["items"] if i["id"] == item["id"]
    ][0]
    assert listed["measurement"] is None


def test_measure_nothing_is_a_result_with_ic_hint(tmp_path):
    with make_client(tmp_path, StubTester(result=NOTHING)) as tc:
        response = tc.post("/api/tester/measure")
    assert response.status_code == 200
    body = response.json()
    assert body["part"] == "none" and body["ok"] is False
    assert "układ scalony" in body["hint"]


def test_attach_and_detach_measurement(client):
    item = photo(client)
    measured = client.post("/api/tester/measure").json()
    attached = client.post(
        f"/api/intake/{item['id']}/measurement", json=measured
    ).json()
    stored = attached["measurement"]
    assert stored["part"] == "npn" and stored["pins"]["C"] == 1
    assert stored["values"]["vbe_mv"] == 654 and stored["tester_id"] == 90
    assert stored["summary"].startswith("NPN, B=2")
    detached = client.post(f"/api/intake/{item['id']}/measurement", json={}).json()
    assert detached["measurement"] is None


def test_measurement_without_result_is_refused(client):
    item = photo(client)
    response = client.post(f"/api/intake/{item['id']}/measurement", json=NOTHING)
    assert response.status_code == 400


def test_legacy_lines_are_no_longer_accepted(client):
    item = photo(client)
    response = client.post(
        f"/api/intake/{item['id']}/measurement", json=LEGACY_BC557
    )
    assert response.status_code == 400
    assert "ic-tester" in response.json()["error"]


def test_measurement_goes_to_the_main_item_of_a_multi_shot(client):
    main = photo(client)
    client.post(
        "/api/intake/photo",
        files={"photo": ("b.jpg", JPEG, "image/jpeg")},
        data={"parent_id": main["id"]},
    )
    shots = client.get("/api/intake").json()["items"][0]["shots"]
    extra = [s["id"] for s in shots if s["id"] != main["id"]][0]
    stored = client.post(f"/api/intake/{extra}/measurement", json=BC547).json()
    assert stored["id"] == main["id"] and stored["measurement"]["part"] == "npn"


def test_parameters_for_ic_tester_transistor():
    stored = from_tester({**BC547, "ts": 1794657600})
    params = {p["name"]: p for p in measurement_parameters(stored)}
    assert {p["group"] for p in params.values()} == {"Pomiar testerem"}
    assert params["Typ (tester)"]["value"] == "Tranzystor NPN"
    assert params["Wyprowadzenia (tester)"]["value"] == "1=C 2=B 3=E"
    assert (params["hFE"]["typical"], params["hFE"]["unit"]) == (271, "")
    assert (params["Vbe"]["typical"], params["Vbe"]["unit"]) == (654, "mV")
    assert (params["Ic"]["typical"], params["Ic"]["unit"]) == (2.51, "mA")
    assert params["Pomiar (tester)"]["value"].startswith("ic-tester #90, 2026-")
    assert "value" not in params["hFE"]


def test_parameters_for_resistor_and_capacitor_use_si_prefixes():
    r = from_tester({"part": "resistor", "ok": True, "pins": {"1": 1, "2": 3},
                     "r_ohm": 4683.2, "id": 5})
    c = from_tester({"part": "capacitor", "ok": True, "pins": {"1": 1, "2": 2},
                     "c_f": 1.02e-7, "id": 6})
    rp = {p["name"]: p for p in measurement_parameters(r)}
    cp = {p["name"]: p for p in measurement_parameters(c)}
    assert (rp["R"]["typical"], rp["R"]["unit"]) == (4.68, "kΩ")
    assert rp["Wyprowadzenia (tester)"]["value"] == "1–3"
    assert (cp["C"]["typical"], cp["C"]["unit"]) == (102, "nF")
    assert r["summary"] == "Rezystor 4,68 kΩ (styki 1–3)"
    assert c["summary"] == "Kondensator 102 nF (styki 1–2)"


def test_diode_summary_and_parameters():
    d = from_tester({"part": "diode", "ok": True, "pins": {"A": 3, "K": 1},
                     "vf_mv": 612, "id": 7})
    assert d["summary"] == "Dioda, A=3 K=1, Vf 0,61 V"
    params = {p["name"]: p for p in measurement_parameters(d)}
    assert params["Wyprowadzenia (tester)"]["value"] == "1=K 3=A"
    assert (params["Vf"]["typical"], params["Vf"]["unit"]) == (612, "mV")


def test_from_tester_is_idempotent():
    once = from_tester(BC547)
    assert from_tester(once) == once


def test_si_rounds_before_choosing_the_prefix():
    assert si(999.96, "Ω") == (1.0, "kΩ")
    assert si(1e-7, "F") == (100.0, "nF")
    assert si(47.0, "Ω") == (47.0, "Ω")


def test_legacy_parameters_for_transistor():
    params = {
        p["name"]: p["value"]
        for p in measurement_parameters(
            {
                "type": "BJT PNP",
                "lines": LEGACY_BC557["lines"],
                "tester_id": 7,
                "ts": 1794424079,
            }
        )
    }
    assert params["Typ (tester)"] == "BJT PNP"
    assert params["Wyprowadzenia (tester)"] == "1=C 2=B 3=E"
    assert params["hFE"] == "298 c" and params["Vbe"] == "626mV"
    assert params["Pomiar (tester)"].startswith("#7, 2026-")


def test_legacy_parameters_for_unnamed_values_and_group():
    params = measurement_parameters({"lines": ["1-[]-2-[]-3", "4.70k 10.0k"]})
    assert {p["group"] for p in params} == {"Pomiar testerem"}
    assert ("Wynik (tester)", "4.70k 10.0k") in [
        (p["name"], p["value"]) for p in params
    ]
