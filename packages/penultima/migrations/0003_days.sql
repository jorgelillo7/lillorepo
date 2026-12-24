-- The figures of each day that ended, for the owner's bot. Counts only. `day` is the date it began.
CREATE TABLE days (
  day TEXT PRIMARY KEY,
  opened INTEGER NOT NULL,
  used INTEGER NOT NULL,
  phones INTEGER NOT NULL,
  rounds INTEGER NOT NULL
) WITHOUT ROWID;
