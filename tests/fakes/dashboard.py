"""Fake of the layout store (block `dashboard`): one record per account in memory (ARC-06)."""

from collections.abc import Sequence

from app.kernel.errors import ChangedMeanwhileError
from app.modules.dashboard import Dashboard, Layouts


class InMemoryLayouts:
    """The layouts as the adapter keeps them: a version per account, a change only at it."""

    def __init__(self) -> None:
        self.kept: dict[str, Layouts] = {}

    def layouts(self, account: str) -> Layouts:
        """The account's layouts; none with version 0."""
        return self.kept.get(account, Layouts(account))

    def keep(self, account: str, dashboards: Sequence[Dashboard], version: int) -> Layouts:
        """Replaces them at `version`; none removes the record."""
        now = self.layouts(account).version
        if now != version:
            raise ChangedMeanwhileError("changed_meanwhile", version=version, current=now)
        if not dashboards:
            self.kept.pop(account, None)
            return Layouts(account)
        self.kept[account] = Layouts(account, version + 1, tuple(dashboards))
        return self.kept[account]

    def forget(self, account: str) -> None:
        """Removes the account's record."""
        self.kept.pop(account, None)
