-- The event table (LOG-09): warnings and above, and the kept events, from every process, after the secret filter.
-- The running ID lets the interface ask for what is new (`after=<id>`); the worker process removes old entries
-- (`log.events_keep_days`).
CREATE TABLE event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- never reused, also after old entries were removed
    at TEXT NOT NULL,                 -- UTC, ISO 8601
    level TEXT NOT NULL CHECK (level IN ('debug', 'info', 'warning', 'error', 'critical')),
    event TEXT NOT NULL,
    error_id TEXT,
    fields TEXT NOT NULL              -- JSON object of the event's fields
) STRICT;

CREATE INDEX event_at ON event (at);
