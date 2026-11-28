"""Label printer driver: PNG from the hub → Brother QL over USB (spec 2026-11-18)."""

import io
import json
import urllib.error
import urllib.request

import pytest
from PIL import Image

from hobbylab_bench import discover
from hobbylab_bench.drivers import registry
from hobbylab_bench.drivers.printer import PrinterDriver


def png(w: int, h: int) -> bytes:
    out = io.BytesIO()
    Image.new("1", (w, h), 1).save(out, format="PNG")
    return out.getvalue()


class FakePrinter:
    def __init__(self, present=True, media="29"):
        self.present = present
        self.loaded = media
        self.jobs = []

    def media(self, device):
        return self.loaded

    def find(self):
        return "/dev/usb/lp5" if self.present else ""

    def rasterize(self, image, label, model, rotate=90, check_media=True):
        self.jobs.append((image.size, label, model, rotate) + (() if check_media else ("any",)))
        return b"RASTER"

    def send(self, raster, device):
        self.jobs.append((raster, device))
        return {"did_print": True}


@pytest.fixture
def drv():
    fake = FakePrinter()
    d = PrinterDriver(backend=fake)
    d.start(["usb:04f9:2042"])
    yield d, fake
    d.stop()


def call(d, method, path, body=None):
    req = urllib.request.Request(d.base_url + path, data=body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_registry_has_printer():
    assert registry()["printer"] is PrinterDriver


def test_landscape_29mm_label_is_rasterized_and_sent(drv):
    d, fake = drv
    status, out = call(d, "POST", "/print?label=29", png(600, 306))
    assert status == 200 and out["ok"]
    assert fake.jobs[0] == ((600, 306), "29", "QL-700", 90)
    assert fake.jobs[1] == (b"RASTER", "/dev/usb/lp5")


def test_image_that_does_not_fit_the_tape_is_400(drv):
    d, fake = drv
    status, out = call(d, "POST", "/print?label=29", png(600, 200))
    assert status == 400 and "306" in out["error"]
    assert fake.jobs == []


def test_wrong_roll_is_409_and_nothing_printed(drv):
    d, fake = drv
    fake.loaded = "29"
    status, out = call(d, "POST", "/print?label=62", png(696, 350))
    assert status == 409 and out["media"] == "29"
    assert "29 mm" in out["error"] and "62 mm" in out["error"]
    assert fake.jobs == []


def test_strip_needs_the_split_12mm_roll(drv):
    d, fake = drv
    fake.loaded = "29"
    status, out = call(d, "POST", "/print?label=29&media=any", png(600, 306))
    assert status == 409 and "12 mm" in out["error"] and fake.jobs == []


def test_unknown_roll_does_not_block_printing(drv):
    d, fake = drv
    fake.loaded = ""  # status could not be read
    assert call(d, "POST", "/print?label=29", png(600, 306))[0] == 200


def test_unknown_tape_is_400(drv):
    d, _ = drv
    assert call(d, "POST", "/print?label=40", png(600, 306))[0] == 400


def test_no_printer_is_503():
    fake = FakePrinter(present=False)
    d = PrinterDriver(backend=fake)
    d.start([])
    try:
        status, out = call(d, "POST", "/print?label=29", png(600, 306))
        assert status == 503 and "drukark" in out["error"].lower()
    finally:
        d.stop()


def test_status_reports_device(drv):
    d, _ = drv
    status, out = call(d, "GET", "/api/status")
    assert status == 200 and out["ok"] and out["device"] == "/dev/usb/lp5" and out["model"] == "QL-700"
    assert out["media"] == "29"


def test_discover_lists_brother_printer(tmp_path, monkeypatch):
    dev = tmp_path / "1-3"
    dev.mkdir()
    (dev / "idVendor").write_text("04f9\n")
    (dev / "idProduct").write_text("2042\n")
    (dev / "product").write_text("QL-700\n")
    monkeypatch.setattr(discover, "USB_DEVICES", str(tmp_path / "*"))
    found = [d for d in discover.devices() if d["kind"] == "printer"]
    assert found == [{"path": "usb:04f9:2042", "kind": "printer", "name": "Brother QL-700", "suggest": "printer"}]


def raster_lines(raster: bytes, line_bytes: int = 90) -> int:
    """Uncompressed raster lines in a brother_ql job (`g 0x00 <len>` + data)."""
    n = i = 0
    head = b"g\x00" + bytes([line_bytes])
    while (i := raster.find(head, i)) != -1:
        n += 1
        i += 3 + line_bytes
    return n


@pytest.mark.parametrize("template,label", [("bag", "29")])
def test_real_conversion_keeps_size_and_prints_along_the_tape(template, label):
    """The hub's landscape image must come out at full size: one raster line per
    pixel of its length (no shrinking to the tape width)."""
    pytest.importorskip("brother_ql")
    from bom_agent.labels import LabelFields, render_png

    fields = LabelFields("499", "Bezpieczniki", "PTC 60V 1,10A (XF110)", ("60 V",), "M07/03", "", "P36")
    image = Image.open(io.BytesIO(render_png(template, fields, "https://hobbylab.example.com/hub")))
    raster = __import__("hobbylab_bench.drivers.printer", fromlist=["UsbBrother"]).UsbBrother().rasterize(image, label, "QL-700", rotate=90)
    assert raster_lines(raster) == image.width


def test_image_as_wide_as_the_tape_prints_unturned(drv):
    d, fake = drv
    fake.loaded = "62"
    status, _ = call(d, "POST", "/print?label=62", png(696, 350))
    assert status == 200 and fake.jobs[0] == ((696, 350), "62", "QL-700", 0)


def test_real_conversion_of_an_across_label_keeps_its_length():
    pytest.importorskip("brother_ql")
    from bom_agent.labels import LabelFields, render_png

    fields = LabelFields("499", "Bezpieczniki", "PTC 60V 1,10A (XF110)", ("60 V",), "M07/03", "", "P36")
    image = Image.open(io.BytesIO(render_png("large", fields, "https://hobbylab.example.com/hub")))
    from hobbylab_bench.drivers.printer import UsbBrother

    assert raster_lines(UsbBrother().rasterize(image, "62", "QL-700", rotate=0)) == image.height


def test_media_any_skips_the_roll_check(drv):
    d, fake = drv
    fake.loaded = "12"  # the split roll reports 12 mm
    status, _ = call(d, "POST", "/print?label=29&media=any", png(600, 306))
    assert status == 200 and fake.jobs[0] == ((600, 306), "29", "QL-700", 90, "any")


def test_real_raster_without_media_check_clears_kind_and_width_flags():
    pytest.importorskip("brother_ql")
    from hobbylab_bench.drivers.printer import UsbBrother

    raw = UsbBrother().rasterize(Image.new("1", (600, 306), 1), "29", "QL-700", rotate=90, check_media=False)
    flags = raw[raw.find(b"\x1biz") + 3]
    assert flags & 0x06 == 0
