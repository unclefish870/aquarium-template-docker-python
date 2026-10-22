"""Adapter: dumps of the SQLite databases as CSV (DAT-06, FMT-08)."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.kernel.paths import AppPaths
from app.modules.system.domain.dump import DumpedTable, DumpReport
from app.platform.database import Database, dump_tables
from app.platform.reference import mark_built  # aquarium:block reference-db


class SqliteDumper:
    """Dumps the user database, and the attached reference database if there is one.

    Args:
        database: The user database, with the reference database attached if there is one.
        paths: The program paths.
        now: The current time, with time zone; names the dump folder.
    """

    def __init__(self, database: Database, paths: AppPaths, now: Callable[[], datetime]) -> None:
        self._database = database
        self._paths = paths
        self._now = now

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
        )
        return DumpReport(folder, tables, written=False)

    def write(self, *, reference: bool) -> DumpReport:
        """Writes the CSV files; a dump folder is new for every dump."""
        folder = self._folder(reference=reference)
        databases = self._databases(folder, reference=reference)
        counts = dump_tables(self._database, [(schema, place) for _, schema, place in databases])
        # aquarium:begin block reference-db
        if reference:  # the seeds and the database agree now
            mark_built(self._paths.reference_db, self._paths.migrations / "reference", folder)
        # aquarium:end block reference-db
        tables = tuple(
            DumpedTable(name, table, rows, place / f"{table}.csv")
            for name, schema, place in databases
            for (counted, table), rows in counts.items()
            if counted == schema
        )
        return DumpReport(folder, tables, written=True)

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
        databases = [("user", "main", folder / "user")]
        # aquarium:begin block reference-db
        if self._database.attached:
            databases.append(("reference", "reference", folder / "reference"))
        # aquarium:end block reference-db
        return databases
