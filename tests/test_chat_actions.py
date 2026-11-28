# ruff: noqa: F811 — the `hub` fixture is imported from tests/test_chat.py and used as an argument
"""The chat's action cards, second batch (plan 2026-11, stage 2, P2.2 / P2.7): place, set_quantity,
mark_checked, edit_part, add_note, project_add_line and the note about a screen that becomes a
GitHub issue. Same fixtures as tests/test_chat.py: a scripted fake model, a fake GitHub on a mock
transport — never the network."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from bom_agent import app_settings, chat_actions
from bom_agent.projects import ProjectBoard
from bom_agent.store import Accuracy
from tests import fake_anthropic as fa
from tests.fake_github import FakeGitHub
from tests.test_chat import (  # noqa: F401 — `hub` is the fixture
    HAIKU,
    SONNET,
    by_model,
    hub,
    kinds,
)

# --- helpers ----------------------------------------------------------------------------------


def propose(hub, args, *, lang="pl", careful=False, cid=None, text="zrób to"):
    """The model proposes `args` on the way a real turn would; returns (cid, events)."""
    hub.fake.calls.clear()
    call = fa.tool("propose_action", args)
    if careful:  # the fast model is handed up before the tool runs
        hub.fake.script = by_model({HAIKU: [fa.reply(call)], SONNET: [fa.reply(call), fa.reply("Karta czeka.")]})
    else:
        hub.fake.script = [fa.reply(call), fa.reply("Karta czeka.")]
    cid = cid or hub.new()
    return cid, hub.send(cid, text, context={"lang": lang, "route": "#/part/126", "name": "part", "part_id": 126})


def card_of(events):
    cards = [e["proposal"] for e in events if e["t"] == "proposal"]
    assert len(cards) == 1, events
    return cards[0]


def refusal(hub, args, **kw) -> str:
    """What the model is told when the proposal is impossible; no card exists."""
    count = hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0]
    cid, events = propose(hub, args, **kw)
    assert "proposal" not in kinds(events)
    result = hub.fake.calls[-1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == count
    return result["content"]


def act(hub, cid, card, what):
    return hub.c.post(f"/api/chat/conversations/{cid}/proposals/{card['id']}/{what}")


async def agent_batches(hub):
    return await hub.store.history(actor="agent")


def part_card(hub, part=126):
    return hub.c.get(f"/api/warsztat/parts/{part}").json()


def stock_boxes(hub, part=126):
    return [s["box"] for s in part_card(hub, part)["stock"]]


async def make_boxes(hub):
    """Kuweta A2 (plain) and Kuweta A3 with three compartments 01..03 in the Karton A."""
    a2 = await hub.store.create_location("Kuweta A2", 10)
    a3 = await hub.store.create_location("Kuweta A3", 10)
    layout = {"rows": 1, "cols": 3, "cells": [{"n": i + 1, "r": 0, "c": i, "h": 1, "w": 1} for i in range(3)]}
    await hub.store.set_location_layout(a3.id, json.dumps(layout))
    cells = [await hub.store.create_location(f"{n:02d}", a3.id) for n in (1, 2, 3)]
    return a2, a3, cells


# --- place -----------------------------------------------------------------------------------------


async def test_place_a_loose_part_then_undo(hub):
    cid, events = propose(hub, {"kind": "place", "part": "#127", "box": "A/A1"})
    card = card_of(events)
    assert card["kind"] == "place" and card["state"] == "pending" and card["title"] == "Włożyć do A/A1"
    assert card["lines"] == ["Tranzystor BC547B NPN TO-92 · #127", "Z: „luzem” → Do: A/A1 (Kuweta A1)"]
    assert stock_boxes(hub, 127) == [None]  # nothing written yet
    assert await agent_batches(hub) == []

    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["can_undo"] is True and "A/A1" in done["result"]["text"]
    assert stock_boxes(hub, 127) == [11]
    history = await agent_batches(hub)
    assert len(history) == 1 and history[0]["actor"] == "agent"
    assert act(hub, cid, card, "confirm").status_code == 409

    undone = act(hub, cid, card, "undo").json()["proposal"]
    assert undone["state"] == "undone" and undone["can_undo"] is False
    assert stock_boxes(hub, 127) == [None]
    assert hub.conv(cid)["messages"][-1]["proposals"][0]["state"] == "undone"


async def test_place_moves_a_part_from_the_one_box_it_lies_in(hub):
    a2, _a3, _cells = await make_boxes(hub)
    cid, events = propose(hub, {"kind": "place", "part": "P412", "box": "Kuweta A2"})
    card = card_of(events)
    assert card["title"] == "Przenieść do A/A2"
    assert card["lines"] == ["HC-SR501 czujnik ruchu PIR · #126 · P412", "Z: A/A1 (Kuweta A1) → Do: A/A2 (Kuweta A2)"]
    assert act(hub, cid, card, "confirm").json()["proposal"]["state"] == "done"
    assert stock_boxes(hub) == [a2.id]
    assert len(await agent_batches(hub)) == 1
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert stock_boxes(hub) == [11]


async def test_place_into_a_named_compartment_and_the_box_id_form(hub):
    _a2, a3, cells = await make_boxes(hub)
    cid, events = propose(hub, {"kind": "place", "part": "#127", "box": "A/A3/02"})
    card = card_of(events)
    assert card["lines"][1] == "Z: „luzem” → Do: A/A3/02 (Kuweta A3 › 02)"
    act(hub, cid, card, "confirm")
    assert stock_boxes(hub, 127) == [cells[1].id]
    # An id works too (what the card stores), and the compartment name alone is ambiguous only if it is.
    assert a3.id != cells[1].id
    cid2, events2 = propose(hub, {"kind": "place", "part": "#128", "box": f"#{cells[2].id}"})
    assert card_of(events2)["title"] == "Włożyć do A/A3/03"


async def test_place_refuses_a_box_with_compartments_without_one(hub):
    await make_boxes(hub)
    text = refusal(hub, {"kind": "place", "part": "#127", "box": "A/A3"})
    assert "ma przegródki" in text and "A/A3/01, A/A3/02, A/A3/03" in text and "zapytaj osobę" in text
    # A compartment that is taken is no longer offered as free.
    await hub.store.add_stock(128, amount=1, accuracy=Accuracy.EXACT, location_id=(await hub.store.list_locations())[-3].id)
    text = refusal(hub, {"kind": "place", "part": "#127", "box": "Kuweta A3"})
    assert "A/A3/01" not in text.split("Wolne przegródki:")[1] and "A/A3/02" in text


async def test_place_into_a_bag_box_needs_no_compartment(hub):
    await hub.store.set_hub_setting("box_codes", [{"code": "K", "text": "torby", "bags": True}])
    bag = await hub.store.create_location("Karton K01", None)
    layout = {"rows": 1, "cols": 2, "cells": [{"n": 1, "r": 0, "c": 0, "h": 1, "w": 1}, {"n": 2, "r": 0, "c": 1, "h": 1, "w": 1}]}
    await hub.store.set_location_layout(bag.id, json.dumps(layout))
    cid, events = propose(hub, {"kind": "place", "part": "#127", "box": "K01"})
    assert card_of(events)["title"] == "Włożyć do K01"


async def test_place_refusals(hub):
    a2, _a3, _cells = await make_boxes(hub)
    # Same place.
    assert "już jest w A/A1" in refusal(hub, {"kind": "place", "part": "#126", "box": "A/A1"})
    # Unknown box: nothing is created, the model is told what exists.
    text = refusal(hub, {"kind": "place", "part": "#126", "box": "Z/Z9"})
    assert "Nie ma pudełka" in text and "nie zakładam" in text and "A/A1" in text
    assert len(await hub.store.list_locations()) == 7  # Karton A, A1 and the five made above: no new one
    # A recovery slot is not a place for the chat.
    root = await hub.store.create_location("Odzysk", None)
    await hub.store.create_location("Slot 1", root.id)
    assert "odzysku" in refusal(hub, {"kind": "place", "part": "#127", "box": "Odzysk/Slot 1"})
    # Several boxes, no `from_box`: it asks which; with `from_box` it moves from that one.
    await hub.store.add_stock(126, amount=1, accuracy=Accuracy.EXACT, location_id=a2.id)
    text = refusal(hub, {"kind": "place", "part": "#126", "box": "A/A3/01"})
    assert "kilku pudełkach (A/A1, A/A2)" in text and "from_box" in text
    cid, events = propose(hub, {"kind": "place", "part": "#126", "box": "A/A3/01", "from_box": "A/A2"})
    card = card_of(events)
    assert card["lines"][1] == "Z: A/A2 (Kuweta A2) → Do: A/A3/01 (Kuweta A3 › 01)"
    assert "nie leży w A/A3" in refusal(hub, {"kind": "place", "part": "#126", "box": "A/A3/01", "from_box": "A/A3"})
    assert "nie leży w A/A3/02" in refusal(hub, {"kind": "place", "part": "#126", "box": "A/A3/01", "from_box": "A/A3/02"})
    # It still lies where it did until the card is confirmed.
    assert sorted(b for b in stock_boxes(hub)) == sorted([11, a2.id])


async def test_place_warns_about_a_full_box_but_the_ui_does_not_refuse_it(hub):
    a2, _a3, _cells = await make_boxes(hub)
    hub.c.post(f"/api/warsztat/boxes/{a2.id}/full", json={"full": True})
    cid, events = propose(hub, {"kind": "place", "part": "#127", "box": "A/A2"})
    assert card_of(events)["lines"][-1] == "Uwaga: to pudełko jest oznaczone jako pełne."


async def test_place_is_all_or_nothing(hub, monkeypatch):
    from bom_agent.store.sqlite import SqliteStore

    async def boom(self, part_ids):
        raise RuntimeError("plan nie odpowiada")

    cid, events = propose(hub, {"kind": "place", "part": "#127", "box": "A/A1"})
    monkeypatch.setattr(SqliteStore, "drop_placements", boom)
    failed = act(hub, cid, card_of(events), "confirm").json()["proposal"]
    assert failed["state"] == "failed" and failed["can_undo"] is False
    assert stock_boxes(hub, 127) == [None]  # the put-away that already ran was taken back


async def test_place_card_in_english(hub):
    await make_boxes(hub)
    cid, events = propose(hub, {"kind": "place", "part": "P412", "box": "A/A3/03"}, lang="en")
    card = card_of(events)
    assert card["title"] == "Move to A/A3/03"
    assert card["lines"] == ["HC-SR501 czujnik ruchu PIR · #126 · P412",
                             "From: A/A1 (Kuweta A1) → To: A/A3/03 (Kuweta A3 › 03)"]
    assert "Lies in: A/A3/03" in act(hub, cid, card, "confirm").json()["proposal"]["result"]["text"]


# --- set_quantity ------------------------------------------------------------------------------------


async def test_set_exact_quantity_keeps_low_and_undoes(hub):
    hub.c.post("/api/warsztat/parts/126/quantity", json={"kind": "exact", "n": 2, "low": True})
    before = len(hub.c.get("/api/history", params={"actor": "agent"}).json()["entries"])
    cid, events = propose(hub, {"kind": "set_quantity", "part": "P412", "mode": "exact", "n": 10})
    card = card_of(events)
    assert card["title"] == "Ustawić ilość: 10"
    assert card["lines"] == ["HC-SR501 czujnik ruchu PIR · #126 · P412", "Ilość: 2 → 10", "Pudełko: A/A1"]
    assert hub.q() == {"k": "exact", "n": 2}
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["result"]["text"] == "Zrobione. Ilość: 10"
    assert hub.q() == {"k": "exact", "n": 10} and part_card(hub)["row"]["low"] is True  # the mark survived
    assert len(await agent_batches(hub)) == before + 1 == 1
    undone = act(hub, cid, card, "undo").json()["proposal"]
    assert undone["state"] == "undone" and undone["result"]["text"] == "Cofnięte. Ilość: 2"
    assert hub.q() == {"k": "exact", "n": 2} and part_card(hub)["row"]["low"] is True


async def test_set_approximate_and_some(hub):
    cid, events = propose(hub, {"kind": "set_quantity", "part": "#127", "mode": "approx", "n": 50})
    card = card_of(events)
    assert card["title"] == "Ustawić ilość: około 50" and card["lines"][1] == "Ilość: około 200 → około 50"
    act(hub, cid, card, "confirm")
    assert hub.q(127) == {"k": "approx", "n": 50}
    cid2, events2 = propose(hub, {"kind": "set_quantity", "part": "#127", "mode": "some"}, cid=cid)
    card2 = card_of(events2)
    assert card2["title"] == "Ustawić ilość: jest" and card2["lines"][1] == "Ilość: około 50 → jest"
    act(hub, cid, card2, "confirm")
    assert hub.q(127) == {"k": "some", "n": None}
    act(hub, cid, card2, "undo")
    assert hub.q(127) == {"k": "approx", "n": 50}
    # A part with no stock gets its first entry.
    cid3, events3 = propose(hub, {"kind": "set_quantity", "part": "#128", "mode": "exact", "n": 5})
    card3 = card_of(events3)
    assert card3["lines"][1] == "Ilość: nie mam → 5"
    act(hub, cid3, card3, "confirm")
    assert hub.q(128) == {"k": "exact", "n": 5}


async def test_set_quantity_refusals(hub):
    assert "od 0" in refusal(hub, {"kind": "set_quantity", "part": "#126", "mode": "exact", "n": -1})
    assert "musi być liczbą" in refusal(hub, {"kind": "set_quantity", "part": "#126", "mode": "exact", "n": "dużo"})
    assert "Brakuje „n”" in refusal(hub, {"kind": "set_quantity", "part": "#126", "mode": "approx"})
    assert "exact, approx albo some" in refusal(hub, {"kind": "set_quantity", "part": "#126", "mode": "lots", "n": 1})
    # No-op.
    assert "już ma taką ilość (2)" in refusal(hub, {"kind": "set_quantity", "part": "#126", "mode": "exact", "n": 2})
    assert "już ma taką ilość (około 200)" in refusal(hub, {"kind": "set_quantity", "part": "#127", "mode": "approx", "n": 200})
    # Several places: the same reason the card's own form gives, already at proposal time.
    a2, _a3, _cells = await make_boxes(hub)
    await hub.store.add_stock(126, amount=1, accuracy=Accuracy.EXACT, location_id=a2.id)
    text = refusal(hub, {"kind": "set_quantity", "part": "#126", "mode": "exact", "n": 5})
    assert "kilku miejscach (A/A1, A/A2)" in text


async def test_set_quantity_card_in_english(hub):
    cid, events = propose(hub, {"kind": "set_quantity", "part": "#127", "mode": "approx", "n": 50}, lang="en")
    card = card_of(events)
    assert card["title"] == "Set the quantity: about 50" and card["lines"][1] == "Quantity: about 200 → about 50"
    assert act(hub, cid, card, "confirm").json()["proposal"]["result"]["text"] == "Done. Quantity: about 50"


# --- mark_checked -------------------------------------------------------------------------------------


async def test_mark_checked_and_undo(hub):
    cid, events = propose(hub, {"kind": "mark_checked", "part": "#127"})
    card = card_of(events)
    assert card["title"] == "Oznaczyć jako sprawdzoną"
    assert card["lines"] == ["Tranzystor BC547B NPN TO-92 · #127", "Stan: do sprawdzenia → sprawdzona"]
    assert part_card(hub, 127)["chk"] is True
    assert act(hub, cid, card, "confirm").json()["proposal"]["state"] == "done"
    assert part_card(hub, 127)["chk"] is False
    assert len(await agent_batches(hub)) == 1
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert part_card(hub, 127)["chk"] is True


async def test_mark_checked_refuses_a_checked_part(hub):
    assert "jest już sprawdzona" in refusal(hub, {"kind": "mark_checked", "part": "#126"})


# --- edit_part -------------------------------------------------------------------------------------------


async def test_edit_part_goes_through_the_careful_tier_and_undoes(hub):
    cid, events = propose(hub, {"kind": "edit_part", "part": "P412", "name": "HC-SR501 PIR", "package": "DIP-3",
                                "category": "Tranzystory", "mpn": "HC-SR501"}, careful=True)
    # The fast model is handed up BEFORE its card exists: only the careful model's card is stored.
    assert hub.fake.models == [HAIKU, SONNET, SONNET]
    assert [e["t"] for e in events if e["t"] == "escalate"] == ["escalate"]
    assert events[[e["t"] for e in events].index("escalate")]["reason"] == "card correction"
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == 1
    card = card_of(events)
    assert card["title"] == "Poprawić kartę części"
    assert card["lines"] == [
        "HC-SR501 czujnik ruchu PIR · #126 · P412",
        "Nazwa: „HC-SR501 czujnik ruchu PIR” → „HC-SR501 PIR”",
        "Nr katalogowy: (puste) → „HC-SR501”",
        "Obudowa: (puste) → „DIP-3”",
        "Kategoria: „Moduły → Czujniki” → „Tranzystory”",
    ]
    assert part_card(hub)["name"] == "HC-SR501 czujnik ruchu PIR"
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done"
    after = part_card(hub)
    assert after["name"] == "HC-SR501 PIR" and after["edit"]["package"] == "DIP-3"
    assert after["edit"]["mpn"] == "HC-SR501" and after["cat"] == 3
    history = await agent_batches(hub)
    assert len(history) == 1 and history[0]["actor"] == "agent"
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    back = part_card(hub)
    assert back["name"] == "HC-SR501 czujnik ruchu PIR" and back["edit"]["package"] == "" and back["cat"] == 2


async def test_edit_part_only_the_changed_keys_reach_update_fields(hub, monkeypatch):
    from bom_agent import warsztat_edit

    seen: list[dict[str, Any]] = []
    real = warsztat_edit.update_fields

    async def spy(store, part_id, changes):
        seen.append(dict(changes))
        await real(store, part_id, changes)

    monkeypatch.setattr(warsztat_edit, "update_fields", spy)
    cid, events = propose(hub, {"kind": "edit_part", "part": "#127", "name": "Tranzystor BC547B NPN TO-92",
                                "mpn": "BC547B", "what": "Mały tranzystor", "mount": "smd"}, careful=True)
    card = card_of(events)
    assert [line.split(":")[0] for line in card["lines"][1:]] == ["Opis", "Montaż"]
    assert card["lines"][2] == "Montaż: „THT” → „SMD”"
    act(hub, cid, card, "confirm")
    assert seen == [{"what": "Mały tranzystor", "mount": "SMD"}]


async def test_edit_part_params_and_description_multiline(hub):
    cid, events = propose(hub, {"kind": "edit_part", "part": "#126", "params": "5 V, 65 mA", "what": ""}, careful=True)
    card = card_of(events)
    assert card["lines"][1:] == ["Opis: „Pasywny czujnik podczerwieni” → (puste)", "Parametry: (puste) → „5 V, 65 mA”"]
    act(hub, cid, card, "confirm")
    after = part_card(hub)
    assert after["edit"]["params"] == "5 V, 65 mA" and after["what"] == ""


async def test_edit_part_refusals(hub):
    # Nothing changes.
    assert "nic się nie zmieni" in refusal(hub, {"kind": "edit_part", "part": "#126", "name": "HC-SR501 czujnik ruchu PIR"},
                                           careful=True)
    assert "Nie podano żadnego pola" in refusal(hub, {"kind": "edit_part", "part": "#126"}, careful=True)
    assert "nie może być pusta" in refusal(hub, {"kind": "edit_part", "part": "#126", "name": "  "}, careful=True)
    assert "SMD, THT" in refusal(hub, {"kind": "edit_part", "part": "#126", "mount": "BGA"}, careful=True)
    # An unknown category: the close ones are listed, none is created.
    text = refusal(hub, {"kind": "edit_part", "part": "#126", "category": "Czujnik ruchu"}, careful=True)
    assert "Nie ma kategorii" in text and "Moduły → Czujniki (#2)" in text and "nie zakładam" in text
    assert len(await hub.store.list_categories()) == 3
    assert "Nie ma kategorii" in refusal(hub, {"kind": "edit_part", "part": "#126", "category": "#999"}, careful=True)
    assert "za długie" in refusal(hub, {"kind": "edit_part", "part": "#126", "name": "x" * 300}, careful=True)


async def test_edit_part_fast_tier_is_handed_up_before_any_card(hub):
    args = {"kind": "edit_part", "part": "#126", "name": "Nowa nazwa"}
    hub.fake.script = by_model({HAIKU: [fa.reply(fa.tool("propose_action", args))],
                                SONNET: [fa.reply("Dobrze, ale poproszę o kartę.")]})
    events = hub.send(hub.new(), "popraw nazwę")
    assert hub.fake.models == [HAIKU, SONNET] and "proposal" not in kinds(events)
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == 0


async def test_edit_part_by_category_path_and_id(hub):
    cid, events = propose(hub, {"kind": "edit_part", "part": "#127", "category": "Moduły → Czujniki"}, careful=True)
    assert card_of(events)["lines"][1] == "Kategoria: „Tranzystory” → „Moduły → Czujniki”"
    cid2, events2 = propose(hub, {"kind": "edit_part", "part": "#127", "category": "#1"}, careful=True)
    assert card_of(events2)["lines"][1] == "Kategoria: „Tranzystory” → „Moduły”"


# --- add_note -------------------------------------------------------------------------------------------


async def test_add_note_appends_and_undoes(hub):
    hub.c.post("/api/warsztat/parts/126", json={"notes": "z odzysku"})
    cid, events = propose(hub, {"kind": "add_note", "part": "#126", "text": "Czujnik zbyt czuły w słońcu"})
    card = card_of(events)
    assert card["title"] == "Dopisać uwagę do części"
    assert card["lines"] == ["HC-SR501 czujnik ruchu PIR · #126 · P412",
                             "Dopisać do uwag: „Czujnik zbyt czuły w słońcu”"]
    assert part_card(hub)["notes"] == "z odzysku"
    assert act(hub, cid, card, "confirm").json()["proposal"]["state"] == "done"
    assert part_card(hub)["notes"] == "z odzysku\nCzujnik zbyt czuły w słońcu"  # appended, not replaced
    assert len(await agent_batches(hub)) == 1
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert part_card(hub)["notes"] == "z odzysku"


async def test_add_note_to_empty_notes_and_refusals(hub):
    cid, events = propose(hub, {"kind": "add_note", "part": "#127", "text": "pierwsza"})
    act(hub, cid, card_of(events), "confirm")
    assert part_card(hub, 127)["notes"] == "pierwsza"
    assert "Notatka jest pusta" in refusal(hub, {"kind": "add_note", "part": "#127", "text": "   "})
    assert "Brakuje parametrów: text" in refusal(hub, {"kind": "add_note", "part": "#127", "text": ""})
    assert "za długie" in refusal(hub, {"kind": "add_note", "part": "#127", "text": "x" * 1500})


async def test_add_note_card_in_english(hub):
    cid, events = propose(hub, {"kind": "add_note", "part": "#126", "text": "Works at 3.3 V"}, lang="en")
    card = card_of(events)
    assert card["title"] == "Add a note to the part" and card["lines"][1] == 'Add to the notes: "Works at 3.3 V"'


# --- project_add_line ---------------------------------------------------------------------------------------


def board(hub) -> ProjectBoard:
    return ProjectBoard(hub.store.path)


async def test_project_add_line_and_its_own_undo(hub):
    hub.c.post("/api/hub/projects", json={"name": "Robot"})
    batches_before = await hub.store.history()
    cid, events = propose(hub, {"kind": "project_add_line", "project": "PR1", "wanted": "NE555", "qty": 2})
    card = card_of(events)
    assert card["title"] == "Dodać do PR1: NE555 × 2"
    assert card["lines"] == ["PR1 · Robot", "Nowa linia: NE555 × 2"]
    assert board(hub).get(1)["items"] == []
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["can_undo"] is True
    [line] = board(hub).get(1)["items"]
    assert line["wanted"] == "NE555" and line["qty"] == 2 and line["part_id"] is None
    assert await hub.store.history() == batches_before  # project lines are not in History
    stored = hub.db().execute("SELECT handle_json FROM chat_proposal").fetchone()["handle_json"]
    assert json.loads(stored)["item"] == line["id"]
    undone = act(hub, cid, card, "undo").json()["proposal"]
    assert undone["state"] == "undone" and "usunięta z PR1" in undone["result"]["text"]
    assert board(hub).get(1)["items"] == []


async def test_project_undo_removes_exactly_the_created_line(hub):
    hub.c.post("/api/hub/projects", json={"name": "Robot"})
    hub.c.post("/api/hub/projects/1/items", json={"items": [{"wanted": "stara linia", "qty": 1}]})
    cid, events = propose(hub, {"kind": "project_add_line", "project": "Robot", "wanted": "LM358"})
    card = card_of(events)
    act(hub, cid, card, "confirm")
    hub.c.post("/api/hub/projects/1/items", json={"items": [{"wanted": "późniejsza linia", "qty": 3}]})
    assert [i["wanted"] for i in board(hub).get(1)["items"]] == ["stara linia", "LM358", "późniejsza linia"]
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert [i["wanted"] for i in board(hub).get(1)["items"]] == ["stara linia", "późniejsza linia"]


async def test_project_undo_is_refused_after_the_line_was_edited_or_removed(hub):
    hub.c.post("/api/hub/projects", json={"name": "Robot"})
    cid, events = propose(hub, {"kind": "project_add_line", "project": "PR1", "wanted": "NE555", "qty": 2})
    card = card_of(events)
    act(hub, cid, card, "confirm")
    line = board(hub).get(1)["items"][0]
    assert hub.c.patch(f"/api/hub/projects/items/{line['id']}", json={"qty": 5}).status_code == 200
    refused = act(hub, cid, card, "undo")
    assert refused.status_code == 409 and "zmieniona" in refused.json()["detail"]
    assert [i["qty"] for i in board(hub).get(1)["items"]] == [5]
    assert hub.conv(cid)["messages"][-1]["proposals"][0]["state"] == "done"  # still done, still undoable by hand
    # Removed by hand: nothing left to undo.
    hub.c.delete(f"/api/hub/projects/items/{line['id']}")
    gone = act(hub, cid, card, "undo")
    assert gone.status_code == 409 and "już nie ma" in gone.json()["detail"]


async def test_project_line_linked_to_a_part_defaults_to_its_name(hub):
    hub.c.post("/api/hub/projects", json={"name": "Robot"})
    cid, events = propose(hub, {"kind": "project_add_line", "project": "1", "part": "P412"})
    card = card_of(events)
    assert card["title"] == "Dodać do PR1: HC-SR501 czujnik ruchu PIR × 1"
    assert card["lines"][2] == "Część z magazynu: HC-SR501 czujnik ruchu PIR · #126 · P412"
    act(hub, cid, card, "confirm")
    [line] = board(hub).get(1)["items"]
    assert line["part_id"] == 126 and line["wanted"] == "HC-SR501 czujnik ruchu PIR" and line["qty"] == 1


async def test_project_add_line_refusals(hub):
    hub.c.post("/api/hub/projects", json={"name": "Robot"})
    assert "Nie ma takiego projektu" in refusal(hub, {"kind": "project_add_line", "project": "PR9", "wanted": "x"})
    assert "Nie ma takiego projektu" in refusal(hub, {"kind": "project_add_line", "project": "Dron", "wanted": "x"})
    assert "większe od zera" in refusal(hub, {"kind": "project_add_line", "project": "PR1", "wanted": "x", "qty": 0})
    assert "większe od zera" in refusal(hub, {"kind": "project_add_line", "project": "PR1", "wanted": "x", "qty": -2})
    assert "Czego szuka" in refusal(hub, {"kind": "project_add_line", "project": "PR1"})
    assert "Nie wiem, o którą część" in refusal(hub, {"kind": "project_add_line", "project": "PR1", "part": "P999"})
    assert board(hub).get(1)["items"] == []


async def test_project_add_line_in_english(hub):
    hub.c.post("/api/hub/projects", json={"name": "Robot"})
    cid, events = propose(hub, {"kind": "project_add_line", "project": "PR1", "wanted": "NE555", "qty": 2.5}, lang="en")
    card = card_of(events)
    assert card["title"] == "Add to PR1: NE555 × 2.5" and card["lines"][1] == "New line: NE555 × 2.5"
    assert act(hub, cid, card, "confirm").json()["proposal"]["result"]["text"] == "Done. Line added to PR1."


# --- the tool schema and the registry -------------------------------------------------------------------------


def test_registry_and_schema_offer_no_deletion():
    names = set(chat_actions.REGISTRY)
    assert names == {"take", "put_back", "place", "set_quantity", "mark_checked", "edit_part", "add_note",
                     "project_add_line", "screen_note",
                     "review_part", "rate_part", "find_datasheet", "describe_pins", "suggest_box",
                     "fix_queue_card", "place_queue_item", "reanalyse_queue_item", "order_arrived", "analyse_board"}
    assert not [n for n in names if "delete" in n or "remove" in n]
    tool = chat_actions.propose_tool()
    text = json.dumps(tool).lower()
    for word in ("delete", "remove", "erase", "drop"):
        assert word not in text, word
    props = tool["input_schema"]["properties"]
    assert set(props["kind"]["enum"]) == names
    for key, spec in props.items():
        assert spec["description"].strip(), key
    assert props["mode"]["enum"] == ["exact", "approx", "some"] and props["mount"]["enum"] == ["SMD", "THT", ""]
    assert props["n"]["type"] == "number"
    # Every kind's parameters are in the schema and its line in the description.
    for kind in chat_actions.REGISTRY.values():
        assert f"- {kind.name}:" in tool["description"]
        assert set(kind.params) <= set(props)
    assert len(json.dumps(tool)) < 8000  # the tool list is in every request


def test_the_model_cannot_pass_what_a_kind_does_not_take(hub):
    cid, events = propose(hub, {"kind": "place", "part": "#127", "box": "A/A1", "text": "x"})
    assert "proposal" not in kinds(events)
    assert "nie należą" in hub.fake.calls[1]["messages"][-1]["content"][0]["content"]


# ========================================================================================================
# The note about a screen -> GitHub issue (P2.7)
# ========================================================================================================

CONTEXT = {
    "route": "#/part/126", "name": "part", "part_id": 126, "lang": "pl", "version": "203",
    "viewport": {"w": 1440, "h": 900}, "title": "HC-SR501 czujnik ruchu PIR", "sheet": "more",
    "buttons": ["Wziąłem 1", "Odłożyłem 1", "Edytuj pola"],
}


@pytest.fixture
def gh(hub):
    """A GitHub on a mock transport, a saved key and the issue repo `o/r`."""
    fake = FakeGitHub()
    hub.c.app.state.github_client = lambda token: fake.client(token)
    app_settings.set_github_token("ghp_test_token_not_real")
    hub.c.put("/api/chat/settings", json={"issue_repo": "o/r"})
    return fake


def note(hub, cid, text="ten przycisk jest za mały", context=CONTEXT, status=200):
    r = hub.c.post(f"/api/chat/conversations/{cid}/screen-note", json={"text": text, "context": context})
    assert r.status_code == status, r.text
    return r.json()


def test_screen_note_makes_a_card_and_confirm_opens_one_issue(hub, gh):
    cid = hub.new()
    out = note(hub, cid)
    user, notice = out["messages"]
    assert user["role"] == "user" and user["kind"] == "screen_note" and user["text"] == "ten przycisk jest za mały"
    assert user["chip"] == "część #126 · P412"
    assert notice["role"] == "assistant" and notice["kind"] == "notice" and notice["code"] == "screen_note"
    assert notice["text"] == "Mogę to zgłosić — sprawdź kartę." and notice["cost_usd"] == 0
    [card] = notice["proposals"]
    assert card["kind"] == "screen_note" and card["state"] == "pending" and card["can_undo"] is False
    assert card["title"] == "Zgłosić uwagę do ekranu"
    assert card["lines"] == ["Uwaga: „ten przycisk jest za mały”", "Ekran: #/part/126 · część #126 · P412",
                             "Trafi jako zgłoszenie do o/r"]
    assert hub.fake.calls == [] and gh.issues == [] and gh.calls == []  # no model, no GitHub yet
    # The conversation returns both messages with the card.
    got = hub.conv(cid)
    assert [m["kind"] for m in got["messages"]] == ["screen_note", "notice"]
    assert got["messages"][1]["proposals"] == [card]
    assert got["conversation"]["title"] == "ten przycisk jest za mały"
    assert [c["id"] for c in hub.c.get("/api/chat/conversations").json()["conversations"]] == [cid]

    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["can_undo"] is False
    assert done["result"] == {"text": "Zgłoszenie #1 utworzone.", "url": "https://github.com/o/r/issues/1"}
    [issue] = gh.issues
    assert issue["title"] == "Uwaga do ekranu: ten przycisk jest za mały" and issue["labels"] == ["area:pwa"]
    body = issue["body"]
    assert "**Uwaga**\n\n> ten przycisk jest za mały" in body
    assert "- Trasa: `#/part/126`" in body and "- Ekran: `part`" in body
    assert "- Nagłówek na ekranie: `HC-SR501 czujnik ruchu PIR`" in body
    assert "`część #126 · P412`" in body and "#126, P412" in body  # what was open, from the rendered note
    assert "- Otwarty panel: `more`" in body
    assert "  - `Wziąłem 1`\n  - `Odłożyłem 1`\n  - `Edytuj pola`" in body and "(3)" in body
    assert "`v203`" in body and "1440 × 900" in body and "- Język: `pl`" in body
    assert f"- Rozmowa w czacie: `#{cid}`" in body
    assert re.search(r"- Data i godzina: \d{4}-\d{2}-\d{2} \d{2}:\d{2} \(\w+\)", body)
    assert gh.calls == [("POST", "/repos/o/r/issues")] and all(a == "Bearer ghp_test_token_not_real" for a in gh.auth)
    # Once only; nothing to undo.
    assert act(hub, cid, card, "confirm").status_code == 409
    assert act(hub, cid, card, "undo").status_code == 409
    assert len(gh.issues) == 1
    assert hub.c.get("/api/chat/notes").json() == {"notes": []}  # a note that went to GitHub is not kept locally
    assert hub.conv(cid)["messages"][1]["proposals"][0]["result"]["url"].endswith("/issues/1")


def test_screen_note_card_in_english_and_reject(hub, gh):
    cid = hub.new()
    out = note(hub, cid, text="the button is too small", context={**CONTEXT, "lang": "en"})
    notice = out["messages"][1]
    assert notice["text"] == "I can report this — check the card."
    [card] = notice["proposals"]
    assert card["title"] == "Report a note about this screen"
    assert card["lines"][0] == 'Note: "the button is too small"' and card["lines"][2] == "Goes in as an issue to o/r"
    assert act(hub, cid, card, "reject").json()["proposal"]["state"] == "rejected"
    assert act(hub, cid, card, "confirm").status_code == 409 and gh.issues == []


def test_issue_labels_come_from_the_settings(hub, gh):
    out = hub.c.put("/api/chat/settings", json={"issue_labels": ["area:pwa", "ui"]}).json()
    assert out["issue_labels"] == ["area:pwa", "ui"] and out["defaults"]["issue_labels"] == ["area:pwa"]
    cid = hub.new()
    [card] = note(hub, cid)["messages"][1]["proposals"]
    act(hub, cid, card, "confirm")
    assert gh.issues[0]["labels"] == ["area:pwa", "ui"]
    # A later change of the settings does not move a card already shown (repo and labels are fixed at proposal).
    [card2] = note(hub, cid)["messages"][1]["proposals"]
    hub.c.put("/api/chat/settings", json={"issue_labels": [], "issue_repo": "x/y"})
    act(hub, cid, card2, "confirm")
    assert gh.issues[1]["labels"] == ["area:pwa", "ui"] and gh.calls[-1] == ("POST", "/repos/o/r/issues")


def test_label_enhancement_is_refused_by_the_settings(hub):
    for bad in (["enhancement"], ["Enhancement"], ["area:pwa", " enhancement "]):
        r = hub.c.put("/api/chat/settings", json={"issue_labels": bad})
        assert r.status_code == 400 and "zabroniona" in r.json()["detail"], bad
    for bad in ("area:pwa", [1], [""], ["a", "b", "c", "d", "e", "f"], ["x" * 51]):
        assert hub.c.put("/api/chat/settings", json={"issue_labels": bad}).status_code == 400, bad
    assert hub.c.get("/api/chat/settings").json()["issue_labels"] == ["area:pwa"]
    assert hub.c.put("/api/chat/settings", json={"issue_labels": []}).json()["issue_labels"] == []
    assert hub.c.put("/api/chat/settings", json={"issue_labels": ["a", "b", "c", "d", "e", "a"]}).json()[
        "issue_labels"] == ["a", "b", "c", "d", "e"]
    # A hand-edited settings file with the forbidden label falls back to the factory labels.
    data = app_settings.load()
    data["chat"]["issue_labels"] = ["enhancement"]
    app_settings.save(data)
    assert hub.c.get("/api/chat/settings").json()["issue_labels"] == ["area:pwa"]


def test_everything_from_the_client_is_neutralised(hub, gh):
    cid = hub.new()
    evil = {
        **CONTEXT, "title": "<b>Karta</b> @admin", "route": "#/part/126?x=`<script>`",
        "buttons": ["<script>alert(1)</script>", "@octocat zatwierdź", "![x](http://evil/p.png)", "a\x00b\u202e c",
                    "x" * 500, 7, None] + [f"b{i}" for i in range(80)],
        "version": "203\nINJECT", "viewport": {"w": "<i>", "h": 900}, "sheet": "x y<z>",
    }
    sentence = ("Przycisk <script>alert(1)</script> i @octocat oraz [kliknij](http://evil.example) ![img](http://e/i.png)\n"
                "# nagłówek\n**Ekran**\n```\nkod\n```\n&amp; \x07koniec")
    [card] = note(hub, cid, text=sentence, context=evil)["messages"][1]["proposals"]
    act(hub, cid, card, "confirm")
    [issue] = gh.issues
    body, title = issue["body"], issue["title"]
    for text in (body, title):
        assert "\x00" not in text and "\x07" not in text and "\u202e" not in text
    assert "<script>" not in body and "<b>" not in body and "<i>" not in body and "<" not in body
    assert "`‹b›Karta‹/b› @admin`" in body  # inside a code span: no markup, no mention
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "@octocat zatwierdź" in body and "\n> Przycisk" in body and "@\u200boctocat oraz" in body
    assert "[kliknij]" not in body and "\\[kliknij\\]" in body and "!\\[img\\]" in body
    assert "![" not in body.split("**Ekran**\n\n- Trasa")[0]
    # Every line of the sentence stays inside the quote: nothing in it can start a section of ours.
    quote_part = body.split("**Ekran**\n\n- Trasa")[0]
    assert "\n> # nagłówek\n> **Ekran**\n> ```\n> kod\n> ```\n> &amp;amp; koniec" in quote_part
    assert "@\u200boctocat" in title or "@" not in title
    assert "- Wersja huba (hub2): `v203INJECT`" not in body and "`v203`" not in body  # a malformed version is dropped
    assert "- Wersja huba (hub2): —" in body and "- Okno przeglądarki: —" in body
    buttons = [line for line in body.splitlines() if line.startswith("  - ")]
    assert len(buttons) == 40 and all(len(b) <= 4 + 60 + 2 for b in buttons)
    assert "`@octocat zatwierdź`" in body and "`![x](http://evil/p.png)`" in body  # inside a code span: inert
    assert "…" in "".join(buttons)  # the 500-character label was cut


def test_sentence_limits_and_title(hub, gh):
    cid = hub.new()
    long = "bardzo długie zdanie " * 200
    [card] = note(hub, cid, text=long)["messages"][1]["proposals"]
    act(hub, cid, card, "confirm")
    [issue] = gh.issues
    assert issue["title"].startswith("Uwaga do ekranu: bardzo długie zdanie") and len(issue["title"]) <= 17 + 70
    assert issue["title"].endswith("…")
    quoted = [line for line in issue["body"].splitlines() if line.startswith("> ")]
    assert sum(len(line) - 2 for line in quoted) <= 2000
    # Several lines: the title is one line.
    [card2] = note(hub, cid, text="pierwsza linia\n\ndruga linia")["messages"][1]["proposals"]
    act(hub, cid, card2, "confirm")
    assert gh.issues[1]["title"] == "Uwaga do ekranu: pierwsza linia druga linia"


def test_github_error_fails_the_card_and_keeps_the_note(hub, gh):
    gh.issue_error = 403
    cid = hub.new()
    [card] = note(hub, cid, text="nie zgubcie tej uwagi")["messages"][1]["proposals"]
    failed = act(hub, cid, card, "confirm")
    assert failed.status_code == 200
    out = failed.json()["proposal"]
    assert out["state"] == "failed" and out["can_undo"] is False and out["result"]["url"] == ""
    assert "GitHub 403" in out["result"]["text"] and "zapisałem u siebie jako numer 1" in out["result"]["text"]
    assert "ghp_test_token_not_real" not in json.dumps(out)
    assert gh.issues == []
    notes = hub.c.get("/api/chat/notes").json()["notes"]
    assert len(notes) == 1 and notes[0]["text"] == "nie zgubcie tej uwagi" and notes[0]["route"] == "#/part/126"
    assert notes[0]["issue_url"] == "" and set(notes[0]) == {"id", "at", "text", "route", "issue_url"}
    assert act(hub, cid, card, "confirm").status_code == 409


def test_without_github_the_note_is_kept_at_once(hub):
    assert app_settings.github_token() == "" and hub.c.get("/api/chat/state").json()["github"] == {
        "configured": False, "repo": "szmidtpiotr/hobbylab-hub"}
    cid = hub.new()
    out = note(hub, cid, text="pierwsza")
    user, notice = out["messages"]
    assert user["kind"] == "screen_note" and notice["code"] == "note_saved" and notice["proposals"] == []
    assert "GitHub nie jest ustawiony" in notice["text"] and "Ustawienia → GitHub" in notice["text"]
    assert notice["text"].endswith("numer 1.")
    note(hub, cid, text="druga", context={**CONTEXT, "route": "#/box/11"})
    notes = hub.c.get("/api/chat/notes").json()["notes"]
    assert [n["text"] for n in notes] == ["druga", "pierwsza"]  # newest first
    assert notes[0]["route"] == "#/box/11" and notes[1]["id"] == 1
    assert hub.conv(cid)["messages"][1]["code"] == "note_saved"


def test_notes_list_is_capped_at_100(hub):
    hub.engine.ensure()
    for i in range(105):
        hub.engine.chat.add_note(f"n{i}", None)
    notes = hub.c.get("/api/chat/notes").json()["notes"]
    assert len(notes) == 100 and notes[0]["text"] == "n104"


def test_screen_note_works_when_chat_is_not_ready(hub, gh):
    hub.c.put("/api/chat/settings", json={"enabled": False})
    from bom_agent import assistant_api

    assistant_api.save_key(hub.tmp, "")
    state = hub.c.get("/api/chat/state").json()
    assert state["ready"] is False and state["github"] == {"configured": True, "repo": "o/r"}
    cid = hub.new()
    [card] = note(hub, cid)["messages"][1]["proposals"]
    assert act(hub, cid, card, "confirm").json()["proposal"]["state"] == "done" and len(gh.issues) == 1
    app_settings.set_github_token("")
    out = note(hub, cid, text="bez GitHuba")
    assert out["messages"][1]["code"] == "note_saved" and hub.fake.calls == []
    # The engine of the assistant is not "api": still fine.
    data = app_settings.load()
    data["assistant_engine"] = "agent"
    app_settings.save(data)
    assert note(hub, cid, text="jeszcze jedna")["messages"][1]["code"] == "note_saved"


def test_screen_note_input_errors(hub, gh):
    cid = hub.new()
    for text in ("", "   ", "\x00\x07", None):
        r = hub.c.post(f"/api/chat/conversations/{cid}/screen-note", json={"text": text, "context": CONTEXT})
        assert r.status_code == 400, text
    r = hub.c.post(f"/api/chat/conversations/{cid}/screen-note", json={"text": "x", "context": "not an object"})
    assert r.status_code == 400
    assert hub.c.post("/api/chat/conversations/999/screen-note", json={"text": "x"}).status_code == 404
    assert hub.conv(cid)["messages"] == []
    # No context at all is fine.
    out = hub.c.post(f"/api/chat/conversations/{cid}/screen-note", json={"text": "bez kontekstu"}).json()
    assert out["messages"][0]["chip"] == "" and out["messages"][1]["proposals"][0]["lines"][1] == "Ekran: —"
    [card] = out["messages"][1]["proposals"]
    act(hub, cid, card, "confirm")
    assert "- Trasa: —" in gh.issues[0]["body"]


def test_a_screen_note_does_not_reach_the_model(hub, gh):
    cid = hub.new()
    note(hub, cid, text="uwaga do ekranu")
    hub.fake.script = [fa.reply("Cześć.")]
    hub.send(cid, "pytanie")
    sent = hub.fake.calls[0]["messages"]
    assert len(sent) == 1 and "uwaga do ekranu" not in json.dumps(sent)


def test_the_model_proposes_a_screen_note_with_github(hub, gh):
    args = {"kind": "screen_note", "text": "przycisk Wziąłem jest za mały"}
    cid, events = propose(hub, args, careful=True, text="zgłoś, że przycisk jest za mały")
    assert hub.fake.models == [HAIKU, SONNET, SONNET]  # handed up BEFORE the tool ran: one card, one run
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == 1
    card = card_of(events)
    assert card["lines"] == ["Uwaga: „przycisk Wziąłem jest za mały”", "Ekran: #/part/126 · część #126 · P412",
                             "Trafi jako zgłoszenie do o/r"]
    act(hub, cid, card, "confirm")
    [issue] = gh.issues
    assert "> przycisk Wziąłem jest za mały" in issue["body"] and "`#/part/126`" in issue["body"]
    assert "- Widoczne przyciski: brak danych" in issue["body"]  # only a screen note carries the buttons
    assert hub.c.get("/api/chat/notes").json() == {"notes": []}


def test_the_model_proposes_a_screen_note_without_github(hub):
    args = {"kind": "screen_note", "text": "przycisk jest za mały"}
    cid, events = propose(hub, args, careful=True, text="zgłoś to")
    assert hub.fake.models == [HAIKU, SONNET, SONNET]
    assert "proposal" not in kinds(events)
    told = hub.fake.calls[2]["messages"][-1]["content"][0]
    assert "is_error" not in told
    assert told["content"].startswith("No card was made.") and "numer 1" in told["content"]
    assert "Ustawienia → GitHub" in told["content"]
    # Stored exactly once, although two model calls proposed it (the fast one was abandoned before its tool ran).
    notes = hub.c.get("/api/chat/notes").json()["notes"]
    assert len(notes) == 1 and notes[0]["text"] == "przycisk jest za mały" and notes[0]["route"] == "#/part/126"
    assert hub.db().execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == 0


def test_the_note_is_stored_even_when_github_goes_away_before_confirm(hub, gh):
    cid = hub.new()
    [card] = note(hub, cid)["messages"][1]["proposals"]
    app_settings.set_github_token("")
    out = act(hub, cid, card, "confirm").json()["proposal"]
    assert out["state"] == "failed" and "GitHub nie jest ustawiony" in out["result"]["text"]
    assert len(hub.c.get("/api/chat/notes").json()["notes"]) == 1 and gh.issues == []


async def test_create_issue_client_method():
    fake = FakeGitHub()
    client = fake.client("t")
    made = await client.create_issue("o", "r", "Tytuł", "Treść", ["a", "b"])
    assert made == {"number": 1, "html_url": "https://github.com/o/r/issues/1"}
    assert fake.issues == [{"number": 1, "title": "Tytuł", "body": "Treść", "labels": ["a", "b"]}]
    await client.create_issue("o", "r", "Bez etykiet", "x")
    assert fake.issues[1]["labels"] == []
    from bom_agent.github_client import GitHubError

    fake.issue_error = 410
    with pytest.raises(GitHubError) as caught:
        await client.create_issue("o", "r", "t", "b")
    assert caught.value.status == 410 and "410" in str(caught.value)
    with pytest.raises(GitHubError):
        await client.create_issue("o", "nope", "t", "b")


# --- stage 8A, piece 3: the Add queue and orders ------------------------------------------------------------

K05_NAME = "K05 KARTON PROJEKTU IC-TESTER"
ORDER_NAME = "SCLC - zmaoiwnei do iC-TESTER"


class Q:
    """The queue's own objects on the app's database file, and builders for things and orders."""

    def __init__(self, hub):
        from bom_agent.db import Database
        from bom_agent.intake.proposals import ProposalStore
        from bom_agent.intake.queue import IntakeQueue

        db = Database(hub.tmp / "bom.db")
        self.hub, self.queue, self.proposals = hub, IntakeQueue(db, hub.tmp / "photos"), ProposalStore(db)

    def thing(self, text="przełącznik suwakowy", label_no=1193) -> int:
        made = self.hub.c.post("/api/intake/voice", data={"text": text})
        assert made.status_code == 201, made.text
        item_id = made.json()["id"]
        if label_no:
            import sqlite3

            raw = sqlite3.connect(self.hub.tmp / "bom.db")
            with raw:
                raw.execute("UPDATE intake_item SET label_no = ? WHERE id = ?", (label_no, item_id))
            raw.close()
        return item_id

    async def card(self, item_id, name="Przełącznik SS12D00", **payload) -> int:
        [p] = await self.proposals.create(item_id, [({"name": name, "amount": 2, "category": "Czujniki",
                                                      "box_hint": "A/A1", **payload}, {"action": "create"})])
        return p.id

    async def order(self, lines=94, name=ORDER_NAME, ref="WM2611160869") -> tuple[int, list[int]]:
        made = self.hub.c.post("/api/intake/order",
                               files={"document": (f"{ref}.pdf", b"%PDF-1.4 " + ref.encode(), "application/pdf")})
        assert made.status_code == 201, made.text
        item_id = made.json()["id"]
        await self.queue.set_order_ref(item_id, ref)
        await self.queue.set_order_name(item_id, name)
        rows = await self.proposals.create(item_id, [
            ({"name": f"Część {n}", "supplier": "LCSC", "supplier_part_number": f"C{1000 + n}", "amount": 2,
              "box_hint": "A/A1" if n % 2 else ""}, {}) for n in range(1, lines + 1)])
        return item_id, [p.id for p in rows]

    async def places(self, item_id) -> dict[int, tuple[str, str]]:
        return {p.id: (p.status, str(p.payload.get("location") or ""))
                for p in await self.proposals.list(item_id=item_id, status=None, limit=500)}


@pytest.fixture
def q(hub):
    return Q(hub)


def last_card_texts(card):
    return card["title"], card["lines"]


async def test_fix_queue_card_goes_careful_matches_the_screen_and_undoes(hub, q):
    item_id, twin_id = q.thing(), q.thing(label_no=1194)
    pid, twin = await q.card(item_id), await q.card(twin_id)
    args = {"kind": "fix_queue_card", "item": "P1193", "name": "Przełącznik suwakowy SS12D00 3-pin",
            "mpn": "SS12D00G3", "n": 5, "mode": "approx"}
    cid, events = propose(hub, args, careful=True)
    card = card_of(events)
    assert card["title"] == "Poprawić propozycję P1193"
    assert card["lines"][0] == "Przełącznik SS12D00 (P1193)"
    assert 'Nazwa: „Przełącznik SS12D00” → „Przełącznik suwakowy SS12D00 3-pin”' in card["lines"]
    assert "Ilość: 2 → około 5" in card["lines"]
    assert card["lines"][-1].startswith("Po zmianie nazwy hub policzy podobne części od nowa")
    print("\nfix_queue_card PL:", card["title"], card["lines"])
    before = (await q.proposals.get(pid)).payload
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["can_undo"] is True
    # the screen's own endpoint on a twin does the same
    patched = hub.c.patch(f"/api/proposals/{twin}", json={
        "name": args["name"], "mpn": args["mpn"], "amount": 5, "instock_unknown": True, "bucket": ""})
    assert patched.status_code == 200
    mine, theirs = await q.proposals.get(pid), await q.proposals.get(twin)
    assert mine.payload == theirs.payload and mine.preview.get("stale") == theirs.preview.get("stale")
    # Undo writes the old values back, unless somebody changed a field since
    hub.c.patch(f"/api/proposals/{pid}", json={"mpn": "INNY"})
    refused = act(hub, cid, card, "undo")
    assert refused.status_code == 409 and "zmieniana od tamtej pory" in refused.json()["detail"]
    hub.c.patch(f"/api/proposals/{pid}", json={"mpn": "SS12D00G3"})
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    back = (await q.proposals.get(pid)).payload
    assert back["name"] == before["name"] and back["amount"] == 2 and not back.get("instock_unknown")
    assert back.get("mpn", "") == ""


async def test_fix_queue_card_rechecks_at_confirm_and_refuses_the_wrong_things(hub, q):
    item_id = q.thing()
    pid = await q.card(item_id)
    cid, events = propose(hub, {"kind": "fix_queue_card", "line": pid, "mpn": "ABC123"}, careful=True)
    card = card_of(events)
    await q.proposals.decide(pid, "approved")  # approved in the meantime
    failed = act(hub, cid, card, "confirm").json()["proposal"]
    assert failed["state"] == "failed" and "już approved" in failed["result"]["text"]
    assert (await q.proposals.get(pid)).payload.get("mpn") is None
    # refusals: no change, unknown thing, a category that does not exist, two proposals without a line
    other = q.thing(label_no=1195)
    first, second = await q.card(other), await q.card(other, name="Inny")
    assert "kilka propozycji" in refusal(hub, {"kind": "fix_queue_card", "item": "P1195", "mpn": "X"}, careful=True)
    assert "nic się nie zmieni" in refusal(hub, {"kind": "fix_queue_card", "line": first, "name": "Przełącznik SS12D00"},
                                           careful=True)
    assert "hub_lookup" in refusal(hub, {"kind": "fix_queue_card", "item": "P9999", "mpn": "X"}, careful=True)
    assert "Nie ma kategorii" in refusal(hub, {"kind": "fix_queue_card", "line": second, "category": "Zmyślona"},
                                         careful=True)
    # the fast tier does not get to propose it
    hub.fake.script = by_model({HAIKU: [fa.reply(fa.tool("propose_action", {"kind": "fix_queue_card", "line": first,
                                                                            "mpn": "Z"}))],
                                SONNET: [fa.reply("ok")]})
    events = hub.send(hub.new(), "popraw")
    assert "escalate" in kinds(events)


async def test_place_queue_item_matches_the_screen_and_undoes(hub, q):
    item_id, twin_id = q.thing(), q.thing(label_no=1194)
    cells = await make_boxes(hub)
    cid, events = propose(hub, {"kind": "place_queue_item", "item": "P1193", "box": "A/A1"})
    card = card_of(events)
    assert card["title"] == "Ustawić miejsce P1193: brak → A/A1"
    print("place_queue_item PL:", card["title"], card["lines"])
    assert act(hub, cid, card, "confirm").json()["proposal"]["state"] == "done"
    hub.c.post(f"/api/intake/{twin_id}/location", data={"text": "A/A1"})
    assert (await q.queue.get(item_id)).location_hint == (await q.queue.get(twin_id)).location_hint == "A/A1"
    # a second move shows the old place; undo gives it back; a place changed since is not overwritten
    _cid, events = propose(hub, {"kind": "place_queue_item", "item": f"item {item_id}", "box": "A/A3/02"}, cid=cid)
    card2 = card_of(events)
    assert card2["title"] == "Ustawić miejsce P1193: A/A1 → A/A3/02"
    assert act(hub, cid, card2, "confirm").json()["proposal"]["state"] == "done"
    assert (await q.queue.get(item_id)).location_hint == "A/A3/02"
    hub.c.post(f"/api/intake/{item_id}/location", data={"text": "A/A2"})
    assert act(hub, cid, card2, "undo").status_code == 409
    hub.c.post(f"/api/intake/{item_id}/location", data={"text": "A/A3/02"})
    assert act(hub, cid, card2, "undo").json()["proposal"]["state"] == "undone"
    assert (await q.queue.get(item_id)).location_hint == "A/A1"
    # refusals
    assert "ma przegródki" in refusal(hub, {"kind": "place_queue_item", "item": "P1193", "box": "A/A3"})
    assert "Nie ma pudełka" in refusal(hub, {"kind": "place_queue_item", "item": "P1193", "box": "Z/Z9"})
    assert "już ustawione" in refusal(hub, {"kind": "place_queue_item", "item": "P1193", "box": "A/A1"})
    assert cells  # (compartments exist)


async def test_place_queue_item_refuses_recovery_slots_and_things_that_no_longer_wait(hub, q):
    item_id = q.thing()
    root = await hub.store.create_location("Odzysk", None)
    box = await hub.store.create_location("Pudełko 1", root.id)
    await hub.store.create_location("P1-01", box.id)
    assert "miejsce odzysku" in refusal(hub, {"kind": "place_queue_item", "item": "P1193", "box": "P1-01"})
    cid, events = propose(hub, {"kind": "place_queue_item", "item": "P1193", "box": "A/A1"})
    card = card_of(events)
    hub.c.post(f"/api/intake/{item_id}/reject", data={"note": "nie to"})
    failed = act(hub, cid, card, "confirm").json()["proposal"]
    assert failed["state"] == "failed" and "odrzucone" in failed["result"]["text"]
    assert (await q.queue.get(item_id)).location_hint is None


async def test_place_for_an_order_line_goes_to_the_line(hub, q):
    order_id, lines = await q.order(3)
    cid, events = propose(hub, {"kind": "place_queue_item", "line": lines[0], "box": "A/A1"})
    card = card_of(events)
    assert card["title"] == f"Ustawić miejsce linii {lines[0]}: brak → A/A1"
    act(hub, cid, card, "confirm")
    assert (await q.places(order_id))[lines[0]] == ("pending", "A/A1")
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert (await q.places(order_id))[lines[0]] == ("pending", "")
    assert "zamówienie" in refusal(hub, {"kind": "place_queue_item", "item": f"item {order_id}", "box": "A/A1"})


async def test_reanalyse_queue_item_has_no_undo_and_does_what_the_screen_does(hub, q):
    item_id, twin_id = q.thing(), q.thing(label_no=1194)
    pid, twin = await q.card(item_id), await q.card(twin_id)
    await q.card(item_id, name="Drugi")
    await q.card(twin_id, name="Drugi")
    cid, events = propose(hub, {"kind": "reanalyse_queue_item", "item": "P1193", "note": "to jest SS12D00, nie SS12D01"})
    card = card_of(events)
    assert card["title"] == "Rozpoznać P1193 jeszcze raz z Twoją wskazówką?"
    assert "Obecne propozycje (2) zostaną odrzucone — tego nie da się cofnąć." in card["lines"]
    print("reanalyse_queue_item PL:", card["title"], card["lines"])
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["can_undo"] is False
    hub.c.post(f"/api/intake/{twin_id}/reanalyse", data={"note": "to jest SS12D00, nie SS12D01"})
    mine, theirs = await q.queue.get(item_id), await q.queue.get(twin_id)
    assert mine.recognize_requested_at and theirs.recognize_requested_at
    assert (mine.note, mine.payload_text.split("\n", 1)[1:]) == (theirs.note, theirs.payload_text.split("\n", 1)[1:])
    assert "Poprawka człowieka" in (mine.payload_text or "") + (mine.note or "")
    assert {s for s, _ in (await q.places(item_id)).values()} == {s for s, _ in (await q.places(twin_id)).values()} == {"rejected"}
    assert act(hub, cid, card, "undo").status_code == 409
    assert (await q.proposals.get(pid)).status == "rejected" and twin


async def test_reanalyse_rechecks_and_refuses(hub, q):
    item_id = q.thing()
    await q.card(item_id)
    cid, events = propose(hub, {"kind": "reanalyse_queue_item", "item": "P1193", "note": "x"})
    card = card_of(events)
    hub.c.post(f"/api/intake/{item_id}/reject", data={"note": "nie to"})
    failed = act(hub, cid, card, "confirm").json()["proposal"]
    assert failed["state"] == "failed" and "odrzucone" in failed["result"]["text"]
    order_id, _ = await q.order(2)
    assert "zamówienie" in refusal(hub, {"kind": "reanalyse_queue_item", "item": f"item {order_id}", "note": "x"})
    other = q.thing(label_no=1196)
    assert other and "wskazówkę" in refusal(hub, {"kind": "reanalyse_queue_item", "item": "P1196", "note": "   "})


async def test_order_arrived_with_an_empty_box_matches_the_screen_and_undoes_exactly(hub, q):
    k05 = await hub.store.create_location(K05_NAME, None)
    order_id, lines = await q.order(94)
    twin_id, twin_lines = await q.order(94, ref="WM2611160870", name="Bliźniak")
    for ls in (lines, twin_lines):
        hub.c.patch(f"/api/proposals/{ls[1]}", json={"location": "A/A1"})  # a line with its own earlier choice
    cid, events = propose(hub, {"kind": "order_arrived", "order": ORDER_NAME, "box": "K05"})
    card = card_of(events)
    assert card["title"] == f"Oznaczyć „{ORDER_NAME}” jako dostarczone i ustawić K05 dla 94 pozycji?"
    print("order_arrived PL:", card["title"], card["lines"])
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and "94 pozycji → K05" in done["result"]["text"]
    # the screen: order-place, then delivery
    hub.c.post(f"/api/intake/{twin_id}/order-place", json={"location": "K05"})
    hub.c.post(f"/api/intake/{twin_id}/delivery", json={"delivery": "arrived"})
    mine, theirs = await q.places(order_id), await q.places(twin_id)
    assert [v for v in mine.values()] == [v for v in theirs.values()] and all(v == ("pending", "K05") for v in mine.values())
    assert (await q.queue.get(order_id)).delivery == (await q.queue.get(twin_id)).delivery == "arrived"
    # one line is approved before the undo: it stays as it is, the 93 others go back
    await q.proposals.decide(lines[5], "approved")
    undone = act(hub, cid, card, "undo").json()["proposal"]
    assert undone["state"] == "undone" and "93" in undone["result"]["text"]
    after = await q.places(order_id)
    assert after[lines[5]] == ("approved", "K05")
    assert after[lines[1]] == ("pending", "A/A1")  # its own earlier choice is back
    assert all(v == ("pending", "") for k, v in after.items() if k not in (lines[1], lines[5]))
    assert (await q.queue.get(order_id)).delivery == "in_transit"
    assert k05.code == "K05"


async def test_order_arrived_variants_and_refusals(hub, q):
    await hub.store.create_location(K05_NAME, None)
    order_id, lines = await q.order(4)
    _, _, cells = await make_boxes(hub)
    # without a box: only the parcel
    cid, events = propose(hub, {"kind": "order_arrived", "order": f"item {order_id}"})
    card = card_of(events)
    assert card["title"] == f"Oznaczyć „{ORDER_NAME}” jako dostarczone?"
    act(hub, cid, card, "confirm")
    assert (await q.queue.get(order_id)).delivery == "arrived"
    assert all(v == ("pending", "") for v in (await q.places(order_id)).values())
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert (await q.queue.get(order_id)).delivery == "in_transit"
    await q.queue.set_delivery(order_id, "arrived")
    # already arrived: no box = nothing to do; with a box = only the place
    assert "już oznaczone" in refusal(hub, {"kind": "order_arrived", "order": "WM2611160869"})
    cid, events = propose(hub, {"kind": "order_arrived", "order": "WM2611160869", "box": "K05"})
    card = card_of(events)
    assert card["title"] == f"Ustawić K05 dla 4 pozycji zamówienia „{ORDER_NAME}”?"
    act(hub, cid, card, "confirm")
    assert act(hub, cid, card, "undo").json()["proposal"]["state"] == "undone"
    assert (await q.queue.get(order_id)).delivery == "arrived"  # the card did not turn it, so undo leaves it
    # refusals: a compartment, a recovery slot, an unknown box, an unknown order
    # the endpoint accepts a compartment (and refuses only a recovery slot), so the card does too
    cid3, events = propose(hub, {"kind": "order_arrived", "order": f"item {order_id}", "box": "A/A3/01"})
    assert "A/A3/01" in card_of(events)["title"]
    root = await hub.store.create_location("Odzysk", None)
    rbox = await hub.store.create_location("Pudełko 1", root.id)
    await hub.store.create_location("P1-01", rbox.id)
    assert "miejsce odzysku" in refusal(hub, {"kind": "order_arrived", "order": f"item {order_id}", "box": "P1-01"})
    assert hub.c.post(f"/api/intake/{order_id}/order-place", json={"location": "P1-01"}).status_code == 409
    assert hub.c.post(f"/api/intake/{order_id}/order-place", json={"location": "A/A3/01"}).status_code == 200
    assert cid3
    assert "Nie ma pudełka" in refusal(hub, {"kind": "order_arrived", "order": f"item {order_id}", "box": "Z/Z9"})
    assert "Nie ma takiego zamówienia" in refusal(hub, {"kind": "order_arrived", "order": "nie ma", "box": "K05"})
    assert cells


async def test_order_arrived_into_a_project_box_and_when_the_state_does_not_save(hub, q, monkeypatch):
    k05 = await hub.store.create_location(K05_NAME, None)
    await hub.store.set_project_box(k05.id, None)
    order_id, _ = await q.order(3)
    cid, events = propose(hub, {"kind": "order_arrived", "order": ORDER_NAME, "box": "K05"})
    card = card_of(events)
    assert any("pudełko projektu" in line for line in card["lines"])
    # the second step fails: the places go back, the card fails
    from bom_agent.intake.queue import IntakeError, IntakeQueue

    async def broken(self, item_id, delivery):
        raise IntakeError("nie zapisało")

    monkeypatch.setattr(IntakeQueue, "set_delivery", broken)
    failed = act(hub, cid, card, "confirm").json()["proposal"]
    assert failed["state"] == "failed" and "nie zapisało" in failed["result"]["text"]
    assert all(v == ("pending", "") for v in (await q.places(order_id)).values())


async def test_queue_cards_in_english(hub, q):
    await hub.store.create_location(K05_NAME, None)
    q.thing()
    order_id, _ = await q.order(5)
    cid, events = propose(hub, {"kind": "order_arrived", "order": ORDER_NAME, "box": "K05"}, lang="en")
    assert card_of(events)["title"] == f'Mark "{ORDER_NAME}" as arrived and set K05 for all 5 lines?'
    cid, events = propose(hub, {"kind": "reanalyse_queue_item", "item": "P1193", "note": "it is SS12D00"}, lang="en")
    card = card_of(events)
    assert card["title"] == "Recognise P1193 again with your hint?"
    assert card["lines"][-1] == "This cannot be undone."
    cid, events = propose(hub, {"kind": "place_queue_item", "item": "P1193", "box": "A/A1"}, lang="en")
    assert card_of(events)["title"] == "Set the place of P1193: none → A/A1"
    assert order_id


def test_the_cached_prefix_still_has_one_marker_and_the_new_parameters():
    from bom_agent import chat

    tools = chat.tool_defs()
    assert tools[-1]["name"] == "propose_action" and tools[-1]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in t for t in tools[:-1])
    props = tools[-1]["input_schema"]["properties"]
    assert props["item"]["type"] == "string" and props["line"]["type"] == "integer"
    assert props["order"]["type"] == "string" and props["photo"]["type"] == "string"
    for kind in ("fix_queue_card", "place_queue_item", "reanalyse_queue_item", "order_arrived"):
        assert kind in props["kind"]["enum"]
    assert "[[order:ID]]" in chat.system_text() and "parcel arrived" in chat.system_text()


# --- stage 8A, piece 4: analyse_board ----------------------------------------------------------------------------


def board_photo(hub, pid="Z345", **extra):
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (64, 36), (200, 30, 30)).save(out, "JPEG")
    photos = hub.c.app.state.camera_photos
    photos.put_image(pid, out.getvalue())
    photos.put_meta(pid, json.dumps({"id": pid, "source": "camera", "created": "2026-11-26 12:48:00", **extra}).encode(),
                    trashed=False)


def wake_recorder(hub, bench_online=True):
    """Wake and bench state of the chat's job dependencies replaced by recorders (no assistant, no bench)."""
    calls: list[str] = []
    original = hub.engine.job_deps

    async def wake(kind):
        calls.append(kind)
        return {"status": "started"}

    hub.engine.job_deps = lambda: {**original(), "wake": wake, "bench_online": lambda: bench_online}
    return calls


def no_card(hub, args, **kw) -> str:
    """A proposal that makes no card: not an error, the text goes back to the model as a result."""
    cid, events = propose(hub, args, **kw)
    assert "proposal" not in kinds(events)
    result = hub.fake.calls[-1]["messages"][-1]["content"][0]
    assert "is_error" not in result and result["content"].startswith("No card was made. ")
    return result["content"]


def recovery_jobs(hub):
    return hub.engine.job_deps()["job_board"]().active("recovery")


async def test_analyse_board_card_confirm_creates_one_job_and_wakes_and_undo_cancels(hub):
    board_photo(hub, recovery={"status": "waiting", "board": "avid1 lewa — karta wejść/wyjść"})
    woken = wake_recorder(hub)
    cid, events = propose(hub, {"kind": "analyse_board", "photo": "z345"})
    card = card_of(events)
    assert card["title"] == "Zlecić analizę Z345 asystentowi?"
    assert card["lines"][0] == "Płytka: „avid1 lewa — karta wejść/wyjść”"
    print("analyse_board PL:", card["title"], card["lines"])
    assert recovery_jobs(hub) == []
    done = act(hub, cid, card, "confirm").json()["proposal"]
    assert done["state"] == "done" and done["can_undo"] is True
    assert done["result"]["text"].endswith("Kandydaci pojawią się na ekranie Odzysku przy Z345.")
    jobs = recovery_jobs(hub)
    assert len(jobs) == 1 and jobs[0]["payload"]["photo"] == "Z345" and woken == ["recovery"]
    # a second order is refused while the first waits: no card, the text says since when
    assert "jest już zlecona" in no_card(hub, {"kind": "analyse_board", "photo": "Z345"})
    undone = act(hub, cid, card, "undo").json()["proposal"]
    assert undone["state"] == "undone" and recovery_jobs(hub) == []


async def test_analyse_board_undo_is_refused_once_the_assistant_took_the_job(hub):
    board_photo(hub, recovery={"status": "waiting", "board": "b"})
    wake_recorder(hub)
    cid, events = propose(hub, {"kind": "analyse_board", "photo": "Z345"}, lang="en")
    card = card_of(events)
    assert card["title"] == "Order the analysis of Z345 from the assistant?"
    act(hub, cid, card, "confirm")
    [job] = recovery_jobs(hub)
    hub.engine.job_deps()["job_board"]().take([job["id"]], "api")
    refused = act(hub, cid, card, "undo")
    assert refused.status_code == 409 and "already working" in refused.json()["detail"]
    assert len(recovery_jobs(hub)) == 1


async def test_analyse_board_texts_for_the_model_when_there_is_no_card(hub, monkeypatch):
    wake_recorder(hub)
    # unknown photo, a plain photo (not a board yet), an analysed board
    assert "Nie ma zdjęcia Z999" in no_card(hub, {"kind": "analyse_board", "photo": "Z999"})
    board_photo(hub, "Z346")
    text = no_card(hub, {"kind": "analyse_board", "photo": "Z346"})
    assert "nie jest jeszcze płytką do odzysku" in text and "[[photo:Z346]]" in text
    board_photo(hub, "Z347", recovery={"status": "analyzed", "board": "b", "analyzed_at": "2026-11-26T13:06:00+00:00"},
                candidates=[{"k": 1, "status": "proposed", "name": "NE555"}, {"k": 2, "status": "proposed", "name": "LM358"}])
    text = no_card(hub, {"kind": "analyse_board", "photo": "Z347"})
    assert "już przeanalizowane 26.11 14:06, kandydatów: 2" in text and "[[photo:Z347]]" in text
    # an order that is open or running says since when
    board_photo(hub, "Z348", recovery={"status": "waiting", "board": "b"})
    cid, events = propose(hub, {"kind": "analyse_board", "photo": "Z348"})
    act(hub, cid, card_of(events), "confirm")
    assert "jest już zlecona" in no_card(hub, {"kind": "analyse_board", "photo": "Z348"})
    [job] = recovery_jobs(hub)
    hub.engine.job_deps()["job_board"]().take([job["id"]], "api")
    assert "Asystent analizuje Z348 od" in no_card(hub, {"kind": "analyse_board", "photo": "Z348"})
    # not the API engine (the chat itself needs it, so the kind is asked directly): the honest sentence
    board_photo(hub, "Z349", recovery={"status": "waiting", "board": "b"})
    from bom_agent import assistant

    monkeypatch.setattr(assistant, "config", lambda: {"engine": "agent"})
    kind = chat_actions.REGISTRY["analyse_board"]
    for lang, words in (("pl", "tylko z silnikiem API"), ("en", 'type "/odzysk Z349"')):
        with pytest.raises(chat_actions.NoCard) as caught:
            await kind.check(hub.engine.action_context(lang), {"photo": "Z349"})
        assert words in str(caught.value)


async def test_analyse_board_texts_when_the_bench_is_off_and_when_nothing_wakes(hub):
    board_photo(hub, recovery={"status": "waiting", "board": "b"})
    wake_recorder(hub, bench_online=False)
    cid, events = propose(hub, {"kind": "analyse_board", "photo": "Z345"})
    done = act(hub, cid, card_of(events), "confirm").json()["proposal"]
    assert done["result"]["text"] == ("Zlecone. Stanowisko kamery jest teraz wyłączone, a wynik zapisuje się na nim — "
                                      "asystent zacznie, gdy stanowisko się połączy.")
    [job] = recovery_jobs(hub)
    hub.engine.job_deps()["job_board"]().cancel(job["id"])
    original = hub.engine.job_deps

    async def silent(kind):
        raise RuntimeError("no assistant")

    hub.engine.job_deps = lambda: {**original(), "wake": silent, "bench_online": lambda: True}
    cid, events = propose(hub, {"kind": "analyse_board", "photo": "Z345"}, lang="en")
    done = act(hub, cid, card_of(events), "confirm").json()["proposal"]
    assert done["result"]["text"] == "Ordered. The assistant checks for jobs every 5 minutes."
