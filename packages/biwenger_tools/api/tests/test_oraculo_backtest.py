"""Tests for `logic/oraculo_backtest.py`: grading forecasts against real points.

The expectations come from what a forecast metric must mean, never from what
the code returns: a forecast equal to the truth scores perfectly, a reversed
one scores worst, and a player nobody knows the result of is left out rather
than counted as a zero.
"""

import pytest

from packages.biwenger_tools.api.logic import oraculo_backtest as bt
from packages.biwenger_tools.api.logic.custom_prediction import (
    ProjectionScale,
    equivalent_jp,
)
from packages.biwenger_tools.api.logic.lineup import CAPTAIN_MAX_PRICE

# ---------------------------------------------------------------------------
# ranks, spearman, bootstrap
# ---------------------------------------------------------------------------


def test_tied_values_share_the_average_rank():
    assert bt.ranks([10, 20, 20, 30]) == [1.0, 2.5, 2.5, 4.0]


def test_a_forecast_in_the_same_order_as_the_result_has_rank_correlation_one():
    assert bt.spearman([1, 2, 3, 4, 5, 6], [10, 20, 35, 40, 90, 91]) == pytest.approx(1)


def test_a_reversed_forecast_has_rank_correlation_minus_one():
    assert bt.spearman([1, 2, 3, 4, 5, 6], [6, 5, 4, 3, 2, 1]) == pytest.approx(-1)


def test_a_constant_series_has_no_rank_correlation():
    """Nothing is ranked when every value ties, and 0 would read as 'no
    skill' for a forecast that simply said the same thing to everybody."""
    assert bt.spearman([3] * 8, list(range(8))) is None


def test_too_few_players_have_no_rank_correlation():
    assert bt.spearman([1, 2, 3], [1, 2, 3]) is None


def test_the_bootstrap_interval_brackets_the_mean_of_the_rounds():
    result = bt.bootstrap([0.2, 0.4, 0.5, 0.6, 0.3, 0.45], seed=3)

    assert result.n == 6
    assert result.low <= result.mean <= result.high
    assert result.mean == pytest.approx(sum([0.2, 0.4, 0.5, 0.6, 0.3, 0.45]) / 6)


def test_the_bootstrap_is_repeatable():
    values = [0.2, 0.4, 0.5, 0.6]

    assert bt.bootstrap(values, seed=1) == bt.bootstrap(values, seed=1)


def test_equal_rounds_have_a_collapsed_interval():
    result = bt.bootstrap([0.5, 0.5, 0.5], seed=1)

    assert (result.low, result.high) == (0.5, 0.5)


def test_one_round_has_a_mean_and_no_interval():
    """A single round says nothing about how much rounds vary."""
    result = bt.bootstrap([0.7])

    assert (result.mean, result.low, result.high, result.n) == (0.7, None, None, 1)


def test_rounds_without_a_value_are_not_counted():
    assert bt.bootstrap([None, 0.5, None, 0.7]).n == 2
    assert bt.bootstrap([None, None]) is None


def test_an_interval_prints_with_its_bounds_and_a_lone_round_with_its_count():
    assert bt.format_interval(bt.Interval(0.5, 0.4, 0.6, 12)) == "0.50 [0.40, 0.60]"
    assert bt.format_interval(bt.Interval(0.5, None, None, 1)) == "0.50 (n=1)"
    assert bt.format_interval(None) == "-"


def test_a_matchday_number_is_read_from_its_name_postponed_games_included():
    assert bt.matchday_number("Jornada 14") == 14
    assert bt.matchday_number("Jornada 6 (aplazada)") == 6
    assert bt.matchday_number("Copa del Rey") is None
    assert bt.matchday_number(None) is None


# ---------------------------------------------------------------------------
# round_metrics
# ---------------------------------------------------------------------------

GK, DEF, MID, FWD = 1, 2, 3, 4


def _league(forecast_of, n=80, price_of=None):
    """`n` players over every line, the truth rising with the player id."""
    cases = []
    for pid in range(1, n + 1):
        position = (GK, DEF, DEF, MID, MID, FWD)[pid % 6]
        actual = float(pid % 13)
        cases.append(
            bt.Case(
                player_id=pid,
                position=position,
                forecast=forecast_of(pid, actual),
                actual=actual,
                price=(price_of or (lambda p: 1_000_000))(pid),
            )
        )
    return cases


def test_a_forecast_equal_to_the_truth_is_perfect_on_every_metric():
    cases = _league(lambda pid, actual: actual * 100)

    got = bt.round_metrics(cases, jp_scale=True)

    assert got["spearman:ALL"] == pytest.approx(1)
    assert got["spearman:DEF"] == pytest.approx(1)
    assert got["mae:ALL"] == pytest.approx(0)
    assert got["top11"] == 1.0
    assert got["captain"] == 1.0


def test_a_reversed_forecast_finds_none_of_the_real_top_eleven():
    cases = _league(lambda pid, actual: (12 - actual) * 100)

    got = bt.round_metrics(cases, jp_scale=True)

    assert got["spearman:ALL"] < -0.9
    assert got["top11"] < 0.2
    assert got["captain"] == 0.0


def test_the_error_is_in_points_on_jp_scale_hundredths():
    """JP says 300 (3.00 points) for everyone; the truth is 2: off by one."""
    cases = [
        bt.Case(pid, DEF, forecast=300, actual=2.0, price=None) for pid in range(10)
    ]

    assert bt.round_metrics(cases, jp_scale=True)["mae:ALL"] == pytest.approx(1.0)


def test_a_forecast_not_on_jp_scale_has_no_error_in_points():
    """Oráculo's own numbers are not JP points: an MAE against them would be
    a number with no meaning, so it is withheld."""
    cases = _league(lambda pid, actual: actual)

    assert bt.round_metrics(cases, jp_scale=False)["mae:ALL"] is None


def test_the_captain_is_picked_among_players_cheaper_than_the_cap():
    """The forecast's favourite (player 13, who scored nothing) costs exactly
    the cap and is not eligible, since `lineup` refuses a captain at or above
    it. Were he eligible he would be the pick and a miss; excluded, the pick
    is the best of the cheap players, a hit."""
    cases = _league(
        lambda pid, actual: actual * 100 + (10_000 if pid == 13 else 0),
        price_of=lambda pid: CAPTAIN_MAX_PRICE if pid == 13 else 1_000_000,
    )

    got = bt.round_metrics(cases, jp_scale=True)

    assert got["captain"] == 1.0


def test_a_captain_pick_outside_the_top_tenth_of_the_pool_is_a_miss():
    cases = _league(lambda pid, actual: 100.0 if pid == 1 else actual)

    assert bt.round_metrics(cases, jp_scale=True)["captain"] == 0.0


def test_without_prices_or_with_a_thin_pool_there_is_no_captain_verdict():
    """An absent price is not a free player, and a pool of a handful makes
    'top tenth' meaningless."""
    no_price = _league(lambda pid, actual: actual, price_of=lambda pid: None)
    thin = _league(lambda pid, actual: actual, n=bt.MIN_CAPTAIN_POOL - 1)

    assert bt.round_metrics(no_price, jp_scale=True)["captain"] is None
    assert bt.round_metrics(thin, jp_scale=True)["captain"] is None


def test_a_position_with_too_few_players_has_no_rank_correlation():
    cases = [bt.Case(1, GK, 1, 1, None), bt.Case(2, GK, 2, 2, None)]

    assert bt.round_metrics(cases, jp_scale=True)["spearman:GK"] is None


def test_summarise_gives_each_metric_its_interval_over_rounds():
    rounds = [
        {"spearman:ALL": 0.5, "captain": 1.0},
        {"spearman:ALL": 0.7, "captain": None},
        {"spearman:ALL": 0.6, "captain": 0.0},
    ]

    got = bt.summarise(rounds)

    assert got["spearman:ALL"].n == 3
    assert got["spearman:ALL"].mean == pytest.approx(0.6)
    assert got["captain"].n == 2


# ---------------------------------------------------------------------------
# truth from the catalogue's fitness
# ---------------------------------------------------------------------------


def _game(game_id, date, home, away, status="finished"):
    return {
        "id": game_id,
        "date": date,
        "status": status,
        "home": {"id": home},
        "away": {"id": away},
    }


def _player(team, fitness, games=5):
    return {"teamID": team, "fitness": fitness, "playedHome": games, "playedAway": 0}


def test_fitness_is_read_back_from_the_clubs_latest_game():
    """Entry 0 is the club's latest finished game, entry 1 the one before:
    whatever the matchday numbers are, order is by the games played."""
    rounds = [
        {"name": "Jornada 2", "games": [_game(2, 200, 10, 20)]},
        {"name": "Jornada 1", "games": [_game(1, 100, 10, 20)]},
    ]
    players = {7: _player(10, [8, 3])}

    truth = bt.fitness_truth(rounds, players)

    assert truth == {2: {7: 8}, 1: {7: 3}}


def test_a_game_listed_under_two_rounds_counts_once():
    """A postponed game appears under its own round and again under the
    'aplazada' one; counting it twice would shift every older result."""
    rounds = [
        {"name": "Jornada 3 (aplazada)", "games": [_game(3, 300, 10, 20)]},
        {"name": "Jornada 3", "games": [_game(3, 300, 10, 20)]},
        {"name": "Jornada 2", "games": [_game(2, 200, 10, 20)]},
    ]
    players = {7: _player(10, [6, 4])}

    truth = bt.fitness_truth(rounds, players)

    assert truth[3] == {7: 6}
    assert truth[2] == {7: 4}


def test_a_game_the_list_does_not_reach_is_unknown_not_zero():
    rounds = [
        {"name": "Jornada 2", "games": [_game(2, 200, 10, 20)]},
        {"name": "Jornada 1", "games": [_game(1, 100, 10, 20)]},
    ]
    players = {7: _player(10, [8])}

    truth = bt.fitness_truth(rounds, players)

    assert truth == {2: {7: 8}}


def test_a_status_in_place_of_a_score_is_a_game_he_did_not_play():
    rounds = [{"name": "Jornada 1", "games": [_game(1, 100, 10, 20)]}]
    players = {7: _player(10, ["injured"]), 8: _player(10, [None])}

    truth = bt.fitness_truth(rounds, players)

    assert truth == {1: {7: 0, 8: 0}}


def test_a_player_who_never_played_is_known_to_have_scored_nothing():
    rounds = [
        {"name": "Jornada 2", "games": [_game(2, 200, 10, 20)]},
        {"name": "Jornada 1", "games": [_game(1, 100, 10, 20)]},
    ]
    players = {7: _player(10, [], games=0)}

    assert bt.fitness_truth(rounds, players) == {2: {7: 0}, 1: {7: 0}}


def test_a_game_not_yet_finished_has_no_truth():
    rounds = [{"name": "Jornada 1", "games": [_game(1, 100, 10, 20, "pending")]}]

    assert bt.fitness_truth(rounds, {7: _player(10, [5])}) == {}


def test_history_points_add_the_games_of_the_matchday_and_ignore_the_rest():
    """`points["2"]` is SofaScore; the same report's other scores must not
    be read, and a game of another round must not be counted."""
    detail = {
        "reports": [
            {"match": {"round": {"id": 11}}, "points": {"2": 7, "1": 99}},
            {"match": {"round": {"id": 12}}, "points": {"2": 3}},
            {"match": {"round": {"id": 11}}, "points": {"2": -1}},
        ]
    }

    assert bt.history_points(detail, [11]) == 6
    assert bt.history_points(detail, [99]) == 0


def test_a_report_without_points_adds_nothing():
    detail = {
        "reports": [
            {"match": {"round": {"id": 11}}, "points": None},
            {"match": {"round": {"id": 11}}, "points": 7},
            {"match": {"round": {"id": 11}}},
        ]
    }

    assert bt.history_points(detail, [11]) == 0


# ---------------------------------------------------------------------------
# which rounds can be graded
# ---------------------------------------------------------------------------


def _catalogue(played=100, never=100):
    players = {
        pid: {"position": DEF, "playedHome": 3, "playedAway": 2}
        for pid in range(1, played + 1)
    }
    players.update(
        {
            pid: {"position": DEF, "playedHome": 0, "playedAway": 0}
            for pid in range(played + 1, played + never + 1)
        }
    )
    return players


def test_a_round_where_only_players_who_never_played_have_a_result_is_not_graded():
    """Every one of them 'scored' 0: a captain pick among them would always
    be a hit and any eleven a coin toss, whatever the forecast knew."""
    players = _catalogue()
    truth = {pid: 0 for pid in range(101, 201)}

    assert bt.balanced_truth(truth, players) is None


def test_a_round_known_for_everyone_is_kept_whole():
    players = _catalogue()
    truth = {pid: float(pid % 7) for pid in players}

    assert bt.balanced_truth(truth, players) == truth


def test_a_partial_round_keeps_players_who_never_played_in_the_same_share():
    """Known results for 40 % of the players who have played, and all of the
    ones who never did, would read as a league of benchwarmers: rank skill
    would be inflated by easy zeros. Both groups are kept at the same share."""
    players = _catalogue(played=1000, never=1000)
    truth = {pid: float(pid % 7) for pid in range(1, 401)}
    truth.update({pid: 0 for pid in range(1001, 2001)})

    got = bt.balanced_truth(truth, players)

    played = sum(1 for pid in got if pid <= 1000)
    never = sum(1 for pid in got if pid > 1000)
    assert played == 400
    assert never / 1000 == pytest.approx(0.4, abs=0.06)
    assert got == bt.balanced_truth(truth, players)


def test_a_player_without_a_result_stays_without_one():
    players = _catalogue()
    truth = {pid: 1.0 for pid in range(1, 51)}

    assert set(bt.balanced_truth(truth, players)) == set(range(1, 51))


# ---------------------------------------------------------------------------
# build_variants
# ---------------------------------------------------------------------------

N = 150


def _world(with_jp=True, page_for=range(1, N + 1)):
    """150 players: JP and the page both rise with the id, the truth too."""
    players = {
        pid: {"position": (GK, DEF, MID, FWD)[pid % 4]} for pid in range(1, N + 1)
    }
    truth = {pid: float(pid % 11) for pid in range(1, N + 1) if pid != 5}
    jp = {pid: 100 + 5 * pid for pid in range(1, N + 1)} if with_jp else None
    page = {pid: 0.5 + pid / 40 for pid in page_for}
    return players, truth, jp, {"page": page, "lf": {}}


def test_a_player_without_a_known_result_is_left_out_not_scored_zero():
    players, truth, jp, sources = _world()

    got = bt.build_variants(players, truth, jp, sources, None, (0.3,), 0.6)

    ids = {c.player_id for c in got["variants"]["JP"].cases}
    assert 5 not in ids and len(ids) == N - 1


def test_a_source_below_the_coverage_floor_is_skipped_and_named():
    """Production blends nobody under the floor; grading a blend it would
    never produce says nothing about it."""
    players, truth, jp, sources = _world(page_for=range(1, 20))

    got = bt.build_variants(players, truth, jp, sources, None, (0.3,), 0.6)

    assert "Page" not in got["variants"]
    assert "JP+Page@30" not in got["variants"]
    assert got["skipped"] == ["page"]


def test_the_blend_at_zero_weight_is_jp_alone():
    players, truth, jp, sources = _world()

    got = bt.build_variants(players, truth, jp, sources, None, (0.0,), 0.6)

    jp_alone = {c.player_id: c.forecast for c in got["variants"]["JP"].cases}
    blended = {c.player_id: c.forecast for c in got["variants"]["JP+Page@0"].cases}
    assert blended == jp_alone


def test_a_blend_at_a_real_weight_differs_from_jp_somewhere():
    """Otherwise the backtest would compare JP with itself."""
    players, truth, jp, sources = _world()
    sources["page"] = {pid: (N - pid) / 10 + 0.5 for pid in range(1, N + 1)}

    got = bt.build_variants(players, truth, jp, sources, None, (0.5,), 0.6)

    jp_alone = {c.player_id: c.forecast for c in got["variants"]["JP"].cases}
    blended = {c.player_id: c.forecast for c in got["variants"]["JP+Page@50"].cases}
    assert blended != jp_alone


def test_the_oraculo_alone_is_converted_to_jps_scale_through_the_whole_leagues_map():
    players, truth, jp, sources = _world()

    got = bt.build_variants(players, truth, jp, sources, None, (0.3,), 0.6)

    scale = ProjectionScale(
        oraculo=tuple(sorted(sources["page"].values())),
        jp=tuple(sorted(jp.values())),
    )
    page = {c.player_id: c.forecast for c in got["variants"]["Page"].cases}
    assert page[40] == pytest.approx(equivalent_jp(scale, sources["page"][40]))
    assert got["variants"]["Page"].jp_scale is True


def test_without_jp_the_oraculo_is_graded_on_rank_only():
    """No JP means no scale: only its own numbers, so only rank metrics."""
    players, truth, jp, sources = _world(with_jp=False)

    got = bt.build_variants(players, truth, jp, sources, None, (0.3,), 0.6)

    assert list(got["variants"]) == ["Page"]
    assert got["variants"]["Page"].jp_scale is False
    assert (
        got["variants"]["Page"].cases[0].forecast
        == sources["page"][got["variants"]["Page"].cases[0].player_id]
    )


def test_a_round_with_too_few_pairs_for_a_scale_blends_nothing():
    players, truth, jp, sources = _world()
    thin_jp = {pid: v for pid, v in jp.items() if pid <= bt.MIN_SCALE_PAIRS - 1}

    got = bt.build_variants(players, truth, thin_jp, sources, None, (0.3,), 0.0)

    assert "JP+Page@30" not in got["variants"]


def test_prices_travel_with_each_case():
    players, truth, jp, sources = _world()
    prices = {pid: pid * 1000 for pid in players}

    got = bt.build_variants(players, truth, jp, sources, prices, (0.3,), 0.6)

    assert {c.player_id: c.price for c in got["variants"]["JP"].cases}[7] == 7000


# ---------------------------------------------------------------------------
# paired differences and the request cap
# ---------------------------------------------------------------------------


def test_a_paired_difference_compares_a_round_with_itself():
    """Blend minus JP is taken round by round, so a hard round lowers both
    and cancels; a round where either has no value is not compared."""
    blend = [{"spearman:ALL": 0.6}, {"spearman:ALL": 0.5}, {"spearman:ALL": None}]
    jp = [{"spearman:ALL": 0.5}, {"spearman:ALL": 0.5}, {"spearman:ALL": 0.4}]

    got = bt.paired(blend, jp, "spearman:ALL")

    assert got.n == 2
    assert got.mean == pytest.approx(0.05)


def test_the_cap_allows_exactly_its_limit_and_refuses_the_next_request():
    budget = bt.RequestBudget(2)

    budget.spend("catalogue")
    budget.spend("round 14")

    assert budget.used == 2
    with pytest.raises(bt.BudgetExhausted, match="round 15"):
        budget.spend("round 15")
    assert budget.used == 2


def test_a_cap_of_zero_allows_nothing():
    with pytest.raises(bt.BudgetExhausted):
        bt.RequestBudget(0).spend("catalogue")
