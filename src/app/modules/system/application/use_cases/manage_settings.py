"""Use case `set`: show, change and reset the user settings (CLI-04, FMT-10)."""

import logging

from app.kernel.errors import SettingsError
from app.kernel.events import Event
from app.modules.system.application.ports.settings_repository import SettingsRepository
from app.modules.system.domain.setting import SettingEntry, SettingsView

logger = logging.getLogger(__name__)


class ManageSettings:
    """The four forms of `set`: all settings, one setting, a new value, back to the default.

    Args:
        repository: The stored user settings.
    """

    def __init__(self, repository: SettingsRepository) -> None:
        self._repository = repository

    def __call__(
        self,
        key: str | None = None,
        value: str | None = None,
        *,
        reset: bool = False,
        dry_run: bool = False,
        version: int | None = None,
    ) -> SettingsView:
        """Runs `set`, `set <key>`, `set <key> <value>` or `set <key> --reset`.

        Args:
            key: The dotted key; without it, every setting is shown.
            value: The new value.
            reset: Remove the stored value, so that the default applies.
            dry_run: Show the result without storing anything.
            version: The version of the settings the caller read; a change is refused if they
                changed since. `None` in the terminal, which changes them as they are.

        Returns:
            The affected settings as they are afterwards.

        Raises:
            SettingsError: The key is unknown or not changeable, the value does not fit, or the
                arguments do not form one of the four forms.
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        if key is None:
            if reset:
                raise SettingsError("setting_key_missing")
            return self._view(self._repository.entries(), changed=False)
        entry = self._repository.describe(key)
        if value is None:
            if not reset:
                return self._view((entry,), changed=False)
            stored = None
        elif reset:
            raise SettingsError("setting_value_and_reset", key=key)
        else:
            stored = self._repository.validate(key, value)
        if dry_run:
            return self._view((entry.with_stored(stored),), changed=False)
        if stored is None:
            self._repository.remove(key, version=version)
        else:
            self._repository.store(key, stored, version=version)
        logger.info(Event.SETTINGS_CHANGED, extra={"key": key, "value": stored, "reset": reset})
        return self._view((self._repository.describe(key),), changed=True)

    def _view(self, entries: tuple[SettingEntry, ...], *, changed: bool) -> SettingsView:
        return SettingsView(entries, changed=changed, version=self._repository.version())
