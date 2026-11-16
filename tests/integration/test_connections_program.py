"""Connections and webhooks through the wired program (UI-20, block external-connections).

The program here needs one service, `home_assistant`, as a program built with the block would.
Its address is `localhost`: the one way refuses it after resolving, so that no test reaches a
network, and the refusal is what the commands and the status show.
"""

import contextlib
import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run, program_with

type Cli = Callable[..., Run]

NEED = (
    "  needs:\n"
    '    home_assistant: {purpose: "switches the lights", auth: [bearer, none], probe: "api/"}'
)
NAMES = {"en": "Home Assistant", "de": "Home Assistant"}
TOKEN = "geheim-token-4711"


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    """The program with one need and its name on the status page."""
    paths = program_with(tmp_path, "  needs: {}", NEED)
    for language, name in NAMES.items():
        texts = paths.program / "config" / "frontend" / "i18n" / f"{language}.json"
        data = json.loads(texts.read_text(encoding="utf-8"))
        data["status"]["connection_name"]["home_assistant"] = name
        texts.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return paths


def _set_up(cli: Cli) -> None:
    edited = cli("edit", "connection", "home_assistant", "--url", "http://localhost:8123/api/")
    assert edited.code == ExitCode.SUCCESS, edited.stderr
    secret = cli("edit", "connection-secret", "home_assistant", stdin=f"{TOKEN}\n")
    assert secret.code == ExitCode.SUCCESS, secret.stderr


def test_a_need_is_listed_until_an_administrator_sets_it_up(cli: Cli) -> None:
    listed = cli("dir", "connection")
    assert listed.stdout.splitlines() == ["home_assistant  not set up"]
    edited = cli("edit", "connection", "home_assistant", "--url", "http://localhost:8123/api/")
    assert edited.stdout.splitlines()[0] == "The connection home_assistant was set."
    assert "secret missing" in edited.stdout
    assert "without TLS" in edited.stdout
    shown = json.loads(cli("dir", "connection", "--json").stdout)
    (connection,) = shown["connections"]
    assert (connection["auth"], connection["secret"], connection["set_up"]) == (
        "bearer",
        "missing",
        True,
    )


def test_the_secret_is_kept_encrypted_and_never_shown(cli: Cli, paths: AppPaths) -> None:
    _set_up(cli)
    listed = cli("dir", "connection").stdout
    assert "secret set in the app" in listed
    assert TOKEN not in listed
    assert TOKEN.encode() not in paths.core_db.read_bytes()
    with contextlib.closing(sqlite3.connect(paths.core_db)) as db:
        audited = db.execute(
            "SELECT arguments FROM audit WHERE command = 'edit_connection-secret'"
        ).fetchall()
    assert audited
    assert TOKEN not in json.dumps(audited)


def test_a_secret_the_program_cannot_decrypt_is_shown_as_such(cli: Cli, paths: AppPaths) -> None:
    """After a restore without the backup's key: set, but unreadable, and not ready."""
    _set_up(cli)
    with contextlib.closing(sqlite3.connect(paths.core_db)) as db, db:
        db.execute("UPDATE connection SET sealed_secret = randomblob(60)")
    listed = cli("dir", "connection").stdout
    assert "secret set in the app, but unreadable: set it again" in listed
    (connection,) = json.loads(cli("dir", "connection", "--json").stdout)["connections"]
    assert connection["secret"] == "unreadable"


def test_the_docker_secret_wins(cli: Cli, paths: AppPaths) -> None:
    _set_up(cli)
    (paths.secrets / "connection_home_assistant").write_text("from-docker\n", encoding="utf-8")
    assert "secret from Docker" in cli("dir", "connection").stdout


def test_type_connection_and_the_status_say_the_service_does_not_answer(cli: Cli) -> None:
    _set_up(cli)
    checked = cli("type", "connection", "home_assistant")
    assert checked.code == ExitCode.SUCCESS, checked.stderr
    assert "may not call this host" in checked.stdout
    assert "Ways to sign in: bearer token" in checked.stdout
    status = json.loads(cli("status", "--json").stdout)
    (connection,) = [c for c in status["connections"] if c["name"] == "home_assistant"]
    assert (connection["configured"], connection["reachable"]) == (True, False)


def test_wrong_input_is_refused(cli: Cli) -> None:
    unknown = cli("edit", "connection", "router", "--url", "http://router.lan/")
    assert unknown.code == ExitCode.INPUT
    first = cli("edit", "connection", "home_assistant")
    assert (first.code, "--url" in first.stderr) == (ExitCode.INPUT, True)
    loopback = cli("edit", "connection", "home_assistant", "--url", "http://127.0.0.1/")
    assert loopback.code == ExitCode.INPUT
    way = cli("edit", "connection", "home_assistant", "--url", "http://ha.lan/", "--auth", "basic")
    assert way.code == ExitCode.INPUT


def test_del_connection_forgets_it(cli: Cli) -> None:
    _set_up(cli)
    assert cli("del", "connection", "home_assistant", "--yes").code == ExitCode.SUCCESS
    assert cli("dir", "connection").stdout.splitlines() == ["home_assistant  not set up"]


def test_a_need_without_its_status_text_stops_the_start(tmp_path: Path) -> None:
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.application import StartOptions  # noqa: PLC0415
    from app.kernel.errors import ConfigError  # noqa: PLC0415

    paths = program_with(tmp_path, "  needs: {}", NEED)
    with pytest.raises(ConfigError) as stopped:
        Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    assert "status.connection_name.home_assistant" in str(stopped.value.params)


def test_a_webhook_is_created_tested_shown_and_deleted(cli: Cli) -> None:
    made = cli(
        "new", "webhook", "n8n", "--url", "http://localhost/hook", "--events", "job_finished"
    )
    assert made.code == ExitCode.SUCCESS, made.stderr
    lines = made.stdout.splitlines()
    assert lines[0] == "The webhook n8n was created."
    secret = lines[3].strip()
    assert secret.startswith("whsec_")
    listed = cli("dir", "webhook").stdout
    assert "n8n  http://localhost/hook  job_finished" in listed
    assert secret not in listed
    assert "Events a webhook may get:" in listed
    tested = cli("run", "webhook", "n8n")
    assert tested.code == ExitCode.SUCCESS, tested.stderr
    shown = cli("type", "webhook", "n8n").stdout
    assert "webhook_test  waiting  1 tries" in shown
    refused = cli("new", "webhook", "x", "--url", "http://localhost/", "--events", "secret_read")
    assert refused.code == ExitCode.INPUT
    assert cli("del", "webhook", "n8n", "--yes").code == ExitCode.SUCCESS
    assert "There are no webhooks." in cli("dir", "webhook").stdout


def test_an_offered_event_is_spooled_for_the_worker(cli: Cli, paths: AppPaths) -> None:
    assert cli("backup").code == ExitCode.SUCCESS
    spooled = list((paths.config / "program" / "connections" / "spool").glob("*.json"))
    events = [json.loads(path.read_text(encoding="utf-8"))["event"] for path in spooled]
    assert "backup_created" in events
