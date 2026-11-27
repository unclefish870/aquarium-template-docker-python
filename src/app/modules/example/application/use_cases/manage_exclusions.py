"""Use cases `dir`, `new` and `del exclusion`: the patterns `run checksum` leaves out.

They are the reference for a program's own data (DAT-03): the use cases speak to a port, the
adapter keeps the rows in `/config/program.sqlite`, and the catalog offers the same commands to
the CLI, the API, the MCP server and the web interface.
"""

from collections.abc import Callable
from datetime import datetime

from app.kernel.paging import cut, position
from app.kernel.requester import Requester
from app.modules.example.application.ports.exclusion_store import ExclusionStore
from app.modules.example.domain.exclusion import (
    Exclusion,
    ExclusionExistsError,
    ExclusionList,
    ExclusionNotFoundError,
    ExclusionReport,
    check_name,
    check_pattern,
)


class ListExclusions:
    """`dir exclusion`: every exclusion by name.

    Args:
        store: The exclusions.
    """

    def __init__(self, store: ExclusionStore) -> None:
        self._store = store

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> ExclusionList:
        """Runs `dir exclusion`.

        Raises:
            InvocationError: The cursor is not valid.
        """
        start = position(after, str)
        found = self._store.page(
            None if limit is None else limit + 1, None if start is None else str(start[0])
        )
        return ExclusionList(*cut(found, limit, lambda exclusion: (exclusion.name,)))


class CreateExclusion:
    """`new exclusion <name> <pattern>`.

    Args:
        store: The exclusions.
        now: The current time, with time zone.
    """

    def __init__(self, store: ExclusionStore, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def __call__(
        self, name: str, pattern: str, *, requester: Requester, dry_run: bool = False
    ) -> ExclusionReport:
        """Runs `new exclusion`; the account that asks is kept as its owner.

        Raises:
            InvocationError: The name or the pattern is not valid (exit code 2).
            ExclusionExistsError: The name is taken.
        """
        check_name(name)
        check_pattern(pattern)
        exclusion = Exclusion(name, pattern, requester.account, self._now().replace(microsecond=0))
        if dry_run:
            if self._store.get(name) is not None:
                raise ExclusionExistsError("exclusion_exists", exclusion=name)
            return ExclusionReport(exclusion)
        return ExclusionReport(self._store.add(exclusion), changed=True)


class DeleteExclusion:
    """`del exclusion <name>`.

    Args:
        store: The exclusions.
    """

    def __init__(self, store: ExclusionStore) -> None:
        self._store = store

    def __call__(self, name: str, *, dry_run: bool = False) -> ExclusionReport:
        """Runs `del exclusion`.

        Raises:
            ExclusionNotFoundError: There is none of this name.
        """
        current = self._store.get(name)
        if current is None:
            raise ExclusionNotFoundError("exclusion_not_found", exclusion=name)
        if dry_run:
            return ExclusionReport(current, removed=True)
        self._store.remove(name)
        return ExclusionReport(current, changed=True, removed=True)


class ForgetAccountExclusions:
    """Clears `owner` on exclusions created by a deleted account (DAT-03).

    Registered with `DeleteAccount` in `bootstrap.py` as the reference for a program module
    cleaning up its account references across the database boundary.

    Args:
        store: The exclusions.
    """

    name = "example.exclusions"

    def __init__(self, store: ExclusionStore) -> None:
        self._store = store

    def forget_account(self, name: str) -> int:
        """Clears the owner of every exclusion owned by `name`; returns how many changed."""
        return self._store.forget_owner(name)
