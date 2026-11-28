"""P8B.1/P8B.2/P8B.5 external agents (docs/agenci-zewnetrzni-hub2.md, ADR-049), server side.

Keys, the `/agent-mcp/` address with a tool list per scope, `parts_to_complete` and
`propose_part_fix`. Everything is driven over real HTTP through the FastAPI app (the same way a
remote connector calls it), so the way the tool learns WHICH key called is proven, not assumed."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

import pytest

from bom_agent import agent_keys, agent_mcp, questions
from bom_agent.bench import Pairing
from bom_agent.store import MediaKind
from tests.test_assistant_questions import wire
from tests.test_chat_jobs import Rig, rig

HEAD = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
READ = {"search_parts", "part_details", "inventory_digest", "list_categories", "workshop_tools", "unit_list",
        "project_list", "project_details", "check_bom", "part_photos", "parts_to_complete"}
SRC = "https://www.example.com/bc547b"


@pytest.fixture(autouse=True)
def _fresh_limits():
    agent_keys.reset_limits()
    questions._last_sweep.clear()
    yield
    agent_keys.reset_limits()


def make_key(r: Rig, name: str = "Perplexity", scope: str = "propose") -> tuple[dict[str, Any], str]:
    out = r.c.post("/api/hub/agent-keys", json={"name": name, "scope": scope})
    assert out.status_code == 200, out.text
    return out.json()["key"], out.json()["secret"]


def post(r: Rig, secret: str | None, body: dict[str, Any], path: str = "/agent-mcp/", **headers: str):
    head = {**HEAD, **headers}
    if secret is not None:
        head["Authorization"] = f"Bearer {secret}"
    return r.c.post(path, json=body, headers=head)


def rpc(method: str, params: dict[str, Any] | None = None, ident: int = 1) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": ident, "method": method, **({"params": params} if params else {})}


def tool_names(r: Rig, secret: str, path: str = "/agent-mcp/") -> set[str]:
    out = post(r, secret, rpc("tools/list"), path)
    assert out.status_code == 200, out.text
    return {t["name"] for t in out.json()["result"]["tools"]}


def call(r: Rig, secret: str, name: str, arguments: dict[str, Any], **headers: str) -> str:
    out = post(r, secret, rpc("tools/call", {"name": name, "arguments": arguments}), **headers)
    assert out.status_code == 200, out.text
    result = out.json()["result"]
    return "\n".join(c["text"] for c in result["content"] if c.get("type") == "text")


def questions_of(r: Rig, **params: Any) -> list[dict[str, Any]]:
    out = r.c.get("/api/hub/questions", params=params)
    assert out.status_code == 200, out.text
    return out.json()["questions"]


FIX = {"package": "SOT-23", "datasheet_url": "https://www.example.com/ds/hc-sr501.pdf",
       "shops": [{"shop": "TME", "url": "https://www.tme.eu/pl/details/hc-sr501", "sku": "HC-SR501"}],
       "substitutes": ["AM312", "RCWL-0516"]}


def sqlite_rows(r: Rig, sql: str) -> list[tuple]:
    with sqlite3.connect(r.store.path) as conn:
        return conn.execute(sql).fetchall()


@pytest.fixture
def no_download(monkeypatch):
    async def fail(url: str):
        raise RuntimeError("offline in tests")

    monkeypatch.setattr("bom_agent.store.sqlite._download", fail)


# --- keys ---------------------------------------------------------------------------------------


async def test_key_secret_is_shown_once_and_never_listed(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        made = r.c.post("/api/hub/agent-keys", json={"name": " Perplexity ", "scope": "propose"})
        assert made.status_code == 200 and made.headers["cache-control"] == "no-store"
        key, secret = made.json()["key"], made.json()["secret"]
        assert secret.startswith("hlk_") and len(secret) > 40 and key["prefix"] == secret[:8]
        assert key["name"] == "Perplexity" and key["scope"] == "propose"
        assert key["uses"] == 0 and key["last_used_at"] is None and key["revoked_at"] is None
        # the database keeps only the hash
        [(stored,)] = sqlite_rows(r, "SELECT key_sha256 FROM agent_key")
        assert stored != secret and len(stored) == 64 and secret not in json.dumps(sqlite_rows(r, "SELECT * FROM agent_key"))

        listed = r.c.get("/api/hub/agent-keys")
        assert listed.status_code == 200 and listed.json()["endpoint_path"] == "/agent-mcp/"
        assert secret not in listed.text and stored not in listed.text and "sha256" not in listed.text
        assert listed.json()["keys"][0]["open_proposals"] == 0

        # the default scope is read; refusals are 422 with a Polish reason
        assert make_key(r, "Tylko czyta", "read")[0]["scope"] == "read"
        assert r.c.post("/api/hub/agent-keys", json={"name": "x"}).json()["key"]["scope"] == "read"
        for body in ({"name": "  "}, {"name": "x" * 61}, {"name": "ok", "scope": "write"}):
            bad = r.c.post("/api/hub/agent-keys", json=body)
            assert bad.status_code == 422 and bad.json()["detail"], body
        assert r.c.post("/api/hub/agent-keys/999/revoke").status_code == 404


async def test_at_most_twenty_active_keys(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        first = None
        for i in range(20):
            key, _ = make_key(r, f"k{i}", "read")
            first = first or key
        over = r.c.post("/api/hub/agent-keys", json={"name": "21", "scope": "read"})
        assert over.status_code == 422 and "20" in over.json()["detail"]
        assert r.c.post(f"/api/hub/agent-keys/{first['id']}/revoke").status_code == 200
        assert r.c.post("/api/hub/agent-keys", json={"name": "21", "scope": "read"}).status_code == 200
        shown = r.c.get("/api/hub/agent-keys").json()["keys"]
        assert shown[-1]["revoked_at"] and shown[0]["revoked_at"] is None  # revoked ones last


async def test_revoked_key_gets_401_on_the_next_request(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        key, secret = make_key(r)
        assert tool_names(r, secret)
        revoked = r.c.post(f"/api/hub/agent-keys/{key['id']}/revoke").json()["key"]
        assert revoked["revoked_at"]
        again = r.c.post(f"/api/hub/agent-keys/{key['id']}/revoke").json()["key"]  # a second time: no change
        assert again["revoked_at"] == revoked["revoked_at"]
        out = post(r, secret, rpc("tools/list"))
        assert out.status_code == 401 and out.text == "Klucz agenta jest nieprawidłowy albo odwołany"
        # no header at all
        assert post(r, None, rpc("tools/list")).status_code == 401


async def test_usage_is_written_at_most_once_a_minute(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        key, secret = make_key(r)
        for _ in range(3):
            tool_names(r, secret)
        [shown] = r.c.get("/api/hub/agent-keys").json()["keys"]
        assert shown["last_used_at"] and shown["uses"] == 1  # the first request wrote; the others wait a minute
        assert key["id"] == shown["id"]


async def test_not_on_own_database_is_409_not_ready(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from bom_agent import web_agent_keys

    app = FastAPI()
    web_agent_keys.register(app, SimpleNamespace(inventory_store="partdb", hub_db_path=tmp_path / "x.db"))
    out = TestClient(app).get("/api/hub/agent-keys")
    assert out.status_code == 409 and out.json()["code"] == "not_ready"


# --- the address and its doors ------------------------------------------------------------------


async def test_bench_key_is_refused_on_agent_mcp_and_agent_key_on_mcp(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        pairing = Pairing()
        bench = pairing.redeem(pairing.new_code()["code"], "PC")["token"]
        _, secret = make_key(r)
        assert post(r, bench, rpc("tools/list")).status_code == 401
        assert post(r, secret, rpc("tools/list"), "/mcp/").status_code == 401
        # both keep working where they belong
        assert post(r, bench, rpc("tools/list"), "/mcp/").status_code == 200
        assert tool_names(r, secret)


async def test_tool_lists_per_scope(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, reader = make_key(r, "Czyta", "read")
        _, proposer = make_key(r, "Proponuje", "propose")
        assert tool_names(r, reader) == READ
        assert tool_names(r, proposer) == READ | {"propose_part_fix"}
        # none of the write / hardware / fetching tools of /mcp/ is visible here (set equality above), and the
        # server says what it is
        hello = post(r, reader, rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                   "clientInfo": {"name": "t", "version": "1"}}))
        info = hello.json()["result"]
        assert info["serverInfo"]["name"] == "hobbylab-hub" and "propozycj" in info["instructions"]
        # the bench server still has them (the point of a separate address)
        pairing = Pairing()
        bench = pairing.redeem(pairing.new_code()["code"], "PC")["token"]
        full = tool_names(r, bench, "/mcp/")
        assert {"take_jobs", "intake_commit", "enrich_part", "read_product_page", "ask_question"} <= full
        assert not (full - READ - {"propose_part_fix"}) & tool_names(r, proposer)
        # a read key cannot call the proposal tool at all
        out = post(r, reader, rpc("tools/call", {"name": "propose_part_fix", "arguments": {
            "part": 126, "changes": {"package": "DIP"}, "source_url": SRC}}))
        assert out.json()["result"]["isError"] is True
        assert questions_of(r) == []


async def test_read_tools_are_the_hubs_own_functions(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r, "Czyta", "read")
        text = call(r, secret, "part_details", {"part": "#127"})
        assert "BC547B" in text and "TO-92" in text
        assert "126" in call(r, secret, "search_parts", {"query": "PIR"})


# --- limits ------------------------------------------------------------------------------------


async def test_rate_limit_per_key_is_429(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        monkeypatch.setattr(agent_keys, "RATE_LIMIT", 3)
        _, one = make_key(r, "A", "read")
        _, two = make_key(r, "B", "read")
        for _ in range(3):
            assert post(r, one, rpc("tools/list")).status_code == 200
        limited = post(r, one, rpc("tools/list"))
        assert limited.status_code == 429 and limited.headers["retry-after"]
        assert post(r, two, rpc("tools/list")).status_code == 200  # the other key has its own count
        # a minute later the first one is free again
        later = agent_keys._clock() + 61
        monkeypatch.setattr(agent_keys, "_clock", lambda: later)
        assert post(r, one, rpc("tools/list")).status_code == 200


async def test_bad_keys_lock_the_address_out(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, good = make_key(r, "A", "read")
        thief = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
        for i in range(10):
            assert post(r, f"hlk_wrong{i}", rpc("tools/list"), **thief).status_code == 401
        assert post(r, "hlk_wrong11", rpc("tools/list"), **thief).status_code == 429  # the 11th shuts it out
        # even the right key is refused from that address ...
        assert post(r, good, rpc("tools/list"), **thief).status_code == 429
        # ... but not from another one
        assert post(r, good, rpc("tools/list"), **{"X-Forwarded-For": "203.0.113.77"}).status_code == 200
        # after 10 minutes it is open again
        later = agent_keys._clock() + 601
        monkeypatch.setattr(agent_keys, "_clock", lambda: later)
        assert post(r, good, rpc("tools/list"), **thief).status_code == 200


async def test_a_forged_first_forwarded_entry_does_not_dodge_the_lockout(tmp_path, monkeypatch):
    """The client writes the first X-Forwarded-For entry itself; the proxy's X-Real-IP decides."""
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        for i in range(10):
            forged = {"X-Forwarded-For": f"198.51.100.{i}, 10.0.0.2", "X-Real-IP": "10.0.0.2"}
            assert post(r, f"hlk_wrong{i}", rpc("tools/list"), **forged).status_code == 401
        forged = {"X-Forwarded-For": "198.51.100.99, 10.0.0.2", "X-Real-IP": "10.0.0.2"}
        assert post(r, "hlk_wrong11", rpc("tools/list"), **forged).status_code == 429


# --- parts_to_complete ---------------------------------------------------------------------------


async def seed(r: Rig, count: int) -> list[int]:
    """`count` parts of the Parts department with a gap each, plus a tool that must never be listed."""
    cat = await r.store.create_category("Test układy")
    ids = []
    for i in range(count):
        part = await r.store.create_part(f"Układ {i:02d}", cat.id, mpn=f"MPN{i:02d}")
        ids.append(part.id)
    tools = await r.store.create_category("Test narzędzia")
    await r.store.set_category_section(tools.id, 2)
    await r.store.create_part("Lutownica", tools.id)
    return ids


async def test_parts_to_complete_pages_and_filters(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        ids = await seed(r, 24)  # + 126 (no package, no datasheet), 127 (no datasheet, needs review), 128
        _, secret = make_key(r, "Czyta", "read")
        every = [126, 127, 128, *ids]
        page1 = call(r, secret, "parts_to_complete", {})
        lines = page1.splitlines()
        assert lines[0] == f"Strona 1 z 2, razem {len(every)}"  # 27 parts, 15 a page
        assert len(lines) == 1 + 15 + 1 and lines[-1] == "Następna strona: parts_to_complete(page=2)"
        assert [int(line.split()[0][1:]) for line in lines[1:-1]] == every[:15]  # stable order by id
        assert lines[1].startswith("#126 P412 HC-SR501 czujnik ruchu PIR · — · — ·")
        assert lines[1].endswith("brak: karta katalogowa, obudowa")
        assert "brak: karta katalogowa, do przeglądu" in lines[2]  # 127 has a package
        assert "Lutownica" not in page1
        page2 = call(r, secret, "parts_to_complete", {"page": 2}).splitlines()
        assert page2[0] == f"Strona 2 z 2, razem {len(every)}" and len(page2) == 1 + 12
        assert [int(line.split()[0][1:]) for line in page2[1:]] == every[15:]  # no repeats, no gaps
        # page size 1-20
        assert len(call(r, secret, "parts_to_complete", {"page_size": 100}).splitlines()) == 1 + 20 + 1
        assert call(r, secret, "parts_to_complete", {"page_size": 0}).splitlines()[0].startswith("Strona 1 z 27")
        assert "pusta" in call(r, secret, "parts_to_complete", {"page": 9})
        # filters
        only_pkg = call(r, secret, "parts_to_complete", {"missing": "package", "page_size": 20}).splitlines()
        assert only_pkg[0] == f"Strona 1 z 2, razem {len(every) - 1}" and not any(l.startswith("#127 ") for l in only_pkg)
        assert 'missing="package"' in only_pkg[-1]
        review = call(r, secret, "parts_to_complete", {"missing": "review"})
        assert review.splitlines()[0] == "Strona 1 z 1, razem 1" and review.splitlines()[1].startswith("#127 ")
        assert call(r, secret, "parts_to_complete", {"missing": "zzz"}).startswith("ERROR")
        # a part that is complete leaves the list; one with the datasheet marked "does not exist" too
        await r.store.update_part(127, {"needs_review": False, "datasheet_na": True})
        assert not any(l.startswith("#127 ") for l in call(r, secret, "parts_to_complete", {"page_size": 20}).splitlines())


async def test_parts_to_complete_skips_parts_with_an_open_proposal(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)
        assert "#126 " in call(r, secret, "parts_to_complete", {})
        assert call(r, secret, "propose_part_fix", {"part": 126, "changes": {"package": "DIP-8"}, "source_url": SRC}).startswith("Propozycja #")
        listed = call(r, secret, "parts_to_complete", {})
        assert "#126 " not in listed and listed.startswith("Strona 1 z 1, razem 2")


# --- propose_part_fix ----------------------------------------------------------------------------


async def test_a_proposal_is_only_a_question_until_answered(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        key, secret = make_key(r, "Perplexity")
        before = await r.store.get_part(126)
        history_before = sqlite_rows(r, "SELECT COUNT(*) FROM history")
        said = call(r, secret, "propose_part_fix", {"part": 126, "changes": FIX, "source_url": SRC, "note": "wg strony producenta"})
        assert said.startswith("Propozycja #1 zapisana") and "Nic w magazynie jeszcze się nie zmieniło" in said

        # NOTHING changed in the store: the part, its offers, files, notes, History
        after = await r.store.get_part(126)
        assert after == before and after.package == "" and len(after.offers) == 1  # only the Botland one it had
        assert sqlite_rows(r, "SELECT COUNT(*) FROM history") == history_before

        [q] = questions_of(r)
        assert q["source"] == f"ext:{key['id']}" and q["status"] == "open"
        assert q["origin"] == {"kind": "external", "name": "Perplexity", "prefix": key["prefix"]}
        assert q["text"] == f"Propozycja od „Perplexity”: poprawić kartę #126 HC-SR501 czujnik ruchu PIR? Źródło: {SRC}"
        assert q["answers"] == ["Zrób", "Nie"] and q["allow_other"] is False and q["collective"] is False
        assert q["things"][0]["code"] == "#126"
        assert q["action"]["kind"] == "card_fix" and q["action"]["title"].startswith("Poprawić kartę")
        lines = q["action"]["lines"]
        assert any("Obudowa" in x and "SOT-23" in x for x in lines)
        assert any(x.startswith("Karta katalogowa:") and "hc-sr501.pdf" in x for x in lines)
        assert any(x.startswith("Sklep: TME") for x in lines) and any(x.startswith("Zamienniki:") for x in lines)
        assert any("wg strony producenta" in x for x in lines) and lines[-1] == f"Źródło: {SRC}"
        keys = r.c.get("/api/hub/agent-keys").json()["keys"]
        assert keys[0]["open_proposals"] == 1
        # the same proposal again is refused; a different one for the same part is fine
        assert "już czeka" in call(r, secret, "propose_part_fix", {"part": 126, "changes": FIX, "source_url": SRC})
        assert call(r, secret, "propose_part_fix", {"part": 126, "changes": {"mpn": "HC-SR501B"}, "source_url": SRC}).startswith("Propozycja #2")


async def test_yes_applies_everything_in_one_batch_with_the_external_reason_and_undo_reverts(tmp_path, monkeypatch, no_download):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        key, secret = make_key(r, "Perplexity")
        call(r, secret, "propose_part_fix", {"part": 126, "changes": FIX, "source_url": SRC})
        before = await r.store.get_part(126)

        done = r.c.post("/api/hub/questions/1/answer", json={"choice": 0}).json()["question"]
        assert done["status"] == "answered" and done["effect"]["state"] == "done" and done["can_undo"] is True
        part = await r.store.get_part(126)
        assert part.package == "SOT-23"
        sheets = [m for m in part.media if m.kind is MediaKind.DATASHEET]
        assert len(sheets) == 1 and sheets[0].source_url == FIX["datasheet_url"]  # a file of kind datasheet (P8D.1)
        assert [(o.supplier, o.url, o.part_number) for o in part.offers] == [
            ("Botland", "https://b.example/1", "MOD-1"), ("TME", FIX["shops"][0]["url"], "HC-SR501")]
        assert part.notes.endswith("Zamienniki (od Perplexity): AM312, RCWL-0516")

        # ONE History batch with the external reason, holding the card, the file, the offer and the answer
        entries = r.c.get("/api/history", params={"limit": 20}).json()["entries"]
        mine = [e for e in entries if any(c["entity"] == "assistant_question" for c in e["changes"])]
        assert len(mine) == 1
        batch = mine[0]
        assert batch["reason"] == f"Propozycja agenta zewnętrznego: Perplexity (klucz {key['prefix']})"
        assert batch["actor"] == "person"
        entities = {c["entity"] for c in batch["changes"]}
        assert {"part", "media", "assistant_question"} <= entities and len(entities) >= 4  # + the offer, its supplier

        # a second "Zrób" is refused, the parts list no longer shows the fixed gaps of 126
        assert r.c.post("/api/hub/questions/1/answer", json={"choice": 0}).status_code == 409

        # "Cofnij" through the question
        undone = r.c.post("/api/hub/questions/1/undo", json={}).json()["question"]
        assert undone["status"] == "open" and undone["can_undo"] is False
        back = await r.store.get_part(126)
        assert back.package == before.package and back.notes == before.notes
        assert back.offers == before.offers and [m for m in back.media if m.kind is MediaKind.DATASHEET] == []


async def test_no_answer_changes_nothing(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)
        call(r, secret, "propose_part_fix", {"part": 126, "changes": FIX, "source_url": SRC})
        before = await r.store.get_part(126)
        answered = r.c.post("/api/hub/questions/1/answer", json={"choice": 1}).json()["question"]
        assert answered["status"] == "answered" and answered["answer"] == "Nie"
        assert await r.store.get_part(126) == before
        # a revoked key leaves its open proposals standing; the person still decides
        call(r, secret, "propose_part_fix", {"part": 127, "changes": {"manufacturer": "Onsemi"}, "source_url": SRC})
        key_id = r.c.get("/api/hub/agent-keys").json()["keys"][0]["id"]
        r.c.post(f"/api/hub/agent-keys/{key_id}/revoke")
        assert [q["status"] for q in questions_of(r)] == ["open"]
        assert r.c.post("/api/hub/questions/2/answer", json={"choice": 0}).status_code == 200
        assert (await r.store.get_part(127)).manufacturer == "Onsemi"


async def test_the_tool_learns_the_key_from_the_request_not_from_the_client(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        a, secret_a = make_key(r, "Pierwszy")
        b, secret_b = make_key(r, "Drugi")
        # B sends A's id in the header the hub uses internally: the wrapper drops it
        call(r, secret_b, "propose_part_fix", {"part": 126, "changes": {"package": "DIP-8"}, "source_url": SRC},
             **{"X-Hub-Agent-Key": str(a["id"])})
        call(r, secret_a, "propose_part_fix", {"part": 127, "changes": {"manufacturer": "Onsemi"}, "source_url": SRC})
        got = {q["things"][0]["code"]: q["origin"]["name"] for q in questions_of(r)}
        assert got == {"#126": "Drugi", "#127": "Pierwszy"}
        assert {q["source"] for q in questions_of(r)} == {f"ext:{a['id']}", f"ext:{b['id']}"}


async def test_refusals_are_plain_and_store_nothing(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        _, secret = make_key(r)

        def propose(**args: Any) -> str:
            return call(r, secret, "propose_part_fix", {"source_url": SRC, **args})

        assert "nie wiem" in propose(part=99999, changes={"package": "DIP"}).lower()  # no such part
        assert "co najmniej jedną zmianą" in propose(part=126, changes={})
        assert "nieznane pola" in propose(part=126, changes={"price": 1})
        assert "source_url" in propose(part=126, changes={"package": "DIP"}, source_url="ftp://x")
        assert "http" in propose(part=126, changes={"datasheet_url": "javascript:alert(1)"})
        assert "Najwyżej 5" in propose(part=126, changes={"shops": [{"shop": "A", "url": f"https://a.pl/{i}"} for i in range(6)]})
        assert "Najwyżej 10" in propose(part=126, changes={"substitutes": [f"x{i}" for i in range(11)]})
        assert "już tak wygląda" in propose(part=127, changes={"package": "TO-92"})  # nothing would change
        assert "Nie ma kategorii" in propose(part=126, changes={"category": "Nie ma takiej"})
        assert questions_of(r) == []


async def test_at_most_fifty_open_proposals_per_key(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        monkeypatch.setattr(agent_mcp, "OPEN_PER_KEY", 2)
        _, secret = make_key(r)
        _, other = make_key(r, "Inny")
        assert agent_mcp.OPEN_PER_KEY == 2
        for n in range(2):
            assert call(r, secret, "propose_part_fix", {"part": 126, "changes": {"mpn": f"M{n}"}, "source_url": SRC}).startswith("Propozycja")
        assert "czeka już 2" in call(r, secret, "propose_part_fix", {"part": 126, "changes": {"mpn": "M9"}, "source_url": SRC})
        assert call(r, other, "propose_part_fix", {"part": 126, "changes": {"mpn": "M9"}, "source_url": SRC}).startswith("Propozycja")


async def test_card_fix_is_not_available_to_the_assistants_own_tools(tmp_path, monkeypatch):
    from bom_agent import chat_actions, mcp_server

    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        assert "card_fix" not in questions.ACTION_KINDS and "card_fix" not in chat_actions.REGISTRY
        assert "card_fix" not in json.dumps(chat_actions.propose_tool())
        out = await mcp_server.ask_question(question="Poprawić?", answers=[], about=["#126"],
                                            action={"kind": "card_fix", "part": "#126", "package": "DIP"})
        assert out.startswith("ERROR") and "nie może być w pytaniu" in out
        assert "card_fix" not in tool_names(r, make_key(r)[1])  # not a tool either: only propose_part_fix
