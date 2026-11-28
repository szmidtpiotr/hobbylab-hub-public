"""The assistant's jobs through the Claude API, on the hub itself (ADR-039).

The other engine is the assistant on the user's computer (ADR-031): Claude
Code on the user's subscription, woken over the bench connection. This one
needs no computer — the hub calls the Messages API with the user's own key
and runs the tool loop here. It mirrors the bench exactly: the same job
prompt (take a batch with `take_jobs`, close it with `finish_job`) and, per
kind, the same narrow set of hub tools, called as plain functions of
`mcp_server` — so both engines do the same work. Module pinouts stay on the
bench: they need the web (datasheets, product pages).

The key is kept in its own file (`<data>/secrets/anthropic.key`, mode 600),
never in the settings JSON and never handed back to the browser.
"""

from __future__ import annotations

import base64
import inspect
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-5-5"  # perception and lookups; Sonnet measured best (ADR-005)
MAX_TURNS = 80
TIME_BUDGET_S = 900

# The same tool sets as the bench (hobbylab-bench/assistant.py): each kind can
# only do its own work — recognition only proposes, rating only rates.
# `ask_question` (P8.1): a doubt that changes what gets saved goes to the person as a question
# in the hub's chat; the run does not wait for the answer.
BASE_TOOLS = ("agent_instructions", "take_jobs", "finish_job", "ask_question")
KIND_TOOLS = {
    "recognize": ("intake_zoom", "intake_propose", "read_product_page"),
    "rate": ("rate_parts",),
    "enrich": ("enrich_part", "part_details", "search_parts"),
    "project_draft": ("project_details", "project_add_items", "inventory_digest", "check_bom", "search_parts"),
    # "Analyse again" with the person's note: look at the part, correct its card.
    "review": ("part_details", "part_photos", "part_update", "list_categories", "search_parts",
               "enrich_part", "read_product_page", "record_source"),
    # "Order analysis" of a scrap board: look at the saved photo, post candidates to the bench.
    # No inventory writes — `search_parts`/`part_details` only read.
    "recovery": ("recovery_board", "recovery_zoom", "recovery_propose", "search_parts", "part_details",
                 "list_categories"),
}
KINDS = tuple(KIND_TOOLS)

# Anthropic's own web tools, run on their side: a search when the person gave
# no link, and a fetch for shops that refuse the hub's address (Shopify
# answers 429 to anything that is not a browser). Only for the kinds that
# describe a thing; the cap keeps one run's cost bounded.
WEB_KINDS = ("recognize", "review")
WEB_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 6},
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 6},
]

# The bench's job prompt (hobbylab-bench/assistant_prompt.md), word for word but for the first
# paragraph: here the runner can leave a question with `ask_question` (P8.1); the bench gets the
# same sentence when its tool list has the tool.
PROMPT = """You are the HobbyLab Hub job runner. You work without a person: questions in your
text reach nobody. A doubt that changes what gets saved goes to the person with
`ask_question` (see the instructions); never wait for its answer.

1. Call `agent_instructions()` and follow them — they are your instructions.
2. Call `take_jobs(kind="{KIND}", limit={LIMIT})`.
   - If the call fails, write "ERROR: " and the error, and stop.
   - If it says there are no jobs, write "no jobs" and stop.
3. Do the batch exactly as its first line says, with the tools it names.
4. Close it with `finish_job(job_id, note)` — one line: how many done, how many
   uncertain (needs_review), what failed. Use `ok=false` only when the batch
   could not be done at all.
5. Finish with the same one line."""


# --- the key ----------------------------------------------------------------------


def key_path(data_dir: Path) -> Path:
    return data_dir / "secrets" / "anthropic.key"


def load_key(data_dir: Path) -> str:
    env = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if env:
        return env
    path = key_path(data_dir)
    return path.read_text().strip() if path.exists() else ""


def save_key(data_dir: Path, key: str) -> None:
    path = key_path(data_dir)
    key = (key or "").strip()
    if not key:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key + "\n")
    path.chmod(0o600)


def key_hint(key: str) -> str:
    """What the screen shows instead of the key: its last four characters."""
    return f"…{key[-4:]}" if len(key) > 8 else ("ustawiony" if key else "")


# --- tools --------------------------------------------------------------------------

_JSON_TYPES = {int: "integer", float: "number", str: "string", bool: "boolean", list: "array", dict: "object"}


def _schema(fn: Any) -> dict[str, Any]:
    """JSON schema of a tool function's arguments, from its signature."""
    props: dict[str, Any] = {}
    required: list[str] = []
    for name, param in inspect.signature(fn).parameters.items():
        ann = param.annotation
        origin = getattr(ann, "__origin__", None)
        base = origin or ann
        if isinstance(ann, str):
            base = {"int": int, "str": str, "bool": bool, "float": float}.get(
                ann.split("[")[0].split("|")[0].strip(), list if ann.startswith("list") else dict
            )
        kind = _JSON_TYPES.get(base, "string")
        prop: dict[str, Any] = {"type": kind}
        if kind == "array":
            prop["items"] = {"type": "object"} if "dict" in str(ann) else {"type": "string"}
        if "None" in str(ann) and kind in {"object", "array"}:
            prop = {"anyOf": [prop, {"type": "null"}]}
        props[name] = prop
        if param.default is inspect.Parameter.empty:
            required.append(name)
    return {"type": "object", "properties": props, "required": required}


def tools(kind: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Tool definitions for the API and the functions behind them."""
    from . import mcp_server

    names = (*BASE_TOOLS, *KIND_TOOLS[kind])
    funcs = {name: getattr(mcp_server, name) for name in names}
    defs = [
        {"name": name, "description": inspect.getdoc(fn) or name, "input_schema": _schema(fn)}
        for name, fn in funcs.items()
    ]
    # The tool list never changes between turns: cache it.
    defs[-1]["cache_control"] = {"type": "ephemeral"}
    if kind in WEB_KINDS:
        defs = [*WEB_TOOLS, *defs]
    return defs, funcs


def _result_blocks(result: Any) -> list[dict[str, Any]]:
    """An MCP tool's answer (text, or text and images) as tool_result content."""
    items = result if isinstance(result, list) else [result]
    blocks: list[dict[str, Any]] = []
    for item in items:
        data = getattr(item, "data", None)
        if isinstance(data, bytes | bytearray):
            mime = getattr(item, "_mime_type", "image/jpeg")
            blocks.append({
                "type": "image",
                "source": {"type": "base64", "media_type": mime,
                           "data": base64.b64encode(data).decode()},
            })
        else:
            text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False, default=str)
            blocks.append({"type": "text", "text": text or "(pusto)"})
    return blocks or [{"type": "text", "text": "(pusto)"}]


# --- the run ------------------------------------------------------------------------


def _mark_cache(messages: list[dict[str, Any]]) -> None:
    """Move the conversation's cache breakpoints to the two newest user turns.

    A run is a tool loop: every turn resends the whole conversation, and the
    tool results in it (queue listings, photos, product pages) are far bigger
    than the system prompt. Without a breakpoint in the messages all of that is
    billed as fresh input on every turn. Two breakpoints (the API allows four;
    tools and system hold the other two): the newest one writes the cache, the
    one before it is what the next turn reads back.
    """
    users = [m for m in messages if m["role"] == "user"]
    for message in users:
        if isinstance(message["content"], str):
            message["content"] = [{"type": "text", "text": message["content"]}]
        for block in message["content"]:
            block.pop("cache_control", None)
    for message in users[-2:]:
        if message["content"]:
            message["content"][-1]["cache_control"] = {"type": "ephemeral"}


async def run(api_key: str, kind: str, limit: int, model: str = DEFAULT_MODEL) -> dict[str, Any]:
    """One round of one kind: returns `{ok, summary, log, usage}`."""
    from .questions import SOURCE

    token = SOURCE.set("api")  # questions asked in this run come from the hub's API engine
    try:
        return await _run(api_key, kind, limit, model)
    finally:
        SOURCE.reset(token)


async def _run(api_key: str, kind: str, limit: int, model: str) -> dict[str, Any]:
    from anthropic import AsyncAnthropic

    defs, funcs = tools(kind)
    system = [{"type": "text", "text": PROMPT.replace("{KIND}", kind).replace("{LIMIT}", str(limit)),
               "cache_control": {"type": "ephemeral"}}]
    messages: list[dict[str, Any]] = [{"role": "user", "content": f"Run the {kind} jobs now."}]
    client = AsyncAnthropic(api_key=api_key)
    log: list[str] = []
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    started = time.monotonic()
    final = ""
    for _turn in range(MAX_TURNS):
        if time.monotonic() - started > TIME_BUDGET_S:
            log.append("Przekroczony czas przebiegu — przerwane.")
            return {"ok": False, "summary": "Przekroczony czas przebiegu.", "log": "\n".join(log), "usage": usage}
        _mark_cache(messages)
        response = await client.messages.create(
            model=model, max_tokens=16000, system=system, tools=defs, messages=messages,
        )
        usage["input"] += response.usage.input_tokens
        usage["output"] += response.usage.output_tokens
        usage["cache_read"] += getattr(response.usage, "cache_read_input_tokens", 0) or 0
        usage["cache_write"] += getattr(response.usage, "cache_creation_input_tokens", 0) or 0
        texts = [b.text for b in response.content if b.type == "text"]
        if texts:
            final = "\n".join(texts)
            log.append(final)
        for block in response.content:
            if block.type == "server_tool_use":  # web_search / web_fetch, run by the API
                log.append(f"→ {block.name}({json.dumps(block.input, ensure_ascii=False)[:300]})")
        if response.stop_reason == "pause_turn":
            # The API's own tool loop stopped half-way: hand the turn back as
            # it is and it resumes.
            messages.append({"role": "assistant", "content": response.content})
            continue
        if response.stop_reason != "tool_use":
            break
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            log.append(f"→ {block.name}({json.dumps(block.input, ensure_ascii=False)[:300]})")
            fn = funcs.get(block.name)
            try:
                if fn is None:
                    raise ValueError(f"Nieznane narzędzie {block.name}")
                out = await fn(**block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": _result_blocks(out)})
            except Exception as exc:  # noqa: BLE001 — the model reads the error and decides
                log.append(f"  błąd: {exc}")
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"ERROR: {exc}", "is_error": True})
        messages.append({"role": "user", "content": results})
    else:
        log.append("Za dużo kroków — przerwane.")
        return {"ok": False, "summary": "Za dużo kroków.", "log": "\n".join(log), "usage": usage}
    ok = not final.strip().upper().startswith("ERROR")
    return {"ok": ok, "summary": final[:2000], "log": "\n".join(log), "usage": usage}


# --- "which box?" for one part (ADR-038 pt 15) -------------------------------------

BOX_TOOL = {
    "name": "propose_box",
    "description": "Zaproponuj pudełko dla tej części.",
    "input_schema": {
        "type": "object",
        "properties": {
            "box": {"type": "string", "description": "Kod istniejącego pudełka z listy (np. M05, K01/T03) albo pusty."},
            "new_box": {"type": "string", "description": "Nazwa NOWEGO pudełka dla rodziny części, tylko gdy żadne istniejące nie pasuje."},
            "reason": {"type": "string", "description": "Jedno krótkie zdanie po polsku: dlaczego tu."},
        },
        "required": ["box", "new_box", "reason"],
    },
}

BOX_RULES = """Dobierasz pudełko dla części w domowym magazynie elektroniki.
Zasady: najpierw istniejące pudełko, którego nazwa i zawartość pasują do rodzaju części.
Nie wybieraj pudełek oznaczonych jako PEŁNE ani przegródek odzysku. Nowe pudełko proponuj tylko,
gdy żadne nie pasuje — nazwij je dla rodziny części, nie jednego typu. Duże moduły i płytki
nie mieszczą się w małych pudełkach 3x5 (przegródki 30x30 mm).
Część musi się zmieścić: gdy opis części podaje „Wymiary ok.” (odczytane ze zdjęcia na macie
z podziałką), porównaj je z rozmiarami z oznaczeń pudełek. Część dłuższa niż bok przegródki
tam nie wejdzie, nawet jeśli rodzaj pasuje — wybierz pudełko większego typu i napisz to
w uzasadnieniu. Przy kilku sztukach liczy się, czy wejdą razem. Bez podanych wymiarów
oceniaj rozmiar po rodzaju części. Odpowiedz samym JSON-em."""


async def suggest_box(api_key: str, model: str, part: str, boxes: str, legend: str) -> dict[str, str]:
    """One call with a JSON answer `{box, new_box, reason}` (structured output —
    newer models do not take a forced `tool_choice`)."""
    from anthropic import AsyncAnthropic

    schema = {**BOX_TOOL["input_schema"], "additionalProperties": False}
    client = AsyncAnthropic(api_key=api_key)
    response = await client.messages.create(
        model=model,
        max_tokens=1024,
        system=BOX_RULES,
        output_config={"format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": (
            f"Oznaczenia pudełek:\n{legend or '(brak)'}\n\nPudełka (kod — nazwa — przykładowa zawartość):\n"
            f"{boxes}\n\nCzęść:\n{part}"
        )}],
    )
    text = next(b.text for b in response.content if b.type == "text")
    data = json.loads(text)
    return {k: str(data.get(k) or "").strip() for k in ("box", "new_box", "reason")}
