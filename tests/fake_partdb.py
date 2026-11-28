"""A small in-memory Part-DB for store contract tests.

It answers the client calls `PartDbStore` makes and remembers writes, so the
same contract tests can run on the Part-DB adapter and on our SQLite store.
It imitates the shapes we rely on, not Part-DB itself: collections keyed by
resource name, IRIs `/api/<resource>/<id>`, a part listing with embedded lots,
attachments and parameter names, and full parameters fetched one by one.
"""

from __future__ import annotations

import copy
from typing import Any

from bom_agent.partdb_client import PartDbNotFound


def iri(resource: str, entity_id: int) -> str:
    return f"/api/{resource}/{entity_id}"


def tail(ref: Any) -> int:
    if isinstance(ref, dict):
        ref = ref.get("@id")
    return int(str(ref).rstrip("/").rsplit("/", 1)[-1])


class FakePartDb:
    def __init__(self) -> None:
        self.data: dict[str, dict[int, dict[str, Any]]] = {}
        self.next_id = 1000
        self.add("attachment_types", {"name": "Zdjęcie"}, 1)
        self.add("attachment_types", {"name": "Datasheet"}, 2)

    # --- fixture helpers ---------------------------------------------------------------

    def add(
        self, resource: str, payload: dict[str, Any], entity_id: int | None = None
    ) -> dict:
        if entity_id is None:
            self.next_id += 1
            entity_id = self.next_id
        row = {"@id": iri(resource, entity_id), "id": entity_id, **payload}
        self.data.setdefault(resource, {})[entity_id] = row
        return row

    def _path(self, resource: str, row: dict) -> str:
        names = [row["name"]]
        parent = row.get("parent")
        while parent:
            row = self.data[resource][tail(parent)]
            names.insert(0, row["name"])
            parent = row.get("parent")
        return " → ".join(names)

    def _location(self, ref: Any) -> dict | None:
        if not ref:
            return None
        row = self.data["storage_locations"][tail(ref)]
        out = {**row, "full_path": self._path("storage_locations", row)}
        main = row.get("master_picture_attachment")
        if main:
            out["master_picture_attachment"] = self._attachment(tail(main))
        return out

    def _category(self, ref: Any) -> dict | None:
        if not ref:
            return None
        row = self.data["categories"][tail(ref)]
        return {**row, "full_path": self._path("categories", row)}

    def _attachment(self, attachment_id: int) -> dict:
        row = self.data["attachments"][attachment_id]
        url = row.get("url") or ""
        return {**row, "media_url": url, "external_path": url}

    def _part(self, part_id: int) -> dict:
        if part_id not in self.data.get("parts", {}):
            raise PartDbNotFound("nie ma", status=404)
        row = copy.deepcopy(self.data["parts"][part_id])
        part_iri = row["@id"]
        lots = []
        for lot in self.data.get("part_lots", {}).values():
            if lot["part"] == part_iri:
                lots.append(
                    {
                        **lot,
                        "storage_location": self._location(lot.get("storage_location")),
                    }
                )
        row["partLots"] = lots
        row["category"] = self._category(row.get("category"))
        row["attachments"] = [
            self._attachment(a["id"])
            for a in self.data.get("attachments", {}).values()
            if a.get("element") == part_iri
        ]
        main = row.get("master_picture_attachment")
        if main:
            row["master_picture_attachment"] = self._attachment(tail(main))
        row["parameters"] = [
            {"@id": p["@id"], "id": p["id"], "name": p["name"]}
            for p in self.data.get("parameters", {}).values()
            if p.get("element") == part_iri
        ]
        row["orderdetails"] = [
            {"@id": o["@id"]}
            for o in self.data.get("orderdetails", {}).values()
            if o.get("part") == part_iri
        ]
        for key in ("manufacturer", "footprint"):
            ref = row.get(key)
            row[key] = self.data[f"{key}s"][tail(ref)] if ref else None
        return row

    # --- the client calls PartDbStore makes ---------------------------------------------

    @staticmethod
    def iri(resource: str, entity_id: int) -> str:
        return iri(resource, entity_id)

    async def list_parts(self) -> list[dict]:
        return [self._part(i) for i in sorted(self.data.get("parts", {}))]

    async def get_part(self, part_id: int | str) -> dict:
        return self._part(int(part_id))

    async def list_categories(self) -> list[dict]:
        return [
            self._category(iri("categories", i))
            for i in sorted(self.data.get("categories", {}))
        ]

    async def list_storage_locations(self) -> list[dict]:
        return [
            self._location(iri("storage_locations", i))
            for i in sorted(self.data.get("storage_locations", {}))
        ]

    async def list_attachment_types(self) -> list[dict]:
        return list(self.data["attachment_types"].values())

    async def list_attachments(self) -> list[dict]:
        return [
            {**self._attachment(a["id"]), "element": {"@id": a.get("element")}}
            for a in self.data.get("attachments", {}).values()
        ]

    async def list_suppliers(self) -> list[dict]:
        return list(self.data.get("suppliers", {}).values())

    async def list_orderdetails(self) -> list[dict]:
        return [
            {
                **o,
                "part": {"@id": o["part"]},
                "supplier": self.data["suppliers"][tail(o["supplier"])],
            }
            for o in self.data.get("orderdetails", {}).values()
        ]

    async def list_all(self, resource: str) -> list[dict]:
        return list(self.data.get(resource, {}).values())

    async def get(self, ref: str) -> dict:
        resource = ref.split("/")[-2]
        row = self.data.get(resource, {}).get(tail(ref))
        if row is None:
            raise PartDbNotFound("nie ma", status=404)
        if resource == "part_lots":
            return {**row, "storage_location": row.get("storage_location")}
        if resource == "storage_locations":
            return self._location(ref)
        if resource == "orderdetails":
            prices = [
                p
                for p in self.data.get("pricedetails", {}).values()
                if p.get("orderdetail") == row["@id"]
            ]
            return {
                **row,
                "supplier": self.data["suppliers"][tail(row["supplier"])],
                "pricedetails": prices,
            }
        if resource == "parameters":
            out = dict(row)
            if out.get("value_typical") is not None:
                out["formatted"] = (
                    f"{out['value_typical']:g} {out.get('unit') or ''}".strip()
                )
            else:
                out["formatted"] = out.get("value_text") or ""
            return out
        return row

    async def create(self, resource: str, payload: dict) -> dict:
        row = self.add(resource, dict(payload))
        if resource == "storage_locations":
            return self._location(row["@id"])  # Part-DB answers with the full path
        return row

    async def create_part(self, payload: dict) -> dict:
        return await self.create("parts", payload)

    async def create_part_lot(self, payload: dict) -> dict:
        return await self.create("part_lots", payload)

    async def create_attachment(self, payload: dict) -> dict:
        payload = {k: v for k, v in payload.items() if k != "upload"}
        return await self.create("attachments", payload)

    async def create_parameter(self, payload: dict) -> dict:
        return await self.create("parameters", payload)

    async def patch(self, ref: str, payload: dict) -> dict:
        resource = ref.split("/")[-2]
        row = self.data[resource][tail(ref)]
        row.update(payload)
        return row

    async def update_part_lot(self, lot_id: int | str, payload: dict) -> dict:
        return await self.patch(iri("part_lots", int(lot_id)), payload)

    async def delete(self, ref: str) -> None:
        resource = ref.split("/")[-2]
        removed = self.data.get(resource, {}).pop(tail(ref), None)
        if removed is None:
            raise PartDbNotFound("nie ma", status=404)
        if resource == "parts":
            for table in ("part_lots", "orderdetails"):
                for key, row in list(self.data.get(table, {}).items()):
                    if row.get("part") == removed["@id"]:
                        del self.data[table][key]
            for table in ("attachments", "parameters"):
                for key, row in list(self.data.get(table, {}).items()):
                    if row.get("element") == removed["@id"]:
                        del self.data[table][key]

    async def fetch_media(self, path: str) -> tuple[bytes, str]:
        raise PartDbNotFound("nie ma", status=404)


def sample() -> FakePartDb:
    """A small workshop: two boxes, two categories, three parts."""
    db = FakePartDb()
    db.add("categories", {"name": "Moduły", "parent": None}, 1)
    db.add("categories", {"name": "Czujniki", "parent": iri("categories", 1)}, 2)
    db.add("categories", {"name": "Tranzystory", "parent": None}, 3)
    db.add("storage_locations", {"name": "Karton A", "parent": None}, 10)
    db.add(
        "storage_locations",
        {"name": "Kuweta A1", "parent": iri("storage_locations", 10)},
        11,
    )
    db.add("suppliers", {"name": "Botland"}, 1)
    db.add("manufacturers", {"name": "Espressif"}, 1)
    db.add("footprints", {"name": "TO-92"}, 1)
    db.add(
        "parts",
        {
            "name": "HC-SR501 czujnik ruchu PIR",
            "description": "Pasywny czujnik podczerwieni",
            "category": iri("categories", 2),
            "manufacturer_product_number": "",
            "tags": "",
            "needs_review": False,
            "comment": "",
        },
        126,
    )
    db.add(
        "part_lots",
        {
            "part": iri("parts", 126),
            "amount": 2,
            "instock_unknown": False,
            "comment": "P412",
            "storage_location": iri("storage_locations", 11),
            "description": "z odzysku",
        },
        700,
    )
    db.add(
        "attachments",
        {
            "name": "Zdjęcie własne",
            "attachment_type": iri("attachment_types", 1),
            "element": iri("parts", 126),
            "url": "https://w.example/api/intake/1/photo",
            "picture": True,
        },
        500,
    )
    db.data["parts"][126]["master_picture_attachment"] = iri("attachments", 500)
    db.add(
        "parameters",
        {
            "name": "Napięcie",
            "value_typical": 5.0,
            "unit": "V",
            "element": iri("parts", 126),
        },
        900,
    )
    db.add(
        "orderdetails",
        {
            "part": iri("parts", 126),
            "supplier": iri("suppliers", 1),
            "supplierpartnr": "MOD-1",
            "supplier_product_url": "https://b.example/1",
        },
        50,
    )
    db.add(
        "parts",
        {
            "name": "Tranzystor BC547B NPN TO-92",
            "description": "",
            "category": iri("categories", 3),
            "manufacturer_product_number": "BC547B",
            "footprint": iri("footprints", 1),
            "tags": "THT",
            "needs_review": True,
            "comment": "",
        },
        127,
    )
    db.add(
        "part_lots",
        {
            "part": iri("parts", 127),
            "amount": 200,
            "instock_unknown": True,
            "comment": "",
            "storage_location": None,
        },
        701,
    )
    db.add(
        "parts",
        {
            "name": "ESP32-S3 [LCSC]",
            "description": "",
            "category": iri("categories", 1),
            "manufacturer_product_number": "ESP32-S3",
            "tags": "",
            "needs_review": False,
            "comment": "",
        },
        128,
    )
    return db
