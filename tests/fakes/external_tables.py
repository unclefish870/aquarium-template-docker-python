"""The fakes of the example's external tables (QUA-09); the contract tests keep them honest."""

from dataclasses import replace
from datetime import UTC

from app.modules.example import CatalogEntry, ChecksumRun


class InMemoryRunHistory:
    """The kept runs of `run checksum` in memory, numbered as the database numbers them."""

    def __init__(self) -> None:
        self._runs: list[ChecksumRun] = []

    def record(self, run: ChecksumRun) -> ChecksumRun:
        kept = replace(
            run,
            id=len(self._runs) + 1,
            started=run.started.astimezone(UTC),
            ended=run.ended.astimezone(UTC),
        )
        self._runs.append(kept)
        return kept

    def page(self, limit: int | None, before: int | None = None) -> tuple[ChecksumRun, ...]:
        found = [run for run in reversed(self._runs) if before is None or run.id < before]
        return tuple(found if limit is None else found[:limit])

    def forget_account(self, account: str) -> int:
        changed = 0
        for index, run in enumerate(self._runs):
            if run.account == account:
                self._runs[index] = replace(run, account=None)
                changed += 1
        return changed


class InMemoryForeignCatalog:
    """A foreign catalogue in memory, by path."""

    def __init__(self, entries: tuple[CatalogEntry, ...] = ()) -> None:
        self._entries = sorted(entries, key=lambda entry: entry.path)

    def entries(self, limit: int | None, after: str | None = None) -> tuple[CatalogEntry, ...]:
        found = [entry for entry in self._entries if after is None or entry.path > after]
        return tuple(found if limit is None else found[:limit])
