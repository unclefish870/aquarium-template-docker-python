"""Every operation of the API answers as its OpenAPI document says (UI-18, QUA-09).

Schemathesis generates calls from docs/openapi.json, valid and invalid ones, and sends them to the
wired program, signed in as an administrator with the session and the CSRF token as the app sends
them (schema_calls.py). Each answer must be no server error and must match the document: its
status code, content type, headers and schema; invalid input, a call without the session and one
with a wrong session must be refused.
"""

from collections.abc import Iterator
from dataclasses import dataclass

# Any (QUA-02): schemathesis' case is generic.
from typing import Any

import pytest
from schemathesis.auths import AuthContext
from schemathesis.generation.case import Case

from schema_calls import STRENGTH, Serving, schema
from web_client import WebFactory

SERVING = Serving()
SCHEMA = schema(SERVING)


@dataclass(frozen=True)
class _Browser:
    """What a signed-in browser sends: the session, and the CSRF cookie with its token."""

    session: dict[str, str]
    cookies: dict[str, str]
    headers: dict[str, str]


_BROWSERS: list[_Browser] = []


@SCHEMA.auth(refresh_interval=None)
class _SignedIn:
    """The session, which Schemathesis leaves out or replaces to test the refusal."""

    def get(self, case: Case[Any], context: AuthContext) -> _Browser:  # noqa: ARG002 - protocol
        return _BROWSERS[-1]

    def set(self, case: Case[Any], data: _Browser, context: AuthContext) -> None:  # noqa: ARG002 - the signature schemathesis calls
        case.cookies = {**(case.cookies or {}), **data.session}


@pytest.fixture
def browser(web: WebFactory) -> Iterator[_Browser]:
    """The program, served to Schemathesis, with an administrator signed in.

    The CSRF token is no sign-in: without it, a changing call is refused before anyone asks who
    calls (403, SEC-08). So it goes with every call, the session only through `_SignedIn`.
    """
    signed_in = web()
    assert signed_in.sign_in().status_code == 200
    name = f"{signed_in.site.app.program.name}_session"
    cookies = {key: morsel.value for key, morsel in signed_in.client.cookies.items()}
    session = {name: cookies.pop(name)}
    _BROWSERS.append(_Browser(session, cookies, {"X-CSRFToken": signed_in.token()}))
    try:
        with SERVING.serve(signed_in.site):
            yield _BROWSERS[-1]
    finally:
        _BROWSERS.pop()


@SCHEMA.parametrize()
@STRENGTH
def test_every_operation_answers_as_its_document_says(case: Case[Any], browser: _Browser) -> None:
    case.call_and_validate(headers=browser.headers, cookies=browser.cookies)
