"""Calls to services outside the program (UI-20, block `external-connections`): the one way.

The canonical pattern (ARC-08): an adapter of a business module builds the request of the other
service's API, a path below the connection's base address with its parameters and body, and reads
the answer; this module sends it. It is the only module that imports `httpx2` (a structural test
keeps it so), and it holds what makes a call safe, so that no adapter has to remember it:

- **only the connection's host:** every request goes to the scheme, host and port of the base
  address, and its path stays below the base path; an absolute URL, `//host` or `..` is refused;
- **no redirect to another host:** redirects are followed here, at most three, only for `GET` and
  `HEAD`, only to the same origin and never from HTTPS to HTTP;
- **no address of the container itself or of a cloud's metadata:** loopback, link-local,
  multicast, unspecified and reserved addresses are refused after the name is resolved; private
  networks are allowed, since the services of a home network live there;
- **time limits always:** connecting, reading, writing and waiting for a pooled connection;
- **a limited answer:** an answer larger than `max_bytes` is broken off;
- **tries again only what does no harm twice:** `GET`, `HEAD`, `OPTIONS`, `PUT` and `DELETE`, or
  a call with an `Idempotency-Key`, after a failed connection, a timeout or the answers 429, 502,
  503 and 504, through stamina (`retries.py`); a `Retry-After` up to `RETRY_AFTER_MAX` seconds is
  waited for, a longer one ends the call (`outgoing_busy`);
- **the secret never shows:** it is registered for the log's mask (LOG-11), sent only in its
  header, and no error, log line or answer names it; the log names the path without its query,
  where services often put keys or personal data;
- **the certificate is always checked:** against the system's certificates (truststore), or
  against the connection's own certificate authority for a service with a self-signed one; never
  switched off. The environment is not read (`trust_env=False`): no proxy, no `.netrc`.

A call runs in the process that makes it, synchronously, like the rest of the program; one that
may take longer than a request belongs in a job (DAT-10). While it waits, with its tries, a web
worker's thread stands on its waiting board, so that the steward does not count its request as one
that uses the CPU (platform/waiting_board.py). Tests replace the network with
`httpx2.MockTransport` and the name resolution with a function of their own.
"""

import email.utils
import ipaddress
import logging
import socket
import ssl
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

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

AUTH_KINDS: tuple[AuthKind, ...] = ("none", "bearer", "header", "basic")
# The largest answer read by default; an adapter that expects more says so.
MAX_BYTES = 10 * 1024 * 1024
# The longest wait for `Retry-After` the program accepts before it gives up for now.
RETRY_AFTER_MAX = 60.0
# Tries of a call that may be tried again; the first one included.
ATTEMPTS = 3
# The time limits: connecting, and reading, writing and the pool, unless the connection sets them.
CONNECT_SECONDS = 5.0
READ_SECONDS = 30.0
MOST_SECONDS = 120.0
_REDIRECTS = 3
_SAFE = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})
_FOLLOWED = frozenset({"GET", "HEAD"})
_AGAIN = frozenset({429, 502, 503, 504})
# Headers that carry a secret; never in an error report.
_HIDDEN = frozenset({"authorization", "cookie", "proxy-authorization"})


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


def checked_base_url(url: str) -> str:
    """Returns a base address after the rules of a connection, without surrounding spaces.

    A call with an empty path goes to this address as it is (a webhook's address); a call with a
    path goes below it, as if it ended with `/`.

    Raises:
        OutgoingRefusedError: It is no `http` or `https` address with a host, or it holds a user,
            a password, a query or a fragment (`outgoing_address_invalid`).
    """
    plain = url.strip()
    parts = urlsplit(plain)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or any(c.isspace() for c in plain)
    ):
        raise OutgoingRefusedError("outgoing_address_invalid", address=_shown(plain))
    try:
        parts.port  # noqa: B018 - raises on a port that is no number
    except ValueError:
        raise OutgoingRefusedError("outgoing_address_invalid", address=_shown(plain)) from None
    return plain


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
        """Sends one request below the base address and returns the answer.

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
        sent = {**(headers or {})}
        if any(name.lower() in _HIDDEN or name == self._target.header for name in sent):
            raise OutgoingRefusedError("outgoing_header_not_allowed", connection=self._target.name)
        if idempotency_key is not None:
            sent["Idempotency-Key"] = idempotency_key
        request = _Request(
            method.upper(), self._url(path), path, params, json_body, content, sent, max_bytes
        )
        again = request.method in _SAFE or idempotency_key is not None
        started = time.monotonic()
        tries = [0]
        try:
            with waiting_board.outside():  # it waits for the service, and between the tries
                answer = self._tried(request, tries, again=again)
        except _BusyError as busy:
            self._log(request, busy.answer.status, started, tries[0])
            raise OutgoingError(
                "outgoing_busy", connection=self._target.name, status=busy.answer.status
            ) from None
        except httpx2.TransportError as error:
            self._log(request, None, started, tries[0], failure=type(error).__name__)
            raise OutgoingError(
                "outgoing_unreachable", connection=self._target.name, reason=type(error).__name__
            ) from None
        self._log(request, answer.status, started, tries[0])
        if answer.status >= 400 and answer.status not in accept:  # noqa: PLR2004 - HTTP errors
            kind = OutgoingError if answer.status >= 500 else OutgoingRefusedError  # noqa: PLR2004
            raise kind("outgoing_answer", connection=self._target.name, status=answer.status)
        return answer

    def _tried(self, request: _Request, tries: list[int], *, again: bool) -> Answer:
        """Sends the request, and again while stamina says so; counts the tries in `tries`."""
        answer: Answer | None = None
        for trying in retries.retry_context(
            on=self._again if again else _never,
            attempts=self._attempts,
            timeout=None,
            wait_initial=0.5,
            wait_max=10.0,
        ):
            with trying:
                tries[0] += 1
                answer = self._send(request)
                if answer.status in _AGAIN:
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

    def _send(self, request: _Request) -> Answer:
        """One try: the request, and the redirects to the same origin of `GET` and `HEAD`.

        The time limits of httpx hold per step; a service that sends its answer a byte at a time
        would keep the call forever. The whole try ends after both limits together.
        """
        target = self._target
        deadline = (
            time.monotonic()
            + min(target.connect_seconds, MOST_SECONDS)
            + min(target.read_seconds, MOST_SECONDS)
        )
        with self._client() as client:
            built = client.build_request(
                request.method,
                request.url,
                params=request.params,
                json=request.json_body,
                content=request.content,
                headers=request.headers,
            )
            for _ in range(_REDIRECTS + 1):
                answer, built = self._one(client, built, request, deadline)
                if answer is not None:
                    return answer
        raise OutgoingRefusedError("outgoing_redirect_refused", connection=self._target.name)

    def _one(
        self, client: httpx2.Client, built: httpx2.Request, request: _Request, deadline: float
    ) -> tuple[Answer | None, httpx2.Request]:
        """Sends one request; the answer, or the request a redirect allowed here leads to."""
        self._check_host(built.url)
        response = client.send(built, stream=True)
        try:
            location = response.headers.get("location")
            if not response.is_redirect or location is None:
                return self._read(response, request.max_bytes, deadline), built
            target = built.url.join(location)
        finally:
            response.close()
        if request.method not in _FOLLOWED or not self._same_origin(target):
            raise OutgoingRefusedError("outgoing_redirect_refused", connection=self._target.name)
        return None, client.build_request(request.method, target, headers=request.headers)

    def _client(self) -> httpx2.Client:
        target = self._target
        timeout = httpx2.Timeout(
            min(target.read_seconds, MOST_SECONDS),
            connect=min(target.connect_seconds, MOST_SECONDS),
        )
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

    @staticmethod
    def _read(response: httpx2.Response, max_bytes: int, deadline: float) -> Answer:
        encoding = response.headers.get("content-encoding", "identity").strip().lower()
        if encoding not in {"", "identity"}:
            raise OutgoingRefusedError("outgoing_packed", encoding=encoding)
        declared = response.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > max_bytes:
            raise OutgoingRefusedError("outgoing_too_large", most=max_bytes)
        body = bytearray()
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > max_bytes:
                raise OutgoingRefusedError("outgoing_too_large", most=max_bytes)
            if time.monotonic() > deadline:
                raise httpx2.ReadTimeout("the whole answer took too long")
        headers = {name.lower(): value for name, value in response.headers.items()}
        return Answer(response.status_code, headers, bytes(body))

    def _retry_after(self, answer: Answer) -> float | None:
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
    def _again(error: Exception) -> bool | float:
        """Whether, and after how long, stamina tries a call that may be tried again."""
        if isinstance(error, _BusyError):
            if error.wait is None:
                return True
            return error.wait if error.wait <= RETRY_AFTER_MAX else False
        return isinstance(error, httpx2.TransportError)

    def _log(
        self,
        request: _Request,
        status: int | None,
        started: float,
        attempts: int,
        *,
        failure: str | None = None,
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
        if failure is None and status is not None and status < 400:  # noqa: PLR2004
            logger.info(Event.OUTGOING_CALL, extra=fields)
            return
        logger.warning(Event.OUTGOING_FAILED, extra={**fields, "failure": failure or "status"})


@dataclass(frozen=True, slots=True)
class _Request:
    """One request as the caller gave it."""

    method: str
    url: httpx2.URL
    path: str  # below the base address, as the caller named it: the log's
    params: Mapping[str, str] | None
    json_body: JsonValue
    content: bytes | None
    headers: Mapping[str, str]
    max_bytes: int


class _BusyError(Exception):
    """The service answered 429, 502, 503 or 504; tried again if the call allows it."""

    def __init__(self, answer: Answer, wait: float | None) -> None:
        super().__init__(answer.status)
        self.answer = answer
        self.wait = wait


def _never(_error: Exception) -> bool:
    return False


def _shown(url: str) -> str:
    """An address for a message: without a user, a password or a query."""
    parts = urlsplit(url)
    if not parts.scheme:
        return "?"
    return f"{parts.scheme}://{parts.netloc.rsplit('@', 1)[-1]}{parts.path}"
