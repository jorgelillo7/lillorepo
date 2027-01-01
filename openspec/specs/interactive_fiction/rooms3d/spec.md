# Capability: rooms3d

The story is played in 3D: each scene of a chapter is a room — a world grown
from the scene's picture, as Gaussian splats or as a textured mesh — that the
reader looks around, with the passage's choices on the things in it. This capability is the rooms
themselves: how a scene is shown, what happens where 3D cannot run, what a
phone holds and downloads, how the room is operated without a pointer, and
what the build checks and serves of a series' worlds.

- **Source:** `packages/interactive_fiction/src/app/rooms.ts` (the decisions,
  pure), `packages/interactive_fiction/src/app/room3d.ts` (three.js + Spark),
  `packages/interactive_fiction/src/app/glb.ts` (a mesh room's file),
  `packages/interactive_fiction/src/app/main.ts`,
  `packages/interactive_fiction/scripts/worlds.ts`, `bake.ts`,
  `room-geometry.ts`; the tools that make a world in
  `packages/interactive_fiction/tools/worlds/`
- **Verified by:** `packages/interactive_fiction/tests/rooms3d.test.ts`,
  `packages/interactive_fiction/tests/worlds.test.ts`; the rooms on screen by
  `npm run play`, which plays every ending in a Chrome with a GPU and fails
  when a scene with a world is shown as its picture
- **Procedure:** `packages/interactive_fiction/.claude/skills/scene-3d/SKILL.md`

---

### Requirement: A passage's scene is its room in 3D

The owner and the author chose the 3D rooms as the way the story is played,
and two readers of one story drift apart. Where WebGL2 runs, the reader SHALL
show a passage's scene as its room's world — fitted to the scene's picture,
its hotspots where the build cast them onto the world, turning only within the
world's bounds, its characters laid in as cut-outs. Touching a thing in the
room SHALL move the view towards it and list the choices it holds. A world
whose hotspots were placed by hand SHALL show only those; any other choice of
the passage stays in the text.

#### Scenario: a device that can run 3D
- **WHEN** a scene with a world is shown on a device with WebGL2
- **THEN** it is shown as its room, and its hotspots sit on their objects
- *Verifies:* `rooms3d.test.ts: a scene with a world is shown as its room where WebGL2 runs`

#### Scenario: a world with hand-placed hotspots
- **WHEN** a world lists the hotspots placed in it by hand
- **THEN** only those are shown in the room, and the passage's other choices are links in the text
- *Verifies:* `rooms3d.test.ts: a hand-placed world shows only the hotspots placed in it; the rest stay in the text`

### Requirement: Where 3D cannot run, the scene is its picture and the choices are text

A reader on a device without WebGL2, on a connection that drops a world, or
whose system takes the graphics context away must still be able to read on,
and a reader with a saved game must not be locked out of it. In each of those
cases the reader SHALL show the scene's still picture with the passage's text,
and every choice as a link in the text; it SHALL NOT show clickable areas on
the picture, an error, or a black screen. A visit that has fallen back SHALL
stay on pictures until the page is reloaded, and SHALL say once that it did.
The 3D renderer SHALL be fetched only after the device has shown it can run
it.

#### Scenario: no WebGL2
- **WHEN** the device has no WebGL2
- **THEN** every scene is its picture, every choice is in the text, and the renderer is never fetched
- *Verifies:* `rooms3d.test.ts: without WebGL2 a scene is its picture, and every choice stays in the text`

#### Scenario: a world that fails, or a context that is lost
- **WHEN** a world fails to download, or the graphics context is lost
- **THEN** that scene and the ones after it are pictures, and the chapter plays on
- *Verifies:* `rooms3d.test.ts: a world that fails to load, or a lost graphics context, turns the rest of the visit to pictures`

### Requirement: A phone holds one room and its neighbours

A room is about 7.5 MB and a chapter 50–90 MB; a dozen worlds do not fit in a
phone's memory. The reader SHALL keep only the room on screen and the rooms
one choice away, downloading those ahead and freeing every other.

#### Scenario: a long chapter
- **WHEN** the reader moves through a chapter's rooms
- **THEN** at most the current room and its neighbours are held
- *Verifies:* `rooms3d.test.ts: only the room on screen and the rooms one choice away are kept`

### Requirement: A room shows light first, then sharp

The first thing a reader sees should not wait for 7.5 MB. A world MAY be
published at a light quality (100k splats, or a coarser mesh) beside its full
one (500k, or the mesh): the file its entry names, else the one named like
its splats at 100k or like its mesh with `-mesh-light`, when it exists. The reader SHALL then show the light one as soon as it arrives and
replace it with the full one when that has downloaded; with a slow connection
or the browser's data saving on, it SHALL keep the light one and say so once
per visit. A world with no light file, or whose light file fails to load,
SHALL load its full one.

#### Scenario: a normal connection
- **WHEN** a room is opened
- **THEN** it appears at its light quality and sharpens without a cut
- *Verifies:* `rooms3d.test.ts: a room shows at its light quality first and sharpens when the full one arrives`

#### Scenario: a slow connection
- **WHEN** the connection reports as slow, or data saving is on
- **THEN** rooms stay at the light quality, with one notice
- *Verifies:* `rooms3d.test.ts: a slow connection or data saving keeps the light quality, with one notice`

#### Scenario: a world without a light file
- **WHEN** a world has no light file
- **THEN** its full one is the only file loaded, on any connection
- *Verifies:* `rooms3d.test.ts: a world with no light file loads its full one, whatever the connection`,
  `worlds.test.ts: a world's light splats are the file it names, else its splats' name at 100k, and are served only when there`

### Requirement: A room is drawn from splats or from a mesh, chosen per scene

World Labs' API, which grows the splat worlds, stops on 8 January 2027, and a
room built from the same picture by `tools/worlds/own` is a textured mesh. A
world's entry SHALL name its splats with a collider, or one mesh, never both
and never neither; the build SHALL name each such entry. A mesh room SHALL
behave as a splat room does in everything this capability requires: its
hotspots and cut-outs cast at build — onto the mesh it is drawn from, when it
names no other collider — its light file shown first, its download reported,
its memory freed with its room, and the fall back to pictures when it fails.
The page SHALL read the mesh and decode its embedded picture from the file's
own bytes, so the site's Content-Security-Policy needs no `blob:` source; a
file that is not such a mesh SHALL be refused, which is a room that failed.

#### Scenario: a scene whose world is a mesh
- **WHEN** a world's entry names a mesh
- **THEN** the page is served that mesh, with the light mesh named like it, and the hotspots are cast onto it
- *Verifies:* `worlds.test.ts: a mesh room is served as its mesh, with the light mesh named like it, and is its own collider`,
  `rooms3d.test.ts: a mesh room is held and loaded under its mesh, light first, as a splat room under its splats`

#### Scenario: a mesh room's file
- **WHEN** the page or the build reads a mesh room
- **THEN** it gets every triangle and the picture's own bytes, and a file of another kind is an error
- *Verifies:* `rooms3d.test.ts: a mesh room's file is read whole — every primitive's triangles and the picture's own bytes — without a glTF loader`,
  `rooms3d.test.ts: a file that is not a mesh room is refused, not half read`

#### Scenario: an entry with both, or neither
- **WHEN** a world names splats and a mesh, nothing to draw, splats with no collider, or a mesh over 25 MiB
- **THEN** the build names it by scene
- *Verifies:* `worlds.test.ts: a world is drawn from splats or from a mesh, never both or neither, and a served mesh is held to the host's limit`

### Requirement: A room can be tried at the game's own address before it replaces one

The owner wants one live URL, and a room from a new generator has to be seen
in the game, on a phone, before a scene is given it. Built with
`IF_WORLDS_PREVIEW` — `own` for the rooms `tools/worlds/own` recorded in the
worlds folder, or a worlds file of whole entries — the stories build SHALL
also write a second manifest in which each of those entries takes the place
of the series' own for the same scene, checked and baked like the first, and
SHALL ignore an entry for a scene the series does not show in 3D. The page
SHALL read that manifest only when its address carries `?rooms=preview`, and
SHALL show the series' own rooms when there is none. Without the variable the
build SHALL write nothing more, and the series' own manifest and files SHALL
be the same either way. What a preview shows ships with the site, so the
gate before a deploy (`npm run verify`) SHALL play every ending a second
time in the preview rooms when the build has them.

#### Scenario: a build with rooms to try
- **WHEN** `IF_WORLDS_PREVIEW` names rooms for scenes the series has worlds for
- **THEN** those scenes have the preview's room in the second manifest, and every other scene its own
- *Verifies:* `worlds.test.ts: the rooms to try are IF_WORLDS_PREVIEW's, and take the place of the series' own scene by scene`

### Requirement: The room can be played without a pointer

Dragging is the only way the draft had to look around, which leaves out
whoever uses a keyboard or a switch. The arrow keys SHALL turn the view a step
at a time within the room's bounds; everything that can be touched in the room
SHALL be a button with its name, in the tab order, and bringing one into focus
SHALL turn the view so it is on screen; Space or Enter SHALL read on, and
Escape SHALL step back out of whatever is open. With reduced motion asked for,
the view SHALL follow without easing or sway.

#### Scenario: looking around with the keyboard
- **WHEN** an arrow key is pressed while the room has the focus
- **THEN** the view turns one step that way and stops at the room's bounds
- *Verifies:* `rooms3d.test.ts: the arrow keys turn the view a step at a time, within the room's bounds`

### Requirement: A character is in the room only while the story has them there

A cut-out MAY say when it shows (`when`): on some passages only (`passages`),
not on some (`except`), and while a value of the story's state is one of a list
(`variable`, `is`). It SHALL be in the room only when all it gives holds, read
from the state the passage is entered with, before the passage sets anything; a
cut-out that says nothing SHALL always be there. The stories build SHALL fail on
a `when` that names a passage no chapter has, a variable no chapter sets, or a
variable without its values.

#### Scenario: someone who comes along, stays behind or leaves
- **WHEN** the same room is entered with them along, and later without them
- **THEN** their cut-out is there the first time and not the second
- *Verifies:* `rooms3d.test.ts: a cut-out is in the room only on its passages and while the state it was entered with says so`

#### Scenario: a condition that fits no chapter
- **WHEN** a cut-out's `when` names something the story does not have
- **THEN** the build says which
- *Verifies:* `worlds.test.ts: a cut-out that depends on the story names passages and a variable its chapters have, and the values it shows with`

### Requirement: Worlds are checked against the story at build

A world is useless if its scene, its splats or a cut-out is gone, and the host
refuses a file over 25 MiB. The stories build SHALL fail, naming each problem
by scene, when `worlds.json` names a scene no chapter of the series has, a
file that is missing, a file over 25 MiB, or a cut-out without a rectangle. A
series with no worlds manifest SHALL build without one. The world binaries are
gigabytes and are kept outside any repository: a file the manifest names SHALL
be read from the series' own `3d/` folder, else from the worlds folder —
`IF_WORLDS_DIR`, by default the owner's synced Drive folder, which holds a
folder per generator (`marble-worlds/`, `own-worlds/`), in it one per scene, and
`pictures/` for what was painted for a world — and only what the site serves
SHALL be copied into the build. The tools that make a world SHALL write into
that folder, never into the repository.

#### Scenario: a broken manifest
- **WHEN** any of those is wrong
- **THEN** the build reports each one by scene
- *Verifies:* `worlds.test.ts: a world naming a missing scene, a missing file, a file over 25 MiB or a cut-out without a rectangle is an error`

#### Scenario: where a file is read from
- **WHEN** the manifest names a file
- **THEN** it is the series' own copy, else the one in the worlds folder — in the folder its scene is pinned to, else under its scene wherever that is — and the worlds folder is the setting's, else the synced Drive one, else none
- *Verifies:* `worlds.test.ts: the worlds folder is IF_WORLDS_DIR, else the Drive folder synced to this machine, else none`,
  `worlds.test.ts: a file is the series' own copy, else the worlds folder's: in the folder its scene is pinned to, else wherever its scene's folder holds it`

### Requirement: The repository pins the worlds it is built with

The worlds live outside every repository, so nothing in git says which worlds
a given commit of the reader was made for: a room regenerated in the worlds
folder would change where its hotspots land without a line of code changing.
The package SHALL therefore keep `worlds.lock.json`, committed: for each
series and each scene with a world, the folder of the worlds folder that holds
it (relative, so no account name is written down) and the sha256 of each file
a build reads — the splats, the light splats when the world has them, and the
collider the hotspots are cast on; or, for a mesh room, its mesh and its light
mesh. The rooms a build is given to try SHALL be pinned the same way, beside
the series' own, and a build that carries them SHALL be held to those pins.

The stories build SHALL fail, naming the scene and the file, when a pinned
file is missing, when the file it would read is not the one pinned, when a
world or one of its files has no pin, and when a pin names a world or a file
the series no longer has. A series with no worlds manifest has nothing to pin.
`npm run worlds:lock` SHALL rewrite the pins from the worlds folder; it keeps
the folder a scene is pinned to while its files are there, and stops without
writing when a file is not in the worlds folder, when a scene's files sit in
several folders and no pin says which, or when the series' own copy of a file
differs from the worlds folder's.

#### Scenario: the pinned worlds
- **WHEN** every file a build reads is the one pinned
- **THEN** there is nothing to report, for a world with light splats and for one without
- *Verifies:* `worlds.test.ts: worlds that are the ones pinned pass, with or without light splats`

#### Scenario: a world that drifted
- **WHEN** a pinned file is missing or its content is not the one pinned
- **THEN** the scene, the file and the two digests are named
- *Verifies:* `worlds.test.ts: a pinned file that is missing, or is not the one pinned, is named`

#### Scenario: pins and worlds out of step
- **WHEN** a world or a file has no pin, or a pin names a world or a file the series does not have
- **THEN** each is named, with the command that refreshes the pins
- *Verifies:* `worlds.test.ts: a world or a file nobody pinned, and a pin the series no longer has, are named`

#### Scenario: refreshing the pins
- **WHEN** the pins are rewritten from the worlds folder
- **THEN** each scene records its folder and the sha256 of what a build reads, keeps the folder it was pinned to, and a scene found in several folders with no pin, or missing a file, stops the refresh
- *Verifies:* `worlds.test.ts: pinning records each scene's folder and the sha256 of what a build reads, and keeps the folder a scene was pinned to`

#### Scenario: a mesh room, and the rooms to try
- **WHEN** a world is a mesh room, or a series has preview rooms
- **THEN** the mesh and its light mesh are what is pinned, and the preview rooms are pinned under a key of their own
- *Verifies:* `worlds.test.ts: a mesh room is pinned by its mesh and its light mesh, and a series' preview rooms are pinned beside its own`

### Requirement: A chapter ships in 3D or not at all

A chapter that mixes rooms and flat pictures reads as unfinished. In a series
that has worlds, the build SHALL fail when a published chapter has a scene
without one, naming the scenes; a chapter marked draft is exempt, so the
author can preview it.

#### Scenario: a chapter with a room still flat
- **WHEN** a published chapter has a scene without a world
- **THEN** the build names the chapter and the scenes and stops
- *Verifies:* `worlds.test.ts: a published chapter with a scene that has no world is named`

### Requirement: The page receives what it draws, and nothing else

A collider mesh is 1–10 MB a room and the page does not need it: the place of
every hotspot and cut-out SHALL be worked out at build and written into the
served manifest, and a collider SHALL never be served. (A mesh room's mesh is
what the page draws, and is served for that.) World files SHALL be
served under a name that carries a digest of their content and cached for a
year, so an unchanged room is never downloaded twice and a changed one is a
new name.

#### Scenario: what is served of a world
- **WHEN** a world is published
- **THEN** the page gets its camera and its splats under a content-hashed name, and no collider, cut-out rectangle or hand-placed fraction
- *Verifies:* `worlds.test.ts: a world file is named by its content: the same bytes the same name, other bytes another`,
  `worlds.test.ts: the page gets a world's camera and splats, never its collider, cut-out rectangles or hand-placed fractions`,
  `worlds.test.ts: a baked place keeps a tenth of a millimetre`,
  `headers.test.ts: world files and hashed assets are cached for a year, and nothing else is`
