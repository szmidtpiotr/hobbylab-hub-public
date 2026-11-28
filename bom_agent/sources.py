"""Skąd to jest i po ile — moduły ze sklepów spoza katalogów (#68).

TME i LCSC mają API i wbudowanego providera (#67). Botland i Allegro nie
mają ani jednego, ani drugiego, a stamtąd bierze się większość modułów
w tym warsztacie. Zmierzone: strona Botlandu daje się odczytać i niesie
nazwę, indeks, cenę, zdjęcie i tabelę parametrów; Allegro odpowiada
**403** na każdą próbę automatycznego odczytu.

Dlatego dane zbiera **agent w sesji** — czyta stronę sklepu i podaje je
tutaj gotowe (ADR-005: rozpoznawanie i wnioskowanie jest po stronie
agenta, nie osobnej usługi). Ten moduł tylko zapisuje, zawsze po planie.

Trzy rozstrzygnięcia:

1. **Indeks sklepu to nie numer katalogowy producenta.** `KAB-08134` jest
   indeksem Botlandu i w polu MPN blokował wyszukiwanie u dystrybutorów —
   pytaliśmy katalog TME o symbol sklepu. Właściwe miejsce to wpis
   zakupowy (`Offer.part_number`), i tam go przenosimy.
2. **Zdjęcie ze sklepu zjeżdża do nas.** Oferta na Allegro znika po
   miesiącu, karta produktu w Botlandzie zmienia adres przy przebudowie.
3. **Cena jest informacją historyczną, nie prawdą o dziś.** Zapisujemy ją
   razem z datą zakupu i linkiem, żeby przy „kończy się" było wiadomo,
   gdzie dokupić i czego się spodziewać.

Reads and writes go through the inventory interface (`store`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .naming import normalize
from .selection import SelectionError, name_of, select_parts
from .store import MediaKind, Part, Store, Supplier

JsonDict = dict[str, Any]


class SourceError(RuntimeError):
    """Zapisu źródła nie da się wykonać."""


@dataclass
class SourcePlan:
    part: Part
    supplier_name: str
    supplier: Supplier | None = None  # an existing supplier, or None (created)
    supplier_part_number: str = ""
    product_url: str = ""
    price: float | None = None
    picture_url: str = ""
    datasheet_url: str = ""
    description: str = ""
    parameters: list[dict[str, str]] = field(default_factory=list)  # name, value, unit
    # Indeks sklepu wpisany w pole producenta — do przeniesienia tam, gdzie
    # jego miejsce. To nie kosmetyka: w polu MPN psuje wyszukiwanie u TME
    # i LCSC, bo tamte katalogi takiego numeru nie znają.
    move_mpn: str = ""
    existing_order: bool = False
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def new_order(self) -> bool:
        """Czy powstanie wpis zakupowy. Sam indeks też jest informacją —
        mówi, pod czym szukać w sklepie, nawet bez linku i ceny."""
        return not self.existing_order and bool(
            self.supplier_part_number or self.product_url or self.price is not None
        )

    @property
    def empty(self) -> bool:
        return not (
            self.picture_url
            or self.datasheet_url
            or self.parameters
            or self.description
            or self.move_mpn
            or self.new_order
        )

    def as_text(self) -> str:
        lines = [f"Część: {name_of(self.part)}", f"Sklep: {self.supplier_name}"]
        if self.supplier is None:
            lines.append("  (dostawca zostanie utworzony — nie ma go jeszcze w bazie)")

        if self.existing_order:
            lines.append("  wpis zakupowy już istnieje — nie dubluję")
        else:
            bits = []
            if self.supplier_part_number:
                bits.append(f"indeks {self.supplier_part_number}")
            if self.product_url:
                bits.append(self.product_url)
            if self.price is not None:
                bits.append(f"{self.price:.2f} zł")
            if bits:
                lines.append("  wpis zakupowy: " + " · ".join(bits))

        adds = []
        if self.picture_url:
            adds.append("zdjęcie ze sklepu")
        if self.datasheet_url:
            adds.append("dokumentacja")
        if self.parameters:
            adds.append(f"{len(self.parameters)} parametrów")
        if self.description:
            adds.append("opis")
        if adds:
            lines.append("  dołożę: " + ", ".join(adds))

        if self.move_mpn:
            lines.append(
                f"  przeniosę {self.move_mpn} z pola producenta do wpisu "
                "zakupowego — to indeks sklepu, a w polu MPN blokuje "
                "wyszukiwanie u TME i LCSC"
            )

        if self.skipped:
            lines.append("  pomijam (już jest): " + ", ".join(self.skipped))
        if self.warnings:
            lines += ["", "UWAGI:"] + [f"  ! {w}" for w in self.warnings]

        if self.empty:
            lines += ["", "Nie ma czego dopisać — ta część ma już wszystko."]
        else:
            lines += ["", "Nic jeszcze nie zapisano. Zatwierdź przez confirm=true."]
        return "\n".join(lines)


class SourceRecorder:
    """Zapisuje, skąd część pochodzi: sklep, indeks, link, cena, zdjęcie."""

    def __init__(self, store: Store):
        self.store = store

    async def plan(
        self,
        part: str,
        supplier: str,
        *,
        supplier_part_number: str = "",
        product_url: str = "",
        price: float | None = None,
        picture_url: str = "",
        datasheet_url: str = "",
        description: str = "",
        parameters: list[JsonDict] | None = None,
    ) -> SourcePlan:
        supplier = (supplier or "").strip()
        if not supplier:
            raise SourceError("Podaj sklep — np. `Botland` albo `Allegro`.")

        parts = await self.store.list_parts()
        try:
            selection = select_parts(parts, [part])
        except SelectionError as exc:
            raise SourceError(str(exc)) from exc
        if selection.ambiguous:
            wanted, candidates = selection.ambiguous[0]
            raise SourceError(
                f"Nie wiadomo, o którą część chodzi przy {wanted!r}: "
                f"{', '.join(candidates)}. Podaj dokładną nazwę albo "
                "identyfikator z Part-DB."
            )
        if not selection.chosen:
            raise SourceError(f"Nie ma w magazynie części {part!r}.")

        chosen = selection.chosen[0]
        plan = SourcePlan(
            part=chosen,
            supplier_name=supplier,
            supplier_part_number=supplier_part_number.strip(),
            product_url=product_url.strip(),
            price=price,
            description=description.strip(),
        )

        for existing in await self.store.list_suppliers():
            if normalize(existing.name) == normalize(supplier):
                plan.supplier = existing
                break

        # A purchase entry repeated for the same shop and index adds nothing,
        # and multiplies with every repeated call.
        for offer in await self.store.list_offers(chosen.id):
            if normalize(offer.part_number) == normalize(plan.supplier_part_number):
                plan.existing_order = True
                break

        existing_media = await self.store.list_part_media(chosen.id)
        have = {m.source_url for m in existing_media}
        have_names = {m.name for m in existing_media}

        if picture_url and picture_url not in have:
            if _picture_name(supplier) in have_names:
                plan.skipped.append("zdjęcie ze sklepu (taka nazwa już jest)")
            else:
                plan.picture_url = picture_url.strip()
        elif picture_url:
            plan.skipped.append("zdjęcie ze sklepu")

        if datasheet_url and datasheet_url not in have:
            if _datasheet_name(supplier) in have_names:
                plan.skipped.append("dokumentacja (taka nazwa już jest)")
            else:
                plan.datasheet_url = datasheet_url.strip()
        elif datasheet_url:
            plan.skipped.append("dokumentacja")

        existing_parameters = {normalize(name) for name in chosen.param_names}
        for raw in parameters or []:
            name = str(raw.get("name") or "").strip()
            value = str(raw.get("value") or raw.get("value_text") or "").strip()
            if not name or not value or normalize(name) in existing_parameters:
                continue
            param = {"name": name, "value": value}
            if raw.get("unit"):
                param["unit"] = str(raw["unit"])
            plan.parameters.append(param)

        if plan.description and chosen.description.strip():
            plan.skipped.append("opis")
            plan.description = ""

        mpn = chosen.mpn.strip()
        if mpn and plan.supplier_part_number:
            if normalize(mpn) == normalize(plan.supplier_part_number):
                plan.move_mpn = mpn

        return plan

    async def execute(self, plan: SourcePlan) -> list[str]:
        if plan.empty:
            raise SourceError("Nie ma czego dopisać.")

        created: list[str] = []
        part_id = plan.part.id

        if plan.new_order:
            created += await self.store.add_offer(
                part_id,
                plan.supplier,
                plan.supplier_name,
                part_number=plan.supplier_part_number,
                url=plan.product_url,
                price=plan.price,
            )
        elif plan.supplier is None:
            # Nothing to buy from, but the shop is still recorded as a supplier.
            created += await self.store.add_supplier(plan.supplier_name)

        if plan.picture_url:
            created.append(
                await self.store.add_media_from_url(
                    part_id,
                    _picture_name(plan.supplier_name),
                    plan.picture_url,
                    MediaKind.PHOTO,
                    warnings=plan.warnings,
                )
            )
        if plan.datasheet_url:
            created.append(
                await self.store.add_media_from_url(
                    part_id,
                    _datasheet_name(plan.supplier_name),
                    plan.datasheet_url,
                    MediaKind.DATASHEET,
                    preview=False,
                    warnings=plan.warnings,
                )
            )

        created += await self.store.add_params(
            part_id, plan.parameters, source=f"supplier:{plan.supplier_name}"
        )

        changes: dict[str, Any] = {}
        if plan.description:
            changes["description"] = plan.description
        if plan.move_mpn:
            changes["mpn"] = ""
        if changes:
            await self.store.update_part(part_id, changes)

        return created


def _picture_name(supplier: str) -> str:
    return f"Zdjęcie ze sklepu ({supplier})"


def _datasheet_name(supplier: str) -> str:
    return f"Dokumentacja ({supplier})"
