-- Schedules (DAT-16): a command line of the catalog and when it runs, as a cron string in local time.
-- The clock loop of the worker process queues each run as a job; job.schedule names the schedule of a run. The backup
-- schedule is a preset entry, off until the user turns it on (BAK-06); it replaces backup.schedule.* of the YAML.
CREATE TABLE schedule (
    name TEXT PRIMARY KEY CHECK (length(name) BETWEEN 1 AND 64),
    cron TEXT NOT NULL,               -- five fields
    line TEXT NOT NULL,               -- the command line as given, for example "verify <backup name>"
    command TEXT NOT NULL,            -- the catalog key it names
    arguments TEXT NOT NULL,          -- JSON object of the use case's arguments
    owner TEXT,                       -- the account; NULL for the terminal and preset entries
    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    due TEXT,                         -- UTC, ISO 8601; the next time, NULL while it is off
    last_job INTEGER,                 -- the job of its last run
    reported_job INTEGER,             -- the last run whose outcome the clock looked at
    created TEXT NOT NULL,
    updated TEXT NOT NULL
) STRICT;

CREATE INDEX schedule_due ON schedule (due) WHERE enabled = 1;

INSERT INTO schedule (name, cron, line, command, arguments, owner, enabled, created, updated)
VALUES ('backup', '0 3 * * *', 'backup', 'backup', '{}', NULL, 0,
        strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'));

ALTER TABLE job ADD COLUMN schedule TEXT;   -- the schedule whose run it is

CREATE INDEX job_schedule ON job (schedule, id) WHERE schedule IS NOT NULL;
