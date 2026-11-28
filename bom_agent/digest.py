"""Compact inventory dump for the agent — format from `docs/04-model-danych.md`.

Goal: the whole inventory in a few kB of text, so an agent designing a circuit
has it in context at once instead of asking twenty questions (ADR-016).

Reads go through the inventory interface (`store`). Three decisions make the
dump tell the truth:

1. **A catalogue entry is not what is in the box.** Parts pulled from a
   supplier have no stock entry, so neither an amount nor a box. They go to a
   separate section at the end.
2. **The test is "no stock entry", not "amount 0".** A real part that ran out
   has amount 0 too — and that is a different answer to "do I have it". It
   stays in its category marked `brak`.
3. **Class B from ADR-007** (approximate amount) renders as `~N`. Pretending
   200 resistors were counted piece by piece would be worse than an honest
   estimate.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from .intake.queue import LABEL_RE
from .quantity import UNCOUNTED
from .store import Accuracy, Part, Stock, Store

NO_CATEGORY = "BEZ KATEGORII"
CATALOG_HEADER = "ZNANE, ALE NIE NA STANIE  (wpisy katalogowe — brak lokalizacji)"
# Stan bez pojemnika renderuje się pustą kolumną lokalizacji — nagłówek
# sekcji mówi już, że te rzeczy leżą luzem, a „?" w każdym wierszu byłby
# szumem sugerującym brakującą daną zamiast świadomego stanu (ADR-017).
UNASSIGNED = ""
UNASSIGNED_HEADER = "MAM, ALE BEZ PRZYPISANIA  (leży luzem — do rozłożenia)"
# Tools and instruments (sections whose stock is not for projects, ADR-044):
# listed apart, by name and place — what they can do is `workshop_tools()`.
TOOLS_HEADER = (
    "NARZĘDZIA I PRZYRZĄDY  (nie są stanem do zużycia — co potrafią: workshop_tools())"
)
RECOVERY_ROOT = "Odzysk"
RECOVERY_HEADER = (
    "W PRZEGRÓDKACH ODZYSKU  (czeka na pudełko docelowe — zaplanuj przez plan_placement)"
)

# Kolumna z nazwą dopasowuje się do najdłuższej nazwy w zrzucie, żeby ilości
# stały w jednej linii pionowej. Sufit chroni przed jedną patologiczną nazwą,
# która zepchnęłaby ilości poza czytelną szerokość; nazw nie skracamy, bo to
# po nich człowiek rozpoznaje część.
MIN_NAME_WIDTH = 24
MAX_NAME_WIDTH = 44
AMOUNT_WIDTH = 7


def _plural(count: int, one: str, few: str, many: str) -> str:
    """Polska odmiana liczebnika: 1 wpis, 3 wpisy, 5 wpisów.

    Zrzut czyta zarówno agent, jak i człowiek — „4 wpisów" wygląda na błąd
    w danych, a nie na niedbałość w tekście.
    """
    if count == 1:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many


def _stock_location(entry: Stock) -> str:
    if entry.location is not None and entry.location.known:
        return entry.location.code
    return UNASSIGNED


def _mounted_text(part: Part) -> str:
    """"x4 w: CineLog 35 (#1596)" for the pieces mounted in other things."""
    by_host: dict[str, float] = {}
    for entry in part.mounted_stock:
        by_host[entry.location.code] = by_host.get(entry.location.code, 0) + float(entry.amount or 0)
    return ", ".join(f"x{int(n)} {where}" for where, n in by_host.items())


def _has_any_location(part: Part) -> bool:
    return any(
        entry.location is not None and entry.location.known for entry in part.stock
    )


def _only_in_recovery(part: Part) -> bool:
    """Every placed entry lies in a temporary recovery slot (ADR-027)."""
    placed = [e for e in part.stock if e.location is not None and e.location.known]
    return bool(placed) and all(
        e.location.path and e.location.path[0] == RECOVERY_ROOT for e in placed
    )


def _category_of(part: Part) -> str:
    name = part.category.label if part.category else ""
    return name.strip() or NO_CATEGORY


def _amount(part: Part) -> tuple[str, bool]:
    """Amount as text, and whether it is approximate."""
    # Only free pieces: what is mounted in another thing is not there to take
    # (ADR-044); it shows as a flag on the line instead.
    free = part.free_stock
    approximate = any(entry.accuracy is not Accuracy.EXACT for entry in free)
    # Every entry adds up, estimates included — ADR-007 wants `~200`, not
    # `jest`. Until stage 1 the dump took Part-DB's `total_instock`, which skips
    # estimated lots, so estimates showed as `jest` on live data while the
    # tests (with their own totals) saw `~200`.
    total = int(sum(entry.amount or 0 for entry in free))

    if total == 0 and not approximate:
        return "brak", False
    if approximate:
        # Class B with no estimate ("there are some") is how a sample binder
        # looks. Rendering it as `~0` read exactly the opposite of the truth:
        # like an entry I do not have.
        return (UNCOUNTED if total == 0 else f"~{total}"), True
    return f"x{total}", False


def _flags(part: Part) -> list[str]:
    flags = []
    if any(entry.low for entry in part.stock):
        flags.append("[kończy się]")
    if part.needs_review:
        flags.append("[do-sprawdzenia]")
    if part.mounted_stock:
        flags.append(f"[zamontowane, nie wolne: {_mounted_text(part)}]")
    if part.holds:
        flags.append(f"[w środku {part.holds} poz. — part_details(#{part.id})]")
    return flags


def _name_of(part: Part) -> str:
    return part.name.strip() or "bez nazwy"


def _name_width(parts: Iterable[Part]) -> int:
    longest = max((len(_name_of(part)) for part in parts), default=0)
    return max(MIN_NAME_WIDTH, min(longest, MAX_NAME_WIDTH))


def _line(part: Part, width: int) -> str:
    amount, _ = _amount(part)
    # Boxes of the free pieces; where the mounted ones sit is in the flag.
    locations = ", ".join(
        dict.fromkeys(_stock_location(e) for e in (part.free_stock or part.stock))
    )
    # Bag number ("P412") — the user names the thing in hand by it, and the
    # agent has to point at it by it.
    labels = ",".join(part.labels)
    cells = [
        f"  {_name_of(part):<{width}}",
        f"{amount:<{AMOUNT_WIDTH}}",
        locations,
        labels,
    ]
    return " ".join(cell for cell in cells if cell.strip()).rstrip()


def _normalized(text: str) -> str:
    """Name in a comparable form: no `[LCSC]`, no spaces."""
    text = text.lower()
    if "[" in text:
        text = text.split("[", 1)[0]
    return "".join(char for char in text if char.isalnum())


def _keys(part: Part) -> set[str]:
    keys = {_normalized(_name_of(part))}
    if part.mpn.strip():
        keys.add(_normalized(part.mpn.strip()))
    return keys


def _stock_twin(part: Part, in_stock: Iterable[Part]) -> str | None:
    """Find a stocked part that looks like the same thing.

    Without it the catalogue entry "BME280 [LCSC]" looks like something I do
    not have, while three pieces sit in box A2 named "BME280".
    """
    keys = _keys(part) - {""}
    for candidate in in_stock:
        if keys & _keys(candidate):
            return _name_of(candidate)
    return None


def _catalog_line(part: Part, width: int, twin: str | None) -> str:
    line = f"  {_name_of(part):<{width}} {part.mpn.strip()}".rstrip()
    if twin:
        line += f"   <- to samo co: {twin} (na stanie)"
    return line


def _matches_scope(part: Part, scope: str) -> bool:
    # "P412" is a bag number — exact match, no substrings ("P41" is another).
    if LABEL_RE.match(scope.strip()):
        return scope.strip().upper() in part.labels
    haystack = [part.name, part.description, _category_of(part)]
    haystack += [_stock_location(entry) for entry in part.stock]
    return any(scope in value.lower() for value in haystack)


def build_digest(
    parts: Iterable[Part],
    *,
    now: datetime | None = None,
    scope: str | None = None,
) -> str:
    """Build the text dump from parts.

    Pure function — data in, text out. Fetching is `inventory_digest()`'s job,
    so the format can be tested without a network.
    """
    parts = list(parts)
    if scope:
        needle = scope.strip().lower()
        parts = [part for part in parts if _matches_scope(part, needle)]

    # Tools are not stock a project takes from: their own list at the end.
    tools = [part for part in parts if not part.for_projects]
    parts = [part for part in parts if part.for_projects]

    with_stock = [part for part in parts if part.has_stock]
    catalog = [part for part in parts if not part.has_stock]
    # A part with stock but no box is a different answer than a catalogue
    # entry: I have it, I just don't know where yet (ADR-017). It gets its own
    # section — the work list for a sorting session.
    in_stock = [part for part in with_stock if _has_any_location(part)]
    unassigned = [part for part in with_stock if not _has_any_location(part)]
    # Pieces desoldered from boards wait in numbered slots for their real box:
    # a work list like the loose ones, with the part number the plan needs.
    recovering = [part for part in in_stock if _only_in_recovery(part)]
    in_stock = [part for part in in_stock if not _only_in_recovery(part)]

    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    header = f"=== MAGAZYN — stan na {stamp} ==="
    if scope:
        header += f"\n(zakres: {scope})"

    lines = [header, ""]
    width = _name_width(parts)

    by_category: dict[str, list[Part]] = {}
    for part in in_stock:
        by_category.setdefault(_category_of(part), []).append(part)

    for category in sorted(by_category, key=str.casefold):
        lines.append(category.upper())
        for part in sorted(by_category[category], key=lambda p: p.name.casefold()):
            line = _line(part, width)
            flags = _flags(part)
            lines.append(f"{line} {' '.join(flags)}".rstrip() if flags else line)
        lines.append("")

    if unassigned:
        lines.append(UNASSIGNED_HEADER)
        for part in sorted(unassigned, key=lambda p: p.name.casefold()):
            line = _line(part, width)
            flags = _flags(part)
            lines.append(f"{line} {' '.join(flags)}".rstrip() if flags else line)
        lines.append("")

    if recovering:
        lines.append(RECOVERY_HEADER)
        for part in sorted(recovering, key=lambda p: p.name.casefold()):
            lines.append(f"{_line(part, width)}  #{part.id}")
        lines.append("")

    if catalog:
        lines.append(CATALOG_HEADER)
        for part in sorted(catalog, key=lambda p: p.name.casefold()):
            twin = _stock_twin(part, in_stock + unassigned + recovering)
            lines.append(_catalog_line(part, width, twin))
        lines.append("")

    if tools:
        lines.append(TOOLS_HEADER)
        for part in sorted(tools, key=lambda p: p.name.casefold()):
            where = ", ".join(
                dict.fromkeys(_stock_location(e) for e in part.stock if _stock_location(e))
            )
            lines.append(f"  {_name_of(part)}  #{part.id}{f'  {where}' if where else ''}".rstrip())
        lines.append("")

    locations = {
        _stock_location(entry) for part in in_stock for entry in part.stock if not entry.mounted
    }
    approximate = sum(1 for part in with_stock if _amount(part)[1])
    empty = sum(1 for part in with_stock if _amount(part)[0] == "brak")

    total = "RAZEM: {stock} {stock_word} na stanie w {loc} {loc_word}".format(
        stock=len(in_stock),
        stock_word=_plural(len(in_stock), "pozycja", "pozycje", "pozycji"),
        loc=len(locations),
        loc_word=_plural(
            len(locations), "lokalizacji", "lokalizacjach", "lokalizacjach"
        ),
    )
    if unassigned:
        total += ", {n} {word} bez przypisanego pojemnika".format(
            n=len(unassigned),
            word=_plural(len(unassigned), "pozycja", "pozycje", "pozycji"),
        )
    if recovering:
        total += ", {n} w przegródkach odzysku".format(n=len(recovering))
    if catalog:
        total += ", {cat} {cat_word} bez stanu".format(
            cat=len(catalog),
            cat_word=_plural(
                len(catalog),
                "wpis katalogowy",
                "wpisy katalogowe",
                "wpisów katalogowych",
            ),
        )
    summary = [f"{total}."]
    if approximate:
        summary.append(
            f"Ilości z `~` ({approximate} poz.) są przybliżone — klasa B "
            "wg ADR-007, liczona kubełkowo, nie co do sztuki. "
            f"`{UNCOUNTED}` znaczy: mam, ale nawet kubełka nie oszacowałem."
        )
    if empty:
        summary.append(
            f"`brak` ({empty} poz.) oznacza część, która JEST w magazynie, "
            "ale skończyła się — inaczej niż wpis katalogowy."
        )
    if unassigned:
        summary.append(
            f"Sekcja bez przypisania ({len(unassigned)} poz.) to lista robocza "
            "na sesję sortowania — te rzeczy masz, ale nie mają jeszcze pudła."
        )
    if not with_stock and not catalog:
        summary = ["Magazyn pusty albo zakres nic nie objął."]

    lines.extend(summary)
    return "\n".join(lines).rstrip() + "\n"


async def box_legend(store: Store) -> str:
    """What the letters of the box codes mean, with their sizes ("M = small box
    3×5, compartments 30×30 mm") — the planner needs it to judge what fits.
    '' when no legend is set."""
    from .inventory_admin import settings as admin_settings

    try:
        codes = (await admin_settings(store))["box_codes"]
    except Exception:  # noqa: BLE001 — a store without hub settings (Part-DB)
        return ""
    if not codes:
        return ""
    lines = [
        f"  {c['code']} = {c['text']}" + (" — pojemnik na torebki, szuka się po #" if c.get("bags") else "")
        for c in codes
    ]
    return "OZNACZENIA PUDEŁEK (litera kodu → rodzaj i rozmiar)\n" + "\n".join(lines)


async def inventory_digest(store: Store, scope: str | None = None) -> str:
    """Read the inventory and build the dump. One listing call: stock and
    boxes come with the parts, no per-part questions (docs/05-mcp-tools.md).
    The whole dump starts with the box legend (sizes for planning)."""
    text = build_digest(await store.list_parts(), scope=scope)
    if scope:
        return text
    legend = await box_legend(store)
    return f"{legend}\n\n{text}" if legend else text
