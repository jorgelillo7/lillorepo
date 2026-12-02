# External APIs — unofficial specs

Reverse-engineered OpenAPI specs for the third-party APIs this monorepo
consumes. Source of truth for behaviour is always the SDK code
(`core/sdk/`); these specs are a human-readable map of what we've seen
in the wild.

## Files

| File | What |
|---|---|
| `analitica-fantasy-api.yaml` | Analítica Fantasy ("Oráculo") routes read by `core/sdk/oraculo.py` or evaluated: the lists API and its `sistema` values, the LaLiga-Fantasy-only `fantasy-points` API, the leaderboards, and the pages read out of their flight payload (predictions, which are always Diario AS; the calendar predictor; match, player and power-ranking pages). OpenAPI 3.1. |
| `jornada-perfecta-api.yaml` | Jornada Perfecta routes read by `core/sdk/jp.py` or evaluated: the app's `fitness-daily` API (the only source of projections, behind the app token) and its score ids, which are Biwenger's; the other app routes; and the website's pages (market mirror, probable lineups with starter percentages, player cards, injuries). The site's `robots.txt` disallows AI crawlers, so its pages are documented, not scraped. OpenAPI 3.1. |
| `biwenger-api.yaml` | Biwenger backend used by `core/sdk/biwenger.py`. Covers auth, account, market (incl. your pending bids), offers (inbox + decisions), squad, lineup, league settings and reports, the board's money movements (enough to rebuild hidden balances), per-player price history, fixture difficulty and the cf-base player DB. OpenAPI 3.1. |

## Terms of use: the owner's decision

Decided by the owner on 2 December 2026, after the terms were raised in a
review. Analítica Fantasy's terms forbid scraping without permission and its
`robots.txt` disallows `/api/`; Jornada Perfecta's projections sit behind the
app's token. Both keep being read, on three conditions:

- **Personal and non-commercial.** One private league, no advertising, nothing
  sold.
- **Few requests.** Each Oráculo route at most once an hour, sequential, with a
  user agent that names this project; Jornada Perfecta once per refresh.
- **No republication.** Their numbers reach Telegram messages for the owner and
  the league's own chat, and Firestore for grading. They are never published,
  the project's website included.

A change that breaks one of the three (a public page showing projections, a
crawl, a new high-frequency job) needs a new decision first.

## How to view

Pick one — they all eat the same YAML.

### Quick (no install)

Paste the file content into the online viewer:
- <https://editor.swagger.io/>

### Locally with Docker (recommended)

```bash
docker run -p 8080:8080 \
  -e SWAGGER_JSON=/spec/biwenger-api.yaml \
  -v "$(pwd)/docs/external:/spec" \
  swaggerapi/swagger-ui
```

Then open <http://localhost:8080>. Stop with `Ctrl-C`.

### VS Code

Install the extension **Swagger Viewer** (Arjun G). Open the YAML and
press `Shift+Alt+P` → "Preview Swagger".

### Insomnia / Bruno / Postman

Each one has an "Import OpenAPI" option that takes the YAML directly.
Useful when you want to actually make requests against Biwenger from a
tool other than the SDK.

## Editorial rules

- **Only document what we've verified live.** Speculative endpoints we
  haven't called don't go here.
- Every path entry carries `x-verified-at: YYYY-MM-DD` with the last
  date a real capture matched the spec. If you change a request shape
  in the SDK, bump that date here too.
- The `Owner.price` field is the **acquisition price** (what the user
  paid), NOT the live market value. See the spec description — this
  trips people up because the field name suggests otherwise.
- The disclaimer at the top of the spec is non-negotiable. This is not
  an official Biwenger API and we are not authorised to redistribute it.

## Why bother

Without this file, every time we need to remember "wait, does
`/offers` GET return the inbox or just history?" the answer lives only
in `core/sdk/biwenger.py` docstrings + the head of whoever discovered
it last. This is the index.
