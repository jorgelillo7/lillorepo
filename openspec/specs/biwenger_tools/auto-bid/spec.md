# Capability: auto-bid

Daily aggressive auto-bidding on the Biwenger daily market. Cloud Scheduler
posts `POST /market/auto-bid` at 07:15 Madrid. The system reads the rotating
computer-owned free agents Biwenger exposes each morning, attaches SofaScore
(SF) ratings from JP blended with Oráculo, and bids on each — best first —
until cash runs out, then reports the run to Telegram.

- **Source:** `packages/biwenger_tools/api/logic/auto_bid.py`,
  `lineup.py` (`captain_eligible`),
  `packages/biwenger_tools/api/logic/auction_calibration.py`,
  `packages/biwenger_tools/scripts/auto_bid/calibrate.py`,
  `packages/biwenger_tools/api/logic/win_chance.py`,
  `packages/biwenger_tools/scripts/auto_bid/win_chance_backtest.py`
- **Verified by:** `packages/biwenger_tools/api/tests/test_auto_bid.py`,
  `packages/biwenger_tools/api/tests/test_auction_calibration.py`,
  `packages/biwenger_tools/api/tests/test_win_chance.py`

---

### Requirement: Tier-based bid sizing

The system SHALL size each bid from the player's SF rating using four tiers,
each bidding a flat share over Biwenger's cf-base `price` (not `owner.price`),
plus jitter.

| Tier | SF band | Bid |
|---|---|---|
| T1 | SF ≥ 700 | `price × 1.15` |
| T2 | 550 ≤ SF < 700 | `price × 1.08` |
| T3 | 400 ≤ SF < 550 | `price × 1.06` |
| T4 | 300 ≤ SF < 400 | `price × 1.05` |
| skip | SF < 300 | — |

**The shares are set from the market, not by feel.** The first calibration
(27/09, 137 auctions) set +40 / +20 / +10 / +5 % to win most auctions — it
optimised the win rate. Re-measured on 12/10 against 95 auctions with a known
price, the question became value: the managers who gain value pay a median
+0–1 % over the price, a bid of +15 % wins 77 % of the league's auctions, +8 %
65 %, +3 % 47 %; and +15 % at the top would still have won every one of our 14
wins. Under the +40 / +20 / +10 / +5 % ladder we won six, all T3/T4, paying
0.96M over the next best bid (or the price, where nobody else bid — four of the
six). The third reading (22/10, 196 priced auctions) moved only the bottom:
a bid of +0 % wins 4–12 % of the auctions under 5M and +5 % wins 68–72 %, so
most rival bids land in that gap and T4's +3 % sat inside it — two of our
losses went by 2,000–2,500 €. T3 and T4 moved to +6 % and +5 %, just above it;
T1 and T2 did not move, since the contested stars go for +19–35 % and the 19
wins still paid 7.6M over the runner-up. The earlier ladder — the whole wallet for T1, and
`min(price × 1.7 / 1.5 / 1.2, price + 5M / 2M / 500K)` below — had paid 6.36M
over the runner-up across eight wins (Valverde alone 3.24M). The fourth reading
(23/11, 251 priced auctions, 61 since the third) moved nothing: the five
auctions lost since went to bids of +12 to +26 % against ours of +3 to +6 %,
so no share a point or two higher would have won one, and the three wins at
+6 % beat a runner-up at +0 to +1.3 %. The trader
(`market-trader`) buys risers at +3 %, which is where squad trading now lives.

The cut-offs are set against the league as it scores, not a round number: at
800/600 only two players in LaLiga reached T1 and five reached T2, and 24
logged bids over 16 days held one T2 and no T1. At 700/550 T1 holds the
handful of genuine stars and T2 the next nine.

#### Scenario: each tier's share
- **WHEN** a T1 / T2 / T3 / T4 player is priced 26M / 14.3M / 10M / 1M with
  cash to spare
- **THEN** the bid is 29.9M / 15.444M / 10.6M / 1.05M (+ jitter)
- *Verifies:* `test_each_tier_bids_its_share_over_the_price`

### Requirement: A falling player is bid his price and a crumb

When a player's price has fallen `FALLING_DAYS` (2) days running, the tier
SHALL decide only whether he is bid, and the bid SHALL be his price plus
`FALLING_OVERBID` (1 %), plus jitter — never the bare price. The days are read
from the trader's daily snapshots (`price_snapshots`) with today's price from
the morning read appended, unless a retried run finds today already stored.
Without history every bid is priced on its tier, as before, and a failed read
SHALL NOT stop the bidding.

The tiers price what a player is worth to the squad, not where his price is
going, and a falling price keeps falling: 86 % of the fallers in a 10-day cut
of the market fell again, and of 40 league purchases with two days of prices
before them only 2 were of fallers. Ours were 8 of 18 bids, and two of the
three won (Joan García, Koski) lost ~20 % within days. Analítica Fantasy's
ideal bid (`docs/external/analitica-fantasy-api.yaml`, `/biwenger/puja-ideal`)
is the bare value for a falling player; the crumb on top is the owner's rule,
because the bare value is the bid every rival places and a tie goes to the
first.

#### Scenario: falling, not falling, retried, no history
- **WHEN** a T1 player priced 12M has fallen two days **THEN** the bid is
  12.12M, and the label names the fall
- **WHEN** he has fallen one day **THEN** his tier's share applies
- **WHEN** a retried run finds today's prices already stored **THEN** today is
  not counted twice and the fall still reads
- **WHEN** the history cannot be read **THEN** the tier's share applies
- *Verifies:* `test_a_player_falling_two_days_is_bid_his_price_and_a_crumb`,
  `test_one_day_down_is_not_a_fall`,
  `test_a_retry_does_not_count_today_twice`,
  `test_no_price_history_bids_the_tier_as_before`,
  `test_tier_bid_names_the_fall`

### Requirement: A better captain under the cap is bid the tier above

Biwenger only lets a player under 3M captain (`lineup.CAPTAIN_MAX_PRICE`). A
market player under that cap whom JP has in its eleven, and whose SF beats
the best captain the squad can field today (`best_captain_sf`, the same
eligibility as the lineup's, `lineup.captain_eligible`), SHALL be bid the
share of the tier above his own (T3 → T2's +8 %), and the summary SHALL say
"mejor capitán posible <3M". A falling price still wins (price plus
`FALLING_OVERBID`), and the T3/T4 rule that he must make the eleven still
decides whether he is bid at all.

On 9/11 the squad had two players under the cap, Rioja (SF 383) and Koski
(315), so the eleven's captain was a 383 in a league where the captain is
the decision that loses most points against hindsight (~8 a round).

#### Scenario: who gets the upgrade
- **WHEN** a player under the cap beats the squad's best eligible captain
  **THEN** he is bid the tier above
- **WHEN** he does not beat it, costs 3M or more, is out of JP's eleven, or
  the squad cannot be read **THEN** his tier is unchanged
- **WHEN** he is also falling **THEN** the falling rule wins
- *Verifies:* `test_a_captain_upgrade_is_bid_the_next_tiers_share`,
  `test_a_falling_price_still_wins_over_the_captain_upgrade`,
  `test_the_best_captain_is_the_highest_eligible_projection_in_the_squad`,
  `test_only_a_better_captain_under_the_cap_gets_the_upgrade`,
  `test_a_better_captain_on_the_market_is_bid_the_tier_above`
- **WHEN** both he and the squad's best eligible captain have played at least
  `output_check.MIN_GAMES` games and his points per game are the lower
  **THEN** the projection alone does not earn him the upgrade; unmeasured, the
  projection decides
- *Verifies:* `test_a_captain_target_must_not_score_less_than_the_squad_s_captain`

### Requirement: A closed round's unpaid prize counts as cash

When every game of the current round is played and the board does not yet
carry its `roundFinished` entry, auto-bid SHALL add the round's prize to the
cash it bids with: `bonusPoint` (75 k) times the points of the manager in the
mirror position — the last is paid the winner's points
(`league_cash.round_prize`, to the euro on round 11). A tie counts the lower
mirror and bonuses on top are left out, so it never overstates. Any read
failing adds nothing. The summary names the prize. The round counts as paid
when the board carries the payout under any id of its matchday (a split
matchday is paid once, and may be stamped with its other id). Once the round's last game
kicked off more than 36 h ago nothing is added either: the board read is one
page, and in a break the payout scrolls off it while the round is still the
current one, which would count the prize twice.

The prize lands hours after the last match, before tomorrow's 07:00 settles a
bid placed now, and a negative balance only matters at a round's first
kick-off. On 9/11 Aubameyang was skipped at 9.6 M with 4.25 M free and
~6.6 M due that afternoon.

#### Scenario: closed and unpaid, paid, still playing
- **WHEN** the round is closed and unpaid **THEN** its prize is bid with, and
  the summary says so
- **WHEN** the board has paid it, or a game is still to play **THEN** nothing
  is added
- **WHEN** two managers tie **THEN** the lower mirror's points count
- **WHEN** the last game kicked off more than 36 h ago **THEN** nothing is
  added, whatever the board shows
- *Verifies:* `test_a_closed_round_not_yet_paid_counts_its_prize_as_cash`,
  `test_a_round_that_ended_days_ago_adds_nothing_whatever_the_board_shows`,
  `test_a_split_matchday_paid_under_its_other_id_adds_nothing`,
  `test_a_paid_round_or_one_still_playing_adds_nothing`,
  `test_the_round_prize_is_the_mirror_positions_points`,
  `test_a_tie_takes_the_lower_of_the_mirror_points`,
  `test_a_round_is_paid_once_its_round_finished_entry_is_on_the_board`

### Requirement: A player with a bid of ours waiting is not bid again

A player auto-bid logged today, or one any bid of ours is already waiting on
— the trader's included — SHALL be skipped. Bidding again would replace the
earlier price with a tier's.

#### Scenario: the trader bid first
- **WHEN** a bid of ours is waiting on a market player **THEN** auto-bid
  skips him
- *Verifies:* `test_a_player_with_a_bid_already_waiting_is_not_bid_again`

### Requirement: Inclusive lower boundaries

Tier thresholds SHALL be inclusive on the lower end: a player at exactly a
tier's minimum SF lands in that tier, not the one below.

#### Scenario: SF exactly on a boundary
- **WHEN** a player has SF = 700 / 550 / 400 / 300
- **THEN** they land in T1 / T2 / T3 / T4 respectively
- **AND** SF = 299 is skipped (below the T4 floor of 300)
- *Verifies:* `test_tier_boundaries`

### Requirement: No tier bids the whole wallet

A bid that exceeds `remaining_cash` SHALL come back whole, whatever the tier,
for the caller to skip for lack of cash. No single auction is worth the whole
wallet: the market loses an auction, the squad keeps its money. T1 and T2 used
to bid the wallet when short of cash, the mechanism behind the season's
largest overpayments.

#### Scenario: short of cash
- **WHEN** a T1 / T2 / T3 / T4 bid does not fit the wallet **THEN** it comes
  back whole and is never labelled `todo el saldo`
- **WHEN** the wallet does not reach the asking price **THEN** the same
- *Verifies:* `test_no_tier_empties_the_wallet_when_short_of_cash`,
  `test_a_wallet_below_the_price_is_not_bid_as_a_whole`,
  `test_a_top_tier_with_no_cash_is_left_to_the_caller`

### Requirement: Never overspend, and one skip never blocks the next

The system SHALL skip any player whose would-be bid exceeds `remaining_cash`,
without aborting the run — a later, cheaper candidate still gets its bid. Cash
is only decremented by bids that actually land.

#### Scenario: unaffordable top pick does not starve a cheaper one
- **WHEN** cash is 5M and the highest-SF candidate needs 9.6M (and 5M does
  not cover his 8M price) but the next needs 2.4M
- **THEN** the expensive one is skipped (kind `no_cash`) and the cheaper one
  is bid; the run continues
- *Verifies:* `test_run_auto_bid_first_too_expensive_does_not_block_cheaper_next`

### Requirement: Cash already promised to waiting bids is not bid again

`remaining_cash` SHALL start from the account balance minus every bid still
waiting on the market. Biwenger does not take a waiting bid off the balance,
so a second run on the same morning read the full balance again and bid it a
second time — three bids for 13.4M against 8.5M of cash. A failed read of the
waiting bids SHALL stop the run rather than bid on the gross balance.

#### Scenario: a waiting bid shrinks the wallet
- **WHEN** cash is 5M and 3M are already waiting on another player
- **THEN** a 3.15M bid does not fit and the run reports 2M remaining
- *Verifies:* `test_cash_already_promised_to_waiting_bids_is_not_bid_again`

### Requirement: Anti-pattern jitter stays negligible and in range

Every non-skipped bid SHALL carry a random 0–`BID_JITTER_MAX` (1000 €) offset
so amounts do not look botty. The offset SHALL never leave `[0, BID_JITTER_MAX]`
and SHALL never push a bid above the affordability cap.

#### Scenario: jitter bounded over many samples
- **WHEN** the same tier bid is computed 500 times
- **THEN** every offset is within `[0, 1000]` and at least a few distinct
  values appear (randomness is on)
- *Verifies:* `test_tier_jitter_is_within_advertised_range`

### Requirement: Candidate selection

The system SHALL bid only on daily-market (computer-owned) listings, dropping
user-owned listings and players absent from the Biwenger player map. Players
with no JP match are kept with SF = 0. Candidates SHALL be ordered by SF
descending.

#### Scenario: filtering and ordering
- **WHEN** the market mixes computer listings, a user listing, an unmatched
  player, and a player missing from the map
- **THEN** only the valid computer listings survive, sorted SF-desc, unmatched
  kept at SF 0
- *Verifies:* `test_build_candidates_drops_user_listings_and_unmatched_players`,
  `test_build_candidates_sorts_by_sf_descending`

### Requirement: A keeper is signed only to replace the one owned

A goalkeeper on the market SHALL get a bid only when he projects above the
keeper the squad already starts and JP has him in his club's eleven. A
manager's only keeper cannot be claused (league rule, as in
`clausulazo-emergency`); a second one exposes both, so a keeper behind the
current one is skipped — chollo or not — and the summary says who he does not
beat. One who would start is bid as usual, and the summary names the keeper he
replaces; the trader then sells that one (`market-trader`). Without the squad
nothing is skipped: a signal not read must not suppress a bid.

#### Scenario: keepers
- **WHEN** a market keeper projects below the one owned **THEN** no bid, and
  the summary shows "Segundo portero"; the same for a chollo keeper
- **WHEN** he projects above **THEN** he is bid, and the summary names the
  keeper he replaces
- **WHEN** the squad could not be read **THEN** he is bid as before
- *Verifies:* `test_a_keeper_who_would_not_start_gets_no_bid`,
  `test_a_keeper_who_would_start_is_bid_on_and_the_other_is_named`,
  `test_a_chollo_keeper_who_would_not_start_gets_no_bid_either`,
  `test_without_the_squad_a_keeper_is_still_bid_on`

### Requirement: A T3 or T4 player is bid on only if he would make the eleven

A candidate rated T3 or T4 (SF from `TIER_T4_MIN` to under `TIER_T2_MIN`) SHALL
get a bid only when the lineup search would field him in the best eleven if he
joined the squad; otherwise he is skipped and the summary says so
(`🪑 Banquillo … no entraría en tu once`). Below the bid floor no such line is
written — he was never going to get a bid. T1/T2 keep the bench clamp of
`bid_sf`; a chollo is still bid on, since it is bought to sell; without the
squad nothing is skipped.

On 23/10 auto-bid spent 9.65M of 12.44M on three players behind every owned
one at their lines (Cucurella at 5.99M with SF 307). The next morning his
projection rose to 377, enough to be the sixth defender, and the depth rule
bid 5.93M on him again: the depth chart counts a spare, the eleven does not.

#### Scenario: the eleven decides
- **WHEN** a T3/T4 would not make the best eleven **THEN** no bid, and the
  summary shows "Banquillo"
- **WHEN** he would start over someone owned **THEN** he is bid on as before
- **WHEN** he is below the bid floor anyway **THEN** no "Banquillo" line
- *Verifies:* `test_a_bottom_tier_player_behind_every_owned_one_gets_no_bid`,
  `test_a_bottom_tier_player_who_would_start_is_still_bid_on`,
  `test_a_player_below_the_bid_floor_is_not_reported_as_bench`,
  `test_bench_players_from_a_club_do_not_fill_its_cap`

### Requirement: A bid is priced on whether the player will be on a pitch

The tier ladder reads a single SF number, and JP hands a high one to players who
are not going to play — one it leaves out of its projected eleven, and one who is
injured. Read alone, that number sent the top tier after both. Before the
ladder sees a candidate:

- **WHEN** he cannot be fielded at all (injured, banned for anything but a
  card, no fixture) **THEN** he SHALL be skipped, and reported as skipped for
  that reason.
- **WHEN** he is banned for a card (Biwenger's reason names a red or yellow
  card) and has played at least `MIN_GAMES` (5) games **THEN** he SHALL stay a candidate, valued at his
  points per game in JP's hundredths times `SANCTION_RETURN_WEIGHT` (0.75, for
  the game he misses), seen as fit by the bench check, and the summary SHALL
  say he is back from a ban.
- **WHEN** JP leaves him out of its projected eleven, **or** the squad already
  owns better cover at every position he plays (`SQUAD_DEPTH_SLOTS`)
  **THEN** his SF SHALL be clamped to `BENCH_PRICED_SF` so he cannot reach the
  T1 or T2 tiers, and the summary SHALL say the bid was reduced and why.
- **WHEN** he is versatile **THEN** one uncovered position is enough to price
  him at full value — a signing needs one door open, not all of them.
- **WHEN** the squad cannot be read **THEN** bidding SHALL continue on the
  player's own SF, as it did before the signal existed.

The clamp changes what is *paid*, never what is *reported*: the summary shows the
SF JP actually gave him.

#### Scenario: high-SF non-players do not drain the wallet
- **WHEN** the daily market offers an injured SF 900 and a benched SF 900
- **THEN** the injured one is skipped and the benched one is bid for on the T3
  ladder, leaving the rest of the wallet intact
- *Verifies:* `test_build_candidates_flags_bench_and_unavailable_players`,
  `test_bid_sf_caps_a_benched_star_out_of_the_all_in_tier`,
  `test_bid_sf_caps_a_signing_who_would_sit_on_our_bench`,
  `test_bid_sf_leaves_a_real_signing_alone`,
  `test_bid_sf_does_not_annotate_a_player_already_below_the_cap`,
  `test_would_be_bench_needs_every_position_covered`,
  `test_would_be_bench_is_false_when_the_position_is_thin`,
  `test_would_be_bench_is_false_without_a_position`,
  `test_run_auto_bid_skips_the_injured_and_does_not_all_in_the_benched`

#### Scenario: a player out for a card is bought for his return
- **WHEN** the market lists a defender out for a straight red, with 84 points
  in 14 games, and Jornada Perfecta projects him 0
- **THEN** he is a candidate valued at 450 (6.0 × 100 × 0.75), not skipped
  as unavailable; a ban Biwenger does not explain still skips him
- *Verifies:* `test_a_player_out_for_a_card_is_valued_for_his_return`,
  `test_a_returning_player_without_season_output_stays_unavailable`,
  `test_a_returning_player_with_few_games_stays_unavailable`,
  `test_the_lineup_search_fields_a_returning_player`

### Requirement: The market and the squad are measured with one ruler

Both projections this module compares SHALL come from the same blend, built
from the same scale in the same request: the market candidates and the squad
rows they are weighed against.

`_would_be_bench` asks whether a signing would sit behind players already
owned, and that answer sets the bid. Blending one side and leaving the other
on raw Jornada Perfecta tilts every bid the same way, and nothing in the
output would say so — the module spends real money each morning with nobody
watching, so a silent bias is the worst failure mode available to it.

Market candidates are not built by `build_squad_rows`, so they SHALL go
through `rows.build_row` and `rows.enrich_with_custom_prediction` rather than
reading a projection of their own. A second blending path is the same defect
wearing a different shape.

The tier thresholds need no recalibration. The conversion is a percentile map
**into JP units**, so a threshold expressed in those units keeps its meaning
and is simply applied to a better estimate; the ±25% clamp bounds how far any
one player can move.

#### Scenario: the blend decides a signing the raw rate would have refused
- **WHEN** Oráculo rates a market keeper far above the two already owned, while
  JP ranks him below both
- **THEN** on the raw rates he is bench and draws no bid, and once both sides
  carry the blend he breaks into the depth chart
- **WHEN** the Oráculo read failed and there is no scale
- **THEN** every projection is the raw JP rate, identical to an unthreaded call
- *Verifies:* `test_the_market_and_the_squad_are_ranked_on_one_scale`,
  `test_without_a_scale_every_projection_stays_raw_jp`

### Requirement: No more than three players from one club

A candidate from a club that already has `MAX_PLAYERS_PER_CLUB` (3) starters
in the squad's best eleven SHALL draw no bid, chollos included, and the summary
SHALL say so (🏟️). The bench does not count — three weak reserves from a club
must not cost the bid on a good one. Bids placed earlier in the same run — and,
on a retry, the ones already logged — count when the signing would start. A
bad day for one club costs every starter owned from it. When the squad could not be read the cap SHALL NOT apply: a signal that is
missing never suppresses a bid.

#### Scenario: the club cap
- **WHEN** the best eleven already starts three of a candidate's club **THEN**
  he is skipped and the summary names the cap; a candidate from another club
  is bid
- **WHEN** the club's players in the squad are reserves **THEN** they do not
  count and the bid goes out
- **WHEN** two candidates from a club two-deep are on the market **THEN** only
  the first is bid
- **WHEN** the squad read fails **THEN** the cap is off and bids go out
- *Verifies:* `test_a_club_already_three_deep_in_the_squad_gets_no_bid`,
  `test_bids_placed_in_the_same_run_count_towards_the_club`,
  `test_without_the_squad_the_club_cap_does_not_hold_bids_back`,
  `test_bench_players_from_a_club_do_not_fill_its_cap`

### Requirement: The chollos trade buys to sell, with pocket money

A player on Oráculo's `chollos` shortlist SHALL be bid `price +
CHOLLO_MARGIN` — a thin margin over the asking price, on **every** chollo in
the day's market rather than a selection among them.

The bid is weak on purpose. Biwenger sells to the highest offer, so anyone who
actually wants the player outbids it; the ones that land are the ones nobody
else bid on, which is the premise of the trade rather than a flaw in it. The
daily ceiling and the owner's manual cancel in the app are the second and
third guards, not the first.

That shortlist is excluded from the projection bonus for the opposite reason
it is used here: it ranks by price rather than quality, and its players will
not be fielded. Buying them is a different question from fielding them.

Membership SHALL NOT depend on the player carrying a projection. Oráculo's
projections fill up as the matchday approaches — 67 players three days out,
260 six hours later, 497 on the eve — while the shortlists are published from
the start. Resolving a market player only through the projections left the
shortlists invisible from Monday to Wednesday, which is most of the trading
week: the chollo was on the list and in the market, and we could not see him.
The shortlist entries carry their own names, so they are indexed separately
and consulted when no projection matches.

Being on a list is still not a number. A player found this way has
`oraculo_matched` False and no points, and contributes nothing to any
projection — the market path asks a different question and only it is
answered.

The speculative path SHALL sit outside `tier_bid` rather than inside it with a
loosened clamp. `bid_sf` holds a would-be substitute down to
`BENCH_PRICED_SF` because the ladder once spent the wallet on a benched star; a
chollo is that same shape with a different intent — a little, knowingly,
rather than everything, mistakenly. A flat price bypasses the clamp for this
path alone, where weakening the clamp would reopen the original bug for every
candidate. Nothing about the player's projection is consulted: the trade does
not care whether he plays.

Cash SHALL be reserved before the ladder starts, sized from the chollos
actually on offer that morning. "Whatever is left over" is usually nothing,
because the ladder spends best-first, so leftovers would fire the trade only
on days it was not needed.

The reserve SHALL yield to the ladder, down to T3 and no further: where a
signing at `TIER_T3_MIN` or above fits the wallet but not beside the reserve,
the reserve gives way exactly as far as that bid needs. One genuine star beats
three lottery tickets; skipping a 2.2M signing to keep a 950K lottery ticket
alive is the trade backwards.

Below T3 it SHALL hold. There the ladder is buying squad filler — SF 300 to
399, bid at 1.03× the asking price — and a ticket with an explicit exit is
worth more than a marginal body. The line falls at T3 because that is where
the ladder stops buying players for the eleven and starts buying depth.

No exit code is needed. `/ofertas` rule 5 — `sf < TIER_T3_MIN and roi_pct > 0
→ ACEPTAR` — is already the shape of a chollo bought to trade, and `roi_pct`
means the purchase price is known. A chollo whose projection climbs past
`TIER_T3_MIN` reaches rule 3 instead, which is correct: he stopped being a
trade and became a squad decision.

#### Scenario: the day's speculation, and what outranks it
- **WHEN** a chollo is in the market and the ladder has taken its man
  **THEN** he is bid his asking price plus the margin
- **WHEN** he is on the shortlist but Oráculo has projected nobody yet
  **THEN** he is still recognised and still bid on
- **WHEN** a T1 does not fit the wallet **THEN** he is skipped and the
  speculation still goes ahead
- **WHEN** a T3-or-better bid fits the wallet but not beside the reserve
  **THEN** the reserve yields and the signing goes through
- **WHEN** the same is true of a bottom-tier bid **THEN** the reserve holds and
  the chollo is bought instead
- **WHEN** more chollos are on offer than the daily allowance **THEN** only
  `CHOLLO_MAX_BIDS` are placed
- *Verifies:* `test_a_chollo_is_carried_off_the_shortlist_onto_the_candidate`,
  `test_a_chollo_bid_is_the_asking_price_plus_a_thin_margin`,
  `test_a_chollo_never_reaches_the_expensive_tiers`,
  `test_the_reserve_is_sized_on_the_day_s_own_chollos`,
  `test_the_reserve_never_exceeds_the_wallet`,
  `test_a_chollo_is_bought_with_cash_the_ladder_left_reserved`,
  `test_a_top_tier_short_of_cash_is_skipped_not_paid_with_the_wallet`,
  `test_the_reserve_yields_rather_than_block_a_real_signing`,
  `test_the_reserve_still_yields_to_a_third_tier_signing`,
  `test_the_reserve_holds_against_a_bottom_tier_signing`,
  `test_the_trade_can_be_switched_off_without_a_deploy`,
  `test_a_good_chollos_day_cannot_turn_the_wallet_into_bench_filler`

### Requirement: Idempotent retries

Cloud Scheduler retries 5xx responses. The system SHALL log each placed bid to
`auto_bid_log/{YYYY-MM-DD}/bids` (one doc per player id, with the tier that
priced it, `tier_label`, and an `expires_at` TTL of 400 days, so a whole
season's bids can be reviewed) and SHALL skip any player already in today's
log before bidding, so a retried half-run does not double-bid.

#### Scenario: retry does not re-bid
- **WHEN** a player is already in today's log and still matches a tier
- **THEN** no bid is placed for them
- *Verifies:* `test_run_auto_bid_skips_already_bid_today`, `test_log_bid_writes_expected_document`,
  `test_the_bid_log_keeps_the_tier_and_lasts_a_season`

#### Scenario: Firestore outage degrades safely
- **WHEN** the dedup log read raises
- **THEN** the system proceeds with an empty dedup set (worst case: a rare
  double-bid on retry) rather than skipping every candidate
- *Verifies:* `test_already_bid_ids_returns_empty_set_on_firestore_error`

### Requirement: The day's market is kept with what was done with each listing

Every run SHALL write `market_snapshots/{day}`: each listing (player, price,
when listed, seller, `None` for the computer's, our SF, and the rivals who
could want him, `contenders`) and, per
candidate, what was done: `bid` with its amount and tier, or the skip's kind
with its tier and amount where it has them. A skip reason otherwise lives only
in that morning's Telegram message, and no bidding rule can be checked against
the players it let go. Both are keyed by player id, and a pass SHALL write only
the players it saw, each entry whole: a later pass with nothing new, or a
smaller market, never wipes what an earlier pass recorded, and a retry's
`already_bid` SHALL NOT overwrite the pass that bid. The write carries `expires_at`, 400 days on, and SHALL never stop the
bids.

A rival is a contender for a listing (`rival_contenders`) when the newest
balance in `league_snapshots` covers the price and his squad from the
morning's capture holds fewer players in that line than 1-4-4-2 needs
(`LINE_NEED`). It is recorded only: no bid reads it until the monthly review
shows auctions are won by contenders (`measurements.md`). An unreadable
snapshot leaves the contenders empty and never delays a bid.

#### Scenario: the market and its outcomes
- **WHEN** a run ends **THEN** every listing and every candidate's outcome is
  stored for the day
- **WHEN** a second pass sees a player already bid **THEN** the first pass's
  bid stays
- **WHEN** Firestore refuses **THEN** nothing raises
- *Verifies:* `test_the_day_s_market_is_kept_with_what_was_done_with_each_listing`,
  `test_a_second_pass_does_not_overwrite_the_first_pass_s_bid`,
  `test_a_later_pass_adds_to_the_day_and_replaces_only_its_own_players`,
  `test_a_failed_market_snapshot_never_stops_the_bids`,
  `test_each_listing_carries_the_rivals_who_could_want_him`,
  `test_unreadable_snapshots_leave_the_contenders_empty_and_the_bids_alone`,
  `test_a_rival_with_the_cash_and_a_short_line_is_a_contender`,
  `test_a_rival_whose_balance_is_unknown_is_left_out`,
  `test_the_newest_snapshot_with_each_part_is_read`,
  `test_a_player_with_no_known_position_has_no_contenders`,
  `test_a_manager_key_that_is_not_an_id_is_skipped_not_fatal`

### Requirement: Every bid's outcome is written back

The market trader's bids SHALL be logged in the same `auto_bid_log`, with
`source` `trader` (auto-bid's carry `auto_bid`); a failed log write never costs
the bid. Each morning the digest SHALL settle the last three days' unsettled
bids from the board it read: the first market auction for that player closed
after the bid and within three days gives `won`, `winning_bid`, `winner`,
`winner_id`, `runner_up` and `closed`, merged so the log's own fields stay. A
bid with no matching auction stays unsettled, never marked lost; a settled bid
is not written again.

#### Scenario: outcomes
- **WHEN** the auction closed after the bid **THEN** the outcome names the winner,
  the winning bid and the runner-up; **WHEN** it closed before **THEN** nothing
- **WHEN** no auction matches **THEN** the bid stays unsettled
- **WHEN** the trader bids **THEN** the bid is logged as the trader's
- *Verifies:* `test_a_won_bid_records_the_winning_bid_and_the_runner_up`,
  `test_a_lost_bid_names_the_winner`,
  `test_an_auction_closed_before_the_bid_does_not_settle_it`,
  `test_settling_writes_the_outcome_and_keeps_the_log_s_fields`,
  `test_a_bid_with_no_matching_auction_stays_unsettled`,
  `test_a_settled_bid_is_not_written_again`,
  `test_the_trader_s_bids_are_logged_beside_auto_bid_s`,
  `test_a_failed_log_write_never_costs_the_bid`

### Requirement: The evening reviews the day's waiting bids

At the kick-off job's last two ticks of the evening (23:30 and 23:45), `BID_RECHECK`
(`off` / `dry_run`, default `dry_run`) SHALL review the waiting bids once a day:
a bid on a player Jornada Perfecta rules out, or does not have in its eleven,
at that read is named for withdrawal (whatever he was at bid time, which the
log does not keep). Free cash alone is not news: it was there nearly every
night and drowned the one message that matters.
A review that fails on a read or a send lets the evening go, so 23:45 tries
again. It never acts on Biwenger: the withdraw call is not in the SDK, so there is no
`live` yet, and the owner acts in the app.

#### Scenario: the review
- **WHEN** it is the evening's last tick **THEN** the review runs, once;
  **WHEN** any other tick or `off` **THEN** it does nothing and opens no session
- **WHEN** a waiting bid's player is out or dropped **THEN** he is named
- **WHEN** no waiting bid is hit by news **THEN** nothing is sent, whatever
  cash is free
- **WHEN** the 23:30 review fails **THEN** its claim is released and 23:45 runs it
- **THEN** no bid is placed or raised
- *Verifies:* `test_the_review_is_due_only_at_the_evening_s_last_tick`,
  `test_a_bid_on_a_player_ruled_out_or_dropped_is_named`,
  `test_the_review_reads_each_waiting_bid`,
  `test_the_review_says_nothing_when_nothing_changed`,
  `test_the_review_never_acts_on_biwenger`,
  `test_the_review_can_be_switched_off`,
  `test_a_failed_review_releases_the_evening_for_the_next_tick`,
  `test_the_review_runs_at_the_last_two_ticks_only`



If Biwenger rejects one bid (4xx), the system SHALL log it and continue to the
next candidate; only successful bids count and decrement cash.

#### Scenario: mid-run rejection
- **WHEN** the first bid is rejected and the second accepted
- **THEN** both are attempted, bid count is 1, cash drops only by the
  successful bid
- **WHEN** a bid ends in a 5xx or a timeout **THEN** its money is kept aside, since it may
  have gone in
- *Verifies:* `test_run_auto_bid_continues_when_biwenger_rejects_a_bid`,
  `test_a_bid_with_no_answer_keeps_its_money_aside`

### Requirement: Telegram summary is delivered and HTML-safe

The system SHALL send one Telegram summary per run listing placed bids and
skips (with a distinct icon per skip kind: 💸 no-cash, 🔁 already-bid,
⚠️ biwenger-reject, ⏭️ tier-low), plus totals. Every dynamic value SHALL be
HTML-escaped so Telegram's HTML parser cannot misread a `<`, `>` or `&` and
drop the whole message. When bot credentials are absent, the summary SHALL be
skipped but the run SHALL still return its full result. When Telegram refuses
the summary, the error SHALL propagate (route → 500) rather than fail silently.

#### Scenario: user content is escaped
- **WHEN** a skip line contains `puja 14.000.000 € > cash 3.000.000 €` or a
  player name like `<Player & Co>`
- **THEN** the payload renders `&gt;`, `&lt;`, `&amp;` with no unescaped `>`
  left, and `<b>` tags stay balanced
- *Verifies:* `test_format_telegram_text_html_escapes_user_content`,
  `test_format_telegram_text_no_cash_skip_shows_sf_and_tier`

#### Scenario: the trader bids for a player cash left out
Auto-bid never bids above the cash and the trader may go below zero away from a
round (`market-trader`), so in the daily digest the two can disagree on one
player minutes apart.
- **WHEN** the digest's first pass leaves someone out for want of cash **THEN**
  its bids are placed at once and its summary is held until the trader has run
- **WHEN** the trader bid for one of them **THEN** his line, in the full summary
  or the one-line one, says so with the amount
- **WHEN** nobody was left out for cash, or the run is not the digest's **THEN**
  the summary is sent at once
- *Verifies:* `test_the_trader_s_bid_is_named_beside_the_player_cash_left_out`,
  `test_a_summary_that_leaves_someone_out_for_cash_can_be_held`,
  `test_a_summary_with_nobody_left_out_for_cash_is_not_held`

#### Scenario: missing credentials vs delivery failure
- **WHEN** the bot token is empty **THEN** no send happens, result still returned
- **WHEN** the send raises `TelegramDeliveryError` **THEN** it propagates
- *Verifies:* `test_run_auto_bid_skips_send_when_telegram_creds_missing`,
  `test_run_auto_bid_raises_when_telegram_send_fails`

### Requirement: The shares can be re-measured against the market

`scripts/auto_bid/calibrate.py` SHALL rebuild the season's settled market
auctions from the league board — winner, winning bid, the losing bids shown
(at most three) — price each at the asking price of the day before it closed,
and report, per price band, the share of auctions each overbid would have won
and the smallest whole-percent share winning 70 / 80 / 90 % of them, beside
the shares `auto_bid.py` bids today. It is read-only.

The report measures and does not decide: auctions are split by price and the
tiers by projection, so which band a tier's players fall in is a judgement.
A share wins an auction when `price × (100 + p) > winning bid × 100` — integer
maths, so a boundary never moves on float rounding.

#### Scenario: the auctions, the price, the rates
- **WHEN** the board holds a settled auction **THEN** its winner, winning bid,
  runner-up and our bid are read, and last season's are left out
- **WHEN** an auction closed on the 22nd **THEN** it is priced on the 21st
- **WHEN** overbids of 0–9 % are on record **THEN** +8 % is the least that
  wins eight in ten
- **WHEN** we won an auction **THEN** what we paid over the next best bid (or
  the price, if nobody else bid) counts as left on the table
- *Verifies:* `test_auctions_come_off_the_board_with_winner_and_losing_bids`,
  `test_last_seasons_auctions_are_left_out`,
  `test_price_on_reads_the_day_before_the_auction_closed`,
  `test_win_rate_counts_the_bids_a_share_would_have_beaten`,
  `test_share_to_win_finds_the_smallest_share_reaching_the_target`,
  `test_left_on_the_table_is_what_we_paid_over_the_next_best`,
  `test_overbid_by_winner_takes_the_median_per_manager`

### Requirement: The chance a bid wins can be backtested against the board

`api/logic/win_chance.py` SHALL estimate the chance that a bid of price ×
(1 + s) beats every rival, as Π over rivals (1 − pᵢ + pᵢ · Fᵢ(s)). Here pᵢ is
the share of past settled auctions the rival bid in, and Fᵢ(s) the share of
his past overbids strictly below s, shrunk toward the league's overbids with
`SHRINK_K` = 5 auctions. A rival whose known cap is below the bid never beats
it; caps without the listing's price are refused. Shares are compared at six
decimals, so an exact round overbid ties. `scripts/auto_bid/win_chance_backtest.py`
SHALL fit the model on the auctions closed strictly before each one, and report how often the shares for a
25 / 50 / 75 % chance beat the best rival bid, beside a flat share fitted as a
quantile of the earlier auctions. It is read-only.

The backtest measures and does not decide: auto-bid's shares stay the tier
shares until a reading shows the model wins as often as it says while paying
less. The reading and its verdict are in
`docs/technical/backend/measurements.md`.

#### Scenario: who bid, how often, by how much
- **WHEN** the board holds a settled auction **THEN** every bidder shown, the
  winner included, is kept by id, oldest auction first
- **WHEN** a rival never bid **THEN** he never beats us
- **WHEN** the share rises **THEN** the chance does not fall, and a bid tied
  with a rival's usual one is not a win
- **WHEN** a rival has few bids of his own **THEN** the league's habit
  weighs on his
- **WHEN** a rival's cap is under the bid **THEN** he cannot top it, and
  caps without a price are refused
- **WHEN** a rival bid exactly +15 % on a 500 k price **THEN** a +15 % bid
  ties and loses
- **WHEN** a rival is not in the model **THEN** he is no threat
- **WHEN** a target chance is asked **THEN** the smallest share in 0.5 %
  steps reaching it is returned, or none past +100 %
- *Verifies:* `test_sales_keep_every_bidder_and_the_winner_oldest_first`,
  `test_a_rival_who_never_bids_never_beats_us`,
  `test_the_chance_rises_with_the_share`,
  `test_a_tie_with_his_usual_bid_is_not_a_win`,
  `test_few_bids_of_his_own_lean_on_the_league`,
  `test_a_rival_without_the_cash_cannot_top_the_bid`,
  `test_caps_without_a_price_are_refused`,
  `test_an_exact_round_share_ties_on_any_price`,
  `test_a_rival_missing_from_the_model_is_no_threat`,
  `test_share_for_finds_the_smallest_share_that_reaches_the_target`,
  `test_share_for_gives_up_past_double_the_price`

### Requirement: A bid placed by hand meets the same limits and lands in the same log

`scripts/snipe_bid.py` places one bid by hand. Before bidding it SHALL refuse
an amount under the player's price or over the puja máxima, counting our own
waiting bid on that player back into the limit (Biwenger takes it off
`maximumBid`, and raising it frees it again); an unread `maximumBid` refuses.
A bid that, won, would leave the balance negative SHALL say so in its report.
A placed bid SHALL be logged to `auto_bid_log/{day}/bids` with
`source="manual"`, so the digest settles its outcome and auto-bid leaves the
player alone that day; a failed log write is reported, never hidden.

#### Scenario: limit, shortfall, log
- **WHEN** the amount passes `maximumBid` plus our own waiting bid on him
  **THEN** nothing is bid and the report says the limit
- **WHEN** a won bid would leave the balance at −18.3 M **THEN** the report
  carries that figure
- **WHEN** the bid is placed **THEN** it is logged under the player's id with
  `source="manual"`, and a second bid on him the same day rewrites that doc
- *Verifies:* `test_above_the_maximum_bid_is_refused`,
  `test_raising_our_own_bid_counts_what_it_already_holds`,
  `test_an_unread_maximum_bid_refuses`,
  `test_a_bid_past_the_cash_warns_with_the_shortfall`,
  `test_logs_to_the_days_bids_as_manual`,
  `test_a_second_call_overwrites_the_same_document`,
  `test_a_second_bid_the_same_day_replaces_the_log_doc_whole`,
  `test_a_dry_run_bids_and_writes_nothing`,
  `test_a_refusal_comes_before_any_bid`,
  `test_our_waiting_bid_is_raised_within_the_limit_it_frees`,
  `test_a_bid_that_does_not_read_back_is_retried_and_never_placed_twice`,
  `test_a_failed_log_write_is_reported_not_raised`
