"""Port to the tables of the external database for `migrate external` (DAT-13)."""

from typing import Protocol

from app.modules.system.domain.external_db import MigrationStep


class ExternalSchema(Protocol):
    """The revisions of the external database against those of this version."""

    @property
    def shown(self) -> str:
        """The database and where it is, for the report."""
        ...

    def pending(self) -> tuple[MigrationStep, ...]:
        """The revisions the database lacks, oldest first, without applying them."""
        ...

    def upgrade(self) -> tuple[MigrationStep, ...]:
        """Applies them in one transaction, after a backup; returns them, oldest first."""
        ...
