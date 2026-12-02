"""Tests for `output_check`: a projection far from what a player has done."""

from packages.biwenger_tools.api.logic import output_check


def _row(bw_id, sf, ppg, games=10):
    return {
        "bw_id": bw_id,
        "name": f"P{bw_id}",
        "jp_player": {"predict": [{"type": 2, "rate": sf}]},
        "points_per_game": ppg,
        "games": games,
    }


def _population():
    """Projection and output agree, rank for rank."""
    return [_row(i, 100 * i, float(i)) for i in range(1, 11)]


def test_agreement_flags_nobody():
    assert output_check.flags(_population(), ids={1, 5, 10}) == []


def test_a_high_projection_with_low_output_is_flagged():
    rows = _population() + [_row(99, 1_000, 1.0)]
    (flag,) = output_check.flags(rows, ids={99})
    assert flag["bw_id"] == 99 and flag["direction"] == "over"


def test_a_low_projection_with_high_output_is_flagged():
    rows = _population() + [_row(99, 50, 10.0)]
    (flag,) = output_check.flags(rows, ids={99})
    assert flag["direction"] == "under"


def test_too_few_games_is_not_evidence():
    rows = _population() + [_row(99, 1_000, 1.0, games=output_check.MIN_GAMES - 1)]
    assert output_check.flags(rows, ids={99}) == []


def test_only_the_asked_players_are_reported():
    rows = _population() + [_row(99, 1_000, 1.0)]
    assert output_check.flags(rows, ids={1}) == []


def test_the_message_names_each_flag_and_says_it_is_a_check():
    rows = _population() + [_row(99, 1_000, 1.0)]
    text = output_check.message(output_check.flags(rows, ids={99}))
    assert "P99" in text and "comprobación" in text
    assert output_check.message([]) is None
