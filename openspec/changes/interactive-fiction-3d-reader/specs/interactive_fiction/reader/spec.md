## MODIFIED Requirements

### Requirement: One gate runs before a deploy, and the live site is checked after it

`npm run verify` SHALL build the site as it will be uploaded, explore every
published chapter strictly, compare every page with real Harlowe and play the
built site to every ending in a real browser, stopping at the first step that
fails. `npm run deploy` SHALL run it before uploading. Playing SHALL make each
choice where a reader finds it — on its thing in the room, else in the text —
and SHALL fail on a choice found nowhere, a hotspot with no place in its room,
a fade between rooms that never lifts, an ending without its way on, a console
error, and, on a machine whose browser can draw 3D, a scene with a world that
was shown as a picture: the fallback must not hide a broken room. Strict
exploration SHALL fail on an unreachable passage, a runtime error, an
exploration cut short, a chapter with no ending, a page with nothing to click
and no end code in a chapter that ends with codes, a code of the previous
chapter treated like a wrong one, and on having no published chapter to check;
a draft is reported and never fails. After the upload, `npm run check:live`
SHALL compare the live site with the build, read-only.

(Scenarios unchanged.)

### Requirement: Stories stay out of the repository, and drafts out of the build

(Text unchanged. The scenario "The 3D draft's preview is a public URL too" is
removed with the preview Worker: the one build leaves drafts out itself, and
`check:live` fails on a draft that is live.)

### Requirement: The reader keeps progress, and carries the end code

Progress SHALL be saved per chapter in the browser as the state *before* the
current passage rendered, so resuming never re-applies its assignments. The
storage keys and the shape of a saved game SHALL stay the ones the 2D reader
wrote, since readers have games saved at the site's address: a game saved by
the 2D reader SHALL resume in the 3D reader at its passage, with its undo
steps, its end codes, its discoveries and its settings, and a move SHALL add a
step to that history rather than replace it. A game saved before the chapter
changed SHALL resume with the variables added since at their starting value,
in every undo step too, rather than failing on the first passage that reads
one. An end code, once earned, SHALL be kept apart from progress so undo never
loses it, and SHALL be written into the next chapter's code field while that
field is empty. A link-less passage before the end code is set SHALL read as a
path not yet written, not as the end of the chapter. Restart SHALL ask for
confirmation inside the page, since embedded viewers block browser dialogs. A
chapter that cannot be loaded SHALL say so instead of leaving the page blank.
These rules are pure functions on the progress (`src/app/progression.ts`),
tested without a browser.

#### Scenario: a game saved by the 2D reader
- **WHEN** the 3D reader opens on storage the 2D reader wrote
- **THEN** each chapter resumes where it was, undo steps back through the 2D reader's own steps, and the codes, discoveries and last chapter are read as they are
- *Verifies:* `saves.test.ts: a game saved by the 2D reader resumes at its passage, with its undo steps`,
  `saves.test.ts: the 2D reader's codes, discoveries and last chapter are read as they are`,
  `saves.test.ts: a move adds a step to the 2D reader's history instead of replacing it`

(Other scenarios unchanged.)

### Requirement: A shared link shows what it leads to

(Text unchanged, except: the reader SHALL open the chapter a link names,
`#/<series>/<chapter>`, where that chapter was left, and its title screen for
anything else.)

#### Scenario: A link into the reader
- **WHEN** the page is opened with a fragment naming a series and a chapter it holds, or with anything else
- **THEN** that chapter opens where it was left, or the title screen does
- *Verifies:* `page.test.ts: a link to a chapter opens that chapter, and anything else the title`

#### Scenario: Sharing from the end of a chapter
- **WHEN** the link is copied, or cannot be
- **THEN** a visible status says so and clears after two seconds, or the link stays on screen in a selected read-only field
- *Verifies:* `dom.test.ts: a copied link is reported in a visible status that clears itself`,
  `dom.test.ts: a link that could not be copied stays on screen in a selected read-only field, once`

### Requirement: The story is read over its rooms, and anyone can read and operate it

(Replaces "The story is set like a book, and anyone can read and operate it".)

The reader SHALL change how the story looks and never what it says: the
passages, their order and the chapter versions are the author's.

- **Type.** Text is set in a self-hosted reading face with a display face for
  the title and headings (no font is fetched from another origin), in a line
  no longer than the eye crosses, over a shade that keeps it readable on any
  room.
- **Colour.** A text colour the story sets inline that falls under WCAG AA
  (4.5:1) against what is painted behind it SHALL be moved along its own hue
  just far enough to reach it; a colour that already reads is left exactly as
  set. A translucent background counts as the colour it makes over what is
  under it.
- **Front matter.** The title screen names the author (the first credit)
  under the title; the chapters panel lists each chapter with its number, its
  title and where the reader is in it; the credits show the author first.
- **Operation.** Every control has an accessible name and a visible focus
  ring; the menu's panels and the sheets (the status, a document, "Tu
  camino") are modal dialogs that keep focus inside, close on Escape or on a
  click around them, and give focus back; while restart or a new game asks
  for its second tap, the question is the button's name and the live region
  reads it; the page has one `<main>`; page zoom is not disabled; under
  reduced motion movement stops while colour and opacity changes stay.

#### Scenario: Text colours
(unchanged)

#### Scenario: Controls
- **WHEN** the page is read
- **THEN** every control has a name and the sound switch says whether it is pressed
- *Verifies:* `page.test.ts: every control of the page has a name, and the sound switch says whether it is pressed`

#### Scenario: Restart asks again
- **WHEN** restart is tapped once
- **THEN** its visible question becomes its name, the live region reads it, and after 4 s it rests with its name back
- *Verifies:* `dom.test.ts: an armed restart is named by its question, which the live region reads, and rests again after 4 s`

#### Scenario: Sheets
- **WHEN** a panel or a sheet is opened and closed
- **THEN** it is a native modal `<dialog>`, named, closed by a `<form method="dialog">` button, Escape or a tap around it (`closedby="any"`, done by hand where the browser lacks it), and closing it removes it and returns focus to what opened it
- *Verifies:* `dom.test.ts: a sheet opens as a modal dialog, and closing it removes it and gives focus back`,
  `dom.test.ts: where the browser lacks closedby, a press and release outside a light-dismiss sheet close it; one inside does not`,
  `dom.test.ts: the status sheet is a native dialog: named, light-dismissed, closed by a dialog form`

(The scenarios "Paragraph rhythm", "Chapter numbers" and "A new page" are
removed with the pages they described.)

### Requirement: The site is served with restrictive headers

Every file SHALL be served with a Content-Security-Policy that denies by default and
allows only this origin (plus a `data:` favicon and inline styles, which the chapter
stylesheet and story markup need), forbids framing, and adds `nosniff`, a referrer
policy, a permissions policy denying camera, microphone, geolocation, payment and
USB, and HSTS. The 3D renderer compiles WebAssembly and runs workers it starts
from blobs: the policy SHALL allow exactly that — WebAssembly compilation, and
workers from this origin and from blobs — and SHALL still forbid `eval`, inline
scripts and every other origin. The reader's own source SHALL NOT load an inline
script, a remote host or code built from strings, because the policy would block
it at runtime and the reader would fail only in production.

#### Scenario: the headers
- **WHEN** the headers file is read
- **THEN** framing, sniffing and referrer leaks are forbidden, HTTPS is enforced and `frame-ancestors` is `'none'`
- **THEN** the policy denies by default, allows scripts and connections from this origin only, WebAssembly, workers from this origin and blobs, and images from this origin and `data:`
- **THEN** camera, microphone, geolocation, payment and USB are denied
- *Verifies:* `headers.test.ts: every response forbids framing, sniffing and referrer leaks, and uses HTTPS`,
  `headers.test.ts: the policy denies by default and allows only this origin, plus what the 3D renderer needs to compile and run its workers`,
  `headers.test.ts: the powerful browser features the reader never uses are denied`

(The scenario "the source matches the policy" is unchanged.)
