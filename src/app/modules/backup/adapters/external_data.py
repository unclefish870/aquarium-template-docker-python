"""Adapter: the program's own external database as the second part of a backup (BAK-02).

The relational database gateway exports and restores it
(platform/gateways/relational_gateway/backup.py). This adapter gives the export its staging folder
beside the copy of /config, in the outbox, and the manifest the size and SHA-256 of every file. A
program without an external database has none: `present` is `False`, and a backup holds /config
only.
"""

import hashlib
import secrets
import shutil
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

from app.kernel.errors import AdapterError
from app.modules.backup.adapters.local_data import STAGING_PREFIX
from app.modules.backup.application.ports.backup_ports import ExternalSnapshot
from app.modules.backup.domain.archive import ExternalPart, ManifestFile
from app.platform.gateways.relational_gateway.backup import ExternalBackup


class ExternalDatabasePart:
    """The export and restore of the external database for the backup module.

    Args:
        backup: The relational database gateway's export and restore.
        staging: Where an export is assembled: the outbox on /config, as for the files.
    """

    def __init__(self, backup: ExternalBackup, staging: Path) -> None:
        self._backup = backup
        self._staging = staging

    @property
    def present(self) -> bool:
        """Whether the program has an external database."""
        return self._backup.present

    @property
    def shown(self) -> str:
        """The database and where it is; never the user or the password."""
        return self._backup.shown

    def interrupted(self) -> str | None:
        """The backup with its state from before a restore that ended halfway, if one did."""
        return self._backup.interrupted()

    def size(self) -> int:
        """The size of its tables, as the database counts it."""
        return self._backup.size()

    @contextmanager
    def export(self) -> Iterator[ExternalSnapshot]:
        """Exports it into a staging folder, removed when the block ends."""
        folder = self._staging / f"{STAGING_PREFIX}{secrets.token_hex(4)}"
        try:
            try:
                folder.mkdir(parents=True)
                exported = self._backup.export(folder)
                files = tuple(_entry(folder, name) for name in exported.files)
            except OSError as error:  # writing on /config failed, a full disk
                raise AdapterError("backup_unwritable", folder=str(self._staging)) from error
            yield ExternalSnapshot(folder, ExternalPart(exported.revisions, files, exported.format))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def check(self, part: ExternalPart) -> None:
        """Refuses an export in another form or with migrations this version does not know."""
        self._backup.check(part.revisions, part.format)

    def restore(
        self, folder: Path, part: ExternalPart, *, safety: str
    ) -> AbstractContextManager[None]:
        """Replaces the database with the export; kept when the block ends."""
        return self._backup.restore(folder, part.revisions, part.tables, safety=safety)


def _entry(folder: Path, name: str) -> ManifestFile:
    path = folder / name
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return ManifestFile(name, path.stat().st_size, digest)
