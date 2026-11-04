"""Port to what accounts chose for themselves (UI-08), kept as their settings (FMT-07)."""

from typing import Protocol

from app.modules.accounts.domain.account import Preferences


class PreferenceStore(Protocol):
    """The preferences of the accounts, by account name."""

    def get(self, name: str) -> Preferences:
        """Returns what applies to the account: its own choice, else its role's or the program's."""
        ...

    def put(self, name: str, preferences: Preferences) -> None:
        """Stores the account's own choice of every preference that differs from what applies."""
        ...

    def own(self, name: str) -> frozenset[str]:
        """The preferences the account chose itself: `theme`, `language`; the others it inherits."""
        ...

    def inherit(self, name: str, preference: str) -> None:
        """Removes the account's own choice of a preference; its role's or the program's applies."""
        ...

    def forget(self, name: str) -> None:
        """Removes everything the account chose, when it is deleted."""
        ...
