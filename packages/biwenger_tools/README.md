# Biwenger Tools

## Does your Biwenger league drama deserve to live forever?

Do you enjoy the banter and trash talk between friends that keeps your leagues alive? Does it annoy you when it all gets buried under ads or wiped when the season resets?

Here is the solution! This project is a **backup + web + analysis** system so your most epic messages, legendary feuds, and tactical breakdowns are preserved and accessible. And yes, it was built with more than a little help from AI ;)

---

**Running it for your own league?** [`DEPLOY_YOUR_OWN.md`](DEPLOY_YOUR_OWN.md) — your GCP project, your bot, your secrets, step by step.

## Packages

Four modules working together to archive, visualise and analyse data from a Biwenger league. Each one has its own README with entry point, gotchas, and local dev notes — this file is just the index.

| Package | Deployment | Detail |
|---|---|---|
| [`scraper_job/`](scraper_job/README.md) | Cloud Run Job (weekly cron) | Scrapes the league board and writes to Firestore (deterministic doc IDs, idempotent) |
| [`web/`](web/README.md) | Cloud Run Service | Flask dashboard at https://biwenger-summary-pjpqofuevq-no.a.run.app/ — reads Firestore (server-side queries + composite index) plus Sheets for the competitions page (Liga H2H, copas, trofeos) |
| [`api/`](api/README.md) | Cloud Run Service | Biwenger business logic over HTTP — `/teams`, `/lineups/auto-pick`, `/budget/recommendations`, `/market/auto-bid`, `/digests/daily`, `/draft/*`, etc. Renders PNG + posts to Telegram |
| [`bot/`](bot/README.md) | Cloud Run Service | Telegram webhook → calls `api` with an OIDC ID token. Also arbitrates the annual snake draft from a separate Telegram group, and answers allowlisted league mates a public command set |

## How they fit together

```
┌────────────┐  weekly cron     ┌──────────────┐
│ scraper_job│ ────────────────▶│   Firestore  │◀── api writes here too:
└────────────┘                  │  (native, EU)│    bid log, pacts, rebuild
                                └──────┬───────┘    plans, projection ledger;
                                       │            and reads the board archive
                                       │ server-side query (composite index)
                                       ▼
                               ┌───────────────┐
   browse ─────────────────────│      web      │
                               │ Cloud Run Svc │
                               └───────────────┘

                          ┌──────────────────────────────┐
                          │   api  (Cloud Run Service)   │
                          │   Flask + matplotlib         │
                          │   /teams /market /lineups    │
                          │   /budget /market/auto-bid   │
                          │   /digests/daily             │
                          └──────────────────────────────┘
                              ▲                    │
                              │ ID token           │ sendPhoto / sendMessage
                              │ (run.invoker)      ▼
                          ┌───────────┐       ┌────────────┐
   Telegram ──webhook────▶│   bot     │       │  Telegram  │
                          │ (Service) │       │            │
                          └───────────┘       └────────────┘

                          ┌──────────────────┐   HTTPS + OIDC, to `api` and the scraper job
                          │ Cloud Scheduler  │ 07:15 digest (auto-pick, auto-bid, trader, offers)
                          └──────────────────┘ every 15 min 07–23 kick-off lineup · Sun 22:00 scraper
```

## How the projection is built

Every lineup, captain, clausulazo and bid rides on one number. Jornada Perfecta
is the base; Analítica Fantasy's Oráculo is a second opinion that nudges it.

```mermaid
flowchart TD
    JP["📊 Jornada Perfecta"]
    OR["🔮 Oráculo · points"]
    LST["🏅 Shortlists · goals, assists, best per position"]
    CHK{"Enough data?"}
    MIX["⚖️ Blend · 70% JP + 30% Oráculo"]
    ONLY["📊 JP alone · flagged in the photo"]
    PLUS["★ Bonus · +3% per list, max 3"]
    OUT(["⭐ Our projection"])
    JP --> CHK
    OR --> CHK
    CHK -->|yes| MIX
    CHK -->|no| ONLY
    MIX --> PLUS
    ONLY --> PLUS
    LST --> PLUS
    PLUS --> OUT
```

**Everything lands in one number.** JP is the base, the Oráculo blend moves it
when there is data, and appearing on Oráculo's shortlists adds a bonus on top —
stacked, so a player on three lists gains more than one on a single list.

`chollos` is deliberately excluded from the bonus: it ranks *value*, and its
players are cheap and score less (1.1M and 4.10 points on average, against 7.0M
and 5.10 for the rest). Rewarding it in a points projection would promote cheap
players in the eleven, where price is irrelevant. It feeds the chollos trade
instead: a thin margin over the asking price on every one in the day's market,
bought to resell rather than to field.

**JP never stops being the base.** Oráculo can only move it, and only when
enough of the squad is covered — midweek a matchday is barely projected, so the
blend switches off and the photo says so rather than ranking three lucky
players above everyone else.

The two are not on the same scale (JP runs to ~900, Oráculo to ~10), so a
reading is converted to **the JP value at the same rank** rather than through a
multiplier. A single factor was tried first and dragged good players *down*:
Oráculo has a floor, so the ratio between the two collapses at the bottom — 133
among players projecting 400+, 91 below, 15 for one at JP 12 — and with most of
the league being substitutes, they set the median. The percentile map has no
such bias and survives either provider rescaling its own numbers.

### How a player is valued

**Sources and what each is for.**

| Source | Role |
|---|---|
| Jornada Perfecta `fitness-daily` | The base: one number per player for his next game as it sees it. |
| Oráculo, all-player route (LaLiga Fantasy scale) | The blend's second opinion, at 30 % (`ORACULO_W`). Read as a rank through the percentile map, never as points; one map holds one scale. |
| Oráculo, Biwenger page per matchday | Chance of starting and which fixture a row is for. Its points (Diario AS) never reach the blend; the ledger stores them for grading. |
| Oráculo, recommendation lists (SofaScore) | The list bonus, and the points source when the all-player route cannot be read (`ORACULO_POINTS=lists`). |

**One gate, once per request.** Oráculo must have points for 60 % of the
players Jornada Perfecta projects (`ORACULO_MIN_COVERAGE`), counted over the
league. Under it nobody is blended and every table of that request reads
Jornada Perfecta alone, which is what happens while a round is in play.

**Split and advanced rounds.** Rounds and fixtures come from Biwenger, read by
round id. A matchday brought forward for a few clubs is a round of its own: the
eleven locks at its first kick-off, scores every game of it, however late, and
the prize arrives after the last one. The round after it has its own lineup.
For the lineup each player is valued for his club's game in the target round:

- Jornada Perfecta's number when it is for that game, blended as usual — and
  also when the game it names is already played: it recomputes overnight but
  keeps naming the played game until the round closes;
- Oráculo's number for that game when Jornada Perfecta's is for another;
- otherwise his number for another game, marked as a stand-in. When his game
  is months away the stand-in is capped by his season points per game and
  weighted by `LINEUP_STAND_IN_WEIGHT` (0.85, set by hand), and a player with a
  real number is worth at least his own stand-in value. So a stand-in never
  beats a real number on raw points alone: the season's output decides.

A club with no game in the round scores 0. Market, offers, trader and clauses
keep valuing a player on his next game.

**Where it is measured.** The ledger (`proyecciones`) keeps, per round,
`league_jp` (Jornada Perfecta for every player), `league_oraculo` (Oráculo for
every player, both scales), `oraculo_reads` and `first_read` (when each read
was taken, and the round's first whole). The 30 % rests on two rounds; grade it
again around Jornada 21, and the stand-in weight after the first split round
has paid.

Behaviour is specified in
[`oraculo-reader`](../../openspec/specs/biwenger_tools/oraculo-reader/spec.md),
[`team-analysis`](../../openspec/specs/biwenger_tools/team-analysis/spec.md),
[`projection-ledger`](../../openspec/specs/biwenger_tools/projection-ledger/spec.md) and
[`auto-pick-lineup`](../../openspec/specs/biwenger_tools/auto-pick-lineup/spec.md).
Whether any of it actually beats JP alone is being measured — see
[`projection-ledger.md`](../../docs/technical/backend/projection-ledger.md),
which also explains why that question cannot be answered yet.

## Service accounts

Every piece runs as its own service account in `biwenger-tools`, holding only
what it touches — none runs as the default compute account, which holds no
role at all. Grants sit on the resource (the secret, the bucket, the service,
the job) wherever IAM allows it.

| Account (`…@biwenger-tools.iam.gserviceaccount.com`) | Runs | May |
|---|---|---|
| `run-biwenger-api` | `biwenger-api` | read/write Firestore · read `biwenger-credentials` and `biwenger-telegram` · read/write objects in `gs://biwenger` (front pages, draft market CSV, cup images) · run the scraper job |
| `run-biwenger-bot` | `biwenger-bot` | read `biwenger-telegram` · call `biwenger-api` |
| `run-biwenger-web` | `biwenger-summary` (web) | **read** Firestore · read `biwenger-web` · run the scraper job (admin button) · read the "Biwenger" Drive folder (Viewer, shared by hand) |
| `run-biwenger-scraper` | job `biwenger-scraper-data` | read/write Firestore · read `biwenger-credentials` and `biwenger-telegram` |
| `scheduler-invoker` | the three Cloud Scheduler jobs | call `biwenger-api` (07:15 digest, every-15-min kick-off lineup) · run the scraper job (Sunday 22:00) |
| `biwenger-tools-sa` | CI (`deploy.yml`, keyless via Workload Identity, `master` only) | push images · deploy Cloud Run · act as the `run-*` accounts above · project Viewer · read `biwenger-telegram` and `chucknorris-secrets` (register the bot webhooks) |

Public reach is separate from these: the web and the bot answer anyone
(`allUsers` invoker), the api only its callers above. Two things to know when
changing anything here:

- **A grant covers a whole secret**, so the keys are split by who reads them
  (`biwenger-credentials`, `biwenger-telegram`, `biwenger-web`): a new key goes
  into the secret of the services that use it, never into a shared one.
- **A new service gets its own account**, created and granted as in
  [`DEPLOY_YOUR_OWN.md`](DEPLOY_YOUR_OWN.md) step 7 and passed with
  `--service-account` in `deploy.yml`; CI needs `iam.serviceAccountUser` on it.

The full table, including `chucknorris-bot` and `be-water`, is in
[`docs/gcp.md`](../../docs/gcp.md#runtime-identities--one-service-account-per-service).

## Where the data lives

Every Firestore collection, its document id, its indexes and why it is shaped
that way — and how it measures up to Google's best practices — is in
[`docs/firestore.md`](../../docs/firestore.md). The one-line version: what only
grows (comunicados, clausulazos, the board archive) is never deleted; what is
derived from it is rebuilt whole every Sunday.

## Operational commands

See [`OPERATIONS.md`](OPERATIONS.md) for the full per-module reference (build, test, local run, deploy), plus season rollover and Firestore maintenance. Repo-wide workflows live in [`docs/operations.md`](../../docs/operations.md).

## Stack at a glance

Python 3.14 · Flask · matplotlib · BeautifulSoup · `requests` · Bazel (`@pypi`) · Cloud Run + Cloud Run Jobs + Cloud Scheduler · Secret Manager · Artifact Registry · Firestore · Google Sheets API.
