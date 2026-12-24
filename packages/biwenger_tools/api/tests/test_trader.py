"""Tests for `trader`: which players to sell and buy on price streaks, inside
the owner's two limits — an available eleven, and no risk on a round's eve."""

from datetime import date

from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID
from packages.biwenger_tools.api.logic.trader import (
    Move,
    Rules,
    eleven_to_hold,
    has_eleven,
    plan,
    report,
    report_rich,
    round_eve,
    sale_offers,
)

RULES = Rules(
    sell_after_falls=2,
    buy_after_rises=3,
    buy_margin=0.03,
    buy_min_sf=300,
    max_squad=25,
    min_squad=11,
    dead_sf=0,
)


def _player(bw_id, sf, position, price=2_000_000, called=True):
    return {
        "bw_id": bw_id,
        "name": f"P{bw_id}",
        "price": price,
        "position_id": position,
        "alt_positions": [],
        "jp_player": {
            "status": "ok",
            "nextMatch": {"status": "pending", "playerInLineup": called},
            "predict": [{"type": 2, "rate": sf}],
        },
    }


def _eleven():
    """Fills 4-4-2 exactly: selling any one of them leaves a hole."""
    return (
        [_player(1, 400, GK)]
        + [_player(10 + i, 400, DEF) for i in range(4)]
        + [_player(20 + i, 400, MID) for i in range(4)]
        + [_player(30 + i, 400, FWD) for i in range(2)]
    )


def _history(**moves):
    """Three days of prices; `moves` maps a player id to its daily change."""
    days = []
    for day in range(4):
        prices = {i: 2_000_000 for i in range(1, 100)}
        for pid, change in moves.items():
            prices[int(pid[1:])] = 2_000_000 + change * day
        days.append(prices)
    return days


def _plan(squad, market, history, cash=0, round_eve=False, limit=3_000_000):
    return plan(
        squad,
        market,
        history,
        cash=cash,
        round_eve=round_eve,
        negative_limit=limit,
        rules=RULES,
    )


# --- selling -----------------------------------------------------------------


def test_a_player_falling_two_days_is_sold_when_the_rest_still_fields_an_eleven():
    squad = _eleven() + [_player(40, 300, DEF)]
    result = _plan(squad, [], _history(p40=-50_000))
    assert [m.row["bw_id"] for m in result.sells] == [40]
    assert result.sells[0].amount == 2_000_000


def test_a_starter_of_the_best_eleven_is_never_sold_however_he_falls():
    """A good player is kept for his points; only the bench rotates on price."""
    star = _player(20, 900, MID)
    squad = [star] + [p for p in _eleven() if p["bw_id"] != 20]
    squad += [_player(40, 100, MID), _player(41, 100, DEF)]
    result = _plan(squad, [], _history(p20=-50_000, p40=-50_000))
    assert [m.row["bw_id"] for m in result.sells] == [40]
    assert (20, "titular del mejor once") in [
        (r["bw_id"], why) for r, why in result.held
    ]


def test_a_starter_of_a_recent_eleven_is_held_after_he_drops_out():
    """The projection can change source overnight (the Oráculo blend is off
    while a round is in play), and one switch must not be enough to sell a
    starter."""
    squad = _eleven() + [_player(40, 100, MID), _player(41, 100, DEF)]
    history = _history(p40=-50_000)

    held = plan(
        squad,
        [],
        history,
        cash=0,
        round_eve=False,
        negative_limit=3_000_000,
        rules=RULES,
        recent_eleven={40},
    )
    assert held.sells == []
    assert (40, "titular de un once reciente") in [
        (r["bw_id"], why) for r, why in held.held
    ]

    sold = _plan(squad, [], history)
    assert [m.row["bw_id"] for m in sold.sells] == [40]


def test_with_no_eleven_that_plays_even_the_bench_is_kept():
    """A squad already short of a playing eleven sells nobody: the bench is
    what covers the gap."""
    squad = _eleven()[:-1] + [_player(31, 200, FWD, called=False)]
    squad += [_player(40, 100, GK)]  # a second keeper never starts
    result = _plan(squad, [], _history(p40=-50_000))
    assert result.sells == []
    assert (40, "sin él no queda un once que juegue") in [
        (r["bw_id"], why) for r, why in result.held
    ]


def test_one_day_down_is_not_a_reason_to_sell():
    squad = _eleven() + [_player(40, 300, DEF)]
    history = [
        {40: 2_000_000},
        {40: 2_000_000},
        {40: 1_900_000},
    ]
    assert _plan(squad, [], history).sells == []


def test_a_player_the_projection_leaves_out_does_not_count_towards_the_eleven():
    """The eleven must be one that plays, not eleven names."""
    squad = _eleven()[:-1] + [_player(31, 200, FWD, called=False)]
    assert not has_eleven(squad)
    assert has_eleven(_eleven())


# --- buying ------------------------------------------------------------------


def test_a_market_player_rising_three_days_is_bid_just_over_his_price():
    market = [_player(50, 500, MID, price=3_000_000)]
    result = _plan(_eleven(), market, _history(p50=100_000), cash=5_000_000)
    assert [m.row["bw_id"] for m in result.buys] == [50]
    assert result.buys[0].amount == 3_090_000


def test_a_riser_below_the_projection_floor_is_not_bought():
    market = [_player(50, 200, MID, price=3_000_000)]
    result = _plan(_eleven(), market, _history(p50=100_000), cash=5_000_000)
    assert result.buys == []


def test_two_days_up_is_not_yet_a_trend():
    market = [_player(50, 500, MID, price=3_000_000)]
    history = [{50: 2_800_000}, {50: 2_800_000}, {50: 2_900_000}, {50: 3_000_000}]
    assert _plan(_eleven(), market, history, cash=5_000_000).buys == []


def test_the_best_projected_riser_is_bought_first():
    market = [
        _player(50, 350, MID, price=1_000_000),
        _player(51, 600, MID, price=1_000_000),
    ]
    result = _plan(
        _eleven(), market, _history(p50=10_000, p51=10_000), cash=1_100_000, limit=0
    )
    assert [m.row["bw_id"] for m in result.buys] == [51]


# --- the cash floor ----------------------------------------------------------


def test_away_from_a_round_the_wallet_may_go_negative_down_to_the_limit():
    market = [_player(50, 500, MID, price=3_000_000)]
    result = _plan(_eleven(), market, _history(p50=100_000), cash=0, limit=3_500_000)
    assert [m.row["bw_id"] for m in result.buys] == [50]
    assert result.cash_after == -3_090_000


def test_past_the_negative_limit_the_bid_is_skipped():
    market = [_player(50, 500, MID, price=3_000_000)]
    result = _plan(_eleven(), market, _history(p50=100_000), cash=0, limit=3_000_000)
    assert result.buys == []
    assert [(r["bw_id"], why) for r, why in result.skipped] == [
        (50, "no cabe en el saldo")
    ]


def test_on_a_round_s_eve_nothing_may_take_the_wallet_below_zero():
    market = [_player(50, 500, MID, price=3_000_000)]
    result = _plan(
        _eleven(),
        market,
        _history(p50=100_000),
        cash=1_000_000,
        round_eve=True,
        limit=10_000_000,
    )
    assert result.buys == []
    assert result.floor == 0


def test_today_s_sales_pay_for_today_s_buys():
    squad = _eleven() + [_player(40, 300, DEF, price=3_000_000)]
    market = [_player(50, 500, MID, price=2_500_000)]
    result = _plan(
        squad,
        market,
        _history(p40=-50_000, p50=100_000),
        cash=0,
        round_eve=True,
    )
    assert [m.row["bw_id"] for m in result.sells] == [40]
    assert [m.row["bw_id"] for m in result.buys] == [50]
    assert result.cash_after >= 0


def test_a_full_squad_buys_nobody():
    squad = _eleven() + [_player(60 + i, 100, DEF) for i in range(14)]
    market = [_player(50, 500, MID)]
    result = _plan(squad, market, _history(p50=100_000), cash=10_000_000)
    assert result.buys == []
    assert [why for _, why in result.skipped] == ["plantilla llena"]


# --- the report --------------------------------------------------------------


def test_the_report_says_it_is_a_simulation_and_names_every_move():
    squad = _eleven() + [_player(40, 300, DEF)]
    market = [_player(50, 500, MID, price=3_000_000)]
    result = _plan(squad, market, _history(p40=-50_000, p50=100_000), cash=5_000_000)
    text = report(result, live=False)
    assert "simulación" in text
    assert "P40" in text and "P50" in text


def test_the_rich_report_puts_each_list_of_moves_in_a_table():
    squad = _eleven() + [_player(40, 300, DEF)]
    market = [_player(50, 500, MID, price=3_000_000)]
    result = _plan(squad, market, _history(p40=-50_000, p50=100_000), cash=5_000_000)
    rich = report_rich(result, live=True)
    assert rich.count("<table striped compact>") == 2
    assert "<b>Vendo</b>" in rich and "<b>Pujo</b>" in rich
    assert "P40" in rich and "P50" in rich and "\u00a0M" in rich
    assert "simulación" not in rich.lower()


def test_the_rich_report_is_silent_when_nothing_moves():
    assert report_rich(_plan(_eleven(), [], _flat(), cash=240_000), live=True) is None


def test_the_report_advises_the_keeper_sale_for_the_owner_to_make():
    squad = _eleven() + [_player(2, 350, GK)]
    text = report(_plan(squad, [], _flat()), live=True)
    assert "Te aconsejo vender" in text and "P2" in text
    assert "Vendo: nadie" in text


def test_a_morning_with_no_move_says_nothing():
    result = _plan(_eleven(), [], _flat(), cash=240_000)
    assert report(result, live=True) is None
    assert report(result, live=False) is None


# --- the round's eve ---------------------------------------------------------

_NOW = 1_791_792_000  # Monday 12/10/2026 10:00 Madrid


def _round(status, *kickoffs):
    return {
        "status": status,
        "games": [{"date": k, "status": "pending"} for k in kickoffs],
    }


def test_a_round_starting_tomorrow_makes_today_its_eve():
    tomorrow_evening = _NOW + 36 * 3600
    assert round_eve([_round("pending", tomorrow_evening)], _NOW)


def test_the_day_before_the_eve_has_no_negative_floor_either():
    """A bid placed two days out settles on the eve, and the trader never
    sells to repair a negative wallet: it would still be red at kickoff."""
    in_two_days = _NOW + 2 * 86400 + 9 * 3600  # Wednesday 19:00
    assert round_eve([_round("pending", in_two_days)], _NOW)


def test_a_round_three_days_out_is_not_its_eve():
    assert not round_eve([_round("pending", _NOW + 3 * 86400)], _NOW)


def test_the_rest_of_a_round_already_under_way_does_not_count_as_a_start():
    rounds = [
        _round("active", _NOW + 10 * 3600),
        _round("pending", _NOW + 4 * 86400),
    ]
    assert not round_eve(rounds, _NOW)


def test_an_unreadable_calendar_is_treated_as_an_eve():
    """Not knowing when the round starts is the one case to be careful in."""
    assert round_eve(None, _NOW)
    assert round_eve([], _NOW)


# --- what the live run spends: pending bids, and the offers it may take -------


def test_pending_bids_are_spent_already_and_never_bid_twice():
    """Biwenger does not deduct a waiting bid from the balance, and a retried
    run must not bid on a player it already has a bid on."""
    market = [_player(50, 500, MID, price=3_000_000), _player(51, 400, MID)]
    result = plan(
        _eleven(),
        market,
        _history(p50=100_000, p51=100_000),
        cash=5_000_000,
        round_eve=True,
        negative_limit=0,
        rules=RULES,
        committed=2_000_000,
        already_bid={50},
    )
    assert [m.row["bw_id"] for m in result.buys] == [51]
    assert result.cash_after == 5_000_000 - 2_000_000 - 2_060_000


def _offer(offer_id, player, amount, from_id=None):
    return {
        "id": offer_id,
        "amount": amount,
        "requestedPlayers": [player],
        "from": {"id": from_id} if from_id else None,
    }


def test_the_best_offer_at_or_near_the_price_is_taken_for_each_planned_sell():
    sells = [Move(_player(40, 300, DEF, price=2_000_000), 2_000_000, -2)]
    inbox = [
        _offer(1, 40, 1_960_000),
        _offer(2, 40, 2_050_000, from_id=99),
        _offer(3, 40, 1_500_000),
    ]
    taken = sale_offers(sells, inbox, min_share=0.95)
    assert [(m.row["bw_id"], o["id"]) for m, o in taken] == [(40, 2)]


def test_an_offer_below_the_floor_is_not_taken():
    sells = [Move(_player(40, 300, DEF, price=2_000_000), 2_000_000, -2)]
    assert sale_offers(sells, [_offer(1, 40, 1_800_000)], min_share=0.95) == []


def test_an_offer_for_a_player_not_being_sold_is_never_taken():
    """The whole squad is listed every day; only the plan's sells are sold."""
    sells = [Move(_player(40, 300, DEF, price=2_000_000), 2_000_000, -2)]
    inbox = [_offer(1, 20, 9_000_000), _offer(2, 40, 2_000_000)]
    taken = sale_offers(sells, inbox, min_share=0.95)
    assert [o["id"] for _, o in taken] == [2]


def test_an_offer_for_several_players_is_never_taken():
    """Accepting it would sell a player the plan keeps."""
    sells = [Move(_player(40, 300, DEF, price=2_000_000), 2_000_000, -2)]
    offer = _offer(1, 40, 5_000_000)
    offer["requestedPlayers"] = [40, 20]
    assert sale_offers(sells, [offer], min_share=0.95) == []


def test_a_loan_of_a_planned_sell_is_never_taken():
    sells = [Move(_player(40, 300, DEF, price=2_000_000), 2_000_000, -2)]
    loan = {**_offer(1, 40, 5_000_000), "type": "loan"}
    assert sale_offers(sells, [loan], min_share=0.95) == []


def test_a_postponed_round_s_played_games_do_not_make_every_day_its_eve():
    """'Jornada 6 (aplazada)' stays pending with nine games played in
    September and one left: only the one left can start anything."""
    postponed = {
        "status": "pending",
        "games": [
            {"date": _NOW - 30 * 86400, "status": "finished"},
            {"date": _NOW + 8 * 86400, "status": "pending"},
        ],
    }
    assert not round_eve([postponed, _round("pending", _NOW + 4 * 86400)], _NOW)
    assert round_eve([postponed], _NOW + 7 * 86400)


# --- a bench is kept, and the weakest go first --------------------------------


def test_sales_stop_at_the_minimum_squad_so_a_bench_is_left():
    """Eleven are not enough: an injury the day before leaves a hole."""
    squad = _eleven() + [_player(40, 300, DEF), _player(41, 200, MID)]
    rules = Rules(**{**RULES.__dict__, "min_squad": 12})
    result = plan(
        squad,
        [],
        _history(p40=-50_000, p41=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
    )
    assert len(result.sells) == 1
    assert (40, "plantilla mínima") in [(r["bw_id"], why) for r, why in result.held]


def test_among_the_fallers_the_weakest_projection_is_sold_first():
    squad = _eleven() + [_player(40, 300, DEF), _player(41, 50, MID)]
    rules = Rules(**{**RULES.__dict__, "min_squad": 12})
    history = [
        {
            **{i: 2_000_000 for i in range(1, 100)},
            40: 2_600_000 - d * 200_000,
            41: 2_000_000 - d * 10_000,
        }
        for d in range(4)
    ]
    result = plan(
        squad, [], history, cash=0, round_eve=False, negative_limit=0, rules=rules
    )
    assert [m.row["bw_id"] for m in result.sells] == [41]


# --- the bench that will not do much is sold, whatever its price --------------

DEADWOOD = Rules(**{**RULES.__dict__, "dead_sf": 300})


def _flat():
    return [{i: 2_000_000 for i in range(1, 100)} for _ in range(4)]


def test_a_bench_player_projected_low_is_sold_even_on_a_flat_price():
    squad = _eleven() + [_player(40, 120, DEF)]
    result = plan(
        squad, [], _flat(), cash=0, round_eve=False, negative_limit=0, rules=DEADWOOD
    )
    assert [m.row["bw_id"] for m in result.sells] == [40]
    assert "proyección baja" in report(result, live=False)


def test_a_bench_player_who_projects_well_is_kept_on_a_flat_price():
    squad = _eleven() + [_player(40, 350, DEF)]
    result = plan(
        squad, [], _flat(), cash=0, round_eve=False, negative_limit=0, rules=DEADWOOD
    )
    assert result.sells == []


def test_a_starter_is_never_deadwood_however_low_he_projects():
    """A thin squad starts a weak player; selling him opens a hole."""
    squad = _eleven()[:-1] + [_player(31, 150, FWD)]
    result = plan(
        squad, [], _flat(), cash=0, round_eve=False, negative_limit=0, rules=DEADWOOD
    )
    assert result.sells == []


def test_deadwood_still_stops_at_the_minimum_squad():
    squad = _eleven() + [_player(40, 120, DEF), _player(41, 80, MID)]
    rules = Rules(**{**DEADWOOD.__dict__, "min_squad": 12})
    result = plan(
        squad, [], _flat(), cash=0, round_eve=False, negative_limit=0, rules=rules
    )
    assert [m.row["bw_id"] for m in result.sells] == [41]


# --- the eve is the day before; buys fill the thinnest line, never a keeper ----


def test_the_day_a_round_starts_is_not_its_eve():
    """A bid placed that morning settles the next morning, after kickoff."""
    tonight = _NOW + 11 * 3600  # Monday 21:00
    assert not round_eve([_round("pending", tonight)], _NOW)


def test_buys_go_to_the_thinnest_line_first():
    squad = _eleven() + [_player(40, 300, DEF), _player(41, 300, DEF)]
    market = [_player(50, 600, DEF), _player(51, 400, FWD)]
    result = plan(
        squad,
        market,
        _history(p50=100_000, p51=100_000),
        cash=2_100_000,
        round_eve=True,
        negative_limit=0,
        rules=RULES,
    )
    assert [m.row["bw_id"] for m in result.buys] == [51]


def test_a_goalkeeper_is_never_bought():
    """A manager's only keeper cannot be claused; a second one can."""
    market = [_player(50, 800, GK)]
    result = plan(
        _eleven(),
        market,
        _history(p50=100_000),
        cash=9_000_000,
        round_eve=False,
        negative_limit=0,
        rules=RULES,
    )
    assert result.buys == []


# --- the hold after a signing ------------------------------------------------

NOW = 1_792_000_000.0
DAY = 86_400
HOLD = Rules(
    **{**RULES.__dict__, "hold_days": 14, "clause_lock_days": 14, "dead_sf": 300}
)


def _signed(player, days_ago):
    return {**player, "acq_date": int(NOW - days_ago * DAY)}


def test_a_player_signed_under_two_weeks_ago_is_not_sold_for_falling():
    """Auto-bid signs on projection; selling him days later on a falling
    price buys high and sells low."""
    squad = _eleven() + [_signed(_player(40, 350, DEF), days_ago=3)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    assert result.sells == []
    ((row, why),) = [(r, w) for r, w in result.held if r["bw_id"] == 40]
    assert why.startswith("fichado hace 3 días")


def test_the_hold_ends_after_two_weeks():
    squad = _eleven() + [_signed(_player(40, 350, DEF), days_ago=14)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    assert [m.row["bw_id"] for m in result.sells] == [40]


def test_a_fresh_signing_projected_under_the_floor_is_held_too():
    """Auto-bid signs at SF 300 and the blend moves a few points a day: selling
    a five-day signing for dipping under the same 300 is churn, not judgement.
    The hold covers the projection floor as well as the price."""
    squad = _eleven() + [_signed(_player(40, 290, DEF), days_ago=5)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    assert result.sells == []
    ((_, why),) = [(r, w) for r, w in result.held if r["bw_id"] == 40]
    assert why.startswith("fichado hace 5 días")


def test_a_faller_also_under_the_floor_is_sold_naming_the_projection():
    """Past the hold, the report names the projection when it is below the
    floor, not only the falling price — that is what decides the sale."""
    squad = _eleven() + [_signed(_player(40, 290, DEF), days_ago=20)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    (move,) = result.sells
    assert "proyección baja (SF 290)" in move.reason


def test_a_player_with_no_signing_date_is_not_held():
    squad = _eleven() + [{**_player(40, 350, DEF), "acq_date": None}]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    assert [m.row["bw_id"] for m in result.sells] == [40]


# --- no more than three players from one club --------------------------------

CLUB = Rules(**{**RULES.__dict__, "max_per_club": 3})


def _of(player, team_id):
    return {**player, "team_id": team_id}


def test_a_riser_from_a_club_already_three_deep_is_not_bought():
    squad = [_of(p, 7) if p["bw_id"] in (10, 11, 12) else p for p in _eleven()]
    market = [_of(_player(60, 400, MID), 7), _of(_player(61, 400, MID), 8)]
    result = plan(
        squad,
        market,
        _history(p60=50_000, p61=50_000),
        cash=10_000_000,
        round_eve=False,
        negative_limit=0,
        rules=CLUB,
    )
    assert [m.row["bw_id"] for m in result.buys] == [61]
    assert (60, "ya hay 3 de su equipo") in [
        (r["bw_id"], why) for r, why in result.skipped
    ]


def test_a_bid_already_waiting_counts_towards_the_club():
    squad = [_of(p, 7) if p["bw_id"] in (10, 11) else p for p in _eleven()]
    waiting = _of(_player(59, 400, DEF), 7)
    market = [waiting, _of(_player(60, 400, MID), 7)]
    result = plan(
        squad,
        market,
        _history(p60=50_000),
        cash=10_000_000,
        round_eve=False,
        negative_limit=0,
        rules=CLUB,
        already_bid={59},
    )
    assert result.buys == []


def test_bench_players_from_a_club_do_not_fill_its_cap():
    """Only the best eleven's starters count; three weak reserves from a club
    must not block a riser from it."""
    squad = _eleven() + [_of(_player(40 + i, 50, MID), 7) for i in range(3)]
    market = [_of(_player(60, 400, MID), 7)]
    result = plan(
        squad,
        market,
        _history(p60=50_000),
        cash=10_000_000,
        round_eve=False,
        negative_limit=0,
        rules=CLUB,
    )
    assert [m.row["bw_id"] for m in result.buys] == [60]


# --- squad shape: keepers, versatile players, bids already waiting -----------


def test_a_second_keeper_who_does_not_start_is_advised_not_sold():
    """A manager's only keeper cannot be claused; a second one exposes both,
    so the one left out of the eleven should go — but a keeper is the
    owner's call: the trader advises the sale and never makes it."""
    squad = _eleven() + [_player(2, 350, GK), _player(40, 380, MID)]
    result = _plan(squad, [], _flat())
    assert result.sells == []
    assert [m.row["bw_id"] for m in result.advised] == [2]
    assert "portero" in result.advised[0].reason


def test_a_falling_keeper_is_advised_and_stays_in_the_squad():
    """Advice sells nothing, so the keeper still counts towards the squad."""
    squad = _eleven() + [_player(2, 50, GK), _player(40, 100, DEF)]
    rules = Rules(**{**RULES.__dict__, "min_squad": 12})
    result = plan(
        squad,
        [],
        _history(p2=-50_000, p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
    )
    assert [m.row["bw_id"] for m in result.advised] == [2]
    assert [m.row["bw_id"] for m in result.sells] == [40]


def test_the_keeper_who_starts_is_never_the_one_advised():
    squad = _eleven() + [_player(2, 900, GK)]
    result = _plan(squad, [], _flat())
    assert [m.row["bw_id"] for m in result.advised] == [1]


def test_a_second_keeper_still_stops_at_the_minimum_squad():
    squad = _eleven() + [_player(2, 350, GK)]
    rules = Rules(**{**RULES.__dict__, "min_squad": 12})
    result = plan(
        squad, [], _flat(), cash=0, round_eve=False, negative_limit=0, rules=rules
    )
    assert result.sells == []
    assert [why for _, why in result.held] == ["plantilla mínima"]


def test_a_versatile_player_covers_every_line_he_can_play():
    """The thinnest line goes first, and a DEF/MID counts on both: with four
    midfielders, four forwards and a DEF/MID spare, forward is the thin line."""
    spare = dict(_player(40, 300, DEF), alt_positions=[MID])
    squad = _eleven() + [spare, _player(41, 300, FWD), _player(42, 300, FWD)]
    market = [_player(50, 500, MID), _player(51, 400, FWD)]
    result = _plan(squad, market, _history(p50=100_000, p51=100_000), cash=10_000_000)
    assert [m.row["bw_id"] for m in result.buys][0] == 51


def test_bids_already_waiting_count_towards_a_full_squad():
    """The morning's auto-bids land in the squad too; buying past them would
    take it over the maximum."""
    squad = _eleven() + [_player(60 + i, 100, DEF) for i in range(13)]
    market = [_player(50, 500, MID)]
    result = plan(
        squad,
        market,
        _history(p50=100_000),
        cash=10_000_000,
        round_eve=False,
        negative_limit=0,
        rules=RULES,
        already_bid={70},
    )
    assert result.buys == []
    assert [why for _, why in result.skipped] == ["plantilla llena"]


def test_a_new_keeper_who_drops_out_of_the_eleven_is_not_sold_days_after_signing():
    """Signed to replace the old keeper, then injured for a week: the eleven
    picks the old one, and the hold keeps the new one from going cheap."""
    injured = dict(_player(2, 700, GK), acq_date=86_400 * 9)
    injured["jp_player"] = {**injured["jp_player"], "status": "injured"}
    squad = _eleven() + [injured]
    rules = Rules(**{**RULES.__dict__, "hold_days": 14})
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
        now=86_400 * 10,
    )
    assert result.sells == []


def test_the_old_keeper_is_kept_while_the_new_one_is_clause_protected():
    """The new keeper cannot be claused for his first two weeks, so the old
    one costs nothing as cover until then — and a clause on him pays."""
    new = dict(_player(2, 900, GK), acq_date=int(NOW - 3 * DAY))
    old = dict(_player(1, 400, GK), acq_date=int(NOW - 100 * DAY))
    squad = [old] + _eleven()[1:] + [new]
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    assert result.sells == []
    ((_, why),) = [(r, w) for r, w in result.held if r["bw_id"] == 1]
    assert "portero nuevo" in why

    later = NOW + 12 * DAY
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=later,
    )
    assert [m.row["bw_id"] for m in result.advised] == [1]


def test_the_keeper_cover_follows_the_clause_lock_not_the_sale_hold():
    """Selling a signing may wait a week, but Biwenger still locks a new
    keeper's clause for two: the old one stays as free cover until day 14."""
    rules = Rules(
        **{**RULES.__dict__, "hold_days": 7, "clause_lock_days": 14, "dead_sf": 300}
    )
    new = dict(_player(2, 900, GK), acq_date=int(NOW - 10 * DAY))
    old = dict(_player(1, 400, GK), acq_date=int(NOW - 100 * DAY))
    squad = [old] + _eleven()[1:] + [new]
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
        now=NOW,
    )
    assert result.sells == []
    ((_, why),) = [(r, w) for r, w in result.held if r["bw_id"] == 1]
    assert "portero nuevo" in why


def test_the_covering_keeper_is_kept_even_while_his_price_falls():
    new = dict(_player(2, 900, GK), acq_date=int(NOW - 3 * DAY))
    old = dict(_player(1, 400, GK), acq_date=int(NOW - 100 * DAY))
    squad = [old] + _eleven()[1:] + [new]
    result = plan(
        squad,
        [],
        _history(p1=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=HOLD,
        now=NOW,
    )
    assert result.sells == []


def test_a_player_owned_in_the_last_two_weeks_is_not_bought_back():
    """25/10: the trader bid 1.45M on Moi Gómez the day after he was sold
    at 1.44M — the same player, back, for more."""
    market = [_player(50, 500, MID)]
    result = plan(
        _eleven(),
        market,
        _history(p50=100_000),
        cash=10_000_000,
        round_eve=False,
        negative_limit=0,
        rules=RULES,
        recently_owned={50},
    )
    assert result.buys == []
    assert [why for _, why in result.skipped] == ["lo tuviste hace menos de 14 días"]


def test_a_suspended_player_is_not_sold_as_deadwood():
    """25/10: Pape Gueye, sent off, projected 0 for a match and the trader
    wanted him gone; only the minimum squad held him. A sanction or an injury
    is not a low projection."""
    banned = _player(40, 0, MID)
    banned["jp_player"] = {**banned["jp_player"], "status": "sanctioned"}
    squad = _eleven() + [banned]
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=Rules(**{**RULES.__dict__, "dead_sf": 300}),
    )
    assert result.sells == []


def test_a_suspended_player_is_not_sold_for_a_falling_price_either():
    """26/10: Pape Gueye, sent off, dropped out of the eleven and his price
    fell — so he read as a bench faller, held only by the minimum squad. A
    player who cannot play is not sold for any reason until he can."""
    banned = _player(40, 500, MID)
    banned["jp_player"] = {**banned["jp_player"], "status": "sanctioned"}
    squad = _eleven() + [banned]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=RULES,
    )
    assert result.sells == []
    ((_, why),) = [(r, w) for r, w in result.held if r["bw_id"] == 40]
    assert "no puede jugar" in why


def test_a_riser_with_a_bid_already_waiting_is_named_not_dropped():
    """8/11: auto-bid had bid on Chust and Amatucci, both risers; the trader
    left them alone and said nothing, so its "por nadie" read as wanting two
    other players instead of the same four."""
    market = [_player(50, 500, MID, price=3_000_000), _player(51, 400, MID)]
    result = plan(
        _eleven(),
        market,
        _history(p50=100_000, p51=100_000),
        cash=5_000_000,
        round_eve=True,
        negative_limit=0,
        rules=RULES,
        committed=2_000_000,
        already_bid={50},
    )
    assert [m.row["bw_id"] for m in result.buys] == [51]
    assert [(row["bw_id"], why) for row, why in result.skipped] == [
        (50, "ya tiene puja tuya esperando (auto-bid o manual)")
    ]


# --- absences: short ones are held, long ones are sold --------------------

from datetime import datetime as _dt  # noqa: E402

from core.constants import MADRID_TZ  # noqa: E402
from packages.biwenger_tools.api.logic.trader import absence_days  # noqa: E402

NOV_9 = _dt(2026, 11, 9, 7, 15, tzinfo=MADRID_TZ).timestamp()


def _absent(pid, sf, status, back):
    p = _player(pid, sf, MID)
    p["jp_player"] = {**p["jp_player"], "status": status, "estimatedReturn": back}
    return p


def _plan_with(player, kickoffs=(), **rules):
    return plan(
        _eleven() + [player],
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=Rules(**{**RULES.__dict__, "dead_sf": 300, **rules}),
        now=NOV_9,
        kickoffs=kickoffs,
    )


J13 = _dt(2026, 11, 20, 21, 0, tzinfo=MADRID_TZ).timestamp()
J14 = _dt(2026, 11, 27, 21, 0, tzinfo=MADRID_TZ).timestamp()
J15 = _dt(2026, 12, 5, 16, 0, tzinfo=MADRID_TZ).timestamp()


def test_absence_days_reads_jornada_perfectas_return_estimates():
    assert (
        absence_days(
            {"status": "doubt", "estimatedReturn": "Finales de noviembre"}, NOV_9
        )
        == 16
    )
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Principios de enero"}, NOV_9
        )
        == 57
    )
    assert absence_days(
        {"status": "injured", "estimatedReturn": "Vuelta indefinida"}, NOV_9
    ) == float("inf")
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Vuelta inminente"}, NOV_9
        )
        == 0
    )
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Finales de octubre"}, NOV_9
        )
        == 0
    )
    assert (
        absence_days({"status": "ok", "estimatedReturn": "Mediados de agosto"}, NOV_9)
        is None
    )
    assert absence_days({"status": "sanctioned"}, NOV_9) is None


def test_absence_days_reads_a_stale_estimate_across_the_new_year_as_back():
    jan_3 = _dt(2027, 1, 3, 7, 15, tzinfo=MADRID_TZ).timestamp()
    dec_5 = _dt(2026, 12, 5, 7, 15, tzinfo=MADRID_TZ).timestamp()
    stale = {"status": "doubt", "estimatedReturn": "Finales de diciembre"}
    assert absence_days(stale, jan_3) == 0
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Finales de noviembre"}, jan_3
        )
        == 0
    )
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Mediados de octubre"}, dec_5
        )
        == 0
    )
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Mediados de febrero"}, jan_3
        )
        == 43
    )
    assert (
        absence_days(
            {"status": "injured", "estimatedReturn": "Mediados de junio"}, dec_5
        )
        == 192
    )


def test_a_long_absence_is_sold_off_the_bench():
    """9/11: Lemar, a fibre tear, "Finales de noviembre" — two rounds without
    points while his price keeps falling. The hold is for a match or two."""
    result = _plan_with(_absent(40, 0, "doubt", "Finales de noviembre"))

    assert [m.row["bw_id"] for m in result.sells] == [40]
    assert result.sells[0].reason == "baja larga: vuelve finales de noviembre"


def test_an_indefinite_absence_is_sold():
    result = _plan_with(_absent(40, 0, "injured", "Vuelta indefinida"))

    assert [m.row["bw_id"] for m in result.sells] == [40]


def test_a_short_absence_is_held_whatever_his_projection():
    result = _plan_with(_absent(40, 0, "injured", "Mediados de noviembre"))

    assert result.sells == []


def test_a_doubt_coming_back_soon_is_not_deadwood():
    result = _plan_with(_absent(40, 0, "doubt", "Mediados de noviembre"))

    assert result.sells == []


def test_an_absence_is_counted_in_rounds_missed_not_days():
    """Lemar is back around 25/11: 16 days, but the international break leaves
    only round 13 (20/11) before then — round 14 starts 27/11. One round is a
    short absence; the eleven freezes at each round's first kick-off, so the
    rounds are what he misses."""
    lemar = _absent(40, 0, "doubt", "Finales de noviembre")

    assert _plan_with(lemar, kickoffs=(J13, J14, J15)).sells == []


def test_two_rounds_missed_is_a_long_absence():
    out = _absent(40, 0, "injured", "Principios de diciembre")

    result = _plan_with(out, kickoffs=(J13, J14, J15))

    assert [m.row["bw_id"] for m in result.sells] == [40]


def test_a_star_is_not_sold_for_a_long_absence():
    """A long injury sinks a cheap player's price for good; a star's comes
    back with him, and he is not bought again at the same price."""
    star = _absent(40, 0, "injured", "Vuelta indefinida")
    star["price"] = 9_000_000

    assert _plan_with(star, star_price=6_400_000).sells == []


# --- the only reserve of a line stays ---------------------------------------

RESERVES = Rules(**{**RULES.__dict__, "keep_line_reserves": True})


def test_the_only_reserve_of_a_line_is_not_sold():
    """11/11: the trader sold Rioja, the only forward on the bench; one injury
    up front and the eleven would have played a man short. A reserve who is
    the only cover for his line is held, whatever his price or projection."""
    squad = _eleven() + [_player(40, 300, FWD)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=RESERVES,
    )
    assert result.sells == []
    ((_, why),) = [(r, w) for r, w in result.held if r["bw_id"] == 40]
    assert "único suplente" in why


def test_a_second_reserve_of_the_same_line_can_be_sold():
    squad = _eleven() + [_player(40, 300, FWD), _player(41, 350, FWD)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=RESERVES,
    )
    assert [m.row["bw_id"] for m in result.sells] == [40]


def test_an_injured_reserve_covers_nothing_and_can_go():
    """A reserve who cannot play is no cover: a long absence still sells."""
    out = _player(40, 0, FWD)
    out["jp_player"] = {
        **out["jp_player"],
        "status": "injured",
        "estimatedReturn": "Vuelta indefinida",
    }
    result = plan(
        _eleven() + [out],
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=Rules(**{**RESERVES.__dict__, "dead_sf": 300}),
        now=NOV_9,
    )
    assert [m.row["bw_id"] for m in result.sells] == [40]


def test_production_rules_keep_line_reserves():
    from packages.biwenger_tools.api.logic import trader_run

    assert trader_run._rules().keep_line_reserves is True


# --- the spare keeper is sold once the starter can be claused ----------------


def _keeper_rules(**extra):
    return Rules(**{**RULES.__dict__, "sell_spare_keeper": True, **extra})


def test_with_keeper_sales_on_the_spare_keeper_is_sold():
    squad = _eleven() + [_player(2, 350, GK), _player(40, 380, MID)]
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=_keeper_rules(),
    )
    assert [m.row["bw_id"] for m in result.sells] == [2]
    assert result.advised == []


def test_keeper_sales_never_sell_the_keeper_who_starts():
    squad = _eleven() + [_player(2, 900, GK), _player(40, 380, MID)]
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=_keeper_rules(),
    )
    assert [m.row["bw_id"] for m in result.sells] == [1]
    assert 2 not in {m.row["bw_id"] for m in result.sells}


def test_keeper_sales_never_sell_the_only_keeper():
    """A falling, low-projected only keeper still stays."""
    squad = _eleven() + [_player(40, 380, MID)]
    rules = _keeper_rules(dead_sf=500)
    result = plan(
        squad,
        [],
        _history(p1=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
    )
    assert 1 not in {m.row["bw_id"] for m in result.sells}


def test_keeper_sales_wait_for_the_starting_keepers_clause_lock():
    now = 1_800_000_000.0
    starter = {**_player(1, 900, GK), "acq_date": now - 5 * 86_400}
    squad = [starter] + _eleven()[1:] + [_player(2, 350, GK), _player(40, 380, MID)]
    rules = _keeper_rules(clause_lock_days=14)
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
        now=now,
    )
    assert result.sells == []
    assert 2 in {r["bw_id"] for r, _ in result.held}


def test_keeper_sales_off_by_default_only_advise():
    assert RULES.sell_spare_keeper is False


def test_at_the_squad_floor_the_spare_keeper_waits_for_a_signing():
    """Sixteen players with two keepers and a floor of sixteen: the keeper
    sale waits like any other until a signing lifts the squad above it."""
    squad = (
        _eleven()
        + [_player(2, 350, GK)]
        + [_player(40 + i, 380, MID) for i in range(4)]
    )
    assert len(squad) == 16
    result = plan(
        squad,
        [],
        _flat(),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=_keeper_rules(min_squad=16),
    )
    assert result.sells == []
    assert (2, "plantilla mínima") in {(r["bw_id"], why) for r, why in result.held}


def test_the_star_line_is_the_price_of_the_fortieth_most_expensive_player():
    """A fixed 6.4 M, taken on 9/11, would be wrong by next season."""
    from packages.biwenger_tools.api.logic.trader import star_price

    prices = {pid: pid * 100_000 for pid in range(1, 61)}
    assert star_price(prices, 40) == 21 * 100_000
    assert star_price({1: 5}, 40) is None


# --- a good season is not sold for a slump ------------------------------------

SEASON = Rules(**{**DEADWOOD.__dict__, "keep_ppg": 5.5, "keep_min_games": 5})


def _with_season(player, points_per_game, games):
    return {**player, "points_per_game": points_per_game, "games": games}


def test_a_falling_player_with_a_good_season_is_kept():
    """Price falls with a slump; a player scoring 6 a game recovers, and
    selling him at the bottom locks the loss in."""
    squad = _eleven() + [_with_season(_player(40, 350, MID), 6.2, 14)]
    result = plan(
        squad,
        [],
        _history(p40=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=SEASON,
    )
    assert result.sells == []
    held = {r["bw_id"]: why for r, why in result.held}
    assert held[40].startswith("buena temporada")


def test_a_good_season_also_outweighs_a_low_projection():
    squad = _eleven() + [_with_season(_player(40, 120, MID), 6.2, 14)]
    result = plan(
        squad, [], _flat(), cash=0, round_eve=False, negative_limit=0, rules=SEASON
    )
    assert result.sells == []


def test_a_weak_season_or_too_few_games_is_still_sold():
    squad = _eleven() + [
        _with_season(_player(40, 350, MID), 3.0, 14),
        _with_season(_player(41, 350, DEF), 8.0, 2),
    ]
    rules = Rules(**{**SEASON.__dict__, "min_squad": 11})
    result = plan(
        squad,
        [],
        _history(p40=-50_000, p41=-50_000),
        cash=0,
        round_eve=False,
        negative_limit=0,
        rules=rules,
    )
    assert sorted(m.row["bw_id"] for m in result.sells) == [40, 41]


def test_the_eleven_held_is_the_last_one_computed_with_the_blend_on():
    """A weekend of a round in play: Sunday and Monday run on JP alone, so
    both hold Saturday's eleven, and so does Tuesday."""
    sat, sun, mon = date(2026, 12, 12), date(2026, 12, 13), date(2026, 12, 14)
    elevens = {sat: ({40}, True), sun: ({41}, False), mon: ({42}, False)}
    assert eleven_to_hold(elevens, mon) == {40}


def test_with_no_blended_eleven_in_the_window_yesterday_s_is_held():
    """Oráculo down for days: the guard falls back to yesterday's eleven
    rather than to none, or to one too old to mean anything."""
    sun, mon = date(2026, 12, 13), date(2026, 12, 14)
    assert eleven_to_hold({sun: ({41}, False), mon: ({42}, False)}, mon) == {42}
    assert eleven_to_hold({sun: ({41}, False)}, mon) == set()
