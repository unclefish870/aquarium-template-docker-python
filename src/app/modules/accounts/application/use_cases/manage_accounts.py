"""Use cases `dir user`, `new user`, `edit password` and `del user` (SEC-09).

Passwords are secret arguments: the CLI asks for them without echo, the API takes them only in the
body of a `POST`, and the log masks them. In the web interface and the API the account confirms its
own password first; the terminal counts as an administrator.
"""

import logging
import threading
from collections.abc import Callable, Sequence

from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.paging import cut, position
from app.kernel.requester import ADMIN, DEFAULT_ROLE, Requester
from app.modules.accounts.application.ports.account_store import AccountCleanup, AccountStore
from app.modules.accounts.application.ports.preference_store import PreferenceStore
from app.modules.accounts.domain.account import (
    AccountList,
    AccountReport,
    AccountSummary,
    SignOut,
    check_removable,
    checked_name,
)

logger = logging.getLogger(__name__)


class ListAccounts:
    """`dir user`: every account, for administrators.

    Args:
        store: The accounts.
    """

    def __init__(self, store: AccountStore) -> None:
        self._store = store

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> AccountList:
        """Returns the accounts by name, one page of them.

        Args:
            limit: At most this many.
            after: The cursor of the page before.

        Raises:
            InvocationError: The cursor is not valid.
        """
        start = position(after, str)
        accounts = self._store.accounts(
            after=None if start is None else str(start[0]),
            limit=None if limit is None else limit + 1,  # one more tells whether a next page exists
        )
        page, following = cut(accounts, limit, lambda account: (account.name,))
        return AccountList(page, following)


class CreateAccount:
    """`new user <name>`: a new account with its role, `operate` unless `--role` names another.

    Args:
        store: The accounts.
        roles: The names of the roles that exist.
    """

    def __init__(self, store: AccountStore, roles: Callable[[], frozenset[str]]) -> None:
        self._store = store
        self._roles = roles

    def __call__(  # noqa: PLR0913 - the command's arguments, and `first` for the setup page
        self,
        name: str,
        password: str,
        *,
        role: str = DEFAULT_ROLE,
        first: bool = False,
        requester: Requester,
        dry_run: bool = False,
    ) -> AccountReport:
        """Creates the account after checking its name, its role and its password.

        Args:
            name: The new account's name.
            password: Its password.
            role: Its role (UI-04).
            first: Only while no account exists: the first setup on the web page (PLN-05), whose
                account is an administrator. The catalog leaves it out, so neither the CLI nor
                the API can set it.
            requester: Who asks.
            dry_run: Only check.

        Raises:
            NotAllowedError: The requester is no administrator.
            NotFoundError: The role does not exist.
            DomainError: The name is invalid or taken, the password breaks the rules, or with
                `first` an account exists already (`accounts_exist`).
        """
        _admin_only(requester)
        if first and self._store.accounts(limit=1):
            raise DomainError("accounts_exist")
        name = checked_name(name)
        role = ADMIN if first else role.strip()
        if role not in self._roles():
            raise NotFoundError("role_unknown", role=role)
        if self._store.get(name) is not None:
            raise DomainError("account_exists", user=name)
        if self._store.is_retired(name):
            raise DomainError("account_name_retired", user=name)
        self._store.check_password(name, password)
        if dry_run:
            return AccountReport(name, role, changed=False)
        created = self._store.create(name, password, role=role, first=first)
        return AccountReport(created.name, created.role, changed=True)


class ChangePassword:
    """`edit password [user]`: one's own password, or another account's for administrators.

    A new password signs the account out everywhere else; one's own session stays signed in.

    Args:
        store: The accounts.
    """

    def __init__(self, store: AccountStore) -> None:
        self._store = store

    def __call__(
        self,
        password: str,
        user: str | None = None,
        *,
        requester: Requester,
        dry_run: bool = False,
    ) -> AccountReport:
        """Replaces the password.

        Raises:
            InvocationError: The terminal names no account; it has none of its own.
            NotAllowedError: Someone who is no administrator names another account.
            DomainError: The account does not exist, or the password breaks the rules.
        """
        account = existing(self._store, target(user, requester, "edit password"))
        self._store.check_password(account.name, password)
        if dry_run:
            return AccountReport(account.name, account.role, changed=False)
        self._store.set_password(account.name, password)
        own = account.name == requester.account
        ended = self._store.end_sessions(
            account.name, keep=requester.session if own else None, reason=SignOut.PASSWORD
        )
        logger.info(Event.PASSWORD_CHANGED, extra={"user": account.name, "signed_out": ended})
        return AccountReport(account.name, account.role, changed=True, signed_out=ended)


def _run_now(work: Callable[[], None]) -> None:
    """Default commit hook outside `run_once`: runs the follow-up right away."""
    work()


class FinishAccountCleanups:
    """Runs the module cleanups of deleted accounts that have not all run yet (DAT-03).

    `del user` keeps the cleanups still due with the retired name, in the transaction that deletes
    the account; they run once that commits. A process that ended before, or a cleanup that
    failed, leaves them due: the worker's upkeep runs them again until each one ran. A cleanup is
    idempotent, so a second run changes nothing. A failure is logged as `account_cleanup_failed`
    once per process, account and cleanup, until it runs; a cleanup this version no longer has is
    dropped.

    Args:
        store: The accounts.
        cleanups: What modules registered to clear their references to a deleted account.
    """

    def __init__(self, store: AccountStore, cleanups: Sequence[AccountCleanup] = ()) -> None:
        self._store = store
        self._cleanups = cleanups
        self._lock = threading.Lock()
        self._failed: set[tuple[str, str]] = set()

    @property
    def names(self) -> tuple[str, ...]:
        """The registered cleanups, in their order."""
        return tuple(cleanup.name for cleanup in self._cleanups)

    def __call__(self, name: str | None = None) -> int:
        """Runs the cleanups still due, of one account or of all.

        Returns:
            How many ran.
        """
        by_name = {cleanup.name: cleanup for cleanup in self._cleanups}
        ran = 0
        for pending in self._store.unclean(name):
            for due in pending.cleanups:
                cleanup = by_name.get(due)
                if cleanup is not None and not self._ran(pending.name, cleanup):
                    continue
                self._store.cleaned(pending.name, due)
                ran += cleanup is not None
        return ran

    def _ran(self, name: str, cleanup: AccountCleanup) -> bool:
        """Runs one cleanup; logs a failure the first time in this process."""
        try:
            cleanup.forget_account(name)
        except Exception as error:
            with self._lock:
                first = (name, cleanup.name) not in self._failed
                self._failed.add((name, cleanup.name))
            if first:
                logger.error(
                    Event.ACCOUNT_CLEANUP_FAILED,
                    extra={"user": name, "cleanup": cleanup.name, "detail": str(error)},
                )
            return False
        with self._lock:
            self._failed.discard((name, cleanup.name))
        return True


class DeleteAccount:
    """`del user <name>`: removes an account, retires its name, runs module cleanups.

    Never deletes the last administrator. Deleting the account, retiring its name and keeping the
    cleanups due commit in the core database first (SEC-09); the cleanups then run through
    `after_commit`, each in its own database (DAT-03), so no transaction spans two databases. A
    cleanup that fails, or one a process that ended never ran, stays due and runs again in the
    worker's upkeep (`FinishAccountCleanups`). The answer is kept before the cleanups run, so the
    report names those that run afterwards (`cleanups_due`); one still due shows in `status`.

    Args:
        store: The accounts.
        preferences: What the accounts chose; a deleted account's choices go with it.
        finish: Runs the cleanups due, with what other modules registered.
        after_commit: Schedules the module cleanups to run once the core deletion commits.
    """

    def __init__(
        self,
        store: AccountStore,
        preferences: PreferenceStore,
        finish: FinishAccountCleanups | None = None,
        *,
        after_commit: Callable[[Callable[[], None]], None] = _run_now,
    ) -> None:
        self._store = store
        self._preferences = preferences
        self._finish = finish or FinishAccountCleanups(store)
        self._after_commit = after_commit

    def __call__(self, name: str, *, requester: Requester, dry_run: bool = False) -> AccountReport:
        """Deletes the account, ends its sessions and schedules registered module cleanups.

        Raises:
            NotAllowedError: The requester is no administrator.
            DomainError: The account does not exist, or it is the last administrator.
        """
        _admin_only(requester)
        account = existing(self._store, name)
        check_removable(account, self._store.accounts())
        if dry_run:
            return AccountReport(account.name, account.role, changed=False)
        ended = self._store.end_sessions(account.name, reason=SignOut.REMOVED)
        cleanups = self._finish.names
        self._store.delete(account.name, cleanups)
        self._preferences.forget(account.name)
        if cleanups:
            self._after_commit(lambda: self._cleaned(account.name))
        logger.info(Event.ACCOUNT_DELETED, extra={"user": account.name, "signed_out": ended})
        return AccountReport(
            account.name, account.role, changed=True, signed_out=ended, cleanups_due=cleanups
        )

    def _cleaned(self, name: str) -> None:
        """Runs the account's cleanups once the deletion committed."""
        self._finish(name)


def _admin_only(requester: Requester) -> None:
    if not requester.admin:
        raise NotAllowedError("not_allowed")


def target(user: str | None, requester: Requester, command: str) -> str:
    """The account a command changes: the named one, or the requester's own.

    Raises:
        InvocationError: The terminal names no account; it has none of its own.
        NotAllowedError: Someone who is no administrator names another account.
    """
    if user is None:
        if requester.account is None:
            raise InvocationError("account_needed", command=f"{command} <user>")
        return requester.account
    if user != requester.account and not requester.admin:
        raise NotAllowedError("not_allowed")
    return user


def existing(store: AccountStore, name: str) -> AccountSummary:
    """The account of this name.

    Raises:
        NotFoundError: It does not exist.
    """
    account = store.get(name)
    if account is None:
        raise NotFoundError("account_unknown", user=name)
    return account
