"""FastAPI: `/health`, API kolejki intake i serwowanie PWA.

Podział ról jest z 06-intake: telefon tylko **wrzuca** materiał do kolejki
i nigdy nie czeka na agenta. Rozpoznawanie i zapis do Part-DB dzieją się
później, w sesji z agentem, przez narzędzia MCP.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mimetypes
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, Form, HTTPException, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware

from . import __version__
from . import recovery as rec
from . import warsztat_edit as edit
from .config import Settings, load_settings
from .db import Database
from .intake.commit import IntakeCommitter
from .intake.images import (
    MAX_EDGE,
    CropBox,
    CropError,
    crop_fraction,
    prepare_for_agent,
)
from .intake.proposals import ProposalError, ProposalReviewer, ProposalStore
from .intake.queue import IntakeError, IntakeQueue
from .kadr_client import KadrClient, KadrError
from .measurement import from_tester
from .partdb_client import PartDbClient
from .schematic import (
    MEASUREMENT_GROUP,
    model_from_measurement,
    model_from_parameters,
    render_svg,
)
from .store import StoreError, StoreNotFound, StoreRefused, one_action
from .store.select import make_catalog, make_store
from .tester_client import TesterClient, TesterError
from .warsztat import CARD_EDGE, THUMB_EDGE, build_boxes, part_card
from .warsztat import snapshot as warsztat_snapshot

logger = logging.getLogger("bom_agent.web")

# Rozmiary podglądu zdjęcia z kolejki: miniatura listy i zdjęcie karty
# Warsztatu (ADR-022) plus rozmiar, który widzi agent.
# 480 — wycinek na karcie propozycji w zakładce „Dodaj”.
PHOTO_EDGES = {THUMB_EDGE, 480, CARD_EDGE, MAX_EDGE}

PWA_DIR = Path(__file__).resolve().parent.parent / "pwa"

# Telefon wysyła JPEG-a, czasem HEIC (iOS) albo PNG. Listę trzymamy wąską
# celowo: to jest publiczny endpoint w LAN-ie, a przyjmowanie dowolnego
# pliku zamieniłoby kolejkę intake w hosting.
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}

# 25 MB — tyle samo, ile przepuszcza reverse proxy (client_max_body_size).
# Rozjazd tych dwóch liczb dałby błąd nginxa zamiast czytelnego komunikatu.
MAX_PHOTO_BYTES = 25 * 1024 * 1024
# How often the hub looks whether the assistant should run (ADR-031).
ASSISTANT_TICK_S = 30

# Typy, które Android potrafi podać zamiast konkretnego formatu obrazu.
# Wybieraki plików bywają w tym niedbałe — zwłaszcza przy zdjęciach
# pobieranych z chmury — a odrzucenie zdjęcia z powodu pustego nagłówka
# byłoby karaniem użytkownika za cudzy błąd.
VAGUE_TYPES = {"", "application/octet-stream", "binary/octet-stream"}


def resolve_image_type(content_type: str, filename: str) -> str | None:
    """Ustal typ obrazu z nagłówka, a gdy ten jest bezużyteczny — z nazwy."""
    content_type = (content_type or "").split(";")[0].strip().lower()
    if content_type in ALLOWED_IMAGE_TYPES:
        return content_type
    if content_type not in VAGUE_TYPES:
        return None
    suffix = Path(filename or "").suffix.lower()
    for allowed, extension in ALLOWED_IMAGE_TYPES.items():
        if suffix == extension or (suffix == ".jpeg" and extension == ".jpg"):
            return allowed
    return None


# Paths whose answers are streams (the camera's MJPEG, the tester's live
# events, the bench relay, the assistant's MCP over HTTP): they pass through
# untouched, so nothing is held back in a compressor's buffer.
NO_GZIP_PREFIXES = ("/api/hub/modules/", "/api/hub/bench/", "/mcp", "/agent-mcp", "/chat-mcp")
NO_GZIP_TYPES = (
    *DEFAULT_EXCLUDED_CONTENT_TYPES,
    "multipart/x-mixed-replace",
    "image/heic",
    "image/heif",
    "application/pdf",
)



# --- static files of the frontends --------------------------------------------
#
# Hand-written routes serve the hub's files (StaticFiles would serve the whole
# pwa/ tree under one rule), so conditional GET is done here: a content ETag
# and a 304 for a matching If-None-Match. Only If-None-Match is honoured: a
# rollback deploys files with OLDER modification times, which If-Modified-Since
# would wrongly call "not modified".
NO_CACHE = "no-cache"
IMMUTABLE = "public, max-age=31536000, immutable"
NO_STORE = {"Cache-Control": "no-store"}
_ETAGS: dict[tuple[str, int, int, int], str] = {}
_HUB2_VERSION: dict[str, Any] = {}


def _inside(root: Path, name: str) -> Path:
    """`root/name` if it is a file inside `root`, otherwise 404."""
    root = root.resolve()
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404)
    return path


def _etag(path: Path, stat: os.stat_result) -> str:
    key = (str(path), stat.st_mtime_ns, stat.st_size, stat.st_ino)
    tag = _ETAGS.get(key)
    if tag is None:
        if len(_ETAGS) > 4096:
            _ETAGS.clear()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:32]
        tag = _ETAGS[key] = f'"{digest}"'
    return tag


def static_file(request: Request, path: Path, cache_control: str) -> Response:
    """A frontend file with `cache_control`, a content ETag and 304 support."""
    stat = path.stat()
    headers = {"Cache-Control": cache_control, "ETag": _etag(path, stat)}
    asked = request.headers.get("if-none-match")
    if asked:
        tags = [tag.strip().removeprefix("W/") for tag in asked.split(",")]
        if headers["ETag"] in tags or "*" in tags:
            return Response(status_code=304, headers=headers)
    return FileResponse(path, headers=headers, stat_result=stat)


# Entity labels the frozen /hub/ lacks (its History prints `hist.entity.<entity>` and shows the
# raw key when the dictionary has none). Merged into its dictionaries when served, so the
# frozen files stay byte-identical.
HUB_I18N_EXTRA = {
    "i18n/pl.json": {"hist.entity.assistant_question": "Odpowiedź na pytanie asystenta"},
    "i18n/en.json": {"hist.entity.assistant_question": "Answer to the assistant's question"},
}


def _i18n_with_extra(request: Request, path: Path, extra: dict[str, str]) -> Response:
    data = {**json.loads(path.read_text(encoding="utf-8")), **extra}
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    tag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    headers = {"Cache-Control": NO_CACHE, "ETag": tag}
    asked = request.headers.get("if-none-match", "")
    if tag in [x.strip().removeprefix("W/") for x in asked.split(",")]:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def hub2_version() -> str | None:
    """The asset version hub2 serves now: the `?v=` of `hub.js` in its
    index.html (the one place a deploy bumps), re-read when the file changes."""
    index = PWA_DIR / "hub2" / "index.html"
    try:
        stat = index.stat()
    except OSError:
        return None
    key = (str(index), stat.st_mtime_ns, stat.st_size)
    if _HUB2_VERSION.get("key") != key:
        found = re.search(r"/hub2/hub\.js\?v=(\d+)", index.read_text(encoding="utf-8"))
        _HUB2_VERSION.update(key=key, version=found.group(1) if found else None)
    return _HUB2_VERSION["version"]


# Texts of the two trees that change when a tree is served under another address
# (flag HUB_FRONTEND). The files on disk are never touched.
_REWRITTEN: dict[tuple[str, int, int, int, str], tuple[bytes, str]] = {}
HUB2_REWRITTEN_FILES = frozenset({"index.html", "manifest.webmanifest", "cam-window.html"})
OLD_REWRITTEN_SUFFIXES = (".html", ".js", ".css", ".webmanifest")
_OLD_HUB_ADDRESS = re.compile(r"(?<![\w/.-])/hub/")
_MEDIA_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8", ".webmanifest": "application/manifest+json"}


def hub2_as_hub(name: str, text: str) -> str:
    """hub2's page, manifest and camera window as the main app at `/hub/`."""
    text = text.replace("/hub2/", "/hub/")
    if name == "manifest.webmanifest":
        return (text.replace('"name": "HobbyLab Hub (new)"', '"name": "HobbyLab Hub"')
                .replace('"short_name": "HobbyLab new"', '"short_name": "HobbyLab"'))
    return text.replace("<title>HobbyLab Hub (new)</title>", "<title>HobbyLab Hub</title>")


def old_hub_as_stary(name: str, text: str) -> str:
    """The frozen frontend's text as it must read at `/hub-stary/` (`/api/hub/` stays)."""
    text = _OLD_HUB_ADDRESS.sub("/hub-stary/", text)
    if name == "manifest.webmanifest":
        return (text.replace('"name": "HobbyLab Hub"', '"name": "HobbyLab Hub (old)"')
                .replace('"short_name": "HobbyLab"', '"short_name": "HobbyLab old"'))
    return re.sub(r"<title>(.*?)</title>", r"<title>\1 (old)</title>", text, count=1)


def rewritten_file(request: Request, path: Path, cache_control: str, transform: Any) -> Response:
    """A text file passed through `transform(name, text)`, with an ETag of the NEW bytes."""
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size, stat.st_ino, getattr(transform, "__name__", ""))
    found = _REWRITTEN.get(key)
    if found is None:
        if len(_REWRITTEN) > 512:
            _REWRITTEN.clear()
        body = transform(path.name, path.read_text(encoding="utf-8")).encode("utf-8")
        found = _REWRITTEN[key] = (body, '"' + hashlib.sha256(body).hexdigest()[:32] + '"')
    body, tag = found
    headers = {"Cache-Control": cache_control, "ETag": tag}
    asked = request.headers.get("if-none-match")
    if asked and (tag in [x.strip().removeprefix("W/") for x in asked.split(",")] or "*" in asked):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type=_MEDIA_TYPES.get(path.suffix, "text/plain"), headers=headers)


class SelectiveGZip:
    """gzip for the app's text answers (the snapshot JSON, the hub's JS, CSS
    and translations: about 1.4 MB on a cold start, a fifth of it after),
    with streams and already-compressed media left alone."""

    def __init__(self, app: Any, minimum_size: int = 1000) -> None:
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=minimum_size, compresslevel=6,
                                   exclude_content_types=NO_GZIP_TYPES)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope.get("path", "").startswith(NO_GZIP_PREFIXES):
            await self.app(scope, receive, send)
            return
        await self.gzip(scope, receive, send)


def create_app(
    settings: Settings | None = None,
    client: PartDbClient | None = None,
    queue: IntakeQueue | None = None,
    tester: TesterClient | None = None,
    kadr: KadrClient | None = None,
) -> FastAPI:
    """Zbuduj aplikację.

    `client` i `queue` wstrzykuje się w testach; w produkcji powstają
    w lifespanie, razem z migracją bazy kolejki.
    """
    settings = settings or load_settings()
    logging.basicConfig(level=settings.log_level)
    owns_client = client is None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.partdb = client or PartDbClient(
            settings.partdb_url,
            settings.partdb_api_token,
            timeout=settings.partdb_timeout,
        )
        # Inventory interface (HobbyLab Hub stage 1). Modules moved onto it
        # read through `app.state.store`; the rest still use the client.
        app.state.store = make_store(settings, app.state.partdb, injected=client)
        # Catalogue data for parts created from order lines (ADR-042).
        from .intake.orders import Background

        app.state.order_jobs = Background()
        if queue is not None:
            app.state.queue = queue
            app.state.proposals = ProposalStore(queue.db)
        else:
            database = Database(settings.bom_db_path)
            version = await database.amigrate()
            logger.info(
                "Kolejka intake: %s (schemat v%s)", settings.bom_db_path, version
            )
            app.state.queue = IntakeQueue(database, settings.intake_photo_dir)
            app.state.proposals = ProposalStore(database)
        if not settings.has_partdb_token:
            logger.warning(
                "PARTDB_API_TOKEN jest pusty — /health zgłosi stan degraded, "
                "a każdy zapis do Part-DB skończy się błędem autoryzacji"
            )
        # The assistant's schedule (ADR-031): one look every 30 s.
        ticker = None
        if settings.inventory_store == "sqlite" and getattr(app.state, "assistant", None) is not None:
            import asyncio

            async def assistant_loop() -> None:
                while True:
                    await asyncio.sleep(ASSISTANT_TICK_S)
                    try:
                        app.state.store.migrate()
                        await app.state.assistant.tick()
                    except Exception:  # noqa: BLE001 — a bad tick must not stop the next one
                        logger.exception("Harmonogram asystenta: przebieg pętli nie wyszedł")

            ticker = asyncio.create_task(assistant_loop())
        from contextlib import AsyncExitStack

        mcp_stack = AsyncExitStack()
        manager = getattr(app.state, "mcp_manager", None)
        if manager is not None:
            await mcp_stack.enter_async_context(manager.run())
        for agent_manager in [*getattr(app.state, "agent_mcp_managers", []),
                              *getattr(app.state, "chat_mcp_managers", [])]:
            await mcp_stack.enter_async_context(agent_manager.run())
        try:
            yield
        finally:
            await mcp_stack.aclose()
            if ticker is not None:
                ticker.cancel()
            if owns_client:
                await app.state.partdb.aclose()
            proxy = getattr(app.state, "module_proxy", None)
            if proxy is not None:
                await proxy.close()

    app = FastAPI(
        title="bom-agent",
        version=__version__,
        summary="Zapis, intake i wnioskowanie nad Part-DB",
        lifespan=lifespan,
    )
    app.add_middleware(SelectiveGZip)
    app.state.settings = settings  # tests flip `hub_frontend` on it (the flag is read per request)

    def apply_modules() -> None:
        """Clients of the bench modules from the app's settings (stage 7);
        `.env` gives only the starting values. Clients passed in (tests) stay."""
        from . import app_settings

        conf = app_settings.module_config()
        # A module on a bench (ADR-030) is reached through the hub's own relay,
        # so the intake's measurement and camera list keep working unchanged.
        from .bench import assignments

        on_bench = assignments()
        local = f"http://127.0.0.1:{os.environ.get('BOM_HTTP_PORT', '8091')}/api/hub/modules"
        for key in ("camera", "tester"):
            if key in on_bench:
                conf[key] = {**conf[key], "url": f"{local}/{key}/call", "enabled": True, "token": ""}
        if tester is None:
            t = conf["tester"]
            app.state.tester = TesterClient(
                t["url"] if t["enabled"] else "",
                token=t.get("token", ""),
                timeout=settings.tester_timeout,
            )
        if kadr is None:
            c = conf["camera"]
            app.state.kadr = KadrClient(c["url"] if c["enabled"] else "")

    app.state.tester = tester
    app.state.kadr = kadr
    apply_modules()

    @app.exception_handler(TesterError)
    async def tester_error_handler(_request: Any, exc: TesterError) -> JSONResponse:
        # 503: nasza usługa działa, nie ma urządzenia obok. Telefon pokazuje
        # powód w okienku pomiaru i pozwala spróbować jeszcze raz.
        return JSONResponse(status_code=503, content={"error": str(exc)})

    @app.exception_handler(IntakeError)
    async def intake_error_handler(_request: Any, exc: IntakeError) -> JSONResponse:
        # 400, nie 500: to są błędy użycia (pusty plik, zły stan), a telefon
        # ma pokazać powód, nie „coś poszło nie tak".
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.exception_handler(ProposalError)
    async def proposal_error_handler(_request: Any, exc: ProposalError) -> JSONResponse:
        # 409, nie 400: propozycja istnieje, ale operacja koliduje ze stanem
        # bazy (już zatwierdzona, dedup wymaga rozstrzygnięcia). Telefon ma
        # pokazać powód, a nie „coś poszło nie tak".
        content: dict[str, Any] = {"error": str(exc)}
        if exc.similar:
            content["similar"] = exc.similar
        return JSONResponse(status_code=409, content=content)

    @app.middleware("http")
    async def one_request_one_action(request: Any, call_next: Any) -> Any:
        # Every write request is one thing the person did: all its writes go
        # into one history batch and "Undo" takes them back together.
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            with one_action():
                return await call_next(request)
        return await call_next(request)

    @app.get("/health", tags=["diagnostyka"])
    async def health() -> dict[str, Any]:
        """Zawsze 200 — stan warstwy magazynowej jest w treści.

        Zwracanie 5xx, gdy to Part-DB leży, mieszałoby dwa różne pytania:
        „czy usługa żyje" i „czy zależność żyje". Orkiestrator ma wiedzieć,
        że sam `bom-agent` wstał.
        """
        status = await app.state.partdb.ping()
        queue_counts = await app.state.queue.counts()
        ok = status.ok
        inventory: dict[str, Any] = {"store": settings.inventory_store}
        if settings.inventory_store == "sqlite":
            # Our own database is the inventory; Part-DB is only reported
            # (stopped after stage 4 — that is not a fault).
            try:
                inventory["parts"] = len(await app.state.store.list_parts())
                ok = True
            except Exception as exc:  # noqa: BLE001 — health must answer
                inventory["error"] = str(exc)
                ok = False
        return {
            "service": "bom-agent",
            "version": __version__,
            "status": "ok" if ok else "degraded",
            **inventory,
            "partdb": {
                "url": settings.partdb_url,
                "reachable": status.reachable,
                "authorized": status.authorized,
                "latency_ms": status.latency_ms,
                "total_parts": status.total_parts,
                "error": status.error,
            },
            "intake": queue_counts,
        }

    # --- API kolejki intake -------------------------------------------------

    @app.post("/api/intake/photo", status_code=201, tags=["intake"])
    async def upload_photo(
        photo: UploadFile,
        location_hint: str | None = Form(default=None),
        parent_id: int | None = Form(default=None),
        recovery: str | None = Form(default=None),
        whole_box: str | None = Form(default=None),
    ) -> dict[str, Any]:
        """Zdjęcie pojemnika z telefonu → kolejka.

        `whole_box` (P8.11) = id pudełka z siatką: to zdjęcie całego pudełka,
        tnie się na przegródki (docs/zdjecie-pudelka-hub2.md). Gdy trybu nie da
        się ustawić, zdjęcie i tak zostaje — powód jest w `whole_box_error`.

        `recovery` (JSON) = sztuka wylutowana z płytki, wysłana z Kadru
        (ADR-027). `location_hint` jest wtedy przegródką tymczasową: musi być
        wolna (409), a brakującą przegródkę zakładamy w Part-DB.

        Zwraca od razu, bez rozpoznawania. Rozpoznaje agent, później,
        narzędziem `intake_pending()` (ADR-005).

        `parent_id` znaczy „to kolejne ujęcie tej samej rzeczy" (#66):
        moduł sfotografowany z wierzchu i od spodu ma zostać jednym
        elementem, nie dwoma. Odpowiedzią jest wtedy pozycja główna.
        """
        content_type = resolve_image_type(
            photo.content_type or "", photo.filename or ""
        )
        if content_type is None:
            raise HTTPException(
                status_code=415,
                detail=(
                    f"Typ {photo.content_type or 'nieznany'} "
                    f"(plik {photo.filename or 'bez nazwy'}) nie jest obsługiwany. "
                    f"Dozwolone: {', '.join(sorted(ALLOWED_IMAGE_TYPES))}"
                ),
            )

        content = await photo.read()
        if len(content) > MAX_PHOTO_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Zdjęcie ma {len(content) // 1024 // 1024} MB, "
                    f"limit to {MAX_PHOTO_BYTES // 1024 // 1024} MB"
                ),
            )

        recovery_data: dict[str, Any] | None = None
        if recovery and not parent_id:
            try:
                recovery_data = json.loads(recovery)
                if not isinstance(recovery_data, dict):
                    raise ValueError("to nie obiekt JSON")
            except ValueError as exc:
                raise HTTPException(400, f"Pole recovery: zły JSON ({exc})") from exc
            if recovery_data.get("bag"):
                # Za duże do przegródki (wentylator, zasilacz): leży w torebce
                # z numerem pozycji („P692”), bez przegródki tymczasowej.
                location_hint = None
                recovery_data["slot"] = None
            else:
                try:
                    location_hint = await rec.check_free(
                        app.state.queue, app.state.store, location_hint or ""
                    )
                    await rec.ensure_slot(app.state.store, location_hint)
                except rec.SlotTaken as exc:
                    raise HTTPException(409, str(exc)) from exc
                except rec.RecoveryError as exc:
                    raise HTTPException(400, str(exc)) from exc
                recovery_data["slot"] = location_hint

        item = await app.state.queue.add_photo(
            content,
            suffix=ALLOWED_IMAGE_TYPES[content_type],
            location_hint=location_hint,
            parent_id=parent_id,
            recovery=recovery_data,
        )
        logger.info(
            "Intake: zdjęcie #%s (%s kB, ujęć: %s, lokalizacja: %s)",
            item.id,
            len(content) // 1024,
            len(item.shots) or 1,
            item.location_hint or "brak",
        )
        if whole_box and not parent_id and not recovery_data:
            from .intake.queue import IntakeError as _IntakeError
            from .intake.whole_box import WholeBoxError
            from .web_whole_box import set_mode

            try:
                await set_mode(app, item.id, whole_box)
            except (WholeBoxError, _IntakeError) as exc:
                out = item.as_dict()
                out["whole_box_error"] = str(exc)
                return out
            item = await app.state.queue.get(item.id)
        return item.as_dict()

    @app.post("/api/intake/voice", status_code=201, tags=["intake"])
    async def upload_voice(
        text: str = Form(...), location_hint: str | None = Form(default=None)
    ) -> dict[str, Any]:
        """Dyktowanie z klawiatury telefonu → kolejka (ADR-006).

        Tekst nie jest tu parsowany. Rozbiciem `"kuweta B3, dużo 100nF"`
        na rekordy zajmuje się agent, bo to wymaga wiedzy o elektronice,
        a nie wyrażeń regularnych.
        """
        item = await app.state.queue.add_text(text, location_hint=location_hint)
        # Tekst jest od razu zleceniem (#75). Zdjęcie czeka na „Rozpoznaj",
        # bo dokładasz do niego ujęcie spodu (#66); lista wpisana palcem jest
        # kompletna w chwili wysłania, a jej wiersz nie ma przycisku zlecenia.
        item = await app.state.queue.request_recognition(item.id)
        logger.info("Intake: dyktowanie #%s (%s znaków)", item.id, len(text))
        return item.as_dict()

    @app.post("/api/intake/order", status_code=201, tags=["intake"])
    async def upload_order(
        document: UploadFile, delivery: str = Form(default="in_transit")
    ) -> dict[str, Any]:
        """A supplier order document → queue (ADR-042): a PDF invoice or
        packing list, or a screenshot of the order. Recognition is asked for
        at once — the document is complete when it is sent."""
        from .intake.orders import PDF_SUFFIX, PDF_TYPE, is_pdf

        content = await document.read()
        if len(content) > MAX_PHOTO_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Plik ma {len(content) // 1024 // 1024} MB, "
                    f"limit to {MAX_PHOTO_BYTES // 1024 // 1024} MB"
                ),
            )
        declared = (document.content_type or "").split(";")[0].strip().lower()
        named_pdf = Path(document.filename or "").suffix.lower() == PDF_SUFFIX
        if declared == PDF_TYPE or (declared in VAGUE_TYPES and named_pdf):
            if not is_pdf(content):
                raise HTTPException(415, "Ten plik nie jest PDF-em.")
            suffix = PDF_SUFFIX
        else:
            image_type = resolve_image_type(declared, document.filename or "")
            if image_type is None:
                raise HTTPException(
                    status_code=415,
                    detail=(
                        f"Typ {document.content_type or 'nieznany'} "
                        f"(plik {document.filename or 'bez nazwy'}) nie jest "
                        "obsługiwany. Wyślij PDF albo zrzut ekranu (obraz)."
                    ),
                )
            suffix = ALLOWED_IMAGE_TYPES[image_type]
        twin = await app.state.queue.same_document(content)
        if twin is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Ten sam plik jest już w kolejce jako zamówienie #{twin.id} "
                    f"({twin.payload_text or 'bez nazwy'}) — nie dodaję drugi raz."
                ),
            )
        try:
            item = await app.state.queue.add_order(
                content,
                suffix=suffix,
                filename=document.filename or "",
                delivery=delivery,
            )
        except IntakeError as exc:
            raise HTTPException(400, str(exc)) from exc
        item = await app.state.queue.request_recognition(item.id)
        logger.info(
            "Intake: zamówienie #%s (%s, %s kB)",
            item.id,
            item.payload_text,
            len(content) // 1024,
        )
        out = item.as_dict()
        if getattr(app.state, "wake", None) is not None:
            try:
                out["wake"] = (await app.state.wake("recognize"))["status"]
            except Exception:  # noqa: BLE001 — the request is saved; the schedule picks it up
                logger.exception("Budzenie asystenta po zamówieniu nie wyszło")
        return out

    @app.post("/api/intake/{item_id}/delivery", tags=["intake"])
    async def order_delivery(item_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """An order's parcel: `{"delivery": "arrived"}` once it is on the
        table (its lines can be approved), `"in_transit"` to undo."""
        try:
            item = await app.state.queue.set_delivery(
                item_id, str(body.get("delivery") or "")
            )
        except IntakeError as exc:
            raise HTTPException(400, str(exc)) from exc
        return item.as_dict()

    @app.post("/api/intake/{item_id}/order-place", tags=["intake"])
    async def order_place(item_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """One place for a whole order (P8.12a, ADR-048): `{"location": "K05"}`
        sets the place of every waiting line — the field a line's own choice
        writes (`PATCH /api/proposals/{id}`), so approval puts each thing
        there. `{"restore": previous}` undoes it exactly. Lines already
        approved or rejected stay; each line's `box_hint` (its target) stays."""
        from .locations import match_location

        try:
            item = await app.state.queue.get(item_id)
        except IntakeError as exc:
            raise HTTPException(404, str(exc)) from exc
        if item.kind != "order":
            raise HTTPException(409, "To nie jest zamówienie — miejsce wybiera się przy rzeczy.")
        if "restore" in body:
            raw = body.get("restore")
            try:
                restore = {int(r["proposal_id"]): (None if r.get("location") is None else str(r["location"]))
                           for r in raw}
            except (TypeError, KeyError, ValueError, AttributeError) as exc:
                raise HTTPException(422, "`restore` to lista {proposal_id, location}.") from exc
            previous = await app.state.proposals.set_item_locations(item_id, restore=restore)
            return {"item_id": item_id, "location": None, "changed": len(previous), "previous": previous}
        wanted = str(body.get("location") or "").strip()
        if not wanted:
            raise HTTPException(400, "Podaj `location` — pudełko dla całego zamówienia.")
        loc = match_location(await app.state.store.list_locations(), wanted)
        if loc is None:
            raise HTTPException(404, f"Nie ma pudełka {wanted!r}.")
        if loc.path and loc.path[0] == rec.ROOT:
            raise HTTPException(409, f"{loc.code} to przegródka odzysku — zamówienie tam nie trafia.")
        previous = await app.state.proposals.set_item_locations(item_id, loc.code)
        logger.info("Intake: zamówienie #%s → %s (%s linii)", item_id, loc.code, len(previous))
        return {"item_id": item_id, "location": loc.code, "changed": len(previous), "previous": previous}

    @app.post("/api/intake/{item_id}/order-name", tags=["intake"])
    async def order_name(item_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """The person's own name for an order: `{"name": "…"}`; empty removes it."""
        try:
            item = await app.state.queue.set_order_name(item_id, str(body.get("name") or ""))
        except IntakeError as exc:
            raise HTTPException(400, str(exc)) from exc
        return item.as_dict()

    @app.get("/api/intake/{item_id}/document", tags=["intake"])
    async def intake_document(item_id: int) -> Response:
        """The uploaded order document itself, to compare with the cards."""
        item = await app.state.queue.get(item_id)
        if item.kind != "order" or not item.payload_path:
            raise HTTPException(status_code=404, detail="Ta pozycja nie ma dokumentu")
        path = Path(item.payload_path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Pliku nie ma na dysku")
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Content-Disposition": "inline"},
        )

    @app.get("/api/intake", tags=["intake"])
    async def list_intake(status: str | None = None, limit: int = 50) -> dict[str, Any]:
        items = await app.state.queue.list(status=status, limit=min(limit, 200))

        def dump(item: Any) -> dict[str, Any]:
            data = item.as_dict()
            # Link do karty części budujemy tutaj (#69): po przełączeniu na
            # własną bazę to karta w Warsztacie, przed — rekord w Part-DB.
            for record in data.get("created_parts", []):
                if record.get("part_id") is not None:
                    record["url"] = (
                        f"/#c/{record['part_id']}"
                        if settings.inventory_store == "sqlite"
                        else settings.partdb_part_url(record["part_id"])
                    )
            return data

        # Ile propozycji czeka na decyzję przy każdej pozycji. Po tym PWA
        # rozróżnia „czeka na rozpoznanie" od „czeka na Twoje OK" — bez
        # dokładania stanu do kolejki (ADR-021).
        pending = await app.state.proposals.list(status="pending", limit=500)
        per_item: dict[int, int] = {}
        for proposal in pending:
            per_item[proposal.item_id] = per_item.get(proposal.item_id, 0) + 1

        wrote = await app.state.proposals.last_written()
        boxed = [item for item in items if item.whole_box]
        box_locations = await app.state.store.list_locations() if boxed else []
        payload = []
        for item in items:
            data = dump(item)
            if item.whole_box:
                # P8.11: the "whole box M19" badge needs the box's code.
                from .intake import whole_box as wb

                data["whole_box"] = wb.summary(item, box_locations)
            data["proposals_pending"] = per_item.get(item.id, 0)
            # Additive (P8.8): when the assistant last wrote a proposal for this item, or null.
            data["assistant_at"] = wrote.get(item.id)
            payload.append(data)

        counts = await app.state.queue.counts()
        counts["awaiting_review"] = len(per_item)
        counts["proposals_pending"] = len(pending)
        return {"items": payload, "counts": counts}

    @app.get("/api/intake/{item_id}/photo", tags=["intake"])
    async def intake_photo(
        item_id: int, crop: str | None = None, w: int | None = None
    ) -> Response:
        """Podgląd zdjęcia — PWA pokazuje miniaturę tego, co przed chwilą
        wysłałeś, żeby dało się od razu zobaczyć, że ujęcie jest nieostre.

        `crop=x,y,w,h` (ułamki krawędzi, po obrocie z EXIF) oddaje **fragment**
        kadru. Tym adresem jedna płytka z grupowego zdjęcia trafia jako
        własne zdjęcie do własnej części w Part-DB (#72): wycinek nie jest
        osobnym plikiem, tylko czterema liczbami w adresie, więc oryginał
        zostaje jedynym plikiem do backupu, a zła ramka poprawia się
        podmianą adresu załącznika.
        """
        item = await app.state.queue.get(item_id)
        if item.kind != "photo" or not item.payload_path:
            raise HTTPException(status_code=404, detail="Ta pozycja nie ma zdjęcia")
        path = Path(item.payload_path)
        if not path.is_file():
            raise HTTPException(
                status_code=410, detail="Plik zdjęcia zniknął z dysku serwera"
            )

        if crop is None and w is None:
            media_type = (
                mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            )
            return FileResponse(path, media_type=media_type)

        # `w` to dłuższy bok w pikselach — miniatura w liście Warsztatu
        # (ADR-022). Tylko kilka rozmiarów, żeby adres nie stał się
        # generatorem dowolnych obrazów na zamówienie.
        if w is not None and w not in PHOTO_EDGES:
            raise HTTPException(
                status_code=400,
                detail=f"w={w} — dozwolone: {', '.join(map(str, sorted(PHOTO_EDGES)))}",
            )
        box = None
        if crop is not None:
            try:
                box = CropBox.parse(crop)
            except CropError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Wycinek liczymy przy każdym żądaniu, ale adres jest niezmienny
        # (te same cztery liczby dają ten sam obraz), więc niech go trzyma
        # przeglądarka i Part-DB, a nie nasz dysk.
        headers = {"Cache-Control": "public, max-age=86400"}
        if w is None:
            fragment = prepare_for_agent(path, crop=box)
            return Response(
                content=fragment.data, media_type="image/jpeg", headers=headers
            )

        # Miniatury trzymamy na dysku. Zmniejszenie oryginału z telefonu
        # (4080 px, kilka MB) trwa kilkaset milisekund, a lista kategorii
        # w Warsztacie prosi o kilkadziesiąt naraz. Plik pochodny można
        # skasować w każdej chwili — odtworzy się z oryginału — dlatego leży
        # obok katalogu zdjęć, poza nocną kopią (`deploy/backup.sh`).
        # Nazwa pliku oryginału w kluczu: SQLite oddaje numer skasowanej
        # ostatniej pozycji następnej, więc sam numer wskazywał miniaturę
        # CUDZEGO zdjęcia (zmierzone 2026-11-12: #344 pokazywał skasowany test).
        key = f"{item_id}-{path.stem}-{w}-{box.as_param() if box else 'full'}"
        key = key.replace(",", "_")
        cached = app.state.queue.photo_dir.parent / "thumbs" / f"{key}.jpg"
        if not cached.is_file():
            fragment = prepare_for_agent(path, crop=box, max_edge=w)
            cached.parent.mkdir(parents=True, exist_ok=True)
            partial = cached.with_suffix(".tmp")
            partial.write_bytes(fragment.data)
            partial.replace(cached)
        return FileResponse(cached, media_type="image/jpeg", headers=headers)

    @app.post("/api/intake/{item_id}/reject", tags=["intake"])
    async def reject_intake(item_id: int, note: str = Form(...)) -> dict[str, Any]:
        """Odrzucenie z powodem. Plik zostaje na dysku — przy nieudanym
        ujęciu chcesz zobaczyć, co poszło nie tak, zanim zrobisz drugie."""
        item = await app.state.queue.reject(item_id, note)
        return item.as_dict()

    @app.delete("/api/intake/{item_id}", tags=["intake"])
    async def delete_intake(item_id: int) -> dict[str, Any]:
        """Skasowanie pozycji razem ze zdjęciem — dla ujęć, które nie
        powinny były powstać: palec przed obiektywem, przypadkowy plik
        z galerii, podwójna wysyłka.

        Zatwierdzonych pozycji nie usuwamy: wskazują na części zapisane
        w Part-DB i są jedynym śladem pozwalającym ten zapis cofnąć.
        """
        item = await app.state.queue.delete(item_id)
        logger.info("Intake: usunięto pozycję #%s (%s)", item.id, item.kind)
        return {"deleted": item.id, "kind": item.kind}

    @app.delete("/api/intake/{item_id}/shots/{shot_id}", tags=["intake"])
    async def delete_intake_shot(item_id: int, shot_id: int) -> dict[str, Any]:
        """Usunięcie jednego ujęcia rzeczy — dubel, rozmazane zdjęcie.
        Rzecz zostaje; odpowiedzią jest pozycja z pozostałymi ujęciami."""
        item = await app.state.queue.delete_shot(item_id, shot_id)
        logger.info("Intake: z pozycji #%s usunięto ujęcie #%s", item.id, shot_id)
        return item.as_dict()

    @app.post("/api/intake/{item_id}/qty", tags=["intake"])
    async def set_intake_qty(item_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Ile sztuk (`{"qty": 3}`, `null` kasuje). Gdy rzecz ma już jedną
        propozycję, poprawiamy w niej ilość — inaczej karta pokazywałaby starą."""
        # `kind` (stage 5, optional): "exact" (default), "approx" or "some".
        given = body.get("kind") is not None
        try:
            item = await app.state.queue.set_qty(
                item_id, body.get("qty"), body.get("kind") or "exact"
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Ilość ma być liczbą") from exc
        if item.qty or (given and item.qty_kind == "some"):
            pending = await app.state.proposals.list(item_id=item.id, status="pending")
            if len(pending) == 1:
                if not given:
                    changes: dict[str, Any] = {
                        "amount": item.qty, "instock_unknown": False
                    }
                else:  # the shape decides; `bucket` would override the number
                    changes = {
                        "amount": item.qty or 0,
                        "instock_unknown": item.qty_unknown,
                        "bucket": "",
                    }
                await app.state.proposals.edit(pending[0].id, changes)
        return item.as_dict()

    @app.post("/api/intake/{item_id}/shots/{shot_id}/main", tags=["intake"])
    async def set_main_intake_shot(item_id: int, shot_id: int) -> dict[str, Any]:
        """To ujęcie jako zdjęcie główne — zamiast kasować słabsze."""
        item = await app.state.queue.set_main_shot(item_id, shot_id)
        logger.info("Intake: pozycja #%s, zdjęcie główne z ujęcia #%s", item.id, shot_id)
        return item.as_dict()

    # --- propozycje do zatwierdzenia (ADR-021) ------------------------------

    def reviewer() -> ProposalReviewer:
        """Zatwierdzanie idzie przez ten sam `IntakeCommitter`, co w czacie."""
        reviewer = ProposalReviewer(
            app.state.proposals,
            app.state.queue,
            IntakeCommitter(app.state.store),
            settings.intake_photo_url,
        )
        reviewer.schematic_url = lambda part_id: (
            f"{settings.public_base_url}/api/warsztat/parts/{part_id}/schematic.svg"
        )

        async def order_line(
            part_id: int, payload: dict[str, Any], created: bool
        ) -> list[str]:
            from .intake import orders

            store = app.state.store
            warnings = await orders.record_offer(store, part_id, payload)
            if created:
                warnings += await orders.describe_new_part(store, part_id, payload)
            catalog = make_catalog(settings, app.state.partdb)
            source = orders.catalogue_source(payload, catalog) if created else None
            if source is not None:
                key, number = source
                app.state.order_jobs.run(
                    lambda: orders.enrich_new_part(store, catalog, part_id, key, number)
                )
            return warnings

        reviewer.after_order_line = order_line

        async def direct_enrich(
            part_id: int, payload: dict[str, Any], item: Any
        ) -> dict[str, Any]:
            """A part added at once (stage 5): ask the assistant to complete the
            card (a `review` job) and wake it. Never raises past the warnings —
            the part is written already."""
            from .manual_add import direct_review_note

            out: dict[str, Any] = {"warnings": [], "job": None, "wake": ""}
            typed = item.payload_text or payload.get("name") or ""
            try:
                out["job"] = await aj.ask_review(
                    job_board(), app.state.store, part_id, direct_review_note(typed)
                )
            except (aj.JobError, StoreError, OSError, ValueError) as exc:
                logger.warning("Zlecenie dla asystenta przy #%s: %s", part_id, exc)
                out["warnings"].append(f"Zlecenie dla asystenta nie powstało: {exc}")
                return out
            if getattr(app.state, "wake", None) is not None:
                try:
                    out["wake"] = str((await app.state.wake("review"))["status"])
                except Exception as exc:  # noqa: BLE001 — the job is saved; the schedule picks it up
                    logger.exception("Budzenie asystenta po dodaniu od razu nie wyszło")
                    out["warnings"].append(f"Asystent nie został obudzony: {exc}")
            return out

        reviewer.after_direct = direct_enrich
        reviewer.line_photo_url = lambda proposal_id, version: (
            f"{settings.public_base_url}/api/proposals/{proposal_id}/photo?v={version}"
        )
        return reviewer

    @app.post("/api/intake/{item_id}/note", tags=["intake"])
    async def set_photo_note(
        item_id: int, text: str = Form(default="")
    ) -> dict[str, Any]:
        """Notatka do zdjęcia: ile sztuk, co to jest, czego nie widać (#75).

        Agent czyta ją razem z obrazem. Pusty tekst kasuje notatkę.
        """
        item = await app.state.queue.set_photo_note(item_id, text)
        logger.info("Intake: notatka do zdjęcia #%s (%s znaków)", item.id, len(text))
        return item.as_dict()

    @app.post("/api/intake/{item_id}/location", tags=["intake"])
    async def set_location_hint(
        item_id: int, text: str = Form(default="")
    ) -> dict[str, Any]:
        """Pudełko, do którego rzecz trafi po zatwierdzeniu (#77).

        Podpowiedź, nie przypisanie — zapisuje się dopiero z częścią.
        Pusty tekst kasuje wskazanie.
        """
        # Przegródka odzysku (P1-05, Odzysk/1/P1-05) — rzecz staje się sztuką
        # z odzysku: przegródka zajęta, potem „Do odłożenia” (ADR-027).
        slot = rec.slot_from_hint(text)
        if slot:
            try:
                item = await rec.assign_slot(app.state.queue, app.state.store, item_id, slot)
            except rec.SlotTaken as exc:
                raise HTTPException(409, str(exc)) from exc
            except rec.RecoveryError as exc:
                raise HTTPException(400, str(exc)) from exc
            logger.info("Intake: #%s do przegródki odzysku %s", item.id, slot)
            return item.as_dict()
        item = await app.state.queue.set_location_hint(item_id, text)
        if item.recovery and item.recovery.get("manual"):
            # Wyjęta z przegródki odzysku do zwykłego pudełka — już nie odzysk.
            item = await app.state.queue.update_recovery(item.id, None)
        logger.info("Intake: pudełko dla #%s → %s", item.id, item.location_hint or "brak")
        return item.as_dict()

    # --- Kadr: kamery stanowiska (ADR-025) -----------------------------------

    NO_STORE = {"Cache-Control": "no-store"}

    @app.get("/api/kadr/cameras", tags=["kadr"])
    async def kadr_cameras() -> dict[str, Any]:
        """Kamery Kadru do wyboru źródła zdjęcia. Zawsze 200 — „Kadru nie ma”
        to normalny stan (np. komputer przy stole wyłączony)."""
        kadr = app.state.kadr
        if not kadr.configured:
            reason = "Kadr nie jest skonfigurowany"
            return {"available": False, "reason": reason, "cameras": []}
        try:
            listing = await kadr.cameras()
        except KadrError as exc:
            return {"available": False, "reason": str(exc), "cameras": []}
        return {"available": True, **listing}

    @app.get("/api/kadr/cameras/{camera}/thumb.jpg", tags=["kadr"])
    async def kadr_thumb(camera: str) -> Response:
        try:
            data = await app.state.kadr.thumb(camera)
        except KadrError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(data, media_type="image/jpeg", headers=NO_STORE)

    @app.post("/api/kadr/open", tags=["kadr"])
    async def kadr_open(camera: str) -> dict[str, Any]:
        """Wizjer: przełącz Kadr na kamerę. `previous` wraca w `/close`."""
        try:
            return {"previous": await app.state.kadr.open(camera)}
        except KadrError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/kadr/close", tags=["kadr"])
    async def kadr_close(previous: str | None = None) -> dict[str, Any]:
        try:
            await app.state.kadr.close(previous)
        except KadrError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"ok": True}

    @app.get("/api/kadr/frame.jpg", tags=["kadr"])
    async def kadr_frame(scale: float = 0.5) -> Response:
        """Klatka podglądu dla wizjera (telefon pobiera je po kolei)."""
        try:
            data = await app.state.kadr.frame(min(max(scale, 0.1), 1.0))
        except KadrError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return Response(data, media_type="image/jpeg", headers=NO_STORE)

    @app.post("/api/kadr/shot", tags=["kadr"])
    async def kadr_shot(
        camera: str,
        x0: float = 0.0,
        y0: float = 0.0,
        x1: float = 1.0,
        y1: float = 1.0,
    ) -> Response:
        """Zdjęcie z kamery Kadru, opcjonalnie wycinek (ułamki 0–1) — kadr
        cyfrowy z wizjera w pełnej rozdzielczości. Niczego nie zapisuje:
        telefon dostaje plik i wysyła go tą samą drogą co zdjęcie z aparatu."""
        try:
            data = await app.state.kadr.shot(camera)
        except KadrError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        try:
            data = crop_fraction(data, x0, y0, x1, y1)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return Response(data, media_type="image/jpeg", headers=NO_STORE)

    # --- pomiar elementu: ic-tester (ADR-026, wcześniej ADR-023) -----------

    @app.get("/api/tester/status", tags=["tester"])
    async def tester_status() -> dict[str, Any]:
        """Czy tester jest dostępny. Zawsze 200 — odpowiedź jest w treści,
        bo „testera nie ma" to normalny stan, a nie błąd aplikacji."""
        tester_ = app.state.tester
        if not tester_.configured:
            return {
                "configured": False,
                "available": False,
                "error": "Tester nie jest skonfigurowany (TESTER_URL)",
            }
        try:
            status = await tester_.status()
        except TesterError as exc:
            return {"configured": True, "available": False, "error": str(exc)}
        mega = status.get("mega") or {}
        if not mega.get("connected"):
            return {
                "configured": True,
                "available": False,
                "fw": status.get("version"),
                "error": "ic-tester działa, ale Arduino Mega nie jest podłączone",
            }
        return {"configured": True, "available": True, "fw": status.get("version")}

    @app.post("/api/tester/measure", tags=["tester"])
    async def tester_measure() -> dict[str, Any]:
        """Zmierz element w stykach 1–3 ic-testera (2–3 s). Niczego nie zapisuje.

        Odpowiedź to już nasz format (`measurement.from_tester`): `part`, `ok`,
        `pins`, `values`, `summary`, `tester_id`, `ts`. `ok=false` (nic w
        podstawce, albo układ scalony) to wynik, nie błąd — telefon pokazuje
        wtedy `hint`. Dołączenie do zdjęcia to osobny krok:
        `POST /api/intake/{id}/measurement`.
        """
        result = from_tester(await app.state.tester.measure())
        logger.info(
            "Tester: pomiar #%s → %s", result.get("tester_id"), result.get("part")
        )
        return result

    @app.get("/api/schematic.svg", tags=["tester"])
    async def schematic_preview(measurement: str = "", lines: str = "") -> Response:
        """Rysunek z pomiaru — okienko pomiaru przed „Dołącz”. Nic nie zapisuje.

        `measurement` = JSON pomiaru (nowy z ic-testera albo stary z `lines`);
        `lines` = sama lista linijek starego testera (zgodność wstecz).
        """
        try:
            if measurement:
                data = json.loads(measurement)
            else:
                data = {"lines": json.loads(lines or "[]")}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="pomiar to nie JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("lines", []), list):
            raise HTTPException(status_code=400, detail="zły kształt pomiaru")
        svg = render_svg(model_from_measurement(data))
        return Response(content=svg, media_type="image/svg+xml",
                        headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/api/warsztat/parts/{part_id}/schematic.svg", tags=["warsztat"])
    async def schematic_for_part(part_id: int) -> Response:
        """Rysunek elementu z parametrów części w grupie „Pomiar testerem”
        (pomiary z ic-testera i starsze z LCR-T4).

        Ten adres podpinamy w Part-DB jako załącznik, więc rysunek zawsze
        zgadza się z parametrami — zmiana parametru zmienia rysunek.
        """
        part = await app.state.store.get_part(part_id)
        values = {
            p.name: p.value
            for p in part.params
            if p.group == MEASUREMENT_GROUP and p.name
        }
        if not values:
            raise HTTPException(status_code=404, detail="Ta część nie ma pomiaru")
        footer = f"{part.name} · {values.get('Pomiar (tester)', '')}"
        svg = render_svg(model_from_parameters(values), footer.strip(" ·"))
        return Response(content=svg, media_type="image/svg+xml",
                        headers={"Cache-Control": "no-cache"})

    @app.post("/api/intake/{item_id}/measurement", tags=["intake"])
    async def set_measurement(
        item_id: int, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Dołącz pomiar z ic-testera do zdjęcia (ADR-026). `{}` odpina pomiar.

        Agent rozpoznający zdjęcie dostaje go razem z obrazem, a zatwierdzenie
        propozycji zapisuje go jako parametry nowej części w Part-DB.
        """
        item = await app.state.queue.set_measurement(item_id, body or None)
        logger.info(
            "Intake: pomiar przy #%s → %s",
            item.id, (item.measurement or {}).get("part", "odpięty"),
        )
        return item.as_dict()

    @app.post("/api/intake/{item_id}/recognize", tags=["intake"])
    async def request_recognition(item_id: int, wanted: bool = True) -> dict[str, Any]:
        """Zleć rozpoznanie tej pozycji — albo zdejmij zlecenie.

        To jawne zlecenie, nie zgoda na przemiał kolejki: automat (#75)
        bierze wyłącznie oznaczone pozycje, bo zdjęcie nieoznaczone bywa
        niekompletne — dokładasz do niego ujęcie spodu (#66).
        """
        item = await app.state.queue.request_recognition(item_id, wanted=wanted)
        logger.info(
            "Intake: pozycja #%s %s do rozpoznania",
            item.id,
            "zlecona" if wanted else "zdjęta ze zleceń",
        )
        out = item.as_dict()
        # „Rozpoznaj” budzi asystenta od razu, nie czeka na harmonogram.
        if wanted and getattr(app.state, "wake", None) is not None:
            try:
                out["wake"] = (await app.state.wake("recognize"))["status"]
            except Exception:  # noqa: BLE001 — the request itself is saved; the schedule picks it up
                logger.exception("Budzenie asystenta po „Rozpoznaj” nie wyszło")
        return out

    @app.get("/api/proposals", tags=["propozycje"])
    async def list_proposals(
        status: str = "pending", item_id: int | None = None, limit: int = 200
    ) -> dict[str, Any]:
        """Propozycje do odklikania na telefonie, pogrupowane po pozycji.

        Miniatura każdej karty to **wycinek** z tą jedną płytką (#72) —
        adres jest w propozycji, policzony przy rozpoznaniu.
        """
        proposals = await app.state.proposals.list(
            item_id=item_id,
            status=None if status == "all" else status,
            limit=min(limit, 500),
        )
        cards = [proposal.as_dict() for proposal in proposals]
        try:
            await add_slot_hints(cards)
        except Exception:  # noqa: BLE001 — a hint only; the list itself must come
            logger.exception("Podpowiedź przegródki nie wyszła")
        return {
            "proposals": cards,
            "counts": await app.state.proposals.counts(),
        }

    async def waiting_places(cards: list[dict[str, Any]]) -> tuple[list[tuple[dict[str, Any], Any, str]], set[str]]:
        """Waiting cards whose place is still the assistant's proposal — (card,
        queue item, box hint) — and the places other waiting things have already
        been given by the person (`taken`)."""
        items: dict[int, Any] = {}
        open_cards: list[tuple[dict[str, Any], Any, str]] = []
        taken: set[str] = set()
        for card in cards:
            if card["status"] != "pending":
                continue
            if card["item_id"] not in items:
                items[card["item_id"]] = await app.state.queue.get(card["item_id"])
            item = items[card["item_id"]]
            chosen = str(card["payload"].get("location") or item.location_hint or "")
            if chosen:
                taken.add(chosen.casefold())
                continue
            hint = str(card["payload"].get("box_hint") or item.as_dict().get("box_hint") or "")
            if not item.recovery:
                open_cards.append((card, item, hint))
        return open_cards, taken

    async def place_context() -> dict[str, Any]:
        """What every place decision reads: boxes, parts, and the sections when
        the store has more than one (ADR-044; one section = no check)."""
        store = app.state.store
        locations = await store.list_locations()
        parts = await store.list_parts()
        try:
            sections = await store.list_sections()
        except Exception:  # noqa: BLE001 — a store without sections
            sections = []
        categories = await store.list_categories() if len(sections) >= 2 else []
        return {"locations": locations, "parts": parts, "sections": sections, "categories": categories}

    def thing_of(payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        """The thing a place is sought for, from a proposal's payload."""
        from .locations import category_section

        fields = payload.get("fields") or {}
        category = str(payload.get("category") or "")
        section = (category_section(ctx["categories"], ctx["sections"], category)
                   if len(ctx["sections"]) >= 2 else None)
        return {
            "name": str(payload.get("name") or ""), "mpn": str(payload.get("mpn") or ""), "category": category,
            "package": str(payload.get("package") or fields.get("package") or ""),
            "mount": str(payload.get("mount") or fields.get("mount") or ""), "section": section,
        }

    _UNKNOWN: Any = object()

    def walk_for(thing: dict[str, Any], hint: str, ctx: dict[str, Any], taken: Any = (),
                 exclude: Any = (), limit: int = 10, known: Any = _UNKNOWN,
                 of_box: dict[int, int | None] | None = None) -> dict[str, Any]:
        """`known` / `of_box`: what the caller has worked out already for the
        same thing and the same ctx (P5.9 — the listing asked twice per card)."""
        from .locations import known_place, place_walk

        if known is _UNKNOWN:
            known = known_place(ctx["locations"], ctx["parts"], thing["name"], thing["mpn"], category=thing["category"])
        return place_walk(
            ctx["locations"], ctx["parts"], hint=hint, name=thing["name"], mpn=thing["mpn"],
            section=thing["section"], package=thing["package"], mount=thing["mount"], known=known,
            taken=taken, exclude=exclude, limit=limit, of_box=of_box,
        )

    # P5.9: the place hints of one listing, kept per data stamp (see
    # `place_stamp`). Key: (stamp, the cards as read); value: what
    # `add_slot_hints` added to each card, by proposal id.
    _SLOT_KEYS = ("slot_hint", "box_state", "place_alternatives")
    app.state.slot_hint_cache = {}
    app.state.slot_hint_lock = None

    def place_stamp() -> str | None:
        """Everything the place hints read: the inventory file and the queue
        file. None (= no caching) for a store without a data stamp (Part-DB)."""
        store_stamp = getattr(app.state.store, "data_stamp", None)
        queue_db = getattr(app.state.queue, "db", None)
        if store_stamp is None or not getattr(app.state.store, "read_cache", False) or queue_db is None:
            return None
        return f"{store_stamp()}|{queue_db.data_stamp()}"

    async def add_slot_hints(cards: list[dict[str, Any]]) -> None:
        """`slot_hint` on a waiting card: the compartment of the proposed box
        where the same chip already lies, else the first empty one that no
        other waiting card got (Piotr, 2026-11-22). `box_state: "full"` when
        the box has no room left. Nothing when the person has chosen a place.

        ADR-047 (P5.7): when the proposed box is no place — full, missing, or
        of another section — the card also gets `place_alternatives` (the
        reason and at most two rows: a new box, a related existing box). The
        stored hint stays the assistant's word."""
        import copy

        # The stamp is read BEFORE any data: a write while we work moves it,
        # and the result lands under the older key, which nobody asks for again.
        stamp = place_stamp()
        key = None
        if stamp is not None:
            key = (stamp, json.dumps(cards, sort_keys=True, default=str))
            if app.state.slot_hint_lock is None:
                app.state.slot_hint_lock = asyncio.Lock()
            async with app.state.slot_hint_lock:  # one computation at a time; the others wait and hit
                hit = app.state.slot_hint_cache.get(key)
                if hit is None:
                    await compute_slot_hints(cards)
                    hit = {card["id"]: {k: card[k] for k in _SLOT_KEYS if k in card} for card in cards}
                    # Only the current stamp's entries live on; a few query shapes at most.
                    app.state.slot_hint_cache = {
                        k: v for k, v in app.state.slot_hint_cache.items() if k[0] == stamp
                    } if len(app.state.slot_hint_cache) < 8 else {}
                    app.state.slot_hint_cache[key] = copy.deepcopy(hit)
                    return
            for card in cards:
                card.update(copy.deepcopy(hit.get(card["id"], {})))
            return
        await compute_slot_hints(cards)

    async def compute_slot_hints(cards: list[dict[str, Any]]) -> None:
        """The uncached `add_slot_hints`: reads, then the CPU part in a worker
        thread so the event loop (and the camera relay) is not held for it."""
        wanted, taken = await waiting_places(cards)
        if not wanted:
            return
        ctx = await place_context()
        await asyncio.to_thread(slot_hints_sync, wanted, taken, ctx)

    def slot_hints_sync(wanted: list[tuple[dict[str, Any], Any, str]], taken: set[str], ctx: dict[str, Any]) -> None:
        from .locations import box_fits, box_has_room, box_sections, card_alternatives, find_box, known_place, place_in_box

        locations, parts = ctx["locations"], ctx["parts"]
        of_box = box_sections(locations, parts) if len(ctx["sections"]) >= 2 else {}
        for card, _item, hint in sorted(wanted, key=lambda entry: entry[0]["id"]):
            # What the inventory already knows comes first, whatever box was proposed.
            known = known_place(locations, parts, card["payload"].get("name") or "", card["payload"].get("mpn") or "",
                                category=card["payload"].get("category") or "")
            if known:
                card["slot_hint"] = {**known, "known": True}
                continue
            if not hint:
                continue
            thing = thing_of(card["payload"], ctx)
            box = find_box(locations, hint)
            if box is not None and box.project_box:
                pass  # ADR-048: a project box is never a target — only the alternatives below
            elif box is not None and thing["section"] is not None and not box_fits(of_box.get(box.id), thing["section"]):
                card["box_state"] = "other_section"
            elif box is not None:
                found = place_in_box(
                    box, locations, parts, card["payload"].get("name") or "", card["payload"].get("mpn") or "", taken
                )
                if found:
                    card["slot_hint"] = found
                    if found.get("free"):
                        taken.add(found["code"].casefold())  # the next new part gets the next one
                    continue
                if box_has_room(box, locations, parts, taken):
                    continue
                card["box_state"] = "full"
            # `known` was None above for the same name/mpn/category; pass it on
            # only when walk_for would ask with exactly the same words.
            same_words = (thing["name"] == (card["payload"].get("name") or "")
                          and thing["mpn"] == (card["payload"].get("mpn") or "")
                          and thing["category"] == (card["payload"].get("category") or ""))
            alternatives = card_alternatives(walk_for(
                thing, hint, ctx, taken, **({"known": None} if same_words else {}),
                of_box=of_box if thing["section"] is not None else None,
            ))
            if alternatives:
                card["place_alternatives"] = alternatives
                for row in alternatives["alternatives"]:
                    if row["kind"] == "existing" and row.get("free"):
                        taken.add(row["code"].casefold())

    @app.post("/api/proposals/places", tags=["propozycje"])
    async def propose_places_again() -> dict[str, int]:
        """"Where to put it" once more (Piotr, 2026-11-22): boxes fill up while
        things wait. Compartments are worked out on every listing, so they
        follow by themselves. Places chosen by the person stay.

        ADR-047 (2026-11-26) changes the 2026-11-22 rule: a thing whose proposed
        box has no room is NOT moved to "the box with most parts of its
        category" any more (a regulator landed in the memory box, because both
        are "Układy scalone"), and the assistant's hint is never overwritten.
        The endpoint only checks and counts; the listing shows the reason and
        the honest alternatives (`place_alternatives`). `moved` stays in the
        answer and is always 0; `no_room` counts things whose proposed box is
        full or of another section; `with_alternatives` — how many of those
        got at least one alternative row."""
        from .locations import box_fits, box_has_room, box_sections, card_alternatives, find_box, known_place

        cards = [p.as_dict() for p in await app.state.proposals.list(status="pending", limit=500)]
        wanted, taken = await waiting_places(cards)
        ctx = await place_context()
        locations, parts = ctx["locations"], ctx["parts"]
        of_box = box_sections(locations, parts) if len(ctx["sections"]) >= 2 else {}
        out = {"checked": 0, "moved": 0, "no_room": 0, "with_alternatives": 0}
        done: set[int] = set()
        for card, item, hint in sorted(wanted, key=lambda entry: entry[0]["id"]):
            if item.id in done or item.kind == "order":
                continue
            done.add(item.id)
            out["checked"] += 1
            thing = thing_of(card["payload"], ctx)
            box = find_box(locations, hint) if hint else None
            if box is None or box.project_box or known_place(
                    locations, parts, thing["name"], thing["mpn"], category=thing["category"]):
                continue  # a new box proposed, a project box (ADR-048), or the place is known already
            wrong = thing["section"] is not None and not box_fits(of_box.get(box.id), thing["section"])
            if not wrong and box_has_room(box, locations, parts, taken):
                continue
            out["no_room"] += 1
            alternatives = card_alternatives(walk_for(thing, hint, ctx, taken))
            if alternatives and alternatives["alternatives"]:
                out["with_alternatives"] += 1
            logger.info("Intake: #%s — %s bez miejsca (%s); podpowiedź zostaje",
                        item.id, box.name, "inny dział" if wrong else "pełne")
        return out

    @app.post("/api/proposals/{proposal_id}/place-alternatives", tags=["propozycje"])
    async def proposal_place_alternatives(proposal_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """„Inne miejsce” (P5.6, ADR-047): the places this one waiting thing
        could go, in order, without those rejected so far (`exclude`: location
        ids and box names; the browser keeps that list). Reads only — choosing
        a row goes through the usual place write (POST /api/intake/{id}/location,
        PATCH of an order line), so approval works unchanged."""
        from .intake.proposals import ProposalError

        body = body or {}
        exclude = body.get("exclude") or []
        if not isinstance(exclude, list) or not all(isinstance(x, (int, str)) and not isinstance(x, bool)
                                                    for x in exclude):
            raise HTTPException(422, "`exclude` to lista numerów miejsc albo nazw pudełek")
        try:
            limit = max(1, min(int(body.get("limit") or 10), 50))
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "`limit` to liczba") from exc
        try:
            proposal = await app.state.proposals.get(proposal_id)
        except (ProposalError, KeyError, LookupError) as exc:
            raise HTTPException(404, f"Nie ma propozycji #{proposal_id}") from exc
        if proposal.status != "pending":
            raise HTTPException(409, "Propozycja jest już rozstrzygnięta")
        card = proposal.as_dict()
        item = await app.state.queue.get(card["item_id"])
        hint = str(card["payload"].get("box_hint") or item.as_dict().get("box_hint") or "")
        # The same compartments the listing gave other waiting cards stay theirs.
        cards = [p.as_dict() for p in await app.state.proposals.list(status="pending", limit=500)]
        try:
            await add_slot_hints(cards)
        except Exception:  # noqa: BLE001 — a hint only
            logger.exception("Podpowiedź przegródki nie wyszła")
        taken: set[str] = set()
        items: dict[int, Any] = {}
        for other in cards:
            if other["id"] == proposal_id:
                continue
            if other["item_id"] not in items:
                items[other["item_id"]] = await app.state.queue.get(other["item_id"])
            chosen = str(other["payload"].get("location") or items[other["item_id"]].location_hint or "")
            if chosen and other["item_id"] != card["item_id"]:
                taken.add(chosen.casefold())
            if (other.get("slot_hint") or {}).get("free"):
                taken.add(other["slot_hint"]["code"].casefold())
            for row in (other.get("place_alternatives") or {}).get("alternatives", []):
                if row.get("free"):
                    taken.add(row["code"].casefold())
        ctx = await place_context()
        walk = walk_for(thing_of(card["payload"], ctx), hint, ctx, taken, exclude, limit)
        alternatives = walk["alternatives"]
        return {"proposal_id": proposal_id, "item_id": card["item_id"], **walk,
                "next": alternatives[0] if alternatives else None}

    @app.patch("/api/proposals/{proposal_id}", tags=["propozycje"])
    async def edit_proposal(
        proposal_id: int, changes: dict[str, Any]
    ) -> dict[str, Any]:
        """Popraw kartę z telefonu: nazwa, ilość, kategoria, lokalizacja, notatka.

        Pól rozpoznania (wycinek, numer ujęcia, rozstrzygnięcia dedupu) nie
        ruszamy palcem — ich zmiana znaczyłaby, że całe rozpoznanie jest do
        wyrzucenia, a nie do poprawki.
        """
        proposal = await app.state.proposals.edit(proposal_id, changes)
        return proposal.as_dict()

    def line_photo_dir() -> Path:
        # Next to the queue's photos (the same backup covers both).
        return Path(app.state.queue.photo_dir) / "lines"

    @app.post("/api/proposals/{proposal_id}/photo", tags=["propozycje"])
    async def proposal_photo_upload(proposal_id: int, photo: UploadFile) -> dict[str, Any]:
        """Our own photo of one card's thing — an order line has no shot of
        its own. Replaces an earlier one; goes to the part at approval."""
        content_type = resolve_image_type(photo.content_type or "", photo.filename or "")
        if content_type is None:
            raise HTTPException(415, "To nie jest zdjęcie (JPEG, PNG, WebP, HEIC).")
        content = await photo.read()
        if not content or len(content) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "Zdjęcie puste albo za duże")
        folder = line_photo_dir()
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        name = f"line-{proposal_id}-{stamp}{ALLOWED_IMAGE_TYPES[content_type]}"
        (folder / name).write_bytes(content)
        url = f"/api/proposals/{proposal_id}/photo?v={Path(name).stem}"
        proposal = await app.state.proposals.set_photo(proposal_id, name, url)
        return proposal.as_dict()

    @app.get("/api/proposals/{proposal_id}/photo", tags=["propozycje"])
    async def proposal_photo(proposal_id: int, w: int | None = None) -> Response:
        """The card's own photo; it stays reachable after approval — the part's
        media points at this address."""
        proposal = await app.state.proposals.get(proposal_id)
        name = Path(str(proposal.payload.get("photo_file") or "")).name
        path = line_photo_dir() / name
        if not name or not path.is_file():
            raise HTTPException(404, "Ta karta nie ma własnego zdjęcia")
        if w:
            from .intake.images import prepare_for_agent

            edge = min(max(int(w), 80), MAX_EDGE)
            image = await asyncio.to_thread(prepare_for_agent, path, max_edge=edge)
            return Response(
                image.data,
                media_type="image/jpeg",
                headers={"Cache-Control": "public, max-age=86400"},
            )
        return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})

    async def picked_supplier(item_id: int, refs: Any) -> list[str]:
        """Adding by hand with a supplier record: fill the new part now."""
        from .manual_add import apply_picked_supplier

        try:
            item = await app.state.queue.get(item_id)
            flat = [r for r in (refs or []) if isinstance(r, str)]
            if not flat:
                flat = [r for group in (refs or []) if isinstance(group, list) for r in group]
            return await apply_picked_supplier(
                app.state.store, make_catalog(settings, app.state.partdb), item, flat
            )
        except Exception as exc:  # noqa: BLE001 — the approval itself succeeded
            logger.warning("Dane od dostawcy po zatwierdzeniu #%s: %s", item_id, exc)
            return [str(exc)]

    @app.post("/api/proposals/{proposal_id}/approve", tags=["propozycje"])
    async def approve_proposal(
        proposal_id: int, decision: dict[str, Any] | None = Body(default=None)
    ) -> dict[str, Any]:
        """✓ — dopiero to rusza magazyn. Optional body answers "similar part"
        (ADR-036): `{"merge_into": ref}` or `{"force_new": true}`."""
        review = reviewer()
        try:
            proposal, refs = await review.approve(proposal_id, decision)
        except StoreError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Magazyn odrzucił zapis: {exc}",
            ) from exc
        logger.info("Propozycja #%s zatwierdzona: %s", proposal_id, refs)
        warnings = review.warnings + await picked_supplier(proposal.item_id, refs)
        out: dict[str, Any] = {
            "proposal": proposal.as_dict(),
            "created": refs,
            "warnings": warnings,
        }
        if proposal.payload.get("enrich_after") and review.written:
            # A part added at once and answered "similar part" afterwards
            # (stage 5): the same answer as the direct add gives.
            from .store.action import current_batch

            wrote = review.written[-1]
            answer = wrote.get("direct") or {}
            out["direct"] = {
                "part_id": wrote["part_id"],
                "label": (await app.state.queue.get(proposal.item_id)).label,
                "merged": not wrote["created"],
                "card": await fresh_card(wrote["part_id"]),
                "batch": current_batch(),
                "job": answer.get("job"),
                "wake": answer.get("wake", ""),
            }
        return out

    @app.post("/api/proposals/{proposal_id}/reject", tags=["propozycje"])
    async def reject_proposal(
        proposal_id: int, note: str = Form(default="")
    ) -> dict[str, Any]:
        """✕ — propozycja odpada, zdjęcie zostaje w kolejce."""
        proposal = await reviewer().reject(proposal_id, note)
        return proposal.as_dict()

    @app.post("/api/intake/{item_id}/reanalyse", tags=["propozycje"])
    async def reanalyse_item(item_id: int, note: str = Form(default="")) -> dict[str, Any]:
        """„Analizuj ponownie” na propozycji: notatka dla asystenta, propozycja
        ustępuje, pozycja wraca do rozpoznania (asystent budzi się od razu)."""
        item = await reviewer().reanalyse(item_id, note)
        out = item.as_dict()
        if getattr(app.state, "wake", None) is not None:
            try:
                out["wake"] = (await app.state.wake("recognize"))["status"]
            except Exception:  # noqa: BLE001 — the request is saved; the schedule picks it up
                logger.exception("Budzenie asystenta po „Analizuj ponownie” nie wyszło")
        return out

    @app.post("/api/intake/{item_id}/approve", tags=["propozycje"])
    async def approve_item(item_id: int) -> dict[str, Any]:
        """Zatwierdź wszystkie propozycje pozycji, jedna po drugiej.

        Pojedynczo, nie hurtem: deduplikacja każdej kolejnej części widzi to,
        co powstało chwilę wcześniej. Przy zdjęciu grupowym (#72) sąsiednie
        płytki bywają podobne, a plan policzony raz na początku nie
        wiedziałby o pierwszej z nich.
        """
        review = reviewer()
        try:
            approved, refs = await review.approve_item(item_id)
        except StoreError as exc:
            raise HTTPException(
                status_code=502, detail=f"Magazyn odrzucił zapis: {exc}"
            ) from exc
        warnings = review.warnings + await picked_supplier(item_id, refs)
        return {
            "approved": [proposal.as_dict() for proposal in approved],
            "created": refs,
            "warnings": warnings,
        }

    # --- Warsztat: przeglądanie magazynu (ADR-022) --------------------------

    # --- ocena przydatności (ADR-028) ----------------------------------------

    from . import assistant_jobs as aj
    from . import rating as rt

    @app.get("/api/rating/requests", tags=["ocena"])
    async def rating_requests() -> dict[str, Any]:
        reqs = await rt.RatingRequests(app.state.queue.db).open()
        return {
            "requests": [{k: v for k, v in r.items() if k != "part_ids"} for r in reqs],
            "profile_version": rt.profile_version(),
        }

    @app.post("/api/rating/requests", tags=["ocena"])
    async def rating_request(body: dict[str, Any]) -> dict[str, Any]:
        """Zleć ocenę: `{"scope": "unrated"|"all"|"ids", "part_ids": [..]}`. Wykona
        ją automat na .19 przy najbliższym przebiegu (raz na godzinę)."""
        try:
            made, _request_id = await aj.ask_rating(
                app.state.queue.db, app.state.store, str(body.get("scope") or "unrated"),
                body.get("part_ids"), wake=app.state.wake if body.get("wake") else None,
            )
        except rt.RatingError as exc:
            raise HTTPException(400, str(exc)) from exc
        except aj.JobError as exc:  # already asked: 409 with a readable sentence
            raise HTTPException(exc.status, exc.detail) from exc
        return made

    @app.delete("/api/rating/requests/{request_id}", tags=["ocena"])
    async def rating_request_cancel(request_id: int) -> dict[str, Any]:
        await rt.RatingRequests(app.state.queue.db).cancel(request_id)
        return {"cancelled": request_id}

    @app.get("/api/settings/recovery-boxes", tags=["ustawienia"])
    async def recovery_boxes_get() -> dict[str, Any]:
        from . import app_settings

        return {"boxes": app_settings.recovery_boxes()}

    @app.put("/api/settings/recovery-boxes", tags=["ustawienia"])
    async def recovery_boxes_put(body: dict[str, Any]) -> dict[str, Any]:
        """Pudełka odzysku i liczba ich przegródek: `{"boxes": [{"box": 1, "slots": 24}, …]}`."""
        from . import app_settings

        try:
            return {"boxes": app_settings.set_recovery_boxes(body.get("boxes") or [])}
        except (TypeError, ValueError, KeyError) as exc:
            raise HTTPException(400, f"Zła lista pudełek: {exc}") from exc

    # --- Inventory settings (mock-up 28): categories, box levels, thresholds ----
    #
    # Every write goes through the store, so it is in the history and "Undo"
    # takes it back; the answer carries the `batch` for an undo button.

    async def inventory_view() -> dict[str, Any]:
        from . import inventory_admin as inv

        data = await inv.settings(app.state.store)
        return data

    async def inventory_write(action: Any) -> dict[str, Any]:
        from . import inventory_admin as inv
        from .store.action import current_batch

        try:
            result = await action
        except inv.AdminError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(status_code=502, detail=f"Magazyn: {exc}") from exc
        return {**(await inventory_view()), "result": result, "batch": current_batch()}

    @app.get("/api/settings/inventory", tags=["ustawienia"])
    async def inventory_settings_get() -> dict[str, Any]:
        """Nazwy poziomów pudełek i progi ilości przybliżonej."""
        return await inventory_view()

    @app.put("/api/settings/inventory", tags=["ustawienia"])
    async def inventory_settings_put(body: dict[str, Any]) -> dict[str, Any]:
        """`{"box_levels": ["Karton", "Kuweta", "Przegroda"]}` albo
        `{"approx": {"few": 10, "lots": 100, "low": 8}}` — z historią i cofnięciem."""
        from . import inventory_admin as inv

        async def apply() -> dict[str, Any]:
            out: dict[str, Any] = {}
            if "box_levels" in body:
                out["box_levels"] = await inv.set_box_levels(app.state.store, body["box_levels"])
            if "approx" in body:
                out["approx"] = await inv.set_approx(app.state.store, body["approx"])
            if "box_codes" in body:
                out["box_codes"] = await inv.set_box_codes(app.state.store, body["box_codes"])
            if not out:
                raise inv.AdminError("Nic do zapisania: box_levels, approx albo box_codes.")
            return out

        return await inventory_write(apply())

    def _category_id(value: Any) -> int | None:
        if value in (None, ""):
            return None
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Numer kategorii ma być liczbą") from exc

    @app.post("/api/settings/categories", tags=["ustawienia"])
    async def category_create(body: dict[str, Any]) -> dict[str, Any]:
        """Nowa kategoria: `{"name": …, "parent": id | null}`."""
        from . import inventory_admin as inv

        async def apply() -> dict[str, Any]:
            made = await inv.create_category(
                app.state.store, body.get("name"), _category_id(body.get("parent"))
            )
            return {"id": made.id, "name": made.name}

        return await inventory_write(apply())

    @app.post("/api/settings/categories/{category_id}", tags=["ustawienia"])
    async def category_change(category_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Zmiana nazwy (`name`) i/lub przeniesienie (`parent`: id albo null = główna)."""
        from . import inventory_admin as inv

        async def apply() -> dict[str, Any]:
            if "name" in body:
                await inv.rename_category(app.state.store, category_id, body["name"])
            if "parent" in body:
                await inv.move_category(
                    app.state.store, category_id, _category_id(body["parent"])
                )
            return {"id": category_id}

        return await inventory_write(apply())

    @app.post("/api/settings/categories/{category_id}/merge", tags=["ustawienia"])
    async def category_merge(category_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Scal kategorię z inną (`{"into": id}`): części i podkategorie
        przechodzą, pusta kategoria znika. Jedna operacja do cofnięcia."""
        from . import inventory_admin as inv

        target = _category_id(body.get("into"))
        if target is None:
            raise HTTPException(400, "Podaj kategorię docelową (into)")

        async def apply() -> dict[str, Any]:
            moved = await inv.merge_categories(app.state.store, category_id, target)
            return {"merged": category_id, "into": target, "moved": moved}

        result = await inventory_write(apply())
        logger.info("Kategorie: #%s scalona z #%s", category_id, target)
        return result

    # --- Data and backups (mock-up 29) --------------------------------------
    #
    # The whole hub in one .zip, a restore that always keeps a backup of the
    # current state first, and a CSV of the parts. Heavy work (hundreds of MB
    # of photos) runs in a thread, so the app keeps answering meanwhile.

    def own_database() -> None:
        if settings.inventory_store != "sqlite":
            raise HTTPException(409, "Kopie działają tylko na naszej bazie (INVENTORY_STORE=sqlite).")

    def backup_error(exc: Exception) -> HTTPException:
        return HTTPException(status_code=409, detail=str(exc))

    @app.get("/api/settings/backups", tags=["ustawienia"])
    async def backups_list() -> dict[str, Any]:
        """Stan teraz (liczby, schemat) i kopie trzymane na serwerze."""
        import asyncio

        from . import backup

        own_database()
        now = await asyncio.to_thread(backup.current_state, settings)
        return {
            "now": now,
            "store_schema": backup.store_schema(),
            "kept": backup.list_kept(settings),
        }

    @app.get("/api/settings/backup", tags=["ustawienia"])
    async def backup_download() -> Response:
        """Pobierz kopię całego Huba (.zip) — robiona w tej chwili."""
        import asyncio

        from starlette.background import BackgroundTask

        from . import backup

        own_database()
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        target = backup.backups_dir(settings) / f".download-{stamp}.zip"
        try:
            await asyncio.to_thread(backup.make_backup, settings, target)
        except backup.BackupError as exc:
            raise backup_error(exc) from exc
        logger.info("Kopia do pobrania: %s", target.name)
        return FileResponse(
            target,
            media_type="application/zip",
            filename=f"hobbylab-hub-{stamp}.zip",
            background=BackgroundTask(target.unlink, missing_ok=True),
        )

    @app.get("/api/settings/backups/{name}", tags=["ustawienia"])
    async def backup_kept(name: str) -> Response:
        """Pobierz kopię trzymaną na serwerze (np. sprzed przywracania)."""
        from . import backup

        own_database()
        try:
            path = backup.kept_path(settings, name)
        except backup.BackupError as exc:
            raise HTTPException(404, str(exc)) from exc
        return FileResponse(path, media_type="application/zip", filename=name)

    @app.post("/api/settings/restore/upload", tags=["ustawienia"])
    async def restore_upload(file: UploadFile) -> dict[str, Any]:
        """Krok 1 przywracania: wgraj .zip; dostajesz manifest i to, co zostanie
        zastąpione. Nic się jeszcze nie zmienia."""
        import asyncio

        from . import backup

        own_database()
        folder = backup.backups_dir(settings)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        target = folder / f"upload-{stamp}.zip"
        for stale in folder.glob("upload-*.zip"):  # one waiting upload at a time
            stale.unlink(missing_ok=True)
        with target.open("wb") as out:
            while chunk := await file.read(1 << 20):
                out.write(chunk)
        try:
            manifest = await asyncio.to_thread(backup.inspect, target)
        except backup.BackupError as exc:
            target.unlink(missing_ok=True)
            raise backup_error(exc) from exc
        now = await asyncio.to_thread(backup.current_state, settings)
        return {"upload": target.name, "manifest": manifest, "now": now}

    @app.post("/api/settings/restore", tags=["ustawienia"])
    async def restore_run(body: dict[str, Any]) -> dict[str, Any]:
        """Krok 2: `{"upload": nazwa z kroku 1, "confirm": "PRZYWRÓĆ"}`. Najpierw
        kopia obecnego stanu (zostaje na serwerze), potem podmiana i migracje."""
        import asyncio

        from . import backup

        own_database()
        name = str(body.get("upload") or "")
        if not re.match(r"^upload-[0-9-]+\.zip$", name):
            raise HTTPException(400, "Zła nazwa wgranego pliku")
        source = backup.backups_dir(settings) / name
        if not source.is_file():
            raise HTTPException(404, "Wgrany plik zniknął — wgraj kopię jeszcze raz")
        try:
            out = await asyncio.to_thread(
                backup.restore, settings, source, confirm=str(body.get("confirm") or ""),
                log=logger.info,
            )
        except backup.BackupError as exc:
            raise backup_error(exc) from exc
        source.unlink(missing_ok=True)
        logger.warning("Przywrócono Hub z kopii %s (poprzedni stan: %s)", name, out["safety_backup"])
        return out

    @app.get("/api/settings/export.csv", tags=["ustawienia"])
    async def export_csv() -> Response:
        """Części ze stanem i miejscem — jeden wiersz na stan w pudełku."""
        from .export import parts_csv

        text = await parts_csv(app.state.store)
        stamp = datetime.now(UTC).strftime("%Y%m%d")
        return Response(
            text.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="hobbylab-parts-{stamp}.csv"'},
        )

    @app.get("/api/settings/suppliers", tags=["ustawienia"])
    async def supplier_settings() -> dict[str, Any]:
        """Dostawcy: czy połączeni, skąd wziąć klucz; klucze tylko z 4 ostatnimi znakami."""
        from . import app_settings

        return {"suppliers": app_settings.suppliers_view()}

    @app.put("/api/settings/suppliers/{key}", tags=["ustawienia"])
    async def set_supplier(key: str, body: dict[str, Any]) -> dict[str, Any]:
        """Zapisz klucze dostawcy (`{"token": …, "secret": …}`, `{"api_key": …}`,
        `{"enabled": false}`). Pusty tekst usuwa klucz."""
        from . import app_settings

        try:
            app_settings.set_supplier(key, body)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        logger.info("Ustawienia: dostawca %s zmieniony (%s)", key, ", ".join(sorted(body)))
        return {"suppliers": app_settings.suppliers_view()}

    @app.post("/api/settings/suppliers/{key}/test", tags=["ustawienia"])
    async def test_supplier(key: str, phrase: str = "NE555P") -> dict[str, Any]:
        """Sprawdź połączenie: wyszukanie próbnej części i jej cena."""
        from .rating import catalog_price

        catalog = make_catalog(settings, app.state.partdb)
        if key not in catalog.own:
            return {"ok": False, "error": "Dostawca wyłączony albo bez klucza."}
        try:
            results = await catalog.search_info_providers(phrase, [key])
            price = await catalog_price(catalog, phrase, [key])
        except StoreError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": bool(results), "found": len(results), "price": price}

    @app.get("/api/settings/prices", tags=["ustawienia"])
    async def price_settings() -> dict[str, Any]:
        """Kolejność dostawców, u których szukamy ceny części (Part-DB → dostawcy)."""
        from . import app_settings

        try:
            providers = await make_catalog(settings, app.state.partdb).list_info_providers()
        except StoreError:
            providers = []
        available = [
            {"key": p.get("key"), "name": p.get("name") or p.get("key")}
            for p in providers
            if "PRICE" in (p.get("capabilities") or [])
        ]
        return {"order": app_settings.price_sources(), "available": available}

    @app.put("/api/settings/prices", tags=["ustawienia"])
    async def set_price_settings(body: dict[str, Any]) -> dict[str, Any]:
        from . import app_settings

        order = body.get("order")
        if not isinstance(order, list):
            raise HTTPException(400, "order ma być listą kluczy dostawców, np. [\"tme\", \"lcsc\"]")
        return {"order": app_settings.set_price_sources(order)}

    @app.get("/api/rating/profile", tags=["ocena"])
    async def rating_profile() -> dict[str, Any]:
        text = rt.profile_text()
        return {"version": rt.profile_version(text), "text": text}

    # --- odzysk z płytek (ADR-027) ------------------------------------------

    async def recovery_call(action: Any) -> Any:
        try:
            return await action
        except rec.SlotTaken as exc:
            raise HTTPException(409, str(exc)) from exc
        except (rec.RecoveryError, edit.EditError) as exc:
            raise HTTPException(409, str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(502, f"Magazyn: {exc}") from exc

    @app.get("/api/recovery/slots", tags=["odzysk"])
    async def recovery_slots() -> dict[str, Any]:
        """Przegródki tymczasowe: co w której leży i pierwsza wolna."""
        out = await recovery_call(rec.slots(app.state.queue, app.state.store))
        # "On the board" (mock-up 11): pieces marked on board photos and not
        # yet taken out — the bench camera keeps them; None = camera not here.
        on_board = None
        kadr = app.state.kadr
        if kadr is not None and kadr.configured:
            try:
                boards = await kadr.recovery_boards()
                on_board = sum(
                    int(b.get("proposed") or 0) + int(b.get("questions") or 0)
                    for b in boards
                    if isinstance(b, dict)
                )
            except (KadrError, ValueError, TypeError):
                on_board = None
        out["counts"]["on_board"] = on_board
        return out

    @app.get("/api/recovery/source/{photo}", tags=["odzysk"])
    async def recovery_source(photo: str) -> dict[str, Any]:
        """Dla Kadru: na którym etapie są sztuki wysłane z tego zdjęcia płytki."""
        return await recovery_call(rec.source_status(app.state.queue, app.state.store, photo))

    @app.get("/api/recovery/lots/{lot_id}/destinations", tags=["odzysk"])
    async def recovery_destinations(lot_id: int) -> dict[str, Any]:
        return await recovery_call(
            rec.destinations(app.state.store, lot_id, app.state.queue)
        )

    @app.post("/api/recovery/lots/{lot_id}/place-alternatives", tags=["odzysk"])
    async def recovery_place_alternatives(lot_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """„Inne miejsce” for a recovered piece (P5.6, ADR-047) — the same walk
        and answer as `POST /api/proposals/{id}/place-alternatives`. Reads only."""
        body = body or {}
        exclude = body.get("exclude") or []
        if not isinstance(exclude, list) or not all(isinstance(x, (int, str)) and not isinstance(x, bool)
                                                    for x in exclude):
            raise HTTPException(422, "`exclude` to lista numerów miejsc albo nazw pudełek")
        try:
            limit = max(1, min(int(body.get("limit") or 10), 50))
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "`limit` to liczba") from exc
        return await recovery_call(
            rec.place_alternatives(app.state.store, lot_id, app.state.queue, exclude, limit)
        )

    @app.post("/api/recovery/join", tags=["odzysk"])
    async def recovery_join(
        slot: str = Form(...),
        source: str = Form(...),
        photo: UploadFile | None = None,
    ) -> dict[str, Any]:
        """Taka sama sztuka do zajętej przegródki (K2 = to samo co K1). `source`
        = JSON {photo, k, name, qty}; `photo` = wycinek tej sztuki (opcjonalny)."""
        try:
            data = json.loads(source)
        except ValueError as exc:
            raise HTTPException(400, f"Pole source: zły JSON ({exc})") from exc
        content = await photo.read() if photo is not None else b""
        result = await recovery_call(
            rec.join(app.state.queue, app.state.store, slot, content, data)
        )
        logger.info("Odzysk: dołożono %s do %s", data.get("k"), result.get("slot"))
        return result

    @app.post("/api/recovery/lots/{lot_id}/place", tags=["odzysk"])
    async def recovery_place(lot_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Przełożone z przegródki do pudełka: `{"box_id": 21}` albo `{"new_name": "Pamięci"}`."""
        box = body.get("box_id")
        result = await recovery_call(
            rec.place(
                app.state.store,
                lot_id,
                int(box) if box not in (None, "") else None,
                str(body.get("new_name") or ""),
            )
        )
        logger.info("Odzysk: stan %s odłożony do %s", lot_id, result.get("box"))
        from .store.action import current_batch

        return {**result, "batch": current_batch()}

    @app.post("/api/recovery/place-many", tags=["odzysk"])
    async def recovery_place_many(body: dict[str, Any]) -> dict[str, Any]:
        """Kilka sztuk naraz: `{"lots": [..], "box_id": 21}`, `{"lots": [..],
        "new_name": "Pamięci"}` albo `{"lots": [..], "by_plan": true}` — każda
        do pudełka z planu asystenta."""
        try:
            lots = [int(x) for x in body.get("lots") or []]
            box = body.get("box_id")
            box_id = int(box) if box not in (None, "") else None
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Podaj `lots` i pudełko.") from exc
        if not lots:
            raise HTTPException(400, "Pusta lista sztuk.")
        result = await recovery_call(
            rec.place_many(
                app.state.store,
                lots,
                box_id=box_id,
                new_name=str(body.get("new_name") or ""),
                by_plan=bool(body.get("by_plan")),
            )
        )
        logger.info("Odzysk: odłożono %d sztuk naraz", len(result["done"]))
        from .store.action import current_batch

        return {**result, "batch": current_batch()}

    def job_board() -> Any:
        from .jobs import JobBoard

        app.state.store.migrate()
        return JobBoard(settings.hub_db_path)

    @app.get("/api/jobs", tags=["asystent"])
    async def jobs_list(limit: int = 50) -> dict[str, Any]:
        """Dziennik zleceń asystenta (najnowsze pierwsze) i ile czeka każdego rodzaju."""
        if settings.inventory_store != "sqlite":
            return {"jobs": [], "pending": {}}
        return {"jobs": job_board().recent(max(1, min(limit, 500))),
                "pending": await jobs_pending_counts()}

    async def jobs_pending_counts() -> dict[str, int]:
        from . import rating as rt

        queue = app.state.queue
        waiting = {item.id for item in await queue.requested(limit=500)}
        waiting -= await app.state.proposals.items_with_pending()
        rate_left = sum(r["left"] for r in await rt.RatingRequests(queue.db).open())
        own = settings.inventory_store == "sqlite"
        enrich = len(job_board().open("enrich")) if own else 0
        pinout = len(job_board().open("pinout")) if own else 0
        drafts = len(job_board().open("project_draft")) if own else 0
        review = len(job_board().open("review")) if own else 0
        # A board analysis is saved on the camera bench: no bench, no round (the job waits).
        recovery = len(job_board().open("recovery")) if own and bench_relay_ready() else 0
        return {"recognize": len(waiting), "rate": rate_left, "enrich": enrich, "pinout": pinout,
                "project_draft": drafts, "review": review, "recovery": recovery}

    @app.get("/api/jobs/pending", tags=["asystent"])
    async def jobs_pending() -> dict[str, int]:
        """Ile czeka — automat sprawdza to, zanim obudzi asystenta."""
        return await jobs_pending_counts()

    @app.post("/api/jobs", status_code=201, tags=["asystent"])
    async def jobs_create(body: dict[str, Any]) -> dict[str, Any]:
        """Zleć asystentowi: `{"kind": "enrich", "part_ids": [126, 127]}`."""
        kind = str(body.get("kind") or "")
        if kind != "enrich":
            raise HTTPException(400, "Przez to API zleca się „enrich”; rozpoznanie i ocenę — przyciskami jak dotąd.")
        ids = [int(i) for i in body.get("part_ids") or []]
        if not ids:
            raise HTTPException(400, "Podaj part_ids")
        return job_board().create("enrich", {"part_ids": ids})

    @app.get("/api/settings/agent-instructions", tags=["ustawienia"])
    async def agent_instructions_get() -> dict[str, Any]:
        """Instrukcje bazowe (tylko do odczytu, z wersją) i warstwa użytkownika."""
        from . import app_settings
        from .instructions import base_text, base_version

        return {"version": base_version(), "base": base_text(),
                "user": app_settings.user_instructions()}

    @app.put("/api/settings/agent-instructions", tags=["ustawienia"])
    async def agent_instructions_put(body: dict[str, Any]) -> dict[str, Any]:
        """Zapisz warstwę użytkownika (`{"user": "…"}`), doklejaną na wierzch bazowych."""
        from . import app_settings

        try:
            text = app_settings.set_user_instructions(str(body.get("user") or ""))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"user": text}

    @app.get("/api/hub/changes", tags=["hub"])
    async def hub_changes() -> dict[str, Any]:
        """A cheap "did anything change?" stamp for polling screens (P5.9).

        Answer: `{"stamp": s, "inventory": i, "queue": q, "settings": t}`, all
        opaque strings; compare with the previous answer, never parse.

        - `inventory` moves on every commit to the hub database (`hub.db`) by
          anyone — this process, the MCP server in another process, a restore:
          parts, stock, places, boxes, recovery lots placed in boxes, sections,
          but also assistant runs, jobs, chat and projects, which live there too.
        - `queue` moves on every commit to the queue database (`bom.db`):
          queue items (photos, hints, approvals), proposals, order lines.
        - `settings` moves when `settings.json` is rewritten (recovery box
          sizes, price sources).
        - `stamp` moves when any of the three moves.

        A stamp moves at least as often as the data (a WAL checkpoint also
        moves it); it never stays put across a change. Reading the endpoints of
        the Add screen does not move it. Stamps are per process: after a
        restart they all change. With the Part-DB store `inventory` changes on
        every call (there is no way to tell), so the screen reloads as before.
        Costs two stat calls and two PRAGMA reads."""
        import hashlib
        import time

        from .app_settings import _path as settings_path

        store_stamp = getattr(app.state.store, "data_stamp", None)
        inventory = store_stamp() if store_stamp is not None else f"nostamp{time.time_ns()}"
        queue_db = getattr(app.state.queue, "db", None)
        queue = queue_db.data_stamp() if queue_db is not None else f"nostamp{time.time_ns()}"
        try:
            st = os.stat(settings_path())
            prefs = f"{st.st_ino}:{st.st_mtime_ns}:{st.st_size}"
        except OSError:
            prefs = "none"

        def short(text: str) -> str:
            return hashlib.blake2b(text.encode(), digest_size=8).hexdigest()

        return {
            "stamp": short(f"{inventory}|{queue}|{prefs}"),
            "inventory": short(inventory),
            "queue": short(queue),
            "settings": short(prefs),
        }

    @app.get("/api/hub/status", tags=["hub"])
    async def hub_status() -> dict[str, Any]:
        """Everything the new shell shows around the screens (HobbyLab Hub, step
        U1): counts for the navigation, the assistant's state, the bench modules.
        Modules get 2 s each — a switched-off bench PC must not stall the page."""
        import asyncio

        counts: dict[str, Any] = {}
        try:
            parts = await app.state.store.list_parts()
            boxes = await app.state.store.list_locations()
            counts["parts"] = len(parts)
            counts["boxes"] = sum(1 for b in boxes if not b.label.startswith("Odzysk"))
        except StoreError as exc:
            counts["error"] = str(exc)
        intake = await app.state.queue.counts()
        counts["add_queue"] = intake.get("pending", 0)
        try:
            slots = await rec.slots(app.state.queue, app.state.store)
            counts["recovery"] = len(slots["slots"])
        except Exception:  # noqa: BLE001 — the shell shows what it can
            counts["recovery"] = None
        assistant: dict[str, Any] = {"pending": {}, "last": None}
        if settings.inventory_store == "sqlite":
            from .projects import ProjectBoard

            counts["projects"] = sum(
                1
                for p in ProjectBoard(settings.hub_db_path).list()
                if p["state"] in ("idea", "building")
            )
            assistant["pending"] = await jobs_pending_counts()
            recent = job_board().recent(1)
            assistant["last"] = recent[0] if recent else None

        async def probe(name: str, check: Any) -> dict[str, Any]:
            try:
                ok = await asyncio.wait_for(check(), timeout=2.0)
            except Exception:  # noqa: BLE001 — offline is a state, not an error
                ok = False
            return {"key": name, "online": bool(ok)}

        async def kadr_ok() -> bool:
            return (await app.state.kadr.cameras()) is not None

        async def tester_ok() -> bool:
            return bool(await app.state.tester.status())

        modules = []
        from .bench import DRIVER_OF_MODULE

        async def bench_state(key: str) -> dict[str, Any]:
            # A module on a bench: online when the bench is connected and its
            # driver reports it is running.
            conn = app.state.benches.connection_for(key)
            driver = (conn.drivers if conn else {}).get(DRIVER_OF_MODULE[key]) or {}
            return {"key": key, "online": bool(conn) and bool(driver.get("ok")), "bench": True}

        for key, check in (("camera", kadr_ok), ("tester", tester_ok)):
            if app.state.benches.configured(key):
                modules.append(bench_state(key))
            elif (app.state.kadr if key == "camera" else app.state.tester).configured:
                modules.append(probe(key, check))
        # Bench-only modules with a screen (the printer has none).
        if app.state.benches.configured("battery"):
            async def battery_state() -> dict[str, Any]:
                out = await bench_state("battery")
                try:  # self-discharge checks due now (stage 14.4): a count on the rail
                    out["due"] = sum(1 for d in await app.state.battery_due() if d["due_now"])
                except Exception:  # noqa: BLE001 — a count, never a broken status
                    out["due"] = 0
                return out

            modules.append(battery_state())
        return {
            "counts": counts,
            "assistant": assistant,
            "modules": list(await asyncio.gather(*modules)),
            # Photos the hub holds a copy of: the camera screens open them
            # read-only while the bench is off (ADR-030 pt 5).
            "camera_photos": app.state.camera_photos.count(),
        }

    # --- HobbyLab Hub: adding by hand (step U3) -----------------------------

    async def run_add(work: Any) -> dict[str, Any]:
        from .manual_add import EditError as AddRefused

        try:
            added = await work
        except AddRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(
                status_code=502, detail=f"Magazyn odrzucił zapis: {exc}"
            ) from exc
        logger.info("Dodano ręcznie: #%s %s", added.part_id, added.label)
        card = await fresh_card(added.part_id)
        return {**added.as_dict(), "card": card}

    def spec_of(spec: str) -> dict[str, Any]:
        try:
            data = json.loads(spec)
        except ValueError as exc:
            raise HTTPException(400, f"spec: zły JSON ({exc})") from exc
        return data

    async def shots_of(photos: list[UploadFile] | None) -> list[tuple[bytes, str]]:
        shots: list[tuple[bytes, str]] = []
        for photo in photos or []:
            media_type = resolve_image_type(photo.content_type or "", photo.filename or "")
            if media_type is None:
                raise HTTPException(400, "To nie jest zdjęcie")
            content = await photo.read()
            if len(content) > MAX_PHOTO_BYTES:
                raise HTTPException(413, "Zdjęcie większe niż 25 MB")
            if content:
                shots.append((content, ALLOWED_IMAGE_TYPES[media_type]))
        return shots

    @app.post("/api/hub/parts", status_code=201, tags=["hub"])
    async def hub_add_part(
        spec: str = Form(...), photos: list[UploadFile] | None = None
    ) -> dict[str, Any]:
        """A new part typed by hand → a queue item for the assistant (with the
        photos, if any). `spec` is JSON: name, mpn, manufacturer, package, mount,
        description, notes, section and category (both optional), quantity, box,
        supplier.
        Nothing reaches the inventory before the person approves the proposal."""
        from .manual_add import EditError as AddRefused
        from .manual_add import submit_for_review

        data = spec_of(spec)
        shots = await shots_of(photos)
        try:
            item = await submit_for_review(app.state.store, app.state.queue, data, shots)
        except AddRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        logger.info("Dodane ręcznie do weryfikacji: #%s %s", item.id, item.label)
        return {**item.as_dict(), "wake": await wake_recognize()}

    @app.post("/api/hub/parts/direct", status_code=201, tags=["hub"])
    async def hub_add_part_direct(
        spec: str = Form(...), photos: list[UploadFile] | None = None
    ) -> Any:
        """A NEW part written to the inventory at once (stage 5). `spec` is JSON:
        name, section and/or category, box (all three decide), description,
        manufacturer, mpn, package, mount, notes, datasheet_url, shop_url,
        quantity, supplier, optional `decision` ({"merge_into": ref} or
        {"force_new": true}). The assistant completes the card later (a `review`
        job). 409 `{detail, error, similar, proposal_id}`: a similar part waits
        for the answer (POST /api/proposals/{proposal_id}/approve)."""
        from .manual_add import DirectPending
        from .manual_add import EditError as AddRefused
        from .manual_add import commit_direct
        from .store.action import current_batch

        data = spec_of(spec)
        shots = await shots_of(photos)
        try:
            done = await commit_direct(
                app.state.store, app.state.queue, reviewer(), data, shots
            )
        except DirectPending as exc:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": str(exc),
                    "error": str(exc),
                    "similar": exc.similar,
                    "proposal_id": exc.proposal_id,
                },
            )
        except AddRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(
                status_code=502, detail=f"Magazyn odrzucił zapis: {exc}"
            ) from exc
        added = done.added
        added.warnings += await picked_supplier(done.item_id, done.refs)
        logger.info("Dodano od razu: #%s %s", added.part_id, added.label)
        return {
            **added.as_dict(),
            "card": await fresh_card(added.part_id),
            "batch": current_batch(),
            "job": done.job,
            "wake": done.wake,
        }

    async def wake_recognize() -> str:
        """A part typed by hand waits for the assistant like a photo sent with
        "Recognise": wake it at once. Without this the item waited for the
        schedule, and on a day past the daily cap it waited for ever (measured
        2026-11-22: three hand-typed parts, no run). Never raises."""
        if getattr(app.state, "wake", None) is None:
            return ""
        try:
            return str((await app.state.wake("recognize"))["status"])
        except Exception:  # noqa: BLE001 — the item is saved; the schedule picks it up
            logger.exception("Budzenie asystenta po wpisie ręcznym nie wyszło")
            return ""

    @app.post("/api/hub/parts/{part_id}/stock", status_code=201, tags=["hub"])
    async def hub_add_stock(part_id: int, spec: dict[str, Any]) -> dict[str, Any]:
        """More pieces of a part you already have: `{"quantity", "box", "label"}`."""
        from .manual_add import add_to_existing

        return await run_add(
            add_to_existing(app.state.store, app.state.queue, part_id, spec)
        )

    @app.post("/api/hub/series/row", status_code=201, tags=["hub"])
    async def hub_series_row(spec: dict[str, Any]) -> dict[str, Any]:
        """One row of a series (a whole tray typed row by row):
        `{"text", "quantity", "box", "per_slot", "taken", "part_id"}`. The
        answer carries `batch` — "Undo" on the row takes the history back."""
        from .manual_add import EditError as AddRefused
        from .manual_add import series_row
        from .store.action import current_batch

        try:
            out = await series_row(app.state.store, app.state.queue, spec)
        except AddRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(status_code=502, detail=f"Magazyn: {exc}") from exc
        out["batch"] = current_batch()
        if out["kind"] == "review":  # a new part: it waits for the assistant
            out["wake"] = await wake_recognize()
        if out["kind"] == "stock":
            out["card"] = await part_card(
                app.state.store, out["part_id"], settings.public_base_url
            )
        if out["created_box"]:
            out["boxes"] = build_boxes(
                await app.state.store.list_locations(), settings.public_base_url
            )
        return out

    @app.get("/api/hub/suppliers/search", tags=["hub"])
    async def hub_supplier_search(q: str) -> dict[str, Any]:
        from .manual_add import search_suppliers

        return await search_suppliers(make_catalog(settings, app.state.partdb), q)

    @app.get("/api/hub/next-label", tags=["hub"])
    async def hub_next_label() -> dict[str, str]:
        """The bag number the next add will get. A hint — two adds at once
        get two numbers; the real one comes back with the add."""
        from .intake.queue import label_of

        return {"label": label_of(app.state.queue.db.next_label())}

    # --- HobbyLab Hub: projects (stage 6) -------------------------------------

    def project_board() -> Any:
        from .projects import ProjectBoard

        if settings.inventory_store != "sqlite":
            raise HTTPException(409, "Projekty wymagają własnej bazy (INVENTORY_STORE=sqlite).")
        app.state.store.migrate()
        return ProjectBoard(settings.hub_db_path)

    async def project_call(work: Any) -> Any:
        from .projects import ProjectError

        try:
            return work()
        except ProjectError as exc:
            raise HTTPException(409, str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0] if exc.args else exc)) from exc

    async def evaluated(project: dict[str, Any]) -> dict[str, Any]:
        from .project_box import project_boxes_of
        from .projects import evaluate
        from .web_projects import media_fields

        out = evaluate(project, await app.state.store.list_parts())
        # ADR-048: the project boxes linked to this project.
        out["boxes"] = project_boxes_of(await app.state.store.list_locations(), project["id"])
        # Files kept on the hub's server (stage 11): the card's file buttons.
        out["files"] = await app.state.store.list_project_files(project["id"])
        # hlbb's card and the cover picture (ADR-035).
        out.update(media_fields(app, project, out["files"]))
        return out

    @app.get("/api/hub/projects", tags=["projekty"])
    async def projects_list() -> dict[str, Any]:
        """Projects with a summary of their lists against today's inventory."""
        from .project_box import project_boxes_of
        from .projects import evaluate
        from .web_projects import media_fields

        board = project_board()
        parts = await app.state.store.list_parts()
        locations = await app.state.store.list_locations()
        out = []
        for project in board.list():
            full = evaluate(board.get(project["id"]), parts)
            full.pop("items")
            full["boxes"] = project_boxes_of(locations, project["id"])  # ADR-048
            files = await app.state.store.list_project_files(project["id"])
            full.update(media_fields(app, full, files))
            full.pop("hlbb")
            out.append(full)
        return {"projects": out}

    @app.post("/api/hub/projects", status_code=201, tags=["projekty"])
    async def projects_create(body: dict[str, Any]) -> dict[str, Any]:
        board = project_board()
        project = await project_call(
            lambda: board.create(
                str(body.get("name") or ""),
                str(body.get("goal") or ""),
                str(body.get("state") or "idea"),
                str(body.get("notes") or ""),
            )
        )
        return await evaluated(project)

    @app.post("/api/hub/projects/import", status_code=201, tags=["projekty"])
    async def projects_import(
        file: UploadFile, name: str = Form(default=""), project_id: int | None = Form(default=None)
    ) -> dict[str, Any]:
        """A project's `docs/BOM.md` → its parts list (a new project, or lines
        added to `project_id`)."""
        from .projects import bom_title, parse_bom_markdown

        text = (await file.read()).decode("utf-8", errors="replace")
        lines = parse_bom_markdown(text)
        if not lines:
            raise HTTPException(409, "W pliku nie ma tabeli z kolumną „Część” — nic do zaimportowania.")
        board = project_board()
        if project_id is None:
            title = name.strip() or bom_title(text) or (file.filename or "BOM").rsplit(".", 1)[0]
            target = await project_call(lambda: board.create(title, state="building"))
            project_id = target["id"]
        project = await project_call(lambda: board.add_items(project_id, lines))
        return await evaluated(project)

    @app.get("/api/hub/projects/shopping", tags=["projekty"])
    async def projects_shopping() -> dict[str, Any]:
        """What to buy for the projects being planned or built."""
        from .projects import shopping

        return {"items": shopping(project_board(), await app.state.store.list_parts())}

    @app.get("/api/hub/shopping-list", tags=["projekty"])
    async def shopping_list(projects: str | None = None) -> dict[str, Any]:
        """The missing lines of projects merged into one list (P8.9b); `projects`
        = comma-separated ids, absent = every active project with missing lines."""
        from .shopping import build

        selected = None
        if projects is not None:
            selected = [int(x) for x in projects.split(",") if x.strip().isdigit()]
        board = project_board()
        out = await build(board, app.state.store, None)
        if selected is None:
            selected = [p["id"] for p in out["projects"] if p["selected"]]
        return await build(board, app.state.store, selected)

    @app.post("/api/hub/projects/shopping/prices", tags=["projekty"])
    async def projects_shopping_prices(body: dict[str, Any]) -> dict[str, Any]:
        """Prices for some shopping lines: `{"wanted": ["NE555P", …]}` (up to 10)."""
        from .rating import catalog_price

        catalog = make_catalog(settings, app.state.partdb)
        out = {}
        for wanted in [str(w) for w in (body.get("wanted") or [])][:10]:
            try:
                out[wanted] = await catalog_price(catalog, wanted)
            except Exception as exc:  # noqa: BLE001 — one failing line does not stop the rest
                out[wanted] = {"error": str(exc)[:200]}
        return {"prices": out}

    @app.get("/api/hub/projects/find", tags=["projekty"])
    async def projects_find(q: str) -> dict[str, Any]:
        """One project by `PR3`, `3` or its name (ADR-032 pt 1)."""
        board = project_board()
        return await evaluated(await project_call(lambda: board.find(q)))

    @app.get("/api/hub/projects/{project_id}", tags=["projekty"])
    async def projects_get(project_id: int) -> dict[str, Any]:
        board = project_board()
        return await evaluated(await project_call(lambda: board.get(project_id)))

    @app.get("/api/hub/projects/{project_id}/box", tags=["projekty"])
    async def projects_box(project_id: int) -> dict[str, Any]:
        """ADR-048: what of the project's list already lies in its project
        box(es), what lies elsewhere and what is missing; `other` = things in
        the box that are not on the list. The list matching is the project
        list's own (`availability`)."""
        from .project_box import project_summary
        from .projects import evaluate

        board = project_board()
        project = await project_call(lambda: board.get(project_id))
        parts = await app.state.store.list_parts()
        return project_summary(evaluate(project, parts), await app.state.store.list_locations(), parts)

    @app.patch("/api/hub/projects/{project_id}", tags=["projekty"])
    async def projects_update(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        board = project_board()
        return await evaluated(await project_call(lambda: board.update(project_id, body)))

    @app.post("/api/hub/projects/{project_id}/delete", tags=["projekty"])
    async def projects_delete(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Needs the project's name typed again — the list goes with it."""
        board = project_board()
        project = await project_call(lambda: board.get(project_id))
        if str(body.get("confirm") or "").strip() != project["name"]:
            raise HTTPException(409, "Potwierdzenie nie zgadza się z nazwą projektu.")
        await project_call(lambda: board.delete(project_id))
        for file in await app.state.store.list_project_files(project_id):
            await app.state.store.delete_project_file(file["id"])
        return {"deleted": project_id}

    @app.post("/api/hub/projects/{project_id}/items", status_code=201, tags=["projekty"])
    async def projects_add_items(project_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """`{"items": [{"wanted": "NE555", "qty": 2, "part_id": 301?, "status"?, "notes"?}]}`."""
        board = project_board()
        items = body.get("items") or [body]
        return await evaluated(await project_call(lambda: board.add_items(project_id, items)))

    @app.patch("/api/hub/projects/items/{item_id}", tags=["projekty"])
    async def projects_update_item(item_id: int, body: dict[str, Any]) -> dict[str, Any]:
        board = project_board()
        return await evaluated(await project_call(lambda: board.update_item(item_id, body)))

    @app.delete("/api/hub/projects/items/{item_id}", tags=["projekty"])
    async def projects_delete_item(item_id: int) -> dict[str, Any]:
        board = project_board()
        return await evaluated(await project_call(lambda: board.delete_item(item_id)))

    # Stage 11 (ADR-032): links, files, GitHub, revisions, photos — own module.
    from .web_projects import register as register_project_workplace

    register_project_workplace(app, settings, project_board, project_call, evaluated)

    # Stage 12 (ADR-033): the assembly from hlbb — own module.
    from .web_assembly import register as register_assembly

    register_assembly(app, settings, project_board, project_call, evaluated)

    # Bag labels printed at the bench (spec 2026-11-18) — own module.
    from .web_labels import register as register_labels

    register_labels(app, settings)

    # Units under a part (ADR-041, stage 14.1) — own module.
    from .web_units import register as register_units

    register_units(app, settings)

    # Sections and things inside things (ADR-044, stage 15) — own module.
    from .web_sections import register as register_sections

    register_sections(app, settings)

    # The battery tester module (stage 14.2, ADR-041) — own module.
    from .web_battery import register as register_battery

    register_battery(app, settings)

    # The chat assistant (plan 2026-11, stage 2) — own module.
    from .web_chat import register as register_chat

    register_chat(app, settings)

    # --- HobbyLab Hub: bench modules in one window (stage 7) -----------------

    from .module_proxy import ModuleProxy, ModuleUnavailable

    app.state.module_proxy = ModuleProxy()
    # The page that tells whether a module is alive, per kind.
    probe_path = {"camera": "/version", "tester": "/api/status"}

    def module_target(key: str) -> tuple[str, str]:
        if key == "camera":
            return app.state.kadr.base_url, ""
        if key == "tester":
            return app.state.tester.base_url, app.state.tester._token
        raise HTTPException(404, f"Nie ma modułu {key!r}")

    @app.get("/api/hub/modules", tags=["hub"])
    async def hub_modules() -> dict[str, Any]:
        """Bench modules: address, key (last 4 chars), on/off and whether they answer."""
        import asyncio

        from . import app_settings

        view = app_settings.modules_view()

        async def state(item: dict[str, Any]) -> dict[str, Any]:
            if not item["configured"]:
                return {**item, "online": False, "error": ""}
            base, token = module_target(item["key"])
            probe = await app.state.module_proxy.probe(base, probe_path[item["key"]], token)
            return {**item, **probe}

        return {"modules": list(await asyncio.gather(*(state(i) for i in view)))}

    @app.put("/api/hub/modules/{key}", tags=["hub"])
    async def hub_set_module(key: str, body: dict[str, Any]) -> dict[str, Any]:
        """`{"url": "http://…", "token": "…", "enabled": true}` — empty url turns it off."""
        from . import app_settings

        try:
            app_settings.set_module(key, body)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        apply_modules()
        return await hub_modules()

    # --- benches: the program at the bench PC connects to the hub (ADR-030) ----

    from .bench import BenchHub, BenchUnavailable

    app.state.benches = BenchHub()

    @app.post("/api/hub/bench/code", tags=["hub"])
    async def bench_code() -> dict[str, Any]:
        """A one-time code (10 min) to pair a new bench."""
        return app.state.benches.pairing.new_code()

    @app.post("/api/hub/bench/pair", tags=["hub"])
    async def bench_pair(body: dict[str, Any]) -> dict[str, str]:
        """Called by the bench program: trades the code for its own key."""
        try:
            return app.state.benches.pairing.redeem(str(body.get("code") or ""), str(body.get("name") or ""))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/hub/benches", tags=["hub"])
    async def benches_list() -> dict[str, Any]:
        return {"benches": app.state.benches.view()}

    @app.put("/api/hub/benches/{bench_id}/modules/{module}", tags=["hub"])
    async def bench_assign(bench_id: str, module: str, body: dict[str, Any]) -> dict[str, Any]:
        """`{"paths": ["/dev/v4l/by-id/…"]}` — this bench's devices for the module
        (camera: one or more cameras; tester: the Arduino's port). Empty = remove."""
        from .bench import assign

        try:
            assign(module, bench_id, [str(p) for p in body.get("paths") or []])
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        apply_modules()
        conn = app.state.benches.live.get(bench_id)
        if conn is not None:
            await conn.attach()
        return {"benches": app.state.benches.view()}

    @app.delete("/api/hub/benches/{bench_id}", tags=["hub"])
    async def bench_forget(bench_id: str) -> dict[str, Any]:
        from .bench import forget

        conn = app.state.benches.live.pop(bench_id, None)
        forget(bench_id)
        apply_modules()
        if conn is not None:
            conn.fail_all("stanowisko odłączone")
            await conn.ws.close(code=4001)
        return {"benches": app.state.benches.view()}

    @app.websocket("/api/hub/bench/ws")
    async def bench_socket(ws: WebSocket) -> None:
        from . import chat_bench
        from .bench import Connection, bench_for_token

        auth = ws.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else ws.query_params.get("token", "")
        bench_id = bench_for_token(token)
        await ws.accept()
        if bench_id is None:
            await ws.close(code=4001, reason="unknown bench key")
            return
        old = app.state.benches.live.pop(bench_id, None)
        if old is not None:
            old.fail_all("stanowisko połączyło się ponownie")
        conn = Connection(bench_id, ws)
        conn.on_run = app.state.assistant.on_message
        conn.on_chat = chat_bench.on_message
        conn.on_cmd = bench_command
        app.state.benches.live[bench_id] = conn
        logger.info("Stanowisko %s połączone", bench_id)
        try:
            while True:
                message = await ws.receive()
                if message.get("type") == "websocket.disconnect":
                    break
                raw = message.get("text") if message.get("text") is not None else message.get("bytes")
                if raw is not None:
                    await conn.handle(raw)
        except WebSocketDisconnect:
            pass
        finally:
            if app.state.benches.live.get(bench_id) is conn:
                app.state.benches.live.pop(bench_id, None)
            conn.fail_all("stanowisko rozłączone")
            chat_bench.lost(bench_id)
            if settings.inventory_store == "sqlite" and app.state.benches.live.get(bench_id) is None:
                app.state.assistant.lost_bench(bench_id)
            logger.info("Stanowisko %s rozłączone", bench_id)

    # --- the assistant's tools over HTTP, for paired benches only (ADR-031) -----
    # The assistant runs on the user's computer, which cannot `docker exec` into
    # this container. It reaches the same MCP tools at /mcp/ with its bench key.
    # Which tools a round may use is limited on the bench (`--allowed-tools`).

    if settings.inventory_store == "sqlite":
        from mcp.server.transport_security import TransportSecuritySettings

        from . import mcp_server as hub_mcp
        from .bench import bench_for_token

        mcp_http = hub_mcp.mcp.streamable_http_app(
            streamable_http_path="/",
            stateless_http=True,
            json_response=True,
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        app.state.mcp_manager = hub_mcp.mcp.session_manager

        async def mcp_for_benches(scope, receive, send):  # noqa: ANN001 — plain ASGI
            if scope["type"] == "http":
                auth = dict(scope.get("headers") or []).get(b"authorization", b"").decode(errors="replace")
                token = auth[7:] if auth.lower().startswith("bearer ") else ""
                if not token or bench_for_token(token) is None:
                    await send({"type": "http.response.start", "status": 401,
                                "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
                    await send({"type": "http.response.body",
                                "body": "Narzędzia asystenta tylko dla sparowanego stanowiska".encode()})
                    return
            await mcp_http(scope, receive, send)

        app.mount("/mcp", mcp_for_benches)

        # External agents (Perplexity…): their own address, keys and tool lists (ADR-049). The bench
        # keys do not open it and its keys do not open /mcp/.
        from . import agent_mcp

        agent_mcp.mount(app, settings)

        # The chat on the subscription (stage 9, ADR-050): tools for ONE chat turn, opened by a key
        # the hub makes for that turn. Neither the bench keys nor the agents' keys open it.
        from . import chat_bench

        chat_bench.mount(app, settings)

    # --- the assistant on the user's computer, scheduled by the hub (ADR-031) ----

    from .assistant import API_ONLY, Assistant, RunLog
    from .assistant import update as assistant_update

    async def missing_datasheet_jobs(part_ids: list[int] | None = None) -> dict[str, int]:
        """Enrich jobs for parts without a datasheet. With `part_ids`: those parts
        (a button on a card — asked even if tried before); without: every part with
        an MPN and no datasheet, minus those in a job or tried within 30 days."""
        out, _job_ids = await aj.ask_datasheets(job_board(), settings.hub_db_path, app.state.store, part_ids)
        return out

    async def nightly_sweep() -> int:
        out = await missing_datasheet_jobs()
        if out["created"]:
            logger.info("Asystent: %s części bez datasheetu dodane do zleceń", out["created"])
        return out["created"]

    def bench_connection(bench_id: str) -> Any:
        return app.state.benches.live.get(bench_id)

    from . import assistant_api

    data_dir = Path(settings.bom_db_path).parent

    def api_runner(kind: str) -> Any:
        async def run(limit: int) -> dict[str, Any]:
            """ADR-039: the hub does the job itself, with the user's API key."""
            from .assistant import config as assistant_config

            model = assistant_config()["api_model"] or assistant_api.DEFAULT_MODEL
            return await assistant_api.run(assistant_api.load_key(data_dir), kind, limit, model)

        return run

    app.state.assistant = Assistant(
        RunLog(settings.hub_db_path), jobs_pending_counts, bench_connection, nightly_sweep,
        local={kind: api_runner(kind) for kind in assistant_api.KINDS},
        local_ready=lambda: bool(assistant_api.load_key(data_dir)),
    )

    async def assistant_view() -> dict[str, Any]:
        view = await app.state.assistant.view(app.state.benches.view())
        key = assistant_api.load_key(data_dir)
        view["api"] = {
            "key": assistant_api.key_hint(key),
            "ready": bool(key),
            "default_model": assistant_api.DEFAULT_MODEL,
        }
        return view

    def assistant_ready() -> None:
        if settings.inventory_store != "sqlite":
            raise HTTPException(400, "Asystent działa tylko na własnej bazie huba")
        app.state.store.migrate()

    @app.get("/api/assistant", tags=["asystent"])
    async def assistant_get() -> dict[str, Any]:
        """Harmonogram, wybrane stanowisko, stan (pracuje / offline), dziennik przebiegów."""
        assistant_ready()
        return await assistant_view()

    @app.put("/api/assistant", tags=["asystent"])
    async def assistant_put(body: dict[str, Any]) -> dict[str, Any]:
        """`{"schedule": {"enrich": {"start": "02:00", …}}, "bench_id": "…", "paused": false, "sweep": true}`."""
        assistant_ready()
        try:
            assistant_update(body, {b["id"] for b in app.state.benches.view()})
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return await assistant_view()

    @app.post("/api/assistant/api-key", tags=["asystent"])
    async def assistant_api_key(body: dict[str, Any]) -> dict[str, Any]:
        """Klucz API Anthropic (ADR-039): `{"key": "sk-ant-…"}`, pusty = usuń.
        Leży w osobnym pliku (600); ekran dostaje tylko cztery ostatnie znaki."""
        assistant_ready()
        key = str(body.get("key") or "").strip()
        if key and not key.startswith("sk-ant-"):
            raise HTTPException(400, "To nie wygląda na klucz API Anthropic (sk-ant-…).")
        assistant_api.save_key(data_dir, key)
        return await assistant_view()

    async def wake(kind: str) -> dict[str, Any]:
        """Ask for a run now (outside the schedule's hours too) and look at once."""
        from .assistant import config as assistant_config

        app.state.assistant.want(kind)
        cfg = assistant_config()
        conn = app.state.assistant.bench()
        here = app.state.assistant.runs_here(kind)
        if cfg["paused"]:
            status = "paused"
        elif here:
            # API: no daily cap for a button (the person pays per token).
            if app.state.assistant.log.active():
                status = "after_current"
            else:
                run = await app.state.assistant.tick()
                status = "started" if run and run["kind"] == kind else (
                    "nothing" if kind not in app.state.assistant.wanted else "after_current")
        elif kind in API_ONLY:
            # Only the API engine does this kind; a bench is never asked.
            app.state.assistant.wanted = [k for k in app.state.assistant.wanted if k != kind]
            status = "no_key" if cfg["engine"] == "api" else "engine"
        elif not cfg["bench_id"]:
            status = "no_bench"
        elif conn is None:
            status = "offline"
        elif not (conn.hello.get("assistant") or {}).get("ok"):
            status = "no_agent"
        elif app.state.assistant.over_daily(kind):
            app.state.assistant.wanted = [k for k in app.state.assistant.wanted if k != kind]
            status = "daily_limit"
        elif app.state.assistant.log.active():
            status = "after_current"
        else:
            run = await app.state.assistant.tick()
            status = "started" if run and run["kind"] == kind else (
                "nothing" if kind not in app.state.assistant.wanted else "after_current")
        return {"status": status, "pending": (await jobs_pending_counts()).get(kind, 0)}

    app.state.wake = wake

    @app.post("/api/assistant/run", tags=["asystent"])
    async def assistant_run(body: dict[str, Any]) -> dict[str, Any]:
        """„Uruchom teraz”: `{"kind": "recognize" | "rate" | "enrich"}`. Zlecenia,
        które czekają, idą do asystenta od razu; gdy jest offline — czekają na niego."""
        assistant_ready()
        try:
            return await wake(str(body.get("kind") or ""))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    async def bench_command(bench_id: str, msg: dict[str, Any]) -> dict[str, Any]:
        """What the program on the PC (tray icon, its window) may ask the hub:
        `status`, `pause` {paused}, `run` {kind}, `datasheets`, `use_me` {on} —
        authenticated by the bench's socket, so it works from outside too."""
        from .assistant import config as assistant_config

        assistant_ready()
        op = str(msg.get("op") or "")
        if op == "pause":
            assistant_update({"paused": bool(msg.get("paused"))}, set())
        elif op == "use_me":
            current = assistant_config()["bench_id"]
            if msg.get("on"):
                assistant_update({"bench_id": bench_id}, {bench_id})
            elif current == bench_id:
                assistant_update({"bench_id": ""}, set())
        elif op == "run":
            return await wake(str(msg.get("kind") or ""))
        elif op == "datasheets":
            out = await missing_datasheet_jobs(None)
            return {**out, **await wake("enrich")}
        elif op != "status":
            raise ValueError(f"Nieznane polecenie {op!r}")
        view = await app.state.assistant.view(app.state.benches.view())
        busy = view["busy"]
        return {
            "is_assistant": view["bench_id"] == bench_id,
            "paused": view["paused"],
            "pending": view["pending"],
            "next": view["next"],
            "today": view["today"],
            "per_day": {k: v.get("per_day") for k, v in view["schedule"].items()},
            "limit": {k: v.get("limit") for k, v in view["schedule"].items()},
            "busy": {"kind": busy["kind"], "started_at": busy["started_at"]} if busy else None,
            "last": {k: view["runs"][0][k] for k in ("kind", "state", "summary", "finished_at")} if view["runs"] else None,
        }

    @app.post("/api/assistant/datasheets", tags=["asystent"])
    async def assistant_datasheets(body: dict[str, Any] | None = None) -> dict[str, Any]:
        """„Pobierz brakujące datasheety”: bez `part_ids` — wszystkie części z MPN
        bez datasheetu; z `part_ids` — tylko te. Tworzy zlecenia i budzi asystenta."""
        assistant_ready()
        ids = [int(i) for i in (body or {}).get("part_ids") or []]
        try:
            out = await missing_datasheet_jobs(ids or None)
        except aj.JobError as exc:  # every asked part already has an open job
            raise HTTPException(exc.status, exc.detail) from exc
        return {**out, **await wake("enrich")}

    # "Order analysis" of a scrap-board photo (Recovery screen): the API engine does it and
    # saves the candidates on the camera bench.

    def bench_relay_ready() -> bool:
        """The camera bench can be reached now (a connected bench, or a module address)."""
        if app.state.benches.configured("camera"):
            return app.state.benches.connection_for("camera") is not None
        return bool(module_target("camera")[0])

    async def recovery_relay(method: str, path: str, body: bytes) -> tuple[int, bytes]:
        """One call to the camera bench for the assistant's tools; raises when it is not there."""
        plain = {"accept-encoding": "identity", "content-type": "application/json"}
        if app.state.benches.configured("camera"):
            status, _headers, chunks = await app.state.benches.relay("camera", method, path, "", plain, body)
        else:
            base, token = module_target("camera")
            status, _headers, chunks = await app.state.module_proxy.forward(base, path, method, "", plain, body, token)
        return status, b"".join([chunk async for chunk in chunks])

    from . import mcp_server as recovery_mcp

    recovery_mcp.bench_relay = recovery_relay
    recovery_mcp.bench_relay_ready = bench_relay_ready

    @app.post("/api/assistant/recovery", tags=["asystent"])
    async def assistant_recovery_order(body: dict[str, Any]) -> dict[str, Any]:
        """„Zleć analizę”: `{"photo": "Z345", "note": "…"}`. Tworzy zlecenie `recovery` i budzi
        asystenta (tylko silnik API). `wake` + `bench_online` mówią, co powiedzieć człowiekowi."""
        from .assistant import config as assistant_config

        assistant_ready()
        photo = str(body.get("photo") or "").strip().upper()
        try:
            job = await aj.ask_recovery(job_board(), app.state.camera_photos, photo, body.get("note") or "",
                                        engine=assistant_config()["engine"])
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return {"job": job, "wake": await wake("recovery"), "bench_online": bench_relay_ready()}

    @app.delete("/api/assistant/recovery/{job_id}", tags=["asystent"])
    async def assistant_recovery_cancel(job_id: int) -> dict[str, Any]:
        """Odwołaj zlecenie analizy, którego asystent jeszcze nie wziął."""
        assistant_ready()
        try:
            return {"job": aj.cancel_recovery(job_board(), job_id)}
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0])) from exc
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc

    @app.get("/api/assistant/recovery/{photo}", tags=["asystent"])
    async def assistant_recovery_state(photo: str) -> dict[str, Any]:
        """Najnowsze zlecenie analizy tej płytki (albo null), czy stanowisko odpowiada
        i który silnik pracuje — z tego karta „czeka na analizę” rysuje przycisk."""
        from .assistant import config as assistant_config

        assistant_ready()
        return {"job": aj.recovery_latest(job_board(), photo.strip().upper()),
                "bench_online": bench_relay_ready(), "engine": assistant_config()["engine"]}

    # "Analyse again" with a note for the assistant, from the part card.

    def review_view(part_id: int) -> dict[str, Any]:
        jobs = job_board().for_part("review", part_id, limit=5)
        out = []
        for j in jobs:
            cancelled = j["state"] == "failed" and j.get("result") == "odwołane"
            result = j.get("result") or ""
            # The assistant's answer: the note of the batch the job went in.
            answer = j.get("batch_result") or ("" if cancelled or result.startswith("w paczce #") else result)
            out.append({k: j.get(k) for k in ("id", "state", "created_at", "updated_at")}
                       | {"note": j["payload"].get("note") or "", "answer": answer, "cancelled": cancelled})
        return {"part_id": part_id, "jobs": out}

    @app.get("/api/hub/parts/{part_id}/review", tags=["asystent"])
    async def part_review(part_id: int) -> dict[str, Any]:
        """Notes left for the assistant on this part and what came of them (newest first)."""
        assistant_ready()
        return review_view(part_id)

    @app.post("/api/hub/parts/{part_id}/review", tags=["asystent"])
    async def part_review_ask(part_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """„Przeanalizuj ponownie”: `{"note": "to jest LM2596, nie LM2576"}`. Tworzy
        zlecenie `review` i budzi asystenta."""
        assistant_ready()
        try:
            job = await aj.ask_review(job_board(), app.state.store, part_id, body.get("note") or "")
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return {**await wake("review"), "job": job, **review_view(part_id)}

    @app.get("/api/hub/parts/{part_id}/assistant-state", tags=["asystent"])
    async def part_assistant_state(part_id: int) -> dict[str, Any]:
        """What the assistant is doing with this part and when it last changed it (P8.8):
        `locks` = open jobs by the card's names (review | rate | datasheet | pins), each
        `{kind, id, state, since, hhmm}`; `stamp` = UTC ISO time of the newest change made by the
        assistant (History, actor "agent"), or null. Read-only; the card draws both quietly."""
        assistant_ready()
        locks = await aj.part_locks(job_board(), app.state.queue.db, part_id)
        try:
            last = await app.state.store.history(1, "agent", part_id)
        except StoreError:
            last = []
        at = str(last[0]["at"]).replace(" ", "T") if last else ""
        return {"part_id": part_id, "locks": locks,
                "stamp": (at if at.endswith("Z") or "+" in at else at + "Z") if at else None}

    @app.delete("/api/hub/review-jobs/{job_id}", tags=["asystent"])
    async def part_review_cancel(job_id: int) -> dict[str, Any]:
        """Call off an analysis the assistant has not taken yet."""
        assistant_ready()
        try:
            job = aj.cancel_review(job_board(), job_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0])) from exc
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
        return review_view(job["payload"]["part_ids"][0])

    # Module descriptions (pinouts) and the hub's KiCad libraries (ADR-034).
    from .pins_api import register as register_pins

    register_pins(app, settings, wake=wake, job_board=job_board)

    # What the chat's job cards (review_part, rate_part, …) use; looked up at each use, because
    # the queue and the store are created in the app's lifespan.
    from . import kicad as kicad_libs

    app.state.chat.job_deps = lambda: {
        "job_board": job_board, "wake": wake, "queue_db": app.state.queue.db,
        "data_dir": data_dir, "kicad_root": kicad_libs.library_root(settings.hub_db_path),
        # What the chat's read tools use (`chat_read`): the Add queue, its proposals, the place hints
        # of the Add screen (the same closure, the same cache), the hub's copy of the bench photos.
        "queue": app.state.queue, "proposals": app.state.proposals, "place_hints": add_slot_hints,
        "camera_photos": getattr(app.state, "camera_photos", None), "assistant": app.state.assistant,
        # The approving/re-recognising object of the Add screen (the chat's queue actions, piece 3).
        "reviewer": reviewer,
        # "Is the camera bench reachable?" for the analyse_board card's honest text.
        "bench_online": bench_relay_ready,
    }

    # Questions from the assistant (P8.1): cards in the chat, answered with one tap.
    from .web_questions import register as register_questions

    register_questions(app, settings)

    # Keys of external agents for /agent-mcp/ (P8B.1, ADR-049).
    from .web_agent_keys import register as register_agent_keys

    register_agent_keys(app, settings)

    # A photo of a whole box cut per compartment (P8.11, docs/zdjecie-pudelka-hub2.md).
    from .web_whole_box import register as register_whole_box

    register_whole_box(app, settings)

    # "Material for the blog" marks (P8.9a, docs/material-na-bloga-hub2.md).
    from .blog_mark import register as register_blog_marks

    register_blog_marks(app, settings)

    @app.get("/api/hub/modules/pairing", tags=["hub"])
    async def hub_module_pairing() -> dict[str, str]:
        """The key a module puts in its config to announce itself to this hub."""
        from . import app_settings

        return {"key": app_settings.pairing_key()}

    @app.post("/api/hub/modules/announce", tags=["hub"])
    async def hub_module_announce(body: dict[str, Any], request: Request) -> dict[str, Any]:
        """A bench module says it is here: `{"key": "camera", "url": "http://…:8097",
        "name", "version", "token"?}`, with `Authorization: Bearer <pairing key>`.
        Modules send it at start and every 30 s — that is their "seen"."""
        import hmac

        from . import app_settings

        given = request.headers.get("authorization", "")
        given = given[7:] if given.lower().startswith("bearer ") else ""
        if not hmac.compare_digest(given, app_settings.pairing_key()):
            raise HTTPException(401, "Zły klucz parowania")
        try:
            seen = app_settings.record_announce(str(body.get("key") or ""), body)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        apply_modules()
        return {"ok": True, **seen}

    # The hub's copy of the camera photos (ADR-030 pt 5): the bench sends them,
    # the camera screens read them when the bench is off.
    from . import photo_render
    from .web_camera_photos import camera_photo_id, offline_response
    from .web_camera_photos import register as register_camera_photos

    register_camera_photos(app, settings)

    async def camera_copy(key: str, request: Request, path: str) -> Response | None:
        if key != "camera":
            return None
        import asyncio

        # Drawing the grid on a full-size photo takes a moment: off the event loop.
        return await asyncio.to_thread(offline_response, app.state.camera_photos, request, path)

    async def camera_drawn_photo(key: str, path: str, request: Request) -> Response | None:
        """`GET photos/Z14.jpg` (not `?raw=1`) with the bench on: the bench sends
        the clean original and its metadata, the hub draws grid, markers and the
        number — the same drawing as from the hub's copy. `None` = not such a
        call. Raises BenchUnavailable / ModuleUnavailable like a plain relay."""
        import asyncio

        if key != "camera" or request.method != "GET":
            return None
        pid = camera_photo_id(path)
        if pid is None or photo_render.wants_raw(dict(request.query_params)):
            return None
        if not app.state.benches.configured(key) and not module_target(key)[0]:
            return None  # no camera set at all: the copy answers (module_call below)

        async def fetch(sub: str, query: str) -> tuple[int, dict[str, str], bytes]:
            plain = {"accept-encoding": "identity"}
            if app.state.benches.configured(key):
                status, headers, body = await app.state.benches.relay(key, "GET", sub, query, plain, b"")
            else:
                base, token = module_target(key)
                status, headers, body = await app.state.module_proxy.forward(base, sub, "GET", query, plain, b"", token)
            return status, headers, b"".join([chunk async for chunk in body])

        status, headers, raw = await fetch(f"photos/{pid}.jpg", "raw=1")
        if status != 200:
            ctype = next((v for k, v in headers.items() if k.lower() == "content-type"), "application/json")
            return Response(raw, status_code=status, media_type=ctype)
        m_status, _, m_body = await fetch(f"photos/{pid}.json", "")
        try:
            meta = json.loads(m_body) if m_status == 200 else {}
        except ValueError:
            meta = {}
        try:
            drawn = await asyncio.to_thread(
                photo_render.photo, pid, raw, meta if isinstance(meta, dict) else {}, dict(request.query_params)
            )
        except OSError as exc:  # not an image Pillow can read
            raise HTTPException(502, f"Stanowisko przysłało zdjęcie, którego hub nie odczyta: {exc}") from exc
        return Response(drawn, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.api_route(
        "/api/hub/modules/{key}/call/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        tags=["hub"],
    )
    async def module_call(key: str, path: str, request: Request) -> Response:
        """A call to the module's own API, passed through the hub (the hub's
        screens draw the module; the module only answers). Streams — the
        camera's MJPEG, the tester's live events — flow as they come."""
        from fastapi.responses import StreamingResponse

        try:
            drawn = await camera_drawn_photo(key, path, request)
        except (BenchUnavailable, ModuleUnavailable):
            drawn = await camera_copy(key, request, path)
            if drawn is None:
                raise HTTPException(502, "Stanowisko nie odpowiada") from None
        if drawn is not None:
            return drawn
        if app.state.benches.configured(key):
            try:
                status, headers, body = await app.state.benches.relay(
                    key, request.method, path, request.url.query, dict(request.headers), await request.body()
                )
            except BenchUnavailable as exc:
                copy = await camera_copy(key, request, path)
                if copy is not None:
                    return copy
                raise HTTPException(502, f"Stanowisko: {exc}") from exc
            if key == "camera" and request.method == "POST" and path.strip("/") == "photos/trash/empty" and status < 400:
                app.state.camera_photos.empty_trash()  # the only time the hub drops its copies
            return StreamingResponse(body, status_code=status, headers=headers)
        base, token = module_target(key)
        if not base:
            copy = await camera_copy(key, request, path)
            if copy is not None:
                return copy
            raise HTTPException(404, "Moduł nie jest ustawiony")
        try:
            status, headers, body = await app.state.module_proxy.forward(
                base,
                path,
                request.method,
                request.url.query,
                dict(request.headers),
                await request.body(),
                token,
            )
        except ModuleUnavailable as exc:
            copy = await camera_copy(key, request, path)
            if copy is not None:
                return copy
            raise HTTPException(502, f"Moduł nie odpowiada: {exc}") from exc
        headers = {k: v for k, v in headers.items() if k.lower() != "location"}
        return StreamingResponse(body, status_code=status, headers=headers)

    @app.get("/api/history", tags=["historia"])
    async def history(
        limit: int = 50, actor: str | None = None, part: int | None = None
    ) -> dict[str, Any]:
        """Ostatnie operacje na magazynie (najnowsze pierwsze), każda ze
        zmianami przed/po. `actor`: person | agent | module; `part`: only
        operations on this part."""
        try:
            entries = await app.state.store.history(
                max(1, min(limit, 500)), actor, part
            )
        except StoreError as exc:
            raise HTTPException(status_code=502, detail=f"Magazyn: {exc}") from exc
        return {"entries": entries}

    @app.post("/api/history/{batch}/undo", tags=["historia"])
    async def undo(batch: str) -> dict[str, Any]:
        """Cofnij jedną operację. 409, gdy później zmieniono to samo."""
        try:
            result = await app.state.store.undo(batch)
        except StoreRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        logger.info("Historia: cofnięto %s (%s zmian)", batch, result["changes"])
        return result

    @app.get("/api/warsztat/snapshot", tags=["warsztat"])
    async def warsztat_snapshot_route() -> dict[str, Any]:
        """Cały magazyn w postaci wierszy listy — szukanie dzieje się w
        przeglądarce, więc nie ma tu parametru `q`."""
        try:
            return await warsztat_snapshot(app.state.store, settings.public_base_url)
        except StoreError as exc:
            raise HTTPException(
                status_code=502, detail=f"Magazyn nie odpowiedział: {exc}"
            ) from exc

    @app.get("/api/warsztat/parts/{part_id}", tags=["warsztat"])
    async def warsztat_part(part_id: int) -> dict[str, Any]:
        """Karta części: opis, uwagi, zdjęcia, datasheet, sklep, parametry."""
        try:
            return await fresh_card(part_id)
        except StoreError as exc:
            status = 404 if exc.status == 404 else 502
            raise HTTPException(status_code=status, detail=str(exc)) from exc

    # --- Warsztat: zapisy z karty części (ADR-022, etap 2) -----------------
    #
    # Każdy zapis oddaje świeżą kartę razem z wierszem listy (`row`), więc
    # telefon podmienia jedną część zamiast pobierać cały magazyn.

    async def fresh_card(part_id: int) -> dict[str, Any]:
        card = await part_card(app.state.store, part_id, settings.public_base_url)
        card["project_place"] = await project_place_of(part_id)
        return card

    async def project_place_of(part_id: int) -> dict[str, Any] | None:
        """ADR-048: `{now, target}` when the part lies in a project box, else None."""
        from .project_box import project_place

        store = app.state.store
        locations = await store.list_locations()
        if not any(loc.project_box for loc in locations):
            return None
        part = await store.get_part(part_id, full=False)
        plans = {r["part_id"]: r for r in await store.list_placements() if r["part_id"] == part_id}
        return project_place(part, locations, await store.list_parts(), plans)

    async def run_edit(part_id: int, action: Any) -> dict[str, Any]:
        try:
            await action
        except edit.EditError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(
                status_code=502, detail=f"Magazyn odrzucił zapis: {exc}"
            ) from exc
        from .store.action import current_batch

        # `batch` = this request's history operation: "Undo" in the toast.
        return {**(await fresh_card(part_id)), "batch": current_batch()}

    @app.post("/api/warsztat/parts/{part_id}", tags=["warsztat"])
    async def warsztat_edit_part(
        part_id: int, changes: dict[str, Any]
    ) -> dict[str, Any]:
        """Nazwa, opis, uwagi, kategoria, sprawdzone, dane techniczne, linki."""
        return await run_edit(
            part_id, edit.update_fields(app.state.store, part_id, changes)
        )

    @app.post("/api/warsztat/parts/{part_id}/measurement", tags=["warsztat"])
    async def warsztat_measurement(
        part_id: int, result: dict[str, Any]
    ) -> dict[str, Any]:
        """Pomiar testerem przy części z magazynu: wynik `POST /api/tester/measure`
        zastępuje poprzedni pomiar tej części (stary zostaje w historii)."""
        return await run_edit(
            part_id,
            edit.set_measurement(
                app.state.store,
                part_id,
                result,
                f"{settings.public_base_url}/api/warsztat/parts/{part_id}/schematic.svg",
            ),
        )

    @app.post("/api/warsztat/parts/{part_id}/quantity", tags=["warsztat"])
    async def warsztat_quantity(part_id: int, body: dict[str, Any]) -> dict[str, Any]:
        n = body.get("n")
        return await run_edit(
            part_id,
            edit.set_quantity(
                app.state.store,
                part_id,
                str(body.get("kind") or ""),
                None if n is None else float(n),
                bool(body.get("low")),
            ),
        )

    @app.post("/api/warsztat/parts/{part_id}/take", tags=["warsztat"])
    async def warsztat_take(part_id: int) -> dict[str, Any]:
        """„−1 wziąłem”."""
        return await run_edit(part_id, edit.take_one(app.state.store, part_id))

    @app.post("/api/warsztat/parts/{part_id}/put-back", tags=["warsztat"])
    async def warsztat_put_back(part_id: int) -> dict[str, Any]:
        """„+1 odłożyłem” — odwrotność `take`, z tymi samymi regułami."""
        return await run_edit(part_id, edit.put_back_one(app.state.store, part_id))

    @app.post("/api/warsztat/parts/{part_id}/box", tags=["warsztat"])
    async def warsztat_assign(part_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Włóż do pudełka; z `from` — przenieś z tamtego. Włożenie zdejmuje
        propozycję z planu sortowania (ADR-038) — chyba że do pudełka projektu:
        tam plan jest miejscem docelowym na później (ADR-048). Przeniesienie
        (`from`) planu nie rusza, jak dotąd: po wyjęciu z pudełka projektu część
        leży w zwykłym pudełku, więc cel i tak wynika z miejsca, a „Cofnij”
        przywraca go razem z częścią."""
        source = body.get("from")
        box_id = int(body["box"])
        card = await run_edit(
            part_id,
            edit.assign_box(
                app.state.store,
                part_id,
                box_id,
                None if source is None else int(source),
            ),
        )
        if source is None:
            into = next((loc for loc in await app.state.store.list_locations() if loc.id == box_id), None)
            if into is None or not into.project_box:
                if await app.state.store.drop_placements([part_id]):
                    card["project_place"] = await project_place_of(part_id)
        return card

    # --- sorting plan (ADR-038) --------------------------------------------

    @app.get("/api/hub/placements", tags=["hub"])
    async def hub_placements() -> dict[str, Any]:
        """The assistant's proposals: part → target box, with the reason."""
        from .sorting import MIN_NEW_BOX, relink_new_boxes

        await relink_new_boxes(app.state.store)
        rows = await app.state.store.list_placements()
        return {
            "placements": [
                {
                    "part": r["part_id"],
                    "box": r["location_id"],
                    "new": r["box_name"],
                    "why": r["reason"],
                }
                for r in rows
            ],
            "min_new": MIN_NEW_BOX,
        }

    @app.post("/api/hub/placements", tags=["hub"])
    async def hub_placements_set(body: dict[str, Any]) -> dict[str, Any]:
        """The person changes the plan of several parts to one box (ADR-038)."""
        try:
            ids = [int(x) for x in body.get("parts") or []]
            box = int(body["box"])
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Podaj `parts` i `box`.") from exc
        try:
            n = await app.state.store.set_placements(
                [(pid, box, "zmienione ręcznie") for pid in ids], actor="person"
            )
        except StoreError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"planned": n}

    @app.delete("/api/hub/placements/{part_id}", tags=["hub"])
    async def hub_placement_drop(part_id: int) -> dict[str, Any]:
        """„Nie tu” — forget the proposal of one part."""
        return {"dropped": await app.state.store.drop_placements([part_id])}

    # --- project boxes (ADR-048, docs/pudelko-projektu-hub2.md) ----------------

    def project_box_entry(loc: Any) -> dict[str, Any]:
        return {"id": loc.id, "code": loc.code, "name": loc.name,
                "project": {"id": loc.project_id, "name": loc.project_name} if loc.project_id is not None else None}

    @app.post("/api/hub/project-boxes", tags=["hub"])
    async def project_box_mark(body: dict[str, Any]) -> dict[str, Any]:
        """Mark a box as a project box and link it to a project:
        `{"box": id, "project": id | null}`. `previous` undoes it."""
        from .locations import _is_box

        try:
            box_id = int(body["box"])
            project = body.get("project")
            project_id = None if project in (None, "") else int(project)
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(400, "Podaj `box` (numer pudełka) i `project` (numer projektu albo null).") from exc
        store = app.state.store
        locations = await store.list_locations()
        by_id = {loc.id: loc for loc in locations}
        loc = by_id.get(box_id)
        if loc is None:
            raise HTTPException(404, f"Nie ma pudełka #{box_id}")
        if not _is_box(loc, by_id):
            raise HTTPException(409, f"{loc.code} to przegródka albo miejsce odzysku — oznacza się całe pudełko.")
        try:
            previous = await store.set_project_box(box_id, project_id)
        except StoreError as exc:
            raise HTTPException(409, str(exc)) from exc
        fresh = {x.id: x for x in await store.list_locations()}
        return {"box": project_box_entry(fresh[box_id]), "previous": previous}

    @app.delete("/api/hub/project-boxes/{box_id}", tags=["hub"])
    async def project_box_unmark(box_id: int) -> dict[str, Any]:
        """The box is an ordinary box again (its contents stay where they are)."""
        try:
            previous = await app.state.store.drop_project_box(box_id)
        except StoreError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"unmarked": box_id, "previous": previous}

    app.state.project_boxes_cache = None

    @app.get("/api/hub/project-boxes", tags=["hub"])
    async def project_boxes_list() -> dict[str, Any]:
        """Every project box with what lies in it: `now` (the project box) and
        `target` (where each thing goes afterwards, worked out on read). Kept
        until the next write to the hub database, so polling after
        `GET /api/hub/changes` costs nothing (P5.9)."""
        from .project_box import contents

        store = app.state.store
        stamp_of = getattr(store, "data_stamp", None)
        stamp = stamp_of() if stamp_of is not None and getattr(store, "read_cache", False) else None
        hit = app.state.project_boxes_cache
        if stamp is not None and hit is not None and hit[0] == stamp:
            return hit[1]
        locations = await store.list_locations()
        if not any(loc.project_box for loc in locations):
            out: dict[str, Any] = {"boxes": []}
        else:
            parts = await store.list_parts()
            plans = {r["part_id"]: r for r in await store.list_placements()}
            out = {"boxes": await asyncio.to_thread(contents, locations, parts, plans)}
        if stamp is not None:
            app.state.project_boxes_cache = (stamp, out)
        return out

    @app.post("/api/hub/parts/{part_id}/place-alternatives", tags=["hub"])
    async def part_place_alternatives(part_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """„Inne miejsce” for a part already in the inventory — what "unpack
        the project box" asks when the target is full, missing or not known
        (ADR-048; the same walk as P5.6 for a waiting thing). The assistant's
        word is the part's sorting plan. Reads only; the move is
        `POST /api/warsztat/parts/{id}/box` with `from`."""
        from .locations import known_place

        body = body or {}
        exclude = body.get("exclude") or []
        if not isinstance(exclude, list) or not all(isinstance(x, (int, str)) and not isinstance(x, bool)
                                                    for x in exclude):
            raise HTTPException(422, "`exclude` to lista numerów miejsc albo nazw pudełek")
        try:
            limit = max(1, min(int(body.get("limit") or 10), 50))
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "`limit` to liczba") from exc
        store = app.state.store
        try:
            part = await store.get_part(part_id, full=False)
        except StoreError as exc:
            raise HTTPException(404, f"Nie ma części #{part_id}") from exc
        ctx = await place_context()
        by_id = {loc.id: loc for loc in ctx["locations"]}
        plan = next((r for r in await store.list_placements() if r["part_id"] == part_id), None)
        hint = ""
        if plan is not None:
            planned = by_id.get(plan.get("location_id"))
            hint = planned.name if planned is not None else str(plan.get("box_name") or "")
        category = part.category.name if part.category else ""
        thing = {"name": part.name, "mpn": part.mpn, "category": category, "package": part.package,
                 "mount": part.mount,
                 "section": part.section.id if part.section is not None and len(ctx["sections"]) >= 2 else None}
        known = known_place(ctx["locations"], ctx["parts"], part.name, part.mpn, category=category)
        walk = walk_for(thing, hint, ctx, (), exclude, limit, known=known)
        alternatives = walk["alternatives"]
        return {"part_id": part_id, **walk, "next": alternatives[0] if alternatives else None}

    @app.post("/api/hub/parts/{part_id}/suggest-box", tags=["hub"])
    async def hub_suggest_box(part_id: int) -> dict[str, Any]:
        """„Zapytaj asystenta, do którego pudełka” (ADR-038 pt 15): jedno wywołanie API,
        wynik zapisany jako propozycja, jeśli część leży luzem albo w przegródce odzysku."""
        try:
            return await aj.ask_box(app.state.store, data_dir, part_id)
        except aj.JobError as exc:
            raise HTTPException(exc.status, exc.detail) from exc

    @app.post("/api/hub/sort/put", tags=["hub"])
    async def hub_sort_put(body: dict[str, Any]) -> dict[str, Any]:
        """Put several loose parts into one box or compartment (a photo group,
        or every proposal of a kit box). Returns fresh list rows."""
        from .sorting import put_away
        from .warsztat import low_threshold, part_row

        try:
            ids = [int(x) for x in body.get("parts") or []]
            box = int(body["box"])
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Podaj `parts` i `box`.") from exc
        if not ids:
            raise HTTPException(status_code=400, detail="Pusta lista części.")
        store = app.state.store
        from .store.action import current_batch

        result = await put_away(store, ids, box)
        low_at = await low_threshold(store)
        rows = [
            part_row(await store.get_part(pid, full=False), settings.public_base_url, low_at)
            for pid in ids
        ]
        # `batch` = the history operation: "Undo" in the toast takes it back.
        return {"done": result.done, "skipped": result.skipped, "rows": rows,
                "batch": current_batch()}

    @app.delete("/api/warsztat/parts/{part_id}/box/{box_id}", tags=["warsztat"])
    async def warsztat_unassign(part_id: int, box_id: int) -> dict[str, Any]:
        return await run_edit(
            part_id, edit.remove_from_box(app.state.store, part_id, box_id)
        )

    @app.post("/api/warsztat/parts/{part_id}/photos", tags=["warsztat"])
    async def warsztat_add_photo(part_id: int, photo: UploadFile) -> dict[str, Any]:
        """Zdjęcie części z aparatu. Plik leży u nas (w katalogu objętym nocną
        kopią), a w Part-DB jest jego adres — jak przy zdjęciach z intake'u."""
        media_type = resolve_image_type(photo.content_type or "", photo.filename or "")
        if media_type is None:
            raise HTTPException(status_code=400, detail="To nie jest zdjęcie")
        data = await photo.read()
        if not data:
            raise HTTPException(status_code=400, detail="Pusty plik")
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail="Zdjęcie większe niż 25 MB")
        folder = app.state.queue.photo_dir / "parts"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        name = f"{part_id}-{stamp}{ALLOWED_IMAGE_TYPES[media_type]}"
        (folder / name).write_bytes(data)
        url = f"{settings.public_base_url}/api/warsztat/photo/{name}"
        return await run_edit(
            part_id,
            edit.add_photo(
                app.state.store, part_id, url, f"Zdjęcie własne ({stamp[:8]})"
            ),
        )

    @app.post("/api/warsztat/boxes/{box_id}/photo", tags=["warsztat"])
    async def warsztat_box_photo(box_id: int, photo: UploadFile) -> dict[str, Any]:
        """Zdjęcie pudełka z aparatu — ta sama droga co zdjęcie części:
        plik u nas, w Part-DB adres. Oddaje świeżą listę pudełek."""
        media_type = resolve_image_type(photo.content_type or "", photo.filename or "")
        if media_type is None:
            raise HTTPException(status_code=400, detail="To nie jest zdjęcie")
        data = await photo.read()
        if not data:
            raise HTTPException(status_code=400, detail="Pusty plik")
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail="Zdjęcie większe niż 25 MB")
        folder = app.state.queue.photo_dir / "parts"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        name = f"box{box_id}-{stamp}{ALLOWED_IMAGE_TYPES[media_type]}"
        (folder / name).write_bytes(data)
        url = f"{settings.public_base_url}/api/warsztat/photo/{name}"
        try:
            await edit.add_box_photo(
                app.state.store, box_id, url, f"Zdjęcie pudełka ({stamp[:8]})"
            )
        except StoreError as exc:
            status = 404 if exc.status == 404 else 502
            raise HTTPException(
                status_code=status, detail=f"Magazyn odrzucił zapis: {exc}"
            ) from exc
        boxes = build_boxes(
            await app.state.store.list_locations(), settings.public_base_url
        )
        return {"boxes": boxes}

    @app.get("/api/warsztat/photo/{name}", tags=["warsztat"])
    async def warsztat_photo(name: str, w: int | None = None) -> Response:
        if "/" in name or ".." in name:
            raise HTTPException(status_code=400, detail="Zła nazwa pliku")
        path = app.state.queue.photo_dir / "parts" / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Nie ma takiego zdjęcia")
        if w is None:
            return FileResponse(path)
        if w not in PHOTO_EDGES:
            raise HTTPException(status_code=400, detail=f"w={w} — niedozwolony rozmiar")
        cached = app.state.queue.photo_dir.parent / "thumbs" / f"part-{name}-{w}.jpg"
        if not cached.is_file():
            fragment = prepare_for_agent(path, max_edge=w)
            cached.parent.mkdir(parents=True, exist_ok=True)
            partial = cached.with_suffix(".tmp")
            partial.write_bytes(fragment.data)
            partial.replace(cached)
        return FileResponse(
            cached,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.post(
        "/api/warsztat/parts/{part_id}/photos/{attachment_id}/main", tags=["warsztat"]
    )
    async def warsztat_main_photo(part_id: int, attachment_id: int) -> dict[str, Any]:
        return await run_edit(
            part_id, edit.set_main_photo(app.state.store, part_id, attachment_id)
        )

    @app.delete(
        "/api/warsztat/parts/{part_id}/photos/{attachment_id}", tags=["warsztat"]
    )
    async def warsztat_remove_photo(part_id: int, attachment_id: int) -> dict[str, Any]:
        return await run_edit(
            part_id, edit.remove_photo(app.state.store, part_id, attachment_id)
        )

    @app.post("/api/warsztat/parts/{part_id}/delete", tags=["warsztat"])
    async def warsztat_delete(part_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Nieodwracalne — wymaga przepisania nazwy części."""
        try:
            await edit.delete_part(
                app.state.store, part_id, str(body.get("confirm") or "")
            )
        except edit.EditError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"deleted": part_id}

    @app.post("/api/warsztat/parts/{part_id}/merge", tags=["warsztat"])
    async def warsztat_merge(part_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """This part is the same thing as `{"into": <part id>}`: its stock,
        photos, units and shop links go there and this part goes away. One
        operation in the history; the answer is the fresh card of the part
        that stays, with `batch` for "Undo"."""
        try:
            into = int(body.get("into"))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Podaj część docelową (`into`).") from exc
        try:
            moved = await edit.merge_parts(app.state.store, part_id, into)
        except (edit.EditError, StoreRefused) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        from .store.action import current_batch

        logger.info("Scalono część #%s z #%s (%s)", part_id, into, moved)
        return {
            **(await fresh_card(into)),
            "batch": current_batch(),
            "merged": part_id,
            "moved": moved,
        }

    @app.get("/api/warsztat/boxes/next", tags=["warsztat"])
    async def warsztat_next_box(parent: int | None = None) -> dict[str, Any]:
        """Podpowiedź nazwy i kodu dla nowego pudełka."""
        locations = await app.state.store.list_locations()
        try:
            name, code = edit.next_box_name(
                locations, parent, await edit.box_levels(app.state.store)
            )
        except edit.EditError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"name": name, "code": code}

    @app.post("/api/warsztat/boxes", tags=["warsztat"])
    async def warsztat_create_box(body: dict[str, Any]) -> dict[str, Any]:
        """Nowe pudełko — zakłada je człowiek przy regale (ADR-022)."""
        parent = body.get("parent")
        try:
            created = await edit.create_box(
                app.state.store,
                None if parent is None else int(parent),
                str(body.get("name") or ""),
            )
        except edit.EditError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        boxes = build_boxes(
            await app.state.store.list_locations(), settings.public_base_url
        )
        return {"created": created.id, "boxes": boxes}

    @app.post("/api/hub/boxes/layout", tags=["warsztat"])
    async def hub_box_layout(body: dict[str, Any]) -> dict[str, Any]:
        """The box creator (ADR-037): a new box (`parent`, `name`) or a new
        shape for a box (`box`): `rows`, `cols`, `cells` (merged rectangles).
        Returns the box id, `{number: compartment id}` and all boxes."""
        from . import box_layout

        store = app.state.store
        occupied = {
            entry.location.id
            for part in await store.list_parts()
            for entry in part.stock
            if entry.location and entry.location.id is not None
        }
        parent = body.get("parent")
        try:
            box, numbers = await box_layout.apply(
                store,
                box_id=None if body.get("box") is None else int(body["box"]),
                parent_id=None if parent in (None, "") else int(parent),
                name=str(body.get("name") or ""),
                rows=body.get("rows"),
                cols=body.get("cols"),
                cells=body.get("cells"),
                occupied=occupied,
            )
        except box_layout.LayoutError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        boxes = build_boxes(await store.list_locations(), settings.public_base_url)
        return {"box": box.id, "compartments": numbers, "boxes": boxes}

    @app.post("/api/warsztat/boxes/{box_id}/parent", tags=["warsztat"])
    async def warsztat_box_parent(box_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Włóż pudełko do innego (torebka T do kartonu K); `parent: null` = na wierzch.
        Kod pudełka idzie za ścieżką, więc torebka staje się „K01/T03”."""
        parent = body.get("parent")
        locations = {loc.id: loc for loc in await app.state.store.list_locations()}
        box = locations.get(box_id)
        if box is None:
            raise HTTPException(status_code=404, detail="Nie ma takiego pudełka.")
        from .recovery import ROOT as RECOVERY_ROOT

        if box.path and box.path[0] == RECOVERY_ROOT:
            raise HTTPException(status_code=409, detail="Pudełek odzysku się nie przenosi.")
        try:
            await app.state.store.set_location_parent(box_id, None if parent in (None, "") else int(parent))
        except StoreRefused as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(status_code=502, detail=f"Magazyn: {exc}") from exc
        boxes = build_boxes(
            await app.state.store.list_locations(), settings.public_base_url
        )
        from .store.action import current_batch

        return {"boxes": boxes, "batch": current_batch()}

    @app.post("/api/warsztat/boxes/{box_id}/full", tags=["warsztat"])
    async def warsztat_box_full(box_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """„Pudełko pełne” (ADR-038 pt 11): asystent nie planuje tam nic nowego."""
        try:
            await app.state.store.set_location_full(box_id, bool(body.get("full")))
        except StoreError as exc:
            raise HTTPException(status_code=502, detail=f"Magazyn: {exc}") from exc
        boxes = build_boxes(
            await app.state.store.list_locations(), settings.public_base_url
        )
        return {"boxes": boxes}

    @app.post("/api/warsztat/boxes/{box_id}/name", tags=["warsztat"])
    async def warsztat_rename_box(box_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Zmiana nazwy pudełka (np. „EEPROM” → „Pamięci”)."""
        try:
            await edit.rename_box(app.state.store, box_id, str(body.get("name") or ""))
        except edit.EditError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StoreError as exc:
            raise HTTPException(status_code=502, detail=f"Magazyn: {exc}") from exc
        boxes = build_boxes(
            await app.state.store.list_locations(), settings.public_base_url
        )
        return {"renamed": box_id, "boxes": boxes}

    @app.get("/api/warsztat/media", tags=["warsztat"])
    async def warsztat_media(path: str) -> Response:
        """Plik trzymany w Part-DB (`/media/…`) — bez tokenu po stronie telefonu."""
        try:
            data, media_type = await app.state.store.read_file(path)
        except StoreError as exc:
            status = 404 if exc.status == 404 else 400
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        return Response(
            content=data,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    # --- PWA ----------------------------------------------------------------
    #
    # Strona startowa to Warsztat (ADR-022, etap 4), a intake jest jego
    # zakładką „Dodaj” pod `/dodaj`. Pliki intake'u zostają w korzeniu
    # `pwa/` — service worker, manifest i cel udostępniania muszą leżeć
    # w zasięgu `/`, a przenosiny złamałyby zainstalowane aplikacje.
    no_cache = {"Cache-Control": "no-cache"}

    @app.get("/", include_in_schema=False)
    async def home(request: Request) -> Response:
        return static_file(request, PWA_DIR / "warsztat" / "index.html", NO_CACHE)

    @app.get("/dodaj", include_in_schema=False)
    async def add_page() -> RedirectResponse:
        # „Dodaj” jest zakładką Warsztatu (projekt v2). Stary ekran intake'u
        # zostaje pod /index.html na wypadek, gdyby nowy czegoś nie umiał.
        return RedirectResponse("/#dodaj", status_code=302)

    # Which tree answers at /hub/ is `settings.hub_frontend` (HUB_FRONTEND, read at request
    # time): `old` = the frozen pwa/hub, `new` = pwa/hub2.
    # `/hub-stary/` is the frozen tree under its own address (new mode only), `/hub2/` is
    # hub2 under its old address (old mode only; in new mode it redirects to /hub/).
    def frontend_is_new() -> bool:
        return getattr(settings, "hub_frontend", "old") == "new"

    # hub2's files under `prefix` (/hub2/ or /hub/). Caching (docs/pamiec-podreczna-hub2.md):
    # an address that names the version the server serves now
    # (`<prefix>v<N>/core.js`, `<prefix>hub.js?v=<N>`) never changes its bytes, so it
    # is cached for good; an address naming any other version gets 404, never
    # the current bytes (an old page must not run a mix of old and new modules);
    # everything else (the page itself, translations, fonts) is "no-cache" with
    # a content ETag, so a deploy shows on the next load and costs a 304 otherwise.
    def serve_hub2(request: Request, name: str, prefix: str) -> Response:
        root = PWA_DIR / "hub2"

        def answer(rel: str, cache_control: str) -> Response:
            path = _inside(root, rel)
            if prefix == "/hub/" and rel in HUB2_REWRITTEN_FILES:
                return rewritten_file(request, path, cache_control, hub2_as_hub)
            return static_file(request, path, cache_control)

        if name == "":
            return answer("index.html", NO_CACHE)
        current = hub2_version()
        versioned = re.fullmatch(r"v(\d+)/(.+)", name)
        if versioned:
            if versioned.group(1) != current:
                raise HTTPException(status_code=404, detail="Not this version.", headers=NO_STORE)
            return answer(versioned.group(2), IMMUTABLE)
        _inside(root, name)
        asked = request.query_params.get("v")
        # sw.js?v=N is how the page names its worker's version; the browser
        # re-fetches it to look for updates, so it is never pinned.
        if asked is None or name == "sw.js":
            return answer(name, NO_CACHE)
        if asked != current:
            raise HTTPException(status_code=404, detail="Not this version.", headers=NO_STORE)
        return answer(name, IMMUTABLE)

    def serve_old_hub(request: Request, name: str, stary: bool) -> Response:
        # The screens are ES modules importing each other by plain names, so a
        # version in the address would not reach them; "no-cache" makes the
        # browser ask (cheap, with ETag -> 304) and a deploy shows on the next load.
        path = _inside(PWA_DIR / "hub", name or "index.html")
        rel = name or "index.html"
        if rel in HUB_I18N_EXTRA:
            return _i18n_with_extra(request, path, HUB_I18N_EXTRA[rel])
        if stary and path.suffix in OLD_REWRITTEN_SUFFIXES:
            return rewritten_file(request, path, NO_CACHE, old_hub_as_stary)
        return static_file(request, path, NO_CACHE)

    @app.get("/hub/", include_in_schema=False)
    async def hub_page(request: Request) -> Response:
        if frontend_is_new():
            return serve_hub2(request, "", "/hub/")
        return serve_old_hub(request, "", False)

    @app.get("/hub/{name:path}", include_in_schema=False)
    async def hub_file(name: str, request: Request) -> Response:
        if frontend_is_new():
            return serve_hub2(request, name, "/hub/")
        return serve_old_hub(request, name, False)

    @app.get("/hub", include_in_schema=False)
    async def hub_no_slash() -> RedirectResponse:
        return RedirectResponse("/hub/", status_code=301)

    @app.get("/hub-stary/", include_in_schema=False)
    async def hub_stary_page(request: Request) -> Response:
        if not frontend_is_new():
            raise HTTPException(status_code=404)
        return serve_old_hub(request, "", True)

    @app.get("/hub-stary/{name:path}", include_in_schema=False)
    async def hub_stary_file(name: str, request: Request) -> Response:
        if not frontend_is_new():
            raise HTTPException(status_code=404)
        return serve_old_hub(request, name, True)

    @app.get("/hub-stary", include_in_schema=False)
    async def hub_stary_no_slash() -> RedirectResponse:
        return RedirectResponse("/hub-stary/", status_code=301)

    def hub2_moved(request: Request, name: str) -> RedirectResponse:
        # 302, never 301: a cached 301 would outlive a rollback of the flag.
        query = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse(f"/hub/{name}{query}", status_code=302)

    @app.get("/hub2/", include_in_schema=False)
    async def hub2_page(request: Request) -> Response:
        if frontend_is_new():
            return hub2_moved(request, "")
        return serve_hub2(request, "", "/hub2/")

    @app.get("/hub2/{name:path}", include_in_schema=False)
    async def hub2_file(name: str, request: Request) -> Response:
        if frontend_is_new():
            return hub2_moved(request, name)
        return serve_hub2(request, name, "/hub2/")

    @app.get("/hub2", include_in_schema=False)
    async def hub2_no_slash(request: Request) -> Response:
        if frontend_is_new():
            return hub2_moved(request, "")
        return RedirectResponse("/hub2/", status_code=301)

    # /hub2-shots/: the old-vs-new screenshot pairs (scripts/shots_hub2.sh)
    # as a static page. The files are generated outside the app and pushed to
    # `<data dir>/hub2-shots/`; the data dir is the folder that holds hub.db
    # (no new setting: it is the one place the container already persists).
    # Nothing is written here. The directory is not part of the app backup.
    def _shots_root() -> Path:
        return (settings.hub_db_path.parent / "hub2-shots").resolve()

    def _shots_file(name: str) -> FileResponse:
        root = _shots_root()
        path = (root / name).resolve()
        if root not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="No screenshot pairs generated yet.")
        return FileResponse(path, headers=no_cache)

    @app.get("/hub2-shots/", include_in_schema=False)
    async def hub2_shots_page() -> FileResponse:
        return _shots_file("index.html")

    @app.get("/hub2-shots/{name:path}", include_in_schema=False)
    async def hub2_shots_file(name: str) -> FileResponse:
        return _shots_file(name)

    @app.get("/hub2-shots", include_in_schema=False)
    async def hub2_shots_no_slash() -> RedirectResponse:
        return RedirectResponse("/hub2-shots/", status_code=301)

    @app.get("/warsztat/", include_in_schema=False)
    async def old_warsztat_address() -> RedirectResponse:
        # Adres z etapu 1 mógł trafić do zakładek w telefonie.
        return RedirectResponse("/", status_code=301)

    # Statyczne pliki na końcu, żeby nie przykryły tras API.
    if PWA_DIR.is_dir():
        app.mount("/", StaticFiles(directory=PWA_DIR, html=True), name="pwa")
    else:  # pragma: no cover — tylko przy niekompletnym obrazie
        logger.warning("Brak katalogu PWA (%s) — serwuję samo API", PWA_DIR)

    return app


app_factory = create_app
