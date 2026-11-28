"""Usefulness rating of parts for Piotr's projects (ADR-028).

A rating is one to three stars with a reason, optionally a project and a
market value with its source. How the store keeps it is the store's business
(`Store.set_rating`, `Part.rating`); here live the rules, staleness against
the project profile, and the queue of re-rating requests (SQLite:
`rating_request`).

The project profile (`docs/profil-projektow.md`) is read by the agent; we
only hand it over.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .db import Database
from .store import Accuracy, Part, Store

JsonDict = dict[str, Any]

PROFILE_CANDIDATES = (
    os.environ.get("BOM_PROFILE_PATH", ""),
    "/app/docs/profil-projektow.md",
    str(Path(__file__).resolve().parent.parent / "docs" / "profil-projektow.md"),
)


class RatingError(RuntimeError):
    """Ocena niekompletna albo niepoprawna."""


def profile_text() -> str:
    for candidate in PROFILE_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return Path(candidate).read_text(encoding="utf-8")
    return ""


def profile_version(text: str | None = None) -> str:
    match = re.search(
        r"Wersja profilu:\s*(\d{4}-\d{2}-\d{2})",
        text if text is not None else profile_text(),
    )
    return match.group(1) if match else ""


def stars_text(stars: int) -> str:
    return "★" * stars + "☆" * (3 - stars)


def normalize(raw: JsonDict) -> JsonDict:
    """Sprawdź ocenę od agenta: 1–3 gwiazdki, powód obowiązkowy, przy ★★★ projekt
    albo powód „rzadkie”. Wartość tylko razem ze źródłem."""
    try:
        stars = int(raw.get("stars"))
    except (TypeError, ValueError) as exc:
        raise RatingError("stars ma być liczbą 1–3") from exc
    if stars not in (1, 2, 3):
        raise RatingError("stars ma być 1, 2 albo 3")
    why = str(raw.get("why") or "").strip()
    if not why:
        raise RatingError(
            "Brak powodu oceny (why) — ocena bez powodu jest nieweryfikowalna"
        )
    out: JsonDict = {
        "stars": stars,
        "why": why[:300],
        "project": str(raw.get("project") or "").strip()[:80],
    }
    price = raw.get("price")
    if price not in (None, ""):
        try:
            value = float(price)
        except (TypeError, ValueError) as exc:
            raise RatingError("price ma być liczbą") from exc
        source = str(raw.get("price_source") or "").strip()
        if not source:
            raise RatingError(
                "Wartość rynkowa bez źródła (price_source: „LCSC C…” albo „szacunek”)"
            )
        out.update(
            price=value,
            price_currency=str(raw.get("price_currency") or "zł").strip()[:8],
            price_source=source[:80],
        )
    return out


def mark_stale(rating: JsonDict) -> JsonDict:
    """`stale` = rated before the current project profile (or with no profile date)."""
    version = profile_version()
    found = re.search(r"profil (\d{4}-\d{2}-\d{2})", str(rating.get("when") or ""))
    rating["stale"] = bool(version and (not found or found.group(1) < version))
    return rating


async def write(
    store: Store, part_id: int, rating: JsonDict, version: str | None = None
) -> list[str]:
    """Replace the part's rating (and nothing else)."""
    rating = normalize(rating)
    return await store.set_rating(
        part_id, rating, profile_version() if version is None else version
    )


def _counted(part: Part) -> float:
    """Pieces counted one by one — the `in_stock` the rating agent has always
    seen (estimated amounts were never part of that number)."""
    return sum(e.amount or 0 for e in part.stock if e.accuracy is Accuracy.EXACT)


def _brief(part: Part, categories: dict[Any, str]) -> JsonDict:
    return {
        "id": part.id,
        "name": part.name,
        "mpn": part.mpn,
        "category": categories.get(part.category.id if part.category else None, ""),
        "description": part.description.split("\n")[0][:160],
        "in_stock": _counted(part),
        "rated": part.rated,
    }


class RatingRequests:
    """Zlecenia ponownej oceny. Lista części jest zamrażana przy zleceniu —
    „cała baza” znaczy części, które były w chwili kliknięcia."""

    def __init__(self, db: Database):
        self.db = db

    async def create(
        self, store: Store, scope: str, part_ids: list[int] | None = None
    ) -> JsonDict:
        made, _request_id = await self.create_with_id(store, scope, part_ids)
        return made

    async def create_with_id(
        self, store: Store, scope: str, part_ids: list[int] | None = None
    ) -> tuple[JsonDict, int]:
        """`create`, and the new request's id too (the chat card needs it to cancel)."""
        if scope not in ("all", "unrated", "stale", "ids"):
            raise RatingError("scope: all | unrated | stale | ids")
        if scope == "ids":
            ids = sorted({int(i) for i in part_ids or []})
            if not ids:
                raise RatingError("Nie wskazano części")
        else:
            parts = await store.list_parts()
            if scope == "unrated":
                ids = [p.id for p in parts if not p.rated]
            else:  # all / stale — with "stale" the agent gets the rating date anyway
                ids = [p.id for p in parts]
        request_id = await self.db.aexecute(
            "INSERT INTO rating_request (scope, part_ids, total, created_at) VALUES (?, ?, ?, ?)",
            (
                scope,
                json.dumps(ids),
                len(ids),
                datetime.now(UTC).isoformat(timespec="seconds"),
            ),
        )
        return {"scope": scope, "total": len(ids)}, int(request_id)

    async def open(self) -> list[JsonDict]:
        rows = await self.db.aquery(
            "SELECT * FROM rating_request WHERE done_at IS NULL ORDER BY id"
        )
        out = []
        for row in rows:
            left = json.loads(row["part_ids"])
            out.append(
                {
                    "id": row["id"],
                    "scope": row["scope"],
                    "total": row["total"],
                    "left": len(left),
                    "created_at": row["created_at"],
                    "part_ids": left,
                }
            )
        return out

    async def next_batch(self, limit: int) -> list[int]:
        """Części do oceny z otwartych zleceń, najstarsze pierwsze, bez powtórzeń."""
        batch: list[int] = []
        # Wskazane ręcznie („Oceń ponownie” na karcie) przed hurtowymi —
        # inaczej jedna część czekałaby kilkanaście godzin za całą bazą.
        reqs = sorted(await self.open(), key=lambda r: (r["scope"] != "ids", r["id"]))
        for req in reqs:
            for pid in req["part_ids"]:
                if pid not in batch:
                    batch.append(pid)
                if len(batch) >= limit:
                    return batch
        return batch

    async def done(self, part_ids: list[int]) -> None:
        finished = set(part_ids)
        for req in await self.open():
            left = [p for p in req["part_ids"] if p not in finished]
            if len(left) != len(req["part_ids"]):
                await self.db.aexecute(
                    "UPDATE rating_request SET part_ids = ?, done_at = ? WHERE id = ?",
                    (
                        json.dumps(left),
                        None
                        if left
                        else datetime.now(UTC).isoformat(timespec="seconds"),
                        req["id"],
                    ),
                )

    async def cancel(self, request_id: int) -> None:
        await self.db.aexecute(
            "UPDATE rating_request SET part_ids = '[]', done_at = ? WHERE id = ? AND done_at IS NULL",
            (datetime.now(UTC).isoformat(timespec="seconds"), request_id),
        )


def _norm_mpn(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


async def catalog_price(
    catalog: Any, mpn: str, providers: list[str] | None = None
) -> JsonDict | None:
    """Cena 1 sztuki u pierwszego dostawcy z listy, który ma tę część (przez Part-DB).

    Kolejność ustawia Piotr w Warsztacie (Ustawienia → źródła cen); domyślnie TME,
    potem LCSC. Bierzemy wynik, którego MPN zaczyna się od naszego (ISO1540 →
    ISO1540DR, a nie płytka MIKROE z tym układem). Nie ma takiego — nie zgadujemy.
    """
    from .app_settings import price_sources

    key = _norm_mpn(mpn)
    if len(key) < 4:
        return None
    for provider in providers if providers is not None else price_sources():
        try:
            results = await catalog.search_info_providers(mpn, [provider])
        except Exception:  # noqa: BLE001 — cena to dodatek, brak dostawcy nie blokuje oceny
            continue
        hit = next(
            (r for r in results if _norm_mpn(r.get("mpn") or "").startswith(key)), None
        )
        if hit is None:
            continue
        try:
            details = await catalog.info_provider_details(provider, hit["provider_id"])
        except Exception:  # noqa: BLE001
            continue
        for vendor in details.get("vendor_infos") or []:
            prices = sorted(
                vendor.get("prices") or [],
                key=lambda p: p.get("minimum_discount_amount") or 0,
            )
            if not prices:
                continue
            first = prices[0]
            currency = first.get("currency_iso_code") or ""
            return {
                "price": round(float(first["price"]), 2),
                "currency": "zł" if currency == "PLN" else currency,
                "source": f"{vendor.get('distributor_name') or provider.upper()} "
                f"{vendor.get('order_number') or hit['provider_id']}, 1 szt."
                + (" brutto" if first.get("includes_tax") else ""),
                "stock": vendor.get("available_amount"),
            }
    return None


async def tme_price(catalog: Any, mpn: str) -> JsonDict | None:
    return await catalog_price(catalog, mpn, ["tme"])


async def targets(
    store: Store,
    part_ids: list[int],
    with_prices: bool = False,
    catalog: Any = None,
) -> list[JsonDict]:
    """Short descriptions of parts for the agent (no photos — rating goes by
    name and description). `catalog` looks up supplier prices — today the
    Part-DB client (its provider search), from stage 4 our own supplier clients."""
    categories = {
        c.id: " → ".join(c.path) if c.path else c.name
        for c in await store.list_categories()
    }
    wanted = set(part_ids)
    found = {
        p.id: _brief(p, categories) for p in await store.list_parts() if p.id in wanted
    }
    out = [found[i] for i in part_ids if i in found]
    if with_prices and catalog is not None:
        for brief in out:
            if brief["mpn"]:
                price = await catalog_price(catalog, brief["mpn"])
                if price:
                    brief["catalog"] = price
    return out
