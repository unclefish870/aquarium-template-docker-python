"""The backup module: backup, verify, list, restore and clean-up (BAK).

Its schedule is a preset entry of the schedules (DAT-16, BAK-06), not a part of this module.

Building block `backup`, kept unless the user refuses it (BLK-04). The backup before a migration
(DAT-04) and the safety backup before a restore use the same `CreateBackup`. The names below are
the public interface (ARC-04).
"""

from app.modules.backup.application.ports.backup_ports import (
    ArchiveFile,
    ArchiveStore,
    ComparedFiles,
    DataSource,
    ExternalData,
    ExternalSnapshot,
    Maintenance,
    OwnKey,
    RestoreCheck,
    RunningJobs,
    Snapshot,
)
from app.modules.backup.application.use_cases.create_backup import CreateBackup, DeliverBackups
from app.modules.backup.application.use_cases.restore_backup import RestoreBackup
from app.modules.backup.application.use_cases.show_backups import ListBackups, VerifyBackup
from app.modules.backup.domain.archive import (
    ArchiveCheck,
    ArchiveHeader,
    BackupCheck,
    BackupDamagedError,
    BackupInfo,
    BackupList,
    BackupName,
    BackupNotFoundError,
    BackupOtherKeyError,
    BackupReport,
    ExternalPart,
    Manifest,
    ManifestFile,
    RestoreFinding,
    RestoreReport,
    VerifyReport,
)

__all__ = [
    "ArchiveCheck",
    "ArchiveFile",
    "ArchiveHeader",
    "ArchiveStore",
    "BackupCheck",
    "BackupDamagedError",
    "BackupInfo",
    "BackupList",
    "BackupName",
    "BackupNotFoundError",
    "BackupOtherKeyError",
    "BackupReport",
    "ComparedFiles",
    "CreateBackup",
    "DataSource",
    "DeliverBackups",
    "ExternalData",
    "ExternalPart",
    "ExternalSnapshot",
    "ListBackups",
    "Maintenance",
    "Manifest",
    "ManifestFile",
    "OwnKey",
    "RestoreBackup",
    "RestoreCheck",
    "RestoreFinding",
    "RestoreReport",
    "RunningJobs",
    "Snapshot",
    "VerifyBackup",
    "VerifyReport",
]
