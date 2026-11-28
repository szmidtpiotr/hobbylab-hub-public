"""P8.8 "simple lock and stamp": one open assistant job per kind and part.

Server side only: the endpoints and the chat cards refuse a duplicate with a readable 409,
the lock frees itself (finished / failed / stale), and `GET .../assistant-state` tells the card
what is locked and when the assistant last changed the part. No model is called."""

from __future__ import annotations

import asyncio
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from bom_agent import assistant_jobs as aj
from bom_agent.store import PartChanges
from tests.test_chat_jobs import Rig, rig


def ask_review(r: Rig, part: int = 126):
    return r.c.post(f"/api/hub/parts/{part}/review", json={"note": "to jest LM2596"})


def ask_rate(r: Rig, part: int = 126):
    return r.c.post("/api/rating/requests", json={"scope": "ids", "part_ids": [part]})


def ask_sheet(r: Rig, part: int = 126):
    return r.c.post("/api/assistant/datasheets", json={"part_ids": [part]})


def ask_pins(r: Rig, part: int = 126):
    return r.c.post(f"/api/hub/parts/{part}/module-def/describe", json={})


def age(r: Rig, job_id: int, *, minutes: int = 0, hours: int = 0) -> None:
    """Make a job look old: both clocks moved back."""
    then = (datetime.now(UTC) - timedelta(minutes=minutes, hours=hours)).isoformat(timespec="seconds")
    with sqlite3.connect(r.store.path) as conn:
        conn.execute("UPDATE job SET created_at = ?, updated_at = ? WHERE id = ?", (then, then, job_id))


def state(r: Rig, part: int = 126) -> dict:
    return r.c.get(f"/api/hub/parts/{part}/assistant-state").json()


async def test_a_duplicate_is_refused_with_a_readable_sentence(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        assert ask_sheet(r).status_code == 200
        out = ask_sheet(r)
        assert out.status_code == 409
        # `detail` stays a plain string: the frozen old frontend toasts it as it is.
        assert isinstance(out.json()["detail"], str)
        assert out.json()["detail"].startswith("Asystent już ma to zlecenie: szukanie datasheetu (od ")
        assert "zlecenie #1)" in out.json()["detail"]
        assert len(r.board().recent(10)) == 1

        assert ask_pins(r).status_code == 200
        assert "opis pinów" in ask_pins(r).json()["detail"]
        assert ask_rate(r).status_code == 200
        again = ask_rate(r)
        assert again.status_code == 409 and "ocenę" in again.json()["detail"]
        # Two parts asked together: the one that is free still goes through.
        both = r.c.post("/api/rating/requests", json={"scope": "ids", "part_ids": [126, 127]})
        assert both.status_code == 200 and both.json()["total"] == 1


async def test_a_waiting_review_is_replaced_but_a_taken_one_locks(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        assert ask_review(r).status_code == 200
        assert ask_review(r).status_code == 200  # the waiting note is replaced, as always
        job = r.board().open("review")[0]
        r.board().take([job["id"]], "agent")
        out = ask_review(r)
        assert out.status_code == 409 and "analizę z notatką" in out.json()["detail"]
        assert ask_review(r, 127).status_code == 200  # another part is free


async def test_another_part_and_another_kind_are_not_blocked(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        assert ask_sheet(r).status_code == 200
        assert ask_sheet(r, 127).status_code == 200
        assert ask_pins(r).status_code == 200  # same part, other kind
        assert ask_rate(r).status_code == 200


async def test_the_lock_clears_after_finish_failure_cancel_and_timeout(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        board = r.board()
        for n, ending in enumerate(("done", "failed", "cancel"), start=1):
            assert ask_sheet(r).status_code == 200
            if ending == "cancel":
                board.cancel(n)
            else:
                board.take([n], "agent")
                board.finish(n, ok=ending == "done")
        assert ask_sheet(r).status_code == 200  # job 4 is open now
        assert ask_sheet(r).status_code == 409

        # Taken and never finished: free after the recovery timeout, not before.
        board.take([4], "agent")
        age(r, 4, minutes=aj.RECOVERY_STALE_MIN - 5)
        assert ask_sheet(r).status_code == 409
        age(r, 4, minutes=aj.RECOVERY_STALE_MIN + 5)
        assert ask_sheet(r).status_code == 200  # job 5

        # Open and never taken (assistant off): free after OPEN_STALE_H hours.
        age(r, 5, hours=aj.OPEN_STALE_H - 1)
        assert ask_sheet(r).status_code == 409
        age(r, 5, hours=aj.OPEN_STALE_H + 1)
        assert ask_sheet(r).status_code == 200


async def test_a_rating_request_locks_until_done_or_stale(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        assert ask_rate(r).status_code == 200
        assert ask_rate(r).status_code == 409
        assert (await aj.rating_lock(r.rating_db(), 126))["kind"] == "rate"
        r.rating_db().execute(
            "UPDATE rating_request SET created_at = ?",
            ((datetime.now(UTC) - timedelta(hours=aj.OPEN_STALE_H + 1)).isoformat(timespec="seconds"),))
        assert ask_rate(r).status_code == 200


async def test_the_chat_proposes_no_card_while_a_job_is_open(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        cid = r.new()
        assert r.done(cid, "datasheet")["state"] == "done"
        out = r.job(cid, "datasheet", expect=409)
        assert out["detail"].startswith("Asystent już ma to zlecenie: szukanie datasheetu")
        english = r.job(cid, "datasheet", expect=409, context={"lang": "en"})
        assert english["detail"].startswith("The assistant already has this job: a datasheet search (since ")
        assert r.done(cid, "rate")["state"] == "done"
        assert "ocenę" in r.job(cid, "rate", expect=409)["detail"]
        assert r.done(cid, "pins")["state"] == "done"
        assert "opis pinów" in r.job(cid, "pins", expect=409)["detail"]
        assert len(r.board().recent(10)) == 2  # the datasheet and the pins job, nothing more


async def test_assistant_state_lists_locks_and_the_stamp(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        assert state(r) == {"part_id": 126, "locks": {}, "stamp": None}
        ask_sheet(r)
        ask_rate(r)
        out = state(r)
        assert set(out["locks"]) == {"datasheet", "rate"}
        assert out["locks"]["datasheet"]["state"] == "open"
        assert len(out["locks"]["datasheet"]["hhmm"]) == 5
        assert state(r, 127)["locks"] == {}

        # The stamp: the newest History batch whose actor is the assistant, for this part only.
        await r.store.update_part(126, PartChanges(mpn="LM2596-person"))
        assert state(r)["stamp"] is None
        agent = r.c.app.state.store.__class__(r.store.path, actor="agent")
        await agent.update_part(126, PartChanges(mpn="LM2596S"))
        stamp = state(r)["stamp"]
        assert stamp and stamp.endswith("Z") and stamp[:4] == str(datetime.now(UTC).year)
        assert state(r, 127)["stamp"] is None


async def test_the_queue_payload_carries_when_the_assistant_last_wrote(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        queue, proposals = r.c.app.state.queue, r.c.app.state.proposals
        quiet = await queue.add_text("bez propozycji")
        wrote = await queue.add_text("z propozycjami")
        entry = ({"name": "LM2596"}, {})
        await proposals.create(wrote.id, [entry])
        await proposals.create(wrote.id, [entry])
        with sqlite3.connect(queue.db.path) as conn:  # the older proposal gets an older time
            conn.execute("UPDATE intake_proposal SET created_at = '2026-11-26T20:43:00+00:00' WHERE id = 1")
        items = {i["id"]: i for i in r.c.get("/api/intake").json()["items"]}
        assert items[quiet.id]["assistant_at"] is None
        newest = items[wrote.id]["assistant_at"]
        assert newest and newest > "2026-11-26T20:43:00+00:00"  # the newest proposal wins


# --- the stamps in the browser, phone width, both themes ---------------------------------

from tests.test_hub2_assistant import _new_page, card, hub  # noqa: E402,F401
from tests.test_hub2_chat import browser  # noqa: E402,F401


def _agent_touches(hub, part, text="asystent"):
    from bom_agent.store.sqlite import SqliteStore

    agent = SqliteStore(hub.hub_db, actor="agent")
    with ThreadPoolExecutor(1) as pool:
        pool.submit(lambda: asyncio.run(agent.update_part(part, PartChanges(description=text)))).result()


def _no_overflow(page, selector):
    box = page.evaluate(
        """(sel) => { const e = document.querySelector(sel).getBoundingClientRect();
          return {l: e.left, r: e.right, w: document.documentElement.scrollWidth, vw: innerWidth,
                  vis: getComputedStyle(document.querySelector(sel)).visibility !== 'hidden' && e.width > 0}; }""",
        selector)
    assert box["vis"] and box["l"] >= 0 and box["r"] <= 390 and box["w"] <= box["vw"], box


import pytest  # noqa: E402


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_card_and_item_stamps_fit_a_390_px_phone(browser, hub, theme):  # noqa: F811
    hub.ready()
    page = _new_page(browser, hub, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page.add_init_script(f"try {{ localStorage.setItem('hub-theme', '{theme}'); }} catch (e) {{}}")
    try:
        part = hub.ids["other"]
        _agent_touches(hub, part, f"asystent {theme}")
        card(page, part)
        page.wait_for_selector("#view .phead .aistamp")
        assert page.evaluate("document.body.classList.contains('light')") == (theme == "light")
        _no_overflow(page, "#view .phead .aistamp")
        assert re.fullmatch(r"asystent: \d\d\.\d\d, \d\d:\d\d", page.locator("#view .phead .aistamp").inner_text().strip())

        # A queue item with an assistant proposal: the same stamp in its window.
        conn = sqlite3.connect(hub.bom_db)
        try:
            item = conn.execute(
                "INSERT INTO intake_item (kind, payload_text, created_at) VALUES ('manual', 'LM2596', '2026-11-26T20:00:00+00:00')").lastrowid
            conn.execute(
                "INSERT INTO intake_proposal (item_id, payload_json, preview_json, created_at)"
                " VALUES (?, '{\"name\": \"LM2596\"}', '{}', '2026-11-26T19:43:00+00:00')", (item,))
            conn.commit()
        finally:
            conn.close()
        page.goto(page.base + f"#/add/item/{item}")
        page.reload()
        page.wait_for_selector(".sheet .aistamp, [role=dialog] .aistamp")
        stamp = page.locator(".aistamp").first
        assert re.fullmatch(r"asystent: 26\.11, \d\d:\d\d", stamp.inner_text().strip())
        _no_overflow(page, ".aistamp")
    finally:
        page.context.close()
