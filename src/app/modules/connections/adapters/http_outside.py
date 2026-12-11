"""Adapter: the way to services outside the program, through `app.platform.outgoing` (UI-20).

Block `external-connections`. A probe and a delivery are tried once and never raise: the status
page and the worker's round say what failed, and a delivery has its own plan of tries.
"""

import ipaddress
import time
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

from app.kernel.errors import AppError, DomainError
from app.modules.connections.application.ports.outside import Probe, Reach
from app.platform import outgoing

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

    def checked_address(self, url: str) -> str:
        """An address after the rules of a connection; a refused literal address is refused now.

        Raises:
            DomainError: It is not one (`outgoing_address_invalid`, `outgoing_host_refused`).
        """
        try:
            address = outgoing.checked_base_url(url)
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

    def probe(self, reach: Reach, path: str) -> Probe:
        """Asks the service once at `path`; never raises."""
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
        OutgoingRefusedError: The connection signs in, but its secret or its header is missing.
    """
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


def _since(started: float) -> int:
    return round((time.monotonic() - started) * 1000)
