"""Downloading files from the internet (shop photos, datasheets) — stage 3.

The fourth module allowed to talk HTTP (next to partdb_client, tester_client
and kadr_client): our store downloads a file a supplier or shop points to, so
the part keeps it after the shop rebuilds its addresses.
"""

from __future__ import annotations

from pathlib import Path

import httpx

MAX_BYTES = 25 * 1024 * 1024
TIMEOUT = 30.0


class DownloadError(RuntimeError):
    """The file could not be downloaded; the message says why."""


async def download(url: str) -> tuple[bytes, str]:
    """(bytes, content type) of `url`; refuses non-http(s) and files over 25 MB."""
    if not url.startswith(("http://", "https://")):
        raise DownloadError(f"to nie jest adres http(s): {url!r}")
    # The address may come from a web page the assistant read: public hosts only.
    await _refuse_private(url)
    headers = {"User-Agent": "HobbyLab-Hub/1.0 (+files)"}
    try:
        async with httpx.AsyncClient(
            timeout=TIMEOUT, follow_redirects=True, headers=headers
        ) as client:
            async with client.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise DownloadError(f"serwer odpowiedział {response.status_code}")
                chunks, size = [], 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise DownloadError("plik większy niż 25 MB")
                    chunks.append(chunk)
                kind = response.headers.get("content-type", "").split(";")[0].strip()
                return b"".join(chunks), kind
    except httpx.HTTPError as exc:
        raise DownloadError(str(exc) or exc.__class__.__name__) from exc


# KiCad's library archives (ADR-034) are about 12 MB each today; the cap leaves
# room for growth and still stops a wrong address from filling the disk.
ARCHIVE_MAX_BYTES = 400 * 1024 * 1024


async def download_to_file(url: str, path: Path, max_bytes: int = ARCHIVE_MAX_BYTES) -> int:
    """Stream `url` into `path` (a large archive does not go through memory);
    returns the number of bytes written."""
    if not url.startswith("https://"):
        raise DownloadError(f"to nie jest adres https: {url!r}")
    headers = {"User-Agent": "HobbyLab-Hub/1.0 (+kicad-libraries)"}
    size = 0
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, read=120.0), follow_redirects=True, headers=headers
        ) as client:
            async with client.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise DownloadError(f"serwer odpowiedział {response.status_code}")
                with path.open("wb") as sink:
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise DownloadError(f"plik większy niż {max_bytes // (1024 * 1024)} MB")
                        sink.write(chunk)
    except httpx.HTTPError as exc:
        raise DownloadError(str(exc) or exc.__class__.__name__) from exc
    return size


# --- product pages (the review assistant reads the link a person gave) -------------

PAGE_MAX_BYTES = 4 * 1024 * 1024
# Shops answer 403 to an unknown client name far more often than to a browser's.
PAGE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0 Safari/537.36 HobbyLab-Hub/1.0",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
    "Accept-Language": "pl,en;q=0.8",
}
MAX_REDIRECTS = 5


def absolute(base: str, href: str) -> str:
    """`href` from a page at `base` as a full address."""
    from urllib.parse import urljoin

    return urljoin(base, href.strip())


async def _refuse_private(url: str) -> None:
    """A page address comes from a note or from another page, so it must not
    reach into the home network: only public hosts are read."""
    import asyncio
    import ipaddress
    import socket
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise DownloadError(f"to nie jest adres http(s): {url!r}")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            parts.hostname, parts.port or 443, type=socket.SOCK_STREAM
        )
    except OSError as exc:
        raise DownloadError(f"nie znam adresu {parts.hostname!r}") from exc
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise DownloadError(f"{parts.hostname!r} to adres w sieci domowej — nie czytam")


async def fetch_page(url: str) -> tuple[str, str]:
    """(HTML, final address) of a public web page; refuses anything that is not
    HTML, is over 4 MB or sits in a private network (checked on every redirect)."""
    try:
        async with httpx.AsyncClient(
            timeout=TIMEOUT, follow_redirects=False, headers=PAGE_HEADERS
        ) as client:
            for _hop in range(MAX_REDIRECTS + 1):
                await _refuse_private(url)
                async with client.stream("GET", url) as response:
                    if response.is_redirect and response.headers.get("location"):
                        url = absolute(url, response.headers["location"])
                        continue
                    if response.status_code >= 400:
                        raise DownloadError(f"serwer odpowiedział {response.status_code}")
                    kind = response.headers.get("content-type", "").split(";")[0].strip()
                    if kind and "html" not in kind:
                        raise DownloadError(f"to nie jest strona, tylko plik {kind}")
                    chunks, size = [], 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > PAGE_MAX_BYTES:
                            raise DownloadError("strona większa niż 4 MB")
                        chunks.append(chunk)
                    encoding = response.charset_encoding or "utf-8"
                    return b"".join(chunks).decode(encoding, errors="replace"), url
            raise DownloadError("za dużo przekierowań")
    except httpx.HTTPError as exc:
        raise DownloadError(str(exc) or exc.__class__.__name__) from exc
