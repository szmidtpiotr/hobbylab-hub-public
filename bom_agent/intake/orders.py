"""Supplier order documents in the intake queue (ADR-042).

A person uploads an invoice, a packing list or a screenshot of an order. The
agent reads it — this module only hands the document over in a readable form,
checks the lines the agent read against the supplier catalogues, and after
approval records where the part was bought.

Reading is the agent's job, not a parser's: every shop lays its documents out
differently and changes the layout without notice (ADR-042, "rejected").
"""

from __future__ import annotations

import asyncio
import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..naming import normalize
from .images import prepare_for_agent

logger = logging.getLogger(__name__)

PDF_TYPE = "application/pdf"
PDF_SUFFIX = ".pdf"

# Pages beyond this are not shown to the agent: a real order is a dozen pages,
# a 300-page catalogue uploaded by mistake would only burn the context.
MAX_PAGES = 30
# A page with less text than this is treated as a scan and sent as an image.
MIN_PAGE_TEXT = 40
# Rendering scale for scanned pages: A4 at 2× is about 1190 px wide, enough
# for table text after the usual 1568 px limit.
RENDER_SCALE = 2.0

# Supplier keys of our own catalogue connections, and the names their offers
# carry in the inventory (the `supplier` table already holds "TME" and "LCSC").
SUPPLIERS = {"lcsc": "LCSC", "tme": "TME", "mouser": "Mouser"}

# How many catalogue lookups run at once, and how long one may take. An order
# of 94 lines must not hammer a shop's public endpoint, nor hang the proposal.
CHECK_CONCURRENCY = 4
CHECK_TIMEOUT = 20.0


@dataclass
class DocumentPart:
    """One piece of the document for the agent: text, or an image (JPEG)."""

    page: int
    text: str = ""
    image: bytes = b""
    width: int = 0
    height: int = 0


def supplier_key(name: str) -> str:
    """'LCSC', 'lcsc.com', 'TME Electronic Components' → 'lcsc' / 'tme';
    a shop we have no catalogue for → ''."""
    flat = normalize(name or "")
    for key in SUPPLIERS:
        if flat == key or flat.startswith(key):
            return key
    return ""


def supplier_name(name: str) -> str:
    """The name the offer is stored under: ours for known shops, else as read."""
    key = supplier_key(name)
    return SUPPLIERS[key] if key else (name or "").strip()


def read_document(path: Path | str) -> tuple[list[DocumentPart], int]:
    """The document as the agent gets it, and the total page count.

    PDF: the text layer of each page — exact, cheaper than an image and
    measured to read without errors (ADR-042). A page without text (a scan)
    is rendered to an image instead. Anything else is an image already.
    """
    path = Path(path)
    if path.suffix.lower() != PDF_SUFFIX:
        image = prepare_for_agent(path)
        return [
            DocumentPart(
                page=1, image=image.data, width=image.width, height=image.height
            )
        ], 1

    import pypdfium2 as pdfium

    parts: list[DocumentPart] = []
    pdf = pdfium.PdfDocument(str(path))
    try:
        total = len(pdf)
        for index in range(min(total, MAX_PAGES)):
            page = pdf[index]
            try:
                textpage = page.get_textpage()
                text = textpage.get_text_bounded().replace("\r\n", "\n").strip()
                textpage.close()
                if len(text) >= MIN_PAGE_TEXT:
                    parts.append(DocumentPart(page=index + 1, text=text))
                    continue
                bitmap = page.render(scale=RENDER_SCALE)
                image = bitmap.to_pil()
                buffer = io.BytesIO()
                image.convert("RGB").save(buffer, "PNG")
                bitmap.close()
                prepared = _prepare_bytes(buffer.getvalue())
                parts.append(
                    DocumentPart(
                        page=index + 1,
                        image=prepared.data,
                        width=prepared.width,
                        height=prepared.height,
                    )
                )
            finally:
                page.close()
    finally:
        pdf.close()
    return parts, total


def _prepare_bytes(data: bytes) -> Any:
    """`prepare_for_agent` takes a path or a file object; Pillow reads both."""
    return prepare_for_agent(io.BytesIO(data))  # type: ignore[arg-type]


def is_pdf(content: bytes) -> bool:
    return content[:5] == b"%PDF-"


# --- checking the lines against supplier catalogues --------------------------


async def check_lines(
    catalog: Any, lines: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """For each line: did the shop's catalogue confirm what the agent read?

    Each result is `{"status": ok|mismatch|not_found|unchecked, ...}`:
    `ok` — the shop's number exists and its manufacturer part number matches
    (or the line gave none); `mismatch` — it exists but says a different part;
    `not_found` — the shop does not know the number (likely a misread);
    `unchecked` — a shop without a catalogue connection, or the lookup failed.
    Never raises: a failed check is "unchecked", not a refused proposal.
    """
    own = getattr(catalog, "own", {}) or {}
    gate = asyncio.Semaphore(CHECK_CONCURRENCY)
    cache: dict[tuple[str, str], Any] = {}

    async def lookup(key: str, number: str) -> list[dict[str, Any]] | None:
        if (key, number) in cache:
            return cache[(key, number)]
        async with gate:
            try:
                found = await asyncio.wait_for(
                    catalog.search_info_providers(number, [key]), CHECK_TIMEOUT
                )
            except Exception as exc:  # noqa: BLE001 — see the docstring
                logger.info("order line check %s %s failed: %s", key, number, exc)
                found = None
        cache[(key, number)] = found
        return found

    async def one(line: dict[str, Any]) -> dict[str, Any]:
        key = supplier_key(str(line.get("supplier") or ""))
        number = str(line.get("supplier_part_number") or "").strip()
        if not key or not number or key not in own:
            return {"status": "unchecked"}
        found = await lookup(key, number)
        if found is None:
            return {"status": "unchecked", "reason": "katalog nie odpowiedział"}
        hit = next(
            (
                r
                for r in found
                if normalize(str(r.get("provider_id") or "")) == normalize(number)
            ),
            None,
        )
        if hit is None:
            return {"status": "not_found"}
        result = {
            "catalog_mpn": str(hit.get("mpn") or ""),
            "catalog_name": str(hit.get("name") or ""),
            "url": str(hit.get("provider_url") or ""),
            # The shop's picture: the card shows it before approval, so the
            # person sees what the line is (the part gets it on approval).
            "image": str(hit.get("preview_image_url") or ""),
        }
        mpn = normalize(str(line.get("mpn") or ""))
        catalog_mpn = normalize(result["catalog_mpn"])
        if mpn and catalog_mpn and mpn != catalog_mpn:
            return {"status": "mismatch", **result}
        return {"status": "ok", **result}

    return list(await asyncio.gather(*(one(line) for line in lines)))


def check_summary(checks: list[dict[str, Any]]) -> str:
    counts: dict[str, int] = {}
    for check in checks:
        counts[check["status"]] = counts.get(check["status"], 0) + 1
    words = {
        "ok": "zgodne z katalogiem",
        "mismatch": "katalog podaje inny symbol producenta",
        "not_found": "numeru nie ma w katalogu",
        "unchecked": "nie sprawdzone",
    }
    return ", ".join(f"{words[k]}: {n}" for k, n in counts.items() if n)


# --- after approval ----------------------------------------------------------


async def record_offer(store: Any, part_id: int, payload: dict[str, Any]) -> list[str]:
    """Where the part was bought: shop, its number, link, price (ADR-042).

    Skipped when the part already has an offer with the same shop number.
    Never raises — the stock is already written."""
    shop = str(payload.get("supplier") or "").strip()
    number = str(payload.get("supplier_part_number") or "").strip()
    if not shop:
        return []
    name = supplier_name(shop)
    try:
        for offer in await store.list_offers(part_id):
            if number and normalize(offer.part_number) == normalize(number):
                return []
        supplier = next(
            (
                s
                for s in await store.list_suppliers()
                if normalize(s.name) == normalize(name)
            ),
            None,
        )
        price = payload.get("price")
        await store.add_offer(
            part_id,
            supplier,
            name,
            part_number=number,
            url=str(payload.get("supplier_url") or ""),
            price=float(price) if isinstance(price, int | float) else None,
            currency=str(payload.get("currency") or ""),
        )
    except Exception as exc:  # noqa: BLE001 — see the docstring
        logger.warning("offer after order line, part %s: %s", part_id, exc)
        return [f"{name} {number}: oferta nie zapisana — {exc}"]
    return []


MOUNTS = {"SMD", "THT"}


async def describe_new_part(
    store: Any, part_id: int, payload: dict[str, Any]
) -> list[str]:
    """Manufacturer, package and mounting (SMD/THT) of a part an order line
    created — the inventory has fields for them, and "a resistor" without
    them cannot be told apart from the THT ones in the drawer."""
    changes: dict[str, Any] = {}
    for key in ("manufacturer", "package"):
        value = str(payload.get(key) or "").strip()
        if value:
            changes[key] = value
    mount = str(payload.get("mount") or "").strip().upper()
    if mount in MOUNTS:
        changes["mount"] = mount
    if not changes:
        return []
    try:
        await store.update_part(part_id, changes)
    except Exception as exc:  # noqa: BLE001 — the stock is already written
        logger.warning("describe part %s from order line: %s", part_id, exc)
        return [f"#{part_id}: producent/obudowa nie zapisane — {exc}"]
    return []


def catalogue_source(payload: dict[str, Any], catalog: Any) -> tuple[str, str] | None:
    """`(provider_key, number)` when the line's shop has a catalogue here."""
    key = supplier_key(str(payload.get("supplier") or ""))
    number = str(payload.get("supplier_part_number") or "").strip()
    if key and number and key in (getattr(catalog, "own", {}) or {}):
        return key, number
    return None


async def enrich_new_part(
    store: Any, catalog: Any, part_id: int, key: str, number: str
) -> None:
    """Photo, datasheet and parameters of the shop's record for a part this
    order line created. Runs after the approval answered — downloading files
    for 94 lines inside one request would outlive the proxy's timeout."""
    from ..enrich import PartEnricher

    try:
        enricher = PartEnricher(store, catalog)
        plan = await enricher.plan(
            parts=[str(part_id)], provider_key=key, provider_id=number
        )
        if plan.useful:
            await enricher.execute(plan)
        for warning in plan.warnings:
            logger.info("enrich part %s from %s %s: %s", part_id, key, number, warning)
    except Exception as exc:  # noqa: BLE001 — catalogue data is extra
        logger.warning(
            "enrich part %s from %s %s failed: %s", part_id, key, number, exc
        )


class Background:
    """Fire-and-forget jobs with a cap on how many run at once; keeps the
    task references so the event loop does not drop them half-way."""

    def __init__(self, limit: int = 2) -> None:
        self.gate = asyncio.Semaphore(limit)
        self.tasks: set[asyncio.Task[Any]] = set()

    def run(self, factory: Any) -> None:
        async def guarded() -> None:
            async with self.gate:
                await factory()

        task = asyncio.create_task(guarded())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def drain(self) -> None:
        """Wait for everything started so far (tests)."""
        while self.tasks:
            await asyncio.gather(*list(self.tasks), return_exceptions=True)
