# INFRA — GCP inventory at a glance

One screen to know **which projects exist, which services each one uses, and
where they live**. The *why* behind every choice stays in `docs/gcp.md`
(cost decisions, single-region policy, secret consolidation). Update this
file whenever a service/bucket/secret is added or moved — `scripts/check-gcp-costs.sh`
audits most of what's listed here. The static layer of both projects (accounts,
grants, secrets, registries, buckets, Firestore settings, Scheduler, budgets) is
declared as code in [`infra/`](infra/README.md); this file is the readable
summary, `infra/` is what a `terraform plan` checks.

Default region: **`europe-southwest1` (Madrid)** — deviations are called out.

---

## Project `biwenger-tools`

The Biwenger league platform (packages `biwenger_tools` + `chucknorris_bot`).

| Product | In use | Notes |
|---|---|---|
| Cloud Run (services) | `biwenger-api` · `biwenger-bot` · `biwenger-summary` (web) · `chucknorris-bot` | All minScale=0 |
| Cloud Run (jobs) | `biwenger-scraper-data` | Sundays 22:00 via Scheduler |
| Firestore | `(default)` — `europe-southwest1` | Top-level collections: auto_bid_log, board_archive, clausulazos, comunicados, digest_runs, draft, pactos, palmares, participacion, price_snapshots (the trader's daily prices, kept 400 days), proyecciones, public_cache, public_members, tabla_justicia |
| Cloud Storage | `biwenger` — **`us-central1`** | public read; the newspaper, the draft market CSV and the cup-winner images. Written by `run-biwenger-api`; one league member may upload under `special-tournaments/` only. US for the always-free tier, as `be-water-photos` |
| Cloud Storage | `lillorepo-tfstate` — **`us-central1`** | private, versioned Terraform state for both projects ([`infra/`](infra/README.md)); created by hand, not by Terraform |
| Artifact Registry | `biwenger-docker` | service images + shared `python-base` (linux/amd64 only, bytecode compiled in) |
| Secret Manager | 4 secrets ×1 active version | `biwenger-credentials`, `biwenger-telegram`, `biwenger-web`, `chucknorris-secrets` — one regional JSON secret per consumer; no key files |
| Cloud Scheduler | 3 jobs — **`europe-west1`** | daily digest 07:15, weekly scraper, kickoff lineup every 15 min 07–23 h (Scheduler is not offered in Madrid) |
| Workload Identity Federation | pool `github` / provider `github-oidc` | keyless deploys for the whole repo, restricted to `jorgelillo7/lillorepo` **on `master`** |
| Workload Identity Federation | pool `github-plan` / provider `github-plan` | read-only `terraform plan` from `infra.yml` on any ref, as `terraform-plan` |
| Service accounts | `run-biwenger-api` · `-bot` · `-web` · `-scraper` · `run-chucknorris-bot` · `scheduler-invoker` · `biwenger-tools-sa` (CI) · `terraform-plan` (CI, read-only) | one per service, minimal grants — what each may do: `README.md` → "Service accounts"; the default compute account holds **no role** |
| Budget | €1/month alert | filtered to the two system projects, this one and `be-water-app` |

## Project `be-water-app`

The Be Water catalog (package `be_water`).

| Product | In use | Notes |
|---|---|---|
| Cloud Run (services) | `be-water` | minScale=0, public |
| Firestore | `(default)` — `europe-southwest1` | Top-level collections: users, water_analyses, water_revisions, waters |
| Cloud Storage | `be-water-photos` — **`us-central1`** | bottle photos, public read. Deliberately US: Storage's 5 GB always-free tier only exists in US regions; Madrid would bill from byte one |
| Artifact Registry | `be-water-docker` | `web` image (base pulled from `biwenger-docker`) |
| Secret Manager | 1 secret ×1 version | `be-water-secrets` (JSON: flask key + Telegram bot + Gemini key — consolidated on purpose) |
| Service account | `run-be-water` | Firestore, objects in `be-water-photos`, `be-water-secrets` — the compute default holds no role |
| Budget | €1/month alert | filtered to this project |

Deploys to this project run from the shared WIF service account
(`biwenger-tools-sa`), granted `run.admin` + `artifactregistry.writer` +
actAs on `run-be-water`, plus `artifactregistry.repoAdmin` on the `be-water-docker`
repo so the CI cleanup job can delete old digests.

## Outside GCP (but part of the picture)

| Thing | Where | Notes |
|---|---|---|
| Gemini API keys | free: `gen-lang-client-0434934257` · paid fallback: `gen-lang-client-0059905191` ("Be Water") | paid project: billing linked + €1 budget + a **daily cap** of 200 text / 50 image requests (`packages/be_water/OPERATIONS.md`) |
| Telegram bots | `@be_water_app_bot` (catalog notifications) · biwenger league bot · Chuck Norris bot | tokens in Secret Manager |
| GitHub secrets | 4 | `COMPETICIONES_SHEET_IDS_25_26`, `COMPETICIONES_SHEET_IDS_26_27` — one per season, `;`-separated ids — and `TF_BILLING_ACCOUNT` and `TF_ALERT_EMAIL` for `infra.yml` (+ WIF needs none) |

## Cost guardrails

- Cloud Scheduler uses **3 of 3** free jobs across the billing account (the
  quota is per billing account, not per project — the next cron needs a paid
  job or a consolidation), and photo storage rides
  the US always-free tier.
- **Secret Manager sits at 5/6** (`biwenger_tools` split by consumer into three secrets; one each for `chucknorris_bot` and `be_water`). The free tier is 6 *active*
  versions per billing account, and "active" counts **Enabled and Disabled
  alike** — disabling a version does not stop it billing, only destroying it
  does. The account reached 8 once, because rotating a secret adds a version
  and the repo-wide runbook never said to destroy the one it replaced; see
  "Updating a secret" in `docs/operations.md`, which now does. Overage is
  $0.06 per version per month. Nothing prunes automatically —
  `scripts/check-gcp-costs.sh` reports, it does not clean. A new package
  should keep to one JSON secret, and split it by consumer only when two services need different values.
- **Artifact Registry's 0.5 GB is per billing account too.** Steady state is
  well under it (a 127 MB amd64 base shared by every service image, plus each
  package's thin layers); a base rebuild adds a full copy until the CI cleanup
  removes untagged digests older than 24 h, so rebuild once per change, not
  per experiment, and move `latest` only after the merge
  (`.claude/skills/check-deps/UPGRADING.md`).
- Five €1 monthly budget alerts on the billing account (`infra/budgets.tf`):
  the two system projects together, `be-water-app` alone, and one per Gemini
  project (be-water, historias, Android).
  `scripts/check-gcp-costs.sh` is the auditor — run without flags it sweeps
  both projects and closes with the account-wide Secret Manager version count.
