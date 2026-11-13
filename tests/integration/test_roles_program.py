"""Roles through the wired program: the CLI manages them, the web and the API obey them (UI-04)."""

from collections.abc import Callable

from app.kernel.exit_codes import ExitCode
from conftest import Run
from web_client import WebFactory

type Cli = Callable[..., Run]


def test_the_terminal_creates_shows_changes_and_deletes_an_own_role(cli: Cli) -> None:
    listed = cli("dir", "role")
    assert [line.split()[0] for line in listed.stdout.splitlines()] == ["read", "operate", "admin"]
    made = cli("new", "role", "auditor", "--like", "read", "--allow", "dir audit,dir_metric")
    assert (made.code, made.stdout) == (ExitCode.SUCCESS, "The role auditor was created.\n")
    shown = cli("type", "role", "auditor").stdout.splitlines()
    assert shown[0] == "auditor grants:"
    assert {"  dir audit", "  dir metric", "  dir job"} <= set(shown)
    assert "  new user" not in shown
    refused = cli("edit", "role", "auditor", "--allow", "del user")
    assert (refused.code, "management of users and roles" in refused.stderr) == (
        ExitCode.INPUT,
        True,
    )
    assert cli("edit", "role", "auditor", "--deny", "dir metric").code == ExitCode.SUCCESS
    assert "  dir metric" not in cli("type", "role", "auditor").stdout
    assert cli("ren", "role", "auditor", "reviewer").stdout == "The role is called reviewer now.\n"
    fixed = cli("del", "role", "read", "--yes")
    assert (fixed.code, "fixed role" in fixed.stderr) == (ExitCode.INPUT, True)
    assert cli("del", "role", "reviewer", "--yes").stdout == "The role reviewer was deleted.\n"


def test_an_account_runs_what_its_role_grants_from_its_next_request_on(
    web: WebFactory, cli: Cli
) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    session = browser.client.get("/api/v1/session").json()["account"]
    assert (session["role"], session["admin"]) == ("operate", False)
    assert "dir_job" in session["commands"] and "dir_audit" not in session["commands"]
    assert browser.client.get("/api/v1/dir/audit").status_code == 403
    assert browser.client.get("/api/v1/dir/job").status_code == 200
    cli("new", "role", "auditor", "--allow", "dir audit")
    assert cli("edit", "user", "ben", "--role", "auditor").code == ExitCode.SUCCESS
    assert browser.client.get("/api/v1/dir/audit").status_code == 200  # level admin, granted
    refused = browser.client.get("/api/v1/dir/job")
    assert refused.status_code == 403
    assert refused.json()["error"]["message"] == "Your role does not allow this command."
    assert browser.client.get("/api/v1/dir/user").status_code == 403  # management stays
    session = browser.client.get("/api/v1/session").json()["account"]
    assert session["role"] == "auditor"
    assert "dir_audit" in session["commands"] and "edit_password" in session["commands"]
    listed = cli("dir", "user").stdout.splitlines()
    assert "role auditor" in next(line for line in listed if line.startswith("ben"))


def test_a_role_in_use_stays_and_the_last_administrator_keeps_admin(cli: Cli) -> None:
    phrase = "a long phrase for the test\n"
    cli("new", "user", "anna", "--role", "admin", stdin=phrase)
    cli("new", "role", "auditor")
    assert cli("new", "user", "ben", "--role", "auditor", stdin=phrase).code == ExitCode.SUCCESS
    used = cli("del", "role", "auditor", "--yes")
    assert (used.code, "1 user(s) still have the role auditor" in used.stderr) == (
        ExitCode.INPUT,
        True,
    )
    last = cli("edit", "user", "anna", "--role", "read")
    assert (last.code, "last administrator" in last.stderr) == (ExitCode.INPUT, True)
    unknown = cli("new", "user", "cleo", "--role", "nobody", stdin=phrase)
    assert unknown.code == ExitCode.INPUT
