"""What is plugged into this PC: cameras (V4L2), serial ports and label printers.

Paths under /dev/v4l/by-id and /dev/serial/by-id stay the same across
re-plugging and reboots, so the hub remembers a device by its path.
"""

import glob
import os
import re

USB_DEVICES = "/sys/bus/usb/devices/*"
BROTHER = "04f9"

GUESS = [
    (re.compile(r"arduino.*mega", re.I), "ictester", "Arduino Mega — IC tester"),
    (re.compile(r"insta360", re.I), "camera", "Insta360 Link"),
]


def _pretty(name: str) -> str:
    name = re.sub(r"^usb-", "", name)
    name = re.sub(r"-(video-index\d+|if\d+(-port\d+)?)$", "", name)
    return name.replace("_", " ")


def devices() -> list[dict]:
    out = []
    for path in sorted(glob.glob("/dev/v4l/by-id/*-video-index0")):
        name = os.path.basename(path)
        out.append({"path": path, "kind": "camera", "name": _pretty(name), "suggest": "camera"})
    out += serial_ports()
    out += printers()
    return out


# USB-serial chips without a serial number: every board with one gets the
# same /dev/serial/by-id name (two plugged in = one link). Such ports are
# named by the USB socket they sit in (/dev/serial/by-path) instead.
NO_SERIAL = re.compile(r"1a86|_USB2?\.0-Serial|USB_Serial", re.I)


def serial_ports(by_id: str = "/dev/serial/by-id/*", by_path: str = "/dev/serial/by-path/*") -> list[dict]:
    out = []
    named = {}
    for path in sorted(glob.glob(by_id)):
        name = os.path.basename(path)
        target = os.path.realpath(path)
        if NO_SERIAL.search(name):
            named[target] = name
            continue
        suggest = next((d for rx, d, _ in GUESS if rx.search(name)), "")
        out.append({"path": path, "kind": "serial", "name": _pretty(name), "suggest": suggest})
    for path in sorted(glob.glob(by_path)):
        if "-usbv" in os.path.basename(path):  # the same port again, by USB version
            continue
        target = os.path.realpath(path)
        if target in named or _is_usb_serial_without_id(target):
            socket = re.sub(r".*-usb-0:([\d.]+):.*", r"\1", os.path.basename(path))
            label = _pretty(named.get(target, "USB serial"))
            out.append({"path": path, "kind": "serial", "name": f"{label} (gniazdo USB {socket})", "suggest": ""})
    return out


def _is_usb_serial_without_id(target: str) -> bool:
    """A ttyUSB the by-id folder lost (two identical chips): no by-id link points at it."""
    return os.path.basename(target).startswith("ttyUSB") and not any(
        os.path.realpath(p) == target for p in glob.glob("/dev/serial/by-id/*"))


def _read(path: str) -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def printers() -> list[dict]:
    """Brother label printers on USB. The kernel's /dev/usb/lpN number changes
    on re-plugging, so the path is the USB id; the driver finds lpN itself."""
    out = []
    for dev in sorted(glob.glob(USB_DEVICES)):
        if _read(os.path.join(dev, "idVendor")) != BROTHER:
            continue
        pid = _read(os.path.join(dev, "idProduct"))
        path = f"usb:{BROTHER}:{pid}"
        if any(p["path"] == path for p in out):
            continue
        out.append({"path": path, "kind": "printer", "name": f"Brother {_read(os.path.join(dev, 'product')) or pid}", "suggest": "printer"})
    return out
