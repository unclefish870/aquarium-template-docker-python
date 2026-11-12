"""The transfer module: every upload and download over HTTP, also of large files (DAT-01).

Uploads come in pieces after the tus protocol and continue after a broken connection; downloads
are sent as streams and continue with `Range`. What a file is for, a purpose decides: a module
registers it in bootstrap.py with who may use it, its limits and what happens with the file, and
`transfer` stays as it is. Backups are the first purpose. Every list of the catalog exports as a
CSV file through the purpose `export` (`export <object>`). The names below are the public
interface (ARC-04).
"""

from app.modules.transfer.application.ports.transfer_ports import (
    Download,
    DownloadPurpose,
    ExportStore,
    Readable,
    TakenFile,
    Uploading,
    UploadPurpose,
    UploadStore,
)
from app.modules.transfer.application.use_cases.downloads import OpenDownload, OpenedDownload
from app.modules.transfer.application.use_cases.exports import ExportList, Page, Pages, TidyExports
from app.modules.transfer.application.use_cases.uploads import (
    AppendToUpload,
    CancelUpload,
    PurposeNotFoundError,
    Purposes,
    ShowUpload,
    StartUpload,
    TidyUploads,
)
from app.modules.transfer.domain.exports import EXPORT, KEEP_MINUTES, ExportReport
from app.modules.transfer.domain.ranges import ByteRange, RangeNotSatisfiableError, entity_tag
from app.modules.transfer.domain.uploads import (
    SETUP,
    TUS_EXTENSIONS,
    TUS_VERSION,
    Access,
    Caller,
    PurposeNotAllowedError,
    Upload,
    UploadBusyError,
    UploadInvalidError,
    UploadNotFoundError,
    UploadOffsetError,
    UploadState,
    UploadTooLargeError,
    parse_metadata,
)

__all__ = [
    "EXPORT",
    "KEEP_MINUTES",
    "SETUP",
    "TUS_EXTENSIONS",
    "TUS_VERSION",
    "Access",
    "AppendToUpload",
    "ByteRange",
    "Caller",
    "CancelUpload",
    "Download",
    "DownloadPurpose",
    "ExportList",
    "ExportReport",
    "ExportStore",
    "OpenDownload",
    "OpenedDownload",
    "Page",
    "Pages",
    "PurposeNotAllowedError",
    "PurposeNotFoundError",
    "Purposes",
    "RangeNotSatisfiableError",
    "Readable",
    "ShowUpload",
    "StartUpload",
    "TakenFile",
    "TidyExports",
    "TidyUploads",
    "Upload",
    "UploadBusyError",
    "UploadInvalidError",
    "UploadNotFoundError",
    "UploadOffsetError",
    "UploadPurpose",
    "UploadState",
    "UploadStore",
    "UploadTooLargeError",
    "Uploading",
    "entity_tag",
    "parse_metadata",
]
