"""Use case `migrate external`: the external database to the revisions of this version (DAT-13)."""

from app.modules.system.application.ports.external_schema import ExternalSchema
from app.modules.system.domain.external_db import ExternalMigrationReport


class MigrateExternal:
    """Applies the pending migrations of the external database, or names them in a dry run.

    The start does the same when `external_db.migrate` is `start`; the command is the way for
    `command`, and for a database that was away at the start.

    Args:
        schema: The tables of the external database.
    """

    def __init__(self, schema: ExternalSchema) -> None:
        self._schema = schema

    def __call__(self, *, dry_run: bool = False) -> ExternalMigrationReport:
        """Runs `migrate external`.

        Args:
            dry_run: Name the pending revisions without applying them.

        Returns:
            The revisions, and whether they were applied.

        Raises:
            ExternalDatabaseMissingError: No external database is set up (exit code 3).
            ExternalDatabaseUnavailableError: It cannot be reached (exit code 4).
            UnsupportedVersionError: It comes from a newer version (exit code 6).
        """
        if dry_run:
            return ExternalMigrationReport(self._schema.shown, self._schema.pending(), False)
        return ExternalMigrationReport(self._schema.shown, self._schema.upgrade(), True)
