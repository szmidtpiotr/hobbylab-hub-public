"""Which inventory the application works on (HobbyLab Hub, stage 3).

`INVENTORY_STORE=sqlite` → our own database; anything else → Part-DB. Part-DB
stays reachable either way: supplier search (`PartDbCatalog`) still goes
through it until stage 4, and switching back is the same one setting.
"""

from __future__ import annotations

from typing import Any

from ..config import Settings
from .partdb import PartDbStore
from .sqlite import SqliteStore

_migrated: set = set()


def make_store(
    settings: Settings, client: Any, *, injected: Any = None, actor: str = "person"
) -> Any:
    """The store for these settings. A client handed in by tests (`injected`)
    always means the Part-DB adapter over that client."""
    if settings.inventory_store == "sqlite" and injected is None:
        store = SqliteStore(settings.hub_db_path, settings.media_dir, actor=actor)
        if store.path not in _migrated:  # once per process: new tables, new triggers
            store.migrate()
            _migrated.add(store.path)
        return store
    return PartDbStore(client)


_clients: dict = {}


def _client(kind: str, key: tuple, build: Any) -> Any:
    """One client per supplier and key, per process (TME keeps its token on it)."""
    if (kind, key) not in _clients:
        _clients[(kind, key)] = build()
    return _clients[(kind, key)]


def make_catalog(
    settings: Settings, client: Any, *, partdb_providers: bool = False
) -> Any:
    """Supplier search through our own connections, with keys from the app's
    settings (Ustawienia → Dostawcy). `partdb_providers=True` adds Part-DB's
    providers for suppliers we do not connect to (the way back)."""
    from ..app_settings import supplier_config
    from ..lcsc_client import LcscClient
    from ..mouser_client import MouserClient
    from ..suppliers import LcscCatalog, MouserCatalog, SupplierCatalog, TmeCatalog
    from ..tme_client import TmeClient
    from .partdb import PartDbCatalog

    config = supplier_config()
    own = []
    tme = config["tme"]
    if tme["enabled"] and tme["configured"]:
        key = (tme["token"], tme["secret"])
        own.append(TmeCatalog(_client("tme", key, lambda: TmeClient(*key))))
    if config["lcsc"]["enabled"]:
        own.append(LcscCatalog(_client("lcsc", (), LcscClient)))
    mouser = config["mouser"]
    if mouser["enabled"] and mouser["configured"]:
        key = (mouser["api_key"],)
        own.append(MouserCatalog(_client("mouser", key, lambda: MouserClient(*key))))
    return SupplierCatalog(own, PartDbCatalog(client) if partdb_providers else None)
