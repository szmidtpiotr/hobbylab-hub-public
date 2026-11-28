"""Wskazanie części, o które chodzi — wspólne dla operacji masowych.

Przypisywanie pojemnika i uzupełnianie danych od dostawcy zadają to samo
pytanie: *„która to część?"*. Odpowiedź musi być jedna, bo rozjazd oznaczałby,
że jedno narzędzie bierze `Kondensator 100nF 0805`, a drugie `…1206` — przy
tym samym poleceniu użytkownika.

Zasada nadrzędna: **niejednoznaczność zatrzymuje pracę.** Wybranie pierwszej
pasującej pozycji jest gorsze niż niewybranie żadnej, bo błąd wychodzi dopiero
przy budowie układu.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .naming import normalize, tokens
from .store import Part

# Ilu kandydatów pokazać przy niejednoznaczności. Pełna lista przy „kondensator"
# to osiemdziesiąt linii, po których i tak nikt nie wybiera.
MAX_CANDIDATES = 8


class SelectionError(RuntimeError):
    """Wskazanie części jest niewykonalne — np. nie ma takiej kategorii."""


def name_of(part: Part) -> str:
    return part.name.strip() or "bez nazwy"


def mpn_of(part: Part) -> str:
    return part.mpn.strip()


def category_of(part: Part) -> str:
    return part.category.label.strip() if part.category else ""


@dataclass
class Selection:
    chosen: list[Part] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    ambiguous: list[tuple[str, list[str]]] = field(default_factory=list)


def select_parts(parts: list[Part], wanted: list[str], category: str = "") -> Selection:
    """Wybierz części po nazwie, numerze katalogowym, identyfikatorze albo
    całą kategorię naraz."""
    if category:
        needle = normalize(category)
        chosen = [part for part in parts if normalize(category_of(part)) == needle]
        if not chosen:
            known = sorted({category_of(part) for part in parts if category_of(part)})
            raise SelectionError(
                f"Nie ma kategorii {category!r}. Istniejące: "
                f"{', '.join(known) or 'brak'}."
            )
        return Selection(chosen=chosen)

    selection = Selection()
    for identifier in wanted:
        needle = identifier.strip()
        if not needle:
            continue

        # "#112", "part/112", "parts/112", an old Part-DB address ending in "parts/112", and "112" are all part 112
        # (jobs and the agent's instructions write "#112"; Part-DB's refs "…/parts/112").
        by_id = re.fullmatch(r"#?\s*(?:\S*?/)?parts?/(\d+)|#?\s*(\d+)", needle)
        if by_id:
            number = by_id.group(1) or by_id.group(2)
            hit = [part for part in parts if str(part.id) == number]
            if hit:
                selection.chosen.append(hit[0])
                continue
        exact = [
            part
            for part in parts
            if part.ref.endswith(f"/{needle.lstrip('/')}")
            or str(part.id) == needle
            or normalize(name_of(part)) == normalize(needle)
            or (mpn_of(part) and normalize(mpn_of(part)) == normalize(needle))
        ]
        if len(exact) == 1:
            selection.chosen.append(exact[0])
            continue
        if len(exact) > 1:
            selection.ambiguous.append((needle, [name_of(part) for part in exact]))
            continue

        # Bez trafienia dokładnego szukamy podobnych, ale ich NIE wybieramy:
        # „kondensator 100n" pasuje do dwudziestu pozycji.
        marks = tokens(needle)
        similar = [
            part
            for part in parts
            if (marks and marks & tokens(name_of(part)))
            or normalize(needle) in normalize(name_of(part))
        ]
        if similar:
            selection.ambiguous.append(
                (needle, [name_of(part) for part in similar[:MAX_CANDIDATES]])
            )
        else:
            selection.unknown.append(needle)

    return selection
