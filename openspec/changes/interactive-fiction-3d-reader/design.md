# Design

## The draft is promoted, not folded in

The draft's page becomes the package's page, and what the 2D reader did that
the draft did not is added to it. The other way round — teaching the 2D
reader's pages to show a world — would keep two layouts alive behind one
switch, which is the drift this change exists to end.

The pure parts the two shared are the contract and stay where they are: the
engine, `progression`, `save`, `storage`, `settings`, `audio`, the paragraph
split, the contrast fix, the picture encodings, the build and its checks.

## Where things live

Worlds, their manifest (`worlds.json`) and the characters' cut-outs live with
the story, in the author's `web/3d/`, like the pictures. The stories build
reads them through the series link, checks them as it checks scene files, and
writes what the page needs beside the chapters. Nothing of the story enters
this repository. A series with no `3d/` folder is still built — the fixture
series CI plays has none — and every one of its scenes is then a picture.

The tools that make worlds (`generate`, `fit`, `fetch`, `view`, `cutout`)
move as they are to `tools/worlds/`, and `experiments/draft3d/` is gone. The
world binaries are kept outside any repository, in the owner's Drive, and
found through `IF_WORLDS_DIR`.

## Trade-offs the behaviour depends on

- **One origin, one save format.** The storage prefix and the shape of a saved
  game are frozen: the 3D reader reads and writes exactly what the 2D reader
  did. This replaces the earlier decision not to migrate 2D saves. Settings
  the 3D reader no longer has are left in storage and ignored.
- **The fallback is a degraded reading, not a second game.** A still picture
  and text choices are what every failure mode shares (no WebGL2, a download
  that fails, a context the system takes away), so it is one path to keep
  working, and CI exercises it on every run. Once a visit has fallen back it
  stays there until the page is reloaded: flipping between the two mid-chapter
  is worse than either.
- **Booting never needs 3D.** The renderer is fetched only after the device
  has shown it can run it, so the title, the menu and the fallback work on
  anything, and a device that cannot use the renderer does not download it.
- **Publishing gate.** In a series that has worlds, a published chapter with a
  scene that has none stops the build, naming the scenes; the author marks the
  chapter a draft to preview it. The earlier wording left the chapter out
  silently, which would also have broken the code carried into the next one.
- **The policy opens only what was seen to be blocked.** The renderer compiles
  WebAssembly and starts workers from blobs; each directive added to the
  policy is one a real run with the headers showed to be needed.
- **Quality by connection.** A world with a light file shows it first and
  sharpens; on a slow connection it stays light. The light file is optional
  per world, so the files can arrive after the loader (proposal, decision 3).
- **No preview-first rule.** The earlier wording made every change pass
  through the preview Worker and the author's review before the main URL. The
  owner and the author have made that call for the switch itself; afterwards a
  preview is `wrangler deploy --name …` of a drafts build, as before.
