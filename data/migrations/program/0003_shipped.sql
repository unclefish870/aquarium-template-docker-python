-- The program's own information, mirrored from the files in Git at start (DAT-15): the command catalog and the texts.
-- The files stay the source; `shipped` holds the checksum each mirror was loaded from, so that a start reloads only
-- what changed. A command that left the catalog stays as `current = 0`, so that the audit and schedules keep their
-- references to it.
CREATE TABLE shipped (
    name TEXT PRIMARY KEY,            -- `catalog` or `texts`
    digest TEXT NOT NULL,             -- SHA-256 of what was loaded
    loaded TEXT NOT NULL              -- UTC, ISO 8601
) STRICT;

CREATE TABLE command (
    key TEXT PRIMARY KEY,             -- for example `dir_job`
    name TEXT NOT NULL,               -- as it is typed, for example `dir job`
    level TEXT NOT NULL,              -- who may run it (CLI-07)
    changes_data INTEGER NOT NULL CHECK (changes_data IN (0, 1)),
    deletes_data INTEGER NOT NULL CHECK (deletes_data IN (0, 1)),
    current INTEGER NOT NULL DEFAULT 1 CHECK (current IN (0, 1))
) STRICT;

CREATE TABLE command_argument (
    command TEXT NOT NULL REFERENCES command (key) ON DELETE CASCADE,
    position INTEGER NOT NULL,        -- the order in the catalog
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (command, position)
) STRICT;

CREATE TABLE text (
    language TEXT NOT NULL,           -- for example `en`
    key TEXT NOT NULL,                -- dotted, for example `error.path_not_allowed`
    value TEXT NOT NULL,
    PRIMARY KEY (language, key)
) STRICT;
