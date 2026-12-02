"""Grading forecasts against what the players really scored, round by round.

Pure. The question it serves: does blending Oráculo into Jornada Perfecta (JP)
beat JP alone? Each forecast of a round is a list of `Case`s (a player, what
the forecast said, what he scored), graded on rank correlation per line, the
error in points on JP's scale, how much of the real best eleven it found and
whether the captain it would pick landed among the best of the cheap players.
Rounds are the sample: intervals come from resampling rounds, never players.

The score is SofaScore (`score=2`) from the competition catalogue, never the
round route's `points`, which are not scores. Unknown results are never zero:
a player without a known result is left out of the round and counted.
"""

import random
import re
import statistics
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from packages.biwenger_tools.api.logic import custom_prediction as cp
from packages.biwenger_tools.api.logic import eleven, opponent_effect
from packages.biwenger_tools.api.logic.lineup import CAPTAIN_MAX_PRICE

POSITIONS = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}

# Fewer players than this per line, or in the cheap pool, and a rank or a
# "top tenth" is noise.
MIN_RANK_PAIRS = 5
MIN_CAPTAIN_POOL = 30
# A percentile map from fewer pairs than this is a handful of anchors.
MIN_SCALE_PAIRS = 100

SOFASCORE = "2"

# Source key -> label used in the variant names.
SOURCES = {"page": "Page", "lf": "LaLiga"}


@dataclass(frozen=True)
class Interval:
    """Mean over rounds with a 95 % bootstrap interval; `low` and `high` are
    `None` when there is a single round."""

    mean: float
    low: float | None
    high: float | None
    n: int


@dataclass(frozen=True)
class Case:
    """One player in one round. `forecast` is higher-is-better; in JP's
    hundredths of a point when the variant is on JP's scale."""

    player_id: int
    position: int
    forecast: float
    actual: float
    price: int | None


@dataclass(frozen=True)
class Variant:
    cases: list[Case]
    jp_scale: bool


def ranks(values: list[float]) -> list[float]:
    """1-based ranks, ties sharing the average of the ranks they span."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(x: list[float], y: list[float]) -> float | None:
    """Rank correlation, or `None` when there are fewer than `MIN_RANK_PAIRS`
    players or either side is constant."""
    if len(x) < MIN_RANK_PAIRS or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return statistics.correlation(ranks(x), ranks(y))


def bootstrap(
    values: list[float | None], *, resamples: int = 2000, seed: int = 1
) -> Interval | None:
    """Mean of `values` (rounds without one are skipped) with its 95 %
    interval from resampling the rounds; `None` when none has a value."""
    kept = [v for v in values if v is not None]
    if not kept:
        return None
    mean = statistics.mean(kept)
    if len(kept) == 1:
        return Interval(mean, None, None, 1)
    rng = random.Random(seed)
    means = sorted(
        statistics.mean(rng.choices(kept, k=len(kept))) for _ in range(resamples)
    )
    return Interval(
        mean,
        means[int(0.025 * resamples)],
        means[min(resamples - 1, int(0.975 * resamples))],
        len(kept),
    )


def paired(
    a: list[dict[str, float | None]], b: list[dict[str, float | None]], key: str
) -> Interval | None:
    """`a` minus `b` on `key`, round by round (the lists are aligned by round),
    over the rounds where both have a value."""
    gaps: list[float | None] = []
    for x, y in zip(a, b):
        left, right = x.get(key), y.get(key)
        if left is not None and right is not None:
            gaps.append(left - right)
    return bootstrap(gaps)


class BudgetExhausted(Exception):
    """The run asked for more requests than its cap allows."""


class RequestBudget:
    """A hard cap on requests to Biwenger: `spend` before each one, and the
    request past the limit raises instead of going out."""

    def __init__(self, limit: int):
        self.limit = limit
        self.used = 0

    def spend(self, what: str) -> None:
        if self.used >= self.limit:
            raise BudgetExhausted(
                f"Request cap of {self.limit} reached before reading {what}"
            )
        self.used += 1


def format_interval(interval: Interval | None, digits: int = 2) -> str:
    if interval is None:
        return "-"
    mean = f"{interval.mean:.{digits}f}"
    if interval.low is None:
        return f"{mean} (n={interval.n})"
    return f"{mean} [{interval.low:.{digits}f}, {interval.high:.{digits}f}]"


def matchday_number(name: str | None) -> int | None:
    """ "Jornada 6 (aplazada)" -> 6; `None` for anything else."""
    found = re.match(r"Jornada (\d+)", name or "")
    return int(found.group(1)) if found else None


def _captain_hit(cases: list[Case]) -> float | None:
    """1 when the forecast's favourite among the players cheap enough to
    captain (`lineup`'s own bound) scored within the best tenth of that pool,
    0 when not, `None` without prices or with a pool under `MIN_CAPTAIN_POOL`.
    """
    pool = [c for c in cases if c.price is not None and 0 < c.price < CAPTAIN_MAX_PRICE]
    if len(pool) < MIN_CAPTAIN_POOL:
        return None
    pick = max(pool, key=lambda c: c.forecast)
    top = max(1, len(pool) // 10)
    cut = sorted((c.actual for c in pool), reverse=True)[top - 1]
    return 1.0 if pick.actual >= cut else 0.0


def round_metrics(cases: list[Case], *, jp_scale: bool) -> dict[str, float | None]:
    """The grades of one round's forecast.

    `spearman:<line|ALL>`; `mae:<line|ALL>` in points, `None` unless the
    forecast is on JP's scale (Oráculo's own numbers are not JP points);
    `top11`, the share of the real best eleven the forecast's eleven holds;
    `captain` (`_captain_hit`).
    """
    out: dict[str, float | None] = {}
    for key, label in [("ALL", None)] + [(v, v) for v in POSITIONS.values()]:
        sub = [c for c in cases if label is None or POSITIONS.get(c.position) == label]
        out[f"spearman:{key}"] = spearman(
            [c.forecast for c in sub], [c.actual for c in sub]
        )
        out[f"mae:{key}"] = (
            statistics.mean(abs(c.forecast / 100 - c.actual) for c in sub)
            if jp_scale and sub
            else None
        )
    picked = eleven.best_eleven(cases, lambda c: c.forecast, lambda c: c.position)
    real = eleven.best_eleven(cases, lambda c: c.actual, lambda c: c.position)
    if picked and real:
        found = {c.player_id for c in picked.players} & {
            c.player_id for c in real.players
        }
        out["top11"] = len(found) / len(real.players)
    else:
        out["top11"] = None
    out["captain"] = _captain_hit(cases)
    return out


def summarise(per_round: list[dict[str, float | None]]) -> dict[str, Interval | None]:
    """Each metric's mean over the rounds that have it, with its interval."""
    keys = {k for metrics in per_round for k in metrics}
    return {k: bootstrap([m.get(k) for m in per_round]) for k in sorted(keys)}


def fitness_truth(rounds: list[dict], players: dict[int, dict]) -> dict[int, dict]:
    """`{matchday: {player id: points}}` from the catalogue's `fitness`.

    `fitness` lists a player's results newest first, one per game of his club,
    so a game's entry is how many finished games back it is for that club
    (`opponent_effect.games_back`); `rounds` must therefore hold every game the
    clubs played since the oldest one wanted. A status or a blank in place of
    a score is a game he did not play: 0. A game beyond the list is unknown
    and absent, except for a player who has never played, who scored 0 in all.
    A game listed under two round ids counts once. The club is the one the
    catalogue holds today.
    """
    back = opponent_effect.games_back(rounds)
    seen: set = set()
    truth: dict[int, dict] = {}
    for rnd in rounds:
        matchday = matchday_number(rnd.get("name"))
        for game in rnd.get("games") or []:
            if game.get("status") != "finished" or game.get("id") in seen:
                continue
            seen.add(game.get("id"))
            if matchday is None:
                continue
            for side in ("home", "away"):
                team = (game.get(side) or {}).get("id")
                index = back.get((team, game.get("id")))
                if index is None:
                    continue
                for pid, player in players.items():
                    if player.get("teamID") != team:
                        continue
                    points = _game_points(player, index)
                    if points is not None:
                        by_player = truth.setdefault(matchday, {})
                        by_player[pid] = by_player.get(pid, 0) + points
    return truth


def _game_points(player: dict, index: int) -> float | None:
    results = player.get("fitness") or []
    if index < len(results):
        value = results[index]
        numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
        return value if numeric else 0
    games = (player.get("playedHome") or 0) + (player.get("playedAway") or 0)
    return 0 if games == 0 else None


def history_points(detail: dict, round_ids: list[int]) -> float:
    """SofaScore points a player's history (`reports[].points["2"]`) holds for
    the games of the given round ids; 0 when it holds none."""
    total = 0.0
    for report in detail.get("reports") or []:
        if ((report.get("match") or {}).get("round") or {}).get("id") not in round_ids:
            continue
        points = report.get("points")
        if isinstance(points, dict):
            total += points.get(SOFASCORE) or 0
    return total


def _games(player: dict) -> int:
    return (player.get("playedHome") or 0) + (player.get("playedAway") or 0)


def balanced_truth(truth: dict[int, float], players: dict[int, dict]) -> dict | None:
    """`truth` ready to grade, or `None` when the round cannot be.

    A player who has never played is known to have scored 0 in every round,
    while one who has is known only where a source reached him. Taken as they
    come, a round the sources barely reach is mostly easy zeros: the forecast
    scores well for knowing who sits out, and a captain pick among zeros is a
    hit. So a round with no known result among players who have played is not
    graded, and otherwise the never-played are kept at the same share as the
    played, chosen by a fixed hash of their id so every run keeps the same.
    """
    ever = [pid for pid, p in players.items() if _games(p) > 0]
    known = sum(1 for pid in ever if pid in truth)
    if not known:
        return None
    share = known / len(ever)
    return {
        pid: value
        for pid, value in truth.items()
        if _games(players.get(pid) or {}) > 0
        or share >= 1
        or (pid * 2654435761 % 1000) / 1000 < share
    }


def _share(population: list[int], points: Mapping[int, float | None]) -> float:
    return sum(1 for pid in population if points.get(pid) is not None) / max(
        1, len(population)
    )


def _blend(
    jp_sf: int, points: float | None, scale: cp.ProjectionScale, weight: float
) -> int:
    """The production blend at `weight`, with what a past round can supply: no
    shortlists, and no chance, which every past row of the page reads as 0."""
    row: dict[str, Any] = {
        "oraculo_matched": points is not None,
        "oraculo_points": points,
        "oraculo_chance": None,
        "oraculo_lists": [],
    }
    return cp.custom_prediction(row, jp_sf, scale, blend_on=True, weight=weight)


def build_variants(
    players: dict[int, dict],
    truth: dict[int, float],
    jp: dict[int, int] | None,
    sources: dict[str, dict[int, float]],
    prices: dict[int, int] | None,
    weights: tuple[float, ...],
    min_coverage: float,
) -> dict:
    """One round's forecasts, ready to grade: `{"variants": {name: Variant},
    "coverage": {source: share}, "skipped": [source, ...], "players": n}`.

    The players graded are those with a known result (`truth`) and, when JP
    is given, a JP projection, so every variant faces the same field. `jp`
    is `None` for a round the ledger never captured: then only the sources'
    own numbers are graded, on rank. A source with no row at all is absent;
    one covering under `min_coverage` of the field is skipped and named,
    because production would not blend it. The percentile map to JP's scale
    is built over every player with both numbers, not just the field.
    """
    field = [
        pid
        for pid, player in players.items()
        if pid in truth
        and player.get("position") in POSITIONS
        and (jp is None or pid in jp)
    ]
    coverage: dict[str, float] = {}
    skipped: list[str] = []
    variants: dict[str, Variant] = {}

    def cases(forecast_of) -> list[Case]:
        return [
            Case(
                pid,
                players[pid]["position"],
                forecast_of(pid),
                truth[pid],
                (prices or {}).get(pid),
            )
            for pid in field
        ]

    if jp is not None:
        variants["JP"] = Variant(cases(lambda pid: jp[pid]), jp_scale=True)
    for key, label in SOURCES.items():
        points = sources.get(key) or {}
        if not points:
            continue
        coverage[key] = _share(field, points)
        if coverage[key] < min_coverage:
            skipped.append(key)
            continue
        scale = None
        if jp is not None and (
            sum(1 for pid in jp if points.get(pid)) >= MIN_SCALE_PAIRS
        ):
            scale = cp.scale_from_pairs((points.get(pid), jp[pid]) for pid in jp)
        if jp is None or scale is None:
            variants[label] = Variant(
                cases(lambda pid: points.get(pid) or 0), jp_scale=False
            )
            continue
        variants[label] = Variant(
            cases(
                lambda pid: (
                    cp.equivalent_jp(scale, points[pid]) if points.get(pid) else 0
                )
            ),
            jp_scale=True,
        )
        for weight in weights:
            variants[f"JP+{label}@{round(weight * 100)}"] = Variant(
                cases(lambda pid, w=weight: _blend(jp[pid], points.get(pid), scale, w)),
                jp_scale=True,
            )
    return {
        "variants": variants,
        "coverage": coverage,
        "skipped": skipped,
        "players": len(field),
    }
