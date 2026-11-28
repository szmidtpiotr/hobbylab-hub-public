"""REST API of the project as a workplace (stage 11, ADR-032).

Every project feature has a REST endpoint here (ADR-032 pt 2: first the full
API, MCP mirrors it later): links with a kind, files kept on the hub's server,
files in the project's GitHub repository, revisions made by events, and the
bench camera's photos attached to a project. The older routes (list, get,
create, update, delete, list lines) stay in `web.py`.

Registered by `create_app` with the helpers it already has for projects.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response

from . import app_settings, project_cover
from .github_client import GitHubClient, GitHubError
from .hlbb_import import HlbbError, is_hlbb_file
from .hlbb_import import plan as hlbb_plan
from .hlbb_import import unpack as hlbb_unpack
from .hlbb_import import view as hlbb_view
from .project_repo import (
    RepoConflict,
    commit_map,
    parse_map,
    render_map,
    repo_view,
    tag_revision,
    upload,
)
from .projects import EXTRA_FILE_KINDS, FILE_KINDS, github_repo, guess_file_kind
from .store import StoreError


def _quote(name: str) -> str:
    """RFC 5987 percent-encoding for `filename*` (no urllib here: the layering
    test keeps HTTP libraries out of this module)."""
    return "".join(
        chr(b) if chr(b).isalnum() and b < 128 or chr(b) in "._-" else f"%{b:02X}"
        for b in name.encode("utf-8")
    )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")

# A KiCad board or a Gerber package is a few MB; STEP models can be bigger.
MAX_FILE = 50 * 1024 * 1024
# Kept on the hub even for a project with a GitHub repository (ADR-035): hlbb's
# output and the cover photo are not moved into the repository.
HUB_ONLY_KINDS = ("assembly-svg", "drawing", "circuit", "image")


def hub_only(file: dict[str, Any]) -> bool:
    return file["kind"] in HUB_ONLY_KINDS or (file["kind"] == "other" and is_hlbb_file(file))


def _photo_check(app: FastAPI) -> tuple[Callable[[str], bool], Callable[[str], str]]:
    """(does the hub have a copy of camera photo Z14, its content stamp)."""
    store = getattr(app.state, "camera_photos", None)
    if store is None:
        return (lambda ref: False), (lambda ref: "")
    index = store.index()

    def exists(ref: str) -> bool:
        entry = index.get(ref)
        return bool(entry and entry["jpg"] and not entry["trashed"])

    return exists, lambda ref: index.get(ref, {}).get("jpg", "")[:12]


def media_fields(
    app: FastAPI, project: dict[str, Any], files: list[dict[str, Any]]
) -> dict[str, Any]:
    """What a project payload gets besides its files: the hlbb card (`hlbb`)
    and the cover (`cover_url`, `cover_source`) — ADR-035."""
    exists, stamp = _photo_check(app)
    found = project_cover.source(project, files, exists)
    mark = stamp(found["ref"]) if found and found["kind"] == "photo" else ""
    return {"hlbb": hlbb_view(files), **project_cover.describe(project["id"], found, mark)}


def register(
    app: FastAPI,
    settings: Any,
    project_board: Callable[[], Any],
    project_call: Callable[[Any], Awaitable[Any]],
    evaluated: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
) -> None:
    # Tests hand in a client on a mock transport.
    if not hasattr(app.state, "github_client"):
        app.state.github_client = lambda token: GitHubClient(token)

    @app.post("/api/hub/projects/{project_id}/pick", tags=["projekty"])
    async def projects_pick(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """A bag label scanned on the picking screen: tick the part's item and,
        when asked, take the needed pieces off counted stock (spec 2026-11-18)."""
        from .store import StoreNotFound
        from .store.types import Accuracy

        part_id = int(body.get("part_id") or 0)
        board = project_board()
        try:
            part = await app.state.store.get_part(part_id, full=False)
        except StoreNotFound:
            await project_call(lambda: board.get(project_id))  # unknown project → 404 first
            return {"status": "no_such_part", "item": None, "take": None, "deducted": False, "why_not": ""}
        out = await project_call(lambda: board.pick(project_id, part_id))
        item = out["item"]
        out["take"] = item["qty"] if item else None
        out["deducted"] = False
        out["why_not"] = ""
        if out["status"] == "picked" and body.get("deduct"):
            # Free pieces only: what sits inside another thing is not taken from (ADR-044).
            counted = [e for e in part.free_stock if e.accuracy is Accuracy.EXACT]
            if not counted:
                out["why_not"] = "approx"  # an estimate is not counted down
            else:
                # Largest entries first, until the needed pieces are taken.
                need = float(item["qty"])
                for entry in sorted(counted, key=lambda e: -float(e.amount or 0)):
                    have = float(entry.amount or 0)
                    if need <= 0 or have <= 0:
                        continue
                    took = min(have, need)
                    await app.state.store.update_stock(entry.id, amount=have - took)
                    need -= took
                    out["deducted"] = True
                if need > 0:
                    out["why_not"] = "short"  # fewer counted pieces than the list needs
        return out

    async def full(project_id: int) -> dict[str, Any]:
        board = project_board()
        return await evaluated(await project_call(lambda: board.get(project_id)))

    # --- links (pt 5) -------------------------------------------------------------

    @app.get("/api/hub/projects/{project_id}/links", tags=["projekty"])
    async def links_list(project_id: int) -> dict[str, Any]:
        board = project_board()
        await project_call(lambda: board.get(project_id))
        return {"links": board.links(project_id)}

    @app.post("/api/hub/projects/{project_id}/links", status_code=201, tags=["projekty"])
    async def links_add(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"kind": "repo" | "shop" | "forum" | "other", "url": "…", "label"?: "…"}`."""
        board = project_board()
        link = await project_call(
            lambda: board.add_link(
                project_id, body.get("kind") or "other", body.get("url") or "",
                body.get("label") or "",
            )
        )
        out = await full(project_id)
        # A repository linked to a project whose files are on the server:
        # the card offers to move them into it (ADR-032 pt 8).
        if link["kind"] == "repo" and github_repo(link["url"]) and out["files"]:
            out["offer_move"] = len(out["files"])
        return out

    @app.patch("/api/hub/projects/links/{link_id}", tags=["projekty"])
    async def links_update(link_id: int, body: dict[str, Any]) -> dict[str, Any]:
        board = project_board()
        link = await project_call(lambda: board.update_link(link_id, body))
        return await full(link["project_id"])

    @app.delete("/api/hub/projects/links/{link_id}", tags=["projekty"])
    async def links_delete(link_id: int) -> dict[str, Any]:
        board = project_board()
        link = await project_call(lambda: board.delete_link(link_id))
        return await full(link["project_id"])

    # --- "Ask the assistant to draft it" (pt 3) -------------------------------------

    @app.post("/api/hub/projects/{project_id}/draft", status_code=201, tags=["projekty"])
    async def projects_draft(project_id: int) -> dict[str, Any]:
        """A `project_draft` job: the assistant adds a parts list and questions to
        the notes. One open job per project; the assistant is woken at once."""
        from .jobs import JobBoard

        board = project_board()
        project = await project_call(lambda: board.get(project_id))
        jobs = JobBoard(settings.hub_db_path)
        job = next(
            (j for j in jobs.open("project_draft")
             if j["payload"].get("project_id") == project_id),
            None,
        )
        if job is None:
            job = jobs.create(
                "project_draft", {"project_id": project_id, "name": project["name"]}
            )
        wake = getattr(app.state, "wake", None)
        status = (await wake("project_draft"))["status"] if wake else "queued"
        return {"job": job, "status": status}

    # --- files on the hub's server (pt 8) --------------------------------------------

    def latest_by_kind(files: list[dict[str, Any]]) -> dict[str, Any]:
        """The newest file of each kind — what the card's fixed buttons show."""
        out: dict[str, Any] = {}
        for file in files:  # oldest first, so the newest wins
            out[file["kind"]] = file
        return out

    async def store_call(work: Awaitable[Any]) -> Any:
        try:
            return await work
        except StoreError as exc:
            raise HTTPException(404 if exc.status == 404 else 400, str(exc)) from exc

    @app.get("/api/hub/projects/{project_id}/files", tags=["projekty"])
    async def files_list(project_id: int) -> dict[str, Any]:
        board = project_board()
        await project_call(lambda: board.get(project_id))
        files = await app.state.store.list_project_files(project_id)
        return {"files": files, "latest": latest_by_kind(files), "kinds": list(FILE_KINDS)}

    @app.post("/api/hub/projects/{project_id}/files", status_code=201, tags=["projekty"])
    async def files_upload(
        project_id: int,
        file: UploadFile,
        kind: str = Form(default=""),
        for_order: bool = Form(default=False),
        revision_id: int | None = Form(default=None),
    ) -> dict[str, Any]:
        """A file kept on the hub's server (a project without a repository).
        `kind` empty = guessed from the name. Gerbers `for_order` make a new
        revision (the PCB goes to the factory) and belong to it."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        name = file.filename or "plik"
        kind = (kind or "").strip() or guess_file_kind(name)
        if kind not in (*FILE_KINDS, *EXTRA_FILE_KINDS, "other"):
            raise HTTPException(
                409,
                f"Rodzaj pliku {kind!r} — dozwolone: "
                f"{', '.join((*FILE_KINDS, *EXTRA_FILE_KINDS))}, other.",
            )
        data = await file.read()
        if len(data) > MAX_FILE:
            raise HTTPException(413, "Plik większy niż 50 MB.")
        # The assembly file is read, not only kept (stage 12, ADR-033).
        importer = getattr(app.state, "assembly_import", None)
        if kind == "assembly" and importer is not None:
            took = await importer(project_id, name, data)
            out = await full(project_id)
            out.update(took)
            return out
        if revision_id is not None:
            rev = await project_call(lambda: board.revision(revision_id))
            if rev["project_id"] != project_id:
                raise HTTPException(409, "Ta rewizja należy do innego projektu.")
        created = None
        if for_order:
            created = await revision_event(project_id, "ordered")
            revision_id = created["revision"]["id"]
        added = await app.state.store.add_project_file(
            project_id, name, kind, data, revision_id=revision_id, added_at=_now()
        )
        out = await full(project_id)
        out["added"] = added
        if created:
            out["revision_event"] = created
        return out

    @app.get("/api/hub/projects/files/{file_id}", tags=["projekty"])
    async def files_get(file_id: int, inline: bool = False) -> Response:
        """The file's content (download)."""
        file = await store_call(app.state.store.get_project_file(file_id))
        data, media_type = await store_call(app.state.store.read_file(file["file_ref"]))
        disposition = "inline" if inline else "attachment"
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f"{disposition}; filename*=UTF-8''{_quote(file['name'])}"},
        )

    @app.patch("/api/hub/projects/files/{file_id}", tags=["projekty"])
    async def files_update(file_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"revision_id": 3 | null}` — which revision the file belongs to."""
        file = await store_call(app.state.store.get_project_file(file_id))
        if "revision_id" in body:
            rev = body["revision_id"]
            if rev not in (None, ""):
                board = project_board()
                found = await project_call(lambda: board.revision(int(rev)))
                if found["project_id"] != file["project_id"]:
                    raise HTTPException(409, "Ta rewizja należy do innego projektu.")
            await app.state.store.set_project_file_revision(
                file_id, None if rev in (None, "") else int(rev)
            )
        return await full(file["project_id"])

    @app.delete("/api/hub/projects/files/{file_id}", tags=["projekty"])
    async def files_delete(file_id: int) -> dict[str, Any]:
        file = await store_call(app.state.store.get_project_file(file_id))
        await app.state.store.delete_project_file(file_id)
        # The chosen cover was this file: the fallback takes over.
        project_board().clear_cover(file["project_id"], f"file:{file_id}")
        from .store.action import current_batch

        # The row is in the history: `batch` lets the toast offer "Undo".
        return {**(await full(file["project_id"])), "batch": current_batch()}

    # --- hlbb's output in one go (ADR-035) -------------------------------------------

    @app.post("/api/hub/projects/{project_id}/hlbb", tags=["projekty"])
    async def hlbb_load(
        project_id: int, files: Annotated[list[UploadFile], File()]
    ) -> dict[str, Any]:
        """The files of hlbb's output folder (`files`, many; or one `.zip` of
        the folder). Each is sorted by its name (`hlbb_import`): the assembly
        is imported, drawings, the circuit and KiCad files are kept on the hub —
        also for a project with a GitHub repository. A file replaces the
        project's older file of the same name. Answer: the project and
        `report` — `[{name, kind, action, error?}]`, action `imported`,
        `same`, `replaced`, `added`, `skipped`, `failed`."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        uploads = []
        for sent in files:
            data = await sent.read()
            if len(data) > MAX_FILE:
                raise HTTPException(413, f"Plik {sent.filename} większy niż 50 MB.")
            uploads.append((sent.filename or "plik", data))
        try:
            found, report = hlbb_unpack(uploads)
        except HlbbError as exc:
            raise HTTPException(413, str(exc)) from exc
        if not found:
            raise HTTPException(409, "Nie ma tu plików z hlbb — wybierz katalog out/.")
        revision = board.current_revision(project_id)
        revision_id = revision["id"] if revision else None
        existing = await app.state.store.list_project_files(project_id)
        out_extra: dict[str, Any] = {}
        importer = getattr(app.state, "assembly_import", None)
        # The assembly last: its view then sees the highlighted picture.
        steps = sorted(hlbb_plan(found), key=lambda item: item["role"] == "assembly")
        for item in steps:
            entry: dict[str, Any] = {"name": item["name"], "kind": item["kind"]}
            if item.get("note"):
                entry["note"] = item["note"]
            if item["role"] == "skip":
                entry.update(action="skipped", error="To nie jest plik z hlbb ani z KiCada.")
            elif item["role"] == "assembly" and importer is not None:
                try:
                    took = await importer(project_id, item["name"], item["data"])
                except HTTPException as exc:
                    entry.update(action="failed", error=str(exc.detail))
                else:
                    info = took["upload"]
                    entry["action"] = (
                        "same" if info["same"]
                        else "replaced" if info["replaced"] else "imported"
                    )
                    out_extra = took
                    if not info["same"]:
                        # The replaced assembly's source of this revision goes.
                        fresh = await app.state.store.list_project_files(project_id)
                        newest = max(
                            (f["id"] for f in fresh if f["name"] == item["name"]), default=None
                        )
                        for old in fresh:
                            if (old["name"] == item["name"] and old["id"] != newest
                                    and old["kind"] == "assembly"
                                    and old["revision_id"] == revision_id):
                                await app.state.store.delete_project_file(old["id"])
            else:
                same = [f for f in existing if f["name"] == item["name"]]
                added = await app.state.store.add_project_file(
                    project_id, item["name"], item["kind"], item["data"],
                    revision_id=revision_id, added_at=_now(),
                )
                for old in same:
                    await app.state.store.delete_project_file(old["id"])
                    # A cover that was the replaced drawing follows to the new one.
                    if board.clear_cover(project_id, f"file:{old['id']}"):
                        board.set_cover(project_id, f"file:{added['id']}")
                entry.update(action="replaced" if same else "added", id=added["id"])
            report.append(entry)
        out = await full(project_id)
        out["report"] = sorted(report, key=lambda r: r["name"].casefold())
        if out_extra:
            out["assembly"] = out_extra.get("assembly")
            out["upload"] = out_extra.get("upload")
            out["proposal"] = out_extra.get("proposal")
        return out

    # --- the cover picture (ADR-035) -------------------------------------------------

    @app.put("/api/hub/projects/{project_id}/cover", tags=["projekty"])
    async def cover_set(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"cover": "photo:Z14" | "file:12" | null}` — null = no chosen
        cover (the first camera photo, else hlbb's drawing, is shown)."""
        board = project_board()
        cover = body.get("cover")
        if cover:
            kind, _, ref = str(cover).partition(":")
            if kind == "file" and ref.strip().isdigit():
                file = await store_call(app.state.store.get_project_file(int(ref)))
                if file["project_id"] != project_id or not project_cover.is_picture(file):
                    raise HTTPException(409, "Ten plik nie jest obrazkiem tego projektu.")
        await project_call(lambda: board.set_cover(project_id, cover))
        return await full(project_id)

    @app.delete("/api/hub/projects/{project_id}/cover", tags=["projekty"])
    async def cover_clear(project_id: int) -> dict[str, Any]:
        board = project_board()
        await project_call(lambda: board.set_cover(project_id, None))
        return await full(project_id)

    @app.post("/api/hub/projects/{project_id}/cover", status_code=201, tags=["projekty"])
    async def cover_upload(project_id: int, file: UploadFile) -> dict[str, Any]:
        """A photo (from the phone's camera or a file) kept as a project file
        of kind `image` and made the cover."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        data = await file.read()
        if len(data) > MAX_FILE:
            raise HTTPException(413, "Plik większy niż 50 MB.")
        if not data or not project_cover.readable(data):
            raise HTTPException(409, "Tego obrazka hub nie umie odczytać (JPEG, PNG, WebP).")
        name = file.filename or "okladka.jpg"
        added = await app.state.store.add_project_file(
            project_id, name, "image", data, added_at=_now()
        )
        await project_call(lambda: board.set_cover(project_id, f"file:{added['id']}"))
        return await full(project_id)

    @app.get("/api/hub/projects/{project_id}/cover", tags=["projekty"])
    async def cover_get(project_id: int, size: str = "thumb") -> Response:
        """The cover as JPEG (`size=thumb` ≈ 480 px, `full`); 404 without one.
        A chosen SVG drawing is sent as it is (the hub does not rasterise SVG)."""
        import asyncio

        board = project_board()
        project = await project_call(lambda: board.get(project_id))
        files = await app.state.store.list_project_files(project_id)
        exists, _ = _photo_check(app)
        found = project_cover.source(project, files, exists)
        if found is None:
            raise HTTPException(404, "Projekt nie ma okładki.")
        headers = {"Cache-Control": "private, max-age=86400"}
        size = "full" if size == "full" else "thumb"
        if found["kind"] == "photo":
            photos = app.state.camera_photos
            path = photos.thumb_path(found["ref"]) if size == "thumb" else photos.image_path(found["ref"])
            if size == "thumb" and path.is_file():
                return Response(path.read_bytes(), media_type="image/jpeg", headers=headers)
            key, data = f"photo:{found['ref']}", photos.image_path(found["ref"]).read_bytes()
        else:
            file = found["file"]
            data, media_type = await store_call(app.state.store.read_file(file["file_ref"]))
            if str(file["name"]).casefold().endswith(".svg"):
                headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
                return Response(data, media_type="image/svg+xml", headers=headers)
            key = f"file:{file['id']}"
        try:
            body = await asyncio.to_thread(project_cover.jpeg, key, data, size)
        except project_cover.CoverError as exc:
            raise HTTPException(415, str(exc)) from exc
        return Response(body, media_type="image/jpeg", headers=headers)

    # --- revisions (pt 9) -------------------------------------------------------------

    async def revision_event(project_id: int, reason: str) -> dict[str, Any]:
        """Find or make the revision for an event; `{"revision", "created"}`.
        A new revision of a project with a GitHub repository is tagged `rev-X`
        at the tip of its branch (needs the user's key; a failure to tag is
        reported in `tag_error`, the revision stays)."""
        board = project_board()
        revision, created = await project_call(lambda: board.ensure_revision(project_id, reason))
        out: dict[str, Any] = {"revision": revision, "created": created}
        if not created or board.repo_link(project_id) is None:
            return out
        token = app_settings.github_token()
        if not token:
            out["tag_error"] = "Bez klucza GitHub — etykieta rev nie powstała."
            return out
        owner, name = repo_of(project_id)
        tag = f"rev-{revision['letter']}"
        try:
            gh = app.state.github_client(token)
            view = await repo_view(gh, owner, name)
            sha = await tag_revision(gh, owner, name, view["branch"], tag)
        except GitHubError as exc:
            out["tag_error"] = str(exc)
            return out
        out["revision"] = board.set_revision_tag(revision["id"], tag, sha)
        return out

    @app.get("/api/hub/projects/{project_id}/revisions", tags=["projekty"])
    async def revisions_list(project_id: int) -> dict[str, Any]:
        board = project_board()
        await project_call(lambda: board.get(project_id))
        return {"revisions": board.revisions(project_id)}

    @app.post("/api/hub/projects/{project_id}/revisions", tags=["projekty"])
    async def revisions_event(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """An event in the physical world: `{"reason": "ordered"}` (PCB ordered),
        `"new_build"` (building again from scratch) or `"assembly"` (the first
        assembly step — stage 12 calls this). Returns the project and
        `revision_event` (`created` false = the event belongs to the current one)."""
        event = await revision_event(project_id, str(body.get("reason") or ""))
        out = await full(project_id)
        out["revision_event"] = event
        return out

    @app.patch("/api/hub/projects/revisions/{revision_id}", tags=["projekty"])
    async def revisions_update(revision_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"notes": "…"}` — what this build was."""
        board = project_board()
        revision = await project_call(
            lambda: board.update_revision(revision_id, str(body.get("notes") or ""))
        )
        return await full(revision["project_id"])

    app.state.project_revision_event = revision_event

    # --- GitHub (pt 6, 7) ------------------------------------------------------------

    @app.get("/api/settings/github", tags=["ustawienia"])
    async def github_settings() -> dict[str, Any]:
        """Is a GitHub key set (only its last 4 characters are shown)."""
        return app_settings.github_view()

    @app.put("/api/settings/github", tags=["ustawienia"])
    async def github_settings_put(body: dict[str, Any]) -> dict[str, Any]:
        """`{"token": "github_pat_…"}`; empty text removes the key."""
        app_settings.set_github_token(str(body.get("token") or ""))
        return app_settings.github_view()

    @app.post("/api/settings/github/test", tags=["ustawienia"])
    async def github_settings_test() -> dict[str, Any]:
        token = app_settings.github_token()
        if not token:
            return {"ok": False, "error": "Brak klucza GitHub."}
        try:
            user = await app.state.github_client(token).user()
        except GitHubError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "login": user.get("login", "")}

    def repo_of(project_id: int) -> tuple[str, str]:
        board = project_board()
        link = board.repo_link(project_id)
        if link is None:
            raise HTTPException(409, "Projekt nie ma linku do repozytorium GitHub (rodzaj „repo”).")
        return github_repo(link["url"])  # type: ignore[return-value]

    def client(write: bool = False) -> GitHubClient:
        token = app_settings.github_token()
        if write and not token:
            raise HTTPException(409, "Zapis do repozytorium wymaga klucza GitHub (Ustawienia → GitHub).")
        return app.state.github_client(token)

    async def github_call(work: Awaitable[Any]) -> Any:
        try:
            return await work
        except GitHubError as exc:
            raise HTTPException(502 if exc.status in (0, 500, 502, 503) else 409, str(exc)) from exc

    @app.get("/api/hub/projects/{project_id}/repo", tags=["projekty"])
    async def repo_get(project_id: int) -> dict[str, Any]:
        """The project's repository: branch, `hobbylab.json` map (or a proposal
        to confirm), and each kind's files with their blob sha and link."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        owner, name = repo_of(project_id)
        view = await github_call(repo_view(client(), owner, name))
        view["server_files"] = len(
            [f for f in await app.state.store.list_project_files(project_id) if not hub_only(f)]
        )
        view["can_write"] = bool(app_settings.github_token())
        return view

    @app.put("/api/hub/projects/{project_id}/repo/map", tags=["projekty"])
    async def repo_map_put(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Commit `hobbylab.json`: `{"map": {"schematic": "hw/x.kicad_sch", "3d": ["case/*.stl"]}}`."""
        owner, name = repo_of(project_id)
        try:
            files = parse_map(render_map(body.get("map") or {}, str(body.get("branch") or "")))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        await github_call(commit_map(client(True), owner, name, files["files"], files["branch"]))
        return await repo_get(project_id)

    @app.get("/api/hub/projects/{project_id}/repo/file", tags=["projekty"])
    async def repo_file(project_id: int, path: str, ref: str = "") -> Response:
        """A file from the repository (download through the hub — the key stays here)."""
        owner, name = repo_of(project_id)
        gh = client()
        if not ref:
            ref = str((await github_call(gh.repo(owner, name))).get("default_branch") or "main")
        data = await github_call(gh.read(owner, name, path, ref))
        filename = path.rsplit("/", 1)[-1]
        return Response(
            content=data,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{_quote(filename)}"},
        )

    async def commit_to_repo(
        project_id: int,
        owner: str,
        name: str,
        filename: str,
        kind: str,
        data: bytes,
        *,
        path: str = "",
        message: str = "",
        expected_sha: str | None = None,
        force: bool = False,
        view: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        gh = client(True)
        view = view or await github_call(repo_view(gh, owner, name))
        if not path:
            folder = view["folders"].get(kind) or "docs"
            path = f"{folder}/{filename}" if folder else filename
        message = message.strip() or f"hobbylab: {kind} {path.rsplit('/', 1)[-1]}"
        result = await github_call(
            upload(gh, owner, name, view["branch"], path, data, message,
                   expected_sha=expected_sha, force=force)
        )
        # A kind the map does not know yet gets the new file's path.
        if kind in FILE_KINDS and not view["map"].get(kind):
            files = {**view["map"], kind: [path]}
            await github_call(commit_map(gh, owner, name, files, view["branch"]))
            view["map"] = files
        return result

    @app.post("/api/hub/projects/{project_id}/repo/files", tags=["projekty"])
    async def repo_upload(
        project_id: int,
        file: UploadFile,
        kind: str = Form(default=""),
        path: str = Form(default=""),
        message: str = Form(default=""),
        expected_sha: str = Form(default=""),
        force: bool = Form(default=False),
        for_order: bool = Form(default=False),
    ) -> Any:
        """„Wgraj nowszą wersję”: commit to the repository's branch. `path` +
        `expected_sha` = replace the file the page showed; if it changed in the
        repository since, the answer is 409 with `conflict: true` and the page
        asks before sending again with `force=true`. No `path` = a new file in
        the kind's folder (and the kind goes into `hobbylab.json`)."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        owner, name = repo_of(project_id)
        filename = file.filename or "plik"
        kind = (kind or "").strip() or guess_file_kind(path or filename)
        data = await file.read()
        if len(data) > MAX_FILE:
            raise HTTPException(413, "Plik większy niż 50 MB.")
        try:
            result = await commit_to_repo(
                project_id, owner, name, filename, kind, data, path=path, message=message,
                expected_sha=expected_sha or None, force=force,
            )
        except RepoConflict as exc:
            return JSONResponse(
                status_code=409,
                content={"detail": str(exc), "conflict": True, "path": exc.path,
                         "current_sha": exc.current_sha},
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        out: dict[str, Any] = {"committed": result}
        if for_order:
            out["revision_event"] = await revision_event(project_id, "ordered")
        out["repo"] = await repo_get(project_id)
        out["project"] = await full(project_id)
        return out

    @app.post("/api/hub/projects/{project_id}/repo/move-files", tags=["projekty"])
    async def repo_move_files(project_id: int) -> dict[str, Any]:
        """Move the files kept on the hub's server into the repository (each into
        its kind's folder; `hobbylab.json` learns new kinds), then drop them
        from the server. A file already in the repository is not overwritten."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        owner, name = repo_of(project_id)
        gh = client(True)
        view = await github_call(repo_view(gh, owner, name))
        moved, skipped = [], []
        for file in await app.state.store.list_project_files(project_id):
            if hub_only(file):
                continue  # hlbb's output and the cover stay on the hub (ADR-035)
            data, _ = await store_call(app.state.store.read_file(file["file_ref"]))
            kind = file["kind"] if file["kind"] in FILE_KINDS else "other"
            try:
                result = await commit_to_repo(
                    project_id, owner, name, file["name"], kind, data, view=view,
                    message=f"hobbylab: move {file['name']} from the hub",
                )
            except RepoConflict as exc:
                skipped.append({"name": file["name"], "path": exc.path})
                continue
            await app.state.store.delete_project_file(file["id"])
            moved.append({"name": file["name"], "path": result["path"]})
        return {"moved": moved, "skipped": skipped, "project": await full(project_id)}

    # --- photos from the bench camera (pt 10) -------------------------------------------

    @app.get("/api/hub/projects/{project_id}/photos", tags=["projekty"])
    async def photos_list(project_id: int) -> dict[str, Any]:
        board = project_board()
        await project_call(lambda: board.get(project_id))
        return {"photos": board.photos(project_id)}

    @app.post("/api/hub/projects/{project_id}/photos", status_code=201, tags=["projekty"])
    async def photos_add(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"photo_ref": "Z14", "revision_id"?: 3, "note"?: "…", "added_by"?: "agent"}`.
        Without `revision_id` the photo goes to the current revision. The photo
        itself stays with the bench camera; only its number is kept here."""
        board = project_board()
        rev = body.get("revision_id")
        await project_call(
            lambda: board.add_photo(
                project_id,
                str(body.get("photo_ref") or ""),
                revision_id=None if rev in (None, "") else int(rev),
                note=str(body.get("note") or ""),
                added_by=str(body.get("added_by") or "person"),
                current=body.get("revision_id", "current") != "",
            )
        )
        return await full(project_id)

    @app.patch("/api/hub/projects/photos/{photo_id}", tags=["projekty"])
    async def photos_update(photo_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"note": "…", "revision_id": 3 | null}`."""
        board = project_board()
        photo = await project_call(lambda: board.update_photo(photo_id, body))
        return await full(photo["project_id"])

    @app.delete("/api/hub/projects/photos/{photo_id}", tags=["projekty"])
    async def photos_delete(photo_id: int) -> dict[str, Any]:
        """Takes the photo off the project; the camera keeps it."""
        board = project_board()
        photo = await project_call(lambda: board.delete_photo(photo_id))
        ref, pid = photo["photo_ref"], photo["project_id"]
        if not any(p["photo_ref"] == ref for p in board.photos(pid)):
            board.clear_cover(pid, f"photo:{ref}")
        return await full(photo["project_id"])

    @app.get("/api/hub/photos/{photo_ref}/projects", tags=["projekty"])
    async def photo_projects(photo_ref: str) -> dict[str, Any]:
        """Which projects a camera photo is attached to (the camera's photo view)."""
        board = project_board()
        return {"projects": board.projects_with_photo(photo_ref)}

