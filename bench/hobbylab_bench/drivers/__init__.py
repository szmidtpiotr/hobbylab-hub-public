"""Drivers: each serves one kind of device through a small HTTP API on this
PC's loopback (127.0.0.1, random port — never visible on the network). The
hub's screens call that API through the hub and the bench's WebSocket.

The camera and IC-tester drivers run the code of Kadr and ic-tester in this
process, with the same API those programs had (the hub's screens use it).
"""

import socket
import threading


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Driver:
    name = ""

    def __init__(self) -> None:
        self.base_url = ""
        self.error = ""
        self.paths: list[str] = []
        self.lock = threading.Lock()

    @property
    def ok(self) -> bool:
        return bool(self.base_url) and not self.error

    def start(self, paths: list[str]) -> None:  # pragma: no cover — per driver
        raise NotImplementedError

    def update(self, paths: list[str]) -> None:
        """New device list for a running driver (default: remember only)."""
        self.paths = paths

    def state(self) -> dict:
        return {"ok": self.ok, "error": self.error, "paths": self.paths}


def registry() -> dict:
    from .battery import BatteryDriver
    from .camera import CameraDriver
    from .ictester import IcTesterDriver
    from .printer import PrinterDriver

    return {"camera": CameraDriver, "ictester": IcTesterDriver, "printer": PrinterDriver, "battery": BatteryDriver}
