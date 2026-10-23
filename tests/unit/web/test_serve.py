"""`serve` around a WSGI server: setup code, events, scheduler, SIGTERM (UI-02, LOG-09).

The framework is a fake here; Flask and Django have tests of their own interface.
"""

import logging
import signal
import threading
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Any
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

import pytest
from waitress.adjustments import Adjustments

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions, Terminal
from app.entrypoints.web import serve
from app.entrypoints.web.serve import WAITRESS, WebServer
from app.entrypoints.web.site import Site, WebParts
from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform.log import RingBufferHandler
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


class FakeServer:
    """Runs `during` instead of serving, then returns as Waitress does after SIGTERM."""

    def __init__(self, during: Callable[[], object]) -> None:
        self.during = during
        self.closed = False

    def run(self) -> None:
        self.during()

    def close(self) -> None:
        self.closed = True


def _program(paths: AppPaths, **web: Any) -> Application:
    app = Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    return replace(app, settings=replace(app.settings, web=replace(app.settings.web, **web)))


def _serve(
    app: Application,
    during: Callable[[], object],
    parts: WebParts | None = None,
    interface: FakeInterface | None = None,
) -> tuple[ExitCode, list[FakeServer]]:
    servers: list[FakeServer] = []

    def factory(application: WSGIApplication, max_request_bytes: int) -> FakeServer:
        assert application is _answer
        assert max_request_bytes == app.settings.web.max_request_bytes
        servers.append(FakeServer(during))
        return servers[-1]

    session = app.sessions["serve"]
    assert isinstance(session, WebServer)
    server = WebServer(parts or session.parts, interface or FakeInterface(), factory)
    return server(app, Terminal(), ()), servers


def test_serve_logs_its_start_and_end_and_closes_the_server(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    code, servers = _serve(_program(paths), lambda: None)
    assert code == ExitCode.SUCCESS
    assert servers[0].closed
    assert logged(events, Event.WEB_STARTED) == {"port": 8080, "scheduler": False}
    assert logged(events, Event.WEB_STOPPED) == {}


def test_while_the_setup_is_open_the_code_is_logged_and_kept_by_the_site(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    interface = FakeInterface()
    _serve(_program(paths), lambda: None, interface=interface)
    code = str(logged(events, Event.WEB_SETUP_CODE)["code"])
    assert (len(code), code[4]) == (9, "-")
    assert interface.sites[0].setup_code == code


@pytest.mark.parametrize("mode", ["terminal", "first_visit"])
def test_other_setup_modes_log_no_code(
    paths: AppPaths, events: pytest.LogCaptureFixture, mode: str
) -> None:
    _serve(_program(paths, password_setup=mode), lambda: None)
    assert not [record for record in events.records if record.msg is Event.WEB_SETUP_CODE]


def test_after_the_setup_no_code_is_logged(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    interface = FakeInterface(setup=False)
    _serve(_program(paths), lambda: None, interface=interface)
    assert not [record for record in events.records if record.msg is Event.WEB_SETUP_CODE]
    assert interface.sites[0].setup_code is None


def test_the_status_page_keeps_warnings_masked_and_only_while_serving(paths: AppPaths) -> None:
    app = _program(paths)
    secret = paths.secrets / "web_secret_key"
    secret.write_text("a key that is secret and long enough\n", encoding="utf-8")
    seen: list[str] = []

    def during() -> None:
        handlers = [h for h in logging.getLogger().handlers if isinstance(h, RingBufferHandler)]
        logging.getLogger("app.test").warning(
            Event.REQUEST_REJECTED, extra={"reason": "a key that is secret and long enough"}
        )
        logging.getLogger("app.test").info(Event.JOB_FINISHED, extra={"job": 1})
        logging.getLogger("app.test").info(Event.WEB_REQUEST, extra={"path": "/"})
        (handler,) = handlers
        seen.extend(f"{entry.event}:{entry.fields}" for entry in handler.entries())

    _serve(app, during)
    assert seen[0] == "web_setup_code:{'code': " + seen[0].split("'code': ")[1]
    assert "request_rejected:{'reason': '***'}" in seen
    assert "job_finished:{'job': 1}" in seen
    assert not [entry for entry in seen if entry.startswith("web_request")]
    assert not [h for h in logging.getLogger().handlers if isinstance(h, RingBufferHandler)]


def test_the_scheduler_runs_while_serving_and_stops_with_it(
    paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    app = _program(paths)
    started, stopped = threading.Event(), threading.Event()

    class Scheduler:
        def run(self, stop: threading.Event) -> None:
            started.set()
            stop.wait(5)
            stopped.set()

    session = app.sessions["serve"]
    assert isinstance(session, WebServer)
    parts = replace(session.parts, backup_schedule=Scheduler())
    _serve(app, lambda: started.wait(5), parts)
    assert stopped.is_set()
    assert logged(events, Event.WEB_STARTED)["scheduler"] is True


def test_sigterm_ends_serving_and_the_old_handler_returns(paths: AppPaths) -> None:
    before = signal.getsignal(signal.SIGTERM)

    def during() -> None:
        handler = signal.getsignal(signal.SIGTERM)
        assert callable(handler)
        with pytest.raises(SystemExit):
            handler(signal.SIGTERM, None)

    _serve(_program(paths), during)
    assert signal.getsignal(signal.SIGTERM) == before


def test_outside_the_main_thread_no_handler_is_installed(paths: AppPaths) -> None:
    app = _program(paths)
    before = signal.getsignal(signal.SIGTERM)
    seen: list[object] = []
    thread = threading.Thread(
        target=lambda: _serve(app, lambda: seen.append(signal.getsignal(signal.SIGTERM)))
    )
    thread.start()
    thread.join(10)
    assert seen == [before]


def test_waitress_listens_on_the_container_port_without_a_server_header() -> None:
    adjustments = Adjustments(**WAITRESS)
    assert adjustments.port == 8080
    assert adjustments.max_request_body_size == 1073741824  # Waitress's own, replaced below
    assert adjustments.ident is None  # Waitress then sends no Server header
    assert adjustments.host == "0.0.0.0"  # noqa: S104
    assert adjustments.clear_untrusted_proxy_headers is True


def test_waitress_refuses_a_body_above_the_limit_before_reading_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: dict[str, object] = {}
    monkeypatch.setattr(serve, "create_server", lambda _app, **options: built.update(options))
    serve.waitress_server(_answer, 4096)
    assert Adjustments(**built).max_request_body_size == 4096


def test_a_failed_start_leaves_no_handler_behind(paths: AppPaths) -> None:
    app = _program(paths)
    (paths.data / "web").mkdir()
    (paths.data / "web" / "secret_key").write_text("", encoding="utf-8")
    with pytest.raises(ConfigError):
        _serve(app, lambda: None)
    assert not [h for h in logging.getLogger().handlers if isinstance(h, RingBufferHandler)]
