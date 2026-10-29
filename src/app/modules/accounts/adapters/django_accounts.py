"""Adapter: the accounts in Django's database, web.sqlite (UI-04, SEC-09).

Django's own accounts, hashers (scrypt first), password rules and sessions; nothing of the
program's accounts lives anywhere else. Django is set up by `ready` before the first use, in the
CLI too, so that the user commands work without `serve`.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.kernel.errors import DomainError
from app.modules.accounts.domain.account import AccountSummary, Preferences, Theme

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
            admin=bool(account.is_staff),
            two_factor=self._two_factor(name),
            joined=account.date_joined,
            last_login=account.last_login,
        )

    def accounts(
        self, *, after: str | None = None, limit: int | None = None
    ) -> tuple[AccountSummary, ...]:
        """Returns the accounts by name, from `after` on."""
        self._ready()
        found = _accounts().objects.order_by("username")
        if after is not None:
            found = found.filter(username__gt=after)
        return tuple(self._summary(a) for a in (found if limit is None else found[:limit]))

    def get(self, name: str) -> AccountSummary | None:
        """Returns one account."""
        self._ready()
        account = _accounts().objects.filter(username=name).first()
        return None if account is None else self._summary(account)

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
            raise DomainError("password_invalid", detail=" ".join(error.messages)) from error

    def create(self, name: str, password: str, *, admin: bool) -> AccountSummary:
        """Creates the account; an administrator is `is_staff` and `is_superuser`.

        Raises:
            DomainError: The name was taken in the meantime (`account_exists`).
        """
        self._ready()
        from django.db import IntegrityError, transaction

        account = _accounts()(username=name, is_staff=admin, is_superuser=admin)
        account.set_password(password)
        try:
            with transaction.atomic():
                account.save()
        except IntegrityError as error:
            raise DomainError("account_exists", user=name) from error
        return self._summary(account)

    def set_password(self, name: str, password: str) -> None:
        """Replaces the password; Django hashes it."""
        self._ready()
        account = _accounts().objects.get(username=name)
        account.set_password(password)
        account.save(update_fields=["password"])

    def end_sessions(self, name: str, keep: str | None = None) -> int:
        """Deletes the account's sessions except `keep`; returns how many."""
        self._ready()
        from django.contrib.sessions.models import Session

        account = _accounts().objects.filter(username=name).first()
        if account is None:
            return 0
        ended = 0
        for session in Session.objects.filter(expire_date__gt=datetime.now(UTC)):
            if session.session_key == keep:
                continue
            if session.get_decoded().get("_auth_user_id") == str(account.pk):
                session.delete()
                ended += 1
        return ended

    def preferences(self, name: str) -> Preferences:
        """Returns the account's preferences; an unknown stored theme counts as `system`."""
        self._ready()
        stored = _accounts().objects.values_list("theme", flat=True).get(username=name)
        return Preferences(theme=Theme(stored) if stored in set(Theme) else Theme.SYSTEM)

    def set_preferences(self, name: str, preferences: Preferences) -> None:
        """Replaces the account's preferences."""
        self._ready()
        _accounts().objects.filter(username=name).update(theme=preferences.theme.value)

    def delete(self, name: str) -> None:
        """Deletes the account; its second factor goes with it."""
        self._ready()
        _accounts().objects.filter(username=name).delete()


def _accounts() -> Any:  # Any (QUA-02): Django's account model, known only once it is set up
    from django.contrib.auth import get_user_model

    return get_user_model()
