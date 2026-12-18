"""Errors of the Vue app in the browser, as the server takes them for its log (LOG-05).

The app reports what no view caught: errors of Vue's `errorHandler`, uncaught errors of the page
and promises rejected without a handler. Each becomes an event `browser_error` with an error ID,
which the app shows the user. This module knows no Django, so the rules can be tested alone;
api.py answers the requests with it, and openapi.py describes the same rules.
"""

import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http import HTTPStatus

from app.entrypoints.web.api_calls import RequestError

# Where an error came from: Vue's errorHandler, the page's `error` event, `unhandledrejection`.
KINDS = ("vue", "error", "rejection")
# At most this many errors per call; the app sends what one moment brought together.
ERRORS_PER_CALL = 5
# The longest message, stack trace and page path taken; the app shortens them first.
MESSAGE_LENGTH = 500
STACK_LENGTH = 4000
PAGE_LENGTH = 200
# At most this many errors per minute and process go to the log; a broken page in many browsers
# must not drown everything else. The rest are dropped, which one warning per minute says.
LOGGED_PER_MINUTE = 60
MINUTE = 60.0

# A query string or fragment of an address in a message or stack trace: it can carry tokens or
# personal data (LOG-10), the path stays.
# A whole address with its query, so that the search goes on behind it: one that had to find `?` or
# `#` went back over the rest of the text from every `/` after a parenthesis, in quadratic time.
_ADDRESS = re.compile(r"(?:https?://|(?<![^\s(\"'])/)[^\s)\"']*")
_QUERY_START = re.compile(r"[?#]")


@dataclass(frozen=True, slots=True)
class BrowserError:
    """One error the app reported, as it goes to the log."""

    kind: str
    message: str
    stack: str
    page: str


def parse_errors(body: Mapping[str, object]) -> list[BrowserError]:
    """The reported errors, without query strings.

    Args:
        body: The JSON object of the request.

    Returns:
        The errors in the order reported.

    Raises:
        RequestError: The body is not the object of the OpenAPI document.
    """
    entries = body.get("errors")
    if set(body) != {"errors"} or not isinstance(entries, list) or len(entries) > ERRORS_PER_CALL:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
    return [_error(entry) for entry in entries]


def _error(entry: object) -> BrowserError:
    if not isinstance(entry, dict) or set(entry) != {"kind", "message", "stack", "page"}:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
    kind, message, stack, page = entry["kind"], entry["message"], entry["stack"], entry["page"]
    if kind not in KINDS or not _text(message, MESSAGE_LENGTH) or not _text(stack, STACK_LENGTH):
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
    if not _text(page, PAGE_LENGTH) or not str(page).startswith("/"):
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
    return BrowserError(
        kind=str(kind),
        message=without_queries(str(message)),
        stack=without_queries(str(stack)),
        page=without_queries(str(page)),
    )


def _text(value: object, length: int) -> bool:
    return isinstance(value, str) and len(value) <= length


def without_queries(text: str) -> str:
    """The text with the query string and fragment of every address removed.

    An address starts with `http://`, `https://` or, after a space, quote or parenthesis, `/`;
    other question marks and hashes in a message stay.

    Args:
        text: A message, stack trace or path.

    Returns:
        The text; `/app/jobs?state=failed` becomes `/app/jobs`.
    """
    return _ADDRESS.sub(_without_query, text)


def _without_query(address: re.Match[str]) -> str:
    found = _QUERY_START.search(address[0])
    return address[0] if found is None else address[0][: found.start()]


class LogBudget:
    """How many reported errors this process still logs in the current minute.

    Args:
        per_minute: The errors logged per minute.
        clock: Seconds that only go forward, for tests.
    """

    def __init__(
        self, per_minute: int = LOGGED_PER_MINUTE, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._per_minute = per_minute
        self._clock = clock
        self._lock = threading.Lock()
        self._start = clock()
        self._used = 0
        self._dropped = 0

    def take(self) -> tuple[bool, bool]:
        """Takes one error.

        Returns:
            Whether to log it, and whether it is the first one dropped this minute, so that
            the drop is said once.
        """
        with self._lock:
            now = self._clock()
            if now - self._start >= MINUTE:
                self._start, self._used, self._dropped = now, 0, 0
            if self._used < self._per_minute:
                self._used += 1
                return True, False
            self._dropped += 1
            return False, self._dropped == 1
