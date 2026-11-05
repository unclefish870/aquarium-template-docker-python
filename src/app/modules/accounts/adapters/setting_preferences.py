"""Adapter: the preferences as the account's settings of scope `user` (FMT-07, UI-08).

`ui.theme` and `ui.language` are settings of the definition like any other; an account's own
value is stored for it, and without one its role's or the program's applies.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from app.kernel.settings import Language, Source
from app.modules.accounts.domain.account import Preferences, Theme

_KEYS = {"theme": "ui.theme", "language": "ui.language"}


class Described(Protocol):
    """A setting as `set <key> --user <name>` shows it: its value and where that comes from."""

    @property
    def value(self) -> str:
        """The value in effect."""
        ...

    @property
    def source(self) -> Source:
        """Where it comes from; `user` when the account chose it."""
        ...


class SettingPreferences:
    """The preferences through the stored settings.

    Args:
        read: The settings of an account by key, as `set --user <name>` shows them; one read
            for all, since every request asks for the account's language.
        write: Stores the value of a setting for an account.
        remove: Removes the value of a setting stored for an account.
        forget: Removes every value stored for an account.
    """

    def __init__(
        self,
        read: Callable[[str], Mapping[str, Described]],
        write: Callable[[str, str, str], None],
        remove: Callable[[str, str], None],
        forget: Callable[[str], None],
    ) -> None:
        self._read = read
        self._write = write
        self._remove = remove
        self._forget = forget

    def get(self, name: str) -> Preferences:
        """Returns what applies to the account."""
        settings = self._read(name)
        language: Language = settings[_KEYS["language"]].value  # type: ignore[assignment]
        return Preferences(theme=Theme(settings[_KEYS["theme"]].value), language=language)

    def own(self, name: str) -> frozenset[str]:
        """The preferences stored for the account itself."""
        settings = self._read(name)
        return frozenset(
            preference for preference, key in _KEYS.items() if settings[key].source is Source.USER
        )

    def inherit(self, name: str, preference: str) -> None:
        """Removes the account's own value of the preference."""
        self._remove(name, _KEYS[preference])

    def put(self, name: str, preferences: Preferences) -> None:
        """Stores every preference that differs from what applies now."""
        current = self.get(name)
        if preferences.theme != current.theme:
            self._write(name, _KEYS["theme"], preferences.theme.value)
        if preferences.language != current.language:
            self._write(name, _KEYS["language"], preferences.language)

    def forget(self, name: str) -> None:
        """Removes everything the account chose."""
        self._forget(name)
