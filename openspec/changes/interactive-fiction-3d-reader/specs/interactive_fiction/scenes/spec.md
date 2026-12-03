## MODIFIED Requirements

### Requirement: Only what the passage offers can be touched

(Replaces "Only what the passage offers can be clicked".)

A hotspot SHALL appear only when some of its targets are links the passage
offers in this render. Touching it SHALL list the choices it holds — one, or
several at once: the three exits of one door, the answers given to one
character — so every choice tied to something visible is played from the room
and none is left in the text only because two of them share an object. A
hotspot MAY instead name a `view`, another scene of the file: it SHALL appear
only when that view holds a choice the passage offers, and SHALL offer those
choices. Links with no hotspot, and `(link:)` reveals, SHALL stay available as
links in the text. Without this, a thing placed in the room would bypass the
story's own conditions. A choice the room holds is not repeated in the text;
where the scene is shown as its still picture, no hotspot is shown and every
choice is in the text.

(Scenarios unchanged: they verify `hotspotsFor`, which the room uses as the
picture did.)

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

(Scenarios unchanged.)

### Requirement: Moving between rooms sounds the door; views of one room do not

(Replaces "Moving between rooms plays the door; views of one room do not".)

Each scene MAY name its `room`. Every change of scene SHALL fade through
black, so it reads as a step and never as a freeze, with a thin line only
while the next room is still downloading. Moving between scenes of two
different rooms SHALL also sound the door; two views of the same room, or a
scene with no room, SHALL change without it.
