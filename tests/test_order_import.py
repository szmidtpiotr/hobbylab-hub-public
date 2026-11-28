"""ADR-042: a supplier order document (PDF or screenshot) → proposals → stock.

The agent reads the document; the server hands it over readably, checks the
lines against supplier catalogues, gives every line its own bag number and,
after approval, records where the part was bought.
"""

import io
import sqlite3

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bom_agent import mcp_server
from bom_agent.config import Settings, load_settings
from bom_agent.db import MIGRATIONS, Database
from bom_agent.intake import orders
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample


def text_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with a real text layer (Helvetica), written by hand."""
    stream = (
        "BT /F1 10 Tf 40 800 Td 12 TL "
        + " ".join(f"({line}) Tj T*" for line in lines)
        + " ET"
    )
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


ORDER_PDF = text_pdf(
    [
        "PACKING LIST  LCSC Order No. WM2611160869",
        "1 C1589 Mfr. Part #: CL10B103KB8NNNC 10nF 50V X7R 0603  50 50",
        "2 C5423 Mfr. Part #: LM358DR SOIC-8 op amp  10 10",
    ]
)


def scanned_pdf() -> bytes:
    """A PDF page without a text layer — what a scanner gives."""
    buffer = io.BytesIO()
    Image.new("RGB", (600, 800), (250, 250, 250)).save(buffer, "PDF")
    return buffer.getvalue()


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (900, 600), (255, 255, 255)).save(buffer, "PNG")
    return buffer.getvalue()


class FakeCatalog:
    """LCSC answers; C5423 is known under another part number on purpose."""

    own = {"lcsc": object()}

    def __init__(self):
        self.asked: list[str] = []

    async def search_info_providers(self, keyword, providers=None):
        self.asked.append(keyword)
        known = {
            "C1589": "CL10B103KB8NNNC",
            "C5423": "LM358DR-NOPB",
        }
        if keyword not in known:
            return []
        return [
            {
                "provider_key": "lcsc",
                "provider_id": keyword,
                "mpn": known[keyword],
                "name": known[keyword],
                "provider_url": f"https://lcsc.example/{keyword}",
                "preview_image_url": f"https://img.lcsc.example/{keyword}.jpg",
            }
        ]


# ─── queue and its migration ─────────────────────────────────────────────────


def test_migration_12_keeps_items_and_proposals_and_accepts_orders(tmp_path):
    path = tmp_path / "bom.db"
    conn = sqlite3.connect(path)
    for version, statements in MIGRATIONS:
        if version > 11:
            break
        for statement in statements:
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version={version}")
    conn.execute(
        "INSERT INTO intake_item (id, kind, payload_path, created_at, label_no,"
        " supplier_json) VALUES (7, 'photo', '/x.jpg', '2026-11-01', 41, '{}')"
    )
    conn.execute(
        "INSERT INTO intake_item (kind, payload_path, created_at, parent_id)"
        " VALUES ('photo', '/y.jpg', '2026-11-01', 7)"
    )
    conn.execute(
        "INSERT INTO intake_proposal (item_id, payload_json, created_at)"
        " VALUES (7, '{}', '2026-11-01')"
    )
    conn.commit()
    conn.close()

    db = Database(path)
    assert db.migrate() == MIGRATIONS[-1][0]
    assert db.query_one(
        "SELECT label_no, supplier_json FROM intake_item WHERE id = 7"
    ) == {
        "label_no": 41,
        "supplier_json": "{}",
    }
    assert db.query_one("SELECT COUNT(*) AS n FROM intake_proposal")["n"] == 1
    assert (
        db.query_one("SELECT parent_id FROM intake_item WHERE id = 8")["parent_id"] == 7
    )
    db.execute(
        "INSERT INTO intake_item (kind, created_at, order_ref)"
        " VALUES ('order', '2026-11-19', 'WM1')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO intake_item (kind, created_at) VALUES ('fax', 'x')")
    assert db.integrity_ok()


async def test_order_item_has_no_bag_number_and_finds_its_twin(tmp_path):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    first = await queue.add_order(ORDER_PDF, suffix=".pdf", filename="lista.pdf")
    second = await queue.add_order(ORDER_PDF, suffix=".pdf", filename="lista (1).pdf")

    assert first.kind == "order" and first.label == "" and first.frames == ()
    assert first.as_dict()["document_name"] == "lista.pdf"
    assert "/document" in first.as_dict()["document_url"]
    await queue.set_order_ref(first.id, "WM2611160869")
    twin = await queue.same_order(second.id, "wm2611160869")
    assert twin is not None and twin.id == first.id
    assert await queue.same_order(first.id, "WM2611160869") is None


# ─── reading the document ────────────────────────────────────────────────────


def test_pdf_with_text_is_given_as_text(tmp_path):
    path = tmp_path / "order.pdf"
    path.write_bytes(ORDER_PDF)
    parts, total = orders.read_document(path)
    assert total == 1 and len(parts) == 1
    assert "C1589" in parts[0].text and "LM358DR" in parts[0].text
    assert parts[0].image == b""


def test_scanned_pdf_page_and_screenshot_are_given_as_images(tmp_path):
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(scanned_pdf())
    parts, _ = orders.read_document(scan)
    assert parts[0].text == "" and parts[0].image[:2] == b"\xff\xd8"

    shot = tmp_path / "shot.png"
    shot.write_bytes(png())
    parts, total = orders.read_document(shot)
    assert total == 1 and parts[0].image[:2] == b"\xff\xd8"


def test_supplier_names_map_to_our_catalogues():
    assert orders.supplier_key("LCSC Electronics") == "lcsc"
    assert orders.supplier_key("tme") == "tme"
    assert orders.supplier_name("mouser electronics") == "Mouser"
    assert orders.supplier_name("Botland") == "Botland"
    assert orders.supplier_key("Botland") == ""


async def test_lines_are_checked_against_the_catalogue():
    catalog = FakeCatalog()
    checks = await orders.check_lines(
        catalog,
        [
            {
                "supplier": "LCSC",
                "supplier_part_number": "C1589",
                "mpn": "CL10B103KB8NNNC",
            },
            {"supplier": "LCSC", "supplier_part_number": "C5423", "mpn": "LM358DR"},
            {"supplier": "LCSC", "supplier_part_number": "C9999", "mpn": "X"},
            {"supplier": "Botland", "supplier_part_number": "123", "mpn": "Y"},
        ],
    )
    assert [c["status"] for c in checks] == ["ok", "mismatch", "not_found", "unchecked"]
    assert checks[1]["catalog_mpn"] == "LM358DR-NOPB"
    assert checks[0]["url"] == "https://lcsc.example/C1589"


# ─── upload, agent tools, approval — end to end ──────────────────────────────


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    catalog = FakeCatalog()
    monkeypatch.setattr(mcp_server, "get_queue", lambda: queue)
    monkeypatch.setattr(mcp_server, "get_proposals", lambda: ProposalStore(db))
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_catalog", lambda: catalog)
    monkeypatch.setattr(mcp_server, "get_settings", lambda: Settings())
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
            }
        ),
        queue=queue,
    )
    with TestClient(app) as client:
        yield client, store, queue, catalog


async def call(name, arguments):
    result = await mcp_server.mcp.call_tool(name, arguments)
    return "\n".join(b.text for b in result.content if hasattr(b, "text"))


async def a_category(store) -> str:
    return (await store.list_categories())[0].name


def arrive(client, item_id):
    made = client.post(f"/api/intake/{item_id}/delivery", json={"delivery": "arrived"})
    assert made.status_code == 200, made.text


def upload(
    client, content=ORDER_PDF, name="WL1_Packing_List.pdf", kind="application/pdf"
):
    return client.post("/api/intake/order", files={"document": (name, content, kind)})


async def test_upload_queues_the_document_and_asks_for_recognition(hub):
    client, *_ = hub
    made = upload(client)
    assert made.status_code == 201, made.text
    item = made.json()
    assert item["kind"] == "order" and item["recognize_requested_at"]
    assert item["label"] == "" and item["document_name"] == "WL1_Packing_List.pdf"

    served = client.get(item["document_url"])
    assert served.status_code == 200 and served.content == ORDER_PDF
    assert served.headers["content-type"] == "application/pdf"

    assert upload(client, png(), "zrzut.png", "image/png").status_code == 201
    assert upload(client, b"not a pdf", "x.pdf").status_code == 415
    assert upload(client, b"hello", "x.txt", "text/plain").status_code == 415
    # The photo route still takes photos only.
    refused = client.post(
        "/api/intake/photo", files={"photo": ("x.pdf", ORDER_PDF, "application/pdf")}
    )
    assert refused.status_code == 415


async def test_agent_reads_the_text_and_proposes_one_card_per_line(hub):
    client, store, queue, catalog = hub
    item = upload(client).json()

    pending = await call("intake_pending", {"limit": 5, "only_requested": True})
    assert "ZAMÓWIENIE" in pending and "C1589" in pending and "LM358DR" in pending

    category = await a_category(store)
    lines = [
        {
            "name": "Kondensator 10 nF 50 V 0603 X7R",
            "mpn": "CL10B103KB8NNNC",
            "supplier_part_number": "C1589",
            "amount": 50,
            "price": "0,0123",
            "currency": "usd",
            "category": category,
        },
        {
            "name": "LM358DR",
            "mpn": "LM358DR",
            "supplier_part_number": "C5423",
            "amount": 10,
            "category": category,
        },
    ]
    refused = await call("intake_propose", {"item_id": item["id"], "parts": lines})
    assert "order_ref" in refused

    text = await call(
        "intake_propose",
        {
            "item_id": item["id"],
            "parts": lines,
            "order_ref": "WM2611160869",
            "supplier": "LCSC",
        },
    )
    assert "Zapisane jako propozycje (2)" in text, text
    assert "SPRAWDŹ" in text and "LM358DR-NOPB" in text

    cards = client.get("/api/proposals").json()["proposals"]
    assert len(cards) == 2
    first, second = sorted(cards, key=lambda c: c["id"])
    assert first["payload"]["supplier"] == "LCSC"
    assert first["payload"]["supplier_part_number"] == "C1589"
    assert first["payload"]["price"] == pytest.approx(0.0123)
    assert first["payload"]["currency"] == "USD"
    assert first["payload"]["supplier_url"] == "https://lcsc.example/C1589"
    assert first["check"]["status"] == "ok"
    assert second["check"]["status"] == "mismatch"
    labels = {first["payload"]["label"], second["payload"]["label"]}
    assert len(labels) == 2 and all(label.startswith("P") for label in labels)
    assert "location" not in first["payload"]

    # The very same file is refused at upload.
    same = upload(client, name="WL1 (kopia).pdf")
    assert same.status_code == 409 and f"#{item['id']}" in same.json()["detail"]
    # Another document of the same order (an invoice after the packing list)
    # gets no proposals, and its row says why instead of waiting forever.
    again = upload(client, text_pdf(["INVOICE WM2611160869"]), "faktura.pdf").json()
    twice = await call(
        "intake_propose",
        {"item_id": again["id"], "parts": lines, "order_ref": "wm2611160869"},
    )
    assert f"#{item['id']}" in twice and "Nie zapisuję" in twice
    row = await queue.get(again["id"])
    assert f"#{item['id']}" in (row.note or "") and row.recognize_requested_at is None

    # On the way: no line can be approved yet.
    blocked = client.post(f"/api/proposals/{first['id']}/approve")
    assert blocked.status_code == 409 and "w drodze" in blocked.json()["error"]

    # Approve all: two parts, each stock with its own bag, offers with prices.
    arrive(client, item["id"])
    done = client.post(f"/api/intake/{item['id']}/approve")
    assert done.status_code == 200, done.text
    parts = {p.name: p for p in await store.list_parts()}
    capacitor = await store.get_part(parts["Kondensator 10 nF 50 V 0603 X7R"].id)
    opamp = await store.get_part(parts["LM358DR"].id)
    assert [s.label for s in capacitor.stock] == [first["payload"]["label"]]
    assert [s.amount for s in capacitor.stock] == [50]
    assert capacitor.stock[0].location is None
    offers = await store.list_offers(capacitor.id)
    assert [(o.part_number, o.price) for o in offers] == [
        ("C1589", pytest.approx(0.0123))
    ]
    assert [o.part_number for o in await store.list_offers(opamp.id)] == ["C5423"]
    assert (await queue.get(item["id"])).status == "committed"


async def test_existing_part_gets_stock_and_offer_but_no_second_offer(hub):
    client, store, queue, catalog = hub
    existing = (await store.list_parts())[0]
    before = sum(s.amount for s in (await store.get_part(existing.id)).stock)
    line = {
        "name": existing.name,
        "merge_into": existing.ref,
        "supplier_part_number": "C1589",
        "amount": 3,
    }
    for ref in ("A-1", "A-2"):
        item = upload(client, text_pdf([ref]), f"{ref}.pdf").json()
        text = await call(
            "intake_propose",
            {
                "item_id": item["id"],
                "parts": [line],
                "order_ref": ref,
                "supplier": "LCSC",
            },
        )
        assert "dołoży stan" in text, text
        arrive(client, item["id"])
        assert client.post(f"/api/intake/{item['id']}/approve").status_code == 200

    part = await store.get_part(existing.id)
    assert sum(s.amount for s in part.stock) == before + 6
    assert [o.part_number for o in await store.list_offers(existing.id)].count(
        "C1589"
    ) == 1


async def test_new_part_gets_catalogue_data_in_the_background(hub, monkeypatch):
    client, store, queue, catalog = hub
    asked: list[tuple[int, str, str]] = []

    async def fake_enrich(store_, catalog_, part_id, key, number):
        asked.append((part_id, key, number))

    monkeypatch.setattr(orders, "enrich_new_part", fake_enrich)
    monkeypatch.setattr("bom_agent.web.make_catalog", lambda *a, **k: catalog)
    item = upload(client).json()
    await call(
        "intake_propose",
        {
            "item_id": item["id"],
            "parts": [
                {
                    "name": "SS34",
                    "mpn": "SS34",
                    "supplier_part_number": "C8678",
                    "amount": 20,
                    "category": await a_category(store),
                }
            ],
            "order_ref": "WM-BG",
            "supplier": "LCSC",
        },
    )
    arrive(client, item["id"])
    assert client.post(f"/api/intake/{item['id']}/approve").status_code == 200
    await client.app.state.order_jobs.drain()
    part = next(p for p in await store.list_parts() if p.name == "SS34")
    assert asked == [(part.id, "lcsc", "C8678")]


async def test_a_long_order_comes_in_batches_without_doubling_a_line(hub):
    client, store, queue, catalog = hub
    item = upload(client).json()
    category = await a_category(store)

    def line(number):
        return {
            "name": f"Rezystor {number} 0603",
            "supplier_part_number": f"C{number}",
            "amount": 100,
            "category": category,
        }

    args = {"item_id": item["id"], "order_ref": "WM-LONG", "supplier": "LCSC"}
    first = await call("intake_propose", {**args, "parts": [line(1), line(2)]})
    assert "(2)" in first, first
    second = await call("intake_propose", {**args, "parts": [line(2), line(3)]})
    assert "(1)" in second and "Pominięte" in second, second
    again = await call("intake_propose", {**args, "parts": [line(3)]})
    assert "mają już karty" in again

    numbers = sorted(
        p["payload"]["supplier_part_number"]
        for p in client.get("/api/proposals").json()["proposals"]
    )
    assert numbers == ["C1", "C2", "C3"]


async def test_photo_items_do_not_duplicate_a_part_sent_twice(hub):
    client, store, queue, catalog = hub
    buffer = io.BytesIO()
    Image.new("RGB", (800, 600), (40, 60, 80)).save(buffer, "JPEG")
    item = await queue.add_photo(buffer.getvalue())
    part = {"name": "HC-SR04", "amount": 1, "category": await a_category(store)}
    assert "propozycje" in await call(
        "intake_propose", {"item_id": item.id, "parts": [part]}
    )
    # Since the multi-part fix (d8e69f8) a repeated call is not refused: it
    # adds only what is missing, so the same part sent twice makes no duplicate.
    again = await call("intake_propose", {"item_id": item.id, "parts": [part]})
    assert "nie dubluję" in again and "HC-SR04" in again


async def test_one_box_hint_for_a_whole_order_is_not_given_to_every_part(hub):
    client, store, queue, catalog = hub
    item = upload(client).json()
    category = await a_category(store)
    await call(
        "intake_propose",
        {
            "item_id": item["id"],
            "parts": [
                {
                    "name": "BSS84",
                    "supplier_part_number": "C266796",
                    "amount": 20,
                    "category": category,
                }
            ],
            "order_ref": "WM-BOX",
            "supplier": "LCSC",
            "box_hint": "Z05 REZYSTORY SMD 1206",
        },
    )
    arrive(client, item["id"])
    assert client.post(f"/api/intake/{item['id']}/approve").status_code == 200
    part = next(p for p in await store.list_parts() if p.name == "BSS84")
    with sqlite3.connect(store.path) as conn:
        placements = conn.execute(
            "SELECT box_name FROM placement WHERE part_id = ?", (part.id,)
        ).fetchall()
    assert placements == []


async def test_order_line_shows_shop_picture_and_keeps_mount_package_box(hub):
    client, store, queue, catalog = hub
    item = upload(client).json()
    await call(
        "intake_propose",
        {
            "item_id": item["id"],
            "parts": [
                {
                    "name": "Kondensator 10nF 0603 X7R 50V",
                    "mpn": "CL10B103KB8NNNC",
                    "manufacturer": "Samsung Electro-Mechanics",
                    "supplier_part_number": "C1589",
                    "amount": 50,
                    "mount": "smd",
                    "package": "0603",
                    "box_hint": "M30 KONDENSATORY SMD 0603",
                    "category": await a_category(store),
                },
                {
                    "name": "BSS84",
                    "supplier_part_number": "C266796",
                    "amount": 20,
                    "mount": "SMD",
                    "package": "SOT-23",
                    "box_hint": "M31 TRANZYSTORY SMD",
                    "category": await a_category(store),
                },
            ],
            "order_ref": "WM-PIC",
            "supplier": "LCSC",
            "box_hint": "Z05 REZYSTORY SMD 1206",
        },
    )
    cards = sorted(
        client.get("/api/proposals").json()["proposals"], key=lambda c: c["id"]
    )
    assert cards[0]["photo_url"] == "https://img.lcsc.example/C1589.jpg"
    assert cards[0]["payload"]["mount"] == "SMD"
    assert cards[0]["payload"]["box_hint"] == "M30 KONDENSATORY SMD 0603"

    arrive(client, item["id"])

    assert client.post(f"/api/intake/{item['id']}/approve").status_code == 200
    parts = {p.name: p for p in await store.list_parts()}
    cap = await store.get_part(parts["Kondensator 10nF 0603 X7R 50V"].id)
    assert cap.mount == "SMD" and "0603" in str(cap.package)
    assert "Samsung" in str(cap.manufacturer)
    with sqlite3.connect(store.path) as conn:
        boxes = dict(
            conn.execute(
                "SELECT part_id, box_name FROM placement WHERE part_id IN (?, ?)",
                (cap.id, parts["BSS84"].id),
            ).fetchall()
        )
    # Each line its own box; the parcel-wide hint goes nowhere.
    assert boxes == {
        cap.id: "M30 KONDENSATORY SMD 0603",
        parts["BSS84"].id: "M31 TRANZYSTORY SMD",
    }


async def test_own_photo_of_an_order_line_becomes_the_parts_main_photo(hub):
    client, store, queue, catalog = hub
    item = upload(client).json()
    await call(
        "intake_propose",
        {
            "item_id": item["id"],
            "parts": [
                {
                    "name": "Wyświetlacz OLED 0.96 I2C",
                    "amount": 1,
                    "category": await a_category(store),
                }
            ],
            "order_ref": "P2026/11/2947",
            "supplier": "Mikrobot",
        },
    )
    card = client.get("/api/proposals").json()["proposals"][0]
    assert card["photo_url"] is None

    refused = client.post(
        f"/api/proposals/{card['id']}/photo",
        files={"photo": ("x.txt", b"hello", "text/plain")},
    )
    assert refused.status_code == 415
    saved = client.post(
        f"/api/proposals/{card['id']}/photo",
        files={"photo": ("oled.png", png(), "image/png")},
    )
    assert saved.status_code == 200, saved.text
    url = saved.json()["photo_url"]
    assert url.startswith(f"/api/proposals/{card['id']}/photo")
    shown = client.get(url + "&w=160")
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/jpeg"

    arrive(client, item["id"])
    assert client.post(f"/api/proposals/{card['id']}/approve").status_code == 200
    part = next(
        p for p in await store.list_parts() if p.name.startswith("Wyświetlacz OLED")
    )
    full = await store.get_part(part.id)
    assert full.main_photo is not None
    assert f"/api/proposals/{card['id']}/photo" in str(full.main_photo)
    # The address stays alive after approval — the part's photo points at it.
    assert client.get(url).status_code == 200
