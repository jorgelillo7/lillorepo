# 🛠️ Operations — lillorepo

Repo-wide runbook: the workflows that are the **same across every package**
(prerequisites, dependency management, secrets, linting, GCP cost/cleanup).

Per-package commands (run, test, Docker, deploy per module) live next to the
code they operate:

| Package | Runbook |
|---|---|
| `biwenger_tools` (web · scraper · api · bot) | [`packages/biwenger_tools/OPERATIONS.md`](../packages/biwenger_tools/OPERATIONS.md) |
| `be_water` (public waters catalog) | [`packages/be_water/OPERATIONS.md`](../packages/be_water/OPERATIONS.md) |
| `chucknorris_bot` | [`packages/chucknorris_bot/OPERATIONS.md`](../packages/chucknorris_bot/OPERATIONS.md) |
| `interactive_fiction` (Node, outside Bazel) | [`packages/interactive_fiction/OPERATIONS.md`](../packages/interactive_fiction/OPERATIONS.md) |
| `wishlist` (Node, outside Bazel) | [`packages/wishlist/OPERATIONS.md`](../packages/wishlist/OPERATIONS.md) |
| `penultima` (Node, outside Bazel) | [`packages/penultima/OPERATIONS.md`](../packages/penultima/OPERATIONS.md) |

Every script is indexed beside it: [`scripts/README.md`](../scripts/README.md) for the
repo-wide ones, and each package's `scripts/README.md` for its own (`lint.sh` fails when
a script is missing from its index). This runbook explains how to use the ones that
need more than a line.

Season rollover and Firestore maintenance scripts (biwenger-specific) live in
the `biwenger_tools` runbook above. For the Firestore data model itself, see
[`firestore.md`](firestore.md).

📜 Index

- [📋 Prerequisites](#-prerequisites)
- [🧪 Core (shared library) tests](#-core-shared-library-tests)
- [📊 Test coverage](#-test-coverage)
- [📦 How to Add or Update Python Dependencies](#-how-to-add-or-update-python-dependencies)
- [🔐 Secrets Management](#-secrets-management)
- [💅 Linter and Auto-formatter](#-linter-and-auto-formatter)
- [🎯 Which tests CI runs](#-which-tests-ci-runs)
- [🔍 Security sweep](#-security-sweep)
- [🧹 GCP Cleanup and Cost Control](#-gcp-cleanup-and-cost-control)
- [🌐 Checking the web pages in a browser](#-checking-the-web-pages-in-a-browser)
- [⚠️ Important Notes](#️-important-notes)

---

## 📋 Prerequisites

Before you start, make sure you have the following installed:

  * **Python 3.12+** on the host, only for the stdlib scripts under `scripts/`
    (Bazel brings its own 3.14 for everything else)
  * **Visual Studio Code** with the [Bazel (The Bazel Team)](https://marketplace.visualstudio.com/items?itemName=BazelBuild.vscode-bazel) extension.
  * **Command-line tools:**
    ```bash
      brew install bazelisk
      brew install buildifier
    ```
  * **Google Cloud deployment:**
  ```bash
    gcloud auth login
    gcloud config set project biwenger-tools   # be_water deploys to project be-water-app
    gcloud auth configure-docker europe-southwest1-docker.pkg.dev
  ```

Full machine setup lives in [`setup/mac-setup.md`](setup/mac-setup.md). If you
run long Claude Code sessions, [`setup/long-running-sessions.md`](setup/long-running-sessions.md)
covers keeping them alive across a dropped connection or an idle Mac.

**Important note:** Bazel manages all Python dependencies hermetically — no venv is needed to run, test, or build. A venv is only required for `pip-tools` (used to regenerate the lock file) and for IDE integration (linting, autocomplete).

  ```bash
    # Only needed for dependency management and IDE support
    python3.14 -m venv venv      # the same minor as MODULE.bazel and the image
    source venv/bin/activate
    pip install "pip-tools==7.6.1"
  ```

  7.6.1, not older: 7.5.3 crashes on the pip that Python 3.14 ships
  (`make_requirement_preparer() … allow_editables`) — and exits after writing
  nothing, so a run that hides its output looks like a lock reproduced
  unchanged.

## 🧪 Core (shared library) tests

`core` is shared by every package (Firestore, GCP, Telegram, Gemini, HTTP
retry, serving, web helpers, utils). Run its suite with:

```bash
  bazel test //core:core_tests --test_output=streamed --test_arg=-v
  bazel test //core:core_tests --test_output=streamed --test_arg=-v --cache_test_results=no
```

## 📊 Test coverage

Line coverage is collected via the `coverage` tool bundled with rules_python
(enabled by `configure_coverage_tool` in `MODULE.bazel`; it never ships in the
runtime image). Run it across every target and produce a combined LCOV report:

```bash
  bazel coverage //... --combined_report=lcov --test_output=errors
```

The combined report lands at `$(bazel info output_path)/_coverage/_coverage_report.dat`
(standard LCOV: `SF:` per file, `DA:` per line). Summarise it the way CI does:

```bash
  python3 scripts/coverage_report.py "$(bazel info output_path)/_coverage/_coverage_report.dat"
```

**CI runs this on every pull request**: the `Test` job runs the affected suites
with `bazel coverage` instead of `bazel test` (same tests, instrumented) and
writes the summary to the job's summary page — total and per-area line
coverage, plus the source files no test imports. Report-only: no threshold
fails a PR. On a PR only the affected suites run, so the numbers cover those.

Two limits to read it with:

- **A file no test imports is absent, not at 0 %.** The percentage is over the
  files tests load; the summary lists the rest (22 today, all one-off
  operational scripts) so it cannot overstate.
- **The code under test must be a library.** Bazel does not instrument a
  `py_test`'s own `srcs`, so code listed there vanishes from the report;
  `check_test_srcs.py` (Lint) refuses it. Tests under `.claude/` cannot import
  their scripts as a package (`.claude` is not a valid name), so they put the
  **runfiles** copy on `sys.path` (`TEST_SRCDIR`), never the source tree —
  coverage records the source tree by absolute path, and Bazel drops it.
Coverage is a weak signal on its own — pair it with the behaviour specs in
`openspec/specs/` (what must be true) rather than chasing the percentage.

### Mutation testing (ad-hoc)

Coverage says a line *ran*; mutation testing says a bug in it would be *caught*.
It is run ad-hoc on pure-logic modules (not in CI — it is slow), in a throwaway
venv since it needs a plain pytest environment:

```bash
  python3 -m venv /tmp/mutenv
  # Same pins the tests and the image use (python-conventions LP-5).
  /tmp/mutenv/bin/pip install -r requirements_lock.txt 'mutmut<3'

  # from the repo root, mutate one module, run only its test file
  PYTHONPATH=. /tmp/mutenv/bin/mutmut run \
    --paths-to-mutate packages/biwenger_tools/api/logic/auto_bid.py \
    --runner "/tmp/mutenv/bin/python -m pytest \
      packages/biwenger_tools/api/tests/test_auto_bid.py -x -q -p no:cacheprovider"

  /tmp/mutenv/bin/mutmut results   # list survivors; `mutmut show <id>` to inspect
```

Triage survivors: most are equivalent mutants (log strings, internal dict keys)
— **do not** chase those. Kill the ones that reveal an untested behavioural
boundary. Auto-bid's pilot sits at ~70% (the surviving 30% are cosmetic).

## 📦 How to Add or Update Python Dependencies

The rules are `LP-1` … `LP-6` in
[`technical/backend/python-conventions.md`](technical/backend/python-conventions.md#dependencies);
the procedure is the **`add-python-dep` skill**, which walks every layer. This
section is the map, plus the two commands you need when running a step by hand.

| # | Layer | Updated by |
|---|---|---|
| 1 | `[module]/requirements.txt` | You: the unpinned name, **above** the `# dev-only` marker in `core/requirements.txt` for a runtime library, below it for a dev tool |
| 2 | `requirements.in` | Concatenation, below. Never by hand |
| 3 | `requirements_lock.txt` | `pip-compile`, below. Never by hand |
| 4 | The consuming `BUILD.bazel` | `@pypi//<name>`, hyphens become underscores, on the most specific target (table below) |
| 5 | `docker/Dockerfile.base`, then the `python-base` image and its digest in `MODULE.bazel` | The exact pin from the lock, alphabetical; then rebuild, push and update the digest (the skill has the commands) |

`scripts/check_base_sync.py` checks every layer against the others in `Lint`
except the image rebuild itself, so a step skipped by hand fails the pull
request instead of shipping an `ImportError`. A dependency change goes in a pull request of its own (LP-4).

### Regenerate the central `requirements.in`

From the repo root:

```bash
{
  for req_file in core/requirements.txt \
    packages/biwenger_tools/scraper_job/requirements.txt \
    packages/biwenger_tools/api/requirements.txt \
    packages/biwenger_tools/bot/requirements.txt \
    packages/biwenger_tools/web/requirements.txt \
    packages/chucknorris_bot/bot/requirements.txt \
    packages/be_water/web/requirements.txt; do
    echo; echo "# From: $req_file"; cat "$req_file"
  done
} > requirements.in
```

### Regenerate the lock file

Run it on **Python 3.14**, the interpreter the lock targets (its header says
which). Markers resolve per interpreter: on 3.14 `icalendar` drops
`typing-extensions`, so compiling on another minor silently changes the lock.

```bash
CUSTOM_COMPILE_COMMAND="pip-compile --output-file=requirements_lock.txt requirements.in" \
  venv/bin/pip-compile requirements.in -o requirements_lock.txt
```

`CUSTOM_COMPILE_COMMAND` fixes the command line written into the header:
7.6.x otherwise records a spurious `--no-index` there on every run. With it, a
regeneration of an unchanged `requirements.in` reproduces the committed lock
byte for byte. Never silence its output (`-q` is fine, `2>/dev/null` is not):
a failed run leaves the old lock in place.

To bump one package without moving the rest, add `--upgrade-package <name>`;
a full `--upgrade` belongs in its own pull request (LP-4).

### Which `core` target declares it

`core/BUILD.bazel` exposes one target per module, so a library reaches only the
packages that link that slice:

| Target | When to add here |
|---|---|
| `//core:firestore` · `:gcp` · `:gemini` · `:http` · `:serving` · `:telegram` · `:web` | Library used by the matching `core/sdk/`, `core/serving/` or `core/web/` module |
| `//packages/biwenger_tools:biwenger_sdk` · `:jp_sdk` · `:oraculo_sdk` · `:domain` | Library used by Biwenger's own clients and models (`packages/biwenger_tools/sdk/`, `domain/`); list the files in `package_srcs` too |
| `//core:_init` (private) | Library used by `utils.py` or `constants.py` — **every** slice deps on it, so a dependency added here reaches every package |
| `//core` (umbrella) | Never add here: it holds no sources, only the other targets |

Then `bazel build //...` and `bash scripts/lint.sh` to confirm.

## 🔐 Secrets Management

  * **Local development:** Use `.env` files at the root of each module.
  * **Production:** Use **Google Secret Manager**.

### One secret per consumer

Credentials live in **regional JSON secrets**, split by who reads them:
`biwenger-credentials`, `biwenger-telegram`, `biwenger-web`,
`chucknorris-secrets`, `be-water-secrets`. Services mount them under the env
var names their config already reads (`BIWENGER_CREDENTIALS_JSON`,
`TELEGRAM_BOT_CONFIG_JSON`, …). Which secret holds which keys, and why, in
[`gcp.md`](gcp.md#secrets).

```bash
# Create (regional: one billable version, see gcp.md)
# write the JSON to /tmp/cfg.json first, e.g. {"bot_token": "…"}
gcloud secrets create <package>-secrets --project=<project> \
  --data-file=/tmp/cfg.json \
  --replication-policy=user-managed --locations=europe-southwest1
rm /tmp/cfg.json
```

**Never pipe a secret's value through a filtered shell.** A hook that
shortens long command output (such as `rtk`) truncates the value silently,
and the service reads a broken JSON. Move values through a file
(`--out-file`, `--data-file`), and compare sizes before switching a service
over.

### Updating a secret

Rotating is two commands, not one. **Destroy the version you replaced** —
Secret Manager bills a version while it is Enabled *or* Disabled, and the free
tier is 6 active versions across the whole billing account, not per project.
Disabling does not free the slot; only destroying does.

```bash
# 1. add the new value (becomes `latest`, which is what every deploy binds)
gcloud secrets versions access latest --secret=<secret-name> \
  --project=<project> --out-file=/tmp/cfg.json
# edit /tmp/cfg.json
gcloud secrets versions add <secret-name> --project=<project> --data-file=/tmp/cfg.json
rm /tmp/cfg.json

# 2. redeploy so running instances pick it up, verify it works, then:
gcloud secrets versions destroy <old-version> --secret=<secret-name> --project=<project>
```

`scripts/check-gcp-costs.sh` prints the account-wide total and flags 🚨 when it
goes over. It only reports — nothing prunes versions automatically, so step 2
is on you. The Telegram config secret once accumulated three versions this
way before anyone noticed.

#### A bot's Telegram token

A token changed in BotFather stops the old one at once, so the bot is deaf until the
last step here. One bot at a time: with the free versions nearly all taken, the second
one waits until the first one's old version is destroyed.

| Bot | Secret (project `biwenger-tools`) | Deploy inputs to leave on | Local `.env` that hold it |
|---|---|---|---|
| Biwenger | `biwenger-telegram` | `deploy_api`, `deploy_bot`, `deploy_scraper` | `packages/biwenger_tools/` `api`, `bot`, `scraper_job` |
| Chuck Norris | `chucknorris-secrets` | `deploy_chucknorris_bot` | `packages/chucknorris_bot/bot` |

1. BotFather, `/revoke`, choose the bot: it answers with the new token.
2. [Add the version](#updating-a-secret), changing only `bot_token` in the JSON.
3. `gh workflow run deploy.yml` with every other input set to `false`
   (`-f deploy_web=false …`). The new revisions read the new version, and the bot's job
   registers its commands and webhook with the new token.
4. Write to the bot: `/start` to Chuck, the menu to the Biwenger one. It answers.
5. Destroy the old version, and put the new token in the local `.env` files.

`be_water`'s and `penultima`'s notices go through bots of their own.

## 💅 Linter and Auto-formatter

`scripts/lint.sh` — Ruff (formatter, linter and import sorter), mypy and the
repo's stdlib guards (`check_base_sync`, `check_specs` and
`check_import_paths` below; the others in
[`.github/workflows/README.md`](../.github/workflows/README.md)) — runs as the
required **`Lint`** check on
every pull request (`.github/workflows/ci.yml`) and again on every push to
`master`, where the `lint` job in `.github/workflows/deploy.yml` blocks `test`
and the deploy.

Editor and CLI usage, pinned versions, and how to upgrade live in
[`setup/linter.md`](setup/linter.md).

Quick local invocation (same hermetic Python 3.14 toolchain as CI — no
version drift, no pip install needed):

```bash
bash scripts/lint.sh         # check
bash scripts/lint.sh --fix   # sort imports, autofix, format in place
```

Under the hood: `bazel run //tools/lint:ruff -- check|format ...`, configured
by `ruff.toml`. The first invocation is slow (Bazel resolves the target);
subsequent calls are cached.

`scripts/lint.sh` also runs **`scripts/check_base_sync.py`**, which is not a
linter but guards the same class of mistake. Bazel resolves
`requirements_lock.txt` for tests while production runs whatever
`docker/Dockerfile.base` pip-installs; drift between them ships as green tests
and an `ImportError` at cold start. It checks that every module's
`requirements.txt` reaches `requirements.in`, that every runtime package in the
lock is installed in the image, and that the versions match. Runtime versus dev
is read from pip-compile's own `# via` annotations and the `# dev-only` marker
in `core/requirements.txt` — never from a list in the script, which would rot
exactly like the thing it guards.

`scripts/lint.sh` also runs **`scripts/check_specs.py`**, which keeps
`openspec/` honest. Each scenario names the test that verifies it, and nothing
checked that wiring — a spec naming a renamed test claims coverage that is not
there. A broken reference **fails**; a scenario with no test only **warns**,
because whether one is worth writing is a judgement and a gate would invite a
test written to satisfy the gate.

It also runs **`scripts/check_import_paths.py`** (python-conventions LP-9):
an `imports` entry that climbs out of its package, or deployed code mutating
`sys.path`, is an edge the Bazel graph cannot see, so the test selector below
would not re-test that consumer. Scripts and tests are exempt; they bootstrap
`sys.path` to run from the repo root. `check_base_sync.py` also enforces LP-2:
every `@pypi//x` a BUILD file consumes is declared in a module
`requirements.txt`.

## 🎯 Which tests CI runs

Pull requests run only the suites a change can break;
`.github/workflows/deploy.yml` still runs `//...` on `master`, so the branch
that deploys always verifies everything.

The selection comes from the build graph, not from a list:

```bash
python3 scripts/affected_tests.py origin/master   # prints the targets CI would run
```

It maps each changed file to its Bazel label and asks
`rdeps` which tests reach it. So a change under `packages/be_water/` runs
be_water's suite alone, a change under `core/` runs every suite that links the changed slice, and a
documentation change runs none.

Two things it cannot see, both falling back to `//...`:

  * **Build files** — `.bzl`, `BUILD.bazel`, `MODULE.bazel` and the lock are
    not targets, so `rdeps` would report a change to the macro every service
    loads as affecting nothing.
  * **CI itself** — editing the workflow or the selector re-runs everything,
    or the decision goes unverified.

## 🔍 Security sweep

`scripts/security_sweep.py` reads one or more repositories and reports what
an attacker would look for first. It calls the network (OSV, `npm audit`,
`gh api`), so CI does not run it; run it by hand before a release or after a
dependency wave, and read it with the `security-sweep` skill.

```bash
python3 scripts/security_sweep.py                      # this repo
python3 scripts/security_sweep.py ../lillo-android-apps ../jorgelillo7.github.io
python3 scripts/security_sweep.py ../household \
  --exclude inbox --exclude planned.toml --exclude report.html --exclude deploy/public
python3 scripts/security_sweep.py --offline            # git-only steps
python3 scripts/security_sweep.py --json > sweep.json  # for a script
```

Five steps per repository:

* **secrets** — the working tree and every commit (`git log --all -p`) for
  credential shapes (private keys, Google, GitHub, Slack, Telegram and AWS
  keys, bearer tokens, JWTs, service-account JSON, literal keystore
  passwords, credentials in URLs), and every key, keystore or env file name
  ever committed. Values are masked to four characters plus a fingerprint.
* **ignored** — key files git ignores but the working tree holds (path only).
* **deps** — Python pins and the Gradle catalog through OSV, `npm audit
  --package-lock-only` beside each `package-lock.json`.
* **github** — branch protection or rulesets, secret scanning and push
  protection, open Dependabot alerts, the default Actions token, environments
  without a deployment-branch policy. Read only: every call is a GET.
* **workflows** — `pull_request_target`, actions not pinned to a SHA,
  `${{ github.event.* }}` or `github.head_ref` inside `run:`, write
  permissions on pull-request workflows.

`--exclude` keeps a path out of every step, diff text included: the private
files of a repo are never read. Known false positives go in
`.security-sweep-allowlist` at the repo root, one fingerprint or
`path:<glob>` per line with a `#` comment saying why. Exit status is 1 on a
secret or a critical advisory that is not allowlisted.

## 🧹 GCP Cleanup and Cost Control

### Artifact Registry

  * **Create the Docker repository (first time only):**

    ```bash
    gcloud artifacts repositories create biwenger-docker \
        --repository-format=docker \
        --location=europe-southwest1 \
        --description="Docker images for Biwenger Tools"
    ```

  * **List images in the repository:**

    ```bash
    gcloud artifacts docker images list europe-southwest1-docker.pkg.dev/biwenger-tools/biwenger-docker
    ```

  * **Clean up old images (script):**

    ```bash
    DRY_RUN=1 bash scripts/clean-images-artifact.sh   # preview
    bash scripts/clean-images-artifact.sh
    ```

    > Keeps the newest digest of each service image and deletes the rest. For
    > the `python-base` image index it keeps the tagged manifest and its
    > per-arch children, and deletes only untagged digests older than
    > `UNTAGGED_MIN_AGE_HOURS` (24 h by default). `DRY_RUN=1` shows what it
    > would delete. Covers both registries: `biwenger-docker` (biwenger-tools)
    > and `be-water-docker` (be-water-app).

  * **Review costs (script):**

    ```bash
    bash scripts/check-gcp-costs.sh
    ```

    > Audits **both projects** (`biwenger-tools` + `be-water-app`) against the
    > GCP *Free Tier*, plus the billing-account-wide Secret Manager version
    > count. Pass `--project=X` to audit a single project.

  * **Clean local Docker images:**

    ```bash
    docker image prune -f
    ```

## 🌐 Checking the web pages in a browser

Four Playwright scripts, an image-import check and a check of the bot's images, for what tests cannot see (the `webapp-testing`
skill's approach). Playwright stays outside the lock: install it once with
`pip3 install playwright pillow && python3 -m playwright install chromium`.

| Script | Answers | Exits 1 when |
|---|---|---|
| `scripts/web_console_sweep.py [--site …]` | What the browser complains about on every public page, light and dark | a console error or an uncaught error |
| `scripts/web_fit_check.py URL [--dark]` | Whether a header fits phones from 320 to 430 px with 16 px to spare, and a bottom tab bar stays inside the screen | a header control reaches the edge, a tab-bar item leaves the screen or the page scrolls sideways |
| `scripts/web_shots.py BASE OUT name=/path… [--check] [--auth USER:PASSWORD]` | Screenshots of a local site, or `--check`: every page at 320–1440 px in both schemes; `--auth` for Basic-auth pages (Wishlist `/admin`) | `--check`: a sideways scroll or a console error |
| `scripts/check_image_imports.py packages/<pkg>/<module>…` | Whether every `core.*`/`packages.*` import resolves inside the module's built image (after moving code or editing `package_srcs`) | an import the image cannot resolve |
| `scripts/biwenger_web_shots.py OUT_DIR [--check]` | Screenshots, or a layout and console check, of every Biwenger web page on invented data (start `scripts/biwenger_web_fixture.py` first) | `--check`: a sideways scroll, an app-bar control outside the screen or a console error |
| `scripts/biwenger_images.py OUT_DIR` | Whether every image the Biwenger bot sends reads: all squads, the market, `/top` and `/saldos` drawn from live data, read-only, nothing sent; runs on the lock (its docstring) | a table below 8.5 pt or a cell whose text spills |
| `scripts/web_visual_diff.py BEFORE AFTER PATH…` | Whether a CSS change moved any pixel, before vs after, per width | any page differs (lazy photos differ too: read the box) |

## ⚠️ Important Notes

  * **No service-account keys.** Everything authenticates with ADC or
    Workload Identity — the web included, which reads Google Sheets as the
    Cloud Run service account (see `docs/gcp.md`).
  * If a deployment fails, check the **Cloud Run logs in the GCP console** and the `deploy.yml` run in GitHub Actions.
  * Local runs read a gitignored `.env` in each module; the repo ships no
    template, so each package's runbook lists the keys it needs.
