"""The assistant role of the bench (ADR-031 of HobbyLab Hub).

The hub decides when; this PC runs Claude Code, because the person's Claude
subscription is signed in here, not on the hub's server. The hub sends

    {"t": "run", "run": 12, "kind": "enrich", "limit": 10}

and gets back `run_state` (running) and `run_done` (ok, one-line summary, the
session's output). One round at a time; each kind gets only its own tools
(recognition can only propose, rating can only rate, enrichment can only add
supplier data) — the same rule as the old cron script `run_jobs.sh`.

The session reaches the hub's tools over HTTP (`<hub>/mcp/`) with this bench's
key; the MCP config holding the key is written here, readable by the owner only.
Every round is also appended to `~/.local/share/hobbylab-bench/assistant/rounds.log`.
"""

import asyncio
import json
import logging
import os
import pathlib
import shutil
import tempfile
import time
from datetime import datetime

from . import config

log = logging.getLogger("hobbylab-bench")

TOOLS = {
    "recognize": ["intake_zoom", "intake_propose", "read_product_page"],
    "rate": ["rate_parts"],
    "enrich": ["enrich_part", "part_details", "search_parts"],
    # Module descriptions (ADR-034 of the hub): read the part, write a draft.
    "pinout": ["part_details", "module_def", "module_def_draft"],
    # "Ask the assistant to draft it" on a hub project card (hub ADR-032 pt 3):
    # read the stock, add list lines and questions — nothing else.
    "project_draft": ["project_details", "project_add_items", "inventory_digest", "check_bom", "search_parts"],
    # "Analyse again" with the person's note on a hub part card: look at the
    # part and its photos again, correct the card, fetch supplier data.
    "review": ["part_details", "part_photos", "part_update", "list_categories", "search_parts",
               "enrich_part", "record_source", "read_product_page"],
}
# Claude Code's own tools a kind may use besides the hub's: a pinout is read
# from the maker's datasheet or product page, which the hub does not hold.
OWN_TOOLS = {"pinout": ["WebFetch", "WebSearch"], "review": ["WebFetch", "WebSearch"]}
# Reading pins off a datasheet is perception; Sonnet is enough and Haiku was
# measured to invent plausible names (hub, ADR-005 / ADR-034). Other kinds
# keep the account's default model.
MODELS = {"pinout": "sonnet", "review": "sonnet"}
BASE_TOOLS = ["agent_instructions", "take_jobs", "finish_job", "ask_question"]
TIMEOUT_S = int(os.environ.get("HOBBYLAB_ASSISTANT_TIMEOUT", "900"))
PROMPT = pathlib.Path(__file__).with_name("assistant_prompt.md")
HOME = pathlib.Path.home()
# A systemd user service does not see the login shell's PATH (no ~/.local/bin);
# these are where the Claude Code installers put the command.
EXTRA_PATHS = [
    HOME / ".local" / "bin",
    HOME / ".claude" / "local",
    HOME / ".npm-global" / "bin",
    pathlib.Path("/usr/local/bin"),
    HOME / "AppData" / "Roaming" / "npm",  # Windows, npm install
]


def work_dir() -> pathlib.Path:
    path = config.DATA / "assistant"
    path.mkdir(parents=True, exist_ok=True)
    return path


def search_path() -> str:
    parts = [str(p) for p in EXTRA_PATHS if p.is_dir()]
    return os.pathsep.join([*parts, os.environ.get("PATH", "")])


def find_claude() -> str | None:
    own = os.environ.get("HOBBYLAB_CLAUDE")
    if own and pathlib.Path(own).exists():
        return own
    return shutil.which("claude", path=search_path())


async def probe() -> dict:
    """Is Claude Code here? What the hub shows next to the assistant's computer."""
    path = find_claude()
    if not path:
        how = ("PowerShell: irm https://claude.ai/install.ps1 | iex" if os.name == "nt"
               else "curl -fsSL https://claude.ai/install.sh | bash")
        return {"ok": False, "error": f"nie znaleziono polecenia `claude` — zainstaluj Claude Code ({how}), "
                                      "uruchom raz `claude` i zaloguj się"}
    try:
        proc = await asyncio.create_subprocess_exec(
            path, "--version", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "PATH": search_path()},
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=30)
    except (OSError, TimeoutError) as exc:
        return {"ok": False, "path": path, "error": f"`claude --version` nie odpowiada: {exc}"}
    text = out.decode(errors="replace").strip()
    if proc.returncode != 0:
        return {"ok": False, "path": path, "error": text[-300:] or f"kod {proc.returncode}"}
    version = text.split()[0] if text else ""
    if not signed_in():
        return {"ok": False, "path": path, "version": version, "error": NOT_SIGNED_IN}
    return {"ok": True, "path": path, "version": version}


NOT_SIGNED_IN = "Claude Code nie jest zalogowany — uruchom `claude` w terminalu i zaloguj się (/login)"
AUTH_FAILED = ("Failed to authenticate", "Invalid API key", "Please run /login", "OAuth session expired")


def signed_in() -> bool:
    """Linux and Windows keep the subscription login in ~/.claude/.credentials.json.
    No file = unknown (macOS keychain, an API key in the environment) → assume yes;
    a file without any token = signed out."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return True
    path = HOME / ".claude" / ".credentials.json"
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    oauth = data.get("claudeAiOauth") or {}
    return bool(oauth.get("refreshToken") or oauth.get("accessToken"))


def mcp_config(cfg: dict) -> pathlib.Path:
    """The session's MCP config: the hub's tools over HTTP with this bench's key."""
    url = cfg["hub_url"].rstrip("/") + "/mcp/"
    body = {"mcpServers": {"bom": {"type": "http", "url": url,
                                   "headers": {"Authorization": f"Bearer {cfg['token']}"}}}}
    path = work_dir() / "mcp.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, indent=1))
    tmp.chmod(0o600)  # holds the bench key
    tmp.replace(path)
    return path


def prompt(kind: str, limit: int) -> str:
    return PROMPT.read_text(encoding="utf-8").replace("{KIND}", kind).replace("{LIMIT}", str(int(limit)))


def summary_of(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[-1][:500] if lines else ""


class Assistant:
    """Runs one round at a time and reports through `send` (the hub link)."""

    def __init__(self, cfg: dict, send) -> None:
        self.cfg = cfg
        self.send = send
        self.task: asyncio.Task | None = None
        self.current: dict | None = None  # the round in progress, for the window and the tray
        self.state: dict = {}

    async def hello(self) -> dict:
        self.state = await probe()
        return self.state

    async def recheck(self) -> None:
        """Called every few minutes: a login done in the meantime shows up in the hub."""
        if self.busy():
            return
        now = await probe()
        if now != self.state:
            self.state = now
            await self.send({"t": "assistant", "assistant": now})

    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self, msg: dict) -> None:
        run_id = int(msg.get("run") or 0)
        if self.busy():
            asyncio.create_task(self.send({"t": "run_done", "run": run_id, "ok": False,
                                           "summary": "Stanowisko już wykonuje inny przebieg."}))
            return
        self.task = asyncio.create_task(self.round(run_id, str(msg.get("kind") or ""), int(msg.get("limit") or 0)))

    async def round(self, run_id: int, kind: str, limit: int) -> None:
        if kind not in TOOLS:
            await self.send({"t": "run_done", "run": run_id, "ok": False, "summary": f"Nieznany rodzaj {kind!r}"})
            return
        claude = find_claude()
        if not claude:
            self.state = await probe()
            await self.send({"t": "assistant", "assistant": self.state})
            await self.send({"t": "run_done", "run": run_id, "ok": False, "summary": self.state.get("error", "")})
            return
        await self.send({"t": "run_state", "run": run_id, "state": "running"})
        self.current = {"run": run_id, "kind": kind, "started": datetime.now().isoformat(timespec="seconds")}
        allowed = ",".join([*(f"mcp__bom__{t}" for t in BASE_TOOLS + TOOLS[kind]), *OWN_TOOLS.get(kind, [])])
        args = [claude, "-p", prompt(kind, limit or 0), "--mcp-config", str(mcp_config(self.cfg)),
                "--strict-mcp-config", "--allowed-tools", allowed, "--output-format", "text"]
        if kind in MODELS:
            args += ["--model", MODELS[kind]]
        started = time.monotonic()
        log.info("asystent: przebieg #%s (%s) start", run_id, kind)
        # A clean working directory: no CLAUDE.md of any project leaks in —
        # everything the session needs comes from the hub.
        with tempfile.TemporaryDirectory(prefix="hobbylab-round-") as cwd:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *args, cwd=cwd, stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                    env={**os.environ, "PATH": search_path()},
                )
                try:
                    out, _ = await asyncio.wait_for(proc.communicate(), timeout=TIMEOUT_S)
                    code = proc.returncode
                except TimeoutError:
                    proc.kill()
                    out, _ = await proc.communicate()
                    code = None
            except OSError as exc:
                out, code = str(exc).encode(), -1
        text = out.decode(errors="replace")
        seconds = int(time.monotonic() - started)
        last = summary_of(text)
        if any(sign in text for sign in AUTH_FAILED):
            # Tell the hub at once, so it stops waking a session that cannot log in.
            self.state = {**self.state, "ok": False, "error": NOT_SIGNED_IN}
            await self.send({"t": "assistant", "assistant": self.state})
        if code is None:
            ok, last = False, f"Przerwane po {TIMEOUT_S} s. " + last
        else:
            ok = code == 0 and not last.upper().startswith("ERROR")
            if code != 0:
                last = f"Claude Code zakończył się kodem {code}. " + last
        self.current = None
        log.info("asystent: przebieg #%s (%s) koniec po %s s: %s", run_id, kind, seconds, last)
        with (work_dir() / "rounds.log").open("a", encoding="utf-8") as f:
            f.write(f"── {datetime.now().isoformat(timespec='seconds')} #{run_id} {kind} · {seconds} s · kod {code}\n{text}\n")
        try:
            await self.send({"t": "run_done", "run": run_id, "ok": ok, "summary": last, "log": text[-20000:]})
        except Exception as exc:  # noqa: BLE001 — the hub may have gone; the round is in rounds.log
            log.warning("asystent: wynik przebiegu #%s nie dotarł do huba: %s", run_id, exc)
