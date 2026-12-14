"""Tests for `logic/round_fixtures.py`: which game each club plays in the
round a lineup lands on, and whose numbers are for that game."""

from datetime import datetime

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import lineup, round_fixtures
from packages.biwenger_tools.api.logic.custom_prediction import ProjectionScale
from packages.biwenger_tools.api.logic.round_fixtures import Fixture, OpenRounds
from packages.biwenger_tools.api.logic.rows import build_oraculo_index

TONIGHT = datetime(2026, 12, 2, 19, 0, tzinfo=MADRID_TZ).timestamp()
FEBRUARY = datetime(2027, 2, 7, 0, 1, tzinfo=MADRID_TZ).timestamp()
FRIDAY = datetime(2026, 12, 4, 21, 0, tzinfo=MADRID_TZ).timestamp()
NOW = datetime(2026, 12, 2, 18, 30, tzinfo=MADRID_TZ)


def _game(game_id, home, away, date):
    return {"id": game_id, "home": {"id": home}, "away": {"id": away}, "date": date}


# A matchday brought forward for clubs 1 and 2; clubs 3 and 4 play it later.
ADVANCED = {
    "id": 23,
    "name": "Jornada 23",
    "games": [_game(100, 1, 2, TONIGHT), _game(101, 3, 4, FEBRUARY)],
    "next": {"id": 15},
}
# The ordinary round after it: everybody plays, against somebody else.
WEEKEND = {
    "id": 15,
    "name": "Jornada 15",
    "games": [_game(200, 1, 3, FRIDAY), _game(201, 4, 2, FRIDAY)],
}
# What the round-less read answers before the advanced kick-off: `next`
# carries only the games about to be played.
ROUND_LESS = {
    "id": 14,
    "name": "Jornada 14",
    "games": [{**_game(90, 1, 4, TONIGHT - 4 * 86400), "status": "finished"}],
    "next": {"id": 23, "name": "Jornada 23", "games": [_game(100, 1, 2, TONIGHT)]},
}


def _get_round(round_id=None):
    return {None: ROUND_LESS, 23: ADVANCED, 15: WEEKEND}[round_id]


def _jp(team, rival):
    return {"teamRemote": team, "nextMatch": {"rivalTeamIdRemote": rival}}


# Jornada Perfecta answers for the weekend's games, for every club.
JP_ON_WEEKEND = [_jp(1, 3), _jp(3, 1), _jp(4, 2), _jp(2, 4)]


def _row(bw_id, team, rival, rate=500, name=None):
    return {
        "bw_id": bw_id,
        "name": name or f"Jugador {bw_id}",
        "team_id": team,
        "jp_player": {
            "predict": [{"type": 2, "rate": rate}],
            "nextMatch": {"rivalTeamIdRemote": rival, "playerInLineup": True},
        },
    }


def test_the_matchday_number_is_read_from_the_round_name():
    assert round_fixtures.number("Jornada 23 (aplazada)") == 23
    assert round_fixtures.number("Jornada 6") == 6
    assert round_fixtures.number(None) is None


def test_every_club_of_the_round_has_its_game_from_the_round_read_by_id():
    fixtures = round_fixtures.by_team(ADVANCED)

    assert fixtures[1] == Fixture(2, True, TONIGHT, 100)
    assert fixtures[2] == Fixture(1, False, TONIGHT, 100)
    assert fixtures[4] == Fixture(3, False, FEBRUARY, 101)
    assert 9 not in fixtures


def test_the_target_round_is_read_whole_and_jp_is_placed_on_the_round_after():
    """The round-less read lists two clubs for the advanced round; the round
    read by id lists all four, and Jornada Perfecta is on the weekend's."""
    rounds = round_fixtures.read_open(_get_round, JP_ON_WEEKEND, NOW)

    assert rounds.target["id"] == 23
    assert set(round_fixtures.by_team(rounds.target)) == {1, 2, 3, 4}
    assert rounds.jp["id"] == 15
    assert rounds.split is True


def test_an_ordinary_round_is_both_the_target_and_jps():
    current = {"id": 14, "games": [], "next": {**WEEKEND}}
    rounds = round_fixtures.read_open(
        lambda rid=None: current if rid is None else WEEKEND, JP_ON_WEEKEND, NOW
    )

    assert rounds.target["id"] == rounds.jp["id"] == 15
    assert rounds.split is False


# "Jornada 8 (aplazada)" on 6 December 2026: read by id it lists the whole
# matchday, nine games played in October and one left for Wednesday. Its games
# score with the eleven frozen in October; the next eleven lands on Jornada 16.
OCTOBER = datetime(2026, 10, 9, 21, 0, tzinfo=MADRID_TZ).timestamp()
WEDNESDAY = datetime(2026, 12, 9, 20, 0, tzinfo=MADRID_TZ).timestamp()
DEC_FRIDAY = datetime(2026, 12, 11, 21, 0, tzinfo=MADRID_TZ).timestamp()
DEC_6 = datetime(2026, 12, 6, 7, 15, tzinfo=MADRID_TZ)
CONTINUED = {
    "id": 5202,
    "name": "Jornada 8 (aplazada)",
    "games": [
        {**_game(300, 1, 2, OCTOBER), "status": "finished"},
        _game(301, 3, 4, WEDNESDAY),
    ],
    "next": {"id": 4914},
}
J16 = {
    "id": 4914,
    "name": "Jornada 16",
    "games": [_game(400, 1, 4, DEC_FRIDAY), _game(401, 3, 2, DEC_FRIDAY)],
}
DEC_ROUND_LESS = {
    "id": 4913,
    "name": "Jornada 15",
    "games": [{**_game(290, 1, 3, FRIDAY), "status": "finished"}],
    "next": {
        "id": 5202,
        "name": "Jornada 8 (aplazada)",
        "games": [_game(301, 3, 4, WEDNESDAY)],
    },
}
JP_ON_J16 = [_jp(1, 4), _jp(4, 1), _jp(3, 2), _jp(2, 3)]


def _dec_round(round_id=None):
    return {None: DEC_ROUND_LESS, 5202: CONTINUED, 4914: J16}[round_id]


def test_a_round_whose_first_game_is_played_is_skipped_for_the_one_after():
    rounds = round_fixtures.read_open(_dec_round, JP_ON_J16, DEC_6)

    assert rounds.target["id"] == 4914
    assert rounds.jp["id"] == 4914
    assert rounds.split is False


def test_the_note_stays_quiet_once_the_eleven_lands_on_the_round_after():
    rounds = round_fixtures.read_open(_dec_round, JP_ON_J16, DEC_6)
    rows = [_row(1, team=1, rival=4), _row(2, team=3, rival=2)]
    round_fixtures.annotate(rows, rounds)

    assert round_fixtures.note(rows, rounds) == ""


def test_an_unreadable_calendar_is_no_rounds_not_an_error():
    def broken(round_id=None):
        raise RuntimeError("boom")

    assert round_fixtures.read_open(broken, JP_ON_WEEKEND, NOW) is None
    assert round_fixtures.read_open(lambda rid=None: None, JP_ON_WEEKEND, NOW) is None


def test_a_club_with_no_game_in_the_round_scores_nothing_in_the_search():
    rows = [_row(1, team=9, rival=1), _row(2, team=1, rival=2)]

    round_fixtures.annotate(rows, OpenRounds(ADVANCED, ADVANCED))

    assert rows[0]["no_round_game"] is True
    assert lineup.projected_sf(rows[0]) == 0
    assert "no_round_game" not in rows[1]
    assert lineup.projected_sf(rows[1]) == 500


def test_jps_number_for_another_game_gives_way_to_oraculos_for_the_rounds_game():
    """Club 1 plays club 2 tonight; Jornada Perfecta's 500 is for club 3 at
    the weekend. Oráculo has tonight's game, so its number is the one read."""
    row = _row(1, team=1, rival=3, name="Esta Noche")
    row["jp_player"]["nextMatch"]["playerInLineup"] = False
    index = build_oraculo_index(
        [
            {
                "playerName": "Esta Noche",
                "slug": "n",
                "predictedPoints": 8.0,
                "chance": 90,
            }
        ]
    )
    scale = ProjectionScale(oraculo=(2.0, 8.0), jp=(100.0, 700.0))

    round_fixtures.annotate([row], OpenRounds(ADVANCED, WEEKEND), index, scale)

    assert row["round_source"] == round_fixtures.ORACULO
    assert (row["custom_prediction"], row["oraculo_chance"]) == (700, 90)
    # Kept apart from the blend, so the ledger's "JP alone" eleven keeps it.
    assert row["round_value"] == 700
    # Jornada Perfecta leaving him out of the weekend's eleven says nothing
    # about tonight.
    assert lineup.projected_sf(row) == 700


def test_a_number_for_another_game_is_kept_and_marked_when_nobody_has_the_rounds():
    row = _row(3, team=3, rival=1, rate=420)

    round_fixtures.annotate([row], OpenRounds(ADVANCED, WEEKEND), {}, None)

    assert row["round_source"] == round_fixtures.OTHER_FIXTURE
    assert lineup.projected_sf(row) == round(420 * 0.85)


def _tonight(rate, per_game, oraculo_points):
    row = {**_row(1, team=1, rival=3, rate=rate, name="Esta Noche")}
    row["points_per_game"] = per_game
    index = build_oraculo_index(
        [{"playerName": "Esta Noche", "slug": "n", "predictedPoints": oraculo_points}]
    )
    return row, index


_SCALE = ProjectionScale(oraculo=(2.0, 5.0, 8.0), jp=(100.0, 320.0, 700.0))


def test_a_stand_in_for_a_game_months_away_does_not_beat_tonights_number_on_points():
    """Club 3 plays its game of the round in February and has only a number
    for the weekend: it is capped by his season output and weighted down. The
    player with a hard game tonight is worth at least his own stand-in value,
    so the season's output decides between them."""
    tonight, index = _tonight(rate=800, per_game=7.6, oraculo_points=5.0)
    stand_in = {**_row(3, team=3, rival=1, rate=345), "points_per_game": 4.0}
    hot_streak = {**_row(4, team=4, rival=2, rate=600), "points_per_game": 3.0}

    rows = [tonight, stand_in, hot_streak]
    round_fixtures.annotate(rows, OpenRounds(ADVANCED, WEEKEND), index, _SCALE)

    assert lineup.projected_sf(stand_in) == round(345 * 0.85)
    assert lineup.projected_sf(hot_streak) == round(300 * 0.85)
    # 320 for tonight's game, 646 as a stand-in: the higher stands.
    assert lineup.projected_sf(tonight) == round(760 * 0.85)


def test_a_good_number_for_tonight_is_kept_above_the_stand_in_floor():
    tonight, index = _tonight(rate=400, per_game=4.0, oraculo_points=8.0)

    round_fixtures.annotate([tonight], OpenRounds(ADVANCED, WEEKEND), index, _SCALE)

    assert lineup.projected_sf(tonight) == 700


def test_a_round_in_play_keeps_every_number_as_it_is():
    """An ordinary weekend: the next round's games are all in one week, so a
    number Jornada Perfecta still holds for the round in play is marked and
    not touched."""
    row = {**_row(1, team=1, rival=4, rate=345), "points_per_game": 2.0}

    round_fixtures.annotate([row], OpenRounds(WEEKEND, None), {}, None)

    assert row["round_source"] == round_fixtures.OTHER_FIXTURE
    assert "custom_prediction" not in row
    assert lineup.projected_sf(row) == 345


def test_a_number_for_the_rounds_own_game_is_left_alone():
    row = _row(1, team=1, rival=2)

    round_fixtures.annotate([row], OpenRounds(ADVANCED, ADVANCED))

    assert "round_source" not in row and "custom_prediction" not in row


def test_rows_are_untouched_without_the_calendar():
    row = _row(1, team=1, rival=3)

    round_fixtures.annotate([row], None)

    assert "round_fixture" not in row


def test_the_message_warns_of_a_split_round_and_is_silent_on_an_ordinary_one():
    rounds = OpenRounds(ADVANCED, WEEKEND)
    rows = [_row(1, team=1, rival=3), _row(3, team=3, rival=1)]
    round_fixtures.annotate(rows, rounds, {}, None)

    text = round_fixtures.note(rows, rounds)

    assert "Jornada 23" in text and "jornada partida" in text
    assert "1 de los once juegan el suyo más adelante (desde el 07/02)" in text
    assert "2 van valorados con la previsión de otro partido" in text

    ordinary = OpenRounds(WEEKEND, WEEKEND)
    plain = [_row(1, team=1, rival=3)]
    round_fixtures.annotate(plain, ordinary)
    assert round_fixtures.note(plain, ordinary) == ""
    assert round_fixtures.note(plain, None) == ""


def test_a_round_in_play_does_not_read_as_a_split_one():
    """On a weekend morning the next round is the target while Jornada
    Perfecta still answers for the game a club has yet to play in the current
    one. Every game of the target is in one week, so nothing is said."""
    rounds = OpenRounds(WEEKEND, None)
    rows = [_row(1, team=1, rival=4), _row(4, team=4, rival=2)]
    round_fixtures.annotate(rows, rounds, {}, None)

    assert rows[0]["round_source"] == round_fixtures.OTHER_FIXTURE
    assert round_fixtures.note(rows, rounds) == ""


def test_a_starter_with_no_game_in_the_round_is_named_in_the_message():
    rounds = OpenRounds(WEEKEND, WEEKEND)
    rows = [_row(9, team=9, rival=1)]
    round_fixtures.annotate(rows, rounds)

    assert "1 de los once no tienen partido en ella" in round_fixtures.note(
        rows, rounds
    )


def test_a_finished_next_match_means_jps_number_is_for_the_game_after():
    """Jornada Perfecta recomputes its numbers overnight once a club's game
    is played but keeps naming that game as `nextMatch` until the round
    closes. The number is then for the club's following game, the round's."""
    row = _row(1, team=1, rival=4, rate=640)
    row["jp_player"]["nextMatch"]["status"] = "finished"

    assert round_fixtures.jp_is_for(row["jp_player"], Fixture(3, True, FRIDAY)) is None

    index = build_oraculo_index(
        [{"playerName": "Jugador 1", "slug": "j", "predictedPoints": 2.0}]
    )
    scale = ProjectionScale(oraculo=(2.0, 8.0), jp=(100.0, 700.0))
    round_fixtures.annotate([row], OpenRounds(WEEKEND, None), index, scale)

    assert "round_source" not in row
    assert lineup.projected_sf(row) == 640


def test_a_pending_next_match_for_another_game_still_gives_way_to_oraculo():
    jp = {"teamRemote": 1, "nextMatch": {"rivalTeamIdRemote": 4, "status": "pending"}}
    assert round_fixtures.jp_is_for(jp, Fixture(3, True, FRIDAY)) is False


def test_finished_next_matches_place_jp_on_no_round():
    """A finished game is no evidence of which round Jornada Perfecta is on."""
    finished = [
        {"teamRemote": t, "nextMatch": {"rivalTeamIdRemote": r, "status": "finished"}}
        for t, r in ((1, 4), (4, 1), (3, 2), (2, 3))
    ]
    assert round_fixtures.jp_share(WEEKEND, finished) == 0.0
    assert round_fixtures.jp_share(WEEKEND, finished + [_jp(1, 3)]) == 1.0
