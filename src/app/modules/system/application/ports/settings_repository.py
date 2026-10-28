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

    def version(self) -> int:
        """Returns the version of the stored settings; every change raises it."""
        ...

    def store(self, key: str, value: str, *, version: int | None = None) -> None:
        """Stores a validated value.

        Args:
            key: The key.
            value: The value, in canonical text form.
            version: The version the caller read; `None` stores whatever came before.

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        ...

    def remove(self, key: str, *, version: int | None = None) -> None:
        """Removes a stored value; the default applies again.

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        ...
