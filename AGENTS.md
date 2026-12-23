# AGENTS.md

Entry point for AI coding agents (Codex, Cursor, etc.) working in this repo.

Read these in order:

1. **`README.md`** — what the repo is, architecture diagram, packages table.
2. **`CLAUDE.md`** — project charter: conventions, dependency rules, branch/PR workflow, pending follow-ups pointer.
3. **`STATUS.md`** — current maturity report, capability inventory, accepted gaps.
4. **`PENDING.md`** — open follow-ups grouped by package.
5. **`packages/<pkg>/README.md`** — per-package entry point, gotchas, local dev notes.

Operational reference: **`docs/operations.md`** (repo-wide workflows) plus a
per-package **`packages/*/OPERATIONS.md`** for that package's build/test/deploy
commands.

Skills + hooks for Claude Code live under `.claude/`.

---

## Subagent roles (`system/agents/`)

Six roles, each a file with its own model and tool set. They are shared by
every repo the owner works in, so they live in [`system/agents/`](system/agents/)
and `scripts/install-system.sh` installs them into `~/.claude/agents/`. The
orchestrating session stays whoever you are talking to; none of these can be
that.

| Role | Model | Use it for | Returns |
|---|---|---|---|
| `dev` | sonnet | A change already decided — migrating call sites, repetitive tests, propagating a pattern | The diff, plus the commands it ran |
| `qa` | sonnet | Running suites, reproducing a bug, sweeping edge cases | Evidence: commands and their real output |
| `reviewer` | opus | Cold-eyed review of a branch, against the repo's traps | Findings with the input that breaks them |
| `security` | opus | Cold-eyed review of a diff for untrusted input used unchecked, credentials reaching services that do not need them, tests that bless the unsafe path | Findings with the input that breaks them, plus what it traced and found bounded |
| `spec` | opus | Writing or checking `openspec/` | Spec deltas and the spec check's output |
| `designer` | opus | Art a game or app lacks: 3D models and clips in Blender by script (`scripts/install-blender.sh` installs it) from CC0 libraries, 2D illustrations with Gemini's image models | The files, the scripts and prompts that make them, sources and licences, previews |

Each role starts by reading the repo's `CLAUDE.md` and its `AGENTS.md`, so what
is specific to a repo goes in that repo's `AGENTS.md` (the section below is
this one's), never in a repo-level copy of the role: Claude Code resolves a
name clash between `.claude/agents/` and `~/.claude/agents/` by taking the
project file whole, so a repo-level `reviewer.md` would silently replace the
shared one instead of adding to it.

**Claude Code's own agents come first when they fit**: `Explore` for a broad
read-only search, a `fork` for a side task that needs the whole conversation
(it inherits the context instead of starting cold), `general-purpose` for
anything else. The roles above exist for what those cannot give: the owner's
rules, a cheaper model for mechanical work, and cold eyes.

### Role notes for this repo

What each role needs to know about lillorepo in particular.

**Every role.** The commands:

```bash
bash scripts/lint.sh                      # ruff, mypy, dep-layer sync, spec check, guards
bazel test --build_tests_only //...       # every suite (bazel query 'tests(//...)')
bazel test //packages/biwenger_tools/api:api_tests --test_output=errors
python3 scripts/affected_tests.py origin/master   # what CI would run for this branch
python3 scripts/check_specs.py            # specs against the tests they name
```

Add `--cache_test_results=no` when a test must really run rather than be
served from cache. `pip3`, never `pip`, on this machine.

**`dev`.** Read `docs/technical/backend/python-conventions.md` before touching
Python. Write the test first for anything in `logic/` or `core/` (LP-18). Three
times in one week a green test was pinning a defect — a formation list two
entries short, a status the provider never sends, an XI wrongly called
illegal — each written alongside the code it tested.

**`qa`.** Do not touch production: no `gcloud run deploy`, no writes to
Firestore, no Telegram sends, no `--write` flags.

- **Edge cases go in as real tests before the QA.** The role cannot write a
  throwaway test, and twice it reviewed by reading instead of running. Add the
  cases to the suite, then ask it to run and judge them.
- **A Firestore write with `merge` is checked against the real client,
  offline.** Run `google.cloud.firestore_v1._helpers.pbs_for_set_with_merge`
  from the Bazel lock's site-packages on the exact data and merge argument, and
  read the update mask. A fake that merges in Python proved nothing: an empty
  map under `merge=True` replaced the whole map and wiped the morning's market
  record, and only the real mask showed it.
- **Brief it with the commit and the criteria**, and ask for the verdict on
  that commit. A fix, or a merge of `master` into the branch, is a new commit:
  ask again.

**`reviewer`.** The traps that have shipped here:

- Biwenger facts held as constants and never measured against the API —
  formations, statuses, league limits, price bands.
- `/comparar` shipped with a route, a menu entry, a help line and no dispatch
  branch: trace every bot command from the keyboard to the handler.
- The lineup and auto-bid paths run unattended (the 07:15 digest and the quarter-hour kick-off tick, 07:00–23:45); anything that writes
  there needs a switch or a dry run.
- A behaviour change without its `openspec/` delta; run `check_specs.py`.

**`security`.** Public surfaces: the Cloud Run services (`api`, `bot` webhook,
`web`, the `chucknorris_bot` webhook, `be_water/web`), the three Cloudflare Workers (`interactive_fiction`, `wishlist`, `penultima`). Secrets live in Secret Manager, split by the service that reads them (`infra/secrets.tf`); CI authenticates through Workload Identity Federation. A PR from a
fork must never reach a job that holds either.

**`spec`.** Specs live in `openspec/specs/{package}/{capability}/spec.md`;
`scripts/check_specs.py` fails on a named test that does not exist.

### What this buys, and what it does not

Three things are real:

- **Model split.** Mechanical work does not need the expensive model, and
  saying so per-role is cheaper than deciding per-task.
- **Context isolation.** A test sweep or a log trawl produces thousands of
  lines. Run in a subagent, the orchestrating session receives the conclusion
  and the evidence, not the noise. In a long session this is the scarce
  resource.
- **Cold eyes.** The author cannot question an assumption they still hold. The
  defect this repo meets most often is a test asserting a bug as correct
  behaviour, written by whoever wrote the bug.

Three things are not:

- **They do not talk to each other.** The session spawns one, it works alone,
  it reports back. Any coordination happens in the orchestrator.
- **They start cold.** Whatever they need to know goes in the prompt, or they
  re-derive it from the repo — slowly, and sometimes wrongly.
- **They do not remove verification.** An agent reporting "all green" is worth
  what its pasted output is worth. This is why every role returns evidence
  rather than a verdict.

### Running more than one at a time

Parallel agents are right when the tasks are independent and do not share
files — and still subject to "When not to reach for one" below: every agent
starts cold. The rule that makes them safe:

**Two agents must never work the same files** — and the main session counts
as one: while an agent that writes is running in the main tree, do not edit
that tree yourself. Split by path before you spawn, and say the paths in each
brief. One agent editing a file while another reads it
produces findings about a state that never existed — the reviewer reports a
defect the other agent introduced on purpose and reverted a minute later.

The trap is not obvious, because "reviewing" sounds read-only and therefore
harmless. It is the *other* agent's writes that break it.

When overlap is genuinely unavoidable:

- Give the writer its own git worktree (`isolation: "worktree"`), or
- Point the reader at a snapshot instead of the working tree —
  `git show :<path>` reads the staged blob, which an agent editing the working
  tree cannot move under it — and tell it not to run the suite.

**An agent that writes works on its own branch, in its own worktree by
default, and commits as it goes.** Nothing an agent does is left uncommitted
on `master`: an agent once cut off mid-task left its changes there, mixed with
the main session's, and they had to be picked apart by hand.

**Assume an agent can die mid-write.** Session limits and API errors kill agents
between two tool calls, so an agent that was halfway through editing a file
leaves it halfway edited. Before trusting a tree an agent has touched, check it:

```bash
git status --porcelain
git diff --stat            # empty against the staged snapshot = nothing survived
```

That check costs one command and is the difference between a clean branch and
committing someone's abandoned scaffolding.

### Check the branch before you believe the work

An agent's diff is only as good as the branch it sits on, and that is the part
nobody looks at. Before reading a line of what it wrote:

```bash
git log --oneline -1                 # is it based on what you think?
git status --porcelain               # anything it left behind?
git show --stat HEAD                 # exactly which files are in the commit?
```

Three failures are worth naming because each has happened here:

- **Branched from the wrong base.** A branch created from `master` when the work
  needed an earlier PR's changes builds and tests green and is wrong the moment
  it lands. Stacked work must say its base out loud, in the brief and in the PR.
- **The branch is checked out somewhere else.** A worktree holds its branch;
  `git checkout <branch>` in the main tree fails, and reading the files there
  shows you a *different branch's* content while you believe you are reading the
  agent's. Read the commit — `git show <branch>:<path>` — not the tree.
- **The commit contains more than the work.** See below.

### Never `git add -A` after an agent

Stage by path, always. `git add -A` sweeps up whatever else is in the tree, and
after an agent that reliably means things that must not be committed:

```bash
git add packages/biwenger_tools/sdk/biwenger.py packages/biwenger_tools/constants.py   # yes
git add -A                                                           # no
```

Agent worktrees live under `.claude/worktrees/`, inside the repo. `git add -A`
commits them as **embedded git repositories** — a broken half-reference that
clones cannot resolve. `.gitignore` covers that specific path now, which means
the next instance of this will be something the ignore file does not know about.
The habit is the fix, not the ignore rule.

Then read what you actually staged, before writing the message:

```bash
git status --porcelain           # staged vs unstaged, explicitly
git diff --cached --stat         # the commit's real contents
```

One commit, one concern. An agent that touched five files while solving one
problem has still solved one problem; if its diff spans two, split it into two
commits rather than writing a message that has to say "and also".

### When not to reach for one

If writing the brief costs more than doing the work, do the work. A subagent
earns its keep on tasks that are long, noisy, or better judged by someone who
did not write the code — not on small ones.

`/code-review ultra` already runs a multi-agent review of the current branch in
the cloud, and is billed separately. `reviewer` is the local, cheaper, more
repo-specific version of the same instinct; they are not substitutes for each
other.
