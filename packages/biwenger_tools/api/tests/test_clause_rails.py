"""Tests for `clause_rails`: when a rival's clause is worth paying."""

from packages.biwenger_tools.api.logic import clause_rails
from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID


def _player(bw_id, sf, position, price=5_000_000, **extra):
    return {
        "bw_id": bw_id,
        "name": f"P{bw_id}",
        "price": price,
        "position_id": position,
        "alt_positions": [],
        "jp_player": {
            "status": "ok",
            "nextMatch": {"status": "pending", "playerInLineup": True},
            "predict": [{"type": 2, "rate": sf}],
        },
        **extra,
    }


def _mine():
    return (
        [_player(1, 400, GK)]
        + [_player(10 + i, 300, DEF) for i in range(4)]
        + [_player(20 + i, 300, MID) for i in range(4)]
        + [_player(30 + i, 200, FWD) for i in range(2)]
    )


def _target(bw_id=99, sf=700, price=4_000_000, clause=4_400_000, owner=50):
    return _player(
        bw_id, sf, FWD, price=price, clause_value=clause, owner_user_id=owner
    )


def test_a_fair_clause_on_a_player_who_walks_into_the_eleven_passes():
    (passed,) = clause_rails.passing(_mine(), [_target()], leader_id=None)
    assert passed["bw_id"] == 99
    assert passed["clause_gain"] > 0
    assert round(passed["clause_ratio"], 2) == 1.1


def test_a_clause_far_over_the_player_s_value_is_refused():
    target = _target(clause=int(4_000_000 * 1.3))
    assert clause_rails.passing(_mine(), [target], leader_id=None) == []


def test_the_leader_is_paid_only_at_a_tighter_ratio():
    fair = _target(clause=int(4_000_000 * 1.2), owner=50)
    assert clause_rails.passing(_mine(), [fair], leader_id=50) == []
    assert clause_rails.passing(_mine(), [fair], leader_id=51) != []


def test_a_player_the_eleven_would_not_field_is_refused():
    bench = _target(sf=50)
    assert clause_rails.passing(_mine(), [bench], leader_id=None) == []


def test_too_little_gain_per_million_is_refused():
    pricey = _target(sf=230, price=40_000_000, clause=40_000_000)
    assert clause_rails.passing(_mine(), [pricey], leader_id=None) == []


def test_an_unknown_value_is_never_paid():
    assert clause_rails.passing(_mine(), [_target(price=0)], leader_id=None) == []


def test_the_best_gain_per_million_comes_first():
    cheap = _target(bw_id=98, sf=500, price=2_000_000, clause=2_200_000)
    dear = _target(bw_id=99, sf=700, price=9_000_000, clause=9_900_000)
    ranked = clause_rails.passing(_mine(), [dear, cheap], leader_id=None)
    assert [r["bw_id"] for r in ranked] == [98, 99]


def test_the_search_stops_at_its_deadline():
    import time

    assert (
        clause_rails.passing(
            _mine(), [_target()], leader_id=None, deadline=time.monotonic() - 1
        )
        == []
    )


def test_the_leader_is_the_first_in_the_standings():
    standings = [{"id": 5, "position": 2}, {"id": 6, "position": 1}]
    assert clause_rails.leader_id(standings) == 6
    assert clause_rails.leader_id([]) is None
    assert clause_rails.leader_id(object()) is None
