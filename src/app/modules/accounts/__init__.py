"""The accounts module: accounts, passwords and preferences (core, SEC-09, UI-04, UI-08).

Public interface (ARC-04): other modules, the catalog and the entry points use only these names;
two-factor sign-in has its own interface, in two_factor.py (block `two-factor`).
"""

from app.modules.accounts.application.ports.account_store import AccountStore
from app.modules.accounts.application.ports.preference_store import PreferenceStore
from app.modules.accounts.application.use_cases.manage_accounts import (
    ChangePassword,
    CreateAccount,
    DeleteAccount,
    ListAccounts,
)
from app.modules.accounts.application.use_cases.preferences import EditPreferences
from app.modules.accounts.domain.account import (
    SIGN_OUT_KEY,
    AccountList,
    AccountReport,
    AccountSummary,
    Preferences,
    PreferencesReport,
    SignOut,
    Theme,
)

__all__ = [
    "SIGN_OUT_KEY",
    "AccountList",
    "AccountReport",
    "AccountStore",
    "AccountSummary",
    "ChangePassword",
    "CreateAccount",
    "DeleteAccount",
    "EditPreferences",
    "ListAccounts",
    "PreferenceStore",
    "Preferences",
    "PreferencesReport",
    "SignOut",
    "Theme",
]
