"""Uploads in pieces after the tus protocol 1.0.0 (Core, Creation, Termination) and their rules.

An upload is announced with its purpose, its file name and its size, then sent in pieces, each
at the offset the server has reached; after a broken connection the browser asks for the offset
and continues there. It belongs to whoever began it. Once the last byte is there, the purpose
takes the file, and its answer is the result of the upload.
"""

import base64
import binascii
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.kernel.errors import BlockedError, DomainError, NotAllowedError, NotFoundError

TUS_VERSION = "1.0.0"
TUS_EXTENSIONS = "creation,termination"
# The owner of an upload of the first setup, before any account exists.
SETUP = "setup:"
_ID = re.compile(r"[0-9a-f]{32}")
# A key of `Upload-Metadata`: no space, no comma (tus 1.0.0).
_KEY = re.compile(r"[!-+\--~]+")
# What one key of `Upload-Metadata` may hold, decoded.
_VALUE_MAXIMUM = 1024


class Access(StrEnum):
    """Who may use a purpose."""

    ADMIN = "admin"
    ACCOUNT = "account"


class UploadNotFoundError(NotFoundError):
    """There is no such upload, or it belongs to someone else."""


class UploadInvalidError(DomainError):
    """The announcement of an upload is incomplete or does not fit its purpose."""

    caused_by_input = True


class UploadTooLargeError(DomainError):
    """The upload is larger than its purpose or `transfer.max_upload_gb` allow."""

    caused_by_input = True


class UploadOffsetError(DomainError):
    """A piece does not begin where the upload stands (`409 Conflict`)."""

    caused_by_input = True


class UploadBusyError(BlockedError):
    """Another request appends to the same upload right now."""


class PurposeNotAllowedError(NotAllowedError):
    """The caller may not use this purpose."""


@dataclass(frozen=True, slots=True)
class Caller:
    """Who sends a request.

    Attributes:
        owner: The account's name, or `SETUP` on the page of the first setup.
        admin: Whether the account has the role `admin`; never through an access from outside.
        granted: The keys of the catalog commands its role grants, which open a download purpose
            that names one of them (UI-19).
    """

    owner: str
    admin: bool = False
    granted: frozenset[str] = frozenset()

    @property
    def setup(self) -> bool:
        """Whether the request comes from the first setup, without an account."""
        return self.owner == SETUP


@dataclass(frozen=True, slots=True)
class Upload:
    """An announced upload.

    Attributes:
        id: 32 hexadecimal digits, unguessable.
        purpose: The purpose that takes the file.
        name: The file name the browser sent.
        length: The size of the whole file in bytes.
        owner: Who began it (`Caller.owner`).
        created: When it was announced.
    """

    id: str
    purpose: str
    name: str
    length: int
    owner: str
    created: datetime


@dataclass(frozen=True, slots=True)
class UploadState:
    """Where an upload stands.

    Attributes:
        upload: The upload.
        offset: The bytes the server has.
        result: What its purpose answered once the file was complete; `None` before.
    """

    upload: Upload
    offset: int
    result: Mapping[str, str] | None = None

    @property
    def complete(self) -> bool:
        """Whether every byte is there."""
        return self.offset == self.upload.length


def new_upload_id() -> str:
    """A new, unguessable upload ID."""
    return secrets.token_hex(16)


def checked_id(upload_id: str) -> str:
    """The ID if it has the form of one.

    Raises:
        UploadNotFoundError: It has not: no upload can have it.
    """
    if not _ID.fullmatch(upload_id):
        raise UploadNotFoundError("upload_not_found")
    return upload_id


def parse_metadata(header: str | None) -> dict[str, str]:
    """Reads `Upload-Metadata`: pairs of a key and a Base64 value, separated by commas.

    Raises:
        UploadInvalidError: A pair cannot be read, a key appears twice, or a value is too long or
            no UTF-8.
    """
    found: dict[str, str] = {}
    for pair in (header or "").split(","):
        if not pair.strip():
            continue
        key, _, value = pair.strip().partition(" ")
        if not _KEY.fullmatch(key) or key in found:
            raise UploadInvalidError("upload_metadata_invalid")
        try:
            decoded = base64.b64decode(value.strip(), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError) as error:
            raise UploadInvalidError("upload_metadata_invalid") from error
        if len(decoded) > _VALUE_MAXIMUM:
            raise UploadInvalidError("upload_metadata_invalid")
        found[key] = decoded
    return found


def check_suffix(name: str, suffixes: tuple[str, ...]) -> None:
    """Refuses a file name that ends in none of the purpose's endings; none means any.

    Raises:
        UploadInvalidError: `upload_type_refused`, with the endings allowed.
    """
    if suffixes and not name.lower().endswith(suffixes):
        raise UploadInvalidError("upload_type_refused", name=name, allowed=", ".join(suffixes))


def check_length(length: int, maximum: int) -> None:
    """Refuses a size above the limit.

    Raises:
        UploadTooLargeError: With the size and the limit in megabytes.
    """
    if length > maximum:
        raise UploadTooLargeError(
            "upload_too_large", size=_megabytes(length), maximum=_megabytes(maximum)
        )


def check_piece(state: UploadState, offset: int, size: int) -> None:
    """Refuses a piece that does not begin at the upload's offset or reaches past its end.

    Raises:
        UploadOffsetError: With the offset the server has.
        UploadTooLargeError: The piece would make the file larger than announced.
    """
    if offset != state.offset:
        raise UploadOffsetError("upload_offset_wrong", offset=state.offset)
    if offset + size > state.upload.length:
        raise UploadTooLargeError(
            "upload_too_large",
            size=_megabytes(offset + size),
            maximum=_megabytes(state.upload.length),
        )


def _megabytes(size: int) -> str:
    return f"{size / 1_000_000:.1f}"
