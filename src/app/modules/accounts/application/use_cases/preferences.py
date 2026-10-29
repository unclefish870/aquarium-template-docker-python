"""Use case `edit preference` (UI-08): what an account chose for itself, such as its theme.

Preferences are kept on the server, so that they follow the account to every browser. Every account
changes its own; administrators and the terminal name another account.
"""

from app.kernel.requester import Requester
from app.modules.accounts.application.ports.account_store import AccountStore
from app.modules.accounts.application.use_cases.manage_accounts import existing, target
from app.modules.accounts.domain.account import Preferences, PreferencesReport, Theme


class EditPreferences:
    """`edit preference [user] --theme <light|dark|system>`.

    Args:
        store: The accounts.
    """

    def __init__(self, store: AccountStore) -> None:
        self._store = store

    def __call__(
        self,
        user: str | None = None,
        *,
        theme: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> PreferencesReport:
        """Changes the given preferences; without any it shows them.

        Raises:
            InvocationError: The terminal names no account; it has none of its own.
            NotAllowedError: Someone who is no administrator names another account.
            NotFoundError: The account does not exist.
        """
        account = existing(self._store, target(user, requester, "edit preference"))
        current = self._store.preferences(account.name)
        wanted = current if theme is None else Preferences(theme=Theme(theme))
        if wanted == current or dry_run:
            return PreferencesReport(account.name, wanted.theme, changed=False)
        self._store.set_preferences(account.name, wanted)
        return PreferencesReport(account.name, wanted.theme, changed=True)
