"""Stage 13: module descriptions (pinouts) and the KiCad libraries (ADR-034).

The KiCad files under `tests/fixtures/kicad` are small hand-made files with
the geometry of the real Arduino Nano, Arduino UNO R3 and WeMos D1 mini
(pitches verified by hand in hlbb against KiCad 9: 6, none, 9) — not copies
of KiCad's libraries.
"""

import io
import shutil
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bom_agent import kicad, mcp_server
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.jobs import JobBoard
from bom_agent.store import StoreRefused
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

FIXTURES = Path(__file__).parent / "fixtures" / "kicad"
NANO_PINS = ["D1/TX", "D0/RX", "RESET", "GND", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9",
             "D10", "D11", "D12", "D13", "3V3", "AREF", "A0", "A1", "A2", "A3", "A4", "A5",
             "A6", "A7", "+5V", "RESET", "GND", "VIN"]


@pytest.fixture
def lib(tmp_path):
    root = tmp_path / "kicad"
    shutil.copytree(FIXTURES, root)
    return kicad.KicadLibrary(root)


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    return store


# --- KiCad: parsing, pitch, matching ------------------------------------------------------


def test_nano_from_a_derived_symbol_has_parent_pins_in_numbering_order_and_pitch_6(lib):
    d = lib.describe("MCU_Module", "Arduino_Nano_v3.x")
    assert d["pins"] == NANO_PINS
    assert d["row_pitch"] == 6
    assert (d["kicad_symbol"], d["kicad_footprint"]) == ("MCU_Module:Arduino_Nano_v3.x", "Module:Arduino_Nano")
    assert d["source"] == "kicad:MCU_Module:Arduino_Nano_v3.x"


def test_d1_mini_from_a_single_file_library_has_pitch_9(lib):
    d = lib.describe("RF_Module", "WEMOS_D1_mini")
    assert d["row_pitch"] == 9 and len(d["pins"]) == 16 and d["pins"][0] == "RST"


def test_uno_does_not_fit_a_breadboard_and_smd_neither(lib):
    assert lib.describe("MCU_Module", "Arduino_UNO_R3")["row_pitch"] is None
    assert len(lib.describe("MCU_Module", "Arduino_UNO_R3")["pins"]) == 32
    assert lib.describe("RF_Module", "ESP-12E")["row_pitch"] is None


def test_matching_exact_by_mpn_or_name_and_candidates_otherwise(lib):
    out = lib.resolve(name="Arduino Nano klon", mpn="Arduino_Nano_v3.x")
    assert out["exact"] and [c["kicad_symbol"] for c in out["candidates"]] == ["MCU_Module:Arduino_Nano_v3.x"]
    assert lib.resolve(name="Arduino UNO R3")["exact"]
    loose = lib.resolve(name="Moduł Arduino Nano z goldpinami")
    assert not loose["exact"]
    assert {c["kicad_symbol"] for c in loose["candidates"]} == {
        "MCU_Module:Arduino_Nano_v2.x", "MCU_Module:Arduino_Nano_v3.x"}
    assert lib.resolve(name="XIAO ESP32-S3")["candidates"] == []


def test_install_extracts_only_kicad_files_and_builds_the_index(tmp_path):
    def archive(kind: str) -> bytes:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            base = FIXTURES / kind
            for path in sorted(base.rglob("*")):
                if path.is_file():
                    tar.add(path, f"kicad-{kind}-master/{path.relative_to(base)}")
            junk = b"x"
            info = tarfile.TarInfo(f"kicad-{kind}-master/README.md")
            info.size = len(junk)
            tar.addfile(info, io.BytesIO(junk))
        return buf.getvalue()

    async def fake_download(url: str, path: Path) -> int:
        data = archive("symbols" if "symbols" in url else "footprints")
        path.write_bytes(data)
        return len(data)

    import asyncio

    async def run():
        installer = kicad.Installer(tmp_path / "kicad", fake_download)
        installer.start()
        await installer.task
        return installer.status()

    status = asyncio.run(run())
    assert status["state"] == "done" and status["installed"] and status["symbols"] == 5
    assert not (tmp_path / "kicad" / "symbols" / "README.md").exists()
    assert kicad.KicadLibrary(tmp_path / "kicad").describe("MCU_Module", "Arduino_Nano_v3.x")["row_pitch"] == 6


# --- the store -------------------------------------------------------------------------------


async def test_description_is_shared_versioned_and_in_history(hub):
    made = await hub.save_module_def(None, {"name": "XIAO ESP32-S3", "pins": ["D0", "D1"],
                                            "source": "datasheet:https://wiki.seeedstudio.com/x"})
    assert made["status"] == "draft" and made["version"] == 1
    await hub.link_module_def(126, made["id"])
    shared = await hub.link_module_def(127, made["id"])
    assert shared["parts"] == [126, 127]
    verified = await hub.verify_module_def(made["id"], "Piotr", "porównane z płytką")
    assert verified["status"] == "verified" and verified["verified_by"] == "Piotr" and verified["version"] == 2
    assert verified["verified_at"]
    changed = await hub.save_module_def(made["id"], {"pins": ["D0", "D1", "3V3"]})
    assert changed["status"] == "draft" and changed["verified_by"] == "" and changed["version"] == 3
    entities = {c["entity"] for e in await hub.history() for c in e["changes"]}
    assert {"module_def", "part_module_def"} <= entities
    # undo the last change: back to verified, two pins
    await hub.undo((await hub.history())[0]["batch"])
    back = await hub.get_module_def(made["id"])
    assert back["status"] == "verified" and back["pins"] == ["D0", "D1"]
    assert (await hub.module_def_for_part(127))["id"] == made["id"]
    assert await hub.link_module_def(127, None) is None
    assert await hub.module_def_for_part(127) is None


async def test_bad_fields_are_refused(hub):
    with pytest.raises(StoreRefused):
        await hub.save_module_def(None, {"name": ""})
    with pytest.raises(StoreRefused):
        await hub.save_module_def(None, {"name": "X", "row_pitch": 99})
    with pytest.raises(StoreRefused):
        await hub.save_module_def(None, {"name": "X", "source": "guess"})
    with pytest.raises(StoreRefused):
        await hub.save_module_def(None, {"name": "X", "colour": "red"})


async def test_jobs_with_run_at_wait_for_their_moment(hub):
    board = JobBoard(hub.path)
    later = datetime.now(UTC) + timedelta(hours=3)
    planned = board.create("pinout", {"part_ids": [126]}, run_at=later.isoformat())
    now = board.create("pinout", {"part_ids": [127]})
    assert [j["id"] for j in board.open("pinout")] == [now["id"]]
    assert [j["id"] for j in board.waiting("pinout")] == [planned["id"]]
    assert {j["id"] for j in board.open("pinout", now=later + timedelta(minutes=1))} == {now["id"], planned["id"]}
    assert board.cancel(planned["id"])["state"] == "failed"


# --- MCP ------------------------------------------------------------------------------------


async def test_mcp_pinout_job_draft_and_read(hub, monkeypatch):
    monkeypatch.setattr(mcp_server, "get_store", lambda: SqliteStore(hub.path, actor="agent"))
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: JobBoard(hub.path))
    JobBoard(hub.path).create("pinout", {"part_ids": [126]})
    (text,) = await mcp_server.take_jobs("pinout")
    assert text.startswith("ZLECENIE #") and "module_def_draft" in text and "#126" in text
    out = await mcp_server.module_def_draft(
        "#126", "HC-SR501", ["VCC", "OUT", "GND"], "https://example.com/hc-sr501.pdf", row_pitch=None)
    assert "draft" in out
    read = await mcp_server.module_def("#126")
    assert "NIEZWERYFIKOWANY" in read and '"source": "datasheet:https://example.com/hc-sr501.pdf"' in read
    definition = await hub.module_def_for_part(126)
    await hub.verify_module_def(definition["id"], "Piotr")
    assert "nie zmieniam" in await mcp_server.module_def_draft("#126", "X", ["A"], "manual")
    assert "nie ma opisu" in await mcp_server.module_def("#127")
    agent_changes = [e for e in await hub.history(actor="agent")]
    assert agent_changes


# --- REST API ---------------------------------------------------------------------------------


@pytest.fixture
def client(hub, tmp_path, monkeypatch):
    monkeypatch.setenv("KICAD_DIR", str(tmp_path / "kicad"))
    shutil.copytree(FIXTURES, tmp_path / "kicad")
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(hub.path)}),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def test_api_create_link_read_by_part_and_label(client):
    assert client.get("/api/hub/parts/126/module-def").status_code == 404
    made = client.post("/api/hub/module-defs", json={"name": "PIR", "pins": ["VCC", "OUT", "GND"],
                                                     "row_pitch": None, "part_id": 126})
    assert made.status_code == 201 and made.json()["parts"] == [126]
    got = client.get("/api/hub/parts/%23126/module-def").json()
    assert got["part_id"] == 126 and got["pins"] == ["VCC", "OUT", "GND"] and got["status"] == "draft"
    assert client.get("/api/hub/parts/P412/module-def").json()["id"] == made.json()["id"]
    shared = client.put("/api/hub/parts/127/module-def", json={"module_def_id": made.json()["id"]}).json()
    assert shared["module_def"]["parts"] == [126, 127]
    v = client.post(f"/api/hub/module-defs/{made.json()['id']}/verify", json={"by": "Piotr"}).json()
    assert v["status"] == "verified" and v["version"] == 2
    assert client.patch(f"/api/hub/module-defs/{v['id']}", json={"row_pitch": 99}).status_code == 400
    assert len(client.get("/api/hub/module-defs").json()["module_defs"]) == 1


def test_api_kicad_candidates_accept_and_describe_kicad_first(client, hub):
    out = client.get("/api/hub/parts/126/module-def/kicad?q=Arduino Nano").json()
    assert out["installed"] and not out["exact"] and len(out["candidates"]) == 2
    taken = client.post("/api/hub/parts/126/module-def/kicad",
                        json={"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"}).json()["module_def"]
    assert taken["status"] == "verified" and taken["row_pitch"] == 6 and taken["pins"] == NANO_PINS
    # a second part with the same symbol shares the description
    again = client.post("/api/hub/parts/127/module-def/kicad",
                        json={"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"}).json()["module_def"]
    assert again["id"] == taken["id"] and again["parts"] == [126, 127]
    pins = client.get("/api/hub/parts/126/pins").json()
    assert pins["module_def"]["id"] == taken["id"] and pins["kicad"]["installed"]


def test_api_describe_makes_a_job_now_or_planned(client, hub):
    now = client.post("/api/hub/parts/126/module-def/describe", json={}).json()
    assert now["status"] == "no_bench" and now["job"]["kind"] == "pinout"
    assert client.get("/api/jobs/pending").json()["pinout"] == 1
    at = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    planned = client.post("/api/hub/parts/127/module-def/describe", json={"at": at}).json()
    assert planned["status"] == "planned"
    assert client.get("/api/jobs/pending").json()["pinout"] == 1
    jobs = client.get("/api/hub/parts/127/pins").json()["jobs"]
    assert [j["id"] for j in jobs] == [planned["job"]["id"]] and jobs[0]["run_at"]
    assert client.delete(f"/api/hub/module-def-jobs/{planned['job']['id']}").json()["state"] == "failed"
    assert client.get("/api/settings/kicad").json()["installed"] is True


def test_pin_numbers_mixing_digits_and_letters_sort_without_error():
    from bom_agent.kicad import _natural

    numbers = ["10", "A1", "2", "1", "B", "A10", "A2"]
    assert sorted(numbers, key=_natural) == ["1", "2", "10", "A1", "A2", "A10", "B"]
