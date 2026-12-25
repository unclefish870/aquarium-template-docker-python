"""Connections to services outside the program (UI-20).

What the program needs is fixed when it is built: each service it calls is a need in
`connections.needs` of app_config.yaml, with its purpose, the ways it may sign in, the path that
tells whether it answers, and whether it accepts several named connections (`multiple: true`).
A need's kind says what it is: a service with an HTTP API (`http`), or a file server the file
gateway reaches, over WebDAV (`webdav`) or SFTP (`sftp`); a file server is one fixed place, never
`multiple`, and an SFTP server is known by its pinned host key.
Where a service is and its secret belong to the installation: an administrator sets a single need
with `edit connection` and `edit connection-secret`, creates named instances of a `multiple` need
with `new connection <name> --need <need>`, or provides the secret via the Docker secret
`connection_<name>`, which wins. A connection without its values is "not set up"; the adapter
that needs it says so when it is called.
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from app.kernel.errors import DomainError
from app.kernel.json_value import GROWS

# The ways a connection signs in and the kinds of services: a later version may add to both (UI-18).
type AuthKind = Annotated[Literal["none", "bearer", "header", "basic", "password", "key"], GROWS]
type NeedKind = Annotated[Literal["http", "webdav", "sftp"], GROWS]
# Where the secret of a connection comes from: the Docker secret, the app, nowhere yet, or none
# needed.
type SecretSource = Literal["docker", "stored", "unreadable", "missing", "none"]

AUTH_KINDS: tuple[AuthKind, ...] = ("none", "bearer", "header", "basic", "password", "key")
NEED_KINDS: tuple[NeedKind, ...] = ("http", "webdav", "sftp")
# A private key is a file and comes only as the Docker secret.
DOCKER_ONLY: frozenset[AuthKind] = frozenset({"key"})
# The host key of an SFTP server, as `ssh-keyscan` and `known_hosts` write it: its type and its
# key in base64, an optional comment after it.
_HOST_KEY = re.compile(
    r"(ssh-ed25519|ecdsa-sha2-nistp(256|384|521)|ssh-rsa) [A-Za-z0-9+/]+={0,2}( [^\r\n\x00]*)?"
)
# A need's name: it is part of the Docker secret's name and of a text key.
NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
# The end of the Docker secret that holds a connection's own CA (`connection_<name>_ca`): no
# named connection ends so, or its secret would be another one's CA.
CA_SUFFIX = "_ca"
# A header of the kind `header`: a token of RFC 9110, never one that a call sets itself.
_HEADER = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}")
_RESERVED_HEADERS = frozenset(
    {"authorization", "cookie", "host", "content-length", "content-type", "idempotency-key"}
)
# The limits of a connection's time limit, in seconds; the default is the platform's.
TIMEOUT_DEFAULT = 30
TIMEOUT_MOST = 600  # a companion service such as a language model may compute minutes (UI-20)


@dataclass(frozen=True, slots=True)
class Need:
    """A service the program calls, as it was built.

    Attributes:
        name: The name, for example `home_assistant` or `weather`.
        purpose: What the program does with it, in one sentence.
        auth: The ways it may sign in; the first is the one a new connection starts with.
        probe: The path below the base address whose answer tells that the service is there;
            empty for the base address itself.
        multiple: Whether administrators may create several named connections for this need.
        kind: A service with an HTTP API, or a file server over WebDAV or SFTP.
    """

    name: str
    purpose: str
    auth: tuple[AuthKind, ...]
    probe: str
    multiple: bool = False
    kind: NeedKind = "http"

    @property
    def file_server(self) -> bool:
        """Whether the file gateway reaches a file server through it (WebDAV, SFTP)."""
        return self.kind != "http"


@dataclass(frozen=True, slots=True)
class Connection:
    """The values of one connection in this installation.

    For a single need (`multiple=False`), `name` equals `need`. For a `multiple` need, `name` is
    the administrator-chosen globally unique name and `need` is the need it belongs to.

    Attributes:
        name: The connection's unique name.
        need: The need in `connections.needs` this connection belongs to.
        base_url: Where the service is.
        auth: How a call signs in.
        header: The header of the kind `header`.
        stored_secret: Whether a secret was set in the app (it is kept encrypted).
        secret_readable: Whether that secret opens: a restore without the backup's key leaves
            one that does not.
        timeout_seconds: The limit of reading an answer.
        changed: When the values were last set.
        host_key: The pinned host key of an SFTP server; `None` for every other kind.
    """

    name: str
    base_url: str
    auth: AuthKind
    header: str | None
    stored_secret: bool
    timeout_seconds: int
    changed: datetime
    secret_readable: bool = True
    need: str = ""
    host_key: str | None = None

    def __post_init__(self) -> None:
        """Defaults `need` to `name` for single-service connections."""
        if not self.need:
            object.__setattr__(self, "need", self.name)


@dataclass(frozen=True, slots=True)
class ConnectionSummary:
    """A connection with its values, as `dir connection` lists it; never the secret.

    Attributes:
        name: The connection's unique name (for a single need, the need's name).
        need: The need in `connections.needs` this connection belongs to.
        multiple: Whether the need accepts several named connections.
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
        kind: What the need is: a service (`http`) or a file server (`webdav`, `sftp`).
        host_key: The pinned host key of an SFTP server; `None` while it is not set.
    """

    name: str
    need: str
    multiple: bool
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
    kind: NeedKind = "http"
    host_key: str | None = None

    @classmethod
    def of(cls, need: Need, connection: Connection | None, *, docker: bool) -> ConnectionSummary:
        """A need and its values, if it has any.

        Args:
            need: The need.
            connection: Its values, `None` while a single need is not set up.
            docker: Whether the Docker secret `connection_<name>` exists.
        """
        if connection is None:
            return cls(
                need.name,
                need.name,
                need.multiple,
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
                kind=need.kind,
            )
        return cls(
            connection.name,
            need.name,
            need.multiple,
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
            kind=need.kind,
            host_key=connection.host_key,
        )

    @property
    def ready(self) -> bool:
        """Whether calls can be made: set up, with a secret if it needs one.

        An SFTP server also needs its pinned host key.
        """
        return (
            self.set_up
            and self.secret not in {"missing", "unreadable"}
            and (self.kind != "sftp" or self.host_key is not None)
        )


@dataclass(frozen=True, slots=True)
class NeedOffer:
    """A `multiple` need that administrators can add named connections to (`new connection`).

    Attributes:
        name: The need's name in `connections.needs`.
        purpose: What the program does with it.
        auth_offered: The ways a connection of this need may sign in.
    """

    name: str
    purpose: str
    auth_offered: tuple[AuthKind, ...]


@dataclass(frozen=True, slots=True)
class ConnectionOffer:
    """What an administrator can do beside the listed connections, for the page and `dir`.

    Attributes:
        needs: The `multiple` needs `new connection` can create named connections of.
        orphaned: Named connections stored for a need this version no longer has as
            `multiple`; they are never called, and `del connection` removes them.
    """

    needs: tuple[NeedOffer, ...] = ()
    orphaned: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ConnectionList:
    """The result of `dir connection`: single needs and named instances by name, with their values.

    Attributes:
        connections: The connections of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
        offer: The `multiple` needs that accept new named connections, and the orphaned ones.
    """

    connections: tuple[ConnectionSummary, ...]
    next: str | None = None
    offer: ConnectionOffer = ConnectionOffer()


@dataclass(frozen=True, slots=True)
class ConnectionReport:
    """The result of `new`/`edit`/`del connection` and `edit connection-secret`.

    Attributes:
        connection: The connection with its values after the command (before for a deleted
            instance of a `multiple` need).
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


def checked_need(  # noqa: PLR0913 - a need as app_config.yaml holds it
    name: str,
    purpose: str,
    auth: tuple[str, ...],
    probe: str,
    *,
    multiple: bool = False,
    kind: str = "http",
) -> Need:
    """Returns a need of app_config.yaml after its rules, but for `checked_ways`.

    Raises:
        DomainError: The name, the kind, a way to sign in or the probe path is not valid, or a
            file server is `multiple` (`connection_need_invalid`).
    """
    if not NAME.fullmatch(name):
        raise DomainError("connection_need_invalid", connection=name, detail="name")
    need_kind = next((k for k in NEED_KINDS if k == kind), None)
    if need_kind is None or (need_kind != "http" and multiple):
        raise DomainError("connection_need_invalid", connection=name, detail="kind")
    if not auth or any(a not in AUTH_KINDS for a in auth) or len(set(auth)) != len(auth):
        raise DomainError("connection_need_invalid", connection=name, detail="auth")
    if "://" in probe or probe.startswith("//") or ".." in probe.split("/") or "?" in probe:
        raise DomainError("connection_need_invalid", connection=name, detail="probe")
    kinds = tuple(k for a in auth for k in AUTH_KINDS if k == a)
    return Need(name, purpose.strip(), kinds, probe.strip(), multiple=multiple, kind=need_kind)


def checked_ways(need: Need, ways: Mapping[str, Collection[str]]) -> None:
    """Checks that the kind of a need allows every way it may sign in.

    Args:
        need: The need, after `checked_need`.
        ways: The ways each kind of service allows (the table `sign_in_way` of the reference
            database).

    Raises:
        DomainError: It does not allow one (`connection_need_invalid`).
    """
    if not set(need.auth) <= set(ways.get(need.kind, ())):
        raise DomainError("connection_need_invalid", connection=need.name, detail="auth")


def checked_host_key(kind: NeedKind, host_key: str | None, name: str) -> str | None:
    """The pinned host key of a connection: only for SFTP, one line of `known_hosts` form.

    Raises:
        DomainError: It is given for another kind, or it is no host key
            (`connection_host_key_invalid`).
    """
    if host_key is None:
        return None
    plain = " ".join(host_key.split())
    if kind != "sftp" or not _HOST_KEY.fullmatch(plain):
        raise DomainError("connection_host_key_invalid", connection=name)
    return plain


def checked_connection_name(name: str) -> str:
    """Returns a named connection's name without surrounding spaces.

    Raises:
        DomainError: The name breaks the pattern (`connection_name_invalid`).
    """
    plain = name.strip()
    if not NAME.fullmatch(plain) or plain.endswith(CA_SUFFIX):
        raise DomainError("connection_name_invalid", connection=plain)
    return plain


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
        DomainError: It lies outside 1 to `TIMEOUT_MOST` seconds (`connection_timeout_invalid`).
    """
    chosen = TIMEOUT_DEFAULT if seconds is None else seconds
    if not 1 <= chosen <= TIMEOUT_MOST:
        raise DomainError("connection_timeout_invalid", connection=name, most=TIMEOUT_MOST)
    return chosen


def checked_secret(auth: AuthKind, secret: str, name: str) -> str:
    """A secret set in the app: one line; for `basic`, `user:password`.

    A private key (`key`) is a file and comes only as the Docker secret `connection_<name>`.

    Raises:
        DomainError: The connection needs no secret, the secret is empty, spans lines, or lacks
            the colon of `basic` (`connection_secret_invalid`); its key comes only as the Docker
            secret (`connection_secret_docker_only`).
    """
    if auth in DOCKER_ONLY:
        raise DomainError("connection_secret_docker_only", connection=name)
    plain = secret.strip()
    if (
        auth == "none"
        or not plain
        or any(c in plain for c in "\r\n\x00")
        or (auth == "basic" and ":" not in plain)
    ):
        raise DomainError("connection_secret_invalid", connection=name, auth=auth)
    return plain
