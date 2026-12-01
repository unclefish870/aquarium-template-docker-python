"""The per-account limit of expensive API commands, in the core database (UI-18)."""

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest

from app.kernel.events import Event
from app.platform import once
from app.platform.cache_backend import RackCache
from app.platform.cache_store import CacheError
from app.platform.call_limit import CallLimit
from app.platform.database import DatabaseError
from app.platform.shipped import CommandRow, mirror_catalog
from databases import core_database

START = datetime(2026, 10, 27, 12, 0, 10, tzinfo=UTC)


def _limit(tmp_path: Path, clock: list[datetime]) -> CallLimit:
    database = core_database(tmp_path / "core.sqlite", tmp_path / "locks")
    mirror_catalog(
        database.migration_lock, [CommandRow("status", "status", "read", False, False, ())], START
    )
    return CallLimit(lambda: clock[0])


def test_calls_above_the_limit_wait_until_the_next_minute(tmp_path: Path) -> None:
    clock = [START]
    limit = _limit(tmp_path, clock)
    assert [limit.take("anna", "status", 2) for _ in range(3)] == [0, 0, 50]
    assert limit.take("ben", "status", 2) == 0  # every account counts on its own
    clock[0] = START + timedelta(minutes=1)
    assert limit.take("anna", "status", 2) == 0


def _stored() -> list[tuple[str, str, int, int]]:
    from app.platform.models import ApiCall  # noqa: PLC0415 - Django is set up

    return list(
        ApiCall.objects.order_by("account").values_list("account", "command", "minute", "calls")
    )


def test_the_counts_live_in_the_rack_cache_and_are_saved(tmp_path: Path) -> None:
    """DAT-14: no call writes the database; the thread saves, and a restart loads them back."""
    clock = [START]
    limit = _limit(tmp_path, clock)
    for _ in range(3):
        limit.take("anna", "status", 5)
    assert _stored() == []  # counted in the cache only
    other_worker = CallLimit(lambda: clock[0])
    assert other_worker.take("anna", "status", 3) == 50  # the fourth call, in another process
    limit.save()
    other_worker.save()
    minute = int(START.timestamp()) // 60
    assert _stored() == [("anna", "status", minute, 4)]  # the larger count stays
    from django.core.cache import caches  # noqa: PLC0415 - set up

    caches["default"].clear()  # a new container starts with an empty cache
    assert CallLimit(lambda: clock[0]).load() == 1
    assert limit.take("anna", "status", 4) == 50  # the fifth call still counts


def test_a_failing_cache_fails_the_call_and_the_database_never_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DAT-18: the program counts in the rack cache or not at all."""
    clock = [START]
    limit = _limit(tmp_path, clock)

    def broken(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr("app.platform.cache_shards._Shard.add", broken)
    with pytest.raises(CacheError):
        limit.take("anna", "status", 2)
    limit.save()
    assert _stored() == []


def test_a_count_the_cache_dropped_meanwhile_is_counted_again(tmp_path: Path) -> None:
    """The entry went between `add` and `incr`, as when the cache made room: added once more."""
    clock = [START]
    limit = _limit(tmp_path, clock)
    from django.core.cache import caches  # noqa: PLC0415 - set up

    cache = cast("RackCache", caches["default"])
    incr = cache.incr
    dropped: list[str] = []

    def once_missing(key: str, delta: int = 1, version: int | None = None) -> int:
        if not dropped:
            dropped.append(key)
            raise ValueError(f"Key '{key}' not found.")
        return incr(key, delta, version)

    cache.incr = once_missing  # type: ignore[method-assign]  # the test replaces the method
    assert limit.take("anna", "status", 2) == 0
    assert dropped
    assert cache.get(f"count:calls:{int(START.timestamp()) // 60}:status:anna") == 1


def test_counts_the_database_refuses_stay_for_the_next_save_and_it_says_so_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    clock = [START]
    limit = _limit(tmp_path, clock)
    limit.take("anna", "status", 5)

    def refused(*_args: object, **_kwargs: object) -> None:
        raise DatabaseError("database_failed", detail="database is locked")

    monkeypatch.setattr("app.platform.call_limit.retrying", refused)
    limit.save()
    limit.save()
    assert [record.msg for record in events.records].count(Event.CALL_COUNTS_FAILED) == 1
    monkeypatch.undo()
    limit.save()
    assert _stored() == [("anna", "status", int(START.timestamp()) // 60, 1)]
    monkeypatch.setattr("app.platform.call_limit.retrying", refused)
    limit.take("anna", "status", 5)
    limit.save()
    assert [record.msg for record in events.records].count(Event.CALL_COUNTS_FAILED) == 2  # again


def test_counts_the_cache_no_longer_holds_are_not_kept_while_the_database_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """During a long refusal only the counts the cache still has wait, not every minute."""
    from django.core.cache import caches  # noqa: PLC0415 - set up by `_limit`

    clock = [START]
    limit = _limit(tmp_path, clock)
    limit.take("anna", "status", 5)
    clock[0] = START + timedelta(minutes=1)
    limit.take("anna", "status", 5)
    caches["default"].delete(f"count:calls:{int(START.timestamp()) // 60}:status:anna")  # ended

    def refused(*_args: object, **_kwargs: object) -> None:
        raise DatabaseError("database_failed", detail="database is locked")

    monkeypatch.setattr("app.platform.call_limit.retrying", refused)
    limit.save()
    assert limit.waiting == 1  # the minute the cache still counts
    monkeypatch.undo()
    limit.save()
    assert _stored() == [("anna", "status", int(clock[0].timestamp()) // 60, 1)]
    assert limit.waiting == 0


def test_a_request_sent_again_counts_once_however_often_it_runs(tmp_path: Path) -> None:
    """The count lies outside the request's transaction: a lost commit must not count twice."""
    clock = [START]
    limit = _limit(tmp_path, clock)
    for _try in range(3):  # the steward sends it again after a commit that lost
        with once.scope(7):
            assert limit.take("anna", "status", 1) == 0
    with once.scope(8):
        assert limit.take("anna", "status", 1) == 50  # another request: one too many
