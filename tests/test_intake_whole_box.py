"""P8.11: a photo of a whole box with compartments, cut per compartment
(docs/zdjecie-pudelka-hub2.md). Synthetic photos only; the model is
tests/fake_anthropic.py."""

from __future__ import annotations

import colorsys
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from bom_agent import assistant_api, box_layout, mcp_server
from bom_agent.box_layout import Cell
from bom_agent.instructions import base_text
from bom_agent.intake import whole_box as wb
from bom_agent.jobs import JobBoard
from bom_agent.store.sqlite import SqliteStore
from tests import fake_anthropic as fa
from tests.test_chat_jobs import rig

ROWS, COLS = 3, 5
BOX_W, BOX_H = 1000, 600
WALL = 14
PALETTE = [tuple(round(255 * v) for v in colorsys.hsv_to_rgb(i / 15, 1.0, 1.0 if i % 2 else 0.7))
           for i in range(15)]


# --- synthetic photos ----------------------------------------------------------------


def box_image(cells: list[Cell]) -> Image.Image:
    """A top view of the box: black walls, each compartment its own colour."""
    img = Image.new("RGB", (BOX_W, BOX_H), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i, cell in enumerate(cells):
        x0, y0 = cell.c * BOX_W / COLS + WALL, cell.r * BOX_H / ROWS + WALL
        x1, y1 = (cell.c + cell.w) * BOX_W / COLS - WALL, (cell.r + cell.h) * BOX_H / ROWS - WALL
        draw.rectangle((x0, y0, x1, y1), fill=PALETTE[i])
    return img


def inverse3(m: list[list[float]]) -> list[list[float]]:
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def photo_of(box: Image.Image) -> tuple[Image.Image, list[list[float]]]:
    """The box on a grey table, rotated and seen in perspective, and where its
    corners landed (fractions). Built from a hand-picked output→box matrix,
    independent of the code under test; corners from its inverse."""
    size = (1600, 1200)
    ang = 0.2  # ~11.5° of rotation
    import math

    cos, sin = math.cos(ang), math.sin(ang)
    # photo pixel -> box pixel: rotation, offset and a little perspective
    m = [[cos * 1.1, sin * 1.1, -380.0], [-sin * 1.1, cos * 1.1, -120.0], [0.00012, -0.00008, 1.0]]
    data = tuple(v / m[2][2] for row in m for v in row)[:8]
    table = Image.new("RGB", size, (128, 128, 128))
    warped = box.transform(size, Image.PERSPECTIVE, data, Image.BICUBIC, fillcolor=(128, 128, 128))
    mask = Image.new("L", box.size, 255).transform(size, Image.PERSPECTIVE, data, Image.NEAREST)
    table.paste(warped, (0, 0), mask)
    inv = inverse3(m)
    corners = []
    for bx, by in ((0, 0), (BOX_W, 0), (BOX_W, BOX_H), (0, BOX_H)):
        x, y, w = (inv[r][0] * bx + inv[r][1] * by + inv[r][2] for r in range(3))
        corners.append([x / w / size[0], y / w / size[1]])
    return table, corners


def jpeg_bytes(img: Image.Image, *, exif_rotate: bool = False) -> bytes:
    """`exif_rotate`: store the photo on its side with Orientation=6, like a phone."""
    buf = io.BytesIO()
    if exif_rotate:
        exif = Image.Exif()
        exif[0x0112] = 6
        img.transpose(Image.Transpose.ROTATE_90).save(buf, "JPEG", quality=92, exif=exif)
    else:
        img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def centre_colour(img: Image.Image) -> tuple[int, int, int]:
    w, h = img.size
    patch = img.convert("RGB").crop((w * 0.35, h * 0.35, w * 0.65, h * 0.65)).resize((1, 1), Image.BOX)
    return patch.getpixel((0, 0))


def nearest(colour: tuple[int, int, int]) -> int:
    return min(range(len(PALETTE)), key=lambda i: sum((a - b) ** 2 for a, b in zip(PALETTE[i], colour)))


def full_grid() -> list[Cell]:
    return [Cell(r, c) for r in range(ROWS) for c in range(COLS)]


# --- geometry ---------------------------------------------------------------------------


def test_each_crop_of_a_rotated_skewed_box_holds_its_own_compartment(tmp_path):
    cells = full_grid()
    photo, corners = photo_of(box_image(cells))
    path = tmp_path / "box.jpg"
    path.write_bytes(jpeg_bytes(photo, exif_rotate=True))
    image = wb.open_upright(path)
    assert image.size == photo.size  # the EXIF rotation is undone first
    q = wb.check_corners(corners)
    for i, cell in enumerate(cells):
        crop = wb.cut(image, q, ROWS, COLS, cell)
        assert nearest(centre_colour(crop)) == i, f"compartment {cell.number(COLS)}"
        # a compartment's crop is roughly its own shape (5 columns x 3 rows of a 1000x600 box)
        assert 0.6 < crop.width / crop.height < 1.7


def test_a_merged_compartment_is_one_crop(tmp_path):
    rows, cols, cells = box_layout.parse(ROWS, COLS, [
        {"r": 0, "c": 0, "h": 1, "w": 2}, *({"r": 0, "c": c} for c in range(2, 5)),
        *({"r": r, "c": c} for r in (1, 2) for c in range(5))])
    photo, corners = photo_of(box_image(cells))
    q = wb.check_corners(corners)
    crop = wb.cut(photo, q, rows, cols, cells[0])
    assert nearest(centre_colour(crop)) == 0
    assert crop.width > 1.6 * crop.height  # two square columns wide, one row high
    for i, cell in enumerate(cells):
        assert nearest(centre_colour(wb.cut(photo, q, rows, cols, cell))) == i


def test_corners_must_be_four_clockwise_points_in_the_frame():
    good = [[0.1, 0.1], [0.9, 0.12], [0.88, 0.9], [0.12, 0.85]]
    assert wb.check_corners(good)
    for bad, word in (
        ([[0.1, 0.1], [0.12, 0.85], [0.88, 0.9], [0.9, 0.12]], "zamienione"),  # anticlockwise
        ([[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]], "zamienione"),  # crossed
        ([[0.1, 0.1], [1.3, 0.1], [0.9, 0.9], [0.1, 0.9]], "poza"),
        ([[0.5, 0.5], [0.52, 0.5], [0.52, 0.52], [0.5, 0.52]], "za małe"),
        ([[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]], "cztery"),
    ):
        with pytest.raises(wb.WholeBoxError, match=word):
            wb.check_corners(bad)
    # the address form round-trips
    assert wb.parse_q(wb.q_param(wb.check_corners(good))) == wb.check_corners(good)
    assert wb.parse_g(wb.g_param(3, 5, Cell(1, 2, 2, 1))) == (3, 5, Cell(1, 2, 2, 1))
    with pytest.raises(wb.WholeBoxError):
        wb.parse_g("3,5,2,0,2,1")  # out of the grid


# --- the hub ----------------------------------------------------------------------------


async def make_box(store: SqliteStore, name: str = "M77 TEST PUDEŁKO", rows: int = ROWS, cols: int = COLS):
    box, numbers = await box_layout.apply(store, box_id=None, parent_id=None, name=name, rows=rows,
                                          cols=cols, cells=None, occupied=set())
    return box, numbers


def upload(r, content: bytes, **data) -> dict:
    out = r.c.post("/api/intake/photo", files={"photo": ("box.jpg", content, "image/jpeg")}, data=data)
    assert out.status_code == 201, out.text
    return out.json()


def wire(r, monkeypatch) -> None:
    st = r.c.app.state
    settings = SimpleNamespace(
        inventory_store="sqlite", hub_db_path=r.store.path, intake_only_requested=False,
        intake_photo_url=lambda item_id, version="": f"http://hub/api/intake/{item_id}/photo?v={version}")
    monkeypatch.setattr(mcp_server, "get_settings", lambda: settings)
    monkeypatch.setattr(mcp_server, "get_store", lambda: SqliteStore(r.store.path, actor="agent"))
    monkeypatch.setattr(mcp_server, "get_queue", lambda: st.queue)
    monkeypatch.setattr(mcp_server, "get_proposals", lambda: st.proposals)
    monkeypatch.setattr(mcp_server, "get_jobs", lambda: JobBoard(r.store.path))
    monkeypatch.setattr(mcp_server, "_rating_profile", lambda: "")


def image_of(response) -> Image.Image:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/jpeg"
    return Image.open(io.BytesIO(response.content))


async def test_upload_as_whole_box_then_adjust_preview_and_clear(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        box, numbers = await make_box(r.store)
        cells = full_grid()
        photo, corners = photo_of(box_image(cells))
        item = upload(r, jpeg_bytes(photo), whole_box=str(box.id))
        assert "whole_box_error" not in item
        assert item["location_hint"] == "M77" and item["whole_box"]["corners_set"] is False

        state = r.c.get(f"/api/intake/{item['id']}/box").json()
        assert state["active"] and state["box"]["code"] == "M77" and (state["rows"], state["cols"]) == (3, 5)
        assert state["corners"] == [list(p) for p in wb.DEFAULT_CORNERS] and not state["corners_set"]
        assert [c["code"] for c in state["cells"]][:3] == ["M77/01", "M77/02", "M77/03"]
        assert state["cells"][6]["location_id"] == numbers[7] and state["locked"] == ""

        put = r.c.put(f"/api/intake/{item['id']}/box", json={"box": "M77", "corners": corners})
        assert put.status_code == 200, put.text
        state = put.json()
        assert state["corners_set"] and len(state["cells"]) == 15
        for i, cell in enumerate(state["cells"]):
            assert nearest(centre_colour(image_of(r.c.get(cell["crop_url"])))) == i
        small = image_of(r.c.get(state["cells"][0]["crop_url"] + "&w=160"))
        assert max(small.size) <= 160
        assert r.c.get(state["cells"][0]["crop_url"] + "&w=333").status_code == 400
        sheet = image_of(r.c.get(state["sheet_url"]))
        assert abs(sheet.width / sheet.height - BOX_W / BOX_H) < 0.25
        # the listing carries the badge
        listed = next(i for i in r.c.get("/api/intake").json()["items"] if i["id"] == item["id"])
        assert listed["whole_box"] == {"box_id": box.id, "box_code": "M77", "corners_set": True}
        # same box again without corners keeps them
        assert r.c.put(f"/api/intake/{item['id']}/box", json={"box": box.id}).json()["corners_set"]

        # while recognition is requested and nothing came back, the mode is locked
        assert r.c.post(f"/api/intake/{item['id']}/recognize").status_code == 200
        assert "wycofaj" in r.c.get(f"/api/intake/{item['id']}/box").json()["locked"]
        assert r.c.put(f"/api/intake/{item['id']}/box", json={"box": box.id}).status_code == 409
        assert r.c.delete(f"/api/intake/{item['id']}/box").status_code == 409
        r.c.post(f"/api/intake/{item['id']}/recognize", params={"wanted": "false"})
        assert r.c.delete(f"/api/intake/{item['id']}/box").json() == {"active": False}
        assert r.c.get(f"/api/intake/{item['id']}/box").json()["active"] is False


async def test_a_box_without_a_grid_is_refused_with_a_reason(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        plain, _ = await make_box(r.store, "M78 BEZ SIATKI", rows=1, cols=1)
        item = upload(r, jpeg_bytes(Image.new("RGB", (400, 300), (90, 90, 90))), whole_box=str(plain.id))
        assert "siatki" in item["whole_box_error"] and item["whole_box"] is None
        out = r.c.put(f"/api/intake/{item['id']}/box", json={"box": plain.id})
        assert out.status_code == 409 and "siatki" in out.json()["detail"]
        bad = r.c.put(f"/api/intake/{item['id']}/box", json={"box": "M78", "corners": [[0, 0], [0, 1], [1, 1], [1, 0]]})
        assert bad.status_code == 409
        # a box that loses its grid later: the mode goes quiet with a reason, nothing breaks
        box, _ = await make_box(r.store)
        assert r.c.put(f"/api/intake/{item['id']}/box", json={"box": box.id}).status_code == 200
        await r.store.set_location_layout(box.id, "")
        state = r.c.get(f"/api/intake/{item['id']}/box").json()
        assert not state["active"] and "siatki" in state["problem"]


async def test_recognition_through_the_api_engine_one_call_one_card_per_compartment(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        box, numbers = await make_box(r.store)
        photo, corners = photo_of(box_image(full_grid()))
        item = upload(r, jpeg_bytes(photo), whole_box=str(box.id))
        iid = item["id"]
        assert r.c.put(f"/api/intake/{iid}/box", json={"box": box.id, "corners": corners}).status_code == 200
        # the person's quantity is about one thing, never about a whole box
        r.c.post(f"/api/intake/{iid}/qty", data={"qty": "5"})
        r.c.post(f"/api/intake/{iid}/recognize")
        category = (await r.store.list_categories())[0].name
        parts = [
            {"name": "Zworki testowe P811", "cell": 1, "bucket": "sporo", "category": category,
             "location": "Gdzieś", "crop": "0,0,0.5,0.5", "force_new": True},
            {"name": "Mieszanka P811", "cell": 7, "amount": 20, "category": category, "needs_review": True,
             "note": "mieszane: rezystory THT, diody", "force_new": True},
            {"name": "Zworki testowe P811", "cell": 12, "amount": 3, "category": category, "force_new": True},
        ]
        seen: dict = {}

        def script(kwargs, index):
            if index == 0:
                return fa.reply(fa.tool("take_jobs", {"kind": "recognize", "limit": 5}))
            if index == 1:
                seen["take"] = kwargs["messages"][-1]["content"][0]["content"]
                return fa.reply(fa.tool("intake_zoom", {"item_id": iid, "cell": 7}))
            if index == 2:
                seen["zoom"] = kwargs["messages"][-1]["content"][0]["content"]
                return fa.reply(fa.tool("intake_propose", {"item_id": iid, "parts": parts}))
            if index == 3:
                seen["propose"] = kwargs["messages"][-1]["content"][0]["content"]
                job = JobBoard(r.store.path).recent()[0]["id"]
                return fa.reply(fa.tool("finish_job", {"job_id": job, "note": "3 karty, 1 niepewna"}))
            return fa.reply("3 karty, 1 niepewna")

        fake = fa.FakeAnthropic(script)
        import anthropic

        monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda api_key: fake)
        out = await assistant_api.run("sk-ant-fake", "recognize", 5)
        assert out["ok"], out

        # what the model was shown: the rules, the whole photo and one labelled crop per compartment
        texts = " ".join(b["text"] for b in seen["take"] if b["type"] == "text")
        assert "CAŁE PUDEŁKO M77 (3×5, 15 przegródek)" in texts
        assert "JEDNO wywołanie intake_propose" in texts and "NIEPUSTĄ" in texts and "Pusta przegródka = brak wpisu" in texts
        assert "cell=7, miejsce M77/07" in texts and "cell=15, miejsce M77/15" in texts
        assert "ILOŚĆ podana przez użytkownika" not in texts
        assert sum(b["type"] == "image" for b in seen["take"]) == 16
        assert [b["type"] for b in seen["zoom"]] == ["text", "image"] and "M77/07" in seen["zoom"][0]["text"]
        assert "Zapisane jako propozycje (3)" in seen["propose"][0]["text"]
        assert [c for c in fake.calls if c["messages"][-1]["role"] == "user"]  # every call went through the fake

        cards = r.c.get("/api/proposals", params={"item_id": iid}).json()["proposals"]
        by_cell = {c["payload"]["cell"]: c for c in cards}
        assert sorted(by_cell) == [1, 7, 12]
        for n, card in by_cell.items():
            assert card["payload"]["location"] == f"M77/{n:02d}" == card["location"]
            assert card["payload"]["instock_unknown"] is True and "crop" not in card["payload"]
            assert card["photo_url"].startswith(f"/api/intake/{iid}/box/crop?g=3,5,")
            assert card["payload"]["cell_photo"] == card["photo_url"]
        assert by_cell[7]["payload"]["needs_review"] and by_cell[7]["payload"]["amount"] == 20
        assert nearest(centre_colour(image_of(r.c.get(by_cell[12]["photo_url"])))) == 11

        # a repeated call doubles nothing (same name in two compartments stays two cards)
        again = await mcp_server.intake_propose(iid, parts)
        assert "Nic nowego" in again
        # the server refuses a part without its compartment, an unknown one or a repeated one
        for wrong, word in (([{"name": "X", "category": category}], "nie ma `cell`"),
                            ([{"name": "X", "cell": 16, "category": category}], "Przegródki 16 nie ma"),
                            ([{"name": "X", "cell": 2}, {"name": "Y", "cell": 2}], "dwie karty")):
            assert word in await mcp_server.intake_propose(iid, wrong)

        # approval: the stock lies in the compartment; the compartment crop is the main photo
        approved = r.c.post(f"/api/proposals/{by_cell[7]['id']}/approve")
        assert approved.status_code == 200, approved.text
        part_ref = next(ref for ref in approved.json()["created"] if "part/" in ref)
        part = await r.store.get_part(int(part_ref.rsplit("/", 1)[1]))
        assert [e.location.id for e in part.stock] == [numbers[7]]
        assert "/box/crop?g=3,5,1,1,1,1" in (part.main_photo.url or "")
        assert any("/photo?v=" in (m.url or "") for m in part.media)  # the uncut photo too


async def test_without_the_grid_the_photo_is_ordinary_for_the_assistant(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        box, _ = await make_box(r.store)
        item = upload(r, jpeg_bytes(Image.new("RGB", (600, 400), (40, 40, 40))), whole_box=str(box.id))
        await r.store.set_location_layout(box.id, "")
        blocks = await mcp_server.intake_pending(limit=5)
        text = "\n".join(b for b in blocks if isinstance(b, str))
        assert "UWAGA: zdjęcie oznaczone jako całe pudełko" in text and "CAŁE PUDEŁKO" not in text
        assert sum(not isinstance(b, str) for b in blocks) == 1
        out = await mcp_server.intake_propose(item["id"], [{"name": "Coś", "cell": 3, "force_new": True}])
        assert "Zapisane jako propozycje (1)" in out  # an ordinary item: `cell` means nothing


def test_instructions_say_one_call_and_skip_empty_compartments():
    text = base_text()
    assert "Version: 2026-11-27.3" in text
    for needle in ("ONE `intake_propose` call for the whole box", "NON-EMPTY compartment",
                   "empty compartment gets no entry", "`cell` = the compartment number",
                   "Leave out heights, exact counts", "`intake_zoom(item_id, cell=N)`"):
        assert needle in text, needle
    desktop = (Path(__file__).parents[1] / "scripts" / "recognize_requested.md").read_text(encoding="utf-8")
    assert "Zdjęcie całego pudełka" in desktop and "niepustą" in desktop
    sig = json.dumps(assistant_api.tools("recognize")[0], default=str)
    assert '"cell"' in sig  # intake_zoom takes the compartment; both engines keep their tool lists
