"""Connections to services outside the program (UI-20, block `external-connections`).

What the program needs is fixed when it is built: each service it calls is a need in
`connections.needs` of app_config.yaml, with its purpose, the ways it may sign in and the path that
tells whether it answers. Where the service is and its secret belong to the installation: an
administrator sets them in the app (`edit connection`, `edit connection-secret`), or the secret
comes from the Docker secret `connection_<name>`, which wins. A connection without its values is
"not set up"; the adapter that needs it says so when it is called.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from app.kernel.errors import DomainError

type AuthKind = Literal["none", "bearer", "header", "basic"]
# Where the secret of a connection comes from: the Docker secret, the app, nowhere yet, or none
# needed.
type SecretSource = Literal["docker", "stored", "unreadable", "missing", "none"]

AUTH_KINDS: tuple[AuthKind, ...] = ("none", "bearer", "header", "basic")
# A need's name: it is part of the Docker secret's name and of a text key.
NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
# A header of the kind `header`: a token of RFC 9110, never one that a call sets itself.
_HEADER = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}")
_RESERVED_HEADERS = frozenset(
    {"authorization", "cookie", "host", "content-length", "content-type", "idempotency-key"}
)
# The limits of a connection's time limit, in seconds; the default is the platform's.
TIMEOUT_DEFAULT = 30
TIMEOUT_MOST = 120


@dataclass(frozen=True, slots=True)
class Need:
    """A service the program calls, as it was built.

    Attributes:
        name: The name, for example `home_assistant`.
        purpose: What the program does with it, in one sentence.
        auth: The ways it may sign in; the first is the one a new connection starts with.
        probe: The path below the base address whose answer tells that the service is there;
            empty for the base address itself.
    """

    name: str
    purpose: str
    auth: tuple[AuthKind, ...]
    probe: str


@dataclass(frozen=True, slots=True)
class Connection:
    """The values of a need in this installation.

    Attributes:
        name: The need's name.
        base_url: Where the service is.
        auth: How a call signs in.
        header: The header of the kind `header`.
        stored_secret: Whether a secret was set in the app (it is kept encrypted).
        secret_readable: Whether that secret opens: a restore without the backup's key leaves
            one that does not.
        timeout_seconds: The limit of reading an answer.
        changed: When the values were last set.
    """

    name: str
    base_url: str
    auth: AuthKind
    header: str | None
    stored_secret: bool
    timeout_seconds: int
    changed: datetime
    secret_readable: bool = True


@dataclass(frozen=True, slots=True)
class ConnectionSummary:
    """A need with its values, as `dir connection` lists it; never the secret.

    Attributes:
        name: The need's name.
        purpose: What the program does with it.
        auth_offered: The ways it may sign in.
        set_up: Whether its address is set.
        base_url: Where the service is; `None` while it is not set up.
        auth: How a call signs in; `None` while it is not set up.
        header: The header of the kind `header`.
        secret: Where the secret comes from: the Docker secret `connection_<name>`, the app,
            the app but it cannot be decrypted (`unreadable`), nowhere yet (`missing`), or none
            needed.
        without_tls: Whether calls travel without TLS, readable on the network.
        timeout_seconds: The limit of reading an answer.
        changed: When the values were last set.
    """

    name: str
    purpose: str
    auth_offered: tuple[AuthKind, ...]
    set_up: bool
    base_url: str | None
    auth: AuthKind | None
    header: str | None
    secret: SecretSource
    without_tls: bool
    timeout_seconds: int
    changed: datetime | None

    @classmethod
    def of(cls, need: Need, connection: Connection | None, *, docker: bool) -> ConnectionSummary:
        """A need and its values, if it has any.

        Args:
            need: The need.
            connection: Its values, `None` while it is not set up.
            docker: Whether the Docker secret `connection_<name>` exists.
        """
        if connection is None:
            return cls(
                need.name,
                need.purpose,
                need.auth,
                set_up=False,
                base_url=None,
                auth=None,
                header=None,
                secret="docker" if docker else "missing",
                without_tls=False,
                timeout_seconds=TIMEOUT_DEFAULT,
                changed=None,
            )
        return cls(
            need.name,
            need.purpose,
            need.auth,
            set_up=True,
            base_url=connection.base_url,
            auth=connection.auth,
            header=connection.header,
            secret=secret_source(
                connection.auth,
                docker=docker,
                stored=connection.stored_secret,
                readable=connection.secret_readable,
            ),
            without_tls=urlsplit(connection.base_url).scheme == "http",
            timeout_seconds=connection.timeout_seconds,
            changed=connection.changed,
        )

    @property
    def ready(self) -> bool:
        """Whether calls can be made: set up, and with a secret if it needs one."""
        return self.set_up and self.secret not in {"missing", "unreadable"}


@dataclass(frozen=True, slots=True)
class ConnectionList:
    """The result of `dir connection`: every need by name, with its values.

    Attributes:
        connections: The needs of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    connections: tuple[ConnectionSummary, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class ConnectionReport:
    """The result of `edit connection`, `edit connection-secret` and `del connection`.

    Attributes:
        connection: The need with its values after the command.
        changed: Whether something was changed; `False` after `--dry-run`.
    """

    connection: ConnectionSummary
    changed: bool = False


@dataclass(frozen=True, slots=True)
class ConnectionCheck:
    """The result of `type connection`: the need, its values, and whether it answers now.

    Attributes:
        connection: The need with its values.
        reachable: Whether the service answered the probe; `None` while it is not ready.
        status: The HTTP status of the answer.
        ms: How long the probe took.
        error: The message key of the failure, for example `outgoing_unreachable`.
    """

    connection: ConnectionSummary
    reachable: bool | None
    status: int | None = None
    ms: int | None = None
    error: str | None = None


def secret_source(
    auth: AuthKind, *, docker: bool, stored: bool, readable: bool = True
) -> SecretSource:
    """Where the secret of a connection comes from; the Docker secret wins."""
    if auth == "none":
        return "none"
    if docker:
        return "docker"
    if stored:
        return "stored" if readable else "unreadable"
    return "missing"


def checked_need(name: str, purpose: str, auth: tuple[str, ...], probe: str) -> Need:
    """Returns a need of app_config.yaml after its rules.

    Raises:
        DomainError: The name, a way to sign in or the probe path is not valid
            (`connection_need_invalid`).
    """
    if not NAME.fullmatch(name):
        raise DomainError("connection_need_invalid", connection=name, detail="name")
    if not auth or any(a not in AUTH_KINDS for a in auth) or len(set(auth)) != len(auth):
        raise DomainError("connection_need_invalid", connection=name, detail="auth")
    if "://" in probe or probe.startswith("//") or ".." in probe.split("/") or "?" in probe:
        raise DomainError("connection_need_invalid", connection=name, detail="probe")
    kinds = tuple(k for a in auth for k in AUTH_KINDS if k == a)
    return Need(name, purpose.strip(), kinds, probe.strip())


def same_server(old: str, new: str) -> bool:
    """Whether two addresses reach the same server: scheme, host and port alike, any path."""
    first, second = urlsplit(old), urlsplit(new)
    return (first.scheme, first.hostname, first.port) == (
        second.scheme,
        second.hostname,
        second.port,
    )


def checked_header(auth: AuthKind, header: str | None, name: str) -> str | None:
    """The header of a connection: required for `header`, never for the other kinds.

    Raises:
        DomainError: It is missing, not a header name, one a call sets itself, or given for
            another kind (`connection_header_invalid`).
    """
    if auth != "header":
        if header is not None:
            raise DomainError("connection_header_invalid", connection=name)
        return None
    plain = (header or "").strip()
    if not _HEADER.fullmatch(plain) or plain.lower() in _RESERVED_HEADERS:
        raise DomainError("connection_header_invalid", connection=name)
    return plain


def checked_timeout(seconds: int | None, name: str) -> int:
    """The time limit of a connection, the default without one.

    Raises:
        DomainError: It lies outside 1 to 120 seconds (`connection_timeout_invalid`).
    """
    chosen = TIMEOUT_DEFAULT if seconds is None else seconds
    if not 1 <= chosen <= TIMEOUT_MOST:
        raise DomainError("connection_timeout_invalid", connection=name, most=TIMEOUT_MOST)
    return chosen


def checked_secret(auth: AuthKind, secret: str, name: str) -> str:
    """A secret set in the app: one line; for `basic`, `user:password`.

    Raises:
        DomainError: The connection needs no secret, the secret is empty, spans lines, or lacks
            the colon of `basic` (`connection_secret_invalid`).
    """
    plain = secret.strip()
    if (
        auth == "none"
        or not plain
        or any(c in plain for c in "\r\n\x00")
        or (auth == "basic" and ":" not in plain)
    ):
        raise DomainError("connection_secret_invalid", connection=name, auth=auth)
    return plain
