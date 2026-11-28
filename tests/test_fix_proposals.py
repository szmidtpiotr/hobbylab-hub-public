"""P9.5 server side: external agents' card fixes read as "was -> will be" rows, per part and as a
whole, without touching the shape of `/api/hub/questions` that the old UI reads."""

from __future__ import annotations

import pytest

from bom_agent import questions
from tests.test_agent_mcp import FIX, SRC, _fresh_limits, call, make_key, no_download, questions_of  # noqa: F401
from tests.test_assistant_questions import wire
from tests.test_chat_jobs import rig

LONG = SRC + "/" + "x" * 140 + "?utm=1"


async def propose(r, secret, part, changes, source=SRC):
    out = call(r, secret, "propose_part_fix", {"part": part, "changes": changes, "source_url": source})
    assert out.startswith("Propozycja #"), out
    return int(out.split("#")[1].split()[0])


async def test_part_endpoint_gives_was_will_be_rows_source_and_agent(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        key, secret = make_key(r, "Perplexity")
        part = await r.store.get_part(126)
        qid = await propose(r, secret, 126, {**FIX, "name": "HC-SR501 PIR sensor"}, LONG)
        out = r.c.get("/api/hub/parts/126/fix-proposals").json()
        assert out["part"] == 126 and len(out["proposals"]) == 1
        p = out["proposals"][0]
        assert p["id"] == qid and p["answers"] == ["Zrób", "Nie"]
        assert p["agent"] == {"key": key["id"], "name": "Perplexity", "prefix": key["prefix"]}
        assert p["part"]["id"] == 126 and p["part"]["code"] == "#126" and p["part"]["href"] == "#/part/126"
        assert p["part"]["name"] == part.name and p["part"]["gone"] is False
        # the full address (not the cut line) and its domain
        assert p["source"] == {"url": LONG, "domain": "example.com"}
        rows = {(x["field"], x["kind"]): x for x in p["rows"]}
        assert rows[("name", "change")]["before"] == part.name and rows[("name", "change")]["after"] == "HC-SR501 PIR sensor"
        assert rows[("name", "change")]["label"] == "Nazwa"
        assert rows[("package", "change")]["before"] == "" and rows[("package", "change")]["after"] == "SOT-23"
        assert rows[("datasheet_url", "add")]["url"] == FIX["datasheet_url"] and rows[("datasheet_url", "add")]["before"] == ""
        assert rows[("shops", "add")]["after"] == "TME (HC-SR501)" and rows[("shops", "add")]["url"] == FIX["shops"][0]["url"]
        assert rows[("substitutes", "add")]["after"] == "AM312; RCWL-0516"
        # English labels on request
        en = r.c.get("/api/hub/parts/126/fix-proposals", params={"lang": "en"}).json()["proposals"][0]["rows"]
        assert {x["label"] for x in en} >= {"Name", "Package", "Datasheet", "Shop", "Substitutes"}
        # another part has none
        assert r.c.get("/api/hub/parts/127/fix-proposals").json() == {"part": 127, "proposals": []}


async def test_before_is_the_current_card_value(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)
        await propose(r, secret, 126, {"manufacturer": "Onsemi"})
        before = r.c.get("/api/hub/parts/126/fix-proposals").json()["proposals"][0]["rows"][0]
        assert before["before"] == (await r.store.get_part(126)).manufacturer
        # the person edits the card by hand meanwhile: the "was" follows
        r.c.post("/api/warsztat/parts/126", json={"manufacturer": "Handmade"})
        now = r.c.get("/api/hub/parts/126/fix-proposals").json()["proposals"][0]["rows"][0]
        assert now["before"] == "Handmade" and now["after"] == "Onsemi"


async def test_overview_counts_per_agent_part_ids_and_stable_order(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        k1, s1 = make_key(r, "Perplexity")
        k2, s2 = make_key(r, "Gemini")
        a = await propose(r, s1, 126, {"package": "SOT-23"})
        b = await propose(r, s2, 127, {"manufacturer": "Onsemi"})
        c = await propose(r, s1, 126, {"mpn": "HC-SR501B"})
        out = r.c.get("/api/hub/fix-proposals").json()
        assert out["total"] == 3 and out["ids"] == [a, b, c] == [p["id"] for p in out["proposals"]]
        assert out["part_ids"] == [126, 127]
        assert {(x["name"], x["count"]) for x in out["agents"]} == {("Perplexity", 2), ("Gemini", 1)}
        # without detail: counts only
        light = r.c.get("/api/hub/fix-proposals", params={"detail": 0}).json()
        assert "proposals" not in light and light["total"] == 3 and light["part_ids"] == [126, 127]
        assert len(r.c.get("/api/hub/fix-proposals", params={"limit": 2}).json()["proposals"]) == 2


async def test_answer_through_the_existing_endpoint_applies_and_undoes_and_resolved_disappear(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)
        qid = await propose(r, secret, 126, FIX)
        keep = await propose(r, secret, 127, {"manufacturer": "Onsemi"})
        done = r.c.post(f"/api/hub/questions/{qid}/answer", json={"choice": 0}).json()["question"]
        assert done["status"] == "answered" and done["can_undo"] is True
        assert (await r.store.get_part(126)).package == "SOT-23"
        # resolved: gone from the card and from the totals; the other one stays
        assert r.c.get("/api/hub/parts/126/fix-proposals").json()["proposals"] == []
        whole = r.c.get("/api/hub/fix-proposals").json()
        assert whole["ids"] == [keep] and whole["part_ids"] == [127]
        # "Cofnij" is the question's own undo: the proposal is open again, the card as before
        assert r.c.post(f"/api/hub/questions/{qid}/undo", json={}).json()["question"]["status"] == "open"
        assert (await r.store.get_part(126)).package == ""
        assert [p["id"] for p in r.c.get("/api/hub/parts/126/fix-proposals").json()["proposals"]] == [qid]
        # "Nie" resolves too, and changes nothing
        r.c.post(f"/api/hub/questions/{qid}/answer", json={"choice": 1})
        assert r.c.get("/api/hub/parts/126/fix-proposals").json()["proposals"] == []
        assert (await r.store.get_part(126)).package == ""


async def test_the_old_questions_response_keeps_its_shape(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)
        qid = await propose(r, secret, 126, FIX)
        body = r.c.get("/api/hub/questions").json()
        assert set(body) == {"open", "questions"} and body["open"] == 1
        [q] = body["questions"]
        assert q["id"] == qid and q["origin"]["kind"] == "external" and q["action"]["kind"] == "card_fix"
        assert set(q) >= {"id", "created_at", "source", "text", "answers", "status", "things", "action", "effect", "can_undo"}
        assert r.c.get("/api/hub/questions/count").json() == {"open": 1}
        # the new switch is additive: the chat leaves the proposals out and learns their number
        new = r.c.get("/api/hub/questions", params={"exclude": "fix_proposals"}).json()
        assert new["questions"] == [] and new["fixes"] == 1 and new["open"] == 1
        assert r.c.get("/api/hub/questions", params={"exclude": "zzz"}).status_code == 400


async def test_exclude_keeps_the_assistants_own_questions(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)
        for i in range(3):
            await propose(r, secret, 126, {"mpn": f"M{i}"})
        book = questions.QuestionBook(r.store.path)
        own = book.add(text="Czy to ta sama część co #126?", answers=["Tak", "Nie"], allow_other=False, confirms=None,
                       action=None, things=[{"kind": "part", "ref": 126, "code": "#126"}], source="mcp", job_id=None)
        out = r.c.get("/api/hub/questions", params={"exclude": "fix_proposals", "limit": 1}).json()
        assert [q["id"] for q in out["questions"]] == [own["id"]] and out["fixes"] == 3
        assert r.c.get("/api/hub/fix-proposals").json()["total"] == 3
