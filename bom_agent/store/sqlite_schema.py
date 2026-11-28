"""Schema of our own inventory database (stage 2 of the HobbyLab Hub plan).

Tables follow "Docelowy model danych" in `docs/PLAN.md`. The workarounds we
had on Part-DB become columns or tables: mount type and "no datasheet" are
part columns, the bag number is a stock column, the rating and the tester
measurement have their own tables instead of posing as parameters.

Migrations are numbered and applied in order; `PRAGMA user_version` says how
far a file got. A migration is never edited after it shipped — a change is a
new migration.

During stage 2 the file lives next to the intake queue (`hub.db` beside
`bom.db`) and is filled by the importer; nothing in the app reads it yet.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

# Tables whose every change goes to `history` (stage 3: history with undo).
TRACKED = (
    "part",
    "part_param",
    "stock",
    "location",
    "media",
    "offer",
    "measurement",
    "rating",
    "category",
    "supplier",
)


def history_triggers(conn: sqlite3.Connection) -> None:
    """Migration 2: history of changes, written by triggers.

    Every insert, update and delete in a tracked table leaves a row in
    `history` with the row before and after (JSON). Who did it and as part of
    which operation comes from the one-row `history_context`, which the store
    sets at the start of each write. Changes made by the importer
    (`actor = 'import'`) are not recorded — they are a copy, not a change.
    """
    conn.execute("ALTER TABLE history ADD COLUMN batch TEXT")
    conn.execute("ALTER TABLE history ADD COLUMN op TEXT")
    conn.execute("CREATE INDEX history_batch ON history(batch)")
    conn.execute(
        "CREATE TABLE history_context (id INTEGER PRIMARY KEY CHECK (id = 1), "
        "actor TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', batch TEXT)"
    )
    conn.execute("INSERT INTO history_context (id, actor) VALUES (1, 'person')")
    track(conn, TRACKED)


def track(conn: sqlite3.Connection, tables: tuple[str, ...]) -> None:
    """History triggers on `tables` (migration 2, and later migrations for
    tables they add)."""
    for table in tables:
        columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]

        def obj(alias: str, columns: list[str] = columns) -> str:
            pairs = ", ".join(f"'{c}', {alias}.{c}" for c in columns)
            return f"json_object({pairs})"

        for op, before, after, row in (
            ("insert", "NULL", obj("NEW"), "NEW"),
            ("update", obj("OLD"), obj("NEW"), "NEW"),
            ("delete", obj("OLD"), "NULL", "OLD"),
        ):
            conn.execute(
                f"CREATE TRIGGER history_{table}_{op} AFTER {op.upper()} ON {table} "
                "WHEN (SELECT actor FROM history_context WHERE id = 1) != 'import' "
                "BEGIN "
                "INSERT INTO history (actor, entity, entity_id, before_json, after_json, "
                "reason, batch, op) "
                f"SELECT actor, '{table}', {row}.id, {before}, {after}, reason, batch, '{op}' "
                "FROM history_context WHERE id = 1; "
                "END"
            )



def location_layout(conn: sqlite3.Connection) -> None:
    """Migration 10: a box's grid of compartments (ADR-037), JSON in
    `location.layout`; '' = no layout. `location` is tracked, so its history
    triggers are rebuilt to carry the new column."""
    conn.execute("ALTER TABLE location ADD COLUMN layout TEXT NOT NULL DEFAULT ''")
    for op in ("insert", "update", "delete"):
        conn.execute(f"DROP TRIGGER IF EXISTS history_location_{op}")
    track(conn, ("location",))


def location_full(conn: sqlite3.Connection) -> None:
    """Migration 13: a box marked full (ADR-038 pt 11) — the assistant does
    not plan anything new into it. `location` is tracked, so its history
    triggers are rebuilt to carry the new column."""
    conn.execute("ALTER TABLE location ADD COLUMN full INTEGER NOT NULL DEFAULT 0")
    for op in ("insert", "update", "delete"):
        conn.execute(f"DROP TRIGGER IF EXISTS history_location_{op}")
    track(conn, ("location",))


def module_defs(conn: sqlite3.Connection) -> None:
    """Migration 5: `module_def` (a module's pins, row pitch, KiCad symbol and
    footprint) and `part_module_def` (which description a part uses — many
    parts, one description). Both tracked in the history."""
    conn.execute(
        """
        CREATE TABLE module_def (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            -- pin names in KiCad / DIP numbering order (JSON list of strings)
            pins_json TEXT NOT NULL DEFAULT '[]',
            -- distance between the pin rows in 2.54 mm holes; NULL = not for a breadboard
            row_pitch INTEGER,
            kicad_symbol TEXT NOT NULL DEFAULT '',
            kicad_footprint TEXT NOT NULL DEFAULT '',
            -- kicad:<lib>:<symbol> | datasheet:<url or file> | measured:<photo> | manual
            source TEXT NOT NULL DEFAULT 'manual',
            -- draft | verified
            status TEXT NOT NULL DEFAULT 'draft',
            verified_by TEXT NOT NULL DEFAULT '',
            verified_at TEXT,
            notes TEXT NOT NULL DEFAULT '',
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE part_module_def (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL UNIQUE REFERENCES part(id) ON DELETE CASCADE,
            module_def_id INTEGER NOT NULL REFERENCES module_def(id)
        )
        """
    )
    conn.execute("CREATE INDEX part_module_def_def ON part_module_def(module_def_id)")
    # A job may wait for a chosen moment ("describe the pins tonight at 2").
    conn.execute("ALTER TABLE job ADD COLUMN run_at TEXT")
    track(conn, ("module_def", "part_module_def"))

def project_workplace(conn: sqlite3.Connection) -> None:
    """The project as a workplace (stage 11, ADR-032): links with a kind,
    revisions made by events in the physical world, camera photos attached
    to a project, and project files kept on the hub's server (`media` with
    `owner_kind = 'project'`, optionally tied to a revision).

    Like `project` and `project_item`, these tables are not in the history:
    they are the person's notes about a project, not inventory. Project files
    in `media` are (media is tracked), so a file upload can be undone."""
    conn.execute(
        """
        CREATE TABLE project_link (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
            -- repo | shop | forum | other
            kind TEXT NOT NULL DEFAULT 'other',
            url TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX project_link_project ON project_link(project_id)")
    conn.execute(
        """
        CREATE TABLE project_revision (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
            -- A, B, C … in order of creation
            letter TEXT NOT NULL,
            -- ordered | assembly | new_build
            reason TEXT NOT NULL,
            created_at TEXT NOT NULL,
            -- rev-A in the project's repository, '' without one
            git_tag TEXT NOT NULL DEFAULT '',
            git_sha TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            UNIQUE (project_id, letter)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE project_photo (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
            revision_id INTEGER REFERENCES project_revision(id) ON DELETE SET NULL,
            -- the bench camera's photo number, e.g. Z14 (the photo stays there)
            photo_ref TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            -- person | agent
            added_by TEXT NOT NULL DEFAULT 'person',
            added_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX project_photo_project ON project_photo(project_id)")
    # Project files on the server: which revision a file belongs to, and when
    # it came (the newest of a kind is the one the card shows).
    conn.execute("ALTER TABLE media ADD COLUMN revision_id INTEGER")
    conn.execute("ALTER TABLE media ADD COLUMN added_at TEXT")


def project_assembly(conn: sqlite3.Connection) -> None:
    """Assembly steps from `hlbb` inside a project (stage 12, ADR-033): one
    assembly per revision (the current one is replaced by a newer `hash`),
    and the steps the person has checked — kept here, so the computer and
    the phone show the same progress.

    A check keeps the step's text: a newer assembly carries over the checks of
    steps whose text did not change. Not in the history, like the other
    project tables; the uploaded source file is a `media` row (kind
    `assembly`), which is."""
    conn.execute(
        """
        CREATE TABLE project_assembly (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
            -- NULL until the first checked step ties it to a revision
            -- (or the project already had one when it was uploaded)
            revision_id INTEGER REFERENCES project_revision(id) ON DELETE SET NULL,
            -- hlbb's content hash: another hash = another version of the circuit
            hash TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            -- the breadboard, NULL = modules on cables, no breadboard
            board TEXT,
            notes TEXT NOT NULL DEFAULT '',
            parts_json TEXT NOT NULL DEFAULT '[]',
            steps_json TEXT NOT NULL DEFAULT '[]',
            -- the uploaded assembly.json (media row, kind 'assembly')
            file_id INTEGER,
            uploaded_at TEXT NOT NULL,
            -- when the first step was checked (the build started)
            started_at TEXT
        )
        """
    )
    conn.execute("CREATE INDEX project_assembly_project ON project_assembly(project_id)")
    conn.execute(
        """
        CREATE TABLE project_assembly_check (
            assembly_id INTEGER NOT NULL REFERENCES project_assembly(id) ON DELETE CASCADE,
            step_id TEXT NOT NULL,
            -- the step's text when it was checked (carried to a newer hash)
            text TEXT NOT NULL DEFAULT '',
            checked_at TEXT NOT NULL,
            -- person | agent
            by TEXT NOT NULL DEFAULT 'person',
            PRIMARY KEY (assembly_id, step_id)
        )
        """
    )

def units(conn: sqlite3.Connection) -> None:
    """Migration 16: units — single pieces under a part (ADR-041, stage 14.1).

    Optional: a part without units works as before. A unit has a number
    unique in the whole hub (`A5`), a state, an optional place (a stock row)
    and a note. A measurement may belong to a unit (`unit_id`); old
    measurements stay with the part. Measurement files (CSV, chart) are
    `media` rows with `owner_kind = 'measurement'`.

    `unit` is tracked; `measurement` gets a new column, so its triggers are
    rebuilt to carry it."""
    conn.execute(
        """
        CREATE TABLE unit (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            -- letter + number, e.g. A5; unique in the hub (case-insensitive)
            label TEXT NOT NULL COLLATE NOCASE UNIQUE,
            -- unknown | good | weak | bad | retired
            status TEXT NOT NULL DEFAULT 'unknown',
            stock_id INTEGER REFERENCES stock(id) ON DELETE SET NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            retired_at TEXT
        )
        """
    )
    conn.execute("CREATE INDEX unit_part ON unit(part_id)")
    conn.execute(
        "ALTER TABLE measurement ADD COLUMN unit_id INTEGER REFERENCES unit(id) ON DELETE SET NULL"
    )
    conn.execute("CREATE INDEX measurement_unit ON measurement(unit_id)")
    # capacity | voltage | resistance | self_discharge | other ('' = tester's part measurement)
    conn.execute("ALTER TABLE measurement ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
    # why a test ended: cutoff | time_limit | user_stop | removed | protection | unknown
    conn.execute("ALTER TABLE measurement ADD COLUMN outcome TEXT NOT NULL DEFAULT ''")
    conn.execute("ALTER TABLE measurement ADD COLUMN note TEXT NOT NULL DEFAULT ''")
    # `media` too: its triggers predate the columns of migration 6, so the
    # history did not see `revision_id` / `added_at`.
    for table in ("measurement", "media"):
        for op in ("insert", "update", "delete"):
            conn.execute(f"DROP TRIGGER IF EXISTS history_{table}_{op}")
    track(conn, ("measurement", "media", "unit"))


def unit_model(conn: sqlite3.Connection) -> None:
    """Migration 17: which known cell a unit is (`battery_profiles.KNOWN_CELLS`
    key, '' = unknown) — its factory capacity gives "state as % of new"
    (stage 14.3). `unit` is tracked: its triggers are rebuilt."""
    conn.execute("ALTER TABLE unit ADD COLUMN model TEXT NOT NULL DEFAULT ''")
    for op in ("insert", "update", "delete"):
        conn.execute(f"DROP TRIGGER IF EXISTS history_unit_{op}")
    track(conn, ("unit",))


DEFAULT_SECTIONS = (
    # (id, name, mode, for_projects) — the user renames and adds their own.
    (1, "Części", "quantity", 1),
    (2, "Narzędzia", "capability", 0),
    (3, "Modele", "quantity", 1),
)
# Top-level categories that are tools on an inventory that already has them.
TOOL_CATEGORY_NAMES = ("Narzędzia", "Narzędzia pomiarowe")


def sections_and_contents(conn: sqlite3.Connection) -> None:
    """Migration 18 (ADR-044): sections above the category tree, and a thing
    that holds other things.

    - `section`: a group of categories with a mode (quantity | capability) and
      "its stock counts for projects". Three to start with.
    - `category.section_id`: the category's own section; NULL = inherited from
      the parent, and on a top-level category the first section.
    - `stock.host_part_id`: these pieces sit inside another part (mounted),
      not in a box. `location_id` is NULL then.
    - `part_content`: a plain line of text about what sits inside a part.

    The data moves here are a re-labelling, not a person's change, so they
    stay out of the history (actor 'import')."""
    before = conn.execute("SELECT actor, reason, batch FROM history_context WHERE id = 1").fetchone()
    conn.execute("UPDATE history_context SET actor = 'import', batch = NULL WHERE id = 1")
    conn.execute(
        """
        CREATE TABLE section (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            -- quantity | capability
            mode TEXT NOT NULL DEFAULT 'quantity',
            for_projects INTEGER NOT NULL DEFAULT 1,
            position INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    for section_id, name, mode, for_projects in DEFAULT_SECTIONS:
        conn.execute(
            "INSERT INTO section (id, name, mode, for_projects, position) VALUES (?, ?, ?, ?, ?)",
            (section_id, name, mode, for_projects, section_id),
        )
    conn.execute(
        "ALTER TABLE category ADD COLUMN section_id INTEGER REFERENCES section(id) ON DELETE SET NULL"
    )
    marks = ",".join("?" * len(TOOL_CATEGORY_NAMES))
    conn.execute(
        f"UPDATE category SET section_id = 2 WHERE parent_id IS NULL AND name IN ({marks})",  # noqa: S608
        TOOL_CATEGORY_NAMES,
    )
    conn.execute(
        "ALTER TABLE stock ADD COLUMN host_part_id INTEGER REFERENCES part(id) ON DELETE SET NULL"
    )
    conn.execute("CREATE INDEX stock_host ON stock(host_part_id)")
    conn.execute(
        """
        CREATE TABLE part_content (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            text TEXT NOT NULL,
            amount REAL NOT NULL DEFAULT 1,
            position INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX part_content_part ON part_content(part_id)")
    for table in ("category", "stock"):
        for op in ("insert", "update", "delete"):
            conn.execute(f"DROP TRIGGER IF EXISTS history_{table}_{op}")
    track(conn, ("category", "stock", "section", "part_content"))
    conn.execute(
        "UPDATE history_context SET actor = ?, reason = ?, batch = ? WHERE id = 1", tuple(before)
    )


def location_section(conn: sqlite3.Connection) -> None:
    """Migration 19 (ADR-044): a box may say which section its things belong
    to ("this box is for the drones"). NULL = not said: the box takes its
    parent's, else the section of what lies in it. `location` is tracked, so
    its history triggers are rebuilt to carry the new column."""
    conn.execute(
        "ALTER TABLE location ADD COLUMN section_id INTEGER REFERENCES section(id) ON DELETE SET NULL"
    )
    for op in ("insert", "update", "delete"):
        conn.execute(f"DROP TRIGGER IF EXISTS history_location_{op}")
    track(conn, ("location",))


def hub_settings(conn: sqlite3.Connection) -> None:
    """Migration 8: inventory settings that change how the inventory reads
    (box level names, approximate-quantity thresholds). Kept in the database,
    not in `settings.json`, so a change goes to the history and can be undone
    like any other. `id` is there for the history triggers and undo."""
    conn.execute(
        "CREATE TABLE hub_setting (id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, "
        "value_json TEXT NOT NULL)"
    )
    track(conn, ("hub_setting",))


MIGRATIONS: list[list[str] | Callable[[sqlite3.Connection], None]] = [
    # 1 — inventory, search, and the tables later stages fill.
    [
        """
        CREATE TABLE category (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            parent_id INTEGER REFERENCES category(id),
            comment TEXT NOT NULL DEFAULT ''
        )
        """,
        """
        CREATE TABLE location (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            parent_id INTEGER REFERENCES location(id),
            -- box | compartment | bag | recovery (temporary recovery slot)
            kind TEXT NOT NULL DEFAULT 'box',
            comment TEXT NOT NULL DEFAULT ''
        )
        """,
        """
        CREATE TABLE supplier (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
        """,
        """
        CREATE TABLE part (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            category_id INTEGER REFERENCES category(id),
            manufacturer TEXT NOT NULL DEFAULT '',
            mpn TEXT NOT NULL DEFAULT '',
            package TEXT NOT NULL DEFAULT '',
            -- SMD | THT | MODULE | '' (unknown)
            mount TEXT NOT NULL DEFAULT '',
            -- free tags, kept as typed (comma separated)
            tags TEXT NOT NULL DEFAULT '',
            needs_review INTEGER NOT NULL DEFAULT 0,
            datasheet_na INTEGER NOT NULL DEFAULT 0,
            manufacturer_url TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE part_param (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            display TEXT NOT NULL DEFAULT '',
            text_value TEXT NOT NULL DEFAULT '',
            value_num REAL,
            value_min REAL,
            value_max REAL,
            unit TEXT NOT NULL DEFAULT '',
            symbol TEXT NOT NULL DEFAULT '',
            grp TEXT NOT NULL DEFAULT '',
            -- supplier | tester | agent | person | import
            source TEXT NOT NULL DEFAULT 'import',
            position INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX part_param_part ON part_param(part_id)",
        """
        CREATE TABLE stock (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            location_id INTEGER REFERENCES location(id),
            amount REAL NOT NULL DEFAULT 0,
            -- exact | approx | present
            accuracy TEXT NOT NULL DEFAULT 'exact',
            label TEXT,
            note TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            low INTEGER NOT NULL DEFAULT 0,
            checked_at TEXT,
            position INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX stock_part ON stock(part_id)",
        "CREATE INDEX stock_label ON stock(label)",
        """
        CREATE TABLE media (
            id INTEGER PRIMARY KEY,
            -- part | location
            owner_kind TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            -- photo | datasheet | other
            kind TEXT NOT NULL DEFAULT 'other',
            url TEXT,
            file_ref TEXT,
            source_url TEXT NOT NULL DEFAULT '',
            image INTEGER NOT NULL DEFAULT 0,
            is_main INTEGER NOT NULL DEFAULT 0,
            position INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX media_owner ON media(owner_kind, owner_id)",
        """
        CREATE TABLE offer (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            supplier_id INTEGER REFERENCES supplier(id),
            part_number TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            price REAL,
            currency TEXT NOT NULL DEFAULT '',
            checked_at TEXT
        )
        """,
        "CREATE INDEX offer_part ON offer(part_id)",
        """
        CREATE TABLE measurement (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            -- the tester's result as data: parameters in our format (JSON list)
            params_json TEXT NOT NULL,
            taken_at TEXT,
            source TEXT NOT NULL DEFAULT ''
        )
        """,
        "CREATE INDEX measurement_part ON measurement(part_id)",
        """
        CREATE TABLE rating (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL REFERENCES part(id) ON DELETE CASCADE,
            project_id INTEGER REFERENCES project(id),
            stars INTEGER NOT NULL,
            why TEXT NOT NULL DEFAULT '',
            project TEXT NOT NULL DEFAULT '',
            -- "2026-11-15 · profil 2026-11-15", as the agent wrote it
            rated_on TEXT NOT NULL DEFAULT '',
            price REAL,
            price_currency TEXT NOT NULL DEFAULT '',
            price_source TEXT NOT NULL DEFAULT ''
        )
        """,
        "CREATE INDEX rating_part ON rating(part_id)",
        """
        CREATE TABLE project (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            goal TEXT NOT NULL DEFAULT '',
            -- idea | active | done | shelved
            state TEXT NOT NULL DEFAULT 'idea',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE project_item (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
            wanted TEXT NOT NULL,
            qty REAL NOT NULL DEFAULT 1,
            part_id INTEGER REFERENCES part(id),
            -- have | missing | substitute | to_buy
            status TEXT NOT NULL DEFAULT 'missing',
            notes TEXT NOT NULL DEFAULT ''
        )
        """,
        """
        CREATE TABLE job (
            id INTEGER PRIMARY KEY,
            -- recognize | rate | enrich
            kind TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            priority INTEGER NOT NULL DEFAULT 0,
            -- open | taken | done | failed
            state TEXT NOT NULL DEFAULT 'open',
            taken_by TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE history (
            id INTEGER PRIMARY KEY,
            at TEXT NOT NULL DEFAULT (datetime('now')),
            -- person | agent | module | import
            actor TEXT NOT NULL,
            entity TEXT NOT NULL,
            entity_id INTEGER,
            before_json TEXT,
            after_json TEXT,
            reason TEXT NOT NULL DEFAULT ''
        )
        """,
        """
        CREATE TABLE module (
            id INTEGER PRIMARY KEY,
            kind TEXT NOT NULL,
            address TEXT NOT NULL DEFAULT '',
            token TEXT NOT NULL DEFAULT '',
            last_seen TEXT
        )
        """,
        """
        CREATE TABLE setting (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL
        )
        """,
        # Full-text search over parts. `body` is folded by us (lower case, no
        # diacritics, "ł" → "l"), because SQLite's own diacritic removal does
        # not fold "ł".
        """
        CREATE VIRTUAL TABLE part_search USING fts5(
            body, tokenize = 'unicode61 remove_diacritics 2'
        )
        """,
    ],
    # 2 — history of changes with undo (stage 3).
    history_triggers,
    # 3 — the result of a job (stage 5: one queue for the assistant).
    ["ALTER TABLE job ADD COLUMN result TEXT NOT NULL DEFAULT ''"],
    # 4 — runs of the assistant on the user's computer (ADR-031): the log the
    # hub shows under Settings → Assistant.
    [
        """
        CREATE TABLE assistant_run (
            id INTEGER PRIMARY KEY,
            -- recognize | rate | enrich
            kind TEXT NOT NULL,
            -- schedule | button
            trigger TEXT NOT NULL DEFAULT 'schedule',
            bench_id TEXT NOT NULL DEFAULT '',
            -- sent | running | done | failed | lost
            state TEXT NOT NULL DEFAULT 'sent',
            started_at TEXT NOT NULL,
            finished_at TEXT NOT NULL DEFAULT '',
            pending_before INTEGER NOT NULL DEFAULT 0,
            pending_after INTEGER,
            summary TEXT NOT NULL DEFAULT '',
            log TEXT NOT NULL DEFAULT ''
        )
        """,
        "CREATE INDEX assistant_run_state ON assistant_run(state)",
    ],
    # 5 — module descriptions (pinouts, ADR-034): one description shared by
    # every part of the same module, with its own history.
    module_defs,
    # 6 — the project as a workplace (stage 11, ADR-032).
    project_workplace,
    # 7 — assembly steps from hlbb in a project (stage 12, ADR-033).
    project_assembly,

    # 8 — inventory settings with history (box level names, approximate
    # quantity thresholds).
    hub_settings,
    # 9 — the project's cover picture (ADR-035): `photo:Z14` (a bench camera
    # photo) or `file:<media id>` (a project file on the hub); NULL = the
    # fallback picks one. `project` is not in the history (see migration 6),
    # so no triggers to rebuild.
    ["ALTER TABLE project ADD COLUMN cover TEXT"],
    # 10 — the box creator (ADR-037): rows, columns and merged compartments.
    location_layout,
    # 11 — the sorting plan from the assistant (ADR-038): part → target box,
    # one proposal per part. A proposal, not stock, so not in the history.
    [
        """
        CREATE TABLE placement (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL UNIQUE REFERENCES part(id) ON DELETE CASCADE,
            location_id INTEGER NOT NULL REFERENCES location(id) ON DELETE CASCADE,
            reason TEXT NOT NULL DEFAULT '',
            actor TEXT NOT NULL DEFAULT 'agent',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        "CREATE INDEX placement_location ON placement(location_id)",
    ],
    # 12 — a proposal may name a box that does not exist yet (ADR-038 pt 8):
    # `location_id` NULL + `box_name`. The person creates the box; until then
    # the hub shows it as "proposed box" with the number of parts waiting.
    [
        """
        CREATE TABLE placement_new (
            id INTEGER PRIMARY KEY,
            part_id INTEGER NOT NULL UNIQUE REFERENCES part(id) ON DELETE CASCADE,
            location_id INTEGER REFERENCES location(id) ON DELETE SET NULL,
            box_name TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            actor TEXT NOT NULL DEFAULT 'agent',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            CHECK (location_id IS NOT NULL OR box_name != '')
        )
        """,
        "INSERT INTO placement_new (id, part_id, location_id, reason, actor, created_at) "
        "SELECT id, part_id, location_id, reason, actor, created_at FROM placement",
        "DROP TABLE placement",
        "ALTER TABLE placement_new RENAME TO placement",
        "CREATE INDEX placement_location ON placement(location_id)",
    ],
    # 13 — a box marked full (ADR-038 pt 11).
    location_full,
    # 14 — a printed bag label (spec 2026-11-18): one row per part, the last print.
    [
        """
        CREATE TABLE part_label (
            part_id INTEGER PRIMARY KEY REFERENCES part(id) ON DELETE CASCADE,
            template TEXT NOT NULL,
            printed_at TEXT NOT NULL
        )
        """,
    ],
    # 15 — a project item ticked while picking parts (spec 2026-11-18, stage 2).
    ["ALTER TABLE project_item ADD COLUMN picked_at TEXT"],
    # 16 — units under a part and measurements of a unit (ADR-041, stage 14.1).
    units,
    # 17 — a unit's known cell model (stage 14.3): "% of a new cell".
    unit_model,
    # 18 — sections above categories and a thing that holds other things (ADR-044).
    sections_and_contents,
    # 19 — a box's own section (ADR-044): where things of a hobby go.
    location_section,
    # 20 — the chat assistant (plan 2026-11, stage 2): conversations, their
    # messages, action cards waiting for "Zrób", API usage for the daily limit
    # and locally kept screen notes. A conversation is not inventory, so none of
    # these tables is in the history (the actions a card executes are).
    [
        """
        CREATE TABLE chat_conversation (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE chat_message (
            id INTEGER PRIMARY KEY,
            conversation_id INTEGER NOT NULL
                REFERENCES chat_conversation(id) ON DELETE CASCADE,
            -- user | assistant
            role TEXT NOT NULL,
            -- user: text | screen_note; assistant: answer | notice
            kind TEXT NOT NULL,
            text TEXT NOT NULL DEFAULT '',
            at TEXT NOT NULL,
            -- the screen context as the client sent it (user messages)
            context_json TEXT NOT NULL DEFAULT '',
            -- the note built from it for the model, never rebuilt
            note TEXT NOT NULL DEFAULT '',
            chip TEXT NOT NULL DEFAULT '',
            lang TEXT NOT NULL DEFAULT 'pl',
            -- the tier that wrote the answer, and the tier the turn started on
            tier TEXT NOT NULL DEFAULT '',
            start_tier TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            links_json TEXT NOT NULL DEFAULT '[]',
            cost_usd REAL NOT NULL DEFAULT 0,
            stopped INTEGER NOT NULL DEFAULT 0,
            superseded INTEGER NOT NULL DEFAULT 0,
            code TEXT NOT NULL DEFAULT '',
            escalated_json TEXT NOT NULL DEFAULT '',
            -- assistant: the user message it answers
            reply_to INTEGER,
            -- 1 while the answer is being produced
            draft INTEGER NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX chat_message_conversation ON chat_message(conversation_id, id)",
        """
        CREATE TABLE chat_proposal (
            id INTEGER PRIMARY KEY,
            conversation_id INTEGER NOT NULL
                REFERENCES chat_conversation(id) ON DELETE CASCADE,
            message_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            params_json TEXT NOT NULL DEFAULT '{}',
            title TEXT NOT NULL DEFAULT '',
            lines_json TEXT NOT NULL DEFAULT '[]',
            lang TEXT NOT NULL DEFAULT 'pl',
            -- pending | executing | done | failed | rejected | expired | undoing | undone
            state TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            result_text TEXT NOT NULL DEFAULT '',
            result_url TEXT NOT NULL DEFAULT '',
            -- the history batch of the execution: the undo handle
            batch TEXT NOT NULL DEFAULT ''
        )
        """,
        "CREATE INDEX chat_proposal_message ON chat_proposal(message_id)",
        """
        CREATE TABLE chat_usage (
            id INTEGER PRIMARY KEY,
            message_id INTEGER,
            conversation_id INTEGER,
            at TEXT NOT NULL,
            model TEXT NOT NULL,
            tier TEXT NOT NULL DEFAULT '',
            input INTEGER NOT NULL DEFAULT 0,
            cache_read INTEGER NOT NULL DEFAULT 0,
            cache_write INTEGER NOT NULL DEFAULT 0,
            output INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0
        )
        """,
        "CREATE INDEX chat_usage_at ON chat_usage(at)",
        """
        CREATE TABLE chat_note (
            id INTEGER PRIMARY KEY,
            at TEXT NOT NULL,
            text TEXT NOT NULL,
            context_json TEXT NOT NULL DEFAULT '',
            route TEXT NOT NULL DEFAULT '',
            issue_url TEXT NOT NULL DEFAULT ''
        )
        """,
    ],
    # 21 — an action card that is not in the history (a project line) keeps its
    # own undo handle: JSON, e.g. the id of the line it created.
    ["ALTER TABLE chat_proposal ADD COLUMN handle_json TEXT NOT NULL DEFAULT ''"],
    # 22 — a project box (ADR-048): a box marked as a temporary container for a
    # project. The project may be unset (marked first, linked later). Like the
    # sorting plan, not in the history; deleting the box drops the mark,
    # deleting the project leaves the box marked without a project.
    [
        """
        CREATE TABLE project_box (
            location_id INTEGER PRIMARY KEY REFERENCES location(id) ON DELETE CASCADE,
            project_id INTEGER REFERENCES project(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        "CREATE INDEX project_box_project ON project_box(project_id)",
    ],
    # 23 — questions from the assistant to the person (P8.1, docs/pytania-asystenta-hub2.md):
    # the question, its ready answers and an optional whitelisted change, and the things it is
    # about. No history triggers: `questions.py` writes the one history row of an answer itself.
    [
        """
        CREATE TABLE assistant_question (
            id INTEGER PRIMARY KEY,
            created_at TEXT NOT NULL,
            -- api (the hub's API engine) | mcp (the assistant on the computer, a session)
            source TEXT NOT NULL DEFAULT 'mcp',
            job_id INTEGER,
            text TEXT NOT NULL,
            norm TEXT NOT NULL,
            things_key TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            allow_other INTEGER NOT NULL DEFAULT 0,
            confirms INTEGER,
            action_json TEXT NOT NULL DEFAULT '',
            part_id INTEGER,
            -- open | answered | withdrawn | expired
            status TEXT NOT NULL DEFAULT 'open',
            answer TEXT,
            answer_index INTEGER,
            answered_at TEXT,
            answered_by TEXT,
            batch TEXT NOT NULL DEFAULT '',
            effect_json TEXT NOT NULL DEFAULT '',
            -- person | done | gone | stale
            withdrawn_reason TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX assistant_question_status ON assistant_question(status)",
        """
        CREATE TABLE assistant_question_thing (
            question_id INTEGER NOT NULL REFERENCES assistant_question(id) ON DELETE CASCADE,
            -- item | line | part | box
            kind TEXT NOT NULL,
            ref INTEGER NOT NULL,
            code TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (question_id, kind, ref)
        )
        """,
        "CREATE INDEX assistant_question_thing_ref ON assistant_question_thing(kind, ref)",
    ],
    # 24 — "material for the blog" marks (P8.9a, docs/material-na-bloga-hub2.md): a photo of
    # a part (ref = media id), a bench photo (ref = 'Z14') or a project (ref = project id)
    # the owner wants in the blog chronicle. Not in the history: the toggle is reversible
    # from the same menu. Nothing points at the marked thing, so a deleted thing leaves a mark
    # that the list drops when it reads.
    [
        """
        CREATE TABLE blog_mark (
            id INTEGER PRIMARY KEY,
            -- part | bench | project
            kind TEXT NOT NULL,
            ref TEXT NOT NULL,
            caption TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            exported_at TEXT,
            UNIQUE (kind, ref)
        )
        """,
    ],
    # 25 — keys of external agents for /agent-mcp/ (P8B.1, docs/agenci-zewnetrzni-hub2.md §2).
    # Only the SHA-256 of the key is kept; the key itself is shown once, at creation. Not in the
    # history (no actor, nothing to undo: a revoked key is revoked).
    [
        """
        CREATE TABLE agent_key (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            -- read | propose
            scope TEXT NOT NULL,
            prefix TEXT NOT NULL,
            key_sha256 TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            last_used_at TEXT,
            revoked_at TEXT,
            uses INTEGER NOT NULL DEFAULT 0
        )
        """,
    ],
]
