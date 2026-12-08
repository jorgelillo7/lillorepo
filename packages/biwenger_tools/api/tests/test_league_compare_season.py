"""Tests for the season half of `logic/league_compare.py`: each squad's best
eleven by points per game, its weakest line, what its starters' clauses cost
against what they are worth and who could pay them, and the best players
nobody owns.

Squads, managers and players are invented; the catalogue shapes are the ones
`rows.build_squad_rows` and `get_all_players_data_map` produce.
"""

from unittest.mock import MagicMock, patch

import pytest

from packages.biwenger_tools.api.logic import league_cash, league_compare

GK, DEF, MID, FWD = 1, 2, 3, 4
TARGET = "packages.biwenger_tools.api.logic.league_compare"


def _row(pid, position, ppg, price=2_000_000, clause=4_000_000, invested=0, name=None):
    return {
        "bw_id": pid,
        "name": name or f"P{pid}",
        "position_id": position,
        "points_per_game": ppg,
        "price": price,
        "clause_value": clause,
        "clause_invested": invested,
    }


def _squad(first_pid, ppg=5.0, **kwargs):
    """Two keepers, five defenders, five midfielders, four forwards."""
    rows, pid = [], first_pid
    for position, count in ((GK, 2), (DEF, 5), (MID, 5), (FWD, 4)):
        for _ in range(count):
            rows.append(_row(pid, position, ppg, **kwargs))
            pid += 1
    return rows


# ---------------------------------------------------------------------------
# the best eleven by points per game
# ---------------------------------------------------------------------------


def test_the_eleven_is_the_legal_formation_with_the_most_points_per_game():
    """Four forwards at 8 are fielded, and with defenders at 2 and midfielders
    at 3 the cheapest line to thin is the defence: 3-3-4 adds up to more than
    4-2-4 or 5-1-4."""
    rows = [
        *[_row(i, GK, 4.0) for i in (1, 2)],
        *[_row(i, DEF, 2.0) for i in range(3, 8)],
        *[_row(i, MID, 3.0) for i in range(8, 13)],
        *[_row(i, FWD, 8.0) for i in range(13, 17)],
    ]

    result = league_compare.season_eleven(rows)

    assert result["formation"] == "3-3-4"
    assert result["total"] == pytest.approx(
        sum(r["points_per_game"] for r in result["players"])
    )


def test_a_player_without_a_points_per_game_figure_counts_as_zero():
    """A signing with no games has no average: he must not outrank a
    teammate who has one."""
    rows = _squad(1)
    rows[2] = _row(3, DEF, None)

    result = league_compare.season_eleven(rows)

    assert 3 not in {r["bw_id"] for r in result["players"]}


def test_a_squad_that_cannot_field_an_eleven_has_none():
    assert league_compare.season_eleven(_squad(1)[:8]) is None


def test_the_weakest_line_is_the_one_with_the_lowest_average_not_the_lowest_sum():
    """A lone keeper at 5 adds less than three midfielders at 4, but the
    midfield is the weaker line per player."""
    players = [
        _row(1, GK, 5.0),
        _row(2, MID, 4.0),
        _row(3, MID, 4.0),
        _row(4, MID, 4.0),
        _row(5, FWD, 6.0),
    ]

    position, mean = league_compare.weakest_line(players)

    assert position == MID
    assert mean == pytest.approx(4.0)


# ---------------------------------------------------------------------------
# clauses and who could pay them
# ---------------------------------------------------------------------------


def _rival(name, cash, invested=0, value=0):
    return {
        "name": name,
        "cash": cash,
        "recoverable": league_cash.recoverable(invested),
        "max_bid": league_cash.max_bid(cash, value),
    }


def test_a_rival_pays_from_cash_plus_what_lowering_his_clauses_returns():
    """Cash alone, or cash plus 75 % of what he put into his clauses — the
    same reach `/saldos` counts. A rival short of both does not pay."""
    starter = _row(1, FWD, 6.0, price=2_000_000, clause=10_000_000)
    rivals = [
        _rival("Rich", 12_000_000),
        _rival("Lowering", 5_000_000, invested=8_000_000),
        _rival("Short", 3_000_000, invested=8_000_000),
    ]

    got = league_compare.clause_reach(starter, rivals)

    assert got["ratio"] == pytest.approx(5.0)
    assert got["payers"] == 2


def test_a_player_without_a_clause_or_a_price_has_no_ratio_and_no_payers():
    rivals = [_rival("Rich", 99_000_000)]

    no_clause = league_compare.clause_reach(_row(1, FWD, 6.0, clause=0), rivals)
    no_price = league_compare.clause_reach(_row(2, FWD, 6.0, price=0), rivals)

    assert no_clause["ratio"] is None and no_clause["payers"] is None
    assert no_price["ratio"] is None


def test_without_cash_nobody_is_counted_as_able_to_pay():
    """No figure is not zero payers: the ratio stands and the count is
    absent."""
    got = league_compare.clause_reach(_row(1, FWD, 6.0, clause=4_000_000), None)

    assert got["ratio"] == pytest.approx(2.0)
    assert got["payers"] is None


# ---------------------------------------------------------------------------
# the whole report
# ---------------------------------------------------------------------------


def _squads():
    return {
        "Ana": {"manager_id": 1, "rows": _squad(100, ppg=6.0)},
        "Beto": {"manager_id": 2, "rows": _squad(200, ppg=4.0)},
        "Cleo": {"manager_id": 3, "rows": _squad(300, ppg=5.0)},
    }


def _catalogue():
    owned = {r["bw_id"] for s in _squads().values() for r in s["rows"]}
    players = {
        pid: {
            "id": pid,
            "name": f"Owned{pid}",
            "position": 3,
            "points": 50,
            "playedHome": 5,
            "playedAway": 5,
            "price": 1_000_000,
            "status": "ok",
        }
        for pid in owned
    }
    players[900] = {
        "id": 900,
        "name": "Free Star",
        "position": 4,
        "points": 90,
        "playedHome": 5,
        "playedAway": 4,
        "price": 3_000_000,
        "status": "ok",
    }
    players[901] = {
        "id": 901,
        "name": "Free Rare",
        "position": 2,
        "points": 99,
        "playedHome": 2,
        "playedAway": 1,
        "price": 1_000_000,
        "status": "ok",
    }
    players[902] = {
        "id": 902,
        "name": "Free Steady",
        "position": 3,
        "points": 54,
        "playedHome": 6,
        "playedAway": 0,
        "price": 500_000,
        "status": "injured",
    }
    players[903] = {
        "id": 903,
        "name": "Not A Player",
        "position": 5,
        "points": 99,
        "playedHome": 9,
        "playedAway": 9,
        "price": 1,
        "status": "ok",
    }
    return players


def test_managers_are_ranked_by_the_points_per_game_of_their_best_eleven():
    report = league_compare.season_report(_squads(), _catalogue(), None)

    assert [m["name"] for m in report["managers"]] == ["Ana", "Cleo", "Beto"]
    assert report["managers"][0]["total"] == pytest.approx(66.0)


def test_each_starter_carries_its_clause_ratio_and_the_rivals_who_could_pay_it():
    cash = {1: 0, 2: 30_000_000, 3: 1_000_000}

    report = league_compare.season_report(_squads(), _catalogue(), cash)

    ana = report["managers"][0]
    assert len(ana["starters"]) == 11
    assert {s["payers"] for s in ana["starters"]} == {1}
    assert {s["ratio"] for s in ana["starters"]} == {2.0}


def test_a_manager_is_never_counted_among_those_who_could_pay_his_own_clause():
    cash = {1: 99_000_000, 2: 0, 3: 0}

    report = league_compare.season_report(_squads(), _catalogue(), cash)

    ana = next(m for m in report["managers"] if m["name"] == "Ana")
    assert {s["payers"] for s in ana["starters"]} == {0}


def test_the_unowned_are_ranked_by_points_per_game_among_those_with_enough_games():
    report = league_compare.season_report(_squads(), _catalogue(), None)

    names = [p["name"] for p in report["free"]]
    assert names == ["Free Star", "Free Steady"]
    assert report["free"][0]["ppg"] == pytest.approx(10.0)


def test_only_players_in_a_line_are_offered():
    report = league_compare.season_report(_squads(), _catalogue(), None)

    assert "Not A Player" not in [p["name"] for p in report["free"]]


def test_the_free_list_is_cut_to_its_limit():
    catalogue = _catalogue()
    for pid in range(1000, 1030):
        catalogue[pid] = {
            "id": pid,
            "name": f"F{pid}",
            "position": 3,
            "points": 80,
            "playedHome": 8,
            "playedAway": 0,
            "price": 1,
            "status": "ok",
        }

    report = league_compare.season_report(_squads(), catalogue, None, free_limit=5)

    assert len(report["free"]) == 5


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------


def test_the_season_messages_fit_a_telegram_message_each():
    squads = {
        f"Manager {i}": {"manager_id": i, "rows": _squad(100 * i, 5.0 + i / 10)}
        for i in range(1, 9)
    }
    report = league_compare.season_report(
        squads, _catalogue(), {i: 0 for i in range(1, 9)}
    )

    messages = league_compare.render_season(report, "title", note="a note")

    assert len(messages) >= 2
    assert all(len(m) <= league_compare.MESSAGE_LIMIT for m in messages)
    assert "Manager 8" in "".join(messages) and "Free Star" in "".join(messages)


def test_the_season_text_names_the_managers_eleven_weakest_line_and_exposure():
    cash = {1: 0, 2: 30_000_000, 3: 1_000_000}
    report = league_compare.season_report(_squads(), _catalogue(), cash)

    text = "\n".join(league_compare.render_season(report, "t"))

    assert "Ana" in text and "Beto" in text
    assert "pts/partido" in text
    assert "Línea más floja" in text
    assert "2,0×" in text
    assert "Free Star" in text


def test_without_cash_the_text_says_so_instead_of_counting_payers():
    report = league_compare.season_report(_squads(), _catalogue(), None)

    text = "\n".join(league_compare.render_season(report, "t"))

    assert "sin caja" in text.lower()


def test_names_are_escaped_for_telegram_html():
    squads = {"A<b>": {"manager_id": 1, "rows": _squad(100)}}

    report = league_compare.season_report(squads, {}, None)
    text = "\n".join(league_compare.render_season(report, "t"))

    assert "A<b>" not in text and "A&lt;b&gt;" in text


# ---------------------------------------------------------------------------
# reads
# ---------------------------------------------------------------------------


def _ctx():
    biwenger = MagicMock()
    biwenger.get_league_users.return_value = {1: "Ana", 2: "Beto"}
    biwenger.get_manager_squad.side_effect = lambda url, mid: [{"id": mid * 10}]
    return MagicMock(biwenger=biwenger, biwenger_players={}, jp_index={})


def test_one_read_per_manager_gives_both_the_summary_and_the_squads():
    """The season half must not cost a second round of squad reads: Biwenger's
    budget is shared by the whole league."""
    ctx = _ctx()
    rows = [_row(1, MID, 5.0)]
    with (
        patch(f"{TARGET}.build_squad_rows", return_value=rows),
        patch(f"{TARGET}.xi_snapshot", return_value=None),
    ):
        summary, squads = league_compare.collect_with_squads(ctx)

    assert ctx.biwenger.get_league_users.call_count == 1
    assert ctx.biwenger.get_manager_squad.call_count == 2
    assert set(summary) == set(squads) == {"Ana", "Beto"}
    assert squads["Beto"]["manager_id"] == 2
    assert squads["Beto"]["rows"] == rows


def test_collect_is_the_same_summary_as_before():
    ctx = _ctx()
    with (
        patch(f"{TARGET}.build_squad_rows", return_value=[_row(1, MID, 5.0)]),
        patch(f"{TARGET}.xi_snapshot", return_value={"total_sf": 7}),
    ):
        league_compare.reset_cache()
        summary = league_compare.collect(ctx)
        league_compare.reset_cache()

    assert summary["Ana"] == {
        "manager_id": summary["Ana"]["manager_id"],
        "value": 2_000_000,
        "projection": 0,
        "eleven": 7,
        "size": 1,
    }


def test_squad_rows_are_built_with_their_clauses():
    """The season half reads each starter's clause, which only
    `include_clause` puts on a row."""
    ctx = _ctx()
    with (
        patch(f"{TARGET}.build_squad_rows", return_value=[]) as build,
        patch(f"{TARGET}.xi_snapshot", return_value=None),
    ):
        league_compare.collect_with_squads(ctx)

    assert build.call_args.kwargs["include_clause"] is True


# ---------------------------------------------------------------------------
# cash from the archive
# ---------------------------------------------------------------------------

SEASON_START = {"type": "seasonStarted", "content": {}, "date": 1}


def _market(to, amount, date):
    return {
        "type": "market",
        "content": [{"player": 1, "to": {"id": to, "name": "x"}, "amount": amount}],
        "date": date,
    }


def test_cash_is_the_starting_balance_less_what_the_archive_says_was_spent():
    with patch(
        f"{TARGET}.board_archive_store.load",
        return_value=[SEASON_START, _market(1, 4_000_000, 2)],
    ):
        cash = league_compare.archived_cash("26-27", [1, 2])

    assert cash[2] - cash[1] == 4_000_000
    assert cash[2] == league_compare.draft.DEFAULT_BUDGET


def test_an_archive_that_cannot_be_read_gives_no_cash_rather_than_a_guess():
    with patch(f"{TARGET}.board_archive_store.load", side_effect=RuntimeError("down")):
        assert league_compare.archived_cash("26-27", [1]) is None


def test_an_archive_that_never_reaches_a_season_start_gives_no_cash():
    with patch(f"{TARGET}.board_archive_store.load", return_value=[_market(1, 1, 2)]):
        assert league_compare.archived_cash("26-27", [1]) is None


def test_the_keeper_is_never_the_weakest_line():
    """One keeper is not a line: a poor one leaves an outfield line named."""
    players = [
        _row(1, GK, 2.0),
        _row(2, DEF, 5.0),
        _row(3, MID, 4.5),
        _row(4, FWD, 6.0),
    ]

    position, mean = league_compare.weakest_line(players)

    assert position == MID
    assert mean == pytest.approx(4.5)


def test_the_chat_reads_statuses_and_payers_in_spanish():
    free = [
        {
            "position": MID,
            "name": "A",
            "price": 2_000_000,
            "ppg": 6.0,
            "games": 8,
            "status": "doubt",
        },
        {
            "position": FWD,
            "name": "B",
            "price": 3_000_000,
            "ppg": 5.5,
            "games": 9,
            "status": "sanctioned",
        },
    ]

    text = league_compare._free_block(free)

    assert "· duda" in text and "· sancionado" in text
    assert "doubt" not in text and "sanctioned" not in text
    assert league_compare._payers_text(0) == "nadie la paga"
    assert league_compare._payers_text(1) == "1 la paga"
    assert league_compare._payers_text(3) == "3 la pagan"


def test_render_escapes_manager_names():
    summary = {"<b>Lío & Co": {"value": 1, "projection": 2, "eleven": 3, "size": 1}}
    text = league_compare.render(summary, "t")
    assert "&lt;b&gt;Lío &amp; Co" in text
    assert "<b><b>" not in text
