"""Stage 12 (ADR-033): the assembly from hlbb in a project — upload rules,
a newer hash carrying the checks, the first check starting the build, and
the file's parts matched against the list and the stock."""

import copy
import io
import json
from pathlib import Path

import pytest

from bom_agent.assembly import AssemblyError, parse_assembly, part_lines, wanted_of
from tests.test_projects import client  # noqa: F401 — the shared app fixture

FIXTURES = Path(__file__).parent / "fixtures" / "assembly"


def nano() -> dict:
    return json.loads((FIXTURES / "nano_leds_button.json").read_text(encoding="utf-8"))


def big() -> dict:
    return json.loads((FIXTURES / "prototyp98.json").read_text(encoding="utf-8"))


def new_project(client, name="Nano LEDs"):  # noqa: F811
    return client.post("/api/hub/projects", json={"name": name}).json()["id"]


# --- the file ----------------------------------------------------------------------


def test_parse_real_files():
    small = parse_assembly(json.dumps(nano()).encode())
    assert small["hash"] == "0e683990a145" and len(small["steps"]) == 16
    assert small["steps"][0]["id"] == "s01" and small["steps"][0]["group"] == "zbierz"
    large = parse_assembly(big())
    assert len(large["steps"]) == 66 and len(large["parts"]) == 35


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"format": "something"}, "format"),
        ({"version": 2}, "Wersja"),
        ({"ok": False, "steps": []}, "ok=false"),
        ({"steps": []}, "kroków"),
    ],
)
def test_parse_refuses(change, message):
    data = {**nano(), **change}
    with pytest.raises(AssemblyError, match=message):
        parse_assembly(data)
    with pytest.raises(AssemblyError, match="JSON"):
        parse_assembly(b"{not json")


def test_parts_merge_into_lines():
    lines = {ln["wanted"]: ln for ln in part_lines(parse_assembly(big())["parts"])}
    assert lines["330 Ω"]["qty"] == 2 and lines["330 Ω"]["refs"] == ["R4", "R13"]
    assert lines["1 kΩ"]["qty"] == 4
    assert lines["BC547B"]["qty"] == 2  # hlbb draws transistors as headers
    assert wanted_of({"ref": "LED1", "kind": "led", "kind_pl": "dioda LED", "value": "czerwona"}) == "dioda LED czerwona"
    assert wanted_of({"ref": "SW1", "kind": "button", "kind_pl": "przycisk", "value": "przycisk"}) == "przycisk"


# --- upload ------------------------------------------------------------------------


def test_upload_json_body_and_file(client):  # noqa: F811
    pid = new_project(client)
    out = client.post(f"/api/hub/projects/{pid}/assembly", json=nano())
    assert out.status_code == 200, out.text
    body = out.json()
    assert body["upload"] == {"same": False, "replaced": False, "carried": 0, "new_steps": 16, "dropped": 0}
    asm = body["assembly"]
    assert asm["progress"] == {"done": 0, "total": 16} and asm["next"] == "s01"
    assert [g["group"] for g in asm["groups"]] == ["zbierz", "moduly", "niskie", "wysokie", "przewody", "kontrola"]
    # The source is kept as a project file of kind "assembly".
    assert [f["kind"] for f in body["project"]["files"]] == ["assembly"]
    # The same file again changes nothing (and is not stored twice).
    files = {"file": ("assembly.json", io.BytesIO(json.dumps(nano()).encode()), "application/json")}
    again = client.post(f"/api/hub/projects/{pid}/assembly", files=files).json()
    assert again["upload"]["same"] is True
    assert len(again["project"]["files"]) == 1
    current = client.get(f"/api/hub/projects/{pid}/assembly").json()
    assert current["assembly"]["hash"] == "0e683990a145" and len(current["assemblies"]) == 1


def test_upload_refuses_ok_false(client):  # noqa: F811
    pid = new_project(client)
    out = client.post(f"/api/hub/projects/{pid}/assembly", json={**nano(), "ok": False, "steps": []})
    assert out.status_code == 409 and "ok=false" in out.json()["detail"]
    assert client.post(f"/api/hub/projects/{pid}/assembly", json={**nano(), "version": 2}).status_code == 409
    assert client.post("/api/hub/projects/999/assembly", json=nano()).status_code == 404
    assert client.get(f"/api/hub/projects/{pid}/assembly").json()["assembly"] is None


def test_card_file_button_reads_the_assembly(client):  # noqa: F811
    """The fixed "Assembly" file button of stage 11 goes through the same import."""
    pid = new_project(client)
    files = {"file": ("assembly.json", io.BytesIO(json.dumps(nano()).encode()), "application/json")}
    out = client.post(f"/api/hub/projects/{pid}/files", files=files, data={"kind": "assembly"})
    assert out.status_code == 201, out.text
    assert out.json()["assembly"]["progress"]["total"] == 16
    bad = {"file": ("assembly.json", io.BytesIO(b'{"format": "x"}'), "application/json")}
    assert client.post(f"/api/hub/projects/{pid}/files", files=bad).status_code == 409


# --- progress, hash replacement ---------------------------------------------------------


def check(client, aid, step, done=True):  # noqa: F811
    out = client.post(f"/api/hub/projects/assembly/{aid}/steps/{step}", json={"done": done})
    assert out.status_code == 200, out.text
    return out.json()


def test_new_hash_carries_checks_of_unchanged_steps(client):  # noqa: F811
    pid = new_project(client)
    aid = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()["assembly"]["id"]
    for step in ("s01", "s02", "s03"):
        check(client, aid, step)
    newer = copy.deepcopy(nano())
    newer["hash"] = "111111111111"
    # s03 moves to other holes; a new step is added in the middle.
    newer["steps"][2]["text"] = "Wepnij rezystor 330 Ω w g19 i g23. Kierunek obojętny."
    newer["steps"].insert(1, {"id": "s01b", "group": "zbierz", "title": "Nowy", "text": "Coś nowego.", "hl": []})
    out = client.post(f"/api/hub/projects/{pid}/assembly", json=newer).json()
    assert out["upload"]["replaced"] is True
    assert out["upload"]["carried"] == 2 and out["upload"]["dropped"] == 1
    asm = out["assembly"]
    assert asm["id"] == aid  # the same build, not a new one
    done = [s["id"] for s in asm["steps"] if s["done"]]
    assert done == ["s01", "s02"]
    assert asm["progress"] == {"done": 2, "total": 17}
    # Still one revision (from the first check), no new one.
    assert len(client.get(f"/api/hub/projects/{pid}").json()["revisions"]) == 1


def test_uncheck_and_unknown_step(client):  # noqa: F811
    pid = new_project(client)
    aid = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()["assembly"]["id"]
    check(client, aid, "s05")
    out = check(client, aid, "s05", done=False)
    assert out["assembly"]["progress"]["done"] == 0 and out["first"] is False
    assert client.post(f"/api/hub/projects/assembly/{aid}/steps/zzz", json={"done": True}).status_code == 404


def test_first_check_makes_revision_and_starts_building(client):  # noqa: F811
    pid = new_project(client)
    aid = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()["assembly"]["id"]
    assert client.get(f"/api/hub/projects/{pid}").json()["state"] == "idea"
    first = check(client, aid, "s01")
    assert first["first"] is True and first["state_changed"] == "building"
    assert first["revision_event"]["created"] is True
    assert first["assembly"]["revision_letter"] == "A"
    project = client.get(f"/api/hub/projects/{pid}").json()
    assert project["state"] == "building"
    assert [r["reason"] for r in project["revisions"]] == ["assembly"]
    # Later checks do not make anything new; finishing does not mark it done.
    second = check(client, aid, "s02")
    assert second["first"] is False and "revision_event" not in second
    for step in [s["id"] for s in second["assembly"]["steps"]]:
        check(client, aid, step)
    project = client.get(f"/api/hub/projects/{pid}").json()
    assert project["state"] == "building" and len(project["revisions"]) == 1


def test_new_build_gets_its_own_assembly(client):  # noqa: F811
    pid = new_project(client)
    aid = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()["assembly"]["id"]
    check(client, aid, "s01")
    client.post(f"/api/hub/projects/{pid}/revisions", json={"reason": "new_build"})
    assert client.get(f"/api/hub/projects/{pid}/assembly").json()["assembly"] is None
    again = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()
    assert again["assembly"]["id"] != aid and again["assembly"]["progress"]["done"] == 0
    assert again["assembly"]["revision_letter"] == "B"
    listed = client.get(f"/api/hub/projects/{pid}/assembly").json()["assemblies"]
    assert [(a["letter"], a["done"]) for a in listed] == [("A", 1), ("B", 0)]


def test_shelved_project_keeps_its_state(client):  # noqa: F811
    pid = new_project(client)
    client.patch(f"/api/hub/projects/{pid}", json={"state": "shelved"})
    aid = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()["assembly"]["id"]
    out = check(client, aid, "s01")
    assert "state_changed" not in out
    assert client.get(f"/api/hub/projects/{pid}").json()["state"] == "shelved"


# --- parts ---------------------------------------------------------------------------


def with_stock_parts() -> dict:
    """The nano file with parts the sample stock has: the PIR module (#126,
    P412 in box A/A1) and BC547B (#127, present, not counted)."""
    data = copy.deepcopy(nano())
    data["parts"][0]["value"] = "HC-SR501"
    data["parts"].append({"ref": "Q1", "kind": "header", "kind_pl": "listwa goldpin", "value": "BC547B", "bands": None})
    data["steps"][1]["hl"] = ["p-U1"]
    return data


def test_parts_proposal_and_confirm(client):  # noqa: F811
    pid = new_project(client)
    client.post(f"/api/hub/projects/{pid}/items", json={"wanted": "330R", "qty": 2})
    out = client.post(f"/api/hub/projects/{pid}/assembly", json=with_stock_parts()).json()
    lines = {ln["wanted"]: ln for ln in out["proposal"]}
    # 330 Ω is already on the list as "330R" — the same value.
    assert lines["330 Ω"]["on_list"] is not None
    pir = lines["HC-SR501"]
    assert pir["state"] == "have" and pir["status"] == ""
    assert pir["places"][0] == {"id": 126, "name": "HC-SR501 czujnik ruchu PIR", "labels": ["P412"], "boxes": ["A/A1"]}
    assert lines["dioda LED czerwona"]["state"] == "missing" and lines["dioda LED czerwona"]["status"] == "to_buy"
    # The step shows where its part lies.
    asm = out["assembly"]
    step = next(s for s in asm["steps"] if s["id"] == "s02")
    assert step["refs"] == ["U1"] and asm["parts"]["U1"]["places"][0]["labels"] == ["P412"]
    assert asm["parts"]["U1"]["state"] == "have" and asm["missing_lines"] == len(lines) - 1

    aid = asm["id"]
    confirm = client.post(
        f"/api/hub/projects/assembly/{aid}/parts",
        json={"keys": ["hc-sr501", "dioda-led-czerwona", "330-ohm"]},
    ).json()
    assert confirm["added"] == 2  # 330 Ω was on the list already
    items = {i["wanted"]: i for i in confirm["project"]["items"]}
    assert items["HC-SR501"]["status"] == "" and items["HC-SR501"]["notes"] == "Montaż: U1"
    assert items["dioda LED czerwona"]["status"] == "to_buy"
    # The shopping list has the LED, not the module the stock covers.
    shop = [s["wanted"] for s in client.get("/api/hub/projects/shopping").json()["items"]]
    assert "dioda LED czerwona" in shop and "HC-SR501" not in shop
    # A chosen part: the line is linked to it.
    rest = client.post(
        f"/api/hub/projects/assembly/{aid}/parts", json={"keys": ["bc547b"], "choices": {"bc547b": 127}}
    ).json()
    bc = next(i for i in rest["project"]["items"] if i["wanted"] == "BC547B")
    assert bc["part_id"] == 127 and bc["status"] == ""
    # Everything else at once; nothing is added twice.
    everything = client.post(f"/api/hub/projects/assembly/{aid}/parts", json={"all": True}).json()
    assert all(ln["on_list"] is not None for ln in everything["proposal"])
    again = client.post(f"/api/hub/projects/assembly/{aid}/parts", json={"all": True}).json()
    assert again["added"] == 0


def test_breadboard_svg_is_offered(client):  # noqa: F811
    pid = new_project(client)
    client.post(f"/api/hub/projects/{pid}/assembly", json=nano())
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><rect data-hl="p-R1" width="5" height="5"/></svg>'
    files = {"file": ("breadboard-bare.svg", io.BytesIO(svg), "image/svg+xml")}
    up = client.post(f"/api/hub/projects/{pid}/files", files=files)
    assert up.status_code == 201, up.text
    assert up.json()["added"]["kind"] == "assembly-svg"
    asm = client.get(f"/api/hub/projects/{pid}/assembly").json()["assembly"]
    assert asm["svg_file_id"] == up.json()["added"]["id"]


def test_delete_assembly(client):  # noqa: F811
    pid = new_project(client)
    aid = client.post(f"/api/hub/projects/{pid}/assembly", json=nano()).json()["assembly"]["id"]
    assert client.delete(f"/api/hub/projects/assembly/{aid}").json()["deleted"] == aid
    assert client.get(f"/api/hub/projects/assembly/{aid}").status_code == 404
