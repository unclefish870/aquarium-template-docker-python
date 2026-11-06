"""Django's sessions in the database, read from the container's shared cache (DAT-18, SEC-08).

Django's `cached_db`: a session is written to the program database and to the shared cache
(platform/shared_cache.py), and read from the cache while it is there, so that a signed-in request
reads no session from the database. Every web worker sees the same cache: signing out in one
counts at once in the others.

A session's entry names the version `sessions` (platform/versions.py). A change of sessions
outside Django's own session store, such as ending an account's sessions after a new password,
raises it: a command run in a container of its own does not reach this container's cache, but its
version in the database.
"""

from django.conf import settings
from django.contrib.sessions.backends import cached_db
from django.core.cache import caches

from app.platform.versions import SESSIONS, current, latest


class SessionStore(cached_db.SessionStore):
    """`cached_db`, whose cache entries change with the version `sessions`."""

    @property
    def cache_key_prefix(self) -> str:  # a class attribute in Django
        """The start of every entry's name, with the version of the sessions."""
        return f"session:{current(SESSIONS)}:"

    def delete(self, session_key: str | None = None) -> None:
        """Removes the session, also the entry another worker made since the version moved.

        A request reads the version once; when another process raised it meanwhile, a parallel
        request of the same session may have cached it under the new one.
        """
        key = session_key if session_key is not None else self.session_key
        super().delete(session_key)
        if key is not None:
            caches[settings.SESSION_CACHE_ALIAS].delete(f"session:{latest(SESSIONS)}:{key}")
