"""Tests for `logic/kickoff_lineup.py`.

Biwenger freezes the whole eleven at the matchday's first kick-off
(`lineupRoundChanges = 0`). The tick asks every quarter of an hour whether
that kick-off is half an hour away, and only then is the lineup set.
"""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import actions
from packages.biwenger_tools.api.logic import kickoff_lineup as kl

KICKOFF = datetime(2026, 11, 20, 21, 0, tzinfo=MADRID_TZ)


@pytest.fixture(autouse=True)
def _quiet_checks():
    """The tick's other checks have tests of their own."""
    with patch.object(actions.tick_checks, "run", return_value={}):
        yield


def _games(*kickoffs: datetime) -> list:
    return [{"status": "pending", "date": int(k.timestamp())} for k in kickoffs]


def _upcoming(first: datetime = KICKOFF) -> dict:
    """The current round not started yet, its first match at `first`."""
    return {"id": 4911, "games": _games(first + timedelta(days=1), first)}


def test_the_tick_half_an_hour_before_the_first_kickoff_is_due():
    assert kl.due(_upcoming(), KICKOFF - timedelta(minutes=30)) == 4911


def test_exactly_one_quarter_hour_tick_falls_in_the_window():
    """Ticks every 15 minutes: one, and only one, sets the lineup."""
    ticks = [KICKOFF - timedelta(minutes=m) for m in range(0, 120, 15)]

    due = [t for t in ticks if kl.due(_upcoming(), t) is not None]

    assert due == [KICKOFF - timedelta(minutes=30)]


def test_a_kickoff_off_the_quarter_hour_still_gets_exactly_one_tick():
    kickoff = KICKOFF + timedelta(minutes=5)
    ticks = [KICKOFF - timedelta(minutes=m) for m in range(-15, 120, 15)]

    due = [t for t in ticks if kl.due(_upcoming(kickoff), t) is not None]

    assert due == [KICKOFF - timedelta(minutes=15)]


def test_a_round_under_way_points_at_the_next_one():
    """Mid-matchday the current round has kicked off; the lineup that can
    still change is the next round's, before its own first match."""
    round_data = {
        "id": 4910,
        "games": [{"status": "finished", "date": int(KICKOFF.timestamp()) - 86400}],
        "next": {"id": 4911, "games": _games(KICKOFF)},
    }

    assert kl.due(round_data, KICKOFF - timedelta(minutes=30)) == 4911


def test_a_moved_match_moves_the_tick():
    """The first kick-off is read live: a match brought forward a day is the
    one the lineup is set before."""
    earlier = KICKOFF - timedelta(days=1)

    assert kl.due(_upcoming(earlier), earlier - timedelta(minutes=30)) == 4911
    assert kl.due(_upcoming(earlier), KICKOFF - timedelta(minutes=30)) is None


def test_far_from_any_kickoff_nothing_is_due():
    assert kl.due(_upcoming(), KICKOFF - timedelta(hours=5)) is None


def test_an_unreadable_round_is_never_due():
    assert kl.due({}, KICKOFF) is None
    assert kl.due({"id": 4911, "games": []}, KICKOFF) is None


# ---------------------------------------------------------------------------
# run_kickoff_lineup (service)
# ---------------------------------------------------------------------------


def test_a_tick_that_is_not_due_logs_in_to_nothing():
    """Most ticks only read the fixtures: no session, no lineup."""
    with (
        patch.object(actions, "fetch_round", return_value=_upcoming()),
        patch.object(actions, "run_auto_pick_lineup") as pick,
        patch.object(actions, "build_context") as context,
    ):
        result = actions.run_kickoff_lineup(now=KICKOFF - timedelta(hours=3))

    assert result == {"due": False}
    pick.assert_not_called()
    context.assert_not_called()


def test_the_due_tick_sets_the_lineup():
    with (
        patch.object(actions, "fetch_round", return_value=_upcoming()),
        patch.object(
            actions, "run_auto_pick_lineup", return_value={"applied": True}
        ) as pick,
    ):
        result = actions.run_kickoff_lineup(now=KICKOFF - timedelta(minutes=30))

    pick.assert_called_once_with()
    assert result == {"due": True, "round_id": 4911, "applied": True}


def test_the_kickoff_lineup_can_be_switched_off_without_the_checks():
    with (
        patch.object(actions.config, "KICKOFF_LINEUP_ENABLED", False),
        patch.object(actions, "fetch_round", return_value=_upcoming()),
        patch.object(actions, "run_auto_pick_lineup") as pick,
        patch.object(actions.tick_checks, "run", return_value={"x": 1}) as checks,
    ):
        result = actions.run_kickoff_lineup(now=KICKOFF - timedelta(minutes=30))
    pick.assert_not_called()
    checks.assert_called_once()
    assert result["skipped"] == "disabled" and result["checks"] == {"x": 1}


def test_the_tick_reports_its_other_checks_and_still_sets_the_lineup():
    with (
        patch.object(actions, "fetch_round", return_value=_upcoming()),
        patch.object(actions, "run_auto_pick_lineup", return_value={"applied": True}),
        patch.object(
            actions.tick_checks, "run", return_value={"digest_overdue": {"x": 1}}
        ),
    ):
        result = actions.run_kickoff_lineup(now=KICKOFF - timedelta(minutes=30))
    assert result["applied"] is True
    assert result["checks"] == {"digest_overdue": {"x": 1}}


def test_a_lead_other_than_the_lineup_s_is_honoured():
    lead = timedelta(hours=25, minutes=30)
    assert kl.due(_upcoming(), KICKOFF - lead, lead=lead) == 4911
    assert (
        kl.due(_upcoming(), KICKOFF - lead - timedelta(minutes=15), lead=lead) is None
    )


# ---------------------------------------------------------------------------
# A matchday brought forward for a few clubs
# ---------------------------------------------------------------------------


def test_an_advanced_game_is_the_deadline_of_its_own_round():
    """Two games of a later matchday played on a Wednesday: Biwenger's `next`
    is that round, and its first kick-off is when the eleven freezes. The
    weekend's round is not due until this one is under way."""
    wednesday = KICKOFF - timedelta(days=2, hours=2)
    round_data = {
        "id": 4910,
        "games": [{"status": "finished", "date": int(KICKOFF.timestamp()) - 5 * 86400}],
        "next": {"id": 4921, "games": _games(wednesday)},
    }

    assert kl.due(round_data, wednesday - timedelta(minutes=30)) == 4921
    assert kl.due(round_data, KICKOFF - timedelta(minutes=30)) is None


def test_the_pick_values_the_squad_for_the_round_it_lands_on_and_says_so():
    """The eleven is solved over rows annotated for the target round, and the
    message carries the split-round warning."""
    from packages.biwenger_tools.api.logic.round_fixtures import OpenRounds

    later = int(KICKOFF.timestamp()) + 60 * 86400
    target = {
        "id": 4921,
        "name": "Jornada 23",
        "games": [
            {
                "id": 1,
                "home": {"id": 1},
                "away": {"id": 2},
                "date": KICKOFF.timestamp(),
            },
            {"id": 2, "home": {"id": 3}, "away": {"id": 4}, "date": later},
        ],
    }
    row = {
        "bw_id": 7,
        "name": "Suplente",
        "team_id": 3,
        "jp_player": {"nextMatch": {"rivalTeamIdRemote": 1}},
    }
    ctx = MagicMock()
    ctx.rounds = OpenRounds(target, None)
    ctx.oraculo_target_index = None
    ctx.oraculo_scale = None
    seen = {}

    def pick(rows):
        seen["sources"] = [r.get("round_source") for r in rows]
        return {"formation": "4-4-2", "starters": [(rows[0], 3)], "total_sf": 1}

    with (
        patch.object(actions.projection_ledger_capture, "capture"),
        patch.object(actions.projection_ledger_capture, "collect"),
        patch.object(actions, "require_telegram", return_value=("tok", "chat")),
        patch.object(actions, "build_squad_rows", return_value=[row]),
        patch.object(actions, "pick_lineup", side_effect=pick),
        patch.object(
            actions,
            "_diff_against_saved_lineup",
            return_value={"comparable": False, "identical": False, "delta": None},
        ),
        patch.object(actions, "format_preview_message", return_value="once"),
        patch.object(
            actions, "_round_context", return_value=actions.round_context.RoundContext()
        ),
        patch.object(actions, "send_telegram_message_or_raise") as send,
    ):
        actions.run_auto_pick_lineup(dry_run=True, ctx=ctx)

    assert seen["sources"] == ["other_fixture"]
    text = send.call_args.kwargs["text"]
    assert "Jornada 23" in text and "jornada partida" in text
    assert text.endswith("once")


def test_a_preview_captures_the_projection_but_collects_no_round():
    """The collection reads ~20 players from the rate-limited route; a preview
    is a look, not the morning's run."""
    ctx = MagicMock()
    with (
        patch.object(actions.projection_ledger_capture, "capture") as capture,
        patch.object(actions.projection_ledger_capture, "collect") as collect,
        patch.object(actions, "require_telegram", return_value=None),
    ):
        actions.run_auto_pick_lineup(dry_run=True, ctx=ctx)

    capture.assert_called_once_with(ctx)
    collect.assert_not_called()
