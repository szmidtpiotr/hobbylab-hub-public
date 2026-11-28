"""Wskazywanie pojemnika po nazwie, ścieżce albo kodzie `A/A1`.

Jedno miejsce, bo pytanie „który to pojemnik" pada i przy zatwierdzaniu
intake'u, i przy przypisywaniu rzeczy leżących luzem. Dwie kopie tej
logiki oznaczałyby, że `Kuweta A1` znaczy co innego w każdym narzędziu.

**Lokalizacji nigdy nie tworzymy** (ADR-017). Pojemnik istnieje fizycznie
albo nie istnieje; wymyślony w bazie to część „leżąca" tam, gdzie nikt jej
nie znajdzie.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from .store import Location, Store


class LocationError(RuntimeError):
    """Nie da się wskazać pojemnika, o który chodzi."""


def location_label(location: Location | None) -> str:
    if location is None:
        return "BEZ PRZYPISANIA — do rozłożenia przy sortowaniu"
    return location.label or "?"


def match_location(locations: Iterable[Location], wanted: str) -> Location | None:
    target = wanted.strip().casefold()
    locations = list(locations)
    for location in locations:
        # name, code, label: the same test as "target in {…}", the cheap ones first (P5.9)
        if (
            location.name.casefold() == target
            or location.code.casefold() == target
            or location.label.casefold() == target
        ):
            return location
    # A box keeps its own code ("T09") after it goes into another box and its
    # full code becomes "K03/T09"; a place chosen before that still means it
    # (2026-11-24: such a thing was saved with no place at all).
    own = [loc for loc in locations if loc.code.rsplit("/", 1)[-1].casefold() == target]
    return own[0] if len(own) == 1 else None


_CODE = re.compile(r"^[a-z]{1,2}\d+$")


@lru_cache(maxsize=8192)
def _words(text: str) -> frozenset[str]:
    """Words of a box name, folded, without the leading box code (`M03`).
    Memoised (pure; asked for every box per waiting card — P5.9)."""
    folded = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    words = re.findall(r"[a-z0-9]+", folded)
    if words and _CODE.match(words[0]):
        words = words[1:]
    return frozenset(words)


def find_box(locations: Iterable[Location], wanted: str) -> Location | None:
    """The existing box a name means — exactly (code, name, path) or, failing
    that, the only box whose name holds every word of `wanted`: „MOSFET” and
    „mosfet triaki” both mean „M03 MOSFET / TRIAKI”. Two or more boxes
    holding the words is no answer (better a new-box proposal than a wrong
    box). Recovery slots, full boxes and project boxes (ADR-048) never match
    by words."""
    locations = list(locations)
    exact = match_location(locations, wanted)
    if exact is not None:
        return exact
    want = _words(wanted)
    if not want:
        return None
    hits = [
        location
        for location in locations
        if not location.full
        and not location.project_box
        and not (location.path and location.path[0] == "Odzysk")
        and want <= _words(location.name)
    ]
    return hits[0] if len(hits) == 1 else None


def same_part_compartment(
    box: Location, locations: Iterable[Location], parts: Iterable[Any], name: str, mpn: str = ""
) -> dict[str, str] | None:
    """The compartment of `box` where this part already lies — the same name,
    or the same chip from another maker (`HCF4069BE` next to `CD4069UBE`).
    The lowest compartment wins. None: nothing alike in the box's compartments.
    Piotr, 2026-11-22: the assistant named the box only."""
    from .naming import chip_cores, normalize

    slots = {loc.id: loc for loc in locations if loc.parent_id == box.id}
    if not slots:
        return None
    key, cores = normalize(name), chip_cores(name) | chip_cores(mpn)
    if not key and not cores:
        return None  # no name, no chip: nothing can match (P5.9 — `box_has_room` asks this per box)
    found: list[tuple[bool, tuple, Location, str]] = []
    for part in parts:
        exact = bool(key) and normalize(part.name) == key
        if not exact and not cores & (chip_cores(part.name) | chip_cores(part.mpn)):
            continue
        for entry in part.stock:
            loc = slots.get(entry.location.id if entry.location else None)
            if loc is not None:
                order = tuple((0, int(b), "") if b.isdigit() else (1, 0, b) for b in loc.code.split("/"))
                found.append((not exact, order, loc, part.name))
    if not found:
        return None
    _, _, loc, part_name = min(found, key=lambda hit: hit[:2])
    return {"id": loc.id, "code": loc.code, "slot": loc.name, "part": part_name}


def _slot_order(code: str) -> tuple:
    return tuple((0, int(b), "") if b.isdigit() else (1, 0, b) for b in code.split("/"))


def _used_locations(parts: Iterable[Any]) -> set[int]:
    return {e.location.id for part in parts for e in part.stock if e.location and e.location.id is not None}


def known_place(
    locations: Iterable[Location], parts: Iterable[Any], name: str, mpn: str = "", skip_part: int | None = None,
    category: str = "",
) -> dict[str, Any] | None:
    """Where the inventory already keeps this thing, in any box: a part with
    the same name, else the same chip from another maker (`chip_cores`). The
    exact name wins, then the lowest place. Recovery slots and project boxes
    (ADR-048: a temporary container) are not a place. `box` is the name of
    the box the place belongs to. None: not known.

    The same chip counts only within the same `category`: a sensor module
    built on an LM393 is not a place for a bare LM393 (measured 2026-11-22;
    the lesson of ADR-019 — many modules share one chip).

    One rule for the Add screen and for Recovery (Piotr, 2026-11-22): "if I
    find something I already have, I should be told where to put it"."""
    from .naming import chip_cores, normalize
    from .recovery import ROOT as RECOVERY_ROOT

    key, cores = normalize(name), chip_cores(name) | chip_cores(mpn)
    if not key and not cores:
        return None  # no name, no chip: nothing can match
    by_id = {loc.id: loc for loc in locations}
    want_category = category.strip().casefold()
    found: list[tuple[bool, tuple, Location, str]] = []
    for part in parts:
        if part.id == skip_part:
            continue
        exact = bool(key) and normalize(part.name) == key
        if not exact and not cores & (chip_cores(part.name) | chip_cores(part.mpn)):
            continue
        theirs = part.category.name.casefold() if part.category else ""
        if not exact and (not want_category or theirs != want_category):
            continue
        for entry in part.stock:
            loc = by_id.get(entry.location.id if entry.location else None)
            if loc is None or loc.project_box or (loc.path and loc.path[0] == RECOVERY_ROOT):
                continue
            found.append((not exact, _slot_order(loc.code), loc, part.name))
    if not found:
        return None
    not_exact, _, loc, part_name = min(found, key=lambda hit: hit[:2])
    root = loc
    while root.parent_id is not None and root.parent_id in by_id:
        root = by_id[root.parent_id]
    return {"id": loc.id, "code": loc.code, "slot": loc.name if loc.parent_id is not None else "",
            "part": part_name, "box": root.name, "exact": not not_exact}


def place_in_box(
    box: Location, locations: Iterable[Location], parts: Iterable[Any], name: str, mpn: str = "",
    taken: Iterable[str] = (),
) -> dict[str, Any] | None:
    """Where in `box` a new thing goes: next to the same part
    (`same_part_compartment`), else the first empty compartment that no other
    waiting card has claimed (`taken`: compartment codes, any case). None: the
    box has no compartments, or none is free."""
    locations, parts = list(locations), list(parts)
    same = same_part_compartment(box, locations, parts, name, mpn)
    if same:
        return same
    used, claimed = _used_locations(parts), {code.casefold() for code in taken}
    free = sorted(
        (loc for loc in locations
         if loc.parent_id == box.id and loc.id not in used and loc.code.casefold() not in claimed),
        key=lambda loc: _slot_order(loc.code),
    )
    return {"id": free[0].id, "code": free[0].code, "slot": free[0].name, "free": True} if free else None


def box_has_room(box: Location, locations: Iterable[Location], parts: Iterable[Any], taken: Iterable[str] = ()) -> bool:
    """Not marked full, and — when it has compartments — one of them is empty.
    A project box (ADR-048) always has room: it is a temporary container."""
    if box.project_box:
        return True
    locations = list(locations)
    if box.full:
        return False
    if not any(loc.parent_id == box.id for loc in locations):
        return True
    return place_in_box(box, locations, parts, "", taken=taken) is not None


def box_for_category(
    locations: Iterable[Location], parts: Iterable[Any], category: str, exclude: Iterable[int | None] = (),
    taken: Iterable[str] = (), section: int | None = None,
) -> Location | None:
    """Another box for a thing whose proposed box has no room: the box that
    holds the most parts of the same category and still has room. Recovery
    boxes and project boxes (ADR-048) never. None: no such box — the person
    chooses."""
    from .recovery import ROOT as RECOVERY_ROOT

    locations, parts = list(locations), list(parts)
    by_id = {loc.id: loc for loc in locations}
    want, skip = category.strip().casefold(), set(exclude)
    if not want:
        return None
    count: dict[int, int] = {}
    for part in parts:
        if not part.category or part.category.name.casefold() != want:
            continue
        for entry in part.stock:
            loc = by_id.get(entry.location.id if entry.location else None)
            while loc is not None and loc.parent_id is not None:
                loc = by_id.get(loc.parent_id)  # a compartment counts for its box
            if loc is not None:
                count[loc.id] = count.get(loc.id, 0) + 1
    # Only boxes of the thing's own section (ADR-044): a drone part never
    # lands among the resistors because a box there happens to have room.
    of_box = box_sections(locations, parts) if section is not None else {}
    for box_id, _n in sorted(count.items(), key=lambda kv: -kv[1]):
        box = by_id[box_id]
        if box_id in skip or box.project_box or (box.path and box.path[0] == RECOVERY_ROOT):
            continue
        if section is not None and not box_fits(of_box.get(box_id), section):
            continue
        if box_has_room(box, locations, parts, taken):
            return box
    return None


# --- another place when the proposed one is no good (P5.6, P5.7, ADR-047) ---------
#
# Measured on live 2026-11-26: a switching regulator proposed for "M04
# STABILIZATORY TO-220" (full) was moved by `box_for_category` to "M10 PAMIĘCI"
# — the box holding most "Układy scalone". A broad category is no key for a
# substitute. The rules below judge "related" by the box NAME the assistant
# gave, never by category counts, and say nothing rather than something silly.

# Words that carry no family: connectors and catch-all box words.
_STOP = frozenset("i oraz z ze do na w we dla od po a lub the and of for".split())
_GENERIC = frozenset(
    "moduly modul uklady uklad elementy element czesci czesc rozne inne mix zestaw zestawy "
    "akcesoria drobne pudelko nowe nowy male duze".split()
)
_MOUNT = frozenset({"smd", "smt", "tht", "przewlekane"})
_PACKAGE = re.compile(
    r"^(?:to|sot|sod|soic|so|dip|pdip|sop|ssop|tssop|msop|qfn|qfp|lqfp|tqfp|dpak|d2pak|ipak|sma|smb|smc|do|hc)"
    r"\d+[a-z0-9]*$|^\d{4}$"
)
_LEAD = re.compile(r"^\s*([A-Za-z]{1,2})(\d{1,3})(?:\s+(.*))?$")
_TAIL_NUMBER = re.compile(r"^(.*\S)\s+(\d{1,2})$")


@lru_cache(maxsize=16384)
def _fold(text: str) -> str:
    folded = unicodedata.normalize("NFKD", (text or "").casefold().replace("ł", "l"))
    return "".join(c for c in folded if not unicodedata.combining(c))


def _tokens(text: str) -> list[str]:
    """Folded words of a box name without its leading code; "TO-220" stays one
    word ("to220"), "SMD / PWM" is two."""
    return list(_tokens_cached(text or ""))


@lru_cache(maxsize=8192)
def _tokens_cached(text: str) -> tuple[str, ...]:
    raw = [w for w in re.split(r"[\s/,;+()|]+", _fold(text)) if w]
    if raw and _CODE.match(raw[0]):
        raw = raw[1:]
    return tuple(tok for tok in (re.sub(r"[^a-z0-9]", "", w) for w in raw) if tok)


def name_words(text: str) -> tuple[set[str], set[str], set[str]]:
    """A box name split into (family words, package words, mounting words).
    Stop-words, catch-all words ("MODUŁY", "RÓŻNE") and a short number (the
    "2" of a continuation box) are dropped."""
    family, package, mount = _name_words(text or "")
    return set(family), set(package), set(mount)


@lru_cache(maxsize=8192)
def _name_words(text: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    family, package, mount = set(), set(), set()
    for tok in _tokens(text):
        if tok in _STOP or tok in _GENERIC or (tok.isdigit() and len(tok) <= 2):
            continue
        if tok in _MOUNT:
            mount.add("tht" if tok == "przewlekane" else "smd" if tok == "smt" else tok)
        elif _PACKAGE.match(tok):
            package.add(tok)
        elif len(tok) >= 2:
            family.add(tok)
    return frozenset(family), frozenset(package), frozenset(mount)


def _alike(a: str, b: str) -> bool:
    """The same word, or one a longer form of the other ("stabilizator" /
    "stabilizatory", "to220" / "to2207") — at least five letters in common."""
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 5 and long_.startswith(short)


def _shared(mine: set[str], theirs: set[str]) -> list[str]:
    return sorted(w for w in mine if any(_alike(w, t) for t in theirs))


def _split_code(name: str) -> tuple[str, str, str]:
    """"M04 STABILIZATORY TO-220" → ("M", "04", "STABILIZATORY TO-220");
    a name without a code → ("", "", name)."""
    m = _LEAD.match(name or "")
    if m and m.group(3):
        return m.group(1).upper(), m.group(2), m.group(3).strip()
    return "", "", (name or "").strip()


_RECOVERY_ROOT: str | None = None


def _recovery_root() -> str:
    """`recovery.ROOT`, imported once (a function-level import per call cost
    a quarter of a million import lookups per listing — P5.9)."""
    global _RECOVERY_ROOT
    if _RECOVERY_ROOT is None:
        from .recovery import ROOT

        _RECOVERY_ROOT = ROOT
    return _RECOVERY_ROOT


def _is_box(loc: Location, by_id: dict[int | None, Location]) -> bool:
    """A box, not a compartment of one, and not a recovery place."""
    if loc.path and loc.path[0] == _recovery_root():
        return False
    parent = by_id.get(loc.parent_id)
    return parent is None or not (parent.layout or loc.name.strip().isdigit())


def next_box_code(locations: Iterable[Location], letters: str) -> str:
    """"M31" for the letter M: one past the highest number in use — the box
    wizard's rule (owner, 2026-11-21), so the name and the wizard agree."""
    letters = (letters or "").upper()
    if not letters:
        return ""
    pattern = re.compile(rf"^{re.escape(letters)}(\d+)$", re.IGNORECASE)
    top = 0
    for loc in locations:
        for candidate in (loc.code.rsplit("/", 1)[-1], (loc.name.split() or [""])[0]):
            m = pattern.match(candidate)
            if m:
                top = max(top, int(m.group(1)))
    return f"{letters}{top + 1:02d}"


def continuation_name(locations: Iterable[Location], reference: str) -> dict[str, str]:
    """The next box of the same family, named by the inventory's convention:
    "M01 TRANZYSTORY NPN" → "M30 TRANZYSTORY NPN 2" (next free M code).
    A trailing number is a continuation number only when the box without it
    exists ("…NPN 2" next to "…NPN" → "…NPN 3"); "DIODY LED 5" alone stays a
    name and becomes "DIODY LED 5 2". A name without a code gets no code —
    the wizard offers the letters."""
    locations = list(locations)
    by_id = {loc.id: loc for loc in locations}
    letters, _num, rest = _split_code(reference)
    # A project box (ADR-048) is no family: its name never numbers a continuation.
    rests = [_split_code(loc.name)[2] for loc in locations if _is_box(loc, by_id) and not loc.project_box]
    folded = {_fold(r) for r in rests}
    stem = rest
    tail = _TAIL_NUMBER.match(rest)
    if tail and _fold(tail.group(1)) in folded:
        stem = tail.group(1)
    top = 1
    for other in rests:
        if _fold(other) == _fold(stem):
            continue
        m = _TAIL_NUMBER.match(other)
        if m and _fold(m.group(1)) == _fold(stem):
            top = max(top, int(m.group(2)))
    code = next_box_code(locations, letters) if letters else ""
    return {"code": code, "name": f"{code} {stem} {top + 1}".strip()}


def related_boxes(
    locations: Iterable[Location], parts: Iterable[Any], reference: str, *,
    package: str = "", mount: str = "", section: int | None = None,
    exclude: Iterable[int | str] = (), taken: Iterable[str] = (), of_box: dict[int, int | None] | None = None,
) -> list[dict[str, Any]]:
    """Existing boxes that genuinely fit a thing meant for the box `reference`
    (a name; the box may not exist): best first, empty when nothing fits.

    A box fits when its name shares a family word with the reference
    ("STABILIZATORY SMD / PWM" ~ "STABILIZATORY TO-220"; "PAMIĘCI" shares
    nothing), or — for a box named only by a package ("M20 TO-220") — the
    package. Catch-all words never count. Only boxes with room, of the
    thing's section (ADR-044), never recovery, never `exclude` (ids or names).
    Order: the family's own continuation ("…TO-220 2"), more shared words, a
    shared package, matching mounting, the code."""
    locations, parts = list(locations), list(parts)
    by_id = {loc.id: loc for loc in locations}
    skip_ids = {x for x in exclude if isinstance(x, int)}
    skip_names = {_fold(x).strip() for x in exclude if isinstance(x, str)}
    ref_family, ref_package, ref_mount = name_words(reference)
    want_package = ref_package | {t for t in _tokens(package) if _PACKAGE.match(t)}
    want_mount = {m for m in name_words(mount)[2]} or ref_mount
    ref_rest = _split_code(reference)[2]
    ref_tail = _TAIL_NUMBER.match(ref_rest)
    ref_stem = _fold(ref_tail.group(1) if ref_tail else ref_rest)
    ref_box = match_location(locations, reference) if reference else None
    if section is not None and of_box is None:
        of_box = box_sections(locations, parts)
    found: list[tuple[tuple, dict[str, Any]]] = []
    for box in locations:
        if not _is_box(box, by_id) or box.project_box or box.id in skip_ids or (ref_box is not None and box.id == ref_box.id):
            continue
        if _fold(box.name).strip() in skip_names or (box.code and _fold(box.code) in skip_names):
            continue
        family, packages, mounts = name_words(box.name)
        shared = _shared(ref_family, family)
        same_package = _shared(want_package, packages)
        if not shared and not (same_package and not family):
            continue
        if section is not None and not box_fits((of_box or {}).get(box.id), section):
            continue
        if not box_has_room(box, locations, parts, taken):
            continue
        rest = _split_code(box.name)[2]
        tail = _TAIL_NUMBER.match(rest)
        continuation = bool(ref_stem) and _fold(tail.group(1) if tail else rest) == ref_stem
        conflict = bool(want_mount and mounts and not want_mount & mounts)
        why = (
            f"ciąg dalszy pudełka „{reference}”" if continuation
            else f"wspólne: {', '.join(shared)}" if shared
            else f"obudowa {', '.join(same_package).upper()}"
        )
        found.append((
            (not continuation, -len(shared), -len(same_package), conflict, _slot_order(box.code)),
            {"box": box, "shared": shared, "package": same_package, "why": why},
        ))
    return [entry for _key, entry in sorted(found, key=lambda kv: kv[0])]


def _box_entries(
    box: Location, locations: list[Location], parts: list[Any], name: str, mpn: str,
    taken: set[str], source: str, why: str,
) -> list[dict[str, Any]]:
    """Every place in `box` a new thing could go, in order: the compartment
    where the same part lies, then the empty ones; a box without
    compartments is one place (unless marked full)."""
    slots = [loc for loc in locations if loc.parent_id == box.id]
    base = {"kind": "existing", "source": source, "box_id": box.id, "box": box.name, "why": why}
    full = box.full and not box.project_box  # a project box is never full (ADR-048)
    if not slots:
        return [] if full else [{**base, "id": box.id, "code": box.code, "slot": "", "free": False, "part": ""}]
    if full:
        return []
    out: list[dict[str, Any]] = []
    same = same_part_compartment(box, locations, parts, name, mpn)
    if same:
        out.append({**base, "id": same["id"], "code": same["code"], "slot": same["slot"], "free": False,
                    "part": same["part"]})
    used = _used_locations(parts)
    for loc in sorted(slots, key=lambda x: _slot_order(x.code)):
        if loc.id in used or loc.code.casefold() in taken or (same and loc.id == same["id"]):
            continue
        out.append({**base, "id": loc.id, "code": loc.code, "slot": loc.name, "free": True, "part": ""})
    return out


def place_walk(
    locations: Iterable[Location], parts: Iterable[Any], *, hint: str, name: str = "", mpn: str = "",
    section: int | None = None, package: str = "", mount: str = "", known: dict[str, Any] | None = None,
    taken: Iterable[str] = (), exclude: Iterable[int | str] = (), limit: int = 10,
    of_box: dict[int, int | None] | None = None,
) -> dict[str, Any]:
    """Where this one thing could go, in order, without the places rejected so
    far (`exclude`: location ids — a compartment or a whole box — and box
    names, also of a new box). Stateless: the caller keeps `exclude`.

    The order: where the inventory already keeps it (`known`), the places in
    the box the assistant named (`hint`), a new box — the assistant's name
    when that box does not exist, else the family's continuation — then the
    related boxes (`related_boxes`) with their places. When the last
    rejected id is a place in a box, that box's next places come first.

    `reason` says why the assistant's box is no place now: "full",
    "missing" (no such box), "other_section" (ADR-044), "project" (a project
    box, ADR-048: a temporary container, never a target), "" (it is fine).

    `of_box`: `box_sections(locations, parts)` when the caller has it already
    (one listing asks for many cards); computed here otherwise."""
    locations, parts = list(locations), list(parts)
    exclude = list(exclude)
    hint = (hint or "").strip()
    by_id = {loc.id: loc for loc in locations}
    taken_set = {code.casefold() for code in taken}
    if section is None:
        of_box = {}
    elif of_box is None:
        of_box = box_sections(locations, parts)
    box = find_box([loc for loc in locations if _is_box(loc, by_id)], hint) if hint else None
    reason, why = "", ""
    if hint and box is None:
        reason, why = "missing", f"pudełka „{hint}” nie ma"
    elif box is not None and box.project_box:
        reason, why = "project", f"{box.code} to pudełko projektu — miejsce tymczasowe"
    elif box is not None and section is not None and not box_fits(of_box.get(box.id), section):
        reason, why = "other_section", f"{box.code} jest innego działu"
    elif box is not None and not box_has_room(box, locations, parts, taken_set):
        reason, why = "full", f"{box.code} pełne"

    walk: list[dict[str, Any]] = []
    if known:
        root = by_id.get(known["id"])
        while root is not None and root.parent_id in by_id and not _is_box(root, by_id):
            root = by_id[root.parent_id]
        walk.append({"kind": "existing", "source": "known", "id": known["id"], "box_id": root.id if root else known["id"],
                     "box": known.get("box") or (root.name if root else ""), "code": known["code"],
                     "slot": known.get("slot") or "", "free": False, "part": known.get("part") or "",
                     "why": f"tu leży {known.get('part') or 'ta część'}"})
        if root is not None and root is not box:
            walk += [e for e in _box_entries(root, locations, parts, name, mpn, taken_set, "known", "pudełko, w którym "
                     "leży ta część") if e["id"] != known["id"]]
    if box is not None and reason in ("", "full"):
        walk += _box_entries(box, locations, parts, name, mpn, taken_set, "assistant", "pudełko od asystenta")
    if reason == "missing":
        letters, number, _rest = _split_code(hint)
        walk.append({"kind": "new", "source": "assistant", "code": f"{letters}{number}", "name": hint, "of": "",
                     "why": "nowe pudełko — nazwa od asystenta"})
    elif box is not None and reason not in ("other_section", "project"):
        cont = continuation_name(locations, box.name)
        walk.append({"kind": "new", "source": "continuation", **cont, "of": box.name,
                     "why": f"nowe pudełko — ciąg dalszy „{box.name}”"})
    # A project box's name says nothing about the family of what lies in it.
    for rel in [] if reason == "project" else related_boxes(
            locations, parts, box.name if box is not None else hint, package=package,
            mount=mount, section=section, taken=taken_set, of_box=of_box or None):
        walk += _box_entries(rel["box"], locations, parts, name, mpn, taken_set, "related", rel["why"])

    skip_ids = {x for x in exclude if isinstance(x, int)}
    skip_names = {_fold(x).strip() for x in exclude if isinstance(x, str) and x.strip()}

    def rejected(entry: dict[str, Any]) -> bool:
        if entry["kind"] == "new":
            return _fold(entry["name"]).strip() in skip_names
        return (entry["id"] in skip_ids or entry["box_id"] in skip_ids
                or _fold(entry["box"]).strip() in skip_names)

    seen: set[Any] = set()
    out: list[dict[str, Any]] = []
    for entry in walk:
        key = ("new", _fold(entry["name"])) if entry["kind"] == "new" else entry["id"]
        if key in seen or rejected(entry):
            continue
        seen.add(key)
        out.append(entry)
    # "Another place" after a taken compartment: the next one in that box first.
    last = next((x for x in reversed(exclude) if isinstance(x, int)), None)
    if last is not None and last in by_id:
        here = by_id[last]
        home = here.parent_id if not _is_box(here, by_id) else here.id
        out = [e for e in out if e.get("box_id") == home] + [e for e in out if e.get("box_id") != home]
    return {"hint": hint, "box_id": box.id if box is not None else None, "box": box.name if box is not None else "",
            "reason": reason, "why": why, "alternatives": out[: max(1, limit)]}


def card_alternatives(walk: dict[str, Any]) -> dict[str, Any] | None:
    """What a waiting card shows when the assistant's box is no place: at most
    two rows — a new box, then the best related existing box — with the
    reason. None when the assistant's box is fine."""
    if not walk["reason"]:
        return None
    rows: list[dict[str, Any]] = []
    new = next((e for e in walk["alternatives"] if e["kind"] == "new"), None)
    if new:
        rows.append(new)
    related = next((e for e in walk["alternatives"] if e["kind"] == "existing" and e["source"] == "related"), None)
    if related:
        rows.append(related)
    return {"hint": walk["hint"], "box_id": walk["box_id"], "box": walk["box"], "reason": walk["reason"],
            "why": walk["why"], "alternatives": rows}


async def resolve_location(store: Store, wanted: str) -> Location | None:
    """Znajdź lokalizację. Pusta wartość znaczy „jeszcze nieprzypisane".

    Stan bez pojemnika jest w magazynie pełnoprawny, więc „mam, ale nie wiem
    gdzie" to stan, a nie brak danych (ADR-017). Nieznana nazwa to co innego
    niż pusta — i kończy się błędem.
    """
    wanted = (wanted or "").strip()
    if not wanted:
        return None

    locations = await store.list_locations()
    found = match_location(locations, wanted)
    if found is not None:
        return found

    if not locations:
        # Stan normalny na początku (ADR-017): pudeł jeszcze nie ma, bo
        # struktura wyłoni się dopiero ze spisanego zbioru. Podpowiedź
        # z dyktowania („kuweta B3") jest wtedy planem, nie faktem.
        raise LocationError(
            f"W Part-DB nie ma jeszcze żadnej lokalizacji, więc {wanted!r} "
            "nie istnieje. Zapisz bez lokalizacji (pusty `location`) — "
            "„mam, ale nie wiem gdzie” to poprawny stan (ADR-017). "
            "Pojemniki zakłada się w UI Part-DB przy sortowaniu."
        )

    known = ", ".join(sorted(location.code for location in locations))
    raise LocationError(
        f"Nie ma lokalizacji {wanted!r}. Istniejące: {known}. "
        "Pojemników nie wymyślamy — nową zakłada się w UI Part-DB."
    )


# --- which section a box is for (ADR-044) ------------------------------------------


def box_sections(locations: Iterable[Location], parts: Iterable[Any]) -> dict[int, int | None]:
    """The section every box is for, by box id. In order: what the person set
    on the box, what is set on a box it sits in, and — when nobody said — the
    section most of the things lying in it (compartments included) belong to.
    None: an empty box nobody labelled; it fits anything. A project box
    (ADR-048) is None too — it takes things of every section, and what lies
    in it says nothing about the box it sits in."""
    locations = list(locations)
    by_id = {loc.id: loc for loc in locations}

    def root_of(loc: Location) -> Location:
        seen = 0
        while loc.parent_id is not None and loc.parent_id in by_id and seen < 20:
            loc, seen = by_id[loc.parent_id], seen + 1
        return loc

    def said(loc: Location) -> int | None:
        seen = 0
        while loc is not None and seen < 20:
            if loc.section_id is not None:
                return loc.section_id
            loc, seen = by_id.get(loc.parent_id), seen + 1
        return None

    votes: dict[int, dict[int, int]] = {}
    for part in parts:
        section = getattr(part, "section", None)
        if section is None or section.id is None:
            continue
        for entry in part.stock:
            loc = by_id.get(entry.location.id if entry.location else None)
            if loc is None or loc.project_box:
                continue
            tally = votes.setdefault(root_of(loc).id, {})
            tally[section.id] = tally.get(section.id, 0) + 1
    out: dict[int, int | None] = {}
    for loc in locations:
        if loc.project_box:
            out[loc.id] = None
            continue
        own = said(loc)
        if own is None:
            tally = votes.get(root_of(loc).id)
            own = max(tally.items(), key=lambda kv: kv[1])[0] if tally else None
        out[loc.id] = own
    return out


def category_section(categories: Iterable[Any], sections: Iterable[Any], name: str) -> int | None:
    """The section of a category given by name or path — also of one that does
    not exist yet: "Section → Category" names it, any other new name lands in
    the first section. None only on a store without sections."""
    from .naming import normalize

    sections = list(sections)
    if not sections:
        return None
    wanted = normalize(name or "")
    for category in categories:
        if wanted and wanted in (normalize(category.name), normalize(" → ".join(category.path))):
            return category.section_id
    head, sep, tail = (name or "").partition("→")
    if sep and tail.strip():
        for section in sections:
            if normalize(section.name) == normalize(head):
                return section.id
    return sections[0].id


def box_fits(box_section: int | None, wanted: int | None) -> bool:
    """A thing of section `wanted` may go into a box of `box_section`: the
    same section, or a box nobody uses or labelled yet."""
    return wanted is None or box_section is None or box_section == wanted


async def fit_box_hint(store: Store, hint: str, category: str) -> tuple[str, str]:
    """A proposed box checked against the thing's section (ADR-044):
    `(the hint to keep, why it changed)`. A box of another section is replaced
    by the box of the right section that holds most things of the category,
    or dropped — the person then chooses. A name of a box that does not exist
    yet is kept: it is a new box for the family."""
    hint = (hint or "").strip()
    if not hint:
        return "", ""
    try:
        sections = await store.list_sections()
    except Exception:  # noqa: BLE001 — a store without sections
        return hint, ""
    if len(sections) < 2:
        return hint, ""
    locations = await store.list_locations()
    box = find_box(locations, hint)
    if box is None:
        return hint, ""
    parts = await store.list_parts()
    wanted = category_section(await store.list_categories(), sections, category)
    of_box = box_sections(locations, parts)
    if box_fits(of_box.get(box.id), wanted):
        return hint, ""
    names = {section.id: section.name for section in sections}
    why = (
        f"pudełko „{box.name}” jest działu „{names.get(of_box.get(box.id), '?')}”, "
        f"a rzecz należy do działu „{names.get(wanted, '?')}”"
    )
    other = box_for_category(locations, parts, category.rpartition("→")[2].strip(), exclude={box.id}, section=wanted)
    if other is not None:
        return other.name, f"{why} — zamienione na „{other.name}”"
    return "", f"{why} — bez propozycji pudełka (podaj pudełko tego działu albo nazwę nowego)"

