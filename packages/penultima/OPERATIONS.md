# penultima — operations

Nothing is run by hand on a normal night: people open tables, and old tables delete
themselves. This file is for deploying, for the free plan's budget, and for looking at
what is stored.

## Deploying

`npm run deploy` installs the pinned Wrangler, applies the pending D1 migrations to the
remote database and uploads the Worker with the page. It is manual, run from `master`
after a merge; nothing in CI deploys it. There are no secrets and no build step: `web/`
is uploaded as it is.

A deploy does not touch the tables people have open. A change to the shape of the
stored document (`Tab` in `src/types.ts`) has to read the documents already there:
tables live for `KEPT_DAYS` days.

## First deploy on a Mac

```bash
npm --prefix deploy ci
deploy/node_modules/.bin/wrangler login
deploy/node_modules/.bin/wrangler d1 create penultima   # once; put its id in wrangler.toml
npm run deploy
```

Then open the address, open a table, and join it from a second browser.

## The free-plan budget

The site must never cost money. Three free limits apply, all per day and reset at
00:00 UTC:

| Limit | Free plan | What spends it here |
|---|---|---|
| Worker requests | 100,000, for the whole account | Every call to `/api/*`. The page's files do not: `wrangler.toml` sends only `/api/*` to the Worker, and requests to static assets are "free and unlimited" |
| D1 rows read | 5 million | One per poll, one per action; a few when a table is opened |
| D1 rows written | 100,000 | One per action, with its index entries |

D1 storage is 5 GB in total. Sources: [Workers limits](https://developers.cloudflare.com/workers/platform/limits/),
[static assets billing](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/),
[D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/).

**Past a limit, requests are refused; nothing is billed.** The Workers page says the
free plan has "a daily request limit of 100,000 requests, resetting at midnight UTC" and
that over it Cloudflare returns "Error 1027"; the static assets page says a free
account over its limit gets "a 429 (Too Many Requests) response" on the paths that run
the Worker first; the D1 page says "you will not be able to run queries against D1".
None of the three describes a charge on the free plan; a charge needs the Workers Paid
plan. That the account is on Workers Free is the one thing to confirm by hand, in the
Cloudflare dashboard's plan page: the whole budget rests on it. Past a limit the page
still loads, since its files are static, and every tap says it was not sent, until
00:00 UTC.

### What a table spends

Requests are the limit that matters: polling is nearly all of the traffic, each poll is
one request and one row read, and the rows allowance is fifty times the requests one.

A phone polls only while the page is on screen, at the wait `pace(open, quiet)` in
`web/sync.js` gives. With the values there today:

| What is going on | Wait | Requests per phone |
|---|---|---|
| A round is open, something changed in the last 5 min | 3 s | 1,200 an hour |
| No round open, something changed in the last 5 min | 5 s | 720 an hour |
| Nothing has changed for 5 to 30 min | 15 s | 240 an hour |
| Nothing has changed for 30 min to 3 h | 60 s | 60 an hour |
| Nothing for over 3 h, or the page is hidden | — | 0 |

So a phone left lit on a table nobody touches spends 60 + 100 + 150 = 310 requests
(5 min at 5 s, 25 min at 15 s, 150 min at 60 s) and then stops.

A worked evening: 8 phones, 4 hours, a round every half hour, so 8 rounds.

- **Every screen lit all evening.** Per phone and round, 3 min open at 3 s is 60
  requests, the next 5 min at 5 s another 60, the remaining 22 min at 15 s are 88,
  plus some 4 taps: about 210. Eight rounds are about 1,700 a phone, and 8 phones
  about 13,600 for the table.
- **Screens lit only around each round**, some ten minutes of every thirty. Those are
  the expensive minutes: the same 60 and 60, then 2 min at 15 s, 8, plus the taps:
  about 130. That is about 1,050 a phone and 8,400 for the table. A hidden page asks
  nothing, and unlocking the phone asks at once and then at most a minute at the
  5 s wait before the 15 s one (`wake` in `web/sync.js`).

The second is a guess at a real night, not a measurement: replace it with the
requests the first real table shows on the dashboard.

Writes are small next to that: 8 people, 8 rounds and some 4 actions each are about
260 rows written, of 100,000. Storage too: a table at every limit of `LIMITS` is in the
tens of kilobytes. Old tables are deleted when a new one is opened, so a site nobody
opens tables on keeps the ones it has.

### What the cap does and does not guarantee

`TABS_PER_DAY` in `src/app.ts` bounds how many tables are opened in any 24 hours, for
everybody together, so a stranger who finds the address cannot open thousands. The
day's 100,000 requests hold about 12 evenings like the second one above
(100,000 ÷ 8,400) and about 7 like the first (100,000 ÷ 13,600): compare the constant
with those two numbers before changing it.

It is not a ceiling on requests:

- More than 7 tables with every screen lit all evening pass the limit, whatever the cap.
- A table can seat `LIMITS.people` phones, not 8.
- Tables opened on earlier days can still be in use: the cap counts new tables.
- The 100,000 are shared with the account's other Workers (`wishlist`).

What holds in every case is the refusal above: the worst day ends with taps that are
not sent, never with a bill. Redo this arithmetic when `pace` or `TABS_PER_DAY` changes.
`pace` has no test.

Usage is on the Cloudflare dashboard: the Worker's metrics for requests, the D1
database's for rows.

## Looking at what is stored

```bash
deploy/node_modules/.bin/wrangler d1 execute penultima --remote --command \
  "SELECT COUNT(*) AS tables, SUM(LENGTH(doc)) AS bytes, MAX(version) AS busiest FROM tabs"
```

A table cannot be found by its address: only the token's hash is stored. To empty the
site, `DELETE FROM tabs` with the same command; every open page then says the table is
no longer there.

## A day with no room

When the page answers "Hoy ya no caben más mesas nuevas", `TABS_PER_DAY` tables were
opened in the last 24 hours. Tables already open keep working. Raising the constant
is a code change and a deploy; read the budget above first.
