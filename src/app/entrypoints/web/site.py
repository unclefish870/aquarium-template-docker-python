"""One running web interface: the wired program and what the web adds to it.

bootstrap.py builds `WebParts`; `serve` turns them into a `Site`, which every request of either
framework reaches.
"""

import logging
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.entrypoints.application import Application, call_command, perform
from app.entrypoints.web.assets import STATIC, Assets
from app.entrypoints.web.base_path import base_path
from app.entrypoints.web.protection import LoginThrottle, allowed_hosts
from app.entrypoints.web.proxies import Proxies, trusted_proxies
from app.entrypoints.web.theme import Theme, load_theme
from app.entrypoints.web.throttle_store import DatabaseThrottleStore
from app.kernel.errors import AppError, NotAllowedError, new_error_id
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.accounts import Preferences

# aquarium:begin block external-access
from app.modules.accounts.accesses import AccessStore, ClientConsent

# aquarium:end block external-access
from app.modules.jobs import CONTINUING, QueueFigures
from app.modules.system import ActivityList, ConnectionStatus, ServerStatus
from app.modules.transfer import (
    AppendToUpload,
    CancelUpload,
    OpenDownload,
    ShowUpload,
    StartUpload,
)
from app.platform.audit import Way
from app.platform.call_limit import CallLimit
from app.platform.event_table import EventTable, StoredEvent
from app.platform.i18n import Translator
from app.platform.live_settings import LiveSettings
from app.platform.log import as_fields
from app.platform.metrics import Flusher
from app.platform.secrets import SecretRegistry

logger = logging.getLogger(__name__)


# The language of the signed-in account of the request this thread answers; empty outside one.
_SPOKEN: ContextVar[str] = ContextVar("spoken", default="")


class SecondFactorCheck(Protocol):
    """The second step of the sign-in (SEC-09); without two-factor sign-in there is none."""

    def required(self, name: str) -> bool:
        """Tells whether the account signs in with a second factor."""
        ...

    def __call__(self, name: str, code: str) -> bool:
        """Checks a current code or a recovery code; returns whether the account may sign in."""
        ...


class Scheduler(Protocol):
    """The clock loop of the schedules (DAT-16), run by the worker process in a thread."""

    def run(self, stop: threading.Event) -> None:
        """Queues the due schedules until `stop` is set."""
        ...


@dataclass(frozen=True, slots=True)
class TransferParts:
    """Uploads and downloads over HTTP (module `transfer`).

    Attributes:
        start: Announces an upload.
        show: Tells where an upload stands.
        append: Appends a piece; after the last one the purpose takes the file.
        cancel: Cancels an upload.
        download: Finds the file of a download and its range.
        max_bytes: The largest upload now (`transfer.max_upload_gb`), for `Tus-Max-Size`.
        piece_bytes: The largest piece of an upload (`transfer.chunk_mb`), which the page sends.
    """

    start: StartUpload
    show: ShowUpload
    append: AppendToUpload
    cancel: CancelUpload
    download: OpenDownload
    max_bytes: Callable[[], int]
    piece_bytes: int


@dataclass(frozen=True, slots=True)
class WebParts:
    """What the web interface needs besides the wired program; built by bootstrap.py.

    Attributes:
        registry: The secret values the log masks.
        maintenance: Tells whether a restore runs now, in this or another process (BAK-04).
        clock: The clock loop of the schedules (DAT-16); the backup is one of them (BAK-06).
        events: The event table the status page reads (LOG-09).
        upkeep: Brings SQLite's statistics of the databases up to date (DAT-14); the worker
            process calls it at intervals.
        call_limit: Counts the calls of expensive commands per account (UI-18).
        metrics: Counts this process's requests and SQLite commits and writes them into the
            core database for `/metrics` (LOG-13); the web workers and the worker process
            start it.
        queue_figures: The length of the queue and the jobs' run times, for `/metrics`.
        housekeeping: Removes the program's old data (DAT-17); the worker process calls it at
            intervals.
        live: The settings as the core database says now, for those that apply at once.
        record_activity: Measures this minute (UI-13); the worker process calls it every minute.
        activity: The measured minutes after a given one, for the status page.
        preferences: What an account chose for itself, or what its role or the program sets.
        second_factor: The sign-in's second step; `None` without two-factor sign-in.
        record_events: Adds the event table to the log (LOG-09); `serve` calls it once its
            preparing child migrated the database, every other process has it from its start.
        transfer: Uploads and downloads; `None` where the program offers none, as in tests.
        connections: Probes the connections to services outside the program, for `/metrics`.
        accounts_exist: Tells whether any account exists (module `accounts`): until then the
            pages lead to the first setup (PLN-05).
        tidy_exports: Removes exported files nobody fetched in time (DAT-17); the worker
            process calls it every minute.
        role: An account's role and, for a custom role, the keys of the commands it grants (UI-04),
            from the process's cache per version of the accounts; `None` for an unknown account.
        custom_roles: The names of the custom roles, for the values of scope `role` (FMT-07).
        store_events: Stores entries in the event table; `serve` stores those the steward spooled
            (LOG-09, entrypoints/web/steward.py).
        server: The status of the web server and the container, as `status` shows it, for
            `/metrics`; `None` in tests that need none.
    """

    registry: SecretRegistry
    maintenance: Callable[[], bool]
    clock: Scheduler | None
    events: EventTable
    upkeep: Callable[[], None]
    call_limit: CallLimit
    metrics: Flusher
    queue_figures: Callable[[], QueueFigures]
    housekeeping: Callable[[], None]
    live: LiveSettings
    record_activity: Callable[[], None]
    activity: Callable[[datetime | None], ActivityList]
    preferences: Callable[[str], Preferences]
    second_factor: SecondFactorCheck | None = None
    record_events: Callable[[], None] = lambda: None
    transfer: TransferParts | None = None
    connections: Callable[[], tuple[ConnectionStatus, ...]] = lambda: ()
    accounts_exist: Callable[[], bool] = lambda: True
    tidy_exports: Callable[[], None] = lambda: None
    role: Callable[[str], tuple[str, tuple[str, ...]] | None] = lambda _name: None
    custom_roles: Callable[[], tuple[str, ...]] = lambda: ()
    store_events: Callable[[Sequence[StoredEvent]], None] = lambda _entries: None
    server: Callable[[], ServerStatus] | None = None
    # aquarium:begin block external-access
    # The accesses from outside (UI-18); `None` in tests.
    accesses: AccessStore | None = None
    # The keys of the commands a custom role grants, from the process's cache per version of the
    # accounts; none for a fixed role or an unknown one.
    role_rights: Callable[[str], tuple[str, ...]] = lambda _role: ()
    # The consent page's "Allow": a user connects an MCP client (UI-03, MCP-05); `None` in tests.
    connect: ClientConsent | None = None
    # aquarium:end block external-access
    # aquarium:begin block external-connections
    # Posts the due deliveries of the webhooks (UI-20); the worker process calls it every few
    # seconds.
    deliver_webhooks: Callable[[], None] = lambda: None
    # aquarium:end block external-connections


class Site:
    """The state every request of one web interface shares.

    Args:
        app: The wired program.
        parts: What bootstrap.py built for the web.
        secret_key: Signs the session cookies and CSRF tokens (SEC-08).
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
        setup_code: str | None = None,
    ) -> None:
        self.app = app
        self.parts = parts
        self.secret_key = secret_key
        self.setup_code = setup_code
        self.allowed_hosts = allowed_hosts(app.settings.web.allowed_hosts)
        # The reverse proxies that may name the client and its scheme (SEC-07).
        self.proxies = Proxies(trusted_proxies(app.settings.web.trusted_proxies))
        # The path below which a reverse proxy serves the program, or empty (SEC-07).
        self.base_path = base_path(app.settings.web.base_path)
        self.throttle = LoginThrottle(DatabaseThrottleStore())
        # The start check of ui.json (UI-11); the build made the stylesheet from it.
        self.theme: Theme = load_theme(app.paths.shipped_config / "frontend" / "ui.json")
        self.assets = Assets(STATIC)
        self._translator = app.translator

    @property
    def events(self) -> EventTable:
        """The event table (LOG-09), shared by every process."""
        return self.parts.events

    @property
    def translator(self) -> Translator:
        """The texts in the language of the request's account, else the program's (`ui.language`).

        The account's language comes from `speaking`, around a signed-in request; the program's as
        the stored settings say now, so that a new language applies in every worker at once.
        """
        language = _SPOKEN.get() or self.parts.live.current().ui.language
        if language != self._translator.language:
            return self._translator.with_language(language)
        return self._translator

    @contextmanager
    def speaking(self, account: str) -> Iterator[str]:
        """Answers a request of the account in its language (UI-08); yields the language."""
        token = _SPOKEN.set(self.parts.preferences(account).language)
        try:
            yield _SPOKEN.get()
        finally:
            _SPOKEN.reset(token)

    def call[T](
        self,
        result: type[T],
        key: str,
        /,
        *args: object,
        requester: Requester | None = None,
        confirmed: bool = False,
        way: Way = Way.WEB,
        **kwargs: object,
    ) -> T:
        """Calls the use case of a catalog command and returns its result (CLI-01).

        A command that changes or deletes data goes to the audit log (LOG-14). A command marked
        `reauthenticate` runs only after the account confirmed its own password.

        Args:
            result: The type the command returns, as its catalog entry names it.
            key: The command key, for example `dir_job`.
            *args: The use case's arguments.
            requester: The signed-in account; the use case gets it if the command asks for it.
            confirmed: The account confirmed its password a few minutes ago at most.
            way: The pages or the API, for the audit log.
            **kwargs: The use case's keyword arguments.

        Returns:
            The result.

        Raises:
            NotAllowedError: The requester's role does not grant the command (UI-04), or it needs
                a fresh confirmation, and there is none.
            TypeError: The use case returned another type; the catalog and the page disagree.
        """
        command = self.app.command_by_key(key)
        if requester is not None and not requester.may(key):
            raise NotAllowedError("command_not_granted", command=command.name)
        if command.reauthenticate and not confirmed and kwargs.get("dry_run") is not True:
            raise NotAllowedError("reauthentication_needed")
        if command.requester:
            if requester is None:
                raise TypeError(f"{key} needs the requester")
            kwargs["requester"] = requester
        actor = None if requester is None else requester.account
        access = None if requester is None else requester.access
        outcome = call_command(self.app, key, args, kwargs, way=way, actor=actor, access=access)
        if not isinstance(outcome, result):
            raise TypeError(f"{key} returned {type(outcome).__name__}, not {result.__name__}")
        return outcome

    def submit(
        self,
        key: str,
        /,
        *,
        requester: Requester,
        confirmed: bool = False,
        way: Way = Way.WEB,
        **kwargs: object,
    ) -> int:
        """Queues a long-running catalog command and returns its job (DAT-10).

        The checks are those of `call`; the job process records the command in the audit log,
        except who continued a job, which is recorded here.

        Args:
            key: The command key; the command is `queued`.
            requester: The signed-in account.
            confirmed: The account confirmed its password a few minutes ago at most.
            way: The pages or the API.
            **kwargs: The use case's keyword arguments, without `dry_run`.

        Returns:
            The job.

        Raises:
            NotAllowedError: The requester's role does not grant the command (UI-04), or it needs
                a fresh confirmation, and there is none.
            AppError: The arguments do not fit, or the job to continue runs already.
            TypeError: The command is not queued, or the queue is missing.
        """
        command = self.app.command_by_key(key)
        queue = self.app.queue
        if not command.queued or queue is None:
            raise TypeError(f"{key} is no queued command")
        if not requester.may(key):
            raise NotAllowedError("command_not_granted", command=command.name)
        if command.reauthenticate and not confirmed:
            raise NotAllowedError("reauthentication_needed")
        if command.key not in CONTINUING:
            return queue.submit(command, kwargs, requester=requester, way=way)
        return perform(
            self.app,
            command,
            lambda: queue.submit(command, kwargs, requester=requester, way=way),
            way=way,
            actor=requester.account,
            arguments=kwargs,
            access=requester.access,
        )

    def report(self, error: Exception) -> str:
        """Logs an error like the CLI does and returns its message for the page (ARC-10).

        A rejected input is logged as such; anything else gets an error ID, which the message
        names and the status page lists (LOG-05, UI-13).
        """
        text, error_id = self.failure(error)
        if error_id is None:
            return text
        return f"{text} ({self.translator.text('error.id', error_id=error_id)})"

    def failure(self, error: Exception) -> tuple[str, str | None]:
        """Logs an error like the CLI does; returns its message and its error ID apart, for the API.

        Returns:
            The translated message, and the error ID, `None` for a rejected input.
        """
        t = self.translator
        if isinstance(error, AppError):
            fields = {"error": error.message_key, **as_fields(error.params)}
            text = t.text(f"error.{error.message_key}", **error.params)
            if error.caused_by_input:
                logger.info(Event.COMMAND_REJECTED, extra=fields)
                return text, None
            error_id = new_error_id()
            fields["error_id"] = error_id
            logger.error(Event.COMMAND_FAILED, exc_info=error, extra=fields)
            return text, error_id
        error_id = new_error_id()
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=error, extra={"error_id": error_id})
        return t.text("web.error.unexpected"), error_id
