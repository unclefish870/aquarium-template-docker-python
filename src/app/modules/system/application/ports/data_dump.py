"""Port to the databases for `dump` (DAT-06)."""

from typing import Protocol

from app.modules.system.domain.dump import DumpReport


class DataDumper(Protocol):
    """Writes the databases as CSV files."""

    @property
    def development(self) -> bool:
        """Whether the program runs from the repository, where the seeds can be written."""
        ...

    def plan(self, *, reference: bool) -> DumpReport:
        """Returns what `write` would write, without writing anything."""
        ...

    def write(self, *, reference: bool) -> DumpReport:
        """Writes the CSV files.

        Args:
            reference: Write the reference data back to the seeds instead of dumping every
                database to the dumps folder (DAT-09).

        Returns:
            What was written.
        """
        ...
