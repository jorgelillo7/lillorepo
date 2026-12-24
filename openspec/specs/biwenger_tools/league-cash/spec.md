# Capability: league-cash

Every manager's cash and maximum bid, which the league hides
(`settings.balance = "hidden"`): no endpoint returns a rival's balance. It is
rebuilt from the league board, where Biwenger logs every movement of money,
and sent as one image on `/saldos`: to the owner's chat with his exposure
block, and to an allowlisted member's chat without it. The same figures warn
the owner, in the daily digest, when one of their players is about to lose
its clause protection.

Rebuilt from scratch on every request, from the live board plus the scraper's
append-only copy of it (`board_archive/{season}/entries`), which fills in what
Biwenger no longer returns. No balance is stored, so a rebuild cannot drift
the way an incremental ledger could; the whole read is ~15 sequential requests
and one Firestore list in under 5 seconds.

- **Source:** `packages/biwenger_tools/api/logic/league_cash.py` (pure),
  `packages/biwenger_tools/api/logic/clause_summary.py` (pure),
  `packages/biwenger_tools/api/logic/board_archive_store.py`,
  `packages/biwenger_tools/api/logic/actions.py` (`run_league_cash`,
  `run_clause_summary`), `packages/biwenger_tools/api/logic/digests.py`,
  `packages/biwenger_tools/api/logic/image_formatter.py` (`build_cash_image`),
  `packages/biwenger_tools/api/app.py` (`POST /league/cash`),
  `packages/biwenger_tools/bot/app.py` (`/saldos`)
- **Verified by:** `packages/biwenger_tools/api/tests/test_league_cash.py`,
  `packages/biwenger_tools/api/tests/test_actions.py`,
  `packages/biwenger_tools/api/tests/test_digests.py`,
  `packages/biwenger_tools/api/tests/test_rows.py`,
  `packages/biwenger_tools/api/tests/test_image_formatter.py`,
  `packages/biwenger_tools/api/tests/test_routes.py`,
  `packages/biwenger_tools/bot/tests/test_bot.py`

Validated before it shipped against two managers' real figures, both to the
euro: the owner's `/account` balance, and a rival's own app screen (*Saldo*
and *Puja máxima*).

**Known limits.** Two managers out of seven is not all of them; a quirk only
another manager's history holds would go unnoticed, which is why the owner's
figure is re-checked on every run. The league allows loans and exchanges and
neither has produced a board entry yet. And both copies of the one corrected
round paid the same amounts, so what Biwenger does when a correction *changes*
a payout is unobserved. The 50M start is proven on the owner's account and
corroborated league-wide: the −50,000,001 € fine that retired the chronicler
account left it at exactly −1.

---

### Requirement: Cash is the starting balance plus every board movement this season

A manager's cash SHALL be the draft's `DEFAULT_BUDGET` (50M — the draft
budget *is* the starting Biwenger balance) plus, over the board entries dated at or after the latest
`seasonStarted`:

| Entry | Effect |
|---|---|
| `transfer`, `market`, `adminTransfer` | `amount` leaves `to` and reaches `from`; either side may be absent (the market, the draft pool) |
| `clauseIncrement` | `amount` leaves `user` — a negative amount is a refund and adds |
| `loan` | the fee (`amount`) leaves the borrower (`to`) and reaches the lender (`from`) |
| `loanReturn` | `refund`, when there is one, leaves the lender (`to`) and reaches the borrower (`from`) |
| `bonus` | `amount` reaches `user` (admin bonuses, draft-undo refunds, cup prizes) |
| `roundFinished` | each `results[].bonus` reaches its `user` |

A manager with no entry at all SHALL be at the starting balance. A
`roundFinished` without a round id SHALL be named among the unknown movements,
not fail the rebuild.

#### Scenario: movements of every kind
- **WHEN** a manager buys at the market, sells to the market, pays and
  receives clauses, drafts, raises a clause and is paid a round
- **THEN** the cash is the starting balance plus the signed sum of all of them
- **WHEN** a `roundFinished` carries no round id **THEN** it is named, and
  the rest is still rebuilt
- *Verifies:* `test_every_movement_kind_moves_the_right_side`,
  `test_a_manager_with_no_entries_keeps_the_starting_balance`,
  `test_a_round_without_an_id_is_named_not_fatal`

### Requirement: A loan moves its fee, and its return the refund

A `loanReturn` carries no `amount`, only a `refund`. The only one seen is 1 on
a fee of 1 €, so whether it is euros or a yes/no flag is not known: a refund
of 1 on any other fee SHALL be booked as 1 € and named on the image among the
unknown movements. Money the two managers settle outside the loan arrives as a
`bonus` and is booked as one.

#### Scenario: lent, then returned
- **WHEN** a player is lent for a fee **THEN** the lender gains it and the
  borrower loses it, and nothing is named as unknown
- **WHEN** he returns with a refund equal to the fee **THEN** both end where
  they started; without a refund the return moves nothing
- **WHEN** the refund is 1 and the fee was not **THEN** it is named
- *Verifies:* `test_a_loan_pays_its_fee_to_the_lender`,
  `test_a_returned_loan_gives_the_refund_back`,
  `test_a_return_without_a_refund_moves_nothing`,
  `test_a_refund_that_may_be_a_flag_is_reported`

### Requirement: A clause refund adds cash

Lowering a clause, or selling a player whose clause was raised, returns 75 %
of what was put in (`clauseDecrement = 75`), logged as a `clauseIncrement`
with a **negative** amount. It SHALL add to the manager's cash.

#### Scenario: raised, then refunded on sale
- **WHEN** a manager raises a clause by 2M and later gets −1.5M back
- **THEN** the net effect on cash is −0.5M
- *Verifies:* `test_a_negative_clause_increment_is_a_refund`

### Requirement: A score correction restates the round, it does not pay twice

Biwenger republishes a whole round as a new `roundFinished` entry when it
corrects scores (`reason: ["Corrección de puntuaciones"]`). Only the **latest**
entry per `round.id` SHALL count. Counting both overstated a balance by exactly
one round's payout.

#### Scenario: the same round published twice
- **WHEN** two `roundFinished` entries share a round id
- **THEN** only the later one's payouts are counted
- *Verifies:* `test_a_republished_round_counts_once_and_the_latest_wins`

### Requirement: Only the current season counts, and the read must reach its start

`/saldos` SHALL rebuild from the live board merged with
`board_archive/{season}/entries`, deduplicated by `board_entry_key`. Biwenger
folds moves made moments apart into one entry and moves its date to the
latest, so an entry archived mid-burst comes back with more moves and a newer
date; an archived entry that a live entry supersedes this way (`superseded_by`:
same type, dated after it within 15 minutes, holding all its moves) SHALL count
as that live entry, neither as lost nor twice. Entries
older than the latest `seasonStarted` SHALL be ignored. When neither the read
nor the archive contains a `seasonStarted` entry, it SHALL raise rather than
return figures, since the rebuild would be missing the season's first movements.

The board is paged newest first and SHALL stop at the page that contains
`seasonStarted` — a full-history read is ten times the requests for entries
that are then discarded.

When the archive holds entries of the current season the live board no longer
returns, the image SHALL say how many, next to the self-check: the figures are
still right, and the note is the early warning that Biwenger has started to
forget. When the
archive cannot be read, the rebuild SHALL use the live board alone and the
image SHALL say the archive was not read — the answer is no worse than
without an archive, and it does not pretend to be protected.

#### Scenario: last season's movements, a short read, and a forgetful board
- **WHEN** the read holds entries from before the latest season start
- **THEN** they do not move anyone's cash
- **WHEN** neither the read nor the archive contains a `seasonStarted` **THEN**
  it raises
- **WHEN** the live board lost September's transfers the archive holds **THEN**
  the cash is the same as from the full board, and the image says entries were
  filled from the archive
- **WHEN** the live board no longer reaches `seasonStarted` but the archive
  holds it **THEN** the rebuild still answers
- **WHEN** the archive cannot be read **THEN** the live board alone answers and
  the image says so
- **WHEN** the archive holds an entry Biwenger later folded more clausulazos
  into **THEN** its money counts once and it is not reported as lost
- **WHEN** the live read repeats an entry across a page boundary, or the
  archive alone holds both a mid-burst copy and its folded copy **THEN** the
  money counts once: live entries are deduped by key, and an archived entry
  folded into a live one, or into an archived one with more moves, is dropped
- **WHEN** two identical live moves land minutes apart **THEN** both count
- *Verifies:* `test_a_live_entry_repeated_across_pages_is_booked_once`,
  `test_two_archived_copies_of_a_folded_entry_count_once`,
  `test_two_identical_live_moves_minutes_apart_are_both_booked`, `test_entries_before_the_season_start_are_ignored`,
  `test_a_read_that_never_reaches_the_season_start_raises`,
  `test_get_all_board_messages_stops_at_the_page_holding_until_type`
  (`packages/biwenger_tools/sdk/tests/test_biwenger_client.py`),
  `test_the_archive_fills_what_the_live_board_lost`,
  `test_archived_entries_the_board_lost_are_reported`,
  `test_the_union_still_needs_a_season_start`,
  `test_the_archive_fills_a_lost_season_start`,
  `test_an_archived_older_season_is_not_counted_as_lost`,
  `test_nothing_lost_says_nothing_about_the_archive`,
  `test_an_unreadable_archive_is_said_not_hidden`,
  `test_an_archived_entry_biwenger_later_folded_is_not_counted_twice`,
  `test_an_entry_biwenger_folded_later_moves_into_is_superseded`,
  `test_an_entry_is_not_superseded_by_a_different_or_distant_one`
  (`packages/biwenger_tools/sdk/tests/test_biwenger_client.py`),
  `test_league_money_adds_what_only_the_archive_holds`,
  `test_an_unreadable_archive_leaves_the_live_board_and_says_so`
  (`api/tests/test_actions.py`)

### Requirement: The maximum bid is cash plus a quarter of the squad, before pending bids

The league runs `maximumBid = "quarterTeam"`. A manager's maximum bid SHALL be
their cash plus a quarter of their squad's value at today's catalogue prices,
the same formula `get_account_state` uses for the owner.

The app subtracts a manager's own **pending bids** from this, and those are
blind to everyone else. The figure is therefore an upper bound, exact whenever
that manager has no bid open, and the image SHALL say so.

#### Scenario: a manager with no cash can still bid
- **WHEN** a manager has 89,890 € and a 67.2M squad
- **THEN** the maximum bid is 16,892,390 €
- *Verifies:* `test_max_bid_is_cash_plus_a_quarter_of_the_squad`,
  `test_squad_value_sums_catalogue_prices`

### Requirement: A round never starts with the balance negative unannounced

Biwenger scores no points and pays no prize to a manager whose balance is
negative at a round's first kick-off. The kick-off tick SHALL read the owner's
cash and waiting bids 48 h, 24 h and 3 h before the target round's first
kick-off (`kickoff_cash`). Only bids that close before the kick-off count: one
closing at 07:00 the day after settles once the round has started. When those
bids, all won, would leave the balance below zero, it SHALL send the owner the
balance and a plan to cover it from the offers already in the inbox
(`cover_plan`): the fewest sales, largest offer first, each of one player
bought outright, outside the saved lineup, never a keeper, one offer per player, never taking
the squad below `TRADER_MIN_SQUAD`, saying whether they cover the gap. Each
sale in the plan SHALL follow as its own card with the offer's own buttons
(accept, reject, ignore), so the bot's offer handler settles it; the other
offers are listed under the plan. Without the squad, the saved lineup or the
catalogue (which names the keepers), or with an empty saved lineup, there is no
plan and the offers are listed as before; an offer with no id, or with no positive
amount, is left out of the plan; a card that fails to send is
logged and does not repeat the warning. A balance at or above zero sends
nothing. It never sells: every sale is the owner's tap. Each lead is claimed once per round, so a duplicate tick stays quiet; a
read or send that fails releases the claim, and the next tick, still inside the
lead's window, retries it. The
tick runs from 07:00 to 23:45, so a lead that falls overnight is skipped.

#### Scenario: when it looks
- **WHEN** a tick falls 48 h, 24 h or 3 h before the first kick-off
- **THEN** it reads the balance; the tick after it does only when that one failed;
  at any other tick it does not log in
- *Verifies:* `test_it_is_due_two_days_one_day_and_three_hours_before_the_first_kick_off`,
  `test_the_next_tick_is_still_due_so_a_failed_lead_is_retried`,
  `test_a_tick_off_the_windows_never_logs_in`

#### Scenario: negative after the waiting bids
- **WHEN** cash minus the waiting bids is below zero
- **THEN** the owner gets the balance, the plan and the other inbox offers, and
  a card with buttons for each planned sale; a positive balance says nothing
- **WHEN** the offers are planned **THEN** the fewest sales cover the gap,
  never from the saved lineup, a keeper, a multi-player offer or below the
  minimum squad, and the plan says when it falls short
- *Verifies:* `test_a_negative_balance_warns_with_the_gap_and_the_offers_that_cover_it`,
  `test_a_balance_that_stays_positive_after_the_waiting_bids_says_nothing`,
  `test_a_bid_that_closes_after_the_kick_off_does_not_count`,
  `test_a_second_delivery_of_the_same_tick_stays_quiet`,
  `test_a_failed_read_releases_the_lead_so_the_next_tick_retries`,
  `test_the_plan_covers_the_gap_with_as_few_sales_as_it_can`,
  `test_the_plan_never_sells_the_saved_lineup_or_a_keeper`,
  `test_the_plan_keeps_the_minimum_squad_and_one_offer_per_player`,
  `test_an_offer_for_several_players_is_left_to_the_owner`,
  `test_the_warning_brings_a_card_with_buttons_for_each_sale_in_the_plan`,
  `test_without_the_catalogue_there_is_no_plan_since_keepers_are_unknown`,
  `test_an_empty_saved_lineup_gives_no_plan_rather_than_selling_anyone`,
  `test_a_malformed_offer_is_ignored_by_the_plan`,
  `test_an_offer_of_nothing_is_never_a_sale_in_the_plan`

### Requirement: The figures check themselves, and doubt is shown, not hidden

Two things can make the rebuild wrong without an error, and each SHALL be
stated on the image rather than left to look like data:

- **The owner's own balance** is the one figure that can be checked. The
  rebuilt value SHALL be compared with `/account`, and the image SHALL say
  whether they match — and by how much they differ when they do not.
- **A movement the rebuild does not know.** Any board entry of a type the
  rebuild does not book money for that nonetheless carries an `amount` — none
  ever has, `bettingPool` included — and any `transfer` of a kind other than a
  plain one, a `clause` or an `immediateSale` (a sale straight to the market,
  no buyer, booked like any sale) SHALL be named on the image as a reason the
  figures may be wrong. The league allows exchanges and none has been
  seen yet; one would most likely arrive as a new `transfer` kind.
  The scraper archives such an entry too, so fixing the rule later can still
  count it.

#### Scenario: the self-check and an unknown movement
- **WHEN** the rebuilt owner balance equals `/account` **THEN** the image says
  it matches
- **WHEN** it differs **THEN** the image gives both figures
- **WHEN** an unknown entry type carries an amount **THEN** it is named
- **WHEN** an entry with no type at all carries an amount **THEN** it is named
  too (as `None`), and the note still renders
- **WHEN** an unknown entry type carries no amount **THEN** it is ignored
- **WHEN** a type that never carried money starts carrying an amount, or a
  `transfer` arrives with an unseen kind **THEN** it is named
- *Verifies:* `test_notes_confirm_a_matching_self_check`,
  `test_notes_give_both_figures_when_the_self_check_fails`,
  `test_an_unknown_type_with_an_amount_is_reported`,
  `test_an_untyped_entry_with_an_amount_is_reported_not_a_crash`,
  `test_an_unknown_type_without_an_amount_is_ignored`,
  `test_an_immediate_sale_pays_the_seller_and_is_not_reported`,
  `test_a_moneyless_type_that_starts_carrying_an_amount_is_reported`,
  `test_a_transfer_of_an_unseen_kind_is_reported`

### Requirement: `/saldos` sends one image to the owner, richest first

`/saldos` SHALL call `POST /league/cash`, which sends one image to the owner's
chat: one row per playing manager (non-playing accounts excluded), with full
euro figures for cash, money in clauses and maximum bid, ordered by maximum
bid, highest first. Money in clauses is what each manager has put into raising
the clauses of the squad he holds today (`owner.invested`, from the squad reads
the image already makes); it is already out of his cash, and lowering a clause
gives back 75 % of it on the spot.

The owner's image goes to `TELEGRAM_CHAT_ID`; the public variant below is the
only other reader. The owner's table SHALL NOT depend on JP, Oráculo or the
round: when they fail it goes out without the exposure block and says so. A
league read that returns no managers SHALL fail with that reason. Its tables SHALL be
drawn at the type size set, never shrunk to fit, with every figure inside its
cell: the default fitting once drew them at 5 pt.

#### Scenario: the command and the order
- **WHEN** `/saldos` is sent **THEN** the bot dispatches `POST /league/cash`
- **WHEN** rows are ranked **THEN** the highest maximum bid comes first
- *Verifies:* `test_saldos_command_dispatches`,
  `test_league_cash_calls_the_action`, `test_league_cash_rejects_get`,
  `test_rows_are_ranked_by_max_bid`, `test_build_cash_image_returns_a_png`,
  `test_the_cash_tables_keep_their_type_size_and_every_cell_fits`

### Requirement: Who can pay a clause of mine, in two tiers

For a clause of the owner's, rivals SHALL be split into those who can pay it
**from cash** and those who can only reach it **by going negative** (cash <
clause ≤ max bid). Cash here SHALL include the 75 % a rival gets back by
lowering his own raised clauses, since he can do it the same minute. The second is a lesser threat: a rival still negative when
the matchday starts scores nothing for it. A missing clause is reached by
nobody. A rival under the non-aggression pact SHALL be marked, not dropped —
the pact binds the owner, and nothing says it binds the rival.

#### Scenario: the two tiers
- **WHEN** a clause sits above one rival's cash and below two others' max bid
- **THEN** one is listed by cash, two by max bid
- **WHEN** it sits above every max bid **THEN** nobody reaches it
- **WHEN** a rival's cash falls short but his cash plus 75 % of his money in
  clauses does not **THEN** he is listed by cash
- *Verifies:* `test_reach_splits_rivals_by_cash_and_by_max_bid`,
  `test_reach_counts_what_a_rival_can_take_back_out_of_his_clauses`,
  `test_money_in_clauses_is_summed_and_three_quarters_come_back`,
  `test_build_cash_image_shows_money_in_clauses`,
  `test_reach_is_nobody_above_every_max_bid`,
  `test_exposure_rows_count_who_reaches_each_top_player`

### Requirement: `/saldos` shows who reaches my best players' clauses

The `/saldos` image SHALL add a second table: the owner's three players with
the best shown projection, each with that projection, its market value, its
clause, how many
rivals reach it from
cash, how many only by going negative, and whether it is clausable now.

Measured on the day it shipped, every one of the owner's fourteen players was
reachable by three rivals from cash — a warning of "who is at risk" would be
the same fourteen names every morning. So the standing picture lives here, on
demand, next to the figures it is computed from; the digest only speaks when
something changes.

#### Scenario: the block
- **WHEN** the squad has projections **THEN** the three best are shown, best
  first, unprojected players left out
- **WHEN** the block is drawn **THEN** the image grows to hold it
- *Verifies:* `test_exposed_takes_the_best_projections_first`,
  `test_build_cash_image_draws_the_exposure_block`

### Requirement: The digest sends a "Cláusulas" summary, and raises nothing

`run_clause_summary`, chained into the daily digest, SHALL send one message
when a **starter of the best eleven** has a clause that can be paid soon (open
now, or with a lock, `clauseLockedUntil`, ending within 24 hours), and on the
two days before a freeze even when none has. The heading says when clauses
freeze or until when they are frozen (`round_context`); it is the only place
the digest says so, since the lineup message leaves the freeze out. It
replaces the "Se acaba la protección" alert.

The message is the conclusion only, not a block per starter: a morning that
listed who could pay every clause was too long to keep reading. Who reaches
each clause is in `/saldos`.

What to do, by hand (`clause_summary.summary`). The defence is narrow:
raising costs the amount raised and lowering refunds 75 %, so only a **star**
is worth it — one of the three best-projected starters — and only when a rival
**outside the pact** reaches his clause from cash. The advice is to raise it
before the freeze to just past that rival's cash, rounded up to 10,000. The
stars the owner cannot afford to raise go in one line: who they are, the
cheapest raise and the owner's cash. While clauses are frozen
nothing is raised and every clause the owner has put money into is listed to
lower, with what comes back. Nothing is raised or lowered by the code.

A bench player stays out: taken by a clause he pays his clause, usually above
his value. A morning with no such starter, nothing to lower and no freeze in
the next two days SHALL send nothing and cost one squad read; the board and the rival squads are read only
when a rival's reach matters. A failure SHALL NOT stop the digest.

A summary word for word the same as the last one sent SHALL NOT be sent
again: it came every morning while a clause stayed payable. The last text is
kept in `notices/clause_summary` and cleared on a morning with nothing to
say, so the same summary coming back later is sent.

#### Scenario: who can pay, what to raise, when to lower
- **WHEN** a clause is open or its lock ends within a day **THEN** it counts as
  payable soon; a lock ending next week or no clause does not
- **WHEN** a starter's clause can be paid soon **THEN** the message gives the
  conclusion, with no per-starter block of clause, ratio and rivals
- **WHEN** he is a star and a rival outside the pact reaches it from cash
  **THEN** the advice is to raise it past that rival's cash before the freeze;
  the stars the owner cannot afford share one line with the cheapest raise
- **WHEN** four starters are reachable **THEN** only the three best are raised,
  and neither the fourth nor a bench player is named
- **WHEN** only a pacted rival or a negative balance reaches it **THEN** nothing
  is raised
- **WHEN** clauses are frozen **THEN** what was raised is listed to lower with
  the 75 % that returns, and nothing is raised
- **WHEN** no starter can be claused soon and nothing was raised **THEN**
  nothing is sent and the board is not read, unless a freeze is two days away
  or less: then the heading says when, and that none can be claused
- **WHEN** clauses are frozen and nothing was raised **THEN** nothing is sent
- **WHEN** the summary raises an error **THEN** the digest records it and runs
  the offers step anyway
- **WHEN** the summary is the same as the last one sent **THEN** nothing is
  sent; **WHEN** any line changed **THEN** it is sent; **WHEN** a morning has
  nothing to say **THEN** the last text is forgotten
- *Verifies:* `test_a_clause_can_be_paid_soon_when_it_is_open_or_its_lock_ends_within_a_day`,
  `test_the_summary_is_the_conclusion_not_a_block_per_starter`,
  `test_a_star_a_rival_reaches_from_cash_is_raised_past_the_richest_outside_the_pact`,
  `test_a_raise_the_owner_cannot_afford_says_so`,
  `test_only_the_stars_are_raised_and_the_bench_is_left_out`,
  `test_a_clause_only_the_pact_or_a_negative_balance_reaches_is_not_raised`,
  `test_while_clauses_are_frozen_what_was_raised_is_lowered_and_nothing_is_raised`,
  `test_nothing_is_said_when_no_starter_can_be_claused_and_nothing_was_raised`,
  `test_the_clause_summary_reads_nothing_more_when_no_clause_can_be_paid_soon`,
  `test_the_clause_summary_says_what_to_raise`,
  `test_frozen_with_nothing_raised_says_nothing`,
  `test_run_daily_runs_the_clause_summary_and_survives_its_failure`,
  `test_a_squad_row_carries_the_raw_clause_lock`,
  `test_the_same_clause_summary_is_not_sent_twice`,
  `test_a_changed_clause_summary_is_sent_again`,
  `test_a_quiet_morning_forgets_the_last_summary`

---

### Requirement: The public `/saldos` is the league's figures, never the owner's edge

The public variant SHALL send the same table the owner gets: every playing
manager's cash, money in clauses and maximum bid, with the trust notes worded
for a member (never "tu saldo", never the owner's real balance) and no row in
bold. It SHALL send it to the chat that asked, never to the owner's, titled
with the time the figures were read, which may be minutes before the request.
The block about the owner's best players and who reaches their clauses SHALL
NOT be drawn, because it is the owner's information about his own team. No
projection SHALL appear.

A failure SHALL reach the member only as "no disponible ahora". The detail
goes to the logs.

#### Scenario: the public image
- **WHEN** a public member asks for `/saldos` **THEN** the image reaches his
  chat, with the table and notes and without the exposure block
- **WHEN** the owner asks **THEN** his image still carries the exposure block
- **WHEN** the read fails **THEN** the member gets a short unavailable note
  and no exception text
- **WHEN** JP is down **THEN** the owner still gets the table, with a note
- **WHEN** the owner reads and a member asks next **THEN** the member is
  served the cached figures in member wording, and a team name full of `$`
  still renders
- *Verifies:* `test_public_league_cash_goes_to_the_asking_chat`,
  `test_public_league_cash_draws_no_exposure_block`,
  `test_owner_league_cash_keeps_the_exposure_block`,
  `test_public_league_cash_failure_says_unavailable`,
  `test_owner_league_cash_without_jp_still_sends_the_table`,
  `test_saldos_end_to_end_owner_then_member_from_the_cache`,
  `test_saldos_says_so_when_biwenger_returns_no_managers`,
  `test_public_notes_never_address_the_owner_or_show_his_balance`,
  `test_a_team_name_with_dollars_does_not_break_the_cash_image`

### Requirement: `/movimientos` lists the last 24 hours of the board

A league mate asked to hear of every movement. Polling the board for it would
spend about a hundred requests a day of an account window shared with the
phone app. `/movimientos` SHALL answer on demand instead, with the board
entries of the last 24 hours, newest first:

- market buys and sales, immediate sales and admin transfers included;
- loans and their returns;
- clausulazos;
- clause raises.

Each line SHALL name the managers, the player and the amount (a loan's return
has none). Round payouts,
bonuses and text posts SHALL NOT be listed. An empty window SHALL say so
rather than send nothing.

The read SHALL stop at the first page that reaches past the window, not walk
the season.

#### Scenario: what is listed
- **WHEN** the last 24 hours hold a sale, an immediate sale, a clausulazo, a
  clause raise and a round payout **THEN** the first four are listed, newest
  first, and the payout is not
- **WHEN** a player is lent or comes back **THEN** it is listed too
- **WHEN** an entry is older than 24 hours **THEN** it is not listed
- **WHEN** nothing moved **THEN** the reply says there were no movements
- **WHEN** the newest page already reaches past the window **THEN** no second
  page is read
- *Verifies:* `test_movements_list_trades_clauses_and_raises_newest_first`,
  `test_movements_list_a_loan_and_its_return`,
  `test_movements_leave_out_payouts_and_posts`,
  `test_movements_older_than_a_day_are_not_listed`,
  `test_movements_say_so_when_nothing_moved`,
  `test_movements_stop_reading_at_the_window`

### Requirement: Public reads are cached, the owner's stay fresh

Every fresh read is paid from the owner's Biwenger account. A public
`/saldos` or `/movimientos` SHALL reuse a read made in the last few minutes,
so repeated taps inside the window cost no Biwenger request.

The owner's own `/saldos` SHALL keep reading fresh. He reads it right after a
clausulazo to decide the next one, and a figure five minutes old is the wrong
one then. His read refreshes the cache the public variant draws on.

The cache SHALL hold however the taps arrive:

- **Across instances.** The bot and api run on Cloud Run, where two taps can
  land on two containers. A cache held in one process would let each of them
  read Biwenger, so the cached read SHALL be shared through Firestore.
- **At the same moment.** Taps that arrive while a read is under way SHALL
  wait for it and use it, never start a second one.
- **When Biwenger fails.** A failed read SHALL also be remembered for a
  short while, and a public caller inside that while gets "no disponible
  ahora" without a new request. Tapping through a `429` would dig the
  account deeper into a window it shares with the phone app.

#### Scenario: a second tap is free, the owner is never served stale
- **WHEN** a member asks for `/saldos` twice inside the window **THEN** the
  board and the squads are read once
- **WHEN** the owner asks inside the window **THEN** Biwenger is read again,
  and a member asking next is served that newer read
- **WHEN** `/movimientos` is asked twice inside the window **THEN** the board
  is read once
- **WHEN** two public taps arrive while one read is under way **THEN** one
  Biwenger read serves both
- **WHEN** the cached read was written by another instance **THEN** it is
  reused, not read again
- **WHEN** the last read failed a moment ago **THEN** a public tap gets the
  unavailable note and makes no request
- *Verifies:* `test_public_league_cash_reuses_a_recent_read`,
  `test_owner_league_cash_always_reads_fresh_and_refreshes_the_cache`,
  `test_movements_read_is_cached`,
  `test_concurrent_public_taps_share_one_read`,
  `test_a_read_cached_by_another_instance_is_reused`,
  `test_a_recent_failure_is_not_retried_by_public_taps`
