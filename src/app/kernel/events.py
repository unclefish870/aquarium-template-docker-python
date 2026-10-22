"""The names of all log events (LOG-06), documented in docs/operations.md.

Every log call passes one member as its message and the context as `extra` fields:

    logger.warning(Event.SETTINGS_KEY_IGNORED, extra={"key": key})
"""

from enum import StrEnum


class Event(StrEnum):
    """Log event names; blocks and projects add theirs here."""

    RUN_STARTED = "run_started"
    RUN_FINISHED = "run_finished"
    COMMAND_REJECTED = "command_rejected"
    COMMAND_FAILED = "command_failed"
    UNEXPECTED_ERROR = "unexpected_error"
    SETTINGS_CREATED = "settings_created"
    SETTINGS_MIGRATED = "settings_migrated"
    SETTINGS_CHANGED = "settings_changed"
    SETTINGS_KEY_IGNORED = "settings_key_ignored"
    SETTINGS_DAMAGED = "settings_damaged"
    LOG_FILES_UNAVAILABLE = "log_files_unavailable"
    SECRET_FROM_ENVIRONMENT = "secret_from_environment"  # noqa: S105 - an event name, no secret
    # A message from a library that does not log Aquarium events; the formatter keeps its text.
    EXTERNAL_MESSAGE = "external_message"
