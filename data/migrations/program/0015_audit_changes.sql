-- What a command changed, value by value (LOG-14): a JSON array of {subject, before, after}, from the result of the
-- commands that report it (`set`, `import setting`, `edit preference`, the schedule commands); empty for the others.
ALTER TABLE audit ADD COLUMN changes TEXT NOT NULL DEFAULT '[]';
