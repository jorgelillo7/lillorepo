# Capability: costs

The art and the 3D rooms of a story are made with paid APIs: Gemini for the
pictures, World Labs for the worlds. This capability is the account of that
money: every paid call logged in one ledger, priced from one table, summed
by story and chapter, and checked against what Google counted and billed.

- **Source:** `packages/interactive_fiction/scripts/ledger.ts` (the row, the
  price table, the file), `packages/interactive_fiction/prices.json`,
  `packages/interactive_fiction/scripts/costs.ts` (`npm run costs`),
  `costs-import.ts` (the history), `costs-reconcile.ts` (the meter and the
  bill), `packages/interactive_fiction/tools/worlds/own/ledger.py` (the same
  row from Python); the tools that pay: `scripts/art.ts`,
  `tools/worlds/view.ts`, `tools/worlds/generate.ts`,
  `tools/worlds/own/paint.py`
- **Verified by:** `packages/interactive_fiction/tests/costs.test.ts`
- **Procedure:** `packages/interactive_fiction/OPERATIONS.md`, "Costs"

---

### Requirement: Every paid call is a row in one ledger

Spend logged in a file per tool, in two formats, could not be added up, and
two tools logged nothing. Every tool of the package that calls a paid API
SHALL append one JSON line per charged answer to `costs/ledger.jsonl` in the
worlds folder — never in git — holding the time, the story, chapter and
scene, the tool, provider and model, the input and output counts, the unit
prices used, the cost in US$, how the cost is known, the API's request id
when it gives one and, for Gemini, the Google Cloud project the key bills
to. A tool SHALL find the ledger before it calls, and stop when there is
none.

#### Scenario: a Gemini call
- **WHEN** Gemini answers a paid call
- **THEN** the row carries the answer's token counts, image and text apart, and their cost at the table's prices, a picture or not
- *Verifies:* `costs.test.ts: a Gemini call is priced from the token counts of its answer and the price table`,
  `costs.test.ts: an answer that was charged for no picture is still a row`

#### Scenario: a World Labs world
- **WHEN** World Labs finishes a world
- **THEN** the row carries the credits its operation reports and their cost
- *Verifies:* `costs.test.ts: a World Labs world is priced from the credits its operation reports`

#### Scenario: the chapter a call is for
- **WHEN** a tool knows the scene and not the chapter
- **THEN** the chapter is the one whose scene file has the scene, by id or by picture
- *Verifies:* `costs.test.ts: the chapter of a scene is the one whose scene file has it, by id or by picture`

#### Scenario: one file, whatever the tool
- **WHEN** a TypeScript tool and the Python room builder log the same call
- **THEN** the rows are equal, appended one line each to the same file
- *Verifies:* `costs.test.ts: rows are appended one JSON line each under costs/ in the worlds folder, and read back`,
  `costs.test.ts: the room builder's Python writes the same row as the TypeScript tools`

#### Scenario: nowhere to log
- **WHEN** there is no worlds folder
- **THEN** the tool stops before it pays
- *Verifies:* `costs.test.ts: without a worlds folder a tool is stopped before it pays`

#### Scenario: a new paid tool
- **WHEN** a file of the package calls a paid API
- **THEN** it writes to the ledger, or the suite fails
- *Verifies:* `costs.test.ts: every file that calls a paid API writes to the ledger`

### Requirement: The package pays with its own key

A key shared with other repositories made a bill nobody could split. The
Gemini tools SHALL pay with the package's own key, read from the macOS
Keychain and billed to the package's own Google Cloud project;
`GEMINI_API_KEY` SHALL be used in its place only together with
`GEMINI_PROJECT`, the project it bills to. No tool SHALL print or write a
key.

#### Scenario: the package's key
- **WHEN** a tool pays and no key is set in the shell
- **THEN** it uses the Keychain's, and its rows carry the package's project
- *Verifies:* `costs.test.ts: the key is the package's own from the Keychain, billed to its own project`

#### Scenario: another key
- **WHEN** `GEMINI_API_KEY` is set
- **THEN** it is used when `GEMINI_PROJECT` names its project, and refused when not
- *Verifies:* `costs.test.ts: GEMINI_API_KEY is used instead when it names its project, and refused when it does not`

#### Scenario: no key, and no key in sight
- **WHEN** there is no key, or a tool fails
- **THEN** the tool stops, and nothing it prints carries a key
- *Verifies:* `costs.test.ts: with no key anywhere the tool stops, and no error carries a key`,
  `costs.test.ts: no paid tool reads the key by itself or prints it`

### Requirement: Prices come from one table

A cost worked out from a guessed figure cannot be reconciled. The unit
prices SHALL come from `prices.json`, which names for each model its prices,
the page they were read from and the day; a call with a model the table
does not price SHALL be refused.

#### Scenario: an unpriced model
- **WHEN** a tool is asked to use a model with no entry
- **THEN** it is refused, naming the table
- *Verifies:* `costs.test.ts: a model with no price in the table is refused`

#### Scenario: where a price is from
- **WHEN** the table is read
- **THEN** every entry names its source and the day it was checked
- *Verifies:* `costs.test.ts: every price in the table names its source and the day it was read`

### Requirement: The cost of each story and chapter can be read

`npm run costs` SHALL print the ledger's totals by story, chapter and
provider, narrowed by `--story`, `--chapter` and `--month`, with what was
measured, what was taken from Google's meter and what was estimated in
separate columns.

#### Scenario: the totals
- **WHEN** the ledger holds measured, metered and estimated rows
- **THEN** each chapter's line shows the three apart, and their sum
- *Verifies:* `costs.test.ts: totals are by story, chapter and provider, with estimated rows apart from measured ones`

#### Scenario: narrowing
- **WHEN** a story, a chapter or a month is given
- **THEN** only its rows are summed
- *Verifies:* `costs.test.ts: --story, --chapter and --month narrow the rows`

### Requirement: The spend from before the ledger is in it, marked for what it is

The earlier ledgers SHALL be imported once into the common file, and never
twice. A row SHALL say how its cost is known: `measured` from the counts of
its own call, `metered` from Google's meter for its day when the call was
logged without counts, `estimated` when nothing logged the call.

#### Scenario: a room's own ledger
- **WHEN** a room built by `tools/worlds/own` kept its calls with their token counts
- **THEN** they become measured rows of the room's chapter, priced from those counts
- *Verifies:* `costs.test.ts: a room's own ledger becomes measured rows of its chapter, priced from its token counts`

#### Scenario: calls logged without counts
- **WHEN** chapter 3's pictures were logged with their time and no token counts
- **THEN** each takes an even share of what the meter counted that day beyond the measured calls, or the picture's price when the meter has no such day
- *Verifies:* `costs.test.ts: chapter 3's pictures share what the meter counted that day beyond the calls with their own counts`,
  `costs.test.ts: without the meter's day, chapter 3's pictures are estimated at the picture's price`

#### Scenario: calls nothing logged
- **WHEN** the Gemini calls and the World Labs worlds of chapters 1–2 were never logged
- **THEN** they are estimated rows: the Gemini ones with the meter's tokens for their day, the worlds at the price of each world kept plus the ones thrown away
- *Verifies:* `costs.test.ts: the Gemini calls nothing logged are estimated rows carrying the meter's tokens for their day`,
  `costs.test.ts: the World Labs worlds are estimated rows, one per world kept, plus chapter 1's discarded ones`

#### Scenario: importing again
- **WHEN** the import is run a second time
- **THEN** it adds nothing
- *Verifies:* `costs.test.ts: importing twice adds nothing`

### Requirement: The ledger is reconciled against what Google counted

The owner asked for the ledger to be checked against the real bill.
`npm run costs -- --reconcile` SHALL compare the ledger's Gemini rows with
Google's usage meter per model and UTC day — the calls, the image tokens to
the token, and the cost within 1 % or US$0.01 — and exit 1 when they
disagree. It SHALL read only. Each row SHALL be checked against the project
its key bills to: the package's own, or, for the history, the borrowed key's.
That one was shared with other repositories: usage on a day the ledger has
no row for that model SHALL be listed as other users of the key and SHALL
NOT fail the check.

#### Scenario: two projects
- **WHEN** the ledger holds rows from before the package had its own key and rows made with it
- **THEN** each is reconciled against its own project
- *Verifies:* `costs.test.ts: a row carries its project, and each project's rows are reconciled against that project`

#### Scenario: a day that agrees
- **WHEN** the ledger's calls, image tokens and cost for a model and day are the meter's
- **THEN** the day agrees
- *Verifies:* `costs.test.ts: a day whose calls, image tokens and cost are the meter's agrees`

#### Scenario: a call that was not logged
- **WHEN** the meter has more image tokens for a day than the ledger
- **THEN** the check fails, naming the day and the model
- *Verifies:* `costs.test.ts: a call the ledger does not hold fails the day`

#### Scenario: a row Google never saw
- **WHEN** the ledger holds more calls than the meter has requests, or the meter has none
- **THEN** the check fails
- *Verifies:* `costs.test.ts: a call the meter does not have fails the day`

#### Scenario: the right pictures at the wrong cost
- **WHEN** the image tokens agree and the cost does not
- **THEN** the check fails
- *Verifies:* `costs.test.ts: the same pictures at another cost fail the day`

#### Scenario: other users of the key
- **WHEN** the meter has usage on days and models the ledger has nothing for
- **THEN** it is listed with its requests and cost, and the check still passes
- *Verifies:* `costs.test.ts: usage on days and models the ledger has nothing for is other users of the key, not a failure`

#### Scenario: reading the meter
- **WHEN** Cloud Monitoring returns the requests, input tokens and output tokens of the project
- **THEN** they become one line per model and UTC day, the input counted once
- *Verifies:* `costs.test.ts: the meter's time series become one line per model and UTC day`

### Requirement: The ledger is reconciled against the bill when the bill can be read

Where the billing account exports to BigQuery, `--reconcile` SHALL also
compare, per project, model and month the ledger has rows for, the ledger's
cost plus what the meter counted for other users with the cost billed for
that model under the Gemini API, before credits and in US$, and fail beyond
2 % or US$0.05. What is billed for a model or a month the ledger has
nothing for SHALL NOT fail it. Where there is no
export it SHALL say that the ledger is not reconciled against the bill and
where the steps to enable one are, and SHALL NOT enable anything.

#### Scenario: a month that agrees
- **WHEN** the bill for a model and month is what the ledger holds, within the tolerance
- **THEN** the month agrees
- *Verifies:* `costs.test.ts: a month billed what the ledger holds agrees, within the tolerance`

#### Scenario: billed more than is accounted for
- **WHEN** the bill is beyond the tolerance of the ledger plus the other users' share
- **THEN** the check fails, naming the month and the model
- *Verifies:* `costs.test.ts: a month billed more than the ledger and the other users account for fails`,
  `costs.test.ts: what the meter counted on days the ledger has nothing is other users' share of the bill`

#### Scenario: billed to someone else
- **WHEN** the bill has a model the ledger has nothing for that month, a SKU of no priced model, or a month the ledger has nothing for
- **THEN** it is other users', or left alone, and the check still passes
- *Verifies:* `costs.test.ts: a model the ledger has nothing for that month, and a SKU of no priced model, are other users and not a failure`,
  `costs.test.ts: a month the ledger has nothing for is left alone, whatever was billed in it`

#### Scenario: a month the export does not reach
- **WHEN** the ledger has a month the export holds nothing for
- **THEN** the month is said to be unreconciled, and is not a failure
- *Verifies:* `costs.test.ts: a month the export does not hold is said to be unreconciled, and is not a failure`

#### Scenario: no export
- **WHEN** no export is found
- **THEN** the command says the bill was not checked and points at the owner's steps
- *Verifies:* `costs.test.ts: without an export the command says the bill was not checked and where the steps are`

#### Scenario: naming the export
- **WHEN** `IF_BILLING_EXPORT` names a table
- **THEN** that table is queried, and nothing but a table name and project ids reach the query
- *Verifies:* `costs.test.ts: the export's table comes from IF_BILLING_EXPORT, and only names reach the query`
