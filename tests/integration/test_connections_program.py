"""Connections and webhooks through the wired program (UI-20).

The program here needs one service, `home_assistant`, as a program built with the block would.
Its address is `localhost`: the one way refuses it after resolving, so that no test reaches a
network, and the refusal is what the commands and the status show.
"""

import contextlib
import hashlib  # aquarium:block example
import io
import json
import re
import tempfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

import file_servers
from app.entrypoints.web.metrics import _connections
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.system import ConnectionStatus
from conftest import ROOT, Run, program_with
from databases import live

type Cli = Callable[..., Run]

NEED = (
    "  needs:\n"
    '    home_assistant: {purpose: "switches the lights", auth: [bearer, none], probe: "api/"}'
)
TOKEN = "geheim-token-4711"
# The needs of the connections in app_config.yaml, empty in the template and the project's own
# services in a program; with the section's head, since other sections have needs as well.
_NEEDS = re.compile(
    r"(^connections:\n(?:  #[^\n]*\n)*)  needs:[^\n]*(?:\n {4}[^\n]*)*", re.MULTILINE
)


def _program_with_needs(folder: Path, needs: str) -> AppPaths:
    """A copy of the program whose needs are only `needs`, whatever needs the program has."""
    config = (ROOT / "config" / "backend" / "app_config.yaml").read_text(encoding="utf-8")
    entry = _NEEDS.search(config)
    assert entry is not None
    return program_with(folder, entry.group(0), entry.group(1) + needs)


def _name_needs(paths: AppPaths, names: dict[str, str]) -> None:
    """Names the needs on the status page in every language the program has.

    A program without the external database names no need yet: the block external-db brings the
    first name.
    """
    for texts in sorted((paths.program / "config" / "frontend" / "i18n").glob("*.json")):
        data = json.loads(texts.read_text(encoding="utf-8"))
        data["status"].setdefault("connection_name", {}).update(names)
        texts.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    """The program with one need and its name on the status page."""
    paths = _program_with_needs(tmp_path, NEED)
    _name_needs(paths, {"home_assistant": "Home Assistant"})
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
    with contextlib.closing(live(paths.core_db)) as db:
        audited = db.execute(
            "SELECT arguments FROM audit WHERE command = 'edit_connection-secret'"
        ).fetchall()
    assert audited
    assert TOKEN not in json.dumps(audited)


def test_a_secret_the_program_cannot_decrypt_is_shown_as_such(cli: Cli, paths: AppPaths) -> None:
    """After a restore without the backup's key: set, but unreadable, and not ready."""
    _set_up(cli)
    with contextlib.closing(live(paths.core_db)) as db, db:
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


def test_a_companion_service_may_take_ten_minutes_and_no_more(cli: Cli, paths: AppPaths) -> None:
    """UI-20: the domain and the table both allow 600 seconds, the time a model may compute."""
    long = cli(
        "edit", "connection", "home_assistant", "--url", "http://ha.lan/", "--timeout", "600"
    )
    assert long.code == ExitCode.SUCCESS, long.stderr
    with contextlib.closing(live(paths.core_db)) as connection:
        stored = connection.execute("SELECT timeout_seconds FROM connection").fetchone()
    assert stored == (600,)
    longer = cli("edit", "connection", "home_assistant", "--timeout", "601")
    assert longer.code == ExitCode.INPUT


def test_del_connection_forgets_it(cli: Cli) -> None:
    _set_up(cli)
    assert cli("del", "connection", "home_assistant", "--yes").code == ExitCode.SUCCESS
    assert cli("dir", "connection").stdout.splitlines() == ["home_assistant  not set up"]


def test_a_need_without_its_status_text_stops_the_start(tmp_path: Path) -> None:
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.application import StartOptions  # noqa: PLC0415 - the start of a copy
    from app.kernel.errors import ConfigError  # noqa: PLC0415 - the start of a copy

    paths = _program_with_needs(tmp_path, NEED)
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
    assert "webhook_test  waiting  1 try" in shown
    refused = cli("new", "webhook", "x", "--url", "http://localhost/", "--events", "secret_read")
    assert refused.code == ExitCode.INPUT
    assert cli("del", "webhook", "n8n", "--yes").code == ExitCode.SUCCESS
    assert "There are no webhooks." in cli("dir", "webhook").stdout


def test_an_offered_event_waits_for_the_worker(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    assert cli("backup").code == ExitCode.SUCCESS
    with closing(live(paths.core_db)) as core:
        events = [row[0] for row in core.execute("SELECT event FROM webhook_event ORDER BY id")]
    assert "backup_created" in events


def _multiple_program(tmp_path: Path) -> tuple[AppPaths, Cli]:

    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.application import Terminal  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.cli.run import main  # noqa: PLC0415 - the start of a copy

    needs = (
        "  needs:\n"
        '    home_assistant: {purpose: "switches the lights", auth: [bearer, none],'
        ' probe: "api/"}\n'
        '    weather: {purpose: "fetches the weather reports", auth: [none, bearer],'
        ' probe: "", multiple: true}'
    )
    paths = _program_with_needs(tmp_path, needs)
    _name_needs(paths, {"home_assistant": "Home Assistant", "weather": "Weather"})

    def cli(*args: str, stdin: str = "") -> Run:
        stdout, stderr = io.StringIO(), io.StringIO()
        code = main(list(args), Bootstrap(paths, {}), Terminal(io.StringIO(stdin), stdout, stderr))
        return Run(code, stdout.getvalue(), stderr.getvalue())

    return paths, cli


def test_multiple_need_instances_work_through_cli_and_secrets(tmp_path: Path) -> None:
    """UI-20: administrators create, list, filter, secret-set and delete named instances."""
    paths, cli = _multiple_program(tmp_path)
    listed = cli("dir", "connection")
    assert listed.code == ExitCode.SUCCESS, listed.stderr
    assert "home_assistant  not set up" in listed.stdout
    assert "Needs that accept named connections: weather" in listed.stdout

    sp = cli(
        "new",
        "connection",
        "station_b",
        "--need",
        "weather",
        "--url",
        "http://localhost:9001/",
        "--auth",
        "none",
    )
    assert (sp.code, "The connection station_b was created." in sp.stdout) == (
        ExitCode.SUCCESS,
        True,
    )
    station_c = cli(
        "new",
        "connection",
        "station_c",
        "--need",
        "weather",
        "--url",
        "http://localhost:9002/",
        "--auth",
        "bearer",
    )
    assert station_c.code == ExitCode.SUCCESS, station_c.stderr
    (paths.secrets / "connection_station_c").write_text(
        "station-c-docker-secret\n", encoding="utf-8"
    )
    filtered = json.loads(cli("dir", "connection", "--need", "weather", "--json").stdout)
    rows = [(c["name"], c["need"], c["multiple"], c["secret"]) for c in filtered["connections"]]
    assert rows == [
        ("station_b", "weather", True, "none"),
        ("station_c", "weather", True, "docker"),
    ]
    assert [n["name"] for n in filtered["offer"]["needs"]] == ["weather"]

    assert (
        cli("new", "connection", "ha2", "--need", "home_assistant", "--url", "http://ha.lan/").code
        == ExitCode.INPUT
    )
    assert (
        cli(
            "new", "connection", "station_c", "--need", "weather", "--url", "http://localhost:9003/"
        ).code
        == ExitCode.INPUT
    )

    deleted = cli("del", "connection", "station_b", "--yes")
    assert (deleted.code, "The connection station_b was deleted." in deleted.stdout) == (
        ExitCode.SUCCESS,
        True,
    )
    remaining = json.loads(cli("dir", "connection", "--need", "weather", "--json").stdout)
    assert [c["name"] for c in remaining["connections"]] == ["station_c"]


def test_multiple_need_instances_appear_in_status_and_metrics(tmp_path: Path) -> None:
    """UI-20: status and /metrics report each named instance and an unconfigured multiple need."""

    paths, cli = _multiple_program(tmp_path)
    status_before = cli("status")
    assert status_before.code == ExitCode.SUCCESS, status_before.stderr
    assert "Weather: none set up" in status_before.stdout

    assert (
        cli(
            "new",
            "connection",
            "station_b",
            "--need",
            "weather",
            "--url",
            "http://localhost:9001/",
            "--auth",
            "none",
        ).code
        == ExitCode.SUCCESS
    )
    assert (
        cli(
            "new",
            "connection",
            "station_c",
            "--need",
            "weather",
            "--url",
            "http://localhost:9002/",
            "--auth",
            "bearer",
        ).code
        == ExitCode.SUCCESS
    )
    (paths.secrets / "connection_station_c").write_text(
        "station-c-docker-secret\n", encoding="utf-8"
    )

    checked = cli("type", "connection", "station_b")
    assert (checked.code, "may not call this host" in checked.stdout) == (ExitCode.SUCCESS, True)
    status_after = cli("status")
    assert "station_c (Weather)" in status_after.stdout
    assert "station_b (Weather)" in status_after.stdout
    status_json = json.loads(cli("status", "--json").stdout)
    by_name = {c["name"]: c for c in status_json["connections"]}
    assert (by_name["station_c"]["need"], by_name["station_b"]["need"]) == ("weather", "weather")

    metric_lines = list(
        _connections(
            "aquarium",
            tuple(
                ConnectionStatus(
                    c["name"],
                    c["target"],
                    configured=c["configured"],
                    reachable=c["reachable"],
                    seconds=c["seconds"],
                    need=c["need"],
                )
                for c in status_json["connections"]
            ),
        )
    )
    assert 'aquarium_connection_up{name="station_c"} 0' in metric_lines
    assert 'aquarium_connection_up{name="station_b"} 0' in metric_lines


# A remote area: an entry of `external_paths` names a connection to a file server (DAT-01).
SCANS = (
    "  needs:\n"
    '    scans: {purpose: "keeps the scans", auth: [password, key], probe: "", kind: sftp}\n'
    '    home_assistant: {purpose: "switches the lights", auth: [bearer], probe: "api/"}'
)
HOST_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHNDUHDhftD11sLfzA3msu0la178O8JmXcm4C3GwsopA"


def _remote_program(tmp_path: Path, entry: str, kind: str = "sftp") -> tuple[AppPaths, Cli]:
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.application import Terminal  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.cli.run import main  # noqa: PLC0415 - the start of a copy

    needs = SCANS
    if kind == "webdav":
        needs = needs.replace("[password, key]", "[basic]").replace("kind: sftp", "kind: webdav")
    paths = _program_with_needs(tmp_path, needs)
    config = paths.program / "config" / "backend" / "app_config.yaml"
    text = config.read_text(encoding="utf-8")
    config.write_text(
        text.replace("external_paths: {}", f"external_paths:\n{entry}"), encoding="utf-8"
    )
    _name_needs(paths, {"scans": "Scans", "home_assistant": "Home Assistant"})

    def cli(*args: str, stdin: str = "", environ: dict[str, str] | None = None) -> Run:
        stdout, stderr = io.StringIO(), io.StringIO()
        terminal = Terminal(io.StringIO(stdin), stdout, stderr)
        code = main(list(args), Bootstrap(paths, environ or {}), terminal)
        return Run(code, stdout.getvalue(), stderr.getvalue())

    return paths, cli


def test_a_remote_area_is_set_up_as_a_connection_and_never_lies_in_the_container(
    tmp_path: Path,
) -> None:
    entry = (
        "  scans: {path: /mnt/scans, read_only: false, purpose: scans,"
        " connection: scans, folder: inbox}"
    )
    paths, cli = _remote_program(tmp_path, entry)
    status = json.loads(cli("status", "--json").stdout)
    (volume,) = [v for v in status["volumes"] if v["name"] == "scans"]
    assert (volume["files"]["reach"], volume["free_bytes"], volume["writable"]) == (
        "remote",
        None,
        False,
    )
    assert (volume["files"]["free_space"], volume["files"]["set_times"]) == (True, True)
    assert not Path("/mnt/scans").exists()
    edited = cli("edit", "connection", "scans", "--url", "sftp://aquarium@localhost/scans")
    assert edited.code == ExitCode.SUCCESS, edited.stderr
    assert "host key missing" in edited.stdout
    https = cli("edit", "connection", "scans", "--url", "https://nas.lan/scans")
    assert https.code == ExitCode.INPUT
    pinned = cli("edit", "connection", "scans", "--host-key", HOST_KEY)
    assert pinned.code == ExitCode.SUCCESS, pinned.stderr
    assert "host key missing" not in pinned.stdout
    (shown,) = [
        c
        for c in json.loads(cli("dir", "connection", "--json").stdout)["connections"]
        if c["name"] == "scans"
    ]
    assert (shown["kind"], shown["host_key"]) == ("sftp", HOST_KEY)
    moved = cli("edit", "connection", "scans", "--url", "sftp://aquarium@other.lan/scans")
    assert "host key missing" in moved.stdout  # another server: its key is not this one's
    wrong = cli("edit", "connection", "home_assistant", "--host-key", HOST_KEY)
    assert wrong.code == ExitCode.INPUT
    broken = cli("edit", "connection", "scans", "--host-key", "ssh-ed25519 AAAAC3Nza")
    assert broken.code == ExitCode.INPUT
    assert "host key of scans is not valid" in broken.stderr
    keyed = cli("edit", "connection", "scans", "--auth", "key")
    assert keyed.code == ExitCode.SUCCESS, keyed.stderr
    secret = cli("edit", "connection-secret", "scans", stdin="-----BEGIN OPENSSH\n")
    assert (secret.code, "Docker secret connection_scans" in secret.stderr) == (
        ExitCode.INPUT,
        True,
    )
    assert paths.data.is_dir()


@pytest.mark.parametrize("server", file_servers.SERVERS)
def test_the_program_reaches_a_remote_area_on_a_real_server(tmp_path: Path, server: str) -> None:
    """Set up as an administrator does it; in the image tests through tests/e2e/storage."""
    folder = Path(tempfile.mkdtemp(prefix="program-", dir=file_servers.served()))
    reach = file_servers.reach(server)
    entry = (
        "  scans: {path: /mnt/scans, read_only: false, purpose: scans,"
        f" connection: scans, folder: {folder.name}}}"
    )
    paths, cli = _remote_program(tmp_path, entry, reach.kind)
    (paths.secrets / "connection_scans").write_text(reach.secret or "", encoding="utf-8")
    edited = cli("edit", "connection", "scans", "--url", reach.base_url, "--auth", reach.auth)
    assert edited.code == ExitCode.SUCCESS, edited.stderr
    if reach.host_key is not None:
        pinned = cli("edit", "connection", "scans", "--host-key", reach.host_key)
        assert pinned.code == ExitCode.SUCCESS, pinned.stderr
    status = json.loads(cli("status", "--json").stdout)
    (connection,) = [c for c in status["connections"] if c["name"] == "scans"]
    assert (connection["configured"], connection["reachable"]) == (True, True), connection
    (volume,) = [v for v in status["volumes"] if v["name"] == "scans"]
    assert (volume["files"]["reach"], volume["writable"]) == ("remote", True)
    assert (volume["free_bytes"] > 0) is volume["files"]["free_space"]
    assert not Path("/mnt/scans").exists()


# aquarium:begin block example
@pytest.mark.parametrize("executor", ["thread", "process"])
@pytest.mark.parametrize("server", file_servers.SERVERS)
def test_a_tool_of_a_job_reads_a_remote_area_on_a_real_server(
    tmp_path: Path, server: str, executor: str
) -> None:
    """SEC-02: `sha256sum` gets local copies, in the threads and the processes of a job."""
    folder = Path(tempfile.mkdtemp(prefix="tool-", dir=file_servers.served()))
    reach = file_servers.reach(server)
    entry = (
        "  scans: {path: /mnt/scans, read_only: false, purpose: scans,"
        f" connection: scans, folder: {folder.name}}}"
    )
    paths, cli = _remote_program(tmp_path, entry, reach.kind)
    (paths.secrets / "connection_scans").write_text(reach.secret or "", encoding="utf-8")
    more = ("--host-key", reach.host_key) if reach.host_key is not None else ()
    for values in (("--url", reach.base_url, "--auth", reach.auth), more):
        if values:
            edited = cli("edit", "connection", "scans", *values)
            assert edited.code == ExitCode.SUCCESS, edited.stderr
    (folder / "a b.txt").write_bytes(b"abc")
    run = cli("run", "checksum", "/mnt/scans", "--yes", environ={"JOBS_EXECUTOR": executor})
    assert run.code == ExitCode.SUCCESS, run.stderr
    line = (folder / "a b.txt.sha256").read_text(encoding="utf-8")
    assert line == f"{hashlib.sha256(b'abc').hexdigest()}  a b.txt\n"
    assert not Path("/mnt/scans").exists()


# aquarium:end block example


@pytest.mark.parametrize(
    ("entry", "key"),
    [
        (
            "  scans: {path: /mnt/scans, read_only: true, purpose: s, connection: home_assistant}",
            "external_paths.scans.connection",
        ),
        (
            "  scans: {path: /mnt/scans, read_only: true, purpose: s, connection: nas}",
            "external_paths.scans.connection",
        ),
        (
            "  scans: {path: /mnt/scans, read_only: true, purpose: s, folder: inbox}",
            "external_paths.scans.folder",
        ),
    ],
)
def test_an_entry_that_names_no_file_server_stops_the_start(
    tmp_path: Path, entry: str, key: str
) -> None:
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the start of a copy
    from app.entrypoints.application import StartOptions  # noqa: PLC0415 - the start of a copy
    from app.kernel.errors import ConfigError  # noqa: PLC0415 - the start of a copy

    paths, _ = _remote_program(tmp_path, entry)
    with pytest.raises(ConfigError) as stopped:
        Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    assert stopped.value.params["key"] == key
