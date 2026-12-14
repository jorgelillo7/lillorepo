# Capability: auto-pick-lineup

Pick the captain for the starting XI and render the lineup message, using
cf-base player values.

- **Source:** `packages/biwenger_tools/api/logic/lineup.py`,
  `kickoff_lineup.py` (pure), `actions.py` (`run_kickoff_lineup`),
  `packages/biwenger_tools/sdk/biwenger.py` (`fetch_round`); `infra/scheduler.tf`
  (`kickoff_lineup`)
- **Verified by:** `packages/biwenger_tools/api/tests/test_lineup.py`,
  `test_kickoff_lineup.py`, `test_routes.py`; `packages/biwenger_tools/sdk/tests/test_biwenger_client.py`

---

### Requirement: The lineup is set half an hour before the round's first kick-off

Biwenger freezes the whole eleven at the first kick-off of the round the
lineup lands on (`settings.lineupRoundChanges = 0`). `POST /lineups/kickoff`,
ticked every quarter hour from 07:00 to 23:45 Madrid, SHALL run the same pick
as `/lineups/auto-pick` when that kick-off is within (`LEAD` − `TICK`, `LEAD`]
= (15, 30] minutes, so exactly one tick a round sets it, and SHALL otherwise
return `due: false` having only read the fixtures — no Biwenger login. The
round is `projection_ledger.target_round`'s: the current one before it starts,
the next once it is under way. The kick-off is read live at every tick, so a
match moved earlier or later moves the tick with it, and a postponed round
("Jornada 6 (aplazada)"), which lists every game of its matchday, is never the
target.

The same tick SHALL run the api's other self-gating checks
(`tick_checks.run`) on the round it read, each returning nothing on a tick it
has nothing to do and none costing the others or the lineup: the late-digest
alarm (`daily-digest`), the clause proposal before a freeze
(`clausulazo-recommendations`) and the evening bid review (`auto-bid`). A
check that did something is reported under `checks`. A kick-off tick that
fails logs `lineups.kickoff failed.` at ERROR, the line the run alarm
(`infra/monitoring.tf`) matches. `kickoff_lineup.due` takes the lead, so the
checks that fire a set time before a kick-off use the same window rule.

#### Scenario: the tick's other checks
- **WHEN** a check reports something **THEN** it appears under `checks` and the
  lineup is still set; **WHEN** one fails **THEN** the others still run
- **WHEN** a lead other than the lineup's is given **THEN** exactly one tick is due for it
- **WHEN** the tick fails **THEN** the alarm's log line is written
- *Verifies:* `test_the_tick_reports_its_other_checks_and_still_sets_the_lineup`,
  `test_a_lead_other_than_the_lineup_s_is_honoured`,
  `test_one_failing_check_never_costs_the_others`,
  `test_a_failing_kickoff_tick_logs_the_line_the_alert_policy_matches`

`KICKOFF_LINEUP_ENABLED` (default on) switches the tick's lineup off without a
deploy, as `DAILY_LINEUP_ENABLED` does the digest's; the tick's checks keep
running, since pausing the Scheduler job would stop them too.

#### Scenario: the tick's lineup switched off
- **WHEN** `KICKOFF_LINEUP_ENABLED` is off and the tick is due **THEN** no
  lineup is set and the checks still run
- *Verifies:* `test_the_kickoff_lineup_can_be_switched_off_without_the_checks`

The 07:15 digest still sets a lineup every morning (`daily-digest`, "The
morning lineup is a floor"); it is what stands if this tick fails.

#### Scenario: one tick a round
- **WHEN** the first kick-off is 30 minutes away **THEN** the lineup is set
- **WHEN** ticks run every quarter hour **THEN** exactly one is due, also for a
  kick-off off the quarter hour
- **WHEN** the current round is under way **THEN** the tick aims at the next
  round's first kick-off
- **WHEN** a match is moved **THEN** the due tick moves with it
- **WHEN** no kick-off is near, or the round cannot be read **THEN** nothing is
  set and no session is opened
- *Verifies:* `test_the_tick_half_an_hour_before_the_first_kickoff_is_due`,
  `test_exactly_one_quarter_hour_tick_falls_in_the_window`,
  `test_a_kickoff_off_the_quarter_hour_still_gets_exactly_one_tick`,
  `test_a_round_under_way_points_at_the_next_one`,
  `test_a_moved_match_moves_the_tick`,
  `test_far_from_any_kickoff_nothing_is_due`,
  `test_an_unreadable_round_is_never_due`,
  `test_a_tick_that_is_not_due_logs_in_to_nothing`,
  `test_the_due_tick_sets_the_lineup`,
  `test_lineups_kickoff_calls_run_kickoff_lineup`,
  `test_fetch_round_needs_no_login`

### Requirement: The eleven is valued for the round it lands on

A lineup is registered for one Biwenger round at that round's first kick-off
and scores that round's games only, whenever they are played. A matchday
brought forward for a few clubs is such a round: in 2026/27 "Jornada 23" had
two games on 2 December and eight in February, and the eleven frozen at the
first of them scores all ten; "Jornada 6" was frozen on 3 September and paid
on 22 October. The weekend's round after it is another round, with its own
eleven and its own kick-off tick.

The round's games SHALL come from Biwenger's round read by id
(`round_fixtures.read_open`): the round-less read's `next.games` lists only
the games about to be played. A round whose first game read by id has already
kicked off continues a matchday begun earlier ("Jornada 8 (aplazada)", nine
games on 9–12 October and one on 9 December): its games score with the eleven
frozen at that first kick-off, so it SHALL NOT be the round the eleven is
valued for, and the round after it (its own `next`) SHALL be
(`projection_ledger.lineup_round`). Before the search, `round_fixtures.annotate`
SHALL value each squad row for his club's game in that round:

- a club with no game in the round scores 0 in the search, so he is fielded
  only when nobody else can fill the slot;
- when Jornada Perfecta's next match for him (`nextMatch.rivalTeamIdRemote`)
  is another game and Oráculo has the round's game, he takes Oráculo's number
  converted to Jornada Perfecta's scale, and Jornada Perfecta's guess at the
  eleven, which is for the other game, is not applied;
- when it is another game and nobody has the round's game, he keeps his number
  as the best guide left. When that game is played in another week than the
  round's first, the number is a stand-in for a game months away: it SHALL be
  capped by his season points per game (in Jornada Perfecta's hundredths) and
  multiplied by `LINEUP_STAND_IN_WEIGHT` (0.85, set by hand). In such a round
  a player with a real number SHALL be worth at least his own stand-in value,
  so between a real number and a stand-in the season's output decides and a
  stand-in never wins on raw points alone. A round whose games are all in one
  week has no stand-ins and no number moves. How the sources combine is
  described in `packages/biwenger_tools/README.md`, "How a player is valued".

A next match Jornada Perfecta marks `finished` SHALL NOT count as another
game: his number is kept as the round's. Jornada Perfecta recomputes its
numbers overnight once a club's game is played (`predict[].updated_at`) but
keeps naming that game as `nextMatch` until the round closes. On Monday 14/12,
with Jornada 16 still in play, every player in the squad had `nextMatch` on
his played J16 game and a number recomputed at 02:12 for J17 — the one the
Automanager showed — and the lineup threw all of them away for Oráculo alone.
Nor SHALL such a player count when placing Jornada Perfecta on a round: a
played game says nothing about which round its numbers are for.

#### Scenario: a round weekend, the club's game already played
- **WHEN** Jornada Perfecta's `nextMatch` for a player is a game marked
  `finished` **THEN** his number is kept for the round's game, not replaced
  by Oráculo's, and he counts for no round in `jp_share`
- **WHEN** it is a game still to play against another club **THEN** Oráculo's
  number for the round's game replaces it, as before
- *Verifies:* `test_a_finished_next_match_means_jps_number_is_for_the_game_after`,
  `test_a_pending_next_match_for_another_game_still_gives_way_to_oraculo`,
  `test_finished_next_matches_place_jp_on_no_round`

When some of the round's games are played in another week, or a starter has
no game in it, the lineup message SHALL say so in one line: how many of the
eleven play their game later, how many are valued on another game's numbers,
how many have no game. A round in play, when Jornada Perfecta still answers
for the game a club has yet to play, adds nothing. The projection ledger captures the same valuation. An unreadable
calendar leaves the rows as they are. Every other table (market, offers,
trader, clauses) keeps valuing a player on his next game.

#### Scenario: a matchday brought forward
- **WHEN** two games of a later matchday are played midweek **THEN** the tick
  is due half an hour before the first of them, for that round
- **WHEN** the target round is read **THEN** every club of the matchday has its
  game, also the ones played months later, and Jornada Perfecta is placed on
  the round its fixtures belong to
- **WHEN** a club has no game in the round **THEN** its players score 0 in the
  search
- **WHEN** Jornada Perfecta's number is for another game **THEN** Oráculo's
  number for the round's game replaces it, or it is kept and marked when there
  is none; a number for the round's own game is left alone
- **WHEN** a stand-in for a game months away meets a real number for this
  week's game **THEN** the stand-in is capped by season output and weighted
  down, and the real number is never below that player's own stand-in value;
  **WHEN** every game of the round is in one week **THEN** no number
  changes
- **WHEN** the round is split **THEN** the message says how many of the eleven
  play later and how many are valued on another game; an ordinary round, or
  one targeted while the previous is in play, adds nothing; a starter with no
  game is named
- **WHEN** the next round continues a matchday whose first game is already
  played **THEN** the eleven is valued for the round after it, with no
  split-round line
- **WHEN** the calendar cannot be read **THEN** the pick goes ahead on each
  player's next game
- *Verifies:* `test_an_advanced_game_is_the_deadline_of_its_own_round`,
  `test_a_round_whose_first_game_is_played_is_skipped_for_the_one_after`,
  `test_the_note_stays_quiet_once_the_eleven_lands_on_the_round_after`,
  `test_the_matchday_number_is_read_from_the_round_name`,
  `test_every_club_of_the_round_has_its_game_from_the_round_read_by_id`,
  `test_the_target_round_is_read_whole_and_jp_is_placed_on_the_round_after`,
  `test_an_ordinary_round_is_both_the_target_and_jps`,
  `test_an_unreadable_calendar_is_no_rounds_not_an_error`,
  `test_a_club_with_no_game_in_the_round_scores_nothing_in_the_search`,
  `test_jps_number_for_another_game_gives_way_to_oraculos_for_the_rounds_game`,
  `test_a_number_for_another_game_is_kept_and_marked_when_nobody_has_the_rounds`,
  `test_a_number_for_the_rounds_own_game_is_left_alone`,
  `test_a_stand_in_for_a_game_months_away_does_not_beat_tonights_number_on_points`,
  `test_a_good_number_for_tonight_is_kept_above_the_stand_in_floor`,
  `test_a_round_in_play_keeps_every_number_as_it_is`,
  `test_rows_are_untouched_without_the_calendar`,
  `test_the_message_warns_of_a_split_round_and_is_silent_on_an_ordinary_one`,
  `test_a_round_in_play_does_not_read_as_a_split_one`,
  `test_a_starter_with_no_game_in_the_round_is_named_in_the_message`,
  `test_the_pick_values_the_squad_for_the_round_it_lands_on_and_says_so`

---

### Requirement: The search has a ceiling, and abandoning it is not "no lineup"

`_try_fill` is memoised exhaustive backtracking. `_trim_pool_by_position`
saturates the candidate pool around 17 players, so a `MAX_SQUAD_SIZE` (25)
squad and a 30-man one cost the same — but that is a property of the current
trimming, not a guarantee, and the cost of being wrong is not a slow request:
the service runs 512Mi at concurrency 10, and the cache holds one entry per
state (~260 B), so several pathological searches at once is an OOM kill that
takes the container down rather than the request.

- The cache SHALL key on a **bitmask** of remaining players, not a set of
  ids. `MAX_SQUAD_SIZE` is what makes this possible — 25 players is 25 bits —
  and it is the difference between 728 bytes per key and 28. With one key per
  state that choice *is* the memory profile: 321 B per state rather than 1370.
- The cache value SHALL be the chosen player and the score, never the
  sub-assignment; the eleven is rebuilt afterwards by walking the chain.
- The search SHALL count states per formation and abort at
  `_MAX_SEARCH_NODES`, calibrated 3.5x above the worst single formation
  observed across generated maximum-size squads (42,921 states, 13 MB).
- **WHEN** one formation aborts **THEN** the other thirteen SHALL still be
  searched, and a warning logged naming the formation and squad size. The
  eleven returned is worse than the optimum only if the optimum lived in the
  shape that was dropped.
- **WHEN** every formation aborts **THEN** `LineupSearchExhausted` SHALL be
  raised rather than `None` returned. `None` means "this squad cannot field a
  legal eleven", which `/ofertas` turns into a flat RECHAZAR; a search that
  was abandoned is a different fact and must not arrive wearing the same
  clothes.

Per-player reads (`_sf`, `_positions`, `_fallback_rate`, `_back_bias_one`) are
tabled once per `_try_fill` call and the score accumulated incrementally
through the cache. Those tables SHALL NOT be hoisted above the promotion-cap
loop in `_solve`: `_demote_surplus_promotions` flips `_promotion_capped`
between passes and `_sf` reads it, so a table built once per `pick_lineup`
would score demoted players with their pre-demotion projection and pick a
different eleven.

### Requirement: the lineup messages say where the season is

`/preview` and `/alinear` SHALL open with the current round, how many of its
games are played, whether it is still open, the next round's first kickoff and
the moment clauses freeze for it. The state SHALL come from Biwenger's own
round payload, not be inferred from Jornada Perfecta.

**The next round is not the next number.** 2026/27 interleaves postponed
rounds — with Jornada 3 active the next to be played is Jornada 6, and Jornada
4 follows it. The implementation SHALL take Biwenger's `next` and never derive
the next round from the round number or from the order of `season.rounds[]`,
which is not chronological.

Clauses freeze 24 h before that kickoff, so the deadline is what makes the
line actionable: until it passes a player can still be taken. Once it has
passed the line SHALL say the clauses are frozen, not that they will be.
(Cash has to be positive at the kickoff itself — Biwenger's own rule,
`docs/technical/backend/biwenger-official-rules.md`.)

The read SHALL be best-effort — a failure drops the line and leaves the
message otherwise intact, because losing a lineup because the calendar was
unreachable is the wrong trade.

#### Scenario: the header and its absence
- **WHEN** the round has unplayed games **THEN** it reads as open, with the
  played/total count
- **WHEN** the next round's games carry several kickoffs **THEN** the earliest
  is the one the freeze is measured from
- **WHEN** the payload is missing or partial **THEN** no line is rendered and
  nothing raises
- **WHEN** the freeze has already passed **THEN** the line reads "congeladas
  desde", without the "hasta entonces"
- **WHEN** some of the round's unplayed games come after the next round has
  started **THEN** they count as postponed: the line reads "N aplazados al
  dd/mm" with the earliest of them, and the round is not "en juego" when every
  unplayed game is postponed
- **WHEN** the next round is a later part of its matchday (`part` above 1 in
  `season.rounds`) **THEN** the "Siguiente" line says it scores with the
  eleven already set; its kick-off still dates the clause freeze
- *Verifies:* `test_an_open_round_is_read_from_its_games_not_assumed`,
  `test_a_next_round_that_continues_an_earlier_matchday_says_its_eleven_is_set`,
  `test_an_ordinary_next_round_is_not_marked`,
  `test_a_split_round_says_how_many_games_wait_and_until_when`,
  `test_a_finished_round_is_not_open`,
  `test_the_next_round_is_not_the_next_number`,
  `test_the_clause_deadline_is_a_day_before_the_first_kickoff`,
  `test_the_earliest_kickoff_wins_when_the_round_has_several`,
  `test_a_partial_payload_yields_an_empty_context_not_a_crash`,
  `test_no_context_renders_no_line`,
  `test_the_line_names_the_round_the_next_one_and_the_freeze`,
  `test_a_freeze_already_past_reads_as_frozen`

### Requirement: the preview compares, it does not just propose

`/preview` SHALL report the difference between the lineup saved on Biwenger
and the optimal one, not the optimal one alone. It SHALL state one of three
outcomes: identical ("nada que aportar"), different (who is in, who is out,
whether the formation or captain changed, and the cost in projected points),
or **not comparable** with the reason — nothing saved, unfilled slots, a
player sold since it was set, or an eleven no formation fits.

A delta of **zero** on a different eleven SHALL be reported rather than
suppressed: it means the swap is free, which is an answer.

The **bench is part of the comparison and not part of the delta**. A saved
lineup whose eleven matches but whose bench differs, or has unfilled slots,
SHALL NOT be reported as identical — it was, and the preview called a lineup
with a hole in its bench optimal. `total_sf` is the starters' score alone
(`_pick_reserves` runs after the search and scores nothing), so the difference
SHALL be stated on its own line saying it gains no points but leaves an absent
starter without cover. Folding an invented number into the delta is the thing
to avoid.

A player who moves **between** the eleven and the bench SHALL be reported
once. The eleven's line already names him; repeating the mirror image below
reads as a contradiction ("Sale: Rioja" from the eleven, "Entra: Rioja" to the
bench) and made the counts disagree — one message claimed two empty slots
while listing three arrivals. The bench lines SHALL carry only bench-only
churn, and the empty-slot count SHALL be the number of bench slots the optimum
fills that the saved lineup does not.

The saved eleven SHALL be scored by putting it back through the solver, and
through `xi_snapshot` rather than `pick_lineup`. Summing `_sf()` over it is
wrong — `_sf` reads `_promotion_capped`, which `_solve` flips between passes,
so a total taken outside the search is not in the same units as
`result["total_sf"]`. And `pick_lineup` writes to `provider_watch`, which
reports what the providers sent that this code does not model; a
counterfactual must not bury a real observation.

A failed read SHALL degrade — the optimal eleven still goes out with a line
saying the comparison could not be made — and SHALL NOT synthesise a lineup
to compare against.

`/alinear` SHALL be untouched: an applied lineup and a proposed one must stay
impossible to confuse.

#### Scenario: the three outcomes and their cost
- **WHEN** the saved eleven, formation and captain match **THEN** the preview
  says there is nothing to add
- **WHEN** a starter was swapped **THEN** he is named out, his replacement in,
  and the delta is `optimal − saved`
- **WHEN** the two elevens score the same **THEN** the delta prints as zero
- **WHEN** only the formation, only the captain, or only the bench differs
  **THEN** it is not reported as identical
- **WHEN** the saved lineup has holes, a sold player, or none exists **THEN**
  the preview says why instead of printing a delta
- **WHEN** the read fails **THEN** the preview still renders
- *Verifies:* `test_an_identical_eleven_reports_nothing_to_add`,
  `test_a_swapped_starter_is_reported_in_and_out_with_its_cost`,
  `test_an_equivalent_eleven_reports_a_zero_delta`,
  `test_a_formation_change_alone_is_not_nothing_to_add`,
  `test_a_captain_change_alone_is_not_nothing_to_add`,
  `test_an_incomplete_saved_lineup_is_not_comparable`,
  `test_no_saved_lineup_is_not_comparable`,
  `test_a_sold_player_in_the_saved_lineup_is_not_comparable`,
  `test_a_failed_lineup_read_still_previews`,
  `test_the_comparison_does_not_write_to_provider_watch`,
  `test_applying_a_lineup_is_unchanged_by_the_preview_work`,
  `test_an_empty_bench_slot_is_not_nothing_to_add`,
  `test_the_message_says_the_bench_gains_no_points`,
  `test_a_different_bench_is_reported_in_and_out`,
  `test_a_player_moving_between_eleven_and_bench_is_reported_once`,
  `test_the_hole_count_matches_the_names_listed`

#### Scenario: the ceiling is driven, not just mocked
- **WHEN** the ceiling is lowered far enough **THEN** the real counter fires
  it, and the counter SHALL tick on cache misses only — states and cache
  entries being the same number is what makes the ceiling a memory bound
- *Verifies:* `test_the_counter_actually_fires_the_ceiling`,
  `test_the_counter_measures_cache_misses_only`

#### Scenario: a lineup failure does not cost the whole digest
- **WHEN** the lineup step raises inside `/digests/daily` **THEN** auto-bid
  and offers still run — the chain wraps each step
- *Verifies:* `test_the_digest_survives_an_exhausted_lineup_search`

#### Scenario: a maximum squad, and a pathological one
- **WHEN** a 25-man squad is solved **THEN** it completes, nowhere near the
  ceiling
- **WHEN** one formation exceeds the ceiling **THEN** a lineup still comes back
- **WHEN** all of them do **THEN** `LineupSearchExhausted`, and `/ofertas`
  reads it as an unavailable signal rather than a broken eleven
- *Verifies:* `test_the_ceiling_sits_well_above_a_maximum_squad`,
  `test_a_squad_at_the_league_maximum_still_solves`,
  `test_one_formation_hitting_the_ceiling_does_not_lose_the_lineup`,
  `test_every_formation_hitting_the_ceiling_is_not_reported_as_no_lineup`,
  `test_an_exhausted_search_leaves_offers_on_the_money_rules`

### Requirement: The eleven is picked on the projection everything else shows

`_sf` and `_fallback_rate` SHALL read `shown_score(row)` — the Oráculo blend
where the row carries one, the raw Jornada Perfecta rate otherwise. They are
the only two places in this module that read a projection at all; every other
decision derives from them.

This module is the last reader to move, deliberately: it applies a lineup
unattended every morning. Leaving it on the raw rate once every other surface
had moved would field an eleven that disagrees with the eleven the morning
photo recommends, with nothing on screen explaining the difference.

The guards SHALL keep running first. A blend cannot field a player who is
injured, sanctioned or has no fixture — `CANNOT_PLAY` and a `break` fixture
still return `_DOUBTFUL_SF` however good the second opinion is.

`LINEUP_SUB_STARTS_ABOVE` needs no recalibration. The conversion is a
percentile map **into JP units**, so a threshold expressed in those units
keeps its meaning and is applied to a better estimate, and the blend is
clamped to ±25% of the rate it came from. Comparing the promotion threshold
against the raw rate while ranking the squad on the blend would promote on one
basis and order on another.

#### Scenario: the blend reaches every decision the lineup makes
- **WHEN** a row carries a blended projection **THEN** `_sf` returns it
- **WHEN** an uncalled player's blend clears `LINEUP_SUB_STARTS_ABOVE` while
  his raw rate does not **THEN** he is promoted rather than floored
- **WHEN** two floored fallbacks are ranked **THEN** the tie-break reads the
  same blended number, so it cannot disagree with the ordering
- **WHEN** the player cannot play **THEN** the blend changes nothing
- *Verifies:* `test_sf_reads_the_blend_when_the_row_carries_one`,
  `test_the_promotion_threshold_reads_the_blend_too`,
  `test_fallback_ranking_reads_the_blend`,
  `test_an_injured_player_stays_at_zero_however_good_the_blend_is`

### Requirement: A played fixture is not a reason to move anybody

The lineup SHALL leave a player at his full projection when his match is
already over, exactly as if it had not been played.

Biwenger freezes the eleven when the matchday's **first** match kicks off, and
every edit after that applies to the following matchday or to a postponed
fixture. So from Saturday morning the daily run is not adjusting this
weekend's eleven at all — it is building next week's. Dropping a player
because his fixture is done would change nothing now, and would act on stale
information for the matchday it actually affects, where he has a fixture
again.

This was shipped the other way round and reverted the same day. The argument
for it rested on a rule about when Biwenger locks a player, stated from
memory rather than confirmed, and it missed the case where a settled player is
pushed out of the eleven and his banked points go with him. The repo's first
ground rule covers exactly this: never assert the behaviour of something
external without checking.

### Requirement: Captain by highest SF under the 3M price cap

`_pick_captain` SHALL choose the starter with the highest SF whose price is
**strictly below 3M** (`_CAPTAIN_MAX_PRICE = 3_000_000`) — Biwenger returns
HTTP 403 *"Captain over max MV: X > 3000000"* for any captain priced ≥ 3M. The
cap applies to the **cf.biwenger.com base price** (`row["price"]`), NOT the
per-league `owner.price`, which can be much lower — a player who looks cheap in
your league can still be rejected on his cf-base value. Starters with an
unknown (0) price are excluded — never gamble the captaincy on a market value
we can't see. When no starter qualifies it SHALL return `None` (caller PUTs
`captain=0`).

#### Scenario: cap, strictness, unknown price
- **WHEN** several starters qualify **THEN** the highest-SF under 3M wins
- **WHEN** a starter sits exactly at 3M **THEN** it is excluded (strict `<`)
- **WHEN** every starter is over the cap, or all prices are unknown
- **THEN** the result is `None`
- **WHEN** a price-0 starter has the highest SF but known options exist
- **THEN** it does not win
- *Verifies:* `test_pick_captain_picks_highest_sf_under_cap`,
  `test_pick_captain_cap_is_strict`,
  `test_pick_captain_returns_none_when_every_starter_over_cap`,
  `test_pick_captain_returns_none_when_all_prices_unknown`,
  `test_pick_captain_ignores_unknown_price_when_known_options_exist`

### Requirement: The captain is part of the eleven's value

The captain's points count twice, so the search SHALL value an eleven as its
projected total plus the projection of its best captain — a starter who passes
`captain_eligible` and whom the projection expects to play. The captain is not
chosen after the eleven is fixed: an eleven that fields a cheap captain can beat
one that projects a few points more and has nobody to captain.

When the squad holds at least one player who could captain and is expected to
play, the lineup SHALL NOT go out without a captain, even when fielding him
costs more than his captaincy brings back. A player who cannot play is never
forced into the eleven to captain it. Captain candidates come from the whole
squad, not from the per-line pool the search trims.

A captain's worth is `_captain_score`: his projection scaled by Oráculo's chance
of starting, but only when Oráculo covers every candidate (scaling the covered
ones alone would hand the armband to whoever it has not read). Among the
captains an eleven holds, those not below the squad's median points per game
(over at least `output_check.MIN_GAMES` games) are preferred (`Captaincy`): the
floor ranks captains, it never decides whether the eleven has one, and never
forces a player into the eleven.

`total_sf` stays the plain sum of the eleven's projections, for display and the
ledger; `captain_sf` is the captain's projection, and `value` the sum plus the
captain's worth. Two elevens are compared by `value`: the offers inbox's loss
for selling a player, the preview's delta and the clause rails' gain. Selling
the only captain costs his armband even when the eleven without him sums more;
a saved eleven that sums more but has no captain is not reported as better.

#### Scenario: captain in the objective
- **WHEN** a cheap forward projects a little less than the dear one he would
  replace **THEN** the eleven fields him and he captains
- **WHEN** any eligible player who plays exists **THEN** the lineup has a
  captain; **WHEN** the only eligible one cannot play **THEN** he is not forced in
- **WHEN** the cheap captain ranks below the trimmed pool **THEN** he is still found
- **WHEN** small squads are solved **THEN** the value matches a brute-force oracle
- **THEN** `total_sf` is the plain sum and `captain_sf` the captain's projection
- *Verifies:* `test_the_eleven_is_chosen_with_its_captain_counted`,
  `test_a_squad_with_an_eligible_player_who_plays_never_goes_without_a_captain`,
  `test_a_captain_who_cannot_play_is_never_forced_into_the_eleven`,
  `test_a_cheap_captain_outside_the_trimmed_pool_is_still_found`,
  `test_the_captain_aware_search_matches_a_brute_force_oracle`,
  `test_total_sf_stays_the_plain_sum_and_the_captain_is_reported_apart`
- **WHEN** two captains differ in their chance of starting **THEN** the surer
  one can win on a lower projection
- **WHEN** a candidate scores below the squad's median output **THEN** another
  is preferred; **WHEN** he is the only one **THEN** he still captains
- **WHEN** a starter under the median and a bench player above it could
  captain **THEN** the starter captains; the bench player is not forced in
- **WHEN** Oráculo covers only some candidates **THEN** nobody is scaled
- **WHEN** elevens are compared **THEN** `value` is subtracted, captain included
- *Verifies:* `test_the_captain_is_weighed_by_his_chance_of_starting`,
  `test_a_captain_below_the_squad_s_median_output_is_passed_over`,
  `test_the_output_floor_never_leaves_the_lineup_without_a_captain`,
  `test_the_output_floor_prefers_a_captain_but_never_forces_a_weak_one_in`,
  `test_the_chance_of_starting_weighs_only_when_every_candidate_has_one`,
  `test_the_eleven_s_value_counts_its_captain`,
  `test_selling_the_only_captain_costs_the_eleven_his_armband`,
  `test_the_preview_delta_is_never_negative_against_a_captainless_eleven`

### Requirement: Message rendering

`format_lineup_message` SHALL render the lineup, omitting the © captain marker
and showing a no-captain warning when no captain was picked.

A player on one of Oráculo's lists SHALL carry ⭐ and the lists' short names
in the message (`⭐ def·cap`), starter or substitute. Shown, not weighed: the list bonus stays as it is until the
projection ledger, which now records the lists and the whole squad's points,
says how much a star is worth.

The applied lineup SHALL reach Telegram as a rich message
(`format_lineup_rich`): the round header, then the eleven as a compact table of
position, player and SF with the total under it, the bench as a second table,
and the warnings as paragraphs. Three columns fit a phone's width; seven did
not. `format_lineup_message` is its fallback when Telegram refuses the rich
one, and the text of the preview.

#### Scenario: no captain
- **WHEN** captain is `None`
- **THEN** the message omits © and shows the warning
- *Verifies:* `test_format_lineup_message_renders_no_captain_warning`,
  `test_the_rich_lineup_keeps_the_no_captain_warning`

#### Scenario: the lineup as tables
- **WHEN** a lineup is applied **THEN** the eleven and the bench are two
  tables, the header and the notes paragraphs, names escaped
- *Verifies:* `test_the_rich_lineup_is_a_table_of_the_eleven_and_one_of_the_bench`

#### Scenario: a star is shown
- **WHEN** a player in the message is on an Oráculo list **THEN** his line
  ends in ⭐; others do not
- *Verifies:* `test_the_lineup_message_stars_whoever_is_on_an_oraculo_list`

### Requirement: cf-base pricing

`build_squad_rows` SHALL keep `row["price"]` as the cf.biwenger.com base price,
ignoring any `owner` price block (present or absent) — the same value auto-bid
and offers reason over.

#### Scenario: price source
- **WHEN** a squad entry has, or lacks, an `owner` block
- **THEN** `row["price"]` stays the cf-base price
- *Verifies:* `test_build_squad_rows_keeps_cf_base_price_ignoring_owner`,
  `test_build_squad_rows_keeps_cf_base_price_without_owner`

### Requirement: the formations the optimizer may field

`FORMATIONS` SHALL hold every formation Biwenger's own *Estrategia* picker
offers, and no others. The list is transcribed from the app: it is data the
code cannot derive, and a missing entry is an XI the optimizer will never
propose while nothing else notices. It was two short — `3-2-5` and `5-1-4` —
which also made `draft.composition_ok` reject a squad with a single midfielder
as unable to field a legal eleven.

#### Scenario: the set matches the app
- **WHEN** the fourteen labels Biwenger offers are compared against `FORMATIONS`
- **THEN** the sets are equal
- *Verifies:* `test_formations_match_biwengers_strategy_picker`

#### Scenario: every formation is fieldable
- **WHEN** any formation is read
- **THEN** it totals eleven with the keeper, and needs no more slots in one
  line than the candidate pool holds
- *Verifies:* `test_every_formation_fields_exactly_eleven`

### Requirement: the better gamble starts

When a slot can only go to players `_sf` has floored, `pick_lineup` SHALL
prefer the one with the higher underlying projection, and SHALL rank that
above the goal-bonus tiebreaker.

The floor collapses every uncalled player below the threshold to the same
`_UNCALLED_SF`, throwing away that one projects 316 and another 197. With the
scores equal the decision fell to the bias, which favours whoever gains a
bonus by dropping back — so a 197 who happened to be a forward beat a 316 who
did not, and the squad's most expensive player watched from the bench.

The two quantities are orders of magnitude apart: the bias is worth a point or
two of goal bonus, the gap between fallbacks is hundreds of projected points.
Ordering them the other way round is what produced the defect.

A player who **cannot play at all** contributes nothing to this ranking. An
injured 400 is not a better gamble than an uncalled 200 — nobody expects him
on the pitch, and ranking him first would field him.

#### Scenario: two fallbacks for one slot
- **WHEN** a slot can only be filled by players scoring the floor
- **THEN** the higher projection starts, even when the other gains bonus by
  dropping back
- *Verifies:* `test_between_two_fallbacks_the_better_projection_starts`,
  `test_the_projection_gap_outranks_the_bonus_it_could_gain`

#### Scenario: the unavailable are not gambles
- **WHEN** an injured player projects higher than an uncalled one
- **THEN** he still ranks last
- *Verifies:* `test_an_injured_player_is_never_the_better_gamble`

### Requirement: ties are broken by what playing out of position is worth

When two elevens project the same total SF, `_back_bias` SHALL decide between
them with the **difference in the goal bonus** for each player moved from his
natural position. The bonus is the one the reglamento publishes in art. 2.2
and Anexo I — `GOAL_BONUS = {POR 6, DEF 5, MED 4, DEL 3}` — and SHALL be kept
equal to it rather than tuned.

It was carried as `{POR 10, DEF 7, MED 5, DEL 4}` for a year, from no
published table, and every lineup tie was decided with it. The argument that
magnitudes split a tie the direction could not rested entirely on those
numbers: the real ladder is evenly spaced at one point per line, so a swap
moving one player back and another forward nets to **zero**, and the two
candidate elevens that motivated the change are genuinely worth the same.

Deltas rather than the slots' own bonuses: summing those would score the
*formation* instead of the placement, and would always prefer five defenders
even with nobody out of position.

Where the bias also ties, `_displacements` SHALL break it in favour of the
eleven that **moves fewer players**. Each displacement is a bet that the goal
bonus decides the round, and at equal expectation the eleven placing fewer of
them carries less of that risk. Without it the tie falls through to the order
of `FORMATIONS`, a list transcribed from the app in no meaningful order, which
is the defect this whole chain exists to prevent.

**Known simplification.** The goal bonus is a proxy for everything the annex
pays by position, and it is not the whole of it: a clean sheet is worth +2 to a
keeper and +1 to a defender, and an assist 3 and 2 against a midfielder's 1. So
pushing a defender into midfield costs more than the 1 point scored here.
Modelling it properly needs a per-match clean-sheet probability, which no
provider on these paths supplies, and inventing weights instead is what
produced the 10/7/5/4 in the first place. The shortfall can only bite on a
tie, since the projection outranks the bias.

#### Scenario: what a move is worth
- **WHEN** a forward fills a midfield slot **THEN** it is worth +1
- **WHEN** a defender is pushed into midfield **THEN** it costs -1
- **WHEN** the bias ties too **THEN** the eleven that moves fewer players wins
- **WHEN** a player fills his own position **THEN** it is worth nothing
- *Verifies:* `test_playing_a_forward_in_midfield_is_worth_one_bonus_point`,
  `test_pushing_a_defender_into_midfield_costs_one`,
  `test_a_player_in_his_own_position_is_worth_nothing_either_way`

#### Scenario: the elevens that used to tie
- **WHEN** one eleven moves only a forward back and the other also pushes a
  defender forward to make room
- **THEN** the first is strictly better, and no list order is consulted
- *Verifies:* `test_the_two_candidate_elevens_tie_on_bias_and_split_on_moves`

### Requirement: a full bench beats an empty slot

`_pick_reserves` SHALL fill every bench slot the squad can fill, drawing from
the **whole squad** rather than the trimmed starter pool, and SHALL NOT exclude
a player for being injured, suspended, unlisted or without data.

It SHALL fill as many slots as the squad can before choosing who fills them:
a player who covers two lines is kept for the slot only he can fill when
another substitute can take the first. On 26/11 Moleiro (MED/DEL) took the
midfield slot and left the forward one empty, with Amatucci (MED) free for
midfield. With no such conflict each slot, in Biwenger's order, takes its best
substitute as before.

An empty slot scores -4; a player who does not play scores 0. Excluding the
doubtful therefore costs points it cannot win back — and a postponed fixture or
a late recovery turns the excluded player into points.

The slot SHALL go to the substitute most likely to be worth something:
highest `_sf`, then the projection behind a floored score, then how many
positions he covers.

Sorting on `_sf` alone left the bench deciding ties by squad order. On a real
squad a doubtful forward projecting 63 took the place of a fit one projecting
197 — both floored to `_UNCALLED_SF`, and the wrong one was first in the list.
Versatility comes last because Biwenger's auto-substitution replaces a starter
with a bench player who covers that position, so a DEL/MED reaches two lines
where a MED-only reaches one.

#### Scenario: two floored substitutes for one slot
- **WHEN** a bench slot can only go to players scoring the floor
- **THEN** the higher projection takes it, and a doubtful one does not
- **WHEN** they also project the same **THEN** the one covering more
  positions takes it
- **WHEN** a substitute is expected to play at all **THEN** he outranks both
- *Verifies:* `test_the_bench_prefers_the_substitute_most_likely_to_be_worth_something`,
  `test_a_versatile_substitute_covers_more_than_a_narrow_one`,
  `test_the_bench_never_outranks_a_player_who_is_actually_playing`

#### Scenario: a versatile substitute and the slot only he can fill
- **WHEN** the best midfield substitute is the only one who can play forward
  and another midfielder is free **THEN** he takes the forward slot and the
  other midfielder the midfield one
- **WHEN** no slot is left empty either way **THEN** each slot takes its best
  substitute
- *Verifies:* `test_a_versatile_substitute_is_kept_for_the_slot_only_he_can_fill`,
  `test_without_a_conflict_each_slot_still_takes_its_best_substitute`

#### Scenario: doubtful players still sit on the bench
- **WHEN** the squad contains injured or unlisted players and bench slots remain
- **THEN** they are benched rather than left out
- *Verifies:* `test_an_injured_player_fills_a_bench_slot_rather_than_leaving_it_empty`,
  `test_the_bench_is_drawn_from_the_whole_squad_not_the_trimmed_pool`,
  `test_a_projected_substitute_is_available_not_out`

### Requirement: the captain must be someone the provider expects to play

`_pick_captain` SHALL exclude any starter Jornada Perfecta left out of its
projected XI, even one `LINEUP_SUB_STARTS_ABOVE` promoted into the eleven, and
SHALL return `None` rather than hand the armband to one.

Starting such a player is a bet with the bench as insurance. Captaining him
doubles the bet and has none — Biwenger's auto-substitution replaces a starter,
never the captaincy. The flat penalty made this impossible by accident; the
threshold made it reachable for exactly the profile the 3M cap otherwise
selects for, a cheap player with a high projection.

#### Scenario: a promoted substitute is passed over
- **WHEN** an uncalled starter under the cap outranks every called one
- **THEN** the armband goes to the best called starter instead
- *Verifies:* `test_a_promoted_substitute_never_gets_the_armband`

#### Scenario: nobody eligible
- **WHEN** every affordable starter was left out of JP's XI
- **THEN** no captain is picked
- *Verifies:* `test_no_captain_at_all_beats_an_uncalled_one`

### Requirement: a projected substitute strong enough to start, starts

`_sf` SHALL return the full projection for a player Jornada Perfecta leaves out
of its projected XI when that projection exceeds `LINEUP_SUB_STARTS_ABOVE`
(350 by default, tunable by environment variable). Below it he keeps the flat
`_UNCALLED_SF`, ranked under everyone certain to play and still ahead of an
empty slot.

JP **predicts** the eleven, it does not report it. The flat penalty treated the
prediction as fact and threw the projection away: on 2026-08-09 Dani Olmo (659,
the squad's best) and Danjuma (369) both scored 1, so the tie between them
broke arbitrarily — Danjuma started and Olmo was benched behind a 228 starter.

The threshold is a judgement, not a measurement: nothing yet records how often
JP's predicted XI is right. It sits in config so it can move without a deploy.

#### Scenario: a substitute above the threshold
- **WHEN** JP leaves out a player projecting above `LINEUP_SUB_STARTS_ABOVE`
- **THEN** he scores his full projection and competes for the XI
- *Verifies:* `test_a_strong_substitute_keeps_his_projection`,
  `test_the_squad_that_prompted_this_now_starts_its_best_player`

#### Scenario: a substitute below the threshold
- **WHEN** the projection does not clear it
- **THEN** he keeps the flat penalty, below anyone certain to play
- *Verifies:* `test_a_weak_substitute_still_ranks_below_everyone_playing`

#### Scenario: the threshold never resurrects the unavailable
- **WHEN** an injured, sanctioned or fixtureless player projects above it
- **THEN** he still scores zero — the rule lifts substitutes, not absentees
- *Verifies:* `test_an_unavailable_player_is_still_out_however_high_he_projects`

#### Scenario: retuned without a deploy
- **WHEN** `LINEUP_SUB_STARTS_ABOVE` changes
- **THEN** the same player crosses or fails the bar accordingly
- *Verifies:* `test_the_threshold_is_tunable_without_a_deploy`

#### Scenario: every surface tells the same story about a promoted player
- **WHEN** a player above the threshold is started despite JP leaving him out
- **THEN** the squad image does not mark him unavailable
- *Verifies:* `test_a_promoted_substitute_is_not_painted_red`

#### Scenario: the message distinguishes a promotion from a hole-filler
- **WHEN** the XI contains both an uncalled player above the threshold and one
  below it
- **THEN** the promoted player is reported as chosen on projection, and only
  the other carries the "better 0 points than an empty slot" warning
- *Verifies:* `test_format_lineup_message_separates_promoted_from_hole_fillers`

### Requirement: one promoted substitute per line, never two

`pick_lineup` SHALL promote at most **one** player per position line, keeping
the highest projection in each and returning every other candidate in that line
to the flat `_UNCALLED_SF`.

Biwenger's auto-substitution replaces at most one absent starter per position.
A second promoted substitute in the same line therefore starts with no
insurance: if both bets are wrong, only one is covered. Nothing bounded this —
three uncalled midfielders above the threshold and three certain ones below
could all start behind a single midfield bench slot.

The cap is not a filter. A capped player keeps `_UNCALLED_SF` (1), still beats
an empty slot, and still starts when his line has nobody certain — where he is
reported under the existing "sin estar convocados" warning, which is the truth:
he is there because nothing better exists.

The line that counts is the one a player is **assigned** to, not his primary —
a promoted defender who also covers midfield spends a midfield bench slot. That
is only knowable once the XI exists, so the search runs to a fixpoint: solve,
demote any surplus promotion, solve again. Each pass demotes at least one player
and never restores one, so it terminates in at most one pass per promotion.

Capping on primary position alone would miss exactly this case, and capping a
multi-position player against every line he could cover would demote players who
would have been assigned elsewhere.

#### Scenario: two candidates in one line
- **WHEN** two uncalled players in the same line both clear the threshold
- **THEN** only the higher projection keeps it; the other drops below anyone
  certain to play
- *Verifies:* `test_only_the_top_promotion_in_a_line_keeps_his_projection`

#### Scenario: the cap is per line, not per XI
- **WHEN** two lines each hold a promoted candidate
- **THEN** both are promoted — the exposure is per position, so the limit is too
- *Verifies:* `test_promotions_in_different_lines_are_both_kept`

#### Scenario: a capped player with no alternative still plays
- **WHEN** a capped player's line has no certain starter to fall back on
- **THEN** he starts anyway, ahead of the empty slot and its -4
- *Verifies:* `test_a_capped_player_still_starts_when_his_line_has_no_certain_alternative`

#### Scenario: a multi-position promotion cannot smuggle in a second bet
- **WHEN** a promoted player whose own line is full of stronger certain
  starters is assigned to a second line that already holds a promotion
- **THEN** one of the two is demoted — the limit follows the assignment, not
  the primary position
- *Verifies:* `test_the_cap_holds_for_the_line_a_player_is_actually_assigned_to`

#### Scenario: the mark never outlives the call that set it
- **WHEN** `pick_lineup` runs twice on the same row dicts
- **THEN** the second run decides from scratch — a mark from the first can
  neither survive nor accumulate
- *Verifies:* `test_the_promotion_mark_is_not_stale_across_calls`

### Requirement: notice what the providers send that this code does not model

`provider_watch.observe` SHALL run before any lineup decision and SHALL log —
never raise, never decide — when Biwenger or Jornada Perfecta send a value
outside what has been observed.

A player Jornada Perfecta does not carry at all SHALL be named too. The
module skipped that row entirely, which is the one case it was best placed to
catch: such a player scores zero and is fielded unseen, and when it took the
league value ranking down nothing in the logs could name him — the state had
healed by the time anyone looked.

The tracked sets are named for what has been **seen in the wild**, not for what
the code handles. `break` is handled by `_sf` and has never appeared in 533
players; its first sighting must still be reported, because that sighting is
the only thing that can confirm what the branch is for.

Three defects in August 2026 shared one shape — the code holding a rule the
game does not have — and each was found months late by someone happening to
notice. This exists so the next one is dated instead.

#### Scenario: an unmodelled player status
- **WHEN** Jornada Perfecta reports a status outside the six observed
- **THEN** it is logged with the player, and the lineup is unaffected
- *Verifies:* `test_an_unknown_jp_status_is_logged`,
  `test_a_known_jp_status_is_silent`

#### Scenario: the first fixture status that is not `pending`
- **WHEN** a player's `nextMatch.status` is anything else, `break` included
- **THEN** it is logged as never seen before
- *Verifies:* `test_the_first_break_fixture_is_logged`

#### Scenario: the two providers disagree on whether a player can be fielded
- **WHEN** Jornada Perfecta and Biwenger differ on availability
- **THEN** both statuses and Biwenger's note are logged, and Jornada Perfecta
  still decides — the evidence is collected, not acted on
- *Verifies:* `test_providers_disagreeing_on_availability_is_logged`,
  `test_providers_agreeing_is_silent`

#### Scenario: a player the provider does not carry at all
- **WHEN** Jornada Perfecta has no entry for a squad player
- **THEN** he is named in the log — the sets above watch for values a
  provider sends, and this is the provider not sending the player
- *Verifies:* `test_a_player_jornada_perfecta_does_not_carry_is_logged`,
  `test_a_matched_player_is_not_reported_as_missing`

#### Scenario: the observer itself fails
- **WHEN** `observe` raises for any reason
- **THEN** it is swallowed and logged; an observer that can break the lineup it
  watches is worse than none
- *Verifies:* `test_the_watcher_never_breaks_a_lineup`
