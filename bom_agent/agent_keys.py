"""Keys of external agents for `/agent-mcp/` (P8B.1, docs/agenci-zewnetrzni-hub2.md §2, ADR-049).

A key is `hlk_` + 32 random bytes (url-safe). Only its SHA-256 is stored; the key itself leaves
the hub once, from `create`. Lookup is by the hash, then compared with `secrets.compare_digest`.

Limits live in the process (a restart clears them, which is fine for a 1-minute and a 10-minute
window): 120 requests per minute per key, and an address that presents more than 10 wrong keys in
10 minutes is shut out for 10 minutes. `last_used_at` and `uses` are written at most once a minute
per key, so a busy agent does not turn every request into a database write.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .chat_store import now_iso

SCOPES = ("read", "propose")
KEY_PREFIX = "hlk_"
NAME_MAX = 60
ACTIVE_MAX = 20
RATE_LIMIT = 120  # requests ...
RATE_WINDOW_S = 60.0  # ... per this many seconds, per key
BAD_LIMIT = 10  # more wrong keys than this ...
BAD_WINDOW_S = 600.0  # ... within this window ...
LOCK_S = 600.0  # ... shuts the address out for this long
TOUCH_EVERY_S = 60.0

# Process-wide state, keyed so that two hub databases (tests) never share it.
_clock = time.monotonic
_hits: dict[tuple[str, int], deque[float]] = {}
_bad: dict[tuple[str, str], deque[float]] = {}
_locked: dict[tuple[str, str], float] = {}
_touched: dict[tuple[str, int], float] = {}
_pending: dict[tuple[str, int], int] = {}


def reset_limits() -> None:
    """Forget every counter (tests)."""
    for table in (_hits, _bad, _locked, _touched, _pending):
        table.clear()


class AgentKeyError(Exception):
    """A refusal with an HTTP status; the text is plain Polish for the person."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class AgentKeys:
    """The `agent_key` table of the hub database (migration 25). Opens the file per call; never
    migrates (the store does)."""

    def __init__(self, hub_db_path: str | Path) -> None:
        self.path = Path(hub_db_path)
        self._scope = str(self.path)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _view(row: sqlite3.Row, open_proposals: int = 0) -> dict[str, Any]:
        """The key as the person sees it: never the hash, never the key."""
        return {
            "id": row["id"], "name": row["name"], "scope": row["scope"], "prefix": row["prefix"],
            "created_at": row["created_at"], "last_used_at": row["last_used_at"],
            "revoked_at": row["revoked_at"], "uses": row["uses"], "open_proposals": open_proposals,
        }

    # --- the person's side -------------------------------------------------------------------

    def create(self, name: Any, scope: Any = "read") -> tuple[dict[str, Any], str]:
        """(the key's view, the secret). The secret is returned only here."""
        label = " ".join(str(name if name is not None else "").split())
        if not label:
            raise AgentKeyError(422, "Podaj nazwę klucza, np. „Perplexity”.")
        if len(label) > NAME_MAX:
            raise AgentKeyError(422, f"Nazwa klucza może mieć najwyżej {NAME_MAX} znaków.")
        if scope not in SCOPES:
            raise AgentKeyError(422, "Zakres klucza: „read” (tylko odczyt) albo „propose” (odczyt i propozycje).")
        secret = KEY_PREFIX + secrets.token_urlsafe(32)
        with self._conn() as conn:
            active = conn.execute("SELECT COUNT(*) FROM agent_key WHERE revoked_at IS NULL").fetchone()[0]
            if active >= ACTIVE_MAX:
                raise AgentKeyError(422, f"Jest już {ACTIVE_MAX} aktywnych kluczy — odwołaj któryś, zanim dodasz nowy.")
            cur = conn.execute(
                "INSERT INTO agent_key (name, scope, prefix, key_sha256, created_at) VALUES (?, ?, ?, ?, ?)",
                (label, scope, secret[:8], _digest(secret), now_iso()),
            )
            row = conn.execute("SELECT * FROM agent_key WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._view(row), secret

    def listing(self) -> list[dict[str, Any]]:
        """Newest first, revoked ones last; with the number of open proposals of each key."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_key ORDER BY (revoked_at IS NOT NULL), id DESC").fetchall()
            counts = {
                r[0]: r[1] for r in conn.execute(
                    "SELECT source, COUNT(*) FROM assistant_question WHERE status = 'open' "
                    "AND source LIKE 'ext:%' GROUP BY source")
            }
        return [self._view(r, counts.get(f"ext:{r['id']}", 0)) for r in rows]

    def get(self, key_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM agent_key WHERE id = ?", (int(key_id),)).fetchone()
            if row is None:
                return None
            count = conn.execute(
                "SELECT COUNT(*) FROM assistant_question WHERE status = 'open' AND source = ?",
                (f"ext:{row['id']}",)).fetchone()[0]
        return self._view(row, count)

    def revoke(self, key_id: int) -> dict[str, Any]:
        """Revoke a key (a second time changes nothing). AgentKeyError 404 when unknown."""
        with self._conn() as conn:
            conn.execute("UPDATE agent_key SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                         (now_iso(), int(key_id)))
        found = self.get(key_id)
        if found is None:
            raise AgentKeyError(404, "Nie ma takiego klucza.")
        return found

    # --- the agent's side --------------------------------------------------------------------

    def lookup(self, secret: str) -> dict[str, Any] | None:
        """The ACTIVE key with this secret (id, name, scope, prefix), or None. No side effects."""
        if not secret or not secret.startswith(KEY_PREFIX) or len(secret) > 200:
            return None
        digest = _digest(secret)
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM agent_key WHERE key_sha256 = ?", (digest,)).fetchone()
        if row is None or not secrets.compare_digest(row["key_sha256"], digest) or row["revoked_at"]:
            return None
        return {"id": row["id"], "name": row["name"], "scope": row["scope"], "prefix": row["prefix"]}

    def active(self, key_id: int) -> dict[str, Any] | None:
        """The key by id when it is not revoked (a tool re-checks who calls it)."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM agent_key WHERE id = ? AND revoked_at IS NULL", (int(key_id),)).fetchone()
        return None if row is None else {"id": row["id"], "name": row["name"], "scope": row["scope"],
                                         "prefix": row["prefix"]}

    def touch(self, key_id: int) -> None:
        """Count a request; the database is written at most once a minute per key."""
        ident = (self._scope, int(key_id))
        _pending[ident] = _pending.get(ident, 0) + 1
        now = _clock()
        if ident in _touched and now - _touched[ident] < TOUCH_EVERY_S:
            return
        _touched[ident] = now
        uses, _pending[ident] = _pending[ident], 0
        with self._conn() as conn:
            conn.execute("UPDATE agent_key SET uses = uses + ?, last_used_at = ? WHERE id = ?",
                         (uses, now_iso(), int(key_id)))

    # --- limits ------------------------------------------------------------------------------

    def address_locked(self, address: str) -> bool:
        until = _locked.get((self._scope, address))
        if until is None:
            return False
        if _clock() >= until:
            _locked.pop((self._scope, address), None)
            return False
        return True

    def bad_key(self, address: str) -> bool:
        """Note a wrong key from `address`. True when this one shuts the address out."""
        ident = (self._scope, address)
        now = _clock()
        window = _bad.setdefault(ident, deque())
        while window and now - window[0] > BAD_WINDOW_S:
            window.popleft()
        window.append(now)
        if len(window) > BAD_LIMIT:
            _locked[ident] = now + LOCK_S
            window.clear()
            return True
        return False

    def over_rate(self, key_id: int) -> bool:
        """Count a request of the key; True when it is over 120 in the last minute."""
        now = _clock()
        window = _hits.setdefault((self._scope, int(key_id)), deque())
        while window and now - window[0] > RATE_WINDOW_S:
            window.popleft()
        if len(window) >= RATE_LIMIT:
            return True
        window.append(now)
        return False
