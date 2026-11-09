"""Use cases `export setting` and `import setting` (FMT-07): settings as an XML document.

A document holds the value in effect of every setting for every subject of the scopes it covers,
so that another installation, or another Aquarium variant, takes over how this one works. Values
from the environment count as well; secrets are never settings and never in a document.
"""

import logging
from collections.abc import Callable, Sequence
from datetime import datetime

from app.kernel.events import Event
from app.kernel.settings import Scope
from app.modules.system.application.ports.settings_transfer import (
    SettingsDocuments,
    SettingsTransfer,
)
from app.modules.system.domain.setting import (
    ChangedValue,
    SettingsExport,
    SettingsImport,
    StoredValue,
)

logger = logging.getLogger(__name__)

_STAMP = "%Y-%m-%dT%H-%M-%SZ"


class ExportSettings:
    """`export setting [--scope <scope>] [--name <file>]`.

    Args:
        settings: The stored settings.
        documents: The documents in /data/exports.
        now: The current time, in UTC.
    """

    def __init__(
        self,
        settings: SettingsTransfer,
        documents: SettingsDocuments,
        now: Callable[[], datetime],
    ) -> None:
        self._settings = settings
        self._documents = documents
        self._now = now

    def __call__(
        self, *, scope: str | None = None, name: str | None = None, dry_run: bool = False
    ) -> SettingsExport:
        """Writes the values in effect of the scope, or of every scope, as a new document.

        Raises:
            InvocationError: The name is no plain file name ending in `.xml`.
            AdapterError: A document of the name exists, or it cannot be written.
        """
        name = name or f"settings-{self._now().strftime(_STAMP)}.xml"
        path = self._documents.path(name)
        known = self._settings.scopes()
        scopes: tuple[Scope, ...] = tuple(s for s in known if scope is None or s == scope)
        values = tuple(
            value
            for each in scopes
            for subject in self._settings.subjects(each)
            for value in self._settings.effective(each, subject)
        )
        if dry_run:
            return SettingsExport(path, len(values), written=False)
        delivered = self._documents.write(name, values)
        logger.info(Event.SETTINGS_EXPORTED, extra={"file": str(path), "values": len(values)})
        return SettingsExport(path, len(values), written=True, waiting=not delivered)


class ImportSettings:
    """`import setting <file>`: stores the values of a document, after a dry run.

    Args:
        settings: The stored settings.
        documents: The documents in /data/exports.
    """

    def __init__(self, settings: SettingsTransfer, documents: SettingsDocuments) -> None:
        self._settings = settings
        self._documents = documents

    def __call__(self, name: str, *, dry_run: bool = False) -> SettingsImport:
        """Checks every value and stores those that may be stored, in one change.

        Values for an unknown setting, scope, role or account, or that the definition refuses,
        are left out and named; they never stop the others.

        Raises:
            InvocationError: The name is no plain file name ending in `.xml`.
            NotFoundError: There is no such document.
            ConfigError: It is no valid settings document.
        """
        path = self._documents.path(name)
        accepted, skipped = self._settings.check(self._documents.read(name))
        changes = self._changes(accepted)
        if dry_run:
            return SettingsImport(path, len(accepted), changes, skipped, changed=False)
        changed = self._settings.load(accepted)
        logger.info(
            Event.SETTINGS_IMPORTED,
            extra={"file": str(path), "values": len(accepted), "skipped": len(skipped)},
        )
        return SettingsImport(path, len(accepted), changes, skipped, changed=changed > 0)

    def _changes(self, values: Sequence[StoredValue]) -> tuple[ChangedValue, ...]:
        """The values that differ from those in effect for their subject."""
        now: dict[tuple[str, str, str], str] = {}
        for scope, subject in dict.fromkeys((v.scope, v.subject) for v in values):
            for current in self._settings.effective(scope, subject):
                now[scope, subject, current.key] = current.value
        return tuple(
            ChangedValue(value, now.get((value.scope, value.subject, value.key), ""))
            for value in values
            if now.get((value.scope, value.subject, value.key)) != value.value
        )
