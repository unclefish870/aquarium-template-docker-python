"""Use case `set`: show, change and reset the settings (CLI-04, FMT-07, FMT-10).

Administrators and the terminal change every setting of every subject. Every other account sees
and changes only its own preferences, the settings an account changes for itself
(`change="owner"`, such as `ui.theme`), and names itself with `--user`; the account page uses it.
"""

import logging

from app.kernel.errors import NotAllowedError, SettingsError
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.kernel.settings import Scope
from app.modules.system.application.ports.settings_repository import SettingsRepository
from app.modules.system.domain.setting import SettingEntry, SettingsView

logger = logging.getLogger(__name__)


class ManageSettings:
    """The four forms of `set`: all settings, one setting, a new value, back to the value below.

    Args:
        repository: The stored settings.
    """

    def __init__(self, repository: SettingsRepository) -> None:
        self._repository = repository

    def __call__(  # noqa: PLR0913 - the arguments of `set`
        self,
        key: str | None = None,
        value: str | None = None,
        *,
        reset: bool = False,
        user: str | None = None,
        role: str | None = None,
        requester: Requester,
        dry_run: bool = False,
        version: int | None = None,
    ) -> SettingsView:
        """Runs `set`, `set <key>`, `set <key> <value>` or `set <key> --reset`.

        Args:
            key: The dotted key; without it, every setting of the scope is shown.
            value: The new value.
            reset: Remove the stored value, so that the value below applies: the default, or the
                value of the program or the role.
            user: Show or change the values of this account instead of the program's.
            role: Show or change the values of every account of this role.
            requester: Who asks; an account that is no administrator only its own preferences.
            dry_run: Show the result without storing anything.
            version: The token of the subject's values the caller read; a change is refused if
                they changed since, never for a change of another subject. `None` in the
                terminal, which changes them as they are.

        Returns:
            The affected settings as they are afterwards.

        Raises:
            SettingsError: The key is unknown or not changeable in the scope, the value does not
                fit or does not fit together with the module's other values, or the arguments do
                not form one of the four forms.
            NotFoundError: The account does not exist.
            NotAllowedError: An account that is no administrator names another subject than
                itself or a setting that is no preference, or an AI agent changes a setting kept
                for people (`change="person"`, MCP-02).
            ChangedMeanwhileError: The subject's values are no longer at the token `version`.
        """
        scope, subject = _scope(user, role)
        own = None if requester.admin else self._own(requester, scope, subject)
        if key is None:
            if reset:
                raise SettingsError("setting_key_missing")
            entries = self._repository.entries(scope, subject)
            return self._view(
                tuple(e for e in entries if own is None or e.key in own),
                (scope, subject),
                changed=False,
            )
        if own is not None and key not in own:
            raise NotAllowedError("not_allowed")
        self._for_people(requester, key, changes=value is not None or reset)
        entry = self._repository.describe(key, scope, subject)
        if value is None:
            if not reset:
                return self._view((entry,), (scope, subject), changed=False)
            stored = None
        elif reset:
            raise SettingsError("setting_value_and_reset", key=key)
        else:
            stored = self._repository.validate(key, value, scope)
        self._repository.check_change(key, stored, scope, subject)
        if dry_run:
            preview = self._repository.preview(key, stored, scope, subject)
            return self._view((preview,), (scope, subject), changed=False)
        if stored is None:
            self._repository.remove(key, scope=scope, subject=subject, version=version)
        else:
            self._repository.store(key, stored, scope=scope, subject=subject, version=version)
        logger.info(
            Event.SETTINGS_CHANGED,
            extra={"key": key, "value": stored, "reset": reset, "scope": scope, "subject": subject},
        )
        after = self._repository.describe(key, scope, subject)
        return self._view((after,), (scope, subject), changed=True, before=(entry,))

    def _for_people(self, requester: Requester, key: str, *, changes: bool) -> None:
        """Refuses an AI agent's change of a setting kept for people (`change="person"`, MCP-02).

        Raises:
            NotAllowedError: It is such a change.
        """
        if requester.agent and changes and key in self._repository.for_people():
            raise NotAllowedError("setting_not_for_agents", key=key)

    def _own(self, requester: Requester, scope: Scope, subject: str) -> frozenset[str]:
        """The keys an account that is no administrator may see and change: its preferences.

        Raises:
            NotAllowedError: It names no subject or another one than itself.
        """
        if scope != "user" or subject != requester.account:
            raise NotAllowedError("not_allowed")
        return self._repository.owned()

    def _view(
        self,
        entries: tuple[SettingEntry, ...],
        subject: tuple[Scope, str],
        *,
        changed: bool,
        before: tuple[SettingEntry, ...] = (),
    ) -> SettingsView:
        """The entries with the token of the subject's values, which a change names next."""
        version = self._repository.token(*subject)
        return SettingsView(entries, changed=changed, version=version, before=before)


def _scope(user: str | None, role: str | None) -> tuple[Scope, str]:
    """The scope and subject the options name; at most one of them."""
    if user is not None and role is not None:
        raise SettingsError("setting_user_and_role")
    if user is not None:
        return "user", user
    if role is not None:
        return "role", role
    return "system", ""
