-- Sample reference table of the template (DAT-03, DAT-09): file extensions and their media types. Replace it with
-- the program's own reference data; the seed with the same name, data/seed/media_type.csv, fills it.
CREATE TABLE media_type (
    extension TEXT PRIMARY KEY,
    media_type TEXT NOT NULL
) STRICT, WITHOUT ROWID;
