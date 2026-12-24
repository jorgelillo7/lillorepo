-- When a table is deleted, worked out again at every change: soon if everybody is even, later if
-- somebody still owes. The default is far away, for a table opened by a Worker that does not set it.
ALTER TABLE tabs ADD COLUMN expires_at INTEGER NOT NULL DEFAULT 4102444800;
UPDATE tabs SET expires_at = touched_at + 90 * 86400;
DROP INDEX tabs_touched;
CREATE INDEX tabs_expires ON tabs (expires_at);
