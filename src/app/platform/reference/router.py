"""Which database each app's models use (DAT-03): the reference app has its own, read only."""

from typing import Any

LABEL = "reference"
ALIAS = "reference"
# The alias a build writes the new reference database through (platform/reference).
BUILD = "reference_build"


class ReferenceRouter:
    """The reference app reads and migrates in its own database; every other app in `default`."""

    def db_for_read(self, model: type[Any], **_hints: object) -> str | None:
        """The reference database for the reference app's models."""
        return ALIAS if model._meta.app_label == LABEL else None

    def db_for_write(self, model: type[Any], **_hints: object) -> str | None:
        """The same as for reading; the read-only connection refuses every write."""
        return ALIAS if model._meta.app_label == LABEL else None

    def allow_relation(self, first: Any, second: Any, **_hints: object) -> bool | None:
        """No relation between the two databases."""
        return bool((first._meta.app_label == LABEL) == (second._meta.app_label == LABEL))

    def allow_migrate(self, db: str, app_label: str, **_hints: object) -> bool:
        """The reference app only where a build writes it; the others only in `default`."""
        if app_label == LABEL:
            return db == BUILD
        return db not in {ALIAS, BUILD}
