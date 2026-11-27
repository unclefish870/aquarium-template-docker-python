"""The connection store in memory (QUA-09); the contract test keeps it honest."""

from dataclasses import replace

from app.kernel.errors import DomainError
from app.modules.connections.domain.connection import Connection


class FakeConnections:
    """The connection store in memory."""

    def __init__(self) -> None:
        self.rows: dict[str, Connection] = {}
        self.secrets: dict[str, str] = {}

    def connections(self) -> tuple[Connection, ...]:
        return tuple(self.rows[n] for n in sorted(self.rows))

    def get(self, name: str) -> Connection | None:
        return self.rows.get(name)

    def save(self, connection: Connection, *, keep_secret: bool) -> None:
        self.rows[connection.name] = connection
        if not keep_secret:
            self.secrets.pop(connection.name, None)
            self.rows[connection.name] = replace(connection, stored_secret=False)

    def add(self, connection: Connection) -> None:
        if connection.name in self.rows:
            raise DomainError("connection_exists", connection=connection.name)
        self.rows[connection.name] = replace(connection, stored_secret=False)

    def save_secret(self, name: str, secret: str) -> None:
        self.secrets[name] = secret
        self.rows[name] = replace(self.rows[name], stored_secret=True)

    def secret(self, name: str) -> str | None:
        return self.secrets.get(name)

    def delete(self, name: str) -> bool:
        self.secrets.pop(name, None)
        return self.rows.pop(name, None) is not None
