"""The accounts module: accounts, roles, passwords and preferences (core, SEC-09, UI-04, UI-08).

Public interface (ARC-04): other modules, the catalog and the entry points use only these names;
two-factor sign-in has its own interface, in two_factor.py (block `two-factor`).
"""

from app.modules.accounts.application.ports.account_store import AccountCleanup, AccountStore
from app.modules.accounts.application.ports.preference_store import PreferenceStore
from app.modules.accounts.application.ports.role_store import (
    NO_HOLDERS,
    RoleHolders,
    RoleStore,
    RoleValues,
)
from app.modules.accounts.application.use_cases.manage_accounts import (
    ChangePassword,
    CreateAccount,
    DeleteAccount,
    FinishAccountCleanups,
    ListAccounts,
)
from app.modules.accounts.application.use_cases.manage_roles import (
    ChangeAccountRole,
    CreateRole,
    DeleteRole,
    EditRole,
    ListRoles,
    RenameRole,
    ShowRole,
)
from app.modules.accounts.domain.account import (
    SIGN_OUT_KEY,
    AccountList,
    AccountReport,
    AccountSummary,
    PendingCleanup,
    Preferences,
    SignOut,
    Theme,
)
from app.modules.accounts.domain.role import RoleList, RoleReport, RoleSummary

__all__ = [
    "NO_HOLDERS",
    "SIGN_OUT_KEY",
    "AccountCleanup",
    "AccountList",
    "AccountReport",
    "AccountStore",
    "AccountSummary",
    "ChangeAccountRole",
    "ChangePassword",
    "CreateAccount",
    "CreateRole",
    "DeleteAccount",
    "DeleteRole",
    "EditRole",
    "FinishAccountCleanups",
    "ListAccounts",
    "ListRoles",
    "PendingCleanup",
    "PreferenceStore",
    "Preferences",
    "RenameRole",
    "RoleHolders",
    "RoleList",
    "RoleReport",
    "RoleStore",
    "RoleSummary",
    "RoleValues",
    "ShowRole",
    "SignOut",
    "Theme",
]
