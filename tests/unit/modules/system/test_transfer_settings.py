"""Exported settings as JSON documents (FMT-07): `export`/`import setting` and `preference`."""

import dataclasses
import functools
import io
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.bootstrap import MODULE_SETTINGS
from app.entrypoints.cli.render import render_export
from app.kernel.errors import (
    ConfigError,
    DomainError,
    InvocationError,
    NotAllowedError,
    NotFoundError,
    SettingsError,
)
from app.kernel.files import FileExistsAlreadyError
from app.kernel.program import ProgramInfo
from app.kernel.requester import TERMINAL, Requester
from app.kernel.settings import Source
from app.modules.system import (
    ExportPreferences,
    ExportSettings,
    ImportPreferences,
    ImportSettings,
    StoredValue,
)
from app.modules.system.adapters.django_settings import DjangoSettingsRepository
from app.modules.system.adapters.json_settings_documents import JsonSettingsDocuments, JsonText
from app.modules.system.domain.settings_document import MAX_BYTES, decode, encode
from app.modules.transfer.adapters.config_exports import FOLDER, ConfigExports
from app.platform.config import AppConfig, load_app_config
from app.platform.config_files import ConfigFiles
from app.platform.gateways.file_gateway import LocalArea
from app.platform.i18n import Translator, load_texts
from app.platform.outbox import Outbox
from app.platform.settings_definition import SettingDefinition
from conftest import shipped_config, shipped_definition
from databases import core_database, on_its_database

ROOT = Path(__file__).resolve().parents[4]
NOW = datetime(2026, 11, 2, 12, 30, tzinfo=UTC)
PROGRAM = ProgramInfo("myprog", "1.4.0", "3.14.8", "x86_64")
ANNA = Requester("anna", "operate", frozenset())
ADA = Requester("ada", "admin")


class KeptNotes:
    """What accounts keep beside their settings, of the kind `notes`: an object per account."""

    section = "notes"

    def __init__(self) -> None:
        self.kept: dict[str, dict[str, object]] = {}

    def exported(self, account: str) -> dict[str, object] | None:
        return self.kept.get(account)

    def check(self, given: object) -> None:
        if not isinstance(given, dict):
            raise DomainError("notes_invalid")

    def replace(self, account: str, given: object) -> bool:
        self.check(given)
        changed = self.kept.get(account) != given
        self.kept[account] = dict(given)  # type: ignore[call-overload]  # the fake takes what the port takes
        return changed

    def forget(self, account: str) -> None:
        self.kept.pop(account, None)


class Installation:
    """One installation: its core database, its accounts, its exports folder and its downloads."""

    def __init__(
        self,
        folder: Path,
        roles: dict[str, str],
        environ: dict[str, str],
        config: AppConfig | None = None,
    ) -> None:
        folder.mkdir()
        self.database = core_database(folder / "core.sqlite", folder)
        self.roles = roles
        repository = DjangoSettingsRepository(
            config or shipped_config(),
            environ,
            {"ui.theme": "light"},  # per-call override: must not end up in exports
            role_of=self._role,
            accounts=lambda: tuple(self.roles),
        )
        self.settings = on_its_database(repository, self.database.path)
        self.exports = folder / "exports"
        self.exports.mkdir()
        (folder / "config").mkdir()
        area = LocalArea("data", folder, own=True, writable=True).below("exports")
        outbox = Outbox(ConfigFiles(folder / "config"), "exports", area, keep_sent=0)
        self.documents = JsonSettingsDocuments(outbox, self.exports)
        self.export = ExportSettings(
            self.settings, self.documents, JsonText(), PROGRAM, lambda: NOW
        )
        self.importer = ImportSettings(self.settings, self.documents, JsonText())
        self.import_ = functools.partial(self.importer, requester=TERMINAL)
        self.files = ConfigExports(ConfigFiles(folder / "config").below(FOLDER))
        self.notes = KeptNotes()
        self.export_own = ExportPreferences(
            self.settings, self.files, JsonText(), PROGRAM, lambda: NOW, (self.notes,)
        )
        self.import_own = ImportPreferences(self.settings, self.files, JsonText(), (self.notes,))

    def values(self, name: str) -> tuple[StoredValue, ...]:
        """The values of a document in /data/exports."""
        return decode(JsonText.loads(self.documents.read(name)), name)

    def document(self, name: str) -> dict[str, object]:
        """A document in /data/exports, as JSON."""
        loaded: dict[str, object] = json.loads((self.exports / name).read_text(encoding="utf-8"))
        return loaded

    def _role(self, name: str) -> str:
        if name not in self.roles:
            raise NotFoundError("account_unknown", user=name)
        return self.roles[name]


@pytest.fixture
def source(tmp_path: Path) -> Installation:
    here = Installation(
        tmp_path / "here", {"anna": "operate", "ada": "admin"}, {"LOG_LEVEL": "error"}
    )
    here.settings.store("log.files", "true")
    here.settings.store("ui.theme", "dark", scope="role", subject="operate")
    here.settings.store("ui.theme", "light", scope="user", subject="ada")
    return here


def test_an_export_holds_every_value_in_effect_of_every_subject(source: Installation) -> None:
    report = source.export()
    assert report.file == source.exports / "settings-2026-11-02T12-30-00Z.json"
    assert report.name == report.file.name
    document = source.document(report.name)
    assert document["format"] == "aquarium-settings"
    assert document["version"] == 1
    assert document["program"] == {"name": "myprog", "version": "1.4.0"}
    assert document["created"] == "2026-11-02T12:30:00+00:00"
    values = source.values(report.name)
    assert report.values == len(values)
    found = {(v.scope, v.subject, v.key): v.value for v in values}
    assert found["system", "", "log.files"] == "true"
    assert found["system", "", "log.level"] == "error"  # the environment counts
    assert found["system", "", "ui.theme"] == "system"  # per-call override does not count
    assert found["role", "operate", "ui.theme"] == "dark"
    assert found["user", "anna", "ui.theme"] == "dark"  # from its role
    assert found["user", "ada", "ui.theme"] == "light"
    assert {s for s, _, _ in found} == {"system", "role", "user"}


def test_values_are_json_values_of_their_type(source: Installation) -> None:
    source.settings.store("example.extensions", "jpg,png")  # aquarium:block example
    source.settings.store("transfer.max_upload_gb", "20")
    document = source.document(source.export(scope="system").name)
    system = document["system"]
    assert isinstance(system, dict)
    assert system["log.files"] is True
    assert system["transfer.max_upload_gb"] == 20
    assert system["example.extensions"] == ["jpg", "png"]  # aquarium:block example
    assert system["log.level"] == "error"
    assert set(document) == {"format", "version", "program", "created", "system"}


def test_an_export_of_one_scope_and_a_dry_run(source: Installation) -> None:
    preview = source.export(scope="role", dry_run=True)
    assert not preview.written
    assert list(source.exports.iterdir()) == []
    report = source.export(scope="role", name="roles.json")
    assert {v.scope for v in source.values("roles.json")} == {"role"}
    assert report.values == 6  # three fixed roles, two settings each


def test_an_export_while_the_data_volume_is_away_says_that_it_waits(source: Installation) -> None:
    source.exports.chmod(0o500)  # mounted, but the share refuses writes
    try:
        report = source.export(name="later.json")
        size, _, read = source.documents.download("later.json")  # from /config meanwhile
        with read(0, None) as file:
            assert len(file.read()) == size
    finally:
        source.exports.chmod(0o700)
    assert (report.written, report.waiting) == (True, True)
    assert not (source.exports / "later.json").exists()
    lines = render_export(
        report, Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
    )
    assert lines[1].startswith("The document waits on /config")
    assert not source.export(name="now.json").waiting  # /data is back


@pytest.mark.parametrize("moment", ["before the look", "before the reading"])
def test_a_document_delivered_during_its_download_is_sent_all_the_same(
    source: Installation, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    """No local copy stays, so it is on /data from one moment to the next."""
    source.exports.chmod(0o500)
    try:
        source.export(name="later.json")
    finally:
        source.exports.chmod(0o700)
    looked = Outbox.found

    def delivered_meanwhile(self: Outbox, name: str) -> tuple[Path, os.stat_result] | None:
        assert self.deliver(name)
        return looked(self, name)

    if moment == "before the look":
        monkeypatch.setattr(Outbox, "found", delivered_meanwhile)
    size, _, read = source.documents.download("later.json")
    source.documents._outbox.deliver_waiting()
    with read(0, None) as file:
        assert len(file.read()) == size


def test_an_import_brings_the_same_values_into_effect_storing_only_differences(
    source: Installation, tmp_path: Path
) -> None:
    name = source.export().name
    target = Installation(tmp_path / "there", {"anna": "operate", "ada": "admin"}, {})
    (target.exports / name).write_bytes((source.exports / name).read_bytes())
    preview = target.import_(name, dry_run=True)
    assert (preview.changed, preview.skipped) == (False, ())
    assert target.settings.version() == 0
    changes = {
        (c.value.scope, c.value.subject, c.value.key): (c.before, c.value.value)
        for c in preview.changes
    }
    assert changes["system", "", "log.level"] == ("info", "error")
    assert changes["role", "operate", "ui.theme"] == ("system", "dark")
    assert changes["user", "ada", "ui.theme"] == ("system", "light")
    assert ("system", "", "ui.language") not in changes  # the same here
    assert preview.audit_changes() == ()  # a dry run changes nothing
    report = target.import_(name)
    assert report.changed
    audited = {c.subject: (c.before, c.after) for c in report.audit_changes()}
    assert audited["log.level"] == ("info", "error")
    assert audited["role operate ui.theme"] == ("system", "dark")
    assert audited["user ada ui.theme"] == ("system", "light")
    assert target.import_(name, dry_run=True).changes == ()
    assert target.settings.describe("log.level").value == "error"  # baked in, as decided
    assert target.settings.describe("ui.theme", "user", "anna").source is Source.ROLE
    assert target.settings.describe("ui.theme", "user", "ada").source is Source.USER
    rows = target.database.count("setting")
    assert rows == 4  # log.files, log.level, the role's theme, ada's theme
    assert not target.import_(name).changed  # again: nothing to change


def test_every_setting_of_a_module_goes_out_and_comes_back(
    source: Installation, tmp_path: Path
) -> None:
    """A module's own settings travel without code of the module; after prune they are gone.

    The settings of every registered module, `<module>.<name>`, are in the document; a module
    pruned takes its settings out of the definition, and so out of every document.
    """
    config = shipped_config()
    module = {
        key
        for key, setting in config.definition.settings.items()
        if setting.scopes and key.split(".", 1)[0] in config.modules
    }
    name = source.export().name
    found = {(v.scope, v.key) for v in source.values(name)}
    for key in module:
        for scope in config.definition.get(key).scopes:
            assert (scope, key) in found
    target = Installation(tmp_path / "there", {"anna": "operate", "ada": "admin"}, {})
    (target.exports / name).write_bytes((source.exports / name).read_bytes())
    assert {s.value.key for s in target.import_(name).skipped}.isdisjoint(module)
    # aquarium:begin block example
    assert {"example.skip_hidden", "example.extensions"} <= module
    # aquarium:end block example


def test_values_that_do_not_fit_are_left_out_and_the_others_apply(
    source: Installation, tmp_path: Path
) -> None:
    name = source.export().name
    target = Installation(tmp_path / "there", {"anna": "operate"}, {})  # no ada here
    (target.exports / name).write_bytes((source.exports / name).read_bytes())
    report = target.import_(name)
    assert {(s.value.subject, s.reason) for s in report.skipped} == {("ada", "account_unknown")}
    assert target.settings.describe("ui.theme", "user", "anna").value == "dark"
    accepted, skipped = target.settings.check(
        [
            StoredValue("system", "", "log.color", "red"),
            StoredValue("system", "", "log.level", "loud"),
            StoredValue("role", "guest", "ui.theme", "dark"),
            StoredValue("user", "anna", "log.level", "debug"),
        ]
    )
    assert accepted == ()
    assert [s.reason for s in skipped] == [
        "setting_unknown",
        "setting_invalid",
        "setting_subject_invalid",
        "setting_not_changeable",
    ]


@dataclass(frozen=True, slots=True)
class LimitSettings:
    """A module's settings with a check of the two together."""

    low: float
    high: float

    def check(self) -> None:
        if self.low > self.high:
            raise SettingsError("limit_low_above_high", low=self.low, high=self.high)


def _with_limits(folder: Path) -> AppConfig:
    """The shipped configuration with a module `limit` whose `check` wants low <= high."""
    shipped = shipped_definition()
    number = {
        key: SettingDefinition(
            key, "limit", "float", default, ("system",), "admin", key, key, "number", False
        )
        for key, default in (("limit.low", "1"), ("limit.high", "5"))
    }
    definition = dataclasses.replace(shipped, settings={**shipped.settings, **number})
    folder.mkdir()
    path = folder / "app_config.yaml"
    path.write_text((ROOT / "config" / "backend" / "app_config.yaml").read_text(), "utf-8")
    modules = {**MODULE_SETTINGS, "limit": LimitSettings}
    return load_app_config(path, definition, modules)


def test_values_of_a_module_that_do_not_fit_together_are_left_out_together(
    tmp_path: Path,
) -> None:
    """A module's `check` decides on the values in effect after the import, as `set` asks it."""
    here = Installation(tmp_path / "here", {}, {}, _with_limits(tmp_path / "config"))

    def document(system: dict[str, object]) -> str:
        name = f"d{here.settings.version()}.json"
        content = {"format": "aquarium-settings", "version": 1, "system": system}
        (here.exports / name).write_text(json.dumps(content), encoding="utf-8")
        return name

    misfit = here.import_(document({"limit.low": 6, "log.level": "debug"}))
    assert [(s.value.key, s.reason) for s in misfit.skipped] == [
        ("limit.low", "limit_low_above_high")
    ]
    assert here.settings.describe("log.level").value == "debug"
    assert here.settings.describe("limit.low").value == "1"
    fitting = here.import_(document({"limit.low": 6, "limit.high": 9}))
    assert fitting.skipped == ()
    assert here.settings.describe("limit.low").value == "6"


def test_texts_in_the_form_set_takes_count_as_values(source: Installation) -> None:
    content = json.dumps(
        {
            "format": "aquarium-settings",
            "version": 1,
            "system": {"log.files": "true", "transfer.max_upload_gb": "12", "log.level": 7},
        }
    ).encode()
    (source.exports / "hand.json").write_bytes(content)
    report = source.import_("hand.json")
    assert [(s.value.key, s.reason) for s in report.skipped] == [("log.level", "setting_invalid")]
    assert source.settings.describe("transfer.max_upload_gb").value == "12"


def test_an_imported_value_is_stored_in_the_form_set_stores(source: Installation) -> None:
    content = json.dumps(
        {"format": "aquarium-settings", "version": 1, "system": {"transfer.max_upload_gb": "010"}}
    ).encode()
    (source.exports / "padded.json").write_bytes(content)
    source.import_("padded.json")
    entry = source.settings.describe("transfer.max_upload_gb")
    assert (entry.value, entry.source) == ("10", Source.DEFAULT)  # the default: nothing stored
    (source.exports / "eleven.json").write_bytes(content.replace(b'"010"', b'"011"'))
    source.import_("eleven.json")
    assert source.settings.describe("transfer.max_upload_gb").value == "11"


@pytest.mark.parametrize("name", ["../settings.json", "sub/x.json", "settings.xml", ".x.json"])
def test_only_file_names_in_the_exports_folder_are_accepted(
    source: Installation, name: str
) -> None:
    with pytest.raises(InvocationError):
        source.export(name=name)
    with pytest.raises(InvocationError):
        source.import_(name)
    with pytest.raises(NotFoundError):
        source.documents.download(name)


def test_an_existing_document_is_never_replaced(source: Installation) -> None:
    source.export(name="nas.json")
    with pytest.raises(FileExistsAlreadyError) as raised:  # the input's fault: 422, not 502
        source.export(name="nas.json")
    assert raised.value.message_key == "settings_document_exists"


def test_exports_of_the_same_second_get_free_names(source: Installation) -> None:
    first, second = source.export(), source.export()
    assert second.name == first.name.removesuffix(".json") + "-2.json"


def test_an_uploaded_document_is_kept_under_a_free_name(source: Installation) -> None:
    content = (source.exports / source.export(name="nas.json").name).read_bytes()
    assert source.importer.adopt("nas.json", content) == "nas-2.json"
    assert source.importer.adopt("nas.JSON", content) == "nas-3.json"
    assert (source.exports / "nas-3.json").read_bytes() == content
    with pytest.raises(ConfigError):
        source.importer.adopt("bad.json", b"{}")
    assert not (source.exports / "bad.json").exists()


@pytest.mark.parametrize(
    "content",
    [
        b"{",
        b"[]",
        b'{"format": "aquarium-settings"}',
        b'{"format": "other", "version": 1}',
        b'{"format": "aquarium-settings", "version": 2}',
        b'{"format": "aquarium-settings", "version": 1, "extra": {}}',
        b'{"format": "aquarium-settings", "version": 1, "documents": []}',
        b'{"format": "aquarium-settings", "version": 1, "documents": {"anna": 1}}',
        b'{"format": "aquarium-settings", "version": 1, "system": []}',
        b'{"format": "aquarium-settings", "version": 1, "roles": {"user": 1}}',
        b'{"format": "aquarium-settings", "version": 1, "system": {"ui.theme": null}}',
        b'{"format": "aquarium-settings", "version": 1, "system": {"ui.theme": {"a": 1}}}',
        b'{"format": "aquarium-settings", "version": 1, "system": {"x.y": ["a,b"]}}',
        b"\xff\xfe",
        b" " * (MAX_BYTES + 1),
    ],
)
def test_a_document_of_another_form_is_refused(source: Installation, content: bytes) -> None:
    (source.exports / "bad.json").write_bytes(content)
    with pytest.raises(ConfigError):
        source.import_("bad.json")
    assert source.settings.version() == 3  # the three values of the fixture, nothing more


# aquarium:begin block external-access
def test_an_agent_leaves_the_settings_kept_for_people_as_they_are(
    source: Installation, tmp_path: Path
) -> None:
    """`import setting` through MCP (MCP-02): a value of `change="person"` is skipped and named."""
    source.settings.store("mcp.schedule_changes", "true")
    name = source.export().name
    target = Installation(tmp_path / "there", {"anna": "operate"}, {})
    (target.exports / name).write_bytes((source.exports / name).read_bytes())
    agent = Requester(None, "admin", agent=True)
    report = target.importer(name, requester=agent)
    skipped = {(s.value.key, s.reason) for s in report.skipped if s.reason != "account_unknown"}
    kept = (
        "web.trusted_proxies",
        "mcp.schedule_changes",
        "mcp.client_ids",
        "mcp.open_registration",
    )
    assert skipped == {(key, "setting_not_for_agents") for key in kept}
    assert target.settings.describe("mcp.schedule_changes").value == "false"
    assert target.import_(name).changed  # the terminal takes it
    assert target.settings.describe("mcp.schedule_changes").value == "true"


# aquarium:end block external-access
def test_a_missing_document_is_named(source: Installation) -> None:
    with pytest.raises(NotFoundError):
        source.import_("gone.json")
    with pytest.raises(NotFoundError):
        source.documents.download("gone.json")


def test_lists_and_numbers_come_back_as_text_the_definition_reads() -> None:
    document = encode(
        [
            StoredValue("system", "", "a.b", "x,y"),
            StoredValue("system", "", "a.c", "1.5"),
            StoredValue("user", "anna", "a.d", "true"),
        ],
        lambda key, _text: {"a.b": ("x", "y"), "a.c": 1.5, "a.d": True}[key],
        ("p", "1"),
        NOW,
    )
    assert document["system"] == {"a.b": ["x", "y"], "a.c": 1.5}
    assert decode(JsonText.loads(JsonText.dumps(document)), "x.json") == (
        StoredValue("system", "", "a.b", "x,y"),
        StoredValue("system", "", "a.c", "1.5"),
        StoredValue("user", "anna", "a.d", "true"),
    )
    small = {"format": "aquarium-settings", "version": 1, "system": {"n": 1e-7}}
    assert decode(small, "x")[0].value == "0.0000001"


def test_an_account_exports_its_own_preferences_to_download(source: Installation) -> None:
    preview = source.export_own(requester=ANNA, dry_run=True)
    assert (preview.account, preview.file) == ("anna", None)
    report = source.export_own(requester=ANNA)
    assert report.file == "myprog-preferences-2026-11-02T12-30-00Z.json"
    assert report.values == preview.values == len(source.settings.owned())
    with source.files.reading("anna", report.file) as file:
        document = json.loads(file.read())
    assert set(document) == {"format", "version", "program", "created", "users"}
    assert document["users"]["anna"]["ui.theme"] == "dark"
    assert document["users"]["anna"]["ui.language"] == "en"
    assert not list(source.exports.iterdir())  # never on /data
    with pytest.raises(NotFoundError):  # no one else fetches it
        source.files.download("ada", report.file)
    second = source.export_own(requester=ANNA)
    assert second.file == "myprog-preferences-2026-11-02T12-30-00Z-2.json"


def test_only_administrators_export_the_preferences_of_another_account(
    source: Installation,
) -> None:
    with pytest.raises(NotAllowedError):
        source.export_own(user="ada", requester=ANNA)
    assert source.export_own(user="anna", requester=ADA).account == "anna"
    with pytest.raises(InvocationError):
        source.export_own(requester=TERMINAL)
    report = source.export_own(user="anna", requester=TERMINAL)
    target = io.BytesIO()
    source.export_own.hand_over(report, target)
    assert json.loads(target.getvalue())["users"]["anna"]["ui.theme"] == "dark"
    with pytest.raises(NotFoundError), source.files.reading(None, str(report.file)):
        pass  # handed over: gone


def test_preferences_come_back_for_the_account_whatever_name_the_document_gives(
    source: Installation, tmp_path: Path
) -> None:
    report = source.export_own(requester=ANNA)
    with source.files.take("anna", str(report.file)) as file:
        content = file.read()
    target = Installation(tmp_path / "there", {"bea": "operate"}, {})
    name = target.import_own.receive(io.BytesIO(content), "bea", "Anna.JSON")
    assert name == "Anna.json"
    preview = target.import_own(
        name, requester=Requester("bea", "operate", frozenset()), dry_run=True
    )
    assert [(c.value.subject, c.value.key, c.value.value) for c in preview.changes] == [
        ("bea", "ui.theme", "dark")
    ]
    assert target.settings.version() == 0
    done = target.import_own(name, requester=Requester("bea", "operate", frozenset()))
    assert done.changed
    assert target.settings.describe("ui.theme", "user", "bea").value == "dark"
    with pytest.raises(NotFoundError):  # taken: gone
        target.import_own(name, requester=Requester("bea", "operate", frozenset()))


def test_only_preferences_are_taken_and_only_a_document_of_one_account(
    source: Installation,
) -> None:
    document = {
        "format": "aquarium-settings",
        "version": 1,
        "users": {"x": {"ui.theme": "light", "log.level": "debug", "web.allowed_hosts": "a"}},
    }
    name = source.import_own.receive(io.BytesIO(json.dumps(document).encode()), "anna", "p.json")
    report = source.import_own(name, requester=ANNA)
    assert {(s.value.key, s.reason) for s in report.skipped} == {
        ("log.level", "setting_not_changeable"),
        ("web.allowed_hosts", "setting_not_changeable"),
    }
    assert source.settings.describe("ui.theme", "user", "anna").value == "light"
    for other in (
        {**document, "users": {"x": {"ui.theme": "light"}, "y": {"ui.theme": "dark"}}},
        {**document, "system": {"ui.theme": "dark"}},
        {"format": "aquarium-settings", "version": 1},
    ):
        with pytest.raises(ConfigError):
            source.import_own.receive(io.BytesIO(json.dumps(other).encode()), "anna", "p.json")


def test_the_terminal_gives_a_document_on_its_standard_input(source: Installation) -> None:
    report = source.export_own(user="anna", requester=TERMINAL)
    target = io.BytesIO()
    source.export_own.hand_over(report, target)
    source.settings.remove("ui.theme", scope="role", subject="operate")
    name = source.import_own.receive(io.BytesIO(target.getvalue()))
    assert name == "stdin.json"
    with pytest.raises(InvocationError):
        source.import_own(name, requester=TERMINAL)
    source.import_own(name, user="anna", requester=TERMINAL)
    assert source.settings.describe("ui.theme", "user", "anna").value == "dark"
    with pytest.raises(NotAllowedError):
        source.import_own(name, user="ada", requester=ANNA)


def test_what_an_account_keeps_beside_its_settings_travels_with_its_preferences(
    source: Installation, tmp_path: Path
) -> None:
    assert source.export_own(requester=ANNA, dry_run=True).documents == ()
    source.notes.kept["anna"] = {"pinned": ["jobs"]}
    assert source.export_own(requester=ANNA, dry_run=True).documents == ("notes",)
    report = source.export_own(requester=ANNA)
    with source.files.take("anna", str(report.file)) as file:
        content = file.read()
    assert json.loads(content)["documents"] == {"anna": {"notes": {"pinned": ["jobs"]}}}
    target = Installation(tmp_path / "there", {"bea": "operate"}, {})
    bea = Requester("bea", "operate", frozenset())
    name = target.import_own.receive(io.BytesIO(content), "bea", "anna.json")
    preview = target.import_own(name, requester=bea, dry_run=True)
    assert (preview.documents, target.notes.kept) == (("notes",), {})
    done = target.import_own(name, requester=bea)
    assert (done.documents, done.changed) == (("notes",), True)
    assert target.notes.kept == {"bea": {"pinned": ["jobs"]}}


def test_a_kind_this_program_does_not_keep_or_cannot_keep_is_left_out_and_named(
    source: Installation,
) -> None:
    document = {
        "format": "aquarium-settings",
        "version": 1,
        "users": {"x": {"ui.theme": "light"}},
        "documents": {"x": {"layouts": {"workbench": []}, "notes": ["no object"]}},
    }
    name = source.import_own.receive(io.BytesIO(json.dumps(document).encode()), "anna", "p.json")
    report = source.import_own(name, requester=ANNA)
    assert {(s.value.key, s.reason) for s in report.skipped} == {
        ("layouts", "document_unknown"),
        ("notes", "notes_invalid"),
    }
    assert (report.documents, source.notes.kept) == ((), {})
    assert source.settings.describe("ui.theme", "user", "anna").value == "light"
    other = {**document, "documents": {"y": {"notes": {}}}}
    with pytest.raises(ConfigError):  # of another account than its values
        source.import_own.receive(io.BytesIO(json.dumps(other).encode()), "anna", "p.json")


def test_import_setting_leaves_what_accounts_keep_to_import_preference(
    source: Installation,
) -> None:
    document = {
        "format": "aquarium-settings",
        "version": 1,
        "users": {"anna": {"ui.theme": "light"}},
        "documents": {"anna": {"notes": {}}},
    }
    (source.exports / "p.json").write_text(json.dumps(document), encoding="utf-8")
    report = source.import_("p.json")
    assert [(s.value.key, s.reason) for s in report.skipped] == [
        ("notes", "document_only_preference")
    ]
    assert source.notes.kept == {}
