"""Port to what accounts chose for themselves (UI-08), kept as their settings (FMT-07).

An account changes its preferences with `set <key> <value> --user <itself>` (module system); this
port only reads them and removes them with the account.
"""

from typing import Protocol

from app.modules.accounts.domain.account import Preferences


class PreferenceStore(Protocol):
    """The preferences of the accounts, by account name."""

    def get(self, name: str) -> Preferences:
        """Returns what applies to the account: its own choice, else its role's or the program's."""
        ...

    def forget(self, name: str) -> None:
        """Removes everything the account chose, when it is deleted."""
        ...
