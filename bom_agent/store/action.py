"""One person's action = one operation in the history.

Approving a proposal writes a part, a photo, a stock entry and a rating — four
transactions. Undoing only the last of them would leave a part without stock,
which helps nobody. While an action is open, every write of the store joins
the same history batch, so "Undo" takes the whole action back.

The web app opens an action per write request; the agent's tools may do the
same per tool call. Without an open action each transaction is its own batch.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_current: ContextVar[str | None] = ContextVar("hub_action", default=None)
_reason: ContextVar[str] = ContextVar("hub_action_reason", default="")


def current_batch() -> str:
    """The batch of the open action, or a fresh one for a lone write."""
    return _current.get() or uuid.uuid4().hex[:12]


def current_reason() -> str:
    """The reason of the open action ("" = none): a write without its own reason takes it."""
    return _reason.get()


@contextmanager
def one_action(reason: str = "") -> Iterator[str]:
    """Group every write inside into one history batch. `reason` is the batch's reason in the
    History for every write that has none of its own (e.g. "proposal of an external agent")."""
    batch = uuid.uuid4().hex[:12]
    token = _current.set(batch)
    reason_token = _reason.set(reason)
    try:
        yield batch
    finally:
        _reason.reset(reason_token)
        _current.reset(token)
