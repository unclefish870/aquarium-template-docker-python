-- What a job process wrote to stdout and stderr, line by line (DAT-10): the executor passes every byte on to the
-- container's log unchanged and keeps the lines here, so that the interface shows a job's output. A job keeps its
-- newest lines (OUTPUT_KEPT_LINES), the lines go after `jobs.output_keep_days` and with their job (DAT-17).
CREATE TABLE job_output (
    id INTEGER PRIMARY KEY,           -- running number over all jobs; `after` of the next call
    job_id INTEGER NOT NULL REFERENCES job (id) ON DELETE CASCADE,
    stream TEXT NOT NULL CHECK (stream IN ('stdout', 'stderr')),
    text TEXT NOT NULL                -- one line without its line break, cut at OUTPUT_LINE_CHARS
) STRICT;

CREATE INDEX job_output_job ON job_output (job_id, id);

ALTER TABLE job ADD COLUMN output_dropped INTEGER NOT NULL DEFAULT 0 CHECK (output_dropped >= 0);  -- older lines gone
ALTER TABLE job ADD COLUMN output_removed INTEGER NOT NULL DEFAULT 0 CHECK (output_removed IN (0, 1));  -- all gone
