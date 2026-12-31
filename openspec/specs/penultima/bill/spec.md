# Capability: bill

What a table's rounds cost each person, who owes whom, and the list to read at the bar,
all worked out from the rounds, the bills and the payments every time and never
stored. A round is shared in equal parts unless the table chooses to share by drink;
a bill for several rounds, by how many of them each one drank in. With the bar's prices
noted, each person pays exactly what they had.

- **Source:** `packages/penultima/web/money.js`, `packages/penultima/web/drinks.js`,
  `packages/penultima/web/euros.js`
- **Verified by:** `packages/penultima/tests/drinks.test.ts`,
  `packages/penultima/tests/money.test.ts` (Vitest; its tables share
  by drink unless a test says otherwise). How the page
  shows the bill, and reading an amount as typed (`parseEuros`), are not covered by the
  tests. The bar's prices: `packages/penultima/tests/prices.test.ts`, and on the page
  `scripts/evening.py`.

---

### Requirement: A round is shared in equal parts, or by what each one drank

Amounts SHALL be whole cents. A round's total SHALL be the amount typed for it, or the
sum of its drinks' approximate prices when none was typed, which the bill SHALL mark as
estimated. The total SHALL be shared among those who ordered a drink in that round: in
equal parts, unless the table has chosen to share by drink, and then in proportion to
those prices. The choice SHALL hold for every round of the table. The cents left over
SHALL go one each to the largest remainders, the first in the list on a tie, so the
parts always add up to the total. Whoever sat the round out SHALL pay nothing of it.
The bill SHALL say of a round whether one of its drinks costs twice another or more,
so the page can offer to share by drink.

#### Scenario: equal parts
- **WHEN** a refresco, a doble and a pass make a round of 8.00 € at a table that has not chosen otherwise, and then the same round with no amount typed
- **THEN** the two who drank owe 4.00 € each, then 3.00 € each of the estimated 6.00 €, and the one who passed nothing; that round is not uneven, and one of a cubata and a refresco is
- *Verifies:* `money.test.ts: unless the table says otherwise, whoever drinks pays the same and whoever passes nothing`

#### Scenario: cents that do not divide
- **WHEN** 10.00 € is split by weights 800, 800 and 250, or 0.01 € among three equal weights
- **THEN** the parts are 433, 432 and 135 cents, or 1, 0 and 0
- *Verifies:* `money.test.ts: the parts always add up to the bill, the spare cents to the largest remainders`

#### Scenario: three cañas for 10.00 €
- **WHEN** one of the three paid
- **THEN** the other two owe 3.33 € each and the payer is owed 6.66 €
- *Verifies:* `money.test.ts: equal drinks, a cent left over`

#### Scenario: unequal drinks and a pass, by drink
- **WHEN** the table shares by drink and a round of two cubatas, a refresco and a caña costs 23.50 €, and a fifth person passed
- **THEN** each cubata is 8.95 €, the refresco and the caña 2.80 € each, and the fifth owes nothing
- *Verifies:* `money.test.ts: soft drinks pay less than spirits, and whoever sits it out pays nothing`

### Requirement: Prices are weights, not the bill

The table SHALL be able to change a drink's approximate price. At a table that shares
by drink, a changed price SHALL change how a typed total is shared and SHALL NOT
change that total.

#### Scenario: a cubata nine times a refresco
- **WHEN** a table that shares by drink splits a 10.00 € round of a cubata and a refresco with prices 9.00 € and 1.00 €
- **THEN** the refresco owes 1.00 €
- *Verifies:* `money.test.ts: a price changed by the table weighs the split again, not the bill`

### Requirement: With the bar's prices each one pays exactly what they had

A round or a bill MAY carry lines: what was charged, how many, for how much in all, and
who had it with how many units each. Each line SHALL be split by those units, the cents
left over as in any other split, and a person's part SHALL be the sum of theirs. Lines
SHALL win over the way the table shares. The total SHALL be the one typed or, without
one, what the lines add up to, and the parts SHALL always add up to it. A round or a bill
without lines SHALL be worked out as if they did not exist.

#### Scenario: two cubatas at 12.00 € and two cañas at 1.80 €
- **WHEN** the round is noted with those prices, at a table that shares by drink and at one that shares in equal parts
- **THEN** the parts are 12.00 €, 12.00 €, 1.80 € and 1.80 €, and the round is not estimated
- *Verifies:* `prices.test.ts: two cubatas at 12 € and two cañas at 1.80 € are paid exactly, however the table shares`

#### Scenario: something nobody ordered
- **WHEN** a 10.00 € plate is shared by three and four buckets for 28.00 € by two people, one of them with three times as much
- **THEN** each part has its share of both, and they add up to the total
- *Verifies:* `prices.test.ts: something nobody ordered is shared by whoever had it, by how much each one had`

#### Scenario: a round on the house
- **WHEN** every price is zero, and then a 4.00 € total is typed and shared out
- **THEN** nobody owes anything, and then each one pays the same
- *Verifies:* `prices.test.ts: a round on the house costs nothing, and a total over free lines is shared by all`

#### Scenario: any evening
- **WHEN** 300 random evenings mix lines with and without a price, totals, tapas, a pot, orders changed afterwards and rounds taken back
- **THEN** the parts add up to each total, the balances to zero, and the payments leave everybody even
- *Verifies:* `prices.test.ts: whatever the lines and the total, the parts add up and the payments leave all even`

#### Scenario: a table from before
- **WHEN** a table stored with no lines is read
- **THEN** its rounds and its balances are the same as before, and prices can be put to its rounds
- *Verifies:* `prices.test.ts: a table stored before there were prices gives the same accounts, and can have them`

#### Scenario: from the pot
- **WHEN** the pot pays a round and a bill that have lines and no total
- **THEN** what is left takes off what the lines add up to, and is estimated when one has no price
- *Verifies:* `prices.test.ts: the pot pays what the prices add up to`

### Requirement: A price nobody remembers is a guess, and is said to be

A line MAY have no price. With a total typed, those lines SHALL share what the others
leave of it, by their approximate prices; with none, each SHALL count at its approximate
price and the total SHALL be estimated. The page SHALL mark as a guess each of those
lines and the part of each person who had one.

#### Scenario: some prices and the total
- **WHEN** a cubata is known to cost 12.00 € of 23.00 €, and a vermú and two cañas have no price
- **THEN** the cubata pays 12.00 €, the 11.00 € left go 4.12 €, 3.44 € and 3.44 €, and those three parts are guesses
- *Verifies:* `prices.test.ts: with some prices and the total, what is left goes to the lines without one, as a guess`

#### Scenario: some prices and no total
- **WHEN** two cubatas are known to cost 12.00 € each and two cañas have no price
- **THEN** each caña counts 2.50 €, as a guess, and the round is estimated
- *Verifies:* `prices.test.ts: with some prices and no total, the others count at their approximate price, as a guess`

### Requirement: A price nobody would charge is pointed out

When what one of a drink costs is outside `USUAL` (`web/drinks.js`), typed or read from a
ticket, the page SHALL say so beside it and SHALL take it all the same. The limits SHALL be
wide enough for any bar. What was free, what is not on the menu
and a line with fewer units than were drunk of it, as a bucket or a bottle, SHALL NOT be judged.

#### Scenario: 28.00 € for a soft drink
- **WHEN** a refresco costs 28.00 €, a cubata 0.25 €, and usual prices of cheap and dear bars are typed
- **THEN** the first two are asked about and the others are not
- *Verifies:* `drinks.test.ts: a price nobody charges for a drink is told, and no usual one is`, `drinks.test.ts: what was free, has no price or is no drink of the menu is never odd`, `drinks.test.ts: a bucket or a bottle between several is not judged as one drink, and one for each is`, `scripts/evening.py`

### Requirement: A difference with the total is shared out only when somebody says so

When the lines do not add up to the total typed, or already pass it with prices missing,
noting them SHALL be refused with `lines-total` unless the action says to spread the
difference. It SHALL then be shared in proportion to what each person had. The page SHALL
say how much is missing or left over.

#### Scenario: a tip
- **WHEN** 27.60 € of lines are noted with a total of 30.36 €, and again asking to spread it
- **THEN** the first is refused and notes nothing, and the second adds a tenth to each part
- *Verifies:* `prices.test.ts: a total the prices do not add up to is shared in proportion, and only if somebody says so`

### Requirement: Prices belong to their round and only fill in the next

The page SHALL start the lines from what was ordered in the rounds covered, one per drink
as in the list for the bar, each with the latest price the table noted for that same
drink. The price of a line that was shared, whose units are not those who had it, as a
bucket, SHALL NOT be offered for each drink, and neither SHALL that of something free. It SHALL show that they are the ones of before and SHALL clear them in one tap.
Noting prices SHALL NOT change any other round, and neither SHALL changing the
approximate ones.

#### Scenario: two bars
- **WHEN** a second round starts from the first one's prices, is noted with others, and the approximate price of a cubata changes
- **THEN** each round keeps its own parts
- *Verifies:* `prices.test.ts: two bars with different prices do not touch each other, and the first only fills in the second`

#### Scenario: a bill of two rounds
- **WHEN** the same drinks were ordered in both, one with other capitals
- **THEN** there is one line for each drink, with how many each person had
- *Verifies:* `prices.test.ts: the lines start as the list for the bar, one of each drink in all the rounds of a bill`

#### Scenario: a bucket, then the same beers
- **WHEN** three tercios are noted at 3.50 € each, then as one bucket for 9.00 €, and are ordered again
- **THEN** each one starts at 3.50 €
- *Verifies:* `prices.test.ts: the price of a bucket is not offered as the price of each drink`

#### Scenario: on the house, then paid
- **WHEN** a caña is noted at 1.80 €, then at nothing, and is ordered again
- **THEN** it starts at 1.80 €
- *Verifies:* `prices.test.ts: what was free once is not offered as free the next time`

### Requirement: Prices follow an order that changes, and it is seen

When an order of a round with lines changes, one unit SHALL go from the line it was in to
the line of what it is now, at that line's price, or to a new one with no price; a line
that is shared SHALL keep its price and change only who shares it. A round taken back
SHALL leave the lines of its bill the same way. A total typed SHALL stay. The round or the
bill SHALL be marked (`moved`), the accounts SHALL say so, and noting its prices again
SHALL take the mark away. What a pot already shared out paid can no longer change, and
SHALL NOT be asked about. A bill with no total whose lines have all gone this way SHALL be
estimated by its orders, and the accounts SHALL ask for what it cost.

#### Scenario: it was a caña
- **WHEN** one of two cubatas is corrected to a caña, and a caña to a vermú nobody had a price for
- **THEN** the first pays the price of a caña, the second an estimated vermú, and the round is marked
- *Verifies:* `prices.test.ts: moves to the line of what it is now, at its price, and is marked to be looked at`, `prices.test.ts: the same order again changes nothing, and looking at the prices takes the mark away`

#### Scenario: with the total typed, a shared line, or a bill
- **WHEN** an order changes in a round with a typed total, in a bucket shared by three, and in a bill of two rounds one of which is then taken back
- **THEN** the total stays; the bucket keeps its price; and the bill loses only what was in that round
- *Verifies:* `prices.test.ts: the total typed stays what the bar charged`, `prices.test.ts: a line that is shared keeps its price: only who shares it changes`, `prices.test.ts: in a bill of several rounds, and a round of it taken back`

#### Scenario: a bill left with no price
- **WHEN** the only drink of a bill with no total typed is changed to a pass and then to a doble
- **THEN** it is worth nothing and then an estimated 3.50 €, and is to be looked at until it has an amount
- *Verifies:* `prices.test.ts: a bill left with no price by its orders is worth a guess, and somebody is told, until it has an amount`

#### Scenario: the pot is shared out
- **WHEN** orders change in a round and a bill the pot paid and in a round somebody paid, and the pot is shared out
- **THEN** only the last one is still to be looked at
- *Verifies:* `prices.test.ts: what changed is to be looked at until the pot that paid it is shared out`

### Requirement: Nothing changes in silence under whoever is typing

The lines being typed SHALL be matched to the orders they were made from, and SHALL be sent
with the mark of those. When an order changes, the page SHALL bring them up to date and say
so: at once in the prices and in who pays, on coming back from the sheet of one line, and
when the answer arrives if they were on their way. What is being typed SHALL stay in the
field of the same drink. A round served while a bill is open SHALL be left out of it, and
one paid or taken back meanwhile SHALL leave it, both said on the page. An amount over
`LIMITS.cents` SHALL be refused beside its field.

#### Scenario: orders that move
- **WHEN** an order changes while a price is being typed, while something is being added and while the payment is on its way
- **THEN** each time it is said, the lines are those of the new orders, and the parts noted at the end are theirs
- *Verifies:* `scripts/evening.py`

#### Scenario: another round
- **WHEN** a third round is served while the bill of two has its total typed
- **THEN** the page says so, shows it unmarked, and the bill noted has the first two
- *Verifies:* `scripts/evening.py`

#### Scenario: too much
- **WHEN** 2,500 € are typed as a total, or a price that comes to more than 2,000 € for all its units
- **THEN** the field says how much it takes at most
- *Verifies:* `scripts/evening.py`, `prices.test.ts: an amount the table would not take is told from one that is not an amount`

### Requirement: Only closed rounds that are paid or billed move money

A round that is open, void or has neither a payer nor a bill SHALL change no balance,
and neither SHALL a paid round in which nobody drank.

#### Scenario: rounds that do not count
- **WHEN** a table has an open round, a void one, a closed one with no payer, or a paid one where the only answer was a pass
- **THEN** every balance is zero
- *Verifies:* `money.test.ts: open, void and unpaid rounds move no money`

### Requirement: One bill is shared over its rounds

A round SHALL be owing when it is closed, somebody drank in it, and it has neither a
payer nor a bill. A bill's amount SHALL be shared among those who drank in any of its
closed rounds: by how many of those rounds each one drank in or, when the table shares
by drink, by the approximate price of everything each one drank in them, the cents
left over going to the largest remainders. Its payer SHALL be credited the whole
amount. A bill in whose rounds nobody drank SHALL change no balance.

#### Scenario: two rounds on one bill, a third paid apart
- **WHEN** a 50.00 € bill covers two rounds in which two people drank twice and a third once, and a third round was paid by that third person
- **THEN** the first two rounds are owing until they are in the bill; the bill costs 20.00 €, 20.00 € and 10.00 €, next to the third round's own shares; and by drink it is split 10.64 €, 34.04 € and 5.32 €, the balances still adding up to zero
- *Verifies:* `money.test.ts: one bill at the end is shared by how many rounds each one drank in`

#### Scenario: a bill for nothing
- **WHEN** a bill's only round holds one pass
- **THEN** every balance is zero
- *Verifies:* `money.test.ts: a bill whose rounds end with nobody drinking moves no money`

### Requirement: A pot pays without anybody owing until it is shared out

A table SHALL have at most one pot: money several people put in, the same amount each at
a time, kept by whoever noted the first. A round or a bill paid from it SHALL change no
balance while the pot is open. Sharing it out SHALL credit each person what they put in,
charge each what they drank from it, and leave its keeper owing what is left, or owed
what they had to add; after that nothing SHALL go in or come out of it, and the rounds it
paid SHALL keep their orders and SHALL NOT be taken back. A table with an
open pot SHALL count as pending.

#### Scenario: an evening from the pot
- **WHEN** three people put in 20.00 € each and it pays a 9.00 € round
- **THEN** 51.00 € are left and nobody owes anything
- *Verifies:* `pot.test.ts: while it is open it pays without anybody owing anything`

#### Scenario: sharing out what is left
- **WHEN** it is shared out after another round only two of them drank
- **THEN** its keeper gives each of the others what they put in less what they drank
- *Verifies:* `pot.test.ts: shared out, whoever keeps it gives back what is left`, `pot.test.ts: whoever drank without putting anything in owes it at the end`

#### Scenario: it falls short
- **WHEN** it pays more than was put in
- **THEN** its keeper is owed what they added once it is shared out
- *Verifies:* `pot.test.ts: when it falls short, whoever keeps it is owed what they added`

#### Scenario: the same money noted by two phones
- **WHEN** a second phone notes money without knowing what the first has noted
- **THEN** it is refused with `pot-changed` and the pot stays as it was
- *Verifies:* `pot.test.ts: two phones noting the same money note it once, and more can be put in later`

#### Scenario: a mistake, and a pot already shared
- **WHEN** money is taken back from an open pot, or from one shared out
- **THEN** the first is taken off, and with the last of it the pot; the second is refused with `pot-closed`
- *Verifies:* `pot.test.ts: money noted by mistake is taken back, and with the last of it the pot`, `pot.test.ts: once shared out, nothing more goes in or comes out`

#### Scenario: any evening
- **WHEN** 300 random evenings mix rounds from the pot and from people's pockets
- **THEN** the balances always add up to zero, and once it is shared out each one has paid what they drank
- *Verifies:* `pot.test.ts: whatever happens, nobody's money is lost or made up`

#### Scenario: a round it paid, once shared out
- **WHEN** somebody takes back a round the pot paid, by itself or in a bill, or changes an order in it
- **THEN** it is refused with `pot-closed`; a round in a bill somebody else paid can still be taken back
- *Verifies:* `pot.test.ts: a round in a bill the pot paid stays as it was once shared out, and one in another bill does not`

### Requirement: The payments leave everybody even

Each person's balance SHALL be what they paid at the bar, round by round or as a bill,
less what they drank, plus
the payments they made to others and less those they received; the balances SHALL
always add up to zero. The bill SHALL propose payments from whoever owes most to
whoever is owed most until nobody owes anything, at most one fewer than people. A payment
made SHALL only take its own line away: who the others pay, and how much, stays as it was
until a round, a bill or a price changes.

#### Scenario: a whole afternoon
- **WHEN** four rounds were paid by three people, one of them with no amount typed, and one person has already paid their part back
- **THEN** the round with no amount is estimated at 11.00 €, and three payments to the one creditor settle the table
- *Verifies:* `money.test.ts: a whole afternoon: a round without its bill, somebody who left, one creditor`

#### Scenario: the smallest debt is paid first
- **WHEN** a table owes two people and the payments are made one by one, the smallest first
- **THEN** each one takes only its own line away, and undoing the last one brings only that line back
- *Verifies:* `money.test.ts: a payment made takes its own line away and leaves the others as they were`

#### Scenario: any table
- **WHEN** 300 random tables of five people are worked out, some of their rounds on one bill and some sharing by drink
- **THEN** in each the balances add up to zero, the payments proposed are fewer than five, and making them leaves every balance at zero
- *Verifies:* `money.test.ts: over many random tables the balances add up to zero and the payments leave all even`

### Requirement: The detail lists every payment

The accounts SHALL show first the payments of whoever is looking. The rest SHALL come
folded, one line per question: who pays whom, what is already paid, how each one stands,
what was put in the pot and the rounds. When other people have payments too, who pays
whom SHALL list all of them together by who receives, with what that person is to get in
all. How each one stands SHALL list first who is owed, then who owes, the largest amounts
first, then who is even.

#### Scenario: owed by one, with another payment at the table
- **WHEN** one person owes two others and one of those two opens who pays whom
- **THEN** it lists both payments, each under who receives it, their own as «Cobras tú»
- *Verifies:* `scripts/evening.py`

### Requirement: The list for the bar is grouped

The list of a round SHALL count each drink once with how many were asked, in the order
of the menu and named in the singular or the plural, then the free-text orders, grouped
by what was written whatever its case. A drink ordered by a name SHALL be listed by
that name, in its drink's place on the menu, and SHALL cost what its drink costs. A pass SHALL NOT appear. A line SHALL say that
it is late when any of its orders is.

#### Scenario: a round of five
- **WHEN** the orders are a vermú, two cañas, a pass and a late «Tinto de verano»
- **THEN** the list is 2 Cañas, 1 Vermú, 1 Tinto de verano, the last marked late
- *Verifies:* `money.test.ts: the list groups the drinks and keeps the others by what was written`

#### Scenario: soft drinks and spirits by name
- **WHEN** the orders are two refrescos as «Coca-Cola» and «coca-cola», a plain refresco and a cubata as «Gin-tonic»
- **THEN** the list is 2 Coca-Cola, 1 Refresco, 1 Gin-tonic, the round is estimated at three refrescos and a cubata, and the cubata's usual is «Gin-tonic»
- *Verifies:* `money.test.ts: soft drinks and spirits are listed by their name, and cost what their kind costs`

### Requirement: "The same" is the latest real drink

A person's usual SHALL be the drink of their latest order that was not a pass, in any
round that is not void, however many rounds ago; a person who never ordered has none.

#### Scenario: two rounds sat out
- **WHEN** a person ordered a vermú, then passed, then did not answer
- **THEN** their usual is the vermú, and somebody who never ordered has none
- *Verifies:* `money.test.ts: the usual is the latest real drink, however many rounds were sat out`
