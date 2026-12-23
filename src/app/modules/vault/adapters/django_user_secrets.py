"""Adapter: the users' secrets in the core database (SEC-05, DAT-03, block `user-secrets`).

Each secret is encrypted for its entry and its user, so that a row copied to another user does not
open. A secret stored or opened here is registered for the log's mask first (LOG-11), only for the
call that runs now: what one user stored must not mask the lines of another.
"""

import logging
from collections.abc import Callable
from datetime import datetime

# Any (QUA-02): Django's rows, known only once Django is set up.
from typing import Any

from app.kernel.errors import NotFoundError
from app.kernel.events import Event
from app.modules.vault.domain.user_secret import OpenedSecret, StoredSecret
from app.platform.orm import retried
from app.platform.sealed import Sealer

# Django is imported inside the functions, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415

logger = logging.getLogger(__name__)


class DjangoUserSecretStore:
    """The table `user_secret`.

    Args:
        ready: Sets Django up, once per process.
        sealer: Encrypts and decrypts the secrets for the purpose `user-secrets` (SEC-05).
        register: Registers a secret for the log's mask while the call runs.
    """

    def __init__(
        self, ready: Callable[[], None], sealer: Sealer, register: Callable[[str], None]
    ) -> None:
        self._ready = ready
        self._sealer = sealer
        self._register = register

    def known(self, user: str) -> bool:
        """Whether the program has this user."""
        self._ready()
        return bool(_users().filter(username=user).exists())

    def secrets(self, user: str) -> tuple[StoredSecret, ...]:
        """The user's entries, by name; never a secret."""
        self._ready()
        rows = _model().objects.filter(user__username=user).order_by("name")
        return tuple(self._stored(row, user) for row in rows)

    def find(self, user: str, name: str) -> StoredSecret | None:
        """One entry of the user; `None` while nothing is stored."""
        row = self._row(user, name)
        return None if row is None else self._stored(row, user)

    def open(self, user: str, name: str) -> OpenedSecret | None:
        """The login name and secret; `None` without an entry or when it cannot be decrypted."""
        row = self._row(user, name)
        secret = None if row is None else self._open(row, user)
        return None if secret is None else OpenedSecret(row.login, secret)

    def save(self, user: str, name: str, *, login: str | None, secret: str, now: datetime) -> None:
        """Stores the user's entry, new or in place of the one before."""
        self._ready()
        self._register(secret)
        account = _users().filter(username=user).first()
        if account is None:
            raise NotFoundError("account_unknown", user=user)
        values = {
            "login": login,
            "sealed_secret": self._sealer.seal(secret, _bound_to(user, name)),
            "changed": now,
        }
        retried(lambda: _model().objects.update_or_create(user=account, name=name, defaults=values))

    def delete(self, user: str, name: str) -> bool:
        """Removes the user's entry; `False` when there was none."""
        self._ready()
        deleted, _ = retried(_model().objects.filter(user__username=user, name=name).delete)
        return int(deleted) > 0

    def _row(self, user: str, name: str) -> Any:  # Any (QUA-02): a row of the model
        self._ready()
        return _model().objects.filter(user__username=user, name=name).first()

    def _stored(self, row: Any, user: str) -> StoredSecret:  # Any (QUA-02): a row of the model
        readable = self._open(row, user) is not None
        return StoredSecret(user, row.name, row.login, row.changed, readable)

    def _open(self, row: Any, user: str) -> str | None:  # Any (QUA-02): a row of the model
        secret = self._sealer.open(bytes(row.sealed_secret), _bound_to(user, row.name))
        if secret is None:
            logger.warning(Event.VAULT_ENTRY_UNREADABLE, extra={"user": user, "need": row.name})
            return None
        self._register(secret)
        return secret


def _bound_to(user: str, name: str) -> str:
    """Whose secret it is; a name of a need holds no colon, so no two entries share one."""
    return f"{name}:{user}"


def _users() -> Any:  # Any (QUA-02): the program's user model
    from django.contrib.auth import get_user_model

    return get_user_model().objects


def _model() -> Any:  # Any (QUA-02): the model is looked up by name, not imported
    """The model `vault.UserSecret`, of the building block's own app."""
    from django.apps import apps

    return apps.get_model("vault", "UserSecret")
