# docs/ — index

One entry per document. Runbooks first, then setup, then deep dives.

## Operations & infrastructure

| Doc | What's in it |
|---|---|
| [`operations.md`](operations.md) | Repo-wide runbook + index: prerequisites, dependency workflow, secrets, linter, GCP cleanup. Per-package commands (run, test, deploy) live in `packages/*/OPERATIONS.md`; season rollover + Firestore maintenance in `packages/biwenger_tools/OPERATIONS.md` |
| [`gcp.md`](gcp.md) | GCP services in use and the *rationale* behind every cost decision; cross-project deploy grants (see also [`INFRA.md`](../INFRA.md) at the repo root for the at-a-glance inventory) |
| [`firestore.md`](firestore.md) | Firestore data model: collections, doc shapes, indexes, TTLs |

## Setup

| Doc | What's in it |
|---|---|
| [`setup/mac-setup.md`](setup/mac-setup.md) | Dev machine bootstrap (bazelisk, gcloud, Python) |
| [`setup/long-running-sessions.md`](setup/long-running-sessions.md) | Keeping a Claude Code session alive through a dropped connection, a closed window and the Mac sleeping |
| [`setup/Brewfile`](setup/Brewfile) | The Homebrew packages the dev machine needs |
| [`setup/linter.md`](setup/linter.md) | Ruff (format, lint, import order), mypy, and editor wiring |
| [`setup/ai/claude-code-setup.md`](setup/ai/claude-code-setup.md) | Claude Code config for this repo (skills, hooks, memory) |
| [`setup/ai/mcp-setup.md`](setup/ai/mcp-setup.md) | MCP servers |
| [`setup/ai/rtk-setup.md`](setup/ai/rtk-setup.md) | rtk token-optimizing CLI proxy |
| [`setup/ai/google-skills.md`](setup/ai/google-skills.md) | Google Cloud skills sync (`scripts/sync-google-skills.sh`) |
| [`setup/ai/pi-setup.md`](setup/ai/pi-setup.md) | Pi, the minimal multi-provider terminal coding harness: install and config |

## Technical deep dives

| Doc | What's in it |
|---|---|
| [`technical/backend/python-conventions.md`](technical/backend/python-conventions.md) | This repo's own Python rules, `LP-1` … `LP-24`: dependencies, layers, errors, tests — each with its motive and how it is checked |
| [`technical/backend/telegram.md`](technical/backend/telegram.md) | The Telegram Bot API behaviours the bots rely on: privacy mode and admins, a group's id changing on its upgrade to supergroup, command scopes, buttons, messages only one person sees, rich messages |
| [`technical/backend/second-projection-source.md`](technical/backend/second-projection-source.md) | Adding a second projection provider beside Jornada Perfecta: why, the division of labour, and the shadow-mode sequencing |
| [`technical/backend/container-strategy.md`](technical/backend/container-strategy.md) | How service images are built, the two dependency universes, and why not distroless |
| [`technical/reverse-engineering/frida-android-intercept.md`](technical/reverse-engineering/frida-android-intercept.md) | How the JP token was captured (Frida + Android JS bundle); scripts alongside |
| [`technical/backend/measurements.md`](technical/backend/measurements.md) | The open questions `biwenger_tools` answers with data: what each asks and what has been learnt |
| [`technical/backend/outside-research.md`](technical/backend/outside-research.md) | What outside fantasy tools, papers and sites offer `biwenger_tools`, and what was taken up |
| [`technical/backend/projection-ledger.md`](technical/backend/projection-ledger.md) | How to read the projection ledger that compares the Oráculo blend with Jornada Perfecta alone |
| [`technical/backend/biwenger-official-rules.md`](technical/backend/biwenger-official-rules.md) | Biwenger's rules as the app's own `REGLAS` screen states them |
| [`technical/backend/captures/README.md`](technical/backend/captures/README.md) | Raw API-discovery exports kept beside the investigation that produced them |
| [`technical/web-guidance.md`](technical/web-guidance.md) | The standard every web interface follows (Chrome's Modern Web Guidance, vendored as a skill) and the last review of each site with what is still open |
| [`technical/migration/retrofit-patterns.md`](technical/migration/retrofit-patterns.md) | Legacy-modernisation patterns (Strangler Fig, Branch by Abstraction…) |
| [`technical/ai/claude-code-roadmap.md`](technical/ai/claude-code-roadmap.md) | Claude Code adoption roadmap for this repo |
| [`technical/ai/claude-code-director-workflow.md`](technical/ai/claude-code-director-workflow.md) | Director-mode workflow notes |
| [`technical/ai/ralph-wiggum-methodology.md`](technical/ai/ralph-wiggum-methodology.md) | Autonomous-loop methodology notes |
| [`technical/ai/aqua-widget.md`](technical/ai/aqua-widget.md) | Aqua, a hydration widget for the Claude app on iPhone: the prompt that builds it and what the result can and cannot do |
| [`technical/ai/hay-jaleo-widget.md`](technical/ai/hay-jaleo-widget.md) | ¿Hay jaleo?, the stadium widget of the Android app for the Claude app on iPhone: the prompt, with its feed, rules and colours |

## External APIs

| Doc | What's in it |
|---|---|
| [`external/biwenger-api.yaml`](external/biwenger-api.yaml) | Reverse-engineered Biwenger API (OpenAPI) |
| [`external/README.md`](external/README.md) | Index of the external API specs: terms of use, how they are verified |
| [`external/jornada-perfecta-api.yaml`](external/jornada-perfecta-api.yaml) | Jornada Perfecta API and website routes (OpenAPI) |
| [`external/analitica-fantasy-api.yaml`](external/analitica-fantasy-api.yaml) | Analítica Fantasy (Oráculo) API (OpenAPI) |
| [`external/jp-api.md`](external/jp-api.md) | Jornada Perfecta private API notes: the request recipe |

## Elsewhere in the repo

- [`README.md`](../README.md) — project overview and architecture
- [`STATUS.md`](../STATUS.md) — living maturity report
- [`INFRA.md`](../INFRA.md) — GCP inventory at a glance
- [`PENDING.md`](../PENDING.md) — long-running follow-ups, one line each
- [`technical/parked-work.md`](technical/parked-work.md) — why parked items are parked, and their triggers
- `packages/*/release-notes.md` — per-package history
- [`docs/project_pitch.md`](project_pitch.md) — the original pitch
