"""The inventory interface (`Store`) — stage 1 of the HobbyLab Hub plan.

Every module that reads or writes the inventory talks to a `Store`, never to
a backend directly. Today the only implementation is the Part-DB adapter
(`store/partdb.py`); stage 2 adds one on our own database, and the same tests
run against both.

Operations are added here as modules move onto the interface, one module at a
time (see the stage table in `docs/PLAN.md`). They are shaped after tasks,
not after a backend's endpoints.
"""

from __future__ import annotations

from typing import Any, Protocol

from .types import (
    Accuracy,
    Category,
    Content,
    Location,
    Media,
    MediaKind,
    Offer,
    Part,
    PartChanges,
    Section,
    Stock,
    Supplier,
)


class Store(Protocol):
    async def list_parts(self) -> list[Part]:
        """Every part, with what a list row needs (stock, main photo, flags)."""
        ...

    async def get_part(self, part_id: int, *, full: bool = True) -> Part:
        """One part with everything: media, parameters, offers, rating.
        `full=False` skips parameters and offers — enough for an edit, and
        cheaper.

        Raises `StoreNotFound` when there is no such part."""
        ...

    async def history(
        self, limit: int = 50, actor: str | None = None, part_id: int | None = None
    ) -> list[dict[str, Any]]:
        """Recent operations, newest first, each with its changes (`batch`).
        `part_id`: only operations that touched this part (its row, stock,
        parameters, photos, offers, measurement, rating)."""
        ...

    async def undo(self, batch: str) -> dict[str, Any]:
        """Undo one operation; `StoreRefused` when a later change touched it."""
        ...

    async def search(self, text: str, limit: int = 50) -> list[int]:
        """Part ids matching every word of `text`; Polish letters optional."""
        ...

    async def read_file(self, file_ref: str) -> tuple[bytes, str]:
        """A file kept by the store (`Media.file_ref`): bytes and media type."""
        ...

    async def list_categories(self) -> list[Category]: ...

    async def list_locations(self) -> list[Location]: ...

    # --- writes (warsztat_edit) -------------------------------------------------

    async def update_part(self, part_id: int, changes: PartChanges) -> None:
        """Change the given fields of a part; other fields stay as they are."""
        ...

    async def delete_part(self, part_id: int) -> None: ...

    async def merge_parts(self, source_id: int, target_id: int) -> dict[str, int]:
        """Move everything `source_id` has (stock, photos, units, measurements,
        shop links, missing parameters) to `target_id` and remove the source;
        one undoable operation. Returns the number of rows moved, by kind."""
        ...

    async def add_stock(
        self,
        part_id: int,
        *,
        amount: float,
        accuracy: Accuracy,
        location_id: int | None = None,
        low: bool | None = None,
        label: str = "",
        note: str | None = None,
        host_part_id: int | None = None,
    ) -> str:
        """New stock entry; returns its reference. `low=None` and `note=None`
        leave the store's defaults; `label` is the bag number ("P412").
        `host_part_id`: the pieces sit inside that part, not in a box (ADR-044)."""
        ...

    async def update_stock(
        self,
        stock_id: int,
        *,
        amount: Any = ...,
        accuracy: Any = ...,
        location_id: Any = ...,
        low: Any = ...,
        label: Any = ...,
        description: Any = ...,
        host_part_id: Any = ...,
    ) -> None:
        """Change a stock entry; pass `KEEP` (the default in implementations)
        for fields to leave. `location_id=None` makes the stock loose.
        `description` is the note about these pieces (written at intake).
        `host_part_id=N` mounts the entry in part N (ADR-044); giving a
        `location_id` takes it out again."""
        ...

    async def delete_stock(self, stock_id: int) -> None: ...

    async def get_stock(self, stock_id: int) -> Stock:
        """One stock entry with its box path and `part_id`."""
        ...

    async def get_location(self, location_id: int) -> Location: ...

    async def create_location(
        self, name: str, parent_id: int | None, *, comment: str = ""
    ) -> Location: ...

    async def rename_location(self, location_id: int, name: str) -> None: ...

    async def set_location_parent(self, location_id: int, parent_id: int | None) -> None:
        """Put a box into another box (`None` = top level)."""
        ...

    async def set_location_section(self, location_id: int, section_id: int | None) -> None:
        """Which section the box is for (ADR-044); `None` = not said."""
        ...

    async def set_location_full(self, location_id: int, full: bool) -> None:
        """Mark a box full (ADR-038 pt 11): nothing new is planned into it."""
        ...

    async def mark_labeled(self, part_id: int, template: str) -> None:
        """Remember that a bag label of the part was printed (last print wins)."""
        ...

    async def labeled(self, part_id: int) -> dict[str, Any] | None:
        """`{"template", "printed_at"}` of the last printed label, or None."""
        ...

    async def set_location_layout(self, location_id: int, layout: str) -> None:
        """Store a box's grid of compartments (ADR-037), JSON."""
        ...

    async def delete_location(self, location_id: int) -> None:
        """Remove an empty box; StoreError when something is inside."""
        ...

    # --- writes (intake/commit) ---------------------------------------------------

    async def create_category(self, name: str, parent_id: int | None = None) -> Category: ...

    # --- category management and inventory settings (our own database) ---------

    async def rename_category(self, category_id: int, name: str) -> None: ...

    async def move_category(self, category_id: int, parent_id: int | None) -> None:
        """Put a category under another one (`None` = top level)."""
        ...

    async def merge_categories(self, source_id: int, target_id: int) -> int:
        """Move parts and subcategories of `source_id` into `target_id`, remove
        the source; one undoable operation. Returns the number of parts moved."""
        ...

    async def hub_settings(self) -> dict[str, Any]:
        """Inventory settings kept with history (box level names, thresholds)."""
        ...

    async def set_hub_setting(self, key: str, value: Any) -> None: ...

    async def create_part(
        self,
        name: str,
        category_id: int,
        *,
        description: str = "",
        mpn: str = "",
        needs_review: bool = False,
        notes: str = "",
    ) -> Part:
        """New part without stock; stock comes with `add_stock`."""
        ...

    async def attach_photos(
        self, part_id: int, photos: list[tuple[str, str]]
    ) -> list[str]:
        """Attach (name, url) photos kept by us; the first becomes the main
        photo. Returns references of the new media."""
        ...

    async def add_part_photo(self, part_id: int, url: str, name: str) -> str:
        """Attach a photo kept by us (an address, not a copy); returns its reference."""
        ...

    async def add_location_photo(self, location_id: int, url: str, name: str) -> None:
        """Attach a photo of a box and make it the box's main photo."""
        ...

    async def set_main_photo(self, part_id: int, media_id: int | None) -> None: ...

    async def delete_media(self, media_id: int) -> None: ...

    # --- writes (rating) ------------------------------------------------------

    async def set_rating(
        self, part_id: int, rating: dict[str, Any], version: str = ""
    ) -> list[str]:
        """Replace the part's usefulness rating (checked by `rating.normalize`);
        `version` is the project profile it was made against."""
        ...

    # --- reads and writes (sources) ---------------------------------------------

    async def list_part_media(self, part_id: int) -> list[Media]: ...

    async def list_suppliers(self) -> list[Supplier]: ...

    async def list_offers(self, part_id: int) -> list[Offer]: ...

    async def add_supplier(self, name: str) -> list[str]:
        """New supplier; returns its reference in a list (like other writes)."""
        ...

    async def add_offer(
        self,
        part_id: int,
        supplier: Supplier | None,
        supplier_name: str,
        *,
        part_number: str = "",
        url: str = "",
        price: float | None = None,
        currency: str = "",
    ) -> list[str]:
        """Purchase entry; the supplier is created when `supplier` is None."""
        ...

    async def add_media_from_url(
        self,
        part_id: int,
        name: str,
        url: str,
        kind: MediaKind,
        *,
        preview: bool = True,
        warnings: list[str] | None = None,
    ) -> str: ...

    async def add_params(
        self, part_id: int, params: list[dict[str, Any]], *, source: str = ""
    ) -> list[str]:
        """Parameters as `{"name", "value"?, "typical"?, "min"?, "max"?, "unit"?,
        "symbol"?, "group"?}`; returns references. `source` says where the
        values came from ("supplier:TME", "tester", "person", "agent")."""
        ...

    async def delete_param(self, part_id: int, name: str) -> int:
        """Remove the part's parameters of this name; returns how many went."""
        ...

    async def media_by_part(self) -> dict[int, list[Media]]:
        """Media of every part, by part id, in one go."""
        ...

    # --- module descriptions (ADR-034; our own database only) -------------------

    async def list_module_defs(self) -> list[dict[str, Any]]:
        """Every description (fields of ADR-034 pt 2, `pins` as a list) with
        `parts`: the ids of the parts that use it."""
        ...

    async def get_module_def(self, def_id: int) -> dict[str, Any]: ...

    async def module_def_for_part(self, part_id: int) -> dict[str, Any] | None:
        """The description a part uses, or None."""
        ...

    async def save_module_def(
        self, def_id: int | None, fields: Any, *, reason: str = ""
    ) -> dict[str, Any]:
        """Create (`def_id=None`) or change a description; `version` grows."""
        ...

    async def verify_module_def(self, def_id: int, by: str, note: str = "") -> dict[str, Any]: ...

    async def link_module_def(self, part_id: int, def_id: int | None) -> dict[str, Any] | None:
        """A part uses this description (`None` = no description)."""
        ...

    # --- sorting plan (ADR-038; our own database only) ---------------------------

    async def list_placements(self) -> list[dict[str, Any]]:
        """Every proposal `{part_id, location_id, reason, actor, created_at}`."""
        ...

    async def set_placements(
        self, entries: Any, *, actor: str | None = None
    ) -> int:
        """(part_id, location_id, reason) proposals; a new one replaces the old."""
        ...

    async def drop_placements(self, part_ids: Any) -> int: ...

    # --- project boxes (ADR-048; our own database only) ---------------------------

    async def list_project_boxes(self) -> list[dict[str, Any]]:
        """Every marked box `{location_id, project_id, project_name, created_at}`."""
        ...

    async def set_project_box(self, location_id: int, project_id: int | None) -> dict[str, Any]:
        """Mark a box (and link a project, None = not linked); returns the previous state."""
        ...

    async def drop_project_box(self, location_id: int) -> dict[str, Any]: ...

    # --- units under a part (ADR-041; our own database only) ---------------------

    async def list_units(self, part_id: int | None = None) -> list[dict[str, Any]]:
        """Units of a part (all units when None), each with its last measurement."""
        ...

    async def get_unit(self, unit: int | str) -> dict[str, Any]:
        """One unit by id or number ("A5") with all measurements (`history`)."""
        ...

    async def add_units(
        self,
        part_id: int,
        count: int = 1,
        *,
        labels: Any = None,
        status: str = "unknown",
        note: str = "",
        stock_id: int | None = None,
    ) -> list[dict[str, Any]]: ...

    async def update_unit(
        self, unit_id: int, *, label: Any = ..., status: Any = ..., note: Any = ..., stock_id: Any = ...,
        model: Any = ...,
    ) -> dict[str, Any]: ...

    async def add_measurement(
        self,
        part_id: int,
        params: list[dict[str, Any]],
        *,
        unit_id: int | None = None,
        kind: str = "other",
        outcome: str = "",
        note: str = "",
        taken_at: str | None = None,
        source: str = "",
        files: Any = (),
    ) -> dict[str, Any]:
        """A measurement of a part or one of its units, with files `(name, kind, bytes)`."""
        ...

    async def get_measurement_file(self, media_id: int) -> dict[str, Any]: ...

    async def delete_measurement(self, measurement_id: int) -> dict[str, Any]: ...

    async def list_ic_tests(self, part_id: int) -> list[dict[str, Any]]:
        """Saved IC tests of a part and of its units, newest first (P8.7)."""
        ...

    async def replace_tester_measurement(
        self, part_id: int, params: list[dict[str, Any]]
    ) -> list[str]:
        """The part's tester measurement (its parameters in the "Pomiar testerem"
        group) replaced by a new one; the old one stays in the history."""
        ...

    async def delete_unit(self, unit_id: int) -> dict[str, Any]: ...

    # --- sections and things inside things (ADR-044; our own database only) ------

    async def list_sections(self) -> list[Section]:
        """Sections in display order; the first is the default one."""
        ...

    async def create_section(
        self, name: str, *, mode: str = "quantity", for_projects: bool = True
    ) -> Section: ...

    async def update_section(
        self,
        section_id: int,
        *,
        name: Any = ...,
        mode: Any = ...,
        for_projects: Any = ...,
        position: Any = ...,
    ) -> Section: ...

    async def delete_section(self, section_id: int) -> None:
        """Remove a section no category belongs to; the last one stays."""
        ...

    async def set_category_section(self, category_id: int, section_id: int | None) -> None:
        """The category's own section; `None` = inherit."""
        ...

    async def contents(self, part_id: int) -> dict[str, Any]:
        """What sits inside a part: `stock` (mounted entries of other parts,
        `{"part_id", "name", "stock"}`) and `lines` (`Content`)."""
        ...

    async def get_content_line(self, line_id: int) -> Content: ...

    async def add_content_line(self, part_id: int, text: str, amount: float = 1) -> Content: ...

    async def update_content_line(
        self, line_id: int, *, text: Any = ..., amount: Any = ...
    ) -> Content: ...

    async def delete_content_line(self, line_id: int) -> None: ...
