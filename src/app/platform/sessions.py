"""Django's sessions in the database, read from the container's shared cache (DAT-18, SEC-08).

Django's `cached_db`: a session is written to the core database and to the shared cache
(platform/cache_backend.py), and read from the cache while it is there, so that a signed-in
request reads no session from the database. Every web worker sees the same cache: signing out in
one counts at once in the others.

Django's own `cached_db` takes a cache that fails as an empty one and logs it; here a failing cache
fails the request (DAT-18): the program works with the cache or not at all.

A session's entry names the version `sessions` (platform/versions.py). A change of sessions
outside Django's own session store, such as ending an account's sessions after a new password,
raises it: a command run in a container of its own does not reach this container's cache, but its
version in the database.

Django writes a session in a transaction of its own; it runs in `retrying()` here, so that a
conflict with another writer runs it again instead of ending the request (DAT-11).
"""

from typing import Any, cast

from django.conf import settings
from django.contrib.sessions.backends import cached_db, db
from django.core.cache import caches

from app.platform.orm import retrying
from app.platform.versions import SESSIONS, current, latest


class SessionStore(cached_db.SessionStore):
    """`cached_db`, whose cache entries change with the version `sessions`."""

    @property
    def cache_key_prefix(self) -> str:  # a class attribute in Django
        """The start of every entry's name, with the version of the sessions."""
        return f"session:{current(SESSIONS)}:"

    def load(self) -> dict[str, Any]:
        """The session from the cache, else from the database into the cache.

        Raises:
            CacheError: The cache failed.
        """
        store: Any = self  # Any (QUA-02): Django's inner parts are not in the stubs
        cache = caches[settings.SESSION_CACHE_ALIAS]
        data = cache.get(self.cache_key)
        if data is not None:
            return cast("dict[str, Any]", data)
        stored = store._get_session_from_db()
        if not stored:
            return {}
        decoded = self.decode(stored.session_data)
        cache.set(self.cache_key, decoded, self.get_expiry_age(expiry=stored.expire_date))
        return decoded

    async def aload(self) -> dict[str, Any]:
        """`load` for an asynchronous view."""
        store: Any = self  # Any (QUA-02): Django's inner parts are not in the stubs
        cache = caches[settings.SESSION_CACHE_ALIAS]
        key = await self.acache_key()
        data = await cache.aget(key)
        if data is not None:
            return cast("dict[str, Any]", data)
        stored = await store._aget_session_from_db()
        if not stored:
            return {}
        decoded = self.decode(stored.session_data)
        await cache.aset(key, decoded, await self.aget_expiry_age(expiry=stored.expire_date))
        return decoded

    def save(self, must_create: bool = False) -> None:
        """Writes the session to the database, run again after a conflict, then to the cache.

        Raises:
            CacheError: The cache failed.
        """
        store: Any = self  # Any (QUA-02): Django's inner parts are not in the stubs
        for attempt in retrying():
            with attempt:
                db.SessionStore.save(self, must_create)
        caches[settings.SESSION_CACHE_ALIAS].set(
            self.cache_key, store._session, self.get_expiry_age()
        )

    async def asave(self, must_create: bool = False) -> None:
        """`save` for an asynchronous view, as Django's, without its leniency to the cache."""
        store: Any = self  # Any (QUA-02): Django's inner parts are not in the stubs
        await db.SessionStore.asave(self, must_create)
        await caches[settings.SESSION_CACHE_ALIAS].aset(
            await self.acache_key(), store._session, await self.aget_expiry_age()
        )

    def delete(self, session_key: str | None = None) -> None:
        """Removes the session, also the entry another worker made since the version moved.

        A request reads the version once; when another process raised it meanwhile, a parallel
        request of the same session may have cached it under the new one.
        """
        key = session_key if session_key is not None else self.session_key
        super().delete(session_key)
        if key is not None:
            caches[settings.SESSION_CACHE_ALIAS].delete(f"session:{latest(SESSIONS)}:{key}")
