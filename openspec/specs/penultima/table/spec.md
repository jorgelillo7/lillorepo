# Capability: table

A table of people at a bar, reached by its link alone: whoever has it sits down with a
name, calls rounds and answers them, and no write from one phone is lost to another.

- **Source:** `packages/penultima/src/app.ts`, `packages/penultima/src/tab.ts`,
  `packages/penultima/migrations/`, `packages/penultima/web/sync.js`,
  `packages/penultima/web/app.js`
- **Verified by:** `packages/penultima/tests/worker.test.ts` (Vitest; the Worker runs
  against Node's SQLite with the real migrations), `tests/sync.test.ts` (`pace`) and
  `tests/page.test.ts` (the page's files) and `tests/tables.test.ts` (the start page's
  list). The page runs in a browser and is not covered by the tests: its screens, the shout, the
  screen kept lit, and an unsent action sent again when the server answers.

---

### Requirement: The link is the only key

A table SHALL be reached only by the random token in its address, 128 bits as 22
characters, and the database SHALL keep only that token's SHA-256. There SHALL be no
accounts. An address that names no table SHALL answer 404 to a read and to a write.

#### Scenario: an address nobody was given
- **WHEN** a browser reads or joins a well-formed address that no table has
- **THEN** both get 404
- *Verifies:* `worker.test.ts: a table's address that does not exist answers 404, to read or to write`

### Requirement: A browser sits as one person

Joining SHALL take a name, cleaned of extra spaces and of characters that cannot be
seen and cut to `LIMITS.name` characters without splitting an emoji, and SHALL refuse with 409 a name already at the table, compared without case or
accents. Joining SHALL also take a person already at the table, and seat the browser as
that person. A browser that joins again with the name it already sits as SHALL keep
its seat and add nobody. The Worker SHALL remember the browser by a random id in an
HttpOnly, Secure, SameSite=Strict cookie, set by the first read of a table or by a
write, store only its SHA-256 next to the person, and seat a
browser as one person at most. A browser with no seat SHALL read the table and change
nothing. The hashes SHALL NOT be sent to any page.

#### Scenario: who am I
- **WHEN** two browsers have joined a table and a third reads it
- **THEN** each of the two is told which person it is, and the third is told it is nobody and sees the names
- *Verifies:* `worker.test.ts: whoever has the link sits down with a name, and each browser knows who it is`

#### Scenario: the same name, and taking a seat
- **WHEN** a new browser joins as « ANÁ » at a table that has Ana, then joins as the person Ana
- **THEN** the name is refused with 409 `name-taken`, and the second join seats it as Ana, with the first browser still Ana too
- *Verifies:* `worker.test.ts: a name taken is refused, whatever its accents, and taking that seat works`

#### Scenario: the answer to a join was lost
- **WHEN** a browser that has read the table joins with a name, then joins again with the same name
- **THEN** the second join answers 200 and the table has that person once
- *Verifies:* `worker.test.ts: asking for a seat again, because the answer was lost, gives the same one`

#### Scenario: a name with emoji and invisible characters
- **WHEN** a person is added as a name with a zero-width space, a direction override and two emoji of several parts, then one made only of invisible characters
- **THEN** the first is kept as the visible letters and both emoji whole, and the second is refused with `name`
- *Verifies:* `worker.test.ts: a name keeps its emoji whole and loses what cannot be seen`

#### Scenario: a browser that has not sat down
- **WHEN** a browser with no seat sends an action
- **THEN** it is refused with `not-seated` and the table is unchanged
- *Verifies:* `worker.test.ts: a browser that is not at the table changes nothing`

#### Scenario: the browsers stay private
- **WHEN** a page reads the table
- **THEN** the answer carries no seat and no hash
- *Verifies:* `worker.test.ts: the browsers behind a person are never sent to a page`

### Requirement: One round is open at a time

A call SHALL name the last round its phone knew, and SHALL open a round only if that is
still the last one and it is not open, so several calls made together open one round. A
round SHALL be voidable; a void round SHALL refuse orders and SHALL count for nothing,
and the next call SHALL go on from its number.

#### Scenario: two calls at once
- **WHEN** two people call a round from the same state
- **THEN** one round is open, and both phones see the same caller
- *Verifies:* `worker.test.ts: two people calling at once open one round`

#### Scenario: a round called by mistake
- **WHEN** a round is voided, somebody orders in it, and a new round is called
- **THEN** the order is refused with `round`, and the new round is open with the next number
- *Verifies:* `worker.test.ts: a round called by mistake is taken back, and the next one goes on from it`

### Requirement: A call can be stopped before anybody hears of it

The page SHALL count down `TAKE_BACK` (3 s) before it sends a call, with a button to stop
it. A call stopped, or overtaken by somebody else's round, SHALL NOT be sent. Putting the
phone away SHALL send it at once, and leaving the page SHALL drop it. Whoever called an
open round SHALL find the way to void it at the top of the screen.

#### Scenario: the cap pressed by mistake
- **WHEN** somebody presses the cap and then «Ha sido sin querer», and four seconds go by
- **THEN** the table has no round, on that phone or on another
- *Verifies:* `scripts/evening.py`

#### Scenario: somebody else is faster
- **WHEN** another phone's round opens while this one is counting down
- **THEN** this one shows that round and sends nothing
- *Verifies:* `scripts/evening.py`

### Requirement: No write is lost and none counts twice

A table's state SHALL be one document with a version. A write SHALL read it, apply the
action and store the result only if the version is still the one it read; otherwise it
SHALL wait a short random while and apply the action again on the newer document, up
to `ATTEMPTS` times, and then answer 503. Every action SHALL carry an id, and an action whose id the table has
already applied SHALL change nothing.

#### Scenario: two writes that cross
- **WHEN** one person's order lands while another's is between its read and its write
- **THEN** the round holds both orders
- *Verifies:* `worker.test.ts: a write made while another lands is applied on top of it, not over it`

#### Scenario: everybody answers at once
- **WHEN** fifteen phones send their order for the same round in the same instant
- **THEN** none is refused and the round holds fifteen orders
- *Verifies:* `worker.test.ts: fifteen phones answering in the same instant all get their order in`

#### Scenario: a tap sent twice
- **WHEN** the same action is sent twice with the same id
- **THEN** it is applied once and the version does not move the second time
- *Verifies:* `worker.test.ts: the same action sent twice counts once`

### Requirement: A tap that did not arrive is said, kept and sent again

When an action gets no answer the page SHALL say so, offer to send it again exactly as
it was, and send it by itself with the next answer that does arrive, unless more than
`FRESH_TAP` (2 min) has passed since the tap: from then on only by hand. It SHALL keep the last such
action, through sheets and other messages. A later action about the same thing (the
same person's order in the same round, the same debt) SHALL take its place, also when the
older one fails after the newer was tapped, so it is not sent over it. A page whose first read found no network
SHALL try again when the network or the page comes back.

The page runs in a browser: `scripts/evening.py` plays a lost tap, one that fails
late and one sent again from a sheet against a running site.

### Requirement: Anyone orders, for themselves or for another

An order SHALL be one of the drinks of `web/drinks.js`, a pass, or free text of up to
`LIMITS.drink` characters that counts as one of `COUNTS_AS` when the bill is split. A
drink that has kinds SHALL keep the name it was ordered by, cleaned and cut to the same
length; any other drink SHALL drop a name sent with it. A drink that is `told` SHALL be
stored with its own name, so that a page opened before it was on the menu reads it. What was
ordered as something that is no longer offered SHALL keep its name and its share. Any
seated person SHALL be able to order for any person at the table and to add a person by
name. An order for a round that is closed and still on its way (no payer, not served
and in no bill) SHALL be kept and marked late, unless it is a pass.

#### Scenario: a late order
- **WHEN** somebody orders after the round was closed
- **THEN** the order is in the round, marked late
- *Verifies:* `worker.test.ts: an order that arrives with the round closed is kept and marked late`

#### Scenario: somebody without a phone
- **WHEN** a person adds «Abuela» and orders « Tinto de  verano » for her
- **THEN** she is at the table and her order is «Tinto de verano», counting as a refresco
- *Verifies:* `worker.test.ts: anyone orders for somebody without a phone`

#### Scenario: which soft drink
- **WHEN** a refresco is ordered as «Fanta limón» and a caña is ordered with a name
- **THEN** the refresco keeps «Fanta limón» and nothing else, and the caña has no name
- *Verifies:* `worker.test.ts: a soft drink keeps which one it is; a beer takes no name`

#### Scenario: a beer without alcohol
- **WHEN** two people order the card «Cerveza 0,0» and a third has the older «Cerveza sin»
- **THEN** the list says 2 «Cervezas 0,0» and 1 «Cerveza sin», the three pay the same, and a page that does not know the card reads its name
- *Verifies:* `worker.test.ts: a page that does not know the 0,0 yet still reads its name`, `match.test.ts: has its own card beside the beers, and what was ordered by its old name stays as it was`

#### Scenario: a cola with neither sugar nor caffeine
- **WHEN** somebody opens Refresco, or the mixers of a cubata
- **THEN** «Coca-Cola Zero Zero» comes right after «Coca-Cola Zero»
- *Verifies:* `match.test.ts: comes right after the Zero, alone and in a cubata`

#### Scenario: told apart without reading
- **WHEN** a round has several drinks that a list offers by name, such as the three colas, and one typed by hand
- **THEN** each offered one has a drawing of its own, except a crianza, which has the red wine's, and the typed one has its card's, wherever they are drawn: where it is chosen, beside who ordered it, in the list for the bar and in its prices
- *Verifies:* `drinks.test.ts: whatever is offered by name has a drawing of its own, and what is written takes the one of its card`

### Requirement: The usual for everybody in one go

In an open round, one action SHALL order for each person still at the table who has not
answered their latest real drink. An answer already given SHALL stay, and whoever has no
earlier drink SHALL stay among those missing.

#### Scenario: the same for everybody
- **WHEN** one person has answered, another drank a caña in the round before and a third has never ordered
- **THEN** the first keeps their answer, the second has a caña and the third is still missing
- *Verifies:* `pot.test.ts: the same for everybody fills in the usual of whoever has not answered, and nobody else's`

### Requirement: Who paid can be said and corrected

Paying SHALL record who paid a round and, optionally, its amount in whole cents, and
SHALL close the round. Paying again SHALL replace both, and no amount SHALL leave the
round on the table's approximate prices. A round that is in a bill SHALL NOT be paid
on its own: the write is refused with `billed`.
Whoever notes it SHALL say what they were looking at: if another phone noted something else
meanwhile, that SHALL stay and the second SHALL be told, and may then change it knowingly. A
page that does not say it, as those from before, is taken as it comes.

#### Scenario: the wrong payer
- **WHEN** a round is paid by one person with an amount, then by another with none
- **THEN** the round is closed, paid by the second, with no amount
- *Verifies:* `worker.test.ts: who paid and how much can be corrected afterwards`

#### Scenario: two phones pay the same round at once
- **WHEN** two people note who paid the same round, or correct the same bill, each without having seen the other's: the payer, the total or the prices
- **THEN** the first stays and the second is told; when both say the same, prices included, nobody hears of it
- *Verifies:* `worker.test.ts: two phones paying the same round at once: the first stays, and the second is told`, `worker.test.ts: two phones putting the same bill right at once: the first stays, and the second is told`, `prices.test.ts: putting right its prices: the first stays, and the second is told`, `prices.test.ts: changing only who paid does not bring old prices back`, `prices.test.ts: both with the same prices: nobody hears of it, and the same in a bill`, `prices.test.ts: the mark is short however long the bill is, the page and the table make the same one, and nothing else is taken for it`, `scripts/mishaps.py`

#### Scenario: a total typed over prices another phone put
- **WHEN** one phone has only a total typed when another notes the prices, and «Pagado» is pressed after being told
- **THEN** the prices stay if the total agrees with them; if not, the page says they would be taken away, and only pressing again does it
- *Verifies:* `prices.test.ts: a total typed over somebody's prices keeps them when they agree, and the table takes it`, `scripts/mishaps.py`

#### Scenario: a payment refused with its sheet closed
- **WHEN** what was sent with no network arrives after another phone noted who paid, and its sheet is no longer open
- **THEN** the page says it was not noted, and «Verlo» opens what is
- *Verifies:* `scripts/mishaps.py`

#### Scenario: the pot goes away while it is chosen
- **WHEN** the last money of a pot is taken back with the pot chosen in an open sheet, or on the way of «Pagado»
- **THEN** the page says there is no pot, keeps the amount typed and asks who pays
- *Verifies:* `scripts/mishaps.py`

#### Scenario: the answer to «Pagado» is lost
- **WHEN** a payment is noted and the phone does not hear so, and it is sent again, or «Pagado» is pressed again
- **THEN** there is one payment and one bill
- *Verifies:* `worker.test.ts: the same action sent twice counts once`, `prices.test.ts: a bill with prices sent twice is one bill`, `scripts/mishaps.py`

### Requirement: One person carries a round, and a bar may charge at the end

Closing a round SHALL record who closed it (`closer`), and closing a closed round SHALL
change nothing. The `serve` action SHALL close a round as served with nobody paying it
and SHALL mark the table as charged at the end (`atEnd`), which every page is sent; on a
round already paid or billed it SHALL change nothing.
Paying a round that had no payer and is the table's last SHALL take that mark off;
paying an earlier one SHALL leave it.

The `bill` action SHALL record one amount and its payer for every closed round with a
drinker, no payer and no bill, each of which is then in that bill. Given `rounds` it
SHALL take only those, and SHALL be refused with `order-changed` if one of them is no
longer unpaid. Given `bill` it SHALL correct that bill and leave its rounds. It SHALL be
refused with `no-rounds` when there is none and with `bills` past `LIMITS.bills`. A
round closed afterwards SHALL be in no bill. `unbill` SHALL remove a bill and free its
rounds. How a bill is shared is the `bill` capability's.

#### Scenario: one bill, then another bar
- **WHEN** a round closed by its second person is served, a second round is closed, one bill is noted, noted again, the first round is paid on its own, a third round is closed and the bill is undone
- **THEN** the first round names who closed it and the table is charged at the end; the bill holds both rounds; the second bill is refused with `no-rounds` and the payment with `billed`; the third round is in no bill; and undoing leaves no bill and the first round free
- *Verifies:* `worker.test.ts: the bar charges at the end: one bill for the rounds nobody paid, and the next ones wait for another`

#### Scenario: two bars still unpaid
- **WHEN** three rounds are unpaid and a bill is noted for the first two and another for the third
- **THEN** each bill has its own rounds, prices and payer
- *Verifies:* `prices.test.ts: a bill takes only the rounds it is told, so two bars do not mix`, `prices.test.ts: without saying which, it takes every round still unpaid; one paid meanwhile is refused`

#### Scenario: a bill put right
- **WHEN** a bill gets another payer and the bar's prices, with a later round unpaid, and is then undone
- **THEN** it keeps its two rounds, and undoing it frees them and drops its prices
- *Verifies:* `prices.test.ts: a bill noted is corrected in place and undone whole`

#### Scenario: back to paying as they go
- **WHEN** a table charged at the end pays its first round with a second one open, and then pays the second
- **THEN** it is still charged at the end after the first payment and no longer after the second
- *Verifies:* `worker.test.ts: paying the round just served goes back to paying as they go; putting an old one right does not`

#### Scenario: paid and served at once
- **WHEN** one phone notes who paid a round and another says it goes to the final bill
- **THEN** the round stays paid and the table is not charged at the end
- *Verifies:* `worker.test.ts: a round somebody has just paid does not go to the final bill`

### Requirement: The bar's prices are noted for the orders somebody was looking at

`pay` and `bill` SHALL take `lines`: at most `LIMITS.lines`, each a name cut to
`LIMITS.line` characters, a whole number of units, an amount in whole cents from 0 to
`LIMITS.cents` or null, who had it, all of them at the table and with whole units, and
optionally the order it comes from, which SHALL be one of the rounds covered. Anything
else SHALL be refused with `lines`, and more than `LIMITS.allLines` at one table with
`too-many-lines`. The action SHALL carry a mark of the orders the page was showing
(`seen`), and SHALL be refused with `order-changed` if they are others by then. An
action that does not name `lines` SHALL leave the ones there are; `null` SHALL remove
them.

#### Scenario: an order comes in while the prices are typed
- **WHEN** somebody changes their drink before the prices arrive
- **THEN** they are refused and nothing is noted, and sent again for the new orders they count
- *Verifies:* `prices.test.ts: prices put to an order that has just changed are refused, and nothing is noted`

#### Scenario: odd lines
- **WHEN** lines arrive with no name, no units, a negative or fractional amount, nobody or a stranger having them, an order nobody made, or too many of them
- **THEN** each is refused and the table is unchanged
- *Verifies:* `prices.test.ts: only sane lines are taken`, `prices.test.ts: a table holds so many lines and no more`

#### Scenario: a full table, twice
- **WHEN** `LIMITS.lines` lines shared by `LIMITS.people` people are sent, twice with the same id
- **THEN** they fit in one request and count once
- *Verifies:* `prices.test.ts: a full table's prices fit in one request, and the same one sent twice counts once`, `prices.test.ts: a bill with prices sent twice is one bill`

### Requirement: The table chooses how its rounds are shared

A table SHALL start sharing each round in equal parts. Any seated person SHALL be able
to change it to sharing by drink, and back, with the `split` action; the choice SHALL
be the table's, sent to every page, and anything but true or false SHALL be refused
with `split`. What each way costs each person is the `bill` capability's.

#### Scenario: one person changes it for all
- **WHEN** a new table is read, somebody other than its opener chooses to share by drink, and then sends a word in place of the choice
- **THEN** the table shares in equal parts at first and by drink afterwards, and the word is refused with `split`
- *Verifies:* `worker.test.ts: a table starts sharing in equal parts, and anyone changes it for everybody`

### Requirement: A table can have a name

Any seated person SHALL be able to name the table with the `name` action: the name is
cleaned like a person's, cut to `LIMITS.tab` characters and sent to every page. An
empty name SHALL remove it, and a table without one SHALL be sent `null` and be
called "La mesa de" whoever opened it.

#### Scenario: named and unnamed
- **WHEN** a new table is read, somebody other than its opener names it «  Vermú  del 31 », and the opener sends a blank name
- **THEN** it has no name at first, then «Vermú del 31», then none again
- *Verifies:* `worker.test.ts: anyone names the table, and an empty name takes it back`

#### Scenario: what a table is called
- **WHEN** a table has the name «Vermú», and when it has none and Ana opened it
- **THEN** it is called «Vermú» and «La mesa de Ana», and the start page's record keeps the name
- *Verifies:* `tables.test.ts: a table is called by its name, or after whoever opened it`

### Requirement: Who is at the table can be read

The circles of the people at the table SHALL open the list of their names, those who left
at the end and marked. A circle SHALL have the first letter of the name, and a second one
when others who have sat at the table share the first, never the same for two people.

#### Scenario: two names with the same letter
- **WHEN** Ana, Alba and Caro are at one table, and Marta, María and Mateo at another
- **THEN** their circles say «An», «Al» and «C», and «Ma», «Mr» and «Mt»
- *Verifies:* `tables.test.ts: a circle has one letter, and a second one only to tell two people apart`

### Requirement: A payment between two people is noted once

Noting a payment SHALL store it only if the bill still proposes that payment: the same
payer, the same receiver and the same amount. Anything else SHALL change nothing, so
two people noting the same payment note it once. A stored payment SHALL be removable.

#### Scenario: both note it
- **WHEN** a debt of 2.50 € is noted as paid by one person and then by the other, and then a payment nobody owes is noted
- **THEN** the table holds one payment
- *Verifies:* `worker.test.ts: a payment noted by two people counts once, and one that nobody owes is not noted`

The page SHALL ask before noting a payment, with who pays whom and how much, and before
undoing one from the list; either answer SHALL come back to where the accounts were.
After noting one it SHALL say who paid whom and how much, with a way to undo it, or
say that the accounts had changed when it was not stored. The accounts SHALL keep in sight,
unfolded, the payments of whoever is looking.

#### Scenario: a payment is seen to be done
- **WHEN** somebody presses «Hecho» and «Todavía no», then «Hecho» and says yes, then «Deshacer», then «Hecho» and yes again
- **THEN** the first changes nothing; then the page says who paid and how much, the debt comes back, and the second time the payment stays listed at the top
- *Verifies:* `scripts/evening.py`

### Requirement: Only this site's page writes, and only sane values

A write SHALL be refused with 403 unless its `Origin` is the site's own and
`Sec-Fetch-Site`, when sent, is `same-origin`. A body over `BODY_LIMIT` SHALL be refused
with 413. An unknown action, drink, person or round, an amount that is not a whole
number of cents from 1 to `LIMITS.cents`, an empty name and a price for something
that is not a drink SHALL be refused and SHALL leave the table as it was.

#### Scenario: a write from elsewhere
- **WHEN** a write arrives with another site's origin, with `Sec-Fetch-Site: cross-site`, or with no origin
- **THEN** each gets 403 and no round is opened
- *Verifies:* `worker.test.ts: a write from another site, or one that names none, is refused`

#### Scenario: odd values
- **WHEN** actions arrive with a drink that does not exist, a blank free text, an unknown round or person, a negative, fractional or text amount, a price for `constructor`, a payment of a negative amount, an action called `constructor`, an empty name, and a body over `BODY_LIMIT`
- **THEN** each is refused, the last with 413, and the version has not moved
- *Verifies:* `worker.test.ts: odd values are refused and change nothing`

### Requirement: The start page lists this browser's tables

The page SHALL keep, in the browser only, the tables it has sat at, the latest first
and each once, and SHALL leave out one not seen for longer than the longest a table
is kept. Of the tables where this browser is even and no round is open it SHALL keep
only the latest `MOST` (`web/tables.js`); one with money or a round pending SHALL NOT be pushed out by
newer ones. For
each it SHALL keep whose table it is, its name if it has one, when it was first seen, how many people are
still there, this browser's balance, whether a round is open and whether one is to be paid or a pot to be shared out, which count as pending. The start page SHALL
show first the tables of today, the ones sat at in the last 12 hours and the ones with something pending, and the settled
ones of other days apart, with the day as "Hoy", "Ayer" or a date by the calendar, and SHALL ask
a few for their news once when it opens, the first ones and the ones not asked for
longest; a table that no longer exists SHALL
leave the list. A table SHALL be taken off the list on request, after asking and
saying what this browser owes, is owed or has open there, and SHALL go on for everybody else.
Every table SHALL offer a way back to the start page.

"Información", on the start page, SHALL say the page's version and who had the idea, and SHALL
link to the privacy policy.

#### Scenario: the version shown is the published one
- **WHEN** the information is opened
- **THEN** its version is the first of `release-notes.md`
- *Verifies:* `page.test.ts: the version in the information is the latest of the release notes`

#### Scenario: what is kept of a table
- **WHEN** a table of three with one gone, where this browser owes half of a 6.00 € round, is summed up, and again when it was already kept
- **THEN** it says whose it is, two people, a balance of minus 3.00 € and no round open, and the second time keeps the day it was first seen
- *Verifies:* `tables.test.ts: the start page says of a table whose it is, how many are there and what I owe`

#### Scenario: the order of the list
- **WHEN** a table already on the list is visited again, and another was last seen 91 days ago
- **THEN** the visited one goes first and appears once, the old one is gone, and one kept without a date stays
- *Verifies:* `tables.test.ts: the latest table goes first, once, and the ones long gone are left out`

#### Scenario: forty settled tables and one that is owed
- **WHEN** a table where this browser is owed 5.00 € is followed on the list by forty newer settled ones, and another table is visited
- **THEN** the owed one is still on the list, which holds fewer than 25
- *Verifies:* `tables.test.ts: a table with money or a round pending is not pushed off the list by newer ones`

#### Scenario: what comes first
- **WHEN** the list holds a table of today, and three of five days ago: one where this browser owes, one with a round open and one settled
- **THEN** the first three are shown at once, in that order, and the settled one apart
- *Verifies:* `tables.test.ts: the start page puts first what is of today or has something pending, and the settled ones apart`

#### Scenario: the day, half an hour past midnight
- **WHEN** a table was first seen now, an hour ago, and three days ago
- **THEN** it says "Hoy", "Ayer" and the date
- *Verifies:* `tables.test.ts: the day of a table goes by the calendar: past midnight it was yesterday`

### Requirement: The page takes nothing from elsewhere

The page's Content-Security-Policy SHALL start from `default-src 'none'` and allow
scripts, styles and requests from the site itself only, plus the site's own address
as a socket (`wss:`), with no inline or remote source, and SHALL forbid framing. The
script that reads a ticket has a policy of its own ([`ticket`](../ticket/spec.md)). Every file the page, the manifest and the service
worker name SHALL be among the files served.

#### Scenario: the policy
- **WHEN** the page's headers are read
- **THEN** scripts and styles are `'self'`, requests are `'self'` and the site's own `wss:` address, the default is `'none'`, framing is refused, and no rule names an `http` or `https` origin, a wildcard or an unsafe source
- *Verifies:* `page.test.ts: the page's policy takes scripts, styles and requests from this site only`

#### Scenario: nothing missing
- **WHEN** the page's links, the manifest's icons and the service worker's images are looked up in `web/`
- **THEN** each exists, the service worker included
- *Verifies:* `page.test.ts: every file the page, the manifest and the service worker name is served`

### Requirement: The page names its Android app

The site SHALL serve `/.well-known/assetlinks.json` naming the Android app
`com.jorgelillo.penultima` and the certificates its builds are signed with, so that the
phone's browser shows the page to that app without an address bar, hands it the page's
notifications, and Android opens a table's link in it. Each fingerprint SHALL be a whole
SHA-256 as Play Console prints it.

#### Scenario: the statement
- **WHEN** the file is read
- **THEN** it holds one statement, for that package, with the relation that lets it handle the site's addresses, and every fingerprint in it is 32 bytes in upper-case hex with colons
- *Verifies:* `page.test.ts: the page names its Android app, with whole certificate fingerprints`

#### Scenario: a New Year's Eve
- **WHEN** a table opened before midnight, where this browser is even, is looked for after it, with a round still to be paid or with none
- **THEN** it is shown at once, not folded with the settled ones
- *Verifies:* `tables.test.ts: past midnight the table of the evening is still at hand, with a round to pay or without`

### Requirement: Asking for news is cheap

A read SHALL take the version the page already has and SHALL answer 204 with no body
when the table is still at that version. A page without a socket (the `live`
capability) SHALL ask only while it is on
screen, most often while a round is open, less often the longer nothing changes, and
SHALL stop after some hours with no change (`pace` in `web/sync.js`).

#### Scenario: nothing new
- **WHEN** a page reads with the current version
- **THEN** it gets 204 and an empty body
- *Verifies:* `worker.test.ts: a page that is up to date gets an empty answer`

#### Scenario: how often the page asks
- **WHEN** a round is open, when none is, when nothing has changed for a while, and when nothing has for hours
- **THEN** the wait is shortest with a round open, never shorter the longer the table has been quiet, and in the end there is none: the page stops asking
- *Verifies:* `sync.test.ts: the page asks often only while something is going on, and in the end stops`

### Requirement: How it works can be read, and nobody is made to

"Cómo funciona" SHALL be one sheet with the steps of a round, the ways of sharing with a worked
example, and the usual questions folded. It SHALL be offered on the start page, on a table while
it has no round, and in the accounts, where it opens at the sums and SHALL go back to them. It
SHALL NOT open by itself, and nothing about it SHALL be kept on the server.

#### Scenario: the example is true
- **WHEN** the example of the sheet, two rounds of 12 € with three people, is worked out as any table is
- **THEN** each figure it says is what `accounts`, `shares` and `settle` give, and its four debts come to one payment
- *Verifies:* `help.test.ts: the worked example says what the accounts work out`

#### Scenario: short, and true about how long a table lasts
- **WHEN** the sheet is read
- **THEN** what is in sight has fewer than 240 words, and the days it says a table is kept are those of `KEPT_DAYS`
- *Verifies:* `help.test.ts: the help says how long a table is kept, and is read in under a minute`

### Requirement: Tables expire, and a day has room for only so many

Every stored change SHALL set when the table expires: `KEPT_DAYS.even` days later
when nobody owes anything, `KEPT_DAYS.pending` days later when a round has neither
payer nor bill or somebody's balance is not zero (`unsettled`). A table past that
time SHALL answer 404 to a read, to a write and to a socket, whether or not it has
been deleted yet; deleting it is the `daily` capability's. A new table SHALL be stored only if fewer than `TABS_PER_DAY`
were created in the last 24 hours, counted for everybody together and in the same
statement as the insert; otherwise the answer SHALL be 429 `too-many-tables`.

#### Scenario: an old table, settled or not
- **WHEN** a new table is left one day short of `KEPT_DAYS.even`; then has a round closed with nobody paying, and later paid by one person for another, each time left one day short of `KEPT_DAYS.pending`; and then the debt is noted as paid and it is left a day over `KEPT_DAYS.even`
- **THEN** it answers 200 the first three times and 404 the last, and a write to it is refused with `table`
- *Verifies:* `worker.test.ts: a table goes two weeks after its last change, or three months if somebody still owes`

#### Scenario: a full day
- **WHEN** `TABS_PER_DAY` tables exist from the last 24 hours and one more is opened
- **THEN** it gets 429
- *Verifies:* `worker.test.ts: a day has room for so many new tables and no more`
