# Capability: league-scraper

Cloud Run Job that scrapes the league's board messages into Firestore,
categorises them, aggregates per-author participation, keeps every clausulazo
of the season and builds the "tabla justicia" from them, and archives the
board's money entries for `/saldos`. Clausulazos and the archive only ever
grow: Biwenger forgets, Firestore does not.

- **Source:** `packages/biwenger_tools/scraper_job/logic/processing.py`,
  `packages/biwenger_tools/scraper_job/main.py`
- **Verified by:** `packages/biwenger_tools/scraper_job/tests/test_processing.py`,
  `packages/biwenger_tools/scraper_job/tests/test_main.py`

---

### Requirement: Title categorisation

`categorize_title` SHALL map a message title to one of `cronica`, `dato`,
`cesion`, `comunicado`. Matching is accent- and case-insensitive; `cronica`
matching is lenient (bare "CRÓNICA", "CRÓNICA <x>", "CRÓNICAS" all count) but
SHALL NOT match words that merely start with the substring
("Cronicado" → comunicado). Anything unmatched (including empty) SHALL default
to `comunicado`.

#### Scenario: keyword mapping and the substring guard
- **WHEN** the title is "Crónica jornada 10" / "DATOS - …" / "Cesión - …" /
  "" / "Cronicado el partido"
- **THEN** cronica / dato / cesion / comunicado / comunicado
- *Verifies:* `test_categorize_title`

### Requirement: Participation aggregation

`process_participation` SHALL aggregate message ids per author and category,
deduplicating by `id_hash`, exposing a `total` = sum of the four category
lists. Authors with no messages in a category SHALL carry an empty list, and a
non-competing cronista present in the user map SHALL be a first-class author.

#### Scenario: dedup and totals
- **WHEN** an author has a duplicate message id and messages across categories
- **THEN** the id appears once, per-category lists are correct, `total` sums
  them, and the cronista is included
- *Verifies:* `test_process_participation`

### Requirement: Stored messages are never rewritten

The scraper SHALL store only the board messages not stored yet, keyed by a hash
of their date and text, and SHALL never delete or rewrite a stored one: a
category fixed by hand stays fixed. It SHALL write them after the participation
built from them, so a run cut half-way finds them new again. The collections it
derives (`participacion`, `tabla_justicia`) SHALL be written first and only then
lose the documents they no longer hold, so none is ever empty for a reader or an
overlapping run (the Sunday cron, the bot and the web can each start one).

#### Scenario: a new message, and a team that is gone
- **WHEN** the board has one new message **THEN** only it is written, and the
  participation counts it with the stored ones
- **WHEN** a derived collection no longer holds a document **THEN** it is
  deleted after the write
- *Verifies:* `test_main_with_new_messages`,
  `test_a_new_message_leaves_the_stored_ones_alone`,
  `test_a_team_gone_from_the_justice_table_is_deleted_after_the_write`

### Requirement: Chronological ordering, invalid dates last

`sort_messages` SHALL order messages newest-first by parsing the
`DD-MM-YYYY HH:MM:SS` date, placing entries with an unparseable date last.

#### Scenario: mixed valid and invalid dates
- **WHEN** messages carry three valid dates and one invalid
- **THEN** valid ones sort newest-first and the invalid one lands last
- *Verifies:* `test_sort_messages`

### Requirement: Clausulazo parsing

`parse_clausulazos` SHALL extract clause events, resolving the player name
whether the payload carries a full player dict or a bare id (via the players
map), capturing seller, buyer and amount. Non-clause board entries SHALL be
skipped. Each clausulazo SHALL carry its board entry's unix second and its place
in the entry's content.

The stored date keeps only the minute, and Biwenger folds moves made moments
apart into one entry, oldest first, so two clausulazos of one minute share it
and only their place says which came first: who started a cascade
(`web-dataviz`) depends on it.

#### Scenario: dict player, int player, non-clause
- **WHEN** the payload has a dict player / an int id / a non-clause type
- **THEN** the name resolves from the dict / from the map / the entry is skipped
- *Verifies:* `test_parse_clausulazos_with_dict_player`,
  `test_parse_clausulazos_with_int_player`,
  `test_parse_clausulazos_skips_non_clause_entries`

#### Scenario: the order inside a board entry
- **WHEN** one entry holds two clauses and a sale between them **THEN** both
  carry the entry's second and their own place in it, 0 and 2
- *Verifies:* `test_each_clausulazo_carries_its_entry_second_and_place`

### Requirement: Tabla justicia

`build_tabla_justicia` SHALL aggregate, per team, clauses made and received,
their most-frequent victim (`punto_de_mira`) and most-frequent aggressor
(`mayor_agresor`), and the per-victim breakdown. An empty input SHALL yield an
empty table.

#### Scenario: aggression counts and extremes
- **WHEN** team A clauses B twice and C clauses A once
- **THEN** A has 2 made / 1 received, `punto_de_mira` = B, `mayor_agresor` = C
- *Verifies:* `test_build_tabla_justicia`, `test_build_tabla_justicia_empty`

### Requirement: Clausulazos are never deleted by the scraper

The scraper SHALL add the clausulazos the feed returns that are not stored yet,
and SHALL never delete or rewrite a stored one. A clausulazo is already stored
when a stored one has the same price and a date no later than the feed's and at
most 15 minutes before it: Biwenger folds clausulazos made moments apart into
one entry and moves its date to the latest, so a clausulazo stored mid-burst
comes back re-dated. Each stored clausulazo SHALL account for one fetched
clausulazo only, the one that shares most of its player, buyer and seller, so
the second of two at the same price in one burst is stored too. Names only
choose the pair: with none in common, price and date still match, because a
team renames itself and a player leaves the catalogue. Clausulazos dated before 1 July of the season's first year SHALL be
ignored: the code rolls over in May, weeks before Biwenger opens the season in
July, and the feed still returns last season's in between. The justice table
SHALL be built from stored and fetched clausulazos together. When stored clausulazos are
missing from the feed, the run SHALL log a WARNING naming how many, and the
Sunday Telegram summary SHALL say so.

Biwenger stopped returning a season's first weeks of clausulazos once, and at
every season change it deletes them all; a scraper that mirrors the feed deleted
them from Firestore too. The stored copy is the only history left.

#### Scenario: the feed forgets
- **WHEN** a stored clausulazo is missing from the feed **THEN** it stays in
  Firestore and in the justice table, and the run reports it
- **WHEN** the feed returns a new clausulazo **THEN** it is added and nothing
  stored is removed
- **WHEN** a team renames itself **THEN** its clausulazos are neither
  duplicated nor counted twice
- **WHEN** Biwenger re-dates a stored clausulazo by folding a later one into
  its entry **THEN** it is neither stored again nor reported missing
- **WHEN** the same price comes back hours later **THEN** it is a new clausulazo
- **WHEN** a run stored the first of two same-price clausulazos of one burst
  **THEN** the next stores the second, and the one after adds nothing
- *Verifies:* `test_clausulazos_missing_from_the_feed_are_kept`,
  `test_the_justice_table_counts_stored_and_fetched_clausulazos`,
  `test_clausulazos_missing_from_the_feed_are_reported`,
  `test_a_renamed_team_does_not_duplicate_its_clausulazos`,
  `test_a_clausulazo_biwenger_redated_is_neither_duplicated_nor_missed`,
  `test_a_later_clausulazo_at_the_same_price_is_its_own`,
  `test_two_clausulazos_of_one_price_in_a_burst_are_both_stored`,
  `test_a_same_price_burst_read_again_stores_nothing`

#### Scenario: a new clausulazo keeps its own second
Biwenger folds clausulazos made up to 15 minutes apart into one board entry
dated by its last, so the entry's second is not each one's. The buyer's
ownership of the player is.
- **WHEN** a new clausulazo's buyer still owns the player at the clause's price,
  since a second within the fold window before the entry's **THEN** that second
  is stored as `instante`
- **WHEN** the player has another owner, another price, an ownership outside the
  window, or a later clausulazo in the same entry **THEN** none is stored; the
  same when an entry's seconds would not grow with its order
- **WHEN** the squads cannot be read **THEN** the clausulazo is stored without
  `instante`, with a WARNING
- *Verifies:* `test_a_folded_clausulazo_takes_its_buyers_ownership_second`,
  `test_an_ownership_that_is_not_the_clausulazos_is_not_taken`,
  `test_an_ownership_older_than_the_fold_window_is_not_taken`,
  `test_an_entry_whose_seconds_run_against_its_order_keeps_none`,
  `test_a_player_claused_twice_in_one_entry_gives_the_second_only_to_the_last`,
  `test_a_new_clausulazo_is_stored_with_its_buyers_ownership_second`,
  `test_a_failed_squad_read_stores_the_clausulazo_without_its_second`

#### Scenario: between the rollover and the new season
- **WHEN** the feed still returns last season's clausulazos **THEN** none is
  stored, counted in the justice table or reported missing
- *Verifies:* `test_last_seasons_clausulazos_are_neither_stored_nor_missed`

### Requirement: The summary names the week's cascades

The Telegram summary SHALL add one line per clausulazo cascade (as
`web-dataviz` defines it, from `packages/biwenger_tools/cascades.py`) whose day
falls in the seven days before the run: the day, how many clausulazos, who
started it with the player, and who paid most. League names SHALL be escaped
for Telegram's HTML.

The scraper runs on Sunday nights, and a cascade usually falls on the eve of a
clause freeze earlier that week: the summary is where the league first hears
of it, before anyone opens `/mercado`.

#### Scenario: this week's cascade, not last month's
- **WHEN** the week had a cascade **THEN** the summary names its day, count,
  starter with the player and top payer, names escaped
- **WHEN** the season's other cascades are older than a week **THEN** they are
  not named
- *Verifies:* `test_the_summary_names_the_week_s_cascade`,
  `test_only_the_last_week_s_cascades_reach_the_summary`

### Requirement: A clausulazo the admin undid stops counting, and stays stored

The scraper SHALL read the board's admin transfers and store, append-only in
`clausulazos/{season}/anulaciones`, each one that sends a clausulazo's player
from its buyer back to its seller after the clause, with the admin's reason.
The clausulazo SHALL stay stored untouched; the justice table SHALL leave it
out, the Sunday summary SHALL count it as cancelled, and the web SHALL show it
struck through with the reason and outside the season's totals. A draft
transfer (no `from`) never cancels anything.

On 22/10 the admin undid a clausulazo on Rayo Entrebirras' only keeper
(Courtois, 8.865M): `/saldos` already netted the two moves, but the scraper
would have counted the clause forever.

#### Scenario: the admin sends the player back
- **WHEN** an admin transfer moves the clause's player from its buyer to its
  seller after it **THEN** the clausulazo is marked cancelled with the reason
- **WHEN** the transfer is before the clause, for another player, or not back
  to the seller **THEN** nothing is cancelled
- **WHEN** a run sees the clause and its undoing **THEN** both are stored and
  the justice table does not count it
- **WHEN** the web lists the season **THEN** the cancelled one is struck
  through and left out of the totals
- *Verifies:* `test_the_same_player_sent_back_by_the_admin_cancels_the_clausulazo`,
  `test_only_a_transfer_after_it_back_to_the_seller_cancels`,
  `test_an_anulacion_round_trips_through_firestore`,
  `test_parse_anulaciones_reads_admin_transfers_between_two_managers`,
  `test_a_clausulazo_the_admin_undid_leaves_the_justice_table`,
  `test_a_cancelled_clausulazo_is_struck_through_and_not_counted`

### Requirement: The board's money entries are archived, append-only

The scraper SHALL read the board back to the season start and store every
money entry (`transfer`, `market`, `adminTransfer`, `clauseIncrement`, `bonus`,
`roundFinished`, `seasonStarted`, `loan`, `loanReturn`, and any other type whose content carries an
`amount`) raw in `board_archive/{season}/entries`, keyed by `board_entry_key`,
dropping entries older than the latest `seasonStarted` the read returned or
than 1 July of the season's first year, whichever is later. It SHALL write only
keys not yet stored and SHALL never delete or overwrite an archived entry.

Biwenger purges these entries at the season change and has lost them mid-season;
raw entries let every derivation (`/saldos`) be fixed and re-run later, where a
stored balance would freeze its bugs.

#### Scenario: archive once, keep forever
- **WHEN** the scraper runs twice over the same board **THEN** the second run
  writes nothing
- **WHEN** the board no longer returns an archived entry **THEN** the archive
  still holds it
- **WHEN** the read never reaches `seasonStarted` **THEN** every money entry
  read is archived and the run logs a WARNING
- **WHEN** Biwenger adds a type that carries an `amount` **THEN** it is
  archived too — the type `/saldos` would flag as unknown is never lost
- *Verifies:* `test_money_entries_are_archived_once`,
  `test_an_unknown_type_carrying_an_amount_is_archived_too`,
  `test_the_archive_keeps_entries_the_board_lost`,
  `test_a_board_read_without_its_season_start_is_archived_with_a_warning`,
  `test_the_archive_skips_last_season_after_the_rollover`

The morning digest SHALL archive by the same rule
(`packages/biwenger_tools/board_archive.py`) the board's newest page — one
extra Biwenger read a morning, at the same URL the prize check uses (the
digest's session does not keep board pages, so the two are not shared) — paging back only until a page holds an
archived entry, runs short, or five pages are read. Both writers SHALL archive
only entries older than Biwenger's fold window (15 minutes): Biwenger folds a
move made minutes later into the same entry under a new date, and archiving it
early would store the same money twice under two keys.

#### Scenario: the morning's page
- **WHEN** the morning's first page reaches an archived entry **THEN** it reads
  no further; **WHEN** none does **THEN** it pages back at most five pages
- **WHEN** an entry is younger than the fold window **THEN** it waits for the
  next run, in the scraper and in the digest
- *Verifies:* `test_the_morning_reads_one_page_when_it_reaches_the_archive`,
  `test_the_first_page_uses_the_url_the_prize_check_reads`,
  `test_the_morning_pages_back_until_the_archive_but_no_further_than_a_bound`,
  `test_new_settled_money_entries_are_archived_once`,
  `test_an_entry_still_inside_the_fold_window_waits_for_the_next_run`
