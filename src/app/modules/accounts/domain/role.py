"""Roles as the role commands show and change them (UI-04, SEC-09).

Every account has exactly one role. The fixed roles `read`, `operate` and `admin` always exist
and never change; a custom role grants the commands its administrator chose, of any level, but
never the management of accounts and roles, which stays with `admin`.
"""

import re
from dataclasses import dataclass

from app.kernel.errors import DomainError
from app.kernel.requester import FIXED_ROLES

# A custom role's name: a lowercase letter, then lowercase letters, digits and hyphens, at most 40.
_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")


@dataclass(frozen=True, slots=True)
class RoleSummary:
    """One role.

    Attributes:
        name: The role's name.
        fixed: Whether it is one of the fixed roles, which follow the commands' levels.
        commands: The keys of the commands a custom role grants, sorted; empty for a fixed role.
        accounts: How many accounts have it.
    """

    name: str
    fixed: bool
    commands: tuple[str, ...]
    accounts: int


@dataclass(frozen=True, slots=True)
class RoleList:
    """The result of `dir role`: the fixed roles first, then the custom roles by name.

    Attributes:
        roles: The roles of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    roles: tuple[RoleSummary, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class RoleReport:
    """The result of `new role`, `edit role`, `del role` and `type role`.

    Attributes:
        name: The role, under its new name after a renaming.
        fixed: Whether it is a fixed role.
        commands: The keys of the commands it grants as a custom role, sorted.
        accounts: How many accounts have it.
        changed: Whether something was changed; `False` after `--dry-run` and for `type role`.
    """

    name: str
    fixed: bool
    commands: tuple[str, ...]
    accounts: int
    changed: bool = False

    @classmethod
    def of(cls, role: RoleSummary, *, changed: bool = False) -> RoleReport:
        """The report of a role as it is."""
        return cls(role.name, role.fixed, role.commands, role.accounts, changed)


def checked_role_name(name: str) -> str:
    """Returns a new custom role's name without surrounding spaces.

    Raises:
        DomainError: The name breaks the pattern (`role_name_invalid`) or is a fixed role's
            (`role_fixed`).
    """
    plain = name.strip()
    if plain in FIXED_ROLES:
        raise DomainError("role_fixed", role=plain)
    if not _NAME.fullmatch(plain):
        raise DomainError("role_name_invalid", role=plain)
    return plain


def check_changeable(role: RoleSummary) -> None:
    """Refuses to change, rename or delete a fixed role.

    Raises:
        DomainError: The role is fixed (`role_fixed`).
    """
    if role.fixed:
        raise DomainError("role_fixed", role=role.name)


def check_unused(role: RoleSummary, held: int = 0) -> None:
    """Refuses to delete a role that accounts or accesses still have.

    An account would be left without a role; an access would lose its rights, or gain those of
    a later role under the same name.

    Args:
        role: The role.
        held: How many accesses from outside have it.

    Raises:
        DomainError: Accounts have the role (`role_in_use`), or accesses (`role_held`).
    """
    if role.accounts:
        raise DomainError("role_in_use", role=role.name, accounts=role.accounts)
    if held:
        raise DomainError("role_held", role=role.name, accesses=held)


def checked_commands(wanted: tuple[str, ...], grantable: frozenset[str]) -> tuple[str, ...]:
    """Returns the keys of the commands a custom role is given, each named as typed or by its key.

    `dir job` and `dir_job` name the same command.

    Raises:
        DomainError: A name is no command, or one that manages accounts or roles
            (`role_command_unknown`).
    """
    keys = tuple(dict.fromkeys("_".join(name.split()) for name in wanted))
    for key in keys:
        if key not in grantable:
            raise DomainError("role_command_unknown", command=key.replace("_", " "))
    return keys
