"""The user commands through the wired program and the CLI (SEC-09, LOG-14)."""

import json
from collections.abc import Callable
from contextlib import closing

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run
from databases import live

type Cli = Callable[..., Run]
PHRASE = "a long phrase for the test\n"


def test_the_terminal_creates_lists_changes_and_deletes_accounts(cli: Cli) -> None:
    assert cli("new", "user", "anna", "--role", "admin", stdin=PHRASE).code == ExitCode.SUCCESS
    created = cli("new", "user", "ben", stdin=PHRASE)
    assert (created.code, created.stdout) == (ExitCode.SUCCESS, "The user ben was created.\n")
    listed = cli("dir", "user")
    assert [line.split()[0] for line in listed.stdout.splitlines()] == ["anna", "ben"]
    assert "role admin" in listed.stdout.splitlines()[0]
    assert "role operate" in listed.stdout.splitlines()[1]
    changed = cli("edit", "password", "ben", stdin="another long phrase\n")
    assert changed.stdout == "The password of ben was changed.\n"
    refused = cli("del", "user", "anna", "--yes")
    assert refused.code == ExitCode.INPUT
    assert "last administrator" in refused.stderr
    deleted = cli("del", "user", "ben", "--yes").stdout.splitlines()
    assert deleted[0] == "The user ben was deleted."  # then the cleanups of the modules, if any


def test_the_status_shows_a_deleted_users_cleanup_until_it_ran(cli: Cli, paths: AppPaths) -> None:
    """DAT-03: a cleanup still due, as one that failed leaves it, shows in `status` by name."""
    assert cli("new", "user", "anna", "--role", "admin", stdin=PHRASE).code == ExitCode.SUCCESS
    assert cli("new", "user", "ben", stdin=PHRASE).code == ExitCode.SUCCESS
    assert cli("del", "user", "ben", "--yes").code == ExitCode.SUCCESS
    assert "Cleanup still due" not in cli("status").stdout  # every cleanup ran
    with closing(live(paths.core_db)) as core:
        core.execute(
            "INSERT INTO web_account_cleanup (username, cleanup) VALUES ('ben', 'example.files')"
        )
        core.commit()
    line = "Cleanup still due for the deleted user ben: example.files; the worker runs it again"
    assert line in cli("status").stdout
    shown = json.loads(cli("status", "--json").stdout)["cleanups_due"]
    assert shown == [{"user": "ben", "cleanups": ["example.files"]}]


def test_the_terminal_names_the_account_and_passwords_follow_the_rules(cli: Cli) -> None:
    own = cli("edit", "password", stdin=PHRASE)
    assert own.code == ExitCode.USAGE
    assert "edit password <user>" in own.stderr
    weak = cli("new", "user", "anna", stdin="anna\n")
    assert weak.code == ExitCode.INPUT
    assert "not accepted" in weak.stderr
    assert cli("dir", "user").stdout == "There are no users.\n"


def test_the_audit_log_masks_the_password(cli: Cli, paths: AppPaths) -> None:
    cli("new", "user", "anna", "--role", "admin", stdin=PHRASE)
    with closing(live(paths.core_db)) as connection:
        rows = connection.execute("SELECT actor, way, command, arguments FROM audit").fetchall()
    assert rows == [
        (None, "cli", "new_user", '{"name": "anna", "password": "***", "role": "admin"}')
    ]


def test_manage_runs_only_the_maintenance_commands(cli: Cli) -> None:
    assert cli("manage", "check").code == ExitCode.SUCCESS
    instead = cli("manage", "createsuperuser")
    assert instead.code == ExitCode.USAGE
    assert "new user <name> --role admin" in instead.stderr
    other = cli("manage", "shell")
    assert other.code == ExitCode.USAGE
    assert "check, clearsessions, migrate, showmigrations" in other.stderr


def test_a_deleted_user_name_is_retired(cli: Cli, paths: AppPaths) -> None:
    """SEC-09: `del user` retires the name so `new user` refuses it in dry-run and create."""
    assert cli("new", "user", "anna", "--role", "admin", stdin=PHRASE).code == ExitCode.SUCCESS
    assert cli("new", "user", "ben", stdin=PHRASE).code == ExitCode.SUCCESS
    assert cli("del", "user", "ben", "--yes").code == ExitCode.SUCCESS
    with closing(live(paths.core_db)) as core:
        retired = core.execute("SELECT username FROM web_retired_account").fetchall()
    assert retired == [("ben",)]
    for extra in (("--dry-run",), ()):
        reused = cli("new", "user", "ben", *extra, stdin=PHRASE)
        assert reused.code == ExitCode.INPUT
        assert "deleted user" in reused.stderr
