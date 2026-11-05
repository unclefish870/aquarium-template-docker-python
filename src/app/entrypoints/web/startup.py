"""Django for one process: settings, migrations of its database, the WSGI application, `manage`.

Django's migrations run automatically at the start of `serve` and `manage`, after a backup if the
database holds data already (DAT-04), one process at a time. A database from a newer program
version is refused by `serve`; `manage` only warns, so that its commands can repair it.
"""

import contextlib
import logging
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from wsgiref.types import WSGIApplication

from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.core.management import call_command, execute_from_command_line
from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from app.entrypoints.application import Application, Terminal
from app.entrypoints.web import tasks
from app.entrypoints.web.restore import RETIRED
from app.entrypoints.web.settings import configure, django_settings
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import wsgi_application
from app.kernel.errors import UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform import locks
from app.platform.database import shared_file

logger = logging.getLogger(__name__)

# Django is set up once per process; threads that need it wait for the first (`ready`).
_READY = threading.Lock()


def prepare(
    app: Application,
    secret_key: str,
    before_migration: Callable[[], object] | None,
    *,
    refuse_newer: bool = True,
) -> UnsupportedVersionError | None:
    """Sets Django up for the program and brings its database up to date.

    Args:
        app: The wired program.
        secret_key: The interface's secret key (SEC-08).
        before_migration: Makes the backup first, if migrations are pending for a database that
            holds data.
        refuse_newer: Refuse a database with migrations this version does not know; `manage`
            warns instead and leaves the database alone, so that `migrate` can repair it.

    Returns:
        The refusal `manage` shows as a warning; `None` when the database is known.

    Raises:
        UnsupportedVersionError: The database holds migrations this version does not know.
    """
    app.paths.data.mkdir(parents=True, exist_ok=True)
    shared_file(app.paths.web_db)  # any user ID of group 0 writes it, as program.sqlite
    configure(django_settings(app, secret_key))
    tasks.install(app.queue)
    app.paths.locks.mkdir(parents=True, exist_ok=True)
    with locks.held(app.paths.locks / "web-migrations.lock"):
        executor = MigrationExecutor(connections["default"])
        unknown = _unknown(executor)
        if unknown:
            error = UnsupportedVersionError(
                "web_database_too_new", file=str(app.paths.web_db), migrations=unknown
            )
            if refuse_newer:
                raise error
            return error
        applied = bool(executor.loader.applied_migrations)
        _migrate(executor, before_migration if applied else None)
    return None


def ready(
    app: Application,
    secret_key: Callable[[], str],
    before_migration: Callable[[], object] | None,
) -> None:
    """Sets Django up for commands that use the accounts, unless it is set up for this program.

    `serve` and its web workers set Django up at their start; the CLI does it here, at the first
    user command, so that `new user` and the others work without `serve`. In the worker process
    the schedules' thread and the clean-up may ask at once; the lock lets one set it up. Every
    request asks too, so the key is fetched only when Django is set up.
    """
    with _READY:
        if settings.configured and settings.DATABASES["default"]["NAME"] == str(app.paths.web_db):
            tasks.install(app.queue)
            return
        prepare(app, secret_key(), before_migration)


def migrate_restored() -> None:
    """Migrates a database a restore just put in place, on a new connection (BAK-04).

    It runs in the restore's thread, whose connections Django never closes by itself.
    """
    if not settings.configured:
        return
    connections.close_all()
    try:
        _migrate(MigrationExecutor(connections["default"]), None)
    finally:
        connections.close_all()


def _unknown(executor: MigrationExecutor) -> str:
    """The applied migrations this version does not know; replaced and retired ones are known."""
    loader = executor.loader
    known = set(loader.graph.nodes)
    for migration in loader.replacements.values():
        known.update(migration.replaces)
    unknown = set(loader.applied_migrations) - known
    return ", ".join(sorted(f"{label}.{name}" for label, name in unknown if label not in RETIRED))


def _migrate(executor: MigrationExecutor, before: Callable[[], object] | None) -> None:
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    retired = sorted({label for label, _ in executor.loader.applied_migrations} & RETIRED.keys())
    if not plan and not retired:
        return
    if before is not None:
        before()
    if plan:
        call_command("migrate", interactive=False, verbosity=0)
    for migration, _ in plan:
        logger.info(
            Event.WEB_MIGRATION_APPLIED,
            extra={"migration": f"{migration.app_label}.{migration.name}"},
        )
    _retire(retired)


def _retire(labels: Sequence[str]) -> None:
    """Removes the tables and the migration records of the apps this version dropped."""
    with connections["default"].cursor() as cursor:
        for label in labels:
            for table in RETIRED[label]:
                cursor.execute(f'DROP TABLE IF EXISTS "{table}"')
            cursor.execute("DELETE FROM django_migrations WHERE app = %s", [label])
            logger.info(Event.WEB_MIGRATION_APPLIED, extra={"migration": f"{label} (removed)"})


def application(web: Site) -> WSGIApplication:
    """Returns Django's WSGI application for the site."""
    return wsgi_application(web)


def clear_expired_sessions() -> int:
    """Removes sessions that ended, as `manage clearsessions` does; returns how many.

    `serve` runs it at its start, the worker process with its clean-up (DAT-17).
    """
    removed, _ = (
        SessionStore.get_model_class().objects.filter(expire_date__lt=timezone.now()).delete()
    )
    return removed


def accounts_exist() -> bool:
    """Tells whether any account exists."""
    from app.entrypoints.web.models import Account  # noqa: PLC0415 - after django.setup()

    return Account.objects.exists()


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
