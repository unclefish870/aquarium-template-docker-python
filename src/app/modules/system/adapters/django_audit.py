"""Adapter: the audit log in the core database, for reading (LOG-14)."""

from collections.abc import Sequence
from datetime import UTC
from typing import cast

from app.modules.system.domain.audit import AuditRecord, AuditValue, AuditWay
from app.platform.audit import AuditLog, Way


class DjangoAuditTrail:
    """The table `audit` through the program's own `AuditLog`, on Django's ORM.

    Args:
        log: The audit log the entry points write.
    """

    def __init__(self, log: AuditLog) -> None:
        self._log = log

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
        """Returns the newest entries that pass the filters, newest first."""
        found = self._log.latest(
            -1 if limit is None else limit,  # a negative limit is none
            before=before,
            command=command,
            actor=actor,
            way=None if way is None else Way(way),
            access=access,
        )
        return [
            AuditRecord(
                entry.id,
                entry.at.astimezone(UTC),
                entry.actor,
                entry.way.value,
                entry.command,
                cast("dict[str, AuditValue]", entry.arguments),
                entry.exit_code,
                entry.error,
                entry.changes,
                entry.access,
            )
            for entry in found
        ]
