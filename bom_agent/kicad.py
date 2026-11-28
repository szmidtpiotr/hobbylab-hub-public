"""KiCad libraries on the hub's server and module descriptions from them (ADR-034).

The hub keeps its own copy of KiCad's official symbol and footprint libraries
(Settings → "Install KiCad libraries"): they are downloaded from KiCad's
GitLab into the data directory, never kept in our repository. From that copy
a part gets its module description without anyone typing pins:

1. find the symbol by MPN or name (`find_symbols`);
2. take its pins in numbering order (KiCad pin numbers = footprint pad
   numbers; for modules and DIPs that is counter-clockwise);
3. open the symbol's footprint and work out the row pitch from the pad
   positions, in breadboard holes of 2.54 mm (Arduino Nano: rows 15.24 mm
   apart → 6). A footprint that does not sit on a breadboard (SMD pads, more
   than two rows, pads off the 2.54 mm grid, rows too far apart) gets `None`.

Both library layouts are read: one `.kicad_sym` file per library (KiCad up
to 9) and a `.kicad_symdir` directory with one file per symbol (KiCad 10,
the master branch of the library repository). Derived symbols (`extends`)
take their pins from the parent and their own `Footprint` property.

Installing runs in the background (`Installer`); the status is a small JSON
file next to the libraries, so the web app and the MCP server see the same.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import tarfile
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("bom_agent.kicad")

HOLE_MM = 2.54
# A breadboard is 10 holes across plus the middle channel: the widest module
# that still has both rows in holes spans from column a to column j.
MAX_ROW_PITCH = 11
GRID_TOLERANCE_MM = 0.05

REPOS = {
    "symbols": "https://gitlab.com/kicad/libraries/kicad-symbols/-/archive/master/kicad-symbols-master.tar.gz",
    "footprints": "https://gitlab.com/kicad/libraries/kicad-footprints/-/archive/master/kicad-footprints-master.tar.gz",
}
INDEX_FILE = "symbols-index.json"
STATUS_FILE = "status.json"


# --- S-expressions ------------------------------------------------------------------

_TOKEN = re.compile(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()"]+')


class Atom(str):
    """A bare word (`pin`, `thru_hole`); a quoted string stays a plain `str`."""


def parse_sexpr(text: str) -> list[Any]:
    """KiCad's S-expression file as nested lists; the first item is the head."""
    stack: list[list[Any]] = [[]]
    for token in _TOKEN.findall(text):
        if token == "(":
            stack.append([])
        elif token == ")":
            if len(stack) < 2:
                raise ValueError("unbalanced ')' in KiCad file")
            done = stack.pop()
            stack[-1].append(done)
        elif token.startswith('"'):
            stack[-1].append(token[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            stack[-1].append(Atom(token))
    if len(stack) != 1:
        raise ValueError("unbalanced '(' in KiCad file")
    return stack[0]


def _children(node: list[Any], head: str) -> Iterator[list[Any]]:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == head:
            yield item


def _child(node: list[Any], head: str) -> list[Any] | None:
    return next(_children(node, head), None)


def _properties(symbol: list[Any]) -> dict[str, str]:
    return {
        str(p[1]): str(p[2])
        for p in _children(symbol, "property")
        if len(p) >= 3 and isinstance(p[1], str) and isinstance(p[2], str)
    }


def clean_pin_name(name: str) -> str:
    """`~{RESET}` (KiCad's overbar) → `RESET`; `~` alone (no name) → ``."""
    name = re.sub(r"~\{([^}]*)\}", r"\1", name or "")
    return "" if name.strip() == "~" else name.strip()


def _natural(number: str) -> tuple:
    # (0, int) for digits and (1, str) for the rest, so "1" and "A1" compare
    # without mixing int and str (a TypeError on symbols like the Arduino Nano).
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", number) if p)


# --- symbols --------------------------------------------------------------------------


@dataclass
class Symbol:
    lib: str
    name: str
    footprint: str = ""
    description: str = ""
    keywords: str = ""
    extends: str = ""
    # (number, name) in the order they appear; empty for a derived symbol
    pins: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ref(self) -> str:
        return f"{self.lib}:{self.name}"


def _symbol_pins(symbol: list[Any]) -> list[tuple[str, str]]:
    """Pins of every unit; of a unit drawn two ways (De Morgan) only style 1."""
    pins: list[tuple[str, str]] = []
    seen: set[str] = set()
    units = [symbol, *_children(symbol, "symbol")]
    for unit in units:
        unit_name = str(unit[1]) if len(unit) > 1 else ""
        style = unit_name.rsplit("_", 1)[-1] if unit is not symbol else "1"
        if style not in ("0", "1"):
            continue
        for pin in _children(unit, "pin"):
            name_node, number_node = _child(pin, "name"), _child(pin, "number")
            if number_node is None or len(number_node) < 2:
                continue
            number = str(number_node[1])
            if number in seen:  # stacked pins share a number
                continue
            seen.add(number)
            name = str(name_node[1]) if name_node is not None and len(name_node) > 1 else ""
            pins.append((number, clean_pin_name(name)))
    return pins


def symbols_in_text(lib: str, text: str) -> list[Symbol]:
    tree = parse_sexpr(text)
    out = []
    for root in tree:
        if not (isinstance(root, list) and root and root[0] == "kicad_symbol_lib"):
            continue
        for symbol in _children(root, "symbol"):
            props = _properties(symbol)
            extends = _child(symbol, "extends")
            out.append(
                Symbol(
                    lib=lib,
                    name=str(symbol[1]),
                    footprint=props.get("Footprint", ""),
                    description=props.get("Description", "") or props.get("ki_description", ""),
                    keywords=props.get("ki_keywords", ""),
                    extends=str(extends[1]) if extends is not None and len(extends) > 1 else "",
                    pins=_symbol_pins(symbol),
                )
            )
    return out


@dataclass
class Footprint:
    ref: str
    # (pad number, x, y, through-hole?) of every numbered pad
    pads: list[tuple[str, float, float, bool]]


def parse_footprint(ref: str, text: str) -> Footprint:
    tree = parse_sexpr(text)
    root = next((n for n in tree if isinstance(n, list) and n and n[0] in ("footprint", "module")), None)
    if root is None:
        raise ValueError(f"{ref}: not a KiCad footprint")
    pads = []
    for pad in _children(root, "pad"):
        if len(pad) < 3:
            continue
        number, kind = str(pad[1]), str(pad[2])
        if not number or kind == "np_thru_hole":
            continue
        at = _child(pad, "at")
        if at is None or len(at) < 3:
            continue
        pads.append((number, float(at[1]), float(at[2]), kind == "thru_hole"))
    return Footprint(ref, pads)


def _on_grid(value: float) -> bool:
    holes = value / HOLE_MM
    return abs(holes - round(holes)) * HOLE_MM <= GRID_TOLERANCE_MM


def row_pitch(footprint: Footprint) -> int | None:
    """Distance between the two pin rows in 2.54 mm holes; `None` when the
    footprint does not sit in a breadboard."""
    pads: dict[str, tuple[float, float]] = {}
    for number, x, y, through in footprint.pads:
        if not through:
            return None  # an SMD pad: not for a breadboard
        pads.setdefault(number, (x, y))
    if len(pads) < 2:
        return None
    for axis in (0, 1):  # rows along y (vertical) or along x (horizontal)
        lines = sorted({round(p[axis], 2) for p in pads.values()})
        if len(lines) != 2:
            continue
        across = lines[1] - lines[0]
        along = [p[1 - axis] for p in pads.values()]
        if not _on_grid(across) or not all(_on_grid(v - along[0]) for v in along):
            return None
        holes = round(across / HOLE_MM)
        return holes if 1 <= holes <= MAX_ROW_PITCH else None
    return None


# --- the installed library -----------------------------------------------------------


def _norm(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", (text or "").casefold())


# Words that say what kind of thing a part is, not which one.
_GENERIC = {
    "modul", "module", "board", "plytka", "plytka", "development", "dev", "kit",
    "z", "with", "and", "i", "the", "for", "do", "na", "w", "zlacza", "zlaczami",
    "pin", "pins", "goldpin", "headers", "header", "klon", "clone", "compatible",
}


def _words(text: str) -> list[str]:
    from unicodedata import combining, normalize

    folded = "".join(
        ch for ch in normalize("NFKD", (text or "").casefold().replace("ł", "l")) if not combining(ch)
    )
    return [w for w in re.findall(r"[0-9a-z]+", folded) if w not in _GENERIC and len(w) > 1]


class KicadLibrary:
    """The libraries under `root` (`symbols/`, `footprints/`) and their index."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.symbols_dir = self.root / "symbols"
        self.footprints_dir = self.root / "footprints"
        self._index: list[dict[str, Any]] | None = None

    # --- reading ---

    def installed(self) -> bool:
        return self.symbols_dir.is_dir() and self.footprints_dir.is_dir()

    def _symbol_files(self) -> Iterator[tuple[str, Path]]:
        for path in sorted(self.symbols_dir.iterdir()):
            if path.suffix == ".kicad_sym" and path.is_file():
                yield path.stem, path
            elif path.suffix == ".kicad_symdir" and path.is_dir():
                for inner in sorted(path.glob("*.kicad_sym")):
                    yield path.stem, inner

    def build_index(self) -> list[dict[str, Any]]:
        """One row per symbol, written to `symbols-index.json` — matching reads
        only this, and opens the one symbol file it settles on."""
        rows = []
        for lib, path in self._symbol_files():
            try:
                symbols = symbols_in_text(lib, path.read_text(encoding="utf-8"))
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                logger.warning("KiCad: pomijam %s (%s)", path, exc)
                continue
            for s in symbols:
                rows.append(
                    {
                        "lib": lib,
                        "name": s.name,
                        "footprint": s.footprint,
                        "description": s.description,
                        "keywords": s.keywords,
                        "extends": s.extends,
                        "file": str(path.relative_to(self.symbols_dir)),
                    }
                )
        (self.root / INDEX_FILE).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        self._index = rows
        return rows

    def index(self) -> list[dict[str, Any]]:
        if self._index is None:
            path = self.root / INDEX_FILE
            if path.is_file():
                self._index = json.loads(path.read_text(encoding="utf-8"))
            elif self.installed():
                self.build_index()
            else:
                self._index = []
        return self._index or []

    def symbol(self, lib: str, name: str, _depth: int = 0) -> Symbol | None:
        """The symbol with its pins; a derived symbol gets its parent's pins."""
        row = next((r for r in self.index() if r["lib"] == lib and r["name"] == name), None)
        if row is None:
            return None
        text = (self.symbols_dir / row["file"]).read_text(encoding="utf-8")
        found = next((s for s in symbols_in_text(lib, text) if s.name == name), None)
        if found is None:
            return None
        if found.extends and not found.pins and _depth < 4:
            parent = self.symbol(lib, found.extends, _depth + 1)
            if parent is not None:
                found.pins = parent.pins
                found.footprint = found.footprint or parent.footprint
        return found

    def footprint(self, ref: str) -> Footprint | None:
        lib, _, name = ref.partition(":")
        if not lib or not name:
            return None
        path = self.footprints_dir / f"{lib}.pretty" / f"{name}.kicad_mod"
        if not path.is_file():
            return None
        return parse_footprint(ref, path.read_text(encoding="utf-8"))

    # --- matching ---

    def find_symbols(self, *texts: str, limit: int = 8) -> tuple[list[dict[str, Any]], bool]:
        """Symbols for a part described by `texts` (MPN, name, …), best first,
        and whether the first is an exact match by symbol name."""
        index = self.index()
        wanted = [t for t in texts if t and t.strip()]
        exact_keys = {_norm(t) for t in wanted if len(_norm(t)) >= 3}
        exact = [r for r in index if _norm(r["name"]) in exact_keys]
        if exact:
            return exact[:limit], len(exact) == 1
        words = list(dict.fromkeys(w for t in wanted for w in _words(t)))
        if not words:
            return [], False
        scored = []
        for row in index:
            name_words = set(_words(row["name"].replace("_", " ")))
            name_flat = _norm(row["name"])
            other = set(_words(f"{row['description']} {row['keywords']}"))
            score = 0.0
            for w in words:
                if w in name_words or (len(w) >= 4 and w in name_flat):
                    score += 2
                elif w in other:
                    score += 1
            if score >= 2:
                # shorter names first among equals: "Arduino_Nano_v3.x" before "…_Every"
                scored.append((-score, len(row["name"]), row["name"], row))
        scored.sort(key=lambda s: s[:3])
        # only those close to the best: "Arduino Nano" must not bring every Arduino
        best = -scored[0][0] if scored else 0
        scored = [s for s in scored if -s[0] >= 0.75 * best]
        return [s[3] for s in scored[:limit]], False

    def describe(self, lib: str, name: str) -> dict[str, Any] | None:
        """A module description from one symbol, in the hub's fields."""
        symbol = self.symbol(lib, name)
        if symbol is None:
            return None
        pins = [n for _, n in sorted(symbol.pins, key=lambda p: _natural(p[0]))]
        pitch, notes = None, ""
        footprint = self.footprint(symbol.footprint) if symbol.footprint else None
        if footprint is not None:
            pitch = row_pitch(footprint)
            numbers = {p[0] for p in footprint.pads}
            missing = [n for n, _ in symbol.pins if n not in numbers]
            if missing:
                notes = f"Symbol pins without a pad in the footprint: {', '.join(missing[:10])}"
        elif symbol.footprint:
            notes = f"Footprint {symbol.footprint} not found in the installed library"
        else:
            notes = "The symbol names no footprint; row pitch unknown"
        return {
            "name": symbol.name.replace("_", " "),
            "pins": pins,
            "row_pitch": pitch,
            "kicad_symbol": symbol.ref,
            "kicad_footprint": symbol.footprint,
            "source": f"kicad:{symbol.ref}",
            "notes": notes,
            "description": symbol.description,
        }

    def resolve(self, *, name: str = "", mpn: str = "", limit: int = 8) -> dict[str, Any]:
        """Candidates for a part. `exact` = one symbol named like the MPN or the
        name — safe to take as verified without asking."""
        rows, exact = self.find_symbols(mpn, name, limit=limit)
        candidates = []
        for row in rows:
            described = self.describe(row["lib"], row["name"])
            if described is not None:
                candidates.append(described)
        return {"installed": self.installed(), "exact": exact and len(candidates) == 1,
                "candidates": candidates}


# --- installing ------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _wanted_member(kind: str, name: str) -> str | None:
    """Path inside our directory for an archive member we keep, else None.
    Symbols: `*.kicad_sym` (a file or inside `*.kicad_symdir`); footprints:
    `*.pretty/*.kicad_mod`. Everything else (3D, scripts, CI) is skipped."""
    parts = Path(name).parts[1:]  # drop "kicad-symbols-master/"
    if not parts or any(p in ("..", "") or p.startswith("/") for p in parts):
        return None
    if kind == "symbols":
        if len(parts) == 1 and parts[0].endswith(".kicad_sym"):
            return parts[0]
        if len(parts) == 2 and parts[0].endswith(".kicad_symdir") and parts[1].endswith(".kicad_sym"):
            return f"{parts[0]}/{parts[1]}"
        return None
    if len(parts) == 2 and parts[0].endswith(".pretty") and parts[1].endswith(".kicad_mod"):
        return f"{parts[0]}/{parts[1]}"
    return None


def extract(kind: str, archive: Path, target: Path) -> int:
    """Unpack the files we keep from a downloaded archive into `target`
    (replaced as a whole, so a library update also drops removed symbols)."""
    staging = Path(tempfile.mkdtemp(prefix=f"{kind}-", dir=target.parent))
    count = 0
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                inside = _wanted_member(kind, member.name)
                if inside is None:
                    continue
                source = tar.extractfile(member)
                if source is None:
                    continue
                out = staging / inside
                out.parent.mkdir(parents=True, exist_ok=True)
                with out.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
                count += 1
        if count == 0:
            raise ValueError(f"{kind}: archive holds no KiCad files")
        old = target.with_name(target.name + ".old")
        if old.exists():
            shutil.rmtree(old)
        if target.exists():
            target.rename(old)
        staging.rename(target)
        if old.exists():
            shutil.rmtree(old)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return count


def read_status(root: Path) -> dict[str, Any]:
    try:
        return json.loads((root / STATUS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "none"}


def _write_status(root: Path, status: dict[str, Any]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / (STATUS_FILE + ".tmp")
    tmp.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
    tmp.replace(root / STATUS_FILE)


class Installer:
    """Downloads and unpacks the libraries in the background; one run at a time.

    `download(url, path)` writes the archive to `path` (the hub hands in
    `files_client.download_to_file`; tests hand in a fake)."""

    def __init__(self, root: str | Path, download: Any) -> None:
        self.root = Path(root)
        self.download = download
        self.task: asyncio.Task | None = None

    def status(self) -> dict[str, Any]:
        status = read_status(self.root)
        running = self.task is not None and not self.task.done()
        if status.get("state") == "running" and not running:
            # The hub restarted in the middle: the run is gone.
            status = {**status, "state": "failed", "error": "przerwane (restart huba)"}
        lib = KicadLibrary(self.root)
        return {**status, "installed": lib.installed(), "running": running}

    def start(self) -> dict[str, Any]:
        if self.task is not None and not self.task.done():
            return self.status()
        before = read_status(self.root)
        _write_status(self.root, {**before, "state": "running", "started_at": _now(),
                                  "step": "download", "error": ""})
        self.task = asyncio.create_task(self._run())
        return self.status()

    async def _run(self) -> None:
        counts: dict[str, int] = {}
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                for kind, url in REPOS.items():
                    _write_status(self.root, {**read_status(self.root), "step": f"download:{kind}"})
                    archive = Path(tmp) / f"{kind}.tar.gz"
                    await self.download(url, archive)
                    _write_status(self.root, {**read_status(self.root), "step": f"unpack:{kind}"})
                    counts[kind] = await asyncio.to_thread(
                        extract, kind, archive, self.root / kind
                    )
            _write_status(self.root, {**read_status(self.root), "step": "index"})
            symbols = await asyncio.to_thread(lambda: len(KicadLibrary(self.root).build_index()))
            _write_status(self.root, {**read_status(self.root), "state": "done", "step": "",
                                      "finished_at": _now(), "files": counts, "symbols": symbols,
                                      "source": "gitlab.com/kicad/libraries (master)"})
            logger.info("KiCad: biblioteki zainstalowane (%s, %s symboli)", counts, symbols)
        except Exception as exc:  # noqa: BLE001 — the reason goes to the settings screen
            logger.warning("KiCad: instalacja nieudana: %s", exc)
            _write_status(self.root, {**read_status(self.root), "state": "failed",
                                      "finished_at": _now(), "error": str(exc)[:500]})


def library_root(hub_db_path: str | Path) -> Path:
    """Where the libraries live: `KICAD_DIR`, else `kicad/` next to hub.db."""
    import os

    own = os.environ.get("KICAD_DIR")
    return Path(own) if own else Path(hub_db_path).parent / "kicad"


_libraries: dict[Path, tuple[float, KicadLibrary]] = {}


def library(root: Path) -> KicadLibrary:
    """One library object per root, built again when the index file changes
    (an update in the background), so the index is read once, not per request."""
    index = root / INDEX_FILE
    stamp = index.stat().st_mtime if index.is_file() else 0.0
    cached = _libraries.get(root)
    if cached is None or cached[0] != stamp:
        cached = (stamp, KicadLibrary(root))
        _libraries[root] = cached
    return cached[1]
