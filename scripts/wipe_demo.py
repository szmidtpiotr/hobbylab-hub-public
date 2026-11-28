#!/usr/bin/env python3
"""Wyczyszczenie danych demonstracyjnych z Part-DB (#59).

Dane w bazie pochodzą ze spike'u oceniającego i z testów intake'u — to nie
jest zawartość kartonów. Przed realną inwentaryzacją baza idzie do zera,
żeby `inventory_digest()` mówił prawdę od pierwszego dnia.

**Domyślnie tylko pokazuje plan.** Kasuje dopiero z `--confirm`, bo tego
się nie cofa inaczej niż z kopii zapasowej.

    docker exec bom-agent python scripts/wipe_demo.py
    docker exec bom-agent python scripts/wipe_demo.py --confirm

Kolejność ma znaczenie: najpierw stany, potem części, na końcu struktura.
Odwrotnie Part-DB odmówi usunięcia kategorii, do której coś należy.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from bom_agent.config import load_settings
from bom_agent.partdb_client import PartDbClient, PartDbError

# Kolejność usuwania: od liści do korzenia.
RESOURCES = [
    ("part_lots", "stany magazynowe"),
    ("parts", "części"),
]
STRUCTURE = [
    ("categories", "kategorie"),
    ("storage_locations", "lokalizacje"),
]


async def survey(client: PartDbClient, resources) -> dict[str, list[dict]]:
    return {name: await client.list_all(name) for name, _ in resources}


def show(found: dict[str, list[dict]], resources) -> int:
    total = 0
    for name, label in resources:
        items = found.get(name, [])
        total += len(items)
        print(f"  {label:22} {len(items):>4}")
        for item in items[:8]:
            print(f"      · {item.get('name') or item.get('@id')}")
        if len(items) > 8:
            print(f"      … i {len(items) - 8} więcej")
    return total


async def wipe(client: PartDbClient, found: dict[str, list[dict]], resources) -> int:
    removed = 0
    for name, label in resources:
        for item in found.get(name, []):
            try:
                await client.delete(item["@id"])
                removed += 1
            except PartDbError as exc:
                print(f"  NIE USUNIĘTO {item['@id']}: {exc}")
        print(f"  {label}: gotowe")
    return removed


async def main() -> int:
    parser = argparse.ArgumentParser(description="Czyszczenie danych demo z Part-DB")
    parser.add_argument(
        "--confirm", action="store_true", help="faktycznie usuń (bez tego: tylko plan)"
    )
    parser.add_argument(
        "--keep-structure",
        action="store_true",
        help="zostaw kategorie i lokalizacje, usuń tylko części i stany",
    )
    args = parser.parse_args()

    resources = list(RESOURCES) + ([] if args.keep_structure else list(STRUCTURE))
    settings = load_settings()

    async with PartDbClient(
        settings.partdb_url, settings.partdb_api_token, timeout=settings.partdb_timeout
    ) as client:
        found = await survey(client, resources)

        print(f"Instancja: {settings.partdb_url}\n")
        print("DO USUNIĘCIA:")
        total = show(found, resources)

        if not total:
            print("\nNic do usunięcia — baza jest już pusta.")
            return 0

        if not args.confirm:
            print(
                f"\nRAZEM {total} obiektów. Nic nie usunięto — to jest tylko plan.\n"
                "Uruchom z --confirm, gdy kopia zapasowa jest świeża."
            )
            return 0

        print(f"\nUSUWAM {total} obiektów…")
        removed = await wipe(client, found, resources)

        after = await survey(client, resources)
        left = sum(len(items) for items in after.values())
        print(f"\nUsunięto {removed}. Zostało obiektów: {left}.")
        return 0 if left == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except PartDbError as exc:
        print(f"BŁĄD: {exc}")
        sys.exit(1)
