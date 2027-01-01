# interactive_fiction

A web game made from interactive stories written in **Twine 2 with the Harlowe
format**. The author keeps writing in Twine; this package reads his Twee source
(or a published Twine HTML build), checks it, and plays every chapter of a
series from one site, **in 3D**: each scene of a chapter is a room you look
around, grown from its picture, with the passage's text as subtitles and its
choices on the things in the room. Autosave, undo, and the end-of-chapter code
carried into the next chapter.

It is a static site (Vite + TypeScript; three.js and
[Spark](https://sparkjs.dev) draw the rooms) plus Node scripts for the build,
the checks and the art (see Layout). It is outside Bazel: the first package in
the repo that is not Python.

A device where 3D cannot run — no WebGL2, a room that fails to download, a
graphics context the system takes away — shows each scene's still picture
with the same text and every choice as a link in it. That is a fallback for
reading on, not a second way to play: there is no 2D point-and-click reader
any more.

## Two repositories, one workflow

The story, and everything about it, lives in the author's repository; this
package is only the reader. Both are cloned side by side
(`~/Projects/project-silent-hill`, `~/Projects/lillorepo`).

| Repository | Folder | What it holds | Who edits it |
|---|---|---|---|
| `project-silent-hill` (the author's, private) | `Capitulo N/fuente/` | The chapter, one `.twee` per scene: what the site reads | The author |
| | `shared/style/`, `shared/logic/` | CSS and passages shared by every chapter | The author |
| | `Capitulo N/build/` | His Tweego build for his Netlify site, and `resources/`, the media the passages use | The author |
| | `bible/`, `prompts/`, `docs/`, `tools/`, `tests/` | His canon, his AI writing workflow, build, lint and walkthrough tests | The author |
| | `Concept Art/` | His character sketches; the generated art uses them as references | The author |
| | `web/` | The reader's own files: `series.json`, scene files, `game.json`, the art bible, the generated images, and `3d/` (the worlds and their manifest) | Us, through PRs he reviews |
| `lillorepo` (public) | `packages/interactive_fiction/` | This reader: engine, site, build, checks, deploy | Us |
| | `stories/<series>` (gitignored) | A link to the author's `web/` folder | — |

**When a chapter changes:**

1. The author writes in `fuente/`, checks it with his `tools/build.sh` and
   walkthrough tests, and merges to his `master`.
2. Here: `git -C ~/Projects/project-silent-hill pull`.
3. `npm run verify`: the build, `explore --strict`, parity with his Harlowe
   build and every ending played in Chrome. What fails goes back to him by
   passage name.
4. New rooms or characters: art-bible entries quoted from the text, each image
   listing its passages; `npm run art` generates them; review each against the
   bible; `npm run scenes:draft`, then place the hotspots and check them with
   an overlay ([`scene-art`](.claude/skills/scene-art/SKILL.md)); then each
   room's world ([`scene-3d`](.claude/skills/scene-3d/SKILL.md)); `npm run play`.
   A published chapter ships only when every one of its scenes has a world.
5. Changes to `web/` go to the author as a PR in his repository.
6. `npm run deploy`. It runs `npm run verify` first, uploads the `dist/` that
   passed, and then checks the live site against it (`npm run check:live`).
   It publishes only what the author's repository
   publishes: the build refuses a clone that is not on its default branch,
   clean and equal to its origin after a fetch (`STORIES_ALLOW_UNPUBLISHED=1`
   overrides it, for a deliberate preview, and lists why).

**From text to a 3D room.** Three steps, two of them paid:

1. **The author's repository** — the chapter text, in `fuente/`.
2. **Google AI Studio (Gemini, paid key)** — `npm run art` turns the art
   bible into each room's picture (about US$0.10 an image). It is what the
   world grows from, and what a device without 3D shows.
3. **World Labs (paid key)** — that picture becomes a 3D room: the tools in
   [`tools/worlds`](tools/worlds/README.md) generate the world
   and fit its camera to the picture; the stories build then casts the scene
   file's hotspots onto it (about US$0.18 a draft world, US$1.26 a full one).

Every paid call is logged, and `npm run costs` says what each story and
chapter has cost (`OPERATIONS.md`, "Costs").

## How a story gets in

Stories are **not in git** — the repo is public and the text belongs to its
author. They live in `stories/<series>/` (gitignored):

```
stories/<series>/
├── series.json              # title, chapter order, draft flags, code carry
├── 01-first-chapter.twee    # Twee 3 export (or a published .html build)
├── 02-second-chapter.twee
└── resources/images/…       # the paths the passages use
```

```json
{
  "title": "Series title",
  "chapters": [
    { "id": "01", "source": "01-first-chapter.twee" },
    { "id": "02", "source": "02-second-chapter.twee", "draft": true }
  ],
  "carry": { "from": "end_code", "to": "previous_code" }
}
```

A chapter's `source` can also be a list of folders and files, as Tweego takes
them — `["shared/style", "Capitulo 1/fuente"]` — whose `.twee` passages and
`.css` stylesheets make one story (a `.js` script is refused).

When the author keeps the chapters in his own repository, `"sourceRoot":
"~/Projects/<his repo>"` (absolute, relative to the series folder, or under
`~/`) makes every `source` and the optional per-chapter `"resources"` folder
resolve inside his clone, read in place — see OPERATIONS.md, "The author
hand-off".

A chapter may also set `"start": "First screen"`, the passage it opens on
here whatever its story names, and `"skip": ["Content warning"]`, passages
left out of it here. That is how a text the author compiles into every
chapter — his content warning — is shown from one chapter on and not before:
the chapters that must not show it set both, and build the same whether or
not their sources hold it. These settings are the site's, so they are kept
here, in [`chapter-settings.json`](chapter-settings.json) (series → chapter
id), and win over the same keys in a chapter's `series.json` entry.

An optional `"credits"` list — `{ "name", "role", "links": { "GitHub": "https://…" } }`
per person — shows who made the series on "Acerca de" and under the title
screen's menu; links must be https.

An optional `"about": ["…", "…"]` adds an "Acerca de" page to the series
(credits, and how the art was made).

`carry` names the variable that holds a chapter's end code and the
`(input: bind …)` variable of the next chapter that asks for it. A chapter
marked `draft` is left out of `npm run build`; `npm run build:drafts` and
`npm run dev` include it, so an unpublished chapter never reaches a public
upload by accident. The reader
pre-fills that field with the code the reader earned, so the story still works
unchanged in the author's own Twine builds.

The hand-off with the author — what he sends, how, and what we send back — is
in [OPERATIONS.md](OPERATIONS.md).

## Scenes and their rooms

A chapter can carry a **scene file** (`"scenes": "01-scenes.json"` on the
chapter in `series.json`). A passage listed in it is played in that scene: its
room in 3D, with the things the passage's choices go through as soft glows to
touch. A passage without a scene, and a chapter without a scene file, is read
as text alone.

```json
{
  "scenes": {
    "room": {
      "image": "scenes/room.jpg",
      "room": "cell",
      "aspect": [16, 9],
      "hotspots": [
        { "label": "Door", "targets": ["Door", "Leave"], "rect": [51, 25, 11, 45] }
      ]
    }
  },
  "passages": { "Start": "room", "Door": "room" }
}
```

- `rect` is `[x, y, width, height]` in percent of the picture. The build casts
  its centre from the picture's camera onto the world, so a thing is placed
  once, on the picture, and lands on its object in the room.
- **A thing appears only when some of its `targets` are links the passage
  offers right now**, so the story's own `(if:)`s decide what can be touched.
- **Touching it moves the view towards it and lists its choices** — one, or
  several: a door's three exits, the answers given to a character. Give the
  object one hotspot listing every target.
- **A hotspot with a `view`** names another scene of the file
  (`{ "label": "Out to the corridor", "targets": [], "view": "corridor", … }`):
  it offers the choices of the passage that the other scene holds, and shows
  only when there are some.
- Links with no hotspot stay as links in the text.
- The build fails on a scene that names a missing passage, a target that is not
  a passage, a missing image, a hotspot with no rectangle yet, a `view` that is
  not a scene of the file, or a hotspot with neither targets nor a view. Scene
  images live in the series folder (`scenes/`, `resources/`), out of git like
  the text.

The engine side is `src/engine/scenes.ts` (`hotspotsFor`, `validateScenes`).
Every change of scene fades through black; between scenes of two different
`room`s the door sounds too.

**Worlds.** A series' `3d/worlds.json` lists, per scene id, its world: the
splats (`worlds/<scene>-500k.spz`) and the collider mesh, or — for a room
built by [`tools/worlds/own`](tools/worlds/own/README.md) — one textured
`mesh` (`worlds/<scene>-mesh.glb`) that is drawn and cast onto alike; the
camera that reproduces the picture (`crop`, `fovY`, `pitch`), how far the
view may turn (`bounds`), and the characters laid in as cut-outs
(`figures`), each with its `rect` in percent of the picture and, for someone who
is not always there, a `when`: `passages` it only shows on, `except` ones it does
not, and a `variable` of the story (`$state's who`) with the values it shows with
(`is`), all read as the passage is entered. `npm run stories` checks it against the story — a scene no
chapter has, a missing file, a file over the host's 25 MiB, a world with both
splats and a mesh or with neither, a cut-out without a rectangle, and a
published chapter with a scene that has no world all stop the build — and
writes what the page loads to `public/stories/<series>/`:

- `worlds.json`: each world's camera, and each room's hotspots and cut-outs
  already placed in it (keyed `chapter/scene`). **The page downloads no
  collider**: the meshes (61 MB for the series) are read here and never served.
- `worlds/<name>.<digest>.spz|glb|png`: the splats, mesh rooms and cut-outs
  under a name that carries a digest of their content, cached for a year
  (`public/_headers`); a changed world is a new name. A mesh room is the one
  mesh the page is sent: it reads it with `src/app/glb.ts` and decodes its
  embedded picture from the bytes, so the policy needs no `blob:`.
- **Light first.** When a `-100k.spz` sits beside a world's `-500k.spz`, or a
  `-mesh-light.glb` beside its `-mesh.glb` (or its entry names a `light`
  file), the page shows the light one as soon as it arrives and swaps in the
  full one when it has downloaded; on a slow connection or with data saving on
  it keeps the light one and says so once. A world with no light file loads
  its full one.
- **Rooms to try.** Built with `IF_WORLDS_PREVIEW` (`own`, or a `worlds.json`
  of whole entries), the build also writes `worlds.preview.json`: the same
  series with those rooms in place of its own, scene by scene. The page shows
  them only when opened with `?rooms=preview`; without the variable nothing
  is written and the address does nothing (`OPERATIONS.md`).
- The page keeps the room on screen and the rooms one choice away, and frees
  every other.

**Where the world files are kept.** Every world — its full splats, the 500k
and 100k the page shows, and its collider; or its mesh and light mesh — is
kept in the owner's Google Drive, one folder per scene under the generator
that made it (`marble-worlds/<scene>/<scene>-{full,500k,100k}.spz` and
`<scene>-collider.glb`, `own-worlds/<scene>/<scene>-mesh.glb`), not in this
repository and not on disk beside it: they are gigabytes and growing. The
build reads a file the manifest names from the series' own `3d/` folder first
and, when it is not there, from that worlds folder — `IF_WORLDS_DIR`, which
defaults to the Drive folder synced to this Mac
(`~/Library/CloudStorage/GoogleDrive-<account>/Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction/`).
Google Drive for desktop must be running and signed in: files stream on
demand, so the first build after a change downloads what it reads. Only what
a build serves is copied, into `public/stories/` and `dist/`, both
gitignored. A series with no `3d/` folder builds and plays on its pictures
(the fixture series the tests use is one).

**Which worlds this code is built with.** [`worlds.lock.json`](worlds.lock.json),
committed here, pins them: per scene, its folder in the worlds folder and the
sha256 of each file a build reads (the splats, the light splats, the
collider). `npm run stories` stops on a file that is missing or is not the
one pinned, so the reader and the worlds cannot drift apart unnoticed;
`npm run worlds:lock` refreshes the pins from the worlds folder (OPERATIONS.md,
"The pinned worlds").

Only media files (images, audio) under `scenes/` and `resources/` are
published; prompts, scripts and originals kept beside them stay local. A
draft's `resources` folder is left out with it. The build stops on a file a
chapter uses and the site would not have, naming its passage.

## Game layer

A series may add `stories/<series>/game.json` — checked at build against the
chapters, like the scenes:

```json
{
  "title": {
    "image": "scenes/key-art.jpg",
    "tagline": "One line in the series' own voice.",
    "warning": "Content warning…",
    "accent": "#c9a24a",
    "side": "left",
    "backdrop": "room"
  },
  "audio": {
    "default": "drone",
    "rooms": { "cell": "hum", "bathroom": "drip" },
    "tags": { "floor-3": "wind" },
    "stings": [{ "chapter": "02", "passage": "The Attack" }]
  },
  "documents": [{ "chapter": "02", "passage": "Diary", "title": "Diario" }],
  "condition": {
    "variable": "state's sanity",
    "states": [{ "value": 4, "label": "Normal", "level": "fine" }, { "value": 1, "label": "Pánico", "level": "critical" }],
    "hideAuthorHud": "#hud"
  },
  "inventory": {
    "variable": "state's items",
    "items": { "Knife": { "quote": { "chapter": "02", "passage": "Room", "text": "A sentence from the story." } } }
  },
  "gameOver": { "variable": "state's sanity", "below": 1, "passage": "Game Over" }
}
```

A `variable` is a story variable (`sanity`) or a key inside its datamaps,
written as the story writes it (`state's sanity`). A chapter that does not
keep it shows no status and follows no Game Over rule.

**The title screen is dressed from `title`**, and every key is optional, so a
series with no `game.json` still gets a finished one:

| Key | What it does | Without it |
|---|---|---|
| `image` | The series' cover picture: shown until the first room has loaded, and in link previews | The title waits on black |
| `tagline` | One line under the author, 90 characters at most | No line |
| `warning` | The content warning, under the menu | No line |
| `accent` | The series' one colour, `#rrggbb`: the way in on the title, and the focus ring, the choices' outlines and the loading lines through the whole game (the things to touch in a room keep their warm glow). The build refuses one under 4.5:1 on the page | The reader's brass, `#c9a24a` |
| `side` | `left` or `right`: where the title and the way in sit, to stay clear of the picture's subject | `left` |
| `backdrop` | `room`: the title over the first room once it has loaded. `picture`: the cover picture stays for as long as the title shows, and the room appears on playing | `room` |

The series' name comes from `series.json` (`title`), and the author under it
is its first credit. A longer name is set smaller, so it never needs a key.

What it gives the reader:

- **Sound**, synthesized with the Web Audio API (no files): `hum`, `drip`,
  `drone`, `wind` per room or tag, doors between rooms, steps, a sting on the
  listed passages, a heartbeat when the condition is bad. Starts on the first
  tap; the switch is in the corner.
- **Subtitles**, a paragraph at a time; the things to touch wait for the text.
- **Status**: a heartbeat line with the author's own condition words, and a
  sheet with the inventory where examining shows a quoted sentence.
- **Documents**, read whole on a sheet under their title.
- **Title screen** over the first room, **settings** (volume, sound, text size,
  effects), and at each chapter's end its code, **"Tu camino"** (endings found
  of all, as ???, choices, places seen), sharing and the next chapter, plus a
  panel of endings and generic achievements. The build explores every chapter
  it builds to know its endings; a draft after the last one built is left out.
- **In a chapter**: back to the menu at any time (the game is saved at every
  passage), undo, and restart with a second tap.
- **Game Over**, when the series names its rule: once the number is below the
  threshold, the passage on screen still shows whole, and whatever the reader
  touches next — a link in the text, a thing in the room — leads to the Game
  Over passage, without doing what it would have done. The explorer, the ship
  gate and the played run follow the same rule.

## How it looks, and how it is operated

The reader changes how a story looks and never what it says. Its look is one
stylesheet, `src/app/styles/game.css`:

- **Type:** Literata (text) and Cormorant Garamond (title, headings), both
  SIL Open Font License, their Latin subsets self-hosted in `src/app/fonts/`
  beside the licence texts — the CSP allows fonts from this origin only. The
  two a first screen needs are preloaded by a small plugin in
  `vite.config.ts`; each has a metric-matched local fallback so nothing
  shifts when it arrives.
- **The room** is graded down to night, with a vignette, grain, a flickering
  bulb and a slight sway; "Efectos" turns those off, and so does the system's
  reduced-motion setting.
- **The story's own stylesheet** keeps its components (a diary page, a wall
  of writing), each on a subtitle of its own; its rules for the whole page are
  left out.
- **Colours the story sets on text** (who is speaking) are kept; one under
  4.5:1 against its background is lightened along its own hue to reach it
  (`src/app/contrast.ts`).
- **Without a pointer:** the arrow keys turn the view; everything to touch is
  a named button in the tab order, and one out of view is turned to when it
  takes the focus; Space or Enter reads on; Escape steps back. Panels and
  sheets are native modal dialogs. Each new passage takes the focus and is
  read out.
- **Phones** play in landscape: held upright, a screen asks to turn it.
- **Front matter:** the first entry of `credits` in `series.json` is the
  author: named under the title, and first in the credits.
- **The title screen** is the same frame for every series: the site's imprint
  ("Historias", with its lantern) in the corner, the series' name at poster
  size, the author, the way in as a plate in the series' colour, and the rest
  of the menu in a row along the bottom — a phone is held in landscape, wide
  and short. What differs between series comes from `game.json` ("Game
  layer"), never from code.
- **On a home screen** the site is "Historias", whatever series it holds:
  `public/manifest.webmanifest` (a stable `id`, full screen, landscape) with a
  192 and a 512 px icon and a maskable one, and the 180 px touch icon.

## Art bible

A series may keep `stories/<series>/art-bible.json`: one English description per
character and place, each backed by sentences quoted verbatim from the story,
and a register of every image (place, characters, the shot, the image it edits,
the prompt that made it). `npm run prompts -- <series>` composes the prompts for
the planned images from it, and the build fails when a quote is no longer in
the text, a scene image is not registered, or a generated image has no prompt
recorded. The whole procedure — new chapter to published scene — is the
[`scene-art`](.claude/skills/scene-art/SKILL.md) skill.

## Sharing a link

`npm run build` ends with `scripts/share-pages.ts`: a static page per series
and per published chapter at `leer/<series>/` and `leer/<series>/<chapter>/`,
with Open Graph tags (title, series, author, the picture the chapter opens on)
and a refresh into the reader, which opens `#/<series>/<chapter>` where that
chapter was left. A chat app reads tags from the HTML at the URL and runs no
script, and a fragment never reaches a server — so those are the links to
share, and the "Compartir" button at the end of a chapter hands out exactly
that one. The site's own page carries the series'
tags when there is one series. Drafts get no page. The absolute URLs use
`SITE_URL` (default: the public Worker); set it when the site moves to its own
domain.

## What it supports

A deliberate subset of Harlowe 3, the one the stories use. Anything else fails
the build with the passage name, so nothing renders silently wrong.

- **Macros:** `set`, `if`, `unless`, `else`, `else-if`, `cond`, `display`,
  `goto` (`go-to`), `link`, `a`, `for: each _x, ...`, `print`, `str`, `num`, `uppercase`,
  `find: _x where …, ...`, `input: bind $v`, `text-colour`, `dm` (`datamap`).
- **Numbers, arrays and strings:** `min`, `max`, `range`, `subarray`, `split`,
  `joined`, `str-replaced` (with a string or `whitespace`), `folded: _x making
  _total via …, ...`, `dm-names`, `dm-values`, `count`.
- **Named hooks:** `|name>[ … ]`, on its own or after `if`, `unless`, `else`,
  `else-if` or `text-colour`, and `(replace: ?name)[]`, which empties every hook
  of that name on the page and takes its choices away. Replacing with something,
  emptying a hook from inside it, and the other ways to name a hook
  (`|name)[ ]`, `[ ]<name|`) are errors.
- **The story itself:** `passages` (alone or `passages: where its tags
  contains …`), `passage` (the one being visited, or one by name) — datamaps
  of `name`, `source` and `tags`. `visits` (`visit`): how often the passage being
  visited has been, this visit included. Only passages that name it, in their own
  text or in a passage they display by its name, are counted, so a fragment
  displayed by a computed name and reading it for any other passage is an error;
  the count is kept in the saved state, so resuming and undoing never add one.
  The explorer tells counts 1 to 4 apart and treats more as 4, and parity skips
  pages on a passage already visited, since Harlowe always starts on a fresh one.
- **Links and printing:** `link-goto`, `verbatim-print`, and `restart` inside
  a `(link:)` hook.
- **Lambdas:** `each _x`, `_x where …`, `where …` with `it` and `its name`,
  `_x making _total via …`.
- **Datamaps:** read with `$map's key` or `$map's (expression)` (in macros and
  in text), set with `(set: $map's key to …)`; `contains` asks about keys. As
  in Harlowe, a map is copied on assignment, so changing a key changes only
  that variable. A number and the same number as a string are one key here.
- **Positions:** `'s 1st`, `'s 2ndlast`, `'s last`, `'s 1stto2ndlast`, `'s length` on arrays and
  strings.
- **Operators:** `is`, `is not`, `is in`, `contains`, `and`, `or`, `not`,
  `< > <= >=`, `+ - * / %` (`+` joins strings, arrays and datamaps), `is a` /
  `is not a` with `datamap`, `array`, `string`, `number`, `boolean`.
- **Temp variables:** scoped as in Harlowe — a hook or a displayed passage sees
  and sets the ones around it, and the ones it creates end with it.
- **Markup:** `[[label|target]]` (and `->`, `<-`), hooks, `{collapsed}`,
  `''bold''`, `//italic//`, `*emphasis*`, `**strong emphasis**`, `` `text as written` ``, raw HTML, `$variables` in text. A `\` at the end or
  the start of a line joins it to the next.
- **Tags:** `startup` runs once, `header` renders above every passage and
  `footer` below, several of one tag in order of name; the rest are passed to the author's CSS as
  `<tw-passage tags="…">`.
- **Shared code:** a passage that two chapters of a series both have is not
  reported as unreachable in the one that does not use it.
- **Passages not reached on purpose:** `"unreached": ["Game Over"]` in a
  chapter's [`chapter-settings.json`](chapter-settings.json) entry names the
  passages exploring does not get to and that are right as they are: a Game
  Over no path of this chapter leads to, the answer to a kind of wrong code the
  explorer does not type. Strict exploration accepts those and no others, and
  fails when one is reached after all or no longer exists.
- **A chapter too large to explore exactly:** when an exploration passes its
  limit of states, or has more than half a million of them waiting to be
  played (which is what fills memory), the chapter is covered instead, by
  itself. Some values of
  the state are left out of what tells two states apart, chosen by measuring
  which ones multiply the states most. A covering run then answers every read
  of such a value with all it can hold: it plays every state a reader can be
  in and some no reader can, so it proves there is no error page and no page
  with nothing to click and no code. A second run of real states gives the
  passages, endings and codes with the clicks to each. The report keeps apart
  what is proved, what was found by a real path and what is only possible.
  Something only the covering run finds fails the gate, and says it may be
  unreal: there is no way to tell but to play its clicks. A covering run that
  is cut off proves nothing and fails as any exploration cut short: at its
  limit of states, when a value left out turns out to hold more than a
  hundred values, or when a state is more than two thousand clicks away, as
  happens with a counter that has no end. The variable the end code is
  read from is never left out. It is proved for the
  entry codes played, the same pairwise sample as before. It takes a few
  minutes and up to 2 GB of memory for each entry code, hours for a chapter entered
  with dozens; each code is kept as it ends, so a run cut short goes on, and
  parity compares the pages of the real states only.

- **Hidden links:** a link inside an HTML element with the `hidden` attribute
  is written and is not a choice.

Not supported: story JavaScript, `(either:)`/`(random:)`,
`(history:)`, save macros, audio. Add them when a story needs them. A Twee
passage tagged `script` is left out and named by the build — the author may
need it for his own Harlowe build — while a `.js` source file or a published
HTML build with a script is refused.

## Layout

The main files, not every one.

| Path | What |
|---|---|
| `src/engine/` | Pure TypeScript, no DOM: `source` (Twee/HTML), `macros` (the supported list), `markup` and `expr` (parsers), `runtime`, `address` (a variable or a datamap key named by a series' config), `validate`, `explore`, `cover` and `track` (a chapter too large to explore exactly), `scenes`, `game`, `discoveries`, `text` |
| `src/app/` | The site: `main` (the session, the title, the keys), `room3d` (three.js + Spark, fetched only where WebGL2 runs), `rooms` (pure: how a scene is shown, what stays in memory, which file loads first), `panels` (the menu's dialogs), `progression` (pure: moving, undo, endings), `pacing` (the paragraph split), `hud`, `audio`, `settings`, `picture`, `contrast`, `save`/`storage` (localStorage, in the keys and shape the 2D reader wrote) |
| `src/app/styles/game.css` | The one stylesheet |
| `public/_headers` | The response headers every file is served with: a CSP that allows only this origin plus WebAssembly and the renderer's blob workers, no framing, nosniff, a referrer and permissions policy, HSTS, and a year's cache for hashed files. Cloudflare reads it from `dist/` |
| `public/manifest.webmanifest`, `public/apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, the favicon in `index.html` | The site on a home screen, and its icon: a storybook with a lit lantern on its pages, every size written by `python3 scripts/generate_web_icons.py interactive-fiction` (repo root) from the Gemini master in `scripts/web_icons/`. The maskable one keeps the whole subject inside the safe zone; the favicon is a `data:` URL so the CSP needs no more |
| `src/contract.ts` | The shapes of `public/stories/`, shared by the build and the app |
| `scripts/build-stories.ts` | Validates every series and writes `public/stories/` |
| `scripts/explore.ts` | Plays every path; the report for the author. A chapter that takes the previous one's code tries every code the previous one's play produced, up to where it lets the reader in (accepted or not, and with what state), then plays in full every code up to eight, or past that a sample covering every pair of values the codes carry in; each run is separate, so memory stays at one exploration's. Its endings are each code's first word (`MARKS_JXXRCKVMDHDMRRH_2_SNOW` is `MARKS`); a text field the story compares with a string (`$v is "0812"`) is tried empty and with each such string. A chapter too large to explore exactly is covered instead (`src/engine/cover.ts`), and the report says what is proved, what was found by a real path and what is only possible |
| `scripts/explore-cache.ts` | The exploration as the build and `play` read it, kept in `node_modules/.cache/` under a key of the chapters' text, the carry, the Game Over rule and the engine's source: a chapter that takes minutes is explored again only when one of those changes. Each exploration of a chapter (one per entry code) is also kept as it ends, so one that takes hours goes on where it was cut |
| `scripts/worlds.ts`, `bake.ts`, `room-geometry.ts` | A series' worlds: the manifest checked, the files checked against their pins and hashed, every hotspot and cut-out cast onto its collider |
| `worlds.lock.json`, `scripts/worlds-lock.ts` | The worlds this code is built with — each scene's folder in the worlds folder and the sha256 of its files — and the command that refreshes them |
| `scripts/play.ts` | Plays each chapter's shortest path to every ending in a real Chrome — each choice on its thing in the room, else in the text, codes typed, or found already in their field when the previous chapter ends with them — and fails on a missing choice, an unplaced hotspot, no ending, a console error, or a scene with a world shown as its picture |
| `scripts/serve.ts` | Serves `dist/` with the headers of `_headers`, the CSP among them; `play` and `npm run preview` use it |
| `chapter-settings.json` | Per series and chapter, where the chapter opens here and which passages it leaves out |
| `scripts/series.ts` | Reads a series: its manifest, its chapters (one file, or Tweego-style folders), its `game.json`, where its sources live |
| `scripts/art-bible.ts`, `scripts/prompts.ts` | The art bible's checks, and the prompts composed from it |
| `scripts/art.ts` | Generates planned images through the Gemini API and registers them in the bible |
| `prices.json`, `scripts/ledger.ts` | What each paid model costs, with its source and the day it was read; the cost ledger every paid tool appends a row to, kept in the worlds folder |
| `scripts/costs.ts`, `costs-import.ts`, `costs-reconcile.ts` | `npm run costs`: the totals by story, chapter and provider, the earlier ledgers imported, and the Gemini rows checked against Google's usage meter |
| `scripts/scene-draft.ts` | A chapter's first scene file from the art bible, hotspots still to place |
| `scripts/verify.ts`, `scripts/check-live.ts` + `live.ts` | The deploy gate, and the live site checked against `dist/` |
| `scripts/share-pages.ts` | The share pages under `leer/` |
| `scripts/images.ts`, `scripts/source-guard.ts` | AVIF/WebP encoding; the refusal of an unpublished author clone |
| `scripts/parity.ts`, `scripts/chrome.ts` | Every page compared with real Harlowe in headless Chrome; the Chrome driver it shares with `play` |
| `tests/` | Vitest, on `tests/fixtures/mini.twee` — a story written for the tests — and the fixture series in `tests/fixtures/stories` that CI verifies |
| `tools/worlds/` | The tools that make a world — `generate`, `fetch`, `view`, `fit`, `cutout`; the worlds themselves are kept in the Drive folder (`IF_WORLDS_DIR`) |

## Commands

```bash
npm ci                 # once
npm run stories        # validate + build stories/ into public/stories/, pictures encoded as AVIF and WebP (cached in node_modules/.cache)
npm run dev            # local site with hot reload
npm run build          # stories (no drafts) + typecheck + dist/
npm run build:drafts   # the same, drafts included — never upload this one publicly
npm run preview        # serve dist/ on 127.0.0.1:4173, with the response headers of public/_headers
npm run deploy:login   # once: log wrangler in to Cloudflare
npm run chapter -- <series> [NN] [--ref <branch>] [--quick | --gate]   # where a chapter stands and who moves next, from any branch of the author's
npm run verify         # the gate before a deploy: build, explore --strict, parity, every ending played
npm run deploy         # verify (sources must be the author's published branch), upload to Cloudflare, check the live site
npm run check:live     # the live site against dist/: chapters, versions, headers, page files, share pages (read-only)
npm run explore        # path report for every series (or: npm run explore -- <series>; --strict fails on what must be fixed)
npm run prompts -- <series>   # image prompts for the planned images, from the art bible
npm test               # engine and reader tests
npm run play           # drafts included: every ending of each published chapter played in headless Chrome, in 3D where it has a GPU (needs Chrome)
npm run worlds:lock [-- <series>]              # pin the worlds in the worlds folder into worlds.lock.json (after adding or replacing one)
npm run fit -- <scene>                         # find the camera that makes a world reproduce its picture
npm run parity [-- <series> --harlowe <Twine build.html>]   # every page compared with real Harlowe, line breaks included
npm run scenes:draft -- <series> <chapter>    # a first scene file from the art bible, hotspots still to place
npm run art -- <series> [ids] [--dry-run]     # generate planned images (paid; the key is read from the Keychain)
npm run costs [-- --story S --chapter NN --month YYYY-MM]   # what the paid APIs have cost, from the ledger in the worlds folder
npm run costs -- --reconcile                  # the ledger's Gemini rows against Google's usage meter (read-only; needs gcloud)
```

Scripts run TypeScript directly on Node ≥ 24 (type stripping), no build step.

What changed, release by release: [`release-notes.md`](release-notes.md).
