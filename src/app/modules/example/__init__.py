"""The example module: the reference for a business module (ARC-08), building block `example`.

It lists and shows files below the allowed roots and demonstrates domain, use case, port, adapter,
fake and contract test. Its purpose `files` (module `transfer`) uploads to `/data/files` and
downloads from there, the reference for uploads and downloads of a program. Its task `checksum`
(`run checksum`) is the reference for a job, a tool adapter (platform/tools.py) and data
protection (module `protection`). Its exclusions (`new`, `dir`, `del exclusion`) are the
reference for a program's own data: a table in `/config/program.sqlite` (DAT-03). Its
kept runs (`dir checksum-run`) are the reference for a table in the external database, its foreign
catalog for reading a database another system owns (DAT-13, block example-db). Its settings
`ExampleSettings` (`example.<name>`) are the reference for a module's settings. Its recorded
checksums and `check file` are the reference for state that fits together with `/data` (BAK-08).
`archive file` is the reference for a job a person approves first, `PendingApproval` for a request
that is data of the program (DAT-10). The setup step removes it (SET-03). The names below are its
public interface (ARC-04).
"""

from app.modules.example.application.ports.approval_store import ApprovalStore
from app.modules.example.application.ports.change_guard import ChangeGuard
from app.modules.example.application.ports.checksummer import Checksummer
from app.modules.example.application.ports.exclusion_store import ExclusionStore
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.fingerprint_store import FingerprintStore
from app.modules.example.application.ports.foreign_catalog import ForeignCatalog
from app.modules.example.application.ports.run_history import RunHistory
from app.modules.example.application.settings import ExampleSettings
from app.modules.example.application.use_cases.archive_file import MoveFileToArchive
from app.modules.example.application.use_cases.check_after_restore import CheckAfterRestore
from app.modules.example.application.use_cases.check_file import CheckFile
from app.modules.example.application.use_cases.checksum_files import ChecksumFiles
from app.modules.example.application.use_cases.checksum_runs import (
    ForgetAccountRuns,
    ListChecksumRuns,
    RecordChecksumRun,
)
from app.modules.example.application.use_cases.decide_approval import DecideApproval
from app.modules.example.application.use_cases.list_files import ListFiles
from app.modules.example.application.use_cases.manage_exclusions import (
    CreateExclusion,
    DeleteExclusion,
    ForgetAccountExclusions,
    ListExclusions,
)
from app.modules.example.application.use_cases.show_file import ShowFile
from app.modules.example.application.use_cases.transfer_files import (
    FileToSend,
    OpenFile,
    SaveFile,
)
from app.modules.example.domain.catalog_entry import CatalogEntry, ForeignTableInvalidError
from app.modules.example.domain.checksum_run import ChecksumRun, ChecksumRunList
from app.modules.example.domain.exclusion import (
    Exclusion,
    ExclusionExistsError,
    ExclusionList,
    ExclusionNotFoundError,
    ExclusionReport,
)
from app.modules.example.domain.file_check import (
    CheckStatus,
    FileCheck,
    FileFingerprint,
    FilesAgainstRecords,
)
from app.modules.example.domain.file_entry import (
    FileArchived,
    FileEntry,
    FileList,
    FileMissingError,
    SavedFile,
    SortKey,
)
from app.modules.example.domain.pending_approval import (
    ENDED_KEEP,
    ApprovalExpiredError,
    ApprovalMove,
    ApprovalNotFoundError,
    ApprovalNotWaitingError,
    ApprovalState,
    PendingApproval,
)

__all__ = [
    "ENDED_KEEP",
    "ApprovalExpiredError",
    "ApprovalMove",
    "ApprovalNotFoundError",
    "ApprovalNotWaitingError",
    "ApprovalState",
    "ApprovalStore",
    "CatalogEntry",
    "ChangeGuard",
    "CheckAfterRestore",
    "CheckFile",
    "CheckStatus",
    "ChecksumFiles",
    "ChecksumRun",
    "ChecksumRunList",
    "Checksummer",
    "CreateExclusion",
    "DecideApproval",
    "DeleteExclusion",
    "ExampleSettings",
    "Exclusion",
    "ExclusionExistsError",
    "ExclusionList",
    "ExclusionNotFoundError",
    "ExclusionReport",
    "ExclusionStore",
    "FileArchived",
    "FileCheck",
    "FileEntry",
    "FileFingerprint",
    "FileList",
    "FileMissingError",
    "FileStore",
    "FileToSend",
    "FilesAgainstRecords",
    "FingerprintStore",
    "ForeignCatalog",
    "ForeignTableInvalidError",
    "ForgetAccountExclusions",
    "ForgetAccountRuns",
    "ListChecksumRuns",
    "ListExclusions",
    "ListFiles",
    "MoveFileToArchive",
    "OpenFile",
    "PendingApproval",
    "RecordChecksumRun",
    "RunHistory",
    "SaveFile",
    "SavedFile",
    "ShowFile",
    "SortKey",
]
