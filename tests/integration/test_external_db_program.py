"""The relational database gateway in the program (DAT-13): silent without one, named if away."""

import io
import json
import re
import shutil
import socket  # aquarium:part database-servers
import subprocess
import sys
import tomllib
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform.gateways.relational_gateway.migration import STAMP, ExternalMigrations
from conftest import ROOT, Run, volumes_in
from databases import live
from next_version import NextVersion
from web_client import WebFactory

# Runs a command in a process of its own, then tells which modules of the relational database
# gateway's packages were loaded; the tests' own process has them already.
_LOADED = """
import io, json, sys
from pathlib import Path
from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.paths import AppPaths
paths = AppPaths(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
argv, environ = json.loads(sys.argv[5]), json.loads(sys.argv[6])
main(argv, Bootstrap(paths, environ), Terminal(io.StringIO(), io.StringIO(), io.StringIO()))
packages = {"sqlalchemy", "psycopg"}  # aquarium:part database-servers
# aquarium:without database-servers packages = {"sqlalchemy"}
print(json.dumps(sorted(name for name in sys.modules if name.split(".")[0] in packages)))
"""


# aquarium:begin part database-servers
def _closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


# aquarium:end part database-servers
def _away() -> dict[str, str]:
    """A database that cannot be reached, which shows at once."""
    # aquarium:begin part database-servers
    return {
        "DB_HOST": "127.0.0.1",
        "DB_PORT": str(_closed_port()),
        "DB_NAME": "aquarium",
        "DB_USER": "app",
    }
    # aquarium:end part database-servers
    # aquarium:without database-servers return {"DB_NAME": "/missing/aquarium.sqlite"}


def _loaded(paths: AppPaths, argv: list[str], environ: dict[str, str]) -> list[str]:
    folders = [str(p) for p in (paths.program, paths.config, paths.data, paths.secrets)]
    done = subprocess.run(  # noqa: S603 - this interpreter with the test's own script
        [sys.executable, "-c", _LOADED, *folders, json.dumps(argv), json.dumps(environ)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    loaded: list[str] = json.loads(done.stdout.splitlines()[-1])
    return loaded


def test_without_a_database_status_says_so_and_health_leaves_it_out(
    cli: Callable[..., Run],
) -> None:
    status = cli("status")
    assert status.code == 0, status.stderr
    assert "External database: none set up" in status.stdout
    health = cli("health")
    assert "external_db" not in health.stdout + health.stderr


def test_a_database_that_is_away_is_named_but_keeps_the_program_healthy(
    cli: Callable[..., Run],
) -> None:
    environ = _away()
    status = cli("status", environ=environ)
    assert status.code == 0, status.stderr
    rows = [" ".join(line.split()) for line in status.stdout.splitlines()]
    target = f"aquarium on 127.0.0.1:{environ['DB_PORT']}"  # aquarium:part database-servers
    # aquarium:without database-servers target = environ["DB_NAME"]
    assert any(row.startswith("External database OFFLINE") and target in row for row in rows)
    health = cli("health", environ=environ)
    assert health.code == 0, health.stdout
    assert health.stdout.splitlines() == [
        "healthy",
        "not reachable, the program goes on without: external_db",
    ]


def test_without_a_database_no_command_loads_the_database_packages(paths: AppPaths) -> None:
    for argv in (["status"], ["health"]):
        assert _loaded(paths, argv, {}) == [], argv


def test_the_counter_check_finds_them_with_a_database(paths: AppPaths) -> None:
    assert "sqlalchemy" in _loaded(paths, ["status"], _away())


def test_the_metrics_tell_whether_the_database_answers(web: WebFactory) -> None:
    without = web()
    without.sign_in()
    assert "_connection_up" not in without.client.get("/metrics").content.decode()
    away = web(_away(), accounts=())  # the same volumes: the account is there already
    away.sign_in()
    text = away.client.get("/metrics").content.decode()
    assert '_connection_up{name="external_db"} 0' in text
    assert '_connection_seconds{name="external_db"}' not in text


def test_a_database_that_is_away_at_the_start_does_not_stop_the_program(
    cli: Callable[..., Run], paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    environ = _away()
    status = cli("status", environ=environ)
    assert status.code == 0, status.stderr
    (warning,) = [r for r in events.records if r.msg == Event.EXTERNAL_DB_NOT_MIGRATED]
    assert vars(warning)["reason"] == "unavailable"
    assert not (paths.config / STAMP).exists()  # the next start tries again
    run = cli("migrate", "external", "--dry-run", environ=environ)
    assert run.code == ExitCode.TOOL, run.stderr
    assert "cannot be reached" in run.stderr  # aquarium:part database-servers
    # aquarium:without database-servers assert "cannot be opened" in run.stderr
    missing = cli("migrate", "external")
    assert missing.code == ExitCode.CONFIGURATION, missing.stderr
    assert "but none is set up" in missing.stderr


def _copy(folder: Path) -> AppPaths:
    """A copy of the program whose version and migrations a test can change."""
    program = folder / "app"
    for name in ("config", "reference"):
        shutil.copytree(ROOT / name, program / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", program)
    (program / ".git").mkdir()  # the dev container builds the reference database
    return volumes_in(folder, program)


def _run(paths: AppPaths, *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def _core_migrations(paths: AppPaths) -> set[tuple[str, str]]:
    with closing(live(paths.core_db)) as connection:
        return set(connection.execute("SELECT app, name FROM django_migrations").fetchall())


def test_a_failed_external_migration_puts_the_sqlite_files_of_the_update_back(
    tmp_path: Path, later: NextVersion, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DAT-04: the external database rolls its own transaction back, the update the SQLite files."""
    program = _copy(tmp_path)
    assert _run(program, "status").code == ExitCode.SUCCESS
    before = _core_migrations(program)
    pyproject = program.program / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    initial = str(tomllib.loads(text)["project"]["version"])
    pyproject.write_text(
        re.sub(r'^version = ".*"$', 'version = "99.0.0"', text, count=1, flags=re.M),
        encoding="utf-8",
    )
    later.install()
    failing = [True]
    at_start = ExternalMigrations.at_start

    def broken(self: ExternalMigrations, first: Callable[[], object] | None) -> None:
        if failing[0]:
            raise RuntimeError("a revision of the external database failed")
        at_start(self, first)

    monkeypatch.setattr(ExternalMigrations, "at_start", broken)
    failed = _run(program, "status")
    assert failed.code == ExitCode.VERSION, failed.stderr
    assert f"version {initial}" in failed.stderr
    assert _core_migrations(program) == before  # the update's Django migration was put back
    assert program.program_version.read_text(encoding="utf-8") == f"{initial}\n"
    assert not program.update.exists()
    failing[0] = False
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert program.program_version.read_text(encoding="utf-8") == "99.0.0\n"
    assert _core_migrations(program) > before
