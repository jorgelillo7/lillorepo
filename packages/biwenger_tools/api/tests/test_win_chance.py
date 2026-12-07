"""Tests for the chance a sealed market bid wins.

Board entries follow `league/{id}/board`'s `market` shape: `to` the winner,
`amount` the winning bid, `bids[]` the losing ones.
Spec: `openspec/specs/biwenger_tools/auto-bid/spec.md`.
"""

from packages.biwenger_tools.api.logic import win_chance as wc

ME, RAYO, KAIRAT = 1, 2, 3
PRICE = 1_000_000


def _market(player, winner, amount, date, bids=()):
    return {
        "type": "market",
        "date": date,
        "content": [
            {
                "player": player,
                "to": {"id": winner, "name": f"u{winner}"},
                "amount": amount,
                "bids": [{"user": {"id": u}, "amount": a} for u, a in bids],
            }
        ],
    }


def _sale(bids: dict[int, int]) -> tuple[wc.Sale, int]:
    return wc.Sale(player_id=9, closed=0, bids=bids), PRICE


def test_sales_keep_every_bidder_and_the_winner_oldest_first():
    entries = [
        {"type": "seasonStarted", "content": {}, "date": 50},
        _market(7, RAYO, 1_200_000, 200, bids=[(ME, 1_050_000)]),
        _market(8, KAIRAT, 900_000, 100),
        {"type": "transfer", "date": 150, "content": []},
    ]
    out = wc.sales(entries)
    assert [s.player_id for s in out] == [8, 7]
    assert out[1].bids == {RAYO: 1_200_000, ME: 1_050_000}


def test_a_rival_who_never_bids_never_beats_us():
    model = wc.fit([_sale({RAYO: 1_100_000})] * 4, {RAYO, KAIRAT})
    assert wc.p_win(model, 0.0, [KAIRAT]) == 1.0


def test_the_chance_rises_with_the_share():
    model = wc.fit([_sale({RAYO: PRICE + i * 20_000}) for i in range(10)], {RAYO})
    low, high = wc.p_win(model, 0.01, [RAYO]), wc.p_win(model, 0.30, [RAYO])
    assert low < high == 1.0


def test_a_tie_with_his_usual_bid_is_not_a_win():
    model = wc.fit([_sale({RAYO: 1_100_000})] * 20, {RAYO})
    assert wc.p_win(model, 0.10, [RAYO]) == 0.0


def test_few_bids_of_his_own_lean_on_the_league():
    # Kairat bid once at +2 %; the league usually bids +30 %.
    history = [_sale({RAYO: 1_300_000})] * 9 + [_sale({KAIRAT: 1_020_000})]
    model = wc.fit(history, {RAYO, KAIRAT})
    own_only = 1.0  # his single bid is below +10 %
    assert wc.p_win(model, 0.10, [KAIRAT]) < own_only


def test_a_rival_without_the_cash_cannot_top_the_bid():
    model = wc.fit([_sale({RAYO: 1_500_000})] * 10, {RAYO})
    assert wc.p_win(model, 0.10, [RAYO], price=PRICE) == 0.0
    capped = wc.p_win(model, 0.10, [RAYO], price=PRICE, caps={RAYO: 1_050_000})
    assert capped == 1.0


def test_share_for_finds_the_smallest_share_that_reaches_the_target():
    model = wc.fit([_sale({RAYO: PRICE + i * 10_000}) for i in range(1, 21)], {RAYO})
    share = wc.share_for(model, 0.5, [RAYO])
    assert share is not None
    assert wc.p_win(model, share, [RAYO]) >= 0.5
    assert wc.p_win(model, share - 0.005, [RAYO]) < 0.5


def test_share_for_gives_up_past_double_the_price():
    model = wc.fit([_sale({RAYO: 3 * PRICE})] * 20, {RAYO})
    assert wc.share_for(model, 0.9, [RAYO]) is None
