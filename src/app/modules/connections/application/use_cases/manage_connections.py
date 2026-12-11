"""Use cases of the connections (UI-20).

`dir connection` lists single needs and named instances of `multiple` needs with how far each is
set up; `type connection` asks a service now; `new connection` creates a named instance for a
`multiple` need; `edit connection` sets where a service is and how a call signs in;
`edit connection-secret` sets its secret in the app, kept encrypted; `del connection` forgets a
single need's values or deletes a named instance. Only administrators, never from outside: whoever
sets an address decides where the program's calls go, a bridge into the home network.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime

from app.kernel.errors import DomainError, NotFoundError
from app.kernel.events import Event
from app.kernel.paging import behind, cut, position
from app.modules.connections.application.ports.connection_store import ConnectionStore
from app.modules.connections.application.ports.outside import Outside, Reach
from app.modules.connections.domain.connection import (
    CA_SUFFIX,
    DOCKER_ONLY,
    AuthKind,
    Connection,
    ConnectionCheck,
    ConnectionList,
    ConnectionOffer,
    ConnectionReport,
    ConnectionSummary,
    Need,
    NeedOffer,
    checked_connection_name,
    checked_header,
    checked_host_key,
    checked_secret,
    checked_timeout,
    same_server,
)

logger = logging.getLogger(__name__)

# Whether the Docker secret `connection_<name>` exists, and its value.
type DockerSecret = Callable[[str], str | None]


def docker_name(name: str) -> str:
    """The Docker secret of a connection: `connection_<name>`."""
    return f"connection_{name}"


class Connections:
    """The needs of the program and their values, as every use case of them reads them.

    Args:
        needs: The needs, by name (`connections.needs`).
        store: The values.
        docker: Reads a Docker secret.
    """

    def __init__(
        self, needs: Mapping[str, Need], store: ConnectionStore, docker: DockerSecret
    ) -> None:
        self.needs = needs
        self.store = store
        self._docker = docker

    def need(self, name: str) -> Need:
        """A need of `connections.needs` by its name.

        Raises:
            NotFoundError: The program has no such need (`connection_need_unknown`).
        """
        need = self.needs.get(name)
        if need is None:
            raise NotFoundError("connection_need_unknown", need=name)
        return need

    def resolve(self, name: str) -> tuple[Need, Connection | None]:
        """The need and stored values of one connection by its unique name.

        For a single need (`multiple=False`), `name` is the need's name and the stored values may
        be `None` while it is not set up. For a `multiple` need, `name` is a created instance's
        name.

        Raises:
            NotFoundError: No single need or created instance has this name
                (`connection_unknown`).
        """
        stored = self.store.get(name)
        if stored is not None:
            target = self.needs.get(stored.need)
            if target is not None and (target.multiple or stored.name == target.name):
                return target, stored
        target = self.needs.get(name)
        if target is not None and not target.multiple:
            return target, None
        raise NotFoundError("connection_unknown", connection=name)

    def has_docker(self, name: str) -> bool:
        """Whether the Docker secret `connection_<name>` exists."""
        return self._docker(docker_name(name)) is not None

    def summary(self, name: str) -> ConnectionSummary:
        """A single need or named instance with its values."""
        need, stored = self.resolve(name)
        return ConnectionSummary.of(need, stored, docker=self.has_docker(name))

    def for_need(self, need_name: str) -> tuple[ConnectionSummary, ...]:
        """Every connection belonging to `need_name`, by name.

        For a single need, returns that one need (set up or not). For a `multiple` need, returns
        every named instance an administrator created, sorted by name (may be empty).

        Raises:
            NotFoundError: The program has no such need (`connection_need_unknown`).
        """
        target = self.need(need_name)
        if not target.multiple:
            return (self.summary(target.name),)
        return tuple(
            ConnectionSummary.of(target, row, docker=self.has_docker(row.name))
            for row in self.store.connections()
            if row.need == target.name
        )

    def all_summaries(self, *, need: str | None = None) -> list[ConnectionSummary]:
        """Every single need and every created instance of a `multiple` need, by name."""
        if need is not None:
            return list(self.for_need(need))
        by_name: dict[str, ConnectionSummary] = {
            target.name: self.summary(target.name)
            for target in self.needs.values()
            if not target.multiple
        }
        for row in self.store.connections():
            target = self.needs.get(row.need)
            if target is not None and target.multiple:
                by_name[row.name] = ConnectionSummary.of(
                    target, row, docker=self.has_docker(row.name)
                )
        return [by_name[key] for key in sorted(by_name)]

    def orphaned(self) -> tuple[str, ...]:
        """Named connections stored for a need this version no longer has as `multiple`."""
        return tuple(row.name for row in self.store.connections() if self._orphan(row))

    def _orphan(self, row: Connection) -> bool:
        target = self.needs.get(row.need)
        return target is None or (not target.multiple and row.name != target.name)

    def offer(self) -> ConnectionOffer:
        """The `multiple` needs that accept named connections (`new connection`)."""
        return ConnectionOffer(
            tuple(
                NeedOffer(target.name, target.purpose, target.auth)
                for target in sorted(self.needs.values(), key=lambda item: item.name)
                if target.multiple
            )
        )

    def reach(self, name: str, *, need: str | None = None) -> Reach:
        """What a call of the connection needs, the secret included.

        Args:
            name: The connection's unique name (the need's name for a single need, or the
                instance's name for a `multiple` need).
            need: When given, verifies that the connection belongs to this need, so a business
                module's adapter can never call a connection of another need by mistake.

        Raises:
            NotFoundError: No such connection exists, or it belongs to another need
                (`connection_unknown`).
            DomainError: The connection is not set up, or its secret is missing
                (`connection_not_ready`).
        """
        target, connection = self.resolve(name)
        if need is not None and target.name != need:
            raise NotFoundError("connection_unknown", connection=name)
        if connection is None or (target.kind == "sftp" and connection.host_key is None):
            raise DomainError("connection_not_ready", connection=name)
        secret: str | None = None
        if connection.auth != "none":
            secret = self._docker(docker_name(name))
            if secret is None and connection.auth not in DOCKER_ONLY:
                secret = self.store.secret(name)
            if not secret:
                raise DomainError("connection_not_ready", connection=name)
        return Reach(
            name,
            connection.base_url,
            connection.auth,
            connection.header,
            secret,
            connection.timeout_seconds,
            ca_pem=self._docker(f"{docker_name(name)}{CA_SUFFIX}"),
            kind=target.kind,
            host_key=connection.host_key,
        )


def _order(summary: ConnectionSummary) -> tuple[str]:
    return (summary.name,)


def _auth(need: Need, auth: str | None, old: Connection | None) -> AuthKind:
    if auth is None:
        return old.auth if old is not None else need.auth[0]
    for kind in need.auth:
        if kind == auth:
            return kind
    raise DomainError("connection_auth_invalid", connection=need.name, offered=", ".join(need.auth))


class ListConnections:
    """`dir connection`: single needs and named instances, each with how far it is set up.

    Args:
        connections: The needs and their values.
    """

    def __init__(self, connections: Connections) -> None:
        self._connections = connections

    def __call__(
        self, *, need: str | None = None, limit: int | None = None, after: str | None = None
    ) -> ConnectionList:
        """Returns one page of the connections by name; never a secret.

        Raises:
            NotFoundError: `--need` names no need of `connections.needs`.
            InvocationError: The cursor is not valid.
        """
        ordered = self._connections.all_summaries(need=need)
        start = position(after, str)
        page, following = cut(behind(ordered, _order, start, descending=False), limit, _order)
        offer = self._connections.offer()
        if need is None:
            offer = replace(offer, orphaned=self._connections.orphaned())
        return ConnectionList(page, following, offer)


class CheckConnection:
    """`type connection <name>`: the connection, its values, and whether the service answers now.

    Args:
        connections: The needs and their values.
        outside: The way to the service.
    """

    def __init__(self, connections: Connections, outside: Outside) -> None:
        self._connections = connections
        self._outside = outside

    def __call__(self, name: str) -> ConnectionCheck:
        """Asks the service once, at the probe path of its need.

        Raises:
            NotFoundError: No single need or created instance has this name.
        """
        need, _ = self._connections.resolve(name)
        summary = self._connections.summary(name)
        if not summary.ready:
            return ConnectionCheck(summary, reachable=None)
        probe = self._outside.probe(self._connections.reach(name), need.probe)
        return ConnectionCheck(summary, probe.reachable, probe.status, probe.ms, probe.error)


class CreateConnection:
    """`new connection <name> --need <need> --url <address>`: a named instance of a `multiple` need.

    Args:
        connections: The needs and their values.
        outside: Checks the address.
        now: The current time.
    """

    def __init__(
        self, connections: Connections, outside: Outside, now: Callable[[], datetime]
    ) -> None:
        self._connections = connections
        self._outside = outside
        self._now = now

    def __call__(  # noqa: PLR0913 - the command's arguments
        self,
        name: str,
        *,
        need: str,
        url: str,
        auth: str | None = None,
        header: str | None = None,
        timeout: int | None = None,
        dry_run: bool = False,
    ) -> ConnectionReport:
        """Creates a named connection for a `multiple` need.

        Raises:
            NotFoundError: `--need` names no need of `connections.needs`.
            DomainError: The name is invalid or taken, the need does not accept multiple
                connections, or the address, sign-in way, header or time limit is invalid.
        """
        plain = checked_connection_name(name)
        target = self._connections.need(need)
        if not target.multiple:
            raise DomainError("connection_need_single", need=target.name)
        existing_need = self._connections.needs.get(plain)
        if self._connections.store.get(plain) is not None or (
            existing_need is not None and (not existing_need.multiple or plain != target.name)
        ):
            raise DomainError("connection_exists", connection=plain)
        address = self._outside.checked_address(url, target.kind)
        kind = _auth(target, auth, None)
        connection = Connection(
            plain,
            address,
            kind,
            checked_header(kind, header, plain),
            stored_secret=False,
            timeout_seconds=checked_timeout(timeout, plain),
            changed=self._now(),
            need=target.name,
        )
        if dry_run:
            return ConnectionReport(
                ConnectionSummary.of(
                    target, connection, docker=self._connections.has_docker(plain)
                ),
                changed=False,
            )
        self._connections.store.add(connection)
        logger.info(
            Event.CONNECTION_CREATED,
            extra={"connection": plain, "need": target.name, "address": address, "auth": kind},
        )
        return ConnectionReport(self._connections.summary(plain), changed=True)


class EditConnection:
    """`edit connection <name> --url <address>`: where the service is and how a call signs in.

    Args:
        connections: The needs and their values.
        outside: Checks the address.
        now: The current time.
    """

    def __init__(
        self, connections: Connections, outside: Outside, now: Callable[[], datetime]
    ) -> None:
        self._connections = connections
        self._outside = outside
        self._now = now

    def __call__(  # noqa: PLR0913 - the command's arguments
        self,
        name: str,
        *,
        url: str | None = None,
        auth: str | None = None,
        header: str | None = None,
        timeout: int | None = None,
        host_key: str | None = None,
        dry_run: bool = False,
    ) -> ConnectionReport:
        """Sets the values; what is not given stays, a single need not set up yet needs `url`.

        Changing the way to sign in, or the scheme, host or port of the address, forgets a secret
        set in the app: it must never follow a connection to another server. The Docker secret
        stays; it goes to whatever address the connection has. A pinned host key of an SFTP
        server stays only with the same server, too.

        Raises:
            NotFoundError: No single need or created instance has this name.
            DomainError: `url` is missing for a single need not set up yet, or the address, way to
                sign in, header, time limit or host key is not valid.
        """
        need, old = self._connections.resolve(name)
        if url is not None:
            address = self._outside.checked_address(url, need.kind)
        elif old is not None:
            address = old.base_url
        else:
            raise DomainError("connection_url_missing", connection=name)
        kind = _auth(need, auth, old)
        same_kind = old is not None and old.auth == kind
        if header is None and same_kind and old is not None:
            header = old.header
        keep = same_kind and old is not None and same_server(old.base_url, address)
        pinned = checked_host_key(need.kind, host_key, name)
        if pinned is not None:
            pinned = self._outside.checked_host_key(pinned, name)
        elif old is not None and same_server(old.base_url, address):
            pinned = old.host_key
        connection = Connection(
            name,
            address,
            kind,
            checked_header(kind, header, name),
            stored_secret=keep and old is not None and old.stored_secret,
            timeout_seconds=checked_timeout(
                timeout if timeout is not None or old is None else old.timeout_seconds, name
            ),
            changed=self._now(),
            need=need.name,
            host_key=pinned,
        )
        if not dry_run:
            self._connections.store.save(connection, keep_secret=keep)
            logger.info(
                Event.CONNECTION_CHANGED,
                extra={"connection": name, "need": need.name, "address": address, "auth": kind},
            )
        return ConnectionReport(self._connections.summary(name), changed=not dry_run)


class EditConnectionSecret:
    """`edit connection-secret <name>`: the connection's secret, set in the app.

    The CLI asks for it without echo; it is kept encrypted with a key derived from the program's
    secret key and never shown again. The Docker secret `connection_<name>` wins over it.

    Args:
        connections: The needs and their values.
    """

    def __init__(self, connections: Connections) -> None:
        self._connections = connections

    def __call__(self, name: str, *, secret: str, dry_run: bool = False) -> ConnectionReport:
        """Stores the secret.

        Raises:
            NotFoundError: No single need or created instance has this name.
            DomainError: The connection is not set up, needs no secret, or the secret is not
                valid (`connection_secret_invalid`).
        """
        need, connection = self._connections.resolve(name)
        if connection is None:
            raise DomainError("connection_not_ready", connection=name)
        plain = checked_secret(connection.auth, secret, name)
        if not dry_run:
            self._connections.store.save_secret(name, plain)
            logger.info(
                Event.CONNECTION_CHANGED,
                extra={"connection": name, "need": need.name, "secret": "set"},
            )
        return ConnectionReport(self._connections.summary(name), changed=not dry_run)


class DeleteConnection:
    """`del connection <name>`: forgets a single need's values, or deletes a named instance.

    For a single need, the need stays: the program still calls the service, and says that it is
    not set up. For a `multiple` need, the named instance is removed completely.

    Args:
        connections: The needs and their values.
    """

    def __init__(self, connections: Connections) -> None:
        self._connections = connections

    def __call__(self, name: str, *, dry_run: bool = False) -> ConnectionReport:
        """Forgets the values or deletes the instance.

        Raises:
            NotFoundError: No single need or created instance has this name, or a single need is
                not set up (`connection_not_set_up`).
        """
        try:
            need, connection = self._connections.resolve(name)
        except NotFoundError:
            return self._orphan(name, dry_run=dry_run)
        if connection is None:
            raise NotFoundError("connection_not_set_up", connection=name)
        before = self._connections.summary(name)
        if not dry_run:
            self._connections.store.delete(name)
            logger.info(Event.CONNECTION_DELETED, extra={"connection": name, "need": need.name})
        summary = before if need.multiple else self._connections.summary(name)
        return ConnectionReport(summary, changed=not dry_run)

    def _orphan(self, name: str, *, dry_run: bool) -> ConnectionReport:
        """Deletes a connection stored for a need this version no longer has as `multiple`."""
        stored = self._connections.store.get(name)
        if stored is None or name not in self._connections.orphaned():
            raise NotFoundError("connection_unknown", connection=name)
        if not dry_run:
            self._connections.store.delete(name)
            logger.info(Event.CONNECTION_DELETED, extra={"connection": name, "need": stored.need})
        gone = Need(stored.need, "", (stored.auth,), "", multiple=True)
        summary = ConnectionSummary.of(gone, stored, docker=self._connections.has_docker(name))
        return ConnectionReport(summary, changed=not dry_run)
