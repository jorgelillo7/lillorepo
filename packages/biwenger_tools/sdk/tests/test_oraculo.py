"""Unit tests for `packages/biwenger_tools/sdk/oraculo.py`.

Every payload comes from `tests/data/`; nothing here touches the network. The
two fixtures are hand-built in the shape the real sources serve — a JSON body
for the API, and an HTML page carrying the RSC flight payload the page route
hides its data in.
"""

import os

import pytest
import requests
import requests_mock

from packages.biwenger_tools.sdk import oraculo


@pytest.fixture(autouse=True)
def reset_cache():
    oraculo._CACHE.clear()
    yield
    oraculo._CACHE.clear()


def _data(name):
    path = os.path.join(os.path.dirname(__file__), "data", name)
    with open(path, encoding="utf-8") as handle:
        return handle.read()


@pytest.fixture
def picks_body():
    import json

    return json.loads(_data("oraculo_picks.json"))


@pytest.fixture
def predictions_html():
    return _data("oraculo_predictions.html")


# --- fetch_picks -----------------------------------------------------------


def test_picks_returns_the_lists_and_the_matchday(picks_body):
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        result = oraculo.fetch_picks()
    assert result["matchday"] == 7
    assert result["generated_at"] == "2026-09-16T21:00:00+00:00"
    assert sorted(result["picks"]) == [
        "asistentes",
        "capitanes",
        "centrocampistas",
        "chollos",
        "defensas",
        "delanteros",
        "goleadores",
        "porteros",
    ]


def test_the_scoring_system_is_verified_not_assumed(picks_body):
    """The single check that matters. The page routes serve LaLiga Fantasy
    where this serves Biwenger, and the same player reads 7.38 on one and 3.60
    on the other — so a silently swapped default would halve every projection
    while looking healthy."""
    picks_body["data"]["sistema"] = "la-liga-fantasy"
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        with pytest.raises(oraculo.OraculoError, match="sistema"):
            oraculo.fetch_picks()


def test_lists_a_player_belongs_to_are_resolvable(picks_body):
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        result = oraculo.fetch_picks()
    assert oraculo.lists_for(result, 2) == ["delanteros", "goleadores"]
    assert oraculo.lists_for(result, 1) == ["chollos"]
    assert oraculo.lists_for(result, 999) == []


def test_an_http_failure_raises_rather_than_returning_nothing():
    """A silent empty list would read as 'Oráculo has no opinion on anybody',
    which is indistinguishable from a thin midweek read — and the two call for
    opposite responses."""
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), status_code=500)
        with pytest.raises(oraculo.OraculoError):
            oraculo.fetch_picks()


def test_a_timeout_raises_too():
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), exc=requests.exceptions.ConnectTimeout)
        with pytest.raises(oraculo.OraculoError):
            oraculo.fetch_picks()


def test_the_second_call_is_served_from_cache(picks_body):
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        oraculo.fetch_picks()
        oraculo.fetch_picks()
        assert m.call_count == 1


# --- fetch_predictions -----------------------------------------------------


def test_predictions_are_read_out_of_the_flight_payload(predictions_html):
    """The page ships its data inside `self.__next_f.push([1, "..."])`. This is
    the fragile half of the reader: a framework change breaks this test, loudly,
    rather than the service."""
    with requests_mock.Mocker() as m:
        m.get(oraculo.PREDICTIONS_URL, text=predictions_html)
        rows = oraculo.fetch_predictions()
    assert {r["playerId"] for r in rows} == {10, 11, 12}


def test_an_unparseable_page_raises(predictions_html):
    with requests_mock.Mocker() as m:
        m.get(oraculo.PREDICTIONS_URL, text="<html>no flight payload here</html>")
        with pytest.raises(oraculo.OraculoError):
            oraculo.fetch_predictions()


def test_rows_are_filtered_to_one_matchday(predictions_html):
    """The page carries the matchday in play and the one coming at once. Mixing
    them would score a squad against games already played."""
    with requests_mock.Mocker() as m:
        m.get(oraculo.PREDICTIONS_URL, text=predictions_html)
        rows = oraculo.fetch_predictions()
    kept = oraculo.rows_for_dates(rows, {"2026-09-18", "2026-09-20"})
    assert {r["playerId"] for r in kept} == {10, 12}


def test_matchday_dates_come_from_the_api_fixtures(picks_body):
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        result = oraculo.fetch_picks()
    assert oraculo.matchday_dates(result) == {"2026-09-18", "2026-09-20"}


def test_a_row_without_a_projection_is_kept_and_marked(predictions_html):
    """Zero is an answer — the site shows `Esperado 0.00` for a player it
    expects not to play. Dropping the row would be indistinguishable from
    Oráculo not carrying him, and those mean different things."""
    with requests_mock.Mocker() as m:
        m.get(oraculo.PREDICTIONS_URL, text=predictions_html)
        rows = oraculo.fetch_predictions()
    no_points = next(r for r in rows if r["playerId"] == 12)
    assert no_points["predictedPoints"] == 0


# --- the client says who it is ---------------------------------------------


def test_the_reader_identifies_itself(picks_body):
    """Never a copy of browser headers. The site keeps the ability to see,
    rate-limit or block this, which is the difference between reading and
    hiding."""
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        oraculo.fetch_picks()
        agent = m.last_request.headers["User-Agent"]
    assert "lillorepo" in agent
    assert "Mozilla" not in agent


def test_the_cache_expires_after_its_ttl(picks_body, monkeypatch):
    """The model retrains hourly; past the TTL the next read has to reach the
    site again, or a warm instance would serve yesterday's picks forever."""
    now = [1000.0]
    monkeypatch.setattr(oraculo.time, "monotonic", lambda: now[0])
    with requests_mock.Mocker() as m:
        m.get(oraculo.picks_url(), json=picks_body)
        oraculo.fetch_picks()
        now[0] += oraculo.CACHE_TTL_SECONDS - 1
        oraculo.fetch_picks()
        assert m.call_count == 1
        now[0] += 2
        oraculo.fetch_picks()
        assert m.call_count == 2


# --- fetch_team_outlook ----------------------------------------------------


@pytest.fixture
def calendar_html():
    return _data("oraculo_calendar.html")


def test_team_outlook_reads_each_upcoming_fixture_per_team(calendar_html):
    """One row per team and fixture still to play: win/draw/loss, the goals
    each side is expected to score, and the clean sheet those imply."""
    rows = oraculo.team_outlook(oraculo._flight_payload(calendar_html))

    madrid = [r for r in rows if r["team"] == "Real Madrid" and r["matchday"] == 13]
    assert madrid == [
        {
            "team": "Real Madrid",
            "opponent": "Celta Vigo",
            "home": True,
            "matchday": 13,
            "kickoff": "2026-11-22T16:00:00+00:00",
            "win": 0.7142,
            "draw": 0.1749,
            "loss": 0.1109,
            "goals_for": 2.28,
            "goals_against": 0.78,
            "clean_sheet": pytest.approx(0.4584, abs=1e-4),
        }
    ]


def test_a_played_fixture_is_not_an_outlook(calendar_html):
    rows = oraculo.team_outlook(oraculo._flight_payload(calendar_html))

    assert {r["matchday"] for r in rows} == {13, 14}


def test_the_clean_sheet_is_derived_where_the_page_omits_it(calendar_html):
    """The page lists a clean-sheet factor only where it is notable (Madrid's
    0.4605); the rival's expected goals give it for every row, the same way."""
    rows = oraculo.team_outlook(oraculo._flight_payload(calendar_html))

    celta = next(r for r in rows if r["team"] == "Celta de Vigo")
    assert celta["clean_sheet"] == pytest.approx(0.1023, abs=1e-4)


def test_team_outlook_is_fetched_once_an_hour(calendar_html):
    with requests_mock.Mocker() as m:
        m.get(oraculo.CALENDAR_URL, text=calendar_html)
        first = oraculo.fetch_team_outlook()
        second = oraculo.fetch_team_outlook()

    assert first == second and len(first) == 3
    assert m.call_count == 1


# --- fetch_fantasy_points / with_points_from -------------------------------


def test_fantasy_points_asks_for_one_round_and_is_cached():
    body = {"data": {"players": [{"playerId": 1, "predictedPoints": 6.5}]}}
    with requests_mock.Mocker() as m:
        m.get(oraculo.fantasy_points_url(), json=body)
        first = oraculo.fetch_fantasy_points("Regular Season - 7", 2026)
        second = oraculo.fetch_fantasy_points("Regular Season - 7", 2026)

    assert first == second == [{"playerId": 1, "predictedPoints": 6.5}]
    assert m.call_count == 1
    assert m.request_history[0].qs == {
        "leagueid": ["140"],
        "season": ["2026"],
        "round": ["regular season - 7"],
    }


def test_fantasy_points_with_no_players_is_an_error_not_an_empty_list():
    with requests_mock.Mocker() as m:
        m.get(oraculo.fantasy_points_url(), json={"data": {"players": []}})
        with pytest.raises(oraculo.OraculoError):
            oraculo.fetch_fantasy_points("Regular Season - 8", 2026)


def test_fantasy_points_without_a_round_is_an_error_and_no_request():
    with requests_mock.Mocker() as m:
        with pytest.raises(oraculo.OraculoError):
            oraculo.fetch_fantasy_points(None, 2026)
    assert m.call_count == 0


def test_page_rows_take_points_for_the_same_player_and_fixture_only():
    page = [
        {"playerId": 1, "fixtureId": 9, "predictedPoints": 5.0, "chance": 80},
        {"playerId": 2, "fixtureId": 9, "predictedPoints": 4.0, "chance": 90},
        {"playerId": 3, "fixtureId": 4, "predictedPoints": 3.0, "chance": 70},
    ]
    scored = [
        {"playerId": 1, "fixtureId": 9, "predictedPoints": 7.2},
        {"playerId": 2, "fixtureId": 9, "predictedPoints": 0},
        {"playerId": 3, "fixtureId": 5, "predictedPoints": 6.0},
    ]

    rows = oraculo.with_points_from(page, scored)

    assert [row["predictedPoints"] for row in rows] == [7.2, 0, None]
    assert [row["chance"] for row in rows] == [80, 90, 70]
    assert page[0]["predictedPoints"] == 5.0


# --- in_sofascore ----------------------------------------------------------


def test_page_points_are_replaced_by_the_sofascore_lists_or_dropped():
    """The predictions page is fixed to Diario AS. A player on the API's
    SofaScore lists takes that number; any other keeps his row — his `chance`
    and his identity are scale-free — but loses the Diario AS points."""
    page = [
        {"playerId": 1, "fixtureId": 9, "predictedPoints": 5.74, "chance": 80},
        {"playerId": 2, "fixtureId": 9, "predictedPoints": 4.10, "chance": 90},
    ]
    picks = {
        "centrocampistas": [{"playerId": 1, "fixtureId": 9, "predictedPoints": 8.41}],
        "capitanes": [{"playerId": 1, "fixtureId": 9, "predictedPoints": 8.41}],
    }

    rows = oraculo.in_sofascore(page, picks)

    assert rows == [
        {"playerId": 1, "fixtureId": 9, "predictedPoints": 8.41, "chance": 80},
        {"playerId": 2, "fixtureId": 9, "predictedPoints": None, "chance": 90},
    ]
    assert page[0]["predictedPoints"] == 5.74  # the input is not mutated


def test_a_pick_for_another_fixture_does_not_lend_its_points():
    page = [{"playerId": 1, "fixtureId": 9, "predictedPoints": 5.0}]
    picks = {"porteros": [{"playerId": 1, "fixtureId": 8, "predictedPoints": 7.0}]}

    assert oraculo.in_sofascore(page, picks)[0]["predictedPoints"] is None


# --- one matchday's page ---------------------------------------------------


def test_a_matchdays_page_is_asked_by_season_and_number_and_cached(predictions_html):
    url = oraculo.round_predictions_url(2026, 23)
    assert url.endswith("/biwenger/predicciones/la-liga/temporada-2026/jornada-23")
    with requests_mock.Mocker() as m:
        m.get(url, text=predictions_html)
        first = oraculo.fetch_round_predictions(2026, 23)
        second = oraculo.fetch_round_predictions(2026, 23)

    assert {r["playerId"] for r in first} == {10, 11, 12}
    assert first == second
    assert m.call_count == 1
    assert oraculo.round_name(23) == "Regular Season - 23"


def test_a_matchdays_page_without_a_matchday_is_an_error_and_no_request():
    with requests_mock.Mocker() as m:
        with pytest.raises(oraculo.OraculoError):
            oraculo.fetch_round_predictions(2026, None)
    assert m.call_count == 0


def test_a_matchdays_page_is_completed_with_the_players_it_lacks():
    """The matchday's page lags: a player missing from it is taken from the
    round-less page, with his own fixture. The page's row wins for a player
    on both."""
    page = [{"playerId": 1, "fixtureId": 70, "chance": 80}]
    next_fixture = [
        {"playerId": 1, "fixtureId": 70, "chance": 10},
        {"playerId": 2, "fixtureId": 70, "chance": 60},
        {"playerId": 3, "fixtureId": 99, "chance": 90},
    ]

    rows = oraculo.with_missing_from(page, next_fixture)

    assert rows == [page[0], next_fixture[1], next_fixture[2]]
    # A game of another matchday lends the row no points for this one.
    scored = [{"playerId": 3, "fixtureId": 70, "predictedPoints": 0.7}]
    assert oraculo.with_points_from(rows, scored)[2]["predictedPoints"] is None
