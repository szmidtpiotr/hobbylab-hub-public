"""Klient Kadru — usługi kamer stanowiska na osobnym komputerze przy stanowisku (ADR-025).

Trzeci — obok `partdb_client.py` i `tester_client.py` — moduł, któremu wolno
mówić HTTP. Kadr (repozytorium electronics-DIY, `bench-cam/`) trzyma kamery
USB przy stole: Insta360 nad matą i mikroskop. Telefon nie może pytać go sam,
z tego samego powodu co testera: Warsztat idzie przez HTTPS, Kadr przez
zwykłe HTTP w LAN. Pytamy więc stąd i oddajemy obraz telefonowi.

Kadr ma naraz otwartą jedną kamerę. Zdjęcie z innej niż bieżąca przełącza ją
na chwilę i po zdjęciu wraca do poprzedniej, żeby nie zmienić Piotrowi widoku
w oknie Kadru.
"""

from __future__ import annotations

from typing import Any

import httpx

JsonDict = dict[str, Any]


class KadrError(RuntimeError):
    """Kadr nieskonfigurowany, nieosiągalny albo nie dał obrazu."""


class KadrClient:
    def __init__(self, base_url: str, timeout: float = 25.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    async def _call(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        if not self.configured:
            raise KadrError("Kadr nie jest skonfigurowany (KADR_URL)")
        try:
            async with httpx.AsyncClient(timeout=timeout or self.timeout) as client:
                response = await client.request(
                    method, f"{self.base_url}{path}", params=params
                )
        except httpx.HTTPError as exc:
            raise KadrError(f"Kadr nie odpowiada ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("error") or response.text
            except ValueError:
                detail = response.text
            raise KadrError(f"Kadr: {response.status_code} {detail}"[:300])
        return response

    async def cameras(self) -> JsonDict:
        """`{"active": "stol", "cameras": [{"id", "name", "connected"}]}`."""
        data = (await self._call("GET", "/cameras", timeout=5.0)).json()
        return {
            "active": data.get("active"),
            "cameras": [
                {
                    "id": cam.get("id"),
                    "name": cam.get("name") or cam.get("id"),
                    "connected": bool(cam.get("connected")),
                }
                for cam in data.get("cameras") or []
                if cam.get("id")
            ],
        }

    async def recovery_boards(self, timeout: float = 4.0) -> list[JsonDict]:
        """Boards in recovery with their candidate counts (proposed, questions,
        stored, skipped) — the "on the board" tile of the Recovery screen."""
        response = await self._call("GET", "/recovery", timeout=timeout)
        data = response.json()
        return data if isinstance(data, list) else []

    async def thumb(self, camera: str) -> bytes:
        response = await self._call("GET", f"/cameras/{camera}/thumb.jpg", timeout=5.0)
        return response.content

    async def open(self, camera: str) -> str | None:
        """Przełącz Kadr na kamerę do podglądu. Zwraca poprzednią — do `close`."""
        listing = await self.cameras()
        known = {cam["id"]: cam for cam in listing["cameras"]}
        if camera not in known:
            raise KadrError(f"Kadr nie zna kamery {camera!r}")
        if not known[camera]["connected"]:
            raise KadrError(f"{known[camera]['name']}: kamera nie jest podłączona")
        previous = listing["active"]
        if previous != camera:
            await self._call("POST", "/camera", params={"name": camera})
        return previous

    async def close(self, previous: str | None) -> None:
        """Wróć do kamery sprzed podglądu, żeby okno Kadru zostało jak było."""
        if not previous:
            return
        listing = await self.cameras()
        if listing["active"] != previous:
            await self._call("POST", "/camera", params={"name": previous})

    async def frame(self, scale: float = 0.5) -> bytes:
        """Klatka podglądu: bieżąca kamera, bez siatki, zmniejszona."""
        response = await self._call(
            "GET", "/snapshot.jpg", params={"grid": 0, "scale": scale}, timeout=10.0
        )
        return response.content

    async def shot(self, camera: str) -> bytes:
        """Pełne zdjęcie bez siatki i znaczników, z wybranej kamery."""
        listing = await self.cameras()
        known = {cam["id"]: cam for cam in listing["cameras"]}
        if camera not in known:
            raise KadrError(f"Kadr nie zna kamery {camera!r}")
        if not known[camera]["connected"]:
            raise KadrError(f"{known[camera]['name']}: kamera nie jest podłączona")
        previous = listing["active"]
        if previous != camera:
            await self._call("POST", "/camera", params={"name": camera})
        try:
            # settle: klatka zrobiona po przełączeniu, a nie ostatnia sprzed.
            response = await self._call(
                "GET",
                "/snapshot.jpg",
                params={
                    "grid": 0,
                    "scale": 1,
                    "settle": 2 if previous != camera else 0,
                },
            )
        finally:
            if previous and previous != camera:
                try:
                    await self._call("POST", "/camera", params={"name": previous})
                except KadrError:
                    pass  # zdjęcie jest; powrót kamery to wygoda, nie warunek
        return response.content
