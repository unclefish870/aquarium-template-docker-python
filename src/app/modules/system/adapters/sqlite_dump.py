"""Adapter: dumps of the SQLite databases as CSV (DAT-06, FMT-08)."""

import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.kernel.paths import AppPaths
from app.modules.system.domain.dump import DumpedTable, DumpReport
from app.platform.config_files import ConfigFiles
from app.platform.database import Database, Secrets, dump_tables
from app.platform.reference import mark_built  # aquarium:block reference-db

# The name of a dump folder; the clean-up removes nothing else in /config/dumps.
_DUMP_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z(-\d+)?")


class SqliteDumper:
    """Dumps the core and the program database, and the reference database if there is one.

    Each database is read in a transaction of its own: there is none across two files.

    Args:
        database: The core database, with the reference database attached if there is one.
        paths: The program paths.
        now: The current time, with time zone; names the dump folder.
        keep: How many of the newest dumps the clean-up keeps (`dump.keep`, DAT-17).
        secrets: Tables a dump leaves out and columns it masks (SEC-05).
        files: The writer of the config volume, which holds the dumps.
        program: The program database.
    """

    def __init__(  # noqa: PLR0913 - the parts of a dump
        self,
        database: Database,
        paths: AppPaths,
        now: Callable[[], datetime],
        keep: int,
        secrets: Secrets | None = None,
        *,
        files: ConfigFiles,
        program: Database,
    ) -> None:
        self._database = database
        self._program = program
        self._paths = paths
        self._files = files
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
            DumpedTable(name, table, database.count(table, schema), place / f"{table}.csv")
            for name, database, schema, place in self._databases(folder, reference=reference)
            for table in database.tables(schema)
            if table not in self._secrets.tables
        )
        return DumpReport(folder, tables, written=False)

    def write(self, *, reference: bool) -> DumpReport:
        """Writes the CSV files; a dump folder is new for every dump."""
        folder = self._folder(reference=reference)
        tables: list[DumpedTable] = []
        for name, database, schema, place in self._databases(folder, reference=reference):
            counts = dump_tables(database, [(schema, self._writer(place))], self._secrets)
            tables += (
                DumpedTable(name, table, rows, place / f"{table}.csv")
                for (_, table), rows in counts.items()
            )
        # aquarium:begin block reference-db
        if reference:  # the seeds and the database agree now
            mark_built(self._paths.reference_db, folder)
        # aquarium:end block reference-db
        if not reference:
            self.prune()
        return DumpReport(folder, tuple(tables), written=True)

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
            self._files.remove_tree(self._files.relative(folder))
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

    def _writer(self, folder: Path) -> ConfigFiles:
        """The writer of a dump's folder; the seeds of the repository are no part of `/config`."""
        if folder.is_relative_to(self._files.root):
            return self._files.below(self._files.relative(folder))
        return ConfigFiles(folder)  # reference/seed, in the dev container only (DAT-09)

    def _databases(self, folder: Path, *, reference: bool) -> list[tuple[str, Database, str, Path]]:
        """The databases to dump: name, connection, schema and target folder."""
        core = self._database
        # aquarium:begin block reference-db
        if reference:
            return [("reference", core, "reference", folder)]
        # aquarium:end block reference-db
        databases = [
            ("core", core, "main", folder / "core"),
            ("program", self._program, "main", folder / "program"),
        ]
        # aquarium:begin block reference-db
        if core.attached:
            databases.append(("reference", core, "reference", folder / "reference"))
        # aquarium:end block reference-db
        return databases
