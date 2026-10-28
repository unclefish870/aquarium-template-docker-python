-- The undo log (DAT-12), building block `data-protection`: every file a job is about to change, with the copy of the
-- original in protection.originals; `undo job` brings them back, newest change first.
CREATE TABLE undo_change (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES job (id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    original TEXT,                    -- the copy; NULL if the file did not exist, so undo removes it
    result TEXT,                      -- SHA-256 of what the change left; a file that differs now is left alone
    created TEXT NOT NULL,            -- UTC, ISO 8601
    undone TEXT                       -- when it was undone
) STRICT;

CREATE INDEX undo_change_job ON undo_change (job_id, id);
