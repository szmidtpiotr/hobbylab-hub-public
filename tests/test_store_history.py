"""History of changes with undo (stage 3) — our own store only."""

import pytest

from bom_agent.store import Accuracy, StoreRefused
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def test_import_leaves_no_history(store):
    assert await store.history() == []


async def test_a_change_is_recorded_with_who_and_what(store):
    await store.update_part(126, {"name": "PIR HC-SR501"})
    (entry,) = await store.history()
    assert entry["actor"] == "person"
    change = entry["changes"][0]
    assert (change["entity"], change["id"], change["op"]) == ("part", 126, "update")
    assert change["fields"]["name"] == ["HC-SR501 czujnik ruchu PIR", "PIR HC-SR501"]


async def test_undo_restores_the_field_and_is_itself_recorded(store):
    await store.update_part(126, {"name": "PIR HC-SR501", "mount": "THT"})
    batch = (await store.history())[0]["batch"]
    await store.undo(batch)
    part = await store.get_part(126)
    assert part.name == "HC-SR501 czujnik ruchu PIR" and part.mount == ""
    assert (await store.history())[0]["reason"] == f"cofnięcie {batch}"
    assert await store.search("czujnik ruchu") == [126]


async def test_undo_brings_a_deleted_part_back_with_stock_and_photos(store):
    await store.delete_part(126)
    batch = (await store.history())[0]["batch"]
    await store.undo(batch)
    part = await store.get_part(126)
    assert part.labels == ["P412"] and part.main_photo is not None
    assert [p.name for p in part.params] == ["Napięcie"]


async def test_undo_is_refused_when_a_later_change_touched_the_same_row(store):
    entry = (await store.get_part(127, full=False)).stock[0]
    await store.update_stock(entry.id, amount=150, accuracy=Accuracy.EXACT)
    first = (await store.history())[0]["batch"]
    await store.update_stock(entry.id, amount=149)
    with pytest.raises(StoreRefused, match="później"):
        await store.undo(first)
    newest = (await store.history())[0]["batch"]
    await store.undo(newest)
    await store.undo(first)
    entry = (await store.get_part(127, full=False)).stock[0]
    assert (entry.amount, entry.accuracy) == (200, Accuracy.APPROX)


async def test_agent_changes_carry_the_agent_and_can_be_filtered(tmp_path, store):
    agent = SqliteStore(store.path, actor="agent")
    await agent.set_rating(126, {"stars": 3, "why": "x"}, "2026-11-15")
    await store.update_part(127, {"notes": "ręcznie"})
    assert [e["actor"] for e in await store.history(actor="agent")] == ["agent"]


async def test_partdb_has_no_undo():
    with pytest.raises(StoreRefused):
        await PartDbStore(sample()).undo("abc")


async def test_web_history_and_undo(tmp_path):
    from fastapi.testclient import TestClient

    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    hub = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), hub)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(tmp_path / "hub.db"),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/warsztat/parts/126", json={"notes": "nowa uwaga"}
            ).status_code
            == 200
        )
        entries = client.get("/api/history").json()["entries"]
        assert entries[0]["changes"][0]["fields"]["notes"] == ["", "nowa uwaga"]
        assert (
            client.post(f"/api/history/{entries[0]['batch']}/undo").status_code == 200
        )
        assert client.get("/api/warsztat/parts/126").json()["notes"] == ""
        assert client.post("/api/history/nie-ma/undo").status_code == 404
        # Part-DB unreachable (it is stopped after stage 4) is not a fault here.
        health = client.get("/health").json()
        assert health["status"] == "ok" and health["store"] == "sqlite" and health["parts"] == 3


async def test_mcp_recent_changes(store, monkeypatch):
    from bom_agent import mcp_server

    agent = SqliteStore(store.path, actor="agent")
    await agent.update_part(126, {"notes": "od agenta"})
    monkeypatch.setattr(mcp_server, "get_store", lambda: agent)
    text = await mcp_server.recent_changes(only_agent=True)
    assert "agent" in text and "notes: '' → 'od agenta'" in text


async def test_files_from_a_url_are_downloaded_and_served(tmp_path):
    async def fake_download(url):
        return b"%PDF-1.4 test", "application/pdf"

    hub = SqliteStore(tmp_path / "hub.db", downloader=fake_download)
    await import_inventory(PartDbStore(sample()), hub)
    from bom_agent.store import MediaKind

    warnings = []
    await hub.add_media_from_url(
        128,
        "Datasheet (LCSC C1)",
        "https://x/ds.pdf",
        MediaKind.DATASHEET,
        preview=False,
        warnings=warnings,
    )
    (media,) = await hub.list_part_media(128)
    assert warnings == [] and media.url is None and media.file_ref.endswith(".pdf")
    assert media.source_url == "https://x/ds.pdf"
    data, kind = await hub.read_file(media.file_ref)
    assert data.startswith(b"%PDF") and kind == "application/pdf"


async def test_a_failed_download_keeps_the_link_and_warns(tmp_path):
    async def broken(url):
        raise RuntimeError("404")

    hub = SqliteStore(tmp_path / "hub.db", downloader=broken)
    await import_inventory(PartDbStore(sample()), hub)
    from bom_agent.store import MediaKind

    warnings = []
    await hub.add_media_from_url(
        128, "Zdjęcie", "https://x/p.jpg", MediaKind.PHOTO, warnings=warnings
    )
    (media,) = await hub.list_part_media(128)
    assert media.url == "https://x/p.jpg" and "nie udało się pobrać" in warnings[0]


async def test_saving_the_same_value_is_not_listed(store):
    await store.update_part(126, {"notes": ""})
    assert await store.history() == []


async def test_parameters_keep_their_source_and_the_card_shows_it(store):
    from bom_agent import warsztat

    await store.add_params(126, [{"name": "Prąd", "typical": 2, "unit": "A"}], source="supplier:TME")
    await store.add_params(126, [{"name": "Uwaga", "value": "x"}])  # no source given
    card = await warsztat.part_card(store, 126, "")
    src = {p["name"]: p["src"] for p in card["params"]}
    assert src["Prąd"] == {"kind": "supplier", "name": "TME"}
    assert src["Uwaga"] is None and src["Napięcie"] is None  # old / imported: no label
    agent = SqliteStore(store.path, actor="agent")
    await agent.update_part(126, {"params": "50 V"})
    part = await store.get_part(126)
    assert next(p for p in part.params if p.name == "Parametry").source == "agent"


async def test_history_of_one_part_has_only_its_operations(store):
    await store.update_part(126, {"name": "PIR HC-SR501"})
    other = next(p.id for p in await store.list_parts() if p.id != 126)
    await store.update_part(other, {"name": "Inna nazwa"})
    mine = await store.history(part_id=126)
    assert [c["id"] for e in mine for c in e["changes"]] == [126]
    assert len(await store.history()) == 2
