# Parked work

Why things in `PENDING.md` are not being done, and what would change that.

`PENDING.md` is the index: one line per item, scannable. This is where the
reasoning behind a parked line lives, so the index stays readable and the
reasoning stays recoverable. A parked item waits for a **trigger**, not for
boredom — each section below names its own.

A section leaves this file when its item ships or is decided: the PR that
closed it is the record.

---

## Reusable deploy workflow

Six near-identical ~90-line deploy blocks in `.github/workflows/deploy.yml`.

The duplication has already cost something real: `chucknorris_bot` was missing
from the cleanup script's `SIMPLE_IMAGES` and quietly accumulated 8 digests
before anyone noticed. So the case for consolidating is not aesthetic.

Against it: this is the riskiest refactor in the repo. The workflow is YAML,
untested, and its failures surface in production rather than in CI.

**Trigger:** a seventh service. Six is survivable; seven is where hand-editing
each block reliably drifts.

## Containers run as root

Every image inherits `python:3.14-slim`'s root user. Security audit item 13;
parked by the owner's call.

Not a one-line `USER` change: each `entrypoint.sh` unpacks `core_srcs.tar`
into `/app` at start, so the runtime user needs write access there — the
unpacking would have to move to build time first, across all six images. The
risk it removes is small on Cloud Run: there is no `exec`, so a non-root user
only limits an attacker who already has code execution in the Flask app, and
since per-service accounts (`docs/gcp.md`) that attacker no longer holds
Editor on the project either. The font cache already sits in a writable
`/opt/matplotlib`, so it will not be what breaks.

**Trigger:** the next change to how `core` reaches `/app` (the entrypoint or
the image layers) — do it then, in the same PR.

## Still parked

Each of these was reviewed and deliberately left alone.

**Per-service base images (`base_deps` from the lock).** Re-evaluated with
measurements on 2026-10-03 and parked again by the owner's call. The bots use
21 and 27 of the base's ~58 runtime packages and carry ~230 MB they never
import (google-api-python-client alone ~100 MB); the rest use 36–49. Splitting
the base into flavours would shrink the bots' images, but: the gain is
modest (cold start is already 3.3–3.7 s, and the CI cost that mattered — a
~40 s Swift probe per job — is gone since #578); it is the one change that can
ship an `ImportError` at cold start with no revision rollback; every
dependency bump would rebuild up to three bases by hand; and more images push
Artifact Registry towards the 0.5 GB account-wide free tier (0.242 GB today).
*Trigger:* a cold start that hurts the 07:15 SLO or a bot's reply time, or a
package whose dependencies outgrow the shared base enough to matter.

Related: every package now passes `core_deps` and links only the slices of
`//core` it uses, which scopes the build graph, and what only Biwenger reads
has left `core` for `packages/biwenger_tools/`. It still cannot shrink an
**image**: `Dockerfile.base` installs every dependency,
all six images share one base, and `core_srcs.tar` ships all of `core/`
regardless. The size win needs both this item and per-service bases.

## interactive_fiction — 3D rooms

The game is the 3D reader: each scene is a room grown from its picture, with
the hotspots cast onto it; the engine, passages, saves and end codes are the
2D reader's. Behaviour is in `openspec/specs/interactive_fiction/` (`rooms3d`);
how rooms are made is in [`tools/worlds`](../../packages/interactive_fiction/tools/worlds/README.md).

**How rooms are made now: our own generator** (`tools/worlds/own/room.py`).
Gemini paints the views around the picture (sides, ceiling, the room without
furniture), each accepted or retried; MoGe-2 (MIT) gives depth on this Mac; the
result is a textured mesh (GLB) plus a light copy. The camera is known by
construction, so hotspots are cast through the depth with no fit step. Room 207
of chapter 1: 7.8 MiB mesh, 1.4 MiB light, about US$0.48 of Gemini and four
minutes; equal to Marble head-on and turning, 6 of 6 hotspots (Marble 5), a
little smearing between thin objects on a dolly
([what it showed](../../packages/interactive_fiction/tools/worlds/own/README.md#what-room-207-showed)).

**Chapters 1 and 2 keep their World Labs Marble worlds.** Marble shut its API
on 2027-01-08 (credit sales ended 2026-12-08). Before that, every world's full,
500k and 100k splats and collider were downloaded to the owner's Drive
(`marble-worlds/`), and `worlds.lock.json` pins each served file by sha256.
About US$25 of World Labs credits went into the two chapters (`npm run costs`).

**Alternatives looked at, and why not:** World Labs Atlas (Marble's successor;
four to five times the price, same vendor), SpAItial Echo-2 (US$1.60 a room,
but credits only come with a US$49.99/month plan, and non-commercial below
Pro), HY-World 2.0 (its licence excludes the EU), Apple SHARP (research-only
weights), Genie 3 (no API or export).

## Ideas from other Biwenger projects

Four outside projects were read against this package:
[`miguelmartt/biwenger-agent`](https://github.com/miguelmartt/biwenger-agent),
[`jbujalance/biwenger-transfers`](https://github.com/jbujalance/biwenger-transfers),
[`pablominue/pybiwenger`](https://github.com/pablominue/pybiwenger) and
[alexmolas' fantasy knapsack](https://www.alexmolas.com/2024/07/15/fantasy-knapsack.html).
Four ideas survived, each checked against the live API. Three shipped
(`/saldos` with its clause warnings, see the
[`league-cash` spec](../../openspec/specs/biwenger_tools/league-cash/spec.md),
and the fixture calendar); what is still open about the calendar is below.

### Fixture difficulty over the coming rounds

`cf.biwenger.com/api/v2/rounds/la-liga/{id}` — the host `ROUND_URL` already
reads — carries `home/away.difficulty` on pending games: a `rating` 0–100 plus
its `standings`, `homeAway`, `form` and `goalDiff` components. It is there for
rounds several weeks out, not only the next one. The competition catalogue does
**not** carry it, on either host, despite biwenger-agent reading it there.

It adds little to `/alinear`, where JP already projects the next round. It
matters for decisions that outlive one round: auto-bid, the clausulazo
recommender and offer calls. How to weigh it against JP is the open question.

**First step shipped as display only**: the market images carry a
`Calendario (5)` column (see the `team-analysis` spec). Nothing decides on it
until the owner picks where it should weigh — the options are in that PR.
The owner picked two, both advisory: a line on every `/ofertas` message and a
near-tie break in `/recomendar`. Auto-bid still does not read it.

### Read and rejected

- **An ILP lineup solver** (the knapsack article, biwenger-agent's PuLP):
  `/alinear` already searches all fourteen formations exhaustively, which is
  exact.
- **Sniping at market close**: bids are blind, so a late bid hides nothing.
- **biwenger-agent's self-calibration**: its `calib_factor` scales every
  player equally and cannot change which eleven is chosen. The projection
  ledger is the measuring tool here.
- **Ownership differentials for the captain**: the captain must cost under
  3M, which leaves too little room for the bonus to matter.
- **Rival rule-compliance checks**: depend on reglamento rules this repo does
  not hold.
- **Price trend** (`fields=*,prices`, a daily history the cf host serves
  publicly): dropped by the owner. `/ofertas` already weighs the offer against
  today's value and what was paid, and a few days' drift adds little to that.

## interactive_fiction — review 2026-11

A read-only review of the reader and the 3D draft. Since then the draft became
the reader (#871) and most findings shipped:

- **Done:** one `npm run verify` gate that `deploy` runs (build, explore
  --strict, parity, play to every end code); `check:live` after a deploy; a
  fixture series in CI; the draft's own deploy and its hard-coded chapters
  retired with `experiments/draft3d`; baked anchors and hashed, immutable
  worlds; 100k-then-500k loading; a still-picture fallback without WebGL2, on a
  failed world and on a lost context; pointer capture and inertia; arrow keys
  and focusable hotspots; the CSP allowances for worker and wasm.
- **Listed then and not confirmed since** (check the code before picking one up):
  - mood in the renderer: one post pass for grade, grain and flicker, a
    flashlight cone and depth fog, instead of a CSS filter over the canvas;
  - panned audio sources;
  - rendering on demand to save battery.
