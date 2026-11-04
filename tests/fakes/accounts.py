"""The accounts in memory, for the use cases' tests (QUA-09); the contract test keeps it honest."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from app.kernel.errors import DomainError
from app.modules.accounts import AccountSummary, Preferences, SignOut

JOINED = datetime(2026, 10, 26, 12, tzinfo=UTC)


@dataclass
class InMemoryAccountStore:
    """Accounts with plain passwords and named sessions; 8 characters or more pass the rules."""

    passwords: dict[str, str] = field(default_factory=dict)
    admins: set[str] = field(default_factory=set)
    sessions: dict[str, set[str]] = field(default_factory=dict)

    def accounts(
        self, *, after: str | None = None, limit: int | None = None
    ) -> tuple[AccountSummary, ...]:
        names = [name for name in sorted(self.passwords) if after is None or name > after]
        return tuple(self._summary(name) for name in names[:limit])

    def get(self, name: str) -> AccountSummary | None:
        return self._summary(name) if name in self.passwords else None

    def check_password(self, name: str, password: str) -> None:
        if len(password) < 8 or password == name:
            raise DomainError("password_invalid", detail="too short or the name")

    def create(self, name: str, password: str, *, admin: bool) -> AccountSummary:
        if name in self.passwords:
            raise DomainError("account_exists", user=name)
        self.passwords[name] = password
        if admin:
            self.admins.add(name)
        return self._summary(name)

    def set_password(self, name: str, password: str) -> None:
        self.passwords[name] = password

    def end_sessions(self, name: str, keep: str | None = None, *, reason: SignOut) -> int:
        del reason  # the fake keeps no data of an ended session
        ended = self.sessions.get(name, set()) - {keep}
        self.sessions[name] = self.sessions.get(name, set()) & {keep}
        return len(ended)

    def delete(self, name: str) -> None:
        self.passwords.pop(name, None)
        self.admins.discard(name)
        self.sessions.pop(name, None)

    def _summary(self, name: str) -> AccountSummary:
        return AccountSummary(name, name in self.admins, False, JOINED, None)


@dataclass
class InMemoryPreferences:
    """What the accounts chose; an account without a choice has the defaults."""

    chosen: dict[str, Preferences] = field(default_factory=dict)

    def get(self, name: str) -> Preferences:
        return self.chosen.get(name, Preferences())

    def put(self, name: str, preferences: Preferences) -> None:
        self.chosen[name] = preferences

    def own(self, name: str) -> frozenset[str]:
        chosen = self.chosen.get(name)
        if chosen is None:
            return frozenset()
        default = Preferences()
        return frozenset(
            p for p in ("theme", "language") if getattr(chosen, p) != getattr(default, p)
        )

    def inherit(self, name: str, preference: str) -> None:
        chosen = self.chosen.get(name)
        if chosen is not None:
            self.chosen[name] = replace(chosen, **{preference: getattr(Preferences(), preference)})

    def forget(self, name: str) -> None:
        self.chosen.pop(name, None)
