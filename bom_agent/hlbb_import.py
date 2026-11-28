"""Loading hlbb's output folder into a project in one go (ADR-035).

`hlbb render circuit.py -o out/` writes the breadboard and wiring drawings,
`check.txt`, `assembly.json`, `breadboard-bare.svg` and `montaz.html` (with a
`-N` suffix on every name when the description has several circuits);
`hlbb kicad` adds KiCad files and a Gerber package. The person picks the
files (or the folder, or a `.zip` of it) and the hub sorts them out:

* `assembly*.json` — the assembly importer (stage 12); with several, the
  unsuffixed one (else the lowest `-N`) is imported, the rest kept as files;
* `breadboard-bare*.svg` — `assembly-svg`, the highlighted picture;
* `breadboard*` / `wiring*` `.svg|.png` — `drawing`;
* `*.py` — `circuit` (the hlbb description);
* `check*.txt`, `montaz*.html` — `other`, kept to open;
* anything else — `guess_file_kind()`; what it cannot name is skipped, so a
  folder picked one level too high does not fill the project with junk.

Pure functions only: the route (`web_projects.py`) stores what this decides.
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any

from .projects import guess_file_kind

# One hlbb output is a few MB; a KiCad board with a Gerber package a few more.
MAX_TOTAL = 100 * 1024 * 1024
MAX_ENTRIES = 500

_SUFFIX = re.compile(r"-(\d+)$")
_KEEP_OTHER = re.compile(r"^(?:check(?:-\d+)?\.txt|montaz(?:-[^/]+)?\.html)$")
# `hlbb mapa` writes a finished PCB's assembly map as `montaz-<board>.html`
# (click a part = soldered); `montaz[-N].html` is the breadboard's page.
_PCB_MAP = re.compile(r"^montaz-(?!\d+\.html$)[^/]+\.html$")
# KiCad's project file: not a button kind, but it belongs with the board.
_KICAD_OTHER = (".kicad_pro", ".kicad_dru", ".kicad_sym", ".kicad_mod")


class HlbbError(ValueError):
    """The upload cannot be taken — the reason is in the message."""


def _skip(path: str) -> bool:
    parts = [p for p in path.replace("\\", "/").split("/") if p]
    if not parts:
        return True
    return any(p.startswith(".") or p in ("__pycache__", "__MACOSX") for p in parts)


def basename(path: str) -> str:
    return path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


def _is_gerber_zip(name: str) -> bool:
    low = name.casefold()
    return low.endswith(".zip") and ("gerber" in low or "gbr" in low)


Files = list[tuple[str, bytes]]


def unpack(uploads: Files) -> tuple[Files, list[dict]]:
    """Uploaded files → `(files, skipped)`. A `.zip` (not a Gerber package) is
    opened in memory; paths are flattened to the file name; hidden files and
    `__pycache__` are left out. The same name twice: the later one wins."""
    out: dict[str, bytes] = {}
    skipped: list[dict[str, Any]] = []
    total = 0

    def take(path: str, data: bytes) -> None:
        nonlocal total
        name = basename(path)
        if _skip(path):
            return
        total += len(data)
        if total > MAX_TOTAL:
            raise HlbbError(
                "Za dużo danych naraz (ponad 100 MB) — wybierz sam katalog out/."
            )
        out[name] = data

    for path, data in uploads:
        if _skip(path):
            continue
        name = basename(path)
        if name.casefold().endswith(".zip") and not _is_gerber_zip(name):
            try:
                archive = zipfile.ZipFile(io.BytesIO(data))
            except zipfile.BadZipFile:
                skipped.append({"name": name, "kind": "", "action": "skipped",
                                "error": "Uszkodzone archiwum zip."})
                continue
            entries = [i for i in archive.infolist() if not i.is_dir()]
            if len(entries) > MAX_ENTRIES:
                raise HlbbError(f"Archiwum {name} ma ponad {MAX_ENTRIES} plików.")
            # The declared sizes first: a small zip must not unpack into gigabytes.
            if total + sum(i.file_size for i in entries) > MAX_TOTAL:
                raise HlbbError(f"Archiwum {name} po rozpakowaniu ma ponad 100 MB.")
            for info in entries:
                if _skip(info.filename):
                    continue
                take(info.filename, archive.read(info))
            continue
        take(path, data)
    return list(out.items()), skipped


def classify(name: str) -> str | None:
    """The project file kind for one file of hlbb's output, or None = skip."""
    low = name.casefold()
    if _KEEP_OTHER.match(low) or low.endswith(_KICAD_OTHER):
        return "other"
    kind = guess_file_kind(name)
    if kind in ("other", "image"):
        return None
    return kind


def _suffix_number(name: str) -> int:
    stem = name.rsplit(".", 1)[0]
    found = _SUFFIX.search(stem)
    return int(found.group(1)) if found else 0


def primary_assembly(names: list[str]) -> str | None:
    """Which `assembly*.json` to import: the unsuffixed one, else the lowest `-N`."""
    found = [n for n in names if classify(n) == "assembly"]
    if not found:
        return None
    return sorted(found, key=lambda n: (_suffix_number(n), n))[0]


def plan(files: list[tuple[str, bytes]]) -> list[dict[str, Any]]:
    """What to do with each file: `{name, data, kind, role}`; role is
    `assembly` (import it), `file` (store it, replacing the same name) or
    `skip`. Assembly files other than the primary one are stored as `other`."""
    names = [n for n, _ in files]
    main = primary_assembly(names)
    out = []
    for name, data in sorted(files, key=lambda f: f[0].casefold()):
        kind = classify(name)
        if kind is None:
            out.append({"name": name, "data": data, "kind": "", "role": "skip"})
        elif kind == "assembly":
            if name == main:
                out.append({"name": name, "data": data, "kind": "assembly",
                            "role": "assembly"})
            else:
                out.append({"name": name, "data": data, "kind": "other", "role": "file",
                            "note": "kolejny układ z tego opisu — zapisany jako plik"})
        else:
            out.append({"name": name, "data": data, "kind": kind, "role": "file"})
    return out


# --- what the project page shows from it ---------------------------------------------

_HLBB_NAME = re.compile(
    r"^(?:assembly|breadboard|breadboard-bare|wiring|check|montaz)(?:-\d+)?"
    r"\.(?:json|svg|png|txt|html)$"
)


def is_hlbb_file(file: dict[str, Any]) -> bool:
    """A project file that came from hlbb (by kind or by hlbb's own names)."""
    if file["kind"] in ("assembly-svg", "drawing", "circuit"):
        return True
    low = str(file["name"]).casefold()
    return bool(_HLBB_NAME.match(low) or _PCB_MAP.match(low))


def _pick(files: list[dict[str, Any]], prefix: str, ext: str) -> dict[str, Any] | None:
    """The newest file named `<prefix>[-N].<ext>`, the unsuffixed / lowest N first."""
    pattern = re.compile(rf"^{re.escape(prefix)}(?:-(\d+))?\.{ext}$")
    found = [f for f in files if pattern.match(str(f["name"]).casefold())]
    if not found:
        return None
    lowest = min(_suffix_number(f["name"]) for f in found)
    same = [f for f in found if _suffix_number(f["name"]) == lowest]
    return max(same, key=lambda f: f["id"])


def brief(file: dict[str, Any] | None) -> dict[str, Any] | None:
    if file is None:
        return None
    return {"id": file["id"], "name": file["name"], "kind": file["kind"]}


def view(files: list[dict[str, Any]]) -> dict[str, Any]:
    """The hlbb card: the breadboard drawing (png preferred), the wiring
    drawing, `montaz.html`, the PCB assembly map (`montaz-<board>.html`),
    `check.txt`, the circuit, and every hlbb file."""
    own = [f for f in files if is_hlbb_file(f)]
    png = _pick(own, "breadboard", "png")
    svg = _pick(own, "breadboard", "svg")
    return {
        "drawing": brief(png or svg),
        "drawing_png": brief(png),
        "drawing_svg": brief(svg),
        "wiring": brief(_pick(own, "wiring", "png") or _pick(own, "wiring", "svg")),
        "montaz": brief(_pick(own, "montaz", "html")),
        "map": brief(max((f for f in own if _PCB_MAP.match(str(f["name"]).casefold())),
                         key=lambda f: f["id"], default=None)),
        "check": brief(_pick(own, "check", "txt")),
        "circuit": brief(max((f for f in own if f["kind"] == "circuit"),
                             key=lambda f: f["id"], default=None)),
        "files": [brief(f) for f in own],
    }


__all__ = [
    "HlbbError", "MAX_TOTAL", "classify", "is_hlbb_file", "plan", "primary_assembly",
    "unpack", "view",
]
