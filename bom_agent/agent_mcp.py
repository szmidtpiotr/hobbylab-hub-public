"""`/agent-mcp/` — the MCP address for external agents such as Perplexity (P8B.2/P8B.5, ADR-049,
docs/agenci-zewnetrzni-hub2.md §3-§5).

Two separate MCP servers (scope `read` and `propose`) under one address. The tools they share with
`/mcp/` are the SAME function objects (`mcp_server.search_parts` …), only registered on another
server, so a tool outside the list is not even visible. The write path is one tool,
`propose_part_fix`, and it never writes the inventory: it stores a yes/no question (P8.1) with a
`card_fix` change that the person applies with "Zrób" (undoable in the History).

Who calls: the ASGI wrapper checks the key (NOT the bench keys), enforces the limits and puts the
key's id into a header that it sets itself (any client-sent copy is dropped). The tool reads it
from the MCP request (`Context.headers`) — not from a ContextVar of the wrapper, because the
stateless session manager may run the handler in another task — and checks the key again.
"""

from __future__ import annotations

import math
from typing import Any

from mcp.server.mcpserver import Context, MCPServer

from . import __version__
from . import mcp_server as hub
from .agent_keys import AgentKeys
from .chat_actions import CARD_FIX_KEYS, ActionError, lookup_kind
from .chat_store import now_iso
from .questions import OPEN_MAX, QuestionBook, QuestionError
from .store import StoreError

KEY_HEADER = "x-hub-agent-key"  # set by the wrapper, never trusted from the client
OPEN_PER_KEY = 50
PAGE_DEFAULT, PAGE_MAX = 15, 20
SOURCE_MAX = 200
NOTE_MAX = 200
PARTS_SECTION_ID = 1  # the "Części" department (the others: tools, models, the user's own)
GAPS = {"datasheet": "karta katalogowa", "package": "obudowa", "review": "do przeglądu"}

UNAUTHORIZED = "Klucz agenta jest nieprawidłowy albo odwołany"
TOO_MANY = "Za dużo żądań — spróbuj za chwilę"

INSTRUCTIONS = (
    "Magazyn części elektronicznych warsztatu (HobbyLab Hub). Szukasz przez search_parts(), "
    "wszystko o części dostajesz z part_details(), całość widać w inventory_digest(). "
    "Dwa numery: „#126” to numer części w magazynie (id), „P412” to numer napisany na torebce albo "
    "kuwecie z tą częścią.\n\n"
    "Niczego tu nie zapisujesz. Twoja jedyna droga zmiany to propozycja: człowiek widzi ją w "
    "hubie (na karcie części i w przeglądzie w czacie) i sam wybiera „Zrób” albo „Nie”; dopiero „Zrób” coś zmienia.\n\n"
    "Sposób pracy: parts_to_complete() podaje części, którym czegoś brakuje (karta katalogowa, "
    "obudowa, do przeglądu) — po 15 na stronę. Dla każdej poszukaj danych w sieci (strona "
    "producenta, karta katalogowa, sklepy) i wyślij propose_part_fix() z linkiem źródła "
    "(source_url). Pisz tylko to, co wynika ze źródła; niepewnych pól nie wypełniaj."
)

READ_TOOLS = (
    hub.search_parts, hub.part_details, hub.inventory_digest, hub.list_categories,
    hub.workshop_tools, hub.unit_list, hub.project_list, hub.project_details, hub.check_bom,
)
# Names in the order the contract lists them (the tools of /mcp/ plus the new list).
READ_NAMES = ("search_parts", "part_details", "inventory_digest", "list_categories", "workshop_tools",
              "unit_list", "project_list", "project_details", "check_bom", "part_photos",
              "parts_to_complete")
PROPOSE_NAMES = (*READ_NAMES, "propose_part_fix")


# --- parts_to_complete -----------------------------------------------------------------------


def gaps_of(part: Any) -> list[str]:
    """What the part's card lacks: keys of `GAPS`, in the order they are listed."""
    from .store import MediaKind
    from .warsztat import no_datasheet

    out = []
    if not no_datasheet(part) and not any(m.kind is MediaKind.DATASHEET for m in part.media):
        out.append("datasheet")
    if not (part.package or "").strip():
        out.append("package")
    if part.needs_review:
        out.append("review")
    return out


async def parts_to_complete(page: int = 1, page_size: int = PAGE_DEFAULT, missing: str = "") -> str:
    """Części magazynu (dział „Części”), którym czegoś brakuje: plik karty katalogowej, obudowa
    albo oznaczenie „do przeglądu”. Stała kolejność (rosnąco po #id), więc strony się nie
    przesuwają. Pomija części, dla których już czeka Twoja propozycja.

    Args:
        page: numer strony od 1.
        page_size: ile części na stronie, 1-20 (domyślnie 15).
        missing: zawęża do jednego braku: "datasheet", "package" albo "review"; puste = dowolny.
    """
    want = (missing or "").strip().lower()
    if want and want not in GAPS:
        return f"ERROR: „missing” to jedno z: {', '.join(GAPS)} (albo puste = dowolny brak)."
    size = max(1, min(int(page_size), PAGE_MAX))
    page = max(1, int(page))
    store = hub.get_store()
    try:
        parts = await store.list_parts()
    except StoreError as exc:
        return f"ERROR: magazyn nie odpowiada: {exc}"
    try:
        waiting = {q["part_id"] for q in QuestionBook(hub.get_settings().hub_db_path).rows("open", limit=1000)
                   if str(q["source"]).startswith("ext:") and q["part_id"]}
    except Exception:  # noqa: BLE001 — no questions table yet: nothing waits
        waiting = set()
    rows = []
    for part in sorted(parts, key=lambda p: p.id or 0):
        if part.id is None or part.id in waiting:
            continue
        if part.section is None or part.section.id != PARTS_SECTION_ID:
            continue
        gaps = gaps_of(part)
        if gaps and (not want or want in gaps):
            rows.append((part, gaps))
    total = len(rows)
    pages = max(1, math.ceil(total / size))
    head = f"Strona {page} z {pages}, razem {total}"
    chunk = rows[(page - 1) * size: page * size]
    if not chunk:
        return head + ("\nNie ma części do uzupełnienia." if total == 0 else "\nTa strona jest pusta — nie ma tylu stron.")
    lines = [head]
    for part, gaps in chunk:
        label = part.labels[0] if part.labels else "—"
        lines.append(" · ".join([
            f"#{part.id} {label} {part.name}", part.mpn or "—", part.manufacturer or "—",
            part.category.label if part.category else "—",
            "brak: " + ", ".join(GAPS[g] for g in gaps)]))
    if page < pages:
        more = f', missing="{want}"' if want else ""
        lines.append(f"Następna strona: parts_to_complete(page={page + 1}{more})")
    return "\n".join(lines)


# --- propose_part_fix ------------------------------------------------------------------------


def _caller(ctx: Context) -> dict[str, Any] | None:
    """The ACTIVE key that made this very request, from the header the wrapper set."""
    headers = ctx.headers
    raw = headers.get(KEY_HEADER) if headers is not None else None
    if not raw or not str(raw).isdigit():
        return None
    return AgentKeys(hub.get_settings().hub_db_path).active(int(raw))


def _http(value: Any) -> bool:
    text = str(value or "")
    return text.startswith(("http://", "https://")) and " " not in text and len(text) > 8


async def propose_part_fix(part: int, changes: dict[str, Any], source_url: str, note: str = "",
                           *, ctx: Context) -> str:
    """Zaproponuj poprawki karty jednej części. NIC się nie zmienia od razu: człowiek zobaczy
    propozycję w hubie (na karcie części i w czacie) i wybierze „Zrób” albo „Nie”.

    Args:
        part: numer części (#id) z parts_to_complete() albo search_parts().
        changes: co najmniej jedno z: name, what, mpn, manufacturer, package, mount (SMD/THT),
            category, params (pola karty); datasheet_url (adres http/https); shops (do 5 pozycji
            {"shop": "TME", "url": "https://…", "sku": "…"}); substitutes (do 10 krótkich tekstów).
        source_url: skąd wzięłaś/wziąłeś dane (adres http/https) — człowiek go zobaczy.
        note: krótka uwaga do człowieka (może być pusta).
    """
    key = _caller(ctx)
    if key is None:
        return "ERROR: " + UNAUTHORIZED + "."
    if key["scope"] != "propose":
        return "ERROR: ten klucz jest tylko do odczytu — nie może składać propozycji."
    if not isinstance(changes, dict) or not changes:
        return "ERROR: „changes” to obiekt z co najmniej jedną zmianą: " + ", ".join(CARD_FIX_KEYS) + "."
    foreign = sorted(set(changes) - set(CARD_FIX_KEYS))
    if foreign:
        return f"ERROR: nieznane pola zmiany: {', '.join(foreign)}. Dozwolone: {', '.join(CARD_FIX_KEYS)}."
    if not _http(source_url):
        return "ERROR: „source_url” jest wymagany i musi być adresem http:// albo https://."
    if len(source_url) > SOURCE_MAX:
        return f"ERROR: „source_url” jest za długi (najwyżej {SOURCE_MAX} znaków)."
    if get_inventory_store() != "sqlite":
        return "ERROR: propozycje działają tylko na własnej bazie huba."
    deps = hub.get_questions_deps()
    kind = lookup_kind("card_fix")
    try:
        checked = await kind.check(deps.action_context("pl"), {**changes, "part": f"#{int(part)}", "by": key["name"]})
    except (ActionError, StoreError) as exc:
        return f"ERROR: nie da się tego zaproponować: {exc}"
    pid = int(str(checked.params["part"]).lstrip("#"))
    thing = {"kind": "part", "ref": pid, "code": f"#{pid}"}
    book = deps.book
    source = f"ext:{key['id']}"
    open_rows = book.rows("open", limit=1000)
    if sum(1 for q in open_rows if q["source"] == source) >= OPEN_PER_KEY:
        return (f"ERROR: czeka już {OPEN_PER_KEY} Twoich propozycji — poczekaj, aż człowiek na nie odpowie.")
    if len(open_rows) >= OPEN_MAX:
        return f"ERROR: czeka już {OPEN_MAX} pytań w hubie — spróbuj później."
    for earlier in open_rows:
        if (earlier["source"].startswith("ext:") and earlier["action"] and earlier["action"]["kind"] == "card_fix"
                and earlier["part_id"] == pid and _same(earlier["action"]["params"], checked.params)):
            return f"ERROR: ta sama propozycja już czeka na człowieka (#{earlier['id']}). Nie wysyłaj jej drugi raz."
    name = " ".join(str(checked.lines[0]).split())
    question = _question(key["name"], pid, name, source_url)
    lines = [str(line)[:200] for line in checked.lines]
    extra = " ".join(str(note or "").split())
    if extra:
        lines.append("Uwaga agenta: " + (extra if len(extra) <= NOTE_MAX else extra[: NOTE_MAX - 1] + "…"))
    lines.append("Źródło: " + source_url)
    action = {"kind": "card_fix", "params": checked.params, "title": checked.title, "lines": lines,
              "reason": f"Propozycja agenta zewnętrznego: {key['name']} (klucz {key['prefix']})",
              "key": key["id"], "asked_at": now_iso(), "source_url": source_url}
    try:
        q = book.add(text=question, answers=["Zrób", "Nie"], allow_other=False, confirms=None, action=action,
                     things=[thing], source=source, job_id=None)
    except QuestionError as exc:  # pragma: no cover — book.add does not refuse
        return f"ERROR: {exc.detail}"
    return (f"Propozycja #{q['id']} zapisana i czeka na decyzję człowieka („Zrób” / „Nie”). Nic w magazynie "
            "jeszcze się nie zmieniło. Nie wysyłaj jej ponownie.")


def get_inventory_store() -> str:
    return hub.get_settings().inventory_store


def _same(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """Same proposal: the same changes (who sent it does not matter)."""
    def core(params: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in params.items() if k != "by"}

    return core(old) == core(new)


def _question(key_name: str, pid: int, part_line: str, source: str) -> str:
    """„Propozycja od „<klucz>”: poprawić kartę #id <nazwa>? Źródło: <adres>”, within 300 characters."""
    name = part_line.split(" · #")[0]  # `part_label`: "name · #126 · P412"
    head = f"Propozycja od „{key_name[:60]}”: poprawić kartę #{pid} "
    tail = f"? Źródło: {source}"
    room = 300 - len(head) - len(tail)
    name = name if len(name) <= max(room, 10) else name[: max(room, 10) - 1] + "…"
    return (head + name + tail)[:300]


# --- the servers and the door -----------------------------------------------------------------


def build_server(scope: str) -> MCPServer:
    """One server per scope; the tools are the hub's own functions, registered here only."""
    ext = MCPServer(name="hobbylab-hub", version=__version__, instructions=INSTRUCTIONS)
    for fn in READ_TOOLS:
        ext.add_tool(fn)
    ext.add_tool(hub.part_photos, structured_output=False)  # text and images, like on /mcp/
    ext.add_tool(parts_to_complete)
    if scope == "propose":
        ext.add_tool(propose_part_fix)
    return ext


def _reply(status: int, text: str, extra: list[tuple[bytes, bytes]] | None = None) -> Any:
    async def send_it(send: Any) -> None:
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain; charset=utf-8"), *(extra or [])]})
        await send({"type": "http.response.body", "body": text.encode()})

    return send_it


def address_of(scope: dict[str, Any], headers: dict[bytes, bytes]) -> str:
    """The caller's address for the bad-key lockout.

    X-Real-IP first (the proxy sets it to the connecting address), else the LAST X-Forwarded-For
    entry (the one the proxy appended), else the socket's. The first X-Forwarded-For entry comes
    from the client, so a caller could change it on every try and dodge the lockout.
    """
    real = headers.get(b"x-real-ip", b"").decode(errors="replace").strip()
    if real:
        return real[:64]
    forwarded = headers.get(b"x-forwarded-for", b"").decode(errors="replace").split(",")[-1].strip()
    if forwarded:
        return forwarded[:64]
    client = scope.get("client")
    return str(client[0]) if client else "?"


def mount(app: Any, settings: Any) -> None:
    """Mount `/agent-mcp` on the app and register the session managers for its lifespan."""
    from mcp.server.transport_security import TransportSecuritySettings

    servers = {name: build_server(name) for name in ("read", "propose")}
    asgi_apps = {
        name: server.streamable_http_app(
            streamable_http_path="/", stateless_http=True, json_response=True,
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
        for name, server in servers.items()
    }
    app.state.agent_mcp_managers = [server.session_manager for server in servers.values()]
    ready = {"migrated": False}
    retry = [(b"retry-after", b"60")]

    async def door(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await send({"type": "websocket.close"} if scope["type"] == "websocket" else {"type": "http.response.start", "status": 404, "headers": []})
            return
        if not ready["migrated"]:
            app.state.store.migrate()
            ready["migrated"] = True
        keys = AgentKeys(settings.hub_db_path)
        raw_headers = list(scope.get("headers") or [])
        headers = dict(raw_headers)
        address = address_of(scope, headers)
        if keys.address_locked(address):
            await _reply(429, TOO_MANY, [(b"retry-after", b"600")])(send)
            return
        auth = headers.get(b"authorization", b"").decode(errors="replace")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        key = keys.lookup(token) if token else None
        if key is None:
            if token and keys.bad_key(address):
                await _reply(429, TOO_MANY, [(b"retry-after", b"600")])(send)
            else:
                await _reply(401, UNAUTHORIZED)(send)
            return
        if keys.over_rate(key["id"]):
            await _reply(429, TOO_MANY, retry)(send)
            return
        keys.touch(key["id"])
        clean = [(k, v) for k, v in raw_headers if k.lower() not in (b"authorization", KEY_HEADER.encode())]
        clean.append((KEY_HEADER.encode(), str(key["id"]).encode()))
        await asgi_apps[key["scope"]]({**scope, "headers": clean}, receive, send)

    app.mount("/agent-mcp", door)
