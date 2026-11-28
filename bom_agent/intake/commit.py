"""Committing a recognition: intake queue item → parts and stock in the inventory.

Rule from 05-mcp-tools: **bulk operations are confirmed.** `plan()` says what
will happen and writes nothing; `execute()` writes only on an explicit
`confirm`. A mistake at intake spoils a dozen entries at once, and without a
plan you would see it only in the database.

Everything goes through the inventory interface (`store`); this module only
makes decisions. References handed out (`refs`, `merge_into`) are the store's
own (`Part.ref`) and are passed on as they are.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Reguły porównywania nazw są wspólne dla całego systemu i mieszkają
# w `bom_agent/naming.py`; intake był tylko ich pierwszym użytkownikiem.
from ..locations import LocationError, location_label, resolve_location
from ..naming import normalize, tokens
from ..quantity import UnknownBucket, bucket_of, parse_bucket
from ..store import Accuracy, Location, Part, Store, StoreError
from .images import CropBox, CropError

JsonDict = dict[str, Any]

_NUMBER = re.compile(r"\s*-?\d+(?:[.,]\d+)?\s*")


class CommitError(RuntimeError):
    """Zatwierdzenie jest niewykonalne — np. nie ma takiej lokalizacji."""


def _amount_of(raw: JsonDict) -> tuple[float, bool]:
    """Ilość z pozycji: liczba albo kubełek klasy B (#29, ADR-007).

    Dyktowanie mówi „dużo setek nanofaradów", nie „dwieście sztuk", więc
    `amount` przyjmuje też słowo. Przelicznik siedzi w `quantity.py`, żeby
    „dużo" znaczyło to samo w każdej sesji — inaczej zrzut stanu przestaje
    być porównywalny między pozycjami.

    Kubełek sam ustawia `instock_unknown`, bo liczba jest wtedy środkiem
    przedziału, a nie pomiarem.
    """
    bucket = raw.get("bucket")
    amount = raw.get("amount", 1)
    word = str(bucket) if bucket else ""
    if not word and isinstance(amount, str) and not _NUMBER.fullmatch(amount):
        word = amount

    if word:
        try:
            return parse_bucket(word)
        except UnknownBucket as exc:
            raise CommitError(str(exc)) from exc

    if isinstance(amount, str):
        amount = amount.strip().replace(",", ".")
    try:
        return float(amount or 0), False
    except (TypeError, ValueError) as exc:
        raise CommitError(
            f"Ilość {amount!r} nie jest ani liczbą, ani kubełkiem"
        ) from exc


@dataclass(frozen=True)
class SourcePhoto:
    """Zdjęcie z kolejki, na podstawie którego powstało rozpoznanie (#64).

    Przy module bez czytelnego nadruku to jedyny wiarygodny obraz tej
    konkretnej sztuki — katalogowe zdjęcie producenta pokazuje wzorzec,
    a nie egzemplarz z wytartym sitodrukiem, który trzymasz w ręce.

    `crop` zawęża je do **jednej płytki z kadru, na którym leży ich kilka**
    (#72). Wycinek nie jest nowym plikiem: to cztery liczby doklejone do
    adresu, z których serwer odtwarza fragment na żądanie.
    """

    url: str
    item_id: int
    crop: CropBox | None = None

    @property
    def label(self) -> str:
        if self.crop is None:
            return f"Zdjęcie własne (intake #{self.item_id})"
        # Współrzędne w nazwie nie są dla człowieka — są tym, po czym
        # poznasz, że dwa załączniki tej samej pozycji pokazują dwie różne
        # płytki, a nie ten sam kadr dwa razy.
        return (
            f"Zdjęcie własne — wycinek {self.crop.as_param()} (intake #{self.item_id})"
        )

    def cropped(self, crop: CropBox) -> SourcePhoto:
        separator = "&" if "?" in self.url else "?"
        return SourcePhoto(
            url=f"{self.url}{separator}crop={crop.as_param()}",
            item_id=self.item_id,
            crop=crop,
        )


SIZE_PARAM = "Wymiary ok."


def size_text(raw: Any) -> str:
    """`size_mm` from the assistant → "45 × 20 × 12 mm". Takes a list of
    numbers or a text like "45x20x12"; two or three sides, each 0.2–600 mm,
    longest first. Anything else is dropped: a wrong size is worse than none."""
    if raw is None or raw == "":
        return ""
    if isinstance(raw, (list, tuple)):
        found = [str(x) for x in raw]
    else:
        found = re.findall(r"\d+(?:[.,]\d+)?", str(raw))
    try:
        sides = [float(x.replace(",", ".")) for x in found]
    except ValueError:
        return ""
    if len(sides) not in (2, 3) or not all(0.2 <= s <= 600 for s in sides):
        return ""
    return " × ".join(f"{s:g}" for s in sorted(sides, reverse=True)) + " mm"


@dataclass
class PartSpec:
    """Jedna rozpoznana pozycja — to, co agent zobaczył na zdjęciu."""

    name: str
    amount: float = 1
    category: str = ""
    mpn: str = ""
    description: str = ""
    manufacturer: str = ""
    instock_unknown: bool = False
    needs_review: bool = False
    note: str = ""
    # Rozstrzygnięcia niejednoznacznej deduplikacji (#24). Puste = agent
    # jeszcze nie zdecydował; wtedy zapis się zatrzymuje i pyta.
    merge_into: str = ""
    force_new: bool = False
    # Wycinek kadru pokazujący **tę jedną** płytkę (#72) i numer ujęcia,
    # z którego go bierzemy (1 = zdjęcie główne pozycji).
    crop: CropBox | None = None
    shot: int = 1
    # Approximate size read from the ruled mat in the photo, "45 × 20 × 12 mm"
    # ('' = no scale in the shot). Kept on the part so a box is chosen by
    # what fits, not by the name alone (owner, 2026-11-21).
    size_mm: str = ""
    # What the product page the person linked says (manual add with a link):
    # `{"supplier", "product_url", "picture_url", "parameters": [{name, value}]}`.
    # Saved with a **new** part; the picture only when the part has no own photo.
    source: JsonDict = field(default_factory=dict)
    # Body and mounting of the part (the person's catalogue columns) and the
    # datasheet link the assistant found (P8D.1). All optional; written to a
    # NEW part only, through the same edit path as the part form.
    package: str = ""
    mount: str = ""
    datasheet_url: str = ""

    @classmethod
    def from_dict(cls, raw: JsonDict) -> PartSpec:
        name = (raw.get("name") or "").strip()
        if not name:
            raise CommitError("Pozycja bez nazwy — nie ma czego zapisać")
        amount, uncertain = _amount_of(raw)
        return cls(
            name=name,
            amount=amount,
            category=(raw.get("category") or "").strip(),
            mpn=(raw.get("mpn") or "").strip(),
            description=(raw.get("description") or "").strip(),
            manufacturer=(raw.get("manufacturer") or "").strip(),
            instock_unknown=bool(raw.get("instock_unknown", False)) or uncertain,
            needs_review=bool(raw.get("needs_review", False)),
            note=(raw.get("note") or "").strip(),
            merge_into=(raw.get("merge_into") or "").strip(),
            force_new=bool(raw.get("force_new", False)),
            crop=cls._crop_of(raw),
            shot=cls._shot_of(raw),
            size_mm=size_text(raw.get("size_mm")),
            source=cls._source_of(raw),
            package=str(raw.get("package") or "").strip(),
            mount=str(raw.get("mount") or "").strip().upper(),
            datasheet_url=cls._url_of(raw.get("datasheet_url")),
        )

    @staticmethod
    def _url_of(value: Any) -> str:
        """A web address or nothing: a stray word would fail at the edit path."""
        text = str(value or "").strip()
        return text if text.lower().startswith(("http://", "https://")) else ""

    @staticmethod
    def _source_of(raw: JsonDict) -> JsonDict:
        source = raw.get("source")
        if not isinstance(source, dict):
            return {}
        kept: JsonDict = {}
        for key in ("supplier", "product_url", "picture_url"):
            value = str(source.get(key) or "").strip()
            if value:
                kept[key] = value
        parameters = [
            {"name": str(p.get("name") or "").strip(), "value": str(p.get("value") or "").strip()}
            for p in source.get("parameters") or []
            if isinstance(p, dict)
        ]
        parameters = [p for p in parameters if p["name"] and p["value"]]
        if parameters:
            kept["parameters"] = parameters
        return kept

    @staticmethod
    def _crop_of(raw: JsonDict) -> CropBox | None:
        crop = raw.get("crop")
        if crop is None or crop == "" or crop == []:
            return None
        try:
            return CropBox.parse(crop)
        except CropError as exc:
            name = (raw.get("name") or "?").strip()
            raise CommitError(f"Wycinek części {name!r}: {exc}") from exc

    @staticmethod
    def _shot_of(raw: JsonDict) -> int:
        shot = raw.get("shot", 1)
        try:
            index = int(shot)
        except (TypeError, ValueError) as exc:
            raise CommitError(f"Numer ujęcia {shot!r} nie jest liczbą") from exc
        if index < 1:
            raise CommitError(f"Ujęcia numerujemy od 1, a nie od {index}")
        return index


def _site_name(url: str) -> str:
    """`https://www.geprc.com/x` → `geprc.com` — the supplier's name when none was given."""
    host = re.sub(r"^[a-z]+://", "", url.strip(), flags=re.I).split("/", 1)[0].split(":", 1)[0]
    return re.sub(r"^www\.", "", host, flags=re.I)


@dataclass
class PlannedPart:
    spec: PartSpec
    existing_part: Part | None = None
    new_category: str = ""
    # Części podobne, ale nie takie same. Niepusta lista wstrzymuje zapis:
    # o tym rozstrzyga człowiek, nie heurystyka (06-intake).
    similar: list[Part] = field(default_factory=list)
    # Obrazy dla **tej** części: wszystkie ujęcia pozycji, a przy zdjęciu
    # grupowym — sam wycinek z jej płytką (#72).
    photos: list[SourcePhoto] = field(default_factory=list)
    # The part made by `execute()` for this entry (None when stock went to an
    # existing part) — later steps (rating, measurement) attach to it.
    created: Part | None = None

    @property
    def undecided(self) -> bool:
        return bool(self.similar) and self.existing_part is None

    @property
    def action(self) -> str:
        if self.undecided:
            return "DO ROZSTRZYGNIĘCIA"
        return "dołoży stan" if self.existing_part else "utworzy część"

    def describe(self) -> str:
        bits = [f"{self.action}: {self.spec.name}"]
        if self.spec.mpn:
            bits.append(f"MPN {self.spec.mpn}")
        # Przy klasie B liczba jest środkiem przedziału, więc obok niej stoi
        # słowo kubełka — „~200" czyta się jak pomiar, „~200 (dużo)" nie.
        amount = (
            f"~{self.spec.amount:g} ({bucket_of(self.spec.amount)})"
            if self.spec.instock_unknown
            else f"{self.spec.amount:g} szt."
        )
        bits.append(amount)
        if self.spec.size_mm:
            bits.append(f"ok. {self.spec.size_mm}")
        if self.existing_part:
            bits.append(f"do istniejącej {self.existing_part.ref}")
        if self.new_category:
            bits.append(f"NOWA kategoria: {self.new_category}")
        if self.spec.crop:
            bits.append(f"wycinek ujęcia {self.spec.shot}: {self.spec.crop.as_param()}")
        if self.spec.needs_review:
            bits.append("[do sprawdzenia]")
        line = " · ".join(bits)

        if self.undecided:
            candidates = "; ".join(f"{part.name} ({part.ref})" for part in self.similar)
            line += (
                f"\n       podobne w bazie: {candidates}"
                '\n       → dopisz merge_into="<IRI>", jeśli to ta sama część, '
                "albo force_new=true, jeśli inna"
            )
        return line


@dataclass
class CommitPlan:
    location: Location | None
    parts: list[PlannedPart] = field(default_factory=list)
    # Wszystkie ujęcia pozycji kolejki (#66). Pierwsze zostaje miniaturą,
    # reszta dokłada widok od spodu i zbliżenie na sitodruk.
    photos: list[SourcePhoto] = field(default_factory=list)
    # Rzeczy, które nie wyszły, ale nie unieważniają zapisu — np. nieudane
    # podpięcie zdjęcia. Stan w magazynie jest ważniejszy niż ilustracja,
    # więc takie potknięcie ma zostać zgłoszone, a nie wywrócić commit.
    warnings: list[str] = field(default_factory=list)
    # Numer z torebki („P367", `IntakeItem.label`). Trafia do komentarza
    # każdego zakładanego stanu — po nim Warsztat znajduje część, gdy w ręku
    # jest opisana torebka, a nie nazwa.
    label: str = ""

    @property
    def undecided(self) -> list[PlannedPart]:
        return [part for part in self.parts if part.undecided]

    def as_text(self) -> str:
        lines = [f"Lokalizacja: {location_label(self.location)}"]
        if self.label:
            lines.append(f"Numer na torebce: {self.label} (trafi do stanu)")
        lines.append("")
        lines += [f"  {i + 1}. {p.describe()}" for i, p in enumerate(self.parts)]
        whole = [
            p
            for p in self.parts
            if p.existing_part is None and p.spec.crop is None and p.photos
        ]
        if self.photos and whole:
            count = len(self.photos)
            what = "zdjęcie z kolejki" if count == 1 else f"{count} ujęć z kolejki"
            lines += [
                "",
                f"Nowe części dostaną {what}: "
                + ", ".join(photo.url for photo in self.photos),
            ]
        # Wycinki wypisujemy osobno i po nazwie części, bo to jedyne miejsce,
        # w którym da się zauważyć przed zapisem, że dwie płytki dostały tę
        # samą ramkę — czyli że jedna z nich ma zdjęcie czegoś innego.
        cut = [p for p in self.parts if p.spec.crop is not None]
        if cut:
            lines += ["", "Wycinki ze zdjęcia grupowego — każda część dostanie swój:"]
            lines += [
                f"  · {p.spec.name} → {photo.url}" for p in cut for photo in p.photos
            ]
            without = [p.spec.name for p in cut if not p.photos]
            if without:
                lines += [f"  ! bez zdjęcia (część już istnieje): {', '.join(without)}"]
        new_categories = {p.new_category for p in self.parts if p.new_category}
        if new_categories:
            lines += [
                "",
                f"Nowe kategorie do utworzenia: {', '.join(sorted(new_categories))}",
            ]
        if self.undecided:
            lines += [
                "",
                f"WSTRZYMANE: {len(self.undecided)} poz. ma podobne części w bazie. "
                "Zapytaj użytkownika, czy to te same, i rozstrzygnij — "
                "zapis z confirm=true odmówi, dopóki tego nie zrobisz.",
            ]
        else:
            lines += ["", "Nic jeszcze nie zapisano. Zatwierdź przez confirm=true."]
        if self.warnings:
            lines += ["", "UWAGI:"] + [f"  ! {warning}" for warning in self.warnings]
        return "\n".join(lines)


class IntakeCommitter:
    """Buduje plan zapisu i — po potwierdzeniu — wykonuje go."""

    def __init__(self, store: Store):
        self.store = store

    # --- rozwiązywanie odwołań --------------------------------------------

    async def resolve_location(self, wanted: str) -> Location | None:
        """Znajdź lokalizację po nazwie, pełnej ścieżce albo kodzie `A/A1`.

        **Pusta wartość jest dozwolona i znaczy „jeszcze nieprzypisane".**
        `PartLot.storage_location` jest w Part-DB polem opcjonalnym, więc
        „mam, ale nie wiem gdzie" to pełnoprawny stan, a nie brak danych.
        Tak wygląda część zarejestrowana przed zbudowaniem struktury pudeł
        (ADR-017) — trafia do magazynu i czeka na przypisanie.

        Samo szukanie siedzi w `bom_agent/locations.py`, wspólnie
        z przypisywaniem pojemników (#62); tutaj zostaje tylko przełożenie
        błędu na typ, którego oczekuje zatwierdzanie intake'u.
        """
        try:
            return await resolve_location(self.store, wanted)
        except LocationError as exc:
            raise CommitError(str(exc)) from exc

    def match(
        self, spec: PartSpec, parts: list[Part]
    ) -> tuple[Part | None, list[Part]]:
        """Zwróć (trafienie pewne, kandydaci do rozstrzygnięcia).

        Deduplikacja z 06-intake ma trzy wyjścia, nie dwa:

        * **znaleziona** — ta sama znormalizowana **nazwa** → dokładamy stan,
          nie tworzymy duplikatu;
        * **podobna, ale niepewna** — ten sam MPN przy rozbieżnej nazwie
          (ADR-019), wspólny rozpoznawalny człon (`esp32`, `max7219`) albo
          jedna nazwa zawiera drugą → **pytamy**;
        * **nieznaleziona** → nowa część.

        Tożsamością jest nazwa, nie MPN: MPN identyfikuje układ scalony, a
        dziesiątki różnych modułów dzielą jeden `TP4056`/`MAX7219` (#70). Sam
        zgodny MPN zostaje więc silnym sygnałem podobieństwa, nie kluczem
        scalającym.

        Bez środkowego przypadku po trzech kartonach baza ma `ESP32 DevKit`,
        `ESP32-WROOM-32 DevKit v1` i `esp32 devkit` jako trzy różne części,
        a `check_bom` przestaje działać. Zgadywanie na siłę byłoby jednak
        gorsze: scalenie `AMS1117-3.3` z `AMS1117-5.0` to inne napięcie
        w układzie, więc rozstrzyga człowiek.
        """
        if spec.merge_into:
            forced = next((part for part in parts if part.ref == spec.merge_into), None)
            if forced is None:
                raise CommitError(
                    f"merge_into={spec.merge_into!r} nie wskazuje na istniejącą część"
                )
            return forced, []

        # Tożsamością części jest jej NAZWA, nie MPN (ADR-019, #70). MPN
        # identyfikuje układ scalony na płytce, a dziesiątki różnych modułów
        # dzielą jeden układ (`TP4056`, `MAX7219`). Sam zgodny MPN robi więc
        # z części kandydata do rozstrzygnięcia, a nie pewne trafienie —
        # inaczej ładowarka z zabezpieczeniem scala się z ładowarką bez.
        name_key = normalize(spec.name)
        mpn_key = normalize(spec.mpn) if spec.mpn else ""

        spec_tokens = tokens(spec.name) | tokens(spec.mpn)
        similar: list[Part] = []

        for part in parts:
            part_name = part.name
            part_mpn = part.mpn

            part_name_key = normalize(part_name)

            if name_key and name_key == part_name_key:
                return part, []

            if spec.force_new:
                continue

            part_mpn_key = normalize(part_mpn)
            same_mpn = bool(mpn_key) and mpn_key == part_mpn_key
            part_tokens = tokens(part_name) | tokens(part_mpn)
            contained = (
                bool(name_key)
                and bool(part_name_key)
                and (name_key in part_name_key or part_name_key in name_key)
            )
            if same_mpn or (spec_tokens & part_tokens) or contained:
                similar.append(part)

        return None, similar

    async def record_source(
        self, part: Part, spec: PartSpec, has_photo: bool, warnings: list[str]
    ) -> list[str]:
        """What the linked product page says, saved with the new part: the
        link, the parameters, and the page's picture when the person gave no
        photo of their own. A failure here never undoes the part."""
        from ..sources import SourceError, SourceRecorder

        source = spec.source
        url = source.get("product_url", "")
        supplier = source.get("supplier") or spec.manufacturer or _site_name(url)
        if not supplier:
            return []
        recorder = SourceRecorder(self.store)
        try:
            plan = await recorder.plan(
                f"#{part.id}",
                supplier,
                product_url=url,
                picture_url="" if has_photo else source.get("picture_url", ""),
                parameters=source.get("parameters"),
            )
            if plan.empty:
                return []
            refs = await recorder.execute(plan)
            warnings += plan.warnings
            return refs
        except (SourceError, StoreError) as exc:
            warnings.append(f"{spec.name}: dane ze strony produktu niezapisane — {exc}")
            return []

    async def attach_photos(self, part: Part, photos: list[SourcePhoto]) -> list[str]:
        """Attach the queue shots to the part; the first becomes the thumbnail.

        The store gets only the **address**, not a copy — the photo already
        lies on our disk under that address, and a second copy would mean two
        places to back up and to delete. The first shot is the one taken while
        looking at the thing; the rest are the underside and close-ups.
        """
        if not photos:
            return []
        return await self.store.attach_photos(
            part.id, [(photo.label, photo.url) for photo in photos]
        )

    async def resolve_category(self, name: str) -> tuple[int | None, str]:
        """(id of an existing category, name of a category to create)."""
        name = (name or "").strip()
        if not name:
            return None, ""
        categories = await self.store.list_categories()
        for category in categories:
            if normalize(category.name) == normalize(name):
                return category.id, ""
            if normalize(" → ".join(category.path)) == normalize(name):
                return category.id, ""
        # "Section → Category" (ADR-044) names a category we may already have:
        # without this every approval made one more "Nadajniki RC".
        section_id, own_name = await self.split_section(name)
        if section_id is not None:
            for category in categories:
                own = normalize(own_name)
                if getattr(category, "section_id", None) == section_id and own in (
                    normalize(category.name), normalize(" → ".join(category.path))
                ):
                    return category.id, ""
        return None, name

    async def split_section(self, name: str) -> tuple[int | None, str]:
        """A new category written as "Section → Category" (ADR-044) belongs to
        that section: `(section id, "Category")`. Any other name stays whole
        and lands in the first section, as before."""
        head, sep, tail = name.partition("→")
        if not sep or not tail.strip():
            return None, name
        try:
            sections = await self.store.list_sections()
        except Exception:  # noqa: BLE001 — a store without sections
            return None, name
        for section in sections:
            if normalize(section.name) == normalize(head):
                return section.id, tail.strip()
        return None, name

    # --- plan i wykonanie --------------------------------------------------

    async def plan(
        self,
        specs: list[PartSpec],
        location: str = "",
        photos: list[SourcePhoto] | None = None,
        label: str = "",
    ) -> CommitPlan:
        resolved_location = await self.resolve_location(location)
        existing = await self.store.list_parts()

        frames = list(photos or [])
        planned = []
        for spec in specs:
            part, similar = self.match(spec, existing)
            _, new_category = (
                (None, "") if part else await self.resolve_category(spec.category)
            )
            # Wycinek sprawdzamy niezależnie od tego, czy część jest nowa:
            # błędny numer ujęcia to pomyłka agenta i ma się wydać w planie,
            # a nie schować za tym, że część już istniała.
            for_part = self._photos_for(spec, frames)
            planned.append(
                PlannedPart(
                    spec=spec,
                    existing_part=part,
                    new_category=new_category,
                    similar=similar,
                    # Zdjęcie dokładamy tylko przy nowej części — patrz
                    # `execute()`.
                    photos=[] if part else for_part,
                )
            )
        return CommitPlan(
            location=resolved_location, parts=planned, photos=frames, label=label
        )

    def _photos_for(
        self, spec: PartSpec, frames: list[SourcePhoto]
    ) -> list[SourcePhoto]:
        """Obrazy dla jednej części: całe ujęcia albo sam jej wycinek (#72).

        Bez wycinka zostaje dotychczasowe zachowanie — część dostaje
        wszystkie ujęcia pozycji, bo wszystkie pokazują ją samą (#66).

        Z wycinkiem dostaje **tylko** wycinek. Doklejenie obok niego całego
        kadru wyglądałoby na hojność, a byłoby szkodą: przy pięciu płytkach
        na blacie do każdej z pięciu części trafiłoby to samo zdjęcie
        czterech obcych modułów i nie dałoby się na liście rozpoznać, która
        część jest która.
        """
        if not frames:
            return []
        if spec.crop is None:
            return list(frames)
        if spec.shot > len(frames):
            raise CommitError(
                f"Część {spec.name!r} bierze wycinek z ujęcia {spec.shot}, "
                f"a pozycja ma ich {len(frames)}"
            )
        return [frames[spec.shot - 1].cropped(spec.crop)]

    async def _write_catalogue_fields(self, part: Any, spec: PartSpec, warnings: list[str]) -> None:
        """Package, mounting and datasheet link of a NEW part. The part is
        written already, so a failure is a warning, not an undo."""
        changes = {
            key: value
            for key, value in (
                ("package", spec.package),
                ("mount", spec.mount),
                ("datasheet_url", spec.datasheet_url),
            )
            if value
        }
        if not changes:
            return
        from ..warsztat_edit import update_fields

        try:
            await update_fields(self.store, part.id, changes)
        except Exception as exc:  # noqa: BLE001 — the part is there, the fields are extra
            warnings.append(f"{spec.name}: obudowa/karta katalogowa niezapisane — {exc}")

    async def execute(self, plan: CommitPlan) -> list[str]:
        """Wykonaj plan. Zwróć listę IRI utworzonych/zmienionych zasobów.

        Kolejność ma znaczenie: najpierw kategoria, potem część, na końcu
        stan. Przy błędzie w środku to, co już powstało, zostaje —
        i dlatego IRI wracają na zewnątrz, żeby dało się to cofnąć.
        """
        if plan.undecided:
            names = ", ".join(item.spec.name for item in plan.undecided)
            raise CommitError(
                f"Nierozstrzygnięta deduplikacja: {names}. "
                "Zapytaj użytkownika, czy to ta sama część co podobna w bazie, "
                "i podaj merge_into=<IRI> albo force_new=true. "
                "Zapis na ślepo dołożyłby duplikat albo scalił dwie różne części."
            )

        refs: list[str] = []
        location_id = plan.location.id if plan.location else None

        for item in plan.parts:
            spec = item.spec
            part = item.existing_part

            if part is None:
                category_id, missing = await self.resolve_category(spec.category)
                if missing:
                    section_id, own_name = await self.split_section(missing)
                    category = await self.store.create_category(own_name)
                    if section_id is not None:
                        await self.store.set_category_section(category.id, section_id)
                    category_id = category.id
                    refs.append(category.ref)
                if not category_id:
                    raise CommitError(
                        f"Część {spec.name!r} nie ma kategorii, a magazyn jej wymaga"
                    )
                part = await self.store.create_part(
                    spec.name,
                    category_id,
                    description=spec.description,
                    mpn=spec.mpn,
                    needs_review=spec.needs_review,
                    notes=spec.note,
                )
                refs.append(part.ref)
                item.created = part
                await self._write_catalogue_fields(part, spec, plan.warnings)
                if spec.size_mm:
                    try:
                        refs += await self.store.add_params(
                            part.id,
                            [{"name": SIZE_PARAM, "value": spec.size_mm, "group": "Wymiary"}],
                            source="agent",
                        )
                    except StoreError as exc:
                        plan.warnings.append(f"{spec.name}: wymiary niezapisane — {exc}")

                # Photos go only to a **new** part. On every later commit of
                # the same thing it would add the tenth shot of the same module —
                # the first carries information, the tenth is clutter.
                if item.photos:
                    try:
                        refs += await self.attach_photos(part, item.photos)
                    except StoreError as exc:
                        # The stock is already written and that is what matters;
                        # a missing picture is reported, not a reason to fail.
                        plan.warnings.append(
                            f"{spec.name}: nie udało się podpiąć ujęć — {exc}"
                        )
                if spec.source:
                    refs += await self.record_source(part, spec, bool(item.photos), plan.warnings)
            else:
                if spec.needs_review and not part.needs_review:
                    await self.store.update_part(part.id, {"needs_review": True})
                # A part we already have gets the measured size once.
                if spec.size_mm:
                    try:
                        known = await self.store.get_part(part.id)
                        if not any(p.name == SIZE_PARAM for p in known.params):
                            refs += await self.store.add_params(
                                part.id,
                                [{"name": SIZE_PARAM, "value": spec.size_mm, "group": "Wymiary"}],
                                source="agent",
                            )
                    except StoreError as exc:
                        plan.warnings.append(f"{spec.name}: wymiary niezapisane — {exc}")
                # An existing part WITHOUT a photo gets the shots of this item
                # (measured 2026-11-12: 2N5088 merged into #521 stayed without a
                # photo). A part that has a photo gets no more (ADR-021).
                if item.photos:
                    try:
                        current = await self.store.get_part(part.id, full=False)
                        if current.main_photo is None:
                            refs += await self.attach_photos(part, item.photos)
                    except StoreError as exc:
                        plan.warnings.append(
                            f"{spec.name}: nie udało się podpiąć ujęć — {exc}"
                        )
                # A crop for an existing part stays unused — photos go only
                # with the first commit. Said plainly, because the agent pointed
                # at it and would rightly think it reached the database.
                if spec.crop is not None:
                    plan.warnings.append(
                        f"{spec.name}: część już istnieje, więc wycinek "
                        f"{spec.crop.as_param()} nie został podpięty — "
                        "zdjęcie dostaje tylko nowa część."
                    )

            # No box means no box — the inventory allows stock without one, and
            # that is more honest than the first container at hand (ADR-017).
            if spec.instock_unknown:
                accuracy = Accuracy.APPROX if spec.amount > 0 else Accuracy.PRESENT
            else:
                accuracy = Accuracy.EXACT
            refs.append(
                await self.store.add_stock(
                    part.id,
                    amount=spec.amount,
                    accuracy=accuracy,
                    location_id=location_id,
                    label=plan.label,
                    note=spec.note or "",
                )
            )

        return refs
