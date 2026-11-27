"""Port of the connections: their values and secrets (UI-20, block `external-connections`)."""

from typing import Protocol

from app.modules.connections.domain.connection import Connection


class ConnectionStore(Protocol):
    """The values of the needs in this installation; secrets set in the app kept encrypted."""

    def connections(self) -> tuple[Connection, ...]:
        """Every connection with values, by name."""
        ...

    def get(self, name: str) -> Connection | None:
        """A connection by its need's name; `None` while it is not set up."""
        ...

    def save(self, connection: Connection, *, keep_secret: bool) -> None:
        """Stores the values; without `keep_secret` a secret set in the app goes."""
        ...

    def add(self, connection: Connection) -> None:
        """Stores a new named connection, without a secret.

        Raises:
            DomainError: A connection of this name exists already (`connection_exists`).
        """
        ...

    def save_secret(self, name: str, secret: str) -> None:
        """Stores a secret set in the app, encrypted; the connection has values."""
        ...

    def secret(self, name: str) -> str | None:
        """The secret set in the app; `None` without one, or when it cannot be decrypted."""
        ...

    def delete(self, name: str) -> bool:
        """Forgets a connection's values and secret; whether it had any."""
        ...
