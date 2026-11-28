"""Odzysk z płytek: przegródki tymczasowe i odkładanie (ADR-027) — na udawanym Part-DB."""

import pytest

from bom_agent.store.partdb import PartDbStore
from bom_agent import recovery as rec
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue


def loc(i, name, path, parent=None):
    return {
        "@id": f"/api/storage_locations/{i}",
        "id": i,
        "name": name,
        "full_path": path,
        "parent": f"/api/storage_locations/{parent}" if parent else None,
    }


class FakePartDb:
    def __init__(self):
        self.locations = [
            loc(9, "Odzysk", "Odzysk"),
            loc(16, "Pudełko 1", "Odzysk → Pudełko 1", 9),
            loc(17, "P1-01", "Odzysk → Pudełko 1 → P1-01", 16),
            loc(21, "EEPROM", "EEPROM"),
            loc(30, "Złącza", "Złącza"),
        ]
        self.categories = [{"@id": "/api/categories/5", "id": 5, "name": "Pamięci"}]
        self.parts = {
            674: {
                "@id": "/api/parts/674",
                "id": 674,
                "name": "Transformator NS692417",
                "category": {"@id": "/api/categories/7", "id": 7},
                "partLots": [
                    {"@id": "/api/part_lots/701", "id": 701, "amount": 1, "instock_unknown": False,
                     "comment": "P700", "storage_location": self.locations[2]},
                ],
            },
            100: {
                "@id": "/api/parts/100",
                "id": 100,
                "name": "24C02",
                "category": {"@id": "/api/categories/5", "id": 5},
                "partLots": [
                    {"@id": "/api/part_lots/200", "id": 200, "amount": 3, "instock_unknown": False,
                     "comment": "P10", "storage_location": self.locations[3]},
                ],
            },
        }
        self.calls = []
        self.next_id = 1000

    # --- odczyt
    async def list_storage_locations(self):
        return self.locations

    async def list_categories(self):
        return self.categories

    async def list_parts(self):
        return list(self.parts.values())

    async def get(self, path):
        tail = int(path.rstrip("/").rsplit("/", 1)[-1])
        if "part_lots" in path:
            for part in self.parts.values():
                for lot in part["partLots"]:
                    if lot["id"] == tail:
                        return {**lot, "part": part["@id"]}
            raise KeyError(path)
        if "storage_locations" in path:
            return next(l for l in self.locations if l["id"] == tail)
        return self.parts[tail]

    async def get_part(self, part_id):  # the real client: GET parts/{id}
        return self.parts[int(part_id)]

    # --- zapis
    async def create(self, resource, payload):
        self.next_id += 1
        self.calls.append(("create", resource, payload))
        obj = {"@id": f"/api/{resource}/{self.next_id}", "id": self.next_id, **payload}
        if resource == "storage_locations":
            parent = payload.get("parent")
            parent_path = next((l["full_path"] for l in self.locations if l["@id"] == parent), None)
            obj["full_path"] = f"{parent_path} → {payload['name']}" if parent_path else payload["name"]
            self.locations.append(obj)
        return obj

    async def update_part_lot(self, lot_id, payload):
        self.calls.append(("lot", lot_id, payload))
        for part in self.parts.values():
            for lot in part["partLots"]:
                if lot["id"] == lot_id:
                    lot.update(payload)
                    if "storage_location" in payload:
                        lot["storage_location"] = next(
                            l for l in self.locations if l["@id"] == payload["storage_location"]
                        )

    async def delete(self, iri):
        self.calls.append(("delete", iri))
        lot_id = int(iri.rsplit("/", 1)[-1])
        for part in self.parts.values():
            part["partLots"] = [l for l in part["partLots"] if l["id"] != lot_id]


@pytest.fixture
def queue(tmp_path):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    return IntakeQueue(db, tmp_path / "photos")


def test_slot_names_normalize():
    assert rec.normalize_slot("1-4")[0] == "P1-04"
    assert rec.normalize_slot("#2-12")[0] == "P2-12"
    assert rec.normalize_slot("p1-01")[0] == "P1-01"
    with pytest.raises(rec.RecoveryError):
        rec.normalize_slot("A3")


async def test_slots_combine_queue_and_partdb_and_suggest_first_free(queue):
    client = FakePartDb()
    await queue.add_photo(b"x", location_hint="P1-03",
                          recovery={"photo": "Z263", "k": 11, "name": "SPI flash"})
    state = await rec.slots(queue, PartDbStore(client))
    by_slot = {e["slot"]: e for e in state["slots"]}
    assert by_slot["P1-01"]["stage"] == "place"       # transformator: zatwierdzony, leży
    assert by_slot["P1-03"]["stage"] == "check"       # pamięć: do sprawdzenia
    assert state["suggestion"] == "P1-02"             # dziura po środku wraca do obiegu


async def test_taken_slot_is_refused(queue):
    client = FakePartDb()
    with pytest.raises(rec.SlotTaken):
        await rec.check_free(queue, PartDbStore(client), "1-1")
    assert await rec.check_free(queue, PartDbStore(client), "1-2") == "P1-02"


async def test_rejected_item_frees_its_slot(queue):
    client = FakePartDb()
    item = await queue.add_photo(b"x", location_hint="P1-02", recovery={"photo": "Z1", "k": 1})
    await queue.reject(item.id, "uszkodzony")
    state = await rec.slots(queue, PartDbStore(client))
    assert "P1-02" not in state["used"]


async def test_ensure_slot_creates_missing_box_and_slot():
    client = FakePartDb()
    slot = await rec.ensure_slot(PartDbStore(client), "2-3")
    assert slot.label == "Odzysk → Pudełko 2 → P2-03"
    again = await rec.ensure_slot(PartDbStore(client), "P2-03")
    assert again.id == slot.id


async def test_place_moves_lot_when_part_not_in_target_box():
    client = FakePartDb()
    result = await rec.place(PartDbStore(client), 701, box_id=30)
    assert result["merged"] is False
    assert client.parts[674]["partLots"][0]["storage_location"]["id"] == 30


async def test_place_sums_into_existing_lot_and_drops_temp_lot():
    client = FakePartDb()
    client.parts[100]["partLots"].append(
        {"@id": "/api/part_lots/702", "id": 702, "amount": 2, "instock_unknown": False,
         "comment": "P701", "storage_location": client.locations[2]}
    )
    result = await rec.place(PartDbStore(client), 702, box_id=21)
    assert result["merged"] is True
    lots = client.parts[100]["partLots"]
    assert [l["id"] for l in lots] == [200]
    assert lots[0]["amount"] == 5
    assert lots[0]["comment"] == "P10, P701"


async def test_place_refuses_lot_outside_recovery():
    client = FakePartDb()
    with pytest.raises(rec.RecoveryError):
        await rec.place(PartDbStore(client), 200, box_id=30)


async def test_destinations_offer_same_similar_and_new():
    client = FakePartDb()
    client.parts[100]["partLots"].append(
        {"@id": "/api/part_lots/702", "id": 702, "amount": 1, "instock_unknown": False,
         "storage_location": client.locations[2]}
    )
    client.parts[101] = {
        "@id": "/api/parts/101", "id": 101, "name": "W25Q32",
        "category": {"@id": "/api/categories/5", "id": 5},
        "partLots": [{"@id": "/api/part_lots/300", "id": 300, "amount": 1,
                      "storage_location": client.locations[2]}],
    }
    same = await rec.destinations(PartDbStore(client), 702)
    assert same["options"][0]["kind"] == "same" and same["options"][0]["box_id"] == 21
    other = await rec.destinations(PartDbStore(client), 300)
    kinds = [o["kind"] for o in other["options"]]
    assert kinds[0] == "similar" and other["options"][0]["box_id"] == 21
    assert other["options"][-1] == {"box_id": None, "new_name": "Pamięci", "kind": "new",
                                    "why": "nowe pudełko na tę kategorię"}


async def test_source_status_tracks_items_of_one_board(queue):
    client = FakePartDb()
    await queue.add_photo(b"x", location_hint="P1-02", recovery={"photo": "Z263", "k": 11})
    await queue.add_photo(b"x", location_hint="P1-04", recovery={"photo": "Z999", "k": 1})
    status = await rec.source_status(queue, PartDbStore(client), "Z263")
    assert [(i["k"], i["stage"], i["slot"]) for i in status["items"]] == [(11, "check", "P1-02")]


# --- API: wysyłka z Kadru -------------------------------------------------------

JPEG = b"\xff\xd8\xff\xe0" + b"udawany jpeg" * 10


class ApiPartDb(FakePartDb):
    async def ping(self):
        from bom_agent.partdb_client import PartDbStatus

        return PartDbStatus(reachable=True, authorized=True, total_parts=2)

    async def aclose(self):  # pragma: no cover
        pass


@pytest.fixture
def api(tmp_path):
    from fastapi.testclient import TestClient

    from bom_agent.config import load_settings
    from bom_agent.web import create_app

    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "tcp_test"}),
        client=ApiPartDb(),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as tc:
        yield tc


def send(api, slot, k=11):
    import json

    return api.post(
        "/api/intake/photo",
        files={"photo": ("Z263-K11.jpg", JPEG, "image/jpeg")},
        data={"location_hint": slot,
              "recovery": json.dumps({"photo": "Z263", "k": k, "name": "Pamięć SPI flash"})},
    )


def test_recovery_upload_lands_in_queue_with_slot(api):
    response = send(api, "1-2")
    assert response.status_code == 201
    item = response.json()
    assert item["location_hint"] == "P1-02"
    assert item["recovery"]["slot"] == "P1-02" and item["recovery"]["k"] == 11
    slots = api.get("/api/recovery/slots").json()
    assert slots["suggestion"] == "P1-03"


def test_recovery_upload_to_taken_slot_is_409(api):
    assert send(api, "P1-02").status_code == 201
    second = send(api, "P1-02", k=12)
    assert second.status_code == 409
    assert "P1-02" in second.json()["detail"]
    assert send(api, "P1-01").status_code == 409   # tu leży zatwierdzony transformator


def test_recovery_source_status_endpoint(api):
    send(api, "P1-02")
    status = api.get("/api/recovery/source/Z263").json()
    assert status["items"][0]["stage"] == "check"


# --- dokładanie takiej samej sztuki i podpowiedź pudełka ---------------------------

async def test_join_adds_shot_and_quantity_to_item_in_check(queue):
    client = FakePartDb()
    item = await queue.add_photo(b"k1", location_hint="P1-05",
                                 recovery={"photo": "Z263", "k": 1, "qty": 1, "name": "USB 3.0"})
    result = await rec.join(queue, PartDbStore(client), "1-5", b"k2", {"photo": "Z263", "k": 2, "qty": 1})
    assert result["stage"] == "check" and result["qty"] == 2
    after = await queue.get(item.id)
    assert len(after.shots) == 2
    assert after.recovery["extra"] == [{"photo": "Z263", "k": 2, "qty": 1}]
    status = await rec.source_status(queue, PartDbStore(client), "Z263")
    assert sorted(i["k"] for i in status["items"]) == [1, 2]


async def test_join_into_lot_waiting_for_placing_raises_amount(queue):
    client = FakePartDb()
    result = await rec.join(queue, PartDbStore(client), "P1-01", b"", {"photo": "Z263", "k": 9, "qty": 2})
    assert result["stage"] == "place"
    assert client.parts[674]["partLots"][0]["amount"] == 3


async def test_join_into_empty_slot_is_refused(queue):
    with pytest.raises(rec.RecoveryError):
        await rec.join(queue, PartDbStore(FakePartDb()), "P1-09", b"", {"photo": "Z1", "k": 1})


async def test_box_hint_from_agent_points_to_existing_box_or_names_new_one(queue):
    client = FakePartDb()
    item = await queue.add_photo(b"x", location_hint="P1-02", recovery={"photo": "Z1", "k": 1})
    client.parts[674]["partLots"][0]["comment"] = item.label
    await queue.update_recovery(item.id, {**item.recovery, "box_hint": "eeprom"})
    d = await rec.destinations(PartDbStore(client), 701, queue)
    assert d["options"][0] == {"box_id": 21, "path": "EEPROM", "kind": "agent",
                               "agent": True, "why": "podpowiedź asystenta przy rozpoznaniu"}
    await queue.update_recovery(item.id, {**item.recovery, "box_hint": "Interfejsy i izolatory"})
    d = await rec.destinations(PartDbStore(client), 701, queue)
    assert d["options"][0]["new_name"] == "Interfejsy i izolatory"
    assert d["options"][0]["agent"] is True, "the screen marks the assistant's pick"


# --- rzecz dodana ręcznie w Warsztacie do przegródki odzysku ----------------------

def test_slot_from_hint_recognizes_only_recovery_slots():
    assert rec.slot_from_hint("P1-05") == "P1-05"
    assert rec.slot_from_hint("p1-7") == "P1-07"
    assert rec.slot_from_hint("Odzysk/1/P1-02") == "P1-02"
    assert rec.slot_from_hint("Odzysk → Pudełko 1 → P1-03") == "P1-03"
    assert rec.slot_from_hint("A/A1") is None
    assert rec.slot_from_hint("EEPROM") is None
    assert rec.slot_from_hint("1-4") is None


async def test_manual_item_assigned_to_slot_occupies_it(queue):
    client = FakePartDb()
    item = await queue.add_photo(b"x")
    item = await rec.assign_slot(queue, PartDbStore(client), item.id, "P1-05")
    assert item.location_hint == "P1-05" and item.recovery == {"manual": True, "slot": "P1-05"}
    state = await rec.slots(queue, PartDbStore(client))
    assert "P1-05" in state["used"]
    # ta sama rzecz może zostać przypisana ponownie do swojej przegródki
    await rec.assign_slot(queue, PartDbStore(client), item.id, "P1-05")
    other = await queue.add_photo(b"y")
    with pytest.raises(rec.SlotTaken):
        await rec.assign_slot(queue, PartDbStore(client), other.id, "P1-05")


async def test_bag_item_does_not_occupy_a_slot(queue):
    client = FakePartDb()
    await queue.add_photo(b"x", location_hint=None, recovery={"photo": "Z1", "k": 3, "bag": True, "slot": None})
    state = await rec.slots(queue, PartDbStore(client))
    assert all(e["slot"] for e in state["slots"])
    status = await rec.source_status(queue, PartDbStore(client), "Z1")
    assert status["items"][0]["stage"] == "check" and status["items"][0]["slot"] is None


def test_bag_upload_skips_slot_check(api):
    import json

    r = api.post("/api/intake/photo", files={"photo": ("w.jpg", JPEG, "image/jpeg")},
                 data={"recovery": json.dumps({"photo": "Z263", "k": 20, "name": "Wentylator", "bag": True})})
    assert r.status_code == 201
    item = r.json()
    assert item["location_hint"] is None and item["recovery"]["bag"] is True and item["label"].startswith("P")


def test_first_free_moves_to_next_box_and_reports_full():
    boxes = [{"box": 1, "slots": 2}, {"box": 2, "slots": 3}]
    assert rec.first_free({"P1-01", "P1-02"}, boxes) == "P2-01"
    assert rec.first_free({"P1-01"}, boxes) == "P1-02"
    assert rec.first_free({"P1-01", "P1-02", "P2-01", "P2-02", "P2-03"}, boxes) == ""


async def test_slot_outside_configured_boxes_is_refused(queue, monkeypatch):
    from bom_agent import app_settings

    monkeypatch.setattr(app_settings, "recovery_boxes", lambda: [{"box": 1, "slots": 5}])
    with pytest.raises(rec.RecoveryError, match="nie istnieje"):
        await rec.check_free(queue, PartDbStore(FakePartDb()), "P1-06")
    with pytest.raises(rec.RecoveryError, match="nie istnieje"):
        await rec.check_free(queue, PartDbStore(FakePartDb()), "P2-01")
    assert await rec.check_free(queue, PartDbStore(FakePartDb()), "P1-05") == "P1-05"


def test_recovery_boxes_setting_roundtrip(tmp_path, monkeypatch):
    from bom_agent import app_settings

    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    assert app_settings.recovery_boxes() == [{"box": 1, "slots": 24}]
    app_settings.set_recovery_boxes([{"box": 2, "slots": 30}, {"box": 1, "slots": 24}])
    assert app_settings.recovery_boxes() == [{"box": 1, "slots": 24}, {"box": 2, "slots": 30}]
    with pytest.raises(ValueError):
        app_settings.set_recovery_boxes([])


async def test_slots_count_pieces_to_check_to_place_and_put_away(queue):
    """Mock-up 11 tiles: to check, to put away, put away (placed)."""
    client = FakePartDb()
    await queue.add_photo(b"x", location_hint="P1-03", recovery={"photo": "Z1", "k": 1})
    still = await queue.add_photo(b"x", location_hint="P1-05", recovery={"photo": "Z1", "k": 2})
    await queue.commit(still.id, partdb_refs=["/api/part_lots/701"])  # lies in P1-01
    gone = await queue.add_photo(b"x", location_hint="P1-06", recovery={"photo": "Z1", "k": 3})
    await queue.commit(gone.id, partdb_refs=["/api/part_lots/200"])  # now in EEPROM
    state = await rec.slots(queue, PartDbStore(client))
    assert state["counts"] == {"check": 1, "place": 1, "placed": 1}


def test_recovery_slots_endpoint_reports_on_board_from_the_camera(api, monkeypatch):
    from bom_agent.kadr_client import KadrClient

    async def boards(self, timeout=4.0):
        return [{"id": "Z1", "proposed": 3, "questions": 1, "stored": 5}]

    monkeypatch.setattr(KadrClient, "configured", property(lambda self: True))
    monkeypatch.setattr(KadrClient, "recovery_boards", boards)
    counts = api.get("/api/recovery/slots").json()["counts"]
    assert counts["on_board"] == 4 and counts["place"] == 1
