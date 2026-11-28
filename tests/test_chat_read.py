"""Stage 8A, piece 1: what the chat reads outside the stocked parts — queue things,
orders, empty boxes, bench photos, the codes note. Real store, queue and photo
copy in a temp folder; no model, no network."""

from __future__ import annotations

import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from bom_agent import chat_read
from bom_agent.camera_photos import PhotoStore
from bom_agent.db import Database
from bom_agent.intake.proposals import ProposalStore
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from tests.fake_partdb import sample

JPEG = b"\xff\xd8\xff\xe0" + b"j" * 60  # the queue keeps any bytes


def real_jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 36), (200, 30, 30)).save(out, "JPEG")
    return out.getvalue()
K05 = "K05 KARTON PROJEKTU IC-TESTER"
M19 = "M19 PRZEŁĄCZNIKI MAŁE"


class Hub(SimpleNamespace):
    """store, queue, proposals, photos, deps and a few builders."""

    async def item(self, label_no: int | None = None) -> int:
        made = await self.queue.add_photo(JPEG)
        if label_no is not None:
            await self.queue.db.aexecute("UPDATE intake_item SET label_no = ? WHERE id = ?", (label_no, made.id))
        return made.id

    async def order(self, lines: int, ref: str = "WM2611160869", name: str = "SCLC - zmaoiwnei do iC-TESTER") -> int:
        made = await self.queue.add_order(b"%PDF-1.4 x", suffix=".pdf", filename="x.pdf")
        await self.queue.set_order_ref(made.id, ref)
        await self.queue.set_order_name(made.id, name)
        entries = [({"name": f"Part {n}", "supplier": "LCSC", "supplier_part_number": f"C{1000 + n}", "amount": 2,
                     "box_hint": "M19" if n % 4 else ""}, {}) for n in range(1, lines + 1)]
        await self.proposals.create(made.id, entries)
        return made.id

    def photo(self, pid: str, **extra) -> None:
        self.photos.put_image(pid, real_jpeg())
        meta = {"id": pid, "source": "camera", "camera": "stol", "created": "2026-11-26 12:48:00", "note": "",
                **extra}
        self.photos.put_meta(pid, json.dumps(meta).encode(), trashed=False)


@pytest.fixture
async def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("HUB_TZ", "Europe/Warsaw")
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    queue = IntakeQueue(db, tmp_path / "photos")
    proposals = ProposalStore(db)
    photos = PhotoStore(tmp_path / "camera")
    empty = await store.create_location(K05, None)
    grid = await store.create_location(M19, None)
    await store.set_location_layout(grid.id, json.dumps({"rows": 1, "cols": 2, "cells": []}))
    for n in ("01", "02"):
        await store.create_location(n, grid.id)
    deps = chat_read.ReadDeps(store=store, hub_db_path=store.path, queue=queue, proposals=proposals,
                              camera_photos=photos)
    return Hub(store=store, queue=queue, proposals=proposals, photos=photos, deps=deps, empty=empty, grid=grid,
               tmp=tmp_path)


# --- the queue: P numbers and item numbers ----------------------------------------------------


async def test_p_number_of_a_queue_thing_found_by_three_spellings(hub):
    await hub.item()
    await hub.item()
    item_id = await hub.item(label_no=1193)
    assert item_id != 1193
    for query in ("P1193", "p1193", f"item {item_id}"):
        text = await chat_read.hub_lookup(hub.deps, query)
        assert f"queue item {item_id}" in text and "NOT in stock yet" in text, (query, text)
        assert "[[item:P1193]]" in text and 'show_photo("P1193") (careful model)' in text
    text = await chat_read.hub_lookup(hub.deps, "P1193")
    assert "also checked: stocked parts (no bag P1193)" in text
    print("\n--- hub_lookup P1193 ---\n" + text)


async def test_queue_states(hub):
    await hub.item(label_no=2001)
    asked = await hub.item(label_no=2002)
    await hub.queue.request_recognition(asked)
    proposed = await hub.item(label_no=2003)
    await hub.proposals.create(proposed, [({"name": "Przełącznik SS12D00", "mpn": "SS12D00", "amount": 2,
                                            "category": "Przełączniki", "box_hint": "M19",
                                            "needs_review": True, "note": "etykieta nieczytelna"}, {})])
    rejected = await hub.item(label_no=2004)
    await hub.queue.reject(rejected, "zdjęcie za ciemne")

    assert "waiting; recognition not asked yet" in await chat_read.hub_lookup(hub.deps, "P2001")
    text = await chat_read.hub_lookup(hub.deps, "P2002")
    assert "recognition asked " in text and "round is running" not in text
    hub.deps.assistant = SimpleNamespace(log=SimpleNamespace(
        active=lambda: [{"kind": "recognize", "started_at": "2026-11-26T10:42:00+00:00"}]))
    assert "a recognition round is running since 11:42" in await chat_read.hub_lookup(hub.deps, "P2002")
    text = await chat_read.hub_lookup(hub.deps, "P2003")
    assert "1 proposal waiting for the person" in text
    assert 'Przełącznik SS12D00' in text and "mpn SS12D00" in text and "x2" in text
    assert "category Przełączniki" in text and "place assistant M19" in text
    assert "needs review: etykieta nieczytelna" in text
    text = await chat_read.hub_lookup(hub.deps, "P2004")
    assert "rejected" in text and "zdjęcie za ciemne" in text


async def test_place_origin_chosen_known_substitute(hub):
    item_id = await hub.item(label_no=3001)
    rows = await hub.proposals.create(item_id, [
        ({"name": "A", "box_hint": "M19", "location": "K05"}, {}),
        ({"name": "B", "box_hint": "M19"}, {}),
        ({"name": "C", "box_hint": "M19"}, {}),
        ({"name": "D", "box_hint": "M19"}, {}),
    ])

    async def hints(cards):
        by = {c["id"]: c for c in cards}
        by[rows[1].id]["slot_hint"] = {"code": "C07/03", "known": True}
        by[rows[2].id]["place_alternatives"] = {"reason": "full", "box": M19, "alternatives": [
            {"kind": "existing", "code": "M20/02"}]}
        by[rows[3].id]["slot_hint"] = {"code": "M19/02", "free": True}

    hub.deps.place_hints = hints
    text = await chat_read.hub_lookup(hub.deps, "P3001")
    assert "place chosen K05" in text
    assert "place known C07/03 (the same part already lies there)" in text
    assert f"place substitute M20/02 (the assistant's box {M19} is full)" in text
    assert "place assistant M19, compartment M19/02" in text
    # a failing hint function is not fatal
    async def broken(cards):
        raise RuntimeError("boom")

    hub.deps.place_hints = broken
    assert "place assistant M19" in await chat_read.hub_lookup(hub.deps, "P3001")


async def test_p_number_of_a_stocked_bag_and_a_part_id(hub):
    text = await chat_read.hub_lookup(hub.deps, "P412")
    assert "STOCKED BAG P412" in text and "[[part:126]]" in text and "HC-SR501" in text
    text = await chat_read.hub_lookup(hub.deps, "#126")
    assert "STOCKED PART #126" in text


# --- boxes ----------------------------------------------------------------------------------------


async def test_empty_box_found_by_code_and_by_boxes(hub):
    text = await chat_read.hub_lookup(hub.deps, "K05")
    assert 'BOX [[box:K05]]' in text and K05 in text and "EMPTY (0 parts)" in text and "no compartments" in text
    print("\n--- hub_lookup K05 ---\n" + text)
    assert "BOX [[box:K05]]" in await chat_read.hub_lookup(hub.deps, "k05")
    only = await chat_read.boxes(hub.deps, only_empty=True)
    assert "K05" in only and "M19" in only  # M19 holds nothing either
    assert "A/A1" not in only.replace("A/A1/", "") or "A/A1" not in only
    everything = await chat_read.boxes(hub.deps)
    assert "empty boxes" in everything and "K05" in everything.split("empty:")[1].splitlines()[0]
    assert f'M19 "{M19}" · 1×2 compartments, 0/2 used · empty' in everything
    assert "K05" in await chat_read.boxes(hub.deps, "k0")  # letter prefix
    assert "K05" in await chat_read.boxes(hub.deps, "projektu tester")  # words of the name
    assert "No box matches" in await chat_read.boxes(hub.deps, "zzz")


async def test_project_box_and_compartment_and_fullness(hub):
    from bom_agent.projects import ProjectBoard

    project = ProjectBoard(hub.store.path).create("IC-Tester")
    await hub.store.set_project_box(hub.empty.id, project["id"])
    row = (await chat_read.boxes(hub.deps, "K05")).splitlines()[-1]
    assert row.strip() == (f'K05 "{K05}" · no compartments · project box of IC-Tester '
                           f'(PR{project["id"]}) · empty')
    text = await chat_read.hub_lookup(hub.deps, "M19/02")
    assert "COMPARTMENT [[box:M19/02]]" in text and "EMPTY (0 parts)" in text
    # fullness: Karton A gets a grid, so its kuwety become compartments; part 126 lies in one of them
    await hub.store.set_location_layout(10, json.dumps({"rows": 1, "cols": 3, "cells": []}))
    row = next(r for r in (await chat_read.boxes(hub.deps, "karton")).splitlines() if '"Karton A"' in r)
    assert "1×3 compartments, 1/1 used · 1 part" in row, row


# --- bench photos ----------------------------------------------------------------------------------


async def test_bench_photo_from_the_hub_copy_with_recovery_state(hub):
    hub.photo("Z345", recovery={"status": "waiting", "board": "avid1 lewa — karta wejść/wyjść",
                                "requested_at": "2026-11-26T12:48:00+00:00"})
    text = await chat_read.hub_lookup(hub.deps, "Z345")
    assert "BENCH PHOTO [[photo:Z345]] · 26.11 12:48" in text
    assert 'recovery board "avid1 lewa — karta wejść/wyjść" · waiting for analysis' in text
    assert "candidates: none yet" in text and 'show_photo("Z345")' in text
    print("\n--- hub_lookup Z345 ---\n" + text)
    hub.photo("Z346", recovery={"status": "analyzed", "board": "b", "analyzed_at": "2026-11-26T12:51:00+00:00"},
              candidates=[{"k": 1, "status": "proposed", "name": "NE555", "cell": "C4"}])
    text = await chat_read.hub_lookup(hub.deps, "z346")
    assert "analysed 26.11 13:51" in text and 'K1 proposed "NE555" at C4' in text
    hub.photo("Z347")
    assert "recovery" not in await chat_read.hub_lookup(hub.deps, "Z347")
    hub.deps.camera_photos = None
    assert "Not available here: bench photos" in await chat_read.hub_lookup(hub.deps, "Z345") or \
        "not available here: bench photos" in await chat_read.hub_lookup(hub.deps, "Z345")


# --- nothing found ----------------------------------------------------------------------------------


async def test_nothing_found_lists_every_kind_checked(hub):
    text = await chat_read.hub_lookup(hub.deps, "Q77")
    assert text.startswith('"Q77": nothing found. Checked: parts (#id, bag P-numbers), units, Add queue')
    for kind in ("orders (name, shop, number)", "boxes and compartments (empty ones too)", "bench photos (Z…)"):
        assert kind in text
    assert "nothing found" in await chat_read.hub_lookup(hub.deps, "P999999")
    assert "overview" not in await chat_read.hub_lookup(hub.deps, "")  # an empty query is an overview, no error


# --- orders -------------------------------------------------------------------------------------------


async def test_order_with_94_lines_pages_and_state(hub):
    order_id = await hub.order(94)
    text = await chat_read.hub_lookup(hub.deps, "WM2611160869")
    assert f'ORDER [[order:{order_id}]] "SCLC - zmaoiwnei do iC-TESTER" · LCSC · no. WM2611160869' in text
    assert "parcel: in transit · lines: 94 waiting, 0 approved, 0 rejected" in text
    assert "place for the whole order: not set (71 lines have the assistant's box, 23 none)" in text
    assert "lines 1–20 of 94 (page=2 for more):" in text
    assert "C1001 · Part 1 · x2" in text and "C1021" not in text
    assert len(text) <= chat_read.TEXT_CAP
    print("\n--- hub_lookup order (page 1, head) ---\n" + "\n".join(text.splitlines()[:8]))
    page2 = await chat_read.hub_lookup(hub.deps, "WM2611160869", page=2)
    assert "lines 21–40 of 94" in page2 and "C1021" in page2 and "C1001 " not in page2
    last = await chat_read.hub_lookup(hub.deps, "WM2611160869", page=5)
    assert "lines 81–94 of 94:" in last and "page=" not in last.split("lines 81–94")[1].splitlines()[0]
    # by words, by the item number, and on arrival
    assert f"[[order:{order_id}]]" in await chat_read.hub_lookup(hub.deps, "iC-TESTER")
    assert f"[[order:{order_id}]]" in await chat_read.hub_lookup(hub.deps, f"item {order_id}")
    await hub.queue.set_delivery(order_id, "arrived")
    assert "parcel: arrived" in await chat_read.hub_lookup(hub.deps, "WM2611160869")
    # the place of the whole order, once chosen
    await hub.proposals.set_item_locations(order_id, "K05")
    assert "place for the whole order: K05 (all 94 waiting lines)" in await chat_read.hub_lookup(hub.deps, "WM2611160869")


async def test_word_search_caps_and_one_hit_expands(hub):
    for n in range(12):
        item_id = await hub.item(label_no=4000 + n)
        await hub.proposals.create(item_id, [({"name": f"Dioda zenera {n}"}, {})])
    text = await chat_read.hub_lookup(hub.deps, "dioda zenera")
    assert 'QUEUE (12 for "dioda zenera"):' in text
    assert text.count("\n  P40") == chat_read.ROWS_PER_KIND and "…and 4 more" in text
    one = await chat_read.hub_lookup(hub.deps, "zenera 11")
    assert "a thing in the Add queue, NOT in stock yet" in one and "Dioda zenera 11" in one


async def test_character_cap(hub, monkeypatch):
    await hub.order(94)
    monkeypatch.setattr(chat_read, "LINES_PAGE", 94)
    text = await chat_read.hub_lookup(hub.deps, "WM2611160869")
    assert len(text) <= chat_read.TEXT_CAP and text.endswith("…(cut, narrow the query)")
    for n in range(60):
        await hub.store.create_location(f"M{n + 30} POJEMNIK Z BARDZO DŁUGĄ NAZWĄ NUMER {n}", None)
    text = await chat_read.boxes(hub.deps)
    assert len(text) <= chat_read.TEXT_CAP
    assert text.count("\n  M") <= chat_read.BOX_ROWS


# --- the codes note ----------------------------------------------------------------------------------------


async def test_codes_note_finds_three_kinds_in_one_sentence(hub):
    await hub.item(label_no=1193)
    hub.photo("Z345", recovery={"status": "waiting", "board": "x"})
    note = await chat_read.codes_note(hub.deps, "p1193 zrobiłem zdjęcie, pudełko K05 jest puste, a /odzysk Z345")
    assert note.startswith("codes in the message: P1193 = Add-queue thing (item ")
    assert "not in stock" in note and f'K05 = box "{K05}", empty' in note
    assert "Z345 = bench photo, recovery board waiting for analysis" in note
    assert len(note) <= chat_read.NOTE_CAP and "[" not in note
    print("\n--- codes_note ---\n" + note)


async def test_codes_note_ignores_ordinary_words_and_unknowns(hub):
    for text in ("zasilacz 5V 2A, rezystor 0805, ESP32 i LM2596, BC547, 10k", "ile mam 1/2 W, 24V/2A, I/O", ""):
        assert await chat_read.codes_note(hub.deps, text) == "", text
    note = await chat_read.codes_note(hub.deps, "co to P99999 i #99999 oraz Z999 i M99/07, a Q77 nic")
    assert "P99999 = unknown (not a stocked bag, not an Add queue thing)" in note
    assert "#99999 = unknown (no part with that id)" in note and "Z999 = unknown" in note
    assert "M99/07 = unknown (no such box or compartment)" in note and "Q77" not in note
    # at most five codes, one line each
    many = await chat_read.codes_note(hub.deps, "P1 P2 P3 P4 P5 P6 P7")
    assert many.count(" = ") == 5


async def test_codes_note_never_raises(hub):
    class Broken:
        async def list_locations(self):
            raise RuntimeError("down")

        async def list_parts(self):
            raise RuntimeError("down")

        async def get_part(self, *a, **k):
            raise RuntimeError("down")

        async def get_unit(self, *a, **k):
            raise RuntimeError("down")

    deps = chat_read.ReadDeps(store=Broken())
    for text in ("K05 P1193 Z345 #12 A5", "\x00\ud800 P1", "((((" * 5000, None):
        assert isinstance(await chat_read.codes_note(deps, text), str)
    assert await chat_read.codes_note(chat_read.ReadDeps(store=None), "K05") == ""


async def test_a_unit_and_a_part_line_in_the_note(hub):
    [unit] = await hub.store.add_units(126, 1)
    note = await chat_read.codes_note(hub.deps, f"co z {unit['label']}? i #126")
    assert f"{unit['label']} = unit {unit['label']} of HC-SR501" in note
    assert "#126 = part HC-SR501" in note


# --- links and the digest -----------------------------------------------------------------------------------------


async def test_link_for(hub):
    item_id = await hub.item(label_no=1193)
    order_id = await hub.order(3)
    hub.photo("Z345", recovery={"status": "waiting", "board": "b"})
    hub.photo("Z346")
    link = await chat_read.link_for(hub.deps, "item", "P1193", "pl")
    assert link == {"label": "P1193 · zdjęcie · czeka", "href": f"#/add/item/{item_id}"}
    assert (await chat_read.link_for(hub.deps, "item", str(item_id), "en"))["label"] == \
        "P1193 · photo · waiting; recognition not asked yet"
    assert await chat_read.link_for(hub.deps, "item", "P777", "pl") is None
    assert await chat_read.link_for(hub.deps, "item", str(order_id), "pl") is None  # an order has [[order:]]
    assert (await chat_read.link_for(hub.deps, "order", str(order_id), "pl"))["href"] == f"#/add/orders/{order_id}"
    assert await chat_read.link_for(hub.deps, "order", str(item_id), "pl") is None
    assert await chat_read.link_for(hub.deps, "photo", "z345", "pl") == {
        "label": "Z345 · płytka do odzysku · czeka na analizę", "href": "#/module/camera/recovery/Z345"}
    assert (await chat_read.link_for(hub.deps, "photo", "Z346", "en"))["href"] == "#/module/camera/photo/Z346"
    assert await chat_read.link_for(hub.deps, "photo", "Z9", "pl") is None
    assert await chat_read.link_for(chat_read.ReadDeps(store=hub.store), "item", "P1193", "pl") is None


async def test_digest_scope_note(hub):
    item_id = await hub.item(label_no=1193)

    def queues():
        return hub.queue, hub.proposals

    empty = await chat_read.digest_scope_note(hub.store, queues, "K05")
    assert 'Miejsce K05 „K05 KARTON PROJEKTU IC-TESTER” istnieje: pudełko bez przegródek, puste (0 części).' == empty
    assert "przegródek: 2" in await chat_read.digest_scope_note(hub.store, queues, "M19")
    assert "przegródka" in await chat_read.digest_scope_note(hub.store, queues, "M19/01")
    assert await chat_read.digest_scope_note(hub.store, queues, "A/A1") == ""  # not empty / sample box
    queued = await chat_read.digest_scope_note(hub.store, queues, "P1193")
    assert queued.startswith(f"P1193 nie jest jeszcze w magazynie: to rzecz w kolejce Do dodania (pozycja {item_id}")
    assert await chat_read.digest_scope_note(hub.store, queues, "P412") == ""  # a stocked bag
    assert await chat_read.digest_scope_note(hub.store, queues, None) == ""
    assert await chat_read.digest_scope_note(hub.store, queues, "czujniki") == ""


# --- the state of a board analysis (docs 11.4) -------------------------------------------------------------------


async def test_recovery_board_shows_the_analysis_job_state(hub):
    from bom_agent.jobs import JobBoard

    board = JobBoard(hub.store.path)
    hub.deps.job_board = lambda: board
    hub.photo("Z345", recovery={"status": "waiting", "board": "avid"})
    assert "waiting for analysis" in await chat_read.hub_lookup(hub.deps, "Z345")
    job = board.create("recovery", {"photo": "Z345", "board": "avid", "note": ""})
    text = await chat_read.hub_lookup(hub.deps, "Z345")
    assert "analysis ordered " in text and "(waiting)" in text
    note = await chat_read.codes_note(hub.deps, "co z Z345?")
    assert "Z345 = bench photo, recovery board analysis ordered " in note and "(waiting)" in note
    link = await chat_read.link_for(hub.deps, "photo", "Z345", "pl")
    assert link["label"].startswith("Z345 · płytka do odzysku · analiza zlecona ")
    board.take([job["id"]], "api")
    assert "analysis running since " in await chat_read.hub_lookup(hub.deps, "Z345")
    assert "analiza trwa od " in (await chat_read.link_for(hub.deps, "photo", "Z345", "pl"))["label"]
    board.finish(job["id"], ok=False, note="brak klucza API")
    text = await chat_read.hub_lookup(hub.deps, "Z345")
    assert "waiting for analysis; last analysis failed:" in text
    hub.photo("Z345", recovery={"status": "analyzed", "board": "avid", "analyzed_at": "2026-11-26T13:06:00+00:00"},
              candidates=[{"k": 1, "status": "proposed", "name": "a"}, {"k": 2, "status": "proposed", "name": "b"}])
    assert "analysed 26.11 14:06, 2 candidates" in await chat_read.hub_lookup(hub.deps, "Z345")
    # without a job board the state still reads
    hub.deps.job_board = None
    assert "analysed" in await chat_read.hub_lookup(hub.deps, "Z345")


async def test_queue_screen_note_bits(hub):
    item_id = await hub.item(label_no=1193)
    order_id = await hub.order(94)
    other = await hub.order(2, ref="WM1", name="Druga paczka")
    await hub.queue.set_delivery(other, "arrived")
    pid = (await hub.proposals.create(item_id, [({"name": "Przełącznik SS12D00"}, {})]))[0].id
    hub.photo("Z345", recovery={"status": "waiting", "board": "x"})
    bits, chips = await chat_read.queue_screen(hub.deps, {"item_id": item_id, "proposal_id": pid, "photo": "z345"}, "en")
    assert bits[0] == f"queue item P1193 (item {item_id}, photo, 1 proposal waiting for the person)"
    assert bits[1] == f'open card line {pid} "Przełącznik SS12D00"'
    assert bits[2] == "bench photo Z345 (recovery board, waiting for analysis)"
    assert chips == {"item": "thing P1193", "photo": "photo Z345"}
    bits, chips = await chat_read.queue_screen(hub.deps, {"order_id": order_id}, "pl")
    assert bits == ['order "SCLC - zmaoiwnei do iC-TESTER" (LCSC, in transit, 94 lines waiting)']
    assert chips == {"order": f"zamówienie #{order_id}"}
    bits, _ = await chat_read.queue_screen(hub.deps, {"add_tab": "orders"}, "en")
    assert bits == ['orders tab: 1 in transit "SCLC - zmaoiwnei do iC-TESTER"']
    # unknown ids and a thing that is an order are handled silently
    assert await chat_read.queue_screen(hub.deps, {"item_id": 9999, "order_id": 9999, "proposal_id": 9999,
                                                   "photo": "Z9", "add_tab": "daily"}, "pl") == ([], {})
    bits, _ = await chat_read.queue_screen(hub.deps, {"item_id": order_id}, "en")
    assert bits[0].startswith('order "SCLC')
    assert await chat_read.queue_screen(hub.deps, {"item_id": "x", "photo": "<b>"}, "en") == ([], {})
