"""`export setting` and `import setting`: the values in effect as an XML document (FMT-07)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.cli.render import render_export
from app.kernel.errors import AdapterError, ConfigError, InvocationError, NotFoundError
from app.kernel.program import ProgramInfo
from app.kernel.settings import Source
from app.modules.system import ExportSettings, ImportSettings, StoredValue
from app.modules.system.adapters.django_settings import DjangoSettingsRepository
from app.modules.system.adapters.xml_settings_documents import XmlSettingsDocuments
from app.platform.config_files import ConfigFiles
from app.platform.file_arm import LocalArea
from app.platform.i18n import Translator, load_texts
from app.platform.outbox import Outbox
from conftest import shipped_config
from databases import core_database, on_its_database

ROOT = Path(__file__).resolve().parents[4]
NOW = datetime(2026, 11, 2, 12, 30, tzinfo=UTC)
PROGRAM = ProgramInfo("myprog", "1.4.0", "3.14.8", "x86_64")


class Installation:
    """One installation: its core database, its accounts and its exports folder."""

    def __init__(self, folder: Path, roles: dict[str, str], environ: dict[str, str]) -> None:
        folder.mkdir()
        self.database = core_database(folder / "core.sqlite", folder)
        self.roles = roles
        repository = DjangoSettingsRepository(
            shipped_config(),
            environ,
            {"ui.language": "de"},  # --lang de for this call only
            role_of=self._role,
            accounts=lambda: tuple(self.roles),
        )
        self.settings = on_its_database(repository, self.database.path)
        self.exports = folder / "exports"
        self.exports.mkdir()
        (folder / "config").mkdir()
        area = LocalArea("data", folder, own=True, writable=True).below("exports")
        outbox = Outbox(ConfigFiles(folder / "config"), "exports", area, keep_sent=0)
        self.documents = XmlSettingsDocuments(
            outbox,
            self.exports,
            ROOT / "config" / "settings" / "settings.xsd",
            PROGRAM,
            lambda: NOW,
        )
        self.export = ExportSettings(self.settings, self.documents, lambda: NOW)
        self.import_ = ImportSettings(self.settings, self.documents)

    def _role(self, name: str) -> str:
        if name not in self.roles:
            raise NotFoundError("account_unknown", user=name)
        return self.roles[name]


@pytest.fixture
def source(tmp_path: Path) -> Installation:
    here = Installation(tmp_path / "here", {"anna": "user", "ada": "admin"}, {"LOG_LEVEL": "error"})
    here.settings.store("log.files", "true")
    here.settings.store("ui.theme", "dark", scope="role", subject="user")
    here.settings.store("ui.language", "de", scope="user", subject="ada")
    return here


def test_an_export_holds_every_value_in_effect_of_every_subject(source: Installation) -> None:
    report = source.export()
    assert report.file == source.exports / "settings-2026-11-02T12-30-00Z.xml"
    values = source.documents.read(report.file.name)
    assert report.values == len(values)
    found = {(v.scope, v.subject, v.key): v.value for v in values}
    assert found["system", "", "log.files"] == "true"
    assert found["system", "", "log.level"] == "error"  # the environment counts
    assert found["system", "", "ui.language"] == "en"  # --lang of the call does not
    assert found["role", "user", "ui.theme"] == "dark"
    assert found["user", "anna", "ui.theme"] == "dark"  # from its role
    assert found["user", "ada", "ui.language"] == "de"
    assert {s for s, _, _ in found} == {"system", "role", "user"}
    text = report.file.read_text(encoding="utf-8")
    assert 'program="myprog" version="1.4.0" created="2026-11-02T12:30:00+00:00"' in text


def test_an_export_of_one_scope_and_a_dry_run(source: Installation) -> None:
    preview = source.export(scope="role", dry_run=True)
    assert not preview.written
    assert list(source.exports.iterdir()) == []
    report = source.export(scope="role", name="roles.xml")
    assert {v.scope for v in source.documents.read("roles.xml")} == {"role"}
    assert report.values == 4  # two roles, two settings each


def test_an_export_while_the_data_volume_is_away_says_that_it_waits(source: Installation) -> None:
    source.exports.chmod(0o500)  # mounted, but the share refuses writes
    try:
        report = source.export(name="later.xml")
    finally:
        source.exports.chmod(0o700)
    assert (report.written, report.waiting) == (True, True)
    assert not (source.exports / "later.xml").exists()
    lines = render_export(
        report, Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
    )
    assert lines[1].startswith("The document waits on /config")
    assert not source.export(name="now.xml").waiting  # /data is back


def test_an_import_brings_the_same_values_into_effect_storing_only_differences(
    source: Installation, tmp_path: Path
) -> None:
    name = source.export().file.name
    target = Installation(tmp_path / "there", {"anna": "user", "ada": "admin"}, {})
    (target.exports / name).write_bytes((source.exports / name).read_bytes())
    preview = target.import_(name, dry_run=True)
    assert (preview.changed, preview.skipped) == (False, ())
    assert target.settings.version() == 0
    changes = {
        (c.value.scope, c.value.subject, c.value.key): (c.before, c.value.value)
        for c in preview.changes
    }
    assert changes["system", "", "log.level"] == ("info", "error")
    assert changes["role", "user", "ui.theme"] == ("system", "dark")
    assert changes["user", "ada", "ui.language"] == ("en", "de")
    assert ("system", "", "ui.language") not in changes  # the same here
    assert preview.audit_changes() == ()  # a dry run changes nothing
    report = target.import_(name)
    assert report.changed
    audited = {c.subject: (c.before, c.after) for c in report.audit_changes()}
    assert audited["log.level"] == ("info", "error")
    assert audited["role user ui.theme"] == ("system", "dark")
    assert audited["user ada ui.language"] == ("en", "de")
    assert target.import_(name, dry_run=True).changes == ()
    assert target.settings.describe("log.level").value == "error"  # baked in, as decided
    assert target.settings.describe("ui.theme", "user", "anna").source is Source.ROLE
    assert target.settings.describe("ui.language", "user", "ada").source is Source.USER
    rows = target.database.count("setting")
    assert rows == 4  # log.files, log.level, the role's theme, ada's language
    assert not target.import_(name).changed  # again: nothing to change


def test_values_that_do_not_fit_are_left_out_and_the_others_apply(
    source: Installation, tmp_path: Path
) -> None:
    name = source.export().file.name
    target = Installation(tmp_path / "there", {"anna": "user"}, {})  # no ada here
    (target.exports / name).write_bytes((source.exports / name).read_bytes())
    report = target.import_(name)
    assert {(s.value.subject, s.reason) for s in report.skipped} == {("ada", "account_unknown")}
    assert target.settings.describe("ui.theme", "user", "anna").value == "dark"
    accepted, skipped = target.settings.check(
        [
            StoredValue("system", "", "log.colour", "red"),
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


@pytest.mark.parametrize("name", ["../settings.xml", "sub/settings.xml", "settings.txt", ".x.xml"])
def test_only_file_names_in_the_exports_folder_are_accepted(
    source: Installation, name: str
) -> None:
    with pytest.raises(InvocationError):
        source.export(name=name)
    with pytest.raises(InvocationError):
        source.import_(name)


def test_an_existing_document_is_never_replaced(source: Installation) -> None:
    source.export(name="nas.xml")
    with pytest.raises(AdapterError) as raised:
        source.export(name="nas.xml")
    assert raised.value.message_key == "settings_document_exists"


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (None, NotFoundError),
        (b"<export", ConfigError),
        (b'<?xml version="1.0"?><!DOCTYPE e [<!ENTITY x "y">]><export/>', ConfigError),
        ((ROOT / "config" / "settings" / "settings.xml").read_bytes(), ConfigError),
        (
            b'<export xmlns="urn:aquarium:settings:1" program="p" version="1" '
            b'created="2026-11-02T12:00:00Z"><value scope="team" key="ui.theme">dark</value>'
            b"</export>",
            ConfigError,
        ),
    ],
)
def test_a_document_that_is_missing_or_no_export_is_refused(
    source: Installation, content: bytes | None, error: type[Exception]
) -> None:
    if content is not None:
        (source.exports / "bad.xml").write_bytes(content)
    with pytest.raises(error):
        source.import_("bad.xml")
    assert source.settings.version() == 3  # the three values of the fixture, nothing more
