"""Where the season is, from Biwenger rather than inferred.

Pure functions: the caller fetches `BiwengerClient.get_round()` and hands the
payload in.

Two questions the lineup messages could not answer:

- **Is this matchday still open?** The reglamento's *jornada única* (2.5.8)
  says a round is not final until every match is played, and the platform has
  been inferring that from Jornada Perfecta. Biwenger states it: the round
  carries a `status` and every game its own.
- **When does the next one start?** Which matters twice — cash has to be
  positive before it, and clauses freeze 24 h before its first kickoff.

**The next round is not the next number.** 2026/27 interleaves postponed
rounds: with Jornada 3 active, the next to be played is Jornada 6 and Jornada
4 follows it. Biwenger's own `next` is the only reliable answer — the round
number lies and `season.rounds[]` is not in chronological order.
"""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from core.constants import MADRID_TZ

# Biwenger freezes clauses this long before a matchday's first kickoff.
# Owner-stated from the platform's behaviour, not read from the API — see
# `openspec/project.md`, "The rules the platform runs inside".
CLAUSE_FREEZE_BEFORE = timedelta(hours=24)

_PLAYED = "finished"


@dataclass(frozen=True)
class RoundContext:
    """`None` on every field is a legitimate answer: the read is best-effort
    and a message with no context beats no message."""

    name: str | None = None
    is_open: bool = False
    played: int = 0
    total: int = 0
    next_name: str | None = None
    next_kickoff: datetime | None = None
    # Unplayed games moved past the next round's start: the round is split,
    # and they are played from `postponed_from`.
    postponed: int = 0
    postponed_from: datetime | None = None
    # The next round continues a matchday begun earlier (`season.rounds[].part`
    # above 1): its games score with the eleven frozen at that first part.
    next_continues: bool = False

    @property
    def clause_deadline(self) -> datetime | None:
        """When clauses freeze for the next round, or `None` if unknown."""
        if self.next_kickoff is None:
            return None
        return self.next_kickoff - CLAUSE_FREEZE_BEFORE


def _kickoff(game: dict) -> datetime | None:
    stamp = game.get("date")
    if not isinstance(stamp, (int, float)):
        return None
    return datetime.fromtimestamp(stamp, MADRID_TZ)


def first_kickoff(games: list | None) -> datetime | None:
    """The earliest kickoff among `games`, or `None` if none can be read.

    Public because the projection ledger needs the same "when does this
    round actually start" reading for the *current* round, not just the
    `next` one this module was written for — one definition of a kickoff
    rather than two.
    """
    kickoffs = [
        k for k in (_kickoff(g) for g in (games or []) if isinstance(g, dict)) if k
    ]
    return min(kickoffs) if kickoffs else None


def _part(round_data: dict, round_id) -> int:
    """The `part` `season.rounds[]` gives `round_id`, 1 when it gives none."""
    rounds = (round_data.get("season") or {}).get("rounds") or []
    for entry in rounds:
        if isinstance(entry, dict) and entry.get("id") == round_id:
            part = entry.get("part")
            return part if isinstance(part, int) else 1
    return 1


def read(round_data: dict | None) -> RoundContext:
    """A `RoundContext` from `get_round()`'s payload. Never raises.

    An unreadable or partial payload yields an empty context rather than an
    exception: this decorates a message, and losing the lineup because the
    calendar could not be read would be the wrong trade.
    """
    if not isinstance(round_data, dict):
        return RoundContext()

    games = [g for g in (round_data.get("games") or []) if isinstance(g, dict)]
    played = sum(1 for g in games if g.get("status") == _PLAYED)

    nxt = round_data.get("next") or {}
    next_kickoff = first_kickoff(nxt.get("games"))
    # A game still to be played after the next round has started is postponed:
    # Jornada 23 of 2026/27 played two games on 2 December and eight on 7 February.
    later = [
        k
        for k in (_kickoff(g) for g in games if g.get("status") != _PLAYED)
        if k is not None and next_kickoff is not None and k > next_kickoff
    ]

    return RoundContext(
        name=round_data.get("name"),
        # A round is open while it has an unplayed match in it that is not
        # postponed — the reglamento's rule, said by the source instead of guessed.
        is_open=played + len(later) < len(games) if games else False,
        played=played,
        total=len(games),
        next_name=nxt.get("name"),
        next_kickoff=next_kickoff,
        postponed=len(later),
        postponed_from=min(later) if later else None,
        next_continues=_part(round_data, nxt.get("id")) > 1,
    )


def format_line(
    context: RoundContext, now: float | None = None, *, clauses: bool = True
) -> str:
    """One line for the lineup messages, or `""` when nothing is known.
    `clauses=False` leaves out the freeze, for the digest, whose "Cláusulas"
    message carries it."""
    if not context.name:
        return ""

    if context.postponed and context.postponed_from is not None:
        state = (
            f"{context.postponed} aplazados al "
            f"{context.postponed_from.strftime('%d/%m')}"
        )
        if context.is_open:
            state += ", en juego"
    else:
        state = "en juego" if context.is_open else "cerrada"
    line = f"📅 {context.name} — {context.played}/{context.total} jugados, {state}"

    if context.next_name and context.next_kickoff:
        kickoff = context.next_kickoff.strftime("%a %d/%m %H:%M")
        line += f"\n   Siguiente: {context.next_name}, primer partido {kickoff}"
        if context.next_continues:
            line += " (puntúa con el once ya fijado de su jornada)"
        deadline = context.clause_deadline if clauses else None
        if deadline is not None and deadline.timestamp() <= (
            time.time() if now is None else now
        ):
            line += (
                f"\n   🔒 Cláusulas congeladas desde el "
                f"{deadline.strftime('%a %d/%m %H:%M')}"
            )
        elif deadline is not None:
            line += (
                f"\n   🔒 Cláusulas se congelan el "
                f"{deadline.strftime('%a %d/%m %H:%M')} — hasta entonces "
                "puedes clausular y te pueden clausular"
            )
    return line
