-- Jobs and their items (DAT-10), building block `jobs`. A job's state is derived from `status` and whether a process
-- holds its lock file in /data/locks: `running` without a holder is an interrupted job.
CREATE TABLE job (
    id INTEGER PRIMARY KEY,
    task TEXT NOT NULL,
    arguments TEXT NOT NULL,          -- JSON object of the task's arguments
    status TEXT NOT NULL CHECK (status IN ('running', 'stopped', 'finished')),
    listed INTEGER NOT NULL DEFAULT 0 CHECK (listed IN (0, 1)),
    stop_requested INTEGER NOT NULL DEFAULT 0 CHECK (stop_requested IN (0, 1)),
    created TEXT NOT NULL,            -- UTC, ISO 8601
    updated TEXT NOT NULL
) STRICT;

CREATE TABLE job_item (
    id INTEGER PRIMARY KEY,           -- the order in which the items are processed
    job_id INTEGER NOT NULL REFERENCES job (id) ON DELETE CASCADE,
    item TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'done', 'skipped', 'failed')),
    error TEXT,                       -- message key below error. of a failed item
    params TEXT,                      -- JSON object of the message's values
    exit_code INTEGER,
    error_id TEXT,
    UNIQUE (job_id, item)
) STRICT;

CREATE INDEX job_item_state ON job_item (job_id, state, id);
