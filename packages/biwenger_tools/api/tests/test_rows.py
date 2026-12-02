"""Unit tests for the Oráculo join in `api/logic/rows.py`.

The row already carries Biwenger and Jornada Perfecta. This adds a third
source, and every test here is about the ways a third source can quietly
poison a decision rather than about the happy path.
"""

from packages.biwenger_tools.api.logic import custom_prediction as cp
from packages.biwenger_tools.api.logic import rows as rows_mod
from packages.biwenger_tools.api.logic.player_matching import build_jp_index

_SCALE = cp.ProjectionScale(oraculo=(0.0, 10.0), jp=(0.0, 1_000.0))


def _bw(bw_id, name, position=3, price=1_000_000):
    return {"id": bw_id, "name": name, "position": position, "price": price}


def _oraculo(name, slug, points, chance=70):
    return {
        "playerName": name,
        "slug": slug,
        "predictedPoints": points,
        "chance": chance,
    }


def _index(entries):
    return rows_mod.build_oraculo_index(entries)


# --- the join itself -------------------------------------------------------


def test_a_matched_player_carries_the_oraculo_numbers():
    index = _index([_oraculo("Pedri", "pedri-1", 5.4, 80)])
    row = rows_mod.build_row(_bw(1, "Pedri"), build_jp_index([]), index)
    assert row["oraculo_points"] == 5.4
    assert row["oraculo_chance"] == 80
    assert row["oraculo_matched"] is True


def test_an_unmatched_player_is_marked_not_zeroed():
    """`sf_of` returning 0 for a player JP does not carry once took the league
    ranking down. A second source must not repeat it: "no opinion" and "bad"
    are different states and only one of them should move a projection."""
    row = rows_mod.build_row(_bw(1, "Nadie"), build_jp_index([]), _index([]))
    assert row["oraculo_matched"] is False
    assert row["oraculo_points"] is None
    assert row["oraculo_chance"] is None


def test_a_zero_projection_is_an_opinion_not_a_gap():
    """The site prints `Esperado 0.00` for a player it expects not to play.
    That is an answer, and it must not read as "not carried"."""
    index = _index([_oraculo("Suplente", "suplente-9", 0.0, 10)])
    row = rows_mod.build_row(_bw(9, "Suplente"), build_jp_index([]), index)
    assert row["oraculo_matched"] is True
    assert row["oraculo_points"] == 0.0


def test_no_oraculo_index_leaves_the_row_untouched():
    """Every existing caller passes two arguments. The third is optional so
    the join lands without a flag day, and a row built without it must look
    exactly as it does today."""
    row = rows_mod.build_row(_bw(1, "Pedri"), build_jp_index([]))
    assert row["oraculo_matched"] is False
    assert "jp_player" in row


# --- the lists -------------------------------------------------------------


def test_the_lists_a_player_appears_on_ride_along():
    index = rows_mod.build_oraculo_index(
        [_oraculo("Pedri", "pedri-1", 5.4)],
        lists={"goleadores": ["pedri-1"], "chollos": ["otro-2"]},
    )
    row = rows_mod.build_row(_bw(1, "Pedri"), build_jp_index([]), index)
    assert row["oraculo_lists"] == ["goleadores"]


def test_a_player_on_no_list_gets_an_empty_list_not_none():
    """An empty list is "checked, not on any", which is the normal state of
    92% of players. `None` would read as "never looked"."""
    index = _index([_oraculo("Pedri", "pedri-1", 5.4)])
    row = rows_mod.build_row(_bw(1, "Pedri"), build_jp_index([]), index)
    assert row["oraculo_lists"] == []


def test_lists_are_sorted_so_the_stars_are_stable():
    index = rows_mod.build_oraculo_index(
        [_oraculo("Pedri", "pedri-1", 5.4)],
        lists={"goleadores": ["pedri-1"], "asistentes": ["pedri-1"]},
    )
    row = rows_mod.build_row(_bw(1, "Pedri"), build_jp_index([]), index)
    assert row["oraculo_lists"] == ["asistentes", "goleadores"]


# --- coverage, which decides whether the blend runs at all -----------------


def test_coverage_counts_rows_with_an_opinion():
    index = _index([_oraculo("A", "a-1", 4.0), _oraculo("B", "b-2", 3.0)])
    jp = build_jp_index([])
    built = [
        rows_mod.build_row(_bw(1, "A"), jp, index),
        rows_mod.build_row(_bw(2, "B"), jp, index),
        rows_mod.build_row(_bw(3, "C"), jp, index),
        rows_mod.build_row(_bw(4, "D"), jp, index),
    ]
    assert rows_mod.oraculo_coverage(built) == 0.5


def test_coverage_ignores_a_row_matched_by_name_without_points():
    index = _index([_oraculo("A", "a-1", 4.0), _oraculo("B", "b-2", None)])
    jp = build_jp_index([])
    built = [
        rows_mod.build_row(_bw(1, "A"), jp, index),
        rows_mod.build_row(_bw(2, "B"), jp, index),
    ]
    assert [row["oraculo_matched"] for row in built] == [True, True]
    assert rows_mod.oraculo_coverage(built) == 0.5


def test_coverage_of_nothing_is_zero_not_a_crash():
    assert rows_mod.oraculo_coverage([]) == 0.0


# --- the row builders forward the index -------------------------------------


def test_build_squad_rows_forwards_the_oraculo_index():
    index = _index([_oraculo("Pedri", "pedri-1", 5.4)])
    squad = [{"id": 1, "owner": {}}]
    rows = rows_mod.build_squad_rows(
        squad, {1: _bw(1, "Pedri")}, build_jp_index([]), index
    )
    assert rows[0]["oraculo_matched"] is True


def test_build_squad_rows_with_no_index_matches_nothing():
    """Every existing caller omits the index; nothing must break for them."""
    squad = [{"id": 1, "owner": {}}]
    rows = rows_mod.build_squad_rows(squad, {1: _bw(1, "Pedri")}, build_jp_index([]))
    assert rows[0]["oraculo_matched"] is False


def test_build_market_rows_forwards_the_oraculo_index():
    index = _index([_oraculo("Pedri", "pedri-1", 5.4)])
    sale = {"player": {"id": 1}}
    rows = rows_mod.build_market_rows(
        [sale], {1: _bw(1, "Pedri")}, build_jp_index([]), index
    )
    assert rows[0]["oraculo_matched"] is True


# --- the blend: k is a global input, never recomputed per table ------------


def _jp_with_rate(name, slug, rate):
    return {"name": name, "slug": slug, "predict": [{"type": 2, "rate": rate}]}


def test_the_same_player_gets_the_same_projection_in_two_different_tables():
    """The defect this closes: the scale used to be derived from whichever
    rows a given photo happened to render, so the same player could blend to
    three different numbers depending on who shared his table. The scale is
    now an input the caller supplies once per request — passing the same
    scale into two disjoint row-sets must land the shared player on the same
    number."""
    index = _index(
        [
            _oraculo("A", "a-1", 4.0),
            _oraculo("B", "b-2", 3.0),
            _oraculo("C", "c-3", 5.0),
        ]
    )
    jp = build_jp_index(
        [
            _jp_with_rate("A", "a", 430),
            _jp_with_rate("B", "b", 300),
            _jp_with_rate("C", "c", 500),
        ]
    )
    biwenger_players = {1: _bw(1, "A"), 2: _bw(2, "B"), 3: _bw(3, "C")}

    rows_with_b = rows_mod.build_squad_rows(
        [{"id": 1, "owner": {}}, {"id": 2, "owner": {}}],
        biwenger_players,
        jp,
        index,
        oraculo_scale=_SCALE,
    )
    rows_with_c = rows_mod.build_squad_rows(
        [{"id": 1, "owner": {}}, {"id": 3, "owner": {}}],
        biwenger_players,
        jp,
        index,
        oraculo_scale=_SCALE,
    )

    a_with_b = next(r for r in rows_with_b if r["name"] == "A")
    a_with_c = next(r for r in rows_with_c if r["name"] == "A")
    assert a_with_b["custom_prediction"] is not None
    assert a_with_b["custom_prediction"] == a_with_c["custom_prediction"]


def test_no_scale_leaves_the_row_with_no_custom_prediction_key():
    """Every existing caller omits `oraculo_scale`. Nothing must break for
    them, and nothing must silently blend without a scale to convert
    Oráculo's range."""
    index = _index([_oraculo("Pedri", "pedri-1", 5.4)])
    squad = [{"id": 1, "owner": {}}]
    rows = rows_mod.build_squad_rows(
        squad, {1: _bw(1, "Pedri")}, build_jp_index([]), index
    )
    assert "custom_prediction" not in rows[0]


def _two_squads(points):
    """Ten players, five per squad; `points` gives each one's Oráculo number
    (`None` for a name match without one). Returns both squads' rows, built
    from the request's own scale."""
    from packages.biwenger_tools.api.logic import custom_prediction as cp

    names = [f"Jugador{chr(65 + n)}" for n in range(10)]
    index = _index([_oraculo(name, name.lower(), p) for name, p in zip(names, points)])
    jp = build_jp_index(
        [
            _jp_with_rate(name, name.lower(), 300 + 20 * n)
            for n, name in enumerate(names)
        ]
    )
    players = {n: _bw(n, name) for n, name in enumerate(names, start=1)}
    scale = cp.global_scale(players, jp, index)
    squads = []
    for ids in (range(1, 6), range(6, 11)):
        squad = [{"id": n, "owner": {}} for n in ids]
        squads.append(
            rows_mod.build_squad_rows(squad, players, jp, index, oraculo_scale=scale)
        )
    return squads


def _blended(rows):
    return ["custom_prediction" in row for row in rows]


def test_two_tables_of_one_request_blend_together_above_the_league_floor():
    """One squad has points for two of its five players, the other for all
    five: seven in ten league-wide. Both are blended, so a comparison between
    them reads one projection; the three without points keep their JP rate."""
    thin, full = _two_squads([4.0, 5.0, None, None, None, 3.0, 4.5, 5.5, 6.0, 2.5])

    assert _blended(thin) == _blended(full) == [True] * 5
    assert [r["custom_prediction"] for r in thin[2:]] == [340, 360, 380]
    assert any(r["custom_prediction"] != 300 + 20 * n for n, r in enumerate(thin[:2]))


def test_two_tables_of_one_request_stay_on_jp_together_below_the_league_floor():
    """The same full squad beside a thinner league (five in ten): neither is
    blended, although on its own it has points for every player."""
    thin, full = _two_squads([4.0, None, None, None, None, 3.0, 4.5, 5.5, 6.0, None])

    assert _blended(thin) == _blended(full) == [False] * 5


# --- the shortlists are readable before the projections exist --------------


def test_a_shortlisted_player_is_found_even_with_no_prediction_for_him():
    """Oráculo's projections fill up as the matchday approaches — 67 players
    three days out, 325 by the eve — while the shortlists are published from
    the start. Resolving a player only through the projections made the
    shortlists invisible for most of the week, which is most of the market."""
    index = rows_mod.build_oraculo_index(
        [],  # no projections yet, as on a Monday
        lists={"chollos": ["ganga-7"]},
        shortlist_entries=[
            {"playerName": "Ganga", "slug": "ganga-7", "predictedPoints": 3.8}
        ],
    )
    row = rows_mod.build_row(_bw(1, "Ganga"), build_jp_index([]), index)
    assert row["oraculo_lists"] == ["chollos"]
    # Still no projection: being on a list is not a number.
    assert row["oraculo_matched"] is False
    assert row["oraculo_points"] is None


def test_a_projection_still_wins_when_both_carry_the_player():
    index = rows_mod.build_oraculo_index(
        [_oraculo("Ganga", "ganga-7", 4.2)],
        lists={"chollos": ["ganga-7"]},
        shortlist_entries=[
            {"playerName": "Ganga", "slug": "ganga-7", "predictedPoints": 3.8}
        ],
    )
    row = rows_mod.build_row(_bw(1, "Ganga"), build_jp_index([]), index)
    assert row["oraculo_points"] == 4.2
    assert row["oraculo_lists"] == ["chollos"]


# --- clause fields ----------------------------------------------------------


def test_a_squad_row_carries_the_raw_clause_lock():
    """The protection-ending alert needs the epoch itself, not the rendered
    "No (3d)" cell."""
    squad = [
        {"id": 1, "owner": {"clause": 9_000_000, "clauseLockedUntil": 1_790_000_000}}
    ]
    rows = rows_mod.build_squad_rows(
        squad, {1: _bw(1, "Pedri")}, build_jp_index([]), include_clause=True
    )
    assert rows[0]["clause_locked_until"] == 1_790_000_000
    assert rows[0]["clause_value"] == 9_000_000


def test_a_row_carries_the_players_team():
    """The market's fixture column looks the player's club up by id."""
    row = rows_mod.build_row(
        {**_bw(1, "Pedri"), "teamID": 3}, build_jp_index([]), _index([])
    )
    assert row["team_id"] == 3


# --- real output from the catalogue already loaded ---------------------------


def test_a_row_carries_the_catalogue_s_real_output():
    bw = {
        **_bw(1, "A"),
        "points": 40,
        "playedHome": 3,
        "playedAway": 2,
        "fitness": [6, 4, None, 8, 2],
        "priceIncrement": 30_000,
    }
    row = rows_mod.build_row(bw, build_jp_index([]))
    assert row["points"] == 40
    assert row["games"] == 5
    assert row["points_per_game"] == 8.0
    assert row["fitness"] == [6, 4, None, 8, 2]
    assert row["price_increment"] == 30_000


def test_a_player_with_no_games_has_no_points_per_game():
    row = rows_mod.build_row(_bw(1, "A"), build_jp_index([]))
    assert row["games"] == 0 and row["points_per_game"] is None


def test_the_catalogue_is_in_the_system_the_projections_are_in():
    """Real output is only comparable to the projections if both are asked in
    the same scoring system."""
    from packages.biwenger_tools.api import config

    assert f"score={config.JP_SCORE_TYPE}" in config.ALL_PLAYERS_DATA_URL.split("?")[
        1
    ].split("&")
