# Proposal: the 3D reader is the game; the 2D reader UI is retired

## Why

Chapters 1 and 2 play fully in 3D in an experiment beside the reader
(`experiments/draft3d`, its own preview Worker): every room a World Labs world
grown from its picture, characters as sharp cut-outs. The owner decided, and
the author agreed, that the game ships as **3D only**. An earlier version of
this change kept the 2D point-and-click reader as a fallback and as a setting
("Modo ligero"); that plan is superseded. Two readers of one story drift
apart, and the draft already runs on the reader's own engine, saves, settings,
sound, progression and menu, so promoting it costs less than folding 3D into
the 2D reader.

Readers have games saved at `interactive-fiction.jorgelillo.workers.dev`.
Browser storage is per origin, so the 3D reader has to be served there, with
the storage keys and the save format the 2D reader wrote, or they lose their
place.

## What changes

- The package's one build is the 3D reader, served by the main Worker. The 2D
  reader's pages (toolbar, text column, image with clickable rectangles,
  chapter index, text-only mode) are removed. The engine, the build, the
  checks and the art tools stay.
- A game saved by the 2D reader resumes in the 3D reader at the same passage,
  with its undo steps, end codes, discoveries and settings.
- What the 2D reader had and the draft lacked is added to the 3D reader:
  undo, the status sheet with the inventory, documents on their own sheet, the
  end of a chapter with "Tu camino" and sharing, the typed end code, links to
  a chapter (`#/<series>/<chapter>`, which the share pages use), the notice
  when a chapter was rewritten under a save, and a way back to the menu at any
  time.
- A device where 3D cannot run, a world that fails to load, and a lost
  graphics context all show the scene's still picture with every choice in
  the text. Nothing is ever a black screen or an error.
- The room is operable without a pointer: the arrow keys turn the view,
  everything to touch is a named button in the tab order, panels and sheets
  are modal dialogs, each new passage takes the focus and is announced.
- The response headers allow what the 3D renderer needs (WebAssembly and its
  workers) and nothing else.
- CI typechecks, tests and plays the 3D reader; the draft's separate package,
  lockfile and preview Worker configuration are removed.
- A published chapter of a series that has worlds ships only when every one of
  its scenes has one.
- Rooms load light first, then sharpen, where a light file exists (see
  decision 3).

## Decisions for the owner

1. **Devices without WebGL2: a minimal fallback, or a message?**
   *Recommended, and what this change builds:* the fallback — the scene's
   still picture and the passage's text, with every choice as a link in the
   text. It costs little (the picture is already published, the text is the
   same subtitles), it is also what a failed download and a lost graphics
   context need, and it is what lets CI play every ending without a GPU. It is
   deliberately not the 2D reader: no clickable areas on the picture.
   *The alternative:* a single message ("este dispositivo no puede mostrar el
   juego"), which is less code still but strands a reader with a saved game on
   an old phone, and leaves the failed-download and lost-context cases as a
   black screen to design separately.
2. **When the main URL switches, and the preview Worker.** Nothing in this
   change deploys. The switch is one `npm run deploy` of the main Worker, on
   the owner's word. The preview Worker
   `interactive-fiction-draft3d.jorgelillo.workers.dev` is then deleted by the
   owner in Cloudflare; its configuration is already gone from the repository.
3. **Where the light worlds live.** The reader shows a room at 100k splats
   first and sharpens to 500k when a `-100k.spz` sits beside the `-500k.spz`.
   The sixteen light files exist only on this Mac, in the gitignored
   workbench (`experiments/draft3d/worlds/`), where a local build finds them.
   A public deploy takes the story from the author's default branch, so until
   they have a home there (his repository, a bucket, LFS — the owner is
   deciding) a deploy made from another machine serves every room at 500k
   (about 7.5 MB), which the loader handles.
4. **Phones held upright.** The game stays landscape-only on a phone, with the
   screen that asks to turn it, as in the draft. Supporting portrait is a
   separate change.
5. **What is dropped with the 2D pages**, for the owner to confirm: the
   text-only mode and its "Escenas" setting, the "Texto: de golpe" and
   "Opciones: también como botones" settings, the page effects that followed
   the condition (greying, swaying), the door animation (the fade and the door
   sound stay), and the index of several series (the site plays the series a
   link names, else the first).

## Not in scope

Native apps; generating worlds at build or on the reader's device (worlds are
made offline with the `scene-3d` skill and live with the story); moving
characters; the Harlowe engine's macros and the picture-to-3D generator, which
other changes are extending.
