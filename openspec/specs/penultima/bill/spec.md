# Capability: bill

What a table's rounds cost each person, who owes whom, and the list to read at the bar,
all worked out from the rounds, the bills and the payments every time and never
stored. A round is shared in equal parts unless the table chooses to share by drink;
a bill for several rounds, by how many of them each one drank in.

- **Source:** `packages/penultima/web/money.js`, `packages/penultima/web/drinks.js`,
  `packages/penultima/web/euros.js`
- **Verified by:** `packages/penultima/tests/money.test.ts` (Vitest; its tables share
  by drink unless a test says otherwise). How the page
  shows the bill, and reading an amount as typed (`parseEuros`), are not covered by the
  tests.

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
