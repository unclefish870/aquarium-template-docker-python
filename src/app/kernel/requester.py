"""Who asks for a command: a signed-in account, or the terminal (SEC-09)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Requester:
    """The account a command runs for; use cases that need it get it as `requester`.

    Attributes:
        account: The signed-in account; `None` in the terminal, which has no account.
        admin: Whether it may do what administrators do; the terminal always may.
        session: The web session the request came with, which a new password keeps signed in.
    """

    account: str | None
    admin: bool
    session: str | None = None

    @property
    def terminal(self) -> bool:
        """Whether the command came from the terminal (`docker exec`)."""
        return self.account is None


TERMINAL = Requester(None, admin=True)
