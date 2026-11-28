"""The project's cover picture (ADR-035).

The person may choose one (`project.cover`): `photo:Z14` — a bench camera
photo, read from the hub's copy of the camera photos — or `file:<id>` — a
project file on the hub (a photo uploaded as the cover, an hlbb drawing).
Without a choice, or when the chosen one is gone, the fallback is the first
camera photo attached to the project (that the hub has a copy of), else
hlbb's breadboard drawing (png only — the hub does not rasterise SVG).

Thumbnails are made here with Pillow; nothing is stored, a small memory cache
keeps the last few.
"""

from __future__ import annotations

import hashlib
import io
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from .hlbb_import import view as hlbb_view
from .projects import IMAGE_SUFFIXES

THUMB = 480
FULL = 2000
_CACHE: OrderedDict[tuple[str, str], bytes] = OrderedDict()
_CACHE_SIZE = 48


class CoverError(ValueError):
    """Not a picture the hub can read."""


def is_picture(file: dict[str, Any]) -> bool:
    name = str(file["name"]).casefold()
    return name.endswith((*IMAGE_SUFFIXES, ".svg"))


def source(
    project: dict[str, Any],
    files: list[dict[str, Any]],
    photo_exists: Callable[[str], bool],
) -> dict[str, Any] | None:
    """`{"kind": "photo", "ref": "Z14"}` or `{"kind": "file", "file": {...}}`,
    with `chosen` (the person picked it) — or None."""
    chosen = project.get("cover") or ""
    kind, _, ref = chosen.partition(":")
    if kind == "photo" and photo_exists(ref):
        return {"kind": "photo", "ref": ref, "chosen": True}
    if kind == "file" and ref.isdigit():
        found = next((f for f in files if f["id"] == int(ref)), None)
        if found is not None and is_picture(found):
            return {"kind": "file", "file": found, "chosen": True}
    for photo in project.get("photos") or []:
        if photo_exists(photo["photo_ref"]):
            return {"kind": "photo", "ref": photo["photo_ref"], "chosen": False}
    png = hlbb_view(files)["drawing_png"]
    if png is not None:
        file = next(f for f in files if f["id"] == png["id"])
        return {"kind": "file", "file": file, "chosen": False}
    return None


def token(found: dict[str, Any] | None, stamp: str = "") -> str:
    """Changes when the cover changes (the URL's cache-buster)."""
    if found is None:
        return ""
    if found["kind"] == "photo":
        key = f"photo:{found['ref']}"
    else:
        key = f"file:{found['file']['id']}"
    digest = hashlib.sha1(f"{key}|{stamp}".encode(), usedforsecurity=False)
    return digest.hexdigest()[:10]


def describe(
    project_id: int, found: dict[str, Any] | None, stamp: str = ""
) -> dict[str, Any]:
    """What a project payload carries: `cover_url` (thumbnail, or None) and
    `cover_source` (`kind`, `ref` / `file_id`, `chosen`)."""
    if found is None:
        return {"cover_url": None, "cover_source": None}
    out: dict[str, Any] = {"kind": found["kind"], "chosen": found["chosen"]}
    if found["kind"] == "photo":
        out["ref"] = found["ref"]
    else:
        out["file_id"] = found["file"]["id"]
    v = token(found, stamp)
    url = f"/api/hub/projects/{project_id}/cover?size=thumb&v={v}"
    return {"cover_url": url, "cover_source": out}


def readable(data: bytes) -> bool:
    """Can Pillow open it (a cover upload is checked before it is kept)."""
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        return False
    return True


def jpeg(key: str, data: bytes, size: str) -> bytes:
    """A JPEG of the picture: `thumb` ≈ 480 px, `full` up to 2000 px (EXIF
    rotation applied, transparency on white)."""
    cache_key = (key, size)
    if cache_key in _CACHE:
        _CACHE.move_to_end(cache_key)
        return _CACHE[cache_key]
    from PIL import Image, ImageOps, UnidentifiedImageError

    edge = THUMB if size == "thumb" else FULL
    try:
        image = Image.open(io.BytesIO(data))
        image.draft("RGB", (edge * 2, edge * 2))
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            flat = Image.new("RGB", image.size, "white")
            flat.paste(image, mask=image.getchannel("A"))
            image = flat
        else:
            image = image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise CoverError("Tego obrazu hub nie umie odczytać.") from exc
    image.thumbnail((edge, edge))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=82)
    body = out.getvalue()
    _CACHE[cache_key] = body
    while len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return body


__all__ = [
    "CoverError", "describe", "is_picture", "jpeg", "readable", "source", "token",
]
