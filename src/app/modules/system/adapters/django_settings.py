"""Adapter: the stored settings in the core database, through Django's ORM (FMT-07).

The value in effect for a subject is the default, then the values of the scopes from `system` to
the subject's own, then the environment (FMT-11). Only values that the definition allows count;
the others stay stored, ignored, until the start check reports them (`reconcile`).

Every request reads the settings of its account. The stored values are read once per version of
the settings and kept in the process's cache (DAT-18, platform/versions.py); every change raises
the version in the same transaction. Beside it each subject (the program, a role, an account) has
a token of its own values, which a change names (`If-Match`, UI-18): one account changing its own
preferences never refuses another's change, while two changes of the same subject still do.
"""

import logging
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import replace
from pathlib import Path

# Any (QUA-02): Django's manager, known only once Django is set up.
from typing import Any, cast

from app.kernel.errors import ChangedMeanwhileError, NotFoundError, SettingsError
from app.kernel.events import Event
from app.kernel.settings import Scope, Source
from app.modules.system.domain.setting import SettingEntry, SkippedValue, StoredValue
from app.platform.config import (
    AppConfig,
    check_together,
    format_value,
    misfitting_modules,
    refusals,
    rejection,
    setting_keys,
    usable_values,
)
from app.platform.database import reading
from app.platform.orm import retried, translated
from app.platform.settings_definition import SettingDefinition
from app.platform.versions import (
    SETTINGS,
    TOKENS,
    cached,
    current,
    drop_token,
    raise_token,
    raise_version,
    token,
)

# Django is imported inside the methods, once it is set up: `peek_system_values` runs before.
# ruff: noqa: PLC0415

logger = logging.getLogger(__name__)

type Layer = tuple[Source, Mapping[str, str]]
"""The values one source contributes, by key."""

_SOURCE: Mapping[Scope, Source] = {
    "system": Source.SYSTEM,
    "role": Source.ROLE,
    "user": Source.USER,
}


class DjangoSettingsRepository:
    """The settings users change, in the table `setting`; their versions in `version` (DAT-18).

    Args:
        config: The validated configuration with the settings definition.
        environ: The process environment.
        arguments: Values from CLI arguments of the running call; they apply to scope `system`.
        role_of: The role of an account; raises `NotFoundError` for an unknown account.
        accounts: The names of every account, for `export setting`.
        custom_roles: The names of the custom roles (UI-04); the fixed ones come from the
            definition.
    """

    def __init__(  # noqa: PLR0913 - the definition, its sources, and who the subjects are
        self,
        config: AppConfig,
        environ: Mapping[str, str],
        arguments: Mapping[str, str],
        *,
        role_of: Callable[[str], str],
        accounts: Callable[[], Sequence[str]] = tuple,
        custom_roles: Callable[[], Sequence[str]] = tuple,
    ) -> None:
        self._config = config
        self._definition = config.definition
        self._environ = environ
        self._arguments = arguments
        self._role_of = role_of
        self._accounts = accounts
        self._custom_roles = custom_roles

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
        return self._entry(self._setting(key, scope), self._changed(key, value, scope, subject))

    def check_change(
        self, key: str, value: str | None, scope: Scope = "system", subject: str = ""
    ) -> None:
        """Refuses a change after which the values of the key's module no longer fit together.

        Raises:
            SettingsError: The module's `check` refuses the values; its message says why.
        """
        layers = self._changed(key, value, scope, subject)
        module = key.split(".", 1)[0]
        values = {
            setting.key: self._entry(setting, layers).value
            for setting in self._definition.settings.values()
            if setting.key.split(".", 1)[0] == module
        }
        check_together(self._config, values)

    def owned(self) -> frozenset[str]:
        """The keys every account changes for itself, such as its theme (`change="owner"`)."""
        return frozenset(k for k, s in self._definition.settings.items() if s.change == "owner")

    def for_people(self) -> frozenset[str]:
        """The keys an AI agent never changes through MCP (`change="person"`, MCP-02)."""
        return frozenset(k for k, s in self._definition.settings.items() if s.change == "person")

    def _changed(self, key: str, value: str | None, scope: Scope, subject: str) -> list[Layer]:
        """The layers of a subject with a value stored for it, or removed with `None`."""
        layers: list[Layer] = []
        for source, values in self._layers(scope, subject):
            changed = dict(values)
            if source is _SOURCE[scope]:
                changed.pop(key, None)
                if value is not None:
                    changed[key] = value
            layers.append((source, changed))
        return layers

    def system_values(self) -> dict[str, str]:
        """The values of scope `system` that apply, for the settings of the process."""
        return usable_values(self._definition, "system", _stored("system", ""))

    def version(self) -> int:
        """Returns the version of the stored settings, which every change raises."""
        return current(SETTINGS)

    def token(self, scope: Scope = "system", subject: str = "") -> int:
        """Returns the token of one subject's own values, which every change of them raises."""
        return token(_token(scope, subject))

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
            ChangedMeanwhileError: The subject's values are no longer at the token `version`.
        """
        if scope == "system" and value == self._definition.get(key).default:
            self.remove(key, scope=scope, subject=subject, version=version)
            return
        self._change(
            lambda rows: rows.update_or_create(
                scope=scope, subject=subject, key=key, defaults={"value": value}
            ),
            (scope, subject),
            version,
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
            ChangedMeanwhileError: The subject's values are no longer at the token `version`.
        """
        self._change(
            lambda rows: rows.filter(scope=scope, subject=subject, key=key).delete(),
            (scope, subject),
            version,
        )

    def forget(self, account: str) -> None:
        """Removes the values of an account that was deleted, so that a new one starts afresh."""

        def forget(rows: Any) -> None:  # Any (QUA-02): Django's manager
            rows.filter(scope="user", subject=account).delete()
            drop_token(_token("user", account))

        self._change(forget)

    def forget_role(self, role: str) -> None:
        """Removes the values of a custom role that was deleted, so that a new one starts afresh."""

        def forget(rows: Any) -> None:  # Any (QUA-02): Django's manager
            rows.filter(scope="role", subject=role).delete()
            drop_token(_token("role", role))

        self._change(forget)

    def rename_role(self, role: str, name: str) -> None:
        """Moves the values of a custom role to its new name."""

        def rename(rows: Any) -> None:  # Any (QUA-02): Django's manager
            rows.filter(scope="role", subject=role).update(subject=name)
            drop_token(_token("role", role))
            raise_token(_token("role", name))

        self._change(rename)

    def scopes(self) -> tuple[Scope, ...]:
        """The scopes the program knows."""
        return self._definition.scopes

    def subjects(self, scope: Scope) -> tuple[str, ...]:
        """Whom values of a scope apply to: `""`, every role, or every account."""
        if scope == "system":
            return ("",)
        return self._roles() if scope == "role" else tuple(self._accounts())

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
            if reason is None:  # in the form `set` stores, so that equal values compare equal
                text = format_value(self._definition.get(value.key).parse(value.value))
                accepted.append(replace(value, value=text))
            else:
                skipped.append(SkippedValue(value, reason))
        refused = self._refused(accepted)
        for value in accepted:
            problem = refused.get((value.scope, value.subject, value.key.split(".", 1)[0]))
            if problem is not None:
                skipped.append(SkippedValue(value, problem.message_key))
        kept = (v for v in accepted if (v.scope, v.subject, v.key.split(".", 1)[0]) not in refused)
        return tuple(kept), tuple(skipped)

    def typed(self, key: str, text: str) -> object:
        """A valid value's text form as the definition reads it: a truth value, a number, a list."""
        return self._definition.get(key).parse(text)

    def _refused(self, values: Sequence[StoredValue]) -> dict[tuple[str, str, str], SettingsError]:
        """The modules whose `check` refuses their values for a subject once these are stored.

        Returns:
            The refusal by scope, subject and module, as `set` would refuse one value of them.
        """
        refused: dict[tuple[str, str, str], SettingsError] = {}
        for scope, subject in dict.fromkeys((v.scope, v.subject) for v in values):
            layers: list[Layer] = [
                (source, found)
                for source, found in self._layers(scope, subject)
                if source is not Source.ARGUMENT
            ]
            own = {v.key: v.value for v in values if (v.scope, v.subject) == (scope, subject)}
            source, stored = layers[-1]  # the subject's own values, as they would be stored
            layers[-1] = (source, {**stored, **own})
            effective = {
                setting.key: self._entry(setting, layers).value
                for setting in self._definition.settings.values()
            }
            for module, problem in refusals(self._config, effective):
                refused[scope, subject, module] = problem
        return refused

    def load(self, values: Sequence[StoredValue]) -> int:
        """Stores checked values in one change and returns how many stored values changed.

        What the scopes below give anyway is stored as none, so that only differences are kept
        (FMT-07).
        """
        if not self._planned(values, _all())[1]:
            return 0

        def load(rows: Any) -> int:  # Any (QUA-02): Django's manager
            after, changed = self._planned(values, _all())  # again: a `set` meanwhile stays
            for scope, subject, key in changed:
                rows.filter(scope=scope, subject=subject, key=key).delete()
                if (scope, subject, key) in after:
                    text = after[scope, subject, key]
                    rows.create(scope=scope, subject=subject, key=key, value=text)
            for scope, subject in sorted({(scope, subject) for scope, subject, _ in changed}):
                raise_token(_token(scope, subject))
            return len(changed)

        return self._change(load)

    def _planned(
        self, values: Sequence[StoredValue], rows: Sequence[tuple[str, str, str, str]]
    ) -> tuple[dict[tuple[str, str, str], str], set[tuple[str, str, str]]]:
        """The stored values once these are loaded, and which of them change."""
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
        return after, changed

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
        stored, so that an older program version still finds it, and is logged once here; so are
        the values of a module that do not fit together, which the program ignores (`resolve`).
        """
        from django.db import connection

        renamed, removed = self._definition.renamed, self._definition.removed
        rows = _all()
        if any(key in renamed or key in removed for _, _, key, _ in rows):

            def migrate(stored: Any) -> None:  # Any (QUA-02): Django's manager
                old_keys = stored.filter(key__in=(*renamed, *removed))
                touched = set(old_keys.values_list("scope", "subject"))  # read before the change
                with connection.cursor() as cursor:
                    for old, new in renamed.items():
                        # Raw SQL: a value the new key has already stays; the ORM cannot.
                        cursor.execute(
                            "UPDATE OR IGNORE setting SET key = %s WHERE key = %s", [new, old]
                        )
                for scope, subject in sorted(touched):
                    raise_token(_token(scope, subject))
                stored.filter(key__in=(*renamed, *removed)).delete()

            self._change(migrate)
            for old, new in renamed.items():
                logger.info(Event.SETTINGS_MIGRATED, extra={"key": old, "renamed_to": new})
            rows = _all()
        for scope, subject, key, value in rows:
            reason = rejection(self._definition, scope, key, value) or self._subject_problem(
                scope, subject
            )
            if reason is not None:
                logger.warning(
                    Event.SETTINGS_KEY_IGNORED,
                    extra={"key": key, "scope": scope, "subject": subject, "reason": reason},
                )
        for module in misfitting_modules(self._config, self.system_values()):
            logger.warning(
                Event.SETTINGS_KEY_IGNORED,
                extra={
                    "key": f"{module}.*",
                    "scope": "system",
                    "subject": "",
                    "reason": "setting_values_misfit",
                },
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
        layers: list[Layer] = [
            (_SOURCE[s], usable_values(self._definition, s, _stored(s, who))) for s, who in wanted
        ]
        if scope == "system":
            layers.append((Source.ARGUMENT, self._arguments))
        return layers

    def _setting(self, key: str, scope: Scope) -> SettingDefinition:
        if key not in self._definition.settings and key in setting_keys(self._config.modules):
            raise SettingsError("setting_not_changeable", key=key)  # set in YAML only
        setting = self._definition.get(key)
        if scope not in setting.scopes:
            raise SettingsError("setting_not_changeable", key=key)
        return setting

    def _check_subject(self, scope: Scope, subject: str) -> None:
        reason = self._subject_problem(scope, subject)
        if reason is not None:
            raise SettingsError(reason, scope=scope, subject=subject)

    def _roles(self) -> tuple[str, ...]:
        """Every role a value of scope `role` may name: the fixed ones, then the custom ones."""
        return (*self._definition.roles, *self._custom_roles())

    def _subject_problem(self, scope: str, subject: str) -> str | None:
        if scope not in self._definition.scopes:
            return "setting_scope_unknown"
        if (scope == "system") != (subject == ""):
            return "setting_subject_invalid"
        if scope == "role" and subject not in self._roles():
            return "setting_subject_invalid"
        return None

    @staticmethod
    def _change[T](
        change: Callable[[Any], T],
        subject: tuple[Scope, str] | None = None,
        version: int | None = None,
    ) -> T:
        """One transaction that changes the stored settings and raises their version.

        Run again whole after a conflict (DAT-11): a change of another subject meanwhile only
        raised the version of the caches, so that it is no conflict with this one.

        Args:
            change: Changes the stored values, given Django's manager of them (Any, QUA-02).
            subject: The scope and subject whose values change, whose token is raised; a change
                of several subjects raises theirs itself.
            version: The token the subject's values must still have; `None` checks nothing.

        Returns:
            What `change` returns.
        """
        from app.modules.system.adapters.models import Setting

        def changed() -> T:
            if subject is not None:
                name = _token(*subject)
                now = token(name)
                if version is not None and version != now:
                    raise ChangedMeanwhileError("changed_meanwhile", version=version, current=now)
                raise_token(name)
            raise_version(SETTINGS)
            return change(Setting.objects)

        with translated():
            return retried(changed)


def _token(scope: str, subject: str) -> str:
    """The name of a subject's token in the table `version`."""
    return f"{TOKENS}{scope}/{subject}"


def _stored(scope: Scope, subject: str) -> dict[str, str]:
    """The values stored for a subject, from the process's cache of every stored value."""
    stored = cached(SETTINGS, "stored", _by_subject, _as_stored)
    return dict(stored.get(scope, {}).get(subject, {}))


def _by_subject() -> dict[str, dict[str, dict[str, str]]]:
    """Every stored value by scope, subject and key: JSON, as the process's cache keeps it."""
    stored: dict[str, dict[str, dict[str, str]]] = {}
    for scope, subject, key, value in _all():
        stored.setdefault(scope, {}).setdefault(subject, {})[key] = value
    return stored


def _as_stored(kept: Any) -> dict[str, dict[str, dict[str, str]]]:  # Any (QUA-02): JSON
    return cast("dict[str, dict[str, dict[str, str]]]", kept)


def _all() -> list[tuple[str, str, str, str]]:
    from app.modules.system.adapters.models import Setting

    with translated():
        rows = Setting.objects.values_list("scope", "subject", "key", "value")
        return [(str(s), str(who), str(k), str(v)) for s, who, k, v in rows]


def peek_system_values(database: Path) -> tuple[int, dict[str, str]]:
    """The version and the values of scope `system`, read without changing anything.

    The start reads them before the migrations, so that logging and the other settings of the
    start apply at once; a database that is missing, older or damaged gives none.

    Returns:
        The version, -1 without one, and the stored values of scope `system`.
    """
    if not database.is_file():
        return -1, {}
    try:  # Raw SQL: before Django and the migrations, also in `serve`
        with closing(reading(database.resolve())) as connection:
            version = connection.execute(
                "SELECT value FROM version WHERE name = 'settings'"
            ).fetchone()
            rows = connection.execute(
                "SELECT key, value FROM setting WHERE scope = 'system' AND subject = ''"
            )
            values = {str(key): str(value) for key, value in rows}
    except sqlite3.Error:
        return -1, {}
    return (-1 if version is None else int(version[0])), values
