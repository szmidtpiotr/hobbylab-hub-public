"""Errors raised by any store implementation.

Callers catch these, never the errors of a particular backend. The Part-DB
client's errors subclass them, so code moved onto the store interface keeps
working while the client is still underneath.
"""

from __future__ import annotations


class StoreError(RuntimeError):
    """The inventory could not be read or written."""

    def __init__(self, message: str, *, status: int | None = None, detail: str = ""):
        super().__init__(message)
        # HTTP-like status when the backend reports one (404 = no such thing).
        self.status = status
        self.detail = detail


class StoreNotFound(StoreError):
    """The requested part, box or file does not exist."""


class StoreRefused(StoreError):
    """The store will not make this change; the message says why in words
    a person can act on (e.g. "this link is already on the part")."""
