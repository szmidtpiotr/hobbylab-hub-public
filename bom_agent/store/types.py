"""Inventory types shared by the whole application (stage 1 of the HobbyLab Hub plan).

These are *our* shapes, not Part-DB's. Every module that reads or writes the
inventory works with them; only a store implementation (today
`store/partdb.py`) knows how they are kept underneath. Field names follow the
target data model in `docs/PLAN.md`, so the own-database implementation in
stage 2 can fill them directly.

Workarounds that live in Part-DB today (mount type and "no datasheet" as tags,
bag number in the lot comment, rating and tester measurement as parameter
groups) are already unpacked here into proper fields.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property, lru_cache
from typing import Any, TypedDict

# A part marked by hand "a datasheet does not exist" (wires, heatsinks…). On
# Part-DB it is a tag with this name; our store keeps the tag for the same text.
NO_DATASHEET_TAG = "datasheet-nie-dotyczy"


class _Keep:
    """Marker for "leave this field as it is" in update operations."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "KEEP"


KEEP: Any = _Keep()


class Accuracy(StrEnum):
    """How well the amount of one stock entry is known (ADR-007)."""

    EXACT = "exact"  # counted piece by piece
    APPROX = "approx"  # estimated bucket, e.g. "~200"
    PRESENT = "present"  # "there are some", not even estimated


class PartChanges(TypedDict, total=False):
    """Fields of a part to change; a missing key means "leave it"."""

    name: str
    description: str
    notes: str
    needs_review: bool
    category_id: int
    mpn: str
    manufacturer: str  # by name; created when unknown, "" clears
    package: str  # by name; created when unknown, "" clears
    mount: str  # "SMD", "THT" or "" (none)
    datasheet_na: bool
    params: str  # free text "50 V, X7R"; "" removes it


class MediaKind(StrEnum):
    PHOTO = "photo"
    DATASHEET = "datasheet"
    OTHER = "other"


# "M07", "W2", "S12": one or two capital letters and digits (ADR-038).
LEADING_CODE = re.compile(r"^[A-Z]{1,2}\d{1,3}$")


def location_code(path: Sequence[str]) -> str:
    """`("Karton A", "Kuweta A1")` → `"A/A1"`.

    Memoised on the path (a pure function of the names): place lookups ask
    for `Location.code` of every box for every waiting card — half a million
    calls per listing before (P5.9, measured 2026-11-26)."""
    return _location_code(tuple(path))


@lru_cache(maxsize=16384)
def _location_code(path: tuple[str, ...]) -> str:
    """The uncached rule behind `location_code`.

    Takes the last word of every level, because the box naming scheme puts the
    position code there ("Kuweta **A1**"). A level whose last word does not look
    like a code (longer than four characters) stays whole — readability beats
    brevity.
    """
    parts = []
    for level in path:
        level = level.strip()
        if not level:
            continue
        words = level.split()
        # A name that starts with a box code ("M07 TRANZYSTORY NPN", ADR-038)
        # keeps that code; the label shows the code first.
        if len(words) > 1 and LEADING_CODE.match(words[0]):
            parts.append(words[0])
            continue
        token = words[-1]
        parts.append(token if len(token) <= 4 else level)
    return "/".join(parts) if parts else "?"


class SectionMode(StrEnum):
    """What matters about the things of a section (ADR-044)."""

    QUANTITY = "quantity"  # how many there are (parts, consumables)
    CAPABILITY = "capability"  # what the thing can do (tools, instruments)


@dataclass(frozen=True)
class Section:
    """A group of categories above the category tree (ADR-044): parts, tools,
    models… The user makes their own."""

    id: int | None
    name: str
    mode: SectionMode = SectionMode.QUANTITY
    # Things of this section are stock a project may take from.
    for_projects: bool = True
    position: int = 0


@dataclass(frozen=True)
class CategoryRef:
    id: int | None
    name: str = ""
    path: tuple[str, ...] = ()  # from the root down to this category

    @property
    def label(self) -> str:
        """Full path when known, otherwise the name."""
        return " → ".join(self.path) if self.path else self.name


@dataclass(frozen=True)
class Category:
    id: int | None
    name: str
    parent_id: int | None = None
    path: tuple[str, ...] = ()  # from the root down to this category
    ref: str = ""  # the store's own reference, shown to the agent as is
    # The section this category belongs to: its own, else its parent's, else
    # the first section. `own_section_id` is what the category itself says.
    section_id: int | None = None
    own_section_id: int | None = None


@dataclass(frozen=True)
class LocationRef:
    """Where a stock entry lies, as seen from the entry: a box (id and, when
    known, its path) or another thing it is mounted in (ADR-044) — then `id`
    is None, `host_part_id` names the thing and `path` holds its name, so
    every "where is it" in the app reads sensibly without knowing about hosts."""

    id: int | None
    path: tuple[str, ...] = ()  # from the root down to this box
    host_part_id: int | None = None

    @property
    def known(self) -> bool:
        return bool(self.path)

    @property
    def mounted(self) -> bool:
        return self.host_part_id is not None

    @property
    def code(self) -> str:
        if self.mounted:
            return self.label
        return location_code(self.path)

    @property
    def label(self) -> str:
        if self.mounted:
            return f"w: {' → '.join(self.path)} (#{self.host_part_id})"
        return " → ".join(self.path)


@dataclass(frozen=True)
class Media:
    """A photo or document. `url` is an address the app can hand out as is
    (our own photos); `file_ref` is a file kept by the store, served through
    the app (`/api/warsztat/media`)."""

    id: int | None
    name: str = ""
    kind: MediaKind = MediaKind.OTHER
    url: str | None = None
    file_ref: str | None = None
    main: bool = False
    source_url: str = ""  # where the file was taken from (shop, catalogue)
    image: bool = False  # the store recognised the file as an image

    @property
    def address(self) -> str | None:
        return self.url or self.file_ref


@dataclass(frozen=True)
class Stock:
    """Pieces of one part in one place."""

    id: int | None
    amount: float = 0
    accuracy: Accuracy = Accuracy.EXACT
    location: LocationRef | None = None
    label: str | None = None  # bag number "P412", upper case
    note: str = ""  # free comment that is not a bag number
    low: bool = False  # "running out"
    ref: str = ""  # the store's own reference (kept in the intake history)
    part_id: int | None = None  # filled when the entry is read on its own
    description: str = ""  # what was said about these pieces at intake

    @property
    def mounted(self) -> bool:
        """These pieces sit inside another thing (ADR-044) — not free to take."""
        return self.location is not None and self.location.mounted


@dataclass(frozen=True)
class Content:
    """A line of text saying what sits inside a thing, without a card of its
    own (ADR-044 pt 4): "kamera DJI O3"."""

    id: int | None
    part_id: int  # the thing it sits in
    text: str
    amount: float = 1
    position: int = 0


@dataclass(frozen=True)
class Param:
    name: str
    value: str = ""  # as shown to people, e.g. "3.3 V"
    group: str = ""
    text: str = ""  # the text value, when the parameter is text
    typical: float | None = None  # the number, when the parameter is a quantity
    min: float | None = None
    max: float | None = None
    unit: str = ""
    # Where the value came from (mock-up 08): "supplier:TME", "tester",
    # "person", "agent"; "" = not known (imported, or written before we kept it).
    source: str = ""


@dataclass(frozen=True)
class Offer:
    supplier: str
    url: str = ""
    part_number: str = ""  # the shop's own index, e.g. Botland "KAB-08134"
    price: float | None = None  # one piece, in `currency`
    currency: str = ""  # empty = the base currency (PLN)


@dataclass(frozen=True)
class Supplier:
    id: int | None
    name: str
    ref: str = ""


@dataclass(frozen=True)
class Part:
    """One part. A part from `list_parts()` carries what a list row needs;
    a part from `get_part()` carries everything (`detailed=True`)."""

    id: int | None
    name: str
    description: str = ""
    notes: str = ""
    category: CategoryRef | None = None
    manufacturer: str = ""
    mpn: str = ""
    package: str = ""  # footprint
    mount: str = ""  # "SMD", "THT" or ""
    tags: tuple[str, ...] = ()
    needs_review: bool = False
    datasheet_na: bool = False  # set by hand: a datasheet does not exist
    stock: tuple[Stock, ...] = ()
    media: tuple[Media, ...] = ()
    main_photo: Media | None = None
    params: tuple[Param, ...] = ()
    param_names: tuple[
        str, ...
    ] = ()  # names of all parameters, also on a list part  # catalogue parameters, no rating, no measurement
    offers: tuple[Offer, ...] = ()
    manufacturer_url: str = ""
    rated: bool = False
    rating: dict[str, Any] | None = None  # only on a detailed part
    measured: bool = False
    detailed: bool = False
    # The store's own reference to this part, shown to the agent as is
    # (`merge_into`) and kept in the intake history.
    ref: str = ""
    # The section of the part's category (ADR-044); None on a store without sections.
    section: Section | None = None
    # How many things sit inside this one: mounted stock entries of other
    # parts plus plain text lines.
    holds: int = 0

    @property
    def free_stock(self) -> tuple[Stock, ...]:
        """Stock a project may take: everything not mounted in another thing."""
        return tuple(entry for entry in self.stock if not entry.mounted)

    @property
    def mounted_stock(self) -> tuple[Stock, ...]:
        return tuple(entry for entry in self.stock if entry.mounted)

    @property
    def for_projects(self) -> bool:
        """Stock of this part counts for projects (tools do not)."""
        return self.section is None or self.section.for_projects

    @property
    def labels(self) -> list[str]:
        """Bag numbers of this part, first occurrence first, no repeats."""
        found: list[str] = []
        for entry in self.stock:
            if entry.label and entry.label not in found:
                found.append(entry.label)
        return found

    @property
    def has_stock(self) -> bool:
        """At least one stock entry — a catalogue-only entry has none."""
        return bool(self.stock)


@dataclass(frozen=True)
class Location:
    id: int | None
    name: str
    path: tuple[str, ...] = field(default=())
    parent_id: int | None = None
    photo: Media | None = None
    ref: str = ""  # the store's own reference, shown to the agent as is
    # The box's grid of compartments (ADR-037), JSON; '' = no layout.
    layout: str = ""
    # Marked full by the person (ADR-038 pt 11): nothing new is planned into it.
    full: bool = False
    # The section set on this box by the person (ADR-044); None = not said.
    section_id: int | None = None
    # ADR-048: the marked project box this location is (or lies in) — None for
    # an ordinary place — and the project it is linked to (None: not linked).
    project_box_id: int | None = None
    project_id: int | None = None
    project_name: str = ""

    @property
    def project_box(self) -> bool:
        """A temporary project container, or a place inside one (ADR-048)."""
        return self.project_box_id is not None

    # cached_property: the fields are frozen, so both are fixed for the
    # instance; place lookups read them for every box per card (P5.9).
    @cached_property
    def code(self) -> str:
        return location_code(self.path or (self.name,))

    @cached_property
    def label(self) -> str:
        """Full path for people: "Karton A → Kuweta A1"."""
        return " → ".join(self.path) if self.path else self.name
