#!/usr/bin/env python3
"""Numery z torebek („P12") nadane wstecz stanom, które już są w Part-DB.

Każdy stan (`PartLot` — jedna torebka, kuweta albo pasek z częścią) dostaje
własny numer w komentarzu. Numeracja idzie pudełkami: najpierw lokalizacja,
w niej nazwa części, więc torebki z jednego pudełka mają numery po kolei.
Stany bez lokalizacji idą na koniec.

Potem rzeczy czekające w kolejce (nie zatwierdzone) dostają kolejne numery,
a licznik `label_seq` ustawia się za nimi — następne zdjęcie w Warsztacie
weźmie następny wolny numer.

**Domyślnie tylko pokazuje plan.** Zapisuje dopiero z `--confirm`. Nadpisuje
wyłącznie puste komentarze; jeśli którykolwiek stan ma już numer P, skrypt
odmawia, bo to znaczy, że numeracja już ruszyła — chyba że z `--renumber`
(numery z pierwszej wersji, nadane przed licznikiem).

    docker exec -i bom-agent python - < scripts/backfill_labels.py
    docker exec -i bom-agent python - --confirm < scripts/backfill_labels.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime

from bom_agent.config import load_settings
from bom_agent.db import Database
from bom_agent.intake.queue import LABEL_RE, label_of
from bom_agent.partdb_client import PartDbClient


def _id(ref) -> int | None:
    if isinstance(ref, dict):
        ref = ref.get("@id")
    if not ref:
        return None
    return int(str(ref).rstrip("/").rsplit("/", 1)[-1])


def order_lots(lots: list[dict], paths: dict[int, str]) -> list[dict]:
    def key(lot: dict):
        box = _id(lot.get("storage_location"))
        path = paths.get(box) if box is not None else None
        name = ((lot.get("part") or {}).get("name") or "").casefold()
        return (path is None, path or "", name, lot.get("id") or 0)

    return sorted(lots, key=key)


async def main(confirm: bool, renumber: bool) -> int:
    settings = load_settings()
    db = Database(settings.bom_db_path)
    db.migrate()

    async with PartDbClient(
        settings.partdb_url, settings.partdb_api_token, timeout=settings.partdb_timeout
    ) as client:
        lots = await client.list_part_lots()
        locations = await client.list_storage_locations()
        paths = {
            _id(loc): (loc.get("full_path") or loc.get("name") or "")
            for loc in locations
        }

        numbered = [
            lot for lot in lots if LABEL_RE.match(str(lot.get("comment") or ""))
        ]
        if numbered and not renumber:
            print(f"ODMOWA: {len(numbered)} stanów ma już numer P — numeracja ruszyła.")
            print("Numery z pierwszej wersji (numer pozycji kolejki): --renumber")
            return 1
        for lot in numbered:
            print(f"  stan {lot['id']}: {lot['comment']} zostanie zastąpiony")
            lot["comment"] = ""

        busy = [lot for lot in lots if str(lot.get("comment") or "").strip()]
        if busy:
            print(f"ODMOWA: {len(busy)} stanów ma inny komentarz — nie nadpisuję.")
            return 1

        ordered = order_lots(lots, paths)
        plan = [(lot, i + 1) for i, lot in enumerate(ordered)]

        waiting = db.query(
            "SELECT id FROM intake_item WHERE parent_id IS NULL"
            " AND status IN ('pending', 'processing') ORDER BY id"
        )
        first_free = len(plan) + 1
        queue_plan = [(row["id"], first_free + i) for i, row in enumerate(waiting)]
        next_free = first_free + len(queue_plan)

        print(f"Stany w Part-DB: {len(plan)} → {label_of(1)}…{label_of(len(plan))}")
        for lot, number in plan[:10]:
            box = paths.get(_id(lot.get("storage_location")), "bez pudełka")
            name = (lot.get("part") or {}).get("name")
            print(f"  {label_of(number):>6}  {name}  [{box}]")
        if len(plan) > 10:
            print("  …")
        print(f"Kolejka (niezatwierdzone): {len(queue_plan)} pozycji", end="")
        if queue_plan:
            print(f" → {label_of(queue_plan[0][1])}…{label_of(queue_plan[-1][1])}")
        else:
            print()
        print(f"Następne zdjęcie w Warsztacie dostanie: {label_of(next_free)}")

        if not confirm:
            print("\nNic nie zapisano. Zapis: --confirm")
            return 0

        backup = settings.bom_db_path.parent / (
            f"labels-backfill-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
        )
        backup.write_text(
            json.dumps(
                {
                    "lots": {str(lot["id"]): label_of(n) for lot, n in plan},
                    "queue": {str(i): label_of(n) for i, n in queue_plan},
                },
                indent=1,
            )
        )
        print(f"\nZapis planu: {backup}")

        # Kolejka najpierw: to szybkie i lokalne, a licznik musi stanąć za
        # numerami wstecz, zanim ktoś zrobi następne zdjęcie.
        with db.connect() as conn:
            for item_id, number in queue_plan:
                conn.execute(
                    "UPDATE intake_item SET label_no = ? WHERE id = ?",
                    (number, item_id),
                )
            conn.execute("UPDATE label_seq SET next = ? WHERE id = 1", (next_free,))

        for done, (lot, number) in enumerate(plan, 1):
            await client.update_part_lot(lot["id"], {"comment": label_of(number)})
            if done % 100 == 0:
                print(f"  zapisano {done}/{len(plan)}")
        print(f"Gotowe: {len(plan)} stanów, {len(queue_plan)} pozycji kolejki.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm", action="store_true")
    # Stany zatwierdzone między pierwszą wersją (numer = id pozycji kolejki)
    # a licznikiem: ich numery nie były nigdzie pokazane przy dodawaniu.
    parser.add_argument("--renumber", action="store_true")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.confirm, args.renumber)))
