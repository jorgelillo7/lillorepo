"""Tests for rebuilding every manager's cash from the league board.

Entry shapes are the ones `league/{id}/board` really returns — each type's
`content` copied from a live read, trimmed to the keys the rebuild reads.
Spec: `openspec/specs/biwenger_tools/league-cash/spec.md`.
"""

import pytest

from packages.biwenger_tools.api.logic import league_cash

START = 50_000_000
SEASON_START = 1_784_015_094
ME, RIVAL, OTHER = 1, 2, 3


def _user(uid):
    return {"id": uid, "name": f"user{uid}", "icon": ""}


def _entry(type_, content, date):
    return {"type": type_, "content": content, "date": date}


def _season_started(date=SEASON_START):
    return _entry("seasonStarted", {"season": {"id": "2027"}}, date)


def _round(round_id, payouts, date):
    results = [{"user": _user(uid), "bonus": bonus} for uid, bonus in payouts]
    return _entry(
        "roundFinished", {"round": {"id": round_id}, "results": results}, date
    )


def _rebuild(*entries):
    """Newest first, the order the board pages in."""
    ordered = sorted(entries, key=lambda e: e["date"], reverse=True)
    return league_cash.rebuild(ordered, START)


# --- Requirement: cash is the starting balance plus every movement ---------


def test_every_movement_kind_moves_the_right_side():
    t = SEASON_START
    book = _rebuild(
        _season_started(),
        _entry(
            "adminTransfer",
            [{"player": 10, "to": _user(ME), "amount": 3_000_000, "admin": _user(ME)}],
            t + 1,
        ),
        _entry("market", [{"player": 11, "to": _user(ME), "amount": 1_000_000}], t + 2),
        _entry(
            "transfer", [{"player": 12, "from": _user(ME), "amount": 400_000}], t + 3
        ),
        _entry(
            "transfer",
            [
                {
                    "player": 13,
                    "from": _user(RIVAL),
                    "to": _user(ME),
                    "amount": 5_000_000,
                    "type": "clause",
                }
            ],
            t + 4,
        ),
        _entry(
            "clauseIncrement",
            [{"user": _user(ME), "player": 13, "amount": 700_000, "releaseClause": 1}],
            t + 5,
        ),
        _entry("bonus", [{"user": _user(ME), "amount": 2_000_000}], t + 6),
        _round(4901, [(ME, 3_125_000), (RIVAL, 1_000_000)], t + 7),
    )
    assert (
        book.cash[ME]
        == (START - 3_000_000 - 1_000_000 + 400_000 - 5_000_000 - 700_000)
        + 2_000_000
        + 3_125_000
    )
    assert book.cash[RIVAL] == START + 5_000_000 + 1_000_000


def test_a_manager_with_no_entries_keeps_the_starting_balance():
    book = _rebuild(_season_started())
    assert book.cash_of(OTHER) == START


# --- Requirement: a clause refund adds cash --------------------------------


def test_a_negative_clause_increment_is_a_refund():
    t = SEASON_START
    book = _rebuild(
        _season_started(),
        _entry("clauseIncrement", [{"user": _user(ME), "amount": 2_000_000}], t + 1),
        _entry("clauseIncrement", [{"user": _user(ME), "amount": -1_500_000}], t + 2),
    )
    assert book.cash[ME] == START - 500_000


# --- Requirement: a loan moves its fee, and its return the refund -----------


def _loan(fee, date, kind="loan", refund=None):
    """A loan of player 10 from ME to RIVAL, or his return."""
    sides = {"from": _user(ME), "to": _user(RIVAL), "amount": fee}
    if kind == "loanReturn":
        sides = {"from": _user(RIVAL), "to": _user(ME)}
    move = {"player": 10, **sides, "rounds": 1}
    return _entry(kind, [move if refund is None else {**move, "refund": refund}], date)


def test_a_loan_pays_its_fee_to_the_lender():
    book = _rebuild(_season_started(), _loan(300_000, SEASON_START + 1))
    assert book.cash == {ME: START + 300_000, RIVAL: START - 300_000}
    assert book.unknown_types == frozenset()


def test_a_returned_loan_gives_the_refund_back():
    t = SEASON_START
    book = _rebuild(
        _season_started(),
        _loan(1, t + 1, refund=1),
        _loan(None, t + 2, kind="loanReturn", refund=1),
    )
    assert book.cash == {ME: START, RIVAL: START}
    assert book.unknown_types == frozenset()


def test_a_return_without_a_refund_moves_nothing():
    t = SEASON_START
    book = _rebuild(
        _season_started(), _loan(300_000, t + 1), _loan(None, t + 2, kind="loanReturn")
    )
    assert book.cash[ME] == START + 300_000
    assert book.unknown_types == frozenset()


def test_a_refund_that_may_be_a_flag_is_reported():
    t = SEASON_START
    book = _rebuild(
        _season_started(),
        _loan(300_000, t + 1, refund=1),
        _loan(None, t + 2, kind="loanReturn", refund=1),
    )
    assert book.unknown_types == frozenset({"loanReturn:refund"})


# --- Requirement: a score correction restates the round --------------------


def test_a_republished_round_counts_once_and_the_latest_wins():
    t = SEASON_START
    book = _rebuild(
        _season_started(),
        _round(4901, [(ME, 5_325_000)], t + 10),
        _round(4901, [(ME, 5_400_000)], t + 20),
    )
    assert book.cash[ME] == START + 5_400_000


# --- Requirement: only the current season counts ---------------------------


def test_entries_before_the_season_start_are_ignored():
    book = _rebuild(
        _entry("market", [{"to": _user(ME), "amount": 9_000_000}], SEASON_START - 5),
        _season_started(SEASON_START - 100_000),
        _season_started(),
    )
    assert book.cash_of(ME) == START


def test_a_read_that_never_reaches_the_season_start_raises():
    entries = [_entry("market", [{"to": _user(ME), "amount": 1}], SEASON_START)]
    with pytest.raises(ValueError, match="seasonStarted"):
        league_cash.rebuild(entries, START)


# --- Requirement: the archive fills what the live board lost ---------------


def _sale(amount, date):
    return _entry("transfer", [{"from": _user(ME), "amount": amount}], date)


def test_the_archive_fills_what_the_live_board_lost():
    """Live read still reaches the season start but lost September's sale."""
    september = _sale(7_000_000, SEASON_START + 10)
    december = _sale(1_000_000, SEASON_START + 9_000)
    live = [december, _season_started()]
    archived = [september, _season_started()]

    entries, lost = league_cash.with_archive(live, archived)

    assert lost == 1
    assert league_cash.rebuild(entries, START).cash_of(ME) == START + 8_000_000
    assert _rebuild(september, december, _season_started()).cash_of(ME) == (
        START + 8_000_000
    )


def test_an_archived_entry_biwenger_later_folded_is_not_counted_twice():
    """Two clausulazos read at 20:24 came back at 20:25 in one entry with a
    third: the archived copy is the same money, not a lost movement."""

    def clause(player, amount):
        return {
            "player": player,
            "from": _user(RIVAL),
            "to": _user(ME),
            "amount": amount,
            "type": "clause",
        }

    early = _entry(
        "transfer", [clause(1, 26_000_000), clause(2, 10_000_000)], SEASON_START + 100
    )
    folded = _entry(
        "transfer",
        [clause(1, 26_000_000), clause(2, 10_000_000), clause(3, 15_000_000)],
        SEASON_START + 197,
    )

    entries, lost = league_cash.with_archive(
        [folded, _season_started()], [early, _season_started()]
    )

    assert lost == 0
    assert league_cash.rebuild(entries, START).cash_of(ME) == START - 51_000_000


def test_the_archive_fills_a_lost_season_start():
    """The live read no longer reaches `seasonStarted`; the archive holds it."""
    september = _sale(7_000_000, SEASON_START + 10)
    entries, lost = league_cash.with_archive([], [september, _season_started()])
    assert lost == 2
    assert league_cash.rebuild(entries, START).cash_of(ME) == START + 7_000_000


def test_an_archived_older_season_is_not_counted_as_lost():
    """Last season's entries in the archive are ignored by the rebuild, so they
    are not what the live board lost."""
    last_season = _sale(3_000_000, SEASON_START - 50)
    live = [_season_started()]
    entries, lost = league_cash.with_archive(live, [last_season, _season_started()])
    assert lost == 0
    assert league_cash.rebuild(entries, START).cash_of(ME) == START


def test_archived_entries_the_board_lost_are_reported():
    notes = league_cash.notes(frozenset(), rebuilt_mine=1, real_mine=1, lost=3)
    warning = next(n for n in notes if "archivo" in n)
    assert warning.startswith("⚠️") and "3 movimientos" in warning


def test_nothing_lost_says_nothing_about_the_archive():
    notes = league_cash.notes(frozenset(), rebuilt_mine=1, real_mine=1, lost=0)
    assert not any("archivo" in n for n in notes)


def test_an_unreadable_archive_is_said_not_hidden():
    notes = league_cash.notes(frozenset(), rebuilt_mine=1, real_mine=1, lost=None)
    warning = next(n for n in notes if "archivo" in n)
    assert warning.startswith("⚠️") and "No se pudo leer" in warning


def test_the_union_still_needs_a_season_start():
    entries, _ = league_cash.with_archive([_sale(1, SEASON_START)], [])
    with pytest.raises(ValueError, match="seasonStarted"):
        league_cash.rebuild(entries, START)


# --- Requirement: the maximum bid ------------------------------------------


def test_max_bid_is_cash_plus_a_quarter_of_the_squad():
    assert league_cash.max_bid(89_890, 67_210_000) == 16_892_390


def test_squad_value_sums_catalogue_prices():
    players = {10: {"price": 1_000_000}, 11: {"price": 2_500_000}}
    squad = [{"id": 10}, {"id": 11}, {"id": 99}]
    assert league_cash.squad_value(squad, players) == 3_500_000


# --- Requirement: the figures check themselves -----------------------------


def test_notes_confirm_a_matching_self_check():
    notes = league_cash.notes(
        frozenset(), rebuilt_mine=16_376_085, real_mine=16_376_085
    )
    assert any("cuadra" in n for n in notes)
    assert not any("⚠️" in n for n in notes)


def test_notes_give_both_figures_when_the_self_check_fails():
    notes = league_cash.notes(
        frozenset(), rebuilt_mine=21_701_085, real_mine=16_376_085
    )
    warning = next(n for n in notes if "⚠️" in n)
    assert "21.701.085" in warning and "16.376.085" in warning


def test_an_untyped_entry_with_an_amount_is_reported_not_a_crash():
    """An entry with no `type` used to put None among the unknown types, and
    the note that joins them raised TypeError instead of rendering."""
    book = _rebuild(
        _season_started(),
        {"content": [{"to": _user(ME), "amount": 1}], "date": SEASON_START + 1},
    )
    notes = league_cash.notes(book.unknown_types, rebuilt_mine=1, real_mine=1)
    assert any("None" in n and "⚠️" in n for n in notes)


def test_an_unknown_type_with_an_amount_is_reported():
    book = _rebuild(
        _season_started(),
        _entry(
            "exchange",
            [{"from": _user(ME), "to": _user(RIVAL), "amount": 1}],
            SEASON_START + 1,
        ),
    )
    assert book.unknown_types == frozenset({"exchange"})
    notes = league_cash.notes(book.unknown_types, rebuilt_mine=1, real_mine=1)
    assert any("exchange" in n and "⚠️" in n for n in notes)


def test_an_unknown_type_without_an_amount_is_ignored():
    book = _rebuild(
        _season_started(),
        _entry("playerMovements", [{"type": "leave", "player": 1}], SEASON_START + 1),
        _entry("sticker", {"sticker": {"id": 1}}, SEASON_START + 2),
    )
    assert book.unknown_types == frozenset()


def test_a_moneyless_type_that_starts_carrying_an_amount_is_reported():
    """No `bettingPool` has ever carried money; the first prize must not be
    waved through because the type was on the known-harmless list."""
    book = _rebuild(
        _season_started(),
        _entry("bettingPool", {"winner": _user(ME), "amount": 1}, SEASON_START + 1),
    )
    assert book.unknown_types == frozenset({"bettingPool"})


def test_a_transfer_of_an_unseen_kind_is_reported():
    """Only plain and `clause` transfers have been seen. An exchange would most
    likely arrive as a transfer with a new `type`, and must be named."""
    move = {"from": _user(ME), "to": _user(RIVAL), "amount": 1, "type": "exchange"}
    book = _rebuild(_season_started(), _entry("transfer", [move], SEASON_START + 1))
    assert book.unknown_types == frozenset({"transfer:exchange"})


def test_an_immediate_sale_pays_the_seller_and_is_not_reported():
    """Selling straight to the market for cash on the spot: a transfer with
    no buyer and the kind `immediateSale`, first seen on 28/10."""
    move = {"from": _user(RIVAL), "amount": 660_000, "type": "immediateSale"}
    book = _rebuild(_season_started(), _entry("transfer", [move], SEASON_START + 1))
    assert book.unknown_types == frozenset()
    assert book.cash_of(RIVAL) == book.starting_balance + 660_000


# --- Requirement: `/saldos` ranks richest first ----------------------------


def test_rows_are_ranked_by_max_bid():
    rows = league_cash.ranked(
        [
            {"name": "a", "cash": 30, "max_bid": 40},
            {"name": "b", "cash": 1, "max_bid": 90},
            {"name": "c", "cash": 50, "max_bid": 60},
        ]
    )
    assert [r["name"] for r in rows] == ["b", "c", "a"]


# --- Requirement: who can pay a clause of mine -----------------------------

RIVALS = [
    {"name": "Luceneta", "cash": 35_954_400, "max_bid": 52_386_900, "pacted": False},
    {"name": "Kairat", "cash": 3_833_440, "max_bid": 20_725_940, "pacted": True},
    {"name": "Reich", "cash": 89_890, "max_bid": 16_892_390, "pacted": False},
]
NOW = 1_790_000_000
DAY = 86_400


def test_reach_splits_rivals_by_cash_and_by_max_bid():
    got = league_cash.reach(12_500_025, RIVALS)
    assert [r["name"] for r in got.by_cash] == ["Luceneta"]
    assert [r["name"] for r in got.by_max_bid] == ["Kairat", "Reich"]


def test_money_in_clauses_is_summed_and_three_quarters_come_back():
    """Lowering a raised clause refunds 75 % of what went in, on the spot."""
    squad = [
        {"id": 1, "owner": {"invested": 7_000_000}},
        {"id": 2, "owner": {"invested": 3_000_000}},
        {"id": 3, "owner": {}},
        {"id": 4},
    ]
    assert league_cash.in_clauses(squad) == 10_000_000
    assert league_cash.recoverable(10_000_000) == 7_500_000


def test_reach_counts_what_a_rival_can_take_back_out_of_his_clauses():
    """Lucena with 5M in cash and 7M sunk in Raphinha's clause can lower it,
    get 5.25M back, and pay a 10M clause without going negative."""
    rival = {
        "name": "Lucena",
        "cash": 5_000_000,
        "max_bid": 30_000_000,
        "recoverable": 5_250_000,
    }
    got = league_cash.reach(10_000_000, [rival])
    assert [r["name"] for r in got.by_cash] == ["Lucena"]


def test_reach_is_nobody_above_every_max_bid():
    got = league_cash.reach(60_000_000, RIVALS)
    assert not got.by_cash and not got.by_max_bid and not got.anyone


def _mine(name, score, clause, locked_until=None, price=0, bw_id=1):
    return {
        "bw_id": bw_id,
        "name": name,
        "price": price,
        "position_id": 3,
        "custom_prediction": score,
        "clause_value": clause,
        "clause_locked_until": locked_until,
    }


def test_exposed_takes_the_best_projections_first():
    rows = [
        _mine("c", 300, 1),
        _mine("a", 700, 1),
        _mine("none", None, 1),
        _mine("b", 500, 1),
        _mine("d", 100, 1),
    ]
    assert [r["name"] for r in league_cash.exposed(rows, 3)] == ["a", "b", "c"]


def test_exposure_rows_count_who_reaches_each_top_player():
    rows = [
        _mine("Gueye", 600, 12_500_025, price=8_050_000),
        _mine("Parrott", 400, 60_000_000),
    ]
    got = league_cash.exposure_rows(rows, RIVALS)
    assert got[0] == {
        "name": "Gueye",
        "projection": 600,
        "value": 8_050_000,
        "clause": 12_500_025,
        "by_cash": 1,
        "by_max_bid": 2,
        "locked_until": None,
    }
    assert got[1]["by_cash"] == 0 and got[1]["by_max_bid"] == 0


# --- Requirement: `/movimientos` lists the last 24 hours of the board -------

_NOW = 1_800_000_000
_PLAYERS = {10: {"name": "Iñigo Vicente"}, 11: {"name": "Hugo Duro"}}


def _who(uid, name):
    return {"id": uid, "name": name}


def _board():
    lucena, rayo, ud = _who(1, "La Luceneta"), _who(2, "Rayo"), _who(3, "UD Paja")
    return [
        {
            "type": "transfer",
            "date": _NOW - 60,
            "content": [
                {
                    "player": 10,
                    "from": lucena,
                    "to": rayo,
                    "amount": 11_620_000,
                    "type": "clause",
                }
            ],
        },
        {
            "type": "clauseIncrement",
            "date": _NOW - 120,
            "content": [
                {
                    "user": lucena,
                    "player": 10,
                    "amount": 3_000_000,
                    "releaseClause": 11_850_000,
                }
            ],
        },
        {
            "type": "roundFinished",
            "date": _NOW - 180,
            "content": {
                "round": {"id": 1},
                "results": [{"user": rayo, "bonus": 5_000_000}],
            },
        },
        {"type": "text", "date": _NOW - 200, "content": "hola"},
        {
            "type": "transfer",
            "date": _NOW - 240,
            "content": [
                {"player": 11, "from": ud, "amount": 660_000, "type": "immediateSale"}
            ],
        },
        {
            "type": "market",
            "date": _NOW - 300,
            "content": [{"player": 11, "to": rayo, "amount": 700_000}],
        },
        {
            "type": "transfer",
            "date": _NOW - 2 * 86_400,
            "content": [{"player": 11, "from": ud, "amount": 1}],
        },
    ]


def test_movements_list_trades_clauses_and_raises_newest_first():
    items = league_cash.movements(_board(), _NOW, _PLAYERS)
    lines = [m["line"] for m in items]
    assert len(lines) == 4
    assert "Rayo clausula a Iñigo Vicente de La Luceneta" in lines[0]
    assert "11.620.000" in lines[0]
    assert "La Luceneta blinda a Iñigo Vicente" in lines[1]
    assert "venta inmediata" in lines[2] and "660.000" in lines[2]
    assert "Rayo ficha a Hugo Duro del mercado" in lines[3]


def test_movements_leave_out_payouts_and_posts():
    text = "\n".join(m["line"] for m in league_cash.movements(_board(), _NOW, _PLAYERS))
    assert "5.000.000" not in text and "hola" not in text


def test_movements_older_than_a_day_are_not_listed():
    items = league_cash.movements(_board(), _NOW, _PLAYERS)
    assert all(m["date"] >= _NOW - league_cash.MOVEMENTS_WINDOW_S for m in items)


def test_movements_list_a_loan_and_its_return():
    lucena, rayo = _who(1, "La Luceneta"), _who(2, "Rayo")
    board = [
        {
            "type": "loanReturn",
            "date": _NOW - 60,
            "content": [{"player": 10, "from": rayo, "to": lucena, "refund": 1}],
        },
        {
            "type": "loan",
            "date": _NOW - 120,
            "content": [{"player": 10, "from": lucena, "to": rayo, "amount": 300_000}],
        },
    ]
    back, out = [m["line"] for m in league_cash.movements(board, _NOW, _PLAYERS)]
    assert "Iñigo Vicente vuelve de su cesión en Rayo a La Luceneta" in back
    assert "La Luceneta cede a Iñigo Vicente a Rayo" in out and "300.000" in out


def test_movements_say_so_when_nothing_moved():
    assert "Sin movimientos" in league_cash.render_movements([])


# --- the round prize still to be paid --------------------------------------


def _round_league(points: dict, bonus_point: int = 75_000) -> dict:
    return {
        "league": {
            "settings": {"bonusPoint": bonus_point},
            "standings": [
                {"id": uid, "lineup": {"points": pts}} for uid, pts in points.items()
            ],
        }
    }


def test_the_round_prize_is_the_mirror_positions_points():
    """Round 11: last on 63 points, paid 7.725 M — the winner's 103 × 75 k.
    Fifth on 89 was paid the third's 99. A manager who fielded nothing is not
    in the ranking."""
    data = _round_league({1: 103, 2: 99, 3: 99, 4: 94, 5: 89, 6: 81, 7: 63, 8: None})

    assert league_cash.round_prize(data, 7) == 7_725_000
    assert league_cash.round_prize(data, 5) == 7_425_000


def test_a_tie_takes_the_lower_of_the_mirror_points():
    """Round 12: we and Kairat both on 43 — fifth or sixth, so the prize is
    the third's or the second's points; count the smaller."""
    data = _round_league({1: 91, 2: 90, 3: 87, 4: 52, 5: 43, 6: 43, 7: 42})

    assert league_cash.round_prize(data, 6) == 87 * 75_000


def test_a_round_is_paid_once_its_round_finished_entry_is_on_the_board():
    entries = [
        {"type": "market", "content": []},
        {"type": "roundFinished", "content": {"round": {"id": 4909}}},
    ]

    assert league_cash.round_paid(entries, 4909) is True
    assert league_cash.round_paid(entries, 4910) is False


def test_a_live_entry_repeated_across_pages_is_booked_once():
    """Offset paging while a new entry lands returns the boundary entry twice."""
    sale = _sale(2_000_000, SEASON_START + 50)
    entries, lost = league_cash.with_archive([sale, dict(sale), _season_started()], [])
    assert lost == 0
    assert league_cash.rebuild(entries, START).cash_of(ME) == START + 2_000_000


def test_two_archived_copies_of_a_folded_entry_count_once():
    """The mid-burst copy and its folded copy are both gone from the live board:
    only the folded one is money."""
    early = _sale(1_000_000, SEASON_START + 100)
    folded = _entry(
        "transfer",
        [
            {"from": _user(ME), "amount": 1_000_000},
            {"from": _user(ME), "amount": 3_000_000},
        ],
        SEASON_START + 160,
    )
    entries, lost = league_cash.with_archive(
        [_season_started()], [early, folded, _season_started()]
    )
    assert lost == 1
    assert league_cash.rebuild(entries, START).cash_of(ME) == START + 4_000_000


def test_a_round_without_an_id_is_named_not_fatal():
    broken = _entry("roundFinished", {"results": []}, SEASON_START + 5)
    book = _rebuild(_season_started(), broken)
    assert "roundFinished sin jornada" in book.unknown_types


def test_public_notes_never_address_the_owner_or_show_his_balance():
    lines = league_cash.notes(
        frozenset(), rebuilt_mine=10_000_000, real_mine=12_000_000, public=True
    )
    text = " ".join(lines)
    assert "Tu saldo" not in text and "tus cláusulas" not in text
    assert "12.000.000" not in text and "10.000.000" not in text
    assert lines[0].startswith("⚠️")


def test_two_identical_live_moves_minutes_apart_are_both_booked():
    """Player sold back and forth for the same amount: the live board is the
    truth and both entries are money, not a fold."""
    first = _sale(100, SEASON_START + 1_000)
    second = _sale(100, SEASON_START + 1_300)
    entries, lost = league_cash.with_archive([first, second, _season_started()], [])
    assert lost == 0
    assert league_cash.rebuild(entries, START).cash_of(ME) == START + 200
