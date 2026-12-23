"""The vault: what a user signs in with at another service, kept per user (SEC-05).

Block `user-secrets`. What may be stored is fixed when the program is built (`vault.needs` in
app_config.yaml); every user enters their own values in the app. They are kept encrypted in the
core database and never shown again; a business module opens those of the user it runs for with
`SecretVault`, which the composition root hands it (`ProjectParts.vault`). The secret of a
connection every user shares belongs to `app.modules.connections`. The names below are the public
interface (ARC-04).
"""

from app.modules.vault.application.ports.user_secret_store import UserSecretStore
from app.modules.vault.application.settings import SecretNeedSettings, VaultSettings
from app.modules.vault.application.use_cases.manage_user_secrets import (
    DeleteUserSecret,
    EditUserSecret,
    ListUserSecrets,
    SecretVault,
)
from app.modules.vault.domain.user_secret import (
    OpenedSecret,
    SecretNeed,
    SecretState,
    StoredSecret,
    UserSecretList,
    UserSecretReport,
    UserSecretSummary,
    checked_secret_need,
)

__all__ = [
    "DeleteUserSecret",
    "EditUserSecret",
    "ListUserSecrets",
    "OpenedSecret",
    "SecretNeed",
    "SecretNeedSettings",
    "SecretState",
    "SecretVault",
    "StoredSecret",
    "UserSecretList",
    "UserSecretReport",
    "UserSecretStore",
    "UserSecretSummary",
    "VaultSettings",
    "checked_secret_need",
]
