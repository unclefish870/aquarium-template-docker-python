"""Port to the stored user settings (FMT-07)."""

from typing import Protocol

from app.modules.system.domain.setting import SettingEntry


class SettingsRepository(Protocol):
    """The changeable settings: values in effect, defaults and the stored values."""

    def entries(self) -> tuple[SettingEntry, ...]:
        """Returns every changeable setting, sorted by key."""
        ...

    def describe(self, key: str) -> SettingEntry:
        """Returns one changeable setting.

        Raises:
            SettingsError: The key is unknown (`setting_unknown`) or not changeable with `set`
                (`setting_not_changeable`).
        """
        ...

    def validate(self, key: str, value: str) -> str:
        """Checks a value for a key and returns it in its canonical text form.

        Raises:
            SettingsError: The key is unknown or not changeable, or the value does not fit.
        """
        ...

    def store(self, key: str, value: str) -> None:
        """Stores a validated value."""
        ...

    def remove(self, key: str) -> None:
        """Removes a stored value; the default applies again."""
        ...
