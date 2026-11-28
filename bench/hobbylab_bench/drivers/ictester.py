"""IC-tester driver: the ic-tester program (package `ictester`) in this process.

Its state (history, settings, chips added by hand) lives in the bench's data
folder (`…/hobbylab-bench/ictester`); `hobbylab-bench migrate-ictester` copies
it once from the old service's /var/lib/ic-tester. The Arduino Mega's port is
the device chosen in the hub. Served on loopback only — requests from there
count as "local" for ic-tester, so no key is needed inside the bench.

One Mega has one owner. When the ic-tester program is already installed and
running on this PC as its own service (its desktop window talks to it), the
driver does not open the Mega a second time: it forwards to that service, so
the hub and the desktop window see the same tester, history and settings.
"""

import os
import threading
import urllib.request

from . import Driver, free_port
from .. import config


class IcTesterDriver(Driver):
    name = "ictester"

    def __init__(self) -> None:
        super().__init__()
        self.server = None

    def start(self, paths):
        self.paths = list(paths)
        shared = self._service_url()
        if shared:
            self.base_url = shared
            self.error = ""
            return
        try:
            state = config.DATA / "ictester"
            state.mkdir(parents=True, exist_ok=True)
            os.environ["ICTESTER_STATE_DIR"] = str(state)
            import uvicorn
            from ictester import config as ic_config
            from ictester.server import create_app

            cfg = ic_config.load()
            # The chosen port only when it is there: given a port, ic-tester
            # reports the Mega as connected without looking. Otherwise "auto"
            # finds the first Mega when it is plugged in.
            if self.paths and os.path.exists(self.paths[0]):
                cfg.setdefault("mega", {})["port"] = self.paths[0]
            app = create_app(cfg)
            port = free_port()
            self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
            self.server.install_signal_handlers = lambda: None  # the bench owns the signals
            threading.Thread(target=self.server.run, daemon=True, name="ictester-http").start()
            self.base_url = f"http://127.0.0.1:{port}"
            self.error = ""
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"

    @staticmethod
    def _service_url():
        """URL of an ic-tester service already running on this PC, or ""."""
        try:
            from ictester import config as ic_config

            url = ic_config.server_url().rstrip("/")
        except Exception:  # noqa: BLE001 — ic-tester not installed or no config
            return ""
        try:
            urllib.request.urlopen(url + "/api/status", timeout=3)
        except Exception:  # noqa: BLE001 — not running: the bench runs its own
            return ""
        return url

    def update(self, paths):
        # A different Mega port needs a restart of the driver; one Mega is the norm.
        self.paths = list(paths)
