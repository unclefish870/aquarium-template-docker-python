"""Every request that may change data runs once, in one transaction with its answer (DAT-11)."""

import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import connections
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.test import RequestFactory

from app.entrypoints.web.once import OnceMiddleware
from app.entrypoints.web.wsgi import SITE
from app.kernel.events import Event
from app.platform import once, request_ids
from app.platform.database import DatabaseBusyError, uri
from app.platform.once_run import TwoDatabasesError
from app.platform.routers import CORE, PROGRAM
from databases import core_database

NOW = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)

type View = Callable[[HttpRequest], HttpResponseBase]


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite")


def _request(
    key: int | None = None,
    method: str = "POST",
    body: bytes = b'{"a": 1}',
    development: bool = True,
) -> HttpRequest:
    headers = {} if key is None else {request_ids.HEADER: request_ids.text(key)}
    request = RequestFactory().generic(
        method, "/api/v1/thing", body, content_type="application/json", headers=headers
    )
    request.META[SITE] = SimpleNamespace(
        app=SimpleNamespace(paths=SimpleNamespace(development=development))
    )
    return request


def _model(alias: str) -> Any:  # Any (QUA-02): Django's model, imported once it is set up
    from app.platform.answers.models import ProgramAnswer  # noqa: PLC0415 - Django is set up
    from app.platform.models import RequestAnswer  # noqa: PLC0415

    return ProgramAnswer if alias == PROGRAM else RequestAnswer


def _row(key: int, alias: str = CORE) -> None:
    """A change of data: a row of a table in the core database, or in the program database."""
    _model(alias).objects.create(key=key, at=NOW, status=200, headers="[]", body=b"")


def _changes(alias: str = CORE) -> set[int]:
    """The changes, apart from the answers the middleware stores (their keys are large)."""
    return {row.key for row in _model(alias).objects.filter(key__lt=1000)}


def test_a_request_sent_again_gets_its_stored_answer_and_runs_no_more() -> None:
    runs: list[bytes] = []

    def view(request: HttpRequest) -> HttpResponse:
        runs.append(request.body)
        _row(len(runs))
        response = HttpResponse(b'{"made": 1}', status=201, content_type="application/json")
        response["Location"] = "/api/v1/thing/1"
        response.set_cookie("sessionid", "abc", httponly=True, secure=True, samesite="Lax")
        return response

    key = request_ids.new_key()
    first = OnceMiddleware(view)(_request(key))
    again = OnceMiddleware(view)(_request(key))
    assert runs == [b'{"a": 1}']
    assert _changes() == {1}
    assert isinstance(again, HttpResponse) and isinstance(first, HttpResponse)
    assert (again.status_code, again.content, again["Location"]) == (
        201,
        b'{"made": 1}',
        "/api/v1/thing/1",
    )
    assert again["Content-Type"] == "application/json"
    assert again.cookies["sessionid"].value == "abc"
    assert again.cookies["sessionid"]["httponly"] is True
    assert request_ids.answered(key) is not None
    assert request_ids.answered(key, PROGRAM) is None


def test_the_answer_of_a_change_of_the_program_database_lies_there_and_followups_come_after() -> (
    None
):
    order: list[str] = []

    def view(_request: HttpRequest) -> HttpResponse:
        assert not once.changed(PROGRAM)
        _row(7, PROGRAM)
        assert (once.changed(PROGRAM), once.changed(CORE)) == (True, False)
        once.after_commit(lambda: order.append("moved"))
        order.append("view")
        return HttpResponse(b"ok")

    key = request_ids.new_key()
    OnceMiddleware(view)(_request(key))
    assert order == ["view", "moved"]  # after the commit, not in the view
    assert request_ids.answered(key, PROGRAM) is not None
    assert request_ids.answered(key) is None
    assert _changes(PROGRAM) == {7}


def test_what_stays_either_way_follows_a_rollback_too_but_never_a_lost_commit() -> None:
    ended: list[int] = []

    def view(_request: HttpRequest) -> HttpResponse:
        _row(1)
        once.after_end(lambda: ended.append(500))
        return HttpResponse(b"broken", status=500)

    def lost(_request: HttpRequest) -> HttpResponse:
        once.after_end(lambda: ended.append(503))
        busy = sqlite3.OperationalError("database is locked")
        busy.sqlite_errorcode = 517  # SQLITE_BUSY_SNAPSHOT: the request comes again
        raise busy

    def raising(_request: HttpRequest) -> HttpResponse:
        once.after_end(lambda: ended.append(0))
        raise KeyError

    assert OnceMiddleware(view)(_request(request_ids.new_key())).status_code == 500
    assert OnceMiddleware(lost)(_request(request_ids.new_key())).status_code == 503
    with pytest.raises(KeyError):
        OnceMiddleware(raising)(_request(request_ids.new_key()))
    assert ended == [500, 0]
    assert _changes() == set()


def test_what_is_no_part_of_a_change_follows_the_commit_always() -> None:
    order: list[str] = []

    def view(_request: HttpRequest) -> HttpResponse:
        once.after_commit(lambda: order.append("used"))
        order.append("view")
        return HttpResponse(b"ok")

    OnceMiddleware(view)(_request())
    assert order == ["view", "used"]


def test_an_error_answer_rolls_everything_back_and_stores_no_answer() -> None:
    followed: list[str] = []

    def view(_request: HttpRequest) -> HttpResponse:
        _row(1)
        _row(2, PROGRAM)
        once.after_commit(lambda: followed.append("no"))
        return HttpResponse(b"broken", status=500)

    key = request_ids.new_key()
    assert OnceMiddleware(view)(_request(key)).status_code == 500
    assert (_changes(), _changes(PROGRAM), followed) == (set(), set(), [])
    assert request_ids.answered(key) is None


def test_a_commit_that_lost_rolls_back_and_answers_503_for_the_steward_to_send_again() -> None:
    """The worker never runs a request twice itself and keeps no copy of its body (DAT-11)."""
    runs: list[bytes] = []
    noted: list[str] = []

    def view(request: HttpRequest) -> HttpResponse:
        runs.append(request.body)
        _row(1)
        once.after_commit(lambda: noted.append("followed"))
        once.when_answered(lambda: noted.append("logged"))
        busy = sqlite3.OperationalError("database is locked")
        busy.sqlite_errorcode = 517  # SQLITE_BUSY_SNAPSHOT, as the commit gets it
        raise busy

    key = request_ids.new_key()
    answer = OnceMiddleware(view)(_request(key))
    assert (answer.status_code, answer["Retry-After"]) == (503, "0")
    assert runs == [b'{"a": 1}']
    assert (_changes(), noted) == (set(), [])  # rolled back, nothing logged or followed
    assert request_ids.answered(key) is None


def test_a_real_conflict_with_another_writer_answers_503_and_the_request_sent_again_runs_once(
    tmp_path: Path,
) -> None:
    """multiwriter itself refuses the commit (`SQLITE_BUSY_SNAPSHOT`), no stand-in (DAT-11).

    The request reads a count; another connection through multiwriter, as another worker's,
    raises it and commits before the request writes the same row. The request's commit loses:
    503, nothing of it stays. The steward sends it again with the same ID; it runs once more,
    reads the new count, commits, and a third time gets its stored answer.
    """
    _row(1)  # the count, in `status`
    other_raised: list[bool] = []

    def view(_request: HttpRequest) -> HttpResponse:
        row = _model(CORE).objects.get(key=1)
        if not other_raised:
            other_raised.append(True)
            path = tmp_path / "core.sqlite"
            with closing(sqlite3.connect(uri(path, created=True), uri=True)) as other:
                other.execute("UPDATE request_answer SET status = status + 1 WHERE key = 1")
                other.commit()
        row.status += 1
        row.save(update_fields=["status"])
        return HttpResponse(str(row.status).encode(), content_type="application/json")

    key = request_ids.new_key()
    lost = OnceMiddleware(view)(_request(key))
    assert (lost.status_code, lost["Retry-After"]) == (503, "0")
    assert request_ids.answered(key) is None
    assert _model(CORE).objects.get(key=1).status == 201  # only the other writer's raise
    again = OnceMiddleware(view)(_request(key))
    stored = OnceMiddleware(view)(_request(key))
    assert isinstance(again, HttpResponse) and isinstance(stored, HttpResponse)
    assert (again.status_code, again.content) == (200, b"202")
    assert (stored.status_code, stored.content) == (200, b"202")
    assert _model(CORE).objects.get(key=1).status == 202  # each raise once


def test_the_log_line_waits_for_the_answer_and_a_503_logs_nothing() -> None:
    noted: list[int] = []

    def view(_request: HttpRequest) -> HttpResponse:
        status = 200 if not noted and len(calls) == 1 else 503
        once.when_answered(lambda: noted.append(status))
        return HttpResponse(b"", status=status)

    calls: list[int] = []
    for _ in range(2):
        calls.append(1)
        OnceMiddleware(view)(_request())
    assert noted == [200]


def test_writing_both_databases_fails_in_the_dev_container() -> None:
    def view(_request: HttpRequest) -> HttpResponse:
        _row(1)
        _row(2, PROGRAM)
        return HttpResponse(b"ok")

    with pytest.raises(TwoDatabasesError, match=r"once\.after_commit"):
        OnceMiddleware(view)(_request(request_ids.new_key()))
    assert (_changes(), _changes(PROGRAM)) == (set(), set())


def test_writing_both_databases_is_logged_in_the_image_and_both_commit(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def view(_request: HttpRequest) -> HttpResponse:
        _row(1)
        _row(2, PROGRAM)
        return HttpResponse(b"ok")

    key = request_ids.new_key()
    with caplog.at_level(logging.ERROR):
        OnceMiddleware(view)(_request(key, development=False))
    assert [r.msg for r in caplog.records] == [Event.REQUEST_TWO_DATABASES]
    assert (_changes(), _changes(PROGRAM)) == ({1}, {2})
    assert request_ids.answered(key, PROGRAM) is not None


def test_a_reading_request_runs_outside_any_transaction() -> None:
    inside: list[bool] = []

    def view(_request: HttpRequest) -> HttpResponse:
        inside.append(connections[CORE].in_atomic_block)
        return HttpResponse(b"ok")

    OnceMiddleware(view)(_request(request_ids.new_key(), method="GET", body=b""))
    assert inside == [False]


def test_a_request_without_an_id_runs_in_one_transaction_and_stores_nothing() -> None:
    inside: list[bool] = []

    def view(_request: HttpRequest) -> HttpResponse:
        inside.append(connections[CORE].in_atomic_block and connections[PROGRAM].in_atomic_block)
        _row(5)
        return HttpResponse(b"ok")

    OnceMiddleware(view)(_request())
    assert inside == [True]
    assert _changes() == {5}
    assert _model(CORE).objects.filter(key__gte=1000).count() == 0


def test_a_change_runs_on_the_threads_connections_for_changes_and_a_read_does_not() -> None:
    """A commit that lost makes multiwriter serialize its connection's next transactions; the
    requests that only read never use that connection (platform/change_connections.py)."""
    django = connections[CORE]
    used: list[object] = []

    def view(_request: HttpRequest) -> HttpResponse:
        used.append(connections[CORE])
        return HttpResponse(b"{}", content_type="application/json")

    OnceMiddleware(view)(_request(request_ids.new_key()))
    OnceMiddleware(view)(_request(method="GET", body=b""))
    assert used[0] is not django
    assert used[1] is django
    assert connections[CORE] is django


def test_a_command_line_call_that_loses_inside_runs_again_and_never_commits_a_half() -> None:
    """A lost statement in the use case is no refusal: the CLI commits nothing of that try."""
    from app.entrypoints.cli.run import _committed  # noqa: PLC0415 - the CLI's own

    tries: list[int] = []

    def run() -> str:
        tries.append(1)
        _row(len(tries))
        if len(tries) == 1:  # a second block of the use case lost against another writer
            busy = sqlite3.OperationalError("database is locked")
            busy.sqlite_errorcode = 517
            raise DatabaseBusyError("database_busy", file="core.sqlite", tries=1) from busy
        return "done"

    app: Any = SimpleNamespace(paths=SimpleNamespace(development=True))
    command: Any = SimpleNamespace(name="edit thing")
    done = _committed(
        app,
        command,
        request_ids.new_key(),
        run,
        answer_of=lambda _done: request_ids.Answer(0, (), b"null"),
        replayed=lambda _answer: "again",
    )
    assert (done, len(tries), _changes()) == ("done", 2, {2})
