# biwenger_api

Cloud Run **Service** (`biwenger-api`) that exposes the Biwenger business
logic over HTTP. Called by:

* the Telegram bot, once per command (low-latency synchronous HTTP);
* Cloud Scheduler: the 07:15 digest, and the kick-off tick every quarter hour 07:00–23:45.

Deployed with `--no-allow-unauthenticated`. Invokers authenticate with an
OIDC ID token; the bot's and the Scheduler's service accounts both have
`roles/run.invoker` on this service.

## Endpoints

| Method | Path | Notes |
|---|---|---|
| `GET`  | `/health` | Liveness. **Do not use `/healthz`** — Google Frontend reserves it on `*.run.app`. |
| `GET`  | `/version` | `{service, commit, deploy_time}` |
| `GET`  | `/teams[?manager=<id>]` | One squad if `manager` is set; all managers + market otherwise |
| `GET`  | `/managers` | League managers list (powers the bot's `/analizar` picker) |
| `GET`  | `/market` | Transfer market (was `/mercado`) |
| `POST` | `/lineups/auto-pick` | Pick + apply lineup (was `/alinear`) |
| `POST` | `/lineups/kickoff` | Scheduler tick: the same pick 30 min before the round's first kick-off, nothing otherwise |
| `GET`  | `/budget/recommendations[?top=N]` | Top-N affordable clausulazo targets per position |
| `POST` | `/digests/daily` | Cron only — squad, market, lineup, auto-bid, trader, offers |
| `POST` | `/market/auto-bid` | Tiered auto-bid on the daily market — chained into `/digests/daily`; also the bot's `/pujar` |
| `POST` | `/scraper/trigger` | Queue a scraper job execution — bot's `/scrapper` |
| `POST` | `/emergency/clausulazo/preview`, `/emergency/clausulazo/execute` | Emergency clausulazo: plan, then buy on confirmation |
| `POST` | `/emergency/rebuild/execute` | Execute a stored squad-rebuild plan |
| `POST` | `/offers/inbox`, `/offers/decide` | Score the received offers — bot's `/ofertas` — and accept or reject one |
| `POST` | `/periodico/portada` | Publish a front page sent to the bot |
| `POST` | `/league/compare` | `/comparar`: value and best-eleven SF of every squad |
| `POST` | `/league/cash` | `/saldos`: every manager's cash, money in clauses and max bid |
| `POST` | `/league/top` | `/top`: every squad's five best, one image |
| `GET`/`POST` | `/pact`, `/pact/toggle` | The non-aggression pact behind `/pacto` |
| `POST` | `/public/check` | The bot's gate for non-owner chats; remembers unknown ones |
| `GET`/`POST` | `/public/members` | The public allowlist behind `/publico` |
| `POST` | `/public/league/cash`, `/public/movements`, `/public/managers`, `/public/teams`, `/public/top` | Public commands, answered to `chat_id`, cached in `public_cache` |
| `GET`  | `/draft/managers` | Draft managers + who has claimed each — backs the `/soy` picker |
| `POST` | `/draft/register` | Bind a Telegram user to a draft manager |
| `GET`  | `/draft/state` | Whose turn it is, budgets/spend/squad size per manager |
| `POST` | `/draft/pick` | Resolve free-text `query` against the frozen market and apply the pick |
| `POST` | `/draft/pick/confirm` | Apply a pick already disambiguated (candidate tapped) |
| `POST` | `/draft/undo` | Revert the most recent pick — draft admin only |
| `GET`  | `/draft/export` | Every applied pick, in draft order |

Convention: `GET` when the endpoint only **reads** from Biwenger / JP (sends
PNG to Telegram as a side effect of the response). `POST` when it mutates
external state (Biwenger lineup PUT, scheduled cron tick).

## Local dev

```bash
bazel run //packages/biwenger_tools/api:api_local
```

```bash
curl localhost:8080/health
curl localhost:8080/version
```

## Tests

```bash
bazel test //packages/biwenger_tools/api:api_tests --test_output=streamed --test_arg=-v
```

## Deploy

CI on push to `master` when `packages/biwenger_tools/api/**`,
`packages/biwenger_tools/sdk/**`, `packages/biwenger_tools/*.py`, `core/**`,
`tools/**`, `docker/**` or `MODULE.bazel` changes. Cloud Run resource name:
`biwenger-api`. See [`OPERATIONS.md`](../OPERATIONS.md) §3 for local run,
tests, smoke test and manual deploy.

## Code layout

The main files; `logic/` holds one module per capability (see
[`openspec/specs/biwenger_tools/`](../../../openspec/specs/biwenger_tools/)).

```
api/
├── app.py                # Flask routes (thin shells)
├── config.py             # Secrets + URLs + JP token
├── player_formatting.py  # Status/position helpers (status_emoji, short_position)
├── logic/
│   ├── actions.py        # run_teams, run_market, run_auto_pick_lineup, run_league_*, run_public_*
│   ├── digests.py        # run_daily — the cron
│   ├── recommendations.py# run_recommendations — /budget/recommendations
│   ├── lineup.py         # pick_lineup + format_lineup_message (backtracking + memoised)
│   ├── image_formatter.py# matplotlib PNG renderer
│   ├── player_matching.py# Biwenger ↔ JP name matching
│   ├── rows.py           # build_squad_rows, build_market_rows
│   ├── draft.py          # pure snake-draft state machine (no I/O)
│   └── draft_service/    # /draft/* persistence + Biwenger orchestration
└── tests/
```

Every handler builds the same context with `orchestration.build_context()` (JP
health check, JP index, Biwenger session) so each endpoint stays small. The PNG renderer
and the JSON recommendations endpoint share `build_squad_rows` — the row
dict carries both formatted strings (`Clausulable`, `Cláusula`) and raw
ints (`clause_value`, `clausulable_now`).
