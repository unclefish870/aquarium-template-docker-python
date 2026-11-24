"""Port of the accounts module: the accesses from outside (UI-18, block `external-access`)."""

from datetime import datetime
from typing import Protocol

from app.modules.accounts.domain.access import Access, AccessKind, CreatedAccess, Door, Refusal


class AccessStore(Protocol):
    """The accesses and their tokens; the store keeps tokens and secrets only as their hash."""

    def check(self, token: str, now: datetime, door: Door, base: str = "") -> Access | Refusal:
        """The access a bearer token belongs to, if the token works at `now` at this door.

        A token of an OAuth client names its client's access. Below a reverse proxy's base path
        (`/aquarium`, SEC-07) a token for the door with that path works as well as one without.

        Returns:
            The access, or `Refusal.UNKNOWN` for a wrong or revoked token, `Refusal.EXPIRED`
            when the token's own time or the access's ran out, `Refusal.RESOURCE` for a token
            issued for another door (RFC 8707).
        """
        ...

    def by_client(self, client_id: str) -> Access | None:
        """The access of an OAuth client with client credentials, by its client ID; `None` else."""
        ...

    def connection(self, user: str, client_id: str) -> Access | None:
        """A user's MCP connection with a client; `None` if the user did not allow it."""
        ...

    def find(self, user: str, name: str) -> Access | None:
        """A user's access by its name; `None` if there is none."""
        ...

    def accesses(self, user: str | None) -> tuple[Access, ...]:
        """The accesses of one user, or of every user for `None`, by user and name."""
        ...

    def revoke(self, access: Access) -> None:
        """Removes the access with its token, or its client with every token the client got.

        A connection takes the tokens its client got for its user along; the client stays.
        """
        ...

    def connect(
        self,
        *,
        user: str,
        client_id: str,
        role: str,
        expires: datetime | None,
        now: datetime,
    ) -> tuple[Access, bool]:
        """Creates a user's MCP connection with a client, or replaces the one there is.

        Returns:
            The connection, and whether it replaced one, whose tokens are revoked.
        """
        ...

    def forget_clients(self, before: datetime) -> int:
        """Removes the MCP clients that came before `before` and that no user connected.

        Returns:
            How many it removed.
        """
        ...

    def forget_tokens(self, now: datetime) -> int:
        """Removes the tokens and codes that ended: expired, or rotated a while ago.

        Returns:
            How many it removed.
        """
        ...

    def used(self, access: Access, at: datetime) -> bool:
        """Notes that the access was used at `at`; written every few minutes at most.

        Returns:
            Whether it was its first use.
        """
        ...

    def create(  # noqa: PLR0913 - what an access is made of
        self,
        *,
        user: str,
        name: str,
        kind: AccessKind,
        role: str,
        expires: datetime | None,
        now: datetime,
    ) -> CreatedAccess:
        """Creates an access with a new token or a new client ID and secret, shown only now."""
        ...
