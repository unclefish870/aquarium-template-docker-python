-- The audit log (LOG-14): every command with `changes_data` or `deletes_data`, through every way, with its result.
-- Secret arguments are masked before they are stored; the worker process removes old entries (`log.audit_keep_days`).
CREATE TABLE audit (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,                 -- UTC, ISO 8601
    actor TEXT,                       -- the account; NULL in a terminal, where whoever runs the CLI is an admin
    way TEXT NOT NULL CHECK (way IN ('cli', 'web', 'api', 'mcp', 'schedule')),
    command TEXT NOT NULL REFERENCES command (key),
    arguments TEXT NOT NULL,          -- JSON object, secret arguments masked
    exit_code INTEGER NOT NULL,
    error TEXT                        -- message key below error. of a failed command
) STRICT;

CREATE INDEX audit_at ON audit (at);
CREATE INDEX audit_command ON audit (command);
CREATE INDEX audit_actor ON audit (actor, at);
