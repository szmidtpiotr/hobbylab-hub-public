"""'Material for the blog' marks (P8.9a, docs/material-na-bloga-hub2.md).

A quiet mark on a part photo, a bench photo or a project: "this may go into the blog".
One list in one place; the export is Markdown the owner's chronicle can take (links +
captions). The hub only marks and lists: the chronicle lives outside the hub and nothing
is published from here.

Routes (all on the hub's own database, no model):

* `GET  /api/hub/blog-marks`            the list (`kind`, `unexported=1` filter) + counts + the set
* `PUT  /api/hub/blog-marks`            `{"kind", "ref", "on": true|false, "caption"?}` — idempotent
* `PATCH /api/hub/blog-marks/{id}`      `{"caption"}`
* `GET  /api/hub/blog-marks/export`     Markdown (`kind`, `unexported=1`, `download=1`)
* `POST /api/hub/blog-marks/exported`   `{"ids": [...]}` — remembers what was handed over
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, Response

KINDS = ("part", "bench", "project")
CAPTION_MAX = 300
_BENCH = re.compile(r"^Z\d+$")


_SAFE = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~/")


def quote(text: str) -> str:
    """Percent-encode a path for a query value (the layering rule keeps urllib out of this module)."""
    return "".join(chr(b) if b in _SAFE else f"%{b:02X}" for b in str(text).encode("utf-8"))


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _clean(text: Any) -> str:
    out = " ".join(str(text if text is not None else "").split())
    return out if len(out) <= CAPTION_MAX else out[: CAPTION_MAX - 1] + "…"


def _absolute(base: str, url: str) -> str:
    if not url:
        return ""
    return url if url.startswith(("http://", "https://")) else f"{base.rstrip('/')}{url if url.startswith('/') else '/' + url}"


def describe(conn: sqlite3.Connection, kind: str, ref: str) -> dict[str, Any] | None:
    """What the marked thing is now: `{name, url, thumb, link, source}` or None when it is gone.

    `url` is the picture's address (relative to the hub), `link` where to open it in hub2."""
    if kind == "part":
        row = conn.execute(
            "SELECT m.id, m.url, m.file_ref, m.owner_id, p.name AS part FROM media m"
            " JOIN part p ON p.id = m.owner_id"
            " WHERE m.id = ? AND m.owner_kind = 'part' AND m.kind = 'photo'",
            (ref,),
        ).fetchone() if ref.isdigit() else None
        if row is None:
            return None
        url = f"/api/warsztat/media?path={quote(row['file_ref'])}" if row["file_ref"] else (row["url"] or "")
        return {"name": row["part"], "url": url, "thumb": url, "link": f"#/part/{row['owner_id']}",
                "source": f"part #{row['owner_id']}"}
    if kind == "bench":
        if not _BENCH.match(ref):
            return None
        url = f"/api/hub/modules/camera/call/photos/{ref}.jpg"
        return {"name": ref, "url": url, "thumb": f"/api/hub/modules/camera/call/photos/thumbs/{ref}.jpg",
                "link": f"#/module/camera/photo/{ref}", "source": f"bench photo {ref}"}
    if kind == "project":
        row = conn.execute("SELECT id, name FROM project WHERE id = ?", (ref,)).fetchone() if ref.isdigit() else None
        if row is None:
            return None
        return {"name": row["name"], "url": "", "thumb": "", "link": f"#/project/{row['id']}",
                "source": f"project #{row['id']}"}
    return None


def listing(conn: sqlite3.Connection, kind: str = "", unexported: bool = False) -> dict[str, Any]:
    """The marks, newest first. A mark whose thing is gone is left out (and not deleted:
    restoring the thing brings it back)."""
    rows = conn.execute("SELECT * FROM blog_mark ORDER BY created_at DESC, id DESC").fetchall()
    out: list[dict[str, Any]] = []
    counts = {k: 0 for k in KINDS}
    for row in rows:
        info = describe(conn, row["kind"], row["ref"])
        if info is None:
            continue
        counts[row["kind"]] += 1
        if kind and row["kind"] != kind:
            continue
        if unexported and row["exported_at"]:
            continue
        out.append({"id": row["id"], "kind": row["kind"], "ref": row["ref"],
                    "caption": row["caption"] or info["name"], "created_at": row["created_at"],
                    "exported_at": row["exported_at"], **info})
    return {"marks": out, "counts": counts, "total": sum(counts.values())}


def keys(conn: sqlite3.Connection) -> list[str]:
    """`kind:ref` of every mark — what the menus need to show their switch."""
    return [f"{r['kind']}:{r['ref']}" for r in conn.execute("SELECT kind, ref FROM blog_mark")]


def to_markdown(marks: list[dict[str, Any]], base: str, lang: str = "pl", prefix: str = "/hub2/") -> str:
    """The export: one bullet per mark — `[caption](address)` + where it comes from + the date.

    A project has no picture of its own: its link is the project page in the hub."""
    en = lang == "en"
    title = "Material for the blog" if en else "Materiał na bloga"
    out = [f"# {title}", "", ("Exported " if en else "Wyeksportowano ") + _now()[:10], ""]
    labels = {"part": ("part photo", "zdjęcie części"), "bench": ("bench photo", "zdjęcie ze stołu"),
              "project": ("project", "projekt")}
    for m in marks:
        cap = m["caption"].replace("[", "(").replace("]", ")")
        target = _absolute(base, m["url"]) if m["url"] else _absolute(base, f"{prefix}{m['link']}")
        what = labels[m["kind"]][0 if en else 1]
        out.append(f"- [{cap}]({target}) — {what}: {m['source']}, {'marked' if en else 'oznaczono'} {m['created_at'][:10]}")
    if not marks:
        out.append("_Nothing marked._" if en else "_Nic nie oznaczono._")
    return "\n".join(out) + "\n"


def register(app: FastAPI, settings: Any) -> None:
    def conn_or_refusal() -> Any:
        if settings.inventory_store != "sqlite":
            return JSONResponse(status_code=409, content={
                "detail": "Materiał na bloga działa tylko na własnej bazie huba.", "code": "not_ready"})
        app.state.store.migrate()
        return app.state.store.connect()

    def work(fn: Any) -> Any:
        conn = conn_or_refusal()
        if isinstance(conn, JSONResponse):
            return conn
        try:
            with conn:
                return fn(conn)
        finally:
            conn.close()

    def kind_ok(kind: Any) -> str:
        if kind not in KINDS:
            raise HTTPException(400, "„kind”: part, bench albo project.")
        return kind

    @app.get("/api/hub/blog-marks", tags=["blog"])
    async def blog_list(kind: str = "", unexported: int = 0) -> Any:
        if kind:
            kind_ok(kind)
        return work(lambda c: {**listing(c, kind, bool(unexported)), "keys": keys(c)})

    @app.put("/api/hub/blog-marks", tags=["blog"])
    async def blog_set(body: dict[str, Any]) -> Any:
        kind, ref = kind_ok(body.get("kind")), str(body.get("ref") or "").strip().upper() if body.get("kind") == "bench" else str(body.get("ref") or "").strip()
        on = bool(body.get("on", True))

        def go(c: sqlite3.Connection) -> Any:
            info = describe(c, kind, ref)
            if info is None:
                raise HTTPException(404, "Nie ma takiej rzeczy do oznaczenia.")
            if on:
                c.execute("INSERT OR IGNORE INTO blog_mark (kind, ref, caption, created_at) VALUES (?, ?, ?, ?)",
                          (kind, ref, _clean(body.get("caption")) or info["name"], _now()))
            else:
                c.execute("DELETE FROM blog_mark WHERE kind = ? AND ref = ?", (kind, ref))
            row = c.execute("SELECT id FROM blog_mark WHERE kind = ? AND ref = ?", (kind, ref)).fetchone()
            return {"on": row is not None, "id": row["id"] if row else None, "keys": keys(c)}

        return work(go)

    @app.patch("/api/hub/blog-marks/{mark_id}", tags=["blog"])
    async def blog_caption(mark_id: int, body: dict[str, Any]) -> Any:
        def go(c: sqlite3.Connection) -> Any:
            row = c.execute("SELECT kind, ref FROM blog_mark WHERE id = ?", (mark_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "Nie ma takiego oznaczenia.")
            info = describe(c, row["kind"], row["ref"]) or {"name": ""}
            caption = _clean(body.get("caption")) or info["name"]
            c.execute("UPDATE blog_mark SET caption = ? WHERE id = ?", (caption, mark_id))
            return {"id": mark_id, "caption": caption}

        return work(go)

    @app.get("/api/hub/blog-marks/export", tags=["blog"])
    async def blog_export(kind: str = "", unexported: int = 0, lang: str = "pl", download: int = 0) -> Any:
        if kind:
            kind_ok(kind)
        out = work(lambda c: listing(c, kind, bool(unexported)))
        if isinstance(out, JSONResponse):
            return out
        text = to_markdown(out["marks"], settings.public_base_url, "en" if lang.startswith("en") else "pl",
                           "/hub/" if getattr(settings, "hub_frontend", "old") == "new" else "/hub2/")
        headers = {"Content-Disposition": 'attachment; filename="material-na-bloga.md"'} if download else {}
        return Response(text, media_type="text/markdown; charset=utf-8", headers={**headers, "X-Mark-Ids": ",".join(str(m["id"]) for m in out["marks"])})

    @app.post("/api/hub/blog-marks/exported", tags=["blog"])
    async def blog_exported(body: dict[str, Any]) -> Any:
        ids = [int(i) for i in (body.get("ids") or []) if str(i).isdigit()]

        def go(c: sqlite3.Connection) -> Any:
            for i in ids:
                c.execute("UPDATE blog_mark SET exported_at = ? WHERE id = ? AND exported_at IS NULL", (_now(), i))
            return {"marked": len(ids)}

        return work(go)
