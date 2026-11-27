"""Exported settings as JSON documents (FMT-07): `export`/`import setting` and `preference`.

A document of `export setting` holds the value in effect of every setting for every subject of
the scopes it covers, so that another installation, or another Aquarium variant, takes over how
this one works; it goes to /data/exports, for administrators. A document of `export preference`
holds the preferences of one account, which that account downloads and imports again elsewhere;
it is never kept. Beside the values it holds what the account keeps of each kind a module or
block registers (`AccountDocuments`), such as the layouts of its dashboards; an import replaces
those, and leaves out a kind this program does not keep. Values from the environment count as
well; secrets are never settings and never in a document. Inside the program the definition stays
XML and the values stay in the database; only the documents are JSON (settings_document.py).
"""

import dataclasses
import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path, PurePath
from typing import BinaryIO

from app.kernel.errors import ConfigError, DomainError, InvocationError, NotAllowedError
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.kernel.requester import Requester
from app.kernel.settings import Scope
from app.modules.system.application.ports.settings_transfer import (
    AccountDocuments,
    DocumentText,
    PreferenceFiles,
    SettingsDocuments,
    SettingsTransfer,
)
from app.modules.system.domain.setting import (
    ChangedValue,
    PreferencesExport,
    SettingsExport,
    SettingsImport,
    SkippedValue,
    StoredValue,
)
from app.modules.system.domain.settings_document import (
    MAX_BYTES,
    decode,
    documents_of,
    encode,
    invalid,
)

logger = logging.getLogger(__name__)

_STAMP = "%Y-%m-%dT%H-%M-%SZ"
# A name of the standard input's document; never one of an upload, which has no slash.
_STDIN = "stdin.json"

type Kinds = dict[str, object]
"""What one account keeps beside its settings, by kind, as a document holds it."""


class ExportSettings:
    """`export setting [--scope <scope>] [--name <file>]`: a document in /data/exports.

    Args:
        settings: The stored settings.
        documents: The documents in /data/exports.
        text: Writes a document as JSON.
        program: Name and version, recorded in every document.
        now: The current time, in UTC.
    """

    def __init__(
        self,
        settings: SettingsTransfer,
        documents: SettingsDocuments,
        text: DocumentText,
        program: ProgramInfo,
        now: Callable[[], datetime],
    ) -> None:
        self._settings = settings
        self._documents = documents
        self._text = text
        self._program = program
        self._now = now

    def __call__(
        self, *, scope: str | None = None, name: str | None = None, dry_run: bool = False
    ) -> SettingsExport:
        """Writes the values in effect of the scope, or of every scope, as a new document.

        Raises:
            InvocationError: The name is no plain file name ending in `.json`.
            FileExistsAlreadyError: A document of the given name exists.
            AdapterError: It cannot be written.
        """
        # Without a name: the time, and a number when an export of the same second is there.
        name = name or _free(
            f"settings-{self._now().strftime(_STAMP)}.json", self._documents.exists
        )
        path = self._documents.path(name)
        known = self._settings.scopes()
        scopes: tuple[Scope, ...] = tuple(s for s in known if scope is None or s == scope)
        values = tuple(
            value
            for each in scopes
            for subject in self._settings.subjects(each)
            for value in self._settings.effective(each, subject)
        )
        if dry_run:
            return SettingsExport(path, name, len(values), written=False)
        content = self._text.dumps(_document(self._settings, values, self._program, self._now))
        delivered = self._documents.write(name, content)
        logger.info(Event.SETTINGS_EXPORTED, extra={"file": str(path), "values": len(values)})
        return SettingsExport(path, name, len(values), written=True, waiting=not delivered)

    def copy(self, report: SettingsExport, target: BinaryIO) -> None:
        """Copies a written document to `target`; it stays in /data/exports (an agent's way, MCP).

        A document that waits for the data volume, or a dry run, copies nothing.
        """
        if report.written and not report.waiting:
            target.write(self._documents.read(report.name))
            target.flush()


class ImportSettings:
    """`import setting <file>`: stores the values of a document in /data/exports, after a dry run.

    Args:
        settings: The stored settings.
        documents: The documents in /data/exports.
        text: Reads a document's JSON.
    """

    def __init__(
        self, settings: SettingsTransfer, documents: SettingsDocuments, text: DocumentText
    ) -> None:
        self._settings = settings
        self._documents = documents
        self._text = text

    def __call__(self, name: str, *, requester: Requester, dry_run: bool = False) -> SettingsImport:
        """Checks every value and stores those that may be stored, in one change.

        Values for an unknown setting, scope, role or account, that the definition refuses, or
        that do not fit together with the other values of their module, are left out and named;
        they never stop the others. An AI agent (MCP) leaves the settings kept for people as they
        are (`change="person"`, MCP-02).

        Raises:
            InvocationError: The name is no plain file name ending in `.json`.
            NotFoundError: There is no such document.
            ConfigError: It is no valid settings document.
        """
        path = self._documents.path(name)
        values, documents = _read(self._text, self._documents.read(name), str(path))
        kept = self._settings.for_people() if requester.agent else frozenset()
        refused = tuple(SkippedValue(v, "setting_not_for_agents") for v in values if v.key in kept)
        # What accounts keep beside their settings comes in with `import preference` only.
        refused += tuple(
            _skipped(account, kind, "document_only_preference")
            for account, kinds in documents.items()
            for kind in kinds
        )
        taken = tuple(v for v in values if v.key not in kept)
        return _imported(self._settings, taken, refused, path, dry_run=dry_run)

    def adopt(self, name: str, content: bytes) -> str:
        """Takes an uploaded document into /data/exports (module `transfer`, purpose `setting`).

        Args:
            name: The file name the browser sent.
            content: The file.

        Returns:
            The name it is stored under: the one sent, or with `-2`, `-3` … when that is taken.

        Raises:
            InvocationError: The name is no plain file name ending in `.json`.
            ConfigError: It is no valid settings document; nothing is stored.
        """
        name = _json_name(name)
        self._documents.path(name)
        _read(self._text, content, name)
        stored = _free(name, self._documents.exists)
        self._documents.write(stored, content)
        logger.info(Event.SETTINGS_RECEIVED, extra={"file": stored})
        return stored


class ExportPreferences:
    """`export preference [--user <account>]`: the preferences of one account, to download.

    The file waits on /config for the account that asks, which downloads it through `transfer`
    (purpose `export`) and so removes it; the terminal writes it to stdout.

    Args:
        settings: The stored settings.
        files: Where the file waits.
        text: Writes a document as JSON.
        program: Name and version, recorded in every document.
        now: The current time, in UTC.
        documents: What accounts keep beside their settings, each kind the program has.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - what an export is made of
        self,
        settings: SettingsTransfer,
        files: PreferenceFiles,
        text: DocumentText,
        program: ProgramInfo,
        now: Callable[[], datetime],
        documents: Sequence[AccountDocuments] = (),
    ) -> None:
        self._settings = settings
        self._files = files
        self._text = text
        self._program = program
        self._now = now
        self._documents = documents

    def __call__(
        self, *, user: str | None = None, requester: Requester, dry_run: bool = False
    ) -> PreferencesExport:
        """Writes the preferences in effect for the account.

        Raises:
            InvocationError: The terminal names no account.
            NotAllowedError: An account that is no administrator names another one.
            NotFoundError: The account does not exist.
        """
        account = _account(user, requester)
        owned = self._settings.owned()
        values = tuple(v for v in self._settings.effective("user", account) if v.key in owned)
        kinds: Kinds = {}
        for documents in self._documents:
            found = documents.exported(account)
            if found is not None:
                kinds[documents.section] = found
        if dry_run:
            return PreferencesExport(account, len(values), None, tuple(kinds))
        whole = {account: kinds} if kinds else None
        content = self._text.dumps(
            _document(self._settings, values, self._program, self._now, whole)
        )
        moment = self._now().strftime(_STAMP)
        number = 1
        while True:
            suffix = f"-{number}" if number > 1 else ""
            name = f"{self._program.name}-preferences-{moment}{suffix}.json"
            try:
                with self._files.writing(requester.account, name) as file:
                    file.write(content)
                break
            except FileExistsError:
                number += 1
        logger.info(
            Event.PREFERENCES_EXPORTED,
            extra={"user": account, "values": len(values), "file": name},
        )
        return PreferencesExport(account, len(values), name, tuple(kinds))

    def hand_over(
        self, report: PreferencesExport, target: BinaryIO, owner: str | None = None
    ) -> None:
        """Copies an exported file to `target`, then removes it (the CLI's way, and MCP's).

        Args:
            report: The export's report, which names the file.
            target: Where the file goes.
            owner: The account that exported it; `None` for the terminal.
        """
        if report.file is None:
            return
        with self._files.take(owner, report.file) as source:
            target.write(source.read())
            target.flush()


class ImportPreferences:
    """`import preference <file> [--user <account>]`: the preferences of a document, after a look.

    The document is one that `export preference` wrote, here or in another installation, which
    the account uploaded (module `transfer`, purpose `preference`); the terminal gives it on the
    standard input (`import preference - --user <account>`). Its values apply to the account,
    whatever account the document names; only preferences, values every account changes for
    itself, are taken. The file is removed once its values are stored.

    What the account keeps beside its settings is replaced by the document's, kind by kind; a
    kind this program does not keep, or that it cannot keep, is left out and named.

    Args:
        settings: The stored settings.
        files: Where the uploaded documents wait.
        text: Reads a document's JSON.
        documents: What accounts keep beside their settings, each kind the program has.
    """

    def __init__(
        self,
        settings: SettingsTransfer,
        files: PreferenceFiles,
        text: DocumentText,
        documents: Sequence[AccountDocuments] = (),
    ) -> None:
        self._settings = settings
        self._files = files
        self._text = text
        self._documents = documents

    def __call__(
        self, name: str, *, user: str | None = None, requester: Requester, dry_run: bool = False
    ) -> SettingsImport:
        """Checks every value and stores those that may be stored, in one change.

        Raises:
            InvocationError: The terminal names no account.
            NotAllowedError: An account that is no administrator names another one.
            NotFoundError: There is no such file of the account that asks, or no such account.
            ConfigError: It is no document of the preferences of one account.
        """
        account = _account(user, requester)
        owner = requester.account
        if dry_run:
            with self._files.reading(owner, name) as file:
                content = file.read(MAX_BYTES + 1)
            return self._imported(content, name, account, dry_run=True)
        with self._files.take(owner, name) as file:
            content = file.read(MAX_BYTES + 1)
            return self._imported(content, name, account, dry_run=False)

    def receive(self, stream: BinaryIO, owner: str | None = None, name: str = _STDIN) -> str:
        """Takes a document into the files of its owner; the terminal's from its standard input.

        Args:
            stream: The document.
            owner: The account that uploaded it; `None` for the terminal.
            name: The file name the browser sent.

        Returns:
            The name it waits under.

        Raises:
            ConfigError: It is no document of the preferences of one account; nothing is kept.
        """
        content = stream.read(MAX_BYTES + 1)
        _one_account(*_read(self._text, content, name), name)
        base = _json_name(PurePath(name).name)
        if base.startswith("."):
            base = _STDIN
        number = 1
        while True:
            stem, _, suffix = base.rpartition(".")
            stored = base if number == 1 else f"{stem}-{number}.{suffix}"
            try:
                with self._files.writing(owner, stored) as file:
                    file.write(content)
                return stored
            except FileExistsError:
                number += 1

    def _imported(
        self, content: bytes, name: str, account: str, *, dry_run: bool
    ) -> SettingsImport:
        values, kinds = _one_account(*_read(self._text, content, name), name)
        owned = self._settings.owned()
        mine = tuple(StoredValue("user", account, v.key, v.value) for v in values)
        foreign = tuple(
            SkippedValue(v, "setting_not_changeable") for v in mine if v.key not in owned
        )
        taken = tuple(v for v in mine if v.key in owned)
        keepers = {documents.section: documents for documents in self._documents}
        replacing: list[tuple[AccountDocuments, object]] = []
        for kind, given in kinds.items():
            keeper = keepers.get(kind)
            if keeper is None:
                foreign += (_skipped(account, kind, "document_unknown"),)
                continue
            try:
                keeper.check(given)
            except DomainError as error:
                foreign += (_skipped(account, kind, error.message_key),)
                continue
            replacing.append((keeper, given))
        report = _imported(self._settings, taken, foreign, Path(name), dry_run=dry_run)
        names = tuple(keeper.section for keeper, _ in replacing)
        if dry_run:
            return dataclasses.replace(report, documents=names)
        replaced = [keeper.replace(account, given) for keeper, given in replacing]
        return dataclasses.replace(report, documents=names, changed=report.changed or any(replaced))


def _imported(
    settings: SettingsTransfer,
    values: Sequence[StoredValue],
    refused: Sequence[SkippedValue],
    path: Path,
    *,
    dry_run: bool,
) -> SettingsImport:
    """Checks the values and stores those that may be stored, unless it is a dry run."""
    accepted, skipped = settings.check(values)
    skipped = (*refused, *skipped)
    changes = _changes(settings, accepted)
    if dry_run:
        return SettingsImport(path, len(accepted), changes, skipped, changed=False)
    changed = settings.load(accepted)
    logger.info(
        Event.SETTINGS_IMPORTED,
        extra={"file": str(path), "values": len(accepted), "skipped": len(skipped)},
    )
    return SettingsImport(path, len(accepted), changes, skipped, changed=changed > 0)


def _changes(settings: SettingsTransfer, values: Sequence[StoredValue]) -> tuple[ChangedValue, ...]:
    """The values that differ from those in effect for their subject."""
    now: dict[tuple[str, str, str], str] = {}
    for scope, subject in dict.fromkeys((v.scope, v.subject) for v in values):
        for current in settings.effective(scope, subject):
            now[scope, subject, current.key] = current.value
    return tuple(
        ChangedValue(value, now.get((value.scope, value.subject, value.key), ""))
        for value in values
        if now.get((value.scope, value.subject, value.key)) != value.value
    )


def _document(
    settings: SettingsTransfer,
    values: Sequence[StoredValue],
    program: ProgramInfo,
    now: Callable[[], datetime],
    documents: Mapping[str, Kinds] | None = None,
) -> dict[str, object]:
    program_of = (program.name, program.version)
    return encode(values, settings.typed, program_of, now(), documents)


def _read(
    text: DocumentText, content: bytes, file: str
) -> tuple[tuple[StoredValue, ...], dict[str, Kinds]]:
    """The values of a document's content, and what accounts keep beside them by account.

    Raises:
        ConfigError: It is too large, no UTF-8 JSON, or no settings document.
    """
    if len(content) > MAX_BYTES:
        raise invalid(file, f"larger than {MAX_BYTES} bytes")
    try:
        document = text.loads(content)
    except ValueError as error:
        raise invalid(file, f"no JSON: {error}") from error
    return decode(document, file), documents_of(document, file)


def _account(user: str | None, requester: Requester) -> str:
    """The account whose preferences are meant: the one named, or the one that asks.

    Raises:
        InvocationError: The terminal names none.
        NotAllowedError: An account that is no administrator names another one.
    """
    if user is None:
        if requester.account is None:
            raise InvocationError("preference_needs_user")
        return requester.account
    if not requester.admin and user != requester.account:
        raise NotAllowedError("not_allowed")
    return user


def _one_account(
    values: tuple[StoredValue, ...], documents: Mapping[str, Kinds], name: str
) -> tuple[tuple[StoredValue, ...], Kinds]:
    """The values of a document that holds the preferences of exactly one account, and its kinds.

    Raises:
        ConfigError: It holds values of the program or a role, or of more or fewer accounts.
    """
    accounts = {v.subject for v in values}
    if any(v.scope != "user" for v in values) or len(accounts) != 1 or set(documents) - accounts:
        raise ConfigError(
            "config_invalid", file=name, detail="no preferences of exactly one account"
        )
    return values, next((kinds for kinds in documents.values()), {})


def _skipped(account: str, kind: str, reason: str) -> SkippedValue:
    """A kind of what an account keeps beside its settings, left out: the kind as its key."""
    return SkippedValue(StoredValue("user", account, kind, ""), reason)


def _free(name: str, exists: Callable[[str], bool]) -> str:
    """The name, or the first of `<stem>-2.json`, `<stem>-3.json` … that is not taken."""
    stem = name.removesuffix(".json")
    number = 1
    candidate = name
    while exists(candidate):
        number += 1
        candidate = f"{stem}-{number}.json"
    return candidate


def _json_name(name: str) -> str:
    """A file name with its ending `.json` in lower case, as a browser may send `.JSON`."""
    if name.lower().endswith(".json"):
        return f"{name[:-5]}.json"
    return name
