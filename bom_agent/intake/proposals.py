"""Etap propozycji: rozpoznanie zapisuje TUTAJ, nie w Part-DB (ADR-021).

Do #73 rozpoznanie i zapis były jedną operacją, więc akceptacja człowieka
musiała odbyć się w rozmowie z agentem — przy komputerze, nad tekstowym
planem. Rola użytkownika miała się kończyć na zdjęciu, a kończyła się na
czytaniu planu.

Propozycja to ten sam ładunek, który dziś przyjmuje `intake_commit`
(nazwa, ilość, kategoria, wycinek, rozstrzygnięcia dedupu) plus **werdykt
deduplikacji z chwili rozpoznania**. Werdykt jest zapisany, a nie liczony
przy zatwierdzaniu, bo telefon ma pokazać „dołoży stan do *Ładowarka
TP4056*" bez pytania Part-DB przy każdym przewinięciu listy.

Dwie rzeczy, na których to stoi:

* **Propozycja nie rusza magazynu.** Dlatego rozpoznawanie bez nadzoru
  (#75) jest bezpieczne: najgorszy skutek to wiersz do odrzucenia.
* **Zatwierdzenie wykonuje `IntakeCommitter`**, ten sam, którego używa
  `intake_commit`. Zero drugiej ścieżki zapisu — kategorie, deduplikacja,
  wycinki i stany zachowują się identycznie, niezależnie od tego, czy
  zatwierdza agent w czacie, czy palec na telefonie.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .. import measurement as meas
from ..db import Database
from ..measurement import MEASUREMENT_GROUP
from .commit import CommitError, IntakeCommitter, PartSpec, SourcePhoto
from .queue import IntakeItem, IntakeQueue

logger = logging.getLogger(__name__)


def _versioned(url: str, version: str) -> str:
    """Dopisz nazwę pliku ujęcia: numer pozycji bywa użyty ponownie."""
    return f"{url}{'&' if '?' in url else '?'}v={version}" if version else url


def measurement_parameters(measurement: dict[str, Any]) -> list[dict[str, Any]]:
    """Pomiar z testera → parametry (`Store.add_params`) w grupie „Pomiar testerem”.

    Pomiar z ic-testera (ADR-026) daje liczby z jednostkami — robi to
    `measurement.parameters`. Niżej zostaje obsługa starego formatu z LCR-T4
    (ADR-023) dla pozycji, które czekają w kolejce z takim pomiarem.

    Stary format: wartości jako tekst (`value`), dokładnie tak, jak podał tester
    (np. „298 c”, „626mV”): rozbijanie na liczbę i jednostkę zgadywałoby
    znaczenie dopisków typu „c/e” przy hFE, a tekst niczego nie gubi.

    Wynik dwukońcówkowy (`1-[]-3`, `1->|-3`) ma w linijkach same wartości bez
    nazw (np. „4.70k 10.0k”) — te idą jako jeden parametr „Wynik”, a nazwane
    pary (`Vf 683mV`) osobno.
    """
    if meas.is_structured(measurement):
        return meas.parameters(measurement)
    params: list[dict[str, Any]] = []

    def add(name: str, value: Any) -> None:
        text = str(value or "").strip()
        if text:
            params.append({"name": name, "value": text, "group": MEASUREMENT_GROUP})

    lines = [str(line) for line in measurement.get("lines") or []]
    add("Typ (tester)", measurement.get("type") or (lines[0] if lines else ""))
    unnamed: list[str] = []
    for line in lines[1:]:
        pins = re.fullmatch(r"(\d{3})=(\S{3})", line)
        if pins:
            pairs = zip(pins.group(1), pins.group(2), strict=True)
            add("Wyprowadzenia (tester)", " ".join(f"{n}={p}" for n, p in pairs))
            continue
        name, _, value = line.partition(" ")
        if value and not re.match(r"^[\d.]", name):
            add(name, value)
        else:
            unnamed.append(line)
    add("Wynik (tester)", " ".join(unnamed))
    stamp = measurement.get("ts")
    when = ""
    if stamp:
        when = datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m-%d %H:%M UTC")
    tester_id = measurement.get("tester_id")
    parts = (f"#{tester_id}" if tester_id else "", when)
    add("Pomiar (tester)", ", ".join(x for x in parts if x) or "tak")
    return params


async def attach_measurement(
    inventory: Any,
    plan: Any,
    measurement: dict[str, Any] | None,
    schematic_url: Any = None,
    *,
    item_id: int = 0,
) -> list[str]:
    """Write a tester measurement as parameters of the part a commit made (ADR-023).

    Shared by both ways of closing a queue item — approval on the phone and
    `intake_commit()` in a chat — so neither can forget the measurement.
    The caller makes sure the item describes one element (one part in the plan
    or one proposal); with several it is not known which one was in the socket.
    A new part always gets the measurement; an existing one only when it has no
    "Pomiar testerem" group yet (the first measurement stays). A write error
    does not undo the part: the stock is worth more than the parameters.
    """
    if not measurement:
        return []
    existing = next(
        (entry.existing_part for entry in plan.parts if entry.existing_part), None
    )
    if existing is not None:
        part_id = existing.id
        try:
            if (await inventory.get_part(part_id)).measured:
                logger.info("Pomiar przy #%s: #%s ma już pomiar", item_id, part_id)
                return []
        except Exception as exc:  # noqa: BLE001
            logger.warning("Pomiar przy #%s: nie sprawdzono części: %s", item_id, exc)
            return []
    else:
        created = next((entry.created for entry in plan.parts if entry.created), None)
        if created is None:
            return []
        part_id = created.id
    made: list[str] = []
    try:
        made += await inventory.add_params(
            part_id, measurement_parameters(measurement), source="tester"
        )
        # The drawing: a link to our route that draws it from the
        # parameters, so it refreshes itself when they change.
        if schematic_url is not None:
            made.append(
                await inventory.add_part_photo(
                    part_id, schematic_url(part_id), "Schemat z pomiaru testerem"
                )
            )
    except Exception as exc:  # noqa: BLE001 — the part is there, do not undo it
        logger.warning("Pomiar przy #%s nie zapisał się w magazynie: %s", item_id, exc)
    return made


JsonDict = dict[str, Any]

ProposalStatus = Literal["pending", "approved", "rejected"]
STATUSES: tuple[ProposalStatus, ...] = ("pending", "approved", "rejected")

# Pola, które wolno poprawić z telefonu. Reszta ładunku (wycinek, numer
# ujęcia, rozstrzygnięcia dedupu) powstaje z rozpoznania i zmiana jej
# palcem na ekranie znaczyłaby, że rozpoznanie było do wyrzucenia.
EDITABLE = frozenset(
    {
        "name",
        "amount",
        "bucket",
        "category",
        "description",
        "mpn",
        "manufacturer",
        "note",
        "instock_unknown",
        "needs_review",
        "location",
        "fields",
    }
)

# `fields` (stage 5): what the shared part form can type that a proposal has no
# slot for. Written to a NEW part after approval, through `update_fields`.
FIELD_KEYS = frozenset(
    {"manufacturer", "package", "mount", "datasheet_url", "shop_url"}
)


class ProposalError(RuntimeError):
    """Operacja na propozycji jest niedozwolona albo propozycja nie istnieje."""

    def __init__(self, message: str, similar: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        # Parts close to the one being approved (ADR-036): the screen offers
        # "same part" for each of them and "new part".
        self.similar = similar or []


def _checked_fields(raw: Any) -> dict[str, str]:
    """`fields` of a PATCH: a dict with known keys and text values only."""
    if not isinstance(raw, dict):
        raise ProposalError("„fields” ma być słownikiem {pole: tekst}")
    unknown = set(raw) - FIELD_KEYS
    if unknown:
        raise ProposalError(
            f"Tych pól nie wolno wpisać w „fields”: {', '.join(sorted(map(str, unknown)))}"
        )
    for key, value in raw.items():
        if not isinstance(value, str):
            raise ProposalError(f"Pole „{key}” w „fields” ma być tekstem")
    return {key: value.strip() for key, value in raw.items()}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Proposal:
    id: int
    item_id: int
    payload: JsonDict
    preview: JsonDict = field(default_factory=dict)
    status: ProposalStatus = "pending"
    partdb_refs: list[str] | None = None
    note: str | None = None
    created_at: str = ""
    decided_at: str | None = None

    @classmethod
    def from_row(cls, row: JsonDict) -> Proposal:
        return cls(
            id=row["id"],
            item_id=row["item_id"],
            payload=json.loads(row["payload_json"]),
            preview=json.loads(row["preview_json"]) if row["preview_json"] else {},
            status=row["status"],
            partdb_refs=json.loads(row["partdb_refs"]) if row["partdb_refs"] else None,
            note=row["note"],
            created_at=row["created_at"],
            decided_at=row["decided_at"],
        )

    @property
    def name(self) -> str:
        return str(self.payload.get("name") or "").strip()

    def as_dict(self) -> JsonDict:
        """Postać dla PWA. Miniatura to **wycinek**, nie cały kadr (#72).

        Przy pięciu płytkach z jednego zdjęcia karty z tym samym kadrem
        byłyby nierozróżnialne, a to jedyna rzecz, po której użytkownik
        poznaje, którą propozycję właśnie zatwierdza.
        """
        return {
            "id": self.id,
            "item_id": self.item_id,
            "status": self.status,
            "created_at": self.created_at,
            "decided_at": self.decided_at,
            "note": self.note,
            "partdb_refs": self.partdb_refs,
            "payload": self.payload,
            "photo_url": self.preview.get("photo_url"),
            "action": self.preview.get("action", "create"),
            "existing": self.preview.get("existing"),
            "location": self.payload.get("location") or self.preview.get("location"),
            "new_category": self.preview.get("new_category") or "",
            # Order lines (ADR-042): what the supplier catalogue said.
            "check": self.preview.get("check"),
        }


class ProposalStore:
    """Sam zapis propozycji. Nie dotyka Part-DB ani kolejki."""

    def __init__(self, db: Database):
        self.db = db

    async def create(
        self, item_id: int, entries: list[tuple[JsonDict, JsonDict]]
    ) -> list[Proposal]:
        """Dopisz propozycje do pozycji. `entries` to pary (ładunek, werdykt)."""
        if not entries:
            raise ProposalError("Pusta lista propozycji — nie ma czego zapisać")
        created = []
        for payload, preview in entries:
            if not str(payload.get("name") or "").strip():
                raise ProposalError("Propozycja bez nazwy — nie ma czego pokazać")
            proposal_id = await self.db.aexecute(
                "INSERT INTO intake_proposal"
                " (item_id, payload_json, preview_json, created_at)"
                " VALUES (?, ?, ?, ?)",
                (
                    item_id,
                    json.dumps(payload, ensure_ascii=False),
                    json.dumps(preview, ensure_ascii=False),
                    _now(),
                ),
            )
            created.append(await self.get(proposal_id))
        return created

    # --- topping up an item's set (intake_propose) ---------------------------

    @staticmethod
    def part_key(payload: JsonDict) -> str:
        """Identity of a proposed part inside one item: name + part number +
        crop. The same part sent twice (a retry, a parallel call) has the same
        key; two identical chips on one photo differ by crop."""
        from ..naming import normalize

        key = "|".join(
            (
                normalize(str(payload.get("name") or "")),
                normalize(str(payload.get("mpn") or "")),
                str(payload.get("crop") or "").strip(),
            )
        )
        # A whole-box photo (P8.11): one card per compartment, so two
        # compartments with the same family name are two parts.
        cell = payload.get("cell")
        return f"{key}|cell{cell}" if cell not in (None, "") else key

    @staticmethod
    def _topup_refusal(item_id: int, rows: list[JsonDict]) -> str:
        """Why an item's waiting cards may not be topped up — or ''. `rows` are
        all the item's proposals. Cards the person has approved, rejected,
        edited or is just approving are theirs; the assistant never changes them."""
        pending = [r for r in rows if r["status"] == "pending"]
        if not pending:
            return ""
        first = min(r["created_at"] for r in pending)
        touched = [
            r
            for r in pending
            if r.get("edited_at") or r.get("claimed_at")
        ] + [
            r
            for r in rows
            if r["status"] != "pending" and (r["decided_at"] or "") >= first
        ]
        if not touched:
            return ""
        return (
            f"Pozycja #{item_id} ma propozycje, których człowiek już dotknął "
            "(zatwierdził, odrzucił albo poprawił kartę) — nie dokładam ani nie "
            "zmieniam niczego. Nie ponawiaj wywołania: zakończ zlecenie "
            "`finish_job` z notatką, czego brakuje, a człowiek użyje "
            "„Analizuj ponownie” na tej pozycji."
        )

    async def topup_refusal(self, item_id: int) -> str:
        rows = await self.db.aquery(
            "SELECT * FROM intake_proposal WHERE item_id = ?", (item_id,)
        )
        return self._topup_refusal(item_id, rows)

    def _add_missing_sync(
        self, item_id: int, entries: list[tuple[JsonDict, JsonDict]]
    ) -> tuple[list[int], list[str]]:
        with self.db.connect() as conn:
            # One write transaction for check + insert: a parallel call (this
            # process or the bench's stdio one) waits here and then sees our rows.
            conn.execute("BEGIN IMMEDIATE")
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM intake_proposal WHERE item_id = ?", (item_id,)
                ).fetchall()
            ]
            refusal = self._topup_refusal(item_id, rows)
            if refusal:
                raise ProposalError(refusal)
            have = {
                self.part_key(json.loads(r["payload_json"]))
                for r in rows
                if r["status"] == "pending"
            }
            ids: list[int] = []
            skipped: list[str] = []
            for payload, preview in entries:
                if not str(payload.get("name") or "").strip():
                    raise ProposalError("Propozycja bez nazwy — nie ma czego pokazać")
                key = self.part_key(payload)
                if key in have:
                    skipped.append(str(payload.get("name")))
                    continue
                have.add(key)
                cursor = conn.execute(
                    "INSERT INTO intake_proposal"
                    " (item_id, payload_json, preview_json, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (
                        item_id,
                        json.dumps(payload, ensure_ascii=False),
                        json.dumps(preview, ensure_ascii=False),
                        _now(),
                    ),
                )
                ids.append(int(cursor.lastrowid))
            return ids, skipped

    async def add_missing(
        self, item_id: int, entries: list[tuple[JsonDict, JsonDict]]
    ) -> tuple[list[Proposal], list[str]]:
        """Add the parts of one `intake_propose` call that the item does not
        have yet, atomically. Returns (created, names skipped as already there).
        Refuses (ProposalError) when the person has touched any card."""
        if not entries:
            raise ProposalError("Pusta lista propozycji — nie ma czego zapisać")
        ids, skipped = await asyncio.to_thread(
            self._add_missing_sync, item_id, entries
        )
        return [await self.get(i) for i in ids], skipped

    async def get(self, proposal_id: int) -> Proposal:
        row = await self.db.aquery_one(
            "SELECT * FROM intake_proposal WHERE id = ?", (proposal_id,)
        )
        if row is None:
            raise ProposalError(f"Propozycja {proposal_id} nie istnieje")
        return Proposal.from_row(row)

    async def list(
        self,
        *,
        item_id: int | None = None,
        status: ProposalStatus | None = "pending",
        limit: int = 200,
    ) -> list[Proposal]:
        if status is not None and status not in STATUSES:
            raise ProposalError(f"Nieznany stan propozycji: {status!r}")
        sql = "SELECT * FROM intake_proposal WHERE 1=1"
        params: list[Any] = []
        if item_id is not None:
            sql += " AND item_id = ?"
            params.append(item_id)
        if status is not None:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY item_id DESC, id ASC LIMIT ?"
        params.append(limit)
        return [Proposal.from_row(row) for row in await self.db.aquery(sql, params)]

    async def items_with_pending(self) -> set[int]:
        """Pozycje, które mają choć jedną propozycję czekającą na decyzję.

        Po tym rozróżniamy „czeka na rozpoznanie" od „czeka na Twoje OK" —
        bez dokładania stanu do `intake_item` (ADR-021).
        """
        rows = await self.db.aquery(
            "SELECT DISTINCT item_id FROM intake_proposal WHERE status = 'pending'"
        )
        return {row["item_id"] for row in rows}

    async def last_written(self) -> dict[int, str]:
        """Per item: when the assistant last wrote a proposal for it (newest `created_at`,
        any status). Proposals come only from the assistant's `intake_propose` / recognition,
        so this is the most reliable "assistant touched this item" time; no new column."""
        rows = await self.db.aquery(
            "SELECT item_id, MAX(created_at) AS at FROM intake_proposal GROUP BY item_id"
        )
        return {row["item_id"]: row["at"] for row in rows if row["at"]}

    async def counts(self) -> dict[str, int]:
        rows = await self.db.aquery(
            "SELECT status, COUNT(*) AS n FROM intake_proposal GROUP BY status"
        )
        counts = {status: 0 for status in STATUSES}
        counts.update({row["status"]: row["n"] for row in rows})
        return counts

    async def set_photo(self, proposal_id: int, filename: str, url: str) -> Proposal:
        """Our own photo of one proposal's thing (an order line has no shot
        of its own): kept in the payload, shown on the card, attached to the
        part at approval — before the shop's picture, so it stays the main one."""
        proposal = await self.get(proposal_id)
        if proposal.status != "pending":
            raise ProposalError(
                f"Propozycja {proposal_id} jest już {proposal.status} — nie zmieniam"
            )
        payload = {**proposal.payload, "photo_file": filename}
        preview = {**proposal.preview, "photo_url": url}
        await self.db.aexecute(
            "UPDATE intake_proposal SET payload_json = ?, preview_json = ?,"
            " edited_at = ? WHERE id = ?",
            (
                json.dumps(payload, ensure_ascii=False),
                json.dumps(preview, ensure_ascii=False),
                _now(),
                proposal_id,
            ),
        )
        return await self.get(proposal_id)

    async def edit(self, proposal_id: int, changes: JsonDict) -> Proposal:
        """Popraw ładunek propozycji. Tylko pola z `EDITABLE`.

        Poprawka nazwy unieważnia zapisany werdykt deduplikacji: „dołoży
        stan do *X*" dotyczyło innej nazwy, a zostawienie go pokazywałoby
        na telefonie coś, co przy zatwierdzaniu już nie nastąpi.
        """
        proposal = await self.get(proposal_id)
        if proposal.status != "pending":
            raise ProposalError(
                f"Propozycja {proposal_id} jest już {proposal.status} — nie edytuję"
            )

        unknown = set(changes) - EDITABLE
        if unknown:
            raise ProposalError(
                f"Tych pól nie wolno zmieniać z telefonu: {', '.join(sorted(unknown))}"
            )

        if changes.get("fields") is not None:
            changes = {**changes, "fields": _checked_fields(changes["fields"])}

        payload = dict(proposal.payload)
        payload.update({k: v for k, v in changes.items() if v is not None})
        if not str(payload.get("name") or "").strip():
            raise ProposalError("Nazwa nie może zostać pusta")

        preview = dict(proposal.preview)
        if "name" in changes and changes["name"] != proposal.payload.get("name"):
            preview["action"] = "create"
            preview.pop("existing", None)
            preview["stale"] = (
                "nazwa poprawiona po rozpoznaniu — deduplikacja zostanie "
                "policzona ponownie przy zatwierdzaniu"
            )

        await self.db.aexecute(
            "UPDATE intake_proposal SET payload_json = ?, preview_json = ?,"
            " edited_at = ? WHERE id = ?",
            (
                json.dumps(payload, ensure_ascii=False),
                json.dumps(preview, ensure_ascii=False),
                _now(),
                proposal_id,
            ),
        )
        return await self.get(proposal_id)

    async def set_item_locations(
        self, item_id: int, location: str | None = None, restore: dict[int, str | None] | None = None
    ) -> list[dict[str, Any]]:
        """One place for every waiting line of an item (P8.12a, ADR-048): the
        same `payload.location` a line's own edit writes, so approval works as
        before. `restore` (proposal id → previous value, None = no choice) puts
        earlier choices back instead. Only pending lines that nobody is
        approving right now change; `box_hint` stays. One transaction.
        Returns `[{proposal_id, location}]` — the values before the change."""
        import asyncio

        def work() -> list[dict[str, Any]]:
            conn = self.db.connect()
            try:
                with conn:
                    rows = conn.execute(
                        "SELECT id, payload_json FROM intake_proposal WHERE item_id = ?"
                        " AND status = 'pending' AND claimed_at IS NULL ORDER BY id",
                        (item_id,),
                    ).fetchall()
                    previous = []
                    for row in rows:
                        if restore is not None and row["id"] not in restore:
                            continue
                        value = restore[row["id"]] if restore is not None else location
                        payload = json.loads(row["payload_json"] or "{}")
                        before = payload.get("location")
                        if value is None:
                            payload.pop("location", None)
                        else:
                            payload["location"] = value
                        conn.execute(
                            "UPDATE intake_proposal SET payload_json = ? WHERE id = ?"
                            " AND status = 'pending' AND claimed_at IS NULL",
                            (json.dumps(payload, ensure_ascii=False), row["id"]),
                        )
                        previous.append({"proposal_id": row["id"], "location": before})
                    return previous
            finally:
                conn.close()

        return await asyncio.to_thread(work)

    async def claim(self, proposal_id: int) -> bool:
        """Zabierz propozycję do zapisu. `False` = ktoś już ją zabrał.

        Sprawdzenie „czy jeszcze pending" i zapis to dwie różne chwile —
        zmierzone na żywej instancji: dwa dotknięcia ✓ przeszły oba
        sprawdzenia i część dostała dwa stany po jednej sztuce. Jedno
        atomowe `UPDATE ... WHERE claimed_at IS NULL` usuwa ten wyścig,
        bo drugi zapis nie ma czego zabrać.
        """
        rows = await self.db.aquery(
            "UPDATE intake_proposal SET claimed_at = ?"
            " WHERE id = ? AND status = 'pending' AND claimed_at IS NULL"
            " RETURNING id",
            (_now(), proposal_id),
        )
        return bool(rows)

    async def is_claimed(self, proposal_id: int) -> bool:
        """Is somebody approving this proposal right now? (read only; the chat checks it before an edit)"""
        row = await self.db.aquery_one(
            "SELECT claimed_at FROM intake_proposal WHERE id = ?", (proposal_id,)
        )
        return bool(row and row["claimed_at"])

    async def release(self, proposal_id: int) -> None:
        """Oddaj propozycję, gdy zapis się nie udał — inaczej zostałaby
        zabrana na zawsze i nie dałoby się jej ponowić."""
        await self.db.aexecute(
            "UPDATE intake_proposal SET claimed_at = NULL WHERE id = ?",
            (proposal_id,),
        )

    async def decide(
        self,
        proposal_id: int,
        status: ProposalStatus,
        *,
        refs: list[str] | None = None,
        note: str | None = None,
    ) -> Proposal:
        proposal = await self.get(proposal_id)
        if proposal.status != "pending":
            raise ProposalError(f"Propozycja {proposal_id} jest już {proposal.status}")
        await self.db.aexecute(
            "UPDATE intake_proposal SET status = ?, decided_at = ?,"
            " partdb_refs = COALESCE(?, partdb_refs), note = COALESCE(?, note)"
            " WHERE id = ?",
            (
                status,
                _now(),
                json.dumps(refs, ensure_ascii=False) if refs else None,
                note,
                proposal_id,
            ),
        )
        return await self.get(proposal_id)


class ProposalReviewer:
    """Zatwierdzanie i odrzucanie — jedyne miejsce, gdzie propozycja rusza bazę."""

    def __init__(
        self,
        store: ProposalStore,
        queue: IntakeQueue,
        committer: IntakeCommitter,
        photo_url: Any,
    ):
        self.store = store
        self.queue = queue
        self.committer = committer
        # Buduje publiczny adres ujęcia z jego numeru. Wstrzykiwany, bo tylko
        # warstwa web i MCP znają `PUBLIC_BASE_URL` (#64).
        self.photo_url = photo_url
        # Publiczny adres rysunku z pomiaru (ADR-023); `None` = nie podpinaj.
        self.schematic_url: Any = None
        # Public address of a proposal's own photo: `(proposal_id, version)`.
        self.line_photo_url: Any = None
        # Called after an order line (ADR-042) is written:
        # `(part_id, payload, created) -> warnings`. Only the web layer knows
        # the supplier catalogues, so it is injected; `None` = skip.
        self.after_order_line: Any = None
        # Called after a part typed in and added at once (stage 5, payload key
        # `enrich_after`) is created: `(part_id, payload, item) -> dict` with
        # optional `warnings`, `job`, `wake`. Only the web layer knows the job
        # board and the assistant, so it is injected; `None` = skip.
        self.after_direct: Any = None
        # What the approvals wrote, for the route's answer: one dict per
        # proposal `{part_id, created, direct}`; `direct` is the hook's answer.
        self.written: list[dict[str, Any]] = []
        # Non-fatal notes from the last approvals (catalogue data, offers).
        self.warnings: list[str] = []

    def photos_for(self, item: IntakeItem) -> list[SourcePhoto]:
        return [
            SourcePhoto(
                url=_versioned(self.photo_url(shot.id), shot.version), item_id=shot.id
            )
            for shot in item.frames
        ]

    async def approve(
        self, proposal_id: int, decision: dict[str, Any] | None = None
    ) -> tuple[Proposal, list[str]]:
        """Zapisz jedną propozycję przez zwykły `IntakeCommitter`.

        `decision` is the person's answer to "similar part" (ADR-036):
        `{"merge_into": ref}` or `{"force_new": True}`.
        """
        proposal = await self.store.get(proposal_id)
        if decision:
            merge_into = str(decision.get("merge_into") or "").strip()
            force_new = bool(decision.get("force_new"))
            if merge_into or force_new:
                payload = {**proposal.payload, "merge_into": merge_into, "force_new": force_new and not merge_into}
                proposal = replace(proposal, payload=payload)
        if proposal.status != "pending":
            raise ProposalError(
                f"Propozycja {proposal_id} jest już {proposal.status} — "
                "nie zapisuję drugi raz"
            )
        # Zabranie PRZED zapisem, nie po. Sprawdzenie stanu i zapis to dwie
        # chwile, a między nimi zmieściło się drugie dotknięcie ✓ — część
        # dostała wtedy dwa stany po jednej sztuce (zmierzone na instancji).
        if not await self.store.claim(proposal_id):
            raise ProposalError(
                f"Propozycja {proposal_id} jest właśnie zapisywana albo już "
                "zapisana — drugie kliknięcie nic nie dokłada."
            )

        try:
            return await self._write(proposal_id, proposal)
        except Exception:
            # Cokolwiek poszło nie tak, propozycja musi wrócić do ruchu —
            # inaczej zostałaby zabrana na zawsze i nie dałoby się ponowić.
            await self.store.release(proposal_id)
            raise

    async def _write(
        self, proposal_id: int, proposal: Proposal
    ) -> tuple[Proposal, list[str]]:
        item = await self.queue.get(proposal.item_id)
        if item.kind == "order" and (item.delivery or "in_transit") != "arrived":
            raise ProposalError(
                "Zamówienie jest jeszcze w drodze — oznacz je jako dostarczone, "
                "a potem zatwierdzaj. Magazyn nie liczy tego, czego nie ma na stole."
            )
        try:
            spec = PartSpec.from_dict(proposal.payload)
        except CommitError as exc:
            raise ProposalError(str(exc)) from exc

        wanted = str(proposal.payload.get("location") or "").strip()
        hint = (item.location_hint or "").strip()
        photos = self.photos_for(item)
        cell_photo = str(proposal.payload.get("cell_photo") or "")
        if cell_photo.startswith("/api/intake/"):
            # A whole-box photo (P8.11): the compartment's own crop first, then
            # the uncut photo of the box.
            base = self.photo_url(item.id).split("/api/intake/", 1)[0]
            photos = [SourcePhoto(url=base + cell_photo, item_id=item.id), *photos]
        own = str(proposal.payload.get("photo_file") or "")
        if own and self.line_photo_url is not None:
            photos = [
                SourcePhoto(
                    url=self.line_photo_url(proposal_id, Path(own).stem),
                    item_id=proposal.item_id,
                ),
                *photos,
            ]
        # An order document is not a bag: each line carries its own bag
        # number, given when the proposal was made (ADR-042).
        label = (
            str(proposal.payload.get("label") or "")
            if item.kind == "order"
            else item.label
        )
        if item.recovery and not item.recovery.get("bag"):
            # Sztuka z odzysku (ADR-027) trafia tam, gdzie leży naprawdę —
            # do przegródki tymczasowej. Pudełko docelowe wybiera się dopiero
            # przy odkładaniu, więc `location` z propozycji tu nie obowiązuje.
            from ..recovery import ensure_slot

            wanted = ""
            await ensure_slot(self.committer.store, hint)

        try:
            plan = await self.committer.plan(
                [spec], wanted or hint, photos=photos, label=label
            )
        except CommitError as exc:
            # Podpowiedź z telefonu to plan użytkownika, nie stan bazy
            # (ADR-017) — rejestrujemy bez przypisania, zamiast odmawiać.
            if wanted or not hint or (item.recovery and not item.recovery.get("bag")):
                raise ProposalError(str(exc)) from exc
            plan = await self.committer.plan(
                [spec], "", photos=photos, label=label
            )

        if plan.undecided:
            candidates = "; ".join(
                f"{part.name} ({part.ref})" for part in plan.undecided[0].similar
            )
            raise ProposalError(
                f"„{proposal.name}” ma w bazie części podobne, a nie takie same: "
                f"{candidates}. Wybierz: to ta sama część albo nowa część.",
                similar=[
                    {"ref": part.ref, "id": part.id, "name": part.name}
                    for part in plan.undecided[0].similar
                ],
            )

        try:
            refs = await self.committer.execute(plan)
        except CommitError as exc:
            raise ProposalError(str(exc)) from exc

        refs += await self._attach_measurement(item, proposal, plan, refs)
        if item.kind == "order":
            await self._order_line(proposal, plan)
        await self._attach_rating(item, plan, refs)
        await self._remember_box_hint(item, refs, proposal.payload)
        await self._extra_fields(item, proposal, plan)
        approved = await self.store.decide(proposal_id, "approved", refs=refs)
        await self._close_item_if_done(proposal.item_id)
        return approved, refs

    async def _extra_fields(self, item: IntakeItem, proposal: Proposal, plan: Any) -> None:
        """Stage 5: `fields` of the payload (manufacturer, package, mount, links)
        go to a NEW part through the Warsztat edit path, then the assistant is
        asked to fill in the rest when the payload says `enrich_after`. The part
        and its stock are written already, so a failure is a warning, not an undo.
        A payload without these keys does nothing here."""
        planned = plan.parts[0] if len(plan.parts) == 1 else None
        part = (planned.existing_part or planned.created) if planned else None
        if part is None:
            return
        created = planned.existing_part is None
        self.written.append({"part_id": part.id, "created": created, "direct": None})
        if not created:
            return
        fields = proposal.payload.get("fields")
        if isinstance(fields, dict) and fields:
            from ..warsztat_edit import update_fields

            try:
                await update_fields(
                    self.committer.store,
                    part.id,
                    {k: v for k, v in fields.items() if k in FIELD_KEYS},
                )
            except Exception as exc:  # noqa: BLE001 — the part is there, the fields are extra
                logger.warning("fields of proposal %s: %s", proposal.id, exc)
                self.warnings.append(f"{proposal.name}: pola nie zapisane — {exc}")
        if proposal.payload.get("enrich_after") and self.after_direct is not None:
            try:
                answer = await self.after_direct(part.id, proposal.payload, item)
            except Exception as exc:  # noqa: BLE001 — the part is there, the job is extra
                logger.warning("after_direct %s: %s", proposal.id, exc)
                self.warnings.append(f"Zlecenie dla asystenta nie powstało — {exc}")
            else:
                self.warnings += list((answer or {}).get("warnings") or [])
                self.written[-1]["direct"] = answer or {}

    async def _order_line(self, proposal: Proposal, plan: Any) -> None:
        """Shop, its number and price to the part (ADR-042). The stock is
        written already, so a failure here is a warning, not an undo."""
        if self.after_order_line is None or not plan.parts:
            return
        planned = plan.parts[0]
        part = planned.existing_part or planned.created
        if part is None:
            return
        try:
            self.warnings += await self.after_order_line(
                part.id, proposal.payload, planned.existing_part is None
            )
        except Exception as exc:  # noqa: BLE001 — see the docstring
            logger.warning("order line %s: %s", proposal.id, exc)
            self.warnings.append(str(exc))

    async def _remember_box_hint(
        self, item: IntakeItem, refs: list[str], payload: dict[str, Any] | None = None
    ) -> None:
        """The box the assistant named at recognition becomes the part's
        sorting proposal when it stays loose (ADR-038). A hint is help, not a
        condition: a failure here never undoes the approval."""
        from ..sorting import remember_box_hint

        # An order document: each line names its own box. The parcel-wide
        # hint would send transistors into the resistor box (seen on the
        # first real order, ADR-042).
        hint = item.box_hint or (item.recovery or {}).get("box_hint") or ""
        if item.kind == "order":
            hint = str((payload or {}).get("box_hint") or "")
        part_ids = sorted({int(r.split("/")[1]) for r in refs if r.startswith("part/")})
        if not hint or not part_ids:
            return
        try:
            await remember_box_hint(
                self.committer.store, part_ids, hint, "podpowiedź z rozpoznania"
            )
        except Exception:  # noqa: BLE001 — see the docstring
            logger.warning("box hint for item %s not kept", item.id, exc_info=True)

    async def _attach_rating(
        self, item: IntakeItem, plan: Any, refs: list[str]
    ) -> None:
        """Ocena przydatności (ADR-028) do części — tylko przy jednej części na
        pozycji, bo ocena opisuje tę jedną rzecz. Błąd nie cofa zapisu części."""
        rating = item.effective_rating
        if not rating or len(plan.parts) != 1:
            return
        from ..rating import write as write_rating

        part = plan.parts[0].existing_part or plan.parts[0].created
        if part is None:
            return
        try:
            await write_rating(self.committer.store, part.id, rating)
        except Exception as exc:  # noqa: BLE001 — the part is there, the rating is extra
            logger.warning("Ocena przy #%s nie zapisana: %s", item.id, exc)

    async def _attach_measurement(
        self, item: IntakeItem, proposal: Proposal, plan: Any, refs: list[str]
    ) -> list[str]:
        """Zapisz pomiar testerem jako parametry części (ADR-023).

        Tylko pozycja z jedną propozycją: pomiar opisuje jeden element
        w podstawce, a przy zdjęciu grupowym (#72) nie wiadomo, którego.
        Nowa część dostaje pomiar zawsze; istniejąca — tylko wtedy, gdy nie ma
        jeszcze grupy „Pomiar testerem” (pierwszy pomiar zostaje, kolejne
        zakupy tej samej części nie dokładają kompletu za kompletem).
        Błąd zapisu parametrów nie cofa części: stan magazynu ma większą wartość.
        """
        if not item.measurement:
            return []
        siblings = await self.store.list(item_id=item.id)
        if len(siblings) != 1:
            logger.info(
                "Pomiar przy #%s pominięty: %s propozycji", item.id, len(siblings)
            )
            return []
        return await attach_measurement(
            self.committer.store,
            plan,
            item.measurement,
            self.schematic_url,
            item_id=item.id,
        )

    async def reject(self, proposal_id: int, note: str = "") -> Proposal:
        """Wyrzuć propozycję. Powód jest opcjonalny — inaczej niż przy
        odrzuceniu całej pozycji, gdzie zdjęcie zostaje jako dowód."""
        rejected = await self.store.decide(
            proposal_id, "rejected", note=note.strip() or None
        )
        await self._close_item_if_done(rejected.item_id)
        return rejected

    async def reanalyse(self, item_id: int, note: str) -> Any:
        """"Analyse again" on a proposal (2026-11-24): the item's waiting
        proposals step aside, the person's note joins the item, and the item
        is asked for recognition again. The assistant skips items with a
        waiting proposal, so without the first step a new request did nothing.
        The item stays open — this is not a rejection of the thing."""
        pending = await self.store.list(item_id=item_id, status="pending")
        before = "; ".join(p.name for p in pending if p.name)
        lines = []
        if note.strip():
            lines.append(f"Poprawka człowieka do ponownej analizy: {note.strip()}")
        if before:
            lines.append(f"Poprzednia propozycja asystenta (do poprawy): {before}")
        await self.queue.append_note(item_id, "\n".join(lines))
        for proposal in pending:
            await self.store.decide(proposal.id, "rejected", note="ponowna analiza")
        return await self.queue.request_recognition(item_id, wanted=True)

    async def approve_item(self, item_id: int) -> tuple[list[Proposal], list[str]]:
        """Zatwierdź wszystkie oczekujące propozycje pozycji, po kolei.

        Pojedynczo, nie hurtem: deduplikacja każdej kolejnej części widzi
        wtedy to, co powstało chwilę wcześniej. Przy zdjęciu grupowym
        (#72) sąsiednie płytki bywają podobne, a plan policzony raz na
        początku nie wiedziałby o pierwszej z nich.
        """
        pending = await self.store.list(item_id=item_id, status="pending")
        if not pending:
            raise ProposalError(
                f"Pozycja {item_id} nie ma propozycji czekających na decyzję"
            )
        done: list[Proposal] = []
        refs: list[str] = []
        for proposal in pending:
            approved, created = await self.approve(proposal.id)
            done.append(approved)
            refs += created
        return done, refs

    async def _close_item_if_done(self, item_id: int) -> None:
        """Gdy nie została żadna propozycja do decyzji — domknij pozycję.

        Zatwierdzone części dają `committed` razem ze śladem `partdb_refs`;
        same odrzucenia dają `rejected`, bo nic nie weszło do magazynu.
        Bez tego pozycja wisiałaby w „Czeka" po zamknięciu wszystkich jej
        propozycji i prosiła o rozpoznanie rzeczy już rozliczonej.
        """
        if await self.store.list(item_id=item_id, status="pending"):
            return

        item = await self.queue.get(item_id)
        if item.status in ("committed", "rejected"):
            return

        approved = await self.store.list(item_id=item_id, status="approved")
        if not approved:
            await self.queue.reject(
                item_id,
                "Wszystkie propozycje odrzucone — nic nie weszło do magazynu.",
            )
            return

        refs: list[str] = []
        for proposal in approved:
            refs += proposal.partdb_refs or []
        await self.queue.commit(
            item_id,
            result=[
                {
                    "name": proposal.name,
                    "amount": proposal.payload.get("amount", 1),
                    "needs_review": bool(proposal.payload.get("needs_review")),
                }
                for proposal in approved
            ],
            partdb_refs=refs,
        )
