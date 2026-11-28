"""GitHub REST API — the project files live in the project's repository
(stage 11 of the HobbyLab Hub plan, ADR-032 pt 6–9).

The only module that talks to GitHub: reading a repository's tree and files,
committing one file (the contents API — one commit per file), creating a
tag (`rev-A`) and opening an issue (the chat's "note about this screen"). The token is the user's own (Settings → GitHub, stored like
the supplier keys); it goes only into the `Authorization` header and is never
logged or put into an error message.

Another module allowed to talk HTTP (see tests/test_layering.py).
"""

from __future__ import annotations

import base64
from typing import Any

import httpx

BASE_URL = "https://api.github.com"


class GitHubError(RuntimeError):
    """GitHub refused or did not answer; `status` is GitHub's HTTP status (0 = no answer)."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def _path(path: str) -> str:
    """A repository path in a URL: every segment percent-encoded, slashes kept."""
    safe = "-._~"
    out = []
    for segment in path.strip("/").split("/"):
        out.append(
            "".join(
                chr(b) if (chr(b).isalnum() and b < 128) or chr(b) in safe else f"%{b:02X}"
                for b in segment.encode("utf-8")
            )
        )
    return "/".join(out)


class GitHubClient:
    def __init__(
        self,
        token: str,
        *,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def _call(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        accept: str = "application/vnd.github+json",
    ) -> httpx.Response:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "hobbylab-hub",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=self.timeout, transport=self.transport
            ) as client:
                response = await client.request(
                    method, path, json=json, params=params, headers=headers
                )
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub nie odpowiada: {type(exc).__name__}") from None
        if response.status_code >= 400:
            try:
                message = str(response.json().get("message") or "")
            except ValueError:
                message = ""
            hints = {
                401: "klucz GitHub nieważny albo wygasł",
                403: "klucz GitHub nie ma uprawnień do tego repozytorium (albo limit zapytań)",
                404: "nie ma takiego repozytorium, pliku albo klucz go nie widzi",
                409: "repozytorium jest puste albo gałąź się zmieniła",
            }
            hint = hints.get(response.status_code, "")
            text = "; ".join(x for x in (hint, message[:200]) if x)
            raise GitHubError(
                f"GitHub {response.status_code}: {text}", response.status_code
            )
        return response

    # --- reading -----------------------------------------------------------------------

    async def user(self) -> dict[str, Any]:
        """Who the token belongs to (the Settings "Test" button)."""
        return (await self._call("GET", "/user")).json()

    async def repo(self, owner: str, name: str) -> dict[str, Any]:
        return (await self._call("GET", f"/repos/{owner}/{name}")).json()

    async def branch_head(self, owner: str, name: str, branch: str) -> str:
        """The commit sha at the tip of `branch`."""
        data = (
            await self._call("GET", f"/repos/{owner}/{name}/git/ref/heads/{_path(branch)}")
        ).json()
        return str(data["object"]["sha"])

    async def tree(self, owner: str, name: str, ref: str) -> list[dict[str, Any]]:
        """Every file of the repository at `ref`: `[{"path", "sha", "size"}]`."""
        data = (
            await self._call(
                "GET",
                f"/repos/{owner}/{name}/git/trees/{_path(ref)}",
                params={"recursive": "1"},
            )
        ).json()
        return [
            {"path": item["path"], "sha": item["sha"], "size": item.get("size", 0)}
            for item in data.get("tree", [])
            if item.get("type") == "blob"
        ]

    async def file_info(self, owner: str, name: str, path: str, ref: str) -> dict[str, Any] | None:
        """`{"sha", "html_url", "size"}` of a file, or None when it is not there."""
        try:
            data = (
                await self._call(
                    "GET", f"/repos/{owner}/{name}/contents/{_path(path)}", params={"ref": ref}
                )
            ).json()
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise
        if not isinstance(data, dict) or data.get("type") != "file":
            return None
        return {"sha": data["sha"], "html_url": data.get("html_url", ""), "size": data.get("size", 0)}

    async def read(self, owner: str, name: str, path: str, ref: str) -> bytes:
        """The raw content of a file (any size the API serves)."""
        response = await self._call(
            "GET",
            f"/repos/{owner}/{name}/contents/{_path(path)}",
            params={"ref": ref},
            accept="application/vnd.github.raw",
        )
        return response.content

    # --- writing -----------------------------------------------------------------------

    async def put_file(
        self,
        owner: str,
        name: str,
        path: str,
        content: bytes,
        message: str,
        branch: str,
        sha: str | None = None,
    ) -> dict[str, Any]:
        """Commit one file to `branch` (`sha` = the blob being replaced; GitHub
        refuses with 409 when it is not the current one). Returns
        `{"path", "sha", "html_url", "commit"}`."""
        body: dict[str, Any] = {
            "message": message,
            "content": base64.b64encode(content).decode("ascii"),
            "branch": branch,
        }
        if sha:
            body["sha"] = sha
        data = (
            await self._call("PUT", f"/repos/{owner}/{name}/contents/{_path(path)}", json=body)
        ).json()
        content_info = data.get("content") or {}
        return {
            "path": content_info.get("path", path),
            "sha": content_info.get("sha", ""),
            "html_url": content_info.get("html_url", ""),
            "commit": (data.get("commit") or {}).get("sha", ""),
        }

    async def create_issue(
        self,
        owner: str,
        name: str,
        title: str,
        body: str,
        labels: list[str] | None = None,
    ) -> dict[str, Any]:
        """A new issue. Returns `{"number", "html_url"}`."""
        payload: dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = list(labels)
        data = (await self._call("POST", f"/repos/{owner}/{name}/issues", json=payload)).json()
        return {"number": int(data["number"]), "html_url": str(data.get("html_url", ""))}

    async def create_tag(self, owner: str, name: str, tag: str, sha: str) -> None:
        """A lightweight tag `tag` at commit `sha` (422 = it exists already)."""
        await self._call(
            "POST",
            f"/repos/{owner}/{name}/git/refs",
            json={"ref": f"refs/tags/{tag}", "sha": sha},
        )
