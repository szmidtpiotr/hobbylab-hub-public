"""SQLite — wyłącznie kolejka intake i log operacji (ADR-004).

Nie ma tu żadnych danych o częściach ani stanach. To jest jedyna rzecz,
której Part-DB nie modeluje: zdjęcia i dyktowania czekające na rozpoznanie
przez agenta.

Migracje idą po `PRAGMA user_version`. Przy jednej tabeli i jednym
użytkowniku Alembic byłby maszynerią cięższą od problemu — ale numer wersji
musi być, bo inaczej pierwsza zmiana schematu na żywej bazie oznacza
zgadywanie, co już jest zastosowane.
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

# Każda migracja to (wersja, lista instrukcji SQL). Wersje rosną o 1
# i nigdy nie zmieniamy tych już wydanych — dopisujemy następną.
MIGRATIONS: list[tuple[int, list[str]]] = [
    (
        1,
        [
            """
            CREATE TABLE intake_item (
                id            INTEGER PRIMARY KEY,
                kind          TEXT NOT NULL CHECK (kind IN ('photo','voice','manual')),
                payload_path  TEXT,
                payload_text  TEXT,
                location_hint TEXT,
                status        TEXT NOT NULL DEFAULT 'pending'
                              CHECK (status IN ('pending','processing',
                                                'committed','rejected')),
                result_json   TEXT,
                partdb_refs   TEXT,
                note          TEXT,
                created_at    TEXT NOT NULL,
                processed_at  TEXT
            )
            """,
            "CREATE INDEX idx_intake_status ON intake_item(status, created_at)",
            """
            CREATE TABLE op_log (
                id          INTEGER PRIMARY KEY,
                partdb_iri  TEXT NOT NULL,
                operation   TEXT NOT NULL,
                before_json TEXT,
                after_json  TEXT,
                reason      TEXT NOT NULL,
                session     TEXT,
                created_at  TEXT NOT NULL,
                reverted    INTEGER NOT NULL DEFAULT 0
            )
            """,
            "CREATE INDEX idx_oplog_time ON op_log(created_at)",
        ],
    ),
    (
        2,
        [
            # Kilka ujęć jednej rzeczy (#66). Moduł fotografuje się z góry,
            # od spodu i z bliska na sitodruk — to jeden element, nie trzy.
            # Ujęcie dodatkowe jest wierszem wskazującym na pozycję główną;
            # osobno nigdy nie trafia do kolejki do rozpoznania.
            "ALTER TABLE intake_item ADD COLUMN parent_id INTEGER"
            " REFERENCES intake_item(id)",
            "CREATE INDEX idx_intake_parent ON intake_item(parent_id)",
        ],
    ),
    (
        3,
        [
            # Etap propozycji (ADR-021, #73). Rozpoznanie zapisuje TU, a nie
            # w Part-DB — dopiero zatwierdzenie przez człowieka rusza magazyn.
            # Dzięki temu rozpoznawanie bez nadzoru (#75) nie może niczego
            # zepsuć: najgorszy skutek to wiersz do odrzucenia.
            """
            CREATE TABLE intake_proposal (
                id           INTEGER PRIMARY KEY,
                item_id      INTEGER NOT NULL REFERENCES intake_item(id),
                payload_json TEXT NOT NULL,
                preview_json TEXT,
                status       TEXT NOT NULL DEFAULT 'pending'
                             CHECK (status IN ('pending','approved','rejected')),
                partdb_refs  TEXT,
                note         TEXT,
                created_at   TEXT NOT NULL,
                decided_at   TEXT
            )
            """,
            "CREATE INDEX idx_proposal_item ON intake_proposal(item_id, status)",
            # „Rozpoznaj to" wciśnięte na telefonie. Automat bierze WYŁĄCZNIE
            # oznaczone pozycje: zdjęcie nieoznaczone bywa niekompletne, bo
            # użytkownik zamierza dołożyć ujęcie spodu (#66).
            "ALTER TABLE intake_item ADD COLUMN recognize_requested_at TEXT",
        ],
    ),
    (
        4,
        [
            # Zmierzone na żywej instancji: dwa dotknięcia ✓ w telefonie
            # (albo jedno z podwójnym zdarzeniem) wysłały dwa żądania
            # zatwierdzenia. Oba przeszły sprawdzenie „czy jeszcze pending",
            # oba wykonały zapis, i część dostała DWA stany po 1 szt.
            # Znacznik zabrania propozycji ruszyć drugi raz: zabiera się ją
            # jednym UPDATE ... WHERE claimed_at IS NULL, więc drugi
            # równoległy zapis nie ma czego zabrać.
            "ALTER TABLE intake_proposal ADD COLUMN claimed_at TEXT",
        ],
    ),
    (
        5,
        [
            # Pomiar testerem elementów (ADR-023): wynik dołączony do zdjęcia
            # na telefonie. Trzymany przy pozycji, bo części w Part-DB jeszcze
            # nie ma — powstaje dopiero przy zatwierdzeniu propozycji.
            "ALTER TABLE intake_item ADD COLUMN measurement_json TEXT",
        ],
    ),
    (
        6,
        [
            # Numer z torebki („P12"): jeden licznik dla torebek, które już
            # są w Part-DB (nadane wstecz skryptem `backfill_labels.py`),
            # i dla nowych rzeczy z kolejki. Licznik, a nie id pozycji,
            # bo numeracja wsteczna zajęła niskie numery, a jedna pozycja
            # kolejki to nie zawsze jedna torebka.
            "ALTER TABLE intake_item ADD COLUMN label_no INTEGER",
            """
            CREATE TABLE label_seq (
                id   INTEGER PRIMARY KEY CHECK (id = 1),
                next INTEGER NOT NULL
            )
            """,
            "INSERT INTO label_seq (id, next) VALUES (1, 1)",
        ],
    ),
    (
        7,
        [
            # Sztuka z odzysku (ADR-027): skąd jest (zdjęcie płytki Z…, kandydat
            # K…), wstępny opis z analizy płytki i przegródka tymczasowa P1-04.
            # Opis to hipoteza do weryfikacji, nie odczyt — dlatego osobno.
            "ALTER TABLE intake_item ADD COLUMN recovery_json TEXT",
        ],
    ),
    (
        8,
        [
            # Pudełko docelowe podpowiedziane przez agenta przy rozpoznaniu —
            # nazwa istniejącego pudełka albo propozycja nowego. Podpowiedź,
            # nie przypisanie: o włożeniu decyduje człowiek (ADR-017, ADR-027).
            "ALTER TABLE intake_item ADD COLUMN box_hint TEXT",
        ],
    ),
    (
        9,
        [
            # Liczba sztuk podana przez człowieka przy dodawaniu (np. kilka
            # takich samych elementów wylutowanych naraz). Pewniejsza niż
            # liczenie ze zdjęcia, więc przy jednej propozycji ją nadpisuje.
            "ALTER TABLE intake_item ADD COLUMN qty INTEGER",
        ],
    ),
    (
        10,
        [
            # Ocena przydatności (ADR-028): z rozpoznania/odzysku, zapisywana
            # do Part-DB przy zatwierdzeniu — jak pomiar testerem.
            "ALTER TABLE intake_item ADD COLUMN rating_json TEXT",
            # Zlecenia ponownej oceny: lista części do zrobienia, kurczy się
            # z każdym przebiegiem automatu. Pusta = zlecenie zrobione.
            """
            CREATE TABLE rating_request (
                id          INTEGER PRIMARY KEY,
                scope       TEXT NOT NULL,
                part_ids    TEXT NOT NULL,
                total       INTEGER NOT NULL,
                created_at  TEXT NOT NULL,
                done_at     TEXT
            )
            """,
        ],
    ),
    (
        11,
        [
            # The supplier record the person picked when adding by hand
            # (HobbyLab Hub, step U3): `{"key", "id", "url", "name"}`. After
            # the proposal is approved, the part gets that record's photo,
            # datasheet and parameters — the person already said "it is this".
            "ALTER TABLE intake_item ADD COLUMN supplier_json TEXT",
        ],
    ),
    (
        12,
        [
            # A supplier order document (ADR-042): kind 'order' and the order
            # number read from it. SQLite cannot change a CHECK in place, so
            # the table is rebuilt; `migrate()` turns foreign keys off for
            # this, because proposals and extra shots point at intake_item.
            """
            CREATE TABLE intake_item_new (
                id            INTEGER PRIMARY KEY,
                kind          TEXT NOT NULL
                              CHECK (kind IN ('photo','voice','manual','order')),
                payload_path  TEXT,
                payload_text  TEXT,
                location_hint TEXT,
                status        TEXT NOT NULL DEFAULT 'pending'
                              CHECK (status IN ('pending','processing',
                                                'committed','rejected')),
                result_json   TEXT,
                partdb_refs   TEXT,
                note          TEXT,
                created_at    TEXT NOT NULL,
                processed_at  TEXT,
                parent_id     INTEGER REFERENCES intake_item(id),
                recognize_requested_at TEXT,
                measurement_json TEXT,
                label_no      INTEGER,
                recovery_json TEXT,
                box_hint      TEXT,
                qty           INTEGER,
                rating_json   TEXT,
                supplier_json TEXT,
                order_ref     TEXT
            )
            """,
            "INSERT INTO intake_item_new (id, kind, payload_path, payload_text,"
            " location_hint, status, result_json, partdb_refs, note, created_at,"
            " processed_at, parent_id, recognize_requested_at, measurement_json,"
            " label_no, recovery_json, box_hint, qty, rating_json, supplier_json)"
            " SELECT id, kind, payload_path, payload_text, location_hint, status,"
            " result_json, partdb_refs, note, created_at, processed_at, parent_id,"
            " recognize_requested_at, measurement_json, label_no, recovery_json,"
            " box_hint, qty, rating_json, supplier_json FROM intake_item",
            "DROP TABLE intake_item",
            "ALTER TABLE intake_item_new RENAME TO intake_item",
            "CREATE INDEX idx_intake_status ON intake_item(status, created_at)",
            "CREATE INDEX idx_intake_parent ON intake_item(parent_id)",
            "CREATE INDEX idx_intake_order_ref ON intake_item(order_ref)",
        ],
    ),
    (
        13,
        [
            # Delivery of an order document (ADR-042): 'in_transit' until the
            # person says the parcel came; its lines are approved only then,
            # so the inventory never counts what is still on the road.
            "ALTER TABLE intake_item ADD COLUMN delivery TEXT",
        ],
    ),
    (
        14,
        [
            # The person's own name for an order ("płytki do regulatora") —
            # the document's file name says nothing (Piotr, 2026-11-22).
            "ALTER TABLE intake_item ADD COLUMN order_name TEXT",
        ],
    ),
    (
        15,
        [
            # The shape of the quantity the person typed (stage 5 of hub2):
            # NULL = counted exactly (as always), 'approx' = about `qty`,
            # 'some' = there is some, not counted (`qty` stays NULL).
            "ALTER TABLE intake_item ADD COLUMN qty_kind TEXT",
        ],
    ),
    (
        16,
        [
            # Set when the person edits a card or adds a photo to it. A card
            # the person has touched is never replaced or topped up by a
            # later `intake_propose` for the same item (additive, nullable).
            "ALTER TABLE intake_proposal ADD COLUMN edited_at TEXT",
        ],
    ),
    (
        17,
        [
            # P8.11: "this photo is the whole box M19" — the box and the four
            # corners of its grid on the main shot (docs/zdjecie-pudelka-hub2.md).
            # NULL = an ordinary photo (additive, nullable).
            "ALTER TABLE intake_item ADD COLUMN whole_box_json TEXT",
        ],
    ),
]

SCHEMA_VERSION = MIGRATIONS[-1][0]


class Database:
    """Cienka warstwa nad `sqlite3`.

    Połączenie na operację, nie pula. Przy jednym użytkowniku i zapisach
    rzędu kilkudziesięciu na sesję koszt otwarcia pliku jest nieistotny,
    a znika cała klasa błędów z współdzieleniem połączenia między wątkami.
    """

    def __init__(self, path: Path | str):
        self.path = Path(path)
        from .data_stamp import DbStamp

        self._stamp = DbStamp(self.path)

    def data_stamp(self) -> str:
        """Opaque; changes whenever any connection or process commits to the
        queue database (P5.9 — `data_stamp.DbStamp`)."""
        return self._stamp.value()

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        # WAL: czytanie nie blokuje pisania. Przy intake'u telefon dopisuje
        # w tle, gdy agent czyta kolejkę — bez tego jedno czekałoby na drugie.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def migrate(self) -> int:
        """Doprowadź schemat do najnowszej wersji. Zwróć wersję po migracji."""
        with self.connect() as conn:
            # Table rebuilds (migration 12) drop a table other tables point
            # at; with foreign keys on, that DROP would fail. The pragma only
            # works outside a transaction, so it is set before the first one.
            conn.execute("PRAGMA foreign_keys=OFF")
            current = conn.execute("PRAGMA user_version").fetchone()[0]
            for version, statements in MIGRATIONS:
                if version <= current:
                    continue
                for statement in statements:
                    conn.execute(statement)
                # PRAGMA nie przyjmuje parametrów — stąd f-string. Wartość
                # pochodzi z listy w tym pliku, nie z zewnątrz.
                conn.execute(f"PRAGMA user_version={version}")
                current = version
            broken = conn.execute("PRAGMA foreign_key_check").fetchall()
            if broken:
                raise sqlite3.DatabaseError(
                    f"queue migration left broken references: {broken[:5]}"
                )
            return current

    def backup_to(self, target: Path | str) -> None:
        """Spójna kopia całej bazy kolejki w jednym pliku (API kopii SQLite)."""
        source = self.connect()
        copy = sqlite3.connect(target)
        try:
            source.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")
        finally:
            copy.close()
            source.close()

    def integrity_ok(self) -> bool:
        with self.connect() as conn:
            return conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    def count_items(self) -> int:
        with self.connect() as conn:
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
            if "intake_item" not in names:
                return 0
            return int(conn.execute("SELECT COUNT(*) FROM intake_item").fetchone()[0])

    def version(self) -> int:
        with self.connect() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    # --- operacje ----------------------------------------------------------

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        """Zapis. Zwraca `lastrowid` (przy INSERT) albo liczbę zmian."""
        with self.connect() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.lastrowid or cursor.rowcount

    def insert_labelled(self, sql: str, params: Iterable[Any] = ()) -> int:
        """INSERT pozycji z kolejnym numerem z torebki, w jednej transakcji.

        Numer idzie jako **ostatni** parametr `sql`. Pobranie numeru i zapis
        pozycji w jednym połączeniu: dwa zdjęcia wysłane naraz nie dostaną
        tego samego numeru.
        """
        with self.connect() as conn:
            number = conn.execute(
                "UPDATE label_seq SET next = next + 1 WHERE id = 1"
                " RETURNING next - 1"
            ).fetchone()[0]
            cursor = conn.execute(sql, (*tuple(params), number))
            return cursor.lastrowid

    def allocate_label(self) -> int:
        """Take the next bag number on its own — one order document gives a
        bag per line (ADR-042), not one for the whole document."""
        with self.connect() as conn:
            return int(
                conn.execute(
                    "UPDATE label_seq SET next = next + 1 WHERE id = 1"
                    " RETURNING next - 1"
                ).fetchone()[0]
            )

    def next_label(self) -> int:
        row = self.query_one("SELECT next FROM label_seq WHERE id = 1")
        return int(row["next"]) if row else 1

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # --- warianty asynchroniczne -------------------------------------------
    #
    # FastAPI obsługuje żądania w pętli zdarzeń; synchroniczne sqlite3
    # blokowałoby ją na czas zapisu. Przy pliku lokalnym to ułamki
    # milisekund, ale upload zdjęcia idzie w tej samej pętli i nie ma
    # powodu, żeby na siebie czekały.

    async def amigrate(self) -> int:
        return await asyncio.to_thread(self.migrate)

    async def aexecute(self, sql: str, params: Iterable[Any] = ()) -> int:
        return await asyncio.to_thread(self.execute, sql, params)

    async def aallocate_label(self) -> int:
        return await asyncio.to_thread(self.allocate_label)

    async def ainsert_labelled(self, sql: str, params: Iterable[Any] = ()) -> int:
        return await asyncio.to_thread(self.insert_labelled, sql, params)

    async def aquery(
        self, sql: str, params: Iterable[Any] = ()
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self.query, sql, params)

    async def aquery_one(
        self, sql: str, params: Iterable[Any] = ()
    ) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.query_one, sql, params)
