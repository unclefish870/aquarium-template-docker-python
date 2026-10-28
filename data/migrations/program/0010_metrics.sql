-- The counters of /metrics (LOG-13): requests per route, method and status, and the waits for SQLite's write lock.
-- Every process adds what it counted every few seconds (platform/metrics.py), so that the numbers are the sum over all
-- web workers, the worker process and the job processes (ARC-01). A row only grows; durations in milliseconds.
CREATE TABLE metric (
    name TEXT NOT NULL,               -- request, sqlite_wait
    labels TEXT NOT NULL,             -- in the text format of /metrics, for example method="GET",status="200"
    count INTEGER NOT NULL CHECK (count >= 0),
    total_ms REAL NOT NULL CHECK (total_ms >= 0),
    max_ms REAL NOT NULL CHECK (max_ms >= 0),
    PRIMARY KEY (name, labels)
) STRICT, WITHOUT ROWID;
