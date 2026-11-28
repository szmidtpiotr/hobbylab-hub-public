"""The Part-DB store adapter: Part-DB JSON in, our types out (stage 1)."""

import pytest

from bom_agent.partdb_client import PartDbNotFound
from bom_agent.store import (
    Accuracy,
    MediaKind,
    StoreError,
    StoreNotFound,
    location_code,
)
from bom_agent.store.partdb import (
    PartDbStore,
    location_from_partdb,
    part_from_partdb,
    stock_from_partdb,
)


def test_lot_amount_becomes_accuracy():
    assert stock_from_partdb({"amount": 4}).accuracy is Accuracy.EXACT
    assert stock_from_partdb({"amount": 200, "instock_unknown": True}).accuracy is (
        Accuracy.APPROX
    )
    assert stock_from_partdb({"amount": 0, "instock_unknown": True}).accuracy is (
        Accuracy.PRESENT
    )


def test_bag_number_comes_out_of_the_lot_comment():
    assert stock_from_partdb({"comment": "p412"}).label == "P412"
    other = stock_from_partdb({"comment": "kupione na Allegro"})
    assert other.label is None and other.note == "kupione na Allegro"


def test_lot_location_keeps_the_path_and_the_code():
    entry = stock_from_partdb(
        {
            "amount": 1,
            "storage_location": {
                "@id": "/api/storage_locations/11",
                "name": "Kuweta A3",
                "full_path": "Karton A → Kuweta A3",
            },
        }
    )
    assert entry.location.id == 11
    assert entry.location.path == ("Karton A", "Kuweta A3")
    assert entry.location.code == "A/A3"
    # A bare reference without a path: the box is known by id only.
    bare = stock_from_partdb({"storage_location": "/api/storage_locations/12"})
    assert bare.location.id == 12 and not bare.location.known


def test_tags_become_mount_and_no_datasheet():
    part = part_from_partdb(
        {"id": 1, "name": "R", "tags": "smd, datasheet-nie-dotyczy"}
    )
    assert part.mount == "SMD"
    assert part.datasheet_na is True
    assert part.tags == ("smd", "datasheet-nie-dotyczy")


def test_own_photos_are_urls_and_partdb_files_are_file_refs():
    part = part_from_partdb(
        {
            "id": 1,
            "name": "X",
            "master_picture_attachment": {
                "media_url": "https://w.example/api/intake/4/photo"
            },
            "attachments": [{"name": "Datasheet", "media_url": "/media/part/1/ds.pdf"}],
        }
    )
    assert part.main_photo.url == "https://w.example/api/intake/4/photo"
    assert part.media[0].file_ref == "/media/part/1/ds.pdf"
    assert part.media[0].kind is MediaKind.DATASHEET


def test_rating_and_measurement_groups_are_unpacked():
    raw = {"id": 5, "name": "LM358", "parameters": [{"name": "Przydatność"}]}
    listed = part_from_partdb(raw)
    assert listed.rated is True and listed.rating is None and not listed.detailed

    detailed = part_from_partdb(
        raw,
        parameters=[
            {
                "name": "Przydatność",
                "group": "Ocena",
                "value_typical": 3,
                "value_text": "★★★ — do ic-testera",
            },
            {"name": "Vf", "group": "Pomiar testerem", "value_text": "0.6 V"},
            {"name": "Napięcie", "formatted": "5 V"},
        ],
        orders=[
            {
                "supplier": {"name": "TME"},
                "supplier_product_url": "https://tme.example/x",
            }
        ],
    )
    assert detailed.rating["stars"] == 3
    assert [p.name for p in detailed.params] == ["Vf", "Napięcie"]  # no rating group
    assert detailed.measured is True
    assert detailed.offers[0].supplier == "TME"


def test_location_without_full_path_uses_its_name():
    box = location_from_partdb({"id": 3, "name": "Szafka narzędziowa"})
    assert box.path == ("Szafka narzędziowa",)
    assert box.code == "Szafka narzędziowa"
    assert location_code(()) == "?"


class StubClient:
    async def get_part(self, part_id):
        if int(part_id) != 1:
            raise PartDbNotFound("nie ma", status=404)
        return {
            "id": 1,
            "name": "ESP32",
            "parameters": [{"@id": "/api/parameters/5"}, {"@id": "/api/parameters/6"}],
            "orderdetails": [{"@id": "/api/orderdetails/9"}],
        }

    async def list_attachment_types(self):
        return []

    async def get(self, iri):
        if iri.endswith("/6"):
            raise RuntimeError("one broken parameter")
        if "parameters" in iri:
            return {"name": "Napięcie", "formatted": "3.3 V"}
        return {
            "supplier": {"name": "Botland"},
            "supplier_product_url": "https://b.example",
        }


async def test_get_part_reads_details_and_skips_a_broken_parameter():
    part = await PartDbStore(StubClient()).get_part(1)
    assert part.detailed
    assert [p.value for p in part.params] == ["3.3 V"]
    assert part.offers[0].url == "https://b.example"


async def test_missing_part_is_a_store_not_found():
    with pytest.raises(StoreNotFound) as err:
        await PartDbStore(StubClient()).get_part(2)
    assert isinstance(err.value, StoreError) and err.value.status == 404


# --- writes ----------------------------------------------------------------------


class RecordingClient:
    def __init__(self):
        self.calls = []

    async def get_part(self, part_id):
        return {
            "id": part_id,
            "name": "BC547",
            "tags": "SMD",
            "parameters": [{"@id": "/api/parameters/3"}],
        }

    async def get(self, iri):
        return {"@id": iri, "name": "Parametry", "value_text": "old"}

    async def patch(self, iri, payload):
        self.calls.append(("patch", iri, payload))
        return payload

    async def create_part_lot(self, payload):
        self.calls.append(("new_lot", payload))

    async def update_part_lot(self, lot_id, payload):
        self.calls.append(("lot", lot_id, payload))

    async def delete(self, iri):
        self.calls.append(("delete", iri))

    async def create(self, resource, payload):
        self.calls.append(("create", resource, payload))
        return {"@id": f"/api/{resource}/8", "id": 8, **payload}


async def test_update_part_turns_mount_and_no_datasheet_into_tags():
    client = RecordingClient()
    await PartDbStore(client).update_part(
        1, {"mount": "THT", "datasheet_na": True, "params": "50 V"}
    )
    assert client.calls[0] == (
        "patch",
        "/api/parts/1",
        {"tags": "THT,datasheet-nie-dotyczy"},
    )
    assert client.calls[1] == ("patch", "/api/parameters/3", {"value_text": "50 V"})


async def test_stock_writes_map_accuracy_and_location():
    client = RecordingClient()
    store = PartDbStore(client)
    await store.add_stock(1, amount=0, accuracy=Accuracy.PRESENT, location_id=50)
    assert client.calls[-1] == (
        "new_lot",
        {
            "part": "/api/parts/1",
            "storage_location": "/api/storage_locations/50",
            "amount": 0,
            "instock_unknown": True,
        },
    )
    await store.update_stock(10, location_id=None)
    assert client.calls[-1] == ("lot", 10, {"storage_location": None})
    await store.update_stock(10, amount=3)  # accuracy untouched
    assert client.calls[-1] == ("lot", 10, {"amount": 3})


async def test_new_box_comes_back_as_a_location():
    client = RecordingClient()
    box = await PartDbStore(client).create_location("Kuweta A2", 50)
    assert client.calls[-1] == (
        "create",
        "storage_locations",
        {"name": "Kuweta A2", "parent": "/api/storage_locations/50"},
    )
    assert box.id == 8 and box.name == "Kuweta A2"


class CommitClient(RecordingClient):
    async def create_part(self, payload):
        self.calls.append(("new_part", payload))
        return {"@id": "/api/parts/77", "id": 77, **payload}

    async def create_part_lot(self, payload):
        self.calls.append(("new_lot", payload))
        return {"@id": "/api/part_lots/5", "id": 5, **payload}

    async def list_attachment_types(self):
        return [{"@id": "/api/attachment_types/2", "name": "Zdjęcie"}]

    async def create_attachment(self, payload):
        self.calls.append(("attach", payload))
        return {"@id": f"/api/attachments/{len(self.calls)}"}


async def test_new_part_stock_and_photos_come_back_as_references():
    client = CommitClient()
    store = PartDbStore(client)
    part = await store.create_part("BC547", 3, mpn="BC547B", needs_review=True)
    assert part.id == 77 and part.ref == "/api/parts/77"
    assert client.calls[-1] == (
        "new_part",
        {
            "name": "BC547",
            "category": "/api/categories/3",
            "manufacturer_product_number": "BC547B",
            "needs_review": True,
        },
    )

    ref = await store.add_stock(
        77, amount=200, accuracy=Accuracy.APPROX, label="P412", note=""
    )
    assert ref == "/api/part_lots/5"
    assert client.calls[-1][1] == {
        "part": "/api/parts/77",
        "amount": 200,
        "instock_unknown": True,
        "description": "",
        "comment": "P412",
    }

    refs = await store.attach_photos(77, [("Zdjęcie 1", "u1"), ("Zdjęcie 2", "u2")])
    assert len(refs) == 2
    assert client.calls[-1] == (
        "patch",
        "/api/parts/77",
        {"master_picture_attachment": refs[0]},
    )


async def test_plain_field_change_is_one_patch_without_reading_the_part():
    client = RecordingClient()
    await PartDbStore(client).update_part(4, {"needs_review": True})
    assert client.calls == [("patch", "/api/parts/4", {"needs_review": True})]


class LotClient(RecordingClient):
    async def get(self, iri):
        if "part_lots" in iri:
            return {
                "@id": iri,
                "id": 9,
                "amount": 2,
                "comment": "P10, P701",
                "part": "/api/parts/100",
                "storage_location": "/api/storage_locations/17",
            }
        return {
            "@id": iri,
            "id": 17,
            "name": "P1-01",
            "full_path": "Odzysk → Pudełko 1 → P1-01",
        }


async def test_single_stock_entry_brings_its_box_path_and_part():
    entry = await PartDbStore(LotClient()).get_stock(9)
    assert entry.part_id == 100
    assert entry.location.path == ("Odzysk", "Pudełko 1", "P1-01")
    assert entry.ref == "/api/part_lots/9"
    # Two bag numbers after a merge are not one label — they stay as the note.
    assert entry.label is None and entry.note == "P10, P701"


async def test_bag_numbers_are_written_to_the_lot_comment():
    client = RecordingClient()
    await PartDbStore(client).update_stock(9, label="P10, P701")
    assert client.calls[-1] == ("lot", 9, {"comment": "P10, P701"})
