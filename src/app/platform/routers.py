"""Which database each app's models use (DAT-03): one router for every alias.

- `default`, the core database (`/config/core.sqlite`): the program's frame, the platform, the
  accounts, the jobs and schedules, the settings, Django's own apps.
- `program`, the program database (`/config/program.sqlite`): every app whose `AppConfig` derives
  from `ProgramApp` (platform/apps.py), the data of the program built on the template.
- `reference`: the reference database, read only; a build writes it through `reference_build`.

No relation crosses two databases, and each app is migrated only in its own one. Django records
every migration in every database it migrates, also those it skipped there: so whether a file is
up to date is told from its `django_migrations` alone (platform/django_setup.py). Django is
imported only inside the functions: `serve` (PID 1) reads the names here and loads no Django.
"""

from typing import Any

CORE = "default"
PROGRAM = "program"
REFERENCE = "reference"  # aquarium:block reference-db
# The alias a build writes the new reference database through (platform/reference).
REFERENCE_BUILD = "reference_build"  # aquarium:block reference-db
# The database of each installed app, once asked: routing runs at every query.
_ROUTED: dict[str, str] = {}


def database_of(app_label: str) -> str:
    """The alias of the database that holds an app's tables."""
    # aquarium:begin block reference-db
    if app_label == REFERENCE:
        return REFERENCE
    # aquarium:end block reference-db
    if app_label in _ROUTED:
        return _ROUTED[app_label]
    from django.apps import apps  # noqa: PLC0415 - Django is set up when it routes

    from app.platform.apps import ProgramApp  # noqa: PLC0415

    try:
        config = apps.get_app_config(app_label)
    except LookupError:  # not installed (yet) in this process
        return CORE
    alias = _ROUTED[app_label] = PROGRAM if isinstance(config, ProgramApp) else CORE
    return alias


class DatabaseRouter:
    """Sends every app to its database; the read-only connection refuses writes to `reference`."""

    def db_for_read(self, model: type[Any], **_hints: object) -> str:
        """The database of the model's app."""
        return database_of(model._meta.app_label)

    def db_for_write(self, model: type[Any], **_hints: object) -> str:
        """The same as for reading."""
        return database_of(model._meta.app_label)

    def allow_relation(self, first: Any, second: Any, **_hints: object) -> bool:
        """Only between models of the same database."""
        return database_of(first._meta.app_label) == database_of(second._meta.app_label)

    def allow_migrate(self, db: str, app_label: str, **_hints: object) -> bool:
        """Each app only in its own database; the reference app only where a build writes it."""
        # aquarium:begin block reference-db
        if app_label == REFERENCE:
            return db == REFERENCE_BUILD
        # aquarium:end block reference-db
        return db == database_of(app_label)
