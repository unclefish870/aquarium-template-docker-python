"""The example module: the reference for a business module (ARC-08), building block `example`.

It lists and shows files below the allowed roots and demonstrates domain, use case, port, adapter,
fake and contract test. Its purpose `files` (module `transfer`) uploads to `/data/files` and
downloads from there, the reference for uploads and downloads of a program. Its task `checksum`
(`run checksum`) is the reference for a job, a tool adapter and data protection; it needs the
blocks jobs, tool-adapter and data-protection. Its exclusions (`new`, `dir`, `del exclusion`)
are the reference for a program's own data: a table in `/config/program.sqlite` (DAT-03). Its
kept runs (`dir checksum-run`) are the reference for a table in the external database, its foreign
catalogue for reading a database another system owns (DAT-13, block example-db). Its settings
`ExampleSettings` (`example.<name>`) are the reference for a module's settings. The setup step
removes it (SET-03). The names below are its public interface (ARC-04).
"""

from app.modules.example.application.ports.change_guard import ChangeGuard
from app.modules.example.application.ports.checksummer import Checksummer
from app.modules.example.application.ports.exclusion_store import ExclusionStore
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.foreign_catalog import ForeignCatalog
from app.modules.example.application.ports.run_history import RunHistory
from app.modules.example.application.settings import ExampleSettings
from app.modules.example.application.use_cases.checksum_files import ChecksumFiles
from app.modules.example.application.use_cases.checksum_runs import (
    ListChecksumRuns,
    RecordChecksumRun,
)
from app.modules.example.application.use_cases.list_files import ListFiles
from app.modules.example.application.use_cases.manage_exclusions import (
    CreateExclusion,
    DeleteExclusion,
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
from app.modules.example.domain.file_entry import (
    FileEntry,
    FileList,
    FileMissingError,
    SavedFile,
    SortKey,
)

__all__ = [
    "CatalogEntry",
    "ChangeGuard",
    "ChecksumFiles",
    "ChecksumRun",
    "ChecksumRunList",
    "Checksummer",
    "CreateExclusion",
    "DeleteExclusion",
    "ExampleSettings",
    "Exclusion",
    "ExclusionExistsError",
    "ExclusionList",
    "ExclusionNotFoundError",
    "ExclusionReport",
    "ExclusionStore",
    "FileEntry",
    "FileList",
    "FileMissingError",
    "FileStore",
    "FileToSend",
    "ForeignCatalog",
    "ForeignTableInvalidError",
    "ListChecksumRuns",
    "ListExclusions",
    "ListFiles",
    "OpenFile",
    "RecordChecksumRun",
    "RunHistory",
    "SaveFile",
    "SavedFile",
    "ShowFile",
    "SortKey",
]
