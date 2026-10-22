"""The protection module: originals kept before a change, the undo log, `undo job` (DAT-12).

Building block `data-protection`. A task makes a change reversible through its own `ChangeGuard`
port, which `ProtectChange` fulfils; bootstrap.py wires them. The names below are the public
interface (ARC-04).
"""

from app.modules.protection.application.ports.undo_log import JobHolder, Originals, UndoLog
from app.modules.protection.application.use_cases.protect_change import ProtectChange
from app.modules.protection.application.use_cases.undo_job import UndoJob
from app.modules.protection.domain.change import Change, JobStillRunningError, UndoReport

__all__ = [
    "Change",
    "JobHolder",
    "JobStillRunningError",
    "Originals",
    "ProtectChange",
    "UndoJob",
    "UndoLog",
    "UndoReport",
]
