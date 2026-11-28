"""ADR-039: recognition through the Claude API on the hub."""

import json
from types import SimpleNamespace

import pytest

from bom_agent import assistant_api as ra


def test_key_file_is_private_and_never_shown(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    ra.save_key(tmp_path, "sk-ant-api03-abcdefgh1234")
    path = ra.key_path(tmp_path)
    assert oct(path.stat().st_mode)[-3:] == "600"
    assert ra.load_key(tmp_path) == "sk-ant-api03-abcdefgh1234"
    assert ra.key_hint(ra.load_key(tmp_path)) == "…1234"
    ra.save_key(tmp_path, "")
    assert not path.exists() and ra.load_key(tmp_path) == ""


def test_each_kind_gets_only_its_own_tools():
    defs, _ = ra.tools("recognize")
    names = {d["name"] for d in defs}
    assert names == {"agent_instructions", "take_jobs", "finish_job", "ask_question", "intake_zoom", "intake_propose",
                     "read_product_page", "web_search", "web_fetch"}
    assert "intake_commit" not in names and "assign_location" not in names
    propose = next(d for d in defs if d["name"] == "intake_propose")
    assert propose["input_schema"]["required"] == ["item_id", "parts"]
    for kind in ra.KINDS:
        ra.tools(kind)  # every listed tool exists in the MCP server
    assert "pinout" not in ra.KINDS, "pinouts need the web — they stay on the bench"


def test_images_from_tools_become_image_blocks():
    image = SimpleNamespace(data=b"\xff\xd8jpeg", _mime_type="image/jpeg")
    blocks = ra._result_blocks(["nagłówek", image])
    assert blocks[0] == {"type": "text", "text": "nagłówek"}
    assert blocks[1]["type"] == "image" and blocks[1]["source"]["media_type"] == "image/jpeg"


def test_box_question_forces_one_tool_with_three_fields():
    assert set(ra.BOX_TOOL["input_schema"]["required"]) == {"box", "new_box", "reason"}
    assert "PEŁNE" in ra.BOX_RULES


def test_tool_loop_caches_the_conversation_not_only_the_prompt():
    """Every turn resends the whole conversation; the two newest user turns
    carry the cache breakpoints, older ones lose theirs (the API allows four
    in all: tools, system and these two)."""
    marked = lambda m: [b for b in m["content"] if isinstance(b, dict) and "cache_control" in b]  # noqa: E731
    messages = [{"role": "user", "content": "Run the recognize jobs now."}]
    ra._mark_cache(messages)
    assert messages[0]["content"] == [
        {"type": "text", "text": "Run the recognize jobs now.", "cache_control": {"type": "ephemeral"}}]
    for turn in range(3):
        messages.append({"role": "assistant", "content": [SimpleNamespace(type="tool_use")]})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"a{turn}", "content": [{"type": "text", "text": "x"}]},
            {"type": "tool_result", "tool_use_id": f"b{turn}", "content": "ERROR: y", "is_error": True},
        ]})
        ra._mark_cache(messages)
    users = [m for m in messages if m["role"] == "user"]
    assert [len(marked(m)) for m in users] == [0, 0, 1, 1]
    assert "cache_control" in users[-1]["content"][-1], "the breakpoint sits on the last block"


# --- the `recovery` kind: a scrap board analysed through the (fake) model -------------------------------


def test_recovery_kind_gets_its_tools_and_no_web_and_no_inventory_writes():
    defs, funcs = ra.tools("recovery")
    names = {d["name"] for d in defs}
    assert names == {"agent_instructions", "take_jobs", "finish_job", "ask_question", "recovery_board", "recovery_zoom",
                     "recovery_propose", "search_parts", "part_details", "list_categories"}
    assert not names & {"web_search", "web_fetch", "intake_commit", "part_update", "assign_location"}
    propose = next(d for d in defs if d["name"] == "recovery_propose")
    assert propose["input_schema"]["required"] == ["photo", "candidates"]
    assert propose["input_schema"]["properties"]["candidates"]["items"] == {"type": "object"}
    assert "recovery" in ra.KINDS


class ScriptedModel:
    """Stands in for `anthropic.AsyncAnthropic`: plays a fixed list of answers and keeps what it was sent."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.messages = SimpleNamespace(create=self.create)

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        # the conversation is edited later (cache marks): keep what this turn saw
        self.requests[-1]["messages"] = json.loads(json.dumps(kwargs["messages"], default=lambda o: "<obj>"))
        blocks, stop = self.script.pop(0)
        return SimpleNamespace(
            content=blocks, stop_reason=stop,
            usage=SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=0,
                                  cache_creation_input_tokens=0),
        )


def use(call_id, name, **args):
    return SimpleNamespace(type="tool_use", id=call_id, name=name, input=args)


def said(text):
    return SimpleNamespace(type="text", text=text)


@pytest.fixture
async def recovery_rig(tmp_path, monkeypatch):
    from bom_agent import mcp_server
    from bom_agent.camera_photos import PhotoStore
    from bom_agent.jobs import JobBoard
    from bom_agent.store.importer import import_inventory
    from bom_agent.store.partdb import PartDbStore
    from bom_agent.store.sqlite import SqliteStore
    from tests.fake_partdb import sample
    from tests.test_recovery_jobs import seed

    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    photos = PhotoStore(tmp_path / "camera")
    seed(photos, candidates=[{"k": 1, "status": "question", "question": "co to za układ?", "name": "Pytanie: co to",
                              "cell": "C2", "x": 0.3, "y": 0.4, "w": 0.05, "h": 0.04, "asked_by": "piotr"}])
    board = JobBoard(store.path)
    board.create("recovery", {"photo": "Z345", "board": "zasilacz impulsowy", "note": ""})
    sent = []
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: board)
    monkeypatch.setattr(mcp_server, "get_photos", lambda: photos)
    monkeypatch.setattr(mcp_server, "_rating_profile", lambda: "Projekt: regulator kotła")

    async def relay(method, path, body):
        sent.append((method, path, json.loads(body)))
        return 200, b"{}"

    monkeypatch.setattr(mcp_server, "bench_relay", relay)
    return SimpleNamespace(board=board, sent=sent, store=store, mcp=mcp_server)


def play(monkeypatch, script):
    import anthropic

    model = ScriptedModel(script)
    monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda api_key: model)
    return model


async def test_run_recovery_end_to_end_with_a_fake_model(recovery_rig, monkeypatch):
    rig = recovery_rig
    category = (await rig.store.list_categories())[0].id
    candidate = {"k": 1, "name": "LM2596S-5.0 przetwornica", "mpn": "LM2596S-5.0", "x": 0.3, "y": 0.4, "w": 0.05,
                 "h": 0.04, "qty": 1, "category_id": category, "stars": 2, "rating_why": "zasilanie",
                 "project": "regulator", "why": "pasuje"}
    model = play(monkeypatch, [
        ([use("t1", "take_jobs", kind="recovery", limit=1)], "tool_use"),
        ([use("t2", "recovery_board", photo="Z345")], "tool_use"),
        ([use("t3", "recovery_zoom", photo="Z345", crop="0.2,0.3,0.2,0.2")], "tool_use"),
        ([use("t4", "recovery_propose", photo="Z345", candidates=[candidate], board="zasilacz",
              summary="Warto: przetwornica. Nie warto: reszta.")], "tool_use"),
        ([use("t5", "finish_job", job_id=2, note="1 kandydat")], "tool_use"),
        ([said("1 kandydat, 0 niepewnych")], "end_turn"),
    ])
    out = await ra.run("sk-ant-fake", "recovery", 1)
    assert out["ok"] and out["summary"] == "1 kandydat, 0 niepewnych"
    # the relay got the JSON the bench's candidates route takes, for the right photo
    ((method, path, body),) = rig.sent
    assert (method, path) == ("POST", "recovery/Z345/candidates")
    assert body["board"] == "zasilacz" and body["summary"].startswith("Warto:")
    assert body["candidates"][0]["k"] == 1 and body["candidates"][0]["stars"] == 2
    # the model saw the rules, the question, the profile and two images (board and crop)
    results = [m["content"] for m in model.requests[-1]["messages"] if m["role"] == "user"][1:]
    texts = json.dumps(results, ensure_ascii=False)
    assert "Recovery analysis of a scrap board" in texts and "PYTANIA PIOTRA" in texts
    assert "co to za układ?" in texts and "Projekt: regulator kotła" in texts
    assert texts.count('"type": "image"') == 2
    # the person's job and the batch are closed; nothing else was written
    states = {j["id"]: j["state"] for j in rig.board.recent()}
    assert states == {1: "done", 2: "done"}


async def test_run_recovery_with_the_bench_off_fails_the_job_and_saves_nothing(recovery_rig, monkeypatch):
    rig = recovery_rig

    async def off(method, path, body):
        raise ConnectionError("Stanowisko z tym urządzeniem nie jest połączone")

    monkeypatch.setattr(rig.mcp, "bench_relay", off)
    candidate = {"k": 2, "name": "AMS1117", "x": 0.5, "y": 0.5, "w": 0.02, "h": 0.02}
    model = play(monkeypatch, [
        ([use("t1", "take_jobs", kind="recovery")], "tool_use"),
        ([use("t2", "recovery_propose", photo="Z345", candidates=[candidate])], "tool_use"),
        ([use("t3", "finish_job", job_id=2, note="stanowisko offline", ok=False)], "tool_use"),
        ([said("ERROR: stanowisko offline")], "end_turn"),
    ])
    out = await ra.run("sk-ant-fake", "recovery", 1)
    assert out["ok"] is False
    reply = json.dumps(model.requests[2]["messages"][-1]["content"], ensure_ascii=False)
    assert "stanowisko kamery jest offline — kandydaci NIE zapisani" in reply
    assert {j["id"]: j["state"] for j in rig.board.recent()} == {1: "failed", 2: "failed"}
    from bom_agent import assistant_jobs as aj

    assert aj.recovery_latest(rig.board, "Z345")["answer"] == "stanowisko offline"


async def test_recovery_propose_validates_before_it_posts(recovery_rig):
    rig = recovery_rig
    good = {"k": 3, "name": "ESP-12F", "x": 0.5, "y": 0.5, "w": 0.04, "h": 0.03}

    async def post(**change):
        c = {**good, **change}
        return await rig.mcp.recovery_propose("Z345", [{k: v for k, v in c.items() if v is not None}])

    for change, word in (({"k": 0}, "`k`"), ({"name": " "}, "`name`"), ({"x": 1.5}, "`x`"), ({"w": 0}, "`w`"),
                         ({"y": None}, "`y`"), ({"qty": 0}, "`qty`"), ({"stars": 4}, "`stars`"),
                         ({"category_id": 99999}, "kategorii"), ({"status": "proposed"}, "`status`")):
        text = await post(**change)
        assert text.startswith("ERROR:") and word in text, (change, text)
    assert rig.sent == [], "nothing is posted when a candidate is wrong"
    assert (await rig.mcp.recovery_propose("Z345", [good, good])).startswith("ERROR: K3 występuje dwa razy")
    assert (await rig.mcp.recovery_propose("Z999", [good])).startswith("ERROR: nie ma zdjęcia Z999")
    ok = await post(status="skipped", why="już w K6")
    assert ok.startswith("Zapisane na stanowisku: Z345, 1 kandydatów (K3)")
    assert rig.sent[0][2]["candidates"][0]["status"] == "skipped"
    assert "board" not in rig.sent[0][2], "an empty board or summary must not overwrite the bench's"


async def test_recovery_zoom_stops_at_eight_crops_and_board_resets_the_count(recovery_rig):
    rig = recovery_rig
    rig.mcp._zoom_used.clear()  # the count is per process: other tests crop the same photo
    for _ in range(8):
        header, _image = await rig.mcp.recovery_zoom("Z345", "0.1,0.1,0.3,0.3")
        assert header.startswith("── Z345")
    (limit,) = await rig.mcp.recovery_zoom("Z345", "0.1,0.1,0.3,0.3")
    assert limit.startswith("Limit 8 wycinków")
    await rig.mcp.recovery_board("Z345")
    assert (await rig.mcp.recovery_zoom("Z345", "1000,1000,1000,1000"))[0].startswith("Zły wycinek")
    assert len(await rig.mcp.recovery_zoom("Z345", "0.1,0.1,0.3,0.3")) == 2
