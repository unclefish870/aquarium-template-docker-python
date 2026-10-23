"""Checks the password at login, and tells sessions apart by the password they began with."""

import hashlib

from app.modules.access.application.ports.password_store import PasswordStore


class CheckPassword:
    """Answers the login questions of the web interface (SEC-09).

    Args:
        store: The stored hash.
    """

    def __init__(self, store: PasswordStore) -> None:
        self._store = store

    def __call__(self, password: str) -> bool:
        """Tells whether the password is the stored one; `False` while none is set."""
        return self._store.matches(password)

    def is_set(self) -> bool:
        """Tells whether a password is set."""
        return self._store.stored() is not None

    def generation(self) -> str | None:
        """Returns a short value that changes with every new password, `None` while none is set.

        A session keeps it from its login; a new password ends every older session.
        """
        stored = self._store.stored()
        if stored is None:
            return None
        return hashlib.sha256(stored.encode()).hexdigest()[:16]
