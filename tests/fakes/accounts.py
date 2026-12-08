"""Users and roles in memory, for the use cases' tests (QUA-09); contract tests check them."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.kernel.errors import DomainError
from app.kernel.requester import FIXED_ROLES
from app.modules.accounts import (
    AccountSummary,
    PendingCleanup,
    Preferences,
    RoleSummary,
    SignOut,
)

JOINED = datetime(2026, 10, 26, 12, tzinfo=UTC)


@dataclass
class InMemoryAccountStore:
    """Users with plain passwords and named sessions; 8 characters or more pass the rules."""

    passwords: dict[str, str] = field(default_factory=dict)
    roles: dict[str, str] = field(default_factory=dict)
    sessions: dict[str, set[str]] = field(default_factory=dict)
    retired: set[str] = field(default_factory=set)
    due: list[tuple[str, str]] = field(default_factory=list)

    def accounts(
        self, *, after: str | None = None, limit: int | None = None
    ) -> tuple[AccountSummary, ...]:
        names = [name for name in sorted(self.passwords) if after is None or name > after]
        return tuple(self._summary(name) for name in names[:limit])

    def get(self, name: str) -> AccountSummary | None:
        return self._summary(name) if name in self.passwords else None

    def is_retired(self, name: str) -> bool:
        return name in self.retired

    def check_password(self, name: str, password: str) -> None:
        if len(password) < 8 or password == name:
            raise DomainError(
                "password_invalid", detail="too short or the name", problems=("too short",)
            )

    def create(self, name: str, password: str, *, role: str, first: bool = False) -> AccountSummary:
        if first and self.passwords:
            raise DomainError("accounts_exist")
        if name in self.passwords:
            raise DomainError("account_exists", user=name)
        if name in self.retired:
            raise DomainError("account_name_retired", user=name)
        self.passwords[name] = password
        self.roles[name] = role
        return self._summary(name)

    def set_password(self, name: str, password: str) -> None:
        self.passwords[name] = password

    def end_sessions(self, name: str, keep: str | None = None, *, reason: SignOut) -> int:
        del reason  # the fake keeps no data of an ended session
        ended = self.sessions.get(name, set()) - {keep}
        self.sessions[name] = self.sessions.get(name, set()) & {keep}
        return len(ended)

    def delete(self, name: str, cleanups: Sequence[str] = ()) -> None:
        if self.passwords.pop(name, None) is not None:
            self.retired.add(name)
            self.due.extend((name, c) for c in cleanups if (name, c) not in self.due)
        self.roles.pop(name, None)
        self.sessions.pop(name, None)

    def unclean(self, name: str | None = None, most: int = 100) -> tuple[PendingCleanup, ...]:
        found: dict[str, list[str]] = {}
        for user, cleanup in [d for d in self.due if name in {None, d[0]}][:most]:
            found.setdefault(user, []).append(cleanup)
        return tuple(PendingCleanup(user, tuple(names)) for user, names in found.items())

    def cleaned(self, name: str, cleanup: str) -> None:
        if (name, cleanup) in self.due:
            self.due.remove((name, cleanup))

    def _summary(self, name: str) -> AccountSummary:
        return AccountSummary(name, self.roles[name], False, JOINED, None)


@dataclass
class InMemoryPreferences:
    """What the accounts chose; an account without a choice has the defaults."""

    chosen: dict[str, Preferences] = field(default_factory=dict)

    def get(self, name: str) -> Preferences:
        return self.chosen.get(name, Preferences())

    def forget(self, name: str) -> None:
        self.chosen.pop(name, None)


@dataclass
class InMemoryRoleStore:
    """The fixed roles and custom roles by name, over the roles of an account store's accounts."""

    accounts: InMemoryAccountStore
    own: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def roles(self) -> tuple[RoleSummary, ...]:
        return tuple(self._summary(name) for name in (*FIXED_ROLES, *self.own))

    def get(self, name: str) -> RoleSummary | None:
        return self._summary(name) if name in FIXED_ROLES or name in self.own else None

    def create(self, name: str, commands: tuple[str, ...]) -> RoleSummary:
        if name in FIXED_ROLES or name in self.own:
            raise DomainError("role_exists", role=name)
        self.own[name] = tuple(sorted(commands))
        return self._summary(name)

    def change(
        self, name: str, *, commands: tuple[str, ...], new_name: str | None = None
    ) -> RoleSummary:
        target = new_name or name
        if target != name and (target in FIXED_ROLES or target in self.own):
            raise DomainError("role_exists", role=target)
        del self.own[name]
        self.own[target] = tuple(sorted(commands))
        for account, role in self.accounts.roles.items():
            if role == name:
                self.accounts.roles[account] = target
        return self._summary(target)

    def delete(self, name: str) -> None:
        self.own.pop(name, None)

    def assign(self, account: str, role: str) -> None:
        self.accounts.roles[account] = role

    def _summary(self, name: str) -> RoleSummary:
        fixed = name in FIXED_ROLES
        members = sum(1 for role in self.accounts.roles.values() if role == name)
        return RoleSummary(name, fixed, () if fixed else self.own[name], members)
