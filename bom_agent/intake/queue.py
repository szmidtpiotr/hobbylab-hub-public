"""Kolejka intake — trwała i asynchroniczna (06-intake).

Fotografujesz w sobotę przy sortowaniu, przetwarzasz z agentem w niedzielę.
Telefon nigdy nie czeka na agenta, więc kolejka musi przeżyć restart
kontenera i wyłączenie telefonu.

Stany: `pending` → `processing` → `committed` albo `rejected`.
Zdjęcia odrzucone **zostają na dysku** — najczęstszą przyczyną odrzucenia
jest nieczytelne ujęcie, a wtedy chcesz zobaczyć, co poszło nie tak, zanim
zrobisz drugie.

Pozycja może mieć **kilka ujęć** (#66): moduł fotografuje się z wierzchu,
od spodu i z bliska na sitodruk, a to nadal jeden element. Dodatkowe ujęcia
są wierszami wskazującymi na pozycję główną (`parent_id`) i nigdy nie
pokazują się osobno — inaczej trzy zdjęcia jednego modułu skończyłyby się
trzema zapisami i potrójnym stanem w magazynie.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .. import measurement as meas
from ..db import Database

Kind = Literal["photo", "voice", "manual", "order"]

# Numer rzeczy z kolejki, pisany na torebce: „P367" (patrz `IntakeItem.label`).
LABEL_PREFIX = "P"
LABEL_RE = re.compile(rf"^{LABEL_PREFIX}(\d+)$", re.IGNORECASE)


def label_of(item_id: int) -> str:
    return f"{LABEL_PREFIX}{item_id}"
IntakeStatus = Literal["pending", "processing", "committed", "rejected"]

KINDS: tuple[Kind, ...] = ("photo", "voice", "manual", "order")
DELIVERY = ("in_transit", "arrived")
STATUSES: tuple[IntakeStatus, ...] = ("pending", "processing", "committed", "rejected")


class IntakeError(RuntimeError):
    """Operacja na kolejce jest niedozwolona albo pozycja nie istnieje."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Shot:
    """Jedno ujęcie pozycji: zdjęcie główne albo dołożone przyciskiem `+`."""

    id: int
    payload_path: str

    @property
    def version(self) -> str:
        """Nazwa pliku ujęcia — rozróżnia zdjęcia o tym samym numerze pozycji."""
        return Path(self.payload_path).stem

    @property
    def url(self) -> str:
        # `v` = nazwa pliku: numer pozycji bywa użyty ponownie po skasowaniu
        # ostatniej, a przeglądarka trzyma miniaturę dobę (Cache-Control).
        return f"/api/intake/{self.id}/photo?v={Path(self.payload_path).stem}"


@dataclass(frozen=True)
class IntakeItem:
    id: int
    kind: Kind
    status: IntakeStatus
    created_at: str
    payload_path: str | None = None
    payload_text: str | None = None
    location_hint: str | None = None
    result: dict[str, Any] | list[Any] | None = None
    partdb_refs: list[str] | None = None
    note: str | None = None
    processed_at: str | None = None
    parent_id: int | None = None
    # „Rozpoznaj to" wciśnięte na telefonie (#74). Automat bierze wyłącznie
    # oznaczone pozycje — patrz ADR-021.
    recognize_requested_at: str | None = None
    # Numer z torebki z licznika `label_seq` (migracja 6). Pozycje sprzed
    # licznika go nie mają — ich torebki dostały numer wstecz w Part-DB.
    label_no: int | None = None
    # Pomiar elementu dołączony do zdjęcia (ADR-026): wynik ic-testera
    # (`part`, `pins`, `values`, `summary`, `tester_id`, `ts` — patrz
    # `measurement.py`). Starsze pozycje mogą mieć format LCR-T4 z ADR-023
    # (`type`, `lines`, `values`). Agent czyta go razem z obrazem,
    # a zatwierdzenie zapisuje go jako parametry nowej części.
    measurement: dict[str, Any] | None = None
    # Sztuka wylutowana z płytki (ADR-027): `slot` (przegródka tymczasowa),
    # `photo`/`k` (źródło w Kadrze), `board` i wstępny opis z analizy płytki
    # (`name`, `mpn`, `package`, `why`, `notes`, `uncertain`, `qty`).
    recovery: dict[str, Any] | None = None
    # Pudełko docelowe zaproponowane przez agenta (migracja 8).
    box_hint: str | None = None
    # Liczba sztuk podana przez człowieka (migracja 9).
    qty: int | None = None
    # Shape of that quantity (migration 15): None = exact, 'approx', 'some'.
    qty_kind: str | None = None
    # Ocena przydatności z rozpoznania (ADR-028), zapis przy zatwierdzeniu.
    rating: dict[str, Any] | None = None
    # Supplier record picked by the person when adding by hand (migration 11).
    supplier: dict[str, Any] | None = None
    # Order number read from a supplier order document (ADR-042, migration
    # 12) — the same document uploaded twice must not double the stock.
    order_ref: str | None = None
    # The person's own name for an order document (migration 14).
    order_name: str | None = None
    # 'in_transit' | 'arrived' for an order document (migration 13).
    delivery: str | None = None
    # P8.11 (migration 17): the photo shows a whole box with compartments —
    # `{box_id, corners, corners_set, shot, set_at}` (intake/whole_box.py).
    whole_box: dict[str, Any] | None = None
    # Wszystkie ujęcia tej pozycji, główne jako pierwsze. Wypełnia je
    # kolejka przy odczycie — `from_row` widzi tylko jeden wiersz.
    shots: tuple[Shot, ...] = ()

    @property
    def effective_qty(self) -> int | None:
        """Sztuki podane przez człowieka — w Warsztacie albo przy odzysku (Kadr)."""
        if self.qty:
            return self.qty
        rec_qty = (self.recovery or {}).get("qty")
        return int(rec_qty) if rec_qty else None

    @property
    def qty_unknown(self) -> bool:
        """The person said "about N" or "there is some": the stock is not counted."""
        return self.qty_kind in ("approx", "some")

    @property
    def effective_rating(self) -> dict[str, Any] | None:
        """Ocena z rozpoznania, a gdy jej nie ma — z analizy płytki w Kadrze."""
        if self.rating:
            return self.rating
        rec = self.recovery or {}
        if rec.get("stars"):
            return {"stars": rec["stars"], "why": rec.get("rating_why") or "",
                    "project": rec.get("project") or ""}
        return None

    @property
    def label(self) -> str:
        """Numer rzeczy do napisania na torebce albo kuwecie — „P612".

        Pozycja dostaje go w chwili dodania, zanim agent cokolwiek rozpozna,
        więc rzecz da się opisać od razu przy stole. Przy zatwierdzeniu numer
        idzie do komentarza stanu w Part-DB (`commit.py`), a Warsztat
        znajduje część po nim. Litera odróżnia go od numeru części („#126"):
        jedna pozycja może dać kilka części albo dołożyć stan do istniejącej,
        więc te dwa numery się nie pokrywają. Pusty, gdy pozycja powstała
        przed licznikiem.
        """
        return label_of(self.label_no) if self.label_no else ""

    @property
    def frames(self) -> tuple[Shot, ...]:
        """Ujęcia tej pozycji — a przy zwykłym, pojedynczym zdjęciu ono samo.

        Konsumenci pytają o to zamiast o `payload_path`, żeby jedna rzecz
        sfotografowana raz i sfotografowana czterokrotnie obsługiwała się
        tym samym kodem.
        """
        if self.shots:
            return self.shots
        if self.kind == "photo" and self.payload_path:
            return (Shot(id=self.id, payload_path=self.payload_path),)
        return ()

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> IntakeItem:
        return cls(
            id=row["id"],
            kind=row["kind"],
            status=row["status"],
            created_at=row["created_at"],
            payload_path=row["payload_path"],
            payload_text=row["payload_text"],
            location_hint=row["location_hint"],
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            partdb_refs=json.loads(row["partdb_refs"]) if row["partdb_refs"] else None,
            note=row["note"],
            processed_at=row["processed_at"],
            parent_id=row["parent_id"],
            recognize_requested_at=row["recognize_requested_at"],
            label_no=row.get("label_no"),
            measurement=(
                json.loads(row["measurement_json"])
                if row.get("measurement_json")
                else None
            ),
            recovery=(
                json.loads(row["recovery_json"]) if row.get("recovery_json") else None
            ),
            box_hint=row.get("box_hint"),
            qty=row.get("qty"),
            qty_kind=row.get("qty_kind"),
            rating=json.loads(row["rating_json"]) if row.get("rating_json") else None,
            supplier=(
                json.loads(row["supplier_json"]) if row.get("supplier_json") else None
            ),
            order_ref=row.get("order_ref"),
            order_name=row.get("order_name"),
            delivery=row.get("delivery"),
            whole_box=(
                json.loads(row["whole_box_json"]) if row.get("whole_box_json") else None
            ),
        )

    def part_records(self) -> list[dict[str, Any]]:
        """Części powstałe z tej pozycji: nazwa + numer rekordu w Part-DB (#69).

        Nazwa jest w `result` — to, co agent rozpoznał. IRI utworzonych części
        siedzą w `partdb_refs` obok kategorii i stanów; wyławiamy z nich te
        wskazujące na rekord części (`…/parts/N`).

        Numer doklejamy tylko wtedy, gdy liczba nowych części zgadza się
        z liczbą nazw. Pozycja, w której część *scalono* w istniejącą, nie ma
        w tym zapisie własnego rekordu części — wtedy zgadywanie po kolejności
        podpięłoby link do złej części, więc zostaje sama nazwa (i tak to po
        niej poznajesz rzecz). Link buduje warstwa web z publicznego adresu
        Part-DB.
        """
        names = [
            record["name"]
            for record in (self.result or [])
            if isinstance(record, dict) and record.get("name")
        ]
        part_ids: list[int] = []
        for ref in self.partdb_refs or []:
            # A Part-DB address before the switch, ours (`part/7`) after.
            match = re.search(r"(?:^|/)parts?/(\d+)$", str(ref))
            if match:
                part_ids.append(int(match.group(1)))

        aligned = len(part_ids) == len(names)
        return [
            {"name": name, "part_id": part_ids[i] if aligned else None}
            for i, name in enumerate(names)
        ]

    def as_dict(self) -> dict[str, Any]:
        data = {
            "id": self.id,
            "label": self.label,
            "kind": self.kind,
            "status": self.status,
            "created_at": self.created_at,
            "location_hint": self.location_hint,
            "payload_text": self.payload_text,
            "note": self.note,
            "processed_at": self.processed_at,
            "result": self.result,
            "partdb_refs": self.partdb_refs,
            "recognize_requested_at": self.recognize_requested_at,
            "measurement": self.measurement,
            "recovery": self.recovery,
            "box_hint": self.box_hint or (self.recovery or {}).get("box_hint"),
            "qty": self.effective_qty,
            "qty_kind": self.qty_kind,
            "rating": self.effective_rating,
            "supplier": self.supplier,
            "order_ref": self.order_ref,
            # Nazwy powstałych części z linkiem do rekordu — archiwum PWA (#69)
            # pokazuje „HC-SR04 → Part-DB", nie surowy numer rekordu.
            "created_parts": self.part_records(),
            # P8.11: the raw whole-box mark; the web layer adds the box code.
            "whole_box": (
                {"box_id": self.whole_box.get("box_id"),
                 "corners_set": bool(self.whole_box.get("corners_set"))}
                if self.whole_box
                else None
            ),
        }
        # Ścieżka na dysku serwera nie mówi nic klientowi i niepotrzebnie
        # zdradza układ katalogów — PWA dostaje adres podglądu.
        if self.kind == "photo":
            stem = Path(self.payload_path).stem if self.payload_path else ""
            data["photo_url"] = f"/api/intake/{self.id}/photo?v={stem}"
            data["shots"] = [{"id": shot.id, "url": shot.url} for shot in self.frames]
        if self.kind == "order":
            stem = Path(self.payload_path).stem if self.payload_path else ""
            data["document_url"] = f"/api/intake/{self.id}/document?v={stem}"
            data["document_name"] = self.payload_text or ""
            data["order_name"] = self.order_name or ""
            data["delivery"] = self.delivery or "in_transit"
        return data


class IntakeQueue:
    """Operacje na kolejce. Cała wiedza o stanach siedzi tutaj."""

    def __init__(self, db: Database, photo_dir: Path | str):
        self.db = db
        self.photo_dir = Path(photo_dir)

    # --- zapis -------------------------------------------------------------

    async def add_photo(
        self,
        content: bytes,
        *,
        suffix: str = ".jpg",
        location_hint: str | None = None,
        parent_id: int | None = None,
        recovery: dict[str, Any] | None = None,
    ) -> IntakeItem:
        """Zapisz zdjęcie na dysku i dopisz pozycję do kolejki.

        `recovery` = sztuka z odzysku (ADR-027); `location_hint` jest wtedy
        przegródką tymczasową, w której leży.

        Plik ląduje na dysku, nie w bazie: zdjęcia z telefonu to megabajty,
        a SQLite ma trzymać kolejkę, nie magazyn plików.

        `parent_id` dokłada **kolejne ujęcie tej samej rzeczy** (#66) zamiast
        nowej pozycji. Zwracana jest wtedy pozycja główna, bo to ona jest
        elementem — ujęcie samo w sobie niczym nie jest.
        """
        if not content:
            raise IntakeError("Puste zdjęcie — nie ma czego kolejkować")

        parent = await self._resolve_parent(parent_id) if parent_id else None

        self.photo_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        path = self.photo_dir / f"{stamp}{suffix}"
        path.write_bytes(content)

        # Ujęcie dziedziczy lokalizację pozycji głównej: opisuje tę samą
        # rzecz, więc druga podpowiedź mogłaby się z pierwszą kłócić.
        hint = parent.location_hint if parent else _clean(location_hint)

        if parent:
            # Dodatkowe ujęcie to ta sama torebka — bez nowego numeru.
            await self.db.aexecute(
                "INSERT INTO intake_item"
                " (kind, payload_path, location_hint, created_at, parent_id)"
                " VALUES ('photo', ?, ?, ?, ?)",
                (str(path), hint, _now(), parent.id),
            )
            return await self.get(parent.id)
        item_id = await self.db.ainsert_labelled(
            "INSERT INTO intake_item"
            " (kind, payload_path, location_hint, created_at, recovery_json, label_no)"
            " VALUES ('photo', ?, ?, ?, ?, ?)",
            (
                str(path),
                hint,
                _now(),
                json.dumps(recovery, ensure_ascii=False) if recovery else None,
            ),
        )
        return await self.get(item_id)

    async def update_recovery(self, item_id: int, recovery: dict[str, Any] | None) -> IntakeItem:
        """Nadpisz dane odzysku pozycji (ADR-027): ilość po dołożeniu sztuki,
        nazwa pudełka podpowiedziana przez agenta."""
        await self.db.aexecute(
            "UPDATE intake_item SET recovery_json = ? WHERE id = ?",
            (json.dumps(recovery, ensure_ascii=False) if recovery else None, item_id),
        )
        return await self.get(item_id)

    async def set_qty(
        self, item_id: int, qty: int | None, kind: str | None = None
    ) -> IntakeItem:
        """Ile sztuk tej rzeczy — podane przy dodawaniu. Pusta/0 = nie podano.

        `kind` (stage 5): 'exact' (counted — the default shape, stored as
        NULL), 'approx' (about `qty`, a number is required) or 'some' (there is
        some; `qty` is dropped). Left out, the stored kind is not touched."""
        if kind is not None and kind not in ("exact", "approx", "some"):
            raise IntakeError(f"Nieznana postać ilości: {kind!r}")
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — ilość podaje się "
                "temu, co jeszcze czeka"
            )
        value = int(qty) if qty and kind != "some" else None
        if value is not None and not 1 <= value <= 100000:
            raise IntakeError("Ilość ma być liczbą od 1 wzwyż")
        if kind == "approx" and value is None:
            raise IntakeError("Podaj liczbę — „około” bez liczby nic nie mówi")
        if kind is None:
            await self.db.aexecute(
                "UPDATE intake_item SET qty = ? WHERE id = ?", (value, item.id)
            )
        else:
            await self.db.aexecute(
                "UPDATE intake_item SET qty = ?, qty_kind = ? WHERE id = ?",
                (value, None if kind == "exact" else kind, item.id),
            )
        if item.recovery and value:
            await self.update_recovery(item.id, {**item.recovery, "qty": value})
        return await self.get(item.id)

    async def set_rating(self, item_id: int, rating: dict[str, Any] | None) -> IntakeItem:
        await self.db.aexecute(
            "UPDATE intake_item SET rating_json = ? WHERE id = ?",
            (json.dumps(rating, ensure_ascii=False) if rating else None, item_id),
        )
        return await self.get(item_id)

    async def set_supplier(
        self, item_id: int, supplier: dict[str, Any] | None
    ) -> IntakeItem:
        """Remember the supplier record the person picked (adding by hand)."""
        value = json.dumps(supplier, ensure_ascii=False) if supplier else None
        await self.db.aexecute(
            "UPDATE intake_item SET supplier_json = ? WHERE id = ?", (value, item_id)
        )
        return await self.get(item_id)

    async def set_box_hint(self, item_id: int, text: str) -> IntakeItem:
        """Pudełko docelowe od agenta — pokazywane przy zatwierdzaniu i odkładaniu."""
        await self.db.aexecute(
            "UPDATE intake_item SET box_hint = ? WHERE id = ?",
            ((text or "").strip()[:80] or None, item_id),
        )
        return await self.get(item_id)

    async def get_by_label(self, label: str) -> IntakeItem | None:
        """Pozycja po numerze z torebki („P676") — tak stan Part-DB wskazuje
        pozycję, z której powstał (komentarz stanu = numer)."""
        match = re.fullmatch(rf"{LABEL_PREFIX}(\d+)", (label or "").strip())
        if not match:
            return None
        row = await self.db.aquery_one(
            "SELECT id FROM intake_item WHERE label_no = ? AND parent_id IS NULL",
            (int(match.group(1)),),
        )
        return await self.get(row["id"]) if row else None

    async def recovery_items(self, *, open_only: bool = True) -> list[IntakeItem]:
        """Pozycje z odzysku (ADR-027). `open_only` = jeszcze nierozstrzygnięte
        (stan 2: leżą w przegródce tymczasowej i czekają na weryfikację)."""
        sql = (
            "SELECT * FROM intake_item WHERE parent_id IS NULL"
            " AND recovery_json IS NOT NULL"
        )
        if open_only:
            sql += " AND status IN ('pending', 'processing')"
        rows = await self.db.aquery(sql + " ORDER BY id")
        return await self._with_shots([IntakeItem.from_row(row) for row in rows])

    async def append_note(self, item_id: int, text: str) -> IntakeItem:
        """Add a paragraph to what the assistant reads with the item — the
        photo note, or the description of a typed item. For "analyse again"
        on a proposal (2026-11-24): the person's correction joins what was
        there, nothing is lost."""
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — "
                "notatkę dopisuje się do tego, co jeszcze czeka"
            )
        text = text.strip()
        if text:
            joined = f"{(item.payload_text or '').rstrip()}\n\n{text}".strip()
            await self.db.aexecute(
                "UPDATE intake_item SET payload_text = ? WHERE id = ?", (joined, item.id)
            )
        return await self.get(item.id)

    async def set_photo_note(self, item_id: int, text: str) -> IntakeItem:
        """Dopisz do zdjęcia notatkę użytkownika — np. „BC557, 10 szt".

        Zdjęcie nie mówi, ile sztuk leży w woreczku ani co jest pod naklejką,
        a użytkownik to wie, trzymając rzecz w ręce (#75). Notatka trafia do
        `payload_text`, które przy zdjęciu było puste; agent czyta ją razem
        z obrazem. Pusty tekst kasuje notatkę.

        Notatka wchodzi na pozycję główną, tak jak zlecenie rozpoznania:
        ujęcie nie jest osobną rzeczą.
        """
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.kind != "photo":
            raise IntakeError(
                f"Pozycja {item.id} to {item.kind} — jej treść jest opisem, "
                "notatkę dopisuje się do zdjęć"
            )
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — "
                "notatkę dopisuje się do tego, co jeszcze czeka"
            )
        await self.db.aexecute(
            "UPDATE intake_item SET payload_text = ? WHERE id = ?",
            (text.strip() or None, item.id),
        )
        return await self.get(item.id)

    async def set_measurement(
        self, item_id: int, measurement: dict[str, Any] | None
    ) -> IntakeItem:
        """Dołącz do zdjęcia pomiar z ic-testera (ADR-026). `None` kasuje.

        Te same zasady co notatka: pomiar opisuje rzecz, więc trafia na pozycję
        główną, i tylko do tego, co jeszcze czeka. Zapisujemy wyłącznie pola,
        które coś znaczą dla rozpoznania i dla Part-DB (`measurement.from_tester`)
        — reszta odpowiedzi testera (czas trwania, język) jest jego sprawą.
        Stary format z linijkami (LCR-T4) już nie wchodzi: tamtego testera
        intake nie używa.
        """
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.kind != "photo":
            raise IntakeError(
                f"Pozycja {item.id} to {item.kind} — pomiar dołącza się do zdjęć"
            )
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — "
                "pomiar dołącza się do tego, co jeszcze czeka"
            )
        stored: str | None = None
        if measurement:
            if not meas.is_structured(measurement):
                raise IntakeError(
                    "To nie jest pomiar z ic-testera (brak pola part) — "
                    "zmierz element jeszcze raz"
                )
            clean = meas.from_tester(measurement)
            if not clean["ok"]:
                raise IntakeError("Pomiar bez wyniku — nie ma czego dołączyć")
            stored = json.dumps(clean, ensure_ascii=False)
        await self.db.aexecute(
            "UPDATE intake_item SET measurement_json = ? WHERE id = ?",
            (stored, item.id),
        )
        return await self.get(item.id)

    async def set_location_hint(self, item_id: int, text: str) -> IntakeItem:
        """Wskaż pudełko, do którego rzecz trafi po zatwierdzeniu (#77).

        Użytkownik wie, gdzie odłoży część, zanim agent ją rozpozna — a bez
        tego każda nowa część lądowała w „Bez pudła" i trzeba ją było
        przypisywać drugi raz. To podpowiedź, nie stan bazy (ADR-017):
        przy zatwierdzaniu nieznane pudełko kończy się zapisem bez
        lokalizacji, nie odmową. Pusty tekst kasuje podpowiedź.

        Podpowiedź wchodzi na pozycję główną, tak jak notatka.
        """
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — "
                "pudełko wskazuje się temu, co jeszcze czeka"
            )
        await self.db.aexecute(
            "UPDATE intake_item SET location_hint = ? WHERE id = ?",
            (_clean(text), item.id),
        )
        return await self.get(item.id)

    async def set_whole_box(
        self, item_id: int, value: dict[str, Any] | None
    ) -> IntakeItem:
        """Mark the photo as a whole box (P8.11) or clear the mark (`None`).
        On the main item, like the note; only while it waits. The caller
        checks the box, the corners and the recognition lock (whole_box.py)."""
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — "
                "pudełko wskazuje się temu, co jeszcze czeka"
            )
        await self.db.aexecute(
            "UPDATE intake_item SET whole_box_json = ? WHERE id = ?",
            (json.dumps(value, ensure_ascii=False) if value else None, item.id),
        )
        return await self.get(item.id)

    async def _resolve_parent(self, parent_id: int) -> IntakeItem:
        """Sprawdź, czy do tej pozycji wolno dołożyć ujęcie."""
        parent = await self.get(parent_id)
        # Ujęcie dołożone do ujęcia to nadal ta sama rzecz — wchodzi pod
        # pozycję główną, zamiast budować drzewo, którego nikt nie chce.
        if parent.parent_id is not None:
            parent = await self.get(parent.parent_id)
        if parent.kind != "photo":
            raise IntakeError(
                f"Pozycja {parent.id} to {parent.kind}, nie zdjęcie — "
                "nie ma do czego dokładać ujęcia"
            )
        if parent.status != "pending":
            raise IntakeError(
                f"Pozycja {parent.id} jest w stanie {parent.status!r} — "
                "ujęcia dokłada się tylko do pozycji czekającej na rozpoznanie"
            )
        return parent

    async def add_order(
        self,
        content: bytes,
        *,
        suffix: str,
        filename: str = "",
        delivery: str = "in_transit",
    ) -> IntakeItem:
        """A supplier order document (ADR-042): an invoice, a packing list or
        a screenshot of the order. Stored next to the photos; the original
        file name goes to `payload_text` so the list can show it.

        No bag number here: the document is not a bag. Every approved line
        takes its own number (`Database.allocate_label`)."""
        if not content:
            raise IntakeError("Pusty plik — nie ma czego kolejkować")
        self.photo_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        path = self.photo_dir / f"order-{stamp}{suffix}"
        path.write_bytes(content)
        name = Path(filename or "").name.strip()[:120] or path.name
        if delivery not in DELIVERY:
            raise IntakeError(f"Nieznany stan dostawy: {delivery!r}")
        item_id = await self.db.aexecute(
            "INSERT INTO intake_item (kind, payload_path, payload_text, created_at,"
            " delivery) VALUES ('order', ?, ?, ?, ?)",
            (str(path), name, _now(), delivery),
        )
        return await self.get(item_id)

    async def same_document(self, content: bytes) -> IntakeItem | None:
        """An order document with exactly these bytes already in the queue
        and not thrown away — the same PDF uploaded twice."""
        rows = await self.db.aquery(
            "SELECT * FROM intake_item WHERE kind = 'order' AND status != 'rejected'"
            " ORDER BY id"
        )
        for row in rows:
            path = Path(row["payload_path"] or "")
            try:
                if path.is_file() and path.stat().st_size == len(content):
                    if path.read_bytes() == content:
                        return IntakeItem.from_row(row)
            except OSError:
                continue
        return None

    async def set_delivery(self, item_id: int, delivery: str) -> IntakeItem:
        item = await self.get(item_id)
        if item.kind != "order":
            raise IntakeError(f"Pozycja {item_id} nie jest zamówieniem")
        if delivery not in DELIVERY:
            raise IntakeError(f"Nieznany stan dostawy: {delivery!r}")
        await self.db.aexecute(
            "UPDATE intake_item SET delivery = ? WHERE id = ?", (delivery, item_id)
        )
        return await self.get(item_id)

    async def set_note(self, item_id: int, note: str) -> None:
        """A server note on the item, shown in its row (e.g. a duplicate)."""
        await self.db.aexecute(
            "UPDATE intake_item SET note = ? WHERE id = ?", (note or None, item_id)
        )

    async def set_order_name(self, item_id: int, name: str) -> IntakeItem:
        """The person's own name for an order; empty takes it away."""
        item = await self.get(item_id)
        if item.kind != "order":
            raise IntakeError("Nazwę można nadać tylko zamówieniu")
        await self.db.aexecute(
            "UPDATE intake_item SET order_name = ? WHERE id = ?",
            (" ".join((name or "").split())[:80] or None, item_id),
        )
        return await self.get(item_id)

    async def set_order_ref(self, item_id: int, order_ref: str) -> IntakeItem:
        await self.db.aexecute(
            "UPDATE intake_item SET order_ref = ? WHERE id = ?",
            ((order_ref or "").strip()[:80] or None, item_id),
        )
        return await self.get(item_id)

    async def same_order(self, item_id: int, order_ref: str) -> IntakeItem | None:
        """Another document with this order number that was not thrown away —
        committed, or still waiting with proposals."""
        ref = (order_ref or "").strip()
        if not ref:
            return None
        row = await self.db.aquery_one(
            "SELECT * FROM intake_item WHERE kind = 'order' AND id != ?"
            " AND status != 'rejected' AND lower(order_ref) = lower(?)"
            " ORDER BY id LIMIT 1",
            (item_id, ref),
        )
        return IntakeItem.from_row(row) if row else None

    async def add_text(
        self, text: str, *, kind: Kind = "voice", location_hint: str | None = None
    ) -> IntakeItem:
        text = text.strip()
        if not text:
            raise IntakeError("Pusty tekst — nie ma czego kolejkować")
        if kind not in ("voice", "manual"):
            raise IntakeError(f"Rodzaj {kind!r} nie przyjmuje tekstu")

        item_id = await self.db.ainsert_labelled(
            "INSERT INTO intake_item"
            " (kind, payload_text, location_hint, created_at, label_no)"
            " VALUES (?, ?, ?, ?, ?)",
            (kind, text, _clean(location_hint), _now()),
        )
        return await self.get(item_id)

    # --- odczyt ------------------------------------------------------------

    async def get(self, item_id: int) -> IntakeItem:
        row = await self.db.aquery_one(
            "SELECT * FROM intake_item WHERE id = ?", (item_id,)
        )
        if row is None:
            raise IntakeError(f"Pozycja {item_id} nie istnieje w kolejce")
        items = await self._with_shots([IntakeItem.from_row(row)])
        return items[0]

    async def list(
        self, *, status: IntakeStatus | None = None, limit: int = 50
    ) -> list[IntakeItem]:
        """Najnowsze na górze — na telefonie liczy się to, co przed chwilą.

        Dodatkowe ujęcia (`parent_id`) nie są tu pozycjami: wchodzą w skład
        swojej pozycji głównej jako `shots`.
        """
        if status is not None and status not in STATUSES:
            raise IntakeError(f"Nieznany stan: {status!r}")
        sql = "SELECT * FROM intake_item WHERE parent_id IS NULL"
        params: list[Any] = []
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit)
        rows = await self.db.aquery(sql, params)
        return await self._with_shots([IntakeItem.from_row(row) for row in rows])

    async def orders(self) -> list[IntakeItem]:
        """Every order document, newest first (read only: the chat finds an order by its name or number)."""
        rows = await self.db.aquery(
            "SELECT * FROM intake_item WHERE kind = 'order' AND parent_id IS NULL ORDER BY id DESC"
        )
        return [IntakeItem.from_row(row) for row in rows]

    async def counts(self) -> dict[str, int]:
        """Liczymy elementy, nie zdjęcia — ujęcia jednej rzeczy to jedna
        pozycja do rozpoznania, więc doliczanie ich zawyżałoby kolejkę."""
        rows = await self.db.aquery(
            "SELECT status, COUNT(*) AS n FROM intake_item"
            " WHERE parent_id IS NULL GROUP BY status"
        )
        counts = {status: 0 for status in STATUSES}
        counts.update({row["status"]: row["n"] for row in rows})
        return counts

    async def _with_shots(self, items: list[IntakeItem]) -> list[IntakeItem]:
        """Dopnij do pozycji zdjęciowych listę ujęć — główne jako pierwsze."""
        photos = [item for item in items if item.kind == "photo" and item.payload_path]
        if not photos:
            return items

        parents = [item.id for item in photos if item.parent_id is None]
        extra: dict[int, list[Shot]] = {}
        if parents:
            placeholders = ",".join("?" * len(parents))
            # W zapytaniu ląduje wyłącznie ciąg znaków „?", a same numery
            # jadą jako parametry — SQLite nie przyjmuje listy w jednym.
            sql = (
                "SELECT id, parent_id, payload_path FROM intake_item"  # noqa: S608
                f" WHERE parent_id IN ({placeholders}) ORDER BY id"
            )
            rows = await self.db.aquery(sql, parents)
            for row in rows:
                if row["payload_path"]:
                    extra.setdefault(row["parent_id"], []).append(
                        Shot(id=row["id"], payload_path=row["payload_path"])
                    )

        result = []
        for item in items:
            if item.kind != "photo" or not item.payload_path:
                result.append(item)
                continue
            shots = [Shot(id=item.id, payload_path=item.payload_path)]
            shots += extra.get(item.id, [])
            result.append(replace(item, shots=tuple(shots)))
        return result

    # --- usuwanie ----------------------------------------------------------

    async def delete(self, item_id: int) -> IntakeItem:
        """Usuń pozycję razem z plikiem zdjęcia.

        To jest co innego niż `reject()`. Odrzucenie mówi „to ujęcie jest
        nieudane, zostaw je jako dowód"; usunięcie mówi „to w ogóle nie
        powinno tu trafić" — zdjęcie palca, przypadkowy plik z galerii,
        podwójna wysyłka. Trzymanie takich śmieci nie służy niczemu.

        **Pozycji `committed` nie usuwamy.** Ona wskazuje na części, które
        powstały w Part-DB (`partdb_refs`), i jest jedynym śladem
        pozwalającym cofnąć zapis. Skasowanie jej zostawiłoby części
        w magazynie bez informacji, skąd się wzięły.

        Usunięcie pozycji z kilkoma ujęciami zabiera **wszystkie** — to jeden
        element, a osierocone ujęcie nie opisywałoby już niczego. Pojedyncze
        nieudane ujęcie kasuje się przez jego własny numer.
        """
        item = await self.get(item_id)
        if item.status == "committed":
            raise IntakeError(
                f"Pozycja {item_id} jest zatwierdzona i wskazuje na zapisane "
                "części — nie usuwam, bo to jedyny ślad pozwalający je cofnąć."
            )

        doomed = [item.id, *(shot.id for shot in item.shots if shot.id != item.id)]
        paths = [Path(shot.payload_path) for shot in item.shots]
        if item.payload_path and not paths:
            paths = [Path(item.payload_path)]
        placeholders = ",".join("?" * len(doomed))

        # Propozycje wskazują na pozycję kluczem obcym, więc bez ich
        # usunięcia baza odmawia. Zatwierdzona propozycja to część zapisana
        # w Part-DB — ten sam ślad co pozycja `committed`, więc też chroni.
        approved = await self.db.aquery(
            "SELECT COUNT(*) AS n FROM intake_proposal"  # noqa: S608
            f" WHERE item_id IN ({placeholders}) AND status = 'approved'",
            doomed,
        )
        if approved and approved[0]["n"]:
            raise IntakeError(
                f"Z pozycji {item_id} zapisano już części w magazynie — nie "
                "usuwam, bo to jedyny ślad pozwalający je cofnąć."
            )
        # Najpierw baza, potem pliki: odwrotna kolejność przy błędzie bazy
        # zostawiała wiersz wskazujący na skasowane zdjęcie.
        await self.db.aexecute(
            f"DELETE FROM intake_proposal WHERE item_id IN ({placeholders})",  # noqa: S608
            doomed,
        )
        await self.db.aexecute(
            f"DELETE FROM intake_item WHERE id IN ({placeholders})",  # noqa: S608
            doomed,
        )

        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:  # pragma: no cover — prawa dostępu na hoście
                raise IntakeError(
                    f"Nie udało się usunąć pliku {path.name}: {exc}"
                ) from exc
        return item

    async def delete_shot(self, item_id: int, shot_id: int) -> IntakeItem:
        """Usuń jedno ujęcie z rzeczy sfotografowanej kilka razy — np. dubel.

        `delete()` zabiera całą rzecz; tu znika tylko wskazane zdjęcie, a reszta
        zostaje jednym elementem. Usunięcie ujęcia **głównego** przenosi na jego
        miejsce następne ujęcie, a nie zakłada nowej pozycji: numer rzeczy,
        notatka, pudełko i pomiar testerem zostają, bo to ona jest elementem.

        Jedynego ujęcia nie usuwamy — rzecz bez zdjęcia niczego nie opisuje;
        do tego służy „Wyrzuć tę rzecz" (`delete()`). Ujęcia odejmujemy tylko
        z pozycji czekającej na rozpoznanie, tak jak tylko do niej je dokładamy.
        """
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — ujęcia "
                "usuwa się tylko z pozycji czekającej na rozpoznanie"
            )
        shots = list(item.frames)
        shot = next((s for s in shots if s.id == shot_id), None)
        if shot is None:
            raise IntakeError(f"Ujęcie {shot_id} nie należy do pozycji {item.id}")
        if len(shots) < 2:
            raise IntakeError(
                f"To jedyne zdjęcie pozycji {item.id} — żeby się go pozbyć, "
                "wyrzuć całą rzecz"
            )
        approved = await self.db.aquery(
            "SELECT COUNT(*) AS n FROM intake_proposal"
            " WHERE item_id = ? AND status = 'approved'",
            (shot_id,),
        )
        if approved and approved[0]["n"]:
            raise IntakeError(
                f"Z ujęcia {shot_id} zapisano już części w magazynie — nie usuwam."
            )

        if shot_id == item.id:
            # Następne ujęcie wchodzi na miejsce głównego: jego plik przechodzi
            # do wiersza pozycji, a jego własny wiersz znika.
            heir = shots[1]
            await self.db.aexecute(
                "UPDATE intake_item SET payload_path = ? WHERE id = ?",
                (heir.payload_path, item.id),
            )
            await self.db.aexecute(
                "UPDATE intake_proposal SET item_id = ? WHERE item_id = ?",
                (item.id, heir.id),
            )
            await self.db.aexecute("DELETE FROM intake_item WHERE id = ?", (heir.id,))
        else:
            await self.db.aexecute(
                "DELETE FROM intake_proposal WHERE item_id = ?", (shot_id,)
            )
            await self.db.aexecute("DELETE FROM intake_item WHERE id = ?", (shot_id,))

        try:
            Path(shot.payload_path).unlink(missing_ok=True)
        except OSError as exc:  # pragma: no cover — prawa dostępu na hoście
            raise IntakeError(
                f"Nie udało się usunąć pliku {Path(shot.payload_path).name}: {exc}"
            ) from exc
        return await self.get(item.id)

    async def set_main_shot(self, item_id: int, shot_id: int) -> IntakeItem:
        """Ujęcie `shot_id` staje się głównym: miniatura na liście, pierwsze
        zdjęcie dla agenta i zdjęcie główne nowej części.

        Zamiast kasować słabe ujęcie (np. wycinek z płytki przy odzysku, gdy
        jest już zdjęcie spod mikroskopu) zamieniamy pliki dwóch wierszy —
        numer rzeczy, notatka, pudełko i pomiar zostają przy pozycji. Tylko
        bez propozycji: te odwołują się do ujęć po numerze, więc zamiana
        podpięłaby wycinek do złego zdjęcia.
        """
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — zdjęcie główne "
                "zmienia się tylko w pozycji czekającej na rozpoznanie"
            )
        shots = list(item.frames)
        shot = next((s for s in shots if s.id == shot_id), None)
        if shot is None:
            raise IntakeError(f"Ujęcie {shot_id} nie należy do pozycji {item.id}")
        if shot_id == item.id:
            return item
        ids = [s.id for s in shots]
        placeholders = ",".join("?" * len(ids))
        pending = await self.db.aquery(
            "SELECT COUNT(*) AS n FROM intake_proposal"  # noqa: S608
            f" WHERE item_id IN ({placeholders}) AND status = 'pending'",
            ids,
        )
        if pending and pending[0]["n"]:
            raise IntakeError(
                f"Pozycja {item.id} ma już propozycje do zatwierdzenia — "
                "zdjęcia głównego nie zmieniam, bo propozycje wskazują ujęcia po numerze"
            )
        main_path = item.payload_path
        await self.db.aexecute(
            "UPDATE intake_item SET payload_path = ? WHERE id = ?",
            (shot.payload_path, item.id),
        )
        await self.db.aexecute(
            "UPDATE intake_item SET payload_path = ? WHERE id = ?",
            (main_path, shot.id),
        )
        return await self.get(item.id)

    # --- zlecenie rozpoznania ----------------------------------------------

    async def request_recognition(
        self, item_id: int, *, wanted: bool = True
    ) -> IntakeItem:
        """Oznacz pozycję jako zleconą do rozpoznania — albo zdejmij oznaczenie.

        To jest **jawne zlecenie**, nie zgoda na przemiał kolejki (ADR-021).
        Automat (#75) bierze wyłącznie oznaczone pozycje, bo zdjęcie
        nieoznaczone bywa niekompletne: użytkownik zamierza dołożyć ujęcie
        spodu (#66), a rozpoznanie połowy modułu kosztuje tyle samo, co
        rozpoznanie całego.

        Oznaczenie wchodzi na pozycję główną. Ujęcie nie jest osobną rzeczą,
        więc nie może mieć własnego zlecenia.
        """
        item = await self.get(item_id)
        if item.parent_id is not None:
            item = await self.get(item.parent_id)
        if item.status != "pending":
            raise IntakeError(
                f"Pozycja {item.id} jest w stanie {item.status!r} — "
                "rozpoznanie zleca się temu, co jeszcze czeka"
            )
        await self.db.aexecute(
            "UPDATE intake_item SET recognize_requested_at = ? WHERE id = ?",
            (_now() if wanted else None, item.id),
        )
        return await self.get(item.id)

    async def requested(self, limit: int = 50) -> list[IntakeItem]:
        """Pozycje zlecone do rozpoznania i NIEROZPOZNANE, najstarsze pierwsze.

        Kolejność odwrotna niż w `list()`: tam liczy się to, co przed chwilą
        wpadło z telefonu, a tu — żeby najdłużej czekające nie zostało
        w tyle, gdy zleceń jest więcej niż jedno przebiegnięcie automatu.

        **Pozycje z propozycją odsiewa SQL, nie kod woław‑cy** — i to jest
        cała różnica. Wcześniej `LIMIT` szedł przed tym filtrem, więc okno
        ośmiu najstarszych zleceń wypełniały pozycje, które już czekały na
        klik użytkownika, a tych faktycznie do rozpoznania nie było w nim
        nigdy. Zmierzone na instancji: 19 zleconych, 8 z propozycją, 11 do
        wzięcia — i automat przez siedem godzin, co dziesięć minut, meldował
        „brak zleceń", bo widział wyłącznie te osiem. Zakleszczenie
        odblokowywało się dopiero po odklikaniu propozycji przez człowieka,
        czyli dokładnie wtedy, gdy automat miał wyręczać człowieka.
        """
        rows = await self.db.aquery(
            "SELECT * FROM intake_item WHERE parent_id IS NULL"
            " AND status = 'pending' AND recognize_requested_at IS NOT NULL"
            " AND NOT EXISTS ("
            "   SELECT 1 FROM intake_proposal"
            "   WHERE intake_proposal.item_id = intake_item.id"
            "     AND intake_proposal.status = 'pending'"
            " )"
            " ORDER BY recognize_requested_at ASC, id ASC LIMIT ?",
            (max(1, limit),),
        )
        return await self._with_shots([IntakeItem.from_row(row) for row in rows])

    # --- przejścia stanów --------------------------------------------------

    async def claim(self, item_id: int) -> IntakeItem:
        """`pending` → `processing`. Agent bierze pozycję do rozpoznania."""
        return await self._transition(item_id, "processing", allowed=("pending",))

    async def commit(
        self, item_id: int, *, result: Any = None, partdb_refs: list[str] | None = None
    ) -> IntakeItem:
        """→ `committed`. `partdb_refs` to IRI utworzonych rzeczy — ślad
        potrzebny, żeby dało się cofnąć błędny zapis."""
        return await self._transition(
            item_id,
            "committed",
            allowed=("pending", "processing"),
            result=result,
            partdb_refs=partdb_refs,
        )

    async def reject(self, item_id: int, note: str) -> IntakeItem:
        note = note.strip()
        if not note:
            raise IntakeError(
                "Odrzucenie bez powodu jest bezużyteczne — podaj, co jest nie tak"
            )
        return await self._transition(
            item_id, "rejected", allowed=("pending", "processing"), note=note
        )

    async def _transition(
        self,
        item_id: int,
        target: IntakeStatus,
        *,
        allowed: tuple[IntakeStatus, ...],
        result: Any = None,
        partdb_refs: list[str] | None = None,
        note: str | None = None,
    ) -> IntakeItem:
        item = await self.get(item_id)
        if item.status == target:
            return item
        if item.status not in allowed:
            raise IntakeError(
                f"Pozycja {item_id} jest w stanie {item.status!r}; "
                f"przejście do {target!r} jest dozwolone tylko z {allowed}"
            )
        await self.db.aexecute(
            "UPDATE intake_item SET status = ?, processed_at = ?,"
            " result_json = COALESCE(?, result_json),"
            " partdb_refs = COALESCE(?, partdb_refs),"
            " note = COALESCE(?, note)"
            " WHERE id = ?",
            (
                target,
                _now(),
                json.dumps(result, ensure_ascii=False) if result is not None else None,
                json.dumps(partdb_refs, ensure_ascii=False) if partdb_refs else None,
                note,
                item_id,
            ),
        )
        # Ujęcia idą za swoją pozycją. Zostawienie ich w `pending` sprawiłoby,
        # że po zatwierdzeniu elementu jego zdjęcia wróciłyby do rozpoznania
        # jako osobne rzeczy — czyli dokładnie ten błąd, który #66 usuwa.
        await self.db.aexecute(
            "UPDATE intake_item SET status = ?, processed_at = ? WHERE parent_id = ?",
            (target, _now(), item_id),
        )
        return await self.get(item_id)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None
