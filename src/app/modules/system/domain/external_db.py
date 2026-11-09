"""The migrations of the external database, as `migrate external` reports them (DAT-13)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MigrationStep:
    """One revision of the external database.

    Attributes:
        revision: Its identifier, for example `0001`.
        message: What it changes.
    """

    revision: str
    message: str


@dataclass(frozen=True, slots=True)
class ExternalMigrationReport:
    """What `migrate external` applied, or would apply in a dry run.

    Attributes:
        database: The database and where it is; never the user or the password.
        revisions: The revisions, oldest first; none when the database was up to date.
        applied: Whether they were applied; `False` for a dry run.
    """

    database: str
    revisions: tuple[MigrationStep, ...]
    applied: bool
