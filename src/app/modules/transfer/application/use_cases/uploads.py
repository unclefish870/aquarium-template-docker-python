"""Use cases of uploads: announce, show, append a piece, cancel, clean up (tus 1.0.0)."""

import logging
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import PurePosixPath

from app.kernel.errors import AppError, NotFoundError
from app.kernel.events import Event
from app.modules.transfer.application.ports.transfer_ports import (
    DownloadPurpose,
    Readable,
    Uploading,
    UploadPurpose,
    UploadStore,
)
from app.modules.transfer.domain.uploads import (
    Access,
    Caller,
    PurposeNotAllowedError,
    Upload,
    UploadInvalidError,
    UploadNotFoundError,
    UploadState,
    check_length,
    check_piece,
    check_suffix,
    checked_id,
    new_upload_id,
)

logger = logging.getLogger(__name__)

# The longest file name an upload may announce.
_NAME_MAXIMUM = 255


class PurposeNotFoundError(NotFoundError):
    """No module registered a purpose of this name."""


class Purposes:
    """The registered purposes, by name; each checks who may use it.

    Args:
        uploads: The purposes of uploads.
        downloads: The purposes of downloads.
    """

    def __init__(
        self, uploads: Iterable[UploadPurpose] = (), downloads: Iterable[DownloadPurpose] = ()
    ) -> None:
        self._uploads = {purpose.name: purpose for purpose in uploads}
        self._downloads = {purpose.name: purpose for purpose in downloads}

    def upload(self, name: str, caller: Caller) -> UploadPurpose:
        """The purpose of an upload, if the caller may use it.

        Raises:
            PurposeNotFoundError: There is none of that name.
            PurposeNotAllowedError: The caller may not use it.
        """
        purpose = self._uploads.get(name)
        if purpose is None:
            raise PurposeNotFoundError("transfer_purpose_unknown", purpose=name)
        _check_access(purpose.access, purpose.setup, caller, name)
        return purpose

    def download(self, name: str, caller: Caller) -> DownloadPurpose:
        """The purpose of a download, if the caller may use it.

        Raises:
            PurposeNotFoundError: There is none of that name.
            PurposeNotAllowedError: The caller may not use it.
        """
        purpose = self._downloads.get(name)
        if purpose is None:
            raise PurposeNotFoundError("transfer_purpose_unknown", purpose=name)
        if purpose.command is None or purpose.command not in caller.granted:
            _check_access(purpose.access, False, caller, name)
        return purpose


class StartUpload:
    """Announces an upload (tus Creation): the purpose, the file name and the size are checked.

    Args:
        store: Where the uploads wait.
        purposes: The registered purposes.
        max_bytes: The largest upload now (`transfer.max_upload_gb`, read at each call).
        now: The current time.
    """

    def __init__(
        self,
        store: UploadStore,
        purposes: Purposes,
        max_bytes: Callable[[], int],
        now: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._purposes = purposes
        self._max_bytes = max_bytes
        self._now = now

    def __call__(self, caller: Caller, purpose: str, name: str, length: int) -> Upload:
        """Records the upload, after the space for the whole file was checked.

        Raises:
            PurposeNotFoundError, PurposeNotAllowedError: See `Purposes.upload`.
            UploadInvalidError: The name is missing or the ending does not fit.
            UploadTooLargeError: It is larger than the purpose or the setting allow.
            AdapterError: `config_volume_full`, it does not fit on /config.
        """
        chosen = self._purposes.upload(purpose, caller)
        shown = _file_name(name)
        check_suffix(shown, chosen.suffixes)
        limit = self._max_bytes()
        check_length(length, limit if chosen.max_bytes is None else min(limit, chosen.max_bytes))
        upload = Upload(new_upload_id(), purpose, shown, length, caller.owner, self._now())
        self._store.create(upload)
        logger.info(
            Event.UPLOAD_STARTED,
            extra={"upload": upload.id, "purpose": purpose, "size": length, "user": caller.owner},
        )
        return upload


class ShowUpload:
    """Tells where an upload stands (tus `HEAD`), and its result once it is complete.

    Args:
        store: Where the uploads wait.
    """

    def __init__(self, store: UploadStore) -> None:
        self._store = store

    def __call__(self, caller: Caller, upload_id: str) -> UploadState:
        """Returns the state.

        Raises:
            UploadNotFoundError: There is none, or it belongs to someone else.
        """
        return _own(self._store, caller, upload_id)


class AppendToUpload:
    """Appends a piece (tus `PATCH`); after the last one, the purpose takes the file.

    Args:
        store: Where the uploads wait.
        holding: Holds an upload while one request works on it.
        purposes: The registered purposes.
    """

    def __init__(self, store: UploadStore, holding: Uploading, purposes: Purposes) -> None:
        self._store = store
        self._holding = holding
        self._purposes = purposes

    def __call__(
        self, caller: Caller, upload_id: str, offset: int, piece: Readable, size: int
    ) -> UploadState:
        """Appends the piece and returns the new state, with the purpose's result at the end.

        Raises:
            UploadNotFoundError: There is none, or it belongs to someone else.
            UploadBusyError: Another request works on it right now.
            UploadOffsetError: The piece does not begin where the upload stands.
            UploadTooLargeError: The piece reaches past the announced size.
            AppError: The purpose refused the complete file; the upload is gone.
        """
        with self._holding(checked_id(upload_id)):
            state = _own(self._store, caller, upload_id)
            if state.result is not None:
                return state  # complete already; a repeated last piece changes nothing
            if state.complete:  # the last piece came, and its worker ended during the purpose:
                return self._finish(caller, state)  # the same request again takes the file
            check_piece(state, offset, size)
            if size:
                reached = self._store.append(upload_id, offset, piece, size)
                state = UploadState(state.upload, reached)
            if not state.complete:
                return state
            return self._finish(caller, state)

    def _finish(self, caller: Caller, state: UploadState) -> UploadState:
        upload = state.upload
        fields = {"upload": upload.id, "purpose": upload.purpose}
        try:
            purpose = self._purposes.upload(upload.purpose, caller)
            result = dict(purpose.take(self._store.taken(upload)))
        except AppError as error:
            self._store.remove(upload.id)
            logger.warning(Event.UPLOAD_FAILED, extra={**fields, "error": error.message_key})
            raise
        self._store.finish(upload.id, result)
        # A purpose that wrote the file through the file gateway names its checksum (no extra read).
        checksum = {"sha256": result["sha256"]} if "sha256" in result else {}
        logger.info(
            Event.UPLOAD_FINISHED,
            extra={**fields, "size": upload.length, "user": caller.owner, **checksum},
        )
        return UploadState(upload, upload.length, result)


class CancelUpload:
    """Cancels an upload (tus Termination) and removes its bytes.

    Args:
        store: Where the uploads wait.
        holding: Holds an upload while one request works on it.
    """

    def __init__(self, store: UploadStore, holding: Uploading) -> None:
        self._store = store
        self._holding = holding

    def __call__(self, caller: Caller, upload_id: str) -> None:
        """Removes it.

        Raises:
            UploadNotFoundError: There is none, or it belongs to someone else.
            UploadBusyError: A piece is being appended right now.
        """
        with self._holding(checked_id(upload_id)):
            state = _own(self._store, caller, upload_id)
            self._store.remove(upload_id)
        logger.info(
            Event.UPLOAD_CANCELLED,
            extra={"upload": upload_id, "purpose": state.upload.purpose, "reason": "cancelled"},
        )


class TidyUploads:
    """Removes uploads that got no piece for a while, and old results (DAT-17).

    Args:
        store: Where the uploads wait.
        hours: How long an upload may rest (`transfer.unfinished_hours`).
        now: The current time.
    """

    def __init__(self, store: UploadStore, hours: int, now: Callable[[], datetime]) -> None:
        self._store = store
        self._hours = hours
        self._now = now

    def __call__(self) -> int:
        """Removes them; returns how many."""
        removed = 0
        for upload_id in list(self._store.older_than(self._now() - timedelta(hours=self._hours))):
            state = self._store.state(upload_id)
            self._store.remove(upload_id)
            removed += 1
            if state is not None and state.result is None:
                logger.info(
                    Event.UPLOAD_CANCELLED,
                    extra={
                        "upload": upload_id,
                        "purpose": state.upload.purpose,
                        "reason": "unfinished",
                    },
                )
        return removed


def _own(store: UploadStore, caller: Caller, upload_id: str) -> UploadState:
    state = store.state(checked_id(upload_id))
    if state is None or state.upload.owner != caller.owner:
        raise UploadNotFoundError("upload_not_found")  # another's upload is not even named
    return state


def _file_name(name: str) -> str:
    """The last part of the name the browser sent, without folders.

    Raises:
        UploadInvalidError: It is empty, too long or holds control characters.
    """
    shown = PurePosixPath(name.replace("\\", "/")).name
    if not shown or len(shown) > _NAME_MAXIMUM or not shown.isprintable():
        raise UploadInvalidError("upload_name_invalid")
    return shown


def _check_access(access: Access, setup: bool, caller: Caller, name: str) -> None:
    allowed = setup if caller.setup else (access is Access.ACCOUNT or caller.admin)
    if not allowed:
        raise PurposeNotAllowedError("transfer_purpose_not_allowed", purpose=name)
