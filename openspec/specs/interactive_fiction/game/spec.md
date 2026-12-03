# Capability: game

The game layer a series adds over its chapters without touching the story:
sound, documents, the condition and inventory read from the story's own
variables, the text as subtitles, settings, the title screen, and what a reader has
discovered. Its configuration lives in the series folder (`game.json`, out of
git) and is validated at build like the scenes.

- **Source:** `packages/interactive_fiction/src/engine/game.ts`,
  `packages/interactive_fiction/src/app/` (`audio`, `settings`, `hud`, `panels`, `main`)
- **Verified by:** `packages/interactive_fiction/tests/game.test.ts`

---

### Requirement: The game config is checked against the story at build

The build SHALL fail when the config names a passage that does not exist, a
condition, inventory or Game Over variable no chapter sets, a Game Over
passage no chapter has or a threshold that is not a number, an ambience the reader cannot
play, a title image that is missing, or an item description whose quote is no
longer in the text. Of a variable named as a key inside a datamap (`state's
sanity`) only the variable can be checked at build: its keys exist at run time. Descriptions shown to the reader SHALL be sentences quoted
from the story, never invented prose.

#### Scenario: a broken config
- **WHEN** any of those is wrong
- **THEN** the build reports each one
- *Verifies:* `game.test.ts: missing passages, unset variables, unknown sounds, changed quotes and missing art are errors`,
  `game.test.ts: a consistent config passes`,
  `game.test.ts: an address into a datamap is checked by its variable, and a Game Over rule by its passage`

### Requirement: Sound is synthesized, follows the room, and waits for the reader

Ambience SHALL come from the scene's room, else the passage's tags, else the
series default, and SHALL crossfade when it changes. Doors, steps, scare
stings and a heartbeat are synthesized with the Web Audio API — no audio files.
Nothing SHALL sound before the reader's first tap or key (browsers forbid it);
a sting SHALL play only on arriving at a passage the config names, never on
undo or resume; the switch in the corner mutes, and the choice is remembered;
audio is suspended while the page is hidden.

#### Scenario: picking the ambience and the stings
- **WHEN** a passage is shown
- **THEN** its ambience is the room's, the tags', or the default, and a sting fires only where configured
- *Verifies:* `game.test.ts: ambience comes from the room, then the passage's tags, then the default`,
  `game.test.ts: stings and documents fire only on the passages configured for them`

### Requirement: Condition and inventory are the author's own

The condition SHALL be read from where the config says the story keeps it — a
story variable, or a key inside its datamaps (`state's sanity`) — and
shown with the author's own word for each value; an unknown value shows none.
The inventory SHALL be the story's own array of item names, read the same way,
absent in chapters that do not track one. A chapter that does not keep the
variable, or whose datamap lacks the key, has neither, and nothing fails.

#### Scenario: reading them from the story
- **WHEN** the variables hold a value
- **THEN** the condition label and the item list come from them unchanged
- *Verifies:* `game.test.ts: the condition is the author's own state for the variable's value`,
  `game.test.ts: the inventory is read from the story's array, and absent when the chapter has none`,
  `game.test.ts: the condition and the inventory may live inside a datamap, and a chapter without it has neither`

### Requirement: Text is read paragraph by paragraph, and nothing is ever hidden for good

A passage's text SHALL appear as subtitles over the room, one paragraph at a
time: split at line breaks among the passage's top-level nodes, short lines
joined to the next (about 300 characters at least), and never inside an
element, so the author's own HTML appears whole; a component of the author's
own (a book page, a wall of writing) gets a subtitle to itself. Space, Enter
or "Continuar" shows the next paragraph. The things to touch in the room SHALL
wait until the text is read, and the text can be put away to look at the room
and brought back. Every node is moved, in order, never dropped: the text was
checked word for word against the engine's output, which matches Harlowe's.

#### Scenario: splitting without losing anything
- **WHEN** a passage is split into paragraphs
- **THEN** its text and markup are unchanged once revealed, and an element is never cut
- *Verifies:* `pacing.test.ts: paragraphs split at line breaks, short lines are joined, and nothing is lost, in order`,
  `pacing.test.ts: an element is never split, even with blank lines inside it`

### Requirement: Status and documents

When a chapter tracks the configured condition or inventory, the room SHALL
show a heartbeat line coloured by the condition's level and the author's word
for it; it opens a status sheet with the inventory, where examining an item
shows its quoted sentence (or only its name). The author's own HUD SHALL be
hidden only when the config names its selector. A passage the config lists as
a document SHALL be read whole on its own sheet over the room, under its
title, its links still working. A heartbeat sounds at the condition's worst
levels.

#### Scenario: which passages are documents
- **WHEN** a passage is shown
- **THEN** it is a document only if the config lists it for that chapter
- *Verifies:* `game.test.ts: stings and documents fire only on the passages configured for them`

### Requirement: A title screen and the reader's settings

The site SHALL open on the title screen of the series a link names, else of
its first: the series title over its first room (the title picture until the
room is ready), the author, an optional content warning, and Continuar (the
chapter read last) or Empezar standing out, with Nueva partida (which asks for
a second tap before wiping chapter 1's progress, since embedded viewers block
browser dialogs), Capítulos, Finales y logros, Ajustes and Créditos under it.
The menu SHALL be reachable from a chapter at any time, the game being saved
at every passage. Settings — volume, sound on or off, text size, effects —
SHALL apply at once and be kept in one guarded browser key; settings the 2D
reader kept and this one does not have are left as they are and ignored.

A series MAY credit the people who made it — name, role and links to their
profiles — in its `series.json`. They SHALL be shown as cards at the top of
Créditos, with links opening in a new tab, the author first. The build SHALL refuse a credit without a name or
a role, or a link that is not an https URL, so a typo never ships a broken or
unsafe link under somebody's name.

#### Scenario: a credit with a broken link
- **WHEN** a credit has no name or role, or a link that is not https
- **THEN** the build names the credit and the problem
- *Verifies:* `series.test.ts: every credit needs a name and a role, and every link an https URL`

### Requirement: What there is to discover, and what the reader found, without spoilers

The build SHALL explore every chapter (drafts too, in order, each tried with
the previous chapter's codes) and embed what it holds: its end codes, or its
ending passages when it has no code, and how many passages a reader can land
on. The reader SHALL accumulate, apart from progress so undo and restart never
lose them, every ending and passage reached. At a chapter's end the last
subtitle shows the code and the way on, and "Tu camino" opens from it as a
sheet with the ending, how many endings there are with the unfound ones as "???",
the choices made (kept with each undo step, so undo forgets them), and how
much was seen. A page of endings and achievements covers the series; the
achievements are generic, derived from what the engine knows: a chapter
finished, every ending found, every passage seen, every chapter finished.

#### Scenario: what a chapter holds
- **WHEN** a chapter is explored at build
- **THEN** its endings are its codes, or its ending passages, and its passage count is the passages a reader lands on
- *Verifies:* `discoveries.test.ts: a chapter's endings are its end codes, or its ending passages when it has none`

#### Scenario: no spoilers
- **WHEN** the reader has found some endings
- **THEN** the others are shown as unknown, and the counts are of what was seen
- *Verifies:* `discoveries.test.ts: the summary hides the endings not found yet and counts what was seen`

#### Scenario: achievements
- **WHEN** chapters are finished, endings found and passages seen
- **THEN** the matching achievements are earned and the rest stay locked
- *Verifies:* `discoveries.test.ts: achievements come from finishing, finding every ending and seeing every passage`
