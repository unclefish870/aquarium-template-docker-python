"""Adapter: the accounts in the core database, through Django (UI-04, SEC-09).

Django's own accounts, hashers (scrypt first), password rules and sessions; nothing of the
program's accounts lives anywhere else. Django is set up by `ready` before the first use, in the
CLI too, so that the user commands work without `serve`.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from app.kernel.errors import DomainError
from app.kernel.requester import ADMIN
from app.modules.accounts.domain.account import (
    SIGN_OUT_KEY,
    AccountSummary,
    PendingCleanup,
    SignOut,
)
from app.platform.orm import retried
from app.platform.versions import SESSIONS, raise_version

# Django is imported inside the methods, once `ready` set it up: importing its models earlier
# fails, and every other command would load it for nothing.
# ruff: noqa: PLC0415


class DjangoAccountStore:
    """The accounts through the Django ORM.

    Args:
        ready: Sets Django up and migrates its database, once per process.
        two_factor: Tells whether an account's second factor is on; without the block
            `two-factor`, never.
    """

    def __init__(
        self, ready: Callable[[], None], two_factor: Callable[[str], bool] = lambda _name: False
    ) -> None:
        self._ready = ready
        self._two_factor = two_factor

    def _summary(self, account: Any) -> AccountSummary:  # Any (QUA-02): see `_accounts`
        name = account.get_username()
        return AccountSummary(
            name=name,
            role=account.role.name,
            two_factor=self._two_factor(name),
            joined=account.date_joined,
            last_login=account.last_login,
        )

    def accounts(
        self, *, after: str | None = None, limit: int | None = None
    ) -> tuple[AccountSummary, ...]:
        """Returns the accounts by name, from `after` on."""
        self._ready()
        found = _accounts().objects.select_related("role").order_by("username")
        if after is not None:
            found = found.filter(username__gt=after)
        return tuple(self._summary(a) for a in (found if limit is None else found[:limit]))

    def get(self, name: str) -> AccountSummary | None:
        """Returns one account."""
        self._ready()
        account = _accounts().objects.select_related("role").filter(username=name).first()
        return None if account is None else self._summary(account)

    def is_retired(self, name: str) -> bool:
        """Tells whether `name` belonged to a deleted account (SEC-09)."""
        self._ready()
        return bool(_retired().objects.filter(username=name).exists())

    def check_password(self, name: str, password: str) -> None:
        """Checks the password with Django's rules: length, common passwords, digits, name.

        Raises:
            DomainError: A rule refuses it (`password_invalid`), with Django's reasons.
        """
        self._ready()
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError

        try:
            validate_password(password, user=_accounts()(username=name))
        except ValidationError as error:
            raise DomainError(
                "password_invalid", detail=" ".join(error.messages), problems=tuple(error.messages)
            ) from error

    def create(self, name: str, password: str, *, role: str, first: bool = False) -> AccountSummary:
        """Creates the account with its role; one with `admin` is `is_staff` and `is_superuser`.

        Raises:
            DomainError: The name was taken in the meantime (`account_exists`), belonged to a
                deleted account (`account_name_retired`), or with `first` an account exists
                already (`accounts_exist`).
        """
        self._ready()
        from django.contrib.auth.hashers import make_password
        from django.contrib.auth.models import Group
        from django.db import IntegrityError

        admin = role == ADMIN
        hashed = make_password(password)  # once: hashing is slow on purpose

        def created() -> Any:  # Any (QUA-02): Django's model; run again after a conflict
            if first and _accounts().objects.exists():
                raise DomainError("accounts_exist")
            if _retired().objects.filter(username=name).exists():
                raise DomainError("account_name_retired", user=name)
            # A new object each try: a lost one keeps the ID it was given.
            account = _accounts()(
                username=name,
                password=hashed,
                role=Group.objects.get(name=role),
                is_staff=admin,
                is_superuser=admin,
            )
            account.save()
            return account

        try:
            account = retried(created)
        except IntegrityError as error:
            raise DomainError("account_exists", user=name) from error
        return self._summary(account)

    def set_password(self, name: str, password: str) -> None:
        """Replaces the password; Django hashes it."""
        self._ready()

        account = _accounts().objects.get(username=name)
        account.set_password(password)
        # With the version `accounts` (platform/versions.py).
        retried(lambda: account.save(update_fields=["password"]))

    def end_sessions(self, name: str, keep: str | None = None, *, reason: SignOut) -> int:
        """Ends the account's sessions except `keep`; returns how many.

        An ended session holds nothing but its reason, under `SIGN_OUT_KEY`: its browser is
        signed out, and the web interface tells it why (UI-03). It expires as any session. The
        sessions are changed in the database, not through Django's session store: the version
        `sessions` makes every cached session old.
        """
        self._ready()
        from django.contrib.sessions.models import Session

        account = _accounts().objects.filter(username=name).first()
        if account is None:
            return 0

        def end() -> int:  # the sessions with their version; run again after a conflict
            ended = 0
            for session in Session.objects.filter(expire_date__gt=datetime.now(UTC)):
                if session.session_key == keep:
                    continue
                if session.get_decoded().get("_auth_user_id") == str(account.pk):
                    session.session_data = Session.objects.encode({SIGN_OUT_KEY: reason.value})
                    session.save(update_fields=["session_data"])
                    ended += 1
            if ended:  # the cached sessions are old now, in every container (platform/sessions.py)
                raise_version(SESSIONS)
            return ended

        return retried(end)

    def delete(self, name: str, cleanups: Sequence[str] = ()) -> None:
        """Deletes the account and retires its name in the same transaction; 2FA goes with it.

        The cleanups still to run for it are written in that transaction too (DAT-03).
        """
        self._ready()

        def deleted() -> None:
            removed, _ = _accounts().objects.filter(username=name).delete()
            if removed:
                _retired().objects.get_or_create(
                    username=name, defaults={"retired_at": datetime.now(UTC)}
                )
                for cleanup in cleanups:
                    _due().objects.get_or_create(username=name, cleanup=cleanup)

        retried(deleted)

    def unclean(self, name: str | None = None, most: int = 100) -> tuple[PendingCleanup, ...]:
        """Deleted accounts whose cleanups have not all run, oldest first; of one name or all."""
        self._ready()
        rows = _due().objects.order_by("id")
        if name is not None:
            rows = rows.filter(username=name)
        found: dict[str, list[str]] = {}
        for username, cleanup in rows.values_list("username", "cleanup")[:most]:
            found.setdefault(username, []).append(cleanup)
        return tuple(PendingCleanup(user, tuple(names)) for user, names in found.items())

    def cleaned(self, name: str, cleanup: str) -> None:
        """Records that one cleanup ran for a deleted account."""
        self._ready()
        retried(_due().objects.filter(username=name, cleanup=cleanup).delete)


def _accounts() -> Any:  # Any (QUA-02): Django's account model, known only once it is set up
    from django.contrib.auth import get_user_model

    return get_user_model()


def _retired() -> Any:  # Any (QUA-02): Django's model, known only once it is set up
    from app.modules.accounts.adapters.models import RetiredAccount

    return RetiredAccount


def _due() -> Any:  # Any (QUA-02): Django's model, known only once it is set up
    from app.modules.accounts.adapters.models import AccountCleanupDue

    return AccountCleanupDue
