-- Which limit of the free plan the owner has been warned of, and on which day, in UTC.
CREATE TABLE warned (
  day TEXT NOT NULL,
  measure TEXT NOT NULL,
  PRIMARY KEY (day, measure)
) WITHOUT ROWID;
