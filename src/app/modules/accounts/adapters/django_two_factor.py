"""Adapter: the second factors in the core database (SEC-09, block `two-factor`).

The TOTP secret is encrypted through `app.platform.sealed.Sealer` under a key derived from the web
interface's secret key and bound to the account's name. After a restore without that key
(`web.backup_key` off) the secret cannot be decrypted: the second factor then counts as off, the
account signs in with its password and sets it up again, and `two_factor_unreadable` says so.
"""

import logging
from collections.abc import Callable
from typing import Any

from app.kernel.events import Event
from app.modules.accounts.application.ports.two_factor_store import SecondFactor
from app.platform.orm import retried
from app.platform.sealed import Sealer

# Django is imported inside the functions, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415

logger = logging.getLogger(__name__)


class DjangoTwoFactorStore:
    """The table `web_twofactor`.

    Args:
        ready: Sets Django up, once per process.
        sealer: Encrypts and decrypts the TOTP secrets for the purpose `"two-factor"` (SEC-05).
    """

    def __init__(self, ready: Callable[[], None], sealer: Sealer) -> None:
        self._ready = ready
        self._sealer = sealer

    def get(self, name: str) -> SecondFactor | None:
        """Returns the second factor; one that cannot be decrypted is removed."""
        self._ready()
        row = _model().objects.filter(account__username=name).first()
        if row is None:
            return None
        secret = self._sealer.open_bytes(bytes(row.secret), name)
        if secret is None:
            retried(row.delete)
            logger.warning(Event.TWO_FACTOR_UNREADABLE, extra={"user": name})
            return None
        return SecondFactor(secret, row.enabled, row.last_step, frozenset(row.recovery))

    def enabled(self, name: str) -> bool:
        """Tells whether the account's second factor is on and can be decrypted."""
        current = self.get(name)
        return current is not None and current.enabled

    def begin(self, name: str, secret: bytes) -> None:
        """Stores a new secret, not switched on yet."""
        self._ready()
        sealed = self._sealer.seal_bytes(secret, name)
        from django.contrib.auth import get_user_model

        account = get_user_model().objects.get(username=name)
        retried(
            lambda: _model().objects.update_or_create(
                account=account,
                defaults={"secret": sealed, "enabled": False, "last_step": 0, "recovery": []},
            )
        )

    def enable(self, name: str, step: int, recovery: frozenset[str]) -> None:
        """Switches the second factor on."""
        self._ready()
        _model().objects.filter(account__username=name).update(
            enabled=True, last_step=step, recovery=sorted(recovery)
        )

    def used(self, name: str, step: int | None = None, recovery: str | None = None) -> bool:
        """Records an accepted code in one transaction; a parallel sign-in cannot use it twice."""
        self._ready()

        def use() -> bool:  # one transaction, run again after a conflict
            row = _model().objects.filter(account__username=name, enabled=True).first()
            if row is None:
                return False
            if step is not None:
                if step <= row.last_step:
                    return False
                row.last_step = step
            if recovery is not None:
                if recovery not in row.recovery:
                    return False
                row.recovery = [code for code in row.recovery if code != recovery]
            row.save(update_fields=["last_step", "recovery"])
            return True

        return retried(use)

    def remove(self, name: str) -> None:
        """Forgets the second factor."""
        self._ready()
        retried(_model().objects.filter(account__username=name).delete)


def _model() -> Any:  # Any (QUA-02): the model is looked up by name, not imported
    """The model `two_factor.TwoFactor`, of the building block's own app."""
    from django.apps import apps

    return apps.get_model("two_factor", "TwoFactor")
