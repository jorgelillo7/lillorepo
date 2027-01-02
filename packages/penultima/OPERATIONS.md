# penultima — operations

Nothing is run by hand on a normal night: people open tables, a daily task deletes the
old ones and sends the owner the day's figures. This file is for deploying, for the
free plan's budget, for the live connection and its switch, and for looking at what
is stored.

## Deploying

`npm run deploy` installs the pinned Wrangler, applies the pending D1 migrations to the
remote database and uploads the Worker with the page. It is manual, run from `master`
after a merge; nothing in CI deploys it. There is no build step: `web/` is uploaded as
it is. The secrets (`VAPID_KEY`, `TELEGRAM_TOKEN`, `TELEGRAM_CHAT`, `CF_ACCOUNT`, `CF_ANALYTICS_TOKEN`) are set once with
`wrangler secret put` and a deploy keeps them; without any of them the site works,
and only what that secret is for does not happen.

A deploy does not touch the tables people have open. A change to the shape of the
stored document (`Tab` in `src/types.ts`) has to read the documents already there:
a table lives for up to `KEPT_DAYS.pending` days after its last change.

A page already open keeps the scripts it loaded until it is reloaded. After a deploy
that changes how money is worked out (`web/money.js`), an old page and a new one can
show different amounts for the same table, and "Hecho" on the old one may answer that
the accounts have changed: reloading it puts it right. Deploy such a change before the
evening, not in the middle of it.

## First deploy on a Mac

```bash
npm --prefix deploy ci
deploy/node_modules/.bin/wrangler login
deploy/node_modules/.bin/wrangler d1 create penultima   # once; put its id in wrangler.toml
npm run deploy
```

Then open the address, open a table, and join it from a second browser.

## First deploy of the live connection

The version that brings the sockets, expiry by state and the daily task changes the
database and adds a Durable Object, so it is deployed once, in this order:

1. **The privacy page first.** `https://jorgelillo7.github.io/privacy/penultima/`, in
   the `jorgelillo7.github.io` repo, must say what this version does before it does
   it: a table is deleted `KEPT_DAYS.even` days after its last change when everybody
   is even and `KEPT_DAYS.pending` days when somebody still owes, and migration 0002
   gives every table already stored the longer time.
2. **The bot's secrets**, if the figures are wanted from the first day
   ([The day's figures](#the-days-figures)). They can also go in later.
3. **Note the time**, then `npm run deploy`. D1 Time Travel restores the database to
   any minute of the last 7 days on the free plan
   ([Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/)):
   `deploy/node_modules/.bin/wrangler d1 time-travel restore penultima --timestamp=<the time noted, as RFC 3339 or Unix seconds>`.
   The deploy applies `migrations/0002_expiry.sql` (the `expires_at` column and its
   index, in place of the index on `touched_at`) and then uploads the Worker with the
   `Live` class, its migration `v1` and the daily cron.
4. **Tables opened in the gap.** A table opened by the old Worker after the migration
   and before the upload has the column's default, a date far away, until its next
   change. Give those their time:

   ```bash
   deploy/node_modules/.bin/wrangler d1 execute penultima --remote --command \
     "UPDATE tabs SET expires_at = touched_at + 90*86400 WHERE expires_at = 4102444800"
   ```

5. **Two phones**, with the log open in a terminal
   (`deploy/node_modules/.bin/wrangler tail`, from this folder): both at one table, a
   round called on one shows on the other at once, not some seconds later; lock one
   and unlock it, and it catches up; put one in aeroplane mode and back, and it catches
   up without a reload. The log must not say `live not told`.
6. **The next 09:00 UTC** brings the day's message on Telegram, if the bot is set up
   and somebody used the page, or it is a Monday.

### The way back

`wrangler rollback` is not available across this deploy: Cloudflare refuses a rollback
when "A Durable Object class lifecycle change (via exports or the legacy migrations
array) has occurred" between the two versions
([Rollbacks](https://developers.cloudflare.com/workers/configuration/versions-and-deployments/rollbacks/)).
Deploying the commit before it is not a way back either, and has not been tried:
that Worker neither exports nor declares `Live`, a class the account now has, and
its code would delete by `touched_at`, after 30 days, tables that now have 90.

The way back is the switch. Set `LIVE_SWITCH = "off"` in `wrangler.toml` and
`npm run deploy`: the Worker stops telling the object, `/api/m/<token>/live` answers
503, and every page asks for news as it did before, at the pace below. The object, its
class and the database stay as they are, and `"on"` and another deploy bring the
sockets back. With the switch off read
[what the cap guarantees](#what-the-cap-does-and-does-not-guarantee): `TABS_PER_DAY`
is sized for sockets. Not tried on the deployed site: whether the pages that have a
socket open at that moment lose it. One that kept it would hear nothing and ask only
every `CHECK` until it is hidden and shown again.

## The free-plan budget

The site must never cost money. These free limits apply, all per day and reset at
00:00 UTC:

| Limit | Free plan | What spends it here |
|---|---|---|
| Worker requests | 100,000, for the whole account | Every call to `/api/*`, a socket being opened included. The page's files do not: `wrangler.toml` sends only `/api/*` to the Worker, and requests to static assets are "free and unlimited" |
| Durable Object requests | 100,000 | One for each socket opened and one for each change passed on. Incoming socket messages count 20 to 1; the page's only message is its `ping` |
| Durable Object duration | 13,000 GB-s | The time a table's object is awake, at 128 MB whatever it uses. It is awake while it passes a change on, takes a socket in or is told one has closed, and hibernates after 10 seconds with nothing to do |
| D1 rows read | 5 million | One per poll, two per action, about 17 when a table is opened |
| D1 rows written | 100,000 | Two per action (the row and its index entry), three when a table is opened |

The bar's prices cost no request of their own: they travel in the action that notes who
paid. They make the document longer, up to `LIMITS.allLines` lines a table, some 100
bytes each at a table of a few people.

D1 storage is 5 GB in total; the Durable Objects store nothing. The row counts were
measured on a local Worker, on the version before `expires_at` and the count that
warns the owner, and not again. The daily task is one Cron Trigger of the five a free
account has, with 10 ms of CPU. Sources:
[Workers limits](https://developers.cloudflare.com/workers/platform/limits/),
[static assets billing](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/),
[D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/),
[Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/),
[the life of a Durable Object](https://developers.cloudflare.com/durable-objects/concepts/durable-object-lifecycle/).

**Past a limit, requests are refused; nothing is billed.** The Workers page says the
free plan has "a daily request limit of 100,000 requests, resetting at midnight UTC" and
that over it Cloudflare returns "Error 1027"; the static assets page says a free
account over its limit gets "a 429 (Too Many Requests) response" on the paths that run
the Worker first; the D1 page says "you will not be able to run queries against D1";
the Durable Objects page says "If you exceed any one of the free tier limits, further
operations on your Durable Objects may fail with an error".
None of them describes a charge on the free plan; a charge needs the Workers Paid
plan. That the account is on Workers Free is the one thing to confirm by hand, in the
Cloudflare dashboard's plan page: the whole budget rests on it. Past the Workers limit
the page still loads, since its files are static, and says "Hoy hemos llegado al tope.
Vuelve a funcionar a la 1:00", with 00:00 UTC in the phone's own time. It then asks
again only every ten minutes, and goes on by itself when the answer comes back. Past
a Durable Objects limit the tables go on: a tap still counts (the Worker logs `live
not told`), no socket opens, and the pages without one ask for news instead, which spends
Worker requests at the pace of the second table below. A page whose socket was already
open hears nothing until its next check, `CHECK`.

### What a phone spends with a socket

A page on screen holds one socket to its table's object (`wire` in `web/sync.js`) and
hears each change as the Worker stores it. With the values in `web/sync.js` today:

| What happens | Worker requests | Durable Object requests |
|---|---|---|
| The page comes to the screen: it asks and opens the socket | 2 | 1 |
| On screen: it asks every `CHECK` (5 min) in case a change never got to the object | 12 an hour | 9 an hour at most: a `ping` every `PING` (20 s), counted 20 to 1 |
| A tap that changes the table | 1 | 1 |
| The page is hidden: the socket is closed | 0 | 0 |

The pings are answered by Cloudflare without waking the object
(`setWebSocketAutoResponse`), with the table's version: a page that is behind asks once,
which costs one request only when something was missed. The object learns the version from
each change and from each page that opens a socket, so a change it was not told is
noticed when the next person comes, or at the next `CHECK`. The object keeps the answer
while it sleeps; one that has lost it says "pong", and the page asks when its socket
opens. Cloudflare's pricing page says they "will not incur additional
wall-clock time, and so they will not be charged", under duration, and does not say
whether they count as requests. The table takes the dearer reading. The screen kept
lit at the bar, while the last round is closed and still on its way (not paid, not
served, not in a bill), costs 12 requests an hour instead of 450, and 240 after
five quiet minutes. After three
hours with no change the page closes its socket and stops, as it does when polling.

A table's object takes `SOCKETS` pages at most (`src/live.ts`); the next one is
answered 503 and asks for news instead. When it is full, pages silent for over
`SILENT_MS` are let go first.

### What a phone spends without one

Where the socket does not open or does not hold (a network that blocks it, the
switch off, a Durable Objects limit reached), the page asks for news at the wait
`pace(open, quiet)` in `web/sync.js` gives, as every page did before the sockets:

| What is going on | Wait | Requests per phone |
|---|---|---|
| A round is open, something changed in the last 5 min | 5 s | 720 an hour |
| No round open, something changed in the last 5 min | 8 s | 450 an hour |
| Nothing has changed for 5 to 30 min | 15 s | 240 an hour |
| Nothing has changed for 30 min to 3 h | 60 s | 60 an hour |
| Nothing for over 3 h, or the page is hidden | — | 0 |


A change by anybody restarts the count on every phone that is looking. Coming back to
the page asks at once and then at least a minute at the short wait (`wake`). A phone
left lit on a table nobody touches spends 38 + 100 + 150 = 288 requests (5 min at
8 s, 25 min at 15 s, 150 min at 60 s) and then stops. Meanwhile the page goes on
trying the socket, each time later, up to `LONGEST_RETRY` (2 min): an attempt that
reaches the Worker is one more request, some 30 an hour at the longest wait. A socket
that stops answering is noticed within `PING` plus `PONG`, and the page asks at once.

Opening the start page asks once for some of this browser's tables, at most twice
`FRESH` in `web/app.js`, and never again while it stays open.

### What an evening spends

**Measured, with sockets**, as `/gasto` tells it: whole UTC days of the whole account, so
each figure is the most La penúltima can have spent.

| Day | Tables in use, phones, rounds | Worker requests | Durable Object duration |
|---|---|---|---|
| New Year's Eve, the busiest | 3, 7, 9 | 213 (0.2 % of the day) | under 1 GB-s of 13,000 |
| New Year's Day | 1, 3, 13 | 139 | under 1 GB-s |
| The four days before | 0 to 1 a day, 2 phones at most | 41 to 92 | under 1 GB-s |

(The tables are counted from 09:00 to 09:00 UTC, the rounds are all those of a table in
use.) These are small evenings: a day that fills `TABS_PER_DAY` is still an estimate. Without sockets,
the figures come from a model that replayed invented evenings against `pace`, made
before the start page listed the tables:

| Evening (modelled, polling only) | Page on screen | Requests |
|---|---|---|
| 4 people, 2 h, 3 rounds | 6 % of the time | about 280 |
| 8 people, 4 h, 8 rounds | 12 % | about 2,280 |
| 20 people, 8 h, 15 rounds, three phones lit throughout | 33 % | about 25,500 |

The middle row is the typical evening: 8 phones, each on the page while it answers
and a little after, one or two lit at the bar until the round is paid, and about 112
actions. With sockets the same evening is an estimate from the table above, not a
model: 112 actions, 12 checks an hour over 8 × 4 h × 12 % = 3.84
phone-hours, which is 46, and two requests each time a phone comes to the page. How often that is was
not modelled; at 20 times a phone, 320. It is the figure that decides: at 45 times a
phone the evening is about 880. Left out are opening the table, the start page's
questions and the one the notification makes to say who calls: some 70 more.

| The typical evening with sockets (estimated) | It spends | Such evenings in a day |
|---|---|---|
| Worker requests | about 480, or 550 with what is left out | about 178 in 98,000, leaving 2,000 for the other sites |
| Durable Object requests | about 310: 112 changes, 160 sockets opened, 35 for the pings | about 320 |
| Durable Object duration, if every change, every socket opened and every socket closed kept the object awake 10 s on its own | 432 × 10 s × 0.128 GB = about 550 GB-s | about 23 |
| D1 rows written | about 230 | about 430 |

The duration row is the worst reading, and the measured days rule it out: read that way,
New Year's Eve would have spent hundreds of GB-s, and it spent under one. An idle object
that qualifies for hibernation incurs no duration charges, as the pricing page says, and
`src/live.ts` keeps no timer and no work pending, so only the handlers' own time counts.
At that pace the 55,000 requests of a full day would take under 300 GB-s: the limit that
comes first is the Worker requests.

### What the cap does and does not guarantee

`TABS_PER_DAY` in `src/app.ts` bounds how many tables are opened in any 24 hours, for
everybody together, so a stranger who finds the address cannot open thousands. At the
value there today, 100, a day of typical evenings is about 100 × 550 = 55,000 Worker
requests with sockets, a little over half the allowance. With ten big evenings among
them and twenty tables of earlier days it comes to between 80,000 and 90,000. Without sockets it is
100 × 2,280 = 228,000, over twice it: **if the switch is left off, lower
`TABS_PER_DAY`** to what polling holds,
about 43 such evenings. The owner is told on Telegram when the day reaches
`MANY_TABS` tables, `NEARLY_FULL` and `TABS_PER_DAY`.

It is not a ceiling on requests:

- Four evenings like the big one, on polling, pass the limit, whatever the cap.
- A table can seat `LIMITS.people` phones. Without sockets, thirty lit phones with a
  round open are 30 × 720 = 21,600 requests an hour: the day's allowance in under
  five hours.
- Tables opened on earlier days can still be in use: the cap counts new tables.
- Every hit on `/api/*` is a request, a made-up address included, so a script can spend
  the day in minutes. On the free plan that closes the site until 00:00 UTC and costs
  nothing. A socket is opened only for a table that exists and from this site's own
  page (`Origin`), so a made-up address does not reach the objects.
- The 100,000 are shared with the account's other Workers. `wishlist` serves its page
  and files without its Worker too, and spends two requests per visit to the list, plus
  its admin. `interactive_fiction` is files only and is not affected.

What holds in every case is the refusal above: the worst day ends with taps that are
not sent, never with a bill. Redo this when `pace`, `CHECK`, `PING` or `TABS_PER_DAY`
changes; the test of `pace` pins its order (shorter with a round open, longer with
quiet, then nothing), not its numbers.

Usage is on the Cloudflare dashboard (the Worker's metrics for requests, the D1
database's for rows, the Durable Object's for requests and duration) and in the bot:
`/gasto` (`src/spend.ts`) tells today's share of each limit in the table above, for the
whole account, and the last seven days. Every hour, at half past, the Worker looks at the
same figures and warns the owner once a day for each limit past `WARN_AT` (70 %); the
`warned` table remembers it. They come from Cloudflare's GraphQL analytics, some minutes
late, so a burst can spend the day before the warning.

It needs two secrets, and without them `/gasto` says so and nothing is watched:

- `CF_ANALYTICS_TOKEN`: an API token with one permission, Account Analytics: Read, made
  under My Profile → API Tokens.
- `CF_ACCOUNT`: the account's id, which `wrangler whoami` prints.

## The day's figures

Every day at 09:00 UTC (`crons` in `wrangler.toml`) the Worker deletes the tables
past their time and sends the owner one Telegram message (`src/daily.ts`): tables
opened and in use in the last 24 hours, phones, rounds, how many new tables still fit
and tables stored, with a warning if one phone is at more than ten. The figures of each day are kept in the `days` table,
one row a day, from 09:00 to 09:00 UTC. A round keeps no time, so the rounds are all
those of the tables in use. Only counts leave the site: no name, no drink, no amount. A day nobody used
the page sends nothing, except on Mondays, so a silent week is never a doubt. Three
more messages come from opening tables: one when the last 24 hours reach `MANY_TABS`
new tables, one at `NEARLY_FULL` and one when they reach `TABS_PER_DAY` and no more fit.

The figures count the latest `MOST` tables (`src/daily.ts`), which keeps the task
inside the free plan's 10 ms of CPU; with that many the message says "o más". The
deletion runs first, so a count that ran out of time would lose the message and not
the clean-up. A phone is a browser's hash at a table, so the same person on two
browsers counts twice.

The owner can also ask the bot (`src/bot.ts`): `/ahora` (the last hour, and the tables
with a round open), `/hoy` (the last 24 hours) `/semana` (the last seven days, one
by one) and `/gasto` (the free plan, above), by command or with the buttons that stay under the text box. Telegram calls `/api/bot` with each message, which costs one Worker request, and
the answer to that call is the bot's message. The call carries a password made from the
bot's token; without it the address answers 404. A message from any other chat than
`TELEGRAM_CHAT` gets no answer. Telegram is told the address (`SITE` in `wrangler.toml`)
and the commands every hour at half past, so a new bot starts answering by itself within
the hour. While that is set, `getUpdates` is refused by Telegram: to read a chat id
again, call `deleteWebhook` first.

The bot, once:

1. In Telegram, talk to `@BotFather`: `/newbot`, a name and a username. It answers
   with the bot's token. A bot of its own, so its token opens nothing else.
2. Send the new bot any message from the account that is to get the figures, then
   read that chat's id, the number in `"chat":{"id":…}`:

   ```bash
   curl -s "https://api.telegram.org/bot<TOKEN>/getUpdates"
   ```

3. From `packages/penultima`:

   ```bash
   deploy/node_modules/.bin/wrangler secret put TELEGRAM_TOKEN   # paste the token
   deploy/node_modules/.bin/wrangler secret put TELEGRAM_CHAT    # paste the chat id
   ```

Without both secrets nothing is sent and nothing fails. The token is never in the
repo and never in the log: a message that does not get there logs `telegram not
reached` or `telegram refused` with the status, without the address. To stop the
messages, `wrangler secret delete` either one.

## Notifications

A round rings the phones that asked for it with Web Push, signed with a VAPID key
pair. The private half is the Worker secret `VAPID_KEY`, a P-256 key as a JWK; the
public half is `PUBLIC_KEY` in `web/bell.js`, which each browser hands to its push
service when it subscribes. Without the secret the site works and nobody is rung.

A new pair, from any folder:

```bash
node -e 'const {subtle}=crypto;(async()=>{const k=await subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},true,["sign"]);console.log("VAPID_KEY: ",JSON.stringify(await subtle.exportKey("jwk",k.privateKey)));console.log("PUBLIC_KEY:",Buffer.from(await subtle.exportKey("raw",k.publicKey)).toString("base64url"))})()'
```

Then, from `packages/penultima`:

```bash
deploy/node_modules/.bin/wrangler secret put VAPID_KEY   # paste the JWK, the whole {...}
```

and put the other line's value in `PUBLIC_KEY` in `web/bell.js`, and deploy. The two
go together: a browser's subscription is tied to the public key it was made with, so
after replacing the pair the old subscriptions are refused by the push services and
**everybody has to turn notifications on again**. Replace it only if the private key
leaks. The private key is never in the repo.

What it spends: a ring is an outgoing request from the Worker, which does not count
against the day's 100,000, at most `RINGS` for one round (the free plan allows 50
outgoing requests for each one received). Each phone that is rung then asks the table
once who is calling: one request per notification shown.

Not tried yet on a real Android phone or iPhone (`PENDING.md`). An iPhone rings only
for the page added to its home screen, and a phone that refused the permission has
to allow it again in its own settings.

## The ticket reader

What reads the photo of a ticket is served as static files, which cost no Worker request,
and only to whoever uses it. The photo never reaches the Worker, so there is nothing of it
to look for in the logs or in D1. The privacy page, in the `jorgelillo7.github.io` repo, has
to say so before a version that takes photos is deployed.

| File in `web/vendor/tesseract-7.0.0/` | What it is | Bytes |
|---|---|---:|
| `core.wasm.gz` | `tesseract-core-simd-lstm.wasm` of [`tesseract.js-core`](https://www.npmjs.com/package/tesseract.js-core) 7.0.0, gzipped (2,857,601 unpacked) | 1,055,812 |
| `spa.traineddata.gz` | `spa.traineddata` of [`tessdata_fast`](https://github.com/tesseract-ocr/tessdata_fast), gzipped (2,294,433 unpacked) | 1,127,456 |
| `core.js` | `tesseract-core-simd-lstm.js` of the same package, as it comes | 89,271 |

`photo.test.ts` checks the SHA-256 of the three, the two gzipped ones once unpacked, so that
they are still what their origin published. Both are under the Apache License 2.0, in `LICENSE` beside them. A phone downloads about
2.2 MB once: the files, each by its name in `web/_headers`, are `immutable` for a year, so **a file is never changed in its
folder**.

To update it, put the new files in a folder with the new version, gzipped with
`gzip -9n`, change `READER` and `PARTS` in `web/photo.js`, their names in `web/_headers` and
their sums in `photo.test.ts` (which fails if the sizes or the sums are not theirs) and the "2,2 MB" of the page if it moved, run `scripts/evening.py`,
which reads a made-up ticket, and delete the old folder.

`/reader.js` has its own Content-Security-Policy in `web/_headers`, the only one that lets
WebAssembly run. It needs iOS 16.4 or Chrome 97 (January 2022) on; on anything older the page
says so and the prices go in by hand. `page.test.ts` keeps newer methods out of these
scripts. A photo of more than 80 million pixels is refused before opening it: whole in
memory it would take over 300 MB.

## Looking at what is stored

```bash
deploy/node_modules/.bin/wrangler d1 execute penultima --remote --command \
  "SELECT COUNT(*) AS tables, SUM(LENGTH(doc)) AS bytes, MAX(version) AS busiest, SUM(expires_at <= unixepoch()) AS overdue FROM tabs"
```

`overdue` counts the tables past their time that the daily task has not deleted yet;
nobody can open them meanwhile. A table cannot be found by its address: only the
token's hash is stored. To empty the site, `DELETE FROM tabs` with the same command;
every open page then says the table is no longer there.

## A day with no room

When the page answers "Hoy ya no caben más mesas nuevas", `TABS_PER_DAY` tables were
opened in the last 24 hours, and the owner has had the message that says so. Tables
already open keep working, and the page tells whoever is refused to come in by the
link of somebody who has one. Raising the constant is a code change and a deploy;
read the budget above first.
