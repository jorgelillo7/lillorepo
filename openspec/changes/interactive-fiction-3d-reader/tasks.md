# Tasks

Outcomes, not a plan (the plan is written in `.claude/plans/` against this proposal).

- [ ] The package's build is the 3D reader, at the main Worker's paths (`stories/library.json`, `stories/<series>/<chapter>.json`)
- [ ] Worlds, `worlds.json` and cut-outs read from the author's `web/3d/`, checked and baked by the stories build; a series without them still builds
- [ ] A 2D save resumes in the 3D reader: same keys, same shape, undo steps kept
- [ ] Undo, restart, the menu at any time, the typed end code, links to a chapter, the rewritten-chapter notice
- [ ] Status sheet with the inventory; documents on their own sheet
- [ ] The end of a chapter: code, "Tu camino", share, next chapter
- [ ] Still picture and text choices without WebGL2, on a failed world and on a lost context
- [ ] Keyboard and focus: arrow keys, named buttons, modal dialogs, each passage focused and announced
- [ ] Headers allow WebAssembly and the renderer's workers, checked against a real run
- [ ] CI typechecks, tests and plays the 3D reader; `play` fails when a scene with a world is not shown in 3D on a machine that can
- [ ] The 2D pages, their styles, tests and spec scenarios are removed; the draft's package, lockfile and Worker configuration too
- [ ] A published chapter with a scene that has no world stops the build
- [ ] README, OPERATIONS, the `scene-3d` skill and the release notes describe one reader
- [ ] Light worlds first, then full (needs `-100k.spz` files in the author's repository)
- [ ] The main URL switched and the preview Worker deleted (the owner's)

Tests, by exact name:

`tests/rooms3d.test.ts`
- [ ] `a scene with a world is shown as its room where WebGL2 runs`
- [ ] `without WebGL2 a scene is its picture, and every choice stays in the text`
- [ ] `a world that fails to load, or a lost graphics context, turns the rest of the visit to pictures`
- [ ] `a hand-placed world shows only the hotspots placed in it; the rest stay in the text`
- [ ] `only the room on screen and the rooms one choice away are kept`
- [ ] `the arrow keys turn the view a step at a time, within the room's bounds`
- [ ] `a room shows at its light quality first and sharpens when the full one arrives`
- [ ] `a slow connection or data saving keeps the light quality, with one notice`

`tests/worlds.test.ts`
- [ ] `a world file is named by its content: the same bytes the same name, other bytes another`
- [ ] `the page gets a world's camera and splats, never its collider, cut-out rectangles or hand-placed fractions`
- [ ] `a baked place keeps a tenth of a millimetre`
- [ ] `a world naming a missing scene, a missing file, a file over 25 MiB or a cut-out without a rectangle is an error`
- [ ] `a published chapter with a scene that has no world is named`

`tests/saves.test.ts`
- [ ] `a game saved by the 2D reader resumes at its passage, with its undo steps`
- [ ] `the 2D reader's codes, discoveries and last chapter are read as they are`
- [ ] `a move adds a step to the 2D reader's history instead of replacing it`

`tests/page.test.ts`
- [ ] `every control of the page has a name, and the sound switch says whether it is pressed`
- [ ] `a link to a chapter opens that chapter, and anything else the title`

`tests/headers.test.ts`
- [ ] `the policy denies by default and allows only this origin, plus what the 3D renderer needs to compile and run its workers`
- [ ] `world files and hashed assets are cached for a year, and nothing else is`
