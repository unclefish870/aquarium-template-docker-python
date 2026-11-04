-- The values users stored for the settings of config/settings/settings.xml (FMT-07): only those that differ from the
-- default, each in its scope. The definition decides which keys and values are valid; the start check applies renamed
-- and removed keys and reports the other values it ignores.
CREATE TABLE setting (
    scope TEXT NOT NULL CHECK (scope IN ('system', 'role', 'user')),
    subject TEXT NOT NULL,            -- '' for system, the role for role, the account name for user
    key TEXT NOT NULL,                -- the dotted key, for example log.level
    value TEXT NOT NULL,              -- the value in text form, as `set` shows it
    CHECK ((scope = 'system') = (subject = '')),
    PRIMARY KEY (scope, subject, key)
) STRICT, WITHOUT ROWID;

-- The version of the stored settings: every change raises it in the same transaction. A change through the API names
-- the version it read (UI-18), and every process reads the settings again when it differs from the one it knows.
CREATE TABLE settings_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL CHECK (version >= 0)
) STRICT;
INSERT INTO settings_version (id, version) VALUES (1, 0);
