"""Fakes for the ports of the system module (QUA-09)."""

from collections.abc import Mapping
from pathlib import Path

from app.kernel.errors import ChangedMeanwhileError, SettingsError
from app.kernel.settings import Source
from app.modules.system import ServerStatus, SettingEntry


class FakeProbe:
    """A health probe with a fixed outcome."""

    def __init__(self, name: str, *, healthy: bool) -> None:
        self.name = name
        self._healthy = healthy

    def healthy(self) -> bool:
        return self._healthy


class FakeServer:
    """The web server as `serve` measured it."""

    def server(self) -> ServerStatus:
        return ServerStatus(True, 2, None, 2, 2, 32, 9, 0, 100, 1000, 0.0)


class FakeVolumes:
    """Volume facts from a table; folders not in it are missing."""

    def __init__(
        self, free: Mapping[Path, int], writable: set[Path], *, same_device: bool = False
    ) -> None:
        self._free = free
        self._writable = writable
        self._same_device = same_device

    def free_bytes(self, folder: Path) -> int | None:
        return self._free.get(folder)

    def is_writable(self, folder: Path) -> bool:
        return folder in self._writable

    def same_device(self, first: Path, second: Path) -> bool:
        return self._same_device and {first, second} == {Path("/data"), Path("/backups")}

    def part_sizes(self, folder: Path) -> dict[str, int]:
        return {"program.sqlite": 3000, "logs": 1000} if folder == Path("/data") else {}


class FakeSettingsRepository:
    """Settings in memory: defaults, allowed values per key, stored values and overrides from above.

    Args:
        defaults: Default value per changeable key.
        allowed: Allowed values per key; a key without entry accepts any text.
        overrides: Values from the environment or arguments, which win over stored ones.
        fixed: Keys that exist but cannot be changed with `set`.
    """

    def __init__(
        self,
        defaults: Mapping[str, str],
        allowed: Mapping[str, set[str]] | None = None,
        overrides: Mapping[str, tuple[str, Source]] | None = None,
        fixed: frozenset[str] = frozenset({"log.file_count", "log.file_max_bytes"}),
    ) -> None:
        self._defaults = dict(defaults)
        self._allowed = dict(allowed or {})
        self._overrides = dict(overrides or {})
        self._fixed = fixed
        self.stored: dict[str, str] = {}
        self.revision = 0

    def entries(self) -> tuple[SettingEntry, ...]:
        return tuple(self._entry(key) for key in sorted(self._defaults))

    def describe(self, key: str) -> SettingEntry:
        self._check_key(key)
        return self._entry(key)

    def validate(self, key: str, value: str) -> str:
        self._check_key(key)
        if key in self._allowed and value not in self._allowed[key]:
            raise SettingsError("setting_invalid", key=key, value=value, allowed="")
        return value

    def version(self) -> int:
        return self.revision

    def store(self, key: str, value: str, *, version: int | None = None) -> None:
        self._change(version)
        self.stored[key] = value

    def remove(self, key: str, *, version: int | None = None) -> None:
        self._change(version)
        self.stored.pop(key, None)

    def _change(self, version: int | None) -> None:
        if version is not None and version != self.revision:
            raise ChangedMeanwhileError("changed_meanwhile", version=version, current=self.revision)
        self.revision += 1

    def _check_key(self, key: str) -> None:
        if key in self._fixed:
            raise SettingsError("setting_not_changeable", key=key)
        if key not in self._defaults:
            raise SettingsError("setting_unknown", key=key)

    def _entry(self, key: str) -> SettingEntry:
        default = self._defaults[key]
        if key in self._overrides:
            value, source = self._overrides[key]
            return SettingEntry(key, value, default, source)
        if key in self.stored:
            return SettingEntry(key, self.stored[key], default, Source.USER)
        return SettingEntry(key, default, default, Source.DEFAULT)
