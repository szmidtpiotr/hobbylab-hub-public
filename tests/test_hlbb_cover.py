"""ADR-035: hlbb's output loaded in one go, and the project's cover picture."""

import io
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from bom_agent.hlbb_import import HlbbError, classify, plan, primary_assembly, unpack
from bom_agent.projects import guess_file_kind
from tests.test_projects import client  # noqa: F401 — the shared app fixture

FIXTURES = Path(__file__).parent / "fixtures" / "assembly"


def png(color="red", size=(64, 40)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def jpeg(color="blue", size=(800, 600)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


def assembly_json() -> bytes:
    return (FIXTURES / "nano_leds_button.json").read_bytes()


def output_files() -> list[tuple[str, bytes]]:
    """What `hlbb render circuit.py -o out/` writes, plus the description."""
    return [
        ("out/assembly.json", assembly_json()),
        ("out/breadboard.png", png()),
        ("out/breadboard.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("out/breadboard-bare.svg", b"<svg xmlns='http://www.w3.org/2000/svg' data-hl='x'/>"),
        ("out/wiring.png", png("green")),
        ("out/wiring.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("out/check.txt", b"SPRAWDZENIE: OK"),
        ("out/montaz.html", b"<html><body>montaz</body></html>"),
        ("circuit.py", b"from hlbb import *\n"),
    ]


def form(files):
    return [("files", (name, data, "application/octet-stream")) for name, data in files]


def new_project(client, name="Blink"):  # noqa: F811
    return client.post("/api/hub/projects", json={"name": name}).json()["id"]


# --- sorting the files ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("assembly.json", "assembly"),
        ("assembly-2.json", "assembly"),
        ("breadboard-bare.svg", "assembly-svg"),
        ("breadboard-bare-2.svg", "assembly-svg"),
        ("breadboard.png", "drawing"),
        ("breadboard-2.svg", "drawing"),
        ("wiring.svg", "drawing"),
        ("wiring-3.png", "drawing"),
        ("circuit.py", "circuit"),
        ("check.txt", "other"),
        ("check-2.txt", "other"),
        ("montaz.html", "other"),
        ("board.kicad_pcb", "pcb"),
        ("board.kicad_sch", "schematic"),
        ("board.kicad_pro", "other"),
        ("board-gerbers.zip", "gerbers"),
        ("notes.docx", None),
        ("photo.jpg", None),
        ("flow.sh", None),
    ],
)
def test_classify(name, kind):
    assert classify(name) == kind


def test_guess_file_kind_knows_the_new_kinds():
    assert guess_file_kind("out/wiring.png") == "drawing"
    assert guess_file_kind("design.py") == "circuit"
    assert guess_file_kind("IMG_2001.JPG") == "image"
    assert guess_file_kind("breadboard-bare-2.svg") == "assembly-svg"
    assert guess_file_kind("assembly-2.json") == "assembly"
    assert guess_file_kind("random.svg") == "other"


def test_primary_assembly_and_suffixed_ones_kept_as_files():
    assert primary_assembly(["assembly-2.json", "assembly-1.json"]) == "assembly-1.json"
    assert primary_assembly(["assembly-2.json", "assembly.json"]) == "assembly.json"
    steps = plan([("assembly-1.json", b"{}"), ("assembly-2.json", b"{}")])
    assert [(s["name"], s["role"], s["kind"]) for s in steps] == [
        ("assembly-1.json", "assembly", "assembly"),
        ("assembly-2.json", "file", "other"),
    ]


def test_unpack_zip_flattens_and_skips_hidden():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("out/breadboard.png", png())
        archive.writestr("out/__pycache__/x.pyc", b"x")
        archive.writestr("out/.DS_Store", b"x")
        archive.writestr("__MACOSX/out/._breadboard.png", b"x")
        archive.writestr("deep/dir/check.txt", b"ok")
    files, skipped = unpack([("out.zip", buffer.getvalue()), (".hidden", b"x")])
    assert sorted(n for n, _ in files) == ["breadboard.png", "check.txt"]
    assert skipped == []


def test_unpack_refuses_a_zip_bomb(monkeypatch):
    from bom_agent import hlbb_import

    monkeypatch.setattr(hlbb_import, "MAX_TOTAL", 1000)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("big.txt", b"0" * 5000)
    with pytest.raises(HlbbError):
        unpack([("out.zip", buffer.getvalue())])


def test_gerber_zip_is_not_unpacked():
    files, _ = unpack([("board-gerbers.zip", b"PK\x05\x06" + b"\0" * 18)])
    assert [n for n, _ in files] == ["board-gerbers.zip"]


# --- the endpoint --------------------------------------------------------------------


def test_load_hlbb_output(client):  # noqa: F811
    pid = new_project(client)
    out = client.post(f"/api/hub/projects/{pid}/hlbb", files=form(output_files()))
    assert out.status_code == 200, out.text
    body = out.json()
    report = {r["name"]: r for r in body["report"]}
    assert report["assembly.json"]["action"] == "imported"
    assert report["breadboard.png"] == {**report["breadboard.png"], "kind": "drawing",
                                        "action": "added"}
    assert report["breadboard-bare.svg"]["kind"] == "assembly-svg"
    assert report["circuit.py"]["kind"] == "circuit"
    assert report["montaz.html"]["kind"] == "other"
    assert body["assembly"]["progress"]["total"] > 0
    assert body["assembly"]["svg_file_id"] is not None
    hlbb = body["hlbb"]
    assert hlbb["drawing"]["name"] == "breadboard.png"
    assert hlbb["drawing_svg"]["name"] == "breadboard.svg"
    assert hlbb["wiring"]["name"] == "wiring.png"
    assert hlbb["montaz"]["name"] == "montaz.html"
    assert hlbb["circuit"]["name"] == "circuit.py"
    assert len(body["files"]) == 9
    # Without photos, the breadboard drawing is the cover.
    assert body["cover_source"] == {"kind": "file", "chosen": False,
                                    "file_id": hlbb["drawing"]["id"]}


def test_reloading_replaces_files_of_the_same_name(client):  # noqa: F811
    pid = new_project(client)
    client.post(f"/api/hub/projects/{pid}/hlbb", files=form(output_files()))
    again = client.post(
        f"/api/hub/projects/{pid}/hlbb",
        files=form([*output_files()[1:], ("assembly.json", assembly_json())]),
    ).json()
    report = {r["name"]: r["action"] for r in again["report"]}
    assert report["assembly.json"] == "same"
    assert report["breadboard.png"] == "replaced"
    names = [f["name"] for f in again["files"]]
    assert sorted(names) == sorted(set(names)), names
    assert len(again["files"]) == 9


def test_reloading_a_changed_assembly_keeps_one_source(client):  # noqa: F811
    pid = new_project(client)
    client.post(f"/api/hub/projects/{pid}/hlbb", files=form([("assembly.json", assembly_json())]))
    data = json.loads(assembly_json())
    data["hash"] = "something-else"
    data["steps"][0]["text"] += " (changed)"
    out = client.post(
        f"/api/hub/projects/{pid}/hlbb",
        files=form([("assembly.json", json.dumps(data).encode())]),
    ).json()
    assert {r["name"]: r["action"] for r in out["report"]}["assembly.json"] == "replaced"
    assert [f["name"] for f in out["files"]] == ["assembly.json"]


def test_load_zip_and_skip_unknown(client):  # noqa: F811
    pid = new_project(client)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in output_files():
            archive.writestr(name, data)
        archive.writestr("out/notes.docx", b"x")
    out = client.post(
        f"/api/hub/projects/{pid}/hlbb", files=form([("out.zip", buffer.getvalue())])
    ).json()
    report = {r["name"]: r for r in out["report"]}
    assert report["notes.docx"]["action"] == "skipped"
    assert report["assembly.json"]["action"] == "imported"
    assert len(out["files"]) == 9


def test_nothing_from_hlbb_is_refused(client):  # noqa: F811
    pid = new_project(client)
    out = client.post(f"/api/hub/projects/{pid}/hlbb", files=form([(".x", b"x")]))
    assert out.status_code == 409


def test_files_endpoint_accepts_new_kinds(client):  # noqa: F811
    pid = new_project(client)
    for kind in ("drawing", "circuit", "image"):
        out = client.post(
            f"/api/hub/projects/{pid}/files",
            files={"file": (f"x-{kind}.bin", b"x")}, data={"kind": kind},
        )
        assert out.status_code == 201, out.text
    out = client.post(f"/api/hub/projects/{pid}/files", files={"file": ("wiring.png", png())})
    assert out.json()["added"]["kind"] == "drawing"


# --- the cover -----------------------------------------------------------------------


def add_camera_photo(client, ref="Z14"):  # noqa: F811
    store = client.app.state.camera_photos
    store.put_image(ref, jpeg())
    store.put_meta(ref, json.dumps({"id": ref}).encode(), False)


def test_migration_9_adds_cover(tmp_path):
    from bom_agent.store.sqlite import SqliteStore

    store = SqliteStore(tmp_path / "hub.db")
    store.migrate()
    conn = sqlite3.connect(store.path)
    columns = [r[1] for r in conn.execute("PRAGMA table_info(project)")]
    assert "cover" in columns
    assert conn.execute("PRAGMA user_version").fetchone()[0] >= 9
    triggers = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'project'")]
    assert triggers == []  # the project table is not in the history


def test_no_cover_without_pictures(client):  # noqa: F811
    pid = new_project(client)
    got = client.get(f"/api/hub/projects/{pid}").json()
    assert got["cover_url"] is None and got["cover_source"] is None
    assert client.get(f"/api/hub/projects/{pid}/cover").status_code == 404
    listed = client.get("/api/hub/projects").json()["projects"][0]
    assert listed["cover_url"] is None and "hlbb" not in listed


def test_cover_fallback_order_and_choice(client):  # noqa: F811
    pid = new_project(client)
    client.post(f"/api/hub/projects/{pid}/hlbb", files=form(output_files()))
    add_camera_photo(client, "Z14")
    added = client.post(f"/api/hub/projects/{pid}/photos", json={"photo_ref": "Z14"}).json()
    # A camera photo comes before the drawing.
    assert added["cover_source"] == {"kind": "photo", "ref": "Z14", "chosen": False}
    drawing = added["hlbb"]["drawing"]["id"]
    chosen = client.put(f"/api/hub/projects/{pid}/cover", json={"cover": f"file:{drawing}"})
    assert chosen.status_code == 200, chosen.text
    body = chosen.json()
    assert body["cover"] == f"file:{drawing}"
    assert body["cover_source"]["chosen"] is True
    url = body["cover_url"]
    assert url.startswith(f"/api/hub/projects/{pid}/cover?size=thumb&v=")
    listed = next(p for p in client.get("/api/hub/projects").json()["projects"] if p["id"] == pid)
    assert listed["cover_url"] == url
    # Remove the choice: back to the camera photo, another cache-buster.
    cleared = client.delete(f"/api/hub/projects/{pid}/cover").json()
    assert cleared["cover"] is None and cleared["cover_source"]["kind"] == "photo"
    assert cleared["cover_url"] != url


def test_cover_refuses_bad_values(client):  # noqa: F811
    pid = new_project(client)
    other = new_project(client, "Other")
    file = client.post(f"/api/hub/projects/{other}/cover", files={"file": ("a.jpg", jpeg())})
    other_file = file.json()["cover_source"]["file_id"]
    assert client.put(f"/api/hub/projects/{pid}/cover",
                      json={"cover": f"file:{other_file}"}).status_code == 409
    assert client.put(f"/api/hub/projects/{pid}/cover", json={"cover": "x:1"}).status_code == 409
    assert client.put(f"/api/hub/projects/{pid}/cover",
                      json={"cover": "photo:../x"}).status_code == 409
    bad = client.post(f"/api/hub/projects/{pid}/cover", files={"file": ("a.jpg", b"nope")})
    assert bad.status_code == 409


def test_uploaded_cover_photo_and_its_removal(client):  # noqa: F811
    pid = new_project(client)
    out = client.post(f"/api/hub/projects/{pid}/cover", files={"file": ("phone.jpg", jpeg())})
    assert out.status_code == 201, out.text
    body = out.json()
    file_id = body["cover_source"]["file_id"]
    assert body["cover"] == f"file:{file_id}"
    assert next(f for f in body["files"] if f["id"] == file_id)["kind"] == "image"
    # Deleting the file clears the choice; nothing else is there.
    gone = client.delete(f"/api/hub/projects/files/{file_id}").json()
    assert gone["cover"] is None and gone["cover_url"] is None


def test_removing_the_cover_photo_falls_back(client):  # noqa: F811
    pid = new_project(client)
    add_camera_photo(client, "Z3")
    add_camera_photo(client, "Z4")
    client.post(f"/api/hub/projects/{pid}/photos", json={"photo_ref": "Z3"})
    out = client.post(f"/api/hub/projects/{pid}/photos", json={"photo_ref": "Z4"}).json()
    client.put(f"/api/hub/projects/{pid}/cover", json={"cover": "photo:Z4"})
    photo = next(p for p in out["photos"] if p["photo_ref"] == "Z4")
    after = client.delete(f"/api/hub/projects/photos/{photo['id']}").json()
    assert after["cover"] is None
    assert after["cover_source"] == {"kind": "photo", "ref": "Z3", "chosen": False}


def test_cover_endpoint_returns_jpeg(client):  # noqa: F811
    from PIL import Image

    pid = new_project(client)
    client.post(f"/api/hub/projects/{pid}/cover",
                files={"file": ("big.png", png(size=(1600, 1200)))})
    thumb = client.get(f"/api/hub/projects/{pid}/cover?size=thumb")
    assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"
    image = Image.open(io.BytesIO(thumb.content))
    assert image.format == "JPEG" and max(image.size) == 480
    full = client.get(f"/api/hub/projects/{pid}/cover?size=full")
    assert max(Image.open(io.BytesIO(full.content)).size) == 1600
    # A camera photo: the thumbnail is the camera copy's own.
    other = new_project(client, "Cam")
    add_camera_photo(client, "Z9")
    client.post(f"/api/hub/projects/{other}/photos", json={"photo_ref": "Z9"})
    cam = client.get(f"/api/hub/projects/{other}/cover?size=thumb")
    assert cam.status_code == 200 and cam.headers["content-type"] == "image/jpeg"


def test_chosen_svg_drawing_is_sent_as_svg(client):  # noqa: F811
    pid = new_project(client)
    out = client.post(
        f"/api/hub/projects/{pid}/hlbb",
        files=form([("breadboard.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")]),
    ).json()
    assert out["cover_url"] is None  # svg only: no fallback thumbnail
    svg = out["hlbb"]["drawing"]["id"]
    client.put(f"/api/hub/projects/{pid}/cover", json={"cover": f"file:{svg}"})
    got = client.get(f"/api/hub/projects/{pid}/cover?size=full")
    assert got.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in got.headers["content-security-policy"]


def test_reloaded_drawing_keeps_the_cover(client):  # noqa: F811
    pid = new_project(client)
    first = client.post(f"/api/hub/projects/{pid}/hlbb", files=form(output_files())).json()
    drawing = first["hlbb"]["drawing"]["id"]
    client.put(f"/api/hub/projects/{pid}/cover", json={"cover": f"file:{drawing}"})
    again = client.post(f"/api/hub/projects/{pid}/hlbb",
                        files=form([("breadboard.png", png("yellow"))])).json()
    new_id = again["hlbb"]["drawing"]["id"]
    assert new_id != drawing and again["cover"] == f"file:{new_id}"


def test_repo_projects_keep_hlbb_files_on_the_hub(client):  # noqa: F811
    from bom_agent.web_projects import hub_only

    assert hub_only({"kind": "drawing", "name": "wiring.png"})
    assert hub_only({"kind": "other", "name": "montaz.html"})
    assert hub_only({"kind": "image", "name": "x.jpg"})
    assert not hub_only({"kind": "other", "name": "notes.txt"})
    assert not hub_only({"kind": "pcb", "name": "board.kicad_pcb"})


def test_pcb_assembly_map_is_recognised():
    """`hlbb mapa` writes `montaz-<board>.html` for a finished PCB: the card
    offers it as the assembly map; `montaz[-N].html` stays the breadboard page."""
    from bom_agent.hlbb_import import classify, is_hlbb_file, view

    assert classify("montaz-rx-nano-v1.2.html") == "other"
    files = [
        {"id": 1, "name": "montaz.html", "kind": "other"},
        {"id": 2, "name": "montaz-2.html", "kind": "other"},
        {"id": 3, "name": "montaz-rx-nano-v1.2.html", "kind": "other"},
        {"id": 4, "name": "notes.html", "kind": "other"},
    ]
    assert is_hlbb_file(files[2]) and not is_hlbb_file(files[3])
    card = view(files)
    assert card["map"]["name"] == "montaz-rx-nano-v1.2.html"
    assert card["montaz"]["name"] == "montaz.html"
    assert view(files[:2])["map"] is None
