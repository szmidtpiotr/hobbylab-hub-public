"""`check_bom` (#39) — zestawienie listy części ze stanem.

Nazwy części przepisane z żywego magazynu (2026-11-12): tak wyglądają
rezystory, kondensatory, tranzystory i stabilizatory, które agent ma znaleźć
na podstawie listy w stylu KiCada (`10k`, `R_0805`).
"""

import pytest

from bom_agent import mcp_server
from bom_agent.store.partdb import part_from_partdb
from bom_agent.reasoning import BomInputError, build_report, check_item, parse_items


def part(
    name, amount=10, *, unknown=False, lots=True, mpn="", location="", review=False
):
    lot_list = []
    if lots:
        lot_list = [
            {
                "storage_location": (
                    {"name": location, "full_path": location} if location else None
                ),
                "amount": amount,
                "instock_unknown": unknown,
                "needs_refill": False,
            }
        ]
    return {
        "name": name,
        "partLots": lot_list,
        "total_instock": amount if lots else 0,
        "manufacturer_product_number": mpn,
        "needs_review": review,
    }


RAW_STOCK = [
    part("Rezystor 10kΩ 1/4W 1% THT", 0, unknown=True),
    part("Rezystor 10kΩ 1/4W 5% THT", 0, unknown=True),
    part("Rezystor 4.7kΩ 1/4W 1% THT", 0, unknown=True),
    part("Fotorezystor GL5616 5-10 kΩ", 1),
    part(
        "Zestaw rezystorów SMD 1206, 30 wartości, 1500 szt. (justPi JUS-19619)",
        0,
        unknown=True,
    ),
    part("Kondensator 100nF 1206 X7R 16V", 0, unknown=True),
    part("Kondensator ceramiczny 100 nF 50 V X7R THT 5 mm", 10),
    part("Kondensator 1.2pF 1206 C0G 50V", 0, unknown=True),
    part("Kondensator 12pF 1206 C0G 50V", 0, unknown=True),
    part("Kondensator elektrolityczny 470µF 16V THT", 3),
    part("Tranzystor BC547B NPN TO-92", 20, location="Karton A → Kuweta A1"),
    part("Tranzystor 2N3904 NPN TO-92", 10),
    part("LM358N", 0, unknown=True),
    part("AMS1117-3.3", 0, unknown=True),
    part("ESP32-C3 — płytka rozwojowa", 8),
    part("Stabilizator LDO LD33CV 3.3V TO-220", 10),
    part("MCP23S17-E/SP ekspander I/O 16-bit SPI DIP-28", 38),
    part("Tranzystor BC1098", lots=False),
    part("Tranzystor 2N2222A NPN TO-92", 0),
    part("Czujnik temperatury DS18B20 TO-92", 11),
    part(
        "Czujnik temperatury wodoodporny, sonda stalowa — prawdopodobnie DS18B20",
        0,
        unknown=True,
        review=True,
    ),
]

# Part-DB shapes go through the store adapter — check_bom works on our types.
STOCK = [part_from_partdb(p) for p in RAW_STOCK]


def one(value, qty=1, **extra):
    items = parse_items([{"value": value, "qty": qty, **extra}])
    return check_item(items[0], STOCK)


# --- Rezystory i kondensatory: po wartości --------------------------------


@pytest.mark.parametrize("value", ["10k", "10K", "10kΩ", "10 kohm", "10000"])
def test_resistor_value_spellings_find_the_same_stock(value):
    result = one(value, 4, ref="R1,R2,R3,R4", footprint="Resistor_THT:R_Axial")
    assert result.status == "mam"
    assert {p.name for p in result.matches} == {
        "Rezystor 10kΩ 1/4W 1% THT",
        "Rezystor 10kΩ 1/4W 5% THT",
    }


def test_4k7_notation_is_four_point_seven_kiloohm():
    result = one("4k7", 2, ref="R5 R6")
    assert result.status == "mam"
    assert result.matches[0].name == "Rezystor 4.7kΩ 1/4W 1% THT"


def test_photoresistor_and_resistor_kit_are_not_resistors_of_a_value():
    result = one("10k", ref="R1")
    names = {p.name for p in result.matches}
    assert not any("Fotorezystor" in n or "Zestaw" in n for n in names)


def test_capacitor_package_decides_between_smd_and_tht():
    smd = one("100n", 2, ref="C1,C2", footprint="Capacitor_SMD:C_1206_3216Metric")
    assert smd.status == "mam"
    assert [p.name for p in smd.matches] == ["Kondensator 100nF 1206 X7R 16V"]

    tht = one("100nF", 2, ref="C1,C2", footprint="Capacitor_THT:C_Disc_D5.0mm")
    assert tht.status == "mam"
    assert [p.name for p in tht.matches] == [
        "Kondensator ceramiczny 100 nF 50 V X7R THT 5 mm"
    ]


def test_wrong_smd_size_is_a_candidate_not_a_match():
    result = one("100nF", 2, ref="C1,C2", footprint="C_0805")
    assert result.status == "do-oceny"
    reasons = " ".join(c.reason for c in result.candidates)
    assert "inna obudowa" in reasons


def test_decimal_separator_keeps_1p2_apart_from_12p():
    result = one("1.2pF", ref="C9", footprint="C_1206")
    assert [p.name for p in result.matches] == ["Kondensator 1.2pF 1206 C0G 50V"]


def test_electrolytic_shortage_reports_missing_count():
    result = one("470uF", 5, ref="C1,C2,C3,C4,C5")
    assert result.status == "mam-częściowo"
    assert result.missing == 2


def test_passive_without_footprint_warns():
    result = one("470uF", 1)
    assert any("obudowy" in note for note in result.notes)


# --- Reszta: po oznaczeniu --------------------------------------------------


def test_letter_suffix_variant_counts_as_the_same_part():
    result = one("BC547", 3, footprint="TO-92")
    assert result.status == "mam"
    assert result.matches[0].name == "Tranzystor BC547B NPN TO-92"
    assert any("wariant" in note for note in result.notes)


def test_other_gain_group_is_only_a_candidate():
    result = one("BC547C")
    assert result.status == "do-oceny"
    assert result.candidates[0].part.name == "Tranzystor BC547B NPN TO-92"


def test_numeric_suffix_changes_the_part():
    # AMS1117-5.0 to nie AMS1117-3.3 — sam „AMS1117" nie może trafić wprost.
    result = one("AMS1117")
    assert result.status == "do-oceny"
    assert result.candidates[0].part.name == "AMS1117-3.3"

    exact = one("AMS1117-3.3")
    assert exact.status == "mam"


def test_esp32_does_not_match_esp32_c3_board_directly():
    result = one("ESP32")
    assert result.status == "do-oceny"
    assert "ESP32-C3" in result.candidates[0].part.name


def test_package_mismatch_demotes_designator_match():
    result = one("LD33CV", footprint="Package_TO_SOT_SMD:SOT-223")
    assert result.status == "do-oceny"


def test_uncounted_stock_is_mam_with_a_warning():
    result = one("LM358", footprint="Package_DIP:DIP-8")
    assert result.status == "mam"
    assert any("nieliczona" in note for note in result.notes)


def test_counted_shortage_is_not_hidden_by_uncounted_lots():
    # Na żywym magazynie: 11 policzonych DS18B20 + sonda „jest, nieliczona".
    # Dwanaście potrzebnych to NIE jest „mam".
    result = one("DS18B20", 12)
    assert result.status == "mam-częściowo"
    assert result.missing == 1
    assert any("nieliczone" in note for note in result.notes)
    assert any("do-sprawdzenia" in note for note in result.notes)


def test_catalog_entry_is_not_stock():
    result = one("BC1098")
    assert result.status == "brak"
    assert any("katalogowy" in note for note in result.notes)


def test_exhausted_part_is_brak_with_reason():
    result = one("2N2222A")
    assert result.status == "brak"
    assert any("skończyła" in note for note in result.notes)


def test_unknown_part_is_brak():
    assert one("NE555").status == "brak"


def test_mpn_wins_over_value():
    result = one("U3", mpn="MCP23S17-E/SP")
    assert result.status == "mam"


# --- Wejście i raport -------------------------------------------------------


def test_identical_rows_are_merged_before_checking_stock():
    items = parse_items(
        [
            {"ref": "C1,C2", "value": "470uF"},
            {"ref": "C3", "value": "470 uF"},
        ]
    )
    assert len(items) == 1
    assert items[0].qty == 3
    assert items[0].refs == ["C1", "C2", "C3"]


def test_qty_defaults_to_number_of_refs():
    assert parse_items([{"value": "10k", "ref": "R1, R2, R7"}])[0].qty == 3


def test_item_without_value_is_an_input_error():
    with pytest.raises(BomInputError):
        parse_items([{"qty": 2}])


def test_report_lists_shopping_and_items_to_judge():
    report = build_report(
        STOCK,
        [
            {"ref": "U1", "value": "NE555", "footprint": "DIP-8"},
            {"ref": "C1,C2,C3,C4,C5", "value": "470uF"},
            {"ref": "Q1", "value": "BC547C"},
            {"ref": "R1", "value": "10k"},
        ],
    )
    assert (
        report.index("BRAK") < report.index("MAM CZĘŚCIOWO") < report.index("DO OCENY")
    )
    assert "LISTA ZAKUPÓW" in report
    assert "NE555 (DIP-8) ×1" in report
    assert "470uF ×2" in report
    assert "Karton A → Kuweta A1" not in report  # lokalizacja skrócona
    assert "A/A1" in report
    assert "RAZEM: 4 poz." in report


# --- Narzędzie MCP ----------------------------------------------------------


class FakeClient:
    async def list_parts(self, **_):
        return RAW_STOCK


async def test_tool_is_exposed_and_returns_report(monkeypatch):
    monkeypatch.setattr(mcp_server, "get_client", lambda: FakeClient())
    names = {tool.name for tool in await mcp_server.mcp.list_tools()}
    assert "check_bom" in names

    result = await mcp_server.mcp.call_tool(
        "check_bom", {"items": [{"value": "BC547", "qty": 2}]}
    )
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    assert "=== CHECK BOM ===" in text
    assert "MAM" in text


async def test_tool_reports_bad_input_instead_of_crashing(monkeypatch):
    monkeypatch.setattr(mcp_server, "get_client", lambda: FakeClient())
    result = await mcp_server.mcp.call_tool("check_bom", {"items": [{"qty": 1}]})
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    assert text.startswith("Nie sprawdzono")
