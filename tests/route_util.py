"""Helper for Playwright route handlers that pass a request on to the throw-away server."""

import time

from playwright.sync_api import Error as PlaywrightError


def fetch_route(route, attempts=5):
    """`route.fetch()` that survives a connection the server has just closed.

    The handler's own HTTP client keeps connections alive and reuses them. Under load the
    throw-away uvicorn server sometimes closes such an idle connection in the same moment, and
    the reuse fails with `read ECONNRESET`. An unhandled error in the handler leaves the page's
    request unanswered (the status never loads, the hub looks offline and refuses writes), so
    the request is simply asked again on a fresh connection."""
    for attempt in range(attempts):
        try:
            return route.fetch()
        except PlaywrightError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.1 * (attempt + 1))
