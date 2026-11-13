"""What a role grants (UI-04): the fixed roles by the commands' levels, an own role by its rights.

Every account has exactly one role. The fixed roles are `read` (commands of level `read`),
`operate` (also level `operate`) and `admin` (every command). An own role grants the commands its
rights name, of any level, but never one that manages accounts or roles (`Grant.MANAGE`); every
role grants what each account does for itself (`Grant.OWN`), such as changing its own password.
"""

from collections.abc import Iterable, Sequence

from app.catalog.commands import COMMANDS
from app.catalog.model import Command, Grant, Level
from app.kernel.requester import ADMIN, OPERATE, READ, Requester

_LEVELS = {READ: {Level.READ}, OPERATE: {Level.READ, Level.OPERATE}}


def grantable(commands: Sequence[Command] = COMMANDS) -> tuple[Command, ...]:
    """The commands an own role can grant: every one that its role decides on."""
    return tuple(c for c in commands if c.grant is Grant.ROLE)


def granted(
    role: str, rights: Iterable[str] = (), commands: Sequence[Command] = COMMANDS
) -> frozenset[str] | None:
    """The keys of the commands a role grants; `None` for every command (`admin`).

    Args:
        role: A fixed role or an own one.
        rights: An own role's commands, by key; a fixed role has none, and a key of a command that
            manages accounts or roles, or of none at all, grants nothing.
        commands: The catalog.
    """
    if role == ADMIN:
        return None
    own = {c.key for c in commands if c.grant is Grant.OWN}
    if role in _LEVELS:
        chosen = {c.key for c in grantable(commands) if c.level in _LEVELS[role]}
    else:
        wanted = set(rights)
        chosen = {c.key for c in grantable(commands) if c.key in wanted}
    return frozenset(own | chosen)


def requester_for(
    account: str, role: str, rights: Iterable[str] = (), session: str | None = None
) -> Requester:
    """The requester of a signed-in account, with what its role grants."""
    return Requester(account, role, granted(role, rights), session)
