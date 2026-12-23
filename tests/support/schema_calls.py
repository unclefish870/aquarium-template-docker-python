"""Schemathesis against the wired program, for the tests of the API's document (UI-18, QUA-09).

The schema comes from docs/openapi.json, loaded once at collection, so that every operation is a
test of its own and they run in parallel; each test serves its own program to it, in-process
through its WSGI application.
"""

import itertools
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

import schemathesis
from hypothesis import HealthCheck, settings
from schemathesis import SerializationContext
from schemathesis.config import SchemathesisConfig
from schemathesis.schemas import BaseSchema

from app.entrypoints.web.browser_errors import LogBudget
from app.entrypoints.web.openapi import PIECE_TYPE
from app.entrypoints.web.protection import LoginThrottle
from app.entrypoints.web.site import Site
from app.entrypoints.web.throttle_store import DatabaseThrottleStore
from app.entrypoints.web.wsgi import wsgi_application
from blocks import ROOT

# A missing or unknown `Tus-Resumable` is refused with 412, as the tus protocol says (UI-19).
_REFUSED = ["400", "401", "403", "404", "405", "406", "409", "412", "415", "422", "428", "429"]
_CONFIG = SchemathesisConfig.from_dict(
    {
        "checks": {
            "negative_data_rejection": {"expected-statuses": _REFUSED},
            "missing_required_header": {"expected-statuses": _REFUSED},
            # "Every call the schema allows succeeds" cannot hold: the catalog checks more than
            # a schema can say, such as a dry run before `confirm`, `If-Match` with the version
            # read, the rules of names and paths, or arguments that exclude each other.
            "positive_data_acceptance": {"enabled": False},
        }
    }
)
# At full strength (the test package `complete`) at most this many calls per operation: the
# coverage phase comes first anyway, and with 1000 the test alone took three minutes on 16 cores
# (QUA-14 budget); signing in hashes the password at every call.
_FULL_STRENGTH = 200
# One program per operation, shared by its calls: a call may change data, the next one sees it, as
# a client would.
STRENGTH = settings(
    max_examples=min(settings().max_examples, _FULL_STRENGTH),
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


@schemathesis.serializer(PIECE_TYPE)
def _piece(context: SerializationContext, value: Any) -> bytes:  # noqa: ARG001 - its protocol
    """A piece of an upload (tus): the bytes as they are."""
    return value if isinstance(value, bytes) else str(value).encode()


class Serving:
    """The program of the running test, which a schema's calls reach."""

    def __init__(self) -> None:
        self._programs: list[WSGIApplication] = []

    def application(self, environ: WSGIEnvironment, start: StartResponse) -> Iterable[bytes]:
        """The WSGI application of the schema: the running test's program.

        It reads and closes every response, as a WSGI server does; Schemathesis closes none, and
        a request ends only with its response (DAT-18).
        """
        answer = self._programs[-1](environ, start)
        try:
            return list(answer)
        finally:
            close = getattr(answer, "close", None)
            if close is not None:
                close()

    @contextmanager
    def serve(self, site: Site) -> Iterator[None]:
        """Serves the site while the test runs.

        The sign-in throttle stays out of the way, its clock a day further at every look: it
        has its own tests, and Schemathesis sends wrong sessions and tokens in quick succession.
        """
        days = itertools.count(step=86_400)
        site.throttle = LoginThrottle(DatabaseThrottleStore(), clock=lambda: float(next(days)))
        # The budget of browser errors is the process's: the calls would use it up for the tests
        # that run after this one in the same worker, so the test has its own and gives it back.
        from app.entrypoints.web import api  # noqa: PLC0415 - needs Django set up

        kept = api._BROWSER_ERRORS
        api._BROWSER_ERRORS = LogBudget()
        self._programs.append(wsgi_application(site))
        try:
            yield
        finally:
            self._programs.pop()
            api._BROWSER_ERRORS = kept


def schema(serving: Serving) -> BaseSchema:
    """The API's document as Schemathesis tests it, its calls reaching `serving`.

    Left out: the operations that reach the external database at once. The code gates have
    none, and a program with the block but without the database set up is set up wrongly
    (500); the relational database gateway of the image tests has one.
    """
    loaded = schemathesis.openapi.from_path(ROOT / "docs" / "openapi.json", config=_CONFIG)
    loaded.app = serving.application
    return loaded.exclude(
        operation_id=[
            "migrate_external",  # aquarium:block external-db
            "dir_checksum-run",  # aquarium:block example-db
            "export_checksum-run",  # aquarium:block example-db
        ]
    )
