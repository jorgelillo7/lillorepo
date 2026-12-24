# CI/CD

Four workflows. The two that test deliberately do **not** run the same tests.

| Workflow | Runs on | Tests |
|---|---|---|
| [`ci.yml`](#ciyml--the-pull-request-gate) | every pull request | only the suites the change can break |
| [`deploy.yml`](#deployyml) | push to `master` touching a deployable path | `//...`, always |
| [`deploy-watchdog.yml`](#deploy-watchdogyml) | daily | — (dispatches `deploy.yml` if a push event was lost) |
| [`infra.yml`](#infrayml--terraform-plan) | pull requests touching `infra/` · Mondays | — (`terraform plan`, read-only) |

No workflow deploys to Cloudflare: the `interactive_fiction`, `wishlist` and
`penultima` Workers are deployed by hand with Wrangler (see each package's `OPERATIONS.md`).

Scoping is a pull-request optimisation. The branch that deploys keeps verifying
everything, so nothing reaches production having been tested selectively.

---

## `ci.yml` — the pull-request gate

Five parallel jobs: `Lint`, `Test`, and one per Node package outside Bazel,
`Interactive fiction`, `Wishlist` and `Penultima`. Branch protection requires
the first four; `Penultima` is not required yet. The Node
jobs always run and succeed; their steps (`npm ci`, typecheck, `npm test`, and the story verifier for
`interactive_fiction`) run
only when the pull request touches the package.

**Lint** runs `scripts/lint.sh`: Ruff's format check and lint (import order
included) and mypy over the trees `mypy.ini` lists, at the lock's versions
through Bazel, then the repo's own checks —

- `check_base_sync.py`: the lock Bazel resolves and the image production runs
  agree, and every `@pypi` label is a direct dependency (python-conventions
  LP-1–LP-3);
- `check_specs.py`: every test a spec names exists;
- `check_import_paths.py`: no code reaches other code by path (LP-9);
- `check_test_srcs.py`: no `py_test` lists the code it tests in its own `srcs`
  — Bazel would not instrument it, and its coverage would vanish (LP-19);
- `check_url_secrets.py`: no credential written literally into a URL;
- `check_workflow_shell.py`: no comment truncates a multi-line command in
  these workflows.

**Test** runs its suites with `bazel coverage` (the same tests, instrumented)
and writes a coverage summary to the job's summary page
(`scripts/coverage_report.py`, report-only — it never blocks). It picks its
targets from the build graph rather than from a list in this file:

```
scripts/affected_tests.py  →  changed files → Bazel labels → rdeps → test targets
```

So a change under `packages/be_water/` runs be_water's suite alone, a change
under `core/` runs every suite that links it, and a documentation change runs
none. An earlier
version of this idea kept a per-module target list in each workflow; the two
copies drifted until `draft_skill_tests` ran on pull requests and never on
master. A list of "what belongs to what" rots because nothing checks it —
`rdeps` cannot, because it asks the same graph Bazel builds from.

Two things it cannot see, both falling back to `//...`:

- **Build files** — `.bzl`, `BUILD.bazel`, `MODULE.bazel` and the lock are not
  targets, so `rdeps` would report a change to the macro every service loads as
  affecting nothing.
- **CI itself** — editing a workflow or the selector re-runs everything, or the
  decision goes unverified.

The `Test` job **always runs and always reports**, with an empty target list
short-circuiting the Bazel call. Gating the job with `if:` would leave a
required check permanently pending and block every documentation PR.

---

## `deploy.yml`

Runs on a push to `master` that touches `core/`, `tools/`, `docker/`,
`MODULE.bazel`, `.github/workflows/deploy.yml`, or a deployable package:
`packages/biwenger_tools/{web,scraper_job,bot,api,sdk,domain}/`, the `.py` files
directly under `packages/biwenger_tools/`, `packages/chucknorris_bot/`,
`packages/be_water/`. A merge touching nothing else — docs, skills, `scripts/`,
`openspec/` — deploys nothing, and that is expected.

## Stages

```
Lint → Detect changed modules → Run tests ─┬→ Deploy web ────────────┐
                                            ├→ Deploy scraper ────────┤
                                            ├→ Deploy api ────────────┼→ Clean up old images
                                            ├→ Deploy bot ────────────┤
                                            ├→ Deploy chucknorris_bot ┤
                                            └→ Deploy be_water ───────┘
```

1. **Lint** — `scripts/lint.sh`, the same as `ci.yml`'s Lint.
2. **Detect changed modules** — `paths-filter` per service decides which deploys to run. `core/`, `tools/`, `docker/` or `MODULE.bazel` triggers all of them; a package-only change only its own deploy.
3. **Run tests** — `//...`, the full sweep. Unlike `ci.yml`, master never scopes.
4. **Deploy (parallel)** — each service builds and pushes its OCI image, then deploys/updates the matching Cloud Run resource:
   - **web** → `biwenger-summary` Cloud Run Service
   - **scraper_job** → `biwenger-scraper-data` Cloud Run Job
   - **api** → `biwenger-api` Cloud Run Service (`--no-allow-unauthenticated`)
   - **bot** → `biwenger-bot` Cloud Run Service
   - **chucknorris_bot** → `chucknorris-bot` Cloud Run Service
   - **be_water/web** → `be-water` Cloud Run Service on the `be-water-app` project (cross-project, see below)
5. **Clean up old images** — runs `scripts/clean-images-artifact.sh` to prune stale digests from both Artifact Registry repos (`biwenger-docker` + `be-water-docker`).

## deploy-watchdog.yml

Daily scheduled guard against lost push events (the "PR #72 syndrome":
GitHub occasionally drops the push event, so a merge lands on master with no
deploy run and the workflow cannot guard itself). It compares master HEAD
with the latest `deploy.yml` run's snapshot; when deployable paths changed
without a run, it dispatches a full deploy. Docs-only merges (which
legitimately trigger no run) are recognised and skipped. Its path filter
must mirror `deploy.yml`'s `on.push.paths` exactly — update both together. A
wider filter here dispatches a full deploy of all six services for a change
`deploy.yml` ignores, which is how a `release-notes.md` merge once redeployed
everything.

GitHub starts scheduled runs hours late — the cron says 07:47 UTC (08:47 or 09:47 Madrid), the run
usually begins mid-afternoon. It only has to run once a day, so that is fine.

## Required GitHub secrets

| Secret | Description |
|--------|-------------|
| `COMPETICIONES_SHEET_IDS_25_26` | Competitions workbook ids for 25-26, **`;`-separated** (a comma breaks `gcloud run deploy`) |
| `COMPETICIONES_SHEET_IDS_26_27` | Competitions workbook ids for 26-27, **`;`-separated** |
| `TF_BILLING_ACCOUNT` | Billing account id for the Terraform plan in `infra.yml` |
| `TF_ALERT_EMAIL` | The run alarm's address, so the weekly plan matches `alert_email` |

Other credentials (Biwenger login, Telegram bot tokens, JP token, Flask
`secret_key`/`admin_password`) live in Secret Manager — one secret per consumer:
`biwenger-credentials`, `biwenger-telegram`, `biwenger-web`, `chucknorris-secrets`, `be-water-secrets` — and are injected at runtime via `--update-secrets`, not as GitHub secrets.

GCP auth is keyless: the workflow exchanges its GitHub OIDC token for
short-lived `biwenger-tools-sa` credentials via Workload Identity Federation
(pool `github`, provider `github-oidc`, restricted to this repository). There
is no service-account key to rotate or leak.

## Service account permissions

Service account: `biwenger-tools-sa@biwenger-tools.iam.gserviceaccount.com`

### Project-level roles

| Role | Why |
|------|-----|
| `roles/viewer` | Read project metadata |
| `roles/artifactregistry.writer` | Push Docker images to Artifact Registry |
| `roles/run.developer` | Deploy and update Cloud Run services and jobs |

### Resource-level bindings

| Resource | Role | Why |
|----------|------|-----|
| repo `biwenger-docker` | `roles/artifactregistry.repoAdmin` | Cleanup job deletes old digests (writer cannot delete) |
| secrets `biwenger-telegram`, `chucknorris-secrets` | `roles/secretmanager.secretAccessor` | The deploy reads the bot tokens to register the Telegram webhooks |
| each `run-*@biwenger-tools.iam.gserviceaccount.com` (api, bot, web, scraper, chucknorris) | `roles/iam.serviceAccountUser` | Allow the deploy SA to act as each service's runtime SA (`actAs`, required by `gcloud run deploy --service-account`) |

### Cross-project grants on `be-water-app`

The same SA deploys Be Water to its own project:

| Scope | Role | Why |
|-------|------|-----|
| project `be-water-app` | `roles/run.admin` | Deploy the `be-water` service |
| project `be-water-app` | `roles/artifactregistry.writer` | Push the `web` image to `be-water-docker` |
| repo `be-water-docker` | `roles/artifactregistry.repoAdmin` | Cleanup job deletes old digests (writer cannot delete) |
| `run-be-water@be-water-app.iam.gserviceaccount.com` | `roles/iam.serviceAccountUser` | `actAs` for `gcloud run deploy` |

### Where these grants live

Every grant above is declared in [`infra/iam.tf`](../../infra/iam.tf),
[`infra/artifact_registry.tf`](../../infra/artifact_registry.tf) and
[`infra/secrets.tf`](../../infra/secrets.tf). Change them
there, in a PR, and apply locally — a grant added with `gcloud` shows up as
drift in the next plan and is reverted by the next apply.

### Verify current permissions

```bash
# Project-level roles
gcloud projects get-iam-policy biwenger-tools \
  --flatten="bindings[].members" \
  --filter="bindings.members:biwenger-tools-sa@biwenger-tools.iam.gserviceaccount.com" \
  --format="table(bindings.role)"

# SA-level binding on a runtime SA
gcloud iam service-accounts get-iam-policy run-biwenger-api@biwenger-tools.iam.gserviceaccount.com \
  --format="table(bindings.role, bindings.members)"
```

## `infra.yml` — terraform plan

Runs `terraform plan` for [`infra/`](../../infra/README.md) on every pull
request that touches it (the full plan lands in the job summary) and every
Monday against `master`, where any pending change fails the run: production
and the code have drifted. It never applies; the owner does, locally.

It authenticates as `terraform-plan@biwenger-tools.iam.gserviceaccount.com`,
which can read configuration and IAM in both projects, the budgets and the
state bucket, and change nothing. Its WIF pool is `github-plan`, separate from
the deploy pool on purpose: `biwenger-tools-sa` trusts every provider in
`github` that maps this repository, so a provider there admitting pull requests
would hand them the deploy identity. The `github-plan` provider admits only
this repository's `infra.yml`, on any ref; fork pull requests get no OIDC token.

Needs the repository secrets `TF_BILLING_ACCOUNT` and `TF_ALERT_EMAIL`, which
GitHub masks in the public logs. A run started by Dependabot gets no Actions
secrets, so the plan fails there: update the branch by hand
(`gh pr update-branch <PR>`) and it runs again with them, or store both once more
with `gh secret set <NAME> --app dependabot`. Not a required check.

## Branch protection on `master`

Configured via `gh api` (not visible in any repo file): required status checks
`Lint`, `Test`, `Interactive fiction` and `Wishlist` (from `ci.yml`; its `Penultima` job is not among them yet), `enforce_admins` enabled, force-pushes and
branch deletion blocked. A direct push to `master` is rejected by GitHub for
everyone, admins included — every change goes branch → PR → green checks → merge.

Emergency escape hatch (CI outage blocking an urgent merge): temporarily lift
admin enforcement, merge, then re-enable —

```bash
gh api -X DELETE repos/jorgelillo7/lillorepo/branches/master/protection/enforce_admins
# ...merge...
gh api -X POST repos/jorgelillo7/lillorepo/branches/master/protection/enforce_admins
```
