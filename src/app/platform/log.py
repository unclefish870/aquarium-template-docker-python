"""Logging: logfmt (LOG-03), error IDs (LOG-05), secret masking (LOG-11).

The configuration comes from config/backend/logging.yaml (`dictConfig`); `configure` adds what only
the running program knows: console level, log files, the secret values.
"""

import fcntl
import logging
import logging.config
import logging.handlers
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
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
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:  # also a text a library's own handler formatted before
            record.exc_text = _mask(record.exc_text, values)
        return True


class SharedFileHandler(logging.handlers.RotatingFileHandler):
    """A rotating log file that several processes write at the same time (LOG-08, UI-02).

    The web workers, the worker process and the job processes all write /config/logs. The standard
    handler decides on its own when to rotate: each process renames the file when its own count
    says so, and the others keep writing into the renamed file, so lines land in old files or get
    lost. Here a lock file next to the log makes "rotate if needed, then write" one step for every
    process, and a process whose file another one rotated opens the new file first.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the arguments of RotatingFileHandler
        self,
        filename: str,
        mode: str = "a",
        maxBytes: int = 0,  # noqa: N803 - the name dictConfig passes
        backupCount: int = 0,  # noqa: N803 - the name dictConfig passes
        encoding: str | None = None,
        delay: bool = False,
        errors: str | None = None,
    ) -> None:
        super().__init__(filename, mode, maxBytes, backupCount, encoding, delay, errors)
        path = Path(self.baseFilename)
        self._lock_path = path.with_name(f".{path.name}.lock")
        self._lock_file: int | None = None

    def emit(self, record: logging.LogRecord) -> None:
        """Writes the line under the lock, after a rotation if the file is full."""
        try:
            with self._shared():
                super().emit(record)
        except Exception:
            self.handleError(record)

    def close(self) -> None:
        """Closes the file and the lock file."""
        if self._lock_file is not None:
            os.close(self._lock_file)
            self._lock_file = None
        super().close()

    @contextmanager
    def _shared(self) -> Iterator[None]:
        if self._lock_file is None:
            flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
            self._lock_file = os.open(self._lock_path, flags, 0o660)
        fcntl.flock(self._lock_file, fcntl.LOCK_EX)
        try:
            if self.stream is not None and self._rotated_elsewhere():
                self.stream.close()
                self.stream = None  # FileHandler opens it again
            if self.stream is not None:
                self.stream.seek(0, os.SEEK_END)  # what the others wrote counts for the size
            yield
        finally:
            fcntl.flock(self._lock_file, fcntl.LOCK_UN)

    def _rotated_elsewhere(self) -> bool:
        try:
            current = Path(self.baseFilename).stat().st_ino
        except FileNotFoundError:
            return True
        return self.stream is None or current != os.fstat(self.stream.fileno()).st_ino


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
    dict_config: Document = {key: value for key, value in config.items() if key != "schema_version"}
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
