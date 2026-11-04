"""Use case `edit preference` (UI-08): what an account chose for itself, its theme and language.

Preferences are kept on the server as the account's settings (FMT-07), so that they follow the
account to every browser. Every account changes its own; administrators and the terminal name
another account.
"""

from dataclasses import replace
from typing import cast

from app.kernel.requester import Requester
from app.kernel.settings import Language
from app.modules.accounts.application.ports.account_store import AccountStore
from app.modules.accounts.application.ports.preference_store import PreferenceStore
from app.modules.accounts.application.use_cases.manage_accounts import existing, target
from app.modules.accounts.domain.account import Preferences, PreferencesReport, Theme


class EditPreferences:
    """`edit preference [user] [--theme <theme>] [--language <language>] [--inherit <preference>]`.

    Args:
        store: The accounts.
        preferences: What the accounts chose.
    """

    def __init__(self, store: AccountStore, preferences: PreferenceStore) -> None:
        self._store = store
        self._preferences = preferences

    def __call__(  # noqa: PLR0913 - the options of `edit preference`
        self,
        user: str | None = None,
        *,
        theme: str | None = None,
        language: str | None = None,
        inherit: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> PreferencesReport:
        """Changes the given preferences; without any it shows them.

        `inherit` removes the account's own choice of `theme` or `language`, so that its role's
        or the program's applies again; a value given for the same preference is ignored then.

        Raises:
            InvocationError: The terminal names no account; it has none of its own.
            NotAllowedError: Someone who is no administrator names another account.
            NotFoundError: The account does not exist.
        """
        account = existing(self._store, target(user, requester, "edit preference"))
        current = self._preferences.get(account.name)
        own = self._preferences.own(account.name)
        inherits = inherit is not None and inherit in own
        if dry_run:
            # What an inherited value would be shows only once the own one is gone.
            wanted = self._wanted(current, theme, language, inherit)
            return PreferencesReport(
                account.name, wanted.theme, wanted.language, _sorted(own), changed=False
            )
        if inherits:
            self._preferences.inherit(account.name, cast("str", inherit))
        base = self._preferences.get(account.name) if inherits else current
        wanted = self._wanted(base, theme, language, inherit)
        if wanted != base:
            self._preferences.put(account.name, wanted)
        after = self._preferences.get(account.name)
        changed = inherits or wanted != base
        return PreferencesReport(
            account.name,
            after.theme,
            after.language,
            _sorted(self._preferences.own(account.name)),
            changed=changed,
            before=current if changed else None,
        )

    @staticmethod
    def _wanted(
        base: Preferences, theme: str | None, language: str | None, inherit: str | None
    ) -> Preferences:
        """The preferences with the given values, except the one that is inherited."""
        wanted = base
        if theme is not None and inherit != "theme":
            wanted = replace(wanted, theme=Theme(theme))
        if language is not None and inherit != "language":
            # A choice of the catalog, so one of the languages.
            wanted = replace(wanted, language=cast("Language", language))
        return wanted


def _sorted(own: frozenset[str]) -> tuple[str, ...]:
    """The own preferences in the order of the command's options."""
    return tuple(p for p in ("theme", "language") if p in own)
