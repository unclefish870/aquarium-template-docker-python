"""Settings as `set` shows and changes them (CLI-04, FMT-07, FMT-10)."""

from dataclasses import dataclass
from pathlib import Path

from app.kernel.changes import Change
from app.kernel.settings import Scope, Source


@dataclass(frozen=True, slots=True)
class SettingEntry:
    """One setting as one subject of a scope sees it.

    Attributes:
        key: The dotted key, for example `log.level`.
        value: The value in effect, in text form.
        default: The default of the settings definition.
        source: Where the value in effect comes from; a value stored in a lower scope than the
            source has no effect.
    """

    key: str
    value: str
    default: str
    source: Source


@dataclass(frozen=True, slots=True)
class SettingsView:
    """The settings a `set` call shows or changed.

    Attributes:
        entries: The settings, in the order of the definition.
        changed: Whether the call changed the stored settings; `False` for a dry run.
        version: The version of the stored settings after the call; a change through the API
            names the version it read.
        before: The changed setting as it was before the call; empty when nothing changed.
    """

    entries: tuple[SettingEntry, ...]
    changed: bool
    version: int
    before: tuple[SettingEntry, ...] = ()

    def audit_changes(self) -> tuple[Change, ...]:
        """The value in effect before and after, for the audit log (LOG-14)."""
        return tuple(
            Change(entry.key, old.value, entry.value)
            for old, entry in zip(self.before, self.entries, strict=False)
            if old.value != entry.value
        )


@dataclass(frozen=True, slots=True)
class StoredValue:
    """One value of a settings document: whom it applies to, its key and its value.

    Attributes:
        scope: `system`, `role` or `user`.
        subject: `""` for `system`, the role or the account name.
        key: The dotted key.
        value: The value in text form.
    """

    scope: Scope
    subject: str
    key: str
    value: str


@dataclass(frozen=True, slots=True)
class SkippedValue:
    """A value of an imported document that was left out, and why.

    Attributes:
        value: The value.
        reason: The message key, for example `setting_unknown` or `account_unknown`.
    """

    value: StoredValue
    reason: str


@dataclass(frozen=True, slots=True)
class ChangedValue:
    """A value of an imported document that differs from the one in effect.

    Attributes:
        value: The document's value.
        before: The value in effect for its subject now.
    """

    value: StoredValue
    before: str


@dataclass(frozen=True, slots=True)
class SettingsExport:
    """The result of `export setting`.

    Attributes:
        file: The document.
        name: Its file name in /data/exports, which administrators download it by.
        values: How many values it holds: every setting of every subject of the scopes.
        written: Whether it was written; `False` for a dry run.
        waiting: It is written on /config but waits for the data volume, which cannot be reached
            now; the worker delivers it later (the outbox).
    """

    file: Path
    name: str
    values: int
    written: bool
    waiting: bool = False


@dataclass(frozen=True, slots=True)
class PreferencesExport:
    """The result of `export preference`.

    Attributes:
        account: Whose preferences.
        values: How many values the document holds: every preference of the account.
        file: The file to download through `transfer` (purpose `export`), which removes it;
            `None` for a dry run. The terminal gets it on stdout.
        documents: What the account keeps beside its settings that the document holds, by
            kind, such as `layouts`.
    """

    account: str
    values: int
    file: str | None
    documents: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SettingsImport:
    """The result of `import setting`.

    Attributes:
        file: The document.
        values: How many of its values apply.
        changes: The values that differ from those in effect, in the document's order; what a
            dry run shows before one confirms.
        skipped: The values left out, with the reason; a kind of what accounts keep beside
            their settings that is left out has the kind as its key and no value.
        changed: Whether the stored settings changed; `False` for a dry run.
        documents: What the account keeps beside its settings that the document replaces, by
            kind, such as `layouts` (`import preference`).
    """

    file: Path
    values: int
    changes: tuple[ChangedValue, ...]
    skipped: tuple[SkippedValue, ...]
    changed: bool
    documents: tuple[str, ...] = ()

    def audit_changes(self) -> tuple[Change, ...]:
        """Every value that differs from the one in effect, once it is stored (LOG-14)."""
        if not self.changed:
            return ()
        return tuple(
            Change(subject_of(change.value), change.before, change.value.value)
            for change in self.changes
        )


def subject_of(value: StoredValue) -> str:
    """Whom a value applies to and its key, as the CLI names it: `role operate ui.language`."""
    if value.scope == "system":
        return value.key
    return f"{value.scope} {value.subject} {value.key}"
