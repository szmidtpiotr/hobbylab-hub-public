"""Zdjęcie z kamer Kadru (stanowisko na .170) — ADR-025."""

import pytest
from fastapi.testclient import TestClient

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import IntakeQueue
from bom_agent.kadr_client import KadrClient, KadrError
from bom_agent.partdb_client import PartDbStatus
from bom_agent.web import create_app

JPEG = b"\xff\xd8\xff\xe0" + b"klatka" * 10
LISTING = {
    "active": "stol",
    "cameras": [
        {"id": "stol", "name": "Stół (Insta360)", "connected": True, "dev": "/dev/x"},
        {"id": "mikroskop", "name": "Mikroskop", "connected": False},
    ],
}


class Resp:
    def __init__(self, data=None, content=b""):
        self._data, self.content = data, content

    def json(self):
        return self._data


class RecordingKadr(KadrClient):
    """Prawdziwa logika `KadrClient`, udawana sieć."""

    def __init__(self, listing=LISTING):
        super().__init__("http://kadr.test")
        self.listing = listing
        self.calls = []

    async def _call(self, method, path, *, params=None, timeout=None):
        self.calls.append((method, path, params))
        if path == "/cameras":
            return Resp(self.listing)
        if path == "/snapshot.jpg":
            return Resp(content=JPEG)
        return Resp({})


@pytest.mark.asyncio
async def test_shot_from_active_camera_does_not_switch():
    kadr = RecordingKadr()
    assert await kadr.shot("stol") == JPEG
    assert [c[1] for c in kadr.calls] == ["/cameras", "/snapshot.jpg"]
    assert kadr.calls[1][2]["grid"] == 0


@pytest.mark.asyncio
async def test_shot_from_other_camera_switches_and_restores():
    listing = {
        "active": "stol",
        "cameras": [
            {"id": "stol", "connected": True},
            {"id": "mikroskop", "connected": True},
        ],
    }
    kadr = RecordingKadr(listing)
    await kadr.shot("mikroskop")
    assert kadr.calls[1] == ("POST", "/camera", {"name": "mikroskop"})
    assert kadr.calls[2][1] == "/snapshot.jpg" and kadr.calls[2][2]["settle"] == 2
    assert kadr.calls[3] == ("POST", "/camera", {"name": "stol"})


@pytest.mark.asyncio
async def test_shot_refuses_disconnected_or_unknown_camera():
    kadr = RecordingKadr()
    with pytest.raises(KadrError, match="nie jest podłączona"):
        await kadr.shot("mikroskop")
    with pytest.raises(KadrError, match="nie zna"):
        await kadr.shot("nie-ma")


class StubPartDb:
    async def ping(self) -> PartDbStatus:
        return PartDbStatus(reachable=True, authorized=True, total_parts=1)

    async def aclose(self) -> None:  # pragma: no cover
        pass


def make_client(tmp_path, kadr):
    db = Database(tmp_path / "bom.db")
    db.migrate()
    app = create_app(
        load_settings({"PARTDB_API_TOKEN": "tcp_test"}),
        client=StubPartDb(),
        queue=IntakeQueue(db, tmp_path / "p"),
        kadr=kadr,
    )
    return TestClient(app)


def test_cameras_route_lists_cameras(tmp_path):
    with make_client(tmp_path, RecordingKadr()) as client:
        data = client.get("/api/kadr/cameras").json()
    assert data["available"] is True
    assert data["cameras"][0] == {
        "id": "stol",
        "name": "Stół (Insta360)",
        "connected": True,
    }


def test_cameras_route_without_kadr_is_not_an_error(tmp_path):
    with make_client(tmp_path, KadrClient("")) as client:
        response = client.get("/api/kadr/cameras")
    assert response.status_code == 200
    assert response.json()["available"] is False


def test_shot_route_returns_jpeg(tmp_path):
    with make_client(tmp_path, RecordingKadr()) as client:
        response = client.post("/api/kadr/shot?camera=stol")
        assert response.status_code == 200
        assert response.content == JPEG
        assert client.post("/api/kadr/shot?camera=mikroskop").status_code == 503


def real_jpeg(w=400, h=200):
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (w, h), "red").save(out, "JPEG")
    return out.getvalue()


def test_crop_fraction_cuts_the_visible_part():
    import io

    from PIL import Image

    from bom_agent.intake.images import crop_fraction

    data = crop_fraction(real_jpeg(), 0.25, 0.5, 0.75, 1.0)
    assert Image.open(io.BytesIO(data)).size == (200, 100)
    whole = real_jpeg()
    assert crop_fraction(whole, 0, 0, 1, 1) == whole
    with pytest.raises(ValueError):
        crop_fraction(whole, 0.5, 0.5, 0.505, 0.9)


@pytest.mark.asyncio
async def test_open_switches_and_close_restores():
    listing = {
        "active": "stol",
        "cameras": [
            {"id": "stol", "connected": True},
            {"id": "mikroskop", "connected": True},
        ],
    }
    kadr = RecordingKadr(listing)
    assert await kadr.open("mikroskop") == "stol"
    assert ("POST", "/camera", {"name": "mikroskop"}) in kadr.calls
    listing["active"] = "mikroskop"
    await kadr.close("stol")
    assert kadr.calls[-1] == ("POST", "/camera", {"name": "stol"})


def test_shot_route_crops(tmp_path):
    import io

    from PIL import Image

    kadr = RecordingKadr()
    frame = real_jpeg()

    async def shot(camera):
        return frame

    kadr.shot = shot
    with make_client(tmp_path, kadr) as client:
        r = client.post("/api/kadr/shot?camera=stol&x0=0&y0=0&x1=0.5&y1=0.5")
        assert Image.open(io.BytesIO(r.content)).size == (200, 100)
        assert client.get("/api/kadr/frame.jpg").content == JPEG
