"""`Store` on our own SQLite database (stage 2 of the HobbyLab Hub plan).

The second implementation of the inventory interface. It returns the same
types as the Part-DB adapter, so every module works on it unchanged; the
comparison script (`scripts/compare_stores.py`) checks that on real data.

References handed out (`ref`) have our own form: `part/126`, `stock/708`,
`location/43`, `media/607`, `category/3`, `supplier/1`, `offer/2`,
`param/15`. Ids are kept from the import, so "#126" means the same part
in both stores.

Writes are plain SQL in one transaction per operation. History with undo
(`history` table) comes in stage 3.
"""

from __future__ import annotations

import json
import mimetypes
import sqlite3
import unicodedata
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..intake.queue import LABEL_RE
from ..measurement import MEASUREMENT_GROUP
from .action import current_batch, current_reason
from .errors import StoreError, StoreNotFound, StoreRefused
from .sqlite_schema import MIGRATIONS
from .types import (
    KEEP,
    NO_DATASHEET_TAG,
    Accuracy,
    Category,
    CategoryRef,
    Content,
    Location,
    LocationRef,
    Media,
    MediaKind,
    Offer,
    Param,
    Part,
    PartChanges,
    Section,
    SectionMode,
    Stock,
    Supplier,
)

# Names the rating had as parameters on Part-DB. A part's `param_names` lists
# them too, so code comparing parameter names sees the same set in both stores.
RATING_PARAM_NAMES = {
    "stars": "Przydatność",
    "rated_on": "Ocena z dnia",
    "project": "Projekt",
    "price": "Wartość rynkowa",
}


def fold(text: str) -> str:
    """Text for searching: lower case, no diacritics, "ł" → "l"."""
    text = (text or "").casefold().replace("ł", "l")
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def display_value(
    text: str = "",
    typical: float | None = None,
    unit: str = "",
    low: float | None = None,
    high: float | None = None,
) -> str:
    """How a parameter reads to a person: "3.3 V", "10…20 kΩ" or the text."""

    def num(value: float) -> str:
        return f"{value:g}"

    if typical is not None:
        return f"{num(typical)} {unit}".strip()
    if low is not None and high is not None:
        return f"{num(low)}…{num(high)} {unit}".strip()
    return text


async def _download(url: str) -> tuple[bytes, str]:
    from ..files_client import download  # the one module here that talks HTTP

    return await download(url)


def _whole(value: Any) -> Any:
    """4.0 → 4, as Part-DB hands whole numbers out; other values unchanged."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _ref(kind: str, entity_id: int | None) -> str:
    return f"{kind}/{entity_id}" if entity_id is not None else ""


class SqliteStore:
    """`Store` on a SQLite file. One connection per operation — the file is
    small and local, and the app runs a handful of requests at a time."""

    def __init__(
        self,
        path: str | Path,
        media_dir: str | Path | None = None,
        *,
        actor: str = "person",
        downloader: Any = None,
    ) -> None:
        self.path = Path(path)
        self.media_dir = Path(media_dir) if media_dir else self.path.parent / "media"
        # Who makes the changes through this store: person (Warsztat), agent
        # (MCP), module, import. Goes into `history` with every change.
        self.actor = actor
        # Downloads files for `add_media_from_url`; tests hand in their own.
        self.downloader = downloader or _download
        # P5.9: `list_parts()` / `list_locations()` are kept while the file's
        # data stamp (`data_stamp.DbStamp`: PRAGMA data_version + inode) stays
        # the same — any commit by any connection or process moves it.
        from ..data_stamp import DbStamp, cache_enabled

        self.read_cache = cache_enabled()
        self._stamp = DbStamp(self.path)
        self._reads: dict[str, tuple[str, list[Any]]] = {}

    def data_stamp(self) -> str:
        """Opaque; changes whenever the database may have changed (any writer)."""
        return self._stamp.value()

    def _cached_read(self, name: str, load: Any) -> list[Any]:
        """`load()` once per data stamp. The stamp is read BEFORE loading, so a
        write during the load leaves an older key that the next call misses.
        A copy of the list goes out; the items are frozen dataclasses."""
        if not self.read_cache:
            return load()
        stamp = self.data_stamp()
        hit = self._reads.get(name)
        if hit is not None and hit[0] == stamp:
            return list(hit[1])
        value = load()
        self._reads[name] = (stamp, value)
        return list(value)

    # --- connection and schema ------------------------------------------------------

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        """One operation = one transaction; the connection closes afterwards."""
        conn = self.connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @contextmanager
    def _wtx(self, reason: str = "") -> Iterator[sqlite3.Connection]:
        """A write: one transaction, one `batch` in the history — undone as one."""
        with self._tx() as conn:
            conn.execute(
                "UPDATE history_context SET actor = ?, reason = ?, batch = ? WHERE id = 1",
                (self.actor, reason or current_reason(), current_batch()),
            )
            yield conn

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def migrate(self) -> int:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            for number, statements in enumerate(MIGRATIONS, start=1):
                if number <= version:
                    continue
                if callable(statements):
                    statements(conn)
                else:
                    for statement in statements:
                        conn.execute(statement)
                conn.execute(f"PRAGMA user_version={number}")
            return conn.execute("PRAGMA user_version").fetchone()[0]

    # --- backup and restore (Settings → Data, mock-up 29) -----------------------

    def backup_to(self, target: str | Path) -> None:
        """A consistent copy of the whole database in one file (SQLite's
        online backup API — safe while the app writes)."""
        source = self.connect()
        copy = sqlite3.connect(target)
        try:
            source.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")  # one file, no -wal
        finally:
            copy.close()
            source.close()

    def schema_version(self) -> int:
        with self._tx() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    def integrity_ok(self) -> bool:
        with self._tx() as conn:
            return conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    def counts(self) -> dict[str, int]:
        """How much is in the inventory — what a restore would replace."""
        out: dict[str, int] = {}
        with self._tx() as conn:
            names = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
            for table in ("part", "stock", "location", "category", "media", "project", "history"):
                if table in names:
                    out[table] = int(
                        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608
                    )
        return out

    # --- reading helpers -------------------------------------------------------------

    @staticmethod
    def _paths(rows: Iterable[sqlite3.Row]) -> dict[int, tuple[str, ...]]:
        by_id = {row["id"]: row for row in rows}
        cache: dict[int, tuple[str, ...]] = {}

        def path(entity_id: int) -> tuple[str, ...]:
            if entity_id in cache:
                return cache[entity_id]
            row = by_id[entity_id]
            parent = row["parent_id"]
            here = (*path(parent), row["name"]) if parent in by_id else (row["name"],)
            cache[entity_id] = here
            return here

        for entity_id in by_id:
            path(entity_id)
        return cache

    @staticmethod
    def _media(row: sqlite3.Row) -> Media:
        return Media(
            id=row["id"],
            name=row["name"],
            kind=MediaKind(row["kind"]),
            url=row["url"],
            file_ref=row["file_ref"],
            main=bool(row["is_main"]),
            source_url=row["source_url"],
            image=bool(row["image"]),
        )

    @staticmethod
    def _stock(
        row: sqlite3.Row,
        paths: Mapping[int, tuple[str, ...]],
        hosts: Mapping[int, str] | None = None,
    ) -> Stock:
        location = None
        host = row["host_part_id"] if "host_part_id" in row.keys() else None
        if host is not None:
            # Mounted in another thing (ADR-044): reads as a place named after it.
            location = LocationRef(
                id=None, path=((hosts or {}).get(host) or f"#{host}",), host_part_id=host
            )
        elif row["location_id"] is not None:
            location = LocationRef(
                id=row["location_id"], path=paths.get(row["location_id"], ())
            )
        return Stock(
            id=row["id"],
            amount=_whole(row["amount"]),
            accuracy=Accuracy(row["accuracy"]),
            location=location,
            label=row["label"],
            note=row["note"],
            low=bool(row["low"]),
            ref=_ref("stock", row["id"]),
            part_id=row["part_id"],
            description=row["description"],
        )

    @staticmethod
    def _rating(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        from ..rating import mark_stale  # rating rules live with the domain

        out: dict[str, Any] = {
            "stars": row["stars"],
            "why": row["why"],
            "project": row["project"],
            "when": row["rated_on"],
        }
        if row["price"] is not None or row["price_source"]:
            out.update(
                price=_whole(row["price"]),
                price_currency=row["price_currency"],
                price_source=row["price_source"],
            )
        return mark_stale(out)

    @staticmethod
    def _param(row: Mapping[str, Any]) -> Param:
        return Param(
            name=row["name"],
            value=row["display"],
            group=row["grp"],
            text=row["text_value"],
            typical=_whole(row["value_num"]),
            min=_whole(row["value_min"]),
            max=_whole(row["value_max"]),
            unit=row["unit"],
            source=row.get("source") or "",
        )

    # --- sections (ADR-044) ---------------------------------------------------------

    @staticmethod
    def _sections(conn: sqlite3.Connection) -> list[Section]:
        return [
            Section(
                id=row["id"],
                name=row["name"],
                mode=SectionMode(row["mode"]),
                for_projects=bool(row["for_projects"]),
                position=row["position"],
            )
            for row in conn.execute("SELECT * FROM section ORDER BY position, id")
        ]

    @staticmethod
    def _category_sections(
        categories: Iterable[sqlite3.Row], sections: list[Section]
    ) -> dict[int, int | None]:
        """The section of every category: its own, else its parent's, else the
        first section."""
        by_id = {row["id"]: row for row in categories}
        known = {section.id for section in sections}
        default = sections[0].id if sections else None
        cache: dict[int, int | None] = {}

        def of(category_id: int, depth: int = 0) -> int | None:
            if category_id in cache:
                return cache[category_id]
            row = by_id[category_id]
            own = row["section_id"]
            if own in known:
                found = own
            elif row["parent_id"] in by_id and depth < 50:
                found = of(row["parent_id"], depth + 1)
            else:
                found = default
            cache[category_id] = found
            return found

        for category_id in by_id:
            of(category_id)
        return cache

    @staticmethod
    def _host_names(conn: sqlite3.Connection) -> dict[int, str]:
        return {
            row["id"]: row["name"]
            for row in conn.execute(
                "SELECT id, name FROM part WHERE id IN "
                "(SELECT host_part_id FROM stock WHERE host_part_id IS NOT NULL)"
            )
        }

    def _load(
        self, conn: sqlite3.Connection, ids: list[int] | None, detailed: bool
    ) -> list[Part]:
        where, args = (
            ("", ())
            if ids is None
            else (f" WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))
        )
        parts = conn.execute(f"SELECT * FROM part{where} ORDER BY id", args).fetchall()
        if not parts:
            return []
        part_ids = [row["id"] for row in parts]
        marks = ",".join("?" * len(part_ids))

        categories = conn.execute("SELECT * FROM category").fetchall()
        category_paths = self._paths(categories)
        category_by_id = {row["id"]: row for row in categories}
        location_paths = self._paths(conn.execute("SELECT * FROM location").fetchall())
        sections = self._sections(conn)
        section_by_id = {section.id: section for section in sections}
        category_section = self._category_sections(categories, sections)
        hosts = self._host_names(conn)
        holds: dict[int, int] = {}
        for sql in (
            "SELECT host_part_id AS owner, COUNT(*) AS n FROM stock "
            "WHERE host_part_id IS NOT NULL GROUP BY host_part_id",
            "SELECT part_id AS owner, COUNT(*) AS n FROM part_content GROUP BY part_id",
        ):
            for row in conn.execute(sql):
                holds[row["owner"]] = holds.get(row["owner"], 0) + row["n"]

        def grouped(sql: str) -> dict[int, list[sqlite3.Row]]:
            out: dict[int, list[sqlite3.Row]] = {}
            for row in conn.execute(sql, part_ids).fetchall():
                out.setdefault(row["owner"], []).append(row)
            return out

        stock = grouped(
            f"SELECT *, part_id AS owner FROM stock WHERE part_id IN ({marks}) "
            "ORDER BY position, id"
        )
        media = grouped(
            "SELECT *, owner_id AS owner FROM media WHERE owner_kind = 'part' "
            f"AND owner_id IN ({marks}) ORDER BY position, id"
        )
        params = grouped(
            f"SELECT *, part_id AS owner FROM part_param WHERE part_id IN ({marks}) "
            "ORDER BY position, id"
        )
        # A unit's measurement belongs to the unit (ADR-041), not to the part's parameters.
        measurements = grouped(
            f"SELECT *, part_id AS owner FROM measurement WHERE part_id IN ({marks}) "
            "AND unit_id IS NULL AND kind != 'ic_test' ORDER BY id"
        )
        ratings = {
            row["owner"]: row
            for row in conn.execute(
                f"SELECT *, part_id AS owner FROM rating WHERE part_id IN ({marks}) ORDER BY id",
                part_ids,
            ).fetchall()
        }
        offers = grouped(
            "SELECT offer.*, offer.part_id AS owner, supplier.name AS supplier_name "
            "FROM offer LEFT JOIN supplier ON supplier.id = offer.supplier_id "
            f"WHERE offer.part_id IN ({marks}) ORDER BY offer.id"
        )

        out = []
        for row in parts:
            pid = row["id"]
            category = None
            if row["category_id"] is not None and row["category_id"] in category_by_id:
                category = CategoryRef(
                    id=row["category_id"],
                    name=category_by_id[row["category_id"]]["name"],
                    path=category_paths.get(row["category_id"], ()),
                )
            part_media = tuple(self._media(m) for m in media.get(pid, []))
            main = next((m for m in part_media if m.main), None)
            measured_params = [
                {**p, "grp": MEASUREMENT_GROUP, "source": "tester"}
                for m in measurements.get(pid, [])
                for p in json.loads(m["params_json"])
            ]
            all_params = sorted(
                [dict(p) for p in params.get(pid, [])] + measured_params,
                key=lambda p: p.get("position") or 0,
            )
            rating_row = ratings.get(pid)
            rating_names = []
            if rating_row is not None:
                rating_names = [
                    RATING_PARAM_NAMES["stars"],
                    RATING_PARAM_NAMES["rated_on"],
                ]
                if rating_row["project"]:
                    rating_names.append(RATING_PARAM_NAMES["project"])
                if rating_row["price"] is not None or rating_row["price_source"]:
                    rating_names.append(RATING_PARAM_NAMES["price"])
            out.append(
                Part(
                    id=pid,
                    name=row["name"],
                    description=row["description"],
                    notes=row["notes"],
                    category=category,
                    manufacturer=row["manufacturer"],
                    mpn=row["mpn"],
                    package=row["package"],
                    mount=row["mount"],
                    tags=tuple(t.strip() for t in row["tags"].split(",") if t.strip()),
                    needs_review=bool(row["needs_review"]),
                    datasheet_na=bool(row["datasheet_na"]),
                    stock=tuple(
                        self._stock(s, location_paths, hosts) for s in stock.get(pid, [])
                    ),
                    section=section_by_id.get(
                        category_section.get(row["category_id"])
                        if row["category_id"] in category_section
                        else (sections[0].id if sections else None)
                    ),
                    holds=holds.get(pid, 0),
                    media=part_media,
                    main_photo=main,
                    params=tuple(self._param(p) for p in all_params)
                    if detailed
                    else (),
                    param_names=tuple(p["name"] for p in all_params)
                    + tuple(rating_names),
                    offers=tuple(
                        Offer(
                            supplier=o["supplier_name"] or "",
                            url=o["url"],
                            part_number=o["part_number"],
                            price=_whole(o["price"]),
                            currency=o["currency"],
                        )
                        for o in offers.get(pid, [])
                    )
                    if detailed
                    else (),
                    manufacturer_url=row["manufacturer_url"],
                    rated=rating_row is not None,
                    rating=self._rating(rating_row) if detailed else None,
                    measured=detailed and bool(measured_params),
                    detailed=detailed,
                    ref=_ref("part", pid),
                )
            )
        return out

    # --- reads ------------------------------------------------------------------------

    async def list_parts(self) -> list[Part]:
        return self._cached_read("parts", self._list_parts_uncached)

    def _list_parts_uncached(self) -> list[Part]:
        with self._tx() as conn:
            return self._load(conn, None, detailed=False)

    async def get_part(self, part_id: int, *, full: bool = True) -> Part:
        with self._tx() as conn:
            found = self._load(conn, [int(part_id)], detailed=full)
        if not found:
            raise StoreNotFound(f"Nie ma części #{part_id}", status=404)
        return found[0]

    async def list_categories(self) -> list[Category]:
        with self._tx() as conn:
            rows = conn.execute("SELECT * FROM category ORDER BY id").fetchall()
            sections = self._sections(conn)
        paths = self._paths(rows)
        effective = self._category_sections(rows, sections)
        return [
            Category(
                id=row["id"],
                name=row["name"],
                parent_id=row["parent_id"],
                path=paths.get(row["id"], ()),
                ref=_ref("category", row["id"]),
                section_id=effective.get(row["id"]),
                own_section_id=row["section_id"],
            )
            for row in rows
        ]

    async def list_sections(self) -> list[Section]:
        with self._tx() as conn:
            return self._sections(conn)

    def _require_section(self, conn: sqlite3.Connection, section_id: int) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM section WHERE id = ?", (section_id,)).fetchone()
        if row is None:
            raise StoreNotFound(f"Nie ma działu #{section_id}", status=404)
        return row

    async def create_section(
        self, name: str, *, mode: str = "quantity", for_projects: bool = True
    ) -> Section:
        name = (name or "").strip()
        if not name:
            raise StoreRefused("Dział musi mieć nazwę.")
        with self._wtx() as conn:
            if conn.execute(
                "SELECT 1 FROM section WHERE name = ? COLLATE NOCASE", (name,)
            ).fetchone():
                raise StoreRefused(f"Dział „{name}” już istnieje.")
            # A fresh id, never one of a deleted section (see `create_location`).
            cursor = conn.execute(
                "INSERT INTO section (id, name, mode, for_projects, position) VALUES ("
                "1 + MAX((SELECT COALESCE(MAX(id), 0) FROM section),"
                " (SELECT COALESCE(MAX(entity_id), 0) FROM history WHERE entity = 'section')),"
                " ?, ?, ?, (SELECT COALESCE(MAX(position), 0) + 1 FROM section))",
                (name, SectionMode(mode).value, int(bool(for_projects))),
            )
            section_id = cursor.lastrowid
            return next(s for s in self._sections(conn) if s.id == section_id)

    async def update_section(
        self,
        section_id: int,
        *,
        name: Any = KEEP,
        mode: Any = KEEP,
        for_projects: Any = KEEP,
        position: Any = KEEP,
    ) -> Section:
        sets: dict[str, Any] = {}
        if name is not KEEP:
            name = (name or "").strip()
            if not name:
                raise StoreRefused("Dział musi mieć nazwę.")
            sets["name"] = name
        if mode is not KEEP:
            sets["mode"] = SectionMode(mode).value
        if for_projects is not KEEP:
            sets["for_projects"] = int(bool(for_projects))
        if position is not KEEP:
            sets["position"] = int(position)
        with self._wtx() as conn:
            self._require_section(conn, section_id)
            if "name" in sets and conn.execute(
                "SELECT 1 FROM section WHERE name = ? COLLATE NOCASE AND id != ?",
                (sets["name"], section_id),
            ).fetchone():
                raise StoreRefused(f"Dział „{sets['name']}” już istnieje.")
            if sets:
                assignments = ", ".join(f"{column} = ?" for column in sets)
                conn.execute(
                    f"UPDATE section SET {assignments} WHERE id = ?",  # noqa: S608
                    (*sets.values(), section_id),
                )
            return next(s for s in self._sections(conn) if s.id == section_id)

    async def delete_section(self, section_id: int) -> None:
        """Remove a section nothing belongs to. The last section stays."""
        with self._wtx() as conn:
            self._require_section(conn, section_id)
            sections = self._sections(conn)
            if len(sections) <= 1:
                raise StoreRefused("Ostatniego działu nie da się usunąć.")
            categories = conn.execute("SELECT * FROM category").fetchall()
            used = [
                by for by, sec in self._category_sections(categories, sections).items()
                if sec == section_id
            ]
            if used:
                raise StoreRefused(
                    f"Dział nie jest pusty: należy do niego {len(used)} kategorii. "
                    "Przenieś je najpierw do innego działu."
                )
            conn.execute("DELETE FROM section WHERE id = ?", (section_id,))

    async def set_category_section(self, category_id: int, section_id: int | None) -> None:
        """The category's own section; `None` = take the parent's (or the first)."""
        with self._wtx() as conn:
            self._require_category(conn, category_id)
            if section_id is not None:
                self._require_section(conn, section_id)
            conn.execute(
                "UPDATE category SET section_id = ? WHERE id = ?", (section_id, category_id)
            )

    def _locations(self, conn: sqlite3.Connection) -> list[Location]:
        rows = conn.execute("SELECT * FROM location ORDER BY id").fetchall()
        paths = self._paths(rows)
        photos = {
            row["owner_id"]: self._media(row)
            for row in conn.execute(
                "SELECT * FROM media WHERE owner_kind = 'location' AND is_main = 1"
            ).fetchall()
        }
        marks = self._project_marks(conn)
        parents = {row["id"]: row["parent_id"] for row in rows}

        def mark_of(loc_id: int) -> tuple[int | None, int | None, str]:
            """The project box a location is or lies in (ADR-048): the nearest marked ancestor."""
            seen, here = 0, loc_id
            while here is not None and seen < 20:
                if here in marks:
                    return (here, *marks[here])
                here, seen = parents.get(here), seen + 1
            return None, None, ""

        out = []
        for row in rows:
            box_id, project_id, project_name = mark_of(row["id"]) if marks else (None, None, "")
            out.append(Location(
                id=row["id"],
                name=row["name"],
                path=paths.get(row["id"], ()),
                parent_id=row["parent_id"],
                photo=photos.get(row["id"]),
                ref=_ref("location", row["id"]),
                layout=row["layout"] if "layout" in row.keys() else "",
                full=bool(row["full"]) if "full" in row.keys() else False,
                section_id=row["section_id"] if "section_id" in row.keys() else None,
                project_box_id=box_id,
                project_id=project_id,
                project_name=project_name,
            ))
        return out

    @staticmethod
    def _project_marks(conn: sqlite3.Connection) -> dict[int, tuple[int | None, str]]:
        """Marked project boxes (ADR-048): box id → (project id, project name).
        Empty on a file migrated before migration 22."""
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'project_box'"
        ).fetchone() is None:
            return {}
        rows = conn.execute(
            "SELECT b.location_id, b.project_id, COALESCE(p.name, '') AS name "
            "FROM project_box b LEFT JOIN project p ON p.id = b.project_id"
        ).fetchall()
        return {row[0]: (row[1], row[2]) for row in rows}

    async def list_locations(self) -> list[Location]:
        return self._cached_read("locations", self._list_locations_uncached)

    def _list_locations_uncached(self) -> list[Location]:
        with self._tx() as conn:
            return self._locations(conn)

    async def get_location(self, location_id: int) -> Location:
        with self._tx() as conn:
            found = next(
                (loc for loc in self._locations(conn) if loc.id == location_id), None
            )
        if found is None:
            raise StoreNotFound(f"Nie ma pudełka #{location_id}", status=404)
        return found

    async def get_stock(self, stock_id: int) -> Stock:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM stock WHERE id = ?", (stock_id,)
            ).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma stanu #{stock_id}", status=404)
            paths = self._paths(conn.execute("SELECT * FROM location").fetchall())
            hosts = self._host_names(conn)
        return self._stock(row, paths, hosts)

    async def read_file(self, file_ref: str) -> tuple[bytes, str]:
        relative = file_ref.lstrip("/")
        path = (self.media_dir / relative).resolve()
        if self.media_dir.resolve() not in path.parents or not path.is_file():
            # Files still live in Part-DB until stage 3 copies them over.
            raise StoreNotFound(f"Nie ma pliku {file_ref}", status=404)
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return path.read_bytes(), media_type

    async def list_part_media(self, part_id: int) -> list[Media]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM media WHERE owner_kind = 'part' AND owner_id = ? "
                "ORDER BY position, id",
                (part_id,),
            ).fetchall()
        return [self._media(row) for row in rows]

    async def media_by_part(self) -> dict[int, list[Media]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM media WHERE owner_kind = 'part' ORDER BY position, id"
            ).fetchall()
        out: dict[int, list[Media]] = {}
        for row in rows:
            out.setdefault(row["owner_id"], []).append(self._media(row))
        return out

    async def list_suppliers(self) -> list[Supplier]:
        with self._tx() as conn:
            rows = conn.execute("SELECT * FROM supplier ORDER BY id").fetchall()
        return [
            Supplier(id=r["id"], name=r["name"], ref=_ref("supplier", r["id"]))
            for r in rows
        ]

    async def list_offers(self, part_id: int) -> list[Offer]:
        return list((await self.get_part(part_id)).offers)

    async def search(self, text: str, limit: int = 50) -> list[int]:
        """Part ids matching every word of `text` (folded), best first."""
        words = [w for w in fold(text).replace('"', " ").split() if w]
        if not words:
            return []
        query = " ".join(f'"{w}"*' for w in words)
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT rowid FROM part_search WHERE part_search MATCH ? ORDER BY rank LIMIT ?",
                (query, limit),
            ).fetchall()
        return [row["rowid"] for row in rows]

    # --- search index -----------------------------------------------------------------

    def reindex(
        self, conn: sqlite3.Connection, part_ids: Iterable[int] | None = None
    ) -> None:
        """Rebuild the search text of the given parts (all when None)."""
        ids = None if part_ids is None else [int(i) for i in part_ids]
        for part in self._load(conn, ids, detailed=True):
            bits = [
                part.name,
                part.description,
                part.notes,
                part.mpn,
                part.manufacturer,
                part.package,
                part.mount,
                " ".join(part.tags),
                part.category.label if part.category else "",
                " ".join(part.labels),
                " ".join(f"{p.name} {p.value}" for p in part.params),
                " ".join(
                    row["text"]
                    for row in conn.execute(
                        "SELECT text FROM part_content WHERE part_id = ?", (part.id,)
                    )
                ),
            ]
            conn.execute("DELETE FROM part_search WHERE rowid = ?", (part.id,))
            conn.execute(
                "INSERT INTO part_search(rowid, body) VALUES (?, ?)",
                (part.id, fold(" ".join(b for b in bits if b))),
            )
        if ids is None:
            conn.execute(
                "DELETE FROM part_search WHERE rowid NOT IN (SELECT id FROM part)"
            )

    # --- writes -----------------------------------------------------------------------

    def _write(self, part_id: int | None, sql: str, args: tuple = ()) -> int:
        with self._wtx() as conn:
            cursor = conn.execute(sql, args)
            if part_id is not None:
                conn.execute(
                    "UPDATE part SET updated_at = datetime('now') WHERE id = ?",
                    (part_id,),
                )
                self.reindex(conn, [part_id])
            return cursor.lastrowid

    def _require_part(self, conn: sqlite3.Connection, part_id: int) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM part WHERE id = ?", (part_id,)).fetchone()
        if row is None:
            raise StoreNotFound(f"Nie ma części #{part_id}", status=404)
        return row

    async def update_part(self, part_id: int, changes: PartChanges) -> None:
        columns = {
            "name": "name",
            "description": "description",
            "notes": "notes",
            "needs_review": "needs_review",
            "category_id": "category_id",
            "mpn": "mpn",
            "manufacturer": "manufacturer",
            "package": "package",
        }
        with self._wtx() as conn:
            row = self._require_part(conn, part_id)
            sets: dict[str, Any] = {
                columns[key]: (int(value) if isinstance(value, bool) else value)
                for key, value in changes.items()
                if key in columns
            }
            tags = [t.strip() for t in row["tags"].split(",") if t.strip()]
            if "mount" in changes:
                mount = (changes["mount"] or "").upper()
                sets["mount"] = mount if mount in {"SMD", "THT"} else ""
                tags = [t for t in tags if t.upper() not in {"SMD", "THT"}]
                if sets["mount"]:
                    tags.append(sets["mount"])
            if "datasheet_na" in changes:
                sets["datasheet_na"] = int(bool(changes["datasheet_na"]))
                tags = [t for t in tags if t != NO_DATASHEET_TAG]
                if changes["datasheet_na"]:
                    tags.append(NO_DATASHEET_TAG)
            if "mount" in changes or "datasheet_na" in changes:
                sets["tags"] = ",".join(dict.fromkeys(tags))
            if sets:
                assignments = ", ".join(f"{column} = ?" for column in sets)
                conn.execute(
                    f"UPDATE part SET {assignments}, updated_at = datetime('now') WHERE id = ?",
                    (*sets.values(), part_id),
                )
            if "params" in changes:
                text = changes["params"]
                existing = conn.execute(
                    "SELECT id FROM part_param WHERE part_id = ? AND name = 'Parametry'",
                    (part_id,),
                ).fetchone()
                if existing and not text:
                    conn.execute(
                        "DELETE FROM part_param WHERE id = ?", (existing["id"],)
                    )
                elif existing:
                    conn.execute(
                        "UPDATE part_param SET text_value = ?, display = ?, source = ? "
                        "WHERE id = ?",
                        (text, text, self._writer(), existing["id"]),
                    )
                elif text:
                    conn.execute(
                        "INSERT INTO part_param (part_id, name, text_value, display, source, "
                        "position) VALUES (?, 'Parametry', ?, ?, ?, ?)",
                        (
                            part_id,
                            text,
                            text,
                            self._writer(),
                            self._next_position(conn, part_id),
                        ),
                    )
            self.reindex(conn, [part_id])

    def _writer(self) -> str:
        """Parameter source for values typed through this store: the agent
        (MCP) or a person (the app)."""
        return "agent" if self.actor == "agent" else "person"

    @staticmethod
    def _next_position(conn: sqlite3.Connection, part_id: int) -> int:
        row = conn.execute(
            "SELECT MAX(position) AS top FROM part_param WHERE part_id = ?", (part_id,)
        ).fetchone()
        return int(row["top"] or 0) + 1

    async def delete_part(self, part_id: int) -> None:
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            inside = conn.execute(
                "SELECT COUNT(*) FROM stock WHERE host_part_id = ?", (part_id,)
            ).fetchone()[0]
            if inside:
                raise StoreRefused(
                    f"W tej rzeczy siedzi {inside} innych pozycji. Wyjmij je najpierw, "
                    "inaczej zostałyby bez miejsca."
                )
            conn.execute(
                "DELETE FROM media WHERE owner_kind = 'part' AND owner_id = ?",
                (part_id,),
            )
            conn.execute("DELETE FROM part WHERE id = ?", (part_id,))
            conn.execute("DELETE FROM part_search WHERE rowid = ?", (part_id,))

    # Part columns the target takes from the source when its own are empty.
    _MERGE_FILL = (
        "description",
        "notes",
        "category_id",
        "manufacturer",
        "mpn",
        "package",
        "mount",
        "manufacturer_url",
    )

    async def merge_parts(self, source_id: int, target_id: int) -> dict[str, int]:
        """Make one part out of two: everything `source_id` has goes to
        `target_id`, then the emptied source is removed — one operation,
        undone as one.

        Stock entries move as they are (each bag keeps its number and place),
        so nothing is summed or guessed. Photos, files, units and measurements
        move too. Where a part can have only one of a thing — a parameter of a
        given name, the rating, the module description, the sorting proposal,
        the printed label — the target's own stays and the source's is used
        only when the target has none. Empty fields of the target are filled
        from the source.

        Returns how many rows of each kind moved."""
        source_id, target_id = int(source_id), int(target_id)
        if source_id == target_id:
            raise StoreRefused("Części nie da się scalić z nią samą.")
        moved: dict[str, int] = {}
        with self._wtx(reason=f"scalenie #{source_id} → #{target_id}") as conn:
            source = self._require_part(conn, source_id)
            target = self._require_part(conn, target_id)

            def top(table: str, where: str) -> int:
                row = conn.execute(
                    f"SELECT COALESCE(MAX(position), 0) AS top FROM {table} WHERE {where}",  # noqa: S608
                    (target_id,),
                ).fetchone()
                return int(row["top"])

            moved["stock"] = conn.execute(
                "UPDATE stock SET part_id = ?, position = position + ? WHERE part_id = ?",
                (target_id, top("stock", "part_id = ?"), source_id),
            ).rowcount

            has_main = conn.execute(
                "SELECT 1 FROM media WHERE owner_kind = 'part' AND owner_id = ? AND is_main = 1",
                (target_id,),
            ).fetchone()
            moved["media"] = conn.execute(
                "UPDATE media SET owner_id = ?, position = position + ?, "
                "is_main = CASE WHEN ? THEN 0 ELSE is_main END "
                "WHERE owner_kind = 'part' AND owner_id = ?",
                (
                    target_id,
                    top("media", "owner_kind = 'part' AND owner_id = ?"),
                    int(bool(has_main)),
                    source_id,
                ),
            ).rowcount

            # What sat inside the source now sits inside the target (ADR-044);
            # the target cannot end up inside itself.
            conn.execute(
                "UPDATE stock SET host_part_id = NULL WHERE part_id = ? AND host_part_id = ?",
                (target_id, source_id),
            )
            conn.execute(
                "UPDATE stock SET host_part_id = NULL WHERE part_id = ? AND host_part_id = ?",
                (target_id, target_id),
            )
            moved["inside"] = conn.execute(
                "UPDATE stock SET host_part_id = ? WHERE host_part_id = ?", (target_id, source_id)
            ).rowcount + conn.execute(
                "UPDATE part_content SET part_id = ?, position = position + ? WHERE part_id = ?",
                (target_id, top("part_content", "part_id = ?"), source_id),
            ).rowcount

            moved["unit"] = conn.execute(
                "UPDATE unit SET part_id = ? WHERE part_id = ?", (target_id, source_id)
            ).rowcount
            moved["measurement"] = conn.execute(
                "UPDATE measurement SET part_id = ? WHERE part_id = ?",
                (target_id, source_id),
            ).rowcount

            # A shop link the target already has (same shop, same number) is
            # not doubled; the rest move.
            conn.execute(
                "DELETE FROM offer WHERE part_id = ? AND EXISTS (SELECT 1 FROM offer AS own "
                "WHERE own.part_id = ? AND own.supplier_id IS offer.supplier_id "
                "AND own.part_number = offer.part_number AND own.url = offer.url)",
                (source_id, target_id),
            )
            moved["offer"] = conn.execute(
                "UPDATE offer SET part_id = ? WHERE part_id = ?", (target_id, source_id)
            ).rowcount

            # One value per parameter name: the target's own wins.
            conn.execute(
                "DELETE FROM part_param WHERE part_id = ? AND name IN "
                "(SELECT name FROM part_param WHERE part_id = ?)",
                (source_id, target_id),
            )
            moved["part_param"] = conn.execute(
                "UPDATE part_param SET part_id = ?, position = position + ? WHERE part_id = ?",
                (target_id, top("part_param", "part_id = ?"), source_id),
            ).rowcount

            # One per part: the source's is used only when the target has none.
            for table in ("rating", "part_module_def", "placement", "part_label"):
                if conn.execute(
                    f"SELECT 1 FROM {table} WHERE part_id = ?",  # noqa: S608
                    (target_id,),
                ).fetchone():
                    conn.execute(
                        f"DELETE FROM {table} WHERE part_id = ?",  # noqa: S608
                        (source_id,),
                    )
                else:
                    conn.execute(
                        f"UPDATE {table} SET part_id = ? WHERE part_id = ?",  # noqa: S608
                        (target_id, source_id),
                    )

            # Project lines that named the source now name the target.
            moved["project_item"] = conn.execute(
                "UPDATE project_item SET part_id = ? WHERE part_id = ?",
                (target_id, source_id),
            ).rowcount

            sets: dict[str, Any] = {
                column: source[column]
                for column in self._MERGE_FILL
                if not target[column] and source[column]
            }
            tags = [
                tag.strip()
                for tag in f"{target['tags']},{source['tags']}".split(",")
                if tag.strip()
            ]
            joined = ",".join(dict.fromkeys(tags))
            if joined != target["tags"]:
                sets["tags"] = joined
            if source["needs_review"] and not target["needs_review"]:
                sets["needs_review"] = 1
            if sets:
                assignments = ", ".join(f"{column} = ?" for column in sets)
                conn.execute(
                    f"UPDATE part SET {assignments}, updated_at = datetime('now') WHERE id = ?",  # noqa: S608
                    (*sets.values(), target_id),
                )

            conn.execute("DELETE FROM part WHERE id = ?", (source_id,))
            conn.execute("DELETE FROM part_search WHERE rowid = ?", (source_id,))
            self.reindex(conn, [target_id])
        return moved

    @staticmethod
    def _label_and_note(text: str) -> tuple[str | None, str]:
        text = (text or "").strip()
        return (text.upper(), "") if LABEL_RE.match(text) else (None, text)

    async def add_stock(
        self,
        part_id: int,
        *,
        amount: float,
        accuracy: Accuracy,
        location_id: int | None = None,
        low: bool | None = None,
        label: str = "",
        note: str | None = None,
        host_part_id: int | None = None,
    ) -> str:
        label_value, note_value = self._label_and_note(label)
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            if host_part_id is not None:
                self._check_host(conn, part_id, int(host_part_id))
                location_id = None
            cursor = conn.execute(
                "INSERT INTO stock (part_id, location_id, host_part_id, amount, accuracy, label, "
                "note, description, low, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "(SELECT COALESCE(MAX(position), 0) + 1 FROM stock WHERE part_id = ?))",
                (
                    part_id,
                    location_id,
                    host_part_id,
                    amount,
                    Accuracy(accuracy).value,
                    label_value,
                    note_value,
                    note or "",
                    int(bool(low)),
                    part_id,
                ),
            )
            conn.execute("UPDATE part SET updated_at = datetime('now') WHERE id = ?", (part_id,))
            self.reindex(conn, [part_id])
            return _ref("stock", cursor.lastrowid)

    def _check_host(self, conn: sqlite3.Connection, part_id: int, host_part_id: int) -> None:
        """`part_id` may be mounted in `host_part_id`: the host exists and is
        neither the part itself nor something already sitting inside it."""
        if conn.execute("SELECT 1 FROM part WHERE id = ?", (host_part_id,)).fetchone() is None:
            raise StoreNotFound(f"Nie ma części #{host_part_id}", status=404)
        seen: set[int] = set()
        walk = [host_part_id]
        while walk:
            current = walk.pop()
            if current == part_id:
                raise StoreRefused("Rzeczy nie da się włożyć do niej samej ani do jej wnętrza.")
            if current in seen:
                continue
            seen.add(current)
            walk += [
                row["host_part_id"]
                for row in conn.execute(
                    "SELECT DISTINCT host_part_id FROM stock "
                    "WHERE part_id = ? AND host_part_id IS NOT NULL",
                    (current,),
                )
            ]

    async def update_stock(
        self,
        stock_id: int,
        *,
        amount: Any = KEEP,
        accuracy: Any = KEEP,
        location_id: Any = KEEP,
        low: Any = KEEP,
        label: Any = KEEP,
        description: Any = KEEP,
        host_part_id: Any = KEEP,
    ) -> None:
        """`host_part_id=N` mounts the entry in part N (it leaves its box);
        giving a `location_id` (a box, or None = loose) takes it out again."""
        sets: dict[str, Any] = {}
        if host_part_id is not KEEP and host_part_id is not None:
            sets["host_part_id"] = int(host_part_id)
            sets["location_id"] = None
        elif host_part_id is None or location_id is not KEEP:
            sets["host_part_id"] = None
        if description is not KEEP:
            sets["description"] = str(description or "").strip()
        if amount is not KEEP:
            sets["amount"] = amount
        if accuracy is not KEEP:
            sets["accuracy"] = Accuracy(accuracy).value
        if location_id is not KEEP and sets.get("host_part_id") is None:
            sets["location_id"] = location_id
        if low is not KEEP:
            sets["low"] = int(bool(low))
        if label is not KEEP:
            sets["label"], sets["note"] = self._label_and_note(label)
        if not sets:
            return
        with self._wtx() as conn:
            row = conn.execute(
                "SELECT part_id FROM stock WHERE id = ?", (stock_id,)
            ).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma stanu #{stock_id}", status=404)
            if sets.get("host_part_id") is not None:
                self._check_host(conn, row["part_id"], sets["host_part_id"])
            assignments = ", ".join(f"{column} = ?" for column in sets)
            conn.execute(
                f"UPDATE stock SET {assignments} WHERE id = ?",
                (*sets.values(), stock_id),
            )
            self.reindex(conn, [row["part_id"]])

    async def delete_stock(self, stock_id: int) -> None:
        with self._wtx() as conn:
            row = conn.execute(
                "SELECT part_id FROM stock WHERE id = ?", (stock_id,)
            ).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma stanu #{stock_id}", status=404)
            conn.execute("DELETE FROM stock WHERE id = ?", (stock_id,))
            self.reindex(conn, [row["part_id"]])

    async def create_location(
        self, name: str, parent_id: int | None, *, comment: str = ""
    ) -> Location:
        # A fresh id, never one of a deleted box: SQLite would hand out the
        # highest freed id again, and undoing that deletion would then clash.
        location_id = self._write(
            None,
            "INSERT INTO location (id, name, parent_id, comment) VALUES ("
            "1 + MAX((SELECT COALESCE(MAX(id), 0) FROM location),"
            " (SELECT COALESCE(MAX(entity_id), 0) FROM history"
            "  WHERE entity = 'location')), ?, ?, ?)",
            (name, parent_id, comment),
        )
        return await self.get_location(location_id)

    async def rename_location(self, location_id: int, name: str) -> None:
        self._write(
            None, "UPDATE location SET name = ? WHERE id = ?", (name, location_id)
        )

    async def set_location_layout(self, location_id: int, layout: str) -> None:
        self._write(
            None, "UPDATE location SET layout = ? WHERE id = ?", (layout, location_id)
        )

    async def set_location_parent(self, location_id: int, parent_id: int | None) -> None:
        """Put a box into another box (`None` = top level). Refuses a box inside itself."""
        with self._wtx() as conn:
            if conn.execute("SELECT 1 FROM location WHERE id = ?", (location_id,)).fetchone() is None:
                raise StoreNotFound(f"Nie ma pudełka #{location_id}", status=404)
            walk = parent_id
            while walk is not None:
                if walk == location_id:
                    raise StoreRefused("Pudełka nie da się włożyć do niego samego ani do jego wnętrza.")
                row = conn.execute("SELECT parent_id FROM location WHERE id = ?", (walk,)).fetchone()
                if row is None:
                    raise StoreNotFound(f"Nie ma pudełka #{walk}", status=404)
                walk = row["parent_id"]
            conn.execute("UPDATE location SET parent_id = ? WHERE id = ?", (parent_id, location_id))

    async def set_location_section(self, location_id: int, section_id: int | None) -> None:
        """Which section the box is for; `None` = not said (see `box_sections`)."""
        with self._wtx() as conn:
            if conn.execute("SELECT 1 FROM location WHERE id = ?", (location_id,)).fetchone() is None:
                raise StoreNotFound(f"Nie ma pudełka #{location_id}", status=404)
            if section_id is not None:
                self._require_section(conn, section_id)
            conn.execute(
                "UPDATE location SET section_id = ? WHERE id = ?", (section_id, location_id)
            )

    async def set_location_full(self, location_id: int, full: bool) -> None:
        self._write(
            None, "UPDATE location SET full = ? WHERE id = ?", (int(full), location_id)
        )

    async def mark_labeled(self, part_id: int, template: str) -> None:
        self._write(
            None,
            "INSERT INTO part_label (part_id, template, printed_at) VALUES (?, ?, datetime('now'))"
            " ON CONFLICT(part_id) DO UPDATE SET template = excluded.template,"
            " printed_at = excluded.printed_at",
            (int(part_id), template),
        )

    async def labeled(self, part_id: int) -> dict[str, Any] | None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT template, printed_at FROM part_label WHERE part_id = ?", (int(part_id),)
            ).fetchone()
        return {"template": row[0], "printed_at": row[1]} if row else None

    async def delete_location(self, location_id: int) -> None:
        """Remove an empty box: no stock and no boxes inside."""
        with self._wtx() as conn:
            if conn.execute(
                "SELECT 1 FROM stock WHERE location_id = ? LIMIT 1", (location_id,)
            ).fetchone() or conn.execute(
                "SELECT 1 FROM location WHERE parent_id = ? LIMIT 1", (location_id,)
            ).fetchone():
                raise StoreError(f"Pudełko #{location_id} nie jest puste")
            conn.execute(
                "DELETE FROM media WHERE owner_kind = 'location' AND owner_id = ?",
                (location_id,),
            )
            conn.execute("DELETE FROM location WHERE id = ?", (location_id,))

    def _add_media(
        self,
        conn: sqlite3.Connection,
        owner_kind: str,
        owner_id: int,
        name: str,
        url: str,
        kind: MediaKind,
        *,
        main_if_empty: bool = False,
    ) -> int:
        position = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM media WHERE owner_kind = ? AND owner_id = ?",
            (owner_kind, owner_id),
        ).fetchone()[0]
        cursor = conn.execute(
            "INSERT INTO media (owner_kind, owner_id, name, kind, url, source_url, image, "
            "position) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                owner_kind,
                owner_id,
                name,
                kind.value,
                url,
                url,
                int(kind is MediaKind.PHOTO),
                position,
            ),
        )
        if main_if_empty:
            has_main = conn.execute(
                "SELECT 1 FROM media WHERE owner_kind = ? AND owner_id = ? AND is_main = 1",
                (owner_kind, owner_id),
            ).fetchone()
            if not has_main:
                conn.execute(
                    "UPDATE media SET is_main = 1 WHERE id = ?", (cursor.lastrowid,)
                )
        return cursor.lastrowid

    async def add_part_photo(self, part_id: int, url: str, name: str) -> str:
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            media_id = self._add_media(
                conn, "part", part_id, name, url, MediaKind.PHOTO
            )
        return _ref("media", media_id)

    async def add_location_photo(self, location_id: int, url: str, name: str) -> None:
        with self._wtx() as conn:
            media_id = self._add_media(
                conn, "location", location_id, name, url, MediaKind.PHOTO
            )
            conn.execute(
                "UPDATE media SET is_main = (id = ?) WHERE owner_kind = 'location' AND owner_id = ?",
                (media_id, location_id),
            )

    async def set_main_photo(self, part_id: int, media_id: int | None) -> None:
        with self._wtx() as conn:
            conn.execute(
                "UPDATE media SET is_main = (id IS ?) WHERE owner_kind = 'part' AND owner_id = ?",
                (media_id, part_id),
            )

    async def delete_media(self, media_id: int) -> None:
        self._write(None, "DELETE FROM media WHERE id = ?", (media_id,))

    async def create_category(self, name: str, parent_id: int | None = None) -> Category:
        category_id = self._write(
            None,
            "INSERT INTO category (name, parent_id) VALUES (?, ?)",
            (name, parent_id),
        )
        return next(c for c in await self.list_categories() if c.id == category_id)

    def _require_category(self, conn: sqlite3.Connection, category_id: int) -> None:
        if not conn.execute(
            "SELECT 1 FROM category WHERE id = ?", (category_id,)
        ).fetchone():
            raise StoreNotFound(f"Nie ma kategorii #{category_id}", status=404)

    async def rename_category(self, category_id: int, name: str) -> None:
        with self._wtx() as conn:
            self._require_category(conn, category_id)
            conn.execute(
                "UPDATE category SET name = ? WHERE id = ?", (name, category_id)
            )
            parts = [
                row["id"]
                for row in conn.execute(
                    "SELECT id FROM part WHERE category_id = ?", (category_id,)
                )
            ]
            self.reindex(conn, parts)

    async def move_category(self, category_id: int, parent_id: int | None) -> None:
        """Put a category under another one (`None` = top level). The caller
        checks for loops; the store only refuses missing categories."""
        with self._wtx() as conn:
            self._require_category(conn, category_id)
            if parent_id is not None:
                self._require_category(conn, parent_id)
            conn.execute(
                "UPDATE category SET parent_id = ? WHERE id = ?",
                (parent_id, category_id),
            )

    async def merge_categories(self, source_id: int, target_id: int) -> int:
        """Move every part and subcategory of `source_id` into `target_id`,
        then remove the empty source — one operation, undone as one.
        Returns the number of parts moved."""
        if source_id == target_id:
            raise StoreRefused("Kategorii nie da się scalić z nią samą.")
        with self._wtx() as conn:
            self._require_category(conn, source_id)
            self._require_category(conn, target_id)
            parts = [
                row["id"]
                for row in conn.execute(
                    "SELECT id FROM part WHERE category_id = ?", (source_id,)
                )
            ]
            conn.execute(
                "UPDATE part SET category_id = ?, updated_at = datetime('now') "
                "WHERE category_id = ?",
                (target_id, source_id),
            )
            conn.execute(
                "UPDATE category SET parent_id = ? WHERE parent_id = ?",
                (target_id, source_id),
            )
            conn.execute("DELETE FROM category WHERE id = ?", (source_id,))
            self.reindex(conn, parts)
        return len(parts)

    # --- what sits inside a thing (ADR-044) -----------------------------------------

    @staticmethod
    def _content(row: sqlite3.Row) -> Content:
        return Content(
            id=row["id"],
            part_id=row["part_id"],
            text=row["text"],
            amount=_whole(row["amount"]),
            position=row["position"],
        )

    async def contents(self, part_id: int) -> dict[str, Any]:
        """What sits inside a part: `stock` — entries of other parts mounted in
        it, each `{"part_id", "name", "stock": Stock}`; `lines` — plain text."""
        with self._tx() as conn:
            self._require_part(conn, part_id)
            paths = self._paths(conn.execute("SELECT * FROM location").fetchall())
            hosts = self._host_names(conn)
            rows = conn.execute(
                "SELECT stock.*, part.name AS part_name FROM stock "
                "JOIN part ON part.id = stock.part_id WHERE stock.host_part_id = ? "
                "ORDER BY stock.id",
                (part_id,),
            ).fetchall()
            lines = conn.execute(
                "SELECT * FROM part_content WHERE part_id = ? ORDER BY position, id", (part_id,)
            ).fetchall()
        return {
            "stock": [
                {
                    "part_id": row["part_id"],
                    "name": row["part_name"],
                    "stock": self._stock(row, paths, hosts),
                }
                for row in rows
            ],
            "lines": [self._content(row) for row in lines],
        }

    async def get_content_line(self, line_id: int) -> Content:
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM part_content WHERE id = ?", (line_id,)).fetchone()
        if row is None:
            raise StoreNotFound(f"Nie ma wpisu zawartości #{line_id}", status=404)
        return self._content(row)

    async def add_content_line(self, part_id: int, text: str, amount: float = 1) -> Content:
        text = (text or "").strip()
        if not text:
            raise StoreRefused("Wpis zawartości nie może być pusty.")
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            cursor = conn.execute(
                "INSERT INTO part_content (part_id, text, amount, position) VALUES (?, ?, ?, "
                "(SELECT COALESCE(MAX(position), 0) + 1 FROM part_content WHERE part_id = ?))",
                (part_id, text, amount, part_id),
            )
            self.reindex(conn, [part_id])
            line_id = cursor.lastrowid
        return await self.get_content_line(line_id)

    async def update_content_line(
        self, line_id: int, *, text: Any = KEEP, amount: Any = KEEP
    ) -> Content:
        sets: dict[str, Any] = {}
        if text is not KEEP:
            text = (text or "").strip()
            if not text:
                raise StoreRefused("Wpis zawartości nie może być pusty.")
            sets["text"] = text
        if amount is not KEEP:
            sets["amount"] = amount
        line = await self.get_content_line(line_id)
        if sets:
            with self._wtx() as conn:
                assignments = ", ".join(f"{column} = ?" for column in sets)
                conn.execute(
                    f"UPDATE part_content SET {assignments} WHERE id = ?",  # noqa: S608
                    (*sets.values(), line_id),
                )
                self.reindex(conn, [line.part_id])
        return await self.get_content_line(line_id)

    async def delete_content_line(self, line_id: int) -> None:
        line = await self.get_content_line(line_id)
        with self._wtx() as conn:
            conn.execute("DELETE FROM part_content WHERE id = ?", (line_id,))
            self.reindex(conn, [line.part_id])

    # --- inventory settings with history (migration 8) ------------------------------

    async def hub_settings(self) -> dict[str, Any]:
        """Saved inventory settings by key; a key never saved is missing."""
        with self._tx() as conn:
            rows = conn.execute("SELECT key, value_json FROM hub_setting").fetchall()
        return {row["key"]: json.loads(row["value_json"]) for row in rows}

    async def set_hub_setting(self, key: str, value: Any) -> None:
        self._write(
            None,
            "INSERT INTO hub_setting (key, value_json) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
            (key, json.dumps(value, ensure_ascii=False, sort_keys=True)),
        )

    async def create_part(
        self,
        name: str,
        category_id: int,
        *,
        description: str = "",
        mpn: str = "",
        needs_review: bool = False,
        notes: str = "",
    ) -> Part:
        part_id = self._write(
            None,
            "INSERT INTO part (name, category_id, description, mpn, needs_review, notes) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, category_id, description, mpn, int(needs_review), notes),
        )
        with self._wtx() as conn:
            self.reindex(conn, [part_id])
        return await self.get_part(part_id, full=False)

    async def attach_photos(
        self, part_id: int, photos: list[tuple[str, str]]
    ) -> list[str]:
        if not photos:
            return []
        with self._wtx() as conn:
            ids = [
                self._add_media(conn, "part", part_id, name, url, MediaKind.PHOTO)
                for name, url in photos
            ]
            conn.execute(
                "UPDATE media SET is_main = (id = ?) WHERE owner_kind = 'part' AND owner_id = ?",
                (ids[0], part_id),
            )
        return [_ref("media", i) for i in ids]

    async def set_rating(
        self, part_id: int, rating: dict[str, Any], version: str = ""
    ) -> list[str]:
        from datetime import date

        rated_on = date.today().isoformat() + (
            f" · profil {version}" if version else ""
        )
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            conn.execute("DELETE FROM rating WHERE part_id = ?", (part_id,))
            cursor = conn.execute(
                "INSERT INTO rating (part_id, stars, why, project, rated_on, price, "
                "price_currency, price_source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    part_id,
                    rating["stars"],
                    rating.get("why") or "",
                    rating.get("project") or "",
                    rated_on,
                    rating.get("price"),
                    (rating.get("price_currency") or "zł")
                    if rating.get("price") is not None
                    else "",
                    rating.get("price_source") or "",
                ),
            )
        return [_ref("rating", cursor.lastrowid)]

    async def add_supplier(self, name: str) -> list[str]:
        supplier_id = self._write(
            None, "INSERT INTO supplier (name) VALUES (?)", (name,)
        )
        return [_ref("supplier", supplier_id)]

    async def add_offer(
        self,
        part_id: int,
        supplier: Supplier | None,
        supplier_name: str,
        *,
        part_number: str = "",
        url: str = "",
        price: float | None = None,
        currency: str = "",
    ) -> list[str]:
        created: list[str] = []
        if supplier is None:
            created += await self.add_supplier(supplier_name)
            supplier_id = int(created[-1].rsplit("/", 1)[-1])
        else:
            supplier_id = supplier.id
        offer_id = self._write(
            part_id,
            "INSERT INTO offer (part_id, supplier_id, part_number, url, price, currency,"
            " checked_at) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))",
            (part_id, supplier_id, part_number, url, price, currency or ""),
        )
        created.append(_ref("offer", offer_id))
        return created

    async def add_media_from_url(
        self,
        part_id: int,
        name: str,
        url: str,
        kind: MediaKind,
        *,
        preview: bool = True,
        warnings: list[str] | None = None,
    ) -> str:
        """Download the file into `media_dir` and attach it; when the download
        fails, keep the link and say so in `warnings` (the shop's address may
        die with its next rebuild)."""
        file_ref = None
        try:
            data, content_type = await self.downloader(url)
            file_ref = self._save_file(part_id, name, url, content_type, data)
        except Exception as exc:  # noqa: BLE001 — a link is still better than nothing
            if warnings is not None:
                warnings.append(
                    f"{name}: nie udało się pobrać pliku ({exc}) — został sam odnośnik, "
                    "zniknie, gdy sklep przebuduje adresy."
                )
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            media_id = self._add_media(
                conn, "part", part_id, name, url, MediaKind(kind), main_if_empty=preview
            )
            if file_ref:
                conn.execute(
                    "UPDATE media SET url = NULL, file_ref = ?, image = ? WHERE id = ?",
                    (file_ref, int(MediaKind(kind) is MediaKind.PHOTO), media_id),
                )
        return _ref("media", media_id)

    def _save_file(
        self, part_id: int, name: str, url: str, content_type: str, data: bytes
    ) -> str:
        """Write a downloaded file under `media_dir/files/part/<id>/`; returns
        its `file_ref` (served by `read_file`)."""
        suffix = Path(url.split("?", 1)[0]).suffix.lower()
        if not suffix or len(suffix) > 6:
            suffix = mimetypes.guess_extension(content_type or "") or ".bin"
        slug = "".join(ch if ch.isalnum() else "-" for ch in fold(name)).strip("-")[:60]
        relative = (
            Path("files")
            / "part"
            / str(part_id)
            / f"{slug or 'plik'}-{uuid.uuid4().hex[:8]}{suffix}"
        )
        target = self.media_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return "/" + relative.as_posix()

    async def delete_param(self, part_id: int, name: str) -> int:
        """Remove the part's parameters of this name (not a tester measurement,
        which has its own table). Returns how many went."""
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            gone = conn.execute(
                "DELETE FROM part_param WHERE part_id = ? AND name = ?", (part_id, name)
            ).rowcount
            self.reindex(conn, [part_id])
        return gone

    async def add_params(
        self, part_id: int, params: list[dict[str, Any]], *, source: str = ""
    ) -> list[str]:
        # "supplier" alone (no name) is what parameters got before the source
        # was kept; the card shows no label for it.
        default_source = source or "supplier"
        created: list[str] = []
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            measured = [p for p in params if p.get("group") == MEASUREMENT_GROUP]
            plain = [p for p in params if p.get("group") != MEASUREMENT_GROUP]
            position = self._next_position(conn, part_id)
            for param in plain:
                cursor = conn.execute(
                    "INSERT INTO part_param (part_id, name, display, text_value, value_num, "
                    "value_min, value_max, unit, symbol, grp, source, position) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        part_id,
                        param["name"],
                        display_value(
                            str(param.get("value") or ""),
                            param.get("typical"),
                            str(param.get("unit") or ""),
                            param.get("min"),
                            param.get("max"),
                        ),
                        str(param.get("value") or ""),
                        param.get("typical"),
                        param.get("min"),
                        param.get("max"),
                        str(param.get("unit") or ""),
                        str(param.get("symbol") or ""),
                        str(param.get("group") or ""),
                        str(param.get("source") or default_source),
                        position,
                    ),
                )
                position += 1
                created.append(_ref("param", cursor.lastrowid))
            if measured:
                rows = []
                for param in measured:
                    rows.append(
                        {
                            "name": param["name"],
                            "display": display_value(
                                str(param.get("value") or ""),
                                param.get("typical"),
                                str(param.get("unit") or ""),
                            ),
                            "text_value": str(param.get("value") or ""),
                            "value_num": param.get("typical"),
                            "value_min": None,
                            "value_max": None,
                            "unit": str(param.get("unit") or ""),
                            "position": position,
                        }
                    )
                    position += 1
                cursor = conn.execute(
                    "INSERT INTO measurement (part_id, params_json, taken_at, source) "
                    "VALUES (?, ?, datetime('now'), 'tester')",
                    (part_id, json.dumps(rows, ensure_ascii=False)),
                )
                created.append(_ref("measurement", cursor.lastrowid))
            self.reindex(conn, [part_id])
        return created

    # --- module descriptions (ADR-034) ------------------------------------------------

    @staticmethod
    def _module_def(row: sqlite3.Row, parts: list[int]) -> dict[str, Any]:
        data = dict(row)
        data["pins"] = json.loads(data.pop("pins_json") or "[]")
        data["parts"] = parts
        return data

    def _module_def_row(self, conn: sqlite3.Connection, def_id: int) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM module_def WHERE id = ?", (def_id,)).fetchone()
        if row is None:
            raise StoreNotFound(f"Nie ma opisu modułu nr {def_id}", status=404)
        parts = [
            r[0]
            for r in conn.execute(
                "SELECT part_id FROM part_module_def WHERE module_def_id = ? ORDER BY part_id",
                (def_id,),
            )
        ]
        return self._module_def(row, parts)

    async def list_module_defs(self) -> list[dict[str, Any]]:
        """Every module description with the parts that use it."""
        with self._tx() as conn:
            links: dict[int, list[int]] = {}
            for part_id, def_id in conn.execute(
                "SELECT part_id, module_def_id FROM part_module_def ORDER BY part_id"
            ):
                links.setdefault(def_id, []).append(part_id)
            rows = conn.execute("SELECT * FROM module_def ORDER BY name, id").fetchall()
        return [self._module_def(r, links.get(r["id"], [])) for r in rows]

    async def get_module_def(self, def_id: int) -> dict[str, Any]:
        with self._tx() as conn:
            return self._module_def_row(conn, def_id)

    async def module_def_for_part(self, part_id: int) -> dict[str, Any] | None:
        """The description a part uses, or None. `StoreNotFound` for no such part."""
        with self._tx() as conn:
            self._require_part(conn, part_id)
            link = conn.execute(
                "SELECT module_def_id FROM part_module_def WHERE part_id = ?", (part_id,)
            ).fetchone()
            return self._module_def_row(conn, link[0]) if link else None

    async def save_module_def(
        self, def_id: int | None, fields: Mapping[str, Any], *, reason: str = ""
    ) -> dict[str, Any]:
        """Create (`def_id=None`) or change a description; checked by
        `module_defs.clean`. Each change raises `version`. A change of pins or
        row pitch makes a verified description a draft again, unless the same
        call says `status`."""
        from ..module_defs import clean

        data = clean(fields, partial=def_id is not None)
        if data.get("status") == "verified":
            data.setdefault("verified_by", self.actor)
            if not data.get("verified_at"):
                data["verified_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        with self._wtx(reason) as conn:
            if def_id is None:
                data.setdefault("status", "draft")
                columns = ", ".join(data)
                marks = ", ".join("?" * len(data))
                cursor = conn.execute(
                    f"INSERT INTO module_def ({columns}) VALUES ({marks})",  # noqa: S608
                    tuple(data.values()),
                )
                return self._module_def_row(conn, cursor.lastrowid)
            current = self._module_def_row(conn, def_id)
            before = {**current, "pins_json": json.dumps(current["pins"], ensure_ascii=False)}
            changed = {k: v for k, v in data.items() if before.get(k) != v}
            if not changed:
                return current
            content = {"pins_json", "row_pitch", "kicad_symbol", "kicad_footprint"}
            if changed.keys() & content and "status" not in data:
                changed.update(status="draft", verified_by="", verified_at=None)
            if changed.get("status") == "draft":
                changed.update(verified_by="", verified_at=None)
            sets = ", ".join(f"{k} = ?" for k in changed)
            conn.execute(
                f"UPDATE module_def SET {sets}, version = version + 1, "  # noqa: S608
                "updated_at = datetime('now') WHERE id = ?",
                (*changed.values(), def_id),
            )
            return self._module_def_row(conn, def_id)

    async def verify_module_def(self, def_id: int, by: str, note: str = "") -> dict[str, Any]:
        """„Sprawdzone”: the description becomes verified, by whom and when."""
        fields: dict[str, Any] = {"status": "verified", "verified_by": by or self.actor}
        if note:
            current = await self.get_module_def(def_id)
            fields["notes"] = "\n".join(x for x in (current["notes"], note) if x)
        return await self.save_module_def(def_id, fields, reason="sprawdzone")

    async def link_module_def(self, part_id: int, def_id: int | None) -> dict[str, Any] | None:
        """Make a part use a description (`None` = none). Returns what it uses now."""
        with self._wtx() as conn:
            self._require_part(conn, part_id)
            link = conn.execute(
                "SELECT id, module_def_id FROM part_module_def WHERE part_id = ?", (part_id,)
            ).fetchone()
            if def_id is None:
                if link:
                    conn.execute("DELETE FROM part_module_def WHERE id = ?", (link["id"],))
                return None
            self._module_def_row(conn, def_id)
            if link is None:
                conn.execute(
                    "INSERT INTO part_module_def (part_id, module_def_id) VALUES (?, ?)",
                    (part_id, def_id),
                )
            elif link["module_def_id"] != def_id:
                conn.execute(
                    "UPDATE part_module_def SET module_def_id = ? WHERE id = ?",
                    (def_id, link["id"]),
                )
            return self._module_def_row(conn, def_id)

    # --- sorting plan (ADR-038; our own database only) ---------------------------

    async def list_placements(self) -> list[dict[str, Any]]:
        """Every proposal: part → existing box (`location_id`) or a box to
        create (`box_name`), with the reason."""
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT part_id, location_id, box_name, reason, actor, created_at "
                "FROM placement ORDER BY location_id, box_name, part_id"
            ).fetchall()
        return [dict(row) for row in rows]

    async def set_placements(
        self, entries: Iterable[tuple[int, int | None, str] | tuple[int, int | None, str, str]],
        *, actor: str | None = None,
    ) -> int:
        """Propose a target for parts — (part_id, location_id, reason[, box_name]).
        `location_id=None` with a `box_name` = a box that does not exist yet.
        A new proposal for a part replaces the old one. Returns how many."""
        entries = list(entries)
        with self._tx() as conn:
            for entry in entries:
                part_id, location_id, reason = entry[0], entry[1], entry[2]
                box_name = (entry[3] if len(entry) > 3 else "").strip()
                self._require_part(conn, part_id)
                if location_id is not None:
                    box_name = ""
                    if conn.execute(
                        "SELECT 1 FROM location WHERE id = ?", (location_id,)
                    ).fetchone() is None:
                        raise StoreNotFound(f"Nie ma pudełka #{location_id}", status=404)
                elif not box_name:
                    raise StoreRefused("Propozycja bez pudełka i bez nazwy nowego.")
                conn.execute(
                    "INSERT INTO placement (part_id, location_id, box_name, reason, actor) "
                    "VALUES (?, ?, ?, ?, ?) ON CONFLICT(part_id) DO UPDATE SET "
                    "location_id = excluded.location_id, box_name = excluded.box_name, "
                    "reason = excluded.reason, actor = excluded.actor, "
                    "created_at = datetime('now')",
                    (part_id, location_id, box_name, reason, actor or self.actor),
                )
        return len(entries)

    async def drop_placements(self, part_ids: Iterable[int]) -> int:
        """Forget the proposals of these parts (put away, or "not here")."""
        ids = list(part_ids)
        if not ids:
            return 0
        with self._tx() as conn:
            marks = ", ".join("?" * len(ids))
            cursor = conn.execute(
                f"DELETE FROM placement WHERE part_id IN ({marks})",  # noqa: S608
                tuple(ids),
            )
            return cursor.rowcount

    # --- project boxes (ADR-048; our own database only) ------------------------------

    async def list_project_boxes(self) -> list[dict[str, Any]]:
        """Every marked box: `{location_id, project_id, project_name, created_at}`."""
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT b.location_id, b.project_id, COALESCE(p.name, '') AS project_name, "
                "b.created_at FROM project_box b LEFT JOIN project p ON p.id = b.project_id "
                "ORDER BY b.location_id"
            ).fetchall()
        return [dict(row) for row in rows]

    async def set_project_box(self, location_id: int, project_id: int | None) -> dict[str, Any]:
        """Mark a box as a project box and link it to `project_id` (None: marked,
        not linked). Returns the previous state `{marked, project}` for undo."""
        with self._tx() as conn:
            row = conn.execute(
                "SELECT id, parent_id, name FROM location WHERE id = ?", (location_id,)
            ).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma pudełka #{location_id}", status=404)
            if project_id is not None and conn.execute(
                "SELECT 1 FROM project WHERE id = ?", (project_id,)
            ).fetchone() is None:
                raise StoreRefused(f"Nie ma projektu #{project_id}.")
            old = conn.execute(
                "SELECT project_id FROM project_box WHERE location_id = ?", (location_id,)
            ).fetchone()
            conn.execute(
                "INSERT INTO project_box (location_id, project_id) VALUES (?, ?) "
                "ON CONFLICT(location_id) DO UPDATE SET project_id = excluded.project_id",
                (location_id, project_id),
            )
        return {"marked": old is not None, "project": old[0] if old else None}

    async def drop_project_box(self, location_id: int) -> dict[str, Any]:
        """Unmark a box. Returns the previous state `{marked, project}`."""
        with self._tx() as conn:
            old = conn.execute(
                "SELECT project_id FROM project_box WHERE location_id = ?", (location_id,)
            ).fetchone()
            conn.execute("DELETE FROM project_box WHERE location_id = ?", (location_id,))
        return {"marked": old is not None, "project": old[0] if old else None}

    # --- history and undo -------------------------------------------------------------

    async def history(
        self, limit: int = 50, actor: str | None = None, part_id: int | None = None
    ) -> list[dict[str, Any]]:
        """Recent operations, newest first; each with its changes.

        One operation (`batch`) = one thing done in the app or by the agent;
        it is undone as a whole."""
        where, args = ("WHERE batch IS NOT NULL", [])
        if actor:
            where += " AND actor = ?"
            args.append(actor)
        if part_id is not None:
            # The part's own row, rows that point at it (`part_id`), and its
            # photos (`media` owned by the part).
            row = "json(COALESCE(after_json, before_json))"
            where += (
                " AND batch IN (SELECT batch FROM history WHERE batch IS NOT NULL AND ("
                "(entity = 'part' AND entity_id = ?)"
                f" OR json_extract({row}, '$.part_id') = ?"
                f" OR (entity = 'media' AND json_extract({row}, '$.owner_kind') = 'part'"
                f" AND json_extract({row}, '$.owner_id') = ?)))"
            )
            args += [part_id, part_id, part_id]
        with self._tx() as conn:
            batches = conn.execute(
                f"SELECT batch, MIN(at) AS at, actor, reason, MAX(id) AS last FROM history "  # noqa: S608
                f"{where} GROUP BY batch ORDER BY last DESC LIMIT ?",
                (*args, limit),
            ).fetchall()
            out = []
            for batch in batches:
                rows = conn.execute(
                    "SELECT * FROM history WHERE batch = ? ORDER BY id",
                    (batch["batch"],),
                ).fetchall()
                changes = [self._change(row) for row in rows]
                # A save that changed nothing (same value written again) is
                # not news — keep it out of the list.
                changes = [c for c in changes if c["op"] != "update" or c["fields"]]
                if not changes:
                    continue
                changes = [self._describe(c) for c in changes]
                out.append(
                    {
                        "batch": batch["batch"],
                        "at": batch["at"],
                        "actor": batch["actor"],
                        "reason": batch["reason"],
                        "changes": changes,
                    }
                )
        return out

    @staticmethod
    def _describe(change: dict[str, Any]) -> dict[str, Any]:
        """Read-time only (never in `_change`, which undo compares with the live row): an
        answer to the assistant's question gets a `name` — „question” → „answer”, shortened —
        in `before`/`after`, the one field the frozen /hub/ History prints next to the
        entity. /hub2/ ignores it (it renders `text` and `answer` itself). Old rows too."""
        if change["entity"] != "assistant_question":
            return change
        row = change["after"] or change["before"] or {}

        def short(text: Any, limit: int) -> str:
            text = " ".join(str(text or "").split())
            return text if len(text) <= limit else text[: limit - 1] + "…"

        name = f"„{short(row.get('text'), 90)}” → „{short(row.get('answer'), 60)}”"
        out = dict(change)
        for side in ("before", "after"):
            if out[side] is not None:
                out[side] = {**out[side], "name": name}
        return out

    @staticmethod
    def _change(row: sqlite3.Row) -> dict[str, Any]:
        before = json.loads(row["before_json"]) if row["before_json"] else None
        after = json.loads(row["after_json"]) if row["after_json"] else None
        fields = {}
        if before and after:
            fields = {
                key: [before.get(key), after.get(key)]
                for key in after
                if before.get(key) != after.get(key) and key != "updated_at"
            }
        return {
            "entity": row["entity"],
            "id": row["entity_id"],
            "op": row["op"],
            "fields": fields,
            "before": before,
            "after": after,
        }

    async def undo(self, batch: str) -> dict[str, Any]:
        """Undo one operation. Refused when a later change touched the same
        rows — undoing then would silently throw that later change away."""
        with self._wtx(reason=f"cofnięcie {batch}") as conn:
            rows = conn.execute(
                "SELECT * FROM history WHERE batch = ? ORDER BY id DESC", (batch,)
            ).fetchall()
            if not rows:
                raise StoreNotFound(f"Nie ma operacji {batch} w historii", status=404)
            conn.execute("PRAGMA defer_foreign_keys = ON")
            touched_parts: set[int] = set()
            for row in rows:
                change = self._change(row)
                table, entity_id = row["entity"], row["entity_id"]
                current = conn.execute(
                    f"SELECT * FROM {table} WHERE id = ?",
                    (entity_id,),  # noqa: S608
                ).fetchone()
                now = dict(current) if current else None
                expected = change["after"]
                # Only the columns the history row knows: a column added by a
                # later migration (before its triggers were rebuilt) is not a change.
                known = set(expected or {}) - {"updated_at"}
                comparable = (
                    {k: v for k, v in (now or {}).items() if k in known},
                    {k: v for k, v in (expected or {}).items() if k in known},
                )
                if (now is None) != (expected is None) or (
                    now and comparable[0] != comparable[1]
                ):
                    raise StoreRefused(
                        "Tej zmiany nie da się cofnąć: później zmieniono to samo "
                        f"({table} #{entity_id}). Cofnij najpierw nowsze zmiany."
                    )
                before = change["before"]
                if before is None:
                    conn.execute(f"DELETE FROM {table} WHERE id = ?", (entity_id,))  # noqa: S608
                elif now is None:
                    columns = ", ".join(before)
                    marks = ", ".join("?" * len(before))
                    conn.execute(
                        f"INSERT INTO {table} ({columns}) VALUES ({marks})",  # noqa: S608
                        tuple(before.values()),
                    )
                else:
                    sets = ", ".join(f"{k} = ?" for k in before if k != "id")
                    conn.execute(
                        f"UPDATE {table} SET {sets} WHERE id = ?",  # noqa: S608
                        (*[v for k, v in before.items() if k != "id"], entity_id),
                    )
                for state in (before, expected):
                    if state:
                        part_id = (
                            state["id"] if table == "part" else state.get("part_id")
                        )
                        if table == "media" and state.get("owner_kind") == "part":
                            part_id = state.get("owner_id")
                        if part_id:
                            touched_parts.add(int(part_id))
            existing = [
                pid
                for pid in touched_parts
                if conn.execute("SELECT 1 FROM part WHERE id = ?", (pid,)).fetchone()
            ]
            for pid in touched_parts - set(existing):
                conn.execute("DELETE FROM part_search WHERE rowid = ?", (pid,))
            self.reindex(conn, existing)
        return {"undone": batch, "changes": len(rows), "parts": sorted(touched_parts)}

    # --- import -----------------------------------------------------------------------

    def replace_all(
        self, data: Mapping[str, list[Mapping[str, Any]]]
    ) -> dict[str, int]:
        """Replace the whole inventory with `data` in one transaction — the
        importer's way in. Keys: category, location, supplier, part, part_param,
        stock, media, offer, measurement, rating; each a list of rows."""
        order = [
            "category",
            "location",
            "supplier",
            "part",
            "part_param",
            "stock",
            "media",
            "offer",
            "measurement",
            "rating",
        ]
        counts: dict[str, int] = {}
        conn = self.connect()
        conn.isolation_level = None  # explicit BEGIN/COMMIT below
        try:
            conn.execute("PRAGMA foreign_keys=OFF")
            conn.execute("BEGIN")
            # A copy, not a change: the history triggers skip actor 'import'.
            conn.execute(
                "UPDATE history_context SET actor = 'import', reason = 'import', "
                "batch = NULL WHERE id = 1"
            )
            for table in reversed(order):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM part_search")
            for table in order:
                rows = data.get(table) or []
                for row in rows:
                    columns = ", ".join(row)
                    marks = ", ".join("?" * len(row))
                    conn.execute(
                        f"INSERT INTO {table} ({columns}) VALUES ({marks})",
                        tuple(row.values()),
                    )
                counts[table] = len(rows)
            # Units are ours (ADR-041): a unit of a part the import no longer has goes.
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'unit'").fetchone():
                conn.execute("DELETE FROM unit WHERE part_id NOT IN (SELECT id FROM part)")
            # Module descriptions are ours, not imported; a link to a part the
            # import no longer has goes (the description itself stays).
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'part_module_def'"
            ).fetchone():
                conn.execute(
                    "DELETE FROM part_module_def WHERE part_id NOT IN (SELECT id FROM part)"
                )
            problems = conn.execute("PRAGMA foreign_key_check").fetchall()
            if problems:
                raise StoreError(
                    f"Import: {len(problems)} zerwanych powiązań, np. {tuple(problems[0])}"
                )
            self.reindex(conn)
            conn.execute("UPDATE history_context SET actor = 'person' WHERE id = 1")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.close()
        return counts


    # --- units: single pieces under a part (ADR-041, stage 14.1) -----------------------
    #
    # Optional: a part without units works as before. `unit` and `measurement`
    # are tracked, so adding units or a measurement can be undone. Files of a
    # measurement (CSV, chart) are `media` rows with `owner_kind = 'measurement'`.

    def _unit_rows(
        self, conn: sqlite3.Connection, where: str = "", args: tuple = ()
    ) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT unit.*, part.name AS part_name FROM unit "
            f"JOIN part ON part.id = unit.part_id {where} "  # noqa: S608
            "ORDER BY unit.part_id, substr(unit.label, 1, 1), "
            "CAST(substr(unit.label, 2) AS INTEGER)",
            args,
        ).fetchall()
        if not rows:
            return []
        ids = [row["id"] for row in rows]
        marks = ",".join("?" * len(ids))
        measured: dict[int, list[dict[str, Any]]] = {}
        for m in conn.execute(
            f"SELECT * FROM measurement WHERE unit_id IN ({marks}) ORDER BY taken_at, id",  # noqa: S608
            ids,
        ).fetchall():
            measured.setdefault(m["unit_id"], []).append(self._measurement(conn, m, files=False))
        paths = self._paths(conn.execute("SELECT * FROM location").fetchall())
        stock_ids = {row["stock_id"] for row in rows if row["stock_id"] is not None}
        places: dict[int, Stock] = {}
        if stock_ids:
            stock_marks = ",".join("?" * len(stock_ids))
            for st in conn.execute(
                f"SELECT * FROM stock WHERE id IN ({stock_marks})",  # noqa: S608
                tuple(stock_ids),
            ).fetchall():
                places[st["id"]] = self._stock(st, paths)
        out = []
        for row in rows:
            history = measured.get(row["id"], [])
            stock = places.get(row["stock_id"]) if row["stock_id"] is not None else None
            place = ""
            if stock is not None and stock.location is not None and stock.location.known:
                place = stock.location.code
            last = history[-1] if history else None
            out.append(
                {
                    "id": row["id"],
                    "label": row["label"],
                    "part_id": row["part_id"],
                    "part_name": row["part_name"],
                    "status": row["status"],
                    "stock_id": row["stock_id"],
                    "place": place,
                    "note": row["note"],
                    "model": row["model"],
                    "created_at": row["created_at"],
                    "retired_at": row["retired_at"],
                    "measurements": len(history),
                    "last": last,
                }
            )
        return out

    def _measurement(
        self, conn: sqlite3.Connection, row: sqlite3.Row, *, files: bool = True
    ) -> dict[str, Any]:
        from ..units import headline

        params = json.loads(row["params_json"] or "[]")
        out = {
            "id": row["id"],
            "part_id": row["part_id"],
            "unit_id": row["unit_id"],
            "kind": row["kind"],
            "outcome": row["outcome"],
            "note": row["note"],
            "taken_at": row["taken_at"],
            "source": row["source"],
            "params": params,
        }
        out["result"] = headline(out)
        if files:
            out["files"] = [
                {"id": f["id"], "name": f["name"], "kind": f["kind"], "file_ref": f["file_ref"]}
                for f in conn.execute(
                    "SELECT * FROM media WHERE owner_kind = 'measurement' AND owner_id = ? "
                    "ORDER BY position, id",
                    (row["id"],),
                ).fetchall()
            ]
        return out

    async def list_units(self, part_id: int | None = None) -> list[dict[str, Any]]:
        """Units of one part (or of every part), each with its last measurement."""
        with self._tx() as conn:
            if part_id is None:
                return self._unit_rows(conn)
            return self._unit_rows(conn, "WHERE unit.part_id = ?", (part_id,))

    async def get_unit(self, unit: int | str) -> dict[str, Any]:
        """One unit by id or number ("A5"), with every measurement and its files."""
        from ..units import UnitError, normalize_label

        with self._tx() as conn:
            if isinstance(unit, int) or str(unit).isdigit():
                found = self._unit_rows(conn, "WHERE unit.id = ?", (int(unit),))
            else:
                try:
                    label = normalize_label(str(unit))
                except UnitError as exc:
                    raise StoreNotFound(str(exc), status=404) from exc
                found = self._unit_rows(conn, "WHERE unit.label = ?", (label,))
            if not found:
                raise StoreNotFound(f"Nie ma sztuki {unit}", status=404)
            out = found[0]
            out["history"] = [
                self._measurement(conn, m)
                for m in conn.execute(
                    "SELECT * FROM measurement WHERE unit_id = ? ORDER BY taken_at, id",
                    (out["id"],),
                ).fetchall()
            ]
        return out

    def _unit_letter(self, conn: sqlite3.Connection, part_id: int) -> str:
        from ..units import LETTERS_SETTING, is_battery, letters

        row = conn.execute("SELECT value_json FROM hub_setting WHERE key = ?", (LETTERS_SETTING,)).fetchone()
        chosen = letters(json.loads(row["value_json"]) if row else None)
        part = self._require_part(conn, part_id)
        category_path = ""
        if part["category_id"] is not None:
            paths = self._paths(conn.execute("SELECT * FROM category").fetchall())
            category_path = " ".join(paths.get(part["category_id"], ()))
        return chosen["battery"] if is_battery(category_path, part["name"]) else chosen["other"]

    def _check_stock(self, conn: sqlite3.Connection, part_id: int, stock_id: int | None) -> None:
        if stock_id is None:
            return
        row = conn.execute("SELECT part_id FROM stock WHERE id = ?", (stock_id,)).fetchone()
        if row is None or row["part_id"] != part_id:
            raise StoreRefused(f"Stan #{stock_id} nie należy do części #{part_id}")

    async def add_units(
        self,
        part_id: int,
        count: int = 1,
        *,
        labels: Iterable[str] | None = None,
        status: str = "unknown",
        note: str = "",
        stock_id: int | None = None,
        grow: bool = False,
        existing: int = 0,
    ) -> list[dict[str, Any]]:
        """New units of a part: the given numbers, or `count` next ones with
        the part's letter (A for batteries, S for the rest). One operation in
        the history.

        `grow=True`: these are pieces that just arrived (a second receiver,
        maybe broken — owner, 2026-11-24), so the quantity goes up by `count`
        on `stock_id` (or the part's first entry, or a new loose one).
        `existing=N` first numbers N pieces already on hand (state unknown, no
        note), so a part that gets its second piece has S1 and S2, not just S2."""
        from ..units import UnitError, check_status, next_labels, normalize_label

        try:
            check_status(status)
            wanted = [normalize_label(label) for label in labels] if labels else []
        except UnitError as exc:
            raise StoreRefused(str(exc)) from exc
        if not wanted and not 1 <= int(count) <= 200:
            raise StoreRefused("Naraz można dodać od 1 do 200 sztuk")
        if not 0 <= int(existing) <= 200:
            raise StoreRefused("Naraz można ponumerować od 0 do 200 sztuk")
        with self._wtx(f"sztuki części #{part_id}") as conn:
            self._require_part(conn, part_id)
            self._check_stock(conn, part_id, stock_id)
            if grow:
                if stock_id is None:
                    row = conn.execute(
                        "SELECT id FROM stock WHERE part_id = ? ORDER BY position, id LIMIT 1", (part_id,)
                    ).fetchone()
                    if row is None:
                        stock_id = conn.execute(
                            "INSERT INTO stock (part_id, amount) VALUES (?, 0)", (part_id,)
                        ).lastrowid
                    else:
                        stock_id = row["id"]
                conn.execute(
                    "UPDATE stock SET amount = amount + ? WHERE id = ?",
                    (len(wanted) or int(count), stock_id),
                )
                self.reindex(conn, [part_id])
            letter = self._unit_letter(conn, part_id)
            if existing:
                taken = [r["label"] for r in conn.execute("SELECT label FROM unit").fetchall()]
                for label in next_labels(letter, taken, int(existing)):
                    conn.execute(
                        "INSERT INTO unit (part_id, label, status, stock_id, note, created_at) "
                        "VALUES (?, ?, 'unknown', ?, '', ?)",
                        (part_id, label, stock_id, datetime.now(UTC).isoformat(timespec="seconds")),
                    )
            if not wanted:
                taken = [r["label"] for r in conn.execute("SELECT label FROM unit").fetchall()]
                wanted = next_labels(letter, taken, int(count))
            if len(set(wanted)) != len(wanted):
                raise StoreRefused("Ten sam numer sztuki podany dwa razy")
            for label in wanted:
                if conn.execute("SELECT 1 FROM unit WHERE label = ?", (label,)).fetchone():
                    raise StoreRefused(f"Numer {label} ma już inna sztuka — numery nie mogą się powtarzać")
                conn.execute(
                    "INSERT INTO unit (part_id, label, status, stock_id, note, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (part_id, label, status, stock_id, note,
                     datetime.now(UTC).isoformat(timespec="seconds")),
                )
            marks = ",".join("?" * len(wanted))
            return self._unit_rows(conn, f"WHERE unit.label IN ({marks})", tuple(wanted))

    async def update_unit(
        self,
        unit_id: int,
        *,
        label: Any = KEEP,
        status: Any = KEEP,
        note: Any = KEEP,
        stock_id: Any = KEEP,
        model: Any = KEEP,
    ) -> dict[str, Any]:
        """Change a unit's number, state, note, place or cell model. State `retired` stamps
        `retired_at`; leaving it clears the stamp."""
        from ..units import UnitError, check_status, normalize_label

        with self._wtx(f"sztuka #{unit_id}") as conn:
            row = conn.execute("SELECT * FROM unit WHERE id = ?", (unit_id,)).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma sztuki #{unit_id}", status=404)
            changes: dict[str, Any] = {}
            try:
                if label is not KEEP:
                    new = normalize_label(str(label))
                    other = conn.execute(
                        "SELECT id FROM unit WHERE label = ? AND id != ?", (new, unit_id)
                    ).fetchone()
                    if other:
                        raise StoreRefused(f"Numer {new} ma już inna sztuka — numery nie mogą się powtarzać")
                    changes["label"] = new
                if status is not KEEP:
                    changes["status"] = check_status(str(status))
                    if status == "retired" and row["status"] != "retired":
                        changes["retired_at"] = datetime.now(UTC).isoformat(timespec="seconds")
                    elif status != "retired":
                        changes["retired_at"] = None
            except UnitError as exc:
                raise StoreRefused(str(exc)) from exc
            if note is not KEEP:
                changes["note"] = str(note or "")
            if model is not KEEP:
                changes["model"] = str(model or "")
            if stock_id is not KEEP:
                self._check_stock(conn, row["part_id"], stock_id)
                changes["stock_id"] = stock_id
            if changes:
                sets = ", ".join(f"{k} = ?" for k in changes)
                conn.execute(
                    f"UPDATE unit SET {sets} WHERE id = ?",  # noqa: S608
                    (*changes.values(), unit_id),
                )
            return self._unit_rows(conn, "WHERE unit.id = ?", (unit_id,))[0]

    async def add_measurement(
        self,
        part_id: int,
        params: list[dict[str, Any]],
        *,
        unit_id: int | None = None,
        kind: str = "other",
        outcome: str = "",
        note: str = "",
        taken_at: str | None = None,
        source: str = "",
        files: Iterable[tuple[str, str, bytes]] = (),
    ) -> dict[str, Any]:
        """A measurement of a part or of one of its units, with files
        `(name, kind, bytes)` — kind `chart` (picture) or `data` (CSV)."""
        from ..units import KINDS, OUTCOMES

        if kind not in KINDS:
            raise StoreRefused(f"Nieznany rodzaj pomiaru: {kind}")
        if outcome and outcome not in OUTCOMES:
            raise StoreRefused(f"Nieznany powód końca testu: {outcome}")
        files = list(files)
        saved = []
        for name, file_kind, data in files:
            safe = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in Path(name).name)
            relative = Path("files") / "measurement" / str(part_id) / f"{uuid.uuid4().hex[:8]}-{safe or 'plik'}"
            target = self.media_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            saved.append((name, file_kind, "/" + relative.as_posix()))
        with self._wtx(f"pomiar części #{part_id}") as conn:
            self._require_part(conn, part_id)
            if unit_id is not None:
                owner = conn.execute("SELECT part_id FROM unit WHERE id = ?", (unit_id,)).fetchone()
                if owner is None or owner["part_id"] != part_id:
                    raise StoreRefused(f"Sztuka #{unit_id} nie należy do części #{part_id}")
            cursor = conn.execute(
                "INSERT INTO measurement (part_id, unit_id, params_json, taken_at, source, kind, "
                "outcome, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (part_id, unit_id, json.dumps(params, ensure_ascii=False),
                 taken_at or datetime.now(UTC).isoformat(timespec="seconds"),
                 source, kind, outcome, note),
            )
            measurement_id = cursor.lastrowid
            for position, (name, file_kind, ref) in enumerate(saved, start=1):
                conn.execute(
                    "INSERT INTO media (owner_kind, owner_id, name, kind, file_ref, image, position) "
                    "VALUES ('measurement', ?, ?, ?, ?, ?, ?)",
                    (measurement_id, name, file_kind, ref, int(file_kind == "chart"), position),
                )
            row = conn.execute("SELECT * FROM measurement WHERE id = ?", (measurement_id,)).fetchone()
            return self._measurement(conn, row)

    async def list_ic_tests(self, part_id: int) -> list[dict[str, Any]]:
        """Saved IC tests of a part and of its units (P8.7), newest first."""
        from ..ic_test import KIND, decode

        with self._tx() as conn:
            rows = conn.execute(
                "SELECT measurement.*, unit.label AS unit_label FROM measurement "
                "LEFT JOIN unit ON unit.id = measurement.unit_id "
                "WHERE measurement.part_id = ? AND measurement.kind = ? "
                "ORDER BY measurement.taken_at DESC, measurement.id DESC",
                (part_id, KIND),
            ).fetchall()
            return [decode(r, r["unit_label"] or "") for r in rows]

    async def delete_measurement(self, measurement_id: int) -> dict[str, Any]:
        """Remove a measurement and its files' rows — one undoable operation
        (the files stay on disk, so undo brings everything back)."""
        with self._wtx(f"usunięty pomiar #{measurement_id}") as conn:
            row = conn.execute("SELECT * FROM measurement WHERE id = ?", (measurement_id,)).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma pomiaru #{measurement_id}", status=404)
            conn.execute("DELETE FROM media WHERE owner_kind = 'measurement' AND owner_id = ?", (measurement_id,))
            conn.execute("DELETE FROM measurement WHERE id = ?", (measurement_id,))
            self.reindex(conn, [row["part_id"]])
            return {"id": measurement_id, "part_id": row["part_id"], "unit_id": row["unit_id"]}

    async def replace_tester_measurement(
        self, part_id: int, params: list[dict[str, Any]]
    ) -> list[str]:
        with self._wtx(f"nowy pomiar testerem części #{part_id}") as conn:
            if conn.execute("SELECT 1 FROM part WHERE id = ?", (part_id,)).fetchone() is None:
                raise StoreNotFound(f"Nie ma części #{part_id}", status=404)
            old = [
                row["id"]
                for row in conn.execute(
                    "SELECT id FROM measurement WHERE part_id = ? AND unit_id IS NULL"
                    " AND source = 'tester'",
                    (part_id,),
                )
            ]
            for mid in old:
                conn.execute(
                    "DELETE FROM media WHERE owner_kind = 'measurement' AND owner_id = ?",
                    (mid,),
                )
                conn.execute("DELETE FROM measurement WHERE id = ?", (mid,))
            self.reindex(conn, [part_id])
        return await self.add_params(part_id, params, source="tester")

    async def delete_unit(self, unit_id: int) -> dict[str, Any]:
        """Remove a unit made by mistake, with its measurements — one undoable
        operation. A unit that was really used goes to `retired` instead."""
        with self._wtx(f"usunięta sztuka #{unit_id}") as conn:
            row = conn.execute("SELECT * FROM unit WHERE id = ?", (unit_id,)).fetchone()
            if row is None:
                raise StoreNotFound(f"Nie ma sztuki #{unit_id}", status=404)
            for m in conn.execute("SELECT id FROM measurement WHERE unit_id = ?", (unit_id,)).fetchall():
                conn.execute("DELETE FROM media WHERE owner_kind = 'measurement' AND owner_id = ?", (m["id"],))
                conn.execute("DELETE FROM measurement WHERE id = ?", (m["id"],))
            conn.execute("DELETE FROM unit WHERE id = ?", (unit_id,))
            return {"id": unit_id, "label": row["label"], "part_id": row["part_id"]}

    async def get_measurement_file(self, media_id: int) -> dict[str, Any]:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM media WHERE owner_kind = 'measurement' AND id = ?", (media_id,)
            ).fetchone()
        if row is None:
            raise StoreNotFound(f"Nie ma pliku pomiaru {media_id}", status=404)
        return {"id": row["id"], "name": row["name"], "kind": row["kind"], "file_ref": row["file_ref"]}

    # --- project files on the hub's server (stage 11, ADR-032 pt 8) -------------------
    #
    # A project without a repository keeps its files here: `media` rows with
    # `owner_kind = 'project'`, `kind` = schematic | pcb | gerbers | bom | 3d |
    # assembly | other. They go through the history like every media row.

    @staticmethod
    def _project_file(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["owner_id"],
            "name": row["name"],
            "kind": row["kind"],
            "file_ref": row["file_ref"],
            "revision_id": row["revision_id"],
            "added_at": row["added_at"] or "",
        }

    async def add_project_file(
        self,
        project_id: int,
        name: str,
        kind: str,
        data: bytes,
        *,
        revision_id: int | None = None,
        added_at: str = "",
    ) -> dict[str, Any]:
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in Path(name).name)
        relative = (
            Path("files") / "project" / str(project_id) / f"{uuid.uuid4().hex[:8]}-{safe or 'plik'}"
        )
        target = self.media_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        with self._wtx(f"plik projektu {name}") as conn:
            position = conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM media "
                "WHERE owner_kind = 'project' AND owner_id = ?",
                (project_id,),
            ).fetchone()[0]
            cursor = conn.execute(
                "INSERT INTO media (owner_kind, owner_id, name, kind, file_ref, position, "
                "revision_id, added_at) VALUES ('project', ?, ?, ?, ?, ?, ?, ?)",
                (project_id, name, kind, "/" + relative.as_posix(), position, revision_id,
                 added_at),
            )
            row = conn.execute("SELECT * FROM media WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return self._project_file(row)

    async def list_project_files(self, project_id: int) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT * FROM media WHERE owner_kind = 'project' AND owner_id = ? "
                "ORDER BY id",
                (project_id,),
            ).fetchall()
        return [self._project_file(r) for r in rows]

    async def get_project_file(self, file_id: int) -> dict[str, Any]:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM media WHERE owner_kind = 'project' AND id = ?", (file_id,)
            ).fetchone()
        if row is None:
            raise StoreNotFound(f"Nie ma pliku projektu {file_id}", status=404)
        return self._project_file(row)

    async def set_project_file_revision(self, file_id: int, revision_id: int | None) -> None:
        with self._wtx() as conn:
            conn.execute(
                "UPDATE media SET revision_id = ? WHERE owner_kind = 'project' AND id = ?",
                (revision_id, file_id),
            )

    async def delete_project_file(self, file_id: int) -> None:
        """The row goes (undoable); the file on disk stays, so undo brings it back."""
        await self.get_project_file(file_id)
        with self._wtx("usunięty plik projektu") as conn:
            conn.execute("DELETE FROM media WHERE owner_kind = 'project' AND id = ?", (file_id,))


__all__ = ["SqliteStore", "StoreRefused", "display_value", "fold"]
