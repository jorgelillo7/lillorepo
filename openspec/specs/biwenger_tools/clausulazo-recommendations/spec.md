# Capability: clausulazo-recommendations

The `/recomendaciones` surface: find the best rival players to clause, filtered
by an affordability budget that scales with cash and by league house rules, and
present the top per position. Shares candidate helpers with clausulazo-emergency.

- **Source:** `packages/biwenger_tools/api/logic/recommendations.py`,
  `clausulazo_candidates.py`, `pact_store.py`
- **Verified by:** `packages/biwenger_tools/api/tests/test_recommendations.py`,
  `test_pact.py`

---

### Requirement: Dynamic affordability margin

`compute_dynamic_margin` SHALL be 40% of cash, rounded to the nearest 500k and
clamped to `[2M, 10M]`; a non-positive cash yields the 2M minimum. This margin
widens the affordability target as the wallet grows.

#### Scenario: scaling and clamps
- **WHEN** cash is 0 / 5M / ~13M / 20M / 30M+ 
- **THEN** margin is 2M / 2M / 5M / 8M / 10M (capped)
- *Verifies:* `test_compute_dynamic_margin_scales_with_cash`

### Requirement: Ranking reads the number the card displays

`sf_of` SHALL read the blended prediction (`custom_prediction`) when one was
computed for the row, falling back to the raw JP rate only when it was not.
`filter_affordable`, `top_per_position` and `rebuild`'s value-per-clause both
rank and cut candidates by this reader — reading the raw rate underneath would
let the Oráculo blend move a card's displayed number without moving where it
sorts or whether it clears the SF-0 cut.

#### Scenario: the blend, when present, decides
- **WHEN** a candidate row carries both a JP rate and a blended prediction
- **THEN** `sf_of` returns the blend
- **WHEN** no blend ran **THEN** it returns the JP rate
- **WHEN** neither is available **THEN** it returns 0
- *Verifies:* `test_sf_of_prefers_the_blended_prediction_over_the_raw_jp_rate`,
  `test_sf_of_falls_back_to_the_raw_jp_rate_when_no_blend_ran`,
  `test_sf_of_is_zero_for_a_player_with_no_projection_at_all`

### Requirement: Affordability filter + house rules

`filter_affordable` SHALL exclude my own players, non-clausulable (locked)
players, players above the target budget, and SF-0 players. It SHALL enforce the
league house rule: **never clause a rival's only goalkeeper** — a rival with a
backup GK is fair game, and the rule SHALL NOT extend to outfield positions
(a rival's only striker stays recommendable).

#### Scenario: exclusions and the sole-GK rule
- **WHEN** filtering a mix of mine / locked / too-expensive / SF-0 / affordable
- **THEN** only the affordable, clausulable, non-mine, SF>0 survive
- **WHEN** a rival's sole GK, a rival's backup GK, and a rival's sole striker
  are candidates **THEN** only the backup GK and the striker survive
- *Verifies:* `test_filter_affordable_excludes_my_players_and_locked_and_too_expensive`,
  `test_filter_affordable_excludes_rival_only_gk_house_rule`

### Requirement: Rival annotation and top-per-position

`gather_rivals` SHALL tag each rival row with the owner's GK count and user id
(feeding the house rule). `top_per_position` SHALL group candidates by primary
position, mark multi-position players, and cap at `top_n`.

`gather_rivals` SHALL forward the caller's Oráculo index and scale into every
rival squad it builds. It reads one squad per manager, in a loop — threading
the blend into some iterations and not others would rank the pool on two
different scales, exactly the defect the shared scale exists to prevent.

#### Scenario: annotation, grouping, cap
- **WHEN** gathering rivals **THEN** each row carries owner GK count + user id
- **WHEN** presenting **THEN** candidates group by primary position, multi-pos
  players are badged, and each group is capped at `top_n`
- *Verifies:* `test_gather_rivals_annotates_owner_gk_count_and_user_id`,
  `test_top_per_position_groups_by_primary_and_marks_multi`,
  `test_top_per_position_caps_at_top_n`

#### Scenario: every rival squad blends on the same scale
- **WHEN** two rivals are gathered in the same call, and Oráculo would
  reorder them against their raw JP rates
- **THEN** `pick_top_in_position` picks the rival the blend favours, not the
  one the raw rate favours
- *Verifies:* `test_gather_rivals_threads_the_oraculo_blend_into_every_rival_squad`

### Requirement: Only clauses worth paying are suggested

`/recomendar`, `/emergencia` and the pre-freeze proposal SHALL suggest a rival's
clause only when it passes every rail of `clause_rails.passing`:

- the clause is at most `CLAUSE_MAX_VALUE_RATIO` (1.25) times the player's value
  today, or `LEADER_MAX_VALUE_RATIO` (1.10) when the seller leads the league;
  an unknown value is never paid;
- the player starts in our best eleven once signed;
- our eleven's projection plus its captain's gains at least
  `CLAUSE_MIN_GAIN_PER_M` (25) per million of the clause.

Candidates are judged best projection first, within a time budget, and returned
best gain per million first, each carrying its ratio and gain; `/recomendar`
shows both on every line. A clause paid well above value hands the difference
to the seller the day it is paid; the dials are env-tunable without a deploy.
The leader is the first of the standings; unreadable standings mean no leader.

#### Scenario: the rails
- **WHEN** the clause is fair and the player walks into the eleven **THEN** he
  passes; **WHEN** the ratio is too high, the leader is paid above 1.10, the
  eleven would not field him, the gain per million is too small, or his value
  is unknown **THEN** he does not
- **THEN** the best gain per million comes first, and the search stops at its deadline
- **WHEN** `/recomendar` runs **THEN** only passing clauses are listed, with
  their ratio and gain
- *Verifies:* `test_a_fair_clause_on_a_player_who_walks_into_the_eleven_passes`,
  `test_a_clause_far_over_the_player_s_value_is_refused`,
  `test_the_leader_is_paid_only_at_a_tighter_ratio`,
  `test_a_player_the_eleven_would_not_field_is_refused`,
  `test_too_little_gain_per_million_is_refused`,
  `test_an_unknown_value_is_never_paid`,
  `test_the_best_gain_per_million_comes_first`,
  `test_the_search_stops_at_its_deadline`,
  `test_the_leader_is_the_first_in_the_standings`,
  `test_recommendations_keep_only_clauses_that_pass_the_rails`,
  `test_the_message_shows_each_clause_s_ratio_and_gain`

### Requirement: One clause proposal before each freeze, for the owner to tap

Ninety minutes before each clause freeze (24 h before a round's first kick-off),
the kick-off tick SHALL send the best rival clause the cash can pay that passes
the rails and the non-aggression pact, with the emergency flow's confirm button
(`e:c:<player>:<owner>:<amount>`), or one line saying none passes. It never pays:
only the owner's tap does. One proposal per round, guarded by a transaction on
`clause_proposals/{season}-{round}`, which also stores what was proposed. Every
other tick returns nothing without a login. `CLAUSE_PROPOSALS=off` silences it.

#### Scenario: the proposal
- **WHEN** the tick is ninety minutes before the freeze **THEN** it is due, and
  no other tick is; off the window or switched off **THEN** no session is opened
- **WHEN** a clause passes **THEN** it is proposed with the confirm button;
  **WHEN** none does **THEN** one line says so, without a button
- **WHEN** the due tick is delivered twice **THEN** the second proposes nothing
- **THEN** nothing is ever paid
- *Verifies:* `test_the_proposal_is_due_ninety_minutes_before_the_freeze`,
  `test_a_tick_off_the_window_never_logs_in`,
  `test_proposals_can_be_switched_off`,
  `test_the_due_tick_proposes_the_best_clause_with_the_confirm_button`,
  `test_nothing_worth_it_is_said_without_a_button`,
  `test_a_second_delivery_of_the_due_tick_proposes_nothing`,
  `test_the_proposal_never_pays_anything`

### Requirement: Telegram formatting

The recommendations message SHALL show exact euros, a multi-position badge, mark
a manually-set margin, and dash the bid when max_bid is missing.

#### Scenario: formatting details
- **WHEN** rendering **THEN** exact euros + multi badge appear; a manual margin
  is marked; a missing max_bid renders a dash
- *Verifies:* `test_format_telegram_text_includes_multi_badge_and_exact_euros`,
  `test_format_telegram_text_marks_manual_margin`,
  `test_format_telegram_text_dashes_when_max_bid_missing`

### Requirement: The non-aggression pact is shown here, never enforced

A manager under the pact (see clausulazo-emergency) SHALL still have their
players ranked and listed by `/recomendar`, each row carrying `pacted: true`
and rendered with a 🤝 badge plus a footnote naming `/emergencia` as where the
pact binds.

The veto SHALL NOT live in `filter_affordable`, which both flows share:
applying it there would hide pacted players from this surface too. `/recomendar`
is advice about the whole market, and the owner is the one who decides whether
a pact still holds.

#### Scenario: a pacted player is ranked on merit and flagged
- **WHEN** the highest-SF candidate belongs to a pacted manager
- **THEN** they head the position's list, flagged, above an unpacted rival
- *Verifies:* `test_recommendations_keep_pacted_players_and_carry_the_flag`,
  `test_recommendations_render_a_badge_for_a_pacted_player`

### Requirement: A near tie goes to the easier run

Within each position, candidates stay ranked by projection, except that two
neighbours whose projections are within 5 % SHALL swap when the lower one's
club faces a run at least 5 rating points easier over its next five games. A
clear projection gap is never overturned, and without a calendar the order is
projection alone. Each candidate SHALL show its run (`calendario fácil 30`).

A clausulazo buys a player for the rest of the season, which is where a run of
fixtures matters most; limiting it to near ties keeps it a tie-break, not a
second ranking.

#### Scenario: near tie, clear gap, small difference, no calendar
- **WHEN** 500 vs 480 and the second club's run is far easier **THEN** they swap
- **WHEN** 500 vs 450 **THEN** projection decides
- **WHEN** the runs differ by 3 points **THEN** nothing moves
- **WHEN** the calendar is unavailable **THEN** the order is untouched
- *Verifies:* `test_an_easier_run_wins_a_near_tie`,
  `test_a_clear_projection_gap_is_never_overturned`,
  `test_a_small_run_difference_does_not_reorder`,
  `test_without_a_calendar_the_order_is_untouched`,
  `test_top_per_position_lifts_an_easier_run_in_a_near_tie`,
  `test_the_message_names_each_candidates_run`
