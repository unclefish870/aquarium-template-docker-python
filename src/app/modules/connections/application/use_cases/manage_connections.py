"""Use cases of the connections (UI-20, block `external-connections`).

`dir connection` lists what the program needs and how far each need is set up; `type connection`
asks the service now; `edit connection` sets where it is and how a call signs in;
`edit connection-secret` sets its secret in the app, kept encrypted; `del connection` forgets the
values. Only administrators, never from outside: whoever sets an address decides where the
program's calls go, a bridge into the home network.
"""

import logging
from collections.abc import Callable, Mapping
from datetime import datetime

from app.kernel.errors import DomainError, NotFoundError
from app.kernel.events import Event
from app.kernel.paging import behind, cut, position
from app.modules.connections.application.ports.connection_store import ConnectionStore
from app.modules.connections.application.ports.outside import Outside, Reach
from app.modules.connections.domain.connection import (
    AuthKind,
    Connection,
    ConnectionCheck,
    ConnectionList,
    ConnectionReport,
    ConnectionSummary,
    Need,
    checked_header,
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
        """A need by its name.

        Raises:
            NotFoundError: The program needs no such service (`connection_unknown`).
        """
        need = self.needs.get(name)
        if need is None:
            raise NotFoundError("connection_unknown", connection=name)
        return need

    def summary(self, name: str) -> ConnectionSummary:
        """A need with its values."""
        need = self.need(name)
        docker = self._docker(docker_name(name)) is not None
        return ConnectionSummary.of(need, self.store.get(name), docker=docker)

    def reach(self, name: str) -> Reach:
        """What a call of the connection needs, the secret included.

        Raises:
            NotFoundError: The program needs no such service.
            DomainError: The connection is not set up, or its secret is missing
                (`connection_not_ready`).
        """
        self.need(name)
        connection = self.store.get(name)
        if connection is None:
            raise DomainError("connection_not_ready", connection=name)
        secret: str | None = None
        if connection.auth != "none":
            secret = self._docker(docker_name(name)) or self.store.secret(name)
            if not secret:
                raise DomainError("connection_not_ready", connection=name)
        return Reach(
            name,
            connection.base_url,
            connection.auth,
            connection.header,
            secret,
            connection.timeout_seconds,
            ca_pem=self._docker(f"{docker_name(name)}_ca"),
        )


def _order(summary: ConnectionSummary) -> tuple[str]:
    return (summary.name,)


class ListConnections:
    """`dir connection`: what the program needs, each with how far it is set up.

    Args:
        connections: The needs and their values.
    """

    def __init__(self, connections: Connections) -> None:
        self._connections = connections

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> ConnectionList:
        """Returns one page of the needs by name; never a secret.

        Raises:
            InvocationError: The cursor is not valid.
        """
        ordered = [self._connections.summary(name) for name in sorted(self._connections.needs)]
        start = position(after, str)
        page, following = cut(behind(ordered, _order, start, descending=False), limit, _order)
        return ConnectionList(page, following)


class CheckConnection:
    """`type connection <name>`: the need, its values, and whether the service answers now.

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
            NotFoundError: The program needs no such service.
        """
        summary = self._connections.summary(name)
        if not summary.ready:
            return ConnectionCheck(summary, reachable=None)
        need = self._connections.need(name)
        probe = self._outside.probe(self._connections.reach(name), need.probe)
        return ConnectionCheck(summary, probe.reachable, probe.status, probe.ms, probe.error)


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
        dry_run: bool = False,
    ) -> ConnectionReport:
        """Sets the values; what is not given stays, a new connection needs `url`.

        Changing the way to sign in, or the scheme, host or port of the address, forgets a secret
        set in the app: it must never follow a connection to another server. The Docker secret
        stays; it goes to whatever address the connection has.

        Raises:
            NotFoundError: The program needs no such service.
            DomainError: `url` is missing for a new connection, the address, the way to sign in,
                the header or the time limit is not valid.
        """
        need = self._connections.need(name)
        old = self._connections.store.get(name)
        if url is not None:
            address = self._outside.checked_address(url)
        elif old is not None:
            address = old.base_url
        else:
            raise DomainError("connection_url_missing", connection=name)
        kind = self._auth(need, auth, old)
        same_kind = old is not None and old.auth == kind
        if header is None and same_kind and old is not None:
            header = old.header
        keep = same_kind and old is not None and same_server(old.base_url, address)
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
        )
        if not dry_run:
            self._connections.store.save(connection, keep_secret=keep)
            logger.info(
                Event.CONNECTION_CHANGED,
                extra={"connection": name, "address": address, "auth": kind},
            )
        return ConnectionReport(self._connections.summary(name), changed=not dry_run)

    @staticmethod
    def _auth(need: Need, auth: str | None, old: Connection | None) -> AuthKind:
        if auth is None:
            return old.auth if old is not None else need.auth[0]
        for kind in need.auth:
            if kind == auth:
                return kind
        raise DomainError(
            "connection_auth_invalid", connection=need.name, offered=", ".join(need.auth)
        )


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
            NotFoundError: The program needs no such service.
            DomainError: The connection is not set up, needs no secret, or the secret is not
                valid (`connection_secret_invalid`).
        """
        self._connections.need(name)
        connection = self._connections.store.get(name)
        if connection is None:
            raise DomainError("connection_not_ready", connection=name)
        plain = checked_secret(connection.auth, secret, name)
        if not dry_run:
            self._connections.store.save_secret(name, plain)
            logger.info(Event.CONNECTION_CHANGED, extra={"connection": name, "secret": "set"})
        return ConnectionReport(self._connections.summary(name), changed=not dry_run)


class DeleteConnection:
    """`del connection <name>`: forgets where the service is and its secret set in the app.

    The need stays: the program still calls the service, and says that it is not set up.

    Args:
        connections: The needs and their values.
    """

    def __init__(self, connections: Connections) -> None:
        self._connections = connections

    def __call__(self, name: str, *, dry_run: bool = False) -> ConnectionReport:
        """Forgets the values.

        Raises:
            NotFoundError: The program needs no such service, or it is not set up
                (`connection_not_set_up`).
        """
        self._connections.need(name)
        if self._connections.store.get(name) is None:
            raise NotFoundError("connection_not_set_up", connection=name)
        if not dry_run:
            self._connections.store.delete(name)
            logger.info(Event.CONNECTION_DELETED, extra={"connection": name})
        return ConnectionReport(self._connections.summary(name), changed=not dry_run)
