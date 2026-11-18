"""The web's settings for a set-up Django, the WSGI application, `manage`.

Every process with the core database has Django set up and its migrations applied already
(bootstrap.py, platform/django_setup.py); the web adds its part here, the user commands the secret
key.
"""

import contextlib
import logging
import sys
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from wsgiref.types import WSGIApplication

from django.contrib.sessions.backends.db import SessionStore
from django.core.management import execute_from_command_line
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils import timezone

from app.entrypoints.application import Application, Terminal
from app.entrypoints.web import tasks
from app.entrypoints.web.base_path import refuse_taken
from app.entrypoints.web.settings import web_settings
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import wsgi_application
from app.kernel.exit_codes import ExitCode
from app.platform import django_setup
from app.platform.orm import retried

logger = logging.getLogger(__name__)

# The database files for which the secret key was handed to Django's settings; threads that need
# it wait for the first. By file, as the tests build one program after the other.
_READY = threading.Lock()
_KEYED: set[str] = set()


def prepare(app: Application, secret_key: str) -> None:
    """Adds the web's settings: middleware, templates, static files, the secret key.

    Args:
        app: The wired program, for which Django is set up.
        secret_key: The interface's secret key (SEC-08).

    Raises:
        RuntimeError: Django is not set up for this program.
    """
    database = str(app.paths.core_db)
    if not django_setup.is_set_up(app.paths.core_db):
        missing = f"Django is not set up for {database}"
        raise RuntimeError(missing)
    django_setup.extend(web_settings(app, secret_key))
    tasks.install(app.queue)
    with _READY:
        _KEYED.add(database)


def ready(app: Application, secret_key: Callable[[], str]) -> None:
    """Hands the secret key to Django for commands that use the accounts, once per process.

    Ending an account's sessions reads them (SEC-08); the web's settings set it already. In the
    worker process the schedules' thread and the clean-up may ask at once; the lock lets one do it.
    """
    database = str(app.paths.core_db)
    tasks.install(app.queue)
    with _READY:
        if database not in _KEYED:
            django_setup.extend({"SECRET_KEY": secret_key()})
            _KEYED.add(database)


def application(web: Site) -> WSGIApplication:
    """Returns Django's WSGI application for the site.

    Raises:
        SettingsError: The first segment of `web.base_path` is one of the program's addresses.
    """
    refuse_taken(web.base_path, first_segments(get_resolver().url_patterns))
    return wsgi_application(web)


def first_segments(patterns: Iterable[URLPattern | URLResolver]) -> set[str]:
    """The first segments of the program's addresses: `app`, `api`, `static`, `.well-known`, ….

    `static` comes from WhiteNoise, which answers before the addresses of urls.py.
    """
    found = {"static"}
    for pattern in patterns:
        first = str(pattern.pattern).split("/", 1)[0]
        if first:
            found.add(first)
        elif isinstance(pattern, URLResolver):
            found |= first_segments(pattern.url_patterns)
    return found


def clear_expired_sessions() -> int:
    """Removes sessions that ended, as `manage clearsessions` does; returns how many.

    `serve` runs it at its start, the worker process with its clean-up (DAT-17).
    """
    expired = SessionStore.get_model_class().objects.filter(expire_date__lt=timezone.now())
    removed, _ = retried(expired.delete)
    return removed


def manage(program: str, arguments: Sequence[str], terminal: Terminal) -> ExitCode:
    """Runs a Django administration command with the terminal's streams.

    Args:
        program: The program's name, for Django's usage lines.
        arguments: The command and its arguments.
        terminal: The streams.

    Returns:
        The command's exit code.
    """
    with _streams(terminal):
        try:
            execute_from_command_line([f"{program} manage", *arguments])
        except SystemExit as end:
            code = end.code if isinstance(end.code, int) else ExitCode.UNEXPECTED
            known = {member.value for member in ExitCode}
            return ExitCode(code) if code in known else ExitCode.UNEXPECTED
    return ExitCode.SUCCESS


@contextlib.contextmanager
def _streams(terminal: Terminal) -> Iterator[None]:
    """Django reads and writes the process's streams; these are the terminal's for its command."""
    previous = sys.stdin
    sys.stdin = terminal.stdin
    try:
        with (
            contextlib.redirect_stdout(terminal.stdout),
            contextlib.redirect_stderr(terminal.stderr),
        ):
            yield
    finally:
        sys.stdin = previous
