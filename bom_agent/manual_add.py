"""Adding a part by hand (step U3 of the HobbyLab Hub layout).

The person knows what they hold — a name, a catalogue number, or a hit from
a supplier's catalogue. A new part still goes through the assistant like a
photo does: the typed data becomes a queue item, the assistant prepares a
proposal (it picks the category when the person did not), and the person
approves it. More pieces
of a part already in the inventory are added at once.

The bag number ("P417") comes from the queue item, so there is one series of
numbers. More pieces of a known part in a new bag get a `manual` queue item
committed at once, which keeps the trace of where stock came from.

Supplier data (photo, datasheet, parameters, shop link) is a bonus: when the
supplier does not answer, the approval still goes through and the reason comes
back as a warning, not as a failure.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from .enrich import EnrichError, PartEnricher
from .intake.proposals import ProposalError
from .intake.queue import IntakeQueue
from .sources import SourceError, SourceRecorder
from .store import Accuracy, Store, StoreError
from .warsztat_edit import QUANTITY_KINDS, EditError

SUPPLIER_TIMEOUT = 12.0  # seconds per supplier in a search
MAX_HITS_PER_SUPPLIER = 6


@dataclass
class Quantity:
    kind: str
    amount: float

    @classmethod
    def parse(cls, raw: Any) -> Quantity:
        raw = raw or {}
        kind = str(raw.get("kind") or "exact")
        if kind not in QUANTITY_KINDS:
            raise EditError(f"Nieznana postać ilości: {kind!r}.")
        if kind == "some":
            return cls(kind, 0.0)
        try:
            amount = float(raw.get("n"))
        except (TypeError, ValueError) as exc:
            raise EditError("Podaj liczbę sztuk.") from exc
        if amount < 0:
            raise EditError("Liczba sztuk nie może być ujemna.")
        return cls(kind, amount)

    @property
    def accuracy(self) -> Accuracy:
        return QUANTITY_KINDS[self.kind]


@dataclass
class Added:
    part_id: int
    label: str = ""
    merged: bool = False  # the amount went into stock already in that box
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "label": self.label,
            "merged": self.merged,
            "warnings": self.warnings,
        }


async def _reserve_label(queue: IntakeQueue, text: str) -> tuple[int, str]:
    item = await queue.add_text(text or "manual", kind="manual")
    return item.id, item.label


async def _close_item(queue: IntakeQueue, item_id: int, refs: list[str]) -> None:
    await queue.commit(item_id, result={"manual": True}, partdb_refs=refs)


def review_note(spec: dict[str, Any], box_label: str = "") -> str:
    """What the person typed, as a note for the assistant who prepares the
    proposal. Plain lines: the assistant reads it like a person would."""
    lines = ["Added by hand in the app — the person holds this part."]
    for key, label in (
        ("name", "Name"),
        ("mpn", "Part number"),
        ("manufacturer", "Manufacturer"),
        ("package", "Package"),
        ("mount", "Mount"),
        ("description", "What it is"),
        ("notes", "Notes"),
    ):
        value = str(spec.get(key) or "").strip()
        if value:
            lines.append(f"{label}: {value}")
    quantity = Quantity.parse(spec.get("quantity"))
    if quantity.kind == "exact":
        lines.append(f"Quantity: {quantity.amount:g} (counted)")
    elif quantity.kind == "approx":
        lines.append(
            f"Quantity: about {quantity.amount:g} "
            "(estimate — use the approximate shape)"
        )
    else:
        lines.append("Quantity: some, not counted")
    if box_label:
        lines.append(
            f"Box: {box_label} (chosen by the person — use it as the location)"
        )
    category = str(spec.get("category_name") or "").strip()
    section = str(spec.get("section_name") or "").strip()
    if section:
        lines.append(
            f"Section: {section} (chosen by the person — the part belongs to this "
            "section, whatever it looks like)"
        )
    if category:
        lines.append(f"Category: {category} (chosen by the person)")
    elif section:
        lines.append(
            f"Category: not chosen — propose the best fitting category of the section "
            f"{section}; a new one write as \"{section} → Category\"."
        )
    else:
        lines.append("Category: not chosen — propose the best fitting existing category.")
    supplier = spec.get("supplier") or {}
    if supplier.get("key") and supplier.get("id"):
        shop = str(supplier.get("name") or supplier["key"]).upper()
        lines.append(
            f"Supplier record picked by the person: {shop} "
            f"{supplier['id']} {supplier.get('url') or ''}".rstrip()
            + " — its photo, datasheet and parameters are added after approval; "
            "use it for the name and the category."
        )
    return "\n".join(lines)


async def _checked(
    store: Store, spec: dict[str, Any], photos: list[tuple[bytes, str]]
) -> tuple[dict[str, Any], Quantity, str]:
    """What the person typed, checked against the inventory. Returns the spec
    with `category_name` / `section_name` added, the quantity and the box code.
    Raises `EditError` (or `StoreNotFound` for a missing box); writes nothing."""
    name = str(spec.get("name") or spec.get("mpn") or "").strip()
    if not name and not photos:
        raise EditError("Wpisz, co to jest, albo dodaj zdjęcie.")
    quantity = Quantity.parse(spec.get("quantity"))
    box = spec.get("box")
    box_label = ""
    if box not in (None, ""):
        location = await store.get_location(int(box))  # a missing box stops here
        box_label = location.code
    category = spec.get("category")
    category_section = None
    if category not in (None, ""):
        known = {c.id: c for c in await store.list_categories()}
        if int(category) not in known:
            raise EditError("Nie ma takiej kategorii.")
        spec = {**spec, "category_name": known[int(category)].name}
        category_section = getattr(known[int(category)], "section_id", None)
    section = spec.get("section")
    if section not in (None, ""):
        names = {s.id: s.name for s in await store.list_sections()}
        if int(section) not in names:
            raise EditError("Nie ma takiego działu.")
        if category_section is not None and category_section != int(section):
            raise EditError("Ta kategoria należy do innego działu.")
        spec = {**spec, "section_name": names[int(section)]}
    return spec, quantity, box_label


async def _queue_item(
    queue: IntakeQueue,
    spec: dict[str, Any],
    note: str,
    photos: list[tuple[bytes, str]],
    quantity: Quantity,
    box_label: str,
) -> Any:
    """The queue item that holds the bag number, the photos and the typed note.
    Does not ask for recognition — the caller decides whether the assistant
    looks at it."""
    if photos:
        (content, suffix), *more = photos
        item = await queue.add_photo(
            content, suffix=suffix, location_hint=box_label or None
        )
        for extra, extra_suffix in more:
            await queue.add_photo(extra, suffix=extra_suffix, parent_id=item.id)
        await queue.set_photo_note(item.id, note)
        if (
            quantity.kind == "exact"
            and quantity.amount == int(quantity.amount)
            and quantity.amount > 0
        ):
            await queue.set_qty(item.id, int(quantity.amount))
    else:
        item = await queue.add_text(
            note, kind="manual", location_hint=box_label or None
        )
    supplier = spec.get("supplier") or {}
    if supplier.get("key") and supplier.get("id"):
        await queue.set_supplier(item.id, supplier)
    return item


async def submit_for_review(
    store: Store,
    queue: IntakeQueue,
    spec: dict[str, Any],
    photos: list[tuple[bytes, str]],
) -> Any:
    """Adding by hand goes the same way as a photo from the phone: a queue item
    with a bag number, asked for recognition. The assistant prepares the
    proposal (and the category when the person left it out); nothing reaches
    the inventory before the person approves it."""
    spec, quantity, box_label = await _checked(store, spec, photos)
    note = review_note(spec, box_label)
    item = await _queue_item(queue, spec, note, photos, quantity, box_label)
    return await queue.request_recognition(item.id, wanted=True)


# --- direct add: the part is written now, the assistant completes it later ---------

UNSORTED_CATEGORY = "Do uporządkowania"
DIRECT_FIELDS = ("manufacturer", "package", "mount", "datasheet_url", "shop_url")
DIRECT_NOTE = (
    "Dodane ręcznie i od razu zapisane w magazynie. Uzupełnij kartę: kategoria "
    "(gdy »Do uporządkowania«), opis, numer katalogowy, datasheet, link. Nazwy, "
    "pudełka i ilości nie zmieniaj bez wyraźnego powodu."
)
DIRECT_NOTE_MAX = 2000  # the limit of a note for the assistant (assistant_jobs)


def direct_review_note(typed: str) -> str:
    """The note of the `review` job for a part added at once: the standing
    request, then what the person typed — cut to the job's limit."""
    text = DIRECT_NOTE
    typed = str(typed or "").strip()
    if typed:
        text = f"{text}\n\n{typed}"
    if len(text) > DIRECT_NOTE_MAX:
        text = text[: DIRECT_NOTE_MAX - 1].rstrip() + "…"
    return text


class DirectPending(EditError):
    """The direct add stopped before the part was written: the proposal waits
    on the Add screen (`similar` parts need the person's answer)."""

    def __init__(
        self, message: str, proposal_id: int, similar: list[dict[str, Any]]
    ) -> None:
        super().__init__(message)
        self.proposal_id = proposal_id
        self.similar = similar


@dataclass
class Direct:
    added: Added
    item_id: int
    proposal_id: int
    refs: list[str]
    job: dict[str, Any] | None = None  # the `review` job for the assistant
    wake: str = ""  # what waking the assistant said


async def commit_direct(
    store: Store,
    queue: IntakeQueue,
    reviewer: Any,
    spec: dict[str, Any],
    photos: list[tuple[bytes, str]],
) -> Direct:
    """Add a NEW part at once (stage 5 of hub2): name, section (or category)
    and box are known, so the typed data becomes a proposal that is approved
    straight away through the same `ProposalReviewer.approve` as a tap on the
    Add screen. The assistant only completes the card afterwards (a `review`
    job, queued by the reviewer's `after_direct` hook).

    Nothing is written when the check fails. A part similar to this one stops
    the add with `DirectPending`; the proposal stays waiting for the answer."""
    name = str(spec.get("name") or "").strip()
    has_where = spec.get("category") not in (None, "") or spec.get("section") not in (
        None,
        "",
    )
    if not name or spec.get("box") in (None, "") or not has_where:
        raise EditError("Brakuje nazwy, działu albo pudełka")
    spec, quantity, box_label = await _checked(store, spec, photos)

    sections = {s.id: s.name for s in await store.list_sections()}
    category = ""
    if spec.get("category") not in (None, ""):
        chosen = next(
            c for c in await store.list_categories() if c.id == int(spec["category"])
        )
        owner = sections.get(getattr(chosen, "section_id", None) or -1, "")
        category = f"{owner} → {chosen.name}" if owner else chosen.name
    else:
        category = f"{spec['section_name']} → {UNSORTED_CATEGORY}"

    note = review_note(spec, box_label)
    item = await _queue_item(queue, spec, note, photos, quantity, box_label)

    payload: dict[str, Any] = {
        "name": name,
        "amount": 0 if quantity.kind == "some" else quantity.amount,
        "instock_unknown": quantity.kind != "exact",
        "category": category,
        "note": str(spec.get("notes") or "").strip(),
        "location": box_label,
        "enrich_after": True,
    }
    for key in ("mpn", "description"):
        payload[key] = str(spec.get(key) or "").strip()
    fields = {
        key: str(spec.get(key) or "").strip()
        for key in DIRECT_FIELDS
        if str(spec.get(key) or "").strip()
    }
    if fields:
        payload["fields"] = fields

    (proposal,) = await reviewer.store.create(item.id, [(payload, {"action": "create"})])
    reviewer.written.clear()
    try:
        _, refs = await reviewer.approve(proposal.id, spec.get("decision"))
    except ProposalError as exc:
        raise DirectPending(str(exc), proposal.id, exc.similar) from exc
    wrote = reviewer.written[-1] if reviewer.written else None
    if wrote is None:  # cannot happen with one proposal on one part
        raise EditError("Zapis się udał, ale nie wiadomo, która to część.")
    answer = wrote.get("direct") or {}
    added = Added(
        wrote["part_id"],
        item.label,
        merged=not wrote["created"],
        warnings=list(reviewer.warnings),
    )
    return Direct(
        added, item.id, proposal.id, refs, job=answer.get("job"), wake=answer.get("wake", "")
    )


async def apply_picked_supplier(
    store: Store, catalog: Any, item: Any, refs: list[str]
) -> list[str]:
    """After approval: the supplier record the person picked fills the new
    part. Parts merged into existing ones are left alone."""
    supplier = getattr(item, "supplier", None) or {}
    if not (supplier.get("key") and supplier.get("id")):
        return []
    warnings: list[str] = []
    for ref in refs:
        kind, _, number = str(ref).rpartition("/")
        if kind.endswith("part") and number.isdigit():
            warnings += await _from_supplier(store, catalog, int(number), supplier)
    return warnings


async def _from_supplier(
    store: Store, catalog: Any, part_id: int, supplier: dict[str, Any]
) -> list[str]:
    """Photo, datasheet and parameters, then the shop link. Never raises."""
    warnings: list[str] = []
    key, ident = str(supplier["key"]), str(supplier["id"])
    try:
        enricher = PartEnricher(store, catalog)
        plan = await enricher.plan(
            parts=[str(part_id)], provider_key=key, provider_id=ident
        )
        if plan.useful:
            await enricher.execute(plan)
        warnings += plan.warnings
    except (EnrichError, StoreError) as exc:
        warnings.append(f"{key.upper()}: {exc}")
    url = str(supplier.get("url") or "")
    if url:
        try:
            recorder = SourceRecorder(store)
            plan = await recorder.plan(
                str(part_id),
                str(supplier.get("name") or key.upper()),
                supplier_part_number=ident,
                product_url=url,
            )
            if not plan.empty:
                await recorder.execute(plan)
        except (SourceError, StoreError) as exc:
            warnings.append(f"{key.upper()}: {exc}")
    return warnings


async def add_to_existing(
    store: Store, queue: IntakeQueue, part_id: int, spec: dict[str, Any]
) -> Added:
    """More pieces of a part already in the inventory.

    Same box and both amounts of the same kind: the amounts add up in that
    stock entry (4 + 5 → 9). Otherwise a new stock entry, with a new bag
    number when asked — it is a new bag.
    """
    quantity = Quantity.parse(spec.get("quantity"))
    box = spec.get("box")
    box_id = None if box in (None, "") else int(box)
    part = await store.get_part(part_id, full=False)

    same_box = next(
        (
            entry
            for entry in part.stock
            if (entry.location.id if entry.location else None) == box_id
        ),
        None,
    )
    if same_box is not None and (
        quantity.kind == "some" or same_box.accuracy is quantity.accuracy
    ):
        if quantity.kind != "some":
            await store.update_stock(
                same_box.id, amount=float(same_box.amount or 0) + quantity.amount
            )
        return Added(part_id, same_box.label or "", merged=True)

    item_id, label = (None, "")
    if spec.get("label", True):
        item_id, label = await _reserve_label(queue, part.name)
    stock_ref = await store.add_stock(
        part_id,
        amount=quantity.amount,
        accuracy=quantity.accuracy,
        location_id=box_id,
        label=label,
    )
    if item_id is not None:
        await _close_item(queue, item_id, [part.ref, stock_ref])
    return Added(part_id, label)


# --- series: a whole tray typed row by row (manual-add mock-up 12) ---------------


def _slot_order(code: str) -> tuple:
    """"A/A3/07" sorts after "A/A3/6" by number, not by text."""
    return tuple(
        (0, int(bit), "") if bit.isdigit() else (1, 0, bit) for bit in code.split("/")
    )


async def next_series_box(store: Store, box_id: int, taken: set[int]) -> tuple[int, bool]:
    """The compartment for the next row of a series into `box_id`: the first
    empty one inside it (no stock, not used earlier in this series), or a new
    one named by the inventory's box scheme. Returns (box id, created)."""
    from .warsztat_edit import create_box

    locations = await store.list_locations()
    children = sorted(
        (loc for loc in locations if loc.parent_id == box_id),
        key=lambda loc: _slot_order(loc.code),
    )
    occupied = {
        entry.location.id
        for part in await store.list_parts()
        for entry in part.stock
        if entry.location is not None
    }
    for child in children:
        if child.id not in occupied and child.id not in taken:
            return int(child.id), False
    made = await create_box(store, box_id)
    return int(made.id), True


async def series_row(
    store: Store, queue: IntakeQueue, spec: dict[str, Any]
) -> dict[str, Any]:
    """One row of a series: `{text, quantity, box, per_slot, taken, part_id,
    section}`.

    A part already in the inventory (`part_id`, the hint the person accepted)
    gets the pieces at once, with history and undo. A new one goes to the
    assistant like any part typed by hand — the box is its location hint.
    With `per_slot` each row takes the next compartment of the box."""
    box = spec.get("box")
    target = None if box in (None, "") else int(box)
    created = False
    if target is not None and spec.get("per_slot"):
        taken = {int(x) for x in spec.get("taken") or []}
        target, created = await next_series_box(store, target, taken)
    out: dict[str, Any] = {"box": target, "created_box": created}
    part_id = spec.get("part_id")
    if part_id not in (None, ""):
        added = await add_to_existing(
            store,
            queue,
            int(part_id),
            {"quantity": spec.get("quantity"), "box": target, "label": True},
        )
        return {**out, "kind": "stock", **added.as_dict()}
    text = str(spec.get("text") or "").strip()
    if not text:
        raise EditError("Wpisz, co to jest.")
    item = await submit_for_review(
        store,
        queue,
        {
            "name": text,
            "quantity": spec.get("quantity"),
            "box": target,
            "section": spec.get("section"),
        },
        [],
    )
    return {**out, "kind": "review", "item_id": item.id, "label": item.label}


async def search_suppliers(catalog: Any, phrase: str) -> dict[str, Any]:
    """Ask every connected supplier at once; a slow or failing one does not
    hide the others."""
    phrase = phrase.strip()
    if len(phrase) < 2:
        return {"hits": [], "errors": []}
    providers = await catalog.list_info_providers()
    names = {p["key"]: p.get("name") or p["key"].upper() for p in providers}

    async def one(key: str) -> tuple[str, list[dict[str, Any]], str]:
        try:
            hits = await asyncio.wait_for(
                catalog.search_info_providers(phrase, [key]), SUPPLIER_TIMEOUT
            )
            return key, hits[:MAX_HITS_PER_SUPPLIER], ""
        except TimeoutError:
            return key, [], "timeout"
        except StoreError as exc:
            return key, [], str(exc)[:200]

    hits: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for key, found, error in await asyncio.gather(*(one(k) for k in names)):
        if error:
            errors.append({"supplier": key, "name": names[key], "error": error})
        for hit in found:
            hits.append(
                {
                    "supplier": key,
                    "supplier_name": names[key],
                    "id": hit.get("provider_id") or "",
                    "name": hit.get("name") or "",
                    "mpn": hit.get("mpn") or "",
                    "manufacturer": hit.get("manufacturer") or "",
                    "description": hit.get("description") or "",
                    "category": hit.get("category") or "",
                    "url": hit.get("provider_url") or "",
                    "image": hit.get("preview_image_url") or "",
                }
            )
    return {"hits": hits, "errors": errors}
