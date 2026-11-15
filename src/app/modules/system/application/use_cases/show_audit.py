"""Use case `dir audit`: the audit log for administrators (LOG-14)."""

from typing import cast

from app.kernel.paging import cut, position
from app.modules.system.application.ports.audit_trail import AuditTrail
from app.modules.system.domain.audit import AuditList, AuditWay


class ShowAudit:
    """`dir audit`: who changed what, newest first, in pages.

    Args:
        trail: The audit log.
    """

    def __init__(self, trail: AuditTrail) -> None:
        self._trail = trail

    def __call__(  # noqa: PLR0913 - one per filter
        self,
        *,
        command: str | None = None,
        user: str | None = None,
        via: str | None = None,
        access: str | None = None,
        limit: int | None = None,
        after: str | None = None,
    ) -> AuditList:
        """Returns one page of entries.

        Args:
            command: Only this command, by its key or its words, for example `del user`.
            user: Only this account's.
            via: Only those that came this way, a choice of the catalog.
            access: Only those that came through the access of this name (UI-18).
            limit: At most this many.
            after: The cursor of the page before.

        Raises:
            InvocationError: The cursor is not valid.
        """
        start = position(after, int)
        entries = self._trail.entries(
            limit=None if limit is None else limit + 1,  # one more tells whether a next page exists
            before=None if start is None else int(start[0]),
            command=None if command is None else "_".join(command.split()),
            actor=user,
            way=cast("AuditWay | None", via),
            access=access,
        )
        page, following = cut(entries, limit, lambda entry: (entry.id,))
        return AuditList(page, following)
