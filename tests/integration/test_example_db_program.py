"""The example's table in the external database through the wired program (DAT-13, example-db).

Without a database `run checksum` works as before and `dir checksum-run` says what is missing; a
database that is away fails the list, never the job.

# aquarium:begin part database-servers
The runs kept in PostgreSQL itself are tested end to end (tests/e2e/database).
# aquarium:end part database-servers
"""

import socket  # aquarium:part database-servers
from collections.abc import Callable
from pathlib import Path

import pytest

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run, program_with

type Cli = Callable[..., Run]


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    """The copies of `undo job` on the temporary data volume, reached by the file gateway."""
    return program_with(
        tmp_path, "originals: /data/originals", f"originals: {tmp_path / 'data' / 'originals'}"
    )


@pytest.fixture
def photos(paths: AppPaths, cli: Cli) -> Path:
    assert cli("status").code == ExitCode.SUCCESS  # the start sets up the empty data volume
    folder = paths.data / "files" / "photos"
    folder.mkdir(parents=True)
    (folder / "a.jpg").write_bytes(b"a")
    return folder


def _away() -> dict[str, str]:
    """A database that cannot be reached, which shows at once."""
    # aquarium:begin part database-servers
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])
    return {"DB_HOST": "127.0.0.1", "DB_PORT": str(port), "DB_NAME": "aquarium", "DB_USER": "app"}
    # aquarium:end part database-servers
    # aquarium:without database-servers return {"DB_NAME": "/missing/aquarium.sqlite"}


def test_without_a_database_the_job_runs_and_the_list_names_what_is_missing(
    cli: Cli, photos: Path
) -> None:
    run = cli("run", "checksum", str(photos), "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert (photos / "a.jpg.sha256").exists()
    listing = cli("dir", "checksum-run")
    assert listing.code == ExitCode.CONFIGURATION, listing.stderr
    assert "but none is set up" in listing.stderr


def test_a_database_that_is_away_fails_the_list_but_not_the_job(cli: Cli, photos: Path) -> None:
    environ = _away()
    run = cli("run", "checksum", str(photos), "--yes", environ=environ)
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert "Job 1 (checksum): finished" in run.stdout
    assert (photos / "a.jpg.sha256").exists()
    output = cli("type", "job", "1", "--output", environ=environ)
    assert "job_end_not_recorded" in output.stdout  # the job process tried to keep the run
    assert "external_db_unavailable" in output.stdout  # aquarium:part database-servers
    # aquarium:without database-servers assert "external_db_file_unavailable" in output.stdout
    listing = cli("dir", "checksum-run", environ=environ)
    assert listing.code == ExitCode.TOOL, listing.stderr
    assert "cannot be reached" in listing.stderr  # aquarium:part database-servers
    # aquarium:without database-servers assert "cannot be opened" in listing.stderr
