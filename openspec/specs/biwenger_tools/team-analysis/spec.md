# Capability: team-analysis

The `/analizar` surface: render squad tables as Telegram images — one manager or
all managers plus the market — resilient to per-image delivery failures.

- **Source:** `packages/biwenger_tools/api/logic/actions.py`,
  `packages/biwenger_tools/api/logic/fixture_run.py`,
  `packages/biwenger_tools/api/logic/player_matching.py`
- **Verified by:** `packages/biwenger_tools/api/tests/test_actions.py`,
  `test_routes.py`, `test_image_formatter.py`, `test_fixture_run.py`,
  `test_digests.py`, `test_rows.py`, `test_player_matching.py`,
  `test_league_compare_season.py`

> Coverage note: `actions.py` line coverage is ~32%; the multi-image resilience
> path is unit-tested, the rest goes through route tests. A candidate for the
> test-hardening pass.

---

### Requirement: Scope by manager

`run_teams` SHALL, with no manager, render every manager's squad image plus the
market image; with a manager id, render that single squad and no market.
`manager=all` SHALL alias the no-filter (all + market) mode, and a non-integer
manager SHALL be rejected (400) upfront. `list_managers` SHALL expose the
manager list for the bot's picker.

#### Scenario: routing by manager param
- **WHEN** `/teams` has no manager (or `manager=all`) **THEN** all squads +
  market are rendered
- **WHEN** `manager=<id>` **THEN** only that squad, no market
- **WHEN** `manager` is not an integer **THEN** 400
- **WHEN** the picker asks **THEN** the manager list is returned
- *Verifies:* `test_teams_without_manager_calls_run_teams_with_none`,
  `test_teams_with_manager_id_filters`,
  `test_teams_with_manager_all_is_alias_for_no_filter`,
  `test_teams_with_invalid_manager_returns_400`, `test_managers_endpoint`,
  `test_market_calls_run_market`

### Requirement: The table encodes three independent facts, in three channels

Every squad and market image is rendered by `build_table_image` on a dark
surface. Three questions are asked of each player, and each SHALL keep its own
visual channel — collapsing any two is what has repeatedly made the table say
something untrue about a player:

- **Can he be fielded?** (`availability`) — the reserved status hues. A player
  JP leaves out of its projected eleven is **available**, and SHALL keep
  counting toward "N juegan".
- **How well is he projected?** (`band_for_score`) — a single blue hue
  stepped dark→light, brightness rising with the projection, on the web's
  pitch-green chrome (`web/DESIGN.md`, dark theme). Blue rather than the web's
  green because green sits within ΔE 12–28 of the reserved red under
  deuteranopia and both appear in this table; every step SHALL stay at least
  ΔE 40 from it. The band SHALL be read off the number on
  screen, not the source rate behind it (see "Order and colour").
- **Can I count on him starting?** (`is_bench`) — amber, plus a marker glyph
  (`●` certain starter, `○` not certain, `✕` out) in its own leading column.
  Both ways a fit player fails to start SHALL mark the same: JP leaving him
  out of its projected eleven, and JP listing him as a `doubt`. The "Juega"
  column carries which of the two it is ("suplente" / "duda"); the marker
  answers the coarser question a reader asks first. Reserved: amber SHALL NOT
  appear in the projection ramp or the status hues.

Every image SHALL carry the instant it was generated, bottom-right below the
last row, in muted ink at a smaller size than any body cell. These arrive as
photos in a chat and outlive the morning they describe: scrolled back to a
week later, an undated squad table is indistinguishable from today's. The
corner is chosen because the table grows downward and its rightmost column
holds the shortest text, so nothing is displaced.

The canvas SHALL widen in proportion to what the extra columns weigh. Column
widths are normalised over their total, so every column added shrinks all the
others; a flat per-column allowance let the clause view come out **narrower per
column** than the plain one, and unreadable when zoomed. Rendering SHALL be at
`_DPI` ≥ 200 — these are read on a phone by zooming in on one row of fifteen.

Every body cell SHALL be given an explicit ink — matplotlib defaults to black,
which is invisible on the dark surface for any column no other rule recolours.

Availability outranks the bench in both the marker and the row tint: an injured
substitute is *out*, and two marks for one player is how a reader stops trusting
the column. Markers SHALL be BMP glyphs — `_strip_emoji` exists because
matplotlib renders anything above the BMP as a dotted-circle placeholder.

The type SHALL be drawn at the size set, never shrunk to fit: matplotlib fits a
table's type to its widest text by default, and one long Oráculo cell took a
rival's whole squad down to 3.5 pt. Each column is wide enough for what it
holds (three positions in `Pos`, the longest Oráculo line), and extra columns
widen the canvas by what they weigh. A table taller than a squad (`/top`) grows
the canvas so its rows keep their height, and a group's label runs across its
header row.

#### Scenario: substitutes are findable at a glance
- **WHEN** a squad holds starters, substitutes and an injured player
- **THEN** each carries its own marker, the substitutes are amber in the marker,
  name and reason columns, and the header line counts them separately
- *Verifies:* `test_mark_distinguishes_starter_bench_and_out`,
  `test_an_injured_substitute_reads_as_out_not_as_bench`,
  `test_bench_row_gets_its_own_tint`,
  `test_bench_amber_is_not_reused_by_any_other_channel`,
  `test_the_projection_ramp_stays_apart_from_red_for_a_deuteranope`,
  `test_markers_survive_the_emoji_stripper`,
  `test_build_table_image_renders_a_squad_with_substitutes`,
  `test_a_doubt_is_not_marked_as_a_certain_starter`,
  `test_a_doubt_still_counts_among_the_players_who_can_play`,
  `test_bench_count_covers_both_ways_of_not_starting`,
  `test_the_image_is_stamped_with_when_it_was_made`,
  `test_extra_columns_widen_the_canvas_instead_of_squeezing_the_others`,
  `test_a_rival_squad_keeps_its_type_size_and_every_cell_fits`,
  `test_top_s_seven_blocks_of_five_keep_their_rows_apart`,
  `test_the_render_is_dense_enough_to_zoom_into`

### Requirement: The projection is one number, and the table shows what made it

`Proyección` SHALL carry a single number per player — the one every other
reader sorts, colours and bids on — and the table SHALL place the two readings
behind it alongside, in a `JP` and an `Oráculo` column. A blend nobody can take
apart is a blend nobody trusts: the two columns make a disagreement between the
sources visible at the moment it moves the number.

Jornada Perfecta is the base and Oráculo the second opinion, in that order.
Where the blend ran, `Proyección` SHALL show it; where it did not, the raw JP
rate. A missing second opinion costs precision, never the row.

`Oráculo` SHALL distinguish *no opinion* from *an opinion of zero*: a player it
never rated renders `—`, a player it rates at zero renders the number. Collapsing
the two would read as a provider that covers everybody and thinks a third of the
league unplayable.

Shortlist membership SHALL render as stars beside that number, one per
qualifying list, capped at three so the bonus cannot outweigh the blend and so
the count stays legible without a legend. `chollos` and `capitanes` SHALL NOT
earn a star — the first ranks by price, which is not a question the projection
asks, and the second is already answered by the projection itself. Every list
the player is on SHALL be named after the stars, abbreviated (`gol`, `asis`,
`por`, `def`, `med`, `del`, `cap`, `chollo`), `cap` and `chollo` included: a
bare star did not say which list it was, and on 25/10 Yuri's `capitanes` place
was invisible.

The reach is deliberate and was checked against a live read: 8 lists, 60 slots,
41 distinct players in the whole division. Stars are a Yamal/Raphinha/Fermín
phenomenon — common in the market and rival images, rare in the owner's own.
That is the intent. The bonus values the *player*, not its holder: a rival's
starred Yamal is the table saying what his clause costs.

#### Scenario: both readings, and the difference between nothing and zero
- **WHEN** a player carries a projection from both sources **THEN** each appears
  in its own column and `Proyección` shows the blend
- **WHEN** Oráculo never rated him **THEN** the cell reads `—`; **WHEN** it rates
  him zero **THEN** the cell reads the number
- **WHEN** he appears on qualifying lists **THEN** one star per list, three at most,
  and `chollos` / `capitanes` add none; every list is named after the stars
- *Verifies:* `test_a_matched_player_carries_the_oraculo_numbers`,
  `test_an_unmatched_player_is_marked_not_zeroed`,
  `test_a_zero_projection_is_an_opinion_not_a_gap`,
  `test_an_unmatched_row_renders_an_em_dash_in_the_oraculo_column`,
  `test_a_matched_row_with_no_points_also_renders_an_em_dash`,
  `test_a_zero_projection_is_shown_as_a_real_number`,
  `test_jp_cell_is_an_em_dash_with_no_jp_data`,
  `test_stars_count_qualifying_lists_only`,
  `test_the_lists_a_player_appears_on_ride_along`,
  `test_lists_are_sorted_so_the_stars_are_stable`,
  `test_build_squad_rows_forwards_the_oraculo_index`,
  `test_build_market_rows_forwards_the_oraculo_index`

### Requirement: The conversion is a percentile map, global, and so is the decision to blend

The JP/Oráculo conversion SHALL be a percentile map
(`custom_prediction.ProjectionScale`, built by `build_scale`), not a single
multiplier. A multiplier assumes the two providers are proportional; they are
not — Oráculo has a floor a ratio cannot see, so `jp_sf / oraculo_points`
runs from ~15 for the very lowest projections to ~91 for most of the squad to
~133 at the top of the range. Most players are low-JP substitutes, so they
set a single global ratio, and that ratio then under-converts the top of
Oráculo's range: the league's best projection got blended *down* rather than
confirmed. A percentile map has no such assumption — a reading at rank N
converts to whatever sits at rank N in the other provider's own range,
immune to either one rescaling its numbers (the reason the conversion
self-calibrates in the first place).

The scale SHALL be derived once per request, from the whole player population
(`custom_prediction.global_scale`), and passed into every row builder
unchanged. It is not a property of which players happen to share a table, and
deriving it per table let the same player render a different projection
depending on who else was in the photo — 24% apart on a real squad split in
half.

Whether to blend SHALL be decided once per request, over every player Jornada
Perfecta projects: when Oráculo has points for less than
`ORACULO_MIN_COVERAGE` of them, `global_scale` returns no scale and nobody is
blended. Every table the request builds, squads and market alike, then reads
the same projection. Deciding it per table left a squad on Jornada Perfecta
alone beside a blended market or rival whenever some clubs' next fixture was
outside Oráculo's round (an advanced game, or a round in play), and those
tables are compared with each other by auto-bid, `/comparar`, `/recomendar`
and the clause candidates.

Coverage counts players with Oráculo points. With `ORACULO_POINTS=all` nearly
every player has them; with `lists` only the ~40 listed players do. A player
matched by name with no points does not count: only points can move a
projection, and counting names kept the blend on while it reached one player
in twelve. One Jornada Perfecta does not project is not in the share at all.

`logic/rows.py` computes `custom_prediction` at build time from the request's
scale and leaves the key off when there is none; `logic/image_formatter.py`
never recomputes or re-decides it. The header mark SHALL follow the rows: the
blend ran when they carry the key.

#### Scenario: the same player, two tables, one number
- **WHEN** the same player appears in two different row-sets built with the
  same scale
- **THEN** his `custom_prediction` is identical in both
- **WHEN** one squad has points for two of its five players and another for
  all five, seven in ten league-wide **THEN** both are blended
- **WHEN** the league is under the floor **THEN** neither is, although one of
  them has points for every player
- **WHEN** a player Jornada Perfecta does not project has no points **THEN**
  he does not lower the share
- *Verifies:* `test_the_same_player_gets_the_same_projection_in_two_different_tables`,
  `test_two_tables_of_one_request_blend_together_above_the_league_floor`,
  `test_two_tables_of_one_request_stay_on_jp_together_below_the_league_floor`,
  `test_the_request_blends_when_enough_projected_players_have_points`,
  `test_the_request_does_not_blend_below_the_floor`,
  `test_a_player_jp_does_not_project_does_not_count_against_coverage`,
  `test_a_league_under_the_coverage_floor_keeps_the_index_and_drops_the_scale`,
  `test_global_scale_matches_build_scale_over_the_same_population`

#### Scenario: the top of the range is never blended below its own JP number
- **WHEN** a player sits at the top of both providers' ranges
- **THEN** the blend lands at or above his own JP number, never below it —
  the defect a single multiplier could not avoid
- **WHEN** a player sits in the body of the distribution
- **THEN** he converts close to his own JP level, not toward the
  population's overall ratio
- *Verifies:* `test_the_top_of_the_range_is_not_dragged_below_his_own_jp_projection`,
  `test_a_mid_table_player_converts_close_to_his_own_jp_level`,
  `test_build_scale_sorts_each_sequence_independently`,
  `test_equivalent_jp_is_monotonic_even_with_duplicate_oraculo_values`

#### Scenario: matched but unscored still counts as no blend
- **WHEN** every row is matched (coverage 1.0) but none carries a
  `custom_prediction` key, because the scale came back `None`
- **THEN** the blend is reported as not having run, never "Proyección"
  without its "(solo JP)" mark
- *Verifies:* `test_blended_rows_marks_solo_jp_when_coverage_is_high_but_scale_never_arrived`

#### Scenario: the formatter reads the number, it does not compute one
- **WHEN** a row arrives at `image_formatter` already carrying
  `custom_prediction`
- **THEN** that value is rendered untouched, never recomputed from a scale
  derived from just this table
- **WHEN** a row arrives with no `custom_prediction` at all (a call site with
  no Oráculo index/scale threaded yet) **THEN** it falls back to its raw JP
  rate
- *Verifies:* `test_blended_rows_never_recomputes_a_prediction_the_row_already_carries`,
  `test_blended_rows_falls_back_to_jp_when_the_row_carries_no_prediction`

#### Scenario: no index, or no scale, leaves the row exactly as it was
- **WHEN** a row builder is called with no Oráculo index, or with an index but
  no scale
- **THEN** its rows carry no `custom_prediction` key at all — every call site
  not yet threaded through keeps working unchanged
- *Verifies:* `test_no_scale_leaves_the_row_with_no_custom_prediction_key`,
  `test_build_squad_rows_with_no_index_matches_nothing`

### Requirement: The photo says when it is running on Jornada Perfecta alone

The blend SHALL be all-or-nothing across a request. When Oráculo covers less
than `ORACULO_MIN_COVERAGE` of the league every row SHALL fall back to its raw
JP rate, and the image SHALL declare it — the `Proyección` header is marked
and the title takes a suffix.

Half a blend is worse than none. Blending only the players Oráculo has
reached pushes those names above the rest for no reason beyond Oráculo having
looked at their fixture first — invisible to a reader who has only the photo.

#### Scenario: no blend, and the reader is told
- **WHEN** the request did not blend **THEN** every row shows its JP rate, the
  header is marked and the title takes its suffix
- **WHEN** it did **THEN** neither mark appears, also on a table where few
  rows have points
- **WHEN** a row Oráculo rated has no JP reading at all **THEN** the fallback
  still renders instead of raising
- *Verifies:* `test_blended_rows_falls_back_to_jp_when_the_request_did_not_blend`,
  `test_a_thin_table_of_a_blending_request_is_still_marked_as_blended`,
  `test_projection_header_marks_only_when_the_blend_did_not_run`,
  `test_title_takes_a_suffix_only_when_the_blend_did_not_run`,
  `test_blended_rows_never_crashes_on_a_matched_row_with_no_jp_player`,
  `test_coverage_counts_rows_with_an_opinion`,
  `test_coverage_ignores_a_row_matched_by_name_without_points`,
  `test_coverage_of_nothing_is_zero_not_a_crash`

### Requirement: Order and colour follow the number on screen

The sort order and the projection's colour band SHALL both be read off the
number the row displays, never the source rate behind it.

They read the raw rate once, and the rendered column came out visibly unsorted —
`525, 536, 494, 460, 437, 472, …` — with rows shaded for a projection no longer
on screen. A table whose own column contradicts its ordering is the fastest way
to lose a reader's trust in every other column.

#### Scenario: the column the reader sees is the column the table sorted
- **WHEN** rows carry blends that reorder them against their JP rates
- **THEN** the table is sorted on the blends and each row is shaded for its own
  displayed number
- **WHEN** a row has no blend **THEN** it sorts on its JP rate
- **WHEN** it has neither **THEN** it sorts last rather than raising
- *Verifies:* `test_the_table_sorts_by_the_projection_it_displays`,
  `test_a_row_without_a_blend_sorts_on_its_jp_rate`,
  `test_the_colour_band_follows_the_blended_number`,
  `test_shown_score_is_none_when_there_is_no_projection_at_all`

### Requirement: One image failure never aborts the batch

In all-managers mode, a single Telegram photo refusal SHALL NOT skip the
remaining manager squads nor the market image. Each failure is reported per
-image via the text fallback, and the `sent` count reflects only photos that
actually landed.

#### Scenario: mid-batch photo failure
- **WHEN** the first squad photo fails but the rest succeed
- **THEN** every remaining squad and the market photo are still attempted, and
  `sent` counts only the successes
- *Verifies:* `test_run_teams_all_mode_continues_after_first_photo_fails`

---

### Requirement: A missing market never fails the run

The market SHALL be read after the squad images are already delivered, and a
failure reading or rendering it SHALL be reported in the chat without failing
the request.

Returning 5xx at that point is the worst outcome available: every squad photo
has landed, so the work succeeded and the bot still shows a bare error.

Biwenger answers a disabled market with `200` and a **null** payload, which is
not the same as an empty one — `.get("data", {})` yields `None` for a key that
is present and null, so any chained lookup raises. Payload unwrapping in the
SDK SHALL treat null and missing alike.

#### Scenario: the market is closed
- **WHEN** the market payload is null, or its sales are null **THEN** the SDK returns
  an empty list rather than raising
- **WHEN** reading the market fails during an all-managers run **THEN** the squads
  still count, a notice is posted, and the request succeeds
- *Verifies:* `test_get_market_players_when_the_market_is_disabled`,
  `test_run_teams_all_mode_survives_a_broken_market`

---

### Requirement: The league compared, on demand and to the owner alone

`POST /league/compare` SHALL rank every squad in the league by market value and
by projected points, and send the result to the owner's chat — never to the
draft group. Handing every rival the projection of their own squad gives away
the only edge the tooling provides.

The projection ranking SHALL be the SF of the best eleven each squad can
field — the same search that picks the owner's lineup — because only the eleven
scores; the whole-squad sum is shown beside it, never ranked on, since it
rewards the longest bench (an 18-man squad outranked a 14-man one with the
better eleven). A squad that cannot field an eleven ranks at 0.

The two rankings SHALL stay separate and uncombined: they answer different
questions, and merging them needs a weighting that would be invented rather
than measured. The value heading SHALL follow the data — with a cost to compare
against it reads "quién compró mejor", without one "equipo más caro", because a
month into the season half a squad arrived by clause and nobody remembers what
it cost.

It SHALL be on demand rather than chained into the daily digest: the value is in
reading it *while deciding whether to buy*, and a fifth message every morning is
noise. Because it costs one squad read per manager against a budget the whole
league shares, and because it hangs off a menu button, the result SHALL be
cached for a few minutes.

#### Scenario: ranking and delivery
- **WHEN** `/comparar` is invoked **THEN** both rankings are sent to the owner's chat
- **WHEN** a cost is present **THEN** the value ranking is titled "quién compró mejor"
- **WHEN** it is absent **THEN** it is titled "equipo más caro"
- **WHEN** it is invoked twice inside the cache window **THEN** Biwenger is read once
- **WHEN** a squad of 18 has the bigger total but a worse eleven than a squad
  of 14 **THEN** the squad of 14 ranks first, with both totals shown
- *Verifies:* `test_league_compare_calls_the_action`,
  `test_the_projection_ranks_the_best_eleven_not_the_whole_squad`,
  `test_collect_measures_each_squad_best_eleven`,
  `test_a_squad_that_cannot_field_an_eleven_ranks_at_zero`,
  `test_league_compare_rejects_get`,
  `test_render_says_who_bought_best_only_when_there_is_a_cost`,
  `test_the_two_rankings_are_independent`,
  `test_the_comparison_is_cached_so_a_second_tap_costs_nothing`

#### Scenario: a squad holding a player JP does not carry
- **WHEN** a manager owns a player with no Jornada Perfecta match
- **THEN** the squad is still measured — value from Biwenger alone, the
  missing projection counted as zero
- *Verifies:* `test_collect_survives_a_player_jornada_perfecta_does_not_carry`,
  `test_get_predict_rate_treats_a_missing_player_as_no_projection`

Every squad read inside one `collect()` call SHALL be built with the same
Oráculo index and scale, and the projection sum SHALL read each row's
displayed number (`shown_score`), never the raw JP rate underneath. This is
the one surface where blending some squads and not others is not a cosmetic
difference but a wrong answer: `/comparar` exists to rank seven managers
against each other, and a ranking that mixes a blended squad with a raw one
is comparing two different scales, not one.

#### Scenario: the same request, one scale, across every squad
- **WHEN** two squads are read inside the same `collect()` call, and Oráculo
  would reorder them against their raw JP totals
- **THEN** the reported ranking follows the blended totals, not the raw ones
- *Verifies:* `test_collect_ranks_every_squad_on_the_same_oraculo_scale`

The season view (`scripts/league_compare.py`, after the two rankings) SHALL be
built from the same squad reads, never a second round of them, and SHALL go
only to the owner's chat. For each squad it SHALL give the legal eleven
(`eleven.best_eleven`, over every formation Biwenger offers) with the highest
sum of SofaScore season points per game from the catalogue (`score=2`; a player
without games counts 0), the line of that eleven with the lowest mean points per
game, and for each starter his clause over his market value and how many
*other* managers could pay it from cash — cash plus 75 % of what they put into
their own clauses, as `/saldos` counts. Cash SHALL come from the board archive
without a Biwenger read; when it cannot be rebuilt the payer counts SHALL be
absent and the message SHALL say so, never zero. It SHALL also list the best
players nobody owns by points per game among those with at least six games.
The text SHALL be split into messages that each fit Telegram's limit, a
manager's block never divided.

#### Scenario: the season view
- **WHEN** squads are compared **THEN** each is ranked by the points per game
  of its best eleven, and a squad that cannot field one is left out
- **WHEN** a starter's clause is priced **THEN** the ratio is clause over
  market value, and a player with no clause or no price has none
- **WHEN** rivals are counted **THEN** the owner is never one of them
- **WHEN** cash is unknown **THEN** payer counts are absent, not zero
- **WHEN** the free list is built **THEN** owned players, players with fewer
  than six games and non-field positions are left out
- **WHEN** the season view is built **THEN** each manager's squad is read once
- **WHEN** the weakest line is named **THEN** it is an outfield line; the keeper is never one
- **WHEN** the chat shows a status or a payer count **THEN** it reads in Spanish, in the right number
- *Verifies:*
  `test_the_eleven_is_the_legal_formation_with_the_most_points_per_game`,
  `test_a_player_without_a_points_per_game_figure_counts_as_zero`,
  `test_a_squad_that_cannot_field_an_eleven_has_none`,
  `test_the_weakest_line_is_the_one_with_the_lowest_average_not_the_lowest_sum`,
  `test_the_keeper_is_never_the_weakest_line`,
  `test_the_chat_reads_statuses_and_payers_in_spanish`,
  `test_a_rival_pays_from_cash_plus_what_lowering_his_clauses_returns`,
  `test_a_player_without_a_clause_or_a_price_has_no_ratio_and_no_payers`,
  `test_without_cash_nobody_is_counted_as_able_to_pay`,
  `test_managers_are_ranked_by_the_points_per_game_of_their_best_eleven`,
  `test_a_manager_is_never_counted_among_those_who_could_pay_his_own_clause`,
  `test_the_unowned_are_ranked_by_points_per_game_among_those_with_enough_games`,
  `test_only_players_in_a_line_are_offered`,
  `test_the_season_messages_fit_a_telegram_message_each`,
  `test_without_cash_the_text_says_so_instead_of_counting_payers`,
  `test_one_read_per_manager_gives_both_the_summary_and_the_squads`,
  `test_an_archive_that_cannot_be_read_gives_no_cash_rather_than_a_guess`

---

### Requirement: Every table shows how hard each player's next five games are

Every player table — the market (`/mercado`, `/analizar` TODOS, the digest's
"Mercado"), the owner's squad ("Mi equipo" in `/analizar` and the digest) and
each rival's squad, after its clause columns — SHALL carry a `Calendario (5)`
column: the average of
Biwenger's `difficulty.rating` over the player's club's next five games,
with a band — `fácil` below 45, `difícil` above 55, `medio` between.

It is **display only**. No bid, clause or offer decision reads it: how much a
kind run should weigh against Jornada Perfecta's projection is an open
question, and a weight invented overnight on a path that spends money is the
one thing to avoid.

The rating is the difficulty *that club faces* (Barcelona at home to Getafe
read 25, Getafe 94). Games are ordered by kickoff, never by round number or
the order of `season.rounds[]` — a postponed round sits among later ones. A
played game, or a pending one with no published rating, does not count.

The rounds are read once per run (~7 public requests to the cf host,
under a second) and shared by every image that run sends. If they cannot be
read, the images still go out and the header reads `Calendario (sin datos)`,
so a failed read never passes for "no games ahead".

The room came from the table itself: `Jugador` is sized to the 22-character
cut every name gets rather than being the widest column, and the streak
(`Racha`) column is gone — nobody read it.

Five averaged games pull toward the middle: at 40/60 no club in LaLiga read
`difícil`; 45/55 split the twenty 10 / 8 / 2 the day it shipped.

#### Scenario: the run, its order, and its band
- **WHEN** a postponed game falls before a later round's **THEN** it comes first
- **WHEN** a game is played or unrated **THEN** it is left out
- **WHEN** the average is 44 / 45 / 55 / 56 **THEN** the band is fácil / medio / medio / difícil
- **WHEN** a player has no club or no game ahead **THEN** the cell reads `—`
- *Verifies:* `test_upcoming_orders_each_team_by_kickoff_not_by_round`,
  `test_played_and_unrated_games_are_left_out`,
  `test_next_ratings_stops_at_n`, `test_label_bands_the_average`,
  `test_rounds_to_read_takes_open_rounds_in_the_listed_order`,
  `test_annotate_names_the_column_and_marks_each_row`,
  `test_a_row_carries_the_players_team`

#### Scenario: wiring and failure
- **WHEN** `/mercado` runs **THEN** its image carries the column
- **WHEN** `/analizar` runs **THEN** every squad carries it, a rival's after
  its clause columns, and the calendar is read once
- **WHEN** the digest runs **THEN** "Mercado" and "Mi equipo" both carry it
- **WHEN** the table is drawn **THEN** there is no `Racha` column and a
  22-character name still fits `Jugador`
- **WHEN** the calendar cannot be read **THEN** the column reads `Calendario (sin datos)`
- *Verifies:* `test_the_market_image_carries_the_fixture_column`,
  `test_every_squad_image_carries_the_fixture_column`,
  `test_a_single_squad_image_carries_the_fixture_column`,
  `test_the_digest_market_and_squad_both_carry_the_fixture_column`,
  `test_racha_is_not_a_column`, `test_the_name_column_still_fits_a_long_name`,
  `test_read_fixture_runs_walks_the_open_rounds`,
  `test_read_fixture_runs_is_none_when_the_calendar_cannot_be_read`,
  `test_annotate_says_so_when_the_calendar_could_not_be_read`

### Requirement: A Biwenger name reaches its JP player, or none

Each Biwenger player SHALL be matched to JP **by his Biwenger id first**
(`find_jp_player`): JP's player `id` is Biwenger's, 551 of 551 on 9/11, 47 of
them under a different short name («Dela», «Simón», «Vini Jr»). Only a player
the id does not find falls back to his name. The name ladder below stays for
that fallback and for sources without Biwenger ids (Oráculo).

By name, each Biwenger player SHALL be matched to JP by the safe tiers first — exact
name, the hand-kept overrides, then JP's slug, tried as is, hyphenated and
without spaces — and only then by surname, first name or token subset, which
SHALL resolve only when exactly one Biwenger player claims the JP record. JP
shows some players by a short name others share (two «Rubén», «Navarro» beside
«Pau Navarro») while their slug keeps the full name, so the hyphenated slug is
what tells them apart. An ambiguous name SHALL match nobody rather than the
wrong player; it renders as "sin datos".

#### Scenario: short JP names
- **WHEN** JP lists «Rubén» twice and «Navarro» with slugs `ruben-sanchez`,
  `ruben-garcia` and `robert-navarro` **THEN** Rubén Sánchez, Rubén García and
  Robert Navarro each reach their own record
- **WHEN** only the loose ladder could match and several Biwenger players would
  land on the same JP record **THEN** none of them matches
- **WHEN** JP carries his Biwenger id **THEN** he is matched by it, whatever
  his name; without it, by name
- *Verifies:* `test_a_short_jp_name_is_reached_through_its_hyphenated_slug`,
  `test_first_name_collision_ruben_returns_none_for_all_claimants`,
  `test_jp_is_matched_by_the_biwenger_id_before_any_name`,
  `test_a_player_without_an_id_match_falls_back_to_his_name`

---

### Requirement: `/top` lists the five best of every squad

`/top` SHALL send one table image with, for every manager in the league, the
five players with the highest shown projection. Each manager's rows SHALL sit
together, best first, under a header row with his name, never mixed by a
global sort. The blocks are told apart by those rows and not by a colour,
because the palette's hues are already reserved for status and projection.
Each row carries the usual columns (price, JP, Oráculo, projection) but not
`Juega` — the first column's marker already flags who is out — plus the club
and the clause, and `Clausulable` says whether it
can be paid today or how many days of protection are left. A player still
under protection SHALL be drawn with his whole row greyed out, so the eye
skips him, and never in red, which says he does not play.

It answers in the owner's chat and in every chat on the public allowlist, with
all seven managers in both: the owner's call. One read SHALL serve every
caller for the public cache's window, cached as the image, because a fresh one
costs a JP and Oráculo read plus a squad read per manager.

#### Scenario: the table
- **WHEN** a squad holds more than five players **THEN** its five best by
  shown projection are drawn, best first
- **WHEN** the rows reach the image **THEN** they keep the manager grouping,
  each block opened by a header row with the manager's name
- **WHEN** a public chat or the owner asks **THEN** the same cached image goes
  to that chat; a chat off the allowlist gets nothing
- *Verifies:* `test_top_ranks_each_squad_by_its_shown_projection`,
  `test_top_rows_carry_manager_and_club_in_manager_order`,
  `test_a_grouped_table_keeps_the_order_it_is_given`,
  `test_a_grouped_table_opens_each_group_with_a_header_row`,
  `test_a_grouped_table_renders`,
  `test_a_table_can_hide_a_base_column`,
  `test_a_row_the_caller_marks_is_drawn_dim`,
  `test_a_protected_player_is_not_worth_reading_yet`,
  `test_public_top_goes_to_the_asking_chat`,
  `test_public_top_refuses_a_non_member`,
  `test_owner_top_goes_to_the_owner_chat_through_the_same_cache`,
  `test_allowlisted_chat_top_calls_the_public_api`,
  `test_owner_top_calls_the_league_top_route`
