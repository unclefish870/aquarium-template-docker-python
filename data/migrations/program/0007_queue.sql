PRAGMA foreign_keys = OFF;
-- One queue for every long-running command (DAT-10): each call is a job, waiting until the worker process takes
-- it. Item jobs (`run <task>`) keep their items in job_item; other commands store their result. The table is built
-- anew, because SQLite changes a CHECK constraint only that way; foreign keys are off meanwhile, so that dropping the
-- old table does not empty job_item and undo_change (Database._migration).
CREATE TABLE job_new (
    id INTEGER PRIMARY KEY,
    command TEXT NOT NULL,            -- the catalog key, for example backup or dump
    task TEXT,                        -- the task of an item job; NULL for every other command
    arguments TEXT NOT NULL,          -- JSON object of the use case's arguments
    actor TEXT,                       -- the account; NULL in a terminal
    way TEXT NOT NULL CHECK (way IN ('cli', 'web', 'api', 'mcp', 'schedule')),
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'stopped', 'finished')),
    listed INTEGER NOT NULL DEFAULT 0 CHECK (listed IN (0, 1)),
    stop_requested INTEGER NOT NULL DEFAULT 0 CHECK (stop_requested IN (0, 1)),
    time_limit INTEGER,               -- seconds; NULL without a limit
    created TEXT NOT NULL,            -- UTC, ISO 8601
    updated TEXT NOT NULL,
    started TEXT,                     -- when a job process took it last
    ended TEXT,
    exit_code INTEGER,                -- of a finished or stopped job
    result TEXT,                      -- JSON of the command's result, as --json writes it
    error TEXT,                       -- message key below error. of a failed job
    params TEXT,                      -- JSON object of the message's values
    error_id TEXT
) STRICT;

INSERT INTO job_new (id, command, task, arguments, way, status, listed, stop_requested, created, updated, started)
SELECT id, 'run_' || task, task, arguments, 'cli', status, listed, stop_requested, created, updated, created FROM job;

DROP TABLE job;

ALTER TABLE job_new RENAME TO job;

CREATE INDEX job_queue ON job (status, id);
