# A room from its picture, without a world vendor

Builds the 3D room the reader shows from the scene's own picture, with Gemini
(already the series' painter) and an open depth model run on this Mac, in
place of World Labs Marble, whose API stops on 8 January 2027. The room is a
textured mesh the reader loads as it loads a splat world.

Chapter 3's ten rooms are built with it. The first one, 207 (`habitacion`) of
chapter 1, was set beside its Marble world; what that showed is under "What
room 207 showed". The published room 207 is still Marble's. A room can be tried
first as a preview (`IF_WORLDS_PREVIEW`, in the package's `OPERATIONS.md`).

## Why it can be simple

The reader never walks. The camera stays where the picture was taken, turns
within `bounds`, and moves 12 % of the way towards a hotspot. So:

- **Turning is the picture.** From a fixed point every view is a re-projection
  of what was painted: the room looks exactly as sharp, and as much in the
  series' style, as its pictures. Depth plays no part.
- **Depth only matters for the 12 %**, and for placing the hotspots.
- **The camera is known**, because we lay the picture out ourselves. No
  `fit.ts`, no separate collider: the stories build casts the hotspots onto
  the mesh the room is drawn from.

## One command

```bash
python3 room.py habitacion --things "the bed, the chair, the desk"          # prints what it would ask
python3 room.py habitacion --things "the bed, the chair, the desk" --pay    # paints, one view at a time
```

`room.py` reads the scene from the series linked at `stories/samantha` (its
picture, its hotspots, and the camera `3d/worlds.json` has for it; a scene
with no fitted world takes `--fov-y` and `--pitch`), and goes through:

```
scene picture ─ start ─▶ front ─ paint ─▶ wide · left · right · up · wide-empty
                                          each one looked at: keep it, or paint it again
              every view ─ depth ─▶ depth maps ─ build ─▶ NAME-mesh.glb · NAME-mesh-light.glb
```

| Step | Module | Cost for a room |
|---|---|---|
| Trim the frame, write the first view | `start.py` | free |
| A square 90° view around the picture, one turned 40° each way, one turned up | `paint.py widen` | ≈ US$0.10 and 16 s each |
| The wide view without its furniture | `paint.py empty` | ≈ US$0.10, 16 s |
| Depth for every picture | `depth.py` | free, ≈ 30 s a picture on an M1 (CPU) |
| Merge, mesh, hotspots | `build.py` | free, ≈ 15 s |
| Look at it, shoot it | `compare.html`, `shots.py` | free |

**Every painted view is a candidate until someone has looked at it.** Gemini
sometimes paints what the room does not have: a corner and a recess on a flat
wall, a second lamp, and once the whole room a second time above itself.
After each view `room.py` shows `<view>-review.jpg` — what was sent beside
what came back — and asks. Without a terminal it stops and names the file;
run it again with `--accept VIEW` to keep the view, or with `--retry VIEW
--pay` (and `--note "…"`, a sentence added to the prompt) to paint it again.
A view painted again does not repaint the ones laid out from it: retry those
too if the change shows in them.

Each module also runs by itself (`python3 paint.py widen …`, `depth.py`,
`build.py`): its docstring is its contract.

## How a room is built

A view (`view.py`) is a picture and the camera that sees it; every view of a
room shares the camera's position.

- **Painting.** `paint.py widen` lays the views it is given into a new one,
  leaves the unknown part flat green and asks Gemini to finish it; the known
  pixels are put back over the answer, so only the new part is Gemini's. For
  the view turned up (`--ceiling`) the unknown part goes as a blur of the
  ceiling around it: from green, Gemini painted a second room there three
  times in three.
- **Tone.** Gemini gives the known part back a little lighter or darker, and
  paints the rest to match. The painted part is shifted back by what the known
  part moved, so no frame shows where the scene's picture ends.
- **Outdoors.** `--outdoors`, on every run of that room, asks for ground,
  walls and open sky, and puts what has no depth at a fixed far distance: it
  is the sky, not a hole to continue. Nothing is placed further than it.
- **In the dark.** A picture that fades to black at its edges is taken for a
  picture hung in a bigger room. Its other views need no painting: the edges
  continued and faded to black, as for `epilogo`.
- **Merging.** `build.py` merges the views on a grid of angles (the atlas),
  the scene's own picture first, and scales each view's depth to agree with
  the ones before it. The atlas reaches a little past `bounds` and as high
  and low as the reader's camera tilts on its narrowest screen; what no view
  reaches inside that is continued, softened, from the nearest painted part,
  so no screen shows a hole.
- **Outlines.** A depth map's outlines run a pixel or two off the picture's.
  Near a jump in depth each pixel is given to the nearer or the further
  surface by its colour, so a bed rail's depth ends where the rail does.
- **The mesh.** Triangles 0.3° apart over the atlas. One that spans two
  surfaces is drawn at the nearer one, so a thin thing keeps its outline when
  the camera moves; what it uncovers is the furniture-less picture (relit to
  the furnished room's shadows, and with the things it kept, a hanging lamp,
  taken out) where that lies right behind, else the same triangle stretched.
- **The file.** A binary glTF with the picture embedded: float positions,
  16-bit texture coordinates, and the triangles in primitives small enough
  for 16-bit indices. `src/app/glb.ts` reads exactly this and nothing more
  general. `NAME-mesh-light.glb` is the same room three times coarser with
  half the picture, shown first.

## Where the files go

Everything is written to the worlds folder, outside the repository: the
environment variable `IF_WORLDS_DIR` or, without it,
`…/game-assets/interactive-fiction` in the Google Drive synced on this Mac
(the same folder the stories build reads; Marble's worlds are beside these,
in `marble-worlds/`).

```
own-worlds/
├── worlds.json                       every built room, as the stories build reads it
└── <scene>/
    ├── <scene>-mesh.glb              the room the reader draws
    ├── <scene>-mesh-light.glb        shown first
    ├── <scene>-atlas.jpg             every view merged, to look at
    ├── <scene>-room.json             the room for compare.html and shots.py
    └── views/                        front, wide, left, right, up, wide-empty: picture and JSON,
                                      what was sent, the review sheets, review.json
```

- **The painted views cost money: they are kept.** Depth maps are free to
  compute again and are deleted once the room is built (`--keep-depth` keeps
  them, for building again with other settings).
- **Nothing derived from the author's art is committed**: no picture, room,
  depth map, screenshot or art-bible text.
- `own-worlds/worlds.json` holds each room's entry (`mesh`, `crop`, `fovY`,
  `pitch`, `bounds`). `IF_WORLDS_PREVIEW=own` shows those rooms in a build in
  place of the series' own; a room becomes the scene's world when its entry
  is copied into the author's `web/3d/worlds.json`.

## Paying

Nothing is painted without `--pay`: the request is printed instead. It pays
with the package's Gemini key, read from the macOS Keychain (the package's
`OPERATIONS.md`, "Art for the scenes"), and never prints or writes it. Every paid call is appended to the
package's cost ledger (`costs/ledger.jsonl` in the worlds folder; the
package's `OPERATIONS.md`, "Costs") with Gemini's token counts and its price
from `prices.json`, under the series, the scene and its chapter; a call that
would take what the ledger holds for that room past `--max-usd` (default 2)
is refused. A call is about US$0.10: the fifteen of room 207 came to US$1.54.

## Setup

Python 3.12 in a throwaway venv (about 1.1 GB, plus 0.4 GB of weights in
`HF_HOME`), anywhere outside the repository:

```bash
python3.12 -m venv venv
venv/bin/pip3 install torch==2.15.0 torchvision==0.29.2 numpy==2.5.5 opencv-python-headless==5.1.0.95 \
  scipy==1.18.1 huggingface-hub==2.5.0 trimesh==5.2.2 pillow==13.0.0 playwright==1.65.3 click tqdm requests
venv/bin/pip3 install "utils3d_moge @ git+https://github.com/EasternJournalist/utils3d-moge.git@62f09d58509485564e24d5d9f6aac9ee9ebc0c37"
venv/bin/pip3 install --no-deps "moge @ git+https://github.com/microsoft/MoGe.git@74fbce054ebed49800de42d0ad0e83495065719a"
```

Those are the versions room 207 was built with. `--no-deps` leaves out what
MoGe's newer models and its demo need (a sparse convolution library, Gradio);
the MoGe-2 model used here runs without them. `shots.py` drives the installed
Google Chrome (`channel="chrome"`, with the GPU) and the package's
`node_modules` for Vite and three.js. These packages are not in the
repository's lock: nothing deployed imports them, and the venv can be deleted
between rooms.

## Licences

| Piece | Licence | Source |
|---|---|---|
| MoGe code | MIT (its bundled DINOv2 code: Apache-2.0) | <https://github.com/microsoft/MoGe> |
| MoGe-2 weights, `microsoft/moge-2-vitb-normal` | CC BY-NC-SA 4.0: non-commercial use only | <https://huggingface.co/microsoft/moge-2-vitb-normal> |
| Gemini pictures | the Gemini API terms the series' art already runs under | — |

The weights moved from `Ruicheng/moge-2-vitb-normal` (MIT, now emptied) to
Microsoft's organisation under a non-commercial licence. The series' site is
free and carries no ads, so the rooms are built with them; a site that earns
money needs the fallback, Depth Anything V2 Small, which is Apache-2.0
(<https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf>; its Base
and Large weights are non-commercial) and gives no field of view of its own.

## What room 207 showed

Shot with `shots.py` at the reader's poses (`compare.ts` repeats `room3d.ts`'s
field of view, bounds and dolly; not its night grade or grain) at 1280×720, at
a phone's 844×390 and at 4:3, against Marble's 500k world; and once in the
built reader itself, under its response headers, at 844×390.

| | Marble 500k | Ours, mesh |
|---|---|---|
| File | 7.2 MiB, light 1.2 MiB | 7.8 MiB (455 k triangles), light 1.4 MiB |
| Head-on | sharp, relit: brighter and redder than the picture | the picture itself, sharp |
| Edges of the bounds | invented wall, coherent | Gemini's wall, coherent, no seam seen |
| Looking fully up, also at 4:3 | ceiling | ceiling: the view turned up |
| Looking fully down | floor | floor; past 55° down, which only a screen held upright reaches, the floor continued as a soft blur |
| Dolly to a hotspot | clean | thin things keep their outline; a little of what is behind them is wrong (below) |
| Hotspots | 5 of 6 on the collider; the window's ray missed it | 6 of 6, cast onto the mesh; the four the opening passage shows sit within a pixel of Marble's on screen |

- **On a phone held sideways the two are hard to tell apart head-on and
  turning.** Ours is the picture, so it is a little softer in contrast than
  Marble's relit room and truer to the art.
- **The dolly is where Marble is still cleaner.** Our bed rails and chair legs
  now stay whole, where the first mesh smeared them into the floor; but
  between the rails of the bed's foot, where a mattress and not the empty room
  lies behind, small patches are stretched, and a faint trace stays beside
  the hanging bulb. At a phone's size these are a few pixels.
- **Hotspots agree with Marble's.** The five its collider catches are
  0.83–0.88 times as far in ours: one scale, which a proportional dolly does
  not see.
- **Field of view.** Left to itself MoGe reads the picture as 38° tall where
  Marble's fit found 47°. The room is built with the scene's 47° so `bounds`
  and the poses mean the same angles.
- **Time and money.** About 5 minutes of machine time and US$0.51 a room when
  every picture is right first time (five calls). Room 207 took fifteen calls
  in all, US$1.54: eleven while the method was found, and four for the view
  turned up, three of them thrown away at the review.

## What breaks

- **A thing in front of a thing in front of the room** (rails before a
  mattress): the furniture-less picture is only right for what stands
  directly before the empty room. Elsewhere the mesh stretches, as it always
  did.
- **Gemini's side views vary.** The wall left of room 207's picture came back
  with an invented corner three times in four. Every view has to be looked
  at, which is what the review step is for.
- **A thick untrusted border costs a redo.** Distrusting 3 % of the picture's
  edge hid the bulb's cord and Gemini painted another lamp; 0.8 % (`start.py
  --inset`) does not.
- **Glass**: the barred window held, because the model read it as part of the
  wall. A mirror is untested.
- **People** are untested; the reader's cut-outs (`figures`) should work as
  they do in a splat world, since the camera is the same and they are cast
  onto the same mesh.
- **A real phone** has not held one of these rooms yet: 455 k triangles and a
  3,512 × 3,626 texture are well inside what WebGL2 phones draw, but that is
  arithmetic, not a measurement.

## Files

| File | What it is |
|---|---|
| `room.py` | One command per room: the steps in order, each painted view reviewed |
| `view.py` | A view and its camera; the angles and axes everything shares |
| `folders.py` | The worlds folder, a room's folder in it, `own-worlds/worlds.json` |
| `start.py` | The scene's picture → the first view |
| `paint.py` | Gemini: `widen` and `empty`, the review sheet and the spending cap |
| `ledger.py` | The package's cost ledger and price table, as `scripts/ledger.ts` writes and reads them; standard library only |
| `depth.py` | MoGe-2 depth for each view |
| `build.py` | Views → atlas → the two meshes, hotspot anchors, room files; splats with `--splats N` |
| `spz.py` | SPZ version 2 reader and writer (checked against Marble's files), for `--splats` |
| `compare.html`, `compare.ts`, `vite.config.ts` | One room at the reader's poses; `?room=<room file>` |
| `shots.py` | Headless Chrome screenshots of rooms at the same poses, tilted too with `--tilt` |

A room file is JSON beside the world: `name`, `splats` or `mesh` (paths
relative to the room file), `fovY`, `pitch`, `crop`, `aspect`, `bounds`,
`hotspots`, and either `anchors` (three.js axes) or a `collider` mesh to cast
the hotspots onto, as for a Marble world.

**Splats** (`--splats N`) are the same room as Gaussian splats in Marble's
layout. Splat for splat Marble's are better — it takes 1.5 M of ours
(10.7 MiB) to come close to its 500 k — so the mesh is what the reader gets.
