"""Stage 5 of the hub2 rollout, P5.9 (frontend half, docs/wydajnosc-2026-11-26.md): the Add screen
polls less. Every 5 s it asks only `GET /api/hub/changes` and loads the lists (`/api/intake`,
`/api/proposals`, `/api/recovery/slots`, `/api/assistant`) when the stamp moved since the last full
load. A hidden tab asks nothing; coming back asks at once; a stamp that cannot be read means the old
behaviour (a full load every tick).

The test drives `liveTick` by hand (`ticker.auto = false` stops the 5 s timer) so nothing sleeps.
Real server from the fixtures, Chromium at 1440x900 and 390x844 (touch).
"""

from urllib.parse import urlparse

import pytest

from tests.test_hub2_stage3 import browser, server  # noqa: F401
from tests.test_hub2_stage3b_add import seeded  # noqa: F401
from tests.test_hub2_stage3b_lists import _call, _go, extra, ldesk, lphone  # noqa: F401
from tests.test_hub2_stage4_cards import _add_card, _item, made  # noqa: F401
from tests.test_hub2_stage4_photo import _bench

LISTS = ("/api/proposals", "/api/intake", "/api/recovery/slots", "/api/assistant")
STAMP = "/api/hub/changes"


@pytest.fixture(params=["desk", "phone"])
def pg(request):
    return request.getfixturevalue("ldesk" if request.param == "desk" else "lphone")


def _paths(seen):
    return [urlparse(u).path for m, u, _b in seen if m == "GET"]


def _lists(seen):
    return [p for p in _paths(seen) if p in LISTS]


def _stamps(seen):
    return [p for p in _paths(seen) if p == STAMP]


def _open(page):
    """The Add screen loaded, the 5 s timer stopped; returns the request list, emptied."""
    seen = _bench(page, module=False)
    _go(page, "#/add")
    page.wait_for_function("async () => (await import('/hub2/add.js')).add.loaded")
    page.evaluate("async () => { (await import('/hub2/add.js')).ticker.auto = false; }")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    seen.clear()
    return seen


def _tick(page, times=1):
    for _ in range(times):
        page.evaluate("async () => { await (await import('/hub2/add.js')).liveTick(); }")
        page.wait_for_timeout(50)


def test_stage5_polling_nothing_changes_means_stamp_requests_only(pg, server):
    seen = _open(pg)
    _tick(pg, 6)
    assert len(_stamps(seen)) == 6  # one per tick ...
    assert _lists(seen) == []  # ... and no list at all


def test_stage5_polling_a_change_from_outside_reloads_the_lists_once(pg, server, made):
    seen = _open(pg)
    _tick(pg, 2)
    assert _lists(seen) == []
    made["n"] += 1
    iid = _item(server, f"Poll {pg.viewport_size['width']} zqpoll{made['n']}", "")  # written behind the page's back
    _tick(pg)
    # one full load: the queue is asked twice (pending, and the latest 200), every other list once
    assert sorted(_lists(seen)) == ["/api/assistant", "/api/intake", "/api/intake", "/api/proposals", "/api/recovery/slots"]
    assert _add_card(pg, iid).count() == 1  # the new card is on the screen (waits for it)
    seen.clear()
    _tick(pg, 3)  # settled again: only stamps
    assert _lists(seen) == [] and len(_stamps(seen)) == 3


def test_stage5_polling_a_hidden_tab_asks_nothing_and_coming_back_asks_at_once(pg, server):
    seen = _open(pg)
    pg.evaluate("() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); }")
    _tick(pg, 3)
    assert [p for p in _paths(seen) if p == STAMP or p in LISTS] == []
    pg.evaluate("() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => false}); document.dispatchEvent(new Event('visibilitychange')); }")
    for _ in range(30):
        if _stamps(seen):
            break
        pg.wait_for_timeout(100)
    assert len(_stamps(seen)) == 1 and _lists(seen) == []  # an immediate tick; nothing moved, so no lists


def test_stage5_polling_without_a_readable_stamp_every_tick_is_a_full_load(pg, server):
    seen = _open(pg)
    pg.route("**/api/hub/changes", lambda route: route.fulfill(status=404, json={"detail": "Not Found"}))
    _tick(pg, 3)
    counts = {p: _lists(seen).count(p) for p in LISTS}
    assert counts == {"/api/proposals": 3, "/api/intake": 6, "/api/recovery/slots": 3, "/api/assistant": 3}  # the old behaviour


def test_stage5_polling_a_failing_network_falls_back_to_a_full_load(pg, server):
    seen = _open(pg)
    pg.route("**/api/hub/changes", lambda route: route.abort())
    _tick(pg, 2)
    assert _lists(seen).count("/api/proposals") == 2
