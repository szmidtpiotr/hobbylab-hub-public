"""The inventory interface, one set of tests for both implementations (stage 2).

Every test runs twice: on the Part-DB adapter (over a small in-memory Part-DB,
`tests/fake_partdb.py`) and on our SQLite store filled from the same data by
the importer. What a module sees must not depend on which store is underneath.
"""

import pytest

from bom_agent import digest, warsztat
from bom_agent.store import KEEP, Accuracy, MediaKind, StoreNotFound
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore, fold
from tests.fake_partdb import sample

BASE = "https://w.example"


@pytest.fixture(params=["partdb", "sqlite"])
async def store(request, tmp_path):
    source = PartDbStore(sample())
    if request.param == "partdb":
        return source
    target = SqliteStore(tmp_path / "hub.db", downloader=_no_network)
    await import_inventory(source, target)
    return target


async def _no_network(url):
    """Tests do not download from the internet."""
    return b"file", "application/pdf"


# --- reads ---------------------------------------------------------------------------


async def test_parts_carry_stock_boxes_and_labels(store):
    parts = {p.id: p for p in await store.list_parts()}
    assert sorted(parts) == [126, 127, 128]
    pir = parts[126]
    assert pir.labels == ["P412"]
    assert pir.stock[0].location.code == "A/A1"
    assert pir.stock[0].description == "z odzysku"
    assert pir.category.path == ("Moduły", "Czujniki")
    assert pir.main_photo.url.endswith("/api/intake/1/photo")
    assert parts[127].stock[0].accuracy is Accuracy.APPROX
    assert parts[127].mount == "THT"
    assert not parts[128].has_stock


async def test_detailed_part_has_parameters_offers_and_package(store):
    part = await store.get_part(126)
    assert [(p.name, p.value, p.typical, p.unit) for p in part.params] == [
        ("Napięcie", "5 V", 5, "V")
    ]
    assert part.offers[0].supplier == "Botland"
    assert part.offers[0].part_number == "MOD-1"
    assert (await store.get_part(127)).package == "TO-92"


async def test_missing_part_is_not_found(store):
    with pytest.raises(StoreNotFound):
        await store.get_part(999)


async def test_boxes_and_categories(store):
    boxes = {b.id: b for b in await store.list_locations()}
    assert boxes[11].label == "Karton A → Kuweta A1" and boxes[11].parent_id == 10
    categories = {c.id: c for c in await store.list_categories()}
    assert categories[2].parent_id == 1


async def test_modules_see_the_same_inventory(store):
    text = digest.build_digest(await store.list_parts())
    assert "HC-SR501 czujnik ruchu PIR" in text and "P412" in text
    snap = await warsztat.snapshot(store, BASE)
    rows = {r["id"]: r for r in snap["parts"]}
    assert rows[126]["locs"] == [{"box": 11, "n": 2}]
    card = await warsztat.part_card(store, 126, BASE)
    assert {"k": "Napięcie", "v": "5 V"} in card["tech"]
    assert card["shops"] == [{"url": "https://b.example/1", "name": "Botland"}]


# --- writes ----------------------------------------------------------------------------


async def test_part_fields_and_flags(store):
    await store.update_part(
        127, {"name": "BC547B", "mount": "SMD", "datasheet_na": True, "params": "45 V"}
    )
    part = await store.get_part(127)
    assert part.name == "BC547B" and part.mount == "SMD" and part.datasheet_na
    assert ("Parametry", "45 V") in [(p.name, p.value) for p in part.params]
    await store.update_part(127, {"datasheet_na": False, "params": ""})
    part = await store.get_part(127)
    assert not part.datasheet_na
    assert "Parametry" not in [p.name for p in part.params]


async def test_stock_add_move_and_delete(store):
    await store.add_stock(
        128, amount=3, accuracy=Accuracy.EXACT, location_id=11, label="P900"
    )
    part = await store.get_part(128, full=False)
    entry = part.stock[0]
    assert (entry.amount, entry.label, entry.location.id) == (3, "P900", 11)
    await store.update_stock(entry.id, amount=2, location_id=None, accuracy=KEEP)
    entry = (await store.get_part(128, full=False)).stock[0]
    assert entry.amount == 2 and entry.location is None
    fetched = await store.get_stock(entry.id)
    assert fetched.part_id == 128
    await store.delete_stock(entry.id)
    assert not (await store.get_part(128, full=False)).stock


async def test_stock_description_can_be_corrected(store):
    """The intake note on a stock entry ("type unknown…") gets out of date once
    the part is identified — it has to be editable (2026-11-19, P890)."""
    entry = (await store.get_part(126, full=False)).stock[0]
    await store.update_stock(entry.id, description="Д9М z kodu barwnego")
    again = (await store.get_part(126, full=False)).stock[0]
    assert again.description == "Д9М z kodu barwnego"
    assert again.label == "P412" and again.amount == entry.amount


async def test_bag_numbers_after_a_merge_stay_as_text(store):
    entry = (await store.get_part(126, full=False)).stock[0]
    await store.update_stock(entry.id, label="P412, P413")
    entry = (await store.get_part(126, full=False)).stock[0]
    assert entry.label is None and entry.note == "P412, P413"


async def test_new_part_with_photos_and_a_new_box(store):
    category = await store.create_category("Pamięci")
    part = await store.create_part("24C02", category.id, mpn="24C02", needs_review=True)
    refs = await store.attach_photos(part.id, [("Ujęcie 1", "u1"), ("Ujęcie 2", "u2")])
    assert len(refs) == 2
    fresh = await store.get_part(part.id, full=False)
    assert fresh.main_photo.url == "u1" and fresh.needs_review
    box = await store.create_location("Kuweta A2", 10)
    assert box.label == "Karton A → Kuweta A2"
    await store.rename_location(box.id, "Pamięci")
    assert (await store.get_location(box.id)).name == "Pamięci"


async def test_rating_replaces_the_previous_one(store):
    await store.set_rating(126, {"stars": 2, "why": "ogólnie"}, "2026-11-15")
    await store.set_rating(
        126, {"stars": 3, "why": "do Strażnika", "project": "Strażnik"}, "2026-11-15"
    )
    part = await store.get_part(126)
    assert (
        part.rated
        and part.rating["stars"] == 3
        and part.rating["project"] == "Strażnik"
    )


async def test_measurement_parameters_mark_the_part_measured(store):
    await store.add_params(
        127,
        [
            {"name": "hFE", "typical": 271, "unit": "", "group": "Pomiar testerem"},
            {
                "name": "Pomiar (tester)",
                "value": "ic-tester #90",
                "group": "Pomiar testerem",
            },
        ],
    )
    part = await store.get_part(127)
    assert part.measured
    assert ("hFE", "271") in [(p.name, p.value) for p in part.params]


async def test_offers_and_suppliers(store):
    made = await store.add_offer(
        128, None, "TME", part_number="ESP32-S3", url="https://t/1", price=12.5
    )
    assert made  # references of what was made; how many depends on the store
    names = [s.name for s in await store.list_suppliers()]
    assert "TME" in names
    offers = await store.list_offers(128)
    assert (offers[0].supplier, offers[0].part_number) == ("TME", "ESP32-S3")


async def test_media_list_and_delete(store):
    ref = await store.add_part_photo(128, "https://w.example/p.jpg", "Zdjęcie")
    assert ref
    media = await store.list_part_media(128)
    assert [m.name for m in media] == ["Zdjęcie"]
    by_part = await store.media_by_part()
    assert [m.name for m in by_part[128]] == ["Zdjęcie"]
    await store.delete_media(media[0].id)
    assert await store.list_part_media(128) == []
    url_ref = await store.add_media_from_url(
        128,
        "Datasheet",
        "https://d/x.pdf",
        MediaKind.DATASHEET,
        preview=False,
        warnings=[],
    )
    assert url_ref


async def test_delete_part(store):
    await store.delete_part(128)
    assert 128 not in [p.id for p in await store.list_parts()]


# --- our store only ----------------------------------------------------------------------


def test_folding_handles_polish_letters():
    assert fold("Złącze ŁĄCZNIK żółć") == "zlacze lacznik zolc"


async def test_search_finds_words_without_diacritics(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), target)
    assert await target.search("czujnik ruchu") == [126]
    assert await target.search("p412") == [126]
    assert await target.search("tranzystor bc547") == [127]
    assert await target.search("") == []


async def test_import_can_run_again(tmp_path):
    target = SqliteStore(tmp_path / "hub.db")
    first = await import_inventory(PartDbStore(sample()), target)
    second = await import_inventory(PartDbStore(sample()), target)
    assert first == second
    assert len(await target.list_parts()) == 3


async def test_search_is_part_of_the_interface(store):
    assert await store.search("czujnik ruchu") == [126]
    assert 127 in await store.search("TRANZYSTOR")


async def test_mcp_reading_tools(store, monkeypatch):
    from bom_agent import mcp_server

    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    found = await mcp_server.search_parts("czujnik")
    assert "#126" in found and "P412" in found
    details = await mcp_server.part_details("P412")
    assert "Napięcie: 5 V" in details and "Botland MOD-1" in details
    assert "Nie wiem" in await mcp_server.part_details("#999")


def test_switch_rewrites_partdb_addresses_in_the_intake_history(tmp_path):
    import json
    import sqlite3

    from bom_agent.intake.queue import IntakeItem
    from bom_agent.store.partdb import our_ref
    from bom_agent.switch import rewrite_refs

    assert our_ref("/api/part_lots/708") == "stock/708"
    assert our_ref("/api/parts/126") == "part/126"
    assert our_ref("part/126") == "part/126"
    from bom_agent.store.partdb import partdb_ref

    for old in ("/api/part_lots/708", "/api/parts/126", "/api/attachments/5"):
        assert partdb_ref(our_ref(old)) == old
    db = tmp_path / "bom.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE intake_item (id INTEGER PRIMARY KEY, partdb_refs TEXT)")
    conn.execute(
        "CREATE TABLE intake_proposal (id INTEGER PRIMARY KEY, partdb_refs TEXT, preview_json TEXT)"
    )
    conn.execute(
        "INSERT INTO intake_item VALUES (1, ?)",
        (json.dumps(["/api/parts/681", "/api/part_lots/708"]),),
    )
    conn.execute(
        "INSERT INTO intake_proposal VALUES (1, ?, ?)",
        (
            json.dumps(["/api/parts/681"]),
            json.dumps({"existing": {"name": "X", "iri": "/api/parts/5"}}),
        ),
    )
    conn.commit()
    conn.close()
    assert rewrite_refs(db) == {"intake_item": 1, "intake_proposal": 1}
    conn = sqlite3.connect(db)
    refs = json.loads(conn.execute("SELECT partdb_refs FROM intake_item").fetchone()[0])
    preview = json.loads(
        conn.execute("SELECT preview_json FROM intake_proposal").fetchone()[0]
    )
    assert refs == ["part/681", "stock/708"]
    assert preview["existing"]["iri"] == "part/5"
    # The archive still finds the part number in our references.
    item = IntakeItem.__new__(IntakeItem)
    object.__setattr__(item, "result", [{"name": "X"}])
    object.__setattr__(item, "partdb_refs", refs)
    assert IntakeItem.part_records(item) == [{"name": "X", "part_id": 681}]
