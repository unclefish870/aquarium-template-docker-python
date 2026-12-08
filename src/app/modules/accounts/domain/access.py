"""Accesses from outside (UI-18, SEC-09, block `external-access`): who reaches the API, as what.

An access belongs to one user and has one role, never `admin`. A personal access token is a
token the user created; an OAuth client signs in with its client ID and secret (client
credentials) and gets short tokens of its own; an MCP connection comes from a user's consent to an
MCP client over the network (MCP-05) and gets tokens through the authorization code. The program
stores a token and a secret only as their hash.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from app.kernel.errors import DomainError, InvocationError


class AccessKind(StrEnum):
    """How an access signs in."""

    TOKEN = "token"  # noqa: S105 - a kind, no secret: a personal access token
    CLIENT = "client"  # an OAuth client with client credentials
    CONNECTION = "connection"  # an MCP client a user allowed on the consent page


# The kinds `new access` creates; an MCP connection comes only from the consent page (UI-03).
CREATED_BY_COMMAND = (AccessKind.TOKEN, AccessKind.CLIENT)


class Refusal(StrEnum):
    """Why a call through an access was refused, for the event `access_refused` (LOG-06)."""

    UNKNOWN = "unknown"  # no such token: wrong, revoked, or the access is gone
    EXPIRED = "expired"
    INACTIVE = "inactive"  # the user is switched off
    THROTTLED = "throttled"  # the address made too many wrong attempts (SEC-09)
    ADDRESS = "address"  # an address of the API an access never reaches
    ROLE = "role"  # a command outside the access's role
    RESOURCE = "resource"  # a token issued for the other door (RFC 8707)
    REGISTRATION = "registration"  # an MCP client registering itself while that is off


class Door(StrEnum):
    """Where a bearer token is used: each takes a token issued for it, or for no door (RFC 8707).

    The value is the path every resource a token names for this door begins with.
    """

    API = "/api/"
    MCP = "/mcp"


@dataclass(frozen=True, slots=True)
class Access:
    """One access from outside.

    Attributes:
        id: The running ID, which the calls per minute count by.
        name: Its name, unique per user, which the audit log and the events name.
        user: The user it belongs to and acts as.
        kind: A personal token, an OAuth client or an MCP connection.
        role: Its role and OAuth scope: `read`, `operate` or a custom role.
        created: When it was created.
        expires: When it stops working; `None` for never.
        last_used: When it was used last, `None` before its first call; written every few
            minutes at most.
        origin: For an MCP connection whose client an administrator allowed by its address,
            that address (the client's metadata document); `None` for one that registered
            itself, and for a token or a client.
    """

    id: int
    name: str
    user: str
    kind: AccessKind
    role: str
    created: datetime
    expires: datetime | None
    last_used: datetime | None
    origin: str | None = None

    def expired(self, now: datetime) -> bool:
        """Whether it stopped working at `now`."""
        return self.expires is not None and self.expires <= now


@dataclass(frozen=True, slots=True)
class CreatedAccess:
    """A new access with what is shown once: the token, or the client ID and its secret.

    Attributes:
        access: The access.
        token: The personal access token; `None` for a client.
        client_id: The client's ID; `None` for a token.
        secret: The client's secret; `None` for a token.
    """

    access: Access
    token: str | None = None
    client_id: str | None = None
    secret: str | None = None


# An access's name: a lowercase letter, then lowercase letters, digits and hyphens, at most 40.
_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
# What a connection's name keeps of its client's name: room for a number behind it.
_NAME_ROOM = 34
# The days until a new access expires when the user names none (UI-18).
DEFAULT_DAYS = 90
# The most days an access may run before it expires; beyond that, `--never`.
MAX_DAYS = 3650


@dataclass(frozen=True, slots=True)
class AccessSummary:
    """One access as the commands show it; never its token or secret.

    Attributes:
        name: Its name, unique per user.
        user: The user it belongs to.
        kind: A personal token, an OAuth client or an MCP connection.
        role: Its role.
        created: When it was created.
        expires: When it stops working; `None` for never.
        last_used: When it was used last; `None` before its first call.
        expired: Whether it stopped working already; it stays listed until it is revoked.
        origin: For an MCP connection, the address of its client's metadata document; `None`
            for a client that registered itself, and for a token or a client.
    """

    name: str
    user: str
    kind: AccessKind
    role: str
    created: datetime
    expires: datetime | None
    last_used: datetime | None
    expired: bool
    origin: str | None = None

    @classmethod
    def of(cls, access: Access, now: datetime) -> AccessSummary:
        """The summary of an access at `now`."""
        return cls(
            access.name,
            access.user,
            access.kind,
            access.role,
            access.created,
            access.expires,
            access.last_used,
            access.expired(now),
            access.origin,
        )


@dataclass(frozen=True, slots=True)
class AccessRole:
    """A role the asking user may give a new access.

    Attributes:
        name: The role.
        admin_level: Whether it grants commands of the level `admin`: the page then says plainly
            what stays closed from outside all the same.
    """

    name: str
    admin_level: bool


@dataclass(frozen=True, slots=True)
class AccessOffer:
    """What a new access of the asking user can be.

    Attributes:
        roles: The roles within the user's own, never `admin`.
        days: The days until it expires, preselected.
    """

    roles: tuple[AccessRole, ...]
    days: int = DEFAULT_DAYS


@dataclass(frozen=True, slots=True)
class AccessList:
    """The result of `dir access`: the accesses by user, then by name.

    Attributes:
        accesses: The accesses of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
        offer: What a new access of the asking user can be, for the form that creates one.
    """

    accesses: tuple[AccessSummary, ...]
    next: str | None = None
    offer: AccessOffer = AccessOffer(())


@dataclass(frozen=True, slots=True)
class AccessReport:
    """The result of `new access` and `del access`.

    The token, or the client ID and its secret, are there once, right after `new access`; the
    program keeps only their hash and never shows them again.

    Attributes:
        access: The access.
        changed: Whether something was changed; `False` after `--dry-run`.
        token: The personal access token, after creating one.
        client_id: The client's ID, after creating a client.
        secret: The client's secret, after creating a client.
    """

    access: AccessSummary
    changed: bool = False
    token: str | None = None
    client_id: str | None = None
    secret: str | None = None


def connection_name(client: str, taken: Collection[str]) -> str:
    """The name of a new MCP connection: its client's name as an access name, unique per user.

    `Claude Code` becomes `claude-code`, a second one `claude-code-2`; a name without a letter
    becomes `mcp-client`.

    Args:
        client: The name the client gave itself.
        taken: The names of the user's other accesses.
    """
    words = re.findall(r"[a-z0-9]+", client.lower())
    base = "-".join(words).lstrip("0123456789-")[:_NAME_ROOM].rstrip("-") or "mcp-client"
    name, number = base, 1
    while name in taken:
        number += 1
        name = f"{base}-{number}"
    return name


def checked_access_name(name: str) -> str:
    """Returns a new access's name without surrounding spaces.

    Raises:
        DomainError: The name breaks the pattern (`access_name_invalid`).
    """
    plain = name.strip()
    if not _NAME.fullmatch(plain):
        raise DomainError("access_name_invalid", access=plain)
    return plain


def expiry(now: datetime, days: int | None, *, never: bool) -> datetime | None:
    """When a new access expires: after `days`, 90 without; `None` for `never`.

    Raises:
        InvocationError: Both `days` and `never` are given (`access_expiry_twice`).
        DomainError: `days` lies outside 1 to 3650 (`access_days_invalid`).
    """
    if never:
        if days is not None:
            raise InvocationError("access_expiry_twice")
        return None
    chosen = DEFAULT_DAYS if days is None else days
    if not 1 <= chosen <= MAX_DAYS:
        raise DomainError("access_days_invalid", days=chosen, most=MAX_DAYS)
    return now + timedelta(days=chosen)
