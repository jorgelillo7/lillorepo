# Capability: daily

Once a day the tables past their time are deleted and the owner gets the day's
figures on Telegram; the owner is also told when a day fills up. Only counts leave
the site.

- **Source:** `packages/penultima/src/daily.ts`, `packages/penultima/src/app.ts`
  (`warn`), `packages/penultima/src/worker.ts` (`scheduled`),
  `packages/penultima/wrangler.toml` (the cron)
- **Verified by:** `packages/penultima/tests/daily.test.ts` (Vitest; Telegram is a
  stand-in for `fetch`). Not covered by the tests: the cron's hour, and the cap of
  `MOST` tables (`src/daily.ts`) on what is counted.

---

### Requirement: Tables past their time are deleted every day

The daily task SHALL delete every table whose time has passed (`expires_at`, set by
the `table` capability) and SHALL leave the others.

#### Scenario: one overdue, one not
- **WHEN** two tables are stored, one past its time, and the daily task runs
- **THEN** one table is left, the other's address answers 404, and one message is sent that says one table is stored and names nobody
- *Verifies:* `daily.test.ts: every day the tables past their time go and the figures are sent, without a name`

### Requirement: The day's figures are counts and nothing else

The message SHALL say, for the last 24 hours, how many tables were opened and how
many were in use, how many phones and rounds those in use had, and, over the tables
stored, how many tables a phone has on average and at most, and how many are stored.
A phone SHALL be counted by the hash the table keeps of its browser. No name, drink,
amount or address SHALL be in it. A day nobody used the page SHALL send nothing,
unless it is a Monday.

#### Scenario: three tables
- **WHEN** three tables are stored: one opened and used today by three phones with four rounds, one old and used today by one of them with one round, one old and unused with two phones
- **THEN** the message says 1 new table, 2 in use, 3 phones, 5 rounds, 1.5 tables per phone on average, 3 at most, 3 stored
- *Verifies:* `daily.test.ts: the day's figures count tables, phones and rounds, and how many tables a phone has`

#### Scenario: a quiet day, a quiet Monday
- **WHEN** nobody used the page, on a Tuesday and on a Monday, with one old table stored and with none
- **THEN** the Tuesday says nothing; the Monday says 0 new tables, and with none stored an average of 0
- *Verifies:* `daily.test.ts: a day without anybody says nothing, but a Monday does, so silence is never a doubt`

### Requirement: The owner is told when a day fills up

Opening a table SHALL send the owner a message when the tables opened in the last
24 hours reach `MANY_TABS`, and another when they reach `TABS_PER_DAY`: once at each
number, and none for a table that was refused.

#### Scenario: a day that fills
- **WHEN** one more table than `TABS_PER_DAY` is asked for
- **THEN** two messages are sent, the first naming `MANY_TABS`
- *Verifies:* `daily.test.ts: the owner is told when the day fills up, once at each mark`

### Requirement: The bot is optional and its token stays out of the log

Without `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` nothing SHALL be sent and nothing SHALL
fail. A message that cannot be sent SHALL be logged once, without the address it was
sent to, which carries the token.

#### Scenario: no bot, and a bot that fails
- **WHEN** the daily task runs on a Monday without the secrets, and again with them while Telegram cannot be reached
- **THEN** the first time no request is made; the second one warning is logged, without the token
- *Verifies:* `daily.test.ts: without a bot nothing is sent, and a bot that fails says so without its token`
