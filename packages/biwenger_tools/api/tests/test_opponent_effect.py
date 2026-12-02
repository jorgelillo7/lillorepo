"""Tests for `logic/opponent_effect.py`.

The question is whether a defender facing Barcelona or Real Madrid scores
below what he usually scores. Every assertion compares a player with
himself, so a weak defender is never mistaken for a bad fixture.
"""

from packages.biwenger_tools.api.logic import opponent_effect as oe
from packages.biwenger_tools.api.logic.lineup import DEF, GK, MID


def _report(pid, name, position, truth, route_points=99):
    """A round report. `points` is what the round route sends, which is not
    the score and must never be read; `_truth` is what the test's catalogue
    will hold for the game."""
    report = {"player": {"id": pid, "name": name, "position": position}}
    if truth is not None:
        report.update(points=route_points, _truth=truth)
    return report


def _game(game_id, home, away, home_reports=(), away_reports=(), status="finished"):
    return {
        "id": game_id,
        "date": game_id,
        "status": status,
        "home": {"id": home, "name": home, "reports": list(home_reports)},
        "away": {"id": away, "name": away, "reports": list(away_reports)},
    }


def _fitness(rounds):
    """The catalogue these rounds imply: each player's scores, newest game of
    his club first, `None` for a club game he has no report in."""
    back = oe.games_back(rounds)
    fitness: dict = {}
    seen = set()
    for rnd in rounds:
        for game in rnd["games"]:
            if game["status"] != "finished" or game["id"] in seen:
                continue
            seen.add(game["id"])
            for side in ("home", "away"):
                index = back[(game[side]["id"], game["id"])]
                for report in game[side]["reports"]:
                    results = fitness.setdefault(report["player"]["id"], [])
                    results.extend([None] * (index + 1 - len(results)))
                    results[index] = report.get("_truth")
    return fitness


def _apps(rounds):
    return oe.appearances(rounds, _fitness(rounds))


def _round(round_id, name, *games):
    return {"id": round_id, "name": name, "games": list(games)}


def _defender_season(points_by_opponent: dict, pid=1, name="Tenaglia"):
    """One defender of Alavés, one round per opponent, in the given order."""
    return [
        _round(
            100 + i,
            f"Jornada {i + 1}",
            _game(500 + i, "Alavés", opp, home_reports=[_report(pid, name, DEF, pts)]),
        )
        for i, (opp, pts) in enumerate(points_by_opponent.items())
    ]


# ---------------------------------------------------------------------------
# appearances
# ---------------------------------------------------------------------------


def test_each_side_of_a_game_faces_the_other():
    rounds = [
        _round(
            1,
            "Jornada 1",
            _game(
                10,
                "Alavés",
                "Barcelona",
                home_reports=[_report(1, "Tenaglia", DEF, -7)],
                away_reports=[_report(2, "Joan García", GK, 4)],
            ),
        )
    ]
    apps = {a.player_id: a for a in _apps(rounds)}
    assert (apps[1].team, apps[1].opponent, apps[1].home) == (
        "Alavés",
        "Barcelona",
        True,
    )
    assert (apps[2].team, apps[2].opponent, apps[2].home) == (
        "Barcelona",
        "Alavés",
        False,
    )
    assert apps[1].round_id == 1 and apps[1].points == -7


def test_the_score_is_the_catalogues_never_the_round_routes():
    """The round route's `points` is not the game's score. A report says who
    played; the catalogue's results say what he scored."""
    older = _game(10, "Alavés", "Getafe", [_report(1, "Zaga", DEF, 4, route_points=0)])
    latest = _game(
        11, "Elche", "Alavés", (), [_report(1, "Zaga", DEF, 6, route_points=1)]
    )
    rounds = [_round(1, "Jornada 1", older), _round(2, "Jornada 2", latest)]

    apps = oe.appearances(rounds, {1: [6, 4]})

    assert {a.opponent: a.points for a in apps} == {"Getafe": 4, "Elche": 6}


def test_a_game_the_catalogue_does_not_reach_or_did_not_score_is_left_out():
    """`fitness` holds a club's last games only, and a status where the
    player did not play. Neither is an appearance, and the check that the
    list lines up with the reports counts the second."""
    games = [
        _game(10 + i, "Alavés", f"Rival {i}", [_report(1, "Zaga", DEF, i)])
        for i in range(3)
    ]
    rounds = [_round(1, "Jornada 1", *games)]
    fitness = {1: [2, "injured"]}

    apps = oe.appearances(rounds, fitness)

    assert [(a.opponent, a.points) for a in apps] == [("Rival 2", 2)]
    assert oe.alignment(rounds, fitness) == {"matched": 1, "unscored": 2}


def test_runs_are_merged_one_appearance_per_player_and_game():
    a = oe.Appearance(1, "A", DEF, "Alavés", "Getafe", True, 4, 1, "J1", 50)
    again = oe.Appearance(1, "A", DEF, "Alavés", "Getafe", True, 5, 1, "J1", 50)
    b = oe.Appearance(1, "A", DEF, "Alavés", "Elche", False, 6, 2, "J2", 51)

    assert oe.merge([a], [again, b]) == [again, b]


def test_a_game_listed_under_two_round_ids_counts_once():
    """Biwenger lists a postponed matchday's games under the original round
    and again under each "aplazada" id. Counting both would weigh the
    postponed games double."""
    game = _game(10, "Racing", "Barcelona", [_report(1, "Mantilla", DEF, -5)])
    rounds = [
        _round(4904, "Jornada 6", game),
        _round(5125, "Jornada 6 (aplazada)", game),
        _round(5176, "Jornada 6 (aplazada)", game),
    ]
    assert len(_apps(rounds)) == 1


def test_an_unfinished_game_and_a_report_without_points_are_left_out():
    rounds = [
        _round(
            1,
            "Jornada 1",
            _game(10, "A", "B", [_report(1, "X", DEF, 3)], status="preview"),
            _game(11, "C", "D", [_report(2, "Y", DEF, None)]),
        )
    ]
    assert _apps(rounds) == []


# ---------------------------------------------------------------------------
# opponent_deltas
# ---------------------------------------------------------------------------


def test_a_delta_is_against_the_players_own_mean_elsewhere():
    rounds = _defender_season({"Getafe": 4, "Elche": 6, "Celta": 5, "Barcelona": -7})
    deltas = oe.opponent_deltas(_apps(rounds), "Barcelona", {DEF})
    assert [round(d, 2) for d, _ in deltas] == [-12.0]


def test_the_baseline_leaves_out_every_watched_opponent():
    """A bad afternoon against Madrid must not lower the bar the Barcelona
    game is measured against."""
    rounds = _defender_season(
        {"Getafe": 4, "Elche": 6, "Celta": 5, "Real Madrid": -10, "Barcelona": -7}
    )
    deltas = oe.opponent_deltas(_apps(rounds), "Barcelona", {DEF})
    assert [round(d, 2) for d, _ in deltas] == [-12.0]


def test_a_player_with_too_few_other_games_has_no_baseline():
    rounds = _defender_season({"Getafe": 4, "Elche": 6, "Barcelona": -7})
    assert oe.opponent_deltas(_apps(rounds), "Barcelona", {DEF}) == []


def test_only_the_asked_positions_are_measured():
    rounds = _defender_season({"Getafe": 4, "Elche": 6, "Celta": 5, "Barcelona": -7})
    assert oe.opponent_deltas(_apps(rounds), "Barcelona", {GK, MID}) == []


# ---------------------------------------------------------------------------
# summarize / by_match
# ---------------------------------------------------------------------------


def test_summary_counts_how_many_fell_below_their_own_mean():
    deltas = [(-4.0, None), (-2.0, None), (1.0, None)]
    summary = oe.summarize(deltas)
    assert summary == {"n": 3, "mean": -5 / 3, "median": -2.0, "below": 2}


def test_an_empty_sample_has_no_summary():
    assert oe.summarize([]) is None


def test_by_match_groups_one_teams_defence_in_one_game():
    """Appearances in one game are not independent: one 6–1 sinks the whole
    back line. The per-match view is the honest count."""
    a = oe.Appearance(1, "A", DEF, "Alavés", "Barcelona", False, -7, 9, "J11", 50)
    b = oe.Appearance(2, "B", DEF, "Alavés", "Barcelona", False, -5, 9, "J11", 50)
    c = oe.Appearance(3, "C", DEF, "Betis", "Barcelona", True, 6, 8, "J9", 51)
    matches = oe.by_match([(-6.0, a), (-4.0, b), (2.0, c)])
    assert matches == [
        {"round_name": "J11", "team": "Alavés", "home": False, "n": 2, "mean": -5.0},
        {"round_name": "J9", "team": "Betis", "home": True, "n": 1, "mean": 2.0},
    ]


# ---------------------------------------------------------------------------
# jp_vs_real
# ---------------------------------------------------------------------------


def test_jp_and_real_deltas_are_measured_on_the_same_rounds():
    """Whether Jornada Perfecta already prices the fixture in: its projection
    against the player's own usual projection, beside the same for the
    points he actually scored."""
    rounds = _defender_season({"Getafe": 4, "Elche": 6, "Celta": 5, "Barcelona": -7})
    league_jp = {100: {"1": 400}, 101: {"1": 420}, 102: {"1": 410}, 103: {"1": 440}}
    rows = oe.jp_vs_real(_apps(rounds), league_jp, "Barcelona", {DEF})
    assert len(rows) == 1
    jp_delta, real_delta, app = rows[0]
    assert (jp_delta, real_delta, app.points) == (30.0, -12.0, -7)


def test_a_round_without_a_league_jp_capture_is_not_used():
    rounds = _defender_season({"Getafe": 4, "Elche": 6, "Celta": 5, "Barcelona": -7})
    league_jp = {100: {"1": 400}, 101: {"1": 420}, 103: {"1": 440}}
    assert oe.jp_vs_real(_apps(rounds), league_jp, "Barcelona", {DEF}) == []


# ---------------------------------------------------------------------------
# which rounds a run reads
# ---------------------------------------------------------------------------


def test_a_run_reads_each_recent_matchday_once_and_no_more_than_its_limit():
    season = [
        {"id": 1, "name": "Jornada 1", "status": "finished"},
        {"id": 6, "name": "Jornada 6", "status": "finished"},
        {"id": 2, "name": "Jornada 2", "status": "finished"},
        {"id": 60, "name": "Jornada 6 (aplazada)", "status": "finished"},
        {"id": 3, "name": "Jornada 3", "status": "active"},
        {"id": 4, "name": "Jornada 4", "status": "pending"},
    ]

    assert oe.matchdays_to_read(season, 8) == [3, 60, 2, 1]
    assert oe.matchdays_to_read(season, 2) == [3, 60]
