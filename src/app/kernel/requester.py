"""Who asks for a command: a signed-in account with its role, or the terminal (SEC-09, UI-04)."""

from dataclasses import dataclass

# The fixed roles (UI-04), from the least to the most: `read` runs the commands of level `read`,
# `operate` also those of level `operate`, `admin` every command, and it alone manages accounts and
# roles; the terminal counts as `admin`.
READ, OPERATE, ADMIN = "read", "operate", "admin"
FIXED_ROLES = (READ, OPERATE, ADMIN)
# A new account's role.
DEFAULT_ROLE = OPERATE


@dataclass(frozen=True, slots=True)
class Requester:
    """The account a command runs for; use cases that need it get it as `requester`.

    Attributes:
        account: The signed-in account; `None` in the terminal, which has no account.
        role: The account's one role (UI-04): `read`, `operate`, `admin` or a custom role.
        commands: The keys of the catalog commands it may run, as its role grants them; `None` for
            every command, which only the role `admin` has.
        session: The web session the request came with, which a new password keeps signed in.
        access: The name of the access from outside the call came through (UI-18), `None` for a
            session, the terminal or a schedule; its role is `role`, never `admin`.
        agent: The call came through MCP (MCP-02): an AI agent asks, so settings an administrator
            keeps for people (`change="person"`) stay as they are.

    Raises:
        ValueError: A role other than `admin` without the commands it grants.
    """

    account: str | None
    role: str
    commands: frozenset[str] | None = None
    session: str | None = None
    access: str | None = None
    agent: bool = False

    def __post_init__(self) -> None:
        """Refuses a role other than `admin` that would grant every command."""
        if self.commands is None and self.role != ADMIN:
            raise ValueError(f"the role {self.role} needs the commands it grants")

    @property
    def admin(self) -> bool:
        """Whether it has the fixed role `admin`: other accounts' things, accounts and roles."""
        return self.role == ADMIN

    @property
    def terminal(self) -> bool:
        """Whether the command came from the terminal (`docker exec`)."""
        return self.account is None

    def may(self, command: str) -> bool:
        """Whether its role grants the catalog command with this key."""
        return self.commands is None or command in self.commands


TERMINAL = Requester(None, ADMIN)
