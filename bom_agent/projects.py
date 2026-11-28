"""Projects and their parts lists (stage 6 of the HobbyLab Hub plan).

A project is a name, a goal, a state (idea → building → works, or shelved)
and a list of wanted parts. What the list says about the inventory is never
stored: "have / partly / maybe / missing" is worked out each time from the
current stock, with the same matching `check_bom` uses (`reasoning.py`), so a
list cannot go stale when a part is taken out of a box.

What the person decides is stored: a list line may be linked to one of our
parts ("this one"), marked "to buy", "substitute" (with a note what), or
"skip". The shopping list is every line of active projects that is missing
and not skipped.

Projects live in our own database (`hub.db`, tables `project` and
`project_item` from migration 1), next to the jobs; they are not part of the
inventory interface because no other store ever had them.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .reasoning import BomItem, check_item
from .store import Accuracy, Part

STATES = ("idea", "building", "works", "shelved")
DECISIONS = ("", "to_buy", "substitute", "skip")
# The schema's first draft named the states differently; read them as ours.
_OLD_STATES = {"active": "building", "done": "works"}


class ProjectError(ValueError):
    """The request cannot be done — the reason is in the message."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class ProjectBoard:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # --- projects -------------------------------------------------------------

    @staticmethod
    def _project(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["state"] = _OLD_STATES.get(data["state"], data["state"])
        data["ref"] = project_ref(data["id"])
        return data

    def list(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM project ORDER BY id DESC").fetchall()
        return [self._project(r) for r in rows]

    def get(self, project_id: int) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM project WHERE id = ?", (project_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Nie ma projektu {project_ref(project_id)}.")
            items = conn.execute(
                "SELECT * FROM project_item WHERE project_id = ? ORDER BY id",
                (project_id,),
            ).fetchall()
        project = self._project(row)
        project["items"] = [dict(i) for i in items]
        project["links"] = self.links(project_id)
        project["revisions"] = self.revisions(project_id)
        project["photos"] = self.photos(project_id)
        return project

    def find(self, name_or_id: str) -> dict[str, Any]:
        """By `PR3`, `#3`, `3` or the name (case and diacritics aside)."""
        number = parse_project_ref(name_or_id)
        if number is not None:
            return self.get(number)
        text = str(name_or_id).strip()
        wanted = _fold(text)
        matches = [p for p in self.list() if _fold(p["name"]) == wanted]
        if not matches:
            matches = [p for p in self.list() if wanted in _fold(p["name"])]
        if len(matches) != 1:
            names = ", ".join(f"{p['ref']} {p['name']}" for p in matches) or "brak"
            raise KeyError(f"Projekt {name_or_id!r} — nie jeden pasujący ({names}).")
        return self.get(matches[0]["id"])

    def create(
        self, name: str, goal: str = "", state: str = "idea", notes: str = ""
    ) -> dict:
        name = name.strip()
        if not name:
            raise ProjectError("Projekt musi mieć nazwę.")
        if state not in STATES:
            raise ProjectError(f"Stan {state!r} — dozwolone: {', '.join(STATES)}.")
        with self._conn() as conn:
            cursor = conn.execute(
                "INSERT INTO project (name, goal, state, notes, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (name, goal.strip(), state, notes.strip(), _now()),
            )
        return self.get(cursor.lastrowid)

    def update(self, project_id: int, changes: dict[str, Any]) -> dict:
        allowed = {
            k: v for k, v in changes.items() if k in {"name", "goal", "state", "notes"}
        }
        if "state" in allowed and allowed["state"] not in STATES:
            raise ProjectError(
                f"Stan {allowed['state']!r} — dozwolone: {', '.join(STATES)}."
            )
        if "name" in allowed and not str(allowed["name"]).strip():
            raise ProjectError("Projekt musi mieć nazwę.")
        self.get(project_id)
        if allowed:
            sets = ", ".join(f"{k} = ?" for k in allowed)
            with self._conn() as conn:
                conn.execute(
                    # keys come from the allow-list above
                    f"UPDATE project SET {sets} WHERE id = ?",  # noqa: S608
                    (*[str(v).strip() for v in allowed.values()], project_id),
                )
        return self.get(project_id)

    def delete(self, project_id: int) -> None:
        self.get(project_id)
        with self._conn() as conn:
            conn.execute("DELETE FROM project WHERE id = ?", (project_id,))

    # --- list lines -----------------------------------------------------------

    def add_items(self, project_id: int, items: Iterable[dict[str, Any]]) -> dict:
        self.get(project_id)
        rows = []
        for raw in items:
            wanted = str(
                raw.get("wanted") or raw.get("name") or raw.get("value") or ""
            ).strip()
            if not wanted:
                raise ProjectError("Pozycja listy bez nazwy — czego szukać?")
            qty = _qty(raw.get("qty", 1))
            decision = str(raw.get("status") or "")
            if decision not in DECISIONS:
                raise ProjectError(
                    f"Status {decision!r} — dozwolone: {', '.join(DECISIONS[1:])}."
                )
            part_id = raw.get("part_id")
            rows.append(
                (
                    project_id,
                    wanted,
                    qty,
                    int(part_id) if part_id not in (None, "") else None,
                    decision,
                    str(raw.get("notes") or "").strip(),
                )
            )
        with self._conn() as conn:
            conn.executemany(
                "INSERT INTO project_item "
                "(project_id, wanted, qty, part_id, status, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        return self.get(project_id)

    def update_item(self, item_id: int, changes: dict[str, Any]) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM project_item WHERE id = ?", (item_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Nie ma pozycji listy #{item_id}.")
        out: dict[str, Any] = {}
        if "wanted" in changes:
            out["wanted"] = str(changes["wanted"] or "").strip()
            if not out["wanted"]:
                raise ProjectError("Pozycja listy bez nazwy — czego szukać?")
        if "qty" in changes:
            out["qty"] = _qty(changes["qty"])
        if "part_id" in changes:
            out["part_id"] = (
                None if changes["part_id"] in (None, "") else int(changes["part_id"])
            )
        if "status" in changes:
            if changes["status"] not in DECISIONS:
                raise ProjectError(
                    f"Status {changes['status']!r} — dozwolone: "
                    f"{', '.join(DECISIONS[1:])}."
                )
            out["status"] = changes["status"]
        if "notes" in changes:
            out["notes"] = str(changes["notes"] or "").strip()
        if out:
            sets = ", ".join(f"{k} = ?" for k in out)
            with self._conn() as conn:
                conn.execute(
                    # keys are the fixed names above
                    f"UPDATE project_item SET {sets} WHERE id = ?",  # noqa: S608
                    (*out.values(), item_id),
                )
        return self.get(row["project_id"])

    def pick(self, project_id: int, part_id: int) -> dict[str, Any]:
        """Tick the first unticked item of this part (a bag scanned while
        picking). `status`: picked | already (every item of the part is
        ticked) | not_on_list."""
        self.get(project_id)
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM project_item WHERE project_id = ? AND part_id = ? ORDER BY id",
                (project_id, part_id),
            ).fetchall()
            if not rows:
                return {"status": "not_on_list", "item": None}
            open_row = next((r for r in rows if not r["picked_at"]), None)
            if open_row is None:
                return {"status": "already", "item": dict(rows[0])}
            conn.execute(
                "UPDATE project_item SET picked_at = ? WHERE id = ?", (_now(), open_row["id"])
            )
            row = conn.execute("SELECT * FROM project_item WHERE id = ?", (open_row["id"],)).fetchone()
        return {"status": "picked", "item": dict(row)}

    def delete_item(self, item_id: int) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT project_id FROM project_item WHERE id = ?", (item_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Nie ma pozycji listy #{item_id}.")
            conn.execute("DELETE FROM project_item WHERE id = ?", (item_id,))
        return self.get(row["project_id"])

    # --- links (ADR-032 pt 5) ----------------------------------------------------

    def links(self, project_id: int) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM project_link WHERE project_id = ? ORDER BY position, id",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_link(self, project_id: int, kind: str, url: str, label: str = "") -> dict:
        self.get(project_id)
        kind, url = _link_kind(kind), _link_url(url)
        with self._conn() as conn:
            position = conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM project_link WHERE project_id = ?",
                (project_id,),
            ).fetchone()[0]
            cursor = conn.execute(
                "INSERT INTO project_link (project_id, kind, url, label, position) "
                "VALUES (?, ?, ?, ?, ?)",
                (project_id, kind, url, str(label or "").strip()[:200], position),
            )
        return self.link(cursor.lastrowid)

    def link(self, link_id: int) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM project_link WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            raise KeyError(f"Nie ma linku #{link_id}.")
        return dict(row)

    def update_link(self, link_id: int, changes: dict[str, Any]) -> dict:
        self.link(link_id)
        out: dict[str, Any] = {}
        if "kind" in changes:
            out["kind"] = _link_kind(changes["kind"])
        if "url" in changes:
            out["url"] = _link_url(changes["url"])
        if "label" in changes:
            out["label"] = str(changes["label"] or "").strip()[:200]
        if "position" in changes:
            out["position"] = int(changes["position"])
        if out:
            sets = ", ".join(f"{k} = ?" for k in out)
            with self._conn() as conn:
                conn.execute(
                    f"UPDATE project_link SET {sets} WHERE id = ?",  # noqa: S608 — fixed keys
                    (*out.values(), link_id),
                )
        return self.link(link_id)

    def delete_link(self, link_id: int) -> dict:
        link = self.link(link_id)
        with self._conn() as conn:
            conn.execute("DELETE FROM project_link WHERE id = ?", (link_id,))
        return link

    def repo_link(self, project_id: int) -> dict | None:
        """The first `repo` link that points at a GitHub repository."""
        for link in self.links(project_id):
            if link["kind"] == "repo" and github_repo(link["url"]):
                return link
        return None

    # --- revisions (ADR-032 pt 9) ------------------------------------------------

    def revisions(self, project_id: int) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM project_revision WHERE project_id = ? ORDER BY id",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def revision(self, revision_id: int) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM project_revision WHERE id = ?", (revision_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Nie ma rewizji #{revision_id}.")
        return dict(row)

    def current_revision(self, project_id: int) -> dict | None:
        revisions = self.revisions(project_id)
        return revisions[-1] if revisions else None

    def ensure_revision(
        self, project_id: int, reason: str, *, now: datetime | None = None
    ) -> tuple[dict, bool]:
        """The revision an event in the physical world belongs to; `(revision,
        created)`.

        * `assembly` — the first checked assembly step: the current revision if
          there is one (the build of what was ordered, or the breadboard that
          keeps growing), otherwise a new one.
        * `ordered` — a PCB ordered: always a new revision, except a second
          click within 10 minutes of the last order.
        * `new_build` — the person starts building again: always new.
        """
        if reason not in REVISION_REASONS:
            raise ProjectError(
                f"Powód {reason!r} — dozwolone: {', '.join(REVISION_REASONS)}."
            )
        project = self.get(project_id)
        moment = now or datetime.now(UTC)
        last = self.current_revision(project_id)
        if last is not None:
            if reason == "assembly":
                return last, False
            if reason == "ordered" and last["reason"] == "ordered":
                made = datetime.fromisoformat(last["created_at"])
                if moment - made < timedelta(minutes=10):
                    return last, False
        letter = revision_letter(len(self.revisions(project_id)))
        with self._conn() as conn:
            cursor = conn.execute(
                "INSERT INTO project_revision (project_id, letter, reason, created_at) "
                "VALUES (?, ?, ?, ?)",
                (project["id"], letter, reason, moment.isoformat(timespec="seconds")),
            )
        return self.revision(cursor.lastrowid), True

    def set_revision_tag(self, revision_id: int, tag: str, sha: str) -> dict:
        with self._conn() as conn:
            conn.execute(
                "UPDATE project_revision SET git_tag = ?, git_sha = ? WHERE id = ?",
                (tag, sha, revision_id),
            )
        return self.revision(revision_id)

    def update_revision(self, revision_id: int, notes: str) -> dict:
        self.revision(revision_id)
        with self._conn() as conn:
            conn.execute(
                "UPDATE project_revision SET notes = ? WHERE id = ?",
                (str(notes or "").strip(), revision_id),
            )
        return self.revision(revision_id)

    # --- photos from the bench camera (ADR-032 pt 10) --------------------------------

    def photos(self, project_id: int) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM project_photo WHERE project_id = ? ORDER BY id",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_photo(
        self,
        project_id: int,
        photo_ref: str,
        *,
        revision_id: int | None = None,
        note: str = "",
        added_by: str = "person",
        current: bool = True,
    ) -> dict:
        """`photo_ref` is the camera's number (`Z14`); the photo stays on the
        bench. Without `revision_id` the photo goes to the current revision
        (`current=False` leaves it outside any)."""
        self.get(project_id)
        ref = str(photo_ref or "").strip().upper()
        if not PHOTO_REF.match(ref):
            raise ProjectError(f"Numer zdjęcia {photo_ref!r} — oczekiwany np. Z14.")
        if added_by not in ("person", "agent"):
            raise ProjectError("added_by: person albo agent.")
        if revision_id is not None:
            if self.revision(int(revision_id))["project_id"] != project_id:
                raise ProjectError("Ta rewizja należy do innego projektu.")
        elif current:
            last = self.current_revision(project_id)
            revision_id = last["id"] if last else None
        with self._conn() as conn:
            cursor = conn.execute(
                "INSERT INTO project_photo (project_id, revision_id, photo_ref, note, added_by, "
                "added_at) VALUES (?, ?, ?, ?, ?, ?)",
                (project_id, revision_id, ref, str(note or "").strip()[:500], added_by, _now()),
            )
            row = conn.execute(
                "SELECT * FROM project_photo WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return dict(row)

    def update_photo(self, photo_id: int, changes: dict[str, Any]) -> dict:
        photo = self._photo(photo_id)
        out: dict[str, Any] = {}
        if "note" in changes:
            out["note"] = str(changes["note"] or "").strip()[:500]
        if "revision_id" in changes:
            rev = changes["revision_id"]
            if rev not in (None, ""):
                if self.revision(int(rev))["project_id"] != photo["project_id"]:
                    raise ProjectError("Ta rewizja należy do innego projektu.")
                out["revision_id"] = int(rev)
            else:
                out["revision_id"] = None
        if out:
            sets = ", ".join(f"{k} = ?" for k in out)
            with self._conn() as conn:
                conn.execute(
                    f"UPDATE project_photo SET {sets} WHERE id = ?",  # noqa: S608 — fixed keys
                    (*out.values(), photo_id),
                )
        return self._photo(photo_id)

    def _photo(self, photo_id: int) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM project_photo WHERE id = ?", (photo_id,)).fetchone()
        if row is None:
            raise KeyError(f"Nie ma zdjęcia #{photo_id} w projektach.")
        return dict(row)

    def delete_photo(self, photo_id: int) -> dict:
        photo = self._photo(photo_id)
        with self._conn() as conn:
            conn.execute("DELETE FROM project_photo WHERE id = ?", (photo_id,))
        return photo

    def projects_with_photo(self, photo_ref: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT pp.id AS photo_id, pp.project_id, p.name, pr.letter "
                "FROM project_photo pp JOIN project p ON p.id = pp.project_id "
                "LEFT JOIN project_revision pr ON pr.id = pp.revision_id "
                "WHERE pp.photo_ref = ? ORDER BY pp.id",
                (str(photo_ref or "").strip().upper(),),
            ).fetchall()
        return [{**dict(r), "ref": project_ref(r["project_id"])} for r in rows]

    # --- cover (ADR-035) ----------------------------------------------------------

    def set_cover(self, project_id: int, cover: str | None) -> dict:
        """`photo:Z14` (a bench camera photo), `file:12` (a project file on the
        hub) or None (no chosen cover — the fallback picks one)."""
        self.get(project_id)
        value = str(cover or "").strip() or None
        if value is not None:
            kind, _, ref = value.partition(":")
            if kind == "photo":
                ref = ref.strip().upper()
                if not PHOTO_REF.match(ref):
                    raise ProjectError(f"Okładka {cover!r} — oczekiwane photo:Z14.")
                value = f"photo:{ref}"
            elif kind == "file" and ref.strip().isdigit():
                value = f"file:{int(ref)}"
            else:
                raise ProjectError(
                    f"Okładka {cover!r} — oczekiwane photo:Z14 albo file:<nr>."
                )
        with self._conn() as conn:
            conn.execute(
                "UPDATE project SET cover = ? WHERE id = ?", (value, project_id)
            )
        return self.get(project_id)

    def clear_cover(self, project_id: int, cover: str) -> bool:
        """Drop the chosen cover if it is `cover` (its photo or file went away);
        True when it was."""
        with self._conn() as conn:
            cursor = conn.execute(
                "UPDATE project SET cover = NULL WHERE id = ? AND cover = ?",
                (project_id, cover),
            )
        return cursor.rowcount > 0

    def append_notes(self, project_id: int, text: str) -> dict:
        """Add a paragraph at the end of the project's notes (the assistant's
        questions from a `project_draft` job)."""
        project = self.get(project_id)
        text = str(text or "").strip()
        if not text:
            return project
        notes = f"{project['notes']}\n\n{text}" if project["notes"] else text
        return self.update(project_id, {"notes": notes})


_REF = re.compile(r"^\s*(?:PR|#)?\s*(\d+)\s*$", re.IGNORECASE)


def project_ref(project_id: int) -> str:
    """The project's number as people say it: `PR3` (ADR-032 pt 1 — `#` is a
    part, `P` a bag, `Z` a camera photo)."""
    return f"PR{project_id}"


def parse_project_ref(text: Any) -> int | None:
    """`PR3`, `pr 3`, `#3` or `3` → 3; anything else → None (a name)."""
    found = _REF.match(str(text or ""))
    return int(found.group(1)) if found else None


# --- links, revisions, photos, files (stage 11, ADR-032) ------------------------------

LINK_KINDS = ("repo", "shop", "forum", "other")
REVISION_REASONS = ("ordered", "assembly", "new_build")
PHOTO_REF = re.compile(r"^Z\d+$")
# The fixed file buttons on the card (ADR-032 pt 6), in the order shown.
FILE_KINDS = ("schematic", "pcb", "gerbers", "bom", "3d", "assembly")
# Kinds without a button: the bare breadboard picture with `data-hl` marks
# the assembly screen highlights (stage 12, ADR-033 pt 10); hlbb's drawings
# (breadboard, wiring) and its circuit description (`circuit.py`), and a photo
# uploaded as the project's cover (ADR-035).
EXTRA_FILE_KINDS = ("assembly-svg", "drawing", "circuit", "image")
# Image formats a cover can be made of (Pillow reads them).
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
_GITHUB = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#?].*)?$",
    re.IGNORECASE,
)


def _link_kind(kind: Any) -> str:
    kind = str(kind or "other").strip()
    if kind not in LINK_KINDS:
        raise ProjectError(f"Rodzaj linku {kind!r} — dozwolone: {', '.join(LINK_KINDS)}.")
    return kind


def _link_url(url: Any) -> str:
    url = str(url or "").strip()
    if not url:
        raise ProjectError("Link bez adresu.")
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    return url[:1000]


def github_repo(url: str) -> tuple[str, str] | None:
    """`https://github.com/owner/name(.git)` → ("owner", "name")."""
    found = _GITHUB.match(str(url or "").strip())
    return (found.group(1), found.group(2)) if found else None


def revision_letter(index: int) -> str:
    """0 → A, 25 → Z, 26 → AA (spreadsheet columns)."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters


_HLBB_ASSEMBLY = re.compile(r"^assembly(?:-\d+)?\.json$")
_HLBB_BARE = re.compile(r"^breadboard-bare(?:-\d+)?\.svg$")
_HLBB_DRAWING = re.compile(r"^(?:breadboard|wiring)(?:-\d+)?\.(?:svg|png)$")


def guess_file_kind(name: str) -> str:
    """What a file is from its name (ADR-032 pt 6): KiCad schematic and board,
    a Gerber package, a parts list, 3D models, the `hlbb` assembly and
    drawings, a circuit description, a photo."""
    low = str(name or "").casefold().replace("\\", "/").rsplit("/", 1)[-1]
    if low.endswith(".kicad_sch"):
        return "schematic"
    if low.endswith(".kicad_pcb"):
        return "pcb"
    if _HLBB_ASSEMBLY.match(low) or low.endswith(".assembly.json"):
        return "assembly"
    if _HLBB_BARE.match(low) or low.endswith(("-bare.svg", ".assembly.svg")):
        return "assembly-svg"
    if _HLBB_DRAWING.match(low):
        return "drawing"
    if low.endswith(".py"):
        return "circuit"
    if low.endswith((".stl", ".3mf", ".step", ".stp")):
        return "3d"
    if low.endswith(".zip") and ("gerber" in low or "gbr" in low):
        return "gerbers"
    if low.endswith((".gbr", ".gtl", ".gbl", ".gto", ".gbo", ".gts", ".gbs", ".gm1", ".drl")):
        return "gerbers"
    if low.endswith((".csv", ".xlsx", ".xls")):
        return "bom"
    if low.endswith(".zip"):
        return "gerbers"
    if low.endswith(IMAGE_SUFFIXES):
        return "image"
    return "other"


def _qty(raw: Any) -> float:
    try:
        qty = float(raw if raw not in (None, "") else 1)
    except (TypeError, ValueError) as exc:
        raise ProjectError(f"Ilość {raw!r} nie jest liczbą.") from exc
    if qty <= 0:
        raise ProjectError("Ilość musi być większa od zera.")
    return qty


def _fold(text: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", str(text).casefold()).replace("ł", "l")
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


# --- what the list says about the inventory ---------------------------------------


def _stock_of(part: Part) -> tuple[float, bool, bool]:
    """(counted pieces, any approximate, any "present, not counted")."""
    total, approx, uncounted = 0.0, False, False
    # Pieces mounted in another thing are not free for a project (ADR-044).
    for entry in part.free_stock:
        total += float(entry.amount or 0)
        if entry.accuracy is not Accuracy.EXACT:
            approx = True
            if entry.accuracy is Accuracy.PRESENT:
                uncounted = True
    return total, approx, uncounted


def availability(line: dict[str, Any], parts: list[Part]) -> dict[str, Any]:
    """`have` | `partly` | `maybe` (similar parts, a person decides) | `missing`,
    with the part(s) it is about."""
    qty = float(line["qty"] or 1)
    by_id = {p.id: p for p in parts}
    if line.get("part_id") is not None:
        part = by_id.get(line["part_id"])
        if part is None:
            return {
                "state": "missing",
                "have": 0,
                "parts": [],
                "candidates": [],
                "gone": True,
            }
        total, approx, uncounted = _stock_of(part)
        if total >= qty or (uncounted and total == 0):
            state = "have"
        elif total > 0 or uncounted:
            state = "partly"
        else:
            state = "missing"
        return {
            "state": state,
            "have": total,
            "approx": approx,
            "parts": [part.id],
            "candidates": [],
            "linked": True,
        }
    result = check_item(
        BomItem(value=line["wanted"], qty=int(max(1, round(qty)))), parts
    )
    state = {"mam": "have", "mam-częściowo": "partly", "do-oceny": "maybe"}.get(
        result.status, "missing"
    )
    return {
        "state": state,
        "have": result.have,
        "approx": result.approximate,
        "parts": [p.id for p in result.matches],
        "candidates": [c.part.id for c in result.candidates][:5],
        "linked": False,
    }


def evaluate(project: dict[str, Any], parts: list[Part]) -> dict[str, Any]:
    """The project with each line's availability and a summary."""
    lines = []
    summary = {
        "lines": 0,
        "have": 0,
        "partly": 0,
        "maybe": 0,
        "missing": 0,
        "to_buy": 0,
        "skip": 0,
    }
    for line in project.get("items", []):
        info = availability(line, parts)
        lines.append({**line, "availability": info})
        if line["status"] == "skip":
            summary["skip"] += 1
            continue
        summary["lines"] += 1
        summary[info["state"]] += 1
        if line["status"] == "to_buy" and info["state"] != "have":
            summary["to_buy"] += 1
    ready = summary["lines"] > 0 and summary["have"] == summary["lines"]
    return {
        **{k: v for k, v in project.items() if k != "items"},
        "items": lines,
        "summary": summary,
        "ready": ready,
    }


def shopping(board: ProjectBoard, parts: list[Part]) -> list[dict[str, Any]]:
    """Lines to buy across projects being built or planned (not shelved,
    not working yet), skipping what the inventory covers."""
    out: list[dict[str, Any]] = []
    for project in board.list():
        if project["state"] not in ("idea", "building"):
            continue
        full = evaluate(board.get(project["id"]), parts)
        for line in full["items"]:
            info = line["availability"]
            if line["status"] == "skip" or info["state"] == "have":
                continue
            if line["status"] == "substitute":
                continue
            missing = float(line["qty"]) - (
                info["have"] if info["state"] == "partly" else 0
            )
            out.append(
                {
                    "project_id": project["id"],
                    "project": project["name"],
                    "item_id": line["id"],
                    "wanted": line["wanted"],
                    "qty": max(1.0, missing),
                    "decided": line["status"] == "to_buy",
                    "state": info["state"],
                    "notes": line["notes"],
                }
            )
    return out


# --- import of docs/BOM.md --------------------------------------------------------

_HEADING = re.compile(r"^#{1,6}\s+(.*)$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_PART_HEADERS = ("część", "czesc", "part", "nazwa", "name", "element")
_QTY_HEADERS = ("ilość", "ilosc", "qty", "szt", "quantity", "ile")
_ROLE_HEADERS = ("rola", "role", "po co", "purpose")
_TO_BUY = ("kupienia", "kupić", "to buy", "zakup", "brakuje")


def _clean(cell: str) -> str:
    cell = _LINK.sub(r"\1", cell)
    cell = re.sub(r"\*\*|__|`", "", cell)
    cell = re.sub(r"\s*—\s*\[do-sprawdzenia\]", "", cell)
    return cell.strip()


def parse_bom_markdown(text: str) -> list[dict[str, Any]]:
    """Lines of the tables in a project's `docs/BOM.md`. The section heading
    says what the person decided then: "Do kupienia" → to buy. A section
    "Mamy na stanie" is only a hint — availability is checked live anyway."""
    lines = text.splitlines()
    out: list[dict[str, Any]] = []
    section = ""
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        heading = _HEADING.match(line)
        if heading:
            section = heading.group(1).strip().casefold()
        if (
            line.startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip())
        ):
            headers = [h.strip().casefold() for h in line.strip("|").split("|")]
            col_part = next(
                (n for n, h in enumerate(headers) if h.startswith(_PART_HEADERS)), None
            )
            col_qty = next(
                (n for n, h in enumerate(headers) if h.startswith(_QTY_HEADERS)), None
            )
            col_role = next(
                (n for n, h in enumerate(headers) if h.startswith(_ROLE_HEADERS)), None
            )
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                i += 1
                if col_part is None or col_part >= len(cells):
                    continue
                wanted = _clean(cells[col_part])
                if not wanted:
                    continue
                qty: float = 1
                if col_qty is not None and col_qty < len(cells):
                    found = re.search(r"\d+(?:[.,]\d+)?", cells[col_qty])
                    if found:
                        qty = float(found.group(0).replace(",", "."))
                note = (
                    _clean(cells[col_role])
                    if col_role is not None and col_role < len(cells)
                    else ""
                )
                status = "to_buy" if any(word in section for word in _TO_BUY) else ""
                out.append(
                    {
                        "wanted": wanted[:200],
                        "qty": qty or 1,
                        "status": status,
                        "notes": note[:300],
                    }
                )
            continue
        i += 1
    return out


def bom_title(text: str) -> str:
    """The top heading (`# …`) unless it is the generic "BOM — lista części";
    section headings ("## Do kupienia") are never a project name."""
    for line in text.splitlines():
        found = re.match(r"^#\s+(.*)$", line.strip())
        if found and not found.group(1).casefold().startswith("bom"):
            return found.group(1).strip()
    return ""


def profile_section(board: ProjectBoard) -> str:
    """Projects being planned or built, for the usefulness ratings: a part
    that fills a line of one of them is rated 3 with that project's name."""
    lines = []
    for project in board.list():
        if project["state"] not in ("idea", "building"):
            continue
        full = board.get(project["id"])
        wanted = [i["wanted"] for i in full["items"] if i["status"] != "skip"]
        goal = f" — {project['goal']}" if project["goal"] else ""
        lines.append(f"- **{project['name']}** [{project['state']}]{goal}")
        if wanted:
            lines.append("  needs: " + "; ".join(wanted[:25]))
    if not lines:
        return ""
    return "## Projects in the hub (generated from the app)\n\n" + "\n".join(lines)
