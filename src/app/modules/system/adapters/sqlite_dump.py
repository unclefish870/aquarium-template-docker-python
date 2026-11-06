"""Adapter: dumps of the SQLite databases as CSV (DAT-06, FMT-08)."""

import re
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.kernel.paths import AppPaths
from app.modules.system.domain.dump import DumpedTable, DumpReport
from app.platform.database import Database, Secrets, dump_tables
from app.platform.reference import mark_built  # aquarium:block reference-db

# The name of a dump folder; the clean-up removes nothing else in /data/dumps.
_DUMP_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z(-\d+)?")


class SqliteDumper:
    """Dumps the program database, and the attached reference database if there is one.

    Args:
        database: The program database, with the reference database attached if there is one.
        paths: The program paths.
        now: The current time, with time zone; names the dump folder.
        keep: How many of the newest dumps the clean-up keeps (`dump.keep`, DAT-17).
        secrets: Tables a dump leaves out and columns it masks (SEC-05).
    """

    def __init__(
        self,
        database: Database,
        paths: AppPaths,
        now: Callable[[], datetime],
        keep: int,
        secrets: Secrets | None = None,
    ) -> None:
        self._database = database
        self._paths = paths
        self._now = now
        self._keep = keep
        self._secrets = secrets or Secrets()

    @property
    def development(self) -> bool:
        """Whether the program runs from the repository."""
        return self._paths.development

    def plan(self, *, reference: bool) -> DumpReport:
        """Returns the files and row counts a dump would write."""
        folder = self._folder(reference=reference)
        tables = tuple(
            DumpedTable(name, table, self._database.count(table, schema), place / f"{table}.csv")
            for name, schema, place in self._databases(folder, reference=reference)
            for table in self._database.tables(schema)
            if table not in self._secrets.tables
        )
        return DumpReport(folder, tables, written=False)

    def write(self, *, reference: bool) -> DumpReport:
        """Writes the CSV files; a dump folder is new for every dump."""
        folder = self._folder(reference=reference)
        databases = self._databases(folder, reference=reference)
        targets = [(schema, place) for _, schema, place in databases]
        counts = dump_tables(self._database, targets, self._secrets)
        # aquarium:begin block reference-db
        if reference:  # the seeds and the database agree now
            mark_built(self._paths.reference_db, folder)
        # aquarium:end block reference-db
        tables = tuple(
            DumpedTable(name, table, rows, place / f"{table}.csv")
            for name, schema, place in databases
            for (counted, table), rows in counts.items()
            if counted == schema
        )
        if not reference:
            self.prune()
        return DumpReport(folder, tables, written=True)

    def prune(self) -> int:
        """Removes all but the newest `keep` dumps; after each dump and in the upkeep (DAT-17).

        Returns:
            How many dumps were removed.
        """
        try:
            found = [p for p in self._paths.dumps.iterdir() if _DUMP_FOLDER.fullmatch(p.name)]
        except FileNotFoundError:
            return 0
        found.sort(key=lambda folder: (folder.stat().st_mtime, folder.name), reverse=True)
        for folder in found[self._keep :]:
            shutil.rmtree(folder, ignore_errors=True)
        return len(found[self._keep :])

    def _folder(self, *, reference: bool) -> Path:
        # aquarium:begin block reference-db
        if reference:
            return self._paths.seed
        # aquarium:end block reference-db
        folder = self._paths.dumps / self._now().strftime("%Y-%m-%dT%H-%M-%SZ")
        number = 1
        while folder.with_name(f"{folder.name}-{number}" if number > 1 else folder.name).exists():
            number += 1
        return folder.with_name(f"{folder.name}-{number}") if number > 1 else folder

    def _databases(self, folder: Path, *, reference: bool) -> list[tuple[str, str, Path]]:
        """The databases to dump: name, schema and target folder."""
        # aquarium:begin block reference-db
        if reference:
            return [("reference", "reference", folder)]
        # aquarium:end block reference-db
        databases = [("program", "main", folder / "program")]
        # aquarium:begin block reference-db
        if self._database.attached:
            databases.append(("reference", "reference", folder / "reference"))
        # aquarium:end block reference-db
        return databases
