"""CSV dumps of the databases, an export for people and other tools (DAT-06)."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class DumpedTable:
    """One table as one CSV file.

    Attributes:
        database: `user` or `reference`.
        table: The table.
        rows: Its number of rows.
        file: The CSV file.
    """

    database: str
    table: str
    rows: int
    file: Path


@dataclass(frozen=True, slots=True)
class DumpReport:
    """What a dump wrote, or would write in a dry run.

    Attributes:
        folder: The folder of the CSV files.
        tables: The tables, by database and name.
        written: Whether the files were written; `False` for a dry run.
    """

    folder: Path
    tables: tuple[DumpedTable, ...]
    written: bool
