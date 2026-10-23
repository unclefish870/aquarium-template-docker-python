"""The names of all log events (LOG-06), documented in docs/operations.md.

Every log call passes one member as its message and the context as `extra` fields:

    logger.warning(Event.SETTINGS_KEY_IGNORED, extra={"key": key})
"""

from enum import StrEnum
from typing import Protocol, runtime_checkable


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
    MIGRATION_APPLIED = "migration_applied"  # aquarium:block user-db
    DUMP_WRITTEN = "dump_written"  # aquarium:block user-db
    REFERENCE_BUILT = "reference_built"  # aquarium:block reference-db
    REFERENCE_KEPT = "reference_kept"  # aquarium:block reference-db
    JOB_STARTED = "job_started"  # aquarium:block jobs
    JOB_FINISHED = "job_finished"  # aquarium:block jobs
    JOB_ITEM_FAILED = "job_item_failed"  # aquarium:block jobs
    JOB_STOP_REQUESTED = "job_stop_requested"  # aquarium:block jobs
    JOB_UNDONE = "job_undone"  # aquarium:block data-protection
    TOOL_FAILED = "tool_failed"  # aquarium:block tool-adapter
    BACKUP_CREATED = "backup_created"  # aquarium:block backup
    BACKUP_FAILED = "backup_failed"  # aquarium:block backup
    BACKUP_RESTORED = "backup_restored"  # aquarium:block backup
    NOTIFICATION_FAILED = "notification_failed"  # aquarium:block notifications
    PASSWORD_CHANGED = "password_changed"  # noqa: S105  aquarium:block web
    WEB_STARTED = "web_started"  # aquarium:block web
    WEB_STOPPED = "web_stopped"  # aquarium:block web
    WEB_REQUEST = "web_request"  # aquarium:block web
    WEB_SETUP_CODE = "web_setup_code"  # aquarium:block web
    LOGIN_SUCCEEDED = "login_succeeded"  # aquarium:block web
    LOGIN_FAILED = "login_failed"  # aquarium:block web
    REQUEST_REJECTED = "request_rejected"  # aquarium:block web
    ACCOUNT_CREATED = "account_created"  # aquarium:block web-django
    WEB_MIGRATION_APPLIED = "web_migration_applied"  # aquarium:block web-django
    # A message from a library that does not log Aquarium events; the formatter keeps its text.
    EXTERNAL_MESSAGE = "external_message"


@runtime_checkable
class ItemCounts(Protocol):
    """A result of a command that processed items, for the counts of `run_finished` (LOG-06)."""

    def item_counts(self) -> tuple[int, int, int]:
        """Returns how many items were done, skipped and failed."""
        ...
