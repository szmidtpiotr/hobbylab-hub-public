"""Numer rzeczy z kolejki („P367") do napisania na torebce albo kuwecie.

Rzecz dostaje numer w chwili dodania, zanim agent ją rozpozna, więc torebkę
da się opisać od razu przy stole. Zatwierdzenie zapisuje numer w komentarzu
stanu w Part-DB, a Warsztat znajduje część po tym numerze.
"""

import pytest
from test_intake_commit import FakeClient

from bom_agent.db import Database
from bom_agent.intake.commit import IntakeCommitter, PartSpec
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.partdb import PartDbStore, part_from_partdb, stock_from_partdb
from bom_agent.warsztat import lot_labels as _lot_labels
from bom_agent.warsztat import part_row as _part_row


def lot_labels(lots):
    return _lot_labels([stock_from_partdb(lot) for lot in lots])


def part_row(part, base):
    return _part_row(part_from_partdb(part), base)


@pytest.fixture
def queue(tmp_path):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    return IntakeQueue(db, tmp_path / "photos")


async def test_item_gets_its_number_when_added_before_recognition(queue):
    item = await queue.add_photo(b"\xff\xd8\xff-jpeg")
    assert item.status == "pending"
    assert item.label == "P1"
    assert item.as_dict()["label"] == "P1"


async def test_numbers_continue_from_the_counter_not_from_item_id(queue):
    """Numeracja wsteczna zajęła niskie numery — nowe idą za nimi."""
    queue.db.execute("UPDATE label_seq SET next = 611 WHERE id = 1")
    first = await queue.add_photo(b"\xff\xd8\xff-a")
    text = await queue.add_text("10 szt. BC557")
    assert (first.label, text.label) == ("P611", "P612")
    assert queue.db.next_label() == 613


async def test_extra_shot_keeps_the_number_and_does_not_use_one_up(queue):
    item = await queue.add_photo(b"\xff\xd8\xff-pierwsze")
    same = await queue.add_photo(b"\xff\xd8\xff-drugie", parent_id=item.id)
    after = await queue.add_photo(b"\xff\xd8\xff-nowa-rzecz")
    assert same.label == item.label == "P1"
    assert after.label == "P2"


def test_item_from_before_the_counter_has_no_number(queue):
    queue.db.execute(
        "INSERT INTO intake_item (kind, payload_text, created_at)"
        " VALUES ('manual', 'stare', '2026-08-01T00:00:00+00:00')"
    )
    row = queue.db.query_one("SELECT * FROM intake_item")
    from bom_agent.intake.queue import IntakeItem

    assert IntakeItem.from_row(row).label == ""


async def test_commit_writes_the_number_into_every_new_lot():
    client = FakeClient()
    committer = IntakeCommitter(PartDbStore(client))
    specs = [
        PartSpec.from_dict({"name": "HC-SR04", "amount": 2, "category": "Czujniki"}),
        # Istniejąca część: stan dokładany też dostaje numer torebki.
        PartSpec.from_dict({"name": "ESP32-WROOM-32 DevKit v1", "amount": 1}),
    ]

    plan = await committer.plan(specs, "A/A1", label="P367")
    assert "P367" in plan.as_text()
    await committer.execute(plan)

    lots = [payload for resource, payload in client.created if resource == "part_lots"]
    assert [lot["comment"] for lot in lots] == ["P367", "P367"]


async def test_commit_without_number_leaves_the_lot_comment_alone():
    client = FakeClient()
    committer = IntakeCommitter(PartDbStore(client))
    plan = await committer.plan(
        [PartSpec.from_dict({"name": "HC-SR04", "category": "Czujniki"})], "A/A1"
    )
    await committer.execute(plan)
    lot = dict(client.created)["part_lots"]
    assert "comment" not in lot


def test_only_queue_numbers_count_as_bag_labels():
    lots = [
        {"comment": "P367"},
        {"comment": "p12"},
        {"comment": "P367"},
        {"comment": "kupione na Allegro P5"},
        {"comment": ""},
        {},
    ]
    assert lot_labels(lots) == ["P367", "P12"]


def test_part_row_carries_labels_and_makes_them_searchable():
    part = {
        "id": 126,
        "name": "Ładowarka TP4056",
        "description": "x" * 600,
        "partLots": [{"amount": 1, "comment": "P367"}],
    }
    row = part_row(part, "https://warsztat.example")
    assert row["lbl"] == ["P367"]
    assert row["s"].startswith("P367")
