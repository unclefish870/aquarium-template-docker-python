"""The per-account limit of expensive API commands, in the program database (UI-18)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from app.platform.call_limit import CallLimit
from app.platform.shared_cache import SharedCache
from app.platform.shipped import CommandRow, mirror_catalog
from databases import program_database

START = datetime(2026, 10, 27, 12, 0, 10, tzinfo=UTC)


def _limit(tmp_path: Path, clock: list[datetime]) -> CallLimit:
    database = program_database(tmp_path / "program.sqlite", tmp_path / "locks")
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


def test_the_counts_live_in_the_shared_cache_and_are_saved(tmp_path: Path) -> None:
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


def test_without_a_working_cache_the_database_counts(tmp_path: Path) -> None:
    clock = [START]
    limit = _limit(tmp_path, clock)
    from django.core.cache import caches  # noqa: PLC0415 - set up

    cache = cast("SharedCache", caches["default"])
    cache.path.write_bytes(b"not a database" * 100)  # broken, and its thread opens it anew
    cache._local.__dict__.clear()
    assert [limit.take("anna", "status", 2) for _ in range(3)] == [0, 0, 50]
    assert _stored()[0][3] == 3
