"""The program's own external database around a backup (BAK-02, DAT-13), an update whose migration
fails (DAT-04), and what the log never holds (LOG-11).

The commands run on every database: a SQLite file always, a server when its variable is set
(tests/support/external_databases.py). What moves between the databases is the contract
tests/contract/test_external_backup_contract.py; here is what only PostgreSQL has: settings that
change the text of values, objects that belong to an extension, a schema beside the program's,
sequences of their own and functions.
"""

import io
import json
import logging
import re
import secrets
import tomllib
from collections.abc import Callable, Iterator
from contextlib import closing
from functools import partial
from pathlib import Path

import pytest
from sqlalchemy import URL, Connection, Engine, create_engine

from app import bootstrap
from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.errors import RefusedError
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform.gateways.relational_gateway import migration as migration_module
from app.platform.gateways.relational_gateway.backup import ExternalBackup
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from app.platform.gateways.relational_gateway.migration import ExternalMigrations, upgrade_on

# aquarium:begin block example-db
from app.platform.gateways.relational_gateway.replacing import MARKER

# aquarium:end block example-db
from conftest import Answer, Run, backup_members, backups_in, program_with
from databases import live
from external_databases import (
    KINDS,
    VARIABLES,
    empty_database,
    new_database,
    variables,
)
from next_version import NextVersion
from web_client import CODE, WebFactory, account_model

POSTGRESQL_ONLY = pytest.mark.parametrize("environ", ["postgresql"], indirect=True)
# What only PostgreSQL has and the migrations bring back.
FIRST = '''"""Objects of PostgreSQL alone."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE ledger (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            entry text NOT NULL,
            at timestamptz,
            ratio double precision,
            data bytea
        );
        CREATE VIEW entries AS SELECT id, entry FROM ledger;
        CREATE TYPE mood AS ENUM ('calm', 'busy');
        CREATE FUNCTION shout(t text) RETURNS text LANGUAGE sql AS 'SELECT upper(t)';
    """)
'''
ROWS = r"""
INSERT INTO ledger (entry, at, ratio, data) VALUES
 ('first', '2026-11-09 10:11:12.123456+01', 0.1, '\x00ff10'::bytea), ('second', NULL, 1e300, ''),
 ('third', NULL, NULL, NULL);
DELETE FROM ledger WHERE entry = 'third';
"""
# Settings that change the text of values, as a database may have them; the backup fixes its own.
ODD_SETTINGS = (
    ("DateStyle", "SQL, DMY"),
    ("extra_float_digits", "-3"),
    ("bytea_output", "escape"),
    ("TimeZone", "America/New_York"),
)


class Ledger:
    """A PostgreSQL database with odd settings at the revision above, and its backup."""

    def __init__(self, database: ExternalDatabase, versions: Path) -> None:
        self.database = database
        self.backup = ExternalBackup(database, versions)
        self.versions = versions

    def run(self, statements: str) -> list[tuple[object, ...]]:
        with self.database.connection() as connection, connection.begin():
            result = connection.exec_driver_sql(statements)
            return [tuple(row) for row in result] if result.returns_rows else []

    def restore(self, folder: Path) -> None:
        with self.backup.restore(folder, ["0001"], ["ledger"], safety="safety.tar.gz"):
            pass


@pytest.fixture
def versions(tmp_path: Path) -> Path:
    """The folder with the revision above alone, whatever tables the program has."""
    folder = tmp_path / "versions"
    folder.mkdir()
    (folder / "0001_ledger.py").write_text(FIRST, encoding="utf-8")
    return folder


@pytest.fixture
def ledger(tmp_path: Path, versions: Path) -> Iterator[Ledger]:
    with empty_database("postgresql", tmp_path) as gateway:
        database = gateway()
        with database.connection() as connection, connection.begin():
            name = connection.exec_driver_sql("SELECT current_database()").scalar_one()
            for setting, value in ODD_SETTINGS:
                connection.exec_driver_sql(f"ALTER DATABASE {name} SET {setting} = '{value}'")
        database.close()  # the settings hold from the next connection on
        made = Ledger(database, versions)
        with database.connection() as connection, connection.begin():
            upgrade_on(connection, "heads", versions)
        made.run(ROWS)
        yield made


def _export(ledger: Ledger, folder: Path) -> Path:
    folder.mkdir()
    assert ledger.backup.export(folder).revisions == ("0001",)
    return folder


def test_odd_settings_functions_and_numbers_only_the_database_gives_come_back(
    ledger: Ledger, tmp_path: Path
) -> None:
    # The moment and the number by their value: the settings above cut their text.
    rows = (
        "SELECT id, entry, extract(epoch FROM at)::text, float8send(ratio), data "
        "FROM ledger ORDER BY id"
    )
    before = ledger.run(rows)
    export = _export(ledger, tmp_path / "export")
    assert '"2026-11-09T09:11:12.123456' in (export / "ledger.jsonl").read_text(encoding="utf-8")
    ledger.run("UPDATE ledger SET entry = 'changed'; CREATE TABLE stray (id int)")
    ledger.restore(export)
    assert ledger.run(rows) == before
    assert ledger.run("SELECT shout('a'), count(*) FROM entries") == [("A", 2)]
    assert ledger.run("SELECT to_regclass('stray')") == [(None,)]  # the schema is the program's
    # The removed third keeps its number, and only the database gives one.
    assert ledger.run("INSERT INTO ledger (entry) VALUES ('fourth') RETURNING id") == [(4,)]
    always = "SELECT attidentity::text FROM pg_attribute WHERE attrelid = 'ledger'::regclass"
    assert ledger.run(f"{always} AND attname = 'id'") == [("a",)]


def test_objects_of_an_extension_stay(ledger: Ledger, tmp_path: Path) -> None:
    ledger.run("CREATE EXTENSION IF NOT EXISTS citext")
    ledger.restore(_export(ledger, tmp_path / "export"))
    assert ledger.run("SELECT 'A'::citext = 'a'::citext") == [(True,)]


@pytest.mark.parametrize(
    ("statement", "name"),
    [
        ("CREATE SEQUENCE ticket", "ticket"),
        ("ALTER TABLE ledger ADD COLUMN tags text[]", "ledger.tags"),
        ("ALTER TABLE ledger ADD COLUMN feeling mood", "ledger.feeling"),
    ],
)
def test_what_no_other_database_has_is_refused_by_its_name(
    ledger: Ledger, tmp_path: Path, statement: str, name: str
) -> None:
    ledger.run(statement)
    (tmp_path / "export").mkdir()
    with pytest.raises(RefusedError) as raised:
        ledger.backup.export(tmp_path / "export")
    assert raised.value.message_key == "external_backup_type"
    assert raised.value.params["column"] == name


# The program: `backup` and `restore` with both parts through the command line.


@pytest.fixture(params=KINDS)
def environ(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[str, str]]:
    """The database's place for the program; its pools are closed after the test.

    A process of the program ends with its command and so closes its connections; the commands of
    a test all run in the test's process.
    """
    opened: list[ExternalDatabase] = []
    engine = ExternalDatabase.engine

    def recorded(self: ExternalDatabase) -> Engine:
        opened.append(self)
        return engine(self)

    monkeypatch.setattr(ExternalDatabase, "engine", recorded)
    with new_database(request.param, tmp_path) as (settings, password):
        yield variables(settings, password)
        for database in opened:
            database.close()


def _sql(environ: dict[str, str], *statements: str) -> list[tuple[object, ...]]:
    """Runs statements beside the program and returns the rows of the last."""
    url = URL.create(
        environ["DB_DIALECT"],
        environ.get("DB_USER"),
        environ.get("DB_PASSWORD"),
        environ.get("DB_HOST"),
        int(environ["DB_PORT"]) if "DB_PORT" in environ else None,
        environ["DB_NAME"],
    )
    engine = create_engine(url)
    rows: list[tuple[object, ...]] = []
    try:
        with engine.connect() as connection, connection.begin():
            for statement in statements:
                result = connection.exec_driver_sql(statement)
                rows = [tuple(row) for row in result] if result.returns_rows else []
        return rows
    finally:
        engine.dispose()


def _migrated(cli: Callable[..., Run], environ: dict[str, str]) -> None:
    """The tables are there: the command makes them where the start does not (DAT-13)."""
    assert cli("status", environ=environ).code == ExitCode.SUCCESS
    migrated = cli("migrate", "external", "--yes", environ=environ)
    assert migrated.code == ExitCode.SUCCESS, migrated.stderr


def _backed_up(cli: Callable[..., Run], environ: dict[str, str]) -> str:
    made = cli("backup", environ=environ)
    assert made.code == ExitCode.SUCCESS, made.stderr
    assert "external database too:" in made.stdout
    return made.stdout.split()[1].rstrip(":")


# aquarium:begin block example-db
# The example's table in the external database, the kept runs of `run checksum`.
INSERT = (
    "INSERT INTO checksum_run (job, folder, files, changed, failed, started, ended) VALUES "
    "(1, '{}', 3, 0, 0, '2026-12-12 08:00:00.000000', '2026-12-12 08:00:01.000000')"
)
FOLDERS = "SELECT folder FROM checksum_run"


def test_the_program_backs_up_and_restores_both_parts(
    cli: Callable[..., Run], environ: dict[str, str]
) -> None:
    _migrated(cli, environ)
    _sql(environ, INSERT.format("/data/files"))
    name = _backed_up(cli, environ)
    _sql(environ, "DELETE FROM checksum_run", INSERT.format("/data/later"))
    preview = cli("restore", name, "--dry-run", environ=environ)
    assert "It replaces the external database" in preview.stdout
    assert environ["DB_NAME"] in preview.stdout
    kept = cli("restore", name, "--yes", "--internal-only", environ=environ)
    assert kept.code == ExitCode.SUCCESS, kept.stderr
    assert _sql(environ, FOLDERS) == [("/data/later",)]
    restored = cli("restore", name, "--yes", environ=environ)
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert _sql(environ, FOLDERS) == [("/data/files",)]
    assert "was replaced: 1 table" in restored.stdout


@pytest.mark.parametrize("environ", list(VARIABLES), indirect=True)
def test_a_program_moves_to_another_database_by_restoring_its_backup(
    cli: Callable[..., Run], environ: dict[str, str], tmp_path: Path
) -> None:
    """From a SQLite file to each database and back, as docs/data.md describes it."""
    with new_database("sqlite", tmp_path) as (settings, password):
        file = variables(settings, password)
        _migrated(cli, file)
        _sql(file, INSERT.format("/data/files"))
        name = _backed_up(cli, file)
        there = cli("restore", name, "--yes", environ=environ)
        assert there.code == ExitCode.SUCCESS, there.stderr
        assert _sql(environ, FOLDERS) == [("/data/files",)]
        _sql(environ, INSERT.format("/data/later"))
        name = _backed_up(cli, environ)
        back = cli("restore", name, "--yes", environ=file)
        assert back.code == ExitCode.SUCCESS, back.stderr
        assert _sql(file, FOLDERS + " ORDER BY id") == [("/data/files",), ("/data/later",)]


@pytest.mark.parametrize("environ", ["mariadb", "mysql"], indirect=True)
def test_a_database_left_halfway_says_so_until_a_backup_is_restored(
    cli: Callable[..., Run], environ: dict[str, str]
) -> None:
    _migrated(cli, environ)
    _sql(environ, INSERT.format("/data/files"))
    name = _backed_up(cli, environ)
    _sql(
        environ,
        f"CREATE TABLE {MARKER} (backup VARCHAR(255) NOT NULL)",
        f"INSERT INTO {MARKER} VALUES ('{name}')",  # noqa: S608 - the gateway's own table
    )
    halfway = "a restore of it ended halfway"
    assert halfway in cli("status", environ=environ).stdout
    for refused in (("backup", "--dry-run"), ("dir", "checksum-run")):
        run = cli(*refused, environ=environ)
        assert run.code != ExitCode.SUCCESS, refused
        assert name in run.stderr  # the backup that brings the state back
    restored = cli("restore", name, "--yes", environ=environ)
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert _sql(environ, FOLDERS) == [("/data/files",)]
    assert halfway not in cli("status", environ=environ).stdout


# aquarium:end block example-db


@pytest.mark.parametrize("environ", list(VARIABLES), indirect=True)
def test_without_the_database_a_backup_fails_and_internal_only_restores(
    cli: Callable[..., Run], environ: dict[str, str]
) -> None:
    _migrated(cli, environ)
    name = _backed_up(cli, environ)
    away = environ | {"DB_HOST": "127.0.0.1", "DB_PORT": "1"}
    # The job of `backup` tries again twice, after a pause; the dry run tells at once.
    failed = cli("backup", "--dry-run", environ=away)
    assert failed.code == ExitCode.TOOL, failed.stderr
    assert "cannot be reached" in failed.stderr
    refused = cli("restore", name, "--yes", environ=away)
    assert refused.code != ExitCode.SUCCESS
    kept = cli("restore", name, "--yes", "--internal-only", environ=away)
    assert kept.code == ExitCode.SUCCESS, kept.stderr


def test_a_restore_without_a_database_set_up_says_what_to_do(
    cli: Callable[..., Run], environ: dict[str, str]
) -> None:
    _migrated(cli, environ)
    name = _backed_up(cli, environ)
    refused = cli("restore", name, "--yes")
    assert refused.code == ExitCode.CONFIGURATION, refused.stderr
    assert f"restore {name} --internal-only" in refused.stderr
    # The preview does not refuse: it says that only /config comes back (BAK-04).
    preview = cli("restore", name, "--dry-run")
    assert preview.code == ExitCode.SUCCESS, preview.stderr
    assert "none is set up here" in preview.stdout
    assert "only the data on /config" in preview.stdout
    shown = json.loads(cli("restore", name, "--dry-run", "--json").stdout)
    assert (shown["external"], shown["external_missing"]) == (True, True)
    # A yes to that preview restores /config alone; --yes never does.
    asked = cli("restore", name, stdin=Answer("y\n"))
    assert asked.code == ExitCode.SUCCESS, asked.stderr
    assert "none is set up here" in asked.stderr  # the preview, above the question
    assert f"Restored {name}:" in asked.stdout


@pytest.mark.parametrize("environ", ["sqlite"], indirect=True)
def test_the_setup_restores_only_config_where_no_database_is_set_up(
    cli: Callable[..., Run], web: WebFactory, environ: dict[str, str]
) -> None:
    """BAK-04: a new computer without DB_HOST gets its accounts back, once the page said so."""
    browser = web(accounts=("anna",))  # no database is set up here
    _migrated(cli, environ)
    name = _backed_up(cli, environ)
    account_model().objects.all().delete()  # as an empty /config next to the old data volume
    page = browser.text("/setup")
    found = re.search(r'<script id="island-start" type="application/json">(.*?)</script>', page)
    assert found, page[:300]
    start = json.loads(found[1])
    assert (start["backups"], start["without_database"]) == ([name], [name])
    queue = browser.site.app.queue
    assert queue is not None
    # Without the yes to that, the restore refuses and names the way.
    unasked = browser.call("/api/v1/setup/restore", {"code": CODE, "backup": name}).json()["job"]
    queue.executor(logging.WARNING).run_one(unasked, lambda: False, tick=0.02)
    failed = browser.client.get(f"/api/v1/setup/restore/{unasked}").json()
    assert failed["state"] == "failed"
    form = {"code": CODE, "backup": name, "internal_only": True}
    job = browser.call("/api/v1/setup/restore", form).json()["job"]
    assert queue.executor(logging.WARNING).run_one(job, lambda: False, tick=0.02)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    connections.close_all()
    assert browser.client.get(f"/api/v1/setup/restore/{job}").json()["state"] == "done"
    assert account_model().objects.filter(username="anna").exists()


# The program around the database: an update, another schema, the log.


def _run(paths: AppPaths, environ: dict[str, str], *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, environ), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def _core_migrations(paths: AppPaths) -> set[tuple[str, str]]:
    with closing(live(paths.core_db)) as connection:
        return set(connection.execute("SELECT app, name FROM django_migrations").fetchall())


@POSTGRESQL_ONLY
def test_a_failed_external_migration_of_an_update_puts_both_sides_back(
    tmp_path: Path,
    environ: dict[str, str],
    versions: Path,
    later: NextVersion,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DAT-04: PostgreSQL rolls the revisions back, the update the SQLite files."""
    with_ledger = partial(ExternalMigrations, versions=versions)
    monkeypatch.setattr(bootstrap, "ExternalMigrations", with_ledger)
    program = program_with(tmp_path, "pool_size", "pool_size")
    assert _run(program, {}, "status").code == ExitCode.SUCCESS  # initial version, no database yet
    before = _core_migrations(program)
    pyproject = program.program / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    initial = str(tomllib.loads(text)["project"]["version"])
    pyproject.write_text(
        re.sub(r'^version = ".*"$', 'version = "99.0.0"', text, count=1, flags=re.M),
        encoding="utf-8",
    )
    later.install()
    upgrade = migration_module.upgrade_on

    def last_revision_fails(connection: Connection, target: str, versions: Path) -> None:
        upgrade(connection, target, versions)
        raise RuntimeError("the last revision failed")

    monkeypatch.setattr(migration_module, "upgrade_on", last_revision_fails)
    failed = _run(program, environ, "status")
    assert failed.code == ExitCode.VERSION, failed.stderr
    assert _core_migrations(program) == before
    assert program.program_version.read_text(encoding="utf-8") == f"{initial}\n"
    tables = "SELECT to_regclass('ledger')::text, to_regclass('alembic_version')::text"
    assert _sql(environ, tables) == [(None, None)]
    monkeypatch.setattr(migration_module, "upgrade_on", upgrade)
    assert _run(program, environ, "status").code == ExitCode.SUCCESS
    assert _sql(environ, tables) == [("ledger", "alembic_version")]
    assert _sql(environ, "SELECT version_num FROM alembic_version") == [("0001",)]
    assert _core_migrations(program) > before


@POSTGRESQL_ONLY
def test_another_schema_stays_out_of_the_archive_and_the_restore_leaves_it(
    cli: Callable[..., Run], environ: dict[str, str], paths: AppPaths
) -> None:
    """The program's schema is its own; the tables of another system beside it are not its data."""
    assert cli("status", environ=environ).code == ExitCode.SUCCESS
    _sql(environ, "CREATE SCHEMA other; CREATE TABLE other.media (file_path text)")
    _sql(environ, "INSERT INTO other.media VALUES ('/data/photo.jpg')")
    made = cli("backup", environ=environ)
    assert made.code == ExitCode.SUCCESS, made.stderr
    (archive,) = backups_in(paths.data / "backups")
    external = {name for name in backup_members(archive) if "external" in name}
    assert external
    assert not [name for name in external if "media" in name or "other" in name]
    name = made.stdout.split()[1].rstrip(":")
    restored = cli("restore", name, "--yes", environ=environ)
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert _sql(environ, "SELECT file_path FROM other.media") == [("/data/photo.jpg",)]


@pytest.mark.parametrize("environ", list(VARIABLES), indirect=True)
def test_neither_password_nor_user_reaches_the_log_or_the_output(
    cli: Callable[..., Run], environ: dict[str, str], paths: AppPaths
) -> None:
    """LOG-11: the password is masked, the user is never named, also when the login fails."""
    assert cli("set", "log.files", "true").code == ExitCode.SUCCESS
    debug = environ | {"LOG_LEVEL": "debug"}
    wrong = debug | {"DB_PASSWORD": f"wrong-{secrets.token_hex(8)}"}
    runs = [
        cli("status", environ=debug),
        cli("migrate", "external", "--yes", environ=debug),
        made := cli("backup", environ=debug),
        cli("restore", made.stdout.split()[1].rstrip(":"), "--yes", environ=debug),
        cli("status", environ=wrong),
        cli("backup", "--dry-run", environ=wrong),
    ]
    assert made.code == ExitCode.SUCCESS, made.stderr
    assert runs[-1].code == ExitCode.TOOL, runs[-1].stderr  # the login was refused
    texts = [run.stdout + run.stderr for run in runs]
    texts += [path.read_text(encoding="utf-8") for path in paths.logs.rglob("*.log*")]
    assert len(texts) > len(runs)  # the log files were written
    for secret in (environ["DB_PASSWORD"], wrong["DB_PASSWORD"]):
        assert not [text for text in texts if secret in text]
    user = re.compile(rf"\b{re.escape(environ['DB_USER'])}\b")
    assert not [text for text in texts if user.search(text)]
