# The world tools

The tools that turn a scene's picture into the 3D room the reader plays it in.
They are not part of the site: the reader is `src/app/`, and the stories build
(`scripts/worlds.ts`) publishes the worlds. What is here makes a world and
fits it; the whole procedure, with its traps, is the
[`scene-3d`](../../.claude/skills/scene-3d/SKILL.md) skill.

There are two ways to make a room. The tools in this folder grow a **World
Labs Marble** world, Gaussian splats, which is what every published room is;
Marble's API stops on 8 January 2027. [`own/`](own/README.md) builds the room
**ourselves** from the picture, with Gemini and an open depth model on this
Mac, as a textured mesh. The reader plays either, chosen per scene in
`worlds.json`: an entry names `splats` and a `collider`, or a `mesh`.

| Tool | What it does |
|---|---|
| `generate.ts <scene> [--full] [--dry-run]` | A World Labs world from the scene's picture, its splats and collider downloaded into the worlds folder, `marble-worlds/<scene>/` |
| `fetch.ts <scene> <world id>` | Downloads again a world World Labs already holds |
| `view.ts <name> <prompt-file> <references…> --chapter NN` | Paints another view of a room with Gemini, when the scene's own picture is wrong for 3D, into the worlds folder's `pictures/` |
| `fit.ts <scene>` (`npm run fit -- <scene>` in the package) | Finds the field of view and pitch that make the world reproduce the picture |
| `cutout.py` | Cuts a character out of a picture, for a sharp figure laid into the room |
| [`own/room.py <scene>`](own/README.md) | The room built without World Labs: a mesh in the worlds folder, `own-worlds/<scene>/` |

`chapter3/` holds what chapter 3's empty rooms were painted from, ahead of
the author's approval: `prompts/` (the text sent with `view.ts`, room
descriptions only), `manifest.json` (each room's canon ids, its file in the
Drive folder `chapter3-art/` and that file's sha256) and `contact_sheet.py`,
which lays every room of the manifest on one PNG. The pictures and the
ledger of calls are in Drive, not here.

## The flow

1. **Text** — the author's repository (`Capitulo N/fuente/`).
2. **Picture** — `npm run art` in the package: Gemini through Google AI Studio,
   with the package's paid key, read from the Keychain.
3. **World** — `node generate.ts <scene> [--full] [--dry-run]` here: World
   Labs Marble, a paid key (`WORLDLABS_API_KEY`). It trims the picture's dark
   frame first — a framed picture comes back as a painting hung in an invented
   room — and downloads the splats and the collider mesh into
   `marble-worlds/<scene>/` in the worlds folder (below), where the build
   finds them. A world that came out wrong is deleted from there by hand.
4. **Fit** — the world's starting camera is usually the picture's camera. Add
   the scene to `web/3d/worlds.json` in the author's clone with the vertical
   field of view and downward pitch that reproduce the picture, as `npm run
   fit -- <scene>` finds them (room 207: 47° and −9°; the Cheshire room: 44°
   and −10°); the hotspots of the scene file are then cast from that camera
   onto the collider by the stories build, so none is placed by hand. When the
   world did not grow from the picture's viewpoint, give it a `camera`
   position and place its hotspots by hand in `anchors` (fractions of its own
   view); a hotspot with no place in the room stays a text choice — the last
   resort, not the habit.
5. **A better picture, when the scene's own one is wrong for 3D** — the
   bathroom was painted from its doorway, which left nothing to turn to and no
   door to leave by. `node view.ts <name> <prompt-file> <references…>
   --chapter NN` paints
   another view of the same room with Gemini (about US$0.10) into the worlds
   folder's `pictures/`, and `generate.ts <scene> --image <name>.jpg` builds
   the world from it (a picture named without a folder is looked for there);
   `worlds.json` records it under `picture`.
6. **Play it** — in the package: `npm run play` plays every ending in Chrome
   with the GPU, each choice on its thing in the room, and fails on a hotspot
   with no place or a room that came up as its picture; `npm run dev` to look
   around by hand.
7. **Hand it over** — copy what the build reads into the author's
   `web/3d/worlds/` and open a PR to his repository, as for any art.

| Model | Credits | ≈ US$ |
|---|---|---|
| `marble-1.0-draft` (default) | 150 + 80 for the panorama | 0.18 |
| `marble-1.1` (`--full`) | 1,500 + 80 | 1.26 |

## Where things live

- **The 3D art lives in the author's repository**, `web/3d/` (read through
  the package's `stories/samantha` link): `worlds.json`, the splats and
  colliders, the pictures worlds grow from, the cut-outs and their masks, the
  icon, and `prompts/`. It derives from his art, so it is never committed to
  this public repository.
- **Every world's binaries are kept in the owner's Google Drive**, not in
  this repository and not beside it: they are gigabytes. The tools write
  there and the stories build reads from there, through `IF_WORLDS_DIR`,
  which defaults to the Drive folder synced to this Mac
  (`~/Library/CloudStorage/GoogleDrive-<account>/Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction/`).
  Inside it, one folder per scene under the generator that made it:
  `marble-worlds/<scene>/<scene>-{full,500k,100k}.spz` and
  `<scene>-collider.glb`; `own-worlds/<scene>/<scene>-mesh.glb` and
  `-mesh-light.glb`; and `pictures/` for what `view.ts` paints and `fit.ts
  --around` draws. Drive must be running, and fetches a file when it is first
  read. A file is read from the author's `web/3d/` first, then from that
  folder — the scene's pinned folder, when it has one. Nothing is written
  under `tools/worlds/`.
- **The package pins the worlds it is built with** in `worlds.lock.json`. A
  world added or replaced in Drive must be pinned with `npm run worlds:lock`
  (run in the package) and the lock committed, or `npm run stories` stops.
  The rooms `own/` built are pinned too, as the series' preview rooms. World
  Labs keeps every world too: `node fetch.ts <scene> <world id>` downloads one
  again (the ids are in `worlds.json`).
- A scene is in 3D when `web/3d/worlds.json` has an entry under its id, in any
  chapter. Two entries may point at the same files (one room, two pictures of
  it from the same camera, say with and without a character): the page
  downloads them once, and each entry keeps its own `figures`.
- A full-model world's `<scene>-500k.spz` (~7.5 MiB) is what the page shows;
  its full resolution (~27 MiB) is over Cloudflare's 25 MiB per file. Its
  `<scene>-100k.spz`, when it is there, is shown first.

## Operating notes

- **Keys.** `WORLDLABS_API_KEY` is in `~/.zprofile` (key
  `lillorepo-interactive-fiction`; credits and billing at
  <https://platform.worldlabs.ai/billing>, auto-refill off). Tools that need
  it run in a login shell (`zsh -lc '…'`). The Gemini key is the package's
  own, read from the macOS Keychain by each tool that pays (the package's
  `OPERATIONS.md`, "Art for the scenes"); on this account Gemini
  spend has been covered by Google Cloud promo credits, so it has far more
  room than World Labs' prepaid balance: spend pictures freely to make each
  world right first time.
- **What a call really costs** (World Labs reports it): one picture, draft
  230 credits, full 1,580; with three extra views (`--views`), 250 / 1,600.
  US$1 = 1,250 credits. A Gemini picture or edit ≈ US$0.10 (the picture
  is US$0.1008; its input and thinking tokens add about two per cent).
- **Every paid call is logged**: `generate.ts`, `view.ts`, `npm run art` and
  `own/room.py` each append a row to the cost ledger in the worlds folder
  (`costs/ledger.jsonl`), priced from the package's `prices.json`, and stop
  before paying when there is no worlds folder to write it in. `view.ts`
  takes the chapter (`--chapter NN`) and, when the picture's name is not the
  scene's, the scene (`--scene ID`). `npm run costs` reads it: the package's
  `OPERATIONS.md`, "Costs".
- **Moderation.** World Labs refuses some requests with `403 … Violence`
  before charging; rust or red streaks read as blood. Rejections are free:
  bisect the pictures, then desaturate the red or repaint without it.
- **Gemini edits stay aligned to the pixel** (a removed character, a green
  matte), which is what makes `cutout.py` work; new views it paints from
  another angle do not agree with each other, which is why worlds are grown
  from one picture.
- **`fit.ts` and `npm run play` need a GPU-backed Chrome** (the default
  headless one on this Mac); with SwiftShader the splats do not draw.
- **What chapters 1–3 cost** is in the ledger (`npm run costs`). With the
  method settled, a chapter of three rooms is about three full worlds
  (≈ US$3.80) plus a few pictures.

## Not there yet

A splat world carries the picture's own light, so the night look is a grade
over it; real lights and close-ups of single objects would need those objects
as meshes. A cut-out character does not move.
