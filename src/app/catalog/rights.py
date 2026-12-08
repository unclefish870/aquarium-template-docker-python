"""What a role grants (UI-04): the fixed roles by the commands' levels, a custom role by its rights.

Every account has exactly one role. The fixed roles are `read` (commands of level `read`),
`operate` (also level `operate`) and `admin` (every command). A custom role grants the commands its
rights name, of any level, but never one that manages accounts or roles (`Grant.MANAGE`); every
role grants what each account does for itself (`Grant.OWN`), such as changing its own password.
"""

from collections.abc import Iterable, Sequence

from app.catalog.commands import COMMANDS
from app.catalog.model import Command, Grant, Level
from app.kernel.requester import ADMIN, OPERATE, READ, Requester

_LEVELS = {READ: {Level.READ}, OPERATE: {Level.READ, Level.OPERATE}}


def grantable(commands: Sequence[Command] = COMMANDS) -> tuple[Command, ...]:
    """The commands a custom role can grant: every one that its role decides on."""
    return tuple(c for c in commands if c.grant is Grant.ROLE)


def granted(
    role: str, rights: Iterable[str] = (), commands: Sequence[Command] = COMMANDS
) -> frozenset[str] | None:
    """The keys of the commands a role grants; `None` for every command (`admin`).

    Args:
        role: A fixed role or a custom one.
        rights: A custom role's commands, by key; a fixed role has none, and a key of a command that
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


# aquarium:begin block external-access
def reachable_from_outside(command: Command) -> bool:
    """Whether an access from outside may ever run the command, given a role that grants it (UI-18).

    Never a command marked `reauthenticate`, never the management of accounts and roles, and never
    the management of the accesses themselves.
    """
    return not (command.reauthenticate or command.inside_only) and command.grant is not Grant.MANAGE


def outside_requester(  # noqa: PLR0913 - the user's role and the access's, each with its rights
    account: str,
    *,
    user_role: str,
    user_rights: Iterable[str],
    access_role: str,
    access_rights: Iterable[str],
    access: str,
    commands: Sequence[Command] = COMMANDS,
) -> Requester:
    """The requester of a call through an access from outside (UI-18).

    It may run what the access's role grants and its user's role grants now, never more, and never
    a command marked `reauthenticate`; its role is the access's, never `admin`, so that nothing of
    an administrator opens from outside. An access with the role `admin` grants nothing.

    Args:
        account: The access's user.
        user_role: The user's role now.
        user_rights: The commands of the user's own role, by key.
        access_role: The access's role, its OAuth scope.
        access_rights: The commands of the access's own role, by key.
        access: The access's name, for the audit log.
        commands: The catalog.
    """
    if access_role == ADMIN:
        return Requester(account, READ, frozenset(), access=access)
    closed = {c.key for c in commands if c.reauthenticate or c.inside_only}
    by_user = granted(user_role, user_rights, commands)
    by_access = granted(access_role, access_rights, commands) or frozenset()
    allowed = by_access if by_user is None else by_access & by_user
    return Requester(account, access_role, frozenset(allowed - closed), access=access)


def access_roles(
    user_role: str | None,
    user_rights: Iterable[str],
    roles: Iterable[tuple[str, Iterable[str]]],
    commands: Sequence[Command] = COMMANDS,
) -> tuple[tuple[str, bool], ...]:
    """The roles a user may give a new access, each with whether it grants `admin` commands.

    A role fits when every command it grants is one the user's role grants too; `admin` never.

    Args:
        user_role: The user's role; `None` for the terminal, whose user is not known yet.
        user_rights: The commands of the user's own role, by key.
        roles: Every role with the commands of a custom role, by key; none for a fixed one.
        commands: The catalog.

    Returns:
        The roles in the order given, each with whether it grants a command of level `admin`.
    """
    by_user = None if user_role is None else granted(user_role, user_rights, commands)
    levels = {c.key: c.level for c in commands}
    fitting: list[tuple[str, bool]] = []
    for name, rights in roles:
        if name == ADMIN:
            continue
        grants = granted(name, rights, commands) or frozenset()
        if by_user is None or grants <= by_user:
            fitting.append((name, any(levels.get(key) is Level.ADMIN for key in grants)))
    return tuple(fitting)


# aquarium:end block external-access
