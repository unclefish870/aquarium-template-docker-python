"""The settings repository on the XML user settings file (FMT-07, FMT-11)."""

from collections.abc import Mapping

from app.kernel.errors import SettingsError
from app.modules.system.domain.setting import SettingEntry
from app.platform.config import (
    AppConfig,
    format_value,
    get_value,
    parse_value,
    resolve,
    setting_keys,
    valid_user_values,
)
from app.platform.user_settings import UserSettingsFile


class XmlSettingsRepository:
    """Stores user values in user_settings.xml and computes the values in effect.

    Args:
        config: The validated app_config.yaml.
        file: The user settings file.
        environ: The process environment.
        arguments: Values from CLI arguments of the running call.
    """

    def __init__(
        self,
        config: AppConfig,
        file: UserSettingsFile,
        environ: Mapping[str, str],
        arguments: Mapping[str, str],
    ) -> None:
        self._config = config
        self._file = file
        self._environ = environ
        self._arguments = arguments

    def entries(self) -> tuple[SettingEntry, ...]:
        """Returns every changeable setting, sorted by key."""
        stored = self._valid_stored()
        resolved = resolve(
            self._config, user=stored, environ=self._environ, arguments=self._arguments
        )
        return tuple(
            SettingEntry(
                key=key,
                value=format_value(get_value(resolved.settings, key)),
                default=format_value(get_value(self._config.defaults, key)),
                source=resolved.sources[key],
            )
            for key in sorted(self._config.user_overridable)
        )

    def describe(self, key: str) -> SettingEntry:
        """Returns one changeable setting.

        Raises:
            SettingsError: The key is unknown or not changeable with `set`.
        """
        self._check_key(key)
        return next(entry for entry in self.entries() if entry.key == key)

    def validate(self, key: str, value: str) -> str:
        """Checks a value for a key and returns its canonical text form.

        Raises:
            SettingsError: The key is unknown or not changeable, or the value does not fit.
        """
        self._check_key(key)
        return format_value(parse_value(key, value))

    def version(self) -> int:
        """Returns the version of the stored settings, which every change raises."""
        return self._file.revision()

    def store(self, key: str, value: str, *, version: int | None = None) -> None:
        """Stores a validated value; stored values that are no longer valid are dropped (FMT-07).

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        self._file.update(lambda stored: self._valid(stored) | {key: value}, expected=version)

    def remove(self, key: str, *, version: int | None = None) -> None:
        """Removes a stored value; stored values that are no longer valid are dropped (FMT-07).

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        self._file.update(
            lambda stored: {k: v for k, v in self._valid(stored).items() if k != key},
            expected=version,
        )

    def _valid_stored(self) -> dict[str, str]:
        return self._valid(self._file.read())

    def _valid(self, stored: Mapping[str, str]) -> dict[str, str]:
        return valid_user_values(self._config, stored)

    def _check_key(self, key: str) -> None:
        if key not in setting_keys():
            raise SettingsError("setting_unknown", key=key)
        if key not in self._config.user_overridable:
            raise SettingsError("setting_not_changeable", key=key)
