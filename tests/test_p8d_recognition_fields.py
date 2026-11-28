"""P8D.1: recognition always fills package and mounting and keeps the datasheet
link; P8D.2: the queue header has one line per box, not one per compartment."""

from __future__ import annotations

import io

from PIL import Image

from bom_agent import mcp_server
from bom_agent.instructions import base_text, base_version
from tests.test_chat_jobs import rig
from tests.test_intake_whole_box import make_box, upload, wire

DATASHEET = "https://www.ti.com/lit/ds/symlink/iso1540.pdf"


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (90, 90, 90)).save(buf, "JPEG")
    return buf.getvalue()


# --- P8D.1 ---------------------------------------------------------------------------


def test_instructions_demand_package_mount_and_datasheet():
    text = base_text()
    for needle in (
        "ALWAYS fill `package`",
        "`mount`",
        "obudowa z karty katalogowej, nie ze zdjęcia",
        "`datasheet_url`",
    ):
        assert needle in text, needle
    assert base_version() == "2026-11-27.3"
    doc = next(t for t in mcp_server.mcp._tool_manager.list_tools() if t.name == "intake_propose").description
    assert "`package`" in doc and "`datasheet_url`" in doc and "obudowa z karty katalogowej" in doc


async def test_package_mount_and_datasheet_reach_the_new_part_on_approve(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        item = upload(r, jpeg())
        out = await mcp_server.intake_propose(
            item["id"],
            [{"name": "ISO1540DWR", "mpn": "ISO1540DWR", "category": "Układy scalone", "force_new": True,
              "package": "SOIC-16 wide", "mount": "smd", "datasheet_url": DATASHEET,
              "note": "obudowa z karty katalogowej, nie ze zdjęcia"}],
        )
        assert "Zapisane jako propozycje (1)" in out, out
        (proposal,) = await r.c.app.state.proposals.list(item_id=item["id"])
        assert proposal.payload["package"] == "SOIC-16 wide" and proposal.payload["datasheet_url"] == DATASHEET
        approved = r.c.post(f"/api/proposals/{proposal.id}/approve")
        assert approved.status_code == 200, approved.text
        ref = next(x for x in approved.json()["created"] if "part/" in x)
        part = await r.store.get_part(int(ref.rsplit("/", 1)[1]))
        assert part.package == "SOIC-16 wide" and part.mount == "SMD"
        sheets = [m for m in part.media if m.kind.value == "datasheet"]
        assert sheets and DATASHEET in (sheets[0].source_url or sheets[0].url or ""), part.media


async def test_proposal_without_the_new_fields_commits_unchanged(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        item = upload(r, jpeg())
        await mcp_server.intake_propose(
            item["id"], [{"name": "Coś starego", "category": "Układy scalone", "force_new": True}]
        )
        (proposal,) = await r.c.app.state.proposals.list(item_id=item["id"])
        assert "datasheet_url" not in proposal.payload and "package" not in proposal.payload
        approved = r.c.post(f"/api/proposals/{proposal.id}/approve")
        assert approved.status_code == 200, approved.text
        ref = next(x for x in approved.json()["created"] if "part/" in x)
        part = await r.store.get_part(int(ref.rsplit("/", 1)[1]))
        assert not part.package and not part.mount


async def test_a_non_web_datasheet_value_is_dropped(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        wire(r, monkeypatch)
        item = upload(r, jpeg())
        await mcp_server.intake_propose(
            item["id"],
            [{"name": "Coś", "category": "Układy scalone", "force_new": True, "datasheet_url": "w notatce"}],
        )
        (proposal,) = await r.c.app.state.proposals.list(item_id=item["id"])
        assert "datasheet_url" not in proposal.payload


# --- P8D.2 ---------------------------------------------------------------------------


async def test_box_header_is_one_line_per_box_with_free_compartments(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        box, numbers = await make_box(r.store, rows=3, cols=5)
        other, _ = await make_box(r.store, name="M78 DRUGIE")
        header = await mcp_server._boxes_header(r.store)
        lines = [ln for ln in header.splitlines() if ln.startswith("- ")]
        mine = [ln for ln in lines if ln.startswith("- M77") or ln.startswith("- M78")]
        assert len(mine) == 2
        assert "M77 TEST PUDEŁKO" in mine[0] and "15 przegródek, wolnych 15" in mine[0]
        # no line per compartment
        assert not any("→ 01" in ln or "→ 15" in ln for ln in lines)
        # what the assistant relies on: the box_hint rule, and where to look inside a box
        assert "box_hint" in header and "inventory_digest" in header
        assert "pełne" in header  # the word is explained for the assistant


async def test_header_marks_a_full_box(tmp_path, monkeypatch):
    async with rig(tmp_path, monkeypatch) as r:
        box, _ = await make_box(r.store)
        await r.store.set_location_full(box.id, True)
        header = await mcp_server._boxes_header(r.store)
        line = next(ln for ln in header.splitlines() if ln.startswith("- M77"))
        assert line.endswith("— pełne") and "wolnych" not in line
