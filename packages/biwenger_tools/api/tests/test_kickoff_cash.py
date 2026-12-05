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


def _run(now, cash, pending=(), offers=(), claimed=True):
    biwenger = MagicMock()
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
        patch.object(kickoff_cash, "_names", return_value={7: "Fran García"}),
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
        offers=[
            {"id": 1, "amount": 4_100_000, "requestedPlayers": [7]},
            {"id": 2, "amount": 900_000, "requestedPlayers": [8]},
        ],
    )
    assert result == {"round": 4925, "balance": -3_000_000, "warned": True}
    (text,) = sent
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
