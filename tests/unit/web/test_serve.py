"""`serve` (UI-02, CTR-15): instance lock, setup code, measured workers, the supervised children.

The supervisor and the preparing child are replaced here; tests/unit/web/test_supervisor.py runs
real child processes.
"""

import itertools
import json
import logging
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, cast
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

import granian
import pytest

from app import processes
from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.application import Application, StartOptions, Terminal
from app.entrypoints.web import granian_log, serve
from app.entrypoints.web.serve import (
    PATHS_VARIABLE,
    WebServer,
    forget_setup_code,
    granian_command,
    mcp_command,  # aquarium:block external-access
    prepare_command,
    read_setup_code,
    run_to_end,
    worker_command,
)
from app.entrypoints.web.site import Site
from app.entrypoints.web.supervisor import Supervisor
from app.kernel.errors import BlockedError, UpdateFailedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import TERMINAL
from app.modules.system.adapters.machine import ServeProbe
from app.platform import locks
from app.platform.serve_state import state_path
from app.processes import every_minute
from conftest import logged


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
        memory=lambda: None,
        cores=lambda: (cores, "300000 100000"),
        port=9123,
        mcp_port=9124,  # aquarium:block external-access
        run_child=run_child,
        handover=lambda: False,
    )
    return server, supervisors, children


def _serve(
    app: Application,
    interface: FakeInterface | None = None,
    *,
    cores: int = 3,
    healthy: bool = True,
) -> tuple[ExitCode, list[Supervisor]]:
    server, supervisors, _ = _server(app, interface, cores=cores, healthy=healthy)
    return server(app, Terminal(), ()), supervisors


def test_serve_measures_the_cores_and_supervises_the_web_and_the_worker(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    code, (supervisor,) = _serve(_program(paths), cores=3)
    assert code == ExitCode.SUCCESS
    assert logged(events, Event.WEB_STARTED) == {
        "port": 9123,
        "mcp_port": 9124,  # aquarium:block external-access
        "cores": 3,
        "quota": "300000 100000",
        "workers": 3,
        "threads": 32,
        "tcp_migrate_req": "off",
    }
    assert logged(events, Event.WEB_STOPPED) == {}
    names = [child.name for child in supervisor.children]
    assert names[:2] == ["web", "worker"]
    assert names[2:] == ["mcp"]  # aquarium:block external-access
    assert supervisor.emergency.normal == supervisor.workers == 3
    assert paths_from(supervisor.environ) == replace(paths, external={})
    # One state file per config volume, so that two programs never read each other's state.
    assert supervisor.state_file == state_path(paths.config)
    assert (supervisor.facts.port, supervisor.facts.cores, supervisor.facts.quota) == (
        9123,
        3,
        "300000 100000",
    )
    assert "--port" in (web := list(supervisor.children[0].command(3)))
    assert web[web.index("--port") + 1] == "9123"


@pytest.mark.parametrize(("cores", "workers"), [(1, 2), (2, 2), (3, 3), (4, 4), (16, 4)])
def test_the_web_runs_two_to_four_workers_by_the_cores(
    paths: AppPaths, cores: int, workers: int
) -> None:
    _, (supervisor,) = _serve(_program(paths), cores=cores)
    assert supervisor.workers == supervisor.emergency.normal == workers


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


def test_the_code_names_the_backups_the_setup_offers_read_through_the_file_arm(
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


def test_granian_runs_django_with_the_measured_workers_and_dynamic_threads() -> None:
    command = granian_command(3, 9000)
    assert command[:3] == [sys.executable, "-m", "granian"]
    assert command[-1] == "app.processes:web"
    pairs = dict(itertools.pairwise(command))
    assert pairs["--interface"] == "wsgi"
    assert pairs["--port"] == "9000"
    assert pairs["--workers"] == "3"
    assert pairs["--blocking-threads"] == pairs["--backpressure"] == "32"
    assert "--factory" in command
    assert "--respawn-failed-workers" in command
    assert pairs["--log-config"] == str(granian_log.CONFIG)
    assert worker_command() == [sys.executable, "-m", "app.processes"]


# aquarium:begin block external-access
def test_granian_runs_mcp_as_asgi_with_one_worker_on_its_own_port() -> None:
    command = mcp_command(9001)
    assert command[:3] == [sys.executable, "-m", "granian"]
    assert command[-1] == "app.processes:mcp"
    pairs = dict(itertools.pairwise(command))
    assert pairs["--interface"] == "asgi"  # named: Granian's default would be RSGI
    assert pairs["--port"] == "9001"
    assert pairs["--workers"] == "1"
    assert "--factory" in command
    assert "--respawn-failed-workers" in command
    assert pairs["--log-config"] == str(granian_log.CONFIG)
    assert mcp_command()[mcp_command().index("--port") + 1] == "8081"


# aquarium:end block external-access


@pytest.mark.parametrize(("content", "on"), [("1\n", True), ("0\n", False), (None, False)])
def test_web_started_tells_whether_the_kernel_hands_over_waiting_connections(
    tmp_path: Path, content: str | None, *, on: bool
) -> None:
    setting = tmp_path / "tcp_migrate_req"
    if content is not None:  # None: a kernel older than 5.14 has no such setting
        setting.write_text(content, encoding="ascii")
    assert serve.connections_handed_over(setting) is on


def test_granian_leaves_out_only_its_warning_about_tcp_migrate_req() -> None:
    """Granian's logging with granian_log.json, in a process of its own (dictConfig is global)."""
    script = (
        "import json, logging, sys\n"
        "from granian.log import LogLevels, configure_logging\n"
        "config = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
        "configure_logging(LogLevels.warning, config)\n"
        "logger = logging.getLogger('_granian')\n"
        "logger.warning(sys.argv[2] + ' is not enabled: queued connections may be reset.')\n"
        "logger.warning('Configured number of workers appears to be higher')\n"
    )
    command = [sys.executable, "-c", script, str(granian_log.CONFIG), granian_log.RESPAWN_WARNING]
    shown = subprocess.run(command, capture_output=True, text=True, check=True).stdout  # noqa: S603
    assert shown == "[WARNING] Configured number of workers appears to be higher\n"


def test_the_left_out_warning_is_still_the_one_granian_writes() -> None:
    """After an update of Granian, the filter must still match its text."""
    source = Path(granian.__file__).parent / "server" / "common.py"
    assert granian_log.RESPAWN_WARNING in source.read_text(encoding="utf-8")


def test_the_children_find_the_paths_in_their_environment(paths: AppPaths) -> None:
    app = _program(paths)
    assert paths_from({PATHS_VARIABLE: serve.paths_variable(app.paths)}) == replace(
        app.paths, external={}
    )
    assert paths_from({}) == AppPaths.container()
    assert json.loads(serve.paths_variable(app.paths))["config"] == str(paths.config)


def test_the_program_itself_never_takes_its_paths_from_the_environment(paths: AppPaths) -> None:
    """Only the children of `serve` read `AQUARIUM_PATHS` (app/processes.py), and tests."""
    environ = {PATHS_VARIABLE: serve.paths_variable(paths)}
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
