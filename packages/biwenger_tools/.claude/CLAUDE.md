# biwenger_tools — Claude Notes

Skills specific to this package. They assume the Lloros League: its reglamento,
its scoring, its seven managers. Nothing here is reusable in another package,
which is exactly why it does not live at the repo root.

Read `/CLAUDE.md` and `/.claude/CLAUDE.md` first — the repo-wide rules and the
generic skills apply here too. Directory-scoped skills win over a root skill of
the same name when the files you are working on live under this package.

## Skills

| Skill | When |
|---|---|
| [`draft`](skills/draft/SKILL.md) | Once a year, at the pre-season draft: build the 15-man squad from the frozen market CSV. |
| [`season-rollover`](skills/season-rollover/SKILL.md) | Once a year, when the season ends: roll the code over to the new season and open the PR. |

Both run **once a year and days apart**, so neither is in your muscle memory
when you need it. Read its `SKILL.md` in full before starting — that is the
point of them existing.

## Providers run on the lock

**Anything that calls a provider runs on the lock, never on the Mac's Python.**
The Mac's `python3` carries its own unpinned packages, not the lock's:
Oráculo has answered it 403, and the code silently falls back to JP alone, so a
ranking looks right and is not. Use a `bazel run` target (the draft skill's
scripts have one each), or a venv built from `requirements_lock.txt` on
Python 3.14 for one-off scripts. And read `oraculo_coverage` before blaming
the read: the blend is decided once per request, over every player JP
projects. Under `ORACULO_MIN_COVERAGE` (60 % of them with Oráculo points) it
is off by design for every table, in production too: always with
`ORACULO_POINTS=lists` (~40 listed players), and with `all` while a round is
in play (clubs still to play have no points for their next fixture).

## Two directories called `draft`, opposite powers

| Path | Reads | Writes |
|---|:-:|:-:|
| `packages/biwenger_tools/.claude/skills/draft/scripts/` | ✅ | 📄 local files only |
| `/packages/biwenger_tools/scripts/draft/` | ✅ | ✅ Firestore, the bucket, the group chat |

The skill's scripts only ever produce analysis for you to decide with — reports
and CSVs on your disk, never shared state. The package's scripts move the real
thing:

| Script | What it does |
|---|---|
| `open.py` | Greets the league, uploads the frozen CSV and starts the clock |
| `close.py` | Shuts the door and writes the season's history |
| `postdraft.py` | Compares everyone's draft and posts the verdict, one message per manager, to the group; `close.py` runs it |
| `reset.py` | Wipes the picks between a rehearsal and the real thing |
| `backfill_timings.py` | Rewrites the per-pick timings from Cloud Logging |

`close.py --write` also posts the verdict (`postdraft.py`) unless given
`--skip-report`; run `postdraft.py` on its own only to re-send it. It is here
rather than in the skill for the reason above — it posts to the group.

The one crossing is deliberate and one-way: `close.py` shells out to the skill's
`availability_report.py` for the history file, because Cloud Run cannot write to
this repo and nothing else would ever produce it.

Never reach for one when you mean the other.

## Where the rest lives

- **Behaviour** — `/openspec/specs/biwenger_tools/{capability}/spec.md`
- **The SLO** (the 07:15 digest within 5 minutes, and its budget) — `/openspec/specs/biwenger_tools/daily-digest/spec.md`
- **Runbook** — [`../OPERATIONS.md`](../OPERATIONS.md)
- **Web design system** — [`../web/DESIGN.md`](../web/DESIGN.md)
- **Shipped changes** — [`../release-notes.md`](../release-notes.md)
