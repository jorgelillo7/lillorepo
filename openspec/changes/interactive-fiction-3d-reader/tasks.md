# Tasks

Outcomes, not a plan. The spec deltas are folded into `openspec/specs/interactive_fiction/`
(`rooms3d` is new); this folder goes once the open item below is done.

- [x] The package's build is the 3D reader, at the main Worker's paths (`stories/library.json`, `stories/<series>/<chapter>.json`)
- [x] Worlds, `worlds.json` and cut-outs read from the author's `web/3d/`, checked and baked by the stories build; a series without them still builds
- [x] A 2D save resumes in the 3D reader: same keys, same shape, undo steps kept
- [x] Undo, restart, the menu at any time, the typed end code, links to a chapter, the rewritten-chapter notice
- [x] Status sheet with the inventory; documents on their own sheet
- [x] The end of a chapter: code, "Tu camino", share, next chapter
- [x] Still picture and text choices without WebGL2, on a failed world and on a lost context
- [x] Keyboard and focus: arrow keys, named buttons, modal dialogs, each passage focused and announced
- [x] Headers allow WebAssembly and the renderer's workers, checked against a real run
- [x] CI typechecks, tests and plays the 3D reader; `play` fails when a scene with a world is not shown in 3D on a machine that can
- [x] The 2D pages, their styles, tests and spec scenarios are removed; the draft's package, lockfile and Worker configuration too
- [x] A published chapter with a scene that has no world stops the build
- [x] README, OPERATIONS, the `scene-3d` skill and the release notes describe one reader
- [x] Light worlds first, then full, with the full one alone where there is no light file
- [x] World binaries read from the worlds folder (`IF_WORLDS_DIR`, the owner's Drive by default); `experiments/draft3d/` retired, its tools in `tools/worlds/`
- [ ] The main URL switched and the preview Worker deleted (the owner's)

Tests, by exact name:

`tests/rooms3d.test.ts`
- [x] `a scene with a world is shown as its room where WebGL2 runs`
- [x] `without WebGL2 a scene is its picture, and every choice stays in the text`
- [x] `a world that fails to load, or a lost graphics context, turns the rest of the visit to pictures`
- [x] `a hand-placed world shows only the hotspots placed in it; the rest stay in the text`
- [x] `only the room on screen and the rooms one choice away are kept`
- [x] `the arrow keys turn the view a step at a time, within the room's bounds`
- [x] `a room shows at its light quality first and sharpens when the full one arrives`
- [x] `a slow connection or data saving keeps the light quality, with one notice`
- [x] `a world with no light file loads its full one, whatever the connection`

`tests/worlds.test.ts`
- [x] `a world file is named by its content: the same bytes the same name, other bytes another`
- [x] `the page gets a world's camera and splats, never its collider, cut-out rectangles or hand-placed fractions`
- [x] `a baked place keeps a tenth of a millimetre`
- [x] `a world naming a missing scene, a missing file, a file over 25 MiB or a cut-out without a rectangle is an error`
- [x] `a published chapter with a scene that has no world is named`

`tests/saves.test.ts`
- [x] `a game saved by the 2D reader resumes at its passage, with its undo steps`
- [x] `the 2D reader's codes, discoveries and last chapter are read as they are`
- [x] `a move adds a step to the 2D reader's history instead of replacing it`

`tests/page.test.ts`
- [x] `every control of the page has a name, and the sound switch says whether it is pressed`
- [x] `a link to a chapter opens that chapter, and anything else the title`

`tests/headers.test.ts`
- [x] `the policy denies by default and allows only this origin, plus what the 3D renderer needs to compile and run its workers`
- [x] `world files and hashed assets are cached for a year, and nothing else is`
