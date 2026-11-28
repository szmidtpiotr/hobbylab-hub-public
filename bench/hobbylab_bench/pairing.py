"""Pairing with a hub and starting with the desktop — shared by the command
line (`hobbylab-bench pair`) and the program's window."""

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

from . import config


class PairError(RuntimeError):
    pass


def pair(hub: str, code: str, name: str = "") -> dict:
    """Trade the hub's one-time code for this bench's own key; saves the config."""
    hub = (hub or "").strip().rstrip("/")
    if not hub.startswith(("http://", "https://")):
        hub = "http://" + hub
    name = (name or "").strip() or config.default_name()
    body = json.dumps({"code": code, "name": name}).encode()
    req = urllib.request.Request(hub + "/api/hub/bench/pair", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        out = json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        try:
            text = json.loads(text).get("detail") or text
        except ValueError:
            pass
        raise PairError(text) from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise PairError(f"nie ma połączenia z {hub}: {getattr(exc, 'reason', exc)}") from exc
    cfg = config.load()
    cfg.update(hub_url=hub, token=out["token"], bench_id=out["bench_id"], name=name)
    config.save(cfg)
    return cfg


# --- the tray icon starts with the desktop -------------------------------------------

def _autostart_file() -> pathlib.Path:
    base = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
    return base / "autostart" / "hobbylab-bench-tray.desktop"


WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_RUN_NAME = "HobbyLabBench"


def launcher_command() -> str:
    """Windows: pythonw (no console) with the launcher next to the package."""
    exe = pathlib.Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe") if exe.name.lower() == "python.exe" else exe
    launcher = pathlib.Path(__file__).resolve().parent.parent / "hobbylab-bench.pyw"
    return f'"{pythonw}" "{launcher}"'


def autostart_supported() -> bool:
    return sys.platform.startswith("linux") or os.name == "nt"


def autostart_on() -> bool:
    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY) as key:
                winreg.QueryValueEx(key, WIN_RUN_NAME)
            return True
        except OSError:
            return False
    return autostart_supported() and _autostart_file().exists()


def set_autostart(on: bool) -> bool:
    """Linux: an XDG autostart entry for the tray icon (the link itself is the
    systemd user service). Windows: the Run key starts the whole program — link,
    window and icon in one process — at sign-in."""
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, WIN_RUN_NAME, 0, winreg.REG_SZ, launcher_command())
            else:
                try:
                    winreg.DeleteValue(key, WIN_RUN_NAME)
                except FileNotFoundError:
                    pass
        return on
    if not autostart_supported():
        raise PairError("start z systemem nie jest obsługiwany na tym systemie")
    path = _autostart_file()
    if not on:
        path.unlink(missing_ok=True)
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    workdir = pathlib.Path(__file__).resolve().parent.parent
    path.write_text(
        "[Desktop Entry]\nType=Application\nName=HobbyLab Bench\n"
        "Comment=HobbyLab Hub: bench and assistant\n"
        f"Exec=sh -c 'cd {workdir} && exec {sys.executable} -m hobbylab_bench tray'\n"
        "Icon=applications-engineering\nTerminal=false\nX-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=5\nCategories=Utility;\n"
    )
    return True
