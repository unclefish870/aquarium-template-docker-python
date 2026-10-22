"""The backup module: backup, verify, list, restore, clean-up and schedule (BAK).

Building block `backup`, kept unless the user refuses it (BLK-04). The backup before a migration
(DAT-04) and the safety backup before a restore use the same `CreateBackup`. The names below are
the public interface (ARC-04).
"""

from app.modules.backup.application.ports.backup_ports import (
    ArchiveStore,
    DataSource,
    Maintenance,
    RunningJobs,
    Snapshot,
)
from app.modules.backup.application.scheduler import BackupScheduler
from app.modules.backup.application.use_cases.create_backup import CreateBackup
from app.modules.backup.application.use_cases.restore_backup import RestoreBackup
from app.modules.backup.application.use_cases.show_backups import ListBackups, VerifyBackup
from app.modules.backup.domain.archive import (
    BackupDamagedError,
    BackupInfo,
    BackupList,
    BackupName,
    BackupNotFoundError,
    BackupReport,
    Manifest,
    ManifestFile,
    RestoreReport,
    VerifyReport,
)
from app.modules.backup.domain.retention import Keep
from app.modules.backup.domain.schedule import next_run, parse_time

__all__ = [
    "ArchiveStore",
    "BackupDamagedError",
    "BackupInfo",
    "BackupList",
    "BackupName",
    "BackupNotFoundError",
    "BackupReport",
    "BackupScheduler",
    "CreateBackup",
    "DataSource",
    "Keep",
    "ListBackups",
    "Maintenance",
    "Manifest",
    "ManifestFile",
    "RestoreBackup",
    "RestoreReport",
    "RunningJobs",
    "Snapshot",
    "VerifyBackup",
    "VerifyReport",
    "next_run",
    "parse_time",
]
