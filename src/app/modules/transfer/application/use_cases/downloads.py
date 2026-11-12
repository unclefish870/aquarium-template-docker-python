"""Use case of downloads: find the file of a purpose and the range the browser asks for."""

import logging
from dataclasses import dataclass

from app.kernel.events import Event
from app.modules.transfer.application.ports.transfer_ports import Download
from app.modules.transfer.application.use_cases.uploads import Purposes
from app.modules.transfer.domain.ranges import ByteRange, entity_tag, requested_range
from app.modules.transfer.domain.uploads import Caller

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OpenedDownload:
    """A file to send, whole or in part.

    Attributes:
        file: The file.
        part: The range to send; `None` sends the whole file.
        tag: The file's `ETag`.
    """

    file: Download
    part: ByteRange | None
    tag: str


class OpenDownload:
    """Finds the file a purpose gives for a key, and the range of it to send.

    Args:
        purposes: The registered purposes.
    """

    def __init__(self, purposes: Purposes) -> None:
        self._purposes = purposes

    def __call__(
        self,
        caller: Caller,
        purpose: str,
        key: str,
        *,
        wanted: str | None = None,
        if_range: str | None = None,
    ) -> OpenedDownload:
        """Returns the file and its range.

        Args:
            caller: Who asks.
            purpose: The purpose's name.
            key: What the purpose names the file by, such as a backup's name.
            wanted: The `Range` header, if the browser continues a download.
            if_range: The `If-Range` header: the range counts only while the file still has
                this `ETag`; otherwise the whole file is sent.

        Raises:
            PurposeNotFoundError, PurposeNotAllowedError: See `Purposes.download`.
            NotFoundError: The purpose has no such file.
            RangeNotSatisfiableError: The range lies outside the file.
        """
        file = self._purposes.download(purpose, caller).open(key, caller)
        tag = entity_tag(file.size, file.modified)
        part = requested_range(wanted if if_range in {None, tag} else None, file.size)
        logger.info(
            Event.DOWNLOAD_STARTED,
            extra={
                "purpose": purpose,
                "file": file.name,
                "start": 0 if part is None else part.start,
                "size": file.size,
                "user": caller.owner,
            },
        )
        return OpenedDownload(file, part, tag)
