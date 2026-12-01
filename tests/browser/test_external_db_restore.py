"""A backup with the external database, restored in a real browser (block external-db, BAK-04).

The backups page offers to restore only /config and leave the database as it is; a new
installation without a database restores such a backup from its setup page, once the page said
that only /config comes back. Runs only with a PostgreSQL server: `AQUARIUM_TEST_POSTGRES` holds
the URL of a user who may create databases; the end-to-end script tests/e2e/database sets it.
"""

import os
import secrets
import time
from collections.abc import Iterator
from pathlib import Path

# Any (QUA-02): JSON the page returns.
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, expect
from sqlalchemy import create_engine, make_url

from browsing import Running, backup, serving, set_up, sign_in

POSTGRES = os.environ.get("AQUARIUM_TEST_POSTGRES", "")
pytestmark = [
    pytest.mark.heavy,  # its own serve and browser, with waits that count
    pytest.mark.skipif(not POSTGRES, reason="needs PostgreSQL: AQUARIUM_TEST_POSTGRES"),
]


@pytest.fixture
def database() -> Iterator[dict[str, str]]:
    """An empty database of its own, as the program's environment names it; dropped afterwards."""
    name = f"browser_{secrets.token_hex(4)}"
    engine = create_engine(POSTGRES, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {name}")
    url = make_url(POSTGRES)
    yield {
        "DB_HOST": url.host or "",
        "DB_PORT": str(url.port or 5432),
        "DB_NAME": name,
        "DB_USER": url.username or "",
        "DB_PASSWORD": url.password or "",
    }
    with engine.connect() as connection:
        connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    engine.dispose()


@pytest.fixture
def with_database(
    tmp_path: Path,
    database: dict[str, str],
    vue_build: None,  # noqa: ARG001 - the interface is built first
) -> Iterator[Running]:
    """`serve` with the external database in its environment."""
    for name in ("config", "secrets", "data"):
        (tmp_path / name).mkdir()
    with serving(tmp_path / "config", tmp_path / "data", variables=database) as running:
        yield running


def _job_result(page: Page, job: int) -> Any:
    """The result of a job once it ended, read as the app reads it."""
    deadline = time.monotonic() + 120
    while True:
        answer = page.request.get(f"/api/v1/jobs/{job}")
        if answer.ok and answer.json()["job"]["state"] not in ("queued", "running"):
            return answer.json()
        assert time.monotonic() < deadline, f"job {job} did not end"
        page.wait_for_timeout(500)


def test_the_backups_page_restores_only_config_and_leaves_the_database(
    browser: Browser, with_database: Running
) -> None:
    """BAK-02, BAK-04: the dialog says what the restore replaces and offers to keep the
    database; ticked, the job brings back /config alone."""
    context = browser.new_context(base_url=with_database.base)
    page = context.new_page()
    set_up(page, with_database)
    name, _ = backup(with_database)
    page.goto("/app/backups")
    row = page.get_by_role("row", name=name)
    row.get_by_role("button", name="Restore …").click()
    dialog = page.get_by_role("dialog", name="Restore a backup")
    expect(dialog).to_contain_text("replaces the external database", timeout=15_000)
    dialog.get_by_label("Only the data on /config; leave the external database as it is").check()
    dialog.get_by_role("button", name="Restore now").click()
    toast = page.locator(".toast", has_text="The restore runs as job")
    expect(toast).to_be_visible()
    number = int(toast.inner_text().split("job ")[1].split(";")[0])
    result = _job_result(page, number)
    assert result["job"]["state"] == "finished", result
    assert result["result"]["external"] is True
    assert result["result"]["external_database"] is None  # left as it was
    context.close()


def test_a_new_installation_without_a_database_restores_only_config_from_its_setup_page(
    browser: Browser, with_database: Running, tmp_path: Path
) -> None:
    """BAK-04: /data of an installation with a database, a new /config and no DB_HOST; the setup
    page names what comes back, restores it, and the account signs in."""
    context = browser.new_context(base_url=with_database.base)
    set_up(context.new_page(), with_database)
    context.close()
    name, _ = backup(with_database)
    fresh_config = tmp_path / "fresh" / "config"
    fresh_config.mkdir(parents=True)
    (tmp_path / "fresh" / "secrets").mkdir()
    with serving(fresh_config, with_database.data) as fresh:
        context = browser.new_context(base_url=fresh.base)
        page = context.new_page()
        page.goto("/setup")
        code = (fresh.config / "web" / "setup_code").read_text(encoding="ascii")
        page.get_by_label("One-time code").fill(code)
        page.get_by_role("button", name="Check the code").click()
        page.get_by_label("Backup", exact=True).select_option(name)
        expect(page.get_by_text("but none is set up here: DB_HOST is empty")).to_be_visible()
        page.get_by_role("button", name="Restore the backup").click()
        expect(page.get_by_role("status")).to_contain_text("The backup is being restored")
        page.wait_for_url("**/login**", timeout=60_000)
        sign_in(page)
        page.wait_for_url("**/app/")
        context.close()
