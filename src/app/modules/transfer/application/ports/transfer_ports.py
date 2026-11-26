"""Ports of the transfer module: where uploads wait, and the purposes that take or give files.

A purpose is the extension point for every module, the template's and an agent's: it names who
may use it, how large a file may be and which endings it takes, and what happens with the file.
bootstrap.py registers it; `transfer` itself never changes for a new one.
"""

from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, BinaryIO, Protocol

from app.modules.transfer.domain.uploads import Access, Caller, Upload, UploadState


class Readable(Protocol):
    """Where the bytes of a piece come from, such as the body of a request."""

    def read(self, size: int, /) -> bytes:
        """Reads up to `size` bytes; fewer, or none, when the source ends."""
        ...


@dataclass(frozen=True, slots=True)
class TakenFile:
    """A complete upload, handed to its purpose.

    Attributes:
        name: The file name the browser sent; checked by the purpose before it uses it.
        size: The size in bytes.
        path: Where it lies on /config; the purpose moves or reads it, and what is left is
            removed afterwards.
        owner: Who uploaded it (`Caller.owner`).
        sha256: Computes the SHA-256 of the whole file, hexadecimal, by reading it once more. Only
            for a purpose that takes the file without copying it (a rename on the same volume)
            and needs a checksum; a purpose that writes the file through the file gateway takes the
            checksum from that writing, and a backup checks its own signature instead.
    """

    name: str
    size: int
    path: Path
    owner: str
    sha256: Callable[[], str]


@dataclass(frozen=True, slots=True)
class UploadPurpose:
    """What may be uploaded for one purpose, and who takes the file.

    Attributes:
        name: The purpose's name in the API, such as `backup`.
        access: Who may use it.
        take: Takes the complete file and answers what the browser learns, such as the name of
            the backup; raises an `AppError` when the file does not fit, and the upload fails
            with its message.
        max_bytes: The largest file; `None` leaves only `transfer.max_upload_gb`.
        suffixes: The file endings it takes, lower case; empty takes any.
        setup: Also on the page of the first setup, before any account exists.
    """

    name: str
    access: Access
    take: Callable[[TakenFile], Mapping[str, str]]
    max_bytes: int | None = None
    suffixes: tuple[str, ...] = ()
    setup: bool = False


@dataclass(frozen=True, slots=True)
class Download:
    """A file to download.

    Attributes:
        name: The file name the browser saves it under.
        size: The size in bytes.
        modified: When it last changed, for `Last-Modified` and the `ETag`.
        read: Opens the file positioned at `start`; the caller reads up to `end` (exclusive,
            `None` to the end) and no further.
        sent: Called once the last byte of the file was sent, such as to remove a file that is
            fetched only once; `None` when nothing follows a download.
    """

    name: str
    size: int
    modified: datetime
    read: Callable[[int, int | None], AbstractContextManager[BinaryIO]]
    sent: Callable[[], None] | None = None


@dataclass(frozen=True, slots=True)
class DownloadPurpose:
    """What may be downloaded for one purpose.

    Attributes:
        name: The purpose's name in the API, such as `backup`.
        access: Who may use it.
        open: Finds the file by its key, such as the backup's name, for the caller; raises a
            `NotFoundError` when there is none, or none for this caller.
        command: The catalog command whose right opens a purpose of `Access.ADMIN` to a role
            other than `admin`, such as `dir_backup` for the backups: whoever may list them may
            download them, also through an access from outside (UI-18).
    """

    name: str
    access: Access
    open: Callable[[str, Caller], Download]
    command: str | None = None


class UploadStore(Protocol):
    """The uploads that are not finished, and the results of finished ones, on /config."""

    def create(self, upload: Upload) -> None:
        """Records a new upload with no bytes yet.

        Raises:
            AdapterError: `config_volume_full`, the whole file does not fit beside the reserve.
        """
        ...

    def state(self, upload_id: str) -> UploadState | None:
        """Where the upload stands; `None` if there is none."""
        ...

    def append(self, upload_id: str, offset: int, piece: Readable, size: int) -> int:
        """Appends `size` bytes from `piece` at `offset`, all of them or none; returns the offset.

        The caller holds the upload (`Uploading`).

        Raises:
            UploadOffsetError: The upload does not stand at `offset`, or `piece` ended early.
            AdapterError: The piece cannot be written; nothing of it is kept.
        """
        ...

    def taken(self, upload: Upload) -> TakenFile:
        """The complete file, for its purpose."""
        ...

    def finish(self, upload_id: str, result: Mapping[str, str]) -> None:
        """Keeps the purpose's answer and removes what is left of the file."""
        ...

    def remove(self, upload_id: str) -> None:
        """Removes the upload with its bytes; a missing one is fine."""
        ...

    def older_than(self, moment: datetime) -> Iterable[str]:
        """The uploads that last changed before `moment`, finished or not."""
        ...


class Uploading(Protocol):
    """Holds an upload while one request appends to it, across the web interface's processes."""

    def __call__(self, upload_id: str) -> AbstractContextManager[None]:
        """Holds it while the block runs.

        Raises:
            UploadBusyError: Another request holds it.
        """
        ...


class ExportStore(Protocol):
    """The exported CSV files on /config, each waiting for the account that exported it."""

    def writing(self, owner: str | None, name: str) -> AbstractContextManager[IO[bytes]]:
        """A new file of the owner, written atomically; the terminal's owner is `None`.

        Raises:
            AdapterError: `config_volume_full`, or it cannot be written.
        """
        ...

    def size(self, owner: str | None, name: str) -> int:
        """The size of a written file in bytes."""
        ...

    def download(self, owner: str, name: str) -> Download:
        """A file of the owner to send; once sent whole it is removed.

        Raises:
            NotFoundError: The owner has no such file, or it was removed meanwhile.
        """
        ...

    def take(self, owner: str | None, name: str) -> AbstractContextManager[BinaryIO]:
        """Opens a file of the owner to read it whole, and removes it afterwards.

        The file is removed when the block ends without an error, and kept for another try
        otherwise.

        Raises:
            NotFoundError: The owner has no such file.
        """
        ...

    def older_than(self, moment: datetime) -> int:
        """Removes every file written, or last fetched, before `moment`; returns how many."""
        ...
