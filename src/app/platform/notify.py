"""Notifications through Apprise for chosen log events (UI-16).

The events that notify are listed in `notifications.events`, for example `backup_failed`; the
Apprise URLs come from the Docker secret `notification_urls`, one per line, because they hold
tokens and passwords (SEC-05). The handler sits beside the other log handlers: it only passes on
what the program logs anyway, and nothing in the program depends on it. Sending runs in a thread of
its own, so that a slow service never holds up the program; the process waits for it at the end
(`notifications.timeout_seconds`). A service that does not take a notification is tried again, each
service on its own, with growing pauses (stamina), so that a service away for a moment still gets
it and the others never get it twice.
"""

import contextlib
import logging
import queue
import threading
from collections.abc import Callable, Collection, Mapping

from app.kernel.events import Event
from app.platform import retries
from app.platform.i18n import Translator
from app.platform.log import context_fields

logger = logging.getLogger(__name__)

# Sends a title and a body; returns whether every service accepted it.
type Sender = Callable[[str, str], bool]

_QUEUE_SIZE = 100
# How often one service is tried before the notification counts as failed (stamina).
ATTEMPTS = 3


class NotSentError(Exception):
    """A service did not take a notification; it is tried again.

    It names no service: an Apprise URL holds tokens and passwords, and every retry is logged.
    """


def notification_urls(secret: str) -> list[str]:
    """Reads the Docker secret `notification_urls`: one URL per line; empty lines and `#` out.

    Args:
        secret: The secret's content.

    Returns:
        The Apprise URLs.
    """
    lines = (line.strip() for line in secret.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def apprise_sender(urls: Collection[str], timeout: float, attempts: int = ATTEMPTS) -> Sender:
    """Returns a sender that notifies every Apprise URL, each tried up to `attempts` times.

    Args:
        urls: The Apprise URLs, for example `ntfy://ntfy.sh/topic` or `mailtos://…`.
        timeout: Seconds per try of a service.
        attempts: How often a service is tried.
    """

    def once(url: str, title: str, body: str) -> None:
        import apprise  # noqa: PLC0415 - loaded only when a notification is sent

        notifier = apprise.Apprise()
        notifier.add(url)
        if not notifier.notify(body=body, title=title, timeout=timeout):
            raise NotSentError

    def tried(url: str, title: str, body: str) -> bool:
        try:
            for attempt in retries.retry_context(on=NotSentError, attempts=attempts, timeout=None):
                with attempt:
                    once(url, title, body)
        except NotSentError:
            return False
        return True

    def send(title: str, body: str) -> bool:
        results = [tried(url, title, body) for url in urls]  # every service, also after a failure
        return all(results)

    return send


class NotificationHandler(logging.Handler):
    """Sends a notification for each record of a chosen event.

    Args:
        events: The events that notify.
        sender: Sends one notification.
        translator: The texts, `notification.<event>` with the event's fields.
        program: The program's name, in every title.
        timeout: Seconds `close` waits for notifications still being sent.
    """

    def __init__(
        self,
        events: Collection[Event],
        sender: Sender,
        translator: Translator,
        program: str,
        timeout: float,
    ) -> None:
        super().__init__(logging.DEBUG)
        self._events = frozenset(events)
        self._sender = sender
        self._translator = translator
        self._program = program
        self._timeout = timeout
        self._queue: queue.Queue[tuple[str, str] | None] = queue.Queue(_QUEUE_SIZE)
        self._thread = threading.Thread(  # no database
            target=self._send_all, name="notifications", daemon=True
        )
        self._thread.start()

    def emit(self, record: logging.LogRecord) -> None:
        """Queues a notification if the record is one of the chosen events; never blocks."""
        if not isinstance(record.msg, Event) or record.msg not in self._events:
            return
        if record.msg is Event.NOTIFICATION_FAILED:  # would notify about itself without end
            return
        fields = context_fields(record)
        try:
            self._queue.put_nowait((self._title(record.msg), self._body(record.msg, fields)))
        except queue.Full:
            self.handleError(record)

    def pass_on(self, event: str, fields: Mapping[str, object]) -> None:
        """Queues a notification for an event another process spooled, if it is a chosen one.

        The watcher and the stewards have no notifications of their own: the worker process passes
        their events on when it stores them (app/processes.py). Their fields were masked there.
        """
        try:
            chosen = Event(event)
        except ValueError:
            return
        if chosen not in self._events or chosen is Event.NOTIFICATION_FAILED:
            return
        with contextlib.suppress(queue.Full):
            self._queue.put_nowait((self._title(chosen), self._body(chosen, fields)))

    def close(self) -> None:
        """Sends what is queued, waiting at most `timeout` seconds, then stops the thread."""
        if self._thread.is_alive():
            with contextlib.suppress(queue.Full):
                self._queue.put(None, timeout=self._timeout)
            self._thread.join(self._timeout)
        super().close()

    def _title(self, event: Event) -> str:
        name = f"notification.name.{event.value}"
        shown = self._translator.text(name) if self._translator.has(name) else event.value
        return self._translator.text("notification.title", program=self._program, event=shown)

    def _body(self, event: Event, fields: Mapping[str, object]) -> str:
        key = f"notification.{event.value}"
        if self._translator.has(key):
            try:
                return self._translator.text(key, **self._readable(fields))
            except KeyError:  # a field the text names is missing in this record
                pass
        details = ", ".join(f"{name}={value}" for name, value in sorted(fields.items()))
        return self._translator.text("notification.event", event=event, details=details)

    def _readable(self, fields: Mapping[str, object]) -> dict[str, object]:
        """A job's state and an error's message key in the user's words, where texts exist."""
        readable = dict(fields)
        for field, prefix in (("state", "jobs.state"), ("error", "error")):
            key = f"{prefix}.{fields.get(field)}"
            if field in fields and self._translator.has(key):
                with contextlib.suppress(KeyError):  # a message that needs values not given
                    readable[field] = self._translator.text(key)
        return readable

    def _send_all(self) -> None:
        while (message := self._queue.get()) is not None:
            title, body = message
            try:
                sent = self._sender(title, body)
            except Exception:
                sent = False
            if not sent:
                logger.warning(Event.NOTIFICATION_FAILED, extra={"title": title})
