"""The users' own secrets through the wired program: CLI, API, log, audit and backup (SEC-05).

The program here asks its users for two things, `webmail` with a login name and `photo_service`
without one, as a program built with the block `user-secrets` would.
"""

import base64
import json
import re
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import httpx2
import pytest

from app.kernel.errors import ConfigError, DomainError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import Requester
from app.modules.connections import Reach
from app.modules.connections.adapters.http_outside import caller_of
from app.modules.vault import OpenedSecret
from app.project_parts import ProjectParts
from conftest import ROOT, Run, logged, program_with
from databases import live
from web_client import PASSWORD, Web, WebFactory

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

type Cli = Callable[..., Run]

PHRASE = "a long phrase for the test\n"
SECRET = "not a real password"
# The section of app_config.yaml: empty in the template, the project's own needs in a program.
_VAULT = re.compile(r"^vault:\n(?:  .*\n)+", re.MULTILINE)
NAMES = {"webmail": "Webmail", "photo_service": "Photo service"}


def _program(folder: Path, names: dict[str, str]) -> AppPaths:
    """A copy of the program that asks for the two secrets, with the texts of `names`."""
    config = (ROOT / "config" / "backend" / "app_config.yaml").read_text(encoding="utf-8")
    section = _VAULT.search(config)
    assert section is not None
    needs = "vault:\n  needs:\n    webmail: {login: true}\n    photo_service: {}\n"
    paths = program_with(folder, section.group(0), needs)
    for texts in sorted((paths.program / "config" / "frontend" / "i18n").glob("*.json")):
        data = json.loads(texts.read_text(encoding="utf-8"))
        data["user_secrets"]["name"] = names
        data["user_secrets"]["purpose"] = dict.fromkeys(names, "Signs in for you.")
        texts.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return paths


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    return _program(tmp_path, NAMES)


def _store(cli: Cli, user: str, secret: str = SECRET) -> Run:
    return cli(
        "edit", "user-secret", "webmail", "--login", f"{user}@example.org", "--user", user,
        stdin=f"{secret}\n",
    )  # fmt: skip


def test_the_terminal_stores_lists_and_removes_for_the_user_it_names(
    cli: Cli, paths: AppPaths
) -> None:
    assert cli("new", "user", "ada", stdin=PHRASE).code == ExitCode.SUCCESS
    assert cli("dir", "user-secret").code == ExitCode.USAGE  # the terminal is no user
    assert cli("dir", "user-secret", "--user", "ada").stdout.splitlines() == [
        "photo_service  Photo service  not stored",
        "webmail  Webmail  not stored",
    ]
    stored = _store(cli, "ada")
    assert stored.code == ExitCode.SUCCESS, stored.stderr
    assert stored.stdout.startswith("The access data webmail of ada was stored.\n")
    assert "webmail  Webmail  stored  as ada@example.org" in stored.stdout
    exported = cli("export", "user-secret", "--user", "ada")
    assert "ada@example.org" in exported.stdout
    for run in (stored, exported, cli("dir", "user-secret", "--user", "ada", "--json")):
        assert SECRET not in run.stdout + run.stderr
    with closing(live(paths.core_db)) as db:
        rows = db.execute("SELECT * FROM user_secret").fetchall()
        audited = db.execute(
            "SELECT arguments FROM audit WHERE command = 'edit_user-secret'"
        ).fetchall()
    assert len(rows) == len(audited) == 1
    assert SECRET not in repr(rows)
    assert SECRET not in repr(audited)
    assert "ada@example.org" not in repr(audited)  # who a user is elsewhere is their own matter
    planned = cli("del", "user-secret", "webmail", "--user", "ada", "--dry-run")
    assert "would be removed" in planned.stdout
    removed = cli("del", "user-secret", "webmail", "--user", "ada", "--yes")
    assert removed.code == ExitCode.SUCCESS, removed.stderr
    again = cli("del", "user-secret", "webmail", "--user", "ada", "--yes")
    assert again.code == ExitCode.INPUT


def test_wrong_input_is_refused(cli: Cli) -> None:
    assert cli("new", "user", "ada", stdin=PHRASE).code == ExitCode.SUCCESS
    for argv in (
        ("edit", "user-secret", "other", "--user", "ada"),
        ("edit", "user-secret", "webmail", "--user", "ada"),  # no login name yet
        ("edit", "user-secret", "photo_service", "--login", "ada", "--user", "ada"),
        ("edit", "user-secret", "photo_service", "--user", "nobody"),
    ):
        assert cli(*argv, stdin=f"{SECRET}\n").code == ExitCode.INPUT, argv


def test_a_deleted_user_takes_their_secrets_along(cli: Cli, paths: AppPaths) -> None:
    assert cli("new", "user", "ada", stdin=PHRASE).code == ExitCode.SUCCESS
    _store(cli, "ada")
    assert cli("del", "user", "ada", "--yes").code == ExitCode.SUCCESS
    with closing(live(paths.core_db)) as db:
        assert db.execute("SELECT count(*) FROM user_secret").fetchone() == (0,)


def test_a_secret_comes_back_with_a_restore_and_lies_in_no_backup_in_clear_text(
    cli: Cli, paths: AppPaths
) -> None:
    assert cli("new", "user", "ada", stdin=PHRASE).code == ExitCode.SUCCESS
    _store(cli, "ada")
    made = json.loads(cli("backup", "--json").stdout)
    for file in (paths.data / "backups").rglob("*"):
        assert not file.is_file() or SECRET.encode() not in file.read_bytes()
    assert cli("del", "user-secret", "webmail", "--user", "ada", "--yes").code == ExitCode.SUCCESS
    restored = cli("restore", made["name"], "--yes")
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert "webmail  Webmail  stored" in cli("dir", "user-secret", "--user", "ada").stdout


def test_an_entry_that_no_longer_decrypts_asks_to_be_stored_again(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """After a restore without the key that signs the logins (`web.backup_key` off)."""
    assert cli("new", "user", "ada", stdin=PHRASE).code == ExitCode.SUCCESS
    _store(cli, "ada")
    with closing(live(paths.core_db)) as db, db:
        db.execute("UPDATE user_secret SET sealed_secret = randomblob(60)")
    listed = cli("dir", "user-secret", "--user", "ada").stdout
    assert "no longer readable, store it again" in listed
    assert logged(events, Event.VAULT_ENTRY_UNREADABLE) == {
        "user": "ada",
        "need": "webmail",
    }
    _store(cli, "ada", "another-secret")
    assert "  stored  as ada" in cli("dir", "user-secret", "--user", "ada").stdout


def test_the_log_file_names_the_entry_but_no_login_and_no_secret(cli: Cli, paths: AppPaths) -> None:
    cli("set", "log.files", "true")
    assert cli("new", "user", "ada", stdin=PHRASE).code == ExitCode.SUCCESS
    _store(cli, "ada")
    log = "\n".join(path.read_text(encoding="utf-8") for path in paths.logs.glob("*.log"))
    assert "event=vault_entry_changed" in log
    assert "need=webmail" in log
    assert "arg_login=***" in log
    assert "ada@example.org" not in log
    assert SECRET not in log


def test_a_need_without_its_texts_or_with_a_wrong_name_stops_the_start(tmp_path: Path) -> None:
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.application import StartOptions  # noqa: PLC0415 - the start of a copy

    paths = _program(tmp_path, {"webmail": "Webmail"})
    with pytest.raises(ConfigError) as stopped:
        Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    assert "user_secrets.name.photo_service" in str(stopped.value.params)
    config = paths.program / "config" / "backend" / "app_config.yaml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("photo_service: {}", "Photo-Service: {}"),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as named:
        Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    assert named.value.params["key"] == "vault.needs.Photo-Service"


# -- the API of the web interface --------------------------------------------------------------


def _confirm(browser: Web) -> None:
    answer = browser.call("/api/v1/confirmation", {"password": PASSWORD})
    assert answer.status_code == 204


def _delete(browser: Web, **query: str) -> Response:
    return browser.client.delete(
        f"/api/v1/del/user-secret?{urlencode({**query, 'confirm': 'true'})}",
        HTTP_X_CSRFTOKEN=browser.token(),
    )


def test_a_signed_in_user_stores_their_own_after_their_password(web: WebFactory) -> None:
    anna = web(accounts=("anna", "ben"))
    ben = anna.browser()
    assert anna.sign_in("anna").status_code == 200
    assert ben.sign_in("ben").status_code == 200
    body = {"name": "webmail", "login": "ben@example.org", "secret": SECRET}
    assert ben.call("/api/v1/edit/user-secret", body).status_code == 403  # not confirmed yet
    _confirm(ben)
    stored = ben.call("/api/v1/edit/user-secret", body)
    assert stored.status_code == 200, stored.content
    assert SECRET not in stored.content.decode()
    listed = ben.client.get("/api/v1/dir/user-secret").json()
    assert [(s["name"], s["state"], s["login"]) for s in listed["secrets"]] == [
        ("photo_service", "missing", None),
        ("webmail", "stored", "ben@example.org"),
    ]
    # An administrator neither sees nor changes it.
    _confirm(anna)
    assert anna.client.get("/api/v1/dir/user-secret").json()["user"] == "anna"
    other = anna.client.get("/api/v1/dir/user-secret?user=ben")
    assert (other.status_code, "ben@example.org" in other.content.decode()) == (403, False)
    export = anna.call("/api/v1/export/user-secret", {"user": "ben"}).json()["job"]
    anna.wait()
    refused = anna.client.get(f"/api/v1/type/job?job={export}").json()
    assert (refused["result"], refused["error"] is None) == (None, False), refused
    # What ben entered masks no line of her requests, which would confirm a guess (LOG-11).
    assert SECRET not in anna.site.parts.registry.values()
    stolen = anna.call("/api/v1/edit/user-secret", {**body, "user": "ben"})
    assert stolen.status_code == 403, stolen.content
    assert _delete(anna, name="webmail", user="ben").status_code == 403
    assert _delete(ben, name="webmail").status_code == 200


def test_a_module_of_the_program_opens_the_entry_of_the_user_it_runs_for(
    cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The program's own modules get the vault with their other parts (ARC-03)."""
    from app import wiring  # noqa: PLC0415 - replaced below

    handed: list[ProjectParts] = []
    monkeypatch.setattr(wiring, "WIRINGS", (*wiring.WIRINGS, handed.append))
    for user in ("ada", "ben"):
        assert cli("new", "user", user, stdin=PHRASE).code == ExitCode.SUCCESS
    _store(cli, "ada")
    vault = handed[-1].vault
    ada = Requester("ada", "read", frozenset())
    assert vault.open(ada, "webmail") == OpenedSecret("ada@example.org", SECRET)
    # A call to a service over HTTP signs in as this user, with the address all users share (UI-20).
    asked: list[str] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        asked.append(request.headers["Authorization"])
        return httpx2.Response(200, json=[])

    shared = Reach("webmail", "https://mail.example/", "none", None, None, 10)
    opened = vault.open(ada, "webmail")
    caller_of(
        replace(shared, auth="basic", secret=f"{opened.login}:{opened.secret}"),
        transport=httpx2.MockTransport(answer),
        resolve=lambda _host, _port: ("10.0.0.3",),
    ).call("GET", "messages")
    signed = base64.b64encode(f"ada@example.org:{SECRET}".encode()).decode()
    assert asked == [f"Basic {signed}"]
    with pytest.raises(DomainError) as nothing:
        vault.open(Requester("ben", "admin"), "webmail")
    assert nothing.value.message_key == "user_secret_missing"
