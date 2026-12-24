# Capability: projection-ledger

The record of what was projected and what happened: every round, the eleven
the Oráculo blend picked beside the eleven Jornada Perfecta alone would have
picked, both captured before the round kicks off, then the real points once
Biwenger calls the round finished. It answers whether the blend beats Jornada
Perfecta alone, and holds the league-wide data for the open measurements in
`PENDING.md` (what the squad is made of, the opponent effect).

How to read its output, and the ways it is easy to misread:
`docs/technical/backend/projection-ledger.md`.

- **Source:** `packages/biwenger_tools/api/logic/projection_ledger.py` (pure),
  `projection_ledger_capture.py`, `projection_ledger_store.py`,
  `real_points.py`, `opponent_effect.py`, `squad_gap.py`,
  `oraculo_backtest.py`, `eleven.py` (pure);
  `packages/biwenger_tools/scripts/projections/report.py`,
  `opponent_effect.py`, `repair_matchday.py`, `squad_gap.py`,
  `oraculo_backtest.py`, `coverage.py`, `backfill_league.py`
- **Verified by:** `packages/biwenger_tools/api/tests/test_projection_ledger.py`,
  `test_projection_ledger_capture.py`, `test_projection_ledger_store.py`,
  `test_real_points.py`, `test_opponent_effect.py`, `test_squad_gap.py`,
  `test_oraculo_backtest.py`, `test_eleven.py`, `test_custom_prediction.py`;
  `packages/biwenger_tools/sdk/tests/test_oraculo.py`

---

### Requirement: The projection is captured for the round the pick lands on, never after it kicks off

`target_round` SHALL return the current round while its first kick-off is
still ahead, the next round once the current one has kicked off, and `None`
when neither kick-off is confirmed in the future or the payload is malformed.
A capture with no target SHALL write nothing: a stale silence beats a snapshot
that overwrites a round already under way.

The capture SHALL write for `lineup_round`: `target_round`'s round read by id,
unless its first game has already kicked off. Such a round continues a matchday
begun earlier, scored by the eleven frozen then, so the capture SHALL go to the
round after it (its `next`), or write nothing when that round's kick-off is not
confirmed ahead.

#### Scenario: which round
- **WHEN** the current round has not kicked off **THEN** it is the target
- **WHEN** it has kicked off and the next has not **THEN** the next is
- **WHEN** neither has games, both are in the past, or the payload is not a
  round **THEN** there is no target
- *Verifies:* `test_target_round_is_the_current_one_before_its_kickoff`,
  `test_target_round_is_next_once_the_current_one_has_kicked_off`,
  `test_target_round_is_none_when_neither_kickoff_is_confirmed`,
  `test_target_round_is_none_once_both_are_in_the_past`,
  `test_target_round_survives_a_malformed_payload`

#### Scenario: a round continuing a matchday already begun
- **WHEN** the target read by id has a game already played **THEN** the round
  after it is captured, or nothing when its kick-off is not confirmed
- *Verifies:* `test_lineup_round_is_the_target_read_whole_when_it_has_not_started`,
  `test_lineup_round_skips_a_round_continuing_a_matchday_already_begun`,
  `test_lineup_round_is_none_when_the_round_after_cannot_be_confirmed`,
  `test_lineup_round_is_none_without_a_target`

### Requirement: The snapshot holds both elevens and every provider number

`build_snapshot` SHALL solve the lineup twice, on the blend and with the blend
stripped, and store both elevens, whether they differ and how. Stripping the
blend SHALL keep a row's `round_value`: the number the round itself set when
Jornada Perfecta's is for another game (Oráculo's for this week's game, or the
stand-in). That is not the blend, and dropping it would grade the stand-in rule
as the blend. Per player it SHALL store Jornada Perfecta's SF, Oráculo's
points, chance and the lists the player was on, the blend, `round_source`,
`no_round_game`, his price, Jornada Perfecta's status and whether it has him in
its eleven (`jp_in_lineup`), and his Biwenger slug, so a player who later leaves
the catalogue can still be read. A squad with no legal eleven SHALL still
produce a snapshot.

#### Scenario: the two elevens and the numbers behind them
- **WHEN** the blend swaps a player **THEN** the snapshot says the elevens
  differ and names who is only in each
- **WHEN** nothing moves **THEN** it says they agree
- **WHEN** a player is on Oráculo lists **THEN** the lists are stored
- *Verifies:* `test_the_snapshot_reports_two_elevens_that_actually_differ`,
  `test_the_snapshot_says_so_when_the_two_elevens_agree`,
  `test_the_snapshot_carries_every_provider_number_per_player`,
  `test_the_snapshot_survives_a_squad_with_no_legal_eleven`,
  `test_the_snapshot_keeps_the_oraculo_lists_each_player_was_on`,
  `test_jp_alone_keeps_the_round_s_own_number_and_drops_only_the_blend`,
  `test_jps_number_for_another_game_gives_way_to_oraculos_for_the_rounds_game`,
  `test_the_capture_keeps_each_player_s_biwenger_slug`

### Requirement: The league halves are extras that never cost our own record

The capture SHALL add, each in its own guard so a failure leaves our own
projection stored:

- `league_projection`: every squad's projected eleven (total SF), from the
  same morning, keyed by team name, with `league_managers` mapping each name
  to the manager's id so a renamed team still joins its result. The squads
  that read fetched, with each player's price, clause, what was invested in
  it, when it can be paid, and what he cost and when, SHALL be kept for the day
  in `league_snapshots/{day}.squads`, keyed by manager id: they cost no extra
  request, and a rival's squad on a past day cannot be read later;
- `league_jp`: Jornada Perfecta's SF for **every player it projects** in the
  competition, keyed by the Biwenger id as a string. A player it does not
  project is left out, never stored as zero;
- `team_outlook`: each team's win, draw and loss chances, expected goals for
  and against, and clean-sheet chance (`exp(-goals_against)`) for the round
  the projection lands on, from Analítica Fantasy's calendar predictor
  (`packages/biwenger_tools/sdk/oraculo.py`, `fetch_team_outlook`). The matchday is the
  number in the round's name, so "Jornada 8 (aplazada)" keeps matchday 8; a round
  with no rows has the key left out. Team names are the site's;
- `oraculo_scales`: for every player Oráculo projects both on its predictions
  page and in its API lists for the same fixture, both numbers and his
  `chance`, keyed by Oráculo's slug. The two disagree by more than a constant
  and the blend reads the page;
- `league_oraculo`: for **every Biwenger player on Oráculo's predictions
  page**, its points in the page's scale (`page`), the all-player route's
  number for the same fixture (`all`), his `chance` and the day of the
  fixture, keyed by the Biwenger id as a string, from the hour's cached reads.
  Oráculo does not keep a past round's pre-match numbers, so a blend over the
  whole competition or a lineup gate on `chance` can only be graded from this;
- `oraculo_reads`: one line per capture of the round (when, hours to the
  first kick-off, players and how many had page points, all-player points and
  a chance), the newest 40. Oráculo fills in as the kick-off approaches, so a
  number means little without its hour;
- `first_read`: the round's earliest capture kept whole (`league_oraculo`,
  `league_jp`, its time and hours to kick-off). The document is replaced on
  every capture, so without it only the last read before kick-off would
  survive, and a decision taken days ahead could not be graded;
- `oraculo_fixtures`: each fixture of the lists response: day, teams,
  win/draw/win percentages, predicted score and each side's top players with
  their SofaScore points. No decision reads it.

`league_jp` exists because whether a fixture moves the projection can only be
measured on the whole competition; our own squad meets Barcelona a few times
a season. `team_outlook` exists so a captain or a defender chosen on the
chance his team wins or keeps a clean sheet can be graded before any rule
uses it (`PENDING.md`).

#### Scenario: the extras, and a failure in any
- **WHEN** the league reads work **THEN** the snapshot carries every squad's
  eleven and every projected player's SF
- **WHEN** either read raises **THEN** our own projection is still written,
  without that extra
- **WHEN** Jornada Perfecta has no projection for a player **THEN** he is
  absent from `league_jp`
- **WHEN** the calendar predictor is read **THEN** only the target round's
  fixtures are kept, played ones never, and every row has a clean-sheet chance
- **WHEN** Oráculo's page and API both carry a player for the same fixture
  **THEN** both numbers are kept; a pick for another fixture is not paired
- **WHEN** Oráculo's page carries a player **THEN** `league_oraculo` holds his
  points, chance and fixture day; a player it does not carry is absent
- **WHEN** a round is captured again **THEN** `oraculo_reads` gains a line and
  `first_read` stays the earliest capture, also when this capture's Oráculo
  read failed
- *Verifies:* `test_the_snapshot_carries_every_squads_projected_eleven`,
  `test_every_squad_read_for_the_projection_is_kept_for_the_day`,
  `test_league_squads_keeps_each_rival_s_players_with_clause_cost_and_lock`,
  `test_the_day_s_squads_and_its_cash_share_a_document_and_neither_erases_the_other`,
  `test_the_snapshot_carries_oraculo_for_every_player`,
  `test_a_failed_league_oraculo_read_still_writes_our_own_projection`,
  `test_league_oraculo_keeps_the_page_points_chance_and_fixture_day`,
  `test_league_oraculo_leaves_out_a_player_the_page_does_not_carry`,
  `test_each_capture_adds_its_read_and_keeps_the_rounds_first`,
  `test_a_failed_oraculo_read_keeps_the_rounds_earlier_reads`,
  `test_hours_to_kickoff_reads_the_target_round_current_or_next`,
  `test_an_oraculo_read_says_when_and_how_much_was_filled_in`,
  `test_the_first_read_of_a_round_is_kept_whole_and_later_ones_as_a_line`,
  `test_only_the_newest_reads_are_kept`,
  `test_the_snapshot_carries_the_fixtures_odds_and_top_players`,
  `test_a_failed_fixtures_read_still_writes_our_own_projection`,
  `test_oraculo_fixtures_keeps_odds_score_and_top_players`,
  `test_a_failed_league_read_still_writes_our_own_projection`,
  `test_the_snapshot_carries_jornada_perfectas_number_for_every_player`,
  `test_a_failed_league_jp_read_still_writes_our_own_projection`,
  `test_league_jp_keeps_every_projected_player_by_string_id`,
  `test_league_jp_leaves_out_a_player_jp_does_not_project`,
  `test_the_snapshot_carries_each_teams_outlook_for_its_round`,
  `test_a_postponed_round_keeps_its_matchday_s_outlook_and_none_is_left_out`,
  `test_a_failed_outlook_read_still_writes_our_own_projection`,
  `test_team_outlook_reads_each_upcoming_fixture_per_team`,
  `test_a_played_fixture_is_not_an_outlook`,
  `test_the_clean_sheet_is_derived_where_the_page_omits_it`,
  `test_team_outlook_is_fetched_once_an_hour`,
  `test_the_snapshot_carries_both_oraculo_scales`,
  `test_a_failed_oraculo_scales_read_still_writes_our_own_projection`,
  `test_oraculo_scales_pairs_the_page_and_the_api_for_one_fixture`,
  `test_oraculo_scales_ignores_a_pick_for_another_fixture`

### Requirement: One finished round is collected per run, oldest first, and never early

`next_round_to_collect` SHALL pick the oldest stored round Biwenger reports as
finished that has no `actual` key; the key's presence decides, not its
contents. A round Biwenger has not finished SHALL NOT be collected: under
*jornada única* it is not final until every match is played.

#### Scenario: the queue
- **WHEN** several rounds are pending **THEN** the oldest is next
- **WHEN** a pending round is not finished **THEN** nothing is collected
- **WHEN** nothing is pending **THEN** the answer is `None`, not an error
- *Verifies:* `test_the_oldest_round_without_an_outcome_is_next`,
  `test_a_round_biwenger_has_not_finished_is_not_collected`,
  `test_nothing_to_collect_is_not_an_error`

### Requirement: An outcome is the whole squad's real points, and a missing report refuses it

The outcome SHALL hold the league's own points (`personalizado`, rebuilt from
raw stats) for **the whole squad**, the eleven fielded with its captain, the
eleven's total with the captain doubled, each player's minutes
(`player_minutes`, so a bench zero reads as unplayed or played badly), and
what every manager scored
(`league_points`; one who fielded nothing is left out, not zeroed). If any
fielded player has no report for the round, the round SHALL be refused rather
than stored short: no report scores zero, the same number as a dreadful
afternoon.

#### Scenario: what is stored, and what refuses it
- **WHEN** a round is collected **THEN** bench players are scored too and
  the eleven's total doubles the captain
- **WHEN** a fielded player has no report **THEN** he is reported missing,
  while a real zero is not
- **WHEN** a keeper scores or assists **THEN** it is paid once, at its value
- *Verifies:* `test_a_finished_round_scores_the_whole_squad_not_only_the_eleven`,
  `test_xi_real_points_sums_and_doubles_the_captain`,
  `test_the_outcome_keeps_each_players_minutes`,
  `test_minutes_are_keyed_by_string_for_firestore_and_back`,
  `test_xi_real_points_treats_a_player_with_no_data_as_zero`,
  `test_extract_applied_lineup_finds_the_manager_by_id`,
  `test_extract_applied_lineup_drops_null_bench_slots`,
  `test_extract_applied_lineup_is_none_for_an_unknown_manager`,
  `test_the_league_round_is_read_for_every_manager_who_played`,
  `test_reports_for_round_keeps_only_the_matching_matchday`,
  `test_reports_for_round_is_empty_when_the_player_did_not_feature`,
  `test_reports_for_round_tolerates_a_report_with_no_round_at_all`,
  `test_personalizado_still_lives_here_and_still_scores_a_clean_sheet`,
  `test_a_fielded_player_with_no_report_is_not_a_zero`,
  `test_a_real_zero_is_not_reported_missing`,
  `test_a_player_whose_round_has_no_reports_is_missing_not_zero`,
  `test_counted_reports_make_a_real_zero_legible`,
  `test_a_keeper_s_goal_is_not_paid_twice`,
  `test_a_keeper_s_assist_is_still_worth_three`,
  `test_the_bonuses_are_counted_apart_from_the_base`

### Requirement: A matchday split across round ids is collected as one

Every round id whose name, before " (", matches another's SHALL be one
matchday (`matchday_ids`; a round the season does not list, or lists with no
name, is its own). A round SHALL be collected only once every id of its
matchday is finished. Each player SHALL be scored from his reports under any
id of the matchday. When another round of the same matchday already holds a
real outcome, the round SHALL be stored as `covered_by` it — no read, no
points — so the matchday is never graded or ranked twice, and a projection
captured for an id Biwenger never applied a lineup to is never graded. Every
outcome SHALL record the ids it was read over (`matchday`); when the holder's
`matchday` lacks the round (an id Biwenger added after the holder was
collected), the holder SHALL be read again over the whole matchday before the
round is covered, so its total does not miss the replayed game. A holder that
does not record its matchday is taken as read over its own round alone. When that second read lacks a report for
`REFUSAL_FINAL_AFTER`, the holder SHALL keep the total it had and the round be covered,
so the ones after it are still collected.

#### Scenario: J6, split three ways
- **WHEN** a postponed round is named after J6 **THEN** it belongs to J6's
  matchday, with every other id named alike
- **WHEN** any part of a matchday is unfinished **THEN** none of it is
  collected
- **WHEN** a fielded player's game was filed under the sibling id **THEN**
  he is scored from that report, not missing and not zero
- **WHEN** the matchday already has an outcome under another id **THEN** the
  round is stored as covered by it, with no player read
- *Verifies:* `test_a_postponed_round_belongs_to_its_matchday`,
  `test_a_round_the_season_does_not_list_is_its_own_matchday`,
  `test_a_matchday_is_finished_only_when_every_part_is`,
  `test_a_matchday_split_across_round_ids_reads_every_one`,
  `test_a_player_whose_game_was_postponed_is_scored_from_the_sibling_round`,
  `test_a_sibling_of_a_collected_matchday_is_covered_without_a_read`,
  `test_a_holder_read_before_its_matchday_grew_is_read_again_over_all_of_it`,
  `test_a_holder_that_cannot_be_read_again_blocks_the_ledger_for_a_week_at_most`,
  `test_a_holder_that_read_the_whole_matchday_covers_without_a_read`,
  `test_a_matchday_with_a_game_still_to_play_is_not_collected`,
  `test_a_collected_matchday_reads_every_part_of_it`

### Requirement: A refusal still standing a week after the first one is final

A round refused for missing reports SHALL be retried on later mornings, since
Biwenger can file a report a day or two late. The first refusal SHALL stamp
`refused_since` on the document; once that is at least `REFUSAL_FINAL_AFTER`
(7 days) old, the refusal SHALL be stored as the round's outcome: the reason, the ids with no report and
when — and **no points of any kind**, so no zero is ever stored for a fielded
player. Its presence keeps the round from being chosen again; grading and the
league ranking ignore it. A document with no readable `refused_since` SHALL be
retried, never given up on. The week counts from the first refusal, not from
the capture: a split matchday finishes weeks after it was captured (J8,
captured in October, last game on 10 December). A fielded player who has left
the catalogue SHALL be read by the slug stored at capture.

Retried for ever, such a round re-read about twenty players a day from the
window shared with the phone app.

Every run SHALL log what the capture and the collection did ("Projection
ledger ran.", results in `extra`), so a round that never collects is visible.
A preview (`/preview`, `dry_run`) captures the projection but collects no
round: the collection spends the rate-limited player route.

#### Scenario: given up after a week, retried before
- **WHEN** the first refusal is a week old **THEN** the refusal is stored
  with who was missing and no points, and the round is never read again
- **WHEN** a round is refused for the first time, however old its capture
  **THEN** `refused_since` is stamped and it is retried the next morning
- **WHEN** the first refusal is recent, or its date unreadable **THEN**
  nothing else is written and the round is retried the next morning
- **WHEN** a round holds a refused outcome **THEN** it is neither collected,
  graded nor ranked, and it survives the store's round trip unchanged
- *Verifies:* `test_a_refusal_is_final_once_it_has_stood_a_week`,
  `test_a_recent_refusal_is_retried`,
  `test_a_matchday_captured_long_ago_is_not_refused_on_its_first_missing_report`,
  `test_a_round_with_no_refusal_date_is_retried`,
  `test_the_first_refusal_starts_the_week_however_old_the_capture`,
  `test_the_first_refusal_is_stamped_without_touching_the_rest`,
  `test_a_player_gone_from_the_catalogue_is_read_by_the_slug_stored_at_capture`,
  `test_a_refused_outcome_names_who_was_missing_and_scores_nobody`,
  `test_a_refused_round_is_not_collected_again`,
  `test_a_refused_round_is_neither_graded_nor_ranked`,
  `test_a_round_refused_for_a_week_is_marked_and_never_read_again`,
  `test_a_fresh_refusal_writes_nothing_and_is_retried_tomorrow`,
  `test_a_refused_outcome_round_trips_unchanged`,
  `test_a_preview_captures_the_projection_but_collects_no_round`

### Requirement: Only rounds where the elevens differed are evidence, and a verdict needs enough of them

`grade` SHALL count only rounds with a projection, an outcome and two elevens
that differed. Rounds stored by the daily capture SHALL be scored from their
per-player points, and only when every player of both elevens has them. Below
`MIN_ROUNDS_FOR_VERDICT` differing rounds there SHALL be no verdict.

#### Scenario: what counts
- **WHEN** the elevens agreed, the outcome is missing or the round was
  backfilled **THEN** it is not compared
- **WHEN** a captured round has every player's points **THEN** both elevens
  are scored from them; when one is missing **THEN** it is not graded
- **WHEN** fewer than the threshold differ **THEN** there is no verdict and
  the shortfall is reported; at the threshold **THEN** a verdict appears
- *Verifies:* `test_rounds_where_the_elevens_agreed_are_not_evidence`,
  `test_a_round_with_no_outcome_yet_is_not_counted`,
  `test_a_backfilled_round_never_counts`,
  `test_a_round_stored_by_the_daily_capture_is_graded_from_its_player_points`,
  `test_a_round_missing_the_points_of_an_eleven_player_is_not_graded`,
  `test_too_few_disagreements_refuses_a_verdict`,
  `test_a_verdict_appears_once_there_is_enough_to_read`

### Requirement: The league ranking sets each squad's projected rank against its real one

`league_ranking` SHALL rank every squad by projected eleven and by real
points, side by side, and SHALL be empty unless a round holds both halves. It
SHALL join them by manager id through `league_managers` when the capture stored
it, so a renamed team still joins, and by name otherwise.

#### Scenario: projected second, finished last
- **WHEN** a round holds both halves **THEN** each squad carries both ranks
- **WHEN** either half is missing **THEN** the ranking is empty
- *Verifies:* `test_each_squads_projected_rank_is_set_against_its_real_rank`,
  `test_a_manager_who_renames_his_team_is_matched_by_id`,
  `test_a_round_without_both_halves_has_no_league_ranking`

### Requirement: One document per season and round, outcomes merged in

The store SHALL key documents by season and round, overwrite a projection for
the same key, set an outcome on an existing projection **replacing any earlier
outcome whole** (Firestore's `merge=True` merges nested maps, which once kept
old points beside a new `covered_by`), mark a backfilled outcome as having no
projection, and round-trip per-player points as integer keys.

#### Scenario: the store
- *Verifies:* `test_doc_id_keys_by_season_and_round`,
  `test_write_overwrites_last_seasons_snapshot_for_the_same_round`,
  `test_read_returns_none_for_a_round_never_written`,
  `test_write_actual_merges_into_an_existing_projection`,
  `test_write_backfill_marks_the_record_as_having_no_projection`,
  `test_list_all_reads_every_round_in_the_collection`,
  `test_player_points_survive_the_round_trip_as_integers`,
  `test_a_document_without_player_points_is_left_alone`,
  `test_a_rewritten_outcome_keeps_nothing_of_the_old_one`

### Requirement: Every manager's lineup is kept with the round

When a finished round's payload is read for its outcome, the ledger SHALL store
every manager's fielded lineup as `league_lineups` on the round's document:
formation, the ids fielded (empty slots dropped), the reserves with their empty
slots kept (the index is the line covered), captain, the round's points and
position, the standing's season points and position, `saved_at` when the
payload dates it, and the raw lineup as JSON. It is written whenever the payload was read, even when the outcome itself
is refused for a missing report, and a failed write never costs the outcome. It
costs no extra read: the payload is the one the outcome already reads.

#### Scenario: rivals' lineups
- **WHEN** a finished round is collected **THEN** every manager's lineup is stored
- **WHEN** the outcome is incomplete **THEN** the lineups are stored anyway
- **WHEN** the write fails **THEN** the outcome is still returned
- *Verifies:* `test_a_finished_round_stores_every_manager_s_lineup`,
  `test_the_lineups_are_stored_even_when_the_outcome_is_incomplete`,
  `test_a_failed_lineup_write_never_costs_the_outcome`,
  `test_league_lineups_keep_every_manager_and_the_raw_lineup`,
  `test_league_lineups_keep_the_bench_by_line_and_both_scores`

### Requirement: Every document names its schema, and every part reads captured or why not

A projection (`build_snapshot`) and a backfilled record (`write_backfill`)
SHALL carry `schema_version` (`SCHEMA_VERSION`). `coverage` SHALL give, for
every part in `LEDGER_PARTS` and in that order, `captured`, or `not captured`
when the round never stored it — never silence — and for the outcome's parts
of a round not yet collected, covered by a sibling or refused, `pending`,
`covered` or `refused`. An empty value is captured. Nothing is stored to say a
part is missing: a placeholder in `actual` would keep the round from ever
being collected.

#### Scenario: the coverage of one round
- **WHEN** a round lacks a part **THEN** it reads not captured
- **WHEN** a round was backfilled without a projection **THEN** every
  projection part reads not captured
- **WHEN** a round is not yet collected, covered or refused **THEN** its
  outcome parts say which, except lineups stored beside a refusal
- *Verifies:* `test_the_snapshot_carries_every_provider_number_per_player`,
  `test_write_backfill_marks_the_record_as_having_no_projection`,
  `test_a_part_a_round_never_captured_reads_not_captured`,
  `test_a_round_backfilled_without_a_projection_says_so_for_every_projection_part`,
  `test_an_empty_lineup_list_is_captured_not_missing`,
  `test_the_outcome_parts_of_a_round_not_yet_collected_are_pending`,
  `test_a_covered_or_refused_round_names_why_it_holds_no_outcome`,
  `test_lineups_stored_beside_a_refused_outcome_still_count`

### Requirement: Closed rounds are backfilled with every manager's points and lineup

`backfill_targets` SHALL choose the finished rounds that hold a real outcome
and lack `league_lineups` or `actual.league_points`; a covered, refused or
uncollected round SHALL NOT be chosen, since every id of a matchday answers its
totals. `rounds_without_a_document` SHALL name each finished round with no
document and the round holding its matchday, if any. The store SHALL add
`actual.league_points` and `schema_version` by field path, leaving the rest of
the document alone.

#### Scenario: what is backfilled
- **WHEN** a round holds its outcome and lacks a league part **THEN** it is
  read; **WHEN** it is covered, refused, pending or complete **THEN** it is not
- **WHEN** a finished round has no document **THEN** it is named with the
  round holding its matchday
- *Verifies:* `test_only_rounds_holding_a_real_outcome_and_missing_a_league_part_are_backfilled`,
  `test_a_finished_round_with_no_document_is_named_with_its_matchday_holder`,
  `test_league_points_are_added_to_an_outcome_without_touching_the_rest`,
  `test_the_schema_version_is_stamped_without_touching_the_rest`

### Requirement: The ledger is read one season at a time

`of_season` SHALL keep only the documents of the given season, and every
document when none is given. The grading and coverage scripts SHALL read the
current season unless told otherwise: the dials may change between seasons.

#### Scenario: two seasons stored
- **WHEN** documents of two seasons are stored **THEN** a season reads only
  its own; no season reads them all
- *Verifies:* `test_a_season_reads_only_its_own_rounds`

### Requirement: The opponent effect compares each player with himself

`opponent_effect` SHALL measure each appearance against a given opponent as
the player's points minus **his own mean in his other games**, those games
excluding every watched opponent (`WATCHED`: Barcelona, Real Madrid), and
SHALL leave out a player with fewer than `MIN_OTHER_GAMES` other games. Games
SHALL be counted once however many round ids list them.

The points SHALL come from the competition catalogue's `fitness` (each
player's last results, newest first, one per game of his club), matched to a
game by how many games back it is for the club (`games_back`). The round
route's reports say who played and SHALL NOT be read for points: its
`reports[].points` is not the game's score. A game the list does not reach,
or an entry that is not a score, yields no appearance, and `alignment` counts
the reports left without one. A run reads one round id per recent matchday,
at most `MAX_ROUNDS` (`matchdays_to_read`), and `merge` adds its appearances
to those of earlier runs, one per player and game. It SHALL also
aggregate per team and game, since one heavy defeat sinks a whole back line,
and, on rounds whose snapshot holds `league_jp`, set Jornada Perfecta's
projection delta beside the real one over the same baseline rounds.

No threshold or verdict: it is read, not acted on, until a rule is proposed in
`openspec/changes/`.

#### Scenario: the measurement
- **WHEN** a game appears under three round ids **THEN** it counts once
- **WHEN** the round route's points and the catalogue's differ **THEN** the
  catalogue's are the score; a game beyond the catalogue's reach, or one with
  a status in place of a score, is left out and counted by the check
- **WHEN** a run is merged into an earlier one **THEN** each player and game
  appears once, with the later reading
- **WHEN** the season lists a matchday under several ids **THEN** a run reads
  one of them, the latest matchdays first, up to its limit
- **WHEN** a defender scored −7 against Barcelona and 5 on average elsewhere
  **THEN** the delta is −12, whatever he scored against Madrid
- **WHEN** a player has too few other games, or another position **THEN** he
  is left out
- **WHEN** deltas are summarised **THEN** the count below their own mean is
  given; per game, one team's appearances are averaged together
- **WHEN** a round has no `league_jp` **THEN** it is not used for the
  projection comparison
- *Verifies:* `test_each_side_of_a_game_faces_the_other`,
  `test_a_game_listed_under_two_round_ids_counts_once`,
  `test_an_unfinished_game_and_a_report_without_points_are_left_out`,
  `test_a_delta_is_against_the_players_own_mean_elsewhere`,
  `test_the_baseline_leaves_out_every_watched_opponent`,
  `test_a_player_with_too_few_other_games_has_no_baseline`,
  `test_only_the_asked_positions_are_measured`,
  `test_summary_counts_how_many_fell_below_their_own_mean`,
  `test_an_empty_sample_has_no_summary`,
  `test_by_match_groups_one_teams_defence_in_one_game`,
  `test_jp_and_real_deltas_are_measured_on_the_same_rounds`,
  `test_a_round_without_a_league_jp_capture_is_not_used`,
  `test_the_score_is_the_catalogues_never_the_round_routes`,
  `test_a_game_the_catalogue_does_not_reach_or_did_not_score_is_left_out`,
  `test_runs_are_merged_one_appearance_per_player_and_game`,
  `test_a_run_reads_each_recent_matchday_once_and_no_more_than_its_limit`

### Requirement: The squad gap splits a round into base and bonuses

`squad_gap` SHALL rebuild a manager's round from his applied lineup, each
starter who did not play replaced by the reserve of his line (`RESERVE_LINES`:
keeper, defender, midfielder, forward) when that reserve played, and the
captain counted twice, bonuses included. It SHALL split the round's points
into the SofaScore base, the play bonus, win minus loss, the clean-sheet bonus
by position, and the rest, which sum back to the points. It SHALL count wins
and losses per player, never the captain twice, and give the points of the
round's two best contributions. Summaries SHALL rank managers per round, since
a manager-round with an unread player is left out rather than scored.

No threshold or verdict: it is the evidence `openspec/changes/squad-composition/`
reads.

#### Scenario: the rebuild
- **WHEN** a starter did not play **THEN** the reserve of his line counts, if
  he played; an empty slot counts nobody
- **WHEN** the captain did not play **THEN** nothing is doubled
- **WHEN** a round is split **THEN** base, play, result, clean sheet and the
  rest add up to its points, and wins and losses count each player once
- **WHEN** managers are summarised **THEN** they rank by points per round
- *Verifies:* `test_a_starter_who_did_not_play_is_replaced_by_the_reserve_of_his_line`,
  `test_a_reserve_who_did_not_play_replaces_nobody`,
  `test_an_empty_slot_in_the_eleven_counts_nobody`,
  `test_the_total_splits_into_base_play_result_clean_sheet_and_the_rest`,
  `test_wins_and_losses_count_players_not_the_captain_twice`,
  `test_a_captain_who_did_not_play_doubles_nothing`,
  `test_top_two_is_the_share_of_the_round_from_its_two_best_players`,
  `test_summary_adds_each_managers_rounds_and_ranks_by_points_per_round`

### Requirement: The Oráculo backtest grades forecasts against real SofaScore points

`oraculo_backtest` SHALL grade, round by round, JP alone, each Oráculo source
(the per-round Biwenger page and the all-player route) converted to JP's scale
with `custom_prediction`'s percentile map, and the production blend at given
weights. The weight SHALL be passed to `custom_prediction` and never written
to `config`; left out, the blend SHALL read `config.ORACULO_W`. It SHALL
report rank correlation per line and overall, the mean absolute error in
points on JP's scale (only for a forecast on that scale), the share of the real
best eleven the forecast's best eleven holds (`eleven.best_eleven`, over the
formations Biwenger offers), and whether the forecast's captain among players
below `lineup.CAPTAIN_MAX_PRICE` scored in the best tenth of that pool. Each
metric SHALL be a mean over rounds with a 95 % bootstrap interval resampling
rounds.

The result of a game SHALL be SofaScore (`score=2`): the competition
catalogue's `fitness` aligned through `opponent_effect.games_back`, or
`reports[].points["2"]` of a player history, and never the round route's
`points`. A player without a known result SHALL be left out of the round, not
scored as zero. Only matchdays whose every game is finished SHALL be graded,
and a matchday with no known result for any player who has played SHALL NOT
(a player who never played is known to score 0, and a round of only those would
grade nothing); with a partial one, the never-played SHALL be kept at the same
share as the played, by a fixed hash of their id. A round without a JP capture SHALL be graded on rank only; a
source covering less of the field than `ORACULO_MIN_COVERAGE` SHALL be skipped
in that round. Requests to Biwenger SHALL stop at the cap given, and the
request past it SHALL NOT be made.

#### Scenario: grading
- **WHEN** a forecast equals the truth **THEN** every rank metric is 1, the
  error 0 and the real best eleven is found whole
- **WHEN** the forecast's favourite costs the captain cap **THEN** he is not
  the captain pick
- **WHEN** a forecast is not on JP's scale **THEN** it has no error in points
- **WHEN** a round has a single value **THEN** it has a mean and no interval
- **WHEN** a player has no known result **THEN** he is absent from the round
- **WHEN** only players who never played have a result **THEN** the round is
  not graded; **WHEN** only some of the played do **THEN** the never-played
  are thinned to the same share
- **WHEN** a source covers under the floor **THEN** its variants are skipped
  and the source named
- **WHEN** the blend's weight is zero **THEN** it equals JP alone
- **WHEN** the cap is reached **THEN** the next request raises
- *Verifies:* `test_a_forecast_equal_to_the_truth_is_perfect_on_every_metric`,
  `test_a_reversed_forecast_finds_none_of_the_real_top_eleven`,
  `test_the_captain_is_picked_among_players_cheaper_than_the_cap`,
  `test_a_forecast_not_on_jp_scale_has_no_error_in_points`,
  `test_one_round_has_a_mean_and_no_interval`,
  `test_a_player_without_a_known_result_is_left_out_not_scored_zero`,
  `test_a_round_where_only_players_who_never_played_have_a_result_is_not_graded`,
  `test_a_partial_round_keeps_players_who_never_played_in_the_same_share`,
  `test_a_source_below_the_coverage_floor_is_skipped_and_named`,
  `test_the_blend_at_zero_weight_is_jp_alone`,
  `test_the_oraculo_alone_is_converted_to_jps_scale_through_the_whole_leagues_map`,
  `test_without_jp_the_oraculo_is_graded_on_rank_only`,
  `test_the_cap_allows_exactly_its_limit_and_refuses_the_next_request`,
  `test_the_weight_defaults_to_the_configured_one`,
  `test_an_explicit_weight_replaces_the_configured_one`

#### Scenario: the truth
- **WHEN** fitness is read back **THEN** entry 0 is the club's latest finished
  game, and a game listed under two round ids counts once
- **WHEN** a status stands in place of a score **THEN** the game scored 0
- **WHEN** the list does not reach a game **THEN** it is unknown, unless the
  player has never played
- **WHEN** a history holds several games of a matchday **THEN** its
  `points["2"]` add up, and no other score is read
- *Verifies:* `test_fitness_is_read_back_from_the_clubs_latest_game`,
  `test_a_game_listed_under_two_rounds_counts_once`,
  `test_a_game_the_list_does_not_reach_is_unknown_not_zero`,
  `test_a_status_in_place_of_a_score_is_a_game_he_did_not_play`,
  `test_a_player_who_never_played_is_known_to_have_scored_nothing`,
  `test_history_points_add_the_games_of_the_matchday_and_ignore_the_rest`

#### Scenario: the best eleven
- **WHEN** a pool is graded by any score **THEN** the legal formation with the
  highest total is fielded, one keeper first, and equal scores keep the
  earlier player
- **WHEN** no formation can be filled **THEN** there is no eleven
- *Verifies:* `test_the_formation_with_the_highest_total_wins`,
  `test_a_pool_too_thin_to_fill_any_formation_has_no_eleven`,
  `test_equal_scores_keep_the_earlier_player_and_the_earlier_formation`
