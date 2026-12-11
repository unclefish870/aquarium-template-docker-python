"""Fakes for the ports of the system module (QUA-09)."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path

from app.kernel.errors import ChangedMeanwhileError, NotFoundError, SettingsError
from app.kernel.files import Reach, StorageCapabilities
from app.kernel.settings import Scope, Source
from app.modules.system import (
    ActivitySample,
    Measurement,
    ServerStatus,
    SettingEntry,
    ToolDirectory,
)
from app.modules.system.domain.activity import DAY

LOCAL_FOLDER = StorageCapabilities(
    reach=Reach.LOCAL,
    folders=True,
    atomic_rename=True,
    server_side_copy=False,
    range_reads=True,
    free_space=True,
    set_times=True,
)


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
        return ServerStatus(True, 2, None, 2, 2, 2, 32, 9, 0, 100, 1000, 0.0, "steady")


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
        return self._same_device and {first, second} == {Path("/config"), Path("/data")}

    def part_sizes(self, folder: Path) -> dict[str, int]:
        return {"core.sqlite": 3000, "logs": 1000} if folder == Path("/config") else {}

    def capabilities(self, folder: Path) -> StorageCapabilities | None:
        """A local folder for every area; `/config` is none."""
        return None if folder == Path("/config") else LOCAL_FOLDER


class FakeSettingsRepository:
    """Settings in memory: defaults, allowed values per key, stored values by scope and subject.

    Args:
        defaults: Default value per key that scope `system` may store.
        allowed: Allowed values per key; a key without entry accepts any text.
        overrides: Values from the environment or arguments, which win over stored ones.
        fixed: Keys that exist but cannot be changed with `set`.
        personal: Keys that the scopes `role` and `user` may store as well; every account
            changes its own (`change="owner"`).
        roles: The role of every account.
        people: Keys an AI agent never changes through MCP (`change="person"`).
        refused: Values that do not fit together with the other values of their module, by key
            and value (or `None` for a reset), with the message key of the refusal.
    """

    def __init__(  # noqa: PLR0913 - what a settings definition holds
        self,
        defaults: Mapping[str, str],
        *,
        allowed: Mapping[str, set[str]] | None = None,
        overrides: Mapping[str, tuple[str, Source]] | None = None,
        fixed: frozenset[str] = frozenset({"log.file_count", "log.file_max_bytes"}),
        personal: frozenset[str] = frozenset({"ui.language", "ui.theme"}),
        roles: Mapping[str, str] | None = None,
        people: frozenset[str] = frozenset(),
        refused: Mapping[tuple[str, str | None], str] | None = None,
    ) -> None:
        self._defaults = dict(defaults)
        self._allowed = dict(allowed or {})
        self._overrides = dict(overrides or {})
        self._fixed = fixed
        self._personal = personal
        self._roles = dict(roles or {"anna": "operate", "admin": "admin"})
        self._people = people
        self._refused = dict(refused or {})
        self.values: dict[tuple[Scope, str], dict[str, str]] = {}
        self.revision = 0
        self.tokens: dict[tuple[Scope, str], int] = {}

    @property
    def stored(self) -> dict[str, str]:
        """The values of scope `system`."""
        return self.values.setdefault(("system", ""), {})

    def entries(self, scope: Scope = "system", subject: str = "") -> tuple[SettingEntry, ...]:
        keys = [k for k in self._defaults if scope == "system" or k in self._personal]
        return tuple(self._entry(key, scope, subject) for key in keys)

    def describe(self, key: str, scope: Scope = "system", subject: str = "") -> SettingEntry:
        self._check_key(key, scope)
        return self._entry(key, scope, subject)

    def validate(self, key: str, value: str, scope: Scope = "system") -> str:
        self._check_key(key, scope)
        if key in self._allowed and value not in self._allowed[key]:
            raise SettingsError("setting_invalid", key=key, value=value, allowed="")
        return value

    def preview(
        self, key: str, value: str | None, scope: Scope = "system", subject: str = ""
    ) -> SettingEntry:
        saved = {where: dict(values) for where, values in self.values.items()}
        own = self.values.setdefault((scope, subject), {})
        own.pop(key, None)
        if value is not None:
            own[key] = value
        try:
            return self._entry(key, scope, subject)
        finally:
            self.values = saved

    def check_change(
        self, key: str, value: str | None, scope: Scope = "system", subject: str = ""
    ) -> None:
        del scope, subject  # the fake refuses by key and value alone
        if (key, value) in self._refused:
            raise SettingsError(self._refused[key, value], key=key)

    def owned(self) -> frozenset[str]:
        return self._personal

    def for_people(self) -> frozenset[str]:
        return self._people

    def version(self) -> int:
        return self.revision

    def token(self, scope: Scope = "system", subject: str = "") -> int:
        return self.tokens.get((scope, subject), 0)

    def store(
        self,
        key: str,
        value: str,
        *,
        scope: Scope = "system",
        subject: str = "",
        version: int | None = None,
    ) -> None:
        self._change(version, scope, subject)
        self.values.setdefault((scope, subject), {})[key] = value

    def remove(
        self,
        key: str,
        *,
        scope: Scope = "system",
        subject: str = "",
        version: int | None = None,
    ) -> None:
        self._change(version, scope, subject)
        self.values.setdefault((scope, subject), {}).pop(key, None)

    def _change(self, version: int | None, scope: Scope, subject: str) -> None:
        now = self.token(scope, subject)
        if version is not None and version != now:
            raise ChangedMeanwhileError("changed_meanwhile", version=version, current=now)
        self.tokens[scope, subject] = now + 1
        self.revision += 1

    def _check_key(self, key: str, scope: Scope) -> None:
        if key not in self._defaults and key not in self._fixed:
            raise SettingsError("setting_unknown", key=key)
        if key in self._fixed or (scope != "system" and key not in self._personal):
            raise SettingsError("setting_not_changeable", key=key)

    def _entry(self, key: str, scope: Scope, subject: str) -> SettingEntry:
        default = self._defaults[key]
        if key in self._overrides and (
            scope == "system" or self._overrides[key][1] is not Source.ARGUMENT
        ):
            value, source = self._overrides[key]
            return SettingEntry(key, value, default, source)
        layers: list[tuple[Source, Scope, str]] = [(Source.SYSTEM, "system", "")]
        if scope == "role":
            layers.append((Source.ROLE, "role", subject))
        elif scope == "user":
            if subject not in self._roles:
                raise NotFoundError("account_unknown", user=subject)
            layers += [(Source.ROLE, "role", self._roles[subject]), (Source.USER, "user", subject)]
        value, source = default, Source.DEFAULT
        for layer_source, layer_scope, who in layers:
            found = self.values.get((layer_scope, who), {})
            if key in found:
                value, source = found[key], layer_source
        return SettingEntry(key, value, default, source)


class InMemoryActivity:
    """The measured minutes in memory; the contract tests keep it like the table."""

    def __init__(self) -> None:
        self._minutes: dict[datetime, tuple[Measurement, int | None]] = {}

    def record(self, at: datetime, measurement: Measurement) -> None:
        before = self._minutes.get(at - timedelta(minutes=1))
        total = measurement.requests_total
        earlier = None if before is None else before[0].requests_total
        requests = total - earlier if earlier is not None and total >= earlier else None
        self._minutes[at] = (measurement, requests)
        for old in [minute for minute in self._minutes if minute <= at - DAY]:
            del self._minutes[old]

    def samples(self, after: datetime | None = None) -> tuple[ActivitySample, ...]:
        return tuple(
            ActivitySample(
                at,
                measurement.memory_used,
                measurement.memory_limit,
                measurement.memory_pressure,
                measurement.stage,
                measurement.jobs_running,
                measurement.jobs_waiting,
                requests,
            )
            for at, (measurement, requests) in sorted(self._minutes.items())
            if after is None or at > after
        )


class InMemoryToolDirectory:
    """The record of the start in memory; the contract tests keep it like the TinyDB file."""

    def __init__(self) -> None:
        self._record: ToolDirectory | None = None
        self.writes = 0

    def recorded(self) -> ToolDirectory | None:
        return self._record

    def record(self, directory: ToolDirectory) -> None:
        self._record = directory
        self.writes += 1


class FakeDirectoryProbe:
    """Finds the tools and the system a test hands it."""

    def __init__(self, found: ToolDirectory) -> None:
        self.found = found

    def measure(self) -> ToolDirectory:
        return self.found
