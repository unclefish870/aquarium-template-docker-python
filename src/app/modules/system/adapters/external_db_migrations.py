"""The tables of the external database through Alembic, for `migrate external` (DAT-13)."""

from collections.abc import Callable

from app.modules.system.domain.external_db import MigrationStep
from app.platform.gateways.relational_gateway.migration import ExternalMigrations, Revision


class ExternalDatabaseSchema:
    """`migrate external` on the relational database gateway's migrations.

    Args:
        migrations: The migrations of the external database.
        before: Makes the backup before revisions are applied to tables that exist (DAT-04).
    """

    def __init__(self, migrations: ExternalMigrations, before: Callable[[], object]) -> None:
        self._migrations = migrations
        self._before = before

    @property
    def shown(self) -> str:
        """The database and where it is; never the user or the password."""
        return self._migrations.shown

    def pending(self) -> tuple[MigrationStep, ...]:
        """The revisions the database lacks, oldest first."""
        return _steps(self._migrations.pending())

    def upgrade(self) -> tuple[MigrationStep, ...]:
        """Applies them in one transaction, after the backup."""
        return _steps(self._migrations.upgrade(self._before))


def _steps(revisions: tuple[Revision, ...]) -> tuple[MigrationStep, ...]:
    return tuple(MigrationStep(revision.id, revision.message) for revision in revisions)
