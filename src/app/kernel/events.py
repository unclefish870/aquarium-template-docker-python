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
    SETTINGS_MIGRATED = "settings_migrated"
    SETTINGS_CHANGED = "settings_changed"
    SETTINGS_EXPORTED = "settings_exported"
    SETTINGS_IMPORTED = "settings_imported"
    SETTINGS_RECEIVED = "settings_received"
    PREFERENCES_EXPORTED = "preferences_exported"
    SETTINGS_KEY_IGNORED = "settings_key_ignored"
    DATA_VOLUME_SET_UP = "data_volume_set_up"
    DATA_VOLUME_FOLDER_CREATED = "data_volume_folder_created"
    DATA_VOLUME_ACCEPTED = "data_volume_accepted"
    LOG_FILES_UNAVAILABLE = "log_files_unavailable"
    SECRET_FROM_ENVIRONMENT = "secret_from_environment"  # noqa: S105 - an event name, no secret
    MIGRATION_APPLIED = "migration_applied"
    EXTERNAL_DB_NOT_MIGRATED = "external_db_not_migrated"  # aquarium:block external-db
    # aquarium:begin block external-db
    EXTERNAL_DB_OLD_TABLES = "external_db_old_tables"  # aquarium:part database-servers
    # aquarium:end block external-db
    UPDATE_STARTED = "update_started"
    UPDATE_FINISHED = "update_finished"
    UPDATE_ROLLED_BACK = "update_rolled_back"
    UPDATE_FAILED_MODE = "update_failed_mode"
    SHIPPED_LOADED = "shipped_loaded"
    DATA_PRUNED = "data_pruned"
    DATA_CAPPED = "data_capped"
    AUDIT_FAILED = "audit_failed"
    AUDIT_LOST = "audit_lost"
    EVENT_SPOOL_DROPPED = "event_spool_dropped"
    FOLLOWUP_FAILED = "followup_failed"
    REQUEST_REPEATED = "request_repeated"
    REQUEST_CONFLICT = "request_conflict"
    REQUEST_TWO_DATABASES = "request_two_databases"
    UPKEEP_FAILED = "upkeep_failed"
    EXECUTOR_FAILED = "executor_failed"
    METRICS_FAILED = "metrics_failed"
    # aquarium:begin part rack-cache
    CACHE_FAILED = "cache_failed"
    CACHE_ENTRY_REFUSED = "cache_entry_refused"
    CACHE_NEARLY_FULL = "cache_nearly_full"  # the rack cache reached 80% of its ceiling
    # aquarium:end part rack-cache
    CALL_COUNTS_FAILED = "call_counts_failed"
    REFERENCE_BUILT = "reference_built"
    REFERENCE_KEPT = "reference_kept"
    JOB_QUEUED = "job_queued"
    JOB_MERGED = "job_merged"
    JOB_REQUEUED = "job_requeued"
    JOB_STARTED = "job_started"
    JOB_FINISHED = "job_finished"
    JOB_ITEM_FAILED = "job_item_failed"
    JOB_END_NOT_RECORDED = "job_end_not_recorded"
    JOB_STOP_REQUESTED = "job_stop_requested"
    JOB_WAITING = "job_waiting"  # a job asks for a person's approval (DAT-10)
    JOB_DECIDED = "job_decided"  # approved, rejected, or nobody answered in time
    JOB_TIME_LIMIT = "job_time_limit"
    JOB_RETRY = "job_retry"
    SCHEDULE_CHANGED = "schedule_changed"
    SCHEDULE_QUEUED = "schedule_queued"
    SCHEDULE_SKIPPED = "schedule_skipped"
    SCHEDULE_REFUSED = "schedule_refused"
    SCHEDULE_FAILED = "schedule_failed"
    JOB_INTERRUPTED = "job_interrupted"
    JOB_PROCESS_FAILED = "job_process_failed"
    JOB_OUTPUT_FAILED = "job_output_failed"
    JOB_UNDONE = "job_undone"
    TOOL_FAILED = "tool_failed"
    TOOL_UNUSABLE = "tool_unusable"  # the start found a tool missing, failing or not fitting
    TOOLS_RECORDED = "tools_recorded"  # the start replaced the tool directory (DAT-07)
    TOOLS_NOT_RECORDED = "tools_not_recorded"
    DOCUMENTS_NOT_WRITTEN = "documents_not_written"  # a file could not be written (DAT-07)
    SCRIBE_STARTED = "scribe_started"  # aquarium:variant reef
    BACKUP_CREATED = "backup_created"
    BACKUP_FAILED = "backup_failed"
    BACKUP_DROPPED = "backup_dropped"  # a waiting backup beyond `backup.keep` was removed
    BACKUP_RESTORED = "backup_restored"
    BACKUP_OTHER_KEY = "backup_other_key"
    RESTORE_CHECKED = "restore_checked"  # what /data holds against the restored data (BAK-08)
    OUTBOX_WAITING = "outbox_waiting"  # a backup or export waits for the data volume
    OUTBOX_DELIVERED = "outbox_delivered"
    UPLOAD_STARTED = "upload_started"
    UPLOAD_FINISHED = "upload_finished"
    UPLOAD_FAILED = "upload_failed"
    UPLOAD_CANCELED = "upload_canceled"
    DOWNLOAD_STARTED = "download_started"
    LIST_EXPORTED = "list_exported"
    NOTIFICATION_FAILED = "notification_failed"
    PASSWORD_CHANGED = "password_changed"  # noqa: S105 - an event's name, no password
    WEB_STARTED = "web_started"
    WEB_STOPPED = "web_stopped"
    PROCESS_RESTARTED = "process_restarted"
    STEWARD_GAVE_UP = "steward_gave_up"
    STEWARD_POISON_REQUEST = "steward_poison_request"
    STEWARD_ANSWER_BROKEN = "steward_answer_broken"
    STEWARD_ANSWER_RESUMED = "steward_answer_resumed"
    STEWARD_COMPLAINED = "steward_complained"
    STEWARD_CALL_RESTARTED = "steward_call_restarted"
    STEWARD_CALL_NOT_RESTARTED = "steward_call_not_restarted"
    STEWARD_CALL_POISON = "steward_call_poison"
    STEWARD_CALL_LOST = "steward_call_lost"
    STEWARD_CALL_UNMARKED = "steward_call_unmarked"
    PROCESS_FAILED = "process_failed"
    MEMORY_STAGE = "memory_stage"
    MEMORY_BUDGET = "memory_budget"
    CAPACITY_STEP = "capacity_step"
    CAPACITY_LIMITED = "capacity_limited"
    WORKER_DRAINED = "worker_drained"
    RESTORE_SWITCH = "restore_switch"
    WATCHER_STARTED = "watcher_started"
    WATCHER_PROCESS_ENDED = "watcher_process_ended"
    WATCHER_FROZEN = "watcher_frozen"
    WATCHER_RECOVERED = "watcher_recovered"
    WATCHER_FAILED = "watcher_failed"
    WATCHER_REQUEST_STUCK = "watcher_request_stuck"
    WATCHER_UNHEALTHY = "watcher_unhealthy"
    WATCHER_ORPHAN_ENDED = "watcher_orphan_ended"
    WATCHER_LIFETIME_ENDED = "watcher_lifetime_ended"
    WATCHER_COMPLAINT = "watcher_complaint"
    WATCHER_PROBE_FAILED = "watcher_probe_failed"
    WATCHER_PROBE_LATE = "watcher_probe_late"
    WATCHER_HEARTBEAT_FAILED = "watcher_heartbeat_failed"
    WATCHER_PROBE_UNENDED = "watcher_probe_unended"
    WATCHER_KILL_REFUSED = "watcher_kill_refused"
    WEB_REQUEST = "web_request"
    BROWSER_ERROR = "browser_error"
    BROWSER_ERRORS_DROPPED = "browser_errors_dropped"
    WEB_SETUP_CODE = "web_setup_code"
    SETUP_RESTORE = "setup_restore"
    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    REQUEST_REJECTED = "request_rejected"
    PROXY_NOT_TRUSTED = "proxy_not_trusted"
    ACCOUNT_CREATED = "account_created"
    ACCOUNT_DELETED = "account_deleted"
    ACCOUNT_CLEANUP_FAILED = "account_cleanup_failed"
    ACCOUNT_ROLE_CHANGED = "account_role_changed"
    ROLE_CREATED = "role_created"
    ROLE_CHANGED = "role_changed"
    ROLE_RENAMED = "role_renamed"
    ROLE_DELETED = "role_deleted"
    TWO_FACTOR_ENABLED = "two_factor_enabled"  # aquarium:block two-factor
    TWO_FACTOR_DISABLED = "two_factor_disabled"  # aquarium:block two-factor
    TWO_FACTOR_UNREADABLE = "two_factor_unreadable"  # aquarium:block two-factor
    RECOVERY_CODE_USED = "recovery_code_used"  # aquarium:block two-factor
    # aquarium:begin block user-secrets
    VAULT_ENTRY_CHANGED = "vault_entry_changed"
    VAULT_ENTRY_UNREADABLE = "vault_entry_unreadable"
    # aquarium:end block user-secrets
    ACCESS_CREATED = "access_created"  # aquarium:block external-access
    ACCESS_FIRST_USED = "access_first_used"  # aquarium:block external-access
    ACCESS_REFUSED = "access_refused"  # aquarium:block external-access
    ACCESS_REVOKED = "access_revoked"  # aquarium:block external-access
    ACCESS_WITHOUT_HTTPS = "access_without_https"  # aquarium:block external-access
    MCP_CALL = "mcp_call"  # aquarium:block external-access
    MCP_STARTED = "mcp_started"  # aquarium:block external-access
    MCP_STOPPED = "mcp_stopped"  # aquarium:block external-access
    MCP_CLIENT_REGISTERED = "mcp_client_registered"  # aquarium:block external-access
    OUTGOING_CALL = "outgoing_call"
    OUTGOING_FAILED = "outgoing_failed"
    CONNECTION_CREATED = "connection_created"
    CONNECTION_CHANGED = "connection_changed"
    CONNECTION_DELETED = "connection_deleted"
    CONNECTION_SECRET_UNREADABLE = "connection_secret_unreadable"  # noqa: S105 - an event's name
    WEBHOOK_CREATED = "webhook_created"
    WEBHOOK_DELETED = "webhook_deleted"
    WEBHOOK_DELIVERED = "webhook_delivered"
    WEBHOOK_FAILED = "webhook_failed"
    # A call to the outside failed and is tried again after a pause (platform/retries.py).
    RETRY_SCHEDULED = "retry_scheduled"
    # A message from a library that does not log Aquarium events; the formatter keeps its text.
    EXTERNAL_MESSAGE = "external_message"


@runtime_checkable
class ItemCounts(Protocol):
    """A result of a command that processed items, for the counts of `run_finished` (LOG-06)."""

    def item_counts(self) -> tuple[int, int, int]:
        """Returns how many items were done, skipped and failed."""
        ...
