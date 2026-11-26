"""Uploads and downloads over HTTP (module `transfer`): the tus protocol 1.0.0 and `Range`.

The only endpoints through which files come in or go out; a structural test keeps it so. They
read the headers, call the use cases of `transfer` and answer, nothing else (thin entry points).
Uploads come in pieces: `POST` announces one, `PATCH` appends a piece at `Upload-Offset`, `HEAD`
tells where it stands after a broken connection, `DELETE` cancels it, and `GET` answers its result
as JSON once it is complete. The page of the first setup has its own addresses, open without a
session and guarded by the one-time code (`Aquarium-Setup-Code`); there only purposes marked for
the setup are offered. Downloads are streamed in pieces, never held whole in memory; one range
continues a download, the browser's or the steward's when a worker ended in the middle of it
(`Range` with `If-Match`, DAT-11).
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack
from http import HTTPStatus
from typing import BinaryIO

from django.http import (
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    HttpResponseNotAllowed,
    JsonResponse,
    StreamingHttpResponse,
)
from django.utils.http import content_disposition_header, http_date

from app.entrypoints.web import openapi
from app.entrypoints.web.accounts import requester
from app.entrypoints.web.api_answers import COMPACT, error_json
from app.entrypoints.web.api_calls import status_of
from app.entrypoints.web.base_path import base_of, below
from app.entrypoints.web.sign_in import setup_refused
from app.entrypoints.web.site import Site, TransferParts
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AdapterError, AppError
from app.modules.transfer import (
    SETUP,
    TUS_EXTENSIONS,
    TUS_VERSION,
    Caller,
    PurposeNotFoundError,
    RangeNotSatisfiableError,
    UploadBusyError,
    UploadInvalidError,
    UploadNotFoundError,
    UploadOffsetError,
    UploadState,
    UploadTooLargeError,
    parse_metadata,
)

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
# The header of the one-time code on the page of the first setup.
SETUP_CODE_HEADER = "Aquarium-Setup-Code"
# The header of `OPTIONS` that names the largest piece the server takes (`transfer.chunk_mb`);
# the page sends no larger one.
PIECE_SIZE_HEADER = "Aquarium-Piece-Size"
# How much of a download is read and sent at a time.
_SEND = 1 << 20
_TUS = {"Tus-Resumable": TUS_VERSION}
# 507: /config has no room for the upload.
_NO_ROOM = HTTPStatus(507)
# The status of each error of `transfer`; the others as every API call answers them.
_STATUS: tuple[tuple[type[AppError], HTTPStatus], ...] = (
    (UploadOffsetError, HTTPStatus.CONFLICT),
    (UploadTooLargeError, HTTPStatus.REQUEST_ENTITY_TOO_LARGE),
    (UploadBusyError, HTTPStatus.LOCKED),
    (UploadInvalidError, HTTPStatus.BAD_REQUEST),
    (RangeNotSatisfiableError, HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE),
)

type Upload = Callable[[HttpRequest, TransferParts, Caller, str], HttpResponseBase]
# The methods of the address that announces an upload, and of one upload's address.
_ANNOUNCE_METHODS = ("POST", "OPTIONS")
_ONE_METHODS = ("HEAD", "PATCH", "DELETE", "GET")


def uploads(request: HttpRequest) -> HttpResponseBase:
    """Announces an upload of the signed-in account (`POST`).

    `OPTIONS` names the protocol and the largest piece.
    """
    return _announce(request, _caller(request), openapi.UPLOADS_PATH)


def upload(request: HttpRequest, upload: str) -> HttpResponseBase:
    """One upload of the signed-in account: `HEAD`, `PATCH`, `DELETE`, `GET`."""
    return _one(request, _caller(request), upload)


def setup_uploads(request: HttpRequest) -> HttpResponseBase:
    """Announces an upload of the first setup, such as a backup to restore."""
    # Only an announcement needs the setup still open; `OPTIONS` and an unknown method (405) not.
    refused = _setup_refused(request) if request.method == "POST" else None
    return refused or _announce(request, Caller(SETUP), openapi.SETUP_UPLOADS_PATH)


def setup_upload(request: HttpRequest, upload: str) -> HttpResponseBase:
    """One upload of the first setup."""
    refused = _setup_refused(request) if request.method in _ONE_METHODS else None
    return refused or _one(request, Caller(SETUP), upload)


def download(request: HttpRequest, purpose: str, key: str) -> HttpResponseBase:
    """Sends the file a purpose gives for a key, whole or from the range the browser asks for."""
    if request.method not in {"GET", "HEAD"}:
        return HttpResponseNotAllowed(["GET", "HEAD"])
    web = site(request)
    parts = _parts(web)
    try:
        opened = parts.download(
            _caller(request),
            purpose,
            key,
            wanted=request.headers.get("Range"),
            if_range=request.headers.get("If-Range"),
        )
    except AppError as error:
        refused = _failed(web, error)
        if isinstance(error, RangeNotSatisfiableError):
            refused["Content-Range"] = f"bytes */{error.params['size']}"
        return refused
    if not _matches(request.headers.get("If-Match"), opened.tag):
        return HttpResponse(status=HTTPStatus.PRECONDITION_FAILED)  # the file changed meanwhile
    file, part = opened.file, opened.part
    start, length = (0, file.size) if part is None else (part.start, part.length)
    response: HttpResponseBase
    if request.method == "HEAD":
        response = HttpResponse()
    else:
        last = file.sent if start + length == file.size else None
        response = StreamingHttpResponse(_pieces(file.read, start, length, last))
    if part is not None:
        response.status_code = HTTPStatus.PARTIAL_CONTENT
        response["Content-Range"] = part.content_range
    response["Content-Type"] = "application/octet-stream"
    response["Content-Length"] = str(length)
    response["Content-Disposition"] = content_disposition_header(True, file.name)
    response["Accept-Ranges"] = "bytes"
    response["ETag"] = opened.tag
    response["Last-Modified"] = http_date(file.modified.timestamp())
    return response


def _matches(if_match: str | None, tag: str) -> bool:
    """Whether `If-Match` lets the download go on: none, `*`, or one of its tags is the file's.

    The steward continues a broken download with it, so that the rest comes of the same file
    (entrypoints/web/steward_streams.py).
    """
    if if_match is None:
        return True
    wanted = [part.strip() for part in if_match.split(",")]
    return "*" in wanted or tag in wanted


def _announce(request: HttpRequest, caller: Caller, uploads: str) -> HttpResponseBase:
    web = site(request)
    parts = _parts(web)
    if request.method == "OPTIONS":
        response = HttpResponse(status=HTTPStatus.NO_CONTENT)
        response["Tus-Version"] = TUS_VERSION
        response["Tus-Extension"] = TUS_EXTENSIONS
        response["Tus-Max-Size"] = str(parts.max_bytes())
        response[PIECE_SIZE_HEADER] = str(parts.piece_bytes)
        return _tus(response)
    if request.method != "POST":
        return HttpResponseNotAllowed(_ANNOUNCE_METHODS)
    refused = _version_refused(request)
    if refused is not None:
        return refused
    try:
        length = request.headers.get("Upload-Length", "")
        if not (length.isascii() and length.isdecimal()):
            raise UploadInvalidError("upload_length_missing")
        metadata = parse_metadata(request.headers.get("Upload-Metadata"))
        if "purpose" not in metadata:  # a description without a purpose describes nothing
            raise UploadInvalidError("upload_metadata_invalid")
        announced = parts.start(
            caller, metadata["purpose"], metadata.get("filename", ""), int(length)
        )
    except AppError as error:
        return _tus(_failed(web, error))
    response = HttpResponse(status=HTTPStatus.CREATED)
    # The browser sends the pieces there: below a reverse proxy's path with it (SEC-07).
    response["Location"] = below(base_of(request), f"{uploads}/{announced.id}")
    response["Upload-Offset"] = "0"
    return _tus(response)


def _one(request: HttpRequest, caller: Caller, upload_id: str) -> HttpResponseBase:
    web = site(request)
    parts = _parts(web)
    handlers: dict[str, Upload] = dict(
        zip(_ONE_METHODS, (_where, _append, _cancel, _result), strict=True)
    )
    handler = handlers.get(request.method or "")
    if handler is None:
        return HttpResponseNotAllowed(_ONE_METHODS)
    if request.method != "GET":
        refused = _version_refused(request)
        if refused is not None:
            return refused
    try:
        return _tus(handler(request, parts, caller, upload_id))
    except AppError as error:
        return _tus(_failed(web, error))


def _where(
    _request: HttpRequest, parts: TransferParts, caller: Caller, upload_id: str
) -> HttpResponseBase:
    state = parts.show(caller, upload_id)
    response = HttpResponse()
    response["Upload-Offset"] = str(state.offset)
    response["Upload-Length"] = str(state.upload.length)
    return response


def _append(
    request: HttpRequest, parts: TransferParts, caller: Caller, upload_id: str
) -> HttpResponseBase:
    if request.content_type != openapi.PIECE_TYPE:
        return HttpResponse(status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    offset = request.headers.get("Upload-Offset", "")
    length = request.META.get("CONTENT_LENGTH") or "0"
    if not (offset.isascii() and offset.isdecimal() and length.isdecimal()):
        raise UploadInvalidError("upload_offset_missing")
    state = parts.append(caller, upload_id, int(offset), request, int(length))
    response = HttpResponse(status=HTTPStatus.NO_CONTENT)
    response["Upload-Offset"] = str(state.offset)
    return response


def _cancel(
    _request: HttpRequest, parts: TransferParts, caller: Caller, upload_id: str
) -> HttpResponseBase:
    parts.cancel(caller, upload_id)
    return HttpResponse(status=HTTPStatus.NO_CONTENT)


def _result(
    _request: HttpRequest, parts: TransferParts, caller: Caller, upload_id: str
) -> HttpResponseBase:
    return JsonResponse(upload_json(parts.show(caller, upload_id)), json_dumps_params=COMPACT)


def upload_json(state: UploadState) -> dict[str, object]:
    """The answer of `GET` on an upload, as the OpenAPI document describes it (`UploadInfo`)."""
    upload = state.upload
    return {
        "schema_version": SCHEMA_VERSION,
        "upload": upload.id,
        "purpose": upload.purpose,
        "name": upload.name,
        "length": upload.length,
        "offset": state.offset,
        "complete": state.result is not None,
        "result": None if state.result is None else dict(state.result),
    }


def _pieces(
    read: Callable[[int, int | None], AbstractContextManager[BinaryIO]],
    start: int,
    length: int,
    last: Callable[[], None] | None = None,
) -> Iterator[bytes]:
    """The bytes of the range, read and sent a piece at a time; the file closes at the end.

    `last` runs once the range, which reaches the end of the file, went out whole; never after a
    broken connection, which closes the stream before.
    """
    with ExitStack() as stack:
        stream = stack.enter_context(read(start, start + length))
        left = length
        while left > 0:
            chunk = stream.read(min(left, _SEND))
            if not chunk:
                return  # the file got shorter; the browser sees the download end early
            left -= len(chunk)
            yield chunk
    if last is not None:
        last()


def _caller(request: HttpRequest) -> Caller:
    """The caller as its role sees it: `admin`, and the commands that open a download (UI-19).

    Through an access from outside it is never `admin`, whatever the user's role (UI-18).
    """
    asking = requester(request)
    return Caller(
        request.user.get_username(), admin=asking.admin, granted=asking.commands or frozenset()
    )


def _setup_refused(request: HttpRequest) -> HttpResponseBase | None:
    refused = setup_refused(request, request.headers.get(SETUP_CODE_HEADER))
    return None if refused is None else _tus(refused)


def _version_refused(request: HttpRequest) -> HttpResponseBase | None:
    """412 for a request of another tus version than 1.0.0 (or none)."""
    if request.headers.get("Tus-Resumable") == TUS_VERSION:
        return None
    response = HttpResponse(status=HTTPStatus.PRECONDITION_FAILED)
    response["Tus-Version"] = TUS_VERSION
    return response


def _parts(web: Site) -> TransferParts:
    parts = web.parts.transfer
    if parts is None:  # pragma: no cover - bootstrap.py always wires it for `serve`
        raise PurposeNotFoundError("transfer_purpose_unknown", purpose="")
    return parts


def _failed(web: Site, error: AppError) -> HttpResponseBase:
    text, error_id = web.failure(error)
    status = _status(error)
    return error_json(status, text, error.exit_code, error_id)


def _status(error: AppError) -> HTTPStatus:
    for kind, status in _STATUS:
        if isinstance(error, kind):
            return status
    if isinstance(error, AdapterError) and error.message_key == "config_volume_full":
        return _NO_ROOM
    if isinstance(error, UploadNotFoundError):
        return HTTPStatus.NOT_FOUND
    return status_of(error)


def _tus(response: HttpResponseBase) -> HttpResponseBase:
    for name, value in _TUS.items():
        response[name] = value
    return response
