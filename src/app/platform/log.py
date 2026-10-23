"""Logging: logfmt (LOG-03), error IDs (LOG-05), secret masking (LOG-11), ring buffer (LOG-09).

The configuration comes from config/backend/logging.yaml (`dictConfig`); `configure` adds what only
the running program knows: console level, log files, the secret values.
"""

import logging
import logging.config
import threading
from collections import deque
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from app.kernel.errors import ConfigError, new_error_id
from app.kernel.events import Event
from app.kernel.settings import LogSettings
from app.platform.files import Document
from app.platform.secrets import SecretRegistry

MASK = "***"
# Field names whose values are always masked, matched as parts of the lowercase name.
_SENSITIVE = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "credential",
    "authorization",
    "cookie",
)
_RECORD_ATTRIBUTES = frozenset(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {
    "message",
    "asctime",
}
_FILE_HANDLERS = ("app_file", "error_file")
LOGGING_FILE = "config/backend/logging.yaml"
# The parts of logging.yaml the program fills in at start.
_REQUIRED = (
    "filters.secrets",
    "handlers.console",
    "handlers.app_file",
    "handlers.error_file",
    "root.handlers",
)
_ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def as_fields(values: Mapping[str, object]) -> dict[str, object]:
    """Returns values for `extra`; keys `LogRecord` reserves, such as `name`, become `name_`.

    Args:
        values: Context values, for example the parameters of an error.

    Returns:
        The values with safe keys.
    """
    return {f"{key}_" if key in _RECORD_ATTRIBUTES else key: value for key, value in values.items()}


def context_fields(record: logging.LogRecord) -> dict[str, object]:
    """Returns the fields a log call passed as `extra`.

    Args:
        record: The log record.

    Returns:
        The fields by name.
    """
    return {key: value for key, value in record.__dict__.items() if key not in _RECORD_ATTRIBUTES}


def event_name(record: logging.LogRecord) -> str:
    """Returns the event of a record; messages of libraries count as `external_message`.

    Args:
        record: The log record.

    Returns:
        The event name.
    """
    return record.msg.value if isinstance(record.msg, Event) else Event.EXTERNAL_MESSAGE.value


class ErrorIdFilter(logging.Filter):
    """Gives every ERROR and CRITICAL record an error ID unless the caller passed one."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Adds `error_id` where it is missing; never drops a record."""
        if record.levelno >= logging.ERROR and not hasattr(record, "error_id"):
            record.error_id = new_error_id()
        return True


class SecretFilter(logging.Filter):
    """Masks secret values and sensitive fields before any handler writes the record (LOG-11).

    Args:
        registry: The secret values read by the secrets reader.
    """

    def __init__(self, registry: SecretRegistry | None = None) -> None:
        super().__init__()
        self._registry = registry or SecretRegistry()

    def filter(self, record: logging.LogRecord) -> bool:
        """Masks in place; never drops a record."""
        values = self._registry.values()
        for key, value in context_fields(record).items():
            if any(part in key.lower() for part in _SENSITIVE):
                setattr(record, key, MASK)
            elif isinstance(value, str):
                setattr(record, key, _mask(value, values))
        if not isinstance(record.msg, Event):
            record.msg = _mask(_message(record), values)
            record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = _mask(logging.Formatter().formatException(record.exc_info), values)
        return True


class LogfmtFormatter(logging.Formatter):
    """Formats a record as one logfmt line (LOG-03).

    Args:
        traceback_block: Write the traceback as a readable block below the line, for error.log
            (LOG-08); otherwise it is one escaped field of the line.
    """

    def __init__(self, *, traceback_block: bool = False) -> None:
        super().__init__()
        self._traceback_block = traceback_block

    def format(self, record: logging.LogRecord) -> str:
        """Returns the logfmt line."""
        fields: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created)
            .astimezone()
            .isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "event": event_name(record),
        }
        if not isinstance(record.msg, Event):
            fields |= {"logger": record.name, "msg": record.getMessage()}
        fields |= context_fields(record)
        traceback = self._traceback(record)
        if record.exc_info and record.exc_info[0]:
            fields["exc_type"] = record.exc_info[0].__name__
        if traceback and not self._traceback_block:
            fields["traceback"] = traceback
        line = " ".join(f"{key}={_logfmt_value(value)}" for key, value in fields.items())
        if traceback and self._traceback_block:
            return line + "\n" + "\n".join(f"    {part}" for part in traceback.splitlines())
        return line

    def _traceback(self, record: logging.LogRecord) -> str:
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        return record.exc_text or ""


@dataclass(frozen=True, slots=True)
class LogEntry:
    """One event kept for the status page (LOG-09)."""

    ts: datetime
    level: str
    event: str
    error_id: str | None
    fields: Mapping[str, object]


class RingBufferHandler(logging.Handler):
    """Keeps the latest warnings, errors and the given events in memory, never on disk (LOG-09).

    Errors are kept apart from the rest, so that a flood of warnings, such as refused requests
    anyone can cause, never pushes an error out.

    Args:
        capacity: How many errors, and how many other entries, are kept.
        events: Events kept at any level, for example the job events.
    """

    def __init__(self, capacity: int, events: Iterable[Event] = ()) -> None:
        super().__init__()
        self._entries: deque[tuple[int, LogEntry]] = deque(maxlen=capacity)
        self._errors: deque[tuple[int, LogEntry]] = deque(maxlen=capacity)
        self._count = 0
        self._events = frozenset(events)
        self._lock_entries = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        """Stores the record if it is a warning or above, or one of the kept events."""
        if record.levelno < logging.WARNING and not (
            isinstance(record.msg, Event) and record.msg in self._events
        ):
            return
        fields = context_fields(record)
        entry = LogEntry(
            ts=datetime.fromtimestamp(record.created).astimezone(),
            level=record.levelname.lower(),
            event=event_name(record),
            error_id=str(fields.pop("error_id")) if "error_id" in fields else None,
            fields=fields,
        )
        with self._lock_entries:
            self._count += 1
            kept = self._errors if record.levelno >= logging.ERROR else self._entries
            kept.append((self._count, entry))

    def entries(self) -> list[LogEntry]:
        """Returns the kept entries, newest last."""
        with self._lock_entries:
            return [entry for _, entry in sorted([*self._entries, *self._errors])]


def configure(
    config: Document,
    *,
    console_level: int,
    settings: LogSettings,
    folder: Path,
    registry: SecretRegistry,
) -> None:
    """Configures logging once for the whole process (LOG-02).

    If the log files cannot be opened, for example because the volume is not writable, the program
    logs to stderr only and says so, so that it stays usable and `set log.files false` still works.

    Args:
        config: The content of logging.yaml.
        console_level: The level of the stderr handler: from -v and -q for commands, from the
            settings for services.
        settings: The log settings; `files` switches the log files on (LOG-08).
        folder: Where the log files go.
        registry: The secret values to mask.

    Raises:
        ConfigError: logging.yaml lacks a part the program fills in, or `dictConfig` rejects it.
    """
    missing = [part for part in _REQUIRED if not _has(config, part)]
    if missing:
        raise ConfigError(
            "config_key_invalid", file=LOGGING_FILE, key=missing[0], detail="is missing"
        )
    try:
        if settings.files:
            folder.mkdir(parents=True, exist_ok=True)
        logging.config.dictConfig(_dict_config(config, console_level, settings, folder, registry))
    except (OSError, ValueError, TypeError, AttributeError, ImportError) as error:
        if not settings.files:
            raise ConfigError("config_invalid", file=LOGGING_FILE, detail=str(error)) from error
        without_files = replace(settings, files=False)
        logging.config.dictConfig(
            _dict_config(config, console_level, without_files, folder, registry)
        )
        logging.getLogger(__name__).warning(
            Event.LOG_FILES_UNAVAILABLE, extra={"folder": str(folder), "reason": str(error)}
        )


def _dict_config(
    config: Document,
    console_level: int,
    settings: LogSettings,
    folder: Path,
    registry: SecretRegistry,
) -> Document:
    """Turns logging.yaml into the `dictConfig` input for this process."""
    dict_config: Document = {
        key: value
        for key, value in config.items()
        if key not in {"schema_version", "user_overridable"}
    }
    dict_config["filters"] = {
        **config["filters"],
        "secrets": {**config["filters"]["secrets"], "registry": registry},
    }
    handlers = {name: dict(handler) for name, handler in config["handlers"].items()}
    handlers["console"]["level"] = console_level
    root = dict(config["root"])
    if settings.files:
        handlers["app_file"] |= {
            "level": settings.level.upper(),
            "filename": str(folder / "app.log"),
        }
        handlers["error_file"] |= {"filename": str(folder / "error.log")}
        for name in _FILE_HANDLERS:
            handlers[name] |= {
                "maxBytes": settings.file_max_bytes,
                "backupCount": settings.file_count,
            }
    else:
        for name in _FILE_HANDLERS:
            del handlers[name]
        root["handlers"] = [name for name in root["handlers"] if name not in _FILE_HANDLERS]
    return dict_config | {"handlers": handlers, "root": root}


def _has(config: Document, dotted: str) -> bool:
    node: Any = config  # Any (QUA-02): parsed YAML, untyped until checked here
    for part in dotted.split("."):
        if not isinstance(node, Mapping) or part not in node:
            return False
        node = node[part]
    return True


@contextmanager
def console_level(level: int | None) -> Iterator[None]:
    """Sets the stderr log level for one command, for example `-v` in the shell; `None` keeps it.

    Args:
        level: The level for the command, or `None`.

    Returns:
        A context in which the level applies.
    """
    handler = logging.getHandlerByName("console")
    if handler is None or level is None:
        yield
        return
    previous = handler.level
    handler.setLevel(level)
    try:
        yield
    finally:
        handler.setLevel(previous)


def _message(record: logging.LogRecord) -> str:
    try:
        return record.getMessage()
    except TypeError, ValueError:  # a library passed arguments that do not fit its format string
        return str(record.msg)


def _mask(text: str, values: frozenset[str]) -> str:
    # Longest first: a secret that contains another one is masked whole, not partly.
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, MASK)
    return text


def _logfmt_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    text = "" if value is None else str(value)
    if text and not any(char in text for char in ' ="\\') and text.isprintable():
        return text
    return '"' + "".join(_ESCAPES.get(char) or _printable(char) for char in text) + '"'


# The last code point an escape with four hex digits can write; above it, eight.
_LAST_FOUR_DIGITS = 0xFFFF


def escaped(char: str) -> str:
    """The character as a backslash escape, u and four hex digits or U and eight (log, terminal)."""
    code = ord(char)
    return f"\\u{code:04x}" if code <= _LAST_FOUR_DIGITS else f"\\U{code:08x}"


def _printable(char: str) -> str:
    return char if char.isprintable() else escaped(char)
