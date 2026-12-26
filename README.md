# lillorepo

[![CI](https://github.com/jorgelillo7/lillorepo/actions/workflows/ci.yml/badge.svg)](https://github.com/jorgelillo7/lillorepo/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/jorgelillo7/lillorepo)](LICENSE)
![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white)

Monorepo of personal projects: Python services under Bazel, targeting Google Cloud Platform, plus three Node packages outside Bazel. Hosts **Biwenger Tools** (fantasy-football league analytics), **Be Water** (open catalog of Spanish bottled waters, on its own GCP project), **Chuck Norris Bot** (resurrected 2015 side project, now in the same infra), **Interactive Fiction** (a web reader for Twine stories, served from Cloudflare), **Wishlist** (a shared gift list for Christmas and birthdays, also on Cloudflare) and **La penúltima** (rounds at a bar ordered from every phone, and the bill split, on Cloudflare too).

> See [`STATUS.md`](STATUS.md) for the living maturity score, the full capability inventory and the multi-product state of the repo.

## Architecture

```mermaid
graph TD
    BWAPI[Biwenger API] -->|board messages| SJ[scraper_job<br/>Cloud Run Job]
    BWAPI -->|squads + market + offers| API[biwenger-api<br/>Cloud Run Service]
    JP[Jornada Perfecta<br/>private API] -->|predictions| API
    SJ -->|writes| FS[(Firestore)]
    FS -->|reads| WEB[web<br/>Cloud Run Service]
    FS -->|auto-bid log, board archive| API
    API -->|PNG + summary| TG[Telegram]
    USR((Users)) -->|/menu /analizar /pujar ...| BOT[bot<br/>Cloud Run Service]
    USR -->|draft group: /soy /pick ...| BOT
    USR -->|public chats: /saldos /top ...| BOT
    BOT -->|HTTP + ID token| API
    SCH[Cloud Scheduler] -->|daily digest + auto-bid| API
    SCH -->|kick-off lineup tick| API
    SCH -->|weekly| SJ
    USR -->|/random /science ...| CBOT[chucknorris_bot<br/>Cloud Run Service]
    CN[chucknorris.io] --> CBOT
    USR -->|browse + add waters| BW[be_water/web<br/>Cloud Run Service]
    BW --> BWFS[(Firestore + GCS<br/>be-water-app project)]
    GEM[Gemini API] -->|label OCR + studio| BW
    EUL[EU recognised-waters list] -->|refreshed by hand, reviewed as a PR| BW
    GS[Google Sheets] -->|competiciones| WEB
    USR -->|browse| WEB
    STO[Author's story repo] -->|npm run deploy| IF[interactive_fiction<br/>Cloudflare static site]
    USR -->|read + play| IF
    USR -->|reserve a gift| WL[wishlist<br/>Cloudflare Worker + D1]
    USR -->|order a round, split the bill| LP[penultima<br/>Cloudflare Worker + D1 + Durable Object]
```

## Packages

| Package | Description | Deployment |
|---------|-------------|------------|
| `biwenger_tools/web` | Flask analytics dashboard | Cloud Run Service |
| `biwenger_tools/scraper_job` | League board scraper → Firestore (deterministic doc IDs, idempotent) | Cloud Run Job (weekly cron) |
| `biwenger_tools/api` | Biwenger business logic over HTTP: `/teams`, `/lineups/auto-pick`, `/budget/recommendations`, `/digests/daily`, `/managers`, `/draft/*` (annual snake draft), etc. Renders PNG, sends to Telegram. | Cloud Run Service (`--no-allow-unauthenticated`) |
| `biwenger_tools/bot` | Webhook handler for `/menu`, `/analizar`, `/mercado`, `/alinear`, `/preview`, `/recomendar`, `/comparar`, `/saldos`, `/top`, `/pujar`, `/ofertas`, `/emergencia`, `/pacto`, `/publico`, `/scrapper`, `/version`, `/help` plus inline-keyboard callbacks — calls the api with an ID token. Also arbitrates the annual draft (`/soy`, `/pick`, `/estado`, `/deshacer`, `/liberar`, `/exportar`) from a separate Telegram group, and answers allowlisted league mates a public set (`/saldos`, `/movimientos`, `/analizar`, `/top`, `/mercado`). | Cloud Run Service |
| `chucknorris_bot` | Webhook handler that fetches jokes from chucknorris.io | Cloud Run Service |
| `be_water/web` | Open catalog of Spanish bottled waters: composition, provenance, similarity recommender, photo adds with Gemini label OCR, community ranking + achievements | Cloud Run Service (own GCP project `be-water-app`) |
| `interactive_fiction` | Twine/Harlowe interactive stories played in 3D: each scene a room to look around (three.js + Spark), the text as subtitles, autosave, the end code carried between chapters, a validator and a path explorer that test a chapter before it ships. Node + Vite, outside Bazel; story text is not in the repo | Static site on Cloudflare (Workers static assets): `interactive-fiction.jorgelillo.workers.dev` |
| `wishlist` | Shared gift list: a shop photo per gift, anyone with the link reserves one and marks it bought, no accounts; names only the owner sees. Node, outside Bazel | Cloudflare Worker with D1: `wishlist.jorgelillo.workers.dev` |
| `penultima` | "La penúltima", rounds at a bar: anyone with a table's link answers "¡Otra ronda!" from their phone, one list comes out for the bar, and the bill is split by what each one drank; no accounts. Node, outside Bazel | Cloudflare Worker with D1 and a Durable Object: `penultima.jorgelillo.workers.dev` |

## Repository Structure

```
/core           Shared library: GCP, Firestore, Telegram, Gemini, HTTP retry, web helpers
/packages       Self-contained projects, one per subdirectory. Most are
                deployed services (table above); my_photos is a personal
                project: a plan and one script
/docker         Pre-built Python base image (all deps pre-installed)
/infra          Terraform for the static GCP layer of both projects (infra/README.md)
/openspec       Behaviour specs, the canonical record of what each package must do
/tools          Custom Bazel macros (python_service, python_job)
/platforms      Platform definition (linux/amd64, what every image targets)
/scripts        CI guards (dependency-layer sync, test selection), GCP cost and cleanup
/system         Claude Code skills, rules and subagent roles about the Mac and the owner's habits, not the repo; installed with scripts/install-system.sh
/docs           Operations runbook, setup guides, technical audit notes
```

## Build System

Python is built with [Bazel](https://bazel.build/) (bzlmod). All Python dependencies are pinned with hashes in `requirements_lock.txt`.

A package that is not Python lives outside Bazel with its own toolchain, its
own CI job and its own runbook; Bazel would only add a second dependency graph
for code that shares nothing with `core`. Today that is `interactive_fiction`,
`wishlist` and `penultima`: npm, a lockfile, a job each in `ci.yml` (`Interactive fiction`,
`Wishlist` and `Penultima`, all required), and their READMEs
([interactive_fiction](packages/interactive_fiction/README.md),
[wishlist](packages/wishlist/README.md), [penultima](packages/penultima/README.md)) for the commands.

```bash
# Build everything
bazel build //...

# Run all tests
bazel test //... --test_output=streamed

# Run web app locally (Flask dev server)
bazel run //packages/biwenger_tools/web:web_local

# Deploy web to Cloud Run
bazel run //packages/biwenger_tools/web:push_image_to_gcp --platforms=//platforms:linux_amd64
cd packages/biwenger_tools/web/ && ./deploy.sh
```

See [`docs/operations.md`](docs/operations.md) for repo-wide workflows, and each
package's `OPERATIONS.md` (e.g. [`packages/biwenger_tools/OPERATIONS.md`](packages/biwenger_tools/OPERATIONS.md))
for its build/test/deploy commands.

## Stack

| Layer | Technology |
|-------|-----------|
| Build | Bazel (bzlmod; the version is in `.bazelversion`), rules_python, rules_oci, rules_pkg |
| Language | Python 3.14; TypeScript on Node for `interactive_fiction`, `wishlist` and `penultima` |
| Web | Flask + Gunicorn |
| Cloud | GCP — Cloud Run Services, Cloud Run Jobs, Secret Manager, Artifact Registry, Cloud Scheduler |
| Storage | Firestore (native, regional `europe-southwest1`), Google Sheets (competiciones), Cloud Storage (front pages, draft files, `be_water` photos); D1 for `wishlist` and `penultima` |
| CI/CD | GitHub Actions deploys the GCP services; `interactive_fiction`, `wishlist` and `penultima` deploy by hand with Wrangler |

## Core Library

`//core` exposes granular Bazel targets. **Every service and job passes `core_deps`** and links only the slices its imports name:

```starlark
service(main = "app.py", core_deps = ["//core:serving", "//core:telegram"])
```

The macro still defaults to the `//core` umbrella when `core_deps` is omitted, so a new package builds without it — but do not leave it out. While nothing passed it, every file in `core/` reached every package: a one-line edit to Biwenger's API client ran most of the test suites, including a bot that has never heard of Biwenger. Omitting a slice a package needs fails in the Bazel sandbox, loudly, which is the cheap direction to be wrong in.

This scopes the **build graph**, not the image: `docker/Dockerfile.base` pip-installs every dependency regardless, so narrowing `core_deps` does not make a container smaller. Nor does it shrink `core_srcs.tar`, which ships all of `core/` unconditionally. A size win needs two more things that do not exist yet — that base image generated from the lock (see `docs/technical/parked-work.md` § Per-service base images) **and** a per-service base, since today all six images share one.

`core` holds what two or more packages import, with no knowledge of any one of them:

| Target | Contains | Used by |
|--------|----------|---------|
| `//core:base` | `utils.py` (logger, secret readers) and `constants.py` (`MADRID_TZ`) | every package |
| `//core:firestore` | Thin Firestore CRUD helpers (get/set/list/query/count/batch_write/delete_collection) | be_water, biwenger_tools |
| `//core:gcp` | Sheets API + Cloud Run Jobs trigger helpers + GCS object upload/download | be_water, biwenger_tools |
| `//core:gemini` | Gemini client behind the label OCR | be_water |
| `//core:http` | `retry_http_request` — the shared retry/backoff wrapper | biwenger_tools |
| `//core:serving` | Gunicorn production runner | every service |
| `//core:telegram` | Telegram Bot API client + webhook helpers (parse, secret validation) | every package |
| `//core:web` | Flask helpers — CSRF, rate limiting, proxy trust, headers, compression | every web service |
| `//core` | Umbrella — all of the above | |
| `//core:core_srcs` | Tar of sources for Docker layers | |

`//core:gemini` and `//core:http` have one consumer each today. They stay because they are generic clients the next package is likely to need: Gemini already generates the images in lillo-android-apps, through that repo's own script. Every slice also carries `//core:base`. `LEAGUE_ID` is **not** in it — league-specific values live in `packages/biwenger_tools/constants.py`, because anything in that shared base reaches every package that links any slice at all.

What only Biwenger reads lives in that package: the Biwenger, Jornada Perfecta and Oráculo clients in `packages/biwenger_tools/sdk/` (`:biwenger_sdk`, `:jp_sdk`, `:oraculo_sdk`) and the domain models in `packages/biwenger_tools/domain/` (`:domain`, with symmetric `from_firestore` / `to_firestore` methods). A service that links one also lists its files in `package_srcs`, because the code layer copies only the module's own directory.

## Service accounts

No workload runs as a project's default compute account — those hold no role
at all. Each service has its own account with only what it touches, granted on
the resource (the secret, the bucket, the service, the job) wherever IAM
allows it.

| Account | Runs | May |
|---|---|---|
| `run-biwenger-api` | `biwenger-api` | read/write Firestore · read `biwenger-credentials` and `biwenger-telegram` · read/write objects in `gs://biwenger` · run the scraper job |
| `run-biwenger-bot` | `biwenger-bot` | read `biwenger-telegram` · call `biwenger-api` |
| `run-biwenger-web` | `biwenger-summary` | **read** Firestore · read `biwenger-web` · run the scraper job · read the "Biwenger" Drive folder (Viewer) |
| `run-biwenger-scraper` | job `biwenger-scraper-data` | read/write Firestore · read `biwenger-credentials` and `biwenger-telegram` |
| `scheduler-invoker` | the three Cloud Scheduler jobs | call `biwenger-api` · run the scraper job |
| `run-chucknorris-bot` | `chucknorris-bot` | read `chucknorris-secrets` |
| `run-be-water` (project `be-water-app`) | `be-water` | read/write Firestore · read/write objects in `gs://be-water-photos` · read `be-water-secrets` |
| `biwenger-tools-sa` | CI (`deploy.yml`) | push images · deploy Cloud Run in both projects · act as the `run-*` accounts · project Viewer on `biwenger-tools` · read `biwenger-telegram` and `chucknorris-secrets` · prune both registries — keyless through Workload Identity, `master` only |
| `terraform-plan` | CI (`infra.yml`) | **read** configuration and IAM in both projects, the budgets and the Terraform state — keyless, its own WIF pool, any ref |

The accounts in `biwenger-tools` are `…@biwenger-tools.iam.gserviceaccount.com`.
Who may call each service is separate: the webs and the bots answer anyone,
`biwenger-api` only the accounts above. A grant covers a whole secret, so
secrets are split by who reads them: the bot and the web cannot read the
Biwenger password or the JP token. A new service gets its own account the same way
([`packages/biwenger_tools/DEPLOY_YOUR_OWN.md`](packages/biwenger_tools/DEPLOY_YOUR_OWN.md)
step 7). The rationale is in [`docs/gcp.md`](docs/gcp.md).

## Deployment

The GCP services deploy from CI on every push to `master`. The three Cloudflare Workers, `interactive_fiction`, `wishlist` and `penultima`, are deployed by hand with Wrangler (`npm run deploy` in the package; see its `OPERATIONS.md`). Per-service `paths-filter` only deploys what changed (`core/`, `tools/`, `docker/`, `MODULE.bazel` or the package itself triggers that service):

1. **Lint** — `scripts/lint.sh`: Ruff (format, lint, imports) and mypy on `core/` and `packages/`, then the repo's stdlib guards (see [`docs/setup/linter.md`](docs/setup/linter.md))
2. **Test** — runs all test suites in parallel (gated on lint passing)
3. **Deploy** (selective, in parallel):
   - **web** → `biwenger-summary` Cloud Run Service
   - **scraper_job** → `biwenger-scraper-data` Cloud Run Job
   - **api** → `biwenger-api` Cloud Run Service
   - **bot** → `biwenger-bot` Cloud Run Service
   - **chucknorris_bot** → `chucknorris-bot` Cloud Run Service
   - **be_water/web** → `be-water` Cloud Run Service (cross-project deploy to `be-water-app`)
4. **Cleanup** — removes old images from Artifact Registry (keeps only the newest digest of each service image; for `python-base`, the tagged manifest and its recent children)
