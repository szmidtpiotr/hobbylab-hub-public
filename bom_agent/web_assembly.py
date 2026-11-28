"""REST API of the assembly from `hlbb` in a project (stage 12, ADR-033).

Upload (`assembly.json` as a JSON body or a file, or from the project's
repository), the current assembly with progress and where each part lies,
checking steps (the first one starts the build: a revision and the project
state), and the parts of the file proposed as project lines.

Registered by `create_app` after `web_projects`, which provides
`app.state.project_revision_event` (the revision + GitHub tag).
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from . import app_settings
from .assembly import (
    AssemblyBoard,
    AssemblyError,
    confirmed_items,
    parse_assembly,
    proposal,
    view,
)
from .github_client import GitHubError
from .project_repo import repo_view
from .projects import github_repo

MAX_ASSEMBLY = 5 * 1024 * 1024


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def register(
    app: FastAPI,
    settings: Any,
    project_board: Callable[[], Any],
    project_call: Callable[[Any], Awaitable[Any]],
    evaluated: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
) -> None:
    def boards() -> tuple[Any, AssemblyBoard]:
        board = project_board()  # also migrates
        return board, AssemblyBoard(settings.hub_db_path)

    async def svg_file(project_id: int, revision_id: int | None) -> int | None:
        """The breadboard picture with `data-hl` marks (project file kind
        `assembly-svg`): the newest of the assembly's revision, else the newest."""
        files = [
            f for f in await app.state.store.list_project_files(project_id)
            if f["kind"] == "assembly-svg"
        ]
        own = [f for f in files if revision_id is not None and f["revision_id"] == revision_id]
        chosen = (own or files)[-1:] or []
        return chosen[0]["id"] if chosen else None

    async def shown(assembly: dict[str, Any] | None, project_id: int) -> dict[str, Any] | None:
        if assembly is None:
            return None
        board = project_board()
        project = await project_call(lambda: board.get(project_id))
        out = view(assembly, project, await app.state.store.list_parts())
        out["svg_file_id"] = await svg_file(project_id, assembly["revision_id"])
        letter = next(
            (r["letter"] for r in project["revisions"] if r["id"] == assembly["revision_id"]), None
        )
        out["revision_letter"] = letter
        out["project"] = {"id": project["id"], "ref": project["ref"], "name": project["name"],
                          "state": project["state"]}
        return out

    async def import_assembly(project_id: int, name: str, raw: bytes | dict[str, Any]) -> dict:
        """Check, keep the source as a project file, take it in. The answer:
        `assembly` (the view), `upload` (same / replaced / carried …) and
        `proposal` (the file's parts against the list and the stock)."""
        board, assemblies = boards()
        await project_call(lambda: board.get(project_id))
        data = await project_call(lambda: parse_assembly(raw))
        current = await project_call(lambda: assemblies.current(project_id))
        file_id = None
        if current is None or current["hash"] != data["hash"]:
            source = raw if isinstance(raw, bytes) else json.dumps(raw, ensure_ascii=False, indent=1).encode()
            revision = board.current_revision(project_id)
            added = await app.state.store.add_project_file(
                project_id, name or "assembly.json", "assembly", source,
                revision_id=revision["id"] if revision else None, added_at=_now(),
            )
            file_id = added["id"]
        assembly, info = await project_call(
            lambda: assemblies.upload(project_id, data, file_id=file_id)
        )
        project = await project_call(lambda: board.get(project_id))
        lines = proposal(project, assembly, await app.state.store.list_parts())
        return {
            "assembly": await shown(assembly, project_id),
            "upload": info,
            "proposal": lines,
        }

    app.state.assembly_import = import_assembly

    @app.post("/api/hub/projects/{project_id}/assembly", tags=["projekty"])
    async def assembly_upload(project_id: int, request: Request) -> dict[str, Any]:
        """`assembly.json` from hlbb: the JSON itself as the body, or a form
        with `file`. Refused (409) when the format or version is not
        `hlbb-assembly` 1 or when `ok` is false."""
        kind = request.headers.get("content-type", "")
        name = "assembly.json"
        if kind.startswith("multipart/"):
            form = await request.form()
            upload = form.get("file")
            if upload is None or isinstance(upload, str):
                raise HTTPException(422, "Brak pliku (pole „file”).")
            name = upload.filename or name
            raw: bytes | dict[str, Any] = await upload.read()
        else:
            raw = await request.body()
        if len(raw) > MAX_ASSEMBLY:
            raise HTTPException(413, "Plik montażu większy niż 5 MB.")
        out = await import_assembly(project_id, name, raw)
        out["project"] = await evaluated(await project_call(lambda: project_board().get(project_id)))
        return out

    @app.post("/api/hub/projects/{project_id}/assembly/from-repo", tags=["projekty"])
    async def assembly_from_repo(project_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """Take the assembly from the project's GitHub repository: `{"path"?: "…"}`,
        without a path the file `hobbylab.json` maps as `assembly`."""
        board = project_board()
        await project_call(lambda: board.get(project_id))
        link = board.repo_link(project_id)
        if link is None:
            raise HTTPException(409, "Projekt nie ma linku do repozytorium GitHub (rodzaj „repo”).")
        owner, name = github_repo(link["url"])  # type: ignore[misc]
        gh = app.state.github_client(app_settings.github_token())
        try:
            found = await repo_view(gh, owner, name)
            path = str((body or {}).get("path") or "")
            if not path:
                files = found["files"].get("assembly") or []
                if not files:
                    raise HTTPException(409, "Repozytorium nie ma pliku montażu (assembly.json) w mapie.")
                path = files[0]["path"]
            raw = await gh.read(owner, name, path, found["branch"])
        except GitHubError as exc:
            raise HTTPException(502 if exc.status in (0, 500, 502, 503) else 409, str(exc)) from exc
        out = await import_assembly(project_id, path.rsplit("/", 1)[-1], raw)
        out["path"] = path
        out["project"] = await evaluated(await project_call(lambda: board.get(project_id)))
        return out

    @app.get("/api/hub/projects/{project_id}/assembly", tags=["projekty"])
    async def assembly_current(project_id: int) -> dict[str, Any]:
        """The current revision's assembly (`null` when there is none) and the
        list of all the project's assemblies (one per revision)."""
        _, assemblies = boards()
        current = await project_call(lambda: assemblies.current(project_id))
        return {
            "assembly": await shown(current, project_id),
            "assemblies": assemblies.list(project_id),
        }

    @app.get("/api/hub/projects/assembly/{assembly_id}", tags=["projekty"])
    async def assembly_get(assembly_id: int) -> dict[str, Any]:
        _, assemblies = boards()
        assembly = await project_call(lambda: assemblies.get(assembly_id))
        return {"assembly": await shown(assembly, assembly["project_id"])}

    @app.delete("/api/hub/projects/assembly/{assembly_id}", tags=["projekty"])
    async def assembly_delete(assembly_id: int) -> dict[str, Any]:
        """Removes the assembly and its checks (the source file stays among the
        project files)."""
        _, assemblies = boards()
        gone = await project_call(lambda: assemblies.delete(assembly_id))
        return {"deleted": assembly_id, "project_id": gone["project_id"]}

    @app.post("/api/hub/projects/assembly/{assembly_id}/steps/{step_id}", tags=["projekty"])
    async def assembly_check(assembly_id: int, step_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """`{"done": true | false, "by"?: "person" | "agent"}`. The first step
        ever checked starts the build (ADR-033 pt 7): the revision for the
        event `assembly` (tagged in the repository when there is one) and the
        project from `idea` to `building`. Nothing marks it done."""
        board, assemblies = boards()
        assembly, first = await project_call(
            lambda: assemblies.set_check(
                assembly_id, step_id, bool(body.get("done", True)), str(body.get("by") or "person")
            )
        )
        project_id = assembly["project_id"]
        out: dict[str, Any] = {"first": first}
        if first:
            event = await app.state.project_revision_event(project_id, "assembly")
            assemblies.attach_revision(assembly_id, event["revision"]["id"])
            out["revision_event"] = event
            project = await project_call(lambda: board.get(project_id))
            if project["state"] == "idea":
                await project_call(lambda: board.update(project_id, {"state": "building"}))
                out["state_changed"] = "building"
            assembly = assemblies.get(assembly_id)
        out["assembly"] = await shown(assembly, project_id)
        return out

    @app.get("/api/hub/projects/assembly/{assembly_id}/parts", tags=["projekty"])
    async def assembly_parts(assembly_id: int) -> dict[str, Any]:
        """The file's parts as proposed project lines: `on_list` (already on
        the list), `state` against the stock, `places` (P number, box), the
        `status` a new line would get (`to_buy` only when the stock does not
        cover it)."""
        board, assemblies = boards()
        assembly = await project_call(lambda: assemblies.get(assembly_id))
        project = await project_call(lambda: board.get(assembly["project_id"]))
        return {"proposal": proposal(project, assembly, await app.state.store.list_parts())}

    @app.post("/api/hub/projects/assembly/{assembly_id}/parts", tags=["projekty"])
    async def assembly_parts_confirm(assembly_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """The person confirmed: `{"keys": ["330-o", …]}` (or `"all": true`)
        and optionally `"choices": {"330-o": 127}` — the part picked for a
        line. Lines already on the project list are left alone."""
        board, assemblies = boards()
        assembly = await project_call(lambda: assemblies.get(assembly_id))
        project_id = assembly["project_id"]
        project = await project_call(lambda: board.get(project_id))
        stock = await app.state.store.list_parts()
        lines = proposal(project, assembly, stock)
        keys = None if body.get("all") else [str(k) for k in body.get("keys") or []]
        try:
            items = confirmed_items(lines, keys, body.get("choices") or {}, stock)
        except (TypeError, ValueError) as exc:
            raise HTTPException(409, f"Zły wybór części: {exc}") from exc
        if items:
            await project_call(lambda: board.add_items(project_id, items))
        project = await project_call(lambda: board.get(project_id))
        return {
            "added": len(items),
            "proposal": proposal(project, assembly, stock),
            "project": await evaluated(project),
        }


__all__ = ["AssemblyError", "register"]
