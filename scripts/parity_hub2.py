#!/usr/bin/env python3
"""Parity checker between two copies of the hub frontend (pwa/hub and pwa/hub2).

Reads the JavaScript sources of both directories as text (no browser, standard
library only) and builds an inventory of five kinds of items:

    route    a screen / hash address
    sheet    a modal window ("sheet kind")
    action   a data-act name (button / control)
    form     a data-form name
    i18n     a translation key used by the code, or defined in i18n/*.json

Everything the old interface has must still exist in the new one, unless a
hand-written entry in docs/zgodnosc-hub2-celowe.json says it was changed or
removed on purpose. The same data produces the readable ledger
docs/zgodnosc-hub2.md.

    python scripts/parity_hub2.py                  # summary, exit 1 on errors
    python scripts/parity_hub2.py --write-ledger   # regenerate docs/zgodnosc-hub2.md
    python scripts/parity_hub2.py --check-ledger   # fail when the .md is stale
    python scripts/parity_hub2.py --json           # full inventory as JSON

The scanner that skips strings, comments and regex literals when matching braces
lives in hub_inventory.py (shared with tests/test_hub_ui.py).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from bisect import bisect_left, bisect_right
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hub_inventory import (  # noqa: E402
    js_action_tables_of,
    js_closing,
    js_kinds,
    js_own_keys,
)

ROOT = Path(__file__).resolve().parent.parent
OLD_DIR = ROOT / "pwa" / "hub"
NEW_DIR = ROOT / "pwa" / "hub2"
LEDGER_JSON = ROOT / "docs" / "zgodnosc-hub2-celowe.json"
LEDGER_MD = ROOT / "docs" / "zgodnosc-hub2.md"

TYPES = ("route", "sheet", "action", "form", "i18n")
STATUS_CHANGED = "zmieniona celowo"
STATUS_REMOVED = "usunięta celowo"
STATUSES = (STATUS_CHANGED, STATUS_REMOVED)

# Names of the tables that hold sheets / forms (own keys are the names).
SHEET_TABLES = {"sheets", "SHEETS", "MORE_SHEET"}
FORM_TABLES = {"forms", "FORMS"}

# Which role of an item is the "home" one (decides its module / file:line).
ROLE_ORDER = {
    "route": ("routed", "shown"),
    "sheet": ("defined", "opened"),
    "action": ("defined", "used"),
    "form": ("defined", "used"),
    "i18n": ("used", "dynamic"),
}

ROLE_TEXT = {
    ("route", "routed"): "adres nie jest już rozpoznawany",
    ("route", "shown"): "ekran nie jest już rysowany",
    ("sheet", "defined"): "okno nie ma już definicji w tabeli okien",
    ("sheet", "opened"): "okno nie jest już nigdzie otwierane",
    ("action", "defined"): "czynność nie ma już definicji w tabeli czynności",
    ("action", "used"): "czynność nie ma już przycisku (data-act) w kodzie",
    ("form", "defined"): "formularz nie ma już obsługi w tabeli formularzy",
    ("form", "used"): "formularz nie ma już data-form w kodzie",
    ("i18n", "used"): "tekst nie jest już użyty w kodzie",
    ("i18n", "dynamic"): "składanie kluczy z tego przedrostka zniknęło z kodu",
}

TYPE_PL = {
    "route": "ekrany (adresy)",
    "sheet": "okna",
    "action": "czynności",
    "form": "formularze",
    "i18n": "teksty (klucze)",
}

# --- screen groups (source file -> Polish screen name used in the app) -------

GROUPS = [
    "Szukaj części",
    "Karta części",
    "Sztuki",
    "Etykiety",
    "Pudełka",
    "Do dodania",
    "Odzysk",
    "Projekty",
    "Kamera stołu",
    "Tester układów",
    "Tester akumulatorów",
    "Ustawienia",
    "Powłoka (menu, pasek, wspólne)",
]
GROUP_OTHER = "Inne (nieprzypisane)"
GROUP_NONE = "Tylko w plikach tłumaczeń (bez użycia w kodzie)"

_FILE_GROUPS = [
    (r"find\.js", "Szukaj części"),
    (r"(card|inside|pins|review)\.js", "Karta części"),
    (r"units\.js", "Sztuki"),
    (r"labels\.js", "Etykiety"),
    (r"(boxes|boxwizard)\.js", "Pudełka"),
    (r"(add|series|thing|outbox-hub)\.js", "Do dodania"),
    (r"recovery\.js", "Odzysk"),
    (r"(projects|projwork|projboard|assembly|pick)\.js", "Projekty"),
    (r"(camera|cam-[\w-]+|viewfinder|phonecam|viewer)\.(js|html)", "Kamera stołu"),
    (r"tester\.js", "Tester układów"),
    (r"battery\.js", "Tester akumulatorów"),
    (r"(settings|modules|github-settings|welcome)\.js", "Ustawienia"),
    (r"(hub|core|fx|tips|i18n|sw)\.js|index\.html", "Powłoka (menu, pasek, wspólne)"),
]

# Routes whose screen is drawn from hub.js but belongs to a screen of its own.
_ROUTE_GROUPS = {
    "part": "Karta części",
    "unit": "Sztuki",
    "box": "Pudełka",
    "boxes": "Pudełka",
    "sort": "Pudełka",
    "add": "Do dodania",
    "manual": "Do dodania",
    "series": "Do dodania",
    "recovery": "Odzysk",
    "project": "Projekty",
    "projects": "Projekty",
    "pick": "Projekty",
    "assembly": "Projekty",
    "shopping": "Projekty",
    "settings": "Ustawienia",
    "welcome": "Ustawienia",
    "find": "Szukaj części",
    "assistant": "Ustawienia",  # the Assistant and History screens are drawn by settings.js
    "history": "Ustawienia",
}


def group_of(item: dict) -> str:
    """Polish screen name an item belongs to."""
    name, module = item["name"], item["module"]
    if item["type"] == "route":
        if name in _ROUTE_GROUPS:
            return _ROUTE_GROUPS[name]
        if name.startswith("module/camera"):
            return "Kamera stołu"
        if name.startswith("module/tester"):
            return "Tester układów"
        if name.startswith("module/battery"):
            return "Tester akumulatorów"
        if name.startswith("settings/"):
            return "Ustawienia"
    if not module:
        return GROUP_NONE
    base = module.rsplit("/", 1)[-1]
    for pattern, group in _FILE_GROUPS:
        if re.fullmatch(pattern, base):
            return group
    return GROUP_OTHER


# --- extraction ---------------------------------------------------------------


class Source:
    """One source file: text, character kinds and line numbers."""

    def __init__(self, rel: str, text: str):
        self.rel, self.text = rel, text
        self.is_js = rel.endswith(".js")
        self.kinds = js_kinds(self.text) if self.is_js else None
        self._starts = [0] + [m.end() for m in re.finditer("\n", self.text)]

    def line(self, pos: int) -> int:
        return bisect_right(self._starts, pos)

    def loc(self, pos: int) -> str:
        return f"{self.rel}:{self.line(pos)}"

    def code(self, pos: int) -> bool:
        """True unless the character at `pos` is inside a comment."""
        return self.kinds is None or self.kinds[pos] != "m"


def _new_inventory() -> dict:
    inv: dict = {t: {} for t in TYPES}
    inv["_dynamic"] = {"data-act": [], "data-form": [], "i18n": []}
    return inv


def _add(inv: dict, typ: str, name: str, role: str, loc: str, note: str = "") -> None:
    item = inv[typ].setdefault(
        name, {"type": typ, "name": name, "module": "", "roles": {}, "note": ""}
    )
    item["roles"].setdefault(role, [])
    if loc not in item["roles"][role]:
        item["roles"][role].append(loc)
    if note and not item["note"]:
        item["note"] = note


def _finish(inv: dict) -> dict:
    for typ in TYPES:
        for item in inv[typ].values():
            item["module"] = ""
            for role in ROLE_ORDER[typ]:
                if item["roles"].get(role):
                    item["module"] = item["roles"][role][0].rsplit(":", 1)[0]
                    break
            if not item["module"] and item["roles"]:
                first = next(iter(item["roles"].values()))
                item["module"] = first[0].rsplit(":", 1)[0] if ".json" not in first[0] else ""
    return inv


def _tables(src: Source, names: set[str]) -> list[tuple[str, int]]:
    """Own keys (name, line) of object literals assigned to / merged into `names`."""
    out: list[tuple[str, int]] = []
    starts = [
        m.end() - 1
        for m in re.finditer(r"^(?:export )?const (\w+)\s*=\s*\{", src.text, re.M)
        if m.group(1) in names
    ]
    starts += [
        m.end() - 1
        for m in re.finditer(r"\bObject\.assign\(\s*(\w+)\s*,\s*\{", src.text)
        if m.group(1) in names and src.kinds[m.start()] == "c"
    ]
    for at in starts:
        out += js_own_keys(src.text, src.kinds, at, js_closing(src.text, src.kinds, at))
    return out


_DATA_ATTR = {"data-act": "action", "data-form": "form"}


def _scan_attributes(inv: dict, src: Source) -> None:
    for attr, typ in _DATA_ATTR.items():
        for m in re.finditer(attr + r"""=(["'])([^"'\n]*)\1""", src.text):
            if not src.code(m.start()):
                continue
            value = m.group(2)
            if "${" in value or not value:
                inv["_dynamic"][attr].append((src.loc(m.start()), value))
            else:
                _add(inv, typ, value, "used", src.loc(m.start()))
    # core.js `tickBox('act', id, on)` draws a `data-act="act"` checkbox.
    for m in re.finditer(r"\btickBox\('([\w-]+)'", src.text):
        if src.code(m.start()):
            _add(inv, "action", m.group(1), "used", src.loc(m.start()))


def _hash_note(text: str) -> str:
    m = re.search(r"startsWith\('([^']+)'\)", text) or re.search(r"match\(/\^?(#.*?)/\)", text)
    m = m or re.search(r"/\^?(#.*?)/\.test", text)
    if not m:
        return ""
    note = m.group(1).replace("\\/", "/")
    note = re.sub(r"\(\?:.*?\)\??", "", note)
    for pattern, repl in ((r"\(\\d\+\)", "<nr>"), (r"\(\[A-Za-z\]\\d\+\)", "<kod>"), (r"\(\\w\+\)", "<x>")):
        note = re.sub(pattern, repl, note)
    return note.replace("(.*)", "…").replace("(", "").replace(")", "").replace("?", "")


def _scan_routes(inv: dict, src: Source) -> None:
    m = re.search(r"function currentRoute\(\)\s*\{", src.text)
    if m:
        end = js_closing(src.text, src.kinds, m.end() - 1)
        lines = src.text.split("\n")
        for r in re.finditer(r"return \{name:\s*'([\w-]+)'", src.text[m.end():end]):
            pos = m.end() + r.start()
            if src.kinds[pos] != "c":
                continue
            number = src.line(pos)
            here = lines[number - 1]
            note = _hash_note(here) or _hash_note(lines[number - 2])
            _add(inv, "route", r.group(1), "routed", src.loc(pos), note)
        for r in re.finditer(r"\broute\.key === '(\w+)'", src.text):
            if src.kinds[r.start()] == "c":
                _add(inv, "route", f"module/{r.group(1)}", "shown", src.loc(r.start()), "#/module/" + r.group(1))
        bench = re.search(r"^const BENCH = \{", src.text, re.M)
        if bench:
            at = bench.end() - 1
            for name, line in js_own_keys(src.text, src.kinds, at, js_closing(src.text, src.kinds, at)):
                _add(inv, "route", f"module/{name}", "routed", f"{src.rel}:{line}", "#/module/" + name)
    for r in re.finditer(r"\broute\.name === '([\w-]+)'", src.text):
        if src.kinds[r.start()] == "c":
            _add(inv, "route", r.group(1), "shown", src.loc(r.start()))
    # The camera module's own sub-screens (#/module/camera/<screen>).
    p = re.search(r"^function parse\(", src.text, re.M)
    if p and "cameraRender" in src.text:
        at = src.text.index("{", p.end())
        for r in re.finditer(r"\{screen:\s*'(\w+)'", src.text[at:js_closing(src.text, src.kinds, at)]):
            _add(inv, "route", f"module/camera/{r.group(1)}", "routed", src.loc(at + r.start()),
                 f"#/module/camera/{r.group(1)}")
    # Settings pages (#/settings/<group>).
    g = re.search(r"^const GROUPS = \[", src.text, re.M)
    if g:
        at = g.end() - 1
        for r in re.finditer(r"\['(\w+)',\s*'\w+'\]", src.text[at:js_closing(src.text, src.kinds, at)]):
            _add(inv, "route", f"settings/{r.group(1)}", "routed", src.loc(at + r.start()), f"#/settings/{r.group(1)}")


@lru_cache(maxsize=16)
def _json_key_lines(text: str) -> dict[str, int]:
    """{key: line} of one flat translation file."""
    data = json.loads(text)
    lines = {}
    for number, line in enumerate(text.split("\n"), 1):
        m = re.match(r'\s*"((?:[^"\\]|\\.)+)"\s*:', line)
        if m:
            lines[json.loads(f'"{m.group(1)}"')] = number
    return {k: lines.get(k, 1) for k in data}


def _load_json_keys(directory: Path) -> dict[str, dict[str, int]]:
    """{language: {key: line}} for every i18n/*.json."""
    return {
        path.stem: _json_key_lines(path.read_text(encoding="utf-8"))
        for path in sorted((directory / "i18n").glob("*.json"))
    }


_KEYLIKE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+")


def _scan_i18n(inv: dict, src: Source, keys: set[str], sorted_keys: list[str]) -> None:
    text, kinds = src.text, src.kinds
    # Every string literal that is exactly a defined key counts as a use: this
    # catches t('a.b'), ternaries t(x ? 'a' : 'b'), key tables and [href, icon, key].
    for run in re.finditer(r"s+", "".join(kinds)):
        literal = text[run.start():run.end()]
        if literal in keys and _KEYLIKE.fullmatch(literal):
            _add(inv, "i18n", literal, "used", src.loc(run.start()))
    # t('literal') for keys that are not defined anywhere (a missing text).
    for m in re.finditer(r"(?<![\w.$])t\(\s*(['\"])([A-Za-z0-9_.\-]+)\1", text):
        if kinds[m.start()] == "c":
            _add(inv, "i18n", m.group(2), "used", src.loc(m.start()))
    # Computed keys: t(`unit.state.${x}`) or t('unit.state.' + x) -> static prefix.
    prefixes = [
        (m.start(1), m.group(1))
        for m in re.finditer(r"`([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*\.)\$\{", text)
    ] + [
        (m.start(1), m.group(1))
        for m in re.finditer(r"""['"]([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*\.)['"]\s*\+""", text)
    ]
    for pos, prefix in prefixes:
        if kinds[pos] == "m":
            continue
        low = bisect_left(sorted_keys, prefix)
        high = bisect_left(sorted_keys, prefix + "\uffff")
        covered = sorted_keys[low:high]
        if not covered:
            continue
        loc = src.loc(pos)
        _add(inv, "i18n", prefix + "*", "dynamic", loc, f"{len(covered)} kluczy z tym przedrostkiem")
        inv["_dynamic"]["i18n"].append((loc, prefix, len(covered)))
        for key in covered:
            _add(inv, "i18n", key, "used", loc, "przez przedrostek " + prefix + "*")


class Keys:
    """The set of all translation keys of one directory (hashable by content)."""

    def __init__(self, keys):
        self.set = frozenset(keys)
        self.sorted = sorted(self.set)
        self._hash = hash(self.set)

    def __hash__(self):
        return self._hash

    def __eq__(self, other):
        return isinstance(other, Keys) and self.set == other.set


@lru_cache(maxsize=1024)
def _extract_file(rel: str, text: str, keys: Keys) -> tuple[dict, list]:
    """Everything one file contributes: (partial inventory, sheet-kind candidates).

    Depends only on the file text and the key set, so near-identical copies of
    the frontend (a test damages one file at a time) re-scan only what changed.
    """
    inv = _new_inventory()
    candidates: list[tuple[str, str]] = []
    src = Source(rel, text)
    _scan_attributes(inv, src)
    if not src.is_js:
        return inv, candidates
    for name, line in _tables(src, SHEET_TABLES):
        _add(inv, "sheet", name, "defined", f"{rel}:{line}")
    for name, line in _tables(src, FORM_TABLES):
        _add(inv, "form", name, "defined", f"{rel}:{line}")
    for _label, entries in js_action_tables_of(text):
        for name, line in entries:
            _add(inv, "action", name, "defined", f"{rel}:{line}")
    for m in re.finditer(r"""\bkind:\s*(['"])([^'"\n]+)\1""", text):
        if src.kinds[m.start()] != "c":
            continue
        before = text[max(0, m.start() - 120):m.start()]
        # `state.sheet = {kind: 'x'`, `sheet: {kind: 'x'`, `back = {...sheet, kind: 'x'`.
        if re.search(r"\b(?:[Ss]heet\w*|back|prev)\s*[=:]\s*\{\s*(?:\.\.\.[\w.?]+\s*,\s*)?$", before):
            candidates.append((m.group(2), src.loc(m.start())))
    _scan_routes(inv, src)
    _scan_i18n(inv, src, keys.set, keys.sorted)
    return inv, candidates


def build_inventory(directory: Path) -> dict:
    """The full inventory of one frontend directory (read-only; cached per file state)."""
    directory = Path(directory)
    stamp = tuple(
        (str(p), p.stat().st_mtime_ns, p.stat().st_size)
        for p in sorted(directory.rglob("*"))
        if p.is_file() and p.suffix in (".js", ".html", ".json")
    )
    return _build_cached(str(directory), stamp)


@lru_cache(maxsize=8)
def _build_cached(directory: str, stamp: tuple) -> dict:
    directory = Path(directory)
    inv = _new_inventory()
    json_keys = _load_json_keys(directory)
    keys = Keys(k for per in json_keys.values() for k in per)
    files = [
        (path.relative_to(directory).as_posix(), path.read_text(encoding="utf-8"))
        for path in sorted(directory.rglob("*"))
        if path.suffix in (".js", ".html") and path.is_file()
    ]
    candidates: list[tuple[str, str]] = []
    for rel, text in files:
        part, cands = _extract_file(rel, text, keys)
        candidates += cands
        for typ in TYPES:
            for name, item in part[typ].items():
                for role, locs in item["roles"].items():
                    for loc in locs:
                        _add(inv, typ, name, role, loc, item["note"])
        for attr, rows in part["_dynamic"].items():
            inv["_dynamic"][attr] += rows
    # A kind literal in a sheet assignment counts even when no table has it.
    for kind, loc in candidates:
        _add(inv, "sheet", kind, "opened", loc)
    # Kind literals that name a table entry count as "opened" too.
    sheet_names = set(inv["sheet"])
    for rel, text in files:
        if not rel.endswith(".js"):
            continue
        kinds = js_kinds(text)
        for m in re.finditer(r"""\bkind:\s*(['"])([^'"\n]+)\1""", text):
            if m.group(2) in sheet_names and kinds[m.start()] == "c":
                _add(inv, "sheet", m.group(2), "opened", f"{rel}:{text.count(chr(10), 0, m.start()) + 1}")
    # Translation files: every defined key, per language.
    for lang, per in json_keys.items():
        for key, line in per.items():
            _add(inv, "i18n", key, f"def:{lang}", f"i18n/{lang}.json:{line}")
    for rows in inv["_dynamic"].values():
        rows.sort()
    return _finish(inv)


# --- the intentional-changes file ------------------------------------------------


def load_ledger(path: Path) -> tuple[dict, list[dict]]:
    """({(type, name): entry}, problems). Malformed entries become problems."""
    problems: list[dict] = []
    entries: dict = {}
    if not Path(path).exists():
        return entries, [_problem("ledger", "", f"brak pliku {path}")]
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        rows = raw["entries"]
        assert isinstance(rows, list)
    except (ValueError, KeyError, AssertionError, TypeError) as error:
        return entries, [_problem("ledger", "", f"plik wpisów celowych jest uszkodzony: {error!r}")]
    for number, row in enumerate(rows, 1):
        label = f"wpis nr {number}"
        if not isinstance(row, dict):
            problems.append(_problem("ledger", label, f"{label}: to nie jest obiekt"))
            continue
        typ, name = row.get("type"), row.get("name")
        label = f"{typ}/{name}"
        bad = []
        if typ not in TYPES:
            bad.append(f"nieznany typ {typ!r} (dozwolone: {', '.join(TYPES)})")
        if not isinstance(name, str) or not name:
            bad.append("brak nazwy")
        if row.get("status") not in STATUSES:
            bad.append(f"nieznany status {row.get('status')!r} (dozwolone: {', '.join(STATUSES)})")
        if not re.fullmatch(r"P\d+[A-Z]?(\.\d+[a-z]?)?", str(row.get("proposal", ""))):
            bad.append("brak numeru propozycji (np. P3.2)")
        if not str(row.get("reason", "")).strip():
            bad.append("brak powodu (reason)")
        if bad:
            problems.append(_problem("ledger", label, f"wpis {label}: " + "; ".join(bad)))
            continue
        if (typ, name) in entries:
            problems.append(_problem("ledger", label, f"wpis {label} występuje dwa razy"))
            continue
        entries[(typ, name)] = row
    return entries, problems


def _problem(kind: str, name: str, message: str, where: str = "", typ: str = "") -> dict:
    return {"kind": kind, "type": typ, "name": name, "message": message, "where": where}


# --- comparison ---------------------------------------------------------------------


def _where(item: dict) -> str:
    for role in ROLE_ORDER[item["type"]]:
        if item["roles"].get(role):
            return item["roles"][role][0]
    first = next(iter(item["roles"].values()), [""])
    return first[0]


def compare(old: dict, new: dict, entries: dict) -> dict:
    """Errors and the classification of every item."""
    errors: list[dict] = []
    state: dict = {}  # (type, name) -> 'bez zmian' | STATUS_*
    new_only: list[dict] = []
    for typ in TYPES:
        for name, o in sorted(old[typ].items()):
            n = new[typ].get(name)
            entry = entries.get((typ, name))
            if entry:
                state[(typ, name)] = entry["status"]
                continue
            state[(typ, name)] = "bez zmian"
            if n is None:
                errors.append(_problem("missing", name, "brak w nowym interfejsie (nie ma wpisu „celowo”)", _where(o), typ))
                continue
            for role in o["roles"]:
                if role in n["roles"]:
                    continue
                if role.startswith("def:"):
                    text = f"klucz usunięty z i18n/{role[4:]}.json"
                else:
                    text = ROLE_TEXT.get((typ, role), f"w nowym brakuje: {role}")
                errors.append(_problem("missing", name, text + " (nie ma wpisu „celowo”)", o["roles"][role][0], typ))
        for name, n in sorted(new[typ].items()):
            if name not in old[typ]:
                new_only.append(n)
    for (typ, name), entry in sorted(entries.items()):
        label = f"wpis {typ}/{name}"
        if name not in old[typ]:
            errors.append(_problem("ledger", name, f"{label}: tej pozycji nie ma w starym interfejsie (wpis nieaktualny)", typ=typ))
            continue
        where = _where(old[typ][name])
        present = name in new[typ]
        target = entry.get("replaced_by")
        if entry["status"] == STATUS_REMOVED and present:
            errors.append(_problem("ledger", name, f"{label}: oznaczona jako usunięta, a w hub2 nadal istnieje", where, typ))
        if entry["status"] == STATUS_CHANGED and not present and not target:
            errors.append(_problem("ledger", name, f"{label}: zniknęła z hub2 — dopisz replaced_by albo zmień status na „{STATUS_REMOVED}”", where, typ))
        if target and target not in new[typ]:
            errors.append(_problem("ledger", name, f"{label}: replaced_by „{target}” nie istnieje w hub2", where, typ))
    return {"errors": errors, "state": state, "new_only": new_only}


def counts(old: dict, new: dict, result: dict) -> dict:
    out = {}
    for typ in TYPES:
        states = [s for (t, _), s in result["state"].items() if t == typ]
        out[typ] = {
            "old": len(old[typ]),
            "new": len(new[typ]),
            "unchanged": states.count("bez zmian"),
            "changed": states.count(STATUS_CHANGED),
            "removed": states.count(STATUS_REMOVED),
            "added": sum(1 for i in result["new_only"] if i["type"] == typ),
        }
    return out


# --- the Polish ledger ------------------------------------------------------------------

LIMITS = [
    "Automat porównuje **nazwy** (ekranów, okien, czynności, formularzy, tekstów), a nie to, co dana czynność robi. "
    "Czynność o tej samej nazwie, ale z inną treścią, przejdzie bez ostrzeżenia — od tego są pary zrzutów i ręczne sprawdzenie po każdym etapie.",
    "Nazwy składane w kodzie z kawałków (np. `'tst-' + coś`, szablon `data-act=\"${…}\"`) widać tylko wtedy, gdy ta sama nazwa "
    "występuje gdzieś w całości: w tabeli czynności, formularzy albo jako tekst w cudzysłowie. Lista miejsc, gdzie nazwa jest składana, jest niżej.",
    "Czynność wywołana z kodu bez przycisku (np. `ACTIONS['nazwa']()`, `dataset.act = …`) nie jest liczona jako „użyta”, "
    "ale jej definicja w tabeli jest liczona.",
    "Okno otwierane przez `state.sheet = {kind: zmienna}` (nazwa w zmiennej, nie w cudzysłowie) nie jest liczone jako „otwierane”; "
    "liczy się tylko wpis w tabeli okien i nazwy wpisane wprost.",
    "Nazwy ekranów bierze automat z funkcji rozpoznającej adres (`currentRoute`), z rysowania ekranu (`route.name === …`), "
    "z listy modułów stołu i z listy stron ustawień. Ekran dopisany innym sposobem (np. nowy plik z własnym nasłuchem `hashchange`) nie zostanie zauważony.",
    "Wgrywanie plików (`data-upload`, tabele `uploads`) nie jest spisywane — to osobny rodzaj elementu, poza zakresem tego spisu.",
    "Teksty modułu testera układów (funkcja `tt()`) przychodzą z serwera modułu przez API, nie z plików `i18n/*.json`, więc nie ma ich w spisie.",
    "Klucz tekstu liczy się jako użyty, gdy w kodzie występuje jako cały ciąg w cudzysłowie albo przez przedrostek składany w szablonie "
    "(`` `unit.state.${x}` `` obejmuje wszystkie klucze zaczynające się od `unit.state.`). Przedrostek obejmuje więc więcej kluczy, niż naprawdę wywoła.",
    "Nie sprawdzamy: stylów (CSS), wywołań serwera (API), kolejności elementów na ekranie, skrótów klawiszowych ani stanu zapamiętanego w przeglądarce.",
]


def _row(*cells: str) -> str:
    return "| " + " | ".join(c.replace("|", "\\|").replace("\n", " ") for c in cells) + " |"


def _status_text(typ: str, name: str, state: dict, entries: dict) -> tuple[str, str]:
    status = state.get((typ, name), "bez zmian")
    entry = entries.get((typ, name))
    if not entry:
        return "bez zmian", ""
    note = entry["reason"]
    if entry.get("replaced_by"):
        note += f" (zastąpiona przez: {entry['replaced_by']})"
    if status == STATUS_CHANGED:
        return f"zmieniona celowo ({entry['proposal']})", note
    return f"usunięta celowo ({entry['reason']})", f"propozycja {entry['proposal']}"


def _item_note(item: dict, typ: str) -> str:
    notes = []
    roles = item["roles"]
    if typ == "action":
        if "defined" not in roles:
            notes.append("bez wpisu w tabeli czynności (obsługa w osobnym oknie)")
        elif "used" not in roles:
            notes.append("nazwa składana w kodzie lub wywoływana bez przycisku")
    elif typ == "sheet" and "opened" not in roles:
        notes.append("nazwa okna składana w kodzie")
    elif typ == "form" and "used" not in roles:
        notes.append("bez data-form wprost w kodzie")
    elif typ == "route" and item["note"]:
        notes.append("adres " + item["note"])
    return "; ".join(notes)


def render_ledger(old: dict, new: dict, result: dict, entries: dict) -> str:
    state = result["state"]
    summary = counts(old, new, result)
    total = {k: sum(v[k] for v in summary.values()) for k in ("old", "new", "unchanged", "changed", "removed", "added")}
    out: list[str] = []
    w = out.append
    w("# Spis funkcji starego interfejsu i ich losu w nowym (hub2)")
    w("")
    w("> **Ten plik jest wygenerowany automatycznie — nie edytuj go ręcznie.** Źródłem są katalogi "
      "`pwa/hub/` (stary interfejs, zamrożony) i `pwa/hub2/` (nowy) oraz plik wpisów ręcznych "
      "`docs/zgodnosc-hub2-celowe.json`. Odświeżenie: `uv run python scripts/parity_hub2.py --write-ledger`.")
    w("")
    w("Do czego służy: po każdym etapie wdrożenia widać tu, czy w nowym interfejsie nie zginęła żadna "
      "funkcja starego. Każda pozycja ma jeden z trzech stanów: **bez zmian**, **zmieniona celowo** "
      "(z numerem propozycji) albo **usunięta celowo** (z powodem). Pozycja, która zniknęła bez wpisu, "
      "jest błędem i zatrzymuje test `tests/test_parity_hub2.py`.")
    w("")
    w("Sumy (stary → nowy):")
    w("")
    w(_row("Rodzaj", "W starym", "W nowym", "Bez zmian", "Zmienione celowo", "Usunięte celowo", "Nowe w hub2"))
    w(_row(*["---"] * 7))
    for typ in TYPES:
        c = summary[typ]
        w(_row(TYPE_PL[typ].capitalize(), str(c["old"]), str(c["new"]), str(c["unchanged"]), str(c["changed"]), str(c["removed"]), str(c["added"])))
    w(_row("**Razem**", str(total["old"]), str(total["new"]), str(total["unchanged"]), str(total["changed"]), str(total["removed"]), str(total["added"])))
    w("")
    w("## Jak zapisać celową zmianę")
    w("")
    w("Gdy jakiś etap świadomie zmienia albo usuwa funkcję starego interfejsu, zapisz to tak:")
    w("")
    w("1. Otwórz plik `docs/zgodnosc-hub2-celowe.json` (w repo `hobbylab-hub`).")
    w("2. Dopisz jeden wpis do listy `entries` — po jednym wpisie na każdą pozycję (czynność, okno, formularz, ekran albo klucz tekstu). "
      "Nazwę przepisz dokładnie z tabel poniżej.")
    w("3. Odśwież ten plik: `uv run python scripts/parity_hub2.py --write-ledger`.")
    w("4. Uruchom automat: `uv run python scripts/parity_hub2.py`. Ma napisać „Bez błędów”. Jeśli wypisze błąd, "
      "popraw wpis albo kod — nie omijaj sprawdzenia.")
    w("5. Zapisz oba pliki w jednym commicie: `docs/zgodnosc-hub2-celowe.json` i `docs/zgodnosc-hub2.md`.")
    w("")
    w("Pola wpisu:")
    w("")
    w(_row("Pole", "Znaczenie"))
    w(_row("---", "---"))
    w(_row("`type`", "`route` (ekran), `sheet` (okno), `action` (czynność), `form` (formularz) albo `i18n` (klucz tekstu)"))
    w(_row("`name`", "nazwa pozycji dokładnie tak, jak w tabelach poniżej; musi istnieć w starym interfejsie"))
    w(_row("`status`", f"`{STATUS_CHANGED}` albo `{STATUS_REMOVED}`"))
    w(_row("`proposal`", "numer propozycji z planu wdrożenia, np. `P3.2` (wymagany)"))
    w(_row("`reason`", "jedno zdanie po polsku: dlaczego (wymagane)"))
    w(_row("`replaced_by`", "tylko gdy pozycję przemianowano albo połączono z inną: nazwa nowej pozycji, która istnieje w hub2"))
    w("")
    w("Nazwy w przykładach są poglądowe; w prawdziwym wpisie użyj nazwy z tabel niżej.")
    w("")
    w("Przykład 1 — czynność działa w hub2 inaczej, na polecenie (pozycja nadal istnieje, tylko się zmieniła):")
    w("")
    w("```json")
    w('{"type": "action", "name": "cat-pick", "status": "zmieniona celowo", "proposal": "P3.2",')
    w(' "reason": "Wybór kategorii otwiera teraz listę zamiast okna."}')
    w("```")
    w("")
    w("Przykład 2 — czynność przemianowano (`replaced_by` musi być nazwą, która istnieje w hub2):")
    w("")
    w("```json")
    w('{"type": "action", "name": "find-clear", "status": "zmieniona celowo", "proposal": "P1.4",')
    w(' "reason": "Przycisk „Wyczyść” połączono z przyciskiem „Resetuj filtry”.", "replaced_by": "find-reset"}')
    w("```")
    w("")
    w("Przykład 3 — okno usunięto, bo nie jest już potrzebne:")
    w("")
    w("```json")
    w('{"type": "sheet", "name": "approve-all", "status": "usunięta celowo", "proposal": "P4.1",')
    w(' "reason": "Zatwierdzanie zbiorcze zastąpiono jednym przyciskiem bez okna potwierdzenia."}')
    w("```")
    w("")
    w("Wpis, który nie pasuje do stanu kodu (pozycji nie ma w starym interfejsie, status „usunięta” przy pozycji, "
      "która nadal jest w hub2, brak numeru propozycji albo powodu, nieznany status), automat zgłasza jako błąd.")
    w("")
    w("## Spis według ekranów")
    w("")
    grouped: dict[str, dict[str, list]] = {}
    for typ in TYPES:
        for item in old[typ].values():
            grouped.setdefault(group_of(item), {t: [] for t in TYPES})[typ].append(item)
    order = [g for g in GROUPS if g in grouped] + sorted(g for g in grouped if g not in GROUPS and g != GROUP_NONE)
    if GROUP_NONE in grouped:
        order.append(GROUP_NONE)
    w(_row("Ekran", "Ekrany", "Okna", "Czynności", "Formularze", "Klucze tekstów"))
    w(_row(*["---"] * 6))
    for g in order:
        w(_row(g, *[str(sum(1 for i in grouped[g][t] if not i["name"].endswith("*"))) for t in TYPES]))
    w("")
    for g in order:
        data = grouped[g]
        files = sorted({i["module"] for t in TYPES for i in data[t] if i["module"]})
        w(f"### {g}")
        w("")
        if files:
            w("Pliki: " + ", ".join(f"`{f}`" for f in files) + ".")
            w("")
        for typ in ("route", "sheet", "action", "form"):
            items = sorted(data[typ], key=lambda i: (i["module"], i["name"]))
            if not items:
                continue
            w(f"**{TYPE_PL[typ].capitalize()}** ({len(items)})")
            w("")
            w(_row("Nazwa", "Gdzie w starym", "Stan", "Uwaga"))
            w(_row(*["---"] * 4))
            for item in items:
                status, note = _status_text(typ, item["name"], state, entries)
                w(_row(f"`{item['name']}`", f"`{_where(item)}`", status, note or _item_note(item, typ)))
            w("")
        keys = data["i18n"]
        if keys:
            plain = [k for k in keys if not k["name"].endswith("*")]
            w(f"**Teksty (klucze)**: {len(plain)} kluczy" + (" użytych w tym ekranie." if g != GROUP_NONE else "."))
            w("")
            odd = [k for k in keys if _status_text("i18n", k["name"], state, entries)[0] != "bez zmian"]
            if odd:
                w(_row("Klucz", "Gdzie w starym", "Stan", "Uwaga"))
                w(_row(*["---"] * 4))
                for item in sorted(odd, key=lambda i: i["name"]):
                    status, note = _status_text("i18n", item["name"], state, entries)
                    w(_row(f"`{item['name']}`", f"`{_where(item)}`", status, note))
                w("")
            else:
                w("Wszystkie bez zmian.")
                w("")
    w("## Czego automat nie widzi")
    w("")
    for line in LIMITS:
        w(f"- {line}")
    w("")
    dyn = old["_dynamic"]
    if dyn["data-act"] or dyn["data-form"]:
        w("Miejsca w starym interfejsie, gdzie nazwa czynności lub formularza jest składana w kodzie (automat zna je tylko z tabel i z nazw wpisanych wprost):")
        w("")
        w(_row("Gdzie", "Zapis w kodzie"))
        w(_row("---", "---"))
        for attr in ("data-act", "data-form"):
            for loc, raw in dyn[attr]:
                w(_row(f"`{loc}`", f"`{attr}=\"{raw}\"`"))
        w("")
    if dyn["i18n"]:
        seen: dict[str, int] = {}
        for _loc, prefix, count in dyn["i18n"]:
            seen[prefix] = count
        w(f"Przedrostki kluczy tekstów składane w kodzie w starym interfejsie ({len(seen)}); każdy obejmuje wszystkie klucze o tym początku:")
        w("")
        w(", ".join(f"`{p}*` ({c})" for p, c in sorted(seen.items())))
        w("")
    w("## Nowe w hub2")
    w("")
    w("Pozycje, które są tylko w nowym interfejsie (nie ma ich w starym).")
    w("")
    new_only = result["new_only"]
    if not new_only:
        w("Brak.")
        w("")
    for typ in TYPES:
        items = sorted((i for i in new_only if i["type"] == typ), key=lambda i: i["name"])
        if not items:
            continue
        w(f"**{TYPE_PL[typ].capitalize()}** ({len(items)})")
        w("")
        w(_row("Nazwa", "Gdzie w hub2"))
        w(_row("---", "---"))
        for item in items:
            w(_row(f"`{item['name']}`", f"`{_where(item)}`"))
        w("")
    return "\n".join(out).rstrip("\n") + "\n"


# --- command line ------------------------------------------------------------------------


def _jsonable(inv: dict) -> dict:
    out = {t: sorted(inv[t].values(), key=lambda i: i["name"]) for t in TYPES}
    out["_dynamic"] = inv["_dynamic"]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--old", type=Path, default=OLD_DIR, help="old frontend directory")
    ap.add_argument("--new", type=Path, default=NEW_DIR, help="new frontend directory")
    ap.add_argument("--ledger", type=Path, default=LEDGER_JSON, help="intentional-changes JSON")
    ap.add_argument("--md", type=Path, default=LEDGER_MD, help="generated ledger markdown")
    ap.add_argument("--write-ledger", action="store_true", help="regenerate the markdown ledger")
    ap.add_argument("--check-ledger", action="store_true", help="fail when the markdown ledger is stale")
    ap.add_argument("--json", action="store_true", help="dump the full inventory as JSON")
    args = ap.parse_args(argv)

    old, new = build_inventory(args.old), build_inventory(args.new)
    entries, problems = load_ledger(args.ledger)
    result = compare(old, new, entries)
    errors = problems + result["errors"]

    if args.json:
        print(json.dumps({"old": _jsonable(old), "new": _jsonable(new), "errors": errors}, ensure_ascii=False, indent=1))
        return 1 if errors else 0

    c = counts(old, new, result)
    print("Zgodność nowego interfejsu ze starym")
    print(f"  stary: {args.old}\n  nowy:  {args.new}")
    print(f"{'rodzaj':<10}{'stary':>7}{'nowy':>7}{'bez zmian':>11}{'celowo zm.':>12}{'celowo usn.':>13}{'nowe':>6}")
    for typ in TYPES:
        v = c[typ]
        print(f"{typ:<10}{v['old']:>7}{v['new']:>7}{v['unchanged']:>11}{v['changed']:>12}{v['removed']:>13}{v['added']:>6}")
    other = [i for t in TYPES for i in old[t].values() if group_of(i) == GROUP_OTHER] if args.write_ledger else []
    if other:
        print(f"UWAGA: {len(other)} pozycji bez przypisanego ekranu (plik spoza listy w GROUPS): "
              + ", ".join(sorted({i['module'] for i in other})))

    exit_code = 0
    markdown = render_ledger(old, new, result, entries) if args.write_ledger or args.check_ledger else ""
    if args.write_ledger:
        args.md.write_text(markdown, encoding="utf-8")
        print(f"Zapisano spis: {args.md}")
    if args.check_ledger:
        current = args.md.read_text(encoding="utf-8") if args.md.exists() else None
        if current != markdown:
            print(f"BŁĄD spis {args.md} jest nieaktualny — uruchom: uv run python scripts/parity_hub2.py --write-ledger")
            exit_code = 1
    for e in errors:
        where = f" ({e['where']})" if e["where"] else ""
        kind = f"[{e['type']}] " if e["type"] else ""
        label = e["name"] if e["kind"] == "missing" else ""
        print(f"BŁĄD {kind}{label + ' — ' if label else ''}{e['message']}{where}")
    if errors:
        print(f"Błędów: {len(errors)}")
        return 1
    if exit_code == 0:
        print("Bez błędów.")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
