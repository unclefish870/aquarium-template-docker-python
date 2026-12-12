"""Adapter: the way to services outside the program, through `app.platform.outgoing` (UI-20).

A probe and a delivery are tried once and never raise: the status page
and the worker's round say what failed, and a delivery has its own plan of tries. A file server is
probed like the file gateway reaches it: WebDAV with a `PROPFIND` through the one way, SFTP through
the gateway's SFTP adapter, which keeps the same boundaries (STK-06).
"""

import ipaddress
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from urllib.parse import urlsplit

from app.kernel.errors import AppError, DomainError
from app.modules.connections.application.ports.outside import Probe, Reach
from app.modules.connections.domain.connection import NeedKind
from app.platform import outgoing
from app.platform.gateways.file_gateway import sftp

# A probe answers the status page, which must not wait long for a service that is away.
PROBE_CONNECT = 3.0
PROBE_READ = 5.0
# A delivery: the receiver only takes the event.
DELIVERY_READ = 15.0


class HttpOutside:
    """Calls services through the one way.

    Args:
        transport: The transport; tests pass `httpx2.MockTransport`.
        resolve: Resolves a host; tests pass their own.
    """

    def __init__(
        self,
        transport: outgoing.Transport | None = None,
        resolve: outgoing.Resolver = outgoing.system_resolver,
    ) -> None:
        self._transport = transport
        self._resolve = resolve

    def checked_address(self, url: str, kind: NeedKind = "http") -> str:
        """An address after the rules of a connection; a refused literal address is refused now.

        Raises:
            DomainError: It is not one (`outgoing_address_invalid`, `outgoing_host_refused`).
        """
        try:
            address = sftp.checked_url(url) if kind == "sftp" else outgoing.checked_base_url(url)
        except AppError as error:
            raise DomainError(error.message_key, **error.params) from None
        host = urlsplit(address).hostname or ""
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            return address
        if outgoing.refused_address(str(literal)):
            raise DomainError("outgoing_host_refused", connection=address)
        return address

    def checked_host_key(self, host_key: str, name: str) -> str:
        """A host key asyncssh reads, in the gateway's SFTP adapter.

        Raises:
            DomainError: It is none (`connection_host_key_invalid`).
        """
        return sftp.checked_host_key(host_key, name)

    def probe(self, reach: Reach, path: str) -> Probe:
        """Asks the service once at `path`; never raises."""
        if reach.kind == "sftp":
            return self._sftp_once(reach, path)
        if reach.kind == "webdav":
            # A folder's address ends with a slash, as the file gateway asks for it: some servers
            # only redirect without it.
            folder = replace(reach, base_url=f"{reach.base_url.rstrip('/')}/")
            return self._once(
                lambda: caller_of(
                    folder,
                    transport=self._transport,
                    resolve=self._resolve,
                    attempts=1,
                    connect_seconds=PROBE_CONNECT,
                    read_seconds=min(PROBE_READ, reach.timeout_seconds),
                ),
                "PROPFIND",
                path.lstrip("/"),
                None,
                {"Depth": "0"},
            )
        return self._once(
            lambda: caller_of(
                reach,
                transport=self._transport,
                resolve=self._resolve,
                attempts=1,
                connect_seconds=PROBE_CONNECT,
                read_seconds=min(PROBE_READ, reach.timeout_seconds),
            ),
            "GET",
            path.lstrip("/"),
            None,
            {},
        )

    def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> Probe:
        """Posts one delivery once; never raises."""
        target = outgoing.Target("webhook", url, read_seconds=DELIVERY_READ)
        return self._once(
            lambda: outgoing.Outgoing(
                target, transport=self._transport, resolve=self._resolve, attempts=1
            ),
            "POST",
            "",
            body,
            headers,
        )

    def _sftp_once(self, reach: Reach, path: str) -> Probe:
        """Connects once and looks at the folder; never raises."""
        started = time.monotonic()
        try:
            target = sftp_target(reach, connect_seconds=PROBE_CONNECT, read_seconds=PROBE_READ)
            sftp.probe(target, path, self._resolve)
        except AppError as error:
            return Probe(reachable=False, status=None, ms=_since(started), error=error.message_key)
        except Exception:  # every failure of a server is "not reachable"
            return Probe(
                reachable=False, status=None, ms=_since(started), error="outgoing_unreachable"
            )
        return Probe(reachable=True, status=None, ms=_since(started))

    def _once(
        self,
        caller_now: Callable[[], outgoing.Outgoing],
        method: str,
        path: str,
        body: bytes | None,
        headers: Mapping[str, str],
    ) -> Probe:
        started = time.monotonic()
        try:
            caller = caller_now()
            answer = caller.call(method, path, content=body, headers=headers, max_bytes=64 * 1024)
        except AppError as error:
            status = error.params.get("status")
            return Probe(
                reachable=False,
                status=status if isinstance(status, int) else None,
                ms=_since(started),
                error=error.message_key,
            )
        return Probe(reachable=True, status=answer.status, ms=_since(started))


def caller_of(  # noqa: PLR0913 - what a caller may be given
    reach: Reach,
    *,
    transport: outgoing.Transport | None = None,
    resolve: outgoing.Resolver = outgoing.system_resolver,
    attempts: int = outgoing.ATTEMPTS,
    connect_seconds: float = outgoing.CONNECT_SECONDS,
    read_seconds: float | None = None,
) -> outgoing.Outgoing:
    """The caller of one connection as it is set up now: the one way of a need's adapter (UI-20).

    wiring.py hands the adapter of a program's need a function that asks for it at each use,
    `lambda: caller_of(parts.connections.reach("shop", need="shop"))`, so that a changed address or
    secret applies at once; the adapter knows only `Outgoing`.

    Args:
        reach: The connection, from `Connections.reach`.
        transport: The transport; tests pass `httpx2.MockTransport`.
        resolve: Resolves a host; tests pass their own.
        attempts: How often a call that may be tried again is tried.
        connect_seconds: The limit of connecting.
        read_seconds: The limit of reading; the connection's own time limit when `None`.

    Raises:
        OutgoingRefusedError: The connection signs in, but its secret or its header is missing,
            or it is no connection over HTTP (an SFTP server).
    """
    if reach.auth not in outgoing.AUTH_KINDS:
        raise outgoing.OutgoingRefusedError("outgoing_address_invalid", address=reach.base_url)
    target = outgoing.Target(
        reach.name,
        reach.base_url,
        reach.auth,
        reach.secret,
        reach.header,
        reach.ca_pem,
        connect_seconds=connect_seconds,
        read_seconds=reach.timeout_seconds if read_seconds is None else read_seconds,
    )
    return outgoing.Outgoing(target, transport=transport, resolve=resolve, attempts=attempts)


def sftp_target(
    reach: Reach,
    *,
    connect_seconds: float = outgoing.CONNECT_SECONDS,
    read_seconds: float | None = None,
) -> sftp.SftpTarget:
    """The SFTP server of a connection as the gateway's SFTP adapter reaches it.

    Raises:
        DomainError: It is no SFTP connection ready to sign in (`connection_not_ready`).
    """
    if (
        reach.kind != "sftp"
        or reach.auth not in {"password", "key"}
        or not reach.secret
        or reach.host_key is None
    ):
        raise DomainError("connection_not_ready", connection=reach.name)
    return sftp.SftpTarget(
        reach.name,
        reach.base_url,
        "key" if reach.auth == "key" else "password",
        reach.secret,
        reach.host_key,
        connect_seconds=connect_seconds,
        read_seconds=reach.timeout_seconds if read_seconds is None else read_seconds,
    )


def _since(started: float) -> int:
    return round((time.monotonic() - started) * 1000)
