"""Edits from the Warsztat part card (ADR-022, stage 2).

Every operation is one thing a person does at the shelf: fix the name, took
one piece, put it in a box, this is not SMD. So the functions are small, and
each ends with a fresh row and card of that one part — the phone swaps them
without reloading the whole snapshot.

Boundaries, all deliberate:

* **Everything through the inventory interface (`store`).** This module does
  not know how the store keeps parts, stock or photos.
* **A person creates boxes, not the agent** (ADR-022 refines ADR-017): the
  agent still has no tool that creates a location.
* **An amount spread over several boxes is not guessed.** When a part lies in
  two places, "set 10 pieces" does not say where — we refuse with a reason
  instead of splitting the number silently.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from .sources import SourceError, SourceRecorder
from .store import Accuracy, Location, PartChanges, Stock, Store

LEVEL_NAMES = ("Karton", "Kuweta", "Przegroda")
QUANTITY_KINDS = {
    "exact": Accuracy.EXACT,
    "approx": Accuracy.APPROX,
    "some": Accuracy.PRESENT,
}


class EditError(RuntimeError):
    """The change is impossible or ambiguous — the reason is in the message."""


# --- text fields and flags -----------------------------------------------------


async def update_fields(store: Store, part_id: int, changes: Mapping[str, Any]) -> None:
    """Name, description, notes, category, "checked", technical data, links."""
    out: PartChanges = {}
    if "name" in changes:
        name = str(changes["name"] or "").strip()
        if not name:
            raise EditError("Nazwa nie może być pusta.")
        out["name"] = name
    if "what" in changes:
        out["description"] = str(changes["what"] or "").strip()
    if "notes" in changes:
        out["notes"] = str(changes["notes"] or "").strip()
    if "checked" in changes:
        out["needs_review"] = not bool(changes["checked"])
    if "category" in changes:
        out["category_id"] = int(changes["category"])
    if "mpn" in changes:
        out["mpn"] = str(changes["mpn"] or "").strip()
    if "manufacturer" in changes:
        out["manufacturer"] = str(changes["manufacturer"] or "")
    if "package" in changes:
        out["package"] = str(changes["package"] or "")
    if "mount" in changes:
        out["mount"] = str(changes["mount"] or "").upper()
    if "datasheet_na" in changes:
        out["datasheet_na"] = bool(changes["datasheet_na"])
    if "params" in changes:
        out["params"] = str(changes["params"] or "").strip()
    if out:
        await store.update_part(part_id, out)

    notes = changes.get("stock_notes")
    if notes:
        if not isinstance(notes, Mapping):
            raise EditError("Notatki przy pudełkach: oczekiwano {numer stanu: tekst}.")
        mine = {entry.id for entry in (await store.get_part(part_id, full=False)).stock}
        for raw_id, text in notes.items():
            stock_id = int(raw_id)
            if stock_id not in mine:
                raise EditError(f"Stan #{stock_id} nie należy do części #{part_id}.")
            await store.update_stock(stock_id, description=str(text or "").strip())

    for kind in ("datasheet_url", "shop_url"):
        if changes.get(kind):
            await add_link(store, part_id, str(changes[kind]), kind)


def _shop_label(url: str) -> str:
    """`https://botland.com.pl/…` → `Botland`. Shop name from the address."""
    # No urllib: HTTP/URL libraries live only in the clients (test_layering).
    found = re.match(r"^https?://([^/:?#]+)", url)
    host = found.group(1).lower() if found else ""
    host = re.sub(r"^(www|m)\.", "", host)
    label = host.split(".")[0] if host else "Sklep"
    return label[:1].upper() + label[1:] if label else "Sklep"


async def add_link(store: Store, part_id: int, url: str, kind: str) -> None:
    url = url.strip()
    if not re.match(r"^https?://", url):
        raise EditError("Link musi zaczynać się od http:// albo https://.")
    recorder = SourceRecorder(store)
    shop = _shop_label(url)
    try:
        if kind == "datasheet_url":
            plan = await recorder.plan(str(part_id), shop, datasheet_url=url)
        else:
            plan = await recorder.plan(str(part_id), shop, product_url=url)
        if plan.empty:
            raise EditError("Ten link już jest przy części.")
        await recorder.execute(plan)
    except SourceError as exc:
        raise EditError(str(exc)) from exc
    if kind == "datasheet_url":
        # There is a document now, so "does not apply" is no longer true.
        await store.update_part(part_id, {"datasheet_na": False})


# --- amount --------------------------------------------------------------------


async def set_quantity(
    store: Store, part_id: int, kind: str, amount: float | None, low: bool
) -> None:
    """Amount in one of the ADR-007 shapes."""
    if kind not in QUANTITY_KINDS:
        raise EditError(f"Nieznana postać ilości: {kind!r}.")
    if kind != "some" and (amount is None or amount < 0):
        raise EditError("Podaj liczbę sztuk (0 albo więcej).")
    accuracy = QUANTITY_KINDS[kind]
    value = 0 if kind == "some" else float(amount or 0)
    part = await store.get_part(part_id, full=False)
    if not part.stock:
        await store.add_stock(part_id, amount=value, accuracy=accuracy, low=bool(low))
        return
    if len(part.stock) > 1:
        # An amount over several boxes cannot be split honestly.
        raise EditError(
            "Ta część leży w kilku pudełkach — zmień ilość osobno w każdym z nich."
        )
    await store.update_stock(
        part.stock[0].id, amount=value, accuracy=accuracy, low=bool(low)
    )


async def take_one(store: Store, part_id: int) -> None:
    part = await store.get_part(part_id, full=False)
    counted = [e for e in part.stock if e.accuracy is Accuracy.EXACT]
    if not counted:
        raise EditError("„−1” działa tylko przy ilości liczonej co do sztuki.")
    # Pieces mounted in another thing are not the ones taken from the box (ADR-044).
    free = [e for e in counted if not e.mounted and float(e.amount or 0) > 0]
    counted = free or counted
    entry = max(counted, key=lambda e: float(e.amount or 0))
    left = float(entry.amount or 0)
    if left <= 0:
        raise EditError("Stan już jest zero.")
    await store.update_stock(entry.id, amount=left - 1)


async def put_back_one(store: Store, part_id: int) -> None:
    """"+1 put back": the mirror of `take_one`, with the same rules.

    Only a counted (exact) amount can be raised by one piece — an "about"
    or "there are some" amount has no number to add to, exactly as taking
    refuses it. Same entry choice as taking: not the mounted pieces (ADR-044),
    and the entry holding most, so one tap of each lands on one entry.
    An entry at zero ("all taken") is a valid place to put a piece back.
    """
    part = await store.get_part(part_id, full=False)
    counted = [e for e in part.stock if e.accuracy is Accuracy.EXACT]
    if not counted:
        raise EditError("„+1” działa tylko przy ilości liczonej co do sztuki.")
    free = [e for e in counted if not e.mounted]
    counted = free or counted
    entry = max(counted, key=lambda e: float(e.amount or 0))
    await store.update_stock(entry.id, amount=float(entry.amount or 0) + 1)


# --- boxes ---------------------------------------------------------------------


def _in_box(stock: Iterable[Stock], box_id: int) -> Stock | None:
    return next(
        (e for e in stock if e.location is not None and e.location.id == box_id), None
    )


async def assign_box(
    store: Store, part_id: int, box_id: int, from_box: int | None = None
) -> None:
    """Put into a box. `from_box` = move it from there.

    Which stock entry moves: the one named (a move) → a loose one → a new entry
    in this box with an unknown amount (the part lies in two places).
    """
    part = await store.get_part(part_id, full=False)
    if _in_box(part.stock, box_id) is not None:
        raise EditError("Ta część już jest w tym pudełku.")
    if from_box is not None:
        chosen = _in_box(part.stock, from_box)
        if chosen is None:
            raise EditError("Nie ma tej części we wskazanym pudełku.")
    else:
        chosen = next((e for e in part.stock if e.location is None), None)
    if chosen is not None:
        await store.update_stock(chosen.id, location_id=box_id)
        return
    await store.add_stock(
        part_id, amount=0, accuracy=Accuracy.PRESENT, location_id=box_id
    )


async def remove_from_box(store: Store, part_id: int, box_id: int) -> None:
    """Take out of a box. The last stock entry stays (loose), others go.

    Deleting the only entry would turn the part into a catalogue entry —
    "don't have" — while it still lies on the table, just without a box.
    """
    part = await store.get_part(part_id, full=False)
    entry = _in_box(part.stock, box_id)
    if entry is None:
        raise EditError("Nie ma tej części w tym pudełku.")
    if len(part.stock) == 1:
        await store.update_stock(entry.id, location_id=None)
    else:
        await store.delete_stock(entry.id)


def next_box_name(
    locations: Iterable[Location],
    parent_id: int | None,
    levels: tuple[str, ...] | list[str] = LEVEL_NAMES,
) -> tuple[str, str]:
    """(name, code) of the next box: Karton A → Kuweta A1 → Przegroda 01.
    `levels` are the level names from the inventory settings (mock-up 28)."""
    locations = list(locations)
    by_id = {loc.id: loc for loc in locations}
    codes = {loc.code for loc in locations}
    if parent_id is None:
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            if letter not in codes:
                return f"{levels[0]} {letter}", letter
        raise EditError("Skończyły się litery kartonów.")
    parent = by_id.get(parent_id)
    if parent is None:
        raise EditError("Nie ma takiego pudełka nadrzędnego.")
    parent_code = parent.code
    depth = len(parent_code.split("/"))
    if depth >= len(levels):
        raise EditError("Przegroda to najniższy poziom — głębiej się nie da.")
    letter = parent_code.split("/")[0]
    for n in range(1, 100):
        token = f"{letter}{n}" if depth == 1 else f"{n:02d}"
        if f"{parent_code}/{token}" not in codes:
            return f"{levels[depth]} {token}", f"{parent_code}/{token}"
    raise EditError("Za dużo pudełek na jednym poziomie.")


async def rename_box(store: Store, box_id: int, name: str) -> None:
    """New box name. The label code comes from the name (last word), so a new
    name changes the code too — the label has to be reprinted then."""
    name = (name or "").strip()
    if not name:
        raise EditError("Nazwa pudełka nie może być pusta.")
    if len(name) > 80:
        raise EditError("Nazwa pudełka jest za długa (najwyżej 80 znaków).")
    locations = await store.list_locations()
    box = next((loc for loc in locations if loc.id == box_id), None)
    if box is None:
        raise EditError("Nie ma takiego pudełka.")
    if any(
        loc.id != box_id
        and loc.parent_id == box.parent_id
        and loc.name.casefold() == name.casefold()
        for loc in locations
    ):
        raise EditError(f"Obok jest już pudełko o nazwie „{name}”.")
    await store.rename_location(box_id, name)


async def box_levels(store: Store) -> list[str]:
    from .inventory_admin import settings as inventory_settings

    return (await inventory_settings(store))["box_levels"]


async def create_box(store: Store, parent_id: int | None, name: str = "") -> Location:
    default_name, _code = next_box_name(
        await store.list_locations(), parent_id, await box_levels(store)
    )
    return await store.create_location((name or "").strip() or default_name, parent_id)


# --- photos --------------------------------------------------------------------


async def add_photo(store: Store, part_id: int, url: str, name: str) -> None:
    """Attach a photo kept by us (an address, not a copy — ADR-020/022)."""
    await store.add_part_photo(part_id, url, name)
    part = await store.get_part(part_id, full=False)
    if part.main_photo is None and part.media:
        await set_main_photo(store, part_id, part.media[-1].id)


async def set_main_photo(store: Store, part_id: int, media_id: int | None) -> None:
    await store.set_main_photo(part_id, media_id)


async def remove_photo(store: Store, part_id: int, media_id: int) -> None:
    part = await store.get_part(part_id, full=False)
    if media_id not in {m.id for m in part.media}:
        raise EditError("To zdjęcie nie należy do tej części.")
    await store.delete_media(media_id)


async def add_box_photo(store: Store, box_id: int, url: str, name: str) -> None:
    """Photo of a box (an open tray). A new photo becomes the main one at once —
    it is taken to show how the box looks now."""
    await store.add_location_photo(box_id, url, name)


async def delete_part(store: Store, part_id: int, confirm_name: str) -> None:
    part = await store.get_part(part_id, full=False)
    if (confirm_name or "").strip().casefold() != part.name.strip().casefold():
        raise EditError("Potwierdzenie nie zgadza się z nazwą części.")
    await store.delete_part(part_id)


async def merge_parts(store: Store, source_id: int, target_id: int) -> dict[str, int]:
    """The part `source_id` turns out to be the same thing as `target_id`:
    its stock, photos and the rest go to the target and the source goes away.
    Which of the two stays is the person's choice — the one whose card they
    opened is the one that goes into the other."""
    if int(source_id) == int(target_id):
        raise EditError("Części nie da się scalić z nią samą.")
    await store.get_part(source_id, full=False)  # a missing part stops here
    await store.get_part(target_id, full=False)
    return await store.merge_parts(source_id, target_id)


SCHEMATIC_NAME = "Schemat z pomiaru testerem"


async def set_measurement(
    store: Store, part_id: int, result: Mapping[str, Any], schematic_url: str = ""
) -> list[str]:
    """A tester result (`/api/tester/measure` or ic-tester's own answer) becomes
    the part's measurement, replacing the previous one. Also for parts long in
    stock: "measure what I have" (2026-11-19). The drawing is added once — it is
    drawn from the parameters, so it follows the new measurement by itself."""
    from . import measurement as meas
    from .intake.proposals import measurement_parameters

    clean = meas.from_tester(dict(result))
    if not clean.get("ok") or clean.get("part") in (None, "", "none"):
        raise EditError("Pomiar nic nie wykrył — nie zapisuję go przy części.")
    made = await store.replace_tester_measurement(
        part_id, measurement_parameters(clean)
    )
    if schematic_url:
        part = await store.get_part(part_id)
        if not any(m.name == SCHEMATIC_NAME for m in part.media):
            made.append(
                await store.add_part_photo(part_id, schematic_url, SCHEMATIC_NAME)
            )
    return made
