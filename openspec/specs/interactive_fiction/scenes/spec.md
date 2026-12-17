# Capability: scenes

Scenes over the same runtime: a passage listed in a chapter's scene file is
played in its scene, whose things hold the passage's choices — in its 3D room
([`rooms3d`](../rooms3d/spec.md)), from the picture the room grew from — and
the art for those pictures is kept consistent through a per-series art bible
whose descriptions are quoted from the story.

- **Source:** `packages/interactive_fiction/src/engine/scenes.ts`,
  `packages/interactive_fiction/scripts/art-bible.ts`,
  `packages/interactive_fiction/scripts/prompts.ts`,
  `packages/interactive_fiction/src/app/main.ts`
- **Verified by:** `packages/interactive_fiction/tests/scenes.test.ts`,
  `packages/interactive_fiction/tests/art-bible.test.ts`
- **Procedure:** `packages/interactive_fiction/.claude/skills/scene-art/SKILL.md`

---

### Requirement: Only what the passage offers can be touched

A hotspot SHALL appear only when some of its targets are links the passage
offers in this render; a `(link:)` whose hook goes to a passage counts as a
link there, its destination worked out from the state on the page and its hook
run only when it is chosen. Touching it SHALL list the choices it holds — one, or
several at once: the three exits of one door, the answers given to one
character — so every choice tied to something visible is played from the room
and none is left in the text only because two of them share an object. A
hotspot MAY instead name a `view`, another scene of the file: it SHALL appear
only when that view holds a choice the passage offers, and SHALL offer those
choices. Links with no hotspot, and `(link:)` hooks that stay on the page, SHALL stay available as
links in the text. Without this, a thing placed in the room would bypass the
story's own conditions. A choice the room holds is not repeated in the text;
where the scene is shown as its still picture, no hotspot is shown and every
choice is in the text.

#### Scenario: a gated link
- **WHEN** a condition removes a link from the passage
- **THEN** the hotspot for it disappears too
- *Verifies:* `scenes.test.ts: only what the passage offers is clickable: a gated link hides its hotspot`,
  `scenes.test.ts: a hotspot whose passage offers one of its targets leads straight there`

#### Scenario: a hook that goes to a passage
- **WHEN** a passage lists its exits as `(link:)` hooks with a computed `(goto:)`
- **THEN** each is held by the hotspot of the passage it goes to, and the state is untouched until one is chosen
- *Verifies:* `scenes.test.ts: a (link:) whose hook goes to a passage is held by the hotspot of that passage, wherever it is computed`

#### Scenario: several ways through one object
- **WHEN** the passage offers several of one hotspot's targets
- **THEN** the hotspot carries them all, in its own order, to be listed when it is touched
- *Verifies:* `scenes.test.ts: a hotspot whose passage offers several of its targets carries them all, for a menu`

#### Scenario: stepping through to a view
- **WHEN** a hotspot names a view that holds some of the passage's choices
- **THEN** it is shown carrying them, it is hidden when the view holds none, and in the view its own choices sit on its objects
- *Verifies:* `scenes.test.ts: a door to a view appears when that view holds choices the passage offers, and carries them`,
  `scenes.test.ts: a door to a view with nothing the passage offers is not shown`,
  `scenes.test.ts: in the view, its own choices and the way back are shown`

#### Scenario: links without an area
- **WHEN** a passage offers actions no hotspot covers
- **THEN** they remain as links in the text
- *Verifies:* `scenes.test.ts: actions without a hotspot stay available as buttons`

### Requirement: Scene files are checked against the story at build

The build SHALL fail when a scene file names a passage that does not exist, a
hotspot targets something that is not a passage, a passage uses an undefined
scene, an image file is missing, a hotspot has no area yet, a hotspot's view
is not a scene of the file, or a hotspot has neither targets nor a view.

#### Scenario: a broken scene file
- **WHEN** any of those is wrong
- **THEN** the build reports each error and stops
- *Verifies:* `scenes.test.ts: unknown passages, unknown targets and missing images are errors`,
  `scenes.test.ts: a clean scene file passes`,
  `scenes.test.ts: a hotspot with no area yet is an error, so a drafted scene cannot ship unplaced`,
  `scenes.test.ts: a view must be a scene of the file, and a hotspot needs a target or a view`

### Requirement: Pictures are served in modern formats, with the original as the fallback

The build SHALL encode every published JPEG and PNG of a series as AVIF and
WebP, at the widths below its own and at its own (never enlarged), beside the
original, and list them in the library. The reader SHALL show a scene's still
picture, where it shows one, and any picture a passage's own markup shows, as
a `<picture>` offering AVIF, then WebP, then the original, with the original's
pixel size on the image so its place is held while it loads; the title screen
shows the series' title picture the same way until its first room is ready,
fetched first, and with one series the built page preloads it. A picture the
build did not encode is shown as it is. The author's files are never
rewritten: the encodings exist only in the build's output.

The encoded files are written beside the copies in the build, never in the
series folder: that folder is the author's repository, and a file left in it
stops a deploy, which wants his clone clean. A folder or file the series
reaches through a link SHALL therefore be copied as what it points at.

#### Scenario: a series folder reached through a link
- **WHEN** a series' media folder, or something in it, is a link
- **THEN** the build holds copies, the encoded pictures are written beside them, and the folder linked to keeps only its own files
- *Verifies:* `images.test.ts: media reached through a link is copied as files, so the encoded pictures land in the build and the source keeps only its own`

#### Scenario: Encoding at build
- **WHEN** a series is built
- **THEN** each JPEG and PNG has AVIF and WebP files at each width, smaller than the original, and a second build lists the same files
- *Verifies:* `images.test.ts: a picture is encoded at the widths below its own and at its own, never enlarged`,
  `images.test.ts: the build writes AVIF and WebP beside each JPEG and PNG, smaller than the original, and lists them`

#### Scenario: Showing a picture
- **WHEN** a scene, a picture in a passage, or the title background is shown
- **THEN** the lightest format the browser reads is offered first and the original last
- *Verifies:* `images.test.ts: a scene is a picture element: AVIF, then WebP, then the original with its pixel size`,
  `images.test.ts: with one series, the build preloads the title picture as the cover's <picture> will choose it`,
  `images.test.ts: a picture in the passage's own markup is wrapped in place, keeping its class and gaining its size`

#### Scenario: A picture without encodings
- **WHEN** the library lists no encodings for a picture
- **THEN** it is shown from its original file
- *Verifies:* `images.test.ts: a picture the build did not encode is shown as it is`

### Requirement: Planned images are generated from the bible, and every call is paid

`npm run art` SHALL send each planned image to the Gemini API with the prompt
composed from the bible: an edit with the image it changes (its full-size
original when there is one), any other image with the bible's style reference,
and each character with its reference image (the author's concept art), so new
rooms match the old ones and characters look as the author drew them. The
result SHALL be saved full size and as a web copy, and registered in the bible
with the exact prompt that made it. Image models have no free tier, so the key
SHALL come only from the environment, never a file; a run SHALL say its
estimated cost first, stop at `--max` calls, and `--dry-run` SHALL show every
request without calling.

#### Scenario: what is sent for an image
- **WHEN** a new image, or an edit, is requested
- **THEN** the new one carries the style reference and its characters' references before the prompt, and the edit carries only the image it changes
- *Verifies:* `art.test.ts: a new image carries the style reference, the references of its characters, then the composed prompt`,
  `art.test.ts: an edit carries only the image it edits, at full size when there is an original`

#### Scenario: a missing reference
- **WHEN** the style reference or a character's reference image is not there
- **THEN** the build reports it
- *Verifies:* `art-bible.test.ts: a style or concept-art reference that is not there is an error`

### Requirement: A chapter's scene file is drafted from the art bible

An image in the art bible MAY list, per chapter, the passages it is the scene
of. `npm run scenes:draft` SHALL then write that chapter's scene file: one
scene per image, on it one hotspot per passage its passages link to in any
state, labelled as the story labels the link, with no area yet — so the art
can arrive and only the rectangles remain. An edit is the same room as the
image it edits unless it names another place, and a room another chapter's
scene file already names keeps that name, so its sound and the door follow.

#### Scenario: drafting a chapter
- **WHEN** a chapter's images list their passages
- **THEN** the draft has their scenes, rooms and unplaced hotspots
- *Verifies:* `scene-draft.test.ts: one scene per image of the chapter, one unplaced hotspot per linked passage, labelled by the story`,
  `scene-draft.test.ts: an edit is the same room as the image it edits, and a planned image gets its future file name`,
  `scene-draft.test.ts: a room already named by another chapter's scene file keeps that name`

### Requirement: Moving between rooms sounds the door; views of one room do not

Each scene MAY name its `room`. Every change of scene SHALL fade through
black, so it reads as a step and never as a freeze, with a thin line only
while the next room is still downloading. Moving between scenes of two
different rooms SHALL also sound the door; two views of the same room, or a
scene with no room, SHALL change without it.

### Requirement: Image prompts come from an art bible quoted from the story

A series MAY keep an art bible with one description per character and place,
each backed by sentences quoted verbatim from the story, and a register of
every image with the prompt that made it. Prompts SHALL be composed from it —
style, place, characters, shot; an edit names the image it changes and adds the
new place's description when it becomes another place. The build SHALL fail
when a quote is no longer in its passage (the author changed the text, so the
description needs review), when an image a scene uses is not registered, when
a generated image has no recorded prompt, when an image names an unknown
character, place or base image, or when an image's passage does not exist or is
already the scene of another image.

#### Scenario: composing prompts
- **WHEN** a prompt is composed for a new image or for an edit
- **THEN** it carries the right style, place, characters and shot
- *Verifies:* `art-bible.test.ts: a new image gets the style, its place, its characters and its shot`,
  `art-bible.test.ts: an edit names the image it changes and keeps the room, without restating the place`,
  `art-bible.test.ts: an edit that turns the room into another place carries that place's description`

#### Scenario: the text changed under a description
- **WHEN** a quoted sentence is no longer in its passage
- **THEN** the build asks for the description to be reviewed
- *Verifies:* `art-bible.test.ts: a quote the author has since changed asks for the description to be reviewed`,
  `art-bible.test.ts: a consistent bible passes; quotes match across markup and spacing`

#### Scenario: unregistered or unexplained images
- **WHEN** a scene uses an image the bible does not list, or a generated image has no prompt, or an image names something unknown
- **THEN** the build reports it
- *Verifies:* `art-bible.test.ts: an image used by a scene but missing from the bible, or generated without its prompt, is an error`,
  `art-bible.test.ts: unknown characters, places and edit bases are errors`,
  `art-bible.test.ts: an image's passages must exist, and a passage is the scene of one image only`
