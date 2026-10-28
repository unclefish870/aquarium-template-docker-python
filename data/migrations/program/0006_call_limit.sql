-- The per-account limit of expensive API commands (UI-18, `calls_per_minute` in the catalog): calls per account,
-- command and minute, in the database so that every worker counts the same (ARC-01). Old minutes are removed with
-- each call.
CREATE TABLE api_call (
    account TEXT NOT NULL,
    command TEXT NOT NULL REFERENCES command (key),
    minute INTEGER NOT NULL,          -- Unix time divided by 60
    calls INTEGER NOT NULL,
    PRIMARY KEY (account, command, minute)
) STRICT, WITHOUT ROWID;

CREATE INDEX api_call_command ON api_call (command);
CREATE INDEX api_call_minute ON api_call (minute);
