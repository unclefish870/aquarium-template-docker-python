"""Port of the accounts module: the second factors (SEC-09, block `two-factor`)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SecondFactor:
    """An account's second factor as stored.

    Attributes:
        secret: The TOTP secret.
        enabled: Whether it is switched on; before that the setup waits for its first code.
        last_step: The step of the last accepted code, which never counts again.
        recovery: The SHA-256 of each recovery code not used yet.
    """

    secret: bytes
    enabled: bool
    last_step: int
    recovery: frozenset[str]


class TwoFactorStore(Protocol):
    """The second factors; the store encrypts the secrets."""

    def get(self, name: str) -> SecondFactor | None:
        """Returns the account's second factor, `None` if it has none.

        A secret that can no longer be decrypted, after a restore without the key, counts as
        none: the store removes it and logs `two_factor_unreadable`.
        """
        ...

    def begin(self, name: str, secret: bytes) -> None:
        """Stores a new secret that is not switched on yet, replacing an unfinished setup."""
        ...

    def enable(self, name: str, step: int, recovery: frozenset[str]) -> None:
        """Switches the second factor on, with the step of its first code and the recovery codes."""
        ...

    def used(self, name: str, step: int | None = None, recovery: str | None = None) -> bool:
        """Records an accepted code, its step or the recovery code that is spent now, as one step.

        Returns:
            `False` if a parallel sign-in used the same code first; it then does not count.
        """
        ...

    def remove(self, name: str) -> None:
        """Switches the second factor off and forgets the secret."""
        ...
