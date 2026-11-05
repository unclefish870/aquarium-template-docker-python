"""Django's side of `serve` and the session `manage` (UI-04).

bootstrap.py builds both for every call, so this module imports no Django: Django is loaded and
set up only when `serve` or `manage` runs (startup.py).
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from wsgiref.types import WSGIApplication

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli.output import Output
from app.entrypoints.web import restore
from app.entrypoints.web.protection import secret_key
from app.entrypoints.web.site import Site
from app.kernel.exit_codes import ExitCode

# The only Django commands `manage` hands on (UI-04): maintenance of web.sqlite. Accounts
# are managed with the user commands, which check, log and audit (LOG-14).
MAINTENANCE = frozenset({"migrate", "showmigrations", "check", "clearsessions"})
# What to use instead of the Django commands people know.
_INSTEAD = {
    "createsuperuser": "new user <name> --admin",
    "changepassword": "edit password <user>",
}
# Django's own servers, which the program never uses; `serve` starts its web interface.
_SERVERS = frozenset({"runserver", "testserver"})


class DjangoInterface:
    """The Django interface of `serve`.

    Args:
        before_migration: Makes the backup before Django's database is migrated (DAT-04);
            `None` without the backup block.
    """

    def __init__(self, before_migration: Callable[[], object] | None = None) -> None:
        self._before_migration = before_migration

    def application(self, web: Site) -> WSGIApplication:
        """Sets Django up for the site's program, migrates its database, returns the application."""
        from app.entrypoints.web import startup  # noqa: PLC0415 - Django only for serve

        startup.prepare(web.app, web.secret_key.decode(), self._before_migration)
        startup.clear_expired_sessions()
        return startup.application(web)

    @staticmethod
    def check_restored(folder: Path) -> None:
        """Refuses a backup whose Django database is newer than this version (BAK-04)."""
        restore.check_restored(folder)

    @staticmethod
    def after_restore() -> None:
        """Migrates a restored Django database in `serve`; elsewhere the next start does."""
        restore.after_restore()

    def ready(self, app: Application) -> None:
        """Sets Django up for the user commands, once per process."""
        from app.entrypoints.web import startup  # noqa: PLC0415 - Django only when it is used

        startup.ready(app, lambda: _key(app), self._before_migration)

    def forget_sessions(self, app: Application) -> int:
        """Removes the sessions that ended, for the clean-up of the worker process (DAT-17)."""
        self.ready(app)
        from app.entrypoints.web import startup  # noqa: PLC0415 - Django only when it is used

        return startup.clear_expired_sessions()

    def needs_setup(self) -> bool:
        """Tells whether no account exists yet; the first one is the administrator."""
        from app.entrypoints.web import startup  # noqa: PLC0415 - Django only for serve

        return not startup.accounts_exist()

    def manage(self, app: Application, terminal: Terminal, arguments: Sequence[str]) -> ExitCode:
        """The session `manage`: one of Django's administration commands, after the migrations.

        Args:
            app: The wired program.
            terminal: Where Django reads and writes.
            arguments: The Django command and its arguments, unchanged; only the commands in
                `MAINTENANCE` run, every other one is refused with exit code 2.

        Returns:
            Django's exit code; 1 when it ends with an error of its own.
        """
        output = Output(terminal.stdout, terminal.stderr, app.translator, no_color=True)
        command = arguments[0] if arguments else ""
        if command not in MAINTENANCE:
            output.error(_refusal(app, command))
            return ExitCode.USAGE
        from app.entrypoints.web import startup  # noqa: PLC0415 - Django only for manage

        newer = startup.prepare(app, _key(app), self._before_migration, refuse_newer=False)
        if newer is not None:  # Django's own commands may be what repairs it
            output.error(app.translator.text(f"error.{newer.message_key}", **newer.params))
        return startup.manage(app.program.name, arguments, terminal)


def _key(app: Application) -> str:
    """The interface's secret key (SEC-08)."""
    return secret_key(app.secrets.read("web_secret_key"), app.paths.web / "secret_key").decode()


def _refusal(app: Application, command: str) -> str:
    """The message for a Django command `manage` does not hand on, with what to use instead."""
    if command in _SERVERS:
        return app.translator.text("error.manage_server", command=command)
    allowed = ", ".join(sorted(MAINTENANCE))
    instead = _INSTEAD.get(command)
    if instead is not None:
        return app.translator.text(
            "error.manage_instead", command=command, instead=f"{app.program.name} {instead}"
        )
    return app.translator.text("error.manage_refused", command=command or "-", allowed=allowed)
