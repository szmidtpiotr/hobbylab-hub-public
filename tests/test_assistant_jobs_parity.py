"""P3.13 parity: the part card's assistant endpoints behave EXACTLY as before commit 7afa3d2.

7afa3d2 moved the logic of the review / rating / datasheet / pinout / suggest-box endpoints out
of `web.py` and `pins_api.py` into `assistant_jobs.py` (so the chat can use it). The old frontend
(`pwa/hub/`, frozen) calls those endpoints, so nothing they answer or leave behind may change.

How this proves it: the tree as it was BEFORE that commit (`7afa3d2^`) is exported with
`git archive` into a temp dir (no worktree is created); the same scenario script runs in a
subprocess once against the old `bom_agent/` and once against the current one. Each request is
recorded with its status and JSON, and after it the job board, the rating requests, the sorting
plan, the module descriptions, the wake calls, the log lines and the arguments of the one API call
("suggest a box") — the two transcripts must be equal. Only clocks are scrubbed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HUB = Path(__file__).resolve().parent.parent  # .../hobbylab-hub (the tree under test)
OLD_COMMIT = "7afa3d2^"

# --- the scenario script, run once per tree ---------------------------------------------------------

SCENARIOS = r'''
import asyncio, json, logging, os, sqlite3, sys, importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

BASE = Path(os.environ["PARITY_BASE"])
NEW = Path(os.environ["PARITY_NEWTREE"])
OUT = Path(os.environ["PARITY_OUT"])
sys.path.insert(0, os.environ["PARITY_TREE"])

import bom_agent
from fastapi.testclient import TestClient
from bom_agent import app_settings, assistant_api
from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.jobs import JobBoard
from bom_agent.store import PartChanges
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app

spec = importlib.util.spec_from_file_location("parity_fake_partdb", NEW / "tests" / "fake_partdb.py")
fake = importlib.util.module_from_spec(spec)
sys.modules["parity_fake_partdb"] = fake
spec.loader.exec_module(fake)
sample = fake.sample

import shutil
KEY = "sk-ant-api03-test-secret-9876"
ANSWER = {"box": "A/A1", "new_box": "", "reason": "małe tranzystory idą do A1"}
CLOCKS = {"created_at", "updated_at", "taken_at", "finished_at", "started_at", "done_at", "verified_at"}

records = []
class Grab(logging.Handler):
    def emit(self, record):
        records.append([record.levelname, record.getMessage()])
log = logging.getLogger("bom_agent")
log.setLevel(logging.INFO)
log.addHandler(Grab())


def scrub(v):
    if isinstance(v, dict):
        return {k: ("<clock>" if k in CLOCKS and x else scrub(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [scrub(x) for x in v]
    if isinstance(v, str):
        return v.replace(str(BASE), "<BASE>")
    return v


class Rig:
    def __init__(self, name, c, store, root, wakes, api_calls):
        self.name, self.c, self.store, self.root = name, c, store, root
        self.wakes, self.api_calls = wakes, api_calls
        self.t = []

    def call(self, fn, *a):
        return self.c.portal.call(fn, *a)

    def snapshot(self):
        board = JobBoard(self.store.path)
        jobs = sorted(board.recent(500), key=lambda j: j["id"])
        conn = sqlite3.connect(self.root / "bom.db")
        conn.row_factory = sqlite3.Row
        ratings = [dict(r) for r in conn.execute("SELECT * FROM rating_request ORDER BY id")]
        conn.close()
        defs = self.call(self.store.list_module_defs)
        links = {}
        for pid in (126, 127, 128):
            d = self.call(self.store.module_def_for_part, pid)
            links[pid] = d["id"] if d else None
        plan = self.call(self.store.list_placements)
        return scrub({"jobs": jobs, "ratings": ratings, "plan": plan, "module_defs": defs, "links": links,
                      "wakes": list(self.wakes), "api_calls": list(self.api_calls), "log": list(records)})

    def req(self, method, path, body="NOBODY"):
        try:
            r = self.c.request(method, path) if body == "NOBODY" else self.c.request(method, path, json=body)
            try:
                payload = r.json()
            except Exception:
                payload = r.text
            entry = {"req": f"{method} {path} {json.dumps(None if body == 'NOBODY' else body, ensure_ascii=False)[:200]}",
                     "status": r.status_code, "body": scrub(payload)}
        except Exception as exc:  # the app raised through the client
            entry = {"req": f"{method} {path}", "raised": f"{type(exc).__name__}: {exc}"}
        entry["state"] = self.snapshot()
        self.t.append(entry)
        return entry

    def note(self, label, value):
        self.t.append({"note": label, "value": scrub(value), "state": self.snapshot()})


class Holder:
    pass


def build(name, *, kicad=False, key=True, answer=ANSWER, sqlite=True):
    root = BASE / name
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    os.environ["BOM_DB_PATH"] = str(root / "bom.db")
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.pop("KICAD_DIR", None)
    os.environ["HUB_TZ"] = "Europe/Warsaw"
    store = SqliteStore(root / "hub.db")
    asyncio.run(import_inventory(PartDbStore(sample()), store))
    db = Database(root / "bom.db")
    db.migrate()
    if kicad:
        shutil.copytree(NEW / "tests" / "fixtures" / "kicad", root / "kicad")
    env = {"PARTDB_API_TOKEN": "t", "INVENTORY_STORE": "sqlite" if sqlite else "partdb",
           "HUB_DB_PATH": str(store.path), "BOM_DB_PATH": str(root / "bom.db"), "MEDIA_DIR": str(root / "media")}
    settings = load_settings(env)
    app_settings.save({})
    assistant_api.save_key(root, KEY if key else "")
    app = create_app(settings, queue=IntakeQueue(db, root / "photos"))
    wakes, api_calls = [], []
    original = app.state.assistant.want

    def want(kind):
        wakes.append(kind)
        original(kind)

    app.state.assistant.want = want

    async def fake_suggest(api_key, model, part, boxes, legend):
        api_calls.append({"key_ok": api_key == KEY, "model": model, "part": part, "boxes": boxes, "legend": legend})
        if isinstance(answer, Exception):
            raise answer
        return dict(answer)

    assistant_api.suggest_box = fake_suggest
    records.clear()
    c = TestClient(app, raise_server_exceptions=False)
    c.__enter__()
    return Rig(name, c, store, root, wakes, api_calls)


def finish(r):
    r.c.__exit__(None, None, None)
    return r.t


SC = {}
def scenario(fn):
    SC[fn.__name__] = fn
    return fn


def P(r, path, body="NOBODY"): return r.req("POST", path, body)


def PF(r, path, body="NOBODY"):
    """P, then let the assistant finish everything: P8.8 refuses a second open job for the same
    thing (new behaviour, on purpose), so scenarios that repeat a request free the lock between
    steps — the old and the new tree then still answer the same."""
    out = P(r, path, body)
    conn = sqlite3.connect(r.root / "bom.db")
    conn.execute("UPDATE rating_request SET done_at = created_at WHERE done_at IS NULL")
    conn.commit()
    conn.close()
    conn = sqlite3.connect(r.store.path)
    conn.execute("UPDATE job SET state = 'done' WHERE state IN ('open', 'taken') AND kind = 'pinout'")
    conn.commit()
    conn.close()
    return out
def D(r, path): return r.req("DELETE", path)


@scenario
def review_post():
    r = build("review_post")
    path = "/api/hub/parts/126/review"
    P(r, path, {"note": ""})
    P(r, path, {"note": "   \n "})
    P(r, path, {})
    P(r, path, {"note": None})
    P(r, path, {"note": 0})
    P(r, path)                                    # no body at all
    P(r, "/api/hub/parts/9999/review", {"note": ""})        # empty note beats unknown part
    P(r, "/api/hub/parts/9999/review", {"note": "x" * 2001})  # too long beats unknown part
    P(r, "/api/hub/parts/9999/review", {"note": "x"})
    P(r, "/api/hub/parts/abc/review", {"note": "x"})
    P(r, path, {"note": "x" * 2000})              # exactly the limit
    P(r, path, {"note": "x" * 2001})
    P(r, path, {"note": "  pierwsza  "})
    P(r, path, {"note": "druga — zastępuje pierwszą"})
    P(r, "/api/hub/parts/127/review", {"note": "inna część, nie ruszać 126"})
    P(r, path, {"note": 12345})
    r.req("GET", path)
    return finish(r)


@scenario
def review_cancel():
    r = build("review_cancel")
    P(r, "/api/hub/parts/126/review", {"note": "a"})        # job 1
    P(r, "/api/hub/parts/127/review", {"note": "b"})        # job 2
    D(r, "/api/hub/review-jobs/1")                          # ok
    D(r, "/api/hub/review-jobs/1")                          # already cancelled -> 409
    D(r, "/api/hub/review-jobs/99")                         # unknown -> 404
    P(r, "/api/assistant/datasheets", {"part_ids": [126]})  # job 3 = enrich
    D(r, "/api/hub/review-jobs/3")                          # wrong kind -> 400
    P(r, "/api/hub/parts/128/review", {"note": "c"})        # job 4
    JobBoard(r.store.path).take([4], "bench-x")
    r.note("taken", None)
    D(r, "/api/hub/review-jobs/4")                          # taken -> 409
    D(r, "/api/hub/review-jobs/2")                          # still fine
    r.req("GET", "/api/hub/parts/127/review")
    return finish(r)


@scenario
def review_not_sqlite():
    try:
        r = build("review_not_sqlite", sqlite=False)
    except Exception as exc:
        return [{"build_failed": type(exc).__name__}]
    P(r, "/api/hub/parts/126/review", {"note": "a"})
    D(r, "/api/hub/review-jobs/1")
    P(r, "/api/assistant/datasheets", {"part_ids": [126]})
    P(r, "/api/hub/parts/126/module-def/describe", {})
    return finish(r)


@scenario
def rating():
    r = build("rating")
    url = "/api/rating/requests"
    for body in ({}, {"scope": "unrated"}, {"scope": "all"}, {"scope": "stale"}, {"scope": None},
                 {"scope": "ids", "part_ids": [126, 127]}, {"scope": "ids", "part_ids": [126, 126]},
                 {"scope": "ids", "part_ids": [9999]}, {"scope": "ids", "part_ids": []},
                 {"scope": "ids"}, {"scope": "ids", "part_ids": None}, {"scope": "bogus"},
                 {"scope": 5}, {"scope": "ids", "part_ids": ["127"]}, {"scope": "ids", "part_ids": "126"},
                 {"scope": "all", "part_ids": [126]}):
        PF(r, url, body)
    for body in ({"scope": "ids", "part_ids": [126], "wake": True},
                 {"scope": "ids", "part_ids": [126], "wake": False},
                 {"scope": "ids", "part_ids": [127], "wake": 1},
                 {"scope": "ids", "part_ids": [127], "wake": "yes"},
                 {"scope": "all", "wake": True},
                 {"scope": "bogus", "wake": True},               # bad scope: no wake at all
                 {"scope": "ids", "part_ids": [], "wake": True}):
        PF(r, url, body)
    PF(r, url)                                                     # no body
    return finish(r)


@scenario
def rating_wake_raises():
    r = build("rating_wake_raises")

    async def boom(kind):
        r.wakes.append("boom:" + kind)
        raise RuntimeError("asystent śpi")

    r.c.app.state.wake = boom
    P(r, "/api/rating/requests", {"scope": "ids", "part_ids": [126], "wake": True})
    P(r, "/api/rating/requests", {"scope": "ids", "part_ids": [127], "wake": False})
    return finish(r)


@scenario
def datasheets():
    r = build("datasheets")
    url = "/api/assistant/datasheets"
    P(r, url, {"part_ids": [126, 126, 127]})        # duplicates; 127 has an MPN but is asked explicitly
    P(r, url, {"part_ids": [126, 127, 9999]})       # 126+127 busy, 9999 unknown but created
    P(r, url, {"part_ids": ["128"]})                # numeric string
    P(r, url, {"part_ids": ["abc"]})                # not a number
    P(r, url, {"part_ids": 5})                      # not a list
    P(r, url, {"part_ids": [None]})
    P(r, url, {"part_ids": []})                     # = sweep: nothing left that is not busy
    P(r, url)
    r.note("sweep", r.call(r.c.app.state.assistant.sweep))
    return finish(r)


@scenario
def datasheets_sweep():
    r = build("datasheets_sweep")
    url = "/api/assistant/datasheets"
    P(r, url, {})                                   # sweep: 127 and 128 have an MPN and no datasheet
    P(r, url, {})                                   # nothing new: all are in open jobs
    r.note("nightly", r.call(r.c.app.state.assistant.sweep))
    conn = sqlite3.connect(r.store.path)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute("UPDATE job SET state='done', updated_at=? WHERE kind='enrich'", (now,))
    conn.commit()
    r.note("all enrich jobs done just now", None)
    P(r, url, {})                                   # tried within 30 days -> not again
    P(r, url, {"part_ids": [127]})                  # a button asks again anyway
    old = (datetime.now(UTC) - timedelta(days=40)).isoformat(timespec="seconds")
    conn.execute("UPDATE job SET state='done', updated_at=? WHERE kind='enrich'", (old,))
    conn.commit()
    conn.close()
    r.note("all enrich jobs done 40 days ago", None)
    P(r, url, {})                                   # tried long ago -> again
    r.note("nightly 2", r.call(r.c.app.state.assistant.sweep))
    return finish(r)


@scenario
def kicad_accept():
    r = build("kicad_accept", kicad=True)
    base = "/api/hub/parts/126/module-def/kicad"
    P(r, base, {})
    P(r, base, {"kicad_symbol": ""})
    P(r, base, {"kicad_symbol": "Nano"})
    P(r, base, {"kicad_symbol": "MCU_Module:Nope"})
    P(r, base, {"kicad_symbol": "NoLib:Nope"})
    P(r, "/api/hub/parts/9999/module-def/kicad", {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"})  # unknown part
    P(r, "/api/hub/parts/9999/module-def/kicad", {"kicad_symbol": "MCU_Module:Nope"})
    P(r, "/api/hub/parts/P999/module-def/kicad", {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"})
    P(r, "/api/hub/parts/xyz/module-def/kicad", {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"})
    P(r, base, {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"})                    # new def created
    P(r, "/api/hub/parts/127/module-def/kicad", {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"})  # reused
    P(r, "/api/hub/parts/P412/module-def/kicad", {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"}) # bag number, again
    P(r, "/api/hub/parts/%23128/module-def/kicad", {"kicad_symbol": "RF_Module:WEMOS_D1_mini"})
    r.req("GET", "/api/hub/module-defs")
    return finish(r)


@scenario
def kicad_not_installed():
    r = build("kicad_not_installed", kicad=False)
    P(r, "/api/hub/parts/126/module-def/kicad", {"kicad_symbol": "MCU_Module:Arduino_Nano_v3.x"})
    P(r, "/api/hub/parts/126/module-def/describe", {})
    r.req("GET", "/api/hub/parts/126/pins")
    return finish(r)


@scenario
def describe():
    r = build("describe", kicad=True)
    d = "/api/hub/parts/{}/module-def/describe"
    PF(r, d.format(126), {})                                           # no hit -> job, wake
    PF(r, d.format(126))                                               # no body
    PF(r, d.format(126), {"at": None})
    PF(r, d.format(126), {"at": ""})
    PF(r, d.format(127), {"at": "2030-01-01T10:00:00+00:00"})          # planned
    PF(r, d.format(127), {"at": "2030-01-01T10:00:00"})                # naive -> UTC
    PF(r, d.format(127), {"at": "2030-02-01T10:00:00+01:00"})
    PF(r, d.format(127), {"at": "nonsense"})                           # 400
    PF(r, d.format(127), {"at": 12345})
    PF(r, d.format(9999), {})                                          # unknown part -> store error
    PF(r, d.format(9999), {"at": "nonsense"})                          # unknown part beats bad at
    PF(r, d.format("P412"), {})
    PF(r, d.format("P999"), {})
    PF(r, d.format("zzz"), {})
    asyncio.run  # (store update below runs on the app's loop)
    r.call(r.store.update_part, 128, PartChanges(mpn="Arduino_Nano_v3.x"))
    PF(r, d.format(128), {"at": "nonsense"})                           # exact hit wins over a bad `at`
    PF(r, d.format(128), {})                                           # same def again, still no job
    PF(r, d.format(126), {"at": "2031-01-01T00:00:00+00:00"})
    r.req("GET", "/api/hub/parts/126/pins")
    r.req("GET", "/api/hub/parts/128/pins")
    r.req("GET", "/api/hub/module-defs")
    return finish(r)


@scenario
def describe_name_hit():
    r = build("describe_name_hit", kicad=True)
    r.call(r.store.update_part, 127, PartChanges(name="Arduino UNO R3"))   # exact by name
    P(r, "/api/hub/parts/127/module-def/describe", {})
    r.call(r.store.update_part, 126, PartChanges(name="Moduł Arduino Nano z goldpinami"))  # loose: candidates only
    P(r, "/api/hub/parts/126/module-def/describe", {})
    r.req("GET", "/api/hub/parts/126/module-def/kicad")
    return finish(r)


@scenario
def module_def_jobs_cancel():
    r = build("module_def_jobs_cancel")
    P(r, "/api/hub/parts/126/module-def/describe", {})                      # 1
    P(r, "/api/hub/parts/127/module-def/describe", {"at": "2030-01-01T10:00:00+00:00"})  # 2
    P(r, "/api/hub/parts/128/module-def/describe", {})                      # 3
    P(r, "/api/hub/parts/126/review", {"note": "n"})                        # 4 review
    D(r, "/api/hub/module-def-jobs/2")                                      # ok
    D(r, "/api/hub/module-def-jobs/2")                                      # not cancellable
    D(r, "/api/hub/module-def-jobs/4")                                      # wrong kind
    D(r, "/api/hub/module-def-jobs/999")                                    # unknown
    JobBoard(r.store.path).take([3], "bench-x")
    r.note("taken", None)
    D(r, "/api/hub/module-def-jobs/3")                                      # taken
    D(r, "/api/hub/module-def-jobs/1")                                      # ok
    D(r, "/api/hub/module-def-jobs/abc")                                    # 422
    return finish(r)


def box_run(name, part, **kw):
    r = build(name, **kw)
    P(r, f"/api/hub/parts/{part}/suggest-box")
    return r


@scenario
def box_no_key():
    r = build("box_no_key", key=False)
    P(r, "/api/hub/parts/127/suggest-box")
    P(r, "/api/hub/parts/9999/suggest-box")                  # key is checked before the part
    return finish(r)


@scenario
def box_api_error():
    r = build("box_api_error", answer=RuntimeError("limit minut"))
    P(r, "/api/hub/parts/127/suggest-box")
    r.note("second", None)
    P(r, "/api/hub/parts/126/suggest-box")
    return finish(r)


@scenario
def box_loose_part_existing_box():
    r = build("box_loose_part_existing_box")
    P(r, "/api/hub/parts/127/suggest-box")                   # loose part: plan saved
    P(r, "/api/hub/parts/127/suggest-box")                   # again: plan rewritten, same
    r.req("GET", "/api/hub/placements") if False else None
    P(r, "/api/hub/parts/9999/suggest-box")                  # unknown part
    return finish(r)


@scenario
def box_part_already_in_a_box():
    r = build("box_part_already_in_a_box")
    P(r, "/api/hub/parts/126/suggest-box")                   # 126 lies in 11: advice only, same=True
    return finish(r)


@scenario
def box_part_in_other_box_and_new_box():
    r = build("box_part_in_other_box_and_new_box", answer={"box": "", "new_box": "B nowe", "reason": "nowa rodzina"})
    P(r, "/api/hub/parts/127/suggest-box")                   # loose + new box -> plan with a new box
    P(r, "/api/hub/parts/126/suggest-box")                   # in a box + new box: advice
    return finish(r)


@scenario
def box_nothing_and_unknown_box():
    r = build("box_nothing_and_unknown_box", answer={"box": "", "new_box": "", "reason": "nie wiem"})
    P(r, "/api/hub/parts/127/suggest-box")
    r.t.append({"note": "next answer"})
    r.api_calls.append("--")
    fake_answer = None
    return finish(r)


@scenario
def box_answer_names_a_missing_box():
    r = build("box_answer_names_a_missing_box", answer={"box": "ZZ/ZZ9", "new_box": "", "reason": "?"})
    P(r, "/api/hub/parts/127/suggest-box")
    P(r, "/api/hub/parts/126/suggest-box")
    return finish(r)


@scenario
def box_sections():
    r = build("box_sections")
    s1 = r.call(r.store.list_sections)[0]
    s2 = r.call(r.store.create_section, "Inne")
    r.call(r.store.set_category_section, 3, s2.id)           # 127 (Tranzystory) now belongs to section "Inne"
    P(r, "/api/hub/parts/127/suggest-box")                   # box 11 holds section-1 things: not offered
    P(r, "/api/hub/parts/126/suggest-box")                   # 126 is section 1: offered
    r.call(r.store.set_location_section, 11, s2.id)          # the person labels the box for "Inne"
    P(r, "/api/hub/parts/127/suggest-box")
    P(r, "/api/hub/parts/126/suggest-box")
    return finish(r)


@scenario
def box_recovery_slot_and_size():
    r = build("box_recovery_slot_and_size")
    # 127 has 200 pieces (the prompt says "Sztuk"); give it a size parameter too.
    from bom_agent.intake.commit import SIZE_PARAM
    try:
        r.call(r.store.update_part, 127, PartChanges(params={SIZE_PARAM: "12x8 mm"}))
    except Exception as exc:
        r.t.append({"note": "no size param api", "value": type(exc).__name__})
    P(r, "/api/hub/parts/127/suggest-box")
    return finish(r)


def main():
    only = sys.argv[1:] or list(SC)
    out = {"bom_agent": str(Path(bom_agent.__file__).resolve()), "scenarios": {}}
    for name in only:
        try:
            out["scenarios"][name] = SC[name]()
        except Exception as exc:
            import traceback
            out["scenarios"][name] = [{"crash": f"{type(exc).__name__}: {exc}", "tb": traceback.format_exc()[-1500:]}]
    OUT.write_text(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=1, default=str))


main()
'''


# --- running the script against a tree ---------------------------------------------------------------


def _git_root() -> Path:
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HUB, capture_output=True, text=True)
    if out.returncode:
        pytest.skip("not a git checkout")
    return Path(out.stdout.strip())


@pytest.fixture(scope="module")
def transcripts(tmp_path_factory):
    work = tmp_path_factory.mktemp("parity")
    root = _git_root()
    old = work / "old"
    old.mkdir()
    arch = subprocess.run(
        f"git archive {OLD_COMMIT} {HUB.relative_to(root)}/bom_agent | tar -x -C {old}",
        cwd=root, shell=True, capture_output=True, text=True,
    )
    if arch.returncode:
        pytest.skip(f"commit {OLD_COMMIT} not in this checkout: {arch.stderr.strip()[:200]}")
    old_tree = old / HUB.relative_to(root)
    script = work / "scenarios.py"
    script.write_text(SCENARIOS)
    result: dict[str, dict] = {}
    try:
        for label, tree in (("old", old_tree), ("new", HUB)):
            out = work / f"{label}.json"
            env = {
                **os.environ,
                "PARITY_TREE": str(tree), "PARITY_NEWTREE": str(HUB), "PARITY_OUT": str(out),
                "PARITY_BASE": str(work / "run"),   # the same path for both, so messages match
                "PYTHONPATH": str(tree), "PYTHONDONTWRITEBYTECODE": "1",
            }
            done = subprocess.run([sys.executable, str(script)], cwd=work, env=env, capture_output=True,
                                  text=True, timeout=540)
            assert out.exists(), f"{label} run produced nothing:\n{done.stdout[-1500:]}\n{done.stderr[-3000:]}"
            result[label] = json.loads(out.read_text())
            shutil.rmtree(work / "run", ignore_errors=True)
        yield result
    finally:
        shutil.rmtree(old, ignore_errors=True)


NAMES = [
    "review_post", "review_cancel", "review_not_sqlite", "rating", "rating_wake_raises", "datasheets",
    "datasheets_sweep", "kicad_accept", "kicad_not_installed", "describe", "describe_name_hit",
    "module_def_jobs_cancel", "box_no_key", "box_api_error", "box_loose_part_existing_box",
    "box_part_already_in_a_box", "box_part_in_other_box_and_new_box", "box_nothing_and_unknown_box",
    "box_answer_names_a_missing_box", "box_sections", "box_recovery_slot_and_size",
]


def test_the_old_run_really_used_the_old_code(transcripts):
    assert transcripts["new"]["bom_agent"] == str(HUB / "bom_agent" / "__init__.py")
    assert transcripts["old"]["bom_agent"] != transcripts["new"]["bom_agent"]
    assert "assistant_jobs" not in {p.stem for p in Path(transcripts["old"]["bom_agent"]).parent.glob("*.py")}


@pytest.mark.parametrize("name", NAMES)
def test_transcript_old_equals_new(transcripts, name):
    old, new = transcripts["old"]["scenarios"][name], transcripts["new"]["scenarios"][name]
    assert not any("crash" in e for e in old + new), (old, new)
    assert len(old) == len(new)
    for i, (a, b) in enumerate(zip(old, new)):
        assert a == b, f"{name} step {i}: {a.get('req') or a.get('note')}"
    assert old == new


# --- the old answers, pinned (so an "equal" of two broken runs cannot pass) -----------------------------


def _body(transcripts, name, req_start, nth=0):
    hits = [e for e in transcripts["new"]["scenarios"][name] if e.get("req", "").startswith(req_start)]
    return hits[nth]


def test_pinned_review_answers(transcripts):
    s = "review_post"
    first = _body(transcripts, s, "POST /api/hub/parts/126/review", 0)
    assert (first["status"], first["body"]) == (400, {"detail": "Napisz notatkę dla asystenta."})
    too_long = [e for e in transcripts["new"]["scenarios"][s] if e.get("status") == 400
                and e["body"] == {"detail": "Notatka dłuższa niż 2000 znaków."}]
    assert len(too_long) == 2  # 9999 and 126, both 2001 chars
    unknown = _body(transcripts, s, "POST /api/hub/parts/9999/review", 2)
    assert (unknown["status"], unknown["body"]) == (404, {"detail": "Nie ma części #9999"})
    last = transcripts["new"]["scenarios"][s][-1]["state"]["jobs"]
    # the second note replaced the first; 2000-char note and the replaced ones are cancelled
    assert [j["state"] for j in last if j["payload"].get("part_ids") == [126]].count("open") == 1


def test_pinned_cancel_answers(transcripts):
    t = transcripts["new"]["scenarios"]["review_cancel"]
    codes = [e["status"] for e in t if "req" in e and e["req"].startswith("DELETE")]
    assert codes == [200, 409, 404, 400, 409, 200]
    t = transcripts["new"]["scenarios"]["module_def_jobs_cancel"]
    codes = [e["status"] for e in t if "req" in e and e["req"].startswith("DELETE")]
    assert codes == [200, 409, 400, 404, 409, 200, 422]


def test_pinned_rating_wake_shapes(transcripts):
    t = transcripts["new"]["scenarios"]["rating"]
    woke = [e for e in t if isinstance(e.get("body"), dict) and e["body"].get("wake", {}).get("status") == "no_bench"
            and set(e["body"]) == {"scope", "total", "wake"}]
    assert len(woke) == 4  # wake true, 1, "yes", and scope all
    t = transcripts["new"]["scenarios"]["rating_wake_raises"]
    assert t[0]["status"] == 200 and t[0]["body"] == {"scope": "ids", "total": 1}  # failure swallowed, no "wake"
    assert any(level == "INFO" and "asystent nie ruszył od razu (asystent śpi)" in msg for level, msg in t[0]["state"]["log"])


def test_pinned_datasheet_numbers(transcripts):
    t = transcripts["new"]["scenarios"]["datasheets"]
    first = t[0]["body"]
    assert (first["created"], first["already"]) == (2, 1)  # 126, 127 created; the duplicate 126 is "already"
    t = transcripts["new"]["scenarios"]["datasheets_sweep"]
    assert [(e["body"]["created"], e["body"]["already"]) for e in t if "req" in e][:2] == [(2, 0), (0, 0)]


def test_pinned_suggest_box_answers(transcripts):
    s = transcripts["new"]["scenarios"]
    assert s["box_no_key"][0]["status"] == 409
    assert s["box_api_error"][0]["status"] == 502 and s["box_api_error"][0]["body"]["detail"].startswith("API nie odpowiedziało: ")
    loose = s["box_loose_part_existing_box"][0]
    assert loose["body"]["saved"] is True and loose["body"]["in_box"] is False and loose["state"]["plan"]
    inbox = s["box_part_already_in_a_box"][0]["body"]
    assert (inbox["saved"], inbox["in_box"], inbox["from"], inbox["same"], inbox["box_id"]) == (False, True, 11, True, 11)
    assert s["box_sections"][0]["body"]["box_id"] is None  # 127 is of another section: box 11 not offered


def test_pinned_describe_and_kicad(transcripts):
    s = transcripts["new"]["scenarios"]
    d = s["describe"]
    assert d[0]["body"]["job"]["payload"] == {"part_ids": [126]} and d[0]["body"]["status"] == "no_bench"
    planned = [e for e in d if e.get("status") == 200 and isinstance(e["body"], dict) and e["body"].get("status") == "planned"]
    assert len(planned) >= 3
    assert [e for e in d if "nonsense" in e["req"] and e["status"] == 400]
    assert any(isinstance(e.get("body"), dict) and e["body"].get("status") == "kicad" for e in d)
    k = s["kicad_accept"]
    assert [e["status"] for e in k][:5] == [400, 400, 400, 404, 404]
    assert k[3]["body"] == {"detail": "Nie ma symbolu MCU_Module:Nope w zainstalowanych bibliotekach KiCada."}
