"""Stage 6B: one predictable touch rule for the part list row (docs/wyglad-hub2.md).

* On a touch device (`pointer: coarse`) the whole row, name included, opens the peek;
  from the peek the title leads to the full card. With a mouse the name stays a link.

Browser tests on the small synthetic inventory of `test_hub2_stage3`; skipped when
Chromium is missing.
"""
import re

import pytest

from tests.test_hub2_stage3 import _page, browser, server  # noqa: F401  (fixtures are used by name)

NAME = "Etap trzy opornik 0"


def _go(page, hash_):
    page.goto(page.base + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.hub && hub.state.snap")
    page.wait_for_selector(".prow")


@pytest.fixture
def phone(browser, server):  # noqa: F811
    context, page = _page(
        browser, server, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    yield page
    context.close()


@pytest.fixture
def desk(browser, server):  # noqa: F811
    context, page = _page(browser, server, viewport={"width": 1440, "height": 900})
    yield page
    context.close()


def _row(page):
    return page.locator(".prow", has=page.locator(f"a.nm:text-is('{NAME}')")).first


def _peek_open(page):
    page.wait_for_selector("#sheet .peekcard .ptoolbar")


def _tap_at(page, locator, fx=0.5, fy=0.5):
    # the row must not lie under the bottom navigation of the phone
    locator.evaluate("(el) => el.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(150)
    box = locator.bounding_box()
    x, y = box["x"] + box["width"] * fx, box["y"] + box["height"] * fy
    page.touchscreen.tap(x, y)


# --- touch -----------------------------------------------------------------------

def test_phone_reports_a_coarse_pointer(phone):
    _go(phone, "#/find?q=Etap trzy")
    assert phone.evaluate("matchMedia('(pointer: coarse)').matches") is True


def test_phone_tap_on_the_name_opens_the_peek_not_the_card(phone):
    _go(phone, "#/find?q=Etap trzy")
    before = phone.evaluate("location.hash")
    _row(phone).locator("a.nm").tap()
    _peek_open(phone)
    assert phone.evaluate("location.hash") == before
    assert phone.locator("#sheet .peekcard .ptitle").count() == 1


@pytest.mark.parametrize("where", ["photo", "middle", "qty"])
def test_phone_every_part_of_the_row_opens_the_peek(phone, where):
    _go(phone, "#/find?q=Etap trzy")
    row = _row(phone)
    before = phone.evaluate("location.hash")
    if where == "photo":
        row.locator(".th").tap()
    elif where == "qty":
        row.locator(".prow-q").tap()
    else:
        _tap_at(phone, row.locator(".prow-main"), 0.5, 0.5)
    _peek_open(phone)
    assert phone.evaluate("location.hash") == before


def test_phone_the_full_card_is_one_tap_further_from_the_peek(phone):
    _go(phone, "#/find?q=Etap trzy")
    _row(phone).locator("a.nm").tap()
    _peek_open(phone)
    phone.locator("#sheet .peekcard a.ptitle").tap()
    phone.wait_for_function("/^#\\/part\\/\\d+$/.test(location.hash)")
    phone.wait_for_function("document.querySelector('#sheet .peekcard') === null")


def test_phone_name_in_the_start_list_opens_the_peek_too(phone):
    _go(phone, "#/")
    phone.wait_for_selector(".prow a.nm")
    before = phone.evaluate("location.hash")
    phone.locator(".prow a.nm").first.tap()
    _peek_open(phone)
    assert phone.evaluate("location.hash") == before


# --- mouse -----------------------------------------------------------------------

def test_desktop_name_link_goes_to_the_card(desk):
    _go(desk, "#/find?q=Etap trzy")
    assert desk.evaluate("matchMedia('(pointer: coarse)').matches") is False
    pid = _row(desk).get_attribute("data-v")
    _row(desk).locator("a.nm").click()
    desk.wait_for_function(f"location.hash === '#/part/{pid}'")
    desk.wait_for_function("document.querySelector('#sheet .peekcard') === null")


def test_desktop_the_rest_of_the_row_opens_the_peek(desk):
    _go(desk, "#/find?q=Etap trzy")
    before = desk.evaluate("location.hash")
    _row(desk).locator(".th").click()
    _peek_open(desk)
    assert desk.evaluate("location.hash") == before


def test_name_stays_a_real_link(desk):
    _go(desk, "#/find?q=Etap trzy")
    link = _row(desk).locator("a.nm")
    assert re.fullmatch(r"#/part/\d+", link.get_attribute("href"))
