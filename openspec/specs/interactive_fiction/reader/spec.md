# Capability: reader

A static web reader for interactive stories written in Twine 2 with the
Harlowe 3 format. It imports the author's Twee source or a published HTML
build, refuses at build time what it cannot run, plays every path to test a
chapter, and serves a whole series from one site with autosave, undo and the
end code of one chapter carried into the next. Each scene is played in its 3D
room ([`rooms3d`](../rooms3d/spec.md)); this capability is everything under
that: the import, the runtime, the checks, the saves and how the page is
served and operated.

- **Source:** `packages/interactive_fiction/src/engine/` (`source`, `markup`,
  `expr`, `runtime`, `address`, `validate`, `explore`), `packages/interactive_fiction/src/app/`,
  `packages/interactive_fiction/scripts/build-stories.ts`,
  `packages/interactive_fiction/scripts/explore.ts`,
  `packages/interactive_fiction/public/_headers`
- **Verified by:** `packages/interactive_fiction/tests/*.test.ts` (Vitest, on a
  fixture story written for the tests — the stories themselves are not in the
  repo)

---

### Requirement: Both Twine formats are read, and story JavaScript is never run

The importer SHALL read a Twee 3 file and a published Twine 2 HTML build into
the same story shape (title, start passage, tags, stylesheet), and — as Tweego
takes them — a list of folders and files whose `.twee` passages and `.css`
stylesheets make one chapter, so an author who splits a
chapter by scene publishes his source as written, with no generated copy to
keep in step.

The reader runs no story JavaScript. A Twee passage tagged `script` SHALL be
left out of the story and named by the build: the author keeps such a passage
for his own Harlowe build, and what it does there the reader does itself (the
Game Over rule below is the one case so far). A `.js` file among a chapter's
sources and a published HTML build that carries a script SHALL still be
refused: nothing was agreed about them, and a story missing its script
misbehaves silently.

#### Scenario: Twee source
- **WHEN** a Twee 3 file is imported
- **THEN** title, start, tags and stylesheet are read and the special passages dropped
- *Verifies:* `source.test.ts: reads title, start, tags and the stylesheet, and drops the special passages`,
  `source.test.ts: parseStory tells the two formats apart`

#### Scenario: Tweego sources
- **WHEN** a chapter is a list of folders and files
- **THEN** their passages and stylesheets make one story in the order given, and a script file among them is refused
- *Verifies:* `series.test.ts: passages, stylesheets and scripts from several files make one story, in the order given`,
  `series.test.ts: a script file among the sources is refused: only a script passage is left out`

#### Scenario: published HTML
- **WHEN** a published HTML build is imported
- **THEN** passages are unescaped and the start is found by its pid
- *Verifies:* `source.test.ts: unescapes passages and finds the start by pid`

#### Scenario: a script passage
- **WHEN** a Twee story has a non-empty passage tagged `script`
- **THEN** the passage is not part of the story, and its name is kept for the build to report
- *Verifies:* `source.test.ts: a script passage is left out and named, so the build can say the reader does not run it`

#### Scenario: a published build with a script
- **WHEN** a published HTML build carries story JavaScript
- **THEN** the import fails
- *Verifies:* `source.test.ts: a published build that carries JavaScript is refused rather than run without it`

### Requirement: What the reader cannot run fails the build, by passage

The build SHALL validate every chapter and stop on: a macro outside the
supported subset, a changer without its hook, a link (including one inside a
string later printed) to a passage that does not exist, and a variable read but
never set. A silent mis-render is the failure this prevents: the reader would
show something the author did not write, and nobody would know. The supported
macros and their aliases are listed once (`src/engine/macros.ts`); parser,
validator and runtime all read that list.

The supported macros SHALL be:

- **changers:** `if`, `unless`, `else`, `else-if`, `for`, `link`, `text-colour`,
  `replace` (only `(replace: ?name)[]`, to empty a named hook);
- **commands:** `set`, `display`, `goto` (also `go-to`), `print`, `verbatim-print`, `input`,
  `link-goto`, `restart`;
- **values:** `a`, `str`, `num`, `uppercase`, `cond`, `find`, `dm`, `dm-names`,
  `dm-values`, `min`, `max`, `range`, `subarray`, `split`, `joined`,
  `str-replaced`, `folded`, `count`, `passages`, `passage`;
- **keywords:** `it`, `its`, `whitespace`, `visits` (also `visit`).

A `(link-goto:)` SHALL count as a link: its target is checked like any other.
A `(replace:)` with something to put in the hook, or naming a hook the chapter
does not have, SHALL be an error, and so SHALL be a way to name a hook other
than `|name>[ ]`.

#### Scenario: unsupported syntax and broken links
- **WHEN** a chapter uses an unsupported macro, a hookless changer, or links to a missing passage
- **THEN** validation reports an error naming it
- *Verifies:* `validate.test.ts: an unsupported macro is an error, not a silent mis-render`,
  `validate.test.ts: a macro written in a syntax the reader does not run is refused at build`,
  `validate.test.ts: aliases are the same macro as their main name`,
  `validate.test.ts: a changer with no hook is an error`,
  `validate.test.ts: a link to a missing passage is an error, including links inside strings`,
  `validate.test.ts: a (link-goto:) to a missing passage is an error`,
  `validate.test.ts: replace may only empty a hook the chapter has`,
  `validate.test.ts: a link inside a named hook is still checked`,
  `validate.test.ts: the fixture story is clean`

#### Scenario: a typo in a variable
- **WHEN** a variable is read and never set, also inside a lambda
- **THEN** validation reports an error
- *Verifies:* `validate.test.ts: a variable read but never set is an error`,
  `validate.test.ts: lambdas, type checks and position names validate, and a variable read inside a lambda still counts`

### Requirement: The runtime follows Harlowe on the supported subset

The runtime SHALL render the supported subset as Harlowe does: startup passages
first, header passages above every passage, newlines as breaks except inside
collapsed blocks — which collapse their own markup, not what a `(display:)` or
`(print:)` inside them produces — bare hooks shown without their brackets,
`else`/`else-if` chained to the previous condition among
siblings, `cond` returning its first true branch, `print` re-parsing strings as
markup, `goto` keeping what was set before it, `(link:)` running its hook on
click, `display` sharing state, `(input: bind)` bound to its variable, and
datamaps read and set by key with `'s`, copied on assignment so that setting a
key changes only that variable. An unset variable, or a key the datamap does
not have, SHALL fail loudly rather than print nothing.

What a story computes with SHALL give Harlowe 3's results, edge cases included,
because a chapter's shared logic (its end code, what it inherits from the
previous one) is built from them:

- `min` and `max` take numbers only; `range` counts up between its two whole
  numbers whichever comes first; `subarray` takes positions from 1 or, negative,
  from the end, and never 0.
- `split` keeps the piece before a leading separator and drops the one after a
  trailing separator; `joined` puts its first string between the others;
  `str-replaced` replaces every match, or the first n when it starts with a
  number. The `whitespace` pattern is one whitespace character.
- `folded` starts from its first value and feeds each of the others to a
  `_item making _total via …` lambda. A `where` lambda needs no temp variable:
  `it` and `its name` are the item.
- `dm-names` and `dm-values` list a datamap in one order: numbers by value,
  then letters whatever their case. `+` on two datamaps gives one where the
  right side wins.
- `'s 1st`, `'s 2ndlast`, `'s last`, `'s 1stto2ndlast` and `'s length` read arrays and strings.
- `is a` and `is not a` tell a value's type (`datamap`, `array`, `string`,
  `number`, `boolean` and their short names). On a story variable never set they
  answer as for Harlowe's default 0, since that is how a story asks whether a
  variable was set yet; every other read of an unset variable still fails.
- Temp variables are scoped as in Harlowe: a hook, a lambda or a displayed
  passage reads and sets the ones around it, and the ones it creates end with
  it. Header, passage and footer share one scope.
- `(passages:)` gives every passage as a datamap of `name`, `source` and
  `tags`, in that same order by name, filtered by a `where` lambda;
  `(passage:)` is the passage being visited — not the header, footer or
  displayed passage that asks.
- `visits` is how often the passage being visited has been visited, this
  visit included. Only passages that name it, in their own text or in a passage
  they display by its name, are counted; reading it while visiting any other
  SHALL fail, never give a wrong number. The count SHALL live in the state from before the passage rendered,
  so resuming or undoing renders the same count and never adds a visit.
- A hook may have a name, `|name>[ ]`, on its own or after a condition or a
  colour. `(replace: ?name)[]` SHALL empty every hook of that name already on
  the page, compared as Harlowe does (case, dashes and underscores aside), and
  their choices SHALL be gone from the text, from the room and from what the
  explorer plays, whether it runs as the page renders or in a clicked `(link:)`.
- `count` tells how many items of an array equal any of the values given, or how
  often strings appear in a string.
- An array minus an array drops every item equal to one the second lists, as
  in Harlowe; `-` on anything else needs two numbers.
- `verbatim-print` shows its value as written, with no markup read from it;
  `link-goto` is a link to a passage; a `footer` passage is rendered below
  every passage. Several `startup`, `header` or `footer` passages run in order
  of name, not of the source.
- `(restart:)` inside a clicked `(link:)` SHALL tell the caller to start the
  story over with nothing kept of its state; anywhere else it is refused. The
  explorer follows it back to the first passage.

Two known differences from Harlowe remain. A datamap name that is a number and
the same number as a string are one name here and two in Harlowe, so
`(dm:"1", …) contains 1` is true here and false there, silently: a story must
not rely on telling them apart. And `_word` straight after a letter in printed
text is text here, where Harlowe reads a temp variable and fails.

`npm run parity` SHALL compare the reader with a real Harlowe build page by
page: every distinct page the explorer reaches is rendered by both in headless
Chrome, with the page's state set through a startup passage, and the visible
text is compared line by line, line breaks included. A word-by-word check had
missed paragraphs run together in the author's chapter 2; this one finds them
(30 of its 69 pages) and passes once they are fixed.

#### Scenario: markup and state
- **WHEN** a passage uses breaks, collapsed blocks, styles, raw HTML, colours, variables and conditions
- **THEN** it renders as Harlowe does
- *Verifies:* `runtime.test.ts: a newline is a line break, but not inside a collapsed block`,
  `runtime.test.ts: (num:) turns a string into a number, and says so when it cannot`,
  `runtime.test.ts: % is the remainder, worked out before a sum as * and / are`,
  `runtime.test.ts: asterisks around text are emphasis, and one nothing closes is text`,
  `runtime.test.ts: text between backticks is printed as written, with no markup in it`,
  `runtime.test.ts: a backslash at the end or the start of a line joins the two, and any other is text`,
  `runtime.test.ts: a collapsed block keeps the line breaks of what it displays or prints, as Harlowe does`,
  `runtime.test.ts: a bare hook shows its text without the brackets, as Harlowe does`,
  `runtime.test.ts: a lone bracket with no hook to close is plain text`,
  `runtime.test.ts: bold, italic and raw HTML pass through`,
  `runtime.test.ts: a bare variable prints escaped, inside raw HTML too`,
  `runtime.test.ts: text-colour wraps its hook in the Harlowe colour`,
  `runtime.test.ts: startup passages run once before the first passage`,
  `runtime.test.ts: arrays concatenate with + and filter with find`,
  `runtime.test.ts: else and else-if follow the previous condition among siblings`,
  `runtime.test.ts: cond returns the first true branch, and a code hook renders as markup`,
  `runtime.test.ts: using an unset variable fails loudly instead of printing nothing`

#### Scenario: datamaps
- **WHEN** a passage builds a `(dm:)`, reads and sets its keys with `'s`, or compares and searches it
- **THEN** it renders as Harlowe does, and a missing key fails loudly
- *Verifies:* `runtime.test.ts: (dm:) builds a map read with 's, in macros and in prose`,
  `runtime.test.ts: setting a key changes only that variable, as Harlowe copies maps on assignment`,
  `runtime.test.ts: a key can be computed, it is the key's current value, and nested maps update in place`,
  `runtime.test.ts: is in, contains and equality work on map values and keys`,
  `runtime.test.ts: a missing key fails loudly`,
  `runtime.test.ts: a single-quoted string is still a string`,
  `validate.test.ts: a datamap key set with 's counts its variable as set`

#### Scenario: links and navigation
- **WHEN** a passage builds links in arrays, goes to another, reveals a hook, displays another, or binds an input
- **THEN** the actions offered and the state match Harlowe
- *Verifies:* `runtime.test.ts: print re-parses a string, so link arrays become clickable`,
  `runtime.test.ts: goto stops the passage and shows its target, keeping what was set before it`,
  `runtime.test.ts: a (link:) runs its hook on click, and a goto inside it navigates`,
  `runtime.test.ts: display renders another passage inline with the same state`,
  `runtime.test.ts: a header passage is rendered above every passage`,
  `runtime.test.ts: an input is bound to its variable and shows its current value`,
  `runtime.test.ts: link-goto is a link to a passage, with its label or the passage name`,
  `runtime.test.ts: a footer passage is rendered below every passage`,
  `runtime.test.ts: several startup, header or footer passages run in order of name, as in Harlowe, not of the source`

#### Scenario: numbers, arrays and strings
- **WHEN** a passage computes with `min`, `max`, `range`, `subarray`, `split`, `joined`, `str-replaced`, `folded`, `dm-names` or `dm-values`
- **THEN** the value is the one Harlowe gives, and arguments Harlowe refuses fail loudly
- *Verifies:* `runtime.test.ts: min and max take numbers, spread arrays included, and refuse anything else`,
  `runtime.test.ts: range counts up between its two numbers, whichever comes first`,
  `runtime.test.ts: subarray takes positions from 1 or from the end, and never 0`,
  `runtime.test.ts: split keeps a piece before a leading separator and drops the one after a trailing separator, as Harlowe does`,
  `runtime.test.ts: joined puts its first string between the others`,
  `runtime.test.ts: str-replaced replaces every match, the first n when given a number, and whitespace one character at a time`,
  `runtime.test.ts: folded starts from its first value and feeds each of the others to the lambda`,
  `runtime.test.ts: dm-names and dm-values list a map in Harlowe's order, numbers before letters and case ignored`,
  `runtime.test.ts: count tells how often values are in an array, or strings in a string`

#### Scenario: lambdas, types, positions and temp variables
- **WHEN** a passage filters with `where`, asks a value's type, reads a position, adds two datamaps, or sets a temp variable inside a hook or a displayed passage
- **THEN** the result and the scope of each temp variable are Harlowe's
- *Verifies:* `runtime.test.ts: where works without a temp variable: it and its name the item`,
  `runtime.test.ts: is a tells a value's type, and is not a its opposite`,
  `runtime.test.ts: is a on a story variable never set answers as for Harlowe's 0, where any other read fails`,
  `runtime.test.ts: 1st, 2ndlast, last and length read arrays and strings`,
  `runtime.test.ts: 1stto2ndlast reads a run of an array or a string`,
  `runtime.test.ts: adding two datamaps gives one map where the right side wins`,
  `runtime.test.ts: a temp variable set in a (for:) hook changes the one outside, and one first set in a hook stays there`,
  `runtime.test.ts: a displayed passage reads and sets its caller's temp variables, and keeps its own`,
  `runtime.test.ts: a (link:) hook keeps the temp variables of where it was written`

#### Scenario: the story's own passages
- **WHEN** a passage asks for the story's passages or for the one being visited
- **THEN** it gets their name, source and tags, and a name the story does not have fails loudly
- *Verifies:* `runtime.test.ts: (passages:) lists every passage as a datamap of name, source and tags, sorted by name, and filters with where`,
  `runtime.test.ts: (passage:) is the passage being visited, also inside a header, a displayed passage or a clicked link`,
  `runtime.test.ts: (passage:) with a name gives that passage, and a name the story does not have fails loudly`

#### Scenario: counting visits
- **WHEN** a passage reads `visits` on its first visit, on a later one, after re-rendering from its saved state, or through a passage that is not counted
- **THEN** it reads 1, then the number of visits, the same number again, and an error naming the visited passage
- *Verifies:* `runtime.test.ts: a passage counts its visits, this one included, and keeps the count in the state`,
  `runtime.test.ts: a passage that displays by name one reading visits is counted, through any number of displays`,
  `runtime.test.ts: rendering again from the state before the passage gives the same count, as resume and undo do`,
  `runtime.test.ts: passages that never read visits are not counted`,
  `runtime.test.ts: visits read through a passage displayed by a computed name, for a passage not counted, is an error and not a wrong number`,
  `runtime.test.ts: a (link:) hook reads the visits of the passage it is on`

#### Scenario: named hooks
- **WHEN** a page names its hooks and empties them by name, as it renders or from a clicked link
- **THEN** their text and choices are gone, what the link shows stays, and a form the reader does not run is refused
- *Verifies:* `runtime.test.ts: a named hook shows what it holds without its name, also after a condition`,
  `runtime.test.ts: the forms of a name the reader does not read are refused, not printed`,
  `runtime.test.ts: replace empties every hook of that name written before it, and takes their choices off the page`,
  `runtime.test.ts: a clicked hook says which hooks of the page it emptied, and keeps what it shows itself`,
  `runtime.test.ts: replacing with something, or a hook from inside it, is refused`,
  `pacing.test.ts: a list of choices stays whole, with the text it follows`

#### Scenario: printing as written, and starting over
- **WHEN** a passage takes items out of an array, prints with `verbatim-print`, or a clicked link runs `(restart:)`
- **THEN** the items are gone, the text is shown with no markup read from it, and the caller is told to start the story over
- *Verifies:* `runtime.test.ts: an array minus an array drops every item it lists, as Harlowe does`,
  `runtime.test.ts: verbatim-print shows a string as written, where print would read _word as a temp variable`,
  `runtime.test.ts: restart inside a clicked link asks for the story to start over, and anywhere else is refused`,
  `explore.test.ts: a (restart:) leads back to the first passage with the state of a fresh start`

#### Scenario: comparing with real Harlowe
- **WHEN** a page's state is handed to Harlowe
- **THEN** every value is written as the Harlowe literal that sets it back,
  and a page on a passage already visited is skipped and counted, since Harlowe
  cannot start on one
- *Verifies:* `parity.test.ts: every story value becomes the Harlowe literal that sets it back`

### Requirement: Below the Game Over threshold, every link leads to the Game Over passage

A series MAY name a Game Over rule in its `game.json` — `"gameOver": {
"variable": "state's sanity", "below": 1, "passage": "Game Over" }`: the
number that ends the game, the value it must fall below, and the passage that
ends it. `variable` is a story variable or a key inside its datamaps, written
as the story writes it. The author's Harlowe build does this with a footer
passage and a script; the reader runs no script, so the rule is its own.

When a passage has rendered and the number is below the threshold, the reader
SHALL show the passage in full and send every click on it — a `[[ ]]` link, a
`(link-goto:)`, a `(link:)` — to the Game Over passage, without running what
the link would have done (a `(set:)` in its hook, its own target). The links
keep the targets the story wrote, so a room still shows its things; only the
click is diverted.

- The rule SHALL NOT apply on the Game Over passage itself: its own links (a
  `(restart:)`) run as written.
- It SHALL NOT apply where the story does not keep the variable: a chapter
  written before the rule is played as before.
- It is decided on every click, as the author's D-05 says: when the passage
  renders, and again after a `(link:)` hook runs. A hook that lowers the number
  and stays on the page shows its text, and the next click of any kind — on
  the page or in what the hook revealed — leads to the Game Over passage
  without running. The author's build does the same: its sanity change paints
  the hidden diversion link at once.
- A link inside a raw HTML element with the `hidden` attribute SHALL be
  written, as Harlowe writes it, and SHALL NOT be offered as a choice: nobody
  can click it. The author's footer keeps such a link for his script, and
  without this a passage with no link of its own would never end.
- A story that falls below the threshold in a chapter without the Game Over
  passage SHALL fail loudly, as a runtime error.

Where a click leads is decided in one function (`destinationOf`), which the
page, the explorer, the ship gate, the Harlowe comparison and the played run
all use, so none of them can follow a link the reader would divert.

#### Scenario: below the threshold
- **WHEN** a passage renders with the number below the threshold
- **THEN** its text is whole, its links keep their targets, and each of them leads to the Game Over passage without running
- *Verifies:* `gameover.test.ts: below the threshold the passage shows in full, and every kind of link leads to the Game Over passage`,
  `gameover.test.ts: the targets a diverted page renders are the story's own, so the room keeps its things`,
  `gameover.test.ts: a diverted link's own effects do not run`

#### Scenario: where the rule does not apply
- **WHEN** the passage is the Game Over passage, the number is at the threshold, the series has no rule, or the story does not keep the variable
- **THEN** every link goes where it says
- *Verifies:* `gameover.test.ts: the rule does not apply inside the Game Over passage: its restart link still runs`,
  `gameover.test.ts: at the threshold, with no rule, or where the story does not keep the variable, links go where they say`

#### Scenario: a hook that lowers the number and stays on the page
- **WHEN** a `(link:)` hook leaves the number below the threshold without changing passage
- **THEN** its text shows, and the next click, on the page or in the hook, leads to the Game Over passage without running
- *Verifies:* `gameover.test.ts: the next click, on the page or in what the hook revealed, leads to the Game Over passage and runs nothing`,
  `gameover.test.ts: a hook that leaves the number at the threshold diverts nothing`,
  `gameover.test.ts: the explorer follows it: the Game Over passage is reached through the hook`

#### Scenario: a link the page hides
- **WHEN** a link is written inside an element with the `hidden` attribute
- **THEN** it is in the page's markup and is not a choice, so a diverted passage with no link of its own is a dead end
- *Verifies:* `gameover.test.ts: a link inside an element the page hides is not a choice: a diverted passage with no link of its own is a dead end`,
  `gameover.test.ts: only a link inside an element with the hidden attribute is left out, and the links after it are choices again`,
  `gameover.test.ts: a class or a title that says hidden, and an element with no content, hide nothing`

#### Scenario: the explorer and the ship gate
- **WHEN** a chapter is explored under the rule
- **THEN** the Game Over passage is reached through it, and a chapter that can fall below the threshold without that passage reports an error
- *Verifies:* `gameover.test.ts: the explorer follows the rule: the Game Over passage is reached only through it, and the chapter may ship`,
  `gameover.test.ts: a story that falls below the threshold without the Game Over passage fails loudly`

#### Scenario: where the number is kept
- **WHEN** the rule, the condition or the inventory names a variable or a key inside its datamaps
- **THEN** the value is read there, and a variable never set, a missing key or a key asked of something that is not a datamap reads as nothing
- *Verifies:* `gameover.test.ts: a variable, or a key inside its datamaps, is named as the story writes it`,
  `gameover.test.ts: a variable never set, a key the datamap lacks and a key asked of something else read as nothing`

### Requirement: Every path is played before a chapter ships

The explorer SHALL play a chapter breadth-first over (passage, state) and
report unreachable passages, dead ends, every reachable end code with its
shortest click path, and runtime errors. After a `(link:)` hook that stays on
the page, the choices left there SHALL be played with the state it left, and a page whose
choices all run out on it is a dead end without a code. A story whose state grows without
bound SHALL be cut off at a state limit and say so. Across chapters, it SHALL
list the end codes of one chapter that the next treats like a wrong code — the
kind of contract break no single chapter's test can see. Visit counts above 3
SHALL be one state to the explorer, so a passage that counts its visits and
can be returned to forever is still explored a finite number of times.

A chapter that takes the previous one's code SHALL try every end code the
previous one's own exploration produced, up to the first passage a wrong code
never reaches: that is the state it lets the reader in with, and a code with
none is refused, however long the chapter's answer to it. When the previous
chapter was itself played with a sample, those are not all the codes there are. Up to
eight accepted codes, each SHALL be played in full; past that, a sample SHALL
be: codes chosen until every pair of values the codes carry in is played
together at least once (pairwise coverage), the code's own words left out.
Each run is separate, so memory is that of one exploration. Chained codes
multiply chapter by chapter; the sample grows with the values carried in, not
with the number of codes. A run MAY still ask for every code.

A chapter's ending SHALL be the first word of its end code, up to the first
`_`: `MARKS_JXXRCKVMDHDMRRH_2_SNOW` is the ending `MARKS`, the rest is state
carried on. The reader SHALL
record and show that ending, and the played run SHALL play one path to each. A text field the
story compares with a string SHALL be tried empty and with each such string,
so a path behind a combination is played without the answer being written
anywhere but the story.

#### Scenario: a full exploration
- **WHEN** a chapter is explored
- **THEN** its end codes with their shortest paths, its dead ends and its unreachable passages are reported
- *Verifies:* `explore.test.ts: every path is played: end codes, dead ends and unreachable passages are reported`,
  `explore.test.ts: a loop between passages terminates once a state repeats`,
  `explore.test.ts: after a (link:) hook that stays on the page, the choices left are played with the state it left`,
  `explore.test.ts: a choice in a hook that another choice emptied is not played`,
  `explore.test.ts: a choice that only shows more choices leaves the others to be played with them there`,
  `explore.test.ts: a page whose choices all run out on it is a dead end, without a code`,
  `explore.test.ts: hooks that stay on a page and never stop changing the state are cut off, and it says so`,
  `explore.test.ts: the same choice in a hook that can be emptied and out of it are two choices`

#### Scenario: unbounded state
- **WHEN** the state keeps growing
- **THEN** exploration stops at the limit and reports itself truncated
- *Verifies:* `explore.test.ts: a story whose state grows forever is cut off and says so`,
  `explore.test.ts: a passage that counts its visits is explored a bounded number of times, each count told apart`

#### Scenario: a field with an answer
- **WHEN** a passage binds a field the story compares with a string
- **THEN** the field is tried empty and with that string, and the path behind the right answer is played
- *Verifies:* `explore.test.ts: a field the story checks against a string is tried empty and with that string, so the path behind it is played`

#### Scenario: one carried code at a time
- **WHEN** a chapter takes the previous chapter's code
- **THEN** every code and a wrong one are tried, a code that opens no passage the wrong one does not is reported, and past eight codes a sample covering every pair of carried-in values is played in full, still reaching what one pair opens
- *Verifies:* `explore.test.ts: a chapter explored one carried code at a time reports which codes it refuses`,
  `explore.test.ts: a code refused at more length than nonsense is still refused`,
  `explore.test.ts: a chapter that checks the code and sends the reader on by itself tells a refused one too`,
  `explore.test.ts: a code of the previous chapter that the next treats like a wrong one is named`,
  `explore.test.ts: past a handful of codes, a sample with every pair of carried-in values is played in full, and still reaches what one pair opens`,
  `explore.test.ts: every code can still be played in full`

#### Scenario: a chapter's own endings
- **WHEN** a chapter's end codes carry state after their first word
- **THEN** its endings are each code's first word, and the reader records that word when the chapter ends
- *Verifies:* `discoveries.test.ts: a code stands for its first word, the rest is state`,
  `discoveries.test.ts: a chapter entered with codes counts its own endings, not every code`,
  `progression.test.ts: a finished chapter's ending is its code's first word`


### Requirement: A chapter too large to explore exactly is covered

An exploration cut off SHALL NOT be the end of it. When a series is explored,
a chapter's exploration SHALL count as cut off at the state limit, and also
once more than 500,000 states wait to be played: each waiting state holds its
state and its path, so such a chapter runs out of memory before it runs out of
states. The chapter SHALL then be explored in two runs, with some leaves of the state (a
variable, or one key of a datamap, or one passage's visit count) left out of
the state key:

- a **covering run**, where every read of a leaf left out is answered with each
  value that leaf ever holds. It plays every state a reader can be in, and
  some no reader can, so what it does not find is not there: an error page, a
  page with nothing to click and no code. This is what is proved, and only
  when the run ends: one cut off proves nothing and SHALL fail the gate as an
  exploration cut off does. It is cut off at its state limit, when a leaf
  left out holds more than 100 values, and when a state is more than 2,000
  clicks away: a counter with no end does one or the other. Such a leaf SHALL
  NOT be chosen.
- a **witness run** of real states only, a few for each key, which gives what
  is reported as found: passages reached, dead ends, end codes, each with the
  clicks that lead to it.

Which leaves are left out SHALL be chosen by measuring the chapter, never
named in a setting: the ones whose absence merges most states and that few
pages read. The choice changes the time taken and how much the covering run
overstates, never whether it covers. The variable the end code is read from
SHALL never be left out: the code of an ending is read as it is.

Whatever the covering run does not play again SHALL be something it has
played with the same values in the same places: two ways of showing a page
that look alike and read a value from different places (one from what the
page set, one from a leaf left out) are two pages. A click that only shows
text for some value of what it reads SHALL count as one that only shows text,
so a page whose every click may do nothing is a possible dead end. The leaves chosen for a chapter SHALL be
kept for its other entry codes, each of which starts from them and adds only
what it still needs to fit. With no leaf left out, the two runs SHALL give
exactly the exact exploration.

The report SHALL keep the three apart: proved (nothing the covering run found),
found by a real path, and possible only (end codes, passages and endings the
covering run gives and no real path was found for). What the covering run finds
and no real path confirms SHALL fail the gate, with its clicks and a message
that it may be one no reader reaches. A chapter SHALL count as one that ends
with codes when a code was found or is only possible, so an ending without a
code fails it in both cases. A passage with no real path SHALL count as
unreached. Only an end code with a real path MAY fail the chapter that
follows; a possible-only code that chapter refuses SHALL be listed. Where a
wrong code gets to, which is what tells a code let in from one refused, SHALL
count what only the covering run reaches.

An exploration that fits SHALL be exact, with the result it has always had;
once one of a chapter is cut off, that chapter's later ones are covered without
being tried exactly first.
Each exploration of a chapter (one per entry code) SHALL be kept as it ends,
so a gate cut short goes on from the last one and a second run plays nothing;
progress SHALL be shown with an estimate of what is left. What is proved is
proved for the entry codes played: across codes the pairwise sample stands.

#### Scenario: nothing left out
- **WHEN** a chapter is covered with no leaf left out
- **THEN** the report is the exact exploration's, with an empty proof
- *Verifies:* `cover.test.ts: with no leaf left out, the two runs give the exact exploration and nothing more`

#### Scenario: a chapter covered
- **WHEN** a chapter is explored with leaves left out
- **THEN** it is covered in far fewer states, every real code and passage is among those the covering run gives, and what is reported as found has clicks that lead to it
- *Verifies:* `cover.test.ts: is covered in far fewer states, and nothing it should not have is found`,
  `cover.test.ts: every real code and passage is among the ones the covering run gives`,
  `cover.test.ts: what it reports as real is real, with clicks that lead there`,
  `cover.test.ts: the leaves are chosen by measuring when the chapter does not fit`,
  `cover.test.ts: whatever leaves are left out, the covering run covers the exact exploration`,
  `cover.test.ts: whatever the story and the leaves left out, the covering run stops what the exact one stops`

#### Scenario: a broken chapter, covered
- **WHEN** a page with nothing to click, or an error page, hides behind two values at once, or behind a visit count and a value
- **THEN** it is found, confirmed by a real path and fails the gate; and what only the covering run finds fails it too, said to be perhaps unreal
- *Verifies:* `cover.test.ts: a page with nothing to click behind two values at once: found, and confirmed by a real path`,
  `cover.test.ts: an error page behind a visit count and a value: found, and confirmed`,
  `cover.test.ts: what only the covering run finds stops the chapter too, and is said to be perhaps unreal`

#### Scenario: the same page shown in more than one way
- **WHEN** a click, or a passage shown inside the page, was played in one way of showing the page, and in another way it reads a value from another place
- **THEN** it is played again there, and the error or dead end behind it is found by the covering run alone
- *Verifies:* `cover.test.ts: a click one way of showing the page plays with a value it set is played again where that value is loose`,
  `cover.test.ts: a shown passage is tried again for each count a map with loose keys can give`,
  `cover.test.ts: a page that counted over a map before all its values were known is played again once they are`,
  `cover.test.ts: a shown passage that sets something by a loose value is not taken to do the same for all of them`,
  `cover.test.ts: each try of a shown passage starts from the page as it was before it`,
  `cover.test.ts: a passage shown twice is tried each time, from the page as the time before left it`,
  `cover.test.ts: a shown passage that copies one map or another by a loose value is played for both`,
  `cover.test.ts: a map copied to another variable takes every value its loose keys can hold with it`,
  `cover.test.ts: a key written on the page is read back as written, not as every value it could hold`,
  `cover.test.ts: two states of a page that hold the same and read it from different places are both played`,
  `cover.test.ts: two clicks alike but for where a temp variable of theirs is read from are both played`,
  `cover.test.ts: when a passage it shows reads the value that tells the two apart`,
  `cover.test.ts: when it changes the page, and what it leaves there reads that value`,
  `cover.test.ts: when something else was typed in`

#### Scenario: endings and codes of a covered chapter
- **WHEN** an ending has no code and the only coded ending has no real path; or the end code's variable is asked to be left out; or a page's only click does nothing for one value
- **THEN** the gate fails with "end without a code", the variable is kept, and the page is reported as a dead end
- *Verifies:* `cover.test.ts: an ending without a code stops the chapter when a code is only possible`,
  `cover.test.ts: the variable the end code is read from is never left out`,
  `cover.test.ts: a page whose only click does nothing for one count of a map with loose keys is a dead end`

#### Scenario: what is not proved is not passed
- **WHEN** a counter with no end is left out, or only real states are played
- **THEN** the report says it is incomplete
- *Verifies:* `cover.test.ts: a counter with no end left out is cut off and reported so, not passed`,
  `cover.test.ts: real states alone are never reported as the whole chapter`

#### Scenario: from exact to covered, by itself
- **WHEN** a chapter's exploration with one entry code is cut off
- **THEN** that code and the ones after it are covered with the same leaves left out, each is kept as it ends, a second run plays nothing, and a possible-only code the chapter refuses is listed, not failed
- *Verifies:* `cover.test.ts: exactly while it fits; then covered, with the loose leaves kept for the next code`,
  `cover.test.ts: an exploration with too many states waiting to be played is cut off as one with too many states is`,
  `cover.test.ts: a second run reads what the first one kept and plays nothing`,
  `cover.test.ts: a code the previous chapter may only give is tried for its way in, and listed when refused`,
  `cover.test.ts: where a wrong code gets to counts what only its covering run reaches`

### Requirement: One command says where a chapter stands

`npm run chapter` SHALL report, for one chapter read from any branch of the
author's repository, every stage from text to live site as done, left, broken
or not run, and name the next one and who moves. It SHALL leave the author's
clone as it found it. A chapter whose folder is there and is not listed in
`series.json` SHALL be read as the next draft. It SHALL exit non-zero only when
something is broken.

#### Scenario: A chapter that is live
- **WHEN** the site shows the same text and scenes as the branch read
- **THEN** every stage is done
- *Verifies:* `chapter-stages.test.ts: a chapter the site already shows has nothing left`

#### Scenario: A chapter that has just arrived
- **WHEN** only the chapter's folder is in the repository
- **THEN** it is read with the previous chapter's shared sources, as a draft, and what is missing is listed
- *Verifies:* `chapter-stages.test.ts: is read from the last chapter's sources with its own number, as a draft`,
  `chapter-stages.test.ts: a chapter whose folder has just arrived starts with a quick play and is missing everything else`

#### Scenario: Something broken
- **WHEN** one stage is broken and an earlier one is only left to do
- **THEN** the broken one is next
- *Verifies:* `chapter-stages.test.ts: what is broken comes before what is left, whatever its place`

#### Scenario: A gate nobody ran
- **WHEN** the gate was not run on this version and the site shows another one
- **THEN** the gate is reported as not run, never as passed
- *Verifies:* `chapter-stages.test.ts: the gate counts as passed only when it ran or this very version is live`,
  `chapter-stages.test.ts: a gate passed earlier counts for the same content, and is asked for again after a change`

### Requirement: One gate runs before a deploy, and the live site is checked after it

`npm run verify` SHALL build the site as it will be uploaded, explore every
published chapter strictly, compare every page with real Harlowe and play the
built site to every ending in a real browser, stopping at the first step that
fails. `npm run deploy` SHALL run it before uploading. Playing SHALL serve the
build with its own response headers, make each choice where a reader finds it
— on its thing in the room, else in the text — and fail on a choice found
nowhere, a hotspot with no place in its room, a fade between rooms that never
lifts, an ending without its way on, a console error, and, where the browser
can draw 3D, a scene with a world that was shown as its picture: the fallback
must not hide a broken room. Strict exploration SHALL fail on an unreachable passage, a runtime
error, an exploration cut short, a chapter with no ending, a page with nothing
to click and no end code in a chapter that ends with codes, a code of the
previous chapter treated like a wrong one, and on having no published chapter
to check; a draft is reported and never fails. A passage another chapter of
the series also has, name and text alike, is code the author shares between
chapters: a chapter that does not use it SHALL still ship, and the report lists
it apart from the unreachable ones. A chapter's `"unreached"` setting names the
passages exploring does not reach on purpose: those SHALL not stop it shipping,
and one listed that is reached, or that the chapter does not have, SHALL. After the upload,
`npm run check:live` SHALL compare the live site with the build, read-only.

The build SHALL run every check that only needs reading the series before it
explores anything, and SHALL list all it finds. A picture or other file a
chapter's text or styles use, and the site would not have, SHALL be one of them. A draft SHALL be checkable as
final without changing the author's files, and a public deploy SHALL refuse to
run that way.

#### Scenario: Several things wrong in one chapter
- **WHEN** a chapter uses syntax the reader lacks and its scene file does not fit it
- **THEN** every problem is listed at once, without exploring
- *Verifies:* `series-checks.test.ts: everything wrong in a chapter is listed at once`

#### Scenario: A picture that is not there
- **WHEN** a chapter's text shows a picture that no folder served with the site has
- **THEN** the build stops and names the passage and the file
- *Verifies:* `series-checks.test.ts: a picture the text shows and no served folder has is a problem, with its passage`

#### Scenario: A draft checked as final
- **WHEN** the gate is run with a draft chapter named as final
- **THEN** that chapter alone is held to what a published one is, and a public deploy refuses the setting
- *Verifies:* `chapter-stages.test.ts: only the chapters named lose their draft flag`,
  `chapter-stages.test.ts: a public deploy refuses it`

#### Scenario: A chapter ready to ship
- **WHEN** every path of a published chapter ends, with a code where the chapter ends with codes
- **THEN** strict exploration has nothing to report
- *Verifies:* `explore.test.ts: a chapter whose every path ends, with a code where it ends with codes, has nothing to fix`

#### Scenario: A chapter with something to fix
- **WHEN** a passage is unreachable, a passage fails at runtime, exploration is cut short, or an ending has no code
- **THEN** each is named and the gate fails
- *Verifies:* `explore.test.ts: an unreachable passage, a runtime error, a cut-off exploration and an ending without a code each stop a chapter shipping`

#### Scenario: Code shared between chapters
- **WHEN** a chapter does not reach a passage that another chapter also has, name and text alike
- **THEN** it is not counted as unreachable, while a passage only this chapter has still is
- *Verifies:* `explore.test.ts: a passage another chapter also has is shared code: a chapter that does not use it may still ship`

#### Scenario: Passages not reached on purpose
- **WHEN** a chapter lists a passage as unreached
- **THEN** it is not a problem while exploring does not reach it, and it is one once it is reached or gone
- *Verifies:* `explore.test.ts: a passage listed as unreached may stay so, and the list may not go stale`

#### Scenario: A code the next chapter rejects
- **WHEN** the next chapter treats a code of the previous one like a wrong code
- **THEN** the code is named
- *Verifies:* `explore.test.ts: a code of the previous chapter that the next treats like a wrong one is named`

#### Scenario: The Harlowe build to compare with
- **WHEN** parity is run without naming an engine
- **THEN** it uses the first `build/index.html` beside a chapter's sources, and fails when there is none
- *Verifies:* `parity.test.ts: the Harlowe build to compare with is the one beside a chapter's sources`

#### Scenario: The live site after a deploy
- **WHEN** the live site misses a chapter of the build, serves one the build lacks, serves a draft, serves another version, answers without a header of `public/_headers` (the `/assets/*` block's on the hashed files), or a series' share page is missing or names another title
- **THEN** the check names it and fails
- *Verifies:* `live.test.ts: the same chapters at the same versions pass`,
  `live.test.ts: a chapter missing, extra, at another version or not loading is named`,
  `live.test.ts: a draft chapter live is a failure whatever the build holds`,
  `live.test.ts: a response header missing or different from the headers file is named`,
  `live.test.ts: the files a built page loads are read from its HTML, remote and data: URLs left out`,
  `live.test.ts: a named block of _headers is read on its own, so the hashed files' cache rule can be checked`,
  `live.test.ts: a series' share page must answer and name the series in og:title`

### Requirement: Stories stay out of the repository, and drafts out of the build

Story text, images and scene files SHALL live in a gitignored `stories/`
folder: the repository is public and the text belongs to its author. A chapter
marked `draft` SHALL be left out of `npm run build`, so an unpublished chapter
never reaches a public upload by accident, and neither do the pictures of its
`resources` folder, the 3D rooms only drafts use, any
picture of `scenes/` that no published chapter nor the title shows, nor what the
game file says of it; `build:drafts` and `dev` include both.
Only media files are published from a series folder.

A series MAY name a `sourceRoot` — the author's own clone, outside this
repository — and its chapter sources and media are then read there in place,
so importing a delivery is a `git pull` and his repository stays the copy of
record.

#### Scenario: A draft's pictures
- **WHEN** a draft names a `resources` folder
- **THEN** its own pictures are found when it is checked, and the public build does not serve them
- *Verifies:* `series-checks.test.ts: a draft's own pictures are found for it, and neither served nor counted for a published chapter`

#### Scenario: A draft's scenes
- **WHEN** a draft has scenes, rooms, documents or stings of its own
- **THEN** the public build leaves them out, and keeps what a published chapter or the title also uses
- *Verifies:* `series-checks.test.ts: a draft's scene pictures, rooms, documents and stings stay out of the public build, and what a published chapter also uses stays in`

#### Scenario: A series reads its chapters from the author's clone
- **WHEN** `series.json` sets `sourceRoot` relative to the series folder, as an
  absolute path, or under `~/`
- **THEN** chapter sources resolve inside that folder, and without it inside
  the series folder
- *Verifies:* `series.test.ts: a sourceRoot may be relative to the series folder, absolute, or under the home folder`

### Requirement: A series decides, per chapter, where it opens and what it leaves out

The author compiles text of his own into his chapters — a content warning
before the first screen — and the owner decides which chapters of the site
show it. A chapter MAY set `"start"`, the passage it opens on
here whatever its story names, and `"skip"`, passages left out of it here. The
settings are kept in this package, in `chapter-settings.json` (series →
chapter id), and SHALL win over any a chapter's entry in `series.json`
carries: the series folder is the author's repository, and what the site
shows must not depend on what that file lists. They are applied where a
series is read, so the build, the explorer, the
Harlowe comparison and the played run see the same chapter. The result SHALL
be the same whatever the chapter's sources hold: the passage compiled in and
the story opening on it, the story opening on it without the passage, or
neither. A chapter that would open on a passage it skips SHALL be refused,
and a link left pointing at a skipped passage fails the build like any broken
link. A chapter without the settings is the story as written.

#### Scenario: a passage skipped in one chapter
- **WHEN** a chapter sets where it opens and skips a passage, with that passage in its sources and its story opening on it, with the story opening on it and the passage absent, or with neither
- **THEN** in each case the chapter opens on the passage it set and does not hold the skipped one
- *Verifies:* `source.test.ts: a skipped passage is left out and the chapter opens on its own start, whatever the sources hold`

#### Scenario: whose settings decide
- **WHEN** the package keeps settings for a chapter, and when it keeps none
- **THEN** the package's are used whatever the series file says, and a chapter it sets nothing for keeps the series file's, or none
- *Verifies:* `series.test.ts: the package's own settings decide, whatever the series folder's file says for the chapter`,
  `series.test.ts: a chapter the package sets nothing for keeps the settings of its series file, or none`

#### Scenario: a chapter that keeps it
- **WHEN** a chapter has no settings
- **THEN** it is the story as written, the passage included
- *Verifies:* `source.test.ts: a chapter with no settings is the story as written, the passage included`

#### Scenario: nowhere to open
- **WHEN** a chapter skips the passage it opens on and sets no other start
- **THEN** reading the series fails and says to set its start
- *Verifies:* `source.test.ts: a chapter that would open on a passage it skips is refused`

### Requirement: A public deploy publishes only what the author's repository publishes

`npm run deploy` SHALL build with `STORIES_PUBLISH=1`, and that build SHALL
refuse any series whose folder or sources are not in a git repository, or whose
repository is not on its origin's default branch, has local changes or
untracked files, or differs from that branch after a fetch. The site reads the
author's clone in place, so without this check whatever branch or edit sits in
the clone would go public. `STORIES_ALLOW_UNPUBLISHED=1` SHALL publish anyway,
naming every reason, for a deliberate preview.

#### Scenario: The author's published branch
- **WHEN** the clone is on its default branch, clean and equal to its origin
- **THEN** the deploy goes ahead
- *Verifies:* `source-guard.test.ts: publishes the default branch, clean and equal to its origin`

#### Scenario: Anything else
- **WHEN** the clone is on another branch, has changes or untracked files, holds a commit its origin lacks, is behind its origin, or the series is in no repository
- **THEN** the build stops and names the reason, once per repository
- *Verifies:* `source-guard.test.ts: refuses another branch`,
  `source-guard.test.ts: refuses local changes and untracked files`,
  `source-guard.test.ts: refuses a local commit its origin does not have`,
  `source-guard.test.ts: refuses a clone behind its origin, which the fetch reveals`,
  `source-guard.test.ts: refuses a series folder outside any repository`,
  `source-guard.test.ts: checks a repository once when the series and its sources share it`

### Requirement: The reader keeps progress, and carries the end code

Progress SHALL be saved per chapter in the browser as the state *before* the
current passage rendered, so resuming never re-applies its assignments. The
storage keys and the shape of a saved game SHALL stay the ones the 2D reader
wrote, since readers have games saved at the site's address: a game saved by
the 2D reader SHALL resume in the 3D reader at its passage, with its undo
steps, its end codes, its discoveries and its settings, and a move SHALL add a
step to that history rather than replace it. A game
saved before the chapter changed SHALL resume with the variables added since
at their starting value, in every undo step too, rather than failing on the
first passage that reads one. An end
code, once earned, SHALL be kept apart from progress so undo never loses it,
and SHALL be written into the next chapter's code field while that field is
empty. The code is carried, never typed for the reader past its passage: the
passage that asks for it SHALL still be shown, its field already holding the
code, and the reader goes on from there — also when the chapter starts again
after a `(restart:)`. A link-less passage before the end code is set SHALL read as a path not
yet written, not as the end of the chapter. Restart SHALL ask for confirmation
inside the page, since embedded viewers block browser dialogs. A chapter that
cannot be loaded SHALL say so instead of leaving the page blank. These rules
are pure functions on the progress (`src/app/progression.ts`), tested without
a browser.

#### Scenario: a game saved by the 2D reader
- **WHEN** the 3D reader opens on storage the 2D reader wrote
- **THEN** each chapter resumes where it was, undo steps back through the 2D reader's own steps, and the codes, discoveries and last chapter are read as they are
- *Verifies:* `saves.test.ts: a game saved by the 2D reader resumes at its passage, with its undo steps`,
  `saves.test.ts: the 2D reader's codes, discoveries and last chapter are read as they are`,
  `saves.test.ts: a move adds a step to the 2D reader's history instead of replacing it`

#### Scenario: moving, undoing and the history
- **WHEN** the reader moves on, undoes, or plays a long session
- **THEN** each step keeps the state before its passage and the choice made on it, undo forgets that choice, and only the last steps are kept
- *Verifies:* `progression.test.ts: advancing keeps the state before each passage and the choice made on it`,
  `progression.test.ts: undo returns to the step before and forgets the choice made from it`,
  `progression.test.ts: the history keeps the last steps only`,
  `progression.test.ts: advancing copies the state, so later changes on the page do not leak into history`

#### Scenario: endings and unwritten paths
- **WHEN** a passage offers nothing to click or type
- **THEN** it ends the chapter if the chapter keeps no code or its code is set, and is an unwritten path otherwise; the chapter is finished once
- *Verifies:* `progression.test.ts: a passage with something to click or type does not end the chapter`,
  `progression.test.ts: a dead end ends a chapter without codes, and one whose code is set`,
  `progression.test.ts: a dead end before the code is set is a path not written yet`,
  `progression.test.ts: a chapter is marked finished once, with the code it ended on`

#### Scenario: the carried code
- **WHEN** a chapter opens after the previous one ended with a code
- **THEN** the code fills its code field only while that field is empty
- *Verifies:* `progression.test.ts: fills the code field while it is empty, and only then`

#### Scenario: the passage that asks for the code
- **WHEN** a chapter that asks for the previous one's code is started, or started again
- **THEN** its code variable holds the carried code, the passage's field shows it, and the passage waits for the reader instead of being passed over
- *Verifies:* `progression.test.ts: a chapter started again holds the carried code again, and the passage that asks for it waits for the reader`,
  `runtime.test.ts: an input is bound to its variable and shows its current value`;
  on screen by `npm run play`, which gives a path's first code by finding it already in the field

#### Scenario: a save older than the chapter
- **WHEN** a saved game is resumed after the chapter added variables to its startup passages
- **THEN** the new variables take their starting value and the saved ones are kept
- *Verifies:* `progression.test.ts: variables added since take their starting value, and saved ones are kept`

#### Scenario: a save the rewritten chapter can no longer resume
- **WHEN** a save made on another version of the chapter (or before versions were recorded) points at a passage, or an undo step, that no longer exists
- **THEN** the reader says the chapter changed and offers to start it again, clearing only that chapter's save; codes, other chapters and discoveries stay. A save on the current version always resumes, and every new save records the version
- *Verifies:* `progression.test.ts: resumes when it was made on this version, whatever it points at`,
  `progression.test.ts: resumes after a rewrite that kept its passages`,
  `progression.test.ts: cannot resume when its passage was removed or renamed`,
  `progression.test.ts: cannot resume when a step it could go back to is gone`,
  `progression.test.ts: a save from before versions existed is checked by its passages`,
  `progression.test.ts: a new save records the chapter's version`

### Requirement: A shared link shows what it leads to

A chat app that previews a link reads the HTML at its URL and runs no script,
and a chapter's address in the reader is a fragment that never reaches a
server. The build SHALL therefore write a static page per series and per
published chapter under `leer/<series>/[<chapter>/]`, carrying Open Graph and
Twitter tags with absolute URLs — the chapter's own title and number, the
series, its author (the first credit), and the JPEG or PNG the chapter opens
on (the series' title picture for the series, or for a chapter without
scenes) with its pixel size, its media type and a line saying what it shows —
and a dark `color-scheme`, and sending a person straight on to the reader
without a script, which the site's policy forbids inline. A draft chapter
SHALL never get a page. When the site holds one series, its own page SHALL
carry that series' tags and its title. No description is written about the story's content:
only its names, or the series' own tagline. The end of a chapter offers to
share the chapter's page: through the system's share sheet, or by copying the
link, which a visible status confirms for two seconds; when copying fails the
link is shown, selected, for the reader to copy by hand. The reader SHALL open
the chapter a link names, `#/<series>/<chapter>`, where that chapter was left,
and its title screen for anything else.

#### Scenario: A link into the reader
- **WHEN** the page is opened with a fragment naming a series and a chapter it holds, or with anything else
- **THEN** that chapter opens where it was left, or the title screen does
- *Verifies:* `page.test.ts: a link to a chapter opens that chapter, and anything else the title`

#### Scenario: A series' preview
- **WHEN** a series' page is written
- **THEN** it names the series, its author and how many chapters are published, with the title picture
- *Verifies:* `share-pages.test.ts: a series is previewed with its title, its author, its published chapters and its title picture`

#### Scenario: A chapter's preview
- **WHEN** a published chapter's page is written
- **THEN** it carries the chapter's title, its number, the author and the picture it opens on, falling back to the series' picture
- *Verifies:* `share-pages.test.ts: a chapter is previewed with its own title, its number, the author and the picture it opens on`

#### Scenario: The page itself
- **WHEN** a chat app or a person opens a share page
- **THEN** the tags are absolute and escaped, there is no script, and a refresh and a link lead to the reader
- *Verifies:* `share-pages.test.ts: the page a chat app reads carries absolute Open Graph tags, escaped, and sends a person on to the reader without a script`,
  `share-pages.test.ts: a page without a picture is a plain summary card`,
  `share-pages.test.ts: a picture's size is read from a PNG or JPEG header`

#### Scenario: Sharing from the end of a chapter
- **WHEN** the link is copied, or cannot be
- **THEN** a visible status says so and clears after two seconds, or the link stays on screen in a selected read-only field
- *Verifies:* `dom.test.ts: a copied link is reported in a visible status that clears itself`,
  `dom.test.ts: a link that could not be copied stays on screen in a selected read-only field, once`

#### Scenario: The site's own page
- **WHEN** the build finishes
- **THEN** the site's page carries the tags once
- *Verifies:* `share-pages.test.ts: the site's own page gets the tags once, before the end of its head`,
  `share-pages.test.ts: the site's own page is titled as its preview, when it holds one series`

### Requirement: Every new passage is announced

When a passage is shown, focus SHALL move to it and a polite live region SHALL
read its opening (at most 280 characters), so keyboard and screen-reader users
start on the new text rather than on a control of the previous page.

#### Scenario: a new passage
- **WHEN** a passage is put on screen
- **THEN** it takes the focus, the one live region (kept outside the redrawn page) holds its opening, and a long passage is cut to its opening
- *Verifies:* `arrive.test.ts: a new passage takes the focus`,
  `arrive.test.ts: a polite live region reads the passage's opening`,
  `arrive.test.ts: a long passage is announced by its opening only`,
  `arrive.test.ts: the live region is one, and survives redrawing the page`

### Requirement: The story is read over its rooms, and anyone can read and operate it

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
  under the title; the chapters panel shows each chapter as a card with
  its picture (the scene its `cover` names, else the one it opens on), its number,
  its title and where the reader is in it — untouched, under way or finished, with
  how many endings they have found, which a restart does not forget — and opens on
  the chapter last read; the credits show the author first.
- **Operation.** Every control has an accessible name and a visible focus
  ring; the menu's panels and the sheets (the status, "Tu camino") are modal
  dialogs that keep focus inside, close on Escape or on a click around them,
  and give focus back; while restart or a new game asks for its second tap,
  the question is the button's name and the live region reads it; the page
  has one `<main>`; page zoom is not turned off, and text and panels can be
  pinched larger; under reduced motion movement stops while colour and
  opacity changes stay.

#### Scenario: Text colours
- **WHEN** the story colours text too dark for the page, or dark enough already, or on a light sheet
- **THEN** only the first is changed, to AA, keeping its hue
- *Verifies:* `contrast.test.ts: the contrast ratio follows WCAG`,
  `contrast.test.ts: a colour too dark for a dark page is lightened to AA along its own hue`,
  `contrast.test.ts: a colour that already reads is left exactly as the story set it`,
  `contrast.test.ts: a colour too light for a light page is darkened instead`,
  `contrast.test.ts: computed colours are read, transparent ones ignored`,
  `contrast.test.ts: on the page, only inline colours under AA change, against the background behind them`,
  `contrast.test.ts: a translucent background is seen over what is under it, not as an opaque colour`,
  `contrast.test.ts: navy inside a faintly tinted link on the dark page is lightened to AA against what is really behind it`

#### Scenario: Controls
- **WHEN** the page is read
- **THEN** every control has a name and the sound switch says whether it is pressed; zoom is left on
- *Verifies:* `page.test.ts: every control of the page has a name, and the sound switch says whether it is pressed`,
  `page.test.ts: the page does not turn zoom off, and is not hidden from search`

#### Scenario: Restart asks again
- **WHEN** restart is tapped once
- **THEN** its visible question becomes its name, the live region reads it, and after 4 s it rests with its name back
- *Verifies:* `dom.test.ts: an armed restart is named by its question, which the live region reads, and rests again after 4 s`

#### Scenario: Sheets
- **WHEN** a panel or a sheet is opened and closed
- **THEN** it is a native modal `<dialog>`, named, closed by a `<form method="dialog">` button, Escape or a tap around it (`closedby="any"`, done by hand where the browser lacks it), and closing it removes it and returns focus to what opened it
- *Verifies:* `dom.test.ts: a sheet opens as a modal dialog, and closing it removes it and gives focus back`,
  `dom.test.ts: where the browser lacks closedby, a press and release outside a light-dismiss sheet close it; one inside does not`,
  `dom.test.ts: the status sheet is a native dialog: named, light-dismissed, closed by a dialog form`,
  `dom.test.ts: a panel is a modal dialog named by its heading; an action closes it and then runs`,
  `dom.test.ts: closing a sheet after a setting redrew the page gives focus to the new copy of its opener`

### Requirement: One choice, one page

A choice SHALL be taken only from the page on screen: while the next one is on its way
(the fade, a room still downloading) choices do nothing, a held key counts once, and a
page asked for before the last one draws nothing when it arrives. While the tab is
hidden no heartbeat or drip SHALL be scheduled, so coming back is not met by all of them.

Neither has a test: they need a browser, and were tried by hand in one.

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

#### Scenario: the source matches the policy
- **WHEN** the page, the scripts and the stylesheets are scanned
- **THEN** there is no inline script, no remote host and no dynamic code evaluation
- *Verifies:* `headers.test.ts: the source loads nothing the policy forbids: no inline script, no remote host, no eval`
