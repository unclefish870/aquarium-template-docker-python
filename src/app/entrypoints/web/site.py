"""One running web interface: the wired program and what the web adds to it.

bootstrap.py builds `WebParts`; `serve` turns them into a `Site`, which every request of either
framework reaches.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from app.entrypoints.application import Application
from app.entrypoints.web.background import Background
from app.entrypoints.web.protection import LoginThrottle, allowed_hosts
from app.entrypoints.web.theme import Theme, load_theme, theme_css
from app.kernel.errors import AppError, new_error_id
from app.kernel.events import Event
from app.platform.i18n import Translator
from app.platform.log import RingBufferHandler, as_fields
from app.platform.secrets import SecretRegistry

logger = logging.getLogger(__name__)

# Settings the running interface applies at once; every other change needs a restart.
LIVE_SETTINGS = frozenset({"ui.language"})


class Scheduler(Protocol):
    """The daily backup of a web container (BAK-06), run by `serve` in a thread of its own."""

    def run(self, stop: threading.Event) -> None:
        """Makes the backup every day until `stop` is set."""
        ...


@dataclass(frozen=True, slots=True)
class WebParts:
    """What the web interface needs besides the wired program; built by bootstrap.py.

    Attributes:
        registry: The secret values the log masks; the status page's events pass the same
            filter (LOG-09).
        maintenance: Tells whether a restore runs now, in this or another process (BAK-04).
        backup_schedule: The daily backup (BAK-06); `None` without the backup block or when
            `backup.schedule.enabled` is off.
    """

    registry: SecretRegistry
    maintenance: Callable[[], bool]
    backup_schedule: Scheduler | None


class Site:
    """The state every request of one web interface shares.

    Args:
        app: The wired program.
        parts: What bootstrap.py built for the web.
        secret_key: Signs the session cookies and CSRF tokens (SEC-08).
        recent: The events of the status page (LOG-09).
        setup_code: The one-time code for the first setup in the browser, `None` if the code is
            not used (`web.password_setup`) or was used.

    Raises:
        ConfigError: ui.json is missing or invalid.
    """

    def __init__(
        self,
        app: Application,
        parts: WebParts,
        secret_key: bytes,
        recent: RingBufferHandler,
        setup_code: str | None = None,
    ) -> None:
        self.app = app
        self.parts = parts
        self.secret_key = secret_key
        self.recent = recent
        self.setup_code = setup_code
        self.allowed_hosts = allowed_hosts(app.settings.web.allowed_hosts)
        self.throttle = LoginThrottle()
        self.background = Background(self.report)
        self.theme: Theme = load_theme(app.paths.config / "frontend" / "ui.json")
        self.theme_css = theme_css(self.theme)
        self._translator = app.translator

    @property
    def translator(self) -> Translator:
        """The texts in the interface's language."""
        return self._translator

    def use_language(self, language: str) -> None:
        """Switches the pages to another language at once, after `ui.language` changed."""
        self._translator = self._translator.with_language(language)

    def call[T](self, result: type[T], key: str, /, *args: object, **kwargs: object) -> T:
        """Calls the use case of a catalog command and returns its result (CLI-01).

        Args:
            result: The type the command returns, as its catalog entry names it.
            key: The command key, for example `dir_job`.
            *args: The use case's arguments.
            **kwargs: The use case's keyword arguments.

        Returns:
            The result.

        Raises:
            TypeError: The use case returned another type; the catalog and the page disagree.
        """
        outcome = self.app.actions[key](*args, **kwargs)
        if not isinstance(outcome, result):
            raise TypeError(f"{key} returned {type(outcome).__name__}, not {result.__name__}")
        return outcome

    def report(self, error: Exception) -> str:
        """Logs an error like the CLI does and returns its message for the page (ARC-10).

        A rejected input is logged as such; anything else gets an error ID, which the message
        names and the status page lists (LOG-05, UI-13).
        """
        t = self._translator
        if isinstance(error, AppError):
            fields = {"error": error.message_key, **as_fields(error.params)}
            text = t.text(f"error.{error.message_key}", **error.params)
            if error.caused_by_input:
                logger.info(Event.COMMAND_REJECTED, extra=fields)
                return text
            error_id = new_error_id()
            fields["error_id"] = error_id
            logger.error(Event.COMMAND_FAILED, exc_info=error, extra=fields)
        else:
            error_id = new_error_id()
            logger.critical(Event.UNEXPECTED_ERROR, exc_info=error, extra={"error_id": error_id})
            text = t.text("web.error.unexpected")
        return f"{text} ({t.text('error.id', error_id=error_id)})"
