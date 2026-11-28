"""Step U1 of the HobbyLab Hub layout: the shell, its status and translations."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.store.importer import import_inventory
from bom_agent.store.partdb import PartDbStore
from bom_agent.store.sqlite import SqliteStore
from bom_agent.web import create_app
from scripts.hub_inventory import js_action_tables as _js_action_tables
from tests.fake_partdb import sample

HUB = Path(__file__).resolve().parent.parent / "pwa" / "hub"


@pytest.fixture
async def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BOM_DB_PATH", str(tmp_path / "bom.db"))
    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings(
            {
                "PARTDB_API_TOKEN": "t",
                "INVENTORY_STORE": "sqlite",
                "HUB_DB_PATH": str(store.path),
            }
        ),
        queue=IntakeQueue(db, tmp_path / "photos"),
    )
    with TestClient(app) as c:
        yield c


def test_hub_status_counts_and_no_modules_when_none_configured(client):
    got = client.get("/api/hub/status").json()
    assert got["counts"]["parts"] > 0
    assert got["counts"]["add_queue"] == 0
    assert set(got["assistant"]["pending"]) == {"recognize", "rate", "enrich", "pinout", "project_draft", "review", "recovery"}
    assert got["modules"] == []


def test_hub_page_is_served_and_not_cached(client):
    page = client.get("/hub/")
    assert page.status_code == 200 and "HobbyLab Hub" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert client.get("/hub", follow_redirects=False).headers["location"] == "/hub/"
    assert client.get("/hub/i18n/pl.json").status_code == 200
    module = client.get("/hub/core.js")
    assert module.status_code == 200 and module.headers["cache-control"] == "no-cache"
    assert client.get("/hub/../../bom_agent/web.py").status_code == 404
    assert client.get("/hub/%2e%2e/%2e%2e/bom_agent/web.py").status_code == 404


def test_part_card_carries_language_neutral_stock_and_params(client):
    card = client.get("/api/warsztat/parts/126").json()
    assert card["stock"] and {"code", "q", "label", "low"} <= set(card["stock"][0])
    assert all("name" in p and "value" in p for p in card["params"])
    assert isinstance(card["offers"], list)


def _texts(code: str) -> dict:
    return json.loads((HUB / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


def test_every_language_has_the_same_keys_as_english():
    base = _texts("en")
    for path in (HUB / "i18n").glob("*.json"):
        other = json.loads(path.read_text(encoding="utf-8"))
        assert set(other) == set(base), path.name


def test_every_key_used_in_the_code_exists_in_english():
    base = _texts("en")
    code = "\n".join(f.read_text(encoding="utf-8") for f in HUB.glob("*.js"))
    used = set(re.findall(r"""\bt\(['"]([a-z_.0-9]+)['"]""", code))
    # Keys built from a prefix, e.g. t(`nav.${key}`), are checked by prefix.
    prefixes = set(re.findall(r"""\bt\(`([a-z_.]+)\$\{""", code))
    assert used and prefixes
    assert used - set(base) == set()
    for prefix in prefixes:
        assert any(k.startswith(prefix) for k in base), prefix


def test_no_polish_text_hardcoded_in_the_hub_code():
    # Texts go through translations; Polish letters in the code mean one slipped past.
    for f in HUB.glob("*.js"):
        code = f.read_text(encoding="utf-8")
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", code)
        code = code.replace("ł/g, 'l'", "")  # the search folding rule
        assert not re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", code), f.name


# --- step U3: adding by hand -------------------------------------------------


def _first_category_and_box(client):
    snap = client.get("/api/warsztat/snapshot").json()
    return snap["categories"][0]["id"], snap["boxes"][0]["id"] if snap[
        "boxes"
    ] else None


def _spec(**fields):
    return {"spec": json.dumps(fields)}


def test_manual_add_goes_to_the_assistant_for_review(client):
    hint = client.get("/api/hub/next-label").json()["label"]
    _, box = _first_category_and_box(client)
    before = len(client.get("/api/warsztat/snapshot").json()["parts"])
    made = client.post(
        "/api/hub/parts",
        data=_spec(
            name="TL494CN",
            mpn="TL494CN",
            quantity={"kind": "exact", "n": 5},
            box=box,
            supplier={
                "key": "tme",
                "id": "TL494CN",
                "url": "https://x/TL494CN",
                "name": "TME",
            },
        ),
    )
    assert made.status_code == 201, made.text
    item = made.json()
    assert item["kind"] == "manual" and item["status"] == "pending"
    assert item["label"] == hint and item["recognize_requested_at"]
    assert "propose the best fitting existing category" in item["payload_text"]
    assert "TME TL494CN" in item["payload_text"] and item["supplier"]["id"] == "TL494CN"
    # Nothing in the inventory before the person approves the proposal.
    assert len(client.get("/api/warsztat/snapshot").json()["parts"]) == before


def test_manual_add_with_photos_is_a_photo_item_with_the_note(client):
    category, _ = _first_category_and_box(client)
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 64
    made = client.post(
        "/api/hub/parts",
        data=_spec(name="BC547", category=category, quantity={"kind": "exact", "n": 3}),
        files=[
            ("photos", ("a.jpg", jpeg, "image/jpeg")),
            ("photos", ("b.jpg", jpeg, "image/jpeg")),
        ],
    )
    assert made.status_code == 201, made.text
    item = made.json()
    assert item["kind"] == "photo" and len(item["shots"]) == 2 and item["qty"] == 3
    assert (
        "Category:" in item["payload_text"]
        and "chosen by the person" in item["payload_text"]
    )


def test_manual_add_carries_the_chosen_section(client):
    snap = client.get("/api/warsztat/snapshot").json()
    models = next(s for s in snap["sections"] if s["name"] == "Modele")
    made = client.post(
        "/api/hub/parts",
        data=_spec(name="Gogle FPV", quantity={"kind": "exact", "n": 1}, section=models["id"]),
    )
    assert made.status_code == 201, made.text
    note = made.json()["payload_text"]
    assert "Section: Modele (chosen by the person" in note
    assert '"Modele → Category"' in note
    # A category of another section does not go with the chosen section.
    other = next(c for c in snap["categories"] if c["sec"] != models["id"])
    clash = _spec(name="X", quantity={"kind": "some"}, section=models["id"], category=other["id"])
    assert client.post("/api/hub/parts", data=clash).status_code == 409
    gone = _spec(name="X", quantity={"kind": "some"}, section=999999)
    assert client.post("/api/hub/parts", data=gone).status_code == 409
    # A series row carries the section the same way.
    row = client.post(
        "/api/hub/series/row",
        json={"text": "Antena 5.8 GHz", "quantity": {"kind": "some"}, "box": None, "section": models["id"]},
    )
    assert row.status_code == 201, row.text
    item = next(i for i in client.get("/api/intake?status=pending").json()["items"] if i["id"] == row.json()["item_id"])
    assert "Section: Modele" in item["payload_text"]


def test_manual_add_refusals(client):
    assert client.post("/api/hub/parts", data=_spec()).status_code == 409
    assert (
        client.post("/api/hub/parts", data=_spec(name="X", category=999999)).status_code
        == 409
    )
    bad = _spec(name="X", quantity={"kind": "exact"})
    assert client.post("/api/hub/parts", data=bad).status_code == 409
    assert (
        client.post(
            "/api/hub/parts",
            data=_spec(name="X", quantity={"kind": "some"}, box=999999),
        ).status_code
        == 404
    )
    assert client.post("/api/hub/parts", data={"spec": "{"}).status_code == 400


def test_adding_to_a_part_you_have_merges_in_the_same_box_or_makes_a_new_bag(client):
    card = client.get("/api/warsztat/parts/126").json()
    entry = card["stock"][0]
    box, n = entry["box"], entry["q"]["n"]
    if entry["q"]["k"] != "exact":
        return
    more = client.post(
        "/api/hub/parts/126/stock",
        json={"quantity": {"kind": "exact", "n": 5}, "box": box},
    )
    assert more.status_code == 201
    assert more.json()["merged"] is True
    assert more.json()["card"]["stock"][0]["q"]["n"] == n + 5
    loose = client.post(
        "/api/hub/parts/126/stock",
        json={"quantity": {"kind": "approx", "n": 20}, "box": None},
    )
    out = loose.json()
    assert out["merged"] is False and out["label"].startswith("P")
    assert len(out["card"]["stock"]) == len(card["stock"]) + 1


async def test_picked_supplier_fills_only_new_parts(monkeypatch):
    from bom_agent import manual_add

    seen = []

    async def fake(store, catalog, part_id, supplier):
        seen.append((part_id, supplier["id"]))
        return []

    monkeypatch.setattr(manual_add, "_from_supplier", fake)

    class Item:
        supplier = {"key": "tme", "id": "NE555P"}

    await manual_add.apply_picked_supplier(
        None, None, Item(), ["part/683", "stock/9", "media/3"]
    )
    assert seen == [(683, "NE555P")]
    Item.supplier = None
    assert await manual_add.apply_picked_supplier(None, None, Item(), ["part/1"]) == []


def test_supplier_search_ignores_one_letter(client):
    # One letter would ask every supplier for half its catalogue — and it
    # returns before any network call, so this test stays offline.
    got = client.get("/api/hub/suppliers/search", params={"q": "n"})
    assert got.status_code == 200 and got.json() == {"hits": [], "errors": []}


async def test_search_suppliers_keeps_answers_of_the_others():
    from bom_agent.manual_add import search_suppliers
    from bom_agent.store import StoreError

    class Catalog:
        async def list_info_providers(self):
            return [{"key": "tme", "name": "TME"}, {"key": "lcsc", "name": "LCSC"}]

        async def search_info_providers(self, phrase, keys):
            if keys == ["lcsc"]:
                raise StoreError("blocked")
            return [
                {
                    "provider_id": "NE555P",
                    "name": "NE555P",
                    "mpn": "NE555P",
                    "provider_url": "https://tme/x",
                }
            ]

    got = await search_suppliers(Catalog(), "ne555")
    assert [h["id"] for h in got["hits"]] == ["NE555P"] and got["hits"][0][
        "supplier_name"
    ] == "TME"
    assert got["errors"] == [{"supplier": "lcsc", "name": "LCSC", "error": "blocked"}]


def test_one_request_is_one_history_operation_and_undoes_whole(client):
    # A new bag for a known part: a queue item, then stock — and the history
    # gets one operation for the click.
    before = client.get("/api/warsztat/parts/126").json()
    made = client.post(
        "/api/hub/parts/126/stock",
        json={"quantity": {"kind": "approx", "n": 20}, "box": None},
    )
    assert made.status_code == 201
    newest = client.get("/api/history", params={"limit": 1}).json()["entries"]
    assert {c["entity"] for c in newest[0]["changes"]} == {"stock"}
    undone = client.post(f"/api/history/{newest[0]['batch']}/undo")
    assert undone.status_code == 200, undone.text
    after = client.get("/api/warsztat/parts/126").json()
    assert len(after["stock"]) == len(before["stock"])


# --- stage 10: the rest of Warsztat's Add ------------------------------------


def test_hub_share_target_matches_its_service_worker(client):
    """The hub's own share target: Android posts exactly what the manifest
    says, and only the hub's worker (scope /hub/) receives it."""
    manifest = json.loads((HUB / "manifest.webmanifest").read_text(encoding="utf-8"))
    sw = (HUB / "sw.js").read_text(encoding="utf-8")
    share = manifest["share_target"]
    assert manifest["scope"] == "/hub/" and manifest["start_url"] == "/hub/"
    assert share["action"].startswith("/hub/") and share["method"] == "POST"
    assert f"pathname === '{share['action']}'" in sw
    assert f"form.getAll('{share['params']['files'][0]['name']}')" in sw
    # The worker shares the outbox with Warsztat and never keeps API data.
    assert "importScripts('/outbox.js')" in sw and "startsWith('/api/')" in sw
    assert '<link rel="manifest" href="/hub/manifest.webmanifest">' in (HUB / "index.html").read_text(encoding="utf-8")
    assert client.get("/hub/sw.js").status_code == 200
    assert client.get("/hub/manifest.webmanifest").status_code == 200
    assert client.get("/outbox.js").status_code == 200


def test_proposal_can_be_rejected_without_a_reason(client):
    # Warsztat rejects with one tap; the hub's reason field is optional too.
    assert client.post("/api/proposals/999999/reject").status_code != 422


def test_no_action_name_is_defined_twice_in_one_module():
    check_no_action_defined_twice(HUB)


def check_no_action_defined_twice(directory):
    """Two entries with one name in an actions object: the later silently wins.

    That is how "Put it there" on a proposal card started opening the box picker
    of the edit form instead of using the suggested box.
    """
    key = re.compile(r"^\s*'([a-z0-9-]+)':\s*(?:async\s*)?\(", re.M)
    for path in sorted(directory.glob("*.js")):
        source = path.read_text(encoding="utf-8")
        for block in re.findall(r"^export function makeActions\(.*?^}", source, re.M | re.S):
            names = key.findall(block)
            twice = sorted({n for n in names if names.count(n) > 1})
            assert not twice, f"{path.name}: action defined twice: {twice}"


# Action names that two action tables may legitimately both define.
ALLOWED_DUPLICATE_ACTIONS = {
    # projects.js deliberately wraps boardActions['pb-reset'] (projboard.js): it calls
    # the original, then also closes the "more" sheet.
    "pb-reset": "deliberate wrap: projects.js calls boardActions['pb-reset']() first",
}


def test_no_action_name_is_defined_in_two_action_tables():
    check_no_action_in_two_tables(HUB)


def check_no_action_in_two_tables(directory, allowed=None):
    """One action name in two tables: the later spread into hub.js's ACTIONS wins.

    That is how the card's "cat-pick" (open the category sheet) overrode Find's
    "cat-pick" (filter by category): clicking a category in Find did nothing and
    threw "Cannot read properties of null (reading 'cat')". The per-module test
    above misses it, because the two entries live in different files. Sheets and
    forms are separate namespaces and are not looked at here.
    """
    owners: dict[str, list[str]] = {}
    table_count = 0
    for path in sorted(directory.glob("*.js")):
        for label, keys in _js_action_tables(path):
            table_count += 1
            for name, line in keys:
                owners.setdefault(name, []).append(f"{path.name}:{line} ({label})")
    # Guard against a scanner that silently finds nothing (found 34 tables, 477 names).
    assert table_count > 25, f"only {table_count} action tables found"
    assert len(owners) > 400, f"only {len(owners)} action names found"
    allowed = ALLOWED_DUPLICATE_ACTIONS if allowed is None else allowed
    clashes = {
        n: where
        for n, where in owners.items()
        if len(where) > 1 and n not in allowed
    }
    assert not clashes, (
        "action name defined in more than one table (the later one wins):\n"
        + "\n".join(
            f"  {n}: {' and '.join(where)}" for n, where in sorted(clashes.items())
        )
    )
    stale = [n for n in allowed if len(owners.get(n, [])) < 2]
    assert not stale, (
        f"ALLOWED_DUPLICATE_ACTIONS entries that are no longer duplicates: {stale}"
    )


def test_card_write_carries_its_batch_and_undo_takes_it_back(client):
    # "Took one" answers with `batch`: the toast's "Undo" sends it to the history
    # (UI audit 2026-11-19).
    before = client.get("/api/warsztat/parts/126").json()["row"]["q"]
    took = client.post("/api/warsztat/parts/126/take").json()
    assert took["batch"] and took["row"]["q"]["n"] == before["n"] - 1
    assert client.post(f"/api/history/{took['batch']}/undo").status_code == 200
    assert client.get("/api/warsztat/parts/126").json()["row"]["q"] == before


# --- UI audit 2026-11-19: compressed answers --------------------------------


def test_text_answers_are_gzipped_and_streams_are_not(client):
    """The snapshot and the hub's files go gzipped (they are most of a cold
    start); the module relay (camera MJPEG, tester events) is never buffered."""
    gz = {"accept-encoding": "gzip"}
    for url in ("/api/warsztat/snapshot", "/hub/hub.js", "/hub/hub.css", "/hub/i18n/en.json"):
        r = client.get(url, headers=gz)
        assert r.status_code == 200, url
        assert r.headers.get("content-encoding") == "gzip", url
        assert "accept-encoding" in r.headers.get("vary", "").lower(), url
    # Without asking for gzip, the answer is plain.
    assert "content-encoding" not in client.get("/hub/hub.js", headers={"accept-encoding": "identity"}).headers
    from bom_agent.web import NO_GZIP_PREFIXES, NO_GZIP_TYPES

    assert "/api/hub/modules/" in NO_GZIP_PREFIXES
    assert "text/event-stream" in NO_GZIP_TYPES and "multipart/x-mixed-replace" in NO_GZIP_TYPES


def test_bench_modules_are_loaded_on_first_use():
    """The camera, IC tester and battery tester are fetched when their screen
    opens, not on every start (UI audit 2026-11-19)."""
    shell = (HUB / "hub.js").read_text(encoding="utf-8")
    static = re.findall(r"^import .* from '\./([\w-]+)\.js';", shell, flags=re.M)
    for lazy in ("camera", "tester", "battery"):
        assert lazy not in static
        assert f"import('./{lazy}.js')" in shell


def test_brand_fonts_are_served_by_the_hub():
    """Inter and Space Grotesk come from /hub/fonts/ (offline, no third
    party); every face in hub.css points at a file that exists."""
    assert "googleapis" not in (HUB / "index.html").read_text(encoding="utf-8")
    css = (HUB / "hub.css").read_text(encoding="utf-8")
    files = re.findall(r"url\((fonts/[\w.-]+\.woff2)\)", css)
    assert len(files) == 14
    for name in files:
        assert (HUB / name).is_file(), name
    assert css.count("font-display:swap") == len(files)


def test_hub_worker_keeps_one_cache_per_version():
    """The offline copy is one cache per app version, keyed without ?v=; the
    page registers the worker with its shell's version (UI audit 2026-11-19)."""
    sw = (HUB / "sw.js").read_text(encoding="utf-8")
    assert "const CACHE = `hub-shell-v${VERSION}`" in sw
    assert "caches.delete(name)" in sw and "keyOf(url)" in sw
    reg = (HUB / "outbox-hub.js").read_text(encoding="utf-8")
    assert "/hub/sw.js${v ? `?v=" in reg


def test_manual_add_wakes_the_assistant_at_once(client):
    # Piotr, 2026-11-22: three hand-typed parts waited with no run — nothing
    # woke the assistant, and the schedule was past its daily cap.
    woken = []

    async def wake(kind):
        woken.append(kind)
        return {"status": "started"}

    client.app.state.wake = wake
    made = client.post("/api/hub/parts", data=_spec(name="L7912CV", quantity={"kind": "exact", "n": 2}))
    assert made.status_code == 201, made.text
    assert woken == ["recognize"] and made.json()["wake"] == "started"

    async def broken(kind):
        raise RuntimeError("no engine")

    client.app.state.wake = broken  # the part is saved even when waking fails
    again = client.post("/api/hub/parts", data=_spec(name="L7905CV", quantity={"kind": "exact", "n": 1}))
    assert again.status_code == 201 and again.json()["wake"] == ""


def test_camera_preview_opens_in_a_window_of_its_own(client):
    """The live picture can be taken out into a browser window (2026-11-22):
    a page of its own, opened from the live view and from the viewfinder."""
    page = client.get("/hub/cam-window.html")
    assert page.status_code == 200 and "/hub/cam-window.js" in page.text
    assert client.get("/hub/cam-window.js").status_code == 200
    for name in ("cam-live.js", "viewfinder.js"):
        assert "openCamWindow()" in (HUB / name).read_text(encoding="utf-8")
    assert "/hub/cam-window.html" in (HUB / "cam-core.js").read_text(encoding="utf-8")
