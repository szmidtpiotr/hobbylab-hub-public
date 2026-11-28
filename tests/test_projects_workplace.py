"""Stage 11 (ADR-032): the project as a workplace — PR number, links, files,
revisions, photos, GitHub."""

from bom_agent.projects import parse_project_ref, project_ref
from tests.test_projects import client  # noqa: F401 — the shared app fixture


def test_project_ref_round_trip():
    assert project_ref(3) == "PR3"
    for text in ("PR3", "pr3", "PR 3", "#3", "3", " 3 "):
        assert parse_project_ref(text) == 3
    assert parse_project_ref("Blinker 3") is None
    assert parse_project_ref("P3") is None


def test_pr_number_in_api_and_find(client):  # noqa: F811
    pid = client.post("/api/hub/projects", json={"name": "Blinker"}).json()["id"]
    got = client.get(f"/api/hub/projects/{pid}").json()
    assert got["ref"] == f"PR{pid}"
    assert client.get("/api/hub/projects").json()["projects"][0]["ref"] == f"PR{pid}"
    assert client.get("/api/hub/projects/find", params={"q": f"pr{pid}"}).json()["id"] == pid
    assert client.get("/api/hub/projects/find", params={"q": "blinker"}).json()["id"] == pid
    assert client.get("/api/hub/projects/find", params={"q": "PR999"}).status_code == 404


def test_links_with_a_kind(client):  # noqa: F811
    pid = client.post("/api/hub/projects", json={"name": "Lamp"}).json()["id"]
    out = client.post(
        f"/api/hub/projects/{pid}/links",
        json={"kind": "repo", "url": "github.com/szmidtpiotr/lamp", "label": "code"},
    )
    assert out.status_code == 201, out.text
    link = out.json()["links"][0]
    assert link["url"] == "https://github.com/szmidtpiotr/lamp" and link["kind"] == "repo"
    assert "files" in out.json() and out.json()["revisions"] == []
    bad = client.post(f"/api/hub/projects/{pid}/links", json={"kind": "ftp", "url": "x"})
    assert bad.status_code == 409
    changed = client.patch(f"/api/hub/projects/links/{link['id']}", json={"kind": "shop"})
    assert changed.json()["links"][0]["kind"] == "shop"
    assert client.get(f"/api/hub/projects/{pid}/links").json()["links"][0]["label"] == "code"
    gone = client.delete(f"/api/hub/projects/links/{link['id']}")
    assert gone.json()["links"] == []
    assert client.delete(f"/api/hub/projects/links/{link['id']}").status_code == 404


def test_github_repo_from_url():
    from bom_agent.projects import github_repo

    assert github_repo("https://github.com/a/b.git") == ("a", "b")
    assert github_repo("github.com/a/b/tree/main/x") == ("a", "b")
    assert github_repo("https://gitlab.com/a/b") is None


def test_draft_job_is_queued_once(client):  # noqa: F811
    pid = client.post("/api/hub/projects", json={"name": "Clock", "goal": "a clock"}).json()["id"]
    first = client.post(f"/api/hub/projects/{pid}/draft")
    assert first.status_code == 201, first.text
    assert first.json()["job"]["kind"] == "project_draft"
    assert first.json()["status"] in {"no_bench", "offline", "paused", "nothing", "no_agent"}
    again = client.post(f"/api/hub/projects/{pid}/draft").json()
    assert again["job"]["id"] == first.json()["job"]["id"]
    assert client.get("/api/jobs/pending").json()["project_draft"] == 1
    assert client.post("/api/hub/projects/999/draft").status_code == 404


async def test_mcp_takes_project_drafts(tmp_path, monkeypatch):
    from bom_agent import mcp_server
    from bom_agent.jobs import JobBoard
    from bom_agent.projects import ProjectBoard
    from bom_agent.store.importer import import_inventory
    from bom_agent.store.partdb import PartDbStore
    from bom_agent.store.sqlite import SqliteStore
    from tests.fake_partdb import sample

    store = SqliteStore(tmp_path / "hub.db")
    await import_inventory(PartDbStore(sample()), store)
    store.migrate()
    jobs = JobBoard(store.path)
    monkeypatch.setattr(mcp_server, "get_store", lambda: store)
    monkeypatch.setattr(mcp_server, "get_projects", lambda: ProjectBoard(store.path))
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: jobs)
    board = ProjectBoard(store.path)
    made = board.create("Clock", "shows the time")
    jobs.create("project_draft", {"project_id": made["id"]})
    text = (await mcp_server.take_jobs("project_draft"))[0]
    assert text.startswith("ZLECENIE #") and "PR1 Clock" in text
    assert (await mcp_server.take_jobs("project_draft"))[0] == "Brak zleceń: project_draft."
    out = await mcp_server.project_add_items(
        "PR1", [{"wanted": "DS3231"}], notes_append="Asystent: jakie zasilanie?"
    )
    assert "DS3231" in out and "Notes: Asystent: jakie zasilanie?" in out
    batch = int(text.split("#")[1].split(" ")[0])
    await mcp_server.finish_job(batch, "1 projekt")
    assert all(j["state"] == "done" for j in jobs.recent() if j["kind"] == "project_draft")


def test_guess_file_kind():
    from bom_agent.projects import guess_file_kind

    assert guess_file_kind("hw/main.kicad_sch") == "schematic"
    assert guess_file_kind("main.kicad_pcb") == "pcb"
    assert guess_file_kind("gerbers-rev2.zip") == "gerbers"
    assert guess_file_kind("BOM.csv") == "bom"
    assert guess_file_kind("case.3MF") == "3d"
    assert guess_file_kind("assembly.json") == "assembly"
    assert guess_file_kind("notes.txt") == "other"


def test_server_files_upload_latest_download_delete(client):  # noqa: F811
    pid = client.post("/api/hub/projects", json={"name": "Board"}).json()["id"]
    up = client.post(
        f"/api/hub/projects/{pid}/files",
        files={"file": ("main.kicad_sch", b"(kicad_sch v1)", "application/octet-stream")},
    )
    assert up.status_code == 201, up.text
    first = up.json()["added"]
    assert first["kind"] == "schematic" and up.json()["files"][0]["id"] == first["id"]
    second = client.post(
        f"/api/hub/projects/{pid}/files",
        files={"file": ("other name.txt", b"v2", "text/plain")},
        data={"kind": "schematic"},
    ).json()["added"]
    listing = client.get(f"/api/hub/projects/{pid}/files").json()
    assert listing["latest"]["schematic"]["id"] == second["id"] and len(listing["files"]) == 2
    got = client.get(f"/api/hub/projects/files/{first['id']}")
    assert got.content == b"(kicad_sch v1)" and "attachment" in got.headers["content-disposition"]
    bad = client.post(
        f"/api/hub/projects/{pid}/files",
        files={"file": ("x.bin", b"x", "application/octet-stream")},
        data={"kind": "weird"},
    )
    assert bad.status_code == 409
    after = client.delete(f"/api/hub/projects/files/{first['id']}").json()
    assert [f["id"] for f in after["files"]] == [second["id"]]
    assert client.get(f"/api/hub/projects/files/{first['id']}").status_code == 404


def test_gerbers_for_order_make_a_revision(client):  # noqa: F811
    pid = client.post("/api/hub/projects", json={"name": "Board"}).json()["id"]
    out = client.post(
        f"/api/hub/projects/{pid}/files",
        files={"file": ("gerbers.zip", b"PK", "application/zip")},
        data={"for_order": "true"},
    ).json()
    assert out["revision_event"]["created"] and out["revisions"][0]["letter"] == "A"
    assert out["added"]["revision_id"] == out["revisions"][0]["id"]
    assert out["revisions"][0]["reason"] == "ordered"


# --- GitHub ---------------------------------------------------------------------


def test_propose_and_resolve_map():
    from bom_agent.project_repo import parse_map, propose_map, render_map, resolve

    paths = [
        "hw/ctl.kicad_pro", "hw/ctl.kicad_sch", "hw/power.kicad_sch", "hw/ctl.kicad_pcb",
        "hw/ctl-backups/ctl.kicad_pcb", "hw/gerbers/ctl-gerbers.zip", "hw/BOM.csv",
        "data/readings.csv", "case/top.stl", "case/bottom.stl", "assembly/assembly.json",
    ]
    proposal = propose_map(paths)
    assert proposal == {
        "schematic": ["hw/ctl.kicad_sch"], "pcb": ["hw/ctl.kicad_pcb"],
        "gerbers": ["hw/gerbers/ctl-gerbers.zip"], "bom": ["hw/BOM.csv"],
        "3d": ["case/*.stl"], "assembly": ["assembly/assembly.json"],
    }
    assert resolve(proposal, paths)["3d"] == ["case/bottom.stl", "case/top.stl"]
    parsed = parse_map(render_map(proposal, "dev"))
    assert parsed["files"] == proposal and parsed["branch"] == "dev"
    assert parse_map('{"files": {"pcb": "a.kicad_pcb"}}')["files"] == {"pcb": ["a.kicad_pcb"]}


async def test_upload_refuses_when_the_file_changed():
    from bom_agent.project_repo import RepoConflict, upload
    from tests.fake_github import FakeGitHub

    gh = FakeGitHub({"hw/a.kicad_sch": b"v1"})
    client = gh.client()
    seen = gh.sha(b"v1")
    gh.files["hw/a.kicad_sch"] = b"v2 by the agent"
    import pytest

    with pytest.raises(RepoConflict) as caught:
        await upload(client, "o", "r", "main", "hw/a.kicad_sch", b"mine", "m", expected_sha=seen)
    assert caught.value.current_sha == gh.sha(b"v2 by the agent")
    await upload(client, "o", "r", "main", "hw/a.kicad_sch", b"mine", "m",
                 expected_sha=seen, force=True)
    assert gh.files["hw/a.kicad_sch"] == b"mine"


def _with_github(client, gh):  # noqa: F811
    client.app.state.github_client = lambda token: gh.client(token)


def test_repo_view_map_upload_and_move(client, monkeypatch):  # noqa: F811
    from tests.fake_github import FakeGitHub

    gh = FakeGitHub({"hw/ctl.kicad_sch": b"sch", "case/top.stl": b"solid"})
    _with_github(client, gh)
    pid = client.post("/api/hub/projects", json={"name": "Ctl"}).json()["id"]
    assert client.get(f"/api/hub/projects/{pid}/repo").status_code == 409  # no repo link
    client.post(
        f"/api/hub/projects/{pid}/files",
        files={"file": ("BOM.csv", b"ref,qty", "text/csv")},
    )
    linked = client.post(
        f"/api/hub/projects/{pid}/links", json={"kind": "repo", "url": "https://github.com/o/r"}
    ).json()
    assert linked["offer_move"] == 1
    view = client.get(f"/api/hub/projects/{pid}/repo").json()
    assert not view["map_found"] and view["proposal"]["schematic"] == ["hw/ctl.kicad_sch"]
    assert view["files"]["schematic"] == [] and not view["can_write"]
    # Writing needs the user's key.
    assert client.put(f"/api/hub/projects/{pid}/repo/map",
                      json={"map": view["proposal"]}).status_code == 409
    client.put("/api/settings/github", json={"token": "github_pat_secret1234"})
    assert client.get("/api/settings/github").json() == {"configured": True, "token": "…1234"}
    assert client.post("/api/settings/github/test").json() == {"ok": True, "login": "tester"}
    view = client.put(f"/api/hub/projects/{pid}/repo/map", json={"map": view["proposal"]}).json()
    assert view["map_found"] and "hobbylab.json" in gh.files
    sch = view["files"]["schematic"][0]
    assert sch["html_url"] == "https://github.com/o/r/blob/main/hw/ctl.kicad_sch"
    # Upload a newer version with the sha the page showed: committed.
    up = client.post(
        f"/api/hub/projects/{pid}/repo/files",
        files={"file": ("ctl.kicad_sch", b"sch v2", "application/octet-stream")},
        data={"path": sch["path"], "expected_sha": sch["sha"], "kind": "schematic"},
    )
    assert up.status_code == 200, up.text
    assert gh.files["hw/ctl.kicad_sch"] == b"sch v2"
    # The same old sha again: the file changed since — 409 with conflict.
    again = client.post(
        f"/api/hub/projects/{pid}/repo/files",
        files={"file": ("ctl.kicad_sch", b"sch v3", "application/octet-stream")},
        data={"path": sch["path"], "expected_sha": sch["sha"]},
    )
    assert again.status_code == 409 and again.json()["conflict"]
    # Download through the hub.
    got = client.get(f"/api/hub/projects/{pid}/repo/file", params={"path": "hw/ctl.kicad_sch"})
    assert got.content == b"sch v2"
    # Move the server file into the repository: the parts list goes to its kind's
    # default folder and the map learns "bom".
    moved = client.post(f"/api/hub/projects/{pid}/repo/move-files").json()
    assert moved["moved"][0]["path"] == "hardware/BOM.csv" and gh.files["hardware/BOM.csv"]
    assert moved["project"]["files"] == []
    view = client.get(f"/api/hub/projects/{pid}/repo").json()
    assert view["map"]["bom"] == ["hardware/BOM.csv"]
    # The token never shows up anywhere but the Authorization header.
    assert all(a in ("", "Bearer github_pat_secret1234") for a in gh.auth)


# --- revisions -------------------------------------------------------------------


def test_revision_letters():
    from bom_agent.projects import revision_letter

    assert [revision_letter(i) for i in (0, 1, 25, 26, 27)] == ["A", "B", "Z", "AA", "AB"]


def test_ensure_revision_rules(tmp_path):
    from datetime import UTC, datetime, timedelta

    from bom_agent.projects import ProjectBoard, ProjectError
    from bom_agent.store.sqlite import SqliteStore

    store = SqliteStore(tmp_path / "hub.db")
    store.migrate()
    board = ProjectBoard(store.path)
    pid = board.create("Lamp")["id"]
    t0 = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
    a, made = board.ensure_revision(pid, "assembly", now=t0)
    assert made and a["letter"] == "A"
    # Later assembly work belongs to the same revision.
    assert board.ensure_revision(pid, "assembly", now=t0 + timedelta(days=3)) == (a, False)
    b, made = board.ensure_revision(pid, "ordered", now=t0 + timedelta(days=4))
    assert made and b["letter"] == "B"
    # A second click on "ordered" right away is the same order.
    assert board.ensure_revision(pid, "ordered", now=t0 + timedelta(days=4, minutes=2))[1] is False
    assert board.ensure_revision(pid, "assembly")[0]["letter"] == "B"
    c, made = board.ensure_revision(pid, "new_build")
    assert made and c["letter"] == "C"
    import pytest

    with pytest.raises(ProjectError):
        board.ensure_revision(pid, "whim")


def test_revision_events_tag_the_repository(client):  # noqa: F811
    from tests.fake_github import FakeGitHub

    gh = FakeGitHub({"hw/a.kicad_pcb": b"pcb"})
    _with_github(client, gh)
    pid = client.post("/api/hub/projects", json={"name": "Ctl"}).json()["id"]
    plain = client.post(f"/api/hub/projects/{pid}/revisions", json={"reason": "new_build"}).json()
    assert plain["revision_event"]["created"] and plain["revisions"][0]["git_tag"] == ""
    client.post(f"/api/hub/projects/{pid}/links", json={"kind": "repo", "url": "github.com/o/r"})
    no_key = client.post(f"/api/hub/projects/{pid}/revisions", json={"reason": "ordered"}).json()
    assert "tag_error" in no_key["revision_event"]
    client.put("/api/settings/github", json={"token": "k1234"})
    out = client.post(f"/api/hub/projects/{pid}/revisions", json={"reason": "new_build"}).json()
    rev = out["revision_event"]["revision"]
    assert rev["letter"] == "C" and rev["git_tag"] == "rev-C" and gh.tags["rev-C"] == rev["git_sha"]
    noted = client.patch(f"/api/hub/projects/revisions/{rev['id']}", json={"notes": "on perfboard"})
    assert noted.json()["revisions"][-1]["notes"] == "on perfboard"
    assert client.post(f"/api/hub/projects/{pid}/revisions", json={"reason": "x"}).status_code == 409


# --- photos ------------------------------------------------------------------------


def test_photos_attach_to_the_current_revision(client):  # noqa: F811
    pid = client.post("/api/hub/projects", json={"name": "Lamp"}).json()["id"]
    loose = client.post(f"/api/hub/projects/{pid}/photos", json={"photo_ref": "z3"})
    assert loose.status_code == 201, loose.text
    assert loose.json()["photos"][0]["photo_ref"] == "Z3"
    assert loose.json()["photos"][0]["revision_id"] is None
    rev = client.post(f"/api/hub/projects/{pid}/revisions", json={"reason": "new_build"}).json()
    rid = rev["revisions"][0]["id"]
    out = client.post(
        f"/api/hub/projects/{pid}/photos",
        json={"photo_ref": "Z14", "note": "first light", "added_by": "agent"},
    ).json()
    z14 = out["photos"][1]
    assert z14["revision_id"] == rid and z14["added_by"] == "agent"
    outside = client.post(
        f"/api/hub/projects/{pid}/photos", json={"photo_ref": "Z15", "revision_id": ""}
    ).json()
    assert outside["photos"][2]["revision_id"] is None
    assert client.post(f"/api/hub/projects/{pid}/photos", json={"photo_ref": "P12"}).status_code == 409
    found = client.get("/api/hub/photos/Z14/projects").json()["projects"]
    assert found == [{"photo_id": z14["id"], "project_id": pid, "name": "Lamp", "letter": "A",
                      "ref": f"PR{pid}"}]
    moved = client.patch(f"/api/hub/projects/photos/{z14['id']}", json={"revision_id": None})
    assert moved.json()["photos"][1]["revision_id"] is None
    left = client.delete(f"/api/hub/projects/photos/{z14['id']}").json()
    assert [p["photo_ref"] for p in left["photos"]] == ["Z3", "Z15"]
    assert len(client.get(f"/api/hub/projects/{pid}/photos").json()["photos"]) == 2
