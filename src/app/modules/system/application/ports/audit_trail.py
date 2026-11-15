"""Port to the audit log, for reading (LOG-14); the entry points write it."""

from collections.abc import Sequence
from typing import Protocol

from app.modules.system.domain.audit import AuditRecord, AuditWay


class AuditTrail(Protocol):
    """The entries of the audit log."""

    def entries(  # noqa: PLR0913 - one per filter
        self,
        *,
        limit: int | None,
        before: int | None = None,
        command: str | None = None,
        actor: str | None = None,
        way: AuditWay | None = None,
        access: str | None = None,
    ) -> Sequence[AuditRecord]:
        """Returns the newest entries that pass the filters, newest first.

        Args:
            limit: At most this many; `None` returns all.
            before: Only entries with a smaller ID, for the next page.
            command: Only this command key.
            actor: Only this account's.
            way: Only those that came this way.
            access: Only those that came through the access of this name.
        """
        ...
