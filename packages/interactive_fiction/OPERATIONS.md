# interactive_fiction — operations

## The author hand-off

**Where his chapters live:** his own private git repository, cloned beside
this one (`~/Projects/<his repo>`). `series.json` points `sourceRoot` at the
clone and each chapter's `source` / `resources` at his files, so the build
reads them in place — nothing is copied. A chapter is his Tweego source as
his `tools/build.sh` compiles it — the shared stylesheet folder plus the
chapter's `fuente/` folder, one `.twee` per scene — so there is no generated
copy to keep in step; the media its passages reference is the folder its
`resources` entry names. The series folder here keeps only what is ours: scene
files, the art bible, `game.json`, the generated art.

**Each delivery:** he pushes and says draft or final, and what changed.

**What keeps a chapter importable**

- Only the macros and markup listed in the README. Anything else fails
  `npm run stories` with the passage name; then we add support or he rewrites
  that line.
- No story JavaScript. A passage tagged `script` is left out, and
  `npm run stories` names it: he keeps it for his Harlowe build, and what it
  does there must exist in the reader (his Game Over script is the `gameOver`
  rule of `game.json`). A new script passage is a new thing to agree.
- One `startup` passage per chapter that sets every variable.
- The chapter's end code in one variable, asked for by the next chapter with
  `(input: bind $…)` and checked against a list — the `carry` pair in
  `series.json`.

**The content warning.** His build puts a shared warning passage in front of
every chapter (his `shared/aviso/`, his `docs/JUEGO.md` §6). The owner decided
the site shows it from chapter 3 on, never in chapters 1–2. That is set in
this package's `chapter-settings.json`, for each chapter that must not show it:

```json
{ "samantha": { "01": { "start": "Inicio", "skip": ["Aviso de contenido"] } } }
```

`start` is the chapter's own first screen and `skip` the warning's passage.
With both, the chapter builds the same whether `web/series.json` lists the
warning's folder or not, and whether his `_historia.twee` opens on it or not;
the file wins over the same keys in `series.json`. Chapter 3 has no entry: it
shows the warning once its sources list the folder. A chapter of his renamed
or a first screen renamed means editing the file here. The line under the title (`title.warning`
in `game.json`) is the site's own and is not part of this.

**What we send back after each delivery**

1. `npm run stories` output — errors (unsupported syntax, broken links,
   variables read but never set) and warnings (variables set but never read).
2. `npm run explore` — unreachable passages, dead ends, every reachable end
   code, runtime errors, and the codes of the previous chapter that the new
   one treats like a wrong code.
3. The test URL.

## Art for the scenes

Each scene is one image per room plus the places of its things. The places are
percentages of the image, so they survive a resize but not a re-drawn room: new
art means re-measuring the rectangles in the chapter's scene file, and a new
world grown from the new picture (the `scene-3d` skill). Who makes
the art (the author, an illustrator, generated) and under what licence is
decided per series before any of it is published.

**Generating it with AI:** `npm run art -- <series>` sends every planned
image of the art bible to the Gemini API: the composed prompt, plus the image
an edit changes — or else the bible's `styleReference` and each character's
`reference` (the author's concept art) — and saves the full-size original in
`art-originals/`, a 1600 px copy in `scenes/`, and the exact prompt in the
bible. A variant of a room (someone on the bed, a door ajar) is an edit of the
first image, not a new one, so the room stays the same.

- **It costs money.** Image models have no free tier in the API (the free
  key answers 429 with a limit of 0). About US$0.10 per 2K image with the
  default `gemini-3.1-flash-image`; a chapter of a dozen rooms with a few
  retries is about US$2. Every call is logged ("Costs", below).
- **The key** is the package's own, in the macOS Keychain of this Mac
  under the service `lillo-gemini-historias`. `npm run art`,
  `tools/worlds/view.ts` and `tools/worlds/own/room.py` read it from there
  (`security find-generic-password -s lillo-gemini-historias -w`) each time
  they pay; nothing is exported, and no tool prints or writes it. It
  belongs to the Google Cloud project `lillo-historias`, which serves this
  package only, so its bill is this package's.
- **A mistake is bounded in money**: that project has a daily cap of 50
  requests on `gemini-3.1-flash-image` and 50 on `gemini-3-pro-image`. Over
  it Gemini answers 429 until the next day.
- **Another key**, for once: `GEMINI_API_KEY` in the shell is used in place
  of the Keychain's, and must come with `GEMINI_PROJECT`, the project that
  key bills to — the ledger records it, and a call whose project is unknown
  could not be reconciled.
- **Before paying:** `--dry-run` prints each request and the estimated cost;
  `--max N` (default 15) caps the calls of one run. A picture no scene file
  shows yet has no chapter the ledger could file it under: a paid run with
  one is refused until it says `--chapter NN`.
- **A detail that comes out wrong** is fixed with `--note "…"` on that image,
  appended to its prompt and recorded with it. Each call is paid, so look at
  the result before asking again.

Review every image against the bible before a scene uses it, then place the
rectangles and check them with an overlay. Say on the series' "about" page
that the art is generated. Without a key, `npm run prompts -- <series>` prints
the same prompts for the Gemini app, by hand.

## Pictures in the build

The author's `scenes/*.jpg` and the PNGs his passages show stay as they are
in his repository. `npm run stories` encodes each one as AVIF and WebP at
640, 1024, 1280 and 1600 px (never wider than the original) into `public/stories/`,
with `sharp` (a dev dependency with prebuilt binaries, nothing to install on
the system), and lists them in `library.json`; the reader offers AVIF, then
WebP, then the original, wherever it shows a picture: the title before its
first room is ready, a picture in the text, and a scene on a device without 3D. Encoded files are cached by content in
`node_modules/.cache/if-images/`, so only a new or changed picture is encoded
(about half a minute for a whole series from an empty cache). The quality
settings are `FORMATS` in `scripts/images.ts`.

## Updating a chapter

```bash
git -C ~/Projects/<his repo> pull
npm run verify                       # build, explore --strict, parity, every ending played
npm run preview                      # look at it at http://127.0.0.1:4173, served with the real headers
npm run deploy                       # verify again on the published sources, upload, check the live site
```

`npm run verify` is the one gate, and `npm run deploy` runs it itself, so
nothing ships without it. It stops at the first step that fails:

1. **build** — the site as it will be uploaded, drafts left out.
2. **`explore --strict`** — fails when a published chapter has an unreachable
   passage, a runtime error, an exploration cut short, no ending, a page with
   nothing to click and no end code, or rejects a code the previous chapter
   produces. Drafts are reported and never fail.
3. **parity** — every page against real Harlowe. The engine is the first
   `build/index.html` beside a chapter's sources in the author's clone, or
   `PARITY_HARLOWE`; none is a failure.
4. **play** — the built `dist/`, served with its own response headers, played
   to every end code (or ending passage) of every chapter in headless Chrome:
   each choice on its thing in the room, else in the text. On this Mac Chrome
   has the GPU, and a scene with a world that came up as its picture is a
   failure — the fallback must not hide a broken room.

CI runs the same gate on the fixture series in `tests/fixtures/stories/`
(`STORIES_DIR` points the scripts there), with `--no-parity`: the repository
holds no Harlowe build. `--no-parity` is refused under `STORIES_PUBLISH=1`.
The fixture series has no worlds and the runner no GPU, so CI plays the
still-picture path; the rooms themselves are played only here, before a
deploy.

## Deploying (Cloudflare Workers static assets)

Static assets on Cloudflare are free and unlimited; Firebase Hosting's free
plan caps transfer at 360 MB/day, which a few readers with images exhaust.
Cloudflare has folded Pages into Workers, and wrangler 4 refuses to create a
new Pages project without `--force`, so the reader is a Workers project that
serves `dist/` as static assets and runs no code. A series' rooms are about
7.5 MB each (125 MB for sixteen, plus their light copies): each file is under
the 25 MiB a static asset may be, and the build fails on one that is not.

**Once:** a free Cloudflare account, then `npm run deploy:login` in this
package (opens the browser; wrangler keeps the login on this Mac). The first
deploy registers the account's `workers.dev` subdomain.

**Every deploy:** `npm run deploy` — runs `npm run verify` on the published
sources, uploads the `dist/` that passed to the project named in
`wrangler.toml` (`interactive-fiction`), and then runs `npm run check:live`:
the live site must list the build's chapters at the build's versions, none a
draft, answer with the headers of `public/_headers` (the hashed files under
`assets/` also with their year-long `Cache-Control`), serve every file the
page loads, and serve each series' share page (`leer/<series>/`) naming it. `npm run check:live [-- <url>]` is read-only and can be run at any
time. The build fetches each story's repository and stops unless it is on its default
branch, with no local changes or untracked files, and equal to its origin: the
site is the author's published chapters, never a branch or an edit sitting in
his clone. `git -C ~/Projects/<his repo> pull` first; for a deliberate preview of
something else, `STORIES_ALLOW_UNPUBLISHED=1 npm run deploy` publishes anyway
and lists the reasons. The site is
at `https://interactive-fiction.jorgelillo.workers.dev`.

**Response headers.** `public/_headers` is copied into `dist/` and Cloudflare
applies it to every file: a CSP that allows only this origin (module scripts,
one stylesheet, fetches to the origin, the favicon as a `data:` URL) plus the two
things the 3D renderer cannot do without — compiling WebAssembly
(`'wasm-unsafe-eval'`, which allows no other `eval`) and running workers from
blobs it builds (`worker-src 'self' blob:`) — no framing,
`nosniff`, `Referrer-Policy`, a `Permissions-Policy` denying what the reader never
uses, and HSTS. The chapter's own stylesheet is injected as a `<style>` element
and story markup writes inline `style` attributes, so `style-src` allows inline
styles; scripts stay `'self'` only. A chapter stylesheet that loads a remote font
or image needs that origin added to `font-src` or `img-src` in `public/_headers`.
`tests/headers.test.ts` fails when the source starts loading something the policy
forbids, and `npm run play` runs the built site under these headers, so a room the
policy blocks fails before a deploy. A mesh room's picture is embedded in its
file and decoded from the bytes (`src/app/glb.ts`), not loaded through a
`blob:` URL, so `img-src` and `connect-src` stay as they are. Hashed files —
`/assets/*` and a series' `worlds/*` — are cached for a year. Check a deploy with
`curl -sI https://interactive-fiction.jorgelillo.workers.dev/`. The worlds'
rule (`/stories/:series/worlds/*`) is checked here only against
`scripts/serve.ts`'s reading of `_headers`, and `check:live` does not look at
it: after the first deploy with worlds, `curl -sI` one `.spz` named in
`stories/<series>/worlds.json` and confirm its `Cache-Control`.
To try it locally: `npm run build`, then `npm run preview`
(`scripts/serve.ts` applies `_headers` as Cloudflare does), or
`deploy/node_modules/.bin/wrangler dev --local --compatibility-date 2026-10-30`
for Cloudflare's own runtime (the installed one is older than the date in
`wrangler.toml`).

`wrangler` lives in `deploy/` with its own lockfile, pinned, so the test job
never installs its ~270 MB. To show the author a draft chapter, deploy
`npm run build:drafts` output under another name
(`deploy/node_modules/.bin/wrangler deploy --name interactive-fiction-draft`), never
to the public one.

**From CI, later:** a Cloudflare API token scoped to Workers edit and the
account id as GitHub secrets. CI cannot build the stories (not in the repo), so
it would pull `stories/` from the private bucket first. Not set up.

## Where the worlds are kept

The world binaries live in the owner's Google Drive, one folder per scene
under the generator that made them: World Labs' worlds (each room's full
splats, its 500k and 100k, and its collider mesh) with their `worlds.json` and
a `README.txt`, the rooms built by `tools/worlds/own` (a mesh and its light
copy, with the paid views they were built from), and the pictures painted for
a world:

```
~/Library/CloudStorage/GoogleDrive-<account>/Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction/
├── marble-worlds/
│   ├── worlds.json, README.txt
│   └── <scene>/<scene>-{full,500k,100k}.spz, <scene>-collider.glb
├── own-worlds/
│   ├── worlds.json
│   └── <scene>/<scene>-mesh.glb, <scene>-mesh-light.glb, views/
└── pictures/
```

- **`IF_WORLDS_DIR`** names that folder for `npm run stories`, `npm run fit`,
  the tools in `tools/worlds/` and everything built on them; unset, it is the
  Drive folder above, found under whichever Google account this Mac syncs. A
  folder that holds the `<scene>/` folders directly still works.
- **Drive must be synced.** Google Drive for desktop has to be running and
  signed in. Files stream on demand: a build downloads the ones it reads the
  first time, and Drive may free them again later.
- **What a build takes.** For each world of the series' `3d/worlds.json`: the
  500k splats and, when there is one, the 100k (served), and the collider
  (read to place the hotspots, never served); for a mesh room, its mesh and
  light mesh (served, and the mesh read to place the hotspots). A file the author's `web/3d/`
  holds is read from there first. Nothing else leaves Drive, and what is
  copied goes only to `public/stories/` and `dist/`, both gitignored.
- **A new world** is written straight into the folder: `tools/worlds/generate.ts`
  and `fetch.ts` into `marble-worlds/<scene>/`, `view.ts` into `pictures/`,
  `tools/worlds/own/room.py` into `own-worlds/<scene>/`. Nothing is kept under
  `tools/worlds/`. Then pin it (below).

### The pinned worlds (`worlds.lock.json`)

The worlds are in no repository, so the reader keeps a record of the ones it
is built with: `worlds.lock.json`, committed in this package. For each series
and each scene it holds the scene's folder in the worlds folder and the
sha256 of every file a build reads:

```json
{
  "<series>": {
    "<scene>": {
      "folder": "marble-worlds/<scene>",
      "files": { "<scene>-100k.spz": "<sha256>", "<scene>-500k.spz": "<sha256>", "<scene>-collider.glb": "<sha256>" }
    }
  }
}
```

- **`npm run stories` checks it** (so `npm run build`, `verify` and `deploy`
  do too) and stops, naming the scene and the file, when a pinned file is
  missing, when the file it reads is not the one pinned, when a world or a
  file has no pin, and when a pin names a world the series no longer has. A
  room changed in Drive, or a commit of the reader checked out against newer
  worlds, fails the build instead of shipping rooms whose hotspots moved.
- **`npm run worlds:lock [-- <series>]` refreshes it** from the worlds
  folder. Run it after a world is added, replaced or removed, look at the
  diff — it should name only the scenes you touched — and commit it with the
  change that needs those worlds. It writes nothing when a file is not in the
  worlds folder, or when the author's `web/3d/` copy of a file differs from
  the Drive one.
- **A mesh room** is pinned by its mesh and its light mesh. The rooms to try
  (next section) are pinned beside the series' own, under `<series>:preview`:
  the command pins the ones `own-worlds/worlds.json` records, or the ones
  `IF_WORLDS_PREVIEW` names, and a build that carries them is held to those
  pins like the rest.
- **A scene in two generators' folders** (`marble-worlds/<scene>` and
  `own-worlds/<scene>` holding files of the same name) keeps the folder it is
  pinned to. To move it, edit its `"folder"` in the lock and run the command
  again.
- **Without the worlds folder** (another machine, Drive signed out) a series
  with worlds does not build: the light splats are only there, and the pins
  name them. Point `IF_WORLDS_DIR` at a copy with the same layout. A series
  without a `3d/` folder, like the one CI builds, has nothing pinned.

## Trying a room before it replaces one

A room built by `tools/worlds/own` is recorded in `own-worlds/worlds.json` in
the worlds folder, not in the author's `web/3d/worlds.json`: his file says
which room a scene has. To see ours in the game first:

```bash
IF_WORLDS_PREVIEW=own npm run build     # also writes stories/<series>/worlds.preview.json
npm run preview                         # then open http://127.0.0.1:4173/?rooms=preview
SERVE_LAN=1 npm run preview             # the same, also for a phone on this Wi-Fi: it prints the address
IF_WORLDS_PREVIEW=own npm run verify    # the gate, with every ending played a second time in those rooms
```

`npm run preview` answers this Mac only; `SERVE_LAN=1` opens it to the local
network for as long as it runs, which is how a phone sees a room before
anything is deployed. The author, who is not on this network, sees it only
once it is published (below).

- **What the variable does.** `own` reads `own-worlds/worlds.json`; a path
  reads that file. Each entry takes the place of the series' entry for the
  same scene, whole, in a second manifest; a scene the series does not show in
  3D is ignored. The build checks and bakes both manifests, and stops on a
  preview room that is not the one pinned: after building a room again, run
  `npm run worlds:lock` and commit the lock.
- **What a reader sees.** Nothing, without `?rooms=preview` in the address:
  `worlds.json` and every file it names are the same bytes. With it, the page
  reads `worlds.preview.json`; where there is none (a build made without the
  variable), it reads the series' own.
- **On the live site.** `IF_WORLDS_PREVIEW=own npm run deploy` publishes the
  preview at the one address: it uploads the usual site plus
  `worlds.preview.json` and the preview rooms' files (for room 207, two
  meshes, 9.2 MiB), and `…workers.dev/?rooms=preview` then shows them to
  whoever has the link. It is a deploy like any other: it ships the reader as
  this checkout has it, the gate runs — with the variable set it also plays
  every ending in the preview rooms — and the author's repository must be on
  its published branch. The next plain `npm run deploy` takes the preview
  away again.
- **Making it the room.** Copy the scene's entry from `own-worlds/worlds.json`
  into the author's `web/3d/worlds.json` in place of its splats entry, through
  a PR to his repository.

## Costs

What the paid APIs have cost, per story and chapter:

```bash
npm run costs                                   # every story, chapter and provider
npm run costs -- --story samantha --chapter 03  # one chapter
npm run costs -- --month 2026-12                # one month (UTC)
npm run costs -- --reconcile                    # the Gemini rows against Google (read-only; needs gcloud)
```

### The ledger

One file holds every paid call: `costs/ledger.jsonl` in the worlds folder
(`IF_WORLDS_DIR`, the synced Drive folder), never in git. It is JSON Lines,
one line per call:

| Field | What it holds |
|---|---|
| `time` | When the call was made, UTC |
| `story`, `chapter`, `scene` | What it was for; `chapter` and `scene` are `null` when the tool could not tell |
| `tool`, `provider`, `model` | `art.ts`, `view.ts`, `room.py` or `generate.ts`; `google` or `worldlabs`; the model's id |
| `project` | Gemini only: the Google Cloud project the key bills to. A row without one is from before the package had its own key, and was billed to `gen-lang-client-0059905191` |
| `input`, `output` | Gemini: input tokens, output image tokens, output text and thinking tokens, pictures. World Labs: pictures sent, credits charged |
| `prices` | The unit prices the cost was worked out with: US$ per million tokens, or credits per US$ |
| `usd` | The call's cost |
| `basis` | `measured`, `metered` or `estimated` (below) |
| `requestId` | Gemini's `responseId` or World Labs' operation id, `null` when the API gave none |
| `calls`, `note`, `source` | Imported history only: how many calls a row stands for, what is known about it, where it came from |

- **Who writes it.** `npm run art`, `tools/worlds/view.ts`,
  `tools/worlds/generate.ts` and `tools/worlds/own/room.py` (through
  `paint.py`) append a row for every answer that was charged, a picture or
  not. Each finds the ledger before it calls and stops when there is no
  worlds folder, so no call is paid for and then lost. A new tool that calls
  a paid API must do the same: `tests/costs.test.ts` lists the files that
  call one and fails on a file that does not write a row.
- **`basis`** says how a row's cost is known, and `npm run costs` keeps the
  three in separate columns:
  - `measured` — the token counts Gemini returned for that call, or the
    credits World Labs reported for that world.
  - `metered` — the call was logged without token counts, and has an even
    share of what Google's usage meter counted that day beyond the calls
    that had their own.
  - `estimated` — nothing logged the call when it was made; the row is
    rebuilt from documents.
- **Prices** come from one table, `prices.json` in the package: each model's
  US$ per million tokens (input, text and thinking output, image output) or
  credits, the page they were read from and the day. Gemini's are from
  <https://aistudio.google.com/docs/pricing> and agree with the SKUs of the
  Cloud Billing catalog. When Google changes a price, or a tool starts using
  another model, edit the table from that page and set `checked`: a model
  with no entry is refused before the call. Rows already written keep the
  prices they were made with.
- A 2K picture from `gemini-3.1-flash-image` is 1,680 image tokens,
  US$0.1008, and with its input and thinking tokens about US$0.103 a call.
  The US$0.12 these docs used before was a round guess.

### The history

Spend from before the ledger was imported once, with `npm run costs --
--import` (`--dry-run` shows the rows first; a second run adds nothing, each
row names its `source`):

| What | Basis | From |
|---|---|---|
| Room 207 built by `own/room.py`, 15 calls | measured | Its `views/ledger.jsonl`, which kept Gemini's token counts but no times: the rows carry the file's day |
| Chapter 3's pictures, 24 calls | metered | `chapter3-art/ledger.csv`, which kept times but no token counts |
| Chapters 1–2: the scene pictures of 3 November 2026 and the pictures for the worlds of 8 November, 60 calls | estimated | Google's meter for those days, which has the calls and tokens; the split between the two chapters is ours, from the pictures kept and the figures in the PRs that made them |
| Chapters 1–2: the World Labs worlds, 15 kept | estimated | `marble-worlds/worlds.json`, each at the price of a one-picture full world (1,580 credits) |
| Chapter 1: the worlds thrown away while the method was found | estimated | US$6.50, the figure PR #685 reported |

Chapter 1's first pictures were pasted into the Gemini app by hand and cost
nothing through the API. The files the import read stay where they were.

### Reconciling with Google

`npm run costs -- --reconcile` checks the ledger's Gemini rows against what
Google counted, and exits 1 when they disagree. It reads with the `gcloud`
login of this Mac and changes nothing. `--month` narrows it; `--story` and
`--chapter` do not, because Google knows neither.

**Each project by itself.** Every Gemini row is checked against the
project its key bills to:

| Project | Whose | Rows |
|---|---|---|
| `lillo-historias` | This package's own key, in the Keychain | Every call made with it, which is every call from now on |
| `gen-lang-client-0059905191` | `be_water`'s paid key (its OPERATIONS, "Two Gemini keys"), which the package borrowed until it had its own | The imported history, up to 3 December 2026 |

Only the months a project has rows for are looked at, so what `be_water`
spends on its key in later months is not this check's business.

**Against the usage meter**, which is there today. Cloud Monitoring keeps,
per model and day, the requests, input tokens and output tokens (image and
text apart) of a project. For each model and UTC day the ledger has rows:

- the ledger must not hold more calls than the meter has requests;
- the image tokens must be equal, to the token — a picture is 98 % of a
  call's cost, so a call that was not logged shows here;
- the day's cost in the ledger must be the meter's tokens at the table's
  prices, within 1 % or US$0.01, whichever is more (rounding).

The Gemini projects have no Monitoring API of their own and none is enabled
for this: the request is counted against `be-water-app`
(`IF_METER_QUOTA_PROJECT` names another). The meter counts usage; it is not the bill, so it proves the ledger
holds every call and not that the prices are the ones charged.

**Other users of the key.** The borrowed key was shared with other
repositories, and the meter cannot tell whose a call is. Usage on a day the
ledger has no row for that model is listed as "other users of the key", with
its requests and its cost at the table's prices, and is not a failure. A day
when this package and another both paint with the same model fails, and says
so: the two cannot be told apart. That is why the package now has a key and
a project of its own, where every call is its own and anything listed under
other users is a call some tool did not log.

**Against the bill**, once the billing account exports to BigQuery. For each
model and month, the ledger's cost plus what the meter counted for other
users must be the cost billed for that model's SKUs under the service
"Gemini API", before credits, converted to US$ at the export's own rate —
within 2 % or US$0.05, whichever is more (the account is billed in EUR at
each day's rate). A SKU is matched to a model by the model's name in it
(`sku` in `prices.json`); a billed SKU that matches no model the ledger has
that month is listed with the other users. A month the export does not
reach is said to be unreconciled. The export lags the calls by up to a day,
so the current month can fail until it has caught up. Until an export
exists this half has only been run on made-up bills
(`tests/costs.test.ts`): the catalog lists image SKUs for
`gemini-3-pro-image` under that name and no text ones, so the first real
run is where its SKU names are confirmed.

**There is no export yet**, and the command says so. The owner enables it
once; nothing in this repository can, or should:

1. Cloud console → Billing → the billing account of `lillo-historias`
   and `gen-lang-client-0059905191` (`gcloud billing projects describe
   <project>` names it; if the two are on different accounts, each needs
   its export) → **Billing export** → **BigQuery export** → **Standard
   usage cost** → *Edit settings*.
2. Project `be-water-app`, where BigQuery already answers. Dataset: create
   `billing_export`, location **EU (multi-region)**. A single-region
   dataset is not filled with past months.
3. Save. It needs Billing Account Administrator (or Costs Manager) on the
   account and BigQuery User on the project.
4. Rows appear within a few hours. A new export is filled back to the first
   day of the previous month, which can take up to five days, and no
   further: enabled in December 2026 it reaches 1 November, before the
   package's first Gemini call (3 November); enabled later, November is not
   in it.
5. Run `npm run costs -- --reconcile`. It finds the table
   (`gcp_billing_export_v1_…`) in `be-water-app:billing_export`;
   `IF_BILLING_EXPORT=project.dataset.table` names another.

The export itself is free. BigQuery charges for what it stores and queries
beyond 10 GiB and 1 TiB a month; this account's export is a few megabytes a
year, so it costs nothing.

**World Labs** offers nothing to read past spend from, so its rows are not
reconciled: its billing page (<https://platform.worldlabs.ai/billing>) is the
record while the account is open. To replace the estimates with what it
shows, edit those rows in the ledger and set their `basis` to `measured`.

## Saved games

A reader's progress is in their browser, under this site's address
(`localStorage`, keys `if:v1:…`). It does not follow them to another address:
the reader must stay at `interactive-fiction.jorgelillo.workers.dev`, or a
move to a domain of its own has to carry the saves across. The keys and the
shape of a saved game are frozen — a game saved by the 2D reader this site
served before resumes in the 3D one, undo steps included
(`tests/saves.test.ts`, on a dump taken from that reader).

## Backing up the stories

The author's chapters and media are in his git repository, which is their copy
of record. What is ours — scene files, the art bible, `game.json`, the
generated art and its prompts — lives in that repository too, in `web/`,
through PRs he reviews; `stories/<series>` is only a link to it, so his git is
the copy of record for both.
