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
  `scripts/evening.py`; with hundreds of worse ones: `scripts/hard_photos.py`.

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

#### Scenario: the program is the one that was checked
- **WHEN** its three files are unpacked
- **THEN** each has the SHA-256 written down for it
- *Verifies:* `photo.test.ts: each has its SHA-256 once unpacked`

#### Scenario: only its files are kept
- **WHEN** the headers are read
- **THEN** each file kept for a year is there by its own name, so that an address with nothing in it is never kept as if it were one
- *Verifies:* `page.test.ts: only the reader's own files are kept for a year, by their names`

### Requirement: The photo never stands in the way

Typing only the total and putting the prices by hand SHALL stay in the same sheet as the
photo. Reading SHALL show how far it is and SHALL be cancellable at any moment, going on
by hand from the same sheet with what had been typed. With no news from the download or
the reading for `QUIET` (`web/photo.js`) it SHALL stop and say so; the time the phone spends
looking at something else does not count. A reading made only to check another SHALL NOT lose it
when it fails or takes longer than `CHECKING`. The table SHALL open within seconds even when what
reads a ticket does not come. Whatever fails SHALL be said with what to do, and
trying again SHALL use the same photo when it could be opened or only the reader was missing. A browser that cannot
run the reader SHALL be told before downloading it. A photo larger than `MOST_DECODED`
(`web/photo.js`) SHALL be refused before it is opened, saying what to do. What is being
typed, and the prices already read from a photo with their doubts, SHALL survive the phone
closing the page, in that tab only, and until its sheet is opened again or somebody else notes that round; the photo
does not. «Pagado» with prices read and not accepted SHALL lead to them, and paying only the
total without them SHALL be one tap away.

#### Scenario: something fails on the way
- **WHEN** the reader's download is cut or stops halfway, the reader breaks, or the file is of a kind this browser does not open, too large, empty or not a ticket
- **THEN** each says what happened, the amount typed is still there, and the same photo is read at the next try when it can be
- *Verifies:* `photo.test.ts: with no news for a while is given up, and stopped`, `photo.test.ts: one that breaks halfway says so, and so does what is asked of it later`, `scripts/mishaps.py`

#### Scenario: the second reading fails
- **WHEN** a photo was read well and the reading that checks its counts breaks or never ends
- **THEN** what was read first is kept
- *Verifies:* `photo.test.ts: that fails leaves the first one`, `photo.test.ts: that never ends leaves the first one`

#### Scenario: «Pagado» with the ticket not looked at
- **WHEN** a ticket was read, its sheet was closed without «Listo» and «Pagado» is pressed
- **THEN** its prices open, saying so, and nothing is noted; «Pagar solo con el total, sin esos precios» keeps the total and leaves them out
- *Verifies:* `scripts/mishaps.py`

#### Scenario: the phone looks at something else
- **WHEN** the page is in the background for minutes while it reads, and when the phone closes it with a ticket read and not yet paid
- **THEN** the reading goes on when somebody comes back; and the prices, the doubts and what was answered about them are there again
- *Verifies:* `photo.test.ts: a phone looking at something else stops it, and it goes on when somebody comes back`, `photo.test.ts: the time the phone looks at something else does not count`, `scripts/mishaps.py`

#### Scenario: a browser or a photo it cannot work with
- **WHEN** the browser lacks something the photo needs, and when the first bytes of a photo say its size
- **THEN** it is known before downloading the reader, and before opening the photo
- *Verifies:* `photo.test.ts: a browser that lacks something the photo needs is told so`, `photo.test.ts: its size is read from its first bytes`, `page.test.ts: what reads a ticket calls nothing newer than the browsers it says it works in`

#### Scenario: ways of trying
- **WHEN** the first reading of a photo adds up, when three readings do not, and when none says anything
- **THEN** it stops at the first; it keeps the best of the three without turning the photo; and it tries the other three sides and gives up
- *Verifies:* `photo.test.ts: stops at the first way that adds up`, `photo.test.ts: keeps the best of the ways that do not, without turning what already says something`, `photo.test.ts: turns it when it says nothing, and gives up after the last side`

### Requirement: The ticket is laid flat before it is read

The page SHALL find the paper by itself when it stands out from the table and SHALL let
its four corners be moved, by touch and with the arrow keys, and the photo be turned. When
the paper has four straight sides that go two by two the photo SHALL be read at once, and the
corners SHALL be offered while it is read and with its result; otherwise, and when nothing
was read, they SHALL come first.
What is inside SHALL be laid flat, with the curl of the paper taken out, and its shadows evened
out.

#### Scenario: a sheet on a dark table
- **WHEN** a photo has a bright sheet with writing on a darker table, and another is all of one shade
- **THEN** the corners are the sheet's, and there are none in the second
- *Verifies:* `photo.test.ts: finds the paper on a darker table, and says nothing when there is none`

#### Scenario: no doubt about the corners
- **WHEN** a sheet has four straight sides, even filling the photo; and when it has a corner folded or is much narrower at one end
- **THEN** the first is read at once, and the second asks for its corners
- *Verifies:* `photo.test.ts: is sure of a sheet with four straight sides, though it fills the photo, and not of one with a corner folded or much narrower at one end`, `scripts/evening.py`

#### Scenario: flat and evenly lit
- **WHEN** a part of a photo is taken by its corners, and a sheet has a shadow across it
- **THEN** only that part is left, and the paper is white and the ink dark on both sides
- *Verifies:* `photo.test.ts: lays flat what is inside the corners`, `photo.test.ts: takes a shadow off the paper and keeps the ink`, `photo.test.ts: turns a quarter at a time`

#### Scenario: paper that curls
- **WHEN** the top and the bottom of a sheet bend the same way, and when they are straight
- **THEN** the first is read as flat, and the second is left as it is
- *Verifies:* `photo.test.ts: lays flat a sheet that curls, and leaves a straight one as it is`

### Requirement: What was sold is told from the rest of the ticket

Each line sold SHALL give what it is, how many and its amount; the header, the VAT, how
it was paid and the change SHALL NOT be lines. Something with how many and an amount SHALL
be a line whatever its words, as "1 Pizza base fina" or "1 Café desc.". Two amounts read as one SHALL be parted
and a lost comma put back. A ticket with no price of one, with no quantities, or with a
name cut in two lines SHALL be read. A text that is not a ticket SHALL give nothing.

#### Scenario: an ordinary ticket
- **WHEN** it has a header, two lines, a total, the VAT and a card payment
- **THEN** it gives the two lines and the total
- *Verifies:* `ticket.test.ts: reads quantity, name, price and amount, and nothing of what is round them`

#### Scenario: cash, and what was free
- **WHEN** the ticket was paid "AL CONTADO", or has something free at "0,00 0,00"
- **THEN** the payment is not a line, and what was free has no doubt
- *Verifies:* `ticket.test.ts: what was paid in cash is not something sold, and what was free has no doubt`

#### Scenario: words of a tax or a discount in what was sold
- **WHEN** the ticket has a "PROMO CUBO", a "Pizza base fina", a "CAFE DESC." or a beer "0,0"
- **THEN** each is a line with its own amount
- *Verifies:* `ticket.test.ts: a line with how many and an amount is something sold, whatever its words`, `ticket.test.ts: the 0,0 of a beer is its name and not an amount`

#### Scenario: the total by another name
- **WHEN** it is "TOTAL (IVA INCLUIDO)", or a last "IMPORTE" alone with no other total
- **THEN** it is the total, wherever the amount is in the line
- *Verifies:* `ticket.test.ts: with the VAT in it`, `ticket.test.ts: as an amount alone, when nothing else is the total`

#### Scenario: read badly
- **WHEN** two amounts come glued, a comma is missing, or there are specks before the quantity
- **THEN** each line has its own amount and quantity
- *Verifies:* `ticket.test.ts: parts two amounts read as one, and keeps the figures of a name`, `ticket.test.ts: gives an amount back the comma it lost`, `ticket.test.ts: leaves out the specks before the quantity and round the name`, `ticket.test.ts: the price of one with figures before it is the one that makes the amount`, `ticket.test.ts: a comma read as a bar is one, and half a portion is not`

#### Scenario: other ways of printing it
- **WHEN** the quantity is missing, after the name or on a line of its own, a name takes two lines, or the same thing is printed twice
- **THEN** each thing is one line with how many there were
- *Verifies:* `ticket.test.ts: reads tickets with no price of one, with no quantity, or with it after the name`, `ticket.test.ts: joins a name cut in two lines, whichever has the amount`, `ticket.test.ts: adds up the same thing asked for twice`, `ticket.test.ts: does not take 2x1 for a quantity`, `ticket.test.ts: how many is read after the name when the ticket has it there`, `ticket.test.ts: reads how many by the price of one written together, or with a dash to the name`

#### Scenario: a letter
- **WHEN** the text is a letter, nothing at all, or noise with a couple of numbers
- **THEN** it is no ticket
- *Verifies:* `ticket.test.ts: is said to be nothing`

### Requirement: Nothing is put right in silence

An amount SHALL be put right only when exactly one way of reading the lines adds up to the
total, and SHALL be marked for somebody to look at. With several ways, or no total, each
doubt SHALL be left and said beside its line. The page SHALL say when no total was read
and how much the lines are off from it. A discount and VAT charged apart SHALL be told
from an error: the VAT only when its printed quotas, at a rate that exists, are the whole
difference and the ticket has a subtotal or says that the VAT is not included. With neither,
the page SHALL say that it may be the VAT or a line that is missing, and ask. The difference SHALL be shared
without asking only when the discount or that VAT explains it to the cent; any other SHALL
wait for somebody to say so. A total somebody typed SHALL NOT be replaced: the difference SHALL be said.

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
- *Verifies:* `ticket.test.ts: says what is off, the discount and the VAT charged apart`, `ticket.test.ts: takes the total from the line below, or from what was paid by card, never from the cash handed over`, `ticket.test.ts: the card pays part of it: the total that was read stays`

#### Scenario: part of it was paid before
- **WHEN** a ticket has a payment on account ("ENTREGA A CUENTA", "ANTICIPO", "SEÑAL"), with its total before or after taking it off
- **THEN** it is not a discount: the whole bill is shared, and the page says how much was paid before and that whoever pays now owes it to whoever put it, as a bill has one payer; "ENTREGA" alone is the cash handed over beside a "CAMBIO", a "VUELTA" or an "A DEVOLVER", or when it is as much as the total or more
- *Verifies:* `ticket.test.ts: is neither a discount nor something sold, and the bill stays whole`, `ticket.test.ts: goes back into a total printed without it`, `ticket.test.ts: is not the cash handed over, nor something with those words`

#### Scenario: a line was lost
- **WHEN** a line was not read and the ticket also has a discount, or a VAT whose rate, base or quota is not the difference
- **THEN** the difference is not taken for either, and it is not shared until somebody says so
- *Verifies:* `ticket.test.ts: a discount does not hide a line that was lost`, `ticket.test.ts: the rate, the base or any other number of the VAT is not its quota`, `ticket.test.ts: the VAT of two rates is its two quotas over what the lines add up to`, `ticket.test.ts: a VAT that would explain it is not taken for it unless the ticket says it goes apart`, `match.test.ts: is only the discount or the VAT the ticket explains to the cent`, `match.test.ts: is not when the lines or the total are no longer those of the ticket`

#### Scenario: a line was lost and an order is not on the ticket
- **WHEN** a caña and a vermú were ordered and the ticket reads "1 CAÑA 2,00 / TOTAL 20,00"
- **THEN** the 18.00 € are not the vermú's until somebody says so: the sheet that pays says them in red and does not go on until one tap shares them among all, as a line of their own with the vermú at 0 €, or makes them the vermú's price, or goes back to the prices
- *Verifies:* `match.test.ts: is not put in silence on an order that is not in it`, `match.test.ts: is asked too when what has no price is on the ticket`, `match.test.ts: is no question with every price in its place, or no total`, `scripts/evening.py`

#### Scenario: several orders are not on the ticket
- **WHEN** somebody says that what was not read is theirs, and the ticket has a discount or the VAT apart
- **THEN** they are given only what was not read; the discount or the VAT goes to everybody
- *Verifies:* `match.test.ts: what several missing orders are given leaves the discount and the VAT for everybody`

#### Scenario: a round of the ticket goes away
- **WHEN** another phone pays or takes away one of the rounds the ticket was read for
- **THEN** its prices, its lines and its total go with it, what was typed by hand stays, and the page asks for another photo or the prices by hand
- *Verifies:* `match.test.ts: takes its prices and its lines with it`, `match.test.ts: leaves what was typed by hand`, `match.test.ts: does not give one drink the price of the bucket, nor keeps an order that is gone`, `scripts/evening.py`

#### Scenario: the ticket adds up without an order
- **WHEN** an order is not on a ticket whose lines, discount and VAT are its total
- **THEN** it takes none of it: the sheet asks whether it was charged
- *Verifies:* `match.test.ts: is nothing when it adds up: then the order was not charged, and does not take the VAT either`

#### Scenario: the amount fits the total but not its own price
- **WHEN** the lines add up and one of them is not so many times its price
- **THEN** its doubt stays
- *Verifies:* `ticket.test.ts: keeps the doubt of a line whose price does not go into an amount that adds up`

#### Scenario: misread, and it still adds up
- **WHEN** the total is right and how many of something has nothing on its line to prove it, and it is stuck to the name, or lacks where all the others say it, or the amount does not part into so many, or each would cost under `CHEAP` (0.50 €, `web/ticket.js`) or a price that does not end in 0 or 5 as the bar's others do
- **THEN** how many is marked for somebody to look at, unless as many were ordered and it is certain which order it is
- *Verifies:* `ticket.test.ts: how many is in doubt when the amount does not part into so many`, `ticket.test.ts: how many is in doubt when each would be nearly free`, `ticket.test.ts: how many is in doubt when its figure is stuck to the name`, `ticket.test.ts: how many is in doubt when the ticket says it of all the others, ones too`, `ticket.test.ts: how many is put right when the total says the amount and the price of one goes into it`, `match.test.ts: a count in doubt is certain when the table ordered as many`

#### Scenario: nothing on the ticket proves how many
- **WHEN** a ticket has no price of one, says that there are several of something, and its lines add up
- **THEN** the photo is read once more at another size, and what the two readings count differently is marked
- *Verifies:* `ticket.test.ts: another reading that counts differently leaves it in doubt`, `photo.test.ts: reads again one whose counts nothing proves, and doubts those that change`

#### Scenario: a line without what the others have
- **WHEN** at least half of the lines have the price of one, and a line has neither that nor how many
- **THEN** how many is marked for somebody to look at
- *Verifies:* `ticket.test.ts: how many is in doubt when only this line has neither that nor the price of one`, `ticket.test.ts: the same when what most of the others have is lost here`

#### Scenario: a photo that is hard to read
- **WHEN** drawn photos of tickets in several layouts are faded, creased, curled, in the shade, tilted, dim, blurred, small, with a finger over them or all at once
- **THEN** each reading is counted as right, warned or wrong in silence, and the script fails with any of the last; when the total is missing or not met, or several prices are in doubt, the page asks for another photo
- *Verifies:* `scripts/hard_photos.py`

#### Scenario: the word of the VAT is spoiled
- **WHEN** a line of a few letters has the amount that a rate of the VAT makes of all the others, and the total agrees
- **THEN** it is the VAT and not something sold
- *Verifies:* `ticket.test.ts: the VAT line with its letters spoiled is not something sold`

#### Scenario: another total elsewhere on the ticket
- **WHEN** the lines and the total agree, and the card or the cash less its change agrees with the VAT and its base on another amount
- **THEN** the page says that amount; one of them alone is not enough
- *Verifies:* `ticket.test.ts: another total said twice elsewhere is told`

#### Scenario: the total itself is misread
- **WHEN** the lines add up to the VAT and its base, and the total printed is another
- **THEN** the total is theirs, and the page says the amount that was printed
- *Verifies:* `ticket.test.ts: a total that neither the lines nor the VAT with its base say is not taken`

#### Scenario: thousands of spoiled tickets
- **WHEN** invented tickets have lines lost and figures lost, changed or added, always the same ones
- **THEN** what is shared is the total to the cent, those read wrong with nothing said and those doubted for nothing stay under the ceilings of the test, and a ticket read whole is never doubted
- *Verifies:* `fuzz.test.ts: spoiled tickets: what is shared is the total, and hardly any is wrong in silence`

#### Scenario: what is still in doubt when it is going to be paid
- **WHEN** somebody is done with the prices and some line is a guess, was not read well, is not on the ticket or belongs to nobody
- **THEN** the sheet that pays says how many are left to look at, with the only way back to them, and lets it be paid; what was free is not one of them
- *Verifies:* `match.test.ts: counts what nobody has looked at yet`, `match.test.ts: is nothing to look at when it was free`, `ticket.test.ts: something on the house is one, not none`, `scripts/evening.py`

### Requirement: What nobody ordered is asked about when it matters

Before paying, the sheet SHALL ask, one thing at a time and before anything else, about a line
that nobody ordered when it could be an order the ticket does not have, or the rest of one it has
fewer of; the orders with as many units SHALL come first. A caña, a doble and a tercio SHALL be
offered for each other, and never taken as each other. It SHALL also ask, once, when all the
lines nobody ordered are together more than half of the total and more than `HEAVY` (10 €,
`web/match.js`): under that they are a tapa or the bread, and are shared by all without asking.
The answers SHALL be that order, everybody's, somebody's, or not of this table. The last SHALL
take the line and its amount out of the bill, and SHALL be offered only when what is left to pay
is known: every price read, the ticket adding up with no discount and no VAT apart, and its total and
its prices as they were read. A question SHALL be seen whole when "Pagado" is pressed, with nothing over it.

#### Scenario: the bar calls it by another name
- **WHEN** three cañas were ordered and the ticket has 3 BOTELLIN and no caña
- **THEN** it is not matched, and before paying the first answer offered is that they are the 3 cañas
- *Verifies:* `match.test.ts: is offered first as the order that is missing`, `match.test.ts: offers for a line only the orders it could be`, `match.test.ts: the order with as many comes first`, `scripts/evening.py`

#### Scenario: one of the two was another beer
- **WHEN** two cañas were ordered and the ticket has one caña and one tercio
- **THEN** the tercio is offered as the caña that is missing, and both are shared by who ordered them; a zumo or a beer without alcohol is not
- *Verifies:* `match.test.ts: is offered as the rest of an order that is short, and only of its kind`, `match.test.ts: is no rest of an order when its price was not read, as the order would lose its own`

#### Scenario: another table's lunch
- **WHEN** a caña and a 0,0 were ordered and the ticket also has three wines and two menus, 34.00 € of 38.50 €
- **THEN** it asks whose they are, once; "No es nuestro" leaves a bill of 4.50 €. With croquetas and bread for 10.00 € it asks nothing
- *Verifies:* `match.test.ts: is asked about when it is most of a ticket that is not small, and not for a tapa`, `match.test.ts: is not asked again once somebody has said whose it is`, `match.test.ts: goes out of the ticket with its amount when it is not of this table`, `scripts/evening.py`

### Requirement: Only what is certain is taken as an order

The lines SHALL be matched only with what was ordered in the rounds covered. A line SHALL
be taken as an order by the name of the drink, by what somebody typed, slips and accents
apart, or by a name the table has already said is that order. By its kind or brand, or
because it is the only one left with the same quantity, it SHALL only be suggested, and
said to be so with a way to agree and another to undo it. A word on the ticket that the
order does not explain SHALL make it a suggestion at most, and one that comes after any
other line without such words; what is cooked "al vino" or "a la sidra" SHALL be food.
Without alcohol, without gas and the bottle SHALL be told from the plain one. When two could be it, none SHALL be chosen: the
line SHALL offer the orders it could be. Food SHALL NOT be taken for a drink.

#### Scenario: by its name
- **WHEN** the ticket has a caña, a cola and a zero, and names typed with slips or as they sound
- **THEN** each goes with its order, and the plain cola is not the zero
- *Verifies:* `match.test.ts: is certain of a drink by its name, and tells the plain one from the zero`, `match.test.ts: knows a name typed with slips, as it sounds or without its accents`

#### Scenario: by its brand or by elimination
- **WHEN** a beer brand meets the only beer ordered, five mixed drinks meet two orders that add up to five, and an unknown name is the only one left
- **THEN** they are suggested
- *Verifies:* `match.test.ts: only suggests by the brand, and by what is left when nothing else fits`

#### Scenario: a dish with the drink's name
- **WHEN** a red wine was ordered and the ticket has a Rioja and a "Carrillera vino tinto"
- **THEN** the Rioja is suggested; and neither a "Café doble" is certain to be a beer nor a "Cerveza" the one without alcohol
- *Verifies:* `match.test.ts: does not take for certain a dish or another drink with the name in it`, `match.test.ts: the beer without goes with the one without`

#### Scenario: two could be
- **WHEN** two beers of the ticket could be either of two orders, or the quantities differ
- **THEN** none is chosen, and each line offers only the orders it could be
- *Verifies:* `match.test.ts: does not choose when two could be`, `match.test.ts: offers for a line only the orders it could be`

#### Scenario: brands and food
- **WHEN** the ticket has another brand, another spirit, or a caña de lomo
- **THEN** it is not the drink that was ordered
- *Verifies:* `match.test.ts: does not take one brand or spirit for another`, `match.test.ts: does not take food for a drink`

#### Scenario: without alcohol
- **WHEN** a ticket has "CERVEZA SIN", "SIN ALCOHOL", "MAHOU 0,0", "CERVEZA 00", "TOSTADA 0,0", or after a beer "0'0", "0-0", "0 0", "S/A" or "S.A."
- **THEN** it is certain to be the «Cerveza 0,0», never certain to be another beer, and no plain beer is certain to be it; "sin gluten" does not say it is without alcohol
- *Verifies:* `match.test.ts: is never taken for a plain beer without saying so, nor the other way round`, `match.test.ts: has its own card beside the beers, and what was ordered by its old name stays as it was`

#### Scenario: without sugar or caffeine
- **WHEN** a ticket has "COCA COLA ZERO ZERO" or "ZERO SIN CAFEINA", and when it has a plain "ZERO"
- **THEN** the first two are certain to be the «Coca-Cola Zero Zero»; the plain one is only suggested for it, and it for the «Coca-Cola Zero»; "COLA Z/Z" or "ZERO 0" is certain to be neither
- *Verifies:* `match.test.ts: is told on a ticket however it is written`, `match.test.ts: and the Zero are only a guess for each other`

#### Scenario: the same bar again
- **WHEN** the table has already noted that name as an order
- **THEN** it is taken for it the next time, saying so and with the way to undo it
- *Verifies:* `match.test.ts: remembers what the table said a name was`

#### Scenario: a remembered name with another drink's mark
- **WHEN** the table has noted "Mahou" as a caña and the ticket has a "Mahou 0,0", or a bottle of what was a glass
- **THEN** it is not the remembered one
- *Verifies:* `match.test.ts: a remembered name is not that of the one without alcohol, nor that of the bottle`

### Requirement: Nothing is dropped

Every line of the ticket and every order SHALL be in the prices: a line nobody ordered
SHALL be shared by all until somebody says who had it, and an order that is not in the
ticket SHALL be said to be missing from it and SHALL have no price but the one somebody
had typed for it before, which stays and is said to be so. A bucket SHALL be shared by whoever
drank beer, by how many they had. One amount for several orders SHALL be split by units.
A different quantity SHALL be said. What was added by hand SHALL stay.

#### Scenario: what does not fit
- **WHEN** the ticket has a tortilla nobody ordered and lacks a vermú that somebody did
- **THEN** both are in the list, each saying so
- *Verifies:* `match.test.ts: drops nothing: neither an order the ticket does not have nor a line nobody ordered`, `match.test.ts: keeps a price typed before for what the ticket does not have, and counts it to be looked at`

#### Scenario: a bucket
- **WHEN** three buckets meet twelve tercios of two people and three cañas of one of them
- **THEN** the buckets are shared 8 and 7, and the cañas cost nothing more
- *Verifies:* `match.test.ts: shares a bucket among whoever drank beer, by how many they had`

#### Scenario: a bucket with orders of several kinds
- **WHEN** one bucket is suggested for five tercios and a caña, which comes first in the list
- **THEN** the suggestion and the way to undo it are on the line that has the price
- *Verifies:* `match.test.ts: says on the line that has the price that a bucket is a guess`

#### Scenario: one price for two orders, more than ordered, and lines by hand
- **WHEN** 20.00 € pay one rum and two gins, the ticket has four cañas and three were ordered, and bravas were already added by hand
- **THEN** they are 6.67 € and 13.33 €; it says there are four; and the bravas take the ticket's price and keep who had them
- *Verifies:* `match.test.ts: parts one price among several orders to the cent`, `match.test.ts: says when the ticket has more or fewer than were ordered`, `match.test.ts: keeps a line added by hand, with the ticket's price when it is there`, `match.test.ts: adds up to the ticket, whatever fits`
