"""The example module: the reference for a business module (ARC-08), building block `example`.

It lists and shows files below the allowed roots and demonstrates domain, use case, port, adapter,
fake and contract test. Its task `checksum` (`run checksum`) is the reference for a job, a tool
adapter and data protection; it needs the blocks jobs, tool-adapter and data-protection. The setup
step removes it (SET-03). The names below are its public interface (ARC-04).
"""

from app.modules.example.application.ports.change_guard import ChangeGuard
from app.modules.example.application.ports.checksummer import Checksummer
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.use_cases.checksum_files import ChecksumFiles
from app.modules.example.application.use_cases.list_files import ListFiles
from app.modules.example.application.use_cases.show_file import ShowFile
from app.modules.example.domain.file_entry import FileEntry, FileList, FileMissingError, SortKey

__all__ = [
    "ChangeGuard",
    "ChecksumFiles",
    "Checksummer",
    "FileEntry",
    "FileList",
    "FileMissingError",
    "FileStore",
    "ListFiles",
    "ShowFile",
    "SortKey",
]
