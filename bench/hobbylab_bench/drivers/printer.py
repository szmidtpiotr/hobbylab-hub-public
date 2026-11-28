"""Label printer driver: a Brother QL on USB (spec 2026-11-18, hub `labels.py`).

The hub renders the label and sends a 1-bit PNG; this driver turns it into
the printer's raster language (brother_ql) and writes it to the kernel's
printer device `/dev/usb/lpN`. N changes on re-plugging, so the device is
looked up by Brother's USB vendor id every time.

Loopback HTTP API (the hub calls it through the bench link):

  GET  /api/status                       {ok, device, model, media}  (media: "29", "62", "12", "29x90" or "")
  POST /print?label=<12|29|62>[&media=any]  PNG body {ok: true} | 400 / 409 wrong roll {error, media} / 503 {error}
       media=any: skip the printer's roll check (split 12 mm roll printed as 29 mm)

An image as high as the tape's printable width (text along the tape) is
turned by 90° here; one as wide as the tape (text across, the 62 mm label)
is printed as is. `rotate="auto"` would not turn it:
for continuous tape brother_ql then shrinks the image to the tape width.

Access without root: udev rule `/etc/udev/rules.d/60-brother-ql.rules` on
the bench PC.
"""

import glob
import io
import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import Driver, free_port

VENDOR = "04f9"
MODELS = {"2042": "QL-700", "209b": "QL-800", "209c": "QL-810W", "209d": "QL-820NWB"}
# Printable widths in dots at 300 dpi (`brother_ql info labels`, checked on the bench PC).
WIDTHS = {"12": 106, "29": 306, "62": 696}


class UsbBrother:
    """The real printer: find it in sysfs, rasterize with brother_ql, write it."""

    def find(self) -> str:
        for lp in sorted(glob.glob("/sys/class/usbmisc/lp*")):
            vendor = os.path.join(lp, "device", "..", "idVendor")
            try:
                with open(vendor) as f:
                    if f.read().strip() == VENDOR:
                        return "/dev/usb/" + os.path.basename(lp)
            except OSError:
                continue
        return ""

    def model(self, device: str) -> str:
        try:
            with open(f"/sys/class/usbmisc/{os.path.basename(device)}/device/../idProduct") as f:
                return MODELS.get(f.read().strip(), "QL-700")
        except OSError:
            return "QL-700"

    def media(self, device: str) -> str:
        """The roll in the printer as brother_ql names it ("29", "62", "12",
        "29x90"…), or "" when the printer does not answer."""
        from brother_ql.backends.helpers import status

        try:
            result, _ = status(self.model(device), f"file://{device}", "linux_kernel")
        except Exception:  # noqa: BLE001 — busy, cover open, unplugged: unknown, not fatal
            return ""
        label = result.get("identified_media")
        return str(getattr(label, "identifier", "") or "")

    def rasterize(self, image, label: str, model: str, rotate: int = 90, check_media: bool = True) -> bytes:
        from brother_ql.conversion import convert
        from brother_ql.raster import BrotherQLRaster

        qlr = BrotherQLRaster(model)
        raw = convert(qlr, [image], label, rotate=rotate, threshold=70, dither=False,
                      compress=False, red=False, dpi_600=False, hq=True, cut=True)
        if not check_media:
            # Print-information command (ESC i z): clear "check media kind" (0x02)
            # and "check media width" (0x04). For the split "12 mm" roll, which
            # the printer reports as 12 mm, printed as a 29 mm job.
            at = raw.find(b"\x1biz")
            if at != -1:
                raw = raw[: at + 3] + bytes([raw[at + 3] & ~0x06]) + raw[at + 4 :]
        return raw

    def send(self, raster: bytes, device: str) -> dict:
        from brother_ql.backends.helpers import send

        return send(raster, f"file://{device}", backend_identifier="linux_kernel", blocking=True)


class PrinterDriver(Driver):
    name = "printer"

    def __init__(self, backend=None) -> None:
        super().__init__()
        self.backend = backend or UsbBrother()
        self.server = None

    def model(self, device: str) -> str:
        pick = getattr(self.backend, "model", None)
        return pick(device) if pick else "QL-700"

    def media(self, device: str) -> str:
        with self.lock:  # never ask while a label is being sent
            return self.backend.media(device)

    def print_png(self, body: bytes, label: str, check_media: bool = True) -> tuple[int, dict]:
        from PIL import Image

        if label not in WIDTHS:
            return 400, {"error": f"nieznana taśma {label!r}, znane: {', '.join(WIDTHS)} mm"}
        try:
            image = Image.open(io.BytesIO(body))
            image.load()
        except Exception as exc:  # noqa: BLE001 — anything Pillow cannot read
            return 400, {"error": f"to nie jest obraz PNG: {exc}"}
        width = WIDTHS[label]
        # As wide as the tape: text across it, printed as is. As high as the
        # tape: text along it, turned by 90°.
        if image.size[0] == width:
            rotate = 0
        elif image.size[1] == width:
            rotate = 90
        else:
            return 400, {"error": f"obraz {image.size[0]}×{image.size[1]} nie pasuje do taśmy {label} mm (jeden bok musi mieć {width} px)"}
        device = self.backend.find()
        if not device:
            return 503, {"error": "drukarka etykiet nie jest podłączona (brak /dev/usb/lp* Brothera)"}
        # The roll must fit the job. A strip label (media=any) is printed on the
        # split "12 mm" roll; everything else on the roll of its own width.
        # An unknown roll (no answer to the status request) does not block.
        loaded = self.media(device)
        wanted = "12" if not check_media else label
        if loaded and loaded != wanted:
            have = f"rolka {loaded.replace('x', ' × ')} mm"
            return 409, {"media": loaded, "error": f"W drukarce jest {have}, a ta etykieta wymaga rolki {wanted} mm — zmień rolkę albo rozmiar etykiety."}
        with self.lock:  # one label at a time
            raster = (self.backend.rasterize(image, label, self.model(device), rotate) if check_media
                      else self.backend.rasterize(image, label, self.model(device), rotate, check_media=False))
            result = self.backend.send(raster, device) or {}
        if result.get("did_print") is False:
            return 503, {"error": f"drukarka nie potwierdziła wydruku: {result}"}
        return 200, {"ok": True}

    def start(self, paths):
        self.paths = list(paths)
        driver = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):  # the bench has its own log
                pass

            def answer(self, status: int, data: dict) -> None:
                raw = json.dumps(data, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if urllib.parse.urlsplit(self.path).path != "/api/status":
                    return self.answer(404, {"error": "nie ma takiej ścieżki"})
                device = driver.backend.find()
                self.answer(200, {"ok": bool(device), "device": device, "model": driver.model(device) if device else "",
                                  "media": driver.media(device) if device else ""})

            def do_POST(self):
                url = urllib.parse.urlsplit(self.path)
                if url.path.rstrip("/") != "/print":
                    return self.answer(404, {"error": "nie ma takiej ścieżki"})
                query = urllib.parse.parse_qs(url.query)
                label = (query.get("label") or [""])[0]
                check_media = (query.get("media") or [""])[0] != "any"
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    status, data = driver.print_png(body, label, check_media)
                except Exception as exc:  # noqa: BLE001 — USB / brother_ql errors go back to the hub
                    status, data = 503, {"error": f"{type(exc).__name__}: {exc}"}
                self.answer(status, data)

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", free_port()), Handler)
            threading.Thread(target=self.server.serve_forever, daemon=True, name="printer-http").start()
            self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
            self.error = ""
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
