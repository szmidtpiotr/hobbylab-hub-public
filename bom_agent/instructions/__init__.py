"""Instructions for the AI assistant: the base text shipped with the app (with a
version) and the user's own layer from the app's settings (stage 5)."""

from __future__ import annotations

import re
from pathlib import Path

BASE = Path(__file__).with_name("base.md")


def base_text() -> str:
    return BASE.read_text(encoding="utf-8")


def base_version() -> str:
    found = re.search(r"^Version:\s*(\S+)", base_text(), re.MULTILINE)
    return found.group(1) if found else ""


def full_text(user_layer: str) -> str:
    """Base first, the user's layer on top — it wins where the two differ."""
    parts = [base_text().rstrip()]
    if user_layer.strip():
        parts.append(
            "# The user's own instructions (they win over the base)\n\n"
            + user_layer.strip()
        )
    else:
        parts.append(
            "# The user's own instructions\n\n(none yet — the user can add them in "
            "Settings → AI assistant)"
        )
    return "\n\n".join(parts) + "\n"
