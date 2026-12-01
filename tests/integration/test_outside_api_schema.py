"""Every operation open from outside answers a bearer token as its document says (UI-18).

As test_api_schema.py, but for the second door: Schemathesis calls each operation whose
`x-aquarium.outside` is true with the token of an access of the role `operate`, without a session
or a CSRF token, as a script or another service would. Commands of `admin` answer 403; a call
without the token or with a wrong one 401.
"""

from collections.abc import Iterator
from datetime import UTC, datetime

# Any (QUA-02): schemathesis' case is generic.
from typing import Any

import pytest
from schemathesis.auths import AuthContext
from schemathesis.generation.case import Case

from app.modules.accounts.accesses import AccessKind
from schema_calls import STRENGTH, Serving, schema
from web_client import WebFactory

SERVING = Serving()
SCHEMA = schema(SERVING).include(
    func=lambda context: bool(context.operation.definition.raw["x-aquarium"]["outside"])
)
_TOKENS: list[str] = []


@SCHEMA.auth(refresh_interval=None)
class _Token:
    """The access's token, which Schemathesis leaves out or replaces to test the refusal."""

    def get(self, case: Case[Any], context: AuthContext) -> str:  # noqa: ARG002 - its protocol
        return _TOKENS[-1]

    def set(self, case: Case[Any], data: str, context: AuthContext) -> None:  # noqa: ARG002 - the signature schemathesis calls
        case.headers["Authorization"] = f"Bearer {data}"


@pytest.fixture
def token(web: WebFactory) -> Iterator[str]:
    """The program, served to Schemathesis, and the token of an administrator's access."""
    program = web()
    store = program.site.parts.accesses
    assert store is not None
    created = store.create(
        user="anna",
        name="schemathesis",
        kind=AccessKind.TOKEN,
        role="operate",
        expires=None,
        now=datetime.now(UTC),
    )
    assert created.token is not None
    _TOKENS.append(created.token)
    try:
        with SERVING.serve(program.site):
            yield created.token
    finally:
        _TOKENS.pop()


@SCHEMA.parametrize()
@STRENGTH
@pytest.mark.usefixtures("token")
def test_every_open_operation_answers_a_token_as_its_document_says(case: Case[Any]) -> None:
    case.call_and_validate()
