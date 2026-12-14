"""Calls to services outside the program (UI-20): the one way.

The canonical pattern (ARC-08): an adapter of a business module builds the request of the other
service's API, a path below the connection's base address with its parameters and body, and reads
the answer; this module sends it. It is the only module that imports `httpx2` (a structural test
keeps it so), and it holds what makes a call safe, so that no adapter has to remember it:

- **only the connection's host:** every request goes to the scheme, host and port of the base
  address, and its path stays below the base path; an absolute URL, `//host` or `..` is refused;
- **no redirect to another host:** `call` and `stream` follow redirects at most three times, only
  for `GET` and `HEAD`, only to the same origin and never from HTTPS to HTTP; `relay` returns the
  redirect so the calling library can follow it through the same checks again;
- **no address of the container itself or of a cloud's metadata:** loopback, link-local,
  multicast, unspecified and reserved addresses are refused after the name is resolved; private
  networks are allowed, since the services of a home network live there;
- **time limits always:** connecting, reading, writing and waiting for a pooled connection;
- **buffered up to `BUFFER_BYTES` (10 MiB), streamed above:** smaller transfers are buffered with a
  whole-answer deadline as before; larger ones stream piece by piece with idle timeout and a
  minimum average rate (`STREAM_MIN_RATE`), allowed only in jobs and the CLI (DAT-10);
- **tries again only what does no harm twice:** `GET`, `HEAD`, `OPTIONS`, `PUT` and `DELETE`, or
  a call with an `Idempotency-Key`, after a failed connection, a timeout or the answers 429, 502,
  503 and 504, through stamina (`retries.py`); a `Retry-After` up to `RETRY_AFTER_MAX` seconds is
  waited for, a longer one ends the tries; streaming uploads are retried only when rewindable, and
  streaming answers only before the first byte is delivered;
- **the secret never shows:** it is registered for the log's mask (LOG-11), sent only in its
  header, and no error, log line or answer names it; the log names the path without its query,
  where services often put keys or personal data;
- **the certificate is always checked:** against the system's certificates (truststore), or
  against the connection's own certificate authority for a service with a self-signed one; never
  switched off. The environment is not read (`trust_env=False`): no proxy, no `.netrc`.

A form (`multipart/form-data`) of fields and files is a `Multipart`: a file that reads its parts as
it is sent, for `stream`, or its bytes for `call`. A companion service, a container of another
vendor beside the program such as Gotenberg, is a connection like any other: its address is its
service name, and its calls that take long are jobs.

For protocol or SDK libraries that speak through `httpx2` (or `requests` / `httpx` via
`outgoing_requests.py` / `outgoing_httpx.py`, STK-06), `Outgoing.relay` and the transports
`httpx2_transport` / `httpx2_async_transport` route every request through the same protections.
While a call waits, a web worker's thread stands on its waiting board, so that the steward does
not count its request as one that uses the CPU (platform/waiting_board.py). Tests replace the
network with `httpx2.MockTransport` and the name resolution with a function of their own.
"""

import contextlib
import email.utils
import io
import ipaddress
import logging
import re
import secrets
import socket
import ssl
import time
from collections import deque
from collections.abc import (
    AsyncIterator,
    Buffer,
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import IO, BinaryIO, Literal, cast
from urllib.parse import SplitResult, urlsplit

import anyio.from_thread
import anyio.to_thread
import httpx2

from app.kernel.errors import AdapterError, RefusedError
from app.kernel.events import Event
from app.kernel.json_value import JsonValue
from app.platform import retries, waiting_board
from app.platform.files import parse_received_json

logger = logging.getLogger(__name__)

type AuthKind = Literal["none", "bearer", "header", "basic"]
type Resolver = Callable[[str, int], Collection[str]]
# The transport a caller may be given: tests pass `httpx2.MockTransport`.
type Transport = httpx2.BaseTransport
type BodyContent = bytes | bytearray | memoryview | BinaryIO | IO[bytes] | Iterable[bytes]
type TimeoutLimit = float | tuple[float | None, float | None] | None
type HeaderItems = Sequence[tuple[str, str]]

AUTH_KINDS: tuple[AuthKind, ...] = ("none", "bearer", "header", "basic")
# Threshold between buffered transfers (in memory, whole-answer deadline) and streaming transfers.
BUFFER_BYTES = 10 * 1024 * 1024
# Backward-compatible name for the default largest buffered answer of `call`.
MAX_BYTES = BUFFER_BYTES
# Streaming protection against trickling: minimum average rate in bytes/s over the window.
STREAM_MIN_RATE = 64 * 1024
STREAM_RATE_WINDOW = 60.0
_STREAM_CHUNK = 64 * 1024
# The longest wait for `Retry-After` the program accepts before it gives up for now.
RETRY_AFTER_MAX = 60.0
# Tries of a call that may be tried again; the first one included.
ATTEMPTS = 3
# The time limits: connecting, and reading, writing and the pool, unless the connection sets them.
CONNECT_SECONDS = 5.0
READ_SECONDS = 30.0
MOST_SECONDS = 600.0  # the most a connection may set: a companion service may compute minutes
# In a web or MCP request the watcher gives the answer 10 seconds to begin; a call outside gets at
# most this much of them in all, its tries and waits included, and at most this long to connect.
# What takes longer is a job (DAT-10).
REQUEST_CALL_SECONDS = 8.0
REQUEST_CONNECT_SECONDS = 3.0
_REDIRECTS = 3
_SAFE = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})
_FOLLOWED = frozenset({"GET", "HEAD"})
_AGAIN = frozenset({429, 502, 503, 504})
# Headers that carry a secret; never in an error report.
_HIDDEN = frozenset({"authorization", "cookie", "proxy-authorization"})
_TIMEOUT_REASONS = ("Timeout",)


class OutgoingError(AdapterError):
    """A call to a service outside the program failed for a while; a job may try it again."""


class OutgoingRefusedError(RefusedError):
    """The call is not allowed, or the service refused it and would refuse it again."""


@dataclass(frozen=True, slots=True)
class Target:
    """Where calls of one connection go, and how they sign in.

    Attributes:
        name: The connection's name; in the log and in errors.
        base_url: Scheme, host, optional port and path, for example `http://ha.lan:8123/api/`.
        auth: How a call signs in: not at all, `Authorization: Bearer`, a header of its own, or
            HTTP basic with `user:password`.
        secret: The token, key or `user:password`; `None` for `none`.
        header: The header of `header`, for example `X-Api-Key`.
        ca_pem: A certificate authority of the service's own (PEM), for a self-signed certificate.
        connect_seconds: The limit of connecting.
        read_seconds: The limit of reading, writing and of waiting for a pooled connection.
    """

    name: str
    base_url: str
    auth: AuthKind = "none"
    secret: str | None = field(default=None, repr=False)
    header: str | None = None
    ca_pem: str | None = field(default=None, repr=False)
    connect_seconds: float = CONNECT_SECONDS
    read_seconds: float = READ_SECONDS


@dataclass(frozen=True, slots=True)
class Answer:
    """What the service answered.

    Attributes:
        status: The HTTP status.
        headers: The headers, names in lowercase.
        body: The body, at most `max_bytes` of the call.
    """

    status: int
    headers: Mapping[str, str]
    body: bytes

    def json(self) -> JsonValue:
        """The body as JSON.

        Raises:
            OutgoingRefusedError: It is no JSON (`outgoing_not_json`).
        """
        try:
            value: JsonValue = parse_received_json(self.body)
        except ValueError:
            raise OutgoingRefusedError("outgoing_not_json") from None
        return value

    def text(self) -> str:
        """The body as text, undecodable bytes replaced."""
        return self.body.decode("utf-8", errors="replace")


class _RateGuard:
    """Enforces a minimum average transfer rate over a rolling time window."""

    def __init__(
        self,
        connection: str,
        min_rate: float,
        window: float = STREAM_RATE_WINDOW,
    ) -> None:
        self._connection = connection
        self._min_rate = min_rate
        self._window = window
        self._started = time.monotonic()
        self._buckets: deque[tuple[int, int]] = deque()
        self._window_bytes = 0

    def record(self, size: int) -> None:
        """Records `size` transferred bytes and raises if the rolling rate fell below minimum."""
        if self._min_rate <= 0:
            return
        now = time.monotonic()
        sec = int(now)
        if self._buckets and self._buckets[-1][0] == sec:
            self._buckets[-1] = (sec, self._buckets[-1][1] + size)
        else:
            self._buckets.append((sec, size))
        self._window_bytes += size
        cutoff = now - self._window
        while self._buckets and self._buckets[0][0] < cutoff:
            _, dropped = self._buckets.popleft()
            self._window_bytes -= dropped
        if (
            now - self._started >= self._window
            and self._window_bytes / self._window < self._min_rate
        ):
            raise OutgoingError("outgoing_too_slow", connection=self._connection)


@dataclass(slots=True)
class _StreamContext:
    """Resources and limits of a live streaming answer."""

    connection: str
    response: httpx2.Response
    client: httpx2.Client
    iterator: Iterator[bytes]
    prefix: bytes
    max_bytes: int | None
    min_rate: float
    on_finish: Callable[[int, str | None], None]


class StreamedAnswer:
    """An answer whose body is either buffered (≤ 10 MiB) or streamed piece by piece.

    Attributes:
        status: The HTTP status.
        headers: The headers, names in lowercase.
        raw_headers: Every `(name, value)` header pair as received (preserves repeated headers
            such as multiple `Set-Cookie` values).
    """

    def __init__(
        self,
        status: int,
        raw_headers: tuple[tuple[str, str], ...],
        *,
        body: bytes | None = None,
        live: _StreamContext | None = None,
    ) -> None:
        self.status = status
        self.raw_headers = raw_headers
        self.headers: Mapping[str, str] = {name.lower(): value for name, value in raw_headers}
        self._body = body
        self._live = live
        self._closed = live is None
        self._consumed = False
        self._delivered = len(body) if body is not None else 0

    @property
    def buffered(self) -> bool:
        """Whether the whole body was already buffered in memory."""
        return self._live is None

    def chunks(self) -> Iterator[bytes]:
        """Yields the answer's bytes piece by piece, closing the stream when done."""
        if self._consumed:
            return
        self._consumed = True
        if self._live is None:
            if self._body:
                yield self._body
            return
        yield from self._stream_chunks(self._live)

    def _stream_chunks(self, live: _StreamContext) -> Iterator[bytes]:
        guard = _RateGuard(live.connection, live.min_rate)
        failure: str | None = None
        try:
            if live.prefix:
                self._delivered += len(live.prefix)
                if live.max_bytes is not None and self._delivered > live.max_bytes:
                    raise OutgoingRefusedError("outgoing_too_large", most=live.max_bytes)
                guard.record(len(live.prefix))
                yield live.prefix
            for chunk in live.iterator:
                if not chunk:
                    continue
                self._delivered += len(chunk)
                if live.max_bytes is not None and self._delivered > live.max_bytes:
                    raise OutgoingRefusedError("outgoing_too_large", most=live.max_bytes)
                guard.record(len(chunk))
                yield chunk
        except OutgoingRefusedError as error:
            failure = error.message_key
            raise
        except OutgoingError as error:
            failure = error.message_key
            raise
        except httpx2.TransportError as error:
            failure = type(error).__name__
            raise OutgoingError(
                "outgoing_unreachable", connection=live.connection, reason=failure
            ) from None
        finally:
            self._finish(live, failure)

    def close(self) -> None:
        """Closes the underlying response and client if still open."""
        if self._live is not None and not self._closed:
            self._finish(self._live, None)

    def _finish(self, live: _StreamContext, failure: str | None) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            live.response.close()
        finally:
            live.client.close()
            live.on_finish(self._delivered, failure)


def checked_base_url(url: str) -> str:
    """Returns a base address after the rules of a connection, without surrounding spaces.

    A call with an empty path goes to this address as it is (a webhook's address); a call with a
    path goes below it, as if it ended with `/`.

    Raises:
        OutgoingRefusedError: It is no `http` or `https` address with a host, or it holds a user,
            a password, a query or a fragment (`outgoing_address_invalid`).
    """
    plain = url.strip()
    parts = address_parts(plain)
    if (
        parts is None
        or parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or any(c.isspace() for c in plain)
    ):
        raise OutgoingRefusedError("outgoing_address_invalid", address=shown_address(plain))
    return plain


def address_parts(url: str) -> SplitResult | None:
    """The parts of an address; `None` when it has none, as with a port that is no number."""
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018 - raises on a port that is no number
    except ValueError:  # also an IPv6 address without its bracket
        return None
    return parts


def shown_address(url: str) -> str:
    """An address for a message: without a user, a password or a query, also of a broken one."""
    scheme, separator, rest = url.partition("://")
    if not separator or not scheme.isalnum():
        return "?"
    # What stands before the last @ may be a password, whatever signs it holds.
    host_and_path = re.split(r"[?#]", rest.rpartition("@")[2], maxsplit=1)[0]
    return f"{scheme}://{host_and_path}"


def without_tls(url: str) -> bool:
    """Whether calls to this address travel without TLS, readable on the network."""
    return urlsplit(url).scheme == "http"


def refused_address(address: str) -> bool:
    """Whether a resolved address is one no call may reach.

    Loopback is the container itself, link-local holds the metadata services of clouds; multicast,
    unspecified and reserved addresses are no service. Private networks are allowed.
    """
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved
    )


def system_resolver(host: str, port: int) -> tuple[str, ...]:
    """Every address the system resolves a host to."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(str(info[4][0]) for info in infos))


class Outgoing:
    """Calls one connection's service.

    Args:
        target: The connection.
        transport: The transport; tests pass `httpx2.MockTransport`.
        resolve: Resolves a host to its addresses; tests pass their own.
        attempts: How often a call that may be tried again is tried.
        clock: The time, for an HTTP date in `Retry-After`.
    """

    def __init__(
        self,
        target: Target,
        *,
        transport: Transport | None = None,
        resolve: Resolver = system_resolver,
        attempts: int = ATTEMPTS,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._target = target
        self._base = urlsplit(checked_base_url(target.base_url))
        self._transport = transport
        self._resolve = resolve
        self._attempts = attempts
        self._clock = clock
        if target.auth != "none" and not target.secret:
            raise OutgoingRefusedError("outgoing_secret_missing", connection=target.name)
        if target.auth == "header" and not target.header:
            raise OutgoingRefusedError("outgoing_header_missing", connection=target.name)

    @property
    def name(self) -> str:
        """The connection's name."""
        return self._target.name

    def call(  # noqa: PLR0913 - what a request may carry
        self,
        method: str,
        path: str = "",
        *,
        params: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        content: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
        max_bytes: int = MAX_BYTES,
        accept: Collection[int] = (),
    ) -> Answer:
        """Sends one request below the base address and returns the buffered answer.

        Args:
            method: The HTTP method.
            path: The path below the base address, without a query: `states/light.kitchen`.
            params: The query.
            json_body: A JSON body.
            content: A body of bytes, instead of `json_body`.
            headers: Further headers; never one that signs in.
            idempotency_key: Sent as `Idempotency-Key`; a `POST` or `PATCH` with it may be tried
                again, since the service does it once.
            max_bytes: The largest answer read.
            accept: Statuses of 400 and above that are an answer, not an error, such as 404.

        Raises:
            OutgoingRefusedError: The path leaves the base address, the address is not allowed,
                a redirect leads elsewhere, the answer is too large or the service refused the
                call (a status of 400 to 499 not in `accept`).
            OutgoingError: The service cannot be reached, took too long, or answered with an error
                of its own (500 and above, 429) after the tries.
        """
        sent = self._checked_call_headers(headers, idempotency_key)
        body = _prepare_body(content, self._target.name, None, STREAM_MIN_RATE)
        request = _Request(
            method=method.upper(),
            url=self._url(path),
            path=path,
            params=params,
            json_body=json_body,
            body=body,
            headers=sent,
            max_bytes=max_bytes,
            min_rate=STREAM_MIN_RATE,
            follow_redirects=True,
            stream_above_buffer=False,
            timeout=None,
        )
        again = (request.method in _SAFE or idempotency_key is not None) and body.rewindable
        started = time.monotonic()
        tries = [0]
        try:
            with waiting_board.outside():
                streamed = self._tried(request, tries, again=again, started=started)
        except _BusyError as busy:
            busy.answer.close()
            self._log(request, busy.answer.status, started, tries[0])
            raise OutgoingError(
                "outgoing_busy", connection=self._target.name, status=busy.answer.status
            ) from None
        except httpx2.TransportError as error:
            self._log(request, None, started, tries[0], failure=type(error).__name__)
            raise OutgoingError(
                "outgoing_unreachable", connection=self._target.name, reason=type(error).__name__
            ) from None
        self._log(request, streamed.status, started, tries[0])
        body_bytes = b"".join(streamed.chunks())
        streamed.close()
        answer = Answer(streamed.status, streamed.headers, body_bytes)
        if answer.status >= 400 and answer.status not in accept:  # noqa: PLR2004 - HTTP errors
            kind = OutgoingError if answer.status >= 500 else OutgoingRefusedError  # noqa: PLR2004 - HTTP server errors
            raise kind("outgoing_answer", connection=self._target.name, status=answer.status)
        return answer

    @contextlib.contextmanager
    def stream(  # noqa: PLR0913 - what a streaming request may carry
        self,
        method: str,
        path: str = "",
        *,
        params: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        content: BodyContent | None = None,
        headers: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
        max_bytes: int | None = None,
        min_rate: float = STREAM_MIN_RATE,
        accept: Collection[int] = (),
    ) -> Iterator[StreamedAnswer]:
        """Sends one request and yields a `StreamedAnswer` (buffered ≤ 10 MiB, streamed above).

        Transfers above `BUFFER_BYTES` (10 MiB) in either direction are refused in web and MCP
        workers (`outgoing_stream_in_request`) and belong in jobs or CLI commands (DAT-10).
        """
        sent = self._checked_call_headers(headers, idempotency_key)
        declared_len = _declared_length(sent)
        body = _prepare_body(content, self._target.name, declared_len, min_rate)
        request = _Request(
            method=method.upper(),
            url=self._url(path),
            path=path,
            params=params,
            json_body=json_body,
            body=body,
            headers=body.headers(sent),
            max_bytes=max_bytes,
            min_rate=min_rate,
            follow_redirects=True,
            stream_above_buffer=True,
            timeout=None,
        )
        again = (request.method in _SAFE or idempotency_key is not None) and body.rewindable
        started = time.monotonic()
        tries = [0]
        try:
            with waiting_board.outside():
                streamed = self._tried(request, tries, again=again, started=started)
        except _BusyError as busy:
            busy.answer.close()
            self._log(request, busy.answer.status, started, tries[0])
            raise OutgoingError(
                "outgoing_busy", connection=self._target.name, status=busy.answer.status
            ) from None
        except httpx2.TransportError as error:
            self._log(request, None, started, tries[0], failure=type(error).__name__)
            raise OutgoingError(
                "outgoing_unreachable", connection=self._target.name, reason=type(error).__name__
            ) from None
        if streamed.buffered:
            self._log(request, streamed.status, started, tries[0])
        try:
            if streamed.status >= 400 and streamed.status not in accept:  # noqa: PLR2004 - HTTP errors
                kind = (
                    OutgoingError if streamed.status >= 500 else OutgoingRefusedError  # noqa: PLR2004 - HTTP server errors
                )
                raise kind("outgoing_answer", connection=self._target.name, status=streamed.status)
            yield streamed
        finally:
            streamed.close()

    def relay(  # noqa: PLR0913 - full relayed HTTP request with limits
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | HeaderItems | None = None,
        content: BodyContent | None = None,
        timeout: TimeoutLimit = None,
        max_bytes: int | None = None,
        min_rate: float = STREAM_MIN_RATE,
        _board: bool = True,
    ) -> StreamedAnswer:
        """Relays a full request built by a library under the connection's protections.

        The URL (including its query string) is sent unchanged after checking origin, base path
        and resolved IP addresses. Every HTTP status is returned as a `StreamedAnswer`; redirects
        are not followed here so the library's next request is checked again. After retries for
        idempotent calls, a remaining 429/502/503/504 is returned to the library.
        """
        checked_url, rel_path = self._checked_relay_url(url)
        cleaned = self._checked_relay_headers(headers, checked_url)
        declared_len = _declared_length(cleaned)
        body = _prepare_body(content, self._target.name, declared_len, min_rate)
        has_idem = any(name.lower() == "idempotency-key" for name, _ in cleaned)
        request = _Request(
            method=method.upper(),
            url=checked_url,
            path=rel_path,
            params=None,
            json_body=None,
            body=body,
            headers=body.headers(cleaned),
            max_bytes=max_bytes,
            min_rate=min_rate,
            follow_redirects=False,
            stream_above_buffer=True,
            timeout=timeout,
        )
        again = (request.method in _SAFE or has_idem) and body.rewindable
        started = time.monotonic()
        tries = [0]
        board = waiting_board.outside() if _board else contextlib.nullcontext()
        try:
            with board:
                streamed = self._tried(request, tries, again=again, started=started)
        except _BusyError as busy:
            streamed = busy.answer
        except httpx2.TransportError as error:
            self._log(request, None, started, tries[0], failure=type(error).__name__)
            raise OutgoingError(
                "outgoing_unreachable", connection=self._target.name, reason=type(error).__name__
            ) from None
        if streamed.buffered:
            self._log(request, streamed.status, started, tries[0])
        return streamed

    def _checked_call_headers(
        self, headers: Mapping[str, str] | None, idempotency_key: str | None
    ) -> list[tuple[str, str]]:
        own_header = self._target.header.lower() if self._target.header else None
        sent: list[tuple[str, str]] = []
        for name, value in (headers or {}).items():
            lower = name.lower()
            if lower in _HIDDEN or (own_header is not None and lower == own_header):
                raise OutgoingRefusedError(
                    "outgoing_header_not_allowed", connection=self._target.name
                )
            if lower != "accept-encoding":
                sent.append((name, value))
        if idempotency_key is not None:
            sent.append(("Idempotency-Key", idempotency_key))
        return sent

    def _checked_relay_headers(
        self, headers: Mapping[str, str] | HeaderItems | None, url: httpx2.URL
    ) -> list[tuple[str, str]]:
        items: Sequence[tuple[str, str]] = (
            list(headers.items()) if isinstance(headers, Mapping) else list(headers or ())
        )
        own_header = self._target.header.lower() if self._target.header else None
        cleaned: list[tuple[str, str]] = []
        for name, value in items:
            lower = name.lower()
            if lower == "proxy-authorization":
                raise OutgoingRefusedError(
                    "outgoing_header_not_allowed", connection=self._target.name
                )
            if self._target.auth != "none" and (
                lower in _HIDDEN or (own_header is not None and lower == own_header)
            ):
                raise OutgoingRefusedError(
                    "outgoing_header_not_allowed", connection=self._target.name
                )
            if lower == "host":
                if not _host_matches(value, url):
                    raise OutgoingRefusedError(
                        "outgoing_host_refused", connection=self._target.name
                    )
                continue
            if lower == "accept-encoding":
                continue
            cleaned.append((name, value))
        return cleaned

    def _checked_relay_url(self, raw: str) -> tuple[httpx2.URL, str]:
        if not raw or any(c.isspace() for c in raw):
            raise OutgoingRefusedError("outgoing_host_refused", connection=self._target.name)
        parts = urlsplit(raw)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
        ):
            raise OutgoingRefusedError("outgoing_host_refused", connection=self._target.name)
        try:
            parts.port  # noqa: B018 - raises on invalid port
        except ValueError:
            raise OutgoingRefusedError(
                "outgoing_host_refused", connection=self._target.name
            ) from None
        url = httpx2.URL(raw)
        if not self._same_origin(url):
            raise OutgoingRefusedError("outgoing_host_refused", connection=self._target.name)
        raw_path = parts.path or "/"
        if "\\" in raw_path:
            raise OutgoingRefusedError("outgoing_path_invalid", connection=self._target.name)
        segments = [s for s in raw_path.split("/") if s]
        if any(s in {".", ".."} or "%2e" in s.lower() or "%2f" in s.lower() for s in segments):
            raise OutgoingRefusedError("outgoing_path_invalid", connection=self._target.name)
        base_prefix = (self._base.path or "/").rstrip("/")
        if base_prefix and raw_path != base_prefix and not raw_path.startswith(f"{base_prefix}/"):
            raise OutgoingRefusedError("outgoing_path_invalid", connection=self._target.name)
        rel_path = raw_path[len(base_prefix) :].lstrip("/")
        return url, rel_path

    def _tried(
        self, request: _Request, tries: list[int], *, again: bool, started: float
    ) -> StreamedAnswer:
        """Sends the request, and again while stamina says so; counts the tries in `tries`."""
        answer: StreamedAnswer | None = None
        last_busy: StreamedAnswer | None = None
        for trying in retries.retry_context(
            on=self._again if again else _never,
            attempts=self._attempts,
            # stamina also stops before a wait that would end after it: no `Retry-After` outlasts
            # the time of a call in a request.
            timeout=REQUEST_CALL_SECONDS if waiting_board.is_request_worker() else None,
            wait_initial=0.5,
            wait_max=10.0,
        ):
            with trying:
                if last_busy is not None:
                    last_busy.close()
                    last_busy = None
                if tries[0] > 0:
                    request.body.rewind()
                tries[0] += 1
                answer = self._send(request, started, tries)
                if answer.status in _AGAIN:
                    last_busy = answer
                    raise _BusyError(answer, self._retry_after(answer))
        if answer is None:  # pragma: no cover - stamina always tries once
            raise OutgoingError("outgoing_unreachable", connection=self._target.name, reason="none")
        return answer

    def _url(self, path: str) -> httpx2.URL:
        """The address of `path` below the base address, which it never leaves."""
        if "://" in path or path.startswith("//") or "?" in path or "#" in path or "\\" in path:
            raise OutgoingRefusedError("outgoing_path_invalid", connection=self._target.name)
        segments = [s for s in path.split("/") if s]
        if any(s in {".", ".."} or "%2e" in s.lower() or "%2f" in s.lower() for s in segments):
            raise OutgoingRefusedError("outgoing_path_invalid", connection=self._target.name)
        base = self._base.path or "/"
        if not segments:
            joined = base
        else:
            joined = (base if base.endswith("/") else f"{base}/") + "/".join(segments)
            if path.endswith("/"):
                joined += "/"
        return httpx2.URL(self._base._replace(path=joined).geturl())

    def _send(self, request: _Request, started: float, tries: list[int]) -> StreamedAnswer:
        """One try: the request, and (for `call`/`stream`) same-origin redirects of GET/HEAD."""
        connect_limit, read_limit = self._limits(request.timeout)
        span = connect_limit + read_limit
        if waiting_board.is_request_worker():
            left = started + REQUEST_CALL_SECONDS - time.monotonic()
            if left <= 0:
                raise OutgoingError("outgoing_request_too_long", connection=self._target.name)
            connect_limit = min(connect_limit, REQUEST_CONNECT_SECONDS, left)
            read_limit = min(read_limit, left)
            span = left
        deadline = time.monotonic() + span
        client = self._client(connect_limit, read_limit)
        keep_open = False
        try:
            built = client.build_request(
                request.method,
                request.url,
                params=request.params,
                json=request.json_body,
                content=request.body.payload(),
                headers=request.headers,
            )
            hops = _REDIRECTS + 1 if request.follow_redirects else 1
            for _ in range(hops):
                answer, built = self._one(
                    client,
                    built,
                    request=request,
                    deadline=deadline,
                    started=started,
                    tries=tries,
                )
                if answer is not None:
                    keep_open = not answer.buffered
                    return answer
            raise OutgoingRefusedError("outgoing_redirect_refused", connection=self._target.name)
        finally:
            if not keep_open:
                client.close()

    def _one(  # noqa: PLR0913 - one hop inside _send
        self,
        client: httpx2.Client,
        built: httpx2.Request,
        *,
        request: _Request,
        deadline: float,
        started: float,
        tries: list[int],
    ) -> tuple[StreamedAnswer | None, httpx2.Request]:
        """Sends one hop; returns the answer or the next redirect request."""
        self._check_host(built.url)
        response = client.send(built, stream=True)
        keep_response = False
        try:
            location = response.headers.get("location")
            if request.follow_redirects and response.is_redirect and location is not None:
                target = built.url.join(location)
            else:
                answer = self._receive(
                    client,
                    response,
                    request=request,
                    deadline=deadline,
                    started=started,
                    tries=tries,
                )
                keep_response = not answer.buffered
                return answer, built
        finally:
            if not keep_response:
                response.close()
        if request.method not in _FOLLOWED or not self._same_origin(target):
            raise OutgoingRefusedError("outgoing_redirect_refused", connection=self._target.name)
        return None, client.build_request(request.method, target, headers=request.headers)

    def _limits(self, override: TimeoutLimit) -> tuple[float, float]:
        connect = min(self._target.connect_seconds, MOST_SECONDS)
        read = min(self._target.read_seconds, MOST_SECONDS)
        if override is None:
            return connect, read
        if isinstance(override, tuple):
            req_connect, req_read = override
        else:
            req_connect = req_read = override
        if req_connect is not None and req_connect > 0:
            connect = min(connect, float(req_connect))
        if req_read is not None and req_read > 0:
            read = min(read, float(req_read))
        return connect, read

    def _client(self, connect_limit: float, read_limit: float) -> httpx2.Client:
        target = self._target
        timeout = httpx2.Timeout(read_limit, connect=connect_limit)
        # An answer as it is sent: the size limit then counts what arrives, never what a small
        # packed answer would grow to (a gzip or Brotli bomb).
        headers: dict[str, str] = {"Accept-Encoding": "identity"}
        auth: tuple[str, str] | None = None
        if target.auth == "bearer" and target.secret:
            headers["Authorization"] = f"Bearer {target.secret}"
        elif target.auth == "header" and target.header and target.secret:
            headers[target.header] = target.secret
        elif target.auth == "basic" and target.secret:
            user, _, password = target.secret.partition(":")
            auth = (user, password)
        return httpx2.Client(
            base_url="",
            headers=headers,
            auth=auth,
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            verify=self._verify(),
            transport=self._transport,
        )

    def _verify(self) -> ssl.SSLContext | bool:
        """The system's certificates, or the connection's own authority; never off."""
        if self._target.ca_pem is None:
            return True
        return ssl.create_default_context(cadata=self._target.ca_pem)

    def _check_host(self, url: httpx2.URL) -> None:
        """The host of the base address, resolved to addresses a call may reach."""
        if not self._same_origin(url):
            raise OutgoingRefusedError("outgoing_host_refused", connection=self._target.name)
        host = url.host
        port = url.port or (443 if url.scheme == "https" else 80)
        try:
            addresses = self._resolve(host, port)
        except OSError:
            raise httpx2.ConnectError(f"{host} not resolved") from None
        if not addresses or any(refused_address(a) for a in addresses):
            raise OutgoingRefusedError("outgoing_host_refused", connection=self._target.name)

    def _same_origin(self, url: httpx2.URL) -> bool:
        base = self._base
        default = 443 if base.scheme == "https" else 80
        return (
            url.scheme == base.scheme
            and url.host == (base.hostname or "")
            and (url.port or default) == (base.port or default)
        )

    def _receive(  # noqa: PLR0913 - decides buffered vs streamed response
        self,
        client: httpx2.Client,
        response: httpx2.Response,
        *,
        request: _Request,
        deadline: float,
        started: float,
        tries: list[int],
    ) -> StreamedAnswer:
        encoding = response.headers.get("content-encoding", "identity").strip().lower()
        if encoding not in {"", "identity"}:
            raise OutgoingRefusedError("outgoing_packed", encoding=encoding)
        declared = _declared_length(response.headers.multi_items())
        if request.max_bytes is not None and declared is not None and declared > request.max_bytes:
            raise OutgoingRefusedError("outgoing_too_large", most=request.max_bytes)
        raw_headers = tuple(response.headers.multi_items())
        if not request.stream_above_buffer:
            limit = BUFFER_BYTES if request.max_bytes is None else request.max_bytes
            return StreamedAnswer(
                response.status_code, raw_headers, body=_read_buffered(response, limit, deadline)
            )
        if declared is not None and declared > BUFFER_BYTES:
            self._require_stream_allowed()
            return self._live_answer(
                client,
                response,
                raw_headers=raw_headers,
                iterator=response.iter_bytes(),
                prefix=b"",
                request=request,
                started=started,
                tries=tries,
            )
        return self._buffer_or_stream(
            client,
            response,
            raw_headers=raw_headers,
            request=request,
            deadline=deadline,
            started=started,
            tries=tries,
        )

    def _buffer_or_stream(  # noqa: PLR0913 - buffers up to BUFFER_BYTES, switches to stream above
        self,
        client: httpx2.Client,
        response: httpx2.Response,
        *,
        raw_headers: tuple[tuple[str, str], ...],
        request: _Request,
        deadline: float,
        started: float,
        tries: list[int],
    ) -> StreamedAnswer:
        body = bytearray()
        iterator = response.iter_bytes()
        for chunk in iterator:
            if request.max_bytes is not None and len(body) + len(chunk) > request.max_bytes:
                raise OutgoingRefusedError("outgoing_too_large", most=request.max_bytes)
            if len(body) + len(chunk) > BUFFER_BYTES:
                self._require_stream_allowed()
                body += chunk
                return self._live_answer(
                    client,
                    response,
                    raw_headers=raw_headers,
                    iterator=iterator,
                    prefix=bytes(body),
                    request=request,
                    started=started,
                    tries=tries,
                )
            body += chunk
            if time.monotonic() > deadline:
                raise httpx2.ReadTimeout("the whole answer took too long")
        return StreamedAnswer(response.status_code, raw_headers, body=bytes(body))

    def _live_answer(  # noqa: PLR0913 - bundles live streaming state
        self,
        client: httpx2.Client,
        response: httpx2.Response,
        *,
        raw_headers: tuple[tuple[str, str], ...],
        iterator: Iterator[bytes],
        prefix: bytes,
        request: _Request,
        started: float,
        tries: list[int],
    ) -> StreamedAnswer:
        status = response.status_code
        attempts = tries[0]

        def on_finish(total_bytes: int, failure: str | None) -> None:
            self._log(request, status, started, attempts, failure=failure, total_bytes=total_bytes)

        live = _StreamContext(
            connection=self._target.name,
            response=response,
            client=client,
            iterator=iterator,
            prefix=prefix,
            max_bytes=request.max_bytes,
            min_rate=request.min_rate,
            on_finish=on_finish,
        )
        return StreamedAnswer(status, raw_headers, live=live)

    def _require_stream_allowed(self) -> None:
        if waiting_board.is_request_worker():
            raise OutgoingRefusedError("outgoing_stream_in_request", connection=self._target.name)

    def _retry_after(self, answer: StreamedAnswer) -> float | None:
        """The seconds `Retry-After` asks for; `None` without one or one that cannot be read."""
        value = answer.headers.get("retry-after", "").strip()
        if value.isdigit():
            return float(value)
        try:
            when = email.utils.parsedate_to_datetime(value)
        except TypeError, ValueError:
            return None
        return max(0.0, (when - self._clock()).total_seconds())

    @staticmethod
    def _again(error: BaseException) -> bool | float:
        """Whether, and after how long, stamina tries a call that may be tried again."""
        if isinstance(error, _BusyError):
            if error.wait is None:
                return True
            return error.wait if error.wait <= RETRY_AFTER_MAX else False
        return isinstance(error, httpx2.TransportError)

    def _log(  # noqa: PLR0913 - one log line with optional failure and stream byte count
        self,
        request: _Request,
        status: int | None,
        started: float,
        attempts: int,
        *,
        failure: str | None = None,
        total_bytes: int | None = None,
    ) -> None:
        """One line per call: never the query, a header, the body or the base address's path.

        The path of a webhook's address often holds its secret; the connection's name says where
        the call went, and the path below the base address what it asked for.
        """
        fields: dict[str, object] = {
            "connection": self._target.name,
            "method": request.method,
            "path": request.path,
            "status": status,
            "ms": round((time.monotonic() - started) * 1000),
            "attempts": attempts,
        }
        if total_bytes is not None:
            fields["bytes"] = total_bytes
        if failure is None and status is not None and status < 400:  # noqa: PLR2004 - HTTP errors
            logger.info(Event.OUTGOING_CALL, extra=fields)
            return
        logger.warning(Event.OUTGOING_FAILED, extra={**fields, "failure": failure or "status"})


def _read_buffered(response: httpx2.Response, max_bytes: int, deadline: float) -> bytes:
    body = bytearray()
    for chunk in response.iter_bytes():
        body += chunk
        if len(body) > max_bytes:
            raise OutgoingRefusedError("outgoing_too_large", most=max_bytes)
        if time.monotonic() > deadline:
            raise httpx2.ReadTimeout("the whole answer took too long")
    return bytes(body)


@dataclass(frozen=True, slots=True)
class FilePart:
    """A file of a `multipart/form-data` body.

    Attributes:
        field: The form field it goes in, such as `files`.
        filename: The name the service sees.
        content: Its bytes, or a file opened for reading in binary; read as the body is sent.
        content_type: Its media type.
    """

    field: str
    filename: str
    content: bytes | IO[bytes]
    content_type: str = "application/octet-stream"


@dataclass(slots=True)
class _Segment:
    """A piece of a multipart body: bytes, or a file from `start` for `length` bytes."""

    data: bytes | IO[bytes]
    start: int = 0
    length: int | None = None


class Multipart(io.RawIOBase):
    """A `multipart/form-data` body (RFC 7578) of fields and files, the form many services take.

    The body is a file that reads its parts as it is sent, so that a large file never lies in
    memory whole: `stream(..., content=form, headers=form.headers)` sends it, and tries it again
    after a failure when every file can seek. `call(..., content=form.to_bytes(),
    headers=form.headers)` sends a small one buffered. A companion service such as Gotenberg takes
    its documents so (UI-20).

    Raises:
        ValueError: A boundary of its own that a header or the body could not carry: at most 70
            letters, digits and `'+_-.` (RFC 2046).
    """

    def __init__(
        self,
        fields: Mapping[str, str] | Sequence[tuple[str, str]] = (),
        files: Sequence[FilePart] = (),
        *,
        boundary: str | None = None,
    ) -> None:
        super().__init__()
        if boundary is not None and not _BOUNDARY.fullmatch(boundary):
            raise ValueError("a boundary is 1 to 70 letters, digits and '+_-. (RFC 2046)")
        self.boundary = boundary or f"aquarium-{secrets.token_hex(16)}"
        pieces: list[bytes | FilePart] = []
        for name, value in fields.items() if isinstance(fields, Mapping) else fields:
            pieces.append(self._head(name) + b"\r\n" + value.encode() + b"\r\n")
        for part in files:
            pieces.append(self._head(part.field, part.filename, part.content_type) + b"\r\n")
            pieces.extend((part, b"\r\n"))
        pieces.append(f"--{self.boundary}--\r\n".encode())
        self._segments = _segments(pieces)
        self._seekable = all(s.length is not None for s in self._segments)
        self._index = self._local = self._position = 0

    @property
    def headers(self) -> dict[str, str]:
        """The header that names the body's form and its boundary."""
        return {"Content-Type": f"multipart/form-data; boundary={self.boundary}"}

    def to_bytes(self) -> bytes:
        """The whole body, for `call`; files are read to their end.

        Raises:
            ValueError: It holds more than `BUFFER_BYTES` (10 MiB): such a form goes with
                `stream`, which reads it as it is sent (DAT-10).
        """
        if self._seekable:
            self.seek(0)
        body = bytearray()
        while piece := self.read(_STREAM_CHUNK):
            body += piece
            if len(body) > BUFFER_BYTES:
                raise ValueError("a form above 10 MiB is sent with stream, never buffered (DAT-10)")
        return bytes(body)

    def readable(self) -> bool:
        """It is read from its start to its end."""
        return True

    def seekable(self) -> bool:
        """Whether it can start again: every file of it can seek."""
        return self._seekable

    def tell(self) -> int:
        """How far it has been read."""
        return self._position

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        """Goes to a place in the body; only when every file can seek."""
        if not self._seekable:
            raise io.UnsupportedOperation("a file of the form cannot seek")
        total = sum(s.length or 0 for s in self._segments)
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self._position, io.SEEK_END: total}[whence]
        target = min(max(0, base + offset), total)
        self._index, self._local, self._position = len(self._segments), 0, target
        before = 0
        for index, segment in enumerate(self._segments):
            if target < before + (segment.length or 0):
                self._index, self._local = index, target - before
                if not isinstance(segment.data, bytes):
                    segment.data.seek(segment.start + self._local)
                break
            before += segment.length or 0
        return target

    def readinto(self, buffer: Buffer) -> int:
        """Reads the next bytes of the body into `buffer`; 0 at its end."""
        view = memoryview(buffer).cast("B")
        while self._index < len(self._segments):
            segment = self._segments[self._index]
            wanted = len(view)
            if segment.length is not None:
                wanted = min(wanted, segment.length - self._local)
            if isinstance(segment.data, bytes):
                piece = segment.data[self._local : self._local + wanted]
            else:
                piece = segment.data.read(wanted) if wanted else b""
            if not piece:
                self._next_segment()
                continue
            view[: len(piece)] = piece
            self._local += len(piece)
            self._position += len(piece)
            return len(piece)
        return 0

    def _next_segment(self) -> None:
        """Goes on to the next piece; a file that can seek starts at its place."""
        self._index, self._local = self._index + 1, 0
        if self._index < len(self._segments) and self._seekable:
            following = self._segments[self._index]
            if not isinstance(following.data, bytes):
                following.data.seek(following.start)

    def _head(self, name: str, filename: str | None = None, content_type: str = "") -> bytes:
        """The lines that open a part."""
        disposition = f'form-data; name="{_form_quoted(name)}"'
        if filename is not None:
            disposition += f'; filename="{_form_quoted(filename)}"'
        lines = [f"--{self.boundary}", f"Content-Disposition: {disposition}"]
        if content_type:
            if any(c in content_type for c in "\r\n"):
                raise ValueError("a media type has no line break")
            lines.append(f"Content-Type: {content_type}")
        return ("\r\n".join(lines) + "\r\n").encode()


# What a boundary of the caller's own may hold: a header carries it without quotes (RFC 2046).
_BOUNDARY = re.compile(r"[0-9A-Za-z'+_.-]{1,70}")


def _form_quoted(text: str) -> str:
    """A name or file name in a part's header, as browsers write it (WHATWG, RFC 7578 §4.2)."""
    return text.replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")


def _segments(pieces: Sequence[bytes | FilePart]) -> list[_Segment]:
    """The body's pieces, bytes run together, each file with its place when it can seek."""
    segments: list[_Segment] = []
    for piece in pieces:
        data = piece if isinstance(piece, bytes) else piece.content
        if isinstance(data, bytes):
            last = segments[-1].data if segments else None
            if isinstance(last, bytes):
                segments[-1] = _Segment(last + data, 0, len(last) + len(data))
            else:
                segments.append(_Segment(data, 0, len(data)))
        else:
            seekable, start, length = _file_range(data)
            segments.append(_Segment(data, start, length if seekable else None))
    return segments


def _declared_length(headers: Sequence[tuple[str, str]]) -> int | None:
    for name, value in headers:
        if name.lower() == "content-length" and value.strip().isdigit():
            return int(value.strip())
    return None


def _host_matches(header_value: str, url: httpx2.URL) -> bool:
    default = 443 if url.scheme == "https" else 80
    expected_port = url.port or default
    raw = header_value.strip()
    parts = urlsplit(f"{url.scheme}://{raw}")
    if not parts.hostname:
        return False
    try:
        port = parts.port or default
    except ValueError:
        return False
    return parts.hostname.lower() == url.host.lower() and port == expected_port


@dataclass(slots=True)
class _PreparedBody:
    """An outgoing request body: buffered bytes, a rewindable file, or a stream."""

    connection: str
    buffered: bytes | None = None
    make_stream: Callable[[], Iterator[bytes]] | None = None
    rewind_fn: Callable[[], None] | None = None
    content_length: int | None = None
    rewindable: bool = True

    def payload(self) -> bytes | Iterator[bytes] | None:
        if self.make_stream is not None:
            return self.make_stream()
        return self.buffered

    def rewind(self) -> None:
        if self.rewind_fn is not None:
            self.rewind_fn()

    def headers(self, base: list[tuple[str, str]]) -> list[tuple[str, str]]:
        if self.content_length is None:
            return base
        filtered = [
            (name, value)
            for name, value in base
            if name.lower() not in {"content-length", "transfer-encoding"}
        ]
        filtered.append(("Content-Length", str(self.content_length)))
        return filtered


def _prepare_body(
    content: BodyContent | None,
    connection: str,
    declared_len: int | None,
    min_rate: float,
) -> _PreparedBody:
    if content is None:
        return _PreparedBody(connection)
    if isinstance(content, bytes | bytearray | memoryview):
        return _prepare_bytes(bytes(content), connection, min_rate)
    if hasattr(content, "read"):
        return _prepare_file(cast("IO[bytes]", content), connection, declared_len, min_rate)
    return _prepare_iterable(content, connection, declared_len, min_rate)


def _prepare_bytes(data: bytes, connection: str, min_rate: float) -> _PreparedBody:
    if len(data) <= BUFFER_BYTES:
        return _PreparedBody(connection, buffered=data, content_length=len(data))
    if waiting_board.is_request_worker():
        raise OutgoingRefusedError("outgoing_stream_in_request", connection=connection)

    def chunks() -> Iterator[bytes]:
        guard = _RateGuard(connection, min_rate)
        for offset in range(0, len(data), _STREAM_CHUNK):
            piece = data[offset : offset + _STREAM_CHUNK]
            guard.record(len(piece))
            yield piece

    return _PreparedBody(connection, make_stream=chunks, content_length=len(data), rewindable=True)


def _file_range(file: IO[bytes]) -> tuple[bool, int, int | None]:
    if not (callable(getattr(file, "seekable", None)) and file.seekable()):
        return False, 0, None
    try:
        start = file.tell()
        file.seek(0, io.SEEK_END)
        end = file.tell()
        file.seek(start)
    except OSError, ValueError:
        return False, 0, None
    return True, start, max(0, end - start)


def _read_bounded_file(file: IO[bytes], connection: str) -> bytes:
    buf = bytearray()
    while piece := file.read(_STREAM_CHUNK):
        if len(buf) + len(piece) > BUFFER_BYTES:
            raise OutgoingRefusedError("outgoing_stream_in_request", connection=connection)
        buf += piece
    return bytes(buf)


def _prepare_file(
    file: IO[bytes], connection: str, declared_len: int | None, min_rate: float
) -> _PreparedBody:
    seekable, start, remaining = _file_range(file)
    size = remaining if remaining is not None else declared_len
    if size is not None and size > BUFFER_BYTES and waiting_board.is_request_worker():
        raise OutgoingRefusedError("outgoing_stream_in_request", connection=connection)
    if remaining is None and waiting_board.is_request_worker():
        buffered = _read_bounded_file(file, connection)
        return _PreparedBody(connection, buffered=buffered, content_length=len(buffered))

    def chunks() -> Iterator[bytes]:
        guard = _RateGuard(connection, min_rate)
        while piece := file.read(_STREAM_CHUNK):
            guard.record(len(piece))
            yield piece

    def rewind() -> None:
        if seekable:
            file.seek(start)

    return _PreparedBody(
        connection,
        make_stream=chunks,
        rewind_fn=rewind if seekable else None,
        content_length=size,
        rewindable=seekable,
    )


def _prepare_iterable(
    source: Iterable[bytes], connection: str, declared_len: int | None, min_rate: float
) -> _PreparedBody:
    if (
        declared_len is not None
        and declared_len > BUFFER_BYTES
        and waiting_board.is_request_worker()
    ):
        raise OutgoingRefusedError("outgoing_stream_in_request", connection=connection)
    if waiting_board.is_request_worker():
        buf = bytearray()
        for piece in source:
            if len(buf) + len(piece) > BUFFER_BYTES:
                raise OutgoingRefusedError("outgoing_stream_in_request", connection=connection)
            buf += piece
        return _PreparedBody(connection, buffered=bytes(buf), content_length=len(buf))

    def chunks() -> Iterator[bytes]:
        guard = _RateGuard(connection, min_rate)
        for piece in source:
            if piece:
                guard.record(len(piece))
                yield piece

    return _PreparedBody(
        connection, make_stream=chunks, content_length=declared_len, rewindable=False
    )


@dataclass(frozen=True, slots=True)
class _Request:
    """One request as prepared for sending."""

    method: str
    url: httpx2.URL
    path: str  # below the base address, as the caller named it: the log's
    params: Mapping[str, str] | None
    json_body: JsonValue
    body: _PreparedBody
    headers: list[tuple[str, str]]
    max_bytes: int | None
    min_rate: float
    follow_redirects: bool
    stream_above_buffer: bool
    timeout: TimeoutLimit


class _BusyError(Exception):
    """The service answered 429, 502, 503 or 504; tried again if the call allows it."""

    def __init__(self, answer: StreamedAnswer, wait: float | None) -> None:
        super().__init__(answer.status)
        self.answer = answer
        self.wait = wait


def _never(_error: BaseException) -> bool:
    return False


def is_timeout_error(error: OutgoingError) -> bool:
    """Whether an `OutgoingError` came from a timeout or a stream below its minimum rate."""
    if error.message_key == "outgoing_too_slow":
        return True
    reason = str(error.params.get("reason", ""))
    return any(word in reason for word in _TIMEOUT_REASONS)


def _httpx2_error(error: OutgoingError, request: httpx2.Request) -> httpx2.TransportError:
    reason = str(error.params.get("reason", ""))
    if reason == "ConnectTimeout":
        return httpx2.ConnectTimeout(str(error), request=request)
    if is_timeout_error(error):
        return httpx2.ReadTimeout(str(error), request=request)
    return httpx2.ConnectError(str(error), request=request)


def _extension_timeout(extensions: Mapping[str, object]) -> TimeoutLimit:
    raw = extensions.get("timeout")
    if not isinstance(raw, Mapping):
        return None
    connect = raw.get("connect")
    read = raw.get("read")
    c_val = float(connect) if isinstance(connect, int | float) else None
    r_val = float(read) if isinstance(read, int | float) else None
    if c_val is None and r_val is None:
        return None
    return (c_val, r_val)


class _Httpx2SyncStream(httpx2.SyncByteStream):
    def __init__(self, answer: StreamedAnswer, request: httpx2.Request) -> None:
        self._answer = answer
        self._request = request

    def __iter__(self) -> Iterator[bytes]:
        try:
            yield from self._answer.chunks()
        except OutgoingError as error:
            raise _httpx2_error(error, self._request) from error

    def close(self) -> None:
        self._answer.close()


class _Httpx2Transport(httpx2.BaseTransport):
    """Routes an `httpx2.Client` through `Outgoing.relay` (UI-20, STK-06)."""

    def __init__(
        self, caller: Outgoing, *, max_bytes: int | None = None, min_rate: float = STREAM_MIN_RATE
    ) -> None:
        self._caller = caller
        self._max_bytes = max_bytes
        self._min_rate = min_rate

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        body = _sync_request_body(request)
        try:
            answer = self._caller.relay(
                request.method,
                str(request.url),
                headers=request.headers.multi_items(),
                content=body,
                timeout=_extension_timeout(request.extensions),
                max_bytes=self._max_bytes,
                min_rate=self._min_rate,
            )
        except OutgoingError as error:
            raise _httpx2_error(error, request) from error
        return httpx2.Response(
            status_code=answer.status,
            headers=list(answer.raw_headers),
            stream=_Httpx2SyncStream(answer, request),
            request=request,
        )


def _sync_request_body(request: httpx2.Request) -> BodyContent | None:
    if hasattr(request, "_content"):
        raw = request.content
        return raw if raw else None
    stream = request.stream
    if isinstance(stream, Iterable):
        return stream
    return None


def _next_sync(iterator: Iterator[bytes]) -> bytes | None:
    return next(iterator, None)


async def _next_async(iterator: AsyncIterator[bytes]) -> bytes | None:
    try:
        return await iterator.__anext__()
    except StopAsyncIteration:
        return None


def _async_to_sync_chunks(stream: AsyncIterator[bytes]) -> Iterator[bytes]:
    while True:
        chunk = anyio.from_thread.run(_next_async, stream)
        if chunk is None:
            return
        if chunk:
            yield chunk


class _Httpx2AsyncStream(httpx2.AsyncByteStream):
    def __init__(self, answer: StreamedAnswer, request: httpx2.Request) -> None:
        self._answer = answer
        self._request = request

    async def __aiter__(self) -> AsyncIterator[bytes]:
        iterator = iter(self._answer.chunks())
        try:
            while True:
                with waiting_board.outside():
                    chunk = await anyio.to_thread.run_sync(_next_sync, iterator)
                if chunk is None:
                    return
                yield chunk
        except OutgoingError as error:
            raise _httpx2_error(error, self._request) from error

    async def aclose(self) -> None:
        await anyio.to_thread.run_sync(self._answer.close)


class _Httpx2AsyncTransport(httpx2.AsyncBaseTransport):
    """Routes an `httpx2.AsyncClient` through `Outgoing.relay` in a worker thread."""

    def __init__(
        self, caller: Outgoing, *, max_bytes: int | None = None, min_rate: float = STREAM_MIN_RATE
    ) -> None:
        self._caller = caller
        self._max_bytes = max_bytes
        self._min_rate = min_rate

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        body: BodyContent | None
        if hasattr(request, "_content"):
            raw = request.content
            body = raw if raw else None
        else:
            stream = request.stream
            body = (
                _async_to_sync_chunks(stream.__aiter__())
                if isinstance(stream, httpx2.AsyncByteStream)
                else None
            )

        def call_relay() -> StreamedAnswer:
            return self._caller.relay(
                request.method,
                str(request.url),
                headers=request.headers.multi_items(),
                content=body,
                timeout=_extension_timeout(request.extensions),
                max_bytes=self._max_bytes,
                min_rate=self._min_rate,
                _board=False,
            )

        try:
            with waiting_board.outside():
                answer = await anyio.to_thread.run_sync(call_relay)
        except OutgoingError as error:
            raise _httpx2_error(error, request) from error
        return httpx2.Response(
            status_code=answer.status,
            headers=list(answer.raw_headers),
            stream=_Httpx2AsyncStream(answer, request),
            request=request,
        )


def httpx2_transport(
    caller: Outgoing,
    *,
    max_bytes: int | None = None,
    min_rate: float = STREAM_MIN_RATE,
) -> httpx2.BaseTransport:
    """Returns a synchronous `httpx2` transport routed through `caller` (STK-06, UI-20)."""
    return _Httpx2Transport(caller, max_bytes=max_bytes, min_rate=min_rate)


def httpx2_async_transport(
    caller: Outgoing,
    *,
    max_bytes: int | None = None,
    min_rate: float = STREAM_MIN_RATE,
) -> httpx2.AsyncBaseTransport:
    """Returns an asynchronous `httpx2` transport routed through `caller` (STK-06, UI-20)."""
    return _Httpx2AsyncTransport(caller, max_bytes=max_bytes, min_rate=min_rate)
