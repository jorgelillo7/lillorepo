# Capability: daily-digest

The 07:15 Madrid cron orchestration (`POST /digests/daily`): send the squad +
market images to Telegram, then chain the lineup, auto-bid, the "Cláusulas"
summary of the starters who can be claused soon (`league-cash` spec) and any offer worth
accepting. This is
the capability the project SLO covers.

**Why 07:15.** Biwenger's market turns over at 07:00: auctions close at 07:00
sharp (each listing's `until`) and the day's free agents are listed between
07:02 and 07:05 (read on 7 and 8 November 2026). 07:15 is the earliest tick
that sees the new market with a margin for a late batch. Bids are secret and
the highest wins, so the hour does not win auctions; it breaks ties ("a tie goes
to the bid placed first") and puts the morning's market, cash and clause
reach in front of the owner nearly two hours sooner. Jornada Perfecta
republishes overnight (23:00–03:30 in the same week's runs), so the earlier
hour reads the same projection.

- **Source:** `packages/biwenger_tools/api/logic/digests.py`,
  `orchestration.py`
- **Verified by:** `packages/biwenger_tools/api/tests/test_digests.py`

---

### Requirement: End-to-end within the SLO

The daily digest SHALL complete end-to-end in ≤ 5 minutes wall-clock (the
project SLO). It chains: JP fetch + Biwenger session + market read + N bids +
Firestore log writes + 2 Telegram photos + 1 summary. Each step has its own
timeout; the SLO is the total observed end-to-end. A run over 5 minutes, or a
morning whose summary never arrives, burns the budget.

The budget, in practice: the Cloud Run cold start (min-instances 0) is part
of it, about 5–10 s thanks to the pre-compiled `python-base` image, and drift
there is worth investigating; Biwenger flakes and JP cache misses take about
30 s combined; the rest is headroom. There is no automated alerting (an
accepted gap, see `STATUS.md`): the owner notices a missing morning message,
and the run is diagnosed in Cloud Logging.

### Requirement: One digest per Madrid day

The digest SHALL run at most once per Madrid day, however many times its
trigger arrives. Cloud Scheduler delivers at least once: one tick reached the
service twice, forty seconds apart, and the second run bid the cash the first
had already promised. `digest_runs/{day}` is taken inside a Firestore
transaction (`logic/digest_runs.py`); a delivery that finds the day taken
SHALL return `already_ran` without reading Biwenger or posting to Telegram.
A run that raised SHALL leave the day open for a retry, and one that never
finished SHALL stop blocking after fifteen minutes.

#### Scenario: a duplicate delivery does nothing
- **WHEN** the day is already done or a run started under fifteen minutes ago
- **THEN** the digest returns `already_ran` and no step runs
- *Verifies:* `test_a_second_delivery_on_the_same_day_does_nothing`,
  `test_a_finished_run_blocks_the_day`,
  `test_a_run_under_way_blocks_a_duplicate_delivery`,
  `test_a_day_with_no_run_yet_may_start`

#### Scenario: a failed or abandoned run can be retried
- **WHEN** the day's run raised, or has been running for fifteen minutes
- **THEN** the next delivery runs the digest
- *Verifies:* `test_a_run_that_raises_is_marked_failed_so_it_can_be_retried`,
  `test_a_failed_run_may_be_retried`,
  `test_a_run_that_never_finished_stops_blocking_once_stale`,
  `test_a_run_is_marked_done_when_it_completes`

### Requirement: One session, each read once

Every step of the digest SHALL run on the one Biwenger session the digest
opened — auto-bid included, which no longer logs in on its own — and that
session SHALL answer a repeated read of a round, the owner's squad or the
market from the first read (`logic/read_once.py`). The calendar alone was
read some fifteen times a morning, against an account window the phone app
shares.

What is kept SHALL never outlive a write that could change it: any write but
a lineup, an unresolved bid or a listing re-reads the squad (an offer the
trader accepted must be gone from the offers step's squad), and any write but
a lineup re-reads the market. Pending bids, received offers, cash and the
saved lineup are read after writes in the same digest and SHALL never be kept.
A failed or empty read SHALL NOT be kept, so the next step gets its own try.

#### Scenario: a morning reads each thing once
- **WHEN** the digest runs its sections, lineup, auto-bid, trader and offers
- **THEN** each round is read once, the squad once, and auto-bid gets the
  digest's session
- *Verifies:* `test_run_daily_reads_each_round_and_the_squad_once_and_shares_its_session`,
  `test_run_auto_bid_uses_the_context_it_is_handed`,
  `test_each_round_is_read_once`,
  `test_squad_and_market_are_read_once_across_lineup_and_bids`

#### Scenario: a sale forces a fresh squad
- **WHEN** a write that can move a player runs (an accepted offer, a clause,
  an admin operation), even one that raised
- **THEN** the next squad read goes to Biwenger
- *Verifies:* `test_a_write_that_can_change_the_squad_forces_a_fresh_read`,
  `test_a_write_that_failed_still_forces_a_fresh_read`,
  `test_listing_the_squad_for_sale_drops_the_market`

#### Scenario: what follows a write is always read live
- **WHEN** pending bids, offers, cash or the saved lineup are read twice
- **THEN** both reads reach Biwenger, and a failed or empty read is retried
- *Verifies:* `test_reads_that_follow_writes_are_never_kept`,
  `test_a_failed_or_empty_read_is_not_kept`

### Requirement: Ordered sections, then bidding

`run_daily` SHALL send both images ("Mi equipo", then "Mercado") **before**
running auto-bid, so the chat reads squad → market → bids. It then chains the
trading plan (`market-trader`), on the rows and rounds already read, the lineup,
and last the offers inbox, accept-only, handed the players the trader sells — so
the two never sell the squad below its minimum between them (`offers-inbox`).

The lineup SHALL be set after the trader's sales, on the squad they leave: set
before them, a reserve sold moments later left his place empty on Biwenger until
the next lineup. It SHALL be set before the offers inbox, which reads the saved
eleven, and once more when that step accepts an offer alone.

The lineup step SHALL reuse the context the digest already built, so chaining it
costs no second JP + Biwenger round-trip, and SHALL be switchable off by
`DAILY_LINEUP_ENABLED` without a deploy — it writes to Biwenger every morning,
and a step that writes needs a switch that does not require a release. Missing Telegram credentials SHALL
short-circuit the whole run with `reason = telegram_credentials_missing` and no
sends.

When the trader sells, `run_daily` SHALL run auto-bid a second time after it,
with the cash the sales raised, and report it as `auto_bid_after_sales`. On
9/11 Lemar's 4.17 M sat unused until the next morning while Aubameyang had
been skipped for cash minutes before. The first pass's bids are in its log
and every waiting bid is skipped, so nothing is bid twice; while auto-bid is
paused there is no second pass either. A second pass that bids nothing SHALL
send nothing, since its skips are the first summary's, word for word, unless
Biwenger refused a bid (`test_a_quiet_run_whose_bid_is_refused_says_so`).

When auto-bid's first pass leaves a player out for want of cash, its summary
SHALL go out after the trader's step, whether that step worked or not, so it can
name the trader's bid for him (`auto-bid`). A summary that cannot be sent SHALL
NOT stop the digest.

#### Scenario: happy path ordering
- **WHEN** credentials are present and both images send
- **THEN** 2 images go out, then `run_auto_bid` is called once, then the
  trader, the lineup and the offers inbox with the trader's sells; the summary
  carries each step's result
- *Verifies:* `test_run_daily_chains_auto_bid_after_sending_images`,
  `test_run_daily_chains_offers_inbox_after_auto_bid`,
  `test_the_trader_runs_before_the_offers_and_hands_them_its_sells`,
  `test_auto_bid_runs_again_with_the_money_the_trader_raised`,
  `test_no_sale_means_no_second_auto_bid_pass`,
  `test_a_quiet_run_that_bids_nothing_sends_nothing`,
  `test_a_quiet_run_that_bids_still_reports`

#### Scenario: a summary held for the trader
- **WHEN** auto-bid held its summary **THEN** it is sent once, after the
  trader, with the trader's bids; with none when the trader failed
- **WHEN** sending it fails **THEN** the digest goes on and says so in `error`
- *Verifies:* `test_the_held_auto_bid_summary_goes_out_with_the_trader_s_bids`,
  `test_a_trader_that_fails_does_not_cost_the_held_summary`,
  `test_a_held_summary_that_cannot_be_sent_never_sinks_the_digest`

#### Scenario: no credentials
- **WHEN** Telegram credentials are missing
- **THEN** nothing is sent and the result reason is
  `telegram_credentials_missing`
- *Verifies:* `test_run_daily_skips_send_when_telegram_creds_missing`

### Requirement: The morning interrupts only for what needs acting on

`run_daily` SHALL NOT send the league's squad values, and SHALL send an offer
only when it is scored ACEPTAR — plus one line naming those the squad floor
holds back — no other DUDOSO, no "descartadas" summary.

Both are available on demand (`/comparar`, `/ofertas`), and a briefing that
arrives with six to eight messages every morning trains its reader to skim
past the one that matters. The squad values also cost a squad read per
manager for a number that barely moves from one day to the next.

#### Scenario: a quieter morning
- **WHEN** the digest runs **THEN** no league value ranking is built or sent
- **WHEN** the offers step runs **THEN** it asks for accept-only mode
- *Verifies:* `test_run_daily_sends_no_league_value_snapshot`,
  `test_run_daily_chains_offers_inbox_after_auto_bid`

Each message SHALL lead with its conclusion, and a step with nothing to do
SHALL send nothing, or one line when that line carries news. The lineup
message leaves the clause freeze to the "Cláusulas" message (`league-cash`),
which carries it. An auto-bid run that bids nothing always sends one line, so
that a morning without bids does not read like a run that failed: which bids
Biwenger refused, who did not fit in the cash and from what bid, or else how
many players were looked at and left out. An auto-bid step that fails SHALL
say so in the chat, with the way to repeat it. A trading plan that moves nothing sends nothing;
one that sells, buys, waits or advises the keeper sale keeps its full report,
since those are the reports watched before a switch goes `live`. The
on-demand commands keep their full detail.

#### Scenario: a morning with nothing to do is short
- **WHEN** the digest sets the lineup **THEN** its header names the round and
  the next one, without the clause freeze
- **WHEN** auto-bid bids nothing in the digest **THEN** it sends one line; when
  it bids, the full summary
- **WHEN** Biwenger refuses every bid **THEN** the line is a warning that names
  the players
- **WHEN** auto-bid raises inside the digest **THEN** the chat gets a warning and
  the digest goes on
- **WHEN** the trading plan moves nothing **THEN** it sends nothing
- *Verifies:* `test_the_digest_s_line_leaves_the_freeze_to_the_clauses_message`,
  `test_a_digest_run_that_bids_nothing_is_one_line`,
  `test_a_digest_run_that_bids_nothing_says_how_many_it_looked_at`,
  `test_a_digest_run_with_a_bid_already_waiting_does_not_say_there_is_none`,
  `test_a_digest_run_whose_bids_biwenger_refused_warns`,
  `test_run_daily_swallows_auto_bid_failure_and_still_returns_digest_summary`,
  `test_a_digest_run_that_bids_keeps_the_full_summary`,
  `test_a_morning_with_no_move_says_nothing`,
  `test_a_plan_that_moves_nothing_sends_nothing`

### Requirement: A squad image carries what the squad is worth

`build_table_image` SHALL add the summed cf-base price of its rows to the
header when asked, and SHALL NOT do so by default.

The same renderer draws the market, where the rows are other people's players
and a total would answer a question nobody asked. Squad views opt in: "Mi
equipo", each rival in `/analizar`, and the digest's team section.

The figure is the same cf-base price the Precio column shows and `/comparar`
ranks by, so the header and the table can never disagree.

#### Scenario: the total, and rows that lack a price
- **WHEN** rows carry prices **THEN** the header shows their sum
- **WHEN** a row has no price **THEN** it counts as zero rather than raising
- *Verifies:* `test_total_value_sums_the_cf_base_prices`,
  `test_total_value_keeps_one_decimal_when_there_is_one`,
  `test_total_value_survives_rows_without_a_price`,
  `test_build_table_image_renders_with_the_total_shown`

### Requirement: A failing step never sinks the digest

An image failure SHALL fall back to a text note per-image and the digest SHALL
continue (mercado + auto-bid still run). A failure of one section's render
SHALL degrade only that section to a note. Auto-bid and offers failures SHALL
be swallowed into the summary (`error` key) while the route stays 200 OK. A
top-level failure SHALL send a Telegram alert before propagating — no silent
failures.

The second opinion SHALL be the most expendable step of all. `build_context`
reads Oráculo once per request and SHALL degrade to Jornada Perfecta alone on
any failure — the index comes back empty, `oraculo_ok` false, and every reader
already treats an empty index as "no opinion on anybody".

The read SHALL log how many of Oráculo's players carry points, as a warning
when their share is under `ORACULO_MIN_COVERAGE`, so a blend that is off for
lack of points is said and not discovered.

The same read also derives `oraculo_scale`, the JP/Oráculo percentile map,
once from the whole `biwenger_players` population
(`custom_prediction.global_scale`) — never per table. It shares the index's
fallback exactly: there is no state where the index survives a failure but
the scale does not, or the reverse. Every reader that threads the index
through to a row builder threads `oraculo_scale` alongside it, so the same
player blends to the same number wherever this context's rows end up
rendered.

The catch there is deliberately broad rather than typed to `OraculoError`.
Oráculo is read out of a page we do not control, so the likely failure is a
shape change surfacing as `KeyError` or `TypeError`, not the network error the
SDK raises. Catching only the typed one would take the 07:15 digest down for a
source the design calls optional.

A step that produces a **message of its own** SHALL also say in the chat that
it died, the way a dead image section does. Swallowing is about protecting the
rest of the digest, not about hiding: the league value step logged and said
nothing on its first real failure, and the silence read as a feature that had
never shipped.

#### Scenario: photo fails, digest continues (22–23/06 regression)
- **WHEN** both `sendPhoto` calls fail
- **THEN** each degrades to a text fallback, auto-bid still runs, `sent = 0`
- *Verifies:* `test_run_daily_continues_to_auto_bid_when_first_photo_fails`,
  `test_send_image_or_text_fallback_sends_text_on_telegram_delivery_error`

#### Scenario: one section render fails
- **WHEN** the "Mi equipo" render raises
- **THEN** only the market image is sent, the team section becomes a note,
  auto-bid still runs
- *Verifies:* `test_run_daily_market_survives_team_section_failure`

#### Scenario: downstream step fails
- **WHEN** auto-bid or the offers inbox raises
- **THEN** the error is captured in the summary and the digest is not lost
- *Verifies:* `test_run_daily_swallows_auto_bid_failure_and_still_returns_digest_summary`,
  `test_run_daily_swallows_offers_inbox_failure`

#### Scenario: the second opinion is unreachable, or unreadable
- **WHEN** the Oráculo read raises the SDK's own error, from either endpoint
- **THEN** the context carries an empty index, `oraculo_scale` is `None`,
  `oraculo_ok` is false, and `build_context` returns normally
- **WHEN** it raises something the SDK never declared, as a shape change would
- **THEN** the same, rather than propagating into the digest
- **WHEN** the index reads fine but deriving the scale from it raises
- **THEN** the same degradation, not a half-broken context with an index and
  no scale
- *Verifies:* `test_an_oraculo_error_leaves_the_index_empty_and_does_not_raise`,
  `test_an_oraculo_error_from_predictions_is_caught_too`,
  `test_a_shape_change_at_the_provider_is_caught_too`,
  `test_a_failing_global_scale_degrades_to_jp_alone_without_raising`,
  `test_low_points_coverage_is_logged_as_a_warning`

#### Scenario: top-level failure alerts
- **WHEN** the inner run raises (e.g. Biwenger 5xx during build_context)
- **THEN** a "Digest diario falló" Telegram message is sent before the error
  propagates
- *Verifies:* `test_run_daily_notifies_telegram_when_inner_raises`

### Requirement: The morning lineup is a floor, not the best one

Setting the lineup at 07:15 exists so a player who arrives overnight is fielded
without anyone opening the app. It SHALL NOT be treated as the optimal moment:
Biwenger freezes **the whole eleven at the round's first kick-off**
(`settings.lineupRoundChanges = 0`, `biwenger-official-rules.md`), and Jornada
Perfecta keeps moving its projection until then. The last word is the
kick-off lineup (`auto-pick-lineup`, "The lineup is set half an hour before the
round's first kick-off"); the morning one is what stands if that tick fails.

An earlier version of this requirement chose one fixed hour over waking near
each kick-off, on the premise that Biwenger locks each player at his own
match. Under that premise a tick near every kick-off was needed; with one
deadline a round, a single self-gating tick is enough.

#### Scenario: lineup step
- **WHEN** the digest runs and `DAILY_LINEUP_ENABLED` is on
- **THEN** the lineup is set from the digest's own context, after the trader
- **WHEN** the trader sells a player **THEN** the lineup is picked on a fresh read
  of the squad, without him
- **WHEN** the offers step accepts an offer alone **THEN** the lineup is set again
- **WHEN** it is off **THEN** the step is skipped and reported as `disabled`
- *Verifies:* `test_the_lineup_is_set_after_the_trader_s_sales`,
  `test_the_lineup_reads_the_squad_again_after_a_sale`,
  `test_the_lineup_is_set_again_when_an_offer_is_accepted_alone`

---

### Requirement: A late digest raises an alarm

From 07:30 Madrid (`digest_runs.OVERDUE_AT`), the kick-off tick SHALL check the
day's `digest_runs` document: a run not `done` and not yet reported SHALL log
`Daily digest overdue.` at ERROR, the line the run alarm (`infra/monitoring.tf`,
an email) matches, send one Telegram line, and mark the day `overdue_alerted`
so later ticks stay quiet. The mark never blocks a late run of the digest.

#### Scenario: the alarm
- **WHEN** the digest is not done by 07:30 **THEN** it is overdue; before 07:30,
  done, or already reported **THEN** it is not
- **WHEN** it is overdue **THEN** the marker line is logged and Telegram told, once
- *Verifies:* `test_a_digest_not_done_by_half_past_seven_is_overdue`,
  `test_before_half_past_seven_nothing_is_overdue`,
  `test_a_done_digest_or_one_already_reported_is_not_overdue`,
  `test_the_alarm_logs_the_marker_the_alert_policy_matches`,
  `test_the_alarm_fires_once_a_day`,
  `test_a_new_day_s_document_with_only_the_alarm_still_lets_the_digest_run`

### Requirement: A projection far from real output is flagged

Every row carries what the competition catalogue already loaded says the player
has done (`points`, `games` from `playedHome` + `playedAway`, `points_per_game`,
`fitness`, `price_increment`), at no extra read. After the market section the
digest SHALL rank the squad and the market by projection and by points per game
(players with at least `output_check.MIN_GAMES` games) and send one note naming
the squad's players whose two ranks differ by half the population or more. It
is a check and changes no decision; ranks are compared rather than values
because the catalogue's scoring is not established to be the league's. A
failure never costs the digest.

#### Scenario: the check
- **WHEN** projection and output agree **THEN** nobody is flagged; **WHEN** a
  high projection meets low output, or the reverse, **THEN** he is flagged
- **WHEN** he has played too few games **THEN** he is not evidence
- **WHEN** the digest runs **THEN** the note is sent when anything is flagged
  and a failure leaves the digest whole
- *Verifies:* `test_a_row_carries_the_catalogue_s_real_output`,
  `test_a_player_with_no_games_has_no_points_per_game`,
  `test_agreement_flags_nobody`,
  `test_a_high_projection_with_low_output_is_flagged`,
  `test_a_low_projection_with_high_output_is_flagged`,
  `test_too_few_games_is_not_evidence`,
  `test_only_the_asked_players_are_reported`,
  `test_the_message_names_each_flag_and_says_it_is_a_check`,
  `test_the_digest_sends_the_output_check_for_the_squad`,
  `test_a_failing_output_check_never_costs_the_digest`

### Requirement: The morning keeps what it read

After every step that moves money, the digest SHALL keep what it read
(`daily_record.run`), each part guarded so one failing never costs the others or
the digest: the board's newest page into `board_archive` (`league-scraper`); the
last three days' bid outcomes (`auto-bid`); and `league_snapshots/{day}`, every
manager's cash rebuilt from the board and its archive, and Jornada Perfecta's
word on every player it knows (`jp`: `status`, estimated `return`,
`in_lineup`), which JP overwrites daily. The day's document is kept 400 days, a
season and its review. That costs one extra board read a morning and no other
Biwenger call. Rivals' squads with clause, cost and lock come from the
projection capture's reads (`projection-ledger`).

The day's run SHALL store what it returned as `digest_runs/{day}.summary`,
written after the status and on its own, so a summary Firestore refuses never
leaves the day open to a second run.

#### Scenario: the record
- **WHEN** the digest runs **THEN** the record runs after the offers step and its
  result is in the summary; **WHEN** it fails **THEN** the digest still returns
- **WHEN** a record part fails **THEN** the parts after it still run
- **THEN** the cash snapshot needs no read beyond the board page
- **WHEN** the run finishes **THEN** the status is written first, then the
  summary, storable (sets as lists, keys as strings); a refused summary is logged
- *Verifies:* `test_the_digest_keeps_its_record_after_the_money_steps`,
  `test_a_failing_record_never_costs_the_digest`,
  `test_one_failing_step_never_costs_the_others`,
  `test_the_cash_snapshot_is_rebuilt_from_the_board_with_no_extra_read`,
  `test_jornada_perfecta_s_word_on_every_player_is_kept_for_the_day`,
  `test_the_digest_s_decisions_are_stored_with_its_run`,
  `test_finishing_stores_the_status_then_the_summary`,
  `test_a_summary_that_cannot_be_stored_never_costs_the_status`,
  `test_the_summary_is_made_storable`

---

### Requirement: Config-driven auto-bid pause

While today is before `AUTO_BID_PAUSED_UNTIL` (an `YYYY-MM-DD` config value),
the digest SHALL skip bidding, post a pause note carrying the resume date, and
still run the offers analysis and send both images. A past or malformed date
SHALL leave bidding enabled — a typo must never silently disable it. No deploy
is needed to pause or resume.

#### Scenario: paused, expired, and malformed
- **WHEN** the date is in the future **THEN** auto-bid is skipped, a "pausadas"
  note with `/pujar` is posted, offers + images still run
- **WHEN** the date is past **THEN** bidding runs
- **WHEN** the date is malformed **THEN** bidding runs
- *Verifies:* `test_run_daily_skips_auto_bid_while_paused`,
  `test_run_daily_runs_auto_bid_once_pause_expired`,
  `test_run_daily_ignores_malformed_pause_date`
