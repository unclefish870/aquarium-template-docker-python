"""Domain: what a user signs in with at another service, kept for this user alone (SEC-05).

What may be stored is fixed when the program is built: the entries of `vault.needs` in
app_config.yaml, each with whether a login name goes with the secret. Every user stores their own
value for it; a secret leaves the vault only for a function that runs for this same user.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.kernel.errors import DomainError

NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
LOGIN_MOST = 254
SECRET_MOST = 4096


@dataclass(frozen=True, slots=True)
class SecretNeed:
    """Something a user of the program may store for themselves.

    Attributes:
        name: Its name in `vault.needs`; the texts `user_secrets.name.<name>` and
            `user_secrets.purpose.<name>` tell a user what it is.
        login: Whether a login name goes with the secret, as for a user name and its password.
    """

    name: str
    login: bool = False


class SecretState(StrEnum):
    """How far a user's entry is.

    Attributes:
        MISSING: The user stored nothing yet.
        STORED: Stored; a function that runs for the user may use it.
        UNREADABLE: Stored, but the key it was encrypted with is gone (a restore without it).
        UNUSED: Stored, but the program no longer asks for it; only removing it is left.
    """

    MISSING = "missing"
    STORED = "stored"
    UNREADABLE = "unreadable"
    UNUSED = "unused"


@dataclass(frozen=True, slots=True)
class StoredSecret:
    """A user's entry as the store lists it: never the secret itself.

    Attributes:
        user: Whose it is.
        name: The need it is for.
        login: The login name, `None` without one.
        changed: When it was stored last.
        readable: Whether the secret still decrypts.
    """

    user: str
    name: str
    login: str | None
    changed: datetime
    readable: bool = True


@dataclass(frozen=True, slots=True)
class OpenedSecret:
    """What a function of the program signs in with, for the user it runs for.

    Attributes:
        login: The login name, `None` when the need has none.
        secret: The password, token or key; never in a text form of this object.
    """

    login: str | None
    secret: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class UserSecretSummary:
    """One thing the user may store, and how far it is; never the secret.

    Attributes:
        name: The need's name.
        state: Whether it is stored and can be used.
        with_login: Whether a login name goes with it.
        login: The stored login name, `None` without one.
        changed: When it was stored last, `None` while it is missing.
    """

    name: str
    state: SecretState
    with_login: bool
    login: str | None = None
    changed: datetime | None = None

    @classmethod
    def of(
        cls, name: str, need: SecretNeed | None, stored: StoredSecret | None
    ) -> UserSecretSummary:
        """The summary of a need, of a stored entry, or of both."""
        with_login = need is not None and need.login
        if stored is None:
            return cls(name, SecretState.MISSING, with_login)
        if need is None:
            state = SecretState.UNUSED
        else:
            state = SecretState.STORED if stored.readable else SecretState.UNREADABLE
        return cls(name, state, with_login, stored.login, stored.changed)


@dataclass(frozen=True, slots=True)
class UserSecretList:
    """The result of `dir user-secret`.

    Attributes:
        user: Whose entries they are.
        secrets: What the user may store, and what they stored, by name.
        next: The cursor of the next page, `None` at the end.
    """

    user: str
    secrets: tuple[UserSecretSummary, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class UserSecretReport:
    """The result of `edit user-secret` and `del user-secret`.

    Attributes:
        user: Whose entry it is.
        secret: The entry as it is now, or would be.
        changed: Whether it was changed; `False` for a dry run.
    """

    user: str
    secret: UserSecretSummary
    changed: bool = False


def checked_secret_need(name: str, *, login: bool) -> SecretNeed:
    """Returns a need of `vault.needs` after its rules.

    Raises:
        DomainError: The name is not valid (`user_secret_need_invalid`).
    """
    if not NAME.fullmatch(name):
        raise DomainError("user_secret_need_invalid", name=name)
    return SecretNeed(name, login)


def checked_value(name: str, secret: str) -> str:
    """Returns the secret as it was entered, spaces included.

    Raises:
        DomainError: It is empty, too long, or holds a line break or another control character
            (`user_secret_invalid`).
    """
    if not secret.strip() or len(secret) > SECRET_MOST or _control(secret):
        raise DomainError("user_secret_invalid", name=name, most=SECRET_MOST)
    return secret


def checked_login(need: SecretNeed, login: str | None, before: str | None) -> str | None:
    """The login name of an entry: the new one, or the stored one when none is given.

    Raises:
        DomainError: The need asks for one and none is known, or it is too long or holds a
            control character (`user_secret_login_invalid`); the need has none and one is given
            (`user_secret_login_unused`).
    """
    if not need.login:
        if login is not None:
            raise DomainError("user_secret_login_unused", name=need.name)
        return None
    plain = (before or "") if login is None else login.strip()
    if not plain or len(plain) > LOGIN_MOST or _control(plain):
        raise DomainError("user_secret_login_invalid", name=need.name, most=LOGIN_MOST)
    return plain


def _control(text: str) -> bool:
    """Whether the text holds a line break or another control character."""
    return any(unicodedata.category(character) == "Cc" for character in text)
