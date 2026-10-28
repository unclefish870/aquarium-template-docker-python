"""User settings as `set` shows and changes them (CLI-04, FMT-10)."""

from dataclasses import dataclass, replace

from app.kernel.settings import Source


@dataclass(frozen=True, slots=True)
class SettingEntry:
    """One changeable setting.

    Attributes:
        key: The dotted key, for example `log.level`.
        value: The value in effect, in text form.
        default: The value from YAML.
        source: Where the value in effect comes from; above `user`, a stored value has no effect.
    """

    key: str
    value: str
    default: str
    source: Source

    def with_stored(self, value: str | None) -> SettingEntry:
        """Returns the entry after storing a value, or after removing it with `None`.

        Environment variables and arguments still win over a stored value (FMT-11).
        """
        if self.source in {Source.ENVIRONMENT, Source.ARGUMENT}:
            return self
        if value is None:
            return replace(self, value=self.default, source=Source.DEFAULT)
        return replace(self, value=value, source=Source.USER)


@dataclass(frozen=True, slots=True)
class SettingsView:
    """The settings a `set` call shows or changed.

    Attributes:
        entries: The settings, sorted by key.
        changed: Whether the call changed the stored settings; `False` for a dry run.
        version: The version of the stored settings after the call; a change through the API
            names the version it read.
    """

    entries: tuple[SettingEntry, ...]
    changed: bool
    version: int
