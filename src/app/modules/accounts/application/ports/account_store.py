"""Port of the accounts module: the accounts with their passwords and sessions (UI-04)."""

from collections.abc import Sequence
from typing import Protocol

from app.modules.accounts.domain.account import AccountSummary, PendingCleanup, SignOut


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

    def is_retired(self, name: str) -> bool:
        """Tells whether `name` belonged to a deleted account and may never be used again."""
        ...

    def check_password(self, name: str, password: str) -> None:
        """Checks a new password against the password rules.

        Raises:
            DomainError: The password is too short, too common, only digits or too close to the
                name (`password_invalid`); `problems` holds each reason.
        """
        ...

    def create(self, name: str, password: str, *, role: str, first: bool = False) -> AccountSummary:
        """Creates an account with a checked password.

        Args:
            name: The account's name.
            password: The checked password.
            role: Its role, which exists; `admin` makes it an administrator.
            first: Only while no account exists, in the same transaction as the check, so that
                of two first setups at once only one succeeds.

        Raises:
            DomainError: The name is taken (`account_exists`), belonged to a deleted account
                (`account_name_retired`), or with `first` an account exists already
                (`accounts_exist`).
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

    def delete(self, name: str, cleanups: Sequence[str] = ()) -> None:
        """Deletes an account and retires its name in the same transaction so it is never reused.

        Args:
            name: The account.
            cleanups: The module cleanups still to run for it, kept in the same transaction
                (DAT-03), so that a process that ends before they ran loses none.
        """
        ...

    def unclean(self, name: str | None = None, most: int = 100) -> tuple[PendingCleanup, ...]:
        """Deleted accounts whose cleanups have not all run, oldest first; of one name or all."""
        ...

    def cleaned(self, name: str, cleanup: str) -> None:
        """Records that one cleanup ran for a deleted account."""
        ...


class AccountCleanup(Protocol):
    """What a module registers to clear its references when an account is deleted (DAT-03).

    Accounts live in the core database; tables in `program.sqlite` or an external database name
    an account by text, without a foreign key. Each module with such tables registers a use case
    here so that `del user` clears or anonymizes those references.
    """

    @property
    def name(self) -> str:
        """Identifies this cleanup in logs, errors and the report, for example `example`."""
        ...

    def forget_account(self, name: str) -> int:
        """Clears or removes references to the deleted account; returns how many rows changed."""
        ...
