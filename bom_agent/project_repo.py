"""Project files in the project's GitHub repository (stage 11, ADR-032 pt 6–9).

What is what in a repository says `hobbylab.json` at its root — a map of
file kind → path or pattern:

    {"schematic": "hardware/sterownik.kicad_sch",
     "pcb": "hardware/sterownik.kicad_pcb",
     "gerbers": "hardware/gerbers/*.zip",
     "3d": ["obudowa/*.stl", "obudowa/*.3mf"],
     "branch": "main"}

The hub always reads the map and never guesses paths in a repository that has
one. A repository without it gets a proposal built from the file extensions,
which a person confirms; then the hub commits `hobbylab.json`.

No HTTP here: everything goes through `github_client.GitHubClient`.
"""

from __future__ import annotations

import fnmatch
import json
import posixpath
from typing import Any

from .github_client import GitHubClient, GitHubError
from .projects import FILE_KINDS, guess_file_kind

MAP_FILE = "hobbylab.json"
# Where a new file of a kind goes when the map does not say yet.
DEFAULT_FOLDERS = {
    "schematic": "hardware",
    "pcb": "hardware",
    "gerbers": "hardware/gerbers",
    "bom": "hardware",
    "3d": "enclosure",
    "assembly": "assembly",
}
_SKIP_PARTS = ("node_modules/", "-backups/", "/.", "_autosave", ".kicad_sch-bak", ".kicad_pcb-bak")


class RepoConflict(Exception):
    """The file changed in the repository since the page showed it."""

    def __init__(self, path: str, current_sha: str | None) -> None:
        super().__init__(
            f"Plik {path} zmienił się w repozytorium, odkąd strona go pokazała."
        )
        self.path = path
        self.current_sha = current_sha


# --- the map -------------------------------------------------------------------------


def parse_map(text: str | bytes) -> dict[str, Any]:
    """`{"files": {kind: [patterns]}, "branch": str}`; unknown keys are ignored.
    Accepts the flat form above and a nested `{"files": {...}}`."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"{MAP_FILE} nie jest poprawnym JSON-em: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{MAP_FILE} ma być obiektem JSON.")
    source = data.get("files") if isinstance(data.get("files"), dict) else data
    files: dict[str, list[str]] = {}
    for kind in FILE_KINDS:
        value = source.get(kind)
        if isinstance(value, str) and value.strip():
            files[kind] = [value.strip()]
        elif isinstance(value, list):
            files[kind] = [str(v).strip() for v in value if str(v).strip()]
    branch = str(data.get("branch") or "").strip()
    return {"files": files, "branch": branch}


def render_map(files: dict[str, Any], branch: str = "") -> bytes:
    """The flat form, one pattern as a string, several as a list."""
    out: dict[str, Any] = {}
    for kind in FILE_KINDS:
        value = files.get(kind)
        if isinstance(value, str):
            value = [value]
        value = [str(v).strip() for v in (value or []) if str(v).strip()]
        if value:
            out[kind] = value[0] if len(value) == 1 else value
    if branch:
        out["branch"] = branch
    return (json.dumps(out, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _skipped(path: str) -> bool:
    return any(part in "/" + path for part in _SKIP_PARTS)


def _proposal_kind(path: str) -> str:
    """Like `guess_file_kind`, stricter where a repository holds many files:
    a spreadsheet counts only with "bom" in its name, a zip only with "gerber"."""
    kind = guess_file_kind(path)
    low = path.casefold().rsplit("/", 1)[-1]
    if kind == "bom" and "bom" not in low:
        return "other"
    if kind == "gerbers" and low.endswith(".zip") and "gerber" not in low:
        return "other"
    return kind


def propose_map(paths: list[str]) -> dict[str, list[str]]:
    """A map built from the extensions of the repository's files."""
    found: dict[str, list[str]] = {}
    for path in paths:
        if _skipped(path):
            continue
        kind = _proposal_kind(path)
        if kind in FILE_KINDS:
            found.setdefault(kind, []).append(path)
    projects = {
        posixpath.splitext(p)[0] for p in paths if p.endswith(".kicad_pro") and not _skipped(p)
    }
    out: dict[str, list[str]] = {}
    for kind, items in found.items():
        items = sorted(items, key=lambda p: (p.count("/"), len(p), p))
        if kind in ("schematic", "pcb"):
            # The root sheet / board has the name of the KiCad project file.
            main = [p for p in items if posixpath.splitext(p)[0] in projects]
            out[kind] = [(main or items)[0]]
        elif kind == "gerbers":
            zips = [p for p in items if p.casefold().endswith(".zip")]
            if zips:
                out[kind] = [zips[0]] if len(zips) == 1 else [_pattern(zips)]
            else:
                folder = posixpath.dirname(items[0])
                out[kind] = [f"{folder}/*" if folder else "*.gbr"]
        elif kind == "3d":
            out[kind] = sorted({_pattern([p]) for p in items})[:10]
        else:
            out[kind] = [items[0]]
    return out


def _pattern(paths: list[str]) -> str:
    """`dir/*.ext` for files sharing a folder and an extension."""
    folder = posixpath.dirname(paths[0])
    ext = posixpath.splitext(paths[0])[1]
    stem = f"{folder}/*{ext}" if folder else f"*{ext}"
    return stem


def resolve(files: dict[str, list[str]], paths: list[str]) -> dict[str, list[str]]:
    """Kind → the repository paths its patterns match, sorted."""
    out: dict[str, list[str]] = {}
    for kind, patterns in files.items():
        hits = sorted(
            {p for p in paths for pat in patterns if p == pat or fnmatch.fnmatchcase(p, pat)}
        )
        out[kind] = hits
    return out


def folder_for(kind: str, files: dict[str, list[str]], resolved: dict[str, list[str]]) -> str:
    if resolved.get(kind):
        return posixpath.dirname(resolved[kind][0])
    for pattern in files.get(kind, []):
        folder = posixpath.dirname(pattern)
        if folder and "*" not in folder:
            return folder
    return DEFAULT_FOLDERS.get(kind, "")


# --- the repository as the card shows it ----------------------------------------------


async def repo_view(client: GitHubClient, owner: str, name: str) -> dict[str, Any]:
    """Branch, map (or a proposal), and each kind's files with their blob sha
    (the page sends it back when uploading a newer version)."""
    repo = await client.repo(owner, name)
    default = str(repo.get("default_branch") or "main")
    html = str(repo.get("html_url") or f"https://github.com/{owner}/{name}")
    try:
        tree = await client.tree(owner, name, default)
    except GitHubError as exc:
        if exc.status != 409:  # 409: an empty repository
            raise
        tree = []
    by_path = {t["path"]: t for t in tree}
    parsed: dict[str, Any] | None = None
    map_error = ""
    if MAP_FILE in by_path:
        try:
            parsed = parse_map(await client.read(owner, name, MAP_FILE, default))
        except ValueError as exc:
            map_error = str(exc)
    branch = (parsed or {}).get("branch") or default
    if branch != default:
        tree = await client.tree(owner, name, branch)
        by_path = {t["path"]: t for t in tree}
    paths = list(by_path)
    files_map = parsed["files"] if parsed else {}
    resolved = resolve(files_map, paths)
    files = {
        kind: [
            {
                "path": p,
                "sha": by_path[p]["sha"],
                "size": by_path[p].get("size", 0),
                "html_url": f"{html}/blob/{branch}/{p}",
            }
            for p in resolved.get(kind, [])
        ]
        for kind in FILE_KINDS
    }
    return {
        "repo": f"{owner}/{name}",
        "html_url": html,
        "private": bool(repo.get("private")),
        "default_branch": default,
        "branch": branch,
        "map_found": parsed is not None,
        "map_error": map_error,
        "map": files_map,
        "map_sha": by_path.get(MAP_FILE, {}).get("sha", ""),
        "proposal": {} if parsed else propose_map(paths),
        "files": files,
        "folders": {k: folder_for(k, files_map, resolved) for k in FILE_KINDS},
    }


async def commit_map(
    client: GitHubClient, owner: str, name: str, files: dict[str, Any], branch: str = ""
) -> dict[str, Any]:
    """Write `hobbylab.json` (confirmed by a person) to the default branch."""
    repo = await client.repo(owner, name)
    default = str(repo.get("default_branch") or "main")
    current = await client.file_info(owner, name, MAP_FILE, default)
    return await client.put_file(
        owner,
        name,
        MAP_FILE,
        render_map(files, branch if branch and branch != default else ""),
        "hobbylab: map of project files (hobbylab.json)",
        default,
        current["sha"] if current else None,
    )


async def upload(
    client: GitHubClient,
    owner: str,
    name: str,
    branch: str,
    path: str,
    data: bytes,
    message: str,
    *,
    expected_sha: str | None,
    force: bool = False,
) -> dict[str, Any]:
    """Commit a file. `expected_sha` is the blob the page showed (None = the page
    showed no file there). If the file changed since — RepoConflict, unless
    the person said "overwrite" (`force`)."""
    path = path.strip("/")
    if not path or ".." in path.split("/"):
        raise ValueError("Zła ścieżka pliku.")
    current = await client.file_info(owner, name, path, branch)
    current_sha = current["sha"] if current else None
    if not force and (expected_sha or None) != current_sha:
        raise RepoConflict(path, current_sha)
    return await client.put_file(owner, name, path, data, message, branch, current_sha)


async def tag_revision(
    client: GitHubClient, owner: str, name: str, branch: str, tag: str
) -> str:
    """Tag the tip of `branch` as `tag`; returns the commit sha. A tag that
    already exists is left alone (its own sha is not looked up)."""
    sha = await client.branch_head(owner, name, branch)
    try:
        await client.create_tag(owner, name, tag, sha)
    except GitHubError as exc:
        if exc.status != 422:
            raise
    return sha
