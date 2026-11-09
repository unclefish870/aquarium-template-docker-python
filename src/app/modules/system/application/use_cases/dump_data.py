"""Use case `dump`: the databases as CSV (DAT-06)."""

import logging

from app.kernel.errors import BlockedError
from app.kernel.events import Event
from app.modules.system.application.ports.data_dump import DataDumper
from app.modules.system.domain.dump import DumpReport

logger = logging.getLogger(__name__)


class DumpData:
    """Writes every database to a new dump folder, or the reference data back to the seeds.

    Args:
        dumper: The databases.
    """

    def __init__(self, dumper: DataDumper) -> None:
        self._dumper = dumper

    def __call__(self, *, reference: bool = False, dry_run: bool = False) -> DumpReport:
        """Runs `dump` or `dump --reference`.

        Args:
            reference: Write the reference data back to reference/seed (development only, DAT-09).
            dry_run: Show the files and row counts without writing.

        Returns:
            The files with their row counts.

        Raises:
            BlockedError: `--reference` outside the repository, where there are no seeds to write.
        """
        if reference and not self._dumper.development:
            raise BlockedError("dump_reference_development_only")
        if dry_run:
            return self._dumper.plan(reference=reference)
        report = self._dumper.write(reference=reference)
        logger.info(
            Event.DUMP_WRITTEN,
            extra={
                "folder": str(report.folder),
                "tables": len(report.tables),
                "rows": sum(table.rows for table in report.tables),
            },
        )
        return report
