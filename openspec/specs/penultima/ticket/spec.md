# Capability: ticket

The photo of the bar's ticket fills in the bar's prices of a round or a bill
([`bill`](../bill/spec.md)): it is read on the phone, its lines are matched with what was
ordered, and somebody looks at the result before it counts. The Worker knows nothing of
it: what it gets are the same lines as when they are typed.

- **Source:** `packages/penultima/web/photo.js`, `packages/penultima/web/reader.js`,
  `packages/penultima/web/ticket.js`, `packages/penultima/web/match.js`, and the sheets in
  `packages/penultima/web/app.js` (`photoSheet`, `takeTicket`, `ticketNotes`)
- **Verified by:** `packages/penultima/tests/photo.test.ts`,
  `packages/penultima/tests/ticket.test.ts`, `packages/penultima/tests/match.test.ts`
  (Vitest). The sheets, and the reading itself with a ticket drawn for it:
  `scripts/evening.py`.

---

### Requirement: The photo never leaves the phone

The photo SHALL be read in the browser. No request SHALL carry it or what it says, and it
SHALL NOT be stored. The program that reads it SHALL be served by the site itself and
SHALL be downloaded only when somebody takes a photo, after saying how much it weighs
the first time. Only that program's script SHALL be allowed to run WebAssembly, and it
SHALL be able to ask for nothing outside the site.

#### Scenario: the reader's own policy
- **WHEN** the headers are read
- **THEN** there are two policies: the page's, with no WebAssembly, and the reader's, which allows it and requests to the site only
- *Verifies:* `page.test.ts: only the script that reads a ticket may run the reader's program, and it asks for nothing outside`

#### Scenario: nobody has asked for a photo
- **WHEN** the page's own files are read
- **THEN** none of the scripts of the photo is among those it loads at the start
- *Verifies:* `page.test.ts: what reads a ticket is only asked for when somebody wants a photo`

#### Scenario: what is said to be downloaded
- **WHEN** the reader's files are weighed
- **THEN** they are what the page counts the progress against, and unpack whole
- *Verifies:* `photo.test.ts: weigh what the page says they do, and are whole`

### Requirement: The photo never stands in the way

Typing only the total and putting the prices by hand SHALL stay in the same sheet as the
photo. Reading SHALL show how far it is and SHALL be cancellable at any moment, going on
by hand from the same sheet with what had been typed. With no news from the download or
the reading for `QUIET` (`web/photo.js`) it SHALL stop and say so. A browser that cannot
run the reader SHALL be told before downloading it.

#### Scenario: ways of trying
- **WHEN** the first reading of a photo adds up, when three readings do not, and when none says anything
- **THEN** it stops at the first; it keeps the best of the three without turning the photo; and it tries the other three sides and gives up
- *Verifies:* `photo.test.ts: stops at the first way that adds up`, `photo.test.ts: keeps the best of the ways that do not, without turning what already says something`, `photo.test.ts: turns it when it says nothing, and gives up after the last side`

### Requirement: The ticket is laid flat before it is read

The page SHALL find the paper by itself when it stands out from the table and SHALL let
its four corners be moved, by touch and with the arrow keys, and the photo be turned.
What is inside SHALL be laid flat and its shadows evened out.

#### Scenario: a sheet on a dark table
- **WHEN** a photo has a bright sheet with writing on a darker table, and another is all of one shade
- **THEN** the corners are the sheet's, and there are none in the second
- *Verifies:* `photo.test.ts: finds the paper on a darker table, and says nothing when there is none`

#### Scenario: flat and evenly lit
- **WHEN** a part of a photo is taken by its corners, and a sheet has a shadow across it
- **THEN** only that part is left, and the paper is white and the ink dark on both sides
- *Verifies:* `photo.test.ts: lays flat what is inside the corners`, `photo.test.ts: takes a shadow off the paper and keeps the ink`, `photo.test.ts: turns a quarter at a time`

### Requirement: What was sold is told from the rest of the ticket

Each line sold SHALL give what it is, how many and its amount; the header, the VAT, how
it was paid and the change SHALL NOT be lines. Two amounts read as one SHALL be parted
and a lost comma put back. A ticket with no price of one, with no quantities, or with a
name cut in two lines SHALL be read. A text that is not a ticket SHALL give nothing.

#### Scenario: an ordinary ticket
- **WHEN** it has a header, two lines, a total, the VAT and a card payment
- **THEN** it gives the two lines and the total
- *Verifies:* `ticket.test.ts: reads quantity, name, price and amount, and nothing of what is round them`

#### Scenario: read badly
- **WHEN** two amounts come glued, a comma is missing, or there are specks before the quantity
- **THEN** each line has its own amount and quantity
- *Verifies:* `ticket.test.ts: parts two amounts read as one, and keeps the figures of a name`, `ticket.test.ts: gives an amount back the comma it lost`, `ticket.test.ts: leaves out the specks before the quantity and round the name`

#### Scenario: other ways of printing it
- **WHEN** the quantity is missing, after the name or on a line of its own, a name takes two lines, or the same thing is printed twice
- **THEN** each thing is one line with how many there were
- *Verifies:* `ticket.test.ts: reads tickets with no price of one, with no quantity, or with it after the name`, `ticket.test.ts: joins a name cut in two lines, whichever has the amount`, `ticket.test.ts: adds up the same thing asked for twice`, `ticket.test.ts: does not take 2x1 for a quantity`

#### Scenario: a letter
- **WHEN** the text is a letter, nothing at all, or noise with a couple of numbers
- **THEN** it is no ticket
- *Verifies:* `ticket.test.ts: is said to be nothing`

### Requirement: Nothing is put right in silence

An amount SHALL be put right only when exactly one way of reading the lines adds up to the
total, and SHALL be marked for somebody to look at. With several ways, or no total, each
doubt SHALL be left and said beside its line. The page SHALL say when no total was read
and how much the lines are off from it. A discount and VAT charged apart SHALL be told
from an error. A total somebody typed SHALL NOT be replaced: the difference SHALL be said.

#### Scenario: only one way
- **WHEN** one amount has a figure wrong and the total is right, when the only column is the price of one, or when how many does not fit
- **THEN** it is put right and marked
- *Verifies:* `ticket.test.ts: puts an amount right when only one way adds up, and says so`, `ticket.test.ts: puts right how many there are when the amount and the price of one say it, but not in a 2x1`

#### Scenario: several ways, or none
- **WHEN** two amounts have a figure too many, or there is no total
- **THEN** nothing is changed and each line keeps its doubt
- *Verifies:* `ticket.test.ts: repairs nothing when several ways would do`, `ticket.test.ts: marks the line whose units by price are not its amount, with no total to tell`

#### Scenario: an amount that is missing
- **WHEN** one line has no amount, and then two
- **THEN** the only one is what is left of the total, marked, and the two stay without a price
- *Verifies:* `ticket.test.ts: works out the only amount missing, and leaves two of them empty`

#### Scenario: a discount, the VAT and the cash
- **WHEN** a ticket has a discount, VAT apart or not included, no word for its total, or was paid in cash
- **THEN** each is told, the total may come from a card payment, and never from the cash handed over
- *Verifies:* `ticket.test.ts: says what is off, the discount and the VAT charged apart`, `ticket.test.ts: takes the total from the line below, or from what was paid by card, never from the cash handed over`

### Requirement: Only what is certain is taken as an order

The lines SHALL be matched only with what was ordered in the rounds covered. A line SHALL
be taken as an order by the name of the drink, by what somebody typed, slips and accents
apart, or by a name the table has already said is that order. By its kind or brand, or
because it is the only one left with the same quantity, it SHALL only be suggested, and
said to be so with a way to undo it. When two could be it, none SHALL be chosen: the
line SHALL offer the orders it could be. Food SHALL NOT be taken for a drink.

#### Scenario: by its name
- **WHEN** the ticket has a caña, a cola and a zero, and names typed with slips or as they sound
- **THEN** each goes with its order, and the plain cola is not the zero
- *Verifies:* `match.test.ts: is certain of a drink by its name, and tells the plain one from the zero`, `match.test.ts: knows a name typed with slips, as it sounds or without its accents`

#### Scenario: by its brand or by elimination
- **WHEN** a beer brand meets the only beer ordered, five mixed drinks meet two orders that add up to five, and an unknown name is the only one left
- **THEN** they are suggested
- *Verifies:* `match.test.ts: only suggests by the brand, and by what is left when nothing else fits`

#### Scenario: two could be
- **WHEN** two beers of the ticket could be either of two orders, or the quantities differ
- **THEN** none is chosen, and each line offers only the orders it could be
- *Verifies:* `match.test.ts: does not choose when two could be`, `match.test.ts: offers for a line only the orders it could be`

#### Scenario: brands and food
- **WHEN** the ticket has another brand, another spirit, or a caña de lomo
- **THEN** it is not the drink that was ordered
- *Verifies:* `match.test.ts: does not take one brand or spirit for another`, `match.test.ts: does not take food for a drink`

#### Scenario: the same bar again
- **WHEN** the table has already noted that name as an order
- **THEN** it is certain the next time
- *Verifies:* `match.test.ts: remembers what the table said a name was`

### Requirement: Nothing is dropped

Every line of the ticket and every order SHALL be in the prices: a line nobody ordered
SHALL be shared by all until somebody says who had it, and an order that is not in the
ticket SHALL be said to be missing from it and SHALL have no price. A bucket SHALL be shared by whoever
drank beer, by how many they had. One amount for several orders SHALL be split by units.
A different quantity SHALL be said. What was added by hand SHALL stay.

#### Scenario: what does not fit
- **WHEN** the ticket has a tortilla nobody ordered and lacks a vermú that somebody did
- **THEN** both are in the list, each saying so
- *Verifies:* `match.test.ts: drops nothing: neither an order the ticket does not have nor a line nobody ordered`

#### Scenario: a bucket
- **WHEN** three buckets meet twelve tercios of two people and three cañas of one of them
- **THEN** the buckets are shared 8 and 7, and the cañas cost nothing more
- *Verifies:* `match.test.ts: shares a bucket among whoever drank beer, by how many they had`

#### Scenario: one price for two orders, more than ordered, and lines by hand
- **WHEN** 20.00 € pay one rum and two gins, the ticket has four cañas and three were ordered, and bravas were already added by hand
- **THEN** they are 6.67 € and 13.33 €; it says there are four; and the bravas take the ticket's price and keep who had them
- *Verifies:* `match.test.ts: parts one price among several orders to the cent`, `match.test.ts: says when the ticket has more or fewer than were ordered`, `match.test.ts: keeps a line added by hand, with the ticket's price when it is there`, `match.test.ts: adds up to the ticket, whatever fits`
