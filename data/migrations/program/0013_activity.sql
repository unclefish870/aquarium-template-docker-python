-- The last day of the program for the status page (UI-13): once a minute the worker process stores what it measured.
-- The table keeps 24 hours; each round removes what is older (DAT-17), so it never holds more than 1441 rows.
CREATE TABLE activity (
    at TEXT PRIMARY KEY,              -- the start of the minute, UTC, ISO 8601
    memory_used INTEGER,              -- bytes; NULL when they could not be read
    memory_limit INTEGER,             -- the container's limit or the machine's memory
    memory_pressure REAL,             -- percent of the minute in which tasks waited for memory
    stage INTEGER,                    -- the stage of the memory emergency mode; NULL without serve
    jobs_running INTEGER NOT NULL CHECK (jobs_running >= 0),
    jobs_waiting INTEGER NOT NULL CHECK (jobs_waiting >= 0),
    requests_total INTEGER NOT NULL CHECK (requests_total >= 0),  -- the requests of /metrics so far
    requests INTEGER CHECK (requests >= 0)  -- in this minute; NULL without the minute before
) STRICT, WITHOUT ROWID;
