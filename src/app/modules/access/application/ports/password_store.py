"""Port of the access module: where the password hash is kept (UI-03)."""

from typing import Protocol


class PasswordStore(Protocol):
    """The salted hash of the one password; never the password itself (SEC-09)."""

    def stored(self) -> str | None:
        """Returns the stored hash, `None` if no password is set yet."""
        ...

    def store(self, password: str) -> None:
        """Hashes the password and replaces the stored hash."""
        ...

    def matches(self, password: str) -> bool:
        """Tells whether the password fits the stored hash; `False` if none is stored."""
        ...
