"""Use cases of exports: a list as a CSV file to download, and the clean-up of files not fetched."""

import csv
import io
import logging
import shutil
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime, timedelta
from typing import IO

from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.transfer.application.ports.transfer_ports import ExportStore
from app.modules.transfer.domain.exports import KEEP_MINUTES, ExportReport, dialect, row

logger = logging.getLogger(__name__)

# One page of a list: its records, as `--json` shows them, and the cursor of the next page.
type Page = tuple[Sequence[Mapping[str, object]], str | None]
# Reads one page of the list with the export's filters, from the cursor on (`None`: the first), as
# the one who asks sees it: a list of one's own things shows that account's.
type Pages = Callable[[Mapping[str, object], str | None, Requester], Page]


class ExportList:
    """Writes every row of one list as a CSV file of the account that asks (`export <object>`).

    The list is read page by page with the filters of the call, as `dir <object>` reads it, and
    each page is written before the next is read, so that a long list is never held whole.

    Args:
        listing: The object of the list, such as `job`; also part of the file name.
        columns: The columns, the fields of a record (`<field>.<inner>` for a nested one).
        pages: Reads one page of the list.
        store: Where the files wait to be fetched.
        decimal: The decimal mark of the language of an account, or of the program for the
            terminal (`None`).
        program: The program's name, the start of every file name.
        now: The current time, in UTC; names the file.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the parts of an export
        self,
        listing: str,
        columns: Sequence[str],
        pages: Pages,
        store: ExportStore,
        decimal: Callable[[str | None], str],
        program: str,
        now: Callable[[], datetime],
    ) -> None:
        self._listing = listing
        self._columns = tuple(columns)
        self._pages = pages
        self._store = store
        self._decimal = decimal
        self._program = program
        self._now = now

    def __call__(
        self, *, requester: Requester, dry_run: bool = False, **filters: object
    ) -> ExportReport:
        """Writes the file, or counts its rows in a dry run.

        Args:
            requester: Who asks; the file waits for that account only.
            dry_run: Count the rows without writing.
            filters: The filters of `dir <object>`, such as `status`.

        Returns:
            The file's name, its rows and its size.
        """
        given = {name: value for name, value in filters.items() if value is not None}
        if dry_run:
            rows = sum(len(records) for records in self._records(given, requester))
            return ExportReport(self._listing, rows, None, 0)
        owner = requester.account
        name, rows = self._written(owner, given, requester)
        size = self._store.size(owner, name)
        logger.info(
            Event.LIST_EXPORTED,
            extra={"list": self._listing, "rows": rows, "file": name, "user": owner},
        )
        return ExportReport(self._listing, rows, name, size)

    def hand_over(self, report: ExportReport, target: IO[bytes], owner: str | None = None) -> None:
        """Copies an exported file to `target`, then removes it (the CLI's way, and MCP's).

        The file stays for another try when the copy fails, such as on a closed pipe.

        Args:
            report: The export's report, which names the file.
            target: Where the file goes.
            owner: The account that exported it; `None` for the terminal.
        """
        if report.file is None:
            return
        with self._store.take(owner, report.file) as source:
            shutil.copyfileobj(source, target)
            target.flush()

    def _written(
        self, owner: str | None, filters: Mapping[str, object], requester: Requester
    ) -> tuple[str, int]:
        """Writes the file under a name not taken yet; returns the name and the rows."""
        decimal = self._decimal(owner)
        moment = self._now().strftime("%Y-%m-%dT%H-%M-%SZ")
        number = 1
        while True:
            suffix = f"-{number}" if number > 1 else ""
            name = f"{self._program}-{self._listing}-{moment}{suffix}.csv"
            try:
                with self._store.writing(owner, name) as file:
                    return name, self._write(file, filters, decimal, requester)
            except FileExistsError:
                number += 1

    def _write(
        self, file: IO[bytes], filters: Mapping[str, object], decimal: str, requester: Requester
    ) -> int:
        shape = dialect(decimal)
        text = io.TextIOWrapper(file, encoding="utf-8-sig", newline="")
        writer = csv.writer(text, delimiter=shape.delimiter, lineterminator="\n")
        writer.writerow(self._columns)
        rows = 0
        for records in self._records(filters, requester):
            writer.writerows(row(record, self._columns, shape) for record in records)
            rows += len(records)
        text.flush()
        text.detach()
        return rows

    def _records(
        self, filters: Mapping[str, object], requester: Requester
    ) -> Iterator[Sequence[Mapping[str, object]]]:
        after: str | None = None
        while True:
            records, after = self._pages(filters, after, requester)
            yield records
            if after is None:
                return


class TidyExports:
    """Removes exported files nobody fetched for `KEEP_MINUTES` (DAT-17).

    Args:
        store: Where the files wait.
        now: The current time.
    """

    def __init__(self, store: ExportStore, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def __call__(self) -> int:
        """Removes them; returns how many."""
        return self._store.older_than(self._now() - timedelta(minutes=KEEP_MINUTES))
