"""Job chips in the chat: the part card's five assistant buttons as confirm-before-write cards.

`POST /api/chat/conversations/{cid}/job` adds the person's chip and one card; "Zrób" must queue
EXACTLY what the old button's endpoint queued. Every job is proved the same way: a fresh app,
the OLD endpoint, a snapshot of the job board / rating requests / sorting plan / wake calls;
another fresh app, `…/job` + confirm, the same snapshot — the two must be equal. No model is
called and nothing leaves the machine (the one API call of "suggest a box" is replaced)."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from bom_agent import app_settings, assistant_api
from bom_agent import rating as rt
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.jobs import JobBoard
from bom_agent.store import PartChanges
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from tests.fake_partdb import sample

KEY = "sk-ant-api03-test-secret-9876"
KICAD_FIXTURES = Path(__file__).parent / "fixtures" / "kicad"
ANSWER = {"box": "A/A1", "new_box": "", "reason": "małe tranzystory idą do A1"}


@dataclass
class Rig:
    c: TestClient
    store: SqliteStore
    tmp: Path
    wakes: list[str] = field(default_factory=list)

    def new(self) -> int:
        return self.c.post("/api/chat/conversations").json()["id"]

    def job(self, cid: int, job: str, part_id: int = 126, expect: int = 200, **body: Any) -> dict[str, Any]:
        r = self.c.post(f"/api/chat/conversations/{cid}/job", json={"job": job, "part_id": part_id, **body})
        assert r.status_code == expect, r.text
        return r.json()

    def card(self, cid: int, job: str, part_id: int = 126, **body: Any) -> dict[str, Any]:
        return self.job(cid, job, part_id, **body)["messages"][1]["proposals"][0]

    def act(self, cid: int, card: dict[str, Any], what: str, expect: int = 200) -> dict[str, Any]:
        r = self.c.post(f"/api/chat/conversations/{cid}/proposals/{card['id']}/{what}")
        assert r.status_code == expect, r.text
        return r.json()

    def done(self, cid: int, job: str, part_id: int = 126, **body: Any) -> dict[str, Any]:
        card = self.card(cid, job, part_id, **body)
        return self.act(cid, card, "confirm")["proposal"]

    def board(self) -> JobBoard:
        return JobBoard(self.store.path)

    def db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.store.path)
        conn.row_factory = sqlite3.Row
        return conn

    def messages(self, cid: int) -> list[dict[str, Any]]:
        return self.c.get(f"/api/chat/conversations/{cid}").json()["messages"]

    def rating_db(self) -> Database:
        return self.c.app.state.queue.db

    async def snapshot(self) -> dict[str, Any]:
        """What a button leaves behind, without ids and clocks."""
        jobs = sorted(self.board().recent(100), key=lambda j: j["id"])
        requests = [{k: v for k, v in r.items() if k not in ("id", "created_at")}
                    for r in await rt.RatingRequests(self.rating_db()).open()]
        return {
            "jobs": [{k: j[k] for k in ("kind", "payload", "state", "run_at", "result")} for j in jobs],
            "ratings": requests,
            "plan": [{k: v for k, v in p.items() if k in ("part_id", "box", "location", "reason", "to")}
                     for p in await self.store.list_placements()],
            "wakes": list(self.wakes),
        }


@asynccontextmanager
async def rig(tmp_path: Path, monkeypatch, name: str = "a", *, kicad: bool = False, key: bool = True,
              answer: dict[str, str] | None = ANSWER):
    """A fresh app on its own files. One at a time: the settings file follows BOM_DB_PATH."""
    root = tmp_path / name
    root.mkdir()
    monkeypatch.setenv("BOM_DB_PATH", str(root / "bom.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("KICAD_DIR", raising=False)
    monkeypatch.setenv("HUB_TZ", "Europe/Warsaw")
    store = SqliteStore(root / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(root / "bom.db")
    db.migrate()
    if kicad:
        shutil.copytree(KICAD_FIXTURES, root / "kicad")
    settings = load_settings({
        "PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite", "HUB_DB_PATH": str(store.path),
        "BOM_DB_PATH": str(root / "bom.db"), "MEDIA_DIR": str(root / "media"),
    })
    app_settings.save({})
    assistant_api.save_key(root, KEY if key else "")
    app = create_app(settings, queue=IntakeQueue(db, root / "photos"))
    calls: list[str] = []
    original = app.state.assistant.want

    def want(kind: str) -> None:  # every wake starts here
        calls.append(kind)
        original(kind)

    app.state.assistant.want = want

    async def fake_suggest(api_key, model, part, boxes, legend):
        assert api_key == KEY
        return dict(answer or ANSWER)

    monkeypatch.setattr(assistant_api, "suggest_box", fake_suggest)
    with TestClient(app) as c:
        yield Rig(c, store, root, calls)


# --- how each old button calls its endpoint (the frontend is the truth) -------------------------------


def old_review(r: Rig, note="to jest LM2596, nie LM2576"):
    return r.c.post("/api/hub/parts/126/review", json={"note": note})


def old_rate(r: Rig):
    return r.c.post("/api/rating/requests", json={"scope": "ids", "part_ids": [126], "wake": True})


def old_datasheet(r: Rig):
    return r.c.post("/api/assistant/datasheets", json={"part_ids": [126]})


def old_pins(r: Rig):
    return r.c.post("/api/hub/parts/126/module-def/describe", json={})


def old_box(r: Rig, part: int = 127):
    return r.c.post(f"/api/hub/parts/{part}/suggest-box")


def scrub(value: Any) -> Any:
    """An API answer without clocks."""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items() if k not in ("created_at", "updated_at")}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    return value


# --- the old endpoints answer exactly what they always did ------------------------------------------------


async def test_old_endpoints_keep_their_answers(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch, kicad=True) as r:
        review = old_review(r)
        assert review.status_code == 200
        assert scrub(review.json()) == {
            "status": "no_bench", "pending": 1,
            "job": {"id": 1, "kind": "review", "payload": {"part_ids": [126], "note": "to jest LM2596, nie LM2576"},
                    "priority": 0, "state": "open", "taken_by": None, "result": "", "run_at": None},
            "part_id": 126,
            "jobs": [{"id": 1, "state": "open", "note": "to jest LM2596, nie LM2576", "answer": "",
                      "cancelled": False}],
        }
        assert old_review(r, "  ").json() == {"detail": "Napisz notatkę dla asystenta."}
        assert old_review(r, "x" * 2001).json() == {"detail": "Notatka dłuższa niż 2000 znaków."}
        assert r.c.post("/api/hub/parts/9999/review", json={"note": "x"}).json() == {"detail": "Nie ma części #9999"}
        assert scrub(r.c.delete("/api/hub/review-jobs/1").json()) == {
            "part_id": 126, "jobs": [{"id": 1, "state": "failed", "note": "to jest LM2596, nie LM2576",
                                      "answer": "", "cancelled": True}]}
        assert r.c.delete("/api/hub/review-jobs/1").status_code == 409
        assert r.c.delete("/api/hub/review-jobs/99").status_code == 404

        rate = old_rate(r)
        assert rate.json() == {"scope": "ids", "total": 1, "wake": {"status": "no_bench", "pending": 1}}
        assert r.c.post("/api/rating/requests", json={"scope": "ids", "part_ids": [127]}).json() == {
            "scope": "ids", "total": 1}
        assert r.c.post("/api/rating/requests", json={"scope": "ids", "part_ids": []}).status_code == 400

        first = old_datasheet(r)
        assert first.json() == {"created": 1, "already": 0, "status": "no_bench", "pending": 1}
        # P8.8: a second ask for the same part is refused with a sentence naming the open job.
        again = old_datasheet(r)
        assert again.status_code == 409
        assert again.json()["detail"].startswith("Asystent już ma to zlecenie: szukanie datasheetu (od ")

        pins = old_pins(r)
        assert scrub(pins.json()) == {"status": "no_bench", "pending": 1, "job": {
            "id": 3, "kind": "pinout", "payload": {"part_ids": [126]}, "priority": 0, "result": "",
            "run_at": None, "state": "open", "taken_by": None}}
        assert r.c.post("/api/hub/parts/126/module-def/describe", json={"at": "nonsense"}).status_code == 400
        planned = r.c.post("/api/hub/parts/127/module-def/describe", json={"at": "2030-01-01T10:00:00+00:00"}).json()
        assert planned["status"] == "planned" and planned["job"]["run_at"] == "2030-01-01T10:00:00+00:00"
        assert r.c.delete(f"/api/hub/module-def-jobs/{planned['job']['id']}").json()["state"] == "failed"
        assert r.c.delete("/api/hub/module-def-jobs/1").status_code == 400  # a review job, not a pinout

        box = old_box(r)
        assert box.json() == {**ANSWER, "saved": True, "box_id": 11, "in_box": False, "from": None, "same": False}


async def test_old_describe_takes_an_exact_kicad_symbol_without_a_job(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch, kicad=True) as r:
        await r.store.update_part(127, PartChanges(mpn="Arduino_Nano_v3.x"))
        out = r.c.post("/api/hub/parts/127/module-def/describe", json={}).json()
        assert out["status"] == "kicad" and out["module_def"]["kicad_symbol"] == "MCU_Module:Arduino_Nano_v3.x"
        assert r.board().recent(10) == [] and r.wakes == []


# --- each job: the card's "Zrób" queues exactly what the old button queued ------------------------------------


async def equivalent(tmp_path, monkeypatch, old, job: str, part_id: int = 126, **body: Any):
    """(snapshot after the old button, snapshot after the chip + "Zrób", the confirmed card)."""
    async with rig(tmp_path, monkeypatch, "old", kicad=True) as r:
        assert old(r).status_code == 200
        before = await r.snapshot()
    async with rig(tmp_path, monkeypatch, "new", kicad=True) as r:
        card = r.done(r.new(), job, part_id, **body)
        assert card["state"] == "done", card
        after = await r.snapshot()
    assert before == after
    return before, card


async def test_review_chip_queues_the_same_job_as_the_button(tmp_path, monkeypatch):
    note = "To jest LM2596, nie LM2576.\nDrugi wiersz z „cudzysłowem” i \"apostrofem\" — zostaje."
    snap, card = await equivalent(tmp_path, monkeypatch, lambda r: old_review(r, note), "review", note=note)
    assert snap["jobs"] == [{"kind": "review", "payload": {"part_ids": [126], "note": note}, "state": "open",
                             "run_at": None, "result": ""}]
    assert snap["wakes"] == ["review"]
    assert card["kind"] == "review_part"
    assert card["handle"] == {"job": 1, "wake": "no_bench"}
    assert card["result"]["text"] == "Nie wybrano komputera asystenta (Ustawienia → Asystent AI)."


async def test_review_chip_replaces_a_waiting_note_like_the_button(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch, "old") as r:
        old_review(r, "pierwsza")
        old_review(r, "druga")
        before = await r.snapshot()
    async with rig(tmp_path, monkeypatch, "new") as r:
        cid = r.new()
        r.done(cid, "review", note="pierwsza")
        r.done(cid, "review", note="druga")
        assert await r.snapshot() == before
    assert [j["state"] for j in before["jobs"]] == ["failed", "open"]


async def test_rate_chip_queues_the_same_request_as_the_button(tmp_path, monkeypatch):
    snap, card = await equivalent(tmp_path, monkeypatch, old_rate, "rate")
    assert snap["ratings"] == [{"scope": "ids", "total": 1, "left": 1, "part_ids": [126]}]
    assert snap["wakes"] == ["rate"] and snap["jobs"] == []
    assert card["kind"] == "rate_part" and card["handle"] == {"request": 1, "wake": "no_bench"}


async def test_datasheet_chip_queues_the_same_job_as_the_button(tmp_path, monkeypatch):
    snap, card = await equivalent(tmp_path, monkeypatch, old_datasheet, "datasheet")
    assert snap["jobs"] == [{"kind": "enrich", "payload": {"part_ids": [126], "why": "datasheet"},
                             "state": "open", "run_at": None, "result": ""}]
    assert snap["wakes"] == ["enrich"]
    assert card["kind"] == "find_datasheet" and card["handle"] == {"job": 1, "wake": "no_bench"}
    assert card["result"]["text"] == ("Zlecone dla 1 części. "
                                      "Nie wybrano komputera asystenta (Ustawienia → Asystent AI).")


async def test_pins_chip_queues_the_same_job_as_the_button(tmp_path, monkeypatch):
    snap, card = await equivalent(tmp_path, monkeypatch, old_pins, "pins")
    assert snap["jobs"] == [{"kind": "pinout", "payload": {"part_ids": [126]}, "state": "open",
                             "run_at": None, "result": ""}]
    assert snap["wakes"] == ["pinout"]
    assert card["kind"] == "describe_pins" and card["handle"] == {"how": "job", "job": 1, "wake": "no_bench"}


async def test_pins_chip_takes_an_exact_kicad_hit_like_the_button(tmp_path, monkeypatch):
    async def mpn(r):
        await r.store.update_part(127, PartChanges(mpn="Arduino_Nano_v3.x"))

    async with rig(tmp_path, monkeypatch, "old", kicad=True) as r:
        await mpn(r)
        assert r.c.post("/api/hub/parts/127/module-def/describe", json={}).json()["status"] == "kicad"
        old_def = await r.store.module_def_for_part(127)
        old_jobs = await r.snapshot()
    async with rig(tmp_path, monkeypatch, "new", kicad=True) as r:
        await mpn(r)
        cid = r.new()
        card = r.done(cid, "pins", 127)
        assert card["handle"]["how"] == "kicad" and card["handle"]["module_def"] == old_def["id"]
        assert "KiCadzie" in card["result"]["text"]
        new_def = await r.store.module_def_for_part(127)
        assert {k: new_def[k] for k in ("name", "pins", "status", "kicad_symbol")} == {
            k: old_def[k] for k in ("name", "pins", "status", "kicad_symbol")}
        assert await r.snapshot() == old_jobs  # no job, no wake
        # The link was written inside the card's History batch: one tap undoes it.
        assert card["can_undo"] is True
        undone = r.act(cid, card, "undo")["proposal"]
        assert undone["state"] == "undone"
        assert await r.store.module_def_for_part(127) is None


async def test_box_chip_asks_the_same_question_and_stores_the_same_plan(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch, "old") as r:
        answer = old_box(r).json()
        before = await r.snapshot()
    async with rig(tmp_path, monkeypatch, "new") as r:
        cid = r.new()
        card = r.done(cid, "box", 127)
        after = await r.snapshot()
    assert before == after and before["plan"], before
    assert card["kind"] == "suggest_box" and card["handle"] == {"suggestion": answer}
    assert card["result"]["text"] == "Asystent: A/A1 — małe tranzystory idą do A1"
    assert card["can_undo"] is False


# --- the endpoint and its card -----------------------------------------------------------------------------


async def test_job_endpoint_shape_and_cards_for_every_job(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        out = r.job(cid, "review", 126, note="to LM2596", context={"route": "#/part/126", "name": "part"})
        user, notice = out["messages"]
        assert list(out) == ["messages"]
        assert user["role"] == "user" and user["kind"] == "job" and user["text"] == "Przeanalizuj ponownie: to LM2596"
        assert user["chip"] == "część #126 · P412" and user["proposals"] == []
        assert notice["role"] == "assistant" and notice["kind"] == "notice" and notice["code"] == "job"
        (card,) = notice["proposals"]
        assert card["kind"] == "review_part" and card["state"] == "pending" and card["handle"] is None
        assert card["title"] == "Przeanalizować ponownie: HC-SR501 czujnik ruchu PIR (#126)?"
        assert card["lines"] == [
            "Twoja notatka: „to LM2596”",
            "Asystent obejrzy kartę i zdjęcia od nowa i poprawi to, co się nie zgadza. "
            "Każdą zmianę cofniesz w Historii.",
        ]
        assert r.board().recent(10) == []  # nothing queued before "Zrób"
        # The same two messages come back on reload, the card included.
        assert [m["id"] for m in r.messages(cid)] == [user["id"], notice["id"]]
        assert r.messages(cid)[1]["proposals"][0]["id"] == card["id"]

        titles = {}
        for job, part in (("rate", 126), ("datasheet", 126), ("pins", 126), ("box", 127)):
            c = r.card(cid, job, part)
            titles[job] = (c["kind"], c["title"], c["lines"])
        assert titles == {
            "rate": ("rate_part", "Ocenić przydatność: HC-SR501 czujnik ruchu PIR (#126)?",
                     ["Asystent oceni ją według profilu projektów."]),
            "datasheet": ("find_datasheet", "Poszukać datasheetu: HC-SR501 czujnik ruchu PIR (#126)?",
                          ["Numer katalogowy: brak.", "Asystent weźmie datasheet tylko przy zgodnym numerze."]),
            "pins": ("describe_pins", "Opisać piny: HC-SR501 czujnik ruchu PIR (#126)?",
                     ["Najpierw szukam w KiCadzie; gdy nie ma, asystent odczyta piny z karty katalogowej "
                      "na komputerze stanowiska."]),
            "box": ("suggest_box", "Zapytać asystenta o pudełko: Tranzystor BC547B NPN TO-92 (#127)?",
                    ["Teraz: bez pudełka.", "Jedno zapytanie przez API."]),
        }
        # 126 lies in A/A1: the box card says where it is now.
        assert r.card(cid, "box", 126)["lines"][0] == "Teraz: A/A1."


async def test_cards_in_english_and_with_a_rating_and_an_mpn(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        await r.store.update_part(126, PartChanges(mpn="HC-SR501"))
        await r.store.set_rating(126, {"stars": 2, "why": "przydatny"})
        cid = r.new()
        ctx = {"lang": "en"}
        rate = r.card(cid, "rate", context=ctx)
        assert rate["title"].startswith("Rate how useful: ") and rate["lines"][0].startswith("The assistant will rate")
        assert rate["lines"][1].startswith("Now: 2/3, 20")
        ds = r.card(cid, "datasheet", context=ctx)
        assert ds["lines"][0] == "Part number: HC-SR501."
        user = r.job(cid, "review", note="it is an LM2596", context=ctx)["messages"][0]
        assert user["text"] == "Re-analyse: it is an LM2596"
        pl = r.card(cid, "rate")
        assert pl["lines"][1].startswith("Teraz: 2/3, 20")


async def test_declined_card_queues_nothing(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        for job, note in (("review", "nota"), ("rate", None), ("datasheet", None), ("pins", None)):
            card = r.card(cid, job, **({"note": note} if note else {}))
            rejected = r.act(cid, card, "reject")["proposal"]
            assert rejected["state"] == "rejected" and rejected["can_undo"] is False
            r.act(cid, card, "confirm", expect=409)  # and it cannot be confirmed afterwards
        card = r.card(cid, "box", 127)
        assert r.act(cid, card, "reject")["proposal"]["state"] == "rejected"
        snap = await r.snapshot()
        assert snap == {"jobs": [], "ratings": [], "plan": [], "wakes": []}


async def test_confirming_twice_or_after_expiry_queues_once_or_never(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        card = r.card(cid, "datasheet")
        assert r.act(cid, card, "confirm")["proposal"]["state"] == "done"
        assert r.act(cid, card, "confirm", expect=409).get("detail") == "To już zostało zrobione."
        assert len(r.board().recent(10)) == 1 and r.wakes == ["enrich"]

        late = r.card(cid, "rate")
        with r.db() as conn:
            conn.execute("UPDATE chat_proposal SET expires_at = '2000-01-01T00:00:00Z' WHERE id = ?", (late["id"],))
        assert "wygasła" in r.act(cid, late, "confirm", expect=409)["detail"]
        assert await rt.RatingRequests(r.rating_db()).open() == []


async def test_review_note_is_required_bounded_and_kept_verbatim(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        for body in ({}, {"note": ""}, {"note": "  \n "}, {"note": None}):
            r.job(cid, "review", expect=400, **body)
        r.job(cid, "review", expect=400, note="x" * 2001)
        assert r.messages(cid) == []
        assert r.c.get(f"/api/chat/conversations/{cid}").json()["conversation"]["title"] == ""
        # exactly 2000 is accepted, and what the person wrote is what the job carries (trimmed at the ends only)
        note = "  " + "ą" * 1996 + "\n  x  "
        stripped = note.strip()
        assert len(stripped) == 2000
        r.job(cid, "review", expect=400, note="ą" * 2000 + " y")
        card = r.done(cid, "review", note=note)
        assert card["state"] == "done"
        assert r.board().recent(1)[0]["payload"]["note"] == stripped


async def test_bad_requests_leave_nothing_behind(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        r.job(cid, "nonsense", expect=400)
        r.job(cid, "rate", 9999, expect=400)
        for bad in (None, "126", 0, -3, True, 1.5):
            assert r.c.post(f"/api/chat/conversations/{cid}/job", json={"job": "rate", "part_id": bad}).status_code == 400
        assert r.c.post(f"/api/chat/conversations/{cid}/job", json={"part_id": 126}).status_code == 400
        assert r.c.post(f"/api/chat/conversations/{cid}/job",
                        json={"job": "rate", "part_id": 126, "context": "x"}).status_code == 400
        assert r.c.post("/api/chat/conversations/999/job", json={"job": "rate", "part_id": 126}).status_code == 404
        assert r.messages(cid) == []
        with r.db() as conn:
            assert conn.execute("SELECT COUNT(*) FROM chat_proposal").fetchone()[0] == 0
            assert conn.execute("SELECT title FROM chat_conversation WHERE id = ?", (cid,)).fetchone()[0] == ""


async def test_a_duplicate_datasheet_job_is_refused_with_nothing_stored(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        assert r.done(cid, "datasheet")["state"] == "done"
        count = len(r.messages(cid))
        out = r.job(cid, "datasheet", expect=409)
        assert out["detail"].startswith("Asystent już ma to zlecenie: szukanie datasheetu (od ")
        assert len(r.messages(cid)) == count
        english = r.job(cid, "datasheet", expect=409, context={"lang": "en"})
        assert english["detail"].startswith("The assistant already has this job: a datasheet search (since ")
        # The old endpoint refuses too (409): nothing new is created.
        assert old_datasheet(r).status_code == 409
        assert len(r.board().recent(10)) == 1


async def test_a_box_question_needs_the_api_key(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch, key=False) as r:
        cid = r.new()
        out = r.job(cid, "box", 127, expect=409)
        assert "klucz" in out["detail"] and r.messages(cid) == []
        assert old_box(r).status_code == 409


async def test_the_chip_needs_no_model_no_key_and_no_budget(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch, key=False) as r:
        assert r.c.put("/api/chat/settings", json={"enabled": False}).status_code == 200
        assert r.c.get("/api/chat/state").json()["ready"] is False
        cid = r.new()
        card = r.done(cid, "rate")
        assert card["state"] == "done"
        assert [m["kind"] for m in r.messages(cid)] == ["job", "notice"]


# --- undo ---------------------------------------------------------------------------------------------------


async def test_undo_calls_the_job_off_while_the_assistant_has_not_taken_it(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        review = r.done(cid, "review", note="nota")
        datasheet = r.done(cid, "datasheet")
        pins = r.done(cid, "pins")
        rating = r.done(cid, "rate")
        assert all(c["can_undo"] for c in (review, datasheet, pins, rating))
        for card in (review, datasheet, pins, rating):
            out = r.act(cid, card, "undo")["proposal"]
            assert out["state"] == "undone" and out["can_undo"] is False
        assert [(j["kind"], j["state"], j["result"]) for j in r.board().recent(10)] == [
            ("pinout", "failed", "odwołane"), ("enrich", "failed", "odwołane"), ("review", "failed", "odwołane")]
        assert await rt.RatingRequests(r.rating_db()).open() == []


async def test_undo_after_the_assistant_took_the_job_is_refused(tmp_path, monkeypatch):
    refusal = "Asystent już nad tym pracuje — tego nie da się odwołać."
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        review = r.done(cid, "review", note="nota")
        datasheet = r.done(cid, "datasheet")
        pins = r.done(cid, "pins")
        rating = r.done(cid, "rate")
        jobs = {j["kind"]: j["id"] for j in r.board().recent(10)}
        r.board().take(list(jobs.values()), "agent")
        await rt.RatingRequests(r.rating_db()).done([126])
        for card in (review, datasheet, pins, rating):
            assert r.act(cid, card, "undo", expect=409)["detail"] == refusal
        # The refusal changes nothing: the cards stay done, the jobs stay taken.
        assert all(r.messages(cid)[i]["proposals"][0]["state"] == "done" for i in (1, 3, 5, 7))
        assert {j["state"] for j in r.board().recent(10)} == {"taken"}


async def test_a_suggestion_cannot_be_undone(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        card = r.done(cid, "box", 127)
        assert card["can_undo"] is False
        r.act(cid, {"id": card["id"]}, "undo", expect=409)


# --- what the model later sees ----------------------------------------------------------------------------------


async def test_a_job_chip_replays_to_the_model_as_the_persons_own_words(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        engine = r.c.app.state.chat
        cid = r.new()
        r.card(cid, "review", note="to LM2596", context={"route": "#/part/126", "name": "part"})
        follow = engine.chat.add_message(cid, role="user", kind="text", text="a co z ceną?")
        history = engine.history(cid, follow)
        assert len(history) == 1 and history[0]["role"] == "user"  # the notice between is not replayed
        content = history[0]["content"]
        assert content.startswith("[screen: ") and "#126" in content
        assert "\nPrzeanalizuj ponownie: to LM2596\n" in content and content.endswith("a co z ceną?")
