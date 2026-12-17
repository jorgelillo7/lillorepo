# interactive_fiction scripts

The reader's tooling, run through `npm run …` (`../package.json`); how and when is in
`../OPERATIONS.md`. Entry points are the files an `npm run` command starts; the rest
are modules they import. CI's `Interactive fiction` job runs `npm run typecheck`,
`npm test` and `npm run verify -- --no-parity` on the fixture series.

The 3D world tools (`generate`, `fit`, `view`, `fetch` and our own generator) are in
`../tools/worlds/`, with their own README.

## Entry points

| Script | What it does | Runs |
|---|---|---|
| `chapter.ts` | Where a chapter stands on its way to the site, from any branch of the author's: what is done, broken or left, and who moves next. `--quick` plays it briefly, `--gate` runs the whole gate on it as final | `npm run chapter` |
| `verify.ts` | The one gate before anything ships: build, `explore --strict`, parity against Harlowe and a played run to every ending | `npm run verify`; CI; `npm run deploy` runs it first |
| `build-stories.ts` | Validates every series under `stories/` and writes what the reader loads to `public/stories/` | `npm run stories` |
| `explore.ts` | Plays every path of every chapter and prints a report for the author | `npm run explore` |
| `explore-cache.ts` | The exploration as the build, `play` and `explore` read it, cached in `node_modules/.cache/` until a chapter, the carry, the Game Over rule or the engine changes | imported by `build-stories.ts`, `play.ts`, `explore.ts` |
| `parity.ts` | Compares the reader with real Harlowe, passage by passage | `npm run parity` |
| `play.ts` | Plays every built chapter to its endings in headless Chrome, as a reader would | `npm run play` |
| `check-live.ts` | Checks the deployed site against the build in `dist/`, read-only | `npm run check:live`; `npm run deploy` runs it last |
| `webkit/webkit.mjs` | Stands in for headless Chrome with WebKit (macOS), for when Chrome will not start: `CHROME_PATH` points at it, and `play`, `verify` and `deploy` run unchanged. `page.swift` is its window, compiled on first use | by hand, through `CHROME_PATH` |
| `serve.ts` | Serves a built site as the host will, headers included | `npm run preview` |
| `share-pages.ts` | Writes each series' share page with its link preview | `npm run build` |
| `worlds-lock.ts` | Pins the worlds this code is meant for: rewrites `worlds.lock.json` from the worlds folder | `npm run worlds:lock` |
| `art.ts` | Generates a series' planned images with Gemini from its art bible (paid; `--dry-run` first) | `npm run art` |
| `prompts.ts` | Prints the image prompts of a series, composed from its art bible | `npm run prompts` |
| `scene-draft.ts` | Drafts a chapter's scene file from the art bible | `npm run scenes:draft` |
| `costs.ts` | What each story and chapter has cost in paid APIs; `--reconcile` checks it against Google's usage meter | `npm run costs` |

## Modules

| Script | What it does | Runs |
|---|---|---|
| `art-bible.ts` | Reads and checks a series' art bible | module |
| `bake.ts` | Bakes a series' rooms at build: hotspots cast onto each world | module |
| `chapter-stages.ts` | The stages of a chapter, computed from what `chapter.ts` found | module |
| `chrome.ts` | Headless Chrome for the scripts that check the reader in a browser | module |
| `costs-import.ts` | The spend from before the ledger, as ledger rows | module (`npm run costs -- --import`) |
| `costs-reconcile.ts` | The ledger's Gemini rows against Google's usage meter, per project | module |
| `images.ts` | Encodes each published picture as AVIF and WebP at the reader's widths | module |
| `ledger.ts` | The cost ledger every paid tool appends to | module |
| `live.ts` | What a deploy must have put online, compared with the build it uploaded | module |
| `room-geometry.ts` | Where the things of a picture are in the world grown from it | module |
| `series.ts` | Reads a series folder under `stories/` | module |
| `series-checks.ts` | Every check of a series that only needs reading it: the build and `chapter.ts` run it first | module |
| `source-guard.ts` | What a public deploy may publish: the author's default branch, clean and pushed | module |
| `worlds.ts` | A series' 3D rooms, from its `worlds.json` to what the site serves, checked against the lock | module |
