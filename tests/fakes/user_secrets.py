"""Fake of the store of the users' secrets (block `user-secrets`): entries in memory (ARC-06)."""

from datetime import datetime

from app.kernel.errors import NotFoundError
from app.modules.vault import OpenedSecret, StoredSecret


class InMemoryUserSecrets:
    """The entries as the adapter keeps them; `unreadable` stands for a lost key.

    Args:
        *users: The users the program has.
    """

    def __init__(self, *users: str) -> None:
        self.users = set(users)
        self.entries: dict[tuple[str, str], tuple[str | None, str, datetime]] = {}
        self.unreadable: set[tuple[str, str]] = set()

    def known(self, user: str) -> bool:
        """Whether the program has this user."""
        return user in self.users

    def secrets(self, user: str) -> tuple[StoredSecret, ...]:
        """The user's entries, by name."""
        found = (self.find(owner, name) for owner, name in sorted(self.entries) if owner == user)
        return tuple(entry for entry in found if entry is not None)

    def find(self, user: str, name: str) -> StoredSecret | None:
        """One entry of the user."""
        if (user, name) not in self.entries:
            return None
        login, _secret, changed = self.entries[user, name]
        return StoredSecret(user, name, login, changed, (user, name) not in self.unreadable)

    def open(self, user: str, name: str) -> OpenedSecret | None:
        """The login name and secret; `None` without an entry or a readable one."""
        if (user, name) not in self.entries or (user, name) in self.unreadable:
            return None
        login, secret, _changed = self.entries[user, name]
        return OpenedSecret(login, secret)

    def save(self, user: str, name: str, *, login: str | None, secret: str, now: datetime) -> None:
        """Stores the entry, new or in place of the one before."""
        if user not in self.users:
            raise NotFoundError("account_unknown", user=user)
        self.entries[user, name] = (login, secret, now)
        self.unreadable.discard((user, name))

    def delete(self, user: str, name: str) -> bool:
        """Removes the entry; `False` when there was none."""
        return self.entries.pop((user, name), None) is not None
