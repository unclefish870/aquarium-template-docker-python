"""What a command changed, value by value, for the audit log (LOG-14)."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class Change:
    """One value a command changed.

    Attributes:
        subject: What the value belongs to, for example `log.level` or `user anna ui.theme`.
        before: The value before, in text form; `None` when the command created it.
        after: The value after; `None` when the command removed it.
    """

    subject: str
    before: str | None
    after: str | None


@runtime_checkable
class ReportsChanges(Protocol):
    """A result that names the values its command changed, before and after.

    The method has its own name, so that a result field such as `changes` never matches.
    """

    def audit_changes(self) -> tuple[Change, ...]:
        """Returns the changed values; empty for a dry run or when nothing changed."""
        ...
