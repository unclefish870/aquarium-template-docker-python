-- Fair slots, retries and learned demand for the queue (DAT-10).
-- attempt and due: a job that failed with exit code 4 waits for its next attempt; job_attempt keeps the
-- failed attempts. priority: from Django Tasks, higher runs sooner. cpu_seconds, max_rss and
-- run_seconds: what the job process used, as os.wait4 reports it, from which the slots learn each command's demand
--.
ALTER TABLE job ADD COLUMN priority INTEGER NOT NULL DEFAULT 0 CHECK (priority BETWEEN -100 AND 100);

ALTER TABLE job ADD COLUMN attempt INTEGER NOT NULL DEFAULT 1 CHECK (attempt >= 1);

ALTER TABLE job ADD COLUMN due TEXT;                 -- UTC, ISO 8601; NULL: at once

ALTER TABLE job ADD COLUMN cpu_seconds REAL;         -- user and system time of the job process and its children

ALTER TABLE job ADD COLUMN max_rss INTEGER;          -- bytes, the largest process of the job

ALTER TABLE job ADD COLUMN run_seconds REAL;         -- wall time of the job process

CREATE TABLE job_attempt (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES job (id) ON DELETE CASCADE,
    attempt INTEGER NOT NULL CHECK (attempt >= 1),  -- counts from 1 again after resume job or retry job
    started TEXT,
    ended TEXT NOT NULL,
    exit_code INTEGER NOT NULL,
    error TEXT,                                      -- message key below error.
    params TEXT,                                     -- JSON object of the message's values
    error_id TEXT
) STRICT;

CREATE INDEX job_attempt_job ON job_attempt (job_id, id);

CREATE INDEX job_demand ON job (command, id) WHERE cpu_seconds IS NOT NULL;
