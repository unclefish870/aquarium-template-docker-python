"""The settings of the vault (FMT-05): section `vault` of app_config.yaml."""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class SecretNeedSettings:
    """Something every user may store for themselves, as the agent wrote it (SEC-05).

    Attributes:
        login: Whether a login name goes with the secret, as for a user name and its password.
    """

    login: bool = False


@dataclass(frozen=True, slots=True)
class VaultSettings:
    """What the users may store in the vault.

    Attributes:
        needs: What a function of the program signs in with for its user, by name.
    """

    needs: Mapping[str, SecretNeedSettings] = field(hash=False)
