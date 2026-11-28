"""Ocena przydatności części (ADR-028) — na udawanym Part-DB."""

import pytest

from bom_agent.store.partdb import PartDbStore, rating_from_partdb
from bom_agent import rating as rt
from bom_agent.db import Database


class FakePartDb:
    def __init__(self):
        self.parts = {
            1: {"@id": "/api/parts/1", "id": 1, "name": "ISO1540", "category": {"id": 35},
                "description": "Izolator I2C\nSzukaj: …", "total_instock": 1,
                "parameters": [{"@id": "/api/parameters/7", "id": 7, "name": "Przydatność"},
                               {"@id": "/api/parameters/8", "id": 8, "name": "Napięcie"}]},
            2: {"@id": "/api/parts/2", "id": 2, "name": "Gniazdo USB", "category": {"id": 17},
                "description": "", "total_instock": 3, "parameters": []},
        }
        self.calls = []

    async def get_part(self, part_id):
        return self.parts[int(part_id)]

    async def delete(self, iri):
        self.calls.append(("delete", iri))

    async def create_parameter(self, payload):
        self.calls.append(("param", payload))
        return {"@id": f"/api/parameters/{100 + len(self.calls)}"}

    async def list_parts(self):
        return list(self.parts.values())

    async def list_categories(self):
        return [{"id": 35, "full_path": "Układy scalone"}, {"id": 17, "full_path": "Przewody i złącza"}]


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "bom.db")
    database.migrate()
    return database


def test_normalize_requires_reason_and_price_source():
    assert rt.normalize({"stars": "3", "why": "eBUS", "project": "Regulator"})["stars"] == 3
    with pytest.raises(rt.RatingError):
        rt.normalize({"stars": 4, "why": "x"})
    with pytest.raises(rt.RatingError):
        rt.normalize({"stars": 2, "why": ""})
    with pytest.raises(rt.RatingError):
        rt.normalize({"stars": 2, "why": "x", "price": 3})
    ok = rt.normalize({"stars": 2, "why": "x", "price": "3.5", "price_source": "szacunek"})
    assert ok["price"] == 3.5 and ok["price_currency"] == "zł"


async def test_write_replaces_only_rating_parameters():
    client = FakePartDb()
    await rt.write(PartDbStore(client), 1, {"stars": 3, "why": "izolacja eBUS", "project": "Regulator kotła eBUS",
                               "price": 12, "price_source": "szacunek"}, version="2026-11-15")
    deleted = [c[1] for c in client.calls if c[0] == "delete"]
    assert deleted == ["/api/parameters/7"]          # „Napięcie” zostaje
    params = {c[1]["name"]: c[1] for c in client.calls if c[0] == "param"}
    assert params["Przydatność"]["value_typical"] == 3
    assert params["Przydatność"]["value_text"].startswith("★★★ — izolacja eBUS")
    assert params["Projekt"]["value_text"] == "Regulator kotła eBUS"
    assert params["Wartość rynkowa"]["unit"] == "zł"
    assert "profil 2026-11-15" in params["Ocena z dnia"]["value_text"]
    assert all(p["element"] == "/api/parts/1" for p in params.values())


def test_read_back_marks_stale_against_profile(monkeypatch):
    monkeypatch.setattr(rt, "profile_version", lambda text=None: "2026-12-01")
    got = rating_from_partdb([
        {"name": "Przydatność", "group": "Ocena", "value_typical": 2, "value_text": "★★☆ — ogólnie"},
        {"name": "Ocena z dnia", "group": "Ocena", "value_text": "2026-11-15 · profil 2026-11-15"},
    ])
    assert got["stars"] == 2 and got["why"] == "ogólnie" and got["stale"] is True


async def test_requests_batch_and_done(db):
    client = FakePartDb()
    reqs = rt.RatingRequests(db)
    made = await reqs.create(PartDbStore(client), "unrated")
    assert made["total"] == 1                         # część 1 już oceniona
    await reqs.create(PartDbStore(client), "ids", [1, 2])
    assert await reqs.next_batch(10) == [1, 2]       # wskazane ręcznie najpierw
    await reqs.done([2])
    left = await reqs.open()
    assert [r["left"] for r in left] == [1]          # „unrated” zrobione, zostaje #1 z drugiego
    briefs = await rt.targets(PartDbStore(client), [1])
    assert briefs[0]["category"] == "Układy scalone" and briefs[0]["rated"] is True
    assert briefs[0]["description"] == "Izolator I2C"


def test_profile_is_found_and_versioned():
    assert "Skala" in rt.profile_text()
    assert rt.profile_version() == "2026-11-20"


class TmeClient:
    async def search_info_providers(self, keyword, providers):
        assert providers == ["tme"]
        return [{"mpn": "MIKROE-1878", "provider_id": "MIKROE-1878"},
                {"mpn": "ISO1540DR", "provider_id": "ISO1540DR"}]

    async def info_provider_details(self, key, pid):
        assert pid == "ISO1540DR"
        return {"vendor_infos": [{"order_number": "ISO1540DR", "available_amount": 8140, "prices": [
            {"minimum_discount_amount": 5, "price": "21.3036", "currency_iso_code": "PLN"},
            {"minimum_discount_amount": 1, "price": "24.6123", "currency_iso_code": "PLN"}]}]}


async def test_tme_price_takes_matching_mpn_and_single_piece_price():
    got = await rt.tme_price(TmeClient(), "ISO1540")
    assert got["price"] == 24.61 and got["currency"] == "zł"
    assert got["source"].startswith("TME ISO1540DR") or got["source"].startswith("TME ")
    assert await rt.tme_price(TmeClient(), "ab") is None
