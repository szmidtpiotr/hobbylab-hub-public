"""Shared test setup.

hub2 browser tests must not depend on the machine's theme (stage 6B). Since
stage 6A the page follows the system when `hub-theme` is empty, but every test
written before that was measured in the dark look. So every browser context
that a hub2 test module creates starts as a dark-scheme device and with
`hub-theme = dark` when nothing was saved yet. A test that is about themes
says so itself: it passes `color_scheme=...` or saves its own `hub-theme`
(a later init script wins; `localStorage.removeItem('hub-theme')` gives the
"nothing chosen" state).

Motion (stage 7, docs/ruch-hub2.md): every such context also starts with the
hub's own motion off (`window.__hubNoMotion = true`): opted-in redraws, the
route cross-fade, meters and `collapse()` do not move, so no test waits on a
frozen View Transition or measures a row in mid-slide. The feedback tint
(`.flash`) and the quantity tick still play, as before stage 7, and the CSS
of sheets and toasts is unchanged. A test that wants motion asks for it:
`browser.new_context(..., hub_motion=True)` (also through `_page(...)` of
`tests/test_hub2_stage3.py`).
"""

import sys

import pytest

_DARK_DEFAULT = (
    "try { if (!localStorage.getItem('hub-theme')) localStorage.setItem('hub-theme', 'dark'); }"
    " catch (e) {}"
)
_NO_MOTION = "window.__hubNoMotion = true;"


@pytest.fixture(scope="session", autouse=True)
def _hub2_contexts_default_to_dark():
    try:
        from playwright.sync_api import Browser
    except ImportError:  # no playwright: no browser tests either
        yield
        return
    original = Browser.new_context

    def new_context(self, *args, **options):
        # Only contexts made by hub2 test modules (the caller's file name).
        caller = sys._getframe(1).f_code.co_filename
        hub2 = "test_hub2_" in caller
        motion = options.pop("hub_motion", False)
        if hub2:
            options.setdefault("color_scheme", "dark")
        context = original(self, *args, **options)
        if hub2:
            context.add_init_script(_DARK_DEFAULT)
            if not motion:
                context.add_init_script(_NO_MOTION)
        return context

    Browser.new_context = new_context
    yield
    Browser.new_context = original
