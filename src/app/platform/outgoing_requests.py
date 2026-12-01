"""Adapter routing `requests.Session` calls through `app.platform.outgoing` (STK-06, UI-20).

Block `external-connections`. This is the only module in `src/` that imports `requests` (checked by
structural tests). A business module whose protocol or SDK library speaks through a
`requests.Session` (for example `python-fints`, which holds `client.connection.session`) mounts
`RequestsAdapter(caller)` on both `"https://"` and `"http://"`, so that host checks, time limits,
buffering/streaming limits, certificate checks, secret masking, logging and idempotent retries
apply automatically.
"""

import email.message
from collections.abc import Iterable, Iterator, Mapping
from http import HTTPStatus

# Any (QUA-02): the requests library's request and header objects, typed loosely.
from typing import IO, Any, cast

import requests
import requests.adapters
import requests.cookies
import requests.structures
import requests.utils

from app.platform.outgoing import (
    STREAM_MIN_RATE,
    BodyContent,
    Outgoing,
    OutgoingError,
    OutgoingRefusedError,
    StreamedAnswer,
    TimeoutLimit,
    is_timeout_error,
)


def _reason_phrase(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return ""


def _requests_error(error: OutgoingError, request: Any) -> requests.RequestException:
    reason = str(error.params.get("reason", ""))
    if reason == "ConnectTimeout":
        return requests.ConnectTimeout(str(error), request=request)
    if is_timeout_error(error):
        return requests.ReadTimeout(str(error), request=request)
    return requests.ConnectionError(str(error), request=request)


def _header_message(raw_headers: tuple[tuple[str, str], ...]) -> email.message.Message:
    message = email.message.Message()
    for name, value in raw_headers:
        message.add_header(name, value)
    return message


def _response_headers(raw_headers: tuple[tuple[str, str], ...]) -> Any:
    combined: dict[str, str] = {}
    for name, value in raw_headers:
        lower = name.lower()
        if lower in combined:
            combined[lower] = f"{combined[lower]}, {value}"
        else:
            combined[lower] = value
    return requests.structures.CaseInsensitiveDict(combined)


class _OriginalResponse:
    """Minimal wrapper exposing an `email.message.Message` for `extract_cookies_to_jar`."""

    def __init__(self, msg: email.message.Message) -> None:
        self.msg = msg


class _RawStream:
    """Readable raw stream backing `requests.Response.raw` over a `StreamedAnswer`."""

    def __init__(self, answer: StreamedAnswer, request: Any) -> None:
        self._answer = answer
        self._request = request
        self._chunks: Iterator[bytes] | None = None
        self._leftover = bytearray()
        self._closed = False
        self._original_response = _OriginalResponse(_header_message(answer.raw_headers))

    def _iterator(self) -> Iterator[bytes]:
        if self._chunks is None:
            self._chunks = iter(self._answer.chunks())
        return self._chunks

    def stream(
        self, chunk_size: int | None = 65536, *, decode_content: bool = False
    ) -> Iterator[bytes]:
        """Yields response chunks of up to `chunk_size` bytes for `Response.iter_content`."""
        _ = decode_content  # responses are always identity-encoded (UI-20)
        try:
            if self._leftover:
                initial = bytes(self._leftover)
                self._leftover.clear()
                yield from _slice_chunk(initial, chunk_size)
            for chunk in self._iterator():
                yield from _slice_chunk(chunk, chunk_size)
        except OutgoingError as error:
            raise _requests_error(error, self._request) from error

    def read(self, amt: int | None = None, *, decode_content: bool = False) -> bytes:
        """Reads up to `amt` bytes (or the rest of the stream when `amt` is `None` or negative)."""
        _ = decode_content
        try:
            if amt is None or amt < 0:
                out = bytearray(self._leftover)
                self._leftover.clear()
                for chunk in self._iterator():
                    out += chunk
                return bytes(out)
            if amt == 0:
                return b""
            while len(self._leftover) < amt:
                piece = next(self._iterator(), None)
                if piece is None:
                    break
                self._leftover += piece
            result = bytes(self._leftover[:amt])
            del self._leftover[:amt]
            return result
        except OutgoingError as error:
            raise _requests_error(error, self._request) from error

    def close(self) -> None:
        """Closes the underlying `StreamedAnswer`."""
        if not self._closed:
            self._closed = True
            self._answer.close()

    def release_conn(self) -> None:
        """Releases the underlying stream when `requests.Response.close()` finishes."""
        self.close()


def _slice_chunk(chunk: bytes, chunk_size: int | None) -> Iterator[bytes]:
    if chunk_size is None or chunk_size <= 0 or len(chunk) <= chunk_size:
        if chunk:
            yield chunk
        return
    for offset in range(0, len(chunk), chunk_size):
        yield chunk[offset : offset + chunk_size]


def _request_body(body: object) -> BodyContent | None:
    if body is None:
        return None
    if isinstance(body, str):
        return body.encode("utf-8")
    if isinstance(body, bytes | bytearray | memoryview):
        return bytes(body)
    if hasattr(body, "read"):
        return cast("IO[bytes]", body)
    if isinstance(body, Iterable):
        return (chunk.encode("utf-8") if isinstance(chunk, str) else bytes(chunk) for chunk in body)
    return None


def _timeout_limit(timeout: object) -> TimeoutLimit:
    if timeout is None:
        return None
    if isinstance(timeout, int | float):
        return float(timeout)
    if isinstance(timeout, tuple) and len(timeout) == 2:  # noqa: PLR2004 - (connect, read)
        connect, read = timeout
        c_val = float(connect) if isinstance(connect, int | float) else None
        r_val = float(read) if isinstance(read, int | float) else None
        return (c_val, r_val)
    return None


class RequestsAdapter(requests.adapters.BaseAdapter):
    """A `requests` adapter that sends every request through `Outgoing.relay` (STK-06, UI-20).

    Mount an instance on `"https://"` and `"http://"` of the library's `requests.Session`.
    Refuses `verify=False`, client certificates (`cert`), and proxies (`proxies`) loudly with
    `OutgoingRefusedError`; ignores custom CA paths so the connection's own certificate check
    always applies.

    Args:
        caller: The `Outgoing` instance for the connection.
        max_bytes: Optional maximum response size in bytes (`None` means unbounded in streaming
            mode above `BUFFER_BYTES`).
        min_rate: Minimum average streaming rate in bytes/s over `STREAM_RATE_WINDOW`.
    """

    def __init__(
        self,
        caller: Outgoing,
        *,
        max_bytes: int | None = None,
        min_rate: float = STREAM_MIN_RATE,
    ) -> None:
        super().__init__()
        self._caller = caller
        self._max_bytes = max_bytes
        self._min_rate = min_rate

    def send(  # noqa: PLR0913, PLR0917 - BaseAdapter.send signature defined by requests
        self,
        request: Any,
        stream: bool = False,
        timeout: Any = None,
        verify: Any = True,
        cert: Any = None,
        proxies: Mapping[str, str] | None = None,
    ) -> Any:
        """Sends a prepared `requests` request through `Outgoing.relay`."""
        _ = stream  # requests reads response.content itself when stream=False
        self._check_options(verify, cert, proxies)
        raw_url = request.url.decode("utf-8") if isinstance(request.url, bytes) else request.url
        headers = list((request.headers or {}).items())
        try:
            answer = self._caller.relay(
                request.method or "GET",
                raw_url or "",
                headers=headers,
                content=_request_body(request.body),
                timeout=_timeout_limit(timeout),
                max_bytes=self._max_bytes,
                min_rate=self._min_rate,
            )
        except OutgoingError as error:
            raise _requests_error(error, request) from error
        return self._build_response(request, raw_url or "", answer)

    def _check_options(self, verify: Any, cert: Any, proxies: Mapping[str, str] | None) -> None:
        if verify is False:
            raise OutgoingRefusedError(
                "outgoing_option_refused", connection=self._caller.name, option="verify=False"
            )
        if cert is not None:
            raise OutgoingRefusedError(
                "outgoing_option_refused", connection=self._caller.name, option="cert"
            )
        if proxies:
            raise OutgoingRefusedError(
                "outgoing_option_refused", connection=self._caller.name, option="proxies"
            )

    def _build_response(self, request: Any, url: str, answer: StreamedAnswer) -> Any:
        response = requests.Response()
        response.status_code = answer.status
        response.reason = _reason_phrase(answer.status)
        response.headers = _response_headers(answer.raw_headers)
        response.encoding = requests.utils.get_encoding_from_headers(response.headers)
        response.raw = _RawStream(answer, request)
        response.url = url
        requests.cookies.extract_cookies_to_jar(response.cookies, request, response.raw)
        response.request = request
        response.connection = cast("Any", self)
        return response

    def close(self) -> None:
        """Closes the adapter; each relayed call already closes its own transport."""
