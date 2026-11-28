"""Stage 6: projects and their parts lists, checked against the inventory."""

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.projects import parse_bom_markdown
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

BOM_MD = """# BOM — lista części

## Mamy na stanie

| # | Część | Rola |
|---|---|---|
| 1 | **Tranzystor BC547B** — [do-sprawdzenia] | klucz |
| 2 | [Kondensator 100nF](https://x) | odsprzęganie |

## Do kupienia

| # | Część | Rola | ~Cena | Źródło |
|---|---|---|---|---|
| 1 | Peltier TEC1-12706 | chłodzenie | 20 zł | |
| 2 | | pusta linia | | |
"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    import asyncio

    asyncio.run(import_inventory(PartDbStore(sample()), store))
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
                "MEDIA_DIR": str(tmp_path / "media"),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def test_bom_markdown_tables_become_lines():
    lines = parse_bom_markdown(BOM_MD)
    assert [line["wanted"] for line in lines] == [
        "Tranzystor BC547B",
        "Kondensator 100nF",
        "Peltier TEC1-12706",
    ]
    assert [line["status"] for line in lines] == ["", "", "to_buy"]
    assert lines[0]["notes"] == "klucz"


def test_project_list_is_checked_against_the_inventory(client):
    made = client.post(
        "/api/hub/projects", json={"name": "Fume extractor", "goal": "quiet fan"}
    )
    assert made.status_code == 201
    pid = made.json()["id"]
    out = client.post(
        f"/api/hub/projects/{pid}/items",
        json={
            "items": [
                {"wanted": "BC547B", "qty": 1},
                {"wanted": "Flux capacitor 1.21 GW"},
            ]
        },
    ).json()
    states = {i["wanted"]: i["availability"]["state"] for i in out["items"]}
    assert states["Flux capacitor 1.21 GW"] == "missing"
    assert states["BC547B"] in {"have", "partly"}
    assert out["summary"]["lines"] == 2 and not out["ready"]
    # Mark the missing line "to buy": it shows on the shopping list.
    flux = next(i for i in out["items"] if i["wanted"].startswith("Flux"))
    client.patch(f"/api/hub/projects/items/{flux['id']}", json={"status": "to_buy"})
    client.patch(f"/api/hub/projects/{pid}", json={"state": "building"})
    shop = client.get("/api/hub/projects/shopping").json()["items"]
    assert [s["wanted"] for s in shop] == ["Flux capacitor 1.21 GW"] and shop[0][
        "decided"
    ]
    # Skipped lines leave the list and the summary.
    client.patch(f"/api/hub/projects/items/{flux['id']}", json={"status": "skip"})
    assert client.get("/api/hub/projects/shopping").json()["items"] == []
    listing = client.get("/api/hub/projects").json()["projects"]
    assert listing[0]["summary"]["skip"] == 1


def test_linked_line_counts_that_part(client):
    pid = client.post("/api/hub/projects", json={"name": "P"}).json()["id"]
    out = client.post(
        f"/api/hub/projects/{pid}/items",
        json={"wanted": "anything", "part_id": 126, "qty": 1},
    ).json()
    line = out["items"][0]
    assert line["availability"]["linked"] and line["availability"]["parts"] == [126]


def test_import_and_refusals(client):
    files = {"file": ("BOM.md", BOM_MD.encode(), "text/markdown")}
    imported = client.post(
        "/api/hub/projects/import", files=files, data={"name": "Extruder cooler"}
    )
    assert imported.status_code == 201, imported.text
    project = imported.json()
    assert project["name"] == "Extruder cooler" and len(project["items"]) == 3
    assert client.post("/api/hub/projects", json={"name": " "}).status_code == 409
    assert (
        client.patch(f"/api/hub/projects/{project['id']}", json={"state": "x"}).status_code
        == 409
    )
    assert client.get("/api/hub/projects/9999").status_code == 404
    empty = {"file": ("x.md", b"# nothing here", "text/markdown")}
    assert client.post("/api/hub/projects/import", files=empty).status_code == 409
    wrong = client.post(
        f"/api/hub/projects/{project['id']}/delete", json={"confirm": "nope"}
    )
    assert wrong.status_code == 409
    ok = client.post(
        f"/api/hub/projects/{project['id']}/delete", json={"confirm": "Extruder cooler"}
    )
    assert (
        ok.status_code == 200
        and client.get(f"/api/hub/projects/{project['id']}").status_code == 404
    )


async def test_mcp_project_tools(tmp_path, monkeypatch):
    from bom_agent import mcp_server
    from bom_agent.projects import ProjectBoard

    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_projects", lambda: ProjectBoard(store.path))
    assert "No projects yet" in await mcp_server.project_list()
    made = await mcp_server.project_create(
        "Blinker",
        "two LEDs",
        [{"wanted": "BC547B", "qty": 1}, {"wanted": "Unobtainium"}],
    )
    assert "PR1 Blinker [idea]" in made and "Unobtainium ×1 — missing" in made
    line = int(made.split("line ")[2].split(":")[0])
    after = await mcp_server.project_set_line(line, status="to_buy")
    assert "[to_buy]" in after
    assert (await mcp_server.project_list()).startswith("PR1 Blinker")
    assert "nie jeden" in await mcp_server.project_details("Nope")


def test_profile_section_lists_projects_being_built(tmp_path):
    from bom_agent.projects import ProjectBoard, profile_section

    store = SqliteStore(tmp_path / "hub.db")
    store.migrate()
    board = ProjectBoard(store.path)
    assert profile_section(board) == ""
    made = board.create("Fume extractor", "quiet fan", "building")
    board.add_items(
        made["id"], [{"wanted": "Fan 120 mm 12 V"}, {"wanted": "x", "status": "skip"}]
    )
    board.create("Old lamp", state="works")
    text = profile_section(board)
    assert (
        "**Fume extractor** [building] — quiet fan" in text
        and "needs: Fan 120 mm 12 V" in text
    )
    assert "Old lamp" not in text and "; x" not in text
