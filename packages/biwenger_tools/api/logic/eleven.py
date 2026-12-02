"""The best eleven a pool of players can field, ranked by any score.

`lineup.py` picks the eleven Jornada Perfecta projects, with promotions and
alternative positions tied to that projection. This is the plain question
asked of any other number — season points per game, real points of a round —
over the formations Biwenger offers: one keeper and the best of each line,
whichever shape adds up highest.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from packages.biwenger_tools.api.logic.lineup import DEF, FORMATIONS, FWD, GK, MID


@dataclass(frozen=True)
class Eleven:
    """`formation` is the label ("4-3-3"); `players` come in line order,
    keeper first."""

    formation: str
    players: list


def best_eleven(
    pool: Iterable[Any],
    score: Callable[[Any], float],
    position: Callable[[Any], int],
) -> Eleven | None:
    """The legal eleven with the highest total `score`, or `None` when the pool
    cannot fill any formation.

    Within a line the highest scores play; equal scores keep the earlier
    player of `pool`, and equal formations the earlier of `FORMATIONS`, so two
    reads of the same pool name the same eleven.
    """
    lines: dict[int, list] = {GK: [], DEF: [], MID: [], FWD: []}
    for player in pool:
        if position(player) in lines:
            lines[position(player)].append(player)
    for line in lines.values():
        line.sort(key=lambda player: -score(player))
    if not lines[GK]:
        return None

    best: Eleven | None = None
    best_total = float("-inf")
    for label, defenders, midfielders, forwards in FORMATIONS:
        wanted = ((GK, 1), (DEF, defenders), (MID, midfielders), (FWD, forwards))
        if any(len(lines[line]) < count for line, count in wanted):
            continue
        players = [p for line, count in wanted for p in lines[line][:count]]
        total = sum(score(p) for p in players)
        if total > best_total:
            best, best_total = Eleven(label, players), total
    return best
