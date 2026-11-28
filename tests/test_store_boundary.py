"""Stage 1 of the HobbyLab Hub plan: only the store adapter knows Part-DB.

A module reading Part-DB JSON fields directly (`"partLots"`, `"@id"`, …) would
break the day the store moves to our own database (stage 3). The test looks
for those field names as string literals in the sources, and for imports of
the Part-DB client or adapter outside the places allowed to have them.

Stage 1 finished on 2026-11-16 with every module moved onto the store, so
`NOT_YET_MIGRATED` is empty and must stay that way.
"""

import ast
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "bom_agent"

# Allowed for good: the HTTP client and the adapter that translates its JSON.
BOUNDARY = {"partdb_client.py", "store/partdb.py"}

# Waiting for stage 1 — empty since 2026-11-16.
NOT_YET_MIGRATED: set[str] = set()

# The places that wire the application together: they choose the store
# implementation (the Part-DB client → PartDbStore, PartDbCatalog) and report
# its health — plus the stage 2 comparison, which wires both stores. They may
# import the adapter, but not read Part-DB data.
WIRING = {"mcp_server.py", "web.py", "shadow.py", "store/select.py", "switch.py"}

PARTDB_FIELDS = (
    "partLots",
    "instock_unknown",
    "storage_location",
    "master_picture_attachment",
    "manufacturer_product_number",
    "manufacturer_product_url",
    "full_path",
    "orderdetails",
    "supplier_product_url",
    "attachment_type",
    "value_text",
    "value_typical",
    "total_instock",
    "needs_refill",
    "footprint",
    "external_path",
    "media_url",
    "@id",
    "hydra:member",
    "hydra:totalItems",
)
ALTERNATIVES = "|".join(re.escape(f) for f in PARTDB_FIELDS)
LITERAL = re.compile(f"[\"']({ALTERNATIVES})[\"']")


def _modules():
    for path in sorted(PACKAGE.rglob("*.py")):
        if "__pycache__" not in path.parts:
            yield path.relative_to(PACKAGE).as_posix(), path


# Names that are ours, not Part-DB's, though they happen to match a Part-DB
# field. Each one says where it comes from.
OWN_NAMES = {
    # `intake_commit` input from the agent (MCP contract, docs/05-mcp-tools.md).
    "intake/commit.py": {"instock_unknown"},
    # `record_source` parameters from the agent accept `value` or `value_text`.
    "sources.py": {"value_text"},
    # `check_bom` items from the agent carry a KiCad `footprint` (R_0805…).
    "reasoning.py": {"footprint"},
    # Fields of an intake proposal editable from the phone (our API).
    "intake/proposals.py": {"instock_unknown"},
    # The same proposal field, edited through a chat card (`fix_queue_card`, stage 8A).
    "chat_actions.py": {"instock_unknown"},
    # intake_commit / intake_propose input from the agent (MCP contract).
    "mcp_server.py": {"instock_unknown"},
    # Fields of an intake proposal edited from Warsztat (our API).
    "web.py": {"instock_unknown"},
    # The proposal payload a direct add builds (stage 5, P5.3) — the same key
    # of our own proposal format as in intake/proposals.py.
    "manual_add.py": {"instock_unknown"},
    # The proposal a whole-box cut builds per compartment (P8.11) — the same key of
    # our own proposal format as in intake/proposals.py.
    "intake/whole_box.py": {"instock_unknown"},
    # The sample parts list for check_bom carries a KiCad `footprint`.
    "shadow.py": {"footprint"},
    # KiCad's own file format: a footprint pad, a symbol's `Footprint` (ADR-034).
    "kicad.py": {"footprint"},
}


def _fields(path: Path) -> list[str]:
    found = set(LITERAL.findall(path.read_text(encoding="utf-8")))
    own = OWN_NAMES.get(path.relative_to(PACKAGE).as_posix(), set())
    return sorted(found - own)


def test_partdb_fields_stay_inside_the_adapter():
    offenders = {
        name: _fields(path)
        for name, path in _modules()
        if name not in BOUNDARY | NOT_YET_MIGRATED and _fields(path)
    }
    assert offenders == {}, f"Part-DB fields outside store/partdb.py: {offenders}"


def test_list_of_waiting_modules_is_current():
    done = sorted(
        name
        for name, path in _modules()
        if name in NOT_YET_MIGRATED and not _fields(path)
    )
    assert done == [], f"already migrated — take them off NOT_YET_MIGRATED: {done}"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.rsplit(".", 1)[-1])
        elif isinstance(node, ast.Import):
            found.update(alias.name.rsplit(".", 1)[-1] for alias in node.names)
    return found


def test_only_the_adapter_and_the_wiring_import_part_db():
    offenders = {
        name: sorted(_imports(path) & {"partdb_client", "partdb"})
        for name, path in _modules()
        if name not in BOUNDARY | WIRING
        and _imports(path) & {"partdb_client", "partdb"}
    }
    assert offenders == {}, f"Part-DB imported outside the adapter: {offenders}"
