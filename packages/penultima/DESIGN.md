# penultima — design

A page opened from a WhatsApp link at a bar table, by people holding a glass in the
other hand, in poor light and with poor coverage. It asks one thing at a time, in type
that reads at arm's length, and the usual answer is one tap. It should look like the
bar, not like an expense app: a dark counter, a bottle cap, a paper ticket.

## The signature: the bottle cap

Calling a round is the one thing only this page does, so it gets the one loud object: an
orange bottle cap as wide as the screen allows, with "¡Otra ronda!" written across it at
a tilt. The cap is drawn by `capArt()` in `web/icons.js` (21 teeth, a darker copy under
it as its edge, a highlight) and is a real `<button class="cap">`; it turns a little on
hover and further when pressed.

## Tokens

All in `web/app.css`, as custom properties on `:root`, named after the bar. The page is
dark only (`color-scheme: dark`): it is used at night and indoors.

| Token | Value | Role |
|---|---|---|
| `--barra` | `#1a1210` | The page, the sticky header and footer, and the ink on every bright surface |
| `--tabla` | `#2a1d19` | Cards and sheets |
| `--liston` | `#3d2b25` | Ordinary buttons |
| `--borde` | `#8b7567` | The edge of a field and of the "pass" button |
| `--crema` | `#fff4e4` | Text, the ticket's paper, the focus ring |
| `--corcho` | `#cdb9a6` | Secondary text |
| `--naranja` | `#ff9f1c` | The cap, the main button, titles that shout |
| `--oliva` | `#c5e04a` | Money in your favour |
| `--guinda` | `#ff7a6b` | Money you owe, who is still missing, the warning toast, a wrong field and what is said under it |
| `--vermut` | `#c1272d` | The shout, and the "¡De última hora!" tag |

Each drink has its own card colour, in `ART` in `web/icons.js`, and each person a face
colour from `FACES` in `web/app.js`; both always carry `--barra` ink.

Checked: `--crema` is 17:1 on the page and 15:1 on a card; `--corcho` 9.7:1 and 8.6:1;
ink on `--naranja` 9:1, on `--oliva` 12.4:1, on `--guinda` 7.2:1 and on the drink cards
6.6:1 or more; `--crema` on `--vermut` 5.4:1; the names on the ticket 7.7:1; the field
edge 4.3:1 on the page and 3.8:1 on a card.

## Type

- **Lilita One** (one weight, latin subset in `web/fonts/` with its OFL), as `--cartel`:
  titles, the cap, the main button, drink names, the ticket's counts, amounts. A sign
  painter's face, fat enough to read across a table.
- **The system face** for everything else: sentences, names, help lines.

Numbers are tabular everywhere, so amounts line up.

## The drawings

One glass per drink, drawn by hand as SVG paths in a 64 × 64 box with a thick
`--barra` outline (`drinkIcon()` in `web/icons.js`): the caña with its foam, the
vermouth with its olive and orange slice, the can, the grapes for a mosto. They are the
drink buttons, the sticker next to what somebody ordered, and the three glasses over
the title on the way in. The three colas are the same can in three looks, for who reads the
list from afar: red, black with a white ring (no sugar) and white with two red ones (nor
caffeine), without any brand's drawing. Whatever a list offers by name has a drawing of its own
(`LOOKS`), the spirits of a cubata apart, and crianza shares the red wine's; what is typed by hand takes its card's. No drink is a picture file, and no emoji stands for one.

## The paper ticket

The list for the bar is the one light surface: cream paper, slightly crooked, with
zigzag edges above and below (two `conic-gradient` pseudo-elements). Counts are set
large in Lilita One, one line per drink with its glass, the names underneath, dashed
rules between lines. It is what gets read aloud at the bar, so it is the most legible
thing on the page.

## The ticket's photo

The way to say what the bar charged that spares the most work, so it is the first thing
in the sheet: a piece of the same cream paper, with the same zigzag, and `photoArt()` on
it, a ticket and an orange camera. It is a real `<button class="photo-card">`, large in
the final bill and in one row (`small`) in a round, and also in one row on a short screen, where
the total has to be in sight without moving the sheet. It stands out by its paper and its
drawing, never in orange: the main button is still "Pagado". Under it, in this order,
only the total and, as a link, the prices by hand.

- **Its corners** are four orange dots with a 3.25rem touch area over the photo, joined by a line,
  with what is outside darkened. They come already on the paper when it can be found. When it is found with
  no doubt this step is skipped: the photo is read at once, with "Ajustar las esquinas" as a link meanwhile and in the result.
- **What was read** starts with a card with the edge in orange that says how much and asks to look at it.
  Under each line, in orange what is a doubt or a guess and in grey what is only
  news, with small buttons for the answers that take one tap.
- **What is left in doubt** is, in place of "Cambiar", one button with a red edge over the prices in the sheet that pays, "Quedan 2
  cosas del ticket por mirar", which goes back to them. It never stops "Pagado".
- **What the ticket does not explain** does stop it, when an order without a price would take it, and so does
  what nobody ordered when it may be an order that is missing or is most of the total: one question at a time,
  what it is about in red and up to a few `.option` buttons, each saying what it does and to whom. Pressing "Pagado" brings the
  question to the top of the sheet with its notice in it, never over it.

## The red shout

When a round is called, every phone with the page open floods `--vermut` red, a
circle growing from where the cap sits, and "¡Otra ronda!" lands on it at a tilt with who called it; it clears by itself
and the drinks are under it. A tap clears it sooner. It is hidden
from assistive technology, which gets the same news through the page's status line.
Phones that can vibrate do, except the caller's.

## The notification

Whoever asked for it gets the round on a locked phone: "🍻 ¡Otra ronda!" and "La pide
Ana. ¿Qué quieres?", with the app's icon and, in Android's status bar, a white mug
(`web/badge-96.png`, a silhouette because Android keeps only the outline). One
notification at a time: a new round replaces the last, and answering the round takes
it away. The offer is one quiet button with a bell under the cap, "Avísame de las
rondas", gone once it is accepted or the phone has said no; turning it off is a link
in the bill. On an iPhone in Safari the same place holds a link to a sheet with the
three steps to add the page to the home screen.

## Layout

- **The way in** is centred: three glasses, the name in orange, one field, one button.
  A browser that has sat at tables sees them first, under "Tus mesas": one row each
  with its name, the day and how many, and at the right what this phone owes in
  cherry, is owed in olive, or the red "¡Otra ronda!" tag while a round is open. A ✕
  beside each takes it off the list. Today's and the ones with something pending are
  in sight; the settled ones of other days are one folded line, "En paz" and how
  many. The form to open another comes after, under "¿Otra mesa?".
- **A table** is one column, 32rem wide at most: a sticky header (an arrow back to the
  start page, the table's name, which is a button that opens the sheet to change it
  and shows two lines at most, how many,
  "Invitar", and the bill button, which shows this phone's balance in olive or cherry),
  then exactly one of four screens: the cap; the drinks; who is missing; the ticket.
- **The drinks** are a grid of coloured cards that fills the width; "Lo mismo" sits
  above it as the main button when there is a latest drink. A drink that comes in
  kinds opens a sheet of chips in that drink's colour, the usual ones first and a
  field for any other; a cubata takes two taps, the spirit and what goes with it. The
  beer without alcohol is told from the others by its green and by the "0,0" on its bottle.
  "Esta la paso" closes the grid across its whole width.
- **The footer** of the missing and ticket screens is sticky and holds their one main
  action. On a phone held sideways neither it nor the header stays: there is no
  height to spare.
- **One phone has the main button.** "Voy a la barra" is the orange button only for
  whoever called the round; "¿Quién paga?", or "Ya está pedida" when the bar charges
  at the end, only for whoever closed it, with the other way of paying under it as a
  quiet button. For everybody else going to the bar is a link, and so is noting the
  payer, which is not offered at all while the bar charges at the end. Their one main
  button is "¡Esperad, que yo también quiero!", at the top of the ticket, for
  whoever has not ordered; whoever has is left with links.
- **Folded parts** (`fold` in `web/app.js`, a `<details>`) keep what most people do not
  need one tap away: who has ordered and who is missing, for those who did not call
  the round, and the parts of the bill. A part somebody opened stays open through
  the redraws.
- **A payment** asks in the order it happens at the bar: the amount first, then two
  halves, "Pago yo" and "Paga otra persona", which opens the faces of the others. The
  line under them says the result in words as the amount is typed ("A partes iguales
  entre los 3 que beben: 4,00 € cada uno"), or for a whole bill what comes to this
  phone.
- **The bar's prices** are a sheet of their own, reached from the payment: on the left
  what was ordered and who had it (a tap changes the line), on the right one field with
  the decimal keyboard, whose own key jumps to the next price missing. The sum stays in
  the sticky bar, with one sentence that says whether it matches the total typed. A
  price typed for a cubata is offered for the others in one tap. What is not real is
  said in orange: "a ojo" on each line and person with a guess in it, "el de antes"
  under a price brought from an earlier round, with "Borrarlos: es otro bar" in a card
  above them all. Closing the sheet loses nothing typed while the page stays open. Something ordered whose
  line was taken away is named in cherry, with a button that puts it back.
- **What changes under whoever is typing** is said in the strip at the top, and the focus
  stays on the same drink. A round that arrives while a bill is open shows unmarked, with
  the list of rounds unfolded.
- **A difference** between the prices and the total is written in cherry, with one option
  that shares it out; "Pagado" does not go on until it is pressed or put right.
- **The pot** never asks anything of a table that has none: it is a link until somebody
  wants it. Its sheet has one question, how much each one puts in, with everybody
  already marked. When it is open, "El bote" is the first way of paying and comes
  pressed, and the line under it says what will be left, or who adds what is missing.
- **La dolorosa** starts with this phone: the buttons for what is still to be noted
  down ("¿Quién pagó la ronda 2?", "Ya tenemos la cuenta"), with a line under them that tells of the ticket's photo, then "Estás en paz" or
  its own debts, each with its "Hecho", which asks "¿Seguro?" first; over `MANY` people owing it are one total
  with the list folded. Then how the bill is shared, as one option that says
  the way in use, and everything else in folded lines, one per question: who pays
  whom (a card per person who receives, with the total in olive and a line for each
  one who pays), what is already paid, how each one stands, the pot and the rounds.
- **How the bill is shared** is two large options, "A partes iguales" and "Cada uno lo
  suyo", each with one line saying what it means, the chosen one pressed. It is
  reached from La dolorosa only. Under them it says that the exact way is the bar's
  prices, with a button to put them.
- **"Cómo funciona"** is a sheet to read when somebody wants it: four steps with the
  page's own drawings, the ways of sharing with an example in a frame, and the questions
  folded. Its links are quiet: on the start page, on a table that has ordered nothing yet
  and in La dolorosa, where it opens at the sums. Nothing opens by itself or is in the header.
- **Sheets** rise from the bottom as a `<dialog>`: the invitation, the bill, who pays,
  a round to correct, prices. They close by the ✕, by a tap outside and by Esc.

## Behaviour that the design relies on

- The CSP is `style-src 'self'`: no style attribute in the markup. A drink's and a
  face's colour are set through `element.style`, which that policy allows. Every
  guest-typed value goes in as a text node.
- Touch targets are 3rem at least; body text is 17 px and follows the system's text
  size (`<meta name="text-scale">`). Fields are over 16 px, so iOS does not zoom.
- Every control answers a press by shrinking a little, and a button waiting for the
  server dims (`aria-busy`).
- Motion is the sheet rising, the shout and the cap turning; all of it is off under
  `prefers-reduced-motion: reduce`.
- A redraw keeps the focus on the same control (`keepFocus` in `web/app.js`), because
  the page redraws whenever the table changes.
- Safe-area insets pad the header, the footer and the sheets, for a phone with a notch
  or the page opened from the home screen.

## Looking at it

`npm run dev` serves the page on a local D1 at http://localhost:8787. Open a table,
then the same `/m/…` address in a private window to be a second person, and call a
round from one to see the shout on the other.
