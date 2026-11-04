"""Use cases `new two-factor`, `edit two-factor` and `del two-factor`, and the sign-in's check.

Block `two-factor` (SEC-09). An account sets up its own second factor in the web interface:
`new two-factor` gives the secret and the QR code, `edit two-factor --code` switches it on with the
first code and returns the recovery codes once. `del two-factor` switches it off; an administrator
or the terminal does that for another account whose device is lost.
"""

import logging
from collections.abc import Callable

from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.accounts.application.ports.account_store import AccountStore
from app.modules.accounts.application.ports.two_factor_store import TwoFactorStore
from app.modules.accounts.domain.two_factor import (
    TwoFactorReport,
    TwoFactorSetup,
    base32,
    matching_step,
    new_recovery_codes,
    new_secret,
    otpauth_uri,
    recovery_hash,
)

logger = logging.getLogger(__name__)


class BeginTwoFactor:
    """`new two-factor`: a new secret for one's own account, not switched on yet.

    Args:
        accounts: The accounts.
        factors: The second factors.
        issuer: The name authenticator apps show, the program's name.
        qr: Turns text into a QR code: the side of its square and a path of its dark modules.
    """

    def __init__(
        self,
        accounts: AccountStore,
        factors: TwoFactorStore,
        issuer: str,
        qr: Callable[[str], tuple[int, str]],
    ) -> None:
        self._accounts = accounts
        self._factors = factors
        self._issuer = issuer
        self._qr = qr

    def __call__(self, *, requester: Requester, dry_run: bool = False) -> TwoFactorSetup:
        """Returns the secret and its QR code for the authenticator app.

        Raises:
            InvocationError: In the terminal, which has no account of its own.
            DomainError: The second factor is on already; `del two-factor` comes first.
        """
        name = _own(requester)
        current = self._factors.get(name)
        if current is not None and current.enabled:
            raise DomainError("two_factor_enabled", user=name)
        secret = new_secret()
        uri = otpauth_uri(self._issuer, name, secret)
        if not dry_run:
            self._factors.begin(name, secret)
        side, dark = self._qr(uri)
        return TwoFactorSetup(name, base32(secret), uri, side, dark)


class ConfirmTwoFactor:
    """`edit two-factor --code <code>`: switches the second factor on with its first code.

    Args:
        factors: The second factors.
        seconds: The clock, seconds since 1970.
    """

    def __init__(self, factors: TwoFactorStore, seconds: Callable[[], float]) -> None:
        self._factors = factors
        self._seconds = seconds

    def __call__(
        self, code: str, *, requester: Requester, dry_run: bool = False
    ) -> TwoFactorReport:
        """Checks the code and returns the recovery codes, which are shown only now.

        Raises:
            InvocationError: In the terminal.
            DomainError: No setup was started, the second factor is on already, or the code is
                wrong.
        """
        name = _own(requester)
        current = self._factors.get(name)
        if current is None:
            raise DomainError("two_factor_not_started", user=name)
        if current.enabled:
            raise DomainError("two_factor_enabled", user=name)
        step = matching_step(current.secret, code, self._seconds(), current.last_step)
        if step is None:
            raise DomainError("two_factor_code_wrong")
        if dry_run:
            return TwoFactorReport(name, enabled=False)
        codes = new_recovery_codes()
        self._factors.enable(name, step, frozenset(recovery_hash(c) for c in codes))
        logger.info(Event.TWO_FACTOR_ENABLED, extra={"user": name})
        return TwoFactorReport(name, enabled=True, recovery_codes=codes)


class RemoveTwoFactor:
    """`del two-factor [user]`: switches a second factor off.

    Args:
        accounts: The accounts.
        factors: The second factors.
    """

    def __init__(self, accounts: AccountStore, factors: TwoFactorStore) -> None:
        self._accounts = accounts
        self._factors = factors

    def __call__(
        self, user: str | None = None, *, requester: Requester, dry_run: bool = False
    ) -> TwoFactorReport:
        """Forgets the secret and the recovery codes; the account signs in with its password.

        Raises:
            InvocationError: The terminal names no account.
            NotAllowedError: Someone who is no administrator names another account.
            DomainError: The account does not exist or has no second factor.
        """
        if user is None:
            name = _own(requester, command="del two-factor <user>")
        elif user != requester.account and not requester.admin:
            raise NotAllowedError("not_allowed")
        else:
            name = user
        if self._accounts.get(name) is None:
            raise NotFoundError("account_unknown", user=name)
        if self._factors.get(name) is None:
            raise DomainError("two_factor_off", user=name)
        if not dry_run:
            self._factors.remove(name)
            logger.info(Event.TWO_FACTOR_DISABLED, extra={"user": name})
        return TwoFactorReport(name, enabled=dry_run)


class CheckSecondFactor:
    """The second step of the sign-in: a current code, or one of the recovery codes.

    Not a command: the sign-in page calls it after the password (UI-03); the sign-in throttle
    counts its failures like those of the password (SEC-09).

    Args:
        factors: The second factors.
        seconds: The clock, seconds since 1970.
    """

    def __init__(self, factors: TwoFactorStore, seconds: Callable[[], float]) -> None:
        self._factors = factors
        self._seconds = seconds

    def required(self, name: str) -> bool:
        """Tells whether the account signs in with a second factor."""
        current = self._factors.get(name)
        return current is not None and current.enabled

    def __call__(self, name: str, code: str) -> bool:
        """Checks the code; an accepted one never counts again.

        Returns:
            Whether the account may sign in.
        """
        current = self._factors.get(name)
        if current is None or not current.enabled:
            return False
        step = matching_step(current.secret, code, self._seconds(), current.last_step)
        if step is not None:
            return self._factors.used(name, step=step)
        spent = recovery_hash(code)
        if spent not in current.recovery or not self._factors.used(name, recovery=spent):
            return False
        left = len(current.recovery) - 1
        logger.info(Event.RECOVERY_CODE_USED, extra={"user": name, "left": left})
        return True


def _own(requester: Requester, command: str | None = None) -> str:
    """The requester's own account; the terminal has none."""
    if requester.account is None:
        if command is None:
            raise InvocationError("two_factor_own_account")
        raise InvocationError("account_needed", command=command)
    return requester.account
