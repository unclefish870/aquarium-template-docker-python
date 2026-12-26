"""Django's sessions in the database, read from the program's cache (DAT-18, SEC-08).

Django's `cached_db`: a session is written to the core database and to Django's cache `default`
(platform/django_setup.py), and read from the cache while it is there, so that a signed-in request
reads no session from the database. Signing out in one web worker counts at once in the others:
they share the cache, or, where each has a cache of its own, signing out raises the version
`sessions`, so that every copy misses.

Django's own `cached_db` takes a cache that fails as an empty one and logs it; here a failing cache
fails the request (DAT-18): the program works with the cache or not at all.

A session's entry names the version `sessions` (platform/versions.py). A change of sessions
outside Django's own session store, such as ending an account's sessions after a new password,
raises it: a command run in a container of its own does not reach this container's cache, but its
version in the database.

Django writes a session in a transaction of its own; it runs in `retrying()` here, so that a
conflict with another writer runs it again instead of ending the request (DAT-11).

A request that may change data runs in one transaction (platform/once_run.py), and signing in and
out are such requests: what they write to the database is not there for the other workers until
the commit, and may still roll back. So the cache never holds what a transaction wrote or read
before its commit: writing a session puts it into the cache after the commit (`on_commit`), and
reading one inside a transaction puts it there only then. Signing out removes the entry at once
and, after the commit, leaves a short mark that the session ended (`ENDED`): a worker that read
the session from the database just before the commit and puts it into the cache only now adds it
(`add`), which never replaces the mark, so that a signed-out session never comes back. A session
read as ended is like one the database no longer has: writing to it makes a new one. The
asynchronous calls run the same code in a thread, so that the same rules hold for them.
"""

# Any (QUA-02): a session holds whatever the program stored in it.
from typing import Any, cast

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib.sessions.backends import cached_db, db
from django.core.cache import caches
from django.db import transaction

# aquarium:without rack-cache from app.platform import versions
from app.platform.orm import retrying
from app.platform.routers import CORE
from app.platform.versions import SESSIONS, current, latest

# What the cache holds for a session that ended, instead of its data; no session is a string.
ENDED = "ended"
# How long the mark stays: longer than any read of the database before its cache entry is added.
ENDED_SECONDS = 60


class SessionStore(cached_db.SessionStore):
    """`cached_db`, whose cache entries change with the version `sessions`."""

    @property
    def cache_key_prefix(self) -> str:  # a class attribute in Django
        """The start of every entry's name, with the version of the sessions."""
        return f"session:{current(SESSIONS)}:"

    def load(self) -> dict[str, Any]:
        """The session from the cache, else from the database into the cache.

        Raises:
            AdapterError: The cache failed.
        """
        store: Any = self  # Any (QUA-02): Django's inner parts are not in the stubs
        cache = caches[settings.SESSION_CACHE_ALIAS]
        name = self.cache_key
        data = cache.get(name)
        if data == ENDED:  # like a session the database no longer has: a new one comes
            store._session_key = None
            return {}
        if data is not None:
            return cast("dict[str, Any]", data)
        stored = store._get_session_from_db()
        if not stored:
            return {}
        decoded = self.decode(stored.session_data)
        age = self.get_expiry_age(expiry=stored.expire_date)
        transaction.on_commit(lambda: cache.add(name, decoded, age), using=CORE)
        return decoded

    async def aload(self) -> dict[str, Any]:
        """`load` for an asynchronous view: the same rules, in a thread (`sync_to_async`)."""
        return await sync_to_async(self.load)()

    def save(self, must_create: bool = False) -> None:
        """Writes the session to the database, run again after a conflict, then to the cache.

        The cache gets it after the commit of the transaction it is written in.

        Raises:
            AdapterError: The cache failed.
        """
        store: Any = self  # Any (QUA-02): Django's inner parts are not in the stubs
        for attempt in retrying():
            with attempt:
                db.SessionStore.save(self, must_create)
        cache = caches[settings.SESSION_CACHE_ALIAS]
        name, data, age = self.cache_key, store._session, self.get_expiry_age()
        transaction.on_commit(lambda: cache.set(name, data, age), using=CORE)

    async def asave(self, must_create: bool = False) -> None:
        """`save` for an asynchronous view: the same rules, in a thread (`sync_to_async`)."""
        await sync_to_async(self.save)(must_create)

    def delete(self, session_key: str | None = None) -> None:
        """Removes the session, also the entry another worker made since the version moved.

        A request reads the version once; when another process raised it meanwhile, a parallel
        request of the same session may have cached it under the new one. After the commit both
        names hold `ENDED` for `ENDED_SECONDS`.
        """
        key = session_key if session_key is not None else self.session_key
        super().delete(session_key)
        if key is None:
            return
        cache = caches[settings.SESSION_CACHE_ALIAS]
        names = {f"session:{current(SESSIONS)}:{key}", f"session:{latest(SESSIONS)}:{key}"}
        for name in names:
            cache.delete(name)
        # aquarium:without rack-cache versions.raise_version(SESSIONS)  # each worker has copies

        def ended() -> None:
            for name in names:
                cache.set(name, ENDED, ENDED_SECONDS)

        transaction.on_commit(ended, using=CORE)

    async def adelete(self, session_key: str | None = None) -> None:
        """`delete` for an asynchronous view: the same rules, in a thread (`sync_to_async`)."""
        await sync_to_async(self.delete)(session_key)
