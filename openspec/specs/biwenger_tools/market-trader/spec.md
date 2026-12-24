# Capability: market-trader

The daily digest's trading step: sell the squad's price fallers and its long
absences, and bid on the market's risers, inside the owner's limits — the best eleven's starters are
never sold, an eleven that plays is always left, and in the two days before a
round the wallet may not end below zero. It rests on
one measured fact: Biwenger prices move in runs (after three days up, the next
three were up again in ~86 % of the cases sampled on 12/10), and this league
overpays little on a market buy (median +1.7 %).

**Two modes, `live` by default.** `dry_run` plans and reports; `live` acts —
it lists the squad every morning (`POST /market {type: "team", price: 100}`,
in `docs/external/biwenger-api.yaml`), accepts the planned sells' offers and
places the planned bids. Listing sells nothing by itself: a player leaves only
when an offer for him is accepted. The dialog's "Venta inmediata" — 50 % of the
value in this league — is never used, and `{type: "remove"}` takes the whole
squad off the market at once.

- **Source:** `packages/biwenger_tools/api/logic/trader.py`,
  `price_history.py` (pure), `price_history_store.py`, `trader_run.py`
  (service, `_act` for `live`), `digests.py` (`_safe_run_trader`), `actions.py`
  (`read_open_rounds`); `packages/biwenger_tools/sdk/biwenger.py` (`list_squad_for_sale`,
  `get_my_pending_bids`)
- **Verified by:** `packages/biwenger_tools/api/tests/test_trader.py`,
  `test_price_history.py`, `test_price_history_store.py`,
  `test_trader_run.py`, `test_digests.py`

---

### Requirement: Every day's prices are kept for more than a season

The step SHALL store every priced player's cf-base price once a day in
`price_snapshots/{YYYY-MM-DD}`, from the players map the digest already reads,
together with the ids in the squad that day (`squad`), with an `expires_at`
`TTL_DAYS` (400) out for the collection's TTL policy — whatever
`TRADER_MODE` is, `off` included, so switching the trader on finds history
waiting, and also when the squad could not be read (with no squad ids): the
prices come from the catalogue, not the squad; a day already stored is then
left alone, so a retry never wipes its squad. A second write the same day
replaces the first.

Retention was sixty days until December 2026, which would have started
deleting the season's first prices at Christmas. After the day's write the
step SHALL re-stamp every stored day whose expiry is earlier than its date
plus `TTL_DAYS` (`extend_expiry`), touching nothing else in it; once none is
left that costs one read of the oldest day. A document is about 13 KB, so 400
days are some 5 MB against Firestore's 1 GiB free tier.

#### Scenario: one document a day
- **WHEN** the day is written twice **THEN** one document holds the later
  prices and an expiry `TTL_DAYS` after the date
- **WHEN** the last days are read **THEN** they come oldest first, keyed by
  integer player id
- **WHEN** the mode is `off`, or the squad could not be read **THEN** the day
  is still stored and nothing else happens
- **WHEN** a day carries an expiry from a shorter retention **THEN** it is
  re-stamped once with the current one and its prices are untouched
- *Verifies:* `test_a_day_is_stored_once_under_its_date_with_an_expiry`,
  `test_history_is_kept_for_more_than_a_season`,
  `test_days_stored_under_a_shorter_retention_are_given_the_current_one`,
  `test_recent_returns_the_last_days_oldest_first_with_integer_ids`,
  `test_off_still_keeps_the_price_history_but_plans_nothing`,
  `test_prices_keep_every_priced_player_by_id`,
  `test_without_the_squad_the_day_s_prices_are_still_stored`,
  `test_without_the_squad_a_day_already_stored_is_left_as_it_is`

### Requirement: A streak is today's run, and nothing else

A player's streak SHALL be the number of consecutive daily moves in one
direction ending on the newest day — positive rising, negative falling. A flat
day, or a day the player is missing from, ends it; a gap is never bridged.
The history is read by calendar day: a day with no snapshot comes back empty
(`price_history_store.recent`), so Monday's price and Wednesday's are never one
move. Auto-bid reads it up to yesterday and adds today from the morning's read.

#### Scenario: reading the run
- **WHEN** a price rose on each of the last three days **THEN** the streak is 3
- **WHEN** it rose and then fell today **THEN** the streak is −1
- **WHEN** today was flat, or there is one day or none **THEN** it is 0
- **WHEN** a day is missing **THEN** only the moves after the gap count
- *Verifies:* `test_a_rise_on_each_of_the_last_three_days_is_a_streak_of_three`,
  `test_falls_count_negative`, `test_only_the_run_that_ends_today_counts`,
  `test_a_flat_day_ends_the_streak`,
  `test_a_day_without_the_player_ends_the_streak_rather_than_bridging_it`,
  `test_too_little_history_is_no_streak`,
  `test_a_day_with_no_snapshot_comes_back_empty_so_no_streak_bridges_it`,
  `test_recent_can_end_on_a_given_day_with_nothing_stored_yet`,
  `test_a_day_stored_after_until_takes_no_place_in_the_window`

### Requirement: Sell a faller only off the bench, and only if an eleven is left

A squad player falling for `TRADER_SELL_AFTER_FALLS` days or more — or a bench
player projected below `TRADER_DEAD_SF` (300, auto-bid's signing floor),
whatever his price does — SHALL be sold at today's price, weakest projection
first, so the bench that will not do much pays for the risers; unless he starts in the best
eleven the lineup search picks today, the sale would take the squad below
`TRADER_MIN_SQUAD` (16: an eleven, three reserves and two spare — the
league's fifteen binds only the draft), or
the rest would no longer field a full eleven of players the projection expects
to play. Either way he is held, and the plan says why. Good players are kept
for their points; price rotation is for the bench, and the bench is kept.

Nor SHALL a starter of the **last comparable eleven** be sold ("titular de
un once reciente"): losing his place in today's eleven once is not enough.

Why it is needed. The projection behind the eleven changes source around every
round. The Oráculo blend is on when at least 60 % of the players have Oráculo
points for their next game; while a round is in play the clubs still to play
have none for the following round, coverage drops, and the eleven runs on JP
alone — usually the Sunday and Monday of a round weekend (logged: Mon 07/12
0 %, Tue 08 – Sat 12/12 90–100 %, Sun 13/12 47 %). The two sources rank
players differently, so a player at the edge of the eleven can drop out of it
for the switch alone, not for his form. On 13/12 that is what happened to
Revivo: a starter on Saturday with the blend on, on the bench on Sunday with
JP alone, falling for eight days, and sold that morning.

How it works:

1. Every morning the trader stores the best eleven it computed beside the
   day's prices, and whether the blend was on: `price_snapshots/{day}`, fields
   `eleven` and `eleven_blended`.
2. It then looks back over the `TRADER_ELEVEN_LOOKBACK_DAYS` (4) days before
   today and holds the starters of the **newest eleven computed with the blend
   on** (`trader.eleven_to_hold`), besides today's own starters.
3. With no blended eleven in those four days — Oráculo down for a while — it
   holds **yesterday's** eleven instead, whatever its source. With nothing
   stored at all, only today's eleven is held, as before this rule.

The effect, on a round weekend:

| Morning | Blend | Eleven held besides today's |
|---|---|---|
| Sat | on | Friday's |
| Sun | off | Saturday's |
| Mon | off | Saturday's (Sunday's ran on JP alone) |
| Tue | on | Saturday's — Monday was off too |
| Wed | on | Tuesday's |

So a player is sold off the bench only once he has been out of two elevens in
a row computed the same way (with the blend on), or out of two days running
while Oráculo is down. The four-day bound keeps the guard from clinging to an
eleven too old to mean anything.

#### Scenario: a round weekend on JP alone
- **WHEN** Sunday and Monday run with the blend off and a falling bench player
  started Saturday's blended eleven **THEN** he is held on both mornings
- **WHEN** no eleven in the last four days was blended **THEN** yesterday's
  eleven is held; with none stored, only today's
- *Verifies:* `test_the_eleven_held_is_the_last_one_computed_with_the_blend_on`,
  `test_with_no_blended_eleven_in_the_window_yesterday_s_is_held`,
  `test_a_starter_of_a_recent_eleven_is_held_after_he_drops_out`,
  `test_a_live_run_holds_a_faller_who_started_the_last_blended_eleven`,
  `test_the_day_s_best_eleven_is_stored_with_its_prices_and_source`,
  `test_the_day_s_eleven_is_stored_beside_its_prices_with_its_source`,
  `test_recent_elevens_keep_to_the_window_and_skip_days_without_one`

The floor was 14 until 11/11. At 14 every signing was matched by a sale the
next morning — Rioja, the only forward on the bench, the day Adrián Niño was
bid for — and one injury would have left a line without cover. Two spare
players cost the price falls of two bench players; that is the trade.

Nor SHALL a sale leave an outfield line without a reserve: a player outside
the best eleven whom the projection expects to play, in any line he can play,
is the line's cover, and the only one is held ("único suplente de su línea"),
whatever his price or projection. One injury in that line would otherwise
field the eleven a man short. A reserve who cannot play covers nothing, so a
long absence still sells. The keeper's line is left out: a second keeper is
advised on its own (below). On in production (`Rules.keep_line_reserves`).

Nor SHALL a player with a good season be sold for a slump: one scoring
`TRADER_KEEP_PPG` (5.5) points a game or more over at least
`TRADER_KEEP_MIN_GAMES` (5) games is held ("buena temporada (X pts/partido)"),
whether he is falling or projected under the floor. A three-game slump drags
both his price and his projection down, and both come back with him; selling
then locks the loss in. A long absence and a spare keeper still go.

#### Scenario: a good season outlasts a slump
- **WHEN** a bench player scoring 6.2 a game over 14 games falls two days, or
  projects under the floor **THEN** he is held
- **WHEN** he scores 3.0 a game, or has played only 2 games **THEN** he is sold
- *Verifies:* `test_a_falling_player_with_a_good_season_is_kept`,
  `test_a_good_season_also_outweighs_a_low_projection`,
  `test_a_weak_season_or_too_few_games_is_still_sold`

#### Scenario: the line's last reserve
- **WHEN** a falling reserve is the only cover for his line **THEN** he is held
- **WHEN** the line has another reserve **THEN** he can be sold
- **WHEN** the only reserve cannot play **THEN** he covers nothing and a long
  absence still sells him
- *Verifies:* `test_the_only_reserve_of_a_line_is_not_sold`,
  `test_a_second_reserve_of_the_same_line_can_be_sold`,
  `test_an_injured_reserve_covers_nothing_and_can_go`,
  `test_production_rules_keep_line_reserves`

With two keepers in the squad, the one the best eleven leaves out SHALL be
advised for sale whatever his price does: a manager's only keeper cannot be
claused, a second one exposes both. Auto-bid only signs a keeper who would start
(`auto-bid`), so this is the step that flags the one he replaces.

**The only goalkeeper, and the one who starts, SHALL NEVER be sold by the
trader**, for any reason — falling price, low projection or long absence. The
one exception is the **spare keeper**: with two or more keepers, the one the best
eleven leaves out is sold once the starting keeper's clause lock has ended,
behind `TRADER_KEEPER_SALE` (`off` / `dry_run` / `live`, default `dry_run`),
and like any sale only above `TRADER_MIN_SQUAD`: at the floor he is held until
a signing lifts the squad.
Only the exact value `live` sells him, and only through a live trader: the
accepted offer goes through the same `sale_offers` share as any other sale, and
he then counts as gone for the offers step. In `dry_run` the report names him
under "Vendería el portero" and nothing is sold; in any other value he is
advised under "Te aconsejo vender (portero: lo vendes tú)" as before. Every
other keeper the rules below would sell is advised, no offer for him is
accepted, and he still counts towards the squad (and is not among the players
the offers step treats as gone). The owner sells him by hand, from the offers
inbox's buttons or the app. The minimum squad, the
eleven-that-plays guard and the signing hold still apply: a new keeper who drops
out of the eleven for a week is not sold cheap days after he was bought. And
while the starting keeper is inside his own signing hold the old one SHALL be
kept, falling price or not: the new one cannot be claused for those two weeks,
so the old one is free cover, and a clause on him pays above his value.

A player signed less than `TRADER_HOLD_DAYS` (7) ago SHALL NOT be sold, for falling or for projecting
below `TRADER_DEAD_SF`: auto-bid signs on projection at the same 300 floor, so
selling him on the first dip — of price, or of a blend that moves a few points a
day — buys high and sells low. On 22/10 the plan would have sold Yuri five days
after signing him at T4, his blended projection just under 300. The hold reads
the signing date Biwenger returns with the squad; a player with no signing date
is not held.

The hold was 14 days, Biwenger's clause lock, until a read of the league's 148
market flips (`board_archive`, 9/11) found the ones sold within a week up 70–74 %
of the time against 38–60 % for those held 10–21 days, and the most profitable
manager holding about ten. That read was selection-biased — sellers chose when —
so it was checked on `price_snapshots` (23/11): replaying the two-day-fall sale
on 44 league purchases, a 7-day hold beat 14 in 20 of the 22 where they
differ, +4.4 M over 21 days. The keeper cover keeps reading the clause lock itself,
`CLAUSE_LOCK_DAYS` (14): a new keeper cannot be claused for two weeks however
soon a signing may be sold.

A player who cannot be fielded — injured or suspended — SHALL NOT be sold
at all while he cannot play, for projecting below the floor or for a falling
price: the sanction or the injury zeroes his projection and drags his price,
not his worth, and selling then is selling at the bottom. He is weighed again
once he can play. On 25/10 Pape Gueye, sent off the round before,
read as deadwood and only the minimum squad kept him.

**Unless the absence is long.** A bench player Jornada Perfecta marks
injured, suspended or doubtful with an expected return (`estimatedReturn`:
"Principios / Mediados / Finales de \<mes\>", "Vuelta indefinida", "Vuelta
inminente") SHALL be sold, falling or not, once that return misses
`TRADER_ABSENCE_ROUNDS` (2) rounds or more, counted on each pending round's
first kick-off — the moment the eleven freezes — so an international break
costs nothing. An indefinite return is long; without a calendar, 14 days
stand in for two rounds. A shorter absence, or one with no estimate, is held
as above, and a doubtful player coming back soon is not deadwood for his
zero projection. A player priced at the star line or more is never sold for
an absence: the price of the `TRADER_STAR_RANK`-th (40th) most expensive player
in the day's catalogue, or `TRADER_STAR_PRICE` (6.4 M, that line on 9/11) when
the catalogue is not read. A star's
price comes back with him, and he is not bought again at the same price.
The plan names it: "baja larga: vuelve \<estimate\>".

On 9/11 Lemar (fibre tear, "Finales de noviembre", 4.1 M) was sold as
deadwood at SF 1. Counted in rounds he misses only round 13 (20/11) — round 14
starts 27/11 — so under this rule he would have been held.

#### Scenario: short and long absences
- **WHEN** the return misses two rounds, or is indefinite **THEN** he is sold,
  naming the absence
- **WHEN** it misses one round, as across an international break **THEN** he
  is held
- **WHEN** a doubtful player is back within the rounds **THEN** his zero
  projection does not make him deadwood
- **WHEN** he is priced at the star line or above **THEN** no absence sells him
- **WHEN** Jornada Perfecta's estimate is read **THEN** "Finales de
  noviembre" is the 25th, a date up to 60 days past is stale and reads as 0
  (across the new year too: "Finales de diciembre" on 3 January is not next
  December), an earlier one is next year's, indefinite is infinite
- *Verifies:* `test_absence_days_reads_jornada_perfectas_return_estimates`,
  `test_absence_days_reads_a_stale_estimate_across_the_new_year_as_back`,
  `test_the_star_line_is_the_price_of_the_fortieth_most_expensive_player`,
  `test_a_long_absence_is_sold_off_the_bench`,
  `test_an_indefinite_absence_is_sold`,
  `test_a_short_absence_is_held_whatever_his_projection`,
  `test_a_doubt_coming_back_soon_is_not_deadwood`,
  `test_an_absence_is_counted_in_rounds_missed_not_days`,
  `test_two_rounds_missed_is_a_long_absence`,
  `test_a_star_is_not_sold_for_a_long_absence`

When a sale is decided by the projection floor, the plan SHALL name it —
"proyección baja (SF n)", plus the falling days when both apply — not only the
falling price.

Measured and rejected on 15/10: counting a fall only when it beats the day's
market move. On 90 players' season it sold twice as often, won 48 % of trades
against 71 %, and turned the median from +12 % to −0.6 % — the market rises on
most days, so it sold players still gaining value.

#### Scenario: fallers
- **WHEN** a player has fallen two days and the rest still field an eleven
  **THEN** he is sold at today's price
- **WHEN** he starts in the best eleven **THEN** he is held, however he falls
- **WHEN** a sale would leave fewer than the minimum squad **THEN** he is held
- **WHEN** several fallers can be sold **THEN** the weakest projection goes first
- **WHEN** a bench player projects below the floor on a flat price **THEN** he
  is sold, and the plan says why; one who projects well is kept
- **WHEN** a weak player starts because the squad is thin **THEN** he is kept
- **WHEN** the squad already lacks an eleven that plays **THEN** even the bench
  is held
- **WHEN** he has fallen one day **THEN** nothing happens
- **WHEN** a faller was signed under two weeks ago **THEN** he is held, and the
  plan says since when; from day fourteen he can be sold
- **WHEN** a fresh signing's projection drops below the floor **THEN** he is
  held too
- **WHEN** a faller past the hold also projects below the floor **THEN** the
  plan names the projection
- **WHEN** a player has no signing date **THEN** he is not held
- **WHEN** a player is left out by the projection **THEN** he does not count
  towards the eleven
- **WHEN** a keeper meets any sell rule **THEN** he is advised, never sold:
  no offer for him is accepted, he stays in the squad count, and the report
  names him under "Te aconsejo vender"
- *Verifies:*
  `test_a_second_keeper_who_does_not_start_is_advised_not_sold`,
  `test_a_falling_keeper_is_advised_and_stays_in_the_squad`,
  `test_the_report_advises_the_keeper_sale_for_the_owner_to_make`,
  `test_a_live_run_never_accepts_an_offer_for_a_keeper`
- **WHEN** keeper sales are `live` and the starting keeper's clause lock has
  ended **THEN** the spare keeper is sold, once; never the starter, never the
  only keeper; inside the lock he is held
- **WHEN** keeper sales are `dry_run` **THEN** the report names the sale and
  nothing reaches Biwenger; any value other than `live` never sells
- *Verifies:*
  `test_with_keeper_sales_on_the_spare_keeper_is_sold`,
  `test_keeper_sales_never_sell_the_keeper_who_starts`,
  `test_keeper_sales_never_sell_the_only_keeper`,
  `test_keeper_sales_wait_for_the_starting_keepers_clause_lock`,
  `test_keeper_sales_off_by_default_only_advise`,
  `test_keeper_sale_live_accepts_the_spare_keepers_offer_once`,
  `test_keeper_sale_dry_run_reports_what_it_would_sell_and_sells_nothing`,
  `test_keeper_sale_only_acts_on_exactly_live`,
  `test_at_the_squad_floor_the_spare_keeper_waits_for_a_signing`
- **WHEN** the squad holds two keepers **THEN** the one out of the eleven is
  advised on a flat price, never the one who starts, and never below the minimum
  squad; a new keeper who drops out of the eleven is held while the signing
  hold lasts; the old keeper covers a new one for the clause lock, not the
  shorter sale hold
- *Verifies:*
  `test_the_keeper_who_starts_is_never_the_one_advised`,
  `test_a_new_keeper_who_drops_out_of_the_eleven_is_not_sold_days_after_signing`,
  `test_the_old_keeper_is_kept_while_the_new_one_is_clause_protected`,
  `test_the_keeper_cover_follows_the_clause_lock_not_the_sale_hold`,
  `test_the_covering_keeper_is_kept_even_while_his_price_falls`,
  `test_a_second_keeper_still_stops_at_the_minimum_squad`,
  `test_a_player_falling_two_days_is_sold_when_the_rest_still_fields_an_eleven`,
  `test_a_starter_of_the_best_eleven_is_never_sold_however_he_falls`,
  `test_sales_stop_at_the_minimum_squad_so_a_bench_is_left`,
  `test_among_the_fallers_the_weakest_projection_is_sold_first`,
  `test_a_bench_player_projected_low_is_sold_even_on_a_flat_price`,
  `test_a_bench_player_who_projects_well_is_kept_on_a_flat_price`,
  `test_a_starter_is_never_deadwood_however_low_he_projects`,
  `test_deadwood_still_stops_at_the_minimum_squad`,
  `test_with_no_eleven_that_plays_even_the_bench_is_kept`,
  `test_one_day_down_is_not_a_reason_to_sell`,
  `test_a_player_the_projection_leaves_out_does_not_count_towards_the_eleven`,
  `test_a_player_signed_under_two_weeks_ago_is_not_sold_for_falling`,
  `test_the_hold_ends_after_two_weeks`,
  `test_a_fresh_signing_projected_under_the_floor_is_held_too`,
  `test_a_faller_also_under_the_floor_is_sold_naming_the_projection`,
  `test_a_suspended_player_is_not_sold_as_deadwood`,
  `test_a_suspended_player_is_not_sold_for_a_falling_price_either`,
  `test_a_player_with_no_signing_date_is_not_held`

### Requirement: Bid on a riser just over his price

A market player rising for `TRADER_BUY_AFTER_RISES` days or more, projected at
`TRADER_BUY_MIN_SF` or above and not already owned, SHALL be bid his price plus
`TRADER_BUY_MARGIN` — for the line with the fewest players first (a versatile
player counts on every line he can play, `alt_positions` included), then the
best projection, never past `MAX_SQUAD_SIZE` counting the bids already waiting. A goalkeeper is never bought: a
manager's only keeper cannot be claused (league rule, as in
`clausulazo-emergency`), and a second one can. Nor is a riser from a club with
`MAX_PLAYERS_PER_CLUB` (3) already counted — the best eleven's starters, the
day's buys and the bids already waiting count, the bench does not; the same
cap auto-bid applies. Nor is a player the squad held in the last `REBUY_DAYS`
(14), read off the stored squads: on 25/10 the trader bid 1.45M on Moi Gómez,
sold the day before at 1.44M.

#### Scenario: risers
- **WHEN** a riser of three days clears the floor **THEN** he is bid at
  price × 1.03
- **WHEN** he is projected below the floor, or has risen two days **THEN** he
  is not bid
- **WHEN** two risers compete for the wallet **THEN** the better projected wins
- **WHEN** risers compete for one line short of players and one already deep
  **THEN** the short line is bought first
- **WHEN** the riser is a goalkeeper **THEN** he is never bid
- **WHEN** the squad is full **THEN** nobody is bid, and the plan says so
- **WHEN** a riser was in the squad within the last 14 days **THEN** he is
  not bid, and the plan says so
- **WHEN** the morning's waiting bids would fill the squad **THEN** nobody is bid
- **WHEN** a squad player can play two lines **THEN** he counts on both when
  choosing the thinnest
- **WHEN** three of a riser's club start in the best eleven, counting bids
  waiting **THEN** he is not bid, and the plan says so; reserves do not count
- *Verifies:* `test_a_market_player_rising_three_days_is_bid_just_over_his_price`,
  `test_a_riser_from_a_club_already_three_deep_is_not_bought`,
  `test_a_bid_already_waiting_counts_towards_the_club`,
  `test_bench_players_from_a_club_do_not_fill_its_cap`,
  `test_a_riser_below_the_projection_floor_is_not_bought`,
  `test_two_days_up_is_not_yet_a_trend`,
  `test_the_best_projected_riser_is_bought_first`,
  `test_buys_go_to_the_thinnest_line_first`, `test_a_goalkeeper_is_never_bought`,
  `test_a_full_squad_buys_nobody`, `test_bids_already_waiting_count_towards_a_full_squad`,
  `test_a_versatile_player_covers_every_line_he_can_play`,
  `test_a_player_owned_in_the_last_two_weeks_is_not_bought_back`,
  `test_recently_owned_is_who_left_the_squad_in_the_window`

### Requirement: No negative wallet in the two days before a round

Today's sales SHALL count towards today's bids. The wallet MAY end as low as
−`TRADER_NEGATIVE_LIMIT` on an ordinary day, since the whole squad is on sale,
but SHALL NOT end below zero when a round's first match still to be played
falls tomorrow or the day after (Madrid). Biwenger's rule is the balance at
the exact moment a round starts, and the market settles bids around 07:00 the
next morning: a bid placed two days out settles on the eve, and nothing sells
to repair a negative wallet, so it would still be red at the kickoff. On the
kickoff day itself the morning's bids settle after it. Only
rounds still `pending` start; the rest of one under way does not, and a
postponed round — `pending` with most of its games played — starts only with
the games it has left. An unreadable calendar counts as an eve.

#### Scenario: the floor
- **WHEN** no round is near **THEN** a bid may take the wallet negative down to
  the limit, and one past it is skipped
- **WHEN** a round starts tomorrow or the day after **THEN** no bid may leave
  the wallet below zero, however high the limit
- **WHEN** a round starts today **THEN** today is not its eve
- **WHEN** a sale is planned **THEN** its price pays for the day's bids
- **WHEN** a postponed round has played games and one left **THEN** only the
  one left can make a day its eve
- **WHEN** the calendar cannot be read **THEN** the day is treated as an eve
- *Verifies:*
  `test_away_from_a_round_the_wallet_may_go_negative_down_to_the_limit`,
  `test_past_the_negative_limit_the_bid_is_skipped`,
  `test_on_a_round_s_eve_nothing_may_take_the_wallet_below_zero`,
  `test_today_s_sales_pay_for_today_s_buys`,
  `test_a_round_starting_tomorrow_makes_today_its_eve`,
  `test_the_day_before_the_eve_has_no_negative_floor_either`,
  `test_a_round_three_days_out_is_not_its_eve`,
  `test_the_day_a_round_starts_is_not_its_eve`,
  `test_the_rest_of_a_round_already_under_way_does_not_count_as_a_start`,
  `test_a_postponed_round_s_played_games_do_not_make_every_day_its_eve`,
  `test_an_unreadable_calendar_is_treated_as_an_eve`

### Requirement: Bids already waiting are spent, and never repeated

The step SHALL read the owner's waiting bids — auto-bid's of the same morning,
or a retried run's — count their amounts as spent and never bid again on a
player who has one, in both modes. A riser it leaves alone for that reason
SHALL still be named in the summary, with why: on 8/11 auto-bid had bid on two
of the trader's four risers, and a summary naming only the other two read as
wanting different players.

#### Scenario: a retried morning
- **WHEN** a bid is already waiting on a riser **THEN** he is not bid again,
  the waiting amount comes off the wallet, and the summary names him as
  already bid on
- *Verifies:* `test_pending_bids_are_spent_already_and_never_bid_twice`,
  `test_a_retried_run_does_not_bid_again_on_a_player_it_already_bid_on`,
  `test_a_riser_with_a_bid_already_waiting_is_named_not_dropped`

### Requirement: Live sells first, and bids only with money received

In `live` the step SHALL, in this order: accept, for each planned sell, the best
received offer for him alone worth at least `TRADER_MIN_SALE_SHARE` of his
price; list the whole squad at `TRADER_LIST_PERCENT`; then bid on the risers
with the cash plus only the sales Biwenger settled (`status: processed`), minus
the waiting bids, down to the day's floor. An offer for anyone else, for him
together with others, or on loan, is never accepted. A planned sell with no acceptable
offer stays listed and is reported as waiting. Each mutation is attempted once;
a failed accept counts no money, a refused bid is reported and the run goes on.

#### Scenario: the live morning
- **WHEN** a faller has an offer at his price and a riser is in the market
  **THEN** the offer is accepted, the squad listed, the riser bid, in that order
- **WHEN** offers come below the floor, for a kept player, for several
  players, or for a loan **THEN** none is accepted
- **WHEN** the accept fails **THEN** it was sent once and its money buys nothing
- **WHEN** a bid is refused **THEN** it was sent once and the report still goes out
- **WHEN** a planned sell has no offer **THEN** he waits, listed, and the report
  says so
- *Verifies:*
  `test_live_sells_the_faller_lists_the_squad_and_bids_on_the_riser`,
  `test_the_best_offer_at_or_near_the_price_is_taken_for_each_planned_sell`,
  `test_an_offer_below_the_floor_is_not_taken`,
  `test_an_offer_for_a_player_not_being_sold_is_never_taken`,
  `test_an_offer_for_several_players_is_never_taken`,
  `test_a_loan_of_a_planned_sell_is_never_taken`,
  `test_a_sale_biwenger_did_not_settle_buys_nothing_with_its_money`,
  `test_a_refused_bid_is_sent_once_and_the_run_carries_on`,
  `test_a_planned_sell_without_an_offer_waits_listed`

### Requirement: The plan reaches the owner, and touches nothing in dry run

After the offers inbox the digest SHALL plan on the very rows and rounds it
already read and send the plan to Telegram, marked as a simulation, naming
every sale, bid, hold and skip. With fewer days of prices than a buy signal
needs, the message SHALL say so rather than read as a quiet market. The sales,
advised sales and bids SHALL each go as a rich-message table of player, amount
and reason, with the text report as the fallback. Without the
squad's rows the step stands down; a failure in it never costs the digest.

#### Scenario: the morning's trading message
- **WHEN** the mode is `dry_run` **THEN** the day is stored, the plan is sent,
  and no bid, listing or offer decision reaches Biwenger
- **WHEN** only two days are stored **THEN** the message says so
- **WHEN** the step raises **THEN** the digest still completes
- **WHEN** something moves **THEN** each list of moves is a table and the text
  report rides along as the fallback; when nothing moves neither is sent
- *Verifies:*
  `test_the_rich_report_puts_each_list_of_moves_in_a_table`,
  `test_the_rich_report_is_silent_when_nothing_moves`,
  `test_the_report_goes_as_tables_with_the_text_as_fallback`,
  `test_a_dry_run_stores_the_day_plans_and_reports_without_touching_biwenger`,
  `test_short_history_is_said_rather_than_read_as_a_quiet_market`,
  `test_the_report_says_it_is_a_simulation_and_names_every_move`,
  `test_the_trader_plans_on_the_rows_and_rounds_the_digest_already_read`,
  `test_a_failing_trader_never_costs_the_digest`
