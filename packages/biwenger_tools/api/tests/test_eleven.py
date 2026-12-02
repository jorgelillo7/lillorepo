"""Tests for `logic/eleven.py`: the best eleven a pool can field, by any score.

A formation is only legal when every line has enough players, and the best
legal eleven is the one whose scores add up highest. Each case below names a
squad where the greedy answer (the best player of each line, whatever the
shape) would be illegal or beaten.
"""

from packages.biwenger_tools.api.logic import eleven
from packages.biwenger_tools.api.logic.lineup import DEF, FWD, GK, MID


def _p(pid, position, score):
    return {"id": pid, "position": position, "score": score}


def _pick(pool):
    return eleven.best_eleven(pool, lambda p: p["score"], lambda p: p["position"])


def _squad(gk=(5,), de=(5, 5, 5, 5, 5), md=(5, 5, 5, 5, 5), fw=(5, 5, 5, 5)):
    pool, pid = [], 0
    for position, scores in ((GK, gk), (DEF, de), (MID, md), (FWD, fw)):
        for score in scores:
            pid += 1
            pool.append(_p(pid, position, score))
    return pool


def test_a_pool_with_one_legal_shape_gets_that_shape():
    """With three defenders only the 3-x-x formations are legal, and with
    four midfielders and three forwards the only one left is 3-4-3."""
    pool = _squad(de=(5, 5, 5), md=(5, 5, 5, 5), fw=(5, 5, 5))

    result = _pick(pool)

    assert result.formation == "3-4-3"
    assert len(result.players) == 11


def test_the_formation_with_the_highest_total_wins():
    """Four forwards at 9 beat anything a fourth defender (2) or a fifth
    midfielder (3) would add, so the four-forward shape wins: 4-2-4 would
    need a fourth defender at 2 over a third midfielder at 3."""
    pool = _squad(de=(2, 2, 2, 2), md=(3, 3, 3, 3), fw=(9, 9, 9, 9))

    result = _pick(pool)

    assert result.formation == "3-3-4"
    assert sum(p["score"] for p in result.players) == 5 + 6 + 9 + 36


def test_the_best_keeper_is_the_one_fielded():
    pool = _squad(gk=(2, 7))

    result = _pick(pool)

    assert [p["score"] for p in result.players if p["position"] == GK] == [7]


def test_no_keeper_means_no_eleven():
    assert _pick(_squad(gk=())) is None


def test_a_pool_too_thin_to_fill_any_formation_has_no_eleven():
    assert _pick(_squad(md=(5, 5), fw=(5,))) is None


def test_the_eleven_comes_back_in_line_order():
    result = _pick(_squad())

    assert [p["position"] for p in result.players] == sorted(
        p["position"] for p in result.players
    )


def test_equal_scores_keep_the_earlier_player_and_the_earlier_formation():
    """Ties must resolve the same way on every run, or two reads of one
    squad would name two different elevens. With every score equal all
    formations add up the same: the first listed (3-4-3) is fielded, with
    the first players of each line."""
    pool = _squad(fw=(5, 5, 5, 5, 5))

    result = _pick(pool)

    assert result.formation == "3-4-3"
    by_line = {
        line: [p["id"] for p in result.players if p["position"] == line]
        for line in (GK, DEF, MID, FWD)
    }
    assert by_line == {GK: [1], DEF: [2, 3, 4], MID: [7, 8, 9, 10], FWD: [12, 13, 14]}
