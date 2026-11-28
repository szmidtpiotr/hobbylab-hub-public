"""Stage 6B: the theme is obviously chosen (docs/wyglad-hub2.md).

With nothing chosen, `hub-theme` follows `prefers-color-scheme` in both directions, and
Settings -> Look says what the system gives now / that the choice is fixed; the quick
toggle names the theme it switches to. (Every other hub2 browser test starts dark:
`tests/conftest.py`.) Skipped when Chromium is missing.
"""
from pathlib import Path

import pytest

from tests.test_hub2_stage3 import _page, browser, server  # noqa: F401  (fixtures are used by name)

NEW_KEYS = [
    "theme.to_light",
    "theme.to_dark",
    "set.look.system_now_light",
    "set.look.system_now_dark",
    "set.look.fixed",
]

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"



def _themed_page(browser, server, scheme):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900}, color_scheme=scheme)
    context.add_init_script(
        "try { localStorage.removeItem('hub-theme'); localStorage.setItem('hub-lang', 'pl'); } catch (e) {}"
    )
    return context, page


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_empty_choice_follows_the_system_and_settings_says_so(browser, server, scheme):  # noqa: F811
    context, page = _themed_page(browser, server, scheme)
    try:
        page.goto(page.base + "#/settings/look")
        page.wait_for_load_state("networkidle")
        page.wait_for_function("window.hub && hub.state.snap")
        page.wait_for_selector("#theme-note")
        assert page.evaluate("document.body.classList.contains('light')") == (scheme == "light")
        word = "jasny" if scheme == "light" else "ciemny"
        assert f"Teraz: {word}" in page.locator("#theme-note").inner_text()
        assert page.locator("[data-act=set-theme][data-v=system].on").count() == 1
    finally:
        context.close()


def test_the_line_follows_the_device_while_settings_is_open(browser, server):  # noqa: F811
    context, page = _themed_page(browser, server, "light")
    try:
        page.goto(page.base + "#/settings/look")
        page.wait_for_selector("#theme-note")
        assert "Teraz: jasny" in page.locator("#theme-note").inner_text()
        page.emulate_media(color_scheme="dark")
        page.wait_for_function("document.getElementById('theme-note').textContent.includes('Teraz: ciemny')")
        assert page.evaluate("document.body.classList.contains('light')") is False
    finally:
        context.close()


def test_an_explicit_choice_is_said_to_be_fixed_and_the_toggle_names_its_target(browser, server):  # noqa: F811
    context, page = _themed_page(browser, server, "light")
    try:
        page.goto(page.base + "#/settings/look")
        page.wait_for_selector("#theme-note")
        toggle = page.locator("[data-act=theme]").first
        assert toggle.get_attribute("aria-label") == "Przełącz na ciemny motyw"
        page.locator("[data-act=set-theme][data-v=dark]").click()
        page.wait_for_function("document.getElementById('theme-note').textContent.includes('na stałe')")
        assert toggle.get_attribute("aria-label") == "Przełącz na jasny motyw"
        # the quick toggle makes the choice explicit too, and the line in Settings follows
        toggle.click()
        page.wait_for_function("document.body.classList.contains('light')")
        assert "na stałe" in page.locator("#theme-note").inner_text()
        assert page.locator("[data-act=set-theme][data-v=light].on").count() == 1
        page.locator("[data-act=set-theme][data-v=system]").click()
        page.wait_for_function("document.getElementById('theme-note').textContent.includes('Teraz')")
    finally:
        context.close()


def test_theme_keys_exist_in_both_languages():
    import json

    en = json.loads((HUB2 / "i18n" / "en.json").read_text(encoding="utf-8"))
    pl = json.loads((HUB2 / "i18n" / "pl.json").read_text(encoding="utf-8"))
    for key in NEW_KEYS:
        assert key in en and key in pl
