"""Backup and restore of the program with its own external database (BAK-02, BAK-04, DAT-13).

The commands run on every database tests/support/external_databases.py finds, a SQLite file
always. What moves between the databases is the contract
tests/contract/test_external_backup_contract.py.
"""

import json
import logging
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from app.kernel.exit_codes import ExitCode
from conftest import Answer, Run
from external_databases import KINDS
from external_program import (
    INSERT_RUN,  # aquarium:block example-db
    RUN_FOLDERS,  # aquarium:block example-db
    backed_up,
    database_environ,
    migrated,
    sql,  # aquarium:block example-db
)
from web_client import CODE, WebFactory, account_model


@pytest.fixture(params=KINDS)
def environ(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[str, str]]:
    """The place of a new, empty database for the program."""
    with database_environ(request.param, tmp_path, monkeypatch) as place:
        yield place


# aquarium:begin block example-db


def test_the_program_backs_up_and_restores_both_parts(
    cli: Callable[..., Run], environ: dict[str, str]
) -> None:
    migrated(cli, environ)
    sql(environ, INSERT_RUN.format("/data/files"))
    name = backed_up(cli, environ)
    sql(environ, "DELETE FROM checksum_run", INSERT_RUN.format("/data/later"))
    preview = cli("restore", name, "--dry-run", environ=environ)
    assert "It replaces the external database" in preview.stdout
    assert environ["DB_NAME"] in preview.stdout
    kept = cli("restore", name, "--yes", "--internal-only", environ=environ)
    assert kept.code == ExitCode.SUCCESS, kept.stderr
    assert sql(environ, RUN_FOLDERS) == [("/data/later",)]
    restored = cli("restore", name, "--yes", environ=environ)
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert sql(environ, RUN_FOLDERS) == [("/data/files",)]
    assert "was replaced: 1 table" in restored.stdout


# aquarium:end block example-db


def test_a_restore_without_a_database_set_up_says_what_to_do(
    cli: Callable[..., Run], environ: dict[str, str]
) -> None:
    migrated(cli, environ)
    name = backed_up(cli, environ)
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
    """BAK-04: a new computer without a database gets its accounts back, once the page said so."""
    browser = web(accounts=("anna",))  # no database is set up here
    migrated(cli, environ)
    name = backed_up(cli, environ)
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
