"""What a process keeps in its memory, and the versions that keep every process current (DAT-18).

Every request needs the stored settings, its session and the signed-in account. A process keeps
the settings and the accounts in its own cache (Halo 1, the blade cache: Django's cache `blade`,
platform/cache_blade.py), the sessions in the cache of the container (Halo 2, the rack cache,
platform/cache_backend.py), each under the version that was current when it was read. The blade
cache keeps JSON, never objects: each caller turns its value into JSON and back (`cached`). The
table `version` holds one counter per kind; every change raises the counter of its kind in the
same transaction, so that the next look in any process misses the cache and reads anew.
Nothing has to tell the other processes, and nothing in the cache is ever the only copy.

Within one web request the counters are read once, in one query; outside a request at every
look. Inside a transaction nothing is taken from the cache or put into it: what the transaction
reads may still be rolled back.

A restore puts an older database in place, whose counters may meet numbers that stood for other
data in this process; `jump` raises them by a random amount, so that a number never comes back.

Beside the counters of the kinds, the table holds the tokens of single records that callers change
with `If-Match` (UI-02): `settings/<scope>/<subject>`, one per subject of the stored settings, so
that two accounts changing their own preferences at once never refuse each other. A token only
says whether its record changed since a caller read it; no cache depends on it. A record without
a row has token 0.

Django is imported inside the functions: the models import `KINDS` from here.
"""

import hashlib
import secrets
import threading
from collections.abc import Callable

# Any (QUA-02): the cached value is whatever JSON holds.
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from app.platform.cache_blade import BladeCache

KINDS = ("settings", "accounts", "sessions")
"""What the counters stand for: the stored settings (FMT-07), the accounts and their sessions
(UI-04)."""
SETTINGS, ACCOUNTS, SESSIONS = KINDS
# The names of the tokens begin with this: the stored settings of one subject.
TOKENS = f"{SETTINGS}/"
# Django's cache alias of the process's own cache.
BLADE = "blade"
# The least and the most a restore adds to a counter.
_JUMP = (2**32, 2**40)


class _Request(threading.local):
    """The counters one request has read; `None` outside a request."""

    versions: dict[str, int] | None = None
    active = False


_REQUEST = _Request()


def request_started(**_signal: object) -> None:
    """Django's signal `request_started`: the counters are read at the first look."""
    _REQUEST.active = True
    _REQUEST.versions = None


def request_finished(**_signal: object) -> None:
    """Django's signal `request_finished`: the next look reads again."""
    _REQUEST.active = False
    _REQUEST.versions = None


def connect() -> None:
    """Connects the two signals; once per process, when Django is set up."""
    from django.core.signals import (  # noqa: PLC0415 - Django is set up
        request_finished as finished,
    )
    from django.core.signals import (  # noqa: PLC0415 - Django is set up
        request_started as started,
    )

    started.connect(request_started, dispatch_uid="versions_started")
    finished.connect(request_finished, dispatch_uid="versions_finished")


def current(kind: str) -> int:
    """The counter of a kind as the database says now, or as this request read it.

    Raises:
        DatabaseError: The database cannot be read.
    """
    from django.db import connection  # noqa: PLC0415 - Django is set up

    if connection.in_atomic_block or not _REQUEST.active:
        return _read()[kind]
    if _REQUEST.versions is None:
        _REQUEST.versions = _read()
    return _REQUEST.versions[kind]


def in_transaction() -> bool:
    """Whether this thread works inside a transaction on the core database.

    What a transaction reads may still be rolled back: nothing of it goes into a cache that
    outlives it (platform/live_settings.py).
    """
    from django.db import connection  # noqa: PLC0415 - Django is set up

    return bool(connection.in_atomic_block)


def latest(kind: str) -> int:
    """The counter of a kind as the database says now, also inside a request."""
    return _read()[kind]


def cached[T](kind: str, key: str, build: Callable[[], object], restore: Callable[[Any], T]) -> T:
    """The value under `key` as of the current version of its kind; built once per version.

    The process's cache keeps JSON (platform/cache_blade.py): `build` returns what JSON holds,
    `restore` turns it back, such as a list into a tuple. Inside a transaction the value goes the
    same way, without the cache, so that a caller always gets the same form.

    Args:
        kind: The kind whose changes make the value old, one of `KINDS`.
        key: Names the value within its kind.
        build: Reads the value from the database, in a form JSON holds.
        restore: Makes the caller's value of the JSON (Any, QUA-02: whatever JSON holds).

    Returns:
        The value, made anew from JSON each time.
    """
    from django.db import connection  # noqa: PLC0415 - Django is set up

    from app.platform.cache_blade import copy  # noqa: PLC0415 - imports Django

    if connection.in_atomic_block:
        return restore(copy(build()))
    # The key holds names users chose (a role's); its digest keeps the cache's key short and plain.
    name = f"{kind}:{current(kind)}:{hashlib.sha256(key.encode()).hexdigest()}"
    return restore(blade().get_or_compute(name, build, None))


def blade() -> BladeCache:
    """The process's own cache (platform/cache_blade.py), Django's cache `BLADE`."""
    from django.core.cache import caches  # noqa: PLC0415 - Django is set up

    return cast("BladeCache", caches[BLADE])


def raise_version(kind: str) -> int:
    """Raises the counter of a kind, as part of the change that called it.

    Returns:
        The new value.
    """
    from django.db import connection  # noqa: PLC0415 - Django is set up

    from app.platform.orm import translated  # noqa: PLC0415 - imports Django

    _REQUEST.versions = None
    with translated(), connection.cursor() as cursor:
        # Raw SQL: the ORM cannot return the new value of an update.
        cursor.execute(
            "UPDATE version SET value = value + 1 WHERE name = %s RETURNING value", [kind]
        )
        row = cursor.fetchone()
    return -1 if row is None else int(row[0])


def token(name: str) -> int:
    """The token of one record (`TOKENS`), always read from the database; 0 without a row.

    Raises:
        DatabaseError: The database cannot be read.
    """
    from app.platform.models import Version  # noqa: PLC0415 - Django is set up
    from app.platform.orm import translated  # noqa: PLC0415 - Django is set up

    with translated():
        found = Version.objects.filter(name=_token_name(name)).values_list("value", flat=True)
        return int(found.first() or 0)


def raise_token(name: str) -> int:
    """Raises the token of one record, as part of the change that called it.

    Returns:
        The new value.
    """
    from django.db import connection  # noqa: PLC0415 - Django is set up

    from app.platform.orm import translated  # noqa: PLC0415 - imports Django

    with translated(), connection.cursor() as cursor:
        # Raw SQL: the ORM has no upsert that returns the new value.
        cursor.execute(
            "INSERT INTO version (name, value) VALUES (%s, 1) "
            "ON CONFLICT (name) DO UPDATE SET value = value + 1 RETURNING value",
            [_token_name(name)],
        )
        row = cursor.fetchone()
    return -1 if row is None else int(row[0])


def drop_token(name: str) -> None:
    """Removes the token of a record that is gone, as part of the change that removed it."""
    from app.platform.models import Version  # noqa: PLC0415 - Django is set up
    from app.platform.orm import translated  # noqa: PLC0415 - Django is set up

    with translated():
        Version.objects.filter(name=_token_name(name)).delete()


def _token_name(name: str) -> str:
    if not name.startswith(TOKENS):
        raise ValueError(f"no token: {name}")
    return name


def jump() -> None:
    """Raises every counter and every token by a random amount, after a restore (BAK-04)."""
    from django.db import connection  # noqa: PLC0415 - Django is set up

    from app.platform.orm import retrying, translated  # noqa: PLC0415 - imports Django

    _REQUEST.versions = None
    low, high = _JUMP
    for attempt in retrying():
        with translated(), attempt, connection.cursor() as cursor:
            for kind in KINDS:
                step = low + secrets.randbelow(high - low)
                cursor.execute(
                    "UPDATE version SET value = value + %s WHERE name = %s", [step, kind]
                )
            step = low + secrets.randbelow(high - low)
            cursor.execute(
                "UPDATE version SET value = value + %s WHERE name LIKE %s",
                [step, f"{TOKENS}%"],
            )


def _read() -> dict[str, int]:
    from app.platform.models import Version  # noqa: PLC0415 - Django is set up
    from app.platform.orm import translated  # noqa: PLC0415 - Django is set up

    with translated():
        found = dict(Version.objects.filter(name__in=KINDS).values_list("name", "value"))
    return {kind: int(found.get(kind, -1)) for kind in KINDS}
