# scripts/

The repo-wide scripts. Each one states its contract and its flags in its own
docstring or header; this is the index, so you know which one to open.
Package scripts live in their package's `scripts/` (each with its own index), and a
skill's scripts are documented by its `SKILL.md`.

`scripts/check_scripts_index.py`, run by `lint.sh`, fails when a script here is
not in this index or the index names one that is gone. Add the row in the same PR
as the script.

**Runs:** *CI* means a workflow or `lint.sh` runs it on every push; *hand* means a
person or a session runs it when the question comes up.

## Lint and CI guards

| Script | What it does | Runs |
|---|---|---|
| `lint.sh` | Ruff (format, lint, imports) and mypy at the lock's versions, then the stdlib guards below: what CI's Lint job runs | CI |
| `check_base_sync.py` | The three dependency layers (module requirements, the lock, the base image) still agree | CI |
| `check_image_imports.py` | Every `core.*` / `packages.*` import resolves inside a service's built image, after moving code or editing `package_srcs` | hand |
| `check_import_paths.py` | No code reaches other code by path instead of through Bazel | CI |
| `check_scripts_index.py` | Every `scripts/` folder has a README naming each of its scripts, and no row names a script that is gone | CI |
| `check_specs.py` | Every test a behaviour spec cites exists | CI |
| `check_test_srcs.py` | No `py_test` lists the code it tests among its own `srcs` | CI |
| `check_url_secrets.py` | No credential is written literally into a URL in a tracked file | CI |
| `check_workflow_shell.py` | No comment sits inside a backslash-continued shell command in a workflow | CI |

## Tests

| Script | What it does | Runs |
|---|---|---|
| `affected_tests.py` | Which test targets a change can break, asked of the build graph; CI runs only those | CI |
| `coverage_report.py` | A Bazel lcov coverage report as Markdown, for CI's job summary | CI |

## Merging and GCP

| Script | What it does | Runs |
|---|---|---|
| `merge_and_watch.sh` | The `merge-deploy` skill in one command: waits for the checks, refuses a head GitHub did not check, merges, watches `deploy.yml`, lists both projects' services, lints. Only with the owner's yes for that PR | hand |
| `check-gcp-costs.sh` | Cost and quota check for the whole billing account against the free tiers, closing with `gcp_usage.py` | hand |
| `gcp_usage.py` | What the account really used in a month (Cloud Run, outbound traffic, image storage) against the free tiers; `--month 2026-12` for a past one | hand |
| `clean-images-artifact.sh` | Deletes old Artifact Registry images to stay inside the free tier, keeping every tagged index and its children | CI |
| `security_sweep.py` | Sweeps repositories for leaked secrets, key files, advisories and risky GitHub or workflow settings (the `security-sweep` skill) | hand |

## Checking the webs in a browser

Playwright, installed once outside the lock (see `docs/operations.md`, "Checking the
web pages in a browser", for each one's exit rule).

| Script | What it does | Runs |
|---|---|---|
| `web_console_sweep.py` | Every public page of the live sites, light and dark, for console errors | hand |
| `web_fit_check.py` | Whether a page's header fits every phone width from 320 to 430 px, and a bottom tab bar stays on screen | hand |
| `web_shots.py` | Screenshots of a local site, or `--check` at 320–1440 px in both schemes | hand |
| `web_visual_diff.py` | Pixel-compares the same pages on two servers, before and after a CSS change | hand |
| `biwenger_web_fixture.py` | Serves the Biwenger web on invented data, for the shots and checks | hand |
| `biwenger_web_shots.py` | Screenshots, or a layout and console check, of every Biwenger web page on that fixture | hand |
| `be_water_web_fixture.py` | Serves the Be Water web on invented data | hand |
| `biwenger_images.py` | Draws every image the Biwenger bot sends from live data, read-only, and fails on a table below 8.5 pt or a spilling cell | hand |

## Images

| Script | What it does | Runs |
|---|---|---|
| `generate_web_icons.py` | The webs' and bots' icons, cut from the Gemini masters in `web_icons/` | hand |
| `site_share_images.py` | jorgelillo7.github.io's share card, favicon and touch icon from its own home; `--play` adds the Play developer icon and header | hand |

## This Mac and the vendored skills

| Script | What it does | Runs |
|---|---|---|
| `install-system.sh` | Installs `system/` (skills, rules, agent roles) into `~/.claude/` | hand |
| `install-blender.sh` | Installs a pinned Blender from blender.org for headless 3D work | hand |
| `sync-google-skills.sh` | Pulls the chosen skills from `google/skills` into `.claude/skills/`, asking before each overwrite | hand |
| `sync-web-guidance.sh` | Pulls Chrome's `modern-web-guidance` skill into `system/skills/` | hand |
| `sync-anthropic-skills.sh` | Pulls `frontend-design` and `webapp-testing` from `anthropics/skills` into `system/skills/` | hand |
