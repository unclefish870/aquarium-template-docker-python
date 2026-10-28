-- The process of a running job and the process that started it (DAT-10): a worker process that starts after a crash
-- ends the job processes its predecessor left behind, as at a shutdown. A job process whose parent is still the one
-- that started it, for example a CLI without `serve`, is not left behind. Both mean nothing once the job ended.
ALTER TABLE job ADD COLUMN pid INTEGER CHECK (pid > 0);
ALTER TABLE job ADD COLUMN parent INTEGER CHECK (parent > 0);
