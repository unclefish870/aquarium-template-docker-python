"""Port of the connections: the way to the services outside the program (UI-20)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from app.modules.connections.domain.connection import AuthKind


@dataclass(frozen=True, slots=True)
class Reach:
    """What a call of one connection needs: where, how it signs in, its limit, and its own CA."""

    name: str
    base_url: str
    auth: AuthKind
    header: str | None
    secret: str | None = field(repr=False)
    timeout_seconds: int
    ca_pem: str | None = field(default=None, repr=False)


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

    def checked_address(self, url: str) -> str:
        """An address after the rules of a connection.

        Raises:
            DomainError: It is not one (`outgoing_address_invalid`, `outgoing_host_refused`).
        """
        ...

    def probe(self, reach: Reach, path: str) -> Probe:
        """Asks a service once whether it is there; never raises, never tries again."""
        ...

    def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> Probe:
        """Posts one delivery of a webhook once; never raises."""
        ...
