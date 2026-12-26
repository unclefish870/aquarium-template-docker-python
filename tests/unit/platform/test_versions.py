"""The versions of what a process keeps in memory, and its own cache (DAT-18)."""

import asyncio
import functools
import threading
import warnings
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from app.platform import versions
from databases import core_database


@pytest.fixture(autouse=True)
def _database(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite")


def _reads(action: object) -> int:
    with CaptureQueriesContext(connection) as captured:
        assert callable(action)
        action()
    return len(captured.captured_queries)


def test_a_request_reads_the_versions_once() -> None:
    assert _reads(lambda: [versions.current(k) for k in versions.KINDS]) == 3  # outside one
    versions.request_started()
    try:
        assert _reads(lambda: [versions.current(k) for k in versions.KINDS * 2]) == 1
        versions.raise_version(versions.SETTINGS)  # a change reads them anew
        assert _reads(lambda: versions.current(versions.SETTINGS)) == 1
    finally:
        versions.request_finished()


def test_a_value_is_built_once_per_version() -> None:
    built: list[int] = []

    def build() -> int:
        built.append(len(built))
        return len(built)

    assert versions.cached(versions.SETTINGS, "value", build, int) == 1
    assert versions.cached(versions.SETTINGS, "value", build, int) == 1
    assert versions.cached(versions.ACCOUNTS, "value", build, int) == 2  # another kind
    versions.raise_version(versions.SETTINGS)
    assert versions.cached(versions.SETTINGS, "value", build, int) == 3
    assert versions.cached(versions.ACCOUNTS, "value", build, int) == 2  # its kind did not change


def test_a_key_of_any_name_is_kept_without_a_warning() -> None:
    names = ["role:" + "ä \x00" * 200, "role:a"]  # a name a user chose: control characters, long
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # Django warns of keys memcached could not take
        assert [
            versions.cached(versions.ACCOUNTS, n, functools.partial(str, n), str) for n in names
        ] == names
        assert [versions.cached(versions.ACCOUNTS, n, lambda: "built", str) for n in names] == names


def test_a_value_comes_back_from_json_also_inside_a_transaction() -> None:
    """The process's cache keeps JSON (platform/cache_blade.py); `restore` makes the value."""
    assert versions.cached(versions.SETTINGS, "pair", lambda: (1, "a"), tuple) == (1, "a")
    assert versions.cached(versions.SETTINGS, "pair", lambda: (2, "b"), list) == [1, "a"]
    with transaction.atomic():
        assert versions.cached(versions.SETTINGS, "pair", lambda: (3, "c"), list) == [3, "c"]
    with pytest.raises(TypeError):
        versions.cached(versions.SETTINGS, "set", lambda: {1}, set)


def test_inside_a_transaction_nothing_is_cached() -> None:
    """What a transaction reads may be rolled back: neither taken from the cache nor put in it."""
    before = versions.current(versions.SETTINGS)
    assert versions.cached(versions.SETTINGS, "rows", lambda: "committed", str) == "committed"
    with pytest.raises(RuntimeError), transaction.atomic():
        versions.raise_version(versions.SETTINGS)
        rolled_back = versions.cached(versions.SETTINGS, "rows", lambda: "rolled back", str)
        assert rolled_back == "rolled back"
        raise RuntimeError
    assert versions.current(versions.SETTINGS) == before
    assert versions.cached(versions.SETTINGS, "rows", lambda: "read anew", str) == "committed"
    versions.raise_version(versions.SETTINGS)
    assert versions.cached(versions.SETTINGS, "rows", lambda: "read anew", str) == "read anew"


def test_a_transaction_is_known_to_the_caches_outside_this_module() -> None:
    """platform/live_settings.py keeps nothing that a transaction read (`in_transaction`)."""
    assert not versions.in_transaction()
    with transaction.atomic():
        assert versions.in_transaction()
    assert not versions.in_transaction()


def test_a_restore_makes_every_version_jump() -> None:
    """A restored database counts from older numbers; none may meet one this process saw."""
    before = {kind: versions.current(kind) for kind in versions.KINDS}
    versions.jump()
    for kind in versions.KINDS:
        assert versions.current(kind) >= before[kind] + 2**32


def test_a_record_s_token_counts_from_zero_jumps_with_a_restore_and_goes_with_its_record() -> None:
    """UI-18: a token per record beside the counters; a restore makes it jump as well."""
    name = f"{versions.TOKENS}user/anna"
    assert versions.token(name) == 0
    assert [versions.raise_token(name), versions.raise_token(name)] == [1, 2]
    settings = versions.current(versions.SETTINGS)
    versions.jump()
    assert versions.token(name) >= 2 + 2**32
    assert versions.current(versions.SETTINGS) >= settings + 2**32
    versions.drop_token(name)
    assert versions.token(name) == 0
    with pytest.raises(ValueError, match="no token"):
        versions.raise_token("accounts")  # a counter of the caches is no token


def test_another_program_forgets_a_request_that_never_ended(tmp_path: Path) -> None:
    """A request whose response nobody closed keeps the counters of its database in the thread;
    the next program in the process counts from its own, and its values never meet them."""
    versions.request_started()  # its response is never closed: no `request_finished`
    try:
        versions.raise_version(versions.SETTINGS)
        versions.raise_version(versions.SETTINGS)
        old = versions.current(versions.SETTINGS)  # kept for the rest of the request
        core_database(tmp_path / "next" / "core.sqlite")  # the next program, a new database
        assert versions.current(versions.SETTINGS) == versions.latest(versions.SETTINGS) < old
        start = versions.cached(versions.SETTINGS, "values", lambda: "at the start", str)
        assert start == "at the start"
        for _ in range(old - versions.latest(versions.SETTINGS)):
            versions.raise_version(versions.SETTINGS)  # its counter reaches the old number
        assert versions.cached(versions.SETTINGS, "values", lambda: "changed", str) == "changed"
    finally:
        versions.request_finished()


@pytest.mark.usefixtures("signed")
def test_signing_out_removes_the_session_also_under_a_newer_version() -> None:
    """DAT-18: another process raised `sessions` while this request ran, and a parallel request
    of the same session cached it under the new version; signing out removes that copy too."""
    from django.core.cache import caches  # noqa: PLC0415 - set up by the fixture

    from app.platform.sessions import ENDED, SessionStore  # noqa: PLC0415 - imports Django, set up by the fixture

    cache = caches["default"]
    versions.request_started()
    try:
        session = SessionStore()
        session["_auth_user_id"] = "1"
        session.save()
        key = session.session_key
        old = versions.current(versions.SESSIONS)
        with connection.cursor() as cursor:  # another process, unseen by this request
            cursor.execute("UPDATE version SET value = value + 1 WHERE name = 'sessions'")
        newer = f"session:{old + 1}:{key}"
        cache.set(newer, {"_auth_user_id": "1"}, 60)
        session.delete()
        assert cache.get(newer) == ENDED
        assert cache.get(f"session:{old}:{key}") == ENDED
    finally:
        versions.request_finished()


@pytest.fixture
def signed() -> Iterator[None]:
    """The web's part of the settings: the session data is signed with it."""
    from django.conf import settings  # noqa: PLC0415 - set up by the fixture

    wrapped = settings._wrapped
    had = "SECRET_KEY" in wrapped.__dict__
    previous = wrapped.__dict__.get("SECRET_KEY")
    wrapped.__dict__["SECRET_KEY"] = "a key for this test only"
    settings.__dict__.pop("SECRET_KEY", None)
    try:
        yield
    finally:
        settings.__dict__.pop("SECRET_KEY", None)
        if had:
            wrapped.__dict__["SECRET_KEY"] = previous
        else:
            wrapped.__dict__.pop("SECRET_KEY", None)


@pytest.mark.usefixtures("signed")
def test_a_session_signed_out_never_comes_back_from_a_worker_that_read_it_meanwhile() -> None:
    """DAT-18: signing out runs in its request's transaction; another worker reads the session
    from the database before the commit and puts it into the cache, which must not keep it."""
    from django.core.cache import caches  # noqa: PLC0415 - set up by the fixture

    from app.platform.sessions import SessionStore  # noqa: PLC0415 - imports Django, set up by the fixture

    session = SessionStore()
    session["_auth_user_id"] = "1"
    session.save()
    key = session.session_key
    assert key is not None
    meanwhile: list[dict[str, object]] = []

    def other_worker() -> None:
        try:
            meanwhile.append(SessionStore(key).load())  # not in the cache: from the database
        finally:
            connection.close()

    caches["default"].clear()
    with transaction.atomic():  # the request `POST /logout`
        SessionStore(key).delete()
        worker = threading.Thread(target=other_worker)
        worker.start()
        worker.join()
    assert meanwhile == [{"_auth_user_id": "1"}]  # it still saw the committed session
    assert SessionStore(key).load() == {}


@pytest.mark.usefixtures("signed")
def test_a_session_written_in_a_transaction_that_rolls_back_never_reaches_the_cache() -> None:
    from django.core.cache import caches  # noqa: PLC0415 - set up by the fixture

    from app.platform.sessions import SessionStore  # noqa: PLC0415 - imports Django, set up by the fixture

    session = SessionStore()
    session["_auth_user_id"] = "1"
    with pytest.raises(RuntimeError), transaction.atomic():
        session.save()
        raise RuntimeError
    assert session.session_key is not None
    assert caches["default"].get(session.cache_key) is None
    assert SessionStore(session.session_key).load() == {}


@pytest.mark.usefixtures("signed")
def test_a_signed_out_session_written_again_becomes_a_new_one() -> None:
    """DAT-18: a request with the old cookie that writes to its session gets a fresh session."""
    from app.platform.sessions import SessionStore  # noqa: PLC0415 - imports Django, set up by the fixture

    session = SessionStore()
    session["_auth_user_id"] = "1"
    session.save()
    key = session.session_key
    SessionStore(key).delete()
    late = SessionStore(key)
    assert late.load() == {}  # the mark `ENDED`
    late["step"] = "two"
    late.save()  # no `UpdateError`: a new key, never the ended one
    assert late.session_key not in {None, key}
    assert SessionStore(late.session_key).load() == {"step": "two"}


@pytest.mark.usefixtures("signed")
def test_the_asynchronous_session_calls_keep_the_same_rules() -> None:

    from django.core.cache import caches  # noqa: PLC0415 - set up by the fixture

    from app.platform import sessions  # noqa: PLC0415 - imports Django, set up by the fixture

    SessionStore = sessions.SessionStore  # noqa: N806 - a class
    session = SessionStore()
    session["_auth_user_id"] = "1"
    asyncio.run(session.asave())
    key = session.session_key
    assert asyncio.run(SessionStore(key).aload()) == {"_auth_user_id": "1"}
    asyncio.run(SessionStore(key).adelete())
    left: object = sessions.ENDED  # aquarium:part rack-cache
    # aquarium:without rack-cache left: object = None  # a new version: every worker's copy misses
    assert caches["default"].get(session.cache_key) == left
    assert asyncio.run(SessionStore(key).aload()) == {}
