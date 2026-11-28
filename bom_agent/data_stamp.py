"""A cheap "has this database changed?" stamp (P5.9, 2026-11-26).

The hub's web process caches a few expensive reads (the parts list, the
place hints on waiting cards). A cache that serves stale data is worse than
a slow one, so the cache key is a stamp derived from the database itself,
not a flag the web process sets on its own writes: the assistant writes
through MCP in a *different* process (`docker exec … python -m
bom_agent.mcp_server`), and a restore swaps the file under us.

How it works: one private read-only connection per database
file asks `PRAGMA data_version`. SQLite changes that number whenever any
*other* connection — in this process or another one — commits to the file
(also on a WAL checkpoint, which only costs a needless recompute). This
connection never writes, so every write anywhere counts. The file's inode is
part of the stamp and a changed inode reopens the connection: `os.replace`
of a restored backup is a new file whose counter starts again. A random
per-instance nonce keeps stamps from two process lifetimes apart.

Any error gives a fresh, never-repeated stamp: a miss, never a stale hit.

The connection is opened `mode=ro` with checkpoint-on-close switched off:
a long-lived connection that outlives a restore must never checkpoint into
the old file and then delete the *new* file's `-wal` by name on close
(checked 2026-11-26: with these two settings the new WAL survives).
"""

from __future__ import annotations

import itertools
import os
import secrets
import sqlite3
import threading
from pathlib import Path

_errors = itertools.count(1)


def cache_enabled() -> bool:
    """`HUB_READ_CACHE=0` turns every stamp-keyed cache off (the old,
    uncached code path — tests compare both)."""
    raw = (os.environ.get("HUB_READ_CACHE") or "1").strip().casefold()
    return raw not in {"0", "false", "no", "off", "nie"}


def _open_readonly(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(
        f"{path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False, isolation_level=None
    )
    flag = getattr(sqlite3, "SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE", None)
    if flag is not None:
        conn.setconfig(flag, True)
    return conn


class DbStamp:
    """`value()` → an opaque string that changes whenever the file's data may
    have changed. Costs one stat and one PRAGMA (a few microseconds)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._ident: tuple[int, int] | None = None
        self._opened = 0
        self._nonce = secrets.token_hex(4)

    def value(self) -> str:
        with self._lock:
            try:
                st = os.stat(self.path)
            except OSError:
                self._close()
                return f"{self._nonce}:missing{next(_errors)}"
            ident = (st.st_dev, st.st_ino)
            try:
                if self._conn is None or ident != self._ident:
                    self._close()
                    self._conn = _open_readonly(self.path)
                    self._ident = ident
                    self._opened += 1
                version = self._conn.execute("PRAGMA data_version").fetchone()[0]
            except sqlite3.Error:
                self._close()
                return f"{self._nonce}:error{next(_errors)}"
            return f"{self._nonce}:{ident[1]}:{self._opened}:{version}"

    def _close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
        self._conn = None
        self._ident = None

    def close(self) -> None:
        with self._lock:
            self._close()
