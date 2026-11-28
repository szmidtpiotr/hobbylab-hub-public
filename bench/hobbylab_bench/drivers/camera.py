"""Camera driver: Kadr's camera code (bench_cam.py) in this process.

bench_cam keeps its cameras, photos and settings in its own folder
(`camera_home`, default ~/bench-cam): the same data Kadr had, so nothing
moves when the service is switched to the bench. Its HTTP handler is served
on loopback only; the hub's camera screens call it through the bench link.

Devices chosen in the hub that bench_cam does not know yet are added to its
camera list (`POST /cameras`).
"""

import importlib.util
import json
import os
import pathlib
import sys
import threading
import urllib.request

from . import Driver, free_port


class CameraDriver(Driver):
    name = "camera"

    def __init__(self, home: str = "") -> None:
        super().__init__()
        self.home = pathlib.Path(home or os.environ.get("BENCH_CAM_HOME", pathlib.Path.home() / "bench-cam"))
        self.module = None
        self.server = None

    def _load(self):
        src = self.home / "bench_cam.py"
        if not src.exists():
            raise RuntimeError(f"brak {src} — kodu kamery (Kadr)")
        spec = importlib.util.spec_from_file_location("bench_cam", src)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["bench_cam"] = mod
        spec.loader.exec_module(mod)
        return mod

    def start(self, paths):
        self.paths = list(paths)
        try:
            self.module = self._load()
            port = free_port()
            self.module.PORT = port
            self.module.GRAB.start()
            self.server = self.module.ThreadingHTTPServer(("127.0.0.1", port), self.module.Handler)
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, daemon=True, name="camera-http").start()
            self.base_url = f"http://127.0.0.1:{port}"
            self.error = ""
            self.update(paths)
        except Exception as exc:  # the bench keeps running; the hub shows the reason
            self.error = f"{type(exc).__name__}: {exc}"

    def update(self, paths):
        self.paths = list(paths)
        if not self.base_url:
            return
        try:
            known = {c.get("dev") for c in json.loads(urllib.request.urlopen(self.base_url + "/cameras", timeout=5).read()).get("cameras", [])}
        except Exception as exc:
            self.error = f"lista kamer: {exc}"
            return
        for path in self.paths:
            if path in known:
                continue
            name = os.path.basename(path).replace("usb-", "").split("-video-index")[0].replace("_", " ")[:40]
            body = json.dumps({"name": name, "model": name, "dev": path, "kind": "usb-uvc"}).encode()
            req = urllib.request.Request(self.base_url + "/cameras", data=body, method="POST", headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=10).read()
            except Exception as exc:
                self.error = f"dodanie kamery {name}: {exc}"
