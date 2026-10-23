"""Django's side of `serve` and the session `manage` (UI-04).

bootstrap.py builds both for every call, so this module imports no Django: Django is loaded and
set up only when `serve` or `manage` runs (startup.py).
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from wsgiref.types import WSGIApplication

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli.output import Output
from app.entrypoints.web.protection import secret_key
from app.entrypoints.web.site import Site
from app.entrypoints.web_django import restore
from app.kernel.exit_codes import ExitCode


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
        from app.entrypoints.web_django import startup  # noqa: PLC0415 - Django only for serve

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

    def needs_setup(self) -> bool:
        """Tells whether no account exists yet; the first one is the administrator."""
        from app.entrypoints.web_django import startup  # noqa: PLC0415 - Django only for serve

        return not startup.accounts_exist()

    def manage(self, app: Application, terminal: Terminal, arguments: Sequence[str]) -> ExitCode:
        """The session `manage`: one of Django's administration commands, after the migrations.

        Args:
            app: The wired program.
            terminal: Where Django reads and writes, for example `createsuperuser`.
            arguments: The Django command and its arguments, unchanged.

        Returns:
            Django's exit code; 1 when it ends with an error of its own.
        """
        output = Output(terminal.stdout, terminal.stderr, app.translator, no_color=True)
        if arguments and arguments[0] in {"runserver", "testserver"}:
            output.error(app.translator.text("error.manage_server", command=arguments[0]))
            return ExitCode.USAGE
        from app.entrypoints.web_django import startup  # noqa: PLC0415 - Django only for manage

        key = secret_key(app.secrets.read("web_secret_key"), app.paths.web / "secret_key")
        newer = startup.prepare(app, key.decode(), self._before_migration, refuse_newer=False)
        if newer is not None:  # Django's own commands may be what repairs it
            output.error(app.translator.text(f"error.{newer.message_key}", **newer.params))
        return startup.manage(app.program.name, arguments, terminal)
