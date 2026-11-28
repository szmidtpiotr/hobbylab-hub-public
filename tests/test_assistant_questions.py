"""P8.1 questions from the assistant (docs/pytania-asystenta-hub2.md), server side.

The MCP tool `ask_question` stores a question tied to things; hub2's endpoints list, answer,
dismiss and undo it. An answer is a History entry; without a change it goes back to the
assistant (queue note + recognition, order line note, a part's review job under the job lock),
with a whitelisted change a "Yes" applies it as one undoable batch. No model is called: the chat
part only builds the turn note."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from bom_agent import assistant_api, mcp_server, questions
from bom_agent.instructions import base_text, base_version
from bom_agent.store.sqlite import SqliteStore
from tests.test_chat_jobs import Rig, rig

Q1 = "Te paski to jedna taśma czy osobne części?"


@pytest.fixture(autouse=True)
def _fresh_sweep():
    questions._last_sweep.clear()
    yield
    questions._last_sweep.clear()


def wire(r: Rig, monkeypatch) -> None:
    """The MCP tools on the rig's files (the hub's web app and the MCP tools share them live)."""
    st = r.c.app.state
    monkeypatch.setattr(mcp_server, "get_settings",
                        lambda: SimpleNamespace(inventory_store="sqlite", hub_db_path=r.store.path))
    monkeypatch.setattr(mcp_server, "get_store", lambda: SqliteStore(r.store.path, actor="agent"))
    monkeypatch.setattr(mcp_server, "get_queue", lambda: st.queue)
    monkeypatch.setattr(mcp_server, "get_proposals", lambda: st.proposals)


def thing(r: Rig, label_no: int, text: str = "pasek rezystorów", *, requested: bool = True) -> int:
    made = r.c.post("/api/intake/voice", data={"text": text})
    assert made.status_code == 201, made.text
    item_id = made.json()["id"]
    with sqlite3.connect(r.tmp / "bom.db") as raw:
        raw.execute("UPDATE intake_item SET label_no = ?, recognize_requested_at = ? WHERE id = ?",
                    (label_no, "2026-11-27T10:00:00+00:00" if requested else None, item_id))
    return item_id


async def card(r: Rig, item_id: int, name: str = "Rezystor 10kΩ 1206") -> int:
    [p] = await r.c.app.state.proposals.create(item_id, [({"name": name, "amount": 5, "category": "Czujniki"},
                                                          {"action": "create"})])
    return p.id


async def ask(**kwargs) -> str:
    kwargs.setdefault("answers", ["Jedna taśma", "Osobne części"])
    return await mcp_server.ask_question(**{"question": Q1, **kwargs})


def listing(r: Rig, **params) -> dict:
    out = r.c.get("/api/hub/questions", params=params)
    assert out.status_code == 200, out.text
    return out.json()


def answer(r: Rig, qid: int, expect: int = 200, **body) -> dict:
    out = r.c.post(f"/api/hub/questions/{qid}/answer", json=body)
    assert out.status_code == expect, out.text
    return out.json()


def age(r: Rig, qid: int, days: int) -> None:
    then = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    with sqlite3.connect(r.store.path) as conn:
        conn.execute("UPDATE assistant_question SET created_at = ? WHERE id = ?", (then, qid))


# --- asking ----------------------------------------------------------------------------------


async def test_ask_stores_validates_and_refuses_a_repeat(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        thing(r, 1193)
        said = await ask(about=["P1193"], job_id=7)
        assert said.startswith("Pytanie #1 czeka na odpowiedź człowieka (P1193)")
        assert "notatki" in said and "Nie czekaj" in said
        assert r.c.get("/api/hub/questions/count").json() == {"open": 1}
        # the same words (case and punctuation aside) about the same thing: refused
        again = await mcp_server.ask_question(question=Q1.upper().rstrip("?"), answers=["a", "b"], about=["item P1193"])
        assert again.startswith("ERROR: Takie pytanie o te same rzeczy już czeka") and "(#1)" in again
        # plain refusals with a reason the model can act on
        assert "od 2 do 4" in await ask(about=["P1193"], answers=["tylko jedna"])
        assert "od 2 do 4" in await ask(about=["P1193"], answers=list("abcde"))
        assert "muszą się różnić" in await ask(about=["P1193"], answers=["Tak", "tak"])
        assert "Nie wiem, czego dotyczy" in await ask(about=["Q77"])
        assert "„about”" in await ask(about=[])
        assert "nie może być w pytaniu" in await ask(about=["#126"], answers=[], action={"kind": "take", "part": "#126"})
        assert "„confirms”" in await ask(about=["P1193"], confirms=5)
        q = listing(r)["questions"][0]
        assert q["source"] == "mcp" and q["job_id"] == 7 and q["status"] == "open"
        assert q["things"] == [{"kind": "item", "id": 1, "code": "P1193", "label": "P1193 · pasek rezystorów",
                                "href": "#/add/item/1", "gone": False}]
        assert q["collective"] is False and q["action"] is None and q["can_undo"] is False


async def test_a_thing_that_no_longer_waits_is_not_asked_about(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        item = thing(r, 1193)
        await r.c.app.state.queue.reject(item, "duplikat")
        out = await ask(about=["item 1"])
        assert out.startswith("ERROR: P1193 już nie czeka")
        # a bare P number of a thing that no longer waits is the part's bag: P412 is part #126's bag
        assert (await ask(about=["P412"])).startswith("Pytanie #1")
        assert listing(r)["questions"][0]["things"][0]["kind"] == "part"


# --- answers that go back to the assistant ----------------------------------------------------


async def test_a_collective_answer_reaches_every_thing_under_the_job_lock(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        st = r.c.app.state
        a, b, c = thing(r, 1201), thing(r, 1202, requested=False), thing(r, 1203)
        waiting = await card(r, a)  # A: the assistant already proposed; C: recognition asked, nothing yet
        said = await ask(about=["P1201", "P1202", "P1203"], allow_other=True)
        assert "P1201, P1202, P1203" in said
        [q] = listing(r)["questions"]
        assert q["collective"] is True and [t["code"] for t in q["things"]] == ["P1201", "P1202", "P1203"]
        assert q["things"][0]["label"] == "P1201 · Rezystor 10kΩ 1206"  # the waiting proposal's name

        done = answer(r, q["id"], choice=0)
        assert done["open"] == 0
        got = done["question"]
        assert got["status"] == "answered" and got["answer"] == "Jedna taśma" and got["answer_index"] == 0
        assert got["effect"] == {"state": "done",
                                 "text": "Zapisane. Rzecz wróciła do rozpoznania z Twoją odpowiedzią."}
        note = f"Odpowiedź człowieka na pytanie asystenta: „{Q1}” → „Jedna taśma”"
        # A: "analyse again" — the waiting proposal stepped aside, recognition asked again
        item_a = await st.queue.get(a)
        assert note in item_a.payload_text and "pytanie dotyczyło razem: P1202, P1203" in item_a.payload_text
        assert (await st.proposals.get(waiting)).status == "rejected" and item_a.recognize_requested_at
        # B: note and a new recognition request
        item_b = await st.queue.get(b)
        assert note in item_b.payload_text and item_b.recognize_requested_at
        # C: recognition already asked (an open job): only the note, the request is not touched
        item_c = await st.queue.get(c)
        assert note in item_c.payload_text and item_c.recognize_requested_at == "2026-11-27T10:00:00+00:00"
        assert "recognize" in r.wakes

        # History: the person's act, one entry
        [entry] = [e for e in r.c.get("/api/history", params={"actor": "person"}).json()["entries"]
                   if e["changes"][0]["entity"] == "assistant_question"]
        assert entry["reason"] == "odpowiedź na pytanie asystenta #1"
        change = entry["changes"][0]
        assert change["fields"]["status"] == ["open", "answered"] and change["after"]["answer"] == "Jedna taśma"

        # asking the same again gives the answer back instead
        again = await ask(about=["P1203", "P1201", "P1202"])
        assert again.startswith("ERROR: Na to pytanie już odpowiedziano (#1") and "„Jedna taśma”" in again
        assert answer(r, q["id"], expect=409, choice=1)["detail"] == "Na to pytanie już odpowiedziano."
        assert listing(r, status="answered")["questions"][0]["id"] == q["id"]


async def test_the_confirming_answer_only_records(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        a = thing(r, 1201)
        waiting = await card(r, a)
        await ask(about=["P1201"], confirms=1)
        got = answer(r, 1, choice=1)["question"]
        assert got["effect"]["state"] == "recorded" and "zostaje do zatwierdzenia" in got["effect"]["text"]
        assert (await r.c.app.state.proposals.get(waiting)).status == "pending"
        assert "Odpowiedź człowieka" not in (await r.c.app.state.queue.get(a)).payload_text


async def test_other_text_and_bad_answers(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        thing(r, 1201)
        thing(r, 1202)
        await ask(about=["P1201"])
        await ask(about=["P1202"], allow_other=True)
        assert "tylko gotowe" in answer(r, 1, expect=400, other="coś")["detail"]
        assert "„choice”" in answer(r, 1, expect=400, choice=7)["detail"]
        assert "„choice”" in answer(r, 1, expect=400, choice=True)["detail"]
        assert "nie oba" in answer(r, 2, expect=400, choice=0, other="x")["detail"]
        assert "Pusta" in answer(r, 2, expect=400, other="   ")["detail"]
        got = answer(r, 2, other="dwie taśmy po 6")["question"]
        assert got["answer"] == "dwie taśmy po 6" and got["answer_index"] is None
        assert r.c.post("/api/hub/questions/99/answer", json={"choice": 0}).status_code == 404


async def test_a_part_answer_becomes_a_review_job_and_waits_for_a_taken_one(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        board = r.board()
        await mcp_server.ask_question(question="To ten sam czujnik co na zdjęciu?", answers=["Tak", "Nie"],
                                      about=["#126"])
        answer(r, 1, choice=1)
        [job] = board.open("review")
        assert job["payload"]["part_ids"] == [126]
        assert job["payload"]["note"].endswith("„To ten sam czujnik co na zdjęciu?” → „Nie”")
        assert "review" in r.wakes
        details = await mcp_server.part_details("#126")
        assert "Odpowiedzi człowieka na Twoje pytania" in details and "→ „Nie”" in details

        # the person's waiting note on #126 is kept when a second answer joins it
        board.cancel(job["id"])
        r.c.post("/api/hub/parts/126/review", json={"note": "to jest HC-SR505"})
        await mcp_server.ask_question(question="Czy ma potencjometr czułości?", answers=["Tak", "Nie"], about=["#126"])
        answer(r, 2, choice=0)
        [job] = board.open("review")
        assert job["payload"]["note"].startswith("to jest HC-SR505\n\n") and "→ „Tak”" in job["payload"]["note"]

        # the assistant holds a review of #127 now: the answer waits, then goes as a job
        held = board.create("review", {"part_ids": [127], "note": "sprawdź"})
        board.take([held["id"]], "agent")
        await mcp_server.ask_question(question="Te tranzystory to BC547B?", answers=["Tak", "Nie"], about=["#127"])
        got = answer(r, 3, choice=0)["question"]
        assert got["effect"]["state"] == "waiting" and "pracuje nad tą częścią" in got["effect"]["text"]
        assert len([j for j in board.open("review") if j["payload"]["part_ids"] == [127]]) == 0
        board.finish(held["id"])
        r.c.get("/api/hub/questions")  # the next look at the questions retries it
        [new] = [j for j in board.open("review") if j["payload"]["part_ids"] == [127]]
        assert "→ „Tak”" in new["payload"]["note"]
        assert listing(r, status="answered")["questions"][0]["effect"]["state"] == "done"


async def test_an_order_line_answer_goes_into_the_line_note(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        st = r.c.app.state
        made = r.c.post("/api/intake/order", files={"document": ("WM1.pdf", b"%PDF-1.4 WM1", "application/pdf")})
        order = made.json()["id"]
        [line] = await st.proposals.create(order, [({"name": "C2040 RP2040", "amount": 2}, {})])
        said = await mcp_server.ask_question(question="Ilość 2 to sztuki czy taśmy?", answers=["Sztuki", "Taśmy"],
                                             about=[f"line {line.id}"])
        assert "notatki linii" in said
        view = listing(r)["questions"][0]["things"][0]
        assert view["href"] == f"#/add/orders/{order}" and view["label"].startswith(f"linia {line.id} · C2040")
        answer(r, 1, choice=0)
        assert "→ „Sztuki”" in (await st.proposals.get(line.id)).payload["note"]


# --- (b): a yes/no that carries a change -------------------------------------------------------


async def test_yes_applies_a_place_in_one_batch_and_undo_reopens(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        said = await mcp_server.ask_question(question="#127 leży luzem. Włożyć go do A/A1?", answers=[],
                                             about=[], action={"kind": "place", "part": "#127", "box": "A/A1"})
        assert "hub sam wykona zmianę „Włożyć do A/A1”" in said
        [q] = listing(r)["questions"]
        assert q["answers"] == ["Tak", "Nie"] and q["things"][0]["code"] == "#127"
        assert q["action"]["kind"] == "place" and q["action"]["title"] == "Włożyć do A/A1"
        assert any("Do: " in line for line in q["action"]["lines"])
        assert listing(r, lang="en")["questions"][0]["action"]["title"] == "Put into A/A1"
        # a refusal of the change itself at ask time
        refused = await mcp_server.ask_question(question="Włożyć #126 do A/A1?", answers=[], about=[],
                                                action={"kind": "place", "part": "#126", "box": "A/A1"})
        assert refused.startswith("ERROR: Tej zmiany nie da się teraz zaproponować") and "już jest w A/A1" in refused

        got = answer(r, q["id"], choice=0)["question"]
        assert got["status"] == "answered" and got["effect"]["state"] == "done" and got["can_undo"] is True
        part = await r.store.get_part(127, full=False)
        assert [e.location.code for e in part.stock if e.location] == ["A/A1"]
        # one History entry by the person: the stock move and the answer together
        entry = r.c.get("/api/history", params={"actor": "person", "limit": 1}).json()["entries"][0]
        assert {c["entity"] for c in entry["changes"]} >= {"stock", "assistant_question"}
        assert r.c.get("/api/history", params={"part": 127, "limit": 1}).json()["entries"][0]["batch"] == entry["batch"]

        back = r.c.post(f"/api/hub/questions/{q['id']}/undo", json={})
        assert back.status_code == 200, back.text
        assert back.json()["question"]["status"] == "open" and back.json()["open"] == 1
        part = await r.store.get_part(127, full=False)
        assert not [e for e in part.stock if e.location]
        # "Nie" records and changes nothing
        got = answer(r, q["id"], choice=1)["question"]
        assert got["effect"]["text"] == "Zapisane — nic nie zmieniam." and got["can_undo"] is False
        assert r.c.post(f"/api/hub/questions/{q['id']}/undo").status_code == 409


async def test_yes_on_a_queue_card_change_and_its_undo(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        st = r.c.app.state
        item = thing(r, 1201)
        pid = await card(r, item)
        await mcp_server.ask_question(question="Nazwać to „Rezystor 10kΩ 1206 1% SMD”?", answers=["Tak", "Nie"],
                                      about=[], action={"kind": "fix_queue_card", "line": pid,
                                                        "name": "Rezystor 10kΩ 1206 1% SMD"})
        [q] = listing(r)["questions"]
        assert {t["code"] for t in q["things"]} == {f"line {pid}"}
        got = answer(r, q["id"], choice=0)["question"]
        assert got["can_undo"] and (await st.proposals.get(pid)).payload["name"] == "Rezystor 10kΩ 1206 1% SMD"
        back = r.c.post(f"/api/hub/questions/{q['id']}/undo").json()["question"]
        assert back["status"] == "open" and (await st.proposals.get(pid)).payload["name"] == "Rezystor 10kΩ 1206"


async def test_a_change_that_became_impossible_withdraws_the_question(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        await mcp_server.ask_question(question="Oznaczyć #127 jako sprawdzoną?", answers=["Tak", "Nie"], about=[],
                                      action={"kind": "mark_checked", "part": "#127"})
        await mcp_server.ask_question(question="Oznaczyć #127 jako sprawdzoną teraz?", answers=["Tak", "Nie"],
                                      about=[], action={"kind": "mark_checked", "part": "#127"})
        from bom_agent.warsztat_edit import update_fields

        await update_fields(r.store, 127, {"checked": True})  # checked by hand meanwhile
        got = answer(r, 1, choice=0)["question"]
        assert got["status"] == "withdrawn" and got["withdrawn_reason"] == "stale"
        assert got["effect"]["state"] == "failed" and "już sprawdzona" in got["effect"]["text"]
        assert listing(r)["questions"] == []  # the second one is withdrawn by the look itself
        assert questions.QuestionBook(r.store.path).get(2)["withdrawn_reason"] == "stale"


# --- withdrawal, expiry, dismissal -------------------------------------------------------------


async def test_withdrawal_expiry_and_dismissal(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        a, _b = thing(r, 1201), thing(r, 1202)
        await ask(about=["P1201"])
        await ask(about=["P1202"])
        await mcp_server.ask_question(question="Czy to pudełko na czujniki?", answers=["Tak", "Nie"],
                                      about=["box A/A1", "P1201"])
        assert r.c.get("/api/hub/questions/count").json()["open"] == 3
        await r.c.app.state.queue.reject(a, "duplikat")
        rows = listing(r)["questions"]
        assert [q["id"] for q in rows] == [2, 3]  # #3 still has the box
        assert [t["gone"] for t in rows[1]["things"]] == [False, True]
        book = questions.QuestionBook(r.store.path)
        assert book.get(1)["status"] == "withdrawn" and book.get(1)["withdrawn_reason"] == "done"
        age(r, 2, days=questions.EXPIRE_DAYS + 1)
        assert [q["id"] for q in listing(r)["questions"]] == [3]
        assert book.get(2)["status"] == "expired"

        out = r.c.post("/api/hub/questions/3/dismiss")
        assert out.status_code == 200 and out.json()["question"]["withdrawn_reason"] == "person"
        assert r.c.post("/api/hub/questions/3/dismiss").status_code == 409
        again = await mcp_server.ask_question(question="Czy to pudełko na czujniki?", answers=["Tak", "Nie"],
                                              about=["box A/A1", "P1201"])
        assert "ERROR" in again  # P1201 no longer waits
        again = await mcp_server.ask_question(question="Czy to pudełko na czujniki?", answers=["Tak", "Nie"],
                                              about=["box A/A1"])
        assert again.startswith("Pytanie #4")  # other things = another question
        r.c.post("/api/hub/questions/4/dismiss")
        assert "pominął" in await mcp_server.ask_question(question="Czy to pudełko na czujniki?",
                                                          answers=["Tak", "Nie"], about=["box A/A1"])
        assert r.c.get("/api/hub/questions/count").json()["open"] == 0
        # no history for dismissals, expiry or withdrawal
        assert not [e for e in r.c.get("/api/history").json()["entries"]
                    if e["changes"][0]["entity"] == "assistant_question"]


# --- the chat and the engines -------------------------------------------------------------------


async def test_the_chat_turn_note_names_the_open_questions(tmp_path, monkeypatch):
    from bom_agent import chat

    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        engine = r.c.app.state.chat
        assert engine.questions_note() == ""
        thing(r, 1201)
        thing(r, 1202)
        await ask(about=["P1201", "P1202"])
        note = engine.questions_note()
        assert note == f'open assistant questions: 1 — #1 "{Q1}" (P1201 +1)'
        cid = r.new()
        prepared = await engine.prepare(cid, {"text": "jakie masz pytania?"})
        assert "open assistant questions: 1" in prepared.user["note"]
        prompt = chat.system_text()
        assert "Questions from the assistant" in prompt and "Never answer one for the person" in prompt
        assert "P1201" not in prompt


async def test_both_engines_get_the_tool_and_the_source_is_kept(tmp_path, monkeypatch):
    for kind in assistant_api.KINDS:
        defs, funcs = assistant_api.tools(kind)
        assert "ask_question" in funcs
        schema = next(d for d in defs if d["name"] == "ask_question")["input_schema"]
        assert schema["properties"]["answers"] == {"type": "array", "items": {"type": "string"}}
        assert schema["required"] == ["question", "answers", "about"]
    assert "ask_question" in mcp_server.mcp._tool_manager._tools  # the MCP server (computer, sessions)
    assert "`ask_question`" in assistant_api.PROMPT and "nobody will answer" not in assistant_api.PROMPT
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        thing(r, 1201)

        async def fake_run(api_key, kind, limit, model):
            return {"ok": True, "summary": await ask(about=["P1201"]), "log": "", "usage": {}}

        monkeypatch.setattr(assistant_api, "_run", fake_run)
        out = await assistant_api.run("sk-ant-fake", "recognize", 1)
        assert out["summary"].startswith("Pytanie #1")
        assert questions.SOURCE.get() == "mcp"  # reset after the run
        assert listing(r)["questions"][0]["source"] == "api"


def test_base_instructions_tell_when_to_ask():
    assert base_version() == "2026-11-27.3"
    text = base_text()
    assert "### Questions to the person (`ask_question`)" in text
    for needle in ("merge", "ONE collective question", "heights, piece counts", "`confirms`",
                   "it wins over the image", "Never wait for an answer"):
        assert needle in text, needle
    assert "Do not ask questions — nobody will" not in text


async def test_the_frozen_hub_history_shows_a_readable_answer(tmp_path, monkeypatch):
    """/hub/ prints `after.name` next to `hist.entity.<entity>`: the answer carries a description
    (old rows too, it is computed on read) and the frozen dictionaries get the entity label."""
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        thing(r, 1201)
        await ask(about=["P1201"], answers=["Jedna taśma", "Osobne części"])
        answer(r, listing(r)["questions"][0]["id"], choice=0)
        [entry] = [e for e in r.c.get("/api/history").json()["entries"]
                   if e["changes"][0]["entity"] == "assistant_question"]
        change = entry["changes"][0]
        assert change["after"]["name"] == f"„{Q1}” → „Jedna taśma”"
        assert change["before"]["name"] == change["after"]["name"]
        assert change["after"]["text"] == Q1 and change["fields"]["status"] == ["open", "answered"]
        assert "name" not in change["fields"]
        # the stored row is untouched, so undo still compares equal rows
        with sqlite3.connect(r.store.path) as conn:
            stored = conn.execute("SELECT after_json FROM history WHERE entity = 'assistant_question'").fetchone()[0]
        assert '"name"' not in stored
        for code, label in (("pl", "Odpowiedź na pytanie asystenta"), ("en", "Answer to the assistant's question")):
            got = r.c.get(f"/hub/i18n/{code}.json")
            assert got.json()["hist.entity.assistant_question"] == label and got.json()["hist.entity.part"]
            assert r.c.get(f"/hub/i18n/{code}.json", headers={"If-None-Match": got.headers["etag"]}).status_code == 304
