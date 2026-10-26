"""`serve` (UI-02, CTR-15): instance lock, setup code, measured workers, the supervised children.

The supervisor is replaced here; tests/unit/web/test_supervisor.py runs real child processes.
"""

import itertools
import json
import logging
import sys
from collections.abc import Iterable
from dataclasses import replace
from typing import Any
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

import pytest

from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.application import Application, StartOptions, Terminal
from app.entrypoints.web import serve
from app.entrypoints.web.serve import (
    PATHS_VARIABLE,
    WebServer,
    forget_setup_code,
    granian_command,
    read_setup_code,
    worker_command,
)
from app.entrypoints.web.site import Site
from app.entrypoints.web.supervisor import Supervisor
from app.kernel.errors import BlockedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform import locks
from conftest import logged


def _answer(_environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
    start_response("200 OK", [])
    return [b""]


class FakeInterface:
    """A framework whose first setup is open or done."""

    def __init__(self, *, setup: bool = True) -> None:
        self.setup = setup
        self.sites: list[Site] = []

    def application(self, web: Site) -> WSGIApplication:
        self.sites.append(web)
        return _answer

    def needs_setup(self) -> bool:
        return self.setup


def _program(paths: AppPaths, **web: Any) -> Application:
    app = Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    return replace(app, settings=replace(app.settings, web=replace(app.settings.web, **web)))


def _serve(
    app: Application,
    interface: FakeInterface | None = None,
    *,
    cores: int = 3,
    healthy: bool = True,
) -> tuple[ExitCode, list[Supervisor]]:
    supervisors: list[Supervisor] = []

    def supervise(supervisor: Supervisor) -> bool:
        supervisors.append(supervisor)
        return healthy

    session = app.sessions["serve"]
    assert isinstance(session, WebServer)
    server = WebServer(
        session.parts,
        interface or FakeInterface(),
        supervise,
        memory=lambda: None,
        cores=lambda: (cores, "300000 100000"),
    )
    return server(app, Terminal(), ()), supervisors


def test_serve_measures_the_cores_and_supervises_the_web_and_the_worker(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    code, (supervisor,) = _serve(_program(paths), cores=3)
    assert code == ExitCode.SUCCESS
    assert logged(events, Event.WEB_STARTED) == {
        "port": 8080,
        "cores": 3,
        "quota": "300000 100000",
        "workers": serve.INTERIM_WORKERS,
        "workers_by_cores": 3,
        "threads": 32,
    }
    assert logged(events, Event.WEB_STOPPED) == {}
    assert [child.name for child in supervisor.children] == ["web", "worker"]
    # Until M6 B6 the emergency mode never steps above the interim number of workers.
    assert supervisor.emergency.normal == supervisor.workers == serve.INTERIM_WORKERS
    assert paths_from(supervisor.environ) == replace(paths, external={})


def test_a_child_that_crashed_too_often_ends_serve_with_an_error(paths: AppPaths) -> None:
    code, _ = _serve(_program(paths), healthy=False)
    assert code == ExitCode.UNEXPECTED


def test_a_second_instance_on_the_same_data_does_not_start(paths: AppPaths) -> None:
    with locks.held(paths.data / serve.INSTANCE_LOCK, wait=False) as mine:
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
    _serve(app, FakeInterface(setup=False))
    assert not [record for record in events.records if record.msg is Event.WEB_SETUP_CODE]
    assert read_setup_code(app) is None


def test_django_is_brought_up_to_date_once_before_any_worker(paths: AppPaths) -> None:
    interface = FakeInterface()
    _serve(_program(paths), interface)
    assert len(interface.sites) == 1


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
    assert worker_command() == [sys.executable, "-m", "app.processes"]


def test_the_children_find_the_paths_in_their_environment(paths: AppPaths) -> None:
    app = _program(paths)
    assert paths_from({PATHS_VARIABLE: serve.paths_variable(app)}) == replace(
        app.paths, external={}
    )
    assert paths_from({}) == AppPaths.container()
    assert json.loads(serve.paths_variable(app))["data"] == str(paths.data)
