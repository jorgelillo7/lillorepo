"""Tests for reading where the season is.

The payload shapes are the ones `cf.biwenger.com/rounds/la-liga` really
returned on 2026-08-29, not invented: Jornada 3 active with two of ten games
played, and a `next` pointing at Jornada 6.
"""

from datetime import datetime, timedelta

import pytest

from core.constants import MADRID_TZ
from packages.biwenger_tools.api.logic import round_context

# 2026-09-03 21:00 Madrid — the kickoff the live probe returned.
KICKOFF = int(datetime(2026, 9, 3, 21, 0, tzinfo=MADRID_TZ).timestamp())


def _payload(played=2, total=10, next_games=((KICKOFF,),)):
    games = [{"status": "finished" if i < played else "preview"} for i in range(total)]
    return {
        "id": 4901,
        "name": "Jornada 3",
        "status": "active",
        "games": games,
        "next": {
            "id": 4904,
            "name": "Jornada 6",
            "games": [{"date": d[0]} for d in next_games],
        },
    }


def test_an_open_round_is_read_from_its_games_not_assumed():
    """The reglamento's *jornada única* (2.5.8) says a round is not final
    until every match is played. The platform infers that from Jornada
    Perfecta; here Biwenger states it."""
    context = round_context.read(_payload(played=2, total=10))

    assert context.name == "Jornada 3"
    assert context.is_open
    assert (context.played, context.total) == (2, 10)


def test_a_finished_round_is_not_open():
    context = round_context.read(_payload(played=10, total=10))

    assert not context.is_open


def test_the_next_round_is_not_the_next_number():
    """2026/27 interleaves postponed rounds: with Jornada 3 active the next
    round to be played is **Jornada 6**, and Jornada 4 comes after it.

    Anything deriving "the next matchday" from the round number, or from the
    order of `season.rounds[]`, gets this wrong — the array had Jornada 6
    before Jornada 4. Biwenger's own `next` is the only reliable answer.
    """
    context = round_context.read(_payload())

    assert context.next_name == "Jornada 6"


def test_the_clause_deadline_is_a_day_before_the_first_kickoff():
    """Biwenger freezes clauses 24 h before a matchday's first match. Cash has
    to be positive *before* that, not during the round — a deadline nothing in
    the code knew about."""
    context = round_context.read(_payload())

    assert context.next_kickoff == datetime(2026, 9, 3, 21, 0, tzinfo=MADRID_TZ)
    assert context.clause_deadline == datetime(2026, 9, 2, 21, 0, tzinfo=MADRID_TZ)


def test_the_earliest_kickoff_wins_when_the_round_has_several():
    """A round's games are not in time order, and the freeze keys on the
    first one."""
    later = KICKOFF + int(timedelta(days=2).total_seconds())
    context = round_context.read(_payload(next_games=((later,), (KICKOFF,))))

    assert context.next_kickoff == datetime(2026, 9, 3, 21, 0, tzinfo=MADRID_TZ)


@pytest.mark.parametrize(
    "payload",
    [None, {}, {"name": "Jornada 3"}, {"games": None, "next": None}, "not a dict"],
)
def test_a_partial_payload_yields_an_empty_context_not_a_crash(payload):
    """This decorates a message. Losing the lineup because the calendar could
    not be read would be the wrong trade."""
    context = round_context.read(payload)

    assert context.clause_deadline is None or context.next_kickoff is not None


def test_no_context_renders_no_line():
    """Better a message without the header than a header saying nothing."""
    assert round_context.format_line(round_context.RoundContext()) == ""


def test_the_line_names_the_round_the_next_one_and_the_freeze():
    before = datetime(2026, 9, 1, 9, 0, tzinfo=MADRID_TZ).timestamp()
    line = round_context.format_line(round_context.read(_payload()), now=before)

    assert "Jornada 3" in line and "2/10" in line and "en juego" in line
    assert "Jornada 6" in line
    assert "03/09 21:00" in line
    assert "02/09 21:00" in line, "el corte de cláusulas, 24 h antes"
    assert "hasta entonces" in line


def test_the_digest_s_line_leaves_the_freeze_to_the_clauses_message():
    before = datetime(2026, 9, 1, 9, 0, tzinfo=MADRID_TZ).timestamp()
    context = round_context.read(_payload())

    line = round_context.format_line(context, now=before, clauses=False)

    assert "Jornada 6" in line and "03/09 21:00" in line
    assert "Cláusulas" not in line


def test_a_freeze_already_past_reads_as_frozen():
    """The 16/10 digest said clauses freeze on Thursday — a day after it."""
    after = datetime(2026, 9, 3, 9, 0, tzinfo=MADRID_TZ).timestamp()
    line = round_context.format_line(round_context.read(_payload()), now=after)

    assert "congeladas desde el" in line and "02/09 21:00" in line
    assert "hasta entonces" not in line


def test_a_split_round_says_how_many_games_wait_and_until_when():
    """Jornada 23 on 4 December 2026: two games played on 2 December, the other
    eight moved to 7 February, and Jornada 15 starting that night. The line
    said "2/10 jugados, en juego", as if the round were still being played."""
    feb7 = int(datetime(2027, 2, 7, 18, 0, tzinfo=MADRID_TZ).timestamp())
    tonight = int(datetime(2026, 12, 4, 21, 0, tzinfo=MADRID_TZ).timestamp())
    payload = {
        "id": 4921,
        "name": "Jornada 23",
        "status": "finished",
        "games": [{"status": "finished"}] * 2
        + [{"status": "pending", "date": feb7}] * 8,
        "next": {"id": 4913, "name": "Jornada 15", "games": [{"date": tonight}]},
    }
    before = datetime(2026, 12, 4, 7, 15, tzinfo=MADRID_TZ).timestamp()

    context = round_context.read(payload)
    line = round_context.format_line(context, now=before)

    assert not context.is_open
    assert "📅 Jornada 23 — 2/10 jugados, 8 aplazados al 07/02" in line
    assert "en juego" not in line
    assert "Siguiente: Jornada 15" in line


def test_a_next_round_that_continues_an_earlier_matchday_says_its_eleven_is_set():
    """6 December 2026: `next` was "Jornada 8 (aplazada)", one game left of a
    matchday begun on 9 October. That game scores with October's eleven, and
    the digest's line read as if the eleven were still to be chosen."""
    wednesday = int(datetime(2026, 12, 9, 20, 0, tzinfo=MADRID_TZ).timestamp())
    payload = {
        **_payload(),
        "next": {
            "id": 5202,
            "name": "Jornada 8 (aplazada)",
            "games": [{"date": wednesday}],
        },
        "season": {
            "rounds": [
                {"id": 4901, "name": "Jornada 3", "status": "active"},
                {"id": 5202, "name": "Jornada 8 (aplazada)", "part": 2},
            ]
        },
    }

    context = round_context.read(payload)
    line = round_context.format_line(context, clauses=False)

    assert context.next_continues
    assert "Siguiente: Jornada 8 (aplazada)" in line
    assert "puntúa con el once ya fijado de su jornada" in line


def test_an_ordinary_next_round_is_not_marked():
    payload = {**_payload(), "season": {"rounds": [{"id": 4904, "name": "Jornada 6"}]}}

    context = round_context.read(payload)

    assert not context.next_continues
    assert "once ya fijado" not in round_context.format_line(context, clauses=False)
