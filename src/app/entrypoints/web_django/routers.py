"""The database router (UI-04): models name their database, everything else is Django's own.

A model with the class attribute `database` lives in that database and is never migrated by
Django; its schema comes from the SQL migrations (E130).
"""

from django.db.models import Model


class Router:
    """Sends each model to its database; only Django's own database is migrated."""

    def db_for_read(self, model: type[Model], **_hints: object) -> str | None:
        """The model's database, `None` for Django's own."""
        return _database(model)

    def db_for_write(self, model: type[Model], **_hints: object) -> str | None:
        """The model's database, `None` for Django's own."""
        return _database(model)

    def allow_migrate(self, db: str, _app_label: str, **_hints: object) -> bool:
        """Django migrates only its own database."""
        return db == "default"


def _database(model: type[Model]) -> str | None:
    database = getattr(model, "database", None)
    return database if isinstance(database, str) else None
