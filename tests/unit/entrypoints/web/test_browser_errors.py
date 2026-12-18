"""The errors the Vue app reports for the log (LOG-05): form, addresses without queries, budget."""

import time
from http import HTTPStatus

import pytest

from app.entrypoints.web.api_calls import RequestError
from app.entrypoints.web.browser_errors import (
    ERRORS_PER_CALL,
    MINUTE,
    BrowserError,
    LogBudget,
    parse_errors,
    without_queries,
)

GOOD = {
    "kind": "vue",
    "message": "TypeError: x is undefined",
    "stack": "at f (/a.js:1:2)",
    "page": "/app",
}


def test_a_report_becomes_its_errors_in_order() -> None:
    rejection = {**GOOD, "kind": "rejection", "page": "/app/jobs?state=failed"}
    assert parse_errors({"errors": [GOOD, rejection]}) == [
        BrowserError("vue", "TypeError: x is undefined", "at f (/a.js:1:2)", "/app"),
        BrowserError("rejection", "TypeError: x is undefined", "at f (/a.js:1:2)", "/app/jobs"),
    ]
    assert parse_errors({"errors": []}) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"errors": GOOD},
        {"errors": [GOOD], "more": 1},
        {"errors": [GOOD] * (ERRORS_PER_CALL + 1)},
        {"errors": ["text"]},
        {"errors": [{**GOOD, "kind": "warning"}]},
        {"errors": [{**GOOD, "message": "m" * 501}]},
        {"errors": [{**GOOD, "stack": "s" * 4001}]},
        {"errors": [{**GOOD, "stack": None}]},
        {"errors": [{**GOOD, "page": "app"}]},
        {"errors": [{**GOOD, "page": "/" + "p" * 200}]},
        {"errors": [{**GOOD, "extra": 1}]},
        {"errors": [{key: value for key, value in GOOD.items() if key != "stack"}]},
    ],
)
def test_a_report_of_another_form_is_refused(body: dict[str, object]) -> None:
    with pytest.raises(RequestError) as refused:
        parse_errors(body)
    assert (refused.value.status, refused.value.message_key) == (
        HTTPStatus.BAD_REQUEST,
        "api_body_invalid",
    )


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("/app/jobs?state=failed", "/app/jobs"),
        ("see /a/b#part here", "see /a/b here"),
        ('fetch("/api/v1/x?token=abc") failed', 'fetch("/api/v1/x") failed'),
        ("at f (https://nas:8000/static/x.js?v=1:1:2)", "at f (https://nas:8000/static/x.js)"),
        ("Is it null?", "Is it null?"),
        ("Unexpected token '#'", "Unexpected token '#'"),
        ("a/b?c", "a/b?c"),
    ],
)
def test_addresses_lose_their_query_and_fragment_and_nothing_else(text: str, kept: str) -> None:
    assert without_queries(text) == kept


@pytest.mark.parametrize("piece", ["(/", "http://", "'/"])
def test_removing_queries_takes_linear_time_on_any_text(piece: str) -> None:
    """A report comes from outside: a text built to make the search backtrack stays fast.

    Quadratic, 40,000 characters took seconds; linear, they take milliseconds.
    """
    text = piece * (40_000 // len(piece))
    started = time.perf_counter()
    assert without_queries(text) == text
    assert time.perf_counter() - started < 0.5


def test_the_budget_logs_so_many_a_minute_and_says_the_first_drop() -> None:
    now = [0.0]
    budget = LogBudget(per_minute=2, clock=lambda: now[0])
    taken = [budget.take() for _ in range(4)]
    assert taken == [(True, False), (True, False), (False, True), (False, False)]
    now[0] = MINUTE - 0.1
    assert budget.take() == (False, False)
    now[0] = MINUTE
    assert [budget.take() for _ in range(3)] == [(True, False), (True, False), (False, True)]
