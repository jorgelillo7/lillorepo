-- One row per table of people. `doc` is its whole state as JSON; `version` goes up with every
-- change and a write only lands on the version it was computed from.
CREATE TABLE tabs (
  token_hash TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  doc TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  touched_at INTEGER NOT NULL
) WITHOUT ROWID;

CREATE INDEX tabs_created ON tabs (created_at);
CREATE INDEX tabs_touched ON tabs (touched_at);
