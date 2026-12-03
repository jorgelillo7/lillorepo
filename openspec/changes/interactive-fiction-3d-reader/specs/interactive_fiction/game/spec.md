## MODIFIED Requirements

### Requirement: Sound is synthesized, follows the room, and waits for the reader

(Text unchanged, except: the sound switch is in the corner of the room, and a
step or a sting sounds on arriving at a passage, never on undo or resume.)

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
(unchanged)

(The scenario "reading" is removed with the "Mostrar todo" control and the
"de golpe" setting.)

### Requirement: Status and documents

(Replaces "Status, documents and the condition on screen".)

When a chapter tracks the configured condition or inventory, the room SHALL
show a heartbeat line coloured by the condition's level and the author's word
for it; it opens a status sheet with the inventory, where examining an item
shows its quoted sentence (or only its name). The author's own HUD SHALL be
hidden only when the config names its selector. A passage the config lists as
a document SHALL be read whole on its own sheet over the room, under its
title, its links still working. A heartbeat sounds at the condition's worst
levels.

#### Scenario: which passages are documents
(unchanged)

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

(The paragraph on credits and its scenario are unchanged.)

### Requirement: What there is to discover, and what the reader found, without spoilers

(Text unchanged, except: at a chapter's end the last subtitle shows the code
and the way on, and "Tu camino" opens as a sheet from it.)
