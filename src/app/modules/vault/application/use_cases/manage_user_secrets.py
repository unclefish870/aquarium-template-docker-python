"""Use cases `dir`, `edit` and `del user-secret`, and the vault the program's modules open (SEC-05).

Every user stores, replaces and removes their own entries and nobody sees those of another, an
administrator neither. Only the terminal names a user: it has none of its own, and whoever has the
terminal has the whole program. No command ever returns a secret; it leaves the vault only through
`SecretVault`, for a function that runs for the user it belongs to.
"""

import logging
from collections.abc import Callable, Mapping
from datetime import datetime

from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.paging import behind, cut, position
from app.kernel.requester import Requester
from app.modules.vault.application.ports.user_secret_store import UserSecretStore
from app.modules.vault.domain.user_secret import (
    OpenedSecret,
    SecretNeed,
    StoredSecret,
    UserSecretList,
    UserSecretReport,
    UserSecretSummary,
    checked_login,
    checked_value,
)

logger = logging.getLogger(__name__)


def _order(secret: UserSecretSummary) -> tuple[str]:
    return (secret.name,)


class SecretVault:
    """What a module of the program opens a user's secret with; it gets it from `ProjectParts`.

    Args:
        needs: What a user may store, by name (`vault.needs`).
        store: The entries.
    """

    def __init__(self, needs: Mapping[str, SecretNeed], store: UserSecretStore) -> None:
        self._needs = needs
        self._store = store

    def open(self, requester: Requester, name: str) -> OpenedSecret:
        """The requester's own login and secret for this need, never those of another user.

        Args:
            requester: Whom the function runs for; a job has the user who started it.
            name: The need, as `vault.needs` names it.

        Raises:
            NotFoundError: The program has no such need.
            InvocationError: The terminal runs the function: it is no user.
            DomainError: The user stored nothing for it, or what they stored can no longer be
                read (`user_secret_missing`); the message tells them where to enter it.
        """
        if name not in self._needs:
            raise NotFoundError("user_secret_unknown", name=name)
        if requester.account is None:
            raise InvocationError("user_secret_needs_user", name=name)
        opened = self._store.open(requester.account, name)
        if opened is None:
            raise DomainError("user_secret_missing", name=name)
        return opened


class ListUserSecrets:
    """`dir user-secret`: what the user may store, and how far each entry is.

    Args:
        needs: What a user may store, by name (`vault.needs`).
        store: The entries.
    """

    def __init__(self, needs: Mapping[str, SecretNeed], store: UserSecretStore) -> None:
        self._needs = needs
        self._store = store

    def __call__(
        self,
        user: str | None = None,
        *,
        requester: Requester,
        limit: int | None = None,
        after: str | None = None,
    ) -> UserSecretList:
        """Returns one page, by name: every need, and stored entries no need asks for any more.

        Raises:
            InvocationError: The terminal names no user, or the cursor is not valid.
            NotAllowedError: A user names another user.
            NotFoundError: The named user does not exist.
        """
        owner = _owner(self._store, user, requester, "dir user-secret")
        stored = {entry.name: entry for entry in self._store.secrets(owner)}
        ordered = [
            UserSecretSummary.of(name, self._needs.get(name), stored.get(name))
            for name in sorted({*self._needs, *stored})
        ]
        start = position(after, str)
        page, following = cut(behind(ordered, _order, start, descending=False), limit, _order)
        return UserSecretList(owner, page, following)


class EditUserSecret:
    """`edit user-secret <name>`: stores the user's secret, or replaces the one before.

    Args:
        needs: What a user may store, by name (`vault.needs`).
        store: The entries.
        now: The current time.
    """

    def __init__(
        self,
        needs: Mapping[str, SecretNeed],
        store: UserSecretStore,
        now: Callable[[], datetime],
    ) -> None:
        self._needs = needs
        self._store = store
        self._now = now

    def __call__(  # noqa: PLR0913 - the command's arguments
        self,
        name: str,
        *,
        secret: str,
        login: str | None = None,
        user: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> UserSecretReport:
        """Stores the entry; without `login` the stored login name stays.

        Raises:
            InvocationError: The terminal names no user.
            NotAllowedError: A user names another user.
            NotFoundError: The named user or the need does not exist.
            DomainError: The secret or the login name is not valid.
        """
        owner = _owner(self._store, user, requester, "edit user-secret <name>")
        need = self._needs.get(name)
        if need is None:
            raise NotFoundError("user_secret_unknown", name=name)
        plain = checked_value(name, secret)
        before = self._store.find(owner, name)
        chosen = checked_login(need, login, None if before is None else before.login)
        now = self._now()
        if not dry_run:
            self._store.save(owner, name, login=chosen, secret=plain, now=now)
            logger.info(
                Event.USER_SECRET_CHANGED,
                extra=_fields(owner, name, requester)
                | {"action": "stored" if before is None else "replaced"},
            )
        entry = UserSecretSummary.of(name, need, StoredSecret(owner, name, chosen, now))
        return UserSecretReport(owner, entry, changed=not dry_run)


class DeleteUserSecret:
    """`del user-secret <name>`: forgets the user's entry; nothing of it stays.

    Args:
        needs: What a user may store, by name (`vault.needs`).
        store: The entries.
    """

    def __init__(self, needs: Mapping[str, SecretNeed], store: UserSecretStore) -> None:
        self._needs = needs
        self._store = store

    def __call__(
        self,
        name: str,
        user: str | None = None,
        *,
        requester: Requester,
        dry_run: bool = False,
    ) -> UserSecretReport:
        """Removes the entry, also one the program no longer asks for.

        Raises:
            InvocationError: The terminal names no user.
            NotAllowedError: A user names another user.
            NotFoundError: The named user does not exist, or stored nothing under this name.
        """
        owner = _owner(self._store, user, requester, "del user-secret <name>")
        need = self._needs.get(name)
        stored = self._store.find(owner, name)
        if stored is None:
            raise NotFoundError("user_secret_not_stored", name=name, user=owner)
        if dry_run:
            return UserSecretReport(owner, UserSecretSummary.of(name, need, stored))
        self._store.delete(owner, name)
        logger.info(
            Event.USER_SECRET_CHANGED,
            extra=_fields(owner, name, requester) | {"action": "removed"},
        )
        return UserSecretReport(owner, UserSecretSummary.of(name, need, None), changed=True)


def _owner(store: UserSecretStore, user: str | None, requester: Requester, command: str) -> str:
    """Whose entries a command works on: one's own; only the terminal names a user.

    Raises:
        InvocationError: The terminal names no user; it has none of its own.
        NotAllowedError: A user names another user, also an administrator.
        NotFoundError: The terminal names a user the program does not have.
    """
    if requester.account is not None:
        if user is not None and user != requester.account:
            raise NotAllowedError("user_secret_for_other")
        return requester.account
    if user is None:
        raise InvocationError("account_needed", command=f"{command} --user <user>")
    if not store.known(user):
        raise NotFoundError("account_unknown", user=user)
    return user


def _fields(owner: str, name: str, requester: Requester) -> dict[str, object]:
    """The event's fields: whose entry, which, and who acted; never a login or secret (LOG-06)."""
    return {"user": owner, "user_secret": name, "by": requester.account or "terminal"}
