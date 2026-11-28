"""The GitHub issue made from a "note about this screen" (plan 2026-11, P2.7).

The person (or the chat model, with the person's confirmation) says one
sentence about a hub screen. The hub turns it into an issue whose body also
says WHERE the person was: the route, what was open, which buttons were on the
screen, the hub's version and window size. A screenshot cannot be taken
dependably and the issues API takes no image upload, so this description
replaces it.

Everything that comes from the browser (the context object) or from the model
is DATA: lengths are clipped, control characters removed, and Markdown / HTML
that could inject content or notify somebody is neutralised — `<` `>` `&`
become entities, `[` `]` are escaped (no links, no images), `@name` gets a
zero-width space so nobody is mentioned, and short values go inside code
spans, where Markdown does nothing. The text of the issue is Polish.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

SENTENCE_MAX = 2000
TITLE_BIT = 70
BUTTON_MAX = 60
BUTTONS_MAX = 40
ZWSP = "​"

# C0/C1 controls (newline and tab are handled separately), zero-width and
# bidirectional-override characters: never part of a sentence or a label.
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f​-‏‪-‮⁦-⁩﻿]")
_TOKEN = re.compile(r"^[A-Za-z0-9_.-]{1,24}$")


def strip_controls(text: Any) -> str:
    return _CONTROL.sub("", str(text if text is not None else ""))


def one_line(text: Any, limit: int) -> str:
    """One line of at most `limit` characters (cut with an ellipsis)."""
    out = " ".join(strip_controls(text).split())
    return out if len(out) <= limit else out[: limit - 1].rstrip() + "…"


def sentence_text(text: Any) -> str:
    """The person's words: controls out, line breaks kept (at most 2000 characters)."""
    raw = strip_controls(str(text if text is not None else "").replace("\r\n", "\n").replace("\r", "\n"))
    raw = "\n".join(" ".join(line.split()) for line in raw.split("\n")).strip()
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw if len(raw) <= SENTENCE_MAX else raw[: SENTENCE_MAX - 1].rstrip() + "…"


def escape(text: str) -> str:
    """Markdown/HTML of a free text made harmless: no tags, no links or images,
    no mentions."""
    out = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = out.replace("[", "\\[").replace("]", "\\]")
    return re.sub(r"@(?=\w)", "@" + ZWSP, out)


def quote(text: str) -> str:
    """A blockquote: every line is quoted, so nothing in it can start a section."""
    return "\n".join("> " + escape(line) if line else ">" for line in text.split("\n"))


def code(value: Any, limit: int = 120) -> str:
    """A short value as an inline code span (Markdown does nothing inside)."""
    # No backtick can close the span, and no angle bracket stays: ‹ › look alike but are not markup.
    text = one_line(value, limit).replace("`", "'").replace("<", "‹").replace(">", "›")
    return f"`{text}`" if text and text != "—" else "—"


def title_for(sentence: str) -> str:
    bit = one_line(sentence, TITLE_BIT)
    return "Uwaga do ekranu: " + re.sub(r"@(?=\w)", "@" + ZWSP, bit)


def _token(value: Any) -> str:
    text = str(value or "").strip()
    return text if _TOKEN.match(text) else ""


def _number(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = int(value)
    return number if 0 < number <= 20000 else None


def buttons_of(raw: dict[str, Any]) -> list[str]:
    items = raw.get("buttons")
    if not isinstance(items, list):
        return []
    out: list[str] = []
    for item in items:
        if isinstance(item, str):
            label = one_line(item, BUTTON_MAX)
            if label:
                out.append(label)
        if len(out) >= BUTTONS_MAX:
            break
    return out


def version_of(raw: dict[str, Any]) -> str:
    version = _token(raw.get("version"))
    if not version:
        return "—"
    return version if version[:1].lower() == "v" else f"v{version}"


def viewport_of(raw: dict[str, Any]) -> str:
    box = raw.get("viewport")
    if isinstance(box, dict):
        width, height = _number(box.get("w")), _number(box.get("h"))
        if width and height:
            return f"{width} × {height}"
    return "—"


def route_of(raw: dict[str, Any]) -> str:
    return one_line(raw.get("route"), 120)


def screen_label(raw: dict[str, Any], chip: str) -> str:
    """"Ekran: …" on the card: the route and the chip of what was open."""
    route = route_of(raw) or _token(raw.get("name")) or "—"
    return route + (f" · {one_line(chip, 60)}" if chip else "")


def build_issue(
    sentence: str,
    raw: dict[str, Any],
    note: str,
    chip: str,
    *,
    conversation_id: int | None,
    local_zone: Any = UTC,
    now: datetime | None = None,
) -> tuple[str, str]:
    """`(title, body)` of the issue. `raw` is the context as the browser sent it
    (untrusted), `note` and `chip` what the hub rendered from it (bracket-free)."""
    sentence = sentence_text(sentence)
    name = _token(raw.get("name"))
    sheet = _token(raw.get("sheet"))
    opened = [one_line(chunk, 200) for chunk in str(note or "").split("; ")]
    opened = [c for c in opened if c and not c.startswith(("screen ", "open sheet ", "heading "))]
    moment = (now or datetime.now(UTC)).astimezone(local_zone)
    buttons = buttons_of(raw)

    lines = ["**Uwaga**", "", quote(sentence), "", "**Ekran**", ""]
    lines.append(f"- Trasa: {code(route_of(raw))}")
    lines.append(f"- Ekran: {code(name)}")
    lines.append(f"- Nagłówek na ekranie: {code(raw.get('title'), 100)}")
    if chip:
        lines.append(f"- Otwarte: {code(chip, 80)}")
    lines += [f"- Szczegóły: {code(chunk, 200)}" for chunk in opened]
    lines += ["", "**Co było widać**", ""]
    lines.append(f"- Otwarty panel: {code(sheet)}" if sheet else "- Otwarty panel: brak")
    if buttons:
        lines.append(f"- Widoczne przyciski ({len(buttons)}):")
        lines += [f"  - {code(label, BUTTON_MAX)}" for label in buttons]
    else:
        lines.append("- Widoczne przyciski: brak danych")
    lines += ["", "**Środowisko**", ""]
    lines.append(f"- Wersja huba (hub2): {code(version_of(raw))}")
    lines.append(f"- Okno przeglądarki: {viewport_of(raw)}")
    lines.append(f"- Język: {code(raw.get('lang') if raw.get('lang') in ('pl', 'en') else '')}")
    lines.append(f"- Data i godzina: {moment:%Y-%m-%d %H:%M} ({moment.tzname() or 'czas lokalny'})")
    lines.append(f"- Rozmowa w czacie: {code('#' + str(conversation_id)) if conversation_id else '—'}")
    lines += ["", "_Zgłoszone z czatu HobbyLab Hub; opis ekranu zastępuje zrzut._"]
    return title_for(sentence), "\n".join(lines) + "\n"
