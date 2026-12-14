"""Which game each club plays in a round, from Biwenger's own round data.

A lineup is registered for one Biwenger round at that round's first kick-off
and scores that round's games only, whenever they are played. A matchday
brought forward for a few clubs ("Jornada 23" with two games in December and
eight in February) is one such round: the eleven frozen at the advanced
kick-off also scores the games played months later. The round after it is
another round with its own eleven.

Jornada Perfecta and Oráculo answer for a player's next game as they see it,
which is not always a game of the round the lineup lands on. This module says
which round each number belongs to, so a number is only read for the game it
was computed for.

The games come from the round read by id. The round-less read's `next.games`
lists only the games of the part about to be played.

Pure, except `read_open`, which takes the read as a callable.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from core.constants import MADRID_TZ
from packages.biwenger_tools.api import config
from packages.biwenger_tools.api.logic.custom_prediction import (
    ProjectionScale,
    equivalent_jp,
)
from packages.biwenger_tools.api.logic.player_matching import find_player_match
from packages.biwenger_tools.api.logic.projection_ledger import lineup_round
from packages.biwenger_tools.api.player_formatting import shown_score

# A game this long after the round's first kick-off is played in another week.
_SAME_WEEK = timedelta(days=6)
# Jornada Perfecta is on a round when it has this share of its players there.
_JP_ROUND_SHARE = 0.5

# Jornada Perfecta's rate is a projection in hundredths of a point.
_JP_PER_POINT = 100

ORACULO = "oraculo"
OTHER_FIXTURE = "other_fixture"


@dataclass(frozen=True)
class Fixture:
    opponent_id: int
    home: bool
    kickoff: float | None
    game_id: int | None = None


@dataclass(frozen=True)
class OpenRounds:
    """`target` is the round the next lineup lands on, read whole. `jp` is the
    open round Jornada Perfecta's numbers are for; `None` when it is neither
    the target nor the round after it."""

    target: dict
    jp: dict | None = None

    @property
    def split(self) -> bool:
        """Whether the providers' numbers are for another round's games."""
        return self.jp is None or self.jp.get("id") != self.target.get("id")


def number(name: str | None) -> int | None:
    """ "Jornada 23 (aplazada)" → 23; `None` when the name carries no number."""
    found = re.search(r"\d+", name or "")
    return int(found.group()) if found else None


def by_team(round_data: dict | None) -> dict[int, Fixture]:
    """`{team_id: Fixture}` over the round's games. A club listed twice keeps
    its earlier game."""
    fixtures: dict[int, Fixture] = {}
    games = [g for g in (round_data or {}).get("games") or [] if isinstance(g, dict)]
    for game in sorted(games, key=lambda g: g.get("date") or float("inf")):
        home, away = (
            (game.get("home") or {}).get("id"),
            (game.get("away") or {}).get("id"),
        )
        if home is None or away is None:
            continue
        kickoff = game.get("date")
        fixtures.setdefault(home, Fixture(away, True, kickoff, game.get("id")))
        fixtures.setdefault(away, Fixture(home, False, kickoff, game.get("id")))
    return fixtures


def jp_is_for(jp_player: dict | None, fixture: Fixture | None) -> bool | None:
    """Whether Jornada Perfecta's next match for the player is `fixture`.
    `None` when either side is unknown, and when the match it names is
    already `finished`: Jornada Perfecta recomputes its numbers overnight
    after a game but names that game until the round closes, so the number
    is for the club's following game, whichever it is."""
    next_match = (jp_player or {}).get("nextMatch") or {}
    rival = next_match.get("rivalTeamIdRemote")
    if rival is None or fixture is None or next_match.get("status") == "finished":
        return None
    return rival == fixture.opponent_id


def jp_share(round_data: dict | None, jp_players: list) -> float:
    """Share of the players Jornada Perfecta gives a next match whose match is
    a game of this round."""
    fixtures = by_team(round_data)
    answers = [
        jp_is_for(player, fixtures.get(player.get("teamRemote")))
        for player in jp_players or []
        if (player.get("nextMatch") or {}).get("rivalTeamIdRemote") is not None
        and (player.get("nextMatch") or {}).get("status") != "finished"
    ]
    return sum(1 for a in answers if a) / len(answers) if answers else 0.0


def read_open(get_round, jp_players: list, now: datetime) -> OpenRounds | None:
    """The target round and the round Jornada Perfecta is on, or `None` when
    the calendar cannot be read or no round is still to start. Never raises:
    every caller has a way to work without it."""
    try:
        target = lineup_round(get_round, now)
        if not isinstance(target, dict) or not by_team(target):
            return None
        if jp_share(target, jp_players) >= _JP_ROUND_SHARE:
            return OpenRounds(target, target)
        following_id = (target.get("next") or {}).get("id")
        following = get_round(following_id) if following_id is not None else None
        if (
            isinstance(following, dict)
            and jp_share(following, jp_players) >= _JP_ROUND_SHARE
        ):
            return OpenRounds(target, following)
        return OpenRounds(target, None)
    except Exception:
        return None


def annotate(
    rows: list,
    rounds: OpenRounds | None,
    oraculo_target_index: dict | None = None,
    scale: ProjectionScale | None = None,
) -> None:
    """Make each row's projection the one for his club's game in the target
    round, in place. Without `rounds` the rows are left as they are.

    - A club with no game in the round: `no_round_game`, which the lineup
      search scores 0.
    - Jornada Perfecta's number is for another game and Oráculo has the
      round's game: the row takes Oráculo's number, converted to Jornada
      Perfecta's scale, as `custom_prediction` (`round_source` `"oraculo"`).
      Every value set here is also kept as `round_value`: it is the round's
      own number, not the Oráculo blend, and survives the ledger's "JP
      alone" counterfactual.
    - It is for another game and nobody has the round's game: the row keeps
      its number as the best guide left (`round_source` `"other_fixture"`).
      When that game is played in another week the number is a stand-in for
      a game months away: it is capped by his season points per game and
      weighted by `LINEUP_STAND_IN_WEIGHT`.

    In a round with such far games, a player with a real number is worth at
    least what he would be as a stand-in. So between a real number and a
    stand-in the season's output decides, and a hard game this week does not
    bench a player for one whose game nobody has projected.
    """
    if not isinstance(rounds, OpenRounds):
        return
    fixtures = by_team(rounds.target)
    first = min((f.kickoff for f in fixtures.values() if f.kickoff), default=None)
    split = any(_far(f, first) for f in fixtures.values())
    for row in rows:
        fixture = fixtures.get(row.get("team_id"))
        row["round_fixture"] = fixture
        if fixture is None:
            row["no_round_game"] = True
            continue
        if jp_is_for(row.get("jp_player"), fixture) is not False:
            continue
        entry = _oraculo_entry(row, oraculo_target_index) or {}
        points = entry.get("predictedPoints")
        if points is not None and scale is not None:
            row["oraculo_matched"] = True
            row["oraculo_points"] = points
            row["oraculo_chance"] = entry.get("chance")
            floor = _stand_in_value(row) if split else None
            row["custom_prediction"] = row["round_value"] = max(
                round(equivalent_jp(scale, points)), floor or 0
            )
            row["round_source"] = ORACULO
        else:
            row["round_source"] = OTHER_FIXTURE
            stand_in = _stand_in_value(row) if _far(fixture, first) else None
            if stand_in is not None:
                row["custom_prediction"] = row["round_value"] = stand_in


def _far(fixture: Fixture, first: float | None) -> bool:
    """Whether the game is played in another week than the round's first."""
    return bool(
        fixture.kickoff
        and first
        and fixture.kickoff - first > _SAME_WEEK.total_seconds()
    )


def _stand_in_value(row: dict) -> int | None:
    """His number for another game, capped by his season points per game and
    weighted; `None` when he has no number."""
    number = shown_score(row)
    if number is None:
        return None
    per_game = row.get("points_per_game")
    if per_game is not None:
        number = min(number, per_game * _JP_PER_POINT)
    return round(number * config.LINEUP_STAND_IN_WEIGHT)


def _oraculo_entry(row: dict, index: dict | None) -> dict | None:
    name = row.get("name")
    if not index or not name:
        return None
    return (find_player_match(name, index) or {}).get("_oraculo")


def note(starters: list, rounds: OpenRounds | None) -> str:
    """One line for the lineup message when some of the round's games are
    played in another week or a starter has no game in it, or `""`.

    Numbers borrowed from another game are only mentioned then: while a round
    is in play Jornada Perfecta is still on it for the clubs yet to play, on
    every ordinary weekend.
    """
    if not isinstance(rounds, OpenRounds):
        return ""
    kickoffs = [f.kickoff for f in by_team(rounds.target).values() if f.kickoff]
    if not kickoffs:
        return ""
    first = min(kickoffs)
    later = [
        row
        for row in starters
        if (fixture := row.get("round_fixture")) is not None and _far(fixture, first)
    ]
    idle = [row for row in starters if row.get("no_round_game")]
    if not (later or idle):
        return ""
    name = rounds.target.get("name") or "La jornada"
    parts = []
    if later:
        day = datetime.fromtimestamp(
            min(row["round_fixture"].kickoff for row in later), MADRID_TZ
        )
        parts.append(
            f"es una jornada partida y este once vale para todos sus partidos: "
            f"{len(later)} de los once juegan el suyo más adelante "
            f"(desde el {day.strftime('%d/%m')})"
        )
        guessed = [r for r in starters if r.get("round_source") == OTHER_FIXTURE]
        if guessed:
            parts.append(
                f"{len(guessed)} van valorados con la previsión de otro partido"
            )
    if idle:
        parts.append(f"{len(idle)} de los once no tienen partido en ella")
    return f"⚠️ <b>{name}</b> " + "; ".join(parts) + "."
