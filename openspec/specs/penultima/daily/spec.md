# Capability: daily

Once a day the tables past their time are deleted and the owner gets the day's
figures on Telegram; the owner is also told when a day fills up, and can ask the bot
for the figures at any time, and for what the account has spent of Cloudflare's free
plan, which it also watches every hour. Only counts leave the site.

- **Source:** `packages/penultima/src/daily.ts`, `packages/penultima/src/bot.ts`, `packages/penultima/src/spend.ts`, `packages/penultima/src/app.ts`
  (`warn`), `packages/penultima/src/worker.ts` (`scheduled`),
  `packages/penultima/wrangler.toml` (the cron)
- **Verified by:** `packages/penultima/tests/daily.test.ts`, `tests/bot.test.ts` and `tests/spend.test.ts`
  (Vitest; Telegram and Cloudflare's analytics are a stand-in for `fetch`). Not covered by the tests: the crons' hours, and the cap of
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
many were in use, how many phones and rounds those in use had, how many tables are stored and
how many new ones still fit. A phone at more than ten of the stored tables SHALL be pointed
out, as a count. The counts of the day SHALL be kept, one row a
day, whether or not a message is sent.
A phone SHALL be counted by the hash the table keeps of its browser. No name, drink,
amount or address SHALL be in it. A day nobody used the page SHALL send nothing,
unless it is a Monday.

#### Scenario: three tables
- **WHEN** three tables are stored: one opened and used today by three phones with four rounds, one old and used today by one of them with one round, one old and unused with two phones
- **THEN** the message says 1 new table, 2 in use, 3 phones, 5 rounds, 99 more that fit of 100, 3 stored, and nothing odd
- *Verifies:* `daily.test.ts: the day's figures count tables, phones and rounds, and nothing odd`

#### Scenario: a quiet day, a quiet Monday
- **WHEN** nobody used the page, on a Tuesday and on a Monday, with one old table stored and with none
- **THEN** the Tuesday says nothing; the Monday says 0 new tables, with none stored too
- *Verifies:* `daily.test.ts: a day without anybody says nothing, but a Monday does, so silence is never a doubt`

#### Scenario: a phone everywhere
- **WHEN** one phone is at ten of the stored tables, and at eleven
- **THEN** only the second time the message points it out
- *Verifies:* `daily.test.ts: a phone at more tables than anybody has friends for is pointed out`

### Requirement: The owner is told when a day fills up

Opening a table SHALL send the owner a message when the tables opened in the last
24 hours reach `MANY_TABS`, `NEARLY_FULL` and `TABS_PER_DAY`: once at each
number, and none for a table that was refused.

#### Scenario: a day that fills
- **WHEN** one more table than `TABS_PER_DAY` is asked for
- **THEN** three messages are sent, each with how many more fit
- *Verifies:* `daily.test.ts: the owner is told when the day fills up, once at each mark`

### Requirement: The owner can ask for the figures

The bot SHALL answer the owner's chat with counts: `/ahora`, the tables in use in the
last hour, their phones, how many have a round open and how many new tables still fit; `/hoy`, the last 24 hours as in
the daily message; `/semana`, the last seven days kept and the last 24 hours; `/gasto`, the free plan (below). Anything
else, `/start` and `/help` included, SHALL be answered with the list of commands. Every
answer SHALL keep four buttons under the text box, one for each question. A call without the password that
Telegram was given SHALL get 404, and a message from another chat SHALL get no answer.
Every hour the Worker SHALL tell Telegram its address, that password and the commands,
which SHALL be offered in the owner's chat only. When the figures cannot be read the owner
SHALL be told so, with a 200, and a day that cannot be kept SHALL NOT stop the daily message.

#### Scenario: the figures cannot be read
- **WHEN** the kept days cannot be read or written, the owner asks `/semana` and the daily task runs
- **THEN** the answer is a 200 that says it could not be done, and the daily message is sent
- *Verifies:* `bot.test.ts: when the figures cannot be read the owner is told, and Telegram is not made to send the message again`

#### Scenario: now and today
- **WHEN** one table has a round open and another was last used two hours ago, and the owner asks `/ahora` and `/hoy`
- **THEN** the first answer counts one table, the second two, and neither names anybody
- *Verifies:* `bot.test.ts: the owner asks and is answered with counts, without a name`

#### Scenario: the week
- **WHEN** nine days have ended and the owner asks `/semana`
- **THEN** the latest seven are told, oldest first, and then the last 24 hours
- *Verifies:* `bot.test.ts: the week is told day by day, the last seven that ended and the hours since`

#### Scenario: something else
- **WHEN** the owner writes anything that is no command
- **THEN** the answer lists the commands
- *Verifies:* `bot.test.ts: anything else gets the list of what can be asked`

#### Scenario: the buttons
- **WHEN** the owner taps each of the four buttons
- **THEN** each gives the answer of its command
- *Verifies:* `bot.test.ts: every answer leaves the buttons in place, and each one asks what its command asks`

#### Scenario: somebody else
- **WHEN** another chat writes to the bot, somebody calls the address with a wrong password, and the bot is not set up
- **THEN** the first gets an empty 200 and the other two get 404
- *Verifies:* `bot.test.ts: nobody else is answered: another chat gets silence, and whoever is not Telegram finds nothing there`

#### Scenario: connected by itself
- **WHEN** the hourly task runs, and when Telegram cannot be reached
- **THEN** Telegram is told the address, the password and the commands for the owner's chat; a failure is logged without the token
- *Verifies:* `bot.test.ts: every hour Telegram is told where to call and what the owner can ask, and the token is not the password`, `bot.test.ts: a bot that cannot be reached is logged without its token`

### Requirement: The owner knows how much of the free plan is left

`/gasto` SHALL tell what the whole account has spent since 00:00 UTC of each daily limit
of Cloudflare's free plan (Worker requests, Durable Object requests and duration, D1 rows
read and written) and, for the last seven days, the Worker requests and the duration. Every
hour the Worker SHALL look at the same figures and warn the owner when one passes `WARN_AT`
of its limit, once a day for each limit. Figures that cannot be read SHALL NOT be told as
zero: a measure without data for a day is "–", and one under 1 is "<1". Without `CF_ACCOUNT` and `CF_ANALYTICS_TOKEN` Cloudflare SHALL NOT be asked.

#### Scenario: today and the week
- **WHEN** the connection has spent 9,100 of its 13,000 GB-s today and the owner asks
- **THEN** each limit is told with its share, the connection's marked, and then seven days, today last
- *Verifies:* `spend.test.ts: today is told against each limit and the week day by day, with no data and next to nothing told apart from zero`, `spend.test.ts: in summer the day starts at two`

#### Scenario: nearly spent
- **WHEN** one limit passes 70 %, an hour later still does, then a second one does, and the next day one does again
- **THEN** three warnings are sent: one for each limit, and one for the new day
- *Verifies:* `spend.test.ts: the owner is warned once a day for each limit that is nearly spent`

#### Scenario: Cloudflare does not answer
- **WHEN** the analytics refuse the key, answer with an error or know no such account
- **THEN** no figure is told, no warning is sent, and the log has neither the key nor the account
- *Verifies:* `spend.test.ts: figures that cannot be read are never told as zero, and the key stays out of the log`

#### Scenario: no key
- **WHEN** the key is not set and the owner asks `/gasto`
- **THEN** the answer says the key is missing, and Cloudflare is not asked
- *Verifies:* `spend.test.ts: without the key Cloudflare is not asked, and the owner is told what is missing`

### Requirement: The bot is optional and its token stays out of the log

Without `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` nothing SHALL be sent and nothing SHALL
fail. A message that cannot be sent SHALL be logged once, without the address it was
sent to, which carries the token.

#### Scenario: no bot, and a bot that fails
- **WHEN** the daily task runs on a Monday without the secrets, and again with them while Telegram cannot be reached
- **THEN** the first time no request is made; the second one warning is logged, without the token
- *Verifies:* `daily.test.ts: without a bot nothing is sent, and a bot that fails says so without its token`
