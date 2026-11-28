"""Klient ic-testera — pomiar elementu w podstawce (ADR-026).

Drugi — obok `partdb_client.py` — moduł, któremu wolno mówić HTTP. ic-tester to
nasz program na komputerze przy stanowisku (`TESTER_URL`, np.
`http://192.0.2.170:8098`): `GET /api/status` i `POST /api/component`, który
mierzy element w stykach 1–3 podstawki. Spoza tamtej maszyny każde zapytanie
wymaga nagłówka `Authorization: Bearer <TESTER_TOKEN>` (bez niego 401).

Usługa startuje na żądanie (gniazdo systemd), więc pierwsze zapytanie po
przerwie trwa ok. 2 s dłużej; sam pomiar — 2–3 s.

Telefon nie może zapytać testera sam: Warsztat idzie przez HTTPS, ic-tester przez
zwykłe HTTP w LAN (i z tokenem, którego telefon nie powinien znać). Pytamy
więc stąd i oddajemy wynik telefonowi.
"""

from __future__ import annotations

from typing import Any

import httpx

JsonDict = dict[str, Any]

# Kto pyta — ic-tester zapisuje to w historii pomiarów.
SOURCE_HEADER = {"X-IC-Source": "bom-agent"}


class TesterError(RuntimeError):
    """Tester nieskonfigurowany, nieosiągalny albo odmówił pomiaru."""


class TesterClient:
    def __init__(self, base_url: str, token: str = "", timeout: float = 25.0):
        self.base_url = base_url.rstrip("/")
        self._token = token
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    def _headers(self) -> dict[str, str]:
        headers = dict(SOURCE_HEADER)
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def _call(self, method: str, path: str, *, timeout: float) -> JsonDict:
        if not self.configured:
            raise TesterError("Tester nie jest skonfigurowany (TESTER_URL)")
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.request(
                    method, f"{self.base_url}{path}", headers=self._headers()
                )
        except httpx.HTTPError as exc:
            raise TesterError(
                f"ic-tester nie odpowiada ({type(exc).__name__})"
            ) from exc
        if response.status_code == 401:
            raise TesterError("ic-tester odrzucił token (TESTER_TOKEN)")
        try:
            data = response.json()
        except ValueError as exc:
            raise TesterError(
                "ic-tester zwrócił coś, co nie jest JSON-em "
                f"(HTTP {response.status_code})"
            ) from exc
        if response.status_code >= 400:
            detail = (
                data.get("detail") or data.get("error")
                if isinstance(data, dict)
                else None
            )
            raise TesterError(str(detail or f"HTTP {response.status_code}"))
        if not isinstance(data, dict):
            raise TesterError("ic-tester zwrócił nieoczekiwaną odpowiedź")
        return data

    async def status(self) -> JsonDict:
        """Wersja programu i stan Arduino Mega. Z zapasem na start usługi."""
        return await self._call("GET", "/api/status", timeout=min(self.timeout, 10.0))

    async def measure(self) -> JsonDict:
        """Zmierz element w stykach 1–3. Oddaje surowy wynik ic-testera,
        także `part=none` (`ok=false`) — „nic nie ma” to wynik, nie awaria."""
        # identify_ic=1: gdy w podstawce jest układ scalony, ic-tester od razu go rozpoznaje
        # (rozmiar „auto”, z histerezą) — to trwa do ~30 s, stąd dłuższy limit czasu.
        return await self._call("POST", "/api/component?lang=pl&identify_ic=1",
                                timeout=max(self.timeout, 90.0))
