# Capability: offers-inbox

Analyse received transfer offers and recommend accept / reject / doubtful per a
tier- and market-aware algorithm, then present each to Telegram with decide
buttons.

- **Source:** `packages/biwenger_tools/api/logic/offers.py`
- **Verified by:** `packages/biwenger_tools/api/tests/test_offers.py`

---

### Requirement: Sell recommendation algorithm

`recommend` SHALL classify an offer as **RECHAZAR / DUDOSO / ACEPTAR** from two
independent axes — what the offer is worth in money, and what the squad loses in
football — never letting one stand in for the other:

- T1 (star) is never sold by default; a star with an indecent over-market offer
  becomes DUDOSO.
- T2 starters (fixed titular) are rejected — even when not explicitly marked
  starter.
- A useful T3 with a heavy loss (≥ 25% under what was paid) is rejected, unless
  the market pays a strong premium over cf-base (loss-aversion override).
- Bench/discard players with a profit, or any offer clearly above market, are
  accepted; offers clearly below market are rejected (sell publicly instead).
- Ambiguous T4/no-tier or fair-market projection cases fall through to DUDOSO.

#### Scenario: representative decisions
- **WHEN** a star / T2 starter / heavy-loss T3 / below-market offer is seen
- **THEN** RECHAZAR (with the noted overrides)
- **WHEN** a bench profit or clearly-above-market offer is seen **THEN** ACEPTAR
- **WHEN** the market data is ambiguous **THEN** DUDOSO
- *Verifies:* `test_recommend_rejects_star_player`, `test_recommend_rejects_t2_starter`,
  `test_recommend_rejects_t2_even_when_not_marked_as_starter`,
  `test_recommend_rejects_useful_player_with_heavy_loss`,
  `test_recommend_loss_aversion_overridden_by_strong_market_premium`,
  `test_recommend_star_with_indecent_offer_becomes_doubtful`,
  `test_recommend_accepts_bench_warmer_with_profit`,
  `test_recommend_accepts_offer_clearly_above_market`,
  `test_recommend_rejects_offer_clearly_below_market`,
  `test_recommend_doubtful_for_rotation_with_fair_offer`,
  `test_recommend_catchall_returns_doubtful`

#### Scenario: tier labels
- **WHEN** labelling by SF **THEN** each band names a *projection* ("Proyección
  top / alta / media / baja", "Sin proyección") and never a squad role
- *Verifies:* `test_tier_label_boundaries`

#### Scenario: scoring reads the number the offer card displays
- **WHEN** the offered player's row carries a blended prediction
  (`custom_prediction`) alongside its raw JP rate
- **THEN** `_score_offer`'s `sf` — which drives both the tier label and the
  recommendation — is the blend, never the raw rate underneath it
- *Verifies:* `test_score_offer_scores_on_the_displayed_prediction_not_the_raw_jp_rate`

`run_offers_inbox` SHALL build `my_team` — the row-set `_score_offer` reads
`sf` from — with the caller's Oráculo index and scale, or `sf` reading the
blend is a promise the row-set underneath never keeps. Once threaded, the
tier boundaries `_recommend` cascades on (`ab.TIER_*`) apply to the blended
`sf` exactly as they do to a raw JP one — the recommendation is expected to
change when the blend moves a player across one of them, which is the point
of running a second opinion, not a regression.

#### Scenario: the inbox scores on the same blend the table shows
- **WHEN** the offered player's blended `sf` crosses a tier boundary that his
  raw JP rate did not
- **THEN** the recommendation follows the blended tier, not the raw one
- *Verifies:* `test_run_offers_inbox_scores_the_offer_on_the_blended_projection`

### Requirement: One squad between the offers and the trader

The offers inbox SHALL NOT recommend selling the squad below
`TRADER_MIN_SQUAD`. The players the trader sells or has listed that morning
count as gone; the room left goes to the ACEPTAR offers furthest over the
market, and the rest become DUDOSO, saying the floor is why. Bids still waiting
do not count — an auction can be lost — and a sale the trader already closed
is not subtracted twice, since the squad read no longer holds him. The digest
names the offers held back this way in **one message, without buttons**
("📥 N ofertas aparcadas · tienes 14 jugadores; vender te deja sin suplentes"),
the offers as a rich-message table of player and amount, highest first, with
the text list as its fallback: they were worth
taking alone and hiding them would hide the trade-off, but on 25/10 three
cards with buttons for offers the squad could not take distracted more than
they told. `/ofertas` still shows each in full. The reason names the trader
only when he is selling someone. An offer for a player the trader is selling keeps its verdict and
says the trader has him listed. An unread squad holds nothing back.

A starter whose eleven barely notices his sale reads "Titular con recambio",
with what the eleven loses — never "Fondo de armario", which contradicts the
role line above it.

#### Scenario: the floor
- **WHEN** the trader sells two of seventeen and two more offers score ACEPTAR
  **THEN** both become DUDOSO naming the minimum
- **WHEN** room is left for one **THEN** it goes to the offer furthest over the
  market
- **WHEN** the offer is for a player the trader sells **THEN** it stays ACEPTAR
  and says so
- **WHEN** offers are held back by the floor **THEN** the digest names them in
  one line without buttons, and the reason mentions the trader only if he sells
- **WHEN** the squad could not be read **THEN** nothing is held back
- **WHEN** a starter with cover scores ACEPTAR on profit **THEN** the reason
  says "Titular con recambio" and the SF the eleven loses
- *Verifies:*
  `test_offers_that_would_take_the_squad_below_its_minimum_are_held_back`,
  `test_the_room_left_goes_to_the_offer_furthest_over_the_market`,
  `test_an_offer_for_a_player_the_trader_sells_says_so_and_stays_accepted`,
  `test_parked_offers_go_as_a_table_with_amounts_that_do_not_break`,
  `test_offers_held_back_by_the_floor_arrive_as_one_summary_line`,
  `test_the_floor_reason_names_the_trader_only_when_he_sells`,
  `test_an_unread_squad_holds_no_offer_back`,
  `test_a_sale_the_trader_already_closed_is_not_counted_twice`,
  `test_a_starter_with_cover_is_not_called_squad_filler`

### Requirement: Squad depth outranks the projection band

A player's JP projection says how well he is expected to *score*; it does not say
what the squad loses if he *leaves*. The recommendation SHALL price the second
question separately, by re-running the auto-pick optimizer over the squad without
the player under offer:

- **WHEN** no legal eleven can be formed without him **THEN** RECHAZAR
  regardless of the money — an unfilled slot is a flat -4 on the round.
- **WHEN** he is in the current eleven and the best eleven loses at least
  `XI_LOSS_REJECT` (150) projected SF without him **THEN** RECHAZAR, unless the
  offer clears `STAR_OVERRIDE_OVER_MARKET_PCT`, which steps it back to DUDOSO.
- **WHEN** the loss is smaller **THEN** the money rules decide, and the verdict
  names the size of the hole and the replacement rather than offering
  "decide según tu necesidad de cash" alone.
- **WHEN** the signal cannot be computed **THEN** the money rules SHALL behave
  exactly as they did without it.

The optimizer SHALL be invoked through `lineup.xi_snapshot`, which runs the same
search as `pick_lineup` with none of its observation side effects: `provider_watch`
records the promotions actually bet on each morning, and counterfactual runs must
not write to that audit trail. The replacement named to the user SHALL be taken
from the diff of the two elevens, so it is by construction the player the SF
difference measures — not the best squad member at that position, who is usually
already on the pitch.

The search is exhaustive backtracking (~0.13 s per solve on a 15-man squad,
~3.2 s at `MAX_SQUAD_SIZE`) and `/ofertas` is chained onto
`/digests/daily`, which holds a 5-minute end-to-end SLO. Two bounds SHALL apply:

- The baseline eleven is solved **once per inbox**, not once per offer.
- An offer for a player **not** in the current eleven SHALL NOT be solved at all
  — every depth rule requires `is_starter`, so the work cannot change its verdict.
- Past `_DEPTH_BUDGET_S` of wall-clock across the inbox, the signal SHALL degrade
  to unavailable and the money rules SHALL decide alone.

#### Scenario: an irreplaceable starter is not sold on good numbers
- **WHEN** a first-choice goalkeeper projecting 404 is offered +20% over what was
  paid and +2% over cf-base, and the only other keeper projects 12
- **THEN** RECHAZAR, stating the SF the eleven would lose
- *Verifies:* `test_recommend_rejects_starter_whose_replacement_cannot_cover`,
  `test_recommend_rejects_when_selling_breaks_the_eleven`,
  `test_recommend_downgrades_irreplaceable_starter_on_an_indecent_offer`,
  `test_recommend_lets_replaceable_starter_be_sold`,
  `test_recommend_without_depth_signal_keeps_old_behaviour`,
  `test_xi_impact_prices_a_scarce_position_higher_than_a_covered_one`,
  `test_xi_impact_flags_the_squad_that_cannot_field_an_eleven_without_him`,
  `test_xi_impact_survives_an_optimizer_failure`,
  `test_xi_impact_names_the_player_who_actually_comes_in`,
  `test_xi_impact_respects_the_deadline`,
  `test_a_non_starter_offer_never_pays_for_the_search`,
  `test_a_starter_offer_does_pay_for_the_search`

#### Scenario: the message names the replacement
- **WHEN** an offer is rendered **THEN** it carries the player's role in the
  squad, the SF the eleven would lose, and the name of the player who would take
  his place
- *Verifies:* `test_xi_impact_names_the_player_who_actually_comes_in`

#### Scenario: the replacement's SF is the number his own row displays
- **WHEN** the replacement's row carries a blended prediction alongside its
  raw JP rate
- **THEN** `replacement_sf` is the blend, so the "Recambio: X (SF n)" line
  never quotes a number the projection column no longer shows for him
- *Verifies:* `test_xi_impact_reports_the_replacement_s_displayed_score_not_the_raw_jp_rate`

### Requirement: Starter detection is resilient

`_starter_ids` SHALL read the actual Biwenger lineup
(`get_current_lineup_player_ids`), not the auto-pick lineup, and SHALL swallow
an SDK failure (recommendation still works, treating no one as a confirmed
starter).

#### Scenario: source and failure
- **WHEN** starters are needed **THEN** the Biwenger current lineup is used
- **WHEN** that fetch fails **THEN** it degrades without breaking the run
- *Verifies:* `test_starter_ids_pulls_from_biwenger_lineup_not_pick_lineup`,
  `test_starter_ids_swallows_sdk_failure`

### Requirement: A rejected offer does not interrupt anyone

Listing a squad on the market returns one offer per listed player, so the inbox
answered with fifteen notifications to say "no" fourteen times. A RECHAZAR is a
decision the algorithm has already made with the squad in front of it; what is
left in it is knowing it happened, not a button.

- **WHEN** an offer scores RECHAZAR and `OFFERS_MUTE_REJECTED` is on (default)
  **THEN** it SHALL NOT get its own message.
- **THEN** every muted offer SHALL still appear in a single digest message,
  named, with its amount and the reason, ordered by amount descending — muted,
  never dropped, so an offer worth taking against the advice stays visible.
- **THEN** that digest SHALL carry no decide buttons: overriding a reasoned no
  belongs in the Biwenger app, not in a mistap on a notification.
- **WHEN** `OFFERS_MUTE_REJECTED` is off **THEN** every offer gets its own
  message with buttons, as before.

#### Scenario: a squad listed on the market
- **WHEN** the inbox holds one sellable offer and several rejected ones
- **THEN** one message with buttons for the sellable one, plus one digest for
  the rest
- *Verifies:* `test_a_rejected_offer_does_not_get_its_own_message`,
  `test_muting_can_be_turned_off_without_a_deploy`,
  `test_the_muted_digest_still_names_every_offer_and_its_price`,
  `test_the_muted_digest_replaces_the_per_offer_messages`,
  `test_an_actionable_offer_still_arrives_with_its_buttons`,
  `test_run_offers_inbox_sends_one_message_per_actionable_offer`

### Requirement: Only a purchase of one player gets a verdict

An offer for several players, or one that is not a purchase (a loan), SHALL be
DUDOSO, say so, and send the owner to the app: every signal here compares the
amount with one player sold for good.

#### Scenario: an offer the signals cannot read
- **WHEN** it asks for two players, or its type is `loan` **THEN** it is DUDOSO
  whatever its amount, and it is never accepted alone
- *Verifies:* `test_an_offer_for_two_players_or_a_loan_is_left_to_the_owner`,
  `test_auto_accept_never_takes_an_offer_that_is_not_one_player_sold`

### Requirement: The morning may accept an offer without the tap

The digest's offers step SHALL accept, without the owner, the offers that clear
every rail, behind `OFFERS_AUTO_ACCEPT` (`off` / `dry_run` / `live`, default
`dry_run`). The rails (`auto_accept_picks`):

- the verdict is already ACEPTAR and the squad floor did not hold it back;
- it buys that one player outright;
- the player is outside the best eleven and outside the lineup saved on
  Biwenger, is not a goalkeeper, and is not one the trader is selling;
- one offer per player, his best; offers furthest over the market go first;
- after each pick, on the squad that is left: still at `TRADER_MIN_SQUAD` or
  more (counting the trader's sales as gone), still an eleven that plays, still
  a reserve in every outfield line;
- without the best eleven (an unavailable solve) nothing is picked.

Only the exact value `live` accepts. Each accept is attempted once (LP-12); one
that fails or that Biwenger does not settle as `processed` falls back to its
card with buttons. An accepted offer is reported in one message with no
buttons. In `dry_run` the card arrives as before, with buttons and a line that
says it would have been accepted. `/ofertas` never auto-accepts.

#### Scenario: accepting alone
- **WHEN** a bench player's offer scores ACEPTAR **THEN** it is picked;
  **WHEN** he starts in the best eleven or the saved lineup, is a keeper, is the
  trader's, is held by the floor, or the eleven is unknown **THEN** it is not
- **WHEN** two offers would take a line's last reserve or the squad under the
  floor **THEN** only the first is picked; **WHEN** one player has two offers
  **THEN** only his best
- **WHEN** live **THEN** it is accepted once and reported without buttons;
  **WHEN** the accept fails **THEN** it is not retried and the card is sent
- **WHEN** `dry_run`, any other value, or `/ofertas` **THEN** nothing is accepted
- *Verifies:* `test_auto_accept_takes_a_bench_player_s_accepted_offer`,
  `test_auto_accept_never_takes_a_starter_of_the_best_eleven`,
  `test_auto_accept_never_takes_a_player_in_the_saved_lineup`,
  `test_auto_accept_never_takes_a_goalkeeper`,
  `test_auto_accept_only_takes_offers_scored_accept_and_not_held`,
  `test_auto_accept_leaves_the_trader_s_sales_to_the_trader`,
  `test_auto_accept_stands_down_without_the_best_eleven`,
  `test_auto_accept_keeps_the_last_reserve_of_a_line`,
  `test_auto_accept_rechecks_the_minimum_squad_after_each_sale`,
  `test_auto_accept_takes_one_offer_per_player_the_best`,
  `test_auto_accept_live_accepts_once_and_says_so_without_buttons`,
  `test_auto_accept_dry_run_says_what_it_would_do_and_keeps_the_buttons`,
  `test_auto_accept_acts_only_on_exactly_live`,
  `test_auto_accept_never_runs_on_demand`,
  `test_a_failed_auto_accept_is_tried_once_and_falls_back_to_the_card`

### Requirement: A decision is recorded on the offer it settled

Tapping ✅ or ❌ used to answer with a second message — "Oferta Aceptada · id
1657307609 · estado final: processed" — naming neither the player nor the
price, so the reader correlated an id against the message above it.

- **WHEN** a decision succeeds **THEN** the bot SHALL write the verdict across
  the **offer message itself**, keeping the offer readable underneath. That
  message already carries the player, the price, what was paid and what was
  advised, which is the whole record in one place.
- **THEN** the stamp SHALL be applied only **after** the api call returns.
  The outcome is Biwenger's to confirm, and stamping "ACEPTADA" on a transfer
  that was refused is a message that lies. A failure leaves the offer
  unstamped and still posts its error.
- **THEN** the echoed body SHALL be HTML-escaped before being sent back.
  Telegram delivers it as plain text and it re-enters an HTML message; an
  unescaped `&` in a player's name drops the whole thing.
- **WHEN** Telegram sends no `text` (a media message, or an older offer)
  **THEN** the banner alone SHALL be sent rather than an empty edit.
- **WHEN** Biwenger settles on a status other than the one the decision asked
  for **THEN** `run_offer_decision` SHALL say so; otherwise it SHALL stay
  silent, the verdict on the offer being the record.

`extract_webhook_callback` SHALL carry the tapped message's `text`. Telegram
always sends it; it was being discarded, which is why the confirmation had
only an id to quote.

#### Scenario: accepting an offer
- **WHEN** ✅ is tapped and the api succeeds **THEN** the offer message reads
  "OFERTA ACEPTADA" above the offer it settled, and no second message is sent
- **WHEN** the api fails **THEN** no verdict is stamped and the error is posted
- *Verifies:* `test_accepting_writes_the_verdict_onto_the_offer_message`,
  `test_rejecting_says_so_rather_than_reusing_the_accept_banner`,
  `test_a_failed_decision_leaves_the_offer_unstamped`,
  `test_the_echoed_offer_text_is_escaped_before_it_goes_back_out`,
  `test_a_verdict_without_the_original_text_is_still_sent`,
  `test_run_offer_decision_stays_quiet_when_biwenger_agrees`,
  `test_run_offer_decision_speaks_up_when_biwenger_settles_elsewhere`,
  `test_a_rejection_settling_as_rejected_is_not_a_surprise`,
  `test_extract_webhook_callback_carries_the_tapped_message_text`,
  `test_extract_webhook_callback_defaults_the_text_when_absent`

### Requirement: Every received offer is kept, with what became of it

Biwenger withdraws a market offer after two days and a manager's after seven,
so the inbox SHALL write each scored offer to `received_offers/{offer_id}`
every time it is read: the player, the amount, who offered (`offerer_id`,
`None` for the public market), the player's value, what he cost and when, his
SF, whether he starts and what the eleven loses, the deadline, and our
recommendation. A decision that Biwenger settled as asked SHALL add
`decision`, `decided_by` (`owner` for a tap, `auto` for `OFFERS_AUTO_ACCEPT`)
and `decided_at`. Each write carries `expires_at`, 400 days on. A failed write
SHALL never stop the inbox or the decision.

#### Scenario: an offer and its fate
- **WHEN** the inbox is read **THEN** each offer is stored with who made it
  and our verdict
- **WHEN** the owner's tap settles **THEN** the decision is added without
  erasing the offer; an auto-accept is recorded as `auto`
- **WHEN** Firestore refuses **THEN** nothing raises
- *Verifies:* `test_each_offer_is_kept_with_who_made_it_and_our_verdict`,
  `test_the_decision_is_added_without_erasing_the_offer`,
  `test_a_failing_write_never_raises`,
  `test_a_malformed_inbox_entry_does_not_cost_the_others`,
  `test_the_inbox_and_a_settled_decision_are_logged`,
  `test_an_auto_accepted_offer_is_logged_with_who_decided`

### Requirement: Inbox delivery

`run_offers_inbox` SHALL send one Telegram message per offer (with decide
buttons), skip malformed offers (empty `requestedPlayers`) without crashing, and
on an empty inbox stay silent in digest mode but send "📭 Sin ofertas…" when
`notify_empty=True` (on-demand). With `only_accept=True` — the digest — it
SHALL send only the offers scored ACEPTAR, and nothing for the rest: no
message of their own and no "descartadas" summary. An invalid decision SHALL raise;
`run_offer_decision` SHALL forward a valid one to the SDK.

#### Scenario: per-offer send, empty modes, decision
- **WHEN** offers exist **THEN** one message each; a malformed one is skipped
- **WHEN** the inbox is empty **THEN** silent (digest) or a note (on-demand)
- **WHEN** accept-only **THEN** only ACEPTAR offers are sent, the rest silently
- **WHEN** a decision is made **THEN** valid → SDK, invalid → raises
- *Verifies:* `test_run_offers_inbox_sends_one_message_per_actionable_offer`,
  `test_run_offers_inbox_skips_malformed_offer`,
  `test_run_offers_inbox_silent_when_empty_default`,
  `test_run_offers_inbox_notifies_when_empty_and_requested`,
  `test_accept_only_mode_sends_only_the_offers_worth_taking`,
  `test_run_offer_decision_invalid_raises`,
  `test_run_offer_decision_stays_quiet_when_biwenger_agrees`

