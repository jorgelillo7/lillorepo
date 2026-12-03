# A room from its picture, without a world vendor

A spike: build the 3D room the draft shows from the scene's own picture, with
Gemini (already the series' painter) and an open depth model run on this Mac,
instead of World Labs Marble. It was tried on one room, 207 (`habitacion`), and
compared with that room's Marble world at the draft's own poses. Nothing here
is wired into the draft or the reader.

## Why it can be simple

The draft never walks. The camera stays where the picture was taken, turns
within `bounds`, and moves 12 % of the way towards a hotspot. So:

- **Turning is the picture.** From a fixed point every view is a re-projection
  of what was painted: the room looks exactly as sharp, and as much in the
  series' style, as its pictures. Depth plays no part.
- **Depth only matters for the 12 %**, and for placing the hotspots.
- **The camera is known**, because we lay the picture out ourselves. The
  hotspots are cast through the depth the room is built from: no `fit.ts`, no
  collider mesh.

## The flow

```
scene picture ─ start.py ─▶ front view ─ paint.py widen ─▶ wide, left, right views
                                         paint.py empty ─▶ the room without furniture
              all views ─ depth.py ─▶ depth ─ build.py ─▶ NAME.spz · NAME.glb · anchors
```

| Step | Tool | Cost for room 207 |
|---|---|---|
| Trim the frame, write the first view | `start.py` | free |
| A square 90° view around the picture, then one turned 40° each way | `paint.py widen` | ≈ US$0.12 and 16 s each |
| The wide view without its furniture | `paint.py empty` | ≈ US$0.12, 16 s |
| Depth for every picture | `depth.py` | free, ≈ 30 s a picture on an M1 (CPU) |
| Merge, splats, mesh, hotspots | `build.py` | free, ≈ 10 s |
| Look at it, shoot it | `compare.html`, `shots.py` | free |

A view (`view.py`) is a picture and the camera that sees it; every view of a
room shares the camera's position. `paint.py widen` lays the views it is given
into a new one, leaves the unknown part flat green and asks Gemini to finish
it; the known pixels are put back over the answer, so only the new part is
Gemini's. All of room 207's answers came back aligned with what was sent to
within 0.1 px. `build.py` merges the views on a grid of angles (the atlas),
scales each view's depth to agree with the ones before it, and samples the
atlas into splats and into a mesh.

```bash
python3 start.py <art-originals>/habitacion.jpg --scene scene.json --out views
python3 paint.py widen wide  --yaw 0   --pitch -10 --fov-y 90 views/front.json --style art-bible.json --pay
python3 paint.py widen left  --yaw 40  --pitch -10 --fov-y 90 views/front.json views/wide.json --style … --pay
python3 paint.py widen right --yaw -40 --pitch -10 --fov-y 90 views/front.json views/wide.json --style … --pay
python3 paint.py empty views/wide.json --things "the bed, the chair, the desk" --style … --pay
python3 depth.py views/front.json views/wide.json views/left.json views/right.json
python3 build.py --scene scene.json --name habitacion views/front.json views/wide.json views/left.json views/right.json
python3 shots.py --out shots --room own=<worlds>/habitacion/habitacion-splats.json --dolly Cama
```

`scene.json` is the scene's `fovY`, `pitch`, `crop` and `bounds` from
`worlds.json` with its `aspect` and `hotspots` from the scene file. Each tool's
docstring is its contract.

## Where the files go

- **Built worlds** go to `<worlds>/NAME/`, outside the repository: they are
  large and derive from the author's art. `<worlds>` is the environment
  variable `IF_WORLDS_DIR`; without it, `build.py` uses
  `…/game-assets/interactive-fiction/own-worlds` in the Google Drive synced on
  this Mac (the Marble worlds are beside it, in `marble-worlds/<scene>/`).
  `build.py --out DIR` overrides both.
- **Views** (pictures, their JSON, depth, the green pictures sent and Gemini's
  raw answers) are working files: keep them in a scratch folder. The painted
  pictures cost money, so copy `*.png`, `*.json` and `ledger.jsonl` beside the
  world when the room is right (room 207's are in `own-worlds/habitacion/views/`);
  depth is free to compute again.
- **Nothing derived from the author's art is committed**: no picture, world,
  depth map, screenshot or art-bible text.

## Paying

`paint.py` prints the request and stops; `--pay` makes the call. It needs
`GEMINI_API_KEY` in the shell (the package's `OPERATIONS.md`, "Art for
point-and-click") and never writes it. Every paid call is appended to
`ledger.jsonl` beside the views with Gemini's token counts, and a call that
would take the ledger past `--max-usd` (default 2) is refused. The US$0.12 a
call is the figure the package measured for a 2K image, not one read from a
bill.

## Setup

Python 3.12 in a throwaway venv (about 1.1 GB, plus 0.4 GB of weights in
`HF_HOME`):

```bash
python3.12 -m venv venv
venv/bin/pip3 install torch==2.15.0 torchvision==0.29.2 numpy==2.5.5 opencv-python-headless==5.1.0.95 \
  scipy==1.18.1 huggingface-hub==2.5.0 trimesh==5.2.2 pillow==13.0.0 playwright==1.65.3 click tqdm requests
venv/bin/pip3 install "utils3d_moge @ git+https://github.com/EasternJournalist/utils3d-moge.git@62f09d58509485564e24d5d9f6aac9ee9ebc0c37"
venv/bin/pip3 install --no-deps "moge @ git+https://github.com/microsoft/MoGe.git@74fbce054ebed49800de42d0ad0e83495065719a"
```

Those are the versions the spike ran with.

`--no-deps` leaves out what MoGe's newer models and its demo need (a sparse
convolution library, Gradio); the MoGe-2 model used here runs without them.
`shots.py` drives the installed Google Chrome (`channel="chrome"`, with the
GPU: splats do not draw without one) and the draft's `node_modules` for Vite,
three.js and Spark. These packages are not in the repository's lock: nothing
deployed imports them.

## Licences

| Piece | Licence | Source |
|---|---|---|
| MoGe code | MIT (its bundled DINOv2 code: Apache-2.0) | <https://github.com/microsoft/MoGe> |
| MoGe-2 weights, `Ruicheng/moge-2-vitb-normal` | MIT (the checkpoint's `license` field) | <https://huggingface.co/Ruicheng/moge-2-vitb-normal> |
| Gemini pictures | the Gemini API terms the series' art already runs under | — |

No territory or research-only restriction on either, so a public site run from
Spain is fine. The fallback, Depth Anything V2 Small, is Apache-2.0
(<https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf>); its Base
and Large weights are non-commercial. It was not needed: MoGe-2 ran on the
8 GB M1.

## What room 207 showed

Shot at 1280×720 with the draft's camera rules (`compare.ts` repeats
`main.ts`'s field of view, bounds and dolly; not its night grade, grain or
cut-outs), against Marble's 500k world (7.2 MiB):

| | Marble 500k | Ours, splats | Ours, mesh |
|---|---|---|---|
| File | 7.2 MiB | 10.7 MiB (1.5 M splats; 500 k is 3.4 MiB) | 7.3 MiB |
| Loads in the draft | yes | should, untried: same SPZ layout and axes, and the GLB serves as `collider` | no: the draft loads splats only |
| Head-on | sharp, relit: brighter and redder than the picture | the picture itself, a little soft | the picture itself, sharp |
| Edges of the bounds | invented wall, coherent | Gemini's wall, coherent; no seam seen in the shots | same, sharper |
| Edges, looking fully up | ceiling | a black strip along the top: thin at 16:9, a wedge a fifth of the height at 4:3 | same |
| Edges, looking fully down | floor | floor; a notch of black at the very bottom | same |
| Dolly to a hotspot | clean | outlines of thin things (bed rails, chair legs) fray into dots | thin things smear into what is behind |
| Hotspots | 5 of 6 on the collider; the window's ray missed it | 6 of 6, by construction | same |

- **Splat for splat, Marble's are better.** At 500 k ours is plainly blurred
  where Marble's 500 k is sharp: Marble places flat, stretched splats where
  the detail is, ours are round and evenly spread. It takes 1.5 M of ours to
  come close, and the mesh to match it.
- **The mesh works as the draft's collider.** Casting the hotspots onto
  `NAME.glb` the way `bake.ts` does gives the same places as `build.py`'s own
  for four of six, and 16–18 cm nearer for the bed and the desk, where the
  single ray lands on a rail or the desk's edge. Loading the room in the draft
  itself was not tried.

- **Hotspots agree with Marble's.** The five that Marble's collider caught sit
  0.83–0.88 times as far in ours: one scale, which a proportional dolly does
  not see. The dolly frames match Marble's.
- **Field of view.** Left to itself MoGe reads the picture as 38° tall where
  Marble's fit found 47°. The room is built with 47° so `bounds` and the poses
  mean the same angles; from the origin the choice changes nothing, and the
  dolly looked right with it.
- **Time and money.** About 4 minutes of machine time and US$0.48 a room when
  every picture is right first time. Room 207 took 11 calls, US$1.32, because
  of the two points below.
- **Gemini's side views vary.** Asked for the wall left of the picture, it
  painted a corner and a recess three times in four and a flat wall once; a
  note asking for the flat wall did not settle it. None added a door or
  furniture, but every side view has to be looked at, as Marble's edges have
  to be. The right-hand view folded its wall once at a 60° turn and was clean
  at 40°, where half the view is known instead of a third.
- **A thick untrusted border costs a redo.** The first try distrusted 3 % of
  the picture's edge; that hid the bulb's cord, Gemini painted another lamp on
  the ceiling, and all four pictures had to be painted again with 0.8 %.

## What breaks

- **Thin things in front of far things** (rails, chair legs, window bars):
  depth is computed at 1,400 px and its outlines are a pixel or two off the
  picture's, so on a dolly a rail leaves its colour on the floor behind and
  takes some floor with it. Marble's room is cleaner here. The furniture-less
  picture fills what a dolly uncovers, but with the floor as it looks with no
  bed over it: lighter than the shadow that should be there.
- **The mesh is one sheet**: it stretches from a thing to the wall behind it.
  Cutting it there was tried and looked worse at this grid (0.3°): the cuts are
  wider than the rails.
- **Looking up**: the views reach 35° above the horizon, a few degrees
  short of what the draft's tilt shows at the edges of the bounds, and well
  short on a 4:3 screen. One more view, turned up, or a smaller tilt for these
  rooms.
- **A thing hanging in mid-air** (the bulb): on a dolly that passes it, it
  tears and leaves a black hole, because the furniture-less picture still has
  it. Remove it in `paint.py empty --things` too.
- **Glass**: the barred window held, because the model read it as part of the
  wall. A mirror is untested.
- **People** are untested; the draft's cut-outs (`figures`) should work as
  they do now, since the camera is the same.
- **1.5 M splats on a phone** were not measured. If that is too many, the mesh
  is the cheaper thing to draw.

## To make it the generator for a chapter

About ten rooms: US$5–10 of Gemini and under an hour of machine time. The work
is elsewhere:

1. Load one of these rooms in the draft itself, on a phone: 1.5 M splats
   there is the open question.
2. Teach the draft to load a mesh (`GLTFLoader`, an unlit material — the
   comparison page does it in a dozen lines), or accept the splats as they
   are, which need no change.
3. Write `anchors` into the served `worlds.json` from `build.py` instead of
   `bake.ts` casting onto a collider, and drop `fit.ts` for these rooms.
4. One command per room instead of eight, with the views it paints shown for
   a yes or a retry before depth runs.
5. Sharper outlines: depth at the picture's full size, or the outline taken
   from the picture rather than from the depth. And a view turned up, for the
   ceiling.
6. A lock for the Python side, if it stops being a throwaway venv.

## Files

| File | What it is |
|---|---|
| `view.py` | A view and its camera; the angles and axes everything shares |
| `start.py` | The scene's picture → the first view |
| `paint.py` | Gemini: `widen` and `empty`, the ledger and the spending cap |
| `depth.py` | MoGe-2 depth for each view |
| `build.py` | Views → atlas → `NAME.spz`, `NAME.glb`, hotspot anchors, room files |
| `spz.py` | SPZ version 2 reader and writer (checked against Marble's files) |
| `compare.html`, `compare.ts`, `vite.config.ts` | One room at the draft's poses; `?room=<room file>` |
| `shots.py` | Headless Chrome screenshots of rooms at the same poses, tilted too with `--tilt` |

A room file is JSON beside the world: `name`, `splats` or `mesh` (paths
relative to the room file), `fovY`, `pitch`, `crop`, `aspect`, `bounds`,
`hotspots`, and either `anchors` (three.js axes) or a `collider` mesh to cast
the hotspots onto, as for a Marble world.
