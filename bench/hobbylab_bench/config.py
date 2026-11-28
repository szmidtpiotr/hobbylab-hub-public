"""Where the bench keeps its settings: ~/.config/hobbylab-bench/config.json
(the hub's address, this bench's key and name). Written by `pair`."""

import json
import os
import pathlib
import socket

if os.name == "nt":  # Windows: everything under %LOCALAPPDATA%\HobbyLabBench (step 9.4)
    _ROOT = pathlib.Path(os.environ.get("LOCALAPPDATA") or pathlib.Path.home() / "AppData" / "Local") / "HobbyLabBench"
    _DIR, _DATA = _ROOT / "config", _ROOT / "data"
else:
    _DIR = pathlib.Path.home() / ".config" / "hobbylab-bench"
    _DATA = pathlib.Path.home() / ".local" / "share" / "hobbylab-bench"
DIR = pathlib.Path(os.environ.get("HOBBYLAB_BENCH_CONFIG_DIR", _DIR))
FILE = DIR / "config.json"
DATA = pathlib.Path(os.environ.get("HOBBYLAB_BENCH_DATA_DIR", _DATA))


def load() -> dict:
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(cfg: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2))
    tmp.chmod(0o600)  # holds the bench key
    tmp.replace(FILE)


def default_name() -> str:
    return socket.gethostname()
