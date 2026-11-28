"""Changes the chat assistant may propose: "propose → confirm → execute → undo".

The model never writes to the inventory. It can only call the tool
`propose_action(kind, …)`; the server then checks the parameters against the
inventory, builds the card's title and lines itself (the model's wording never
reaches the card) and stores the proposal as `pending`. Nothing is written
until the person taps "Zrób" (`POST …/proposals/{id}/confirm`). Then the
parameters are checked again against the inventory as it is now, and the kind
executes with the same functions the web UI's own buttons call, inside ONE
history batch — so the whole card is one entry in History, undone by one tap.
A failure half-way undoes what the batch already wrote (all or nothing).

How to add a kind
-----------------
Write one subclass of `ActionKind` below and decorate it with `@register`:

* `name` — the word the model passes as `kind` (also stored on the card);
* `summary` — one line for the model: what the kind does and when to use it;
* `params` — `{name: Param(json_type, description)}`; the `propose_action`
  tool schema is generated from these, so the model sees them at once.
  A parameter shared by several kinds (`part`, `n`) must keep one type;
* `required` — the parameter names that must be given;
* `needs_careful` — True when a fast model must hand the question to the
  careful tier before proposing it (corrections of a card, screen notes);
  `handup_reason` is the reason shown when that happens;
* `can_undo` — False when the change has no undo (then `undo` is never called);
* `async check(ctx, raw) -> Checked` — validate and normalise the raw
  parameters (ids, not free text), raise `ActionError` with a plain reason
  otherwise, and build the title and lines in `ctx.lang` with `ctx.t(pl, en)`.
  `check` must accept its own normalised output: it runs again at confirm;
* `async execute(ctx, params) -> Result` — do it through `ctx.store` (its
  actor is "agent"), with the functions the UI's endpoints use; never delete;
* `async undo(ctx, proposal) -> str` — the default undoes the history batch,
  override only to say something more useful after it. A kind whose change is
  NOT in the history (a project line) returns `Result(handle=…)` from
  `execute`; the handle is stored on the card and comes back in
  `proposal["handle"]` for its own `undo`, which must refuse (ActionError)
  when it cannot be done safely.

A kind that must not leave a card (the note about a screen when GitHub is not
set) raises `NoCard`: nothing is stored as a card, the text goes back to the
model as an ordinary result.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

from . import app_settings, chat_issue
from .chat_store import ChatStore, now_iso
from .store import Accuracy, StoreError, StoreNotFound, StoreRefused, one_action

logger = logging.getLogger(__name__)

PROPOSAL_TTL_S = 1800
PUT_BACK_MAX = 1000


class ActionError(Exception):
    """The action is impossible or its parameters are wrong; the message is
    plain language in the card's language (the model reads it too)."""


class NothingToChange(ActionError):
    """The proposed change equals the current state (a kind may still have other changes)."""


class NoCard(ActionError):
    """The proposal needs no card: the text says what was done instead (it goes
    back to the model as an ordinary result). At confirm time the same refusal
    just fails the card."""


class ProposalMissing(Exception):
    """No such card in this conversation (HTTP 404)."""


class ProposalConflict(Exception):
    """The card is not in a state that allows this (HTTP 409)."""


@dataclass(frozen=True)
class Param:
    type: str  # JSON schema type: string | integer | number | boolean
    description: str
    enum: tuple[str, ...] = ()  # the only accepted values, when there is a closed list


@dataclass
class Checked:
    params: dict[str, Any]  # normalised: ids, numbers
    title: str
    lines: list[str]


@dataclass
class Result:
    text: str
    url: str = ""
    handle: Any = None  # JSON-able: what a kind outside the history needs to undo itself


@dataclass
class ActionContext:
    """What a kind may use. The engine builds it (`ChatEngine.action_context`)
    with every field filled; tests and small callers may leave the rest empty."""

    store: Any  # the inventory store, actor "agent"
    lang: str = "pl"
    extra: dict[str, Any] = field(default_factory=dict)  # for kinds that need more
    hub_db_path: Path | str | None = None  # the hub's own database (projects, notes)
    chat: ChatStore | None = None  # conversations, messages, locally kept notes
    github: Callable[[str], Any] | None = None  # token -> client with `create_issue`
    chat_settings: dict[str, Any] = field(default_factory=dict)  # issue_repo, issue_labels
    conversation_id: int | None = None
    # The user message being answered: its stored screen context goes into a
    # note about the screen.
    source_message_id: int | None = None

    def t(self, pl: str, en: str) -> str:
        return en if self.lang == "en" else pl

    def board(self) -> Any:
        """The projects of the hub (they are not part of the inventory store)."""
        from .projects import ProjectBoard

        if self.hub_db_path is None:
            raise ActionError(self.t("Projekty są niedostępne.", "Projects are not available."))
        return ProjectBoard(self.hub_db_path)


class ActionKind:
    name: ClassVar[str] = ""
    summary: ClassVar[str] = ""
    params: ClassVar[dict[str, Param]] = {}
    required: ClassVar[tuple[str, ...]] = ()
    needs_careful: ClassVar[bool] = False
    handup_reason: ClassVar[str] = "careful action"
    can_undo: ClassVar[bool] = True

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        raise NotImplementedError

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        raise NotImplementedError

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        return ctx.t("Cofnięte.", "Undone.")


REGISTRY: dict[str, ActionKind] = {}
# Kinds that only a specific door may create (an external agent's proposal): they run, undo and are
# re-checked like the others but are NOT in REGISTRY, so the chat's `propose_action` tool and
# `ask_question` can never name them.
EXTERNAL_KINDS: dict[str, ActionKind] = {}


def lookup_kind(name: Any) -> ActionKind | None:
    """A kind by name from the registry or from the door-only kinds."""
    return REGISTRY.get(str(name or "")) or EXTERNAL_KINDS.get(str(name or ""))


def register(cls: type[ActionKind]) -> type[ActionKind]:
    """Add a kind to the registry (one instance per kind)."""
    if not cls.name or cls.name in REGISTRY:
        raise ValueError(f"action kind {cls.name!r} is empty or already registered")
    REGISTRY[cls.name] = cls()
    return cls


def register_external(cls: type[ActionKind]) -> type[ActionKind]:
    if not cls.name or cls.name in REGISTRY or cls.name in EXTERNAL_KINDS:
        raise ValueError(f"action kind {cls.name!r} is empty or already registered")
    EXTERNAL_KINDS[cls.name] = cls()
    return cls


# --- shared helpers for kinds --------------------------------------------------------


def clean(text: Any, limit: int = 120) -> str:
    """One line of at most `limit` characters."""
    out = " ".join(str(text if text is not None else "").split())
    return out if len(out) <= limit else out[: limit - 1] + "…"


def part_label(part: Any) -> str:
    """The house rule: name · #id · P-numbers, so the thing can be taken out of its box."""
    bits = [clean(part.name, 80), f"#{part.id}"]
    if part.labels:
        bits.append(", ".join(part.labels))
    return " · ".join(bits)


def boxes_of(part: Any) -> str:
    codes = [e.location.code for e in part.stock
             if e.location is not None and e.location.known and not e.location.mounted]
    return ", ".join(dict.fromkeys(codes))


def whole_number(ctx: ActionContext, raw: dict[str, Any], key: str, lo: int, hi: int) -> int:
    value = raw.get(key)
    if isinstance(value, bool):
        value = None
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = None
    if number is None or number != int(number):
        raise ActionError(ctx.t(f"„{key}” musi być liczbą całkowitą.", f"'{key}' must be a whole number."))
    number = int(number)
    if not lo <= number <= hi:
        raise ActionError(ctx.t(f"„{key}” musi być od {lo} do {hi}.", f"'{key}' must be from {lo} to {hi}."))
    return number


async def resolve_part(ctx: ActionContext, wanted: Any) -> Any:
    """A part by "#126", "126", "P412", a unit "A5" or its exact name — the same
    forgiving lookup the assistant's MCP tools use."""
    from .mcp_server import _find_part

    text = str(wanted if wanted is not None else "").strip()
    if not text:
        raise ActionError(ctx.t("Brak części („part”).", "No part given ('part')."))
    try:
        found = await _find_part(ctx.store, text)
    except StoreError as exc:
        raise ActionError(ctx.t(f"Magazyn nie odpowiada: {exc}", f"The inventory did not answer: {exc}")) from exc
    if found is None:
        raise ActionError(ctx.t(
            f"Nie wiem, o którą część chodzi: „{clean(text, 60)}”. Podaj #numer, numer torebki albo dokładną nazwę. "
            "Może to rzecz w kolejce Do dodania albo zdjęcie — sprawdź hub_lookup.",
            f"Unknown part '{clean(text, 60)}'. Give its #id, bag number or exact name. "
            "It may be a thing in the Add queue or a bench photo — check hub_lookup.",
        ))
    return found


def exact_entries(part: Any) -> list[Any]:
    return [e for e in part.stock if e.accuracy is Accuracy.EXACT]


def counted(part: Any) -> float:
    return sum(float(e.amount or 0) for e in exact_entries(part))


def pieces(ctx: ActionContext, n: float) -> str:
    return ctx.t(f"{n:g} szt.", f"{n:g} pc." if n == 1 else f"{n:g} pcs")


# --- the two reference kinds ---------------------------------------------------------

PART_PARAM = Param("string", "The part: '#126' (its id), 'P412' (bag number), a unit number like 'A5', or its exact name.")
N_PARAM = Param("number", "A number. take/put_back: whole pieces, at least 1. set_quantity: the amount, 0 or "
                          "more (leave it out for mode 'some').")
MODE_PARAM = Param("string", "How the amount is known: exact (counted), approx (about n) or some (just 'there are some', no n).",
                   ("exact", "approx", "some"))
BOX_PARAM = Param("string", "The box or compartment: its location code as the hub shows it (the box's letters and "
                            "number; a compartment adds '/' and its number) or its exact name. Take it from a tool "
                            "result or the screen note, never invent one. A box that has compartments needs one named.")
FROM_BOX_PARAM = Param("string", "Only when the part lies in several boxes: the code of the box to move it from.")
NAME_PARAM = Param("string", "New name of the part.")
WHAT_PARAM = Param("string", "New description (a sentence or two); empty clears it.")
MPN_PARAM = Param("string", "New manufacturer part number.")
MANUFACTURER_PARAM = Param("string", "New manufacturer.")
PACKAGE_PARAM = Param("string", "New package, e.g. 'TO-92' or 'SOIC-8'.")
MOUNT_PARAM = Param("string", "Mounting: SMD, THT, or empty for unknown.", ("SMD", "THT", ""))
CATEGORY_PARAM = Param("string", "An existing category: '#12' (id), its name, or a path like 'Czujniki → PIR'.")
PARAMS_PARAM = Param("string", "The free-text parameters line, e.g. '3.3 V, 20 mA'; empty clears it.")
TEXT_PARAM = Param("string", "add_note: the line to add to the part's notes. screen_note: the person's own sentence "
                             "about the screen.")
PROJECT_PARAM = Param("string", "The project: 'PR3', its number, or its name.")
WANTED_PARAM = Param("string", "What the line asks for, e.g. 'NE555'; defaults to the part's name when 'part' is given.")
QTY_PARAM = Param("number", "How many (more than 0; default 1).")


@register
class Take(ActionKind):
    """'Took N' — N taps of the card's "Wziąłem 1" (`warsztat_edit.take_one`)."""

    name = "take"
    summary = "The person took pieces of a part out of the inventory: lower its counted quantity by n."
    params = {"part": PART_PARAM, "n": N_PARAM}
    required = ("part", "n")

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        part = await resolve_part(ctx, raw.get("part"))
        n = whole_number(ctx, raw, "n", 1, 100000)
        entries = exact_entries(part)
        if not entries:
            raise ActionError(ctx.t(
                "Wziąć można tylko część z ilością liczoną co do sztuki — ta ma ilość przybliżoną albo nie ma jej na stanie.",
                "Taking works only for a part counted piece by piece — this one is approximate or not in stock.",
            ))
        free = sum(float(e.amount or 0) for e in entries if not e.mounted)
        if n > free:
            raise ActionError(ctx.t(
                f"Na stanie jest {free:g} szt. (wolnych), nie da się wziąć {n}.",
                f"Only {free:g} free piece(s) in stock, cannot take {n}.",
            ))
        total = counted(part)
        lines = [part_label(part), ctx.t(f"Ilość: {total:g} → {total - n:g}", f"Quantity: {total:g} → {total - n:g}")]
        where = boxes_of(part)
        if where:
            lines.append(ctx.t(f"Pudełko: {where}", f"Box: {where}"))
        return Checked({"part": f"#{part.id}", "n": n},
                       ctx.t(f"Wziąć {pieces(ctx, n)}", f"Take {pieces(ctx, n)}"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import take_one

        part_id = int(str(params["part"]).lstrip("#"))
        for _ in range(int(params["n"])):
            await take_one(ctx.store, part_id)
        return Result(await _stock_text(ctx, part_id, ctx.t("Zrobione.", "Done.")))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        return await _stock_text(ctx, int(str(proposal["params"]["part"]).lstrip("#")), ctx.t("Cofnięte.", "Undone."))


@register
class PutBack(ActionKind):
    """'Put back N' — N taps of "Odłożyłem 1" (`warsztat_edit.put_back_one`)."""

    name = "put_back"
    summary = "The person put pieces of a part back: raise its counted quantity by n."
    params = {"part": PART_PARAM, "n": N_PARAM}
    required = ("part", "n")

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        part = await resolve_part(ctx, raw.get("part"))
        n = whole_number(ctx, raw, "n", 1, PUT_BACK_MAX)
        if not exact_entries(part):
            raise ActionError(ctx.t(
                "Odłożyć można tylko część z ilością liczoną co do sztuki — ta ma ilość przybliżoną albo nie ma jej na stanie.",
                "Putting back works only for a part counted piece by piece — this one is approximate or not in stock.",
            ))
        total = counted(part)
        lines = [part_label(part), ctx.t(f"Ilość: {total:g} → {total + n:g}", f"Quantity: {total:g} → {total + n:g}")]
        where = boxes_of(part)
        if where:
            lines.append(ctx.t(f"Pudełko: {where}", f"Box: {where}"))
        return Checked({"part": f"#{part.id}", "n": n},
                       ctx.t(f"Odłożyć {pieces(ctx, n)}", f"Put back {pieces(ctx, n)}"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import put_back_one

        part_id = int(str(params["part"]).lstrip("#"))
        for _ in range(int(params["n"])):
            await put_back_one(ctx.store, part_id)
        return Result(await _stock_text(ctx, part_id, ctx.t("Zrobione.", "Done.")))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        return await _stock_text(ctx, int(str(proposal["params"]["part"]).lstrip("#")), ctx.t("Cofnięte.", "Undone."))


async def _stock_text(ctx: ActionContext, part_id: int, head: str) -> str:
    try:
        part = await ctx.store.get_part(part_id, full=False)
    except StoreError:
        return head
    return head + " " + ctx.t(f"Stan: {pieces(ctx, counted(part))}", f"Stock: {pieces(ctx, counted(part))}")


# --- shared helpers for the kinds below ------------------------------------------------


def fold(text: Any) -> str:
    """Case, diacritics and spacing aside: for matching names the person types."""
    raw = unicodedata.normalize("NFKD", str(text or "").casefold().replace("ł", "l"))
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def text_field(ctx: ActionContext, raw: Any, what: str, limit: int, *, multiline: bool = False) -> str:
    """Free text typed by the person (or written by the model): controls out, trimmed, bounded."""
    value = str(raw if raw is not None else "")
    if multiline:
        value = chat_issue.sentence_text(value)
    else:
        value = chat_issue.one_line(value, limit + 1)
    if len(value) > limit:
        raise ActionError(ctx.t(f"„{what}” jest za długie (najwyżej {limit} znaków).",
                                f"'{what}' is too long (at most {limit} characters)."))
    return value


def number_field(ctx: ActionContext, raw: dict[str, Any], key: str, lo: float, hi: float) -> float:
    value = raw.get(key)
    if isinstance(value, bool) or value is None:
        number = None
    else:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = None
    if number is None or number != number or number in (float("inf"), float("-inf")):
        raise ActionError(ctx.t(f"„{key}” musi być liczbą.", f"'{key}' must be a number."))
    if not lo <= number <= hi:
        raise ActionError(ctx.t(f"„{key}” musi być od {num(lo)} do {num(hi)}.",
                                f"'{key}' must be from {num(lo)} to {num(hi)}."))
    return number


def num(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:.6g}"


def quoted(ctx: ActionContext, text: str, limit: int = 80) -> str:
    shown = clean(text, limit)
    return f'"{shown}"' if ctx.lang == "en" else f"„{shown}”"


def blank(ctx: ActionContext) -> str:
    return ctx.t("(puste)", "(empty)")


def part_id_of(params: dict[str, Any]) -> int:
    return int(str(params["part"]).lstrip("#"))


# --- place ----------------------------------------------------------------------------------


def cells_of(box: Any) -> list[Any]:
    """The compartments a box was created with (the box creator's layout); [] = none.
    Same rule as the UI's `cellsOf`."""
    try:
        data = json.loads(box.layout) if box.layout else None
    except ValueError:
        return []
    cells = data.get("cells") if isinstance(data, dict) else None
    return cells if isinstance(cells, list) else []


def is_bag_box(box: Any, codes: list[Any]) -> bool:
    """A collecting container for bags (ADR-043): found by the label on the bag, so it needs
    no compartment. Same rule as the UI's `isBagBox`."""
    found = re.match(r"[A-Za-z]+", box.code.split("/")[-1])
    letters = found.group(0).upper() if found else ""
    return bool(letters) and any(isinstance(c, dict) and c.get("bags") and c.get("code") == letters for c in codes)


def _slot_order(code: str) -> tuple:
    return tuple((0, int(b), "") if b.isdigit() else (1, 0, b) for b in code.split("/"))


def find_location(ctx: ActionContext, locations: list[Any], wanted: Any, key: str) -> Any:
    """One existing box or compartment from a code ("A/A3/07"), a name, a "#id" or an
    id. Never creates one; an unknown or ambiguous name is an error that says what exists."""
    by_id = {loc.id: loc for loc in locations}
    if isinstance(wanted, bool):
        wanted = None
    if isinstance(wanted, (int, float)) and wanted == int(wanted):
        found = by_id.get(int(wanted))
        if found is not None:
            return found
        wanted = str(int(wanted))
    text = " ".join(str(wanted if wanted is not None else "").split())
    if not text:
        raise ActionError(ctx.t(f"Brak pudełka („{key}”).", f"No box given ('{key}')."))
    if text.startswith("#") and text[1:].isdigit() and int(text[1:]) in by_id:
        return by_id[int(text[1:])]
    target = re.sub(r"\s*(?:/|›|→|>)\s*", "/", text).casefold()
    hits = [loc for loc in locations if target in {loc.code.casefold(), loc.label.casefold().replace(" → ", "/")}]
    if not hits:
        hits = [loc for loc in locations if loc.name.casefold() == target]
    if not hits:
        hits = [loc for loc in locations if loc.code.rsplit("/", 1)[-1].casefold() == target]
    if not hits and text.isdigit() and int(text) in by_id:
        hits = [by_id[int(text)]]
    if len(hits) == 1:
        return hits[0]
    codes = sorted((loc.code for loc in locations), key=_slot_order)
    if hits:
        shown = ", ".join(sorted((loc.code for loc in hits), key=_slot_order)[:6])
        raise ActionError(ctx.t(f"„{clean(text, 40)}” pasuje do kilku miejsc: {shown}. Podaj pełny kod.",
                                f"'{clean(text, 40)}' matches several places: {shown}. Give the full code."))
    near = difflib.get_close_matches(text.upper(), codes, n=5, cutoff=0.4) or codes[:6]
    shown = ", ".join(near)
    raise ActionError(ctx.t(
        f"Nie ma pudełka „{clean(text, 40)}”. Pudełek nie zakładam. Są na przykład: {shown}.",
        f"There is no box '{clean(text, 40)}'. I do not create boxes. For example: {shown}."))


def where_text(ctx: ActionContext, loc: Any | None, by_id: dict[Any, Any]) -> str:
    if loc is None:
        return ctx.t("„luzem”", '"loose"')
    parent = by_id.get(loc.parent_id)
    name = f"{parent.name} › {loc.name}" if parent is not None and parent.layout else loc.name
    return f"{loc.code} ({clean(name, 60)})"


@register
class Place(ActionKind):
    """Put a part into a box or compartment, or move it — what the card's "Włóż"/"Przenieś"
    does (`warsztat_edit.assign_box`, then the sorting plan forgets the part)."""

    name = "place"
    summary = ("Put a part into a box or compartment, or move it to another one. "
               "Never creates boxes; a box with compartments needs a compartment code.")
    params = {"part": PART_PARAM, "box": BOX_PARAM, "from_box": FROM_BOX_PARAM}
    required = ("part", "box")

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from .inventory_admin import settings as inventory_settings
        from .recovery import ROOT as RECOVERY_ROOT

        part = await resolve_part(ctx, raw.get("part"))
        locations = await ctx.store.list_locations()
        by_id = {loc.id: loc for loc in locations}
        target = find_location(ctx, locations, raw.get("box"), "box")
        if target.path and target.path[0] == RECOVERY_ROOT:
            raise ActionError(ctx.t(
                "To miejsce odzysku — wypełnia je ekran Odzysk, nie czat. Podaj zwykłe pudełko.",
                "That is a recovery slot — the Recovery screen fills those, not the chat. Name a normal box."))
        parent = by_id.get(target.parent_id)
        is_cell = parent is not None and bool(parent.layout)
        codes = (await inventory_settings(ctx.store)).get("box_codes") or []
        if not is_cell and cells_of(target) and not is_bag_box(target, codes):
            used = {e.location.id for p in await ctx.store.list_parts() for e in p.stock
                    if e.location is not None and e.location.id is not None}
            free = sorted((loc.code for loc in locations if loc.parent_id == target.id and loc.id not in used),
                          key=_slot_order)
            if free:
                tail = ", ".join(free[:5]) + ("…" if len(free) > 5 else "")
                hint = ctx.t(f"Wolne przegródki: {tail}.", f"Free compartments: {tail}.")
            else:
                hint = ctx.t("Wszystkie przegródki są zajęte.", "Every compartment is taken.")
            raise ActionError(ctx.t(
                f"Pudełko {target.code} ma przegródki — powiedz, do której włożyć. {hint} "
                "Przegródki nie wybieram sam: zapytaj osobę.",
                f"Box {target.code} has compartments — say which one. {hint} "
                "I do not pick a compartment myself: ask the person."))
        placed = [e for e in part.stock if e.location is not None and e.location.id is not None
                  and not e.location.mounted]
        placed_ids = list(dict.fromkeys(e.location.id for e in placed))
        if target.id in placed_ids:
            raise ActionError(ctx.t(f"Ta część już jest w {target.code}.", f"This part is already in {target.code}."))
        source: Any = None
        if raw.get("from_box") not in (None, ""):
            source = find_location(ctx, locations, raw.get("from_box"), "from_box")
            if source.id not in placed_ids:
                lying = ", ".join(by_id[i].code for i in placed_ids) or ctx.t("nigdzie w pudełku", "in no box")
                raise ActionError(ctx.t(
                    f"Ta część nie leży w {source.code}. Leży: {lying}.",
                    f"This part does not lie in {source.code}. It lies: {lying}."))
        elif len(placed_ids) == 1:
            source = by_id[placed_ids[0]]  # the UI's "Przenieś": a move from where it lies
        elif len(placed_ids) > 1:
            lying = ", ".join(by_id[i].code for i in placed_ids)
            raise ActionError(ctx.t(
                f"Ta część leży w kilku pudełkach ({lying}) — z którego ją przenieść? Podaj „from_box”.",
                f"This part lies in several boxes ({lying}) — move it from which one? Give 'from_box'."))
        lines = [
            part_label(part),
            ctx.t("Z: ", "From: ") + where_text(ctx, source, by_id) + ctx.t(" → Do: ", " → To: ")
            + where_text(ctx, target, by_id),
        ]
        if target.full:
            lines.append(ctx.t("Uwaga: to pudełko jest oznaczone jako pełne.", "Note: this box is marked full."))
        params: dict[str, Any] = {"part": f"#{part.id}", "box": target.id}
        if source is not None:
            params["from_box"] = source.id
        word = ("Przenieść do" if source is not None else "Włożyć do", "Move to" if source is not None else "Put into")
        return Checked(params, ctx.t(f"{word[0]} {target.code}", f"{word[1]} {target.code}"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import assign_box

        part_id = part_id_of(params)
        source = params.get("from_box")
        await assign_box(ctx.store, part_id, int(params["box"]), None if source is None else int(source))
        if source is None:
            await ctx.store.drop_placements([part_id])  # the sorting plan's proposal is done
        part = await ctx.store.get_part(part_id, full=False)
        return Result(ctx.t("Zrobione.", "Done.") + " " + ctx.t("Leży: ", "Lies in: ")
                      + (boxes_of(part) or ctx.t("luzem", "loose")))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        part = await ctx.store.get_part(part_id_of(proposal["params"]), full=False)
        return ctx.t("Cofnięte.", "Undone.") + " " + ctx.t("Leży: ", "Lies in: ") + (
            boxes_of(part) or ctx.t("luzem", "loose"))


# --- set_quantity ------------------------------------------------------------------------------

QUANTITY_MODES = ("exact", "approx", "some")


def quantity_text(ctx: ActionContext, mode: str, amount: float | None) -> str:
    """The hub's wording: "7", "około 200", "jest", "nie mam"."""
    if mode == "none":
        return ctx.t("nie mam", "don't have")
    if mode == "some":
        return ctx.t("jest", "in stock")
    if mode == "approx":
        return ctx.t(f"około {num(amount or 0)}", f"about {num(amount or 0)}")
    return num(amount or 0)


def quantity_of(part: Any) -> tuple[str, float | None]:
    """(mode, amount) of a part's stock the way the card shows it."""
    from .warsztat import quantity

    q = quantity(part.stock)
    return q["k"], q["n"]


@register
class SetQuantity(ActionKind):
    """The card's "Ilość" form: exact / about / "jest" (`warsztat_edit.set_quantity`)."""

    name = "set_quantity"
    summary = "Set the quantity of a part that lies in one place: exactly n, about n, or just 'there are some'."
    params = {"part": PART_PARAM, "mode": MODE_PARAM, "n": N_PARAM}
    required = ("part", "mode")

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        part = await resolve_part(ctx, raw.get("part"))
        mode = str(raw.get("mode") or "").strip().lower()
        if mode not in QUANTITY_MODES:
            raise ActionError(ctx.t("„mode”: exact, approx albo some.", "'mode': exact, approx or some."))
        amount: float | None = None
        if mode != "some":
            if raw.get("n") is None:
                raise ActionError(ctx.t("Brakuje „n” — ile sztuk.", "Missing 'n' — how many."))
            amount = number_field(ctx, raw, "n", 0, 10_000_000)
        if len(part.stock) > 1:
            where = boxes_of(part)
            raise ActionError(ctx.t(
                "Ta część leży w kilku miejscach" + (f" ({where})" if where else "")
                + " — ilość zmienia się osobno w każdym z nich, a tego czat nie robi.",
                "This part lies in several places" + (f" ({where})" if where else "")
                + " — the amount is changed in each one separately, and the chat does not do that."))
        old_mode, old_amount = quantity_of(part)
        if part.stock:
            entry = part.stock[0]
            wanted = {"exact": Accuracy.EXACT, "approx": Accuracy.APPROX, "some": Accuracy.PRESENT}[mode]
            if entry.accuracy is wanted and float(entry.amount or 0) == float(amount or 0):
                raise ActionError(ctx.t(
                    f"Ta część już ma taką ilość ({quantity_text(ctx, old_mode, old_amount)}) — nic się nie zmieni.",
                    f"This part already has that quantity ({quantity_text(ctx, old_mode, old_amount)}) — nothing would change."))
        new_text = quantity_text(ctx, mode, amount)
        lines = [part_label(part),
                 ctx.t("Ilość: ", "Quantity: ") + f"{quantity_text(ctx, old_mode, old_amount)} → {new_text}"]
        where = boxes_of(part)
        if where:
            lines.append(ctx.t(f"Pudełko: {where}", f"Box: {where}"))
        params: dict[str, Any] = {"part": f"#{part.id}", "mode": mode}
        if amount is not None:
            params["n"] = int(amount) if amount == int(amount) else amount
        return Checked(params, ctx.t(f"Ustawić ilość: {new_text}", f"Set the quantity: {new_text}"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import set_quantity

        part_id = part_id_of(params)
        part = await ctx.store.get_part(part_id, full=False)
        # The hand-set "running low" mark is kept, as the card's own form keeps it.
        low = any(entry.low for entry in part.stock)
        n = params.get("n")
        await set_quantity(ctx.store, part_id, params["mode"], None if n is None else float(n), low)
        mode, amount = quantity_of(await ctx.store.get_part(part_id, full=False))
        return Result(ctx.t("Zrobione.", "Done.") + " " + ctx.t("Ilość: ", "Quantity: ") + quantity_text(ctx, mode, amount))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        mode, amount = quantity_of(await ctx.store.get_part(part_id_of(proposal["params"]), full=False))
        return ctx.t("Cofnięte.", "Undone.") + " " + ctx.t("Ilość: ", "Quantity: ") + quantity_text(ctx, mode, amount)


# --- mark_checked ------------------------------------------------------------------------------


@register
class MarkChecked(ActionKind):
    """The card's "Sprawdzone" (`warsztat_edit.update_fields` with checked)."""

    name = "mark_checked"
    summary = "Mark a part's card as checked (it waits for a check by the person)."
    params = {"part": PART_PARAM}
    required = ("part",)

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        part = await resolve_part(ctx, raw.get("part"))
        if not part.needs_review:
            raise ActionError(ctx.t("Ta część nie czeka na sprawdzenie — jest już sprawdzona.",
                                    "This part is not waiting for a check — it is already checked."))
        lines = [part_label(part), ctx.t("Stan: do sprawdzenia → sprawdzona", "Status: to check → checked")]
        return Checked({"part": f"#{part.id}"}, ctx.t("Oznaczyć jako sprawdzoną", "Mark as checked"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import update_fields

        await update_fields(ctx.store, part_id_of(params), {"checked": True})
        return Result(ctx.t("Zrobione. Część jest sprawdzona.", "Done. The part is checked."))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        return ctx.t("Cofnięte. Część znów czeka na sprawdzenie.", "Undone. The part waits for a check again.")


# --- edit_part -----------------------------------------------------------------------------------

MOUNTS = ("SMD", "THT", "")
# field -> (label pl, label en, limit, multiline)
EDIT_FIELDS: dict[str, tuple[str, str, int, bool]] = {
    "name": ("Nazwa", "Name", 200, False),
    "what": ("Opis", "Description", 1000, True),
    "mpn": ("Nr katalogowy", "Part number", 100, False),
    "manufacturer": ("Producent", "Manufacturer", 100, False),
    "package": ("Obudowa", "Package", 60, False),
    "mount": ("Montaż", "Mounting", 3, False),
    "category": ("Kategoria", "Category", 0, False),
    "params": ("Parametry", "Parameters", 1000, True),
}


def _category_hits(categories: list[Any], text: str) -> list[Any]:
    """Categories a typed name means: by id, else by the full path ("A → B", "A/B"), else by name."""
    if text.lstrip("#").isdigit():
        found = [c for c in categories if c.id == int(text.lstrip("#"))]
        if found:
            return found
    parts = [fold(bit) for bit in re.split(r"\s*(?:→|›|>|/)\s*", text) if bit.strip()]
    if not parts:
        return []
    by_path = [c for c in categories if [fold(x) for x in (c.path or (c.name,))] == parts]
    if by_path:
        return by_path
    if len(parts) == 1:
        return [c for c in categories if fold(c.name) == parts[0]]
    return [c for c in categories if [fold(x) for x in (c.path or (c.name,))][-len(parts):] == parts]


def category_label(category: Any) -> str:
    return " → ".join(category.path) if getattr(category, "path", None) else category.name


async def resolve_category(ctx: ActionContext, wanted: Any) -> Any:
    categories = await ctx.store.list_categories()
    if isinstance(wanted, bool):
        wanted = None
    text = " ".join(str(wanted if wanted is not None else "").split())
    hits = _category_hits(categories, text) if text else []
    if len(hits) == 1:
        return hits[0]
    key = fold(text)
    words = [w for w in re.findall(r"\w+", key) if len(w) >= 4]

    def alike(category: Any) -> bool:
        label = fold(category_label(category))
        theirs = [w for w in re.findall(r"\w+", label) if len(w) >= 4]
        return bool(key) and (key in label or fold(category.name) in key
                              or any(a[:5] == b[:5] for a in words for b in theirs))

    near = [c for c in categories if alike(c)]
    if not near and key:
        by_label = {fold(category_label(c)): c for c in categories}
        near = [by_label[k] for k in difflib.get_close_matches(key, list(by_label), n=5, cutoff=0.5)]
    shown = "; ".join(f"{category_label(c)} (#{c.id})" for c in (hits or near)[:6])
    if len(hits) > 1:
        raise ActionError(ctx.t(f"„{clean(text, 40)}” pasuje do kilku kategorii: {shown}. Podaj pełną ścieżkę albo #numer.",
                                f"'{clean(text, 40)}' matches several categories: {shown}. Give the full path or #id."))
    raise ActionError(ctx.t(
        f"Nie ma kategorii „{clean(text, 40)}”." + (f" Podobne: {shown}." if shown else "") + " Kategorii nie zakładam.",
        f"There is no category '{clean(text, 40)}'." + (f" Similar: {shown}." if shown else "") + " I do not create categories."))


@register
class EditPart(ActionKind):
    """Corrections of a part's card (`warsztat_edit.update_fields`, only the keys that change)."""

    name = "edit_part"
    summary = ("Correct a part's card: name, description, part number, manufacturer, package, mounting, "
               "category or the free-text parameters. Give only the fields that should change.")
    params = {"part": PART_PARAM, "name": NAME_PARAM, "what": WHAT_PARAM, "mpn": MPN_PARAM,
              "manufacturer": MANUFACTURER_PARAM, "package": PACKAGE_PARAM, "mount": MOUNT_PARAM,
              "category": CATEGORY_PARAM, "params": PARAMS_PARAM}
    required = ("part",)
    needs_careful = True
    handup_reason = "card correction"

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from .warsztat import PARAMS_NAME

        part = await resolve_part(ctx, raw.get("part"))
        given = [key for key in EDIT_FIELDS if raw.get(key) is not None]
        if not given:
            raise ActionError(ctx.t("Nie podano żadnego pola do zmiany.", "No field to change was given."))
        current = {
            "name": part.name, "what": part.description, "mpn": part.mpn, "manufacturer": part.manufacturer,
            "package": part.package, "mount": part.mount,
            "category": part.category.id if part.category else None,
            "params": next(((p.text or p.value) for p in part.params if p.name == PARAMS_NAME), ""),
        }
        changes: dict[str, Any] = {}
        shown: dict[str, tuple[str, str]] = {}
        for key in given:
            label_pl, label_en, limit, multiline = EDIT_FIELDS[key]
            if key == "category":
                new = await resolve_category(ctx, raw["category"])
                if new.id != current["category"]:
                    changes[key] = new.id
                    shown[key] = (category_label(part.category) if part.category else blank(ctx), category_label(new))
                continue
            if key == "mount":
                value = str(raw["mount"]).strip().upper()
                if value not in MOUNTS:
                    raise ActionError(ctx.t("„mount”: SMD, THT albo puste.", "'mount': SMD, THT or empty."))
            else:
                value = text_field(ctx, raw[key], key, limit, multiline=multiline)
                if key == "name" and not value:
                    raise ActionError(ctx.t("Nazwa nie może być pusta.", "The name cannot be empty."))
            if value != str(current[key] or "").strip():
                changes[key] = value
                shown[key] = (str(current[key] or ""), value)
        if not changes:
            raise NothingToChange(ctx.t("Karta już tak wygląda — nic się nie zmieni.",
                                        "The card already looks like that — nothing would change."))
        lines = [part_label(part)]
        for key, (old, new) in shown.items():
            label = ctx.t(EDIT_FIELDS[key][0], EDIT_FIELDS[key][1])
            lines.append(f"{label}: {quoted(ctx, old) if old else blank(ctx)} → {quoted(ctx, new) if new else blank(ctx)}")
        return Checked({"part": f"#{part.id}", **changes}, ctx.t("Poprawić kartę części", "Correct the part's card"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import update_fields

        changes = {k: v for k, v in params.items() if k in EDIT_FIELDS}
        await update_fields(ctx.store, part_id_of(params), changes)
        return Result(ctx.t("Zrobione. Karta poprawiona.", "Done. The card is corrected."))


# --- add_note --------------------------------------------------------------------------------------

NOTE_MAX = 1000


@register
class AddNote(ActionKind):
    """Adds a line to the part's "Uwagi" (there is no append function: the field is rewritten
    with the old text and the new line, through `warsztat_edit.update_fields`)."""

    name = "add_note"
    summary = "Add a line to the part's notes (its 'Uwagi'); the old notes stay."
    params = {"part": PART_PARAM, "text": TEXT_PARAM}
    required = ("part", "text")

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        part = await resolve_part(ctx, raw.get("part"))
        text = text_field(ctx, raw.get("text"), "text", NOTE_MAX, multiline=True)
        if not text:
            raise ActionError(ctx.t("Notatka jest pusta.", "The note is empty."))
        lines = [part_label(part), ctx.t("Dopisać do uwag: ", "Add to the notes: ") + quoted(ctx, text, 160)]
        return Checked({"part": f"#{part.id}", "text": text}, ctx.t("Dopisać uwagę do części", "Add a note to the part"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import update_fields

        part_id = part_id_of(params)
        part = await ctx.store.get_part(part_id, full=False)
        old = (part.notes or "").strip()
        combined = f"{old}\n{params['text']}" if old else str(params["text"])
        await update_fields(ctx.store, part_id, {"notes": combined})
        return Result(ctx.t("Zrobione. Uwaga dopisana.", "Done. Note added."))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        return ctx.t("Cofnięte. Uwagi jak przedtem.", "Undone. The notes are as before.")


# --- card_fix (an external agent's proposal; NOT in REGISTRY) ------------------------------------------

CARD_FIX_KEYS = (*EDIT_FIELDS, "datasheet_url", "shops", "substitutes")
SHOPS_MAX = 5
SUBSTITUTES_MAX = 10
_HTTP = re.compile(r"^https?://[^\s/?#]+[^\s]*$", re.IGNORECASE)


@register_external
class CardFix(ActionKind):
    """Several corrections of one part's card proposed by an external agent (ADR-049): the card
    fields of `edit_part`, a datasheet link (a file of kind "datasheet", the P8D.1 way), shop offers
    and substitutes (a line in the notes). Reachable only through `propose_part_fix`."""

    name = "card_fix"
    summary = "Correct a part's card, add its datasheet link, shop offers and substitutes (an external agent's proposal)."
    params = {
        **EditPart.params,
        "datasheet_url": Param("string", "Address (http/https) of the datasheet."),
        "shops": Param("array", "Up to 5 shops: {shop, url, sku}."),
        "substitutes": Param("array", "Up to 10 short texts."),
        "by": Param("string", "Name of the external agent's key."),
    }
    required = ("part",)

    @staticmethod
    def _url(ctx: ActionContext, value: Any, what: str) -> str:
        url = text_field(ctx, value, what, 500)
        if not _HTTP.match(url):
            raise ActionError(ctx.t(f"„{what}” musi być adresem zaczynającym się od http:// albo https://.",
                                    f"'{what}' must be an address starting with http:// or https://."))
        return url

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from .sources import _datasheet_name
        from .warsztat_edit import _shop_label

        part = await resolve_part(ctx, raw.get("part"))
        by = clean(raw.get("by") or "", 60) or ctx.t("agent zewnętrzny", "external agent")
        params: dict[str, Any] = {"part": f"#{part.id}", "by": by}
        lines = [part_label(part)]

        edits = {k: raw[k] for k in EDIT_FIELDS if raw.get(k) is not None}
        if edits:
            try:
                checked = await REGISTRY["edit_part"].check(ctx, {"part": f"#{part.id}", **edits})
            except NothingToChange:
                pass
            else:
                params.update({k: v for k, v in checked.params.items() if k != "part"})
                lines += checked.lines[1:]

        if raw.get("datasheet_url") not in (None, ""):
            url = self._url(ctx, raw["datasheet_url"], "datasheet_url")
            have = {m.source_url for m in part.media} | {m.name for m in part.media}
            if url not in have and _datasheet_name(_shop_label(url)) not in have:
                params["datasheet_url"] = url
                lines.append(ctx.t("Karta katalogowa: dodać link ", "Datasheet: add the link ") + clean(url, 160))

        if raw.get("shops") not in (None, "", []):
            shops_raw = raw["shops"]
            if not isinstance(shops_raw, list) or not all(isinstance(x, dict) for x in shops_raw):
                raise ActionError(ctx.t("„shops” ma być listą obiektów {shop, url, sku}.",
                                        "'shops' must be a list of {shop, url, sku} objects."))
            if len(shops_raw) > SHOPS_MAX:
                raise ActionError(ctx.t(f"Najwyżej {SHOPS_MAX} sklepów w jednej propozycji.",
                                        f"At most {SHOPS_MAX} shops in one proposal."))
            known = {o.url for o in part.offers if o.url}
            shops: list[dict[str, str]] = []
            for entry in shops_raw:
                shop = text_field(ctx, entry.get("shop"), "shop", 40)
                if not shop:
                    raise ActionError(ctx.t("Sklep bez nazwy („shop”).", "A shop without a name ('shop')."))
                url = self._url(ctx, entry.get("url"), "url")
                if url in known:
                    continue
                known.add(url)
                sku = text_field(ctx, entry.get("sku") or "", "sku", 60)
                shops.append({"shop": shop, "url": url, "sku": sku})
                lines.append(ctx.t("Sklep: ", "Shop: ") + f"{shop} {clean(url, 120)}" + (f" ({sku})" if sku else ""))
            if shops:
                params["shops"] = shops

        if raw.get("substitutes") not in (None, "", []):
            subs_raw = raw["substitutes"]
            if not isinstance(subs_raw, list) or not all(isinstance(x, str) for x in subs_raw):
                raise ActionError(ctx.t("„substitutes” ma być listą krótkich tekstów.",
                                        "'substitutes' must be a list of short texts."))
            if len(subs_raw) > SUBSTITUTES_MAX:
                raise ActionError(ctx.t(f"Najwyżej {SUBSTITUTES_MAX} zamienników.", f"At most {SUBSTITUTES_MAX} substitutes."))
            subs = list(dict.fromkeys(t for t in (text_field(ctx, x, "substitutes", 120) for x in subs_raw) if t))
            if subs and self._note_line(by, subs) not in (part.notes or ""):
                params["substitutes"] = subs
                lines.append(ctx.t("Zamienniki: ", "Substitutes: ") + clean("; ".join(subs), 160))

        if len(params) == 2:  # only "part" and "by"
            raise ActionError(ctx.t("Karta już tak wygląda — nic się nie zmieni.",
                                    "The card already looks like that — nothing would change."))
        return Checked(params, ctx.t("Poprawić kartę części (propozycja agenta)",
                                     "Correct the part's card (an agent's proposal)"), lines)

    @staticmethod
    def _note_line(by: str, subs: list[str]) -> str:
        return f"Zamienniki (od {by}): " + ", ".join(subs)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .warsztat_edit import update_fields

        part_id = part_id_of(params)
        changes = {k: v for k, v in params.items() if k in EDIT_FIELDS}
        if params.get("datasheet_url"):
            changes["datasheet_url"] = params["datasheet_url"]
        if changes:
            await update_fields(ctx.store, part_id, changes)
        if params.get("shops"):
            suppliers = {fold(s.name): s for s in await ctx.store.list_suppliers()}
            for shop in params["shops"]:
                await ctx.store.add_offer(part_id, suppliers.get(fold(shop["shop"])), shop["shop"],
                                          part_number=shop.get("sku", ""), url=shop["url"])
        if params.get("substitutes"):
            part = await ctx.store.get_part(part_id, full=False)
            old = (part.notes or "").strip()
            line = self._note_line(params["by"], params["substitutes"])
            await update_fields(ctx.store, part_id, {"notes": f"{old}\n{line}" if old else line})
        return Result(ctx.t("Zrobione. Karta poprawiona według propozycji agenta.",
                            "Done. The card is corrected as the agent proposed."))

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        await ctx.store.undo(proposal["batch"])
        return ctx.t("Cofnięte. Karta jak przedtem.", "Undone. The card is as before.")


# --- project_add_line --------------------------------------------------------------------------------

LINE_KEYS = ("wanted", "qty", "part_id", "status", "notes", "picked_at")


def _line_value(row: dict[str, Any], key: str) -> Any:
    value = row.get(key)
    return float(value) if key == "qty" and value is not None else value


@register
class ProjectAddLine(ActionKind):
    """A new line on a project's parts list (`ProjectBoard.add_items`, as
    `POST /api/hub/projects/{id}/items`). Project lines are not in History, so the undo is its
    own: it removes exactly the created line, and only while that line is untouched."""

    name = "project_add_line"
    summary = "Add one line to a project's parts list: what is wanted and how many, optionally linked to a part."
    params = {"project": PROJECT_PARAM, "wanted": WANTED_PARAM, "qty": QTY_PARAM, "part": PART_PARAM}
    required = ("project",)

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        board = ctx.board()
        try:
            project = board.find(str(raw.get("project") if raw.get("project") is not None else ""))
        except KeyError as exc:
            raise ActionError(ctx.t(f"Nie ma takiego projektu: {exc.args[0] if exc.args else raw.get('project')}",
                                    f"No such project: {exc.args[0] if exc.args else raw.get('project')}")) from exc
        part = await resolve_part(ctx, raw.get("part")) if raw.get("part") not in (None, "") else None
        wanted = text_field(ctx, raw.get("wanted"), "wanted", 200) or (clean(part.name, 200) if part else "")
        if not wanted:
            raise ActionError(ctx.t("Czego szuka ta linia? Podaj „wanted” albo „part”.",
                                    "What does the line ask for? Give 'wanted' or 'part'."))
        qty = number_field(ctx, {"qty": 1 if raw.get("qty") is None else raw.get("qty")}, "qty", -1e12, 1_000_000)
        if qty <= 0:
            raise ActionError(ctx.t("„qty” musi być większe od zera.", "'qty' must be more than zero."))
        ref = project["ref"]
        lines = [f"{ref} · {clean(project['name'], 80)}",
                 ctx.t("Nowa linia: ", "New line: ") + f"{wanted} × {num(qty)}"]
        if part is not None:
            lines.append(ctx.t("Część z magazynu: ", "Inventory part: ") + part_label(part))
        params: dict[str, Any] = {"project": ref, "wanted": wanted, "qty": int(qty) if qty == int(qty) else qty}
        if part is not None:
            params["part"] = f"#{part.id}"
        return Checked(params, ctx.t(f"Dodać do {ref}: {wanted} × {num(qty)}", f"Add to {ref}: {wanted} × {num(qty)}"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .projects import ProjectError

        board = ctx.board()
        try:
            project = board.find(str(params["project"]))
            before = {item["id"] for item in project["items"]}
            item: dict[str, Any] = {"wanted": params["wanted"], "qty": params["qty"]}
            if params.get("part"):
                item["part_id"] = part_id_of(params)
            after = board.add_items(project["id"], [item])
        except (KeyError, ProjectError) as exc:
            raise ActionError(ctx.t(f"Nie udało się: {exc.args[0] if exc.args else exc}",
                                    f"It did not work: {exc.args[0] if exc.args else exc}")) from exc
        created = [row for row in after["items"] if row["id"] not in before]
        if not created:
            raise ActionError(ctx.t("Linia się nie zapisała.", "The line was not saved."))
        row = max(created, key=lambda r: r["id"])
        handle = {"project": project["id"], "item": row["id"],
                  "snapshot": {key: _line_value(row, key) for key in LINE_KEYS}}
        return Result(ctx.t(f"Zrobione. Linia dodana do {project['ref']}.", f"Done. Line added to {project['ref']}."),
                      handle=handle)

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        handle = proposal.get("handle") or {}
        if not handle.get("item"):
            raise ActionError(ctx.t("Nie wiem, którą linię usunąć.", "I do not know which line to remove."))
        board = ctx.board()
        try:
            project = board.get(int(handle["project"]))
        except KeyError as exc:
            raise ActionError(ctx.t("Tego projektu już nie ma — nie ma czego cofać.",
                                    "That project is gone — nothing to undo.")) from exc
        row = next((r for r in project["items"] if r["id"] == handle["item"]), None)
        if row is None:
            raise ActionError(ctx.t("Tej linii już nie ma na liście — nie ma czego cofać.",
                                    "That line is no longer on the list — nothing to undo."))
        snapshot = handle.get("snapshot") or {}
        if any(_line_value(row, key) != snapshot.get(key) for key in LINE_KEYS):
            raise ActionError(ctx.t(
                "Ta linia została po dodaniu zmieniona (albo odhaczona) — nie usuwam jej, żeby nie zgubić zmian. "
                "Usuń ją ręcznie w projekcie.",
                "That line was changed (or ticked off) after it was added — I do not remove it so no change is lost. "
                "Remove it by hand in the project."))
        board.delete_item(int(handle["item"]))
        return ctx.t(f"Cofnięte. Linia „{clean(row['wanted'], 60)}” usunięta z {project['ref']}.",
                     f"Undone. The line '{clean(row['wanted'], 60)}' was removed from {project['ref']}.")


# --- screen_note -----------------------------------------------------------------------------------------


def _repo_of(settings: dict[str, Any]) -> str:
    from .chat import DEFAULT_SETTINGS, REPO_RE

    repo = str(settings.get("issue_repo") or "")
    return repo if REPO_RE.match(repo) else DEFAULT_SETTINGS["issue_repo"]


def _labels_of(settings: dict[str, Any]) -> list[str]:
    from .chat import DEFAULT_SETTINGS, FORBIDDEN_LABELS

    raw = settings.get("issue_labels")
    labels = [x for x in (raw if isinstance(raw, list) else DEFAULT_SETTINGS["issue_labels"])
              if isinstance(x, str) and x.strip() and x.casefold() not in FORBIDDEN_LABELS]
    return labels[:5]


def _source(ctx: ActionContext, message_id: Any) -> tuple[dict[str, Any], str, str]:
    """(raw context, rendered note, chip) of the user message the note belongs to."""
    if ctx.chat is None or not message_id:
        return {}, "", ""
    try:
        row = ctx.chat.message_row(int(message_id))
    except (KeyError, TypeError, ValueError):
        return {}, "", ""
    try:
        raw = json.loads(row.get("context_json") or "{}")
    except ValueError:
        raw = {}
    return (raw if isinstance(raw, dict) else {}), str(row.get("note") or ""), str(row.get("chip") or "")


def keep_note_locally(ctx: ActionContext, text: str, message_id: Any) -> int:
    """Store the note in the hub's own database (GitHub is not set or refused it)."""
    raw, _note, _chip = _source(ctx, message_id)
    if ctx.chat is None:
        raise ActionError(ctx.t("Nie mam gdzie zapisać uwagi.", "There is nowhere to keep the note."))
    return int(ctx.chat.add_note(text, raw, route=chat_issue.route_of(raw))["id"])


def not_configured_text(ctx: ActionContext, number: int) -> str:
    return ctx.t(
        f"GitHub nie jest ustawiony, więc niczego nie wysłałem (klucz: Ustawienia → GitHub). "
        f"Uwagę zapisałem u siebie jako numer {number}.",
        f"GitHub is not set, so nothing was sent (set the key in Settings → GitHub). "
        f"The note is saved here as number {number}.")


@register
class ScreenNote(ActionKind):
    """A note about a hub screen becomes an issue on GitHub (`GitHubClient.create_issue`)."""

    name = "screen_note"
    summary = ("Report the person's remark about a screen of the hub (a bug, a wish) as a GitHub issue; "
               "the hub adds which screen they are on. Only when they ask to report it.")
    params = {"text": TEXT_PARAM}
    required = ("text",)
    needs_careful = True
    handup_reason = "note about the screen"
    can_undo = False

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        text = chat_issue.sentence_text(raw.get("text"))
        if not text:
            raise ActionError(ctx.t("Uwaga jest pusta.", "The note is empty."))
        source = raw.get("message") or ctx.source_message_id
        if not app_settings.github_token():
            if ctx.chat is None:
                raise ActionError(ctx.t("GitHub nie jest ustawiony (Ustawienia → GitHub).",
                                        "GitHub is not set (Settings → GitHub)."))
            raise NoCard(not_configured_text(ctx, keep_note_locally(ctx, text, source)))
        repo = str(raw.get("repo") or "") or _repo_of(ctx.chat_settings)
        labels = _labels_of({"issue_labels": raw["labels"]} if isinstance(raw.get("labels"), list) else ctx.chat_settings)
        screen, _note, chip = _source(ctx, source)
        lines = [
            ctx.t("Uwaga: ", "Note: ") + quoted(ctx, text, 120),
            ctx.t("Ekran: ", "Screen: ") + chat_issue.screen_label(screen, chip),
            ctx.t(f"Trafi jako zgłoszenie do {repo}", f"Goes in as an issue to {repo}"),
        ]
        params: dict[str, Any] = {"text": text, "repo": repo, "labels": labels}
        if source:
            params["message"] = int(source)
        return Checked(params, ctx.t("Zgłosić uwagę do ekranu", "Report a note about this screen"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .assistant import local_zone
        from .github_client import GitHubError

        token = app_settings.github_token()
        text, source = str(params["text"]), params.get("message")
        if not token or ctx.github is None:
            raise ActionError(not_configured_text(ctx, keep_note_locally(ctx, text, source)))
        screen, note, chip = _source(ctx, source)
        title, body = chat_issue.build_issue(
            text, screen, note, chip, conversation_id=ctx.conversation_id, local_zone=local_zone())
        owner, _, name = str(params["repo"]).partition("/")
        try:
            issue = await ctx.github(token).create_issue(owner, name, title, body, list(params.get("labels") or []))
        except GitHubError as exc:
            number = keep_note_locally(ctx, text, source)
            raise ActionError(ctx.t(
                f"Nie udało się zgłosić na GitHubie ({exc}). Uwagę zapisałem u siebie jako numer {number}.",
                f"Could not report it on GitHub ({exc}). The note is saved here as number {number}.")) from exc
        return Result(ctx.t(f"Zgłoszenie #{issue['number']} utworzone.", f"Issue #{issue['number']} created."),
                      url=issue["html_url"])



# --- jobs for the assistant (the part card's old buttons, as one-tap chips) ------------------------
#
# Each kind queues EXACTLY what the card's button queued, through the same function
# (`assistant_jobs`), then wakes the assistant the same way. The hub fills `ctx.extra`
# (`ChatEngine.action_context`, from `ChatEngine.job_deps`): `job_board` (callable),
# `wake` (async callable kind -> {"status", "pending"}), `queue_db`, `data_dir`, `kicad_root`.
# None of them writes through the History batch (a job is not an inventory change); `undo`
# takes the job back while the assistant has not taken it.

NOTE_FOR_ASSISTANT_PARAM = Param("string", "review_part, reanalyse_queue_item, analyse_board: the person's own note for the assistant "
                                           "(what is wrong), at most 2000 characters, never invented. "
                                           "fix_queue_card: the proposal's note text.")

WAKE_TEXT: dict[str, tuple[str, str]] = {
    "started": ("Asystent ruszył.", "The assistant has started."),
    "after_current": ("Asystent weźmie to zaraz po bieżącym przebiegu.",
                      "The assistant will take it right after the current round."),
    "offline": ("Komputer asystenta jest wyłączony — weźmie to po połączeniu.",
                "The assistant's computer is offline — it will take it when it connects."),
    "no_bench": ("Nie wybrano komputera asystenta (Ustawienia → Asystent AI).",
                 "No computer is chosen for the assistant (Settings → AI assistant)."),
    "no_agent": ("Na komputerze asystenta nie znaleziono Claude Code.",
                 "Claude Code was not found on the assistant's computer."),
    "paused": ("Asystent jest wstrzymany — zlecenia czekają.", "The assistant is paused — the jobs wait."),
    "nothing": ("Nic nie czeka na asystenta.", "Nothing waits for the assistant."),
    "daily_limit": ("Dzisiejszy limit przebiegów wyczerpany — zlecenia czekają do jutra (Ustawienia → Asystent AI).",
                    "Today's limit of rounds is used up — the jobs wait for tomorrow (Settings → AI assistant)."),
}
CANNOT_CANCEL = ("Asystent już nad tym pracuje — tego nie da się odwołać.",
                 "The assistant is already working on it — this cannot be called off.")


def _dep(ctx: ActionContext, name: str) -> Any:
    value = ctx.extra.get(name)
    if value is None:
        raise ActionError(ctx.t("Zlecenia dla asystenta są tu niedostępne.", "Jobs for the assistant are not available here."))
    return value


def _board(ctx: ActionContext) -> Any:
    return _dep(ctx, "job_board")()


def wake_text(ctx: ActionContext, status: Any) -> str:
    """The sentence the old button's toast showed (`ast.w.*`); the frontend's default is "after_current"."""
    pl, en = WAKE_TEXT.get(str(status or ""), WAKE_TEXT["after_current"])
    return ctx.t(pl, en)


async def wake_assistant(ctx: ActionContext, kind: str) -> str | None:
    """Wake the assistant for `kind` the way the endpoints do; the job is saved either way,
    so a failure to wake only means "no status"."""
    try:
        out = await _dep(ctx, "wake")(kind)
    except Exception as exc:  # noqa: BLE001 — the job itself is queued
        logger.info("Chat job: the assistant did not start at once (%s)", exc)
        return None
    return str(out.get("status") or "") or None


def _job_error(ctx: ActionContext, exc: Exception) -> ActionError:
    return ActionError(str(getattr(exc, "detail", None) or exc))


def _locked(ctx: ActionContext, lock: dict[str, Any] | None) -> None:
    """P8.8: the assistant already has this job for the part — no card, say since when."""
    from .assistant_jobs import lock_sentence

    if lock is not None:
        raise ActionError(ctx.t(lock_sentence(lock), lock_sentence(lock, True)))


def _cannot_cancel(ctx: ActionContext) -> ActionError:
    return ActionError(ctx.t(*CANNOT_CANCEL))


def _job_handle(proposal: dict[str, Any]) -> dict[str, Any]:
    handle = proposal.get("handle")
    return handle if isinstance(handle, dict) else {}


def cancel_open_job(ctx: ActionContext, proposal: dict[str, Any], kind: str) -> None:
    """Take a queued job back while it is still `open`; ActionError once the assistant took it."""
    job_id = _job_handle(proposal).get("job")
    if not job_id:
        raise ActionError(ctx.t("Nie wiem, które zlecenie odwołać.", "I do not know which job to call off."))
    board = _board(ctx)
    try:
        job = board.get(int(job_id))
    except KeyError as exc:
        raise ActionError(ctx.t("Tego zlecenia już nie ma.", "That job is gone.")) from exc
    if job["kind"] != kind or job["state"] != "open":
        raise _cannot_cancel(ctx)
    try:
        board.cancel(int(job_id))
    except ValueError as exc:
        raise _cannot_cancel(ctx) from exc


def _part_heading(part: Any) -> str:
    return f"{clean(part.name, 80)} (#{part.id})"


@register
class ReviewPart(ActionKind):
    """The card's "Przeanalizuj ponownie" with the person's note (`POST /api/hub/parts/{id}/review`)."""

    name = "review_part"
    summary = ("Queue a re-analysis of a part's card for the assistant, with the person's own note "
               "(what is wrong with the card). Only when they gave the note.")
    params = {"part": PART_PARAM, "note": NOTE_FOR_ASSISTANT_PARAM}
    required = ("part", "note")
    can_undo = True

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        part = await resolve_part(ctx, raw.get("part"))
        note = str(raw.get("note") if raw.get("note") is not None else "").strip()
        if not note:
            raise ActionError(ctx.t("Napisz notatkę dla asystenta.", "Write a note for the assistant."))
        if len(note) > 2000:
            raise ActionError(ctx.t("Notatka dłuższa niż 2000 znaków.", "The note is longer than 2000 characters."))
        from .assistant_jobs import job_lock

        _locked(ctx, job_lock(_board(ctx), "review", part.id))
        lines = [
            ctx.t("Twoja notatka: ", "Your note: ") + quoted(ctx, note, 150),
            ctx.t("Asystent obejrzy kartę i zdjęcia od nowa i poprawi to, co się nie zgadza. "
                  "Każdą zmianę cofniesz w Historii.",
                  "The assistant will look at the card and photos again and fix what is wrong. "
                  "You can undo every change in History."),
        ]
        return Checked({"part": f"#{part.id}", "note": note},
                       ctx.t(f"Przeanalizować ponownie: {_part_heading(part)}?",
                             f"Re-analyse: {_part_heading(part)}?"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .assistant_jobs import JobError, ask_review

        try:
            job = await ask_review(_board(ctx), ctx.store, part_id_of(params), params["note"])
        except JobError as exc:
            raise _job_error(ctx, exc) from exc
        status = await wake_assistant(ctx, "review")
        return Result(wake_text(ctx, status), handle={"job": job["id"], "wake": status})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        cancel_open_job(ctx, proposal, "review")
        return ctx.t("Cofnięte. Zlecenie analizy odwołane.", "Undone. The analysis job is called off.")


@register
class RatePart(ActionKind):
    """The card's "Oceń" / "Oceń ponownie" (`POST /api/rating/requests`, scope ids, with wake)."""

    name = "rate_part"
    summary = "Ask the assistant to rate (or rate again) how useful a part is for the person's projects."
    params = {"part": PART_PARAM}
    required = ("part",)
    can_undo = True

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from .assistant_jobs import rating_lock

        part = await resolve_part(ctx, raw.get("part"))
        _locked(ctx, await rating_lock(_dep(ctx, "queue_db"), part.id))
        lines = [ctx.t("Asystent oceni ją według profilu projektów.", "The assistant will rate it against the project profile.")]
        try:
            rating = (await ctx.store.get_part(part.id)).rating
        except StoreError:
            rating = None
        if rating and rating.get("stars"):
            lines.append(ctx.t(f"Teraz: {rating['stars']}/3, {str(rating.get('when') or '')[:10]}.",
                               f"Now: {rating['stars']}/3, {str(rating.get('when') or '')[:10]}."))
        return Checked({"part": f"#{part.id}"},
                       ctx.t(f"Ocenić przydatność: {_part_heading(part)}?", f"Rate how useful: {_part_heading(part)}?"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .assistant_jobs import JobError, ask_rating
        from .rating import RatingError

        try:
            made, request_id = await ask_rating(
                _dep(ctx, "queue_db"), ctx.store, "ids", [part_id_of(params)], wake=_dep(ctx, "wake"))
        except (RatingError, JobError) as exc:
            raise _job_error(ctx, exc) from exc
        wake = made.get("wake")
        status = str(wake.get("status") or "") if isinstance(wake, dict) else None
        text = wake_text(ctx, status) if wake else ctx.t("Asystent oceni ją przy najbliższym przebiegu.",
                                                          "The assistant will rate it on its next round.")
        return Result(text, handle={"request": request_id, "wake": status or None})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        from .assistant_jobs import cancel_rating, rating_waiting

        request_id = _job_handle(proposal).get("request")
        if not request_id:
            raise ActionError(ctx.t("Nie wiem, które zlecenie odwołać.", "I do not know which job to call off."))
        db = _dep(ctx, "queue_db")
        if not await rating_waiting(db, int(request_id), part_id_of(proposal["params"])):
            raise _cannot_cancel(ctx)
        await cancel_rating(db, int(request_id))
        return ctx.t("Cofnięte. Zlecenie oceny odwołane.", "Undone. The rating request is called off.")


@register
class FindDatasheet(ActionKind):
    """The card's "Zleć asystentowi" for the datasheet (`POST /api/assistant/datasheets`, one part)."""

    name = "find_datasheet"
    summary = "Ask the assistant to find the datasheet of a part (it takes it only when the part number matches)."
    params = {"part": PART_PARAM}
    required = ("part",)
    can_undo = True

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from .assistant_jobs import job_lock

        part = await resolve_part(ctx, raw.get("part"))
        _board(ctx)
        _locked(ctx, job_lock(_board(ctx), "datasheet", part.id))
        mpn = clean(part.mpn, 60) or ctx.t("brak", "none")
        lines = [ctx.t(f"Numer katalogowy: {mpn}.", f"Part number: {mpn}."),
                 ctx.t("Asystent weźmie datasheet tylko przy zgodnym numerze.",
                       "The assistant will take a datasheet only when the number matches.")]
        return Checked({"part": f"#{part.id}"},
                       ctx.t(f"Poszukać datasheetu: {_part_heading(part)}?", f"Find the datasheet: {_part_heading(part)}?"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .assistant_jobs import JobError, ask_datasheets

        try:
            out, job_ids = await ask_datasheets(_board(ctx), ctx.hub_db_path, ctx.store, [part_id_of(params)])
        except JobError as exc:
            raise _job_error(ctx, exc) from exc
        if not job_ids:
            raise ActionError(ctx.t("Asystent już szuka datasheetu tej części.",
                                    "The assistant is already looking for this part's datasheet."))
        status = await wake_assistant(ctx, "enrich")
        head = ctx.t(f"Zlecone dla {out['created']} części. ", f"Asked for {out['created']} parts. ")
        return Result(head + wake_text(ctx, status), handle={"job": job_ids[0], "wake": status})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        cancel_open_job(ctx, proposal, "enrich")
        return ctx.t("Cofnięte. Zlecenie datasheetu odwołane.", "Undone. The datasheet job is called off.")


@register
class DescribePins(ActionKind):
    """The card's "Opisz piny" (`POST /api/hub/parts/{part}/module-def/describe`, now): KiCad
    first, else a `pinout` job for the assistant."""

    name = "describe_pins"
    summary = "Describe the pins of a module or IC: from the KiCad libraries when they have it, else the assistant reads the datasheet."
    params = {"part": PART_PARAM}
    required = ("part",)
    can_undo = True

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from .assistant_jobs import job_lock

        part = await resolve_part(ctx, raw.get("part"))
        _locked(ctx, job_lock(_board(ctx), "pins", part.id))
        lines = [ctx.t("Najpierw szukam w KiCadzie; gdy nie ma, asystent odczyta piny z karty katalogowej "
                       "na komputerze stanowiska.",
                       "I look in KiCad first; when it is not there, the assistant reads the pins from the "
                       "datasheet on the bench computer.")]
        return Checked({"part": f"#{part.id}"},
                       ctx.t(f"Opisać piny: {_part_heading(part)}?", f"Describe the pins: {_part_heading(part)}?"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .assistant_jobs import JobError, ask_pinout

        try:
            how, found = await ask_pinout(ctx.store, _board(ctx), _dep(ctx, "kicad_root"), part_id_of(params), None)
        except JobError as exc:
            raise _job_error(ctx, exc) from exc
        if how == "kicad":
            return Result(ctx.t("Znalezione w KiCadzie — opis wzięty stamtąd, asystent niepotrzebny.",
                                "Found in KiCad — description taken from there, no assistant needed."),
                          handle={"how": "kicad", "module_def": (found or {}).get("id")})
        status = await wake_assistant(ctx, "pinout")
        return Result(wake_text(ctx, status), handle={"how": "job", "job": found["id"], "wake": status})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        handle = _job_handle(proposal)
        if handle.get("how") == "kicad":  # a link written to the inventory: it is in the History batch
            await ctx.store.undo(proposal["batch"])
            return ctx.t("Cofnięte. Część znów nie ma opisu pinów.", "Undone. The part has no pin description again.")
        cancel_open_job(ctx, proposal, "pinout")
        return ctx.t("Cofnięte. Zlecenie opisu pinów odwołane.", "Undone. The pin description job is called off.")


@register
class SuggestBox(ActionKind):
    """The card's "Zapytaj asystenta, do którego pudełka" (`POST /api/hub/parts/{id}/suggest-box`):
    one API call; the answer is stored as a plan proposal. No undo (nothing to take back but a plan line)."""

    name = "suggest_box"
    summary = "Ask the assistant (one API call) which box a part belongs in; the answer is saved as a suggestion."
    params = {"part": PART_PARAM}
    required = ("part",)
    can_undo = False

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        from . import assistant_api

        part = await resolve_part(ctx, raw.get("part"))
        if not assistant_api.load_key(_dep(ctx, "data_dir")):
            raise ActionError(ctx.t("Podpowiedź na żądanie działa przez API — dodaj klucz w Ustawienia → Asystent.",
                                    "The on-demand suggestion works through the API — add the key in Settings → Assistant."))
        where = boxes_of(part) or ctx.t("bez pudełka", "no box")
        lines = [ctx.t(f"Teraz: {where}.", f"Now: {where}."), ctx.t("Jedno zapytanie przez API.", "One API request.")]
        return Checked({"part": f"#{part.id}"},
                       ctx.t(f"Zapytać asystenta o pudełko: {_part_heading(part)}?",
                             f"Ask the assistant for a box: {_part_heading(part)}?"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .assistant_jobs import JobError, ask_box

        try:
            out = await ask_box(ctx.store, _dep(ctx, "data_dir"), part_id_of(params))
        except JobError as exc:
            raise _job_error(ctx, exc) from exc
        box = out.get("box") or out.get("new_box") or "—"
        text = ctx.t("Asystent: ", "Assistant: ") + f"{box} — {out.get('reason') or ''}"
        if out.get("in_box") and out.get("same"):
            text += " " + ctx.t("Już tam leży.", "It already lies there.")
        return Result(text, handle={"suggestion": out})


# --- things in the Add queue and orders (stage 8A, piece 3) --------------------------------------
#
# The same functions the Add screen's endpoints call, in the same order: `ProposalStore.edit`
# (PATCH /api/proposals/{id}), `IntakeQueue.set_location_hint` (POST /api/intake/{id}/location),
# `ProposalReviewer.reanalyse` + wake("recognize") (POST /api/intake/{id}/reanalyse),
# `ProposalStore.set_item_locations` (POST /api/intake/{id}/order-place) and
# `IntakeQueue.set_delivery` (POST /api/intake/{id}/delivery). None of them is in the inventory
# History, so a card keeps what it needs for "Cofnij" in its handle. The hub fills `ctx.extra`
# with `queue`, `proposals`, `reviewer` (callable) and `wake` (see `ChatEngine.job_deps`).

ITEM_PARAM = Param("string", "A thing in the Add queue: its P number or 'item N' (from hub_lookup or the screen note).")
LINE_PARAM = Param("integer", "The number of one proposal or order line, as hub_lookup shows it.")
ORDER_PARAM = Param("string", "An order: 'item N', its order number or its exact name (from hub_lookup).")
PHOTO_PARAM = Param("string", "A bench photo number such as 'Z345'.")


def _queue_dep(ctx: ActionContext, name: str) -> Any:
    value = ctx.extra.get(name)
    if value is None:
        raise ActionError(ctx.t("Kolejka Do dodania jest tu niedostępna.", "The Add queue is not available here."))
    return value


def item_ref(ctx: ActionContext, item: Any) -> str:
    return item.label or ctx.t(f"pozycja {item.id}", f"item {item.id}")


def order_name_of(item: Any) -> str:
    return clean(item.order_name or item.payload_text or f"#{item.id}", 80)


STATE_PL_EN = {"committed": ("przyjęte", "already added to stock"), "rejected": ("odrzucone", "rejected"),
               "processing": ("właśnie rozpoznawane", "being recognised right now")}


def _not_waiting(ctx: ActionContext, item: Any) -> ActionError:
    pl, en = STATE_PL_EN.get(item.status, (item.status, item.status))
    return ActionError(ctx.t(f"{item_ref(ctx, item)} jest {pl} — to już nie czeka na człowieka.",
                             f"{item_ref(ctx, item)} is {en} — it no longer waits for the person."))


async def resolve_item(ctx: ActionContext, wanted: Any) -> Any:
    """A queue thing by "P1193", "item 842" or "842"; a further shot stands for its main item."""
    from .intake.queue import IntakeError

    queue = _queue_dep(ctx, "queue")
    text = " ".join(str(wanted if wanted is not None else "").split())
    if not text:
        raise ActionError(ctx.t("Brak rzeczy z kolejki („item”).", "No queue thing given ('item')."))
    try:
        if re.fullmatch(r"[Pp]\d+", text):
            item = await queue.get_by_label(text.upper())
        elif m := re.fullmatch(r"(?:(?:item|pozycja)\s*)?#?(\d+)", text, re.IGNORECASE):
            item = await queue.get(int(m[1]))
        else:
            item = None
        if item is not None and item.parent_id is not None:
            item = await queue.get(item.parent_id)
    except IntakeError:
        item = None
    if item is None:
        raise ActionError(ctx.t(
            f"Nie ma w kolejce rzeczy „{clean(text, 40)}”. Podaj numer P albo „item N” — sprawdź hub_lookup.",
            f"There is no queue thing '{clean(text, 40)}'. Give a P number or 'item N' — check hub_lookup."))
    return item


async def resolve_line(ctx: ActionContext, wanted: Any) -> tuple[Any, Any]:
    """(proposal, its queue item) of an order line or a proposal."""
    from .intake.proposals import ProposalError
    from .intake.queue import IntakeError

    proposals, queue = _queue_dep(ctx, "proposals"), _queue_dep(ctx, "queue")
    if isinstance(wanted, bool) or str(wanted).strip().lstrip("#").lower().removeprefix("line").strip() == "":
        raise ActionError(ctx.t("Brak numeru linii („line”).", "No line number given ('line')."))
    try:
        number = int(str(wanted).strip().lstrip("#").lower().removeprefix("line").strip())
        proposal = await proposals.get(number)
        item = await queue.get(proposal.item_id)
    except (ValueError, ProposalError, IntakeError):
        raise ActionError(ctx.t(
            f"Nie ma linii ani propozycji „{clean(wanted, 30)}”. Numer podaje hub_lookup.",
            f"There is no line or proposal '{clean(wanted, 30)}'. hub_lookup gives the number.")) from None
    return proposal, item


async def waiting_proposal(ctx: ActionContext, proposal: Any) -> None:
    """The proposal still waits and nobody is approving it right now."""
    if proposal.status != "pending":
        raise ActionError(ctx.t(f"Propozycja {proposal.id} jest już {proposal.status} — nie poprawiam jej.",
                                f"Proposal {proposal.id} is already {proposal.status} — I do not change it."))
    if await _queue_dep(ctx, "proposals").is_claimed(proposal.id):
        raise ActionError(ctx.t(f"Propozycja {proposal.id} jest właśnie zatwierdzana.",
                                f"Proposal {proposal.id} is being approved right now."))


async def whole_box_target(ctx: ActionContext, wanted: Any, *, whole: bool) -> tuple[Any, list[Any]]:
    """The place for a queue thing or an order: an existing box or compartment, never a recovery slot.
    `whole` (an order: exactly what `POST /api/intake/{id}/order-place` accepts — any existing place but
    a recovery slot, compartments and project boxes included); otherwise a box with compartments
    needs one named, like `Place`. Project boxes are allowed (ADR-048)."""
    from .inventory_admin import settings as inventory_settings
    from .recovery import ROOT as RECOVERY_ROOT

    locations = await ctx.store.list_locations()
    by_id = {loc.id: loc for loc in locations}
    target = find_location(ctx, locations, wanted, "box")
    if target.path and target.path[0] == RECOVERY_ROOT:
        raise ActionError(ctx.t(
            "To miejsce odzysku — wypełnia je ekran Odzysk, nie czat. Podaj zwykłe pudełko.",
            "That is a recovery slot — the Recovery screen fills those, not the chat. Name a normal box."))
    parent = by_id.get(target.parent_id)
    is_cell = parent is not None and bool(parent.layout)
    if whole:
        return target, locations  # the order-place endpoint refuses only a recovery slot
    codes = (await inventory_settings(ctx.store)).get("box_codes") or []
    if not whole and not is_cell and cells_of(target) and not is_bag_box(target, codes):
        free = sorted((loc.code for loc in locations if loc.parent_id == target.id), key=_slot_order)
        tail = ", ".join(free[:5]) + ("…" if len(free) > 5 else "")
        raise ActionError(ctx.t(
            f"Pudełko {target.code} ma przegródki — powiedz, do której. Przegródki: {tail}. "
            "Przegródki nie wybieram sam: zapytaj osobę.",
            f"Box {target.code} has compartments — say which one. Compartments: {tail}. "
            "I do not pick a compartment myself: ask the person."))
    return target, locations


# --- fix_queue_card ----------------------------------------------------------------------------

FIX_FIELDS = {"name": ("Nazwa", "Name", "name", 200, False), "what": ("Opis", "Description", "description", 1000, True),
              "mpn": ("Nr katalogowy", "Part number", "mpn", 100, False),
              "note": ("Notatka", "Note", "note", 1000, True)}


def _qty_of(payload: dict[str, Any]) -> tuple[str, float | None]:
    """The card's quantity kind and number, as the screen reads a proposal (`qtyFromPayload`)."""
    try:
        amount = float(payload.get("amount")) if payload.get("amount") not in (None, "") else None
    except (TypeError, ValueError):
        amount = None
    if not payload.get("instock_unknown") and not payload.get("bucket"):
        return "exact", amount
    return ("some", None) if not amount else ("approx", amount)


@register
class FixQueueCard(ActionKind):
    """A correction of a waiting proposal (`PATCH /api/proposals/{id}` → `ProposalStore.edit`)."""

    name = "fix_queue_card"
    summary = ("Correct a waiting proposal of a thing in the Add queue (or an order line): name, description, "
               "part number, category, quantity or note. Give only the fields that should change.")
    params = {"item": ITEM_PARAM, "line": LINE_PARAM, "name": NAME_PARAM, "what": WHAT_PARAM, "mpn": MPN_PARAM,
              "category": CATEGORY_PARAM, "n": N_PARAM, "mode": MODE_PARAM, "note": NOTE_FOR_ASSISTANT_PARAM}
    needs_careful = True
    handup_reason = "card correction"

    async def _work(self, ctx: ActionContext, raw: dict[str, Any]) -> tuple[Any, Any, dict[str, Any], list[str]]:
        proposals = _queue_dep(ctx, "proposals")
        if raw.get("line") is not None:
            proposal, item = await resolve_line(ctx, raw["line"])
            if raw.get("item") not in (None, "") and (await resolve_item(ctx, raw["item"])).id != item.id:
                raise ActionError(ctx.t("Ta linia nie należy do wskazanej rzeczy.",
                                        "That line does not belong to the given thing."))
        else:
            if raw.get("item") in (None, ""):
                raise ActionError(ctx.t("Podaj „item” albo „line”.", "Give 'item' or 'line'."))
            item = await resolve_item(ctx, raw["item"])
            waiting = await proposals.list(item_id=item.id, status="pending", limit=500)
            if item.kind == "order" or len(waiting) != 1:
                ids = ", ".join(str(p.id) for p in waiting[:8])
                raise ActionError(ctx.t(
                    f"{item_ref(ctx, item)} ma " + (f"kilka propozycji ({ids})" if waiting else "brak czekających propozycji")
                    + " — podaj „line”.",
                    f"{item_ref(ctx, item)} has " + (f"several proposals ({ids})" if waiting else "no waiting proposals")
                    + " — give 'line'."))
            proposal = waiting[0]
        await waiting_proposal(ctx, proposal)
        pay = proposal.payload
        changes: dict[str, Any] = {}
        lines: list[str] = []
        for key, (label_pl, label_en, payload_key, limit, multiline) in FIX_FIELDS.items():
            if raw.get(key) is None:
                continue
            value = text_field(ctx, raw[key], key, limit, multiline=multiline)
            if key == "name" and not value:
                raise ActionError(ctx.t("Nazwa nie może być pusta.", "The name cannot be empty."))
            old = str(pay.get(payload_key) or "").strip()
            if value != old:
                changes[payload_key] = value
                lines.append(f"{ctx.t(label_pl, label_en)}: {quoted(ctx, old) if old else blank(ctx)} → "
                             f"{quoted(ctx, value) if value else blank(ctx)}")
        if raw.get("category") is not None:
            new = await resolve_category(ctx, raw["category"])
            label = category_label(new)
            old = str(pay.get("category") or "").strip()
            if fold(label) != fold(old) and fold(new.name) != fold(old):
                changes["category"] = label
                lines.append(f"{ctx.t('Kategoria', 'Category')}: {quoted(ctx, old) if old else blank(ctx)} → {quoted(ctx, label)}")
        if raw.get("n") is not None or raw.get("mode") is not None:
            mode = str(raw.get("mode") or "exact").strip().lower()
            if mode not in QUANTITY_MODES:
                raise ActionError(ctx.t("„mode”: exact, approx albo some.", "'mode': exact, approx or some."))
            amount = 0.0 if mode == "some" else number_field(ctx, raw, "n", 0, 10_000_000) if raw.get("n") is not None else None
            if amount is None:
                raise ActionError(ctx.t("Brakuje „n” — ile sztuk.", "Missing 'n' — how many."))
            old_mode, old_amount = _qty_of(pay)
            if (old_mode, old_amount if mode != "some" else None) != (mode, amount if mode != "some" else None):
                changes.update({"amount": amount, "instock_unknown": mode != "exact", "bucket": ""})
                lines.append(f"{ctx.t('Ilość', 'Quantity')}: {quantity_text(ctx, old_mode, old_amount)} → "
                             f"{quantity_text(ctx, mode, amount)}")
        if not changes:
            raise ActionError(ctx.t("Ta propozycja już tak wygląda — nic się nie zmieni.",
                                    "The proposal already looks like that — nothing would change."))
        if "name" in changes:
            lines.append(ctx.t("Po zmianie nazwy hub policzy podobne części od nowa przy zatwierdzaniu.",
                               "After a name change the hub works out the similar parts again when approving."))
        return proposal, item, changes, lines

    def _who(self, ctx: ActionContext, proposal: Any, item: Any) -> str:
        return ctx.t(f"linii {proposal.id}", f"line {proposal.id}") if item.kind == "order" else item_ref(ctx, item)

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        proposal, item, changes, lines = await self._work(ctx, raw)
        who = self._who(ctx, proposal, item)
        params: dict[str, Any] = {"item": f"item {item.id}", "line": proposal.id}
        for key in ("name", "what", "mpn", "note", "category", "n", "mode"):
            if raw.get(key) is not None:
                params[key] = raw[key]
        if "amount" in changes and params.get("mode") is None:
            params["mode"] = "exact"
        heading = clean(proposal.payload.get("name"), 80)
        return Checked(params, ctx.t(f"Poprawić propozycję {who}", f"Correct the proposal of {who}"),
                       [f"{heading} ({item_ref(ctx, item)})" if item.kind != "order"
                        else f"{heading} ({order_name_of(item)})", *lines])

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .intake.proposals import ProposalError

        proposal, _item, changes, _lines = await self._work(ctx, params)
        defaults = {"amount": 1, "instock_unknown": False, "bucket": ""}
        before = {k: proposal.payload.get(k, defaults.get(k, "")) for k in changes}
        try:
            await _queue_dep(ctx, "proposals").edit(proposal.id, changes)
        except ProposalError as exc:
            raise ActionError(str(exc)) from exc
        return Result(ctx.t("Zrobione. Propozycja poprawiona — zatwierdzasz ją na ekranie Do dodania.",
                            "Done. The proposal is corrected — you approve it on the Add screen."),
                      handle={"line": proposal.id, "before": before, "after": changes})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        from .intake.proposals import ProposalError

        handle = _job_handle(proposal)
        proposals = _queue_dep(ctx, "proposals")
        try:
            current = await proposals.get(int(handle["line"]))
        except (KeyError, TypeError, ValueError, ProposalError) as exc:
            raise ActionError(ctx.t("Tej propozycji już nie ma.", "That proposal is gone.")) from exc
        await waiting_proposal(ctx, current)
        for key, value in handle["after"].items():
            if current.payload.get(key) != value:
                raise ActionError(ctx.t("Ta propozycja była zmieniana od tamtej pory — nie cofam, żeby nie nadpisać poprawki.",
                                        "That proposal was changed since — I do not undo it, to keep the newer edit."))
        try:
            await proposals.edit(current.id, handle["before"])
        except ProposalError as exc:
            raise ActionError(str(exc)) from exc
        return ctx.t("Cofnięte. Propozycja wróciła do poprzednich wartości.", "Undone. The proposal has its old values back.")


# --- place_queue_item ---------------------------------------------------------------------------


@register
class PlaceQueueItem(ActionKind):
    """The place of a queue thing (`POST /api/intake/{id}/location` → `set_location_hint`) or of an
    order line (`PATCH /api/proposals/{id}` `{location}`): a hint kept until approval."""

    name = "place_queue_item"
    summary = ("Choose the box or compartment where a thing in the Add queue (or one order line) goes when it is "
               "approved. Never creates boxes; a box with compartments needs a compartment code.")
    params = {"item": ITEM_PARAM, "line": LINE_PARAM, "box": BOX_PARAM}
    required = ("box",)

    async def _target(self, ctx: ActionContext, raw: dict[str, Any]) -> tuple[str, Any, Any, str]:
        """("item" | "line", item, proposal or None, the place as it stands now)."""
        if raw.get("line") is not None:
            proposal, item = await resolve_line(ctx, raw["line"])
            await waiting_proposal(ctx, proposal)
            if item.kind != "order":  # the screen keeps an everyday item's place on the item
                proposal = None
        else:
            if raw.get("item") in (None, ""):
                raise ActionError(ctx.t("Podaj „item” albo „line”.", "Give 'item' or 'line'."))
            item, proposal = await resolve_item(ctx, raw["item"]), None
            if item.kind == "order":
                raise ActionError(ctx.t(
                    f"{order_name_of(item)} to zamówienie — podaj „line” albo użyj order_arrived z pudełkiem dla całości.",
                    f"{order_name_of(item)} is an order — give 'line', or use order_arrived with a box for the whole order."))
        if proposal is not None:
            return "line", item, proposal, str(proposal.payload.get("location") or "")
        if item.status != "pending":
            raise _not_waiting(ctx, item)
        if item.recovery:
            raise ActionError(ctx.t(f"{item_ref(ctx, item)} to sztuka z odzysku — jej miejsce ustawia ekran Odzysk.",
                                    f"{item_ref(ctx, item)} is a recovered piece — the Recovery screen sets its place."))
        return "item", item, None, str(item.location_hint or "")

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        mode, item, proposal, now = await self._target(ctx, raw)
        target, _locations = await whole_box_target(ctx, raw.get("box"), whole=False)
        if now.casefold() == target.code.casefold():
            raise ActionError(ctx.t(f"Miejsce jest już ustawione: {target.code}.", f"The place is already {target.code}."))
        who = item_ref(ctx, item) if mode == "item" else ctx.t(f"linii {proposal.id}", f"line {proposal.id}")
        params: dict[str, Any] = {"box": target.id}
        params.update({"item": f"item {item.id}"} if mode == "item" else {"line": proposal.id})
        name = clean(proposal.payload.get("name") if proposal is not None else (item.payload_text or ""), 80)
        lines = [f"{name} ({order_name_of(item) if mode == 'line' else item_ref(ctx, item)})".strip(),
                 ctx.t("Miejsce: ", "Place: ") + f"{now or ctx.t('brak', 'none')} → {target.code}",
                 ctx.t("To podpowiedź do zatwierdzenia — rzecz trafia tam dopiero po „Zatwierdź”.",
                       "A hint for approval — the thing goes there only when you approve it.")]
        if target.project_box:
            lines.append(ctx.t("To pudełko projektu — rzecz dostanie miejsce docelowe po rozpakowaniu.",
                               "This is a project box — the thing gets its target place when unpacked."))
        return Checked(params, ctx.t(f"Ustawić miejsce {who}: {now or 'brak'} → {target.code}",
                                     f"Set the place of {who}: {now or 'none'} → {target.code}"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .intake.proposals import ProposalError
        from .intake.queue import IntakeError

        mode, item, proposal, now = await self._target(ctx, params)
        target, _ = await whole_box_target(ctx, params.get("box"), whole=False)
        try:
            if mode == "line":
                await _queue_dep(ctx, "proposals").edit(proposal.id, {"location": target.code})
            else:
                await _queue_dep(ctx, "queue").set_location_hint(item.id, target.code)
        except (ProposalError, IntakeError) as exc:
            raise ActionError(str(exc)) from exc
        return Result(ctx.t(f"Zrobione. Miejsce: {target.code}.", f"Done. Place: {target.code}."),
                      handle={"mode": mode, "id": proposal.id if mode == "line" else item.id,
                              "before": now, "after": target.code})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        from .intake.proposals import ProposalError
        from .intake.queue import IntakeError

        handle = _job_handle(proposal)
        try:
            if handle["mode"] == "line":
                current = await _queue_dep(ctx, "proposals").get(int(handle["id"]))
                await waiting_proposal(ctx, current)
                here = str(current.payload.get("location") or "")
            else:
                item = await _queue_dep(ctx, "queue").get(int(handle["id"]))
                if item.status != "pending":
                    raise _not_waiting(ctx, item)
                here = str(item.location_hint or "")
            if here.casefold() != str(handle["after"]).casefold():
                raise ActionError(ctx.t("Miejsce zmieniono od tamtej pory — nie cofam, żeby nie nadpisać nowszego.",
                                        "The place was changed since — I do not undo it, to keep the newer one."))
            if handle["mode"] == "line":
                await _queue_dep(ctx, "proposals").edit(current.id, {"location": handle["before"]})
            else:
                await _queue_dep(ctx, "queue").set_location_hint(item.id, handle["before"])
        except (KeyError, TypeError, ValueError, ProposalError, IntakeError) as exc:
            if isinstance(exc, ActionError):
                raise
            raise ActionError(str(exc) or ctx.t("Nie da się cofnąć.", "Cannot undo.")) from exc
        return ctx.t("Cofnięte. Poprzednie miejsce wróciło.", "Undone. The previous place is back.")


# --- reanalyse_queue_item ---------------------------------------------------------------------------


@register
class ReanalyseQueueItem(ActionKind):
    """"Analizuj ponownie" (`POST /api/intake/{id}/reanalyse` → `ProposalReviewer.reanalyse`, then wake)."""

    name = "reanalyse_queue_item"
    summary = ("Ask the assistant to recognise a waiting thing in the Add queue again with the person's own words. "
               "Its waiting proposals are rejected for good: this cannot be undone.")
    params = {"item": ITEM_PARAM, "note": NOTE_FOR_ASSISTANT_PARAM}
    required = ("item", "note")
    can_undo = False

    async def _check(self, ctx: ActionContext, raw: dict[str, Any]) -> tuple[Any, str, int]:
        item = await resolve_item(ctx, raw.get("item"))
        if item.kind == "order":
            raise ActionError(ctx.t(f"{order_name_of(item)} to zamówienie — linie czyta się od nowa na ekranie zamówienia.",
                                    f"{order_name_of(item)} is an order — its lines are read again on the order's screen."))
        if item.status != "pending":
            raise _not_waiting(ctx, item)
        note = str(raw.get("note") if raw.get("note") is not None else "").strip()
        if not note:
            raise ActionError(ctx.t("Napisz wskazówkę dla asystenta.", "Write a hint for the assistant."))
        if len(note) > 2000:
            raise ActionError(ctx.t("Wskazówka dłuższa niż 2000 znaków.", "The hint is longer than 2000 characters."))
        waiting = await _queue_dep(ctx, "proposals").list(item_id=item.id, status="pending", limit=500)
        return item, note, len(waiting)

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        item, note, waiting = await self._check(ctx, raw)
        _queue_dep(ctx, "reviewer")
        lines = [ctx.t("Twoja wskazówka: ", "Your hint: ") + quoted(ctx, note, 150),
                 ctx.t(f"Obecne propozycje ({waiting}) zostaną odrzucone — tego nie da się cofnąć.",
                       f"The current proposals ({waiting}) will be rejected — this cannot be undone.")
                 if waiting else ctx.t("Tego nie da się cofnąć.", "This cannot be undone.")]
        return Checked({"item": f"item {item.id}", "note": note},
                       ctx.t(f"Rozpoznać {item_ref(ctx, item)} jeszcze raz z Twoją wskazówką?",
                             f"Recognise {item_ref(ctx, item)} again with your hint?"), lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .intake.proposals import ProposalError
        from .intake.queue import IntakeError

        item, note, _waiting = await self._check(ctx, params)
        try:
            await _queue_dep(ctx, "reviewer")().reanalyse(item.id, note)
        except (ProposalError, IntakeError) as exc:
            raise ActionError(str(exc)) from exc
        status = await wake_assistant(ctx, "recognize")
        return Result(ctx.t("Zrobione. Rzecz wróciła do rozpoznania. ", "Done. The thing is back in recognition. ")
                      + wake_text(ctx, status), handle={"wake": status})


# --- order_arrived -----------------------------------------------------------------------------------


async def resolve_order(ctx: ActionContext, wanted: Any) -> Any:
    """An order by "item N", the order number or its name (own name or file name)."""
    queue = _queue_dep(ctx, "queue")
    text = " ".join(str(wanted if wanted is not None else "").split())
    orders = await queue.orders()
    if m := re.fullmatch(r"(?:(?:item|pozycja|order|zamówienie)\s*)?#?(\d+)", text, re.IGNORECASE):
        hits = [o for o in orders if o.id == int(m[1])]
    else:
        key = fold(text)
        hits = [o for o in orders if key and key in (fold(o.order_ref), fold(o.order_name), fold(o.payload_text))]
        if not hits and key:
            hits = [o for o in orders if key in fold(f"{o.order_ref} {o.order_name} {o.payload_text}")]
    if len(hits) == 1:
        return hits[0]
    shown = "; ".join(f"item {o.id} „{order_name_of(o)}”" for o in (hits or orders)[:5])
    raise ActionError(ctx.t(
        f"{'Kilka zamówień pasuje' if hits else 'Nie ma takiego zamówienia'} do „{clean(text, 40)}”."
        + (f" {'Pasują' if hits else 'Są'}: {shown}." if shown else ""),
        f"{'Several orders match' if hits else 'No such order as'} '{clean(text, 40)}'."
        + (f" {'They are' if hits else 'There are'}: {shown}." if shown else "")))


@register
class OrderArrived(ActionKind):
    """The parcel is here, and optionally one box for every waiting line: `order-place` first, then
    `delivery`, like `add.js` (`orderPlace`); the places go back when the second step fails."""

    name = "order_arrived"
    summary = ("Mark an order's parcel as arrived and, when a box is given, set that one whole box for all its "
               "waiting lines. One card. Approving the lines stays on the order's screen.")
    params = {"order": ORDER_PARAM, "box": BOX_PARAM}
    required = ("order",)

    async def _work(self, ctx: ActionContext, raw: dict[str, Any]) -> tuple[Any, Any, int, bool]:
        """(order, target box or None, waiting lines, is the parcel still to be marked)."""
        order = await resolve_order(ctx, raw.get("order"))
        target = None
        waiting: list[Any] = []
        if raw.get("box") not in (None, ""):
            target, _ = await whole_box_target(ctx, raw["box"], whole=True)
            waiting = await _queue_dep(ctx, "proposals").list(item_id=order.id, status="pending", limit=2000)
            if not waiting:
                raise ActionError(ctx.t(f"„{order_name_of(order)}” nie ma czekających pozycji — nie ma czego układać.",
                                        f"'{order_name_of(order)}' has no waiting lines — nothing to place."))
        turn = order.delivery != "arrived"
        if not turn and target is None:
            raise ActionError(ctx.t(f"„{order_name_of(order)}” jest już oznaczone jako dostarczone.",
                                    f"'{order_name_of(order)}' is already marked as arrived."))
        return order, target, len(waiting), turn

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        order, target, n, turn = await self._work(ctx, raw)
        name = quoted(ctx, order_name_of(order))
        if target is None:
            title = ctx.t(f"Oznaczyć {name} jako dostarczone?", f"Mark {name} as arrived?")
        elif turn:
            title = ctx.t(f"Oznaczyć {name} jako dostarczone i ustawić {target.code} dla {n} pozycji?",
                          f"Mark {name} as arrived and set {target.code} for all {n} lines?")
        else:
            title = ctx.t(f"Ustawić {target.code} dla {n} pozycji zamówienia {name}?",
                          f"Set {target.code} for all {n} waiting lines of {name}?")
        lines = [ctx.t("Zamówienie: ", "Order: ") + name + (f" · {clean(order.order_ref, 40)}" if order.order_ref else "")]
        if turn:
            lines.append(ctx.t("Paczka: w drodze → dostarczona", "Parcel: in transit → arrived"))
        if target is not None:
            lines.append(ctx.t(f"Miejsce dla całości: {target.code} (każda pozycja nadal ma swoje miejsce docelowe).",
                               f"Place for the whole order: {target.code} (each line keeps its own target)."))
            if target.project_box:
                lines.append(ctx.t("To pudełko projektu — rzeczy dostaną miejsce docelowe po rozpakowaniu.",
                                   "This is a project box — the things get their target place when unpacked."))
        lines.append(ctx.t("Pozycje zatwierdzasz na ekranie zamówienia.", "You approve the lines on the order's screen."))
        params: dict[str, Any] = {"order": f"item {order.id}"}
        if target is not None:
            params["box"] = target.id
        return Checked(params, title, lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from .intake.queue import IntakeError

        order, target, n, turn = await self._work(ctx, params)
        proposals, queue = _queue_dep(ctx, "proposals"), _queue_dep(ctx, "queue")
        previous: list[dict[str, Any]] = []
        if target is not None:
            previous = await proposals.set_item_locations(order.id, target.code)
        if turn:
            try:
                await queue.set_delivery(order.id, "arrived")
            except IntakeError as exc:
                if previous:  # the screen puts the places back when the state does not save
                    await proposals.set_item_locations(
                        order.id, restore={int(r["proposal_id"]): r["location"] for r in previous})
                raise ActionError(str(exc)) from exc
        bits = ([ctx.t("Paczka dostarczona.", "Parcel arrived.")] if turn else [])
        if target is not None:
            bits.append(ctx.t(f"{len(previous)} pozycji → {target.code}.", f"{len(previous)} lines → {target.code}."))
        return Result(ctx.t("Zrobione. ", "Done. ") + " ".join(bits), url=f"#/add/orders/{order.id}",
                      handle={"order": order.id, "previous": previous, "turned": turn,
                              "code": target.code if target is not None else ""})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        from .intake.queue import IntakeError

        handle = _job_handle(proposal)
        proposals, queue = _queue_dep(ctx, "proposals"), _queue_dep(ctx, "queue")
        try:
            order = await queue.get(int(handle["order"]))
        except (KeyError, TypeError, ValueError, IntakeError) as exc:
            raise ActionError(ctx.t("Tego zamówienia już nie ma.", "That order is gone.")) from exc
        restored = 0
        if handle.get("previous"):
            # Lines approved in the meantime are not waiting any more: the function leaves them alone.
            back = await proposals.set_item_locations(
                order.id, restore={int(r["proposal_id"]): r["location"] for r in handle["previous"]})
            restored = len(back)
        if handle.get("turned") and order.delivery == "arrived":
            await queue.set_delivery(order.id, "in_transit")
        return ctx.t(f"Cofnięte. Miejsca ({restored}) i stan paczki wróciły.", f"Undone. The places ({restored}) and the parcel's state are back.")


# --- analyse_board ---------------------------------------------------------------------------------------


def _local_time(stamp: Any) -> str:
    from .assistant_jobs import _local_hhmm

    return _local_hhmm(str(stamp or ""))


@register
class AnalyseBoard(ActionKind):
    """"Zleć analizę" on a recovery board (`POST /api/assistant/recovery`): `ask_recovery`, then the
    same wake. Only the API engine takes it; every other case is a plain text for the model, no card."""

    name = "analyse_board"
    summary = ("Order the assistant to analyse a scrap-board photo (a recovery board) for parts worth desoldering. "
               "Only for a bench photo that is already marked as a recovery board.")
    params = {"photo": PHOTO_PARAM, "note": NOTE_FOR_ASSISTANT_PARAM}
    required = ("photo",)
    can_undo = True

    async def _check(self, ctx: ActionContext, raw: dict[str, Any]) -> tuple[str, dict[str, Any], str, str]:
        from . import assistant_jobs as aj
        from .assistant import config as assistant_config

        photos = ctx.extra.get("camera_photos")
        if photos is None:
            raise NoCard(ctx.t("Kopia zdjęć stołu jest tu niedostępna.", "The bench photo copy is not available here."))
        board = _board(ctx)
        photo = str(raw.get("photo") or "").strip().upper()
        engine = assistant_config()["engine"]
        meta = photos.meta(photo) if re.fullmatch(r"Z\d+", photo) else None
        recovery = (meta or {}).get("recovery")
        if isinstance(recovery, dict) and recovery.get("status") == "analyzed":
            count = len([c for c in (meta.get("candidates") or []) if isinstance(c, dict)])
            when = _when_local(recovery.get("analyzed_at"))
            raise NoCard(ctx.t(
                f"{photo} jest już przeanalizowane{(' ' + when) if when else ''}, kandydatów: {count}. "
                f"Otwórz [[photo:{photo}]] — karta nie jest potrzebna.",
                f"{photo} is already analysed{(' ' + when) if when else ''}, {count} candidates. "
                f"Open [[photo:{photo}]] — no card is needed."))
        refusal = aj.recovery_refusal(board, photos, photo, engine)
        if refusal is not None:
            job = aj.recovery_active(board, photo)
            if job is not None and refusal.status == 409 and "już jest zlecona" in refusal.detail:
                if job["state"] == "taken":
                    since = _local_time(job.get("updated_at"))
                    raise NoCard(ctx.t(f"Asystent analizuje {photo} od {since}. Wynik pojawi się na ekranie Odzysku.",
                                       f"The assistant has been analysing {photo} since {since}. The result will appear "
                                       "on the Recovery screen."))
                raise NoCard(ctx.t(f"Analiza {photo} jest już zlecona ({_local_time(job.get('created_at'))}) i czeka na asystenta.",
                                   f"The analysis of {photo} is already ordered ({_local_time(job.get('created_at'))}) "
                                   "and waits for the assistant."))
            if refusal.status == 409 and "tylko z silnikiem API" in refusal.detail:
                raise NoCard(ctx.t(
                    refusal.detail,
                    "Ordering a board analysis works only with the API engine (Settings → AI assistant). "
                    f'With the computer engine, type "/odzysk {photo}" in the assistant\'s session.'))
            if refusal.status == 409 and "nie jest płytką" in refusal.detail:
                raise NoCard(ctx.t(
                    f"{photo} nie jest jeszcze płytką do odzysku. Najpierw oznacz je jako płytkę na ekranie zdjęcia "
                    f"([[photo:{photo}]]), potem zleć analizę.",
                    f"{photo} is not a recovery board yet. Mark it as a board on the photo's screen first "
                    f"([[photo:{photo}]]), then order the analysis."))
            raise NoCard(refusal.detail)
        note = str(raw.get("note") if raw.get("note") is not None else "").strip()
        if len(note) > 2000:
            raise ActionError(ctx.t("Notatka dłuższa niż 2000 znaków.", "The note is longer than 2000 characters."))
        return photo, meta or {}, note, engine

    async def check(self, ctx: ActionContext, raw: dict[str, Any]) -> Checked:
        photo, meta, note, _engine = await self._check(ctx, raw)
        described = clean((meta.get("recovery") or {}).get("board"), 120)
        lines = ([ctx.t("Płytka: ", "Board: ") + quoted(ctx, described, 120)] if described else [])
        if note:
            lines.append(ctx.t("Twoja notatka: ", "Your note: ") + quoted(ctx, note, 150))
        lines.append(ctx.t("Asystent obejrzy zdjęcie z kopii huba i zaproponuje elementy do wylutowania. "
                           "Kandydaci pojawią się na ekranie Odzysku.",
                           "The assistant will look at the photo from the hub's copy and propose parts to desolder. "
                           "The candidates will appear on the Recovery screen."))
        params: dict[str, Any] = {"photo": photo}
        if note:
            params["note"] = note
        return Checked(params, ctx.t(f"Zlecić analizę {photo} asystentowi?", f"Order the analysis of {photo} from the assistant?"),
                       lines)

    async def execute(self, ctx: ActionContext, params: dict[str, Any]) -> Result:
        from . import assistant_jobs as aj

        photo, _meta, note, engine = await self._check(ctx, params)
        try:
            job = await aj.ask_recovery(_board(ctx), ctx.extra["camera_photos"], photo, note, engine=engine)
        except aj.JobError as exc:
            raise ActionError(exc.detail) from exc
        status = await wake_assistant(ctx, "recovery")
        online = ctx.extra.get("bench_online")
        if callable(online) and not online():
            text = ctx.t("Zlecone. Stanowisko kamery jest teraz wyłączone, a wynik zapisuje się na nim — asystent "
                         "zacznie, gdy stanowisko się połączy.",
                         "Ordered. The camera bench is off right now and the result is saved there — the assistant "
                         "starts once the bench connects.")
        elif status:
            text = wake_text(ctx, status) + " " + ctx.t(f"Kandydaci pojawią się na ekranie Odzysku przy {photo}.",
                                                       f"The candidates will appear on the Recovery screen at {photo}.")
        else:
            text = ctx.t("Zlecone. Asystent sprawdza zlecenia co 5 minut.", "Ordered. The assistant checks for jobs every 5 minutes.")
        return Result(text, url=f"#/module/camera/recovery/{photo}", handle={"job": job["id"], "wake": status})

    async def undo(self, ctx: ActionContext, proposal: dict[str, Any]) -> str:
        from . import assistant_jobs as aj

        job_id = _job_handle(proposal).get("job")
        if not job_id:
            raise ActionError(ctx.t("Nie wiem, które zlecenie odwołać.", "I do not know which job to call off."))
        try:
            aj.cancel_recovery(_board(ctx), int(job_id))
        except KeyError as exc:
            raise ActionError(ctx.t("Tego zlecenia już nie ma.", "That job is gone.")) from exc
        except aj.JobError as exc:
            raise _cannot_cancel(ctx) from exc
        return ctx.t("Cofnięte. Zlecenie analizy odwołane.", "Undone. The analysis order is called off.")


def _when_local(stamp: Any) -> str:
    """"26.11 14:06" from a stored UTC time; "" when unreadable."""
    try:
        moment = datetime.fromisoformat(str(stamp))
    except (TypeError, ValueError):
        return ""
    from .assistant import local_zone

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(local_zone()).strftime("%d.%m %H:%M")


# --- the tool the model calls ----------------------------------------------------------


def propose_tool() -> dict[str, Any]:
    """`propose_action` for the API, generated from the registry: every kind
    and every parameter (with the kinds that use it) appears automatically."""
    props: dict[str, Any] = {
        "kind": {"type": "string", "enum": list(REGISTRY),
                 "description": "Which change. One of: " + ", ".join(REGISTRY) + "."},
    }
    users: dict[str, list[str]] = {}
    for kind in REGISTRY.values():
        for pname, spec in kind.params.items():
            users.setdefault(pname, []).append(kind.name)
            if pname in props and props[pname]["type"] != spec.type:
                raise ValueError(f"parameter {pname!r} has two types in the registry")
            entry = {"type": spec.type, "description": spec.description}
            if spec.enum:
                entry["enum"] = list(spec.enum)
            props.setdefault(pname, entry)
    props.setdefault("photo", {"type": PHOTO_PARAM.type, "description": PHOTO_PARAM.description})
    for pname, kinds in users.items():
        # A parameter most kinds share ("part") needs no list of them: each kind's line below names its own.
        if len(kinds) <= 3:
            props[pname]["description"] = f"({', '.join(kinds)}) {props[pname]['description']}"
    kinds_text = "\n".join(
        f"- {k.name}: {k.summary} Parameters: {', '.join(k.params)}"
        + (f" (required: {', '.join(k.required)})" if k.required else "") + "."
        for k in REGISTRY.values()
    )
    return {
        "name": "propose_action",
        "description": (
            "Propose ONE change to the inventory. Nothing is written now: the person sees a card "
            "built by the hub from your parameters, with the buttons \"Zrób\" (do it) and \"Nie\", "
            "and decides. Never say the change is done — say it waits on the card. Pass only the "
            "parameters of the chosen kind. If the parameters are wrong you get an error that says "
            "why: fix them or tell the person. Kinds:\n" + kinds_text
        ),
        "input_schema": {"type": "object", "properties": props, "required": ["kind"]},
    }


def kind_of(name: Any) -> ActionKind | None:
    return REGISTRY.get(str(name or ""))


# --- the card's life -------------------------------------------------------------------


def view(p: dict[str, Any]) -> dict[str, Any]:
    """A stored card in the contract's shape."""
    state = p["state"]
    # Transient internal states are shown as the state they come from.
    shown = {"executing": "pending", "undoing": "done"}.get(state, state)
    kind = REGISTRY.get(p["kind"])
    can_undo = state == "done" and bool(p["batch"]) and kind is not None and kind.can_undo
    return {
        "id": p["id"],
        "conversation_id": p["conversation_id"],
        "kind": p["kind"],
        "title": p["title"],
        "lines": list(p["lines"]),
        "state": shown,
        "expires_at": p["expires_at"],
        "result": {"text": p["result_text"], "url": p["result_url"]},
        "handle": p.get("handle"),  # what the kind returned (job id, suggestion…); null before it is done
        "can_undo": can_undo,
    }


async def propose(chat: ChatStore, ctx: ActionContext, cid: int, mid: int,
                  raw: dict[str, Any], *, ttl_s: int = PROPOSAL_TTL_S) -> dict[str, Any]:
    """Check a proposal from the model and store it as a pending card.
    Raises ActionError (nothing stored) when it cannot be proposed."""
    kind = kind_of(raw.get("kind"))
    if kind is None:
        raise ActionError(ctx.t(
            f"Nieznany rodzaj zmiany {clean(raw.get('kind'), 40)!r}. Dostępne: {', '.join(REGISTRY)}.",
            f"Unknown kind {clean(raw.get('kind'), 40)!r}. Available: {', '.join(REGISTRY)}.",
        ))
    given = {k: v for k, v in raw.items() if k != "kind" and v is not None}
    foreign = sorted(set(given) - set(kind.params))
    if foreign:
        raise ActionError(ctx.t(
            f"Parametry {', '.join(foreign)} nie należą do „{kind.name}” (ma: {', '.join(kind.params)}).",
            f"Parameters {', '.join(foreign)} do not belong to '{kind.name}' (it takes: {', '.join(kind.params)}).",
        ))
    missing = [k for k in kind.required if given.get(k) in (None, "")]
    if missing:
        raise ActionError(ctx.t(f"Brakuje parametrów: {', '.join(missing)}.", f"Missing parameters: {', '.join(missing)}."))
    try:
        checked = await kind.check(ctx, given)
    except (ActionError, StoreError):
        raise
    except Exception as exc:  # noqa: BLE001 — a kind's own bug must not end the whole turn
        logger.exception("Chat action %s: check failed", kind.name)
        raise ActionError(ctx.t("Nie udało się sprawdzić tej zmiany (błąd wewnętrzny huba).",
                                "Could not check this change (an internal hub error).")) from exc
    expires = (datetime.now(UTC) + timedelta(seconds=ttl_s))
    return chat.add_proposal(
        cid, mid, kind=kind.name, params=checked.params, title=checked.title,
        lines=[clean(line, 200) for line in checked.lines], lang=ctx.lang,
        expires_at=now_iso(expires),
    )


def _owned(chat: ChatStore, cid: int, pid: int) -> dict[str, Any]:
    try:
        p = chat.proposal(pid)
    except KeyError:
        raise ProposalMissing(pid) from None
    if p["conversation_id"] != cid:
        raise ProposalMissing(pid)
    return p


def _refusal(p: dict[str, Any]) -> str:
    lang = p.get("lang") or "pl"
    texts = {
        "expired": ("Ta propozycja wygasła — poproś o nią jeszcze raz.", "This proposal has expired — ask for it again."),
        "done": ("To już zostało zrobione.", "This has already been done."),
        "executing": ("To się właśnie wykonuje.", "This is being done right now."),
        "rejected": ("Ta propozycja została odrzucona.", "This proposal was rejected."),
        "failed": ("Ta propozycja się nie udała — poproś o nową.", "This proposal failed — ask for a new one."),
        "undone": ("To zostało już cofnięte.", "This has already been undone."),
        "undoing": ("To się właśnie cofa.", "This is being undone right now."),
        "pending": ("Ta propozycja jeszcze czeka na decyzję.", "This proposal is still waiting for a decision."),
    }
    pl, en = texts.get(p["state"], ("Nie można tego zrobić w tym stanie.", "Not possible in this state."))
    return en if lang == "en" else pl


def _context(store: Any, lang: str, cid: int,
             factory: Callable[[str, int], ActionContext] | None) -> ActionContext:
    """The context of a card's confirm/undo: the engine's (every field filled) or a bare one."""
    if factory is not None:
        return factory(lang, cid)
    return ActionContext(store=store, lang=lang, conversation_id=cid)


async def confirm(chat: ChatStore, store: Any, cid: int, pid: int, *,
                  ctx_factory: Callable[[str, int], ActionContext] | None = None) -> dict[str, Any]:
    """Execute a pending card once. Returns the card (state done or failed).
    Raises ProposalMissing / ProposalConflict."""
    p = _owned(chat, cid, pid)
    if p["state"] != "pending":
        raise ProposalConflict(_refusal(p))
    if not chat.move_state(pid, "pending", "executing", require_fresh=True):
        # Another confirm won, or the time ran out at this very moment.
        p = _owned(chat, cid, pid)
        if p["state"] == "pending":
            chat.move_state(pid, "pending", "expired")
            p = _owned(chat, cid, pid)
        raise ProposalConflict(_refusal(p))
    ctx = _context(store, p["lang"] or "pl", cid, ctx_factory)
    kind = kind_of(p["kind"])
    if kind is None:
        chat.move_state(pid, "executing", "failed",
                        result_text=ctx.t("Nieznany rodzaj zmiany.", "Unknown kind of change."))
        return view(_owned(chat, cid, pid))
    try:
        # The inventory may have changed since the card was shown.
        checked = await kind.check(ctx, dict(p["params"]))
    except ActionError as exc:
        chat.move_state(pid, "executing", "failed", result_text=str(exc))
        return view(_owned(chat, cid, pid))
    failure: str | None = None
    result = Result("")
    with one_action() as batch:
        try:
            result = await kind.execute(ctx, checked.params)
        except ActionError as exc:
            failure = str(exc)
        except StoreError as exc:
            failure = ctx.t(f"Nie udało się: {exc}", f"It did not work: {exc}")
        except Exception as exc:  # noqa: BLE001 — the warsztat_edit errors and anything else
            from .warsztat_edit import EditError

            if isinstance(exc, EditError):
                failure = ctx.t(f"Nie udało się: {exc}", f"It did not work: {exc}")
            else:
                logger.exception("Chat action %s #%s failed", p["kind"], pid)
                failure = ctx.t("Nie udało się (błąd wewnętrzny huba).", "It did not work (an internal hub error).")
    if failure is not None:
        # All or nothing: take back what this batch already wrote.
        try:
            await store.undo(batch)
        except StoreNotFound:
            pass  # nothing was written
        except StoreError:
            logger.exception("Chat action %s #%s: rollback of %s failed", p["kind"], pid, batch)
            failure += " " + ctx.t("Uwaga: część zmian mogła zostać — sprawdź Historię.",
                                   "Note: some changes may remain — check History.")
        chat.move_state(pid, "executing", "failed", result_text=failure)
        return view(_owned(chat, cid, pid))
    chat.move_state(pid, "executing", "done", result_text=result.text, result_url=result.url,
                    batch=batch, handle=result.handle)
    return view(_owned(chat, cid, pid))


async def reject(chat: ChatStore, cid: int, pid: int) -> dict[str, Any]:
    p = _owned(chat, cid, pid)
    if p["state"] != "pending" or not chat.move_state(pid, "pending", "rejected"):
        raise ProposalConflict(_refusal(_owned(chat, cid, pid)))
    return view(_owned(chat, cid, pid))


async def undo(chat: ChatStore, store: Any, cid: int, pid: int, *,
               ctx_factory: Callable[[str, int], ActionContext] | None = None) -> dict[str, Any]:
    p = _owned(chat, cid, pid)
    kind = kind_of(p["kind"])
    lang = p["lang"] or "pl"
    if p["state"] != "done" or not p["batch"] or kind is None or not kind.can_undo:
        if p["state"] in ("undone", "undoing"):
            raise ProposalConflict(_refusal(p))
        raise ProposalConflict("Tego nie da się cofnąć." if lang != "en" else "This cannot be undone.")
    if not chat.move_state(pid, "done", "undoing"):
        raise ProposalConflict(_refusal(_owned(chat, cid, pid)))
    ctx = _context(store, lang, cid, ctx_factory)
    try:
        text = await kind.undo(ctx, p)
    except (StoreRefused, StoreNotFound, ActionError) as exc:
        chat.move_state(pid, "undoing", "done")
        raise ProposalConflict(str(exc)) from exc
    except Exception:
        chat.move_state(pid, "undoing", "done")
        raise
    chat.move_state(pid, "undoing", "undone", result_text=text)
    return view(_owned(chat, cid, pid))


def history_line(p: dict[str, Any]) -> str:
    """How a card is replayed to the model in later turns."""
    shown = view(p)
    tail = f", {shown['result']['text']}" if shown["result"]["text"] else ""
    return f'(proposed action #{p["id"]} {json.dumps(p["title"], ensure_ascii=False)}: {shown["state"]}{tail})'
