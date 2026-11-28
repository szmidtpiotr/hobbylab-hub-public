"""Two parts that turn out to be one thing are merged (Piotr, 2026-11-22):
everything the source has goes to the target, the source goes away, and the
whole operation is one entry in the history that can be undone."""

import pytest
from fastapi.testclient import TestClient

from bom_agent import warsztat_edit as edit
from bom_agent.store import Accuracy, StoreRefused
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample

# The sample: 126 = PIR module (bag P412, photo, parameter "Napięcie", a shop
# link, category 2); 127 = BC547B (200 loose, no photo); 128 = ESP32-S3, empty.


@pytest.fixture
async def store(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    return target


async def test_merge_moves_stock_photos_params_and_links_and_removes_the_source(store):
    moved = await store.merge_parts(126, 127)

    assert 126 not in [p.id for p in await store.list_parts()]
    part = await store.get_part(127)
    assert sorted(float(s.amount) for s in part.stock) == [2, 200]
    assert part.labels == ["P412"]  # the bag keeps its number
    assert part.main_photo is not None  # the target had no photo of its own
    assert [p.name for p in part.params] == ["Napięcie"]
    assert [o.part_number for o in part.offers] == ["MOD-1"]
    assert moved["stock"] == 1 and moved["media"] == 1
    # The source's words find the part that stayed; the source is gone from search.
    assert await store.search("P412") == [127]


async def test_the_target_keeps_its_own_values_and_takes_only_what_it_lacks(store):
    await store.update_part(127, {"description": "mój opis"})
    await store.update_part(126, {"mpn": "HC-SR501", "params": "5 V"})
    await store.update_part(127, {"params": "45 V"})
    await store.set_rating(126, {"stars": 1, "why": "z drugiej"}, "2026-11-22")
    await store.set_rating(127, {"stars": 3, "why": "własna"}, "2026-11-22")

    await store.merge_parts(126, 127)

    part = await store.get_part(127)
    assert part.description == "mój opis"  # not overwritten
    assert part.mpn == "BC547B"
    assert part.rating["why"] == "własna"
    texts = {p.name: p.text for p in part.params}
    assert texts["Parametry"] == "45 V" and "Napięcie" in texts


async def test_empty_fields_of_the_target_are_filled_from_the_source(store):
    await store.merge_parts(126, 128)
    part = await store.get_part(128)
    assert part.description == "Pasywny czujnik podczerwieni"
    assert part.mpn == "ESP32-S3"


async def test_a_second_main_photo_does_not_replace_the_targets(store):
    await store.attach_photos(127, [("Zdjęcie własne", "https://w.example/api/intake/9/photo")])
    own = (await store.get_part(127)).main_photo
    await store.merge_parts(126, 127)
    part = await store.get_part(127)
    assert part.main_photo.id == own.id
    assert len([m for m in part.media if m.image]) == 2


async def test_project_lines_follow_the_part(store):
    conn = store.connect()
    conn.execute("INSERT INTO project (id, name) VALUES (1, 'Lampka')")
    conn.execute(
        "INSERT INTO project_item (project_id, wanted, part_id) VALUES (1, 'PIR', 126)"
    )
    conn.commit()
    conn.close()
    await store.merge_parts(126, 127)
    conn = store.connect()
    assert [r["part_id"] for r in conn.execute("SELECT part_id FROM project_item")] == [127]
    conn.close()


async def test_undo_brings_the_source_back_with_everything(store):
    before = await store.get_part(127)
    await store.merge_parts(126, 127)
    entry = (await store.history())[0]
    assert entry["reason"] == "scalenie #126 → #127"

    await store.undo(entry["batch"])

    source = await store.get_part(126)
    assert source.labels == ["P412"] and source.main_photo is not None
    assert [p.name for p in source.params] == ["Napięcie"]
    assert [o.part_number for o in source.offers] == ["MOD-1"]
    target = await store.get_part(127)
    assert [float(s.amount) for s in target.stock] == [200]
    assert target.main_photo is None and target.description == before.description
    assert await store.search("P412") == [126]


async def test_a_part_is_not_merged_with_itself_or_with_a_missing_one(store):
    with pytest.raises(edit.EditError, match="nią samą"):
        await edit.merge_parts(store, 126, 126)
    with pytest.raises(Exception, match="Nie ma części"):
        await edit.merge_parts(store, 126, 9999)
    assert (await store.get_part(126)).labels == ["P412"]


async def test_the_partdb_copy_refuses():
    with pytest.raises(StoreRefused):
        await PartDbStore(sample()).merge_parts(126, 127)


async def test_api_merges_and_answers_with_the_card_that_stays(store, tmp_path):
    from bom_agent.config import load_settings
    from bom_agent.db import Database
    from bom_agent.intake.queue import IntakeQueue
    from bom_agent.web import create_app

    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as client:
        assert client.post("/api/warsztat/parts/126/merge", json={"into": 126}).status_code == 409
        assert client.post("/api/warsztat/parts/126/merge", json={}).status_code == 422
        assert client.post("/api/warsztat/parts/126/merge", json={"into": 9999}).status_code == 404
        out = client.post("/api/warsztat/parts/126/merge", json={"into": 127})
        assert out.status_code == 200, out.text
        body = out.json()
        assert body["id"] == 127 and body["merged"] == 126 and body["batch"]
        assert client.get("/api/warsztat/parts/126").status_code == 404
        assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
        assert client.get("/api/warsztat/parts/126").status_code == 200
