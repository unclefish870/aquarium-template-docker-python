"""Adapter: the stored settings in the program database (data/migrations/program/0014_settings.sql).

The value in effect for a subject is the default, then the values of the scopes from `system` to
the subject's own, then the environment (FMT-11). Only values that the definition allows count;
the others stay stored, ignored, until the start check reports them (`reconcile`).
"""

import logging
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from pathlib import Path

from app.kernel.errors import ChangedMeanwhileError, NotFoundError, SettingsError
from app.kernel.events import Event
from app.kernel.settings import Scope, Source
from app.modules.system.domain.setting import SettingEntry, SkippedValue, StoredValue
from app.platform.config import (
    AppConfig,
    format_value,
    rejection,
    setting_keys,
    usable_values,
)
from app.platform.database import Database
from app.platform.settings_definition import SettingDefinition

logger = logging.getLogger(__name__)

type Layer = tuple[Source, Mapping[str, str]]
"""The values one source contributes, by key."""

_SOURCE: Mapping[Scope, Source] = {
    "system": Source.SYSTEM,
    "role": Source.ROLE,
    "user": Source.USER,
}


class SqliteSettingsRepository:
    """The settings users change, in the tables `setting` and `settings_version`.

    Args:
        config: The validated configuration with the settings definition.
        database: The program database.
        environ: The process environment.
        arguments: Values from CLI arguments of the running call; they apply to scope `system`.
        role_of: The role of an account; raises `NotFoundError` for an unknown account.
        accounts: The names of every account, for `export setting`.
    """

    def __init__(  # noqa: PLR0913 - the parts the values in effect come from
        self,
        config: AppConfig,
        database: Database,
        environ: Mapping[str, str],
        arguments: Mapping[str, str],
        *,
        role_of: Callable[[str], str],
        accounts: Callable[[], Sequence[str]] = tuple,
    ) -> None:
        self._config = config
        self._definition = config.definition
        self._database = database
        self._environ = environ
        self._arguments = arguments
        self._role_of = role_of
        self._accounts = accounts

    def entries(self, scope: Scope = "system", subject: str = "") -> tuple[SettingEntry, ...]:
        """Returns every setting that may be stored in the scope, in the order of the definition.

        Raises:
            SettingsError: The subject does not fit the scope.
            NotFoundError: The account of scope `user` does not exist.
        """
        layers = self._layers(scope, subject)
        return tuple(self._entry(s, layers) for s in self._definition.changeable(scope))

    def describe(self, key: str, scope: Scope = "system", subject: str = "") -> SettingEntry:
        """Returns one setting as the subject sees it.

        Raises:
            SettingsError: The key is unknown, may not be stored in the scope, or the subject
                does not fit the scope.
        """
        return self._entry(self._setting(key, scope), self._layers(scope, subject))

    def validate(self, key: str, value: str, scope: Scope = "system") -> str:
        """Checks a value for a key and returns its canonical text form.

        Raises:
            SettingsError: The key is unknown or may not be stored in the scope, or the value
                does not fit.
        """
        return format_value(self._setting(key, scope).parse(value))

    def preview(
        self, key: str, value: str | None, scope: Scope = "system", subject: str = ""
    ) -> SettingEntry:
        """Returns the setting as it would be after storing a value, or removing it with `None`."""
        setting = self._setting(key, scope)
        layers: list[Layer] = []
        for source, values in self._layers(scope, subject):
            changed = dict(values)
            if source is _SOURCE[scope]:
                changed.pop(key, None)
                if value is not None:
                    changed[key] = value
            layers.append((source, changed))
        return self._entry(setting, layers)

    def system_values(self) -> dict[str, str]:
        """The values of scope `system` that apply, for the settings of the process."""
        with self._database.connect() as connection:
            return usable_values(self._definition, "system", _stored(connection, "system", ""))

    def version(self) -> int:
        """Returns the version of the stored settings, which every change raises."""
        with self._database.connect() as connection:
            return int(connection.execute("SELECT version FROM settings_version").fetchone()[0])

    def store(
        self,
        key: str,
        value: str,
        *,
        scope: Scope = "system",
        subject: str = "",
        version: int | None = None,
    ) -> None:
        """Stores a validated value; in scope `system` the default is stored as no value.

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        if scope == "system" and value == self._definition.get(key).default:
            self.remove(key, scope=scope, subject=subject, version=version)
            return
        with self._change(version) as connection:
            connection.execute(
                "INSERT INTO setting (scope, subject, key, value) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (scope, subject, key) DO UPDATE SET value = excluded.value",
                (scope, subject, key, value),
            )

    def remove(
        self,
        key: str,
        *,
        scope: Scope = "system",
        subject: str = "",
        version: int | None = None,
    ) -> None:
        """Removes a stored value; the next lower one applies again.

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        with self._change(version) as connection:
            connection.execute(
                "DELETE FROM setting WHERE scope = ? AND subject = ? AND key = ?",
                (scope, subject, key),
            )

    def forget(self, account: str) -> None:
        """Removes the values of an account that was deleted, so that a new one starts afresh."""
        with self._change(None) as connection:
            connection.execute(
                "DELETE FROM setting WHERE scope = 'user' AND subject = ?", (account,)
            )

    def scopes(self) -> tuple[Scope, ...]:
        """The scopes the program knows."""
        return self._definition.scopes

    def subjects(self, scope: Scope) -> tuple[str, ...]:
        """Whom values of a scope apply to: `""`, every role, or every account."""
        if scope == "system":
            return ("",)
        return self._definition.roles if scope == "role" else tuple(self._accounts())

    def effective(self, scope: Scope, subject: str) -> tuple[StoredValue, ...]:
        """The value in effect of every setting of the scope, without the call's options."""
        layers = [
            layer for layer in self._layers(scope, subject) if layer[0] is not Source.ARGUMENT
        ]
        return tuple(
            StoredValue(scope, subject, setting.key, self._entry(setting, layers).value)
            for setting in self._definition.changeable(scope)
        )

    def check(
        self, values: Sequence[StoredValue]
    ) -> tuple[tuple[StoredValue, ...], tuple[SkippedValue, ...]]:
        """Splits values into those that may be stored and those that may not, with the reason."""
        accepted: list[StoredValue] = []
        skipped: list[SkippedValue] = []
        for value in values:
            reason = self._subject_problem(value.scope, value.subject) or rejection(
                self._definition, value.scope, value.key, value.value
            )
            if reason is None and value.scope == "user":
                try:
                    self._role_of(value.subject)
                except NotFoundError as error:
                    reason = error.message_key
            if reason is None:
                accepted.append(value)
            else:
                skipped.append(SkippedValue(value, reason))
        return tuple(accepted), tuple(skipped)

    def load(self, values: Sequence[StoredValue]) -> int:
        """Stores checked values in one change and returns how many stored values changed.

        What the scopes below give anyway is stored as none, so that only differences are kept
        (FMT-07).
        """
        with self._database.connect() as connection:
            rows = connection.execute("SELECT scope, subject, key, value FROM setting").fetchall()
        before = {(s, who, k): v for s, who, k, v in rows}
        after = dict(before)
        for scope in ("system", "role", "user"):
            for value in (v for v in values if v.scope == scope):
                where = (value.scope, value.subject, value.key)
                if value.value == self._below(after, value):
                    after.pop(where, None)
                else:
                    after[where] = value.value
        changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
        if not changed:
            return 0
        with self._change(None) as connection:
            for scope, subject, key in changed:
                connection.execute(
                    "DELETE FROM setting WHERE scope = ? AND subject = ? AND key = ?",
                    (scope, subject, key),
                )
                if (scope, subject, key) in after:
                    connection.execute(
                        "INSERT INTO setting (scope, subject, key, value) VALUES (?, ?, ?, ?)",
                        (scope, subject, key, after[scope, subject, key]),
                    )
        return len(changed)

    def _below(self, stored: Mapping[tuple[str, str, str], str], value: StoredValue) -> str:
        """The value the scopes below give the subject: the default, the program's, its role's."""
        below: list[tuple[str, str]] = []
        if value.scope != "system":
            below.append(("system", ""))
        if value.scope == "user":
            below.append(("role", self._role_of(value.subject)))
        result = self._definition.get(value.key).default
        for scope, subject in below:
            result = stored.get((scope, subject, value.key), result)
        return result

    def reconcile(self) -> None:
        """The start check: renames and removes keys as the definition says, reports the rest.

        A renamed key keeps its value under the new name, unless the new name has one already;
        a removed key loses its value. Every other value the definition does not allow stays
        stored, so that an older program version still finds it, and is logged once here.
        """
        renamed, removed = self._definition.renamed, self._definition.removed
        with self._database.connect() as connection:
            rows = connection.execute("SELECT scope, subject, key, value FROM setting").fetchall()
        if any(key in renamed or key in removed for _, _, key, _ in rows):
            with self._change(None) as connection:
                for old, new in renamed.items():
                    connection.execute(
                        "UPDATE OR IGNORE setting SET key = ? WHERE key = ?", (new, old)
                    )
                    logger.info(Event.SETTINGS_MIGRATED, extra={"key": old, "renamed_to": new})
                stale = (*renamed, *removed)
                connection.execute(
                    f"DELETE FROM setting WHERE key IN ({', '.join('?' * len(stale))})",  # noqa: S608 - placeholders only
                    stale,
                )
            with self._database.connect() as connection:
                rows = connection.execute(
                    "SELECT scope, subject, key, value FROM setting"
                ).fetchall()
        for scope, subject, key, value in rows:
            reason = rejection(self._definition, scope, key, value) or self._subject_problem(
                scope, subject
            )
            if reason is not None:
                logger.warning(
                    Event.SETTINGS_KEY_IGNORED,
                    extra={"key": key, "scope": scope, "subject": subject, "reason": reason},
                )

    def _entry(self, setting: SettingDefinition, layers: list[Layer]) -> SettingEntry:
        value, source = setting.default, Source.DEFAULT
        for layer_source, values in layers:
            if setting.key in values:
                value, source = values[setting.key], layer_source
        name = setting.environment
        if name is not None and name in self._environ:
            value = format_value(setting.parse(self._environ[name]))
            source = Source.ENVIRONMENT
        return SettingEntry(setting.key, value, setting.default, source)

    def _layers(self, scope: Scope, subject: str) -> list[Layer]:
        """The stored values from scope `system` up to the subject's own, then the arguments."""
        self._check_subject(scope, subject)
        wanted: list[tuple[Scope, str]] = [("system", "")]
        if scope == "role":
            wanted.append(("role", subject))
        elif scope == "user":
            wanted += [("role", self._role_of(subject)), ("user", subject)]
        with self._database.connect() as connection:
            layers: list[Layer] = [
                (_SOURCE[s], usable_values(self._definition, s, _stored(connection, s, who)))
                for s, who in wanted
            ]
        if scope == "system":
            layers.append((Source.ARGUMENT, self._arguments))
        return layers

    def _setting(self, key: str, scope: Scope) -> SettingDefinition:
        if key not in self._definition.settings and key in setting_keys():
            raise SettingsError("setting_not_changeable", key=key)  # set in YAML only
        setting = self._definition.get(key)
        if scope not in setting.scopes:
            raise SettingsError("setting_not_changeable", key=key)
        return setting

    def _check_subject(self, scope: Scope, subject: str) -> None:
        reason = self._subject_problem(scope, subject)
        if reason is not None:
            raise SettingsError(reason, scope=scope, subject=subject)

    def _subject_problem(self, scope: str, subject: str) -> str | None:
        if scope not in self._definition.scopes:
            return "setting_scope_unknown"
        if (scope == "system") != (subject == ""):
            return "setting_subject_invalid"
        if scope == "role" and subject not in self._definition.roles:
            return "setting_subject_invalid"
        return None

    @contextmanager
    def _change(self, version: int | None) -> Iterator[sqlite3.Connection]:
        """One transaction that changes the stored settings and raises their version."""
        with self._database.transaction() as connection:
            current = int(connection.execute("SELECT version FROM settings_version").fetchone()[0])
            if version is not None and version != current:
                raise ChangedMeanwhileError("changed_meanwhile", version=version, current=current)
            connection.execute("UPDATE settings_version SET version = version + 1")
            yield connection


def _stored(connection: sqlite3.Connection, scope: Scope, subject: str) -> dict[str, str]:
    rows = connection.execute(
        "SELECT key, value FROM setting WHERE scope = ? AND subject = ?", (scope, subject)
    )
    return {str(key): str(value) for key, value in rows}


def peek_system_values(database: Path) -> tuple[int, dict[str, str]]:
    """The version and the values of scope `system`, read without changing anything.

    The start reads them before the migrations, so that logging and the other settings of the
    start apply at once; a database that is missing, older or damaged gives none.

    Returns:
        The version, -1 without one, and the stored values of scope `system`.
    """
    uri = f"{database.resolve().as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            version = connection.execute("SELECT version FROM settings_version").fetchone()
            values = _stored(connection, "system", "")
    except sqlite3.Error:
        return -1, {}
    return (-1 if version is None else int(version[0])), values
