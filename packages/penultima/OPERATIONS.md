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
| D1 rows read | 5 million | One per poll, two per action, about 17 when a table is opened |
| D1 rows written | 100,000 | Two per action (the row and its `touched_at` index entry), three when a table is opened |

D1 storage is 5 GB in total. The row counts were measured on a local Worker, not on
the deployed database. Sources: [Workers limits](https://developers.cloudflare.com/workers/platform/limits/),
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
| A round is open, something changed in the last 5 min | 5 s | 720 an hour |
| No round open, something changed in the last 5 min | 8 s | 450 an hour |
| Nothing has changed for 5 to 30 min | 15 s | 240 an hour |
| Nothing has changed for 30 min to 3 h | 60 s | 60 an hour |
| Nothing for over 3 h, or the page is hidden | — | 0 |

A change by anybody restarts the count on every phone that is looking. Coming back to
the page asks at once and then at least a minute at the short wait (`wake`). The screen
is kept lit while a round is closed and not yet paid, so the phone showing the list at
the bar polls all that time. A phone left lit on a table nobody touches spends
38 + 100 + 150 = 288 requests (5 min at 8 s, 25 min at 15 s, 150 min at 60 s) and then
stops.

**No real evening has been measured yet.** The figures below come from a model that
replays invented evenings against these rules; the first real table on the dashboard
should replace them.

| Evening (modelled) | Page on screen | Requests | Such tables in a day's 100,000, leaving 2,000 for the other sites |
|---|---|---|---|
| 4 people, 2 h, 3 rounds | 6 % of the time | about 280 | about 350 |
| 8 people, 4 h, 8 rounds | 12 % | about 2,280 | about 43 |
| 20 people, 8 h, 15 rounds, three phones lit throughout | 33 % | about 25,500 | under 4 |

The middle row is the typical evening: 8 phones, each on the page while it answers
and a little after, one or two lit at the bar until the round is paid, and about 112
actions. Rounds that nobody marks as paid cost more, because the screens that show
the list stay lit: up to about 1.8 times.

Writes are small next to that: the typical evening writes about 230 rows, of 100,000.
Storage too: a table at every limit of `LIMITS` is in the tens of kilobytes. Old
tables are deleted when a new one is opened, so a site nobody opens tables on keeps
the ones it has.

### What the cap does and does not guarantee

`TABS_PER_DAY` in `src/app.ts` bounds how many tables are opened in any 24 hours, for
everybody together, so a stranger who finds the address cannot open thousands. At the
value there today, 30, a day of typical evenings is 30 × 2,280 = 68,400 requests, about
two thirds of the allowance: compare the constant with the last column above before
changing it.

It is not a ceiling on requests:

- Four evenings like the big one pass the limit, whatever the cap.
- A table can seat `LIMITS.people` phones. Thirty lit phones with a round open are
  30 × 720 = 21,600 requests an hour: the day's allowance in under five hours.
- Tables opened on earlier days can still be in use: the cap counts new tables.
- Every hit on `/api/*` is a request, a made-up address included, so a script can spend
  the day in minutes. On the free plan that closes the site until 00:00 UTC and costs
  nothing.
- The 100,000 are shared with the account's other Workers. `wishlist` runs its Worker
  in front of every file (`run_worker_first = true`), so its visits spend the same
  allowance, and when the requests run out the whole gift list is down, not only its
  writes. `interactive_fiction` is files only and is not affected.

What holds in every case is the refusal above: the worst day ends with taps that are
not sent, never with a bill. Redo this when `pace` or `TABS_PER_DAY` changes; the
test of `pace` pins its order (shorter with a round open, longer with quiet, then
nothing), not its numbers.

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
