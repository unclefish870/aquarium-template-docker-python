"""Use cases of the roles: `dir`, `type`, `new`, `edit`, `ren` and `del role`, `edit user` (UI-04).

Only the fixed role `admin` and the terminal manage roles and give accounts their role; the
catalog keeps these commands out of every custom role. A custom role grants commands of any level,
never the management of accounts and roles.
"""

import logging
from collections.abc import Mapping

from app.kernel.errors import DomainError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.paging import behind, cut, position
from app.kernel.requester import ADMIN, FIXED_ROLES, Requester
from app.modules.accounts.application.ports.account_store import AccountStore
from app.modules.accounts.application.ports.role_store import (
    NO_HOLDERS,
    RoleHolders,
    RoleStore,
    RoleValues,
)
from app.modules.accounts.application.use_cases.manage_accounts import existing
from app.modules.accounts.domain.account import AccountReport, check_removable
from app.modules.accounts.domain.role import (
    RoleList,
    RoleReport,
    RoleSummary,
    check_changeable,
    check_unused,
    checked_commands,
    checked_role_name,
)

logger = logging.getLogger(__name__)


def _order(role: RoleSummary) -> tuple[int, str]:
    """The fixed roles first, from the least to the most, then the custom roles by name."""
    rank = FIXED_ROLES.index(role.name) if role.fixed else len(FIXED_ROLES)
    return rank, role.name


class ListRoles:
    """`dir role`: every role with the number of its accounts.

    Args:
        store: The roles.
    """

    def __init__(self, store: RoleStore) -> None:
        self._store = store

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> RoleList:
        """Returns one page of the roles: the fixed ones first, then the custom ones by name.

        Raises:
            InvocationError: The cursor is not valid.
        """
        start = position(after, int, str)
        ordered = sorted(self._store.roles(), key=_order)
        page, following = cut(behind(ordered, _order, start, descending=False), limit, _order)
        return RoleList(page, following)


class ShowRole:
    """`type role <name>`: one role with the commands it grants.

    Args:
        store: The roles.
        fixed: The commands each fixed role grants by the levels, `admin` with every command.
    """

    def __init__(self, store: RoleStore, fixed: Mapping[str, tuple[str, ...]]) -> None:
        self._store = store
        self._fixed = fixed

    def __call__(self, name: str) -> RoleReport:
        """Returns the role; a fixed role names the commands its level gives it.

        Raises:
            NotFoundError: The role does not exist.
        """
        role = existing_role(self._store, name)
        if role.fixed:
            return RoleReport(role.name, True, self._fixed.get(role.name, ()), role.accounts)
        return RoleReport.of(role)


class CreateRole:
    """`new role <name>`: a custom role, empty or granting what another role grants.

    Args:
        store: The roles.
        grantable: The keys of the commands a custom role can grant.
        fixed: The commands each fixed role grants, to start a custom role from one.
    """

    def __init__(
        self,
        store: RoleStore,
        grantable: frozenset[str],
        fixed: Mapping[str, tuple[str, ...]],
    ) -> None:
        self._store = store
        self._grantable = grantable
        self._fixed = fixed

    def __call__(
        self,
        name: str,
        *,
        like: str | None = None,
        allow: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> RoleReport:
        """Creates the role.

        Args:
            name: The new role's name.
            like: A role whose commands it starts with; of `admin`, every one a role can grant.
            allow: Further commands, separated by commas, each as typed or by its key.
            requester: Who asks.
            dry_run: Only check.

        Raises:
            NotAllowedError: The requester is no administrator.
            DomainError: The name is invalid, fixed or taken, or a command cannot be granted.
            NotFoundError: The role of `like` does not exist.
        """
        _admin_only(requester)
        name = checked_role_name(name)
        if self._store.get(name) is not None:
            raise DomainError("role_exists", role=name)
        start: tuple[str, ...] = ()
        if like is not None:
            model = existing_role(self._store, like)
            start = self._start_of(model)
        added = checked_commands(_names(allow), self._grantable)
        commands = tuple(sorted({*start, *added}))
        if dry_run:
            return RoleReport(name, False, commands, 0)
        created = self._store.create(name, commands)
        logger.info(Event.ROLE_CREATED, extra={"role": name, "commands": len(commands)})
        return RoleReport.of(created, changed=True)

    def _start_of(self, model: RoleSummary) -> tuple[str, ...]:
        if not model.fixed:
            return model.commands
        if model.name == ADMIN:
            return tuple(sorted(self._grantable))
        return tuple(key for key in self._fixed.get(model.name, ()) if key in self._grantable)


class EditRole:
    """`edit role <name> --allow … --deny …`: changes what a custom role grants.

    Accounts with the role get the change with their next request.

    Args:
        store: The roles.
        grantable: The keys of the commands a custom role can grant.
    """

    def __init__(self, store: RoleStore, grantable: frozenset[str]) -> None:
        self._store = store
        self._grantable = grantable

    def __call__(
        self,
        name: str,
        *,
        allow: str | None = None,
        deny: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> RoleReport:
        """Adds the commands of `allow` and takes those of `deny`, each a list separated by commas.

        Raises:
            NotAllowedError: The requester is no administrator.
            NotFoundError: The role does not exist.
            DomainError: The role is fixed, or a command cannot be granted.
        """
        _admin_only(requester)
        role = existing_role(self._store, name)
        check_changeable(role)
        added = checked_commands(_names(allow), self._grantable)
        taken = set(checked_commands(_names(deny), self._grantable))
        commands = tuple(sorted({*role.commands, *added} - taken))
        changed = commands != role.commands
        if dry_run or not changed:
            return RoleReport(role.name, False, commands, role.accounts)
        done = self._store.change(role.name, commands=commands)
        logger.info(
            Event.ROLE_CHANGED,
            extra={"role": role.name, "allowed": ",".join(added), "denied": ",".join(taken)},
        )
        return RoleReport.of(done, changed=True)


class RenameRole:
    """`ren role <name> <new name>`: a custom role under a new name; whatever had it keeps it.

    Its accounts, its settings values and the accesses from outside with it follow the name.

    Args:
        store: The roles.
        values: The role's settings values, which move to the new name.
        holders: The accesses from outside with the role, which move to the new name too.
    """

    def __init__(
        self, store: RoleStore, values: RoleValues, holders: RoleHolders = NO_HOLDERS
    ) -> None:
        self._store = store
        self._values = values
        self._holders = holders

    def __call__(
        self, name: str, new_name: str, *, requester: Requester, dry_run: bool = False
    ) -> RoleReport:
        """Renames the role.

        Raises:
            NotAllowedError: The requester is no administrator.
            NotFoundError: The role does not exist.
            DomainError: The role is fixed, or the new name is invalid, fixed or taken.
        """
        _admin_only(requester)
        role = existing_role(self._store, name)
        check_changeable(role)
        new_name = checked_role_name(new_name)
        if new_name == role.name:
            return RoleReport.of(role)
        if self._store.get(new_name) is not None:
            raise DomainError("role_exists", role=new_name)
        if dry_run:
            return RoleReport(new_name, False, role.commands, role.accounts)
        done = self._store.change(role.name, commands=role.commands, new_name=new_name)
        self._values.rename_role(role.name, new_name)
        self._holders.rename_role(role.name, new_name)
        logger.info(Event.ROLE_RENAMED, extra={"role": role.name, "renamed_to": new_name})
        return RoleReport.of(done, changed=True)


class DeleteRole:
    """`del role <name>`: removes a custom role that no account and no access has, with its values.

    Args:
        store: The roles.
        values: The role's settings values, which go with it.
        holders: The accesses from outside, which must not have the role.
    """

    def __init__(
        self, store: RoleStore, values: RoleValues, holders: RoleHolders = NO_HOLDERS
    ) -> None:
        self._store = store
        self._values = values
        self._holders = holders

    def __call__(self, name: str, *, requester: Requester, dry_run: bool = False) -> RoleReport:
        """Deletes the role.

        Raises:
            NotAllowedError: The requester is no administrator.
            NotFoundError: The role does not exist.
            DomainError: The role is fixed, or accounts or accesses still have it.
        """
        _admin_only(requester)
        role = existing_role(self._store, name)
        check_changeable(role)
        check_unused(role, self._holders.holding(role.name))
        if dry_run:
            return RoleReport.of(role)
        self._store.delete(role.name)
        self._values.forget_role(role.name)
        logger.info(Event.ROLE_DELETED, extra={"role": role.name})
        return RoleReport.of(role, changed=True)


class ChangeAccountRole:
    """`edit user <name> --role <role>`: gives an account another role.

    The account runs what its new role grants from its next request on; its sessions stay. An
    account never changes its own role, and the last administrator keeps `admin`.

    Args:
        accounts: The accounts.
        roles: The roles.
    """

    def __init__(self, accounts: AccountStore, roles: RoleStore) -> None:
        self._accounts = accounts
        self._roles = roles

    def __call__(
        self, name: str, *, role: str, requester: Requester, dry_run: bool = False
    ) -> AccountReport:
        """Changes the account's role.

        Raises:
            NotAllowedError: The requester is no administrator, or names its own account.
            NotFoundError: The account or the role does not exist.
            DomainError: The account is the last administrator and would lose `admin`.
        """
        _admin_only(requester)
        account = existing(self._accounts, name)
        target = existing_role(self._roles, role)
        if account.name == requester.account:
            raise NotAllowedError("role_own_account")
        if account.role == target.name:
            return AccountReport(account.name, account.role, changed=False)
        if target.name != ADMIN:
            check_removable(account, self._accounts.accounts())
        if dry_run:
            return AccountReport(account.name, target.name, changed=False)
        self._roles.assign(account.name, target.name)
        logger.info(
            Event.ACCOUNT_ROLE_CHANGED,
            extra={"user": account.name, "before": account.role, "role": target.name},
        )
        return AccountReport(account.name, target.name, changed=True)


def existing_role(store: RoleStore, name: str) -> RoleSummary:
    """The role of this name.

    Raises:
        NotFoundError: It does not exist.
    """
    role = store.get(name.strip())
    if role is None:
        raise NotFoundError("role_unknown", role=name)
    return role


def _names(text: str | None) -> tuple[str, ...]:
    """The commands of a list separated by commas, without empty entries."""
    return tuple(part.strip() for part in (text or "").split(",") if part.strip())


def _admin_only(requester: Requester) -> None:
    if not requester.admin:
        raise NotAllowedError("not_allowed")
