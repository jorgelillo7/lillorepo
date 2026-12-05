"""Tests for `rival_contenders`: who could want a listing, recorded only."""

from datetime import date

from packages.biwenger_tools.api.logic import rival_contenders as rc

ME = 7


def _squad(defenders):
    return [{"bw_id": 100 + i} for i in range(defenders)]


POSITIONS = {100 + i: 2 for i in range(10)}


def test_a_rival_with_the_cash_and_a_short_line_is_a_contender():
    found = rc.contenders(
        [{"player_id": 1, "position_id": 2, "price": 3_000_000}],
        {"8": _squad(3), "9": _squad(5), "10": _squad(2), "7": _squad(1)},
        {"8": 4_000_000, "9": 9_000_000, "10": 1_000_000, "7": 9_000_000},
        POSITIONS,
        ME,
    )
    assert found == {1: [8]}


def test_a_rival_whose_balance_is_unknown_is_left_out():
    found = rc.contenders(
        [{"player_id": 1, "position_id": 2, "price": 1}],
        {"8": _squad(0)},
        {},
        POSITIONS,
        ME,
    )
    assert found == {1: []}


def test_the_newest_snapshot_with_each_part_is_read():
    class _Fs:
        docs = {
            "2026-12-06": {"squads": {"8": []}},
            "2026-12-05": {"squads": {"9": []}, "cash": {"8": 5}},
        }

        def get_document(self, path, doc_id):
            return self.docs.get(doc_id)

    squads, cash = rc.latest(date(2026, 12, 6), fs=_Fs())
    assert squads == {"8": []}
    assert cash == {"8": 5}


def test_a_player_with_no_known_position_has_no_contenders():
    found = rc.contenders(
        [{"player_id": 1, "position_id": None, "price": 1}],
        {"8": _squad(0)},
        {"8": 9},
        POSITIONS,
        ME,
    )
    assert found == {1: []}


def test_a_manager_key_that_is_not_an_id_is_skipped_not_fatal():
    found = rc.contenders(
        [{"player_id": 1, "position_id": 2, "price": 1}],
        {"junk": _squad(0), "8": _squad(0)},
        {"8": 9, "junk": 9},
        POSITIONS,
        ME,
    )
    assert found == {1: [8]}
