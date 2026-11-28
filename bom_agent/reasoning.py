"""`check_bom` — zestawienie listy części projektu ze stanem magazynu (#39).

Pytanie, na które odpowiada: *„co z tej listy mam, czego brakuje i ile
trzeba dokupić"*. Wejściem jest lista pozycji w kształcie eksportu KiCada
(`value`, `footprint`, `qty`), a tamtejsze nazewnictwo nie przypomina
naszego: KiCad mówi `10k` + `R_0805`, Part-DB `Rezystor 10kΩ 1/4W 1% THT`.
Stąd dwie drogi dopasowania:

1. **Rezystory i kondensatory — po wartości i obudowie**, nie po nazwie.
   `4k7`, `4.7k`, `4,7 kΩ` i `4700` to ta sama wartość; porównanie tekstu
   by jej nie znalazło, a porównanie liczby tak.
2. **Reszta — po oznaczeniu.** `LM358` w liście pasuje do `LM358N`
   w magazynie (sam dopisek literowy to wariant obudowy albo grupy
   wzmocnienia), ale `AMS1117` NIE pasuje wprost do `AMS1117-3.3` —
   dopisek z cyfrą zmienia parametr, więc to tylko kandydat.

**Zamiennika kod nie ocenia.** Czy BC547C zastąpi BC547B w tym układzie,
czy kondensator THT wejdzie w miejsce 0805 — to wymaga wiedzy o układzie,
której tu nie ma (ADR-016, punkt 3). Takie pozycje dostają status
`do-oceny` z listą kandydatów, a decyzję podejmuje agent i uzasadnia ją
użytkownikowi. Kod, który sam ogłaszałby „zamiennik", zgadywałby.

Moduł jest czysty: bierze części Part-DB i listę, oddaje raport. Pobieranie
robi `check_bom()` na dole, przez interfejs magazynu (`store`).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from .naming import normalize, strip_vendor_tags
from .quantity import UNCOUNTED
from .store import Accuracy, Part, Store

JsonDict = Mapping[str, Any]

# Kolejność statusów w raporcie: najpierw to, co wymaga działania.
STATUS_ORDER = ("brak", "mam-częściowo", "do-oceny", "mam")

# Ilu kandydatów pokazać przy pozycji do oceny. Więcej to szum: przy
# „100nF" bez obudowy pasowałby każdy kondensator tej wartości.
MAX_CANDIDATES = 5

# Dopisek literowy, który nadal oznacza tę samą część: `LM358` → `LM358N`,
# `BC547` → `BC547B`, `LM317` → `LM317T`. Dłuższy to już inna rodzina.
MAX_LETTER_SUFFIX = 3

SI_PREFIX = {
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "µ": 1e-6,
    "μ": 1e-6,
    "m": 1e-3,
    "": 1.0,
    "r": 1.0,
    "k": 1e3,
    "M": 1e6,
}

SMD_CODES = ("0201", "0402", "0603", "0805", "1206", "1210", "2010", "2512")
THT_MARKERS = re.compile(
    r"\b(tht|axial|radial|dip-?\d*|pdip|to-?92|to-?220|to-?3p?|do-?41|do-?35|"
    r"do-?15|do-?201|sip-?\d*)\b",
    re.IGNORECASE,
)
SMD_MARKERS = re.compile(
    r"\b(smd|sot-?\d+|soic-?\d*|so-?\d+|sop-?\d*|ssop-?\d*|tssop-?\d*|msop-?\d*|"
    r"qfn-?\d*|lqfp-?\d*|tqfp-?\d*|qfp-?\d*|to-?252|to-?263|d-?pak|sod-?\d+|"
    r"sma|smb|smc)\b",
    re.IGNORECASE,
)

# Wartość w nazwie części z magazynu: „10kΩ", „100 nF", „4.7µF", „270 Ω".
PART_VALUE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*([pnuµμmkM]?)\s*(Ω|ohm|F)\b", re.IGNORECASE
)
# Wartość w liście BOM: „10k", „4k7", „4R7", „100n", „0.1uF", „4,7 kΩ", „100".
BOM_VALUE = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*([pnuµμmkKMR]?)(\d*)\s*(Ω|ohms?|F)?\s*$",
    re.IGNORECASE,
)


@dataclass
class BomItem:
    """Pozycja listy po normalizacji. `qty` jest zawsze liczbą sztuk."""

    value: str
    qty: int
    refs: list[str] = field(default_factory=list)
    footprint: str = ""
    mpn: str = ""


@dataclass
class Candidate:
    part: Part
    reason: str


@dataclass
class ItemResult:
    item: BomItem
    status: str
    matches: list[Part] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    have: float = 0.0
    approximate: bool = False
    missing: int = 0
    notes: list[str] = field(default_factory=list)


class BomInputError(ValueError):
    """Lista BOM nie da się odczytać — np. pozycja bez wartości."""


# --- Wejście -----------------------------------------------------------------


def _refs_of(raw: Any) -> list[str]:
    if isinstance(raw, list | tuple):
        return [str(r).strip() for r in raw if str(r).strip()]
    return [r.strip() for r in re.split(r"[,\s;]+", str(raw or "")) if r.strip()]


def parse_items(raw_items: Iterable[Mapping[str, Any]]) -> list[BomItem]:
    """Lista z agenta → pozycje. Identyczne pozycje są scalane.

    Scalanie nie jest kosmetyką: dwa wiersze `10k 0805` po 2 i po 3 sztuki
    ciągną z **tego samego** stanu. Sprawdzone osobno dałyby dwa razy „mam",
    choć w kuwecie leżą cztery sztuki na pięć potrzebnych.
    """
    merged: dict[tuple[str, str, str], BomItem] = {}
    for index, raw in enumerate(raw_items, start=1):
        value = str(raw.get("value") or raw.get("name") or "").strip()
        mpn = str(raw.get("mpn") or "").strip()
        if not value and not mpn:
            raise BomInputError(
                f"Pozycja {index} nie ma ani `value`, ani `mpn` — nie wiadomo, "
                "czego szukać."
            )
        refs = _refs_of(raw.get("ref") or raw.get("refs") or "")
        qty_raw = raw.get("qty", raw.get("quantity"))
        if qty_raw in (None, ""):
            qty = len(refs) or 1
        else:
            try:
                qty = int(math.ceil(float(qty_raw)))
            except (TypeError, ValueError) as exc:
                raise BomInputError(
                    f"Pozycja {index} ({value or mpn}): ilość {qty_raw!r} "
                    "nie jest liczbą."
                ) from exc
        if qty <= 0:
            raise BomInputError(
                f"Pozycja {index} ({value or mpn}): ilość musi być > 0."
            )
        footprint = str(raw.get("footprint") or "").strip()

        key = (normalize(value), normalize(mpn), _package_of(footprint) or "")
        if key in merged:
            merged[key].qty += qty
            merged[key].refs.extend(refs)
        else:
            merged[key] = BomItem(
                value=value or mpn, qty=qty, refs=refs, footprint=footprint, mpn=mpn
            )
    return list(merged.values())


# --- Obudowa i wartość -------------------------------------------------------


def _package_of(text: str) -> str | None:
    """Obudowa sprowadzona do porównywalnej klasy.

    Dla elementów SMD liczy się kod rozmiaru (`0805` ≠ `1206`, nie wlutujesz
    jednego w pady drugiego). Poza nimi wystarcza podział THT / SMD — na
    dokładniejszy nie ma danych: nazwy w magazynie podają obudowę rzadko
    i niekonsekwentnie.
    """
    if not text:
        return None
    # Footprinty KiCada sklejają człony podkreślnikiem („Capacitor_THT:…"),
    # a podkreślnik to dla wyrażeń regularnych litera — granica słowa znika.
    text = text.replace("_", " ").replace(":", " ")
    for code in SMD_CODES:
        if re.search(rf"(?<!\d){code}(?!\d)", text):
            return code
    if THT_MARKERS.search(text):
        return "THT"
    if SMD_MARKERS.search(text):
        return "SMD"
    return None


def _packages_compatible(wanted: str | None, have: str | None) -> bool:
    if wanted is None or have is None:
        return True
    if wanted == have:
        return True
    # Kod rozmiaru to szczególny przypadek SMD — „SMD" w nazwie części nie
    # mówi, który rozmiar, więc go nie wyklucza.
    smd = set(SMD_CODES) | {"SMD"}
    return {wanted, have} <= smd and "SMD" in {wanted, have}


def _passive_kind_of_part(part: Part) -> str | None:
    """`R` / `C` dla rezystora i kondensatora z magazynu, inaczej `None`.

    Po pierwszym słowie nazwy, bo kategorie bywają puste, a `Fotorezystor`
    czy `Zestaw rezystorów` to nie są rezystory o jednej wartości.
    """
    first = part.name.strip().split(" ", 1)[0].lower()
    if first == "rezystor":
        return "R"
    if first == "kondensator":
        return "C"
    return None


def _to_number(digits: str, prefix: str, tail: str = "") -> float:
    number = float(digits.replace(",", "."))
    if tail:
        # Zapis z prefiksem w miejscu przecinka: 4k7 = 4.7k, 4R7 = 4.7.
        number = float(f"{digits.replace(',', '.')}.{tail}")
    # Wielkość litery ma znaczenie tylko przy M (mega) i m (mili);
    # `100N`, `4K7`, `4R7` to w praktyce zapisy tego samego co małymi.
    if prefix in ("P", "N", "U", "K", "R"):
        prefix = prefix.lower()
    return number * SI_PREFIX[prefix]


def _part_value(part: Part) -> float | None:
    match = PART_VALUE.search(part.name)
    if not match:
        return None
    digits, prefix, _unit = match.groups()
    return _to_number(digits, prefix)


def _item_passive(item: BomItem) -> tuple[str, float] | None:
    """Rodzaj (`R`/`C`) i wartość pozycji listy, jeśli to element bierny.

    Rodzaj bierzemy z jednostki, a gdy jej nie ma — z oznaczenia na
    schemacie (`R1`, `C3`). Bez jednego i drugiego `100` mogłoby być
    i rezystorem, i kondensatorem, więc pozycja idzie drogą ogólną.
    """
    match = BOM_VALUE.match(item.value)
    if not match:
        return None
    digits, prefix, tail, unit = match.groups()
    unit = (unit or "").lower()
    if tail and not prefix:
        return None

    kind = None
    if unit == "f":
        kind = "C"
    elif unit.startswith("oh") or unit == "ω":
        kind = "R"
    else:
        letters = {
            re.match(r"[A-Za-z]+", ref).group(0).upper()
            for ref in item.refs
            if re.match(r"[A-Za-z]+", ref)
        }
        if letters == {"R"}:
            kind = "R"
        elif letters == {"C"}:
            kind = "C"
        elif prefix in ("p", "n", "u", "U", "µ", "μ") and not letters:
            kind = "C"
        elif prefix in ("k", "K", "M", "R") and not letters:
            kind = "R"
    if kind is None:
        return None
    if kind == "C" and prefix in ("k", "K", "R"):
        return None
    if kind == "R" and prefix in ("p", "n", "u", "U", "µ", "μ"):
        return None
    return kind, _to_number(digits, prefix, tail)


def _same_value(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-15)


# --- Oznaczenia (części aktywne, moduły) -------------------------------------


def _chunks(part: Part) -> set[str]:
    return set(_chunks_of(part.name, part.mpn.strip()))


@lru_cache(maxsize=16384)
def _chunks_of(name: str, mpn: str) -> frozenset[str]:
    """Człony nazwy i numeru katalogowego, porównywalne z oznaczeniem z listy.

    Dzielimy po spacjach, nawiasach i przecinkach, ale **nie po myślniku**:
    `ESP32-C3` ma zostać jednym członem `esp32c3`. Podział po myślniku
    zrobiłby z niego `esp32`, które pasowałoby do pozycji „ESP32" — a to
    inny układ.
    """
    text = strip_vendor_tags(name)
    # Ukośnik dzieli człony („LM358/LM2904"), ale bywa też częścią numeru
    # katalogowego („MCP23S17-E/SP") — bierzemy obie wersje.
    raw = re.split(r"[\s()\[\],;/]+", text) + re.split(r"[\s()\[\],;]+", text)
    if mpn:
        raw.append(mpn)
    return frozenset(normalize(chunk) for chunk in raw if normalize(chunk))


def _designator_match(needle: str, chunk: str) -> str | None:
    """`"exact"`, `"variant"` albo `None` dla pary oznaczenie / człon nazwy."""
    if not needle or not chunk:
        return None
    if needle == chunk:
        return "exact"
    if chunk.startswith(needle):
        suffix = chunk[len(needle) :]
        if suffix.isalpha() and len(suffix) <= MAX_LETTER_SUFFIX:
            return "variant"
    return None


def _stem(chunk: str) -> str:
    """Oznaczenie bez końcowych liter: `bc547b` → `bc547`, `lm358n` → `lm358`.

    Dzięki temu `BC547C` z listy widzi `BC547B` z magazynu jako kandydata
    (ta sama rodzina, inna grupa wzmocnienia) — ale tylko jako kandydata.
    """
    return chunk.rstrip("abcdefghijklmnopqrstuvwxyz")


def _looks_like_designator(text: str) -> bool:
    """`LM358`, `BC547`, `NE555` — litery i cyfry. `LED` czy `buzzer` nie."""
    return any(c.isdigit() for c in text) and any(c.isalpha() for c in text)


# --- Stan --------------------------------------------------------------------


def _has_lots(part: Part) -> bool:
    return part.has_stock


def _stock(part: Part) -> tuple[float, bool]:
    """(amount, approximate). The amount counts only entries counted piece by
    piece — the total `check_bom` has always used (estimates show as `jest`)."""
    # Pieces mounted in another thing are not free to take (ADR-044).
    free = part.free_stock
    approximate = any(e.accuracy is not Accuracy.EXACT for e in free)
    total = sum(e.amount or 0 for e in free if e.accuracy is Accuracy.EXACT)
    return float(total or 0), approximate


def _mounted(part: Part) -> str:
    """"zamontowane: x4 w: CineLog 35 (#1596)" — what there is, but not free."""
    by_host: dict[str, float] = {}
    for e in part.mounted_stock:
        by_host[e.location.code] = by_host.get(e.location.code, 0) + float(e.amount or 0)
    if not by_host:
        return ""
    return "zamontowane, nie wolne: " + ", ".join(
        f"x{int(n)} {where}" for where, n in by_host.items()
    )


def _amount_text(part: Part) -> str:
    if not _has_lots(part):
        return "wpis katalogowy"
    total, approximate = _stock(part)
    if approximate:
        return UNCOUNTED if total == 0 else f"~{int(total)}"
    return "brak" if total == 0 else f"x{int(total)}"


def _where(part: Part) -> str:
    places = [
        e.location.code
        if e.location is not None and e.location.known
        else "bez pojemnika"
        for e in (part.free_stock or part.stock)
    ]
    return ", ".join(dict.fromkeys(places))


# --- Dopasowanie -------------------------------------------------------------


def _match_passive(
    item: BomItem, kind: str, value: float, parts: list[Part]
) -> tuple[list[Part], list[Candidate]]:
    wanted_pkg = _package_of(item.footprint)
    matches: list[Part] = []
    candidates: list[Candidate] = []
    for part in parts:
        if _passive_kind_of_part(part) != kind:
            continue
        part_value = _part_value(part)
        if part_value is None or not _same_value(part_value, value):
            continue
        have_pkg = _package_of(part.name)
        if _packages_compatible(wanted_pkg, have_pkg):
            matches.append(part)
        else:
            candidates.append(
                Candidate(
                    part,
                    f"ta sama wartość, inna obudowa ({have_pkg} zamiast {wanted_pkg})",
                )
            )
    return matches, candidates


def _match_designator(
    item: BomItem, parts: list[Part]
) -> tuple[list[Part], list[Candidate], list[str]]:
    needles = {normalize(item.value), normalize(item.mpn)} - {""}
    wanted_pkg = _package_of(item.footprint)
    matches: list[Part] = []
    candidates: list[Candidate] = []
    notes: list[str] = []

    for part in parts:
        name_norm = normalize(part.name)
        chunks = _chunks(part)
        verdict = None
        if name_norm in needles:
            verdict = "exact"
        else:
            for needle in needles:
                if not _looks_like_designator(needle):
                    continue
                for chunk in chunks:
                    found = _designator_match(needle, chunk)
                    if found == "exact" or (found and verdict is None):
                        verdict = found
                if verdict == "exact":
                    break

        if verdict:
            have_pkg = _package_of(part.name)
            if not _packages_compatible(wanted_pkg, have_pkg):
                candidates.append(
                    Candidate(
                        part,
                        "to samo oznaczenie, inna obudowa "
                        f"({have_pkg} zamiast {wanted_pkg})",
                    )
                )
                continue
            matches.append(part)
            if verdict == "variant":
                notes.append(f"wariant z dopiskiem: {part.name}")
            continue

        # Podobne, ale nie to samo: AMS1117 ↔ AMS1117-3.3, BC547C ↔ BC547B,
        # ESP32 ↔ ESP32-C3. Pokazujemy, nie wybieramy.
        for needle in needles:
            if len(needle) < 4:
                continue
            if needle in name_norm or any(
                chunk.startswith(needle)
                or (len(_stem(chunk)) >= 4 and needle.startswith(_stem(chunk)))
                for chunk in chunks
                if _looks_like_designator(chunk)
            ):
                candidates.append(Candidate(part, "podobne oznaczenie"))
                break
    return matches, candidates, notes


def _rank(candidates: list[Candidate]) -> list[Candidate]:
    """Najpierw kandydaci, którzy fizycznie leżą w magazynie."""
    unique: dict[int, Candidate] = {}
    for candidate in candidates:
        unique.setdefault(id(candidate.part), candidate)
    ranked = sorted(
        unique.values(),
        key=lambda c: (not _has_lots(c.part), c.part.name.casefold()),
    )
    return ranked[:MAX_CANDIDATES]


def check_item(item: BomItem, parts: list[Part]) -> ItemResult:
    # Tools and instruments are not stock a project takes from (ADR-044).
    parts = [part for part in parts if part.for_projects]
    passive = _item_passive(item) if not item.mpn else None
    notes: list[str] = []
    if passive:
        kind, value = passive
        matches, candidates = _match_passive(item, kind, value, parts)
    else:
        matches, candidates, notes = _match_designator(item, parts)

    in_stock = [part for part in matches if _has_lots(part)]
    catalog_only = [part for part in matches if not _has_lots(part)]
    result = ItemResult(item=item, status="brak", matches=in_stock, notes=notes)
    if not item.footprint and passive:
        result.notes.append("lista nie podaje obudowy — sprawdź, czy pasuje")

    total = 0.0
    approximate = False
    uncounted: list[Part] = []
    for part in in_stock:
        amount, approx = _stock(part)
        total += amount
        if approx:
            approximate = True
            if amount == 0:
                uncounted.append(part)
        if part.needs_review:
            result.notes.append(f"rozpoznanie niepewne [do-sprawdzenia]: {part.name}")
        if part.mounted_stock:
            # There, but in use: the person decides whether to take it out.
            result.notes.append(f"{part.name} — {_mounted(part)}")
    result.have = total
    result.approximate = approximate

    if in_stock and total >= item.qty:
        result.status = "mam"
        if approximate:
            result.notes.append("ilość przybliżona (klasa B)")
    elif uncounted and total == 0:
        # Same pozycje „jest, nie liczone" — nie ma z czego policzyć braku,
        # a uznanie ich za brak kazałoby kupować rzeczy leżące w kuwecie.
        result.status = "mam"
        result.notes.append("ilość nieliczona — sprawdź, czy starczy")
    elif in_stock and (total > 0 or uncounted):
        # Policzonego jest za mało. Pozycje nieliczone mogą brak pokryć,
        # ale tego nie wiemy — lista zakupów woli nadmiar niż stół bez części.
        result.status = "mam-częściowo"
        result.missing = item.qty - int(total)
        if uncounted:
            result.notes.append(
                f"policzone {int(total)} z {item.qty}; resztę mogą pokryć "
                "pozycje nieliczone — sprawdź przed zakupem"
            )
        elif approximate:
            result.notes.append("ilość przybliżona (klasa B) — brak może być mniejszy")
    else:
        result.status = "do-oceny" if candidates else "brak"
        result.missing = item.qty
        if candidates:
            result.candidates = _rank(candidates)
        if any(part.mounted_stock for part in in_stock):
            result.notes.append(
                "wolnych sztuk nie ma — wszystkie siedzą w innej rzeczy; "
                "wyjmij albo kup"
            )
        elif in_stock:
            result.notes.append("część jest w magazynie, ale się skończyła")
        elif catalog_only:
            result.notes.append(
                "baza zna ją tylko jako wpis katalogowy — w kartonie jej nie ma"
            )

    if result.status in ("mam-częściowo",) and candidates:
        result.candidates = _rank(candidates)
    return result


# --- Raport ------------------------------------------------------------------


def _label(item: BomItem) -> str:
    label = item.value
    if item.mpn and normalize(item.mpn) != normalize(item.value):
        label += f" [{item.mpn}]"
    if item.footprint:
        label += f" ({item.footprint})"
    refs = ",".join(item.refs)
    head = f"{refs}: " if refs else ""
    return f"{head}{label} ×{item.qty}"


def _part_line(part: Part) -> str:
    where = _where(part)
    tail = f", {where}" if where else ""
    return f"{part.name} — {_amount_text(part)}{tail}"


def render_report(results: list[ItemResult]) -> str:
    lines = ["=== CHECK BOM ===", ""]
    by_status: dict[str, list[ItemResult]] = {status: [] for status in STATUS_ORDER}
    for result in results:
        by_status[result.status].append(result)

    headers = {
        "brak": "BRAK — do kupienia",
        "mam-częściowo": "MAM CZĘŚCIOWO — za mało sztuk",
        "do-oceny": (
            "DO OCENY — dokładnej części nie ma, są podobne (zamiennik ocenia agent)"
        ),
        "mam": "MAM",
    }
    for status in STATUS_ORDER:
        group = by_status[status]
        if not group:
            continue
        lines.append(headers[status])
        for result in group:
            line = f"  {_label(result.item)}"
            if status == "mam-częściowo":
                line += f" — brakuje {result.missing}"
            lines.append(line)
            for part in result.matches:
                lines.append(f"      ma: {_part_line(part)}")
            for candidate in result.candidates:
                lines.append(
                    f"      ?   {_part_line(candidate.part)}  ({candidate.reason})"
                )
            for note in result.notes:
                lines.append(f"      ! {note}")
        lines.append("")

    to_buy = [r for r in results if r.status in ("brak", "mam-częściowo")]
    to_judge = by_status["do-oceny"]
    counted = {status: len(group) for status, group in by_status.items()}
    lines.append(
        "RAZEM: {n} poz. — mam {mam}, częściowo {cz}, "
        "do oceny {ocena}, brak {brak}.".format(
            n=len(results),
            mam=counted["mam"],
            cz=counted["mam-częściowo"],
            ocena=counted["do-oceny"],
            brak=counted["brak"],
        )
    )
    if to_buy:
        lines.append("LISTA ZAKUPÓW (pewna):")
        for result in to_buy:
            lines.append(
                f"  - {result.item.value}"
                + (f" ({result.item.footprint})" if result.item.footprint else "")
                + f" ×{result.missing}"
            )
    if to_judge:
        lines.append(
            f"Pozycje do oceny ({len(to_judge)}): rozstrzygnij, czy kandydat to "
            "zamiennik, i powiedz użytkownikowi dlaczego — inaczej dopisz je "
            "do zakupów."
        )
    return "\n".join(lines).rstrip() + "\n"


def build_report(
    parts: Iterable[JsonDict], raw_items: Iterable[Mapping[str, Any]]
) -> str:
    items = parse_items(raw_items)
    if not items:
        raise BomInputError("Lista BOM jest pusta.")
    parts = list(parts)
    return render_report([check_item(item, parts) for item in items])


async def check_bom(store: Store, items: list[Mapping[str, Any]]) -> str:
    """Pobierz części z Part-DB (jedno zapytanie, cache klienta) i sprawdź listę."""
    parts = await store.list_parts()
    return build_report(parts, items)
