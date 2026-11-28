"""An in-memory GitHub REST API on `httpx.MockTransport` — no network in tests."""

import base64
import hashlib
import json

import httpx


class FakeGitHub:
    def __init__(self, files: dict[str, bytes] | None = None, *, branch: str = "main") -> None:
        self.branch = branch
        self.files = dict(files or {})
        self.commits = 1
        self.tags: dict[str, str] = {}
        self.calls: list[tuple[str, str]] = []
        self.auth: list[str] = []
        # Issues opened through POST /repos/o/r/issues: {"number", "title", "body", "labels"}.
        self.issues: list[dict] = []
        # Set to an HTTP status (e.g. 403) to make issue creation fail like GitHub would.
        self.issue_error: int = 0

    @staticmethod
    def sha(data: bytes) -> str:
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def head(self) -> str:
        return f"{self.commits:040x}"

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        self.auth.append(request.headers.get("authorization", ""))
        path = request.url.path
        if path == "/user":
            return httpx.Response(200, json={"login": "tester"})
        prefix = "/repos/o/r"
        if not path.startswith(prefix):
            return httpx.Response(404, json={"message": "Not Found"})
        rest = path[len(prefix):]
        if rest == "":
            return httpx.Response(200, json={"default_branch": self.branch, "private": True,
                                             "html_url": "https://github.com/o/r"})
        if rest == "/issues" and request.method == "POST":
            if self.issue_error:
                return httpx.Response(self.issue_error, json={"message": "Issues are not available"})
            body = json.loads(request.content)
            number = len(self.issues) + 1
            self.issues.append({"number": number, "title": body["title"], "body": body.get("body", ""),
                                "labels": list(body.get("labels") or [])})
            return httpx.Response(201, json={"number": number, "html_url": f"https://github.com/o/r/issues/{number}"})
        if rest.startswith("/git/trees/"):
            if not self.files:
                return httpx.Response(409, json={"message": "Git Repository is empty."})
            tree = [{"path": p, "type": "blob", "sha": self.sha(d), "size": len(d)}
                    for p, d in self.files.items()]
            return httpx.Response(200, json={"tree": tree})
        if rest.startswith("/git/ref/heads/"):
            return httpx.Response(200, json={"object": {"sha": self.head()}})
        if rest == "/git/refs" and request.method == "POST":
            body = json.loads(request.content)
            tag = body["ref"].removeprefix("refs/tags/")
            if tag in self.tags:
                return httpx.Response(422, json={"message": "Reference already exists"})
            self.tags[tag] = body["sha"]
            return httpx.Response(201, json={})
        if rest.startswith("/contents/"):
            file_path = rest[len("/contents/"):]
            if request.method == "PUT":
                body = json.loads(request.content)
                data = base64.b64decode(body["content"])
                current = self.files.get(file_path)
                if current is not None and body.get("sha") != self.sha(current):
                    return httpx.Response(409, json={"message": "sha mismatch"})
                if current is None and body.get("sha"):
                    return httpx.Response(422, json={"message": "sha for a new file"})
                self.files[file_path] = data
                self.commits += 1
                return httpx.Response(200, json={
                    "content": {"path": file_path, "sha": self.sha(data),
                                "html_url": f"https://github.com/o/r/blob/main/{file_path}"},
                    "commit": {"sha": self.head()}})
            if file_path not in self.files:
                return httpx.Response(404, json={"message": "Not Found"})
            data = self.files[file_path]
            if "raw" in request.headers.get("accept", ""):
                return httpx.Response(200, content=data)
            return httpx.Response(200, json={"type": "file", "sha": self.sha(data), "size": len(data),
                                             "html_url": f"https://github.com/o/r/blob/main/{file_path}"})
        return httpx.Response(404, json={"message": "Not Found"})

    def client(self, token: str = "tok"):
        from bom_agent.github_client import GitHubClient

        return GitHubClient(token, transport=httpx.MockTransport(self.handler))
