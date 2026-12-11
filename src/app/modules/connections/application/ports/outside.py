"""Port of the connections: the way to the services outside the program (UI-20)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from app.modules.connections.domain.connection import AuthKind, NeedKind


@dataclass(frozen=True, slots=True)
class Reach:
    """What a call of one connection needs: where, how it signs in, its limit, its own CA.

    For an SFTP server also its pinned host key.
    """

    name: str
    base_url: str
    auth: AuthKind
    header: str | None
    secret: str | None = field(repr=False)
    timeout_seconds: int
    ca_pem: str | None = field(default=None, repr=False)
    kind: NeedKind = "http"
    host_key: str | None = None


@dataclass(frozen=True, slots=True)
class Probe:
    """Whether a service answered.

    Attributes:
        reachable: It answered with a status below 400.
        status: The HTTP status; `None` without an answer.
        ms: How long it took.
        error: The message key of the failure.
    """

    reachable: bool
    status: int | None
    ms: int
    error: str | None = None


class Outside(Protocol):
    """Calls services outside the program, by the rules of the one way (platform/outgoing.py)."""

    def checked_address(self, url: str, kind: NeedKind = "http") -> str:
        """An address after the rules of a connection of the kind: HTTP(S), or SFTP with a user.

        Raises:
            DomainError: It is not one (`outgoing_address_invalid`, `outgoing_host_refused`).
        """
        ...

    def checked_host_key(self, host_key: str, name: str) -> str:
        """A host key the SSH library reads, beyond the form the domain checks.

        Raises:
            DomainError: It is none (`connection_host_key_invalid`).
        """
        ...

    def probe(self, reach: Reach, path: str) -> Probe:
        """Asks a service once whether it is there; never raises, never tries again.

        A service answers a `GET` of the path, a WebDAV server a `PROPFIND` of it, an SFTP
        server shows its folder after the connection signed in with the pinned host key.
        """
        ...

    def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> Probe:
        """Posts one delivery of a webhook once; never raises."""
        ...
