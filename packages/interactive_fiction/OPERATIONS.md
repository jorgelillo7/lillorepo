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
- One `startup` passage per chapter that sets every variable.
- The chapter's end code in one variable, asked for by the next chapter with
  `(input: bind $…)` and checked against a list — the `carry` pair in
  `series.json`.

**What we send back after each delivery**

1. `npm run stories` output — errors (unsupported syntax, broken links,
   variables read but never set) and warnings (variables set but never read).
2. `npm run explore` — unreachable passages, dead ends, every reachable end
   code, runtime errors, and the codes of the previous chapter that the new
   one treats like a wrong code.
3. The test URL.

## Art for point-and-click

Each scene is one image per room plus its clickable areas. The areas are
percentages of the image, so they survive a resize but not a re-drawn room: new
art means re-measuring the rectangles in the chapter's scene file. Who makes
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
  key answers 429 with a limit of 0). About US$0.12 per 2K image with the
  default `gemini-3.1-flash-image`; a chapter of a dozen rooms with a few
  retries is about US$2–3.
- **The key:** a paid Gemini API key in `GEMINI_API_KEY`, for the shell only,
  never written to a file. Use a project with a daily cap on the image model,
  so a mistake is bounded in money. `be_water`'s paid key works, and has one
  (see its OPERATIONS, "Two Gemini keys"):
  ```bash
  gcloud secrets versions access latest --secret=be-water-secrets \
    --project=be-water-app --out-file=/tmp/cfg.json
  export GEMINI_API_KEY=$(python3 -c "import json; print(json.load(open('/tmp/cfg.json'))['gemini_api_key_paid'])")
  rm /tmp/cfg.json
  ```
- **Before paying:** `--dry-run` prints each request and the estimated cost;
  `--max N` (default 15) caps the calls of one run.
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
WebP, then the original. Encoded files are cached by content in
`node_modules/.cache/if-images/`, so only a new or changed picture is encoded
(about half a minute for a whole series from an empty cache). The quality
settings are `FORMATS` in `scripts/images.ts`.

## Updating a chapter

```bash
git -C ~/Projects/<his repo> pull
npm run verify                       # build, explore --strict, parity, every ending played
npm run preview                      # look at it at http://localhost:4173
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
4. **play** — the built `dist/` clicked through to every end code (or ending
   passage) of every chapter in headless Chrome.

CI runs the same gate on the fixture series in `tests/fixtures/stories/`
(`STORIES_DIR` points the scripts there), with `--no-parity`: the repository
holds no Harlowe build. `--no-parity` is refused under `STORIES_PUBLISH=1`.

## Deploying (Cloudflare Workers static assets)

Static assets on Cloudflare are free and unlimited; Firebase Hosting's free
plan caps transfer at 360 MB/day, which a few readers with images exhaust.
Cloudflare has folded Pages into Workers, and wrangler 4 refuses to create a
new Pages project without `--force`, so the reader is a Workers project that
serves `dist/` as static assets and runs no code.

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
applies it to every file: a CSP that allows only this origin (one module script,
one stylesheet, fetches to the origin, the favicon as a `data:` URL), no framing,
`nosniff`, `Referrer-Policy`, a `Permissions-Policy` denying what the reader never
uses, and HSTS. The chapter's own stylesheet is injected as a `<style>` element
and story markup writes inline `style` attributes, so `style-src` allows inline
styles; scripts stay `'self'` only. A chapter stylesheet that loads a remote font
or image needs that origin added to `font-src` or `img-src` in `public/_headers`.
`tests/headers.test.ts` fails when the source starts loading something the policy
forbids. Check a deploy with `curl -sI https://interactive-fiction.jorgelillo.workers.dev/`.
To try it locally: `npm run build`, then
`deploy/node_modules/.bin/wrangler dev --local --compatibility-date 2026-10-30`
(the installed local runtime is older than the date in `wrangler.toml`).

`wrangler` lives in `deploy/` with its own lockfile, pinned, so the test job
never installs its ~270 MB. To show the author a draft chapter, deploy
`npm run build:drafts` output under another name
(`deploy/node_modules/.bin/wrangler deploy --name interactive-fiction-draft`), never
to the public one.

**From CI, later:** a Cloudflare API token scoped to Workers edit and the
account id as GitHub secrets. CI cannot build the stories (not in the repo), so
it would pull `stories/` from the private bucket first. Not set up.

## Backing up the stories

The author's chapters and media are in his git repository, which is their copy
of record. What is ours — scene files, the art bible, `game.json`, the
generated art and its prompts — lives in that repository too, in `web/`,
through PRs he reviews; `stories/<series>` is only a link to it, so his git is
the copy of record for both.
