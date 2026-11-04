"""Accounts as the user commands show and change them (SEC-09, UI-04)."""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.kernel.changes import Change
from app.kernel.errors import DomainError
from app.kernel.settings import Language

# Django's rules for a user name: letters, digits and @ . + - _, at most 150 characters.
_NAME = re.compile(r"[\w.@+-]{1,150}")


@dataclass(frozen=True, slots=True)
class AccountSummary:
    """One account.

    Attributes:
        name: The name it signs in with.
        admin: Whether it is an administrator (`is_staff`).
        two_factor: Whether its second factor is switched on (block `two-factor`).
        joined: When it was created.
        last_login: When it last signed in; `None` if never.
    """

    name: str
    admin: bool
    two_factor: bool
    joined: datetime
    last_login: datetime | None


@dataclass(frozen=True, slots=True)
class AccountList:
    """The result of `dir user`: the accounts by name.

    Attributes:
        accounts: The accounts of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    accounts: tuple[AccountSummary, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class AccountReport:
    """The result of `new user`, `edit password` and `del user`.

    Attributes:
        name: The account.
        admin: Whether it is an administrator.
        changed: Whether something was changed; `False` after `--dry-run`.
        signed_out: How many sessions of the account were ended.
    """

    name: str
    admin: bool
    changed: bool
    signed_out: int = 0


class Theme(StrEnum):
    """How the interface looks for an account (UI-11)."""

    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"  # as the device is set


class SignOut(StrEnum):
    """Why an account's sessions ended while its browsers were away; they tell it (UI-03)."""

    PASSWORD = "password"  # noqa: S105 - the password changed elsewhere
    REMOVED = "removed"  # the account was deleted


# Where an ended session keeps its reason, in its data, until it expires (adapters, web).
SIGN_OUT_KEY = "aquarium_signed_out"


@dataclass(frozen=True, slots=True)
class Preferences:
    """What an account chose for itself; kept on the server, so it follows the account (UI-08).

    They are the account's settings of scope `user` (FMT-07): without its own choice an account has
    what its role or the program sets.

    Attributes:
        theme: Light, dark, or as the device is set.
        language: The language of its pages and messages (UI-15).
    """

    theme: Theme = Theme.SYSTEM
    language: Language = "en"


@dataclass(frozen=True, slots=True)
class PreferencesReport:
    """The result of `edit preference`.

    Attributes:
        name: The account.
        theme: Its theme after the command; after `--dry-run` the one it would have.
        language: Its language, likewise.
        own: The preferences it chose itself, `theme` and `language`; the others it inherits
            from its role or the program.
        changed: Whether something was changed; `False` after `--dry-run` or without a change.
        before: Its preferences before a change; `None` when nothing changed.
    """

    name: str
    theme: Theme
    language: Language
    own: tuple[str, ...]
    changed: bool
    before: Preferences | None = None

    def audit_changes(self) -> tuple[Change, ...]:
        """The preferences in effect before and after, as the settings they are (LOG-14)."""
        if self.before is None:
            return ()
        pairs = (
            ("ui.theme", self.before.theme.value, self.theme.value),
            ("ui.language", self.before.language, self.language),
        )
        return tuple(
            Change(f"user {self.name} {key}", old, new) for key, old, new in pairs if old != new
        )


def checked_name(name: str) -> str:
    """Returns a new account's name without surrounding spaces.

    Raises:
        DomainError: The name is empty, too long or holds characters Django does not allow.
    """
    plain = name.strip()
    if not _NAME.fullmatch(plain):
        raise DomainError("account_name_invalid", user=plain)
    return plain


def check_removable(target: AccountSummary, accounts: tuple[AccountSummary, ...]) -> None:
    """Refuses to remove the last administrator, so that the program never loses its owner.

    Raises:
        DomainError: The account is the only administrator.
    """
    admins = [a for a in accounts if a.admin]
    if target.admin and admins == [target]:
        raise DomainError("account_last_admin", user=target.name)
