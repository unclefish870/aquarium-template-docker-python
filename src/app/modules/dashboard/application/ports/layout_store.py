"""Port to the layouts of the accounts' dashboards, one record per account (DAT-07)."""

from collections.abc import Sequence
from typing import Protocol

from app.modules.dashboard.domain.layout import Dashboard, Layouts


class LayoutStore(Protocol):
    """The layouts, by account name."""

    def layouts(self, account: str) -> Layouts:
        """The account's layouts; none with version 0 while it keeps none.

        Raises:
            AppError: They cannot be read.
        """
        ...

    def keep(self, account: str, dashboards: Sequence[Dashboard], version: int) -> Layouts:
        """Replaces the account's layouts, if they still have `version`; none removes the record.

        Returns:
            The layouts as kept, with their new version.

        Raises:
            ChangedMeanwhileError: They have another version now.
            AppError: They cannot be written.
        """
        ...

    def forget(self, account: str) -> None:
        """Removes the account's layouts, whatever their version, when the account goes.

        Raises:
            AppError: They cannot be written.
        """
        ...
