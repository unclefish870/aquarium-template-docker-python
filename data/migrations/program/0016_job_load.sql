-- What a running job uses now (UI-13): the executor measures the job process and its children every few seconds.
-- cpu_percent: percent of one core since the measurement before; rss: bytes in memory. Kept as the last measurement
-- once the job ended; the job and status pages then show cpu_seconds, run_seconds and max_rss instead.
ALTER TABLE job ADD COLUMN cpu_percent REAL;
ALTER TABLE job ADD COLUMN rss INTEGER;
