"""Port of the accounts module: the accounts with their passwords and sessions (UI-04)."""

from typing import Protocol

from app.modules.accounts.domain.account import AccountSummary, SignOut


class AccountStore(Protocol):
    """The accounts; the passwords are hashed by the store and never come back (SEC-09)."""

    def accounts(
        self, *, after: str | None = None, limit: int | None = None
    ) -> tuple[AccountSummary, ...]:
        """Returns the accounts by name.

        Args:
            after: Only accounts whose name sorts after this one, for the next page.
            limit: At most this many.
        """
        ...

    def get(self, name: str) -> AccountSummary | None:
        """Returns one account, `None` if it does not exist."""
        ...

    def check_password(self, name: str, password: str) -> None:
        """Checks a new password against the password rules.

        Raises:
            DomainError: The password is too short, too common, only digits or too close to the
                name (`password_invalid`).
        """
        ...

    def create(self, name: str, password: str, *, admin: bool) -> AccountSummary:
        """Creates an account with a checked password.

        Raises:
            DomainError: The name is taken (`account_exists`).
        """
        ...

    def set_password(self, name: str, password: str) -> None:
        """Replaces the password of an existing account."""
        ...

    def end_sessions(self, name: str, keep: str | None = None, *, reason: SignOut) -> int:
        """Signs the account out everywhere except in the session `keep`.

        Each ended session keeps `reason` until it expires, so that its browser can tell why.

        Returns:
            How many sessions were ended.
        """
        ...

    def delete(self, name: str) -> None:
        """Deletes an account and everything that belongs to it, its sessions too."""
        ...
