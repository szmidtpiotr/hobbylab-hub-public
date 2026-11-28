"""Ustawienia aplikacji zmieniane z Warsztatu (np. kolejność źródeł cen).

Mały plik JSON obok bazy kolejki (`/data/settings.json`): czyta go i usługa
WWW, i serwer MCP uruchamiany w tym samym kontenerze. To nie są dane o
częściach (ADR-004) — tylko preferencje Piotra.
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Domyślnie: TME (ceny w zł brutto, polski dystrybutor), potem LCSC.
DEFAULT_PRICE_SOURCES = ["tme", "lcsc"]


def _path() -> Path:
    base = os.environ.get("BOM_DB_PATH") or "/data/bom.db"
    return Path(base).parent / "settings.json"


def load() -> dict[str, Any]:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(data: dict[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# Pudełka odzysku (ADR-027): numer pudełka i liczba jego przegródek. Bez tego
# podpowiedź liczyłaby P1-25, P1-26… w nieskończoność, choć pudełko ma 24 miejsca.
DEFAULT_RECOVERY_BOXES = [{"box": 1, "slots": 24}]


def recovery_boxes() -> list[dict[str, int]]:
    boxes = load().get("recovery_boxes")
    if not isinstance(boxes, list) or not boxes:
        return [dict(b) for b in DEFAULT_RECOVERY_BOXES]
    return [{"box": int(b["box"]), "slots": int(b["slots"])} for b in boxes]


def set_recovery_boxes(boxes: list[dict[str, Any]]) -> list[dict[str, int]]:
    clean: dict[int, int] = {}
    for b in boxes:
        box, slots = int(b["box"]), int(b["slots"])
        if box < 1 or not 1 <= slots <= 999:
            raise ValueError("Pudełko od 1, przegródek od 1 do 999")
        clean[box] = slots
    if not clean:
        raise ValueError("Musi zostać co najmniej jedno pudełko odzysku")
    data = load()
    data["recovery_boxes"] = [{"box": k, "slots": v} for k, v in sorted(clean.items())]
    save(data)
    return data["recovery_boxes"]


def price_sources() -> list[str]:
    order = load().get("price_sources")
    return (
        [str(x) for x in order]
        if isinstance(order, list)
        else list(DEFAULT_PRICE_SOURCES)
    )


def set_price_sources(order: list[str]) -> list[str]:
    clean = [str(x).strip() for x in order if str(x).strip()]
    data = load()
    data["price_sources"] = list(dict.fromkeys(clean))
    save(data)
    return data["price_sources"]


# --- Dostawcy (etap 4): klucze API ustawia użytkownik w aplikacji ------------
#
# Wymaganie Piotra (2026-11-16): klucze wpisuje się w menu aplikacji, nie w
# plikach na serwerze. `.env` (TME_TOKEN, TME_SECRET, MOUSER_API_KEY) daje tylko
# wartość startową, dopóki użytkownik nie wpisze własnej.

SUPPLIERS: dict[str, dict[str, Any]] = {
    "tme": {
        "name": "TME",
        "fields": ["token", "secret"],
        "needs_key": True,
        "env": {"token": "TME_TOKEN", "secret": "TME_SECRET"},
        "where": "https://developers.tme.eu — „Moje aplikacje”, token i sekret aplikacji",
    },
    "lcsc": {
        "name": "LCSC",
        "fields": [],
        "needs_key": False,
        "env": {},
        "where": "bez klucza — publiczne zapytania strony lcsc.com (nieoficjalne)",
    },
    "mouser": {
        "name": "Mouser",
        "fields": ["api_key"],
        "needs_key": True,
        "env": {"api_key": "MOUSER_API_KEY"},
        "where": "https://www.mouser.pl/api-hub/ — Search API, klucz przychodzi mailem",
    },
}


def supplier_config(env: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """Klucze i włączenie każdego dostawcy: najpierw to, co wpisano w aplikacji,
    potem wartość startowa z `.env`."""
    env = dict(os.environ if env is None else env)
    saved = load().get("suppliers") or {}
    out = {}
    for key, spec in SUPPLIERS.items():
        mine = saved.get(key) or {}
        values = {
            field: (
                mine.get(field) or env.get(spec["env"].get(field, ""), "") or ""
            ).strip()
            for field in spec["fields"]
        }
        enabled = mine.get("enabled", True)
        configured = all(values.values()) if spec["fields"] else True
        out[key] = {**values, "enabled": bool(enabled), "configured": configured}
    return out


def supplier_capabilities() -> dict[str, dict[str, Any]]:
    """Co daje każdy dostawca (ceny, stan, datasheet, parametry, zdjęcie) i czy
    działa nieoficjalnie — zadeklarowane w kliencie dostawcy, nie tutaj."""
    from . import lcsc_client, mouser_client, tme_client

    return {
        "tme": {"gives": list(tme_client.CAPABILITIES), "unofficial": False},
        "lcsc": {
            "gives": list(lcsc_client.CAPABILITIES),
            "unofficial": bool(getattr(lcsc_client, "UNOFFICIAL", False)),
        },
        "mouser": {"gives": list(mouser_client.CAPABILITIES), "unofficial": False},
    }


def suppliers_view(env: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Dla ekranu ustawień: klucz nigdy nie wychodzi w całości — tylko 4 ostatnie znaki."""
    config = supplier_config(env)
    caps = supplier_capabilities()
    return [
        {
            "key": key,
            "name": spec["name"],
            "needs_key": spec["needs_key"],
            "where": spec["where"],
            "enabled": config[key]["enabled"],
            "configured": config[key]["configured"],
            **caps.get(key, {"gives": [], "unofficial": False}),
            "fields": {
                field: ("…" + config[key][field][-4:]) if config[key][field] else ""
                for field in spec["fields"]
            },
        }
        for key, spec in SUPPLIERS.items()
    ]


def set_supplier(key: str, values: dict[str, Any]) -> None:
    """Zapisz klucze / włączenie dostawcy. Pusty tekst usuwa klucz."""
    if key not in SUPPLIERS:
        raise ValueError(f"Nieznany dostawca {key!r}")
    data = load()
    suppliers = data.setdefault("suppliers", {})
    mine = suppliers.setdefault(key, {})
    for field in SUPPLIERS[key]["fields"]:
        if field in values:
            text = str(values[field] or "").strip()
            if text:
                mine[field] = text
            else:
                mine.pop(field, None)
    if "enabled" in values:
        mine["enabled"] = bool(values["enabled"])
    save(data)


# --- Bench modules (stage 7) -------------------------------------------------
#
# The camera (Kadr) and the IC tester are small programs on the bench PC. The
# address and the key are set in the app; `.env` (KADR_URL, TESTER_URL,
# TESTER_TOKEN) gives only the starting values, like for the suppliers.

MODULES: dict[str, dict[str, Any]] = {
    "camera": {"fields": ["url"], "env": {"url": "KADR_URL"}},
    "tester": {"fields": ["url", "token"], "env": {"url": "TESTER_URL", "token": "TESTER_TOKEN"}},
}


def module_config(env: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    env = dict(os.environ if env is None else env)
    saved = load().get("modules") or {}
    out = {}
    for key, spec in MODULES.items():
        mine = saved.get(key) or {}
        values = {
            field: str(
                mine[field] if field in mine else env.get(spec["env"][field], "")
            ).strip()
            for field in spec["fields"]
        }
        values["url"] = values["url"].rstrip("/")
        enabled = bool(mine.get("enabled", True))
        seen = mine.get("seen") or {}
        out[key] = {
            **values,
            "enabled": enabled,
            "configured": bool(values["url"]) and enabled,
            "name": seen.get("name", ""),
            "version": seen.get("version", ""),
            "last_seen": seen.get("last_seen", ""),
        }
    return out


def pairing_key() -> str:
    """The key a bench module shows when it announces itself to the hub.
    Made on first use; shown in Settings so the person can copy it to the
    module's config."""
    data = load()
    key = str(data.get("module_pairing_key") or "")
    if not key:
        key = secrets.token_urlsafe(24)
        data["module_pairing_key"] = key
        save(data)
    return key


def record_announce(key: str, info: dict[str, Any]) -> dict[str, Any]:
    """A module said "I am here, at this address": remember where and when.
    The address it gives wins over the one typed in Settings — it knows
    better where it listens."""
    if key not in MODULES:
        raise ValueError(f"Nieznany moduł {key!r}")
    url = str(info.get("url") or "").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ValueError("Moduł musi podać swój adres (http://…)")
    data = load()
    mine = data.setdefault("modules", {}).setdefault(key, {})
    mine["url"] = url
    token = str(info.get("token") or "").strip()
    if token and "token" in MODULES[key]["fields"]:
        mine["token"] = token
    mine["seen"] = {
        "name": str(info.get("name") or "")[:80],
        "version": str(info.get("version") or "")[:40],
        "last_seen": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    save(data)
    return mine["seen"]


def modules_view(env: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """For the settings screen: the token only by its last 4 characters."""
    out = []
    for key, conf in module_config(env).items():
        item = {k: v for k, v in conf.items() if k != "token"}
        if "token" in conf:
            item["token"] = ("…" + conf["token"][-4:]) if conf["token"] else ""
        out.append({"key": key, **item})
    return out


def set_module(key: str, values: dict[str, Any]) -> None:
    """Save a module's address / key / on-off. An empty address switches the
    module off for good (it does not fall back to `.env`)."""
    if key not in MODULES:
        raise ValueError(f"Nieznany moduł {key!r}")
    data = load()
    mine = data.setdefault("modules", {}).setdefault(key, {})
    if "url" in values:
        url = str(values["url"] or "").strip().rstrip("/")
        if url and not url.startswith(("http://", "https://")):
            raise ValueError("Adres musi zaczynać się od http:// albo https://")
        mine["url"] = url
    if "token" in values and "token" in MODULES[key]["fields"]:
        text = str(values["token"] or "").strip()
        if text:
            mine["token"] = text
    if "enabled" in values:
        mine["enabled"] = bool(values["enabled"])
    save(data)


# --- Instrukcje dla asystenta (etap 5) ---------------------------------------
#
# Trzy warstwy (ADR-029 pkt 6): reguły pilnowane przez narzędzia serwera,
# instrukcje bazowe wydawane z wersją (`instructions/base.md`, tych się nie
# edytuje) i warstwa użytkownika doklejana na wierzch — tutaj, edytowana
# w ustawieniach aplikacji, więc aktualizacja bazowych jej nie nadpisze.

MAX_USER_INSTRUCTIONS = 20000


def user_instructions() -> str:
    return str(load().get("agent_instructions") or "")


def set_user_instructions(text: str) -> str:
    text = (text or "").strip()
    if len(text) > MAX_USER_INSTRUCTIONS:
        raise ValueError(f"Najwyżej {MAX_USER_INSTRUCTIONS} znaków")
    data = load()
    data["agent_instructions"] = text
    save(data)
    return text


# --- GitHub (stage 11, ADR-032 pt 7) -------------------------------------------
#
# The user's own GitHub key (a fine-grained token with "Contents: read and
# write" on the project repositories). Typed in Settings like the supplier
# keys; `.env` GITHUB_TOKEN only gives the starting value. Never shown whole.


def github_token(env: dict[str, str] | None = None) -> str:
    env = dict(os.environ if env is None else env)
    saved = (load().get("github") or {}).get("token") or ""
    return str(saved or env.get("GITHUB_TOKEN", "") or "").strip()


def github_view(env: dict[str, str] | None = None) -> dict[str, Any]:
    token = github_token(env)
    return {"configured": bool(token), "token": ("…" + token[-4:]) if token else ""}


def set_github_token(token: str) -> None:
    """Save the key; an empty text removes it."""
    data = load()
    mine = data.setdefault("github", {})
    text = str(token or "").strip()
    if text:
        mine["token"] = text
    else:
        mine.pop("token", None)
    save(data)
