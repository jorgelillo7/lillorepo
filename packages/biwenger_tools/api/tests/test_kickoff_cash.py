"""Tests for `kickoff_cash`: the warning that a round would start with the
balance negative, which costs the round's points."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import kickoff_cash

KICKOFF = datetime(2026, 12, 11, 21, 0, tzinfo=MADRID_TZ)


def _round():
    return {
        "id": 4925,
        "games": [{"status": "pending", "date": int(KICKOFF.timestamp())}],
    }


def _run(now, cash, pending=(), offers=(), claimed=True, lineup=(), squad=None):
    biwenger = MagicMock()
    biwenger.get_current_lineup_player_ids.return_value = set(lineup)
    biwenger.get_manager_squad.return_value = (
        squad if squad is not None else [{"id": i} for i in range(1, 21)]
    )
    biwenger.get_account_state.return_value = {"cash": cash}
    biwenger.get_my_pending_bids.return_value = list(pending)
    biwenger.get_received_offers.return_value = list(offers)
    sent = []
    with (
        patch.object(kickoff_cash, "build_biwenger_session", return_value=biwenger),
        patch.object(kickoff_cash, "_claim", return_value=claimed),
        patch.object(kickoff_cash, "require_telegram", return_value=("t", "c")),
        patch.object(
            kickoff_cash,
            "send_telegram_message_or_raise",
            side_effect=lambda **kw: sent.append(kw["text"]),
        ),
        patch.object(
            kickoff_cash,
            "_catalogue",
            return_value={7: {"name": "Fran García", "position": 2}},
        ),
    ):
        result = kickoff_cash.run(_round(), now)
    return result, sent, biwenger


def test_it_is_due_two_days_one_day_and_three_hours_before_the_first_kick_off():
    assert kickoff_cash.due(_round(), KICKOFF - timedelta(hours=48)) == (
        4925,
        timedelta(hours=48),
    )
    assert kickoff_cash.due(_round(), KICKOFF - timedelta(hours=24)) == (
        4925,
        timedelta(hours=24),
    )
    assert kickoff_cash.due(_round(), KICKOFF - timedelta(hours=3)) == (
        4925,
        timedelta(hours=3),
    )
    assert kickoff_cash.due(_round(), KICKOFF - timedelta(hours=10)) is None


def test_the_next_tick_is_still_due_so_a_failed_lead_is_retried():
    first = KICKOFF - timedelta(hours=3)
    later = [first + timedelta(minutes=m) for m in (15, 30)]
    assert [kickoff_cash.due(_round(), t) for t in later] == [
        (4925, timedelta(hours=3)),
        None,
    ]


def test_a_tick_off_the_windows_never_logs_in():
    with patch.object(kickoff_cash, "build_biwenger_session") as session:
        assert kickoff_cash.run(_round(), KICKOFF - timedelta(hours=10)) == {}
    session.assert_not_called()


def test_a_balance_that_stays_positive_after_the_waiting_bids_says_nothing():
    result, sent, _ = _run(
        KICKOFF - timedelta(hours=48), cash=5_000_000, pending=[{"amount": 4_000_000}]
    )
    assert sent == []
    assert result == {"round": 4925, "balance": 1_000_000}


def test_a_negative_balance_warns_with_the_gap_and_the_offers_that_cover_it():
    """Waiting bids count as won: the worst case is the one that costs the
    round. The offers already in the inbox are the quickest repair."""
    result, sent, _ = _run(
        KICKOFF - timedelta(hours=24),
        cash=2_000_000,
        pending=[{"amount": 5_000_000}],
        lineup=[99],
        offers=[
            {"id": 1, "amount": 4_100_000, "requestedPlayers": [7]},
            {"id": 2, "amount": 900_000, "requestedPlayers": [8]},
        ],
    )
    assert result == {
        "round": 4925,
        "balance": -3_000_000,
        "warned": True,
        "plan": [1],
        "covered": True,
    }
    text, card = sent
    assert "Fran García" in card
    assert "negativo" in text
    assert "3.000.000 €" in text
    assert text.index("Fran García") < text.index("900")


def test_a_bid_that_closes_after_the_kick_off_does_not_count():
    """Three hours before a 21:00 kick-off, a bid closing at 07:00 tomorrow
    settles after the round has started: it cannot cost this round."""
    tomorrow_7 = int((KICKOFF + timedelta(hours=10)).timestamp())
    result, sent, _ = _run(
        KICKOFF - timedelta(hours=3),
        cash=1_000_000,
        pending=[{"amount": 5_000_000, "until": tomorrow_7}],
    )
    assert sent == []
    assert result == {"round": 4925, "balance": 1_000_000}


def test_a_second_delivery_of_the_same_tick_stays_quiet():
    result, sent, biwenger = _run(KICKOFF - timedelta(hours=3), cash=-1, claimed=False)
    assert result == {"already": True}
    assert sent == []
    biwenger.get_account_state.assert_not_called()


def test_a_failed_read_releases_the_lead_so_the_next_tick_retries():
    biwenger = MagicMock()
    biwenger.get_account_state.side_effect = RuntimeError("biwenger down")
    released = []
    with (
        patch.object(kickoff_cash, "build_biwenger_session", return_value=biwenger),
        patch.object(kickoff_cash, "_claim", return_value=True),
        patch.object(kickoff_cash, "_release", released.append),
    ):
        try:
            kickoff_cash.run(_round(), KICKOFF - timedelta(hours=3))
        except RuntimeError:
            pass
        else:
            raise AssertionError("the failure must reach tick_checks' log")
    assert released == ["4925-3h"]


# --- the plan that covers the gap -------------------------------------------


def _offer(oid, pid, amount):
    return {"id": oid, "amount": amount, "requestedPlayers": [pid]}


def _plan(offers, gap, lineup=(), keepers=(), squad=20, min_squad=16):
    return kickoff_cash.cover_plan(
        offers,
        gap,
        lineup_ids=set(lineup),
        keeper_ids=set(keepers),
        squad_size=squad,
        min_squad=min_squad,
    )


def test_the_plan_covers_the_gap_with_as_few_sales_as_it_can():
    picks, covered = _plan(
        [_offer(1, 8, 1_000_000), _offer(2, 9, 3_500_000), _offer(3, 10, 2_000_000)],
        3_000_000,
    )
    assert [p["id"] for p in picks] == [2]
    assert covered


def test_the_plan_never_sells_the_saved_lineup_or_a_keeper():
    """Selling a starter to save the round's points costs the round's points."""
    picks, covered = _plan(
        [_offer(1, 7, 9_000_000), _offer(2, 13, 9_000_000), _offer(3, 9, 1_000_000)],
        3_000_000,
        lineup=[7],
        keepers=[13],
    )
    assert [p["id"] for p in picks] == [3]
    assert not covered


def test_the_plan_keeps_the_minimum_squad_and_one_offer_per_player():
    picks, _ = _plan(
        [_offer(1, 8, 1_000_000), _offer(2, 8, 2_000_000), _offer(3, 9, 1_500_000)],
        10_000_000,
        squad=17,
    )
    assert [p["id"] for p in picks] == [2]


def test_a_loan_is_never_a_sale_in_the_plan():
    picks, covered = _plan([{**_offer(1, 5, 9_000_000), "type": "loan"}], gap=1)
    assert (picks, covered) == ([], False)


def test_an_offer_for_several_players_is_left_to_the_owner():
    picks, _ = _plan([{"id": 1, "amount": 9, "requestedPlayers": [8, 9]}], 5)
    assert picks == []


def test_the_warning_brings_a_card_with_buttons_for_each_sale_in_the_plan():
    cards = []
    with patch.object(
        kickoff_cash,
        "send_telegram_message_or_raise",
        side_effect=lambda **kw: cards.append(kw),
    ):
        biwenger = MagicMock()
        biwenger.get_account_state.return_value = {"cash": 0}
        biwenger.get_my_pending_bids.return_value = [{"amount": 2_000_000}]
        biwenger.get_received_offers.return_value = [
            _offer(41, 7, 2_500_000),
            _offer(42, 8, 1_000_000),
        ]
        biwenger.get_current_lineup_player_ids.return_value = {8}
        biwenger.get_manager_squad.return_value = [{"id": i} for i in range(20)]
        with (
            patch.object(kickoff_cash, "build_biwenger_session", return_value=biwenger),
            patch.object(kickoff_cash, "_claim", return_value=True),
            patch.object(kickoff_cash, "require_telegram", return_value=("t", "c")),
            patch.object(
                kickoff_cash,
                "_catalogue",
                return_value={7: {"name": "Fran García", "position": 2}},
            ),
        ):
            result = kickoff_cash.run(_round(), KICKOFF - timedelta(hours=24))

    warning, card = cards
    assert "Para cubrirlo" in warning["text"]
    assert "Fran García" in card["text"]
    buttons = card["reply_markup"]["inline_keyboard"][0]
    assert buttons[0]["callback_data"] == "o:a:41"
    assert result["plan"] == [41]
    assert result["covered"] is True


def _plan_on(catalogue, lineup_ids, offers=None):
    biwenger = MagicMock()
    biwenger.get_manager_squad.return_value = [{"id": i} for i in range(20)]
    biwenger.get_current_lineup_player_ids.return_value = set(lineup_ids)
    return kickoff_cash._plan(
        biwenger, offers or [_offer(1, 8, 5_000_000)], 1_000_000, catalogue
    )


def test_without_the_catalogue_there_is_no_plan_since_keepers_are_unknown():
    assert _plan_on({}, {1, 2, 3}) == ([], False)


def test_an_empty_saved_lineup_gives_no_plan_rather_than_selling_anyone():
    assert _plan_on({8: {"position": 2}}, set()) == ([], False)


def test_a_malformed_offer_is_ignored_by_the_plan():
    picks, covered = _plan_on(
        {8: {"position": 2}},
        {1},
        offers=[{"amount": "x", "requestedPlayers": [8]}, _offer(2, 9, 2_000_000)],
    )
    assert [p["id"] for p in picks] == [2]
    assert covered


def test_an_offer_of_nothing_is_never_a_sale_in_the_plan():
    picks, covered = _plan([_offer(1, 8, 0), _offer(2, 9, 1_000_000)], 5_000_000)
    assert [p["id"] for p in picks] == [2]
    assert not covered
