"""`serve` (UI-02, CTR-15): instance lock, setup code, measured workers, the supervised children.

The supervisor and the preparing child are replaced here;
variants/reef/tests/unit/entrypoints/web/test_supervisor.py runs real child processes.
"""

import itertools
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, cast
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

import granian
import pytest
from granian.cli import OctalIntType

from app import processes
from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.application import Application, StartOptions, Terminal
from app.entrypoints.cli.calls import CALLS_VARIABLE
from app.entrypoints.web import granian_log, serve
from app.entrypoints.web.serve import (
    WebServer,
    forget_setup_code,
    granian_command,
    mcp_command,  # aquarium:block external-access
    prepare_command,
    prepare_run_folders,
    read_setup_code,
    run_to_end,
    steward_command,
    worker_command,
)
from app.entrypoints.web.site import Site
from app.entrypoints.web.steward_state import STEWARD_VARIABLE
from app.entrypoints.web.supervisor import Child, Supervisor
from app.kernel.errors import BlockedError, UpdateFailedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.kernel.requester import TERMINAL
from app.modules.system.adapters.machine import ServeProbe
from app.platform import capacity, locks, watched
from app.platform.document_writer import SCRIBE_VARIABLE  # aquarium:variant reef
from app.platform.memory_regulator import rack_most  # aquarium:part rack-cache
from app.platform.serve_state import state_path
from app.platform.watcher_state import WatcherState
from app.platform.watcher_state import state_file as watcher_state_file
from app.processes import every_minute
from conftest import logged

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

# The stand-ins of the watcher a test started, with their environment.
STARTED: list[tuple[subprocess.Popen[bytes], dict[str, str]]] = []


@pytest.fixture(autouse=True)
def _watchers_end() -> Iterator[None]:
    """Ends the stand-ins of the watcher; the supervisor of these tests ends nothing."""
    yield
    while STARTED:
        process, _ = STARTED.pop()
        process.kill()
        process.wait()


def _answer(_environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
    start_response("200 OK", [])
    return [b""]


class FakeInterface:
    """A framework that answers every request alike."""

    def __init__(self) -> None:
        self.sites: list[Site] = []

    def application(self, web: Site) -> WSGIApplication:
        self.sites.append(web)
        return _answer


def _program(paths: AppPaths, **web: Any) -> Application:
    app = Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    return replace(app, settings=replace(app.settings, web=replace(app.settings.web, **web)))


def _server(
    app: Application,
    interface: FakeInterface | None = None,
    *,
    cores: int = 3,
    healthy: bool = True,
    prepared: int | None = None,
) -> tuple[WebServer, list[Supervisor], list[tuple[Sequence[str], Mapping[str, str]]]]:
    """A `serve` whose supervisor returns at once; the preparing child runs in this process."""
    supervisors: list[Supervisor] = []
    children: list[tuple[Sequence[str], Mapping[str, str]]] = []
    forbidden: list[str] = []
    session = app.sessions["serve"]
    assert isinstance(session, WebServer)

    def supervise(supervisor: Supervisor) -> bool:
        supervisors.append(supervisor)
        return healthy

    def run_child(command: Sequence[str], environ: Mapping[str, str]) -> int:
        children.append((command, environ))
        if prepared is not None:
            return prepared
        server.prepare(app)
        return 0

    server = WebServer(
        session.parts,
        interface or FakeInterface(),
        supervise=supervise,
        cores=lambda: (cores, "300000 100000"),
        memory=lambda: capacity.Memory(1024**3, 4 * 1024**3),
        port=9123,
        mcp_port=9124,  # aquarium:block external-access
        run_child=run_child,
        start_child=_watcher_started(app.paths, forbidden),
        forbid=forbidden.append,
    )
    return server, supervisors, children


def _watcher_started(
    paths: AppPaths, forbidden: list[str]
) -> Callable[..., subprocess.Popen[bytes]]:
    """Starts a stand-in for the watcher that wrote its state, as the real one does at once."""

    def start(command: Sequence[str], environ: Mapping[str, str]) -> subprocess.Popen[bytes]:
        assert list(command) == serve.watcher_command()
        assert forbidden, "serve forbids itself every database before it starts any child"
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        paths.watcher.mkdir(parents=True, exist_ok=True)
        WatcherState(pid=process.pid).write(watcher_state_file(paths.watcher))
        STARTED.append((process, dict(environ)))
        return process

    return start


def _serve(
    app: Application,
    interface: FakeInterface | None = None,
    *,
    cores: int = 3,
    healthy: bool = True,
) -> tuple[ExitCode, list[Supervisor]]:
    server, supervisors, _ = _server(app, interface, cores=cores, healthy=healthy)
    return server(app, Terminal(), ()), supervisors


# aquarium:begin variant reef
def test_serve_runs_the_scribe_of_the_documents_after_the_command_lines_steward(
    paths: AppPaths,
) -> None:
    """DAT-07: every child writes the documents through it; it ends for a restore's switch."""
    code, (supervisor,) = _serve(_program(paths), cores=3)
    assert code == ExitCode.SUCCESS
    scribe = supervisor.children[2]
    assert scribe.name == "scribe"
    assert list(scribe.command()) == [sys.executable, "-m", "app.scribing"]
    assert (scribe.socket, scribe.database) == (paths.sockets / "scribe.sock", True)
    assert supervisor.environ[SCRIBE_VARIABLE] == str(paths.sockets / "scribe.sock")


# aquarium:end variant reef


def _shared_children(supervisor: Supervisor) -> list[Child]:
    """The children every variant has; the variant's own have a test of their own."""
    own = [
        "scribe",  # aquarium:variant reef
    ]
    return [child for child in supervisor.children if child.name not in own]


def _web_started(events: pytest.LogCaptureFixture) -> dict[str, object]:
    """What `web_started` logged, without what is measured here and has a test of its own."""
    started = logged(events, Event.WEB_STARTED)
    # aquarium:begin part rack-cache
    started = {k: v for k, v in started.items() if k not in {"cache_tmpfs", "rack_cache_most"}}
    # aquarium:end part rack-cache
    return started


def test_serve_measures_the_cores_and_supervises_the_web_and_the_worker(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    code, (supervisor,) = _serve(_program(paths), cores=3)
    assert code == ExitCode.SUCCESS
    assert _web_started(events) == {
        "port": 9123,
        "mcp_port": 9124,  # aquarium:block external-access
        "cores": 3,
        "quota": "300000 100000",
        "workers": 2,
        "most_workers": 3,
        "threads": 32,
        "steward_requests": 51,  # 10% of 4 GiB, a whole body of 8 MiB each
        "mcp_steward_requests": 12,  # aquarium:block external-access
    }
    assert logged(events, Event.WEB_STOPPED) == {}
    # The watcher first, started before the migrations, then the command line's steward: the
    # worker process announces its jobs there.
    watcher, cli_steward, *children = _shared_children(supervisor)
    assert watcher.name == "watcher"
    assert list(watcher.command()) == [sys.executable, "-m", "app.watching"]
    ((started, environ),) = STARTED
    assert started.poll() is not None  # serve ends it at its end, as the supervisor would
    assert environ[watched.WATCHED_VARIABLE] == "1"  # every child registers itself
    assert supervisor._watcher_file == watcher_state_file(paths.watcher)
    assert cli_steward.name == "steward-cli"
    calls = list(cli_steward.command())
    assert calls[calls.index("--uds") + 1] == str(paths.sockets / "steward-cli.sock")
    assert calls[-1] == "app.stewards:steward_cli"
    assert supervisor.environ[CALLS_VARIABLE] == str(paths.sockets / "steward-cli.sock")
    names = [child.name for child in children]
    # Two web workers first; the regulator adds more by the load (platform/regulator.py).
    assert names[:3] == ["web-1", "web-2", "worker"]
    assert names[3:-1] == ["mcp", "steward-mcp"]  # aquarium:block external-access
    assert names[-1] == "steward"  # last: the listener once the workers are there
    assert [child.web for child in children[:2]] == [1, 2]
    assert supervisor.workers == 2
    assert paths_from(supervisor.environ) == replace(paths, external={})
    # One state file per config volume, so that two programs never read each other's state.
    assert supervisor.state_file == state_path(paths.config)
    assert (supervisor.facts.port, supervisor.facts.cores, supervisor.facts.quota) == (
        9123,
        3,
        "300000 100000",
    )
    web = dict(itertools.pairwise(children[0].command()))
    assert web["--uds"] == str(paths.sockets / "1.sock")
    steward = list(supervisor.children[-1].command())
    assert steward[steward.index("--port") + 1] == "9123"
    assert steward[-1] == "app.stewards:steward_web"
    # aquarium:begin block external-access
    # MCP's Granian on its socket, its steward on the port of MCP.
    assert str(paths.sockets / "mcp.sock") in children[3].command()
    mcp_steward = list(children[4].command())
    assert mcp_steward[mcp_steward.index("--port") + 1] == "9124"
    assert mcp_steward[-1] == "app.stewards:steward_mcp"
    assert mcp_steward[mcp_steward.index("--backpressure") + 1] == "12"  # 2.5% of 4 GiB
    # aquarium:end block external-access
    # The steward's settings: the threads of a worker, its short requests and the log.
    settings = json.loads(supervisor.environ[STEWARD_VARIABLE])
    assert (settings["threads"], settings["short"]) == (32, 4)
    assert settings["log"]["level"] in {"debug", "info", "warning", "error", "critical"}
    assert "memory_stage" in settings["events"]  # what a webhook may get (UI-20)
    # The folders of the sockets, the running requests and the steward, the program's alone.
    for folder in (paths.sockets, paths.in_flight, paths.steward):
        assert folder.stat().st_mode & 0o777 == 0o770


@pytest.mark.parametrize(("cores", "most"), [(1, 2), (2, 2), (3, 3), (4, 4), (16, 16)])
def test_the_web_starts_with_two_workers_and_may_grow_to_one_per_core(
    paths: AppPaths, cores: int, most: int
) -> None:
    _, (supervisor,) = _serve(_program(paths), cores=cores)
    assert supervisor.workers == 2
    assert supervisor.facts.workers_by_cores == most
    # A new web worker has its own Granian on its own socket, and the steward's counts tell the
    # supervisor what is open at one it drains.
    assert supervisor._web is not None
    added = supervisor._web(7)
    assert (added.name, added.web, added.socket) == ("web-7", 7, paths.sockets / "7.sock")
    assert supervisor._steward_counts == paths.steward / "web-counts.json"


def test_a_short_lived_child_prepares_django_before_the_others_start(paths: AppPaths) -> None:
    app = _program(paths)
    server, supervisors, children = _server(app)
    assert server(app, Terminal(), ()) == ExitCode.SUCCESS
    assert not state_path(paths.config).exists()  # gone once serve ended
    ((command, environ),) = children
    assert command == prepare_command() == [sys.executable, "-m", "app.processes", "prepare"]
    assert paths_from(environ) == replace(paths, external={})
    assert len(supervisors) == 1


@pytest.mark.parametrize(
    ("child", "code"),
    [(ExitCode.VERSION, ExitCode.VERSION), (-9, ExitCode.UNEXPECTED), (1, ExitCode.UNEXPECTED)],
)
def test_when_the_preparing_child_fails_serve_ends_with_its_exit_code(
    paths: AppPaths, child: int, code: ExitCode
) -> None:
    app = _program(paths)
    server, supervisors, _ = _server(app, prepared=child)
    assert server(app, Terminal(), ()) == code
    assert supervisors == []


def test_when_django_fails_in_an_update_serve_puts_the_data_back_and_stays(
    paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DAT-04: no restart loop; the port answers with the failed update instead."""
    app = _program(paths)
    assert app.update is not None
    paths.program_version.write_text("0.9.0\n", encoding="utf-8")
    app.update.begin()  # as the start of a new version on old data
    emergency: list[UpdateFailedError] = []

    def serve_update_failed(_i18n: Path, error: UpdateFailedError, *_args: object) -> ExitCode:
        emergency.append(error)
        return ExitCode.VERSION

    monkeypatch.setattr(serve, "serve_update_failed", serve_update_failed)
    server, supervisors, _ = _server(app, prepared=1)
    assert server(app, Terminal(), ()) == ExitCode.VERSION
    assert supervisors == []
    ((error,),) = [emergency]
    assert error.params["previous"] == "0.9.0"
    assert not app.update.running
    assert paths.program_version.read_text(encoding="utf-8") == "0.9.0\n"


def test_while_serve_starts_health_is_unhealthy(paths: AppPaths) -> None:
    """The state file comes first, so that a starting `serve` never looks like none at all."""
    app = _program(paths)
    seen: list[bool] = []
    session = app.sessions["serve"]
    assert isinstance(session, WebServer)

    def run_child(_command: Sequence[str], _environ: Mapping[str, str]) -> int:
        seen.append(ServeProbe(state_path(paths.config)).healthy())
        return ExitCode.VERSION

    server = WebServer(session.parts, FakeInterface(), run_child=run_child, port=9123)
    assert server(app, Terminal(), ()) == ExitCode.VERSION
    assert seen == [False]
    assert not state_path(paths.config).exists()


def test_sigterm_while_serve_waits_for_a_child_ends_the_child_too(tmp_path: Any) -> None:
    started = tmp_path / "started"
    sleeper = [
        sys.executable,
        "-c",
        f"import pathlib, time; pathlib.Path({str(started)!r}).touch(); time.sleep(60)",
    ]

    def interrupt() -> None:
        while not started.exists():
            threading.Event().wait(0.02)
        os.kill(os.getpid(), signal.SIGINT)  # what the handler of cli/run.py makes of SIGTERM

    threading.Thread(target=interrupt).start()
    with pytest.raises(KeyboardInterrupt):
        run_to_end(sleeper, dict(os.environ))
    assert run_to_end([sys.executable, "-c", "raise SystemExit(6)"], dict(os.environ)) == 6


def test_a_child_that_crashed_too_often_ends_serve_with_an_error(paths: AppPaths) -> None:
    code, _ = _serve(_program(paths), healthy=False)
    assert code == ExitCode.UNEXPECTED


def test_a_second_instance_on_the_same_data_does_not_start(paths: AppPaths) -> None:
    with locks.held(paths.instance_lock, wait=False) as mine:
        assert mine
        with pytest.raises(BlockedError):
            _serve(_program(paths))


def test_while_the_setup_is_open_the_code_is_logged_and_kept_for_the_workers(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    app = _program(paths)
    _serve(app)
    code = str(logged(events, Event.WEB_SETUP_CODE)["code"])
    assert (len(code), code[4]) == (9, "-")
    assert read_setup_code(app) == code
    assert oct((paths.web / serve.SETUP_CODE).stat().st_mode)[-3:] == "640"
    forget_setup_code(app)
    assert read_setup_code(app) is None


def test_the_code_names_the_backups_the_setup_offers_read_through_the_file_gateway(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """`dir backup` counts them, so that another program's archive is not one of them (DAT-01)."""
    app = _program(paths)
    app.actions["backup"]()
    (paths.backups / "other-2026-01-01T000000Z.tar.gz").write_bytes(b"not ours")
    _serve(app)
    assert logged(events, Event.WEB_SETUP_CODE)["backups"] == 1


@pytest.mark.parametrize("mode", ["terminal", "first_visit"])
def test_other_setup_modes_log_no_code(
    paths: AppPaths, events: pytest.LogCaptureFixture, mode: str
) -> None:
    app = _program(paths, password_setup=mode)
    _serve(app)
    assert not [record for record in events.records if record.msg is Event.WEB_SETUP_CODE]
    assert read_setup_code(app) is None


def test_after_the_setup_no_code_is_logged_and_an_old_one_is_removed(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    app = _program(paths)
    (paths.web).mkdir(parents=True, exist_ok=True)
    (paths.web / serve.SETUP_CODE).write_text("OLD1-CODE", encoding="ascii")
    app.actions["new_user"]("anna", "a long phrase for anna", role="admin", requester=TERMINAL)
    _serve(app)
    assert not [record for record in events.records if record.msg is Event.WEB_SETUP_CODE]
    assert read_setup_code(app) is None


def test_django_is_brought_up_to_date_once_before_any_worker(paths: AppPaths) -> None:
    interface = FakeInterface()
    _serve(_program(paths), interface)
    assert len(interface.sites) == 1
    assert (paths.web / "secret_key").is_file()  # made once, before the workers read it


def test_each_web_worker_is_a_granian_of_its_own_on_its_socket_with_dynamic_threads(
    tmp_path: Path,
) -> None:
    command = granian_command(tmp_path / "2.sock")
    assert command[:3] == [sys.executable, "-m", "granian"]
    assert command[-1] == "app.processes:web"
    pairs = dict(itertools.pairwise(command))
    assert pairs["--interface"] == "wsgi"
    assert (pairs["--uds"], pairs["--uds-permissions"]) == (str(tmp_path / "2.sock"), "0660")
    # Granian reads the permissions as octal only with their leading 0.
    permissions = OctalIntType().convert(pairs["--uds-permissions"], None, None)  # type: ignore[no-untyped-call]
    assert permissions == 0o660
    assert "--port" not in pairs and "--host" not in pairs  # only the steward listens on a port
    assert pairs["--workers"] == "1"
    assert pairs["--blocking-threads"] == pairs["--backpressure"] == "32"
    assert "--factory" in command
    assert "--respawn-failed-workers" in command
    # Two seconds once Granian asked it to end: its steward sends whatever it ran again.
    assert pairs["--workers-kill-timeout"] == "2"
    assert pairs["--log-config"] == str(granian_log.CONFIG)
    assert worker_command() == [sys.executable, "-m", "app.processes"]


def test_the_steward_is_asgi_in_one_granian_on_the_published_port() -> None:
    command = steward_command(9002)
    assert command[-1] == "app.stewards:steward_web"
    pairs = dict(itertools.pairwise(command))
    assert (pairs["--interface"], pairs["--port"], pairs["--workers"]) == ("asgi", "9002", "1")
    assert pairs["--host"] == "0.0.0.0"  # noqa: S104 - the container's port
    assert "--respawn-failed-workers" in command
    assert pairs["--workers-kill-timeout"] == "40"  # it holds the callers' connections
    assert steward_command()[steward_command().index("--port") + 1] == "8080"


def test_serve_sizes_the_web_steward_by_the_memory(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """4 GiB: 51 requests at once, MCP's 12; what they may hold the regulator keeps free."""
    code, (supervisor,) = _serve(_program(paths), cores=3)
    assert code == ExitCode.SUCCESS
    assert _web_started(events)["cores"] == 3
    # aquarium:begin part rack-cache
    # The ceiling of the rack cache: the tmpfs the kernel measured, half of it for the entries.
    started = logged(events, Event.WEB_STARTED)
    tmpfs = started["cache_tmpfs"]
    assert isinstance(tmpfs, int)
    assert started["rack_cache_most"] == rack_most(tmpfs)
    # And in the state from the start, so that `status` knows it before the first budget.
    assert (supervisor.facts.cache_tmpfs, supervisor.facts.rack_most) == (
        tmpfs,
        rack_most(tmpfs),
    )
    # aquarium:end part rack-cache
    steward = list(supervisor.children[-1].command())
    assert steward[steward.index("--backpressure") + 1] == "51"
    facts = supervisor.facts
    held = 51
    held += 12  # aquarium:block external-access
    assert facts.mcp_steward_requests == 12  # aquarium:block external-access
    assert (facts.steward_requests, facts.steward_reserve) == (51, held * 8 * 1024 * 1024)


def test_the_web_steward_holds_as_many_requests_as_fit_a_tenth_of_the_memory() -> None:
    """Each with a whole body of 8 MiB: between 32 and 256, the most without a reading."""
    gib = 1024**3
    assert serve.steward_requests(None) == serve.steward_requests(0) == 256
    assert serve.steward_requests(1 * gib) == 32
    assert serve.steward_requests(4 * gib) == 51
    assert serve.steward_requests(20 * gib) == 256
    assert serve.steward_requests(512 * gib) == 256


# aquarium:begin block external-access
def test_mcp_s_steward_holds_as_many_requests_as_fit_a_fortieth_of_the_memory() -> None:
    """2.5% of the memory, between 8 and 64, the most without a reading."""
    gib = 1024**3

    def mcp(limit: int | None) -> int:
        return serve.steward_requests(
            limit,
            share=serve.MCP_STEWARD_MEMORY_SHARE,
            least=serve.MCP_STEWARD_REQUESTS_LEAST,
            most=serve.MCP_STEWARD_REQUESTS,
        )

    assert mcp(None) == mcp(0) == 64
    assert mcp(1 * gib) == 8
    assert mcp(4 * gib) == 12
    assert mcp(20 * gib) == 64
    assert mcp(512 * gib) == 64


# aquarium:end block external-access


def test_a_new_serve_finds_the_run_folders_empty(paths: AppPaths) -> None:
    for folder in (paths.sockets, paths.steward, paths.watcher, paths.registered):
        folder.mkdir(parents=True)
    (paths.sockets / "1.sock").touch()  # left by a killed serve
    (paths.watcher / "state.json").touch()
    (paths.steward / "web-counts.json").touch()
    spools = [paths.steward / "serve-events.jsonl", paths.watcher / "events.jsonl"]
    for spool in spools:
        spool.write_text("{}\n")
    (paths.registered / "4711.json").touch()
    prepare_run_folders(paths)
    assert list(paths.sockets.iterdir()) == []
    assert paths.in_flight.is_dir() and paths.steward.is_dir()
    # The events not stored yet stay, and the registrations for the watcher.
    assert sorted(p for p in (*paths.steward.iterdir(), *paths.watcher.iterdir())) == sorted(spools)
    assert (paths.registered / "4711.json").exists()


def test_serve_writes_its_own_events_to_a_spool(paths: AppPaths) -> None:
    # Started as `serve` starts: without Django, which the workers have.
    app = Bootstrap(paths, {}).start(
        StartOptions(None, logging.WARNING, finish_update=False, django=False)
    )
    session = app.sessions["serve"]
    assert isinstance(session, WebServer)
    prepare_run_folders(paths)  # as serve does first
    session.parts.record_events()
    logging.getLogger("test").error(Event.PROCESS_FAILED, extra={"child": "worker"})
    spool = paths.steward / "serve-events.jsonl"
    deadline = time.monotonic() + 5
    while not spool.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    (entry,) = [json.loads(line) for line in spool.read_text().splitlines()]
    assert (entry["event"], entry["fields"]["child"]) == ("process_failed", "worker")


def test_the_preparing_child_runs_again_when_the_watcher_ended_it_after_a_freeze(
    paths: AppPaths,
) -> None:
    app = _program(paths)
    server, supervisors, _ = _server(app)
    tries: list[int] = []
    run = server._run_child

    def frozen_once(command: Sequence[str], environ: Mapping[str, str]) -> int:
        tries.append(1)
        if len(tries) == 1:  # the watcher ended it: a new generation
            ((started, _),) = STARTED
            WatcherState(pid=started.pid, generation=2).write(watcher_state_file(paths.watcher))
            return -signal.SIGKILL
        return run(command, environ)

    server._run_child = frozen_once
    assert server(app, Terminal(), ()) == ExitCode.SUCCESS
    assert len(tries) == 2
    assert len(supervisors) == 1


def test_serve_does_not_run_without_its_watcher(
    paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(serve, "WATCHER_START_SECONDS", 0.5)
    app = _program(paths)
    server, supervisors, children = _server(app)
    server._start_child = lambda *_: subprocess.Popen([sys.executable, "-c", "pass"])
    with pytest.raises(serve.WatcherError):
        server(app, Terminal(), ())
    assert children == []  # neither the migrations
    assert supervisors == []  # nor any worker


# aquarium:begin block external-access
def test_granian_runs_mcp_as_asgi_with_one_worker_on_its_socket(tmp_path: Path) -> None:
    command = mcp_command(tmp_path / "mcp.sock")
    assert command[:3] == [sys.executable, "-m", "granian"]
    assert command[-1] == "app.processes:mcp"
    pairs = dict(itertools.pairwise(command))
    assert pairs["--interface"] == "asgi"  # named: Granian's default would be RSGI
    assert pairs["--uds"] == str(tmp_path / "mcp.sock")
    assert "--port" not in pairs and "--host" not in pairs  # its steward listens on the port
    assert pairs["--workers"] == "1"
    assert "--factory" in command
    assert "--respawn-failed-workers" in command
    assert pairs["--log-config"] == str(granian_log.CONFIG)


# aquarium:end block external-access


def test_granian_leaves_out_only_its_warning_about_the_threads() -> None:
    """Granian's logging with granian_log.json, in a process of its own (dictConfig is global)."""
    script = (
        "import json, logging, sys\n"
        "from granian.log import LogLevels, configure_logging\n"
        "config = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
        "configure_logging(LogLevels.warning, config)\n"
        "logger = logging.getLogger('_granian')\n"
        "logger.warning(sys.argv[2] + ' 32 Python threads, ' + sys.argv[3] + '. Consider it.')\n"
        "logger.warning(sys.argv[2] + ' 32 Python threads.')\n"
        "logger.warning('Configured number of workers appears to be higher')\n"
    )
    command = [
        sys.executable,
        "-c",
        script,
        str(granian_log.CONFIG),
        granian_log.THREADS_WARNING,
        granian_log.THREADS_WARNING_REASON,
    ]
    shown = subprocess.run(command, capture_output=True, text=True, check=True).stdout  # noqa: S603
    assert shown == (
        f"[WARNING] {granian_log.THREADS_WARNING} 32 Python threads.\n"
        "[WARNING] Configured number of workers appears to be higher\n"
    )


def test_granian_reports_a_worker_that_refuses_to_end_only_while_it_runs() -> None:
    """Granian's logging in a process of its own: shown with a live child, left out without."""
    script = (
        "import json, logging, subprocess, sys\n"
        "from granian.log import LogLevels, configure_logging\n"
        "config = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
        "configure_logging(LogLevels.warning, config)\n"
        "logger = logging.getLogger('_granian')\n"
        "logger.warning('Killing worker-1 ' + sys.argv[2])\n"  # no child: it ended on its own
        "logger.warning('Killing old worker-2 ' + sys.argv[2])\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "logger.warning('Killing worker-3 ' + sys.argv[2])\n"  # a child that still runs
        "child.kill()\n"
        "child.wait()\n"
        "logger.warning('Killing worker-4 ' + sys.argv[2])\n"  # gone again
        "logger.warning('Killing worker-5 for some other reason')\n"
    )
    command = [
        sys.executable,
        "-c",
        script,
        str(granian_log.CONFIG),
        granian_log.KILL_WARNING_REASON,
    ]
    shown = subprocess.run(command, capture_output=True, text=True, check=True).stdout  # noqa: S603
    assert shown == (
        f"[WARNING] Killing worker-3 {granian_log.KILL_WARNING_REASON}\n"
        "[WARNING] Killing worker-5 for some other reason\n"
    )


def _process(proc: Path, pid: int, *, state: str, parent: int, command: str) -> None:
    """One process of a fake `/proc`: its `stat` (name with spaces and a bracket) and `cmdline`."""
    folder = proc / str(pid)
    folder.mkdir()
    (folder / "stat").write_text(f"{pid} (py thon) ) {state} {parent} 1 1 0\n", encoding="ascii")
    (folder / "cmdline").write_bytes(command.replace(" ", "\0").encode())


def test_a_worker_runs_when_a_child_of_granian_besides_the_resource_tracker_is_alive(
    tmp_path: Path,
) -> None:
    (tmp_path / "self").mkdir()  # not a process number
    _process(tmp_path, 10, state="S", parent=1, command="python -m granian")
    _process(
        tmp_path,
        11,
        state="S",
        parent=10,
        command="python -c from multiprocessing.resource_tracker import main",
    )
    assert granian_log.worker_running(10, tmp_path) is False  # only the tracker is left
    _process(tmp_path, 12, state="Z", parent=10, command="")
    assert (
        granian_log.worker_running(10, tmp_path) is False
    )  # the ended worker waits to be collected
    _process(tmp_path, 13, state="S", parent=99, command="python -c other")
    assert granian_log.worker_running(10, tmp_path) is False  # a child of another process
    _process(
        tmp_path,
        14,
        state="S",
        parent=10,
        command="python -c from multiprocessing.spawn import spawn_main",
    )
    assert granian_log.worker_running(10, tmp_path) is True


def test_a_worker_runs_when_the_processes_cannot_be_read(tmp_path: Path) -> None:
    """Without a way to tell, the warning stays."""
    assert granian_log.worker_running(10, tmp_path / "missing") is True


def test_the_left_out_warnings_are_still_the_ones_granian_writes() -> None:
    """After an update of Granian, the filter must still match its texts."""
    server = Path(granian.__file__).parent / "server"
    threads = (server / "mp.py").read_text(encoding="utf-8")
    assert f"'{granian_log.THREADS_WARNING} {{self.blocking_threads}} Python threads, '" in threads
    assert granian_log.THREADS_WARNING_REASON in threads
    lines = (server / "common.py").read_text(encoding="utf-8").splitlines()
    kills = [line for line in lines if granian_log.KILL_WARNING_REASON in line]
    assert [("Killing worker-" in line, "Killing old worker-" in line) for line in kills] == [
        (False, True),
        (True, False),
    ]


def test_the_children_find_the_paths_in_their_environment(paths: AppPaths) -> None:
    app = _program(paths)
    assert paths_from({PATHS_VARIABLE: paths_variable(app.paths)}) == replace(
        app.paths, external={}
    )
    assert paths_from({}) == AppPaths.container()
    assert json.loads(paths_variable(app.paths))["config"] == str(paths.config)


def test_the_program_itself_never_takes_its_paths_from_the_environment(paths: AppPaths) -> None:
    """Only the children of `serve` read `AQUARIUM_PATHS` (app/processes.py), and tests."""
    environ = {PATHS_VARIABLE: paths_variable(paths)}
    assert Bootstrap(environ=environ)._paths == AppPaths.container()


def test_only_the_preparing_child_migrates_the_databases_outside_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DAT-13: the web workers, the worker and the job processes start after it migrated them."""
    started: list[StartOptions] = []

    def start(_bootstrap: Bootstrap, options: StartOptions) -> Application:
        started.append(options)
        return cast("Application", None)

    monkeypatch.setattr(Bootstrap, "start", start)
    monkeypatch.setattr(os, "umask", lambda _mask: 0o007)  # this process keeps its own
    processes._program(preparing=True)
    processes._program(web=True)
    processes._program()
    processes._program(None, 7)
    assert [options.external_migrations for options in started] == [True, False, False, False]
    assert {options.manage_update for options in started} == {False}


def test_the_worker_process_measures_at_the_start_of_every_minute(
    events: pytest.LogCaptureFixture,
) -> None:
    """UI-13: one measurement per minute; a failing one leaves a gap, never an end."""
    waits: list[float] = []
    calls = itertools.count()

    def step() -> None:
        if next(calls) == 1:
            raise OSError("database is locked")

    class Stop:
        """Records each wait; set after the third."""

        def wait(self, seconds: float) -> bool:
            waits.append(seconds)
            return len(waits) == 3

    moments = iter([12 * 60 + 0.5, 13 * 60 + 59.0, 14 * 60])
    every_minute(step, cast("threading.Event", Stop()), lambda: next(moments))
    assert waits == [59.5, 1.0, 60.0]
    assert [record.msg for record in events.records] == [Event.UPKEEP_FAILED]
