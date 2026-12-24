"""Tests for the kick-off tick's other checks: the clause proposal before the
freeze, the evening bid review, and how one failing spares the rest."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import (
    bid_recheck,
    clause_offence,
    tick_checks,
)

KICKOFF = datetime(2026, 12, 9, 21, 0, tzinfo=MADRID_TZ)
FREEZE = KICKOFF - timedelta(hours=24)


def _round():
    return {
        "id": 5000,
        "games": [{"status": "pending", "date": int(KICKOFF.timestamp())}],
    }


# --- the clause proposal ------------------------------------------------------


def test_the_proposal_is_due_ninety_minutes_before_the_freeze():
    assert clause_offence.due(_round(), FREEZE - timedelta(minutes=90)) == 5000
    assert clause_offence.due(_round(), FREEZE - timedelta(minutes=75)) == 5000
    assert clause_offence.due(_round(), FREEZE - timedelta(minutes=60)) is None
    assert clause_offence.due(_round(), FREEZE - timedelta(minutes=105)) is None


def test_a_tick_off_the_window_never_logs_in():
    with patch.object(clause_offence, "build_context") as context:
        assert clause_offence.run(_round(), FREEZE - timedelta(hours=5)) == {}
    context.assert_not_called()


def test_proposals_can_be_switched_off():
    with (
        patch.object(clause_offence.config, "CLAUSE_PROPOSALS", "off"),
        patch.object(clause_offence, "build_context") as context,
    ):
        assert clause_offence.run(_round(), FREEZE - timedelta(minutes=90)) == {}
    context.assert_not_called()


def _proposal_env(ranked, claimed=True):
    ctx = MagicMock()
    ctx.biwenger.user_id = 1
    ctx.biwenger.get_manager_squad.return_value = [{"id": 1}]
    ctx.biwenger.get_account_state.return_value = {"cash": 9_000_000}
    sent = []
    patches = [
        patch.object(clause_offence, "claim", return_value=claimed),
        patch.object(clause_offence, "build_context", return_value=ctx),
        patch.object(clause_offence, "build_squad_rows", return_value=[]),
        patch.object(clause_offence, "gather_rivals", return_value=[]),
        patch.object(clause_offence, "filter_affordable", return_value=[]),
        patch.object(clause_offence.pact_store, "load", return_value=set()),
        patch.object(clause_offence.clause_rails, "passing", return_value=ranked),
        patch.object(clause_offence.emergency, "_standings", return_value=[]),
        patch.object(clause_offence.firestore, "set_document"),
        patch.object(clause_offence, "require_telegram", return_value=("t", "c")),
        patch.object(
            clause_offence,
            "send_telegram_message_or_raise",
            side_effect=lambda **k: sent.append(k),
        ),
    ]
    return ctx, sent, patches


def _best():
    return {
        "bw_id": 77,
        "name": "Objetivo",
        "owner": "Rival",
        "owner_user_id": 5,
        "clause_value": 4_400_000,
        "clause_ratio": 1.1,
        "clause_gain": 300,
        "clause_gain_per_m": 68.2,
        "jp_player": {"predict": [{"type": 2, "rate": 600}]},
    }


def _run(patches):
    from contextlib import ExitStack

    with ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        return clause_offence.run(_round(), FREEZE - timedelta(minutes=90))


def test_the_due_tick_proposes_the_best_clause_with_the_confirm_button():
    _, sent, patches = _proposal_env([_best()])
    result = _run(patches)
    assert result["proposal"]["player_id"] == 77
    (msg,) = sent
    assert "Objetivo" in msg["text"] and "1.10×" in msg["text"]
    buttons = msg["reply_markup"]["inline_keyboard"][0]
    assert buttons[0]["callback_data"].startswith("e:c:77:5:4400000:")


def test_nothing_worth_it_sends_nothing():
    _, sent, patches = _proposal_env([])
    result = _run(patches)
    assert result["proposal"] is None
    assert sent == []


def test_a_second_delivery_of_the_due_tick_proposes_nothing():
    ctx, sent, patches = _proposal_env([_best()], claimed=False)
    result = _run(patches)
    assert result == {"round_id": 5000, "already": True}
    assert sent == []


def test_a_failed_proposal_releases_the_round_for_the_next_tick():
    released = []
    with (
        patch.object(clause_offence, "claim", return_value=True),
        patch.object(clause_offence, "build_context", side_effect=RuntimeError("down")),
        patch.object(clause_offence, "_release", released.append),
        pytest.raises(RuntimeError),
    ):
        clause_offence.run(_round(), FREEZE - timedelta(minutes=90))
    assert released == [f"{clause_offence.config.CURRENT_SEASON}-5000"]


def test_the_proposal_never_pays_anything():
    ctx, _, patches = _proposal_env([_best()])
    _run(patches)
    ctx.biwenger.place_clausulazo.assert_not_called()


# --- the evening bid review --------------------------------------------------


def _jp(status="ok", called=True):
    return {
        "status": status,
        "nextMatch": {"status": "pending", "playerInLineup": called},
        "predict": [{"type": 2, "rate": 400}],
    }


def test_the_review_is_due_only_at_the_evening_s_last_tick():
    day = datetime(2026, 12, 2, tzinfo=MADRID_TZ)
    assert bid_recheck.due(day.replace(hour=23, minute=30))
    assert not bid_recheck.due(day.replace(hour=23, minute=15))
    assert not bid_recheck.due(day.replace(hour=10, minute=0))


def test_a_bid_on_a_player_ruled_out_or_dropped_is_named():
    assert bid_recheck.hit_by_news({"jp_player": _jp(status="injured")})
    assert bid_recheck.hit_by_news({"jp_player": _jp(called=False)})
    assert bid_recheck.hit_by_news({"jp_player": _jp()}) is None


def test_the_review_reads_each_waiting_bid():
    players = {
        1: {"id": 1, "name": "Lesionado", "position": 3, "price": 1},
        2: {"id": 2, "name": "Bien", "position": 3, "price": 1},
    }
    pending = [
        {"amount": 1_000_000, "requestedPlayers": [1]},
        {"amount": 2_000_000, "requestedPlayers": [2]},
    ]
    with patch.object(
        bid_recheck,
        "build_row",
        side_effect=lambda p, idx: {
            "name": p["name"],
            "jp_player": _jp(status="injured" if p["id"] == 1 else "ok"),
        },
    ):
        hits = bid_recheck.review(pending, players, {})
    assert [h["player_id"] for h in hits] == [1]


def test_the_review_says_nothing_when_nothing_changed():
    assert bid_recheck.message([]) is None
    hit = {"name": "Lesionado", "amount": 1_000_000, "why": "no puede jugar"}
    text = bid_recheck.message([hit])
    assert "Retiraría Lesionado" in text and "sin comprometer" not in text


def test_the_review_never_acts_on_biwenger():
    ctx = MagicMock()
    ctx.biwenger.get_my_pending_bids.return_value = []
    ctx.biwenger.get_account_state.return_value = {"cash": 0}
    with (
        patch.object(bid_recheck, "_claim", return_value=True),
        patch.object(bid_recheck, "build_context", return_value=ctx),
        patch.object(bid_recheck, "require_telegram", return_value=None),
    ):
        bid_recheck.run({}, datetime(2026, 12, 2, 23, 30, tzinfo=MADRID_TZ))
    ctx.biwenger.place_market_bid.assert_not_called()
    ctx.biwenger.raise_market_bid.assert_not_called()


def test_the_review_can_be_switched_off():
    with (
        patch.object(bid_recheck.config, "BID_RECHECK", "off"),
        patch.object(bid_recheck, "build_context") as context,
    ):
        assert (
            bid_recheck.run({}, datetime(2026, 12, 2, 23, 30, tzinfo=MADRID_TZ)) == {}
        )
    context.assert_not_called()


# --- the checks together ------------------------------------------------------


def test_one_failing_check_never_costs_the_others():
    with (
        patch.object(
            tick_checks.digest_runs, "check_overdue", side_effect=RuntimeError("x")
        ),
        patch.object(tick_checks.clause_offence, "run", return_value={"round_id": 1}),
        patch.object(tick_checks.bid_recheck, "run", return_value={}),
    ):
        out = tick_checks.run({}, datetime(2026, 12, 2, 12, 0, tzinfo=MADRID_TZ))
    assert "error" in out["digest_overdue"]
    assert out["clause_proposal"] == {"round_id": 1}
    assert "bid_recheck" not in out


def test_a_failed_review_releases_the_evening_for_the_next_tick():
    """23:30 fails on a read: the claim is let go, so 23:45 tries again."""
    ctx = MagicMock()
    ctx.biwenger.get_my_pending_bids.side_effect = RuntimeError("biwenger down")
    with (
        patch.object(bid_recheck, "_claim", return_value=True),
        patch.object(bid_recheck, "build_context", return_value=ctx),
        patch.object(bid_recheck.firestore, "set_document") as release,
        pytest.raises(RuntimeError),
    ):
        bid_recheck.run({}, datetime(2026, 12, 2, 23, 30, tzinfo=MADRID_TZ))
    release.assert_called_once_with(
        "digest_runs", "2026-12-02", {"bid_recheck": False}, merge=True
    )


def test_the_review_runs_at_the_last_two_ticks_only():
    at = lambda h, m: datetime(2026, 12, 2, h, m, tzinfo=MADRID_TZ)  # noqa: E731
    assert [bid_recheck.due(at(*t)) for t in ((23, 15), (23, 30), (23, 45))] == [
        False,
        True,
        True,
    ]
