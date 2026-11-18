"""Adapter: the second factors in the core database (SEC-09, block `two-factor`).

The TOTP secret is encrypted with AES-GCM under a key derived from the web interface's secret key
and bound to the account's name. After a restore without that key (`web.backup_key` off)
the secret cannot be decrypted: the second factor then counts as off, the account signs in with its
password and sets it up again, and `two_factor_unreadable` says so.
"""

import hashlib
import hmac
import logging
import secrets
from collections.abc import Callable
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.kernel.events import Event
from app.modules.accounts.application.ports.two_factor_store import SecondFactor
from app.platform.orm import retried

# Django is imported inside the functions, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415

logger = logging.getLogger(__name__)

_PURPOSE = b"aquarium two-factor secret 1"
_NONCE = 12


class DjangoTwoFactorStore:
    """The table `web_twofactor`.

    Args:
        ready: Sets Django up, once per process.
        secret_key: Returns the web interface's secret key (SEC-08).
    """

    def __init__(self, ready: Callable[[], None], secret_key: Callable[[], bytes]) -> None:
        self._ready = ready
        self._secret_key = secret_key

    def get(self, name: str) -> SecondFactor | None:
        """Returns the second factor; one that cannot be decrypted is removed."""
        self._ready()
        row = _model().objects.filter(account__username=name).first()
        if row is None:
            return None
        try:
            sealed = bytes(row.secret)
            secret = self._cipher().decrypt(sealed[:_NONCE], sealed[_NONCE:], name.encode())
        except InvalidTag:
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
        nonce = secrets.token_bytes(_NONCE)
        sealed = nonce + self._cipher().encrypt(nonce, secret, name.encode())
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

    def _cipher(self) -> AESGCM:
        return AESGCM(hmac.new(self._secret_key(), _PURPOSE, hashlib.sha256).digest())


def _model() -> Any:  # Any (QUA-02): the model is looked up by name, not imported
    """The model `two_factor.TwoFactor`, of the building block's own app."""
    from django.apps import apps

    return apps.get_model("two_factor", "TwoFactor")
