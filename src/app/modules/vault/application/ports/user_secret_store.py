"""Port: where the users' secrets are kept."""

from datetime import datetime
from typing import Protocol

from app.modules.vault.domain.user_secret import OpenedSecret, StoredSecret


class UserSecretStore(Protocol):
    """The entries of every user, their secrets encrypted for the user and the entry."""

    def known(self, user: str) -> bool:
        """Whether the program has this user."""
        ...

    def secrets(self, user: str) -> tuple[StoredSecret, ...]:
        """The user's entries, by name; never a secret."""
        ...

    def find(self, user: str, name: str) -> StoredSecret | None:
        """One entry of the user; `None` while nothing is stored."""
        ...

    def open(self, user: str, name: str) -> OpenedSecret | None:
        """The login name and secret; `None` without an entry or when it cannot be decrypted."""
        ...

    def save(self, user: str, name: str, *, login: str | None, secret: str, now: datetime) -> None:
        """Stores the user's entry, new or in place of the one before.

        Raises:
            NotFoundError: The program has no such user (`account_unknown`).
        """
        ...

    def delete(self, user: str, name: str) -> bool:
        """Removes the user's entry; `False` when there was none."""
        ...
