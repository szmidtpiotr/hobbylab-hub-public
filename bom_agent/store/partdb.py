"""`Store` on top of Part-DB — the only module that knows Part-DB's data shapes.

HTTP stays in `partdb_client.py` (the one place that talks to Part-DB's REST
API); this module turns its JSON into our types from `store/types.py` and
unpacks the workarounds we built on Part-DB:

* lot `instock_unknown` + amount → `Accuracy` (ADR-007),
* bag number "P412" in the lot comment → `Stock.label`,
* tags `SMD`/`THT` and `datasheet-nie-dotyczy` → `Part.mount`, `Part.datasheet_na`,
* parameter group "Ocena" → `Part.rated` / `Part.rating` (ADR-028),
* parameter group "Pomiar testerem" → `Part.measured` (ADR-023),
* attachment `media_url`: our own photo address → `Media.url`, a file kept
  by Part-DB (`/media/…`) → `Media.file_ref`.

Stage 3 of the plan retires this module together with Part-DB.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from typing import Any

from ..intake.queue import LABEL_RE
from ..measurement import MEASUREMENT_GROUP
from ..partdb_client import PartDbError
from .errors import StoreRefused
from .types import (
    KEEP,
    NO_DATASHEET_TAG,
    Accuracy,
    Category,
    CategoryRef,
    Location,
    LocationRef,
    Media,
    MediaKind,
    Offer,
    Param,
    Part,
    PartChanges,
    Stock,
    Supplier,
)

JsonDict = Mapping[str, Any]

# --- attachments (formerly bom_agent/attachments.py) ------------------------------
#
# Photos from intake, catalogue pictures from suppliers and shop photos reach
# Part-DB the same way and differ only in where the address comes from. Rules
# that must be shared:
#
# * A file from the internet is downloaded to us (`upload.downloadUrl`). A shop
#   address lives a few months, a part lies in the workshop for years — and
#   downloaded files are covered by the nightly backup.
# * The thumbnail goes to whoever finds it empty (`becomePreviewIfEmpty`), so our
#   own photo of the piece is not replaced by a catalogue one.
# * Names must be unique within a part — Part-DB answers
#   `422: name: This value is already used`.

PICTURE_TYPE_NAMES = {"zdjęcie", "zdjecie", "picture", "image", "photo"}
DATASHEET_TYPE_NAMES = {"datasheet", "dokumentacja", "karta katalogowa"}


async def resolve_type(client: Any, wanted: set[str], create_as: str) -> str:
    """IRI typu załącznika; utwórz, jeśli instancja go nie ma.

    Świeża instalacja Part-DB ma „Zdjęcie" i „Datasheet", ale to dane, nie
    schemat — ktoś mógł je przemianować. Zakładanie brakującego typu jest
    bezpieczne: to etykieta porządkowa, a nie pojemnik w warsztacie.
    """
    for attachment_type in await client.list_attachment_types():
        name = (attachment_type.get("name") or "").strip().casefold()
        if name in wanted:
            return str(attachment_type["@id"])
    created = await client.create("attachment_types", {"name": create_as})
    return str(created["@id"])


async def attach_url(
    client: Any,
    part_iri: str,
    *,
    name: str,
    url: str,
    attachment_type: str,
    preview: bool = True,
    warnings: list[str] | None = None,
) -> str:
    """Dopnij plik spod adresu i każ Part-DB pobrać go do siebie."""
    payload: JsonDict = {
        "name": name,
        "attachment_type": attachment_type,
        "element": part_iri,
        "url": url,
        "upload": {"downloadUrl": True, "becomePreviewIfEmpty": preview},
    }
    try:
        attachment = await client.create_attachment(payload)
    except PartDbError as exc:
        # Pobieranie plików jest w Part-DB **domyślnie wyłączone**
        # (`ALLOW_ATTACHMENT_DOWNLOADS`); wtedy instancja odpowiada 500
        # z komunikatem „Download of attachments is not allowed!". Sam
        # odnośnik jest nadal lepszy niż nic — ale użytkownik musi wiedzieć,
        # że plik został u dostawcy i zniknie razem z jego adresem.
        if "download" not in str(exc).lower() and "500" not in str(exc):
            raise
        payload.pop("upload")
        attachment = await client.create_attachment(payload)
        if warnings is not None:
            warnings.append(
                f"{name}: instancja Part-DB nie pozwala pobierać plików "
                "(ALLOW_ATTACHMENT_DOWNLOADS), więc został sam odnośnik — "
                "zniknie, gdy sklep przebuduje adresy."
            )
    return str(attachment["@id"])


# The usefulness rating (ADR-028) lives in a parameter group on Part-DB.
RATING_GROUP = "Ocena"
P_STARS = "Przydatność"
P_PROJECT = "Projekt"
P_VALUE = "Wartość rynkowa"
P_WHEN = "Ocena z dnia"
RATING_NAMES = (P_STARS, P_PROJECT, P_VALUE, P_WHEN)

# Our parameter fields → Part-DB parameter fields.
PARAM_FIELDS = (
    ("value", "value_text"),
    ("typical", "value_typical"),
    ("min", "value_min"),
    ("max", "value_max"),
    ("unit", "unit"),
    ("symbol", "symbol"),
    ("group", "group"),
)

# Free-text parameters typed on the card ("50 V, X7R") — one parameter.
PARAMS_NAME = "Parametry"
MOUNT_TAGS = {"SMD", "THT"}
# Part-DB separates path levels with an arrow: "Karton A → Kuweta A1".
PATH_SEPARATOR = "→"
# Part-DB keeps uploaded files under this prefix; the app serves them itself.
FILE_PREFIX = "/media/"


def entity_id(entity: JsonDict | str | None) -> int | None:
    """`{"@id": "/api/x/12"}`, `{"id": 12}` or `"/api/x/12"` → 12."""
    if entity is None:
        return None
    if isinstance(entity, Mapping):
        if entity.get("id") is not None:
            return int(entity["id"])
        entity = entity.get("@id")
    if not entity:
        return None
    tail = str(entity).rstrip("/").rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else None


def _rest_iri(resource: str, entity_id: int | str | None) -> str:
    from ..partdb_client import PartDbClient  # the client builds REST paths

    return PartDbClient.iri(resource, entity_id)


def split_path(full_path: str | None) -> tuple[str, ...]:
    return tuple(
        level.strip()
        for level in (full_path or "").split(PATH_SEPARATOR)
        if level.strip()
    )


def _path_of(entity: JsonDict) -> tuple[str, ...]:
    """Levels from `full_path`, or just the name when the path is missing."""
    path = split_path(entity.get("full_path"))
    if path:
        return path
    name = (entity.get("name") or "").strip()
    return (name,) if name else ()


def split_tags(tags: str | None) -> tuple[str, ...]:
    return tuple(t.strip() for t in (tags or "").split(",") if t.strip())


# --- media ----------------------------------------------------------------------


def _media_address(raw: str | None) -> tuple[str | None, str | None]:
    """(url, file_ref) from Part-DB's `media_url`."""
    if not raw:
        return None, None
    raw = str(raw)
    if raw.startswith(FILE_PREFIX):
        return None, raw
    return raw, None


def _type_name(attachment: JsonDict, type_names: Mapping[str, str]) -> str:
    return type_names.get(str(attachment.get("attachment_type") or ""), "")


def _path_text(attachment: JsonDict) -> str:
    return (
        attachment.get("media_url") or attachment.get("external_path") or ""
    ).casefold()


def is_datasheet(attachment: JsonDict, type_names: Mapping[str, str]) -> bool:
    kind = _type_name(attachment, type_names)
    if kind:
        return kind in DATASHEET_TYPE_NAMES
    # A part list does not carry attachment types — name and extension remain.
    name = (attachment.get("name") or "").casefold()
    return name.startswith("datasheet") or _path_text(attachment).endswith(".pdf")


def is_picture(attachment: JsonDict, type_names: Mapping[str, str]) -> bool:
    kind = _type_name(attachment, type_names)
    if kind:
        return kind in PICTURE_TYPE_NAMES
    if attachment.get("picture"):
        return True
    path = _path_text(attachment)
    return "/api/intake/" in path or path.rsplit("?", 1)[0].endswith(
        (".jpg", ".jpeg", ".png", ".webp")
    )


def media_from_partdb(
    attachment: JsonDict,
    type_names: Mapping[str, str] | None = None,
    *,
    main_id: int | None = None,
) -> Media:
    types = type_names or {}
    if is_datasheet(attachment, types):
        kind = MediaKind.DATASHEET
    elif is_picture(attachment, types):
        kind = MediaKind.PHOTO
    else:
        kind = MediaKind.OTHER
    url, file_ref = _media_address(attachment.get("media_url"))
    media_id = entity_id(attachment)
    return Media(
        id=media_id,
        name=attachment.get("name") or "",
        kind=kind,
        url=url,
        file_ref=file_ref,
        main=media_id == main_id,
        source_url=str(attachment.get("external_path") or ""),
        image=bool(attachment.get("picture")),
    )


def _main_photo(entity: JsonDict) -> Media | None:
    master = entity.get("master_picture_attachment")
    if not master:
        return None
    url, file_ref = _media_address(master.get("media_url"))
    return Media(
        id=entity_id(master),
        name=master.get("name") or "",
        kind=MediaKind.PHOTO,
        url=url,
        file_ref=file_ref,
        main=True,
    )


# --- stock, categories, locations -----------------------------------------------


def stock_from_partdb(lot: JsonDict) -> Stock:
    amount = lot.get("amount") or 0
    if lot.get("instock_unknown"):
        accuracy = Accuracy.APPROX if amount > 0 else Accuracy.PRESENT
    else:
        accuracy = Accuracy.EXACT
    raw_location = lot.get("storage_location")
    location = None
    if raw_location:
        location = LocationRef(
            id=entity_id(raw_location),
            path=_path_of(raw_location) if isinstance(raw_location, Mapping) else (),
        )
    comment = str(lot.get("comment") or "").strip()
    label = comment.upper() if LABEL_RE.match(comment) else None
    stock_id = entity_id(lot)
    part = lot.get("part")
    return Stock(
        id=stock_id,
        amount=amount,
        accuracy=accuracy,
        location=location,
        label=label,
        note="" if label else comment,
        low=bool(lot.get("needs_refill")),
        ref=str(
            lot.get("@id") or (_rest_iri("part_lots", stock_id) if stock_id else "")
        ),
        part_id=entity_id(part) if part else None,
        description=str(lot.get("description") or ""),
    )


def category_ref_from_partdb(category: JsonDict | str | None) -> CategoryRef | None:
    if not category:
        return None
    if not isinstance(category, Mapping):
        return CategoryRef(id=entity_id(category))
    return CategoryRef(
        id=entity_id(category),
        name=(category.get("name") or "").strip(),
        path=split_path(category.get("full_path")),
    )


def category_from_partdb(category: JsonDict) -> Category:
    return Category(
        id=entity_id(category),
        name=category.get("name") or "",
        parent_id=entity_id(category.get("parent")),
        path=split_path(category.get("full_path")),
        ref=str(category.get("@id") or ""),
    )


def location_from_partdb(location: JsonDict) -> Location:
    return Location(
        id=entity_id(location),
        name=location.get("name") or "",
        path=_path_of(location),
        parent_id=entity_id(location.get("parent")),
        photo=_main_photo(location),
        ref=str(location.get("@id") or ""),
    )


# --- parts ----------------------------------------------------------------------


def rating_from_partdb(params: list[JsonDict]) -> dict[str, Any] | None:
    """The rating from a part's full parameters, `stale` marked by `rating`."""
    from ..rating import mark_stale  # rating rules live with the domain

    by = {
        p.get("name"): p
        for p in params
        if p.get("group") == RATING_GROUP or p.get("name") in RATING_NAMES
    }
    if P_STARS not in by:
        return None
    stars_p = by[P_STARS]
    text = str(stars_p.get("value_text") or "")
    out: dict[str, Any] = {
        "stars": int(stars_p.get("value_typical") or 0)
        or len(text.split(" ")[0].replace("☆", "")),
        "why": text.split(" — ", 1)[1] if " — " in text else text,
        "project": str((by.get(P_PROJECT) or {}).get("value_text") or ""),
        "when": str((by.get(P_WHEN) or {}).get("value_text") or ""),
    }
    if P_VALUE in by:
        v = by[P_VALUE]
        out.update(
            price=v.get("value_typical"),
            price_currency=v.get("unit") or "",
            price_source=v.get("value_text") or "",
        )
    return mark_stale(out)


def rating_parameters(
    rating: dict[str, Any], version: str = ""
) -> list[dict[str, Any]]:
    """Part-DB parameters for a checked rating (see `rating.normalize`)."""
    from datetime import date

    from ..rating import stars_text

    stars = rating["stars"]
    params: list[dict[str, Any]] = [
        {
            "name": P_STARS,
            "value_typical": stars,
            "value_text": f"{stars_text(stars)} — {rating['why']}"[:255],
            "group": RATING_GROUP,
        },
        {
            "name": P_WHEN,
            "value_text": date.today().isoformat()
            + (f" · profil {version}" if version else ""),
            "group": RATING_GROUP,
        },
    ]
    if rating.get("project"):
        params.append(
            {"name": P_PROJECT, "value_text": rating["project"], "group": RATING_GROUP}
        )
    if rating.get("price") is not None:
        params.append(
            {
                "name": P_VALUE,
                "value_typical": rating["price"],
                "unit": rating.get("price_currency") or "zł",
                "value_text": rating.get("price_source") or "",
                "group": RATING_GROUP,
            }
        )
    return params


def _number(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _offer(order: JsonDict) -> Offer:
    supplier = order.get("supplier")
    prices = [p for p in order.get("pricedetails") or [] if isinstance(p, Mapping)]
    first = prices[0] if prices else {}
    currency = first.get("currency")
    return Offer(
        supplier=(supplier.get("name") or "") if isinstance(supplier, Mapping) else "",
        url=order.get("supplier_product_url") or "",
        part_number=order.get("supplierpartnr") or "",
        price=_number(first.get("price")),
        currency=(currency.get("iso_code") or "")
        if isinstance(currency, Mapping)
        else "",
    )


def part_from_partdb(
    raw: JsonDict,
    *,
    type_names: Mapping[str, str] | None = None,
    parameters: list[JsonDict] | None = None,
    orders: list[JsonDict] | None = None,
) -> Part:
    """Our `Part` from a Part-DB part.

    Without `parameters`/`orders` this is a part as the parts listing
    returns it. With them — fetched one by one for the card — a detailed part.
    """
    tags = split_tags(raw.get("tags"))
    master = raw.get("master_picture_attachment")
    main_id = entity_id(master) if master else None
    listed = raw.get("parameters") or []
    detailed = parameters is not None

    rating = None
    params: tuple[Param, ...] = ()
    offers: tuple[Offer, ...] = ()
    if detailed:
        rating = rating_from_partdb(parameters)
        params = tuple(
            Param(
                name=p.get("name") or "",
                value=str(p.get("formatted") or p.get("value_text") or ""),
                group=p.get("group") or "",
                text=str(p.get("value_text") or ""),
                typical=_number(p.get("value_typical")),
                min=_number(p.get("value_min")),
                max=_number(p.get("value_max")),
                unit=str(p.get("unit") or ""),
            )
            for p in parameters
            if p.get("group") != RATING_GROUP
        )
        offers = tuple(_offer(order) for order in orders or [])

    return Part(
        id=entity_id(raw),
        name=raw.get("name") or "",
        description=raw.get("description") or "",
        notes=raw.get("comment") or "",
        category=category_ref_from_partdb(raw.get("category")),
        manufacturer=(raw.get("manufacturer") or {}).get("name") or "",
        mpn=raw.get("manufacturer_product_number") or "",
        package=(raw.get("footprint") or {}).get("name") or "",
        mount=next((t.upper() for t in tags if t.upper() in {"SMD", "THT"}), ""),
        tags=tags,
        needs_review=bool(raw.get("needs_review")),
        datasheet_na=NO_DATASHEET_TAG in tags,
        stock=tuple(stock_from_partdb(lot) for lot in raw.get("partLots") or []),
        media=tuple(
            media_from_partdb(a, type_names, main_id=main_id)
            for a in raw.get("attachments") or []
        ),
        main_photo=_main_photo(raw),
        params=params,
        offers=offers,
        manufacturer_url=raw.get("manufacturer_product_url") or "",
        # Rated at all (ADR-028): the list carries parameter names only, which
        # is enough — the stars themselves are read for the card.
        rated=any(isinstance(p, Mapping) and p.get("name") == P_STARS for p in listed),
        param_names=tuple(
            str(p.get("name") or "") for p in listed if isinstance(p, Mapping)
        ),
        rating=rating,
        measured=detailed
        and any(p.get("group") == MEASUREMENT_GROUP for p in parameters),
        detailed=detailed,
        ref=str(raw.get("@id") or ""),
    )


class PartDbStore:
    """`Store` implementation over a `PartDbClient`. Cheap to create — it only
    wraps the client, so callers may build one per request."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self._type_refs: dict[MediaKind, str] = {}

    async def list_parts(self) -> list[Part]:
        return [part_from_partdb(raw) for raw in await self.client.list_parts()]

    async def get_part(self, part_id: int, *, full: bool = True) -> Part:
        raw = await self.client.get_part(part_id)
        if not full:
            return part_from_partdb(raw)
        type_names = {
            str(item.get("@id")): (item.get("name") or "").strip().casefold()
            for item in await self.client.list_attachment_types()
        }
        param_refs = raw.get("parameters") or []
        order_refs = raw.get("orderdetails") or []
        details = await asyncio.gather(
            *(self._safe_get(str(p.get("@id"))) for p in param_refs),
            *(self._safe_get(str(o.get("@id"))) for o in order_refs),
        )
        return part_from_partdb(
            raw,
            type_names=type_names,
            parameters=[d for d in details[: len(param_refs)] if d],
            orders=[d for d in details[len(param_refs) :] if d],
        )

    async def history(
        self, limit: int = 50, actor: str | None = None, part_id: int | None = None
    ) -> list[dict[str, Any]]:
        return []  # Part-DB keeps no history we could undo

    async def undo(self, batch: str) -> dict[str, Any]:
        raise StoreRefused(
            "Cofanie zmian działa tylko na naszej bazie (INVENTORY_STORE=sqlite)."
        )

    # Module descriptions (ADR-034) exist only in our own database.
    _NO_MODULE_DEFS = "Opisy modułów działają tylko na naszej bazie (INVENTORY_STORE=sqlite)."

    async def list_module_defs(self) -> list[dict[str, Any]]:
        return []

    async def get_module_def(self, def_id: int) -> dict[str, Any]:
        raise StoreRefused(self._NO_MODULE_DEFS)

    async def module_def_for_part(self, part_id: int) -> dict[str, Any] | None:
        return None

    async def save_module_def(self, def_id: int | None, fields: Any, *, reason: str = "") -> dict[str, Any]:
        raise StoreRefused(self._NO_MODULE_DEFS)

    async def verify_module_def(self, def_id: int, by: str, note: str = "") -> dict[str, Any]:
        raise StoreRefused(self._NO_MODULE_DEFS)

    async def link_module_def(self, part_id: int, def_id: int | None) -> dict[str, Any] | None:
        raise StoreRefused(self._NO_MODULE_DEFS)

    # Sections and things inside things (ADR-044) exist only in our own database.
    _NO_SECTIONS = "Działy i zawartość rzeczy działają tylko na naszej bazie (INVENTORY_STORE=sqlite)."

    async def delete_param(self, part_id: int, name: str) -> int:
        raise StoreRefused(self._NO_SECTIONS)

    async def set_location_section(self, location_id: int, section_id: int | None) -> None:
        raise StoreRefused(self._NO_SECTIONS)

    async def list_sections(self) -> list[Any]:
        return []

    async def contents(self, part_id: int) -> dict[str, Any]:
        return {"stock": [], "lines": []}

    async def create_section(self, name: str, **_: Any) -> Any:
        raise StoreRefused(self._NO_SECTIONS)

    async def update_section(self, section_id: int, **_: Any) -> Any:
        raise StoreRefused(self._NO_SECTIONS)

    async def delete_section(self, section_id: int) -> None:
        raise StoreRefused(self._NO_SECTIONS)

    async def set_category_section(self, category_id: int, section_id: int | None) -> None:
        raise StoreRefused(self._NO_SECTIONS)

    async def get_content_line(self, line_id: int) -> Any:
        raise StoreRefused(self._NO_SECTIONS)

    async def add_content_line(self, part_id: int, text: str, amount: float = 1) -> Any:
        raise StoreRefused(self._NO_SECTIONS)

    async def update_content_line(self, line_id: int, **_: Any) -> Any:
        raise StoreRefused(self._NO_SECTIONS)

    async def delete_content_line(self, line_id: int) -> None:
        raise StoreRefused(self._NO_SECTIONS)

    # Units (ADR-041) exist only in our own database.
    _NO_UNITS = "Sztuki działają tylko na naszej bazie (INVENTORY_STORE=sqlite)."

    async def list_units(self, part_id: int | None = None) -> list[dict[str, Any]]:
        return []

    async def get_unit(self, unit: int | str) -> dict[str, Any]:
        raise StoreRefused(self._NO_UNITS)

    async def add_units(self, part_id: int, count: int = 1, **_: Any) -> list[dict[str, Any]]:
        raise StoreRefused(self._NO_UNITS)

    async def update_unit(self, unit_id: int, **_: Any) -> dict[str, Any]:
        raise StoreRefused(self._NO_UNITS)

    async def add_measurement(self, part_id: int, params: list[dict[str, Any]], **_: Any) -> dict[str, Any]:
        raise StoreRefused(self._NO_UNITS)

    async def get_measurement_file(self, media_id: int) -> dict[str, Any]:
        raise StoreRefused(self._NO_UNITS)

    async def delete_measurement(self, measurement_id: int) -> dict[str, Any]:
        raise StoreRefused(self._NO_UNITS)

    async def list_ic_tests(self, part_id: int) -> list[dict[str, Any]]:
        return []

    async def delete_unit(self, unit_id: int) -> dict[str, Any]:
        raise StoreRefused(self._NO_UNITS)

    async def replace_tester_measurement(
        self, part_id: int, params: list[dict[str, Any]]
    ) -> list[str]:
        raise StoreRefused("Ponowny pomiar części działa tylko na bazie huba (etap 3).")

    # The sorting plan (ADR-038) exists only in our own database.
    _NO_PLACEMENTS = "Plan sortowania działa tylko na naszej bazie (INVENTORY_STORE=sqlite)."

    async def list_placements(self) -> list[dict[str, Any]]:
        return []

    async def set_placements(self, entries: Any, *, actor: str | None = None) -> int:
        raise StoreRefused(self._NO_PLACEMENTS)

    async def drop_placements(self, part_ids: Any) -> int:
        return 0

    # Project boxes (ADR-048) exist only in our own database.
    async def list_project_boxes(self) -> list[dict[str, Any]]:
        return []

    async def set_project_box(self, location_id: int, project_id: int | None) -> dict[str, Any]:
        raise StoreRefused("Pudełka projektu działają tylko na naszej bazie (INVENTORY_STORE=sqlite).")

    async def drop_project_box(self, location_id: int) -> dict[str, Any]:
        return {"marked": False, "project": None}

    async def search(self, text: str, limit: int = 50) -> list[int]:
        """Parts containing every word of `text` (folded) — a plain scan; our
        own store does it with a full-text index."""
        from .sqlite import fold

        words = fold(text).split()
        if not words:
            return []
        hits = []
        for part in await self.list_parts():
            body = fold(
                " ".join(
                    [
                        part.name,
                        part.description,
                        part.notes,
                        part.mpn,
                        " ".join(part.tags),
                        part.category.label if part.category else "",
                        " ".join(part.labels),
                    ]
                )
            )
            if all(word in body for word in words):
                hits.append(part.id)
        return hits[:limit]

    async def read_file(self, file_ref: str) -> tuple[bytes, str]:
        """A file kept by Part-DB (`Media.file_ref`, a `/media/…` path):
        bytes and media type. The client refuses paths outside `/media/`."""
        return await self.client.fetch_media(file_ref)

    async def list_categories(self) -> list[Category]:
        return [category_from_partdb(c) for c in await self.client.list_categories()]

    async def list_locations(self) -> list[Location]:
        return [
            location_from_partdb(loc)
            for loc in await self.client.list_storage_locations()
        ]

    async def _safe_get(self, iri: str) -> JsonDict | None:
        try:
            return await self.client.get(iri)
        except Exception:  # noqa: BLE001 — one missing parameter must not break the card
            return None

    # --- writes -------------------------------------------------------------------

    @staticmethod
    def _iri(resource: str, entity_id: int | str | None) -> str:
        return _rest_iri(resource, entity_id)

    async def update_part(self, part_id: int, changes: PartChanges) -> None:
        # The current part is needed only for tags and the free-text parameter;
        # a plain field change is one PATCH, as before stage 1.
        needs_raw = any(key in changes for key in ("mount", "datasheet_na", "params"))
        raw = await self.client.get_part(part_id) if needs_raw else {}
        patch: dict[str, Any] = {}
        if "name" in changes:
            patch["name"] = changes["name"]
        if "description" in changes:
            patch["description"] = changes["description"]
        if "notes" in changes:
            patch["comment"] = changes["notes"]
        if "needs_review" in changes:
            patch["needs_review"] = changes["needs_review"]
        if "category_id" in changes:
            patch["category"] = self._iri("categories", changes["category_id"])
        if "mpn" in changes:
            patch["manufacturer_product_number"] = changes["mpn"]
        if "manufacturer" in changes:
            patch["manufacturer"] = await self._named(
                "manufacturers", changes["manufacturer"]
            )
        if "package" in changes:
            patch["footprint"] = await self._named("footprints", changes["package"])

        # Mount type and "no datasheet" live in tags on Part-DB.
        old_tags = raw.get("tags") or ""
        tags = list(split_tags(old_tags))
        if "mount" in changes:
            tags = [t for t in tags if t.upper() not in MOUNT_TAGS]
            mount = (changes["mount"] or "").upper()
            if mount in MOUNT_TAGS:
                tags.append(mount)
        if "datasheet_na" in changes:
            tags = [t for t in tags if t != NO_DATASHEET_TAG]
            if changes["datasheet_na"]:
                tags.append(NO_DATASHEET_TAG)
        new_tags = ",".join(dict.fromkeys(tags))
        if needs_raw and new_tags != old_tags:
            patch["tags"] = new_tags

        if patch:
            await self.client.patch(self._iri("parts", part_id), patch)
        if "params" in changes:
            await self._set_params(raw, changes["params"])

    async def _named(self, resource: str, name: str) -> str | None:
        """IRI of the manufacturer or footprint with this name; created when
        missing (a descriptive dictionary, so creating invents nothing).
        An empty name clears the field."""
        name = (name or "").strip()
        if not name:
            return None
        for item in await self.client.list_all(resource):
            if (item.get("name") or "").strip().casefold() == name.casefold():
                return str(item["@id"])
        created = await self.client.create(resource, {"name": name})
        return str(created["@id"])

    async def _set_params(self, raw: JsonDict, text: str) -> None:
        existing = None
        for ref in raw.get("parameters") or []:
            detail = await self.client.get(str(ref.get("@id")))
            if (detail.get("name") or "") == PARAMS_NAME:
                existing = detail
                break
        if existing and not text:
            await self.client.delete(str(existing["@id"]))
        elif existing:
            await self.client.patch(str(existing["@id"]), {"value_text": text})
        elif text:
            await self.client.create_parameter(
                {
                    "name": PARAMS_NAME,
                    "value_text": text,
                    "element": self._iri("parts", raw["id"]),
                }
            )

    async def delete_part(self, part_id: int) -> None:
        await self.client.delete(self._iri("parts", part_id))

    async def merge_parts(self, source_id: int, target_id: int) -> dict[str, int]:
        raise StoreRefused("Scalanie części działa tylko na naszej bazie.")

    @staticmethod
    def _amount_fields(amount: Any, accuracy: Any) -> dict[str, Any]:
        fields: dict[str, Any] = {}
        if amount is not KEEP:
            fields["amount"] = amount
        if accuracy is not KEEP:
            fields["instock_unknown"] = Accuracy(accuracy) is not Accuracy.EXACT
        return fields

    async def add_stock(
        self,
        part_id: int,
        *,
        amount: float,
        accuracy: Accuracy,
        location_id: int | None = None,
        low: bool | None = None,
        label: str = "",
        note: str | None = None,
    ) -> str:
        payload: dict[str, Any] = {"part": self._iri("parts", part_id)}
        payload.update(self._amount_fields(amount, accuracy))
        if note is not None:
            payload["description"] = note
        if label:
            # The bag number lives in the lot comment on Part-DB.
            payload["comment"] = label
        if location_id is not None:
            payload["storage_location"] = self._iri("storage_locations", location_id)
        if low is not None:
            payload["needs_refill"] = bool(low)
        created = await self.client.create_part_lot(payload)
        return str((created or {}).get("@id") or "")

    async def update_stock(
        self,
        stock_id: int,
        *,
        amount: Any = KEEP,
        accuracy: Any = KEEP,
        location_id: Any = KEEP,
        low: Any = KEEP,
        label: Any = KEEP,
        description: Any = KEEP,
    ) -> None:
        payload = self._amount_fields(amount, accuracy)
        if description is not KEEP:
            payload["description"] = str(description or "").strip()
        if label is not KEEP:
            payload["comment"] = label  # bag number(s) live in the lot comment
        if low is not KEEP:
            payload["needs_refill"] = bool(low)
        if location_id is not KEEP:
            payload["storage_location"] = (
                None
                if location_id is None
                else self._iri("storage_locations", location_id)
            )
        await self.client.update_part_lot(stock_id, payload)

    async def delete_stock(self, stock_id: int) -> None:
        await self.client.delete(self._iri("part_lots", stock_id))

    async def get_stock(self, stock_id: int) -> Stock:
        lot = dict(await self.client.get(self._iri("part_lots", stock_id)))
        where = lot.get("storage_location")
        if isinstance(where, str):
            # A nested location sometimes comes as a bare IRI — fetch its path.
            lot["storage_location"] = await self.client.get(where)
        return stock_from_partdb(lot)

    async def get_location(self, location_id: int) -> Location:
        return location_from_partdb(
            await self.client.get(self._iri("storage_locations", location_id))
        )

    async def create_location(
        self, name: str, parent_id: int | None, *, comment: str = ""
    ) -> Location:
        payload: dict[str, Any] = {"name": name}
        if parent_id is not None:
            payload["parent"] = self._iri("storage_locations", parent_id)
        if comment:
            payload["comment"] = comment
        created = await self.client.create("storage_locations", payload)
        return location_from_partdb(created)

    async def rename_location(self, location_id: int, name: str) -> None:
        await self.client.patch(
            self._iri("storage_locations", location_id), {"name": name}
        )

    async def set_location_parent(self, location_id: int, parent_id: int | None) -> None:
        raise StoreRefused(self._NO_PLACEMENTS)

    async def set_location_full(self, location_id: int, full: bool) -> None:
        raise StoreRefused(self._NO_PLACEMENTS)

    async def mark_labeled(self, part_id: int, template: str) -> None:
        raise StoreRefused("Etykiety wymagają własnej bazy (INVENTORY_STORE=sqlite).")

    async def labeled(self, part_id: int) -> dict[str, Any] | None:
        return None

    async def set_location_layout(self, location_id: int, layout: str) -> None:
        raise StoreRefused(
            "Układ pudełka wymaga własnej bazy (INVENTORY_STORE=sqlite)."
        )

    async def delete_location(self, location_id: int) -> None:
        raise StoreRefused(
            "Usuwanie przegródek wymaga własnej bazy (INVENTORY_STORE=sqlite)."
        )

    async def _photo_type(self) -> str:
        return await resolve_type(self.client, PICTURE_TYPE_NAMES, "Zdjęcie")

    async def create_category(self, name: str, parent_id: int | None = None) -> Category:
        body: dict[str, Any] = {"name": name}
        if parent_id is not None:
            body["parent"] = self._iri("categories", parent_id)
        return category_from_partdb(await self.client.create("categories", body))

    # Category management and inventory settings need the history with undo,
    # which only our own database has.
    _NO_ADMIN = "Zarządzanie kategoriami i ustawienia magazynu działają tylko na naszej bazie."

    async def rename_category(self, category_id: int, name: str) -> None:
        raise StoreRefused(self._NO_ADMIN)

    async def move_category(self, category_id: int, parent_id: int | None) -> None:
        raise StoreRefused(self._NO_ADMIN)

    async def merge_categories(self, source_id: int, target_id: int) -> int:
        raise StoreRefused(self._NO_ADMIN)

    async def hub_settings(self) -> dict[str, Any]:
        return {}

    async def set_hub_setting(self, key: str, value: Any) -> None:
        raise StoreRefused(self._NO_ADMIN)

    async def create_part(
        self,
        name: str,
        category_id: int,
        *,
        description: str = "",
        mpn: str = "",
        needs_review: bool = False,
        notes: str = "",
    ) -> Part:
        payload: dict[str, Any] = {
            "name": name,
            "category": self._iri("categories", category_id),
        }
        if description:
            payload["description"] = description
        if mpn:
            payload["manufacturer_product_number"] = mpn
        if needs_review:
            payload["needs_review"] = True
        if notes:
            payload["comment"] = notes
        return part_from_partdb(await self.client.create_part(payload))

    async def attach_photos(
        self, part_id: int, photos: list[tuple[str, str]]
    ) -> list[str]:
        """Attach (name, url) photos; the first becomes the main photo.

        Attachment names must be unique within a part — Part-DB answers
        `422: name: This value is already used` (measured on v2.15)."""
        if not photos:
            return []
        photo_type = await self._photo_type()
        part_iri = self._iri("parts", part_id)
        refs = []
        for name, url in photos:
            attachment = await self.client.create_attachment(
                {
                    "name": name,
                    "attachment_type": photo_type,
                    "element": part_iri,
                    "url": url,
                }
            )
            refs.append(str(attachment["@id"]))
        await self.client.patch(part_iri, {"master_picture_attachment": refs[0]})
        return refs

    async def add_part_photo(self, part_id: int, url: str, name: str) -> str:
        made = await self.client.create_attachment(
            {
                "name": name,
                "attachment_type": await self._photo_type(),
                "element": self._iri("parts", part_id),
                "url": url,
            }
        )
        return str((made or {}).get("@id") or "")

    async def add_location_photo(self, location_id: int, url: str, name: str) -> None:
        attachment = await self.client.create_attachment(
            {
                "name": name,
                "attachment_type": await self._photo_type(),
                "element": self._iri("storage_locations", location_id),
                "url": url,
            }
        )
        await self.client.patch(
            self._iri("storage_locations", location_id),
            {
                "master_picture_attachment": self._iri(
                    "attachments", entity_id(attachment)
                )
            },
        )

    async def set_main_photo(self, part_id: int, media_id: int | None) -> None:
        await self.client.patch(
            self._iri("parts", part_id),
            {"master_picture_attachment": self._iri("attachments", media_id)},
        )

    async def delete_media(self, media_id: int) -> None:
        await self.client.delete(self._iri("attachments", media_id))

    async def set_rating(
        self, part_id: int, rating: dict[str, Any], version: str = ""
    ) -> list[str]:
        raw = await self.client.get_part(part_id)
        for ref in raw.get("parameters") or []:
            if (ref.get("name") if isinstance(ref, dict) else None) in RATING_NAMES:
                await self.client.delete(
                    str(ref.get("@id") or self._iri("parameters", ref.get("id")))
                )
        part_iri = self._iri("parts", part_id)
        created = []
        for payload in rating_parameters(rating, version):
            result = await self.client.create_parameter(
                {**payload, "element": part_iri}
            )
            created.append(str(result.get("@id")))
        return created

    # --- reads and writes (sources) ------------------------------------------

    async def list_part_media(self, part_id: int) -> list[Media]:
        """Every attachment of a part, with where it came from."""
        part_iri = self._iri("parts", part_id)
        out = []
        for attachment in await self.client.list_attachments():
            element = attachment.get("element") or {}
            owner = element.get("@id") if isinstance(element, Mapping) else element
            if str(owner) == part_iri:
                out.append(media_from_partdb(attachment))
        return out

    async def list_suppliers(self) -> list[Supplier]:
        return [
            Supplier(
                id=entity_id(s), name=s.get("name") or "", ref=str(s.get("@id") or "")
            )
            for s in await self.client.list_suppliers()
        ]

    async def list_offers(self, part_id: int) -> list[Offer]:
        part_iri = self._iri("parts", part_id)
        out = []
        for order in await self.client.list_orderdetails():
            owner = order.get("part")
            owner = owner.get("@id") if isinstance(owner, Mapping) else owner
            if str(owner) != part_iri:
                continue
            supplier = order.get("supplier")
            out.append(
                Offer(
                    supplier=(supplier.get("name") or "")
                    if isinstance(supplier, Mapping)
                    else "",
                    url=order.get("supplier_product_url") or "",
                    part_number=order.get("supplierpartnr") or "",
                )
            )
        return out

    async def add_supplier(self, name: str) -> list[str]:
        made = await self.client.create("suppliers", {"name": name})
        return [str(made["@id"])]

    async def add_offer(
        self,
        part_id: int,
        supplier: Supplier | None,
        supplier_name: str,
        *,
        part_number: str = "",
        url: str = "",
        price: float | None = None,
        currency: str = "",
    ) -> list[str]:
        """Purchase entry: supplier (created when `supplier` is None), index,
        link, and a price for one piece. Returns references of what was made."""
        created: list[str] = []
        if supplier is None:
            made = await self.client.create("suppliers", {"name": supplier_name})
            supplier_ref = str(made["@id"])
            created.append(supplier_ref)
        else:
            supplier_ref = supplier.ref
        payload: dict[str, Any] = {
            "part": self._iri("parts", part_id),
            "supplier": supplier_ref,
            "supplierpartnr": part_number,
        }
        if url:
            payload["supplier_product_url"] = url
        order = await self.client.create("orderdetails", payload)
        created.append(str(order["@id"]))
        if price is not None:
            # No currency: the instance defines none, and an empty field means
            # the base currency — PLN here.
            made_price = await self.client.create(
                "pricedetails",
                {
                    "orderdetail": order["@id"],
                    "price": f"{price:.2f}",
                    "price_related_quantity": 1,
                    "min_discount_quantity": 1,
                },
            )
            created.append(str(made_price["@id"]))
        return created

    async def add_media_from_url(
        self,
        part_id: int,
        name: str,
        url: str,
        kind: MediaKind,
        *,
        preview: bool = True,
        warnings: list[str] | None = None,
    ) -> str:
        """A file from the internet, downloaded into the store when it allows
        downloads (otherwise only the link stays, and `warnings` says so)."""
        type_ref = self._type_refs.get(kind)
        if type_ref is None:
            if kind is MediaKind.DATASHEET:
                names, create_as = DATASHEET_TYPE_NAMES, "Datasheet"
            else:
                names, create_as = PICTURE_TYPE_NAMES, "Zdjęcie"
            type_ref = await resolve_type(self.client, names, create_as)
            self._type_refs[kind] = type_ref
        return await attach_url(
            self.client,
            self._iri("parts", part_id),
            name=name,
            url=url,
            attachment_type=type_ref,
            preview=preview,
            warnings=warnings,
        )

    async def add_params(
        self, part_id: int, params: list[dict[str, Any]], *, source: str = ""
    ) -> list[str]:
        """Parameters as `{"name", "value"?, "typical"?, "min"?, "max"?, "unit"?,
        "symbol"?, "group"?}`; returns references."""
        part_iri = self._iri("parts", part_id)
        created = []
        for param in params:
            payload: dict[str, Any] = {"name": param["name"]}
            for ours, theirs in PARAM_FIELDS:
                if param.get(ours) not in (None, ""):
                    payload[theirs] = param[ours]
            result = await self.client.create_parameter(
                {**payload, "element": part_iri}
            )
            created.append(str(result["@id"]))
        return created

    async def media_by_part(self) -> dict[int, list[Media]]:
        """Attachments of every part in one request, by part id — instead of
        one request per part."""
        index: dict[int, list[Media]] = {}
        for attachment in await self.client.list_attachments():
            element = attachment.get("element") or {}
            owner = element.get("@id") if isinstance(element, Mapping) else element
            owner = str(owner or "")
            if "/parts/" in owner and entity_id(owner) is not None:
                index.setdefault(entity_id(owner), []).append(
                    media_from_partdb(attachment)
                )
        return index


def provider_parameter(raw: JsonDict) -> dict[str, Any]:
    """A parameter from a Part-DB info provider (`ParameterDTO`) as our
    parameter dict. Note `value_typ` (DTO) vs `value_typical` (entity): a silent
    loss of the typical value would leave the parameter without a number."""
    out: dict[str, Any] = {"name": (raw.get("name") or "").strip()}
    for source, ours in (
        ("value_text", "value"),
        ("value_typ", "typical"),
        ("value_min", "min"),
        ("value_max", "max"),
        ("unit", "unit"),
        ("symbol", "symbol"),
        ("group", "group"),
    ):
        value = raw.get(source)
        if value not in (None, ""):
            out[ours] = value
    return out


class PartDbCatalog:
    """Supplier search through Part-DB's info providers (TME, LCSC), with
    parameters handed out in our format. Stage 4 replaces it with our own
    supplier clients; until then rating and enrichment take it as `catalog`."""

    def __init__(self, client: Any) -> None:
        self.client = client

    async def list_info_providers(self) -> list[JsonDict]:
        return await self.client.list_info_providers()

    async def search_info_providers(
        self, keyword: str, providers: list[str] | None = None
    ) -> list[JsonDict]:
        return await self.client.search_info_providers(keyword, providers)

    async def info_provider_details(
        self, provider_key: str, provider_id: str
    ) -> JsonDict:
        details = dict(
            await self.client.info_provider_details(provider_key, provider_id)
        )
        details["parameters"] = [
            provider_parameter(raw) for raw in details.get("parameters") or []
        ]
        return details


# Part-DB resource → our reference kind (the switch to our store rewrites
# the intake history with these).
KINDS = {
    "parts": "part",
    "part_lots": "stock",
    "attachments": "media",
    "categories": "category",
    "storage_locations": "location",
    "parameters": "param",
    "suppliers": "supplier",
    "orderdetails": "offer",
    "pricedetails": "price",
}
OLD_REF = re.compile(r"^/api/(" + "|".join(KINDS) + r")/(\d+)$")


def our_ref(ref: str) -> str:
    match = OLD_REF.match(str(ref))
    return f"{KINDS[match.group(1)]}/{match.group(2)}" if match else ref


def partdb_ref(ref: str) -> str:
    """Our reference back to a Part-DB address (the way back from the switch)."""
    kind, _, number = str(ref).partition("/")
    resources = {ours: theirs for theirs, ours in KINDS.items()}
    if kind in resources and number.isdigit():
        return _rest_iri(resources[kind], int(number))
    return ref
