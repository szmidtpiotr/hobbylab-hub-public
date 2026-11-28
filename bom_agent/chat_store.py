"""The chat assistant's own rows in the hub's database (plan 2026-11, stage 2).

Conversations, their messages, the action cards ("proposals"), one usage row
per Claude API call and locally kept screen notes. The tables come from the
store's migration 20; like `RunLog` this class only opens the file, it never
migrates. None of it is inventory, so none of it is in the history.

Every method opens its own short connection: the chat engine never holds a
connection across an await of the model.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

TITLE_MAX = 60


def now_iso(moment: datetime | None = None) -> str:
    """ISO 8601 UTC with seconds: `2026-11-24T18:03:11+00:00`."""
    return (moment or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")


def _loads(text: str, default: Any) -> Any:
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


MESSAGE_FIELDS = (
    "role", "kind", "text", "at", "context_json", "note", "chip", "lang", "tier",
    "start_tier", "model", "links_json", "cost_usd", "stopped", "superseded", "code",
    "escalated_json", "reply_to", "draft",
)


class ChatStore:
    def __init__(self, hub_db_path: str | Path) -> None:
        self.path = Path(hub_db_path)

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

    # --- after a restart ----------------------------------------------------------

    def recover(self) -> None:
        """A restart ends every answer being produced and every card being
        executed: half-written answers stay as stopped (or go, when empty),
        a card caught mid-execution is reported as failed."""
        with self._conn() as conn:
            conn.execute(
                "UPDATE chat_message SET draft = 0, stopped = 1 WHERE draft = 1 AND (text != '' "
                "OR EXISTS (SELECT 1 FROM chat_proposal p WHERE p.message_id = chat_message.id))"
            )
            conn.execute("DELETE FROM chat_message WHERE draft = 1")
            conn.execute(
                "UPDATE chat_proposal SET state = 'failed', updated_at = ?, result_text = "
                "'Przerwane: hub uruchomiono ponownie w trakcie wykonywania.' "
                "WHERE state = 'executing'",
                (now_iso(),),
            )
            conn.execute(
                "UPDATE chat_proposal SET state = 'done', updated_at = ? WHERE state = 'undoing'",
                (now_iso(),),
            )

    # --- conversations --------------------------------------------------------------

    def create_conversation(self) -> dict[str, Any]:
        at = now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO chat_conversation (title, created_at, updated_at) VALUES ('', ?, ?)",
                (at, at),
            )
            return self._conversation(conn, cur.lastrowid)

    def _conversation(self, conn: sqlite3.Connection, cid: int) -> dict[str, Any]:
        row = conn.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM chat_message m WHERE m.conversation_id = c.id "
            "AND m.draft = 0) AS n FROM chat_conversation c WHERE c.id = ?",
            (cid,),
        ).fetchone()
        if row is None:
            raise KeyError(cid)
        return {
            "id": row["id"], "title": row["title"], "created_at": row["created_at"],
            "updated_at": row["updated_at"], "messages": row["n"],
        }

    def conversation(self, cid: int) -> dict[str, Any]:
        """Raises KeyError when unknown."""
        with self._conn() as conn:
            return self._conversation(conn, cid)

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT c.id FROM chat_conversation c WHERE EXISTS (SELECT 1 FROM chat_message m "
                "WHERE m.conversation_id = c.id AND m.draft = 0) "
                "ORDER BY c.updated_at DESC, c.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._conversation(conn, r["id"]) for r in rows]

    def _touch(self, conn: sqlite3.Connection, cid: int, at: str) -> None:
        conn.execute("UPDATE chat_conversation SET updated_at = ? WHERE id = ?", (at, cid))

    # --- messages ------------------------------------------------------------------

    def add_message(self, cid: int, **fields: Any) -> dict[str, Any]:
        """Insert a message; unknown keys are refused. A first user message
        names the conversation."""
        unknown = set(fields) - set(MESSAGE_FIELDS)
        if unknown:
            raise ValueError(f"unknown message fields {sorted(unknown)}")
        fields.setdefault("at", now_iso())
        names = list(fields)
        with self._conn() as conn:
            cur = conn.execute(
                f"INSERT INTO chat_message (conversation_id, {', '.join(names)}) "  # noqa: S608
                f"VALUES (?, {', '.join('?' * len(names))})",
                (cid, *[fields[n] for n in names]),
            )
            if fields.get("role") == "user" and fields.get("text"):
                conn.execute(
                    "UPDATE chat_conversation SET title = ? WHERE id = ? AND title = ''",
                    (str(fields["text"]).strip()[:TITLE_MAX], cid),
                )
            if not fields.get("draft"):
                self._touch(conn, cid, fields["at"])
            return self._message_row(conn, cur.lastrowid)

    def update_message(self, mid: int, **fields: Any) -> dict[str, Any]:
        unknown = set(fields) - set(MESSAGE_FIELDS)
        if unknown:
            raise ValueError(f"unknown message fields {sorted(unknown)}")
        with self._conn() as conn:
            if fields:
                sets = ", ".join(f"{k} = ?" for k in fields)
                conn.execute(
                    f"UPDATE chat_message SET {sets} WHERE id = ?",  # noqa: S608
                    (*fields.values(), mid),
                )
            row = self._message_row(conn, mid)
            if not row["draft"]:
                self._touch(conn, row["conversation_id"], now_iso())
            return row

    def delete_message(self, mid: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM chat_message WHERE id = ?", (mid,))

    def _message_row(self, conn: sqlite3.Connection, mid: int) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM chat_message WHERE id = ?", (mid,)).fetchone()
        if row is None:
            raise KeyError(mid)
        return dict(row)

    def message_row(self, mid: int) -> dict[str, Any]:
        with self._conn() as conn:
            return self._message_row(conn, mid)

    def message_rows(self, cid: int, *, drafts: bool = False) -> list[dict[str, Any]]:
        """Every message of a conversation, oldest first."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_message WHERE conversation_id = ? AND (? OR draft = 0) "
                "ORDER BY id",
                (cid, 1 if drafts else 0),
            ).fetchall()
        return [dict(r) for r in rows]

    def supersede(self, user_message_id: int, keep: int) -> None:
        """Earlier answers to a question are replaced by the answer `keep`."""
        with self._conn() as conn:
            conn.execute(
                "UPDATE chat_message SET superseded = 1 WHERE reply_to = ? AND id != ? "
                "AND role = 'assistant' AND draft = 0",
                (user_message_id, keep),
            )

    # --- proposals -------------------------------------------------------------------

    def add_proposal(self, cid: int, mid: int, *, kind: str, params: dict[str, Any], title: str,
                     lines: list[str], lang: str, expires_at: str) -> dict[str, Any]:
        at = now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO chat_proposal (conversation_id, message_id, kind, params_json, title, "
                "lines_json, lang, state, created_at, expires_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                (cid, mid, kind, _dumps(params), title, _dumps(lines), lang, at, expires_at, at),
            )
            return self._proposal(conn, cur.lastrowid)

    def _proposal(self, conn: sqlite3.Connection, pid: int) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM chat_proposal WHERE id = ?", (pid,)).fetchone()
        if row is None:
            raise KeyError(pid)
        out = dict(row)
        out["params"] = _loads(out.pop("params_json"), {})
        out["lines"] = _loads(out.pop("lines_json"), [])
        out["handle"] = _loads(out.pop("handle_json", ""), None)
        return out

    def expire_due(self, at: str | None = None) -> None:
        """Pending cards past their time become expired."""
        at = at or now_iso()
        with self._conn() as conn:
            conn.execute(
                "UPDATE chat_proposal SET state = 'expired', updated_at = ? "
                "WHERE state = 'pending' AND expires_at < ?",
                (at, at),
            )

    def proposal(self, pid: int) -> dict[str, Any]:
        """Raises KeyError when unknown."""
        self.expire_due()
        with self._conn() as conn:
            return self._proposal(conn, pid)

    def proposals_of(self, mids: list[int]) -> dict[int, list[dict[str, Any]]]:
        self.expire_due()
        out: dict[int, list[dict[str, Any]]] = {m: [] for m in mids}
        if not mids:
            return out
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT id FROM chat_proposal WHERE message_id IN ({', '.join('?' * len(mids))}) "  # noqa: S608
                "ORDER BY id",
                mids,
            ).fetchall()
            for r in rows:
                p = self._proposal(conn, r["id"])
                out.setdefault(p["message_id"], []).append(p)
        return out

    def move_state(self, pid: int, before: str, after: str, *, require_fresh: bool = False,
                   **fields: Any) -> bool:
        """Conditional state change in one UPDATE: True when this call made it.
        Two simultaneous confirms therefore execute once. `require_fresh`
        also demands that the card has not expired."""
        allowed = {"result_text", "result_url", "batch", "handle"}
        extra = {("handle_json" if k == "handle" else k): (_dumps(v) if k == "handle" else v)
                 for k, v in fields.items() if k in allowed}
        at = now_iso()
        sets = ", ".join(["state = ?", "updated_at = ?", *(f"{k} = ?" for k in extra)])
        sql = f"UPDATE chat_proposal SET {sets} WHERE id = ? AND state = ?"  # noqa: S608
        args: list[Any] = [after, at, *extra.values(), pid, before]
        if require_fresh:
            sql += " AND expires_at >= ?"
            args.append(at)
        with self._conn() as conn:
            return conn.execute(sql, args).rowcount == 1

    def drop_pending(self, mid: int) -> list[int]:
        """Pending cards of an answer that was thrown away (the turn went to a
        stronger model): removed, they were never confirmed."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id FROM chat_proposal WHERE message_id = ? AND state = 'pending'", (mid,)
            ).fetchall()
            ids = [r["id"] for r in rows]
            conn.execute(
                "DELETE FROM chat_proposal WHERE message_id = ? AND state = 'pending'", (mid,)
            )
        return ids

    # --- usage ------------------------------------------------------------------------

    def add_usage(self, *, message_id: int | None, conversation_id: int | None, model: str,
                  tier: str, input: int, cache_read: int, cache_write: int, output: int,
                  cost_usd: float, at: str | None = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO chat_usage (message_id, conversation_id, at, model, tier, input, "
                "cache_read, cache_write, output, cost_usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (message_id, conversation_id, at or now_iso(), model, tier, int(input),
                 int(cache_read), int(cache_write), int(output), float(cost_usd)),
            )

    def spend_since(self, since: str) -> float:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM chat_usage WHERE at >= ?", (since,)
            ).fetchone()
        return float(row[0])

    def message_cost(self, mid: int) -> float:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM chat_usage WHERE message_id = ?", (mid,)
            ).fetchone()
        return float(row[0])

    def usage_since(self, since: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT model, COUNT(DISTINCT message_id) AS answers, SUM(input) AS input, "
                "SUM(cache_read) AS cache_read, SUM(cache_write) AS cache_write, "
                "SUM(output) AS output, SUM(cost_usd) AS cost_usd FROM chat_usage "
                "WHERE at >= ? GROUP BY model ORDER BY model",
                (since,),
            ).fetchall()
        return [
            {"model": r["model"], "answers": r["answers"], "input": r["input"],
             "cache_read": r["cache_read"], "cache_write": r["cache_write"],
             "output": r["output"], "cost_usd": round(float(r["cost_usd"]), 10)}
            for r in rows
        ]

    # --- screen notes kept here (GitHub not configured) ----------------------------------

    def add_note(self, text: str, context: dict[str, Any] | None, route: str = "",
                 issue_url: str = "") -> dict[str, Any]:
        at = now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO chat_note (at, text, context_json, route, issue_url) "
                "VALUES (?, ?, ?, ?, ?)",
                (at, text, _dumps(context or {}), route, issue_url),
            )
            row = conn.execute("SELECT * FROM chat_note WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._note(row)

    def notes(self, limit: int = 200) -> list[dict[str, Any]]:
        """Newest first."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_note ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._note(r) for r in rows]

    def set_note_issue(self, note_id: int, issue_url: str) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE chat_note SET issue_url = ? WHERE id = ?", (issue_url, note_id))

    @staticmethod
    def _note(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": row["id"], "at": row["at"], "text": row["text"], "route": row["route"],
                "issue_url": row["issue_url"], "context": _loads(row["context_json"], {})}


__all__ = ["ChatStore", "now_iso", "TITLE_MAX"]
